"""Bulletin Board: notes that are filtered, saved, and private when they should be.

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


def test_private_note_stays_on_the_server():
    """What stands on a sign reaches every client, faded or not."""
    src = SCRIPTS[SERVER]
    assert "shown.title = publicTitle(note)" in src
    assert 'shown.body = if note.isPublic then visibleText(note.authorId, note.body) else ""' in src


def test_notes_show_markdown():
    config, manager, client = (SCRIPTS[name] for name in ("BulletinConfig", "NoteManager", "BulletinClient"))
    assert "function Config.markdown(" in config
    assert "bodyLabel.RichText = true" in manager and "bodyLabel.Text = Config.signText(note.body)" in manager
    assert "readBody.RichText = true" in client and "readBody.Text = Config.markdown(noteData.body" in client
    # What somebody types is never a tag, and that comes before everything else
    assert config.index('"<", "&lt;"') < config.index("string.split(text")
