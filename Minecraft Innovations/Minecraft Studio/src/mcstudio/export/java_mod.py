"""What every Java mod export has in common: resources, entity classes and the Gradle files."""

from __future__ import annotations

import json
from abc import abstractmethod
from dataclasses import replace
from pathlib import Path

from mcstudio.codegen.attachments import generate_attachments_class, generate_data_class
from mcstudio.codegen.block_entity import generate_block_class, generate_block_entity_class
from mcstudio.codegen.commands import generate_commands_class
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.config import generate_config_class, generate_config_json
from mcstudio.codegen.datagen import (
    builder_recipes, builder_tables, generate_data_entry, generate_loot_table_provider, generate_recipe_provider,
)
from mcstudio.codegen.entity import generate_entity_class, generate_entity_renderer, is_mob
from mcstudio.codegen.events import generate_event_handler_class
from mcstudio.codegen.particles import generate_particle_class
from mcstudio.codegen.potions import generate_brewing_class
from mcstudio.codegen.recipes import generate_recipe_class, nbt_serializers, wrap_with_nbt
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.codegen.newer_java import newer_java
from mcstudio.codegen.network import (
    generate_client_network_class, generate_network_class, generate_packet_class,
)
from mcstudio.codegen.settings import settings_info, settings_path
from mcstudio.codegen.screens import block_of, generate_menu_class, generate_screen_class, screen_of, text_packet
from mcstudio.codegen.worldgen import generate_worldgen_files
from mcstudio.model.block import Block
from mcstudio.model.entity import EntityType
from mcstudio.model.packet import Packet
from mcstudio.model.recipe import BrewingRecipe
from mcstudio.model.project import ModProject

from .base import _full_name, _tag_table, Exporter, full_block_id, full_entity_id, full_item_id, full_sound_id

GRADLE_VERSION = "8.14.3"
NEWER_GRADLE_VERSION = "9.9.4"  # for Minecraft 1.21.11 and up


def groovy_string(text: str) -> str:
    """Single-quoted Groovy literal, which leaves ``$`` alone."""
    escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
    return f"'{escaped}'"


