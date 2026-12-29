package mcstudio.codegen

import mcstudio.model.*
import kotlin.math.round

// What changed between Minecraft versions, in one place, so exporters can ask instead of assuming.

val SPAWN_EGG_COLORS = listOf(0x333333, 0x999999)
// Material -> (SoundType, MapColor)
private val MATERIALS = mapOf(
    BlockMaterial.STONE to Pair("STONE", "STONE"), BlockMaterial.WOOD to Pair("WOOD", "WOOD"),
    BlockMaterial.DIRT to Pair("GRAVEL", "DIRT"), BlockMaterial.METAL to Pair("METAL", "METAL"),
    BlockMaterial.SAND to Pair("SAND", "SAND"), BlockMaterial.WOOL to Pair("WOOL", "WOOL"), BlockMaterial.GLASS to Pair("GLASS", "NONE"),
    BlockMaterial.ICE to Pair("GLASS", "ICE"), BlockMaterial.LEAVES to Pair("GRASS", "PLANT"),
    BlockMaterial.PLANT to Pair("GRASS", "PLANT"), BlockMaterial.CORAL to Pair("CORAL_BLOCK", "COLOR_PINK"),
    BlockMaterial.AMETHYST to Pair("AMETHYST", "COLOR_PURPLE"), BlockMaterial.NETHER to Pair("NETHERRACK", "NETHER"),
    BlockMaterial.SCULK to Pair("SCULK", "COLOR_BLACK"),
)
// ID ending -> (vanilla class, whether 1.20 takes its attack damage as an int)
private val TOOLS = mapOf(
    "pickaxe" to Pair("PickaxeItem", true), "axe" to Pair("AxeItem", false), "shovel" to Pair("ShovelItem", false),
    "hoe" to Pair("HoeItem", true),
)

/** The vanilla tag for this kind of tool. Enchantments look at it to see what they work on. */
fun toolTag(item: Item): String = TOOLS.keys.find(item.itemId::endsWith)?.let { "${it}s" } ?: "swords"

/** The model has no tool kind, so the ID decides: `ruby_pickaxe` is a pickaxe, anything else a sword. */
fun toolClass(item: Item): Pair<String, Boolean> {
    for ((ending, info) in TOOLS) {
        if (item.itemId.endsWith(ending)) return info
    }
    return "SwordItem" to true
}

// What the data and resource packs are made and tried for. The mod loaders each have a list of their own
const val PACK_VERSIONS = "1.20 to 1.21.4, 1.21.11 and 26.4.1"

fun packsSupport(version: String): Boolean {
    val asked = McVersion(version)
    return asked.atLeast("1.20") && McVersion("1.21.4").atLeast(version) || version in listOf("1.21.11", "26.4.1")
}

/** Answers questions about the Java API and data format of one Minecraft version. */
class McVersion(val name: String) {
    private val number = numberOf(name)

    /** 1.20.4 as 1020004, to compare. */
    private fun numberOf(version: String) = (version.split(".").mapNotNull(String::toIntOrNull) + listOf(0, 0, 0)).take(3).reduce { all, part -> all * 1000 + part }

    fun atLeast(version: String): Boolean = number >= numberOf(version)

    val java: Int get() = if (atLeast("26.1")) 25 else if (atLeast("1.20.5")) 21 else 17

    // From 1.21.9 on a pack format has a second number, for small changes

    val dataPackFormat: Any get() = pick(
        mapOf(
            "26.4" to listOf(129, 0), "1.21.11" to listOf(94, 1),
            "1.21.4" to 61, "1.21.2" to 57, "1.21" to 48, "1.20.5" to 41, "1.20.3" to 26, "1.20.2" to 18, "1.20" to 15,
        ),
    )

    val resourcePackFormat: Any get() = pick(
        mapOf(
            "26.4" to listOf(104, 0), "1.21.11" to listOf(75, 0),
            "1.21.4" to 46, "1.21.2" to 42, "1.21" to 34, "1.20.5" to 32, "1.20.3" to 22, "1.20.2" to 18, "1.20" to 15,
        ),
    )

