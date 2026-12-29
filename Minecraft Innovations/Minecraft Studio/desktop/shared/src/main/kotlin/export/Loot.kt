package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

// Loot tables as Minecraft's JSON.

/** An ID or #tag with a namespace, which is the mod's if it has none. */
internal fun fullName(name: String, modId: String): String = name.removePrefix("#").let { if (":" in it) it else "$modId:$it" }

/** The loot table that gives one random item with a tag. The mod's own tables keep their names. */
internal fun tagTable(tag: String, taken: Set<String>): String {
    var folder = "any_of"
    val name = tag.replace(":", "/")
    while ("$folder/$name" in taken) folder += "_"
    return "$folder/$name"
}

/** Whether something in the tables gives a treasure map. */
internal val List<LootTable>.hasMaps: Boolean
    get() = any { table -> table.pools.any { pool -> pool.entries.any { LootFunction.EXPLORATION_MAP in it.functions } } }

private val Any?.number get() = (this as Number).d

class LootJson(private val project: ModProject, private val mc: McVersion) {
    /** The project's tables, plus one for each block that lists drops but has no table. The tools and biomes in them have full IDs. */
    val tables: List<LootTable> = run {
        val defined = project.lootTables.map { it.tableId }.toSet()
        val drops = project.blocks.filter { it.drops.isNotEmpty() && "blocks/${it.blockId}" !in defined }.map { block ->
            LootTable("blocks/${block.blockId}", "block", block.drops.map(::poolOf))
        }
        (project.lootTables + drops).map(::nameTools)
    }

    val taken = tables.map { it.tableId }.toSet()

    private fun poolOf(drop: BlockDrop): LootPool {
        val condition = if (drop.requiresSilkTouch) LootCondition.SILK_TOUCH else LootCondition.SURVIVES_EXPLOSION
        val entry = LootEntry(
            drop.itemId, 1, drop.countMin, drop.countMax, listOf(condition), emptyList(), LootEntryType.ITEM, emptyMap(), emptyMap(),
        )
        return LootPool(1, 1, 0.0, listOf(entry), emptyList(), emptyMap())
    }

    private fun nameTools(table: LootTable): LootTable = table.copy(pools = table.pools.map { pool ->
        pool.copy(conditionParams = named(pool.conditionParams), entries = pool.entries.map { it.copy(conditionParams = named(it.conditionParams)) })
    })

    private fun fullBiome(biome: String): String {
        val tag = if (biome.startsWith("#")) "#" else ""
        val name = biome.removePrefix("#")
        if (":" in name) return tag + name
        return "$tag${if (tag.isEmpty() && project.biomes.any { it.biomeId == name }) project.modId else "minecraft"}:$name"
    }

    private fun named(params: Thing): Thing {
        fun change(params: Thing, condition: LootCondition, key: String, full: (String) -> String): Thing {
            val settings = params.of(condition)
            if (key !in settings) return params
            val names = settings[key].let { if (it is String) listOf(it) else settings.texts(key) }
            return params + (condition.id to settings + (key to names.map(full)))
        }
        return change(change(params, LootCondition.MATCH_TOOL, "items") { fullItemId(project, it) }, LootCondition.BIOME, "biomes", ::fullBiome)
    }

    fun table(table: LootTable): Thing = mapOf(
        "type" to "minecraft:${table.tableType}",
        "pools" to table.pools.map { pool ->
            val rolls = if (pool.rollsMin == pool.rollsMax) pool.rollsMin else uniform(pool.rollsMin, pool.rollsMax)
            mapOf("rolls" to rolls, "entries" to pool.entries.map(::entry))
                .with("bonus_rolls", pool.bonusRolls.takeIf { it.d != 0.0 }).with("conditions", conditions(pool.conditions, pool.conditionParams))
        },
    )

    private fun uniform(low: Any?, high: Any?) = mapOf("type" to "minecraft:uniform", "min" to low, "max" to high)

    /** An entry that gives what another table gives. */
    fun link(table: String): Thing = mapOf("type" to "minecraft:loot_table", (if (mc.atLeast("1.20.5")) "value" else "name") to table)

    private fun entry(entry: LootEntry): Thing {
        val name = fullName(entry.itemId, project.modId)
        val made = when (entry.entryType) {
            // Minecraft gives every item in a tag the full weight, and skips the entry's functions.
            // A table of its own for the tag makes both work.
            LootEntryType.TAG -> link("${project.modId}:${tagTable(name, taken)}")
            LootEntryType.TABLE -> link(name)
            LootEntryType.EMPTY -> mapOf("type" to "minecraft:empty")
            LootEntryType.ITEM -> mapOf("type" to "minecraft:item", "name" to name)
        }
        val count = if (entry.countMin == 1 && entry.countMax == 1) emptyList()
            else listOf(mapOf("function" to "minecraft:set_count", "count" to uniform(entry.countMin, entry.countMax)))
        val functions = (entry.functions - LootFunction.SET_COUNT).map { function(it, entry.functionParams.of(it)) }
        return made.with("weight", entry.weight.takeIf { it != 1 }).with("functions", count + functions)
            .with("conditions", conditions(entry.conditions, entry.conditionParams))
    }

