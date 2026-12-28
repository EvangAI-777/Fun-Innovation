"""The recipe editor: from items in slots to a recipe Minecraft understands, and back."""

import random

import pytest

from full_project import make_full_project
from mcstudio.export.base import EXPORTERS
from mcstudio.codegen.compat import McVersion
from mcstudio.model import Item, ModProject, Potion, PotionEffect, ShapedRecipe, ShapelessRecipe
from mcstudio.visual import EditSession, RecipeEditor, find_items, find_potions
from mcstudio.visual.recipe import VANILLA_KINDS, slots_of

STICK, IRON = "minecraft:stick", "minecraft:iron_ingot"


@pytest.fixture
def session():
    project = ModProject("gems", "Gems")
    project.add_item(Item("ruby"))
    project.add_item(Item("ruby_sword", max_stack_size=1))
    return EditSession(project)


def sword(session, column=1):
    editor = RecipeEditor(session, "sword")
    editor.place(column, "ruby")
    editor.place(column + 3, "ruby")
    editor.place(column + 6, STICK)
    editor.set_result("ruby_sword")
    return editor


class TestGrid:
    @pytest.mark.parametrize("column", [0, 1, 2])
    def test_empty_edges_are_left_out(self, session, column):
        recipe = sword(session, column).build()
        assert recipe.pattern == ["R", "R", "S"] and recipe.key == {"R": "ruby", "S": STICK}
        assert (recipe.result, recipe.count) == ("ruby_sword", 1)

    def test_gaps_in_the_middle_stay(self, session):
        editor = RecipeEditor(session, "frame")
        for slot in (0, 2, 6, 8):
            editor.place(slot, STICK)
        editor.set_result("ruby")
        assert editor.build().pattern == ["S S", "   ", "S S"]

    def test_every_item_gets_its_own_letter(self, session):
        editor = RecipeEditor(session, "mix")
        for slot, item in enumerate([STICK, "minecraft:stone", "minecraft:sand", "minecraft:sss", "#minecraft:s", "a:s", "s"]):
            editor.place(slot, item)
        editor.set_result("ruby")
        recipe = editor.build()
        assert len(recipe.key) == 7 and recipe.key["S"] == STICK
        assert [recipe.key[c] for c in "".join(recipe.pattern).replace(" ", "")] == list(editor.slots.values())

    def test_small_grid(self, session):
        editor = RecipeEditor(session, "small")
        assert not editor.fits_small_grid
        editor.place(4, STICK)
        editor.place(8, STICK)
        assert editor.fits_small_grid
        editor.place(0, STICK)
        assert not editor.fits_small_grid
        editor.change_kind("crafting_shapeless")
        assert editor.fits_small_grid


class TestSlots:
    def test_dragging(self, session):
        editor = sword(session)
        editor.move(1, 0)
        assert editor.slots == {0: "ruby", 4: "ruby", 7: STICK}
        editor.move(0, 7)
        assert editor.slots == {0: STICK, 4: "ruby", 7: "ruby"}
        editor.move(4, 4)
        editor.move(8, 0)
        assert editor.slots == {8: STICK, 4: "ruby", 7: "ruby"}
        editor.clear(8)
        editor.clear(8)
        editor.clear()
        assert editor.slots == {}

    @pytest.mark.parametrize("slot", [9, -1, "base", True, None])
    def test_no_such_slot(self, session, slot):
        with pytest.raises(ValueError, match="no slot"):
            RecipeEditor(session, "r").place(slot, STICK)

    def test_only_the_numbers_it_has(self, session):
        editor = RecipeEditor(session, "r", "smelting")
        editor.set_option("cooking_time", 50)
        for name in ("count", "color"):
            with pytest.raises(ValueError, match="experience, cooking_time"):
                editor.set_option(name, 2)
        with pytest.raises(ValueError, match="Unknown kind"):
            RecipeEditor(session, "r", "juicing")


class TestKinds:
    def test_every_kind_can_be_made(self, session):
        for kind in VANILLA_KINDS:
            editor = RecipeEditor(session, kind, kind)
            for slot in slots_of(kind)[:3]:
                editor.place(slot, "minecraft:thick" if slot == "base" and kind == "brewing" else IRON)
            editor.set_result("luck" if kind == "brewing" else "ruby")
            assert editor.save().recipe_type() == kind
            assert not [p for p in editor.problems() if p.severity == "error"]
        assert len(session.project.recipes) == len(VANILLA_KINDS)

    def test_switching_keeps_what_fits(self, session):
        editor = sword(session)
        editor.set_option("count", 3)
        editor.change_kind("crafting_shapeless")
        assert editor.build().ingredients == ["ruby", "ruby", STICK] and editor.options == {"count": 3, "result_nbt": ""}
        editor.change_kind("smelting")
        assert editor.slots == {"ingredient": "ruby"} and editor.options["cooking_time"] == 200
        editor.change_kind("campfire_cooking")
        assert editor.options["cooking_time"] == 600
        editor.set_option("cooking_time", 42)
        editor.change_kind("blasting")
        assert editor.options["cooking_time"] == 42
        editor.change_kind("crafting_shaped")
        assert editor.slots == {4: "ruby"} and editor.build().pattern == ["R"]


    def test_brewing(self, session):
        session.project.add_potion(Potion("focus", [PotionEffect("speed")]))
        editor = RecipeEditor(session, "brew", "brewing")
        editor.place("ingredient", "ruby")
        editor.set_result("focus")
        with pytest.raises(ValueError, match="no base"):
            editor.build()
        editor.place("base", "minecraft:awkward")
        editor.save()
        assert editor.problems() == [] and editor.options == {}
        assert find_potions(session, "fo") == ["gems:focus"] and "minecraft:long_swiftness" in find_potions(session, "long")
        editor.change_kind("crafting_shaped")
        assert editor.slots == {4: "ruby"} and editor.result == ""
        editor.change_kind("brewing")
        assert editor.slots == {"ingredient": "ruby"}
        editor.change_kind("crafting_shaped")
        editor.place(0, "minecraft:stick")
        editor.change_kind("brewing")
        assert editor.slots == {"ingredient": "ruby"}


