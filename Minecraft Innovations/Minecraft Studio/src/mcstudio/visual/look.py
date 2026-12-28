"""Editors for how the game looks: other looks for blocks, and the colors of the whole world.

::

    look = LookEditor.open(session, "minecraft:stone")
    look.add(model="minecraft:block/stone", weight=9)
    look.add(sides={"all": "stone_with_a_face"})        # one stone in ten looks back at you

    colors = ColorEditor(session)
    colors.use("comic")
    colors.set(saturation=1.8, drag="saturation")
    colors.shade("#7fb238")                             # what becomes of grass

Everything is a step to undo.
"""

from __future__ import annotations

from dataclasses import fields, replace
from itertools import product

from mcstudio.model.look import SIDE_GROUPS, BlockLook, ColorFilter, LookVariant
from mcstudio.validate import Problem, block_states

from .session import EditSession

FILTERS: dict[str, ColorFilter] = {
    "black and white": ColorFilter(saturation=0),
    "old photo": ColorFilter(saturation=0.25, contrast=0.9, brightness=1.1, tint="#ffdca8"),
    "warm": ColorFilter(saturation=1.1, tint="#ffe2b8"),
    "cold": ColorFilter(saturation=0.8, tint="#bcd8ff"),
    "colorful": ColorFilter(saturation=1.7, contrast=1.1),
    "pale": ColorFilter(saturation=0.55, contrast=0.8, brightness=1.1),
    "comic": ColorFilter(saturation=1.5, contrast=1.2, steps=5),
    "night goggles": ColorFilter(saturation=0, contrast=1.3, brightness=1.5, tint="#70ff80"),
}


def spread_sides(sides: dict[str, str | None]) -> dict[str, str | None]:
    """``top``, ``bottom``, ``ends`` and ``around`` as the sides they stand for."""
    found: dict[str, str | None] = {}
    for name, texture in sides.items():
        if name not in SIDE_GROUPS:
            raise ValueError(f"Unknown side: {name!r}. Available: {', '.join(SIDE_GROUPS)}")
        found |= dict.fromkeys(SIDE_GROUPS[name], texture)
    return found


class LookEditor:
    """The look of one block, the mod's own or anybody else's."""

    def __init__(self, session: EditSession, block_id: str) -> None:
        self.session, self.block_id = session, block_id

    @classmethod
    def open(cls, session: EditSession, block_id: str) -> LookEditor:
        """Edit a block's look. One without a look of its own gets it with the first variant."""
        return cls(session, block_id)

    @property
    def look(self) -> BlockLook:
        return self.session.project.get_block_look(self.block_id) or BlockLook(self.block_id)

    @property
    def variants(self) -> list[LookVariant]:
        return self.look.variants

    @property
    def states(self) -> dict[str, list[str]]:
        """What the block's states can be, such as ``{"axis": ["x", "y", "z"]}``. Empty when it has none, or nobody knows."""
        return block_states(self.session.project, self.block_id) or {}

    def add(self, state: str = "", *, sides: dict[str, str] | None = None, **values) -> None:
        """Add one look. ``sides`` also takes top, bottom, ends and around."""
        self._put("Add a look to", [*self.variants, LookVariant(state, sides=self._sides(sides or {}), **values)])

    def set(self, index: int, drag: str | None = None, **values) -> None:
        """Change one look by its place in the list."""
        self._check(index)
        names = [f.name for f in fields(LookVariant)]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"A look has no {unknown[0]!r}. Available: {', '.join(names)}")
        if "sides" in values:
            values["sides"] = self._sides(values["sides"])
        changed = list(self.variants)
        changed[index] = replace(changed[index], **values)
        self._put("Change a look of", changed, drag)

    def remove(self, index: int) -> None:
        """Take one look away. Without any, the block looks like before."""
        self._check(index)
        self._put("Remove a look of", [v for i, v in enumerate(self.variants) if i != index])

    def for_every(self, key: str, **values) -> None:
        """One look for each value of a state, to change them one by one: ``for_every("axis", model="ruby_log")``."""
        if key not in self.states:
            raise ValueError(f"{self.block_id} has no state {key!r}. Available: {', '.join(self.states) or 'none'}")
        self._put("Add looks to", [*self.variants, *(LookVariant(f"{key}={value}", **values) for value in self.states[key])])

    def missing(self) -> list[str]:
        """The states that no look fits yet. The game shows them purple and black."""
        from mcstudio.model.look import parse_look_state
        wanted = [parse_look_state(v.state) for v in self.variants]
        used = [key for key in self.states if any(key in state for state in wanted)]
        found = []
        for values in product(*(self.states[key] for key in used)):
            this = dict(zip(used, values))
            if not any(state.items() <= this.items() for state in wanted):
                found.append(",".join(f"{k}={v}" for k, v in this.items()))
        return found if wanted else []

    def problems(self) -> list[Problem]:
        where = f"block look {self.look.block_id!r}"
        return [p for p in self.session.problems() if p.where == where or p.where.startswith(f"{where}, ")]

    @staticmethod
    def _sides(sides: dict[str, str]) -> dict[str, str]:
        rest = {"all": sides["all"]} if "all" in sides else {}
        return rest | spread_sides({k: v for k, v in sides.items() if k != "all"})

    def _check(self, index: int) -> None:
        if not 0 <= index < len(self.variants):
            raise ValueError(f"{self.block_id} has {len(self.variants)} looks, so there is no number {index}")

    def _put(self, what: str, variants: list[LookVariant], drag: str | None = None) -> None:
        block_id = self.look.block_id
        with self.session.change(f"{what} {block_id}", drag and f"look {block_id} {drag}") as project:
            old = project.get_block_look(block_id)
            if old is None:
                project.block_looks.append(BlockLook(block_id, variants))
            elif variants:
                old.variants = variants
            else:
                project.block_looks.remove(old)


class ColorEditor:
    """The colors of the whole world."""

    def __init__(self, session: EditSession) -> None:
        self.session = session

    @property
    def filter(self) -> ColorFilter:
        """The colors as they are now. The ones without a filter change nothing."""
        return self.session.project.color_filter or ColorFilter()

    def use(self, name: str) -> None:
        """Start from something ready-made."""
        if name not in FILTERS:
            raise ValueError(f"Unknown colors: {name!r}. Available: {', '.join(FILTERS)}")
        self._put(f"Use the colors {name}", replace(FILTERS[name]))

    def set(self, drag: str | None = None, **values) -> None:
        names = [f.name for f in fields(ColorFilter)]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"Colors have no {unknown[0]!r}. Available: {', '.join(names)}")
        self._put(f"Set the {', '.join(values)} of the world", replace(self.filter, **values), drag)

    def reset(self) -> None:
        """Minecraft's own colors again."""
        self._put("Use Minecraft's own colors", None)

    def shade(self, color: str) -> str:
        """What a color looks like in this world."""
        from .texture import parse_color
        return "#" + bytes(self.filter.shade(parse_color(color)[:3])).hex()

    def _put(self, label: str, colors: ColorFilter | None, drag: str | None = None) -> None:
        with self.session.change(label, drag and f"colors {drag}") as project:
            project.color_filter = colors
