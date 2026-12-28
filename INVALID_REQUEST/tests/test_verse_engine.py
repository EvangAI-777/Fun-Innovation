"""Tests for the Verse Engine poetry generator."""

import re
from programs import verse_engine

WORDS = verse_engine.WORDS
VOICES = verse_engine.VOICES
TEMPLATES = verse_engine.TEMPLATES
HAIKU_LINES = verse_engine.HAIKU_LINES
CONNECTORS = verse_engine.CONNECTORS
PREPOSITIONS = verse_engine.PREPOSITIONS
ARTICLES = verse_engine.ARTICLES
VerseEngine = verse_engine.VerseEngine

EXPECTED_CATEGORIES = {"nature", "time", "emotion", "body", "abstract"}
EXPECTED_VOICES = {"melancholic", "hopeful", "surreal", "observational", "fierce"}
EXPECTED_WORD_TYPES = {"nouns", "verbs", "adjectives"}
EXPECTED_TEMPLATE_TYPES = {"simple", "medium", "complex", "question", "statement"}
VALID_PLACEHOLDERS = {"{article}", "{adj}", "{adj2}", "{noun}", "{noun2}",
                      "{verb}", "{verb2}", "{preposition}", "{connector}",
                      "{nouns}", "{do}"}


# ---------------------------------------------------------------------------
# Word bank integrity
# ---------------------------------------------------------------------------

class TestWordBanks:
    def test_all_categories_present(self):
        assert set(WORDS.keys()) == EXPECTED_CATEGORIES

    def test_each_category_has_all_word_types(self):
        for cat, bank in WORDS.items():
            assert set(bank.keys()) == EXPECTED_WORD_TYPES, (
                f"Category '{cat}' missing word types: {EXPECTED_WORD_TYPES - set(bank.keys())}"
            )

    def test_word_lists_nonempty(self):
        for cat, bank in WORDS.items():
            for word_type, words in bank.items():
                assert len(words) >= 5, (
                    f"WORDS['{cat}']['{word_type}'] has only {len(words)} words"
                )

    def test_no_duplicate_words_within_list(self):
        for cat, bank in WORDS.items():
            for word_type, words in bank.items():
                dupes = [w for w in words if words.count(w) > 1]
                assert not dupes, (
                    f"WORDS['{cat}']['{word_type}'] has duplicates: {set(dupes)}"
                )


# ---------------------------------------------------------------------------
# Voice configuration
# ---------------------------------------------------------------------------

class TestVoices:
    def test_all_voices_present(self):
        assert set(VOICES.keys()) == EXPECTED_VOICES

    def test_voices_have_required_fields(self):
        required = {"concepts", "templates", "adjective_bias", "verb_bias",
                    "line_count", "short_line_chance"}
        for name, voice in VOICES.items():
            missing = required - set(voice.keys())
            assert not missing, f"Voice '{name}' missing fields: {missing}"

    def test_voice_concepts_reference_valid_categories(self):
        for name, voice in VOICES.items():
            invalid = set(voice["concepts"]) - EXPECTED_CATEGORIES
            assert not invalid, (
                f"Voice '{name}' references invalid categories: {invalid}"
            )

    def test_voice_templates_reference_valid_types(self):
        for name, voice in VOICES.items():
            invalid = set(voice["templates"]) - EXPECTED_TEMPLATE_TYPES
            assert not invalid, (
                f"Voice '{name}' references invalid template types: {invalid}"
            )

    def test_voice_line_counts_are_valid_ranges(self):
        for name, voice in VOICES.items():
            lo, hi = voice["line_count"]
            assert lo > 0 and hi >= lo, (
                f"Voice '{name}' has invalid line_count: ({lo}, {hi})"
            )

    def test_voice_bias_words_exist_in_word_banks(self):
        all_adjectives = set()
        all_verbs = set()
        for bank in WORDS.values():
            all_adjectives.update(bank["adjectives"])
            all_verbs.update(bank["verbs"])
        for name, voice in VOICES.items():
            bad_adj = set(voice["adjective_bias"]) - all_adjectives
            bad_verb = set(voice["verb_bias"]) - all_verbs
            assert not bad_adj, (
                f"Voice '{name}' has adjective biases not in any word bank: {bad_adj}"
            )
            assert not bad_verb, (
                f"Voice '{name}' has verb biases not in any word bank: {bad_verb}"
            )


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

