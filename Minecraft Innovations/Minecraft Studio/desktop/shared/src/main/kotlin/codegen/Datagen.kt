package mcstudio.codegen

import mcstudio.model.*

/*
 * Java data generation: classes that make the recipes and loot tables, for mod makers who would rather write Java than JSON.
 *
 * An export has the finished JSON files already, so nobody needs these. But whoever goes on in Java can change the
 * providers and run `gradle generateData`, and the JSON files follow.
 *
 * The providers are Minecraft's own kind, the same on every loader. What Minecraft's builders can't say stays a JSON file:
 * results with extra data, the mod's own recipe types, and loot tables that depend on something that isn't there while the
 * data is being generated.
 */

// What a table has to be about, for Minecraft to know the answer. The game itself lets the rest pass and says no, but its generator stops
private val ONLY_BLOCKS: Set<Enum<*>> = setOf(
    LootCondition.SURVIVES_EXPLOSION, LootCondition.SILK_TOUCH, LootCondition.WITHOUT_SILK_TOUCH, LootCondition.MATCH_TOOL,
    LootFunction.APPLY_BONUS, LootFunction.EXPLOSION_DECAY, LootFunction.COPY_NAME,
)
private val ONLY_MOBS: Set<Enum<*>> = setOf(LootCondition.KILLED_BY_PLAYER, LootCondition.RANDOM_CHANCE_WITH_LOOTING, LootFunction.LOOTING_ENCHANT)

/** The recipes that Minecraft's own builders can make. */
fun builderRecipes(project: ModProject): List<Recipe> = project.recipes.filter { recipe ->
    when {
        recipe is BrewingRecipe || recipe is CustomRecipe || recipe.resultNbt.isNotEmpty() -> false
        recipe is ShapedRecipe -> {
            val signs = recipe.pattern.joinToString("").signs()
            signs.size > 1 && signs.toSet() - " " == recipe.key.keys && recipe.pattern.distinctBy { it.signs().size }.size == 1
        }
        else -> true
    }
}

/** The letters of a text, where a letter that takes two of Java's stays one. */
private fun String.signs(): List<String> = codePoints().toArray().map { String(Character.toChars(it)) }

/** Minecraft's full name, or the mod's own for one without a namespace. */
private fun named(id: String, modId: String) = if (":" in id) id else "$modId:$id"

/** The settings of a condition or function. */
@Suppress("UNCHECKED_CAST")
internal fun Thing.of(part: Enum<*>): Thing = this[part.id].takeIf { it.given } as Thing? ?: emptyMap()

/** A setting that is a list of texts. */
internal fun Thing.texts(name: String): List<String> = (this[name] as? List<*>).orEmpty().map { plain(it) }

/** The loot tables that Minecraft's own builders can make. */
fun builderTables(tables: List<LootTable>, modId: String): List<LootTable> {
    fun fits(table: LootTable): Boolean {
        val used = table.pools.flatMap { pool -> pool.conditions + pool.entries.flatMap { it.conditions + it.functions } }.toSet<Enum<*>>()
        val params = table.pools.flatMap { pool -> listOf(pool.conditionParams) + pool.entries.map { it.conditionParams } }
        return table.tableType in listOf("block", "entity", "chest", "generic") &&
            (table.tableType == "block" || (used intersect ONLY_BLOCKS).isEmpty()) &&
            (table.tableType == "entity" || (used intersect ONLY_MOBS).isEmpty()) &&
            params.none { it.of(LootCondition.BIOME).texts("biomes").any { biome -> biome.startsWith("$modId:") } }
    }

    val found = tables.filter(::fits).associateByTo(linkedMapOf()) { "$modId:${it.tableId}" }
    fun leadsOut(table: LootTable) = table.pools.flatMap { it.entries }.any { it.entryType == LootEntryType.TABLE && named(it.itemId, modId) !in found }
    // The generator wants to see every table that another one leads to
    while (true) {
        val gone = found.filterValues(::leadsOut).keys
        if (gone.isEmpty()) return found.values.toList()
        found -= gone
    }
}

