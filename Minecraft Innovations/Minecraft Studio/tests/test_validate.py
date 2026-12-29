"""The validator. What counts as an error was checked against real 1.21.4 and 1.20.4 servers.
The names it knows come from Minecraft's own reports for every version we export for, 1.21.11 and 26.4.1 included.
"""

import sys

import pytest

from full_project import make_full_project
from mcstudio import cli
from mcstudio.codegen.config import generate_config_class
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.model.advancement import TICK, Advancement, AdvancementCriterion, AdvancementDisplay
from mcstudio.model.block import Block, BlockDrop
from mcstudio.model.config import ConfigEntry, ConfigSection, ModConfig
from mcstudio.model.entity import (
    AIGoal, AIGoalType, EntityAttribute, EntityBase, EntityType, MobCategory, SpawnRules,
)
from mcstudio.model.event import EventHandler, EventType
from mcstudio.model.item import FoodProperties, Item, ToolProperties
from mcstudio.model.loot import LootCondition, LootEntry, LootPool, LootTable
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import (
    ShapedRecipe, ShapelessRecipe, SmeltingRecipe, SmithingRecipe, StonecuttingRecipe,
)
from mcstudio.model.worldgen import Biome, PlacedFeature, PlacementConfig
from mcstudio.validate import ERROR, WARNING, validate, vanilla_names

DIRT, STICK = "minecraft:dirt", "minecraft:stick"


def project(mc_version: str = "1.21.4") -> ModProject:
    p = ModProject("demo", "Demo", mc_version=mc_version)
    p.add_item(Item("gem", max_stack_size=16, tags=["demo:gems"]))
    p.add_item(Item("gem_axe", tool=ToolProperties()))
    p.add_block(Block("ore"))
    p.add_block(Block("ghost", has_block_item=False))
    return p


def found(p: ModProject, severity: str = ERROR) -> list[str]:
    problems = validate(p)
    assert severity == ERROR or not [x for x in problems if x.severity == ERROR], problems
    return [x.message for x in problems if x.severity == severity]


def only(messages: list[str], text: str) -> None:
    """Exactly one problem, about this."""
    assert len(messages) == 1 and text in messages[0], messages


class TestGoodProjects:
    @pytest.mark.parametrize("version", ["1.20.1", "1.20.4", "1.21.3", "1.21.4"])
    def test_a_mod_that_works_in_the_game_has_no_errors(self, version):
        assert found(make_full_project(version)) == []

    def test_a_plain_project_has_no_problems(self):
        assert validate(project()) == []

    def test_errors_come_first(self):
        p = project()
        p.items[0].tags.append("nope")
        p.add_recipe(ShapelessRecipe("bad", ["demo:nope"], STICK))
        assert [x.severity for x in validate(p)] == [ERROR, WARNING]


class TestReferences:
    @pytest.mark.parametrize("item", [
        "gem", "demo:gem", "demo:ore", "stick", STICK, "#minecraft:planks", "#planks", "#demo:gems", "othermod:thing",
        "#c:ingots", "beast_spawn_egg",
    ])
    def test_things_that_exist(self, item):
        p = project()
        p.add_entity(EntityType("beast"))
        p.add_recipe(ShapelessRecipe("r", [item], DIRT))
        assert validate(p) == []

    @pytest.mark.parametrize("item,message", [
        ("minecraft:dimond", "Did you mean 'minecraft:diamond'?"),
        ("dimond", "isn't an item in this mod or Minecraft 1.21.4. Did you mean 'minecraft:diamond'?"),
        ("gemm", "Did you mean 'demo:gem'?"),
        ("demo:diamond", "isn't an item in this mod. Did you mean 'minecraft:diamond'?"),
        ("demo:ghost", "a block without an item"),
        ("#minecraft:plank", "isn't an item tag in Minecraft 1.21.4. Did you mean 'minecraft:planks'?"),
        ("#demo:nope", "isn't an item tag in this mod"),
        ("minecraft:air", "nothing at all"),
        ("Gem Stone", "isn't a valid ID"),
    ])
    def test_things_that_do_not(self, item, message):
        p = project()
        p.add_recipe(ShapelessRecipe("r", [item], DIRT))
        only(found(p), message)

    def test_a_result_cannot_be_a_tag(self):
        p = project()
        p.add_recipe(SmeltingRecipe("r", DIRT, "#minecraft:planks"))
        only(found(p), "needs a single item")

    def test_a_loot_table_reads_short_names_as_its_own(self):
        p = project()
        p.add_loot_table(LootTable("chests/a", "chest", [LootPool(entries=[LootEntry("diamond"), LootEntry("gem")])]))
        only(found(p), "Did you mean 'minecraft:diamond'?")

    @pytest.mark.parametrize("version,item,known", [
        ("1.20.1", "grass", True), ("1.20.4", "grass", False), ("1.20.4", "short_grass", True),
        ("1.21.3", "resin_brick", False), ("1.21.4", "resin_brick", True),
        # Between two known versions, either name may be right
        ("1.20.2", "grass", True), ("1.20.2", "short_grass", True),
    ])
    def test_names_depend_on_the_version(self, version, item, known):
        assert (item in vanilla_names("item", version)) == known

    @pytest.mark.parametrize("version", ["1.20", "1.19.4", "27.1"])
    def test_an_unknown_version_has_no_names_to_check(self, version):
        assert not vanilla_names("item", version)


