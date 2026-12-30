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


checked = []


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """The files that hold versions, in a folder where a test may change them."""
    files = [file for file in versions.tracked() if file.endswith((".md", ".html", ".toml", ".kts", ".json", "__init__.py"))]
    for file in files:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / file, tmp_path / file)
    monkeypatch.setattr(versions, "ROOT", tmp_path)
    monkeypatch.setattr(versions, "tracked", lambda: files)
    if not checked:  # every test gets the same copy, so one look at it is enough
        assert versions.check_versions() == []
        checked.append(True)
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


@pytest.mark.parametrize("words", ["8 tests", "1 test", "**12** tests", "3 passing tests", "9 test files", "1,234 tests",
                                   "8 unit tests", "9 brand new tests", "3 suites", "4 test suites", "Tests: 8", "**Tests:** 8"])
def test_notices_new_counts(copy, words):
    assert versions.check_new_counts() == []
    file = f"{versions.GEOVOX}/VOXELME.md"
    with open(copy / file, "a", encoding="utf-8") as document:
        document.write(f"\nThere are {words} here\n")
    assert len(versions.check_new_counts()) == 1


@pytest.mark.parametrize("table", [
    "| Suite | Tests | Run with |\n|---|---|---|\n| **New** | 88 | `make new` |",
    "| New | What it covers | 88 | `make test-new` |", "| New tests | **88** |",
])
def test_notices_a_count_in_a_table(copy, table):
    """As in the README, where only the head of the table says what the number is."""
    with open(copy / "README.md", "a", encoding="utf-8") as document:
        document.write(f"\n{table}\n\n| Layer | Size |\n|---|---|\n| Stone | 77 |\n")
    problems = versions.check_new_counts()
    assert len(problems) == 1 and "88" in problems[0]


def test_the_calculators_kinds_of_tests_are_counted():
    kinds = {what: (places, number) for places, number, what in versions.counts()}
    for kind in versions.KINDS[2]:
        places, number = kinds[f"the number of tests in {kind}"]
        assert versions.behind(places, number, kind) == [] and len(versions.behind(places, number + 1, kind)) == 1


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
    # Files that no list of endings would have had
    ("app.yaml", "version: 7.7"), ("app.cfg", "version = 7.7"), ("app.sh", 'VERSION="7.7"'), ("app.css", "/* Version 7.7 */"), ("VERSION", "v7.7.7"),
    # Other ways to write one
    ("app.md", "V7.7.7"), ("app.md", "V7.7"), ("app.md", "Ver. 7.7"), ("app.md", "v. 7.7.7"), ("app.md", "app7.7.7.zip"), ("app.md", "7.7.7-beta"),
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


def test_only_minecrafts_own_versions_look_like_minecraft(copy, monkeypatch):
    """1.20.1 is a Minecraft. A project that says it's version 1.20.1 is a project with a version."""
    own = {f"{folder}/{name}": words for folder, *_ in versions.PROJECTS.values() for name, words in (
        ("app.py", '__version__ = "1.20.1"'), ("model.py", '    version: str = "1.20.1"'), ("App.kt", 'const val VERSION = "1.20.1"'),
        ("App.java", 'private static final String VERSION = "1.20.1";'), ("app.kts", 'version = "1.20.1"'), ("setup.py", 'setup(name="x", version="1.20.1")'),
        ("info.py", '    "version": "1.20.1",'), ("app.yml", "version: 1.20.1"), ("app.json", '{"version": "1.21.4"}'), ("NEW.md", "Now with v1.20.1"), ("app.toml", 'version = "26.4.1"'))}
    own[f"{versions.AUTOMUSE}/OTHER.md"] = "It's 1.20.1 today"
    game = {f"{versions.STUDIO}/{name}": words for name, words in (
        ("RUNS.md", "Runs on 1.20.1 and 26.4.1"), ("ON.md", "Minecraft version 1.21.4"), ("mc.json", '{"mc_version": "1.21.4"}'),
        ("on.py", 'if version == "1.20.1":'), ("in.py", 'def project(version: str = "1.20.1"):'), ("to.kt", 'export(mod, version = "1.20.1")'),
        ("mc.py", 'mc_version: str = "1.20.1"'), ("mc.kt", 'val minecraftVersion = "1.20.1"'))}
    for file, words in {**own, **game}.items():
        (copy / file).write_text(words + "\n", encoding="utf-8")
    monkeypatch.setattr(versions, "tracked", lambda known=versions.tracked(): [*known, *own, *game])
    assert {problem.split(":1: ")[0] for problem in versions.check_versions()} == set(own)


