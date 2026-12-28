"""The desktop app, without its window. ``mcstudio window --check`` tries the window itself, and the Windows build runs that."""

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from full_project import make_full_project
from mcstudio import __version__
from mcstudio.app import explorer, scene
from mcstudio.cli import main
from mcstudio.model import Block, ModProject
from mcstudio.model.entity import EntityBase, EntityType
from mcstudio.visual import EditSession

APP = Path(explorer.__file__).parent


@pytest.fixture(scope="module")
def full():
    return make_full_project()


class TestExample:
    def test_it_is_the_test_mod(self, full, tmp_path):
        """If this fails, save the new test mod over example_mod.json."""
        # Loaded again, because not every computer packs the pictures into the same letters
        assert ModProject.load(APP / "example_mod.json").to_dict() == ModProject.load(full.save(tmp_path / "now.json")).to_dict()
        assert (APP / "example_mod.json").read_text() == (APP.parents[2] / "desktop/shared/src/main/resources/example_mod.json").read_text()

    def test_everything_has_a_name_and_properties(self, full):
        for group in explorer.GROUPS.values():
            things = getattr(full, group)
            assert things and all(explorer.name_of(t) and explorer.properties(t) for t in things)

    def test_no_list_is_forgotten(self, full):
        lists = {name for name, value in vars(full).items() if isinstance(value, list)}
        assert lists - set(explorer.GROUPS.values()) == {"authors"}


def test_the_chicken_is_the_icon():
    """In every size that Windows asks for."""
    data = (APP.parents[2] / "packaging/chicken.ico").read_bytes()
    kind, count = struct.unpack("<HH", data[2:6])
    entries = [struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i]) for i in range(count)]
    assert kind == 1 and [e[0] or 256 for e in entries] == [16, 24, 32, 48, 64, 256]
    pictures = [data[e[7]:e[7] + e[6]] for e in entries]
    assert all(p.startswith(b"\x89PNG") and p.endswith(b"IEND\xaeB`\x82") for p in pictures)
    assert (APP / "chicken.png").read_bytes() == pictures[4]


class TestPicture:
    def test_hidden_blocks_are_left_out(self):
        cube = {(x, y, z): "stone" for x in range(4) for y in range(4) for z in range(4)}
        assert len(scene.draw_blocks(cube)) == 3 * 16
        assert scene.draw_blocks({(0, 0, 0): "minecraft:air"}) == [] == scene.draw_blocks({})

    def test_the_front_is_painted_last(self):
        shapes = scene.draw_blocks({(0, 0, 0): "gold_block", (1, 0, 0): "obsidian"})
        assert shapes[-1].color in {scene.shade(scene.color_of("obsidian"), light) for light in (1.08, 0.84, 0.66)}

    def test_four_turns_are_none(self):
        blocks = {(0, 0, 0): "stone", (1, 0, 0): "dirt", (0, 1, 0): "minecraft:oak_sign[rotation=3]"}
        assert scene.draw_blocks(blocks, 4) == scene.draw_blocks(blocks) != scene.draw_blocks(blocks, 1)

    def test_colors(self):
        assert scene.color_of("minecraft:oak_planks") == scene.color_of("oak_stairs[facing=north]")
        assert scene.color_of("gems:ruby_ore") == scene.color_of("ruby_ore") != scene.color_of("gems:topaz")

    def test_the_village_stands_on_its_land(self, full):
        blocks = scene.village(full, "tower", 11)
        assert {"grass_block", "stone_bricks", "minecraft:dirt_path"} <= set(blocks.values())
        paths = [place for place, state in blocks.items() if state == "minecraft:dirt_path"]
        assert all(blocks.get((x, y + 1, z)) != "grass_block" for x, y, z in paths)
        assert len(scene.draw_blocks(blocks)) < len(blocks) / 2

    def test_a_village_without_terrain(self, full, tmp_path):
        project = ModProject.load(full.save(tmp_path / "flat.json"))
        project.terrain = None
        blocks = scene.village(project, "tower", 11)
        assert max(y for (_, y, _), state in blocks.items() if state == "grass_block") <= 64

    def test_the_hound_and_the_chicken(self, full):
        hound = scene.star_mob(full)
        assert hound.entity_id == "gem_hound" and scene.hunts_chickens(hound)
        chicken = {scene.shade(b.color, 1.08) for b in scene.CHICKEN}
        assert chicken <= {s.color for s in scene.meadow(hound)}
        assert not chicken <= {s.color for s in scene.meadow(full.get_entity("shadow_beast"))}

    @pytest.mark.parametrize("base", EntityBase)
    def test_every_kind_of_mob(self, base):
        body = scene.mob(EntityType("thing", base, 1.0, 3.0))
        assert max(b.high[1] for b in body) == pytest.approx(3.0)


