"""The density function graph: the model, its files, the validator, the editor and the preview.

Whether the preview shows what Minecraft really generates is up to a real server, in ``ServerChecks.java``. The numbers
in TestPreview come from there.
"""

import json

import pytest
from full_project import make_full_project

from mcstudio.export.base import export_project
from mcstudio.model import Biome, Block, DensityNode, ModProject, Noise, NodeKind, PlacedFeature, Terrain
from mcstudio.validate import ERROR, WARNING, validate
from mcstudio.visual import EditSession, TerrainEditor
from mcstudio.visual.terrain import PRESETS, TerrainPreview, spline


@pytest.fixture
def project():
    project = ModProject("gems", "Gems")
    project.add_biome(Biome("ruby_hills"))
    return project


@pytest.fixture
def editor(project):
    editor = TerrainEditor(EditSession(project))
    editor.start("hills")
    return editor


def files_of(project, tmp_path, loader="datapack"):
    out = export_project(project, loader, tmp_path)
    folder = next(out.rglob("worldgen"))
    return {p.relative_to(folder).as_posix(): json.loads(p.read_text()) for p in folder.rglob("*.json")}, out


def test_save_files(editor, tmp_path):
    project = editor.session.project
    editor.start("caves")
    project.save(tmp_path / "gems.json")
    assert ModProject.load(tmp_path / "gems.json").terrain == project.terrain


def test_nodes_check_their_parts():
    with pytest.raises(ValueError, match="no input 'c'. It has: a, b"):
        DensityNode("x", NodeKind.ADD, {"c": 1})
    with pytest.raises(ValueError, match="no setting 'speed'"):
        DensityNode("x", NodeKind.NOISE, settings={"speed": 1})
    with pytest.raises(ValueError, match="Invalid node name"):
        DensityNode("Big Hill", NodeKind.ADD)


class TestFiles:
    def test_hills(self, editor, tmp_path):
        files, out = files_of(editor.session.project, tmp_path)
        assert files["density_function/land.json"] == {"type": "minecraft:add", "argument1": "gems:height", "argument2": "gems:strength"}
        assert files["density_function/strength.json"]["type"] == "minecraft:mul"
        settings = files["noise_settings/gems.json"]
        assert settings["noise_router"]["final_density"]["argument"]["argument"] == "gems:land"
        assert json.loads(next(out.rglob("dimension/gems.json")).read_text())["generator"]["settings"] == "gems:gems"

    def test_without_terrain_it_is_the_overworld(self, project, tmp_path):
        files, out = files_of(project, tmp_path)
        assert not any(f.startswith(("density_function", "noise")) for f in files)
        assert json.loads(next(out.rglob("dimension/gems.json")).read_text())["generator"]["settings"] == "minecraft:overworld"

    def test_own_blocks_and_noises(self, editor, tmp_path):
        editor.session.project.add_block(Block("marble"))
        editor.start("islands")
        editor.set_world(block="marble")
        files, out = files_of(editor.session.project, tmp_path, "fabric")
        assert json.loads(next(out.rglob("stone_ore_replaceables.json")).read_text())["values"] == ["gems:marble"]
        assert files["noise/lump.json"] == {"firstOctave": -6, "amplitudes": [1.0, 0.5]}
        assert files["density_function/lumps.json"]["noise"] == "gems:lump"
        assert files["noise_settings/gems.json"]["default_block"] == {"Name": "gems:marble"}
        assert files["noise_settings/gems.json"]["default_fluid"] == {"Name": "minecraft:air"}

    def test_a_clamp_holds_what_it_needs(self, editor, tmp_path):
        """Minecraft takes a file's name everywhere but there."""
        editor.add("clamp", "limits", min=-0.5)
        editor.connect("land", "limits")
        editor.set_output("limits")
        files, _ = files_of(editor.session.project, tmp_path)
        assert files["density_function/limits.json"] == {
            "type": "minecraft:clamp", "input": files["density_function/land.json"], "min": -0.5, "max": 1.0,
        }

    def test_loose_nodes_stay_out(self, editor, tmp_path):
        editor.add("noise", "spare")
        assert "density_function/spare.json" not in files_of(editor.session.project, tmp_path)[0]