def test_a_loaders_number_is_not_a_projects_own_version(copy, monkeypatch):
    """9.9.4 is Gradle's in Minecraft Studio. A line that says the Studio is version 9.9.4 still has to be noticed."""
    own, other = {}, {}
    for owner, numbers in versions.OTHERS.items():
        folder, tool = versions.PROJECTS[owner][0], {"The Kitchen": "three.js", "The Loop of Resolution": "tailwindcss"}.get(owner, "Gradle")
        for n, number in enumerate(numbers):
            for name, words in (("a.py", f'__version__ = "{number}"'), ("a.kt", f'const val VERSION = "{number}"'), ("a.json", f'{{"version": "{number}"}}'),
                                ("a.toml", f'version = "{number}"'), ("a.md", f"| **Version** | {number} |"), ("b.md", f"Now with v{number}")):
                own[f"{folder}/{n}{name}"] = words
            for name, words in (("c.py", f'GRADLE_VERSION = "{number}"'), ("c.md", f"{tool} v{number}"), ("d.md", f"It's built with {number}")):
                other[f"{folder}/{n}{name}"] = words
    for file, words in {**own, **other}.items():
        (copy / file).write_text(words + "\n", encoding="utf-8")
    monkeypatch.setattr(versions, "tracked", lambda known=versions.tracked(): [*known, *own, *other])
    assert {problem.split(":1: ")[0] for problem in versions.check_versions()} == set(own)


@pytest.mark.parametrize("name", versions.PROJECTS)
def test_changes_nothing_when_a_place_is_gone(copy, name):
    """It used to change the other places first, and to stop halfway when the one that decides was gone."""
    places = versions.PROJECTS[name][2]
    for file, place in {places[0], places[-1]}:
        before = {each: versions.text(each) for each, _ in places}
        content = versions.pattern(file, place).sub("gone", before[file])
        (copy / file).write_text(content, encoding="utf-8", newline="")
        with pytest.raises(SystemExit) as stopped:
            versions.main([name, "7.7.7"])
        assert file in str(stopped.value) and "Nothing was changed" in str(stopped.value)
        assert {each: versions.text(each) for each, _ in places} == {**before, file: content}
        assert any(file in problem and "isn't there any more" in problem for problem in versions.check_versions())
        (copy / file).write_text(before[file], encoding="utf-8", newline="")


GAPS = [(file, place) for places in [*(own for *_, own in versions.PROJECTS.values()), *(own for _, own in versions.COUNTS.values())]
        for file, place in places if "…" in place]


@pytest.mark.parametrize("what", ["version", "count"])
def test_a_place_only_covers_its_own_number(copy, what):
    """What stood between the words of a place and its number used to pass along with it."""
    stray, check = ("v9.9.9", versions.check_versions) if what == "version" else ("987 tests", versions.check_new_counts)
    assert GAPS
    for file in sorted({file for file, _ in GAPS}):
        before = content = versions.text(file)
        for place in {place for name, place in GAPS if name == file}:
            start = place.split("…")[0]
            content = versions.pattern(file, place).sub(lambda m: m[0].replace(start, f"{start} {stray} ", 1), content)
        lines = {n for n, line in enumerate(content.split("\n"), 1) if stray in line}
        (copy / file).write_text(content, encoding="utf-8", newline="")
        problems = check()
        (copy / file).write_text(before, encoding="utf-8", newline="")
        assert lines and [n for n in lines if not any(p.startswith(f"{file}:{n}:") and stray in p for p in problems)] == []
