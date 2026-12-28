"""Undo and redo: whatever happens to a project, going back and forward gives exactly what was there."""

import random

import pytest

from full_project import make_full_project
from mcstudio.model import Block, Item, ModProject, ShapelessRecipe
from mcstudio.visual import EditSession


@pytest.fixture
def session():
    return EditSession(ModProject("test_mod", "Test"))


def add(session, name):
    with session.change(f"Add {name}") as project:
        project.add_item(Item(name))


def names(session):
    return [i.item_id for i in session.project.items]


class TestSteps:
    def test_back_and_forward(self, session):
        add(session, "ruby")
        add(session, "opal")
        assert (session.undo_label, session.redo_label) == ("Add opal", None)
        assert session.undo() == "Add opal"
        assert names(session) == ["ruby"] and session.redo_label == "Add opal"
        assert session.undo() == "Add ruby"
        assert names(session) == [] and session.undo() is None
        assert session.redo() == "Add ruby" and session.redo() == "Add opal" and session.redo() is None
        assert names(session) == ["ruby", "opal"]

    def test_a_new_change_forgets_the_undone_ones(self, session):
        add(session, "ruby")
        session.undo()
        add(session, "opal")
        assert session.redo() is None and names(session) == ["opal"]

    def test_nothing_changed_is_no_step(self, session):
        add(session, "ruby")
        session.undo()
        with session.change("Nothing"):
            pass
        assert session.undo_label is None and session.redo_label == "Add ruby"

    def test_changes_deep_inside(self, session):
        add(session, "ruby")
        with session.change("Stack size") as project:
            project.items[0].max_stack_size = 16
        session.undo()
        assert session.project.items[0].max_stack_size == 64

    def test_a_number_and_a_flag_are_not_the_same(self, session):
        with session.change("Recipe") as project:
            project.add_recipe(ShapelessRecipe("r", ["minecraft:dirt"], "minecraft:stone", 1))
        with session.change("Oops") as project:
            project.recipes[0].count = True
        session.undo()
        assert session.project.recipes[0].count is not True

    def test_the_lists_stay_the_same_lists(self, session):
        items = session.project.items
        add(session, "ruby")
        session.undo()
        assert session.project.items is items == []

    def test_edits_after_undoing_leave_history_alone(self, session):
        add(session, "ruby")
        session.undo()
        session.redo()
        session.project.items[0].max_stack_size = 16
        session.undo()
        assert session.project.items[0].max_stack_size == 64
        session.undo()
        session.redo()
        assert session.project.items[0].max_stack_size == 64

    def test_only_so_many(self):
        session = EditSession(ModProject("test_mod", "Test"), limit=2)
        for name in ("a", "b", "c"):
            add(session, name)
        while session.undo():
            pass
        assert names(session) == ["a"]
        with pytest.raises(ValueError):
            EditSession(session.project, limit=0)


class TestGoingWrong:
    def test_all_or_nothing(self, session):
        add(session, "ruby")
        with pytest.raises(ValueError, match="Duplicate"):
            with session.change("Two") as project:
                project.add_item(Item("opal"))
                project.add_item(Item("ruby"))
        assert names(session) == ["ruby"] and session.undo_label == "Add ruby"

    def test_a_change_inside_a_change(self, session):
        with session.change("Outer") as project:
            project.add_block(Block("ore"))
            add(session, "ruby")
            with pytest.raises(ValueError):
                with session.change("Broken"):
                    project.add_item(Item("opal"))
                    raise ValueError
        assert names(session) == ["ruby"] and len(session.project.blocks) == 1
        assert session.undo() == "Outer" and names(session) == [] and session.project.blocks == []

    def test_no_undo_in_the_middle(self, session):
        add(session, "ruby")
        with pytest.raises(RuntimeError):
            with session.change("Middle"):
                session.undo()
        assert names(session) == ["ruby"]

    def test_edits_from_elsewhere_are_not_lost(self, session):
        session.project.add_item(Item("sneaky"))
        add(session, "ruby")
        session.undo()
        assert names(session) == ["sneaky"]
        assert session.undo() == "Other changes" and names(session) == []


class TestMerging:
    def slide(self, session, value, merge="hardness"):
        with session.change("Set hardness", merge=merge) as project:
            project.blocks[0].hardness = value

    def test_a_slider_is_one_step(self, session):
        with session.change("Add") as project:
            project.add_block(Block("ore", hardness=1.0))
        for value in (2.0, 3.0, 4.0):
            self.slide(session, value)
        self.slide(session, 5.0, merge="another drag")
        session.undo()
        assert session.project.blocks[0].hardness == 4.0
        session.undo()
        assert session.project.blocks[0].hardness == 1.0
        session.redo()
        assert session.project.blocks[0].hardness == 4.0
        session.undo()
        self.slide(session, 9.0)
        session.undo()
        assert session.project.blocks[0].hardness == 1.0


class TestSaving:
    def test_modified(self, session, tmp_path):
        assert not session.modified
        add(session, "ruby")
        assert session.modified
        session.undo()
        assert not session.modified
        session.redo()
        path = session.save(tmp_path / "mod.json")
        assert not session.modified and ModProject.load(path).to_dict() == session.project.to_dict()
        session.undo()
        assert session.modified
        add(session, "opal")
        session.undo()
        assert session.modified  # the saved step can't come back any more
        session.save(path)
        session.project.name = "Straight in"
        assert session.modified

    def test_saving_ends_a_drag(self, session, tmp_path):
        with session.change("Name", merge="name") as project:
            project.name = "A"
        session.save(tmp_path / "mod.json")
        with session.change("Name", merge="name") as project:
            project.name = "B"
        assert session.modified
        session.undo()
        assert not session.modified and session.project.name == "A"

    def test_a_forgotten_beginning(self, tmp_path):
        session = EditSession(ModProject("test_mod", "Test"), limit=1)
        add(session, "a")
        add(session, "b")
        session.undo()
        assert session.modified


def test_random_walks():
    """Hundreds of random edits, undos and redos on the big test mod, compared with a full copy at every step."""
    rng = random.Random(7)
    session = EditSession(make_full_project("1.21.4"), limit=1000)
    past, future = [session.project.to_dict()], []
    for n in range(300):
        action = rng.choice(["edit", "edit", "undo", "redo"])
        if action == "edit":
            with session.change(f"Step {n}") as project:
                kind = rng.choice([project.items, project.blocks, project.recipes, project.loot_tables, project.entities])
                pick = rng.randrange(4)
                if pick == 0 and len(kind) > 1:
                    kind.pop(rng.randrange(len(kind)))
                elif pick == 1:
                    kind.insert(0, kind.pop())
                project.description = f"Step {n}"
            past.append(session.project.to_dict())
            future.clear()
        elif action == "undo":
            assert (session.undo() is not None) == (len(past) > 1)
            if len(past) > 1:
                future.append(past.pop())
        else:
            assert (session.redo() is not None) == bool(future)
            if future:
                past.append(future.pop())
        assert session.project.to_dict() == past[-1]


def test_problems(session):
    with session.change("Broken recipe") as project:
        project.add_recipe(ShapelessRecipe("r", ["minecraft:dimond"], "minecraft:stone"))
    assert any("diamond" in p.message for p in session.problems())
    session.undo()
    assert not [p for p in session.problems() if p.severity == "error"]