class TestTypes:
    """A project file can hold anything, and Python doesn't mind until something uses it."""

    @pytest.mark.parametrize("change,message", [
        (lambda p: setattr(p, "mc_version", None), "error: mc_version must be text, got None"),
        (lambda p: setattr(p, "blocks", None), "error: blocks must be a list, got None"),
        (lambda p: setattr(p, "blocks", [Item("gem")]), f"error: block 1: must be a Block, got {Item('gem')!r}"),
        (lambda p: p.recipes.append("x"), "error: recipe 1: must be one of ShapedRecipe, ShapelessRecipe, "
         "SmeltingRecipe, BlastingRecipe, SmokingRecipe, CampfireRecipe, StonecuttingRecipe, SmithingRecipe, BrewingRecipe, CustomRecipe, got 'x'"),
        (lambda p: setattr(p.blocks[0], "hardness", 10**400), f"error: block 'ore': hardness must be a number, got 1{'0' * 59}..."),
        (lambda p: setattr(p.blocks[0], "hardness", 10**9000), "error: block 'ore': hardness must be a number, got a huge number"),
        (lambda p: setattr(p.blocks[0], "hardness", 1e39), "error: block 'ore': hardness must be a number, got 1e+39"),
        (lambda p: p.authors.append(5), "error: author 1: must be text, got 5"),
        (lambda p: setattr(p.items[0], "max_stack_size", 1.5), "error: item 'gem': max_stack_size must be a whole number, got 1.5"),
        (lambda p: setattr(p.blocks[0], "hardness", "hard"), "error: block 'ore': hardness must be a number, got 'hard'"),
        (lambda p: setattr(p.blocks[0], "hardness", float("nan")), "error: block 'ore': hardness must be a number, got nan"),
        (lambda p: setattr(p.blocks[0], "luminance", True), "error: block 'ore': luminance must be a whole number, got True"),
        (lambda p: setattr(p.blocks[0], "drops", [BlockDrop("gem", 1, 1.5)]),
         "error: block 'ore': drops 1 count_max must be a whole number, got 1.5"),
        (lambda p: p.add_recipe(ShapelessRecipe("r", [DIRT], STICK, 1.5)), "error: recipe 'r': count must be a whole number, got 1.5"),
        (lambda p: p.add_recipe(ShapedRecipe("r", ["d"], {"d": 1}, STICK)), "error: recipe 'r': key 'd' must be text, got 1"),
        (lambda p: p.add_recipe(ShapedRecipe("r", ["d"], {1: DIRT}, STICK)), "error: recipe 'r': key must have text for every name, got 1"),
        (lambda p: p.add_entity(EntityType("e", attributes=[EntityAttribute("max_health", "lots")])),
         "error: entity 'e': attributes 1 value must be a number, got 'lots'"),
        (lambda p: p.add_biome(Biome("b", features=[PlacedFeature("f", placement=PlacementConfig(count=1.5))])),
         "error: biome 'b': features 1 placement count must be a whole number, got 1.5"),
        (lambda p: p.add_loot_table(LootTable("t", pools=[LootPool(condition_params={"match_tool": 1})])),
         "error: loot table 't': pools 1 condition_params 'match_tool' must be a set of names and values, got 1"),
        (lambda p: setattr(p, "config", ModConfig([ConfigSection("s", entries=[ConfigEntry("a", "int", None)])])),
         "error: config sections 1 entries 1 default must be true or false or a whole number or a number or text, got None"),
        (lambda p: setattr(p, "config", ModConfig([ConfigSection("s", entries=[ConfigEntry("a", "int", 1, min_value="x")])])),
         "error: config sections 1 entries 1 min_value must be a whole number or a number, got 'x'"),
        (lambda p: p.event_handlers.append(EventHandler("join", "x")), "error: event handler 1: event_type must be a EventType, got 'join'"),
    ])
    def test_wrong_types(self, change, message):
        p = project()
        change(p)
        assert [str(x) for x in validate(p)] == [message]


    @pytest.mark.parametrize("change,message", [
        (lambda p: setattr(p.recipes[0], "pattern", []), "error: recipe 'r': Pattern must have 1-3 rows, got 0"),
        (lambda p: setattr(p.items[0], "max_stack_size", 99), "error: item 'gem': Max stack size must be 1-64, got 99"),
        (lambda p: setattr(p.config.sections[0].entries[0], "value_type", "number"), "Invalid value_type: 'number'"),
        (lambda p: setattr(p, "mod_id", "../up"), "error: Invalid mod ID: '../up'"),
    ])
    def test_limits_hold_after_an_edit(self, change, message):
        p = project()
        p.add_recipe(ShapedRecipe("r", ["d"], {"d": DIRT}, STICK))
        p.config = ModConfig([ConfigSection("s", entries=[ConfigEntry("a", "int", 1)])])
        change(p)
        only([str(x) for x in validate(p)], message)


