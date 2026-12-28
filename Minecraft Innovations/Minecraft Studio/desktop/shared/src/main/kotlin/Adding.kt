package mcstudio.desktop

import mcstudio.model.*

/** Something the window can add: what one of them is called, and what it can start out as. */
class Kind(val name: String, val templates: List<String>, private val make: (id: String, template: String) -> Thing) {
    /** A new one, with everything it needs to work. */
    fun new(id: String, template: String): Thing {
        require(template in templates) { "Unknown template: ${quoted(template)}. Available: ${templates.joinToString()}" }
        return make(id, template)
    }
}

// Close to Minecraft's own blocks. Whatever a template leaves out is a new block's usual value
private val BLOCKS: Map<String, Thing> = mapOf(
    "stone" to mapOf("requires_tool" to true),
    "deepslate" to mapOf("hardness" to 3.0, "requires_tool" to true),
    "ore" to mapOf("hardness" to 3.0, "resistance" to 3.0, "requires_tool" to true, "tags" to listOf("needs_iron_tool")),
    "deepslate_ore" to mapOf("hardness" to 4.5, "resistance" to 3.0, "requires_tool" to true, "tags" to listOf("needs_iron_tool")),
    "metal_block" to mapOf("material" to "metal", "hardness" to 5.0, "requires_tool" to true, "tags" to listOf("needs_stone_tool")),
    "obsidian" to mapOf("hardness" to 50.0, "resistance" to 1200.0, "requires_tool" to true, "tags" to listOf("needs_diamond_tool")),
    "bedrock" to mapOf("hardness" to -1.0, "resistance" to 3600000.0),
    "planks" to mapOf("material" to "wood", "hardness" to 2.0, "resistance" to 3.0, "tags" to listOf("mineable/axe")),
    "log" to mapOf("material" to "wood", "hardness" to 2.0, "resistance" to 2.0, "tags" to listOf("mineable/axe")),
    "dirt" to mapOf("material" to "dirt", "hardness" to 0.5, "resistance" to 0.5, "tags" to listOf("mineable/shovel")),
    "sand" to mapOf("material" to "sand", "hardness" to 0.5, "resistance" to 0.5, "tags" to listOf("mineable/shovel")),
    "wool" to mapOf("material" to "wool", "hardness" to 0.8, "resistance" to 0.8),
    "glass" to mapOf("material" to "glass", "hardness" to 0.3, "resistance" to 0.3, "transparent" to true),
    "lamp" to mapOf("material" to "glass", "hardness" to 0.3, "resistance" to 0.3, "luminance" to 15),
    "ice" to mapOf(
        "material" to "ice", "hardness" to 0.5, "resistance" to 0.5, "slipperiness" to 0.98, "transparent" to true,
        "tags" to listOf("mineable/pickaxe"),
    ),
    "leaves" to mapOf("material" to "leaves", "hardness" to 0.2, "resistance" to 0.2, "transparent" to true, "tags" to listOf("mineable/hoe")),
    "plant" to mapOf("material" to "plant", "hardness" to 0.0, "resistance" to 0.0, "no_collision" to true, "transparent" to true),
    "crystal" to mapOf("material" to "amethyst", "tags" to listOf("mineable/pickaxe"), "requires_tool" to true),
)

private fun food(nutrition: Int, saturation: Double, vararg more: Pair<String, Any>): Thing =
    mapOf("nutrition" to nutrition, "saturation" to saturation, *more)

private val FOODS = mapOf(
    "snack" to food(1, 0.3, "eat_seconds" to 0.8), "berries" to food(2, 0.1), "cookie" to food(2, 0.1), "apple" to food(4, 0.3),
    "bread" to food(5, 0.6), "raw_meat" to food(3, 0.3, "is_meat" to true), "cooked_meat" to food(8, 0.8, "is_meat" to true),
    "golden_apple" to food(4, 1.2, "can_always_eat" to true),
)

private val DURABILITY = mapOf("wood" to 59, "stone" to 131, "iron" to 250, "gold" to 32, "diamond" to 1561, "netherite" to 2031)

// Attack damage and speed per tier, in the order above. Swords, pickaxes and shovels are the same in every tier
private val ATTACK = mapOf(
    "sword" to List(6) { 3.0 to -2.4 }, "pickaxe" to List(6) { 1.0 to -2.8 }, "shovel" to List(6) { 1.5 to -3.0 },
    "axe" to listOf(6.0 to -3.2, 7.0 to -3.2, 6.0 to -3.1, 6.0 to -3.0, 5.0 to -3.0, 5.0 to -3.0),
    "hoe" to listOf(0.0 to -3.0, -1.0 to -2.0, -2.0 to -1.0, 0.0 to -3.0, -3.0 to 0.0, -4.0 to 0.0),
)

