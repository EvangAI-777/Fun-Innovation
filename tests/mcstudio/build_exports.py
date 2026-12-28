"""Export the full test mod and build it with Gradle, on the real loaders.

    python tests/mcstudio/build_exports.py [loader-version ...] [--out DIR] [--run]

With no names it builds every loader and Minecraft version the exporters support. With --run it then starts
Minecraft's test server with the mod in it and runs ServerChecks.java there. With --look it opens the game itself,
runs ClientChecks.java there and leaves screenshots (on a machine without a screen, put xvfb-run in front). It needs Gradle 8.14+, Java 17
and 21, and downloads Minecraft, so it isn't part of the normal test run.
"""

import argparse
import gzip
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from full_project import make_full_project
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.entity import is_mob
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.export.java_mod import JavaModExporter
from mcstudio.visual import EditSession, StructureEditor, TerrainPreview
from mcstudio.visual.particle import fly

TERRAIN_SEED = 20260

TARGETS = [
    f"{name}-{version}"
    for name, exporter in sorted(EXPORTERS.items()) if issubclass(exporter, JavaModExporter)
    for version in exporter.versions
]


# Log lines that mean the game rejected something, whatever the checks say
REJECTED = re.compile(
    r"Couldn't (?:parse|load)|Parsing error|Failed to (?:parse|load) (?!properties|eula)|Unbound values|Unknown registry key"
    r"|Mixin apply .* failed|Ignoring .*(?:recipe|loot|advancement)|Feature order cycle"
)

# No questions on the first start, no sound, and no pausing when another window is in front
OPTIONS = """onboardAccessibility:false
tutorialStep:none
pauseOnLostFocus:false
soundCategory_master:0.0
renderDistance:4
simulationDistance:5
guiScale:2
"""

# How each loader starts Minecraft's test server
RUNS = {
    "fabric": """
loom.runs { gametest { server(); vmArg '-Dfabric-api.gametest'; runDir 'run' } }
""",
    "neoforge": """
neoForge.runs { gameTestServer { type = 'gameTestServer'; systemProperty 'neoforge.enabledGameTestNamespaces', 'fullmod' } }
""",
    "forge": """
minecraft.runs { gameTestServer {
    workingDirectory project.file('run')
    property 'forge.enabledGameTestNamespaces', 'fullmod'
    mods { fullmod { source sourceSets.main } }
} }
""",
}
RUNS["quilt"] = RUNS["fabric"]
# Architectury has its own Gradle plugin for all of them
SHARED_RUNS = {"fabric": RUNS["fabric"]}
for name in ("forge", "neoforge"):
    # Forge starts its test server in a way of its own; NeoForge starts it like any server
    template = "environment 'gametestserver'; forgeTemplate 'gameTestServer'" if name == "forge" else ""
    SHARED_RUNS[name] = f"""
loom.runs {{ gameTestServer {{
    server(); runDir 'run'; property '{name}.gameTestServer', 'true'; property '{name}.enableGameTest', 'true'
    property '{name}.enabledGameTestNamespaces', 'fullmod'
    {template}
}} }}
"""


# Minecraft only lets the mob's own package ask for these
MOB_SOUNDS = """package com.fullmod.fullmod;

import java.util.List;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.world.damagesource.DamageSource;

public class MobSounds {
    public static List<SoundEvent> of(ShadowBeastEntity mob, DamageSource hurt) {
        return List.of(mob.getAmbientSound(), mob.getHurtSound(hurt), mob.getDeathSound());
    }
}
"""


def empty_structure() -> bytes:
    """A 5x5x5 structure file with nothing in it, for the test to stand in."""
    def name(text: str) -> bytes:
        return struct.pack(">H", len(text)) + text.encode()
    lists = b"".join(b"\x09" + name(n) + b"\x0a" + struct.pack(">i", 0) for n in ("entities", "blocks", "palette"))
    size = b"\x09" + name("size") + b"\x03" + struct.pack(">iiii", 3, 5, 5, 5)
    version = b"\x03" + name("DataVersion") + struct.pack(">i", 3463)
    return gzip.compress(b"\x0a" + name("") + size + lists + version + b"\x00")