class TestVersion:
    @pytest.mark.parametrize("version,severity,message", [
        ("", ERROR, "is empty"), ("1/2", ERROR, "slashes"), ("beta", WARNING, "Forge and NeoForge won't load"),
        ("v1.0", WARNING, "Forge and NeoForge won't load"),
    ])
    def test_versions_that_cause_trouble(self, version, severity, message):
        p = project()
        p.version = version
        only(found(p, severity), message)


class TestIds:
    @pytest.mark.parametrize("bad", ["../../up", "a/../b", "./a", "/etc/thing", "a//b", "a/"])
    @pytest.mark.parametrize("add", [
        lambda p, i: p.add_recipe(ShapelessRecipe(i, [DIRT], STICK)), lambda p, i: p.add_loot_table(LootTable(i)),
        lambda p, i: p.add_biome(Biome("b", features=[PlacedFeature(i)])), lambda p, i: p.items[0].tags.append(f"demo:{i}"),
    ])
    def test_no_file_leaves_the_export(self, add, bad, tmp_path):
        p = project()
        add(p, bad)
        assert len(found(p)) == 1
        for loader in EXPORTERS:  # not even when forced
            with pytest.raises(ValueError, match="wrong folder"):
                export_project(p, loader, tmp_path)
        assert not list(tmp_path.iterdir())

    @pytest.mark.parametrize("bad", ["con", "aux/thing", "a/nul", "com1", "lpt9.x", "a./b"])
    def test_names_windows_refuses(self, bad):
        p = project()
        p.add_recipe(ShapelessRecipe(bad, [DIRT], STICK))
        p.items[0].tags.append(f"demo:{bad}")
        assert len(found(p)) == 2 and all("Windows" in m for m in found(p))

    @pytest.mark.parametrize("good", ["cone", "a/icon", "com", "com10", "auxiliary", "a.con"])
    def test_names_windows_allows(self, good):
        p = project()
        p.add_recipe(ShapelessRecipe(good, [DIRT], STICK))
        assert found(p) == []

    def test_a_mod_called_con(self):
        only(found(ModProject("con", "Con")), "a folder called 'con'")

    def test_a_recipe_the_export_does_not_know(self):
        class Homemade:
            recipe_id = "r"

            def recipe_type(self):
                return "homemade"

            def to_dict(self):
                return {}

        p = project()
        p.recipes.append(Homemade())
        only(found(p), "must be one of ShapedRecipe")

    def test_an_item_of_your_own_called_air(self):
        p = project()
        p.add_item(Item("air", tags=["demo:air"]))
        p.add_recipe(ShapelessRecipe("r", ["air", "#demo:air"], STICK))
        assert found(p) == []
        p.add_recipe(ShapelessRecipe("s", ["minecraft:air"], STICK))
        only(found(p), "nothing at all")

    def test_defined_twice(self):
        p = project()
        p.add_loot_table(LootTable("chests/a", "chest"))
        p.add_loot_table(LootTable("chests/a", "chest"))
        only(found(p), "more than once")

    def test_an_item_and_a_block_share_a_registry(self):
        p = project()
        p.add_item(Item("ore"))
        assert any("already has this ID" in m for m in found(p))

    @pytest.mark.parametrize("recipe_id", ["Bad", "has space", ""])
    def test_recipe_ids(self, recipe_id):
        p = project()
        p.add_recipe(SmeltingRecipe(recipe_id, DIRT, STICK))
        only(found(p), "the ID can only have")

    @pytest.mark.parametrize("add", [
        lambda p: p.items.extend([Item("a-b"), Item("a_b")]),
        lambda p: p.blocks.extend([Block("door"), Block("door_item")]),
        lambda p: p.blocks.append(Block("blocks")),
        lambda p: p.entities.extend([EntityType("a.b"), EntityType("a_b")]),
        lambda p: p.biomes.extend([Biome("a/b"), Biome("a_b", 0.1)]),
    ])
    def test_ids_that_make_the_same_java_name(self, add):
        p = project()
        add(p)
        only(found(p), "same Java name")

    @pytest.mark.parametrize("mod_id", ["class", "new", "minecraft", "forge"])
    def test_taken_mod_ids(self, mod_id):
        only(found(ModProject(mod_id, "X")), "already uses")

    def test_versions(self):
        only(found(ModProject("demo", "X", mc_version="1.19.2")), "It can be 1.20 to 1.21.4, 1.21.11 and 26.4.1")
        only(found(ModProject("demo", "X", mc_version="1.21.1"), WARNING), "only the data and resource packs")

    @pytest.mark.parametrize("version, fits", [("1.21.5", False), ("1.21.10", False), ("1.21.11", True), ("26.1", False), ("26.4.1", True)])
    def test_the_newest_ones(self, version, fits):
        assert (not found(ModProject("demo", "X", mc_version=version))) == fits


