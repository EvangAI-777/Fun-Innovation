"""How things look in the game beyond their pictures: other looks for blocks, the colors of the world, and shaders."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields

SIDES = ("up", "down", "north", "south", "west", "east")
# Names for several sides at once
SIDE_GROUPS = {
    "all": SIDES, "top": ("up",), "bottom": ("down",), "ends": ("up", "down"), "around": ("north", "south", "west", "east"),
    **{side: (side,) for side in SIDES},
}


def check_sides(sides: dict[str, str], where: str, also: tuple[str, ...] = ()) -> None:
    if unknown := [s for s in sides if s not in (*SIDES, *also)]:
        raise ValueError(f"{where} has no side {unknown[0]!r}. The sides are {', '.join((*SIDES, *also))}")


def parse_look_state(state: str) -> dict[str, str]:
    """``axis=y,lit=true`` as a dict. An empty state fits always."""
    if not state:
        return {}
    pairs = [part.split("=") for part in state.split(",")]
    if any(len(p) != 2 or not all(re.fullmatch(r"[a-z0-9_]+", x) for x in p) for p in pairs) or len({p[0] for p in pairs}) < len(pairs):
        raise ValueError(f"A state looks like axis=y or facing=north,lit=true, got {state!r}")
    return dict(pairs)


@dataclass
class LookVariant:
    """One look of a block. Several with the same state take turns by chance, like the stones in Minecraft's own ground."""

    state: str = ""  # when it counts: "axis=y", "facing=north,lit=true", or empty for always
    model: str = ""  # a model that is there already, such as minecraft:block/gold_block. Empty = a full block made from the sides
    sides: dict[str, str] = field(default_factory=dict)  # the texture of each side, and "all" for the ones that aren't named
    turn_x: int = 0  # quarter turns in degrees: 0, 90, 180 or 270
    turn_y: int = 0
    uvlock: bool = False  # keeps the textures upright while the block turns
    weight: int = 1  # how often this one gets picked, compared to the others

    def __post_init__(self) -> None:
        parse_look_state(self.state)
        check_sides(self.sides, "A block", ("all",))
        for turn in (self.turn_x, self.turn_y):
            if turn not in (0, 90, 180, 270):
                raise ValueError(f"A block turns by 0, 90, 180 or 270 degrees, got {turn}")
        if self.weight < 1:
            raise ValueError(f"The weight is at least 1, got {self.weight}")

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict) -> LookVariant:
        return cls(**data)


@dataclass
class BlockLook:
    """Another look for a block: one of the mod's own, one of Minecraft's, or one of another mod."""

    block_id: str  # "minecraft:stone", or only the name for a block of this mod
    variants: list[LookVariant] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"block_id": self.block_id, "variants": [v.to_dict() for v in self.variants]}

    @classmethod
    def from_dict(cls, data: dict) -> BlockLook:
        return cls(data["block_id"], [LookVariant.from_dict(v) for v in data.get("variants", [])])


@dataclass
class ColorFilter:
    """The colors of the whole world, as a shader. The menus and the inventory keep theirs."""

    saturation: float = 1.0  # 0 = black and white, 2 = very colorful
    contrast: float = 1.0
    brightness: float = 1.0
    tint: str = "#ffffff"  # everything gets seen through a glass of this color
    steps: int = 0  # how many shades each color has left, like in a comic. 0 = all of them

    def __post_init__(self) -> None:
        for name, most in (("saturation", 4), ("contrast", 4), ("brightness", 4), ("steps", 64)):
            if not 0 <= getattr(self, name) <= most:
                raise ValueError(f"The {name} is 0 to {most}, got {getattr(self, name)}")
        if self.steps == 1:
            raise ValueError("One shade is no picture. Use 0 for all of them, or at least 2 steps")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.tint):
            raise ValueError(f"A tint looks like #ffd0a0, got {self.tint!r}")

    @property
    def glass(self) -> tuple[float, float, float]:
        """How much red, green and blue the tint lets through."""
        return tuple(part / 255 for part in bytes.fromhex(self.tint[1:]))

    def shade(self, color: tuple[int, int, int]) -> tuple[int, int, int]:
        """What becomes of a color. The shader does the same steps in the same order."""
        parts = [c / 255 * self.brightness for c in color]
        gray = 0.299 * parts[0] + 0.587 * parts[1] + 0.114 * parts[2]
        parts = [(gray + (c - gray) * self.saturation - 0.5) * self.contrast + 0.5 for c in parts]
        parts = [min(1.0, max(0.0, c)) * k for c, k in zip(parts, self.glass)]
        if self.steps:
            parts = [int(c * (self.steps - 1) + 0.5) / (self.steps - 1) for c in parts]
        return tuple(round(c * 255) for c in parts)

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict) -> ColorFilter:
        return cls(**data)


@dataclass
class Shader:
    """A shader file of your own, or one in place of Minecraft's."""

    shader_id: str  # its place in the shaders folder: "core/rendertype_solid.fsh". With a namespace in front it isn't Minecraft's folder
    code: str = ""

    def __post_init__(self) -> None:
        if not re.fullmatch(r"([a-z0-9_.-]+:)?[a-z0-9_.-]+(/[a-z0-9_.-]+)*\.(vsh|fsh|glsl|json)", self.shader_id) or ".." in self.shader_id:
            raise ValueError(f"A shader is a file such as core/rendertype_solid.fsh, ending in .vsh, .fsh, .glsl or .json. Got {self.shader_id!r}")

    @property
    def place(self) -> tuple[str, str]:
        """The namespace, and the path in its shaders folder."""
        namespace, _, path = self.shader_id.rpartition(":")
        return namespace or "minecraft", path

    def to_dict(self) -> dict:
        return {"shader_id": self.shader_id, "code": self.code}

    @classmethod
    def from_dict(cls, data: dict) -> Shader:
        return cls(data["shader_id"], data.get("code", ""))
