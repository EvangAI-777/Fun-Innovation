"""Look at the full test mod's resource pack in Minecraft's own window, without any mod loader.

    python tests/try_window.py [version ...] [--work DIR] [--plain]

It downloads the game from Mojang, makes a small world with things to look at, opens it with the resource pack on and
takes a picture of every scene. The pack's color filter takes all the color away for this, so whatever still has some in
the world never went through the filter. Pictures are in the version's folder. ``--plain`` leaves the filter out, to
compare. On a machine without a screen, put ``xvfb-run -s "-screen 0 1280x720x24"`` in front. It needs ImageMagick,
Java 21, Java 25 for 26.1 and up, and Vulkan for 26.4 (``mesa-vulkan-drivers`` does it without a graphics card), so it isn't part of the normal test run.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_exports import OPTIONS
from full_project import make_full_project
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.entity import is_mob
from mcstudio.export.base import export_project
from mcstudio.model.look import ColorFilter
from mcstudio.png import read_png
from update_vanilla_ids import MANIFEST, download, fetch, get_server, java

VERSIONS = ["1.21.11", "26.4.1"]
SPOT = "0.5 -59 0.5"
# Where to look, and at what time. The things to look at are south
SCENES = {
    "blocks": "time set 6000\ntp @a {spot} 0 8", "items": "time set 6000\ntp @a {spot} 90 0", "sun": "time set 1500\ntp @a {spot} -90 -20",
    "sunset": "time set 12700\ntp @a 0.5 -52 0.5 90 -5", "moon": "time set 18000\ntp @a {spot} 90 -75", "ground": "time set 6000\ntp @a {spot} 180 35",
}
SECONDS = 4  # for each scene


def allowed(library: dict) -> bool:
    verdict = "rules" not in library
    for rule in library.get("rules", []):
        if rule.get("os", {}).get("name", "linux") == "linux":
            verdict = rule["action"] == "allow"
    return verdict


def get_game(version: str, work: Path) -> tuple[dict, list[Path]]:
    """Everything the window needs. Returns what Mojang says about the version, and the jars. Sounds stay away, the check is silent."""
    download(version, work, "client")
    about = work / version / "version.json"
    if not about.exists():
        about.write_bytes(fetch(next(v["url"] for v in json.loads(fetch(MANIFEST))["versions"] if v["id"] == version)))
    meta, assets = json.loads(about.read_text()), work / "assets"
    index = assets / "indexes" / f"{meta['assetIndex']['id']}.json"
    files = {work / "libraries" / a["path"]: a["url"] for lib in meta["libraries"] if allowed(lib) and (a := lib["downloads"].get("artifact"))}
    jars = [*files, work / version / "client.jar"]
    if not index.exists():
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_bytes(fetch(meta["assetIndex"]["url"]))
    for name, thing in json.loads(index.read_text())["objects"].items():
        if not name.endswith(".ogg"):
            files[assets / "objects" / thing["hash"][:2] / thing["hash"]] = f"https://resources.download.minecraft.net/{thing['hash'][:2]}/{thing['hash']}"

    def get(path: Path, url: str) -> None:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(fetch(url))

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(get, files, files.values()))
    return meta, jars


def make_world(version: str, work: Path, project) -> Path:
    """A flat world with something of everything that has colors, made by the server."""
    folder = work / version / "window-server"
    shutil.rmtree(folder, ignore_errors=True)
    mc, data = McVersion(version), folder / "world/datapacks/scenes/data"
    eggs = [f"{project.mod_id}:{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)]
    models = [*eggs, *(f"{project.mod_id}:{i.item_id}" for i in project.items), *(f"{project.mod_id}:{b.block_id}" for b in project.blocks if b.has_block_item)]
    lines = ["forceload add -48 -48 48 48", "weather clear"]
    row = ["gold_block", "quartz_pillar[axis=x]", "quartz_pillar[axis=y]", "bricks", "red_wool", "lime_stained_glass", "water", "slime_block", "sea_lantern", "ice"]
    for i, block in enumerate(row):
        lines += [f"setblock {i * 2 - 9} -60 8 stone", f"setblock {i * 2 - 9} -59 8 {block}"]
    lines += [f"summon {mob} {x} -60 12 {{NoAI:1b,Silent:1b,PersistenceRequired:1b,Rotation:[180f,0f]}}" for x, mob in ((-8, "pig"), (-5, "sheep"), (-2, "slime"), (1, "creeper"), (4, "iron_golem"))]
    lines += ["place feature oak 12 -60 14", "setblock 7 -60 12 campfire", "fill -14 -60 14 -12 -58 14 tinted_glass"]
    for i, model in enumerate(models):  # frames on a wall, each with an item that looks like one of ours
        y, z = -58 + i // 11, i % 11 - 5
        lines += [f"setblock -5 {y} {z} smooth_stone", f'summon glow_item_frame -4 {y} {z} {{Pos:[-4d,{y}d,{z}d],block_pos:[I;-4,{y},{z}],Facing:5b,Item:{{id:"minecraft:paper",count:1,components:{{"minecraft:item_model":"{model}"}}}}}}']
    ticks = [
        "scoreboard objectives add t dummy", "execute if entity @a run scoreboard players add now t 1",
        "execute if score now t matches 1 run gamemode creative @a",
        *(f'execute if score now t matches 2 run item replace entity @a {slot} with {item}' for slot, item in (
            ("weapon.mainhand", "diamond_sword[enchantments={sharpness:1}]"), ("hotbar.1", "red_wool"), ("hotbar.2", f'paper[item_model="{eggs[0]}"]'), ("weapon.offhand", "torch"))),
    ]
    for number, (name, commands) in enumerate(SCENES.items()):
        first = 100 + number * SECONDS * 20
        ticks += [f"execute if score now t matches {first}..{first + SECONDS * 20 - 1} run {c.format(spot=SPOT)}" for c in commands.splitlines()]
        ticks.append(f"execute if score now t matches {first + 50} run say scene: {name}.")
    files = {
        "../pack.mcmeta": json.dumps({"pack": {"description": "scenes", **mc.pack_formats(mc.data_pack_format)}}),
        "scenes/function/load.mcfunction": "\n".join(lines) + "\nsay ready.\n", "scenes/function/tick.mcfunction": "\n".join(ticks) + "\n",
        "minecraft/tags/function/tick.json": json.dumps({"values": ["scenes:tick"]}),
    }
    for path, text in files.items():
        (data / path).parent.mkdir(parents=True, exist_ok=True)
        (data / path).write_text(text)
    (folder / "eula.txt").write_text("eula=true\n")
    (folder / "server.properties").write_text("level-type=minecraft\\:flat\nonline-mode=false\nserver-port=0\nview-distance=6\npause-when-empty-seconds=0\n")
    server = subprocess.Popen([java(version), "-Xmx2G", "-jar", str(get_server(version, work)), "--nogui"], cwd=folder, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        text = ""
        for line in server.stdout:
            text += line
            if "Done (" in line:
                time.sleep(3)  # commands that come with the first tick end in an error
                server.stdin.write("function scenes:load\nsave-all flush\nstop\n")
                server.stdin.flush()
            elif "Saved the game" in line:
                break
        text += server.communicate(timeout=30)[0]
    finally:
        server.kill()
    if "ready." not in text or re.search(r"Failed to load function|unexpected error|invalid position", text):
        sys.exit(f"the world didn't work out:\n{text[-3000:]}")
    return folder / "world"


def colored(picture: Path) -> int:
    """How many dots of the world have a color. The strips with the hotbar and with messages don't count, they keep theirs."""
    width, height, dots = read_png(picture.read_bytes(), 4096)
    inside = range(80 * width * 4, (height - 80) * width * 4, 4)
    return sum(max(dots[i:i + 3]) - min(dots[i:i + 3]) > 8 for i in inside)


