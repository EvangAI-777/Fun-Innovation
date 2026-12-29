"""Java data generation: classes that make the recipes and loot tables, for mod makers who would rather write Java than JSON.

An export has the finished JSON files already, so nobody needs these. But whoever goes on in Java can change the
providers and run ``gradle generateData``, and the JSON files follow.

The providers are Minecraft's own kind, the same on every loader. What Minecraft's builders can't say stays a JSON file:
results with extra data, the mod's own recipe types, and loot tables that depend on something that isn't there while the
data is being generated.
"""

from __future__ import annotations

from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import (
    BlastingRecipe, CampfireRecipe, ShapedRecipe, ShapelessRecipe, SmeltingRecipe, SmithingRecipe, SmokingRecipe, StonecuttingRecipe,
)

from .compat import McVersion
from .java import JavaWriter, to_java_string, to_pascal_case

_COOKING = {SmeltingRecipe: "smelting", BlastingRecipe: "blasting", SmokingRecipe: "smoking", CampfireRecipe: "campfireCooking"}
_PLAIN = (ShapedRecipe, ShapelessRecipe, *_COOKING, StonecuttingRecipe, SmithingRecipe)
# What a table has to be about, for Minecraft to know the answer. The game itself lets the rest pass and says no, but its generator stops
_ONLY_BLOCKS = {
    LootCondition.SURVIVES_EXPLOSION, LootCondition.SILK_TOUCH, LootCondition.WITHOUT_SILK_TOUCH, LootCondition.MATCH_TOOL,
    LootFunction.APPLY_BONUS, LootFunction.EXPLOSION_DECAY, LootFunction.COPY_NAME,
}
_ONLY_MOBS = {LootCondition.KILLED_BY_PLAYER, LootCondition.RANDOM_CHANCE_WITH_LOOTING, LootFunction.LOOTING_ENCHANT}


def builder_recipes(project: ModProject) -> list:
    """The recipes that Minecraft's own builders can make."""
    def fits(recipe) -> bool:
        if not isinstance(recipe, _PLAIN) or recipe.result_nbt:
            return False
        if isinstance(recipe, ShapedRecipe):
            used = set("".join(recipe.pattern)) - {" "}
            return len("".join(recipe.pattern)) > 1 and used == set(recipe.key) and len({len(r) for r in recipe.pattern}) == 1
        return True
    return [r for r in project.recipes if fits(r)]


def builder_tables(tables: list[LootTable], mod_id: str) -> list[LootTable]:
    """The loot tables that Minecraft's own builders can make."""
    def parts(table: LootTable):
        for pool in table.pools:
            yield from pool.conditions
            for entry in pool.entries:
                yield from (*entry.conditions, *entry.functions)

    def biomes(table: LootTable):
        for part in (p for pool in table.pools for p in (pool, *pool.entries)):
            yield from (part.condition_params.get("biome") or {}).get("biomes", [])

    def fits(table: LootTable) -> bool:
        used = set(parts(table))
        return (
            table.table_type in ("block", "entity", "chest", "generic")
            and not (used & _ONLY_BLOCKS and table.table_type != "block" or used & _ONLY_MOBS and table.table_type != "entity")
            and not any(b.startswith(f"{mod_id}:") for b in biomes(table))
        )

    found = {f"{mod_id}:{t.table_id}": t for t in tables if fits(t)}

    def leads_out(table: LootTable) -> bool:
        links = (e.item_id if ":" in e.item_id else f"{mod_id}:{e.item_id}" for pool in table.pools for e in pool.entries if e.entry_type == LootEntryType.TABLE)
        return any(link not in found for link in links)

    # The generator wants to see every table that another one leads to
    while gone := [name for name, table in found.items() if leads_out(table)]:
        for name in gone:
            del found[name]
    return list(found.values())


class _Data:
    """What both providers need: the way to say an item, a tag or an ID in this version of Minecraft."""

    def __init__(self, pkg: str, mc: McVersion, full_item) -> None:
        self.mc, self.full_item = mc, full_item
        self.w = w = JavaWriter()
        w.set_package(f"{pkg}.datagen")
        w.add_import("net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation")

    def item(self, item_id: str) -> str:
        return f"item({to_java_string(self.full_item(item_id))})"

    def tag(self, tag: str) -> str:
        self.w.add_import("net.minecraft.tags.TagKey")
        return f"TagKey.create(Registries.ITEM, {self.id(tag)})"

    def id(self, full_id: str) -> str:
        namespace, _, path = full_id.rpartition(":")
        return self.mc.full_location(f"{namespace or 'minecraft'}:{path}")

    def helpers(self) -> None:
        self.w.add_import("net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.world.item.Item")
        self.w.line()
        self.w.open_block("private static Item item(String id)")
        location = "ResourceLocation.parse(id)" if self.mc.modern else "new ResourceLocation(id)"
        self.w.line(f"return BuiltInRegistries.ITEM.{'getValue' if self.mc.modern else 'get'}({location});")
        self.w.close_block()


