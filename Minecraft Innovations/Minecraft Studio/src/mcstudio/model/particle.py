"""Particle model -- a burst of small pictures, such as sparks or smoke."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields
from enum import Enum

_PARTICLE_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")
MAX_COUNT = 1000  # each particle of a burst is a message to every player nearby


class ParticleShape(Enum):
    """Where a burst's particles start, and which way they fly."""
    POINT = "point"  # from one place, in all directions
    SPHERE = "sphere"  # on a sphere, away from its middle
    RING = "ring"  # on a flat ring, away from its middle
    CONE = "cone"  # from one place, upwards within an angle
    LINE = "line"  # along a line going up, in all directions


@dataclass
class Particle:
    """One kind of particle, and the burst the mod spawns it in.

    The mod gets a method for the burst, ``spawnGemSpark(level, x, y, z)`` for ``gem_spark``, in the class
    ``<Mod>Particles``. Its picture is ``textures/particle/<particle_id>.png``, best in white, because ``colors`` tint it.
    Distances are in blocks and times in ticks, of which a second has 20.
    """
    particle_id: str
    shape: ParticleShape = ParticleShape.POINT
    count: int = 20
    size: float = 1.0  # the radius of a sphere or ring, or the height of a line
    angle: float = 25.0  # how far from straight up a cone goes, in degrees
    spread: float = 0.0  # scatters the starting places by about this much
    speed: float = 0.1  # blocks per tick
    min_lifetime: int = 20
    max_lifetime: int = 40
    gravity: float = 0.0  # 1 falls 0.04 blocks per tick faster every tick, and less than 0 rises
    collision: bool = True
    colors: list[int] = field(default_factory=lambda: [0xFFFFFF])  # goes from the first to the last over its life
    fade_out: bool = False
    glowing: bool = False  # as bright in the dark
    scale: float = 0.25  # how wide the picture is

    def __post_init__(self) -> None:
        self.shape = ParticleShape(self.shape)
        if not _PARTICLE_ID_RE.match(self.particle_id):
            raise ValueError(
                f"Invalid particle ID: {self.particle_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )
        if not 1 <= self.count <= MAX_COUNT:
            raise ValueError(f"Count must be 1 to {MAX_COUNT}, got {self.count}")
        for name in ("size", "spread", "speed"):
            if not 0 <= getattr(self, name) <= 100:
                raise ValueError(f"{name.capitalize()} must be 0 to 100, got {getattr(self, name)}")
        if not 0 <= self.angle <= 180:
            raise ValueError(f"Angle must be 0 to 180, got {self.angle}")
        if not 1 <= self.min_lifetime <= self.max_lifetime <= 72000:
            raise ValueError(
                f"Lifetimes must be 1 to 72000 with the shorter one first, got {self.min_lifetime} and {self.max_lifetime}"
            )
        if not -100 <= self.gravity <= 100:
            raise ValueError(f"Gravity must be -100 to 100, got {self.gravity}")
        if not 0 < self.scale <= 100:
            raise ValueError(f"Scale must be more than 0 and at most 100, got {self.scale}")
        if not self.colors or any(not 0 <= c <= 0xFFFFFF for c in self.colors):
            raise ValueError("A particle needs at least one color, each from 0x000000 to 0xFFFFFF")

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.particle_id).upper()

    @property
    def java_class_name(self) -> str:
        from mcstudio.codegen.java import USED_CLASSES, to_pascal_case
        name = to_pascal_case(self.particle_id)
        return f"{name}ModParticle" if f"{name}Particle" in USED_CLASSES else f"{name}Particle"

    @property
    def spawn_method(self) -> str:
        from mcstudio.codegen.java import to_pascal_case
        return f"spawn{to_pascal_case(self.particle_id)}"

    def to_dict(self) -> dict:
        return {**{f.name: getattr(self, f.name) for f in fields(self)}, "shape": self.shape.value, "colors": list(self.colors)}

    @classmethod
    def from_dict(cls, data: dict) -> Particle:
        return cls(**{**data, "colors": list(data.get("colors", [0xFFFFFF]))})
