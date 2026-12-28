"""Finds mistakes in a project before Minecraft does.

``validate(project)`` returns a list of problems. An error can't work: the build fails, or Minecraft crashes, rejects
the thing or quietly replaces it. A warning loads fine, but probably isn't what was meant.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, fields, is_dataclass
from difflib import get_close_matches
from functools import lru_cache
from itertools import product
from pathlib import Path
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from mcstudio.codegen.commands import RESERVED_NAMES, placeholders
from mcstudio.codegen import attachments, network, recipes, screens
from mcstudio.codegen.block_entity import RESERVED_FIELDS, vanilla_menu
from mcstudio.codegen.compat import PACK_VERSIONS, McVersion, packs_support
from mcstudio.codegen.nbt import check_snbt, write_nbt
from mcstudio.codegen.newer import loot_knows
from mcstudio.codegen.config import RESERVED_CONSTANTS, _constants
from mcstudio.codegen.entity import _TARGET_GOALS, _goal_fits, _java_base, is_mob
from mcstudio.codegen.java import to_pascal_case
from mcstudio.codegen.shaders import filter_shaders
from mcstudio.export.base import EXPORTERS, full_potion_id, leaves_folder
from mcstudio.model.attachment import AttachmentTarget
from mcstudio.model.block import Block, BlockEntity
from mcstudio.model.command import ArgumentType, CommandNode
from mcstudio.model.data import DataField, DataType
from mcstudio.model.structure import OPPOSITE, ProcessorKind, Structure, StructurePiece, parse_state
from mcstudio.model.terrain import DensityNode, NodeKind
from mcstudio.model.worldgen import FeatureType
from mcstudio.model.entity import AIGoalType, EntityBase, EntityType, MobCategory
from mcstudio.model.look import SIDES, BlockLook, LookVariant, parse_look_state
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootTable
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import (
    RECIPE_TYPES, BrewingRecipe, CustomRecipe, Recipe, ShapedRecipe, ShapelessRecipe, SmithingRecipe, StonecuttingRecipe,
)
from mcstudio.model.packet import PacketDirection
from mcstudio.model.screen import Screen, Widget, WidgetType
from mcstudio.texgen import placeholders as used_textures

ERROR, WARNING = "error", "warning"

_PATH = re.compile(r"[a-z0-9_./-]+")
_FULL_ID = re.compile(r"([a-z0-9_.-]+:)?[a-z0-9_./-]+")
# Windows can't make files with these names, or folders that end in a dot
_WINDOWS_NAME = re.compile(r"(^|[/:])(con|prn|aux|nul|com[1-9]|lpt[1-9])([./:]|$)|\./")
_COLOR = re.compile(r"#?[0-9a-fA-F]{6}")
_JAVA_NAME = re.compile(r"[A-Za-z_$][\w$]*", re.ASCII)
_JAVA_KEYWORDS = set(
    "abstract assert boolean break byte case catch char class const continue default do double else enum extends false "
    "final finally float for goto if implements import instanceof int interface long native new null package private "
    "protected public return short static strictfp super switch synchronized this throw throws transient true try void "
    "volatile while _".split()
)
_TAKEN_MOD_IDS = {"minecraft", "forge", "neoforge", "fabric", "quilt", "java"}

# The numbers each goal reads from its params. Tempt also reads an item
_GOAL_PARAMS = {
    AIGoalType.MELEE_ATTACK: {"speed"},
    AIGoalType.RANGED_ATTACK: {"speed", "interval", "range"},
    AIGoalType.WANDER_RANDOMLY: {"speed"},
    AIGoalType.LOOK_AT_PLAYER: {"distance"},
    AIGoalType.FLEE_ENTITY: {"distance", "speed", "target"},
    AIGoalType.NEAREST_ATTACKABLE_TARGET: {"target"},
    AIGoalType.FOLLOW_OWNER: {"speed", "start", "stop"},
    AIGoalType.PANIC: {"speed"},
    AIGoalType.BREED: {"speed"},
    AIGoalType.TEMPT: {"speed", "item"},
    AIGoalType.FOLLOW_PARENT: {"speed"},
    AIGoalType.LEAP_AT_TARGET: {"motion_y"},
}
_ATTACK_GOALS = {AIGoalType.MELEE_ATTACK, AIGoalType.RANGED_ATTACK, AIGoalType.LEAP_AT_TARGET}

_LOOT_TYPES = set(
    "empty chest command selector fishing entity archaeology gift barter advancement_reward advancement_entity "
    "advancement_location generic block".split()
)
_NEWER_LOOT_TYPES = {
    "1.20.5": set("equipment vault shearing block_use".split()),
    "1.21": set("enchanted_damage enchanted_item enchanted_location enchanted_entity hit_block".split()),
    "1.21.11": {"block_interact", "entity_interact"},
    "26.4": {"container_process"},
}
# What Minecraft knows while it rolls each type of table
_LOOT_WITH_TOOL = {"block", "fishing", "archaeology", "vault", "shearing", "advancement_location", "enchanted_item", "generic"}
_LOOT_WITH_KILLER = {"entity", "generic"}
_LOOT_LOOKS_AT = {
    LootCondition.MATCH_TOOL: "tool", LootCondition.SILK_TOUCH: "tool", LootCondition.WITHOUT_SILK_TOUCH: "tool",
    LootCondition.KILLED_BY_PLAYER: "player", LootCondition.RANDOM_CHANCE_WITH_LOOTING: "killer",
    LootFunction.APPLY_BONUS: "tool", LootFunction.COPY_NAME: "block_entity", LootFunction.LOOTING_ENCHANT: "killer",
}
_TOOL_CONDITIONS = {LootCondition.MATCH_TOOL, LootCondition.SILK_TOUCH, LootCondition.WITHOUT_SILK_TOUCH}

# Blocks that show something other than their model: chests, beds, signs, heads, water and so on
_DRAWN_BY_CODE = re.compile(
    r"(.*_)?chest|.*_bed|(.*_)?sign|(.*_)?skull|(?!piston).*_head|(.*_)?banner|(.*_)?shulker_box|(.*_)?air|conduit|decorated_pot|water|lava|light|barrier"
    r"|structure_void|moving_piston|end_portal|end_gateway"
)
_CLIMATE = ("temperature", "humidity", "continentalness", "erosion", "depth", "weirdness")


@dataclass(frozen=True)
class Problem:
    """One thing that is wrong, and where. ``where`` is empty when it is about the whole project."""
    severity: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.severity}: {self.where + ': ' if self.where else ''}{self.message}"


def validate(project: ModProject) -> list[Problem]:
    """Check a whole project. Errors come first."""
    # With text where a number belongs, the other checks can't tell anything useful
    if wrong_types := list(_wrong_types(project)):
        return wrong_types
    return sorted(_Validator(project).run(), key=lambda p: p.severity != ERROR)


def left_out(project: ModProject, loader: str) -> list[Problem]:
    """What an export can't hold, because it needs the mod's own code. Only data packs leave out recipes or parts of them."""
    if loader != "datapack":
        return []
    old = not McVersion(project.mc_version).at_least("1.20.5")
    found = []
    for recipe in project.recipes:
        where = f"recipe {recipe.recipe_id!r}"
        if isinstance(recipe, (BrewingRecipe, CustomRecipe)):
            found.append(Problem(WARNING, where, "isn't in the data pack, because this kind of recipe only works in a mod"))
        elif old and recipe.result_nbt:
            found.append(Problem(
                WARNING, where, f"makes a plain {recipe.result} in a data pack, because extra data needs a mod before Minecraft 1.20.5"))
    return found


@lru_cache
def _vanilla_groups() -> dict[str, dict[str, str]]:
    return json.loads(Path(__file__).with_name("vanilla_ids.json").read_text("utf-8"))


_ORE_GROUND = {"stone", "granite", "diorite", "andesite", "deepslate", "tuff"}


@lru_cache
def vanilla_noises() -> dict[str, list]:
    """Minecraft's own noises: the first octave and the amplitudes of each. They are the same in every version we know."""
    return json.loads(Path(__file__).with_name("vanilla_noises.json").read_text("utf-8"))


@lru_cache
def vanilla_names(kind: str, mc_version: str) -> frozenset[str]:
    """Minecraft's own names of a kind, without ``minecraft:``. Empty when that version's names aren't known.

    A version between two known ones gets the names of both, so nothing real is called a mistake.
    """
    groups = {tuple(versions.split()): names.split() for versions, names in _vanilla_groups()[kind].items()}
    known = sorted({v for versions in groups for v in versions}, key=lambda v: McVersion(v).key)
    wanted = McVersion(mc_version)
    older = [v for v in known if wanted.at_least(v)][-1:]
    newer = [v for v in known if McVersion(v).at_least(mc_version)][:1]
    if not older or not newer:
        return frozenset()
    return frozenset(n for versions, names in groups.items() if {*older, *newer} & {*versions} for n in names)


def block_states(project: ModProject, block_id: str) -> dict[str, list[str]] | None:
    """Everything the states of a block can be. None when nobody knows, such as for another mod's block."""
    namespace, _, name = block_id.rpartition(":")
    if namespace in ("", project.mod_id):
        return {}
    names = vanilla_names("block_state", project.mc_version)
    known = [s for s in names if s.partition("[")[0] == name]
    if namespace != "minecraft" or not names or len(known) > 1:  # two, when the versions around this one don't agree
        return None
    pairs = (part.partition("=") for part in known[0].partition("[")[2][:-1].split(";")) if known else ()
    return {key: values.split(",") for key, _, values in pairs}


_FILE_NAME = re.compile(r"[a-z0-9_.-]+(/[a-z0-9_.-]+)*")


def _repeated(values: Iterable) -> list:
    seen, repeated = set(), {}
    for value in values:
        if value in seen:
            repeated[value] = None
        seen.add(value)
    return list(repeated)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= sys.float_info.max


def _is_java_float(value) -> bool:
    return _is_number(value) and abs(value) < 3.4e38


def _is_whole_number(value) -> bool:
    """A number that fits in a Java int."""
    return isinstance(value, int) and not isinstance(value, bool) and -(2**31) <= value < 2**31


# What each type of data field accepts, and what to call it
_VALUES = {
    DataType.BOOLEAN: (lambda v: isinstance(v, bool), "true or false"),
    DataType.INTEGER: (_is_whole_number, "a whole number"),
    DataType.LONG: (lambda v: isinstance(v, int) and not isinstance(v, bool) and -(2**63) <= v < 2**63, "a whole number"),
    DataType.DECIMAL: (_is_java_float, "a number"),
    DataType.TEXT: (lambda v: isinstance(v, str), "text"),
    DataType.BLOCK_POS: (lambda v: isinstance(v, (list, tuple)) and len(v) == 3 and all(map(_is_whole_number, v)), "a position like [1, 64, 5]"),
}

