package mcstudio.codegen

import mcstudio.model.Thing
import mcstudio.model.quoted
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.math.BigInteger
import java.util.zip.CRC32
import java.util.zip.Deflater
import java.util.zip.GZIPInputStream

/*
 * Minecraft's own file format for structures and saved blocks.
 *
 * A mod's file has fewer kinds of numbers than Minecraft. Where the kind matters, a value is written as a map that names it,
 * such as {"$byte": 1} or {"$int_array": [0, 0]}.
 */

private const val BYTE = 1
private const val INT = 3
private const val LONG = 4
private const val DOUBLE = 6
private const val TEXT = 8
private const val LIST = 9
private const val COMPOUND = 10
private val ARRAYS = mapOf(7 to BYTE, 11 to INT, 12 to LONG)  // lists that say up front what they hold
private val KINDS =
    mapOf("\$byte" to BYTE, "\$short" to 2, "\$long" to LONG, "\$float" to 5, "\$byte_array" to 7, "\$int_array" to 11, "\$long_array" to 12)
private val KIND_NAMES = KINDS.entries.associate { (name, tag) -> tag to name }

/** Whole numbers become ints or longs, numbers with a point become doubles, and yes and no become bytes. */
fun writeNbt(data: Thing): ByteArray {
    val plain = ByteArrayOutputStream()
    DataOutputStream(plain).run {
        writeByte(COMPOUND)
        writeUTF("")
        payload(data, COMPOUND)
    }
    return packed(plain.toByteArray())
}

/** Gzip without a time stamp, so the same mod always gives the same file. */
private fun packed(plain: ByteArray): ByteArray {
    val out = ByteArrayOutputStream()
    out.write(byteArrayOf(0x1f, 0x8b.toByte(), 8, 0, 0, 0, 0, 0, 2, 0xff.toByte()))
    val packer = Deflater(Deflater.BEST_COMPRESSION, true).apply { setInput(plain); finish() }
    val part = ByteArray(8192)
    while (!packer.finished()) out.write(part, 0, packer.deflate(part))
    packer.end()
    for (number in listOf(CRC32().apply { update(plain) }.value.toInt(), plain.size)) repeat(4) { out.write(number ushr (8 * it)) }
    return out.toByteArray()
}

/** The kind that `{"$byte": 1}` and the like name. */
private fun kindIn(value: Any?): String? = (value as? Map<*, *>)?.keys?.singleOrNull()?.toString()?.takeIf { it in KINDS }

private fun tagOf(value: Any?): Int = when (value) {
    is Map<*, *> -> kindIn(value)?.let(KINDS::getValue) ?: COMPOUND
    is Boolean -> BYTE
    is Int -> INT
    is Long, is BigInteger -> LONG
    is Number -> DOUBLE
    is String -> TEXT
    is List<*> -> LIST
    else -> throw IllegalArgumentException("Minecraft can't save $value")
}

private fun DataOutputStream.payload(given: Any?, tag: Int) {
    val kind = kindIn(given)
    val value = if (kind == null) given else (given as Map<*, *>)[kind]
    fun whole(least: Long, most: Long): Long {
        val number = when (value) {
            is Boolean -> if (value) 1L else 0L
            is Int, is Long -> (value as Number).toLong()
            else -> null
        }
        return number?.takeIf { it in least..most } ?: throw IllegalArgumentException("$value isn't a number that fits here")
    }
    fun point(): Double = when (value) {
        is Boolean -> if (value) 1.0 else 0.0
        is Number -> value.toDouble()
        else -> throw IllegalArgumentException("$value isn't a number that fits here")
    }
    when (tag) {
        BYTE -> writeByte(whole(-128, 127).toInt())
        2 -> writeShort(whole(-32768, 32767).toInt())
        INT -> writeInt(whole(Int.MIN_VALUE.toLong(), Int.MAX_VALUE.toLong()).toInt())
        LONG -> writeLong(whole(Long.MIN_VALUE, Long.MAX_VALUE))
        5 -> writeFloat(point().toFloat().also { require(it.isFinite() || !point().isFinite()) { "$value isn't a number that fits here" } })
        DOUBLE -> writeDouble(point())
        TEXT -> text(value as String)
        in ARRAYS -> {
            require(value is List<*>) { "$kind needs a list of numbers, got $value" }
            writeInt(value.size)
            value.forEach { payload(it, ARRAYS.getValue(tag)) }
        }
        LIST -> {
            val tags = (value as List<*>).map(::tagOf).toSet()
            require(tags.size < 2 || tags.all { it in listOf(INT, LONG, DOUBLE) }) { "Everything in a saved list has to be of the same kind" }
            val inside = tags.maxOrNull() ?: 0
            writeByte(inside)
            writeInt(value.size)
            value.forEach { payload(it, inside) }
        }
        else -> {
            for ((name, part) in value as Map<*, *>) {
                writeByte(tagOf(part))
                text(name.toString())
                payload(part, tagOf(part))
            }
            writeByte(0)
        }
    }
}