class TestBlocksAndItems:
    def test_drops(self):
        p = project()
        p.blocks[0].drops = [BlockDrop("gem", 3, 1), BlockDrop("nope")]
        only(found(p), "drop 'nope'")
        p.blocks[0].drops.pop()
        only(found(p, WARNING), "minimum of 3, above its maximum of 1")

    def test_drops_with_a_table(self):
        p = project()
        p.blocks[0].drops = [BlockDrop("gem")]
        p.add_loot_table(LootTable.block_self_drop("ore"))
        only(found(p, WARNING), "drops are ignored")

    @pytest.mark.parametrize("tag,message", [
        ("mineable/pickax", "Did you mean 'minecraft:mineable/pickaxe'?"), ("needs_iron_tool", "requires_tool is off"),
    ])
    def test_tags_that_do_nothing(self, tag, message):
        p = project()
        p.blocks[0].tags = [tag]
        only(found(p, WARNING), message)

    def test_tag_with_a_hash(self):
        p = project()
        p.items[0].tags = ["#c:gems"]
        only(found(p), "shouldn't start with #")

    @pytest.mark.parametrize("item", [
        Item("x", food=FoodProperties(-1)), Item("x", food=FoodProperties(eat_seconds=0)),
        Item("x_axe", tool=ToolProperties(durability=0)),
    ])
    def test_odd_numbers(self, item):
        p = project()
        p.add_item(item)
        assert len(found(p, WARNING)) == 1