    /** What pack.mcmeta says about the versions a pack is for. */
    fun packFormats(number: Any): Thing = if (number is Int) mapOf("pack_format" to number) else mapOf("min_format" to number, "max_format" to number)

    private fun pick(table: Map<String, Any>): Any = table.entries.find { atLeast(it.key) }?.value ?: table.values.last()

    // --- Java API ---
    // Mod exporters support 1.20.x and 1.21.2+, so one question separates the two APIs.
    /** True from 1.21.2 on: IDs live in properties, items use components, renderers use render states. */
    val modern: Boolean get() = atLeast("1.21.2")

    /** True for 1.21.11 and up: saved data goes through ValueInput and ValueOutput, and tools are plain items. */
    val newer: Boolean get() = atLeast("1.21.11")

    /** True for 26.4 and up, which came with names of its own and moved a lot around. */
    val newest: Boolean get() = atLeast("26.4")

    /** Expression for a ResourceLocation. `namespace` is Java, `path` is plain text. */
    fun location(namespace: String, path: String): String {
        val call = if (atLeast("1.21")) "ResourceLocation.fromNamespaceAndPath" else "new ResourceLocation"
        return "$call($namespace, ${toJavaString(path)})"
    }

    /** Expression for a ResourceLocation from a full ID such as `minecraft:plains`. */
    fun fullLocation(resourceId: String): String {
        val (namespace, path) = idParts(resourceId)
        return location(toJavaString(namespace.ifEmpty { "minecraft" }), path)
    }

    /** Java for an item or #tag that a mob likes, and its imports. */
    fun foodChoice(itemId: String): Pair<String, List<String>> {
        if (itemId.startsWith("#")) {
            return "TagKey.create(Registries.ITEM, ${fullLocation(itemId.drop(1))})" to listOf(
                "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation", "net.minecraft.tags.TagKey",
            )
        }
        val (namespace, path) = idParts(itemId)
        if (namespace in listOf("", "minecraft")) return "Items.${path.uppercase()}" to listOf("net.minecraft.world.item.Items")
        // Items has constants for vanilla items only
        return lookup("ITEM", itemId)
    }

    /** Java that finds something registered under a full ID, and its imports. */
    fun lookup(registry: String, resourceId: String): Pair<String, List<String>> {
        val get = if (modern) "getValue" else "get"
        return "BuiltInRegistries.$registry.$get(${fullLocation(resourceId)})" to listOf(
            "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
        )
    }

    fun soundEvent(sound: Sound, namespace: String): String {
        val location = location(namespace, sound.soundId)
        if (sound.fixedRange == null) return "SoundEvent.createVariableRangeEvent($location)"
        return "SoundEvent.createFixedRangeEvent($location, ${float(sound.fixedRange)})"
    }

    fun keyExpr(registry: String, namespace: String, path: String): String =
        "ResourceKey.create(Registries.$registry, ${location(namespace, path)})"

    fun blockProperties(block: Block, namespace: String): String {
        val (sound, color) = MATERIALS.getValue(block.material)
        var props = "BlockBehaviour.Properties.of()"
        if (modern) props += ".setId(${keyExpr("BLOCK", namespace, block.blockId)})"
        props += ".mapColor(MapColor.$color).sound(SoundType.$sound)"
        props += ".strength(${float(block.hardness)}, ${float(block.resistance)})"
        if (block.luminance != 0) props += ".lightLevel(state -> ${block.luminance})"
        if (block.slipperiness.d != 0.6) props += ".friction(${float(block.slipperiness)})"
        if (block.noCollision) {
            props += ".noCollission()"  // Mojang's spelling
        } else if (block.transparent) {
            props += ".noOcclusion()"
        }
        if (block.requiresTool) props += ".requiresCorrectToolForDrops()"
        return props
    }

    fun newBlock(block: Block, namespace: String): String {
        val name = if (block.blockEntity != null) block.javaClassName else "Block"
        return "new $name(${blockProperties(block, namespace)})"
    }

    fun newItemProperties(namespace: String, itemId: String, blockItem: Boolean = false): String {
        var props = "new Item.Properties()"
        if (modern) {
            props += ".setId(${keyExpr("ITEM", namespace, itemId)})"
            if (blockItem) props += ".useBlockDescriptionPrefix()"
        }
        return props
    }