/** What both providers need: the way to say an item, a tag or an ID in this version of Minecraft. */
private open class Data(pkg: String, val mc: McVersion, val fullItem: (String) -> String) {
    val w = JavaWriter("$pkg.datagen", "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation")

    fun item(itemId: String): String = "item(${toJavaString(fullItem(itemId))})"

    fun tag(tag: String): String {
        w.addImport("net.minecraft.tags.TagKey")
        return "TagKey.create(Registries.ITEM, ${id(tag)})"
    }

    fun id(fullId: String): String {
        val (namespace, path) = idParts(fullId)
        return mc.fullLocation("${namespace.ifEmpty { "minecraft" }}:$path")
    }

    fun helpers() {
        w.addImport("net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.world.item.Item")
        w.line()
        w.block("private static Item item(String id)") {
            val location = if (mc.modern) "ResourceLocation.parse(id)" else "new ResourceLocation(id)"
            w.line("return BuiltInRegistries.ITEM.${if (mc.modern) "getValue" else "get"}($location);")
        }
    }
}

fun generateRecipeProvider(project: ModProject, recipes: List<Recipe>, pkg: String, clsName: String, mc: McVersion, fullItem: (String) -> String): String {
    val data = Data(pkg, mc, fullItem)
    val w = data.w
    val name = "${clsName}RecipeProvider"
    w.addImport(
        "net.minecraft.data.PackOutput", "net.minecraft.data.recipes.RecipeCategory", "net.minecraft.data.recipes.RecipeProvider",
        "net.minecraft.world.item.crafting.Ingredient",
    )
    w.line()
    w.comment("The mod's recipes. Change them here, run \"gradle generateData\", and the JSON files follow")
    w.block("public class $name extends RecipeProvider") {
        if (mc.modern) {
            w.addImport(
                "java.util.concurrent.CompletableFuture", "net.minecraft.core.HolderLookup", "net.minecraft.data.recipes.RecipeOutput",
                "net.minecraft.resources.ResourceKey",
            )
            w.block("public $name(HolderLookup.Provider registries, RecipeOutput output)") {
                w.line("super(registries, output);")
            }
            w.line()
            w.annotation("Override")
        } else {
            w.block("public $name(PackOutput output)") {
                w.line("super(output);")
            }
            w.line()
            w.annotation("Override")
            if (mc.atLeast("1.20.2")) {
                w.addImport("net.minecraft.data.recipes.RecipeOutput")
            } else {
                w.addImport("java.util.function.Consumer", "net.minecraft.data.recipes.FinishedRecipe")
            }
        }
        fun ingredient(itemId: String): String {
            val full = fullItem(itemId)
            if (!full.startsWith("#")) return "Ingredient.of(${data.item(itemId)})"
            return if (mc.modern) "tag(${data.tag(full.drop(1))})" else "Ingredient.of(${data.tag(full.drop(1))})"
        }
        fun has(itemId: String): String {
            val full = fullItem(itemId)
            return if (full.startsWith("#")) "has(${data.tag(full.drop(1))})" else "has(${data.item(itemId)})"
        }
        fun crafting(kind: String, result: String, count: Int): String {
            if (mc.modern) return "$kind(RecipeCategory.MISC, ${data.item(result)}, $count)"
            val builder = "${toPascalCase(kind)}RecipeBuilder"
            w.addImport("net.minecraft.data.recipes.$builder")
            return "$builder.$kind(RecipeCategory.MISC, ${data.item(result)}, $count)"
        }
        val takes = if (mc.modern) "" else if (mc.atLeast("1.20.2")) "RecipeOutput output" else "Consumer<FinishedRecipe> output"
        w.block("public void buildRecipes($takes)") {
            for (recipe in recipes) {
                var key = data.id("${project.modId}:${recipe.recipeId}")
                if (mc.modern) key = "ResourceKey.create(Registries.RECIPE, $key)"
                var unlock = "unlockedBy"
                var steps = emptyList<String>()
                val start: String
                val first: String
                when (recipe) {
                    is ShapedRecipe -> {
                        start = crafting("shaped", recipe.result, recipe.count)
                        first = recipe.key.values.first()
                        steps = recipe.pattern.map { ".pattern(${toJavaString(it)})" } +
                            recipe.key.map { (symbol, item) -> ".define(${char(symbol)}, ${ingredient(item)})" }
                    }
                    is ShapelessRecipe -> {
                        start = crafting("shapeless", recipe.result, recipe.count)
                        first = recipe.ingredients[0]
                        steps = recipe.ingredients.map { ".requires(${ingredient(it)})" }
                    }
                    is StonecuttingRecipe -> {
                        w.addImport("net.minecraft.data.recipes.SingleItemRecipeBuilder")
                        first = recipe.ingredient
                        start = "SingleItemRecipeBuilder.stonecutting(${ingredient(first)}, RecipeCategory.MISC, ${data.item(recipe.result)}, ${recipe.count})"
                    }
                    is SmithingRecipe -> {
                        w.addImport("net.minecraft.data.recipes.SmithingTransformRecipeBuilder")
                        val parts = listOf(recipe.template, recipe.base, recipe.addition).joinToString { ingredient(it) }
                        start = "SmithingTransformRecipeBuilder.smithing($parts, RecipeCategory.MISC, ${data.item(recipe.result)})"
                        first = recipe.addition
                        unlock = "unlocks"
                    }
                    is CookingRecipe -> {
                        w.addImport("net.minecraft.data.recipes.SimpleCookingRecipeBuilder")
                        first = recipe.ingredient
                        start = "SimpleCookingRecipeBuilder.${toCamelCase(recipe.stove.id)}(${ingredient(first)}, RecipeCategory.MISC, ${data.item(recipe.result)}, ${decimal(recipe.experience)}, ${recipe.cookingTime})"
                    }
                    is BrewingRecipe, is CustomRecipe -> error("Minecraft has no builder for ${recipe.type}")
                }
                w.line(start)
                steps.forEach { w.line("    $it") }
                w.line("    .$unlock(\"has_ingredient\", ${has(first)})")
                w.line("    .save(output, $key);")
            }
        }
        data.helpers()
        if (mc.modern) {
            w.line()
            w.comment("Minecraft asks for this one, and it makes the provider above")
            w.block("public static class Runner extends RecipeProvider.Runner") {
                w.block("public Runner(PackOutput output, CompletableFuture<HolderLookup.Provider> registries)") {
                    w.line("super(output, registries);")
                }
                w.line()
                w.annotation("Override")
                w.block("protected RecipeProvider createRecipeProvider(HolderLookup.Provider registries, RecipeOutput output)") {
                    w.line("return new $name(registries, output);")
                }
                w.line()
                w.annotation("Override")
                w.block("public String getName()") {
                    w.line("return ${toJavaString("Recipes of ${project.name}")};")
                }
            }
        }
    }
    return w.build()
}

