"""Potions and brewing: the model, the validator and the Java each loader gets."""

import json

import pytest

from mcstudio.export.base import export_project
from mcstudio.model import BrewingRecipe, Item, ModProject, Potion, PotionEffect
from mcstudio.validate import validate


@pytest.fixture
def project():
    project = ModProject("gems", "Gems")
    project.add_item(Item("ruby"))
    project.add_potion(Potion("deep/focus", [PotionEffect("speed", 1200, 1)], "Focus"))
    project.add_recipe(BrewingRecipe("brew", "ruby", "deep/focus"))
    return project


def java_of(project, tmp_path, loader):
    out = export_project(project, loader, tmp_path)
    return {p.name: p.read_text() for p in out.rglob("*.java")}, out


def test_save_files(project, tmp_path):
    project.save(tmp_path / "gems.json")
    again = ModProject.load(tmp_path / "gems.json")
    assert again.potions == project.potions and again.recipes == project.recipes


@pytest.mark.parametrize("make", [
    lambda: PotionEffect("speed", 0), lambda: PotionEffect("speed", amplifier=256), lambda: Potion("Big Potion"),
])
def test_limits(make):
    with pytest.raises(ValueError):
        make()


class TestValidation:
    def test_good(self, project):
        assert validate(project) == []

    @pytest.mark.parametrize("change, message", [
        (lambda p: p.add_recipe(BrewingRecipe("r", "ruby", "luck")), "uses the same ingredients as recipe 'brew'"),
        (lambda p: p.add_recipe(BrewingRecipe("r", "ruby", "ruby")), "result 'ruby' isn't a potion"),
        (lambda p: p.add_recipe(BrewingRecipe("r", "#minecraft:planks", "luck")), "is a tag"),
        (lambda p: p.add_recipe(BrewingRecipe("r", "ruby", "luck", "luck")), "brews a potion into itself"),
        (lambda p: p.add_potion(Potion("lost")), "no brewing recipe makes it"),
        (lambda p: p.potions[0].effects.append(PotionEffect("flying")), "effect 'flying' isn't an effect"),
        (lambda p: p.potions[0].effects.append(PotionEffect("minecraft:speed")), "has effect 'speed' more than once"),
        (lambda p: p.add_potion(Potion("deep-focus")), "same Java name"),
    ])
    def test_problems(self, project, change, message):
        change(project)
        assert any(message in p.message for p in validate(project)), validate(project)


class TestExport:
    @pytest.mark.parametrize("loader, version, call", [
        ("fabric", "1.21.4", "builder.addMix("), ("fabric", "1.20.4", "FabricBrewingRecipeRegistry.registerPotionRecipe("),
        ("neoforge", "1.21.4", "RegisterBrewingRecipesEvent event"), ("forge", "1.21.4", "BrewingRecipeRegisterEvent event"),
        ("neoforge", "1.20.4", "event.enqueueWork(() ->"), ("forge", "1.20.1", "event.enqueueWork(() ->"),
    ])
    def test_brewing(self, project, tmp_path, loader, version, call):
        project.mc_version = version
        java, _ = java_of(project, tmp_path, loader)
        brewing = java["GemsBrewing.java"]
        assert call in brewing and 'potion("minecraft:awkward")' in brewing and 'potion("gems:deep/focus")' in brewing
        assert "GemsBrewing.register(" in java["Gems.java"] and "GemsPotions.register(" in java["Gems.java"]
        assert 'new Potion("gems.deep.focus", new MobEffectInstance(effect("minecraft:speed"), 1200, 1))' in java["GemsPotions.java"]

    def test_architectury(self, project, tmp_path):
        java, out = java_of(project, tmp_path, "architectury")
        assert len(list(out.rglob("GemsBrewing.java"))) == 2 and not list((out / "common").rglob("GemsBrewing.java"))
        assert "GemsBrewing.register();" in java["GemsFabric.java"] and "GemsBrewing.register();" in java["GemsNeoForge.java"]

    def test_files(self, project, tmp_path):
        _, out = java_of(project, tmp_path, "fabric")
        lang = json.loads(next(out.rglob("en_us.json")).read_text())
        assert lang["item.minecraft.splash_potion.effect.gems.deep.focus"] == "Splash Potion of Focus"
        assert not list(out.rglob("brew.json"))
        assert not list(export_project(project, "datapack", tmp_path).rglob("brew.json"))
