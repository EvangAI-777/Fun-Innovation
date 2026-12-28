package mcstudio.desktop

import mcstudio.model.Thing

/** The way to a value inside a thing: names, and numbers in lists. `["goals", 2, "priority"]` is the priority of the third goal. */
typealias Way = List<Any>

/** Maps where people make up the names, such as the letters of a recipe. Everything else has names that Minecraft Studio knows. */
private val FREE = setOf("key", "sides", "params", "values", "function_params", "condition_params", "conditions", "blocks")

internal fun isFree(way: Way, value: Any?) = value is Map<*, *> && way.lastOrNull() in FREE

internal fun isSimple(value: Any?) = value is String || value is Number || value is Boolean

internal fun Any?.at(way: Way): Any? = way.fold(this) { inside, step ->
    if (step is Int) (inside as? List<*>)?.getOrNull(step) else (inside as? Map<*, *>)?.get(step)
}

private fun changed(inside: Any?, way: Way, change: (Any?) -> Any?): Any? {
    if (way.isEmpty()) return change(inside)
    val step = way[0]
    require(if (step is Int) inside is List<*> else inside is Map<*, *>) { "There is nothing here to change" }
    val new = changed(inside.at(listOf(step)), way.drop(1), change)
    return when (inside) {
        is List<*> -> inside.toMutableList().also { list ->
            if (new == null) list.removeAt(step as Int) else if (step as Int == list.size) list += new else list[step] = new
        }
        else -> (inside as Map<*, *>).let { if (new == null) it - step else it + (step to new) }
    }
}

/** The same thing with the value at the end of the way changed. A `change` to null takes the value out. */
@Suppress("UNCHECKED_CAST")
internal fun Thing.changed(way: Way, change: (Any?) -> Any?): Thing = changed(this, way, change) as Thing

/** What values look like, learned from the example mod, which has one of everything. */
internal object Examples {
    @Suppress("UNCHECKED_CAST")
    private val mod = Json.read(resource("example_mod.json")) as Thing
    private val known = mutableMapOf<List<Any?>, List<Any?>>()

    /** The things of the same kind, or the mod itself. */
    private fun like(group: String?, thing: Thing): List<Any?> =
        if (group == null) listOf(mod) else (mod[group] as? List<*>).orEmpty().filter { it.at(listOf("type")) == thing["type"] }

    /** Everything in the same place. Any number in a list is the same place. */
    private fun values(group: String?, thing: Thing, way: Way): List<Any?> =
        known.getOrPut(listOf(group, thing["type"]) + way.map { if (it is Int) 0 else it }) {
            way.fold(like(group, thing)) { inside, step ->
                inside.flatMap { if (step is Int) it as? List<*> ?: emptyList() else listOf((it as? Map<*, *>)?.get(step)) }
            }.distinct()
        }

    /** Values to start with, the most fitting first: from the same place, then from the same kind of thing, then from anywhere. */
    fun starts(group: String?, thing: Thing, way: Way): List<Any> {
        val name = way.lastOrNull { it is String }
        val same = values(group, thing, way) + named(group?.let(mod::get), name) + named(mod, name)
        return same.filterNotNull().filter { it != "" && it != emptyList<Any?>() && it != emptyMap<String, Any?>() }.distinct()
    }

    private fun named(inside: Any?, name: Any?): List<Any?> = known.getOrPut(listOf(inside === mod, inside, name)) {
        when (inside) {
            is Map<*, *> -> listOf(inside[name]) + inside.values.flatMap { named(it, name) }
            is List<*> -> inside.flatMap { named(it, name) }
            else -> emptyList()
        }
    }

    /** The names a thing can have there. */
    fun names(group: String?, thing: Thing, way: Way): Set<String> =
        values(group, thing, way).filterIsInstance<Map<*, *>>().flatMap { it.keys }.map(Any?::toString).toSet()

    /** Whether things can do without it. */
    fun canGo(group: String?, thing: Thing, way: Way): Boolean =
        values(group, thing, way.dropLast(1)).filterIsInstance<Map<*, *>>().any { it[way.last()] == null }
}