private val TOOLS: Map<String, Thing> = ATTACK.flatMap { (kind, attacks) ->
    DURABILITY.entries.zip(attacks) { (tier, durability), (damage, speed) ->
        "${tier}_$kind" to mapOf("tier" to tier, "attack_damage" to damage, "attack_speed" to speed, "durability" to durability)
    }
}.toMap()

private fun item(id: String, template: String): Thing = mapOf("item_id" to id) + when (template) {
    in FOODS -> mapOf("food" to FOODS[template], "creative_tab" to "food_and_drinks")
    in TOOLS -> mapOf("tool" to TOOLS[template], "creative_tab" to if (template.endsWith("_sword")) "combat" else "tools_and_utilities")
    else -> emptyMap()
}

/** What a mob does, the most important first. */
private fun goals(vararg names: String) = names.mapIndexed { i, name -> mapOf("goal_type" to name, "priority" to i) }

private fun attributes(vararg values: Pair<String, Double>) = values.map { (name, value) -> mapOf("attribute" to name, "value" to value) }

private val MOBS: Map<String, Thing> = mapOf(
    "animal" to mapOf(
        "base_class" to "animal", "width" to 0.9, "height" to 1.4,
        "attributes" to attributes("max_health" to 10.0, "movement_speed" to 0.2),
        "goals" to goals("float_swim", "panic", "breed", "tempt", "follow_parent", "wander_randomly", "look_at_player", "random_look_around"),
        "spawn_rules" to mapOf("category" to "creature"),
    ),
    "monster" to mapOf(
        "base_class" to "monster", "width" to 0.6, "height" to 1.95,
        "attributes" to attributes("max_health" to 20.0, "movement_speed" to 0.25, "attack_damage" to 3.0, "follow_range" to 35.0),
        "goals" to goals("float_swim", "melee_attack", "wander_randomly", "look_at_player", "random_look_around", "hurt_by_target", "nearest_attackable_target"),
        "spawn_rules" to mapOf("category" to "monster"),
    ),
    "pet" to mapOf(
        "base_class" to "tamable_animal", "width" to 0.6, "height" to 0.85,
        "attributes" to attributes("max_health" to 8.0, "movement_speed" to 0.3, "attack_damage" to 2.0),
        "goals" to goals("float_swim", "sit_when_ordered", "melee_attack", "follow_owner", "breed", "wander_randomly", "look_at_player", "random_look_around", "hurt_by_target"),
        "spawn_rules" to mapOf("category" to "creature"),
    ),
    "statue" to mapOf("base_class" to "mob", "width" to 0.6, "height" to 1.8, "attributes" to attributes("max_health" to 20.0)),
)

// They work as they are, from Minecraft's own things. The result is what most people change first
private val RECIPES: Map<String, Thing> = mapOf(
    "crafting_shaped" to mapOf("pattern" to listOf("##", "##"), "key" to mapOf("#" to "minecraft:stick")),
    "crafting_shapeless" to mapOf("ingredients" to listOf("minecraft:stick", "minecraft:string")),
    "smelting" to mapOf("ingredient" to "minecraft:cobblestone", "experience" to 0.1, "cooking_time" to 200),
    "blasting" to mapOf("ingredient" to "minecraft:cobblestone", "experience" to 0.1, "cooking_time" to 100),
    "smoking" to mapOf("ingredient" to "minecraft:beef", "experience" to 0.35, "cooking_time" to 100),
    "campfire_cooking" to mapOf("ingredient" to "minecraft:beef", "experience" to 0.35, "cooking_time" to 600),
    "stonecutting" to mapOf("ingredient" to "minecraft:stone"),
    "smithing_transform" to mapOf(
        "template" to "minecraft:netherite_upgrade_smithing_template", "base" to "minecraft:iron_sword", "addition" to "minecraft:diamond",
    ),
    "brewing" to mapOf("ingredient" to "minecraft:amethyst_shard", "result" to "minecraft:luck"),
)

/** What can be added, by where the mod file keeps it. */
val KINDS: Map<String, Kind> = mapOf(
    "blocks" to Kind("block", BLOCKS.keys.toList()) { id, template -> mapOf("block_id" to id) + BLOCKS.getValue(template) },
    "items" to Kind("item", listOf("plain") + FOODS.keys + TOOLS.keys, ::item),
    "entities" to Kind("mob", MOBS.keys.toList()) { id, template -> mapOf("entity_id" to id) + MOBS.getValue(template) },
    "recipes" to Kind("recipe", RECIPES.keys.toList()) { id, template ->
        mapOf("type" to template, "recipe_id" to id, "result" to "minecraft:diamond") + RECIPES.getValue(template)
    },
)
