"""One mod that uses every model type, enum value and option. The build check compiles it on every loader."""

from mcstudio.codegen.compat import McVersion
from mcstudio.model.advancement import (
    CONSUME_ITEM, INVENTORY_CHANGED, KILLED_ENTITY, TICK,
    Advancement, AdvancementCriterion, AdvancementDisplay, AdvancementFrame,
)
from mcstudio.model.attachment import Attachment, AttachmentTarget
from mcstudio.model.block import Block, BlockDrop, BlockEntity, BlockMaterial
from mcstudio.model.command import ArgumentType, Command, CommandNode
from mcstudio.model.config import ConfigEntry, ConfigSection, ModConfig
from mcstudio.model.data import DataField, DataType
from mcstudio.model.entity import (
    AIGoal, AIGoalType, EntityAttribute, EntityBase, EntityType, MobCategory, SpawnRules,
)
from mcstudio.model.event import EventHandler, EventPriority, EventType
from mcstudio.model.item import CreativeTab, FoodProperties, Item, ToolProperties, ToolTier
from mcstudio.model.look import Shader
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.model.packet import Packet, PacketDirection
from mcstudio.model.project import ModProject
from mcstudio.model.potion import Potion, PotionEffect
from mcstudio.model.recipe import (
    BrewingRecipe,
    CustomRecipe,
    CustomRecipeType,
    BlastingRecipe, CampfireRecipe, ShapedRecipe, ShapelessRecipe, SmeltingRecipe, SmithingRecipe, SmokingRecipe, StonecuttingRecipe,
)
from mcstudio.model.screen import Screen, Widget, WidgetType
from mcstudio.model.particle import Particle, ParticleShape
from mcstudio.model.sound import Sound, SoundVariant
from mcstudio.model.structure import Processor, ProcessorKind
from mcstudio.model.terrain import DensityNode, Noise, NodeKind, Terrain
from mcstudio.model.worldgen import Biome, FeatureType, HeightRangeType, PlacedFeature, PlacementConfig
from mcstudio.visual import BlockEditor, ColorEditor, EditSession, LookEditor, StructureEditor, TextureEditor

FEATURE_BLOCKS = {
    FeatureType.ORE: "fullmod:magic_ore",
    FeatureType.TREE: "minecraft:birch_log",
    FeatureType.FLOWER: "minecraft:poppy",
    FeatureType.VEGETATION_PATCH: "minecraft:moss_block",
    FeatureType.LAKE: "minecraft:lava",
    FeatureType.SPRING: "minecraft:water",
    FeatureType.GEODE: "minecraft:amethyst_block",
    FeatureType.FOSSIL: "minecraft:gold_ore",
    FeatureType.DISK: "minecraft:clay",
    FeatureType.ICEBERG: "minecraft:packed_ice",
    FeatureType.RANDOM_PATCH: "minecraft:pumpkin",
}


EVERY_DATA_TYPE = {
    DataType.BOOLEAN: True, DataType.INTEGER: 7, DataType.LONG: 2**40, DataType.DECIMAL: 1.5,
    DataType.TEXT: 'say "hi"', DataType.BLOCK_POS: None,
}


def make_full_project(mc_version: str = "1.21.4") -> ModProject:
    p = ModProject(
        mod_id="fullmod", name='Full "$Mod"', description="It's a mod\nwith $everything", version="1.2.3",
        authors=["Ann O'Nym", "Bob"], mc_version=mc_version, creative_tab_label="Full Mod",
    )
    _blocks_and_items(p)
    _sounds(p)
    _particles(p)
    _entities(p)
    _worldgen(p)
    _data(p)
    _structures(p)
    p.event_handlers = [
        EventHandler(
            event, f"on{i}", list(EventPriority)[i % 5], [f'LOGGER.info("{event.value} is hooked up");']
        )
        # World ticks would flood the log
        for i, event in enumerate(EventType) if event != EventType.WORLD_TICK
    ] + [
        EventHandler(EventType.WORLD_TICK, "tick", EventPriority.LOW, []),
        EventHandler(EventType.PLAYER_JOIN, "joinFirst", EventPriority.HIGHEST, []),
    ]
    _commands(p)
    _attachments(p)
    _packets(p)
    _screens(p)
    p.config = ModConfig([
        ConfigSection("general", "Main settings", [
            ConfigEntry("enabled", "bool", True, "Turns the mod on"),
            ConfigEntry("max_range", "int", 32, min_value=1, max_value=256),
            ConfigEntry("at-least", "int", 5, min_value=1),
            ConfigEntry("anything", "int", -7),
            ConfigEntry("name", "string", 'say "hi"'),
        ]),
        ConfigSection("other", "", [
            ConfigEntry("name", "string", "x"),
            ConfigEntry("speed", "float", 1.5),
            ConfigEntry("chance", "float", 0.5, min_value=0.0, max_value=1.0),
            # Names the generated class would otherwise use itself
            ConfigEntry("spec", "int", 1),
            ConfigEntry("config_path", "int", 1),
            ConfigEntry("_", "int", 1),
        ]),
    ])
    _textures(p)
    return p


