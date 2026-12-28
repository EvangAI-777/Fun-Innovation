package mcstudio.desktop

/** Reads and writes JSON. Objects keep their order, so a saved mod looks like the one the Python side saves. */
object Json {
    fun read(text: String): Any? = Reader(text).document()

    fun write(value: Any?, indent: String = "  "): String = buildString { put(value, "\n", indent) }

    private fun StringBuilder.put(value: Any?, line: String, indent: String) {
        when (value) {
            is Map<*, *> -> putAll('{', '}', value.entries, line, indent) { (key, inside), next ->
                putText(key.toString())
                append(": ")
                put(inside, next, indent)
            }
            is List<*> -> putAll('[', ']', value, line, indent) { inside, next -> put(inside, next, indent) }
            is String -> putText(value)
            else -> append(value)  // numbers, true, false and null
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
            c == '"' || c == '\\' -> append('\\').append(c)
            c == '\n' -> append("\\n")
            c < ' ' -> append("\\u%04x".format(c.code))
            else -> append(c)
        }
        append('"')
    }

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
                else -> (if (NUMBER.matches(word)) word.toLongOrNull() ?: word.toDouble() else null) ?: wrong("a value")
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

    private val NUMBER = Regex("""-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?""")
}
