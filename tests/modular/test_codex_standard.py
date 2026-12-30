"""The Codex Standard is in CLAUDE.md, with the same words as in Blended and Possibility.

It reads only this repository's own copy: every repository works on its own.
"""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The same in all three repositories. When the standard changes, change it in all three, and this too.
FINGERPRINT = "c1e1f4bc3b26ca3b"


def test_the_codex_standard_is_the_same_in_all_three():  # by its fingerprint, the other two aren't read
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    start, end = "<!-- codex-standard:start", "<!-- codex-standard:end -->"
    assert text.count(start) == text.count(end) == 1
    standard = text[text.index(start):text.index(end)]
    for step in range(9):
        assert f"\n### {step}. " in standard, f"step {step} is missing"
    # Blended writes Charles where the other two write Charlie
    words = " ".join(standard.replace("Charles", "Charlie").split())
    found = hashlib.sha256(words.encode()).hexdigest()[:16]
    assert found == FINGERPRINT, f"The Codex Standard changed here. Change all three repositories, and put {found} into the check of each"


def test_what_belongs_to_the_standard_is_here():
    claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "### The Codex Standard in Fun-Innovation" in claude
    template = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
    assert "- [ ] The Codex Standard in `CLAUDE.md` was followed, steps 0 to 8" in template
    # Codex reads this one by itself
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "## The Codex Standard" in agents and "## Review guidelines" in agents