class TestSaving:
    def test_one_step_to_undo(self, session):
        editor = sword(session)
        editor.save()
        assert session.undo_label == "Add recipe sword"
        editor.move(1, 2)
        editor.save()
        assert session.undo_label == "Edit recipe sword" and len(session.project.recipes) == 1
        session.undo()
        assert session.project.recipes[0].pattern == ["R", "R", "S"]
        session.undo()
        assert session.project.recipes == []
        editor.save()
        assert session.undo_label == "Add recipe sword"

    def test_renaming(self, session):
        sword(session).save()
        editor = RecipeEditor.open(session, "sword")
        editor.recipe_id = "ruby_sword"
        editor.save()
        assert [r.recipe_id for r in session.project.recipes] == ["ruby_sword"]
        with pytest.raises(ValueError, match="already has"):
            copy = sword(session)
            copy.recipe_id = "ruby_sword"
            copy.save()
        with pytest.raises(ValueError, match="no recipe"):
            RecipeEditor.open(session, "sword")

    def test_undoing_a_new_name(self, session):
        names = lambda: [r.recipe_id for r in session.project.recipes]
        session.project.add_recipe(ShapelessRecipe("old", ["ruby"], "ruby"))
        editor = RecipeEditor.open(session, "old")
        for name in ("new", "newer"):
            editor.recipe_id = name
            editor.save()
        session.undo()
        session.undo()
        assert names() == ["old"]
        assert not any("same ingredients" in p.message for p in editor.problems())
        editor.save()
        assert names() == ["newer"]
        session.undo()
        session.redo()
        editor.recipe_id = "newest"
        editor.save()
        assert names() == ["newest"]
        # A new recipe that was taken back is new again
        editor = RecipeEditor(session, "extra", "crafting_shapeless")
        editor.place(0, STICK)
        editor.set_result("ruby")
        editor.save()
        session.undo()
        editor.save()
        assert names() == ["newest", "extra"]

    def test_half_a_recipe(self, session):
        editor = RecipeEditor(session, "sword", "smithing_transform")
        assert "no ingredients" in editor.problems()[0].message
        editor.place("base", "ruby_sword")
        with pytest.raises(ValueError, match="no result"):
            editor.save()
        editor.set_result("ruby")
        with pytest.raises(ValueError, match="no template or addition"):
            editor.save()
        assert session.undo_label is None

    def test_problems_of_this_recipe_only(self, session):
        session.project.add_recipe(ShapedRecipe("other", ["#"], {"#": "minecraft:dimond"}, "ruby"))
        editor = sword(session)
        assert editor.problems() == []
        editor.place(0, "minecraft:dimond")
        assert ["diamond" in p.message for p in editor.problems()] == [True]
        assert len(session.project.recipes) == 1

    def test_opening_and_saving_changes_nothing_in_the_game(self):
        """Every recipe of the big test mod, compared as the JSON Minecraft reads."""
        for version in ("1.20.1", "1.21.4"):
            session = EditSession(make_full_project(version))
            project, exporter, mc = session.project, EXPORTERS["datapack"](), McVersion(version)

            def placed(recipe):
                if recipe.recipe_type() in ("brewing", "custom"):
                    return recipe.to_dict()
                data = exporter._recipe_to_json(recipe, project, mc)
                if isinstance(recipe, ShapedRecipe):
                    key = data.pop("key")
                    data["pattern"] = [[key.get(c) for c in row] for row in data["pattern"]]
                return data

            for recipe in list(project.recipes):
                before = placed(recipe)
                assert placed(RecipeEditor.open(session, recipe.recipe_id).save()) == before

    def test_random_grids_survive(self, session):
        rng = random.Random(3)
        items = [STICK, IRON, "ruby", "#minecraft:planks", "minecraft:stone"]
        for n in range(300):
            editor = RecipeEditor(session, f"r{n}")
            for slot in rng.sample(range(9), rng.randint(1, 9)):
                editor.place(slot, rng.choice(items))
            editor.set_result("ruby")
            recipe = editor.build()
            left = min(s % 3 for s in editor.slots)
            top = min(s // 3 for s in editor.slots)
            cells = {(top + y) * 3 + left + x: recipe.key[c]
                     for y, row in enumerate(recipe.pattern) for x, c in enumerate(row) if c != " "}
            assert cells == editor.slots and len({len(r) for r in recipe.pattern}) == 1


class TestPalette:
    def test_own_items_come_first(self, session):
        assert find_items(session, "sword")[:3] == ["gems:ruby_sword", "minecraft:diamond_sword", "minecraft:golden_sword"]
        assert find_items(session, "Iron in")[0] == "minecraft:iron_ingot"
        assert find_items(session, "dirt")[0] == "minecraft:dirt"
        assert find_items(session, "nothing like this") == []
        assert "minecraft:air" not in find_items(session, limit=10_000) and len(find_items(session)) == 100

    def test_tags(self, session):
        session.project.items[0].tags = ["gems:shiny", "minecraft:beacon_payment_items"]
        assert find_items(session, "#shiny") == ["#gems:shiny"]
        assert "#minecraft:planks" in find_items(session, "#plank")
