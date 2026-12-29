package mcstudio.codegen

import mcstudio.model.*
import java.util.zip.CRC32

// Structure data files: pieces as NBT, and the pools, processors, structures and sets around them.

/** Every JSON file and every NBT file of the project's structures, by path under `data/<mod_id>/`. */
fun structureFiles(project: ModProject, version: McVersion): Pair<Map<String, Thing>, Map<String, ByteArray>> {
    val names = Names(project)
    val files: MutableMap<String, Thing> = mutableMapOf()
    for (listed in project.processorLists) {
        files["worldgen/processor_list/${listed.listId}.json"] = mapOf("processors" to listed.processors.map { processor(it, names) })
    }
    for (pool in project.structurePools) {
        files["worldgen/template_pool/${pool.poolId}.json"] = mapOf(
            "fallback" to names.pool(pool.fallback),
            "elements" to pool.entries.map { mapOf("element" to element(it, names), "weight" to it.weight) },
        )
    }
    for (structure in project.structures) {
        val biomes = structure.biomes.ifEmpty { project.biomes.map { it.biomeId } }
        if (biomes.isNotEmpty()) {
            files["worldgen/structure/${structure.structureId}.json"] = structure(structure, biomes, names)
            files["worldgen/structure_set/${structure.structureId}.json"] = mapOf(
                "structures" to listOf(mapOf("structure" to "${project.modId}:${structure.structureId}", "weight" to 1)),
                "placement" to mapOf(
                    "type" to "minecraft:random_spread", "spacing" to structure.spacing, "separation" to structure.separation,
                    "salt" to salt(project.modId, structure),
                ),
            )
        }
    }
    val folder = version.dataDir("structures")
    val pieces = project.structurePieces.associate { "$folder/${it.pieceId}.nbt" to pieceNbt(it, version, names::block, names::loot, names::pool) }
    return worldgenFiles(files, version) to pieces
}

/** A number of its own for each structure, so that they don't all stand in the same chunks. */
fun salt(modId: String, structure: Structure): Int = CRC32().run {
    update("$modId:${structure.structureId}".toByteArray())
    value.toInt() and 0x7FFFFFFF
}

/** Gives the project's own things their full names. */
class Names(project: ModProject) {
    private val modId = project.modId
    private val own = mapOf(
        "block" to project.blocks.map { it.blockId }.toSet(), "biome" to project.biomes.map { it.biomeId }.toSet(),
        "loot" to project.lootTables.map { it.tableId }.toSet(), "list" to project.processorLists.map { it.listId }.toSet(),
        "pool" to project.structurePools.map { it.poolId }.toSet(), "piece" to project.structurePieces.map { it.pieceId }.toSet(),
    )

    private fun full(kind: String, name: String): String = if (name in own.getValue(kind)) "$modId:$name" else name

    fun block(name: String): String = full("block", name)

    fun biome(name: String): String = full("biome", name)

    fun loot(name: String): String = full("loot", name)

    fun pool(name: String): String = full("pool", name)

    fun piece(name: String): String = full("piece", name)

    fun processors(name: String): String = full("list", name)
}

private fun processor(processor: Processor, names: Names): Thing {
    if (processor.kind == ProcessorKind.DECAY) {
        return mapOf("processor_type" to "minecraft:block_rot", "integrity" to processor.chance.let { if (it is Int) 1 - it else 1 - it.d })
    }
    return mapOf(
        "processor_type" to "minecraft:rule",
        "rules" to listOf(
            mapOf(
                "input_predicate" to mapOf(
                    "predicate_type" to "minecraft:random_block_match", "block" to names.block(processor.block),
                    "probability" to processor.chance,
                ),
                "location_predicate" to mapOf("predicate_type" to "minecraft:always_true"),
                "output_state" to blockState(processor.into, names::block),
            ),
        ),
    )
}

