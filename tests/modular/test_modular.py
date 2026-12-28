"""Every project is a small repo inside this one: pull its folder out, and it still works.

So nothing inside a project may point to a file outside of it. Links to the rest of the repo are full
https:// addresses, which work from anywhere.

And we really do it here: every project is copied into an empty folder, and its own tests run there.
The same goes for the small things inside a project: every app, every program, and every part with a use of its own.
"""

import gzip
import os
import re
import shutil
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[2]
THEMES = [d for d in sorted(ROOT.iterdir()) if d.is_dir() and re.search(r" innovations$", d.name, re.I)]
PROJECTS = [ROOT / "INVALID_REQUEST"] + [p for theme in THEMES for p in sorted(theme.iterdir())
                                         if p.is_dir() and any(p.glob("*.md"))]
STUDIO = ROOT / "Minecraft Innovations/Minecraft Studio"
GEOVOX = ROOT / "Minecraft Innovations/GeoVox"
OVERTALE = ROOT / "Undertale Innovations/OvertaleRPG"
PARTS = [STUDIO / "desktop", STUDIO / "packaging", GEOVOX / "examples", GEOVOX / "palettes",
         OVERTALE / "Original Archive", OVERTALE / "Revival"]
PAGES = [p for project in PROJECTS for p in sorted(project.rglob("*.html")) if "/build/" not in p.as_posix()]
PROGRAMS = sorted((ROOT / "INVALID_REQUEST/Python Files").glob("*.py"))
GAMES = sorted(p.parent for p in (ROOT / "Roblox Innovations").glob("*/SETUP.md"))


def files(folder, *endings):
    listed = subprocess.run(["git", "ls-files", "-z", "--", str(folder)], cwd=ROOT, capture_output=True, check=True)
    names = [name for name in listed.stdout.decode().split("\0") if name and name.endswith(endings)]
    return [ROOT / name for name in names if (ROOT / name).exists()]


def pull_out(folder, target):
    """A copy of the folder, as somebody gets it from GitHub, with nothing of the repo around it."""
    for path in files(folder, ""):
        copy = target / folder.name / path.relative_to(folder)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, copy)
    return target / folder.name


@cache
def not_installed():
    """Our packages as if nobody had installed them. Otherwise a project's tests could find the one of the repo, and pass here only."""
    folder = Path(tempfile.mkdtemp(prefix="not-installed-"))
    for project in (STUDIO, GEOVOX, ROOT / "Audio Innovations/AutoMuse"):
        for package in (project / "src").glob("*/__init__.py"):
            name = package.parent.name
            (folder / f"{name}.py").write_text(f"raise ModuleNotFoundError('{name} is not installed, only its folder is there')\n")
    return folder


