"""The recipe editor: slots to put items in, and a result. It works out the pattern and key by itself.

::

    editor = RecipeEditor(session, "ruby_sword")
    editor.place(1, "ruby")
    editor.place(4, "ruby")
    editor.place(7, "minecraft:stick")
    editor.set_result("ruby_sword")
    editor.save()

The editor holds a draft, so half a recipe is fine. ``save`` puts it in the project as one step to undo.
"""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import fields

from mcstudio.model.recipe import RECIPE_TYPES, Recipe, ShapedRecipe, ShapelessRecipe
from mcstudio.validate import Problem, validate, vanilla_names

from .session import EditSession

GRID_KINDS = ("crafting_shaped", "crafting_shapeless")
_GRID = tuple(range(9))
_SMALL_GRID = (0, 1, 3, 4)  # what fits in the player's own 2x2 grid

Slot = int | str


def slots_of(kind: str) -> tuple[Slot, ...]:
    """The slots a kind of recipe has. Crafting has 0 to 8, counted like the game does: row by row from the top left."""
    if kind not in RECIPE_TYPES:
        raise ValueError(f"Unknown kind of recipe: {kind!r}. Available: {', '.join(RECIPE_TYPES)}")
    if kind in GRID_KINDS:
        return _GRID
    return {"smithing_transform": ("template", "base", "addition"), "brewing": ("base", "ingredient")}.get(kind, ("ingredient",))


def options_of(kind: str) -> dict[str, int | float]:
    """The numbers a kind of recipe has besides its slots, with their defaults."""
    slots_of(kind)
    return {f.name: f.default for f in fields(RECIPE_TYPES[kind]) if f.name in ("count", "experience", "cooking_time")}


