"""Every HTML project: are all its tags closed in the right order?"""

from html.parser import HTMLParser

import pytest

from .page import HTML

EMPTY = {"meta", "link", "input", "br", "hr", "img"}


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open = []

    def handle_starttag(self, tag, attrs):
        if tag not in EMPTY:
            self.open.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        assert self.open and self.open[-1][0] == tag, f"line {self.getpos()[0]}: </{tag}> closes {self.open[-1:]}"
        self.open.pop()


@pytest.mark.parametrize("path", sorted(HTML.glob("*.html")), ids=lambda p: p.stem)
def test_tags_close_in_order(path):
    """A </div> on a <nav> once threw the whole editor of the Notes Organizer out of its place."""
    tags = Tags()
    tags.feed(path.read_text(encoding="utf-8"))
    assert not tags.open
