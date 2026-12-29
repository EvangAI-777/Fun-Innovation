package mcstudio.export

import mcstudio.codegen.McVersion
import mcstudio.codegen.isMob
import mcstudio.model.*
import kotlin.math.max
import kotlin.math.min
import kotlin.math.round

/*
 * The mod's textures.
 *
 * What somebody drew in the texture editor goes in as it is. Everything else gets a plain color, so that an exported mod
 * runs right away without missing-texture checkerboards.
 */

private val MATERIAL_COLORS = mapOf(
    BlockMaterial.STONE to listOf(128, 128, 128), BlockMaterial.WOOD to listOf(139, 90, 43), BlockMaterial.DIRT to listOf(134, 96, 67),
    BlockMaterial.METAL to listOf(192, 192, 192), BlockMaterial.SAND to listOf(219, 211, 160), BlockMaterial.WOOL to listOf(233, 233, 233),
    BlockMaterial.GLASS to listOf(180, 215, 230), BlockMaterial.ICE to listOf(160, 200, 255), BlockMaterial.LEAVES to listOf(60, 140, 50),
    BlockMaterial.PLANT to listOf(80, 180, 60), BlockMaterial.CORAL to listOf(230, 100, 120), BlockMaterial.AMETHYST to listOf(140, 80, 200),
    BlockMaterial.NETHER to listOf(130, 40, 40), BlockMaterial.SCULK to listOf(10, 40, 50),
)
private val ITEM_COLOR = listOf(200, 180, 120)
private val SIDE_LIGHT = mapOf("up" to 1.12, "all" to 1.0, "down" to 0.72)

// Minecraft had a blank egg for every mob until 1.21.4. Since 1.21.5 each egg needs a picture of its own
private val EGG = """
................
......####......
.....######.....
....##oo####....
....#oo#####....
...######oo##...
...#o####oo##...
..##oo########..
..######o#####..
..#####ooo#oo#..
..#oo###o##oo#..
..#oo#########..
...######oo##...
....#o###oo#....
.....######.....
................
""".trim().lines().joinToString("")
private val EGG_COLORS = mapOf('.' to listOf(0, 0, 0, 0), '#' to listOf(0x33, 0x33, 0x33, 255), 'o' to listOf(0x99, 0x99, 0x99, 255))

class Picture(val width: Int, val height: Int, val pixels: ByteArray)

/** The texture ID behind the name of a side's texture. None when it's Minecraft's or another mod's. */
fun ownTexture(project: ModProject, name: String): String? = when {
    ":" !in name -> "block/$name"
    name.startsWith("${project.modId}:") -> name.substringAfter(":")
    else -> null
}

/** Every texture the mod uses, by its ID such as `block/ruby_ore`, in a plain color. */
fun placeholders(project: ModProject): Map<String, Picture> {
    val found = linkedMapOf<String, Picture>()
    fun add(id: String, color: List<Int>, width: Int = 16, height: Int = 16) {
        val pixel = ByteArray(4) { (color + 255)[it].toByte() }
        found[id] = Picture(width, height, ByteArray(width * height * 4) { pixel[it % 4] })
    }

    /** A side's own picture. Lighter on top and darker below, so that the sides can be told apart before anybody draws them. */
    fun side(name: String, color: List<Int>, place: String) {
        val id = ownTexture(project, name)
        if (id != null && id !in found) add(id, color.map { min(255, round(it * (SIDE_LIGHT[place] ?: 0.88)).toInt()) })
    }

    for (block in project.blocks) if (block.sides.size < SIDES.size) add("block/${block.blockId}", MATERIAL_COLORS.getValue(block.material))
    for (block in project.blocks) for ((place, name) in block.sides) side(name, MATERIAL_COLORS.getValue(block.material), place)
    for (variant in project.blockLooks.flatMap { it.variants }) for ((place, name) in variant.sides) side(name, listOf(128, 128, 128), place)
    for (item in project.items) {
        add("item/${item.itemId}", if (item.isFood) listOf(200, 120, 80) else if (item.isTool) listOf(160, 160, 170) else ITEM_COLOR)
    }
    val ownEggs = McVersion(project.mcVersion).atLeast("1.21.5")
    for (entity in project.entities) {
        add("entity/${entity.entityId}", listOf(110, 110, 130), 64, 64)  // the size the humanoid model reads
        if (ownEggs && isMob(entity)) {
            val pixels = EGG.flatMap(EGG_COLORS::getValue).map(Int::toByte).toByteArray()
            found["item/${entity.entityId}_spawn_egg"] = Picture(16, 16, pixels)
        }
    }
    // White, so that it shows in the particle's own colors
    for (particle in project.particles) add("particle/${particle.particleId}", listOf(255, 255, 255), 8, 8)
    for (image in project.screens.flatMap { it.ofType(WidgetType.IMAGE) }) {
        add("gui/${image.texture}", ITEM_COLOR, image.width.coerceIn(1, Texture.LARGEST), image.height.coerceIn(1, Texture.LARGEST))  // stretched if it shows bigger
    }
    return found
}

/** Every texture of a project: the ones somebody drew, and placeholders for the rest. */
fun textures(project: ModProject): Map<String, Picture> =
    placeholders(project) + project.textures.associate { it.textureId to Picture(it.width, it.height, it.pixels) }
