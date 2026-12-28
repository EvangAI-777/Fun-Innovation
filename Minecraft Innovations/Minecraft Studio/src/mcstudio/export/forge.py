"""Forge mod project exporter -- generates a complete ForgeGradle project."""

from __future__ import annotations

from mcstudio.codegen.java import JavaWriter

from .base import _register
from .deferred import DeferredExporter
from .java_mod import groovy_string


@_register
class ForgeExporter(DeferredExporter):
    versions = {
        "1.21.4": {"forge": "54.1.0", "loader_range": "[54,)"},
        "1.21.3": {"forge": "53.1.0", "loader_range": "[53,)"},
        "1.20.4": {"forge": "49.2.0", "loader_range": "[49,)"},
        "1.20.1": {"forge": "47.3.0", "loader_range": "[47,)"},
    }

    root_package = "net.minecraftforge"
    bus_package = "net.minecraftforge.eventbus.api"
    dist_imports = ("net.minecraftforge.api.distmarker.Dist", "net.minecraftforge.fml.loading.FMLEnvironment")
    event_bus = ("MinecraftForge", "net.minecraftforge.common.MinecraftForge")

    def loader_name(self) -> str:
        return "forge"

    # --- Gradle and metadata ---

    def _build_gradle(self) -> str:
        mod_id = self.project.mod_id
        vendor = groovy_string(", ".join(self.project.authors) or mod_id)
        # Forge ran on SRG names up to 1.20.4 and on official names since
        reobf = "" if self.mc.modern else "    finalizedBy 'reobfJar'\n"
        no_reobf = "    reobf = false\n" if self.mc.modern else ""
        run = """            workingDirectory project.file('run')
            property 'forge.logging.console.level', 'debug'
            mods {{ {mod_id} {{ source sourceSets.main }} }}""".format(mod_id=mod_id)
        data = "" if not self._generates_data else f"""        data {{
{run}
            args '--mod', '{mod_id}', '--server', '--output', file('build/datagen'), '--existing', file('src/main/resources')
        }}
"""
        return f"""plugins {{
    id 'eclipse'
    id 'idea'
    id 'net.minecraftforge.gradle' version '[6.0.24,6.2)'
}}

version = {groovy_string(self.project.version)}
group = 'com.{mod_id}'

base {{
    archivesName = '{mod_id}'
}}

minecraft {{
    mappings channel: 'official', version: '{self.project.mc_version}'
{no_reobf}    runs {{
        client {{
{run}
        }}
        server {{
{run}
            args '--nogui'
        }}
{data}    }}
}}

dependencies {{
    minecraft 'net.minecraftforge:forge:{self.project.mc_version}-{self.pins["forge"]}'
}}

tasks.named('jar', Jar).configure {{
    manifest {{
        attributes([
            'Specification-Title'   : '{mod_id}',
            'Specification-Vendor'  : {vendor},
            'Specification-Version' : '1',
            'Implementation-Title'  : '{mod_id}',
            'Implementation-Version': project.version,
            'Implementation-Vendor' : {vendor},
        ])
    }}
{reobf}}}

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
    options.release = {self.mc.java}
}}

// Forge expects a mod's classes and resources in one folder
sourceSets.each {{
    def dir = layout.buildDirectory.dir("sourcesSets/$it.name")
    it.output.resourcesDir = dir
    it.java.destinationDirectory = dir
}}
{self._data_task('runData')}"""

    def _settings_gradle(self) -> str:
        return f"""pluginManagement {{
    repositories {{
        gradlePluginPortal()
        maven {{ url = 'https://maven.minecraftforge.net/' }}
    }}
}}

plugins {{
    // Downloads the right Java if it isn't installed
    id 'org.gradle.toolchains.foojay-resolver-convention' version '0.8.0'
}}

rootProject.name = '{self.project.mod_id}'
"""

    def _write_metadata(self) -> None:
        self._write_file(self.resources / "META-INF" / "mods.toml", self._toml("mandatory=true"))
        self._write_json(self.resources / "pack.mcmeta", {
            "pack": {"description": self.project.description, "pack_format": self.mc.resource_pack_format},
        })

    # --- Java ---

    def _constructor(self, w: JavaWriter) -> str:
        w.add_import("net.minecraftforge.fml.common.Mod", "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext")
        if self.project.config:
            w.add_import("net.minecraftforge.fml.config.ModConfig")
        if self.mc.modern:
            w.open_block(f"public {self.cls}(FMLJavaModLoadingContext context)")
            w.line("IEventBus modEventBus = context.getModEventBus();")
            owner = "context"
        else:
            # Older versions can't pass the context in, and it doesn't register configs itself yet
            w.open_block(f"public {self.cls}()")
            w.line("IEventBus modEventBus = FMLJavaModLoadingContext.get().getModEventBus();")
            owner = "ModLoadingContext.get()"
            if self.project.config:
                w.add_import("net.minecraftforge.fml.ModLoadingContext")
        return f"{owner}.registerConfig(ModConfig.Type.COMMON, {self.cls}Config.SPEC);"

    def _block_holder(self) -> tuple[str, str, str]:
        return (
            "DeferredRegister<Block>", "RegistryObject<Block>",
            f"DeferredRegister.create(ForgeRegistries.BLOCKS, {self.mod_id})",
        )

    def _item_holder(self) -> tuple[str, str, str]:
        return (
            "DeferredRegister<Item>", "RegistryObject<Item>",
            f"DeferredRegister.create(ForgeRegistries.ITEMS, {self.mod_id})",
        )

    def _holder(self, registry_type: str, type_name: str) -> str:
        return f"RegistryObject<{type_name}>"

    def _registry_imports(self) -> list[str]:
        return [
            "net.minecraftforge.registries.DeferredRegister",
            "net.minecraftforge.registries.ForgeRegistries",
            "net.minecraftforge.registries.RegistryObject",
        ]

    def _spawn_egg(self) -> tuple[str, str]:
        if self.mc.modern:
            return "SpawnEggItem", "net.minecraft.world.item.SpawnEggItem"
        return "ForgeSpawnEggItem", "net.minecraftforge.common.ForgeSpawnEggItem"

    def _spawn_placement_event(self) -> str:
        return "net.minecraftforge.event.entity.SpawnPlacementRegisterEvent"

    def _menu_type(self) -> str:
        return "net.minecraftforge.common.extensions.IForgeMenuType.create"

    def _write_screen_factories(self, w: JavaWriter, calls: list[str]) -> None:
        w.add_import("net.minecraft.client.gui.screens.MenuScreens", "net.minecraftforge.fml.event.lifecycle.FMLClientSetupEvent")
        w.open_block("private static void registerScreens(FMLClientSetupEvent event)")
        w.comment("Mods start at the same time as each other, and this list isn't made for that")
        w.open_block("event.enqueueWork(() ->")
        for call in calls:
            w.line(f"MenuScreens.{call}")
        w.close_block(");")
        w.close_block()
