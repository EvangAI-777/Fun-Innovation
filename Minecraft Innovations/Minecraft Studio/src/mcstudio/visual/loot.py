"""The loot table editor: a table, its pools and their entries, as a tree to click through.

::

    editor = LootTableEditor.create(session, "chests/ruins", "chest")
    pool = editor.add_pool(rolls=(2, 4))
    editor.add_entry(pool, "ruby", count=(1, 3))
    editor.add_entry(pool, kind="empty")
    editor.set_chance(pool, 0, 0.25)
    editor.average_drops()   # {'ruby': 1.5}

Pools and entries are counted from 0. Every method changes the project right away, as one step to undo. The methods with
sliders take a ``drag`` name: calls that follow each other with the same one are a single step.
"""

from __future__ import annotations

from copy import deepcopy
from math import ceil, gcd

from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.validate import Problem

from .session import EditSession

_MOST_WEIGHT = 1000  # weights are whole numbers, and small ones are easier to read
_BIGGEST_TOTAL = 2**31 - 1 - 1000  # Minecraft adds them up in an int; the rest is for rounding
_SMALLEST_CHANCE = 1e-7


class LootTableEditor:
    """One loot table of the project."""

    def __init__(self, session: EditSession, table_id: str) -> None:
        self.session = session
        self.table_id = table_id
        self.table  # noqa: B018 -- complains right away when there is no such table

    @classmethod
    def create(cls, session: EditSession, table_id: str, table_type: str = "block") -> LootTableEditor:
        """Add an empty table to the project."""
        if any(t.table_id == table_id for t in session.project.loot_tables):
            raise ValueError(f"The project already has a loot table {table_id!r}")
        with session.change(f"Add loot table {table_id}") as project:
            project.add_loot_table(LootTable(table_id, table_type))
        return cls(session, table_id)

    # --- Looking ---

    @property
    def table(self) -> LootTable:
        """The table as it is now. Look it up again after an undo."""
        table = next((t for t in self.session.project.loot_tables if t.table_id == self.table_id), None)
        if table is None:
            raise ValueError(f"The project has no loot table {self.table_id!r}")
        return table

    def pool(self, pool: int) -> LootPool:
        return self._at(self.table.pools, pool, "pool")

    def entry(self, pool: int, entry: int) -> LootEntry:
        return self._at(self.pool(pool).entries, entry, f"entry in pool {pool}")

    def problems(self) -> list[Problem]:
        where = f"loot table {self.table_id!r}"
        return [p for p in self.session.problems() if p.where == where]

    # --- Pools ---

    def add_pool(self, rolls: int | tuple[int, int] = 1, bonus_rolls: float = 0.0) -> int:
        """Add an empty pool at the end. Returns its number."""
        low, high = _range(rolls)
        with self._change("Add pool"):
            self.table.add_pool(LootPool(low, high, bonus_rolls))
        return len(self.table.pools) - 1

    def remove_pool(self, pool: int) -> None:
        self.pool(pool)
        with self._change("Remove pool"):
            del self.table.pools[pool]

    def copy_pool(self, pool: int) -> int:
        """Put a copy right after a pool. Returns the copy's number."""
        copy = deepcopy(self.pool(pool))
        with self._change("Copy pool"):
            self.table.pools.insert(pool + 1, copy)
        return pool + 1

    def set_rolls(
        self, pool: int, rolls: int | tuple[int, int], bonus_rolls: float | None = None, drag: str | None = None,
    ) -> None:
        """How many times the pool picks an entry, and how many more for each point of luck."""
        found = self.pool(pool)
        low, high = _range(rolls)
        with self._change("Set rolls", drag):
            found.rolls_min, found.rolls_max = low, high
            if bonus_rolls is not None:
                found.bonus_rolls = bonus_rolls

    # --- Entries ---

    def add_entry(
        self, pool: int, name: str = "", count: int | tuple[int, int] = 1, weight: int = 1,
        kind: LootEntryType | str = LootEntryType.ITEM,
    ) -> int:
        """Add an item, tag, other table or nothing at all to a pool. Returns its number."""
        found, kind = self.pool(pool), LootEntryType(kind)
        if not name and kind != LootEntryType.EMPTY:
            raise ValueError(f"An entry of kind {kind.value!r} needs a name")
        low, high = _range(count)
        _check_weight(weight)
        with self._change(f"Add {name or 'an empty entry'}"):
            found.add_entry(LootEntry(name, weight, low, high, entry_type=kind))
        return len(found.entries) - 1

    def remove_entry(self, pool: int, entry: int) -> None:
        name = self.entry(pool, entry).item_id
        with self._change(f"Remove {name or 'an empty entry'}"):
            del self.pool(pool).entries[entry]

    def move_entry(self, pool: int, entry: int, to_pool: int, to: int | None = None) -> None:
        """Drag an entry to a place in the same or another pool. Without a place it goes last."""
        moved, target = self.entry(pool, entry), self.pool(to_pool)
        length = len(target.entries) - (pool == to_pool)
        to = length if to is None else to
        if not 0 <= to <= length:
            raise ValueError(f"Pool {to_pool} has places 0 to {length}, got {to}")
        with self._change(f"Move {moved.item_id or 'an empty entry'}"):
            del self.pool(pool).entries[entry]
            target.entries.insert(to, moved)

    def set_count(self, pool: int, entry: int, count: int | tuple[int, int], drag: str | None = None) -> None:
        found = self.entry(pool, entry)
        low, high = _range(count)
        with self._change("Set count", drag):
            found.count_min, found.count_max = low, high

    def set_weight(self, pool: int, entry: int, weight: int, drag: str | None = None) -> None:
        """How often this entry is picked, compared with the others in its pool."""
        found = self.entry(pool, entry)
        _check_weight(weight)
        with self._change("Set weight", drag):
            found.weight = weight

    # --- Chances ---

    def chances(self, pool: int) -> list[float]:
        """How likely each entry is to be picked in one roll, from 0 to 1.

        An entry whose conditions fail drops out of that roll, so this is the chance when all conditions are met.
        """
        weights = [max(e.weight, 0) for e in self.pool(pool).entries]
        return [w / sum(weights) if sum(weights) else 0.0 for w in weights]

    def set_chance(self, pool: int, entry: int, chance: float, drag: str | None = None) -> float:
        """Drag one entry's chance. The others share what is left, in the same proportions as before.

        Weights are whole numbers, so the chance can end up a tiny bit different. Returns what it became.
        """
        self.entry(pool, entry)
        entries = self.pool(pool).entries
        if len(entries) == 1:
            raise ValueError("The only entry of a pool is always picked. Add an empty entry to make it less likely")
        if not 0 < chance < 1:
            raise ValueError(f"The chance must be between 0 and 1, got {chance}")
        if chance < _SMALLEST_CHANCE:
            raise ValueError(f"The chance can't be below 1 in {round(1 / _SMALLEST_CHANCE):,}, got {chance}")
        others = [max(e.weight, 0) for i, e in enumerate(entries) if i != entry]
        if not sum(others):
            others = [1] * len(others)
        shares = [w / sum(others) * (1 - chance) for w in others]
        shares.insert(entry, chance)
        weights = _whole_weights(shares)
        with self._change("Set chance", drag):
            for found, weight in zip(entries, weights):
                found.weight = weight
        return self.chances(pool)[entry]

    def average_drops(self, luck: float = 0) -> dict[str, float]:
        """How much of everything the table gives on average, when every condition except random chance is met.

        Tags count as ``#tag``. Another of the mod's tables is added in, and one that can't be looked up counts by its name.
        """
        return self._average(self.table, luck, (self.table_id,))

    # --- Conditions and functions ---

    def set_condition(
        self, condition: LootCondition | str, on: bool = True, *, pool: int, entry: int | None = None,
        drag: str | None = None, **settings,
    ) -> None:
        """Tick or untick a condition of a pool, or of one of its entries, with its settings such as ``chance``."""
        part = self.pool(pool) if entry is None else self.entry(pool, entry)
        condition = LootCondition(condition)
        self._set(part.conditions, part.condition_params, condition, on, settings, drag)

    def set_function(
        self, function: LootFunction | str, on: bool = True, *, pool: int, entry: int, drag: str | None = None, **settings,
    ) -> None:
        """Tick or untick something that is done to the item, with its settings such as ``nbt``."""
        function = LootFunction(function)
        if function == LootFunction.SET_COUNT:
            raise ValueError("Use set_count for the count")
        found = self.entry(pool, entry)
        self._set(found.functions, found.function_params, function, on, settings, drag)

    # --- Inside ---

    def _change(self, label: str, drag: str | None = None):
        return self.session.change(f"{label} in {self.table_id}", drag and f"loot table {self.table_id} {drag}")

    def _at(self, things: list, index: int, what: str):
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(things):
            raise ValueError(f"Loot table {self.table_id!r} has no {what} number {index}")
        return things[index]

    def _set(self, chosen: list, params: dict, thing, on: bool, settings: dict, drag: str | None) -> None:
        with self._change(f"{'Set' if on else 'Remove'} {thing.value}", drag):
            if not on:
                chosen[:] = [t for t in chosen if t != thing]
                params.pop(thing.value, None)
                return
            if thing not in chosen:
                chosen.append(thing)
            if settings:
                params[thing.value] = {**params.get(thing.value, {}), **settings}

    def _average(self, table: LootTable, luck: float, path: tuple[str, ...]) -> dict[str, float]:
        project = self.session.project
        found: dict[str, float] = {}
        for pool in table.pools:
            rolls = (pool.rolls_min + pool.rolls_max) / 2 + pool.bonus_rolls * luck
            for entry, share in zip(pool.entries, _shares(pool)):
                times = max(rolls, 0) * share * _chance(pool)
                if entry.entry_type == LootEntryType.EMPTY or not times:
                    continue
                own = entry.item_id.removeprefix(f"{project.mod_id}:")
                other = next((t for t in project.loot_tables if t.table_id == own), None)
                if entry.entry_type == LootEntryType.TABLE and other and own not in path:
                    drops = self._average(other, luck, (*path, own))
                else:
                    tag = "#" if entry.entry_type == LootEntryType.TAG else ""
                    drops = {tag + entry.item_id.removeprefix("#"): 1}
                count = (entry.count_min + entry.count_max) / 2
                for name, amount in drops.items():
                    found[name] = found.get(name, 0) + times * amount * count
        return found


