"""Screen model -- windows with slots, buttons, bars and text, laid out in pixels."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

_SCREEN_ID_RE = re.compile(r"^[a-z][a-z0-9_./-]{0,63}$")


class WidgetType(Enum):
    SLOT = "slot"
    BUTTON = "button"
    LABEL = "label"
    PROGRESS_BAR = "progress_bar"
    TEXT_FIELD = "text_field"
    IMAGE = "image"


_SIZES = {
    WidgetType.SLOT: (18, 18), WidgetType.BUTTON: (60, 20), WidgetType.LABEL: (0, 9),
    WidgetType.PROGRESS_BAR: (24, 6), WidgetType.TEXT_FIELD: (80, 14), WidgetType.IMAGE: (16, 16),
}


@dataclass
class Widget:
    """One thing on a screen. ``x`` and ``y`` count pixels from the screen's top left corner.

    Fields are those of the block entity that the screen belongs to.
    """
    widget_type: WidgetType
    x: int
    y: int
    width: int | None = None  # each type has its own size when left out
    height: int | None = None
    text: str = ""  # of a button or a label. A label can show fields: "Fuel: {fuel}"
    color: int = 0x404040  # of a label or a bar
    slot: int = 0  # which slot of the block's inventory
    take_only: bool = False  # a slot that players can't put anything in
    field_name: str = ""  # what a bar shows, or a text field changes
    max_value: int | str = 100  # when a bar is full: a number, or the name of a field
    upward: bool = False  # a bar that fills from the bottom instead of from the left
    texture: str = ""  # an image's file in textures/gui, without .png
    body_lines: list[str] = field(default_factory=list)  # Java a button runs on the server, with player and entity
    packet: str = ""  # a packet of the mod that a button sends to the server
    packet_values: list[str] = field(default_factory=list)  # Java for each of its fields, with menu and minecraft

    def __post_init__(self) -> None:
        width, height = _SIZES[self.widget_type]
        self.width = width if self.width is None else self.width
        self.height = height if self.height is None else self.height
        if self.widget_type == WidgetType.SLOT:
            self.width, self.height = _SIZES[WidgetType.SLOT]
        if self.width < 0 or self.height < 0:
            raise ValueError(f"A widget can't have a negative size, got {self.width}x{self.height}")
        if not 0 <= self.color <= 0xFFFFFF:
            raise ValueError(f"Colors go from 0x000000 to 0xFFFFFF, got {self.color}")

    def to_dict(self) -> dict:
        return {
            "widget_type": self.widget_type.value,
            **{name: getattr(self, name) for name in (
                "x", "y", "width", "height", "text", "color", "slot", "take_only", "field_name", "max_value", "upward",
                "texture", "body_lines",
            )},
        } | ({"packet": self.packet, "packet_values": self.packet_values} if self.packet else {})

    @classmethod
    def from_dict(cls, data: dict) -> Widget:
        return cls(**{**data, "widget_type": WidgetType(data["widget_type"])})


@dataclass
class Screen:
    """A window. One with a ``block`` opens when a player right-clicks that block, and shows its block entity.

    Any other opens from Java, with ``<Mod>Screens.open<Name>(player)``.
    """
    screen_id: str
    title: str = ""
    block: str | None = None
    width: int = 176
    height: int = 166
    widgets: list[Widget] = field(default_factory=list)
    show_player_inventory: bool = True

    def __post_init__(self) -> None:
        if not _SCREEN_ID_RE.match(self.screen_id):
            raise ValueError(
                f"Invalid screen ID: {self.screen_id!r}. Must be lowercase, start with "
                "a letter, and contain only a-z, 0-9, underscore, dot, slash, or hyphen."
            )
        if not self.title:
            self.title = re.sub(r"[_./-]+", " ", self.screen_id).strip().title()

    def of_type(self, widget_type: WidgetType) -> list[Widget]:
        return [w for w in self.widgets if w.widget_type == widget_type]

    @property
    def java_name(self) -> str:
        from mcstudio.codegen.java import to_pascal_case
        return to_pascal_case(self.screen_id)

    @property
    def menu_class_name(self) -> str:
        """The class with the slots and buttons, which the server has too."""
        return self._class_name("Menu")

    @property
    def screen_class_name(self) -> str:
        return self._class_name("Screen")

    def _class_name(self, ending: str) -> str:
        from mcstudio.codegen.java import USED_CLASSES
        name = self.java_name
        return f"{name}Mod{ending}" if name + ending in USED_CLASSES else name + ending

    @property
    def java_constant(self) -> str:
        return re.sub(r"\W", "_", self.screen_id).upper()

    def to_dict(self) -> dict:
        return {
            "screen_id": self.screen_id,
            "title": self.title,
            "block": self.block,
            "width": self.width,
            "height": self.height,
            "widgets": [w.to_dict() for w in self.widgets],
            "show_player_inventory": self.show_player_inventory,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Screen:
        return cls(
            screen_id=data["screen_id"],
            title=data.get("title", ""),
            block=data.get("block"),
            width=data.get("width", 176),
            height=data.get("height", 166),
            widgets=[Widget.from_dict(w) for w in data.get("widgets", [])],
            show_player_inventory=data.get("show_player_inventory", True),
        )
