"""Data and pictures for Minecraft 1.21.11 and 26.4.1. tests/try_packs.py and tests/try_window.py ask the game itself."""

import json
import re

import pytest

from full_project import make_full_project
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.nbt import read_nbt, write_nbt
from mcstudio.codegen.newer import loot_knows, loot_table, worldgen_files
from mcstudio.codegen.structure import read_piece, spot
from mcstudio.export.base import export_project
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.model.project import ModProject
from mcstudio.validate import validate

NEW = ["1.21.11", "26.4.1"]


@pytest.fixture(scope="module", params=["1.21.4", *NEW])
def packs(request, tmp_path_factory):
    out = tmp_path_factory.mktemp("packs")
    project = make_full_project(request.param)
    files = {}
    for target in ("datapack", "resourcepack"):
        root = export_project(project, target, out)
        files[target] = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    return request.param, files


def words(data) -> set[str]:
    if isinstance(data, dict):
        return {*data, *(w for v in data.values() for w in words(v))}
    return {w for d in data for w in words(d)} if isinstance(data, list) else set()


class TestPacks:
    def test_the_format(self, packs):
        version, files = packs
        now = [json.loads(files[target]["pack.mcmeta"].read_text())["pack"] for target in ("datapack", "resourcepack")]
        for pack in now:
            del pack["description"]
        assert now == {
            "1.21.4": [{"pack_format": 61}, {"pack_format": 46}],
            "1.21.11": [{"min_format": [94, 1], "max_format": [94, 1]}, {"min_format": [75, 0], "max_format": [75, 0]}],
            "26.4.1": [{"min_format": [129, 0], "max_format": [129, 0]}, {"min_format": [104, 0], "max_format": [104, 0]}],
        }[version]

    def test_every_egg_has_a_picture(self, packs):
        """The blank egg was gone, so all of them showed as the missing model."""
        version, files = packs
        eggs = [p for path, p in files["resourcepack"].items() if path.endswith("_spawn_egg.json") and "/models/" in path]
        assert eggs
        for egg in map(lambda p: json.loads(p.read_text()), eggs):
            if version == "1.21.4":
                assert egg == {"parent": "minecraft:item/template_spawn_egg"}
            else:
                name = egg["textures"]["layer0"].partition(":")[2]
                assert egg["parent"] == "minecraft:item/generated" and f"assets/fullmod/textures/{name}.png" in files["resourcepack"]

    def test_the_words_of_each_version(self, packs):
        version, files = packs
        folders = {path.split("/")[3] for path in files["datapack"] if "/worldgen/" in path}
        land = set().union(*(words(json.loads(p.read_text())) for path, p in files["datapack"].items() if "/worldgen/" in path))
        loot = set().union(*(words(json.loads(p.read_text())) for path, p in files["datapack"].items() if "/loot_table/" in path))
        newest = version == "26.4.1"
        assert ("feature" in folders, "configured_feature" in folders) == (newest, not newest)
        assert ("attributes" in land) == (version != "1.21.4") and ("preliminary_surface_level" in land) == (version == "1.21.11")
        assert bool({"Name", "Properties", "argument1", "firstOctave", "surface_rule"} & land) != newest
        assert bool({"conditions", "functions", "function"} & loot) != newest and ("modifier" in loot) == newest


class TestLand:
    def test_a_lake_goes_where_it_went_before(self):
        """26.4 puts a lake's middle where its corner was, and only a third as many found a good place."""
        files = {
            "worldgen/configured_feature/pond.json": {"type": "minecraft:lake", "config": {
                part: {"type": "minecraft:simple_state_provider", "state": {"Name": f"minecraft:{block}"}} for part, block in (("fluid", "lava"), ("barrier", "stone"))}},
            "worldgen/placed_feature/pond.json": {"feature": "gems:pond", "placement": [{"type": "minecraft:biome"}]},
        }
        done = worldgen_files(files, McVersion("26.4.1"))
        assert done["worldgen/placed_feature/pond.json"]["placement"] == [{"type": "minecraft:biome"}, {"type": "minecraft:offset", "x": 8, "y": 0, "z": 8}]
        assert done["worldgen/feature/pond.json"]["fluid"] == {"id": "minecraft:lava"}

    def test_older_versions_stay_as_they_were(self):
        files = {"worldgen/biome/x.json": {"effects": {"sky_color": 1}}}
        assert worldgen_files(files, McVersion("1.21.4")) is files
        assert worldgen_files(files, McVersion("1.21.11"))["worldgen/biome/x.json"]["attributes"] == {"minecraft:visual/sky_color": "#000001"}


