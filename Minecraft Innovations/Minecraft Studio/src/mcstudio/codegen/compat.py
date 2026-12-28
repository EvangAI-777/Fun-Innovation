"""What changed between Minecraft versions, in one place, so exporters can ask instead of assuming."""

from __future__ import annotations

from mcstudio.codegen.java import to_java_string
from mcstudio.model.block import Block, BlockMaterial
from mcstudio.model.entity import EntityType
from mcstudio.model.item import FoodProperties, Item
from mcstudio.model.sound import Sound

SPAWN_EGG_COLORS = (0x333333, 0x999999)

# Material -> (SoundType, MapColor)
_MATERIALS = {
    BlockMaterial.STONE: ("STONE", "STONE"),
    BlockMaterial.WOOD: ("WOOD", "WOOD"),
    BlockMaterial.DIRT: ("GRAVEL", "DIRT"),
    BlockMaterial.METAL: ("METAL", "METAL"),
    BlockMaterial.SAND: ("SAND", "SAND"),
    BlockMaterial.WOOL: ("WOOL", "WOOL"),
    BlockMaterial.GLASS: ("GLASS", "NONE"),
    BlockMaterial.ICE: ("GLASS", "ICE"),
    BlockMaterial.LEAVES: ("GRASS", "PLANT"),
    BlockMaterial.PLANT: ("GRASS", "PLANT"),
    BlockMaterial.CORAL: ("CORAL_BLOCK", "COLOR_PINK"),
    BlockMaterial.AMETHYST: ("AMETHYST", "COLOR_PURPLE"),
    BlockMaterial.NETHER: ("NETHERRACK", "NETHER"),
    BlockMaterial.SCULK: ("SCULK", "COLOR_BLACK"),
}

# ID ending -> (vanilla class, whether 1.20 takes its attack damage as an int)
_TOOLS = {
    "pickaxe": ("PickaxeItem", True),
    "axe": ("AxeItem", False),
    "shovel": ("ShovelItem", False),
    "hoe": ("HoeItem", True),
}


def tool_tag(item: Item) -> str:
    """The vanilla tag for this kind of tool. Enchantments look at it to see what they work on."""
    return next((f"{ending}s" for ending in _TOOLS if item.item_id.endswith(ending)), "swords")


def tool_class(item: Item) -> tuple[str, bool]:
    """The model has no tool kind, so the ID decides: ``ruby_pickaxe`` is a pickaxe, anything else a sword."""
    for ending, info in _TOOLS.items():
        if item.item_id.endswith(ending):
            return info
    return "SwordItem", True


# What the data and resource packs are made and tried for. The mod loaders each have a list of their own
PACK_VERSIONS = "1.20 to 1.21.4, 1.21.11 and 26.4.1"


def packs_support(version: str) -> bool:
    asked = McVersion(version)
    return asked.at_least("1.20") and McVersion("1.21.4").key >= asked.key or version in ("1.21.11", "26.4.1")


