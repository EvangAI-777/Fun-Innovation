"""Recipes whose result has extra data on it."""

import json

import pytest

from mcstudio.cli import main
from mcstudio.codegen.nbt import check_snbt
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.model import Item, ModProject, ShapelessRecipe, SmeltingRecipe, SmithingRecipe
from mcstudio.model.recipe import RECIPE_TYPES, BrewingRecipe, recipe_from_dict
from mcstudio.validate import left_out, validate
from mcstudio.visual import EditSession, RecipeEditor


@pytest.fixture
def project():
    project = ModProject("gems", "Gems")
    project.add_item(Item("ruby"))
    project.add_recipe(ShapelessRecipe("charge", ["ruby"], "ruby", 2, "{Charge:5}"))
    project.add_recipe(SmeltingRecipe("smelt", "minecraft:dirt", "ruby"))
    return project


def recipe_files(project, tmp_path, loader):
    out = export_project(project, loader, tmp_path)
    return {p.stem: json.loads(p.read_text()) for p in out.rglob("*.json") if p.parent.name.startswith("recipe")}, out


def test_every_kind_saves_it():
    for kind, cls in RECIPE_TYPES.items():
        if kind in ("brewing", "custom"):  # custom has a test of its own
            continue
        parts = {"ingredient": "a", "ingredients": ["a"], "pattern": ["A"], "key": {"A": "a"}, "template": "a", "base": "a", "addition": "a"}
        names = cls.__dataclass_fields__
        recipe = cls(recipe_id="r", result="b", result_nbt="{A:1}", **{k: v for k, v in parts.items() if k in names})
        assert recipe_from_dict(recipe.to_dict()) == recipe


def test_new_versions_put_it_in_the_recipe(project, tmp_path):
    for loader in ("fabric", "datapack"):
        files, out = recipe_files(project, tmp_path, loader)
        assert files["charge"]["result"] == {
            "id": "gems:ruby", "count": 2, "components": {"minecraft:custom_data": "{Charge:5}"},
        }
        assert "components" not in files["smelt"]["result"]
        assert not list(out.rglob("GemsRecipes.java"))


@pytest.mark.parametrize("loader, version", [
    ("fabric", "1.20.4"), ("quilt", "1.20.4"), ("neoforge", "1.20.4"), ("forge", "1.20.4"), ("forge", "1.20.1"), ("architectury", "1.20.4"),
])
def test_old_versions_wrap_the_recipe(project, tmp_path, loader, version):
    project.mc_version = version
    files, out = recipe_files(project, tmp_path, loader)
    wrapped = files["charge"]
    assert wrapped["type"] == "gems:with_nbt" and wrapped["nbt"] == "{Charge:5}"
    assert wrapped["recipe"]["type"] == "minecraft:crafting_shapeless" and wrapped["recipe"]["result"] == {"item": "gems:ruby", "count": 2}
    assert files["smelt"]["type"] == "minecraft:smelting"
    java = next(out.rglob("GemsRecipes.java")).read_text()
    assert '"with_nbt"' in java and "class WithNbt implements RecipeSerializer<Recipe<?>>" in java
    assert "GemsRecipes.register(" in next(out.rglob("Gems.java")).read_text()


def test_old_data_packs_make_the_plain_item(project, tmp_path):
    """There is no mod to read a wrapped recipe there."""
    project.mc_version = "1.20.4"
    files, _ = recipe_files(project, tmp_path, "datapack")
    assert files["charge"]["type"] == "minecraft:crafting_shapeless"