    /** Constructor call for a custom item, as the vanilla tool class its ID names if it is a tool. */
    fun newItem(item: Item, namespace: String): String {
        val tool = item.tool
        var props = newItemProperties(namespace, item.itemId)
        if (tool != null) {
            if (!modern) props += ".durability(${tool.durability})"
        } else if (item.maxStackSize != 64) {
            props += ".stacksTo(${item.maxStackSize})"
        }
        if (item.fireproof) props += ".fireResistant()"
        if (item.glint && modern) props += ".component(DataComponents.ENCHANTMENT_GLINT_OVERRIDE, true)"
        if (item.food != null) props += ".food(${food(item.food)})"
        var call = "new Item($props)"
        if (tool != null) {
            val (toolClass, wholeDamage) = toolClass(item)
            val damage = tool.attackDamage
            val tier = tool.tier.id.uppercase()
            val kind = toolTag(item).removeSuffix("s")
            val material: String
            val damageExpr: String
            if (modern) {
                val base = "ToolMaterial.$tier"
                val enchantability = tool.enchantability ?: "$base.enchantmentValue()"
                material = "new ToolMaterial($base.incorrectBlocksForDrops(), ${tool.durability}, $base.speed(), $base.attackDamageBonus(), $enchantability, $base.repairItems())"
                damageExpr = "${float(damage)}"
            } else {
                material = "Tiers.$tier"
                damageExpr = if (wholeDamage) round(damage.d).toLong().toString() else "${float(damage)}"
            }
            if (newest || newer && kind in listOf("sword", "pickaxe")) {
                return "new Item($props.$kind($material, $damageExpr, ${float(tool.attackSpeed)}))"
            }
            call = "new $toolClass($material, $damageExpr, ${float(tool.attackSpeed)}, $props)"
        }
        if (!modern) {
            val changes = mutableListOf<String>()
            if (item.glint) changes.add("@Override public boolean isFoil(ItemStack stack) { return true; }")
            if (tool?.enchantability != null) {
                changes.add("@Override public int getEnchantmentValue() { return ${tool.enchantability}; }")
            }
            if (changes.isNotEmpty()) call += " { ${changes.joinToString(" ")} }"
        }
        return call
    }

    fun food(food: FoodProperties): String {
        val saturation = if (modern) "saturationModifier" else "saturationMod"
        var builder = "new FoodProperties.Builder().nutrition(${food.nutrition}).$saturation(${float(food.saturation)})"
        if (!modern) {
            if (food.isMeat) {
                builder += ".meat()"  // an item tag later on
            }
            if (food.eatSeconds.d <= 0.8) {
                builder += ".fast()"  // the only other speed there is
            }
        }
        if (food.canAlwaysEat) builder += if (modern) ".alwaysEdible()" else ".alwaysEat()"
        builder += ".build()"
        if (modern && food.eatSeconds != 1.6) builder += ", Consumables.defaultFood().consumeSeconds(${float(food.eatSeconds)}).build()"
        return builder
    }

    /** Imports `setId` relies on. */
    fun idImports(): List<String> {
        if (!modern) return emptyList()
        return listOf(
            "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceKey", "net.minecraft.resources.ResourceLocation",
        )
    }

    fun blockImports(): List<String> = idImports() + listOf(
        "net.minecraft.world.item.BlockItem", "net.minecraft.world.item.Item", "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.SoundType", "net.minecraft.world.level.block.state.BlockBehaviour",
        "net.minecraft.world.level.material.MapColor",
    )

    fun itemImports(items: List<Item>): List<String> {
        val imports = (idImports() + "net.minecraft.world.item.Item").toMutableList()
        if (items.any { it.isFood }) imports.add("net.minecraft.world.food.FoodProperties")
        if (modern && items.any { it.food != null && it.food.eatSeconds.d != 1.6 }) imports.add("net.minecraft.world.item.component.Consumables")
        if (items.any { it.glint }) {
            imports.add(if (modern) "net.minecraft.core.component.DataComponents" else "net.minecraft.world.item.ItemStack")
        }
        if (items.any { it.isTool }) {
            imports.add("net.minecraft.world.item.${if (modern) "ToolMaterial" else "Tiers"}")
            // Swords and pickaxes are plain items since 1.21.5, and all tools since 26.4
            val kept = items.filter { it.isTool && !newest && !(newer && toolTag(it) in listOf("swords", "pickaxes")) }
            imports += kept.map { "net.minecraft.world.item.${toolClass(it).first}" }
        }
        return imports
    }

