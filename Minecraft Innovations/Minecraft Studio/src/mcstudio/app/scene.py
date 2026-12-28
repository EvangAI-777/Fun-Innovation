"""Turns villages, mobs and particles into flat shapes to draw, seen from above at an angle.

Everything is made of boxes. ``draw`` leaves out the sides nobody can see, and puts what is left in the order to paint it.
"""

from __future__ import annotations

import colorsys
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from mcstudio.model.entity import AIGoalType, EntityBase, EntityType
from mcstudio.model.project import ModProject
from mcstudio.model.structure import StructurePiece, parse_state
from mcstudio.visual import EditSession, StructureEditor, TerrainPreview

Place = tuple[int, int, int]
Point = tuple[float, float]
_WIDE = 3**0.5 / 2  # how far one block goes sideways, when it goes 1 up

_COLORS = {
    "grass_block": 0x6EA84E, "dirt": 0x7E5A3A, "coarse_dirt": 0x75543A, "dirt_path": 0xA98B4F, "stone": 0x808080, "deepslate": 0x4C4C52,
    "stone_bricks": 0x8A8A88, "mossy_stone_bricks": 0x6F8258, "cobblestone": 0x7A7A7A, "bricks": 0x96604F, "sand": 0xDBD0A0,
    "gravel": 0x857F7C, "water": 0x3F64D8, "lava": 0xE8641A, "glass": 0xC4E4EC, "gold_block": 0xF7D23E, "iron_block": 0xDADADA,
    "diamond_block": 0x62E5DC, "emerald_block": 0x2ECC58, "obsidian": 0x1B1429, "bedrock": 0x4A4A4A, "chest": 0xA8701F, "furnace": 0x5E5E5E,
    "crafter": 0x7C6B66, "rail": 0x8F7B5E, "powered_rail": 0xC79A2C, "snow_block": 0xF2F8F8, "ice": 0x8FB4F5, "netherrack": 0x6B2E2D,
    "clay": 0xA0A6B2, "bookshelf": 0x9A7A48, "tnt": 0xD8401F, "torch": 0xFFD75E, "lantern": 0xE8A13C, "moss_block": 0x5A6E2C,
}
_FAMILIES = {  # what many names have in common, the longer ones first
    "stripped_oak": 0xB1905A, "stripped_spruce": 0x745A34, "dark_oak": 0x4A3118, "spruce": 0x6F5130, "birch": 0xC6B77E, "jungle": 0xA2734F,
    "acacia": 0xAB5B32, "cherry": 0xE2B1AB, "mangrove": 0x773430, "crimson": 0x6A3149, "warped": 0x2C6F6A, "bamboo": 0xC3AD51, "oak": 0xA38551,
    "leaves": 0x4E8A33, "sandstone": 0xD9CC98, "deepslate": 0x4C4C52, "blackstone": 0x2B262D, "quartz": 0xECE6DF, "copper": 0xC06C50,
    "prismarine": 0x63A396, "terracotta": 0x98604A, "stone": 0x808080, "purpur": 0xAA7EAA, "nether_brick": 0x2D171B, "gold": 0xF7D23E,
}
_LOW = {"rail": 0.1, "powered_rail": 0.1, "detector_rail": 0.1, "activator_rail": 0.1, "dirt_path": 0.94, "chest": 0.88, "carpet": 0.08}
_THIN = ("sign", "torch", "lantern", "fence", "fence_gate", "wall", "chain", "bars")


@dataclass(frozen=True)
class Box:
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    color: int

    def turned(self, turns: int) -> Box:
        """Turned around the middle of the world, a quarter at a time."""
        (x1, y1, z1), (x2, y2, z2) = self.low, self.high
        for _ in range(turns % 4):
            x1, z1, x2, z2 = -z2, x1, -z1, x2
        return Box((x1, y1, z1), (x2, y2, z2), self.color)

    def moved(self, x: float, y: float, z: float) -> Box:
        by = (x, y, z)
        return Box(tuple(a + b for a, b in zip(self.low, by)), tuple(a + b for a, b in zip(self.high, by)), self.color)


