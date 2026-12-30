"""Every version number and every test count in this repo, and all the places that repeat one.

    python3 tools/versions.py                       checks all of them
    python3 tools/versions.py "The Kitchen" 0.4.0   gives a project a new version, everywhere
    python3 tools/versions.py --counts              counts the tests and corrects every place that names a count

The check goes through every document and every script. It fails when a place is behind, when a changelog has no entry for the
version, when a version or a count stands somewhere that isn't listed here, the old ones too, and when a project is missing
from the list. `make test-modular` runs it. What it leaves out is in UNVERSIONED and SKIP. When such a project gets updated, it comes in, in the same PR.

In the places, {v} is the version, {n} is a number of tests, {d} is another number, and … is anything in between: on the same line in a doc,
on the same card on the home page.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OMNI, ROBLOX, MINECRAFT = "OMNI INNOVATIONS", "Roblox Innovations", "Minecraft Innovations"
AUTOMUSE, GEOVOX, STUDIO = "Audio Innovations/AutoMuse", f"{MINECRAFT}/GeoVox", f"{MINECRAFT}/Minecraft Studio"
FUNME, OMNIME, MCME, HEARME = f"{ROBLOX}/FUNME.md", f"{OMNI}/OMNIME.md", f"{MINECRAFT}/MCME.md", "Audio Innovations/HEARME.md"
# What several projects share. Here every version needs a place, in the other files only the project's own
SHARED = ("README.md", "index.html", "CLAUDE.md", "AGENTS.md", FUNME, OMNIME, MCME, HEARME)

# project: (its folder, the changelog and how an entry starts there, the places). The first place is where it's set
PROJECTS = {
    "GeoVox": (GEOVOX, None, [
        (f"{GEOVOX}/src/geovox/__init__.py", '__version__ = "{v}"'),
        (f"{GEOVOX}/pyproject.toml", '\nversion = "{v}"'),
        (f"{GEOVOX}/VOXELME.md", "**Current (v{v}):**"),
        (f"{GEOVOX}/VOXELME.md", "**v{v} (Testing Phase)"),
        (MCME, "| GeoVox |…| v{v} "),
        ("README.md", "GeoVox/)** (v{v}"),
        ("README.md", "GeoVox/) (v{v})"),
        ("CLAUDE.md", "  GeoVox/ … v{v})"),
        ("index.html", ">GeoVox<…phase v{v}<"),
    ]),
    "Minecraft Studio": (STUDIO, (f"{STUDIO}/STUDYME.md", "### What's new in v{v}"), [
        (f"{STUDIO}/src/mcstudio/__init__.py", '__version__ = "{v}"'),
        (f"{STUDIO}/pyproject.toml", '\nversion = "{v}"'),
        (f"{STUDIO}/desktop/build.gradle.kts", ' version = "{v}"'),
        (f"{STUDIO}/Design/ROADMAP_1.0.md", "between v{v} (where we are)"),
        (f"{STUDIO}/Design/ROADMAP_1.0.md", "## Where We Are (v{v})"),
        (MCME, "| Minecraft Studio |…| v{v} "),
        ("README.md", "Minecraft%20Studio/)** (v{v}"),
        ("README.md", "Minecraft%20Studio/) (v{v})"),
        ("CLAUDE.md", "  Minecraft Studio/ … v{v})"),
        ("index.html", ">Minecraft Studio<…phase v{v}<"),
    ]),
    "AutoMuse": (AUTOMUSE, None, [
        (f"{AUTOMUSE}/src/automuse/__init__.py", '__version__ = "{v}"'),
        (f"{AUTOMUSE}/pyproject.toml", '\nversion = "{v}"'),
        (f"{AUTOMUSE}/MUSEME.md", "**v{v} (Testing Phase)"),
        (HEARME, "| AutoMuse |…| v{v} |"),
        ("README.md", "AutoMuse/)** (v{v}"),
        ("README.md", "AutoMuse/) (v{v}"),
        ("CLAUDE.md", "  AutoMuse/ … v{v})"),
        ("index.html", ">AutoMuse<…phase v{v}<"),
    ]),
}


def omni(name, doc, changelog, *places):
    link = name.replace(" ", "%20")
    PROJECTS[name] = (f"{OMNI}/{name}", (f"{OMNI}/{name}/{doc}", changelog), [
        *((f"{OMNI}/{name}/{doc}", place) for place in places),
        (OMNIME, f"| {name} |…| v{{v}} |"),
        ("README.md", f"{link}/)** (v{{v}}" if name != "Omniversal Mathematics" else f"{link}/)…playground (v{{v}})"),
        ("CLAUDE.md", f"  {name}/ … v{{v}})"),
    ])


omni("Omniversal Calculator", "CALCULATEME.md", "## [v{v}] - ")
omni("Omni Writer", "WRITEME.md", "## [v{v}] - ")
omni("Omniversal Mathematics", "MATHME.md", "- **{v}** (", "mathematics.html) (v{v})")
omni("The Loop of Resolution", "LOOPME.md", "### [v{v}] - ", "\nversion: {v}\n")
omni("The Kitchen", "STAYME.md", "### [v{v}] - ", "\nversion: {v}\n")
for card in ("Omniversal Calculator", "Omni Writer", "Omniversal Mathematics", "The Loop of Resolution",
             "The Kitchen: Lights On", "The Kitchen: Night Corridor"):
    PROJECTS[card.split(":")[0]][2].append(("index.html", f">{card}<…>v{{v}}<"))

GAMES = ("Flow Field Obby", "Verse Engine Skywriting", "Ecosystem Survival", "Generative Music Rooms", "Living Story RPG",
         "Academic Planner Study Hub", "Notes Organizer Bulletin Board")
for name in GAMES:
    setup, link = f"{ROBLOX}/{name}/SETUP.md", name.replace(" ", "%20")
    PROJECTS[name] = (f"{ROBLOX}/{name}", (setup, "\n- **{v}** -- "), [
        (setup, "\n**Version {v}** -- "),
        (FUNME, f"| {name} |…| {{v}} |"),
        ("README.md", f"{link}/)**…(v{{v}})"),
    ])

# Folders without a version of their own
UNVERSIONED = {"INVALID_REQUEST", "Undertale Innovations/OvertaleRPG"}

# suite: (where its tests are, the places)
COUNTS = {
    "GeoVox": ([GEOVOX], [
        ("CLAUDE.md", "make test-geovox …({n} tests)"), ("README.md", "| {n} | `make test-geovox`"),
        ("README.md", "GeoVox/)**…{n} passing tests"),
        ("index.html", ">GeoVox<…>{n} tests<"), (f"{GEOVOX}/VOXELME.md", "- **Tests:** {n} tests"),
        (f"{GEOVOX}/VOXELME.md", "palette validation, and {n} tests")]),
    "Roblox": ([f"{ROBLOX}/{name}" for name in GAMES], [
        ("CLAUDE.md", "make test-roblox …({n} tests"), ("README.md", "| {n} | `make test-roblox`"),
        ("index.html", ">Roblox Innovations<…>{n} tests<")]),
    "Originals": (["INVALID_REQUEST"], [
        ("CLAUDE.md", "make test-originals …({n} tests)"), ("README.md", "| {n} | `make test-originals`")]),
    "AutoMuse": ([AUTOMUSE], [
        ("CLAUDE.md", "make test-automuse …({n} tests)"), ("README.md", "| {n} | `make test-automuse`"),
        ("README.md", "session save/load). {n} pass"), (HEARME, "| AutoMuse |…{n} tests"),
        ("index.html", ">AutoMuse<…>{n} tests<"), (f"{AUTOMUSE}/MUSEME.md", "\n{n} passing tests across")]),
    "Minecraft Studio": ([STUDIO], [
        ("CLAUDE.md", "make test-mcstudio …({n} tests)"), ("README.md", "| {n} | `make test-mcstudio`"),
        ("README.md", "Minecraft%20Studio/)**…{n} passing tests"),
        ("index.html", ">Minecraft Studio<…>{n} tests<"),
        (f"{STUDIO}/Design/ROADMAP_1.0.md", "resource pack. {n} tests"),
        (f"{STUDIO}/Design/ARCHITECTURE.md", "\n{n} passing tests, plus"), (f"{STUDIO}/STUDYME.md", "\n{n} passing tests across")]),
    "Omniversal": ([f"{OMNI}/{name}" for name in ("Omniversal Calculator", "Omni Writer", "The Loop of Resolution",
                                                 "The Kitchen", "Omniversal Mathematics")], [
        ("CLAUDE.md", "make test-omniversal …({n} tests)")]),
    "Omniversal Calculator": ([f"{OMNI}/Omniversal Calculator"], [
        ("README.md", "| {n} + {d} + {d} + {d}, and "),
        ("README.md", "Omniversal%20Calculator/)**…{n} passing tests"), ("index.html", ">Omniversal Calculator<…>{n} tests<"),
        (OMNIME, "| Omniversal Calculator |…{n} tests"),
        (f"{OMNI}/Omniversal Calculator/CALCULATEME.md", "\n{n} tests in `tests/")]),
    "Omni Writer": ([f"{OMNI}/Omni Writer"], [
        ("README.md", "| {d} + {n} + {d} + {d}, and "), (OMNIME, "| Omni Writer |…{n} tests")]),
    "The Loop of Resolution": ([f"{OMNI}/The Loop of Resolution"], [
        ("README.md", "| {d} + {d} + {n} + {d}, and "),
        ("README.md", "The%20Loop%20of%20Resolution/)**…{n} passing tests"), (OMNIME, "| The Loop of Resolution |…{n} tests")]),
    "The Kitchen": ([f"{OMNI}/The Kitchen"], [
        ("README.md", "| {d} + {d} + {d} + {n}, and "),
        ("README.md", "The%20Kitchen/)**…{n} passing tests"), (OMNIME, "| The Kitchen |…{n} tests")]),
    "Omniversal Mathematics": ([f"{OMNI}/Omniversal Mathematics"], [
        ("README.md", ", and {n} for Omniversal Mathematics"),
        ("README.md", "Omniversal%20Mathematics/)**…{n} passing tests"), (OMNIME, "| Omniversal Mathematics |…{n} tests")]),
    "Modular": (["tests/modular"], [
        ("CLAUDE.md", "make test-modular …({n} tests)"), ("README.md", "| {n} | `make test-modular`")]),
}
SUITES = ("GeoVox", "Roblox", "Originals", "AutoMuse", "Minecraft Studio", "Omniversal", "Modular")
COUNTS["All"] = ([folder for suite in SUITES for folder in COUNTS[suite][0]], [
    ("CLAUDE.md", "make test … suites ({n} tests)"), ("README.md", "\n{n} tests in 7 suites")])
# And the places that say how many files the tests are in
FILES = {
    "AutoMuse": [(f"{AUTOMUSE}/MUSEME.md", "passing tests across {n} test files")],
    "Minecraft Studio": [(f"{STUDIO}/STUDYME.md", "passing tests across {n} test files")],
}

# Lines that are about one version for good, or about one count at that time. They stay when the version moves on
HISTORY = (
    ("CLAUDE.md", "since v0.6.0 the new window"), ("CLAUDE.md", "released with v0.6.0"),
    ("CLAUDE.md", "That's v0.6.1, out since"), ("CLAUDE.md", "They came back in v1.5.0"),
    ("README.md", "the v1.0.3 manual audit"), ("README.md", "New in v2.1:"), (MCME, "v1.0"),
    (MCME, "since v0.5.1. Since v0.6.0 the new window"), (MCME, "v0.6.1, out since 2026-12-30"),
    (FUNME, "### Code changes ("), (FUNME, "\n- **1."), (FUNME, "Verified (1."),
    (f"{STUDIO}/Design/ROADMAP_1.0.md", "\n- **v0."), (f"{STUDIO}/STUDYME.md", "releases/tag/mcstudio-v0.6.1"),
    (f"{STUDIO}/Design/ROADMAP_1.0.md", "it goes out without it, as v0.6.1"), (f"{STUDIO}/STUDYME.md", "all 3,160 tests of the repo"),
    (f"{OMNI}/The Kitchen/STAYME.md", "taken to v0.3.0"), (f"{ROBLOX}/Ecosystem Survival/SETUP.md", "Before 1.1.0"),
    ("CLAUDE.md", "Fetch the v2.4 release notes"), (".github/workflows/mcstudio-exe.yml", "A tag such as mcstudio-v0.5.1"),
    ("tests/modular/test_release.py", "mcstudio-v9.9.9"), ("tests/modular/test_versions.py", "v7.7.7"), ("tests/modular/test_versions.py", '("app.'), ("tests/modular/test_versions.py", '("App.'), ("tests/modular/test_versions.py", '("words", ["8 tests"'),
    (f"{AUTOMUSE}/MUSEME.md", "*new in v0.2.0*"), (f"{GEOVOX}/VOXELME.md", "**What's next (v0.4.0"),
    (f"{OMNI}/Omni Writer/WRITEME.md", "Version 2.2 by Claude"), (f"{OMNI}/Omni Writer/Omni Writer.json", '"version": "0.0.1"'),
    (f"{OMNI}/Omni Writer/tests/test_omni_writer.py", "#  v2.1.0 FEATURE"),
    (f"{OMNI}/Omni Writer/tests/test_omni_writer.py", "TOKEN COUNTING (v2.2)"),
    (f"{STUDIO}/tests/test_validate.py", '("v1.0", WARNING'),
    # Minecraft Studio's plan: which layer came, or comes, with which version
    *((f"{STUDIO}/Design/ROADMAP_1.0.md", start) for start in (
        "and v1.0.0 (a usable", "What this said at v0.4.0", "### Layer ", "tag came with v0.5.1", "Minecraft Studio v1.0.0. A",
        "| Binary | v0.5.x", "v0.4.0 proves this", "- **v1.0.0** -- The full", "2. **v1.0: Full IDE", *(f"\n| {layer} | v" for layer in range(1, 9)))),
    (f"{STUDIO}/Design/ARCHITECTURE.md", "Editor APIs (v0.5.0)"), (f"{STUDIO}/Design/ARCHITECTURE.md", "looked like at v0.2.0"),
    *((f"{STUDIO}/STUDYME.md", start) for start in (
        "\n### Layer ", "| **Binary Milestone** |", "\n### The desktop app -- v", "\n### The new window -- v", "name=Gems, version=1.0.0",
        "such as `mcstudio-v0.6.0`",
        *(f"\n| **{layer}** |" for layer in range(1, 9)))),
    # The version of the mod that somebody makes, and of tools in what the Studio exports
    (f"{STUDIO}/src/mcstudio/app/example_mod.json", '"version": "'), (f"{STUDIO}/desktop/shared/src/main/resources/example_mod.json", '"version": "'),
    (f"{STUDIO}/src/mcstudio/model/project.py", 'version: str = "'), (f"{STUDIO}/src/mcstudio/model/project.py", 'data.get("version", "'),
    (f"{STUDIO}/desktop/shared/src/main/kotlin/model/ModProject.kt", 'text("version", "'),
    (f"{STUDIO}/desktop/compose/src/main/kotlin/Main.kt", 'studio.set("version", "'),
    (f"{STUDIO}/tests/full_project.py", 'mod_id="fullmod"'), (f"{STUDIO}/tests/test_model.py", 'p.version == "'),
    *((f"{STUDIO}/{file}", start) for file in ("src/mcstudio/export/forge.py", "src/mcstudio/export/neoforge.py",
      "desktop/shared/src/main/kotlin/export/Forge.kt", "desktop/shared/src/main/kotlin/export/NeoForge.kt")
      for start in ("id 'org.gradle.toolchains.foojay-resolver-convention' version", "id 'net.minecraftforge.gradle' version")),
    (".github/workflows/mcstudio-desktop.yml", "gradle-version:"),
    (".github/workflows/mcstudio-exe.yml", "python-version:"), (".github/workflows/ci.yml", "python-version:"),
    (f"{STUDIO}/desktop/PICKME.md", "From v0.6.0 on"), (f"{STUDIO}/desktop/PICKME.md", "for the v0.6.0 release"),
)
# Versions of other people's software that a project's documents name: loaders, build tools, libraries
OTHERS = {
    "Minecraft Studio": """0.17.3 0.19.5 0.20.1 0.30.2 1.8.5 1.11.1 1.13.0 2.0.152 2.5.0 3.5.171 7.0.42 8.14.3 9.6.1 9.9.4 15.0.3 19.0.1 21.11.48
                           23.3.6 53.1.0 54.1.0 61.2.6 68.0.2""".split(),
    "The Kitchen": ["0.160.0"], "The Loop of Resolution": ["4.3.5"],
}
SKIP = re.compile(r"/vendor/|/Design/HISTORY\.md$|/three[.\w]*js$|vanilla_ids\.json$|^tools/versions\.py$")
MINECRAFTS = re.compile(r"1\.(1[2-9]|2\d)(\.|$)|2[5-9]\.")
VERSION = r"\d+\.\d+\.\d+"
ANY_COUNT = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+)\*{0,2} (?:passing |automatic )?(?:tests?\b(?! suites| files)|test files\b)")
# "version": "1.2.3", __version__ = '1.2.3', version: str = "1.2.3", version "1.2.3"
# The whole word, or the end of APP_VERSION and appVersion, but not of "conversion"
CALLED = r"""(?:\w*(?:_|(?<=[a-z])(?=V)))?(?i:version)\w*(?:["']?\s*:\s*[a-z]+)?[\s"'`:=|*<>{\[-]{1,12}"""
# 1.2.3, and the short one: v1.2, version 1.2, "version": "1.2"
ANY_VERSION = re.compile(rf"(?<![\w.])(?:v?({VERSION})(?!\.?\d|-\w)|(?:v|{CALLED})(\d+\.(?:\d+|x))(?!\.?\d))")
CALLED_VERSION = re.compile(r"(?<!\w)" + CALLED + "$")
DOCUMENTS = (".md", ".html", ".luau", ".toml", ".txt", ".json", ".properties", ".spec")
SCRIPTS = r"\.(html|py|kts?|java|js|luau|json|yml|toml|txt|spec|properties)$|(^|/)Makefile$"


def text(file):
    return (ROOT / file).read_text(encoding="utf-8")


def pattern(file, place):
    """The place as a regular expression. Its one group is the number."""
    between = r"(?:(?!card-title)[\s\S])*?" if file.endswith(".html") else r"[^\n]*?"
    parts = re.split(r"(…|\{v\}|\{n\}|\{d\})", place)
    known = {"…": between, "{v}": rf"(?<![\d.])({VERSION})(?!\.?\d)", "{d}": r"\d+",
             "{n}": r"(?<![\d.])(\d+)(?!\d)"}
    return re.compile("".join(known.get(part, re.escape(part)) for part in parts))


def found(file, place):
    return list(pattern(file, place).finditer(text(file)))


def write(file, place, number):
    old = text(file)
    new = pattern(file, place).sub(lambda m: m[0][:m.start(1) - m.start()] + str(number) + m[0][m.end(1) - m.start():], old)
    if new != old:
        (ROOT / file).write_text(new, encoding="utf-8", newline="")
        print(f"  {file}: {place.strip()} -> {number}")


def current(name):
    file, place = PROJECTS[name][2][0]
    return found(file, place)[0][1]


def tracked():
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, check=True).stdout.decode()
    return [name for name in names.split("\0") if name and (ROOT / name).is_file()]


def behind(places, number, what):
    problems = []
    for file, place in places:
        matches = found(file, place)
        if not matches:
            problems.append(f"{file}: \"{place.strip()}\" isn't there any more ({what})")
        problems += [f"{file}: \"{place.strip()}\" says {m[1]}, and {what} is {number}" for m in matches if m[1] != str(number)]
    return problems


def allowed(file, content, places):
    """Which parts of a file are in the list: the places, the changelog entries and the lines that are history."""
    spans = [m.span() for name, place in places if name == file for m in pattern(file, place).finditer(content)]
    for name, start in HISTORY:
        if name == file:
            for m in re.finditer(re.escape(start), content):
                end = content.find("\n", m.end())
                spans.append((m.start(), len(content) if end < 0 else end))
    return spans


def documents(files):
    """Every file with words in it, but the vendored ones and the old plans."""
    return ((file, text(file)) for file in files if (file.endswith(".md") or re.search(SCRIPTS, file)) and not SKIP.search(file))


def check_versions():
    problems, places = [], []
    versions = {name: current(name) for name in PROJECTS}
    for name, (_, changelog, own) in PROJECTS.items():
        problems += behind(own, versions[name], name)
        places += own
        if changelog:
            places.append(changelog)
            entries = found(*changelog)
            if not entries or entries[0][1] != versions[name]:
                problems.append(f"{changelog[0]}: the newest entry is {entries[0][1] if entries else 'missing'}, "
                                f"and {name} is {versions[name]}")
    files = tracked()
    for file, content in documents(files):
        spans = allowed(file, content, places)
        owner = next((name for name, (folder, *_) in PROJECTS.items() if file.startswith(folder + "/")), None)
        for m in ANY_VERSION.finditer(content):
            number = m[1] or m[2]
            if (any(start <= m.start(m.lastindex) and m.end() <= end for start, end in spans) or MINECRAFTS.match(number)
                    or number in OTHERS.get(owner, ())):
                continue
            # In a script a plain 1.2.3 can be anything. A v1.2.3 is one of ours, and so is what's called a version
            if (m[2] or m[0][0] == "v" or file in SHARED or (owner and file.endswith(DOCUMENTS))
                    or CALLED_VERSION.search(content, content.rfind("\n", 0, m.start()) + 1, m.start())):
                line = content.count("\n", 0, m.start()) + 1
                problems.append(f"{file}:{line}: {m[0].strip()} isn't in tools/versions.py. Is it a place to keep current, or history?")
    folders = {"/".join(file.split("/")[:2]) for file in files if file.count("/") > 1 and " INNOVATIONS/" in file.upper()}
    known = {folder for folder, *_ in PROJECTS.values()} | UNVERSIONED
    return problems + [f"{folder} has no version in tools/versions.py" for folder in sorted(folders - known)]


def count(folder):
    """How many tests a folder has, and in how many files."""
    result = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                            cwd=ROOT / folder, capture_output=True, text=True)
    collected = re.search(r"^(\d+) tests? collected", result.stdout, re.MULTILINE)
    if result.returncode or not collected:
        sys.exit(f"The tests in {folder} can't be counted:\n{result.stdout[-1500:]}{result.stderr[-500:]}")
    return int(collected[1]), len(set(re.findall(r"^(\S+\.py)::", result.stdout, re.MULTILINE)))


