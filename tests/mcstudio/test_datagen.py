"""The Java data generation. ``build_exports.py --data`` runs it for real and compares the files."""

import re

import pytest

from full_project import make_full_project
from mcstudio.codegen.datagen import builder_recipes, builder_tables
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.export.java_mod import JavaModExporter
from mcstudio.model import Block, Item, ModProject, ShapedRecipe, ShapelessRecipe
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable

TARGETS = [(n, v) for n, e in sorted(EXPORTERS.items()) if issubclass(e, JavaModExporter) for v in e.versions]


@pytest.fixture(scope="module")
def exports(tmp_path_factory):
    out = tmp_path_factory.mktemp("datagen")
    return {(n, v): export_project(make_full_project(v), n, out / v) for n, v in TARGETS}


@pytest.mark.parametrize("target", TARGETS)
def test_every_export_can_generate_its_data(exports, target):
    root = exports[target]
    code = {p.name: p.read_text() for p in root.rglob("*.java") if "Provider" in p.name or "DataGenerator" in p.name}
    project = make_full_project(target[1])
    recipes = builder_recipes(project)
    assert code["FullmodRecipeProvider.java"].count(".save(output") == len(recipes) > 3
    assert "extends LootTableProvider" in code["FullmodLootTableProvider.java"]
    for name, text in code.items():
        bare = re.sub(r"'(?:\\.|[^'])'|\"(?:\\.|[^\"\\])*\"", "", text)
        assert all(bare.count(a) == bare.count(b) for a, b in ("{}", "()")), name
    gradle = "\n".join(p.read_text() for p in root.rglob("build.gradle"))
    assert gradle.count("tasks.register('generateData', Copy)") == 1
    everything = "\n".join(p.read_text() for p in [*root.rglob("*.java"), *root.rglob("*.mod.json")])
    assert "FullmodDataGenerator::gather" in everything or '"fabric-datagen"' in everything
    assert ("closer.start();" in everything) == (target[0] == "architectury")  # without it, Java never ends there


@pytest.mark.parametrize("target", TARGETS)
def test_a_mod_without_recipes_and_loot_has_no_generator(tmp_path, target):
    root = export_project(ModProject("tiny", "Tiny", mc_version=target[1]), target[0], tmp_path)
    assert not list(root.rglob("datagen")) and "generateData" not in "".join(p.read_text() for p in root.rglob("build.gradle"))


def test_what_stays_json():
    project = ModProject("a_mod", "A")
    project.add_item(Item("gem"))
    project.add_recipe(ShapedRecipe("fine", ["##", " #"], {"#": "gem"}, "gem"))
    project.add_recipe(ShapedRecipe("unused", ["##"], {"#": "gem", "x": "gem"}, "gem"))
    project.add_recipe(ShapedRecipe("one", ["#"], {"#": "gem"}, "gem"))
    project.add_recipe(ShapelessRecipe("charged", ["gem"], "gem", result_nbt="{Charge:5}"))
    assert [r.recipe_id for r in builder_recipes(project)] == ["fine"]


def test_tables_that_lead_to_json_stay_json_too():
    def table(name, *entries, kind="chest"):
        return LootTable(name, kind, [LootPool(entries=list(entries))])

    def link(name):
        return LootEntry(name, entry_type=LootEntryType.TABLE)

    tables = [
        table("a", link("b")), table("b", link("c")), table("c", link("minecraft:chests/igloo_chest")), table("d", link("a_mod:e")), table("e", LootEntry("gem")),
        table("wrong", LootEntry("gem", conditions=[LootCondition.SILK_TOUCH])), table("right", LootEntry("gem", conditions=[LootCondition.SILK_TOUCH]), kind="block"),
        table("mob", LootEntry("gem", functions=[LootFunction.LOOTING_ENCHANT]), kind="entity"),
        table("own", LootEntry("gem", conditions=[LootCondition.BIOME], condition_params={"biome": {"biomes": ["a_mod:here"]}})),
    ]
    assert [t.table_id for t in builder_tables(tables, "a_mod")] == ["d", "e", "right", "mob"]


def test_quotes_and_symbols(tmp_path):
    project = ModProject("a_mod", 'A "$mod"')
    project.add_block(Block("ore"))
    project.add_recipe(ShapedRecipe("odd", ["'\\"], {"'": "ore", "\\": "#minecraft:planks"}, "ore"))
    code = next(export_project(project, "fabric", tmp_path).rglob("*RecipeProvider.java")).read_text()
    assert r'''.pattern("'\\")''' in code and r".define('\'', Ingredient.of(" in code and r".define('\\', tag(TagKey" in code
    assert r'return "Recipes of A \"$mod\"";' in code
