"""Changing the settings of an exported mod on a server."""

import json
import re
import zipfile

import pytest

from full_project import make_full_project
from mcstudio.export.base import export_project
from mcstudio.model import ModProject
from mcstudio.model.config import ConfigEntry, ConfigSection, ModConfig
from mcstudio.visual import ServerFolder, ServerSettings

CONFIG = ModConfig([
    ConfigSection("general", "Main settings", [
        ConfigEntry("enabled", "bool", True, "Turns it on"),
        ConfigEntry("range", "int", 32, "How far\nit goes", 1, 256),
        ConfigEntry("name", "string", 'say "hi" # not a comment'),
    ]),
    ConfigSection("a.b", "", [ConfigEntry("speed", "float", 1.5, "", 0.0), ConfigEntry("two words", "int", 3)]),
])
TOML = """#Main settings
[general]
\t#Turns it on
\tenabled = false
\t#How far
\t#Range: 1 ~ 256
\trange = 40 # Charlie likes this
\tname = "x"

[other]
\t# somebody else's
\tthings = ["a", "b"]
\trange = 7

[a.b]
\tspeed = 2.0
"""


@pytest.fixture
def project():
    project = ModProject("magic", "Magic")
    project.config = CONFIG
    return project


def settings(tmp_path, project, loader="fabric", text=None):
    if text is not None:
        (tmp_path / "config").mkdir(exist_ok=True)
        (tmp_path / "config" / ("magic-common.toml" if "forge" in loader else "magic.json")).write_text(text, encoding="utf-8")
    return ServerSettings.for_project(project, loader, tmp_path)


def test_starts_with_the_defaults(tmp_path, project):
    s = settings(tmp_path, project)
    assert [(x.section, x.key, x.value) for x in s.all()][:2] == [("general", "enabled", True), ("general", "range", 32)]
    assert not s.modified and not any(x.changed for x in s.all())
    assert s.get("general", "range").limits == "1 to 256" and s.get("a.b", "speed").limits == "at least 0.0"
    assert not (tmp_path / "config").exists()


def test_json(tmp_path, project):
    s = settings(tmp_path, project, text='{"general": {"range": 12, "mine": 1}, "more": [1]}')
    s.set("general", "range", "99")
    s.set("a.b", "speed", 3)
    assert s.changes() == ["general.range: 12 -> 99", "a.b.speed: 1.5 -> 3.0"]
    path = s.save()
    data = json.loads(path.read_text())
    assert data["general"] == {"range": 99, "mine": 1, "enabled": True, "name": 'say "hi" # not a comment'}
    assert data["more"] == [1] and data["a.b"] == {"speed": 3.0, "two words": 3}
    assert json.loads((path.parent / "magic.json.old").read_text())["general"]["range"] == 12
    assert not s.modified and not list(path.parent.glob("*.new"))


@pytest.mark.parametrize("loader", ["forge", "neoforge"])
def test_toml_keeps_everything_else(tmp_path, project, loader):
    s = settings(tmp_path, project, loader, TOML)
    assert [x.value for x in s.all()] == [False, 40, "x", 2.0, 3]
    s.set("general", "range", 41)
    s.set("general", "name", 'a "b" \\ # ü')
    s.set("a.b", "speed", "7")
    text = s.save().read_text("utf-8")
    assert "\trange = 41 # Charlie likes this\n" in text and '\tthings = ["a", "b"]\n\trange = 7\n' in text
    assert text.startswith("#Main settings\n[general]\n\t#Turns it on\n\tenabled = false\n")
    assert text.endswith('[a.b]\n\tspeed = 7.0\n\t"two words" = 3\n')
    again = settings(tmp_path, project, loader)
    assert [x.value for x in again.all()] == [False, 41, 'a "b" \\ # ü', 7.0, 3] and not again.ignored


def test_toml_from_nothing(tmp_path, project):
    s = settings(tmp_path, project, "forge")
    s.set("general", "enabled", "no")
    text = s.save().read_text()
    assert text.startswith("[general]\n\t#Turns it on\n\tenabled = false\n\t#How far\n\t#it goes\n\trange = 32\n")
    assert settings(tmp_path, project, "forge").get("general", "enabled").value is False


def test_toml_without_tomllib(tmp_path, project, monkeypatch):
    """Python 3.10 has no TOML reader."""
    from mcstudio.visual import server
    monkeypatch.setattr(server, "tomllib", None)
    assert [x.value for x in settings(tmp_path, project, "forge", TOML).all()] == [False, 40, "x", 2.0, 3]


@pytest.mark.parametrize("key, value, why", [
    ("range", 0, "1 to 256"), ("range", "many", "whole number"), ("range", 2.5, "whole number"), ("range", True, "whole number"),
    ("enabled", "maybe", "true or false"), ("enabled", 1, "true or false"), ("name", 5, "has to be text"), ("speed", 1, "no setting"),
])
def test_what_the_mod_would_not_take(tmp_path, project, key, value, why):
    s = settings(tmp_path, project)
    with pytest.raises(ValueError, match=why):
        s.set("general", key, value)
    assert not s.modified


@pytest.mark.parametrize("value", ["nan", "inf", -1, "1e999"])
def test_no_endless_numbers(tmp_path, project, value):
    with pytest.raises(ValueError):
        settings(tmp_path, project).set("a.b", "speed", value)


def test_undo_and_reset(tmp_path, project):
    s = settings(tmp_path, project)
    s.set("general", "range", 9)
    s.set("general", "range", 9)
    s.set("general", "enabled", False)
    assert s.undo() and s.undo() and not s.undo() and not s.modified
    assert s.redo() and s.redo() and not s.redo()
    s.reset("general", "range")
    assert s.changes() == ["general.enabled: true -> false"]
    s.reset()
    assert not s.modified
    with pytest.raises(ValueError, match="no setting general.nope"):
        s.reset("general", "nope")


