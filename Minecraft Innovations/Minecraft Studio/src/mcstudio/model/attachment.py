"""Data attachment model -- values a mod saves on players, mobs, chunks and worlds that aren't its own."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .data import DataField

_ATTACHMENT_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


class AttachmentTarget(Enum):
    """What the values are saved on."""
    PLAYER = "player"
    ENTITY = "entity"
    CHUNK = "chunk"
    WORLD = "world"


@dataclass
class Attachment:
    """A set of values. They live on the server, and handlers get them with ``<Mod>Attachments.get<Name>(target)``."""
    attachment_id: str
    target: AttachmentTarget = AttachmentTarget.PLAYER
    fields: list[DataField] = field(default_factory=list)
    copy_on_death: bool = False  # whether a player keeps them after dying

    def __post_init__(self) -> None:
        if not _ATTACHMENT_ID_RE.match(self.attachment_id):
            raise ValueError(
                f"Invalid attachment ID: {self.attachment_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )

    @property
    def java_name(self) -> str:
        from mcstudio.codegen.java import to_pascal_case
        return to_pascal_case(self.attachment_id)

    @property
    def java_class_name(self) -> str:
        from mcstudio.codegen.java import USED_CLASSES
        return f"{self.java_name}ModData" if f"{self.java_name}Data" in USED_CLASSES else f"{self.java_name}Data"

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.attachment_id).upper()

    def to_dict(self) -> dict:
        return {
            "attachment_id": self.attachment_id,
            "target": self.target.value,
            "fields": [f.to_dict() for f in self.fields],
            "copy_on_death": self.copy_on_death,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Attachment:
        return cls(
            attachment_id=data["attachment_id"],
            target=AttachmentTarget(data.get("target", "player")),
            fields=[DataField.from_dict(f) for f in data.get("fields", [])],
            copy_on_death=data.get("copy_on_death", False),
        )
