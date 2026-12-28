"""The property editors for blocks and items, with templates to start from.

::

    ore = BlockEditor.create(session, "ruby_ore", "ore")
    ore.set_tool_level("iron")
    ore.set(hardness=4.0, drag="hardness")
    ore.break_time("diamond")          # seconds with the right tool

    sword = ItemEditor.create(session, "ruby_sword", "diamond_sword")
    sword.set_tool(enchantability=ENCHANTABILITY["gold"])

Every method changes the project right away, as one step to undo. ``None`` for a tool level means no level at all.
"""

from __future__ import annotations

from dataclasses import fields, replace
from math import ceil

from mcstudio.model.block import Block, BlockMaterial
from mcstudio.model.item import CreativeTab, FoodProperties, Item, ToolProperties, ToolTier
from mcstudio.model.look import SIDES
from mcstudio.validate import Problem

from .look import spread_sides
from .session import EditSession

M = BlockMaterial

# Close to Minecraft's own blocks. Whatever a template leaves out is a new block's default
BLOCK_TEMPLATES: dict[str, dict] = {
    "stone": dict(requires_tool=True),
    "deepslate": dict(hardness=3.0, requires_tool=True),
    "ore": dict(hardness=3.0, resistance=3.0, requires_tool=True, tags=["needs_iron_tool"]),
    "deepslate_ore": dict(hardness=4.5, resistance=3.0, requires_tool=True, tags=["needs_iron_tool"]),
    "metal_block": dict(material=M.METAL, hardness=5.0, requires_tool=True, tags=["needs_stone_tool"]),
    "obsidian": dict(hardness=50.0, resistance=1200.0, requires_tool=True, tags=["needs_diamond_tool"]),
    "bedrock": dict(hardness=-1.0, resistance=3600000.0),
    "planks": dict(material=M.WOOD, hardness=2.0, resistance=3.0, tags=["mineable/axe"]),
    "log": dict(material=M.WOOD, hardness=2.0, resistance=2.0, tags=["mineable/axe"]),
    "dirt": dict(material=M.DIRT, hardness=0.5, resistance=0.5, tags=["mineable/shovel"]),
    "sand": dict(material=M.SAND, hardness=0.5, resistance=0.5, tags=["mineable/shovel"]),
    "wool": dict(material=M.WOOL, hardness=0.8, resistance=0.8),
    "glass": dict(material=M.GLASS, hardness=0.3, resistance=0.3, transparent=True),
    "lamp": dict(material=M.GLASS, hardness=0.3, resistance=0.3, luminance=15),
    "ice": dict(material=M.ICE, hardness=0.5, resistance=0.5, slipperiness=0.98, transparent=True, tags=["mineable/pickaxe"]),
    "leaves": dict(material=M.LEAVES, hardness=0.2, resistance=0.2, transparent=True, tags=["mineable/hoe"]),
    "plant": dict(material=M.PLANT, hardness=0.0, resistance=0.0, no_collision=True, transparent=True),
    "crystal": dict(material=M.AMETHYST, tags=["mineable/pickaxe"], requires_tool=True),
}

FOOD_TEMPLATES: dict[str, FoodProperties] = {
    "snack": FoodProperties(1, 0.3, eat_seconds=0.8),
    "berries": FoodProperties(2, 0.1),
    "cookie": FoodProperties(2, 0.1),
    "apple": FoodProperties(4, 0.3),
    "bread": FoodProperties(5, 0.6),
    "raw_meat": FoodProperties(3, 0.3, is_meat=True),
    "cooked_meat": FoodProperties(8, 0.8, is_meat=True),
    "golden_apple": FoodProperties(4, 1.2, can_always_eat=True),
}

# How good the enchantments of Minecraft's own tools get
ENCHANTABILITY = {"wood": 15, "stone": 5, "iron": 14, "gold": 22, "diamond": 10, "netherite": 15}
_DURABILITY = {"wood": 59, "stone": 131, "iron": 250, "gold": 32, "diamond": 1561, "netherite": 2031}
_MINING_SPEED = {"wood": 2, "stone": 4, "iron": 6, "gold": 12, "diamond": 8, "netherite": 9}
_LEVELS = {"wood": 0, "gold": 0, "stone": 1, "iron": 2, "diamond": 3, "netherite": 4}
_TIERS = tuple(_DURABILITY)
# Attack damage and speed per tier, in the order of _TIERS. Swords, pickaxes and shovels are the same in every tier
_ATTACK = {
    "sword": [(3.0, -2.4)] * 6,
    "pickaxe": [(1.0, -2.8)] * 6,
    "shovel": [(1.5, -3.0)] * 6,
    "axe": [(6.0, -3.2), (7.0, -3.2), (6.0, -3.1), (6.0, -3.0), (5.0, -3.0), (5.0, -3.0)],
    "hoe": [(0.0, -3.0), (-1.0, -2.0), (-2.0, -1.0), (0.0, -3.0), (-3.0, 0.0), (-4.0, 0.0)],
}

