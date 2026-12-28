"""The entity AI editor, and the goals and spawn rules it brought along."""

import json
import random

import pytest

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.entity import _TARGET_GOALS, generate_entity_class, spawn_placement
from mcstudio.export.base import export_project
from mcstudio.model import Block, ModProject
from mcstudio.model.entity import AIGoal, AIGoalType, EntityBase, EntityType, MobCategory, SpawnRules
from mcstudio.validate import validate
from mcstudio.visual import EditSession, EntityEditor
from mcstudio.visual.entity import _CONTROLS, settings_of


@pytest.fixture
def session():
    return EditSession(ModProject("beasts", "Beasts"))


@pytest.fixture
def editor(session):
    editor = EntityEditor.create(session, "hound", "tamable_animal")
    for goal in ("float_swim", "melee_attack", "wander_randomly", "hurt_by_target"):
        editor.add_goal(goal)
    return editor


def order(editor):
    return [f"{g.priority} {g.goal_type.value}" for g in editor.goals]


class TestGoals:
    def test_two_lists(self, editor):
        assert order(editor) == ["0 float_swim", "1 melee_attack", "2 wander_randomly", "0 hurt_by_target"]
        assert editor.add_goal("panic", 1, speed=2.0) == 1
        assert editor.add_goal("owner_hurt_target", 0) == 4
        assert order(editor) == [
            "0 float_swim", "1 panic", "2 melee_attack", "3 wander_randomly", "0 owner_hurt_target", "1 hurt_by_target",
        ]
        editor.remove_goal(0)
        assert order(editor)[0] == "0 panic"

    def test_dragging(self, session, editor):
        editor.move_goal(2, 0)
        assert order(editor)[:3] == ["0 wander_randomly", "1 float_swim", "2 melee_attack"]
        assert session.undo_label == "Move wander_randomly of hound"
        session.undo()
        assert order(editor)[2] == "2 wander_randomly"
        with pytest.raises(ValueError, match="places 0 to 2"):
            editor.move_goal(0, 3)
        with pytest.raises(ValueError, match="places 3 to 3"):
            editor.move_goal(3, 2)

    def test_random_edits(self, editor):
        rng = random.Random(5)
        for _ in range(300):
            goals = editor.goals
            index = rng.randrange(len(goals))
            if rng.random() < 0.4 and len(goals) > 2:
                editor.remove_goal(index)
                assert editor.goals != goals and len(editor.goals) == len(goals) - 1
            elif rng.random() < 0.5:
                goal = rng.choice(editor.available_goals())
                added = editor.add_goal(goal)
                assert editor.goals[added].goal_type == goal
            else:
                peers = [i for i, g in enumerate(goals) if (g.goal_type in _TARGET_GOALS) == (goals[index].goal_type in _TARGET_GOALS)]
                to = rng.choice(peers)
                editor.move_goal(index, to)
                assert editor.goals[to].goal_type == goals[index].goal_type
            for target in (False, True):
                priorities = [g.priority for g in editor.goals if (g.goal_type in _TARGET_GOALS) == target]
                assert priorities == list(range(len(priorities)))

    def test_settings(self, session, editor):
        assert settings_of("ranged_attack") == {"interval": 20, "range": 15.0, "speed": 1.0}
        assert settings_of("flee_entity")["distance"] == 6.0 and settings_of("look_at_player") == {"distance": 8.0}
        editor.set_goal(1, speed=1.1, drag="speed")
        editor.set_goal(1, speed=1.3, drag="speed")
        assert editor.goals[1].params == {"speed": 1.3}
        editor.set_goal(1, speed=None)
        assert editor.goals[1].params == {}
        session.undo()
        session.undo()
        assert editor.goals[1].params == {} and session.undo_label == "Add hurt_by_target to hound"
        for change in (lambda: editor.set_goal(1, distance=2), lambda: editor.add_goal("panic", item="x")):
            with pytest.raises(ValueError, match="no setting"):
                change()

    def test_only_goals_that_fit(self, session):
        monster = EntityEditor.create(session, "fiend", EntityBase.MONSTER)
        for goal in ("breed", "follow_owner"):
            assert AIGoalType(goal) not in monster.available_goals()
            with pytest.raises(ValueError, match="can't have"):
                monster.add_goal(goal)
        assert EntityEditor.create(session, "statue", "living_entity").available_goals() == []
        assert len(EntityEditor.create(session, "blob", "mob").available_goals()) == len(AIGoalType) - 6
        with pytest.raises(ValueError, match="already has"):
            EntityEditor.create(session, "blob")
        for index in (-1, 0, True):
            with pytest.raises(ValueError, match="no goal number"):
                monster.remove_goal(index)

    def test_conflicts(self, editor):
        assert editor.conflicts() == [] and set(_CONTROLS) == set(AIGoalType)
        assert editor.shares_controls(1) == [2] and editor.shares_controls(0) == []
        editor.move_goal(2, 0)
        conflict, = editor.conflicts()
        assert (conflict.first, conflict.second) == (0, 2) and "Put wander_randomly lower" in conflict.message
        editor.move_goal(0, 2)
        editor.add_goal("melee_attack")
        assert [c.message for c in editor.conflicts()] == [
            "melee_attack is there twice", "wander_randomly comes before melee_attack, so it interrupts it. Put wander_randomly lower",
        ]


