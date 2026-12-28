"""Every project is a small repo inside this one: pull its folder out, and it still works.

So nothing inside a project may point to a file outside of it. Links to the rest of the repo are full
https:// addresses, which work from anywhere.
"""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[2]
THEMES = [d for d in sorted(ROOT.iterdir()) if d.is_dir() and re.search(r" innovations$", d.name, re.I)]
PROJECTS = [ROOT / "INVALID_REQUEST"] + [p for theme in THEMES for p in sorted(theme.iterdir())
                                         if p.is_dir() and any(p.glob("*.md"))]


def files(folder, *endings):
    listed = subprocess.run(["git", "ls-files", "-z", "--", str(folder)], cwd=ROOT, capture_output=True, check=True)
    names = [name for name in listed.stdout.decode().split("\0") if name.endswith(endings)]
    return [ROOT / name for name in names]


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
    checked = files(folder, ".md", ".html")
    assert checked
    for path in checked:
        for link in filter(None, links(path)):
            target = (path.parent / link).resolve()
            assert target.is_relative_to(folder), f"{path.name}: {link} is outside of {folder.name}"
            assert target.exists(), f"{path.name}: {link} doesn't exist"