class TestEntities:
    def problems(self, severity=ERROR, version="1.21.4", base=EntityBase.MONSTER, **fields):
        p = project(version)
        p.add_entity(EntityType("beast", base, **fields))
        return found(p, severity)

    @pytest.mark.parametrize("name,version,message", [
        ("max_helth", "1.21.4", "Did you mean 'max_health'?"), ("generic.armor", "1.21.4", "Did you mean 'armor'?"),
        ("scale", "1.20.4", "Minecraft 1.20.4 has no attribute"),
    ])
    def test_attributes(self, name, version, message):
        only(self.problems(version=version, attributes=[EntityAttribute(name, 1.0)]), message)

    def test_loot_table(self):
        only(self.problems(loot_table_id="chests/nope"), "isn't in this mod")
        assert self.problems(loot_table_id="minecraft:entities/zombie") == []

    @pytest.mark.parametrize("params,message", [
        ({"speed": "fast"}, "speed of the tempt goal must be a number"), ({"item": "carot"}, "Did you mean 'minecraft:carrot'?"),
    ])
    def test_goal_settings(self, params, message):
        only(self.problems(goals=[AIGoal(AIGoalType.TEMPT, 1, params)]), message)

    def test_unknown_goal_setting(self):
        only(self.problems(WARNING, goals=[AIGoal(AIGoalType.PANIC, 1, {"sped": 2})]), "doesn't know 'sped'. It reads speed")

    def test_ranged_attack_interval_is_a_whole_number(self):
        goals = [AIGoal(AIGoalType.RANGED_ATTACK, 1, {"interval": 1.5}), AIGoal(AIGoalType.HURT_BY_TARGET, 2)]
        only(self.problems(goals=goals), "whole number")

    def test_goal_that_does_not_fit(self):
        only(self.problems(WARNING, goals=[AIGoal(AIGoalType.BREED, 1)]), "a monster can't use these goals")

    def test_attacker_without_a_target(self):
        attack = AIGoal(AIGoalType.MELEE_ATTACK, 1)
        only(self.problems(WARNING, goals=[attack]), "never picks a target")
        assert self.problems(WARNING, goals=[attack, AIGoal(AIGoalType.HURT_BY_TARGET, 1)]) == []

    @pytest.mark.parametrize("rules,message", [
        (SpawnRules(min_group=4, max_group=2), "above its maximum"), (SpawnRules(min_group=0), "at least 1 mob"),
        (SpawnRules(weight=-1), "can't be negative"), (SpawnRules(biomes=["minecraft:planes"]), "Did you mean 'minecraft:plains'?"),
        (SpawnRules(biomes=["#minecraft:is_forrest"]), "Did you mean 'minecraft:is_forest'?"),
    ])
    def test_spawn_rules(self, rules, message):
        only(self.problems(spawn_rules=rules), message)

    @pytest.mark.parametrize("base,rules,message", [
        (EntityBase.LIVING_ENTITY, SpawnRules(), "never spawns naturally"),
        (EntityBase.MONSTER, SpawnRules(MobCategory.MISC), "misc category never spawns"),
        (EntityBase.MONSTER, SpawnRules(weight=0), "never spawns"),
    ])
    def test_spawn_rules_that_do_nothing(self, base, rules, message):
        only(self.problems(WARNING, base=base, spawn_rules=rules), message)


class TestWorldgen:
    def biomes(self, *biomes, severity=ERROR):
        p = project()
        p.biomes = list(biomes)
        return found(p, severity)

    def test_colors(self):
        only(self.biomes(Biome("b", sky_color="blue")), "Colors look like #78A7FF")
        only(self.biomes(Biome("b", fog_color="")), "Colors look like #78A7FF")

    def test_climate(self):
        only(self.biomes(Biome("a"), Biome("b"), severity=WARNING), "same climate as biome 'a'")
        only(self.biomes(Biome("a", erosion=5), severity=WARNING), "outside -2 to 2")

    @pytest.mark.parametrize("feature,message", [
        (PlacedFeature("f", block="minecraft:iron_oar"), "Did you mean 'minecraft:iron_ore'?"),
        (PlacedFeature("f", block=STICK), "isn't a block"), (PlacedFeature("Bad"), "the ID can only have"),
        (PlacedFeature("f", placement=PlacementConfig(count=300)), "0 to 256"),
        (PlacedFeature("f", placement=PlacementConfig(rarity=0)), "at least 1"),
        (PlacedFeature("f", placement=PlacementConfig(height_max=5000)), "outside what Minecraft allows"),
    ])
    def test_features(self, feature, message):
        only(self.biomes(Biome("a", features=[feature])), message)

    @pytest.mark.parametrize("cost,ok", [
        ({"energy_budget": 1, "charge": 0.5}, True), ({"energy_budget": 1}, False), ({"energy_budget": 1, "charge": "x"}, False),
    ])
    def test_spawn_costs(self, cost, ok):
        assert (self.biomes(Biome("a", spawn_costs={"minecraft:cow": cost})) == []) == ok

    def test_two_spawn_costs_for_one_mob(self):
        cost = {"energy_budget": 1, "charge": 0.5}
        only(self.biomes(Biome("a", spawn_costs={"cow": cost, "minecraft:cow": cost})), "two spawn costs for 'minecraft:cow'")
        p = project()
        p.add_entity(EntityType("beast"))
        p.add_biome(Biome("a", spawn_costs={"beast": cost, "demo:beast": cost}))
        only(found(p), "two spawn costs for 'demo:beast'")

    def test_shared_features_must_agree(self):
        same = Biome("a", features=[PlacedFeature("f")]), Biome("b", 0.1, features=[PlacedFeature("f")])
        assert self.biomes(*same) == []
        only(self.biomes(same[0], Biome("b", 0.1, features=[PlacedFeature("f", size=3)])), "define it differently")

    def test_upside_down_height(self):
        feature = PlacedFeature("f", placement=PlacementConfig(height_min=50, height_max=10))
        only(self.biomes(Biome("a", features=[feature]), severity=WARNING), "puts all of them at 50")


