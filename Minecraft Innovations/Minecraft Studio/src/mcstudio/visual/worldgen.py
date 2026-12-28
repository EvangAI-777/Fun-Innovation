"""The world gen editor: biomes as points on a climate chart, and where their features end up.

::

    editor = WorldgenEditor(session)
    editor.create_biome("crystal_caves", temperature=-0.4, humidity=0.3)
    editor.set_climate("crystal_caves", humidity=0.5, drag="point")   # one step for a whole drag
    editor.climate_map("temperature", "humidity")                     # which biome wins where
    editor.climate_conflicts()                                        # biomes that crowd each other out
    editor.add_feature("crystal_caves", "ruby_ore", "ore", "ruby_ore")
    editor.preview("crystal_caves")                                   # where it could go, chunk by chunk

A feature that several biomes share is one feature: changing it changes it everywhere, as in Minecraft.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, fields, replace

from mcstudio.codegen.worldgen import _climate_points, chunk_width, height_choice, unique_features
from mcstudio.model.worldgen import Biome, FeatureType, HeightRangeType, PlacedFeature, PlacementConfig
from mcstudio.validate import _CLIMATE, Problem

from .session import EditSession

CLOSE = 0.1  # biomes nearer to each other than this are hard to tell apart in the world
_SAMPLES = 3000

# What usually works: how big, how many per chunk, how rare, and between which heights
_FEATURE_PRESETS = {
    FeatureType.ORE: (9, PlacementConfig(8, -64, 64, HeightRangeType.TRIANGLE)),
    FeatureType.TREE: (5, PlacementConfig(3)),
    FeatureType.FLOWER: (32, PlacementConfig(1, rarity=8)),
    FeatureType.RANDOM_PATCH: (32, PlacementConfig(1, rarity=4)),
    FeatureType.VEGETATION_PATCH: (4, PlacementConfig(1, rarity=2)),
    FeatureType.LAKE: (1, PlacementConfig(1, rarity=40)),
    FeatureType.SPRING: (1, PlacementConfig(20, -64, 192)),
    FeatureType.GEODE: (9, PlacementConfig(1, -58, 30, rarity=24)),
    FeatureType.FOSSIL: (1, PlacementConfig(1, -64, 0, rarity=64)),
    FeatureType.DISK: (4, PlacementConfig(1)),
    FeatureType.ICEBERG: (1, PlacementConfig(1, rarity=16)),
}


@dataclass(frozen=True)
class ClimateConflict:
    biomes: tuple[str, ...]
    message: str


@dataclass(frozen=True)
class Attempt:
    """One place where Minecraft tries to put a feature. ``y`` is None for the surface."""
    feature_id: str
    x: int
    y: int | None
    z: int


class WorldgenEditor:
    """The biomes and features of a project."""

    def __init__(self, session: EditSession) -> None:
        self.session = session

    @property
    def biomes(self) -> list[Biome]:
        return self.session.project.biomes

    def biome(self, biome_id: str) -> Biome:
        """A biome as it is now. Look it up again after an undo."""
        found = next((b for b in self.biomes if b.biome_id == biome_id), None)
        if found is None:
            raise ValueError(f"The project has no biome {biome_id!r}")
        return found

    def feature(self, feature_id: str) -> PlacedFeature:
        found = next((f for f in unique_features(self.biomes) if f.feature_id == feature_id), None)
        if found is None:
            raise ValueError(f"The project has no feature {feature_id!r}")
        return found

    def problems(self) -> list[Problem]:
        return [p for p in self.session.problems() if p.where.startswith(("biome ", "feature "))]

    # --- Climate ---

    def create_biome(self, biome_id: str, **values) -> Biome:
        if any(b.biome_id == biome_id for b in self.biomes):
            raise ValueError(f"The project already has a biome {biome_id!r}")
        _check_climate({name: value for name, value in values.items() if name in _CLIMATE})
        with self.session.change(f"Add biome {biome_id}") as project:
            project.add_biome(Biome(biome_id, **values))
        return self.biome(biome_id)

    def set_climate(self, biome_id: str, drag: str | None = None, **values: float) -> None:
        """Move a biome on the chart, for example ``temperature=0.8, humidity=-0.2``."""
        if unknown := [v for v in values if v not in _CLIMATE]:
            raise ValueError(f"No climate value {unknown[0]!r}. Available: {', '.join(_CLIMATE)}")
        _check_climate(values)
        biome = self.biome(biome_id)
        with self.session.change(f"Move {biome_id}", drag and f"biome {biome_id} {drag}"):
            for name, value in values.items():
                setattr(biome, name, value)

    def points(self) -> dict[str, dict[str, float]]:
        """Where each biome really ends up in the world. Two on the same spot are moved apart a little."""
        return {b.biome_id: p for b, p in zip(self.biomes, _climate_points(self.biomes))}

    def biome_at(self, **climate: float) -> str | None:
        """The biome Minecraft picks for a climate: the nearest point. Values left out are 0."""
        _check_climate(climate)
        points = self.points()
        return min(points, key=lambda b: _distance(points[b], climate), default=None)

    def climate_map(
        self, x: str = "temperature", y: str = "humidity", size: int = 32, **others: float,
    ) -> list[list[str]]:
        """The chart's background: which biome wins at each spot from -1 to 1, with the lowest ``y`` first."""
        if x == y or not {x, y} <= set(_CLIMATE):
            raise ValueError(f"Pick two different ones of {', '.join(_CLIMATE)}")
        if size < 2:
            raise ValueError("The map needs at least 2 spots to a side")
        _check_climate(others)
        points = self.points()
        if not points:
            return []
        steps = [-1 + 2 * i / (size - 1) for i in range(size)]
        return [
            [min(points, key=lambda b: _distance(points[b], {**others, x: across, y: up})) for across in steps]
            for up in steps
        ]

    def shares(self) -> dict[str, float]:
        """Roughly how much of all possible climates each biome gets, from 0 to 1.

        A real world has more mild climates than extreme ones, so this is a guide and not a promise.
        """
        points = self.points()
        rng, won = random.Random(0), dict.fromkeys(points, 0)
        for _ in range(_SAMPLES if points else 0):
            climate = {name: rng.uniform(0 if name == "depth" else -1, 1) for name in _CLIMATE}
            won[min(points, key=lambda b: _distance(points[b], climate))] += 1
        return {biome: count / _SAMPLES for biome, count in won.items()}

    def climate_conflicts(self) -> list[ClimateConflict]:
        """Biomes on top of each other, and biomes that hardly get any room."""
        found = []
        for i, first in enumerate(self.biomes):
            for second in self.biomes[i + 1:]:
                distance = _distance(vars(first), vars(second)) ** 0.5
                names = (first.biome_id, second.biome_id)
                if distance == 0:
                    found.append(ClimateConflict(names, f"{names[0]} and {names[1]} have the same climate"))
                elif distance < CLOSE:
                    found.append(ClimateConflict(names, f"{names[0]} and {names[1]} are only {distance:.2f} apart, so they mix"))
        for biome, share in self.shares().items():
            if share < 0.01:
                found.append(ClimateConflict((biome,), f"{biome} gets almost no room, because other biomes surround it"))
        return found

    # --- Features ---

    def add_feature(
        self, biome_id: str, feature_id: str, feature_type: FeatureType | str | None = None, block: str | None = None,
    ) -> PlacedFeature:
        """Add a new feature with settings that usually work, or one that another biome has by its ID alone."""
        biome = self.biome(biome_id)
        if any(f.feature_id == feature_id for f in biome.features):
            raise ValueError(f"Biome {biome_id!r} already has a feature {feature_id!r}")
        existing = next((f for f in unique_features(self.biomes) if f.feature_id == feature_id), None)
        if existing and (feature_type or block):
            raise ValueError(f"There already is a feature {feature_id!r}. Leave out its kind and block to share it")
        if not existing and not (feature_type and block):
            raise ValueError(f"A new feature needs a kind and a block, and there is no {feature_id!r} yet")
        if existing:
            feature = replace(existing)
        else:
            feature_type = FeatureType(feature_type)
            size, placement = _FEATURE_PRESETS[feature_type]
            feature = PlacedFeature(feature_id, feature_type, block, size, placement)
        with self.session.change(f"Add {feature_id} to {biome_id}"):
            biome.features.append(feature)
        return feature

    def remove_feature(self, biome_id: str, feature_id: str) -> None:
        biome = self.biome(biome_id)
        kept = [f for f in biome.features if f.feature_id != feature_id]
        if len(kept) == len(biome.features):
            raise ValueError(f"Biome {biome_id!r} has no feature {feature_id!r}")
        with self.session.change(f"Remove {feature_id} from {biome_id}"):
            biome.features = kept

    def set_feature(self, feature_id: str, drag: str | None = None, **values) -> None:
        """Change a feature in every biome that has it: ``block``, ``size``, or placement such as ``count`` or ``rarity``."""
        feature = self.feature(feature_id)
        placing = {f.name for f in fields(PlacementConfig)}
        if unknown := [v for v in values if v not in placing | {"block", "size"}]:
            raise ValueError(f"A feature has no {unknown[0]!r}. It has: {', '.join(['block', 'size', *sorted(placing)])}")
        if "height_range_type" in values:
            values["height_range_type"] = HeightRangeType(values["height_range_type"])
        placement = replace(feature.placement, **{k: v for k, v in values.items() if k in placing})
        with self.session.change(f"Set {', '.join(values)} of {feature_id}", drag and f"feature {feature_id} {drag}"):
            for biome in self.biomes:
                for shared in (f for f in biome.features if f.feature_id == feature_id):
                    shared.block = values.get("block", feature.block)
                    shared.size = values.get("size", feature.size)
                    shared.placement = placement

    # --- Preview ---

    def attempts_per_chunk(self, feature_id: str) -> float:
        """How often Minecraft tries to place a feature in a chunk, on average."""
        placement = self.feature(feature_id).placement
        return placement.count / (placement.rarity or 1)

    def preview(
        self, biome_id: str, chunks: int = 4, seed: int = 0, hidden: tuple[str, ...] | list[str] = (),
    ) -> list[Attempt]:
        """Where the features of a biome are tried in a square of chunks. ``hidden`` ones are left out.

        It follows the same placement rules as the exported files. Whether a try works depends on the blocks that are there.
        """
        found = []
        for feature in self.biome(biome_id).features:
            if feature.feature_id in hidden:
                continue
            # Each feature has its own numbers, so hiding one or moving its slider doesn't shuffle the others
            rng = random.Random(f"{seed} {feature.feature_id}")
            placement, width = feature.placement, chunk_width(feature)
            for cx in range(chunks):
                for cz in range(chunks):
                    if placement.rarity and rng.random() >= 1 / placement.rarity:
                        continue
                    for _ in range(placement.count):
                        x, z = cx * 16 + rng.randrange(width), cz * 16 + rng.randrange(width)
                        found.append(Attempt(feature.feature_id, x, _height(feature, rng), z))
        return found

    def heights(self, feature_id: str, step: int = 16) -> dict[int, float] | None:
        """How the tries are spread over the height, in slices of ``step`` blocks. None when it goes on the surface."""
        feature = self.feature(feature_id)
        if height_choice(feature) is None:
            return None
        rng, count, found = random.Random(0), 4000, {}
        for _ in range(count):
            y = _height(feature, rng) // step * step
            found[y] = found.get(y, 0) + 1 / count
        return dict(sorted(found.items()))


def _height(feature: PlacedFeature, rng: random.Random) -> int | None:
    choice = height_choice(feature)
    if choice is None:
        return None
    low, high, plateau = choice
    if high <= low:
        return low
    span = high - low
    if plateau is None or plateau >= span:
        return rng.randint(low, high)
    slope = (span - plateau) // 2
    return low + rng.randint(0, span - slope) + rng.randint(0, slope)


def _distance(a: dict, b: dict) -> float:
    """What Minecraft compares: squares, added up."""
    return sum((a.get(name, 0) - b.get(name, 0)) ** 2 for name in _CLIMATE)


def _check_climate(values: dict[str, float]) -> None:
    for name, value in values.items():
        if name not in _CLIMATE:
            raise ValueError(f"No climate value {name!r}. Available: {', '.join(_CLIMATE)}")
        if not -2 <= value <= 2:
            raise ValueError(f"{name} must be from -2 to 2, got {value}")
