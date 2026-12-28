"""The loot table editor, and the loot features it brought along."""

import json
import random

import pytest

from mcstudio.codegen.compat import McVersion
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.model import Biome, Item, ModProject
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.validate import validate
from mcstudio.visual import EditSession, LootTableEditor


@pytest.fixture
def session():
    project = ModProject("gems", "Gems")
    project.add_item(Item("ruby"))
    project.add_item(Item("opal"))
    return EditSession(project)


@pytest.fixture
def editor(session):
    """A pool with ruby three times out of four, and opal."""
    editor = LootTableEditor.create(session, "chests/ruins", "chest")
    editor.add_pool()
    editor.add_entry(0, "ruby", weight=3)
    editor.add_entry(0, "opal")
    return editor


def names(editor, pool=0):
    return [e.item_id for e in editor.pool(pool).entries]


class TestTree:
    def test_making_a_table(self, session, editor):
        assert editor.table.table_type == "chest" and editor.problems() == []
        assert session.undo_label == "Add opal in chests/ruins"
        for _ in range(4):
            session.undo()
        assert session.project.loot_tables == []
        with pytest.raises(ValueError, match="no loot table"):
            editor.table
        while session.redo():
            pass
        assert names(editor) == ["ruby", "opal"]

    def test_names_are_taken_once(self, session, editor):
        with pytest.raises(ValueError, match="already has"):
            LootTableEditor.create(session, "chests/ruins")
        with pytest.raises(ValueError, match="no loot table"):
            LootTableEditor(session, "chests/ruin")

    def test_pools(self, editor):
        assert editor.add_pool((2, 4), 1.5) == 1
        assert editor.copy_pool(0) == 1
        editor.set_count(1, 0, 9)
        assert editor.entry(0, 0).count_max == 1 and len(editor.table.pools) == 3
        editor.remove_pool(0)
        assert editor.entry(0, 0).count_max == 9
        editor.set_rolls(1, 5)
        assert (editor.pool(1).rolls_min, editor.pool(1).rolls_max, editor.pool(1).bonus_rolls) == (5, 5, 1.5)

    def test_dragging_entries(self, session, editor):
        editor.add_entry(0, "minecraft:stick")
        editor.move_entry(0, 0, 0)
        assert names(editor) == ["opal", "minecraft:stick", "ruby"]
        editor.move_entry(0, 2, 0, 0)
        assert names(editor) == ["ruby", "opal", "minecraft:stick"]
        editor.add_pool()
        editor.move_entry(0, 1, 1, 0)
        assert (names(editor), names(editor, 1)) == (["ruby", "minecraft:stick"], ["opal"])
        with pytest.raises(ValueError, match="places 0 to 1"):
            editor.move_entry(0, 0, 0, 2)
        editor.remove_entry(0, 0)
        assert session.undo_label == "Remove ruby in chests/ruins"

    @pytest.mark.parametrize("action", [
        lambda e: e.pool(1), lambda e: e.pool(-1), lambda e: e.entry(0, 2), lambda e: e.remove_pool(True),
        lambda e: e.add_entry(3, "ruby"), lambda e: e.set_rolls(0, (3, 1)), lambda e: e.set_count(0, 0, -1),
        lambda e: e.set_weight(0, 0, 0), lambda e: e.add_entry(0), lambda e: e.add_entry(0, "x", kind="bag"),
        lambda e: e.set_function("set_count", pool=0, entry=0), lambda e: e.set_condition("maybe", pool=0),
    ])
    def test_mistakes_change_nothing(self, session, editor, action):
        before = session.project.to_dict()
        with pytest.raises(ValueError):
            action(editor)
        assert session.project.to_dict() == before and session.undo_label == "Add opal in chests/ruins"


