package mcstudio.desktop

import java.util.zip.CRC32
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** A box in the world. */
class Box(val x1: Double, val y1: Double, val z1: Double, val x2: Double, val y2: Double, val z2: Double, val color: Int) {
    fun moved(x: Double, y: Double, z: Double) = Box(x1 + x, y1 + y, z1 + z, x2 + x, y2 + y, z2 + z, color)
}

/** A flat shape with four corners to fill: x goes right and y goes down, like on a screen. */
class Shape(val xs: DoubleArray, val ys: DoubleArray, val color: Int)

/** Where to draw: how big a block is, and where the middle of the world goes. */
class View(val size: Double, val right: Double, val down: Double)

private val WIDE = sqrt(3.0) / 2

fun across(x: Double, z: Double) = (x - z) * WIDE

fun down(x: Double, y: Double, z: Double) = (x + z) / 2 - y

fun shade(color: Int, light: Double): Int =
    listOf(16, 8, 0).sumOf { min(255, ((color shr it and 255) * light).roundToInt()) shl it }

/** One color over another. */
fun mix(front: Int, behind: Int, alpha: Double): Int =
    listOf(16, 8, 0).sumOf { ((front shr it and 255) * alpha + (behind shr it and 255) * (1 - alpha)).roundToInt() shl it }

private val COLORS = mapOf(
    "grass_block" to 0x6EA84E, "dirt" to 0x7E5A3A, "dirt_path" to 0xA98B4F, "stone" to 0x808080, "stone_bricks" to 0x8A8A88,
    "cobblestone" to 0x7A7A7A, "chest" to 0xA8701F, "crafter" to 0x7C6B66, "rail" to 0x8F7B5E, "powered_rail" to 0xC79A2C,
    "glass" to 0xC4E4EC, "water" to 0x3F64D8, "lava" to 0xE8641A, "torch" to 0xFFD75E, "lantern" to 0xE8A13C,
)
private val FAMILIES = listOf(
    "dark_oak" to 0x4A3118, "spruce" to 0x6F5130, "birch" to 0xC6B77E, "jungle" to 0xA2734F, "acacia" to 0xAB5B32, "oak" to 0xA38551,
    "leaves" to 0x4E8A33, "sandstone" to 0xD9CC98, "deepslate" to 0x4C4C52, "stone" to 0x808080, "copper" to 0xC06C50, "gold" to 0xF7D23E,
)
private val LOW = mapOf("rail" to 0.1, "powered_rail" to 0.1, "dirt_path" to 0.94, "chest" to 0.88)
private val THIN = Regex("(.*_)?(sign|torch|lantern|fence|fence_gate|wall|chain|bars)")

private fun shortName(state: String) = state.substringBefore('[').substringAfterLast(':')

/** A color for anything with a name. What we don't know gets one of its own, always the same. */
fun colorOf(state: String): Int {
    val name = shortName(state)
    COLORS[name]?.let { return it }
    FAMILIES.find { it.first in name }?.let { return it.second }
    val number = CRC32().apply { update(name.toByteArray()) }.value
    return java.awt.Color.HSBtoRGB(number % 360 / 360f, 0.45f + number / 360 % 20 / 100f, 0.72f) and 0xFFFFFF
}

/** The sides of a box that can be seen from here. */
private fun faces(b: Box, top: Boolean = true, east: Boolean = true, south: Boolean = true): List<Shape> = buildList {
    fun face(light: Double, vararg p: Double) {
        add(Shape(DoubleArray(4) { across(p[it * 3], p[it * 3 + 2]) }, DoubleArray(4) { down(p[it * 3], p[it * 3 + 1], p[it * 3 + 2]) }, shade(b.color, light)))
    }
    if (top) face(1.08, b.x1, b.y2, b.z1, b.x2, b.y2, b.z1, b.x2, b.y2, b.z2, b.x1, b.y2, b.z2)
    if (east) face(0.66, b.x2, b.y1, b.z1, b.x2, b.y2, b.z1, b.x2, b.y2, b.z2, b.x2, b.y1, b.z2)
    if (south) face(0.84, b.x1, b.y1, b.z2, b.x1, b.y2, b.z2, b.x2, b.y2, b.z2, b.x2, b.y1, b.z2)
}

