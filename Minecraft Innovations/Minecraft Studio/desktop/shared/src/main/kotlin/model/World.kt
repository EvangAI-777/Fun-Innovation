package mcstudio.model

// Biomes, the land of the mod's own dimension, and structures.

enum class FeatureType { ORE, TREE, FLOWER, VEGETATION_PATCH, LAKE, SPRING, GEODE, FOSSIL, DISK, ICEBERG, RANDOM_PATCH }

enum class HeightRangeType { UNIFORM, TRIANGLE, TRAPEZOID }

data class PlacementConfig(
    val count: Int, val heightMin: Int, val heightMax: Int, val heightRangeType: HeightRangeType,
    val rarity: Int?,  // in one of this many chunks. none = in all of them
) {
    fun data() = mapOf(
        "count" to count, "height_min" to heightMin, "height_max" to heightMax, "height_range_type" to heightRangeType.id,
    ).with("rarity", rarity)

    companion object {
        fun read(data: Thing) = Fields(data, "a feature's placement").run {
            PlacementConfig(
                whole("count", 8), whole("height_min", -64), whole("height_max", 320), kind("height_range_type", HeightRangeType.UNIFORM),
                wholeOrNull("rarity"),
            )
        }
    }
}

/** Something that grows or lies in a biome, and where. The size is how big a vein of ore is, or how wide a patch. */
data class PlacedFeature(val featureId: String, val featureType: FeatureType, val block: String, val size: Int, val placement: PlacementConfig) {
    fun data() = mapOf(
        "feature_id" to featureId, "feature_type" to featureType.id, "block" to block, "size" to size, "placement" to placement.data(),
    )

    companion object {
        fun read(data: Thing) = Fields(data, "a feature").run {
            PlacedFeature(
                text("feature_id"), kind("feature_type", FeatureType.ORE), text("block", "minecraft:iron_ore"), whole("size", 9),
                PlacementConfig.read(map("placement")),
            )
        }
    }
}

data class Biome(
    val biomeId: String,
    // Where Minecraft puts it
    val temperature: Number,
    val humidity: Number,
    val continentalness: Number,
    val erosion: Number,
    val depth: Number,
    val weirdness: Number,
    val skyColor: String,
    val fogColor: String,
    val waterColor: String,
    val waterFogColor: String,
    val features: List<PlacedFeature>,
    val grassColor: String?,  // none = what goes with the temperature
    val foliageColor: String?,
    val spawnCosts: Thing,
) {
    init {
        checkId(biomeId, "biome")
    }

    fun data() = mapOf(
        "biome_id" to biomeId, "temperature" to temperature, "humidity" to humidity, "continentalness" to continentalness,
        "erosion" to erosion, "depth" to depth, "weirdness" to weirdness, "sky_color" to skyColor, "fog_color" to fogColor,
        "water_color" to waterColor, "water_fog_color" to waterFogColor, "features" to features.map { it.data() },
    ).with("grass_color", grassColor).with("foliage_color", foliageColor).with("spawn_costs", spawnCosts)

    companion object {
        fun read(data: Thing) = Fields(data, "a biome").run {
            Biome(
                text("biome_id"), number("temperature", 0.5), number("humidity", 0.5), number("continentalness", 0.0),
                number("erosion", 0.0), number("depth", 0.0), number("weirdness", 0.0), text("sky_color", "#78A7FF"),
                text("fog_color", "#C0D8FF"), text("water_color", "#3F76E4"), text("water_fog_color", "#050533"),
                things("features", PlacedFeature::read), textOrNull("grass_color"), textOrNull("foliage_color"), map("spawn_costs"),
            )
        }
    }
}

private val TWO = listOf("a", "b")
private val ONE = listOf("input")

