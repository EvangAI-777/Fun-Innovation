"""Rebuild mcstudio/vanilla_ids.json, the names the validator checks spelling against.

    python tests/update_vanilla_ids.py [--work DIR]

Downloads each server from Mojang and lets it write its own reports, and each game to see the names of its pictures.
Needs Java 21, Java 25 for 26.1 and up, and a few hundred MB of disk.
"""

import argparse
import json
import os
import subprocess
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mcstudio.codegen.compat import McVersion

VERSIONS = ["1.20.1", "1.20.4", "1.21.3", "1.21.4", "1.21.11", "26.4.1"]
MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
TARGET = Path(__file__).parents[1] / "src/mcstudio/vanilla_ids.json"

REGISTRIES = {
    "item": "item", "block": "block", "entity": "entity_type", "attribute": "attribute", "trigger": "trigger_type",
    "sound": "sound_event", "effect": "mob_effect", "potion": "potion",
}
# Folders under data/minecraft. Before 1.21 the tag folders had an s
FOLDERS = {
    "biome": ["worldgen/biome"], "biome_tag": ["tags/worldgen/biome"],
    "advancement": ["advancement", "advancements"],
    "item_tag": ["tags/item", "tags/items"], "block_tag": ["tags/block", "tags/blocks"],
}
# The names of files in the game itself, under assets/minecraft
ASSETS = {"block_model": ("models/block/", ".json"), "block_texture": ("textures/block/", ".png"), "shader": ("shaders/", "")}


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url) as response:
        return response.read()


def java(version: str) -> str:
    """The Java that this Minecraft runs on. ``JAVA_25_HOME`` or ``JAVA_21_HOME`` says where it is, if not in the usual place."""
    number = 25 if McVersion(version).at_least("26.1") else 21
    homes = [os.environ.get(f"JAVA_{number}_HOME"), *sorted(map(str, Path("/usr/lib/jvm").glob(f"*{number}*")))]
    return next((str(Path(h) / "bin/java") for h in homes if h and (Path(h) / "bin/java").exists()), "java")


def download(version: str, work: Path, name: str) -> Path:
    """The game (``client``) or its server, once."""
    path = work / version / f"{name}.jar"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = next(v["url"] for v in json.loads(fetch(MANIFEST))["versions"] if v["id"] == version)
        path.write_bytes(fetch(json.loads(fetch(meta))["downloads"][name]["url"]))
    return path


def get_server(version: str, work: Path) -> Path:
    return download(version, work, "server")


def generate(version: str, work: Path) -> Path:
    """The ``generated`` folder with a version's reports and data. The game is next to it."""
    folder = work / version
    download(version, work, "client")
    if not (folder / "generated" / "reports" / "registries.json").exists():
        subprocess.run(
            [java(version), "-DbundlerMainClass=net.minecraft.data.Main", "-jar", get_server(version, work).name, "--reports", "--server"],
            cwd=folder, check=True, capture_output=True,
        )
    return folder / "generated"


def read_names(generated: Path) -> dict[str, set[str]]:
    registries = json.loads((generated / "reports" / "registries.json").read_text())
    names = {}
    for kind, registry in REGISTRIES.items():
        entries = registries.get(f"minecraft:{registry}", {}).get("entries", {})
        # Attributes used to be called generic.armor or zombie.spawn_reinforcements
        names[kind] = {e.removeprefix("minecraft:") for e in entries}
        if kind == "attribute":
            names[kind] = {n.split(".")[-1] for n in names[kind]}
    names["command"] = set(json.loads((generated / "reports" / "commands.json").read_text())["children"])
    for kind, folders in FOLDERS.items():
        names[kind] = {
            path.relative_to(root).with_suffix("").as_posix()
            for root in (generated / "data" / "minecraft" / f for f in folders) for path in root.rglob("*.json")
        }
    # oak_log[axis=x,y,z]: every block that has states, with all of them
    names["block_state"] = {
        f"{name.removeprefix('minecraft:')}[{';'.join(f'{key}={chr(44).join(values)}' for key, values in block['properties'].items())}]"
        for name, block in json.loads((generated / "reports" / "blocks.json").read_text()).items() if block.get("properties")
    }
    with zipfile.ZipFile(generated.parent / "client.jar") as game:
        files = game.namelist()
    for kind, (folder, ending) in ASSETS.items():
        start = f"assets/minecraft/{folder}"
        names[kind] = {f.removeprefix(start).removesuffix(ending) for f in files if f.startswith(start) and f.endswith(ending) and f != start and not f.endswith("/")}
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, help="Folder to keep the downloads in")
    work = parser.parse_args().work or Path(tempfile.mkdtemp())
    with ThreadPoolExecutor() as pool:
        found = dict(zip(VERSIONS, pool.map(lambda v: read_names(generate(v, work)), VERSIONS)))

    # Most names are in every version, so group them by the versions that have them
    result: dict = {}
    for kind in [*REGISTRIES, "command", *FOLDERS, "block_state", *ASSETS]:
        groups: dict[str, list[str]] = {}
        for name in sorted(set().union(*(found[v][kind] for v in VERSIONS))):
            groups.setdefault(" ".join(v for v in VERSIONS if name in found[v][kind]), []).append(name)
        result[kind] = {versions: " ".join(names) for versions, names in groups.items()}
    TARGET.write_text(json.dumps(result, indent=1) + "\n")
    print(f"Wrote {TARGET}")


if __name__ == "__main__":
    main()