def generate_recipe_provider(project: ModProject, recipes: list, pkg: str, cls_name: str, mc: McVersion, full_item) -> str:
    data = _Data(pkg, mc, full_item)
    w, name = data.w, f"{cls_name}RecipeProvider"
    w.add_import(
        "net.minecraft.data.recipes.RecipeCategory", "net.minecraft.data.recipes.RecipeProvider",
        "net.minecraft.world.item.crafting.Ingredient",
    )
    if not mc.newest:
        w.add_import("net.minecraft.data.PackOutput")
    output = "output"
    w.line()
    w.comment("The mod's recipes. Change them here, run \"gradle generateData\", and the JSON files follow")
    w.open_block(f"public class {name} extends RecipeProvider")
    if mc.newest:
        w.add_import(
            "java.util.Set", "net.minecraft.advancements.Advancement", "net.minecraft.core.Registry",
            "net.minecraft.core.registries.MultiRegistryBootstrap", "net.minecraft.data.worldgen.BootstrapContext",
            "net.minecraft.resources.ResourceKey", "net.minecraft.world.item.crafting.Recipe",
        )
        w.open_block(f"public {name}(BootstrapContext<Recipe<?>> recipes, BootstrapContext<Advancement> advancements)")
        w.line("super(recipes, advancements);")
        w.close_block()
        w.line()
        w.annotation("Override")
        w.open_block("public void buildRecipes()")
    elif mc.modern:
        w.add_import(
            "java.util.concurrent.CompletableFuture", "net.minecraft.core.HolderLookup", "net.minecraft.data.recipes.RecipeOutput",
            "net.minecraft.resources.ResourceKey",
        )
        w.open_block(f"public {name}(HolderLookup.Provider registries, RecipeOutput output)")
        w.line("super(registries, output);")
        w.close_block()
        w.line()
        w.annotation("Override")
        w.open_block("public void buildRecipes()")
    else:
        w.open_block(f"public {name}(PackOutput output)")
        w.line("super(output);")
        w.close_block()
        w.line()
        w.annotation("Override")
        if mc.at_least("1.20.2"):
            w.add_import("net.minecraft.data.recipes.RecipeOutput")
            w.open_block("public void buildRecipes(RecipeOutput output)")
        else:
            w.add_import("java.util.function.Consumer", "net.minecraft.data.recipes.FinishedRecipe")
            w.open_block("public void buildRecipes(Consumer<FinishedRecipe> output)")

    def ingredient(item_id: str) -> str:
        full = full_item(item_id)
        if not full.startswith("#"):
            return f"Ingredient.of({data.item(item_id)})"
        return f"tag({data.tag(full[1:])})" if mc.modern else f"Ingredient.of({data.tag(full[1:])})"

    def has(item_id: str) -> str:
        full = full_item(item_id)
        return f"has({data.tag(full[1:])})" if full.startswith("#") else f"has({data.item(item_id)})"

    def crafting(kind: str, result: str, count: int) -> str:
        if mc.modern:
            return f"{kind}(RecipeCategory.MISC, {data.item(result)}, {count})"
        builder = f"{to_pascal_case(kind)}RecipeBuilder"
        w.add_import(f"net.minecraft.data.recipes.{builder}")
        return f"{builder}.{kind}(RecipeCategory.MISC, {data.item(result)}, {count})"

    for recipe in recipes:
        key = data.id(f"{project.mod_id}:{recipe.recipe_id}")
        if mc.modern:
            key = f"ResourceKey.create(Registries.RECIPE, {key})"
        unlock, steps = "unlockedBy", []
        if isinstance(recipe, ShapedRecipe):
            start, first = crafting("shaped", recipe.result, recipe.count), next(iter(recipe.key.values()))
            steps = [f".pattern({to_java_string(row)})" for row in recipe.pattern]
            steps += [f".define({_char(symbol)}, {ingredient(item)})" for symbol, item in recipe.key.items()]
        elif isinstance(recipe, ShapelessRecipe):
            start, first = crafting("shapeless", recipe.result, recipe.count), recipe.ingredients[0]
            steps = [f".requires({ingredient(item)})" for item in recipe.ingredients]
        elif isinstance(recipe, StonecuttingRecipe):
            w.add_import("net.minecraft.data.recipes.SingleItemRecipeBuilder")
            first = recipe.ingredient
            start = f"SingleItemRecipeBuilder.stonecutting({ingredient(first)}, RecipeCategory.MISC, {data.item(recipe.result)}, {recipe.count})"
        elif isinstance(recipe, SmithingRecipe):
            w.add_import("net.minecraft.data.recipes.SmithingTransformRecipeBuilder")
            parts = ", ".join(ingredient(i) for i in (recipe.template, recipe.base, recipe.addition))
            start, first, unlock = f"SmithingTransformRecipeBuilder.smithing({parts}, RecipeCategory.MISC, {data.item(recipe.result)})", recipe.addition, "unlocks"
        else:
            w.add_import("net.minecraft.data.recipes.SimpleCookingRecipeBuilder")
            first = recipe.ingredient
            book = ""
            if mc.newest and isinstance(recipe, (SmeltingRecipe, BlastingRecipe)):  # smokers and campfires only make food
                w.add_import("net.minecraft.world.item.crafting.CookingBookCategory")
                book = "CookingBookCategory.MISC, "
            start = (f"SimpleCookingRecipeBuilder.{_COOKING[type(recipe)]}({ingredient(first)}, RecipeCategory.MISC, {book}{data.item(recipe.result)}, "
                     f"{float(recipe.experience)}f, {recipe.cooking_time})")
        w.line(start)
        for step in steps:
            w.line(f"    {step}")
        w.line(f'    .{unlock}("has_ingredient", {has(first)})')
        w.line(f"    .save({output}, {key});")
    w.close_block()
    data.helpers()
    if mc.newest:
        w.line()
        w.comment("Minecraft asks for this one, and it makes the provider above")
        w.open_block("public static MultiRegistryBootstrap create()")
        w.open_block("return new MultiRegistryBootstrap()")
        w.annotation("Override")
        w.open_block("public Set<ResourceKey<? extends Registry<?>>> requestedRegistries()")
        w.line("return Set.of(Registries.RECIPE, Registries.ADVANCEMENT);")
        w.close_block()
        w.line()
        w.annotation("Override")
        w.open_block("public void run(BootstrapGetter getter)")
        w.line(f"new {name}(getter.get(Registries.RECIPE), getter.get(Registries.ADVANCEMENT)).buildRecipes();")
        w.close_block()
        w.close_block(";")
        w.close_block()
    elif mc.modern:
        w.line()
        w.comment("Minecraft asks for this one, and it makes the provider above")
        w.open_block("public static class Runner extends RecipeProvider.Runner")
        w.open_block("public Runner(PackOutput output, CompletableFuture<HolderLookup.Provider> registries)")
        w.line("super(output, registries);")
        w.close_block()
        w.line()
        w.annotation("Override")
        w.open_block("protected RecipeProvider createRecipeProvider(HolderLookup.Provider registries, RecipeOutput output)")
        w.line(f"return new {name}(registries, output);")
        w.close_block()
        w.line()
        w.annotation("Override")
        w.open_block("public String getName()")
        w.line(f"return {to_java_string(f'Recipes of {project.name}')};")
        w.close_block()
        w.close_block()
    w.close_block()
    return w.build()


