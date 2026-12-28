"""Structure data files: pieces as NBT, and the pools, processors, structures and sets around them."""

from __future__ import annotations

from collections.abc import Callable
from zlib import crc32

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.nbt import read_nbt, write_nbt
from mcstudio.codegen.newer import worldgen_files
from mcstudio.model.structure import (
    Jigsaw, PoolEntry, Processor, ProcessorKind, Structure, StructurePiece, parse_state, spot,
)


def structure_files(project, version: McVersion) -> tuple[dict[str, dict], dict[str, bytes]]:
    """Every JSON file and every NBT file of the project's structures, by path under ``data/<mod_id>/``."""
    names = _Names(project)
    files: dict[str, dict] = {}
    for listed in project.processor_lists:
        files[f"worldgen/processor_list/{listed.list_id}.json"] = {"processors": [_processor(p, names) for p in listed.processors]}
    for pool in project.structure_pools:
        files[f"worldgen/template_pool/{pool.pool_id}.json"] = {
            "fallback": names.pool(pool.fallback),
            "elements": [{"element": _element(e, names), "weight": e.weight} for e in pool.entries],
        }
    for structure in project.structures:
        if biomes := structure.biomes or [b.biome_id for b in project.biomes]:
            files[f"worldgen/structure/{structure.structure_id}.json"] = _structure(structure, biomes, names)
            files[f"worldgen/structure_set/{structure.structure_id}.json"] = {
                "structures": [{"structure": f"{project.mod_id}:{structure.structure_id}", "weight": 1}],
                "placement": {
                    "type": "minecraft:random_spread", "spacing": structure.spacing, "separation": structure.separation,
                    "salt": salt(project.mod_id, structure),
                },
            }
    folder = version.data_dir("structures")
    pieces = {f"{folder}/{p.piece_id}.nbt": piece_nbt(p, version, names.block, names.loot, names.pool) for p in project.structure_pieces}
    return worldgen_files(files, version), pieces


def salt(mod_id: str, structure: Structure) -> int:
    """A number of its own for each structure, so that they don't all stand in the same chunks."""
    return crc32(f"{mod_id}:{structure.structure_id}".encode()) & 0x7FFFFFFF


class _Names:
    """Gives the project's own things their full names."""

    def __init__(self, project) -> None:
        self.mod_id = project.mod_id
        self.own = {
            "block": {b.block_id for b in project.blocks}, "biome": {b.biome_id for b in project.biomes},
            "loot": {t.table_id for t in project.loot_tables}, "list": {p.list_id for p in project.processor_lists},
            "pool": {p.pool_id for p in project.structure_pools}, "piece": {p.piece_id for p in project.structure_pieces},
        }

    def _full(self, kind: str, name: str) -> str:
        return f"{self.mod_id}:{name}" if name in self.own[kind] else name

    def block(self, name: str) -> str:
        return self._full("block", name)

    def biome(self, name: str) -> str:
        return self._full("biome", name)

    def loot(self, name: str) -> str:
        return self._full("loot", name)

    def pool(self, name: str) -> str:
        return self._full("pool", name)

    def piece(self, name: str) -> str:
        return self._full("piece", name)

    def processors(self, name: str) -> str:
        return self._full("list", name)


def _processor(processor: Processor, names: _Names) -> dict:
    if processor.kind == ProcessorKind.DECAY:
        return {"processor_type": "minecraft:block_rot", "integrity": 1 - processor.chance}
    return {"processor_type": "minecraft:rule", "rules": [{
        "input_predicate": {
            "predicate_type": "minecraft:random_block_match", "block": names.block(processor.block), "probability": processor.chance,
        },
        "location_predicate": {"predicate_type": "minecraft:always_true"},
        "output_state": block_state(processor.into, names.block),
    }]}


def _element(entry: PoolEntry, names: _Names) -> dict:
    if not entry.piece:
        return {"element_type": "minecraft:empty_pool_element"}
    return {
        "element_type": "minecraft:single_pool_element",
        "location": names.piece(entry.piece),
        "processors": names.processors(entry.processors) if entry.processors else {"processors": []},
        "projection": "terrain_matching" if entry.follow_ground else "rigid",
    }