/** What a step of the land's graph does, with the names of what can be connected to it and what can be set on it. */
enum class NodeKind(val inputs: List<String>, val settings: Thing = emptyMap()) {
    CONSTANT(emptyList(), mapOf("value" to 0.0)),
    NOISE(emptyList(), mapOf("noise" to "minecraft:surface", "xz_scale" to 1.0, "y_scale" to 1.0)),
    Y_GRADIENT(emptyList(), mapOf("from_y" to -64, "to_y" to 320, "from_value" to 1.0, "to_value" to -1.0)),
    ADD(TWO), MULTIPLY(TWO), MIN(TWO), MAX(TWO),
    ABS(ONE), SQUARE(ONE), CUBE(ONE), HALF_NEGATIVE(ONE), QUARTER_NEGATIVE(ONE), SQUEEZE(ONE),
    CLAMP(ONE, mapOf("min" to -1.0, "max" to 1.0)),

    // Each point is an input value, the output there, and the slope of the curve through it
    SPLINE(ONE, mapOf("points" to listOf(listOf(-1.0, -1.0, 0.0), listOf(1.0, 1.0, 0.0)))),
    CACHE_ONCE(ONE), CACHE_2D(ONE), FLAT_CACHE(ONE), BLEND(ONE),
}

private val NODE_NAME = Regex("[a-z][a-z0-9_]{0,63}")

/** One step of the graph. Each input is the name of another node, or a number. */
data class DensityNode(val nodeId: String, val kind: NodeKind, val inputs: Thing, val settings: Thing) {
    init {
        require(NODE_NAME.matches(nodeId)) { "Invalid node name: ${quoted(nodeId)}. Use a-z, 0-9 and underscore, starting with a letter" }
        only("input", inputs, kind.inputs)
        only("setting", settings, kind.settings.keys)
    }

    private fun only(what: String, given: Thing, known: Collection<String>) {
        given.keys.find { it !in known }?.let {
            throw IllegalArgumentException("A ${kind.id} node has no $what ${quoted(it)}. It has: ${known.joinToString().ifEmpty { "none" }}")
        }
    }

    /** The name of a node, or a number. */
    fun input(name: String): Any = inputs[name] ?: 0.0

    fun setting(name: String): Any? = if (name in settings) settings[name] else kind.settings.getValue(name)

    fun data() = mapOf("node_id" to nodeId, "kind" to kind.id, "inputs" to inputs, "settings" to settings)

    companion object {
        fun read(data: Thing) = Fields(data, "a node").run { DensityNode(text("node_id"), kind("kind"), map("inputs"), map("settings")) }
    }
}

/**
 * A noise of the mod's own. `firstOctave` is how big the biggest shapes are: -7 is about 128 blocks across, and every step up
 * halves that. Each number in `amplitudes` is how much of the next smaller size to mix in.
 */
data class Noise(val noiseId: String, val firstOctave: Int, val amplitudes: List<Number>) {
    init {
        require(NODE_NAME.matches(noiseId)) { "Invalid noise name: ${quoted(noiseId)}. Use a-z, 0-9 and underscore, starting with a letter" }
    }

    fun data() = mapOf("noise_id" to noiseId, "first_octave" to firstOctave, "amplitudes" to amplitudes)

    companion object {
        fun read(data: Thing) = Fields(data, "a noise").run {
            Noise(text("noise_id"), whole("first_octave", -7), numbers("amplitudes", listOf(1.0)))
        }
    }
}

/**
 * The land of the mod's dimension, as a graph. Minecraft asks it for a number at every spot: above 0 is stone, and the rest
 * is air, or water below sea level. `output` is the node (or number) that decides.
 */