def _textures(p: ModProject) -> None:
    """Hand-drawn ones, from the texture editor. Everything else keeps its placeholder."""
    session = EditSession(p)
    for texture_id, template, color in (("block/magic_ore", "ore", "#b0204a"), ("item/magic_gem", "gem", "#b0204a")):
        TextureEditor.open(session, texture_id).start(template, color, seed=3)
    _looks(session)


def _looks(session: EditSession) -> None:
    """Blocks with a picture on each side, other looks for blocks, and other colors for the world."""
    colors = {"up": "#ff0000", "down": "#00ff00", "north": "#0000ff", "south": "#ffff00", "west": "#ff00ff", "east": "#00ffff"}
    dice = BlockEditor.create(session, "dice")
    dice.set_sides(**{side: f"dice/{side}" for side in colors})
    for side, color in colors.items():
        TextureEditor.open(session, f"block/dice/{side}").start("plain", color)
    BlockEditor.create(session, "ruby_log", "log").set_sides(ends="ruby_log_top", north="minecraft:block/oak_log")

    # Minecraft's own blocks with one of the mod's, a new picture, and by chance
    LookEditor.open(session, "minecraft:gold_block").add(model="dice")
    LookEditor.open(session, "minecraft:quartz_pillar").for_every("axis", model="ruby_log")
    LookEditor.open(session, "minecraft:quartz_pillar").set(0, turn_x=90, turn_y=90)
    LookEditor.open(session, "minecraft:quartz_pillar").set(2, turn_x=90)
    bricks = LookEditor.open(session, "minecraft:bricks")
    bricks.add(sides={"all": "minecraft:block/bricks"}, weight=3)
    bricks.add(sides={"all": "minecraft:block/bricks", "top": "brick_top"}, turn_y=180, uvlock=True)
    LookEditor.open(session, "ruby_log").add(turn_y=90)
    LookEditor.open(session, "ruby_log").add(turn_y=270)

    ColorEditor(session).set(saturation=0.9, contrast=1.05, tint="#fff4e8")
    session.project.add_shader(Shader("fullmod:include/unused.glsl", "#version 150\n\nfloat half_of(float x) { return x / 2.0; }\n"))


def _blocks_and_items(p: ModProject) -> None:
    p.add_block(Block(
        "magic_ore", hardness=4.0, resistance=10.0, requires_tool=True, luminance=7,
        tags=["mineable/pickaxe", "needs_iron_tool"],
        drops=[BlockDrop("magic_gem", 1, 3), BlockDrop("magic_ore", requires_silk_touch=True)],
    ))
    for material in BlockMaterial:
        p.add_block(Block(f"{material.value}_block", material, requires_tool=True))
    p.add_block(Block("slick/ice-block.2", BlockMaterial.ICE, slipperiness=0.98, transparent=True))
    p.add_block(Block("odd_tagged", requires_tool=True, tags=["fullmod:mineable/special"]))
    p.add_block(Block("ghost", BlockMaterial.PLANT, no_collision=True, has_block_item=False))

    p.add_block(Block("machines/ticker", block_entity=BlockEntity(
        [DataField(f"some_{t.value}", t, d) for t, d in EVERY_DATA_TYPE.items()] + [DataField("plain")],
        tick_lines=["entity.setSomeInteger(entity.getSomeInteger() + 1);"], synced=True,
    )))
    p.add_block(Block("crate", BlockMaterial.WOOD, block_entity=BlockEntity([DataField("uses")], inventory_size=27)))
    p.add_block(Block("tiny_crate", block_entity=BlockEntity(inventory_size=5, tick_lines=["entity.isEmpty();"])))
    p.add_block(Block("odd_crate", block_entity=BlockEntity(inventory_size=7)))

    p.add_item(Item("magic_gem", max_stack_size=16, tags=["beacon_payment_items"]))
    p.add_item(Item("star", fireproof=True, glint=True))
    p.add_item(Item("steak-2", food=FoodProperties(8, 0.8, is_meat=True, can_always_eat=True, eat_seconds=0.5)))
    for tab in CreativeTab:
        p.add_item(Item(f"in_{tab.value}", creative_tab=tab))
    for tier in ToolTier:
        p.add_item(Item(f"{tier.value}_magic_sword", tool=ToolProperties(tier, 3.0, -2.4, 99)))
    for kind in ("pickaxe", "axe", "shovel", "hoe"):
        p.add_item(Item(f"magic_{kind}", tool=ToolProperties(durability=77), glint=kind == "axe"))
    p.add_item(Item("wise_hoe", tool=ToolProperties(ToolTier.STONE, enchantability=30), glint=True))


