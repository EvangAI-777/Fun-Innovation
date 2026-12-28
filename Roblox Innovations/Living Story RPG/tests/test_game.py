"""Living Story: a town that changes with its mood.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

import re
from pathlib import Path

import pytest

from pretend_roblox import SCRIPTS, play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)


def test_the_town_changes_with_its_mood():
    config, manager, client = (SCRIPTS[name] for name in ("StoryConfig", "DialogueManager", "StoryClient"))
    moods = config.split("StoryConfig.WorldMoods = {")[1].split("StoryConfig.DefaultMood")[0]
    names = re.findall(r"^\t\tname = \"(\w+)\"", moods, re.M)
    assert len(names) == 5
    assert len(re.findall(r"^\t\ttown = {", moods, re.M)) == len(re.findall(r"^\t\t\tnpcs = {", moods, re.M)) == 5
    assert len(re.findall(r"^\t\tmusic = {", moods, re.M)) == 5
    assert "applyTownLook(mood)" in manager and "movePeople(town" in manager
    assert "setMusic(moodByName(moodName).music)" in client
    # whatever a mood asks for, somebody builds
    for wish in set(re.findall(r"(\w+) = (?:\d+|true)[,\n]", "".join(re.findall(r"town = {\n(.*?)npcs", moods, re.S)))):
        assert f"look.{wish}" in manager, wish


def test_nobody_stands_inside_a_building():
    """The Merchant and the Scholar did, inside solid blocks, so nobody could see them."""
    config = SCRIPTS["StoryConfig"]
    vector = r"Vector3\.new\((-?\d+), (-?\d+), (-?\d+)\)"
    solid = [tuple(map(int, b)) for b in re.findall(rf"center\s+= {vector},\s+size\s+= {vector}", config) if int(b[4]) > 2]
    people = re.findall(rf"(?:position|keeper|guide|stranger|merchant|scholar|guardian|voice)\s+= {vector}", config)
    assert len(solid) == 5 and len(people) >= 20
    for x, _, z in people:
        for bx, _, bz, width, _, depth in solid:
            assert abs(int(x) - bx) >= width / 2 or abs(int(z) - bz) >= depth / 2, (x, z)
