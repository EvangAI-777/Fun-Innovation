package mcstudio.codegen

import mcstudio.model.*

/*
 * Data files for Minecraft 1.21.11 and 26.4, made from the ones for 1.21.4.
 *
 * Everything else in the Studio writes the older form, and what Minecraft renamed since then is all in here.
 */

// These only kept a value for later. Minecraft works out by itself how, except that one of them also looks at height 0
private val CACHES = listOf("cache_once", "cache_2d")
private val ONE_INPUT = listOf("abs", "square", "cube", "half_negative", "quarter_negative", "squeeze", "blend_density")
private val TWO_INPUTS = listOf("add", "mul", "min", "max")

@Suppress("UNCHECKED_CAST") private fun Any?.thing() = this as Thing
@Suppress("UNCHECKED_CAST") private fun Any?.things() = this as List<Thing>
private val Thing.kind get() = (this["type"] as String).removePrefix("minecraft:")

/** The same files, by the same kind of path, as this version wants them. */
fun worldgenFiles(files: Map<String, Thing>, version: McVersion): Map<String, Any?> {
    if (!version.newer) return files
    if (!version.newest) {
        return files.mapValues { (path, data) ->
            when {
                path.startsWith("worldgen/biome/") -> biome(data)
                path.startsWith("worldgen/noise_settings/") -> surfaceLevel(data)
                else -> data
            }
        }
    }
    return files.entries.associate { (path, data) ->
        val changed: Any? = when {
            path.startsWith("worldgen/biome/") -> biomeSpawns(biome(data))
            path.startsWith("worldgen/configured_feature/") -> feature(data).first
            path.startsWith("worldgen/placed_feature/") -> {
                // A patch isn't a feature of its own any more, but one block that is placed many times
                val more = files[path.replace("placed_feature", "configured_feature")]?.let { feature(it).second }.orEmpty()
                placed(data).let { it + ("placement" to it["placement"].things() + more) }
            }
            path.startsWith("worldgen/processor_list/") -> states(data)
            path.startsWith("worldgen/density_function/") -> density(data)
            path.startsWith("worldgen/noise/") -> noise(data)
            path.startsWith("worldgen/noise_settings/") -> noiseSettings(data)
            else -> data
        }
        path.replace("worldgen/configured_feature/", "worldgen/feature/") to changed  // a density function can be only a number
    }
}

// --- Blocks ---

/** `{"Name": ...}` is only the name now, or has small letters if there is more to say. */
private fun state(state: Thing): Any? {
    val properties = state["Properties"]
    return if (properties.given) mapOf("id" to state["Name"], "properties" to properties) else state["Name"]
}

/** Everything that `data` has, with every block in the new form. */
private fun states(data: Any?): Any? = when {
    data is List<*> -> data.map(::states)
    data !is Map<*, *> -> data
    // Something that picks a block. Ours always pick the same one
    data["type"] == "minecraft:simple_state_provider" -> state(data["state"].thing()).let { if (it is String) mapOf("id" to it) else it }
    "Name" in data -> state(data.thing())
    else -> data.mapValues { states(it.value) }
}

// --- Biomes and features ---

/** The colors of the air moved from `effects` to `attributes`, and colors are text. */
private fun biome(data: Thing): Thing {
    val effects = data["effects"].thing().mapValues { (key, value) -> if (key.endsWith("_color")) "#" + hex(value as Int).lowercase() else value }
    val air = listOf("sky_color", "fog_color", "water_fog_color").filter { it in effects }
    return data + mapOf("attributes" to air.associate { "minecraft:visual/$it" to effects[it] }, "effects" to effects - air.toSet())
}

private fun biomeSpawns(data: Thing): Thing {
    val spawns = mapOf("spawn_costs" to data["spawn_costs"], "spawns_by_category" to data["spawners"])
    val attributes = data["attributes"].thing() +
        ("minecraft:gameplay/natural_mob_spawns" to mapOf("modifier" to "overlay", "argument" to spawns))
    return data - setOf("spawn_costs", "spawners") + ("attributes" to attributes)
}

/** How many of a mob come at once, for 26.4. */
fun groupSize(least: Int, most: Int): Any =
    if (least == most) least else mapOf("type" to "minecraft:uniform", "min_inclusive" to least, "max_inclusive" to most)

