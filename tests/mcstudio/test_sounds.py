"""Sound events: the model, sounds.json, registration and what the validator says about them."""

import json

import pytest

from mcstudio.export.base import PLACEHOLDER_SOUND, export_project
from mcstudio.model.entity import EntityBase, EntityType
from mcstudio.model.project import ModProject
from mcstudio.model.sound import Sound, SoundVariant
from mcstudio.validate import validate

LOADERS = ["fabric", "quilt", "forge", "neoforge"]


def project(*sounds: Sound, version: str = "1.21.4") -> ModProject:
    return ModProject("mm", "M", mc_version=version, sounds=list(sounds))


def found(p: ModProject) -> list[str]:
    return [str(problem) for problem in validate(p)]


class TestModel:
    def test_round_trip(self, tmp_path):
        p = project(Sound("roar", "Beast roars", [SoundVariant("a", volume=0.5, weight=3), SoundVariant("b", True)], 24.0))
        p.add_sound(Sound("plain"))
        p.add_entity(EntityType("beast", ambient_sound="roar", hurt_sound="minecraft:entity.wolf.hurt", death_sound="plain"))
        loaded = ModProject.load(p.save(tmp_path / "p.json"))
        assert loaded.sounds == p.sounds and loaded.entities == p.entities

    def test_old_projects_still_load(self, tmp_path):
        path = tmp_path / "p.json"
        path.write_text('{"mod_id": "mm", "name": "M"}')
        assert ModProject.load(path).sounds == []

    @pytest.mark.parametrize("make", [
        lambda: Sound("Bad ID"), lambda: Sound("a", fixed_range=0), lambda: SoundVariant("a", volume=0),
        lambda: SoundVariant("a", pitch=-1), lambda: SoundVariant("a", weight=0),
        lambda: SoundVariant("a", attenuation_distance=0),
    ])
    def test_limits(self, make):
        with pytest.raises(ValueError):
            make()

    def test_duplicate(self):
        with pytest.raises(ValueError, match="Duplicate sound"):
            project(Sound("a")).add_sound(Sound("a"))


class TestExport:
    @pytest.mark.parametrize("loader", [*LOADERS, "resourcepack"])
    def test_sounds_json(self, loader, tmp_path):
        p = project(
            Sound("hum"),
            Sound("beast.roar", "Beast roars", [
                SoundVariant("beast/roar", volume=0.5, stream=True), SoundVariant("hum", True),
                SoundVariant("entity.wolf.growl", True), SoundVariant("other:thing"),
            ]),
        )
        root = export_project(p, loader, tmp_path)
        assets = next(root.rglob("assets")) / "mm"
        assert json.loads((assets / "sounds.json").read_text()) == {
            "hum": {"sounds": [{"name": "mm:hum"}]},
            "beast.roar": {"subtitle": "subtitles.mm.beast.roar", "sounds": [
                {"name": "mm:beast/roar", "volume": 0.5, "stream": True},
                {"name": "mm:hum", "type": "event"},
                {"name": "entity.wolf.growl", "type": "event"},
                {"name": "other:thing"},
            ]},
        }
        files = {f.relative_to(assets / "sounds").as_posix() for f in assets.rglob("*.ogg")}
        assert files == {"hum.ogg", "beast/roar.ogg"}
        assert json.loads((assets / "lang" / "en_us.json").read_text())["subtitles.mm.beast.roar"] == "Beast roars"

    def test_placeholder_is_a_vorbis_file(self):
        data = PLACEHOLDER_SOUND.read_bytes()
        assert data.startswith(b"OggS") and b"\x01vorbis" in data[:64]

    @pytest.mark.parametrize("loader", LOADERS)
    @pytest.mark.parametrize("version", ["1.20.4", "1.21.4"])
    def test_registration(self, loader, version, tmp_path):
        root = export_project(project(Sound("beast.roar"), Sound("bell", fixed_range=9.5), version=version), loader, tmp_path)
        code = next(root.rglob("MmSounds.java")).read_text()
        assert " BEAST_ROAR = " in code and "createVariableRangeEvent(" in code
        assert ", 9.5f)" in code and "createFixedRangeEvent(" in code
        assert "MmSounds.register(" in next(root.rglob("Mm.java")).read_text()

    @pytest.mark.parametrize("version,get", [("1.20.4", "get"), ("1.21.4", "getValue")])
    def test_mob_sounds(self, version, get, tmp_path):
        p = project(Sound("roar"), version=version)
        p.add_entity(EntityType("beast", ambient_sound="roar", hurt_sound="entity.wolf.hurt"))
        code = next(export_project(p, "fabric", tmp_path).rglob("BeastEntity.java")).read_text()
        assert "protected SoundEvent getAmbientSound()" in code and '"mm", "roar"' in code
        assert "getHurtSound(DamageSource source)" in code and '"minecraft", "entity.wolf.hurt"' in code
        assert f"BuiltInRegistries.SOUND_EVENT.{get}(" in code
        assert "getDeathSound" not in code

    def test_a_living_entity_has_no_ambient_sound(self, tmp_path):
        p = project(Sound("roar"))
        p.add_entity(EntityType("statue", EntityBase.LIVING_ENTITY, ambient_sound="roar", death_sound="roar"))
        code = next(export_project(p, "fabric", tmp_path).rglob("StatueEntity.java")).read_text()
        assert "getAmbientSound" not in code and "getDeathSound" in code

    @pytest.mark.parametrize("sound", [Sound("a/../../b"), Sound("a", variants=[SoundVariant("../../x")])])
    def test_stays_in_its_folder(self, sound, tmp_path):
        with pytest.raises(ValueError, match="wrong folder"):
            export_project(project(sound), "fabric", tmp_path)


