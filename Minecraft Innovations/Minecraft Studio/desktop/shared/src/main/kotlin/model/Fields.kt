package mcstudio.model

import mcstudio.desktop.Json
import java.math.BigInteger

typealias Thing = Map<String, Any?>

/**
 * What a mod file says about one thing. Every value is asked for by its name, with what it is when the file leaves it out.
 * A value of the wrong kind stops the reading, with a message that says which one it is.
 */
class Fields(private val data: Thing, private val what: String) {
    private val asked = mutableSetOf<String>()

    private fun wrong(name: String, wanted: String): Nothing =
        throw IllegalArgumentException("The $name of $what has to be $wanted, got ${Json.show(data[name])}")

    private inline fun <reified T : Any> get(name: String, wanted: String): T? {
        asked += name
        return data[name]?.let { it as? T ?: wrong(name, wanted) }
    }

    private fun <T : Any> T?.needed(name: String): T = this ?: throw IllegalArgumentException("There is no $name for $what")

    /** What it is when the file leaves it out. A file that says null means something else, and nobody knows what. */
    @PublishedApi
    internal fun <T : Any> T?.orElse(name: String, wanted: String, default: T): T =
        this ?: if (name in data) wrong(name, wanted) else default

    fun textOrNull(name: String): String? = get<String>(name, "a text")
    fun text(name: String, default: String): String = textOrNull(name).orElse(name, "a text", default)
    fun text(name: String): String = textOrNull(name).needed(name)

    fun wholeOrNull(name: String): Int? =
        get<Int>(name, if (data[name].let { it is Long || it is BigInteger }) "a smaller number" else "a whole number")
    fun whole(name: String, default: Int): Int = wholeOrNull(name).orElse(name, "a whole number", default)
    fun whole(name: String): Int = wholeOrNull(name).needed(name)

    /** 5 and 5.0 are the same number, but the file and the exported code keep the one that somebody wrote. */
    fun numberOrNull(name: String): Number? = get<Number>(name, "a number")
    fun number(name: String, default: Double): Number = numberOrNull(name).orElse(name, "a number", default)
    fun number(name: String): Number = numberOrNull(name).needed(name)

    fun yes(name: String, default: Boolean = false): Boolean = get<Boolean>(name, "yes or no").orElse(name, "yes or no", default)

    /** A value that can be of several kinds, such as a number or the name of something. */
    fun any(name: String): Any? = data[name].also { asked += name }

    fun any(name: String, default: Any): Any = any(name).orElse(name, "something", default)

    fun list(name: String, default: List<Any?> = emptyList()): List<Any?> = get<List<*>>(name, "a list").orElse(name, "a list", default)
    fun texts(name: String, needed: Boolean = false): List<String> {
        if (needed) any(name).needed(name)
        return list(name).map { it as? String ?: wrong(name, "a list of texts") }
    }
    fun textLists(name: String): List<List<String>> = list(name).map { inner ->
        (inner as? List<*>)?.map { it as? String ?: wrong(name, "lists of texts") } ?: wrong(name, "lists of texts")
    }
    fun numbers(name: String, default: List<Number> = emptyList()): List<Number> = list(name, default).map { it as? Number ?: wrong(name, "a list of numbers") }
    fun wholes(name: String, default: List<Int> = emptyList()): List<Int> = list(name, default).map { it as? Int ?: wrong(name, "a list of whole numbers") }
    fun <T> things(name: String, read: (Thing) -> T): List<T> = list(name).map { read(thing(it) ?: wrong(name, "a list of things")) }

    fun map(name: String): Thing = get<Map<*, *>>(name, "names with values").let(::thing).orElse(name, "names with values", emptyMap())
    fun textMap(name: String, needed: Boolean = false): Map<String, String> {
        if (needed) any(name).needed(name)
        return map(name).mapValues { it.value as? String ?: wrong(name, "names with texts") }
    }

    /** A thing inside this one, or null if the file has none. */
    fun <T> inside(name: String, read: (Thing) -> T): T? = if (name in data) read(map(name)) else null

    /** The same, where one with nothing in it counts as none too. */
    fun <T> filled(name: String, read: (Thing) -> T): T? = if (any(name) == null) null else map(name).ifEmpty { null }?.let(read)

    inline fun <reified E : Enum<E>> kindOrNull(name: String): E? =
        textOrNull(name)?.let { text -> kindOf<E>(text) ?: noKind(name, enumValues<E>().map { it.id }) }
    inline fun <reified E : Enum<E>> kind(name: String, default: E): E = kindOrNull<E>(name).orElse(name, "one of ${enumValues<E>().joinToString { it.id }}", default)
    inline fun <reified E : Enum<E>> kind(name: String): E = kindOrNull<E>(name) ?: noKind(name, enumValues<E>().map { it.id })
    inline fun <reified E : Enum<E>> kinds(name: String): List<E> =
        texts(name).map { text -> kindOf<E>(text) ?: noKind(name, enumValues<E>().map { it.id }) }

    @PublishedApi
    internal fun noKind(name: String, known: List<String>): Nothing = wrong(name, "one of ${known.joinToString()}")

    /** Refuses the names that nobody asked for. */
    fun nothingElse() {
        (data.keys - asked).firstOrNull()?.let { throw IllegalArgumentException("There is no \"$it\" in $what") }
    }

    companion object {
        @Suppress("UNCHECKED_CAST")
        private fun thing(value: Any?): Thing? = value as? Thing
    }
}

/** What an enum's value is called in the file: TO_SERVER is "to_server". */
val Enum<*>.id: String get() = name.lowercase()

inline fun <reified E : Enum<E>> kindOf(id: String): E? = enumValues<E>().find { it.id == id }

/** Reads a thing that has nothing but the names it is asked for. */
internal fun <T> exactly(data: Thing, what: String, read: Fields.() -> T): T = Fields(data, what).run { read().also { nothingElse() } }

/** A text in quotes, as messages show it. */
internal fun quoted(text: String): String {
    val quote = if ('\'' in text && '"' !in text) '"' else '\''
    return quote + text.replace("\\", "\\\\").replace("\n", "\\n").replace("'", if (quote == '\'') "\\'" else "'") + quote
}

/** `gem_furnace` is called Gem Furnace. */
internal fun titled(id: String) = Regex("[a-z]+").replace(id.replace('_', ' ')) { it.value.replaceFirstChar(Char::uppercaseChar) }

private val ID = Regex("[a-z][a-z0-9_./-]{0,63}")

internal fun checkId(id: String, what: String) = require(ID.matches(id)) {
    "Invalid $what ID: ${quoted(id)}. Must be lowercase, start with a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
}

internal val Number.d get() = toDouble()
internal val Number.shown get() = Json.number(this)

/** Adds a value that the file leaves out when there is nothing in it. */
internal fun Thing.with(name: String, value: Any?): Thing =
    if (value == null || value == "" || value == emptyList<Any?>() || value == emptyMap<String, Any?>()) this else this + (name to value)
