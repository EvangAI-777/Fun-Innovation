package mcstudio.model

// Recipes, loot and advancements.

/**
 * A recipe of any kind. The ones that make items have a `resultNbt`: extra data on what they make, such as `{Charge:5}`.
 * On 1.21 it ends up in the item's custom data, and on 1.20 it is the item's tag.
 */
sealed interface Recipe {
    val recipeId: String
    val result: String
    val resultNbt: String get() = ""

    /** What the file calls this kind of recipe. */
    val type: String

    fun data(): Thing

    companion object {
        fun read(data: Thing): Recipe = Fields(data, "a recipe").run {
            val id = { text("recipe_id") }
            val nbt = { text("result_nbt", "") }
            when (val type = text("type", "")) {
                "crafting_shaped" -> ShapedRecipe(id(), texts("pattern", needed = true), textMap("key", needed = true), text("result"), whole("count", 1), nbt())
                "crafting_shapeless" -> ShapelessRecipe(id(), texts("ingredients", needed = true), text("result"), whole("count", 1), nbt())
                "stonecutting" -> StonecuttingRecipe(id(), text("ingredient"), text("result"), whole("count", 1), nbt())
                "smithing_transform" -> SmithingRecipe(id(), text("template"), text("base"), text("addition"), text("result"), nbt())
                "brewing" -> BrewingRecipe(id(), text("ingredient"), text("result"), text("base", "minecraft:awkward"))
                "custom" -> CustomRecipe(
                    id(), text("type_id"), texts("ingredients", needed = true), text("result"), whole("count", 1), map("values"), nbt(),
                )
                else -> {
                    val stove = kindOf<Stove>(type) ?: throw IllegalArgumentException("Unknown recipe type: ${quoted(type)}")
                    CookingRecipe(
                        id(), stove, text("ingredient"), text("result"), number("experience", stove.experience),
                        whole("cooking_time", stove.time), nbt(),
                    )
                }
            }
        }
    }
}

/** On a crafting table, with a place for everything. The key says which item each letter of the pattern is. */
data class ShapedRecipe(
    override val recipeId: String, val pattern: List<String>, val key: Map<String, String>, override val result: String, val count: Int,
    override val resultNbt: String,
) : Recipe {
    override val type get() = "crafting_shaped"

    init {
        require(pattern.size in 1..3) { "Pattern must have 1-3 rows, got ${pattern.size}" }
        pattern.find { it.length > 3 }?.let { throw IllegalArgumentException("Pattern row too wide: ${quoted(it)} (max 3)") }
    }

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "pattern" to pattern, "key" to key, "result" to result, "count" to count,
    ).with("result_nbt", resultNbt)
}

data class ShapelessRecipe(
    override val recipeId: String, val ingredients: List<String>, override val result: String, val count: Int, override val resultNbt: String,
) : Recipe {
    override val type get() = "crafting_shapeless"

    init {
        require(ingredients.size in 1..9) { "Must have 1-9 ingredients, got ${ingredients.size}" }
    }

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "ingredients" to ingredients, "result" to result, "count" to count,
    ).with("result_nbt", resultNbt)
}

/** What something gets cooked on, with the time and experience it usually takes and gives. */
enum class Stove(val experience: Double, val time: Int) {
    SMELTING(0.1, 200),
    BLASTING(0.1, 100),
    SMOKING(0.1, 100),
    CAMPFIRE_COOKING(0.0, 600),  // slow and without experience, but Minecraft wants the number anyway
}

data class CookingRecipe(
    override val recipeId: String, val stove: Stove, val ingredient: String, override val result: String, val experience: Number, val cookingTime: Int,
    override val resultNbt: String,
) : Recipe {
    override val type get() = stove.id

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "ingredient" to ingredient, "result" to result, "experience" to experience,
        "cooking_time" to cookingTime,
    ).with("result_nbt", resultNbt)
}

data class StonecuttingRecipe(
    override val recipeId: String, val ingredient: String, override val result: String, val count: Int, override val resultNbt: String,
) : Recipe {
    override val type get() = "stonecutting"

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "ingredient" to ingredient, "result" to result, "count" to count,
    ).with("result_nbt", resultNbt)
}

