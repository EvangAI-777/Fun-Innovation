"""Tests for academic-planner.html. The scanning itself needs a browser and the internet."""

from pathlib import Path

PAGE = (Path(__file__).parents[2] / "INVALID_REQUEST/HTML Files/academic-planner.html").read_text("utf-8")


def test_quotes_survive_in_the_table():
    """A quiz on "Hamlet" used to end at the first quote."""
    assert "div.innerHTML.replace(/\"/g, '&quot;')" in PAGE


def test_every_page_of_a_pdf_is_read():
    assert "number <= pdf.numPages" in PAGE and "getPage(1)" not in PAGE
    assert "yield canvas" in PAGE  # one at a time, or a long PDF fills up the memory


def test_an_empty_schedule_stays_empty():
    """The example rows are only for the first visit."""
    assert "if (saved === null)" in PAGE
