"""Tests for all export engines (Fabric, Forge, NeoForge, Quilt, Data Pack, Resource Pack). Architectury has a file of its own."""

import json
import tempfile
from pathlib import Path

import pytest

from mcstudio.model.project import ModProject
from mcstudio.model.block import Block, BlockMaterial
from mcstudio.model.item import Item, FoodProperties
from mcstudio.model.recipe import ShapedRecipe, ShapelessRecipe, SmeltingRecipe
from mcstudio.model.loot import LootTable, LootPool, LootEntry, LootCondition
from mcstudio.model.entity import EntityType, EntityBase, AIGoal, AIGoalType, EntityAttribute, SpawnRules, MobCategory
from mcstudio.model.worldgen import Biome, PlacedFeature, FeatureType, PlacementConfig
from mcstudio.export.base import export_project, EXPORTERS
from mcstudio.export.fabric import FabricExporter
from mcstudio.export.forge import ForgeExporter
from mcstudio.export.neoforge import NeoForgeExporter
from mcstudio.export.datapack import DataPackExporter
from mcstudio.export.quilt import QuiltExporter
from mcstudio.export.resourcepack import ResourcePackExporter
from mcstudio.model.advancement import (
    Advancement, AdvancementDisplay, AdvancementCriterion, AdvancementFrame,
    INVENTORY_CHANGED,
)
from mcstudio.model.event import EventHandler, EventType
from mcstudio.model.config import ModConfig, ConfigSection, ConfigEntry


def _make_project() -> ModProject:
    """Create a test project with blocks, items, recipes, and loot tables."""
    p = ModProject(
        mod_id="testmod",
        name="Test Mod",
        description="A test mod for testing exports",
        authors=["Tester"],
        mc_version="1.21.4",
    )
    p.add_block(Block(
        block_id="magic_ore",
        material=BlockMaterial.STONE,
        hardness=4.0,
        resistance=10.0,
        luminance=7,
        requires_tool=True,
    ))
    p.add_item(Item(item_id="magic_gem", max_stack_size=16))
    p.add_item(Item(
        item_id="magic_berry",
        food=FoodProperties(nutrition=6, saturation=0.5),
    ))
    p.add_recipe(ShapedRecipe(
        recipe_id="magic_ore_from_gems",
        pattern=["GGG", "GGG", "GGG"],
        key={"G": "testmod:magic_gem"},
        result="testmod:magic_ore",
    ))
    p.add_recipe(SmeltingRecipe(
        recipe_id="magic_gem_from_ore",
        ingredient="testmod:magic_ore",
        result="testmod:magic_gem",
        experience=1.0,
    ))
    p.add_loot_table(LootTable.block_self_drop("magic_ore"))
    return p


class TestExporterRegistry:
    def test_available_loaders(self):
        assert "fabric" in EXPORTERS
        assert "forge" in EXPORTERS
        assert "neoforge" in EXPORTERS
        assert "datapack" in EXPORTERS
        assert "quilt" in EXPORTERS

    def test_unknown_loader(self):
        p = _make_project()
        with pytest.raises(ValueError, match="Unknown loader"):
            export_project(p, "rift", "/tmp")