private const val STORAGE = "net.minecraft.world.level.storage.loot"

/** Loot tables in Java. */
private class Loot(pkg: String, mc: McVersion, fullItem: (String) -> String) : Data(pkg, mc, fullItem) {
    var readsNbt = false

    fun use(pkg: String, name: String): String {
        w.addImport(if (pkg.isNotEmpty()) "$STORAGE.$pkg.$name" else "$STORAGE.$name")
        return name
    }

    fun registry(name: String): String = "registries.lookupOrThrow(Registries.$name)"

    fun enchantment(fullId: String): String {
        if (mc.modern) {
            w.addImport("net.minecraft.resources.ResourceKey")
            return "${registry("ENCHANTMENT")}.getOrThrow(ResourceKey.create(Registries.ENCHANTMENT, ${id(fullId)}))"
        }
        w.addImport("net.minecraft.core.registries.BuiltInRegistries")
        return "BuiltInRegistries.ENCHANTMENT.get(${id(fullId)})"
    }

    fun number(low: Number, high: Number): String {
        if (low.d == high.d) return "${use("providers.number", "ConstantValue")}.exactly(${decimal(low)})"
        return between(low, high)
    }

    fun between(low: Number, high: Number): String =
        "${use("providers.number", "UniformGenerator")}.between(${decimal(low)}, ${decimal(high)})"