class RecipeEditor:
    """One recipe being made or changed."""

    def __init__(self, session: EditSession, recipe_id: str, kind: str = "crafting_shaped") -> None:
        """Start a new recipe. Use ``open`` for one that is already in the project."""
        self.session = session
        self.recipe_id = recipe_id
        self.kind = kind
        self.slots: dict[Slot, str] = {}
        self.result = ""
        self.options = options_of(kind)
        self._opened: str | None = None

    @classmethod
    def open(cls, session: EditSession, recipe_id: str) -> RecipeEditor:
        """Edit a recipe that is in the project."""
        recipe = next((r for r in session.project.recipes if r.recipe_id == recipe_id), None)
        if recipe is None:
            raise ValueError(f"The project has no recipe {recipe_id!r}")
        editor = cls(session, recipe_id, recipe.recipe_type())
        editor._opened = recipe_id
        editor.result = recipe.result
        editor.options = {name: getattr(recipe, name) for name in editor.options}
        if isinstance(recipe, ShapedRecipe):
            for y, row in enumerate(recipe.pattern):
                for x, symbol in enumerate(row):
                    if symbol != " ":
                        editor.slots[y * 3 + x] = recipe.key.get(symbol, symbol)
        elif isinstance(recipe, ShapelessRecipe):
            editor.slots = dict(enumerate(recipe.ingredients))
        else:
            editor.slots = {slot: getattr(recipe, slot) for slot in slots_of(editor.kind)}
        return editor

    # --- Editing ---

    def place(self, slot: Slot, item_id: str) -> None:
        """Put an item or a ``#tag`` in a slot, in place of what was there."""
        self._check(slot)
        if not item_id:
            raise ValueError("Use clear() to empty a slot")
        self.slots[slot] = item_id

    def clear(self, slot: Slot | None = None) -> None:
        """Empty one slot, or all of them."""
        if slot is None:
            self.slots.clear()
        else:
            self._check(slot)
            self.slots.pop(slot, None)

    def move(self, source: Slot, target: Slot) -> None:
        """Drag what is in one slot to another. If something is there already, the two trade places."""
        self._check(source)
        self._check(target)
        moved, there = self.slots.pop(source, None), self.slots.pop(target, None)
        if moved is not None:
            self.slots[target] = moved
        if there is not None:
            self.slots[source if source != target else target] = there

    def set_result(self, item_id: str, count: int | None = None) -> None:
        self.result = item_id
        if count is not None:
            self.set_option("count", count)

    def set_option(self, name: str, value: int | float) -> None:
        """Set count, experience or cooking_time, if this kind of recipe has it."""
        if name not in self.options:
            raise ValueError(f"A {self.kind} recipe has no {name}. It has: {', '.join(self.options) or 'nothing to set'}")
        self.options[name] = value

    def change_kind(self, kind: str) -> None:
        """Turn this into another kind of recipe, and keep whatever still fits."""
        old, new = slots_of(self.kind), slots_of(kind)
        if self.kind != kind and "brewing" in (self.kind, kind):
            # A brewing stand turns potions into potions, so only the item in the middle means the same elsewhere
            item = self.slots.get("ingredient") or next((self.slots[s] for s in old if s in self.slots), None)
            self.slots = {} if item is None else {4 if new == _GRID else new[0] if kind != "brewing" else "ingredient": item}
            self.result = ""
        elif (self.kind in GRID_KINDS) != (kind in GRID_KINDS) or len(old) != len(new):
            first = [self.slots[s] for s in old if s in self.slots]
            # One ingredient goes in the middle of an empty grid, which is where people put it
            order = [4, *(s for s in new if s != 4)] if new == _GRID and len(first) == 1 else new
            self.slots = dict(zip(order, first))
        options = options_of(kind)
        kept = {n: v for n, v in self.options.items() if n in options}
        if self.options.get("cooking_time") == options_of(self.kind).get("cooking_time"):
            kept.pop("cooking_time", None)  # never changed by hand, so take the new kind's own
        self.kind, self.options = kind, options | kept

    @property
    def fits_small_grid(self) -> bool:
        """Whether players can make it without a crafting table."""
        if self.kind == "crafting_shapeless":
            return len(self.slots) <= 4
        if self.kind != "crafting_shaped" or not self.slots:
            return False
        rows, columns = self._bounds()
        return len(rows) <= 2 and len(columns) <= 2

    # --- The recipe it makes ---

    def build(self) -> Recipe:
        """The recipe as a model object. Raises ValueError while something is still missing."""
        if not self.slots:
            raise ValueError("The recipe has no ingredients yet")
        if not self.result:
            raise ValueError("The recipe has no result yet")
        if self.kind == "crafting_shaped":
            pattern, key = self._pattern()
            parts = {"pattern": pattern, "key": key}
        elif self.kind == "crafting_shapeless":
            parts = {"ingredients": [self.slots[s] for s in _GRID if s in self.slots]}
        else:
            if missing := [s for s in slots_of(self.kind) if s not in self.slots]:
                raise ValueError(f"The recipe has no {' or '.join(missing)} yet")
            parts = dict(self.slots)
        return RECIPE_TYPES[self.kind](recipe_id=self.recipe_id, result=self.result, **parts, **self.options)

    def problems(self) -> list[Problem]:
        """What the validation engine says about this recipe, as if it were saved."""
        try:
            recipe = self.build()
        except ValueError as e:
            return [Problem("error", f"recipe {self.recipe_id!r}", str(e))]
        project = deepcopy(self.session.project)
        project.recipes = [r for r in project.recipes if r.recipe_id != self._opened] + [recipe]
        return [p for p in validate(project) if repr(self.recipe_id) in p.where + p.message and "recipe" in p.where + p.message]

    def save(self) -> Recipe:
        """Put the recipe in the project, in place of the one that was opened."""
        recipe = self.build()
        recipes = self.session.project.recipes
        if self.recipe_id != self._opened and any(r.recipe_id == self.recipe_id for r in recipes):
            raise ValueError(f"The project already has a recipe {self.recipe_id!r}")
        index = next((i for i, r in enumerate(recipes) if r.recipe_id == self._opened), None)
        with self.session.change(f"{'Add' if index is None else 'Edit'} recipe {self.recipe_id}"):
            if index is None:
                recipes.append(recipe)
            else:
                recipes[index] = recipe
        self._opened = self.recipe_id
        return recipe

    # --- Inside ---

    def _check(self, slot: Slot) -> None:
        if slot not in slots_of(self.kind) or isinstance(slot, bool):
            raise ValueError(f"A {self.kind} recipe has no slot {slot!r}. It has: {', '.join(map(str, slots_of(self.kind)))}")

    def _bounds(self) -> tuple[range, range]:
        rows, columns = [s // 3 for s in self.slots], [s % 3 for s in self.slots]
        return range(min(rows), max(rows) + 1), range(min(columns), max(columns) + 1)

    def _pattern(self) -> tuple[list[str], dict[str, str]]:
        """The pattern without empty edges, so the recipe works anywhere in the grid."""
        rows, columns = self._bounds()
        symbols: dict[str, str] = {}
        for slot in sorted(self.slots):
            item = self.slots[slot]
            if item not in symbols:
                symbols[item] = next(s for s in _symbols(item) if s not in symbols.values())
        pattern = ["".join(symbols.get(self.slots.get(y * 3 + x, ""), " ") for x in columns) for y in rows]
        return pattern, {symbol: item for item, symbol in symbols.items()}


def _symbols(item_id: str) -> Iterator[str]:
    """Letters to try for an item, best first: iron_ingot is I, or else R, O, N..."""
    yield from (c for c in item_id.rpartition(":")[2].upper() if c.isascii() and c.isalnum())
    yield from "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def find_potions(session: EditSession, search: str = "") -> list[str]:
    """The potions to pick from for a brewing recipe: the mod's own first, then Minecraft's."""
    project = session.project
    own = [f"{project.mod_id}:{p.potion_id}" for p in project.potions]
    vanilla = [f"minecraft:{name}" for name in sorted(vanilla_names("potion", project.mc_version) - {"empty"})]
    words = search.lower().replace("_", " ").split()
    return [p for p in own + vanilla if all(w in p.replace("_", " ") for w in words)]


def find_items(session: EditSession, search: str = "", limit: int = 100) -> list[str]:
    """The items to pick from: the mod's own first, then Minecraft's. A search that starts with # finds tags.

    Every word has to be in the name. Names that start with the search come first.
    """
    from mcstudio.codegen.entity import is_mob

    project = session.project
    tags = search.startswith("#")
    if tags:
        own = [t for thing in project.items for t in thing.tags if t.startswith(f"{project.mod_id}:")]
        vanilla = vanilla_names("item_tag", project.mc_version)
    else:
        own = [i.item_id for i in project.items] + [b.block_id for b in project.blocks if b.has_block_item]
        own = [f"{project.mod_id}:{i}" for i in own + [f"{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)]]
        vanilla = vanilla_names("item", project.mc_version) - {"air"}
    words = search.removeprefix("#").lower().replace("_", " ").split()

    def matches(full_id: str) -> bool:
        return all(w in full_id.replace("_", " ") for w in words)

    def rank(full_id: str) -> tuple:
        name = full_id.rpartition(":")[2].replace("_", " ")
        return not name.startswith(" ".join(words)), name

    found = [sorted(filter(matches, ids), key=rank) for ids in (dict.fromkeys(own), (f"minecraft:{v}" for v in vanilla))]
    return ["#" * tags + i for ids in found for i in ids][:limit]
