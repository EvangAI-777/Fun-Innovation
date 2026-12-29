"""Pictures on each side of a block, other looks for blocks, the colors of the world, and shaders."""

import json
import re

import pytest

from mcstudio.app import explorer
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.shaders import COLORS, FOG, filter_shaders
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.model import Block, BlockLook, BlockMaterial, ColorFilter, LookVariant, ModProject, Shader
from mcstudio.model.look import SIDES
from mcstudio.validate import validate, vanilla_names
from mcstudio.visual import BlockEditor, ColorEditor, EditSession, LookEditor, TextureEditor
from mcstudio.visual.look import FILTERS

MODS = [e for e in EXPORTERS if e != "datapack"]


@pytest.fixture
def session():
    session = EditSession(ModProject("gems", "Gems"))
    BlockEditor.create(session, "ruby_log", "log")
    return session


def read(folder, path):
    """One file of an export, wherever its loader keeps the assets."""
    found = [f for f in folder.rglob(path.rpartition("/")[2]) if f.as_posix().endswith(f"assets/{path}")]
    assert len(found) == 1, (path, found)
    return json.loads(found[0].read_text()) if path.endswith(".json") else found[0].read_text()


def messages(project):
    return [str(p) for p in validate(project)]


class TestSides:
    @pytest.mark.parametrize("target", MODS)
    def test_every_export_has_them(self, session, tmp_path, target):
        BlockEditor(session, "ruby_log").set_sides(ends="ruby_log_top", north="minecraft:block/oak_log")
        root = export_project(session.project, target, tmp_path)
        textures = read(root, "gems/models/block/ruby_log.json")["textures"]
        assert textures == {
            "particle": "gems:block/ruby_log", "up": "gems:block/ruby_log_top", "down": "gems:block/ruby_log_top", "north": "minecraft:block/oak_log",
            "south": "gems:block/ruby_log", "west": "gems:block/ruby_log", "east": "gems:block/ruby_log"}
        pictures = {p.name for p in root.rglob("textures/block/*.png")}
        assert pictures == {"ruby_log.png", "ruby_log_top.png"}

    def test_a_block_without_them_stays_the_same(self, session, tmp_path):
        root = export_project(session.project, "fabric", tmp_path)
        assert read(root, "gems/models/block/ruby_log.json") == {"parent": "minecraft:block/cube_all", "textures": {"all": "gems:block/ruby_log"}}

    def test_no_picture_that_nobody_sees(self, tmp_path):
        project = ModProject("gems", "Gems", blocks=[Block("dice", sides={s: f"dice_{s}" for s in SIDES})])
        root = export_project(project, "resourcepack", tmp_path)
        assert {p.stem for p in root.rglob("*.png")} == {f"dice_{s}" for s in SIDES}
        assert read(root, "gems/models/block/dice.json")["textures"]["particle"] == "gems:block/dice_north"

    def test_see_through_blocks_stay_see_through(self, tmp_path):
        project = ModProject("gems", "Gems", mc_version="1.21.4", blocks=[Block("lamp", transparent=True, sides={"up": "lamp_top"})])
        project.add_block_look(BlockLook("lamp", [LookVariant(sides={"up": "lamp_lid"})]))
        root = export_project(project, "neoforge", tmp_path)
        assert read(root, "gems/models/block/lamp.json")["render_type"] == read(root, "gems/models/block/looks/lamp_1.json")["render_type"] == "minecraft:cutout"

    def test_groups_and_taking_one_away(self, session):
        block = BlockEditor(session, "ruby_log")
        block.set_sides(around="bark", top="rings")
        assert block.block.sides == {"up": "rings", "north": "bark", "south": "bark", "west": "bark", "east": "bark"}
        block.set_sides(around=None)
        assert block.block.sides == {"up": "rings"}
        session.undo()
        assert len(block.block.sides) == 5
        with pytest.raises(ValueError, match="Unknown side"):
            block.set_sides(left="bark")

    def test_only_real_sides(self):
        with pytest.raises(ValueError, match="no side 'left'"):
            Block("a", sides={"left": "b"})

    @pytest.mark.parametrize("name, message", [
        ("minecraft:block/oak_log_tip", "Did you mean 'minecraft:block/oak_log_top'"), ("Ruby Log", "valid name"),
        ("minecraft:oak_log", "block folder"), ("nul", "Windows"), ("../../evil", "valid name"),
    ])
    def test_mistakes(self, name, message):
        problems = messages(ModProject("gems", "Gems", blocks=[Block("a", sides={"up": name})]))
        assert len(problems) == 1 and message in problems[0]

    def test_a_name_never_leaves_the_folder(self, tmp_path):
        project = ModProject("gems", "Gems", blocks=[Block("a", sides={"up": "../../../../../evil"})])
        with pytest.raises(ValueError):
            export_project(project, "fabric", tmp_path)

    def test_drawing_on_a_side_starts_from_the_usual_picture(self, session):
        TextureEditor.open(session, "block/ruby_log").start("planks", "#884422")
        usual = TextureEditor.open(session, "block/ruby_log").texture
        explorer.draw_side(session, "ruby_log", "up")
        assert session.project.get_block("ruby_log").sides == {"up": "ruby_log_top"}
        assert TextureEditor.open(session, "block/ruby_log_top").texture.pixels == usual.pixels
        session.undo()
        assert session.project.get_block("ruby_log").sides == {}

    @pytest.mark.parametrize("side", SIDES)
    def test_the_cube_turns_to_the_side(self, session, side):
        block = BlockEditor(session, "ruby_log")
        block.set_sides(**{s: f"p_{s}" for s in SIDES})
        for number, s in enumerate(SIDES):
            TextureEditor.open(session, f"block/p_{s}").start("plain", f"#{number * 40 + 40:02x}0000")
        editor = TextureEditor.open(session, f"block/p_{side}")
        shown = [t.texture_id for t in editor.around().values()]
        assert f"block/p_{side}" in shown and len(set(shown)) == 3
        assert len({color for _, color in editor.cube()}) == 3


