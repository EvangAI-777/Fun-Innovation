"""Fast checks for what real builds and a real server taught us. build_exports.py is the slow, full version."""

import json
import re
from pathlib import Path

import pytest

from full_project import make_full_project
from mcstudio import cli
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.entity import default_attributes, generate_entity_class
from mcstudio.codegen.java import USED_CLASSES
from mcstudio.codegen.worldgen import (
    generate_configured_feature_json, generate_dimension_json, generate_placed_feature_json, generate_worldgen_files,
)
from mcstudio.export.base import export_project
from mcstudio.export.fabric import FabricExporter
from mcstudio.export.forge import ForgeExporter
from mcstudio.export.neoforge import NeoForgeExporter
from mcstudio.export.quilt import QuiltExporter
from mcstudio.model.block import Block
from mcstudio.model.entity import AIGoal, AIGoalType, EntityAttribute, EntityBase, EntityType, SpawnRules
from mcstudio.model.item import Item
from mcstudio.model.loot import LootCondition, LootEntry, LootPool, LootTable
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import ShapelessRecipe
from mcstudio.model.worldgen import Biome, FeatureType, HeightRangeType, PlacedFeature, PlacementConfig

EXPORTERS = {
    "fabric": FabricExporter, "quilt": QuiltExporter, "forge": ForgeExporter, "neoforge": NeoForgeExporter,
}
TARGETS = [(loader, version) for loader, exporter in EXPORTERS.items() for version in exporter.versions]
MODERN, LEGACY = McVersion("1.21.4"), McVersion("1.20.4")


@pytest.fixture(scope="module")
def exports(tmp_path_factory):
    """The full test mod, exported once for every loader and version."""
    out = tmp_path_factory.mktemp("exports")
    return {
        (loader, version): export_project(make_full_project(version), loader, out / version)
        for loader, version in TARGETS
    }


def _json(root: Path, path: str) -> dict:
    return json.loads((root / "src/main/resources" / path).read_text())


def _java(root: Path, name: str) -> str:
    return next(root.rglob(f"{name}.java")).read_text()


@pytest.mark.parametrize("target", TARGETS, ids="-".join)
class TestEveryTarget:
    def test_java_is_balanced_and_imports_are_unique(self, exports, target):
        for path in exports[target].rglob("*.java"):
            code = path.read_text()
            bare = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
            assert bare.count("{") == bare.count("}") and bare.count("(") == bare.count(")"), path.name
            imports = re.findall(r"^import (.+);$", code, re.M)
            assert len(imports) == len(set(imports)), path.name
            assert not re.search(r"\bNone\b", bare), path.name

    def test_all_json_parses(self, exports, target):
        files = [*exports[target].rglob("*.json"), *exports[target].rglob("*.mcmeta")]
        assert len(files) > 100
        for path in files:
            json.loads(path.read_text())

    def test_folder_names_fit_the_version(self, exports, target):
        """1.21 made the data folders singular. The game ignores the other spelling without a word."""
        data = exports[target] / "src/main/resources/data/fullmod"
        singular = McVersion(target[1]).at_least("1.21")
        for name in ("recipe", "loot_table", "advancement"):
            assert (data / name).is_dir() == singular, name
            assert (data / f"{name}s").is_dir() != singular, name

    def test_item_definitions_only_where_read(self, exports, target):
        items = exports[target] / "src/main/resources/assets/fullmod/items"
        assert items.is_dir() == McVersion(target[1]).at_least("1.21.4")

    def test_java_release(self, exports, target):
        expected = "25" if target[1].startswith("26") else "21" if target[1].startswith("1.21") else "17"
        build = (exports[target] / "build.gradle").read_text()
        assert re.search(rf"(release = |of\(){expected}\b", build)

    def test_registry_keys_only_in_new_versions(self, exports, target):
        """From 1.21.2 a block or item without its ID set crashes the game, before that there is no such method."""
        blocks = _java(exports[target], "FullmodBlocks")
        assert (".setId(" in blocks) == McVersion(target[1]).modern

    def test_transparent_block_is_cut_out(self, exports, target):
        root = exports[target]
        model = _json(root, "assets/fullmod/models/block/slick/ice-block.2.json")
        if target[0] in ("fabric", "quilt"):
            assert "render_type" not in model
            # 26.4 sees the holes in the picture by itself
            how = {"26.4.1": None, "1.21.11": r"ChunkSectionLayer\.CUTOUT"}.get(target[1], r"RenderType\.cutout\(\)")
            found = re.search(r"putBlock\(FullmodBlocks\.SLICK_ICE_BLOCK_2, (.+)\);", _java(root, "FullmodClient"))
            assert re.fullmatch(how, found[1]) if how else not found
        elif McVersion(target[1]).newest:
            assert "render_type" not in model
        else:
            assert model["render_type"] == "minecraft:cutout"
        assert "render_type" not in _json(root, "assets/fullmod/models/block/magic_ore.json")


