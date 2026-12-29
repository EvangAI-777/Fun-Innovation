"""Architectury exporter -- one project whose shared code builds into a mod for each loader.

The ``common`` module has the content, written against the Architectury API. The ``fabric``, ``neoforge`` and
``forge`` modules start it, and have what Architectury has no working way to share: data attachments, brewing, what draws
the particles, and the features and mobs that go into biomes.
"""

from __future__ import annotations

from pathlib import Path

from mcstudio.codegen.attachments import generate_attachments_class
from mcstudio.codegen.entity import default_attributes, spawn_placement
from mcstudio.codegen.datagen import generate_data_entry
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.codegen.network import split
from mcstudio.codegen.worldgen import _feature_to_generation_step, unique_features
from mcstudio.model.block import Block
from mcstudio.model.loot import LootFunction

from .base import _register
from .deferred import DeferredExporter
from .fabric import FabricExporter
from .forge import ForgeExporter
from .java_mod import JavaModExporter, groovy_string
from .neoforge import NeoForgeExporter

LOOM, PLUGIN, SHADOW = "1.10.455", "3.4.164", "8.3.6"
NEWER_TOOLS = "1.17.495", "3.5.171", "9.6.1"  # for Minecraft 1.21.11 and up, with Gradle 9

_FINISHED_JAR = """shadowJar {
    configurations = [project.configurations.shadowBundle]
    archiveClassifier = 'dev-shadow'
}

remapJar {
    inputFile.set shadowJar.archiveFile
}
"""
# Minecraft 26.1 and up comes with its real names, so there's nothing to translate at the end
_FINISHED_JAR_NAMED = """jar {
    archiveClassifier = 'dev'
}

shadowJar {
    configurations = [project.configurations.shadowBundle]
    archiveClassifier = null
}

assemble.dependsOn shadowJar
"""


class _LoaderModule(JavaModExporter):
    """One loader's module: its build file, what describes the mod to the loader, and the class that starts it."""

    label: str  # the loader's name inside class names

    def write(self, shared: ArchitecturyExporter) -> None:
        self.shared = shared
        self.requires = {"architectury": shared.pins["architectury"]}
        self._prepare(shared.project, shared.root / self.loader_name())
        self._write_file(self.root / "build.gradle", self._build_gradle())
        self._write_metadata()
        self._write_mod_class()
        self._write_biome_changes()
        self._write_brewing(self.loader_name())
        if self.project.particles:
            self._write_particle_class()
        if self.project.attachments:
            self._write_java(f"{self.cls}AttachmentsImpl", generate_attachments_class(
                self.project.attachments, self.pkg, self.cls, self.loader_name(), self.mc, shared=True,
            ), self.loader_name())

    def _module_gradle(self, dependencies: list[str], extra: str = "") -> str:
        loader = self.loader_name()
        named = self.shared.named
        elements = "" if named else ", configuration: 'namedElements'"
        lines = "".join(f"    {d}\n" for d in dependencies)
        # Forge makes a module of everything it finds at runtime, and Architectury already gives it the shared code
        runtime = "" if loader == "forge" else "    runtimeClasspath.extendsFrom common\n"
        return f"""plugins {{
    id 'com.gradleup.shadow'
}}

architectury {{
    platformSetupLoomIde()
    {self.label[0].lower()}{self.label[1:]}()
}}
{extra}
configurations {{
    common {{
        canBeResolved = true
        canBeConsumed = false
    }}
    compileClasspath.extendsFrom common
{runtime}    development{self.label}.extendsFrom common
    // What goes into the finished jar
    shadowBundle {{
        canBeResolved = true
        canBeConsumed = false
    }}
}}

dependencies {{
{lines}    {self.shared.dependency} 'dev.architectury:architectury-{loader}:{self.shared.pins["architectury"]}'
    common(project(path: ':common'{elements})) {{ transitive = false }}
    shadowBundle project(path: ':common', configuration: 'transformProduction{self.label}')
}}

{_FINISHED_JAR_NAMED if named else _FINISHED_JAR}"""

    def _open_mod_class(self, *imports: str) -> JavaWriter:
        return self._writer(f"{self.pkg}.{self.cls}", *imports, sub_package=self.loader_name())

    def _write_particle_class(self) -> None:
        """What draws the particles. Architectury has a registry for it, but in 15.0.3 (for 1.21.4) that does nothing."""
        w = self._writer(
            f"{self.bus_package}.IEventBus", *(f"{self.pkg}.client.{p.java_class_name}" for p in self.project.particles),
            sub_package=self.loader_name(),
        )
        name = f"{self.cls}{self.label}Particles"
        w.open_block(f"public class {name}")
        w.open_block("public static void register(IEventBus modEventBus)")
        w.line(f"modEventBus.addListener({name}::registerParticles);")
        w.close_block()
        w.line()
        self._write_particle_providers(w)
        w.close_block()
        self._write_java(name, w.build(), self.loader_name())

    def _write_bus_startup(self, w: JavaWriter) -> None:
        """The lines that Forge and NeoForge mods start with."""
        w.line(f"{self.cls}.init();")
        if self.project.attachments:
            w.line(f"{self.cls}AttachmentsImpl.register(modEventBus);")
        if self._brews():
            w.line(self._start_brewing())
        if self.shared._has_client_class():
            w.add_import(*self.dist_imports, f"{self.pkg}.client.{self.cls}Client")
            w.line(f"if (FMLEnvironment.{self.dist} == Dist.CLIENT) {self.cls}Client.register();")
        if self.project.particles:
            w.line(f"if (FMLEnvironment.{self.dist} == Dist.CLIENT) {self.cls}{self.label}Particles.register(modEventBus);")