class TestLoot:
    def test_one_condition_or_all_of_them(self):
        def table(*conditions):
            return loot_table({"type": "minecraft:block", "pools": [{"rolls": 1, "conditions": [{"condition": c} for c in conditions]}]}, McVersion("26.4.1"))["pools"][0]

        assert table("minecraft:survives_explosion") == {"rolls": 1, "condition": {"type": "minecraft:survives_explosion"}}
        assert table() == {"rolls": 1}
        assert table("minecraft:a", "minecraft:b")["condition"] == {"type": "minecraft:all_of", "terms": [{"type": "minecraft:a"}, {"type": "minecraft:b"}]}

    @pytest.mark.parametrize("version,name,steps", [
        ("1.21.11", "minecraft:map", []), ("26.4.1", "minecraft:filled_map", ["exploration_map", "filtered", "set_custom_data"]),
    ])
    def test_a_map_that_leads_somewhere_is_a_filled_one(self, version, name, steps):
        """Since 26.3 a plain map stays one, whatever is on it."""
        functions = [{"function": f"minecraft:{f}", **more} for f, more in (
            ("exploration_map", {"destination": "minecraft:village"}), ("set_custom_data", {"tag": "{a:1}"}))]
        table = {"type": "minecraft:chest", "pools": [{"rolls": 1, "entries": [
            {"type": "minecraft:item", "name": "minecraft:map", "functions": functions}, {"type": "minecraft:item", "name": "minecraft:map"}]}]}
        found, plain = loot_table(table, McVersion(version))["pools"][0]["entries"]
        assert found["name"] == name and plain["name"] == "minecraft:map"
        if version == "26.4.1":
            assert [m["type"].removeprefix("minecraft:") for m in found["modifier"]] == steps
            assert found["modifier"][1]["on_fail"]["item"] == "minecraft:map"

    def test_a_table_never_asks_what_it_cannot_know(self):
        """26.4 doesn't open the world otherwise."""
        asked = {"type": "minecraft:chest", "pools": [{"conditions": [{"condition": "minecraft:killed_by_player"}],
                                                       "functions": [{"function": "minecraft:copy_name"}, {"function": "minecraft:set_count"}]}]}
        assert loot_table(asked, McVersion("26.4.1"))["pools"] == [{
            "condition": {"type": "minecraft:random_chance", "chance": 0.0}, "modifier": [{"type": "minecraft:set_count"}]}]
        assert loot_table(asked, McVersion("1.21.11")) is asked

    @pytest.mark.parametrize("thing, types", [
        ("tool", "generic fishing archaeology vault advancement_location block shearing entity_interact block_interact enchanted_item"),
        ("block_entity", "generic advancement_location block block_interact container_process"),
        ("killer", "generic entity enchanted_damage"), ("player", "generic entity"),
    ])
    def test_what_each_table_knows(self, thing, types):
        """Read from LootContextParamSets in 26.4.1."""
        every = "empty chest selector equipment gift barter advancement_reward advancement_entity block_use enchanted_location enchanted_entity hit_block " + types
        every += " fishing entity archaeology vault shearing block generic container_process enchanted_damage"
        assert {t for t in every.split() if thing in loot_knows(f"minecraft:{t}")} == set(types.split())

    @pytest.mark.parametrize("version, fits", [("1.21.11", True), ("26.4.1", False)])
    def test_a_table_inside_a_table(self, version, fits):
        silk = LootEntry("gems:inner", entry_type=LootEntryType.TABLE)
        inner = LootTable("inner", "block", [LootPool(entries=[LootEntry("minecraft:stick", conditions=[LootCondition.SILK_TOUCH])])])
        project = ModProject("gems", "Gems", mc_version=version, loot_tables=[LootTable("chests/a", "chest", [LootPool(entries=[silk])]), inner])
        assert (not [p for p in validate(project) if "looks at the tool, but a chest table has none" in p.message]) == fits