class TestVersions:
    @pytest.mark.parametrize("loader", EXPORTERS)
    def test_unsupported_version_is_refused(self, loader, tmp_path):
        project = ModProject(mod_id="old", name="Old", mc_version="1.12.2")
        with pytest.raises(ValueError, match="1.12.2.*Supported: .*1.21.4"):
            export_project(project, loader, tmp_path)
        assert not list(tmp_path.iterdir())

    @pytest.mark.parametrize("version", QuiltExporter.versions)
    def test_quilt_uses_its_own_library_where_there_is_one(self, exports, version):
        root = exports["quilt", version]
        gradle, code = (root / "build.gradle").read_text(), _java(exports["quilt", version], "Fullmod")
        metadata = json.loads((root / "src/main/resources/quilt.mod.json").read_text())["quilt_loader"]
        needed = {d["id"] for d in metadata["depends"]}
        if version == "1.20.4":
            assert "org.quiltmc.quilted-fabric-api:quilted-fabric-api:" in gradle and "net.fabricmc.fabric-api" not in gradle
            assert "import org.quiltmc.qsl.base.api.entrypoint.ModInitializer;" in code and "public void onInitialize(ModContainer mod)" in code
            assert "ResourceLoaderEvents.END_DATA_PACK_RELOAD" in code
            assert "init" in metadata["entrypoints"] and "main" not in metadata["entrypoints"] and {"quilt_base", "quilted_fabric_api"} <= needed
        else:
            # Quilt's library has no version for these yet
            assert f"net.fabricmc.fabric-api:fabric-api:{FabricExporter.versions[version]['fabric_api']}" in gradle
            assert "org.quiltmc.qsl" not in code and "main" in metadata["entrypoints"] and "fabric-api" in needed

    @pytest.mark.parametrize("older,newer", [("1.20.4", "1.20.10"), ("1.9", "1.21"), ("1.21", "1.21.1")])
    def test_versions_compare_as_numbers(self, older, newer):
        assert McVersion(newer).at_least(older) and not McVersion(older).at_least(newer)

    @pytest.mark.parametrize("version", ForgeExporter.versions)
    def test_forge_mod_constructor(self, exports, version):
        """Forge 1.20.1 can only create a mod whose constructor takes nothing."""
        code = _java(exports["forge", version], "Fullmod")
        if McVersion(version).modern:
            assert "public Fullmod(FMLJavaModLoadingContext context)" in code
            assert " context.registerConfig(" in code
        else:
            assert "public Fullmod() {" in code
            assert "ModLoadingContext.get().registerConfig(" in code

    def test_neoforge_spawn_egg_class(self, exports):
        """NeoForge dropped its own class with 1.21.2's registry keys."""
        assert "DeferredSpawnEggItem" in _java(exports["neoforge", "1.20.4"], "FullmodEntities")
        for version in ("1.21.3", "1.21.4"):
            assert "DeferredSpawnEggItem" not in _java(exports["neoforge", version], "FullmodEntities")


class TestQuiltMetadata:
    def test_license_is_an_object(self, exports):
        """Quilt Loader refuses to start over a plain "All Rights Reserved"."""
        metadata = _json(exports["quilt", "1.21.4"], "quilt.mod.json")["quilt_loader"]["metadata"]
        assert set(metadata["license"]) == {"name", "id", "url", "description"}