    fun tool(items: List<String>): String {
        w.addImport("net.minecraft.advancements.critereon.ItemPredicate")
        var predicate = "ItemPredicate.Builder.item()"
        if (items.isNotEmpty()) {
            val tags = items[0].startsWith("#")
            val wanted = if (tags) tag(items[0].drop(1)) else items.joinToString { item(it) }
            predicate += ".of(${if (mc.modern) registry("ITEM") + ", " else ""}$wanted)"
        }
        return "${use("predicates", "MatchTool")}.toolMatches($predicate)"
    }

    fun silkTouch(): String {
        val critereon = "net.minecraft.advancements.critereon"
        w.addImport("$critereon.ItemPredicate", "$critereon.EnchantmentPredicate", "$critereon.MinMaxBounds")
        val silk = "new EnchantmentPredicate(${enchantment("minecraft:silk_touch")}, MinMaxBounds.Ints.atLeast(1))"
        val has: String
        if (mc.modern) {
            w.addImport("java.util.List", "$critereon.ItemEnchantmentsPredicate", "$critereon.ItemSubPredicates")
            has = ".withSubPredicate(ItemSubPredicates.ENCHANTMENTS, ItemEnchantmentsPredicate.enchantments(List.of($silk)))"
        } else {
            has = ".hasEnchantment($silk)"
        }
        return "${use("predicates", "MatchTool")}.toolMatches(ItemPredicate.Builder.item()$has)"
    }

    fun biomes(names: List<String>): String {
        w.addImport("net.minecraft.advancements.critereon.LocationPredicate")
        val check = "${use("predicates", "LocationCheck")}.checkLocation(LocationPredicate.Builder.location()"
        if (names.isEmpty()) return "$check)"
        if (mc.modern) {
            if (names[0].startsWith("#")) {
                w.addImport("net.minecraft.tags.TagKey")
                return "$check.setBiomes(${registry("BIOME")}.getOrThrow(TagKey.create(Registries.BIOME, ${id(names[0].drop(1))}))))"
            }
            w.addImport("net.minecraft.core.HolderSet", "net.minecraft.resources.ResourceKey")
            val keys = names.joinToString { "${registry("BIOME")}.getOrThrow(ResourceKey.create(Registries.BIOME, ${id(it)}))" }
            return "$check.setBiomes(HolderSet.direct($keys)))"
        }
        w.addImport("net.minecraft.resources.ResourceKey")
        val checks = names.map { "$check.setBiome(ResourceKey.create(Registries.BIOME, ${id(it)})))" }
        return if (checks.size == 1) checks[0] else "${use("predicates", "AnyOfCondition")}.anyOf(${checks.joinToString()})"
    }

    fun condition(condition: LootCondition, params: Thing): String {
        fun predicates(name: String) = use("predicates", name)
        fun chance(name: String, usual: Double) = decimal(params[name] ?: usual)
        return when (condition) {
            LootCondition.SURVIVES_EXPLOSION -> "${predicates("ExplosionCondition")}.survivesExplosion()"
            LootCondition.KILLED_BY_PLAYER -> "${predicates("LootItemKilledByPlayerCondition")}.killedByPlayer()"
            LootCondition.RANDOM_CHANCE -> "${predicates("LootItemRandomChanceCondition")}.randomChance(${chance("chance", 0.5)})"
            LootCondition.SILK_TOUCH -> silkTouch()
            LootCondition.WITHOUT_SILK_TOUCH -> "${predicates("InvertedLootItemCondition")}.invert(${silkTouch()})"
            LootCondition.MATCH_TOOL -> tool(params.texts("items"))
            LootCondition.BIOME -> biomes(params.texts("biomes"))
            LootCondition.RANDOM_CHANCE_WITH_LOOTING -> {
                val numbers = "${chance("chance", 0.025)}, ${chance("looting_multiplier", 0.01)}"
                if (mc.modern) "${predicates("LootItemRandomChanceWithEnchantedBonusCondition")}.randomChanceAndLootingBoost(registries, $numbers)"
                else "${predicates("LootItemRandomChanceWithLootingCondition")}.randomChanceAndLootingBoost($numbers)"
            }
        }
    }