def test_structures_that_the_newest_version_saved():
    """Its palettes have other words, or only a name, or a name without a key when others in the list have more to say."""
    blocks = [{"pos": [x, 0, 0], "state": x} for x in range(3)]
    old = [{"Name": "minecraft:oak_log", "Properties": {"axis": "y"}}, {"Name": "minecraft:stone"}, {"Name": "minecraft:dirt"}]
    new = [{"id": "minecraft:oak_log", "properties": {"axis": "y"}}, {"id": "minecraft:stone"}, {"": "minecraft:dirt"}]
    pieces = [read_piece("house", write_nbt({"size": [3, 1, 1], "entities": [], "palette": palette, "blocks": blocks})) for palette in (old, new)]
    assert pieces[0] == pieces[1] and pieces[0].blocks[spot(0, 0, 0)] == "minecraft:oak_log[axis=y]"
    names = write_nbt({"size": [1, 1, 1], "entities": [], "palette": ["minecraft:stone"], "blocks": blocks[:1]})
    assert read_nbt(names)["palette"] == ["minecraft:stone"] and read_piece("house", names).blocks[spot(0, 0, 0)] == "minecraft:stone"


@pytest.mark.parametrize("version", ["1.21.11", "26.4.1"])
class TestJava:
    """What only a real server and a real window told us. Both compiled without a word."""

    @pytest.fixture(params=["fabric", "neoforge", "forge"])
    def java(self, tmp_path, version, request):
        root = export_project(make_full_project(version), request.param, tmp_path)
        return lambda name: next(root.rglob(f"{name}.java")).read_text()

    def test_words_on_a_screen_can_be_seen(self, java, version):
        """A color without an opacity is see-through since 1.21.6."""
        colors = re.findall(r"graphics\.(?:text|drawString)\(.*, 0x([0-9A-F]+), false\);", java("GemPressScreen") + java("DialScreen"))
        assert len(colors) > 4 and all(len(c) == 8 and c.startswith("FF") for c in colors)

    def test_escape_leaves_a_text_field(self, java, version):
        """Escape isn't key 256 any more in 26.4."""
        assert "if (!event.isEscape() && " in java("GemPressScreen")

    def test_what_a_command_can_take(self, java, version):
        """26.4 stops at the start when it finds one of Brigadier's own."""
        assert ("com.mojang.brigadier.arguments" in java("FullmodCommands")) == (version == "1.21.11")

    def test_particles_show_their_own_picture(self, java, version):
        """The other layers cut their pieces out of the sheet with the blocks."""
        assert "return Layer.TRANSLUCENT;" in java("GemSparkParticle")


@pytest.mark.parametrize("version", NEW)
class TestNeoForge:
    @pytest.fixture
    def files(self, tmp_path, version):
        root = export_project(make_full_project(version), "neoforge", tmp_path)
        return lambda name: next(root.rglob(name)).read_text()

    def test_the_pack_has_the_number_for_data(self, files, version):
        """1.21.11 threw the whole pack.mcmeta away when it had the number for pictures in it."""
        pack, mc = json.loads(files("pack.mcmeta"))["pack"], McVersion(version)
        assert pack["min_format"] == pack["max_format"] == mc.data_pack_format

    def test_breaking_a_block_counts_once(self, files, version):
        """26.4 tells the player's side about it, too."""
        code = files("FullmodEvents.java")
        if version == "26.4.1":
            start = code.index("BreakBlockEvent event")
            assert "isClientSide()" in code[start:start + 300] and "(BreakEvent event)" not in code
        else:
            assert "(BreakEvent event)" in code

    def test_the_settings_file_keeps_its_name(self, files, version):
        """The kind of settings has another name in 26.4. The editor for server owners looks for the same file."""
        code = files("Fullmod.java")
        if version == "26.4.1":
            assert 'ModConfig.Type.LOCAL, FullmodConfig.SPEC, MOD_ID + "-common.toml"' in code
        else:
            assert "ModConfig.Type.COMMON, FullmodConfig.SPEC" in code

    def test_how_many_mobs_come_at_once(self, files, version):
        """26.4 has one number, or a range, where there used to be two."""
        spawners = json.loads(files("biome_modifier/spawn_nibbler.json"))["spawners"]
        one = spawners[0] if isinstance(spawners, list) else spawners
        assert ("count" in one) == (version == "26.4.1") == ("minCount" not in one)

    def test_what_the_player_sees_is_registered(self, files, version):
        code = files("FullmodClient.java")
        assert ("DependentDeferredRegister" in code) == (version == "26.4.1")
        assert ("RegisterMenuScreensEvent" in code) == (version != "26.4.1")