data class SmithingRecipe(
    override val recipeId: String, val template: String, val base: String, val addition: String, override val result: String, override val resultNbt: String,
) : Recipe {
    override val type get() = "smithing_transform"

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "template" to template, "base" to base, "addition" to addition, "result" to result,
    ).with("result_nbt", resultNbt)
}

/**
 * Turns bottles of one potion into another. `base` and `result` are potions, not items: a splash potion of the base becomes
 * a splash potion of the result. Data packs can't have these, only mods.
 */
data class BrewingRecipe(override val recipeId: String, val ingredient: String, override val result: String, val base: String) : Recipe {
    override val type get() = "brewing"

    override fun data() = mapOf("type" to type, "recipe_id" to recipeId, "ingredient" to ingredient, "result" to result, "base" to base)
}

/**
 * A recipe of one of the mod's own types. Each ingredient belongs to the slot with the same number, and the slots after the
 * last one have to be empty. `values` sets the type's fields, and those left out get their default.
 */
data class CustomRecipe(
    override val recipeId: String, val typeId: String, val ingredients: List<String>, override val result: String, val count: Int, val values: Thing,
    override val resultNbt: String,
) : Recipe {
    override val type get() = "custom"

    override fun data() = mapOf(
        "type" to type, "recipe_id" to recipeId, "type_id" to typeId, "ingredients" to ingredients, "result" to result, "count" to count,
        "values" to values,
    ).with("result_nbt", resultNbt)
}

/**
 * A new kind of recipe, for a machine the mod adds. `inputs` is how many slots the machine takes ingredients from. `fields`
 * are the values each recipe has besides its ingredients and result, such as how long it takes.
 */
data class CustomRecipeType(val typeId: String, val inputs: Int, val fields: List<DataField>) {
    init {
        require(Regex("[a-z][a-z0-9_]*").matches(typeId)) {
            "Invalid recipe type ID: ${quoted(typeId)}. Use a-z, 0-9 and underscore, starting with a letter"
        }
    }

    fun data() = mapOf("type_id" to typeId, "inputs" to inputs, "fields" to fields.map { it.data() })

    companion object {
        fun read(data: Thing) = Fields(data, "a recipe type").run {
            CustomRecipeType(text("type_id"), whole("inputs", 1), things("fields", DataField::read))
        }
    }
}

enum class LootCondition {
    SURVIVES_EXPLOSION, KILLED_BY_PLAYER, RANDOM_CHANCE, MATCH_TOOL, SILK_TOUCH, WITHOUT_SILK_TOUCH, BIOME, RANDOM_CHANCE_WITH_LOOTING,
}

enum class LootFunction {
    SET_COUNT, ENCHANT_RANDOMLY, APPLY_BONUS, EXPLOSION_DECAY, COPY_NAME, FURNACE_SMELT, LOOTING_ENCHANT, SET_NBT, EXPLORATION_MAP,
}

enum class LootEntryType {
    ITEM,
    TAG,  // any one item with the tag
    TABLE,  // whatever another loot table gives
    EMPTY,  // nothing, so the other entries are not picked every time
}

/**
 * One thing a loot pool can give. `itemId` names the item, tag or loot table, whichever `entryType` says, and means nothing
 * for an empty one. The params go from a condition or function to its settings: `random_chance` to `{"chance": 0.3}`.
 */
data class LootEntry(
    val itemId: String,
    val weight: Int,
    val countMin: Int,
    val countMax: Int,
    val conditions: List<LootCondition>,
    val functions: List<LootFunction>,
    val entryType: LootEntryType,
    val functionParams: Thing,
    val conditionParams: Thing,
) {
    fun data() = mapOf(
        "item_id" to itemId, "weight" to weight, "count_min" to countMin, "count_max" to countMax,
        "conditions" to conditions.map { it.id }, "functions" to functions.map { it.id },
    ).with("entry_type", if (entryType == LootEntryType.ITEM) null else entryType.id)
        .with("function_params", functionParams).with("condition_params", conditionParams)

    companion object {
        fun read(data: Thing) = Fields(data, "a loot entry").run {
            val type = kind("entry_type", LootEntryType.ITEM)
            LootEntry(
                if (type == LootEntryType.EMPTY) text("item_id", "") else text("item_id"), whole("weight", 1), whole("count_min", 1),
                whole("count_max", 1), kinds("conditions"), kinds("functions"), type, map("function_params"), map("condition_params"),
            )
        }
    }
}