    fun function(function: LootFunction, params: Thing): String {
        fun functions(name: String) = use("functions", name)
        when (function) {
            LootFunction.ENCHANT_RANDOMLY -> {
                val name = functions("EnchantRandomlyFunction")
                val wanted = params.texts("enchantments").map(::enchantment)
                if (wanted.isEmpty()) {
                    if (mc.modern) return "new $name.Builder()"
                    return if (mc.atLeast("1.20.5")) "$name.randomEnchantment()" else "$name.randomApplicableEnchantment()"
                }
                if (mc.modern) {
                    w.addImport("net.minecraft.core.HolderSet")
                    return "new $name.Builder().withOneOf(HolderSet.direct(${wanted.joinToString()}))"
                }
                return "new $name.Builder()" + wanted.joinToString("") { ".withEnchantment($it)" }
            }
            LootFunction.APPLY_BONUS -> return "${functions("ApplyBonusCount")}.addOreBonusCount(${enchantment("minecraft:fortune")})"
            LootFunction.EXPLOSION_DECAY -> return "${functions("ApplyExplosionDecay")}.explosionDecay()"
            LootFunction.COPY_NAME -> {
                val name = functions("CopyNameFunction")
                return "$name.copyName($name.NameSource.BLOCK_ENTITY)"
            }
            LootFunction.FURNACE_SMELT -> return "${functions("SmeltItemFunction")}.smelted()"
            LootFunction.LOOTING_ENCHANT -> {
                val count = between(params["min"] as Number? ?: 0, params["max"] as Number? ?: 1)
                if (mc.modern) return "${functions("EnchantedCountIncreaseFunction")}.lootingMultiplier(registries, $count)"
                return "${functions("LootingEnchantFunction")}.lootingMultiplier($count)"
            }
            LootFunction.SET_NBT -> {
                readsNbt = true
                val (name, method) = if (mc.modern) "SetCustomDataFunction" to "setCustomData" else "SetNbtFunction" to "setTag"
                return "${functions(name)}.$method(nbt(${toJavaString(plain(params["nbt"] ?: "{}"))}))"
            }
            LootFunction.EXPLORATION_MAP -> {
                w.addImport("net.minecraft.tags.TagKey")
                var decoration = plain(params["decoration"] ?: "red_x").removePrefix("minecraft:")
                val maps = "net.minecraft.world.level.saveddata.maps"
                if (mc.modern) {
                    w.addImport("$maps.MapDecorationType", "net.minecraft.core.registries.BuiltInRegistries")
                    decoration = "BuiltInRegistries.MAP_DECORATION_TYPE.get(${id(decoration)}).orElseThrow()"
                } else {
                    w.addImport("$maps.MapDecoration")
                    decoration = "MapDecoration.Type.${decoration.uppercase()}"
                }
                return "${functions("ExplorationMapFunction")}.makeExplorationMap()" +
                    ".setDestination(TagKey.create(Registries.STRUCTURE, ${id(plain(params["destination"] ?: "minecraft:on_treasure_maps"))}))" +
                    ".setMapDecoration($decoration).setZoom((byte) ${plain(params["zoom"] ?: 2)})" +
                    ".setSkipKnownStructures(${params["skip_existing_chunks"] ?: true})"
            }
            LootFunction.SET_COUNT -> error("The entry itself says how many there are")
        }
    }

    /** The lines of one entry. */
    fun entry(entry: LootEntry, modId: String, tagTable: (String) -> String): List<String> {
        val full = named(entry.itemId, modId)
        fun table(id: String) = "${use("entries", if (mc.modern) "NestedLootTable" else "LootTableReference")}.lootTableReference(${key(id)})"
        val lines = mutableListOf(
            when (entry.entryType) {
                LootEntryType.TAG -> table("$modId:${tagTable(full)}")
                LootEntryType.TABLE -> table(full)
                LootEntryType.EMPTY -> "${use("entries", "EmptyLootItem")}.emptyItem()"
                LootEntryType.ITEM -> "${use("entries", "LootItem")}.lootTableItem(item(${toJavaString(full)}))"
            },
        )
        if (entry.weight != 1) lines += ".setWeight(${entry.weight})"
        if (entry.countMin != 1 || entry.countMax != 1) {
            lines += ".apply(${use("functions", "SetItemCountFunction")}.setCount(${between(entry.countMin, entry.countMax)}))"
        }
        lines += (entry.functions - LootFunction.SET_COUNT).map { ".apply(${function(it, entry.functionParams.of(it))})" }
        return lines + conditions(entry.conditions, entry.conditionParams)
    }