def _commands(p: ModProject) -> None:
    every_type = [
        CommandNode(t.value, children=[CommandNode("value", t, reply=f"{t.value} is {{value}}! {{nothing}}")])
        for t in ArgumentType
    ]
    p.add_command(Command("fulltest", aliases=["ft"], children=every_type))
    p.add_command(Command("add", reply="Say what to add", children=[
        CommandNode("a", ArgumentType.INTEGER, min_value=1, children=[
            CommandNode("b", ArgumentType.INTEGER, max_value=100, permission=2, body_lines=[
                'LOGGER.info("Adding for {}", source.getTextName());', "return a + b;",
            ]),
            CommandNode("half-of", children=[
                CommandNode("c", ArgumentType.DECIMAL, 0.5, 9, reply="", body_lines=["if (c > 5) return 0;"]),
            ]),
        ]),
    ]))


def _attachments(p: ModProject) -> None:
    fields = [DataField(f"some_{t.value}", t, d) for t, d in EVERY_DATA_TYPE.items()]
    p.add_attachment(Attachment("mana", fields=fields, copy_on_death=True))
    p.add_attachment(Attachment("lost-on/death", fields=[DataField("count", default=1)]))
    for target in list(AttachmentTarget)[1:]:
        p.add_attachment(Attachment(f"{target.value}_info", target, [DataField("count", default=5)]))


def _packets(p: ModProject) -> None:
    fields = [DataField(f"some_{t.value}", t) for t in EVERY_DATA_TYPE]
    p.add_packet(Packet("cast_spell", PacketDirection.TO_SERVER, fields, [
        "FullmodAttachments.getMana(player).setSomeInteger(someInteger);",
        "FullmodAttachments.getMana(player).setSomeText(someText + someBlockPos.toShortString());",
        "FullmodNetwork.sendTo(player, new ShowManaPacket(someBoolean, someInteger, someLong, someDecimal, someText, someBlockPos));",
    ]))
    p.add_packet(Packet("show-mana", PacketDirection.TO_CLIENT, fields, [
        'player.displayClientMessage(net.minecraft.network.chat.Component.literal(someText + someInteger), true);',
        "client.getSoundManager();",
    ]))
    p.add_packet(Packet("ping", PacketDirection.TO_SERVER, body_lines=["player.heal(1);"]))