data class Terrain(
    val nodes: List<DensityNode>, val output: Any, val noises: List<Noise>, val seaLevel: Int, val block: String, val fluid: String,
    val topBlock: String, val underBlock: String,
) {
    fun node(id: Any?) = nodes.find { it.nodeId == id }

    fun noise(id: Any?) = noises.find { it.noiseId == id }

    /** The names of all nodes that `source` needs, itself included, each after the ones it needs. */
    fun usedBy(source: Any): List<String> {
        val order = mutableListOf<String>()
        val busy = mutableListOf<String>()
        fun visit(name: Any) {
            val node = node(name) ?: return
            if (name in order) return
            require(name !in busy) { "goes round in a circle: ${(busy.dropWhile { it != name } + name).joinToString(" -> ")}" }
            busy += node.nodeId
            node.kind.inputs.forEach { visit(node.input(it)) }
            busy.removeAt(busy.lastIndex)
            order += node.nodeId
        }
        visit(source)
        return order
    }

    fun data() = mapOf(
        "nodes" to nodes.map { it.data() }, "output" to output, "noises" to noises.map { it.data() }, "sea_level" to seaLevel,
        "block" to block, "fluid" to fluid, "top_block" to topBlock, "under_block" to underBlock,
    )

    companion object {
        fun read(data: Thing) = Fields(data, "the terrain").run {
            Terrain(
                things("nodes", DensityNode::read), any("output", 0.0), things("noises", Noise::read), whole("sea_level", 63),
                text("block", "minecraft:stone"), text("fluid", "minecraft:water"), text("top_block", "minecraft:grass_block"),
                text("under_block", "minecraft:dirt"),
            )
        }
    }
}

/**
 * A connector in a piece. It wants a piece from `pool` that has a jigsaw named `target`, facing the other way. Once the
 * structure stands, the connector itself becomes `turnsInto`. One that faces up or down points sideways too: that is `top`.
 * Pieces turn to match it, unless `rollable` lets them stand any way round.
 */
data class Jigsaw(
    val x: Int, val y: Int, val z: Int, val facing: String, val pool: String, val name: String, val target: String, val turnsInto: String,
    val top: String, val rollable: Boolean,
) {
    init {
        require(facing in FACINGS) { "facing must be one of ${FACINGS.joinToString()}, got ${quoted(facing)}" }
        require(top in FACINGS.take(4)) { "top must be north, east, south or west, got ${quoted(top)}" }
    }

    val orientation get() = "${facing}_${if (facing in listOf("up", "down")) top else "up"}"

    fun data() = mapOf(
        "x" to x, "y" to y, "z" to z, "facing" to facing, "pool" to pool, "name" to name, "target" to target, "turns_into" to turnsInto,
        "top" to top, "rollable" to rollable,
    )

    companion object {
        private val FACINGS = listOf("north", "east", "south", "west", "up", "down")

        fun read(data: Thing) = exactly(data, "a jigsaw") {
            Jigsaw(
                whole("x"), whole("y"), whole("z"), text("facing", "north"), text("pool", "minecraft:empty"), text("name", "minecraft:empty"),
                text("target", "minecraft:empty"), text("turns_into", "minecraft:air"), text("top", "north"), yes("rollable", true),
            )
        }
    }
}

/**
 * A box of blocks. Places without a block keep what the world has there; `air` clears it. `blocks` goes from a place like
 * "0 1 2" to a block like `oak_stairs[facing=north]`. `blockData` holds what else is saved in a block, such as a chest's loot.
 */
data class StructurePiece(
    val pieceId: String, val width: Int, val height: Int, val depth: Int, val blocks: Map<String, String>, val blockData: Thing,
    val jigsaws: List<Jigsaw>,
) {
    val size get() = listOf(width, height, depth)

    fun data() = mapOf(
        "piece_id" to pieceId, "width" to width, "height" to height, "depth" to depth, "blocks" to blocks, "block_data" to blockData,
        "jigsaws" to jigsaws.map { it.data() },
    )

    companion object {
        fun read(data: Thing) = exactly(data, "a structure piece") {
            StructurePiece(
                text("piece_id"), whole("width", 5), whole("height", 5), whole("depth", 5), textMap("blocks"), map("block_data"),
                things("jigsaws", Jigsaw::read),
            )
        }
    }
}

/** How a piece names a place in it. */
fun spot(x: Int, y: Int, z: Int) = "$x $y $z"

