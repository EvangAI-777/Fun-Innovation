package mcstudio.desktop

import java.math.BigDecimal
import java.math.MathContext
import kotlin.math.abs

/** Reads and writes JSON, letter for letter the way Python does. So a mod's file is the same whichever Studio saves it. */
object Json {
    fun read(text: String): Any? = Reader(text).document()

    fun write(value: Any?): String = buildString { put(value, "\n", "  ") }

    /** All in one line, for people. A line break in a text is a \n. */
    fun show(value: Any?): String = when (value) {
        is Map<*, *> -> value.entries.joinToString(prefix = "{", postfix = "}") { (key, inside) -> "${show(key.toString())}: ${show(inside)}" }
        is List<*> -> value.joinToString(prefix = "[", postfix = "]", transform = ::show)
        is String -> value.asIterable().joinToString("", "\"", "\"") { escaped(it) ?: it.toString() }
        is Number -> number(value)
        else -> value.toString()
    }

    /** 5 stays 5, and 5.0 stays 5.0. Very big and small ones look like 1e+16 and 1e-05. */
    fun number(value: Number): String {
        if (value !is Double || !value.isFinite() || value == 0.0) return value.toString()
        val java = BigDecimal(value.toString()).stripTrailingZeros()
        // Java always wants two digits, and for the very smallest numbers one can be enough: 5e-324 is 4.9E-324 there
        val exact = java.round(MathContext(1)).stripTrailingZeros().takeIf { it.toDouble() == value } ?: java
        val exponent = exact.precision() - exact.scale() - 1
        if (exponent in -4..15) return exact.toPlainString().let { if ('.' in it) it else "$it.0" }
        val digits = exact.unscaledValue().abs().toString()
        return (if (value < 0) "-" else "") + digits[0] + (if (digits.length > 1) "." + digits.drop(1) else "") +
            "e" + (if (exponent < 0) "-" else "+") + abs(exponent).toString().padStart(2, '0')
    }

    /** Python's whole numbers can be of any size, so this takes the smallest kind that fits. */
    fun whole(text: String): Number? = text.toIntOrNull() ?: text.toLongOrNull() ?: text.toBigIntegerOrNull()

    private fun StringBuilder.put(value: Any?, line: String, indent: String) {
        when (value) {
            is Map<*, *> -> putAll('{', '}', value.entries, line, indent) { (key, inside), next ->
                putText(key.toString())
                append(": ")
                put(inside, next, indent)
            }
            is List<*> -> putAll('[', ']', value, line, indent) { inside, next -> put(inside, next, indent) }
            is String -> putText(value)
            is Number -> append(number(value))
            else -> append(value)  // true, false and null
        }
    }

    private fun <T> StringBuilder.putAll(
        open: Char, close: Char, things: Collection<T>, line: String, indent: String, one: StringBuilder.(T, String) -> Unit,
    ) {
        append(open)
        things.forEachIndexed { i, thing ->
            if (i > 0) append(',')
            append(line).append(indent)
            one(thing, line + indent)
        }
        if (things.isNotEmpty()) append(line)
        append(close)
    }

    private fun StringBuilder.putText(text: String) {
        append('"')
        for (c in text) when {
            escaped(c) != null -> append(escaped(c))
            c !in ' '..'~' -> append("\\u%04x".format(c.code))
            else -> append(c)
        }
        append('"')
    }

    private fun escaped(c: Char): String? = if (c == '"' || c == '\\') "\\$c" else SHORT[c]?.let { "\\$it" }

    private class Reader(private val text: String) {
        private var at = 0

        fun document(): Any? {
            val value = value()
            space()
            return if (at == text.length) value else wrong("the end")
        }

        private fun wrong(expected: String): Nothing =
            throw IllegalArgumentException("Line ${text.take(at).count { it == '\n' } + 1} isn't right: expected $expected")

        private fun space() {
            while (at < text.length && text[at] in " \t\r\n") at++
        }

        private fun next(c: Char): Boolean {
            space()
            return (at < text.length && text[at] == c).also { if (it) at++ }
        }

        private fun value(): Any? {
            if (next('{')) return LinkedHashMap<String, Any?>().also { map ->
                inside('}') {
                    if (!next('"')) wrong("a name")
                    val key = string()
                    if (!next(':')) wrong("a :")
                    map[key] = value()
                }
            }
            if (next('[')) return ArrayList<Any?>().also { list -> inside(']') { list += value() } }
            if (next('"')) return string()
            val start = at
            while (at < text.length && (text[at].isLetterOrDigit() || text[at] in "+-.")) at++
            return when (val word = text.substring(start, at)) {
                "true" -> true
                "false" -> false
                "null" -> null
                else -> (if (NUMBER.matches(word)) whole(word) ?: word.toDouble() else null) ?: wrong("a value")
            }
        }

        private fun inside(close: Char, one: () -> Unit) {
            if (next(close)) return
            do one() while (next(','))
            if (!next(close)) wrong("a , or $close")
        }

        private fun string(): String = buildString {
            while (true) {
                val c = text.getOrNull(at++) ?: wrong("the end of a text")
                if (c == '"') return@buildString
                append(if (c == '\\') escaped() else c)
            }
        }

        private fun escaped(): Char = when (val c = text.getOrNull(at++)) {
            'n' -> '\n'
            't' -> '\t'
            'r' -> '\r'
            'b' -> '\b'
            'f' -> '\u000c'
            '"', '\\', '/' -> c
            'u' -> text.substring(at, minOf(at + 4, text.length)).toIntOrNull(16)?.toChar()?.also { at += 4 } ?: wrong("four hex digits")
            else -> wrong("something that \\ can stand before")
        }
    }

    private val SHORT = mapOf('\n' to 'n', '\t' to 't', '\r' to 'r', '\b' to 'b', '\u000c' to 'f')
    private val NUMBER = Regex("""-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?""")
}