def _screens(p: ModProject) -> None:
    p.add_block(Block("gem-press", block_entity=BlockEntity(
        [DataField("progress"), DataField("goal", default=80), DataField("speed", DataType.DECIMAL, 1.5),
         DataField("label", DataType.TEXT, "Press"), DataField("target", DataType.BLOCK_POS)],
        inventory_size=3, tick_lines=["entity.setProgress((entity.getProgress() + 1) % (entity.getGoal() + 1));"],
    )))
    p.add_screen(Screen("gem_press", "Gem Press", "gem-press", widgets=[
        Widget(WidgetType.SLOT, 116, 34, slot=2, take_only=True),
        Widget(WidgetType.SLOT, 44, 20, slot=0),
        Widget(WidgetType.SLOT, 44, 48, slot=1),
        Widget(WidgetType.PROGRESS_BAR, 74, 38, color=0x2E9E4F, field_name="progress", max_value="goal", width=30, height=8),
        Widget(WidgetType.PROGRESS_BAR, 8, 20, color=0xE07020, field_name="progress", upward=True, width=8, height=46),
        Widget(WidgetType.LABEL, 74, 50, text="{progress}/{goal}"),
        Widget(WidgetType.LABEL, 74, 26, text="x{speed}", color=0x8040A0),
        Widget(WidgetType.LABEL, 90, 6, text="{target}"),
        Widget(WidgetType.BUTTON, 138, 18, 32, 14, "Reset", body_lines=["entity.setProgress(0);", "player.closeContainer();"]),
        Widget(WidgetType.BUTTON, 138, 34, 32, 14, "Fast", body_lines=["entity.setGoal(20);"]),
        Widget(WidgetType.TEXT_FIELD, 74, 62, field_name="label"),
        Widget(WidgetType.IMAGE, 22, 34, texture="gem_icon"),
    ]))
    p.add_screen(Screen("dial", block="fullmod:machines/ticker", height=120, show_player_inventory=False, widgets=[
        Widget(WidgetType.LABEL, 8, 24, text="Count {some_integer}, {some_boolean}"),
        Widget(WidgetType.LABEL, 8, 52, text="{some_long}, {some_text}"),
        Widget(WidgetType.PROGRESS_BAR, 8, 40, field_name="some_integer", max_value=2000, width=160),
    ]))
    p.add_screen(Screen("welcome", "Hello!", width=200, height=80, show_player_inventory=False, widgets=[
        Widget(WidgetType.LABEL, 8, 24, text='A screen with no "block"'),
        Widget(WidgetType.BUTTON, 60, 46, 80, text="Heal", body_lines=["player.heal(4);"], packet="cast_spell",
               packet_values=["true", "7", "8", "1.5", '"clicked"', "minecraft.player.blockPosition()"]),
    ]))


def _particles(p: ModProject) -> None:
    p.add_particle(Particle("gem_spark", count=30, speed=0.2, gravity=0.5, min_lifetime=100, max_lifetime=120, glowing=True))
    p.add_particle(Particle("magic/puff", ParticleShape.SPHERE, count=40, colors=[0xFF0000, 0x00FF00, 0x0000FF], fade_out=True, spread=0.1,
                            min_lifetime=80, max_lifetime=80))
    p.add_particle(Particle("halo", ParticleShape.RING, count=50, speed=0.01, colors=[0xFFD000], collision=False, min_lifetime=80, max_lifetime=80))
    p.add_particle(Particle("geyser", ParticleShape.CONE, count=60, speed=0.3, gravity=1.0, colors=[0xB0E0FF, 0x3060FF], min_lifetime=60, max_lifetime=80))
    p.add_particle(Particle("beam", ParticleShape.LINE, count=40, size=4.0, speed=0.0, colors=[0xFF40FF], fade_out=True, min_lifetime=80, max_lifetime=80))


def _sounds(p: ModProject) -> None:
    p.add_sound(Sound("magic_hum"))
    p.add_sound(Sound("entity.shadow-beast/growl", "Shadow beast growls", [
        SoundVariant("beast/growl_1", volume=0.8, pitch=0.7, weight=3, attenuation_distance=32),
        SoundVariant("fullmod:beast/growl_2", stream=True),
        SoundVariant("minecraft:entity.wolf.growl", is_event=True),
        SoundVariant("magic_hum", is_event=True),
    ]))
    p.add_sound(Sound("bell", fixed_range=48.0, variants=[SoundVariant("minecraft:block.bell.use", is_event=True)]))


