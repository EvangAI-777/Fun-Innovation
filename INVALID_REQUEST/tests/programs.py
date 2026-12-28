"""Loads the two Python programs, whose folder has a space in its name."""

import importlib.util
from pathlib import Path

_PYTHON_DIR = Path(__file__).resolve().parent.parent / "Python Files"


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, _PYTHON_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


verse_engine = _load("verse_engine", "verse_engine.py")
living_story = _load("living_story", "living_story.py")
