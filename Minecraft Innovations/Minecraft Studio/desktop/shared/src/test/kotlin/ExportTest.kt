package mcstudio.desktop

import mcstudio.export.TARGETS
import mcstudio.export.export
import mcstudio.model.ModProject
import mcstudio.model.Thing
import java.security.MessageDigest
import java.util.HexFormat
import java.util.zip.GZIPInputStream
import javax.imageio.ImageIO
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** `tools/save_exports.py` had Python export these mods. */
class ExportTest {
    private val mods = cases()
    private val example = Json.read(ExportTest::class.java.getResource("/example_mod.json")!!.readText()) as Thing

    private fun hash(content: ByteArray) = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(content))

    /** A text as it is, and anything else by what is in it. How well a file is packed doesn't matter. */
    private fun shown(path: String, content: ByteArray): String = when (path.substringAfterLast('.')) {
        "png" -> ImageIO.read(content.inputStream()).run {
            val pixels = getRGB(0, 0, width, height, null, 0, width).flatMap { listOf(it shr 16, it shr 8, it, it shr 24).map(Int::toByte) }
            "#" + hash("$width $height ".toByteArray() + pixels.toByteArray())
        }
        "nbt" -> "#" + hash(GZIPInputStream(content.inputStream()).readBytes())
        "ogg" -> "#" + hash(content)
        else -> content.decodeToString()
    }

    /** What is different, or null. */
    private fun difference(row: Thing): String? {
        val mod = if (row["mod"] == "example") example else mods[row["mod"] as Int]["mod"] as Thing
        val refused = row["refused"]
        val files = try {
            export(ModProject.read(mod + ("mc_version" to row["version"])), row["target"] as String).all
        } catch (error: IllegalArgumentException) {
            val words = error.message!!
            val right = words == refused || "null" in row && NOTHING in words
            return if (right) null else "Kotlin says $words\n  Python ${refused ?: "exports it"}"
        }
        if (refused != null) return "Kotlin exports it\n  Python says $refused"
        val ours = files.mapValues { (path, content) -> shown(path, content) }.toSortedMap()
        if ("tree" in row) {
            val same = hash(ours.entries.joinToString("\u0000") { "${it.key}\u0000${it.value}" }.toByteArray()).startsWith(row["tree"] as String)
            return if (same) null else "Different files. Save them with --files to see where"
        }
        @Suppress("UNCHECKED_CAST") val theirs = row["files"] as Map<String, String>
        val path = (theirs.keys + ours.keys).find { theirs[it] != ours[it] } ?: return null
        val (python, kotlin) = listOf(theirs, ours).map { it[path]?.lines() ?: listOf("no file") }
        val line = python.indices.find { python[it] != kotlin.getOrNull(it) } ?: python.size
        return "$path, line ${line + 1}\n  Python: ${python.getOrNull(line)}\n  Kotlin: ${kotlin.getOrNull(line)}"
    }

    /** EXPORTS can name a file with more in it. It needs the MODS it was made from. */
    @Test
    fun `Python and Kotlin export the same files`() {
        var count = 0
        val targets = mutableSetOf<Any?>()
        val wrong = linkedMapOf<String, MutableList<String>>()
        saved("EXPORTS", "exports.json.gz").bufferedReader().forEachLine { line ->
            @Suppress("UNCHECKED_CAST") val row = Json.read(line) as Thing
            count++
            targets += row["target"]
            val what = try {
                difference(row)
            } catch (error: Exception) {
                "$error at ${error.stackTrace.find { "mcstudio" in it.className }}"
            }
            if (what != null) wrong.getOrPut(what) { mutableListOf() } += "mod ${row["mod"]} for ${row["target"]} ${row["version"]}"
        }
        println("$count exports")
        assertEquals<Set<Any?>>(TARGETS.keys, targets)
        assertTrue(wrong.isEmpty(), wrong.entries.take(20).joinToString("\n") { (what, where) -> "${where.size}x, such as ${where[0]}: $what" })
    }

    @Test
    fun `odd texts and huge pictures still make a project`() {
        val screens = example["screens"] as List<*>
        val image = mapOf("widget_type" to "image", "x" to 0, "y" to 0, "width" to 2000000, "height" to 1, "texture" to "huge")
        val screen = (screens[0] as Thing).let { it + ("widgets" to (it["widgets"] as List<*>) + image) }
        val files = export(ModProject.read(example + mapOf("name" to "Two\r\nlines", "screens" to listOf(screen) + screens.drop(1))), "fabric")
        val picture = files.all.entries.single { it.key.endsWith("textures/gui/huge.png") }.value
        assertEquals(1024, ImageIO.read(picture.inputStream()).width)
        assertTrue(files.all.filterKeys { it.endsWith(".java") }.values.any { "Initializing Two\\r\\nlines" in it.decodeToString() })
        assertTrue(files.all.filterKeys { it.endsWith(".java") }.values.none { '\r' in it.decodeToString() })
    }
}
