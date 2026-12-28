package mcstudio.desktop

import mcstudio.model.ModProject
import mcstudio.model.SIDES
import mcstudio.model.Thing
import mcstudio.model.checkId
import java.math.BigInteger
import java.nio.file.Path
import kotlin.io.path.writeText

/** Everything the explorer lists, in its order: the title, and where the mod file keeps it. */
val GROUPS = linkedMapOf(
    "Blocks" to "blocks", "Items" to "items", "Entities" to "entities", "Biomes" to "biomes", "Structures" to "structures",
    "Structure pieces" to "structure_pieces", "Structure pools" to "structure_pools", "Processor lists" to "processor_lists",
    "Recipes" to "recipes", "Recipe types" to "recipe_types", "Loot tables" to "loot_tables", "Advancements" to "advancements",
    "Particles" to "particles", "Potions" to "potions", "Sounds" to "sounds", "Screens" to "screens", "Commands" to "commands",
    "Events" to "event_handlers", "Packets" to "packets", "Attachments" to "attachments", "Textures" to "textures",
    "Block looks" to "block_looks", "Shaders" to "shaders",
)
private val OF_THE_MOD = listOf("mod_id", "name", "version", "description", "authors", "mc_version", "license", "creative_tab_label", "config")

/** What is picked: a thing in a group, or the mod itself when there is no group. */
data class Pick(val group: String? = null, val index: Int = 0)

/** One row of the properties. */
data class Property(
    val way: Way,
    val text: String,
    val editable: Boolean,
    val holds: Boolean = false,  // whether there are values inside
    val grows: Boolean = false,  // whether something can be added to it
    val asks: Boolean = false,  // whether what is added needs a name
    val names: List<String> = emptyList(),  // the only names it can have, if people can't make them up
    val goes: Boolean = false,  // whether it can be taken out
) {
    val name get() = way.last().let { if (it is Int) "${it + 1}" else it.toString() }
}

/** A mod that is open, with undo. A change makes a new mod and leaves the old one alone, so undo only has to go back to it. */
class OpenMod(mod: Thing, var file: Path? = null) {
    private class Step(val label: String, val mod: Thing)

    var mod: Thing = mod
        private set
    private var saved = mod
    private val before = ArrayDeque<Step>()
    private val after = ArrayDeque<Step>()

    val name get() = mod["name"].toString()
    val modified get() = mod !== saved
    val undoLabel get() = before.lastOrNull()?.label
    val redoLabel get() = after.lastOrNull()?.label

    @Suppress("UNCHECKED_CAST")
    fun things(group: String): List<Thing> = mod[group] as? List<Thing> ?: emptyList()

    /** The thing that is picked, or the mod if it isn't there any more. */
    fun thing(pick: Pick): Thing = pick.group?.let { things(it).getOrNull(pick.index) } ?: mod

    /** The rows for what is picked. Lists and maps that are open have theirs below them. */
    fun properties(pick: Pick, open: Set<Way> = emptySet()): List<Property> {
        val thing = thing(pick)
        val group = pick.group.takeIf { thing !== mod }
        val fixed = if (group == null) "mod_id" else idOf(thing)
        val rows = mutableListOf<Property>()
        fun inside(way: Way, value: Any?) {
            if (value is List<*>) value.forEachIndexed { i, one -> add(rows, thing, group, fixed, way + i, one, open, ::inside) }
            if (value is Map<*, *>) {
                val more = if (group == null && way.isEmpty() || isFree(way, value)) emptySet() else Examples.names(group, thing, way) - value.keys
                for ((name, one) in value + more.associateWith { null }) add(rows, thing, group, fixed, way + name.toString(), one, open, ::inside)
            }
        }
        inside(emptyList(), if (group == null) OF_THE_MOD.associateWith { mod[it] } else thing)
        return rows
    }

    private fun add(
        rows: MutableList<Property>, thing: Thing, group: String?, fixed: String, way: Way, value: Any?, open: Set<Way>, inside: (Way, Any?) -> Unit,
    ) {
        val start = value ?: Examples.starts(group, thing, way).firstOrNull()
        val own = way.size == 1 && (way[0] == fixed || way[0] == "type")
        val free = isFree(way, value)
        val member = way.last() is Int || way.size > 1 && way.dropLast(1).let { isFree(it, thing.at(it)) }
        val names = if (!free || way.last() != "sides") emptyList() else (SIDES + if (way.size > 1) listOf("all") else emptyList()) - (value as Map<*, *>).keys
        val last = member && thing.at(way.dropLast(1)).let { it is List<*> && it.size == 1 || it is Map<*, *> && it.size == 1 }
        rows += Property(
            way, textOf(value), editable = !own && (isSimple(start) || start == null), holds = value is List<*> || value is Map<*, *>,
            grows = value is List<*> || free && (way.last() != "sides" || names.isNotEmpty())
                || value == null && start != null && !isSimple(start) && works { grown(group, thing, way, null) },
            asks = free, names = names.map(Any?::toString),
            goes = !own && value != null && (member && (!last || works { checked(group, thing.changed(way) { null }) })
                || !member && Examples.canGo(group, thing, way)),
        )
        if (way in open) inside(way, value)
    }