class _Loot(_Data):
    """Loot tables in Java."""

    storage = "net.minecraft.world.level.storage.loot"

    def use(self, package: str, name: str) -> str:
        self.w.add_import(f"{self.storage}.{package}.{name}" if package else f"{self.storage}.{name}")
        return name

    def registry(self, name: str) -> str:
        if self.mc.newest:
            return f"output.lookup(Registries.{name})"
        return f"registries.lookupOrThrow(Registries.{name})"

    def enchantment(self, full_id: str) -> str:
        if self.mc.modern:
            self.w.add_import("net.minecraft.resources.ResourceKey")
            return f"{self.registry('ENCHANTMENT')}.getOrThrow(ResourceKey.create(Registries.ENCHANTMENT, {self.id(full_id)}))"
        self.w.add_import("net.minecraft.core.registries.BuiltInRegistries")
        return f"BuiltInRegistries.ENCHANTMENT.get({self.id(full_id)})"

    def number(self, low: float, high: float, whole: bool = True) -> str:
        """A number for Minecraft to pick. 26.4 has whole ones and ones with a fraction, each with a place of their own."""
        if self.mc.newest:
            name = self.use("providers.number.ints", "ContextIntProviders") if whole else self.use("providers.number.floats", "ContextFloatProviders")
            shown = [str(round(n)) if whole else f"{float(n)}f" for n in (low, high)]
            return f"{name}.exactly({shown[0]})" if low == high else f"{name}.between({', '.join(shown)})"
        if low == high:
            return f"{self.use('providers.number', 'ConstantValue')}.exactly({float(low)}f)"
        return f"{self.between(low, high)}"

    def between(self, low: float, high: float, whole: bool = True) -> str:
        if self.mc.newest:
            return self.number(low, high, whole)
        return f"{self.use('providers.number', 'UniformGenerator')}.between({float(low)}f, {float(high)}f)"

    def tool(self, items: list[str]) -> str:
        self.w.add_import("net.minecraft.advancements.critereon.ItemPredicate")
        predicate = "ItemPredicate.Builder.item()"
        if items:
            tags = items[0].startswith("#")
            wanted = self.tag(items[0][1:]) if tags else ", ".join(self.item(i) for i in items)
            predicate += f".of({self.registry('ITEM') + ', ' if self.mc.modern else ''}{wanted})"
        return f"{self.use('predicates', 'MatchTool')}.toolMatches({predicate})"

    def silk_touch(self) -> str:
        critereon = "net.minecraft.advancements.critereon"
        self.w.add_import(f"{critereon}.ItemPredicate", f"{critereon}.EnchantmentPredicate", f"{critereon}.MinMaxBounds")
        silk = f"new EnchantmentPredicate({self.enchantment('minecraft:silk_touch')}, MinMaxBounds.Ints.atLeast(1))"
        if self.mc.newer:
            predicates = "net.minecraft.core.component.predicates"
            self.w.add_import(
                "java.util.List", f"{critereon}.DataComponentMatchers", f"{predicates}.DataComponentPredicates", f"{predicates}.EnchantmentsPredicate",
            )
            has = (".withComponents(DataComponentMatchers.Builder.components().partial("
                   f"DataComponentPredicates.ENCHANTMENTS, EnchantmentsPredicate.enchantments(List.of({silk}))).build())")
        elif self.mc.modern:
            self.w.add_import("java.util.List", f"{critereon}.ItemEnchantmentsPredicate", f"{critereon}.ItemSubPredicates")
            has = f".withSubPredicate(ItemSubPredicates.ENCHANTMENTS, ItemEnchantmentsPredicate.enchantments(List.of({silk})))"
        else:
            has = f".hasEnchantment({silk})"
        return f"{self.use('predicates', 'MatchTool')}.toolMatches(ItemPredicate.Builder.item(){has})"

    def biomes(self, names: list[str]) -> str:
        self.w.add_import("net.minecraft.advancements.critereon.LocationPredicate")
        check = f"{self.use('predicates', 'LocationCheck')}.checkLocation(LocationPredicate.Builder.location()"
        if not names:
            return f"{check})"
        if self.mc.modern:
            if names[0].startswith("#"):
                self.w.add_import("net.minecraft.tags.TagKey")
                return f"{check}.setBiomes({self.registry('BIOME')}.getOrThrow(TagKey.create(Registries.BIOME, {self.id(names[0][1:])}))))"
            self.w.add_import("net.minecraft.core.HolderSet", "net.minecraft.resources.ResourceKey")
            keys = ", ".join(f"{self.registry('BIOME')}.getOrThrow(ResourceKey.create(Registries.BIOME, {self.id(n)}))" for n in names)
            return f"{check}.setBiomes(HolderSet.direct({keys})))"
        self.w.add_import("net.minecraft.resources.ResourceKey")
        checks = [f"{check}.setBiome(ResourceKey.create(Registries.BIOME, {self.id(n)})))" for n in names]
        return checks[0] if len(checks) == 1 else f"{self.use('predicates', 'AnyOfCondition')}.anyOf({', '.join(checks)})"

    def condition(self, condition: LootCondition, params: dict) -> str:
        predicates = lambda name: self.use("predicates", name)  # noqa: E731
        match condition:
            case LootCondition.SURVIVES_EXPLOSION:
                return f"{predicates('ExplosionCondition')}.survivesExplosion()"
            case LootCondition.KILLED_BY_PLAYER:
                return f"{predicates('LootItemKilledByPlayerCondition')}.killedByPlayer()"
            case LootCondition.RANDOM_CHANCE:
                return f"{predicates('LootItemRandomChanceCondition')}.randomChance({float(params.get('chance', 0.5))}f)"
            case LootCondition.SILK_TOUCH:
                return self.silk_touch()
            case LootCondition.WITHOUT_SILK_TOUCH:
                return f"{predicates('InvertedLootItemCondition')}.invert({self.silk_touch()})"
            case LootCondition.MATCH_TOOL:
                return self.tool(params.get("items", []))
            case LootCondition.BIOME:
                return self.biomes(params.get("biomes", []))
            case LootCondition.RANDOM_CHANCE_WITH_LOOTING:
                numbers = f"{float(params.get('chance', 0.025))}f, {float(params.get('looting_multiplier', 0.01))}f"
                if self.mc.modern:
                    where = self.registry("ENCHANTMENT") if self.mc.newest else "registries"
                    return f"{predicates('LootItemRandomChanceWithEnchantedBonusCondition')}.randomChanceAndLootingBoost({where}, {numbers})"
                return f"{predicates('LootItemRandomChanceWithLootingCondition')}.randomChanceAndLootingBoost({numbers})"
        raise ValueError(f"Unknown condition: {condition}")

    def function(self, function: LootFunction, params: dict) -> str:
        functions = lambda name: self.use("functions", name)  # noqa: E731
        match function:
            case LootFunction.ENCHANT_RANDOMLY:
                name, wanted = functions("EnchantRandomlyFunction"), params.get("enchantments")
                if not wanted:
                    if self.mc.modern:
                        return f"new {name}.Builder()"
                    return f"{name}.randomEnchantment()" if self.mc.at_least("1.20.5") else f"{name}.randomApplicableEnchantment()"
                if self.mc.modern:
                    self.w.add_import("net.minecraft.core.HolderSet")
                    return f"new {name}.Builder().withOneOf(HolderSet.direct({', '.join(map(self.enchantment, wanted))}))"
                return f"new {name}.Builder()" + "".join(f".withEnchantment({self.enchantment(e)})" for e in wanted)
            case LootFunction.APPLY_BONUS:
                return f"{functions('ApplyBonusCount')}.addOreBonusCount({self.enchantment('minecraft:fortune')})"
            case LootFunction.EXPLOSION_DECAY:
                return f"{functions('ApplyExplosionDecay')}.explosionDecay()"
            case LootFunction.COPY_NAME:
                name = functions("CopyNameFunction")
                if self.mc.newer:
                    return f"{name}.copyName({self.use('', 'LootContext')}.BlockEntityTarget.BLOCK_ENTITY)"
                return f"{name}.copyName({name}.NameSource.BLOCK_ENTITY)"
            case LootFunction.FURNACE_SMELT:
                return f"{functions('SmeltItemFunction')}.smelted()"
            case LootFunction.LOOTING_ENCHANT:
                count = self.between(params.get("min", 0), params.get("max", 1), whole=False)
                if self.mc.modern:
                    where = self.registry("ENCHANTMENT") if self.mc.newest else "registries"
                    return f"{functions('EnchantedCountIncreaseFunction')}.lootingMultiplier({where}, {count})"
                return f"{functions('LootingEnchantFunction')}.lootingMultiplier({count})"
            case LootFunction.SET_NBT:
                self.reads_nbt = True
                name, method = ("SetCustomDataFunction", "setCustomData") if self.mc.modern else ("SetNbtFunction", "setTag")
                return f"{functions(name)}.{method}(nbt({to_java_string(params.get('nbt', '{}'))}))"
            case LootFunction.EXPLORATION_MAP:
                self.w.add_import("net.minecraft.tags.TagKey")
                decoration = params.get("decoration", "red_x").removeprefix("minecraft:")
                maps = "net.minecraft.world.level.saveddata.maps"
                if self.mc.modern:
                    self.w.add_import(f"{maps}.MapDecorationType", "net.minecraft.core.registries.BuiltInRegistries")
                    decoration = f"BuiltInRegistries.MAP_DECORATION_TYPE.get({self.id(decoration)}).orElseThrow()"
                else:
                    self.w.add_import(f"{maps}.MapDecoration")
                    decoration = f"MapDecoration.Type.{decoration.upper()}"
                where = f"TagKey.create(Registries.STRUCTURE, {self.id(params.get('destination', 'minecraft:on_treasure_maps'))})"
                start = f"makeExplorationMap({self.registry('STRUCTURE')}.getOrThrow({where}))" if self.mc.newest else f"makeExplorationMap().setDestination({where})"
                return (
                    f"{functions('ExplorationMapFunction')}.{start}"
                    f".setMapDecoration({decoration}).setZoom((byte) {params.get('zoom', 2)})"
                    f".setSkipKnownStructures({str(params.get('skip_existing_chunks', True)).lower()})"
                    + (f").apply({self.empty_map()}" if self.mc.newest else "")
                )
        raise ValueError(f"Unknown function: {function}")

    def empty_map(self) -> str:
        """Since 26.3 an exploration map is a filled map from the start. If there's nothing to find, it's an empty one, as before."""
        self.w.add_import(
            "java.util.Optional", "net.minecraft.advancements.critereon.DataComponentMatchers", "net.minecraft.advancements.critereon.ItemPredicate",
            "net.minecraft.core.component.DataComponents", "net.minecraft.core.registries.BuiltInRegistries",
        )
        return (
            f"{self.use('functions', 'FilteredFunction')}.filtered(ItemPredicate.Builder.item()"
            ".withComponents(DataComponentMatchers.Builder.components().any(DataComponents.MAP_ID).build()).build())"
            f".onFail(new {self.use('functions', 'SetItemFunction')}(Optional.empty(), BuiltInRegistries.ITEM.wrapAsHolder(item(\"minecraft:map\"))))"
        )

    def entry(self, entry: LootEntry, mod_id: str, tag_table) -> list[str]:
        """The lines of one entry."""
        full = entry.item_id if ":" in entry.item_id else f"{mod_id}:{entry.item_id}"
        if entry.entry_type in (LootEntryType.TAG, LootEntryType.TABLE):
            table = f"{mod_id}:{tag_table(full)}" if entry.entry_type == LootEntryType.TAG else full
            if self.mc.newest:
                lines = [f"{self.use('entries', 'NestedLootTable')}.lootTableReference({self.registry('LOOT_TABLE')}.getOrThrow({self.key(table)}))"]
            elif self.mc.modern:
                lines = [f"{self.use('entries', 'NestedLootTable')}.lootTableReference({self.key(table)})"]
            else:
                lines = [f"{self.use('entries', 'LootTableReference')}.lootTableReference({self.key(table)})"]
        elif entry.entry_type == LootEntryType.EMPTY:
            lines = [f"{self.use('entries', 'EmptyLootItem')}.emptyItem()"]
        else:
            finds = self.mc.newest and full == "minecraft:map" and LootFunction.EXPLORATION_MAP in entry.functions
            lines = [f"{self.use('entries', 'LootItem')}.lootTableItem(item({to_java_string('minecraft:filled_map' if finds else full)}))"]
        if entry.weight != 1:
            lines.append(f".setWeight({entry.weight})")
        if entry.count_min != 1 or entry.count_max != 1:
            lines.append(f".apply({self.use('functions', 'SetItemCountFunction')}.setCount({self.between(entry.count_min, entry.count_max)}))")
        lines += [f".apply({self.function(f, entry.function_params.get(f.value) or {})})" for f in entry.functions if f != LootFunction.SET_COUNT]
        return lines + self.conditions(entry)

    def conditions(self, part: LootEntry | LootPool) -> list[str]:
        return [f".when({self.condition(c, (part.condition_params or {}).get(c.value) or {})})" for c in part.conditions]

    def key(self, full_id: str) -> str:
        if not self.mc.modern:
            return self.id(full_id)
        self.w.add_import("net.minecraft.resources.ResourceKey")
        return f"ResourceKey.create(Registries.LOOT_TABLE, {self.id(full_id)})"


