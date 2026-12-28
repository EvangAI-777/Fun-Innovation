"""Recipe types of the mod's own: the model, the validator, the Java and the two editors."""

import json

import pytest

from mcstudio.export.base import export_project
from mcstudio.model import CustomRecipe, CustomRecipeType, DataField, DataType, Item, ModProject
from mcstudio.validate import validate
from mcstudio.visual import EditSession, RecipeEditor, RecipeTypeEditor


@pytest.fixture
def project():
    project = ModProject("gems", "Gems")
    project.add_item(Item("ruby"))
    project.add_recipe_type(CustomRecipeType("crushing", 2, [DataField("time", default=100), DataField("spot", DataType.BLOCK_POS)]))
    project.add_recipe(CustomRecipe("dust", "crushing", ["ruby", "#minecraft:planks"], "ruby", 2, {"time": 40}))
    return project


@pytest.fixture
def session(project):
    return EditSession(project)


def java_of(project, tmp_path, loader):
    out = export_project(project, loader, tmp_path)
    return {p.name: p.read_text() for p in out.rglob("*.java")}, out


def test_save_files(project, tmp_path):
    project.save(tmp_path / "gems.json")
    again = ModProject.load(tmp_path / "gems.json")
    assert again.recipe_types == project.recipe_types and again.recipes == project.recipes


def test_ids(project):
    with pytest.raises(ValueError):
        CustomRecipeType("Crushing Things")
    with pytest.raises(ValueError):
        project.add_recipe_type(CustomRecipeType("crushing"))


class TestValidation:
    def test_good(self, project):
        project.recipes[0].values["spot"] = [1, 64, -5]
        assert validate(project) == []

    @pytest.mark.parametrize("change, message", [
        (lambda p: setattr(p.recipes[0], "type_id", "mashing"), "has no recipe type 'mashing'"),
        (lambda p: p.recipes[0].ingredients.append("ruby"), "has 3 ingredients, but 'crushing' takes 1 to 2"),
        (lambda p: p.recipes[0].ingredients.clear(), "has 0 ingredients"),
        (lambda p: p.recipes[0].values.update(speed=1), "has no field with that name"),
        (lambda p: p.recipes[0].values.update(time="long"), "'time' must be a whole number"),
        (lambda p: p.recipes[0].values.update(spot=[1, 2]), "'spot' must be a position"),
        (lambda p: p.recipes[0].ingredients.__setitem__(0, "minecraft:dimond"), "Did you mean 'minecraft:diamond'"),
        (lambda p: p.recipe_types[0].fields.append(DataField("result")), "already uses here"),
        (lambda p: p.recipe_types[0].fields.extend(DataField(f"f{i}") for i in range(13)), "at most 14"),
        (lambda p: setattr(p.recipe_types[0], "inputs", 0), "needs at least 1 input"),
        (lambda p: p.add_recipe_type(CustomRecipeType("lost")), "no recipe uses it"),
        (lambda p: p.add_recipe_type(CustomRecipeType("crushing_serializer")), "same Java name"),
        (lambda p: p.add_recipe(CustomRecipe("again", "crushing", ["ruby", "#minecraft:planks"], "ruby")), "same ingredients as recipe 'dust'"),
    ])
    def test_problems(self, project, change, message):
        change(project)
        assert any(message in p.message for p in validate(project)), validate(project)

    def test_types_dont_clash_with_each_other(self, project):
        """Two machines can take the same thing."""
        project.add_recipe_type(CustomRecipeType("melting", 2))
        project.add_recipe(CustomRecipe("melt", "melting", ["ruby", "#minecraft:planks"], "ruby"))
        assert validate(project) == []


class TestExport:
    def test_file(self, project, tmp_path):
        _, out = java_of(project, tmp_path, "fabric")
        assert json.loads(next(out.rglob("dust.json")).read_text()) == {
            "type": "gems:crushing", "ingredients": ["gems:ruby", "#minecraft:planks"],
            "result": {"id": "gems:ruby", "count": 2}, "time": 40,
        }
        assert not list(export_project(project, "datapack", tmp_path).rglob("dust.json"))  # no mod there to read it

    @pytest.mark.parametrize("loader, version", [
        ("fabric", "1.21.4"), ("quilt", "1.20.4"), ("neoforge", "1.21.3"), ("neoforge", "1.20.4"), ("forge", "1.20.1"), ("architectury", "1.21.4"),
    ])
    def test_java(self, project, tmp_path, loader, version):
        project.mc_version = version
        java, _ = java_of(project, tmp_path, loader)
        recipe, registry = java["CrushingRecipe.java"], java["GemsRecipes.java"]
        assert "public static Optional<CrushingRecipe> find(ServerLevel level, ItemStack... slots)" in recipe
        assert "public final int time;" in recipe and "public final BlockPos spot;" in recipe
        assert 'simpleType("gems:crushing")' in registry and "CRUSHING_SERIALIZER" in registry
        assert "GemsRecipes.register(" in java["Gems.java"]


