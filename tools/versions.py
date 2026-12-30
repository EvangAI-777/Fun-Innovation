"""Every version number and every test count in this repo, and all the places that repeat one.

    python3 tools/versions.py                       checks all of them
    python3 tools/versions.py "The Kitchen" 0.4.0   gives a project a new version, everywhere
    python3 tools/versions.py --counts              counts the tests and corrects every place that names a count

The check fails when a place is behind, when a changelog has no entry for the version, when a version or a count stands
somewhere that isn't listed here, and when a project is missing from the list. `make test-modular` runs it.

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
        ("index.html", ">AutoMuse<…>{n} tests<")]),
    "Minecraft Studio": ([STUDIO], [
        ("CLAUDE.md", "make test-mcstudio …({n} tests)"), ("README.md", "| {n} | `make test-mcstudio`"),
        ("index.html", ">Minecraft Studio<…>{n} tests<"),
        (f"{STUDIO}/Design/ROADMAP_1.0.md", "resource pack. {n} tests")]),
    "Omniversal": ([f"{OMNI}/{name}" for name in ("Omniversal Calculator", "Omni Writer", "The Loop of Resolution",
                                                 "The Kitchen", "Omniversal Mathematics")], [
        ("CLAUDE.md", "make test-omniversal …({n} tests)")]),
    "Omniversal Calculator": ([f"{OMNI}/Omniversal Calculator"], [
        ("README.md", "| {n} + {d} + {d} + {d}, and "), ("index.html", ">Omniversal Calculator<…>{n} tests<"),
        (OMNIME, "| Omniversal Calculator |…{n} tests"),
        (f"{OMNI}/Omniversal Calculator/CALCULATEME.md", "\n{n} tests in `tests/")]),
    "Omni Writer": ([f"{OMNI}/Omni Writer"], [
        ("README.md", "| {d} + {n} + {d} + {d}, and "), (OMNIME, "| Omni Writer |…{n} tests")]),
    "The Loop of Resolution": ([f"{OMNI}/The Loop of Resolution"], [
        ("README.md", "| {d} + {d} + {n} + {d}, and "), (OMNIME, "| The Loop of Resolution |…{n} tests")]),
    "The Kitchen": ([f"{OMNI}/The Kitchen"], [
        ("README.md", "| {d} + {d} + {d} + {n}, and "), (OMNIME, "| The Kitchen |…{n} tests")]),
    "Omniversal Mathematics": ([f"{OMNI}/Omniversal Mathematics"], [
        ("README.md", ", and {n} for Omniversal Mathematics"), (OMNIME, "| Omniversal Mathematics |…{n} tests")]),
    "Modular": (["tests/modular"], [
        ("CLAUDE.md", "make test-modular …({n} tests)"), ("README.md", "| {n} | `make test-modular`")]),
}
SUITES = ("GeoVox", "Roblox", "Originals", "AutoMuse", "Minecraft Studio", "Omniversal", "Modular")
COUNTS["All"] = ([folder for suite in SUITES for folder in COUNTS[suite][0]], [
    ("CLAUDE.md", "make test … suites ({n} tests)"), ("README.md", "\n{n} tests in 7 suites")])

# Lines that are about one version for good, or about one count at that time. They stay when the version moves on
HISTORY = (
    ("CLAUDE.md", "since v0.6.0 the new window"), ("CLAUDE.md", "released with v0.6.0"),
    ("CLAUDE.md", "That's v0.6.1, out since"), ("CLAUDE.md", "They came back in v1.5.0"),
    ("README.md", "the v1.0.3 manual audit"),
    (MCME, "since v0.5.1. Since v0.6.0 the new window"), (MCME, "v0.6.1, out since 2026-12-30"),
    (FUNME, "### Code changes ("), (FUNME, "\n- **1."), (FUNME, "Verified (1."),
    (f"{STUDIO}/Design/ROADMAP_1.0.md", "\n- **v0."), (f"{STUDIO}/STUDYME.md", "releases/tag/mcstudio-v0.6.1"),
    (f"{STUDIO}/Design/ROADMAP_1.0.md", "it goes out without it, as v0.6.1"), (f"{STUDIO}/STUDYME.md", "all 3,160 tests of the repo"),
    (f"{OMNI}/The Kitchen/STAYME.md", "taken to v0.3.0"), (f"{ROBLOX}/Ecosystem Survival/SETUP.md", "Before 1.1.0"),
)
SKIP = re.compile(r"/vendor/|/Design/HISTORY\.md$|/three[.\w]*js$|vanilla_ids\.json$|^tools/versions\.py$")
MINECRAFTS = re.compile(r"1\.(1[4-9]|2\d)(\.|$)|2[5-9]\.")
VERSION = r"\d+\.\d+\.\d+"
ANY_VERSION = re.compile(rf"(?<![\w.])v?({VERSION})(?!\.?\d|-\w)")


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
    for file in files:
        if SKIP.search(file) or not re.search(r"\.(md|html|py|kts?|toml|luau|json|yml)$", file):
            continue
        content = text(file)
        spans = allowed(file, content, places)
        owner = next((name for name, (folder, *_) in PROJECTS.items() if file.startswith(folder + "/")), None)
        for m in ANY_VERSION.finditer(content):
            if any(start <= m.start(1) and m.end(1) <= end for start, end in spans) or MINECRAFTS.match(m[1]):
                continue
            line = content.count("\n", 0, m.start()) + 1
            if file in SHARED or (owner and m[1] == versions[owner] and file.endswith((".md", ".html", ".luau", ".toml"))):
                problems.append(f"{file}:{line}: {m[0]} isn't in tools/versions.py. Is it a place to keep current, or history?")
    folders = {"/".join(file.split("/")[:2]) for file in files if file.count("/") > 1 and " INNOVATIONS/" in file.upper()}
    known = {folder for folder, *_ in PROJECTS.values()} | UNVERSIONED
    return problems + [f"{folder} has no version in tools/versions.py" for folder in sorted(folders - known)]


def count(folders):
    total = 0
    for folder in folders:
        result = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                                cwd=ROOT / folder, capture_output=True, text=True)
        collected = re.search(r"^(\d+) tests? collected", result.stdout, re.MULTILINE)
        if result.returncode or not collected:
            sys.exit(f"The tests in {folder} can't be counted:\n{result.stdout[-1500:]}{result.stderr[-500:]}")
        total += int(collected[1])
    return total


def counts():
    each = {folder: count([folder]) for folder in COUNTS["All"][0]}
    return {suite: sum(each[folder] for folder in folders) for suite, (folders, _) in COUNTS.items()}


def check_counts():
    problems, places = [], [place for _, own in COUNTS.values() for place in own]
    for suite, number in counts().items():
        problems += behind(COUNTS[suite][1], number, f"the number of tests of {suite}")
    for file in tracked():
        if not file.endswith((".md", ".html")) or SKIP.search(file):
            continue
        content = text(file)
        spans = allowed(file, content, places)
        if file.endswith("CALCULATEME.md"):
            spans.append((content.index("# Changelog"), len(content)))
        for m in re.finditer(r"(?<![\w.])(\d{2,}) tests\b", content):
            if not any(start <= m.start(1) and m.end(1) <= end for start, end in spans):
                line = content.count("\n", 0, m.start()) + 1
                problems.append(f"{file}:{line}: \"{m[0]}\" isn't in tools/versions.py")
    return problems


def main(arguments):
    if arguments == ["--counts"]:
        for suite, number in counts().items():
            for place in COUNTS[suite][1]:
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