class _FabricModule(_LoaderModule, FabricExporter):
    label = "Fabric"

    def _build_gradle(self) -> str:
        widener = f"\nloom {{\n    accessWidenerPath = file('src/main/resources/{self.shared.widener}')\n}}\n"
        return self._module_gradle([
            f"{self.shared.dependency} 'net.fabricmc:fabric-loader:{self.pins['loader']}'",
            f"{self.shared.dependency} 'net.fabricmc.fabric-api:fabric-api:{self.pins['fabric_api']}'",
        ], widener if self.shared.needs_widener else "") + self._data_run("../common/src/main/resources")

    def _metadata(self) -> dict:
        data = super()._metadata()
        if self.shared.needs_widener:
            self._write_file(
                self.resources / self.shared.widener,
                f"accessWidener v2 {'official' if self.shared.named else 'named'}\n" + "".join(self.shared.opened),
            )
            data["accessWidener"] = self.shared.widener
        return data

    def _entrypoints(self) -> dict[str, list[str]]:
        points = {"main": [f"{self.pkg}.fabric.{self.cls}Fabric"]}
        if self.shared._has_client_class():
            points["client"] = [f"{self.pkg}.fabric.{self.cls}FabricClient"]
        if self._generates_data:
            points["fabric-datagen"] = [f"{self.pkg}.fabric.{self.cls}DataGenerator"]
        return points

    def _write_mod_class(self) -> None:
        lines = [f"{self.cls}.init();"]
        if self.project.attachments:
            lines.append(f"{self.cls}AttachmentsImpl.register();")
        if self._changes_biomes():
            lines.append(f"{self.cls}FabricBiomes.register();")
        if self._brews():
            lines.append(f"{self.cls}Brewing.register();")
        if self._generates_data:
            self._write_java(f"{self.cls}DataGenerator", generate_data_entry(
                self.pkg, self.cls, "fabric", self.mc, bool(self.data_recipes), bool(self.data_tables), "fabric"), "fabric")
        parts = [("", "ModInitializer", "onInitialize", f"{self.pkg}.{self.cls}", lines)]
        if self.shared._has_client_class():
            client = f"{self.cls}Client"
            lines = [f"{client}.register();"]
            if self.project.particles:
                lines.append(f"{self.cls}FabricParticles.register();")
            parts.append((
                "Client", "ClientModInitializer", "onInitializeClient", f"{self.pkg}.client.{client}", lines,
            ))
        for suffix, interface, method, starts, body in parts:
            w = self._writer(f"net.fabricmc.api.{interface}", starts, sub_package="fabric")
            name = f"{self.cls}Fabric{suffix}"
            w.open_block(f"public class {name} implements {interface}")
            w.annotation("Override")
            w.open_block(f"public void {method}()")
            for line in body:
                w.line(line)
            w.close_block()
            w.close_block()
            self._write_java(name, w.build(), "fabric")

    def _write_particle_class(self) -> None:
        particles = f"{self.cls}Particles"
        w = self._writer(
            "net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry", f"{self.pkg}.{particles}",
            *(f"{self.pkg}.client.{p.java_class_name}" for p in self.project.particles), sub_package="fabric",
        )
        w.open_block(f"public class {self.cls}FabricParticles")
        w.open_block("public static void register()")
        for particle in self.project.particles:
            w.line(
                f"ParticleFactoryRegistry.getInstance().register({particles}.{particle.java_constant}.get(), "
                f"{particle.java_class_name}.Provider::new);"
            )
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}FabricParticles", w.build(), "fabric")

    def _changes_biomes(self) -> bool:
        return bool(unique_features(self.project.biomes) or self._spawning_mobs())

    def _write_biome_changes(self) -> None:
        if not self._changes_biomes():
            return
        w = self._writer("net.fabricmc.fabric.api.biome.v1.BiomeModifications", sub_package="fabric")
        w.open_block(f"public class {self.cls}FabricBiomes")
        w.open_block("public static void register()")
        for feature in unique_features(self.project.biomes):
            w.add_import(
                f"{self.pkg}.{self.cls}", "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
                "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceKey",
                "net.minecraft.resources.ResourceLocation", "net.minecraft.world.level.levelgen.GenerationStep",
            )
            step = _feature_to_generation_step(feature.feature_type)
            key = self.mc.key_expr("PLACED_FEATURE", self.mod_id, feature.feature_id)
            w.line(f"BiomeModifications.addFeature(BiomeSelectors.foundInOverworld(), GenerationStep.Decoration.{step}, {key});")
        for entity in self._spawning_mobs():
            w.add_import(f"{self.pkg}.{self.cls}Entities", "net.minecraft.world.entity.MobCategory")
            self._write_biome_spawn(w, entity, f"{self.cls}Entities.{entity.java_constant}.get()")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}FabricBiomes", w.build(), "fabric")


