"""The entity AI editor: what a mob wants, in which order, and where it spawns.

::

    editor = EntityEditor(session, "gem_hound")
    editor.add_goal("melee_attack")
    editor.add_goal("nearest_attackable_target", target="minecraft:zombie")
    editor.move_goal(0, 1)
    editor.conflicts()       # goals that get in each other's way
    editor.set_spawning(max_light=7, blocks=["#minecraft:dirt"])

A mob's goals are two lists. *Targets* pick whom to attack, and everything else is *behavior*. In both, the first goal is
the most important. Every method changes the project right away, as one step to undo.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

from mcstudio.codegen.entity import _TARGET_GOALS, _goal_fits, _java_base
from mcstudio.model.entity import AIGoal, AIGoalType, EntityAttribute, EntityBase, EntityType, MobCategory, SpawnRules
from mcstudio.validate import _GOAL_PARAMS, Problem, vanilla_names

from .session import EditSession

# What each goal needs to have for itself while it runs. Two goals that need the same thing take turns
_CONTROLS = {
    AIGoalType.FLOAT_SWIM: "jump",
    AIGoalType.MELEE_ATTACK: "move look",
    AIGoalType.RANGED_ATTACK: "move look",
    AIGoalType.WANDER_RANDOMLY: "move",
    AIGoalType.LOOK_AT_PLAYER: "look",
    AIGoalType.RANDOM_LOOK_AROUND: "move look",
    AIGoalType.FLEE_ENTITY: "move",
    AIGoalType.PANIC: "move",
    AIGoalType.BREED: "move look",
    AIGoalType.TEMPT: "move look",
    AIGoalType.FOLLOW_PARENT: "",
    AIGoalType.EAT_BLOCK: "move look jump",
    AIGoalType.LEAP_AT_TARGET: "jump move",
    AIGoalType.FOLLOW_OWNER: "move look",
    AIGoalType.SIT_WHEN_ORDERED: "jump move",
    **{goal: "target" for goal in _TARGET_GOALS},
}
# Something to do when there is nothing to do
_IDLE_GOALS = {AIGoalType.WANDER_RANDOMLY, AIGoalType.LOOK_AT_PLAYER, AIGoalType.RANDOM_LOOK_AROUND}

# The defaults the generated code uses
_DEFAULTS = {"speed": 1.0, "interval": 20, "range": 15.0, "motion_y": 0.4, "item": "minecraft:wheat", "target": "minecraft:player",
             "start": 10.0, "stop": 2.0}
_DISTANCES = {AIGoalType.LOOK_AT_PLAYER: 8.0, AIGoalType.FLEE_ENTITY: 6.0}


@dataclass(frozen=True)
class GoalConflict:
    """Two goals in the wrong order. ``first`` and ``second`` are their numbers in ``EntityEditor.goals``."""
    first: int
    second: int
    message: str


def settings_of(goal_type: AIGoalType | str) -> dict:
    """The settings a goal has, with their defaults."""
    goal_type = AIGoalType(goal_type)
    return {
        name: _DISTANCES[goal_type] if name == "distance" else _DEFAULTS[name]
        for name in sorted(_GOAL_PARAMS.get(goal_type, ()))
    }


class EntityEditor:
    """One entity of the project."""

    def __init__(self, session: EditSession, entity_id: str) -> None:
        self.session = session
        self.entity_id = entity_id
        self.entity  # noqa: B018 -- complains right away when there is no such entity

    @classmethod
    def create(cls, session: EditSession, entity_id: str, base: EntityBase | str = EntityBase.PATH_FINDER_MOB) -> EntityEditor:
        """Add an entity to the project."""
        if any(e.entity_id == entity_id for e in session.project.entities):
            raise ValueError(f"The project already has an entity {entity_id!r}")
        with session.change(f"Add entity {entity_id}") as project:
            project.add_entity(EntityType(entity_id, EntityBase(base)))
        return cls(session, entity_id)

    @property
    def entity(self) -> EntityType:
        """The entity as it is now. Look it up again after an undo."""
        entity = next((e for e in self.session.project.entities if e.entity_id == self.entity_id), None)
        if entity is None:
            raise ValueError(f"The project has no entity {self.entity_id!r}")
        return entity

    def problems(self) -> list[Problem]:
        where = f"entity {self.entity_id!r}"
        return [p for p in self.session.problems() if p.where == where]

    # --- Goals ---

    @property
    def goals(self) -> list[AIGoal]:
        """All goals in the order in which they matter. Behavior comes first and then targets."""
        return sorted(self.entity.goals, key=lambda g: (g.goal_type in _TARGET_GOALS, g.priority))

    def available_goals(self) -> list[AIGoalType]:
        """The goals this kind of entity can have. A plain mob becomes a path-finding one by itself when it needs to."""
        base = self.entity.base_class
        base = EntityBase.PATH_FINDER_MOB if base == EntityBase.MOB else base
        return [g for g in AIGoalType if _goal_fits(g, base)]

    def add_goal(self, goal_type: AIGoalType | str, at: int | None = None, **settings) -> int:
        """Add a goal at a place in its own list, or last. Returns its number in ``goals``."""
        goal_type = AIGoalType(goal_type)
        if goal_type not in self.available_goals():
            raise ValueError(f"A {self.entity.base_class.value} can't have the goal {goal_type.value!r}")
        _check_settings(goal_type, settings)
        goal = AIGoal(goal_type, 0, settings)
        behavior, targets = self._lists()
        chosen = targets if goal_type in _TARGET_GOALS else behavior
        at = len(chosen) if at is None else at
        if not 0 <= at <= len(chosen):
            raise ValueError(f"The new goal can go in places 0 to {len(chosen)}, got {at}")
        chosen.insert(at, goal)
        self._put(behavior, targets, f"Add {goal_type.value} to")
        return at + (len(behavior) if chosen is targets else 0)

    def remove_goal(self, goal: int) -> None:
        old, at, chosen, lists = self._find(goal)
        del chosen[at]
        self._put(*lists, f"Remove {old.goal_type.value} from")

    def move_goal(self, goal: int, to: int) -> None:
        """Drag a goal to another place, both as numbers in ``goals``. Targets and behavior each stay in their own list."""
        old, at, chosen, lists = self._find(goal)
        start = goal - at
        if not start <= to < start + len(chosen):
            raise ValueError(f"The goal {old.goal_type.value!r} can go in places {start} to {start + len(chosen) - 1}, got {to}")
        chosen.insert(to - start, chosen.pop(at))
        self._put(*lists, f"Move {old.goal_type.value} of")

    def set_goal(self, goal: int, drag: str | None = None, **settings) -> None:
        """Change some of a goal's settings. ``None`` puts one back to its default."""
        old, at, chosen, lists = self._find(goal)
        _check_settings(old.goal_type, settings)
        params = {name: value for name, value in {**old.params, **settings}.items() if value is not None}
        chosen[at] = replace(old, params=params)
        self._put(*lists, f"Set {', '.join(settings)} for {old.goal_type.value} of", drag, renumber=False)

    def shares_controls(self, goal: int) -> list[int]:
        """The goals that can't run at the same time as this one, because both want to walk, look around or jump."""
        goals = self.goals
        mine = _controls(self._find(goal)[0])
        return [i for i, g in enumerate(goals) if i != goal and mine & _controls(g)]

    def conflicts(self) -> list[GoalConflict]:
        """Goals in an order that is probably not meant."""
        found = []
        goals = [(i, g) for i, g in enumerate(self.goals) if _goal_fits(g.goal_type, _java_base(self.entity))]
        for i, first in goals:
            for j, second in goals:
                if first.priority >= second.priority or not _controls(first) & _controls(second):
                    continue
                name, other = first.goal_type.value, second.goal_type.value
                if first.goal_type in _IDLE_GOALS and second.goal_type not in _IDLE_GOALS:
                    found.append(GoalConflict(i, j, f"{name} comes before {other}, so it interrupts it. Put {name} lower"))
                elif first.goal_type == second.goal_type and first.params == second.params:
                    found.append(GoalConflict(i, j, f"{name} is there twice"))
        return found

    # --- Attributes ---

    def available_attributes(self) -> list[str]:
        """The attributes this version of Minecraft has."""
        return sorted(vanilla_names("attribute", self.session.project.mc_version))

    def set_attribute(self, attribute: str, value: float | None, drag: str | None = None) -> None:
        """Set health, speed and so on. ``None`` goes back to Minecraft's default."""
        entity, new = self.entity, EntityAttribute(attribute, value)
        kept = [a for a in entity.attributes if a.attribute != attribute]
        at = next((i for i, a in enumerate(entity.attributes) if a.attribute == attribute), len(kept))
        with self._change(f"Set {attribute} of", drag):
            entity.attributes = kept if value is None else [*kept[:at], new, *kept[at:]]

    # --- Spawning ---

    def set_spawning(self, drag: str | None = None, **rules) -> None:
        """Change some spawn rules, such as ``weight``, ``biomes``, ``max_light``, ``blocks`` or ``min_y``.

        The mob starts to spawn naturally with the first one.
        """
        entity = self.entity
        names = [f.name for f in fields(SpawnRules)]
        if unknown := [r for r in rules if r not in names]:
            raise ValueError(f"No spawn rule {unknown[0]!r}. Available: {', '.join(names)}")
        if "category" in rules:
            rules["category"] = MobCategory(rules["category"])
        elif not entity.spawn_rules:
            rules["category"] = _CATEGORIES.get(entity.base_class, MobCategory.CREATURE)
        with self._change("Set spawning of", drag):
            entity.spawn_rules = replace(entity.spawn_rules or SpawnRules(), **rules)

    def stop_spawning(self) -> None:
        """Only spawn eggs and commands make the mob from now on."""
        with self._change("Stop spawning"):
            self.entity.spawn_rules = None

    # --- Inside ---

    def _change(self, label: str, drag: str | None = None):
        return self.session.change(f"{label} {self.entity_id}", drag and f"entity {self.entity_id} {drag}")

    def _lists(self) -> tuple[list[AIGoal], list[AIGoal]]:
        return tuple([g for g in self.goals if (g.goal_type in _TARGET_GOALS) == target] for target in (False, True))

    def _find(self, goal: int):
        """A goal, its place in its own list, that list, and both lists."""
        behavior, targets = lists = self._lists()
        if isinstance(goal, bool) or not isinstance(goal, int) or not 0 <= goal < len(behavior) + len(targets):
            raise ValueError(f"Entity {self.entity_id!r} has no goal number {goal}")
        chosen, at = (behavior, goal) if goal < len(behavior) else (targets, goal - len(behavior))
        return chosen[at], at, chosen, lists

    def _put(self, behavior, targets, label: str, drag: str | None = None, renumber: bool = True) -> None:
        entity = self.entity
        if renumber:
            behavior, targets = ([replace(g, priority=i) for i, g in enumerate(goals)] for goals in (behavior, targets))
        with self._change(label, drag):
            entity.goals = [*behavior, *targets]


_CATEGORIES = {EntityBase.MONSTER: MobCategory.MONSTER, EntityBase.WATER_ANIMAL: MobCategory.WATER_CREATURE}


def _controls(goal: AIGoal) -> set[str]:
    return set(_CONTROLS[goal.goal_type].split())


def _check_settings(goal_type: AIGoalType, settings: dict) -> None:
    known = settings_of(goal_type)
    if unknown := [s for s in settings if s not in known]:
        raise ValueError(f"The goal {goal_type.value!r} has no setting {unknown[0]!r}. It has: {', '.join(known) or 'none'}")
