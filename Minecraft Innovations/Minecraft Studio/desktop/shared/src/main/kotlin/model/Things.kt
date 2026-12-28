package mcstudio.model

// Blocks, items, mobs and the values they hold.
// Every class here reads itself from a mod file with `read`, which knows what is left out, and goes back into one with `data`.

/** One named value that a mod saves or sends. Without a default it starts at false, 0, empty text or position 0 0 0. */
data class DataField(val name: String, val dataType: DataType, val default: Any?) {
    init {
        require(NAME.matches(name)) {
            "Invalid field name: ${quoted(name)}. Must start with a letter and contain only a-z, 0-9 and underscore."
        }
    }

    fun data() = mapOf("name" to name, "data_type" to dataType.id, "default" to default)

    companion object {
        private val NAME = Regex("[a-z][a-z0-9_]{0,63}")

        fun read(data: Thing) = Fields(data, "a field").run { DataField(text("name"), kind("data_type", DataType.INTEGER), any("default")) }
    }
}

enum class DataType { BOOLEAN, INTEGER, LONG, DECIMAL, TEXT, BLOCK_POS }

enum class BlockMaterial { STONE, WOOD, DIRT, METAL, SAND, WOOL, GLASS, ICE, LEAVES, PLANT, CORAL, AMETHYST, NETHER, SCULK }

/** An item dropped when a block is broken. */
data class BlockDrop(val itemId: String, val countMin: Int, val countMax: Int, val requiresSilkTouch: Boolean) {
    fun data() = mapOf("item_id" to itemId, "count_min" to countMin, "count_max" to countMax, "requires_silk_touch" to requiresSilkTouch)

    companion object {
        fun read(data: Thing) = exactly(data, "a block drop") {
            BlockDrop(text("item_id"), whole("count_min", 1), whole("count_max", 1), yes("requires_silk_touch"))
        }
    }
}

/** What a block holds besides its state. Every placed block has its own. */
data class BlockEntity(
    val fields: List<DataField>,  // each gets a getter and a setter
    val inventorySize: Int,  // slots. Multiples of 9 up to 54 open like a chest, and 5 like a hopper
    val tickLines: List<String>,  // Java, with level, pos, state and entity. 20 times a second
    val synced: Boolean,  // whether players' games get to know the fields too
) {
    init {
        require(inventorySize in 0..256) { "Inventory size must be 0-256, got $inventorySize" }
    }

    fun data() = mapOf("fields" to fields.map { it.data() }, "inventory_size" to inventorySize, "tick_lines" to tickLines, "synced" to synced)

    companion object {
        fun read(data: Thing) = Fields(data, "a block entity").run {
            BlockEntity(things("fields", DataField::read), whole("inventory_size", 0), texts("tick_lines"), yes("synced"))
        }
    }
}

data class Block(
    val blockId: String,
    val material: BlockMaterial,
    val hardness: Number,
    val resistance: Number,
    val requiresTool: Boolean,
    val luminance: Int,
    val slipperiness: Number,
    val noCollision: Boolean,
    val transparent: Boolean,
    val drops: List<BlockDrop>,
    val hasBlockItem: Boolean,
    val tags: List<String>,  // such as mineable/pickaxe and needs_iron_tool
    val blockEntity: BlockEntity?,
    val sides: Map<String, String>,  // sides with a texture of their own: up is ruby_log_top, or minecraft:block/oak_log_top
) {
    init {
        checkId(blockId, "block")
        require(hardness.d >= -1) { "Hardness must be >= -1.0, got ${hardness.shown}" }
        require(resistance.d >= 0) { "Resistance must be >= 0, got ${resistance.shown}" }
        require(luminance in 0..15) { "Luminance must be 0-15, got $luminance" }
        checkSides(sides, "A block")
    }

    fun data() = mapOf(
        "block_id" to blockId, "material" to material.id, "hardness" to hardness, "resistance" to resistance,
        "requires_tool" to requiresTool, "luminance" to luminance, "slipperiness" to slipperiness, "no_collision" to noCollision,
        "transparent" to transparent, "drops" to drops.map { it.data() }, "has_block_item" to hasBlockItem, "tags" to tags,
        "block_entity" to blockEntity?.data(), "sides" to sides,
    )

    companion object {
        fun read(data: Thing) = Fields(data, "a block").run {
            Block(
                text("block_id"), kind("material", BlockMaterial.STONE), number("hardness", 1.5), number("resistance", 6.0),
                yes("requires_tool"), whole("luminance", 0), number("slipperiness", 0.6), yes("no_collision"), yes("transparent"),
                things("drops", BlockDrop::read), yes("has_block_item", true), texts("tags"),
                filled("block_entity", BlockEntity::read), textMap("sides"),
            )
        }
    }
}