class TestTemplates:
    def test_all_template_types_present(self):
        assert set(TEMPLATES.keys()) == EXPECTED_TEMPLATE_TYPES

    def test_each_type_has_templates(self):
        for ttype, templates in TEMPLATES.items():
            assert len(templates) >= 3, (
                f"Template type '{ttype}' has only {len(templates)} templates"
            )

    def test_templates_use_only_valid_placeholders(self):
        for ttype, templates in TEMPLATES.items():
            for t in templates:
                found = set(re.findall(r"\{[a-z0-9]+\}", t))
                invalid = found - VALID_PLACEHOLDERS
                assert not invalid, (
                    f"Template '{t}' in '{ttype}' has invalid placeholders: {invalid}"
                )

    def test_haiku_templates_exist(self):
        assert 5 in HAIKU_LINES
        assert 7 in HAIKU_LINES
        assert len(HAIKU_LINES[5]) >= 3
        assert len(HAIKU_LINES[7]) >= 3

    def test_haiku_templates_use_valid_placeholders(self):
        for syllable, templates in HAIKU_LINES.items():
            for t in templates:
                found = set(re.findall(r"\{[a-z0-9]+\}", t))
                invalid = found - VALID_PLACEHOLDERS
                assert not invalid, (
                    f"Haiku template '{t}' ({syllable}-syl) has invalid placeholders: {invalid}"
                )


# ---------------------------------------------------------------------------
# Structural elements
# ---------------------------------------------------------------------------

class TestStructuralElements:
    def test_connectors_nonempty(self):
        assert len(CONNECTORS) >= 5

    def test_prepositions_nonempty(self):
        assert len(PREPOSITIONS) >= 5

    def test_articles_nonempty(self):
        assert len(ARTICLES) >= 5


# ---------------------------------------------------------------------------
# Generation — functional tests
# ---------------------------------------------------------------------------

class TestGeneration:
    def _engine(self):
        e = VerseEngine()
        e.set_voice("melancholic")
        return e

    def test_fill_template_no_unfilled_placeholders(self):
        e = self._engine()
        for ttype, templates in TEMPLATES.items():
            for t in templates:
                result = e.fill_template(t)
                leftover = re.findall(r"\{[a-z0-9]+\}", result)
                assert not leftover, (
                    f"Template '{t}' left unfilled: {leftover}, got '{result}'"
                )

    def test_generate_poem_for_each_voice(self):
        e = VerseEngine()
        for voice_name in EXPECTED_VOICES:
            poem = e.generate_poem(voice_name)
            lines = [l for l in poem.split("\n") if l.strip()]
            assert len(lines) >= 2, (
                f"Voice '{voice_name}' produced too few lines: {lines}"
            )

    def test_poem_line_count_in_range(self):
        e = VerseEngine()
        for voice_name in EXPECTED_VOICES:
            lo, hi = VOICES[voice_name]["line_count"]
            for _ in range(5):
                poem = e.generate_poem(voice_name)
                lines = [l for l in poem.split("\n") if l.strip()]
                # Stanza breaks can reduce visible lines, and truncation can too
                # but non-empty lines should be at least min
                assert len(lines) >= lo - 1, (
                    f"Voice '{voice_name}' produced only {len(lines)} lines, expected >= {lo - 1}"
                )

    def test_generate_haiku_has_three_lines(self):
        e = VerseEngine()
        for _ in range(10):
            haiku = e.generate_haiku()
            lines = haiku.split("\n")
            assert len(lines) == 3, f"Haiku has {len(lines)} lines: {lines}"

    def test_generate_couplet_has_two_lines(self):
        e = VerseEngine()
        for _ in range(10):
            couplet = e.generate_couplet()
            lines = couplet.split("\n")
            assert len(lines) == 2, f"Couplet has {len(lines)} lines: {lines}"

    def test_generate_fragment_has_a_line_or_two(self):
        e = VerseEngine()
        for _ in range(10):
            frag = e.generate_fragment()
            lines = frag.split("\n")
            assert len(lines) in (1, 2), f"Fragment has {len(lines)} lines: {lines}"

    def test_different_voices_produce_different_output(self):
        """Not a strict test — just checks that voices don't always produce identical text."""
        e = VerseEngine()
        poems = set()
        for voice_name in EXPECTED_VOICES:
            poems.add(e.generate_poem(voice_name))
        assert len(poems) > 1, "All voices produced identical poems"

    def test_used_words_tracking(self):
        e = self._engine()
        e.used_words.clear()
        _ = e.get_word("nouns")
        assert len(e.used_words) == 1

    def test_set_invalid_voice_falls_back(self):
        e = VerseEngine()
        e.set_voice("nonexistent_voice")
        assert e.voice is not None, "Setting invalid voice should fall back to random"


