"""Forge mod project exporter -- generates a complete ForgeGradle project."""

from __future__ import annotations

from mcstudio.codegen.java import JavaWriter
from mcstudio.model.loot import LootFunction

from .base import _register
from .deferred import DeferredExporter
from .java_mod import groovy_string


FORGE_GRADLE = "7.0.42"


@_register
class ForgeExporter(DeferredExporter):
    versions = {
        "26.4.1": {"forge": "68.0.2", "loader_range": "[68,)", "validator": "7.0.6"},
        "1.21.11": {"forge": "61.2.6", "loader_range": "[61,)", "validator": "7.0.5"},
        "1.21.4": {"forge": "54.1.0", "loader_range": "[54,)"},
        "1.21.3": {"forge": "53.1.0", "loader_range": "[53,)"},
        "1.20.4": {"forge": "49.2.0", "loader_range": "[49,)"},
        "1.20.1": {"forge": "47.3.0", "loader_range": "[47,)"},
    }

    root_package = "net.minecraftforge"
    dist_imports = ("net.minecraftforge.api.distmarker.Dist", "net.minecraftforge.fml.loading.FMLEnvironment")
    event_bus = ("MinecraftForge", "net.minecraftforge.common.MinecraftForge")

    def loader_name(self) -> str:
        return "forge"

    # --- Events. Since 1.21.6 each one has a bus of its own ---

    @property
    def bus_type(self) -> str:
        return "BusGroup" if self.mc.newer else "IEventBus"

    @property
    def bus_package(self) -> str:
        return "net.minecraftforge.eventbus.api" + ".bus" * self.mc.newer

    def _listen(self, event: str, method: str) -> str:
        if not self.mc.newer:
            return super()._listen(event, method)
        # A few still belong to the mod that listens
        bus = "getBus(modEventBus)" if event in ("GatherDataEvent", "FMLClientSetupEvent") else "BUS"
        return f"{event}.{bus}.addListener({method});"

    def _listen_to_the_game(self, w: JavaWriter) -> None:
        if not self.mc.newer:
            return super()._listen_to_the_game(w)
        if self._generates_data:
            w.add_import("net.minecraftforge.data.event.GatherDataEvent")
        if self.project.event_handlers:
            w.add_import("java.lang.invoke.MethodHandles")
            w.line(f"BusGroup.DEFAULT.register(MethodHandles.lookup(), {self.cls}Events.class);")
        if self.project.commands:
            w.add_import("net.minecraftforge.event.RegisterCommandsEvent")
            w.line(f"RegisterCommandsEvent.BUS.addListener({self.cls}Commands::register);")

    # --- Gradle and metadata ---

    def _gradle_properties(self) -> str:
        # Forge looks for a mod's classes and its mods.toml in the same place, and ForgeGradle 7 only puts them together when it's told to
        return super()._gradle_properties() + "net.minecraftforge.gradle.merge-source-sets=true\n" * self.mc.newer

    def _build_gradle_newer(self) -> str:
        """For ForgeGradle 7. It finds the mod by itself."""
        mod_id = self.project.mod_id
        vendor = groovy_string(", ".join(self.project.authors) or mod_id)
        opened = "    accessTransformers = files('src/main/resources/META-INF/accesstransformer.cfg')\n" if self._opened() else ""
        mappings = "" if self.mc.newest else f"    mappings channel: 'official', version: '{self.project.mc_version}'\n"
        # Forge 26.4 stumbles over its own client registries when it's asked for the server's data alone
        data = "" if not self._generates_data else f"""        register('data') {{
            args '--mod', '{mod_id}', '--all', '--output', file('build/datagen'), '--existing', file('src/main/resources')
        }}
"""
        return f"""plugins {{
    id 'java'
    id 'eclipse'
    id 'idea'
    id 'net.minecraftforge.gradle' version '{FORGE_GRADLE}'
}}

version = {groovy_string(self.project.version)}
group = 'com.{mod_id}'

base {{
    archivesName = '{mod_id}'
}}

java.toolchain.languageVersion = JavaLanguageVersion.of({self.mc.java})

minecraft {{
{mappings}{opened}    runs {{
        configureEach {{
            workingDir = layout.projectDirectory.dir('run')
        }}
        register('client')
        register('server') {{
            args '--nogui'
        }}
{data}    }}
}}

repositories {{
    minecraft.mavenizer(it)
    maven fg.forgeMaven
    maven fg.minecraftLibsMaven
    mavenCentral()
}}

dependencies {{
    implementation minecraft.dependency('net.minecraftforge:forge:{self.project.mc_version}-{self.pins["forge"]}')
    // Checks the event listeners while it compiles
    annotationProcessor 'net.minecraftforge:eventbus-validator:{self.pins["validator"]}'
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
}}

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
}}
{self._data_task('runData')}"""

    def _opened(self) -> list[str]:
        """What the mod uses of Minecraft that Forge 26.4 leaves closed, as its access transformer has it."""
        if not self.mc.newest:
            return []
        lines = []
        if self.project.particles:
            lines += [
                "# Forge has no way yet to register a particle that has pictures. This is how Minecraft registers its own",
                "public net.minecraft.client.particle.ParticleResources register(Lnet/minecraft/core/WritableRegistry;"
                "Lnet/minecraft/core/particles/ParticleType;Lnet/minecraft/client/particle/ParticleResources$SpriteParticleRegistration;)V",
            ]
        entries = [e for t in self.data_tables for p in t.pools for e in p.entries]
        if any(LootFunction.EXPLORATION_MAP in e.functions for e in entries):
            lines += [
                "# For the Java data generation: what a treasure map is when it leads nowhere",
                "public net.minecraft.world.level.storage.loot.functions.SetItemFunction <init>(Ljava/util/Optional;Lnet/minecraft/core/Holder;)V",
            ]
        return lines

    def _build_gradle(self) -> str:
        if self.mc.newer:
            return self._build_gradle_newer()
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
    id 'org.gradle.toolchains.foojay-resolver-convention' version '{'1.0.0' if self.mc.newer else '0.8.0'}'
}}

