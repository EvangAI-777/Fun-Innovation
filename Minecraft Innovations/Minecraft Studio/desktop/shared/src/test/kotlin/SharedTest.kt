package mcstudio.desktop

import mcstudio.export.TARGETS
import mcstudio.export.export
import mcstudio.model.ModProject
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
        assertEquals("""{"a \"b\"\n": 1}""", Json.show(mapOf("a \"b\"\n" to 1)))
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
    fun `new things work as they are, and are added once`() {
        val mod = OpenMod(ModProject.read(mapOf("mod_id" to "gems", "name" to "Gems")).data())
        var count = 0
        for ((group, kind) in KINDS) for (template in kind.templates) {
            val pick = mod.add(group, " new_$template ", template)
            assertEquals("new_$template", OpenMod.nameOf(mod.thing(pick)))
            assertEquals("Add ${kind.name} new_$template", mod.undoLabel)
            count++
            assertFailsWith<IllegalArgumentException> { mod.add(group, "new_$template", template) }
            assertFailsWith<IllegalArgumentException> { mod.add(group, "Not good!", template) }
        }
        assertEquals("The mod already has an item called new_plain", assertFailsWith<IllegalArgumentException> { mod.add("items", "new_plain", "plain") }.message)
        System.getenv("ADDED")?.let { OpenMod(mod.mod).save(java.nio.file.Path.of(it)) }
        for (target in TARGETS.keys) export(ModProject.read(mod.mod), target)
        repeat(count) { mod.undo() }
        assertFalse(mod.modified)
    }

    @Test
    fun `a new mod starts empty`() {
        val mod = OpenMod.new(OpenMod.idFor(" Shiny Things! "), " Shiny Things! ")
        assertEquals(listOf("shiny_things", "Shiny Things!"), listOf(mod.mod["mod_id"], mod.name))
        assertTrue(mod.modified, "it isn't in any file yet")
        mod.add("blocks", "ruby_ore", "ore")
        mod.undo()
        for (target in TARGETS.keys) export(ModProject.read(mod.mod), target)
        assertFailsWith<IllegalArgumentException> { OpenMod.new("4 eggs", "4 eggs") }
    }

    @Test
    fun `lists and maps can be changed`() {
        val mod = OpenMod.example()
        val before = mod.mod
        val goals = mod.thing(hound)["goals"] as List<*>
        val new = mod.add(hound, listOf("goals"))
        assertEquals(listOf("goals", goals.size), new)
        mod.set(hound, new + "goal_type", "panic")
        mod.set(hound, new + "priority", "12")
        assertEquals(goals + mapOf("goal_type" to "panic", "priority" to 12), mod.thing(hound)["goals"])
        mod.remove(hound, new)
        assertEquals(goals, mod.thing(hound)["goals"])
        repeat(4) { mod.undo() }
        assertEquals(before, mod.mod)

        val item = mod.add("items", "pie", "plain")
        assertFailsWith<IllegalArgumentException> { mod.set(item, listOf("food", "nutrition"), "5") }
        assertTrue(mod.properties(item).first { it.name == "food" }.run { grows && !holds && !editable && !goes })
        mod.add(item, listOf("food"))
        mod.set(item, listOf("food", "nutrition"), "7")
        assertEquals(listOf<Any>("food", "nutrition"), mod.properties(item, setOf(listOf("food"))).first { it.name == "nutrition" }.way)
        assertTrue(mod.properties(item).first { it.name == "food" }.goes)
        mod.remove(item, listOf("food"))
        assertNull(mod.thing(item)["food"])
        assertFailsWith<IllegalArgumentException> { mod.remove(item, listOf("item_id")) }

        val recipe = mod.add("recipes", "box", "crafting_shaped")
        assertFailsWith<IllegalArgumentException> { mod.add(recipe, listOf("key")) }
        assertFailsWith<IllegalArgumentException> { mod.add(recipe, listOf("key"), "#") }
        mod.add(recipe, listOf("key"), "P")
        mod.set(recipe, listOf("key", "P"), "#minecraft:planks")
        assertEquals(mapOf("#" to "minecraft:stick", "P" to "#minecraft:planks"), mod.thing(recipe)["key"])
        mod.add(Pick(), listOf("authors"))
        mod.set(Pick(), listOf("authors", 2), "Chicken")
        assertEquals(listOf("Charlie", "Claude", "Chicken").takeLast(1), (mod.mod["authors"] as List<*>).takeLast(1))
    }

    /** Whatever says it can grow does, and whatever says it can go does. Undo brings all of it back. */
    @Test
    fun `every button in the properties works`() {
        val mod = OpenMod.example()
        val before = mod.mod
        val wrong = mutableListOf<String>()
        var tried = 0
        for (pick in listOf(Pick()) + GROUPS.values.flatMap { group -> mod.things(group).indices.map { Pick(group, it) } }) {
            val open = mutableSetOf<Way>()
            while (true) if (!open.addAll(mod.properties(pick, open).filter { it.holds && it.way.last() != "blocks" }.map { it.way })) break
            for (row in mod.properties(pick, open)) {
                fun attempt(what: String, action: () -> Unit) {
                    tried++
                    try {
                        action()
                        check(mod.undo() != null) { "nothing happened" }
                    } catch (error: Exception) {
                        wrong += "$what ${row.way} of $pick ${OpenMod.nameOf(mod.thing(pick))}: $error"
                    }
                    if (mod.mod != before) wrong += "$what ${row.way} of $pick stays after undo"
                }
                if (row.grows) attempt("add to") { mod.add(pick, row.way, if (row.asks) row.names.firstOrNull() ?: "zz" else null) }
                if (row.goes) attempt("take out") { mod.remove(pick, row.way) }
            }
        }
        println("$tried buttons")
        assertEquals("", wrong.groupBy { it.replace(Regex("\\d+| of Pick.*?:"), "") }.values.joinToString("\n") { "${it.size}x ${it[0]}" })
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

    @Test
    fun `shortcuts can be anybody's own`() {
        val start = Shortcuts()
        assertEquals(Action.SAVE, start.action("Ctrl+S"))
        assertEquals(Action.entries.size, start.keys.values.toSet().size)
        for (action in Action.entries) assertEquals(start, start.change(action, action.start))
        val mine = start.change(Action.SAVE, "F2").change(Action.EXPORT, "Ctrl+S").change(Action.TURN, null)
        assertEquals(listOf(Action.SAVE, Action.EXPORT, null), listOf("F2", "Ctrl+S", "Ctrl+T").map(mine::action))
        assertEquals(mine, Shortcuts.parse(mine.toString()))
        for (wrong in listOf("S", "Shift+S", "Ctrl+Alt+Q", "Ctrl+C", "Alt+F4", "Ctrl+O")) assertFailsWith<IllegalArgumentException>(wrong) { start.change(Action.SAVE, wrong) }
        assertEquals("Ctrl+O is already for Open", assertFailsWith<IllegalArgumentException> { start.change(Action.SAVE, "Ctrl+O") }.message)
        for (broken in listOf("", ";;", "SAVE", "FLY=Ctrl+F")) assertEquals(start, Shortcuts.parse(broken))
        // Something new since the last time doesn't take keys away
        assertEquals(mapOf(Action.OPEN to "Ctrl+S"), Shortcuts.parse("OPEN=Ctrl+S").keys.filterValues { it in listOf("Ctrl+S", "Ctrl+O") })
        assertEquals("Ctrl+Shift+A", Shortcuts.name('A'.code, ctrl = true, alt = false, shift = true))
        assertEquals("F12", Shortcuts.name(java.awt.event.KeyEvent.VK_F12, ctrl = false, alt = false, shift = false))
        assertEquals(null, Shortcuts.name(java.awt.event.KeyEvent.VK_CONTROL, ctrl = true, alt = false, shift = false))
    }
}