    fun conditions(all: List<LootCondition>, params: Thing) = all.map { ".when(${condition(it, params.of(it))})" }

    fun key(fullId: String): String {
        if (!mc.modern) return id(fullId)
        w.addImport("net.minecraft.resources.ResourceKey")
        return "ResourceKey.create(Registries.LOOT_TABLE, ${id(fullId)})"
    }
}

/** `tagTable` gives the name of the table that an export makes for a tag. */
fun generateLootTableProvider(
    project: ModProject, tables: List<LootTable>, pkg: String, clsName: String, mc: McVersion, fullItem: (String) -> String,
    tagTable: (String) -> String,
): String {
    val loot = Loot(pkg, mc, fullItem)
    val w = loot.w
    val name = "${clsName}LootTableProvider"
    w.addImport(
        "java.util.List", "java.util.Set", "java.util.function.BiConsumer", "net.minecraft.data.PackOutput",
        "net.minecraft.data.loot.LootTableProvider", "$STORAGE.LootPool", "$STORAGE.LootTable",
        "$STORAGE.parameters.LootContextParamSets",
    )
    val kinds = tables.groupBy { it.tableType }
    // The table that an export makes for a tag -> the tag
    val tags = tables.flatMap { it.pools }.flatMap { it.entries }.filter { it.entryType == LootEntryType.TAG }.map { named(it.itemId, project.modId) }
        .associateBy { "${project.modId}:${tagTable(it)}" }
    val sets = (kinds.keys + if (tags.isEmpty()) emptySet() else setOf("generic")).toList()
    w.line()
    w.comment("The mod's loot tables. Change them here, run \"gradle generateData\", and the JSON files follow")
    w.block("public class $name extends LootTableProvider") {
        if (mc.modern) {
            w.addImport("java.util.concurrent.CompletableFuture", "net.minecraft.core.HolderLookup", "net.minecraft.resources.ResourceKey")
        }
        w.block("public $name(PackOutput output${if (mc.modern) ", CompletableFuture<HolderLookup.Provider> registries" else ""})") {
            w.line("super(output, Set.of(), List.of(")
            for (kind in sets) {
                val start = if (mc.modern) "lookup -> out -> ${kind}Tables(lookup, out)" else "() -> $name::${kind}Tables"
                val params = if (kind == "generic") "ALL_PARAMS" else kind.uppercase()
                w.line("    new SubProviderEntry($start, LootContextParamSets.$params)${if (kind == sets.last()) "" else ","}")
            }
            w.line(if (mc.modern) "), registries);" else "));")
        }

        val keyType = if (mc.modern) "ResourceKey<LootTable>" else "ResourceLocation"
        for (kind in sets) {
            w.line()
            val first = if (mc.modern) "HolderLookup.Provider registries, " else ""
            w.block("private static void ${kind}Tables(${first}BiConsumer<$keyType, LootTable.Builder> output)") {
                for (table in kinds[kind].orEmpty()) {
                    w.line("output.accept(${loot.key("${project.modId}:${table.tableId}")}, LootTable.lootTable()")
                    for (pool in table.pools) {
                        w.line("    .withPool(LootPool.lootPool()")
                        w.line("        .setRolls(${loot.number(pool.rollsMin, pool.rollsMax)})")
                        if (pool.bonusRolls.d != 0.0) w.line("        .setBonusRolls(${loot.number(pool.bonusRolls, pool.bonusRolls)})")
                        for (entry in pool.entries) {
                            val lines = loot.entry(entry, project.modId, tagTable).let { it.dropLast(1) + "${it.last()})" }
                            w.line("        .add(${lines[0]}")
                            lines.drop(1).forEach { w.line("            $it") }
                        }
                        loot.conditions(pool.conditions, pool.conditionParams).forEach { w.line("        $it") }
                        w.line("    )")
                    }
                    w.line(");")
                }
                if (kind == "generic") {
                    for ((tableId, tag) in tags) {
                        w.line("output.accept(${loot.key(tableId)}, LootTable.lootTable().withPool(LootPool.lootPool()")
                        w.line("    .setRolls(${loot.number(1, 1)}).add(${loot.use("entries", "TagEntry")}.expandTag(${loot.tag(tag)}))));")
                    }
                }
            }
        }
        loot.helpers()
        if (loot.readsNbt) {
            w.addImport(
                "com.mojang.brigadier.exceptions.CommandSyntaxException", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser",
            )
            w.line()
            w.block("private static CompoundTag nbt(String text)") {
                w.block("try") {
                    w.line("return TagParser.parseTag(text);")
                    w.otherwise("catch (CommandSyntaxException e)")
                    w.line("throw new IllegalArgumentException(text, e);")
                }
            }
        }
    }
    return w.build()
}

