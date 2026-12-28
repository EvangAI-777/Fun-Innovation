"""Scrubbing through seeds: what the mod's own dimension looks like in one world after the other, before anybody makes one.

::

    seeds = SeedScrubber(session)
    world = seeds.world("gargamel")               # a number, or any text, like in the game's own menu
    world.biome_map(0, 0)                         # which biome is where
    border = world.next_border(0, 0)              # the nearest place where one biome ends and another begins
    border.command                                # takes you there: /execute in ... run tp ...
    seeds.find("crystal_caves", within=200)       # the first seed that has one near the spawn

It works out Minecraft's own climate noise, so the map is the real one: the tests compare it with a real server's.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from mcstudio.model.project import ModProject
from mcstudio.validate import vanilla_noises

from .noise import GameNoise
from .session import EditSession
from .terrain import TerrainPreview

# The climate values that come from a noise, and the name of that noise
_NOISES = {"temperature": "temperature", "humidity": "vegetation", "continentalness": "continentalness", "erosion": "erosion", "weirdness": "ridge"}
_FAR = 30_000_000


def seed_number(seed: int | str) -> int:
    """The seed the game makes out of what somebody types: a number stays one, and any other text becomes one."""
    if isinstance(seed, str):
        text = seed.strip()
        try:
            seed = int(text)
            if not -(2**63) <= seed < 2**63:
                raise ValueError
        except ValueError:
            number = 0  # what Java makes of a text
            for i in range(0, len(data := text.encode("utf-16-be")), 2):
                number = number * 31 + int.from_bytes(data[i:i + 2], "big") & 0xFFFFFFFF
            seed = number - 2**32 if number >= 2**31 else number
    if type(seed) is not int or not -(2**63) <= seed < 2**63:
        raise ValueError(f"A seed is a whole number of up to 64 bits, or text, got {seed!r}")
    return seed


@dataclass(frozen=True)
class Border:
    """A place where one biome turns into another. ``x`` and ``z`` are just before it."""
    x: int
    z: int
    here: str
    there: str
    command: str


class SeedScrubber:
    """The worlds that a project's own dimension can become."""

    def __init__(self, session: EditSession) -> None:
        self.session = session

    def world(self, seed: int | str) -> WorldPreview:
        """One world. Take a new one after a change."""
        return WorldPreview(self.session.project, seed_number(seed))

    def worlds(self, first: int = 0, step: int = 1) -> Iterator[WorldPreview]:
        """One world after the other, for as long as somebody keeps scrubbing."""
        seed = first
        while True:
            yield self.world(seed)
            seed += step

    def find(self, biome: str, within: int = 256, first: int = 0, tries: int = 200) -> WorldPreview | None:
        """The first seed with this biome at most ``within`` blocks from the middle of the world. None if there isn't one in ``tries``."""
        if biome not in {b.biome_id for b in self.session.project.biomes}:
            raise ValueError(f"The project has no biome {biome!r}")
        for seed in range(first, first + tries):
            world = self.world(seed)
            if world.nearest(biome, within=within):
                return world
        return None


