"""Structures: pieces, jigsaws, pools, their files, the validator, the editor and the preview.

Whether the preview puts them together like Minecraft does is up to a real server, in ``ServerChecks.java``.
"""

import gzip
import json

import pytest
from full_project import make_full_project

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.nbt import read_nbt, write_nbt
from mcstudio.codegen.structure import piece_nbt, read_piece
from mcstudio.export.base import export_project
from mcstudio.model import (
    Biome, Block, Jigsaw, LootTable, ModProject, PoolEntry, Processor, ProcessorKind, Structure, StructurePiece, StructurePool, Terrain,
)
from mcstudio.model.structure import parse_state
from mcstudio.visual import EditSession, StructureEditor
from mcstudio.visual.assembly import turn_state


@pytest.fixture
def editor():
    """A tower with a hall that can come out of its north side."""
    project = ModProject("gems", "Gems")
    project.add_biome(Biome("ruby_hills"))
    editor = StructureEditor(EditSession(project))
    editor.create("tower", 5, 4, 5)
    editor.fill("tower", (0, 0, 0), (4, 3, 4), "stone_bricks", hollow=True)
    editor.create_piece("hall", 3, 3, 6)
    editor.fill("hall", (0, 0, 0), (2, 2, 5), "oak_planks")
    editor.join("tower", (2, 1, 0, "north"), "hall", (1, 1, 5, "south"))
    return editor


class TestNbt:
    def test_there_and_back(self):
        data = {"n": 5, "big": 2**40, "part": 0.5, "text": "héllo \0 🐢", "list": [1, 2], "none": [], "deep": {"a": [{"b": "c"}]}}
        assert read_nbt(write_nbt(data)) == data
        assert read_nbt(gzip.decompress(write_nbt(data))) == data
        assert write_nbt(data) == write_nbt(data)

    def test_kinds_of_numbers(self):
        data = {"Slot": {"$byte": 3}, "s": {"$short": -2}, "seed": {"$long": 5}, "f": {"$float": 0.5}, "l": [{"$byte": 1}, {"$byte": 2}],
                "times": {"$int_array": [0, 600]}, "b": {"$byte_array": [1, -1]}, "a": {"$long_array": [2**40, 1]}}
        raw = write_nbt(json.loads(json.dumps(data)))
        assert read_nbt(raw) == data and write_nbt(read_nbt(raw)) == raw
        unpacked = gzip.decompress(raw)
        assert b"\x01\x00\x04Slot\x03" in unpacked and b"\x0b\x00\x05times\x00\x00\x00\x02" in unpacked
        for wrong in ({"$byte": 300}, {"$byte": "a"}, {"$int_array": 5}, {"$int_array": ["a"]}, [{"$byte": 1}, {"$short": 1}]):
            with pytest.raises(ValueError):
                write_nbt({"v": wrong})

    def test_java_text(self):
        """Java has its own way to write a zero and anything past U+FFFF."""
        raw = gzip.decompress(write_nbt({"t": "\0🐢"}))
        assert b"\x00\x08\xc0\x80\xed\xa0\xbd\xed\xb0\xa2" in raw

    def test_mixed_numbers_become_the_widest(self):
        assert read_nbt(write_nbt({"l": [1, 2.5]})) == {"l": [1.0, 2.5]}

    def test_what_cannot_be_saved(self):
        for wrong in ([1, "a"], None, 2**70, "x" * 70000):
            with pytest.raises(ValueError):
                write_nbt({"v": wrong})
        for wrong in (b"", b"hello", b"\x1f\x8bnope", write_nbt({"a": 1})[:-9], b"\x0a\x00\x00\x63"):
            with pytest.raises(ValueError, match="isn't one of Minecraft's NBT files"):
                read_nbt(wrong)