def _entities(p: ModProject) -> None:
    for base in EntityBase:
        goals = [AIGoal(goal, i) for i, goal in enumerate(AIGoalType)]
        p.add_entity(EntityType(f"{base.value}_thing", base, goals=goals))
    p.add_entity(EntityType(
        "shadow_beast", EntityBase.MONSTER, 1.2, 2.4, fireproof=True, can_swim=False, loot_table_id="chests/treasure",
        attributes=[
            EntityAttribute("max_health", 30.0), EntityAttribute("attack_damage", 5.0),
            EntityAttribute("movement_speed", 0.25), EntityAttribute("follow_range", 40.0),
            EntityAttribute("spawn_reinforcements", 0.1),
        ],
        ambient_sound="entity.shadow-beast/growl", hurt_sound="fullmod:bell", death_sound="minecraft:entity.wolf.death",
        spawn_rules=SpawnRules(
            MobCategory.MONSTER, 20, 1, 2, ["minecraft:plains", "fullmod:crystal_caves", "#minecraft:is_forest"],
        ),
    ))
    p.add_entity(EntityType("puddler", EntityBase.WATER_ANIMAL, spawn_rules=SpawnRules(MobCategory.WATER_CREATURE)))
    p.add_entity(EntityType(
        "nibbler", EntityBase.ANIMAL, spawn_rules=SpawnRules(),
        goals=[AIGoal(AIGoalType.TEMPT, 1, {"item": "steak-2", "speed": 1.2})],
    ))
    p.add_entity(EntityType(
        "gem_hound", EntityBase.TAMABLE_ANIMAL, attributes=[EntityAttribute("attack_damage", 3.0)],
        goals=[
            AIGoal(AIGoalType.SIT_WHEN_ORDERED, 1), AIGoal(AIGoalType.MELEE_ATTACK, 2),
            AIGoal(AIGoalType.FOLLOW_OWNER, 3, {"speed": 1.2, "start": 8, "stop": 3}),
            AIGoal(AIGoalType.FLEE_ENTITY, 4, {"target": "shadow_beast"}), AIGoal(AIGoalType.OWNER_HURT_TARGET, 1),
            AIGoal(AIGoalType.NEAREST_ATTACKABLE_TARGET, 2, {"target": "minecraft:chicken"}),
            AIGoal(AIGoalType.NEAREST_ATTACKABLE_TARGET, 3, {"target": "nibbler"}),
        ],
        spawn_rules=SpawnRules(weight=5, biomes=["minecraft:plains"], min_light=0, max_light=15,
                               blocks=["#minecraft:planks", "magic_ore"], min_y=-60, max_y=100),
    ))
    p.add_entity(EntityType("deep_fish", EntityBase.WATER_ANIMAL, spawn_rules=SpawnRules(MobCategory.WATER_CREATURE, max_y=20)))
    p.add_entity(EntityType("day_fiend", EntityBase.MONSTER, spawn_rules=SpawnRules(MobCategory.MONSTER, min_light=0, min_y=200)))
    p.add_entity(EntityType("high_goat", EntityBase.ANIMAL, spawn_rules=SpawnRules(min_y=250)))
    p.add_entity(EntityType("ore_ghost", EntityBase.FLYING_MOB, spawn_rules=SpawnRules(blocks=["minecraft:bedrock"])))
    for name, food in (("ore_eater", "fullmod:magic_ore"), ("plank_eater", "#minecraft:planks")):
        p.add_entity(EntityType(name, EntityBase.ANIMAL, goals=[AIGoal(AIGoalType.TEMPT, 1, {"item": food})]))


def _worldgen(p: ModProject) -> None:
    features = [PlacedFeature(f"some_{t.value}", t, FEATURE_BLOCKS[t], 6) for t in FeatureType]
    features += [
        PlacedFeature("bare_tree", FeatureType.TREE, "minecraft:stripped_spruce_log"),
        PlacedFeature("own_disk", FeatureType.DISK, "stone_block", 3),
        PlacedFeature("custom_geode", FeatureType.GEODE, "minecraft:stone"),
        PlacedFeature("rimmed_lake", FeatureType.LAKE, "minecraft:mud", placement=PlacementConfig(rarity=9)),
        PlacedFeature("rock_spring", FeatureType.SPRING, "minecraft:netherrack"),
    ]
    features += [
        PlacedFeature(f"{kind.value}_ore", block="minecraft:gold_ore",
                      placement=PlacementConfig(4, -32, 64, kind, rarity=2))
        for kind in HeightRangeType
    ]
    p.terrain = _terrain()
    p.add_biome(Biome("crystal_caves", temperature=0.3, humidity=0.8, grass_color="#00FF00",
                      foliage_color="#11FF11", features=features,
                      spawn_costs={"shadow_beast": {"energy_budget": 0.7, "charge": 0.15}}))
    p.add_biome(Biome("dry_flats", temperature=1.8, humidity=0.0, erosion=0.4, features=features[2::-1]))
    p.add_biome(Biome("dry_twin", temperature=1.8, humidity=0.0, erosion=0.4, features=features[:1]))