private fun element(entry: PoolEntry, names: Names): Thing {
    if (entry.piece.isEmpty()) return mapOf("element_type" to "minecraft:empty_pool_element")
    return mapOf(
        "element_type" to "minecraft:single_pool_element", "location" to names.piece(entry.piece),
        "processors" to (if (entry.processors.isNotEmpty()) names.processors(entry.processors) else mapOf("processors" to emptyList<Any>())),
        "projection" to (if (entry.followGround) "terrain_matching" else "rigid"),
    )
}

private fun structure(structure: Structure, biomes: List<String>, names: Names): Thing {
    // A tag has to stand alone, so a single biome isn't a list
    val data = mutableMapOf<String, Any?>(
        "type" to "minecraft:jigsaw", "biomes" to (if (biomes.size == 1) names.biome(biomes[0]) else biomes.map { names.biome(it) }),
        "step" to (if (structure.underground) "underground_structures" else "surface_structures"),
        "terrain_adaptation" to structure.terrain, "spawn_overrides" to emptyMap<String, Any>(), "start_pool" to names.pool(structure.startPool),
        "size" to structure.steps, "start_height" to mapOf("absolute" to structure.height),
        "max_distance_from_center" to structure.maxDistance, "use_expansion_hack" to false,
    )
    if (!structure.underground) data["project_start_to_heightmap"] = "WORLD_SURFACE_WG"
    return data
}

fun blockState(state: String, fullBlock: (String) -> String): Thing {
    val (name, properties) = parseState(state)
    val block = fullBlock(name)
    return mapOf("Name" to if (":" in block) block else "minecraft:$block") + if (properties.isEmpty()) emptyMap() else mapOf("Properties" to properties)
}

/** A piece as the file that Minecraft's structure blocks save and load. */
fun pieceNbt(
    piece: StructurePiece, version: McVersion, fullBlock: (String) -> String, fullLoot: (String) -> String,
    fullPool: (String) -> String,
): ByteArray {
    val palette: MutableList<Thing> = mutableListOf()
    val blocks: MutableList<Thing> = mutableListOf()
    fun add(position: List<Int>, state: Thing, nbt: Thing) {
        if (state !in palette) palette.add(state)
        blocks.add(mapOf("state" to palette.indexOf(state), "pos" to position) + if (nbt.isEmpty()) emptyMap() else mapOf("nbt" to nbt))
    }
    val connected = piece.jigsaws.map { spot(it.x, it.y, it.z) }.toSet()
    for ((place, block) in piece.blocks) {
        if (place !in connected) {
            @Suppress("UNCHECKED_CAST")
            val data = (piece.blockData[place] as? Map<String, Any?>).orEmpty()
            val table = data["LootTable"]
            val named = if (table is String) data + ("LootTable" to fullLoot(table)) else data
            add(place.split(" ").map(String::toInt), blockState(block, fullBlock), named)
        }
    }
    for (jigsaw in piece.jigsaws) {
        // The names of connectors only have to match each other, and any valid ID will do
        add(
            listOf(jigsaw.x, jigsaw.y, jigsaw.z),
            mapOf("Name" to "minecraft:jigsaw", "Properties" to mapOf("orientation" to jigsaw.orientation)),
            mapOf(
                "id" to "minecraft:jigsaw", "name" to jigsaw.name, "target" to jigsaw.target, "pool" to fullPool(jigsaw.pool),
                "joint" to (if (jigsaw.rollable) "rollable" else "aligned"), "final_state" to stateText(jigsaw.turnsInto, fullBlock),
            ),
        )
    }
    return writeNbt(
        mapOf(
            "size" to piece.size, "entities" to emptyList<Any>(), "blocks" to blocks, "palette" to palette,
            "DataVersion" to version.worldVersion,
        ),
    )
}

private fun stateText(state: String, fullBlock: (String) -> String): String {
    val data = blockState(state, fullBlock)
    val properties = (data["Properties"] as? Map<*, *>).orEmpty().entries.joinToString(",") { (name, value) -> "$name=$value" }
    return "${data["Name"]}" + if (properties.isEmpty()) "" else "[$properties]"
}