class TestFiles:
    def files(self, project, tmp_path, loader="datapack"):
        out = export_project(project, loader, tmp_path)
        data = next(p for p in out.rglob("data/gems") if p.is_dir())
        return {p.relative_to(data).as_posix(): p for p in data.rglob("*") if p.is_file()}

    def test_the_whole_set(self, editor, tmp_path):
        files = self.files(editor.session.project, tmp_path)
        assert {"structure/tower.nbt", "structure/hall.nbt"} <= set(files)
        structure = json.loads(files["worldgen/structure/tower.json"].read_text())
        assert (structure["biomes"], structure["start_pool"], structure["size"]) == ("gems:ruby_hills", "gems:tower", 3)
        placement = json.loads(files["worldgen/structure_set/tower.json"].read_text())["placement"]
        assert (placement["spacing"], placement["separation"]) == (16, 6)
        pool = json.loads(files["worldgen/template_pool/hall.json"].read_text())
        assert pool["fallback"] == "minecraft:empty"
        assert pool["elements"][0]["element"]["location"] == "gems:hall"

    def test_older_versions_have_another_folder(self, editor, tmp_path):
        editor.session.project.mc_version = "1.20.1"
        files = self.files(editor.session.project, tmp_path, "forge")
        assert "structures/tower.nbt" in files
        assert read_nbt(files["structures/tower.nbt"].read_bytes())["DataVersion"] == 3465

    def test_processors(self, editor, tmp_path):
        editor.session.project.add_block(Block("ruby_bricks"))
        editor.set_processors("ruin", Processor(ProcessorKind.DECAY, 0.25), Processor(ProcessorKind.REPLACE, 0.5, "minecraft:stone_bricks", "ruby_bricks"))
        editor.set_entry("tower", "tower", processors="ruin", weight=3)
        files = self.files(editor.session.project, tmp_path)
        decay, replace = json.loads(files["worldgen/processor_list/ruin.json"].read_text())["processors"]
        assert decay == {"processor_type": "minecraft:block_rot", "integrity": 0.75}
        assert replace["rules"][0]["output_state"] == {"Name": "gems:ruby_bricks"}
        element = json.loads(files["worldgen/template_pool/tower.json"].read_text())["elements"][0]
        assert (element["weight"], element["element"]["processors"]) == (3, "gems:ruin")

    def test_no_biome_no_structure(self, editor, tmp_path):
        """Its pieces are still there for ``/place``."""
        editor.session.project.biomes.clear()
        files = self.files(editor.session.project, tmp_path)
        assert "worldgen/structure/tower.json" not in files and "structure/tower.nbt" in files

    def test_piece_there_and_back(self, editor):
        editor.session.project.add_loot_table(LootTable("chests/gem", "chest"))
        editor.set_block("tower", 1, 1, 1, "minecraft:chest[facing=east]")
        editor.set_loot("tower", 1, 1, 1, "chests/gem")
        editor.fill("tower", (0, 0, 0), (4, 0, 4), None)
        back = read_piece("copy", editor.export_piece("tower"))
        assert back.size == (5, 4, 5)
        assert back.blocks["1 1 1"] == "minecraft:chest[facing=east]"
        assert back.block_data["1 1 1"] == {"LootTable": "gems:chests/gem"}
        assert "0 0 0" not in back.blocks and back.blocks["2 2 2"] == "minecraft:air"
        jigsaw = back.jigsaws[0]
        assert (jigsaw.x, jigsaw.y, jigsaw.z, jigsaw.facing, jigsaw.pool, jigsaw.target) == (2, 1, 0, "north", "gems:hall", "gems:hall")

    def test_unsafe_names(self, editor, tmp_path):
        editor.session.project.structure_pieces[0].piece_id = "../../evil"
        with pytest.raises(ValueError, match="wrong folder"):
            export_project(editor.session.project, "datapack", tmp_path)

    def test_importing_something_else(self, editor):
        with pytest.raises(ValueError, match="isn't a structure"):
            editor.import_piece("x", write_nbt({"a": 1}))
        with pytest.raises(ValueError, match="1 mobs, paintings"):
            editor.import_piece("x", write_nbt({"entities": [{"nbt": {}}]}))

    def test_saving_the_project(self, tmp_path):
        project = make_full_project("1.21.4")
        project.save(tmp_path / "p.json")
        back = ModProject.load(tmp_path / "p.json")
        for name in ("structures", "structure_pieces", "structure_pools", "processor_lists"):
            assert getattr(back, name) == getattr(project, name) != []