class TestChances:
    def test_showing_them(self, editor):
        assert editor.chances(0) == [0.75, 0.25]
        editor.entry(0, 0).weight = editor.entry(0, 1).weight = 0
        assert editor.chances(0) == [0, 0]

    def test_the_others_keep_their_proportions(self, editor):
        editor.add_entry(0, kind="empty")
        assert editor.set_chance(0, 2, 0.6) == pytest.approx(0.6, rel=0.01)
        assert editor.chances(0) == pytest.approx([0.3, 0.1, 0.6], rel=0.02)
        assert [e.weight for e in editor.table.pools[0].entries] == [3, 1, 6]

    def test_any_mix_of_chances(self, editor):
        rng = random.Random(4)
        for _ in range(4):
            editor.add_entry(0, "ruby")
        for _ in range(200):
            entry, chance = rng.randrange(6), rng.uniform(0.02, 0.9)
            assert editor.set_chance(0, entry, chance) == pytest.approx(chance, rel=0.05, abs=0.005)
            assert all(e.weight >= 1 for e in editor.pool(0).entries) and sum(editor.chances(0)) == pytest.approx(1)

    def test_dragging_a_slider_is_one_step(self, session, editor):
        for percent in range(75, 20, -5):
            editor.set_chance(0, 0, percent / 100, drag="slider")
        session.undo()
        assert editor.chances(0) == [0.75, 0.25] and session.undo_label == "Add opal in chests/ruins"

    def test_impossible_chances(self, editor):
        for chance in (0, 1, 1.2):
            with pytest.raises(ValueError, match="between 0 and 1"):
                editor.set_chance(0, 0, chance)
        editor.remove_entry(0, 0)
        with pytest.raises(ValueError, match="empty entry"):
            editor.set_chance(0, 0, 0.5)


class TestAverages:
    def test_counts_rolls_and_luck(self, editor):
        editor.set_rolls(0, (1, 3), 2.0)
        editor.set_count(0, 1, (2, 4))
        assert editor.average_drops() == {"ruby": 1.5, "opal": 1.5}
        assert editor.average_drops(luck=1) == {"ruby": 3, "opal": 3}

    def test_tiny_chances(self, editor):
        for chance in (0.002, 0.0001, 0.0000003):
            assert editor.set_chance(0, 0, chance) == pytest.approx(chance, rel=0.01)
        assert sum(e.weight for e in editor.pool(0).entries) < 2**31
        before = [e.weight for e in editor.pool(0).entries]
        with pytest.raises(ValueError, match="1 in 10,000,000"):
            editor.set_chance(0, 0, 1e-9)
        assert [e.weight for e in editor.pool(0).entries] == before

    def test_random_chance(self, editor):
        editor.set_condition("random_chance", pool=0, chance=0.5)
        assert editor.average_drops() == {"ruby": 0.375, "opal": 0.125}
        # When the ruby's own chance fails, the opal is the only one left to pick
        editor.set_condition("random_chance", pool=0, entry=0, chance=0.5)
        assert editor.average_drops() == pytest.approx({"ruby": 0.5 * 0.375, "opal": 0.5 * (0.5 * 0.25 + 0.5)})

    def test_tables_in_tables(self, session, editor):
        other = LootTableEditor.create(session, "bonus", "chest")
        other.add_pool(2)
        other.add_entry(0, "ruby")
        other.add_entry(0, "bonus", kind="table")
        editor.add_pool()
        editor.add_entry(1, "gems:bonus", kind="table")
        editor.add_entry(1, "minecraft:planks", kind="tag")
        editor.add_entry(1, "minecraft:chests/igloo_chest", kind="table")
        editor.add_entry(1, kind="empty")
        assert editor.average_drops() == {
            "ruby": 0.75 + 0.25, "opal": 0.25, "bonus": 0.25, "#minecraft:planks": 0.25, "minecraft:chests/igloo_chest": 0.25,
        }

    def test_many_random_chances(self, editor):
        for _ in range(14):
            editor.add_entry(0, "ruby")
        for i in range(16):
            editor.set_condition("random_chance", pool=0, entry=i, chance=0.9)
        assert sum(editor.average_drops().values()) == pytest.approx(1)