def _terrain() -> Terrain:
    """Hills with caves, made with every kind of node there is."""
    kind = NodeKind
    return Terrain([
        DensityNode("height", kind.Y_GRADIENT, settings={"from_y": 0, "to_y": 128, "from_value": 1.0, "to_value": -1.0}),
        DensityNode("bumps", kind.NOISE, settings={"noise": "minecraft:surface", "xz_scale": 0.5, "y_scale": 0.0}),
        DensityNode("bumps_once", kind.FLAT_CACHE, {"input": "bumps"}),
        DensityNode("curve", kind.SPLINE, {"input": "bumps_once"}, {"points": [[-0.6, -0.4, 0.0], [0.0, 0.1, 0.8], [0.5, 0.3, 0.1]]}),
        DensityNode("curve_once", kind.CACHE_2D, {"input": "curve"}),
        DensityNode("hills", kind.ADD, {"a": "height", "b": "curve_once"}),
        DensityNode("lumps", kind.NOISE, settings={"noise": "lump", "xz_scale": 1.0, "y_scale": 1.5}),
        DensityNode("lumps_once", kind.CACHE_ONCE, {"input": "lumps"}),
        DensityNode("lumps_cubed", kind.CUBE, {"input": "lumps_once"}),
        DensityNode("lumps_flat", kind.HALF_NEGATIVE, {"input": "lumps_cubed"}),
        DensityNode("lumps_flatter", kind.QUARTER_NEGATIVE, {"input": "lumps_flat"}),
        DensityNode("rough", kind.ADD, {"a": "hills", "b": "lumps_flatter"}),
        DensityNode("holes", kind.ABS, {"input": "lumps_once"}),
        DensityNode("holes_wide", kind.SQUARE, {"input": "holes"}),
        DensityNode("small", kind.CONSTANT, settings={"value": -0.004}),
        DensityNode("walls", kind.ADD, {"a": "holes_wide", "b": "small"}),
        DensityNode("strong_walls", kind.MULTIPLY, {"a": "walls", "b": 8}),
        DensityNode("cut", kind.MIN, {"a": "rough", "b": "strong_walls"}),
        DensityNode("deep", kind.Y_GRADIENT, settings={"from_y": -64, "to_y": -40, "from_value": 1.0, "to_value": -1.0}),
        DensityNode("floor", kind.MAX, {"a": "cut", "b": "deep"}),
        DensityNode("limits", kind.CLAMP, {"input": "floor"}, {"min": -0.9, "max": 0.8}),
        DensityNode("smooth", kind.SQUEEZE, {"input": "limits"}),
        DensityNode("land", kind.BLEND, {"input": "smooth"}),
    ], "land", [Noise("lump", -6, [1.0, 0.0, 0.5])], sea_level=60, block="stone_block", under_block="minecraft:coarse_dirt")