class TestValidation:
    def test_clean(self, editor):
        assert editor.problems() == []

    @pytest.mark.parametrize("change, message", [
        (lambda p: setattr(p.structures[0], "start_pool", "towr"), "start_pool 'towr' isn't a structure pool in this mod. Did you mean 'gems:tower'"),
        (lambda p: p.biomes.clear(), "is in no biome"),
        (lambda p: setattr(p.structures[0], "biomes", ["minecraft:planes"]), "isn't a biome"),
        (lambda p: setattr(p.structures[0], "biomes", ["#minecraft:is_forest", "ruby_hills"]), "has to stand alone"),
        (lambda p: setattr(p.structures[0], "steps", 30), "steps must be 0 to 20"),
        (lambda p: setattr(p.structures[0], "separation", 16), "spacing must be above separation"),
        (lambda p: setattr(p.structures[0], "max_distance", 128), "max_distance must be 1 to 116"),
        (lambda p: setattr(p.structures[0], "terrain", "float"), "terrain must be one of"),
        (lambda p: (setattr(p.structures[0], "terrain", "encapsulate"), setattr(p, "mc_version", "1.20.4")), "needs Minecraft 1.21"),
        (lambda p: p.structure_pools[1].entries.clear(), "has no pieces"),
        (lambda p: setattr(p.structure_pools[1].entries[0], "weight", 0), "must be 1 to 150"),
        (lambda p: setattr(p.structure_pools[1].entries[0], "processors", "ruin"), "processors 'ruin' isn't a processor list"),
        (lambda p: setattr(p.structure_pools[1], "fallback", "gems:x"), "fallback 'gems:x' isn't a structure pool"),
        (lambda p: p.structure_pieces[0].blocks.update({"0 0 0": "stoone"}), "Did you mean 'minecraft:stone'"),
        (lambda p: p.structure_pieces[0].blocks.update({"0 0 0": "stone[x"}), "isn't a block"),
        (lambda p: p.structure_pieces[0].blocks.update({"9 0 0": "stone"}), "9 0 0 is outside"),
        (lambda p: p.structure_pieces[0].blocks.update({"0,0,0": "stone"}), "isn't a place"),
        (lambda p: p.structure_pieces[0].block_data.update({"0 0 0": {"LootTable": "chest"}}), "isn't a loot table"),
        (lambda p: p.structure_pieces[0].block_data.update({"0 0 0": {"a": None}}), "can't save the data"),
        (lambda p: p.structure_pieces[0].block_data.update({"2 1 0": {"a": 1}}), "where there is no block"),
        (lambda p: setattr(p.structure_pieces[0], "width", 200), "1 to 128 blocks"),
        (lambda p: setattr(p.structure_pieces[0].jigsaws[0], "target", "gems:door"), "so nothing is ever built there"),
        (lambda p: setattr(p.structure_pieces[0].jigsaws[0], "facing", "up"), "so nothing is ever built there"),
        (lambda p: setattr(p.structure_pieces[0].jigsaws[0], "facing", "left"), "facing must be one of"),
        (lambda p: setattr(p.structure_pieces[0].jigsaws[0], "pool", "halls"), "isn't a structure pool in this mod"),
        (lambda p: p.structure_pieces[0].jigsaws.append(Jigsaw(2, 1, 0)), "two jigsaws at 2 1 0"),
        (lambda p: p.structure_pieces.append(StructurePiece("hall")), "defined more than once"),
    ])
    def test_problems(self, editor, change, message):
        change(editor.session.project)
        assert any(message in p.message for p in editor.problems()), editor.problems()

    def test_things_of_other_mods(self, editor):
        editor.session.project.structure_pools[0].fallback = "minecraft:village/plains/houses"
        editor.session.project.structure_pools[1].entries.append(PoolEntry("castles:keep"))
        assert editor.problems() == []

    def test_bad_processors(self, editor):
        editor.set_processors("ruin", Processor(ProcessorKind.DECAY, 2.0), Processor(ProcessorKind.REPLACE, 0.5, "stone", ""))
        assert len([p for p in editor.problems() if p.where == "processor list 'ruin'"]) == 2