private fun DataOutputStream.text(text: String) = try {
    writeUTF(text)
} catch (error: IOException) {
    throw IllegalArgumentException("Minecraft can't save a text this long", error)
}

/** Reads a file, packed or not. Writing the result gives every value the kind it had. */
@Suppress("UNCHECKED_CAST")
fun readNbt(data: ByteArray): Thing = try {
    val packed = data.size > 1 && data[0] == 0x1f.toByte() && data[1] == 0x8b.toByte()
    val plain = if (packed) GZIPInputStream(ByteArrayInputStream(data)).readAllBytes() else data
    DataInputStream(ByteArrayInputStream(plain)).run {
        if (readByte().toInt() != COMPOUND) throw IOException()
        readUTF()
        plain(COMPOUND) as Thing
    }
} catch (error: IOException) {
    throw IllegalArgumentException("This isn't one of Minecraft's NBT files", error)
} catch (error: StackOverflowError) {
    throw IllegalArgumentException("This isn't one of Minecraft's NBT files", error)
}

private fun DataInputStream.value(tag: Int): Any {
    val value = plain(tag)
    val name = KIND_NAMES[tag] ?: return value
    // Numbers too big for an int are longs without being told
    return if (value is Long && value !in Int.MIN_VALUE..Int.MAX_VALUE) value else mapOf(name to value)
}

private fun DataInputStream.plain(tag: Int): Any = when (tag) {
    BYTE -> readByte().toInt()
    2 -> readShort().toInt()
    INT -> readInt()
    LONG -> readLong()
    5 -> readFloat().toDouble()
    DOUBLE -> readDouble()
    TEXT -> readUTF()
    in ARRAYS -> List(count()) { plain(ARRAYS.getValue(tag)) }
    LIST -> {
        val inside = readByte().toInt()
        val count = count()
        if (inside == 0) emptyList<Any>() else buildList { repeat(count) { add(value(inside)) } }
    }
    COMPOUND -> buildMap<String, Any> {
        while (true) {
            val inside = readByte().toInt()
            if (inside == 0) break
            put(readUTF(), value(inside))
        }
    }
    else -> throw IOException()
}

private fun DataInputStream.count() = readInt().also { if (it > available()) throw IOException() }.coerceAtLeast(0)

// Data written as text, such as {Charge:5}

private const val POINT = "[-+]?(?:[0-9]+[.]?|[0-9]*[.][0-9]+)(?:e[-+]?[0-9]+)?"
private val WORDS = Regex("[0-9A-Za-z_.+-]*")
private const val TOO_DEEP = "it goes too many levels deep"  // Minecraft stops at 512
private val TEXT_ARRAYS = mapOf("B" to "byte", "L" to "long", "I" to "int")

/** Refuses text that Minecraft can't read as data, with the reason. Follows its TagParser step by step. */
fun checkSnbt(text: String) = try {
    TextReader(text).whole()
} catch (error: StackOverflowError) {
    throw IllegalArgumentException(TOO_DEEP, error)
}

