"""Structures: pieces made of blocks, jigsaws that connect them, and pools to pick the next piece from.

Minecraft builds a structure like a jigsaw puzzle. It starts with a random piece of the start pool. Each jigsaw in it
names a pool, and a piece from that pool goes there if it has a jigsaw that fits and there is room.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

DIRECTIONS = {"north": (0, 0, -1), "east": (1, 0, 0), "south": (0, 0, 1), "west": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east", "up": "down", "down": "up"}


def spot(x: int, y: int, z: int) -> str:
    """How a piece names a place in it."""
    return f"{x} {y} {z}"


def parse_state(state: str) -> tuple[str, dict[str, str]]:
    """Take ``oak_stairs[facing=north,half=top]`` apart into the block and its properties."""
    block, bracket, rest = state.partition("[")
    if not bracket:
        return block, {}
    pairs = [p.split("=") for p in rest.removesuffix("]").split(",")]
    if not rest.endswith("]") or any(len(p) != 2 or not all(p) for p in pairs):
        raise ValueError(f"{state!r} isn't a block. Blocks look like minecraft:oak_stairs[facing=north,half=top]")
    return block, {name.strip(): value.strip() for name, value in pairs}


@dataclass
class Jigsaw:
    """A connector in a piece.

    It wants a piece from ``pool`` that has a jigsaw named ``target``, facing the other way. Once the structure stands,
    the connector itself becomes ``turns_into``. A jigsaw facing up or down points sideways too: that is ``top``. Pieces
    turn to match it, unless ``rollable`` lets them stand any way round.
    """
    x: int
    y: int
    z: int
    facing: str = "north"
    pool: str = "minecraft:empty"
    name: str = "minecraft:empty"
    target: str = "minecraft:empty"
    turns_into: str = "minecraft:air"
    top: str = "north"
    rollable: bool = True

    def __post_init__(self) -> None:
        if self.facing not in DIRECTIONS:
            raise ValueError(f"facing must be one of {', '.join(DIRECTIONS)}, got {self.facing!r}")
        if self.top not in ("north", "east", "south", "west"):
            raise ValueError(f"top must be north, east, south or west, got {self.top!r}")

    @property
    def orientation(self) -> str:
        return f"{self.facing}_{self.top if self.facing in ('up', 'down') else 'up'}"

    def to_dict(self) -> dict:
        return dict(vars(self))

    @classmethod
    def from_dict(cls, data: dict) -> Jigsaw:
        return cls(**data)


@dataclass
class StructurePiece:
    """A box of blocks. Places without a block keep what the world has there; ``air`` clears it.

    ``blocks`` goes from a place like ``"0 1 2"`` to a block like ``oak_stairs[facing=north]``. ``block_data`` holds
    what else is saved in a block, such as ``{"LootTable": "ruby_chest"}`` for a chest. Numbers are ints or doubles there,
    unless they name another kind, as in ``{"Slot": {"$byte": 3}}``.
    """
    piece_id: str
    width: int = 5
    height: int = 5
    depth: int = 5
    blocks: dict[str, str] = field(default_factory=dict)
    block_data: dict[str, dict] = field(default_factory=dict)
    jigsaws: list[Jigsaw] = field(default_factory=list)

    @property
    def size(self) -> tuple[int, int, int]:
        return self.width, self.height, self.depth

    def contains(self, x: int, y: int, z: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height and 0 <= z < self.depth

    def to_dict(self) -> dict:
        return {
            "piece_id": self.piece_id, "width": self.width, "height": self.height, "depth": self.depth,
            "blocks": self.blocks, "block_data": self.block_data, "jigsaws": [j.to_dict() for j in self.jigsaws],
        }

    @classmethod
    def from_dict(cls, data: dict) -> StructurePiece:
        return cls(**{**data, "jigsaws": [Jigsaw.from_dict(j) for j in data.get("jigsaws", [])]})


class ProcessorKind(Enum):
    DECAY = "decay"
    REPLACE = "replace"


@dataclass
class Processor:
    """Something that happens to the blocks of a piece on their way into the world.

    ``decay`` leaves out blocks at random. ``replace`` turns some of ``block`` into ``into``. ``chance`` is how likely
    it is for each block, from 0 to 1.
    """
    kind: ProcessorKind
    chance: float = 0.1
    block: str = ""
    into: str = ""

    def to_dict(self) -> dict:
        return {"kind": self.kind.value, "chance": self.chance, "block": self.block, "into": self.into}

    @classmethod
    def from_dict(cls, data: dict) -> Processor:
        return cls(**{**data, "kind": ProcessorKind(data["kind"])})


@dataclass
class ProcessorList:
    list_id: str
    processors: list[Processor] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"list_id": self.list_id, "processors": [p.to_dict() for p in self.processors]}

    @classmethod
    def from_dict(cls, data: dict) -> ProcessorList:
        return cls(data["list_id"], [Processor.from_dict(p) for p in data.get("processors", [])])


@dataclass
class PoolEntry:
    """A piece that a pool can pick. No ``piece`` means nothing goes there. ``follow_ground`` drapes it over the land."""
    piece: str = ""
    weight: int = 1
    processors: str = ""
    follow_ground: bool = False

    def to_dict(self) -> dict:
        return dict(vars(self))

    @classmethod
    def from_dict(cls, data: dict) -> PoolEntry:
        return cls(**data)


@dataclass
class StructurePool:
    """Pieces to pick from, each by its weight. When none of them fits, ``fallback`` is tried."""
    pool_id: str
    entries: list[PoolEntry] = field(default_factory=list)
    fallback: str = "minecraft:empty"

    def to_dict(self) -> dict:
        return {"pool_id": self.pool_id, "entries": [e.to_dict() for e in self.entries], "fallback": self.fallback}

    @classmethod
    def from_dict(cls, data: dict) -> StructurePool:
        return cls(data["pool_id"], [PoolEntry.from_dict(e) for e in data.get("entries", [])], data.get("fallback", "minecraft:empty"))


TERRAIN_FITS = ("none", "beard_thin", "beard_box", "bury", "encapsulate")


@dataclass
class Structure:
    """What gets built, where and how often.

    ``biomes`` are IDs, or one #tag. Empty means all of the mod's own. ``steps`` is how many pieces it can go from the
    first one. In every square of ``spacing`` by ``spacing`` chunks there is one, at least ``separation`` chunks from
    the next. ``height`` counts from the ground, or is a height in the world when ``underground``. ``terrain`` is how
    the land makes room for it.
    """
    structure_id: str
    start_pool: str
    biomes: list[str] = field(default_factory=list)
    steps: int = 3
    spacing: int = 16
    separation: int = 6
    height: int = 0
    underground: bool = False
    terrain: str = "beard_thin"
    max_distance: int = 80

    def __post_init__(self) -> None:
        if self.terrain not in TERRAIN_FITS:
            raise ValueError(f"terrain must be one of {', '.join(TERRAIN_FITS)}, got {self.terrain!r}")

    def to_dict(self) -> dict:
        return dict(vars(self))

    @classmethod
    def from_dict(cls, data: dict) -> Structure:
        return cls(**data)