class TestEntityAttributes:
    """The game crashes when a goal reads an attribute the mob doesn't have."""

    @staticmethod
    def _mob(base: EntityBase, goal: AIGoalType, *attributes: EntityAttribute) -> EntityType:
        return EntityType("thing", base, goals=[AIGoal(goal, 1)], attributes=list(attributes))

    def test_tempt_range(self):
        mob = self._mob(EntityBase.PATH_FINDER_MOB, AIGoalType.TEMPT)
        assert "Attributes.TEMPT_RANGE, 10.0" in generate_entity_class(mob, "com.x", MODERN)
        assert "TEMPT_RANGE" not in generate_entity_class(mob, "com.x", LEGACY)
        assert default_attributes(mob, MODERN) == ("ThingEntity.createAttributes()", None)

    def test_animals_get_it_from_vanilla(self):
        mob = self._mob(EntityBase.ANIMAL, AIGoalType.TEMPT)
        assert default_attributes(mob, MODERN)[0] == "Animal.createAnimalAttributes()"
        assert default_attributes(mob, LEGACY)[0] == "Mob.createMobAttributes()"

    def test_melee_needs_attack_damage(self):
        mob = self._mob(EntityBase.ANIMAL, AIGoalType.MELEE_ATTACK)
        assert "Attributes.ATTACK_DAMAGE, 2.0" in generate_entity_class(mob, "com.x", MODERN)

    def test_own_value_wins(self):
        mob = self._mob(EntityBase.ANIMAL, AIGoalType.MELEE_ATTACK, EntityAttribute("attack_damage", 7.0))
        code = generate_entity_class(mob, "com.x", MODERN)
        assert code.count("Attributes.ATTACK_DAMAGE") == 1 and "Attributes.ATTACK_DAMAGE, 7.0" in code

    def test_monsters_already_have_it(self):
        mob = self._mob(EntityBase.MONSTER, AIGoalType.MELEE_ATTACK)
        assert default_attributes(mob, MODERN)[0] == "Monster.createMonsterAttributes()"


