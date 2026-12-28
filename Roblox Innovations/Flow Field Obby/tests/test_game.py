"""Flow Field Obby: moving platforms, and checkpoints that hold still.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

from pathlib import Path

import pytest

from pretend_roblox import play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)
