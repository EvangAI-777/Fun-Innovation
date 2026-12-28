"""Runs a game's real scripts in a pretend Roblox (pretend_roblox.luau), with Luau's own program.

Get `luau` from https://github.com/luau-lang/luau/releases and put it on the PATH. Without it, these tests are skipped.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SCRIPTS = {path.stem: path.read_text(encoding="utf-8") for path in sorted(TESTS.parent.glob("*.luau"))}


def named(ending):
    return next(name for name in SCRIPTS if name.endswith(ending))


SERVER, CLIENT, CONFIG = named("Server"), named("Client"), named("Config")
MODULE = next(name for name in SCRIPTS if name not in (SERVER, CLIENT, CONFIG))
# SETUP.md says where it goes, and that has to be where the server looks
SETUP = (TESTS.parent / "SETUP.md").read_text(encoding="utf-8")
MODULE_PLACE = re.search(rf"\*\*(\w+Storage)\*\*[^\n]*`{MODULE}`", SETUP)[1]


def play(story, folder):
    """Play a story, and give back what it checked. Fails if anything went wrong on the way."""
    if not shutil.which("luau"):
        pytest.skip("Luau isn't installed")
    lines = ["SOURCES = {}"]
    lines += [f"SOURCES.{name} = [==========[\n{source}]==========]" for name, source in SCRIPTS.items()]
    lines += [f'SERVER, CLIENT, CONFIG, MODULE = "{SERVER}", "{CLIENT}", "{CONFIG}", "{MODULE}"', f'MODULE_PLACE = "{MODULE_PLACE}"']
    program = folder / "story.luau"
    program.write_text("\n".join([*lines, (TESTS / "pretend_roblox.luau").read_text(encoding="utf-8"), story,
                                  'check(true, "the end")']), encoding="utf-8")
    done = subprocess.run(["luau", str(program)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    told = done.stdout.splitlines()
    assert done.returncode == 0 and "ok the end" in told, "\n".join([*told, done.stderr])
    wrong = [line for line in told if not line.startswith("ok ")]
    assert not wrong, "\n".join(told)
    return told[:-1]
