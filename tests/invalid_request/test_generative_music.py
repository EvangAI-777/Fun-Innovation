"""Tests for generative-music.html."""

from .page import run_page


def test_the_play_button_takes_the_start_screen_away_too():
    """Starting with the Play button used to leave the start screen on top for good."""
    assert run_page("generative-music.html", """
        const added = [];
        document.getElementById('start-overlay').classList = { add: name => added.push(name) };
        audioCtx = { state: 'running', currentTime: 0 };
        toggleMusic();
        return added;""") == ["hidden"]
