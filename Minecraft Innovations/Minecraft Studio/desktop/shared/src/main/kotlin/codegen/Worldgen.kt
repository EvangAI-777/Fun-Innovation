package mcstudio.codegen

import mcstudio.model.*
import java.math.BigDecimal
import java.math.RoundingMode
import kotlin.math.max
import kotlin.math.min

// World generation: biome, feature and dimension JSON, and Fabric's biome modifications.

// GenerationStep.Decoration, in the order a biome lists its features
private val STEPS = listOf(
    "RAW_GENERATION", "LAKES", "LOCAL_MODIFICATIONS", "UNDERGROUND_STRUCTURES", "SURFACE_STRUCTURES", "STRONGHOLDS", "UNDERGROUND_ORES",
    "UNDERGROUND_DECORATION", "FLUID_SPRINGS", "VEGETAL_DECORATION", "TOP_LAYER_MODIFICATION",
)
private val FEATURE_STEPS = mapOf(
    FeatureType.ORE to "UNDERGROUND_ORES", FeatureType.TREE to "VEGETAL_DECORATION", FeatureType.FLOWER to "VEGETAL_DECORATION",
    FeatureType.VEGETATION_PATCH to "VEGETAL_DECORATION", FeatureType.RANDOM_PATCH to "VEGETAL_DECORATION", FeatureType.LAKE to "LAKES",
    FeatureType.SPRING to "FLUID_SPRINGS", FeatureType.GEODE to "LOCAL_MODIFICATIONS", FeatureType.FOSSIL to "UNDERGROUND_STRUCTURES",
    FeatureType.DISK to "UNDERGROUND_ORES", FeatureType.ICEBERG to "LOCAL_MODIFICATIONS",
)
// Features that sit on the surface unless they are given a height range of their own
private val SURFACE_FEATURES = setOf(
    FeatureType.TREE, FeatureType.FLOWER, FeatureType.VEGETATION_PATCH, FeatureType.RANDOM_PATCH, FeatureType.LAKE, FeatureType.DISK,
    FeatureType.ICEBERG,
)
private val FLUIDS = setOf("minecraft:water", "minecraft:lava")
// The other logs are nether stems, which have no leaves
private val LEAFY_WOODS = setOf("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "pale_oak")

/** Generate a Minecraft biome JSON. Each loader adds the mod's mobs to it, as it does for vanilla biomes. */
fun generateBiomeJson(biome: Biome, modId: String, version: McVersion = DEFAULT_VERSION): Thing {
    fun hexToInt(color: String): Int = color.trimStart('#').toIntOrNull(16)
        ?: throw IllegalArgumentException("${quoted(color)} isn't a color. Colors look like #78A7FF")
    val effects: MutableMap<String, Any?> = mutableMapOf(
        "sky_color" to hexToInt(biome.skyColor), "fog_color" to hexToInt(biome.fogColor), "water_color" to hexToInt(biome.waterColor),
        "water_fog_color" to hexToInt(biome.waterFogColor),
    )
    if (!biome.grassColor.isNullOrEmpty()) effects["grass_color"] = hexToInt(biome.grassColor)
    if (!biome.foliageColor.isNullOrEmpty()) effects["foliage_color"] = hexToInt(biome.foliageColor)
    return mapOf(
        "has_precipitation" to (biome.humidity.d > 0), "temperature" to biome.temperature, "downfall" to biome.humidity,
        "effects" to effects, "spawners" to emptyMap<String, Any>(), "spawn_costs" to biome.spawnCosts,
        "carvers" to (if (version.atLeast("1.21.2")) emptyList<Any>() else emptyMap<String, Any>()),
        "features" to STEPS.map { step -> biome.features.filter { featureToGenerationStep(it.featureType) == step }.map { "$modId:${it.featureId}" } },
    )
}

/**
 * Where each biome sits among the climate noises.
 * When two biomes share a point the game only ever picks one, so later ones move aside in weirdness.
 */
private fun climatePoints(biomes: List<Biome>): List<Map<String, Number>> {
    fun within(value: Number): Number = if (value.d >= 2) 2.0 else if (value.d <= -2) -2.0 else value
    val points = mutableListOf<Map<String, Number>>()
    val taken = mutableSetOf<List<Double>>()
    for (biome in biomes) {
        val point = linkedMapOf(
            "temperature" to within(biome.temperature), "humidity" to within(biome.humidity),
            "continentalness" to within(biome.continentalness), "erosion" to within(biome.erosion), "depth" to within(biome.depth),
            "weirdness" to within(biome.weirdness),
        )
        val start = point.getValue("weirdness").d
        var tries = 0
        while (!taken.add(point.values.map { it.d + 0.0 })) {
            tries += 1
            // 0.2 up, 0.2 down, 0.4 up and so on, then in finer steps once those are used up
            val step = 0.2 / (1 + tries / 40)
            val shift = step * ((tries % 40 + 1) / 2) * (if (tries % 2 != 0) 1 else -1)
            point["weirdness"] = BigDecimal(max(-2.0, min(2.0, start + shift))).setScale(4, RoundingMode.HALF_EVEN).toDouble()
        }
        points.add(point)
    }
    return points
}

/**
 * An overworld-like dimension made of the mod's biomes, laid out by their climate values.
 * A biome only generates where a dimension uses it. This is that place: `/execute in <mod>:<mod>`.
 */
fun generateDimensionJson(biomes: List<Biome>, modId: String, settings: String = "minecraft:overworld"): Thing = mapOf(
    "type" to "minecraft:overworld",
    "generator" to mapOf(
        "type" to "minecraft:noise", "settings" to settings,
        "biome_source" to mapOf(
            "type" to "minecraft:multi_noise",
            "biomes" to biomes.zip(climatePoints(biomes)).map { (b, point) -> mapOf("biome" to "$modId:${b.biomeId}", "parameters" to point + mapOf("offset" to 0.0)) },
        ),
    ),
)

private fun provider(block: String): Thing = mapOf("type" to "minecraft:simple_state_provider", "state" to mapOf("Name" to block))

private fun clamp(value: Int, low: Int, high: Int): Int = max(low, min(high, value))

private fun patchConfig(feature: PlacedFeature, version: McVersion): Thing = mapOf(
    "tries" to max(1, feature.size), "xz_spread" to 7, "y_spread" to 3,
    "feature" to mapOf(
        "feature" to mapOf("type" to "minecraft:simple_block", "config" to mapOf("to_place" to provider(feature.block))),
        "placement" to listOf(
            mapOf(
                "type" to "minecraft:block_predicate_filter",
                "predicate" to mapOf("type" to "minecraft:matching_blocks", "blocks" to "minecraft:air"),
            ),
        ),
    ),
)

private fun fullId(block: String): String = if (":" in block) block else "minecraft:$block"

private fun oreConfig(feature: PlacedFeature, version: McVersion): Thing = mapOf(
    "size" to clamp(feature.size, 0, 64), "discard_chance_on_air_exposure" to 0.0,
    "targets" to listOf(
        "stone_ore_replaceables", "deepslate_ore_replaceables",
    ).map { mapOf("target" to mapOf("predicate_type" to "minecraft:tag_match", "tag" to "minecraft:$it"), "state" to mapOf("Name" to feature.block)) },
)

/** `block` is the trunk. A log or wood block gets its own leaves, any other block gets oak leaves. */
private fun treeConfig(feature: PlacedFeature, version: McVersion): Thing {
    val wood = feature.block.removePrefix("minecraft:").removePrefix("stripped_").removeSuffix("_log").removeSuffix("_wood")
    val leaves = "minecraft:${if (wood in LEAFY_WOODS) wood else "oak"}_leaves"
    return mapOf(
        "trunk_provider" to provider(feature.block),
        "trunk_placer" to mapOf(
            "type" to "minecraft:straight_trunk_placer", "base_height" to clamp(feature.size, 4, 32), "height_rand_a" to 2,
            "height_rand_b" to 0,
        ),
        "foliage_provider" to provider(leaves),
        "foliage_placer" to mapOf("type" to "minecraft:blob_foliage_placer", "radius" to 2, "offset" to 0, "height" to 3),
        "dirt_provider" to provider("minecraft:dirt"),
        "minimum_size" to mapOf("type" to "minecraft:two_layers_feature_size", "limit" to 1, "lower_size" to 0, "upper_size" to 1),
        "decorators" to emptyList<Any>(), "ignore_vines" to true, "force_dirt" to false,
    )
}

private fun vegetationPatchConfig(feature: PlacedFeature, version: McVersion): Thing = mapOf(
    "surface" to "floor", "depth" to 1, "vertical_range" to 5, "extra_bottom_block_chance" to 0.0, "extra_edge_column_chance" to 0.3,
    "vegetation_chance" to 0.0, "xz_radius" to clamp(feature.size, 1, 16), "replaceable" to "#minecraft:moss_replaceable",
    "ground_state" to provider(feature.block),
    "vegetation_feature" to mapOf("feature" to mapOf("type" to "minecraft:no_op", "config" to emptyMap<String, Any>()), "placement" to emptyList<Any>()),
)

/** `block` is the fluid if it is one, otherwise the rim of a water lake. */
private fun lakeConfig(feature: PlacedFeature, version: McVersion): Thing {
    val fluid = if (feature.block in FLUIDS) feature.block else "minecraft:water"
    val barrier = if (feature.block in FLUIDS) "minecraft:stone" else feature.block
    return mapOf("fluid" to provider(fluid), "barrier" to provider(barrier))
}

/** `block` is the fluid if it is one, otherwise the rock a water spring comes out of. */
private fun springConfig(feature: PlacedFeature, version: McVersion): Thing {
    val isFluid = feature.block in FLUIDS
    return mapOf(
        "state" to mapOf("Name" to (if (isFluid) feature.block else "minecraft:water"), "Properties" to mapOf("falling" to "true")),
        "requires_block_below" to true, "rock_count" to 4, "hole_count" to 1,
        "valid_blocks" to listOf(
            "minecraft:stone", "minecraft:granite", "minecraft:diorite", "minecraft:andesite", "minecraft:deepslate", "minecraft:tuff",
            "minecraft:calcite", "minecraft:dirt",
        ) + (if (isFluid) emptyList() else listOf(feature.block)),
    )
}

/** `block` is the inner layer. Only an amethyst geode grows amethyst buds. */
private fun geodeConfig(feature: PlacedFeature, version: McVersion): Thing {
    val amethyst = feature.block == "minecraft:amethyst_block"
    val wall = clamp(feature.size / 2 + 1, 2, 20)
    return mapOf(
        "blocks" to mapOf(
            "filling_provider" to provider("minecraft:air"), "inner_layer_provider" to provider(feature.block),
            "alternate_inner_layer_provider" to provider(if (amethyst) "minecraft:budding_amethyst" else feature.block),
            "middle_layer_provider" to provider("minecraft:calcite"), "outer_layer_provider" to provider("minecraft:smooth_basalt"),
            "inner_placements" to listOf(
                "small_amethyst_bud", "medium_amethyst_bud", "large_amethyst_bud", "amethyst_cluster",
            ).map { mapOf("Name" to "minecraft:$it", "Properties" to mapOf("facing" to "up", "waterlogged" to "false")) },
            "cannot_replace" to "#minecraft:features_cannot_replace", "invalid_blocks" to "#minecraft:geode_invalid_blocks",
        ),
        "layers" to mapOf("filling" to 1.7, "inner_layer" to 2.2, "middle_layer" to 3.2, "outer_layer" to 4.2),
        "crack" to mapOf("generate_crack_chance" to 0.95, "base_crack_size" to 2.0, "crack_point_offset" to 2),
        "use_potential_placements_chance" to (if (amethyst) 0.35 else 0.0), "use_alternate_layer0_chance" to 0.083,
        "placements_require_layer0_alternate" to true, "outer_wall_distance" to version.uniformInt(wall - 1, wall),
        "distribution_points" to version.uniformInt(3, 4), "point_offset" to version.uniformInt(1, 2), "min_gen_offset" to (-16),
        "max_gen_offset" to 16, "noise_multiplier" to 0.05, "invalid_blocks_threshold" to 1,
    )
}

/** Vanilla bones, with `block` in place of the coal ore that is scattered through them. */
private fun fossilConfig(feature: PlacedFeature, version: McVersion): Thing {
    val shapes = listOf("spine", "skull").flatMap { part -> (1..4).map { "minecraft:fossil/${part}_$it" } }
    return mapOf(
        "fossil_structures" to shapes, "overlay_structures" to shapes.map { "${it}_coal" }, "fossil_processors" to "minecraft:fossil_rot",
        "overlay_processors" to mapOf(
            "processors" to listOf(
                mapOf("processor_type" to "minecraft:block_rot", "integrity" to 0.1),
                mapOf(
                    "processor_type" to "minecraft:rule",
                    "rules" to listOf(
                        mapOf(
                            "input_predicate" to mapOf("predicate_type" to "minecraft:block_match", "block" to "minecraft:coal_ore"),
                            "location_predicate" to mapOf("predicate_type" to "minecraft:always_true"),
                            "output_state" to mapOf("Name" to feature.block),
                        ),
                    ),
                ),
            ),
        ),
        "max_empty_corners_allowed" to 4,
    )
}

private fun diskConfig(feature: PlacedFeature, version: McVersion): Thing = mapOf(
    "state_provider" to mapOf("fallback" to provider(feature.block), "rules" to emptyList<Any>()),
    "target" to mapOf(
        "type" to "minecraft:matching_blocks", "blocks" to listOf("minecraft:dirt", "minecraft:grass_block", "minecraft:sand"),
    ),
    "radius" to clamp(feature.size, 0, 8), "half_height" to 1,
)

private val CONFIGURED: Map<FeatureType, Pair<String, (PlacedFeature, McVersion) -> Thing>> = mapOf(
    FeatureType.ORE to Pair("ore", ::oreConfig), FeatureType.TREE to Pair("tree", ::treeConfig),
    FeatureType.FLOWER to Pair("flower", ::patchConfig), FeatureType.RANDOM_PATCH to Pair("random_patch", ::patchConfig),
    FeatureType.VEGETATION_PATCH to Pair("vegetation_patch", ::vegetationPatchConfig), FeatureType.LAKE to Pair("lake", ::lakeConfig),
    FeatureType.SPRING to Pair("spring_feature", ::springConfig), FeatureType.GEODE to Pair("geode", ::geodeConfig),
    FeatureType.FOSSIL to Pair("fossil", ::fossilConfig), FeatureType.DISK to Pair("disk", ::diskConfig),
    FeatureType.ICEBERG to Pair("iceberg") { feature, _ -> mapOf("state" to mapOf("Name" to feature.block)) },
)

/** Generate a configured_feature JSON. */
fun generateConfiguredFeatureJson(feature: PlacedFeature, modId: String, version: McVersion = DEFAULT_VERSION): Thing {
    val (name, config) = CONFIGURED.getValue(feature.featureType)
    return mapOf("type" to "minecraft:$name", "config" to config(feature.copy(block = fullId(feature.block)), version))
}

/** Lowest and highest place, and the width of a trapezoid's flat top (null = all heights alike). null = the surface. */
fun heightChoice(feature: PlacedFeature): Triple<Int, Int, Int?>? {
    val placement = feature.placement
    val everywhere = placement.heightMin == -64 && placement.heightMax == 320 && placement.heightRangeType == HeightRangeType.UNIFORM
    if (feature.featureType in SURFACE_FEATURES && everywhere) return null
    val low = placement.heightMin
    val high = placement.heightMax
    // A triangle is a trapezoid without its flat top
    val plateau = when (placement.heightRangeType) {
        HeightRangeType.UNIFORM -> null
        HeightRangeType.TRIANGLE -> 0
        HeightRangeType.TRAPEZOID -> Math.floorDiv(high - low, 2)
    }
    return Triple(low, high, plateau)
}

/** How many of a chunk's 16 rows and columns a feature can start on. */
fun chunkWidth(feature: PlacedFeature): Int {
    // In a water lake Minecraft checks for frost. From the chunk's last column that check reaches a chunk
    // that isn't there yet and crashes the game, so stay off that column
    return if (feature.featureType == FeatureType.LAKE && fullId(feature.block) != "minecraft:lava") 15 else 16
}

/** Generate a placed_feature JSON. */
fun generatePlacedFeatureJson(feature: PlacedFeature, modId: String, version: McVersion = DEFAULT_VERSION): Thing {
    val placement = feature.placement
    val modifiers: MutableList<Thing> = mutableListOf()
    if (placement.rarity != null) modifiers.add(mapOf("type" to "minecraft:rarity_filter", "chance" to placement.rarity))
    modifiers.add(mapOf("type" to "minecraft:count", "count" to placement.count))
    val width = chunkWidth(feature)
    if (width < 16) {
        val spread = version.uniformInt(0, width - 1)
        modifiers.add(mapOf("type" to "minecraft:random_offset", "xz_spread" to spread, "y_spread" to 0))
    } else {
        modifiers.add(mapOf("type" to "minecraft:in_square"))
    }
    val choice = heightChoice(feature)
    if (choice == null) {
        modifiers.add(mapOf("type" to "minecraft:heightmap", "heightmap" to "WORLD_SURFACE_WG"))
    } else {
        val (low, high, plateau) = choice
        val height = mapOf(
            "type" to if (plateau == null) "minecraft:uniform" else "minecraft:trapezoid",
            "min_inclusive" to mapOf("absolute" to low), "max_inclusive" to mapOf("absolute" to high),
        ) + if (plateau == null) emptyMap() else mapOf("plateau" to plateau)
        modifiers.add(mapOf("type" to "minecraft:height_range", "height" to height))
    }
    if (feature.featureType == FeatureType.TREE) {
        modifiers.add(
            mapOf(
                "type" to "minecraft:block_predicate_filter",
                "predicate" to mapOf("type" to "minecraft:would_survive", "state" to mapOf("Name" to "minecraft:oak_sapling")),
            ),
        )
    }
    modifiers.add(mapOf("type" to "minecraft:biome"))
    return mapOf("feature" to "$modId:${feature.featureId}", "placement" to modifiers)
}

/** Every worldgen JSON of a project, keyed by its path under `data/<mod_id>/`. */
fun generateWorldgenFiles(project: ModProject, version: McVersion): Map<String, Thing> {
    val files: MutableMap<String, Thing> = mutableMapOf()
    if (project.biomes.isEmpty()) return files
    val ownBlocks = project.blocks.map { it.blockId }.toSet()
    val features = uniqueFeatures(project.biomes).associate {
        it.featureId to if (it.block in ownBlocks) it.copy(block = "${project.modId}:${it.block}") else it
    }
    val order = features.keys.toList()
    val ownEntities = project.entities.map { it.entityId }.toSet()
    for (biome in project.biomes) {
        val costs = biome.spawnCosts.mapKeys { (e) -> if (e in ownEntities) "${project.modId}:$e" else e }
        // The game refuses to start when two biomes list the same features in a different order
        val inOrder = biome.features.map { it.featureId }.distinct().sortedBy(order::indexOf).map(features::getValue)
        files["worldgen/biome/${biome.biomeId}.json"] = generateBiomeJson(
            biome.copy(features = inOrder, spawnCosts = costs), project.modId, version,
        )
    }
    for (feature in features.values) {
        files["worldgen/configured_feature/${feature.featureId}.json"] = generateConfiguredFeatureJson(feature, project.modId, version)
        files["worldgen/placed_feature/${feature.featureId}.json"] = generatePlacedFeatureJson(feature, project.modId, version)
    }
    var settings = "minecraft:overworld"
    if (project.terrain != null) {
        settings = "${project.modId}:${project.modId}"
        val made = terrainFiles(project.terrain, project.modId) { if (it in ownBlocks) "${project.modId}:$it" else it }
        for ((path, data) in made) files["worldgen/$path"] = data
    }
    files["dimension/${project.modId}.json"] = generateDimensionJson(project.biomes, project.modId, settings)
    return worldgenFiles(files, version)
}

/** Each feature once, even when several biomes share it. */
fun uniqueFeatures(biomes: List<Biome>): List<PlacedFeature> =
    biomes.flatMap { it.features }.associateBy { it.featureId }.values.toList()

/** Generate Fabric BiomeModifications API calls that also add a biome's features to the Overworld. */
fun generateFabricBiomeModifications(
    biome: Biome, pkg: String, modClass: String, version: McVersion, features: List<PlacedFeature>,
): String {
    val w = JavaWriter(pkg)
    w.addImport(
        "net.fabricmc.fabric.api.biome.v1.BiomeModifications", "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
        "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceKey", "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.level.levelgen.GenerationStep",
    )
    w.line()
    w.block("public class ${toPascalCase(biome.biomeId)}BiomeFeatures") {
        w.block("public static void register()") {
            for (feature in features) {
                val step = featureToGenerationStep(feature.featureType)
                val key = version.keyExpr("PLACED_FEATURE", "$modClass.MOD_ID", feature.featureId)
                w.line("BiomeModifications.addFeature(BiomeSelectors.foundInOverworld(), GenerationStep.Decoration.$step, $key);")
            }
        }
    }
    return w.build()
}

/** Map feature type to GenerationStep.Decoration constant. */
internal fun featureToGenerationStep(featureType: FeatureType): String = FEATURE_STEPS.getValue(featureType)

