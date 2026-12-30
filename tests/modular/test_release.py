"""The release step of the Windows workflow, run against a pretend `gh`."""

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).parents[2] / ".github/workflows/mcstudio-exe.yml"
PRETEND_GH = """#!/bin/bash
case "$2 $4" in
  "view ") [ -e body ] ;;
  "view --json") if [ "$5" = assets ]; then cat assets 2>/dev/null || true; else cat body; fi ;;
  "upload "*) echo "$4" >> uploaded; echo "$4" >> assets ;;
  "edit --notes") printf '%s' "$5" > body ;;
  "create "*) echo created > uploaded; printf '%s' "${@: -1}" > body ;;
  *) echo "gh $*" >&2; exit 1 ;;
esac
"""


def release(folder, body):
    """Run the step once more, with a release that has this text already, and give back its new text."""
    if body is not None:
        (folder / "body").write_text(body, encoding="utf-8")
    step = WORKFLOW.read_text(encoding="utf-8").split("- name: Make the release")[1].split("run: |\n")[1]
    (folder / "gh").write_text(PRETEND_GH, encoding="utf-8")
    (folder / "gh").chmod(0o755)
    subprocess.run(["bash", "-e", "-c", textwrap.dedent(step)], cwd=folder, check=True, timeout=30,
                   env={**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
                        "GITHUB_REF_NAME": "mcstudio-v9.9.9"})
    assert (folder / "uploaded").exists() or (folder / "assets").exists()
    return (folder / "body").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the step runs on Linux")
@pytest.mark.parametrize("body", [None, "", "My own notes.\n\n* What's changed"])
def test_every_release_says_how_to_download(tmp_path, body):
    """A release that already had notes used to get the file and no instructions."""
    text = release(tmp_path, body)
    assert text.startswith(body or "Download `mcstudio.exe`")
    assert text.count("Download `mcstudio.exe`") == 1 and '"Source code"' in text
    assert "\n " not in text
    assert release(tmp_path, None) == text  # running it again adds nothing


def test_a_file_that_is_there_stays(tmp_path):
    """An upload over an old file deletes that one first, so a failed upload would have left the release without it."""
    (tmp_path / "assets").write_text("mcstudio.exe\n", encoding="utf-8")
    release(tmp_path, "Mine")
    assert (tmp_path / "uploaded").read_text(encoding="utf-8").split() == ["mcstudio-window.zip"]
