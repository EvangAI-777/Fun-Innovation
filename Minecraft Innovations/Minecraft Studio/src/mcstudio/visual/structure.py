"""The structure editor: build pieces block by block, connect them with jigsaws, and see what comes out.

::

    editor = StructureEditor(session)
    editor.create("ruby_tower", 7, 9, 7)                 # one piece, in a pool, in a structure
    editor.fill("ruby_tower", (0, 0, 0), (6, 8, 6), "stone_bricks", hollow=True)
    editor.join("ruby_tower", (3, 1, 0, "north"), "corridor", (1, 1, 6, "south"))
    built = editor.preview("ruby_tower", seed=42)        # the pieces and blocks that this seed gets
    built.layer(66)

Pieces are the files that structure blocks make, so one built in the game can come in, and any piece can go out.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import fields

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.structure import _Names, piece_nbt, read_piece
from mcstudio.model.structure import (
    OPPOSITE, Jigsaw, PoolEntry, Processor, ProcessorList, Structure, StructurePiece, StructurePool, parse_state, spot,
)
from mcstudio.validate import Problem

from .assembly import Assembler, PlacedPiece, Place, turn_state
from .session import EditSession
from .terrain import TerrainPreview

_KINDS = ("structure", "structure piece", "structure pool", "processor list")


class StructureEditor:
    """The structures of one project."""

    def __init__(self, session: EditSession) -> None:
        self.session = session

    def _find(self, kind: str, thing_id: str):
        found = getattr(self.session.project, f"get_{kind.replace(' ', '_')}")(thing_id)
        if found is None:
            raise ValueError(f"The project has no {kind} {thing_id!r}")
        return found

    def structure(self, structure_id: str) -> Structure:
        return self._find("structure", structure_id)

    def piece(self, piece_id: str) -> StructurePiece:
        return self._find("structure piece", piece_id)

    def pool(self, pool_id: str) -> StructurePool:
        return self._find("structure pool", pool_id)

    def problems(self) -> list[Problem]:
        return [p for p in self.session.problems() if p.where.startswith(tuple(f"{kind} " for kind in _KINDS))]

    # --- Structures ---

    def create(self, structure_id: str, width: int = 5, height: int = 5, depth: int = 5, **settings) -> Structure:
        """Start a structure with one empty piece, in a pool of its own. All three get the same ID."""
        structure = Structure(structure_id, structure_id, **settings)
        with self.session.change(f"Add structure {structure_id}") as project:
            project.add_structure_piece(_sized(structure_id, width, height, depth))
            project.add_structure_pool(StructurePool(structure_id, [PoolEntry(structure_id)]))
            project.add_structure(structure)
        return self.structure(structure_id)

    def set_structure(self, structure_id: str, drag: str | None = None, **values) -> None:
        """Change where and how often it is built: biomes, steps, spacing, separation, height and so on."""
        structure = self.structure(structure_id)
        known = {f.name for f in fields(Structure)} - {"structure_id"}
        if extra := set(values) - known:
            raise ValueError(f"A structure has no {sorted(extra)[0]!r}. It has: {', '.join(sorted(known))}")
        Structure.from_dict(structure.to_dict() | values)  # checks the values
        with self.session.change(f"Change {structure_id}", drag and f"structure {structure_id} {drag}"):
            for name, value in values.items():
                setattr(structure, name, value)

    def remove_structure(self, structure_id: str) -> None:
        """Its pieces and pools stay, since others may use them."""
        structure = self.structure(structure_id)
        with self.session.change(f"Remove structure {structure_id}") as project:
            project.structures.remove(structure)

    # --- Pieces ---

    def create_piece(self, piece_id: str, width: int = 5, height: int = 5, depth: int = 5) -> StructurePiece:
        with self.session.change(f"Add piece {piece_id}") as project:
            project.add_structure_piece(_sized(piece_id, width, height, depth))
        return self.piece(piece_id)

    def copy_piece(self, piece_id: str, new_id: str) -> StructurePiece:
        copy = StructurePiece.from_dict(deepcopy(self.piece(piece_id).to_dict()) | {"piece_id": new_id})
        with self.session.change(f"Copy {piece_id}") as project:
            project.add_structure_piece(copy)
        return self.piece(new_id)

    def remove_piece(self, piece_id: str) -> None:
        """Take a piece away, also out of every pool."""
        piece = self.piece(piece_id)
        with self.session.change(f"Remove piece {piece_id}") as project:
            project.structure_pieces.remove(piece)
            for pool in project.structure_pools:
                pool.entries = [e for e in pool.entries if self._own(e.piece) != piece.piece_id]

    def import_piece(self, piece_id: str, data: bytes) -> StructurePiece:
        """Bring in a file that one of Minecraft's structure blocks saved."""
        piece = read_piece(piece_id, data)
        with self.session.change(f"Import {piece_id}") as project:
            project.add_structure_piece(piece)
        return self.piece(piece_id)

    def export_piece(self, piece_id: str) -> bytes:
        """A piece as a file that a structure block can load."""
        project = self.session.project
        names = _Names(project)
        return piece_nbt(self.piece(piece_id), McVersion(project.mc_version), names.block, names.loot, names.pool)

    def set_block(self, piece_id: str, x: int, y: int, z: int, block: str | None, drag: str | None = None) -> None:
        """Put a block there. With None the place is left to the world. Give ``drag`` a name while painting."""
        self.fill(piece_id, (x, y, z), (x, y, z), block, drag=drag)

    def fill(self, piece_id: str, start: Place, end: Place, block: str | None, hollow: bool = False, drag: str | None = None) -> None:
        """Fill a box. A hollow one gets air inside."""
        piece = self.piece(piece_id)
        low, high = tuple(map(min, zip(start, end))), tuple(map(max, zip(start, end)))
        for corner in (low, high):
            _inside(piece, corner)
        if block is not None:
            parse_state(block)
        with self.session.change(f"Build in {piece_id}", drag and f"piece {piece_id} {drag}"):
            for x in range(low[0], high[0] + 1):
                for y in range(low[1], high[1] + 1):
                    for z in range(low[2], high[2] + 1):
                        middle = all(a < p < b for a, p, b in zip(low, (x, y, z), high))
                        _put(piece, (x, y, z), "minecraft:air" if hollow and middle else block)

    def set_loot(self, piece_id: str, x: int, y: int, z: int, table: str) -> None:
        """Choose the loot table of a chest, barrel or the like."""
        self.set_data(piece_id, x, y, z, LootTable=table)

    def set_data(self, piece_id: str, x: int, y: int, z: int, **data) -> None:
        """Change what is saved in a block. None takes a value out."""
        piece, place = self.piece(piece_id), spot(x, y, z)
        if place not in piece.blocks:
            raise ValueError(f"There is no block at {place} in {piece_id!r}")
        with self.session.change(f"Change a block in {piece_id}"):
            saved = piece.block_data.get(place, {}) | data
            piece.block_data[place] = {name: value for name, value in saved.items() if value is not None}
            if not piece.block_data[place]:
                del piece.block_data[place]

    def turn_piece(self, piece_id: str, turns: int = 1) -> None:
        """Turn a whole piece clockwise, with its stairs and jigsaws."""
        piece = self.piece(piece_id)
        with self.session.change(f"Turn {piece_id}"):
            for _ in range(turns % 4):
                far = piece.depth - 1
                piece.blocks = {_turned(place, far): turn_state(state, 1) for place, state in piece.blocks.items()}
                piece.block_data = {_turned(place, far): data for place, data in piece.block_data.items()}
                for jigsaw in piece.jigsaws:
                    jigsaw.x, jigsaw.z = far - jigsaw.z, jigsaw.x
                    jigsaw.facing, jigsaw.top = _clockwise(jigsaw.facing), _clockwise(jigsaw.top)
                    jigsaw.turns_into = turn_state(jigsaw.turns_into, 1)
                piece.width, piece.depth = piece.depth, piece.width

    def resize_piece(self, piece_id: str, width: int, height: int, depth: int) -> None:
        """Change the size. What no longer fits is cut off."""
        piece = self.piece(piece_id)
        _sized(piece_id, width, height, depth)
        with self.session.change(f"Resize {piece_id}"):
            piece.width, piece.height, piece.depth = width, height, depth
            for places in (piece.blocks, piece.block_data):
                for place in [p for p in places if not piece.contains(*map(int, p.split()))]:
                    del places[place]
            piece.jigsaws = [j for j in piece.jigsaws if piece.contains(j.x, j.y, j.z)]

    def layer(self, piece_id: str, y: int) -> list[list[str | None]]:
        """One floor of a piece, row by row from north to south. None is a place that is left to the world."""
        piece = self.piece(piece_id)
        _inside(piece, (0, y, 0))
        jigsaws = {spot(j.x, j.y, j.z) for j in piece.jigsaws}
        return [
            ["minecraft:jigsaw" if spot(x, y, z) in jigsaws else piece.blocks.get(spot(x, y, z)) for x in range(piece.width)]
            for z in range(piece.depth)
        ]

    # --- Jigsaws ---

    def add_jigsaw(self, piece_id: str, x: int, y: int, z: int, facing: str, **values) -> Jigsaw:
        """Put a connector in a piece, in place of the block there."""
        piece, jigsaw = self.piece(piece_id), Jigsaw(x, y, z, facing, **values)
        _inside(piece, (x, y, z))
        with self.session.change(f"Add a jigsaw to {piece_id}"):
            _put(piece, (x, y, z), None)
            piece.jigsaws.append(jigsaw)
        return jigsaw

    def remove_jigsaw(self, piece_id: str, x: int, y: int, z: int) -> None:
        piece = self.piece(piece_id)
        if not any((j.x, j.y, j.z) == (x, y, z) for j in piece.jigsaws):
            raise ValueError(f"There is no jigsaw at {spot(x, y, z)} in {piece_id!r}")
        with self.session.change(f"Remove a jigsaw from {piece_id}"):
            _put(piece, (x, y, z), None)

    def join(
        self, piece_id: str, here: tuple[int, int, int, str], other_id: str, there: tuple[int, int, int, str], pool: str | None = None,
    ) -> None:
        """Make another piece attach to this one. Each spot is x, y, z and the way it faces.

        The other piece goes in ``pool``, or in a new one named after it. Its jigsaw is the way in, and leads nowhere else.
        """
        piece, other, pool = self.piece(piece_id), self.piece(other_id), pool or other_id
        for side in (here[3], there[3]):
            Jigsaw(0, 0, 0, side)
        if (here[3] in ("up", "down") or there[3] in ("up", "down")) and here[3] != OPPOSITE[there[3]]:
            raise ValueError(f"A jigsaw facing {here[3]} can't meet one facing {there[3]}, since pieces only turn sideways")
        _inside(piece, here[:3])
        _inside(other, there[:3])
        name = f"{self.session.project.mod_id}:{pool}"
        with self.session.change(f"Join {other_id} to {piece_id}") as project:
            for target, place in ((piece, here), (other, there)):
                _put(target, place[:3], None)
            piece.jigsaws.append(Jigsaw(*here, pool=pool, target=name))
            other.jigsaws.append(Jigsaw(*there, name=name))
            into = project.get_structure_pool(pool) or project.add_structure_pool(StructurePool(pool))
            if not any(self._own(e.piece) == self._own(other_id) for e in into.entries):
                into.entries.append(PoolEntry(other_id))

    # --- Pools and processors ---

    def _own(self, name: str) -> str:
        """``tower`` and ``my_mod:tower`` are the same piece."""
        return name.removeprefix(f"{self.session.project.mod_id}:")

    def create_pool(self, pool_id: str, *pieces: str, fallback: str = "minecraft:empty") -> StructurePool:
        with self.session.change(f"Add pool {pool_id}") as project:
            project.add_structure_pool(StructurePool(pool_id, [PoolEntry(p) for p in pieces], fallback))
        return self.pool(pool_id)

    def set_entry(self, pool_id: str, piece: str, drag: str | None = None, **values) -> None:
        """Change a piece's weight, processors or follow_ground in a pool, or add it. An empty piece means nothing."""
        pool = self.pool(pool_id)
        known = {"weight", "processors", "follow_ground"}
        if extra := set(values) - known:
            raise ValueError(f"A pool entry has no {sorted(extra)[0]!r}. It has: {', '.join(sorted(known))}")
        with self.session.change(f"Change {pool_id}", drag and f"pool {pool_id} {piece} {drag}"):
            entry = next((e for e in pool.entries if self._own(e.piece) == self._own(piece)), None)
            if entry is None:
                pool.entries.append(entry := PoolEntry(piece))
            for name, value in values.items():
                setattr(entry, name, value)

    def remove_entry(self, pool_id: str, piece: str) -> None:
        pool = self.pool(pool_id)
        if not any(self._own(e.piece) == self._own(piece) for e in pool.entries):
            raise ValueError(f"The pool {pool_id!r} has no piece {piece!r}")
        with self.session.change(f"Remove {piece or 'nothing'} from {pool_id}"):
            pool.entries = [e for e in pool.entries if self._own(e.piece) != self._own(piece)]

    def chances(self, pool_id: str) -> dict[str, float]:
        """How likely each piece is to be tried first, from 0 to 1."""
        entries = self.pool(pool_id).entries
        total = sum(e.weight for e in entries) or 1
        chances: dict[str, float] = {}
        for entry in entries:
            chances[entry.piece] = chances.get(entry.piece, 0.0) + entry.weight / total
        return chances

    def set_processors(self, list_id: str, *processors: Processor) -> ProcessorList:
        """Make a list of processors, or replace what is in it."""
        with self.session.change(f"Set processors {list_id}") as project:
            found = project.get_processor_list(list_id) or project.add_processor_list(ProcessorList(list_id))
            found.processors = list(processors)
        return found

    # --- Preview ---

    def _assembler(self, seed: int, ground: int) -> Assembler:
        project = self.session.project
        if project.terrain is None:
            return Assembler(project, seed, lambda x, z: ground)
        land = TerrainPreview(project.terrain, project.mod_id, seed)
        return Assembler(project, seed, lambda x, z: len(land.column(x, z).rstrip()) - 64)

    def preview(self, structure_id: str, seed: int = 0, chunk: tuple[int, int] | None = None, ground: int = 64) -> BuiltStructure:
        """What a world with this seed gets. Without a chunk, it is the one nearest to 0 0 on the south-east side.

        It stands on the project's own terrain, or on flat land at the height ``ground`` when there is none.
        """
        structure, assembler = self.structure(structure_id), self._assembler(seed, ground)
        chunk = chunk or assembler.chunk_in(structure, 0, 0)
        pieces = assembler.build(structure, *chunk)
        return BuiltStructure(chunk, pieces, assembler.blocks(pieces))

    def locate(self, structure_id: str, seed: int = 0, squares: int = 1) -> list[tuple[int, int]]:
        """The chunks around 0 0 where Minecraft tries to build it. It only does so if the biome there is right."""
        structure, assembler = self.structure(structure_id), self._assembler(seed, 64)
        around = range(-squares, squares)
        return [assembler.chunk_in(structure, x, z) for x in around for z in around]


