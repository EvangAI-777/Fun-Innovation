"""The density function graph: shapes the land of the mod's own dimension.

::

    editor = TerrainEditor(session)
    editor.start("hills")
    editor.set("height", drag="scale", from_value=1.5)
    editor.cross_section(0, 128, seed=42)      # what a player with that seed would find there

Everything it does is a step to undo. The preview works out Minecraft's own noise, so it isn't an artist's impression:
the tests compare it with what a real server generates, block for block.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import fields

from mcstudio.model.terrain import DensityNode, Noise, NodeKind, Terrain
from mcstudio.validate import Problem, vanilla_noises

from .noise import GameNoise
from .session import EditSession

LOWEST, HIGHEST = -64, 319
_CELL, _CELL_HEIGHT = 4, 8  # the game works out the corners of boxes this big, and fills in what's between

K = NodeKind
PRESETS = {
    "hills": Terrain([
        DensityNode("height", K.Y_GRADIENT, settings={"from_y": 8, "to_y": 144, "from_value": 1.0, "to_value": -1.0}),
        DensityNode("bumps", K.NOISE, settings={"noise": "minecraft:surface", "xz_scale": 0.5, "y_scale": 0.0}),
        DensityNode("bumps_once", K.FLAT_CACHE, {"input": "bumps"}),
        DensityNode("strength", K.MULTIPLY, {"a": "bumps_once", "b": 0.5}),
        DensityNode("land", K.ADD, {"a": "height", "b": "strength"}),
    ], "land"),
    "islands": Terrain([
        DensityNode("lumps", K.NOISE, settings={"noise": "lump", "xz_scale": 1.0, "y_scale": 1.5}),
        DensityNode("fade_down", K.Y_GRADIENT, settings={"from_y": 40, "to_y": 90, "from_value": -1.0, "to_value": 0.0}),
        DensityNode("fade_up", K.Y_GRADIENT, settings={"from_y": 110, "to_y": 160, "from_value": 0.0, "to_value": -1.0}),
        DensityNode("fade", K.ADD, {"a": "fade_down", "b": "fade_up"}),
        DensityNode("faded", K.ADD, {"a": "lumps", "b": "fade"}),
        DensityNode("land", K.ADD, {"a": "faded", "b": -0.15}),
    ], "land", [Noise("lump", -6, [1.0, 0.5])], sea_level=-64, fluid="minecraft:air"),
    "caves": Terrain([
        DensityNode("height", K.Y_GRADIENT, settings={"from_y": 40, "to_y": 110, "from_value": 1.0, "to_value": -1.0}),
        DensityNode("holes", K.NOISE, settings={"noise": "hole", "xz_scale": 1.0, "y_scale": 2.0}),
        DensityNode("tunnels", K.ABS, {"input": "holes"}),
        DensityNode("walls", K.ADD, {"a": "tunnels", "b": -0.08}),
        DensityNode("land", K.MIN, {"a": "height", "b": "walls"}),
    ], "land", [Noise("hole", -6, [1.0])], sea_level=20),
}


class TerrainEditor:
    """The terrain of one project. Without one, the mod's dimension has the land of the Overworld."""

    def __init__(self, session: EditSession) -> None:
        self.session = session

    @property
    def terrain(self) -> Terrain:
        terrain = self.session.project.terrain
        if terrain is None:
            raise ValueError("The project has no terrain yet. Use start()")
        return terrain

    def start(self, preset: str = "hills") -> Terrain:
        """Begin from a ready-made graph, in place of what is there."""
        if preset not in PRESETS:
            raise ValueError(f"Unknown terrain: {preset!r}. Available: {', '.join(PRESETS)}")
        with self.session.change(f"Start with {preset}") as project:
            project.terrain = Terrain.from_dict(deepcopy(PRESETS[preset].to_dict()))
        return self.terrain

    def clear(self) -> None:
        """Go back to the land of the Overworld."""
        with self.session.change("Remove the terrain") as project:
            project.terrain = None

    # --- The graph ---

    def node(self, node_id: str) -> DensityNode:
        node = self.terrain.get_node(node_id)
        if node is None:
            raise ValueError(f"The terrain has no node {node_id!r}")
        return node

    def add(self, kind: NodeKind | str, node_id: str | None = None, **settings) -> DensityNode:
        """Put a new node in the graph, with nothing connected to it."""
        kind, terrain = NodeKind(kind), self.terrain
        if node_id is None:
            names = [kind.value, *(f"{kind.value}_{n}" for n in range(2, len(terrain.nodes) + 3))]
            node_id = next(n for n in names if terrain.get_node(n) is None)
        elif terrain.get_node(node_id):
            raise ValueError(f"The terrain already has a node {node_id!r}")
        node = DensityNode(node_id, kind, {}, deepcopy(settings))
        with self.session.change(f"Add {node_id}"):
            terrain.nodes.append(node)
        return node

    def remove(self, node_id: str) -> None:
        """Take a node out. What it was connected to gets 0 instead."""
        node, terrain = self.node(node_id), self.terrain
        with self.session.change(f"Remove {node_id}"):
            terrain.nodes.remove(node)
            self._replace(node_id, 0.0)

    def rename(self, node_id: str, new_id: str) -> None:
        node, terrain = self.node(node_id), self.terrain
        if new_id != node_id and terrain.get_node(new_id):
            raise ValueError(f"The terrain already has a node {new_id!r}")
        DensityNode(new_id, node.kind)  # checks the name
        with self.session.change(f"Rename {node_id}"):
            node.node_id = new_id
            self._replace(node_id, new_id)

    def connect(self, source: str | float | int, target: str, name: str = "input") -> None:
        """Connect a node, or a plain number, to an input of another node."""
        node = self.node(target)
        if name not in node.kind.inputs:
            raise ValueError(f"A {node.kind.value} node has no input {name!r}. It has: {', '.join(node.kind.inputs) or 'none'}")
        if isinstance(source, str) and target in self.terrain.used_by(self.node(source).node_id):
            raise ValueError(f"{source!r} already needs {target!r}, so connecting them would go round in a circle")
        with self.session.change(f"Connect {source} to {target}"):
            node.inputs[name] = source

    def disconnect(self, target: str, name: str = "input") -> None:
        self.connect(0.0, target, name)

    def set(self, node_id: str, drag: str | None = None, **settings) -> None:
        """Change settings of a node. Give ``drag`` a name while a slider moves, to make it one step to undo."""
        node = self.node(node_id)
        DensityNode(node_id, node.kind, {}, settings)  # checks the names
        with self.session.change(f"Change {node_id}", merge=drag and f"terrain {node_id} {drag}"):
            node.settings.update(deepcopy(settings))

    def set_output(self, source: str | float | int) -> None:
        """Choose the node that decides between stone and air."""
        if isinstance(source, str):
            self.node(source)
        with self.session.change(f"Use {source} as the land"):
            self.terrain.output = source

    def set_noise(self, noise_id: str, first_octave: int = -7, amplitudes: list[float] | None = None) -> Noise:
        """Add a noise of the mod's own, or change it."""
        noise, terrain = Noise(noise_id, first_octave, list(amplitudes or [1.0])), self.terrain
        with self.session.change(f"Set noise {noise_id}"):
            terrain.noises = [n for n in terrain.noises if n.noise_id != noise_id] + [noise]
        return noise

    def set_world(self, drag: str | None = None, **values) -> None:
        """Change the sea level, or the blocks: block, fluid, top_block and under_block."""
        known = {f.name for f in fields(Terrain)} - {"nodes", "output", "noises"}
        if extra := set(values) - known:
            raise ValueError(f"Terrain has no {sorted(extra)[0]!r}. It has: {', '.join(sorted(known))}")
        with self.session.change("Change the terrain", merge=drag and f"terrain {drag}"):
            for name, value in values.items():
                setattr(self.terrain, name, value)

    def problems(self) -> list[Problem]:
        return [p for p in self.session.problems() if p.where.startswith("terrain")]

    def _replace(self, old: str, new: str | float) -> None:
        for node in self.terrain.nodes:
            node.inputs = {name: new if value == old and isinstance(value, str) else value for name, value in node.inputs.items()}
        if self.terrain.output == old:
            self.terrain.output = new

    # --- Preview ---

    def preview(self, seed: int = 0) -> TerrainPreview:
        """Look at the terrain in a world with this seed. Take a new one after a change."""
        return TerrainPreview(self.terrain, self.session.project.mod_id, seed)

    def cross_section(self, x_from: int, x_to: int, z: int = 0, seed: int = 0, step: int = 1) -> list[str]:
        """A slice through the land from the top down: # is the ground, ~ is the sea, L is lava and a space is air."""
        preview = self.preview(seed)
        columns = [preview.column(x, z) for x in range(x_from, x_to, step)]
        return ["".join(c[y - LOWEST] for c in columns) for y in range(HIGHEST, LOWEST - 1, -step)]



