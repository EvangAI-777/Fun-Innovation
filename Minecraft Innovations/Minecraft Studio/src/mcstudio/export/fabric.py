"""Fabric mod project exporter -- generates a complete Fabric Loom Gradle project."""

from __future__ import annotations

from mcstudio.codegen.entity import default_attributes, is_mob, spawn_placement
from mcstudio.codegen.potions import new_potion, write_effect_lookup
from mcstudio.codegen.recipes import nbt_serializers, new_recipe_type, new_serializer, write_nbt_serializers, write_simple_type
from mcstudio.codegen.particles import NEW_TYPE, write_bursts
from mcstudio.codegen.java import to_java_string, to_pascal_case
from mcstudio.codegen.worldgen import generate_fabric_biome_modifications, unique_features
from mcstudio.codegen.network import split
from mcstudio.codegen.screens import block_of, write_openers
from mcstudio.model.entity import EntityType

from .base import _register
from .java_mod import JavaModExporter, groovy_string


_CLIENT_REGISTRIES = "net.minecraft.client.core.registries"


@_register
class FabricExporter(JavaModExporter):
    versions = {
        "26.4.1": {"fabric_api": "0.170.1+26.4.1", "loader": "0.20.1", "loom": "1.20.2"},
        # Built with the newest loader, but Fabric API asks for this one there, and Quilt Loader stands in for 0.19.5
        "1.21.11": {"fabric_api": "0.141.7+1.21.11", "loader": "0.20.1", "loom": "1.20.2", "oldest_loader": "0.17.3"},
        "1.21.4": {"fabric_api": "0.119.4+1.21.4", "loader": "0.16.10", "loom": "1.9.2"},
        "1.21.3": {"fabric_api": "0.114.1+1.21.3", "loader": "0.16.10", "loom": "1.9.2"},
        "1.20.4": {"fabric_api": "0.97.3+1.20.4", "loader": "0.16.10", "loom": "1.9.2"},
    }

    # Where Quilt differs
    loom_plugin = "fabric-loom"
    loader_artifact = "net.fabricmc:fabric-loader"
    mavens = ["https://maven.fabricmc.net/"]

    def loader_name(self) -> str:
        return "fabric"

    # --- Gradle and metadata ---

    def _api_artifact(self) -> str:
        return f"net.fabricmc.fabric-api:fabric-api:{self.pins['fabric_api']}"

    def _maven_lines(self, indent: str) -> str:
        return "".join(f"{indent}maven {{ url = '{url}' }}\n" for url in self.mavens)

    def _build_gradle(self) -> str:
        # Minecraft 26.1 and up comes with its real names, so there's nothing to translate
        named = self.mc.at_least("26.1")
        plugin = "net.fabricmc.fabric-loom" if named else self.loom_plugin
        mappings, dependency = ("", "implementation") if named else ("    mappings loom.officialMojangMappings()\n", "modImplementation")
        return f"""plugins {{
    id '{plugin}' version '{self.pins["loom"]}'
}}

version = {groovy_string(self.project.version)}
group = 'com.{self.project.mod_id}'

base {{
    archivesName = '{self.project.mod_id}'
}}

repositories {{
{self._maven_lines("    ")}}}

dependencies {{
    minecraft 'com.mojang:minecraft:{self.project.mc_version}'
{mappings}    {dependency} '{self.loader_artifact}:{self.pins["loader"]}'
    {dependency} '{self._api_artifact()}'
}}

java {{
    withSourcesJar()
}}

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
    options.release = {self.mc.java}
}}
{self._named_code()}{self._data_run()}"""

    def _named_code(self) -> str:
        """Which code belongs to the mod. Only Quilt wants to be told."""
        return ""

    def _data_run(self, into: str = "src/main/resources") -> str:
        """The run that generates data, and the task that uses it."""
        if not self._generates_data:
            return ""
        return f"""
loom {{
    runs {{
        datagen {{
            inherit server
            name 'Data Generation'
            vmArg '-Dfabric-api.datagen'
            vmArg "-Dfabric-api.datagen.output-dir=${{file('build/datagen')}}"
            vmArg '-Dfabric-api.datagen.modid={self.project.mod_id}'
            runDir 'build/datagen-run'
        }}
    }}
}}
""" + self._data_task("runDatagen", into)

    def _settings_gradle(self) -> str:
        return f"""pluginManagement {{
    repositories {{
{self._maven_lines("        ")}        mavenCentral()
        gradlePluginPortal()
    }}
}}

rootProject.name = '{self.project.mod_id}'
"""

    def _has_client_class(self) -> bool:
        return bool(self.project.entities or self._transparent_blocks() and not self.mc.newest or self.project.screens or self.project.particles or split(self.packets)[1])

    def _entrypoints(self) -> dict[str, list[str]]:
        points = {"main": [f"{self.pkg}.{self.cls}"]}
        if self._has_client_class():
            points["client"] = [f"{self.pkg}.client.{self.cls}Client"]
        if self._generates_data:
            points["fabric-datagen"] = [f"{self.pkg}.datagen.{self.cls}DataGenerator"]
        return points

    def _write_metadata(self) -> None:
        self._write_json(self.resources / "fabric.mod.json", self._metadata())

    def _metadata(self) -> dict:
        project = self.project
        return {
            "schemaVersion": 1,
            "id": project.mod_id,
            "version": project.version,
            "name": project.name,
            "description": project.description,
            "authors": project.authors,
            "contact": {},
            "license": project.license,
            "environment": "*",
            "entrypoints": self._entrypoints(),
            "depends": {
                "fabricloader": f">={self.pins.get('oldest_loader', self.pins['loader'])}",
                "minecraft": f"~{project.mc_version}",
                "java": f">={self.mc.java}",
                "fabric-api": "*",
                **{mod: f">={version}" for mod, version in self.requires.items()},
            },
        }

    # --- Java ---

    def _write_mod_class(self) -> None:
        w = self._writer("net.fabricmc.api.ModInitializer")
        self._start_mod_class(w, f"public class {self.cls} implements ModInitializer")
        w.annotation("Override")
        w.open_block("public void onInitialize()")
        self._write_startup(w)
        w.close_block()
        w.close_block()
        self._write_java(self.cls, w.build())

    def _write_config_reload(self, w) -> None:
        w.add_import("net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents")
        w.line(f"ServerLifecycleEvents.END_DATA_PACK_RELOAD.register((server, resources, success) -> {self.cls}Config.load());")

    def _write_startup(self, w) -> None:
        project = self.project
        if project.config:
            w.line(f"{self.cls}Config.load();")
            w.comment("/reload reads the settings again, so nobody has to restart a server for them")
            self._write_config_reload(w)
        for present, part in (
            (project.blocks, "Blocks"),
            (self._entity_blocks(), "BlockEntities"),
            (project.items, "Items"),
            (project.sounds, "Sounds"),
            (project.particles, "Particles"),
            (project.potions, "Potions"),
            (self._brews(), "Brewing"),
            (self._needs_recipe_registry(), "Recipes"),
            (project.attachments, "Attachments"),
            (self.packets, "Network"),
            (project.screens, "Screens"),
            (project.entities, "Entities"),
            (self._tab_entries(), "CreativeTab"),
            (project.event_handlers, "Events"),
            (project.commands, "Commands"),
        ):
            if present:
                w.line(f"{self.cls}{part}.register();")
        for biome in project.biomes:
            if biome.features:
                w.line(f"{to_pascal_case(biome.biome_id)}BiomeFeatures.register();")
        w.line(f"LOGGER.info({to_java_string(f'Initializing {project.name}')});")

    def _register_expr(self, registry: str, path: str, value: str) -> str:
        return f"Registry.register(BuiltInRegistries.{registry}, {self.mc.location(self.mod_id, path)}, {value})"

    _REGISTRY_IMPORTS = (
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.resources.ResourceLocation",
    )

    def _empty_register(self, w) -> None:
        w.line()
        w.comment("Loading this class is what registers its fields")
        w.open_block("public static void register()")
        w.close_block()

    def _write_blocks(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, *self.mc.block_imports())
        w.open_block(f"public class {self.cls}Blocks")
        for block in self.project.blocks:
            name = block.java_constant
            value = self.mc.new_block(block, self.mod_id)
            w.field("public static final", "Block", name, self._register_expr("BLOCK", block.block_id, value))
            if block.has_block_item:
                props = self.mc.new_item_properties(self.mod_id, block.block_id, block_item=True)
                value = f"new BlockItem({name}, {props})"
                w.field("public static final", "Item", f"{name}_ITEM", self._register_expr("ITEM", block.block_id, value))
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}Blocks", w.build())

    def _write_block_entity_registry(self) -> None:
        w = self._writer(
            *self._REGISTRY_IMPORTS,
            "net.fabricmc.fabric.api.object.builder.v1.block.entity.FabricBlockEntityTypeBuilder",
            "net.minecraft.world.level.block.entity.BlockEntityType",
        )
        w.open_block(f"public class {self.cls}BlockEntities")
        for block in self._entity_blocks():
            name, entity = block.java_constant, block.entity_class_name
            value = f"FabricBlockEntityTypeBuilder.create({entity}::new, {self.cls}Blocks.{name}).build()"
            w.field(
                "public static final", f"BlockEntityType<{entity}>", name,
                self._register_expr("BLOCK_ENTITY_TYPE", block.block_id, value),
            )
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}BlockEntities", w.build())

    def _write_items(self) -> None:
        items = self.project.items
        w = self._writer(
            *self._REGISTRY_IMPORTS, *self.mc.item_imports(items),
            "net.fabricmc.fabric.api.itemgroup.v1.ItemGroupEvents",
            "net.minecraft.world.item.CreativeModeTabs",
        )
        w.open_block(f"public class {self.cls}Items")
        for item in items:
            value = self.mc.new_item(item, self.mod_id)
            w.field("public static final", "Item", item.java_constant, self._register_expr("ITEM", item.item_id, value))
        w.line()
        w.open_block("public static void register()")
        for item in items:
            tab = f"CreativeModeTabs.{item.creative_tab.name}"
            w.line(f"ItemGroupEvents.modifyEntriesEvent({tab}).register(entries -> entries.accept({item.java_constant}));")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}Items", w.build())

    def _write_sound_registry(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, "net.minecraft.sounds.SoundEvent")
        w.open_block(f"public class {self.cls}Sounds")
        for sound in self.project.sounds:
            value = self.mc.sound_event(sound, self.mod_id)
            w.field(
                "public static final", "SoundEvent", sound.java_constant,
                self._register_expr("SOUND_EVENT", sound.sound_id, value),
            )
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}Sounds", w.build())

    def _write_particle_registry(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, "net.minecraft.core.particles.SimpleParticleType")
        w.open_block(f"public class {self.cls}Particles")
        for particle in self.project.particles:
            w.field(
                "public static final", "SimpleParticleType", particle.java_constant,
                self._register_expr("PARTICLE_TYPE", particle.particle_id, NEW_TYPE),
            )
        write_bursts(w, self.project.particles, "")
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}Particles", w.build())

    def _write_potion_registry(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, "net.minecraft.world.item.alchemy.Potion")
        w.open_block(f"public class {self.cls}Potions")
        for potion in self.project.potions:
            w.field(
                "public static final", "Potion", potion.java_constant,
                self._register_expr("POTION", potion.potion_id, new_potion(self.project, potion)),
            )
        write_effect_lookup(w, self.mc)
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}Potions", w.build())

    def _write_recipe_registry(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, "net.minecraft.world.item.crafting.RecipeSerializer")
        w.open_block(f"public class {self.cls}Recipes")
        for kind in self.project.recipe_types:
            w.add_import("net.minecraft.world.item.crafting.RecipeType")
            name, recipe = kind.java_constant, kind.java_class_name
            w.field("public static final", f"RecipeType<{recipe}>", name,
                    self._register_expr("RECIPE_TYPE", kind.type_id, new_recipe_type(self.project, kind)))
            w.field("public static final", f"RecipeSerializer<{recipe}>", f"{name}_SERIALIZER",
                    self._register_expr("RECIPE_SERIALIZER", kind.type_id, new_serializer(kind, self.mc)))
        for name, java_class in nbt_serializers(self.project, self.mc):
            value = self._register_expr("RECIPE_SERIALIZER", name, f"new {java_class}()")
            w.field("public static final", "RecipeSerializer<?>", name.upper(), value)
        self._empty_register(w)
        if self.project.recipe_types:
            write_simple_type(w)
        write_nbt_serializers(w, self.project, self.mc)
        w.close_block()
        self._write_java(f"{self.cls}Recipes", w.build())

    def _write_screen_registry(self) -> None:
        w = self._writer(*self._REGISTRY_IMPORTS, "net.minecraft.world.inventory.MenuType")
        w.open_block(f"public class {self.cls}Screens")
        for screen in self.project.screens:
            menu = screen.menu_class_name
            if not block_of(self.project, screen):
                w.add_import("net.minecraft.world.flag.FeatureFlags")
                value = f"new MenuType<>({menu}::new, FeatureFlags.VANILLA_SET)"
            else:
                w.add_import("net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerType")
                if self.mc.at_least("1.20.5"):
                    w.add_import("net.minecraft.core.BlockPos")
                    arguments = f"(id, inventory, pos) -> new {menu}(id, inventory, pos), BlockPos.STREAM_CODEC"
                else:
                    arguments = f"(id, inventory, buffer) -> new {menu}(id, inventory, buffer.readBlockPos())"
                value = f"new ExtendedScreenHandlerType<>({arguments})"
            w.field(
                "public static final", f"MenuType<{menu}>", screen.java_constant,
                self._register_expr("MENU", screen.screen_id, value),
            )
        write_openers(w, self.project)
        self._empty_register(w)
        w.close_block()
        self._write_java(f"{self.cls}Screens", w.build())

    def _write_entity_registry(self) -> None:
        w = self._writer(
            *self._REGISTRY_IMPORTS, *self.mc.id_imports(),
            "net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry",
            "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.MobCategory",
        )
        w.open_block(f"public class {self.cls}Entities")
        for entity in self.project.entities:
            name = entity.java_constant
            w.field(
                "public static final", f"EntityType<{entity.java_class_name}>", name,
                self._register_expr("ENTITY_TYPE", entity.entity_id, self.mc.entity_type(entity, self.mod_id)),
            )
            if is_mob(entity):
                w.add_import("net.minecraft.world.item.Item", "net.minecraft.world.item.SpawnEggItem")
                egg = f"new SpawnEggItem({self.mc.spawn_egg_args(entity, name, self.mod_id)})"
                w.field(
                    "public static final", "Item", f"{name}_SPAWN_EGG",
                    self._register_expr("ITEM", f"{entity.entity_id}_spawn_egg", egg),
                )
        w.line()
        w.open_block("public static void register()")
        for entity in self.project.entities:
            attributes, attributes_import = default_attributes(entity, self.mc)
            if attributes_import:
                w.add_import(attributes_import)
            w.line(f"FabricDefaultAttributeRegistry.register({entity.java_constant}, {attributes});")
        for entity in self._spawning_mobs():
            self._write_spawning(w, entity)
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}Entities", w.build())

    def _write_spawning(self, w, entity: EntityType) -> None:
        placement, rule_import, rule = spawn_placement(entity, self.pkg)
        type_expr, type_import = self.mc.spawn_placement_type(placement)
        w.add_import(
            "net.minecraft.world.entity.SpawnPlacements", "net.minecraft.world.level.levelgen.Heightmap",
            type_import, rule_import,
        )
        name = entity.java_constant
        w.line(
            f"SpawnPlacements.register({name}, {type_expr}, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, "
            f"{rule_import.rsplit('.', 1)[-1]}::{rule});"
        )
        self._write_biome_spawn(w, entity, name)

    def _write_biome_spawn(self, w, entity: EntityType, name: str) -> None:
        w.add_import(
            "net.fabricmc.fabric.api.biome.v1.BiomeModifications", "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
        )
        selectors, rules = [], entity.spawn_rules
        biomes = self._spawn_biomes(entity)
        if not biomes:
            selectors.append("BiomeSelectors.foundInOverworld()")
        for biome in biomes:
            w.add_import("net.minecraft.core.registries.Registries")
            location = self.mc.full_location(biome.removeprefix("#"))
            if biome.startswith("#"):
                w.add_import("net.minecraft.tags.TagKey")
                selectors.append(f"BiomeSelectors.tag(TagKey.create(Registries.BIOME, {location}))")
            else:
                w.add_import("net.minecraft.resources.ResourceKey")
                selectors.append(f"BiomeSelectors.includeByKey(ResourceKey.create(Registries.BIOME, {location}))")
        selector = selectors[0] + "".join(f".or({s})" for s in selectors[1:])
        w.line(
            f"BiomeModifications.addSpawn({selector}, MobCategory.{rules.category.name}, {name}, "
            f"{rules.weight}, {rules.min_group}, {rules.max_group});"
        )

    def _write_client_class(self) -> None:
        w = self._writer(
            "net.fabricmc.api.ClientModInitializer",
            sub_package="client",
        )
        blocks = self._transparent_blocks()
        if self.project.entities:
            w.add_import(
                "net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry", f"{self.pkg}.{self.cls}Entities",
            )
        if self.mc.newest:
            pass  # 26.4 sees for itself in a block's picture that it has holes
        elif blocks and self.mc.newer:
            w.add_import(f"{self.pkg}.{self.cls}Blocks", "net.minecraft.client.renderer.chunk.ChunkSectionLayer")
            w.add_import("net.fabricmc.fabric.api.client.rendering.v1.BlockRenderLayerMap")
        elif blocks:
            w.add_import(
                "net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap",
                "net.minecraft.client.renderer.RenderType", f"{self.pkg}.{self.cls}Blocks",
            )
        w.open_block(f"public class {self.cls}Client implements ClientModInitializer")
        w.annotation("Override")
        w.open_block("public void onInitializeClient()")
        for block in blocks if not self.mc.newest else ():
            if self.mc.newer:
                w.line(f"BlockRenderLayerMap.putBlock({self.cls}Blocks.{block}, ChunkSectionLayer.CUTOUT);")
            else:
                w.line(f"BlockRenderLayerMap.INSTANCE.putBlock({self.cls}Blocks.{block}, RenderType.cutout());")
        for entity in self.project.entities:
            where = ""
            if self.mc.newest:
                w.add_import(f"{_CLIENT_REGISTRIES}.BuiltInClientRegistries")
                where = "BuiltInClientRegistries.ENTITY_RENDERER, "
            w.line(f"EntityRendererRegistry.register({where}{self.cls}Entities.{entity.java_constant}, {entity.java_class_name}Renderer::new);")
        for particle in self.project.particles:
            w.add_import("net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry", f"{self.pkg}.{self.cls}Particles")
            w.line(
                f"ParticleFactoryRegistry.getInstance().register({self.cls}Particles.{particle.java_constant}, "
                f"{particle.java_class_name}.Provider::new);"
            )
        for screen in self.project.screens:
            w.add_import("net.minecraft.client.gui.screens.MenuScreens", f"{self.pkg}.{self.cls}Screens")
            where = ""
            if self.mc.newest:
                w.add_import(f"{_CLIENT_REGISTRIES}.BuiltInClientRegistries", "net.minecraft.core.WritableRegistry")
                where = "(WritableRegistry<MenuScreens.ScreenConstructor<?, ?>>) BuiltInClientRegistries.MENU_SCREEN, "
            w.line(f"MenuScreens.register({where}{self.cls}Screens.{screen.java_constant}, {screen.screen_class_name}::new);")
        if split(self.packets)[1]:
            w.line(f"{self.cls}ClientNetwork.register();")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}Client", w.build(), "client")

    def _write_creative_tab(self) -> None:
        entries = self._tab_entries()
        w = self._writer(
            *self._REGISTRY_IMPORTS,
            "net.fabricmc.fabric.api.itemgroup.v1.FabricItemGroup",
            "net.minecraft.network.chat.Component",
            "net.minecraft.world.item.CreativeModeTab",
            "net.minecraft.world.item.ItemStack",
        )
        w.open_block(f"public class {self.cls}CreativeTab")
        w.line(f"public static final CreativeModeTab TAB = FabricItemGroup.builder()")
        w.line(f'    .title(Component.translatable("itemGroup.{self.project.mod_id}"))')
        w.line(f"    .icon(() -> new ItemStack({entries[0]}))")
        w.line("    .displayItems((params, output) -> {")
        for entry in entries:
            w.line(f"        output.accept({entry});")
        w.line("    })")
        w.line("    .build();")
        w.line()
        w.open_block("public static void register()")
        w.line(f"{self._register_expr('CREATIVE_MODE_TAB', 'creative_tab', 'TAB')};")
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}CreativeTab", w.build())

    def _write_biome_changes(self) -> None:
        new = {f.feature_id for f in unique_features(self.project.biomes)}
        for biome in self.project.biomes:
            if not biome.features:
                continue
            # A feature that several biomes share is added to the Overworld once
            features = [f for f in biome.features if f.feature_id in new]
            new -= {f.feature_id for f in features}
            self._write_java(
                f"{to_pascal_case(biome.biome_id)}BiomeFeatures",
                generate_fabric_biome_modifications(biome, self.pkg, self.cls, self.mc, features),
            )