/** What Minecraft takes a word without quotes for. */
private fun textKind(word: String): String {
    fun fits(pattern: String) = Regex(pattern, RegexOption.IGNORE_CASE).matches(word)
    if (fits(POINT + "f")) return "float"
    for ((suffix, name, bits) in listOf(Triple("b", "byte", 8), Triple("l", "long", 64), Triple("s", "short", 16), Triple("", "int", 32))) {
        if (!fits("[-+]?(?:0|[1-9][0-9]*)$suffix")) continue
        // Too big for its kind, and it is a word after all
        val digits = word.dropLast(suffix.length)
        return if (digits.length < 25 && BigInteger(digits).bitLength() < bits) name else "string"
    }
    if (fits(POINT + "d") || fits("[-+]?(?:[0-9]+[.]|[0-9]*[.][0-9]+)(?:e[-+]?[0-9]+)?")) return "double"
    return if (word.lowercase() in listOf("true", "false")) "byte" else "string"
}

private class TextReader(private val text: String) {
    private var at = 0
    private var depth = 0

    fun whole() {
        compound()
        space()
        if (at < text.length) fail("nothing more")
    }

    private fun fail(expected: String): Nothing {
        val rest = text.substring(at.coerceAtMost(text.length)).take(10)
        throw IllegalArgumentException("expected $expected " + if (rest.isEmpty()) "at the end" else "at ${quoted(rest)}")
    }

    private fun peek() = text.getOrNull(at)?.toString().orEmpty()

    // Java doesn't count the spaces that hold words together
    private fun space() {
        while (at < text.length && Character.isWhitespace(text[at])) at++
    }

    private fun take(sign: String) {
        space()
        if (peek() != sign) fail(sign)
        at++
    }

    private fun comma(then: String): Boolean {
        space()
        if (peek() != ",") return false
        at++
        space()
        if (peek().isEmpty()) fail(then)
        return true
    }

    private fun quote() {
        val quote = peek()
        at++
        while (peek() != quote) {
            val sign = peek()
            if (sign.isEmpty()) fail("a closing $quote")
            at++
            if (sign == "\\") {
                if (peek() !in listOf(quote, "\\")) fail("$quote or \\ after a \\")
                at++
            }
        }
        at++
    }

    private fun word() = WORDS.matchAt(text, at)!!.value.also { at += it.length }

    /** Reads one value, and tells its kind. */
    private fun value(): String {
        space()
        return when (peek()) {
            "{" -> "compound".also { compound() }
            "[" -> list()
            "\"", "'" -> "string".also { quote() }
            else -> textKind(word().ifEmpty { fail("a value") })
        }
    }

    private fun enter(sign: String) {
        take(sign)
        space()
        require(++depth <= 512) { TOO_DEEP }
    }

    private fun compound() {
        enter("{")
        while (peek() !in listOf("", "}")) {
            val start = at
            val empty = if (peek() in listOf("\"", "'")) {
                quote()
                at == start + 2
            } else {
                word().isEmpty()
            }
            if (empty) {
                at = start
                fail("a name")
            }
            take(":")
            value()
            if (!comma("a name")) break
        }
        take("}")
        depth--
    }

    private fun list(): String {
        var array = text.getOrNull(at + 1)?.toString().orEmpty()
        if (text.getOrNull(at + 2) != ';' || array in listOf("\"", "'")) array = ""
        enter("[")
        var kind: String? = null
        if (array.isNotEmpty()) {
            kind = TEXT_ARRAYS[array] ?: fail("B, I or L")
            at += 2
            space()
        }
        while (peek() != "]") {
            val start = at
            val found = value()
            kind = kind ?: found
            if (found != kind) {
                at = start
                fail("another $kind, not a $found,")
            }
            if (!comma("a value")) break
        }
        take("]")
        depth--
        return if (array.isEmpty()) "list" else "$array array"
    }
}