def counts():
    """Every number that has to do with tests: (its places, the number, what it is)"""
    each = {folder: count(folder) for folder in COUNTS["All"][0]}
    for suite, (folders, places) in COUNTS.items():
        yield places, sum(each[folder][0] for folder in folders), f"the number of tests of {suite}"
        if suite in FILES:
            yield FILES[suite], sum(each[folder][1] for folder in folders), f"the number of test files of {suite}"


def check_new_counts():
    problems, places = [], [place for own in [*(own for _, own in COUNTS.values()), *FILES.values()] for place in own]
    for file, content in documents(tracked()):
        spans = allowed(file, content, places)
        if file.endswith("CALCULATEME.md"):
            spans.append((content.index("# Changelog"), len(content)))
        for m in ANY_COUNT.finditer(content):
            if not any(start <= m.start(1) and m.end(1) <= end for start, end in spans):
                line = content.count("\n", 0, m.start()) + 1
                problems.append(f"{file}:{line}: \"{m[0]}\" isn't in tools/versions.py. Is it a place to keep current, or history?")
    return problems


def check_counts():
    return [problem for each in counts() for problem in behind(*each)] + check_new_counts()


def main(arguments):
    if arguments == ["--counts"]:
        for places, number, _ in counts():
            for place in places:
                write(*place, number)
    elif len(arguments) == 2:
        name, version = arguments
        if name not in PROJECTS or not re.fullmatch(VERSION, version):
            sys.exit(f"Give one of these and a version such as 1.2.3: {', '.join(PROJECTS)}")
        for place in PROJECTS[name][2]:
            write(*place, version)
    elif arguments:
        sys.exit(__doc__)
    problems = check_versions() + check_counts()
    if problems:
        sys.exit("\n".join(problems))
    print(f"All {len(PROJECTS)} versions and {len(COUNTS)} test counts are the same everywhere")


if __name__ == "__main__":
    main(sys.argv[1:])
