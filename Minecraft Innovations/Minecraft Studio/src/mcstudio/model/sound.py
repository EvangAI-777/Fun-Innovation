"""Sound event data model -- sounds a mod adds, and the files or other sounds they play."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SOUND_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


@dataclass(frozen=True)
class SoundVariant:
    """One thing a sound can play. Minecraft picks a random one each time.

    ``sound`` is a file, so ``roar`` is ``assets/<mod_id>/sounds/roar.ogg``. With ``is_event`` it is another
    sound event, such as ``minecraft:entity.wolf.growl``.
    """
    sound: str
    is_event: bool = False
    volume: float = 1.0
    pitch: float = 1.0
    weight: int = 1
    stream: bool = False  # for music and other long files
    attenuation_distance: int = 16  # how many blocks away it fades out

    def __post_init__(self) -> None:
        if self.volume <= 0 or self.pitch <= 0:
            raise ValueError(f"Volume and pitch must be > 0, got {self.volume} and {self.pitch}")
        if self.weight < 1:
            raise ValueError(f"Weight must be >= 1, got {self.weight}")
        if self.attenuation_distance < 1:
            raise ValueError(f"Attenuation distance must be >= 1, got {self.attenuation_distance}")

    def to_dict(self) -> dict:
        return {
            "sound": self.sound,
            "is_event": self.is_event,
            "volume": self.volume,
            "pitch": self.pitch,
            "weight": self.weight,
            "stream": self.stream,
            "attenuation_distance": self.attenuation_distance,
        }

    @classmethod
    def from_dict(cls, data: dict) -> SoundVariant:
        return cls(**data)


@dataclass
class Sound:
    """A sound event. Without variants it plays the file with its own ID."""
    sound_id: str
    subtitle: str | None = None
    variants: list[SoundVariant] = field(default_factory=list)
    fixed_range: float | None = None  # heard this many blocks away at any volume

    def __post_init__(self) -> None:
        if not _SOUND_ID_RE.match(self.sound_id):
            raise ValueError(
                f"Invalid sound ID: {self.sound_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )
        if self.fixed_range is not None and self.fixed_range <= 0:
            raise ValueError(f"Fixed range must be > 0, got {self.fixed_range}")

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.sound_id).upper()

    @property
    def played(self) -> list[SoundVariant]:
        return self.variants or [SoundVariant(self.sound_id)]

    def to_dict(self) -> dict:
        return {
            "sound_id": self.sound_id,
            "subtitle": self.subtitle,
            "variants": [v.to_dict() for v in self.variants],
            "fixed_range": self.fixed_range,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Sound:
        return cls(
            sound_id=data["sound_id"],
            subtitle=data.get("subtitle"),
            variants=[SoundVariant.from_dict(v) for v in data.get("variants", [])],
            fixed_range=data.get("fixed_range"),
        )