data class LootPool(
    val rollsMin: Int, val rollsMax: Int, val bonusRolls: Number, val entries: List<LootEntry>, val conditions: List<LootCondition>,
    val conditionParams: Thing,
) {
    fun data() = mapOf(
        "rolls_min" to rollsMin, "rolls_max" to rollsMax, "bonus_rolls" to bonusRolls, "entries" to entries.map { it.data() },
        "conditions" to conditions.map { it.id },
    ).with("condition_params", conditionParams)

    companion object {
        fun read(data: Thing) = Fields(data, "a loot pool").run {
            LootPool(
                whole("rolls_min", 1), whole("rolls_max", 1), number("bonus_rolls", 0.0), things("entries", LootEntry::read),
                kinds("conditions"), map("condition_params"),
            )
        }
    }
}

/** What a block, mob or chest gives. The type is block, entity or chest. */
data class LootTable(val tableId: String, val tableType: String, val pools: List<LootPool>) {
    fun data() = mapOf("table_id" to tableId, "table_type" to tableType, "pools" to pools.map { it.data() })

    companion object {
        fun read(data: Thing) = Fields(data, "a loot table").run {
            LootTable(text("table_id"), text("table_type", "block"), things("pools", LootPool::read))
        }
    }
}

enum class AdvancementFrame { TASK, GOAL, CHALLENGE }

data class AdvancementCriterion(val name: String, val trigger: String, val conditions: Thing) {
    fun data() = mapOf("name" to name, "trigger" to trigger, "conditions" to conditions)

    companion object {
        fun read(data: Thing) = Fields(data, "a criterion").run { AdvancementCriterion(text("name"), text("trigger"), map("conditions")) }
    }
}

data class AdvancementDisplay(
    val icon: String,  // an item, such as minecraft:diamond
    val title: String,
    val description: String,
    val frame: AdvancementFrame,
    val showToast: Boolean,
    val announceToChat: Boolean,
    val hidden: Boolean,
) {
    fun data() = mapOf(
        "icon" to icon, "title" to title, "description" to description, "frame" to frame.id, "show_toast" to showToast,
        "announce_to_chat" to announceToChat, "hidden" to hidden,
    )

    companion object {
        fun read(data: Thing) = Fields(data, "an advancement's display").run {
            AdvancementDisplay(
                text("icon"), text("title"), text("description"), kind("frame", AdvancementFrame.TASK), yes("show_toast", true),
                yes("announce_to_chat", true), yes("hidden"),
            )
        }
    }
}

data class Advancement(
    val advancementId: String,
    val display: AdvancementDisplay,
    val criteria: List<AdvancementCriterion>,
    val parent: String?,  // none for the first one of a tab
    val requirements: List<List<String>>?,  // none when all criteria are needed
) {
    init {
        require(Regex("[a-z][a-z0-9_/]{0,127}").matches(advancementId)) {
            "Invalid advancement ID: ${quoted(advancementId)}. Must be lowercase, start with a letter, contain only a-z, 0-9, underscore, slash."
        }
    }

    // An empty parent or empty requirements stay in the file. They aren't the same as none
    fun data(): Thing = mapOf("advancement_id" to advancementId, "display" to display.data(), "criteria" to criteria.map { it.data() }) +
        listOfNotNull(parent?.let { "parent" to it }, requirements?.let { "requirements" to it })

    companion object {
        fun read(data: Thing) = Fields(data, "an advancement").run {
            Advancement(
                text("advancement_id"), inside("display", AdvancementDisplay::read) ?: throw IllegalArgumentException("There is no display for an advancement"),
                things("criteria", AdvancementCriterion::read), textOrNull("parent"), if (any("requirements") == null) null else textLists("requirements"),
            )
        }
    }
}