def run(folder, *arguments, typed="", python_path=""):
    path = os.pathsep.join(filter(None, [str(python_path), str(not_installed())]))
    env = {**os.environ, "PYTHONPATH": path, "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, *map(str, arguments)], cwd=folder, env=env, input=typed,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
    return done.stdout


def links(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        found = re.findall(r"\]\(([^)\s]+)", text)
    else:
        found = re.findall(r"""<[a-z]+\s[^<>]*?(?:href|src)=["']([^"'$]+)["']""", text)
    return [unquote(link.split("#")[0].split("?")[0]) for link in found if not re.match(r"([a-z]+:|//|#)", link)]


def test_all_projects_are_found():
    assert len(THEMES) == 5 and len(PROJECTS) == 17


@pytest.mark.parametrize("folder", THEMES + PROJECTS, ids=lambda f: f.name)
def test_explains_itself(folder):
    guides = [*folder.glob("*ME.md"), *folder.glob("SETUP.md")]
    assert guides
    for path in files(folder, ".md"):
        assert "modular" in path.read_text(encoding="utf-8").lower(), f"{path.name} doesn't say that the project is modular"
    assert all(re.search(r"\*.*Claude.*2026.*\*", path.read_text(encoding="utf-8")) for path in guides), "nobody is credited"


@pytest.mark.parametrize("folder", THEMES + PROJECTS, ids=lambda f: f.name)
def test_points_to_nothing_outside(folder):
    assert files(folder, ".md", ".html")
    check_links(folder)


@pytest.mark.parametrize("folder", PARTS, ids=lambda f: f.name)
def test_a_part_points_to_nothing_outside(folder):
    assert files(folder, "")
    check_links(folder)


def check_links(folder):
    checked = files(folder, ".md", ".html")
    for path in checked:
        for link in filter(None, links(path)):
            target = (path.parent / link).resolve()
            assert target.is_relative_to(folder), f"{path.name}: {link} is outside of {folder.name}"
            assert target.exists(), f"{path.name}: {link} doesn't exist"


@pytest.mark.parametrize("folder", [p for p in PROJECTS if files(p / "tests", ".py")], ids=lambda f: f.name)
def test_passes_its_own_tests_when_pulled_out(folder, tmp_path):
    told = run(pull_out(folder, tmp_path), "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests")
    assert re.search(r"\d+ passed", told), told[-500:]


def test_every_project_that_does_something_has_tests():
    assert [p.name for p in PROJECTS if not files(p / "tests", ".py")] == ["OvertaleRPG"]  # there is no game yet


@pytest.mark.parametrize("page", PAGES, ids=lambda f: f.name)
def test_a_page_works_as_one_file(page):
    """Nothing it loads is a file beside it, except The Kitchen's three.js, which then comes from the web."""
    text = page.read_text(encoding="utf-8")
    loaded = re.findall(r"""<(?:script|link|img|audio|video|iframe|source)\s[^<>]*?(?:src|href)=["']([^"'$]+)""", text)
    beside = [link for link in loaded if not re.match(r"[a-z]+:|//|#", link)]
    if beside:
        assert beside == ["vendor/three.min.js"] and "window.THREE || document.write(" in text


def test_all_pages_and_programs_are_found():
    assert len(PAGES) == 11 and len(PROGRAMS) == 2 and len(GAMES) == 7


@pytest.mark.parametrize("program, typed", [("living_story.py", "Ann\n"), ("verse_engine.py", "")])
def test_a_program_works_as_one_file(program, typed, tmp_path):
    source = next(p for p in PROGRAMS if p.name == program)
    shutil.copy(source, tmp_path)
    quick = f"import runpy, time; time.sleep = lambda s: None; runpy.run_path({program!r}, run_name='__main__')"
    assert len(run(tmp_path, "-c", quick, typed=typed)) > 100
    assert [p.name for p in tmp_path.iterdir()] == [program]


def test_the_seven_games_share_their_tests():
    """Every game carries its own copy of the pretend Roblox. A fix in one belongs in all of them."""
    for name in ("pretend_roblox.luau", "pretend_roblox.py", "test_scripts.py"):
        copies = {(game / "tests" / name).read_text(encoding="utf-8") for game in GAMES}
        assert len(copies) == 1, f"{name} isn't the same in every game"


def test_the_example_of_geovox_works_alone(tmp_path):
    pytest.importorskip("PIL")
    run(pull_out(GEOVOX / "examples", tmp_path), "generate_test_terrain.py")


def test_the_studios_small_tools_work_alone(tmp_path):
    """They only need the Studio to be installed, wherever they are."""
    packaging = pull_out(STUDIO / "packaging", tmp_path)
    assert "mcstudio" in run(packaging, "start.py", "--help", python_path=STUDIO / "src")
    before = (packaging / "chicken.ico").read_bytes()
    run(packaging, "draw_icon.py", python_path=STUDIO / "src")
    assert (packaging / "chicken.ico").read_bytes() == before


def test_what_the_desktop_window_got_from_python_is_up_to_date(tmp_path):
    desktop = pull_out(STUDIO / "desktop", tmp_path)
    run(desktop, "tools/save_mods.py", tmp_path, python_path=STUDIO / "src")

    def mods(file):  # without what another Python or zlib says in other letters
        return re.sub(r'"pixels":"[^"]*"|are damaged \([^"]*', "", gzip.decompress(file.read_bytes()).decode())
    assert mods(tmp_path / "mods.json.gz") == mods(desktop / "shared/src/test/resources/mods.json.gz")
    run(desktop, "tools/save_exports.py", tmp_path, python_path=STUDIO / "src")
    assert mods(tmp_path / "exports.json.gz") == mods(desktop / "shared/src/test/resources/exports.json.gz")

    pytest.importorskip("tkinter")
    run(desktop, "tools/save_pictures.py", tmp_path, python_path=STUDIO / "src")
    saved = desktop / "shared/src/main/resources"
    for name in ("village.json", "sparkles.json"):
        assert (tmp_path / name).read_text("utf-8") == (saved / name).read_text("utf-8")


def test_the_home_page_leads_to_every_web_project():
    home = unquote((ROOT / "index.html").read_text(encoding="utf-8"))
    for page in PAGES:
        if page.parent.parent.name == "OMNI INNOVATIONS":
            assert page.relative_to(ROOT).as_posix() in home


@pytest.mark.parametrize("folder", [p for p in PROJECTS if p != OVERTALE], ids=lambda f: f.name)
def test_brings_its_license(folder):
    assert (folder / "LICENSE").read_text("utf-8") == (ROOT / "LICENSE").read_text("utf-8")
    assert any("(LICENSE)" in path.read_text("utf-8") for path in folder.glob("*.md"))
