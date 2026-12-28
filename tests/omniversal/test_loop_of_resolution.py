"""
Tests for The Loop of Resolution.

Three categories:
  1. Structural tests -- required UI elements, metadata, accessibility hooks.
  2. Self-containment tests -- no network requests, no undefined theme tokens,
     and no utility class used without a compiled rule.
  3. Content tests -- every scenario is complete and its scoring behaves the way
     the documentation says it does.
"""

import os
import re

import pytest

PROJECT_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "OMNI INNOVATIONS", "The Loop of Resolution"
)
HTML_PATH = os.path.join(PROJECT_DIR, "loop-of-resolution.html")
LOOPME_PATH = os.path.join(PROJECT_DIR, "LOOPME.md")

STANCES = {"loop", "command", "closure"}
SCENARIO_IDS = ["code", "people", "swarm"]
BASELINE = 50


@pytest.fixture(scope="module")
def html():
    with open(HTML_PATH, encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def scenarios(html):
    """Parse LOOP_DATA into {scenario_id: [beat, ...]}."""
    data = html[html.index("window.LOOP_DATA"):html.index("  principles: [")]
    parts = re.split(r'\n      id: "(\w+)",', data)[1:]
    parsed = {}
    for scenario_id, body in zip(parts[::2], parts[1::2]):
        beats = []
        for beat in re.split(r'\n          id: "b\d",', body)[1:]:
            head, *choices = re.split(r'\n              id: "(c\d)",', beat)
            beats.append({
                "bridges": set(re.findall(r"\n            (\w+):\s*\n?\s*\"", head)),
                "choices": [
                    {
                        "id": choice_id,
                        "stance": re.search(r'stance: "(\w+)"', text).group(1),
                        "metrics": {
                            k: int(v)
                            for k, v in re.findall(
                                r"(clarity|trust|resolution): (-?\d+)", text
                            )
                        },
                        "text": text,
                    }
                    for choice_id, text in zip(choices[::2], choices[1::2])
                ],
            })
        parsed[scenario_id] = beats
    return parsed


def final_metrics(beats, stance):
    """Meters after answering every beat with the same stance."""
    totals = dict.fromkeys(["clarity", "trust", "resolution"], BASELINE)
    for beat in beats:
        choice = next(c for c in beat["choices"] if c["stance"] == stance)
        for key, delta in choice["metrics"].items():
            totals[key] = max(0, min(100, totals[key] + delta))
    return totals


class TestStructure:
    def test_is_html5(self, html):
        assert html.startswith("<!DOCTYPE html>")
        assert html.rstrip().endswith("</html>")

    def test_title(self, html):
        assert "<title>The Loop of Resolution</title>" in html

    @pytest.mark.parametrize("name", ["viewport", "description", "theme-color", "author"])
    def test_has_meta(self, html, name):
        assert f'<meta name="{name}"' in html

    def test_ids_are_unique(self, html):
        ids = re.findall(r'\sid="([\w-]+)"', html[html.index("<body"):html.index("<script>")])
        assert len(ids) == len(set(ids))

    @pytest.mark.parametrize("tab", ["play", "field", "notes"])
    def test_tab_controls_its_panel(self, html, tab):
        assert f'id="tab-btn-{tab}"' in html
        assert f'aria-controls="panel-{tab}"' in html
        assert f'id="panel-{tab}" role="tabpanel"' in html

    @pytest.mark.parametrize("key", ["clarity", "friction", "autonomy", "patience"])
    def test_slider_is_labelled(self, html, key):
        assert f'<label for="slider-{key}"' in html
        assert f'<input id="slider-{key}" type="range"' in html

    @pytest.mark.parametrize("preset", ["hollow", "command", "fog", "courageous"])
    def test_preset_button_has_settings(self, html, preset):
        assert f'data-preset="{preset}"' in html
        assert re.search(rf"\n        {preset}: \{{\n          label:", html)


class TestAccessibility:
    def test_skip_link_target_exists(self, html):
        assert 'class="skip-link" href="#content"' in html
        assert '<main id="content"' in html

    def test_home_link(self, html):
        assert 'href="https://evangai-777.github.io/Fun-Innovation/"' in html
        assert os.path.isfile(os.path.join(PROJECT_DIR, "..", "..", "index.html"))

    def test_respects_reduced_motion(self, html):
        assert "@media (prefers-reduced-motion: reduce)" in html
        assert "matchMedia('(prefers-reduced-motion: reduce)')" in html

    def test_motion_can_be_paused(self, html):
        assert 'id="btn-toggle-motion"' in html

    def test_phase_is_announced(self, html):
        assert 'id="field-phase-badge" role="status"' in html


class TestSelfContained:
    def test_no_external_resources(self, html):
        assert not re.search(r"<script[^>]+src=", html)
        assert not re.search(r"<link[^>]+href=", html)
        assert "@import" not in html
        assert not re.search(r"url\(", html)
        assert not re.search(r"\bfetch\(|XMLHttpRequest", html)

    def test_every_theme_token_is_defined(self, html):
        used = set(re.findall(r"var\((--[\w-]+)\)", html))
        defined = set(re.findall(r"(--[\w-]+):", html))
        assert used - defined == set()

    def test_static_utility_classes_are_compiled(self, html):
        """A class with no rule means the inlined CSS needs regenerating."""
        css = "".join(re.findall(r"<style.*?</style>", html, flags=re.S)).replace("\\", "")
        body = html[html.index("<body"):]
        used = {c for v in re.findall(r'class="([^"\']+)"', body) for c in v.split()}
        hooks = {"tab-btn", "preset-btn"}
        assert {c for c in used - hooks if f".{c}" not in css} == set()


class TestScenarios:
    def test_expected_scenarios(self, scenarios):
        assert list(scenarios) == SCENARIO_IDS

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_three_beats_each_offering_every_stance(self, scenarios, sid):
        assert len(scenarios[sid]) == 3
        for beat in scenarios[sid]:
            assert len(beat["choices"]) == 3
            assert {c["stance"] for c in beat["choices"]} == STANCES

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_choices_are_complete(self, scenarios, sid):
        for beat in scenarios[sid]:
            for choice in beat["choices"]:
                assert set(choice["metrics"]) == {"clarity", "trust", "resolution"}
                for field in ["label:", "stanceLabel:", "response:", "hiddenCostOrGain:"]:
                    assert field in choice["text"]

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_later_beats_bridge_from_every_stance(self, scenarios, sid):
        for beat in scenarios[sid][1:]:
            assert STANCES <= beat["bridges"]

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_loop_position_is_not_a_giveaway(self, scenarios, sid):
        positions = {
            [c["stance"] for c in beat["choices"]].index("loop") for beat in scenarios[sid]
        }
        assert len(positions) > 1

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_staying_in_the_loop_raises_everything_without_clipping(self, scenarios, sid):
        assert all(90 <= v < 100 for v in final_metrics(scenarios[sid], "loop").values())

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_command_buys_clarity_with_trust(self, scenarios, sid):
        result = final_metrics(scenarios[sid], "command")
        assert result["clarity"] > BASELINE > result["trust"]
        assert result["resolution"] < BASELINE

    @pytest.mark.parametrize("sid", SCENARIO_IDS)
    def test_premature_closure_erodes_everything(self, scenarios, sid):
        assert all(v < BASELINE for v in final_metrics(scenarios[sid], "closure").values())


class TestPersistence:
    def test_storage_access_is_guarded(self, html):
        for call in ["localStorage.setItem(", "localStorage.getItem("]:
            assert html.count(call) == 1
            assert "try {" in html[html.index(call) - 80:html.index(call)]


class TestDocumentation:
    def test_loopme_front_matter_matches_page(self):
        with open(LOOPME_PATH, encoding="utf-8") as f:
            text = f.read()
        assert text.startswith("---\n")
        front = text.split("---\n")[1]
        assert "title: The Loop of Resolution" in front
        entry = re.search(r"entry: (.+)", front).group(1)
        assert os.path.isfile(os.path.join(PROJECT_DIR, entry))