class TestProperties:
    @pytest.fixture
    def session(self):
        project = ModProject("gems", "Gems")
        project.add_block(Block("ruby_ore"))
        return EditSession(project)

    def test_changing_them(self, session):
        for name, text, value in (("hardness", "4.5", 4.5), ("requires_tool", "Yes", True), ("luminance", " 7 ", 7)):
            explorer.set_property(session, "blocks", 0, name, text)
            assert getattr(session.project.blocks[0], name) == value
        explorer.set_property(session, None, 0, "creative_tab_label", "Shiny")
        explorer.set_property(session, None, 0, "creative_tab_label", "")
        assert session.project.creative_tab_label is None
        session.undo()
        assert session.project.creative_tab_label == "Shiny" and session.undo_label == "Set creative_tab_label of Gems"

    @pytest.mark.parametrize("name, text, reason", [
        ("hardness", "hard", "isn't a number"), ("luminance", "1.5", "isn't a whole number"), ("requires_tool", "maybe", "yes or no"),
        ("material", "cheese", "isn't one of these: "), ("block_id", "emerald_ore", "can't be changed"), ("tags", "a", "can't be changed"),
    ])
    def test_mistakes_change_nothing(self, session, name, text, reason):
        with pytest.raises(ValueError, match=reason):
            explorer.set_property(session, "blocks", 0, name, text)
        assert not session.modified

    def test_adding(self, session):
        explorer.add_block(session, "ruby_block", "metal_block")
        explorer.add_item(session, "ruby_sword", "diamond_sword")
        assert session.problems() == [] and [t.table_id for t in session.project.loot_tables] == ["blocks/ruby_block"]
        session.undo()
        session.undo()
        assert not session.modified and not session.project.loot_tables
        with pytest.raises(ValueError, match="already has"):
            explorer.add_block(session, "ruby_ore", "ore")


class TestCommand:
    def test_without_windows(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "mcstudio.app.window", None)
        monkeypatch.setattr("sys.argv", ["mcstudio", "window"])
        with pytest.raises(SystemExit, match="python3-tk"):
            main()

    def test_version(self, monkeypatch, capsys):
        monkeypatch.setattr("sys.argv", ["mcstudio", "--version"])
        with pytest.raises(SystemExit):
            main()
        assert capsys.readouterr().out == f"mcstudio {__version__}\n"
        assert re.search(r'^version = "(.*)"', Path("pyproject.toml").read_text("utf-8"), re.M)[1] == __version__

    def test_files_are_the_same_on_every_computer(self, tmp_path):
        """Windows has its own idea of how to save text, so every file has to say that it is UTF-8."""
        run = subprocess.run([
            sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning", "-m", "mcstudio.cli",
            "export", str(APP / "example_mod.json"), "fabric", "--output", str(tmp_path),
        ], capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONPATH": str(APP.parents[1])})  # it doesn't have to be installed
        assert run.returncode == 0, run.stderr
        assert not any(b"\r\n" in p.read_bytes() for p in tmp_path.rglob("*.java"))