/** A few loose boxes, such as a mob, from back to front. */
fun draw(boxes: List<Box>): List<Shape> = boxes.sortedBy { it.x1 + it.y1 + it.z1 + it.x2 + it.y2 + it.z2 }.flatMap { faces(it) }

data class Place(val x: Int, val y: Int, val z: Int)

/** Many blocks, without the ones that are hidden behind others. */
fun drawBlocks(blocks: Map<Place, String>, turns: Int = 0): List<Shape> {
    val boxes = HashMap<Place, Box>()
    val full = HashSet<Place>()
    for ((place, state) in blocks) {
        val name = shortName(state)
        if (name in setOf("air", "cave_air", "void_air", "structure_void")) continue
        var (x, y, z) = place
        repeat(turns.mod(4)) { x = -z.also { z = x } }
        val at = Place(x, y, z)
        val high = if (name.endsWith("_slab")) 0.5 else if (name.endsWith("_carpet")) 0.08 else LOW[name] ?: 1.0
        val thin = THIN.matches(name)
        val gap = if (thin) 0.35 else 0.0
        boxes[at] = Box(x + gap, y.toDouble(), z + gap, x + 1 - gap, y + if (thin) 0.9 else high, z + 1 - gap, colorOf(state))
        if (!thin && high == 1.0) full += at
    }
    val front = boxes.keys.maxOfOrNull { it.x } ?: 0
    return boxes.entries.sortedWith(compareBy({ (p, _) -> p.x + p.y + p.z }, { (p, _) -> p.x }, { (p, _) -> p.y })).flatMap { (p, box) ->
        // From this angle, a block hides exactly the ones on the line behind it
        if ((1..front - p.x).any { Place(p.x + it, p.y + it, p.z + it) in full }) emptyList()
        else faces(box, p.copy(y = p.y + 1) !in full, p.copy(x = p.x + 1) !in full, p.copy(z = p.z + 1) !in full)
    }
}

/** The view that fits everything into an area. */
fun fit(shapes: List<Shape>, wide: Double, high: Double): View {
    val left = shapes.minOf { it.xs.min() }
    val right = shapes.maxOf { it.xs.max() }
    val top = shapes.minOf { it.ys.min() }
    val bottom = shapes.maxOf { it.ys.max() }
    val size = min(wide * 0.92 / (right - left), high * 0.88 / (bottom - top))
    return View(size, wide / 2 - (left + right) / 2 * size, high / 2 - (top + bottom) / 2 * size)
}

/** The example's village, saved by the Python side, which works out which pieces a world gets. That part isn't in Kotlin yet. */
@Suppress("UNCHECKED_CAST")
val village: Map<Place, String> by lazy {
    val saved = Json.read(resource("village.json")) as Thing
    val names = saved["names"] as List<String>
    val numbers = saved["blocks"] as List<Long>
    numbers.chunked(4).associate { (x, y, z, name) -> Place(x.toInt(), y.toInt(), z.toInt()) to names[name.toInt()] }
}

class Dot(val x: Double, val y: Double, val z: Double, val color: Int, val alpha: Double)

/** The example's particles, 20 pictures a second, also saved by the Python side. */
@Suppress("UNCHECKED_CAST")
val sparkles: Map<String, List<List<Dot>>> by lazy {
    (Json.read(resource("sparkles.json")) as Map<String, List<List<Number>>>).mapValues { (_, frames) ->
        frames.map { frame -> frame.chunked(5).map { (x, y, z, color, alpha) -> Dot(x.toDouble(), y.toDouble(), z.toDouble(), color.toInt(), alpha.toDouble()) } }
    }
}

// --- Mobs ---