def built_structures(project) -> str:
    """What the editor's preview says about the towers of one seed, for the server to compare with its own."""
    editor, lines = StructureEditor(EditSession(project)), []
    for square in ((0, 0), (-1, -1), (3, -7), (-100, 250)):
        chunk = editor.locate("tower", TERRAIN_SEED)[0] if square == (-1, -1) else editor._assembler(TERRAIN_SEED, 0).chunk_in(
            editor.structure("tower"), *square)
        built = editor.preview("tower", TERRAIN_SEED, chunk)
        lines.append(f"chunk {square[0]} {square[1]} {chunk[0]} {chunk[1]}")
        lines += [" ".join(map(str, ("piece", p.piece_id, p.turns, *p.at, *p.box.low, *p.box.high))) for p in built.pieces]
        if square == (0, 0):
            # A path follows the real land, and that depends on the server's own seed, so only its columns are sure
            paths = [p.box for p in built.pieces if p.entry.follow_ground]
            lines += [f"path {x} {z}" for b in paths for x in range(b.low[0], b.high[0] + 1) for z in range(b.low[2], b.high[2] + 1)]
            lines += [
                f"block {x} {y} {z} {state}" for (x, y, z), state in built.blocks.items()
                if not any(b.low[0] <= x <= b.high[0] and b.low[2] <= z <= b.high[2] for b in paths)
            ]
    return "\n".join(lines) + "\n"


def modules(root: Path) -> list[Path]:
    """The folders that become mods: the project itself, or each loader's module of an Architectury one."""
    return [p.parent for p in sorted(root.glob("*/build.gradle")) if p.parent.name != "common"] or [root]


