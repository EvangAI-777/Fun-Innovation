"""The GUI editor: drag widgets around on a screen, with guides that they snap to.

::

    editor = ScreenEditor.create(session, "gem_press", block="gem_press")
    slot = editor.add("slot", 44, 20)                 # takes the block's next free slot by itself
    bar = editor.add("progress_bar", 74, 38)
    editor.bind_field(bar, "progress", max_value="goal")
    editor.move([bar], 73, 21).guides                 # snaps to the slot's top, and says so
    button = editor.add("button", 74, 60, text="Start")
    editor.wire_button(button, packet="start_press")

Widgets are counted from 0, and a later one is drawn over an earlier one. Every method changes the project right away, as
one step to undo.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields, replace

from mcstudio.codegen.screens import block_of
from mcstudio.model.data import DataType
from mcstudio.model.packet import PacketDirection
from mcstudio.model.screen import Screen, Widget, WidgetType
from mcstudio.validate import Problem

from .session import EditSession

SNAP = 4  # how near a widget must be to a guide, in pixels
MARGIN = 8  # what Minecraft's own screens keep free along the edges
_TITLE_HEIGHT = 17  # the title is above this
_NUMBERS = (DataType.INTEGER, DataType.LONG, DataType.DECIMAL)


@dataclass(frozen=True)
class Guide:
    """A line to draw while dragging: ``axis`` is "x" for one from top to bottom, and "y" for one from left to right."""
    axis: str
    position: int


@dataclass(frozen=True)
class Placed:
    """Where a drag ended up."""
    x: int
    y: int
    guides: tuple[Guide, ...] = ()


class ScreenEditor:
    """One screen of the project."""

    def __init__(self, session: EditSession, screen_id: str) -> None:
        self.session = session
        self.screen_id = screen_id
        self.screen  # noqa: B018 -- complains right away when there is no such screen

    @classmethod
    def create(cls, session: EditSession, screen_id: str, block: str | None = None, **values) -> ScreenEditor:
        """Add an empty screen, of a block with a block entity or on its own."""
        if any(s.screen_id == screen_id for s in session.project.screens):
            raise ValueError(f"The project already has a screen {screen_id!r}")
        with session.change(f"Add screen {screen_id}") as project:
            project.add_screen(Screen(screen_id, block=block, **values))
        return cls(session, screen_id)

    @property
    def screen(self) -> Screen:
        """The screen as it is now. Look it up again after an undo."""
        found = next((s for s in self.session.project.screens if s.screen_id == self.screen_id), None)
        if found is None:
            raise ValueError(f"The project has no screen {self.screen_id!r}")
        return found

    def widget(self, widget: int) -> Widget:
        widgets = self.screen.widgets
        if isinstance(widget, bool) or not isinstance(widget, int) or not 0 <= widget < len(widgets):
            raise ValueError(f"Screen {self.screen_id!r} has no widget number {widget}")
        return widgets[widget]

    def problems(self) -> list[Problem]:
        where = f"screen {self.screen_id!r}"
        return [p for p in self.session.problems() if p.where == where]

    def widget_at(self, x: int, y: int) -> int | None:
        """The topmost widget under the mouse."""
        for number, w in reversed(list(enumerate(self.screen.widgets))):
            left, top, right, bottom = _box(w)
            if left <= x < right and top <= y < bottom:
                return number
        return None

    def overlaps(self) -> list[tuple[int, int]]:
        """Widgets on top of each other. An image may be behind anything. The player's inventory counts as number -1."""
        boxes = [(i, _box(w)) for i, w in enumerate(self.screen.widgets) if w.widget_type != WidgetType.IMAGE]
        if self.screen.show_player_inventory:
            left, bottom = (self.screen.width - 162) // 2, self.screen.height
            boxes.insert(0, (-1, (left, bottom - 83, left + 162, bottom - 7)))
        return [
            (i, j) for n, (i, a) in enumerate(boxes) for j, b in boxes[n + 1:]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
        ]

    # --- Widgets ---

    def add(self, widget_type: WidgetType | str, x: int, y: int, **values) -> int:
        """Add a widget on top of the others. Returns its number. A slot shows the block's next free one."""
        widget_type = WidgetType(widget_type)
        if widget_type == WidgetType.SLOT and "slot" not in values:
            free = self.free_slots()
            if not free:
                raise ValueError("The screen's block has no free slot. Give it a bigger inventory first")
            values["slot"] = free[0]
        widget = Widget(widget_type, x, y, **values)
        with self._change(f"Add {_name(widget)} to"):
            self.screen.widgets.append(widget)
        return len(self.screen.widgets) - 1

    def remove(self, widgets: Iterable[int]) -> None:
        gone = self._pick(widgets)
        with self._change("Remove widgets from"):
            self.screen.widgets = [w for i, w in enumerate(self.screen.widgets) if i not in gone]

    def set(self, widget: int, drag: str | None = None, **values) -> None:
        """Change a widget's properties by name, such as ``text`` or ``color``."""
        found = self.widget(widget)
        names = [f.name for f in fields(Widget) if f.name != "widget_type"]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"Widgets have no {unknown[0]!r}. Available: {', '.join(names)}")
        replace(found, **values)  # makes one with the new values, which checks their limits
        with self._change(f"Set {', '.join(values)} on", drag):
            for name, value in values.items():
                setattr(found, name, value)

    def restack(self, widget: int, to: int) -> None:
        """Draw a widget earlier or later. The last one is on top."""
        found = self.widget(widget)
        self.widget(to)
        with self._change(f"Restack {_name(found)} on"):
            self.screen.widgets.insert(to, self.screen.widgets.pop(widget))

    # --- Layout ---

    def move(self, widgets: Iterable[int], x: int, y: int, snap: bool = True, drag: str | None = "move") -> Placed:
        """Drag widgets, so that the top left corner of the first one comes to ``x``, ``y`` or to a guide nearby.

        They stay on the screen, and keep their places among each other. Calls that follow each other are one step.
        """
        picked = self._pick(widgets)
        chosen = [self.widget(i) for i in picked]
        first, boxes = chosen[0], [_box(w) for w in chosen]
        group = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
        guides, shift = [], []
        for axis, wanted, now, size, low, high in (
            ("x", x, first.x, self.screen.width, group[0], group[2]), ("y", y, first.y, self.screen.height, group[1], group[3]),
        ):
            by = wanted - now
            if snap:
                nearest = self._nearest(axis, low + by, high + by, picked)
                if nearest:
                    by += nearest[0]
                    guides.append(Guide(axis, nearest[1]))
            clamped = max(-low, min(by, size - high)) if high - low <= size else -low
            if clamped != by and guides and guides[-1].axis == axis:
                guides.pop()
            shift.append(clamped)
        with self._change("Move widgets on", drag and f"{drag} {picked}"):
            for widget in chosen:
                widget.x += shift[0]
                widget.y += shift[1]
        return Placed(first.x, first.y, tuple(guides))

    def _nearest(self, axis: str, low: int, high: int, moving: list[int]) -> tuple[int, int] | None:
        """The smallest shift that puts an edge or the middle on a guide, and that guide."""
        side = 0 if axis == "x" else 1
        size = self.screen.width if axis == "x" else self.screen.height
        others = [_box(w) for i, w in enumerate(self.screen.widgets) if i not in moving]
        starts = {MARGIN if axis == "x" else _TITLE_HEIGHT, *(b[side] for b in others)}
        ends = {size - MARGIN, *(b[side + 2] for b in others)}
        middles = {size / 2, *((b[side] + b[side + 2]) / 2 for b in others)}
        # Edges line up with either edge of another widget, and middles only with middles
        options = [(guide - edge, guide) for guide in starts | ends for edge in (low, high)]
        options += [(round(guide - (low + high) / 2), round(guide)) for guide in middles]
        near = [o for o in options if abs(o[0]) <= SNAP]
        return min(near, key=lambda o: (abs(o[0]), o), default=None)

    def align(self, widgets: Iterable[int], edge: str) -> None:
        """Line widgets up with the first one: left, right, top, bottom, center (one above the other) or middle (in a row)."""
        first, *others = chosen = [self.widget(i) for i in self._pick(widgets)]
        a = _box(first)
        targets = {
            "left": lambda w: ("x", a[0]), "right": lambda w: ("x", a[2] - w.width),
            "center": lambda w: ("x", (a[0] + a[2] - w.width) // 2),
            "top": lambda w: ("y", a[1]), "bottom": lambda w: ("y", a[3] - w.height),
            "middle": lambda w: ("y", (a[1] + a[3] - w.height) // 2),
        }
        if edge not in targets:
            raise ValueError(f"Unknown edge: {edge!r}. Available: {', '.join(targets)}")
        with self._change(f"Align {len(chosen)} widgets on"):
            for widget in others:
                setattr(widget, *targets[edge](widget))

    def distribute(self, widgets: Iterable[int], axis: str = "x") -> None:
        """Put the same space between widgets. The outermost two stay where they are."""
        if axis not in ("x", "y"):
            raise ValueError(f"The axis is x or y, got {axis!r}")
        size = "width" if axis == "x" else "height"
        chosen = sorted((self.widget(i) for i in self._pick(widgets)), key=lambda w: getattr(w, axis))
        if len(chosen) < 3:
            raise ValueError("Spreading out takes at least 3 widgets")
        start = getattr(chosen[0], axis)
        room = getattr(chosen[-1], axis) - start - sum(getattr(w, size) for w in chosen[:-1])
        with self._change(f"Distribute {len(chosen)} widgets on"):
            used = 0
            for number, widget in enumerate(chosen):
                setattr(widget, axis, start + used + round(room * number / (len(chosen) - 1)))
                used += getattr(widget, size)

    # --- Wiring ---

    def free_slots(self) -> list[int]:
        """The slots of the block's inventory that aren't on the screen yet."""
        block = block_of(self.session.project, self.screen)
        used = {w.slot for w in self.screen.of_type(WidgetType.SLOT)}
        return [s for s in range(block.block_entity.inventory_size if block else 0) if s not in used]

    def fields_for(self, widget_type: WidgetType | str) -> list[str]:
        """The block's fields that a bar, text field or label can show."""
        block = block_of(self.session.project, self.screen)
        found = block.block_entity.fields if block else []
        kinds = {WidgetType.PROGRESS_BAR: _NUMBERS, WidgetType.TEXT_FIELD: (DataType.TEXT,), WidgetType.LABEL: tuple(DataType)}
        return [f.name for f in found if f.data_type in kinds.get(WidgetType(widget_type), ())]

    def bind_slot(self, widget: int, slot: int, take_only: bool | None = None) -> None:
        """Choose which slot of the block a slot shows, and whether players can only take things out of it."""
        self._expect(widget, WidgetType.SLOT)
        if slot != self.widget(widget).slot and slot not in self.free_slots():
            raise ValueError(f"Slot {slot} isn't free. Free ones: {', '.join(map(str, self.free_slots())) or 'none'}")
        self.set(widget, slot=slot, **({} if take_only is None else {"take_only": take_only}))

    def bind_field(self, widget: int, field_name: str, max_value: int | str | None = None) -> None:
        """Choose the field that a bar shows or a text field changes. A label gets it added to its text."""
        found = self._expect(widget, WidgetType.PROGRESS_BAR, WidgetType.TEXT_FIELD, WidgetType.LABEL)
        fitting = self.fields_for(found.widget_type)
        for name in (field_name, max_value) if isinstance(max_value, str) else (field_name,):
            if name not in fitting:
                raise ValueError(f"A {_name(found)} can't show {name!r}. It can show: {', '.join(fitting) or 'nothing'}")
        if max_value is not None and found.widget_type != WidgetType.PROGRESS_BAR:
            raise ValueError("Only a progress bar has a max_value")
        if found.widget_type == WidgetType.LABEL:
            self.set(widget, text=f"{found.text}{{{field_name}}}")
        else:
            self.set(widget, field_name=field_name, **({} if max_value is None else {"max_value": max_value}))

    def wire_button(
        self, widget: int, packet: str | None = None, values: Iterable[str] = (), lines: Iterable[str] | None = None,
    ) -> None:
        """Let a button send a packet to the server, run Java lines there, or both. Without either it does nothing.

        ``values`` are Java for the packet's fields, in their order.
        """
        self._expect(widget, WidgetType.BUTTON)
        values = list(values)
        if packet is not None:
            found = next((p for p in self.session.project.packets if p.packet_id == packet), None)
            if found is None or found.direction != PacketDirection.TO_SERVER:
                names = [p.packet_id for p in self.session.project.packets if p.direction == PacketDirection.TO_SERVER]
                raise ValueError(f"A button can't send {packet!r}. It can send: {', '.join(names) or 'nothing yet'}")
            if len(values) != len(found.fields):
                raise ValueError(f"Packet {packet!r} needs values for: {', '.join(f.name for f in found.fields) or 'nothing'}")
        self.set(widget, packet=packet or "", packet_values=values if packet else [], body_lines=list(lines or ()))

    # --- Inside ---

    def _change(self, label: str, drag: str | None = None):
        return self.session.change(f"{label} {self.screen_id}", drag and f"screen {self.screen_id} {drag}")

    def _pick(self, widgets: Iterable[int]) -> list[int]:
        picked = list(dict.fromkeys([widgets] if isinstance(widgets, int) else widgets))
        if not picked:
            raise ValueError("Pick at least one widget")
        for widget in picked:
            self.widget(widget)
        return picked

    def _expect(self, widget: int, *kinds: WidgetType) -> Widget:
        found = self.widget(widget)
        if found.widget_type not in kinds:
            raise ValueError(f"Widget {widget} is a {_name(found)}, not a {' or '.join(k.value.replace('_', ' ') for k in kinds)}")
        return found


def _box(w: Widget) -> tuple[int, int, int, int]:
    # A label's real width depends on the player's font. Most letters are 6 pixels wide
    width = w.width or (len(w.text) * 6 if w.widget_type == WidgetType.LABEL else 0)
    return w.x, w.y, w.x + width, w.y + w.height


def _name(widget: Widget) -> str:
    return widget.widget_type.value.replace("_", " ")
