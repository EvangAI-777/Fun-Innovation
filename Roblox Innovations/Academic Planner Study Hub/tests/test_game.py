"""Study Hub: sticky notes that are filtered, saved and never mixed up.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

from pathlib import Path

import pytest

from pretend_roblox import SCRIPTS, SERVER, play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)


def test_one_client_cannot_use_up_the_text_filter():
    """Every remote that filters text checks the player's budget first."""
    handlers = [h for h in SCRIPTS[SERVER].split(".OnServerEvent:Connect(")[1:] if "filterText(" in h]
    assert handlers
    for handler in handlers:
        assert 0 < handler.find("if not mayFilter(player, ") < handler.index("filterText("), handler[:80]
