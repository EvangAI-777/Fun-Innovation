"""Every version and every test count is the same everywhere: tools/versions.py knows all the places.

The planted mistakes run on a copy, so they show that the check really notices each kind.
"""

import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SPEC = importlib.util.spec_from_file_location("versions", ROOT / "tools/versions.py")
versions = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(versions)


def test_every_version_is_current():
    assert versions.check_versions() == []


def test_every_test_count_is_current():
    assert versions.check_counts() == []


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """The files that hold versions, in a folder where a test may change them."""
    files = [file for file in versions.tracked() if file.endswith((".md", ".html", ".toml", ".kts", "__init__.py"))]
    for file in files:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / file, tmp_path / file)
    monkeypatch.setattr(versions, "ROOT", tmp_path)
    monkeypatch.setattr(versions, "tracked", lambda: files)
    assert versions.check_versions() == []
    return tmp_path


@pytest.mark.parametrize("name", versions.PROJECTS)
def test_notices_every_place(copy, name):
    """Puts another version into each place of the project, one after the other, and the check names that file."""
    for file, place in versions.PROJECTS[name][2][1:]:
        before = versions.text(file)
        versions.write(file, place, "9.9.9")
        assert any(problem.startswith(file) for problem in versions.check_versions()), (file, place)
        (copy / file).write_text(before, encoding="utf-8", newline="")


@pytest.mark.parametrize("name", versions.PROJECTS)
def test_updates_every_place(copy, name):
    """A new version arrives everywhere, and what's left to do is the changelog, which a person writes."""
    changelog = versions.PROJECTS[name][1]
    for place in versions.PROJECTS[name][2]:
        versions.write(*place, "9.9.9")
    problems = versions.check_versions()
    assert versions.current(name) == "9.9.9"
    assert [problem.split(":")[0] for problem in problems] == ([changelog[0]] if changelog else [])


@pytest.mark.parametrize("how", ["v{}", "{}", "{}: v{}"])
@pytest.mark.parametrize("name", versions.PROJECTS)
def test_notices_what_a_new_version_left_behind(copy, name, how):
    """A place in the project's own document that nobody listed. It's found right away, and also once its number is the old one."""
    folder, changelog, places = versions.PROJECTS[name]
    file = changelog[0] if changelog else next(file for file, _ in places if file.startswith(folder) and file.endswith(".md"))
    number = versions.current(name)
    with open(copy / file, "a", encoding="utf-8") as document:
        document.write("\n\nThis one is " + how.replace("{}: ", name + ": ").format(number) + " today\n")
    assert any(number in problem and "isn't in tools" in problem for problem in versions.check_versions())
    for place in places:
        versions.write(*place, "9.9.9")
    left = [problem for problem in versions.check_versions() if problem.startswith(file) and "isn't in tools" in problem]
    assert len(left) == 1 and number in left[0]


@pytest.mark.parametrize("words", ["8 tests", "1 test", "**12** tests", "3 passing tests", "9 test files", "1,234 tests"])
def test_notices_new_counts(copy, words):
    assert versions.check_new_counts() == []
    file = f"{versions.GEOVOX}/VOXELME.md"
    with open(copy / file, "a", encoding="utf-8") as document:
        document.write(f"\nThere are {words} here\n")
    assert len(versions.check_new_counts()) == 1


def test_notices_new_places_and_projects(copy, monkeypatch):
    readme = copy / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\nNow with v7.7.7\n", encoding="utf-8", newline="")
    monkeypatch.delitem(versions.PROJECTS, "GeoVox")
    problems = "\n".join(versions.check_versions())
    assert "v7.7.7 isn't in tools/versions.py" in problems
    assert "GeoVox has no version" in problems


@pytest.mark.parametrize("name, words", [
    ("app.json", '{"version": "7.7.7"}'), ("other.json", '{"built_with": "7.7.7"}'), ("app.properties", "version=7.7.7"),
    ("app.py", "__version__ = '7.7.7'"), ("other.py", 'version: str = "7.7.7"'), ("app.js", 'const APP_VERSION = "7.7.7";'),
    ("app.kts", 'version = "7.7.7"'), ("App.kt", 'const val VERSION = "7.7.7"'), ("App.java", 'String version = "7.7.7";'),
    ("app.yml", "version: 7.7.7"), ("app.spec", "exe = 'app-7.7.7'"),
    # The short ones, and written tightly
    ("app.json", '{"version":"7.7"}'), ("app.js", "const APP_VERSION='7.7';"), ("app.py", '__version__="7.7"'), ("app.md", "| **Version** | 7.7 |"),
    ("app.yml", "version: 7.7"), ("app.js", "const appVersion = '7.7';"),
])
def test_notices_a_version_in_every_kind_of_file(copy, monkeypatch, name, words):
    files = [f"{folder}/{name}" for folder, *_ in versions.PROJECTS.values()]
    for file in files:
        (copy / file).write_text(words + "\n", encoding="utf-8")
    monkeypatch.setattr(versions, "tracked", lambda known=versions.tracked(): known + files)
    problems = versions.check_versions()
    assert [file for file in files if not any(problem.startswith(file + ":1: ") and "7.7" in problem for problem in problems)] == []


def test_a_conversion_is_no_version(copy, monkeypatch):
    file = f"{versions.GEOVOX}/other.py"
    (copy / file).write_text("# conversion 2.0, inversion 7.7, an inversion = '7.7'\nconversion = '7.7.7'\n", encoding="utf-8")
    monkeypatch.setattr(versions, "tracked", lambda known=versions.tracked(): [*known, file])
    assert versions.check_versions() == []