class JavaModExporter(Exporter):
    """Base for the four mod loaders. ``versions`` lists the Minecraft versions a loader is pinned for."""

    has_code = True
    versions: dict[str, dict]
    get = ""  # what turns a registry field into the registered thing
    requires: dict[str, str] = {}  # mods the export needs next to its loader, with their oldest version

    def export(self, project: ModProject, output_dir: Path) -> Path:
        loader = self.loader_name()
        if project.mc_version not in self.versions:
            raise ValueError(
                f"The {loader} exporter doesn't support Minecraft {project.mc_version}. "
                f"Supported: {', '.join(self.versions)}"
            )
        self._prepare(project, output_dir / f"{project.mod_id}-{loader}")

        self._write_file(self.root / "build.gradle", self._build_gradle())
        self._write_file(self.root / "settings.gradle", self._settings_gradle())
        self._write_file(self.root / "gradle.properties", self._gradle_properties())
        self._write_file(
            self.root / "gradle" / "wrapper" / "gradle-wrapper.properties",
            "distributionBase=GRADLE_USER_HOME\n"
            "distributionPath=wrapper/dists\n"
            f"distributionUrl=https\\://services.gradle.org/distributions/gradle-{NEWER_GRADLE_VERSION if self.mc.newer else GRADLE_VERSION}-bin.zip\n"
            "zipStoreBase=GRADLE_USER_HOME\n"
            "zipStorePath=wrapper/dists\n",
        )
        self._write_metadata()

        self._write_mod_class()
        self._write_data_generation()
        if project.blocks:
            self._write_blocks()
        if self._entity_blocks():
            self._write_block_entities()
        if project.items:
            self._write_items()
        if project.sounds:
            self._write_sound_registry()
        if project.potions:
            self._write_potion_registry()
        self._write_brewing()
        if self._needs_recipe_registry():
            self._write_recipe_registry()
        for kind in project.recipe_types:
            self._write_java(kind.java_class_name, generate_recipe_class(kind, self.pkg, self.cls, self.mc, self.get))
        if project.particles:
            self._write_particle_registry()
            for particle in project.particles:
                self._write_java(particle.java_class_name, generate_particle_class(particle, self.pkg, self.mc), "client")
        if project.entities:
            self._write_entities()
        if self._has_client_class():
            self._write_client_class()
        if self._tab_entries():
            self._write_creative_tab()
        if project.event_handlers:
            self._write_java(
                f"{self.cls}Events",
                generate_event_handler_class(project.event_handlers, self.pkg, self.cls, loader, self.mc),
            )
        if project.attachments:
            for attachment in project.attachments:
                self._write_java(attachment.java_class_name, generate_data_class(attachment, self.pkg, loader, self.mc))
            self._write_java(
                f"{self.cls}Attachments",
                generate_attachments_class(project.attachments, self.pkg, self.cls, loader, self.mc),
            )
        for screen in project.screens:
            block = block_of(project, screen)
            self._write_java(screen.menu_class_name, generate_menu_class(screen, block, self.pkg, self.cls, self.get, self.mc))
            self._write_java(
                screen.screen_class_name, generate_screen_class(screen, block, self.pkg, self.cls, self.mc, self.project.packets), "client",
            )
        if project.screens:
            self._write_screen_registry()
        if self.packets:
            for packet in self.packets:
                self._write_java(
                    packet.java_class_name, generate_packet_class(packet, self.pkg, self.cls, loader, self.mc),
                )
            arguments = (self.packets, self.pkg, self.cls, loader, self.mc)
            self._write_java(f"{self.cls}Network", generate_network_class(*arguments))
            self._write_java(f"{self.cls}ClientNetwork", generate_client_network_class(*arguments), "client")
        if project.commands:
            self._write_java(
                f"{self.cls}Commands", generate_commands_class(project.commands, self.pkg, self.cls, loader),
            )
        if project.config:
            self._write_java(
                f"{self.cls}Config",
                generate_config_class(project.config, self.pkg, self.cls, project.mod_id, loader),
            )
            self._write_json(self.resources / settings_path(project.mod_id), settings_info(project.mod_id, project.name, loader, project.config))
            if loader in ("fabric", "quilt", "architectury"):
                self._write_file(
                    self.resources / f"{project.mod_id}.config.json", generate_config_json(project.config),
                )

        self._write_data(self.resources / "data", project, self.mc)
        self._write_assets(self.resources / "assets" / project.mod_id, project, self.mc)
        for path, data in generate_worldgen_files(project, self.mc).items():
            self._write_json(self.resources / "data" / project.mod_id / path, data)
        self._write_biome_changes()
        return self.root

    def _prepare(self, project: ModProject, root: Path) -> None:
        self.project = project
        self.mc = McVersion(project.mc_version)
        self.pins = self.versions[project.mc_version]
        self.cls = project.java_class_name
        self.pkg = project.java_package
        self.mod_id = f"{self.cls}.MOD_ID"
        self.root = root
        self.module = root  # the folder that has the src folder
        self.resources = root / "src" / "main" / "resources"
        # What the Java data generation can make. The JSON files are there either way
        tables = [self._name_tools(t, project) for t in self._loot_tables(project)]
        self.taken_tables = {t.table_id for t in tables}
        self.data_recipes, self.data_tables = builder_recipes(project), builder_tables(tables, project.mod_id)

    # --- What each loader does its own way ---

    @abstractmethod
    def _build_gradle(self) -> str: ...

    @abstractmethod
    def _settings_gradle(self) -> str: ...

    @abstractmethod
    def _write_metadata(self) -> None:
        """The file that tells the loader about the mod."""

    @abstractmethod
    def _write_mod_class(self) -> None: ...

    @abstractmethod
    def _write_blocks(self) -> None: ...

    @abstractmethod
    def _write_block_entity_registry(self) -> None: ...

    @abstractmethod
    def _write_items(self) -> None: ...

    @abstractmethod
    def _write_sound_registry(self) -> None: ...

    @abstractmethod
    def _write_particle_registry(self) -> None: ...

    @abstractmethod
    def _write_potion_registry(self) -> None: ...

    @abstractmethod
    def _write_recipe_registry(self) -> None: ...

    @abstractmethod
    def _write_screen_registry(self) -> None: ...

    @abstractmethod
    def _write_entity_registry(self) -> None: ...

    @abstractmethod
    def _write_client_class(self) -> None: ...

    @abstractmethod
    def _write_creative_tab(self) -> None: ...

    @abstractmethod
    def _write_biome_changes(self) -> None:
        """Add the project's features and mob spawns to existing biomes."""

    # --- Data generation ---

    @property
    def _generates_data(self) -> bool:
        return bool(self.data_recipes or self.data_tables)

    def _gradle_properties(self) -> str:
        return "org.gradle.jvmargs=-Xmx3G\n"

    def _write_data_generation(self) -> None:
        """Java classes that make the recipes and loot tables again, for whoever goes on in Java."""
        def full(item_id: str) -> str:
            return full_item_id(self.project, item_id)
        if self.data_recipes:
            self._write_java(f"{self.cls}RecipeProvider", generate_recipe_provider(
                self.project, self.data_recipes, self.pkg, self.cls, self.mc, full), "datagen")
        if self.data_tables:
            self._write_java(f"{self.cls}LootTableProvider", generate_loot_table_provider(
                self.project, self.data_tables, self.pkg, self.cls, self.mc, full,
                lambda tag: _tag_table(_full_name(tag, self.project.mod_id), self.taken_tables)), "datagen")
        self._write_data_entry()

    def _write_data_entry(self) -> None:
        if self._generates_data:
            self._write_java(f"{self.cls}DataGenerator", generate_data_entry(
                self.pkg, self.cls, self.loader_name(), self.mc, bool(self.data_recipes), bool(self.data_tables)), "datagen")

    def _data_task(self, run: str, into: str = "src/main/resources") -> str:
        """The Gradle task that puts the generated files where the mod has its data."""
        if not self._generates_data:
            return ""
        return f"""
// Makes the recipes and loot tables from the Java classes in the datagen package
tasks.register('generateData', Copy) {{
    dependsOn '{run}'
    from('build/datagen') {{
        exclude '.cache/**'
    }}
    into file('{into}')
}}
"""

    # --- Shared pieces ---

    def _needs_recipe_registry(self) -> bool:
        return bool(self.project.recipe_types or nbt_serializers(self.project, self.mc))

    def _recipe_to_json(self, recipe, project: ModProject, version: McVersion) -> dict:
        data = super()._recipe_to_json(recipe, project, version)
        return wrap_with_nbt(project, recipe, data) if recipe.result_nbt and not version.modern else data

    def _brews(self) -> bool:
        """Whether the mod needs Java for its brewing. 26.4 has recipe files for it."""
        return not self.mc.newest and any(isinstance(r, BrewingRecipe) for r in self.project.recipes)

    def _write_brewing(self, sub_package: str = "") -> None:
        """Every loader has its own way to add brewing recipes."""
        if self._brews():
            package = f"{self.pkg}.{sub_package}" if sub_package else self.pkg
            self._write_java(f"{self.cls}Brewing", generate_brewing_class(
                self.project, self.mc, package, f"{self.cls}Brewing", self.loader_name(),
            ), sub_package)

    def _has_client_class(self) -> bool:
        return bool(self.project.entities or self.project.screens or self.project.particles)

    @property
    def packets(self) -> list[Packet]:
        """The mod's own packets, and the one its text fields send."""
        text = text_packet(self.project)
        return [*self.project.packets, text] if text else self.project.packets

    def _write_java(self, name: str, code: str, sub_package: str = "") -> None:
        folder = self.module / "src" / "main" / "java" / self.pkg.replace(".", "/") / sub_package
        self._write_file(folder / f"{name}.java", newer_java(code, self.mc))

    def _writer(self, *imports: str, sub_package: str = "") -> JavaWriter:
        w = JavaWriter()
        w.set_package(f"{self.pkg}.{sub_package}" if sub_package else self.pkg)
        w.add_import(*imports)
        w.line()
        return w

    def _transparent_blocks(self) -> list[str]:
        return [b.java_constant for b in self.project.blocks if b.transparent]

    def _entity_blocks(self) -> list[Block]:
        return [b for b in self.project.blocks if b.block_entity]

    def _write_block_entities(self) -> None:
        mod_id, loader = self.project.mod_id, self.loader_name()
        for block in self._entity_blocks():
            screen = screen_of(self.project, block)
            self._write_java(
                block.java_class_name, generate_block_class(block, self.pkg, self.cls, self.mc, self.get, loader, screen),
            )
            self._write_java(
                block.entity_class_name,
                generate_block_entity_class(
                    block, self.pkg, self.cls, mod_id, self.mc, self.get, loader, screen,
                ),
            )
        self._write_block_entity_registry()

    def _write_entities(self) -> None:
        for entity in self.project.entities:
            name = entity.java_class_name
            rules = entity.spawn_rules
            entity = replace(entity, goals=[
                replace(g, params={**g.params, **{
                    setting: full_id(self.project, g.params[setting])
                    for setting, full_id in (("item", full_item_id), ("target", full_entity_id)) if setting in g.params
                }})
                for g in entity.goals
            ], spawn_rules=rules and replace(rules, blocks=[full_block_id(self.project, b) for b in rules.blocks]), **{
                name: full_sound_id(self.project, sound)
                for name in ("ambient_sound", "hurt_sound", "death_sound") if (sound := getattr(entity, name))
            })
            self._write_java(name, generate_entity_class(entity, self.pkg, self.mc))
            self._write_java(f"{name}Renderer", generate_entity_renderer(entity, self.pkg, self.cls, self.mc), "client")
        self._write_entity_registry()

    def _mobs(self) -> list[EntityType]:
        return [e for e in self.project.entities if is_mob(e)]

    def _spawning_mobs(self) -> list[EntityType]:
        return [e for e in self._mobs() if e.spawn_rules]

    def _spawn_biomes(self, entity: EntityType) -> list[str]:
        """Biomes and tags a mob spawns in, with the mod's own biomes given their full ID."""
        own = {b.biome_id for b in self.project.biomes}
        return [f"{self.project.mod_id}:{b}" if b in own else b for b in entity.spawn_rules.biomes]

    def _tab_entries(self) -> list[str]:
        """Registry fields shown in the mod's creative tab, items first so one of them is the icon."""
        return (
            [f"{self.cls}Items.{i.java_constant}" for i in self.project.items]
            + [f"{self.cls}Blocks.{b.java_constant}_ITEM" for b in self.project.blocks if b.has_block_item]
            + [f"{self.cls}Entities.{e.java_constant}_SPAWN_EGG" for e in self._mobs()]
        )

    def _toml(self, required: str) -> str:
        """Forge and NeoForge describe a mod the same way, apart from how a dependency is marked required."""
        project, loader = self.project, self.loader_name()
        # A JSON string is also a valid TOML string
        text = json.dumps
        return f"""modLoader="javafml"
loaderVersion="{self.pins["loader_range"]}"
license={text(project.license)}

[[mods]]
modId="{project.mod_id}"
version={text(project.version)}
displayName={text(project.name)}
description={text(project.description)}
authors={text(", ".join(project.authors))}

[[dependencies.{project.mod_id}]]
modId="{loader}"
{required}
versionRange="[{self.pins[loader]},)"
ordering="NONE"
side="BOTH"

[[dependencies.{project.mod_id}]]
modId="minecraft"
{required}
versionRange="[{project.mc_version}]"
ordering="NONE"
side="BOTH"
""" + "".join(f"""
[[dependencies.{project.mod_id}]]
modId="{mod}"
{required}
versionRange="[{version},)"
ordering="AFTER"
side="BOTH"
""" for mod, version in self.requires.items())

    def _start_mod_class(self, w: JavaWriter, header: str) -> None:
        w.add_import("com.mojang.logging.LogUtils", "org.slf4j.Logger")
        w.open_block(header)
        w.field("public static final", "String", "MOD_ID", to_java_string(self.project.mod_id))
        w.field("public static final", "Logger", "LOGGER", "LogUtils.getLogger()")
        w.line()