class TestWhatTheDocsPromise:
    def test_syllables(self):
        words = {1: "stone holds fades aches tongue scarred", 2: "touches rises trembles beyond quiet simple",
                 3: "familiar collapses memory everything", 4: "impossible necessary eternity", 5: "inevitable"}
        for count, line in words.items():
            for word in line.split():
                assert verse_engine.syllables(word) == count, word

    def test_a_haiku_is_5_7_5_in_every_voice(self):
        e = VerseEngine()
        for voice_name in EXPECTED_VOICES:
            for _ in range(20):
                haiku = e.generate_haiku(voice_name)
                assert [verse_engine.syllables(line) for line in haiku.split("\n")] == [5, 7, 5], haiku

    def test_every_voice_uses_all_its_own_words(self):
        """'Bright' and eleven more once belonged to a voice that never said them."""
        for voice_name in EXPECTED_VOICES:
            e = VerseEngine()
            e.set_voice(voice_name)
            said = set()
            for _ in range(2000):
                e.used_words.clear()
                said |= {e.get_word("adjectives"), e.get_word("verbs")}
            assert said >= set(e.voice["adjective_bias"] + e.voice["verb_bias"])

    def test_an_ancient_river(self, monkeypatch):
        e = VerseEngine()
        poems = " ".join(e.generate_poem() for _ in range(300)).replace("\n", " ")
        assert not re.search(r"\ba [aeiou]", poems)

        # 300 poems nearly always have an "an" in them, but not always. So this one is made to order
        e.set_voice("surreal")
        monkeypatch.setattr(verse_engine, "ARTICLES", ["a"])
        monkeypatch.setattr(e, "get_word", lambda *asked: "ancient")
        assert e.fill_template("{article} {adj} river") == "an ancient river"
        assert e.fill_template("{article} hour, {article} river") == "an hour, a river"

    def test_enter_gives_the_next_poem_of_the_same_kind(self, monkeypatch, capsys):
        answers = iter(["2", "5", "2", "", "", "q"])  # A voice (fierce), a form (haiku), and two more
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        verse_engine.main()
        assert capsys.readouterr().out.count("[fierce]") == 3

    def test_the_first_words_and_lines_are_all_here(self):
        """What the first version could say, it still can."""
        body = set(verse_engine.PLURALS["body"]) | set(WORDS["body"]["nouns"])
        assert body >= {"hands", "eyes", "heart", "bones", "skin", "breath", "voice", "blood", "mouth",
                        "fingers", "chest", "shoulders", "spine", "tongue", "teeth"}
        assert {"where does the {noun} {do}?", "is this {article} {noun} or {article} {noun2}?"} <= set(TEMPLATES["question"])
        assert "all {nouns} {do}" in TEMPLATES["statement"]

    def test_plain_verbs(self):
        for verb, plain in {"holds": "hold", "carries": "carry", "touches": "touch", "aches": "ache", "passes": "pass",
                            "vanishes": "vanish", "rises": "rise", "stretches": "stretch", "reaches": "reach"}.items():
            assert verse_engine.plain(verb) == plain