/** A stand-in for a mob on some grass. If it hunts chickens, there is one, and it hasn't noticed anything. */
fun meadow(entity: Thing): List<Shape> {
    val high = (entity["height"] as Number).toDouble()
    val color = colorOf(entity["entity_id"].toString())
    val kind = entity["base_class"].toString()
    val body = if (kind == "animal" || kind == "tamable_animal") animal(color, kind == "tamable_animal") else standing(color)
    val grow = high / body.maxOf { it.y2 }
    val mob = body.map { Box(it.x1 * grow, it.y1 * grow, it.z1 * grow, it.x2 * grow, it.y2 * grow, it.z2 * grow, it.color) }
    val chicken = huntsChickens(entity)
    val size = max(1.0, high)
    val ground = (0..1).flatMap { x -> (0..if (chicken) 2 else 1).map { z ->
        Box(x * size, -0.3, z * size, (x + 1) * size, 0.0, (z + 1) * size, if ((x + z) % 2 == 1) 0x6EA84E else 0x679F49)
    } }
    val shapes = draw(ground) + draw(mob.map {
        it.moved(size - (mob.minOf(Box::x1) + mob.maxOf(Box::x2)) / 2, 0.0, size - (mob.minOf(Box::z1) + mob.maxOf(Box::z2)) / 2)
    })
    return if (chicken) shapes + draw(CHICKEN.map { it.moved(size - 0.17, 0.0, 2.25 * size) }) else shapes
}

fun huntsChickens(entity: Thing): Boolean = (entity["goals"] as? List<*>).orEmpty().any { goal ->
    goal is Map<*, *> && goal["goal_type"] == "nearest_attackable_target" && (goal["params"] as? Map<*, *>)?.get("target").toString().endsWith("chicken")
}

private fun animal(color: Int, collar: Boolean): List<Box> {
    val dark = shade(color, 0.75)
    return listOf(0.0, 0.26).flatMap { x -> listOf(0.0, 0.55).map { z -> Box(x, 0.0, z, x + 0.12, 0.35, z + 0.12, dark) } } + listOf(
        Box(0.0, 0.35, 0.0, 0.38, 0.7, 0.67, color), Box(0.13, 0.55, -0.35, 0.25, 0.67, 0.0, dark),
        Box(0.02, 0.5, 0.67, 0.36, 0.88, 0.95, color), Box(0.1, 0.52, 0.95, 0.28, 0.68, 1.12, shade(color, 1.25)),
        Box(0.15, 0.62, 1.12, 0.23, 0.69, 1.14, EYE), Box(0.03, 0.88, 0.75, 0.12, 1.02, 0.82, dark), Box(0.26, 0.88, 0.75, 0.35, 1.02, 0.82, dark),
        Box(0.05, 0.72, 0.95, 0.11, 0.79, 0.96, EYE), Box(0.27, 0.72, 0.95, 0.33, 0.79, 0.96, EYE),
    ) + if (collar) listOf(Box(0.0, 0.48, 0.66, 0.39, 0.55, 0.72, 0xD02020)) else emptyList()
}

private fun standing(color: Int): List<Box> {
    val dark = shade(color, 0.7)
    return listOf(
        Box(0.12, 0.0, 0.12, 0.28, 0.6, 0.3, dark), Box(0.32, 0.0, 0.12, 0.48, 0.6, 0.3, dark), Box(0.1, 0.6, 0.1, 0.5, 1.2, 0.32, color),
        Box(-0.04, 0.95, 0.12, 0.1, 1.1, 0.7, dark), Box(0.5, 0.95, 0.12, 0.64, 1.1, 0.7, dark), Box(0.1, 1.2, 0.02, 0.5, 1.6, 0.42, shade(color, 1.15)),
        Box(0.16, 1.4, 0.42, 0.25, 1.46, 0.43, 0xE02020), Box(0.35, 1.4, 0.42, 0.44, 1.46, 0.43, 0xE02020),
    )
}

private const val EYE = 0x151515

private val CHICKEN = listOf(
    Box(0.08, 0.0, 0.12, 0.12, 0.2, 0.16, 0xE0A030), Box(0.22, 0.0, 0.12, 0.26, 0.2, 0.16, 0xE0A030),
    Box(0.0, 0.2, 0.0, 0.34, 0.48, 0.36, 0xF4F4F4), Box(0.08, 0.42, 0.34, 0.26, 0.72, 0.5, 0xFFFFFF),
    Box(0.11, 0.54, 0.5, 0.23, 0.61, 0.6, 0xE0A030), Box(0.14, 0.44, 0.5, 0.2, 0.54, 0.54, 0xD02020),
    Box(0.08, 0.62, 0.5, 0.12, 0.66, 0.505, EYE), Box(0.22, 0.62, 0.5, 0.26, 0.66, 0.505, EYE),
)