class BuiltStructure:
    """A finished structure: which pieces went where, and every block."""

    def __init__(self, chunk: tuple[int, int], pieces: list[PlacedPiece], blocks: dict[Place, str]) -> None:
        self.chunk, self.pieces, self.blocks = chunk, pieces, blocks

    def layer(self, y: int) -> list[str]:
        """A map of one height, north on top: # is a block, . is cleared air and a space is left as it was."""
        if not self.blocks:
            return []
        xs, zs = {p[0] for p in self.blocks}, {p[2] for p in self.blocks}

        def sign(x: int, z: int) -> str:
            block = self.blocks.get((x, y, z))
            return " " if block is None else "." if block.removeprefix("minecraft:") == "air" else "#"

        return ["".join(sign(x, z) for x in range(min(xs), max(xs) + 1)) for z in range(min(zs), max(zs) + 1)]


def _sized(piece_id: str, width: int, height: int, depth: int) -> StructurePiece:
    if not all(isinstance(n, int) and 1 <= n <= 128 for n in (width, height, depth)):
        raise ValueError("Every side of a piece has to be 1 to 128 blocks")
    return StructurePiece(piece_id, width, height, depth)


def _inside(piece: StructurePiece, place: Place) -> None:
    if not piece.contains(*place):
        raise ValueError(f"{spot(*place)} is outside of {piece.piece_id!r}, which is {' by '.join(map(str, piece.size))}")


def _put(piece: StructurePiece, place: Place, block: str | None) -> None:
    where = spot(*place)
    piece.jigsaws = [j for j in piece.jigsaws if (j.x, j.y, j.z) != tuple(place)]
    if block is None or parse_state(block)[0] != parse_state(piece.blocks.get(where, ""))[0]:
        piece.block_data.pop(where, None)
    if block is None:
        piece.blocks.pop(where, None)
    else:
        piece.blocks[where] = block


def _turned(place: str, far: int) -> str:
    x, y, z = map(int, place.split())
    return spot(far - z, y, x)


def _clockwise(side: str) -> str:
    return {"north": "east", "east": "south", "south": "west", "west": "north"}.get(side, side)