class TestLooks:
    def test_minecrafts_own_blocks(self, session, tmp_path):
        LookEditor.open(session, "minecraft:quartz_pillar").for_every("axis", model="ruby_log")
        LookEditor.open(session, "minecraft:quartz_pillar").set(0, turn_x=90, turn_y=90)
        stone = LookEditor.open(session, "minecraft:stone")
        stone.add(model="minecraft:block/stone", weight=9)
        stone.add(sides={"all": "spots", "top": "minecraft:block/gold_block"}, uvlock=True)
        assert messages(session.project) == []
        root = export_project(session.project, "resourcepack", tmp_path)
        assert read(root, "minecraft/blockstates/quartz_pillar.json") == {"variants": {
            "axis=x": {"model": "gems:block/ruby_log", "x": 90, "y": 90}, "axis=y": {"model": "gems:block/ruby_log"}, "axis=z": {"model": "gems:block/ruby_log"}}}
        assert read(root, "minecraft/blockstates/stone.json") == {"variants": {"": [
            {"model": "minecraft:block/stone", "weight": 9}, {"model": "gems:block/looks/minecraft/stone_2", "uvlock": True}]}}
        cube = read(root, "gems/models/block/looks/minecraft/stone_2.json")["textures"]
        assert cube["up"] == "minecraft:block/gold_block" and cube["down"] == cube["particle"] == "gems:block/spots"

    def test_the_mods_own_block(self, session, tmp_path):
        look = LookEditor.open(session, "gems:ruby_log")
        look.add(turn_y=90)
        look.add(sides={"up": "nest"})
        root = export_project(session.project, "fabric", tmp_path)
        assert read(root, "gems/blockstates/ruby_log.json") == {"variants": {"": [
            {"model": "gems:block/ruby_log", "y": 90}, {"model": "gems:block/looks/ruby_log_2"}]}}
        assert read(root, "gems/models/block/looks/ruby_log_2.json")["textures"]["south"] == "gems:block/ruby_log"

    def test_the_order_of_a_state_does_not_matter(self, tmp_path):
        project = ModProject("gems", "Gems", block_looks=[BlockLook("minecraft:lever", [LookVariant("powered=true,face=wall"), LookVariant("face=wall,powered=true")])])
        for variant in project.block_looks[0].variants:
            variant.model = "minecraft:block/stone"
        states = read(export_project(project, "resourcepack", tmp_path), "minecraft/blockstates/lever.json")["variants"]
        assert list(states) == ["face=wall,powered=true"] and len(states["face=wall,powered=true"]) == 2

    def test_what_is_missing(self, session):
        look = LookEditor.open(session, "minecraft:oak_log")
        assert look.states == {"axis": ["x", "y", "z"]} and look.missing() == []
        look.add("axis=y", model="ruby_log")
        assert look.missing() == ["axis=x", "axis=z"]
        assert "no variant fits axis=x" in str(look.problems()[0])
        look.remove(0)
        assert session.project.block_looks == []
        with pytest.raises(ValueError, match="no number 0"):
            look.remove(0)

    @pytest.mark.parametrize("look, message", [
        (BlockLook("minecraft:oak_slab", [LookVariant("type=side", model="a")]), "Its states: type=top,bottom,double"),
        (BlockLook("minecraft:oak_door", [LookVariant("half=upper", model="a"), LookVariant("half=lower", model="a"), LookVariant("open=true", model="a")]), "more than one state fits"),
        (BlockLook("minecraft:dirt", [LookVariant(sides={"up": "x"})]), "no texture for down"),
        (BlockLook("minecraft:dirt", [LookVariant(model="minecraft:block/ston")]), "Did you mean 'minecraft:block/stone'"),
        (BlockLook("minecraft:dirt", [LookVariant(model="b")]), "isn't one of this mod's blocks"),
        (BlockLook("minecraft:chest", [LookVariant(model="a")]), "draws this block with code"),
        (BlockLook("stone", [LookVariant()]), "Did you mean 'minecraft:stone'"),
        (BlockLook("minecraft:dirt"), "no variants"),
        (BlockLook("minecraft:dirt", [LookVariant(model="a", sides={"up": "x"})]), "sides do nothing"),
    ])
    def test_mistakes(self, look, message):
        project = ModProject("gems", "Gems", blocks=[Block("a")], block_looks=[look])
        assert any(message in problem for problem in messages(project)), messages(project)

    @pytest.mark.parametrize("values", [dict(state="axis"), dict(state="a=b,a=c"), dict(turn_x=45), dict(weight=0), dict(sides={"left": "a"})])
    def test_impossible_looks(self, values):
        with pytest.raises(ValueError):
            LookVariant(**values)

    def test_one_look_for_each_block(self, session):
        session.project.add_block_look(BlockLook("ruby_log"))
        with pytest.raises(ValueError, match="Duplicate"):
            session.project.add_block_look(BlockLook("gems:ruby_log"))