@dataclass(frozen=True)
class Shape:
    """A flat shape to fill, in blocks: x goes right and y goes down, like on a screen."""
    points: tuple[Point, ...]
    color: int


def project_point(x: float, y: float, z: float) -> Point:
    return (x - z) * _WIDE, (x + z) / 2 - y


def shade(color: int, light: float) -> int:
    return sum(min(255, round((color >> s & 255) * light)) << s for s in (16, 8, 0))


def color_of(name: str) -> int:
    """A color for anything with a name. What we don't know gets one of its own, always the same."""
    short = parse_state(name)[0].rpartition(":")[2]
    if short in _COLORS:
        return _COLORS[short]
    if found := next((color for part, color in _FAMILIES.items() if part in short), None):
        return found
    number = zlib.crc32(short.encode())
    red, green, blue = colorsys.hls_to_rgb(number % 360 / 360, 0.5, 0.35 + number // 360 % 30 / 100)
    return round(red * 255) << 16 | round(green * 255) << 8 | round(blue * 255)


def _faces(box: Box, sides: Iterable[str] = ("top", "east", "south")) -> list[Shape]:
    (x1, y1, z1), (x2, y2, z2) = box.low, box.high
    corners = {
        "top": ((x1, y2, z1), (x2, y2, z1), (x2, y2, z2), (x1, y2, z2)),
        "east": ((x2, y1, z1), (x2, y2, z1), (x2, y2, z2), (x2, y1, z2)),
        "south": ((x1, y1, z2), (x1, y2, z2), (x2, y2, z2), (x2, y1, z2)),
    }
    light = {"top": 1.08, "east": 0.66, "south": 0.84}
    return [Shape(tuple(project_point(*p) for p in corners[side]), shade(box.color, light[side])) for side in sides]


def draw(boxes: Iterable[Box]) -> list[Shape]:
    """A few loose boxes, such as a mob, from back to front."""
    def far(box: Box) -> float:
        return sum(box.low) + sum(box.high)
    return [face for box in sorted(boxes, key=far) for face in _faces(box)]


# --- Blocks ---


def _box_of(place: Place, state: str) -> tuple[Box, bool]:
    """The box for a block, and whether it fills its whole place."""
    name = parse_state(state)[0].rpartition(":")[2]
    x, y, z = place
    color = color_of(state)
    if any(name == thin or name.endswith("_" + thin) for thin in _THIN):
        return Box((x + 0.35, y, z + 0.35), (x + 0.65, y + 0.9, z + 0.65), color), False
    high = 0.5 if name.endswith("_slab") else _LOW.get("carpet" if name.endswith("_carpet") else name, 1)
    return Box((x, y, z), (x + 1, y + high, z + 1), color), high == 1


def _is_air(state: str) -> bool:
    return parse_state(state)[0].rpartition(":")[2] in ("air", "cave_air", "void_air", "structure_void")


def draw_blocks(blocks: Mapping[Place, str], turns: int = 0) -> list[Shape]:
    """Many blocks, without the ones that are hidden behind others."""
    boxes: dict[Place, Box] = {}
    full: set[Place] = set()
    for place, state in blocks.items():
        if _is_air(state):
            continue
        x, y, z = place
        for _ in range(turns % 4):
            x, z = -z, x
        boxes[x, y, z], whole = _box_of((x, y, z), state)
        if whole:
            full.add((x, y, z))
    front = max((x for x, _, _ in boxes), default=0)
    shapes = []
    for (x, y, z), box in sorted(boxes.items(), key=lambda b: (sum(b[0]), b[0])):
        # From this angle, a block hides exactly the ones on the line behind it
        if any((x + i, y + i, z + i) in full for i in range(1, front - x + 1)):
            continue
        sides = [side for side, by in (("top", (x, y + 1, z)), ("east", (x + 1, y, z)), ("south", (x, y, z + 1))) if by not in full]
        shapes += _faces(box, sides)
    return shapes


def village(project: ModProject, structure_id: str, seed: int = 0, margin: int = 4) -> dict[Place, str]:
    """A structure as a world with this seed gets it, on the piece of land it stands on."""
    editor = StructureEditor(EditSession(project))
    blocks = dict(editor.preview(structure_id, seed).blocks)
    if not blocks:
        return {}
    xs, ys, zs = zip(*blocks)
    west, east, north, south = min(xs) - margin, max(xs) + margin, min(zs) - margin, max(zs) + margin
    if project.terrain:
        land = TerrainPreview(project.terrain, project.mod_id, seed)
        height = _heights(lambda x, z: land.surface(x, z), west, east, north, south)
    else:
        height = {(x, z): 64 for x in range(west, east + 1) for z in range(north, south + 1)}
    # Paths lie on the land, so there we know exactly how high it is
    for (x, y, z), state in blocks.items():
        if parse_state(state)[0] in ("minecraft:dirt_path", "dirt_path"):
            height[x, z] = y + 1
    bottom = min(ys) - 5  # deeper valleys than that end in a flat floor
    for (x, z), top in height.items():
        top = max(top, bottom + 2)
        for y in range(bottom, top):
            blocks.setdefault((x, y, z), "grass_block" if y == top - 1 else "dirt" if y >= top - 4 else "stone")
    return blocks


def _heights(measure, west: int, east: int, north: int, south: int, step: int = 4) -> dict[tuple[int, int], int]:
    """How high the land is everywhere, measured at every fourth spot and filled in between."""
    xs = range(west, east + step, step)
    zs = range(north, south + step, step)
    known = {(x, z): measure(x, z) or 0 for x in xs for z in zs}
    heights = {}
    for x in range(west, east + 1):
        for z in range(north, south + 1):
            x0, z0 = west + (x - west) // step * step, north + (z - north) // step * step
            across, down = (x - x0) / step, (z - z0) / step
            corner = lambda i, j: known.get((x0 + i * step, z0 + j * step), known[x0, z0])
            heights[x, z] = round(
                (corner(0, 0) * (1 - across) + corner(1, 0) * across) * (1 - down) + (corner(0, 1) * (1 - across) + corner(1, 1) * across) * down)
    return heights


def piece_blocks(piece: StructurePiece) -> dict[Place, str]:
    return {tuple(map(int, place.split())): state for place, state in piece.blocks.items()}


# --- Mobs ---


def _animal(color: int, collar: bool) -> list[Box]:
    """Four legs, a head and a tail, looking south. About as big as a wolf."""
    dark, light = shade(color, 0.75), shade(color, 1.25)
    boxes = [Box((x, 0, z), (x + 0.12, 0.35, z + 0.12), dark) for x in (0, 0.26) for z in (0, 0.55)]
    boxes += [
        Box((0, 0.35, 0), (0.38, 0.7, 0.67), color),
        Box((0.13, 0.55, -0.35), (0.25, 0.67, 0), dark),
        Box((0.02, 0.5, 0.67), (0.36, 0.88, 0.95), color),
        Box((0.1, 0.52, 0.95), (0.28, 0.68, 1.12), light),
        Box((0.15, 0.62, 1.12), (0.23, 0.69, 1.14), 0x151515),
        Box((0.03, 0.88, 0.75), (0.12, 1.02, 0.82), dark), Box((0.26, 0.88, 0.75), (0.35, 1.02, 0.82), dark),
        Box((0.05, 0.72, 0.95), (0.11, 0.79, 0.96), 0x151515), Box((0.27, 0.72, 0.95), (0.33, 0.79, 0.96), 0x151515),
    ]
    if collar:
        boxes.append(Box((0, 0.48, 0.66), (0.39, 0.55, 0.72), 0xD02020))
    return boxes


def _standing(color: int) -> list[Box]:
    """Two legs and two arms, looking south."""
    dark = shade(color, 0.7)
    return [
        Box((0.12, 0, 0.12), (0.28, 0.6, 0.3), dark), Box((0.32, 0, 0.12), (0.48, 0.6, 0.3), dark),
        Box((0.1, 0.6, 0.1), (0.5, 1.2, 0.32), color),
        Box((-0.04, 0.95, 0.12), (0.1, 1.1, 0.7), dark), Box((0.5, 0.95, 0.12), (0.64, 1.1, 0.7), dark),
        Box((0.1, 1.2, 0.02), (0.5, 1.6, 0.42), shade(color, 1.15)),
        Box((0.16, 1.4, 0.42), (0.25, 1.46, 0.43), 0xE02020), Box((0.35, 1.4, 0.42), (0.44, 1.46, 0.43), 0xE02020),
    ]


def _fish(color: int) -> list[Box]:
    return [
        Box((0.1, 0.2, 0), (0.3, 0.5, 0.7), color), Box((0.18, 0.15, -0.3), (0.22, 0.55, 0), shade(color, 0.75)),
        Box((0.18, 0.5, 0.2), (0.22, 0.65, 0.45), shade(color, 0.75)), Box((0.3, 0.36, 0.55), (0.31, 0.42, 0.62), 0x151515),
    ]


CHICKEN = [
    Box((0.08, 0, 0.12), (0.12, 0.2, 0.16), 0xE0A030), Box((0.22, 0, 0.12), (0.26, 0.2, 0.16), 0xE0A030),
    Box((0, 0.2, 0), (0.34, 0.48, 0.36), 0xF4F4F4), Box((0.08, 0.42, 0.34), (0.26, 0.72, 0.5), 0xFFFFFF),
    Box((0.11, 0.54, 0.5), (0.23, 0.61, 0.6), 0xE0A030), Box((0.14, 0.44, 0.5), (0.2, 0.54, 0.54), 0xD02020),
    Box((0.08, 0.62, 0.5), (0.12, 0.66, 0.505), 0x151515), Box((0.22, 0.62, 0.5), (0.26, 0.66, 0.505), 0x151515),
]


def mob(entity: EntityType) -> list[Box]:
    """A stand-in for a mob: the right kind of body in the right size, and a color of its own."""
    color = color_of(entity.entity_id)
    if entity.base_class in (EntityBase.ANIMAL, EntityBase.TAMABLE_ANIMAL):
        body = _animal(color, entity.base_class == EntityBase.TAMABLE_ANIMAL)
    elif entity.base_class == EntityBase.WATER_ANIMAL:
        body = _fish(color)
    else:
        body = _standing(color)
    size = entity.height / max(b.high[1] for b in body)
    return [Box(tuple(v * size for v in b.low), tuple(v * size for v in b.high), b.color) for b in body]


def hunts_chickens(entity: EntityType) -> bool:
    return any(
        g.goal_type == AIGoalType.NEAREST_ATTACKABLE_TARGET and str(g.params.get("target")).rpartition(":")[2] == "chicken"
        for g in entity.goals
    )


def meadow(entity: EntityType) -> list[Shape]:
    """A mob on a bit of grass. If it hunts chickens, there is one, and it hasn't noticed anything."""
    chicken = hunts_chickens(entity)
    long, wide = (3 if chicken else 2), 2
    size = max(1.0, entity.height, entity.width)
    ground = [Box((x * size, -0.3, z * size), ((x + 1) * size, 0, (z + 1) * size), 0x6EA84E if (x + z) % 2 else 0x679F49)
              for x in range(wide) for z in range(long)]
    body = mob(entity)
    middle = [(min(b.low[i] for b in body) + max(b.high[i] for b in body)) / 2 for i in (0, 2)]
    boxes = [b.moved(wide * size / 2 - middle[0], 0, size - middle[1]) for b in body]
    shapes = draw(ground) + draw(boxes)
    if chicken:
        shapes += draw([b.moved(wide * size / 2 - 0.17, 0, 2.25 * size) for b in CHICKEN])
    return shapes


def star_mob(project: ModProject) -> EntityType | None:
    """The mob to show first: one with a chicken to look at, if there is one."""
    return max(project.entities, key=lambda e: (hunts_chickens(e), len(e.goals)), default=None)