class TestWorldgen:
    @pytest.mark.parametrize("version", ["1.20.1", "1.20.4", "1.21.3", "1.21.4"])
    def test_every_feature_a_biome_lists_exists(self, version):
        project = make_full_project(version)
        files = generate_worldgen_files(project, McVersion(version))
        names = {Path(path).stem for path in files if "placed_feature" in str(path)}
        biomes = [data for path, data in files.items() if "/biome/" in str(path)]
        assert len(biomes) == 3
        for biome in biomes:
            own = [f for step in biome["features"] for f in step if f.startswith("fullmod:")]
            assert own and {f.split(":")[1] for f in own} <= names

    def test_water_lake_stays_inside_the_loaded_chunks(self):
        """A water lake on a chunk's last column checks for frost in a chunk that isn't loaded, a server crash."""
        def modifiers(block: str) -> list[dict]:
            feature = PlacedFeature("lake", FeatureType.LAKE, block)
            return generate_placed_feature_json(feature, "m")["placement"]
        offset = next(m for m in modifiers("minecraft:mud") if m["type"] == "minecraft:random_offset")
        assert offset["xz_spread"]["max_inclusive"] == 14
        assert {"type": "minecraft:in_square"} not in modifiers("minecraft:mud")
        assert {"type": "minecraft:in_square"} in modifiers("minecraft:lava")
        assert {"type": "minecraft:in_square"} in modifiers("lava")

    def test_short_block_names(self):
        for kind, block in ((FeatureType.LAKE, "lava"), (FeatureType.SPRING, "lava"), (FeatureType.GEODE, "amethyst_block")):
            short, full = (
                generate_configured_feature_json(PlacedFeature("f", kind, name), "m") for name in (block, f"minecraft:{block}")
            )
            assert short == full

    def test_random_numbers_fit_the_version(self, exports):
        """1.20.4 keeps the bounds in "value". There the game won't start with bounds at the top level."""
        path = "data/fullmod/worldgen/placed_feature/rimmed_lake.json"
        for version, nested in (("1.20.4", True), ("1.21.4", False)):
            modifiers = _json(exports["fabric", version], path)["placement"]
            spread = next(m["xz_spread"] for m in modifiers if "xz_spread" in m)
            assert ("value" in spread) == nested and ("min_inclusive" in spread) != nested

    @pytest.mark.parametrize("weirdness", [0.0, 2.0, -2.0])
    def test_same_climate_still_gives_each_biome_a_place(self, weirdness):
        """Of two biomes on one climate point the game only ever generates one."""
        biomes = [Biome(f"b{i}", weirdness=weirdness) for i in range(60)] + [Biome("own", weirdness=0.2)]
        source = generate_dimension_json(biomes, "m")["generator"]["biome_source"]["biomes"]
        points = [tuple(entry["parameters"].values()) for entry in source]
        assert len(set(points)) == len(biomes)
        assert all(-2.0 <= value <= 2.0 for point in points for value in point)
        assert source[0]["parameters"]["weirdness"] == weirdness

    @pytest.mark.parametrize("kind", HeightRangeType)
    def test_chosen_height_distribution_is_kept_on_the_surface(self, kind):
        feature = PlacedFeature("f", FeatureType.FLOWER, placement=PlacementConfig(height_range_type=kind))
        used = {m["type"].removeprefix("minecraft:") for m in generate_placed_feature_json(feature, "m")["placement"]}
        expected = "heightmap" if kind == HeightRangeType.UNIFORM else "height_range"
        assert used & {"heightmap", "height_range"} == {expected}

    def test_biomes_list_shared_features_in_one_order(self):
        """The game stops with "Feature order cycle found" otherwise."""
        a, b, c = (PlacedFeature(name) for name in "abc")
        project = ModProject(mod_id="mm", name="M", biomes=[
            Biome("one", features=[a, b]), Biome("two", features=[c, b, a]), Biome("three", features=[c, a, c]),
        ])
        files = generate_worldgen_files(project, MODERN)
        lists = [sum(files[f"worldgen/biome/{name}.json"]["features"], []) for name in ("one", "two", "three")]
        assert lists == [["mm:a", "mm:b"], ["mm:a", "mm:b", "mm:c"], ["mm:a", "mm:c"]]

    @pytest.mark.parametrize("trunk,leaves", [
        ("minecraft:birch_log", "birch"), ("minecraft:stripped_dark_oak_log", "dark_oak"),
        ("minecraft:stripped_cherry_wood", "cherry"), ("minecraft:gold_block", "oak"), ("mod:birch_log", "oak"),
    ])
    def test_tree_leaves_exist(self, trunk, leaves):
        tree = generate_configured_feature_json(PlacedFeature("t", FeatureType.TREE, trunk), "mm")["config"]
        assert tree["foliage_provider"]["state"]["Name"] == f"minecraft:{leaves}_leaves"

    def test_own_blocks_work_by_short_name(self, exports):
        disk = _json(exports["fabric", "1.21.4"], "data/fullmod/worldgen/configured_feature/own_disk.json")
        assert "fullmod:stone_block" in json.dumps(disk)

    def test_own_mobs_get_their_full_id_in_spawn_costs(self, tmp_path):
        project = ModProject(mod_id="mm", name="M")
        cost = {"energy_budget": 1.0, "charge": 0.5}
        project.add_biome(Biome("here", spawn_costs={"beast": cost, "minecraft:cow": cost}))
        project.add_entity(EntityType("beast"))
        root = export_project(project, "datapack", tmp_path)
        assert json.loads(next(root.rglob("here.json")).read_text())["spawn_costs"] == {"mm:beast": cost, "minecraft:cow": cost}

    @pytest.mark.parametrize("version,predicate", [("1.20.4", {"tag": "minecraft:axes"}), ("1.21.4", {"items": "#minecraft:axes"})])
    @pytest.mark.parametrize("items", ["#minecraft:axes", ["#minecraft:axes"]])
    def test_a_tool_tag_works_with_or_without_a_list(self, version, predicate, items, tmp_path):
        project = ModProject(mod_id="mm", name="M", mc_version=version)
        project.add_loot_table(LootTable("t", pools=[LootPool(
            entries=[LootEntry("minecraft:stick")], conditions=[LootCondition.MATCH_TOOL],
            condition_params={"match_tool": {"items": items}},
        )]))
        root = export_project(project, "datapack", tmp_path)
        table = json.loads(next(root.rglob("t.json")).read_text())
        assert table["pools"][0]["conditions"][0]["predicate"] == predicate

    @pytest.mark.parametrize("version", ["1.20.4", "1.21.4"])
    def test_own_tags_work_by_short_name(self, version, tmp_path):
        project = ModProject(mod_id="mm", name="M", mc_version=version)
        project.add_item(Item("hammer", tags=["mm:tools"]))
        project.add_recipe(ShapelessRecipe("r", ["#tools", "#planks"], "minecraft:stick"))
        project.add_entity(EntityType("fan", EntityBase.ANIMAL, goals=[AIGoal(AIGoalType.TEMPT, 1, {"item": "#tools"})]))
        project.add_loot_table(LootTable("t", pools=[LootPool(
            entries=[LootEntry("minecraft:stick")], conditions=[LootCondition.MATCH_TOOL],
            condition_params={"match_tool": {"items": "#tools"}},
        )]))
        root = export_project(project, "fabric", tmp_path)
        recipe, table = (next(p for p in root.rglob(f"{n}.json") if "data" in p.parts).read_text() for n in "rt")
        assert "mm:tools" in recipe and "mm:tools" in table and "mm:planks" not in recipe
        assert '"mm", "tools"' in next(root.rglob("FanEntity.java")).read_text()

    def test_shared_features_reach_the_overworld_once(self, exports):
        code = "".join(p.read_text() for p in exports["fabric", "1.21.4"].rglob("*BiomeFeatures.java"))
        assert code.count('"some_ore"') == 1