class TestSettings:
    def test_conditions(self, session, editor):
        editor.set_condition("random_chance", pool=0, entry=0, chance=0.2, drag="chance")
        editor.set_condition("random_chance", pool=0, entry=0, chance=0.3, drag="chance")
        assert editor.entry(0, 0).conditions == [LootCondition.RANDOM_CHANCE]
        assert editor.entry(0, 0).condition_params == {"random_chance": {"chance": 0.3}}
        session.undo()
        assert editor.entry(0, 0).conditions == []
        session.redo()
        editor.set_condition(LootCondition.RANDOM_CHANCE, False, pool=0, entry=0)
        assert editor.entry(0, 0).conditions == [] and editor.entry(0, 0).condition_params == {}

    def test_functions(self, editor):
        editor.set_function("set_nbt", pool=0, entry=0, nbt="{Shiny:1b}")
        editor.set_function("furnace_smelt", pool=0, entry=0)
        assert [f.value for f in editor.entry(0, 0).functions] == ["set_nbt", "furnace_smelt"]
        editor.set_function("set_nbt", False, pool=0, entry=0)
        assert editor.entry(0, 0).function_params == {}


def to_json(entry, version="1.21.4", pool_conditions=()):
    pool = LootPool(entries=[entry], conditions=list(pool_conditions))
    table = LootTable("t", "entity", [pool])
    return EXPORTERS["datapack"]()._loot_table_to_json(table, "gems", McVersion(version))["pools"][0]["entries"][0]


class TestNewLoot:
    def test_save_files(self):
        entry = LootEntry("a", entry_type=LootEntryType.TAG, functions=[LootFunction.SET_NBT], function_params={"set_nbt": {"nbt": "{}"}})
        assert LootEntry.from_dict(json.loads(json.dumps(entry.to_dict()))) == entry
        assert "entry_type" not in LootEntry("a").to_dict() and "function_params" not in LootEntry("a").to_dict()
        assert LootEntry.from_dict({"entry_type": "empty"}).entry_type == LootEntryType.EMPTY
        with pytest.raises(KeyError):
            LootEntry.from_dict({"weight": 2})

    def test_kinds_of_entries(self):
        table = LootEntry("minecraft:chests/igloo_chest", entry_type=LootEntryType.TABLE)
        assert to_json(table) == {"type": "minecraft:loot_table", "value": "minecraft:chests/igloo_chest"}
        assert to_json(table, "1.20.4") == {"type": "minecraft:loot_table", "name": "minecraft:chests/igloo_chest"}
        assert to_json(LootEntry("", 5, entry_type=LootEntryType.EMPTY)) == {"type": "minecraft:empty", "weight": 5}

    def test_a_tag_gets_its_own_table(self, session, editor, tmp_path):
        """Minecraft ignores the count of a tag entry and multiplies its weight, so it goes through another table."""
        editor.add_entry(0, "#minecraft:planks", 3, 2, kind="tag")
        out = export_project(session.project, "datapack", tmp_path)
        folder = next(out.rglob("loot_table"))
        entry = json.loads((folder / "chests/ruins.json").read_text())["pools"][0]["entries"][2]
        assert entry["value"] == "gems:any_of/minecraft/planks" and entry["weight"] == 2
        assert entry["functions"][0]["count"] == {"type": "minecraft:uniform", "min": 3, "max": 3}
        helper = json.loads((folder / "any_of/minecraft/planks.json").read_text())
        assert helper["pools"][0]["entries"] == [{"type": "minecraft:tag", "name": "minecraft:planks", "expand": True}]

    def test_a_table_with_the_name_of_a_tags_table(self, session, editor, tmp_path):
        """The mod's own table keeps its file."""
        editor.add_entry(0, "#minecraft:planks", kind="tag")
        own = LootTableEditor.create(session, "any_of/minecraft/planks")
        own.add_entry(own.add_pool(), "minecraft:diamond")
        folder = next(export_project(session.project, "datapack", tmp_path).rglob("loot_table"))
        own = json.loads((folder / "any_of/minecraft/planks.json").read_text())
        assert own["pools"][0]["entries"] == [{"type": "minecraft:item", "name": "minecraft:diamond"}]
        entry = json.loads((folder / "chests/ruins.json").read_text())["pools"][0]["entries"][2]
        assert entry["value"] == "gems:any_of_/minecraft/planks"
        assert (folder / "any_of_/minecraft/planks.json").exists()

    def test_nbt(self):
        entry = LootEntry("a", functions=[LootFunction.SET_NBT], function_params={"set_nbt": {"nbt": "{A:1}"}})
        assert to_json(entry)["functions"] == [{"function": "minecraft:set_custom_data", "tag": "{A:1}"}]
        assert to_json(entry, "1.20.4")["functions"] == [{"function": "minecraft:set_nbt", "tag": "{A:1}"}]

    def test_biomes(self, session, editor, tmp_path):
        session.project.add_biome(Biome("caves"))

        def export(version, *biomes):
            session.project.mc_version = version
            editor.set_condition("biome", pool=0, biomes=list(biomes))
            out = export_project(session.project, "datapack", tmp_path / f"{version}{len(biomes)}")
            return json.loads(next(out.rglob("ruins.json")).read_text())["pools"][0]["conditions"][0]

        def check(key, value):
            return {"condition": "minecraft:location_check", "predicate": {key: value}}

        assert export("1.21.4", "caves", "plains") == check("biomes", ["gems:caves", "minecraft:plains"])
        assert export("1.21.4", "#is_forest") == check("biomes", "#minecraft:is_forest")
        assert export("1.20.4", "caves") == check("biome", "gems:caves")
        assert export("1.20.4", "caves", "plains") == {
            "condition": "minecraft:any_of", "terms": [check("biome", "gems:caves"), check("biome", "minecraft:plains")],
        }

    def test_looting_chance(self):
        entry = LootEntry("a", conditions=[LootCondition.RANDOM_CHANCE_WITH_LOOTING],
                          condition_params={"random_chance_with_looting": {"chance": 0.1, "looting_multiplier": 0.05}})
        assert to_json(entry, "1.20.4")["conditions"] == [
            {"condition": "minecraft:random_chance_with_looting", "chance": 0.1, "looting_multiplier": 0.05}]
        new = to_json(entry)["conditions"][0]
        assert new["unenchanted_chance"] == 0.1 and new["enchanted_chance"]["base"] == pytest.approx(0.15)