# What each type in the model accepts, and what to call it
_PLAIN_TYPES = {
    str: (lambda v: isinstance(v, str), "text"),
    bool: (lambda v: isinstance(v, bool), "true or false"),
    int: (_is_whole_number, "a whole number"),
    float: (_is_java_float, "a number"),
    list: (lambda v: isinstance(v, (list, tuple)), "a list"),
    dict: (lambda v: isinstance(v, dict), "a set of names and values"),
}


def _wrong_types(project: ModProject) -> Iterator[Problem]:
    """Values that the model itself doesn't allow. Project files and editors can put anything in a field."""
    if isinstance(project.mod_id, str):
        try:
            project.__post_init__()
        except ValueError as error:
            yield Problem(ERROR, "", str(error))
    for name, hint in get_type_hints(ModProject).items():
        value = getattr(project, name)
        if get_origin(hint) is not list or not isinstance(value, (list, tuple)):
            yield from (Problem(ERROR, "", message) for message in _misfits(value, hint, name))
            continue
        expected = get_args(hint)[0]
        kinds = tuple(RECIPE_TYPES.values()) if expected is Recipe else expected
        for number, thing in enumerate(value, 1):
            fits = is_dataclass(thing) and isinstance(thing, kinds)
            # The first field of everything with an ID is that ID
            label = getattr(thing, fields(thing)[0].name) if fits and name != "event_handlers" else number
            where = f"{name.removesuffix('s').replace('entitie', 'entity').replace('_', ' ')} {label!r}"
            yield from (Problem(ERROR, where, message.strip()) for message in _misfits(thing, type(thing) if fits else kinds, ""))


def _show(value) -> str:
    try:
        text = repr(value)
    except ValueError:  # Python won't write out a number with thousands of digits
        return "a huge number"
    return text if len(text) <= 300 else f"{text[:60]}..."


def _misfits(value, hint, path: str) -> Iterator[str]:
    if isinstance(hint, tuple):
        yield f"{path} must be one of {', '.join(t.__name__ for t in hint)}, got {_show(value)}"
        return
    options = get_args(hint) if isinstance(hint, UnionType) else (hint,)
    if value is None and type(None) in options:
        return
    options = [o for o in options if o is not type(None)]
    if len(options) > 1:  # only config values can be one of several plain types
        if not _is_number(value) and not any(_PLAIN_TYPES[o][0](value) for o in options):
            yield f"{path} must be {' or '.join(_PLAIN_TYPES[o][1] for o in options)}, got {_show(value)}"
        return
    kind = get_origin(options[0]) or options[0]
    if is_dataclass(kind) and isinstance(value, kind):
        problems = [
            problem for name, field_hint in get_type_hints(kind).items()
            for problem in _misfits(getattr(value, name), field_hint, f"{path} {name}".strip())
        ]
        yield from problems
        if not problems and hasattr(value, "__post_init__"):
            # The model checks its limits only when something is made, and an editor can change it after that
            try:
                value.__post_init__()
            except ValueError as error:
                yield f"{path}: {error}" if path else str(error)
    elif kind not in _PLAIN_TYPES:
        if not isinstance(value, kind):
            yield f"{path} must be a {kind.__name__}, got {_show(value)}"
    elif not _PLAIN_TYPES[kind][0](value):
        yield f"{path} must be {_PLAIN_TYPES[kind][1]}, got {_show(value)}"
    elif kind is list:
        for number, thing in enumerate(value, 1):
            yield from _misfits(thing, get_args(options[0])[0], f"{path} {number}")
    elif kind is dict and get_args(options[0]):
        for key, thing in value.items():
            if not _PLAIN_TYPES[get_args(options[0])[0]][0](key):
                yield f"{path} must have text for every name, got {_show(key)}"
            yield from _misfits(thing, get_args(options[0])[1], f"{path} {key!r}")


