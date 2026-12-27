"""Export the full test mod and build it with Gradle, on the real loaders.

    python tests/mcstudio/build_exports.py [loader-version ...] [--out DIR]

With no names it builds every loader and Minecraft version the exporters support. It needs Gradle 8.14+,
Java 17 and 21, and downloads Minecraft, so it isn't part of the normal test run.
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from full_project import make_full_project
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.export.java_mod import JavaModExporter

TARGETS = [
    f"{name}-{version}"
    for name, exporter in sorted(EXPORTERS.items()) if issubclass(exporter, JavaModExporter)
    for version in exporter.versions
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="*", default=TARGETS, help=f"any of: {', '.join(TARGETS)}")
    parser.add_argument("--out", type=Path, help="where to put the projects (default: a temporary folder)")
    args = parser.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="mcstudio-builds-"))

    failed = []
    for target in args.targets:
        loader, version = target.split("-")
        root = export_project(make_full_project(version), loader, out / version)
        log = out / f"{target}.log"
        with log.open("w") as f:
            code = subprocess.run(
                ["gradle", "--no-daemon", "--console=plain", "build"], cwd=root, stdout=f, stderr=subprocess.STDOUT,
            ).returncode
        jars = [j for j in (root / "build" / "libs").glob("*.jar") if "sources" not in j.name]
        ok = code == 0 and len(jars) == 1
        print(f"{'ok  ' if ok else 'FAIL'} {target}  ({jars[0].name if ok else log})", flush=True)
        if not ok:
            failed.append(target)
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