class TestEditor:
    def test_layers(self, editor):
        assert editor.layer("tower", 1)[0] == ["stone_bricks", "stone_bricks", "minecraft:jigsaw", "stone_bricks", "stone_bricks"]
        assert editor.layer("tower", 1)[1][1] == "minecraft:air"

    def test_a_new_block_drops_what_the_old_one_held(self, editor):
        editor.set_block("tower", 1, 1, 1, "barrel[facing=up]")
        editor.set_loot("tower", 1, 1, 1, "minecraft:chests/village/village_mason")
        editor.set_block("tower", 1, 1, 1, "barrel[facing=north]")
        assert editor.piece("tower").block_data
        editor.set_block("tower", 1, 1, 1, "stone")
        assert editor.piece("tower").block_data == {}

    def test_turning_four_times_changes_nothing(self, editor):
        editor.set_block("hall", 0, 1, 2, "oak_stairs[facing=west,half=top]")
        before = editor.piece("hall").to_dict()
        editor.turn_piece("hall")
        hall = editor.piece("hall")
        assert hall.size == (6, 3, 3)
        assert hall.blocks["3 1 0"] == "oak_stairs[facing=north,half=top]"
        assert (hall.jigsaws[0].x, hall.jigsaws[0].z, hall.jigsaws[0].facing) == (0, 1, "west")
        editor.turn_piece("hall", 3)
        after = editor.piece("hall").to_dict()
        assert sorted(after["blocks"].items()) == sorted(before["blocks"].items())
        assert after["jigsaws"] == before["jigsaws"]

    def test_turning_states(self):
        assert turn_state("log[axis=x]", 1) == "log[axis=z]"
        assert turn_state("fence[east=true,north=false]", 1) == "fence[east=false,south=true]"
        assert turn_state("sign[rotation=15]", 1) == "sign[rotation=3]"
        assert turn_state("rail[shape=north_south]", 1) == "rail[shape=east_west]"
        assert turn_state("rail[shape=ascending_east]", 1) == "rail[shape=ascending_south]"
        assert [turn_state("rail[shape=south_east]", n) for n in (1, 2, 3)] == [f"rail[shape={s}]" for s in ("south_west", "north_west", "north_east")]
        assert turn_state("crafter[orientation=down_east]", 1) == "crafter[orientation=down_south]"
        assert turn_state("stairs[shape=inner_left]", 1) == "stairs[shape=inner_left]"
        assert parse_state("a:b[c=d, e=f]") == ("a:b", {"c": "d", "e": "f"})

    def test_resize_cuts(self, editor):
        editor.resize_piece("hall", 3, 3, 5)
        assert editor.piece("hall").jigsaws == [] and len(editor.piece("hall").blocks) == 45

    def test_copy_and_remove(self, editor):
        editor.copy_piece("hall", "long_hall").blocks["0 0 0"] = "dirt"
        assert editor.piece("hall").blocks["0 0 0"] == "oak_planks"
        editor.remove_piece("hall")
        assert editor.pool("hall").entries == []
        editor.session.undo()
        assert editor.pool("hall").entries == [PoolEntry("hall")]

    def test_a_piece_by_its_full_name(self, editor):
        """``gems:hall`` in a pool is the mod's own hall."""
        full = f"{editor.session.project.mod_id}:hall"
        editor.create_pool("both", full, "tower", "other_mod:hall")
        editor.set_entry("both", "hall", weight=3)
        assert [(e.piece, e.weight) for e in editor.pool("both").entries] == [(full, 3), ("tower", 1), ("other_mod:hall", 1)]
        editor.remove_piece("hall")
        assert [e.piece for e in editor.pool("both").entries] == ["tower", "other_mod:hall"]
        editor.remove_entry("both", f"{editor.session.project.mod_id}:tower")
        assert [e.piece for e in editor.pool("both").entries] == ["other_mod:hall"]

    def test_painting_is_one_step(self, editor):
        for x in range(3):
            editor.set_block("tower", x, 0, 0, "dirt", drag="stroke")
        editor.session.undo()
        assert "dirt" not in editor.piece("tower").blocks.values()

    def test_chances(self, editor):
        editor.set_entry("hall", "", weight=3)
        assert editor.chances("hall") == {"hall": 0.25, "": 0.75}
        editor.remove_entry("hall", "")
        assert editor.chances("hall") == {"hall": 1.0}

    def test_change_a_structure(self, editor):
        editor.set_structure("tower", spacing=30, biomes=["#minecraft:is_forest"])
        assert editor.problems() == []
        editor.remove_structure("tower")
        assert editor.session.project.structures == [] and editor.piece("tower")

    def test_mistakes(self, editor):
        for wrong in (
            lambda: editor.create("tower"), lambda: editor.create_piece("big", 200), lambda: editor.piece("x"), lambda: editor.set_block("hall", 9, 0, 0, "dirt"),
            lambda: editor.set_block("hall", 0, 0, 0, "dirt[a"), lambda: editor.set_loot("tower", 2, 1, 0, "x"), lambda: editor.set_structure("tower", color=1),
            lambda: editor.set_structure("tower", terrain="float"), lambda: editor.join("tower", (0, 0, 0, "up"), "hall", (0, 0, 0, "north")),
            lambda: editor.join("tower", (0, 0, 0, "left"), "hall", (0, 0, 0, "north")), lambda: editor.set_entry("hall", "hall", size=1),
            lambda: editor.remove_entry("hall", "x"), lambda: editor.remove_jigsaw("hall", 0, 0, 0), lambda: editor.layer("hall", 8),
        ):
            with pytest.raises(ValueError):
                wrong()