class TerrainPreview:
    """What a terrain looks like in one world."""

    def __init__(self, terrain: Terrain, mod_id: str, seed: int = 0) -> None:
        self.terrain = Terrain.from_dict(deepcopy(terrain.to_dict()))
        self.mod_id, self.seed = mod_id, seed
        used = self.terrain.used_by(terrain.output)  # finds a circle now, and not halfway through
        self._nodes = {n.node_id: n for n in self.terrain.nodes}
        self._unclear = {n for n in used if self._nodes[n].kind == K.CACHE_2D and self.terrain.changes_with_height(n)}
        self._noises: dict[str, GameNoise] = {}
        self._flat: dict[tuple[str, int, int], float] = {}
        self._corners: dict[tuple[int, int, int], float] = {}

    def value(self, x: int, y: int, z: int, node: str | float | int | None = None) -> float:
        """The number a node gives at one spot. Without ``node`` it is the output's, where above 0 is ground."""
        return self._value(self.terrain.output if node is None else node, x, y, z, False)

    def column(self, x: int, z: int) -> str:
        """Everything from the bottom of the world to the top, before grass, caves and trees."""
        terrain, sea = self.terrain, self.terrain.sea_level
        sea_sign = " " if terrain.fluid == "minecraft:air" else "~"

        def spot(y: int) -> str:
            if self._between(x, y, z) > 0:
                return "#"
            return "L" if y < min(-54, sea) else sea_sign if y < sea else " "

        return "".join(map(spot, range(LOWEST, HIGHEST + 1)))

    def surface(self, x: int, z: int) -> int | None:
        """The height of the highest ground, or None where there isn't any."""
        top = self.column(x, z).rfind("#")
        return None if top < 0 else top + LOWEST

    def _between(self, x: int, y: int, z: int) -> float:
        """The game only works out the corners of each box, and fills in the rest."""
        cx, cy, cz = x // _CELL * _CELL, y // _CELL_HEIGHT * _CELL_HEIGHT, z // _CELL * _CELL
        dx, dy, dz = (x - cx) / _CELL, (y - cy) / _CELL_HEIGHT, (z - cz) / _CELL

        def corner(ix: int, iy: int, iz: int) -> float:
            key = (cx + ix * _CELL, cy + iy * _CELL_HEIGHT, cz + iz * _CELL)
            if key not in self._corners:
                self._corners[key] = self._value(self.terrain.output, *key, True)
            return self._corners[key]

        def edge(ix: int, iz: int) -> float:
            low = corner(ix, 0, iz)
            return low + dy * (corner(ix, 1, iz) - low) if dy else low

        def side(iz: int) -> float:
            near = edge(0, iz)
            return near + dx * (edge(1, iz) - near) if dx else near

        front = side(0)
        return front + dz * (side(1) - front) if dz else front

    def _value(self, source: str | float | int, x: int, y: int, z: int, flat: bool) -> float:
        """``flat`` is for whole chunks, where flat_cache remembers one value for each 4 by 4 blocks."""
        if not isinstance(source, str):
            return float(source)
        node = self._nodes.get(source)
        if node is None:
            raise ValueError(f"The terrain has no node {source!r}")
        kind = node.kind
        if kind == K.FLAT_CACHE and flat:
            x, z = x // 4 * 4, z // 4 * 4
            key = (source, x, z)
            if key not in self._flat:
                self._flat[key] = self._value(node.input("input"), x, 0, z, flat)
            return self._flat[key]
        if flat and source in self._unclear:
            raise ValueError(f"The preview can't show {source!r}: it is a cache_2d of something that changes with height")
        inputs = [self._value(node.input(name), x, y, z, flat) for name in kind.inputs]
        match kind:
            case K.CONSTANT:
                return float(node.setting("value"))
            case K.NOISE:
                across, up = node.setting("xz_scale"), node.setting("y_scale")
                return self._noise(node.setting("noise")).at(x * across, y * up, z * across)
            case K.Y_GRADIENT:
                low, high, start, end = (node.setting(n) for n in ("from_y", "to_y", "from_value", "to_value"))
                part = (y - low) / (high - low)
                return start if part <= 0 else end if part >= 1 else start + part * (end - start)
            case K.ADD:
                return inputs[0] + inputs[1]
            case K.MULTIPLY:
                return inputs[0] * inputs[1]
            case K.MIN:
                return min(inputs)
            case K.MAX:
                return max(inputs)
            case K.ABS:
                return abs(inputs[0])
            case K.SQUARE:
                return inputs[0] ** 2
            case K.CUBE:
                return inputs[0] ** 3
            case K.HALF_NEGATIVE:
                return inputs[0] if inputs[0] > 0 else inputs[0] * 0.5
            case K.QUARTER_NEGATIVE:
                return inputs[0] if inputs[0] > 0 else inputs[0] * 0.25
            case K.SQUEEZE:
                value = max(-1.0, min(1.0, inputs[0]))
                return value / 2 - value**3 / 24
            case K.CLAMP:
                return max(node.setting("min"), min(node.setting("max"), inputs[0]))
            case K.SPLINE:
                return spline(node.setting("points"), inputs[0])
        return inputs[0]  # caches and blend don't change the value

    def _noise(self, noise_id: str) -> GameNoise:
        if noise_id not in self._noises:
            own = self.terrain.get_noise(noise_id.removeprefix(f"{self.mod_id}:"))
            if own:
                name, octave, amplitudes = f"{self.mod_id}:{own.noise_id}", own.first_octave, own.amplitudes
            else:
                name = f"minecraft:{noise_id.removeprefix('minecraft:')}"
                if name.removeprefix("minecraft:") not in vanilla_noises():
                    raise ValueError(f"The preview doesn't know the noise {noise_id!r}")
                octave, amplitudes = vanilla_noises()[name.removeprefix("minecraft:")]
            self._noises[noise_id] = GameNoise(self.seed, name, octave, amplitudes)
        return self._noises[noise_id]


def spline(points: list, at: float) -> float:
    """The smooth curve through the points, straight on both ends."""
    if at < points[0][0] or len(points) == 1:
        return points[0][1] + points[0][2] * (at - points[0][0])
    if at >= points[-1][0]:
        return points[-1][1] + points[-1][2] * (at - points[-1][0])
    i = next(i for i in range(len(points) - 1) if at < points[i + 1][0])
    (x0, y0, slope0), (x1, y1, slope1) = points[i], points[i + 1]
    t, width, rise = (at - x0) / (x1 - x0), x1 - x0, y1 - y0
    bend0, bend1 = slope0 * width - rise, rise - slope1 * width
    return y0 + t * rise + t * (1 - t) * (bend0 + t * (bend1 - bend0))
