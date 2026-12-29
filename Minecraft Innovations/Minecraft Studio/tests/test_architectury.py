"""Tests for the Architectury exporter, which makes one project with a module for each loader."""

import json
import re

import pytest
from full_project import make_full_project
from mcstudio.codegen.java import USED_CLASSES
from mcstudio.codegen.worldgen import unique_features
from mcstudio.export.architectury import ArchitecturyExporter
from mcstudio.export.base import export_project
from mcstudio.model.block import Block
from mcstudio.model.event import EventHandler, EventPriority, EventType
from mcstudio.model.item import Item
from mcstudio.model.loot import LootEntry, LootFunction, LootPool, LootTable
from mcstudio.model.project import ModProject

VERSIONS = list(ArchitecturyExporter.versions)
PACKAGE = "src/main/java/com/fullmod/fullmod"


@pytest.fixture(scope="module")
def exports(tmp_path_factory):
    out = tmp_path_factory.mktemp("exports")
    return {v: export_project(make_full_project(v), "architectury", out / v) for v in VERSIONS}


def _small(tmp_path, **kwargs):
    project = ModProject(mod_id="tiny", name="Tiny", **kwargs)
    project.add_item(Item("pebble"))
    return project, lambda: export_project(project, "architectury", tmp_path)


def _loaders(version):
    return ["fabric", "neoforge"] + (["forge"] if version == "1.20.4" else [])