class _NeoForgeModule(_LoaderModule, NeoForgeExporter):
    label = "NeoForge"

    def _build_gradle(self) -> str:
        return self._module_gradle([f"neoForge 'net.neoforged:neoforge:{self.pins['neoforge']}'"])

    def _write_particle_class(self) -> None:
        if not self.mc.newest:
            return super()._write_particle_class()
        register, particles = "DependentDeferredRegister", f"{self.cls}Particles"
        w = self._writer(
            f"{self.bus_package}.IEventBus", f"net.neoforged.neoforge.client.registries.{register}", f"{self.pkg}.{self.cls}",
            f"{self.pkg}.{particles}", *(f"{self.pkg}.client.{p.java_class_name}" for p in self.project.particles),
            "net.minecraft.core.particles.ParticleType", "net.minecraft.core.particles.SimpleParticleType", "net.minecraft.core.registries.Registries",
            "net.neoforged.neoforge.registries.DeferredHolder", sub_package="neoforge",
        )
        name, holder = f"{self.cls}NeoForgeParticles", "DeferredHolder.<ParticleType<?>, SimpleParticleType>create"
        w.open_block(f"public class {name}")
        w.field("private static final", f"{register}.ParticleProviders", "PARTICLES", f"{register}.createParticleProviders({self.mod_id})")
        w.line()
        w.open_block("public static void register(IEventBus modEventBus)")
        for particle in self.project.particles:
            w.line(f"PARTICLES.registerSpriteRegistration({holder}(Registries.PARTICLE_TYPE, {particles}.{particle.java_constant}.getId()), {particle.java_class_name}.Provider::new);")
        w.line("PARTICLES.register(modEventBus);")
        w.close_block()
        w.close_block()
        self._write_java(name, w.build(), "neoforge")

    def _write_mod_class(self) -> None:
        w = self._open_mod_class("net.neoforged.bus.api.IEventBus", "net.neoforged.fml.common.Mod")
        w.annotation(f"Mod({self.mod_id})")
        w.open_block(f"public class {self.cls}NeoForge")
        w.open_block(f"public {self.cls}NeoForge(IEventBus modEventBus)")
        self._write_bus_startup(w)
        if self._needs_own_pack():
            w.line(f"{self.cls}Packs.register(modEventBus);")
            self._write_pack_class("neoforge")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}NeoForge", w.build(), "neoforge")