def look(version: str, work: Path, plain: bool = False) -> str | None:
    """Open the window, and take a picture of each scene. Returns what went wrong, if anything."""
    project = make_full_project(version)
    project.color_filter = None if plain else ColorFilter(saturation=0.0)
    meta, jars = get_game(version, work)
    game, pictures = work / version / "window", work / version / ("pictures-plain" if plain else "pictures")
    for old in (game, pictures):
        shutil.rmtree(old, ignore_errors=True)
    pictures.mkdir(parents=True)
    shutil.copytree(make_world(version, work, project), game / "saves/scenes")
    export_project(project, "resourcepack", game / "resourcepacks")
    pack = next((game / "resourcepacks").iterdir()).name
    (game / "options.txt").write_text(OPTIONS + f'resourcePacks:["vanilla","file/{pack}"]\nincompatibleResourcePacks:[]\nmaxFps:30\nchatVisibility:2\n')
    natives = tempfile.mkdtemp()
    words = [str(java(version)), "-Xmx3G", "-Drenderpearl.vulkan.allowcpudevice=true", f"-Djava.library.path={natives}", f"-Dorg.lwjgl.system.SharedLibraryExtractPath={natives}", "-cp", os.pathsep.join(map(str, jars)), meta["mainClass"],
             "--username", "Tester", "--version", version, "--gameDir", str(game), "--assetsDir", str(work / "assets"), "--assetIndex", meta["assetIndex"]["id"],
             "--uuid", "0" * 32, "--accessToken", "0", "--versionType", "release", "--width", "1280", "--height", "720", "--quickPlaySingleplayer", "scenes"]
    log, seen, problems = work / f"{version}-window.log", set(), []
    with log.open("w") as out:
        window = subprocess.Popen(words, cwd=game, stdout=out, stderr=subprocess.STDOUT)
        until = time.time() + 240
        while time.time() < until and window.poll() is None and len(seen) < len(SCENES):
            time.sleep(0.3)
            text = log.read_text(errors="replace")
            if "Failed to create backend OpenGL" in text:
                problems.append("no window: this machine has neither Vulkan nor OpenGL that Minecraft can use")
                break
            for name in re.findall(r"scene: (\w+)\.", text):
                if name not in seen:
                    seen.add(name)
                    subprocess.run(["import", "-window", "root", str(pictures / f"{name}.png")], check=True)
        window.terminate()
        window.wait(30)
    text = log.read_text(errors="replace")
    if missing := [name for name in SCENES if name not in seen]:
        problems.append(f"never got to see: {', '.join(missing)}")
    if not plain:
        problems += [f"{count} dots in {name}.png have a color, so they never went through the filter"
                     for name in SCENES if name in seen and (count := colored(pictures / f"{name}.png")) > 50]  # the crosshair turns a dot or two
    problems += sorted({line.strip()[:400] for line in text.splitlines() if re.search(r"shader|Missing (model|texture)|Unable to load model|Couldn't (parse|load)", line, re.I) and re.search(r"WARN|ERROR|Exception", line)})[:15]
    print(f"     pictures are in {pictures}")
    return "\n     ".join(problems) or None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("versions", nargs="*", default=VERSIONS)
    parser.add_argument("--work", type=Path, help="Folder to keep the downloads in")
    parser.add_argument("--plain", action="store_true", help="Leave the color filter out")
    args = parser.parse_args()
    work = (args.work or Path(tempfile.mkdtemp())).resolve()
    bad = 0
    for version in args.versions or VERSIONS:
        problem = look(version, work, args.plain)
        bad += bool(problem)
        print(f"FAIL window {version}  {problem}" if problem else f"ok   window {version}", flush=True)
    return min(bad, 1)


if __name__ == "__main__":
    sys.exit(main())
