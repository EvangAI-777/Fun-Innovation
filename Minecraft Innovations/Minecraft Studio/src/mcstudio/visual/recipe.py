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

from mcstudio.model.recipe import RECIPE_TYPES, CustomRecipe, CustomRecipeType, Recipe, ShapedRecipe, ShapelessRecipe
from mcstudio.validate import Problem, validate, vanilla_names

from .session import EditSession, Mark

VANILLA_KINDS = tuple(k for k in RECIPE_TYPES if k != "custom")
GRID_KINDS = ("crafting_shaped", "crafting_shapeless")
_GRID = tuple(range(9))
_SMALL_GRID = (0, 1, 3, 4)  # what fits in the player's own 2x2 grid

Slot = int | str


def slots_of(kind: str) -> tuple[Slot, ...]:
    """The slots a kind of recipe has. Crafting has 0 to 8, counted like the game does: row by row from the top left."""
    if kind not in VANILLA_KINDS:
        raise ValueError(f"Unknown kind of recipe: {kind!r}. Available: {', '.join(VANILLA_KINDS)}")
    if kind in GRID_KINDS:
        return _GRID
    return {"smithing_transform": ("template", "base", "addition"), "brewing": ("base", "ingredient")}.get(kind, ("ingredient",))


def options_of(kind: str) -> dict[str, int | float | str]:
    """What a kind of recipe has besides its slots, with the defaults: numbers, and extra data for the result."""
    slots_of(kind)
    return _options(RECIPE_TYPES[kind])


def _options(recipe_class: type) -> dict[str, int | float | str]:
    return {f.name: f.default for f in fields(recipe_class) if f.name in ("count", "experience", "cooking_time", "result_nbt")}