class TestRecipes:
    def recipes(self, *recipes, severity=ERROR, version="1.21.4"):
        p = project(version)
        p.recipes = list(recipes)
        return found(p, severity)

    @pytest.mark.parametrize("pattern,key,message", [
        (["AB"], {"A": DIRT}, "the key doesn't say what it is"), (["A"], {"A": DIRT, "B": STICK}, "never uses it"),
        (["AA", "A"], {"A": DIRT}, "same width"), (["  "], {}, "crashes the server"),
        (["A"], {"A": DIRT, "BB": STICK}, "single character"),
    ])
    def test_patterns(self, pattern, key, message):
        only(self.recipes(ShapedRecipe("r", pattern, key, STICK)), message)

    @pytest.mark.parametrize("result,count", [(STICK, 0), (STICK, 65), ("gem", 17), ("demo:gem_axe", 2)])
    def test_counts(self, result, count):
        only(self.recipes(ShapelessRecipe("r", [DIRT], result, count)), f"makes {count} of")

    def test_older_versions_accept_too_big_a_stack(self):
        only(self.recipes(ShapelessRecipe("r", [DIRT], STICK, 65), severity=WARNING, version="1.20.4"), "makes 65 of")

    def test_smithing_checks_every_slot(self):
        assert len(self.recipes(SmithingRecipe("r", "demo:a1", "demo:b1", "demo:c1", "demo:d1"))) == 4

    @pytest.mark.parametrize("a,b", [
        (ShapedRecipe("a", ["GS"], {"G": "gem", "S": STICK}, DIRT), ShapedRecipe("b", ["   ", " SX"], {"S": "stick", "X": "demo:gem"}, "gem")),
        (ShapelessRecipe("a", ["gem", DIRT], STICK), ShapelessRecipe("b", ["dirt", "demo:gem"], DIRT)),
        (SmeltingRecipe("a", "#gems", STICK), SmeltingRecipe("b", "#demo:gems", DIRT)),
        (SmeltingRecipe("a", "gem", STICK), SmeltingRecipe("b", "demo:gem", DIRT)),
        (StonecuttingRecipe("a", "gem", STICK), StonecuttingRecipe("b", "gem", "stick")),
    ])
    def test_recipes_in_each_others_way(self, a, b):
        only(self.recipes(a, b, severity=WARNING), "same ingredients as recipe 'a'")

    @pytest.mark.parametrize("a,b", [
        (ShapedRecipe("a", ["G", "S"], {"G": "gem", "S": STICK}, DIRT), ShapedRecipe("b", ["S", "G"], {"G": "gem", "S": STICK}, DIRT)),
        (ShapelessRecipe("a", ["gem"], STICK), ShapelessRecipe("b", ["gem", "gem"], STICK)),
        (StonecuttingRecipe("a", "gem", STICK), StonecuttingRecipe("b", "gem", DIRT)),
    ])
    def test_recipes_that_only_look_alike(self, a, b):
        assert self.recipes(a, b, severity=WARNING) == []


