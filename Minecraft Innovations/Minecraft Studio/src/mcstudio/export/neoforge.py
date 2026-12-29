"""NeoForge mod project exporter -- generates a complete ModDevGradle project."""

from __future__ import annotations

from mcstudio.codegen.java import JavaWriter, to_java_string

from .base import _register, changes_minecraft
from .deferred import DeferredExporter
from .java_mod import groovy_string

MOD_DEV_GRADLE = "2.0.152"


@_register
class NeoForgeExporter(DeferredExporter):
    versions = {
        "26.4.1": {"neoforge": "26.4.1.7-beta", "loader_range": "[4,)"},
        "1.21.11": {"neoforge": "21.11.48", "loader_range": "[4,)"},
        "1.21.4": {"neoforge": "21.4.157", "loader_range": "[4,)"},
        "1.21.3": {"neoforge": "21.3.97", "loader_range": "[4,)"},
        "1.20.4": {"neoforge": "20.4.251", "loader_range": "[2,)"},
    }

    root_package = "net.neoforged.neoforge"
    bus_package = "net.neoforged.bus.api"
    dist_imports = ("net.neoforged.api.distmarker.Dist", "net.neoforged.fml.loading.FMLEnvironment")
    event_bus = ("NeoForge", "net.neoforged.neoforge.common.NeoForge")

    @property
    def dist(self) -> str:
        return "getDist()" if self.mc.newer else "dist"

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
    id 'org.gradle.toolchains.foojay-resolver-convention' version '{'1.0.0' if self.mc.newer else '0.8.0'}'
}}

rootProject.name = '{self.project.mod_id}'
"""

    def _write_metadata(self) -> None:
        name = "neoforge.mods.toml" if self.mc.modern else "mods.toml"
        self._write_file(self.resources / "META-INF" / name, self._toml('type="required"'))
        # One file for the mod's resources and its data. NeoForge's own has the number for data in it, and complains about others
        formats = self.mc.pack_formats(self.mc.data_pack_format if self.mc.newer else self.mc.resource_pack_format)
        self._write_json(self.resources / "pack.mcmeta", {
            "pack": {"description": self.project.description, **formats},
        })

    # --- Java ---

    def _needs_own_pack(self) -> bool:
        """In 1.20.4 NeoForge puts the mods' files under Minecraft's, and a mod that changes one of Minecraft's changes nothing."""
        return not self.mc.modern and changes_minecraft(self.project)

    def _write_mod_class(self) -> None:
        super()._write_mod_class()
        if self._needs_own_pack():
            self._write_pack_class()

    def _listen_to_the_game(self, w: JavaWriter) -> None:
        if self._needs_own_pack():
            w.line(f"{self.cls}Packs.register(modEventBus);")
        super()._listen_to_the_game(w)

    def _write_pack_class(self, sub_package: str = "") -> None:
        w = self._writer(
            "java.nio.file.Path", "java.util.Set", "net.minecraft.network.chat.Component", "net.minecraft.server.packs.PackType",
            "net.minecraft.server.packs.PathPackResources", "net.minecraft.server.packs.repository.BuiltInPackSource",
            "net.minecraft.server.packs.repository.Pack", "net.minecraft.server.packs.repository.PackSource",
            "net.neoforged.bus.api.IEventBus", "net.neoforged.fml.ModList", "net.neoforged.neoforge.event.AddPackFindersEvent",
            *([f"{self.pkg}.{self.cls}"] if sub_package else []), sub_package=sub_package,
        )
        name = f"{self.cls}Packs"
        w.comment("NeoForge for 1.20.4 puts the mods' files under Minecraft's own. This puts what the mod changes in Minecraft on top")
        w.open_block(f"public class {name}")
        w.open_block("public static void register(IEventBus modEventBus)")
        w.line(f"modEventBus.addListener({name}::addPack);")
        w.close_block()
        w.line()
        w.open_block("private static void addPack(AddPackFindersEvent event)")
        w.line("if (event.getPackType() != PackType.CLIENT_RESOURCES) return;")
        w.comment("The mod that this class is in. While you work on it, Architectury has the shared files in one of their own")
        w.line(f"String mod = {self.cls}.class.getModule().getName();")
        w.line("Path files = ModList.get().getModFileById(mod).getFile().getSecureJar().getRootPath();")
        w.line("event.addRepositorySource(packs -> packs.accept(Pack.readMetaAndCreate(")
        w.line(f"    {self.mod_id} + \"_changes\", Component.literal({to_java_string(self.project.name)}), true,")
        w.line("    BuiltInPackSource.fromName(id -> new PathPackResources(id, files, true) {")
        w.line("        @Override")
        w.line("        public Set<String> getNamespaces(PackType type) {")
        w.line('            return Set.of("minecraft");')
        w.line("        }")
        w.line("    }), PackType.CLIENT_RESOURCES, Pack.Position.TOP, PackSource.BUILT_IN)));")
        w.close_block()
        w.close_block()
        self._write_java(name, w.build(), sub_package)

    def _constructor(self, w: JavaWriter) -> str:
        w.add_import("net.neoforged.fml.common.Mod")
        if self.project.config:
            w.add_import("net.neoforged.fml.config.ModConfig")
        spec = f"ModConfig.Type.COMMON, {self.cls}Config.SPEC"
        if self.mc.newest:
            # COMMON has another name now. The file keeps the one it had, and with it what somebody changed in there
            spec = f'ModConfig.Type.LOCAL, {self.cls}Config.SPEC, MOD_ID + "-common.toml"'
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

    def _write_client_class(self) -> None:
        """Since 26.4 there is a register for each kind of thing that only the client has."""
        if not self.mc.newest:
            return super()._write_client_class()
        project, cls = self.project, f"{self.cls}Client"
        w = self._writer("net.neoforged.bus.api.IEventBus", sub_package="client")
        w.open_block(f"public class {cls}")
        lines = []
        for things, part, kind, field, call in (
            (project.entities, "Entities", "EntityRenderers", "RENDERERS", "registerRenderer({0}, {1}Renderer::new)"),
            (project.screens, "Screens", "MenuScreen", "SCREENS", "registerScreen({0}, {1}::new)"),
            (project.particles, "Particles", "ParticleProviders", "PARTICLES", "registerSpriteRegistration({0}, {1}.Provider::new)"),
        ):
            if not things:
                continue
            w.add_import(f"{self.pkg}.{self.cls}{part}", "net.neoforged.neoforge.client.registries.DependentDeferredRegister")
            create = "createMenuScreens" if kind == "MenuScreen" else f"create{kind}"
            w.add_import(f"{self.pkg}.{self.cls}")
            w.field("private static final", f"DependentDeferredRegister.{kind}", field, f"DependentDeferredRegister.{create}({self.mod_id})")
            for thing in things:
                name = thing.screen_class_name if part == "Screens" else thing.java_class_name
                lines.append(f"{field}.{call.format(f'{self.cls}{part}.{thing.java_constant}', name)};")
            lines.append(f"{field}.register(modEventBus);")
        w.line()
        w.open_block("public static void register(IEventBus modEventBus)")
        for line in lines:
            w.line(line)
        w.close_block()
        w.close_block()
        self._write_java(cls, w.build(), "client")

    def _write_screen_factories(self, w: JavaWriter, calls: list[str]) -> None:
        w.add_import("net.neoforged.neoforge.client.event.RegisterMenuScreensEvent")
        w.open_block("private static void registerScreens(RegisterMenuScreensEvent event)")
        for call in calls:
            w.line(f"event.{call}")
        w.close_block()
