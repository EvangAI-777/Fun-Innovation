"""The recipe type builder: new kinds of recipes for the machines a mod adds.

::

    builder = RecipeTypeEditor(session, "crushing")
    builder.set_inputs(2)
    builder.add_field(DataField("time", DataType.INTEGER, 100))
    builder.save()
    RecipeEditor(session, "ruby_dust", "mymod:crushing")

Changing a type that has recipes changes those too: a renamed field keeps its values, and a removed one takes them along.
"""

from __future__ import annotations

from copy import deepcopy

from mcstudio.model.data import DataField
from mcstudio.model.recipe import CustomRecipe, CustomRecipeType
from mcstudio.validate import Problem, validate

from .session import EditSession, Mark


class RecipeTypeEditor:
    """One recipe type being made or changed."""

    def __init__(self, session: EditSession, type_id: str) -> None:
        """Start a new type. Use ``open`` for one that is already in the project."""
        self.session = session
        self.type_id = type_id
        self.inputs = 1
        self.fields: list[DataField] = []
        self._opened: str | None = None
        self._names: dict[str, str] = {}  # name in the project -> name now, for fields that are still there
        self._saves: list[tuple[Mark, str | None, dict[str, str]]] = []  # each save, and the two above from before it

    @classmethod
    def open(cls, session: EditSession, type_id: str) -> RecipeTypeEditor:
        kind = session.project.get_recipe_type(type_id)
        if kind is None:
            raise ValueError(f"The project has no recipe type {type_id!r}")
        editor = cls(session, type_id)
        editor.inputs, editor.fields, editor._opened = kind.inputs, list(kind.fields), type_id
        editor._names = {f.name: f.name for f in kind.fields}
        return editor

    def rename(self, type_id: str) -> None:
        self.type_id = type_id

    def set_inputs(self, inputs: int) -> None:
        """How many slots the machine takes ingredients from."""
        if inputs < 1:
            raise ValueError("A recipe needs at least one input")
        self.inputs = inputs

    def add_field(self, field: DataField, index: int | None = None) -> None:
        if any(f.name == field.name for f in self.fields):
            raise ValueError(f"The type already has a field {field.name!r}")
        self.fields.insert(len(self.fields) if index is None else index, field)

    def remove_field(self, name: str) -> None:
        self.fields.remove(self._field(name))
        self._names = {old: now for old, now in self._names.items() if now != name}

    def change_field(self, name: str, field: DataField) -> None:
        """Give a field another name, type or default."""
        index = self.fields.index(self._field(name))
        if field.name != name and any(f.name == field.name for f in self.fields):
            raise ValueError(f"The type already has a field {field.name!r}")
        self.fields[index] = field
        self._names = {old: field.name if now == name else now for old, now in self._names.items()}

    def build(self) -> CustomRecipeType:
        return CustomRecipeType(self.type_id, self.inputs, list(self.fields))

    def problems(self) -> list[Problem]:
        """What the validation engine says about this type and its recipes, as if it were saved."""
        try:
            kind = self.build()
        except ValueError as e:
            return [Problem("error", f"recipe type {self.type_id!r}", str(e))]
        project = deepcopy(self.session.project)
        self._put(project, kind)
        about = {f"recipe type {self.type_id!r}"}
        about |= {f"recipe {r.recipe_id!r}" for r in project.recipes if isinstance(r, CustomRecipe) and r.type_id == self.type_id}
        return [p for p in validate(project) if p.where in about]

    def save(self) -> CustomRecipeType:
        """Put the type in the project, and bring its recipes up to date."""
        project, kind = self.session.project, self.build()
        target, names = self._target()
        if self.type_id != target and project.get_recipe_type(self.type_id):
            raise ValueError(f"The project already has a recipe type {self.type_id!r}")
        with self.session.change(f"{'Edit' if target else 'Add'} recipe type {self.type_id}"):
            self._put(project, kind)
        self._saves = [s for s in self._saves if not s[0].undone] + [(self.session.last_change, target, names)]
        self._opened = self.type_id
        self._names = {f.name: f.name for f in self.fields}
        return kind

    def _field(self, name: str) -> DataField:
        field = next((f for f in self.fields if f.name == name), None)
        if field is None:
            raise ValueError(f"The type has no field {name!r}")
        return field

    def _target(self) -> tuple[str | None, dict[str, str]]:
        """What the type and its fields are called in the project right now. Undoing a save also undoes the names it gave."""
        target, names = self._opened, self._names
        for mark, opened, before in reversed(self._saves):
            if mark.undone:
                target, names = opened, {old: names[now] for old, now in before.items() if now in names}
        return target, names

    def _put(self, project, kind: CustomRecipeType) -> None:
        target, known = self._target()
        index = next((i for i, t in enumerate(project.recipe_types) if t.type_id == target), None)
        if index is None:
            project.recipe_types.append(kind)
            return
        project.recipe_types[index] = kind
        for recipe in project.recipes:
            if isinstance(recipe, CustomRecipe) and recipe.type_id == target:
                recipe.type_id = kind.type_id
                recipe.values = {known[name]: value for name, value in recipe.values.items() if name in known}