enum class CreativeTab {
    BUILDING_BLOCKS, COLORED_BLOCKS, NATURAL_BLOCKS, FUNCTIONAL_BLOCKS, REDSTONE_BLOCKS, TOOLS_AND_UTILITIES, COMBAT, FOOD_AND_DRINKS,
    INGREDIENTS, SPAWN_EGGS,
}

enum class ToolTier { WOOD, STONE, IRON, GOLD, DIAMOND, NETHERITE }

data class FoodProperties(
    val nutrition: Int, val saturation: Number, val isMeat: Boolean, val canAlwaysEat: Boolean, val eatSeconds: Number,
) {
    fun data() = mapOf(
        "nutrition" to nutrition, "saturation" to saturation, "is_meat" to isMeat, "can_always_eat" to canAlwaysEat, "eat_seconds" to eatSeconds,
    )

    companion object {
        fun read(data: Thing) = exactly(data, "a food") {
            FoodProperties(whole("nutrition", 4), number("saturation", 0.3), yes("is_meat"), yes("can_always_eat"), number("eat_seconds", 1.6))
        }
    }
}

data class ToolProperties(
    val tier: ToolTier, val attackDamage: Number, val attackSpeed: Number, val durability: Int,
    val enchantability: Int?,  // how good the enchantments get. none = like the tier's own tools
) {
    fun data() = mapOf(
        "tier" to tier.id, "attack_damage" to attackDamage, "attack_speed" to attackSpeed, "durability" to durability,
    ).with("enchantability", enchantability)

    companion object {
        fun read(data: Thing) = Fields(data, "a tool").run {
            ToolProperties(
                kind("tier", ToolTier.IRON), number("attack_damage", 1.0), number("attack_speed", -2.8), whole("durability", 250),
                wholeOrNull("enchantability"),
            )
        }
    }
}

data class Item(
    val itemId: String,
    val maxStackSize: Int,
    val creativeTab: CreativeTab,
    val fireproof: Boolean,
    val glint: Boolean,
    val tags: List<String>,  // such as beacon_payment_items
    val food: FoodProperties?,
    val tool: ToolProperties?,
) {
    init {
        checkId(itemId, "item")
        require(maxStackSize in 1..64) { "Max stack size must be 1-64, got $maxStackSize" }
    }

    val isFood get() = food != null
    val isTool get() = tool != null

    fun data() = mapOf(
        "item_id" to itemId, "max_stack_size" to maxStackSize, "creative_tab" to creativeTab.id, "fireproof" to fireproof,
        "glint" to glint, "tags" to tags,
    ).with("food", food?.data()).with("tool", tool?.data())

    companion object {
        fun read(data: Thing) = Fields(data, "an item").run {
            Item(
                text("item_id"), whole("max_stack_size", 64), kind("creative_tab", CreativeTab.INGREDIENTS), yes("fireproof"), yes("glint"),
                texts("tags"), inside("food", FoodProperties::read), inside("tool", ToolProperties::read),
            )
        }
    }
}

enum class EntityBase { LIVING_ENTITY, MOB, PATH_FINDER_MOB, ANIMAL, MONSTER, WATER_ANIMAL, FLYING_MOB, TAMABLE_ANIMAL }

enum class MobCategory { MONSTER, CREATURE, AMBIENT, AXOLOTLS, UNDERGROUND_WATER_CREATURE, WATER_CREATURE, WATER_AMBIENT, MISC }

enum class AIGoalType {
    FLOAT_SWIM, MELEE_ATTACK, RANGED_ATTACK, WANDER_RANDOMLY, LOOK_AT_PLAYER, RANDOM_LOOK_AROUND, FLEE_ENTITY, PANIC, BREED, TEMPT,
    FOLLOW_PARENT, EAT_BLOCK, LEAP_AT_TARGET, HURT_BY_TARGET, NEAREST_ATTACKABLE_TARGET,

