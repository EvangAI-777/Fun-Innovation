"""Puts a structure together the way Minecraft does, with the same random numbers, so a preview shows what a seed gets."""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.structure import salt
from mcstudio.model.structure import (
    DIRECTIONS, OPPOSITE, Jigsaw, PoolEntry, ProcessorKind, Structure, StructurePiece, parse_state, spot,
)

Place = tuple[int, int, int]
_SIDES = ("north", "east", "south", "west")


class _Random:
    """Java's own random numbers, which structures still use."""

    def __init__(self, seed: int = 0) -> None:
        self.seed(seed)

    def seed(self, seed: int) -> None:
        self.state = (seed ^ 0x5DEECE66D) & (2**48 - 1)

    def next(self, bits: int) -> int:
        self.state = (self.state * 0x5DEECE66D + 0xB) & (2**48 - 1)
        return self.state >> (48 - bits)

    def next_int(self, bound: int) -> int:
        if bound & (bound - 1) == 0:
            return bound * self.next(31) >> 31
        while True:
            value = self.next(31)
            if value - value % bound + bound - 1 < 2**31:
                return value % bound

    def next_long(self) -> int:
        high, low = self.next(32), self.next(32)
        return _signed((high << 32) + _signed(low, 32), 64)

    def next_float(self) -> float:
        return self.next(24) * 2.0**-24

    def shuffled(self, things: list) -> list:
        things = list(things)
        for i in range(len(things), 1, -1):
            j = self.next_int(i)
            things[i - 1], things[j] = things[j], things[i - 1]
        return things


def _signed(value: int, bits: int) -> int:
    value &= 2**bits - 1
    return value - 2**bits if value >= 2 ** (bits - 1) else value


def _spot_random(x: int, y: int, z: int) -> _Random:
    """What decides the fate of the block at one place in the world."""
    mixed = _signed(_signed(x * 3129871, 32) ^ z * 116129781 ^ y, 64)
    return _Random(_signed(mixed * mixed * 42317861 + mixed * 11, 64) >> 16)


def turn(place: Place, turns: int) -> Place:
    """Turn a place clockwise around 0 0, by so many quarters."""
    x, y, z = place
    return [(x, y, z), (-z, y, x), (-x, y, -z), (z, y, -x)][turns]


# Stairs have a shape as well, but theirs doesn't change
_RAILS = ("north_south", "east_west", *(f"ascending_{s}" for s in _SIDES), "south_east", "south_west", "north_west", "north_east")


def turn_side(side: str, turns: int) -> str:
    return _SIDES[(_SIDES.index(side) + turns) % 4] if side in _SIDES else side


def turn_state(state: str, turns: int) -> str:
    """Turn a block along with its piece."""
    block, properties = parse_state(state)
    if not turns or not properties:
        return state
    turned = {}
    for name, value in properties.items():
        if name == "facing":
            value = turn_side(value, turns)
        elif name == "axis" and turns % 2:
            value = {"x": "z", "z": "x"}.get(value, value)
        elif name == "rotation" and value.isdigit():
            value = str((int(value) + 4 * turns) % 16)
        elif name == "orientation":
            value = "_".join(turn_side(side, turns) for side in value.split("_"))
        elif name == "shape" and value in _RAILS:
            sides = {turn_side(side, turns) for side in value.split("_")}
            value = next(rail for rail in _RAILS if set(rail.split("_")) == sides)
        turned[turn_side(name, turns)] = value
    return f"{block}[{','.join(f'{name}={turned[name]}' for name in sorted(turned))}]"


@dataclass(frozen=True)
class Box:
    low: Place
    high: Place

    @classmethod
    def of(cls, size: Place, at: Place, turns: int) -> Box:
        far = turn((size[0] - 1, size[1] - 1, size[2] - 1), turns)
        corners = [(p, f + p) for p, f in zip(at, far)]
        return cls(tuple(map(min, corners)), tuple(map(max, corners)))

    def moved(self, up: int) -> Box:
        return Box((self.low[0], self.low[1] + up, self.low[2]), (self.high[0], self.high[1] + up, self.high[2]))

    def holds(self, place: Place) -> bool:
        return all(a <= p <= b for a, p, b in zip(self.low, place, self.high))

    def touches(self, other: Box) -> bool:
        return all(a <= d and c <= b for a, b, c, d in zip(self.low, self.high, other.low, other.high))


