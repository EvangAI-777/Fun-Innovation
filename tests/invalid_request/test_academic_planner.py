"""Tests for academic-planner.html. The scanning itself needs a browser and the internet."""

from pathlib import Path

from .page import run_page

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


def import_with(storage):
    return run_page("academic-planner.html", f"""
        localStorage.setItem = () => {{ {storage} }};
        document.getElementById('import-data').value = '[{{"assignment": "Essay"}}]';
        importData();
        return [assignments[0].assignment, document.getElementById('save-status').textContent];""")


def test_an_import_that_was_not_saved_says_so():
    """"Imported!" used to cover up the warning, and a reload lost everything."""
    assert import_with("") == ["Essay", "Imported!"]
    row, status = import_with("throw new Error('full')")
    assert row == "Essay" and status.startswith("Couldn't save!")


def test_works_without_internet():
    """The scanning libraries come from the internet. Without them, the whole page used to stay empty."""
    assert run_page("academic-planner.html", """
        const examples = assignments.length;
        addRow();
        return [canScan, examples > 0, assignments.length - examples];""") == [False, True, 1]