@pytest.mark.parametrize("version", VERSIONS)
class TestEveryVersion:
    def test_modules(self, exports, version):
        root = exports[version]
        settings = (root / "settings.gradle").read_text()
        assert re.findall(r"include '(\w+)'", settings) == ["common", *_loaders(version)]
        assert {p.parent.name for p in root.glob("*/build.gradle")} == {"common", *_loaders(version)}
        for loader in _loaders(version):
            assert f"'{loader}'" in (root / "common/build.gradle").read_text()
            assert f"dev.architectury:architectury-{loader}:" in (root / loader / "build.gradle").read_text()
        for loader in _loaders(version)[1:]:
            assert (root / loader / "gradle.properties").read_text() == f"loom.platform={loader}\n"

    def test_shared_code_uses_no_loader(self, exports, version):
        """What a loader brings doesn't exist on the others, so code that needs it breaks there."""
        for path in (exports[version] / "common").rglob("*.java"):
            assert not re.search(r"net\.(fabricmc|minecraftforge|neoforged)\b", path.read_text()), path.name

    def test_modules_only_have_what_their_loader_needs(self, exports, version):
        root = exports[version]
        for loader, label in zip(_loaders(version), ("Fabric", "NeoForge", "Forge")):
            names = {p.name for p in (root / loader).rglob("*.java")}
            # 26.4 reads brewing from data
            brewing = set() if version == "26.4.1" else {"FullmodBrewing.java"}
            assert names == {f"Fullmod{label}.java", f"Fullmod{label}Particles.java", "FullmodAttachmentsImpl.java"} | brewing | (
                {"FullmodFabricClient.java", "FullmodFabricBiomes.java", "FullmodDataGenerator.java"} if loader == "fabric"
                else {"FullmodPacks.java"} if (loader, version) == ("neoforge", "1.20.4") else set()
            )
            code = (root / loader / PACKAGE / loader / f"Fullmod{label}.java").read_text()
            assert "Fullmod.init();" in code
            data = {p.parent.name for p in (root / loader / "src/main/resources/data").rglob("*.json")}
            assert data == (set() if loader == "fabric" else {"biome_modifier"})
            assert not (root / loader / "src/main/resources/assets").exists()

    def test_forge_runs_get_no_library_twice_or_by_half(self, exports, version):
        for loader in _loaders(version):
            gradle = (exports[version] / loader / "build.gradle").read_text()
            assert ("ClientRuntimeLibraries.extendsFrom configurations.minecraftNatives" in gradle) == (loader == "forge")
            assert ("runtimeClasspath.extendsFrom common" in gradle) == (loader != "forge")

    def test_biomes_change_the_same_way_everywhere(self, exports, version):
        """Architectury's own API for this does nothing on NeoForge, so each loader's module has to do it."""
        root, mod = exports[version], make_full_project(version)
        code = (root / "fabric" / PACKAGE / "fabric/FullmodFabricBiomes.java").read_text()
        features = {f.feature_id for f in unique_features(mod.biomes)}
        spawning = {e.entity_id for e in mod.entities if e.spawn_rules}
        assert features and set(re.findall(r'MOD_ID, "(\w+)"', code)) == features
        assert spawning and {m.lower() for m in re.findall(r"FullmodEntities\.(\w+)\.get", code)} == spawning
        for loader in _loaders(version)[1:]:
            # A mob with both biomes and tags takes two files
            names = {p.stem.removesuffix("_2") for p in (root / loader).rglob("biome_modifier/*.json")}
            assert names == {f"add_{f}" for f in features} | {f"spawn_{e}" for e in spawning}
        for path in root.rglob("*.java"):
            assert "dev.architectury.registry.level.biome" not in path.read_text()

    def test_each_attachment_has_its_other_half(self, exports, version):
        getter = re.compile(r"public static \w+ (get\w+\(\w+ target\))")
        shared = (exports[version] / "common" / PACKAGE / "FullmodAttachments.java").read_text()
        wanted = getter.findall(shared)
        assert wanted and shared.count("@ExpectPlatform") == len(wanted)
        for loader in _loaders(version):
            code = (exports[version] / loader / PACKAGE / loader / "FullmodAttachmentsImpl.java").read_text()
            assert f"package com.fullmod.fullmod.{loader};" in code and getter.findall(code) == wanted

    def test_metadata_asks_for_architectury(self, exports, version):
        root, needed = exports[version], ArchitecturyExporter.versions[version]["architectury"]
        fabric = json.loads((root / "fabric/src/main/resources/fabric.mod.json").read_text())
        assert fabric["depends"]["architectury"] == f">={needed}"
        assert fabric["entrypoints"] == {
            "main": ["com.fullmod.fullmod.fabric.FullmodFabric"],
            "client": ["com.fullmod.fullmod.fabric.FullmodFabricClient"],
            "fabric-datagen": ["com.fullmod.fullmod.fabric.FullmodDataGenerator"],
        }
        for loader in _loaders(version)[1:]:
            toml = next((root / loader).rglob("*mods.toml")).read_text()
            assert f'modId="architectury"\n{"type=" if loader == "neoforge" else "mandatory="}' in toml
            assert f'versionRange="[{needed},)"' in toml

    def test_access_widener_only_where_the_game_needs_one(self, exports, version):
        root, modern = exports[version], version != "1.20.4"
        found = [p.relative_to(root).as_posix() for p in root.rglob("*.accesswidener")]
        assert found == (["fabric/src/main/resources/fullmod.accesswidener"] if modern else [])
        assert ("accessWidenerPath" in (root / "common/build.gradle").read_text()) == modern
        assert ("accessWidenerPath" in (root / "fabric/build.gradle").read_text()) == modern
        assert ("accessWidener" in json.loads((root / "fabric/src/main/resources/fabric.mod.json").read_text())) == modern

    def test_a_treasure_map_opens_what_it_needs(self, version, tmp_path):
        """Fabric's and NeoForge's own libraries open it, and shared code sees neither."""
        project = make_full_project(version)
        project.add_loot_table(LootTable("chests/lost", "chest", [LootPool(entries=[LootEntry("minecraft:map", functions=[LootFunction.EXPLORATION_MAP])])]))
        root = export_project(project, "architectury", tmp_path)
        opened = "".join(p.read_text() for p in root.rglob("*.accesswidener"))
        assert ("SetItemFunction <init>" in opened) == (version == "26.4.1")
        assert ("BlockEntityType <init>" in opened) == (version != "1.20.4")

    def test_java_is_balanced_and_its_imports_are_known(self, exports, version):
        for path in exports[version].rglob("*.java"):
            code = path.read_text()
            bare = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
            for opening, closing in ("{}", "()"):
                assert bare.count(opening) == bare.count(closing), path.name
            imports = re.findall(r"^import (.*);", code, re.M)
            assert len(imports) == len(set(imports)), path.name
            # The data generation has a package of its own, where the mod's names can't get in the way
            assert "DataGenerator" in path.name or path.parent.name == "datagen" or {
                i.rsplit(".", 1)[1] for i in imports if not i.startswith("com.fullmod")} <= USED_CLASSES, path.name