@dataclass
class _Room:
    """Where pieces may still go: inside one box, and outside all others."""
    inside: Box
    taken: list[Box] = field(default_factory=list)

    def fits(self, box: Box) -> bool:
        return self.inside.holds(box.low) and self.inside.holds(box.high) and not any(box.touches(t) for t in self.taken)


@dataclass(frozen=True)
class PlacedPiece:
    """A piece where it ended up. ``turns`` counts quarters clockwise."""
    entry: PoolEntry
    piece: StructurePiece
    at: Place
    turns: int
    box: Box

    @property
    def piece_id(self) -> str:
        return self.piece.piece_id


@dataclass(frozen=True)
class _Connector:
    place: Place
    facing: str
    top: str
    jigsaw: Jigsaw


class Assembler:
    """Builds the structures of a project for one seed. ``ground`` gives the first free height above the land."""

    def __init__(self, project, seed: int, ground: Callable[[int, int], int]) -> None:
        self.project, self.seed, self.ground = project, _signed(seed, 64), ground
        self.pieces = {self._name(p.piece_id): p for p in project.structure_pieces}
        self.pools = {self._name(p.pool_id): p for p in project.structure_pools}
        self.lists = {self._name(p.list_id): p for p in project.processor_lists}

    def _name(self, name: str) -> str:
        return name.removeprefix(f"{self.project.mod_id}:")

    # --- Where ---

    def chunk_in(self, structure: Structure, square_x: int, square_z: int) -> tuple[int, int]:
        """The chunk of the structure in one square of ``spacing`` by ``spacing`` chunks."""
        random = _Random(_signed(
            square_x * 341873128712 + square_z * 132897987541 + self.seed + salt(self.project.mod_id, structure), 64))
        room = structure.spacing - structure.separation
        x = square_x * structure.spacing + random.next_int(room)
        return x, square_z * structure.spacing + random.next_int(room)

    # --- What ---

    def build(self, structure: Structure, chunk_x: int, chunk_z: int) -> list[PlacedPiece]:
        random = _Random(self.seed)
        a, b = random.next_long(), random.next_long()
        random.seed(_signed(chunk_x * a, 64) ^ _signed(chunk_z * b, 64) ^ self.seed)
        turns = random.next_int(4)
        choices = self._choices(structure.start_pool)
        entry = choices[random.next_int(len(choices))] if choices else PoolEntry()
        if not entry.piece:
            return []
        at = (chunk_x * 16, structure.height, chunk_z * 16)
        piece = self._piece(entry)
        box = Box.of(piece.size, at, turns)
        middle_x, middle_z = (int((box.low[i] + box.high[i]) / 2) for i in (0, 2))
        level = structure.height + (0 if structure.underground else self.ground(middle_x, middle_z))
        # The lowest layer goes into the ground, as its floor
        up = level - box.low[1] - 1
        first = PlacedPiece(entry, piece, (at[0], at[1] + up, at[2]), turns, box.moved(up))
        placed = [first]
        if structure.steps <= 0:
            return placed
        reach = structure.max_distance
        low, high = level - reach, level + reach
        if McVersion(self.project.mc_version).at_least("1.20.5"):
            low, high = max(low, -64), min(high, 319)
        room = _Room(Box((middle_x - reach, low, middle_z - reach), (middle_x + reach, high, middle_z + reach)), [first.box])
        waiting = deque([(first, room, 0)])
        while waiting:
            self._connect(*waiting.popleft(), structure.steps, random, placed, waiting)
        return placed

    def _connect(self, parent: PlacedPiece, outside: _Room, depth: int, steps: int, random: _Random, placed: list, waiting: deque) -> None:
        inside: _Room | None = None
        for connector in self._connectors(parent.piece, parent.at, parent.turns, random):
            step = DIRECTIONS[connector.facing]
            goal = tuple(p + s for p, s in zip(connector.place, step))
            pool = self.pools.get(self._name(connector.jigsaw.pool))
            if pool is None or not pool.entries:
                # Minecraft's own empty pool still goes on to draw from its fallback, which is empty as well
                continue
            fallback = self.pools.get(self._name(pool.fallback))
            if fallback is None and pool.fallback not in ("minecraft:empty", "empty"):
                continue
            if parent.box.holds(goal):
                inside = inside or _Room(parent.box)
                room = inside
            else:
                room = outside
            choices = random.shuffled(self._choices(connector.jigsaw.pool)) if depth != steps else []
            choices += random.shuffled(self._choices(pool.fallback))
            if new := self._fit(parent, connector, goal, room, choices, random):
                room.taken.append(new.box)
                placed.append(new)
                if depth + 1 <= steps:
                    waiting.append((new, room, depth + 1))

    def _fit(self, parent: PlacedPiece, connector: _Connector, goal: Place, room: _Room, choices: list, random: _Random) -> PlacedPiece | None:
        for entry in choices:
            if not entry.piece:
                return None
            piece = self._piece(entry)
            for turns in random.shuffled([0, 1, 2, 3]):
                for other in self._connectors(piece, (0, 0, 0), turns, random):
                    if not _attach(connector, other):
                        continue
                    x, y, z = (g - p for g, p in zip(goal, other.place))
                    if parent.entry.follow_ground or entry.follow_ground:
                        y = self.ground(connector.place[0], connector.place[2]) - other.place[1]
                    box = Box.of(piece.size, (x, y, z), turns)
                    if room.fits(box):
                        return PlacedPiece(entry, piece, (x, y, z), turns, box)
        return None

    def _choices(self, pool_id: str) -> list[PoolEntry]:
        pool = self.pools.get(self._name(pool_id))
        return [e for e in pool.entries for _ in range(e.weight)] if pool else []

    def _piece(self, entry: PoolEntry) -> StructurePiece:
        piece = self.pieces.get(self._name(entry.piece))
        if piece is None:
            raise ValueError(f"The preview needs the piece {entry.piece!r}, and the project doesn't have it")
        return piece

    @staticmethod
    def _connectors(piece: StructurePiece, at: Place, turns: int, random: _Random) -> list[_Connector]:
        found = []
        for jigsaw in sorted(piece.jigsaws, key=lambda j: (j.y, j.x, j.z)):
            x, y, z = turn((jigsaw.x, jigsaw.y, jigsaw.z), turns)
            top = turn_side(jigsaw.top, turns) if jigsaw.facing in ("up", "down") else "up"
            found.append(_Connector((x + at[0], y + at[1], z + at[2]), turn_side(jigsaw.facing, turns), top, jigsaw))
        return random.shuffled(found)

    # --- Blocks ---

    def blocks(self, placed: list[PlacedPiece]) -> dict[Place, str]:
        """Every block of the finished structure, after decay and the like. Later pieces go over earlier ones."""
        world: dict[Place, str] = {}
        for piece in placed:
            listed = self.lists.get(self._name(piece.entry.processors))
            blocks = piece.piece.blocks | {spot(j.x, j.y, j.z): j.turns_into for j in piece.piece.jigsaws}
            for place, state in blocks.items():
                inner = tuple(int(n) for n in place.split())
                x, y, z = (a + b for a, b in zip(turn(inner, piece.turns), piece.at))
                state = self._process(state, (x, y, z), listed.processors if listed else [])
                if state is None or parse_state(state)[0].removeprefix("minecraft:") == "structure_void":
                    continue
                if piece.entry.follow_ground:
                    y = self.ground(x, z) - 1 + inner[1]
                world[x, y, z] = turn_state(state, piece.turns)
        return world

    def _process(self, state: str, place: Place, processors: list) -> str | None:
        for processor in processors:
            if processor.kind == ProcessorKind.DECAY:
                if _spot_random(*place).next_float() > _as_float(1 - processor.chance):
                    return None
            elif self._block(parse_state(state)[0]) == self._block(processor.block):
                if _spot_random(*place).next_float() < _as_float(processor.chance):
                    state = processor.into
        return state

    def _block(self, block: str) -> str:
        return self._name(block).removeprefix("minecraft:")


def _attach(one: _Connector, other: _Connector) -> bool:
    return (
        one.facing == OPPOSITE[other.facing]
        and (one.jigsaw.rollable or one.top == other.top)
        and _with_space(one.jigsaw.target) == _with_space(other.jigsaw.name)
    )


def _with_space(name: str) -> str:
    return name if ":" in name else f"minecraft:{name}"


def _as_float(value: float) -> float:
    """Java keeps chances in half the space, which rounds them a little."""
    mantissa, exponent = math.frexp(value)
    return math.ldexp(round(mantissa * 2**24) / 2**24, exponent)
