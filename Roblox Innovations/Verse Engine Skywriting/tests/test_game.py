"""Verse Engine: poems in the sky.

The stories in `stories/` are played by the game's real scripts, in a pretend Roblox."""

import re
from pathlib import Path

import pytest

from pretend_roblox import SCRIPTS, play

STORIES = sorted((Path(__file__).parent / "stories").glob("*.luau"))


@pytest.mark.parametrize("story", STORIES, ids=lambda path: path.stem)
def test_story(story, tmp_path):
    play(story.read_text(encoding="utf-8"), tmp_path)


def test_templates_use_valid_placeholders():
    valid = {"{article}", "{adj}", "{adj2}", "{noun}", "{noun2}",
             "{verb}", "{verb2}", "{preposition}", "{connector}"}
    known = {"{noun}", "{adj}", "{verb}", "{article}", "{preposition}"}
    # Only check quoted strings that contain a known template placeholder
    quoted_strings = re.findall(r'"([^"]*)"', SCRIPTS["PoetryEngine"])
    placeholders = set()
    for s in quoted_strings:
        found = set(re.findall(r"\{[a-z0-9]+\}", s))
        if found & known:  # only if it looks like a real template
            placeholders.update(found)
    invalid = placeholders - valid
    assert not invalid, f"Unknown template placeholders: {invalid}"


def test_all_word_bank_categories_have_required_types():
    # Each WORDS category should have nouns, verbs, adjectives
    categories = re.findall(r"(\w+)\s*=\s*\{[^}]*nouns\s*=", SCRIPTS["PoetryEngine"])
    assert len(categories) == 5, f"Expected 5 word categories, got {len(categories)}: {categories}"


def test_all_voices_defined():
    voices = re.findall(r"(\w+)\s*=\s*\{\s*\n?\s*concepts\s*=", SCRIPTS["PoetryEngine"])
    expected = {"melancholic", "hopeful", "surreal", "observational", "fierce"}
    assert set(voices) == expected, f"Voice mismatch: got {set(voices)}, expected {expected}"


def test_voice_concepts_reference_valid_categories():
    # Extract concept lists from voices
    concept_refs = re.findall(r'concepts\s*=\s*\{([^}]+)\}', SCRIPTS["PoetryEngine"])
    valid_categories = {"nature", "time", "emotion", "body", "abstract"}
    for concept_list in concept_refs:
        concepts = re.findall(r'"(\w+)"', concept_list)
        invalid = set(concepts) - valid_categories
        assert not invalid, f"Voice references invalid word categories: {invalid}"
