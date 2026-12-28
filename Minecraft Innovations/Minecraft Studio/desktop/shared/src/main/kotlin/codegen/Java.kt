package mcstudio.codegen

import java.util.Locale

/** Writes a Java file: every line at the right depth, and the imports sorted on top. */
class JavaWriter(private val pkg: String, vararg names: String) {
    private val imports = sortedSetOf(*names)
    private val body = StringBuilder()
    private var depth = 0

    fun addImport(vararg names: String) = apply { imports += names }

    fun addImports(names: Collection<String>) = apply { imports += names }

    fun line(text: String = "") {
        if (text.isNotEmpty()) body.append("    ".repeat(depth)).append(text)
        body.append('\n')
    }

    /** `header {`, what [inside] writes one step further in, and `}` with the [ending]. */
    fun block(header: String, ending: String = "", inside: () -> Unit) {
        line("$header {")
        depth++
        inside()
        depth--
        line("}$ending")
    }

    /** Ends one part of a block and starts the next on the same line: `} catch (…) {`. */
    fun otherwise(header: String) {
        depth--
        line("} $header {")
        depth++
    }

    fun annotation(name: String) = line("@$name")

    fun field(modifiers: String, type: String, name: String, value: String? = null) =
        line("$modifiers $type $name${if (value != null) " = $value" else ""};")

    /** All in one line. Java reads a backslash with a u as a character, in a comment too. */
    fun comment(text: String) = line("// " + text.replace('\n', ' ').replace('\r', ' ').replace("\\u", "\\ u"))

    fun build(): String = buildString {
        append("package $pkg;\n\n")
        // Java's own come first, and the rest after an empty line
        val groups = imports.partition { it.startsWith("java.") }.toList().filter { it.isNotEmpty() }
        append(groups.joinToString("\n") { group -> group.joinToString("") { "import $it;\n" } })
        if (groups.isNotEmpty()) append('\n')
        append(body)
    }
}

/** A text as Java writes it, quotes included. */
fun toJavaString(text: String): String = "\"" + text.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r") + "\""

internal fun capitalize(word: String) = word.take(1).uppercase() + word.drop(1).lowercase()

/** `ruby_ore` is RubyOre. */
fun toPascalCase(id: String): String = id.split(Regex("[^\\p{L}\\p{N}]+")).joinToString("", transform = ::capitalize)

/** `burn_time` is burnTime. */
fun toCamelCase(id: String): String = id.split('_').let { it[0] + it.drop(1).joinToString("", transform = ::capitalize) }

/** `minecraft:stone` in two. An ID without a namespace has an empty one. */
internal fun idParts(id: String) = id.substringBeforeLast(':', "") to id.substringAfterLast(':')

/** A color such as FF00A0. */
internal fun hex(color: Int): String = "%06X".format(Locale.ROOT, color)

internal fun fourPlaces(number: Number): String = "%.4f".format(Locale.ROOT, number.toDouble())

/** Whether there is something in it. No, 0 and nothing at all don't count. */
internal val Any?.given: Boolean
    get() = when (this) {
        null, false, "" -> false
        is Number -> toDouble() != 0.0
        is Collection<*> -> isNotEmpty()
        is Map<*, *> -> isNotEmpty()
        else -> true
    }