    // Only tamable animals have an owner. A player gets to be one by feeding it
    FOLLOW_OWNER, SIT_WHEN_ORDERED,
    OWNER_HURT_BY_TARGET,  // attacks whoever hurts the owner
    OWNER_HURT_TARGET,  // attacks whoever the owner hurts
}

data class AIGoal(val goalType: AIGoalType, val priority: Int, val params: Thing) {
    fun data() = mapOf("goal_type" to goalType.id, "priority" to priority).with("params", params)

    companion object {
        fun read(data: Thing) = Fields(data, "a goal").run { AIGoal(kind("goal_type"), whole("priority", 0), map("params")) }
    }
}

/** Such as max_health, movement_speed or attack_damage. */
data class EntityAttribute(val attribute: String, val value: Number) {
    fun data() = mapOf("attribute" to attribute, "value" to value)

    companion object {
        fun read(data: Thing) = Fields(data, "an attribute").run { EntityAttribute(text("attribute"), number("value")) }
    }
}

/** Light, blocks and height are optional. What is left out works like it does for Minecraft's own mobs of that kind. */
data class SpawnRules(
    val category: MobCategory,
    val weight: Int,
    val minGroup: Int,
    val maxGroup: Int,
    val biomes: List<String>,
    val minLight: Int?,  // 0 to 15
    val maxLight: Int?,
    val blocks: List<String>,  // blocks and #tags to stand on
    val minY: Int?,
    val maxY: Int?,
) {
    fun data() = mapOf(
        "category" to category.id, "weight" to weight, "min_group" to minGroup, "max_group" to maxGroup, "biomes" to biomes,
    ).with("min_light", minLight).with("max_light", maxLight).with("blocks", blocks).with("min_y", minY).with("max_y", maxY)

    companion object {
        fun read(data: Thing) = Fields(data, "the spawn rules").run {
            SpawnRules(
                kind("category", MobCategory.CREATURE), whole("weight", 10), whole("min_group", 1), whole("max_group", 3), texts("biomes"),
                wholeOrNull("min_light"), wholeOrNull("max_light"), texts("blocks"), wholeOrNull("min_y"), wholeOrNull("max_y"),
            )
        }
    }
}

data class EntityType(
    val entityId: String,
    val baseClass: EntityBase,
    val width: Number,
    val height: Number,
    val attributes: List<EntityAttribute>,
    val goals: List<AIGoal>,
    val fireproof: Boolean,
    val canSwim: Boolean,
    val spawnRules: SpawnRules?,
    val lootTableId: String?,
    // The mod's own sounds or vanilla ones, such as minecraft:entity.wolf.growl. none = Minecraft's default
    val ambientSound: String?,
    val hurtSound: String?,
    val deathSound: String?,
) {
    init {
        checkId(entityId, "entity")
        require(width.d > 0) { "Width must be > 0, got ${width.shown}" }
        require(height.d > 0) { "Height must be > 0, got ${height.shown}" }
    }

    fun data() = mapOf(
        "entity_id" to entityId, "base_class" to baseClass.id, "width" to width, "height" to height,
        "attributes" to attributes.map { it.data() }, "goals" to goals.map { it.data() }, "fireproof" to fireproof, "can_swim" to canSwim,
    ).with("spawn_rules", spawnRules?.data()).with("loot_table_id", lootTableId)
        .with("ambient_sound", ambientSound).with("hurt_sound", hurtSound).with("death_sound", deathSound)

    companion object {
        fun read(data: Thing) = Fields(data, "an entity").run {
            EntityType(
                text("entity_id"), kind("base_class", EntityBase.MOB), number("width", 0.6), number("height", 1.8),
                things("attributes", EntityAttribute::read), things("goals", AIGoal::read), yes("fireproof"), yes("can_swim", true),
                inside("spawn_rules", SpawnRules::read), textOrNull("loot_table_id"), textOrNull("ambient_sound"),
                textOrNull("hurt_sound"), textOrNull("death_sound"),
            )
        }
    }
}
