"""The shape of the land in the mod's own dimension, as a graph of density functions.

Minecraft asks the graph for a number at every spot. Above 0 is stone, and the rest is air, or water below sea level.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

_NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")


class NodeKind(Enum):
    CONSTANT = "constant"
    NOISE = "noise"
    Y_GRADIENT = "y_gradient"
    ADD = "add"
    MULTIPLY = "multiply"
    MIN = "min"
    MAX = "max"
    ABS = "abs"
    SQUARE = "square"
    CUBE = "cube"
    HALF_NEGATIVE = "half_negative"
    QUARTER_NEGATIVE = "quarter_negative"
    SQUEEZE = "squeeze"
    CLAMP = "clamp"
    SPLINE = "spline"
    CACHE_ONCE = "cache_once"
    CACHE_2D = "cache_2d"
    FLAT_CACHE = "flat_cache"
    BLEND = "blend"

    @property
    def inputs(self) -> tuple[str, ...]:
        """The names of what can be connected to it."""
        if self in (NodeKind.CONSTANT, NodeKind.NOISE, NodeKind.Y_GRADIENT):
            return ()
        return ("a", "b") if self in (NodeKind.ADD, NodeKind.MULTIPLY, NodeKind.MIN, NodeKind.MAX) else ("input",)

    @property
    def settings(self) -> dict:
        """What can be set on it, with the defaults."""
        return {
            NodeKind.CONSTANT: {"value": 0.0},
            NodeKind.NOISE: {"noise": "minecraft:surface", "xz_scale": 1.0, "y_scale": 1.0},
            NodeKind.Y_GRADIENT: {"from_y": -64, "to_y": 320, "from_value": 1.0, "to_value": -1.0},
            NodeKind.CLAMP: {"min": -1.0, "max": 1.0},
            # Each point is an input value, the output there, and the slope of the curve through it
            NodeKind.SPLINE: {"points": [[-1.0, -1.0, 0.0], [1.0, 1.0, 0.0]]},
        }.get(self, {})


@dataclass
class DensityNode:
    """One step of the graph. Each input is the name of another node, or a number."""
    node_id: str
    kind: NodeKind
    inputs: dict[str, str | float | int] = field(default_factory=dict)
    settings: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _NAME_RE.fullmatch(self.node_id):
            raise ValueError(f"Invalid node name: {self.node_id!r}. Use a-z, 0-9 and underscore, starting with a letter")
        for name, value, known in (("input", self.inputs, self.kind.inputs), ("setting", self.settings, self.kind.settings)):
            if extra := [n for n in value if n not in known]:
                raise ValueError(f"A {self.kind.value} node has no {name} {extra[0]!r}. It has: {', '.join(known) or 'none'}")

    def input(self, name: str) -> str | float | int:
        return self.inputs.get(name, 0.0)

    def setting(self, name: str):
        return self.settings.get(name, self.kind.settings[name])

    def to_dict(self) -> dict:
        return {"node_id": self.node_id, "kind": self.kind.value, "inputs": self.inputs, "settings": self.settings}

    @classmethod
    def from_dict(cls, data: dict) -> DensityNode:
        return cls(data["node_id"], NodeKind(data["kind"]), data.get("inputs", {}), data.get("settings", {}))


@dataclass
class Noise:
    """A noise of the mod's own.

    ``first_octave`` is how big the biggest shapes are: -7 is about 128 blocks across, and every step up halves that.
    Each number in ``amplitudes`` is how much of the next smaller size to mix in.
    """
    noise_id: str
    first_octave: int = -7
    amplitudes: list[float] = field(default_factory=lambda: [1.0])

    def __post_init__(self) -> None:
        if not _NAME_RE.fullmatch(self.noise_id):
            raise ValueError(f"Invalid noise name: {self.noise_id!r}. Use a-z, 0-9 and underscore, starting with a letter")

    def to_dict(self) -> dict:
        return {"noise_id": self.noise_id, "first_octave": self.first_octave, "amplitudes": self.amplitudes}

    @classmethod
    def from_dict(cls, data: dict) -> Noise:
        return cls(data["noise_id"], data.get("first_octave", -7), data.get("amplitudes", [1.0]))


@dataclass
class Terrain:
    """The land of the mod's dimension. ``output`` is the node (or number) that decides between stone and air."""
    nodes: list[DensityNode] = field(default_factory=list)
    output: str | float | int = 0.0
    noises: list[Noise] = field(default_factory=list)
    sea_level: int = 63
    block: str = "minecraft:stone"
    fluid: str = "minecraft:water"
    top_block: str = "minecraft:grass_block"
    under_block: str = "minecraft:dirt"

    def get_node(self, node_id: str) -> DensityNode | None:
        return next((n for n in self.nodes if n.node_id == node_id), None)

    def get_noise(self, noise_id: str) -> Noise | None:
        return next((n for n in self.noises if n.noise_id == noise_id), None)

    def used_by(self, source: str | float | int) -> list[str]:
        """The names of all nodes that ``source`` needs, itself included, each after the ones it needs.

        Raises ValueError if the nodes go round in a circle.
        """
        order: list[str] = []
        busy: list[str] = []

        def visit(name) -> None:
            node = self.get_node(name) if isinstance(name, str) else None
            if node is None or name in order:
                return
            if name in busy:
                raise ValueError(f"goes round in a circle: {' -> '.join([*busy[busy.index(name):], name])}")
            busy.append(name)
            for slot in node.kind.inputs:
                visit(node.input(slot))
            busy.pop()
            order.append(name)

        visit(source)
        return order

    def changes_with_height(self, source: str | float | int) -> str | None:
        """A node that gives ``source`` other values at other heights. What is inside a flat_cache is only asked for height 0."""
        found: dict[str, str | None] = {}
        for name in self.used_by(source):
            node = self.get_node(name)
            if node.kind == NodeKind.Y_GRADIENT or node.kind == NodeKind.NOISE and node.setting("y_scale") != 0:
                found[name] = name
            elif node.kind != NodeKind.FLAT_CACHE:
                inputs = [node.input(slot) for slot in node.kind.inputs]
                found[name] = next((found[i] for i in inputs if isinstance(i, str) and found.get(i)), None)
        return found.get(source) if isinstance(source, str) else None

    def to_dict(self) -> dict:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "output": self.output,
            "noises": [n.to_dict() for n in self.noises],
            "sea_level": self.sea_level,
            "block": self.block,
            "fluid": self.fluid,
            "top_block": self.top_block,
            "under_block": self.under_block,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Terrain:
        blocks = {k: data[k] for k in ("sea_level", "block", "fluid", "top_block", "under_block") if k in data}
        return cls(
            [DensityNode.from_dict(n) for n in data.get("nodes", [])], data.get("output", 0.0),
            [Noise.from_dict(n) for n in data.get("noises", [])], **blocks,
        )