def test_what_a_data_pack_leaves_out(project, tmp_path, capsys, monkeypatch):
    project.add_recipe(BrewingRecipe("brew", "ruby", "minecraft:healing"))
    assert [p.where for p in left_out(project, "datapack")] == ["recipe 'brew'"]
    project.mc_version = "1.20.4"
    assert [p.where for p in left_out(project, "datapack")] == ["recipe 'charge'", "recipe 'brew'"]
    assert left_out(project, "fabric") == []
    path = str(project.save(tmp_path / "gems.json"))
    for name in ("datapack", "DATAPACK", "data_pack"):
        monkeypatch.setattr("sys.argv", ["mcstudio", "export", path, name, "--output", str(tmp_path / name)])
        main()
        assert "makes a plain ruby in a data pack" in capsys.readouterr().err


def test_no_registry_without_need(project, tmp_path):
    project.mc_version = "1.20.4"
    del project.recipes[0]
    for loader in set(EXPORTERS) & {"fabric", "forge", "neoforge", "architectury"}:
        assert not list(export_project(project, loader, tmp_path).rglob("GemsRecipes.java"))


def test_validation(project):
    assert validate(project) == []
    project.recipes[0].result_nbt = "Charge:5"
    assert ["the nbt of the result must be text like {Charge:5}" in p.message for p in validate(project)] == [True]
    project.recipes[0].result_nbt = "{Charge:}"
    assert [p.message.partition(": ")[2] for p in validate(project)] == ["expected a value at '}'"]


# Minecraft's own reader, in 1.20.4 and 1.21.4, agrees about every one of these
@pytest.mark.parametrize("text", [
    "{}", " { a : 1 , } ", "{Charge:5}", "{'k k':\"it's\",\"é\":a.b}", "{a:[1b,2B],b:[I;1,-2],c:[L;5l],d:[B;true],e:[],f:[I;]}",
    "{a:[1.5,.5,1e2d],b:[{},{x:1}],c:[[],[1]]}", "{a:[300b,word]}", "{a:'it\\'s \\\\'}",
])
def test_data_that_minecraft_reads(text):
    check_snbt(text)


@pytest.mark.parametrize("text, reason", [
    ("", "expected { at the end"), ("Charge:5", "expected {"), ("{Charge:}", "a value"), ("{Charge:5", "expected } at the end"), ("{:5}", "a name"),
    ("{'':5}", "a name"), ("{é:5}", "a name"), ("{a 5}", "expected :"), ("{a:5}}", "nothing more"), ("{a:5,,}", "a name"), ("{a:b c}", "expected }"),
    ("{a:'x}", "a closing '"), (r"{a:'\n'}", "after a"), ("{a:[1,2b]}", "another int, not a byte"), ("{a:[1,99999999999]}", "another int, not a string"),
    ("{a:[I;1L]}", "another int, not a long"), ("{a:[X;1]}", "B, I or L"), ("{a:[1,", "a value at the end"), ("{a:" * 600, "too many levels"),
])
def test_data_that_minecraft_refuses(text, reason):
    with pytest.raises(ValueError, match=reason):
        check_snbt(text)


def test_editor(project):
    session = EditSession(project)
    editor = RecipeEditor.open(session, "charge")
    assert editor.options["result_nbt"] == "{Charge:5}"
    editor.set_option("result_nbt", "{Charge:9}")
    editor.save()
    assert project.recipes[0].result_nbt == "{Charge:9}"
    editor.change_kind("brewing")
    assert editor.options == {}


@pytest.mark.parametrize("loader, version", [("fabric", "1.20.4"), ("forge", "1.20.1")])
def test_smithing_adds_it_last(project, tmp_path, loader, version):
    """Before 1.21 a smithing table replaces the result's data with that of the old item."""
    project.mc_version = version
    project.recipes = [SmithingRecipe("smith", "minecraft:stick", "minecraft:iron_axe", "ruby", "ruby", "{Charge:5}")]
    files, out = recipe_files(project, tmp_path, loader)
    assert files["smith"]["type"] == "gems:smithing_with_nbt" and files["smith"]["nbt"] == "{Charge:5}"
    java = next(out.rglob("GemsRecipes.java")).read_text()
    assert "made.getOrCreateTag().merge(tag);" in java and "class WithNbt" not in java
