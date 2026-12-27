"""Rebuild mcstudio/vanilla_ids.json, the names the validator checks spelling against.

    python tests/mcstudio/update_vanilla_ids.py [--work DIR]

Downloads each server from Mojang and lets it write its own reports. Needs Java 21 and a few hundred MB of disk.
"""

import argparse
import json
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSIONS = ["1.20.1", "1.20.4", "1.21.3", "1.21.4"]
MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
TARGET = Path(__file__).parents[2] / "Minecraft Innovations/Minecraft Studio/src/mcstudio/vanilla_ids.json"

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


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url) as response:
        return response.read()


def generate(version: str, work: Path) -> Path:
    """The ``generated`` folder with a version's reports and data."""
    folder = work / version
    if not (folder / "generated" / "reports" / "registries.json").exists():
        folder.mkdir(parents=True, exist_ok=True)
        meta = next(v["url"] for v in json.loads(fetch(MANIFEST))["versions"] if v["id"] == version)
        (folder / "server.jar").write_bytes(fetch(json.loads(fetch(meta))["downloads"]["server"]["url"]))
        subprocess.run(
            ["java", "-DbundlerMainClass=net.minecraft.data.Main", "-jar", "server.jar", "--reports", "--server"],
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
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, help="Folder to keep the downloads in")
    work = parser.parse_args().work or Path(tempfile.mkdtemp())
    with ThreadPoolExecutor() as pool:
        found = dict(zip(VERSIONS, pool.map(lambda v: read_names(generate(v, work)), VERSIONS)))

    # Most names are in every version, so group them by the versions that have them
    result: dict = {}
    for kind in [*REGISTRIES, "command", *FOLDERS]:
        groups: dict[str, list[str]] = {}
        for name in sorted(set().union(*(found[v][kind] for v in VERSIONS))):
            groups.setdefault(" ".join(v for v in VERSIONS if name in found[v][kind]), []).append(name)
        result[kind] = {versions: " ".join(names) for versions, names in groups.items()}
    TARGET.write_text(json.dumps(result, indent=1) + "\n")
    print(f"Wrote {TARGET}")


if __name__ == "__main__":
    main()
