"""Recipe definitions covering all vanilla recipe types.

Recipes that make items have ``result_nbt``: extra data on what they make, such as ``{Charge:5}``. On 1.21 it ends up in
the item's custom data, and on 1.20 it is the item's tag.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from .data import DataField


class Recipe(Protocol):
    """Protocol for all recipe types."""
    recipe_id: str
    def recipe_type(self) -> str: ...
    def to_dict(self) -> dict: ...


def _nbt_part(recipe) -> dict:
    return {"result_nbt": recipe.result_nbt} if recipe.result_nbt else {}


@dataclass
class ShapedRecipe:
    """A shaped crafting recipe (2x2 or 3x3 grid)."""
    recipe_id: str
    pattern: list[str]
    key: dict[str, str]  # symbol -> item ID
    result: str
    count: int = 1
    result_nbt: str = ""

    def __post_init__(self) -> None:
        if not (1 <= len(self.pattern) <= 3):
            raise ValueError(f"Pattern must have 1-3 rows, got {len(self.pattern)}")
        for row in self.pattern:
            if len(row) > 3:
                raise ValueError(f"Pattern row too wide: {row!r} (max 3)")

    def recipe_type(self) -> str:
        return "crafting_shaped"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "pattern": self.pattern,
            "key": self.key,
            "result": self.result,
            "count": self.count,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> ShapedRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            pattern=data["pattern"],
            key=data["key"],
            result=data["result"],
            count=data.get("count", 1),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class ShapelessRecipe:
    """A shapeless crafting recipe."""
    recipe_id: str
    ingredients: list[str]  # list of item IDs
    result: str
    count: int = 1
    result_nbt: str = ""

    def __post_init__(self) -> None:
        if not (1 <= len(self.ingredients) <= 9):
            raise ValueError(f"Must have 1-9 ingredients, got {len(self.ingredients)}")

    def recipe_type(self) -> str:
        return "crafting_shapeless"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredients": self.ingredients,
            "result": self.result,
            "count": self.count,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> ShapelessRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredients=data["ingredients"],
            result=data["result"],
            count=data.get("count", 1),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class SmeltingRecipe:
    """A furnace smelting recipe."""
    recipe_id: str
    ingredient: str
    result: str
    experience: float = 0.1
    cooking_time: int = 200
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "smelting"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "experience": self.experience,
            "cooking_time": self.cooking_time,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> SmeltingRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredient=data["ingredient"],
            result=data["result"],
            experience=data.get("experience", 0.1),
            cooking_time=data.get("cooking_time", 200),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class BlastingRecipe:
    """A blast furnace recipe (half cooking time of smelting)."""
    recipe_id: str
    ingredient: str
    result: str
    experience: float = 0.1
    cooking_time: int = 100
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "blasting"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "experience": self.experience,
            "cooking_time": self.cooking_time,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> BlastingRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredient=data["ingredient"],
            result=data["result"],
            experience=data.get("experience", 0.1),
            cooking_time=data.get("cooking_time", 100),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class SmokingRecipe:
    """A smoker recipe (half cooking time of smelting)."""
    recipe_id: str
    ingredient: str
    result: str
    experience: float = 0.1
    cooking_time: int = 100
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "smoking"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "experience": self.experience,
            "cooking_time": self.cooking_time,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> SmokingRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredient=data["ingredient"],
            result=data["result"],
            experience=data.get("experience", 0.1),
            cooking_time=data.get("cooking_time", 100),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class CampfireRecipe:
    """A campfire recipe. Campfires are slow and give no experience, but Minecraft wants the number anyway."""
    recipe_id: str
    ingredient: str
    result: str
    experience: float = 0.0
    cooking_time: int = 600
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "campfire_cooking"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "experience": self.experience,
            "cooking_time": self.cooking_time,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> CampfireRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredient=data["ingredient"],
            result=data["result"],
            experience=data.get("experience", 0.0),
            cooking_time=data.get("cooking_time", 600),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class StonecuttingRecipe:
    """A stonecutter recipe."""
    recipe_id: str
    ingredient: str
    result: str
    count: int = 1
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "stonecutting"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "count": self.count,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> StonecuttingRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            ingredient=data["ingredient"],
            result=data["result"],
            count=data.get("count", 1),
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class SmithingRecipe:
    """A smithing table recipe (base + addition -> result)."""
    recipe_id: str
    template: str
    base: str
    addition: str
    result: str
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "smithing_transform"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "template": self.template,
            "base": self.base,
            "addition": self.addition,
            "result": self.result,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> SmithingRecipe:
        return cls(
            recipe_id=data["recipe_id"],
            template=data["template"],
            base=data["base"],
            addition=data["addition"],
            result=data["result"],
            result_nbt=data.get("result_nbt", ""),
        )


@dataclass
class BrewingRecipe:
    """A brewing stand recipe, which turns bottles of one potion into another.

    ``base`` and ``result`` are potions, not items: a splash potion of the base becomes a splash potion of the result.
    Before 26.4 data packs can't have these, only mods. From 26.4 on they are files like the other recipes, but a data
    pack still can't add a potion of its own.
    """
    recipe_id: str
    ingredient: str
    result: str
    base: str = "minecraft:awkward"

    def recipe_type(self) -> str:
        return "brewing"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "ingredient": self.ingredient,
            "result": self.result,
            "base": self.base,
        }

    @classmethod
    def from_dict(cls, data: dict) -> BrewingRecipe:
        return cls(data["recipe_id"], data["ingredient"], data["result"], data.get("base", "minecraft:awkward"))


@dataclass
class CustomRecipeType:
    """A new kind of recipe, for a machine the mod adds.

    ``inputs`` is how many slots the machine takes ingredients from. ``fields`` are the values each recipe has besides its
    ingredients and result, such as how long it takes::

        CustomRecipeType("crushing", inputs=1, fields=[DataField("time", DataType.INTEGER, 100)])

    The export gets a Java class for it, here ``CrushingRecipe``. The machine's own code asks it what to make::

        CrushingRecipe.find(level, stack).ifPresent(recipe -> ...recipe.result, recipe.time...)
    """
    type_id: str
    inputs: int = 1
    fields: list[DataField] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", self.type_id):
            raise ValueError(f"Invalid recipe type ID: {self.type_id!r}. Use a-z, 0-9 and underscore, starting with a letter")

    @property
    def java_class_name(self) -> str:
        from mcstudio.codegen.java import to_pascal_case
        return f"{to_pascal_case(self.type_id)}Recipe"

    @property
    def java_constant(self) -> str:
        return self.type_id.upper()

    def to_dict(self) -> dict:
        return {"type_id": self.type_id, "inputs": self.inputs, "fields": [f.to_dict() for f in self.fields]}

    @classmethod
    def from_dict(cls, data: dict) -> CustomRecipeType:
        return cls(data["type_id"], data.get("inputs", 1), [DataField.from_dict(f) for f in data.get("fields", [])])


@dataclass
class CustomRecipe:
    """A recipe of one of the mod's own types.

    Each ingredient belongs to the slot with the same number. The slots after the last ingredient have to be empty.
    ``values`` sets the type's fields, and those left out get their default. A block position is written ``[x, y, z]``.
    """
    recipe_id: str
    type_id: str
    ingredients: list[str]
    result: str
    count: int = 1
    values: dict[str, bool | int | float | str | list] = field(default_factory=dict)
    result_nbt: str = ""

    def recipe_type(self) -> str:
        return "custom"

    def to_dict(self) -> dict:
        return {
            "type": self.recipe_type(),
            "recipe_id": self.recipe_id,
            "type_id": self.type_id,
            "ingredients": self.ingredients,
            "result": self.result,
            "count": self.count,
            "values": self.values,
        } | _nbt_part(self)

    @classmethod
    def from_dict(cls, data: dict) -> CustomRecipe:
        return cls(
            data["recipe_id"], data["type_id"], data["ingredients"], data["result"], data.get("count", 1),
            data.get("values", {}), data.get("result_nbt", ""),
        )


RECIPE_TYPES = {
    "crafting_shaped": ShapedRecipe,
    "crafting_shapeless": ShapelessRecipe,
    "smelting": SmeltingRecipe,
    "blasting": BlastingRecipe,
    "smoking": SmokingRecipe,
    "campfire_cooking": CampfireRecipe,
    "stonecutting": StonecuttingRecipe,
    "smithing_transform": SmithingRecipe,
    "brewing": BrewingRecipe,
    "custom": CustomRecipe,
}


def recipe_from_dict(data: dict) -> Recipe:
    """Deserialize a recipe from a dict based on its 'type' field."""
    rtype = data.get("type", "")
    cls = RECIPE_TYPES.get(rtype)
    if cls is None:
        raise ValueError(f"Unknown recipe type: {rtype!r}")
    return cls.from_dict(data)