class TestAttributesAndSpawning:
    def test_attributes(self, session, editor):
        assert {"max_health", "movement_speed", "attack_damage"} <= set(editor.available_attributes())
        editor.set_attribute("max_health", 20.0)
        editor.set_attribute("armor", 2.0)
        for value in (25.0, 30.0):
            editor.set_attribute("max_health", value, drag="health")
        assert [(a.attribute, a.value) for a in editor.entity.attributes] == [("max_health", 30.0), ("armor", 2.0)]
        session.undo()
        editor.set_attribute("armor", None)
        assert [(a.attribute, a.value) for a in editor.entity.attributes] == [("max_health", 20.0)]

    def test_spawning(self, session, editor):
        editor.set_spawning(max_light=7, blocks=["#minecraft:dirt"])
        editor.set_spawning(weight=3)
        rules = editor.entity.spawn_rules
        assert (rules.category, rules.weight, rules.max_light) == (MobCategory.CREATURE, 3, 7) and editor.problems() == []
        editor.stop_spawning()
        assert editor.entity.spawn_rules is None
        with pytest.raises(ValueError, match="No spawn rule 'moon'"):
            editor.set_spawning(moon="full")
        monster = EntityEditor.create(session, "fiend", EntityBase.MONSTER)
        monster.set_spawning(min_y=0)
        assert monster.entity.spawn_rules.category == MobCategory.MONSTER

    def test_save_files(self):
        rules = SpawnRules(min_light=0, blocks=["stone"], max_y=-5)
        assert SpawnRules.from_dict(json.loads(json.dumps(rules.to_dict()))) == rules
        assert set(SpawnRules().to_dict()) == {"category", "weight", "min_group", "max_group", "biomes"}

    @pytest.mark.parametrize("rules, message", [
        (dict(min_light=9, max_light=3), "from 9 to 3, which is never"),
        (dict(max_light=16), "must be 0 to 15"),
        (dict(min_y=400), "which is never"),
        (dict(blocks=["minecraft:stonne"]), "Did you mean 'minecraft:stone'"),
    ])
    def test_problems(self, session, editor, rules, message):
        editor.set_spawning(**rules)
        problem, = editor.problems()
        assert message in problem.message


class TestJava:
    def java(self, base, goals=(), rules=None, version="1.21.4"):
        return generate_entity_class(EntityType("a", base, goals=list(goals), spawn_rules=rules), "com.x", McVersion(version))

    def test_minecrafts_own_rules_when_nothing_is_set(self):
        entity = EntityType("a", EntityBase.MONSTER, spawn_rules=SpawnRules(weight=3))
        assert spawn_placement(entity, "com.x")[2] == "checkMonsterSpawnRules"
        assert "checkSpawnRules" not in self.java(EntityBase.MONSTER, rules=SpawnRules(weight=3))
        entity.spawn_rules = SpawnRules(min_light=0)
        assert spawn_placement(entity, "com.x") == ("ON_GROUND", "com.x.AEntity", "checkSpawnRules")

    def test_only_what_is_set_replaces_minecrafts_rules(self):
        light = self.java(EntityBase.MONSTER, rules=SpawnRules(max_light=4))
        assert "PEACEFUL" in light and "isDarkEnough" not in light and "checkMobSpawnRules" in light and ">=" not in light
        block = self.java(EntityBase.MONSTER, rules=SpawnRules(blocks=["minecraft:stone"]), version="1.20.4")
        assert "isDarkEnough" in block and "checkMobSpawnRules" not in block and "MobSpawnType reason" in block
        animal = self.java(EntityBase.ANIMAL, rules=SpawnRules(min_y=0))
        assert "isBrightEnough" in animal and "ANIMALS_SPAWNABLE_ON" in animal and "pos.getY() >= 0" in animal
        assert "checkSurfaceWater" in self.java(EntityBase.WATER_ANIMAL, rules=SpawnRules(max_light=4))
        assert "FluidTags.WATER" in self.java(EntityBase.WATER_ANIMAL, rules=SpawnRules(max_y=4))

    def test_whom_to_attack(self):
        def attack(target, version):
            return self.java(EntityBase.MOB, [AIGoal(AIGoalType.NEAREST_ATTACKABLE_TARGET, 0, {"target": target})], version=version)

        assert "(this, Player.class, true)" in attack("minecraft:player", "1.21.4")
        assert "(target, level) -> target.getType() == EntityType.ZOMBIE)" in attack("minecraft:zombie", "1.21.4")
        assert "false, target -> target.getType() == EntityType.ZOMBIE)" in attack("zombie", "1.20.4")
        assert "BuiltInRegistries.ENTITY_TYPE.getValue(" in attack("other:thing", "1.21.4")

    def test_short_names_of_own_things(self, session, tmp_path):
        session.project.add_block(Block("turf"))
        editor = EntityEditor.create(session, "hound")
        editor.add_goal("flee_entity", target="hound")
        editor.set_spawning(blocks=["turf"])
        assert validate(session.project) == []
        java = next(export_project(session.project, "fabric", tmp_path).rglob("HoundEntity.java")).read_text()
        assert java.count('ResourceLocation.fromNamespaceAndPath("beasts", "hound")') == 1
        assert 'ResourceLocation.fromNamespaceAndPath("beasts", "turf")' in java

    def test_taming(self):
        assert "tame(player)" in self.java(EntityBase.TAMABLE_ANIMAL)
        assert "setOrderedToSit" not in self.java(EntityBase.TAMABLE_ANIMAL)
        assert "setOrderedToSit" in self.java(EntityBase.TAMABLE_ANIMAL, [AIGoal(AIGoalType.SIT_WHEN_ORDERED)])
        assert "mobInteract" not in self.java(EntityBase.ANIMAL)
