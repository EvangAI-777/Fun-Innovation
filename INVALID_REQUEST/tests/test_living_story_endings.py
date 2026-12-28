"""Plays every possible Living Story: 540 of them."""

import itertools

from programs import living_story

ENDINGS = {
    "warm and gentle": "kind",
    "a vast library": "curious",
    "a mountain": "bold",
    "a lantern, and it's yours": "cautious",
    "a crossroads": "lied",
    "there is a mirror": "honest",
    "illuminates a door": "detached",
    "You find yourself outside": "undefined",
}


def play(monkeypatch, path):
    told, choices = [], iter(path)
    for quiet in ("clear", "pause", "divider"):
        monkeypatch.setattr(living_story, quiet, lambda: None)
    monkeypatch.setattr(living_story.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(living_story, "slow_print", lambda text, delay=0: told.append(text))
    monkeypatch.setattr(living_story, "show_choice", lambda options: options[next(choices)])
    monkeypatch.setattr("builtins.input", lambda prompt="": "Ann")
    story = living_story.LivingStory()
    story.run()
    return story, "\n".join(told)


def every_path():
    for wake, corridor, figure, door, voice in itertools.product(range(3), range(3), range(4), range(3), range(4)):
        for key in ((0,), (1,)) if figure == 1 else ((),):  # Watching from a distance asks about the key
            yield (wake, corridor, figure, *key, door, voice)


def test_every_ending_can_be_reached(monkeypatch, capsys):
    """The kind and the detached ending once took more points than the story gave."""
    reached = set()
    for path in every_path():
        story, told = play(monkeypatch, path)
        endings = [name for words, name in ENDINGS.items() if words in told]
        assert len(endings) == 1, path
        reached.update(endings)
    assert reached == set(ENDINGS.values())


def test_the_story_remembers_the_breathing(monkeypatch, capsys):
    assert "You remember the breathing" in play(monkeypatch, (2, 0, 0, 0, 0))[1]
    assert "You remember the breathing" not in play(monkeypatch, (0, 0, 0, 0, 0))[1]


def test_the_end_of_the_input_is_not_an_endless_question(monkeypatch):
    def nobody(prompt=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", nobody)
    try:
        living_story.show_choice([("Wait", "cautious", None)])
    except EOFError:
        return
    raise AssertionError("the question has to give up")
