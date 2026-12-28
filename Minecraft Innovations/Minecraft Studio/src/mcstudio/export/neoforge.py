"""NeoForge mod project exporter -- generates a complete ModDevGradle project."""

from __future__ import annotations

from mcstudio.codegen.java import JavaWriter

from .base import _register
from .deferred import DeferredExporter
from .java_mod import groovy_string

MOD_DEV_GRADLE = "2.0.152"


@_register
class NeoForgeExporter(DeferredExporter):
    versions = {
        "1.21.4": {"neoforge": "21.4.157", "loader_range": "[4,)"},
        "1.21.3": {"neoforge": "21.3.97", "loader_range": "[4,)"},
        "1.20.4": {"neoforge": "20.4.251", "loader_range": "[2,)"},
    }

    root_package = "net.neoforged.neoforge"
    bus_package = "net.neoforged.bus.api"
    dist_imports = ("net.neoforged.api.distmarker.Dist", "net.neoforged.fml.loading.FMLEnvironment")
    event_bus = ("NeoForge", "net.neoforged.neoforge.common.NeoForge")

    def loader_name(self) -> str:
        return "neoforge"

    # --- Gradle and metadata ---

    def _build_gradle(self) -> str:
        mod_id = self.project.mod_id
        data = "" if not self._generates_data else f"""        data {{
            {'serverData' if self.mc.at_least('1.21.4') else 'data'}()
            programArguments.addAll '--mod', '{mod_id}', '--server', '--output', file('build/datagen').absolutePath, '--existing', file('src/main/resources').absolutePath
        }}
"""
        return f"""plugins {{
    id 'java-library'
    id 'net.neoforged.moddev' version '{MOD_DEV_GRADLE}'
}}

version = {groovy_string(self.project.version)}
group = 'com.{mod_id}'

base {{
    archivesName = '{mod_id}'
}}

neoForge {{
    version = '{self.pins["neoforge"]}'
    runs {{
        client {{
            client()
        }}
        server {{
            server()
            programArgument '--nogui'
        }}
{data}    }}
    mods {{
        {mod_id} {{
            sourceSet sourceSets.main
        }}
    }}
}}

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
    options.release = {self.mc.java}
}}
{self._data_task('runData')}"""

    def _settings_gradle(self) -> str:
        return f"""pluginManagement {{
    repositories {{
        gradlePluginPortal()
        maven {{ url = 'https://maven.neoforged.net/releases' }}
    }}
}}

plugins {{
    // Downloads the right Java if it isn't installed
    id 'org.gradle.toolchains.foojay-resolver-convention' version '0.8.0'
}}

rootProject.name = '{self.project.mod_id}'
"""

    def _write_metadata(self) -> None:
        name = "neoforge.mods.toml" if self.mc.modern else "mods.toml"
        self._write_file(self.resources / "META-INF" / name, self._toml('type="required"'))
        self._write_json(self.resources / "pack.mcmeta", {
            "pack": {"description": self.project.description, "pack_format": self.mc.resource_pack_format},
        })

    # --- Java ---

    def _constructor(self, w: JavaWriter) -> str:
        w.add_import("net.neoforged.fml.common.Mod")
        if self.project.config:
            w.add_import("net.neoforged.fml.config.ModConfig")
        spec = f"ModConfig.Type.COMMON, {self.cls}Config.SPEC"
        if self.mc.modern:
            w.add_import("net.neoforged.fml.ModContainer")
            w.open_block(f"public {self.cls}(IEventBus modEventBus, ModContainer modContainer)")
            return f"modContainer.registerConfig({spec});"
        if self.project.config:
            w.add_import("net.neoforged.fml.ModLoadingContext")
        w.open_block(f"public {self.cls}(IEventBus modEventBus)")
        return f"ModLoadingContext.get().registerConfig({spec});"

    def _block_holder(self) -> tuple[str, str, str]:
        return "DeferredRegister.Blocks", "DeferredBlock<Block>", f"DeferredRegister.createBlocks({self.mod_id})"

    def _item_holder(self) -> tuple[str, str, str]:
        return "DeferredRegister.Items", "DeferredItem<Item>", f"DeferredRegister.createItems({self.mod_id})"

    def _holder(self, registry_type: str, type_name: str) -> str:
        return f"DeferredHolder<{registry_type}, {type_name}>"

    def _registry_imports(self) -> list[str]:
        package = "net.neoforged.neoforge.registries"
        return [f"{package}.{c}" for c in ("DeferredBlock", "DeferredHolder", "DeferredItem", "DeferredRegister")]

    def _spawn_egg(self) -> tuple[str, str]:
        if self.mc.modern:
            return "SpawnEggItem", "net.minecraft.world.item.SpawnEggItem"
        return "DeferredSpawnEggItem", "net.neoforged.neoforge.common.DeferredSpawnEggItem"

    def _spawn_placement_event(self) -> str:
        name = "RegisterSpawnPlacementsEvent" if self.mc.modern else "SpawnPlacementRegisterEvent"
        return f"net.neoforged.neoforge.event.entity.{name}"

    def _menu_type(self) -> str:
        return "net.neoforged.neoforge.common.extensions.IMenuTypeExtension.create"

    def _write_screen_factories(self, w: JavaWriter, calls: list[str]) -> None:
        w.add_import("net.neoforged.neoforge.client.event.RegisterMenuScreensEvent")
        w.open_block("private static void registerScreens(RegisterMenuScreensEvent event)")
        for call in calls:
            w.line(f"event.{call}")
        w.close_block()