def _structures(p: ModProject) -> None:
    """A village of towers and halls, with stairs up, a path over the land, a chest, and some ruin."""
    editor = StructureEditor(EditSession(p))
    editor.set_processors(
        "ruin", Processor(ProcessorKind.REPLACE, 0.3, "stone_bricks", "mossy_stone_bricks"),
        Processor(ProcessorKind.REPLACE, 0.2, "minecraft:mossy_stone_bricks", "stone_block"), Processor(ProcessorKind.DECAY, 0.05),
    )
    editor.create("tower", 7, 6, 7, spacing=12, separation=4, steps=4)
    editor.fill("tower", (0, 0, 0), (6, 5, 6), "stone_bricks", hollow=True)
    editor.set_block("tower", 1, 1, 1, "minecraft:chest[facing=east,type=single,waterlogged=false]")
    editor.set_loot("tower", 1, 1, 1, "chests/gem")
    editor.set_block("tower", 5, 1, 1, "minecraft:furnace[facing=south,lit=false]")
    editor.set_block("tower", 1, 1, 5, "stone_block")
    editor.create_piece("hall", 3, 4, 9)
    editor.fill("hall", (0, 0, 0), (2, 3, 8), "minecraft:stripped_oak_log[axis=z]", hollow=True)
    # These say in ways of their own where they point
    hall = editor.piece("hall").blocks
    hall["1 1 3"] = "minecraft:rail[shape=south_east,waterlogged=false]"
    hall["1 1 5"] = "minecraft:powered_rail[powered=false,shape=ascending_east,waterlogged=false]"
    if McVersion(p.mc_version).at_least("1.21"):  # an experiment on 1.20.4, where a normal world has air there
        hall["1 1 6"] = "minecraft:crafter[crafting=false,orientation=west_up,triggered=false]"
    editor.create_piece("roof", 5, 3, 5)
    editor.fill("roof", (0, 0, 0), (4, 0, 4), "minecraft:oak_stairs[facing=north,half=top,shape=straight,waterlogged=false]")
    editor.set_block("roof", 2, 2, 2, "minecraft:oak_sign[rotation=3,waterlogged=false]")
    editor.create_piece("path", 3, 1, 6)
    editor.fill("path", (0, 0, 0), (2, 0, 5), "minecraft:dirt_path")
    editor.create_piece("altar", 1, 2, 1)
    editor.fill("altar", (0, 0, 0), (0, 1, 0), "minecraft:gold_block")
    editor.join("tower", (3, 1, 0, "north"), "hall", (1, 1, 8, "south"), pool="ways")
    for x, z, facing in ((6, 3, "east"), (3, 6, "south"), (0, 3, "west")):
        editor.add_jigsaw("tower", x, 1, z, facing, pool="ways", target="fullmod:ways", turns_into="minecraft:air")
    editor.join("hall", (1, 1, 0, "north"), "tower", (3, 1, 6, "south"), pool="towers")
    editor.piece("hall").jigsaws[-1].turns_into = "minecraft:oak_fence_gate[facing=north,in_wall=false,open=false,powered=false]"
    editor.piece("tower").jigsaws[-1].pool = "ways"
    editor.piece("tower").jigsaws[-1].target = "fullmod:ways"
    editor.join("tower", (3, 5, 3, "up"), "roof", (2, 0, 2, "down"), pool="roofs")
    editor.piece("tower").jigsaws[-1].rollable = False
    editor.join("tower", (3, 0, 3, "up"), "altar", (0, 0, 0, "down"), pool="altars")
    editor.join("tower", (5, 0, 0, "north"), "path", (1, 0, 5, "south"), pool="paths")
    editor.set_entry("paths", "path", follow_ground=True)
    editor.set_entry("ways", "", weight=1)
    editor.set_entry("ways", "hall", weight=4)
    editor.set_entry("towers", "tower", weight=2, processors="ruin")
    editor.set_entry("tower", "tower", processors="ruin")
    editor.pool("towers").fallback = "ends"
    editor.create_piece("end", 3, 3, 1)
    editor.fill("end", (0, 0, 0), (2, 2, 0), "minecraft:stone_bricks")
    editor.add_jigsaw("end", 1, 1, 0, "south", name="fullmod:towers", turns_into="minecraft:stone_bricks")
    editor.create_pool("ends", "end")


