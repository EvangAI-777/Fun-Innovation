package mcstudio.desktop

import java.nio.file.Files
import kotlin.io.path.readText
import kotlin.test.*

class SharedTest {
    private val hound = OpenMod.example().let { mod -> Pick("entities", mod.things("entities").indexOfFirst(::huntsChickens)) }

    @Test
    fun `json comes back the same`() {
        val text = """{"a":[1,-2.5,true,null,"é \"\\\n\u0041"],"b":{},"c":[]}"""
        val read = Json.read(text)
        assertEquals(mapOf("a" to listOf(1, -2.5, true, null, "é \"\\\nA"), "b" to emptyMap<String, Any>(), "c" to emptyList<Any>()), read)
        assertEquals(read, Json.read(Json.write(read)))
    }

    @Test
    fun `json looks like the one Python writes`() {
        for (number in listOf("0", "-7", "1.5", "250.0", "0.0001", "1e-05", "1.5e-07", "9999999999999998.0", "1e+16", "3.25e+300", "-0.0", "99999999999999999999", "5e-324", "1e-323", "1.5e-323", "-2e-323", "4.94e-322", "2.2250738585072014e-308"))
            assertEquals(number, Json.write(Json.read(number)))
        assertEquals("\"\\u00e9\\ud83d\\udc14\\t\\n\\u007f\\u0001\\\"\\\\/\"", Json.write("é🐔\t\n\u007f\u0001\"\\/"))
        assertEquals("""{"a": [1, "é", null, "two\nlines"]}""", Json.show(mapOf("a" to listOf(1, "é", null, "two\nlines"))))
    }

    @Test
    fun `broken json says where`() {
        for (text in listOf("", "{", "[1,]", "{\"a\" 1}", "[01]", "\"a", "[1] 2", "nope", "\"\\u12\"", "\"\\u12"))
            assertFailsWith<IllegalArgumentException>(text) { Json.read(text) }
        assertContains(assertFailsWith<IllegalArgumentException> { Json.read("{\n\"a\": 1,\n}") }.message!!, "Line 3")
    }

    @Test
    fun `saving changes nothing in the file`() {
        val file = Files.createTempFile("mod", ".json")
        val mod = OpenMod.example()
        mod.save(file)
        assertEquals(mod.mod, OpenMod.open(file).mod)
        assertEquals(resource("example_mod.json").trimEnd(), file.readText().trimEnd())
        Files.delete(file)
    }

    @Test
    fun `change, undo and redo`() {
        val mod = OpenMod.example()
        val old = mod.thing(hound)["height"]
        mod.set(hound, "height", "2.5")
        assertEquals(2.5, mod.thing(hound)["height"])
        assertTrue(mod.modified)
        assertEquals(mod.undo(), mod.redoLabel)
        assertEquals(old, mod.thing(hound)["height"])
        assertFalse(mod.modified)
        mod.redo()
        assertEquals(2.5, mod.thing(hound)["height"])
        mod.set(Pick(), "name", "Chicken Rescue")
        assertEquals("Chicken Rescue", mod.name)
        assertNull(mod.redoLabel)
    }

    @Test
    fun `line breaks survive a one-line field`() {
        val mod = OpenMod.example()
        val text = mod.properties(Pick()).first { it.name == "description" }.text
        assertFalse('\n' in text)
        mod.set(Pick(), "description", "$text!")
        assertEquals("${OpenMod.example().mod["description"]}!", mod.mod["description"])
    }

    @Test
    fun `whole numbers can be of any size`() {
        val mod = OpenMod(mapOf("mod_id" to "gems", "blocks" to listOf(mapOf("block_id" to "gem", "hardness" to 5000000000))))
        val gem = Pick("blocks", 0)
        for ((text, number) in listOf("6000000000" to 6000000000, "99999999999999999999" to "99999999999999999999".toBigInteger(), "3" to 3)) {
            assertTrue(mod.properties(gem).first { it.name == "hardness" }.editable)
            mod.set(gem, "hardness", text)
            assertEquals(number, mod.thing(gem)["hardness"])
        }
    }

    @Test
    fun `wrong values are refused`() {
        val mod = OpenMod.example()
        for ((name, text) in listOf("height" to "tall", "height" to "NaN", "height" to "-1", "goals" to "none"))
            assertFailsWith<IllegalArgumentException> { mod.set(hound, name, text) }
        assertFalse(mod.modified)
        assertFalse(mod.properties(hound).first { it.name == "entity_id" }.editable)
    }

    @Test
    fun `everything has properties and a picture`() {
        val mod = OpenMod.example()
        for (group in GROUPS.values) mod.things(group).forEachIndexed { i, thing ->
            val pick = Pick(group, i)
            assertTrue(mod.properties(pick).isNotEmpty())
            assertNotEquals("null", OpenMod.nameOf(thing), group)
            if (group in listOf("entities", "structure_pieces", "particles")) assertIsNot<Picture.Nothing>(pictureOf(mod, pick, 1))
        }
        assertTrue(huntsChickens(mod.thing(hound)))
        assertTrue((pictureOf(mod, Pick(), 0) as Picture.Shapes).shapes.size > 1000)
    }

    @Test
    fun `panels move to other sides`() {
        val moved = Layout().move(Panel.OUTPUT, Side.LEFT)
        assertEquals(listOf(Panel.EXPLORER, Panel.OUTPUT), moved.at(Side.LEFT))
        assertEquals(emptyList(), moved.at(Side.BOTTOM))
        assertEquals(Layout(), Layout().move(Panel.EXPLORER, Side.LEFT))
        assertEquals("EXPLORER,OUTPUT;PROPERTIES;", moved.toString())
        assertEquals(moved, Layout.parse(moved.toString()))
        for (broken in listOf("", ";;", "EXPLORER;PROPERTIES", "EXPLORER,EXPLORER;PROPERTIES;OUTPUT")) assertEquals(Layout(), Layout.parse(broken))
        assertEquals(listOf(Side.LEFT, Side.RIGHT, Side.BOTTOM, null), listOf(0.1 to 0.5, 0.9 to 0.5, 0.1 to 0.9, 0.5 to 0.5).map { (x, y) -> Layout.sideAt(x, y) })
    }
}