class TestLootTables:
    def table(self, *entries, severity=ERROR, kind="block", table_id="chests/a", **pool):
        p = project()
        p.add_loot_table(LootTable(table_id, kind, [LootPool(entries=list(entries), **pool)]))
        return found(p, severity)

    @pytest.mark.parametrize("entry,kind,message", [
        (LootEntry("gem", weight=0), "block", "never picked"), (LootEntry("gem", count_min=5), "block", "above its maximum"),
        (LootEntry("gem"), "chests", "isn't a type"),
        (LootEntry("gem", conditions=[LootCondition.SILK_TOUCH]), "chest", "a chest table has no tool"),
        (LootEntry("gem", conditions=[LootCondition.KILLED_BY_PLAYER]), "block", "a block table has no kill"),
        (LootEntry("gem", conditions=[LootCondition.MATCH_TOOL]), "block", "any tool matches"),
        (LootEntry("gem", condition_params={"random_chance": {"chance": 0.1}}), "block", "doesn't have that condition"),
        (LootEntry("gem", conditions=[LootCondition.RANDOM_CHANCE], condition_params={"random_chance": {"chance": 30}}),
         "block", "0 (never) to 1 (always)"),
    ])
    def test_things_that_do_nothing_useful(self, entry, kind, message):
        only(self.table(entry, kind=kind, severity=WARNING), message)

    @pytest.mark.parametrize("version,kind,ok", [
        ("1.20.4", "shearing", False), ("1.20.5", "shearing", True), ("1.20.6", "enchanted_item", False), ("1.21", "enchanted_item", True),
    ])
    def test_types_that_came_later(self, version, kind, ok):
        p = project(version)
        p.add_loot_table(LootTable("a", kind, [LootPool(entries=[LootEntry("gem")])]))
        assert any("isn't a type" in m for m in found(p, WARNING)) != ok

    def test_amounts_that_give_nothing(self):
        only(self.table(LootEntry("gem"), rolls_min=-1, rolls_max=-1, severity=WARNING), "the roll count of pool 1 is never above -1")
        only(self.table(LootEntry("gem", count_min=0, count_max=0), severity=WARNING), "gives nothing")
        assert self.table(LootEntry("gem"), rolls_min=0, rolls_max=0, bonus_rolls=1.0, severity=WARNING) == []

    def test_empty_pool_and_unused_table(self):
        only(self.table(severity=WARNING), "is empty")
        only(self.table(LootEntry("gem"), table_id="blocks/nope", severity=WARNING), "nothing uses it")

    @pytest.mark.parametrize("items,ok", [
        ("minecraft:shears", True), ("#minecraft:axes", True), (["#minecraft:axes"], True), (["gem_axe", "shears"], True),
        (["minecraft:shear"], False), (["#minecraft:axes", "minecraft:shears"], False),
        (5, False), ([5], False), (None, False), (0, False),
    ])
    def test_tools(self, items, ok):
        entry = LootEntry("gem", conditions=[LootCondition.MATCH_TOOL], condition_params={"match_tool": {"items": items}})
        assert (self.table(entry) == []) == ok


class TestAdvancements:
    def advancements(self, *advancements):
        p = project()
        p.advancements = list(advancements)
        return found(p)

    def make(self, name="a", icon="gem", trigger=TICK, criteria=("x",), **fields):
        display = AdvancementDisplay(icon, "T", "D")
        return Advancement(name, display, criteria=[AdvancementCriterion(c, trigger) for c in criteria], **fields)

    @pytest.mark.parametrize("fields,message", [
        ({"icon": "minecraft:bow1"}, "icon"), ({"trigger": "minecraft:tik"}, "Did you mean 'minecraft:tick'?"),
        ({"trigger": "demo:tick"}, "'demo:tick' isn't a trigger in this mod. Did you mean 'minecraft:tick'?"),
        ({"parent": "nope"}, "parent 'nope' isn't an advancement in this mod"),
        ({"parent": "minecraft:story/rot"}, "Did you mean 'minecraft:story/root'?"), ({"parent": "demo:a"}, "its own ancestor"),
        ({"criteria": ("x", "x")}, "more than one criterion"), ({"requirements": [["x"], ["y"]]}, "no criterion with that name"),
        ({"criteria": ("x", "y"), "requirements": [["x"]]}, "missing from the requirements"),
        ({"criteria": (), "requirements": []}, "Leave the requirements out"),
    ])
    def test_mistakes(self, fields, message):
        only(self.advancements(self.make(**fields)), message)

    def test_a_loop_is_reported_for_those_in_it(self):
        loop = self.make("a", parent="b"), self.make("b", parent="demo:a"), self.make("c", parent="a")
        assert len(self.advancements(*loop)) == 2

    def test_parents_that_work(self):
        assert self.advancements(self.make(), self.make("b", parent="a"), self.make("c", parent="minecraft:story/root"),
                                 self.make("d", parent="other:thing")) == []