class TestRecipeEditor:
    def test_make_one(self, session):
        editor = RecipeEditor(session, "gravel", "gems:crushing")
        editor.place(0, "minecraft:cobblestone")
        editor.set_result("minecraft:gravel", 2)
        editor.set_value("time", 20)
        assert editor.problems() == []
        assert editor.save() == CustomRecipe("gravel", "crushing", ["minecraft:cobblestone"], "minecraft:gravel", 2, {"time": 20})
        editor.set_value("time", None)
        assert editor.build().values == {}

    def test_open_and_save(self, session):
        before = session.project.recipes[0].to_dict()
        assert RecipeEditor.open(session, "dust").save().to_dict() == before

    def test_mistakes(self, session):
        editor = RecipeEditor(session, "gravel", "gems:crushing")
        with pytest.raises(ValueError, match="no slot 2. It has: 0, 1"):
            editor.place(2, "ruby")
        with pytest.raises(ValueError, match="no field 'speed'. It has: time, spot"):
            editor.set_value("speed", 1)
        with pytest.raises(ValueError, match="no recipe type 'gems:mashing'"):
            RecipeEditor(session, "x", "gems:mashing")
        editor.place(1, "ruby")
        editor.set_result("ruby")
        with pytest.raises(ValueError, match="Slot 0 is empty"):
            editor.build()

    def test_switching(self, session):
        editor = RecipeEditor(session, "gravel", "smelting")
        editor.place("ingredient", "ruby")
        editor.set_result("ruby")
        editor.change_kind("gems:crushing")
        assert editor.slots == {0: "ruby"} and editor.options == {"count": 1, "result_nbt": ""}
        editor.set_value("time", 5)
        editor.change_kind("crafting_shaped")
        assert editor.slots == {4: "ruby"} and editor.values == {}


class TestTypeEditor:
    def test_make_one(self, session):
        builder = RecipeTypeEditor(session, "melting")
        builder.set_inputs(3)
        builder.add_field(DataField("heat", default=900))
        assert [p.message for p in builder.problems()] == ["no recipe uses it, so its machine can't make anything"]
        builder.save()
        assert session.project.get_recipe_type("melting") == CustomRecipeType("melting", 3, [DataField("heat", default=900)])
        session.undo()
        assert session.project.get_recipe_type("melting") is None

    def test_changes_follow_into_the_recipes(self, session):
        project = session.project
        project.recipes[0].values["spot"] = [1, 2, 3]
        builder = RecipeTypeEditor.open(session, "crushing")
        builder.rename("grinding")
        builder.change_field("time", DataField("ticks", default=80))
        builder.remove_field("spot")
        builder.save()
        assert project.recipes[0].type_id == "grinding" and project.recipes[0].values == {"ticks": 40}
        assert validate(project) == []
        session.undo()
        assert project.recipes[0].type_id == "crushing" and project.recipes[0].values == {"time": 40, "spot": [1, 2, 3]}

    def test_undoing_new_names(self, session):
        project = session.project
        project.recipes[0].values["spot"] = [1, 2, 3]
        builder = RecipeTypeEditor.open(session, "crushing")
        builder.rename("grinding")
        builder.change_field("time", DataField("ticks", default=80))
        builder.remove_field("spot")
        builder.save()
        session.undo()
        builder.change_field("ticks", DataField("wait", default=80))
        assert builder.problems() == []
        builder.save()
        assert [t.type_id for t in project.recipe_types] == ["grinding"]
        assert project.recipes[0].type_id == "grinding" and project.recipes[0].values == {"wait": 40}

    def test_problems_come_before_saving(self, session):
        builder = RecipeTypeEditor.open(session, "crushing")
        builder.set_inputs(1)
        assert [p.message for p in builder.problems()] == ["has 2 ingredients, but 'crushing' takes 1 to 1"]
        assert session.project.recipe_types[0].inputs == 2

    def test_mistakes(self, session):
        builder = RecipeTypeEditor(session, "crushing")
        with pytest.raises(ValueError, match="already has a recipe type"):
            builder.save()
        with pytest.raises(ValueError, match="at least one input"):
            builder.set_inputs(0)
        with pytest.raises(ValueError, match="no field 'time'"):
            builder.remove_field("time")
        builder.add_field(DataField("time"))
        with pytest.raises(ValueError, match="already has a field"):
            builder.add_field(DataField("time"))
