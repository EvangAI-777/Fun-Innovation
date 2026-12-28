"""Generative Music Rooms: people make the music, and every room has its own sound.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

import re
from pathlib import Path

import pytest

from pretend_roblox import SCRIPTS, play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)


def test_every_room_has_its_own_acoustics():
    config, client = SCRIPTS["MusicConfig"], SCRIPTS["MusicClient"]
    acoustics = config.split("MusicConfig.WallAcoustics = {")[1].split("\n}")[0]
    for style in re.findall(r'wallStyle = "(\w+)"', config):
        assert re.search(rf"^\t{style}\s+= {{", acoustics, re.M), style
    assert "MusicConfig.acoustics(roomDef)" in client
    for effect in ("ReverbSoundEffect", "ChorusSoundEffect"):
        assert f'Instance.new("{effect}")' in client
