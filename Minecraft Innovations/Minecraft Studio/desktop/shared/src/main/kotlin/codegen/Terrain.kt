package mcstudio.codegen

import mcstudio.model.*

// Minecraft's own names, where they differ from the Studio's
private val TYPES = mapOf(NodeKind.MULTIPLY to "mul", NodeKind.Y_GRADIENT to "y_clamped_gradient", NodeKind.BLEND to "blend_density")

/** Every file of the terrain, by its path under `data/<mod_id>/worldgen/`. `fullBlock` completes block IDs. */
fun terrainFiles(terrain: Terrain, modId: String, fullBlock: (String) -> String): Map<String, Thing> {
    val used = terrain.usedBy(terrain.output)
    val files = used.associateTo(linkedMapOf()) { "density_function/$it.json" to function(terrain, terrain.node(it)!!, modId) }
    for (noise in terrain.noises) {
        files["noise/${noise.noiseId}.json"] = mapOf("firstOctave" to noise.firstOctave, "amplitudes" to noise.amplitudes)
    }
    files["noise_settings/$modId.json"] = noiseSettings(terrain, modId, fullBlock)
    return files
}

private fun reference(value: Any, modId: String): Any = if (value is String) "$modId:$value" else value

private fun function(terrain: Terrain, node: DensityNode, modId: String): Thing {
    val kind = node.kind
    val data: Thing = mapOf("type" to "minecraft:${TYPES[kind] ?: kind.id}")
    val inputs = kind.inputs.map { reference(node.input(it), modId) }
    if (kind == NodeKind.CONSTANT) return data + mapOf("argument" to node.setting("value"))
    if (kind == NodeKind.NOISE) {
        val noise = node.setting("noise")
        val named = if (terrain.noise(noise) != null) "$modId:$noise" else noise
        return data + mapOf("noise" to named, "xz_scale" to node.setting("xz_scale"), "y_scale" to node.setting("y_scale"))
    }
    if (kind == NodeKind.CLAMP) {
        // The only one that Minecraft doesn't let refer to another file, so what it needs goes inside
        val source = terrain.node(node.input("input"))
        val inner = if (source != null) function(terrain, source, modId) else inputs[0]
        return data + mapOf("input" to inner, "min" to node.setting("min"), "max" to node.setting("max"))
    }
    if (kind == NodeKind.SPLINE) {
        val points = (node.setting("points") as List<*>).map { (it as List<*>).let { (at, value, slope) -> mapOf("location" to at, "value" to value, "derivative" to slope) } }
        // A spline wants a function, and a plain number isn't one
        val coordinate = if (inputs[0] is String) inputs[0] else mapOf("type" to "minecraft:constant", "argument" to inputs[0])
        return data + mapOf("spline" to mapOf("coordinate" to coordinate, "points" to points))
    }
    if (inputs.size == 2) return data + mapOf("argument1" to inputs[0], "argument2" to inputs[1])
    if (inputs.isNotEmpty()) return data + mapOf("argument" to inputs[0])
    return data + kind.settings.keys.associateWith(node::setting)
}

private fun noiseSettings(terrain: Terrain, modId: String, fullBlock: (String) -> String): Thing {
    val density = reference(terrain.output, modId)
    fun climate(noise: String): Thing = mapOf(
        "type" to "minecraft:shifted_noise", "noise" to "minecraft:$noise", "shift_x" to "minecraft:shift_x", "shift_y" to 0.0,
        "shift_z" to "minecraft:shift_z", "xz_scale" to 0.25, "y_scale" to 0.0,
    )
    fun block(blockId: String): Thing = mapOf("type" to "minecraft:block", "result_state" to mapOf("Name" to fullBlock(blockId)))
    fun nearSurface(addDepth: Boolean, then: Thing): Thing = mapOf(
        "type" to "minecraft:condition", "then_run" to then,
        "if_true" to mapOf(
            "type" to "minecraft:stone_depth", "surface_type" to "floor", "offset" to 0, "add_surface_depth" to addDepth,
            "secondary_depth_range" to 0,
        ),
    )
    val dry = mapOf("type" to "minecraft:water", "offset" to 0, "surface_depth_multiplier" to 0, "add_stone_depth" to false)
    return mapOf(
        "sea_level" to terrain.seaLevel, "disable_mob_generation" to false, "aquifers_enabled" to false, "ore_veins_enabled" to false,
        "legacy_random_source" to false, "default_block" to mapOf("Name" to fullBlock(terrain.block)),
        "default_fluid" to mapOf("Name" to terrain.fluid) +
            if (terrain.fluid in listOf("minecraft:water", "minecraft:lava")) mapOf("Properties" to mapOf("level" to "0")) else emptyMap(),
        "noise" to mapOf("min_y" to (-64), "height" to 384, "size_horizontal" to 1, "size_vertical" to 2),
        "noise_router" to mapOf("temperature" to climate("temperature"), "vegetation" to climate("vegetation")) +
            listOf("continents", "erosion", "depth", "ridges").associateWith { "minecraft:overworld/$it" } + mapOf(
            "final_density" to mapOf(
                "type" to "minecraft:interpolated", "argument" to mapOf("type" to "minecraft:blend_density", "argument" to density),
            ),
            "initial_density_without_jaggedness" to density,
        ) + listOf(
            "barrier", "fluid_level_floodedness", "fluid_level_spread", "lava", "vein_toggle", "vein_ridged", "vein_gap",
        ).associateWith { 0.0 },
        "spawn_target" to emptyList<Any>(),
        "surface_rule" to mapOf(
            "type" to "minecraft:sequence",
            "sequence" to listOf(
                mapOf(
                    "type" to "minecraft:condition", "then_run" to block("minecraft:bedrock"),
                    "if_true" to mapOf(
                        "type" to "minecraft:vertical_gradient", "random_name" to "minecraft:bedrock_floor",
                        "true_at_and_below" to mapOf("above_bottom" to 0), "false_at_and_above" to mapOf("above_bottom" to 5),
                    ),
                ),
                nearSurface(false, mapOf("type" to "minecraft:condition", "if_true" to dry, "then_run" to block(terrain.topBlock))),
                nearSurface(true, block(terrain.underBlock)),
            ),
        ),
    )
}