class _ForgeModule(_LoaderModule, ForgeExporter):
    label = "Forge"

    def _build_gradle(self) -> str:
        return self._module_gradle([f"forge 'net.minecraftforge:forge:{self.project.mc_version}-{self.pins['forge']}'"], """
// Loom leaves the client's libraries out of server runs, but not their native halves, which Forge can't start with
configurations.minecraftClientRuntimeLibraries.extendsFrom configurations.minecraftNatives
""")

    def _write_mod_class(self) -> None:
        w = self._open_mod_class(
            "dev.architectury.platform.forge.EventBuses",
            "net.minecraftforge.eventbus.api.IEventBus",
            "net.minecraftforge.fml.common.Mod",
            "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext",
        )
        w.annotation(f"Mod({self.mod_id})")
        w.open_block(f"public class {self.cls}Forge")
        w.open_block(f"public {self.cls}Forge()")
        w.line("IEventBus modEventBus = FMLJavaModLoadingContext.get().getModEventBus();")
        w.comment("Architectury registers the shared code's content on this bus")
        w.line(f"EventBuses.registerModEventBus({self.mod_id}, modEventBus);")
        self._write_bus_startup(w)
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}Forge", w.build(), "forge")


@_register
class ArchitecturyExporter(DeferredExporter):
    versions = {
        "26.4.1": {"architectury": "23.3.6", "modules": (_FabricModule, _NeoForgeModule)},
        "1.21.11": {"architectury": "19.0.1", "modules": (_FabricModule, _NeoForgeModule)},
        "1.21.4": {"architectury": "15.0.3", "modules": (_FabricModule, _NeoForgeModule)},
        "1.21.3": {"architectury": "14.0.4", "modules": (_FabricModule, _NeoForgeModule)},
        # The last version that Architectury also has for Forge
        "1.20.4": {"architectury": "11.1.17", "modules": (_FabricModule, _NeoForgeModule, _ForgeModule)},
    }

    bus = ""

    def loader_name(self) -> str:
        return "architectury"

    def _write_data_entry(self) -> None:
        """The Fabric module does it for all of them."""

    def _prepare(self, project, root: Path) -> None:
        super()._prepare(project, root)
        self.module = root / "common"
        self.resources = self.module / "src" / "main" / "resources"
        self.named = self.mc.at_least("26.1")
        self.dependency = "implementation" if self.named else "modImplementation"
        self.widener = f"{project.mod_id}.accesswidener"
        self.opened = self._opened()
        self.needs_widener = bool(self.opened)

    def _opened(self) -> list[str]:
        """What the shared code uses of Minecraft that is closed there. The loaders' own libraries open the most of it."""
        lines, package = [], "net/minecraft/world/level"
        if self.mc.modern and self._entity_blocks():  # Minecraft only lets itself create block entity types since 1.21.2
            lines.append(
                f"accessible method {package}/block/entity/BlockEntityType <init> "
                f"(L{package}/block/entity/BlockEntityType$BlockEntitySupplier;Ljava/util/Set;)V\n")
        if self.mc.newest and any(
            LootFunction.EXPLORATION_MAP in e.functions for t in self.data_tables for p in t.pools for e in p.entries
        ):  # for the Java data generation: what a treasure map is when it leads nowhere
            lines.append(
                f"accessible method {package}/storage/loot/functions/SetItemFunction <init> (Ljava/util/Optional;Lnet/minecraft/core/Holder;)V\n")
        return lines

    # --- Gradle and metadata ---

    def _build_gradle(self) -> str:
        mod_id = self.project.mod_id
        loom, plugin, shadow = NEWER_TOOLS if self.mc.newer else (LOOM, PLUGIN, SHADOW)
        loom_id = "dev.architectury.loom-no-remap" if self.named else "dev.architectury.loom"
        license, mappings = ("", "") if self.named else (
            "    loom {\n        silentMojangMappingsLicense()\n    }\n\n", "        mappings loom.officialMojangMappings()\n")
        return f"""plugins {{
    id '{loom_id}' version '{loom}' apply false
    id 'architectury-plugin' version '{plugin}'
    id 'com.gradleup.shadow' version '{shadow}' apply false
}}

architectury {{
    minecraft = '{self.project.mc_version}'
}}

allprojects {{
    group = 'com.{mod_id}'
    version = {groovy_string(self.project.version)}
}}

subprojects {{
    apply plugin: '{loom_id}'
    apply plugin: 'architectury-plugin'

    base {{
        archivesName = "{mod_id}-$project.name"
    }}

    // Without this, Gradle asks every other repository for these first. The pattern leaves out Loom's own
    // patched copies, which have a code after the group's name
    repositories {{
        [
            'dev.architectury'  : 'https://maven.architectury.dev/',
            'net.fabricmc'      : 'https://maven.fabricmc.net/',
            'net.minecraftforge': 'https://maven.minecraftforge.net/',
            'net.neoforged'     : 'https://maven.neoforged.net/releases/',
            'cpw.mods'          : 'https://maven.neoforged.net/releases/',
            'de.oceanlabs.mcp'  : 'https://maven.minecraftforge.net/',
        ].each {{ groupName, address ->
            exclusiveContent {{
                forRepository {{ maven {{ url = address }} }}
                filter {{ includeGroupByRegex(groupName.replace('.', '\\\\.') + '(\\\\.[a-z-]+)?') }}
            }}
        }}
    }}

{license}    dependencies {{
        minecraft 'com.mojang:minecraft:{self.project.mc_version}'
{mappings}    }}

    java {{
        withSourcesJar()
    }}

    tasks.withType(JavaCompile).configureEach {{
        options.encoding = 'UTF-8'
        options.release = {self.mc.java}
    }}
}}
"""

    def _settings_gradle(self) -> str:
        modules = "".join(f"include '{m().loader_name()}'\n" for m in self.pins["modules"])
        return f"""pluginManagement {{
    repositories {{
        maven {{ url = 'https://maven.architectury.dev/' }}
        maven {{ url = 'https://maven.fabricmc.net/' }}
        maven {{ url = 'https://maven.minecraftforge.net/' }}
        maven {{ url = 'https://maven.neoforged.net/releases/' }}
        mavenCentral()
        gradlePluginPortal()
    }}
}}

rootProject.name = '{self.project.mod_id}'

include 'common'
{modules}"""

    def _write_metadata(self) -> None:
        """The common module's build file, and the modules of the loaders."""
        modules = [module() for module in self.pins["modules"]]
        names = ", ".join(f"'{m.loader_name()}'" for m in modules)
        widener = ""
        if self.needs_widener:
            # Fabric looks for this file in its own module when the game starts. The other loaders allow it anyway
            path = f"src/main/resources/{self.widener}"
            widener = f"\nloom {{\n    accessWidenerPath = project(':fabric').file('{path}')\n}}\n"
        self._write_file(self.module / "build.gradle", f"""architectury {{
    common({names})
}}
{widener}
dependencies {{
    // Only for its @Environment annotation. Shared code can't use anything else of Fabric's
    {self.dependency} 'net.fabricmc:fabric-loader:{FabricExporter.versions[self.project.mc_version]["loader"]}'
    {self.dependency} 'dev.architectury:architectury:{self.pins["architectury"]}'
}}
""")
        for module in modules:
            module.write(self)
            if module.loader_name() != "fabric":
                self._write_file(module.root / "gradle.properties", f"loom.platform={module.loader_name()}\n")

    # --- Startup ---

    def _has_client_class(self) -> bool:
        return super()._has_client_class() or bool(self._transparent_blocks() and not self.mc.newest or split(self.packets)[1])

    def _constructor(self, w: JavaWriter) -> str:
        raise NotImplementedError("the loaders' modules have the constructors")

    def _write_mod_class(self) -> None:
        project = self.project
        w = self._writer()
        self._start_mod_class(w, f"public class {self.cls}")
        w.comment("Every loader's own mod class calls this")
        w.open_block("public static void init()")
        if project.config:
            w.add_import(
                "dev.architectury.registry.ReloadListenerRegistry", "net.minecraft.server.packs.PackType",
                "net.minecraft.server.packs.resources.ResourceManagerReloadListener", "net.minecraft.resources.ResourceLocation",
            )
            w.line(f"{self.cls}Config.load();")
            w.comment("/reload reads the settings again, so nobody has to restart a server for them")
            w.line(
                f"ReloadListenerRegistry.register(PackType.SERVER_DATA, (ResourceManagerReloadListener) manager -> {self.cls}Config.load(), "
                f"{self.mc.location('MOD_ID', 'config')});"
            )
        for present, part in (
            (project.blocks, "Blocks"),
            (self._entity_blocks(), "BlockEntities"),
            (project.items, "Items"),
            (project.sounds, "Sounds"),
            (project.particles, "Particles"),
            (project.potions, "Potions"),
            (self._needs_recipe_registry(), "Recipes"),
            (self.packets, "Network"),
            (project.screens, "Screens"),
            (project.entities, "Entities"),
            (self._tab_entries(), "CreativeTab"),
            (project.event_handlers, "Events"),
            (project.commands, "Commands"),
        ):
            if present:
                w.line(f"{self.cls}{part}.register();")
        w.line(f"LOGGER.info({to_java_string(f'Initializing {project.name}')});")
        w.close_block()
        w.close_block()
        self._write_java(self.cls, w.build())

    def _write_client_class(self) -> None:
        w = self._writer(sub_package="client")
        w.open_block(f"public class {self.cls}Client")
        w.open_block("public static void register()")
        layer_import, layer = (
            ("net.minecraft.client.renderer.chunk.ChunkSectionLayer", "ChunkSectionLayer.CUTOUT") if self.mc.newer
            else ("net.minecraft.client.renderer.RenderType", "RenderType.cutout()"))
        for block in self._transparent_blocks() if not self.mc.newest else ():  # 26.4 sees the holes in a picture by itself
            w.add_import(
                "dev.architectury.registry.client.rendering.RenderTypeRegistry", layer_import, f"{self.pkg}.{self.cls}Blocks",
            )
            w.line(f"{self.cls}Blocks.{block}.listen(block -> RenderTypeRegistry.register({layer}, block));")
        for entity in self.project.entities:
            w.add_import(
                "dev.architectury.registry.client.level.entity.EntityRendererRegistry", f"{self.pkg}.{self.cls}Entities",
            )
            w.line(
                f"EntityRendererRegistry.register({self.cls}Entities.{entity.java_constant}, "
                f"{entity.java_class_name}Renderer::new);"
            )
        screens = "client.gui.MenuScreenRegistry" if self.mc.newer else "menu.MenuRegistry"
        for screen in self.project.screens:
            w.add_import(f"dev.architectury.registry.{screens}", f"{self.pkg}.{self.cls}Screens")
            w.line(
                f"{self.cls}Screens.{screen.java_constant}.listen("
                f"menu -> {screens.rsplit('.', 1)[-1]}.registerScreenFactory(menu, {screen.screen_class_name}::new));"
            )
        if split(self.packets)[1]:
            w.line(f"{self.cls}ClientNetwork.register();")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}Client", w.build(), "client")

    # --- Registries ---

    def _create_register(self, registry: str) -> str:
        return f"DeferredRegister.create({self.mod_id}, Registries.{registry})"

    def _block_holder(self) -> tuple[str, str, str]:
        return "DeferredRegister<Block>", "RegistrySupplier<Block>", self._create_register("BLOCK")

    def _item_holder(self) -> tuple[str, str, str]:
        return "DeferredRegister<Item>", "RegistrySupplier<Item>", self._create_register("ITEM")

    def _holder(self, registry_type: str, type_name: str) -> str:
        return f"RegistrySupplier<{type_name}>"

    def _registry_imports(self) -> list[str]:
        package = "dev.architectury.registry.registries"
        return [f"{package}.DeferredRegister", f"{package}.RegistrySupplier", "net.minecraft.core.registries.Registries"]

    def _spawn_egg(self) -> tuple[str, str]:
        if self.mc.modern:
            return "SpawnEggItem", "net.minecraft.world.item.SpawnEggItem"
        return "ArchitecturySpawnEggItem", "dev.architectury.core.item.ArchitecturySpawnEggItem"

    def _menu_type(self) -> str:
        return "dev.architectury.registry.menu.MenuRegistry.ofExtended"

    def _spawn_placement_event(self) -> str:
        raise NotImplementedError("Architectury has a registry for this instead")

    def _write_screen_factories(self, w: JavaWriter, calls: list[str]) -> None:
        raise NotImplementedError("Architectury has a registry for this instead")

    def _cube_model(self, project: ModProject, block: Block | None, sides: dict[str, str]) -> dict:
        # The client class says which blocks are see-through, for all loaders
        return JavaModExporter._cube_model(self, project, block, sides)

    def _tab_builder(self, w: JavaWriter) -> tuple[str, str]:
        w.add_import("dev.architectury.registry.CreativeTabRegistry")
        return "CreativeTabRegistry.create(builder -> builder", ")"

    def _write_tabs(self, w: JavaWriter) -> list[str]:
        w.add_import("dev.architectury.registry.CreativeTabRegistry")
        return [
            f"CreativeTabRegistry.append(CreativeModeTabs.{item.creative_tab.name}, {item.java_constant});"
            for item in self.project.items
        ]

    def _write_entity_setup(self, w: JavaWriter) -> list[str]:
        w.add_import("dev.architectury.registry.level.entity.EntityAttributeRegistry")
        lines = []
        for entity in self.project.entities:
            attributes, attributes_import = default_attributes(entity, self.mc)
            if attributes_import:
                w.add_import(attributes_import)
            lines.append(f"EntityAttributeRegistry.register({entity.java_constant}, () -> {attributes});")
        for entity in self._spawning_mobs():
            placement, rule_import, rule = spawn_placement(entity, self.pkg)
            type_expr, type_import = self.mc.spawn_placement_type(placement)
            w.add_import(
                "dev.architectury.registry.level.entity.SpawnPlacementsRegistry",
                "net.minecraft.world.level.levelgen.Heightmap", type_import, rule_import,
            )
            lines.append(
                f"SpawnPlacementsRegistry.register({entity.java_constant}, {type_expr}, "
                f"Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, {rule_import.rsplit('.', 1)[-1]}::{rule});"
            )
        return lines

    def _write_brewing(self, sub_package: str = "") -> None:
        """Left to the loaders' modules, because Architectury has nothing for it."""

    def _write_biome_changes(self) -> None:
        """Left to the loaders' modules. Architectury has an API for it, but that does nothing on NeoForge."""