/** What the loader calls to generate the data. `subPackage` is for a loader's module of an Architectury mod. */
fun generateDataEntry(
    pkg: String, clsName: String, loader: String, mc: McVersion, recipes: Boolean, loot: Boolean, subPackage: String = "",
): String {
    val fabric = loader in listOf("fabric", "quilt")
    val name = "${clsName}DataGenerator"
    val w = JavaWriter("$pkg.${subPackage.ifEmpty { "datagen" }}")
    val providers = listOfNotNull(
        ("${clsName}RecipeProvider" to if (mc.modern) ".Runner" else "").takeIf { recipes }, ("${clsName}LootTableProvider" to "").takeIf { loot },
    )
    if (subPackage.isNotEmpty()) w.addImports(providers.map { (provider, _) -> "$pkg.datagen.$provider" })
    w.line()
    if (fabric) {
        w.addImport(
            "net.fabricmc.fabric.api.datagen.v1.DataGeneratorEntrypoint", "net.fabricmc.fabric.api.datagen.v1.FabricDataGenerator",
            "net.fabricmc.fabric.api.datagen.v1.FabricDataOutput",
        )
        w.block("public class $name implements DataGeneratorEntrypoint") {
            w.annotation("Override")
            w.block("public void onInitializeDataGenerator(FabricDataGenerator generator)") {
                w.line("FabricDataGenerator.Pack pack = generator.createPack();")
                val more = ", java.util.concurrent.CompletableFuture<net.minecraft.core.HolderLookup.Provider> registries"
                for ((provider, runner) in providers) {
                    val arguments = "FabricDataOutput output${if (mc.modern) more else ""}"
                    w.line("pack.addProvider(($arguments) -> new $provider$runner(output${if (mc.modern) ", registries" else ""}));")
                }
                if (subPackage.isNotEmpty()) writeCloser(w)
            }
        }
    } else {
        val root = if (loader == "forge") "net.minecraftforge" else "net.neoforged.neoforge"
        // NeoForge has one for the client and one for the server since 1.21.4
        val event = if (loader == "neoforge" && mc.atLeast("1.21.4")) "GatherDataEvent.Server" else "GatherDataEvent"
        w.addImport("$root.data.event.GatherDataEvent", "net.minecraft.data.PackOutput")
        w.block("public class $name") {
            w.block("public static void gather($event event)") {
                w.line("PackOutput output = event.getGenerator().getPackOutput();")
                for ((provider, runner) in providers) {
                    val more = if (mc.modern) ", event.getLookupProvider()" else ""
                    w.line("event.getGenerator().addProvider(true, new $provider$runner(output$more));")
                }
            }
        }
    }
    return w.build()
}

private fun writeCloser(w: JavaWriter) {
    w.line()
    w.comment("Architectury's development tools leave threads behind, and those would keep Java open forever")
    w.line("Thread game = Thread.currentThread();")
    w.block("Thread closer = new Thread(() ->", ");") {
        w.block("try") { w.line("game.join();") }
        w.block("catch (InterruptedException e)") { w.line("return;") }
        w.line("System.exit(0);")
    }
    w.line("closer.setDaemon(true);")
    w.line("closer.start();")
}

private fun char(symbol: String): String = mapOf("'" to "'\\''", "\\" to "'\\\\'")[symbol] ?: "'$symbol'"