class TestValidation:
    def test_presets_and_the_big_test_mod(self, project):
        for name in PRESETS:
            editor = TerrainEditor(EditSession(project))
            editor.start(name)
            assert editor.problems() == [], name
        assert {n.kind for n in make_full_project("1.21.4").terrain.nodes} == set(NodeKind)

    @pytest.mark.parametrize("change, message", [
        (lambda t: t.nodes[-1].inputs.update(a="nothing"), "node 'land' is connected to 'nothing', which doesn't exist"),
        (lambda t: setattr(t, "output", "gone"), "output is connected to 'gone'"),
        (lambda t: t.nodes[3].inputs.update(b="land"), "goes round in a circle"),
        (lambda t: t.nodes.append(DensityNode("land", NodeKind.ADD)), "more than one node called 'land'"),
        (lambda t: t.nodes.append(DensityNode("spare", NodeKind.ADD)), "'spare' isn't connected to the output"),
        (lambda t: t.nodes[1].settings.update(noise="minecraft:loud"), "there is no noise 'minecraft:loud'"),
        (lambda t: t.nodes[1].settings.update(xz_scale="big"), "xz_scale must be a number"),
        (lambda t: t.nodes[1].settings.update(y_scale=1.0), "remembers one value for all heights, but 'bumps' changes"),
        (lambda t: t.nodes[0].settings.update(from_y=144), "from_y and to_y are the same"),
        (lambda t: t.nodes[0].settings.update(to_y=9999), "to_y must be a whole number from -4064"),
        (lambda t: t.nodes.append(DensityNode("c", NodeKind.CLAMP, settings={"min": 2})), "min is above max"),
        (lambda t: t.nodes.append(DensityNode("c", NodeKind.SPLINE, settings={"points": [[1, 0, 0], [0, 0, 0]]})), "from the lowest input"),
        (lambda t: t.nodes.append(DensityNode("c", NodeKind.SPLINE, settings={"points": [[1, 0]]})), "a list of [input, output, slope]"),
        (lambda t: t.noises.append(Noise("own", -6, [])), "needs a list of numbers"),
        (lambda t: setattr(t, "sea_level", 900), "sea_level must be"),
        (lambda t: setattr(t, "block", "minecraft:stoone"), "Did you mean 'minecraft:stone'"),
        (lambda t: setattr(t, "fluid", "minecraft:sand"), "isn't a fluid"),
        (lambda t: setattr(t, "output", 1), "the world is all ground"),
    ])
    def test_problems(self, editor, change, message):
        change(editor.terrain)
        assert any(message in p.message for p in editor.problems()), editor.problems()

    def test_a_cache_2d_needs_one_value_for_all_heights(self, editor):
        """Which height Minecraft would remember depends on what uses the cache, so nobody can say what the land looks like."""
        terrain = editor.terrain
        terrain.nodes += [DensityNode("once", NodeKind.CACHE_2D, {"input": "height"}), DensityNode("both", NodeKind.ADD, {"a": "once", "b": "land"})]
        terrain.output = "both"
        assert [p.severity for p in editor.problems() if "'height' changes with height. Use a flat_cache" in p.message] == [ERROR]
        with pytest.raises(ValueError, match="can't show 'once'"):
            editor.preview().column(0, 0)
        terrain.nodes += [DensityNode("level", NodeKind.FLAT_CACHE, {"input": "height"})]
        terrain.get_node("once").inputs["input"] = "level"
        assert [p.severity for p in editor.problems()] == [WARNING]
        assert len(editor.preview().column(0, 0)) == 384

    def test_ores_need_stone(self, editor):
        editor.set_world(block="minecraft:calcite")
        assert editor.problems() == []
        editor.session.project.biomes[0].features.append(PlacedFeature("ruby_ore"))
        assert ["only puts ores in stone" in p.message for p in editor.problems()] == [True]

    def test_needs_a_biome(self, editor):
        editor.session.project.biomes.clear()
        assert any("once it has a biome" in p.message for p in validate(editor.session.project))


