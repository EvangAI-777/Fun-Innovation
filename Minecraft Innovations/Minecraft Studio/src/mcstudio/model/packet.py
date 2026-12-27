"""Packet model -- messages between a player's game and the server."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .data import DataField

_PACKET_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


class PacketDirection(Enum):
    TO_SERVER = "to_server"
    TO_CLIENT = "to_client"


@dataclass
class Packet:
    """A message with typed fields.

    ``body_lines`` are Java that runs when it arrives, with every field by its name (``burn_time`` is ``burnTime``)
    and ``player``: on the server the one who sent it, and in the player's game the player. There, ``client`` is
    Minecraft itself.
    """
    packet_id: str
    direction: PacketDirection = PacketDirection.TO_SERVER
    fields: list[DataField] = field(default_factory=list)
    body_lines: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not _PACKET_ID_RE.match(self.packet_id):
            raise ValueError(
                f"Invalid packet ID: {self.packet_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )

    @property
    def java_class_name(self) -> str:
        from mcstudio.codegen.java import USED_CLASSES, to_pascal_case
        name = to_pascal_case(self.packet_id)
        return f"{name}ModPacket" if f"{name}Packet" in USED_CLASSES else f"{name}Packet"

    def to_dict(self) -> dict:
        return {
            "packet_id": self.packet_id,
            "direction": self.direction.value,
            "fields": [f.to_dict() for f in self.fields],
            "body_lines": self.body_lines,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Packet:
        return cls(
            packet_id=data["packet_id"],
            direction=PacketDirection(data.get("direction", "to_server")),
            fields=[DataField.from_dict(f) for f in data.get("fields", [])],
            body_lines=data.get("body_lines", []),
        )