def generate_loot_table_provider(project: ModProject, tables: list[LootTable], pkg: str, cls_name: str, mc: McVersion, full_item, tag_table) -> str:
    """``tag_table`` gives the name of the table that an export makes for a tag."""
    loot = _Loot(pkg, mc, full_item)
    w, name = loot.w, f"{cls_name}LootTableProvider"
    loot.reads_nbt = False
    w.add_import(
        "java.util.List", "java.util.Set", "net.minecraft.data.loot.LootTableProvider", f"{loot.storage}.LootPool", f"{loot.storage}.LootTable",
        f"{loot.storage}.parameters.LootContextParamSets",
    )
    kinds: dict[str, list[LootTable]] = {}
    for table in tables:
        kinds.setdefault(table.table_type, []).append(table)
    w.line()
    w.comment("The mod's loot tables. Change them here, run \"gradle generateData\", and the JSON files follow")
    w.open_block(f"public class {name} extends LootTableProvider")
    if mc.newest:
        w.add_import("net.minecraft.data.loot.LootTableSubProvider")
    else:
        w.add_import("java.util.function.BiConsumer", "net.minecraft.data.PackOutput")
    if mc.newest:
        w.open_block(f"public {name}()")
    elif mc.modern:
        w.add_import("java.util.concurrent.CompletableFuture", "net.minecraft.core.HolderLookup", "net.minecraft.resources.ResourceKey")
        w.open_block(f"public {name}(PackOutput output, CompletableFuture<HolderLookup.Provider> registries)")
    else:
        w.open_block(f"public {name}(PackOutput output)")
    tags = {f"{project.mod_id}:{tag_table(t)}": t for table in tables for pool in table.pools for e in pool.entries if e.entry_type == LootEntryType.TAG
            for t in [e.item_id if ":" in e.item_id else f"{project.mod_id}:{e.item_id}"]}
    sets = [(kind, {"generic": "ALL_PARAMS"}.get(kind, kind.upper())) for kind in kinds]
    if tags and "generic" not in kinds:
        sets.append(("generic", "ALL_PARAMS"))
    w.line("super(Set.of(), List.of(" if mc.newest else "super(output, Set.of(), List.of(")
    for i, (kind, params) in enumerate(sets):
        start = f"lookup -> out -> {kind}Tables(lookup, out)" if mc.modern else f"() -> {name}::{kind}Tables"
        if mc.newest:
            start = f"output -> () -> {kind}Tables(output)"
        w.line(f"    new SubProviderEntry({start}, LootContextParamSets.{params}){',' if i < len(sets) - 1 else ''}")
    w.line("), registries);" if mc.modern and not mc.newest else "));")
    w.close_block()

    key_type = "ResourceKey<LootTable>" if mc.modern else "ResourceLocation"
    for kind, _ in sets:
        w.line()
        first = "HolderLookup.Provider registries, " if mc.modern else ""
        takes = "LootTableSubProvider.Context output" if mc.newest else f"{first}BiConsumer<{key_type}, LootTable.Builder> output"
        w.open_block(f"private static void {kind}Tables({takes})")
        for table in kinds.get(kind, []):
            w.line(f"output.accept({loot.key(f'{project.mod_id}:{table.table_id}')}, LootTable.lootTable()")
            for pool in table.pools:
                w.line("    .withPool(LootPool.lootPool()")
                w.line(f"        .setRolls({loot.number(pool.rolls_min, pool.rolls_max)})")
                if pool.bonus_rolls:
                    w.line(f"        .setBonusRolls({loot.number(pool.bonus_rolls, pool.bonus_rolls, whole=False)})")
                for entry in pool.entries:
                    lines = loot.entry(entry, project.mod_id, tag_table)
                    w.line(f"        .add({lines[0]}{')' if len(lines) == 1 else ''}")
                    for i, line in enumerate(lines[1:], 2):
                        w.line(f"            {line}{')' if i == len(lines) else ''}")
                for line in loot.conditions(pool):
                    w.line(f"        {line}")
                w.line("    )")
            w.line(");")
        if kind == "generic":
            for table_id, tag in tags.items():
                w.line(f"output.accept({loot.key(table_id)}, LootTable.lootTable().withPool(LootPool.lootPool()")
                items = f"{loot.registry('ITEM')}.getOrThrow({loot.tag(tag)})" if mc.newest else loot.tag(tag)
                w.line(f"    .setRolls({loot.number(1, 1)}).add({loot.use('entries', 'TagEntry')}.expandTag({items}))));")
        w.close_block()
    loot.helpers()
    if loot.reads_nbt:
        w.add_import("com.mojang.brigadier.exceptions.CommandSyntaxException", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser")
        w.line()
        w.open_block("private static CompoundTag nbt(String text)")
        w.open_block("try")
        w.line("return TagParser.parseTag(text);")
        w._indent -= 1
        w.open_block("} catch (CommandSyntaxException e)")
        w.line("throw new IllegalArgumentException(text, e);")
        w.close_block()
        w.close_block()
    w.close_block()
    return w.build()


def generate_data_entry(pkg: str, cls_name: str, loader: str, mc: McVersion, recipes: bool, loot: bool, sub_package: str = "") -> str:
    """What the loader calls to generate the data. ``sub_package`` is for a loader's module of an Architectury mod."""
    fabric = loader in ("fabric", "quilt")
    name = f"{cls_name}DataGenerator"
    w = JavaWriter()
    w.set_package(f"{pkg}.{sub_package or 'datagen'}")
    providers = [(f"{cls_name}RecipeProvider", ".Runner" if mc.modern else "")] * recipes + [(f"{cls_name}LootTableProvider", "")] * loot
    if sub_package:
        w.add_import(*(f"{pkg}.datagen.{p}" for p, _ in providers))
    own_set = mc.newest and loader == "neoforge"  # NeoForge makes the set by itself, and only asks what goes in
    if own_set and loot:
        w.add_import("net.minecraft.core.registries.Registries")
    if mc.newest and not own_set:
        # One set of registries for all of it, the way Minecraft makes its own
        w.add_import("java.util.concurrent.CompletableFuture", "net.minecraft.core.HolderLookup", "net.minecraft.core.RegistrySetBuilder",
                     "net.minecraft.data.registries.RegistriesDatapackGenerator")
        if loot:
            w.add_import("net.minecraft.core.registries.Registries")
    w.line()
    if fabric:
        w.add_import("net.fabricmc.fabric.api.datagen.v1.DataGeneratorEntrypoint", "net.fabricmc.fabric.api.datagen.v1.FabricDataGenerator",
                     "net.fabricmc.fabric.api.datagen.v1.FabricDataOutput")
        w.open_block(f"public class {name} implements DataGeneratorEntrypoint")
        w.annotation("Override")
        w.open_block("public void onInitializeDataGenerator(FabricDataGenerator generator)")
        w.line("FabricDataGenerator.Pack pack = generator.createPack();")
        if mc.newest:
            w.comment("Without Minecraft's own recipes and loot tables, because these are new ones")
            w.line("pack.addProvider((FabricDataOutput output, CompletableFuture<HolderLookup.Provider> all) ->")
            w.line(f"    RegistriesDatapackGenerator.forReloadableLayer(output, generator.getWorldRegistries().thenApply({name}::build)));")
        for provider, runner in providers if not mc.newest else ():
            arguments = "FabricDataOutput output, java.util.concurrent.CompletableFuture<net.minecraft.core.HolderLookup.Provider> registries" if mc.modern else "FabricDataOutput output"
            w.line(f"pack.addProvider(({arguments}) -> new {provider}{runner}(output{', registries' if mc.modern else ''}));")
        if sub_package:
            w.line()
            w.comment("Architectury's development tools leave threads behind, and those would keep Java open forever")
            w.line("Thread game = Thread.currentThread();")
            w.open_block("Thread closer = new Thread(() ->")
            w.open_block("try")
            w.line("game.join();")
            w.close_block()
            w.open_block("catch (InterruptedException e)")
            w.line("return;")
            w.close_block()
            w.line("System.exit(0);")
            w.close_block(");")
            w.line("closer.setDaemon(true);")
            w.line("closer.start();")
    else:
        root = "net.minecraftforge" if loader == "forge" else "net.neoforged.neoforge"
        # NeoForge has one for the client and one for the server since 1.21.4
        event = "GatherDataEvent.Server" if loader == "neoforge" and mc.at_least("1.21.4") else "GatherDataEvent"
        if own_set:
            event = "GatherDataRegistryEntriesEvent"
        w.add_import(f"{root}.data.event.{event.partition('.')[0]}")
        if not own_set:
            w.add_import("net.minecraft.data.PackOutput")
        w.open_block(f"public class {name}")
        w.open_block(f"public static void gather({event} event)")
        if not own_set:
            w.line("PackOutput output = event.getGenerator().getPackOutput();")
        if own_set:
            add = [f"    .add({cls_name}RecipeProvider.create())"] * recipes + [f"    .add(Registries.LOOT_TABLE, new {cls_name}LootTableProvider())"] * loot
            w.line("event")
            for i, line in enumerate(add):
                w.line(line + ";" * (i == len(add) - 1))
        elif mc.newest:
            w.line("event.getGenerator().addProvider(true, RegistriesDatapackGenerator.forReloadableLayer(output,")
            # The event's own lookup makes Minecraft's loot tables too, and stops when it finds none for the mod's mobs
            w.add_import("java.util.concurrent.CompletableFuture", "net.minecraft.data.registries.VanillaRegistries")
            w.line(f"    CompletableFuture.supplyAsync(VanillaRegistries::createWorldLookup).thenApply({name}::build)));")
        for provider, runner in providers if not mc.newest else ():
            w.line(f"event.getGenerator().addProvider(true, new {provider}{runner}(output{', event.getLookupProvider()' if mc.modern else ''}));")
    w.close_block()
    if mc.newest and not own_set:
        w.line()
        w.open_block("private static HolderLookup.Provider build(HolderLookup.Provider world)")
        w.line("return new RegistrySetBuilder()")
        if recipes:
            w.line(f"    .add({cls_name}RecipeProvider.create())")
        if loot:
            w.line(f"    .add(Registries.LOOT_TABLE, new {cls_name}LootTableProvider())")
        w.line("    .build(world);")
        w.close_block()
    w.close_block()
    return w.build()


def _char(symbol: str) -> str:
    return {"'": "'\\''", "\\": "'\\\\'"}.get(symbol, f"'{symbol}'")