/** A feature, and what a place for it has to say in addition. */
private fun feature(data: Thing): Pair<Thing, List<Thing>> {
    var config = states(data["config"]).thing()
    when (data.kind) {
        "flower", "random_patch" -> {
            val inner = config["feature"].thing()
            fun around(spread: Any?) = (spread as Int).let { mapOf("type" to "minecraft:trapezoid", "min" to -it, "max" to it, "plateau" to 0) }
            val sideways = around(config["xz_spread"])
            return inner["feature"].thing().let { mapOf("type" to it["type"]) + it["config"].thing() } to listOf(
                mapOf("type" to "minecraft:count", "count" to config["tries"]),
                mapOf("type" to "minecraft:offset", "x" to sideways, "y" to around(config["y_spread"]), "z" to sideways),
            ) + inner["placement"].things()
        }
        // The same dirt as before, and only where there is none yet
        "tree" -> config = config - setOf("force_dirt", "dirt_provider") + ("below_trunk_provider" to "minecraft:soil_beneath_tree")
        "lake" -> {
            fun everythingBut(tag: String) =
                mapOf("type" to "minecraft:not", "predicate" to mapOf("type" to "minecraft:matching_block_tag", "tag" to "minecraft:$tag"))
            config = config + mapOf(
                "can_place_feature" to mapOf("type" to "minecraft:true"),
                "can_replace_with_air_or_fluid" to everythingBut("features_cannot_replace"),
                "can_replace_with_barrier" to everythingBut("lava_pool_stone_cannot_replace"),
            )
            // Its middle goes where its corner went before. Without this, only a third as many lakes find a good place
            return mapOf("type" to data["type"]) + config to listOf(mapOf("type" to "minecraft:offset", "x" to 8, "y" to 0, "z" to 8))
        }
        "spring_feature" -> {
            val fluid = config["state"].let { if (it is Map<*, *>) it["id"] else it }
            config = config + ("state" to mapOf("id" to fluid, "properties" to mapOf("level" to "8", "source" to "true")))
        }
        "disk" -> config = config + ("state_provider" to config["state_provider"].thing()["fallback"])
        "vegetation_patch" ->
            config = config + ("vegetation_feature" to mapOf("feature" to mapOf("type" to "minecraft:no_op"), "placement" to emptyList<Thing>()))
    }
    return mapOf("type" to data["type"]) + config to emptyList()
}

private fun placed(data: Thing): Thing = data + ("placement" to states(data["placement"]).things().map {
    if (it["type"] != "minecraft:random_offset") return@map it
    mapOf("type" to "minecraft:offset", "x" to it["xz_spread"], "y" to it["y_spread"], "z" to it["xz_spread"])
})

// --- Terrain ---

/** Between these many blocks, Minecraft works out a value from its neighbors. */
private fun upscale(input: Any?, vararg sizes: Int): Thing = mapOf("type" to "minecraft:upscale", "input" to input) +
    listOf("x", "y", "z").zip(sizes.toList()).associate { (axis, size) -> axis to mapOf("cell_size" to size, "mode" to "interpolate_linear") }

/** A density function, with everything inside it. */
private fun density(data: Any?): Any? {
    if (data !is Map<*, *>) return data
    val function = data.thing()
    return when (val kind = function.kind) {
        "constant" -> data["argument"]
        in CACHES -> mapOf("type" to "minecraft:cache", "input" to density(data["argument"]))
        "flat_cache" -> {
            val atZero = mapOf("type" to "minecraft:slice", "axis" to "y", "coordinate" to 0, "input" to density(data["argument"]))
            mapOf("type" to "minecraft:cache", "input" to atZero)
        }
        "interpolated" -> upscale(density(data["argument"]), 4, 8, 4)
        "y_clamped_gradient" -> mapOf(
            "type" to "minecraft:gradient", "axis" to "y", "from_coordinate" to data["from_y"], "to_coordinate" to data["to_y"],
            "from_value" to data["from_value"], "to_value" to data["to_value"],
        )
        in ONE_INPUT -> mapOf("type" to "minecraft:$kind", "input" to density(data["argument"]))
        in TWO_INPUTS -> mapOf("type" to "minecraft:$kind", "left" to density(data["argument1"]), "right" to density(data["argument2"]))
        "clamp" -> function + ("input" to density(data["input"]))
        "spline" -> data["spline"].thing().let { function + ("spline" to it + ("coordinate" to density(it["coordinate"]))) }
        else -> data
    }
}

private fun noise(data: Thing): Thing = mapOf(
    "base_octave" to data["firstOctave"], "octave_count" to (data["amplitudes"] as List<*>).size, "amplitude_modifiers" to data["amplitudes"],
    "normalize" to "legacy",  // as strong as it always was
)

/** The height of the ground, for the places that only need it roughly. */
private fun topOf(density: Any?, first: String, second: String): Thing = mapOf(
    "type" to "minecraft:find_top_surface", "density" to mapOf("type" to "minecraft:add", first to -0.390625, second to density),
    "lower_bound" to -64, "upper_bound" to 320.0, "cell_height" to 8,
)

private fun surfaceLevel(data: Thing): Thing {
    val router = data["noise_router"].thing()
    val surface = topOf(router["initial_density_without_jaggedness"], "argument1", "argument2")
    return data + ("noise_router" to router - "initial_density_without_jaggedness" + ("preliminary_surface_level" to surface))
}