class TestValidation:
    def problems(self, session, entry, conditions=()):
        session.project.loot_tables = [LootTable("t", "chest", [LootPool(entries=[entry], conditions=list(conditions))])]
        return [p.message for p in validate(session.project) if p.where == "loot table 't'"]

    @pytest.mark.parametrize("entry, message", [
        (LootEntry("minecraft:plank", entry_type=LootEntryType.TAG), "minecraft:planks"),
        (LootEntry("u", entry_type=LootEntryType.TABLE), "isn't in this mod"),
        (LootEntry("Bad One", entry_type=LootEntryType.TABLE), "isn't a valid ID"),
        (LootEntry("t", entry_type=LootEntryType.TABLE), "never ends"),
        (LootEntry("", 0, entry_type=LootEntryType.EMPTY), "an empty entry has weight 0"),
        (LootEntry("ruby", function_params={"set_nbt": {}}), "doesn't have that function"),
        (LootEntry("ruby", functions=[LootFunction.SET_NBT], function_params={"set_nbt": {"nbt": "A:1"}}), "must be text like"),
        (LootEntry("ruby", functions=[LootFunction.EXPLORATION_MAP]), "only minecraft:map"),
        (LootEntry("minecraft:map", functions=[LootFunction.EXPLORATION_MAP],
                   function_params={"exploration_map": {"zoom": 9}}), "0 to 4"),
        (LootEntry("ruby", functions=[LootFunction.LOOTING_ENCHANT],
                   function_params={"looting_enchant": {"min": 5}}), "above its max"),
        (LootEntry("ruby", conditions=[LootCondition.BIOME]), "works everywhere"),
        (LootEntry("ruby", conditions=[LootCondition.BIOME], condition_params={"biome": {"biomes": ["planes"]}}), "plains"),
        (LootEntry("ruby", conditions=[LootCondition.RANDOM_CHANCE_WITH_LOOTING]), "no kill"),
    ])
    def test_problems(self, session, entry, message):
        found = self.problems(session, entry)
        assert len(found) == 1 and message in found[0], found

    def test_going_round_in_circles(self, session):
        def table(name, uses):
            return LootTable(name, "chest", [LootPool(entries=[LootEntry(uses, entry_type=LootEntryType.TABLE)])])

        session.project.loot_tables = [table("a", "gems:b"), table("b", "c"), table("c", "a"), table("d", "a")]
        assert [p.where[-3:] for p in validate(session.project) if "never ends" in p.message] == ["'a'", "'b'", "'c'"]
