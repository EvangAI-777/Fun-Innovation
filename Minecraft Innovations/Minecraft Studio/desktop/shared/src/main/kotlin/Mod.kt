package mcstudio.desktop

import mcstudio.model.ModProject
import mcstudio.model.Thing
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
)
private val OF_THE_MOD = listOf("mod_id", "name", "version", "description", "mc_version", "license", "creative_tab_label")

/** What is picked: a thing in a group, or the mod itself when there is no group. */
data class Pick(val group: String? = null, val index: Int = 0)

data class Property(val name: String, val text: String, val editable: Boolean)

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

    fun properties(pick: Pick): List<Property> {
        val thing = thing(pick)
        if (thing === mod) return OF_THE_MOD.map { Property(it, textOf(mod[it]), it != "mod_id") }
        val id = idOf(thing)
        return thing.map { (key, value) -> Property(key, textOf(value), key != id && key != "type" && simple(value)) }
    }

    /** Change one property to what somebody typed, as one step to undo. */
    fun set(pick: Pick, property: String, text: String) {
        val thing = thing(pick)
        val value = parse(thing[property], text)
        if (value == thing[property]) return
        val changed = checked(pick.group.takeIf { thing !== mod }, thing + (property to value))
        change("Set $property of ${nameOf(thing)}", if (thing === mod) changed else {
            mod + (pick.group!! to things(pick.group).toMutableList().also { it[pick.index] = changed })
        })
    }

    /** The thing with its new value, if a mod can have it like that. */
    private fun checked(group: String?, thing: Thing): Thing {
        if (group == null) return thing
        val alone = mapOf("mod_id" to mod["mod_id"], "name" to name, group to listOf(thing))
        return OpenMod(ModProject.read(alone).data()).things(group).single()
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
        fun open(file: Path) = OpenMod(ModProject.load(file).data(), file)

        @Suppress("UNCHECKED_CAST")
        fun example() = OpenMod(Json.read(resource("example_mod.json")) as Thing)

        private const val LINE = '⏎'

        private fun simple(value: Any?) = value is String || value is Number || value is Boolean

        private fun idOf(thing: Thing) =
            thing.keys.find { it.endsWith("_id") } ?: if ("handler_name" in thing) "handler_name" else "name"

        fun nameOf(thing: Thing): String = (if ("mod_id" in thing) thing["name"] else thing[idOf(thing)]).toString()

        private fun textOf(value: Any?): String = when {
            value == null -> ""
            value is String -> value.replace('\n', LINE)  // so it fits in one row
            value is Boolean -> if (value) "yes" else "no"
            value is List<*> && value.isEmpty() -> "none"
            value is List<*> && value.all(::simple) -> value.joinToString()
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
