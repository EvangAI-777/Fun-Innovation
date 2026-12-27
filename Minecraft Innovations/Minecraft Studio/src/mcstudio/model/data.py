"""Typed values that a mod saves or sends: used by block entities, attachments and packets."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

_FIELD_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class DataType(Enum):
    BOOLEAN = "boolean"
    INTEGER = "integer"
    LONG = "long"
    DECIMAL = "decimal"
    TEXT = "text"
    BLOCK_POS = "block_pos"


@dataclass(frozen=True)
class DataField:
    """One named value. Without a default it starts at false, 0, empty text or position 0 0 0."""
    name: str
    data_type: DataType = DataType.INTEGER
    default: bool | int | float | str | None = None

    def __post_init__(self) -> None:
        if not _FIELD_RE.match(self.name):
            raise ValueError(
                f"Invalid field name: {self.name!r}. Must start with a letter and contain only a-z, 0-9 and underscore."
            )

    @property
    def java_name(self) -> str:
        from mcstudio.codegen.java import to_camel_case
        return to_camel_case(self.name)

    @property
    def java_suffix(self) -> str:
        """The name as it is in a getter or setter, such as BurnTime."""
        return self.java_name[:1].upper() + self.java_name[1:]

    def to_dict(self) -> dict:
        return {"name": self.name, "data_type": self.data_type.value, "default": self.default}

    @classmethod
    def from_dict(cls, data: dict) -> DataField:
        return cls(data["name"], DataType(data.get("data_type", "integer")), data.get("default"))
