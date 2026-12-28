"""Undo and redo for a whole project.

Every edit goes through a session::

    session = EditSession(project)
    with session.change("Harder ruby ore"):
        project.get_block("ruby_ore").hardness = 4.0
    session.undo()

Undoing puts copies back into the project, so look things up by ID again afterwards and don't keep hold of a block or
recipe from before.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path

from mcstudio.model.project import ModProject
from mcstudio.validate import Problem, validate


@dataclass
class Mark:
    """Follows one change: whether undo has taken it back. Redo brings it back again."""

    undone: bool = False


@dataclass
class _Step:
    label: str
    before: dict  # only the parts of the project that changed
    after: dict
    merge: str | None = None
    marks: list[Mark] = field(default_factory=list)


def _same(a, b) -> bool:
    """Equal, and of the same types all the way down: 1, 1.0 and True are three different values in a mod."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        # The order of a dict's keys is part of the exported files
        return list(a) == list(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(map(_same, a, b))
    if is_dataclass(a):
        return all(_same(getattr(a, f.name), getattr(b, f.name)) for f in fields(a))
    return a == b


class EditSession:
    """A project being edited, and the steps that lead back and forward."""

    def __init__(self, project: ModProject, limit: int = 200) -> None:
        if limit < 1:
            raise ValueError("A session has to remember at least one step")
        self.project = project
        self.limit = limit
        self._state = self._copy()
        self._undo: list[_Step] = []
        self._redo: list[_Step] = []
        self._depth = 0
        self.last_change = Mark()  # an editor can keep this, to know later whether its save still holds
        # The step the saved file ends with. None is the project as it was opened, False is a step that is gone
        self._saved: _Step | None | bool = None

    # --- Changing things ---

    @contextmanager
    def change(self, label: str, merge: str | None = None) -> Iterator[ModProject]:
        """Everything done inside is one step to undo. If something goes wrong inside, none of it happens.

        Steps that follow each other with the same ``merge`` name become one, so dragging a slider is a single undo.
        A change inside another change is part of that one.
        """
        if self._depth:
            before = self._copy()
        else:
            self._catch_up()
            before = self._state
            self.last_change = Mark()
        mark = self.last_change
        self._depth += 1
        try:
            yield self.project
        except BaseException:
            self._put_back(before)
            if self._depth == 1:
                mark.undone = True
            raise
        finally:
            self._depth -= 1
        if not self._depth:
            self._record(label, merge, mark)

    def undo(self) -> str | None:
        """Take the last step back. Returns what it was called, or None if there was nothing to undo."""
        return self._move(self._undo, self._redo, "before")

    def redo(self) -> str | None:
        """Take the last undone step again. Returns what it was called, or None if there was nothing to redo."""
        return self._move(self._redo, self._undo, "after")

    @property
    def undo_label(self) -> str | None:
        return self._undo[-1].label if self._undo else None

    @property
    def redo_label(self) -> str | None:
        return self._redo[-1].label if self._redo else None

    # --- The project as a whole ---

    @property
    def modified(self) -> bool:
        """Whether the project is different from the file it was last saved to or opened from."""
        return (self._undo[-1] if self._undo else None) is not self._saved or bool(self._differences())

    def save(self, path: str | Path) -> Path:
        self._catch_up()
        path = self.project.save(path)
        self._saved = self._undo[-1] if self._undo else None
        return path

    def problems(self) -> list[Problem]:
        """What the validation engine says about the project right now."""
        return validate(self.project)

    # --- Inside ---

    def _copy(self) -> dict:
        return {f.name: deepcopy(getattr(self.project, f.name)) for f in fields(self.project)}

    def _differences(self) -> list[str]:
        return [name for name, value in self._state.items() if not _same(value, getattr(self.project, name))]

    def _record(self, label: str, merge: str | None = None, mark: Mark | None = None) -> None:
        names = self._differences()
        if not names:
            return
        step = _Step(
            label, {n: self._state[n] for n in names}, {n: deepcopy(getattr(self.project, n)) for n in names}, merge,
            [mark] if mark else [],
        )
        self._state.update(step.after)
        last = self._undo[-1] if self._undo else None
        if last and merge is not None and last.merge == merge and not self._redo and last is not self._saved:
            last.before = {**step.before, **last.before}
            last.after = {**last.after, **step.after}
            last.marks += step.marks
            return
        if any(step is self._saved for step in self._redo):
            self._saved = False
        self._redo.clear()
        self._undo.append(step)
        if len(self._undo) > self.limit:
            gone = self._undo.pop(0)
            if self._saved is None or self._saved is gone:
                self._saved = False

    def _catch_up(self) -> None:
        """Turn edits made outside the session into a step, so that undoing never throws them away."""
        self._record("Other changes")

    def _move(self, source: list[_Step], target: list[_Step], side: str) -> str | None:
        if self._depth:
            raise RuntimeError("Can't undo or redo in the middle of a change")
        self._catch_up()
        if not source:
            return None
        step = source.pop()
        target.append(step)
        self._state.update(getattr(step, side))
        self._put_back(getattr(step, side))
        for mark in step.marks:
            mark.undone = side == "before"
        return step.label

    def _put_back(self, parts: dict) -> None:
        for name, value in parts.items():
            current = getattr(self.project, name)
            if isinstance(current, list) and isinstance(value, list):
                current[:] = deepcopy(value)
            else:
                setattr(self.project, name, deepcopy(value))