class RecipeEditor:
    """One recipe being made or changed."""

    def __init__(self, session: EditSession, recipe_id: str, kind: str = "crafting_shaped") -> None:
        """Start a new recipe. Use ``open`` for one that is already in the project.

        ``kind`` is one of Minecraft's, or one of the mod's own recipe types with its full ID, such as ``mymod:crushing``.
        Those have slots 0, 1, 2 and so on, and ``values`` for the fields of the type.
        """
        self.session = session
        self.recipe_id = recipe_id
        self.kind = kind
        self.slots: dict[Slot, str] = {}
        self.result = ""
        self.options = self._options_of(kind)
        self.values: dict = {}
        self._opened: str | None = None
        self._saves: list[tuple[Mark, str | None]] = []  # each save, and what the recipe was called before it

    @classmethod
    def open(cls, session: EditSession, recipe_id: str) -> RecipeEditor:
        """Edit a recipe that is in the project."""
        recipe = next((r for r in session.project.recipes if r.recipe_id == recipe_id), None)
        if recipe is None:
            raise ValueError(f"The project has no recipe {recipe_id!r}")
        custom = isinstance(recipe, CustomRecipe)
        editor = cls(session, recipe_id, f"{session.project.mod_id}:{recipe.type_id}" if custom else recipe.recipe_type())
        editor._opened = recipe_id
        editor.result = recipe.result
        editor.options = {name: getattr(recipe, name) for name in editor.options}
        if isinstance(recipe, ShapedRecipe):
            for y, row in enumerate(recipe.pattern):
                for x, symbol in enumerate(row):
                    if symbol != " ":
                        editor.slots[y * 3 + x] = recipe.key.get(symbol, symbol)
        elif isinstance(recipe, (ShapelessRecipe, CustomRecipe)):
            editor.slots = dict(enumerate(recipe.ingredients))
            editor.values = dict(getattr(recipe, "values", {}))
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

    def set_option(self, name: str, value: int | float | str) -> None:
        """Set count, experience, cooking_time or result_nbt, if this kind of recipe has it."""
        if name not in self.options:
            raise ValueError(f"A {self.kind} recipe has no {name}. It has: {', '.join(self.options) or 'nothing to set'}")
        self.options[name] = value

    def set_value(self, name: str, value: bool | int | float | str | list | None) -> None:
        """Set a field of the mod's own recipe type. None goes back to the type's default."""
        kind = self._custom_type(self.kind)
        names = [f.name for f in kind.fields] if kind else []
        if name not in names:
            raise ValueError(f"A {self.kind} recipe has no field {name!r}. It has: {', '.join(names) or 'none'}")
        if value is None:
            self.values.pop(name, None)
        else:
            self.values[name] = value

    def change_kind(self, kind: str) -> None:
        """Turn this into another kind of recipe, and keep whatever still fits."""
        old, new = self._slots_of(self.kind), self._slots_of(kind)
        if self.kind != kind and "brewing" in (self.kind, kind):
            # A brewing stand turns potions into potions, so only the item in the middle means the same elsewhere
            first = ["ingredient", *([4] if old == _GRID else []), *old]
            item = next((self.slots[s] for s in first if s in self.slots), None)
            self.slots = {} if item is None else {4 if new == _GRID else new[0] if kind != "brewing" else "ingredient": item}
            self.result = ""
        elif old != new:
            first = [self.slots[s] for s in old if s in self.slots]
            # One ingredient goes in the middle of an empty grid, which is where people put it
            order = [4, *(s for s in new if s != 4)] if new == _GRID and len(first) == 1 else new
            self.slots = dict(zip(order, first))
        options = self._options_of(kind)
        kept = {n: v for n, v in self.options.items() if n in options}
        if self.options.get("cooking_time") == self._options_of(self.kind).get("cooking_time"):
            kept.pop("cooking_time", None)  # never changed by hand, so take the new kind's own
        if kind != self.kind:
            self.values = {}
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
        elif custom := self._custom_type(self.kind):
            if missing := [s for s in range(max(self.slots)) if s not in self.slots]:
                raise ValueError(f"Slot {missing[0]} is empty, but there is something in a later one")
            ingredients = [self.slots[s] for s in sorted(self.slots)]
            return CustomRecipe(self.recipe_id, custom.type_id, ingredients, self.result, values=dict(self.values), **self.options)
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
        project, target = deepcopy(self.session.project), self._target()
        project.recipes = [r for r in project.recipes if r.recipe_id != target] + [recipe]
        return [p for p in validate(project) if repr(self.recipe_id) in p.where + p.message and "recipe" in p.where + p.message]

    def save(self) -> Recipe:
        """Put the recipe in the project, in place of the one that was opened."""
        recipe = self.build()
        recipes, target = self.session.project.recipes, self._target()
        if self.recipe_id != target and any(r.recipe_id == self.recipe_id for r in recipes):
            raise ValueError(f"The project already has a recipe {self.recipe_id!r}")
        index = next((i for i, r in enumerate(recipes) if r.recipe_id == target), None)
        with self.session.change(f"{'Add' if index is None else 'Edit'} recipe {self.recipe_id}"):
            if index is None:
                recipes.append(recipe)
            else:
                recipes[index] = recipe
        self._saves = [s for s in self._saves if not s[0].undone] + [(self.session.last_change, target)]
        self._opened = self.recipe_id
        return recipe

    # --- Inside ---

    def _target(self) -> str | None:
        """What this recipe is called in the project right now. Undoing a save also undoes the name it gave."""
        return next((before for mark, before in self._saves if mark.undone), self._opened)

    def _custom_type(self, kind: str) -> CustomRecipeType | None:
        namespace, _, type_id = kind.rpartition(":")
        if not namespace:
            return None
        own = self.session.project.get_recipe_type(type_id) if namespace == self.session.project.mod_id else None
        if own is None:
            raise ValueError(f"The project has no recipe type {kind!r}")
        return own

    def _slots_of(self, kind: str) -> tuple[Slot, ...]:
        custom = self._custom_type(kind)
        return tuple(range(custom.inputs)) if custom else slots_of(kind)

    def _options_of(self, kind: str) -> dict[str, int | float | str]:
        return _options(CustomRecipe) if self._custom_type(kind) else options_of(kind)

    def _check(self, slot: Slot) -> None:
        slots = self._slots_of(self.kind)
        if slot not in slots or isinstance(slot, bool):
            raise ValueError(f"A {self.kind} recipe has no slot {slot!r}. It has: {', '.join(map(str, slots))}")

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