private fun noiseSettings(data: Thing): Thing {
    val router = data["noise_router"].thing()
    val surface = topOf(router["initial_density_without_jaggedness"], "left", "right")
    val climate = listOf("temperature", "vegetation", "continents", "erosion", "depth", "ridges").associateWith { "minecraft:overworld/$it" }
    return mapOf(
        "sea_level" to data["sea_level"],
        "disable_mob_generation" to data["disable_mob_generation"],
        "legacy_random_source" to data["legacy_random_source"],
        "default_fluid" to data["default_fluid"].thing()["Name"],
        "noise" to data["noise"].thing().let { mapOf("min_y" to it["min_y"], "height" to it["height"]) },
        "noise_router" to climate + mapOf(
            // Structures used to dig their place in the ground without being asked
            "final_density" to mapOf(
                "type" to "minecraft:add", "left" to density(router["final_density"]), "right" to mapOf("type" to "minecraft:beardifier"),
            ),
            "chunk_surface_level" to upscale(surface, 16, 1, 16),
        ),
        "spawn_target" to data["spawn_target"],
        // The block that everything is made of comes last
        "material_rule" to mapOf(
            "type" to "minecraft:sequence",
            "sequence" to states(data["surface_rule"].thing()["sequence"]).things() +
                mapOf("type" to "minecraft:block", "result_state" to state(data["default_block"].thing())),
        ),
    )
}

// --- Loot ---

/** `conditions` is one `condition` now, `functions` are a `modifier`, and both have a `type`. */
fun lootTable(data: Thing, version: McVersion): Thing =
    if (version.newest) loot(data, lootKnows(data["type"] as String)).thing() else data

/** What Minecraft can tell a table of this type, among the things that ours ask for. */
fun lootKnows(tableType: String): Set<String> = when (tableType.removePrefix("minecraft:")) {
    "generic" -> setOf("killer", "player", "tool", "block_entity")
    "entity" -> setOf("killer", "player")
    "block", "block_interact", "advancement_location" -> setOf("tool", "block_entity")
    "enchanted_damage" -> setOf("killer")
    "container_process" -> setOf("block_entity")
    "fishing", "archaeology", "shearing", "vault", "enchanted_item", "entity_interact" -> setOf("tool")
    else -> emptySet()
}

// Since 26.4 a world doesn't start when a table asks for something it can't know. Before, these did nothing or were never true
val LOOT_NEEDS = mapOf(
    "match_tool" to "tool", "killed_by_player" to "player", "random_chance_with_enchanted_bonus" to "killer",
    "apply_bonus" to "tool", "copy_name" to "block_entity", "enchanted_count_increase" to "killer",
)

private fun loot(data: Any?, knows: Set<String>): Any? {
    if (data is List<*>) return data.map { loot(it, knows) }
    if (data !is Map<*, *>) return data
    fun can(name: Any?) = LOOT_NEEDS[(name as String).removePrefix("minecraft:")].let { it == null || it in knows }
    val done = linkedMapOf<String, Any?>()
    for ((key, value) in data.thing()) {
        when {
            key == "conditions" -> {
                val terms = loot(value, knows) as List<*>
                if (terms.isNotEmpty()) done["condition"] = terms.singleOrNull() ?: mapOf("type" to "minecraft:all_of", "terms" to terms)
            }
            key == "functions" -> {
                val kept = value.things().filter { can(it["function"]) }
                if (kept.isNotEmpty()) done["modifier"] = loot(kept, knows)
            }
            // Without a killer there's no looting either, and that leaves the plain chance
            key == "condition" && !can(value) -> return mapOf("type" to "minecraft:random_chance", "chance" to (data["unenchanted_chance"] ?: 0.0))
            key == "condition" || key == "function" -> done["type"] = value
            else -> done[key] = loot(value, knows)
        }
    }
    val type = done["type"]
    if (type == "minecraft:exploration_map" && !(done["destination"] as String).startsWith("#")) done["destination"] = "#${done["destination"]}"
    if (type == "minecraft:item" && done["name"] in listOf("map", "minecraft:map")) realMap(done)
    if (type == "minecraft:tag" && "name" in done) done["items"] = "#${done.remove("name")}"
    return done
}

/** Since 26.3 an exploration map is a filled map from the start. If there's nothing to find, it's an empty one, as before. */
private fun realMap(entry: MutableMap<String, Any?>) {
    val modifiers = entry["modifier"]?.things().orEmpty()
    val at = modifiers.indexOfFirst { it["type"] == "minecraft:exploration_map" }
    if (at < 0) return
    entry["name"] = "minecraft:filled_map"
    val empty = mapOf(
        "type" to "minecraft:filtered", "item_filter" to mapOf("predicates" to mapOf("minecraft:map_id" to emptyMap<String, Any?>())),
        "on_fail" to mapOf("type" to "minecraft:set_item", "item" to "minecraft:map"),
    )
    entry["modifier"] = modifiers.take(at + 1) + empty + modifiers.drop(at + 1)
}
