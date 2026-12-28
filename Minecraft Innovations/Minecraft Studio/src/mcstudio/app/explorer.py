"""What the window's lists show: everything in a project, by kind, and the properties of one thing."""

from __future__ import annotations

import json
from dataclasses import dataclass, fields, is_dataclass, replace
from enum import Enum
from itertools import chain, count
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from mcstudio.model.look import ColorFilter
from mcstudio.model.loot import LootTable
from mcstudio.model.project import ModProject
from mcstudio.texgen import placeholders
from mcstudio.visual import BlockEditor, ColorEditor, EditSession, ItemEditor, LookEditor, TextureEditor

GROUPS = {
    "Blocks": "blocks", "Items": "items", "Entities": "entities", "Biomes": "biomes", "Structures": "structures",
    "Structure pieces": "structure_pieces", "Structure pools": "structure_pools", "Processor lists": "processor_lists", "Recipes": "recipes",
    "Recipe types": "recipe_types", "Loot tables": "loot_tables", "Advancements": "advancements", "Particles": "particles", "Potions": "potions",
    "Sounds": "sounds", "Screens": "screens", "Commands": "commands", "Events": "event_handlers", "Packets": "packets",
    "Attachments": "attachments", "Textures": "textures", "Block looks": "block_looks", "Shaders": "shaders",
}
_PROJECT = ("name", "version", "description", "mc_version", "license", "creative_tab_label")
_COLORS = {f"color_{f.name}": f.name for f in fields(ColorFilter)}  # the colors of the world, as properties of the mod


@dataclass(frozen=True)
class Property:
    name: str
    text: str
    editable: bool


def name_of(thing) -> str:
    """The name of anything in a project: its ID, or whatever it has instead."""
    own = next((f.name for f in fields(thing) if f.name.endswith("_id")), None)
    if own is None:
        own = "handler_name" if hasattr(thing, "handler_name") else "name"
    return str(getattr(thing, own))


def _choices(kind) -> tuple:
    return get_args(kind) if get_origin(kind) is UnionType or type(None) in get_args(kind) else (kind,)


def _simple(kind) -> bool:
    return all(k in (bool, int, float, str, type(None)) or isinstance(k, type) and issubclass(k, Enum) for k in _choices(kind))


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return f"{len(value) // 4} pixels"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Enum):
        return str(value.value)
    if is_dataclass(value) and hasattr(value, "to_dict"):
        value = value.to_dict()
    if isinstance(value, (list, tuple)):
        if not value:
            return "none"
        value = [v.to_dict() if hasattr(v, "to_dict") else v for v in value]
        if all(isinstance(v, (str, int, float)) for v in value):
            return ", ".join(map(str, value))
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def properties(thing) -> list[Property]:
    """What there is to know about a thing. The simple ones can be changed here, except the ID that others use to find it."""
    if isinstance(thing, ModProject):
        colors = thing.color_filter or ColorFilter()
        return [Property("mod_id", thing.mod_id, False)] + [Property(n, _text(getattr(thing, n)), True) for n in _PROJECT] + [
            Property(name, _text(getattr(colors, own)), True) for name, own in _COLORS.items()]
    hints, own = get_type_hints(type(thing)), name_of(thing)
    return [
        # A line to type in has no room for a whole shader
        Property(f.name, _text(value := getattr(thing, f.name)), _simple(hints[f.name]) and f.name != "code" and not (
            f.name.endswith("_id") or f.name in ("name", "handler_name") and value == own))
        for f in fields(thing)
    ]


def _parse(kind, text: str):
    """Read what somebody typed. Raises ValueError with a reason to show."""
    kinds = _choices(kind)
    if type(None) in kinds and not text.strip():
        return None
    kind = next(k for k in kinds if k is not type(None))
    if kind is bool:
        known = {"yes": True, "true": True, "on": True, "no": False, "false": False, "off": False}
        if text.strip().lower() not in known:
            raise ValueError(f"Type yes or no, not {text!r}")
        return known[text.strip().lower()]
    if kind is str:
        return text
    if issubclass(kind, Enum):
        allowed = [str(k.value) for k in kind]
        if text.strip() not in allowed:
            raise ValueError(f"{text!r} isn't one of these: {', '.join(allowed)}")
        return kind(text.strip())
    try:
        return kind(text.strip())
    except ValueError:
        raise ValueError(f"{text!r} isn't a {'whole number' if kind is int else 'number'}") from None


def set_property(session: EditSession, group: str | None, index: int, name: str, text: str) -> None:
    """Change one property to what somebody typed, as one step to undo. ``group`` is a list of the project, or None for itself."""
    project = session.project
    thing = getattr(project, group)[index] if group else project
    if not any(p.name == name and p.editable for p in properties(thing)):
        raise ValueError(f"{name} can't be changed here")
    if not group and name in _COLORS:
        return ColorEditor(session).set(**{_COLORS[name]: _parse(get_type_hints(ColorFilter)[_COLORS[name]], text)})
    value = _parse(get_type_hints(type(thing))[name], text)
    with session.change(f"Set {name} of {name_of(thing) if group else project.name}"):
        if group:
            getattr(project, group)[index] = replace(thing, **{name: value})  # checks the limits
        else:
            setattr(project, name, value)


def add_block(session: EditSession, block_id: str, template: str) -> None:
    """A new block that drops itself, as one step to undo."""
    with session.change(f"Add block {block_id}") as project:
        BlockEditor.create(session, block_id, template)
        project.add_loot_table(LootTable.block_self_drop(block_id))


def add_item(session: EditSession, item_id: str, template: str | None) -> None:
    ItemEditor.create(session, item_id, template)


NEW_PICTURE = "a new picture"


def look_choices(project: ModProject) -> list[str]:
    """What a block can look like: a picture to draw, or one of the mod's blocks."""
    return [NEW_PICTURE, *(b.block_id for b in project.blocks)]


def _new_picture(project: ModProject, name: str) -> str:
    """A name for a picture that nothing else uses yet, so that drawing on it changes nothing else."""
    taken = {t.texture_id for t in project.textures} | placeholders(project).keys()
    return next(n for n in chain([name], (f"{name}_{i}" for i in count(2))) if f"block/{n}" not in taken)


def add_look(session: EditSession, block_id: str, choice: str) -> None:
    """Another look for a block, next to the ones it has by chance."""
    look = LookEditor.open(session, block_id)
    if choice != NEW_PICTURE:
        return look.add(model=choice)
    return look.add(sides={"all": _new_picture(session.project, f"{block_id.rpartition(':')[2]}_look")})


SIDE_NAMES = {"up": "Top", "down": "Bottom", "north": "North", "south": "South", "west": "West", "east": "East"}


def draw_side(session: EditSession, block_id: str, side: str) -> None:
    """Give a side a picture of its own, which starts as a copy of what it shows now. One step to undo."""
    block = BlockEditor(session, block_id)
    if side in block.block.sides:
        return
    name = _new_picture(session.project, f"{block_id}_{SIDE_NAMES[side].lower()}")
    usual = TextureEditor.open(session, f"block/{block_id}")
    picture, drawn = usual.png(), usual.drawn
    with session.change(f"Draw side {side} of {block_id}"):
        block.set_sides(**{side: name})
        if drawn:
            TextureEditor.open(session, f"block/{name}").load(picture)