@pytest.mark.parametrize("version", NEW)
class TestForge:
    @pytest.fixture
    def files(self, tmp_path, version):
        root = export_project(make_full_project(version), "forge", tmp_path)
        return lambda name: next(root.rglob(name)).read_text()

    def test_classes_and_resources_go_together(self, files, version):
        """It compiled and built without this line, and then the game couldn't find the mod."""
        assert "net.minecraftforge.gradle.merge-source-sets=true" in files("gradle.properties")

    def test_the_pack_has_the_number_for_data(self, files, version):
        pack, mc = json.loads(files("pack.mcmeta"))["pack"], McVersion(version)
        assert pack["min_format"] == pack["max_format"] == mc.data_pack_format

    def test_mobs_come_in_a_list(self, files, version):
        """The real server refused one alone."""
        spawners = json.loads(files("biome_modifier/spawn_nibbler.json"))["spawners"]
        assert [s["type"] for s in spawners] == ["fullmod:nibbler"]
        assert ("count" in spawners[0]) == (version == "26.4.1") == ("minCount" not in spawners[0])

    def test_every_event_has_its_own_bus(self, files, version):
        code = files("Fullmod.java") + files("FullmodEvents.java") + files("FullmodAttachments.java") + files("FullmodClient.java")
        assert "RegisterCommandsEvent.BUS.addListener(FullmodCommands::register);" in code
        assert "IEventBus" not in code and "MinecraftForge" not in code and "EventPriority" not in code

    def test_generating_data(self, files, version):
        """Forge 26.4 stops at its own client registries, and at the mod's mobs, when it's asked the usual way."""
        assert "args '--mod', 'fullmod', '--all'" in files("build.gradle")
        assert ("VanillaRegistries::createWorldLookup" in files("FullmodDataGenerator.java")) == (version == "26.4.1")

    def test_what_minecraft_keeps_closed(self, tmp_path, version):
        """Only 26.4 needs it, and only for what the mod has."""
        project = make_full_project(version)
        project.add_loot_table(LootTable("chests/lost", "chest", [LootPool(entries=[LootEntry("minecraft:map", functions=[LootFunction.EXPLORATION_MAP])])]))
        root = export_project(project, "forge", tmp_path)
        opened = root / "src/main/resources/META-INF/accesstransformer.cfg"
        assert opened.exists() == ("accessTransformers" in (root / "build.gradle").read_text()) == (version == "26.4.1")
        if version == "26.4.1":
            assert "ParticleResources register(" in opened.read_text() and "SetItemFunction <init>(" in opened.read_text()


class TestQuilt:
    def test_it_is_the_same_mod_as_on_fabric(self, tmp_path):
        """Quilt runs Fabric's code, so what a real Fabric server and window told us counts for Quilt, too."""
        project = make_full_project("1.21.11")
        fabric, quilt = ({p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                         for root in (export_project(project, loader, tmp_path) for loader in ("fabric", "quilt")))
        different = {name for name in fabric.keys() | quilt.keys() if fabric.get(name) != quilt.get(name)}
        assert {name.split("/")[-1] for name in different} == {
            "build.gradle", "settings.gradle", "fabric.mod.json", "quilt.mod.json", "Fullmod.java"}
        assert json.loads(quilt["src/main/resources/quilt.mod.json"])["quilt_loader"]["entrypoints"] == json.loads(
            fabric["src/main/resources/fabric.mod.json"])["entrypoints"]

    @pytest.mark.parametrize("loader", ["fabric", "architectury"])
    def test_a_fabric_mod_starts_there_too(self, loader, tmp_path):
        """Quilt Loader 0.30.2 says it's Fabric Loader 0.19.5, and it turned our mods away for asking for the one we build with."""
        root = export_project(make_full_project("1.21.11"), loader, tmp_path)
        asked = json.loads(next(root.rglob("fabric.mod.json")).read_text())["depends"]["fabricloader"]
        assert tuple(map(int, asked.removeprefix(">=").split("."))) <= (0, 19, 5)

    def test_it_says_so_when_quilt_is_not_there_yet(self, tmp_path):
        """No Quilt Loader is new enough for Fabric API on 26.4.1. This one goes once there is one."""
        with pytest.raises(ValueError, match="26.4.1"):
            export_project(make_full_project("26.4.1"), "quilt", tmp_path)
