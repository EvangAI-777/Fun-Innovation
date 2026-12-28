"""The window's paint program: the texture large on the left, and what it looks like in the game next to it."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, ttk

from mcstudio.model.block import Block
from mcstudio.model.entity import EntityType
from mcstudio.model.item import Item
from mcstudio.model.look import SIDES, BlockLook
from mcstudio.model.particle import Particle
from mcstudio.model.project import ModProject
from mcstudio.model.screen import Screen, WidgetType
from mcstudio.model.texture import Texture
from mcstudio.png import write_png
from mcstudio.texgen import own_texture
from mcstudio.visual import BlockEditor
from mcstudio.visual.texture import TEMPLATES, TextureEditor, line_spots

from .explorer import SIDE_NAMES, draw_side

TOOLS = ("Pencil", "Line", "Fill", "Erase", "Pick")
_DARK, _CHECKS = "#23262b", ("#3a3f46", "#30343a")


def texture_of(thing, project: ModProject, side: str | None = None) -> str | None:
    """The texture that belongs to something in the mod. A block can have one for each side."""
    if isinstance(thing, BlockLook):
        names = [name for variant in thing.variants if not variant.model for name in variant.sides.values()]
        return next(filter(None, (own_texture(project, name) for name in names)), None)
    if isinstance(thing, Block):
        if side in thing.sides:
            return own_texture(project, thing.sides[side])
        if set(SIDES) <= set(thing.sides):  # nobody sees its usual picture
            return next(filter(None, (own_texture(project, name) for name in thing.sides.values())), None)
    if isinstance(thing, Texture):
        return thing.texture_id
    if isinstance(thing, Screen):
        images = thing.of_type(WidgetType.IMAGE)
        return f"gui/{images[0].texture}" if images else None
    for kind, folder, own in ((Block, "block", "block_id"), (Item, "item", "item_id"), (EntityType, "entity", "entity_id"), (Particle, "particle", "particle_id")):
        if isinstance(thing, kind):
            return f"{folder}/{getattr(thing, own)}"
    return None


class Painter:
    """Paints on the window's canvas, and has the row of tools below it."""

    def __init__(self, window, parent: tk.Misc, above: tk.Misc) -> None:
        self.window, self.canvas = window, window.canvas
        self.tool, self.color = tk.StringVar(window.root, "Pencil"), "#b0204a"
        self.editor: TextureEditor | None = None
        self.live_folder: str | None = None
        self._of: tuple | None = None  # the thing that the side belongs to
        self._stroke = 0
        self._last: tuple[int, int] | None = None
        self._place = (0, 0, 1.0)  # where the picture starts on the canvas, and how large one pixel is
        self._photos: list[tk.PhotoImage] = []  # Tk forgets pictures that nobody holds on to

        self.row = row = ttk.Frame(parent, padding=(6, 4))
        for tool in TOOLS:
            tk.Radiobutton(row, text=tool, value=tool, variable=self.tool, indicatoron=False, bg="#363b42", fg="#e6e8ea", selectcolor="#3c8dde",
                           activebackground="#474d56", activeforeground="white", relief="flat", bd=0, padx=9, pady=5, font=("Segoe UI", 10)).pack(side="left", padx=1)
        self.swatch = tk.Button(row, text="Color", bg=self.color, fg="white", relief="flat", bd=0, padx=12, pady=5, font=("Segoe UI", 10), command=self.choose)
        self.swatch.pack(side="left", padx=(10, 2))
        begin = ttk.Menubutton(row, text="Start from...")
        menu = tk.Menu(begin, tearoff=False)
        for name in TEMPLATES:
            menu.add_command(label=name, command=lambda n=name: self.change(lambda e: e.start(n, self.color, self._next())))
        menu.add_separator()
        menu.add_command(label="a PNG picture...", command=self.load)
        menu.add_command(label="the plain placeholder", command=lambda: self.change(lambda e: e.reset()))
        begin["menu"] = menu
        begin.pack(side="left", padx=(10, 2))
        self.side: str | None = None  # the side of a block to draw on. None = the picture that all others share
        self.sides = ttk.Menubutton(above, text="Side: all")
        self.side_menu = tk.Menu(self.sides, tearoff=False, postcommand=self._list_sides)
        self.sides["menu"] = self.side_menu
        more = ttk.Menubutton(row, text="Change...")
        menu = tk.Menu(more, tearoff=False)
        for name, action in (
            ("Rougher", lambda e: e.roughen(0.1, self._next())), ("Mirror", lambda e: e.flip()), ("Upside down", lambda e: e.flip(True)),
            ("Turn", lambda e: e.turn()), ("Move the edges to the middle", lambda e: e.shift(e.texture.width // 2, e.texture.height // 2)),
        ):
            menu.add_command(label=name, command=lambda a=action: self.change(a))
        menu.add_separator()
        menu.add_command(label="Save as PNG...", command=self.save)
        more["menu"] = menu
        more.pack(side="left", padx=2)
        self.live_button = ttk.Button(above, text="Show live in...", command=self.choose_live)  # in the row above, where there is room
        for event, action in (("<Button-1>", self._down), ("<B1-Motion>", self._move), ("<ButtonRelease-1>", self._up), ("<Button-3>", self._pick)):
            self.canvas.bind(event, action)

    # --- Which texture ---

    def open(self, texture_id: str) -> None:
        if self.editor is None or self.editor.texture_id != texture_id or self.editor.session is not self.window.session:
            self.editor = TextureEditor.open(self.window.session, texture_id)
            if self.live_folder:
                self._go_live()
        self.live_button.pack(side="right", padx=2)

    def for_thing(self, thing) -> str | None:
        """The texture of a thing, on the side that is picked. Another thing starts with the usual one."""
        if (now := (id(self.window.session), self.window.shown)) != self._of:
            self._of, self.side = now, None
        block = isinstance(thing, Block)
        if self.side and not (block and self.side in thing.sides):
            self.side = None  # undone
        self.sides["text"] = f"Side: {SIDE_NAMES.get(self.side, 'all').lower()}"
        self.sides.pack(side="right", padx=2) if block else self.sides.pack_forget()
        return texture_of(thing, self.window.project, self.side)

    def _list_sides(self) -> None:
        self.side_menu.delete(0, "end")
        has = self.window.thing.sides
        self.side_menu.add_command(label="The usual picture", command=lambda: self.pick_side(None))
        for side, name in SIDE_NAMES.items():
            self.side_menu.add_command(label=f"{name}{': ' + has[side] if side in has else ', a new picture'}", command=lambda s=side: self.pick_side(s))
        if self.side:
            self.side_menu.add_separator()
            self.side_menu.add_command(label=f"{SIDE_NAMES[self.side]} like the usual picture again", command=self.forget_side)

    def pick_side(self, side: str | None) -> None:
        """Draw on one side of the block. One without a picture gets its own."""
        block = self.window.thing
        if side is None or self.window._try(lambda: draw_side(self.window.session, block.block_id, side)):
            self.side = side
            self.window.refresh()
            if side and own_texture(self.window.project, self.window.thing.sides[side]) is None:
                self.window.say(f"This side shows {self.window.thing.sides[side]}, which isn't this mod's to draw on.")

    def forget_side(self) -> None:
        block, side = self.window.thing.block_id, self.side
        if self.window._try(lambda: BlockEditor(self.window.session, block).set_sides(**{side: None})):
            self.window.refresh()

    def close(self) -> None:
        self.editor, self._last = None, None
        self.live_button.pack_forget()

    # --- Changing it ---

    def change(self, action) -> None:
        if self.editor and self.window._try(lambda: action(self.editor)):
            self.window.refresh()

    def paint(self, x: int, y: int) -> None:
        """One spot, with the tool that is picked. A line from the last one, when the mouse was faster than us."""
        editor, tool, drag = self.editor, self.tool.get(), f"stroke {self._stroke}"
        if tool == "Pick":
            self._pick_at(x, y)
        elif tool == "Fill":
            if self._last is None and self._inside(x, y):
                editor.fill(x, y, self.color)
        elif tool == "Line":
            if self._last is None:
                self._last = x, y  # the other end comes when the button goes up
            return
        else:
            editor.draw(line_spots(self._last or (x, y), (x, y)), self.color if tool == "Pencil" else (0, 0, 0, 0), drag)
        self._last = x, y

    def choose(self) -> None:
        if color := colorchooser.askcolor(self.color, parent=self.window.root, title="Draw with this color")[1]:
            self.set_color(color)

    def set_color(self, color: str) -> None:
        self.color = color
        bright = sum(int(color[i:i + 2], 16) for i in (1, 3, 5)) > 380
        self.swatch.configure(bg=color[:7], activebackground=color[:7], fg="black" if bright else "white")

    def load(self) -> None:
        if path := filedialog.askopenfilename(filetypes=[("PNG pictures", "*.png")], parent=self.window.root):
            self.change(lambda e: e.load(path))

    def save(self) -> None:
        name = self.editor.texture_id.rpartition("/")[2] + ".png"
        if path := filedialog.asksaveasfilename(defaultextension=".png", initialfile=name, filetypes=[("PNG pictures", "*.png")], parent=self.window.root):
            self.window._try(lambda: Path(path).write_bytes(self.editor.png()))

    # --- Live, in the game ---

    def choose_live(self) -> None:
        if self.live_folder:
            self.live_folder = None
            self.editor.live()
            self.live_button["text"] = "Show live in..."
        elif folder := filedialog.askdirectory(title="The exported mod that should get every change right away", parent=self.window.root):
            self.live_folder = folder
            self._go_live()

    def _go_live(self) -> None:
        def start() -> None:
            files = self.editor.live(self.live_folder)
            self.live_button["text"] = "Stop showing live"
            self.window.say(f"Every change goes to {files[0]}. In the game, press F3+T to see it.")
        if not self.window._try(start):
            self.live_folder = None

    # --- The mouse ---

    def _next(self) -> int:
        self._stroke += 1
        return self._stroke

    def _inside(self, x: int, y: int) -> bool:
        return 0 <= x < self.editor.texture.width and 0 <= y < self.editor.texture.height

    def _spot(self, event) -> tuple[int, int]:
        left, top, size = self._place
        return int((event.x - left) // size), int((event.y - top) // size)

    def _down(self, event) -> None:
        if not self.editor:
            return
        for swatch in self.canvas.find_overlapping(event.x, event.y, event.x, event.y):
            if color := next((t[6:] for t in self.canvas.gettags(swatch) if t.startswith("color:")), None):
                self.set_color(color)
                return
        self._last = None
        self._next()
        if self._inside(*self._spot(event)):
            self.paint(*self._spot(event))
            self.window.repaint()

    def _move(self, event) -> None:
        if self.editor and self._last is not None and self._spot(event) != self._last:
            self.paint(*self._spot(event))
            self.window.repaint()

    def _up(self, event) -> None:
        if not self.editor or self._last is None:
            return
        if self.tool.get() == "Line":
            self.editor.line(self._last, self._spot(event), self.color)
        self._last = None
        self.window.refresh()

    def _pick(self, event) -> None:
        if self.editor:
            self._pick_at(*self._spot(event))

    def _pick_at(self, x: int, y: int) -> None:
        if self._inside(x, y) and self.editor.texture.at(x, y)[3]:
            self.set_color(self.editor.pick(x, y))

    # --- The picture ---

    def draw(self, wide: int, high: int) -> None:
        texture, canvas, self._photos = self.editor.texture, self.canvas, []
        canvas.create_rectangle(0, 0, wide, high, fill=_DARK, outline="")
        side = max(150, min(wide * 0.34, high * 0.62))  # the previews' part of the canvas
        size = min((wide - side - 44) / texture.width, (high - 24) / texture.height)
        size = max(1, int(size)) if size >= 1 else size
        left, top = int(max(12, (wide - side - 20 - texture.width * size) / 2)), int(max(12, (high - texture.height * size) / 2))
        self._place = left, top, size
        self._checks(left, top, texture.width * size, texture.height * size)
        self._photo(texture, left, top, size)
        if size >= 8:
            for i in range(texture.width + 1):
                canvas.create_line(left + i * size, top, left + i * size, top + texture.height * size, fill="#4b5159")
            for i in range(texture.height + 1):
                canvas.create_line(left, top + i * size, left + texture.width * size, top + i * size, fill="#4b5159")
        x, y = wide - side - 8, 12
        kind = texture.texture_id.partition("/")[0]
        if kind == "block":
            self._cube(x + side / 2, y + side * 0.5, side * 0.46)
            y += side * 1.02
            tiles = self.editor.tiled(3)
            self._photo(tiles, int(x + side * 0.15), int(y), side * 0.7 / tiles.width)
            y += side * 0.7 + 14
        else:
            canvas.create_text(x, y, text="In its real sizes" if kind == "item" else "Smaller", anchor="nw", fill="#9aa1a9", font=("Segoe UI", 9))
            y += 22
            for pixels in (64, 32, 16):  # a slot in the inventory, with large, normal and small menus
                across = pixels * texture.width / max(texture.width, texture.height)
                canvas.create_rectangle(x, y, x + pixels + 8, y + pixels + 8, fill="#8b8b8b", outline="#c6c6c6")
                self._photo(texture, int(x + 4 + (pixels - across) / 2), int(y + 4), across / texture.width)
                x += pixels + 16
            x, y = wide - side - 8, y + 90
        self._swatches(x, y, side, high)

    def _swatches(self, x: float, y: float, side: float, high: int) -> None:
        """The colors in the picture, to go on with one of them."""
        box, across, texture = 20, max(1, int(side // 22)), self.editor.texture
        if texture.width * texture.height > 128 * 128:
            return
        for i, color in enumerate(self.editor.palette()[:across * 6]):
            left, top = x + i % across * 22, y + i // across * 22
            if top + box < high:
                self.canvas.create_rectangle(left, top, left + box, top + box, fill=color[:7], outline="#4b5159", tags=("swatch", f"color:{color}"))

    def _checks(self, left: float, top: float, wide: float, high: float) -> None:
        """What is behind a see-through pixel."""
        self.canvas.create_rectangle(left, top, left + wide, top + high, fill=_CHECKS[0], outline="")
        step = max(wide, high) / 16
        for row in range(int(high / step + 0.99)):
            for column in range(row % 2, int(wide / step + 0.99), 2):
                a, b = left + column * step, top + row * step
                self.canvas.create_rectangle(a, b, min(a + step, left + wide), min(b + step, top + high), fill=_CHECKS[1], outline="")

    def _photo(self, texture: Texture, left: int, top: int, size: float) -> None:
        """The texture itself. Each pixel becomes ``size`` screen pixels wide."""
        wide, high = max(1, round(texture.width * size)), max(1, round(texture.height * size))
        if size == int(size):
            photo = tk.PhotoImage(master=self.window.root, data=write_png(texture.width, texture.height, texture.pixels)).zoom(int(size))
        else:
            across = [int(x * texture.width / wide) * 4 for x in range(wide)]
            rows = {}
            for source in {int(y * texture.height / high) for y in range(high)}:
                row = texture.pixels[source * texture.width * 4:(source + 1) * texture.width * 4]
                rows[source] = b"".join(row[x:x + 4] for x in across)
            photo = tk.PhotoImage(master=self.window.root, data=write_png(wide, high, b"".join(rows[int(y * texture.height / high)] for y in range(high))))
        self._photos.append(photo)
        self.canvas.create_image(left, top, image=photo, anchor="nw", tags="texture")

    def _cube(self, x: float, y: float, size: float) -> None:
        for corners, color in self.editor.cube():
            fill = "#" + bytes(color[:3]).hex()
            self.canvas.create_polygon([v for a, b in corners for v in (x + a * size, y + b * size)], fill=fill, outline=fill, tags="cube")