/** Takes `oak_stairs[facing=north,half=top]` apart into the block and its properties. */
fun parseState(state: String): Pair<String, Map<String, String>> {
    if ('[' !in state) return state to emptyMap()
    val rest = state.substringAfter('[')
    val pairs = rest.removeSuffix("]").split(",").map { it.split("=") }
    require(rest.endsWith("]") && pairs.all { it.size == 2 && it.all(String::isNotEmpty) }) {
        "${quoted(state)} isn't a block. Blocks look like minecraft:oak_stairs[facing=north,half=top]"
    }
    return state.substringBefore('[') to pairs.associate { (name, value) -> name.trim() to value.trim() }
}

enum class ProcessorKind {
    DECAY,  // leaves out blocks at random
    REPLACE,  // turns some of `block` into `into`
}

/** Something that happens to the blocks of a piece on their way into the world. The chance is for each block, from 0 to 1. */
data class Processor(val kind: ProcessorKind, val chance: Number, val block: String, val into: String) {
    fun data() = mapOf("kind" to kind.id, "chance" to chance, "block" to block, "into" to into)

    companion object {
        fun read(data: Thing) = exactly(data, "a processor") { Processor(kind("kind"), number("chance", 0.1), text("block", ""), text("into", "")) }
    }
}

data class ProcessorList(val listId: String, val processors: List<Processor>) {
    fun data() = mapOf("list_id" to listId, "processors" to processors.map { it.data() })

    companion object {
        fun read(data: Thing) = Fields(data, "a processor list").run { ProcessorList(text("list_id"), things("processors", Processor::read)) }
    }
}

/** A piece that a pool can pick. No piece means nothing goes there. `followGround` drapes it over the land. */
data class PoolEntry(val piece: String, val weight: Int, val processors: String, val followGround: Boolean) {
    fun data() = mapOf("piece" to piece, "weight" to weight, "processors" to processors, "follow_ground" to followGround)

    companion object {
        fun read(data: Thing) = exactly(data, "a pool entry") {
            PoolEntry(text("piece", ""), whole("weight", 1), text("processors", ""), yes("follow_ground"))
        }
    }
}

/** Pieces to pick from, each by its weight. When none of them fits, `fallback` is tried. */
data class StructurePool(val poolId: String, val entries: List<PoolEntry>, val fallback: String) {
    fun data() = mapOf("pool_id" to poolId, "entries" to entries.map { it.data() }, "fallback" to fallback)

    companion object {
        fun read(data: Thing) = Fields(data, "a structure pool").run {
            StructurePool(text("pool_id"), things("entries", PoolEntry::read), text("fallback", "minecraft:empty"))
        }
    }
}

/**
 * What gets built, where and how often. `biomes` are IDs, or one #tag. Empty means all of the mod's own. `steps` is how many
 * pieces it can go from the first one. In every square of `spacing` by `spacing` chunks there is one, at least `separation`
 * chunks from the next. `height` counts from the ground, or is a height in the world when `underground`. `terrain` is how the
 * land makes room for it.
 */
data class Structure(
    val structureId: String, val startPool: String, val biomes: List<String>, val steps: Int, val spacing: Int, val separation: Int,
    val height: Int, val underground: Boolean, val terrain: String, val maxDistance: Int,
) {
    init {
        require(terrain in FITS) { "terrain must be one of ${FITS.joinToString()}, got ${quoted(terrain)}" }
    }

    fun data() = mapOf(
        "structure_id" to structureId, "start_pool" to startPool, "biomes" to biomes, "steps" to steps, "spacing" to spacing,
        "separation" to separation, "height" to height, "underground" to underground, "terrain" to terrain, "max_distance" to maxDistance,
    )

    companion object {
        private val FITS = listOf("none", "beard_thin", "beard_box", "bury", "encapsulate")

        fun read(data: Thing) = exactly(data, "a structure") {
            Structure(
                text("structure_id"), text("start_pool"), texts("biomes"), whole("steps", 3), whole("spacing", 16), whole("separation", 6),
                whole("height", 0), yes("underground"), text("terrain", "beard_thin"), whole("max_distance", 80),
            )
        }
    }
}