TOOL_TEMPLATES: dict[str, ToolProperties] = {
    f"{tier}_{kind}": ToolProperties(ToolTier(tier), damage, speed, _DURABILITY[tier])
    for kind, attacks in _ATTACK.items() for tier, (damage, speed) in zip(_TIERS, attacks)
}


class _PropertyEditor:
    """What the two editors share. Subclasses say which list of the project they are about."""

    kind: str

    def __init__(self, session: EditSession, thing_id: str) -> None:
        self.session = session
        self.id = thing_id
        self._thing  # noqa: B018 -- complains right away when there is no such thing

    @property
    def _thing(self):
        """The block or item as it is now. Look it up again after an undo."""
        things = getattr(self.session.project, f"{self.kind}s")
        found = next((t for t in things if getattr(t, f"{self.kind}_id") == self.id), None)
        if found is None:
            raise ValueError(f"The project has no {self.kind} {self.id!r}")
        return found

    @classmethod
    def _add(cls, session: EditSession, thing) -> None:
        thing_id = getattr(thing, f"{cls.kind}_id")
        if any(getattr(t, f"{cls.kind}_id") == thing_id for t in getattr(session.project, f"{cls.kind}s")):
            raise ValueError(f"The project already has {'an' if cls.kind == 'item' else 'a'} {cls.kind} {thing_id!r}")
        with session.change(f"Add {cls.kind} {thing_id}") as project:
            getattr(project, f"{cls.kind}s").append(thing)

    def problems(self) -> list[Problem]:
        where = f"{self.kind} {self.id!r}"
        return [p for p in self.session.problems() if p.where == where]

    def set(self, drag: str | None = None, **values) -> None:
        """Change properties by name. A value that isn't allowed changes nothing."""
        thing = self._thing
        names = [f.name for f in fields(thing) if f.name != f"{self.kind}_id"]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"{self.kind.capitalize()}s have no {unknown[0]!r}. Available: {', '.join(names)}")
        replace(thing, **values)  # makes one with the new values, which checks their limits
        with self._change(f"Set {', '.join(values)} of", drag):
            for name, value in values.items():
                setattr(thing, name, value)

    def toggle_tag(self, tag: str) -> bool:
        """Add a tag, or take it off. Returns whether it is there now."""
        tags = self._thing.tags
        same = [t for t in tags if t.removeprefix("minecraft:") == tag.removeprefix("minecraft:")]
        with self._change(f"{'Remove' if same else 'Add'} tag {tag} of"):
            tags[:] = [t for t in tags if t not in same] if same else [*tags, tag]
        return not same

    def _change(self, label: str, drag: str | None = None):
        return self.session.change(f"{label} {self.id}", drag and f"{self.kind} {self.id} {drag}")