class WorldPreview:
    """The mod's dimension in one world."""

    def __init__(self, project: ModProject, seed: int = 0) -> None:
        from mcstudio.codegen.worldgen import _climate_points

        if not project.biomes:
            raise ValueError("The project has no biomes yet, so it has no dimension of its own")
        self.seed, self.mod_id = seed, project.mod_id
        self._terrain = project.terrain
        # The game compares whole numbers: ten-thousandths
        self._points = [(b.biome_id, {name: _whole(v) for name, v in point.items()}) for b, point in zip(project.biomes, _climate_points(project.biomes))]
        # What is the same for every biome can't tell them apart, so there is no need to work it out
        differs = {name for name in self._points[0][1] if len({p[name] for _, p in self._points}) > 1}
        self._used = [name for name in _NOISES if name in differs]
        self.exact = "depth" not in differs  # depth depends on the land of the Overworld. Here it counts as 0, like on the ground
        self._seen: dict[tuple[int, int], str] = {}

    @cached_property
    def _shift(self) -> GameNoise:
        return GameNoise(self.seed, "minecraft:offset", *vanilla_noises()["offset"])

    @cached_property
    def _noises(self) -> dict[str, GameNoise]:
        return {name: GameNoise(self.seed, f"minecraft:{_NOISES[name]}", *vanilla_noises()[_NOISES[name]]) for name in self._used}

    @cached_property
    def terrain(self) -> TerrainPreview | None:
        """The land, when the mod has its own. None means it's the Overworld's."""
        return TerrainPreview(self._terrain, self.mod_id, self.seed) if self._terrain else None

    def climate(self, x: int, z: int) -> dict[str, float]:
        """The climate values that matter for this mod's biomes, at one spot."""
        x, z = x // 4, z // 4  # the game chooses a biome for every 4 blocks
        # Not all borders are where the noise says: another noise pushes them around a little
        across, down = x + self._shift.at(x, 0, z) * 4, z + self._shift.at(z, x, 0) * 4
        return {name: noise.at(across, 0, down) for name, noise in self._noises.items()}

    def biome_at(self, x: int, z: int) -> str:
        spot = x // 4, z // 4
        if spot not in self._seen:
            here = {name: _whole(v) for name, v in self.climate(x, z).items()}
            self._seen[spot] = min(self._points, key=lambda p: sum((p[1][name] - here.get(name, 0)) ** 2 for name in p[1]))[0]
        return self._seen[spot]

    def biome_map(self, x: int = 0, z: int = 0, size: int = 32, step: int = 16) -> list[list[str]]:
        """The biomes around a spot, ``size`` by ``size`` of them and ``step`` blocks apart. North is up."""
        if size < 1 or step < 1:
            raise ValueError("The map needs a size and a step of at least 1")
        side = [(i - size // 2) * step for i in range(size)]
        return [[self.biome_at(x + dx, z + dz) for dx in side] for dz in side]

    def shares(self, x: int = 0, z: int = 0, size: int = 32, step: int = 16) -> dict[str, float]:
        """How much of that map each biome gets, from 0 to 1. The largest first, and the ones that aren't there last."""
        found = dict.fromkeys((name for name, _ in self._points), 0)
        for row in self.biome_map(x, z, size, step):
            for name in row:
                found[name] += 1 / size**2
        return dict(sorted(found.items(), key=lambda kv: -kv[1]))

    def nearest(self, biome: str, x: int = 0, z: int = 0, within: int = 256, step: int = 16) -> tuple[int, int] | None:
        """The closest spot with this biome, looking every ``step`` blocks."""
        for spot in _rings(x, z, within, step):
            if self.biome_at(*spot) == biome:
                return spot
        return None

    def borders(self, x: int = 0, z: int = 0, within: int = 8192) -> Iterator[Border]:
        """The places where the biome changes, the near ones first. Skips a border that was already there a few steps before.

        It looks closely around the start, and only every 64 blocks farther out.
        """
        seen: list[Border] = []
        for step, reach in ((16, min(within, 512)), (64, within)):
            for spot in _rings(x, z, reach, step):
                if step > 16 and max(abs(spot[0] - x), abs(spot[1] - z)) < 512:
                    continue
                here = self.biome_at(*spot)
                for next_to in ((spot[0] + step, spot[1]), (spot[0], spot[1] + step)):
                    if self.biome_at(*next_to) == here:
                        continue
                    found = self._border(spot, next_to)
                    if not any({b.here, b.there} == {found.here, found.there} and abs(b.x - found.x) + abs(b.z - found.z) < 256 for b in seen):
                        seen.append(found)
                        yield found

    def next_border(self, x: int = 0, z: int = 0, within: int = 8192) -> Border | None:
        """The closest place where one biome turns into another."""
        return next(self.borders(x, z, within), None)

    def _border(self, start: tuple[int, int], end: tuple[int, int]) -> Border:
        """Halve the way between two biomes until the change is right here."""
        here = self.biome_at(*start)
        while max(abs(end[0] - start[0]), abs(end[1] - start[1])) > 4:
            middle = tuple((a + b) // 2 // 4 * 4 for a, b in zip(start, end))
            if middle in (start, end):
                break
            if self.biome_at(*middle) == here:
                start = middle
            else:
                end = middle
        return Border(*start, here, self.biome_at(*end), self.teleport(*start))

    def teleport(self, x: int, z: int) -> str:
        """The command that takes a player to a spot, on top of the land where the mod has its own.

        With the Overworld's land it goes to a height of 200, so be in creative or spectator mode.
        """
        top = self.terrain.surface(x, z) if self.terrain else None
        if top is None:
            return f"/execute in {self.mod_id}:{self.mod_id} run tp @s {x} 200 {z}"
        sea = self._terrain.sea_level if self._terrain.fluid != "minecraft:air" else top
        return f"/execute in {self.mod_id}:{self.mod_id} run tp @s {x} {max(top + 1, sea)} {z}"


def _whole(value: float) -> int:
    return int(value * 10000)


def _rings(x: int, z: int, within: int, step: int) -> Iterator[tuple[int, int]]:
    """Spots around a middle, the near ones first."""
    x, z = x // 4 * 4, z // 4 * 4
    yield x, z
    for ring in range(1, within // step + 1):
        side = [i * step for i in range(-ring, ring + 1)]
        edge = {(d, s * ring * step) for d in side for s in (1, -1)} | {(s * ring * step, d) for d in side for s in (1, -1)}
        for dx, dz in sorted(edge, key=lambda p: (p[0] ** 2 + p[1] ** 2, p)):
            if abs(x + dx) < _FAR and abs(z + dz) < _FAR:
                yield x + dx, z + dz