class McVersion:
    """Answers questions about the Java API and data format of one Minecraft version."""

    def __init__(self, version: str) -> None:
        self.name = version
        parts = [int(p) for p in version.split(".") if p.isdigit()]
        self.key = tuple((parts + [0, 0, 0])[:3])

    def at_least(self, version: str) -> bool:
        return self.key >= McVersion(version).key

    @property
    def java(self) -> int:
        if self.at_least("26.1"):
            return 25
        return 21 if self.at_least("1.20.5") else 17

    # From 1.21.9 on a pack format has a second number, for small changes

    @property
    def data_pack_format(self) -> int | list[int]:
        return self._pick({"26.4": [129, 0], "1.21.11": [94, 1],
                           "1.21.4": 61, "1.21.2": 57, "1.21": 48, "1.20.5": 41, "1.20.3": 26, "1.20.2": 18, "1.20": 15})

    @property
    def resource_pack_format(self) -> int | list[int]:
        return self._pick({"26.4": [104, 0], "1.21.11": [75, 0],
                           "1.21.4": 46, "1.21.2": 42, "1.21": 34, "1.20.5": 32, "1.20.3": 22, "1.20.2": 18, "1.20": 15})

    def pack_formats(self, number: int | list[int]) -> dict:
        """What pack.mcmeta says about the versions a pack is for."""
        return {"pack_format": number} if isinstance(number, int) else {"min_format": number, "max_format": number}

    def _pick(self, table: dict[str, int | list[int]]) -> int | list[int]:
        for since, value in table.items():
            if self.at_least(since):
                return value
        return list(table.values())[-1]

    # --- Java API ---
    #
    # Mod exporters support 1.20.x and 1.21.2+, so one question separates the two APIs.

    @property
    def modern(self) -> bool:
        """True from 1.21.2 on: IDs live in properties, items use components, renderers use render states."""
        return self.at_least("1.21.2")

    @property
    def newer(self) -> bool:
        """True for 1.21.11 and up: saved data goes through ValueInput and ValueOutput, and tools are plain items."""
        return self.at_least("1.21.11")

    @property
    def newest(self) -> bool:
        """True for 26.4 and up, which came with names of its own and moved a lot around."""
        return self.at_least("26.4")

    def location(self, namespace: str, path: str) -> str:
        """Expression for a ResourceLocation. ``namespace`` is Java, ``path`` is plain text."""
        call = "ResourceLocation.fromNamespaceAndPath" if self.at_least("1.21") else "new ResourceLocation"
        return f"{call}({namespace}, {to_java_string(path)})"

    def full_location(self, resource_id: str) -> str:
        """Expression for a ResourceLocation from a full ID such as ``minecraft:plains``."""
        namespace, _, path = resource_id.rpartition(":")
        return self.location(to_java_string(namespace or "minecraft"), path)

    def food_choice(self, item_id: str) -> tuple[str, list[str]]:
        """Java for an item or #tag that a mob likes, and its imports."""
        if item_id.startswith("#"):
            return f"TagKey.create(Registries.ITEM, {self.full_location(item_id[1:])})", [
                "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation",
                "net.minecraft.tags.TagKey",
            ]
        namespace, _, path = item_id.rpartition(":")
        if namespace in ("", "minecraft"):
            return f"Items.{path.upper()}", ["net.minecraft.world.item.Items"]
        # Items has constants for vanilla items only
        return self.lookup("ITEM", item_id)

    def lookup(self, registry: str, resource_id: str) -> tuple[str, list[str]]:
        """Java that finds something registered under a full ID, and its imports."""
        get = "getValue" if self.modern else "get"
        return f"BuiltInRegistries.{registry}.{get}({self.full_location(resource_id)})", [
            "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
        ]

    def sound_event(self, sound: Sound, namespace: str) -> str:
        location = self.location(namespace, sound.sound_id)
        if sound.fixed_range is None:
            return f"SoundEvent.createVariableRangeEvent({location})"
        return f"SoundEvent.createFixedRangeEvent({location}, {sound.fixed_range}f)"

    def key_expr(self, registry: str, namespace: str, path: str) -> str:
        return f"ResourceKey.create(Registries.{registry}, {self.location(namespace, path)})"

    def block_properties(self, block: Block, namespace: str) -> str:
        sound, color = _MATERIALS[block.material]
        props = "BlockBehaviour.Properties.of()"
        if self.modern:
            props += f".setId({self.key_expr('BLOCK', namespace, block.block_id)})"
        props += f".mapColor(MapColor.{color}).sound(SoundType.{sound})"
        props += f".strength({block.hardness}f, {block.resistance}f)"
        if block.luminance:
            props += f".lightLevel(state -> {block.luminance})"
        if block.slipperiness != 0.6:
            props += f".friction({block.slipperiness}f)"
        if block.no_collision:
            props += ".noCollission()"  # Mojang's spelling
        elif block.transparent:
            props += ".noOcclusion()"
        if block.requires_tool:
            props += ".requiresCorrectToolForDrops()"
        return props

    def new_block(self, block: Block, namespace: str) -> str:
        name = block.java_class_name if block.block_entity else "Block"
        return f"new {name}({self.block_properties(block, namespace)})"

    def new_item_properties(self, namespace: str, item_id: str, block_item: bool = False) -> str:
        props = "new Item.Properties()"
        if self.modern:
            props += f".setId({self.key_expr('ITEM', namespace, item_id)})"
            if block_item:
                props += ".useBlockDescriptionPrefix()"
        return props

    def new_item(self, item: Item, namespace: str) -> str:
        """Constructor call for a custom item, as the vanilla tool class its ID names if it is a tool."""
        props = self.new_item_properties(namespace, item.item_id)
        if item.is_tool:
            if not self.modern:
                props += f".durability({item.tool.durability})"
        elif item.max_stack_size != 64:
            props += f".stacksTo({item.max_stack_size})"
        if item.fireproof:
            props += ".fireResistant()"
        if item.glint and self.modern:
            props += ".component(DataComponents.ENCHANTMENT_GLINT_OVERRIDE, true)"
        if item.is_food:
            props += f".food({self.food(item.food)})"
        call = f"new Item({props})"
        if item.is_tool:
            tool, whole_damage = tool_class(item)
            kind = tool_tag(item).removesuffix("s")
            damage, tier = item.tool.attack_damage, item.tool.tier.value.upper()
            if self.modern:
                base = f"ToolMaterial.{tier}"
                enchantability = item.tool.enchantability
                if enchantability is None:
                    enchantability = f"{base}.enchantmentValue()"
                material = (
                    f"new ToolMaterial({base}.incorrectBlocksForDrops(), {item.tool.durability}, {base}.speed(), "
                    f"{base}.attackDamageBonus(), {enchantability}, {base}.repairItems())"
                )
                damage_expr = f"{damage}f"
            else:
                material = f"Tiers.{tier}"
                damage_expr = str(round(damage)) if whole_damage else f"{damage}f"
            if self.newest or self.newer and kind in ("sword", "pickaxe"):
                return f"new Item({props}.{kind}({material}, {damage_expr}, {item.tool.attack_speed}f))"
            call = f"new {tool}({material}, {damage_expr}, {item.tool.attack_speed}f, {props})"
        if not self.modern:
            changes = []
            if item.glint:
                changes.append("@Override public boolean isFoil(ItemStack stack) { return true; }")
            if item.is_tool and item.tool.enchantability is not None:
                changes.append(f"@Override public int getEnchantmentValue() {{ return {item.tool.enchantability}; }}")
            if changes:
                call += f" {{ {' '.join(changes)} }}"
        return call

    def food(self, food: FoodProperties) -> str:
        saturation = "saturationModifier" if self.modern else "saturationMod"
        builder = f"new FoodProperties.Builder().nutrition({food.nutrition}).{saturation}({food.saturation}f)"
        if not self.modern:
            if food.is_meat:
                builder += ".meat()"  # an item tag later on
            if food.eat_seconds <= 0.8:
                builder += ".fast()"  # the only other speed there is
        if food.can_always_eat:
            builder += ".alwaysEdible()" if self.modern else ".alwaysEat()"
        builder += ".build()"
        if self.modern and food.eat_seconds != 1.6:
            builder += f", Consumables.defaultFood().consumeSeconds({food.eat_seconds}f).build()"
        return builder

    def id_imports(self) -> list[str]:
        """Imports ``setId`` relies on."""
        if not self.modern:
            return []
        return [
            "net.minecraft.core.registries.Registries",
            "net.minecraft.resources.ResourceKey",
            "net.minecraft.resources.ResourceLocation",
        ]

    def block_imports(self) -> list[str]:
        return self.id_imports() + [
            "net.minecraft.world.item.BlockItem",
            "net.minecraft.world.item.Item",
            "net.minecraft.world.level.block.Block",
            "net.minecraft.world.level.block.SoundType",
            "net.minecraft.world.level.block.state.BlockBehaviour",
            "net.minecraft.world.level.material.MapColor",
        ]

    def item_imports(self, items: list[Item]) -> list[str]:
        imports = self.id_imports() + ["net.minecraft.world.item.Item"]
        if any(i.is_food for i in items):
            imports.append("net.minecraft.world.food.FoodProperties")
        if self.modern and any(i.is_food and i.food.eat_seconds != 1.6 for i in items):
            imports.append("net.minecraft.world.item.component.Consumables")
        if any(i.glint for i in items):
            imports.append("net.minecraft.core.component.DataComponents" if self.modern else "net.minecraft.world.item.ItemStack")
        if any(i.is_tool for i in items):
            imports.append(f"net.minecraft.world.item.{'ToolMaterial' if self.modern else 'Tiers'}")
            # Swords and pickaxes are plain items since 1.21.5, and all tools since 26.4
            kept = [i for i in items if i.is_tool and not self.newest and not (self.newer and tool_tag(i) in ("swords", "pickaxes"))]
            imports += [f"net.minecraft.world.item.{tool_class(i)[0]}" for i in kept]
        return imports

    def entity_type(self, entity: EntityType, namespace: str) -> str:
        category = entity.spawn_rules.category.value.upper() if entity.spawn_rules else "CREATURE"
        builder = (
            f"EntityType.Builder.of({entity.java_class_name}::new, MobCategory.{category})"
            f".sized({entity.width}f, {entity.height}f)"
        )
        if entity.fireproof:
            builder += ".fireImmune()"
        if self.modern:
            return f"{builder}.build({self.key_expr('ENTITY_TYPE', namespace, entity.entity_id)})"
        return f"{builder}.build({to_java_string(entity.entity_id)})"

    def spawn_egg_args(self, entity: EntityType, type_expr: str, namespace: str) -> str:
        """Constructor arguments of a spawn egg. Its colors moved to the item model in 1.21.4, and its mob into the properties."""
        if self.newer:
            return f"{self.new_item_properties(namespace, entity.entity_id + '_spawn_egg')}.{'spawns' if self.newest else 'spawnEgg'}({type_expr})"
        colors = "" if self.at_least("1.21.4") else "0x{:06X}, 0x{:06X}, ".format(*SPAWN_EGG_COLORS)
        return f"{type_expr}, {colors}{self.new_item_properties(namespace, entity.entity_id + '_spawn_egg')}"

    def spawn_placement_type(self, name: str) -> tuple[str, str]:
        """Expression and import for ``ON_GROUND`` or ``IN_WATER``."""
        if self.modern:
            return f"SpawnPlacementTypes.{name}", "net.minecraft.world.entity.SpawnPlacementTypes"
        return f"SpawnPlacements.Type.{name}", "net.minecraft.world.entity.SpawnPlacements"

    # --- Data format ---

    def data_dir(self, plural: str) -> str:
        """Data folders lost their plural s in 1.21."""
        if not self.at_least("1.21"):
            return plural
        return {"recipes": "recipe", "loot_tables": "loot_table", "advancements": "advancement",
                "blocks": "block", "items": "item", "structures": "structure"}[plural]

    @property
    def world_version(self) -> int:
        """The number Minecraft puts in what it saves, to know what to bring up to date. An older one does no harm."""
        known = {
            "1.21.4": 4189, "1.21.3": 4082, "1.21.1": 3955, "1.21": 3953, "1.20.6": 3839, "1.20.5": 3837, "1.20.4": 3700,
            "1.20.2": 3578, "1.20.1": 3465,
        }
        return next((number for version, number in known.items() if self.at_least(version)), 3463)

    def item(self, item_id: str) -> dict:
        """An item stack in an advancement icon or recipe result."""
        return {"id" if self.at_least("1.20.5") else "item": item_id}

    def uniform_int(self, low: int, high: int) -> dict:
        """Random whole number in worldgen data."""
        bounds = {"min_inclusive": low, "max_inclusive": high}
        return {"type": "minecraft:uniform"} | (bounds if self.at_least("1.20.5") else {"value": bounds})

    def ingredient(self, item_id: str) -> str | dict:
        """A recipe ingredient. ``#`` starts a tag."""
        if self.at_least("1.21.2"):
            return item_id
        return {"tag": item_id[1:]} if item_id.startswith("#") else {"item": item_id}

    def silk_touch(self) -> dict:
        """Item predicate for a tool with Silk Touch."""
        key = "enchantments" if self.at_least("1.21") else "enchantment"
        enchantments = [{key: "minecraft:silk_touch", "levels": {"min": 1}}]
        if self.at_least("1.20.5"):
            return {"predicates": {"minecraft:enchantments": enchantments}}
        return {"enchantments": enchantments}


DEFAULT_VERSION = McVersion("1.21.4")
