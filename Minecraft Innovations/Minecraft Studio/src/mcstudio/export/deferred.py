"""Java code shared by Forge and NeoForge, which both register content through a DeferredRegister."""

from __future__ import annotations

from abc import abstractmethod

from mcstudio.codegen.entity import default_attributes, is_mob, spawn_placement
from mcstudio.codegen.potions import new_potion, write_effect_lookup
from mcstudio.codegen.recipes import nbt_serializers, new_recipe_type, new_serializer, write_nbt_serializers, write_simple_type
from mcstudio.codegen.particles import NEW_TYPE, write_bursts
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.codegen.newer import group_size
from mcstudio.codegen.worldgen import _feature_to_generation_step, unique_features
from mcstudio.codegen.screens import block_of, write_openers
from mcstudio.model.block import Block

from .java_mod import JavaModExporter


class DeferredExporter(JavaModExporter):
    root_package: str  # net.minecraftforge or net.neoforged.neoforge
    bus_package: str
    dist_imports: tuple[str, str]
    get = ".get()"
    event_bus: tuple[str, str]  # class with the game's EVENT_BUS, and its import
    dist = "dist"  # where FMLEnvironment says which side this is
    bus_type = "IEventBus"  # what the mod gets to register its things with
    bus = "modEventBus"  # what a DeferredRegister is given to register itself

    # --- What a registered object looks like ---

    @abstractmethod
    def _block_holder(self) -> tuple[str, str, str]:
        """DeferredRegister type, holder type and create expression for blocks."""

    @abstractmethod
    def _item_holder(self) -> tuple[str, str, str]:
        """The same for items."""

    @abstractmethod
    def _holder(self, registry_type: str, type_name: str) -> str: ...

    @abstractmethod
    def _registry_imports(self) -> list[str]: ...

    @abstractmethod
    def _spawn_egg(self) -> tuple[str, str]:
        """Spawn egg class name and import. It must not need the entity type before that is registered."""

    @abstractmethod
    def _spawn_placement_event(self) -> str:
        """Import of the event that registers spawn placements."""

    @abstractmethod
    def _menu_type(self) -> str:
        """Import of the method that creates menu types which are told a position."""

    @abstractmethod
    def _constructor(self, w: JavaWriter) -> str:
        """Open the mod constructor so that ``modEventBus`` is in scope. Returns the config registration line."""

    def _cube_model(self, project: ModProject, block: Block | None, sides: dict[str, str]) -> dict:
        model = super()._cube_model(project, block, sides)
        if block and block.transparent and not self.mc.newest:  # 26.4 sees the holes in the picture by itself
            model["render_type"] = "minecraft:cutout"
        return model

    @abstractmethod
    def _write_screen_factories(self, w: JavaWriter, calls: list[str]) -> None:
        """Write ``registerScreens``, the listener that says which screen shows which menu."""

    # --- Mod class ---

    def _write_mod_class(self) -> None:
        project = self.project
        w = self._writer(f"{self.bus_package}.{self.bus_type}")
        w.annotation(f"Mod({self.cls}.MOD_ID)")
        self._start_mod_class(w, f"public class {self.cls}")
        register_config = self._constructor(w)
        for present, part in (
            (project.blocks, "Blocks"),
            (self._entity_blocks(), "BlockEntities"),
            (project.items, "Items"),
            (project.sounds, "Sounds"),
            (project.particles, "Particles"),
            (project.potions, "Potions"),
            (self._needs_recipe_registry(), "Recipes"),
            (project.attachments, "Attachments"),
            (project.screens, "Screens"),
            (project.entities, "Entities"),
            (self._tab_entries(), "CreativeTab"),
        ):
            if present:
                w.line(f"{self.cls}{part}.register(modEventBus);")
        if self._brews():
            w.line(self._start_brewing())
        if self.packets:
            w.line(f"{self.cls}Network.register({'modEventBus' if self.loader_name() == 'neoforge' else ''});")
        if self._has_client_class():
            w.add_import(*self.dist_imports, f"{self.pkg}.client.{self.cls}Client")
            w.line(f"if (FMLEnvironment.{self.dist} == Dist.CLIENT) {self.cls}Client.register(modEventBus);")
        if self._generates_data:
            w.add_import(f"{self.pkg}.datagen.{self.cls}DataGenerator")
            w.line(self._listen("GatherDataEvent", f"{self.cls}DataGenerator::gather"))
        self._listen_to_the_game(w)
        if project.config:
            w.line(register_config)
        w.line(f"LOGGER.info({to_java_string(f'Initializing {project.name}')});")
        w.close_block()
        w.close_block()
        self._write_java(self.cls, w.build())

    def _listen(self, event: str, method: str) -> str:
        """The line that gives one of the loader's events to a method."""
        return f"modEventBus.addListener({method});"

    def _listen_to_the_game(self, w: JavaWriter) -> None:
        bus_class, bus_import = self.event_bus
        if self.project.event_handlers or self.project.commands:
            w.add_import(bus_import)
        if self.project.event_handlers:
            w.line(f"{bus_class}.EVENT_BUS.register({self.cls}Events.class);")
        if self.project.commands:
            w.line(f"{bus_class}.EVENT_BUS.addListener({self.cls}Commands::register);")

    def _start_brewing(self) -> str:
        return f"{self.cls}Brewing.register({'' if self.mc.modern else 'modEventBus'});"

    # --- Registries ---

    def _create_register(self, registry: str) -> str:
        return f"DeferredRegister.create(Registries.{registry}, {self.mod_id})"

    def _open_registry(self, w: JavaWriter, part: str) -> None:
        w.add_import(*self._registry_imports())
        w.open_block(f"public class {self.cls}{part}")

    def _close_registry(self, w: JavaWriter, part: str, lines: list[str]) -> None:
        w.line()
        if self.bus:
            w.add_import(f"{self.bus_package}.{self.bus_type}")
        w.open_block(f"public static void register({f'{self.bus_type} {self.bus}' if self.bus else ''})")
        for line in lines:
            w.line(line)
        w.close_block()
        w.close_block()
        self._write_java(f"{self.cls}{part}", w.build())

    def _write_blocks(self) -> None:
        register, holder, create = self._block_holder()
        item_register, item_holder, item_create = self._item_holder()
        w = self._writer(*self.mc.block_imports())
        self._open_registry(w, "Blocks")
        w.field("public static final", register, "BLOCKS", create)
        w.field("public static final", item_register, "BLOCK_ITEMS", item_create)
        w.line()
        for block in self.project.blocks:
            name = block.java_constant
            w.field(
                "public static final", holder, name,
                f'BLOCKS.register("{block.block_id}", () -> {self.mc.new_block(block, self.mod_id)})',
            )
            if block.has_block_item:
                props = self.mc.new_item_properties(self.mod_id, block.block_id, block_item=True)
                w.field(
                    "public static final", item_holder, f"{name}_ITEM",
                    f'BLOCK_ITEMS.register("{block.block_id}", () -> new BlockItem({name}.get(), {props}))',
                )
        self._close_registry(w, "Blocks", [f"BLOCKS.register({self.bus});", f"BLOCK_ITEMS.register({self.bus});"])

    def _write_block_entity_registry(self) -> None:
        w = self._writer(
            "java.util.Set",
            "net.minecraft.core.registries.Registries",
            "net.minecraft.world.level.block.entity.BlockEntityType",
        )
        self._open_registry(w, "BlockEntities")
        w.field(
            "public static final", "DeferredRegister<BlockEntityType<?>>", "BLOCK_ENTITIES",
            self._create_register("BLOCK_ENTITY_TYPE"),
        )
        w.line()
        data_fixer = "" if self.mc.modern else ", null"
        for block in self._entity_blocks():
            name, entity = block.java_constant, block.entity_class_name
            value = f"new BlockEntityType<>({entity}::new, Set.of({self.cls}Blocks.{name}.get()){data_fixer})"
            w.field(
                "public static final", self._holder("BlockEntityType<?>", f"BlockEntityType<{entity}>"), name,
                f'BLOCK_ENTITIES.register("{block.block_id}", () -> {value})',
            )
        self._close_registry(w, "BlockEntities", [f"BLOCK_ENTITIES.register({self.bus});"])

    def _write_items(self) -> None:
        items = self.project.items
        register, holder, create = self._item_holder()
        w = self._writer(
            *self.mc.item_imports(items), "net.minecraft.world.item.CreativeModeTabs",
        )
        self._open_registry(w, "Items")
        w.field("public static final", register, "ITEMS", create)
        w.line()
        for item in items:
            w.field(
                "public static final", holder, item.java_constant,
                f'ITEMS.register("{item.item_id}", () -> {self.mc.new_item(item, self.mod_id)})',
            )
        self._close_registry(w, "Items", [f"ITEMS.register({self.bus});", *self._write_tabs(w)])

    def _write_tabs(self, w: JavaWriter) -> list[str]:
        """Put the items into the game's creative tabs. Returns the lines that ``register`` runs for it."""
        w.add_import(f"{self.root_package}.event.BuildCreativeModeTabContentsEvent")
        w.line()
        w.open_block("private static void addToTabs(BuildCreativeModeTabContentsEvent event)")
        for item in self.project.items:
            w.line(
                f"if (event.getTabKey() == CreativeModeTabs.{item.creative_tab.name}) "
                f"event.accept({item.java_constant}.get());"
            )
        w.close_block()
        return [self._listen("BuildCreativeModeTabContentsEvent", f"{self.cls}Items::addToTabs")]

    def _write_sound_registry(self) -> None:
        w = self._writer(
            "net.minecraft.core.registries.Registries",
            "net.minecraft.resources.ResourceLocation",
            "net.minecraft.sounds.SoundEvent",
        )
        self._open_registry(w, "Sounds")
        w.field(
            "public static final", "DeferredRegister<SoundEvent>", "SOUNDS",
            self._create_register("SOUND_EVENT"),
        )
        w.line()
        for sound in self.project.sounds:
            w.field(
                "public static final", self._holder("SoundEvent", "SoundEvent"), sound.java_constant,
                f'SOUNDS.register("{sound.sound_id}", () -> {self.mc.sound_event(sound, self.mod_id)})',
            )
        self._close_registry(w, "Sounds", [f"SOUNDS.register({self.bus});"])

    def _write_particle_registry(self) -> None:
        w = self._writer(
            "net.minecraft.core.particles.ParticleType",
            "net.minecraft.core.particles.SimpleParticleType",
            "net.minecraft.core.registries.Registries",
        )
        self._open_registry(w, "Particles")
        w.field(
            "public static final", "DeferredRegister<ParticleType<?>>", "PARTICLES",
            self._create_register("PARTICLE_TYPE"),
        )
        w.line()
        for particle in self.project.particles:
            w.field(
                "public static final", self._holder("ParticleType<?>", "SimpleParticleType"), particle.java_constant,
                f'PARTICLES.register("{particle.particle_id}", () -> {NEW_TYPE})',
            )
        write_bursts(w, self.project.particles, ".get()")
        self._close_registry(w, "Particles", [f"PARTICLES.register({self.bus});"])

    def _write_potion_registry(self) -> None:
        w = self._writer("net.minecraft.core.registries.Registries", "net.minecraft.world.item.alchemy.Potion")
        self._open_registry(w, "Potions")
        w.field("public static final", "DeferredRegister<Potion>", "POTIONS", self._create_register("POTION"))
        w.line()
        for potion in self.project.potions:
            w.field(
                "public static final", self._holder("Potion", "Potion"), potion.java_constant,
                f'POTIONS.register("{potion.potion_id}", () -> {new_potion(self.project, potion)})',
            )
        write_effect_lookup(w, self.mc)
        self._close_registry(w, "Potions", [f"POTIONS.register({self.bus});"])

    def _write_recipe_registry(self) -> None:
        w = self._writer("net.minecraft.core.registries.Registries", "net.minecraft.world.item.crafting.RecipeSerializer")
        self._open_registry(w, "Recipes")
        starts = [f"SERIALIZERS.register({self.bus});"]
        w.field(
            "public static final", "DeferredRegister<RecipeSerializer<?>>", "SERIALIZERS", self._create_register("RECIPE_SERIALIZER"),
        )
        w.line()
        if self.project.recipe_types:
            w.add_import("net.minecraft.world.item.crafting.RecipeType")
            w.field("public static final", "DeferredRegister<RecipeType<?>>", "TYPES", self._create_register("RECIPE_TYPE"))
            starts.append(f"TYPES.register({self.bus});")
        for kind in self.project.recipe_types:
            name, recipe = kind.java_constant, kind.java_class_name
            made = f"() -> {new_serializer(kind, self.mc)}" if self.mc.newest else f"{recipe}.Serializer::new"
            w.field(
                "public static final", self._holder("RecipeType<?>", f"RecipeType<{recipe}>"), name,
                f'TYPES.register("{kind.type_id}", () -> {new_recipe_type(self.project, kind)})',
            )
            w.field(
                "public static final", self._holder("RecipeSerializer<?>", f"RecipeSerializer<{recipe}>"), f"{name}_SERIALIZER",
                f'SERIALIZERS.register("{kind.type_id}", {made})',
            )
        if self.project.recipe_types:
            write_simple_type(w)
        for name, java_class in nbt_serializers(self.project, self.mc):
            w.field(
                "public static final", self._holder("RecipeSerializer<?>", "RecipeSerializer<?>"), name.upper(),
                f'SERIALIZERS.register("{name}", () -> new {java_class}())',
            )
        write_nbt_serializers(w, self.project, self.mc)
        self._close_registry(w, "Recipes", starts)

    def _write_screen_registry(self) -> None:
        w = self._writer("net.minecraft.core.registries.Registries", "net.minecraft.world.inventory.MenuType")
        self._open_registry(w, "Screens")
        w.field(
            "public static final", "DeferredRegister<MenuType<?>>", "MENUS",
            self._create_register("MENU"),
        )
        w.line()
        for screen in self.project.screens:
            menu = screen.menu_class_name
            if block_of(self.project, screen):
                creator, method = self._menu_type().rsplit(".", 1)
                w.add_import(creator)
                create = f"{creator.rsplit('.', 1)[-1]}.{method}"
                value = f"{create}((id, inventory, buffer) -> new {menu}(id, inventory, buffer.readBlockPos()))"
                if self.mc.newest and self.loader_name() == "architectury":
                    w.add_import("net.minecraft.core.BlockPos")
                    value = f"{create}((id, inventory, pos) -> new {menu}(id, inventory, pos), BlockPos.STREAM_CODEC)"
            else:
                w.add_import("net.minecraft.world.flag.FeatureFlags")
                value = f"new MenuType<>({menu}::new, FeatureFlags.VANILLA_SET)"
            w.field(
                "public static final", self._holder("MenuType<?>", f"MenuType<{menu}>"), screen.java_constant,
                f'MENUS.register("{screen.screen_id}", () -> {value})',
            )
        write_openers(w, self.project)
        self._close_registry(w, "Screens", [f"MENUS.register({self.bus});"])

    def _write_entity_registry(self) -> None:
        egg_class, egg_import = self._spawn_egg()
        item_register, _, item_create = self._item_holder()
        w = self._writer(
            *self.mc.id_imports(),
            "net.minecraft.core.registries.Registries",
            "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.MobCategory",
            "net.minecraft.world.item.Item",
        )
        self._open_registry(w, "Entities")
        w.field(
            "public static final", "DeferredRegister<EntityType<?>>", "ENTITY_TYPES",
            self._create_register("ENTITY_TYPE"),
        )
        w.field("public static final", item_register, "SPAWN_EGGS", item_create)
        w.line()
        for entity in self.project.entities:
            name, entity_type = entity.java_constant, f"EntityType<{entity.java_class_name}>"
            w.field(
                "public static final", self._holder("EntityType<?>", entity_type), name,
                f'ENTITY_TYPES.register("{entity.entity_id}", () -> {self.mc.entity_type(entity, self.mod_id)})',
            )
            if is_mob(entity):
                w.add_import(egg_import)
                # The older egg classes take the holder itself, the vanilla one takes the entity type
                type_expr = f"{name}.get()" if egg_class == "SpawnEggItem" else name
                args = self.mc.spawn_egg_args(entity, type_expr, self.mod_id)
                w.field(
                    "public static final", self._holder("Item", "Item"), f"{name}_SPAWN_EGG",
                    f'SPAWN_EGGS.register("{entity.entity_id}_spawn_egg", () -> new {egg_class}({args}))',
                )
        self._close_registry(w, "Entities", [
            f"ENTITY_TYPES.register({self.bus});", f"SPAWN_EGGS.register({self.bus});", *self._write_entity_setup(w),
        ])

    def _write_entity_setup(self, w: JavaWriter) -> list[str]:
        """Give the entities their attributes and spawn rules. Returns the lines that ``register`` runs for it."""
        w.add_import(f"{self.root_package}.event.entity.EntityAttributeCreationEvent")
        w.line()
        w.open_block("private static void registerAttributes(EntityAttributeCreationEvent event)")
        for entity in self.project.entities:
            attributes, attributes_import = default_attributes(entity, self.mc)
            if attributes_import:
                w.add_import(attributes_import)
            w.line(f"event.put({entity.java_constant}.get(), {attributes}.build());")
        w.close_block()

        lines = [self._listen("EntityAttributeCreationEvent", f"{self.cls}Entities::registerAttributes")]
        if self._spawning_mobs():
            event = self._spawn_placement_event().rsplit(".", 1)[-1]
            lines.append(self._listen(event, f"{self.cls}Entities::registerSpawnPlacements"))
            self._write_spawn_placements(w)
        return lines

    def _write_spawn_placements(self, w: JavaWriter) -> None:
        event = self._spawn_placement_event()
        event_class = event.rsplit(".", 1)[-1]
        w.add_import(event, "net.minecraft.world.level.levelgen.Heightmap")
        w.line()
        w.open_block(f"private static void registerSpawnPlacements({event_class} event)")
        for entity in self._spawning_mobs():
            placement, rule_import, rule = spawn_placement(entity, self.pkg)
            type_expr, type_import = self.mc.spawn_placement_type(placement)
            w.add_import(type_import, rule_import)
            w.line(
                f"event.register({entity.java_constant}.get(), {type_expr}, "
                f"Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, {rule_import.rsplit('.', 1)[-1]}::{rule}, "
                f"{event_class}.Operation.REPLACE);"
            )
        w.close_block()

    def _write_client_class(self) -> None:
        w = self._writer(f"{self.bus_package}.{self.bus_type}", sub_package="client")
        cls, entities, screens = f"{self.cls}Client", self.project.entities, self.project.screens
        particles = self.project.particles
        w.open_block(f"public class {cls}")
        w.open_block(f"public static void register({self.bus_type} modEventBus)")
        if entities:
            w.line(self._listen("EntityRenderersEvent.RegisterRenderers", f"{cls}::registerRenderers"))
        if screens:
            w.line(self._listen("FMLClientSetupEvent", f"{cls}::registerScreens"))
        if particles:
            w.line(self._listen("RegisterParticleProvidersEvent", f"{cls}::registerParticles"))
        w.close_block()
        if entities:
            w.add_import(f"{self.root_package}.client.event.EntityRenderersEvent", f"{self.pkg}.{self.cls}Entities")
            w.line()
            w.open_block("private static void registerRenderers(EntityRenderersEvent.RegisterRenderers event)")
            for entity in entities:
                w.line(
                    f"event.registerEntityRenderer({self.cls}Entities.{entity.java_constant}.get(), "
                    f"{entity.java_class_name}Renderer::new);"
                )
            w.close_block()
        if screens:
            w.add_import(f"{self.pkg}.{self.cls}Screens")
            w.line()
            self._write_screen_factories(w, [
                f"register({self.cls}Screens.{s.java_constant}.get(), {s.screen_class_name}::new);" for s in screens
            ])
        if particles:
            w.line()
            self._write_particle_providers(w)
        w.close_block()
        self._write_java(cls, w.build(), "client")

    def _write_particle_providers(self, w: JavaWriter) -> None:
        w.add_import(f"{self.root_package}.client.event.RegisterParticleProvidersEvent", f"{self.pkg}.{self.cls}Particles")
        w.open_block("private static void registerParticles(RegisterParticleProvidersEvent event)")
        for particle in self.project.particles:
            w.line(
                f"event.registerSpriteSet({self.cls}Particles.{particle.java_constant}.get(), "
                f"{particle.java_class_name}.Provider::new);"
            )
        w.close_block()

    def _tab_builder(self, w: JavaWriter) -> tuple[str, str]:
        """What comes before and after the settings of a creative tab."""
        return "CreativeModeTab.builder()", ".build()"

    def _write_creative_tab(self) -> None:
        entries = self._tab_entries()
        w = self._writer(
            "net.minecraft.core.registries.Registries",
            "net.minecraft.network.chat.Component",
            "net.minecraft.world.item.CreativeModeTab",
            "net.minecraft.world.item.ItemStack",
        )
        self._open_registry(w, "CreativeTab")
        w.field(
            "public static final", "DeferredRegister<CreativeModeTab>", "TABS",
            self._create_register("CREATIVE_MODE_TAB"),
        )
        w.line()
        holder = self._holder("CreativeModeTab", "CreativeModeTab")
        start, end = self._tab_builder(w)
        w.line(f'public static final {holder} TAB = TABS.register("creative_tab", () -> {start}')
        w.line(f'    .title(Component.translatable("itemGroup.{self.project.mod_id}"))')
        w.line(f"    .icon(() -> new ItemStack({entries[0]}.get()))")
        w.line("    .displayItems((params, output) -> {")
        for entry in entries:
            w.line(f"        output.accept({entry}.get());")
        w.line("    })")
        w.line(f"    {end});")
        self._close_registry(w, "CreativeTab", [f"TABS.register({self.bus});"])

    # --- Biome modifiers ---

    def _write_biome_changes(self) -> None:
        loader, mod_id = self.loader_name(), self.project.mod_id
        folder = self.resources / "data" / mod_id / loader / "biome_modifier"
        for feature in unique_features(self.project.biomes):
            self._write_json(folder / f"add_{feature.feature_id}.json", {
                "type": f"{loader}:add_features",
                "biomes": "#minecraft:is_overworld",
                "features": [f"{mod_id}:{feature.feature_id}"],
                "step": _feature_to_generation_step(feature.feature_type).lower(),
            })
        for entity in self._spawning_mobs():
            rules = entity.spawn_rules
            # One modifier takes either a list of biomes or one tag
            spawn_biomes = self._spawn_biomes(entity)
            ids = [b for b in spawn_biomes if not b.startswith("#")]
            groups: list = [ids] if ids else []
            groups += [b for b in spawn_biomes if b.startswith("#")]
            for i, biomes in enumerate(groups or ["#minecraft:is_overworld"]):
                suffix = f"_{i + 1}" if i else ""
                spawner = {
                    "type": f"{mod_id}:{entity.entity_id}",
                    "weight": rules.weight,
                    **({"count": group_size(rules.min_group, rules.max_group)} if self.mc.newest
                       else {"minCount": rules.min_group, "maxCount": rules.max_group}),
                }
                self._write_json(folder / f"spawn_{entity.entity_id}{suffix}.json", {
                    "type": f"{loader}:add_spawns",
                    "biomes": biomes,
                    "spawners": [spawner] if loader == "forge" and self.mc.newer else spawner,  # Forge takes one alone only until 1.21.4
                })
