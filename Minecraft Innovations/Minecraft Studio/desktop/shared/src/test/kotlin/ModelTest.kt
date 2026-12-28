package mcstudio.desktop

import mcstudio.model.*
import java.io.File
import java.nio.file.Files
import java.util.zip.GZIPInputStream
import kotlin.io.path.readText
import kotlin.test.*

class ModelTest {
    private fun saved(mod: Any?) = Json.write(ModProject.read(mod).data())

    @Test
    fun `the example comes out letter for letter`() {
        val file = Files.createTempFile("mod", ".json")
        val mod = ModProject.read(Json.read(resource("example_mod.json")))
        mod.save(file)
        assertEquals(resource("example_mod.json"), file.readText())
        assertEquals(mod, ModProject.load(file))
        Files.delete(file)
    }

    /** `tools/save_mods.py` asked Python what becomes of each of these mods. Python lets nulls pass that mean nothing, and here they're refused. */
    @Test
    fun `Python and Kotlin agree on every mod`() {
        val bare = ModProject.read(mapOf("mod_id" to "gems", "name" to "Gems")).data()
        val wrong = cases().mapNotNull { case ->
            val refused = case["refused"]
            val got = try {
                saved(case["mod"])
            } catch (error: IllegalArgumentException) {
                error
            }
            val words = (got as? IllegalArgumentException)?.message
            val right = when {
                "null" in case && words != null && NOTHING in words -> true
                refused == null -> got == Json.write(bare + case["saved"] as Thing)
                else -> words != null && refused.toString().substringBefore(" are damaged (") in words
            }
            if (right) null else "${Json.show(case["mod"])}\n  Python: ${refused ?: Json.show(case["saved"])}\n  Kotlin: $got"
        }
        assertTrue(wrong.isEmpty(), "${wrong.size} are different:\n${wrong.take(5).joinToString("\n")}")
    }

    @Test
    fun `a wrong value says which one it is`() {
        fun words(vararg block: Pair<String, Any?>) = assertFailsWith<IllegalArgumentException> { Block.read(mapOf(*block)) }.message
        assertEquals("There is no block_id for a block", words("luminance" to 3))
        assertEquals("The luminance of a block has to be a whole number, got \"bright\"", words("block_id" to "gem", "luminance" to "bright"))
        assertEquals("The luminance of a block has to be a smaller number, got 5000000000", words("block_id" to "gem", "luminance" to 5000000000))
        assertEquals("The material of a block has to be one of stone, wood", words("block_id" to "gem", "material" to null)!!.substringBefore(", dirt"))
        assertEquals("The luminance of a block has to be a whole number, got null", words("block_id" to "gem", "luminance" to null))
        assertContains(words("block_id" to "gem", "material" to "cheese")!!, "has to be one of stone, wood, dirt")
        assertFailsWith<IllegalArgumentException> { ModProject.read(listOf(1)) }
    }
}

/** What Kotlin says about a null that Python lets pass. */
internal val NOTHING = Regex("null|There is no ")

/** The mods that `tools/save_mods.py` saved. MODS can name a bigger file, made with --all. */
@Suppress("UNCHECKED_CAST")
internal fun cases() = Json.read(saved("MODS", "mods.json.gz").use { it.readBytes().decodeToString() }) as List<Thing>

/** A file of the tests, or the one that somebody names instead. */
internal fun saved(variable: String, name: String) =
    GZIPInputStream(System.getenv(variable)?.let { File(it).inputStream() } ?: ModelTest::class.java.getResourceAsStream("/$name")!!)
