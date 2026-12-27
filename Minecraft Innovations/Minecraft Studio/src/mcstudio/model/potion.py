"""Potion model -- a new kind of potion, with the splash, lingering and tipped arrow kinds of it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_POTION_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


@dataclass(frozen=True)
class PotionEffect:
    """An effect such as ``minecraft:speed``. ``duration`` is in ticks, of which a second has 20."""
    effect: str
    duration: int = 3600
    amplifier: int = 0  # 0 is level I, 1 is level II

    def __post_init__(self) -> None:
        if self.duration < 1:
            raise ValueError(f"Duration must be >= 1, got {self.duration}")
        if not 0 <= self.amplifier <= 255:
            raise ValueError(f"Amplifier must be 0 to 255, got {self.amplifier}")

    def to_dict(self) -> dict:
        return {"effect": self.effect, "duration": self.duration, "amplifier": self.amplifier}


@dataclass
class Potion:
    """A potion. A ``BrewingRecipe`` says how players make it. ``name`` is what comes after "Potion of"."""
    potion_id: str
    effects: list[PotionEffect] = field(default_factory=list)
    name: str | None = None

    def __post_init__(self) -> None:
        if not _POTION_ID_RE.match(self.potion_id):
            raise ValueError(
                f"Invalid potion ID: {self.potion_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.potion_id).upper()

    @property
    def display_name(self) -> str:
        return self.name or self.potion_id.rpartition("/")[2].replace("_", " ").title()

    def to_dict(self) -> dict:
        return {"potion_id": self.potion_id, "effects": [e.to_dict() for e in self.effects], "name": self.name}

    @classmethod
    def from_dict(cls, data: dict) -> Potion:
        return cls(data["potion_id"], [PotionEffect(**e) for e in data.get("effects", [])], data.get("name"))
