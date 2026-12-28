"""The texture editor: a small paint program, and what the result looks like in the game.

::

    editor = TextureEditor.open(session, "block/ruby_ore")     # what the mod has now, or its placeholder
    editor.start("ore", color="#b0204a")
    editor.draw([(3, 4), (4, 4), (5, 5)], "#ffd0dc", drag="stroke")   # one step for a whole stroke
    editor.fill(0, 0, "#7f7f7f")
    editor.cube()                                               # the block in the world, as a picture
    editor.live(folder)                                         # every change goes straight into an exported mod

Everything it does is a step to undo.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterable
from pathlib import Path

from mcstudio.model.look import SIDES
from mcstudio.model.texture import CLEAR, Color, Texture
from mcstudio.png import read_png, write_png

from .session import EditSession

TEMPLATES = ("plain", "stone", "ore", "bricks", "planks", "gem")
# How bright the game shows the sides of a block: the top, the one to the south and the one to the east
_LIGHT = {"top": 1.0, "south": 0.8, "east": 0.6}


def parse_color(color: str | tuple[int, ...]) -> Color:
    """``#rrggbb``, ``#rrggbbaa``, or three or four numbers from 0 to 255."""
    if isinstance(color, str):
        if not re.fullmatch(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", color):
            raise ValueError(f"A color looks like #c02040, or #c0204080 when it is see-through, got {color!r}")
        color = tuple(bytes.fromhex(color[1:]))
    if len(color) == 3:
        color = (*color, 255)
    if len(color) != 4 or any(type(c) is not int or not 0 <= c <= 255 for c in color):
        raise ValueError(f"A color has three or four numbers from 0 to 255, got {color!r}")
    return tuple(color)


def hex_color(color: Color) -> str:
    return "#" + bytes(color if color[3] < 255 else color[:3]).hex()


def _lit(color: Color, light: float) -> Color:
    return (*(min(255, round(c * light)) for c in color[:3]), color[3])


def _smaller(t: Texture, finest: int) -> Texture:
    if t.width <= finest and t.height <= finest:
        return t
    across, down = min(t.width, finest), min(t.height, finest)
    small = b"".join(bytes(t.at(x * t.width // across, y * t.height // down)) for y in range(down) for x in range(across))
    return Texture(t.texture_id, across, down, small)


class TextureEditor:
    """One texture of a project."""

    def __init__(self, session: EditSession, texture_id: str) -> None:
        self.session, self.texture_id = session, texture_id
        self._live: list[Path] = []

    @classmethod
    def open(cls, session: EditSession, texture_id: str) -> TextureEditor:
        """Edit a texture. One that nobody has drawn yet starts as its placeholder, and only becomes part of the mod with the first change."""
        editor = cls(session, texture_id)
        editor.texture  # noqa: B018 -- says no if the mod has nothing that uses it
        return editor

    @property
    def texture(self) -> Texture:
        """The texture as it is now. Look at it again after a change."""
        drawn = self.session.project.get_texture(self.texture_id)
        if drawn:
            return drawn
        from mcstudio.texgen import placeholders
        plain = placeholders(self.session.project).get(self.texture_id)
        if plain is None:
            raise ValueError(f"Nothing in the mod uses the texture {self.texture_id!r}")
        return Texture(self.texture_id, *plain)

    @property
    def drawn(self) -> bool:
        """Whether somebody drew it, so it isn't just the placeholder."""
        return self.session.project.get_texture(self.texture_id) is not None

    # --- Drawing ---

    def draw(self, spots: Iterable[tuple[int, int]], color: str | Color, drag: str | None = None) -> None:
        """Color single pixels. Spots outside of the picture don't count. Give ``drag`` a name to make a stroke one step to undo."""
        color, texture = parse_color(color), self.texture
        self._put("Draw on", {s: color for s in spots if self._inside(texture, *s)}, drag)

    def erase(self, spots: Iterable[tuple[int, int]], drag: str | None = None) -> None:
        self.draw(spots, CLEAR, drag)

    def line(self, start: tuple[int, int], end: tuple[int, int], color: str | Color, drag: str | None = None) -> None:
        self.draw(line_spots(start, end), color, drag)

    def rectangle(self, start: tuple[int, int], end: tuple[int, int], color: str | Color, filled: bool = True) -> None:
        (x1, x2), (y1, y2) = sorted((start[0], end[0])), sorted((start[1], end[1]))
        texture = self.texture
        across, down = range(max(0, x1), min(texture.width, x2 + 1)), range(max(0, y1), min(texture.height, y2 + 1))
        self.draw([(x, y) for x in across for y in down if filled or x in (x1, x2) or y in (y1, y2)], color)

    def fill(self, x: int, y: int, color: str | Color) -> None:
        """Color everything that hangs together with this pixel and looks the same."""
        color, texture = parse_color(color), self.texture
        self._check(texture, x, y)
        old, todo, found = texture.at(x, y), [(x, y)], set()
        while todo:
            spot = todo.pop()
            if spot in found or not self._inside(texture, *spot) or texture.at(*spot) != old:
                continue
            found.add(spot)
            todo += [(spot[0] + dx, spot[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        self._put("Fill", dict.fromkeys(found, color))

    def replace(self, old: str | Color, new: str | Color) -> None:
        """Swap a color for another one everywhere."""
        old, new, texture = parse_color(old), parse_color(new), self.texture
        self._put("Swap a color of", {(x, y): new for y in range(texture.height) for x in range(texture.width) if texture.at(x, y) == old})

    def pick(self, x: int, y: int) -> str:
        """The color of a pixel, to go on drawing with."""
        texture = self.texture
        self._check(texture, x, y)
        return hex_color(texture.at(x, y))

    def palette(self) -> list[str]:
        """The colors in the picture, the most used first."""
        texture, count = self.texture, {}
        for i in range(0, len(texture.pixels), 4):
            color = tuple(texture.pixels[i:i + 4])
            if color[3]:
                count[color] = count.get(color, 0) + 1
        return [hex_color(c) for c in sorted(count, key=lambda c: -count[c])]

    # --- The whole picture ---

    def shift(self, across: int, down: int) -> None:
        """Move everything, and what leaves on one side comes back on the other. Shows whether the edges fit together."""
        self._remake("Shift", lambda t, x, y: t.at((x - across) % t.width, (y - down) % t.height))

    def flip(self, upside_down: bool = False) -> None:
        self._remake("Flip", (lambda t, x, y: t.at(x, t.height - 1 - y)) if upside_down else (lambda t, x, y: t.at(t.width - 1 - x, y)))

    def turn(self) -> None:
        """A quarter turn, clockwise."""
        if self.texture.width != self.texture.height:
            raise ValueError("Only a square texture can be turned")
        self._remake("Turn", lambda t, x, y: t.at(y, t.height - 1 - x))

    def roughen(self, strength: float = 0.1, seed: int = 0, drag: str | None = None) -> None:
        """Make some pixels a little lighter or darker, so that a plain color starts to look like something."""
        rng = random.Random(seed)
        lights = [1 + rng.uniform(-strength, strength) for _ in range(self.texture.width * self.texture.height)]
        self._remake("Roughen", lambda t, x, y: _lit(t.at(x, y), lights[y * t.width + x]), drag)

    def start(self, template: str, color: str | Color | None = None, seed: int = 0) -> None:
        """Begin from something ready-made in this color, in place of what is there."""
        if template not in TEMPLATES:
            raise ValueError(f"Unknown template: {template!r}. Available: {', '.join(TEMPLATES)}")
        texture = self.texture
        main = parse_color(color) if color else parse_color((self.palette() or ["#808080"])[0])
        draw = _template(template, main, texture.width, texture.height, random.Random(seed))
        self._remake("Start", lambda t, x, y: draw(x, y))

    def reset(self) -> None:
        """Go back to the placeholder."""
        with self.session.change(f"Reset {self.texture_id}") as project:
            project.textures = [t for t in project.textures if t.texture_id != self.texture_id]
        self._write_live()

    def load(self, png: bytes | str | Path) -> None:
        """Take a picture from a PNG file, from any other paint program."""
        data = png if isinstance(png, bytes) else Path(png).read_bytes()
        self._set(f"Load {self.texture_id}", Texture(self.texture_id, *read_png(data)))

    def png(self) -> bytes:
        texture = self.texture
        return write_png(texture.width, texture.height, texture.pixels)

    # --- Live preview ---

    def live(self, *folders: str | Path) -> list[Path]:
        """From now on, write every change into these exported mods too. F3+T shows it in a game that runs.

        Gives back the files it keeps up to date. Without folders it stops.
        """
        self._live = []
        for folder in map(Path, folders):
            inside = f"assets/{self.session.project.mod_id}/textures/{self.texture_id}.png"
            found = [p for p in folder.rglob(f"assets/{self.session.project.mod_id}") if p.is_dir() and ".gradle" not in p.parts]
            if not found:
                raise ValueError(f"{folder} isn't an export of this mod")
            self._live += sorted({p.parent.parent / inside for p in found})
        self._write_live()
        return self._live

    def tiled(self, times: int = 3) -> Texture:
        """The texture next to itself, like a wall of these blocks. Edges that don't fit stand out right away."""
        t = self.texture
        rows = [t.pixels[y * t.width * 4:(y + 1) * t.width * 4] * times for y in range(t.height)] * times
        return Texture(self.texture_id, t.width * times, t.height * times, b"".join(rows))

    def around(self) -> dict[str, Texture]:
        """What the top and the two sides in front of a block show, with this texture among them if the block has it anywhere."""
        from mcstudio.texgen import own_texture
        project = self.session.project
        shown = dict.fromkeys(_LIGHT, self.texture)
        name = self.texture_id.partition("/")[2]
        block = project.get_block(name) or next((b for b in project.blocks if self.texture_id in {own_texture(project, s) for s in b.sides.values()}), None)
        if block is None or not block.sides:
            return shown
        has = {side: own_texture(project, block.sides[side]) if side in block.sides else f"block/{block.block_id}" for side in SIDES}
        # Look at it from where this texture is in sight
        views = [{"top": top, "south": south, "east": east} for top in ("up", "down") for south, east in (("south", "east"), ("north", "west"))]
        view = next((v for v in views if self.texture_id in {has[side] for side in v.values()}), views[0])
        for place, side in view.items():
            other = has[side]
            if other is None:  # Minecraft's own, which the Studio doesn't have
                shown[place] = Texture("block/unknown", 1, 1, bytes((150, 150, 150, 255)))
            elif other != self.texture_id:
                shown[place] = TextureEditor(self.session, other).texture
        return shown

    def cube(self, finest: int = 32) -> list[tuple[list[tuple[float, float]], Color]]:
        """The block the way it stands in the world: four-cornered shapes and their colors. x goes right and y goes down, one block is 1 long.

        A larger picture than ``finest`` loses details here, so that it stays quick.
        """
        shapes, around = [], self.around()
        flat = lambda x, y, z: ((x - z) * 0.866, (x + z) / 2 - y)  # noqa: E731
        corner = {  # where a spot of the picture is on each side
            "top": lambda u, v: flat(u, 1, v), "south": lambda u, v: flat(u, 1 - v, 1), "east": lambda u, v: flat(1, 1 - v, 1 - u),
        }
        for side, light in _LIGHT.items():
            t = _smaller(around[side], finest)
            wide, high = 1 / t.width, 1 / t.height
            for y in range(t.height):
                for x in range(t.width):
                    color = t.at(x, y)
                    if color[3]:
                        u, v = x * wide, y * high
                        shapes.append(([corner[side](a, b) for a, b in ((u, v), (u + wide, v), (u + wide, v + high), (u, v + high))], _lit(color, light)))
        return shapes

    # --- Inside ---

    @staticmethod
    def _inside(texture: Texture, x: int, y: int) -> bool:
        return 0 <= x < texture.width and 0 <= y < texture.height

    def _check(self, texture: Texture, x: int, y: int) -> None:
        if not self._inside(texture, x, y):
            raise ValueError(f"({x}, {y}) is outside of the {texture.width}x{texture.height} picture")

    def _put(self, what: str, colors: dict[tuple[int, int], Color], drag: str | None = None) -> None:
        texture = self.texture
        pixels = bytearray(texture.pixels)
        for (x, y), color in colors.items():
            pixels[(y * texture.width + x) * 4:(y * texture.width + x) * 4 + 4] = bytes(color)
        if bytes(pixels) != texture.pixels:
            self._set(f"{what} {self.texture_id}", Texture(self.texture_id, texture.width, texture.height, bytes(pixels)), drag)

    def _remake(self, what: str, color_at, drag: str | None = None) -> None:
        texture = self.texture
        pixels = b"".join(bytes(color_at(texture, x, y)) for y in range(texture.height) for x in range(texture.width))
        self._set(f"{what} {self.texture_id}", Texture(self.texture_id, texture.width, texture.height, pixels), drag)

    def _set(self, label: str, texture: Texture, drag: str | None = None) -> None:
        with self.session.change(label, merge=drag and f"texture {self.texture_id} {drag}") as project:
            for i, old in enumerate(project.textures):
                if old.texture_id == self.texture_id:
                    project.textures[i] = texture
                    break
            else:
                project.textures.append(texture)
        self._write_live()

    def _write_live(self) -> None:
        for path in self._live:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.png())


def line_spots(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    """Every pixel from one spot to another, without gaps."""
    steps = max(abs(end[0] - start[0]), abs(end[1] - start[1])) or 1
    return [tuple(round(a + (b - a) * i / steps) for a, b in zip(start, end)) for i in range(steps + 1)]


def _template(name: str, main: Color, width: int, height: int, rng: random.Random):
    """A function from a spot to its color."""
    grain = [[rng.uniform(-1, 1) for _ in range(width)] for _ in range(height)]

    def rough(color: Color, x: int, y: int, strength: float) -> Color:
        # Next-door pixels share a bit, which looks like stone and not like a broken TV
        value = (grain[y][x] + grain[y][x - 1] + grain[y - 1][x]) / 2
        return _lit(color, 1 + value * strength)

    if name == "plain":
        return lambda x, y: main
    if name == "stone":
        return lambda x, y: rough(main, x, y, 0.1)
    if name == "ore":
        lumps = [(rng.uniform(1, width - 1), rng.uniform(1, height - 1)) for _ in range(max(4, width * height // 40))]

        def ore(x: int, y: int) -> Color:
            near = min(abs(x + .5 - a) + abs(y + .5 - b) for a, b in lumps)
            return _lit(main, 1.35) if near < 0.7 else rough(main, x, y, 0.15) if near < 1.7 else rough((125, 125, 125, 255), x, y, 0.1)
        return ore
    if name == "bricks":
        def bricks(x: int, y: int) -> Color:
            row = y // 4
            joint = y % 4 == 3 or (x + row % 2 * 4) % 8 == 7
            return _lit(main, 0.55) if joint else rough(_lit(main, 1.1 if y % 4 == 0 else 1), x, y, 0.08)
        return bricks
    if name == "planks":
        def planks(x: int, y: int) -> Color:
            row = y // 4
            streak = 1 + 0.08 * (grain[y][(x + row * 5) // 5 % width])
            return _lit(main, 0.65 if y % 4 == 3 or y % 4 != 3 and x == (3 + row * 5) % width else streak)
        return planks

    def gem(x: int, y: int) -> Color:
        a, b = (x + .5) / width - .5, (y + .5) / height - .5
        size = abs(a) * 1.25 + abs(b)
        if size > 0.46:
            return CLEAR
        return _lit(main, 0.5 if size > 0.38 else 1.45 if a + b < -0.16 else 1.15 if a < 0 else 0.85)
    return gem