class TestOnTopOfMinecraft:
    """On 1.20.4 NeoForge puts the mods' files under Minecraft's. Every repainted block kept its old look, and only the real window showed it."""

    CHANGES = {
        "a look": lambda p: p.add_block_look(BlockLook("minecraft:gold_block", [LookVariant(sides={"all": "crate"})])),
        "the colors": lambda p: setattr(p, "color_filter", ColorFilter(saturation=0)),
        "a shader": lambda p: p.add_shader(Shader("core/rendertype_solid.fsh", "void main() {}")),
    }

    def packs(self, project, loader, folder):
        root = export_project(project, loader, folder)
        starts = [f for f in root.rglob("*.java") if "Packs.register(modEventBus);" in f.read_text()]
        found = list(root.rglob("*Packs.java"))
        assert len(starts) == len(found)  # a pack that nobody registers does nothing
        return [f.read_text() for f in found]

    @pytest.mark.parametrize("loader", ["neoforge", "architectury"])
    @pytest.mark.parametrize("change", CHANGES)
    def test_on_1_20_4(self, tmp_path, loader, change):
        project = ModProject("gems", "Gems", mc_version="1.20.4")
        self.CHANGES[change](project)
        (code,) = self.packs(project, loader, tmp_path)
        assert "Pack.Position.TOP" in code and 'Set.of("minecraft")' in code
        # Not by the mod's ID: in a started Architectury project the shared files belong to another one
        assert "Gems.class.getModule().getName()" in code and "getModFileById(Gems.MOD_ID)" not in code

    def test_only_where_it_is_needed(self, tmp_path):
        own = ModProject("gems", "Gems", mc_version="1.20.4")
        own.add_block(Block("crate"))
        own.add_block_look(BlockLook("crate", [LookVariant(sides={"all": "crate"})]))
        assert not self.packs(own, "neoforge", tmp_path / "own")
        for loader, version in (("neoforge", "1.21.3"), ("neoforge", "1.21.11"), ("forge", "1.20.4"), ("fabric", "1.20.4")):
            project = ModProject("gems", "Gems", mc_version=version)
            self.CHANGES["the colors"](project)
            assert not self.packs(project, loader, tmp_path / loader / version)