class _Validator:
    def __init__(self, project: ModProject) -> None:
        self.project = project
        self.mc = McVersion(project.mc_version)
        self.problems: list[Problem] = []
        self.own = {
            "item": {i.item_id for i in project.items}
            | {b.block_id for b in project.blocks if b.has_block_item}
            | {f"{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)},
            "block": {b.block_id for b in project.blocks},
            "entity": {e.entity_id for e in project.entities},
            "advancement": {a.advancement_id for a in project.advancements},
            "biome": {b.biome_id for b in project.biomes},
            "item_tag": self._own_tags(project.items),
            "block_tag": self._own_tags(project.blocks),
            "sound": {s.sound_id for s in project.sounds},
            "potion": {p.potion_id for p in project.potions},
            "loot table": {t.table_id for t in project.loot_tables},
            "structure piece": {p.piece_id for p in project.structure_pieces},
            "structure pool": {p.pool_id for p in project.structure_pools},
            "processor list": {p.list_id for p in project.processor_lists},
        }

    def _own_tags(self, things: list) -> set[str]:
        prefix = f"{self.project.mod_id}:"
        return {t.removeprefix(prefix) for thing in things for t in thing.tags if t.startswith(prefix)}

    def run(self) -> list[Problem]:
        self._project()
        self._ids()
        self._java_names()
        for check in (
            self._blocks, self._items, self._entities, self._biomes, self._terrain, self._structures, self._recipes, self._recipe_types, self._loot_tables,
            self._potions, self._advancements, self._sounds, self._events, self._commands, self._attachments, self._packets, self._screens,
            self._textures, self._looks, self._shaders, self._config,
        ):
            check()
        return self.problems

    def error(self, where: str, message: str) -> None:
        self.problems.append(Problem(ERROR, where, message))

    def warn(self, where: str, message: str) -> None:
        self.problems.append(Problem(WARNING, where, message))

    # --- References ---

    def _reference(
        self, where: str, value: str, kind: str, *, what: str = "", tag: bool = False,
        own_only: bool = False, air: bool = True, report=None,
    ) -> None:
        """Check that an ID names something. ``own_only`` is for places where a short name always means this mod."""
        report = report or self.error
        name = f"{what} {value!r}" if what else repr(value)
        if not isinstance(value, str) or not _FULL_ID.fullmatch(value.removeprefix("#")):
            return report(where, f"{name} isn't a valid ID. IDs look like minecraft:stone, in lowercase and without spaces")
        if value.startswith("#"):
            if not tag:
                return report(where, f"{name} is a tag, but this needs a single {kind}")
            kind, value = f"{kind}_tag", value[1:]
        namespace, _, path = value.rpartition(":")
        mod_id, own = self.project.mod_id, self.own.get(kind, set())
        vanilla = vanilla_names(kind, self.project.mc_version)
        if namespace not in ("", "minecraft", mod_id):
            return None  # another mod's, which can't be looked up
        if path in own and namespace in ("", mod_id):
            return None
        if not air and value in ("air", "minecraft:air") and kind == "item":
            return report(where, f"{name} is nothing at all, and Minecraft doesn't allow that here")
        in_vanilla = namespace == "minecraft" or not (namespace or own_only)
        if in_vanilla and (path in vanilla or not vanilla):
            return None
        label = kind.replace("_", " ")
        if kind == "item" and path in self.own["block"] and namespace != "minecraft":
            return report(where, f"{name} is a block without an item, because its has_block_item is off")
        place = f"Minecraft {self.project.mc_version}" if namespace == "minecraft" else "this mod"
        if in_vanilla and not namespace:
            place += f" or Minecraft {self.project.mc_version}"
        article = "an" if label[0] in "aeiou" else "a"
        report(where, f"{name} isn't {article} {label} in {place}.{self._suggest(path, own, vanilla)}")
        return None

    def _suggest(self, path: str, own: set[str], vanilla: frozenset[str]) -> str:
        names = {**{v: f"minecraft:{v}" for v in vanilla}, **{o: f"{self.project.mod_id}:{o}" for o in own}}
        close = [path] if path in names else get_close_matches(path, sorted(names), n=1, cutoff=0.75)
        return f" Did you mean {names[close[0]]!r}?" if close else ""

    def _amount(self, where: str, what: str, low: int, high: int) -> None:
        if low > high:
            self.warn(where, f"{what} has a minimum of {low}, above its maximum of {high}")
        elif high < 1:
            self.warn(where, f"{what} is never above {high}, so it gives nothing")

    def _tags(self, where: str, tags: list[str], kind: str) -> None:
        for tag in tags:
            if tag.startswith("#"):
                self.error(where, f"tag {tag!r} shouldn't start with #. That is only for using a tag")
            elif not _FULL_ID.fullmatch(tag) or leaves_folder(tag):
                self.error(where, f"tag {tag!r} isn't a valid ID")
            elif _WINDOWS_NAME.search(tag):
                self.error(where, f"Windows can't make a file for tag {tag!r}. Pick another name")
            elif tag.rpartition(":")[0] in ("", "minecraft"):
                path, vanilla = tag.removeprefix("minecraft:"), vanilla_names(f"{kind}_tag", self.project.mc_version)
                if vanilla and path not in vanilla:
                    self.warn(where, f"Minecraft has no {kind} tag {tag!r}, so it does nothing.{self._suggest(path, set(), vanilla)}")

    # --- The project as a whole ---

    def _project(self) -> None:
        project = self.project
        if project.mod_id in _JAVA_KEYWORDS | _TAKEN_MOD_IDS:
            self.error("", f"mod ID {project.mod_id!r} is a word Java or a mod loader already uses. Pick another one")
        elif _WINDOWS_NAME.search(project.mod_id):
            self.error("", f"Windows can't make a folder called {project.mod_id!r}. Pick another mod ID")
        if not project.version.strip():
            self.error("", "the version is empty")
        elif re.search(r"[/\\]", project.version):
            self.error("", f"version {project.version!r} can't have slashes, because it is part of the mod's file name")
        elif not project.version[0].isdigit():
            self.warn("", f"version {project.version!r} doesn't start with a number, so Forge and NeoForge won't load the mod")
        if not packs_support(project.mc_version):
            self.error("", f"Minecraft {project.mc_version} isn't supported. It can be {PACK_VERSIONS}")
        elif not any(project.mc_version in getattr(e, "versions", ()) for e in EXPORTERS.values()):
            self.warn("", f"no mod loader export supports Minecraft {project.mc_version}, only the data and resource packs")

    def _ids(self) -> None:
        project = self.project
        groups = {
            "block": [b.block_id for b in project.blocks],
            "item": [i.item_id for i in project.items],
            "entity": [e.entity_id for e in project.entities],
            "biome": [b.biome_id for b in project.biomes],
            "structure": [s.structure_id for s in project.structures],
            "structure piece": [p.piece_id for p in project.structure_pieces],
            "structure pool": [p.pool_id for p in project.structure_pools],
            "processor list": [p.list_id for p in project.processor_lists],
            "recipe": [r.recipe_id for r in project.recipes],
            "recipe type": [t.type_id for t in project.recipe_types],
            "loot table": [t.table_id for t in project.loot_tables],
            "advancement": [a.advancement_id for a in project.advancements],
            "sound": [s.sound_id for s in project.sounds],
            "particle": [p.particle_id for p in project.particles],
            "potion": [p.potion_id for p in project.potions],
            "attachment": [a.attachment_id for a in project.attachments],
            "packet": [p.packet_id for p in project.packets],
            "screen": [s.screen_id for s in project.screens],
        }
        for kind, ids in groups.items():
            for repeat in _repeated(ids):
                self.error(f"{kind} {repeat!r}", "defined more than once")
            for thing_id in dict.fromkeys(ids):
                self._id(f"{kind} {thing_id!r}", thing_id)
        # Blocks with an item, items and spawn eggs all share Minecraft's item registry
        items = groups["item"] + [b.block_id for b in project.blocks if b.has_block_item]
        items += [f"{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)]
        for repeat in _repeated(items):
            if groups["item"].count(repeat) < 2 and groups["block"].count(repeat) < 2 and repeat in groups["item"] + groups["block"]:
                self.error(f"item {repeat!r}", "a block's item or a spawn egg already has this ID")

    def _id(self, where: str, thing_id: str) -> None:
        if not _PATH.fullmatch(thing_id):
            self.error(where, "the ID can only have a-z, 0-9, underscore, dot, slash and hyphen")
        elif leaves_folder(thing_id):
            self.error(where, "every part of the ID between slashes needs a name, and it can't be . or ..")
        elif _WINDOWS_NAME.search(thing_id):
            self.error(where, "Windows can't make a file with this name. Pick another ID")

    def _java_names(self) -> None:
        """Two IDs can differ and still turn into the same Java name, such as ``a-b`` and ``a_b``."""
        project = self.project
        classes = {
            "block": [("BLOCKS", ""), ("BLOCK_ITEMS", "")]
            + [(b.java_constant, b.block_id) for b in project.blocks]
            + [(f"{b.java_constant}_ITEM", b.block_id) for b in project.blocks if b.has_block_item],
            "item": [("ITEMS", "")] + [(i.java_constant, i.item_id) for i in project.items],
            "entity": [("ENTITY_TYPES", ""), ("SPAWN_EGGS", "")]
            + [(e.java_constant, e.entity_id) for e in project.entities]
            + [(f"{e.java_constant}_SPAWN_EGG", e.entity_id) for e in project.entities if is_mob(e)],
            "sound": [("SOUNDS", "")] + [(s.java_constant, s.sound_id) for s in project.sounds],
            "particle": [("PARTICLES", "")] + [(p.java_constant, p.particle_id) for p in project.particles],
            "potion": [("POTIONS", "")] + [(p.java_constant, p.potion_id) for p in project.potions],
            "recipe type": [("SERIALIZERS", ""), ("TYPES", ""), ("WITH_NBT", ""), ("SMITHING_WITH_NBT", "")]
            + [(n, t.type_id) for t in project.recipe_types for n in (t.java_constant, f"{t.java_constant}_SERIALIZER")],
            "attachment": [("ATTACHMENTS", "")] + [(a.java_constant, a.attachment_id) for a in project.attachments],
            "screen": [("MENUS", "")] + [(s.java_constant, s.screen_id) for s in project.screens],
            "biome": [(to_pascal_case(b.biome_id), b.biome_id) for b in project.biomes],
        }
        for kind, names in classes.items():
            owners: dict[str, str] = {}
            clashes = set()
            for name, thing_id in names:
                other = owners.setdefault(name, thing_id)
                if other != thing_id and (thing_id, other) not in clashes:
                    clashes.add((thing_id, other))
                    clash = f"{kind} {other!r}" if other else "a name the export uses itself"
                    self.error(f"{kind} {thing_id!r}", f"turns into the same Java name as {clash}. Rename one of them")
        self._java_classes()

    def _java_classes(self) -> None:
        """Every class a mod gets shares one folder, whatever it is for."""
        owners: dict[str, str] = {}
        for name, thing in dict.fromkeys(self.project.own_classes()):
            message = f"turns into the same Java name as {owners.setdefault(name, thing)}. Rename one of them"
            # Two of the same kind that clash were reported already
            if owners[name] != thing and Problem(ERROR, thing, message) not in self.problems:
                self.error(thing, message)

    def _data_fields(self, where: str, things: list[DataField], reserved: Iterable[str] = ()) -> None:
        for repeat in _repeated(f.java_name for f in things):
            self.error(where, f"has more than one field that Java would call {repeat!r}")
        for field in things:
            name = f"field {field.name!r}"
            if field.java_name in _JAVA_KEYWORDS or field.java_name in reserved:
                self.error(where, f"{name} has a name that Java or Minecraft already uses here. Pick another one")
            fits, kind = _VALUES[field.data_type]
            if field.data_type == DataType.BLOCK_POS:
                fits, kind = (lambda v: False), "left out, as a position always starts at 0 0 0"
            if field.default is not None and not fits(field.default):
                self.error(where, f"the default of {name} must be {kind}, got {field.default!r}")

    # --- Blocks, items and entities ---

    def _blocks(self) -> None:
        tables = {t.table_id for t in self.project.loot_tables}
        for block in self.project.blocks:
            where = f"block {block.block_id!r}"
            self._tags(where, block.tags, "block")
            if not block.requires_tool and any(t.removeprefix("minecraft:").startswith("needs_") for t in block.tags):
                self.warn(where, "has a tag for the tool level it needs, but requires_tool is off, so any tool works")
            for drop in block.drops:
                self._reference(where, drop.item_id, "item", what="drop", own_only=True)
                self._amount(where, f"the count of drop {drop.item_id!r}", drop.count_min, drop.count_max)
            if block.drops and f"blocks/{block.block_id}" in tables:
                self.warn(where, f"its drops are ignored, because loot table 'blocks/{block.block_id}' decides instead")
            self._sides(where, block.sides)
            if block.block_entity:
                self._block_entity(where, block.block_entity, screens.screen_of(self.project, block))

    def _block_entity(self, where: str, entity: BlockEntity, screen: Screen | None) -> None:
        self._data_fields(where, entity.fields, RESERVED_FIELDS)
        if not (entity.fields or entity.inventory_size or entity.tick_lines):
            self.warn(where, "its block entity does nothing. Give it fields, an inventory or tick_lines")
        if entity.synced and not entity.fields:
            self.warn(where, "its block entity is synced, but has no fields to send")
        if entity.inventory_size and not vanilla_menu(entity.inventory_size) and not screen:
            self.warn(
                where, f"no Minecraft screen shows {entity.inventory_size} slots, so only hoppers and code can reach them. "
                "Use 5 or a multiple of 9 up to 54, or give the block a screen",
            )

    def _items(self) -> None:
        for item in self.project.items:
            where = f"item {item.item_id!r}"
            self._tags(where, item.tags, "item")
            if item.is_tool and item.tool.durability < 1:
                self.warn(where, f"durability should be at least 1, got {item.tool.durability}")
            if item.is_tool and item.tool.enchantability is not None and item.tool.enchantability < 0:
                self.error(where, f"enchantability can't be negative, got {item.tool.enchantability}")
            if item.is_food:
                if item.food.nutrition < 0:
                    self.warn(where, f"nutrition shouldn't be negative, got {item.food.nutrition}")
                if item.food.eat_seconds <= 0:
                    self.warn(where, f"eat_seconds should be above 0, got {item.food.eat_seconds}")

    def _entities(self) -> None:
        for entity in self.project.entities:
            where = f"entity {entity.entity_id!r}"
            attributes = vanilla_names("attribute", self.project.mc_version)
            for attribute in entity.attributes:
                if attributes and attribute.attribute not in attributes | {"spawn_reinforcements_chance"}:
                    close = get_close_matches(attribute.attribute.split(".")[-1], sorted(attributes), n=1)
                    hint = f" Did you mean {close[0]!r}?" if close else ""
                    self.error(where, f"Minecraft {self.project.mc_version} has no attribute {attribute.attribute!r}.{hint}")
            for repeat in _repeated(a.attribute for a in entity.attributes):
                self.warn(where, f"sets {repeat!r} more than once, and only the last one counts")
            table = entity.loot_table_id
            if table and table.rpartition(":")[0] in ("", self.project.mod_id):
                own = {t.table_id for t in self.project.loot_tables}
                if (path := table.rpartition(":")[2]) not in own:
                    self.error(where, f"loot table {table!r} isn't in this mod.{self._suggest(path, own, frozenset())}")
                elif self.mc.at_least("26.4") and (asks := self._asks_too_much(LootTable("", "entity"), path)):
                    self.error(where, f"loot table {table!r} looks at the {asks}, but a mob's drops have none. "
                                      f"Minecraft {self.project.mc_version} doesn't open a world with that")
            for name in ("ambient_sound", "hurt_sound", "death_sound"):
                if sound := getattr(entity, name):
                    self._reference(where, sound, "sound", what=name)
            if entity.ambient_sound and not is_mob(entity):
                self.warn(where, "a living_entity never makes its ambient_sound. Only mobs do")
            self._goals(where, entity)
            if entity.spawn_rules:
                self._spawning(where, entity)

    def _goals(self, where: str, entity: EntityType) -> None:
        base = _java_base(entity)
        types = {g.goal_type for g in entity.goals if _goal_fits(g.goal_type, base)}
        if misfits := [g.goal_type.value for g in entity.goals if g.goal_type not in types]:
            self.warn(where, f"a {entity.base_class.value} can't use these goals, so they are left out: {', '.join(misfits)}")
        for goal in entity.goals:
            name = goal.goal_type.value
            if goal.goal_type not in types:
                continue
            known = _GOAL_PARAMS.get(goal.goal_type, set())
            for param, value in goal.params.items():
                if param not in known:
                    reads = f"It reads {', '.join(sorted(known))}" if known else "It has no settings"
                    self.warn(where, f"the {name} goal doesn't know {param!r}. {reads}")
                elif param == "item":
                    self._reference(where, value, "item", what="tempt item", tag=True, air=False)
                elif param == "target":
                    self._reference(where, value, "entity", what=f"target of the {name} goal")
                elif not _is_number(value):
                    self.error(where, f"{param} of the {name} goal must be a number, got {value!r}")
                elif param == "interval" and not (_is_whole_number(value) and value > 0):
                    self.error(where, f"interval of the {name} goal must be a whole number above 0, got {value}")
        if types & _ATTACK_GOALS and not types & _TARGET_GOALS:
            self.warn(where, "can attack but never picks a target. Add a hurt_by_target or nearest_attackable_target goal")

    def _spawning(self, where: str, entity: EntityType) -> None:
        rules = entity.spawn_rules
        if not is_mob(entity):
            return self.warn(where, "a living_entity never spawns naturally, so its spawn rules are ignored")
        if rules.category == MobCategory.MISC:
            self.warn(where, "the misc category never spawns naturally. Pick another one")
        if rules.weight < 0:
            self.error(where, f"spawn weight can't be negative, got {rules.weight}")
        elif rules.weight == 0:
            self.warn(where, "spawn weight is 0, so it never spawns")
        if rules.min_group < 1:
            self.error(where, f"spawn groups need at least 1 mob, got {rules.min_group}")
        if rules.min_group > rules.max_group:
            self.error(where, f"spawn group minimum {rules.min_group} is above its maximum {rules.max_group}")
        for biome in rules.biomes:
            self._reference(where, biome, "biome", what="spawn biome", tag=True)
        for block in rules.blocks:
            self._reference(where, block, "block", what="spawn block", tag=True)
        if rules.blocks and entity.base_class == EntityBase.WATER_ANIMAL:
            self.warn(where, "spawns in water, so there is never one of its spawn blocks below it")
        for name, low, high, lowest, highest in (
            ("light", rules.min_light, rules.max_light, 0, 15), ("height", rules.min_y, rules.max_y, -64, 319),
        ):
            low, high = lowest if low is None else low, highest if high is None else high
            if low > high:
                self.error(where, f"spawns at a {name} from {low} to {high}, which is never")
            elif name == "light" and not lowest <= low <= high <= highest:
                self.error(where, f"spawn {name} must be {lowest} to {highest}, got {low} to {high}")
        return None

    # --- World generation ---

    def _biomes(self) -> None:
        climates: dict[tuple, str] = {}
        features: dict[str, tuple[dict, str]] = {}
        for biome in self.project.biomes:
            where = f"biome {biome.biome_id!r}"
            for name in ("sky_color", "fog_color", "water_color", "water_fog_color", "grass_color", "foliage_color"):
                color = getattr(biome, name)
                if color is not None and not _COLOR.fullmatch(color):
                    self.error(where, f"{name} {color!r} isn't a color. Colors look like #78A7FF")
            for name in _CLIMATE:
                if not -2 <= getattr(biome, name) <= 2:
                    self.warn(where, f"{name} {getattr(biome, name)} is outside -2 to 2, so the map uses the nearest end")
            twin = climates.setdefault(tuple(getattr(biome, name) for name in _CLIMATE), biome.biome_id)
            if twin != biome.biome_id:
                self.warn(where, f"has the same climate as biome {twin!r}, so the export moves it to a nearby one")
            for repeat in _repeated(self._full_id(e, "entity") for e in biome.spawn_costs):
                self.error(where, f"has two spawn costs for {repeat!r}, once by its short name. Leave one out")
            for entity, cost in biome.spawn_costs.items():
                self._reference(where, entity, "entity", what="spawn cost")
                if set(cost) != {"energy_budget", "charge"} or not all(map(_is_number, cost.values())):
                    self.error(where, f"the spawn cost of {entity!r} needs two numbers, energy_budget and charge")
            for feature in biome.features:
                definition = feature.to_dict()
                first, owner = features.setdefault(feature.feature_id, (definition, biome.biome_id))
                if first is definition:
                    self._feature(feature)
                elif first != definition:
                    self.error(
                        f"feature {feature.feature_id!r}",
                        f"biomes {owner!r} and {biome.biome_id!r} define it differently. Give one of them another ID",
                    )

    def _terrain(self) -> None:
        terrain, where = self.project.terrain, "terrain"
        if terrain is None:
            return
        if not self.project.biomes:
            self.warn(where, "does nothing yet. The mod only gets a dimension of its own once it has a biome")
        for kind, names in (("node", [n.node_id for n in terrain.nodes]), ("noise", [n.noise_id for n in terrain.noises])):
            for repeat in _repeated(names):
                self.error(where, f"has more than one {kind} called {repeat!r}")
        if not -64 <= terrain.sea_level <= 320:
            self.error(where, f"sea_level must be -64 to 320, got {terrain.sea_level}")
        for what in ("block", "fluid", "top_block", "under_block"):
            self._reference(where, getattr(terrain, what), "block", what=what)
        if terrain.fluid not in ("minecraft:water", "minecraft:lava", "minecraft:air", "water", "lava", "air"):
            self.warn(where, f"fluid is {terrain.fluid!r}, which isn't a fluid, so the sea is solid")
        for noise in terrain.noises:
            if not noise.amplitudes or not all(map(_is_number, noise.amplitudes)):
                self.error(where, f"noise {noise.noise_id!r} needs a list of numbers as its amplitudes")
            if not -32 <= noise.first_octave <= 32:
                self.error(where, f"first_octave of noise {noise.noise_id!r} must be -32 to 32, got {noise.first_octave}")
        for source, user in [(terrain.output, "output"), *((n.input(i), f"node {n.node_id!r}") for n in terrain.nodes for i in n.kind.inputs)]:
            if isinstance(source, str) and terrain.get_node(source) is None:
                self.error(where, f"{user} is connected to {source!r}, which doesn't exist")
            elif not isinstance(source, str) and not (_is_number(source) and abs(source) <= 1_000_000):
                self.error(where, f"{user} needs a node or a number from -1000000 to 1000000, got {_show(source)}")
        circles = set()
        for node in terrain.nodes:
            try:
                terrain.used_by(node.node_id)
            except ValueError as error:
                circle = str(error).removeprefix("goes round in a circle: ").split(" -> ")
                if frozenset(circle) not in circles:
                    circles.add(frozenset(circle))
                    self.error(where, str(error))
            self._density_node(f"terrain node {node.node_id!r}", node)
        if circles:
            return
        used = terrain.used_by(terrain.output)
        for node in terrain.nodes:
            if node.node_id not in used:
                self.warn(where, f"node {node.node_id!r} isn't connected to the output, so it does nothing")
            if node.kind in (NodeKind.FLAT_CACHE, NodeKind.CACHE_2D) and (tall := terrain.changes_with_height(node.input("input"))):
                message = f"node {node.node_id!r} remembers one value for all heights, but {tall!r} changes with height"
                if node.kind == NodeKind.FLAT_CACHE:
                    self.warn(where, message)
                else:  # which height it remembers depends on what uses it, and sometimes it doesn't remember at all
                    self.error(where, f"{message}. Use a flat_cache, which always takes the value at height 0, or no cache")
        ground = terrain.block.removeprefix("minecraft:")
        if ground in vanilla_names("block", self.project.mc_version) - _ORE_GROUND and terrain.get_node(terrain.output):
            if any(f.feature_type == FeatureType.ORE for b in self.project.biomes for f in b.features):
                self.warn(where, f"Minecraft only puts ores in stone, so there won't be any in ground made of {terrain.block!r}")
        if _is_number(terrain.output):
            self.warn(where, f"the output is the plain number {terrain.output}, so the world is all {'ground' if terrain.output > 0 else 'air or sea'}")

    def _density_node(self, where: str, node: DensityNode) -> None:
        for name in node.kind.settings:
            value = node.setting(name)
            if name == "noise":
                mod = f"{self.project.mod_id}:"
                own = isinstance(value, str) and self.project.terrain.get_noise(value.removeprefix(mod))
                known = {f"minecraft:{n}" for n in vanilla_noises()}
                if not isinstance(value, str) or not own and f"minecraft:{value.removeprefix('minecraft:')}" not in known and (
                    ":" not in value or value.startswith(("minecraft:", mod))
                ):
                    self.error(where, f"there is no noise {value!r}")
            elif name == "points":
                self._spline(where, value)
            elif name in ("from_y", "to_y"):
                if not _is_whole_number(value) or not -4064 <= value <= 4062:
                    self.error(where, f"{name} must be a whole number from -4064 to 4062, got {_show(value)}")
            elif not _is_number(value) or abs(value) > 1_000_000:
                self.error(where, f"{name} must be a number from -1000000 to 1000000, got {_show(value)}")
        if node.kind == NodeKind.Y_GRADIENT and node.setting("from_y") == node.setting("to_y"):
            self.error(where, "from_y and to_y are the same, so there is nothing between them")
        if node.kind == NodeKind.CLAMP and all(_is_number(node.setting(n)) for n in ("min", "max")) and node.setting("min") > node.setting("max"):
            self.error(where, "min is above max")

    def _spline(self, where: str, points) -> None:
        if not isinstance(points, (list, tuple)) or not points or not all(
            isinstance(p, (list, tuple)) and len(p) == 3 and all(map(_is_java_float, p)) for p in points
        ):
            self.error(where, "points must be a list of [input, output, slope], all numbers")
        elif any(a[0] >= b[0] for a, b in zip(points, points[1:])):
            self.error(where, "the points must go from the lowest input to the highest")

    def _structures(self) -> None:
        project = self.project
        for listed in project.processor_lists:
            where = f"processor list {listed.list_id!r}"
            for processor in listed.processors:
                if not 0 <= processor.chance <= 1:
                    self.error(where, f"chance must be 0 to 1, got {processor.chance}")
                if processor.kind == ProcessorKind.REPLACE:
                    self._reference(where, processor.block, "block", what="block")
                    self._state(where, processor.into)
        for piece in project.structure_pieces:
            self._piece(piece)
        for pool in project.structure_pools:
            where = f"structure pool {pool.pool_id!r}"
            if not pool.entries:
                self.warn(where, "has no pieces, so nothing is ever built from it")
            self._part(where, pool.fallback, "structure pool", "fallback")
            for entry in pool.entries:
                if not 1 <= entry.weight <= 150:
                    self.error(where, f"the weight of {entry.piece or 'nothing'!r} must be 1 to 150, got {entry.weight}")
                if entry.piece:
                    self._part(where, entry.piece, "structure piece", "piece")
                if entry.processors:
                    self._part(where, entry.processors, "processor list", "processors")
        for structure in project.structures:
            self._structure(structure)

    def _part(self, where: str, name: str, kind: str, what: str) -> None:
        """One of Minecraft's own or another mod's pools and pieces can't be looked up, so only the short names can."""
        path = name.removeprefix(f"{self.project.mod_id}:")
        if ":" in path or path in self.own[kind] or kind == "structure pool" and path == "empty":
            if not _FULL_ID.fullmatch(name):
                self.error(where, f"{what} {name!r} isn't a valid ID")
            return
        self.error(where, f"{what} {name!r} isn't a {kind} in this mod.{self._suggest(path, self.own[kind], frozenset())}")

    def _state(self, where: str, state: str) -> None:
        try:
            block = parse_state(state)[0]
        except ValueError as error:
            self.error(where, str(error))
        else:
            self._reference(where, block, "block", what="block")

    def _piece(self, piece: StructurePiece) -> None:
        where = f"structure piece {piece.piece_id!r}"
        if not all(1 <= side <= 128 for side in piece.size):
            return self.error(where, f"every side has to be 1 to 128 blocks, and it is {' by '.join(map(str, piece.size))}")
        for place in dict.fromkeys([*piece.blocks, *piece.block_data]):
            if not re.fullmatch(r"\d{1,3} \d{1,3} \d{1,3}", place):
                self.error(where, f"{place!r} isn't a place. Places look like '0 1 2'")
            elif not piece.contains(*map(int, place.split())):
                self.error(where, f"the block at {place} is outside of the piece")
        for state in dict.fromkeys(piece.blocks.values()):
            self._state(where, state)
        for place, data in piece.block_data.items():
            if place not in piece.blocks:
                self.warn(where, f"has saved data at {place}, where there is no block")
            table = data.get("LootTable")
            if table is not None and (not isinstance(table, str) or not _FULL_ID.fullmatch(table)):
                self.error(where, f"the loot table at {place} isn't a valid ID: {_show(table)}")
            elif table is not None:
                self._part(where, table if ":" in table else f"{self.project.mod_id}:{table}", "loot table", "loot table")
            try:
                write_nbt(data)
            except (ValueError, TypeError, AttributeError) as error:
                self.error(where, f"Minecraft can't save the data at {place}: {error}")
        for repeat in _repeated((j.x, j.y, j.z) for j in piece.jigsaws):
            self.error(where, f"has two jigsaws at {' '.join(map(str, repeat))}")
        for jigsaw in piece.jigsaws:
            at = f"{jigsaw.x} {jigsaw.y} {jigsaw.z}"
            if not piece.contains(jigsaw.x, jigsaw.y, jigsaw.z):
                self.error(where, f"the jigsaw at {at} is outside of the piece")
            for what in ("name", "target"):
                if not _FULL_ID.fullmatch(getattr(jigsaw, what)):
                    self.error(where, f"the {what} of the jigsaw at {at} isn't a valid ID: {getattr(jigsaw, what)!r}")
            self._state(where, jigsaw.turns_into)
            self._part(where, jigsaw.pool, "structure pool", f"the jigsaw at {at} has pool")
            self._can_connect(where, at, jigsaw)
        return None

    def _can_connect(self, where: str, at: str, jigsaw) -> None:
        pools = {p.pool_id: p for p in self.project.structure_pools}
        pieces = {p.piece_id: p for p in self.project.structure_pieces}
        prefix = f"{self.project.mod_id}:"
        pool = pools.get(jigsaw.pool.removeprefix(prefix))
        if pool is None or not any(e.piece for e in pool.entries):
            return
        options = [pieces.get(e.piece.removeprefix(prefix)) for e in pool.entries if e.piece]
        if None in options:
            return  # one that can't be looked up, or that is reported already

        def fits(other) -> bool:
            # Pieces turn, so a jigsaw facing sideways can meet any other that does
            upright = {"up", "down"} & {jigsaw.facing, other.facing}
            same = jigsaw.target.removeprefix("minecraft:") == other.name.removeprefix("minecraft:")
            return same and (not upright or jigsaw.facing == OPPOSITE[other.facing])

        if not any(fits(j) for piece in options for j in piece.jigsaws):
            self.warn(where, f"no piece in {jigsaw.pool!r} has a jigsaw named {jigsaw.target!r} that fits the one at {at}, "
                             "so nothing is ever built there")

    def _structure(self, structure: Structure) -> None:
        where = f"structure {structure.structure_id!r}"
        self._part(where, structure.start_pool, "structure pool", "start_pool")
        biomes = structure.biomes or [b.biome_id for b in self.project.biomes]
        if not biomes:
            self.warn(where, "is in no biome, so it is never built. Give it biomes, such as '#minecraft:is_forest'")
        for biome in structure.biomes:
            self._reference(where, biome, "biome", what="biome", tag=True)
            if biome.startswith("#") and len(structure.biomes) > 1:
                self.error(where, f"has the tag {biome!r} next to other biomes. A tag has to stand alone")
        steps = 20 if self.mc.at_least("1.20.3") else 7
        if not 0 <= structure.steps <= steps:
            self.error(where, f"steps must be 0 to {steps}, got {structure.steps}")
        if not 0 <= structure.separation < structure.spacing <= 4096:
            self.error(where, f"spacing must be above separation and at most 4096, got {structure.spacing} and {structure.separation}")
        elif structure.spacing < 4:
            self.warn(where, f"with a spacing of {structure.spacing} there is one almost everywhere, which makes worlds slow to load")
        # Room for the land around it comes on top
        reach = 128 if structure.terrain == "none" else 116
        if not 1 <= structure.max_distance <= reach:
            self.error(where, f"max_distance must be 1 to {reach}, got {structure.max_distance}")
        if structure.terrain == "encapsulate" and not self.mc.at_least("1.21"):
            self.error(where, "terrain 'encapsulate' needs Minecraft 1.21 or newer")
        if not -2032 <= structure.height <= 2031:
            self.error(where, f"height must be -2032 to 2031, got {structure.height}")
        elif structure.underground and not -64 <= structure.height < 320:
            self.warn(where, f"height {structure.height} is outside of the world, which goes from -64 to 319")

    def _feature(self, feature) -> None:
        where, placement = f"feature {feature.feature_id!r}", feature.placement
        self._id(where, feature.feature_id)
        self._reference(where, feature.block, "block", what="block")
        if not 0 <= placement.count <= 256:
            self.error(where, f"count must be 0 to 256, got {placement.count}")
        if placement.rarity is not None and placement.rarity < 1:
            self.error(where, f"rarity must be at least 1, got {placement.rarity}")
        for height in (placement.height_min, placement.height_max):
            if not -2032 <= height <= 2031:
                self.error(where, f"height {height} is outside what Minecraft allows, -2032 to 2031")
        if placement.height_min > placement.height_max:
            self.warn(where, f"height_min {placement.height_min} is above height_max {placement.height_max}, "
                             f"so Minecraft puts all of them at {placement.height_min}")

    # --- Recipes ---

    def _full_id(self, thing_id: str, kind: str = "item") -> str:
        """The one full ID for something with a short name too, so that two can be compared."""
        prefix = "#" if thing_id.startswith("#") else ""
        name = thing_id.removeprefix("#")
        if ":" not in name:
            name = f"{self.project.mod_id if name in self.own[kind + '_tag' if prefix else kind] else 'minecraft'}:{name}"
        return prefix + name

    def _max_stack(self, item_id: str) -> int:
        if item_id.rpartition(":")[0] in ("", self.project.mod_id):
            item = self.project.get_item(item_id.rpartition(":")[2])
            if item:
                return 1 if item.is_tool else item.max_stack_size
        return 64

    def _recipes(self) -> None:
        makes: dict[tuple, str] = {}
        for recipe in self.project.recipes:
            where = f"recipe {recipe.recipe_id!r}"
            if isinstance(recipe, ShapedRecipe):
                ingredients = list(recipe.key.values())
                self._pattern(where, recipe)
            elif isinstance(recipe, ShapelessRecipe):
                ingredients = recipe.ingredients
            elif isinstance(recipe, SmithingRecipe):
                ingredients = [recipe.template, recipe.base, recipe.addition]
            elif isinstance(recipe, CustomRecipe):
                ingredients = recipe.ingredients
                self._custom_recipe(where, recipe)
            elif isinstance(recipe, BrewingRecipe):
                self._brewing(where, recipe, makes)
                continue
            else:
                ingredients = [recipe.ingredient]
            for ingredient in dict.fromkeys(ingredients):
                self._reference(where, ingredient, "item", what="ingredient", tag=True, air=False)
            self._reference(where, recipe.result, "item", what="result", air=False)

            count, most = getattr(recipe, "count", 1), self._max_stack(recipe.result)
            if not 1 <= count <= most:
                report = self.error if count < 1 or self.mc.at_least("1.20.5") else self.warn
                report(where, f"makes {count} of {recipe.result!r}, but it should be 1 to {most}, the size of a stack")
            if recipe.result_nbt:
                self._nbt(where, "the nbt of the result", recipe.result_nbt)
            if getattr(recipe, "cooking_time", 1) < 1:
                self.warn(where, f"cooking_time should be at least 1, got {recipe.cooking_time}")
            if getattr(recipe, "experience", 0) < 0:
                self.warn(where, f"experience shouldn't be negative, got {recipe.experience}")

            # A stonecutter offers a choice, so there only the same result clashes
            uses = self._grid(recipe) if isinstance(recipe, ShapedRecipe) else tuple(map(self._full_id, ingredients))
            if isinstance(recipe, ShapelessRecipe):
                uses = tuple(sorted(uses))
            elif isinstance(recipe, StonecuttingRecipe):
                uses += (self._full_id(recipe.result),)
            kind = recipe.type_id if isinstance(recipe, CustomRecipe) else recipe.recipe_type()
            other = makes.setdefault((kind, uses), recipe.recipe_id)
            if other != recipe.recipe_id:
                self.warn(where, f"uses the same ingredients as recipe {other!r}, so only one of them works")

    def _custom_recipe(self, where: str, recipe: CustomRecipe) -> None:
        kind = self.project.get_recipe_type(recipe.type_id)
        if kind is None:
            self.error(where, f"the project has no recipe type {recipe.type_id!r}")
            return
        if not 1 <= len(recipe.ingredients) <= kind.inputs:
            self.error(where, f"has {len(recipe.ingredients)} ingredients, but {kind.type_id!r} takes 1 to {kind.inputs}")
        fields = {f.name: f for f in kind.fields}
        for name, value in recipe.values.items():
            if name not in fields:
                self.error(where, f"sets {name!r}, but recipe type {kind.type_id!r} has no field with that name")
            elif not (check := _VALUES[fields[name].data_type])[0](value):
                self.error(where, f"{name!r} must be {check[1]}, got {_show(value)}")

    def _recipe_types(self) -> None:
        used = {r.type_id for r in self.project.recipes if isinstance(r, CustomRecipe)}
        for kind in self.project.recipe_types:
            where = f"recipe type {kind.type_id!r}"
            self._data_fields(where, kind.fields, recipes.RESERVED_FIELDS)
            if kind.inputs < 1:
                self.error(where, f"needs at least 1 input, got {kind.inputs}")
            if len(kind.fields) > recipes.MAX_FIELDS:
                self.error(where, f"has {len(kind.fields)} fields, but Minecraft can read at most {recipes.MAX_FIELDS}")
            if kind.type_id not in used:
                self.warn(where, "no recipe uses it, so its machine can't make anything")

    def _brewing(self, where: str, recipe: BrewingRecipe, makes: dict) -> None:
        self._reference(where, recipe.ingredient, "item", what="ingredient", air=False)
        for what in ("base", "result"):
            self._reference(where, getattr(recipe, what), "potion", what=what)
        base, item, result = (full_potion_id(self.project, recipe.base), self._full_id(recipe.ingredient),
                              full_potion_id(self.project, recipe.result))
        if base == result:
            self.warn(where, "brews a potion into itself")
        other = makes.setdefault(("brewing", base, item), recipe.recipe_id)
        if other != recipe.recipe_id:
            self.warn(where, f"uses the same ingredients as recipe {other!r}, so only one of them works")

    def _potions(self) -> None:
        brewed = {full_potion_id(self.project, r.result) for r in self.project.recipes if isinstance(r, BrewingRecipe)}
        for potion in self.project.potions:
            where = f"potion {potion.potion_id!r}"
            for effect in potion.effects:
                self._reference(where, effect.effect, "effect", what="effect")
            for repeat in _repeated(e.effect.removeprefix("minecraft:") for e in potion.effects):
                self.warn(where, f"has effect {repeat!r} more than once, and players only get the strongest one")
            if f"{self.project.mod_id}:{potion.potion_id}" not in brewed:
                self.warn(where, "no brewing recipe makes it, so players only find it in creative mode or by commands")

    def _pattern(self, where: str, recipe: ShapedRecipe) -> None:
        used = set("".join(recipe.pattern)) - {" "}
        if not used:
            self.error(where, "the pattern is empty, which crashes the server")
        if len({len(row) for row in recipe.pattern}) > 1:
            self.error(where, "every row of the pattern must be the same width. Fill gaps with spaces")
        for symbol in sorted(used - set(recipe.key)):
            self.error(where, f"the pattern uses {symbol!r}, but the key doesn't say what it is")
        for symbol in recipe.key:
            if len(symbol) != 1 or symbol == " ":
                self.error(where, f"key {symbol!r} must be a single character other than a space")
            elif symbol not in used:
                self.error(where, f"the key has {symbol!r}, but the pattern never uses it")

    def _grid(self, recipe: ShapedRecipe) -> tuple:
        """The pattern with IDs in place of symbols, without empty edges. A mirrored recipe counts as the same."""
        width = max(map(len, recipe.pattern))
        rows = [[self._full_id(recipe.key.get(s, s)) if s != " " else "" for s in row.ljust(width)] for row in recipe.pattern]
        for _ in range(4):  # trim one side, then turn the grid
            while rows and not any(rows[0]):
                rows.pop(0)
            rows = [list(row) for row in zip(*rows)][::-1]
        return min(tuple(map(tuple, rows)), tuple(tuple(reversed(row)) for row in rows))

    # --- Loot tables and advancements ---

    def _loot_tables(self) -> None:
        types = _LOOT_TYPES.union(*(names for since, names in _NEWER_LOOT_TYPES.items() if self.mc.at_least(since)))
        for table in self.project.loot_tables:
            where = f"loot table {table.table_id!r}"
            if table.table_type not in types:
                self.warn(where, f"{table.table_type!r} isn't a type of loot table. Most are block, entity or chest")
            for folder, kind in (("blocks/", "block"), ("entities/", "entity")):
                thing = table.table_id.removeprefix(folder)
                if thing != table.table_id and thing not in self.own[kind]:
                    self.warn(where, f"this mod has no {kind} {thing!r}, so nothing uses it")
            for number, pool in enumerate(table.pools, 1):
                if pool.rolls_max > 0 or pool.bonus_rolls <= 0:  # with bonus rolls, luck can still give something
                    self._amount(where, f"the roll count of pool {number}", pool.rolls_min, pool.rolls_max)
                if not pool.entries:
                    self.warn(where, f"pool {number} is empty, so it gives nothing")
                self._conditions(where, table, f"pool {number}", pool)
                for entry in pool.entries:
                    empty = entry.entry_type == LootEntryType.EMPTY
                    what = "an empty entry" if empty else repr(entry.item_id)
                    self._loot_entry(where, table, entry)
                    if not empty:
                        self._amount(where, f"the count of {what}", entry.count_min, entry.count_max)
                    if entry.weight < 1:
                        self.warn(where, f"{what} has weight {entry.weight}, so it is never picked")
                    self._conditions(where, table, what, entry)
                    self._functions(where, what, entry)

    def _loot_entry(self, where: str, table: LootTable, entry: LootEntry) -> None:
        name = entry.item_id.removeprefix("#")
        full = name if ":" in name else f"{self.project.mod_id}:{name}"
        match entry.entry_type:
            case LootEntryType.ITEM:
                self._reference(where, entry.item_id, "item", own_only=True)
            case LootEntryType.TAG:
                self._reference(where, f"#{full}", "item", what="tag", tag=True)
            case LootEntryType.TABLE:
                namespace, _, path = full.rpartition(":")
                own = {t.table_id for t in self.project.loot_tables}
                own |= {f"blocks/{b.block_id}" for b in self.project.blocks if b.drops}
                if not _FULL_ID.fullmatch(name):
                    self.error(where, f"loot table {entry.item_id!r} isn't a valid ID")
                elif namespace == self.project.mod_id and path not in own:
                    self.error(where, f"loot table {entry.item_id!r} isn't in this mod.{self._suggest(path, own, frozenset())}")
                elif asks := self._asks_too_much(table, path) if namespace == self.project.mod_id and self.mc.at_least("26.4") else None:
                    self.error(where, f"uses loot table {entry.item_id!r}, which looks at the {asks}, but a {table.table_type} table has "
                                      f"none. Minecraft {self.project.mc_version} doesn't open a world with that")
                elif path in self._loops_back(table) and namespace == self.project.mod_id:
                    self.error(where, f"uses loot table {entry.item_id!r}, which leads back to this one and never ends")

    def _asks_too_much(self, user: LootTable, table_id: str, seen: frozenset[str] = frozenset()) -> str | None:
        """What a table that ``user`` leads to asks for and ``user`` can't tell it. In its own places it may well know."""
        table = next((t for t in self.project.loot_tables if t.table_id == table_id), None)
        if table is None or table_id in seen:
            return None
        for part in (part for pool in table.pools for part in (pool, *pool.entries)):
            for used in (*part.conditions, *getattr(part, "functions", ())):
                thing = _LOOT_LOOKS_AT.get(used)
                if thing in loot_knows(table.table_type) - loot_knows(user.table_type):
                    return thing.replace("_", " ")
        inside = (e.item_id.removeprefix(f"{self.project.mod_id}:") for p in table.pools for e in p.entries if e.entry_type == LootEntryType.TABLE)
        return next((found for i in inside if (found := self._asks_too_much(user, i, seen | {table_id}))), None)

    def _loops_back(self, table: LootTable) -> set[str]:
        """The tables from which you get back to this one, itself included."""
        prefix = f"{self.project.mod_id}:"
        uses = {
            t.table_id: {
                e.item_id.removeprefix(prefix) for p in t.pools for e in p.entries if e.entry_type == LootEntryType.TABLE
            } for t in self.project.loot_tables
        }
        found = {table.table_id}
        while more := {t for t, used in uses.items() if used & found} - found:
            found |= more
        return found

    def _nbt(self, where: str, what: str, nbt) -> None:
        try:
            if not isinstance(nbt, str):
                raise ValueError("it isn't text")
            check_snbt(nbt)
        except ValueError as e:
            self.error(where, f"{what} must be text like {{Charge:5}}, got {nbt!r}: {e}")

    def _functions(self, where: str, what: str, entry: LootEntry) -> None:
        used = {f.value for f in entry.functions}
        for name in entry.function_params:
            if name not in used:
                self.warn(where, f"{what} has settings for {name!r}, but doesn't have that function")
        for function in dict.fromkeys(entry.functions):
            settings = entry.function_params.get(function.value) or {}
            if function == LootFunction.SET_NBT:
                self._nbt(where, f"the nbt of {what}", settings.get("nbt", "{}"))
            elif function == LootFunction.EXPLORATION_MAP:
                if entry.entry_type == LootEntryType.ITEM and entry.item_id != "minecraft:map":
                    self.warn(where, f"{what} has exploration_map, but only minecraft:map can become a map")
                zoom = settings.get("zoom", 2)
                if not _is_whole_number(zoom) or not 0 <= zoom <= 4:
                    self.error(where, f"the zoom of the map must be 0 to 4, got {zoom!r}")
            elif function == LootFunction.LOOTING_ENCHANT:
                low, high = settings.get("min", 0), settings.get("max", 1)
                if not _is_number(low) or not _is_number(high):
                    self.error(where, f"looting_enchant of {what} needs numbers for min and max, got {low!r} and {high!r}")
                elif low > high:
                    self.warn(where, f"looting_enchant of {what} has a min of {low} above its max of {high}")
            elif function == LootFunction.ENCHANT_RANDOMLY:
                enchantments = settings.get("enchantments", [])
                if not isinstance(enchantments, (list, tuple)) or not all(isinstance(e, str) for e in enchantments):
                    self.error(where, f"the enchantments of {what} must be a list of IDs, got {enchantments!r}")

    def _conditions(self, where: str, table: LootTable, what: str, part) -> None:
        params, used = part.condition_params or {}, {c.value for c in part.conditions}
        for name in params:
            if name not in used:
                self.warn(where, f"{what} has settings for {name!r}, but doesn't have that condition")
        for condition in dict.fromkeys(part.conditions):
            settings = params.get(condition.value) or {}
            if condition in _TOOL_CONDITIONS and table.table_type not in _LOOT_WITH_TOOL:
                self.warn(where, f"{what} checks the tool with {condition.value}, but a {table.table_type} table has no tool")
            elif condition == LootCondition.KILLED_BY_PLAYER and table.table_type not in _LOOT_WITH_KILLER:
                self.warn(where, f"{what} needs a kill by a player, but a {table.table_type} table has no kill")
            if condition == LootCondition.RANDOM_CHANCE:
                chance = settings.get("chance", 0.5)
                if not _is_number(chance):
                    self.error(where, f"the chance of {what} must be a number, got {chance!r}")
                elif not 0 < chance <= 1:
                    self.warn(where, f"the chance of {what} is {chance}, but it goes from 0 (never) to 1 (always)")
            elif condition == LootCondition.RANDOM_CHANCE_WITH_LOOTING:
                for name, default in (("chance", 0.025), ("looting_multiplier", 0.01)):
                    if not _is_number(value := settings.get(name, default)):
                        self.error(where, f"the {name} of {what} must be a number, got {value!r}")
                if table.table_type not in _LOOT_WITH_KILLER:
                    self.warn(where, f"{what} looks at the killer's looting, but a {table.table_type} table has no kill")
            elif condition == LootCondition.BIOME:
                biomes = settings.get("biomes", [])
                if not isinstance(biomes, (list, tuple)):
                    self.error(where, f"the biomes of {what} must be a list of IDs, got {biomes!r}")
                    continue
                if not biomes:
                    self.warn(where, f"{what} has a biome condition without biomes, so it works everywhere")
                for biome in biomes:
                    # A tag stands alone, and older versions can't check one at all
                    tag = len(biomes) == 1 and self.mc.at_least("1.20.5")
                    self._reference(where, biome, "biome", what="biome", tag=tag)
            elif condition == LootCondition.MATCH_TOOL:
                items = settings.get("items", [])
                if not isinstance(items, (str, list, tuple)):
                    self.error(where, f"the items of match_tool in {what} must be a list of IDs, got {items!r}")
                    continue
                if not items:
                    self.warn(where, f"{what} has match_tool without items, so any tool matches")
                items = [items] if isinstance(items, str) else items
                for item in items:
                    self._reference(where, item, "item", what="tool", tag=len(items) == 1)

    def _advancements(self) -> None:
        mod_id = self.project.mod_id
        parents = {a.advancement_id: (a.parent or "").removeprefix(f"{mod_id}:") for a in self.project.advancements}
        for advancement in self.project.advancements:
            where = f"advancement {advancement.advancement_id!r}"
            self._reference(where, advancement.display.icon, "item", what="icon", air=False)

            parent, seen = parents[advancement.advancement_id], []
            if advancement.parent:
                self._reference(where, advancement.parent, "advancement", what="parent", own_only=True)
            while parent in parents and parent not in seen:
                seen.append(parent)
                parent = parents[parent]
            if advancement.advancement_id in seen:
                self.error(where, "is its own ancestor, so it never shows up. One advancement needs to have no parent")

            names = [c.name for c in advancement.criteria]
            for repeat in _repeated(names):
                self.error(where, f"has more than one criterion called {repeat!r}")
            for criterion in advancement.criteria:
                self._reference(where, criterion.trigger, "trigger", what="trigger")
            if advancement.requirements is not None:
                needed = {name for group in advancement.requirements for name in group}
                for name in sorted(needed - set(names)):
                    self.error(where, f"requires {name!r}, but has no criterion with that name")
                for name in dict.fromkeys(names):
                    if name not in needed:
                        self.error(where, f"criterion {name!r} is missing from the requirements, and Minecraft wants all of them there")
                if not names and not needed:
                    self.error(where, "has requirements but no criteria. Leave the requirements out")

    def _sounds(self) -> None:
        plays = {}
        for sound in self.project.sounds:
            where = f"sound {sound.sound_id!r}"
            plays[sound.sound_id] = [
                v.sound.removeprefix(f"{self.project.mod_id}:") for v in sound.variants if v.is_event
            ]
            for variant in sound.variants:
                if variant.is_event:
                    self._reference(where, variant.sound, "sound", what="variant")
                elif not _FULL_ID.fullmatch(variant.sound) or leaves_folder(variant.sound):
                    self.error(where, f"file {variant.sound!r} isn't a valid ID. Leave out the folder sounds and the .ogg")
                elif _WINDOWS_NAME.search(variant.sound):
                    self.error(where, f"Windows can't make a file called {variant.sound!r}. Pick another name")
                elif variant.sound.endswith(".ogg"):
                    self.warn(where, f"file {variant.sound!r} gets .ogg added by itself. Leave it out")
        for sound_id in plays:
            seen, todo = set(), list(plays[sound_id])
            while todo:
                if (current := todo.pop()) not in seen:
                    seen.add(current)
                    todo += plays.get(current, [])
            if sound_id in seen:
                self.error(f"sound {sound_id!r}", "plays itself, and Minecraft never gets to the end of that")

    # --- Events and config ---

    def _events(self) -> None:
        for handler in self.project.event_handlers:
            if not _JAVA_NAME.fullmatch(handler.handler_name) or handler.handler_name in _JAVA_KEYWORDS:
                self.error(f"event handler {handler.handler_name!r}", "isn't a name Java allows for a method")
        for event, name in _repeated((h.event_type, h.handler_name) for h in self.project.event_handlers):
            self.error(f"event handler {name!r}", f"there is more than one with this name for {event.value}")

    def _commands(self) -> None:
        names = [name for c in self.project.commands for name in (c.name, *c.aliases)]
        for repeat in _repeated(names):
            self.error(f"command {repeat!r}", "more than one command or alias has this name")
        for command in self.project.commands:
            for name in (command.name, *command.aliases):
                if name in vanilla_names("command", self.project.mc_version):
                    self.warn(f"command {command.name!r}", f"Minecraft already has /{name}, and this gets mixed into it")
            self._command_node(f"command '/{command.name}'", command, [])

    def _command_node(self, where: str, node: CommandNode, arguments: list[CommandNode]) -> None:
        if node.argument:
            if not _JAVA_NAME.fullmatch(node.name) or node.name in _JAVA_KEYWORDS | RESERVED_NAMES:
                self.error(where, f"argument {node.name!r} can't be used as a name in Java. Pick another one")
            if any(a.name == node.name for a in arguments):
                self.error(where, f"has two arguments called {node.name!r} after each other")
            arguments = [*arguments, node]
            self._argument_limits(where, node)
        if not node.runs and not node.children:
            self.warn(where, "does nothing. Give it a reply, body_lines or children")
        for name in dict.fromkeys(placeholders(node.reply or "")):
            if name not in {a.name for a in arguments}:
                self.warn(where, f"the reply has {{{name}}}, but there is no argument with that name, so it stays as it is")
        if node.argument == ArgumentType.TEXT and node.children:
            self.error(where, f"nothing can come after {node.name!r}, because a text argument takes the rest of the line")
        for repeat in _repeated(c.name for c in node.children):
            self.error(where, f"has more than one {repeat!r} in the same place")
        for child in node.children:
            self._command_node(f"{where[:-1]} {f'<{child.name}>' if child.argument else child.name}'", child, arguments)

    def _argument_limits(self, where: str, node: CommandNode) -> None:
        limits = [v for v in (node.min_value, node.max_value) if v is not None]
        fits = {ArgumentType.INTEGER: _is_whole_number, ArgumentType.DECIMAL: _is_java_float}.get(node.argument)
        if not fits:
            if limits:
                self.warn(where, f"a {node.argument.value} argument has no minimum or maximum, so they are ignored")
        elif not all(map(fits, limits)):
            self.error(where, f"the minimum and maximum of {node.name!r} must each be a {'whole ' * (node.argument == ArgumentType.INTEGER)}number")
        elif len(limits) == 2 and limits[0] > limits[1]:
            self.error(where, f"the minimum of {node.name!r} is above its maximum")

    def _attachments(self) -> None:
        for attachment in self.project.attachments:
            where = f"attachment {attachment.attachment_id!r}"
            self._data_fields(where, attachment.fields, attachments.RESERVED_FIELDS)
            if not attachment.fields:
                self.warn(where, "has no fields, so it saves nothing")
            if attachment.copy_on_death and attachment.target != AttachmentTarget.PLAYER:
                self.warn(where, f"copy_on_death does nothing for a {attachment.target.value}. Only players come back")

    def _packets(self) -> None:
        for packet in self.project.packets:
            where = f"packet {packet.packet_id!r}"
            self._data_fields(where, packet.fields, network.RESERVED_FIELDS)
            for field in packet.fields:
                if field.default is not None:
                    self.warn(where, f"the default of field {field.name!r} does nothing. Whoever sends a packet fills in every field")
            if packet.packet_id == screens.TEXT_PACKET and screens.text_packet(self.project):
                self.error(where, "has the ID that text fields on screens use. Pick another one")
            if not packet.body_lines:
                self.warn(where, "does nothing when it arrives. Give it body_lines")

    def _screens(self) -> None:
        opened = [b.block_id for s in self.project.screens if (b := screens.block_of(self.project, s))]
        for repeat in _repeated(opened):
            self.error(f"block {repeat!r}", "more than one screen belongs to it, and it can only open one")
        for screen in self.project.screens:
            where = f"screen {screen.screen_id!r}"
            block = screens.block_of(self.project, screen)
            if screen.block and not block:
                self.error(where, f"{screen.block!r} isn't one of the mod's blocks with a block entity")
                continue
            if screen.show_player_inventory and (screen.width < 176 or screen.height < 96):
                self.warn(where, "is too small for the player's inventory. That needs at least 176x96")
            slots = screen.of_type(WidgetType.SLOT)
            for repeat in _repeated(w.slot for w in slots):
                self.warn(where, f"shows slot {repeat} more than once")
            if len(screen.of_type(WidgetType.BUTTON)) > 128:
                self.error(where, "has more than 128 buttons, and the game can't tell more apart")
            for widget in screen.widgets:
                self._widget(where, screen, widget, block.block_entity if block else BlockEntity())

    def _widget(self, where: str, screen: Screen, widget: Widget, entity: BlockEntity) -> None:
        kind = widget.widget_type
        name = f"the {kind.value.replace('_', ' ')} at {widget.x}, {widget.y}"
        fields = {f.name: f.data_type for f in entity.fields}
        numbers = (DataType.INTEGER, DataType.LONG, DataType.DECIMAL)
        if not (0 <= widget.x <= screen.width - widget.width and 0 <= widget.y <= screen.height - widget.height):
            self.warn(where, f"{name} is partly outside the {screen.width}x{screen.height} screen")
        if kind == WidgetType.SLOT and not 0 <= widget.slot < entity.inventory_size:
            has = f"has {entity.inventory_size} slots, counted from 0" if entity.inventory_size else "has no inventory"
            self.error(where, f"{name} shows slot {widget.slot}, but its block {has}")
        if kind == WidgetType.BUTTON:
            if not widget.body_lines and not widget.packet:
                self.warn(where, f"{name} does nothing. Give it body_lines or a packet")
            if widget.packet:
                packet = next((p for p in self.project.packets if p.packet_id == widget.packet), None)
                if packet is None:
                    self.error(where, f"{name} sends {widget.packet!r}, which isn't one of the mod's packets")
                elif packet.direction != PacketDirection.TO_SERVER:
                    self.error(where, f"{name} sends {widget.packet!r}, but that packet goes to players, not to the server")
                elif len(packet.fields) != len(widget.packet_values):
                    self.error(where, f"{name} needs a value for each field of {widget.packet!r}: "
                                      f"{', '.join(f.name for f in packet.fields) or 'none'}")
            if not widget.text:
                self.warn(where, f"{name} has no text")
        if kind == WidgetType.LABEL:
            if not widget.text:
                self.warn(where, f"{name} has no text")
            for field in screens.placeholders(widget.text):
                if field not in fields:
                    self.warn(where, f"{name} has {{{field}}}, but its block has no field with that name, so it stays as it is")
        if kind == WidgetType.PROGRESS_BAR:
            if fields.get(widget.field_name) not in numbers:
                self.error(where, f"{name} needs a field_name of its block that holds a number, got {widget.field_name!r}")
            if isinstance(widget.max_value, str):
                if fields.get(widget.max_value) not in numbers:
                    self.error(where, f"{name} is full at {widget.max_value!r}, which isn't a field of its block that holds a number")
            elif not _is_whole_number(widget.max_value) or widget.max_value < 1:
                self.error(where, f"{name} needs a max_value of at least 1, got {widget.max_value!r}")
        if kind == WidgetType.TEXT_FIELD and fields.get(widget.field_name) != DataType.TEXT:
            self.error(where, f"{name} needs a field_name of its block that holds text, got {widget.field_name!r}")
        if kind == WidgetType.IMAGE and not _FILE_NAME.fullmatch(widget.texture):
            self.error(where, f"{name} needs a texture, the name of a file in textures/gui without .png, got {widget.texture!r}")

    def _textures(self) -> None:
        used = used_textures(self.project)
        for texture in self.project.textures:
            where = f"texture {texture.texture_id!r}"
            if texture.texture_id not in used:
                self.warn(where, "nothing in the mod uses it")
                continue
            kind = texture.texture_id.partition("/")[0]
            wide, high, _ = used[texture.texture_id]
            if kind in ("block", "item", "particle") and texture.width != texture.height:
                self.warn(where, f"is {texture.width}x{texture.height}. The game squeezes it into a square")
            elif kind in ("entity", "gui") and texture.width * high != texture.height * wide:
                self.warn(where, f"is {texture.width}x{texture.height}, but it covers {wide}x{high}, so it will look stretched")

    def _sides(self, where: str, sides: dict[str, str]) -> None:
        """Whether every side names a texture that can exist."""
        for side, name in sides.items():
            namespace, _, path = name.rpartition(":")
            what = f"the texture {name!r} of side {side!r}"
            if not _FULL_ID.fullmatch(name) or leaves_folder(name):
                self.error(where, f"{what} isn't a valid name. Use one like ruby_log_top, or minecraft:block/oak_log_top")
            elif _WINDOWS_NAME.search(name):
                self.error(where, f"Windows can't make a file for {what}")
            elif namespace and not path.startswith("block/"):
                self.error(where, f"{what} has to be in a block folder, such as {namespace}:block/{path.rpartition('/')[2]}")
            elif namespace == "minecraft":
                self._game_file(where, what, path.removeprefix("block/"), "block_texture", "block/")

    def _game_file(self, where: str, what: str, name: str, kind: str, folder: str = "") -> None:
        """Whether a file is one of the game's own."""
        known = vanilla_names(kind, self.project.mc_version)
        if known and name not in known:
            close = get_close_matches(name, sorted(known), n=1, cutoff=0.7)
            hint = f" Did you mean 'minecraft:{folder}{close[0]}'?" if close else ""
            self.error(where, f"{what} isn't in Minecraft {self.project.mc_version}.{hint}")

    def _looks(self) -> None:
        project = self.project
        for repeat in _repeated(x.block_id if ":" in x.block_id else f"{project.mod_id}:{x.block_id}" for x in project.block_looks):
            self.error(f"block look {repeat!r}", "defined more than once")
        for look in project.block_looks:
            where = f"block look {look.block_id!r}"
            self._reference(where, look.block_id, "block", own_only=True)
            if not _FULL_ID.fullmatch(look.block_id):
                continue
            namespace, _, path = look.block_id.rpartition(":")
            own = project.get_block(path) if namespace in ("", project.mod_id) else None
            if not look.variants:
                self.warn(where, "has no variants, so the block keeps its look")
                continue
            if namespace == "minecraft" and _DRAWN_BY_CODE.fullmatch(path):
                self.warn(where, "Minecraft draws this block with code and not with a model, so the look does nothing")
            for number, variant in enumerate(look.variants, 1):
                self._look_variant(f"{where}, variant {number}", variant, own)
            self._look_states(where, look)

    def _look_variant(self, where: str, variant: LookVariant, own: Block | None) -> None:
        self._sides(where, variant.sides)
        if variant.model:
            if variant.sides:
                self.warn(where, "its sides do nothing, because it uses the model instead")
            namespace, _, path = variant.model.rpartition(":")
            if not _FULL_ID.fullmatch(variant.model) or leaves_folder(variant.model):
                self.error(where, f"model {variant.model!r} isn't a valid name. Use one like minecraft:block/gold_block")
            elif namespace == "minecraft" and path.startswith("block/"):
                self._game_file(where, f"model {variant.model!r}", path.removeprefix("block/"), "block_model", "block/")
            elif namespace in ("", self.project.mod_id) and not self.project.get_block(path.removeprefix("block/")):
                self.error(where, f"model {variant.model!r} isn't one of this mod's blocks.{self._suggest(path.removeprefix('block/'), self.own['block'], frozenset())}")
        elif own is None and "all" not in variant.sides and (bare := [s for s in SIDES if s not in variant.sides]):
            self.error(where, f"has no texture for {', '.join(bare)}. Name them, name one for 'all', or use a model")

    def _look_states(self, where: str, look: BlockLook) -> None:
        """Every state of the block needs exactly one look. The game shows the purple and black block for all others."""
        states = block_states(self.project, look.block_id)
        if states is None:
            return
        wanted = [parse_look_state(state) for state in dict.fromkeys(v.state for v in look.variants)]
        fine = True
        for state in wanted:
            for key, value in state.items():
                if value not in states.get(key, ()):
                    has = "; ".join(f"{k}={','.join(v)}" for k, v in states.items()) or "none"
                    self.error(where, f"the block has no state {key}={value}. Its states: {has}")
                    fine = False
        if not fine:
            return
        used = [key for key in states if any(key in state for state in wanted)]
        for combination in product(*(states[key] for key in used)):
            this = dict(zip(used, combination))
            fits = sum(state.items() <= this.items() for state in wanted)
            if fits != 1:
                named = ",".join(f"{k}={v}" for k, v in this.items())
                self.error(where, f"{'no variant fits' if not fits else 'more than one state fits'} {named or 'the block'}. Every state needs exactly one")
                return

    def _shaders(self) -> None:
        for repeat in _repeated(s.place for s in self.project.shaders):
            self.error(f"shader {':'.join(repeat)!r}", "defined more than once")
        for shader in self.project.shaders:
            where = f"shader {shader.shader_id!r}"
            namespace, path = shader.place
            if not shader.code.strip():
                self.error(where, "is empty")
            if _WINDOWS_NAME.search(path):
                self.error(where, "Windows can't make a file with this name")
            known = vanilla_names("shader", self.project.mc_version)
            if namespace == "minecraft" and known and path not in known:
                close = get_close_matches(path, sorted(known), n=1, cutoff=0.7)
                self.warn(where, f"Minecraft {self.project.mc_version} has no shader with this name, so only your own files can use it."
                          + (f" Did you mean {close[0]!r}?" if close else ""))
            if namespace == "minecraft" and self.project.color_filter and path in filter_shaders(self.project.color_filter, self.mc):
                self.error(where, "the mod's color filter needs this file. Use one of the two")
            if path.endswith(".json"):
                try:
                    json.loads(shader.code)
                except ValueError as error:
                    self.error(where, f"isn't valid JSON ({error})")

    def _config(self) -> None:
        if not self.project.config:
            return
        sections = self.project.config.sections
        for repeat in _repeated(s.name for s in sections):
            self.error(f"config section {repeat!r}", "defined more than once")
        owners = {name: "a name the export uses itself" for name in RESERVED_CONSTANTS}
        for (section, key), constant in _constants(self.project.config).items():
            where = f"config {section}.{key}"
            other = owners.setdefault(constant, where)
            if other != where:
                self.error(where, f"turns into the same Java name as {other}. Rename one of them")
            if not _JAVA_NAME.fullmatch(constant):
                self.error(where, "the name needs at least one letter or digit, and only plain ones")
        for section in sections:
            for repeat in _repeated(e.key for e in section.entries):
                self.error(f"config {section.name}.{repeat}", "defined more than once")
            for entry in section.entries:
                self._config_entry(f"config {section.name}.{entry.key}", entry)

    def _config_entry(self, where: str, entry) -> None:
        limits = [v for v in (entry.min_value, entry.max_value) if v is not None]
        fits = {
            "bool": lambda v: isinstance(v, bool),
            "int": _is_whole_number,
            "float": _is_number,
            "string": lambda v: isinstance(v, str),
        }[entry.value_type]
        kind = {"int": "whole number", "float": "number"}.get(entry.value_type, entry.value_type)
        if not fits(entry.default):
            return self.error(where, f"the default must be a {kind}, got {entry.default!r}")
        if entry.value_type in ("bool", "string"):
            if limits:
                self.warn(where, f"a {entry.value_type} has no minimum or maximum, so they are ignored")
            return None
        if not all(map(fits, limits)):
            return self.error(where, f"the minimum and maximum must each be a {kind}")
        if len(limits) == 2 and limits[0] > limits[1]:
            return self.error(where, f"the minimum {limits[0]} is above the maximum {limits[1]}")
        if (entry.min_value is not None and entry.default < entry.min_value) or (
            entry.max_value is not None and entry.default > entry.max_value
        ):
            self.error(where, f"the default {entry.default} is outside its own minimum and maximum")
        return None
