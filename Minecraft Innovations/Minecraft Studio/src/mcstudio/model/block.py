"""Block definitions for Minecraft mods."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .data import DataField
from .look import check_sides

_BLOCK_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


class BlockMaterial(Enum):
    """Block material types affecting mining behavior and sounds."""
    STONE = "stone"
    WOOD = "wood"
    DIRT = "dirt"
    METAL = "metal"
    SAND = "sand"
    WOOL = "wool"
    GLASS = "glass"
    ICE = "ice"
    LEAVES = "leaves"
    PLANT = "plant"
    CORAL = "coral"
    AMETHYST = "amethyst"
    NETHER = "nether"
    SCULK = "sculk"


@dataclass(frozen=True)
class BlockDrop:
    """An item dropped when a block is broken."""
    item_id: str
    count_min: int = 1
    count_max: int = 1
    requires_silk_touch: bool = False

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "count_min": self.count_min,
            "count_max": self.count_max,
            "requires_silk_touch": self.requires_silk_touch,
        }

    @classmethod
    def from_dict(cls, data: dict) -> BlockDrop:
        return cls(**data)


@dataclass
class BlockEntity:
    """What a block holds besides its state. Every placed block has its own."""
    fields: list[DataField] = field(default_factory=list)  # each gets a getter and a setter
    inventory_size: int = 0  # slots. Multiples of 9 up to 54 open like a chest, and 5 like a hopper
    tick_lines: list[str] = field(default_factory=list)  # Java, with level, pos, state and entity. 20 times a second
    synced: bool = False  # whether players' games get to know the fields too

    def __post_init__(self) -> None:
        if not 0 <= self.inventory_size <= 256:
            raise ValueError(f"Inventory size must be 0-256, got {self.inventory_size}")

    def to_dict(self) -> dict:
        return {
            "fields": [f.to_dict() for f in self.fields],
            "inventory_size": self.inventory_size,
            "tick_lines": self.tick_lines,
            "synced": self.synced,
        }

    @classmethod
    def from_dict(cls, data: dict) -> BlockEntity:
        return cls(
            fields=[DataField.from_dict(f) for f in data.get("fields", [])],
            inventory_size=data.get("inventory_size", 0),
            tick_lines=data.get("tick_lines", []),
            synced=data.get("synced", False),
        )


@dataclass
class Block:
    """A custom block definition."""
    block_id: str
    material: BlockMaterial = BlockMaterial.STONE
    hardness: float = 1.5
    resistance: float = 6.0
    requires_tool: bool = False
    luminance: int = 0
    slipperiness: float = 0.6
    no_collision: bool = False
    transparent: bool = False
    drops: list[BlockDrop] = field(default_factory=list)
    has_block_item: bool = True
    tags: list[str] = field(default_factory=list)  # e.g. ["mineable/pickaxe", "needs_iron_tool"]
    block_entity: BlockEntity | None = None
    # Sides with a texture of their own: {"up": "ruby_log_top"}, or somebody else's, "minecraft:block/oak_log_top"
    sides: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _BLOCK_ID_RE.match(self.block_id):
            raise ValueError(
                f"Invalid block ID: {self.block_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )
        if self.hardness < -1.0:
            raise ValueError(f"Hardness must be >= -1.0, got {self.hardness}")
        if self.resistance < 0:
            raise ValueError(f"Resistance must be >= 0, got {self.resistance}")
        if not (0 <= self.luminance <= 15):
            raise ValueError(f"Luminance must be 0-15, got {self.luminance}")
        check_sides(self.sides, "A block")

    @property
    def java_class_name(self) -> str:
        """The block's own class. Only a block with a block entity has one."""
        return self._class_name("Block")

    @property
    def entity_class_name(self) -> str:
        return self._class_name("BlockEntity")

    def _class_name(self, ending: str) -> str:
        from mcstudio.codegen.java import USED_CLASSES, to_pascal_case
        name = to_pascal_case(self.block_id)
        return f"{name}Mod{ending}" if name + ending in USED_CLASSES else name + ending

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.block_id).upper()

    def to_dict(self) -> dict:
        return {
            "block_id": self.block_id,
            "material": self.material.value,
            "hardness": self.hardness,
            "resistance": self.resistance,
            "requires_tool": self.requires_tool,
            "luminance": self.luminance,
            "slipperiness": self.slipperiness,
            "no_collision": self.no_collision,
            "transparent": self.transparent,
            "drops": [d.to_dict() for d in self.drops],
            "has_block_item": self.has_block_item,
            "tags": self.tags,
            "block_entity": self.block_entity.to_dict() if self.block_entity else None,
            "sides": self.sides,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Block:
        drops = [BlockDrop.from_dict(d) for d in data.get("drops", [])]
        return cls(
            block_id=data["block_id"],
            material=BlockMaterial(data.get("material", "stone")),
            hardness=data.get("hardness", 1.5),
            resistance=data.get("resistance", 6.0),
            requires_tool=data.get("requires_tool", False),
            luminance=data.get("luminance", 0),
            slipperiness=data.get("slipperiness", 0.6),
            no_collision=data.get("no_collision", False),
            transparent=data.get("transparent", False),
            drops=drops,
            has_block_item=data.get("has_block_item", True),
            tags=data.get("tags", []),
            block_entity=BlockEntity.from_dict(data["block_entity"]) if data.get("block_entity") else None,
            sides=data.get("sides", {}),
        )

    def __repr__(self) -> str:
        return f"Block({self.block_id!r}, material={self.material.value})"