class TestFabricExport:
    def test_generates_project(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            assert root.exists()
            assert (root / "build.gradle").exists()
            assert (root / "gradle.properties").exists()
            assert (root / "settings.gradle").exists()

    def test_fabric_mod_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            fmj = root / "src" / "main" / "resources" / "fabric.mod.json"
            assert fmj.exists()
            data = json.loads(fmj.read_text())
            assert data["id"] == "testmod"
            assert data["name"] == "Test Mod"
            assert "main" in data["entrypoints"]

    def test_mod_class(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "Testmod.java"
            assert mod_java.exists()
            content = mod_java.read_text()
            assert "implements ModInitializer" in content
            assert 'MOD_ID = "testmod"' in content
            assert "TestmodBlocks.register()" in content
            assert "TestmodItems.register()" in content

    def test_block_registry(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            blocks_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodBlocks.java"
            assert blocks_java.exists()
            content = blocks_java.read_text()
            assert "MAGIC_ORE" in content
            assert "strength(4.0f, 10.0f)" in content
            assert "luminance" in content or "lightLevel" in content
            assert "requiresCorrectToolForDrops" in content

    def test_item_registry(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            items_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodItems.java"
            assert items_java.exists()
            content = items_java.read_text()
            assert "MAGIC_GEM" in content
            assert "MAGIC_BERRY" in content
            assert "FoodProperties" in content
            assert "nutrition(6)" in content

    def test_recipe_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            recipe_path = root / "src" / "main" / "resources" / "data" / "testmod" / "recipe" / "magic_ore_from_gems.json"
            assert recipe_path.exists()
            data = json.loads(recipe_path.read_text())
            assert data["type"] == "minecraft:crafting_shaped"
            assert data["pattern"] == ["GGG", "GGG", "GGG"]

    def test_loot_table_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            loot_path = root / "src" / "main" / "resources" / "data" / "testmod" / "loot_table" / "blocks" / "magic_ore.json"
            assert loot_path.exists()
            data = json.loads(loot_path.read_text())
            assert data["type"] == "minecraft:block"

    def test_loot_condition_params(self):
        """Test that condition_params flow through to exported loot JSON."""
        p = ModProject(mod_id="testmod", name="Test")
        lt = LootTable(table_id="blocks/ore", table_type="block")
        pool = lt.add_pool()
        pool.add_entry(LootEntry(
            item_id="diamond",
            conditions=[LootCondition.RANDOM_CHANCE, LootCondition.WITHOUT_SILK_TOUCH],
            condition_params={"random_chance": {"chance": 0.3}},
        ))
        p.add_loot_table(lt)
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            loot_path = root / "src" / "main" / "resources" / "data" / "testmod" / "loot_table" / "blocks" / "ore.json"
            data = json.loads(loot_path.read_text())
            conditions = data["pools"][0]["entries"][0]["conditions"]
            # random_chance with custom value
            rc = [c for c in conditions if c.get("condition") == "minecraft:random_chance"]
            assert len(rc) == 1
            assert rc[0]["chance"] == 0.3
            # without_silk_touch as inverted condition
            inv = [c for c in conditions if c.get("condition") == "minecraft:inverted"]
            assert len(inv) == 1
            assert inv[0]["term"]["condition"] == "minecraft:match_tool"

    def test_blockstate_and_models(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            assets = root / "src" / "main" / "resources" / "assets" / "testmod"
            assert (assets / "blockstates" / "magic_ore.json").exists()
            assert (assets / "models" / "block" / "magic_ore.json").exists()
            assert (assets / "models" / "item" / "magic_ore.json").exists()
            assert (assets / "models" / "item" / "magic_gem.json").exists()

    def test_placeholder_textures(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            assets = root / "src" / "main" / "resources" / "assets" / "testmod"
            block_tex = assets / "textures" / "block" / "magic_ore.png"
            item_tex = assets / "textures" / "item" / "magic_gem.png"
            assert block_tex.exists()
            assert item_tex.exists()
            # Verify it's a valid PNG (starts with PNG signature)
            assert block_tex.read_bytes()[:4] == b"\x89PNG"
            assert item_tex.read_bytes()[:4] == b"\x89PNG"


class TestForgeExport:
    def test_generates_project(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            assert root.exists()
            assert (root / "build.gradle").exists()
            assert (root / "settings.gradle").exists()

    def test_mods_toml(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            toml_path = root / "src" / "main" / "resources" / "META-INF" / "mods.toml"
            assert toml_path.exists()
            content = toml_path.read_text()
            assert 'modId="testmod"' in content
            assert 'displayName="Test Mod"' in content

    def test_mod_class(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "Testmod.java"
            assert mod_java.exists()
            content = mod_java.read_text()
            assert "@Mod(" in content
            assert "DeferredRegister" not in content  # That's in the blocks class
            assert "modEventBus" in content

    def test_block_registry_uses_deferred_register(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            blocks_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodBlocks.java"
            content = blocks_java.read_text()
            assert "DeferredRegister" in content
            assert "RegistryObject<Block>" in content
            assert "MAGIC_ORE" in content
            assert "strength(4.0f, 10.0f)" in content

    def test_item_registry_uses_deferred_register(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            items_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodItems.java"
            content = items_java.read_text()
            assert "DeferredRegister" in content
            assert "RegistryObject<Item>" in content
            assert "FoodProperties" in content

    def test_recipe_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            # Forge uses "recipe" directory (plural)
            recipe_path = root / "src" / "main" / "resources" / "data" / "testmod" / "recipe" / "magic_ore_from_gems.json"
            assert recipe_path.exists()


class TestNeoForgeExport:
    def test_generates_project(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            assert root.exists()
            assert (root / "build.gradle").exists()
            assert (root / "settings.gradle").exists()

    def test_neoforge_mods_toml(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            toml_path = root / "src" / "main" / "resources" / "META-INF" / "neoforge.mods.toml"
            assert toml_path.exists()
            content = toml_path.read_text()
            assert 'modId="testmod"' in content
            assert 'modId="neoforge"' in content

    def test_mod_class(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "Testmod.java"
            content = mod_java.read_text()
            assert "net.neoforged.fml.common.Mod" in content
            assert "IEventBus modEventBus" in content

    def test_block_registry_uses_deferred_block(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            blocks_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodBlocks.java"
            content = blocks_java.read_text()
            assert "DeferredRegister.Blocks" in content or "DeferredBlock" in content
            assert "createBlocks" in content
            assert "MAGIC_ORE" in content

    def test_item_registry(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            items_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodItems.java"
            content = items_java.read_text()
            assert "DeferredRegister.Items" in content or "DeferredItem" in content
            assert "createItems" in content

    def test_recipe_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            recipe_path = root / "src" / "main" / "resources" / "data" / "testmod" / "recipe" / "magic_ore_from_gems.json"
            assert recipe_path.exists()


class TestDataPackExport:
    def test_generates_pack(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            assert root.exists()
            assert (root / "pack.mcmeta").exists()

    def test_pack_mcmeta(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            data = json.loads((root / "pack.mcmeta").read_text())
            assert data["pack"]["pack_format"] == 61

    def test_recipes(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            recipe_path = root / "data" / "testmod" / "recipe" / "magic_ore_from_gems.json"
            assert recipe_path.exists()
            data = json.loads(recipe_path.read_text())
            assert "type" in data

    def test_loot_tables(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            loot_path = root / "data" / "testmod" / "loot_table" / "blocks" / "magic_ore.json"
            assert loot_path.exists()


class TestExportDispatch:
    def test_fabric_dispatch(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "fabric", td)
            assert "fabric" in root.name

    def test_forge_dispatch(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "forge", td)
            assert "forge" in root.name

    def test_neoforge_dispatch(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "neoforge", td)
            assert "neoforge" in root.name

    def test_datapack_dispatch(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "datapack", td)
            assert "datapack" in root.name

    def test_case_insensitive(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "FABRIC", td)
            assert root.exists()


class TestEmptyProject:
    def test_fabric_no_blocks(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "emptymod" / "emptymod" / "Emptymod.java"
            content = mod_java.read_text()
            assert "EmptymodBlocks" not in content
            assert "EmptymodItems" not in content

    def test_forge_no_blocks(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "emptymod" / "emptymod" / "Emptymod.java"
            content = mod_java.read_text()
            assert "EmptymodBlocks" not in content

    def test_neoforge_no_blocks(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "emptymod" / "emptymod" / "Emptymod.java"
            content = mod_java.read_text()
            assert "EmptymodBlocks" not in content

    def test_datapack_no_recipes(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            assert (root / "pack.mcmeta").exists()
            # No data directory should be created
            assert not (root / "data" / "emptymod" / "recipe").exists()


def _make_entity_project() -> ModProject:
    """Create a project with entities for testing entity export."""
    p = ModProject(mod_id="entitymod", name="Entity Mod")
    p.add_entity(EntityType(
        entity_id="shadow_beast",
        base_class=EntityBase.MONSTER,
        width=1.2,
        height=2.0,
        attributes=[
            EntityAttribute("max_health", 40.0),
            EntityAttribute("attack_damage", 8.0),
            EntityAttribute("movement_speed", 0.3),
        ],
        goals=[
            AIGoal(AIGoalType.FLOAT_SWIM, priority=0),
            AIGoal(AIGoalType.MELEE_ATTACK, priority=1),
            AIGoal(AIGoalType.WANDER_RANDOMLY, priority=5),
            AIGoal(AIGoalType.LOOK_AT_PLAYER, priority=6),
        ],
        spawn_rules=SpawnRules(category=MobCategory.MONSTER, weight=5),
        fireproof=True,
    ))
    return p


class TestEntityExport:
    def test_fabric_entity_export(self):
        p = _make_entity_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/entitymod/entitymod"

            # Entity class generated
            entity_java = root / pkg_path / "ShadowBeastEntity.java"
            assert entity_java.exists()
            content = entity_java.read_text()
            assert "extends Monster" in content
            assert "registerGoals" in content
            assert "createAttributes" in content

            # Renderer generated
            renderer = root / pkg_path / "client" / "ShadowBeastEntityRenderer.java"
            assert renderer.exists()

            # Entity registry
            entities_java = root / pkg_path / "EntitymodEntities.java"
            assert entities_java.exists()
            reg_content = entities_java.read_text()
            assert "SHADOW_BEAST" in reg_content
            assert "MobCategory.MONSTER" in reg_content
            assert "fireImmune()" in reg_content
            assert "SpawnEggItem" in reg_content
            assert "FabricDefaultAttributeRegistry" in reg_content

            # Mod class references entities
            mod_java = root / pkg_path / "Entitymod.java"
            content = mod_java.read_text()
            assert "EntitymodEntities.register()" in content

    def test_forge_entity_export(self):
        p = _make_entity_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/entitymod/entitymod"

            entity_java = root / pkg_path / "ShadowBeastEntity.java"
            assert entity_java.exists()

            entities_java = root / pkg_path / "EntitymodEntities.java"
            assert entities_java.exists()
            content = entities_java.read_text()
            assert "DeferredRegister" in content
            assert "SHADOW_BEAST" in content
            assert "SpawnEggItem" in content
            assert "EntityAttributeCreationEvent" in content
            assert "fireImmune()" in content

            mod_java = root / pkg_path / "Entitymod.java"
            assert "EntitymodEntities.register(modEventBus)" in mod_java.read_text()

    def test_neoforge_entity_export(self):
        p = _make_entity_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/entitymod/entitymod"

            entity_java = root / pkg_path / "ShadowBeastEntity.java"
            assert entity_java.exists()

            entities_java = root / pkg_path / "EntitymodEntities.java"
            assert entities_java.exists()
            content = entities_java.read_text()
            assert "DeferredHolder" in content
            assert "SHADOW_BEAST" in content
            assert "SpawnEggItem" in content
            assert "EntityAttributeCreationEvent" in content
            assert "fireImmune()" in content

            mod_java = root / pkg_path / "Entitymod.java"
            assert "EntitymodEntities.register(modEventBus)" in mod_java.read_text()

    def test_no_entity_no_registry(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            mod_java = root / "src" / "main" / "java" / "com" / "emptymod" / "emptymod" / "Emptymod.java"
            assert "EmptymodEntities" not in mod_java.read_text()


def _make_worldgen_project() -> ModProject:
    """Create a project with biomes and features for testing worldgen export."""
    p = ModProject(mod_id="worldmod", name="World Mod")
    p.add_biome(Biome(
        biome_id="crystal_caves",
        temperature=0.3,
        humidity=0.8,
        sky_color="#6688CC",
        water_color="#2244AA",
        features=[
            PlacedFeature(
                feature_id="crystal_ore",
                feature_type=FeatureType.ORE,
                block="worldmod:crystal_ore",
                size=12,
                placement=PlacementConfig(count=4, height_min=0, height_max=64),
            ),
        ],
    ))
    return p


class TestWorldgenExport:
    def test_datapack_worldgen(self):
        p = _make_worldgen_project()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            data = root / "data" / "worldmod"
            biome_json = data / "worldgen" / "biome" / "crystal_caves.json"
            assert biome_json.exists()
            biome_data = json.loads(biome_json.read_text())
            assert biome_data["temperature"] == 0.3

            cf_json = data / "worldgen" / "configured_feature" / "crystal_ore.json"
            assert cf_json.exists()
            cf_data = json.loads(cf_json.read_text())
            assert cf_data["type"] == "minecraft:ore"

            pf_json = data / "worldgen" / "placed_feature" / "crystal_ore.json"
            assert pf_json.exists()

    def test_fabric_worldgen(self):
        p = _make_worldgen_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            res = root / "src" / "main" / "resources" / "data" / "worldmod"
            assert (res / "worldgen" / "biome" / "crystal_caves.json").exists()
            assert (res / "worldgen" / "configured_feature" / "crystal_ore.json").exists()
            assert (res / "worldgen" / "placed_feature" / "crystal_ore.json").exists()

            # Fabric biome modifications Java file (named after biome)
            pkg_path = "src/main/java/com/worldmod/worldmod"
            features_java = root / pkg_path / "CrystalCavesBiomeFeatures.java"
            assert features_java.exists()
            content = features_java.read_text()
            assert "BiomeModifications.addFeature" in content
            assert "crystal_ore" in content

    def test_forge_worldgen(self):
        p = _make_worldgen_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            res = root / "src" / "main" / "resources" / "data" / "worldmod"
            assert (res / "worldgen" / "biome" / "crystal_caves.json").exists()
            assert (res / "worldgen" / "configured_feature" / "crystal_ore.json").exists()
            assert (res / "worldgen" / "placed_feature" / "crystal_ore.json").exists()

            # Forge biome modifier JSON
            modifier_path = res / "forge" / "biome_modifier"
            assert modifier_path.exists()

    def test_neoforge_worldgen(self):
        p = _make_worldgen_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            res = root / "src" / "main" / "resources" / "data" / "worldmod"
            assert (res / "worldgen" / "biome" / "crystal_caves.json").exists()

            # NeoForge biome modifier JSON
            modifier_path = res / "neoforge" / "biome_modifier"
            assert modifier_path.exists()

    def test_no_biome_no_worldgen(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            assert not (root / "data" / "emptymod" / "worldgen").exists()


class TestLangExport:
    def test_fabric_lang_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "testmod" / "lang" / "en_us.json"
            assert lang_path.exists()
            lang = json.loads(lang_path.read_text())
            assert lang["block.testmod.magic_ore"] == "Magic Ore"
            assert lang["item.testmod.magic_gem"] == "Magic Gem"
            assert lang["item.testmod.magic_berry"] == "Magic Berry"

    def test_forge_lang_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "testmod" / "lang" / "en_us.json"
            assert lang_path.exists()
            lang = json.loads(lang_path.read_text())
            assert "block.testmod.magic_ore" in lang

    def test_neoforge_lang_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "testmod" / "lang" / "en_us.json"
            assert lang_path.exists()

    def test_entity_lang_entries(self):
        p = _make_entity_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "entitymod" / "lang" / "en_us.json"
            assert lang_path.exists()
            lang = json.loads(lang_path.read_text())
            assert lang["entity.entitymod.shadow_beast"] == "Shadow Beast"
            assert lang["item.entitymod.shadow_beast_spawn_egg"] == "Shadow Beast Spawn Egg"

    def test_empty_project_no_lang(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "emptymod" / "lang" / "en_us.json"
            assert not lang_path.exists()


class TestTagExport:
    def test_fabric_block_tags(self):
        p = ModProject(mod_id="tagmod", name="Tag Mod")
        p.add_block(Block(
            block_id="ruby_ore",
            material=BlockMaterial.STONE,
            tags=["mineable/pickaxe", "needs_iron_tool"],
        ))
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            data = root / "src" / "main" / "resources" / "data"
            pickaxe_tag = data / "minecraft" / "tags" / "block" / "mineable" / "pickaxe.json"
            assert pickaxe_tag.exists()
            tag_data = json.loads(pickaxe_tag.read_text())
            assert "tagmod:ruby_ore" in tag_data["values"]
            assert tag_data["replace"] is False

            iron_tag = data / "minecraft" / "tags" / "block" / "needs_iron_tool.json"
            assert iron_tag.exists()

    def test_item_tags(self):
        p = ModProject(mod_id="tagmod", name="Tag Mod")
        p.add_item(Item(item_id="ruby", tags=["beacon_payment_items"]))
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            data = root / "src" / "main" / "resources" / "data"
            tag_path = data / "minecraft" / "tags" / "item" / "beacon_payment_items.json"
            assert tag_path.exists()
            tag_data = json.loads(tag_path.read_text())
            assert "tagmod:ruby" in tag_data["values"]

    def test_datapack_tags(self):
        p = ModProject(mod_id="tagmod", name="Tag Mod")
        p.add_block(Block(block_id="test_block", tags=["mineable/axe"]))
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            tag_path = root / "data" / "minecraft" / "tags" / "block" / "mineable" / "axe.json"
            assert tag_path.exists()

    def test_no_tags_no_files(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        p.add_block(Block(block_id="plain_block"))
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            tags_dir = root / "src" / "main" / "resources" / "data" / "minecraft" / "tags"
            assert not tags_dir.exists()


class TestCreativeTabExport:
    def test_fabric_creative_tab(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            tab_java = root / pkg_path / "TestmodCreativeTab.java"
            assert tab_java.exists()
            content = tab_java.read_text()
            assert "FabricItemGroup" in content
            assert "itemGroup.testmod" in content
            assert "MAGIC_ORE" in content

            # Mod class calls register
            mod_java = root / pkg_path / "Testmod.java"
            assert "TestmodCreativeTab.register()" in mod_java.read_text()

    def test_forge_creative_tab(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            tab_java = root / pkg_path / "TestmodCreativeTab.java"
            assert tab_java.exists()
            content = tab_java.read_text()
            assert "DeferredRegister" in content
            assert "CreativeModeTab" in content

            mod_java = root / pkg_path / "Testmod.java"
            assert "TestmodCreativeTab.register(modEventBus)" in mod_java.read_text()

    def test_neoforge_creative_tab(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            tab_java = root / pkg_path / "TestmodCreativeTab.java"
            assert tab_java.exists()
            content = tab_java.read_text()
            assert "DeferredHolder" in content
            assert "CreativeModeTab" in content

    def test_lang_includes_tab(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "testmod" / "lang" / "en_us.json"
            lang = json.loads(lang_path.read_text())
            assert lang["itemGroup.testmod"] == "Test Mod"

    def test_no_content_no_tab(self):
        p = ModProject(mod_id="emptymod", name="Empty Mod")
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            tab_java = root / "src" / "main" / "java" / "com" / "emptymod" / "emptymod" / "EmptymodCreativeTab.java"
            assert not tab_java.exists()


class TestQuiltExport:
    def test_generates_project(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            assert root.name == "testmod-quilt"
            assert (root / "build.gradle").exists()
            assert (root / "gradle.properties").exists()
            assert (root / "settings.gradle").exists()

    def test_quilt_mod_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            mod_json = root / "src" / "main" / "resources" / "quilt.mod.json"
            assert mod_json.exists()
            data = json.loads(mod_json.read_text())
            assert data["schema_version"] == 1
            assert data["quilt_loader"]["id"] == "testmod"
            assert "main" in data["quilt_loader"]["entrypoints"]

    def test_mod_class_uses_mod_container(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            mod_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "Testmod.java"
            assert mod_java.exists()
            content = mod_java.read_text()
            assert "ModContainer" in content
            assert "org.quiltmc.loader.api.ModContainer" in content
            assert "onInitialize(ModContainer mod)" in content

    def test_quilt_loom_works_with_our_gradle(self):
        """Up to 1.8.5 it says the build succeeded and leaves an empty jar behind."""
        for version, needs in QuiltExporter.versions.items():
            assert tuple(int(n) for n in needs["loom"].split(".")) >= (1, 11), version

    def test_build_gradle_uses_quilt_loom(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            gradle = (root / "build.gradle").read_text()
            assert "org.quiltmc.loom" in gradle
            assert "quilt-loader" in gradle

    def test_build_gradle_names_the_mod_and_its_code(self):
        """Quilt Loader says on every start that this will be an error once, and only Quilt asks for it."""
        for version in QuiltExporter.versions:
            with tempfile.TemporaryDirectory() as td:
                project = _make_project()
                project.mc_version = version
                block = "    mods {\n        register('testmod') {\n            sourceSet 'main'\n"
                assert block in (export_project(project, "quilt", td) / "build.gradle").read_text(), version
        with tempfile.TemporaryDirectory() as td:
            assert "register('testmod')" not in (export_project(_make_project(), "fabric", td) / "build.gradle").read_text()

    def test_quilt_dispatch(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            assert root.exists()

    def test_block_and_item_registry(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "quilt", td)
            pkg_path = "src/main/java/com/testmod/testmod"
            blocks_java = root / pkg_path / "TestmodBlocks.java"
            items_java = root / pkg_path / "TestmodItems.java"
            assert blocks_java.exists()
            assert items_java.exists()
            assert "MAGIC_ORE" in blocks_java.read_text()
            assert "MAGIC_GEM" in items_java.read_text()


class TestResourcePackExport:
    def test_generates_pack(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "resourcepack", td)
            assert root.name == "testmod-resourcepack"
            assert (root / "pack.mcmeta").exists()

    def test_pack_mcmeta(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "resourcepack", td)
            meta = json.loads((root / "pack.mcmeta").read_text())
            assert meta["pack"]["pack_format"] == 46

    def test_blockstate_models(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "resourcepack", td)
            bs = root / "assets" / "testmod" / "blockstates" / "magic_ore.json"
            assert bs.exists()
            model = root / "assets" / "testmod" / "models" / "block" / "magic_ore.json"
            assert model.exists()

    def test_lang_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "resourcepack", td)
            lang_path = root / "assets" / "testmod" / "lang" / "en_us.json"
            assert lang_path.exists()
            lang = json.loads(lang_path.read_text())
            assert "block.testmod.magic_ore" in lang

    def test_sounds_json(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = export_project(p, "resourcepack", td)
            sounds = root / "assets" / "testmod" / "sounds.json"
            assert sounds.exists()
            assert json.loads(sounds.read_text()) == {}


def _make_project_with_advancement():
    p = _make_project()
    display = AdvancementDisplay(
        icon="testmod:magic_ore",
        title="Magic Discovery",
        description="Find magic ore",
        frame=AdvancementFrame.TASK,
    )
    p.add_advancement(Advancement(
        advancement_id="root",
        display=display,
        criteria=[AdvancementCriterion(name="tick", trigger="minecraft:tick")],
    ))
    child_display = AdvancementDisplay(
        icon="testmod:magic_gem",
        title="Magic Gem",
        description="Craft a magic gem",
        frame=AdvancementFrame.GOAL,
    )
    p.add_advancement(Advancement(
        advancement_id="get_gem",
        display=child_display,
        parent="root",
        criteria=[AdvancementCriterion(
            name="has_gem",
            trigger=INVENTORY_CHANGED,
            conditions={"items": [{"items": "testmod:magic_gem"}]},
        )],
    ))
    return p


class TestAdvancementExport:
    def test_fabric_advancements(self):
        p = _make_project_with_advancement()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            adv_dir = root / "src" / "main" / "resources" / "data" / "testmod" / "advancement"
            assert (adv_dir / "root.json").exists()
            assert (adv_dir / "get_gem.json").exists()
            root_json = json.loads((adv_dir / "root.json").read_text())
            assert "criteria" in root_json
            gem_json = json.loads((adv_dir / "get_gem.json").read_text())
            assert gem_json["parent"] == "testmod:root"

    def test_forge_advancements(self):
        p = _make_project_with_advancement()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            adv_dir = root / "src" / "main" / "resources" / "data" / "testmod" / "advancement"
            assert (adv_dir / "root.json").exists()
            assert (adv_dir / "get_gem.json").exists()

    def test_datapack_advancements(self):
        p = _make_project_with_advancement()
        with tempfile.TemporaryDirectory() as td:
            root = DataPackExporter().export(p, Path(td))
            adv_dir = root / "data" / "testmod" / "advancement"
            assert (adv_dir / "root.json").exists()

    def test_quilt_advancements(self):
        p = _make_project_with_advancement()
        with tempfile.TemporaryDirectory() as td:
            root = QuiltExporter().export(p, Path(td))
            adv_dir = root / "src" / "main" / "resources" / "data" / "testmod" / "advancement"
            assert (adv_dir / "root.json").exists()

    def test_advancement_lang_entries(self):
        p = _make_project_with_advancement()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            lang_path = root / "src" / "main" / "resources" / "assets" / "testmod" / "lang" / "en_us.json"
            lang = json.loads(lang_path.read_text())
            assert lang["advancement.testmod.root.title"] == "Magic Discovery"
            assert lang["advancement.testmod.get_gem.description"] == "Craft a magic gem"

    def test_no_advancements_no_files(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            adv_dir = root / "src" / "main" / "resources" / "data" / "testmod" / "advancement"
            assert not adv_dir.exists()


def _make_project_with_events():
    p = _make_project()
    p.add_event_handler(EventHandler(
        event_type=EventType.PLAYER_JOIN,
        handler_name="onPlayerJoin",
        body_lines=['LOGGER.info("Welcome!");'],
    ))
    p.add_event_handler(EventHandler(
        event_type=EventType.BLOCK_BREAK,
        handler_name="onBlockBreak",
        body_lines=['LOGGER.info("Block broken!");'],
    ))
    return p


class TestEventExport:
    def test_fabric_events(self):
        p = _make_project_with_events()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            events_java = root / pkg_path / "TestmodEvents.java"
            assert events_java.exists()
            content = events_java.read_text()
            assert "register()" in content
            assert "ServerPlayConnectionEvents" in content
            # Mod class should call Events.register()
            mod_java = root / pkg_path / "Testmod.java"
            assert "TestmodEvents.register()" in mod_java.read_text()

    def test_forge_events(self):
        p = _make_project_with_events()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            events_java = root / pkg_path / "TestmodEvents.java"
            assert events_java.exists()
            content = events_java.read_text()
            assert "@SubscribeEvent" in content
            mod_java = root / pkg_path / "Testmod.java"
            assert "MinecraftForge.EVENT_BUS.register" in mod_java.read_text()

    def test_neoforge_events(self):
        p = _make_project_with_events()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            events_java = root / pkg_path / "TestmodEvents.java"
            assert events_java.exists()
            content = events_java.read_text()
            assert "@SubscribeEvent" in content
            mod_java = root / pkg_path / "Testmod.java"
            assert "NeoForge.EVENT_BUS.register" in mod_java.read_text()

    def test_quilt_events(self):
        p = _make_project_with_events()
        with tempfile.TemporaryDirectory() as td:
            root = QuiltExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            events_java = root / pkg_path / "TestmodEvents.java"
            assert events_java.exists()

    def test_no_events_no_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            events_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodEvents.java"
            assert not events_java.exists()


def _make_project_with_config():
    p = _make_project()
    p.config = ModConfig(sections=[
        ConfigSection(name="general", entries=[
            ConfigEntry(key="enabled", value_type="bool", default=True),
            ConfigEntry(key="max_range", value_type="int", default=32, min_value=1, max_value=256),
        ]),
    ])
    return p


class TestConfigExport:
    def test_fabric_config(self):
        p = _make_project_with_config()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            config_java = root / pkg_path / "TestmodConfig.java"
            assert config_java.exists()
            content = config_java.read_text()
            assert "ENABLED" in content
            assert "MAX_RANGE" in content
            # Should also write default config JSON
            config_json = root / "src" / "main" / "resources" / "testmod.config.json"
            assert config_json.exists()

    def test_forge_config(self):
        p = _make_project_with_config()
        with tempfile.TemporaryDirectory() as td:
            root = ForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            config_java = root / pkg_path / "TestmodConfig.java"
            assert config_java.exists()
            content = config_java.read_text()
            assert "ForgeConfigSpec" in content
            assert "defineInRange" in content

    def test_neoforge_config(self):
        p = _make_project_with_config()
        with tempfile.TemporaryDirectory() as td:
            root = NeoForgeExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            config_java = root / pkg_path / "TestmodConfig.java"
            assert config_java.exists()

    def test_quilt_config(self):
        p = _make_project_with_config()
        with tempfile.TemporaryDirectory() as td:
            root = QuiltExporter().export(p, Path(td))
            pkg_path = "src/main/java/com/testmod/testmod"
            config_java = root / pkg_path / "TestmodConfig.java"
            assert config_java.exists()

    def test_no_config_no_file(self):
        p = _make_project()
        with tempfile.TemporaryDirectory() as td:
            root = FabricExporter().export(p, Path(td))
            config_java = root / "src" / "main" / "java" / "com" / "testmod" / "testmod" / "TestmodConfig.java"
            assert not config_java.exists()