    fun entityType(entity: EntityType, namespace: String): String {
        val category = if (entity.spawnRules != null) entity.spawnRules.category.id.uppercase() else "CREATURE"
        var builder = "EntityType.Builder.of(${entity.javaClassName}::new, MobCategory.$category).sized(${plain(entity.width)}f, ${plain(entity.height)}f)"
        if (entity.fireproof) builder += ".fireImmune()"
        if (modern) return "$builder.build(${keyExpr("ENTITY_TYPE", namespace, entity.entityId)})"
        return "$builder.build(${toJavaString(entity.entityId)})"
    }

    /** Constructor arguments of a spawn egg. Its colors moved to the item model in 1.21.4, and its mob into the properties. */
    fun spawnEggArgs(entity: EntityType, typeExpr: String, namespace: String): String {
        val properties = newItemProperties(namespace, entity.entityId + "_spawn_egg")
        if (newer) return "$properties.${if (newest) "spawns" else "spawnEgg"}($typeExpr)"
        val colors = if (atLeast("1.21.4")) "" else SPAWN_EGG_COLORS.joinToString("") { "0x${hex(it)}, " }
        return "$typeExpr, $colors$properties"
    }

    /** Expression and import for `ON_GROUND` or `IN_WATER`. */
    fun spawnPlacementType(name: String): Pair<String, String> {
        if (modern) return "SpawnPlacementTypes.$name" to "net.minecraft.world.entity.SpawnPlacementTypes"
        return "SpawnPlacements.Type.$name" to "net.minecraft.world.entity.SpawnPlacements"
    }

    // --- Data format ---
    /** Data folders lost their plural s in 1.21. */
    fun dataDir(plural: String): String {
        if (!atLeast("1.21")) return plural
        return mapOf(
            "recipes" to "recipe", "loot_tables" to "loot_table", "advancements" to "advancement", "blocks" to "block", "items" to "item",
            "structures" to "structure",
        ).getValue(plural)
    }

    /** The number Minecraft puts in what it saves, to know what to bring up to date. An older one does no harm. */
    val worldVersion: Int
        get() {
            val known = mapOf(
                "1.21.4" to 4189, "1.21.3" to 4082, "1.21.1" to 3955, "1.21" to 3953, "1.20.6" to 3839, "1.20.5" to 3837, "1.20.4" to 3700,
                "1.20.2" to 3578, "1.20.1" to 3465,
            )
            return known.entries.find { atLeast(it.key) }?.value ?: 3463
        }

    /** An item stack in an advancement icon or recipe result. */
    fun item(itemId: String): Thing = mapOf((if (atLeast("1.20.5")) "id" else "item") to itemId)

    /** Random whole number in worldgen data. */
    fun uniformInt(low: Int, high: Int): Thing {
        val bounds = mapOf("min_inclusive" to low, "max_inclusive" to high)
        return mapOf("type" to "minecraft:uniform") + (if (atLeast("1.20.5")) bounds else mapOf("value" to bounds))
    }

    /** A recipe ingredient. `#` starts a tag. */
    fun ingredient(itemId: String): Any {
        if (atLeast("1.21.2")) return itemId
        return if (itemId.startsWith("#")) mapOf("tag" to itemId.drop(1)) else mapOf("item" to itemId)
    }

    /** Item predicate for a tool with Silk Touch. */
    fun silkTouch(): Thing {
        val key = if (atLeast("1.21")) "enchantments" else "enchantment"
        val enchantments = listOf(mapOf(key to "minecraft:silk_touch", "levels" to mapOf("min" to 1)))
        if (atLeast("1.20.5")) return mapOf("predicates" to mapOf("minecraft:enchantments" to enchantments))
        return mapOf("enchantments" to enchantments)
    }
}

val DEFAULT_VERSION = McVersion("1.21.4")