class TestEditor:
    def test_build_a_graph(self, project):
        editor = TerrainEditor(EditSession(project))
        with pytest.raises(ValueError, match="no terrain yet"):
            editor.terrain
        editor.start("hills")
        editor.set_noise("ridge", -5, [1.0, 1.0])
        assert editor.add("noise", noise="ridge").node_id == "noise"
        assert editor.add(NodeKind.NOISE).node_id == "noise_2"
        editor.add("max", "top")
        editor.connect("land", "top", "a")
        editor.connect("noise", "top", "b")
        editor.remove("noise_2")
        editor.set_output("top")
        assert editor.problems() == []

    def test_no_circles(self, editor):
        with pytest.raises(ValueError, match="round in a circle"):
            editor.connect("land", "strength", "a")
        with pytest.raises(ValueError, match="round in a circle"):
            editor.connect("land", "land", "a")

    def test_rename_and_remove_follow_the_wires(self, editor):
        editor.rename("strength", "bump_size")
        assert editor.node("land").inputs["b"] == "bump_size"
        editor.rename("land", "ground")
        assert editor.terrain.output == "ground"
        editor.remove("bump_size")
        assert editor.node("ground").inputs["b"] == 0.0
        for _ in range(3):
            editor.session.undo()
        assert editor.terrain == Terrain.from_dict(PRESETS["hills"].to_dict())

    def test_dragging_is_one_step(self, editor):
        for value in (0.1, 0.2, 0.3):
            editor.set("bumps", drag="scale", xz_scale=value)
        editor.session.undo()
        assert editor.node("bumps").setting("xz_scale") == 0.5

    def test_presets_stay_as_they_are(self, editor):
        editor.set("height", from_y=30)
        editor.start("hills")
        assert editor.node("height").setting("from_y") == 8

    def test_mistakes(self, editor):
        for wrong in (
            lambda: editor.start("moon"), lambda: editor.add("wobble"), lambda: editor.add("add", "land"), lambda: editor.node("x"),
            lambda: editor.connect("height", "bumps"), lambda: editor.connect("x", "land", "a"), lambda: editor.set("land", value=1),
            lambda: editor.set_output("x"), lambda: editor.set_world(color="red"), lambda: editor.rename("land", "height"),
        ):
            with pytest.raises(ValueError):
                wrong()


class TestPreview:
    def test_the_same_seed_gives_the_same_land(self, editor):
        assert editor.cross_section(0, 40, seed=5) == editor.cross_section(0, 40, seed=5) != editor.cross_section(0, 40, seed=6)

    def test_cross_section(self, editor):
        rows = editor.cross_section(0, 32, seed=5, step=2)
        assert len(rows) == 192 and {len(r) for r in rows} == {16}
        assert set(rows[0]) == {" "} and set(rows[-1]) == {"#"}

    def test_columns(self, project):
        terrain = Terrain([DensityNode("up", NodeKind.Y_GRADIENT, settings={"from_y": -60, "to_y": 0, "from_value": 1.0, "to_value": -1.0})], "up")
        preview = TerrainPreview(terrain, "gems")
        assert preview.surface(0, 0) == -31
        assert preview.column(3, 3) == "#" * 34 + "~" * 93 + " " * 257
        terrain.nodes[0].settings["from_value"] = -1.0
        empty = TerrainPreview(terrain, "gems")
        assert empty.surface(0, 0) is None
        assert empty.column(0, 0).startswith("L" * 10 + "~")

    def test_own_noise_by_its_full_name(self):
        def surfaces(noise):
            project = ModProject("gems", "Gems")
            project.terrain = Terrain([DensityNode("n", NodeKind.NOISE, settings={"noise": noise})], "n", noises=[Noise("lump", -5, [1.0])])
            preview = TerrainPreview(project.terrain, "gems", 5)
            return [p.message for p in validate(project) if "noise" in p.message], [preview.column(x, 0) for x in range(0, 60, 20)]
        assert surfaces("gems:lump") == surfaces("lump")
        project = ModProject("gems", "Gems")
        project.terrain = Terrain([DensityNode("n", NodeKind.NOISE, settings={"noise": "gems:nope"})], "n")
        assert any("no noise 'gems:nope'" in p.message for p in validate(project))

    def test_spline(self):
        points = [[0.0, 0.0, 0.0], [1.0, 1.0, 0.0]]
        assert [spline(points, at) for at in (-5, 0, 0.5, 1, 9)] == [0, 0, 0.5, 1, 1]
        assert spline([[0.0, 1.0, 2.0]], 3) == 7

    def test_circles_dont_hang(self, editor):
        editor.node("strength").inputs["b"] = "land"
        with pytest.raises(ValueError, match="round in a circle: land -> strength -> land"):
            editor.preview()
