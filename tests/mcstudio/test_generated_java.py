"""Tests that exported Java is consistent: one naming scheme, resolvable names, and wired-up configs."""

import re

import pytest

from mcstudio.codegen.config import generate_config_class
from mcstudio.codegen.events import generate_event_handler_class
from mcstudio.export.base import export_project
from mcstudio.model.block import Block
from mcstudio.model.config import ConfigEntry, ConfigSection, ModConfig
from mcstudio.model.entity import AIGoal, AIGoalType, EntityAttribute, EntityBase, EntityType
from mcstudio.model.event import EventHandler, EventPriority, EventType
from mcstudio.model.item import FoodProperties, Item
from mcstudio.model.project import ModProject
from mcstudio.model.worldgen import Biome, PlacedFeature

LOADERS = ["fabric", "quilt", "forge", "neoforge"]

# Packages that only exist in Yarn, never in Mojang's official names
YARN_ONLY = re.compile(r"net\.minecraft\.(block|item|registry|util\.Identifier|util\.ActionResult|component\.type)\b")


def _config() -> ModConfig:
    return ModConfig(sections=[
        ConfigSection(name="general", comment="Main settings", entries=[
            ConfigEntry(key="enabled", value_type="bool", default=True),
            ConfigEntry(key="max_range", value_type="int", default=32, min_value=1, max_value=256),
            ConfigEntry(key="at-least", value_type="int", default=5, min_value=1),
            ConfigEntry(key="name", value_type="string", default='say "hi"'),
        ]),
        ConfigSection(name="other", entries=[
            ConfigEntry(key="name", value_type="string", default="x"),
            ConfigEntry(key="speed", value_type="float", default=1.5),
        ]),
    ])


@pytest.fixture
def project() -> ModProject:
    p = ModProject(mod_id="fullmod", name="Full Mod")
    p.add_block(Block(block_id="magic_ore", luminance=7, requires_tool=True, no_collision=True))
    p.add_item(Item(item_id="magic_berry", max_stack_size=16, food=FoodProperties()))
    p.add_entity(EntityType(
        entity_id="shadow_beast", base_class=EntityBase.MONSTER,
        attributes=[EntityAttribute("max_health", 30.0)],
        goals=[AIGoal(AIGoalType.MELEE_ATTACK, 1)],
    ))
    p.add_biome(Biome(biome_id="crystal_caves", features=[PlacedFeature(feature_id="crystal_ore")]))
    p.event_handlers = [EventHandler(event_type=e, handler_name=f"on{i}") for i, e in enumerate(EventType)]
    p.config = _config()
    return p


def _java(project: ModProject, loader: str, tmp_path) -> dict[str, str]:
    root = export_project(project, loader, tmp_path)
    return {f.name: f.read_text() for f in root.rglob("*.java")}


class TestNames:
    @pytest.mark.parametrize("loader", LOADERS)
    def test_only_official_names(self, project, loader, tmp_path):
        for name, code in _java(project, loader, tmp_path).items():
            assert not YARN_ONLY.search(code), name

    @pytest.mark.parametrize("loader", ["fabric", "quilt"])
    def test_build_uses_official_mappings(self, project, loader, tmp_path):
        root = export_project(project, loader, tmp_path)
        assert "loom.officialMojangMappings()" in (root / "build.gradle").read_text()
        assert "yarn" not in (root / "build.gradle").read_text() + (root / "gradle.properties").read_text()


class TestEvents:
    @pytest.mark.parametrize("loader", ["fabric", "quilt"])
    @pytest.mark.parametrize("event", [
        EventType.BLOCK_PLACE, EventType.PLAYER_ATTACK_ENTITY, EventType.PLAYER_INTERACT_BLOCK,
    ])
    def test_result_is_resolvable(self, loader, event):
        code = generate_event_handler_class([EventHandler(event, "h")], "a.b", "M", loader)
        assert "return InteractionResult.PASS;" in code
        assert "import net.minecraft.world.InteractionResult;" in code

    @pytest.mark.parametrize("loader", ["forge", "neoforge"])
    def test_priority_is_used(self, loader):
        handler = EventHandler(EventType.PLAYER_JOIN, "h", priority=EventPriority.HIGH)
        code = generate_event_handler_class([handler], "a.b", "M", loader)
        assert "@SubscribeEvent(priority = EventPriority.HIGH)" in code
        assert re.search(r"import .+\.EventPriority;", code)


class TestConfig:
    @pytest.mark.parametrize("loader,call", [
        ("fabric", "FullmodConfig.load();"),
        ("quilt", "FullmodConfig.load();"),
        ("forge", "registerConfig(ModConfig.Type.COMMON, FullmodConfig.SPEC);"),
        ("neoforge", "modContainer.registerConfig(ModConfig.Type.COMMON, FullmodConfig.SPEC);"),
    ])
    def test_config_is_wired_into_startup(self, project, loader, call, tmp_path):
        assert call in _java(project, loader, tmp_path)["Fullmod.java"]

    def test_fabric_reads_every_entry(self):
        code = generate_config_class(_config(), "a.b", "M", "m", "fabric")
        load = code[code.index("void load()"):code.index("void save()")]
        for section in _config().sections:
            for entry in section.entries:
                assert f'section.get("{entry.key}")' in load
        assert "Math.max(1, Math.min(256, " in load

    @pytest.mark.parametrize("loader", LOADERS)
    def test_constants_are_valid_and_unique(self, loader):
        code = generate_config_class(_config(), "a.b", "M", "m", loader)
        fields = re.findall(r"public static (?:final )?[\w.<>]+ (\S+?)(?: =.*)?;", code)
        assert {"AT_LEAST", "GENERAL_NAME", "OTHER_NAME"} <= set(fields)
        assert len(fields) == len(set(fields))

    @pytest.mark.parametrize("loader", ["forge", "neoforge"])
    def test_numbers_always_have_a_range(self, loader):
        """define() on a number returns a ConfigValue, which doesn't fit an IntValue or DoubleValue field."""
        code = generate_config_class(_config(), "a.b", "M", "m", loader)
        assert 'defineInRange("at-least", 5, 1, Integer.MAX_VALUE)' in code
        assert 'defineInRange("speed", 1.5, -Double.MAX_VALUE, Double.MAX_VALUE)' in code