def test_values_the_mod_ignores(tmp_path, project):
    s = settings(tmp_path, project, text='{"general": {"range": 900, "enabled": "x"}, "a.b": 5}')
    assert not s.modified and len(s.ignored) == 2 and "general.range" in "".join(s.ignored)


@pytest.mark.parametrize("loader, text", [("fabric", "{"), ("fabric", "[]"), ("forge", "[general\n")])
def test_broken_files_are_never_overwritten(tmp_path, project, loader, text):
    if loader == "forge":
        pytest.importorskip("tomllib")
    with pytest.raises(ValueError):
        settings(tmp_path, project, loader, text)
    good = tmp_path / "other"
    good.mkdir()
    with pytest.raises(ValueError):
        ServerSettings.for_project(project, loader, good).save_to(tmp_path)
    assert next((tmp_path / "config").iterdir()).read_text() == text


def test_from_the_test_server_to_the_real_one(tmp_path, project):
    real, test = tmp_path / "real", tmp_path / "test"
    real.mkdir(), test.mkdir()
    s = settings(test, project)
    s.set("general", "range", 77)
    s.save_to(real)
    assert not (test / "config").exists()
    assert settings(real, project).get("general", "range").value == 77
    with pytest.raises(ValueError, match="no folder"):
        s.save_to(tmp_path / "nowhere")


# --- Without the project ---

def jar(folder, name, files):
    (folder / "mods").mkdir(exist_ok=True)
    with zipfile.ZipFile(folder / "mods" / name, "w") as out:
        for path, text in files.items():
            out.writestr(path, text)


@pytest.mark.parametrize("loader", ["fabric", "quilt", "forge", "neoforge", "architectury"])
def test_exports_tell_about_their_settings(tmp_path, project, loader):
    path = export_project(project, loader, tmp_path / "out")
    [info] = path.rglob("META-INF/mcstudio/magic.settings.json")
    jar(tmp_path, "magic.jar", {"META-INF/mcstudio/magic.settings.json": info.read_text()})
    server = ServerFolder(tmp_path)
    assert server.mods() == {"magic": "Magic"}
    s = server.settings("magic")
    assert s.path.name == ("magic-common.toml" if "forge" in loader else "magic.json")
    # The Java code reads the same file
    java = "\n".join(p.read_text() for p in path.rglob("MagicConfig.java"))
    assert "magic.json" in java or "forge" in loader and re.search(r"builder\.push\(\"a\.b\"\)", java)
    assert [x.value for x in s.all()] == [e.default for c in CONFIG.sections for e in c.entries]


def test_other_jars_and_bad_ones(tmp_path):
    def info(**changes):
        return json.dumps({"mod_id": "evil", "name": "Evil", "file": "evil.json", "config": {"sections": []}} | changes)
    jar(tmp_path, "plain.jar", {"fabric.mod.json": "{}"})
    jar(tmp_path, "evil.jar", {"META-INF/mcstudio/evil.settings.json": info(file="../../evil.json")})
    jar(tmp_path, "evil2.jar", {"META-INF/mcstudio/evil.settings.json": info(mod_id="../e", file="../e.json")})
    jar(tmp_path, "odd.jar", {"META-INF/mcstudio/evil.settings.json": "[]"})
    (tmp_path / "mods" / "broken.jar").write_text("no jar")
    server = ServerFolder(tmp_path)
    assert server.mods() == {}
    with pytest.raises(ValueError, match="Found: none"):
        server.settings("evil")
    with pytest.raises(ValueError, match="There is no folder"):
        ServerFolder(tmp_path / "nowhere")


def test_every_setting_of_the_test_mod(tmp_path):
    project = make_full_project()
    for loader in ("fabric", "forge"):
        s = ServerSettings.for_project(project, loader, tmp_path)
        s.save()
        again = ServerSettings.for_project(project, loader, tmp_path)
        assert [x.value for x in again.all()] == [x.default for x in s.all()] and not again.ignored
    project.config = None
    with pytest.raises(ValueError, match="has no settings"):
        ServerSettings.for_project(project, "fabric", tmp_path)


# --- The command ---

def test_command(tmp_path, project, monkeypatch, capsys):
    from mcstudio import cli
    path = export_project(project, "fabric", tmp_path / "out")
    jar(tmp_path, "magic.jar", {"META-INF/mcstudio/magic.settings.json": next(path.rglob("magic.settings.json")).read_text()})

    def run(*arguments):
        monkeypatch.setattr("sys.argv", ["mcstudio", "server", str(tmp_path), *arguments])
        cli.main()
        return capsys.readouterr().out

    assert run() == "magic: Magic\n"
    assert "general.range = 32   (1 to 256, How far it goes)" in run("magic")
    assert "general.range: 32 -> 50\na.b.speed: 1.5 -> 2.0\n" in run("magic", "--set", "general.range=50", "--set", "a.b.speed=2")
    assert "general.range = 50   (1 to 256, comes with 32" in run("magic")
    assert "a.b.speed: 2.0 -> 1.5" in run("magic", "--reset", "a.b.speed")
    assert "general.range: 50 -> 32" in run("magic", "--reset", "all")
    assert "Nothing is different" in run("magic", "--reset", "all")
    for bad in ("general.range=0", "general.range", "range=5", "general.nope=1"):
        with pytest.raises(SystemExit, match="mcstudio: "):
            run("magic", "--set", bad)
    with pytest.raises(SystemExit, match="no mod 'other'"):
        run("other")