class TestValidate:
    def test_good(self):
        p = project(Sound("hum"), Sound("roar", variants=[
            SoundVariant("hum", True), SoundVariant("mm:hum", True), SoundVariant("minecraft:entity.wolf.growl", True),
            SoundVariant("mob/roar_1"), SoundVariant("other:x", True),
        ]))
        p.add_entity(EntityType("beast", ambient_sound="mm:roar", hurt_sound="hum", death_sound="entity.wolf.death"))
        assert found(p) == []

    @pytest.mark.parametrize("sound,message", [
        (Sound("a", variants=[SoundVariant("entity.wolf.growll", True)]), "Did you mean 'minecraft:entity.wolf.growl'?"),
        (Sound("a", variants=[SoundVariant("Loud Roar")]), "file 'Loud Roar' isn't a valid ID"),
        (Sound("a", variants=[SoundVariant("con")]), "Windows can't make a file called 'con'"),
        (Sound("a", variants=[SoundVariant("roar.ogg")]), "warning: sound 'a': file 'roar.ogg' gets .ogg added"),
        (Sound("a", variants=[SoundVariant("a", True)]), "plays itself"),
        (Sound("sounds"), "a name the export uses itself"),
    ])
    def test_mistakes(self, sound, message):
        problems = found(project(sound))
        assert len(problems) == 1 and message in problems[0]

    def test_sounds_that_play_each_other(self):
        a, b = (Sound(x, variants=[SoundVariant(y, True)]) for x, y in ("ab", "ba"))
        assert len([m for m in found(project(a, b)) if "plays itself" in m]) == 2

    def test_mob_sounds(self):
        p = project(Sound("roar"))
        p.add_entity(EntityType("beast", hurt_sound="raor"))
        p.add_entity(EntityType("statue", EntityBase.LIVING_ENTITY, ambient_sound="roar"))
        problems = found(p)
        assert any("hurt_sound 'raor' isn't a sound" in m and "'mm:roar'" in m for m in problems)
        assert any("never makes its ambient_sound" in m for m in problems)

    def test_wrong_types(self):
        p = project(Sound("a"))
        p.sounds[0].subtitle = 5
        assert found(p) == ["error: sound 'a': subtitle must be text, got 5"]