    private fun conditions(all: List<LootCondition>, params: Thing) = all.map { condition(it, params.of(it)) }

    private fun condition(condition: LootCondition, params: Thing): Thing {
        fun a(kind: String, vararg more: Pair<String, Any?>) = mapOf("condition" to "minecraft:$kind", *more)
        return when (condition) {
            LootCondition.RANDOM_CHANCE -> a("random_chance", "chance" to params.or("chance", 0.5))
            LootCondition.SILK_TOUCH -> a("match_tool", "predicate" to mc.silkTouch())
            LootCondition.WITHOUT_SILK_TOUCH -> a("inverted", "term" to a("match_tool", "predicate" to mc.silkTouch()))
            LootCondition.MATCH_TOOL -> {
                val items = params.texts("items")
                a("match_tool", "predicate" to when {
                    items.isEmpty() -> emptyMap()
                    // A tag stands alone, not in a list
                    items.size > 1 || !items[0].startsWith("#") -> mapOf("items" to items)
                    mc.atLeast("1.20.5") -> mapOf("items" to items[0])
                    else -> mapOf("tag" to items[0].drop(1))
                })
            }
            LootCondition.BIOME -> {
                val biomes = params.texts("biomes")
                when {
                    biomes.isEmpty() -> a("location_check", "predicate" to emptyMap<String, Any?>())
                    mc.atLeast("1.20.5") -> a("location_check", "predicate" to mapOf("biomes" to (biomes.singleOrNull() ?: biomes)))
                    // Older versions check a single biome at a time
                    else -> biomes.map { a("location_check", "predicate" to mapOf("biome" to it)) }.let { it.singleOrNull() ?: a("any_of", "terms" to it) }
                }
            }
            LootCondition.RANDOM_CHANCE_WITH_LOOTING -> {
                val chance = params.or("chance", 0.025)
                val more = params.or("looting_multiplier", 0.01)
                if (mc.atLeast("1.21")) a(
                    "random_chance_with_enchanted_bonus", "enchantment" to "minecraft:looting", "unenchanted_chance" to chance,
                    "enchanted_chance" to mapOf(
                        "type" to "minecraft:linear", "base" to if (chance is Int && more is Int) chance + more else chance.number + more.number,
                        "per_level_above_first" to more,
                    ),
                ) else a("random_chance_with_looting", "chance" to chance, "looting_multiplier" to more)
            }
            LootCondition.SURVIVES_EXPLOSION, LootCondition.KILLED_BY_PLAYER -> a(condition.id)
        }
    }

    /** With vanilla's usual settings. */
    private fun function(function: LootFunction, params: Thing): Thing {
        fun a(kind: String, vararg more: Pair<String, Any?>) = mapOf("function" to "minecraft:$kind", *more)
        return when (function) {
            LootFunction.ENCHANT_RANDOMLY -> a(function.id).with(if (mc.atLeast("1.21")) "options" else "enchantments", params["enchantments"].takeIf { it.given })
            LootFunction.SET_NBT -> a(if (mc.atLeast("1.20.5")) "set_custom_data" else function.id, "tag" to params.or("nbt", "{}"))
            LootFunction.EXPLORATION_MAP -> a(
                function.id, "destination" to params.or("destination", "minecraft:on_treasure_maps"), "decoration" to params.or("decoration", "red_x"),
                "zoom" to params.or("zoom", 2), "skip_existing_chunks" to params.or("skip_existing_chunks", true),
            )
            LootFunction.APPLY_BONUS -> a(function.id, "enchantment" to "minecraft:fortune", "formula" to "minecraft:ore_drops")
            LootFunction.COPY_NAME -> a(function.id, "source" to "block_entity")
            LootFunction.LOOTING_ENCHANT -> {
                val count = uniform(params.or("min", 0), params.or("max", 1))
                if (mc.atLeast("1.21")) a("enchanted_count_increase", "enchantment" to "minecraft:looting", "count" to count) else a(function.id, "count" to count)
            }
            LootFunction.EXPLOSION_DECAY, LootFunction.FURNACE_SMELT, LootFunction.SET_COUNT -> a(function.id)
        }
    }

    /** A setting, or what it usually is. */
    private fun Thing.or(name: String, usual: Any): Any? = getOrDefault(name, usual)
}