class BlockEditor(_PropertyEditor):
    """One block of the project."""

    kind = "block"

    @classmethod
    def create(cls, session: EditSession, block_id: str, template: str = "stone") -> BlockEditor:
        """Add a block that starts out like the ones a template is named after."""
        cls._add(session, Block(block_id, **_template(BLOCK_TEMPLATES, template)))
        return cls(session, block_id)

    @property
    def block(self) -> Block:
        return self._thing

    def apply_template(self, template: str) -> None:
        """Make the block feel like another one. What it drops, its other tags and what it stores all stay."""
        block, new = self.block, Block(self.id, **_template(BLOCK_TEMPLATES, template))
        with self._change(f"Use the {template} template for"):
            for name in ("material", "hardness", "resistance", "requires_tool", "luminance", "slipperiness", "no_collision",
                         "transparent"):
                setattr(block, name, getattr(new, name))
            block.tags = [t for t in block.tags if not _is_mining_tag(t)] + new.tags

    def set_sides(self, drag: str | None = None, **sides: str | None) -> None:
        """Give sides a texture of their own: ``set_sides(ends="ruby_log_top")``, or ``None`` for the block's usual one.

        Sides are up, down, north, south, west and east, and top, bottom, ends, around and all for several at once.
        """
        new = {**self.block.sides, **spread_sides(sides)}
        self.set(drag, sides={side: new[side] for side in SIDES if new.get(side)})

    @property
    def tool_level(self) -> str | None:
        """The worst tool that gets the block's drops: wood, stone, iron, diamond, or None for bare hands."""
        if not self.block.requires_tool:
            return None
        needed = {t.rpartition(":")[2] for t in self.block.tags}
        return next((level for level in ("diamond", "iron", "stone") if f"needs_{level}_tool" in needed), "wood")

    def set_tool_level(self, level: str | None) -> None:
        """Choose the worst tool that still gets the drops."""
        if level not in (None, "wood", "stone", "iron", "diamond"):
            raise ValueError(f"Unknown tool level: {level!r}. Available: wood, stone, iron, diamond or None")
        block = self.block
        with self._change("Set the tool level of"):
            block.requires_tool = level is not None
            block.tags = [t for t in block.tags if not t.rpartition(":")[2].startswith("needs_")]
            if level not in (None, "wood"):
                block.tags.append(f"needs_{level}_tool")

    def break_time(self, tier: str | None = None) -> float | None:
        """Seconds to break the block with the right kind of tool, or by hand. None = never."""
        if tier is not None and tier not in _TIERS:
            raise ValueError(f"Unknown tier: {tier!r}. Available: {', '.join(_TIERS)}")
        block = self.block
        if block.hardness < 0:
            return None
        if block.hardness == 0:
            return 0.0
        needed = self.tool_level
        gets_drops = needed is None or (tier is not None and _LEVELS[tier] >= _LEVELS[needed])
        # A tool is only fast on blocks that are made for it
        speed = _MINING_SPEED[tier] if tier and (block.requires_tool or any(_is_mineable(t) for t in block.tags)) else 1
        damage = speed / block.hardness / (30 if gets_drops else 100)
        return 0.0 if damage > 1 else ceil(round(1 / damage, 6)) / 20


class ItemEditor(_PropertyEditor):
    """One item of the project."""

    kind = "item"

    @classmethod
    def create(cls, session: EditSession, item_id: str, template: str | None = None) -> ItemEditor:
        """Add an item, plain or from a food or tool template such as ``bread`` or ``diamond_sword``."""
        item = Item(item_id)
        if template:
            _use_item_template(item, template)
        cls._add(session, item)
        return cls(session, item_id)

    @property
    def item(self) -> Item:
        return self._thing

    def apply_template(self, template: str) -> None:
        """Turn the item into a food or tool like one of Minecraft's own."""
        changed = replace(self.item)
        _use_item_template(changed, template)
        with self._change(f"Use the {template} template for"):
            for name in ("food", "tool", "creative_tab"):
                setattr(self.item, name, getattr(changed, name))

    def set_food(self, drag: str | None = None, **values) -> None:
        """Change some food properties. The item becomes food if it wasn't."""
        self._set_part("food", FoodProperties, values, drag)

    def set_tool(self, drag: str | None = None, **values) -> None:
        """Change some tool properties. The item becomes a tool if it wasn't."""
        if "tier" in values:
            values["tier"] = ToolTier(values["tier"])
        self._set_part("tool", ToolProperties, values, drag)

    def _set_part(self, name: str, kind: type, values: dict, drag: str | None) -> None:
        names = [f.name for f in fields(kind)]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"A {name} has no {unknown[0]!r}. Available: {', '.join(names)}")
        self.set(drag and f"{name} {drag}", **{name: replace(getattr(self.item, name) or kind(), **values)})

    @property
    def enchantability(self) -> int | None:
        """How good the tool's enchantments get, its tier's own value included. None when it isn't a tool."""
        tool = self.item.tool
        if tool is None:
            return None
        return ENCHANTABILITY[tool.tier.value] if tool.enchantability is None else tool.enchantability


def _template(templates: dict, name: str):
    if name not in templates:
        raise ValueError(f"Unknown template: {name!r}. Available: {', '.join(templates)}")
    found = templates[name]
    return {k: list(v) if isinstance(v, list) else v for k, v in found.items()} if isinstance(found, dict) else found


def _use_item_template(item: Item, template: str) -> None:
    found = _template(FOOD_TEMPLATES | TOOL_TEMPLATES, template)
    if isinstance(found, FoodProperties):
        item.food, item.tool, item.creative_tab = found, None, CreativeTab.FOOD_AND_DRINKS
    else:
        fights = template.endswith("_sword")
        item.food, item.tool = None, found
        item.creative_tab = CreativeTab.COMBAT if fights else CreativeTab.TOOLS_AND_UTILITIES


def _is_mineable(tag: str) -> bool:
    return tag.removeprefix("minecraft:").startswith("mineable/")


def _is_mining_tag(tag: str) -> bool:
    return _is_mineable(tag) or tag.rpartition(":")[2].startswith("needs_")