class TestRepositories:
    def test_groups_are_only_looked_for_where_they_are(self, exports):
        """Maven Central stops answering when Gradle keeps asking it for things it doesn't have."""
        gradle = (exports["1.21.4"] / "build.gradle").read_text()
        assert r"includeGroupByRegex(groupName.replace('.', '\\.') + '(\\.[a-z-]+)?')" in gradle
        pattern = re.compile(re.escape("net.neoforged") + r"(\.[a-z-]+)?")
        assert pattern.fullmatch("net.neoforged") and pattern.fullmatch("net.neoforged.fancymodloader")
        # Loom keeps its own patched copies under names like this one, and those are only on the computer itself
        assert not pattern.fullmatch("net.neoforged.fancymodloader.609a27f02637f02aaab28c485ee0dd84")


class TestSmallProjects:
    def test_nothing_that_is_not_needed(self, tmp_path):
        _, export = _small(tmp_path)
        root = export()
        assert {p.name for p in root.rglob("*.java")} == {
            "Tiny.java", "TinyItems.java", "TinyCreativeTab.java", "TinyFabric.java", "TinyNeoForge.java",
        }
        assert "client" not in json.loads(next(root.rglob("fabric.mod.json")).read_text())["entrypoints"]
        assert "Client" not in next(root.rglob("TinyNeoForge.java")).read_text()

    def test_see_through_blocks_on_every_loader(self, tmp_path):
        project, export = _small(tmp_path)
        project.add_block(Block("pane", transparent=True))
        root = export()
        client = next(root.rglob("TinyClient.java")).read_text()
        assert "TinyBlocks.PANE.listen(block -> RenderTypeRegistry.register(RenderType.cutout(), block));" in client
        assert "TinyClient.register();" in next(root.rglob("TinyNeoForge.java")).read_text()
        assert "render_type" not in next(root.rglob("models/block/pane.json")).read_text()

    @pytest.mark.parametrize("version", VERSIONS)
    @pytest.mark.parametrize("event", list(EventType))
    def test_events(self, event, version, tmp_path):
        project, export = _small(tmp_path, mc_version=version)
        project.add_event_handler(EventHandler(event, "onIt", body_lines=["LOGGER.info(\"it\");"]))
        code = next(export().rglob("TinyEvents.java")).read_text()
        assert "dev.architectury.event.events.common." in code and 'LOGGER.info("it");' in code
        assert ("EventResult" in code) == ("import dev.architectury.event.EventResult;" in code)

    def test_priorities_set_the_order(self, tmp_path):
        """Architectury calls listeners in the order they were added."""
        project, export = _small(tmp_path)
        for priority in (EventPriority.LOWEST, EventPriority.NORMAL, EventPriority.HIGHEST, EventPriority.HIGH):
            project.add_event_handler(EventHandler(EventType.PLAYER_JOIN, priority.value, priority))
        code = next(export().rglob("TinyEvents.java")).read_text()
        assert re.findall(r"// (\w+)", code) == ["highest", "high", "normal", "lowest"]

    def test_the_newest_api(self, exports):
        """Architectury 23 for 26.4 has other words for some things, and its own Loom for a Minecraft with real names."""
        code = {v: "".join(p.read_text() for p in sorted(exports[v].rglob("*.java"))) for v in ("26.4.1", "1.21.11")}
        for new, old in (
            ("(world, pos, state, player) ->", "(world, pos, state, player, xp) ->"),
            ("NetworkManager.c2s()", "NetworkManager.clientToServer()"), ("NetworkManager.s2c()", "NetworkManager.serverToClient()"),
            ("MenuRegistry.openExtendedMenu(opener, entity);", "buffer -> buffer.writeBlockPos(pos)"),
            ("implements ExtendedMenuDataProvider<BlockPos>", "RenderTypeRegistry.register("),
            ("DependentDeferredRegister.createParticleProviders(", "RegisterParticleProvidersEvent"),
        ):
            assert new in code["26.4.1"] and old not in code["26.4.1"], new
            assert new not in code["1.21.11"] and old in code["1.21.11"], old
        gradle = "".join(p.read_text() for p in exports["26.4.1"].rglob("build.gradle"))
        assert "dev.architectury.loom-no-remap" in gradle
        assert not re.search("modImplementation|namedElements|remapJar|mappings", gradle)

    def test_version_architectury_is_not_exported_for(self, tmp_path):
        _, export = _small(tmp_path, mc_version="1.20.1")
        with pytest.raises(ValueError, match="doesn't support Minecraft 1.20.1"):
            export()