    fun set(pick: Pick, property: String, text: String) = set(pick, listOf(property), text)

    /** Change one value to what somebody typed, as one step to undo. */
    fun set(pick: Pick, way: Way, text: String) {
        val thing = thing(pick)
        val old = thing.at(way)
        val value = when {
            way.last() == "default" -> free(thing.at(way.dropLast(1)) as Map<*, *>, text)
            old == null -> parse(Examples.starts(pick.group, thing, way).firstOrNull() ?: "", text)
            else -> parse(old, text)
        }
        if (value == old) return
        val new = thing.changed(way) { value }
        // What one goal needs to know means nothing to another
        put(pick, "Set ${nameOf(way)} of ${nameOf(thing)}", if (way.last() == "goal_type") new.changed(way.dropLast(1) + "params") { null } else new)
    }

    /** Put one more into a list or a map, or start one that isn't there. It looks like the last one, or like one in the example mod. */
    fun add(pick: Pick, way: Way, name: String? = null): Way {
        val thing = thing(pick)
        val (to, new) = grown(pick.group.takeIf { thing !== mod }, thing, way, name)
        put(pick, "Add to ${nameOf(way)} of ${nameOf(thing)}", new)
        return to
    }

    private fun works(change: () -> Any?) = try {
        change()
        true
    } catch (_: IllegalArgumentException) {
        false
    }

    /** Where the new value is, and the thing with it. */
    private fun grown(group: String?, thing: Thing, way: Way, name: String?): Pair<Way, Thing> {
        val old = thing.at(way)
        val to = when {
            old == null -> way
            old is List<*> -> way + old.size
            else -> way + (name?.trim().takeUnless { it.isNullOrEmpty() } ?: throw IllegalArgumentException("It needs a name"))
        }
        require(old == null || thing.at(to) == null) { "There is a ${to.last()} already" }
        val last = (old as? List<*>)?.lastOrNull() ?: (old as? Map<*, *>)?.values?.lastOrNull()
        val starts = listOfNotNull(last) + Examples.starts(group, thing, way).flatMap {
            if (old == null) listOf(it) else if (it is List<*>) it.filterNotNull() else (it as? Map<*, *>)?.values?.filterNotNull().orEmpty()
        } + if (old == null) emptyList() else listOf("")
        var problem: IllegalArgumentException? = null
        for (start in starts.distinct()) try {
            val new = checked(group, thing.changed(to) { start })
            require(new.at(to) != null) { "There is no place for ${to.last()} here" }
            return to to new
        } catch (error: IllegalArgumentException) {
            problem = problem ?: error
        }
        throw problem ?: IllegalArgumentException("Nothing can be added there")
    }

    /** Take one value out. What a thing can't do without is refused. */
    fun remove(pick: Pick, way: Way) {
        val thing = thing(pick)
        put(pick, "Take ${nameOf(way)} out of ${nameOf(thing)}", thing.changed(way) { null })
    }

    private fun put(pick: Pick, label: String, to: Thing) {
        val group = pick.group.takeIf { thing(pick) !== mod }
        val new = checked(group, to)
        change(label, if (group == null) mod + new else mod + (group to things(group).toMutableList().also { it[pick.index] = new }))
    }

    /** The thing with its new value, if a mod can have it like that. */
    private fun checked(group: String?, thing: Thing): Thing {
        val alone = if (group == null) thing else mapOf("mod_id" to mod["mod_id"], "name" to name, group to listOf(thing))
        val read = ModProject.read(alone).data()
        @Suppress("UNCHECKED_CAST")
        return if (group == null) read else (read[group] as List<Thing>).single()
    }