class TestColors:
    def test_all_ready_made_ones(self, session):
        colors = ColorEditor(session)
        for name in FILTERS:
            colors.use(name)
            assert colors.filter == FILTERS[name]
            assert re.fullmatch("#[0-9a-f]{6}", colors.shade("#7fb238"))
        colors.reset()
        assert session.project.color_filter is None and colors.shade("#7fb238") == "#7fb238"

    def test_what_they_do(self):
        assert ColorFilter().shade((12, 200, 77)) == (12, 200, 77)
        assert len(set(ColorFilter(saturation=0).shade((12, 200, 77)))) == 1
        assert ColorFilter(tint="#ff0000").shade((255, 255, 255)) == (255, 0, 0)
        assert ColorFilter(saturation=0, tint="#70ff80").shade((255, 255, 255)) == (112, 255, 128)
        assert {c for i in range(256) for c in ColorFilter(steps=3).shade((i, i, i))} == {0, 128, 255}

    @pytest.mark.parametrize("values", [dict(saturation=-1), dict(contrast=9), dict(tint="red"), dict(steps=1), dict(steps=99)])
    def test_impossible_ones(self, values):
        with pytest.raises(ValueError):
            ColorFilter(**values)

    @pytest.mark.parametrize("version, distance", [
        ("1.20.1", "mat4 modelViewMat, vec3 pos, int shape"), ("1.20.4", "mat4 modelViewMat, vec3 pos, int shape"),
        ("1.20.6", "vec3 pos, int shape"), ("1.21.4", "vec3 pos, int shape"),
    ])
    def test_the_shader_has_everything_that_minecrafts_has(self, version, distance):
        code = filter_shaders(ColorFilter(steps=4), McVersion(version))[FOG]
        assert f"float fog_distance({distance})" in code
        assert "#define linear_fog(color, distance, start, end, fog)" in code
        assert "float linear_fog_fade(float vertexDistance, float fogStart, float fogEnd)" in code
        assert code.startswith("#version 150") and code.count("{") == code.count("}")

    @pytest.mark.parametrize("version", ["1.20.1", "1.20.4", "1.21.3", "1.21.4"])
    def test_every_file_is_one_of_minecrafts(self, version):
        """Otherwise the game would never load it."""
        files = filter_shaders(ColorFilter(), McVersion(version))
        assert files.keys() <= vanilla_names("shader", version)
        for path, code in files.items():
            assert code.startswith("#version 150") and code.count("{") == code.count("}") and code.count("(") == code.count(")"), path

    @pytest.mark.parametrize("version", ["1.21.11", "26.4.1"])
    def test_the_newest_files(self, version):
        files = filter_shaders(ColorFilter(steps=4), McVersion(version))
        assert files.keys() - {COLORS} <= vanilla_names("shader", version)
        assert "studio_colors" in files[COLORS] and "#define apply_fog(" in files[FOG]
        for path, code in files.items():
            assert code.count("{") == code.count("}") and code.count("(") == code.count(")"), path
            assert ("#version 330" in code) == (version == "1.21.11" or path.startswith("core/")), path
            assert ("#moj_import" in code) == (version == "1.21.11" and path != COLORS), path

    def test_only_shaders_with_fog_name_it(self):
        """26.4.1 draws nothing at all when another one does."""
        files = filter_shaders(ColorFilter(), McVersion("26.4.1"))
        without = {"stars", "position_tex", "position_color", "position_tex_color", "world_border", "sky_occluder"}
        assert {path[5:-4] for path, code in files.items() if path.endswith(".fsh") and "fog.glsl" not in code} == without
        assert "FogColor" not in files[COLORS]

    def test_the_shader_does_what_the_preview_shows(self):
        """The shader's lines, worked out in Python."""
        look = ColorFilter(0.4, 1.3, 1.1, "#ffd0a0", 6)
        code = filter_shaders(look, McVersion("1.21.4"))[FOG]
        light = [float(x) for x in re.search(r"0\.0, 1\.0\) \* vec3\((.*?)\)", code)[1].split(", ")]
        saturation, contrast = (float(re.search(p, code)[1]) for p in (r"color, ([\d.]+)\)", r"\* ([\d.]+) \+ 0\.5, 0"))
        steps = float(re.search(r"color \* ([\d.]+) \+ 0\.5\) /", code)[1])
        for color in ((12, 200, 77), (255, 255, 255), (90, 30, 200)):
            seen = [c / 255 * 1.1 for c in color]
            gray = sum(c * k for c, k in zip(seen, (0.299, 0.587, 0.114)))
            seen = [min(1, max(0, (gray * (1 - saturation) + c * saturation - 0.5) * contrast + 0.5)) * k for c, k in zip(seen, light)]
            seen = [int(c * steps + 0.5) / steps for c in seen]
            assert tuple(round(c * 255) for c in seen) == look.shade(color)

    def test_as_properties_of_the_mod(self, session):
        explorer.set_property(session, None, 0, "color_saturation", "0.5")
        assert session.project.color_filter.saturation == 0.5
        shown = {p.name: p.text for p in explorer.properties(session.project)}
        assert shown["color_saturation"] == "0.5" and shown["color_tint"] == "#ffffff"