def add_server_checks(root: Path, loader: str, version: str, shared: Path | None = None) -> None:
    """Put ServerChecks.java into an exported project, filled in for its loader and version.

    ``shared`` is the common module when ``root`` is a loader's module in an Architectury project.
    """
    project, mc = make_full_project(version), McVersion(version)
    fabric = loader in ("fabric", "quilt")
    new_forge = loader == "forge" and version != "1.20.1"

    def ids(names) -> str:
        return ", ".join(f'"fullmod:{n}"' for n in names)

    def biome(name: str) -> str:
        registry = f"server.registryAccess().{'lookupOrThrow' if mc.modern else 'registryOrThrow'}(Registries.BIOME)"
        return f"{registry}.{'getValue' if mc.modern else 'get'}(id(\"{name}\"))"

    get = "" if fabric and not shared else ".get()"
    json_config = fabric or shared
    puddler = f"FullmodEntities.PUDDLER{get}"
    old_recipe = "r.getId()" if version == "1.20.1" else "r.id()"
    mock_player = f"helper.makeMockPlayer({'net.minecraft.world.level.GameType.SURVIVAL' if mc.modern else ''})"
    connected_player = "return helper.makeMockServerPlayerInLevel();"
    if version == "1.20.1":
        # The game's own fake player has no channel yet in this version, and Forge needs one
        connected_player = """net.minecraft.server.MinecraftServer server = helper.getLevel().getServer();
        ServerPlayer player = new ServerPlayer(
            server, helper.getLevel(), new com.mojang.authlib.GameProfile(java.util.UUID.randomUUID(), "test"));
        net.minecraft.network.Connection connection =
            new net.minecraft.network.Connection(net.minecraft.network.protocol.PacketFlow.SERVERBOUND);
        new io.netty.channel.embedded.EmbeddedChannel(connection);
        server.getPlayerList().placeNewPlayer(connection, player);
        return player;"""
    land = TerrainPreview(project.terrain, project.mod_id, TERRAIN_SEED)
    fill = {
        "BLOCKS": ids(b.block_id for b in project.blocks),
        "ITEMS": ids([i.item_id for i in project.items] + [b.block_id for b in project.blocks if b.has_block_item]
                     + [f"{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)]),
        "RECIPES": ids(r.recipe_id for r in project.recipes if r.recipe_type() != "brewing"),
        "LOOT": ids([t.table_id for t in project.loot_tables] + ["blocks/magic_ore", "entities/shadow_beast"]),
        "ADVANCEMENTS": ids(a.advancement_id for a in project.advancements),
        "BIOMES": ids(b.biome_id for b in project.biomes),
        "MOBS": ids(e.entity_id for e in project.entities),
        "SOUNDS": ids(s.sound_id for s in project.sounds),
        "POTIONS": ids(p.potion_id for p in project.potions),
        "GET_ITEM": "getValue" if mc.modern else "get",
        "BOTTLE": "PotionContents.createItemStack(item, BuiltInRegistries.POTION.get(id(potion)).orElseThrow())" if mc.modern
        else "PotionUtils.setPotion(new ItemStack(item), BuiltInRegistries.POTION.get(id(potion)))",
        # Forge's own brewing for 1.21.3 and 1.21.4 deletes bottles that no recipe fits, whatever mods there are
        "KEEPS_BOTTLES": "stand.getItem(2).isEmpty()" if loader == "forge" and mc.modern else 'potionOf(stand.getItem(2)).equals("minecraft:water")',
        "POTION_OF": "stack.getOrDefault(DataComponents.POTION_CONTENTS, PotionContents.EMPTY).potion().map(p -> p.getRegisteredName()).orElse(\"none\")"
        if mc.modern else "BuiltInRegistries.POTION.getKey(PotionUtils.getPotion(stack)).toString()",
        "PARTICLES": ids(p.particle_id for p in project.particles),
        "BLOCK_ENTITIES": ids(b.block_id for b in project.blocks if b.block_entity),
        "REGISTRIES": "helper.getLevel().registryAccess()" if mc.modern else "",
        "AND_REGISTRIES": ", helper.getLevel().registryAccess()" if mc.modern else "",
        "CONNECTED_PLAYER": connected_player,
        "PLAYER": f"Player player = {mock_player};",
        "OTHER_PLAYER": f"Player other = {mock_player};",
        "AFTER_DEATH": "false" + (", Entity.RemovalReason.KILLED" if mc.modern else ""),
        "FROM_THE_END": "true" + (", Entity.RemovalReason.CHANGED_DIMENSION" if mc.modern else ""),
        "FEATURES": ids(f.feature_id for f in project.biomes[0].features),
        "PUDDLER": puddler,
        "SPAWN_REASON": ", net.minecraft.world.entity.EntitySpawnReason.COMMAND" if mc.modern else "",
        "CAN_ENCHANT": "level.registryAccess().lookupOrThrow(Registries.ENCHANTMENT)"
                       ".getOrThrow(net.minecraft.world.item.enchantment.Enchantments.EFFICIENCY).value()"
                       ".canEnchant(new ItemStack(FullmodItems.MAGIC_PICKAXE/*GET*/))" if mc.modern else
                       "net.minecraft.world.item.enchantment.Enchantments.BLOCK_EFFICIENCY"
                       ".canEnchant(new ItemStack(FullmodItems.MAGIC_PICKAXE/*GET*/))",
        "WISE_HOE": "new ItemStack(FullmodItems.WISE_HOE/*GET*/).get(net.minecraft.core.component.DataComponents.ENCHANTABLE).value()"
                    if mc.modern else "FullmodItems.WISE_HOE/*GET*/.getEnchantmentValue()",
        "NATURAL": "net.minecraft.world.entity." + ("EntitySpawnReason" if mc.modern else "MobSpawnType") + ".NATURAL",
        "CONFIG_FILE": "fullmod.json" if json_config else "fullmod-common.toml",
        "STATIC": "" if fabric else "static",
        "TEMPLATE": "fullmod:empty" if fabric or new_forge else "empty",
        "STRUCTURE": f"server.registryAccess().{'lookupOrThrow' if mc.modern else 'registryOrThrow'}(Registries.STRUCTURE)",
        "STRUCTURE_SET": f"server.registryAccess().{'lookupOrThrow' if mc.modern else 'registryOrThrow'}(Registries.STRUCTURE_SET)",
        "WHICH": "registry.wrapAsHolder(tower), own.dimension(), " if mc.at_least("1.21.4") else "",
        "SEED": str(TERRAIN_SEED),
        "DENSITIES": ", ".join(f"{{{x}, {y}, {z}, {land.value(x, y, z)!r}}}" for x, y, z in (
            (0, 0, 0), (7, 63, -5), (-133, 80, 250), (1000, 40, 1000), (-29999, -20, 12345), (3, -50, 3), (64, 100, 64), (5000003, 70, -4000001),
        )),
        "COLUMNS": ", ".join(f'{{"{x}", "{z}", "{land.column(x, z)}"}}' for x, z in (
            (0, 0), (5, 3), (-1, -1), (-130, 77), (1001, -2003), (333, 334), (-40000, 90001),
        )),
        "SEND_RECIPE": """net.minecraft.network.RegistryFriendlyByteBuf buffer = new net.minecraft.network.RegistryFriendlyByteBuf(
            Unpooled.buffer(), level.registryAccess());
        net.minecraft.world.item.crafting.Recipe.STREAM_CODEC.encode(buffer, crush);
        CrushingRecipe sent = (CrushingRecipe) net.minecraft.world.item.crafting.Recipe.STREAM_CODEC.decode(buffer);""" if mc.modern else
                       f"""FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());
        new CrushingRecipe.Serializer().toNetwork(buffer, crush);
        CrushingRecipe sent = new CrushingRecipe.Serializer().fromNetwork({'crush.id, ' if version == '1.20.1' else ''}buffer);""",
        "HAS_RECIPE": "server.getRecipeManager().getRecipes().stream().anyMatch(r -> "
                      + ("r.id().location()" if mc.modern else old_recipe) + ".equals(id(recipe)))",
        "LOOT_TABLE": "server.reloadableRegistries().getLootTable(ResourceKey.create(Registries.LOOT_TABLE, id(table)))"
                      if mc.modern else "server.getLootData().getLootTable(id(table))",
        "NBT": "stack." + ("get(net.minecraft.core.component.DataComponents.CUSTOM_DATA)" if mc.modern else "getTag()"),
        "ADVANCEMENT": f"server.getAdvancements().{'getAdvancement' if version == '1.20.1' else 'get'}(id(advancement))",
        "PLAINS": biome("minecraft:plains"),
        "OWN_BIOME": biome("fullmod:crystal_caves"),
        "PUDDLER_PLACEMENT": f"SpawnPlacements.getPlacementType({puddler}) == "
                             + mc.spawn_placement_type("IN_WATER")[0],
    }
    code = Path(__file__).with_name("ServerChecks.java").read_text()
    for key, value in fill.items():
        code = code.replace(f"/*{key}*/", value)
    # The fields of a JSON config are plain values, the others are holders
    code = re.sub(r"(FullmodConfig\.\w+)/\*GET\*/", r"\1" if json_config else r"\1.get()", code)
    code = code.replace("/*GET*/", get)
    imports, annotations = [mc.spawn_placement_type("IN_WATER")[1]] if mc.modern else [], ""
    alchemy = "net.minecraft.world.item.alchemy"
    imports += [f"{alchemy}.PotionContents", "net.minecraft.core.component.DataComponents"] if mc.modern else [f"{alchemy}.PotionUtils"]
    if not fabric:
        package = "net.minecraftforge.gametest" if loader == "forge" else "net.neoforged.neoforge.gametest"
        imports.append(f"{package}.GameTestHolder")
        annotations = '@GameTestHolder("fullmod")'
        if not new_forge:
            imports.append(f"{package}.PrefixGameTestTemplate")
            annotations += "\n@PrefixGameTestTemplate(false)"
    code = code.replace("//IMPORTS", "\n".join(f"import {i};" for i in imports)).replace("//ANNOTATIONS", annotations)
    package = "com.fullmod.fullmod"
    java = "src/main/java/com/fullmod/fullmod"
    ((shared or root) / java / "MobSounds.java").write_text(MOB_SOUNDS)
    if shared:
        # Forge and NeoForge don't let two modules have the same package
        code = code.replace(f"package {package};\n", f"package {package}.{loader};\n\nimport {package}.*;", 1)
        package, java = f"{package}.{loader}", f"{java}/{loader}"
    (root / java / "ServerChecks.java").write_text(code)

    folder = root / "src/main/resources/data/fullmod" / ("structure" if mc.at_least("1.21") else "structures")
    folder.mkdir(parents=True, exist_ok=True)
    (folder.parent / "expected_structures.txt").write_text(built_structures(project))
    (folder / "empty.nbt").write_bytes(empty_structure())
    # The test server ignores a pack's own dimensions, but it does build its world from this preset
    data = root / "src/main/resources/data"
    preset = data / "minecraft/worldgen/world_preset/flat.json"
    preset.parent.mkdir(parents=True, exist_ok=True)
    preset.write_text(json.dumps({"dimensions": {
        "minecraft:overworld": {"type": "minecraft:overworld", "generator": {"type": "minecraft:flat", "settings": {
            "biome": "minecraft:plains", "layers": [{"block": "minecraft:bedrock", "height": 1}],
        }}},
        "fullmod:fullmod": json.loads(((shared or root) / "src/main/resources/data/fullmod/dimension/fullmod.json").read_text()),
    }}))
    if fabric:
        path = root / f"src/main/resources/{loader}.mod.json"
        data = json.loads(path.read_text())
        (data.get("quilt_loader") or data)["entrypoints"]["fabric-gametest"] = [f"{package}.ServerChecks"]
        path.write_text(json.dumps(data))
    with (root / "build.gradle").open("a") as f:
        f.write((SHARED_RUNS if shared else RUNS)[loader])


def gradle(root: Path, log: Path, task: str) -> int:
    with log.open("w") as f:
        return subprocess.run(
            ["gradle", "--no-daemon", "--console=plain", task], cwd=root, stdout=f, stderr=subprocess.STDOUT,
        ).returncode


def build(target: str, out: Path) -> str | None:
    """Build one export. Returns what went wrong, if anything."""
    loader, version = target.split("-")
    root = export_project(make_full_project(version), loader, out / version)
    log = out / f"{target}.log"
    code = gradle(root, log, "build")
    if code:
        return f"build failed, see {log}"
    for module in modules(root):
        jars = [j for j in (module / "build" / "libs").glob("*.jar") if not re.search("sources|dev", j.name)]
        if len(jars) != 1:
            return f"{module} has {len(jars)} finished jars instead of one"
        names = zipfile.ZipFile(jars[0]).namelist()
        for wanted in ("com/fullmod/fullmod/Fullmod.class", "assets/fullmod/lang/en_us.json"):
            if wanted not in names:
                return f"{jars[0]} doesn't have {wanted}"
    return None


def run(target: str, out: Path) -> str | None:
    """Start the test server with one export. Returns what went wrong, if anything."""
    loader, version = target.split("-")
    # Start from fresh sources and a fresh world when an earlier run left some behind
    for module in ("", "common", "fabric", "forge", "neoforge"):
        for old in ("src", "run"):
            shutil.rmtree(out / "run" / version / f"fullmod-{loader}" / module / old, ignore_errors=True)
    root = export_project(make_full_project(version), loader, out / "run" / version)
    if loader == "architectury":
        problems = []
        for module in modules(root):
            name = module.name
            add_server_checks(module, name, version, root / "common")
            problem = serve(root, out / f"{target}-{name}-run.log", name, f":{name}:")
            problems += [f"{name}: {problem}"] if problem else []
        return "\n     ".join(problems) or None
    add_server_checks(root, loader, version)
    return serve(root, out / f"{target}-run.log", loader)


def serve(root: Path, log: Path, loader: str, prefix: str = "") -> str | None:
    """Start the test server of a project that has the checks in it."""
    gradle(root, log, prefix + ("runGametest" if loader in ("fabric", "quilt") else "runGameTestServer"))
    text = log.read_text(errors="replace")
    if rejected := sorted({line.strip()[:300] for line in text.splitlines() if REJECTED.search(line) and "/DEBUG]" not in line}):
        return "\n     ".join(["the game rejected:", *rejected[:12]])
    return None if "SERVER CHECKS PASSED" in text else f"checks failed, see {log}"


def look(target: str, out: Path) -> str | None:
    """Play one export in the real game window. Returns what went wrong, if anything."""
    loader, version = target.split("-")
    project, mc = make_full_project(version), McVersion(version)
    root = out / "client" / version / f"fullmod-{loader}"
    for old in ("src", "run"):
        for folder in (root / old, *root.glob(f"*/{old}")):
            shutil.rmtree(folder, ignore_errors=True)
    export_project(project, loader, out / "client" / version)

    java = (root / "common" if loader == "architectury" else root) / "src/main/java/com/fullmod/fullmod"
    registry = "lookupOrThrow" if mc.modern else "registryOrThrow"
    spark = project.particles[0]
    fill = {
        "MOBS": ", ".join(f'"fullmod:{e.entity_id}"' for e in [e for e in project.entities if is_mob(e)][:10]),
        "BLOCKS": ", ".join(f'"fullmod:{b.block_id}"' for b in project.blocks[:10]),
        "FLIGHT": ", ".join(map(str, fly(spark, (0.5, 130, 0.5), (0.1, 0.3, 0), 20))),
        "LANDING": ", ".join(map(str, fly(spark, (0.5, 131.5, 0.5), (0.02, 0.1, 0), 60, ground=130))),
        "BURSTS": " ".join(f"FullmodParticles.{p.spawn_method}(level, {i * 3 - 6}, 102, 4);" for i, p in enumerate(project.particles)),
        "PARTICLE_COUNT": str(sum(p.count for p in project.particles)),
        "GAME_RULES": "WorldDataConfiguration.DEFAULT.enabledFeatures()" if mc.modern else "",
        "FLAT_WORLD": f"{registry}(Registries.WORLD_PRESET).{'getOrThrow' if mc.modern else 'getHolderOrThrow'}(WorldPresets.FLAT)",
        "LAST_SCREEN": "" if version == "1.20.1" else ", client.screen",
    }
    for name in ("ClientChecks.java", "GameWindow.java"):
        code = Path(__file__).with_name(name).read_text()
        for key, value in fill.items():
            code = code.replace(f"/*{key}*/", value)
        (java / name).write_text(code)
    main_class = java / "Fullmod.java"
    code, found = re.subn(r"( +)(LOGGER\.info\(\"Initializing.*\n)", r"\1\2\1ClientChecks.start();\n", main_class.read_text())
    assert found == 1, "the mod's class doesn't start the way it used to"
    main_class.write_text(code)

    problems = []
    for module in modules(root):
        (module / "run").mkdir(exist_ok=True)
        (module / "run/options.txt").write_text(OPTIONS)
        name = module.name if module != root else ""
        log = out / f"{target}{'-' * bool(name)}{name}-client.log"
        gradle(root, log, f":{name}:runClient" if name else "runClient")
        text = log.read_text(errors="replace")
        rejected = sorted({line.strip()[:300] for line in text.splitlines() if REJECTED.search(line) and "/DEBUG]" not in line})
        if rejected:
            problems.append("\n     ".join(["the game rejected:", *rejected[:12]]))
        if "CLIENT CHECKS PASSED" not in text:
            problems.append(f"checks failed, see {log}")
        print(f"     pictures are in {module / 'run/screenshots'}")
    return "\n     ".join(problems) or None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="*", default=TARGETS, help=f"any of: {', '.join(TARGETS)}")
    parser.add_argument("--out", type=Path, help="where to put the projects (default: a temporary folder)")
    parser.add_argument("--run", action="store_true", help="also run the server checks")
    parser.add_argument("--look", action="store_true", help="only play in the game window (needs a display)")
    args = parser.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="mcstudio-builds-"))

    failed = False
    for target in args.targets:
        for step in (look,) if args.look else (build, run) if args.run else (build,):
            problem = step(target, out)
            print(f"{'FAIL' if problem else 'ok  '} {step.__name__:5} {target}  {problem or ''}".rstrip(), flush=True)
            failed |= bool(problem)
    return failed


if __name__ == "__main__":
    sys.exit(main())