    /** A new block, item, mob or recipe, which starts out like its template. */
    fun add(group: String, id: String, template: String): Pick {
        val kind = KINDS.getValue(group)
        checkId(id.trim(), kind.name)
        val new = checked(group, kind.new(id.trim(), template))
        val a = if (kind.name[0] in "aeiou") "an" else "a"
        require(things(group).none { nameOf(it) == nameOf(new) }) { "The mod already has $a ${kind.name} called ${nameOf(new)}" }
        change("Add ${kind.name} ${nameOf(new)}", mod + (group to things(group) + new))
        return Pick(group, things(group).lastIndex)
    }

    /** Take a whole thing out of the mod. */
    fun remove(pick: Pick) {
        val group = requireNotNull(pick.group) { "The mod itself stays" }
        val thing = things(group)[pick.index]
        change("Take out ${nameOf(thing)}", mod + (group to things(group).filterIndexed { i, _ -> i != pick.index }))
    }

    /** Make a whole project out of the mod, in a folder of its own inside this one. */
    fun export(target: String, folder: Path): Path {
        val files = mcstudio.export.export(ModProject.read(mod), target)
        files.write(folder)
        return folder.resolve(files.all.keys.first().substringBefore('/'))
    }

    private fun change(label: String, to: Thing) {
        before += Step(label, mod)
        after.clear()
        mod = to
    }

    fun undo(): String? = go(before, after)

    fun redo(): String? = go(after, before)

    private fun go(from: ArrayDeque<Step>, to: ArrayDeque<Step>): String? {
        val step = from.removeLastOrNull() ?: return null
        to += Step(step.label, mod)
        mod = step.mod
        return step.label
    }

    fun save(to: Path) {
        to.writeText(Json.write(mod))
        file = to
        saved = mod
    }

    companion object {
        fun new(id: String, name: String) = OpenMod(ModProject.read(mapOf("mod_id" to id.trim(), "name" to name.trim())).data()).apply { saved = emptyMap() }  // it isn't in any file yet

        /** An ID for a mod with this name: "Shiny Things" is shiny_things. */
        fun idFor(name: String) = name.trim().lowercase().replace(Regex("[^a-z0-9]"), "_").trim('_')

        fun open(file: Path) = OpenMod(ModProject.load(file).data(), file)

        @Suppress("UNCHECKED_CAST")
        fun example() = OpenMod(Json.read(resource("example_mod.json")) as Thing)

        private const val LINE = '⏎'

        private fun idOf(thing: Thing) =
            thing.keys.find { it.endsWith("_id") } ?: if ("handler_name" in thing) "handler_name" else "name"

        fun nameOf(thing: Thing): String = (if ("mod_id" in thing) thing["name"] else thing[idOf(thing)]).toString()

        /** What to call the value at the end of a way: `priority`, or `goals 3`. */
        private fun nameOf(way: Way) = if (way.last() is Int && way.size > 1) "${way[way.size - 2]} ${way.last() as Int + 1}" else way.last()

        /** A default can be any kind of value. What it belongs to says which. */
        private fun free(owner: Map<*, *>, text: String): Any =
            if ((owner["data_type"] ?: owner["value_type"]) in listOf("text", "string")) text.replace(LINE, '\n')
            else listOf(false, 0, 0.0).firstNotNullOfOrNull { kind -> runCatching { parse(kind, text) }.getOrNull() }
                ?: throw IllegalArgumentException("'$text' isn't a number, and not yes or no")

        private fun textOf(value: Any?): String = when {
            value == null -> ""
            value is String -> value.replace('\n', LINE)  // so it fits in one row
            value is Boolean -> if (value) "yes" else "no"
            value is List<*> && value.isEmpty() -> "none"
            value is List<*> && value.all(::isSimple) -> value.joinToString()
            value is List<*> || value is Map<*, *> -> Json.show(value)
            else -> Json.show(value)
        }

        /** Read what somebody typed as the kind of value that was there. */
        private fun parse(old: Any?, text: String): Any = when (old) {
            is Boolean -> when (text.trim().lowercase()) {
                "yes", "true", "on" -> true
                "no", "false", "off" -> false
                else -> throw IllegalArgumentException("Type yes or no, not '$text'")
            }
            is Int, is Long, is BigInteger -> Json.whole(text.trim()) ?: throw IllegalArgumentException("'$text' isn't a whole number")
            is Double -> text.trim().toDoubleOrNull()?.takeIf(Double::isFinite) ?: throw IllegalArgumentException("'$text' isn't a number")
            is String -> text.replace(LINE, '\n')
            else -> throw IllegalArgumentException("This can't be changed here yet")
        }
    }
}

internal fun resource(name: String): String =
    OpenMod::class.java.getResourceAsStream("/$name")!!.use { it.readBytes().decodeToString() }