class TestClassNames:
    @pytest.mark.parametrize("loader", EXPORTERS)
    @pytest.mark.parametrize("mod_id,entity,classes", [
        ("item", "cow", {"ItemMod", "CowEntity"}), ("string", "living", {"StringMod", "LivingMobEntity"}),
        ("foo_entity", "foo", {"FooEntityMod", "FooEntity"}), ("mod", "fox", {"ModMod", "FoxEntity"}),
    ])
    def test_own_classes_never_share_a_name(self, loader, mod_id, entity, classes, tmp_path):
        project = make_full_project("1.21.4")
        project.mod_id = mod_id
        project.add_entity(EntityType(entity))
        files = list(export_project(project, loader, tmp_path).rglob("*.java"))
        own = {p.stem for p in files}
        assert classes <= own and not own & USED_CLASSES
        assert not (own - {p.stem for p in files if p.parent.name == "client"}) & set(re.findall(
            r"^import (?:static )?(?!com\.)[\w.]*\.(\w+);", "\n".join(p.read_text() for p in files), re.M))

    def test_every_class_the_exports_import_is_known(self, exports):
        for (loader, version), root in exports.items():
            for path in root.rglob("*.java"):
                imports = re.findall(r"^import (?:static )?(?!com\.fullmod)[\w.]*\.(\w+);", path.read_text(), re.M)
                # The data generation has a package of its own, where the mod's names can't get in the way
                assert "DataGenerator" in path.name or path.parent.name == "datagen" or set(imports) <= USED_CLASSES, (loader, version, path.name)