class TestPreview:
    def test_pieces_connect(self, editor):
        built = editor.preview("tower", seed=7)
        tower, hall = built.pieces
        assert (tower.piece_id, hall.piece_id) == ("tower", "hall")
        assert not tower.box.touches(hall.box)
        assert tower.box.low[1] == 63  # its floor takes the place of the ground
        assert len(built.blocks) == 5 * 4 * 5 + 3 * 3 * 6
        assert built.blocks[tuple(a + b for a, b in zip(tower.box.low, (2, 1, 2)))] == "minecraft:air"

    def test_the_same_seed_builds_the_same(self, editor):
        turns = {editor.preview("tower", seed=s).pieces[0].turns for s in range(20)}
        assert turns == {0, 1, 2, 3}
        assert editor.preview("tower", seed=3).blocks == editor.preview("tower", seed=3).blocks

    def test_layer(self, editor):
        built = editor.preview("tower", seed=7)
        drawn = "\n".join(built.layer(64))
        assert drawn.count("#") == 5 * 5 - 9 - 1 + 3 * 6 - 1 and drawn.count(".") == 9 + 2

    def test_no_steps_no_halls(self, editor):
        editor.set_structure("tower", steps=0)
        assert len(editor.preview("tower").pieces) == 1

    def test_nothing_is_a_choice_too(self, editor):
        editor.set_entry("hall", "")
        assert {len(editor.preview("tower", seed=s).pieces) for s in range(20)} == {1, 2}

    def test_no_room(self, editor):
        """A tower on every side of a tower goes on until the steps run out, but never through another."""
        for x, z, facing in ((2, 0, "north"), (4, 2, "east"), (2, 4, "south"), (0, 2, "west")):
            editor.add_jigsaw("tower", x, 1, z, facing, pool="tower", target="gems:in", name="gems:in")
        pieces = editor.preview("tower", seed=1).pieces
        assert len(pieces) > 12
        assert not any(a.box.touches(b.box) for i, a in enumerate(pieces) for b in pieces[:i])

    def test_the_fallback_takes_over_at_the_end(self, editor):
        editor.create_piece("cap", 3, 3, 1)
        editor.add_jigsaw("cap", 1, 1, 0, "south", name="gems:hall")
        editor.create_pool("caps", "cap")
        editor.pool("hall").fallback = "caps"
        editor.set_structure("tower", steps=1)
        editor.add_jigsaw("hall", 1, 1, 0, "north", pool="hall", target="gems:hall")
        assert [p.piece_id for p in editor.preview("tower").pieces] == ["tower", "hall", "cap"]

    def test_decay(self, editor):
        editor.set_processors("ruin", Processor(ProcessorKind.DECAY, 0.5))
        editor.set_entry("tower", "tower", processors="ruin")
        assert 20 < len(editor.preview("tower").blocks) - 54 < 80

    def test_on_the_projects_own_land(self, editor):
        editor.session.project.terrain = Terrain(output=-1.0, sea_level=100)
        assert editor.preview("tower").pieces[0].box.low[1] == 99

    def test_underground(self, editor):
        editor.set_structure("tower", underground=True, height=-20)
        assert editor.preview("tower").pieces[0].box.low[1] == -21

    def test_locate(self, editor):
        spots = editor.locate("tower", seed=5)
        assert len(spots) == 4
        assert all(0 <= n % 16 < 10 for s in spots for n in s)

    def test_known_version_numbers(self):
        assert [McVersion(v).world_version for v in ("1.20", "1.20.1", "1.20.4", "1.21.3", "1.21.4")] == [3463, 3465, 3700, 4082, 4189]
        assert read_nbt(piece_nbt(StructurePiece("a"), McVersion("1.21.4")))["size"] == [5, 5, 5]
        assert Structure("a", "b").terrain == "beard_thin" and StructurePool("a").fallback == "minecraft:empty"
