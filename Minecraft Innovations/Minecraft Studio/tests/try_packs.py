"""Put the full test mod's data pack into Minecraft itself, without any mod loader.

    python tests/try_packs.py [version ...] [--work DIR]

Minecraft can test data packs on its own since 1.21.5, so this is for the versions from there on. It downloads the
server from Mojang, starts its test server with the pack, makes land in the pack's own dimension, builds its village
and rolls its loot. It needs Java 21, and Java 25 for 26.1 and up, so it isn't part of the normal test run.
"""

import argparse
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_exports import REJECTED
from full_project import make_full_project
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.nbt import read_nbt
from mcstudio.export.base import export_project
from update_vanilla_ids import get_server, java

VERSIONS = ["1.21.11", "26.4.1"]


def without_the_mod(root: Path, project) -> None:
    """A data pack can't bring blocks, items or mobs, so Minecraft's own stand in for the mod's."""
    stand_ins = {b.block_id: "minecraft:stone" for b in project.blocks}
    stand_ins |= {i.item_id: "minecraft:stick" for i in project.items} | {e.entity_id: "minecraft:pig" for e in project.entities}
    # Stone in recipes and tags twice is fine. Files keep their names, because those are the pack's own
    names = "|".join(sorted(map(re.escape, stand_ins), key=len, reverse=True))
    for path in (root / "data").rglob("*.json"):
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(rf'"{project.mod_id}:({names})"', lambda m: f'"{stand_ins[m[1]]}"', text), encoding="utf-8")