class TestSpawns:
    """A biome that lists a mob itself and gets it from the loader too spawns it twice as often."""

    @pytest.mark.parametrize("loader", [*EXPORTERS, "datapack"])
    @pytest.mark.parametrize("name", ["here", "mm:here"])
    def test_own_biome_gets_a_mob_once(self, loader, name, tmp_path):
        project = ModProject(mod_id="mm", name="M")
        project.add_biome(Biome("here"))
        project.add_entity(EntityType("beast", EntityBase.MONSTER, spawn_rules=SpawnRules(biomes=[name])))
        root = export_project(project, loader, tmp_path)
        files = {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*") if p.suffix in (".json", ".java")}
        biome = next(text for path, text in files.items() if path.endswith("worldgen/biome/here.json"))
        assert json.loads(biome)["spawners"] == {}
        added = [t for p, t in files.items() if "BiomeModifications.addSpawn(" in t or "spawn_beast" in p]
        assert len(added) == (loader != "datapack")
        assert all('"mm:here"' in t or '"mm", "here"' in t or 'MOD_ID, "here"' in t for t in added)


class TestItemNames:
    @pytest.mark.parametrize("item,modern,legacy", [
        ("minecraft:carrot", "Items.CARROT", "Items.CARROT"),
        ("carrot", "Items.CARROT", "Items.CARROT"),
        ("other:magic.berry", 'BuiltInRegistries.ITEM.getValue(ResourceLocation.fromNamespaceAndPath("other", "magic.berry"))',
         'BuiltInRegistries.ITEM.get(new ResourceLocation("other", "magic.berry"))'),
        ("#minecraft:planks", 'TagKey.create(Registries.ITEM, ResourceLocation.fromNamespaceAndPath("minecraft", "planks"))',
         'TagKey.create(Registries.ITEM, new ResourceLocation("minecraft", "planks"))'),
    ])
    def test_what_tempts_a_mob(self, item, modern, legacy):
        """Items only has constants for vanilla items, so any other name doesn't compile."""
        mob = EntityType("pet", EntityBase.ANIMAL, goals=[AIGoal(AIGoalType.TEMPT, 1, {"item": item})])
        assert f"stack -> stack.is({modern}), false" in generate_entity_class(mob, "com.x", MODERN)
        assert f"return stack.is({modern});" in generate_entity_class(mob, "com.x", MODERN)
        assert f"Ingredient.of({legacy}), false" in generate_entity_class(mob, "com.x", LEGACY)

    def test_own_items_work_by_short_name(self, exports):
        root = exports["fabric", "1.21.4"]
        assert _java(root, "NibblerEntity").count('fromNamespaceAndPath("fullmod", "steak-2")') == 2
        icon = _json(root, "data/fullmod/advancement/eat.json")["display"]["icon"]
        assert icon["id"] == "fullmod:steak-2"
        assert '"fullmod:magic_hoe"' in json.dumps(_json(root, "data/fullmod/loot_table/blocks/ghost.json"))


class TestTagsAndNames:
    @pytest.mark.parametrize("tag,added", [
        ("mm:mineable/special", True), ("needs_iron_tool", True), ("mineable/axe", False), ("minecraft:mineable/axe", False),
    ])
    def test_only_vanilla_mining_tags_replace_the_default(self, tag, added, tmp_path):
        project = ModProject(mod_id="mm", name="M")
        project.add_block(Block("ore", requires_tool=True, tags=[tag]))
        root = export_project(project, "datapack", tmp_path)
        assert (root / "data/minecraft/tags/block/mineable/pickaxe.json").exists() == added

    def test_names_of_ids_with_a_slash(self, exports):
        """Minecraft turns the slash into a dot when it looks a name up."""
        lang = _json(exports["fabric", "1.21.4"], "assets/fullmod/lang/en_us.json")
        assert "block.fullmod.slick.ice-block.2" in lang
        assert lang["item.fullmod.shadow_beast_spawn_egg"] == "Shadow Beast Spawn Egg"
        assert not any("/" in key for key in lang if not key.startswith("advancement"))


class TestClientClass:
    @pytest.mark.parametrize("transparent", [True, False])
    def test_fabric_writes_it_only_when_needed(self, transparent, tmp_path):
        project = ModProject(mod_id="glassy", name="Glassy")
        project.add_block(Block("pane", transparent=transparent))
        root = export_project(project, "fabric", tmp_path)
        assert bool(list(root.rglob("GlassyClient.java"))) == transparent
        assert ("client" in _json(root, "fabric.mod.json")["entrypoints"]) == transparent
        if transparent:
            assert "EntityRendererRegistry" not in _java(root, "GlassyClient")


class TestCli:
    @staticmethod
    def _run(monkeypatch, *args: str) -> None:
        monkeypatch.setattr("sys.argv", ["mcstudio", *args])
        cli.main()

    def test_loaders_lists_supported_versions(self, monkeypatch, capsys):
        self._run(monkeypatch, "loaders")
        out = capsys.readouterr().out
        for loader, exporter in EXPORTERS.items():
            assert re.search(rf"^  {loader} +{re.escape(', '.join(exporter.versions))}$", out, re.M)

    def test_unsupported_version_is_a_message(self, monkeypatch, tmp_path):
        path = str(tmp_path / "old.json")
        self._run(monkeypatch, "new", "old", "--mc-version", "1.12.2", "-o", path)
        with pytest.raises(SystemExit, match="has 1 error"):
            self._run(monkeypatch, "export", path, "forge", "-o", str(tmp_path))
        with pytest.raises(SystemExit, match="doesn't support Minecraft 1.12.2"):
            self._run(monkeypatch, "export", path, "forge", "-o", str(tmp_path), "--force")