class TestShaders:
    @pytest.mark.parametrize("target", MODS)
    def test_every_export_has_them(self, session, tmp_path, target):
        session.project.color_filter = ColorFilter(saturation=0)
        session.project.add_shader(Shader("core/rendertype_solid.fsh", "#version 150\n// mine\n"))
        session.project.add_shader(Shader("gems:include/shine.glsl", "// shine\n"))
        root = export_project(session.project, target, tmp_path)
        assert "studio_colors" in read(root, "minecraft/shaders/include/fog.glsl")
        assert "// mine" in read(root, "minecraft/shaders/core/rendertype_solid.fsh")
        assert "// shine" in read(root, "gems/shaders/include/shine.glsl")

    @pytest.mark.parametrize("name", ["core/a.png", "../a.fsh", "/a.fsh", "a b.fsh", "Core/A.fsh"])
    def test_names(self, name):
        with pytest.raises(ValueError):
            Shader(name)

    @pytest.mark.parametrize("shader, message", [
        (Shader("core/rendertype_soled.fsh", "x"), "has no shader with this name"), (Shader("core/rendertype_solid.fsh"), "is empty"),
        (Shader("core/rendertype_solid.json", "{"), "isn't valid JSON"), (Shader("include/fog.glsl", "x"), "Use one of the two"),
    ])
    def test_mistakes(self, shader, message):
        project = ModProject("gems", "Gems", shaders=[shader], color_filter=ColorFilter(steps=4))
        assert any(message in problem for problem in messages(project)), messages(project)


def test_everything_comes_back_from_a_file(session, tmp_path):
    BlockEditor(session, "ruby_log").set_sides(top="rings")
    LookEditor.open(session, "minecraft:stone").add(sides={"all": "spots"}, turn_y=180, uvlock=True, weight=3)
    ColorEditor(session).use("comic")
    session.project.add_shader(Shader("core/rendertype_solid.fsh", "x"))
    again = ModProject.load(session.project.save(tmp_path / "gems.json"))
    assert again.to_dict() == session.project.to_dict() and again.color_filter == FILTERS["comic"]


def test_a_new_picture_never_takes_one_that_is_in_use(session):
    BlockEditor.create(session, "stone_look")
    BlockEditor.create(session, "bench").set_sides(top="gems:block/stone_look_2", bottom="ruby_log_top")
    explorer.add_look(session, "minecraft:stone", explorer.NEW_PICTURE)
    explorer.draw_side(session, "ruby_log", "up")
    assert session.project.block_looks[0].variants[0].sides == {"all": "stone_look_3"}
    assert session.project.get_block("ruby_log").sides == {"up": "ruby_log_top_2"}


def test_a_new_look_from_the_window(session):
    explorer.add_look(session, "minecraft:stone", explorer.NEW_PICTURE)
    explorer.add_look(session, "minecraft:stone", explorer.NEW_PICTURE)
    explorer.add_look(session, "minecraft:stone", "ruby_log")
    variants = session.project.block_looks[0].variants
    assert [v.sides or v.model for v in variants] == [{"all": "stone_look"}, {"all": "stone_look_2"}, "ruby_log"]
    assert messages(session.project) == []