def add_checks(packs: Path, version: McVersion, project) -> list[str]:
    """A second pack that uses everything in the first. Returns what has to be in the log."""
    mod = project.mod_id
    # The test world has no dimensions but Minecraft's, so its Overworld becomes the pack's
    own = json.loads((packs / f"{mod}-datapack/data/{mod}/dimension/{mod}.json").read_text(encoding="utf-8"))
    commands = {f"loot {t.table_id}": f"loot spawn 0 100 0 loot {mod}:{t.table_id}" for t in project.loot_tables if t.table_type == "chest"}
    commands |= {f"land {x} {z}": f"forceload add {x} {z} {x + 127} {z + 127}" for x in (-128, 0) for z in (-128, 0)}
    commands |= {f"structure {s.structure_id}": f"place structure {mod}:{s.structure_id} 8 100 8" for s in project.structures}
    commands |= {f"biome {b.biome_id}": f"fillbiome 0 64 0 4 68 4 {mod}:{b.biome_id}" for n, b in reversed(list(enumerate(project.biomes)))}
    root, data = packs / "checks", packs / "checks/data/checks"
    lines = ["scoreboard objectives add worked dummy"]
    for number, (name, command) in enumerate(commands.items()):
        lines += [
            f"execute store success score n{number} worked run {command}",
            f"execute if score n{number} worked matches 1 run say worked: {name}.",
        ]
    files = {
        root / "pack.mcmeta": json.dumps({"pack": {"description": "checks", **version.pack_formats(version.data_pack_format)}}),
        **{root / f"data/minecraft/worldgen/world_preset/{name}.json": json.dumps({"dimensions": {
            "minecraft:overworld": own,
            "minecraft:the_nether": {"type": "minecraft:the_nether", "generator": {
                "type": "minecraft:noise", "settings": "minecraft:nether",
                "biome_source": {"type": "minecraft:multi_noise", "preset": "minecraft:nether"},
            }},
            "minecraft:the_end": {"type": "minecraft:the_end", "generator": {
                "type": "minecraft:noise", "settings": "minecraft:end", "biome_source": {"type": "minecraft:the_end"},
            }},
        }}) for name in ("flat", "flat_all_dimensions")},
        data / "function/go.mcfunction": "\n".join(lines) + "\n",
        data / "test_environment/go.json": json.dumps({"type": "minecraft:function", "setup": "checks:go"}),
        data / "test_instance/go.json": json.dumps({
            "type": "minecraft:function", "function": "minecraft:always_pass", "environment": "checks:go",
            "structure": "minecraft:empty", "max_ticks": 100,
        }),
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return [f"worked: {name}." for name in commands]


# What each kind of feature leaves in the world. The village and the loot have their own lines in the log
FROM_FEATURES = [f"minecraft:{name}" for name in (
    "gold_ore", "birch_log", "birch_leaves", "stripped_spruce_log", "poppy", "pumpkin", "moss_block", "lava", "mud", "water",
    "amethyst_block", "amethyst_cluster", "calcite", "smooth_basalt", "bone_block", "clay", "packed_ice", "coarse_dirt", "grass_block",
)]


def _plain(value):
    """``read_nbt`` says what kind of number something is. Here only the number matters."""
    return next(iter(value.values())) if isinstance(value, dict) and len(value) == 1 and next(iter(value)).startswith("$") else value


def read_world(world: Path) -> tuple[Counter, dict[tuple[int, int], int], Counter]:
    """The blocks, the height of the ground in each column, and the biomes in the Overworld that a test left behind."""
    blocks, ground, biomes = Counter(), {}, Counter()
    folder = next(f for f in (world / "dimensions/minecraft/overworld/region", world / "region") if f.exists())
    for name in ("r.-1.-1.mca", "r.-1.0.mca", "r.0.-1.mca", "r.0.0.mca"):
        data = (folder / name).read_bytes()
        for i in range(0, 4096, 4):
            if not (start := int.from_bytes(data[i:i + 3]) * 4096):
                continue
            chunk = read_nbt(gzip.compress(zlib.decompress(data[start + 5:start + 4 + int.from_bytes(data[start:start + 4])]), 1))
            chunk_x, chunk_z = _plain(chunk["xPos"]), _plain(chunk["zPos"])
            if not (-8 <= chunk_x < 8 and -8 <= chunk_z < 8):
                continue
            for section in chunk["sections"]:
                biomes.update(section.get("biomes", {}).get("palette", []))
                if "block_states" not in section:
                    continue
                # A block without states is only its name since 26.1, or a name without a key among others that have some
                palette = [b if isinstance(b, str) else b.get("Name") or b.get("id") or b[""] for b in section["block_states"]["palette"]]
                places = [0] * 4096
                if numbers := _plain(section["block_states"].get("data", [])):
                    bits = max(4, (len(palette) - 1).bit_length())
                    places = [(n >> shift) & ((1 << bits) - 1) for n in numbers for shift in range(0, 64 // bits * bits, bits)][:4096]
                for place, count in Counter(places).items():
                    blocks[palette[place]] += count
                if "minecraft:stone" in palette:
                    stone, bottom = palette.index("minecraft:stone"), _plain(section["Y"]) * 16
                    for at, place in enumerate(places):
                        if place == stone:
                            column = (chunk_x * 16 + at % 16, chunk_z * 16 + at // 16 % 16)
                            ground[column] = max(ground.get(column, -99), bottom + at // 256)
    return blocks, ground, biomes


def try_packs(version: str, work: Path) -> str | None:
    """Returns what went wrong, if anything."""
    folder = work / version
    server = get_server(version, work)
    packs = folder / "packs"
    shutil.rmtree(packs, ignore_errors=True)
    project = make_full_project(version)
    without_the_mod(export_project(project, "datapack", packs), project)
    wanted = add_checks(packs, McVersion(version), project)
    done = subprocess.run(
        [java(version), "-Xmx3G", "-DbundlerMainClass=net.minecraft.gametest.Main", "-jar", server.name,
         "--packs", packs.name, "--universe", "test-world", "--tests", "checks:*"],
        cwd=folder, capture_output=True, text=True, errors="replace",
    )
    log = work / f"{version}-packs.log"
    log.write_text(done.stdout + done.stderr)
    lines = log.read_text().splitlines()
    problems = [line.strip()[:300] for line in lines if REJECTED.search(line) or "/ERROR]" in line or "/FATAL]" in line]
    problems += [f"not in the log: {w}" for w in wanted if not any(w in line for line in lines)]
    if done.returncode:
        problems.append(f"Minecraft ended with {done.returncode}")
    else:
        blocks, ground, biomes = read_world(folder / "test-world/gametestworld")
        problems += [f"no {name} in the world" for name in FROM_FEATURES if not blocks[name]]
        problems += [f"biome {name} is in the world, which isn't ours" for name in biomes if not name.startswith(project.mod_id)]
        if not 60 < (height := sum(ground.values()) / max(1, len(ground))) < 90:
            problems.append(f"the ground is at {height:.0f} on average")
    return "\n     ".join([*list(dict.fromkeys(problems))[:25], f"see {log}"]) if problems else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("versions", nargs="*", default=VERSIONS)
    parser.add_argument("--work", type=Path, help="Folder to keep the downloads in")
    args = parser.parse_args()
    work = (args.work or Path(tempfile.mkdtemp())).resolve()
    with ThreadPoolExecutor(2) as pool:
        problems = dict(zip(args.versions, pool.map(lambda v: try_packs(v, work), args.versions)))
    for version, problem in problems.items():
        print(f"{'FAIL' if problem else 'ok  '} packs {version}  {problem or ''}".rstrip())
    return any(problems.values())


if __name__ == "__main__":
    sys.exit(main())
