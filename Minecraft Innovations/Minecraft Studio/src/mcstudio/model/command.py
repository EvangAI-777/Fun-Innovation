"""Command data model -- slash commands as a tree of words and arguments."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

_WORD_RE = re.compile(r"^[A-Za-z0-9_.+-]+$")


class ArgumentType(Enum):
    """What a player can type for an argument, and what the handler gets."""
    WORD = "word"              # String without spaces
    STRING = "string"          # String, in quotes if it has spaces
    TEXT = "text"              # String with everything to the end of the line
    INTEGER = "integer"        # int
    DECIMAL = "decimal"        # float
    BOOLEAN = "boolean"        # boolean
    PLAYER = "player"          # ServerPlayer
    PLAYERS = "players"        # Collection<ServerPlayer>
    ENTITY = "entity"          # Entity
    ENTITIES = "entities"      # Collection<? extends Entity>
    BLOCK_POS = "block_pos"    # BlockPos
    ITEM = "item"              # Item
    BLOCK = "block"            # BlockState


@dataclass
class CommandNode:
    """A word of a command, or an argument when it has an ``argument`` type.

    It can be run when it has a ``reply`` or ``body_lines``. The reply can use arguments, as in ``Healed {target}``.
    The body is Java. It can use ``context``, ``source`` and a variable for each argument, and return an int.
    """
    name: str
    argument: ArgumentType | None = None
    min_value: int | float | None = None  # for integer and decimal
    max_value: int | float | None = None
    permission: int = 0  # 0 = everyone, 2 = operators and command blocks, 4 = server owners
    reply: str | None = None
    body_lines: list[str] = field(default_factory=list)
    children: list[CommandNode] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not _WORD_RE.match(self.name):
            raise ValueError(
                f"Invalid command word: {self.name!r}. It can only have letters, digits, underscore, dot, plus and "
                "hyphen, and it doesn't start with a slash."
            )
        if not 0 <= self.permission <= 4:
            raise ValueError(f"Permission must be 0-4, got {self.permission}")

    @property
    def runs(self) -> bool:
        return self.reply is not None or bool(self.body_lines)

    def to_dict(self) -> dict:
        d: dict = {"name": self.name}
        if self.argument:
            d["argument"] = self.argument.value
        for name in ("min_value", "max_value", "reply"):
            if (value := getattr(self, name)) is not None:
                d[name] = value
        d["permission"] = self.permission
        d["body_lines"] = self.body_lines
        d["children"] = [c.to_dict() for c in self.children]
        return d

    @staticmethod
    def _fields(data: dict) -> dict:
        return {
            "name": data["name"],
            "argument": ArgumentType(data["argument"]) if data.get("argument") else None,
            "min_value": data.get("min_value"),
            "max_value": data.get("max_value"),
            "permission": data.get("permission", 0),
            "reply": data.get("reply"),
            "body_lines": data.get("body_lines", []),
            "children": [CommandNode.from_dict(c) for c in data.get("children", [])],
        }

    @classmethod
    def from_dict(cls, data: dict) -> CommandNode:
        return cls(**cls._fields(data))


@dataclass
class Command(CommandNode):
    """A command such as ``/heal``. Aliases are other names for all of it."""
    aliases: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.argument:
            raise ValueError(f"Command {self.name!r} has to start with a word, not an argument")
        for alias in self.aliases:
            if not _WORD_RE.match(alias):
                raise ValueError(f"Invalid alias: {alias!r}")

    def to_dict(self) -> dict:
        return super().to_dict() | {"aliases": self.aliases}

    @classmethod
    def from_dict(cls, data: dict) -> Command:
        return cls(**cls._fields(data), aliases=data.get("aliases", []))