class TestEventsAndConfig:
    @pytest.mark.parametrize("names", [["class"], ["on join"], ["1st"], ["twice", "twice"]])
    def test_handler_names(self, names):
        p = project()
        p.event_handlers = [EventHandler(EventType.PLAYER_JOIN, n) for n in names]
        assert len(found(p)) == 1

    @pytest.mark.parametrize("entries,message", [
        ([("a", "int", 1.5)], "whole number"), ([("a", "bool", 1)], "must be a bool"), ([("a", "string", 1)], "must be a string"),
        ([("a", "int", 2**31)], "whole number"), ([("a", "int", 5, "", 10, 20)], "outside its own minimum"),
        ([("a", "float", 5, "", 9, 1)], "above the maximum"), ([("a-b", "int", 1), ("a_b", "int", 1)], "same Java name"),
        ([("a", "int", 1), ("a", "int", 1)], "more than once"),
    ])
    def test_entries(self, entries, message):
        p = project()
        p.config = ModConfig([ConfigSection("main", entries=[ConfigEntry(*e) for e in entries])])
        only(found(p), message)

    @pytest.mark.parametrize("loader", ["fabric", "forge"])
    @pytest.mark.parametrize("key,constant", [("_", "MAIN__"), ("spec", "MAIN_SPEC"), ("config_path", "MAIN_CONFIG_PATH")])
    def test_names_the_export_uses_itself(self, loader, key, constant):
        p = project()
        p.config = ModConfig([ConfigSection("main", entries=[ConfigEntry(key, "int", 1)])])
        assert validate(p) == []
        assert f" {constant}" in generate_config_class(p.config, "com.demo", "Demo", "demo", loader)

    def test_limits_that_do_nothing(self):
        p = project()
        p.config = ModConfig([ConfigSection("main", entries=[ConfigEntry("a", "bool", True, min_value=0)])])
        only(found(p, WARNING), "ignored")


class TestCli:
    def run(self, monkeypatch, *args) -> int:
        monkeypatch.setattr(sys, "argv", ["mcstudio", *map(str, args)])
        try:
            cli.main()
        except SystemExit as stop:
            if isinstance(stop.code, str):
                print(stop.code, file=sys.stderr)
            return 1 if stop.code else 0
        return 0

    @pytest.fixture
    def broken(self, tmp_path):
        p = project()
        p.add_recipe(ShapelessRecipe("r", ["dimond"], STICK))
        return p.save(tmp_path / "demo.json")

    def test_validate(self, monkeypatch, capsys, tmp_path, broken):
        assert self.run(monkeypatch, "validate", project().save(tmp_path / "good.json")) == 0
        assert "Demo: no problems found" in capsys.readouterr().out
        assert self.run(monkeypatch, "validate", broken) == 1
        out = capsys.readouterr().out
        assert "error: recipe 'r': ingredient 'dimond'" in out and "Demo: 1 error\n" in out

    @pytest.mark.parametrize("text", ["{", '{"name": "x"}', '{"mod_id": "BAD", "name": "x"}', "[]", '{"mod_id": "x", "name": "x", "blocks": [5]}'])
    def test_a_file_it_cannot_read(self, monkeypatch, capsys, tmp_path, text):
        (tmp_path / "x.json").write_text(text)
        assert self.run(monkeypatch, "validate", tmp_path / "x.json") == 1
        assert "can't read" in capsys.readouterr().err

    @pytest.mark.parametrize("loader", sorted(EXPORTERS))
    def test_export_stops_at_errors_unless_forced(self, monkeypatch, capsys, tmp_path, broken, loader):
        out = tmp_path / "out"
        assert self.run(monkeypatch, "export", broken, loader, "-o", out) == 1
        assert "--force" in capsys.readouterr().err and not out.exists()
        assert self.run(monkeypatch, "export", broken, loader, "-o", out, "--force") == 0
        assert out.exists()

    def test_forcing_something_impossible_is_a_message(self, monkeypatch, capsys, tmp_path):
        p = project()
        p.add_entity(EntityType("beast", goals=[AIGoal(AIGoalType.PANIC, 1, {"speed": "fast"})]))
        path = p.save(tmp_path / "demo.json")
        assert self.run(monkeypatch, "export", path, "fabric", "-o", tmp_path, "--force") == 1
        assert "mcstudio: can't multiply" in capsys.readouterr().err