def _chance(part: LootPool | LootEntry) -> float:
    """The part's random chance, or 1 without one."""
    chance = 1.0
    for condition, default in ((LootCondition.RANDOM_CHANCE, 0.5), (LootCondition.RANDOM_CHANCE_WITH_LOOTING, 0.025)):
        if condition in part.conditions:
            chance *= min(max(part.condition_params.get(condition.value, {}).get("chance", default), 0), 1)
    return chance


def _shares(pool: LootPool) -> list[float]:
    """How often each entry is picked in one roll. One whose random chance fails leaves its share to the others."""
    weights, chances = [max(e.weight, 0) for e in pool.entries], [_chance(e) for e in pool.entries]
    random = [i for i, c in enumerate(chances) if 0 < c < 1]
    if len(random) > 12:  # too many combinations to go through, and by then the difference is small
        weights = [w * c for w, c in zip(weights, chances)]
        return [w / sum(weights) if sum(weights) else 0.0 for w in weights]
    shares = [0.0] * len(weights)
    for mask in range(2 ** len(random)):
        there, likely = [c > 0 for c in chances], 1.0
        for bit, i in enumerate(random):
            there[i] = bool(mask >> bit & 1)
            likely *= chances[i] if there[i] else 1 - chances[i]
        total = sum(w for w, t in zip(weights, there) if t)
        for i, weight in enumerate(weights):
            if there[i] and total:
                shares[i] += likely * weight / total
    return shares


def _whole_weights(shares: list[float]) -> list[int]:
    """The smallest whole numbers in about these proportions, within half a percent. Nothing drops to zero."""
    for total in range(len(shares), _MOST_WEIGHT + 1):
        weights = [max(round(s * total), 1) if s else 0 for s in shares]
        if all(abs(w / sum(weights) - s) <= 0.005 * s for w, s in zip(weights, shares)):
            break
    else:  # a chance this small needs bigger numbers
        total = min(ceil(200 / min(s for s in shares if s)), _BIGGEST_TOTAL)
        weights = [max(round(s * total), 1) if s else 0 for s in shares]
    divisor = gcd(*weights)
    return [w // divisor for w in weights]


def _range(value: int | tuple[int, int]) -> tuple[int, int]:
    low, high = value if isinstance(value, (tuple, list)) else (value, value)
    if low < 0 or high < low:
        raise ValueError(f"Expected a number or a lowest and highest one, got {value}")
    return low, high


def _check_weight(weight: int) -> None:
    if weight < 1:
        raise ValueError(f"A weight must be at least 1, got {weight}")