rootProject.name = '{self.project.mod_id}'
"""

    def _write_metadata(self) -> None:
        self._write_file(self.resources / "META-INF" / "mods.toml", self._toml("mandatory=true"))
        # One file for the mod's resources and its data, and Forge's own has the number for data in it
        formats = self.mc.pack_formats(self.mc.data_pack_format if self.mc.newer else self.mc.resource_pack_format)
        self._write_json(self.resources / "pack.mcmeta", {"pack": {"description": self.project.description, **formats}})
        if opened := self._opened():
            self._write_file(self.resources / "META-INF" / "accesstransformer.cfg", "\n".join(opened) + "\n")

    # --- Java ---

    def _constructor(self, w: JavaWriter) -> str:
        w.add_import("net.minecraftforge.fml.common.Mod", "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext")
        if self.project.config:
            w.add_import("net.minecraftforge.fml.config.ModConfig")
        if self.mc.modern:
            w.open_block(f"public {self.cls}(FMLJavaModLoadingContext context)")
            w.line("BusGroup modEventBus = context.getModBusGroup();" if self.mc.newer else "IEventBus modEventBus = context.getModEventBus();")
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

    def _write_client_class(self) -> None:
        """In 26.4 what only the client has is in registries too, and Forge fills them like all others."""
        if not self.mc.newest:
            return super()._write_client_class()
        project, cls = self.project, f"{self.cls}Client"
        w = self._writer(f"{self.bus_package}.BusGroup", sub_package="client")
        w.open_block(f"public class {cls}")
        starts = []
        if project.entities or project.screens:
            w.add_import("net.minecraft.client.core.registries.ClientRegistries", "net.minecraftforge.registries.DeferredRegister", f"{self.pkg}.{self.cls}")
        for things, part, kind, field, key in (
            (project.entities, "Entities", "EntityRendererProvider<?>", "RENDERERS", "ENTITY_RENDERER"),
            (project.screens, "Screens", "MenuScreens.ScreenConstructor<?, ?>", "SCREENS", "MENU_SCREEN"),
        ):
            if things:
                w.field("private static final", f"DeferredRegister<{kind}>", field, f"DeferredRegister.create(ClientRegistries.{key}, {self.mod_id})")
                starts.append(f"{field}.register(modEventBus);")
        w.line()
        w.open_block("public static void register(BusGroup modEventBus)")
        if project.entities:
            w.add_import("net.minecraft.client.renderer.entity.EntityRendererProvider")
            for e in project.entities:
                w.add_import(f"{self.pkg}.{e.java_class_name}")
                w.line(f'RENDERERS.register("{e.entity_id}", () -> (EntityRendererProvider<{e.java_class_name}>) {e.java_class_name}Renderer::new);')
        if project.screens:
            w.add_import("net.minecraft.client.gui.screens.MenuScreens")
            for s in project.screens:
                menu, screen = s.menu_class_name, s.screen_class_name
                w.add_import(f"{self.pkg}.{menu}")
                w.line(f'SCREENS.register("{s.screen_id}", () -> (MenuScreens.ScreenConstructor<{menu}, {screen}>) {screen}::new);')
        for line in starts:
            w.line(line)
        if project.particles:
            w.add_import("net.minecraftforge.registries.RegisterEvent")
            w.line(f"RegisterEvent.getBus(modEventBus).addListener({cls}::registerParticles);")
        w.close_block()
        if project.particles:
            w.add_import(
                "net.minecraft.client.core.registries.ClientRegistries", "net.minecraft.client.particle.ParticleProvider",
                "net.minecraft.client.particle.ParticleResources", "net.minecraft.core.WritableRegistry", f"{self.pkg}.{self.cls}Particles",
            )
            w.line()
            w.open_block("private static void registerParticles(RegisterEvent event)")
            w.line("if (!event.getRegistryKey().equals(ClientRegistries.PARTICLE_PROVIDER)) return;")
            w.line("WritableRegistry<ParticleProvider<?>> registry = (WritableRegistry<ParticleProvider<?>>) event.<ParticleProvider<?>>getVanillaRegistry();")
            for p in project.particles:
                w.line(f"ParticleResources.register(registry, {self.cls}Particles.{p.java_constant}.get(), {p.java_class_name}.Provider::new);")
            w.close_block()
        w.close_block()
        self._write_java(cls, w.build(), "client")