def _structure(structure: Structure, biomes: list[str], names: _Names) -> dict:
    data = {
        "type": "minecraft:jigsaw",
        # A tag has to stand alone
        "biomes": names.biome(biomes[0]) if len(biomes) == 1 else [names.biome(b) for b in biomes],
        "step": "underground_structures" if structure.underground else "surface_structures",
        "terrain_adaptation": structure.terrain,
        "spawn_overrides": {},
        "start_pool": names.pool(structure.start_pool),
        "size": structure.steps,
        "start_height": {"absolute": structure.height},
        "max_distance_from_center": structure.max_distance,
        "use_expansion_hack": False,
    }
    if not structure.underground:
        data["project_start_to_heightmap"] = "WORLD_SURFACE_WG"
    return data


def block_state(state: str, full_block: Callable[[str], str]) -> dict:
    block, properties = parse_state(state)
    block = full_block(block)
    return {"Name": block if ":" in block else f"minecraft:{block}"} | ({"Properties": properties} if properties else {})


def _plain(name: str) -> str:
    return name


def piece_nbt(
    piece: StructurePiece, version: McVersion, full_block: Callable[[str], str] = _plain, full_loot: Callable[[str], str] = _plain,
    full_pool: Callable[[str], str] = _plain,
) -> bytes:
    """A piece as the file that Minecraft's structure blocks save and load."""
    palette: list[dict] = []
    blocks: list[dict] = []

    def add(position: list[int], state: dict, nbt: dict | None) -> None:
        if state not in palette:
            palette.append(state)
        blocks.append({"state": palette.index(state), "pos": position} | ({"nbt": nbt} if nbt else {}))

    connected = {spot(j.x, j.y, j.z) for j in piece.jigsaws}
    for place, block in piece.blocks.items():
        if place not in connected:
            data = dict(piece.block_data.get(place, {}))
            if isinstance(table := data.get("LootTable"), str):
                data["LootTable"] = full_loot(table)
            add([int(n) for n in place.split()], block_state(block, full_block), data)
    for jigsaw in piece.jigsaws:
        # The names of connectors only have to match each other, and any valid ID will do
        add([jigsaw.x, jigsaw.y, jigsaw.z], {"Name": "minecraft:jigsaw", "Properties": {"orientation": jigsaw.orientation}}, {
            "id": "minecraft:jigsaw", "name": jigsaw.name, "target": jigsaw.target, "pool": full_pool(jigsaw.pool),
            "joint": "rollable" if jigsaw.rollable else "aligned", "final_state": _state_text(jigsaw.turns_into, full_block),
        })
    return write_nbt({
        "size": list(piece.size), "entities": [], "blocks": blocks, "palette": palette, "DataVersion": version.world_version,
    })


def _state_text(state: str, full_block: Callable[[str], str]) -> str:
    data = block_state(state, full_block)
    properties = ",".join(f"{k}={v}" for k, v in data.get("Properties", {}).items())
    return data["Name"] + (f"[{properties}]" if properties else "")


def _state(entry) -> str:
    """A block of a palette, as text. Since 26.1 one without states is only its name, and the words for the rest are other ones."""
    if isinstance(entry, str):
        return entry
    if "" in entry:  # how such a name looks in a list where others have states
        return entry[""]
    states = entry.get("Properties") or entry.get("properties")
    return (entry["Name"] if "Name" in entry else entry["id"]) + (f"[{','.join(f'{k}={v}' for k, v in states.items())}]" if states else "")


def read_piece(piece_id: str, data: bytes) -> StructurePiece:
    """Read a file that one of Minecraft's structure blocks saved. Mobs and paintings in it have no place here."""
    nbt = read_nbt(data)
    if nbt.get("entities"):
        raise ValueError(f"This structure has {len(nbt['entities'])} mobs, paintings or other entities in it, which a piece can't hold. "
                         "Save it again with entities turned off")
    try:
        palette = nbt["palette"] if "palette" in nbt else nbt["palettes"][0]
        states = [_state(entry) for entry in palette]
        piece = StructurePiece(piece_id, *nbt["size"])
        for block in nbt["blocks"]:
            place, state, saved = block["pos"], states[block["state"]], dict(block.get("nbt", {}))
            if state.startswith("minecraft:jigsaw["):
                facing, _, top = parse_state(state)[1]["orientation"].partition("_")
                piece.jigsaws.append(Jigsaw(
                    *place, facing, saved["pool"], saved["name"], saved["target"], saved["final_state"],
                    "north" if top == "up" else top, saved.get("joint", "rollable") == "rollable",
                ))
            elif state != "minecraft:structure_void":
                piece.blocks[spot(*place)] = state
                if saved:
                    piece.block_data[spot(*place)] = saved
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ValueError("This NBT file isn't a structure") from None
    return piece
