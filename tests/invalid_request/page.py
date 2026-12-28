"""Runs the script of an HTML project in Node, with a pretend page around it."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = Path(__file__).resolve().parents[2] / "INVALID_REQUEST" / "HTML Files"

PRETEND_PAGE = """
const anything = new Proxy(() => {}, { get: (own, name) => name === Symbol.toPrimitive ? () => 0 : anything, set: () => true, apply: () => anything });
const element = () => new Proxy({ style: {}, children: [], clientWidth: 840, clientHeight: 840, value: '',
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false } },
    { get: (own, name) => name in own ? own[name] : anything, set: (own, name, value) => (own[name] = value, true) });
const elements = {};
const document = { getElementById: id => elements[id] ??= element(), createElement: element,
    querySelectorAll: () => [], addEventListener() {} };
const window = { addEventListener() {}, innerWidth: 800, innerHeight: 600 };
const requestAnimationFrame = () => {};
const stored = {};
globalThis.localStorage = { getItem: key => stored[key] ?? null, setItem(key, value) { stored[key] = String(value); } };
"""


def script_of(name):
    page = (HTML / name).read_text(encoding="utf-8")
    return page[page.rindex("<script>") + len("<script>"):page.rindex("</script>")]


def run_page(name, code):
    """Run the page's script, then `code`, and give back what `code` returns."""
    if not shutil.which("node"):
        pytest.skip("Node isn't installed")
    program = f"{PRETEND_PAGE}\n{script_of(name)}\nconsole.log(JSON.stringify((() => {{ {code} }})()));process.exit();"
    done = subprocess.run(["node", "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])