def _data(p: ModProject) -> None:
    gem, ore = "fullmod:magic_gem", "fullmod:magic_ore"
    p.add_potion(Potion("focus", [PotionEffect("minecraft:speed", 1200, 1), PotionEffect("night_vision", 600)]))
    p.add_potion(Potion("deep/focus-2", [PotionEffect("minecraft:regeneration", 200)], "Deep Focus"))
    p.add_recipe(BrewingRecipe("brew_focus", "magic_gem", "focus"))
    p.add_recipe(BrewingRecipe("brew_deep", "minecraft:redstone", "fullmod:deep/focus-2", "focus"))
    p.add_recipe_type(CustomRecipeType("crushing", 3, [
        DataField("time", DataType.INTEGER, 100), DataField("needs_water", DataType.BOOLEAN), DataField("energy", DataType.LONG, 5_000_000_000),
        DataField("bonus_chance", DataType.DECIMAL, 0.25), DataField("sound_name", DataType.TEXT, "crunch"), DataField("spot", DataType.BLOCK_POS),
    ]))
    p.add_recipe_type(CustomRecipeType("melting"))
    p.add_recipe(CustomRecipe("crush/ore", "crushing", ["magic_ore", "#minecraft:planks"], gem, 3, {
        "time": 40, "needs_water": True, "energy": 6_000_000_000, "bonus_chance": 0.5, "sound_name": 'a "loud" one', "spot": [1, 64, -5],
    }, "{Charge:5}"))
    p.add_recipe(CustomRecipe("crush/dirt", "crushing", ["minecraft:dirt"], "minecraft:sand"))
    p.add_recipe(CustomRecipe("melt", "melting", ["minecraft:sand"], "minecraft:glass", 2))
    p.add_recipe(ShapedRecipe("ore_block", ["GG", "PP"], {"G": gem, "P": "#minecraft:planks"}, ore, 2))
    p.add_recipe(ShapelessRecipe("gems", ["magic_ore", "minecraft:stick"], "magic_gem", 4, "{Charge:5}"))
    p.add_recipe(SmeltingRecipe("smelt", ore, gem, 0.7, result_nbt="{Charge:5}"))
    p.add_recipe(BlastingRecipe("blast", ore, gem))
    p.add_recipe(SmokingRecipe("smoke", "minecraft:beef", "fullmod:steak-2"))
    p.add_recipe(CampfireRecipe("campfire", "minecraft:beef", "fullmod:steak-2", 0.35, 300))
    p.add_recipe(StonecuttingRecipe("cut", ore, gem, 2, "{Charge:5}"))
    p.add_recipe(SmithingRecipe(
        "smith", "minecraft:netherite_upgrade_smithing_template", "minecraft:iron_axe", gem, "fullmod:magic_axe", "{Charge:5}",
    ))

    p.add_loot_table(LootTable("chests/treasure", "chest", [LootPool(1, 3, 1.0, [
        LootEntry("magic_gem", 5, 1, 4, functions=list(LootFunction)),
        LootEntry("minecraft:diamond", conditions=[LootCondition.RANDOM_CHANCE],
                  condition_params={"random_chance": {"chance": 0.3}}),
    ])]))
    p.add_loot_table(LootTable("blocks/ghost", "block", [LootPool(entries=[LootEntry(
        "magic_gem", conditions=[c for c in LootCondition if c != LootCondition.RANDOM_CHANCE],
        condition_params={"match_tool": {"items": ["minecraft:shears", "magic_hoe"]}},
    )])]))

    p.add_loot_table(LootTable("blocks/odd_tagged", "block", [LootPool(entries=[LootEntry(
        "magic_gem", conditions=[LootCondition.MATCH_TOOL],
        condition_params={"match_tool": {"items": "#minecraft:axes"}},
    )])]))

    # ServerChecks rolls this one: three planks of some kind, a gem and a charged stick, and nothing else
    def sure(name: str, *rest, **more) -> LootPool:
        return LootPool(entries=[LootEntry(name, *rest, **more)])

    def in_biomes(*biomes: str) -> dict:
        charge = {"function_params": {"set_nbt": {"nbt": "{Charge:5}"}}, "functions": [LootFunction.SET_NBT]}
        return charge | {"conditions": [LootCondition.BIOME], "condition_params": {"biome": {"biomes": list(biomes)}}}

    p.add_loot_table(LootTable("chests/gem", "chest", [sure("magic_gem")]))
    p.add_loot_table(LootTable("chests/surprise", "chest", [
        sure("minecraft:planks", 1, 3, 3, entry_type=LootEntryType.TAG),
        sure("chests/gem", entry_type=LootEntryType.TABLE),
        sure("", entry_type=LootEntryType.EMPTY),
        sure("minecraft:stick", **in_biomes("dry_flats", "minecraft:plains")),
        sure("minecraft:bone", **in_biomes("crystal_caves")),
    ]))
    p.add_loot_table(LootTable("chests/maps", "chest", [LootPool(entries=[
        LootEntry("minecraft:map", functions=[LootFunction.EXPLORATION_MAP], function_params={"exploration_map": {"zoom": 1}}),
        LootEntry("minecraft:book", functions=[LootFunction.ENCHANT_RANDOMLY],
                  function_params={"enchant_randomly": {"enchantments": ["minecraft:mending"]}}),
        LootEntry("minecraft:gold_ingot", functions=[LootFunction.LOOTING_ENCHANT],
                  function_params={"looting_enchant": {"min": 1, "max": 3}}),
    ])]))

    def show(icon: str, frame: AdvancementFrame) -> AdvancementDisplay:
        return AdvancementDisplay(icon, "Title", "Text", frame)

    p.add_advancement(Advancement("root", show(gem, AdvancementFrame.TASK), criteria=[AdvancementCriterion("t", TICK)]))
    p.add_advancement(Advancement("eat", show("steak-2", AdvancementFrame.GOAL), "root", [
        AdvancementCriterion("a", CONSUME_ITEM), AdvancementCriterion("b", INVENTORY_CHANGED),
    ], [["a", "b"]]))
    p.add_advancement(Advancement("kill", show("minecraft:bow", AdvancementFrame.CHALLENGE), "root", [
        AdvancementCriterion("k", KILLED_ENTITY),
    ]))
    p.add_advancement(Advancement("empty", show(gem, AdvancementFrame.TASK), "root"))
