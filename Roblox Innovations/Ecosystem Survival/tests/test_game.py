"""Ecosystem Survival: be a plant, a herbivore or a predator, in a world that stays alive.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

import re
from pathlib import Path

import pytest

from pretend_roblox import SCRIPTS, play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)


def test_you_can_be_a_plant():
    config, server, client = (SCRIPTS[name] for name in ("EcosystemConfig", "EcosystemServer", "EcosystemClient"))
    for species in ("plant", "herbivore", "predator"):
        assert re.search(rf"^    {species} = {{", config, re.M)
        assert f'makeSpeciesCard("{species}"' in client
    assert "Manager.lightAt(state.root" in server, "plants compete for light"
    assert "Manager.seedPosition(state.root)" in server, "plants spread seeds"


def test_the_animals_never_stay_gone():
    server = SCRIPTS["EcosystemServer"]
    for species in ("herbivore", "predator"):
        assert f'Manager.buildNPCCreature("{species}", Manager.edgePosition()' in server
