package mcstudio.desktop

import java.util.prefs.Preferences

enum class Panel(val title: String) { EXPLORER("Explorer"), PROPERTIES("Properties"), OUTPUT("Output") }

enum class Side { LEFT, RIGHT, BOTTOM }

/** Where the panels are, around the picture. Drag one by its title to another side; panels on the same side share it. */
data class Layout(val sides: Map<Side, List<Panel>> = START) {
    fun at(side: Side): List<Panel> = sides[side].orEmpty()

    fun move(panel: Panel, to: Side): Layout =
        if (panel in at(to)) this else Layout(Side.entries.associateWith { side -> at(side) - panel + if (side == to) listOf(panel) else emptyList() })

    /** Such as "EXPLORER,OUTPUT;PROPERTIES;", side by side. */
    override fun toString() = Side.entries.joinToString(";") { side -> at(side).joinToString(",") }

    /** For the next time a window opens. */
    fun remember() = place.put("panels", toString())

    companion object {
        private val place get() = Preferences.userRoot().node("mcstudio/desktop")

        fun remembered(): Layout = parse(place.get("panels", ""))

        /** Reads what toString wrote. Anything else gives the usual places. */
        fun parse(text: String): Layout {
            val sides = text.split(";").map { side -> side.split(",").mapNotNull { name -> Panel.entries.find { it.name == name } } }
            val every = sides.size == Side.entries.size && sides.flatten().sorted() == Panel.entries.toList()
            return if (every) Layout(Side.entries.zip(sides).toMap()) else Layout()
        }

        private val START = mapOf(Side.LEFT to listOf(Panel.EXPLORER), Side.RIGHT to listOf(Panel.PROPERTIES), Side.BOTTOM to listOf(Panel.OUTPUT))

        /** The side that a point in the window belongs to, from 0 to 1 both ways. Null is the picture in the middle. */
        fun sideAt(x: Double, y: Double): Side? = when {
            y > 0.72 -> Side.BOTTOM
            x < 0.28 -> Side.LEFT
            x > 0.72 -> Side.RIGHT
            else -> null
        }
    }
}

/** The colors of the window, as 0xRRGGBB. */
enum class Theme(
    val panel: Int, val field: Int, val raised: Int, val line: Int, val text: Int, val soft: Int, val accent: Int, val sky: Int,
    val error: Int,
) {
    DARK(0x25282D, 0x1B1D21, 0x363B42, 0x3A3F46, 0xE6E8EA, 0x9AA1A9, 0x3C8DDE, 0xBCD7EE, 0xFF7B72),
    LIGHT(0xF5F6F8, 0xFFFFFF, 0xE3E6EA, 0xCBD0D6, 0x1F2328, 0x66707B, 0x2473C2, 0xD5E8F7, 0xC62828);

    val other get() = if (this == DARK) LIGHT else DARK
}

fun hex(color: Int) = "#%06x".format(color)
