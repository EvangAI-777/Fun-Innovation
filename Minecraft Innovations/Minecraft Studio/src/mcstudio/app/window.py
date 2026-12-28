"""The window: what is in the mod on the left, a picture in the middle, properties on the right, and what happened below."""

from __future__ import annotations

import tkinter as tk
import traceback
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from mcstudio import __version__
from mcstudio.export.base import EXPORTERS, export_project
from mcstudio.model.entity import EntityType
from mcstudio.model.look import Shader
from mcstudio.model.particle import Particle
from mcstudio.model.project import ModProject
from mcstudio.model.screen import Screen
from mcstudio.model.structure import Structure, StructurePiece
from mcstudio.model.worldgen import Biome
from mcstudio.validate import ERROR, Problem, left_out
from mcstudio.visual import ColorEditor, EditSession, ParticleEditor
from mcstudio.visual.look import FILTERS
from mcstudio.visual.properties import BLOCK_TEMPLATES, FOOD_TEMPLATES, TOOL_TEMPLATES

from . import explorer, scene
from .paint import Painter
from .server_window import ServerWindow
from .worlds import Worlds

EXAMPLE = Path(__file__).with_name("example_mod.json")
ICON = Path(__file__).with_name("chicken.png")  # packaging/draw_icon.py draws it
EXAMPLE_SEED = 11  # a small village on a nice hill
_SKY, _PANEL, _TEXT, _SOFT, _ACCENT, _EDGE = "#bcd7ee", "#25282d", "#e6e8ea", "#9aa1a9", "#3c8dde", "#3a3f46"
_TICK = 50  # milliseconds, like in the game


def _hex(color: int) -> str:
    return f"#{color:06x}"


class StudioWindow:
    """The whole app. ``run`` shows it until somebody closes it."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.root = tk.Tk()
        self.root.iconphoto(True, tk.PhotoImage(master=self.root, file=ICON))
        self.root.report_callback_exception = self._failed
        self.path: Path | None = None
        self.shown = None  # (group, index) of what is picked, or None for the mod itself
        self.seed, self.turns = EXAMPLE_SEED, 0
        self._village: tuple | None = None  # what the last village was made from, and its blocks
        self._picture: tuple | None = None  # what the canvas shows now
        self._frames: list = []
        self._frame, self._spark = 0, 0
        self._resizing: str | None = None
        self._drawing: tuple | None = None  # the mob, particle or screen whose texture is on the canvas instead of itself
        self._style()
        self._build()
        self._fit()
        self._start(ModProject.load(path or EXAMPLE), Path(path) if path else None)
        if path is None:
            self.say("This is the test mod that checks the Studio itself. It uses every feature there is. Look around, or start your own with New.")
        self.root.after(_TICK, self._tick)

    def run(self) -> None:
        self.root.mainloop()

    # --- Building the window ---

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.configure(bg=_PANEL)
        style.configure(".", background=_PANEL, foreground=_TEXT, fieldbackground=_PANEL, bordercolor=_EDGE, lightcolor=_PANEL, darkcolor=_PANEL, font=("Segoe UI", 10))
        style.configure("TButton", width=-7, padding=(10, 5), background="#363b42", relief="flat")
        style.map("TButton", background=[("disabled", _PANEL), ("active", "#474d56")], foreground=[("disabled", "#666c73")])
        style.configure("TMenubutton", padding=(10, 5), background=_ACCENT, foreground="white", relief="flat")
        style.map("TMenubutton", background=[("active", "#5aa2ea")])
        style.configure("Treeview", rowheight=24, borderwidth=0, background=_PANEL, foreground=_TEXT)
        style.configure("Vertical.TScrollbar", background="#474d56", troughcolor="#1b1d21", arrowcolor=_TEXT, relief="flat",
                        bordercolor="#1b1d21", lightcolor="#474d56", darkcolor="#474d56")
        style.configure("Sash", background=_PANEL, bordercolor=_PANEL, lightcolor=_EDGE)
        style.map("Vertical.TScrollbar", background=[("disabled", _PANEL)])
        style.map("Treeview", background=[("selected", _ACCENT)], foreground=[("selected", "white")],
                  bordercolor=[("focus", _EDGE)], lightcolor=[("focus", _PANEL)])
        style.configure("Treeview.Heading", background="#363b42", foreground=_TEXT, relief="flat")

    def _build(self) -> None:
        self.bar = bar = ttk.Frame(self.root, padding=6)
        bar.pack(fill="x")
        self.buttons: dict[str, ttk.Button] = {}
        for name, action in (
            ("New", self.new), ("Open", self.open), ("Save", self.save), (None, None), ("Undo", self.undo), ("Redo", self.redo), (None, None),
            ("Add block", self.add_block), ("Add item", self.add_item), ("Add look", self.add_look), (None, None), ("Check", self.check), ("Server...", self.open_server),
        ):
            if name is None:
                ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=8, pady=2)
                continue
            self.buttons[name] = ttk.Button(bar, text=name, command=action)
            self.buttons[name].pack(side="left", padx=2)
        export = ttk.Menubutton(bar, text="Export for...")
        menu = tk.Menu(export, tearoff=False)
        for loader in sorted(EXPORTERS):
            menu.add_command(label=loader, command=lambda name=loader: self.export(name))
        export["menu"] = menu
        export.pack(side="left", padx=(10, 2))
        for keys, action in (("<Control-n>", self.new), ("<Control-o>", self.open), ("<Control-s>", self.save), ("<Control-z>", self.undo),
                             ("<Control-y>", self.redo)):
            self.root.bind(keys, lambda _, run=action: run())
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        rows = ttk.PanedWindow(self.root, orient="vertical")
        rows.pack(fill="both", expand=True)
        columns = ttk.PanedWindow(rows, orient="horizontal")
        rows.add(columns, weight=5)

        left = ttk.Frame(columns)
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self._scrolled(left, self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._picked)
        columns.add(left, weight=1)

        middle = ttk.Frame(columns)
        tools = ttk.Frame(middle, padding=(6, 4))
        tools.pack(fill="x")
        self.caption = ttk.Label(tools)
        self.caption.pack(side="left")
        ttk.Button(tools, text="Turn", command=self.turn).pack(side="right", padx=2)
        self.texture_button = ttk.Button(tools, text="Draw its texture", command=self.draw_texture)
        self.colors_button = ttk.Menubutton(tools, text="Colors...")
        menu = tk.Menu(self.colors_button, tearoff=False)
        for name in FILTERS:
            menu.add_command(label=name, command=lambda n=name: self.use_colors(n))
        menu.add_command(label="as in Minecraft", command=lambda: self.use_colors(None))
        menu.add_separator()
        menu.add_command(label="a shader file of mine...", command=self.load_shader)
        self.colors_button["menu"] = menu
        self.canvas = tk.Canvas(middle, bg=_SKY, highlightthickness=0, width=640, height=480)
        self.canvas.bind("<Configure>", self._resized)
        self.painter, self.worlds = Painter(self, middle, tools), Worlds(self, middle)
        self.canvas.pack(side="bottom", fill="both", expand=True)
        columns.add(middle, weight=4)

        right = ttk.Frame(columns)
        self.details = ttk.Treeview(right, columns=("value",), selectmode="browse")
        self.details.heading("#0", text="Property", anchor="w")
        self.details.heading("value", text="Double-click to change", anchor="w")
        self.details.column("#0", width=145, stretch=False)
        self.details.column("value", width=170)
        self.details.tag_configure("fixed", foreground=_SOFT)
        self._scrolled(right, self.details)
        self.details.bind("<Double-1>", self._edit)
        columns.add(right, weight=2)

        below = ttk.Frame(rows)
        self.output = tk.Text(below, height=6, bg="#1b1d21", fg=_TEXT, font=("Segoe UI", 10), relief="flat", highlightthickness=0, wrap="word", state="disabled", padx=8, pady=6)
        self.output.tag_configure("error", foreground="#ff7b72")
        self.output.tag_configure("warning", foreground="#e3b341")
        self._scrolled(below, self.output)
        rows.add(below, weight=1)

    def _fit(self) -> None:
        """Start as large as the screen allows, and never get so narrow that a button falls off."""
        self.root.update_idletasks()
        screen = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        least = min(self.bar.winfo_reqwidth(), screen[0]), min(500, screen[1])
        # leaves room for the borders of the window, its title and the taskbar
        wide, high = max(least[0], min(1280, screen[0] - 24)), max(least[1], min(780, screen[1] - 110))
        self.root.minsize(*least)
        self.root.geometry(f"{wide}x{high}+{(screen[0] - wide) // 2}+{max(0, (screen[1] - high - 80) // 2)}")

    @staticmethod
    def _scrolled(frame: ttk.Frame, widget) -> None:
        bar = ttk.Scrollbar(frame, command=widget.yview)
        widget.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        widget.pack(side="left", fill="both", expand=True)

    # --- The project ---

    @property
    def project(self) -> ModProject:
        return self.session.project

    def _start(self, project: ModProject, path: Path | None) -> None:
        self.session, self.path, self.shown = EditSession(project), path, None
        self.refresh()

    def refresh(self) -> None:
        """Show the project as it is now."""
        open_groups = {i for i in self.tree.get_children() if self.tree.item(i, "open")}
        self.tree.delete(*self.tree.get_children())
        self.tree.insert("", "end", "mod", text=self.project.name)
        for title, group in explorer.GROUPS.items():
            things = getattr(self.project, group)
            self.tree.insert("", "end", group, text=f"{title} ({len(things)})", open=group in open_groups)
            for i, thing in enumerate(things):
                self.tree.insert(group, "end", f"{group}/{i}", text=explorer.name_of(thing))
        if self.shown and self.shown[1] >= len(getattr(self.project, self.shown[0])):
            self.shown = None
        picked = "/".join(map(str, self.shown)) if self.shown else "mod"
        self.tree.selection_set(picked)
        self.tree.see(picked)
        self.root.title(f"{'* ' if self.session.modified else ''}{self.project.name} - Minecraft Studio {__version__}")
        for name, label in (("Undo", self.session.undo_label), ("Redo", self.session.redo_label)):
            self.buttons[name].state(["!disabled" if label else "disabled"])
        self._show_details()
        self.draw()

    def new(self) -> None:
        if not self._may_leave():
            return
        name = simpledialog.askstring("New mod", "What is your mod called?", parent=self.root)
        if not name or not name.strip():
            return
        guess = "".join(c if c.isascii() and c.isalnum() else "_" for c in name.strip().lower()).strip("_")
        mod_id = simpledialog.askstring("New mod", "Its ID: lowercase letters, numbers and _", initialvalue=guess, parent=self.root)
        if mod_id:
            self._try(lambda: self.start_new(mod_id.strip(), name.strip()))

    def start_new(self, mod_id: str, name: str) -> None:
        self._start(ModProject(mod_id, name), None)
        self.say(f"{name} is ready. Add a block or an item, change its properties on the right, and export it when you like it.")

    def open(self) -> None:
        if self._may_leave() and (path := filedialog.askopenfilename(filetypes=[("Mod projects", "*.json")], parent=self.root)):
            self._try(lambda: self.open_file(path))

    def open_file(self, path: str | Path) -> None:
        try:
            project = ModProject.load(path)
        except (AttributeError, KeyError, TypeError) as error:
            raise ValueError(f"{Path(path).name} isn't a mod project ({type(error).__name__}: {error})") from error
        self._start(project, Path(path))
        self.say(f"Opened {path}")

    def save(self) -> bool:
        path = self.path or filedialog.asksaveasfilename(
            defaultextension=".json", initialfile=f"{self.project.mod_id}.json", filetypes=[("Mod projects", "*.json")], parent=self.root)
        return bool(path) and self._try(lambda: self.save_file(path))

    def save_file(self, path: str | Path) -> None:
        self.path = self.session.save(path)
        self.refresh()
        self.say(f"Saved {self.path}")

    def undo(self) -> None:
        if label := self.session.undo():
            self.refresh()
            self.say(f"Undid: {label}")

    def redo(self) -> None:
        if label := self.session.redo():
            self.refresh()
            self.say(f"Did again: {label}")

    def add_block(self) -> None:
        if answer := _Ask(self.root, "Add a block", list(BLOCK_TEMPLATES)).answer:
            self._try(lambda: explorer.add_block(self.session, *answer)) and self._show_last("blocks")

    def add_item(self) -> None:
        if answer := _Ask(self.root, "Add an item", ["plain", *FOOD_TEMPLATES, *TOOL_TEMPLATES]).answer:
            template = None if answer[1] == "plain" else answer[1]
            self._try(lambda: explorer.add_item(self.session, answer[0], template)) and self._show_last("items")

    def add_look(self) -> None:
        if answer := _Ask(self.root, "Another look for a block, such as minecraft:stone", explorer.look_choices(self.project)).answer:
            self._try(lambda: explorer.add_look(self.session, *answer)) and self._show_last("block_looks")

    def use_colors(self, name: str | None) -> None:
        """Change the colors of the whole world, in the picture and in the game."""
        colors = ColorEditor(self.session)
        colors.use(name) if name else colors.reset()
        self.refresh()

    def load_shader(self) -> None:
        if path := filedialog.askopenfilename(filetypes=[("Shaders", "*.fsh *.vsh *.glsl *.json")], title="It goes into Minecraft's shaders/core folder", parent=self.root):
            self._try(lambda: self.add_shader(path)) and self._show_last("shaders")

    def add_shader(self, path: str | Path) -> None:
        path = Path(path)
        shader = Shader(f"{'include' if path.suffix == '.glsl' else 'core'}/{path.name}", path.read_text("utf-8"))
        with self.session.change(f"Add shader {shader.shader_id}") as project:
            project.add_shader(shader)

    def _show_last(self, group: str) -> None:
        self.shown = group, len(getattr(self.project, group)) - 1
        self.tree.item(group, open=True)
        self.refresh()

    def check(self) -> list[Problem]:
        problems = self.session.problems()
        self.say(f"{len(problems)} thing{'' if len(problems) == 1 else 's'} to look at:" if problems else "No problems found.")
        for problem in problems:
            self.say(str(problem), problem.severity)
        return problems

    def export(self, loader: str) -> None:
        folder = filedialog.askdirectory(title=f"Where should the {loader} project go?", parent=self.root)
        if folder:
            self._try(lambda: self.export_to(loader, folder))

    def export_to(self, loader: str, folder: str | Path) -> Path | None:
        errors = [p for p in self.session.problems() if p.severity == ERROR]
        for problem in errors + left_out(self.project, loader):
            self.say(str(problem), problem.severity)
        if errors:
            self.say("Nothing was exported. Fix the errors first.", ERROR)
            return None
        path = export_project(self.project, loader, Path(folder))
        self.say(f"Exported for {loader}: {path}")
        return path

    def open_server(self) -> None:
        """For whoever runs a server: change what the mods on it do."""
        if folder := filedialog.askdirectory(title="Your server's folder, the one with mods and config in it", parent=self.root):
            self._try(lambda: ServerWindow(self.root, folder))

    def close(self) -> None:
        if self._may_leave():
            self.root.destroy()

    def _may_leave(self) -> bool:
        if not self.session.modified:
            return True
        answer = messagebox.askyesnocancel("Minecraft Studio", f"Save the changes to {self.project.name}?", parent=self.root)
        return answer is not None and (not answer or self.save())

    # --- What happened ---

    def say(self, text: str, kind: str = "") -> None:
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n", kind)
        self.output.configure(state="disabled")
        self.output.see("end")

    def _try(self, action) -> bool:
        """Do something that may not work out, and say why if it doesn't."""
        try:
            action()
        except (OSError, ValueError) as error:
            self.say(str(error), "error")
            messagebox.showerror("Minecraft Studio", str(error), parent=self.root)
            return False
        return True

    def _failed(self, kind, error, trace) -> None:
        """A mistake of ours: show it, and keep the window and the project open."""
        self.say("Something went wrong in the Studio itself:\n" + "".join(traceback.format_exception(kind, error, trace)), "error")

    # --- Properties ---

    def _picked(self, _event) -> None:
        picked = next(iter(self.tree.selection()), "mod")
        group, _, index = picked.partition("/")
        shown = (group, int(index)) if index else None
        if shown != self.shown:
            self.shown = shown
            self._show_details()
            self.draw()

    @property
    def thing(self):
        return getattr(self.project, self.shown[0])[self.shown[1]] if self.shown else self.project

    def _show_details(self) -> None:
        self.details.delete(*self.details.get_children())
        for p in explorer.properties(self.thing):
            self.details.insert("", "end", p.name, text=p.name, values=(p.text.replace("\n", " \u23ce "),), tags=() if p.editable else ("fixed",))

    def _edit(self, event) -> None:
        name = self.details.identify_row(event.y)
        found = next((p for p in explorer.properties(self.thing) if p.name == name), None)
        if found is None:
            return
        if not found.editable:
            self.say(f"{name} can't be changed here yet.")
            return
        text = simpledialog.askstring("Minecraft Studio", f"{name}:", initialvalue=found.text, parent=self.root)
        if text is not None and text != found.text:
            self._try(lambda: self.set_property(name, text))

    def set_property(self, name: str, text: str) -> None:
        group, index = self.shown or (None, 0)
        explorer.set_property(self.session, group, index, name, text)
        self.refresh()

    # --- The picture ---

    def turn(self) -> None:
        self.turns += 1
        self.draw()

    def go_to_seed(self, seed: int) -> None:
        self.seed = seed
        self.draw()

    def draw_texture(self) -> None:
        """Between a mob, a particle or a screen and its texture."""
        self._drawing = None if self._drawing == self.shown else self.shown
        self.draw()

    def repaint(self) -> None:
        """Only the picture, for while somebody draws on it."""
        self._picture = None
        self.draw()

    def _tools_for(self, thing) -> str | None:
        """Show the row of tools that belongs to a thing. Gives back the texture to draw on, if that is what the canvas shows."""
        texture = self.painter.for_thing(thing)
        looks = isinstance(thing, (EntityType, Particle, Screen)) and texture is not None  # has a picture of its own, too
        self.texture_button["text"] = "Back" if self._drawing == self.shown else "Draw its texture"
        self.texture_button.pack(side="right", padx=2) if looks else self.texture_button.pack_forget()
        if looks and self._drawing != self.shown:
            texture = None
        scrubs = isinstance(thing, Biome) or texture is None and bool(self.project.structures) and not isinstance(thing, (EntityType, Particle, StructurePiece, Shader))
        for tools, wanted in ((self.painter, texture), (self.worlds, scrubs)):
            if bool(tools.row.winfo_manager()) != bool(wanted):
                tools.row.pack(side="bottom", fill="x", before=self.canvas) if wanted else tools.row.pack_forget()
        self.colors_button.pack(side="right", padx=2) if not texture and not isinstance(thing, (Biome, Particle, Shader)) else self.colors_button.pack_forget()
        if scrubs:
            self.worlds.show_seed(isinstance(thing, Biome))
        self.painter.open(texture) if texture else self.painter.close()
        return texture

    def _resized(self, _event) -> None:
        if self._resizing:
            self.root.after_cancel(self._resizing)
        self._resizing = self.root.after(120, self.draw)

    def draw(self) -> None:
        """Draw what is picked: a structure, a mob or a particle. Everything else gets the picture of the whole mod."""
        wide, high = self.canvas.winfo_width(), self.canvas.winfo_height()
        if wide < 50 or high < 50:
            return
        p, thing = self.project, self.thing
        texture = self._tools_for(thing)
        alone = texture is not None or isinstance(thing, (EntityType, Particle, StructurePiece, Shader))
        picture = wide, high, self.seed, self.turns, texture and tuple(self.painter.editor.around().values()), repr(p.color_filter), repr(thing if alone else (p.name, p.entities, p.particles)), not alone and (
            self._changes(), isinstance(thing, Structure) and thing.structure_id, isinstance(thing, Biome) and (thing.biome_id, self.worlds.center, repr(p.biomes)))
        if picture == self._picture:
            return
        self._picture = picture
        self.canvas.delete("all")
        self.canvas["bg"] = self._seen(int(_SKY[1:], 16))
        self._frames = []
        if texture:
            size = self.painter.editor.texture
            self.caption["text"] = f"{texture}, {size.width}x{size.height}" + ("" if self.painter.editor.drawn else ". Draw on it!")
            self.painter.draw(wide, high)
        elif isinstance(thing, Shader):
            self.caption["text"] = thing.shader_id
            self.canvas.create_rectangle(0, 0, wide, high, fill="#1b1d21", outline="")
            self.canvas.create_text(14, 12, text="\n".join(thing.code.splitlines()[:high // 16]), anchor="nw", fill=_TEXT, font=("Consolas", 10))
        elif isinstance(thing, Biome):
            self.worlds.draw(thing, wide, high)
        elif isinstance(thing, EntityType):
            self.caption["text"] = f"{thing.entity_id}: a stand-in, {thing.height:g} blocks high"
            self._paint(scene.meadow(thing), (0, 0, wide, high))
        elif isinstance(thing, Particle):
            self.caption["text"] = f"{thing.particle_id}: {thing.count} at once"
            self._sparkle([thing], (0, 0, wide, high))
        elif isinstance(thing, StructurePiece):
            self.caption["text"] = f"{thing.piece_id}: {len(thing.blocks)} blocks"
            self._paint(scene.draw_blocks(scene.piece_blocks(thing), self.turns), (0, 0, wide, high))
        elif isinstance(thing, Structure):
            self._paint_village(thing.structure_id, (0, 0, wide, high))
        else:
            self._paint_mod(wide, high)

    def _seen(self, color: int) -> str:
        """A color of the world, the way the mod's color filter shows it."""
        look = self.project.color_filter
        return _hex(int.from_bytes(bytes(look.shade(tuple(color.to_bytes(3, "big")))), "big") if look else color)

    def _paint_mod(self, wide: int, high: int) -> None:
        """The village, with a mob and some particles in the corners."""
        project, small = self.project, (int(wide * 0.3), int(high * 0.32))
        if project.structures:
            self._paint_village(project.structures[0].structure_id, (0, 0, wide, high))
        else:
            self.caption["text"] = project.name
        star = scene.star_mob(project)
        if star:
            area = (10, high - small[1] - 10, 10 + small[0], high - 10)
            self._corner(area, star.entity_id)
            self._paint(scene.meadow(star), area)
        if project.particles:
            area = (wide - small[0] - 10, high - small[1] - 10, wide - 10, high - 10)
            self._corner(area, "", dark=True)
            self._sparkle(project.particles, area)
        if not (project.structures or star or project.particles):
            self.canvas.create_text(wide / 2, high / 2, text=f"{project.name} is empty.\nAdd a block or an item to begin.", justify="center",
                                    font=("Segoe UI", 16), fill="#33475a")

    def _corner(self, area: tuple, text: str, dark: bool = False) -> None:
        self.canvas.create_rectangle(*area, fill="#1c2230" if dark else "#d9e9f6", outline="#5b7288")
        self.canvas.create_text(area[0] + 8, area[1] + 6, text=text, anchor="nw", fill="#33475a", font=("Segoe UI", 9))

    def _paint_village(self, structure_id: str, area: tuple) -> None:
        made_from = structure_id, self.seed, self._changes()
        if self._village is None or self._village[0] != made_from:
            try:
                self._village = made_from, scene.village(self.project, structure_id, self.seed)
            except ValueError as error:  # something in the mod isn't right yet
                self._village = made_from, {}
                self.say(str(error), "error")
        self.caption["text"] = f"{structure_id}, as the world with seed {self.seed} gets it"
        self._paint(scene.draw_blocks(self._village[1], self.turns), area)

    def _changes(self) -> str:
        """Everything a village depends on, to know when to build it again."""
        p = self.project
        return repr((p.structures, p.structure_pieces, p.structure_pools, p.processor_lists, p.terrain))

    def _paint(self, shapes: list[scene.Shape], area: tuple) -> None:
        if not shapes:
            return
        x1, y1, x2, y2 = area
        xs = [x for s in shapes for x, _ in s.points]
        ys = [y for s in shapes for _, y in s.points]
        size = min((x2 - x1) * 0.92 / (max(xs) - min(xs)), (y2 - y1) * 0.88 / (max(ys) - min(ys)))
        right, down = (x1 + x2) / 2 - (min(xs) + max(xs)) / 2 * size, (y1 + y2) / 2 - (min(ys) + max(ys)) / 2 * size
        for shape in shapes:
            color = self._seen(shape.color)
            self.canvas.create_polygon(
                [v for x, y in shape.points for v in (x * size + right, y * size + down)], fill=color, outline=color if size < 5 else self._seen(scene.shade(shape.color, 0.93)))

    def _sparkle(self, particles: list[Particle], area: tuple) -> None:
        if (area[2] - area[0]) > self.canvas.winfo_width() * 0.9:
            self.canvas.create_rectangle(*area, fill="#1c2230", outline="")
        self._frames = [(p.particle_id, p.scale, ParticleEditor(self.session, p.particle_id).preview(seed=3, ground=None)) for p in particles]
        self._area, self._frame, self._spark = area, 0, self._spark % len(particles)

    def _tick(self) -> None:
        self.root.after(_TICK, self._tick)
        self._show_frame()

    def _show_frame(self) -> None:
        """One twentieth of a second of the particles, one kind after the other."""
        self.canvas.delete("spark")
        if not self._frames:
            return
        name, scale, frames = self._frames[self._spark]
        if self._frame >= min(len(frames), 70):
            self._frame, self._spark = 0, (self._spark + 1) % len(self._frames)
            return
        x1, y1, x2, y2 = self._area
        size = min(x2 - x1, y2 - y1) / 9
        half, seen = max(1.5, scale * size * 0.8), False
        for dot in frames[self._frame]:
            across, down = scene.project_point(dot.x, dot.y, dot.z)
            x, y = (x1 + x2) / 2 + across * size, y1 + (y2 - y1) * 0.55 + down * size
            if x1 + half < x < x2 - half and y1 + half < y < y2 - half:
                self.canvas.create_rectangle(x - half, y - half, x + half, y + half, fill=self._seen(_faded(dot.color, dot.alpha)), outline="", tags="spark")
                seen = seen or dot.alpha > 0.1
        self.canvas.create_text(x1 + 8, y1 + 6, text=name, anchor="nw", fill="#aeb9c9", font=("Segoe UI", 9), tags="spark")
        self._frame = self._frame + 1 if seen or self._frame < 10 else len(frames)  # don't wait at an empty box until the last one is gone


def _faded(color: int, alpha: float, behind: int = 0x1C2230) -> int:
    return sum(round((color >> s & 255) * alpha + (behind >> s & 255) * (1 - alpha)) << s for s in (16, 8, 0))


def check_window(folder: str | Path) -> list[str]:
    """Use the whole window the way a person would, and return what went wrong. This is how the built app gets tested."""
    folder = Path(folder)
    wrong: list[str] = []
    window = StudioWindow()
    window.root.report_callback_exception = lambda kind, error, trace: wrong.append("".join(traceback.format_exception(kind, error, trace)))

    def check(fine: bool, what: str) -> None:
        if not fine:
            wrong.append(what)

    def show(group: str, index: int) -> int:
        """Pick something, and return how many shapes its picture has."""
        window.tree.selection_set(f"{group}/{index}")
        window.root.update()
        check(window.shown == (group, index), f"picking {group}/{index}")
        check(bool(window.details.get_children()), f"properties of {group}/{index}")
        return len(window.canvas.find_all())

    def wait(milliseconds: int) -> None:
        done = tk.BooleanVar(window.root, False)
        window.root.after(milliseconds, lambda: done.set(True))
        window.root.wait_variable(done)

    try:
        wait(600)
        check(len(window.canvas.find_all()) > 2000, "the village of the first picture")
        check(len(window.canvas.find_withtag("spark")) > 5, "the sparkles of the first picture")
        blue = window.bar.winfo_children()[-1]
        check(blue.winfo_rootx() + blue.winfo_width() <= window.root.winfo_screenwidth(), "the whole Export button on this screen")
        gap = 0
        for _ in range(3 * 70):  # every kind has its turn, without its box staying empty
            window._show_frame()
            gap = 0 if len(window.canvas.find_withtag("spark")) > 1 else gap + 1
            check(gap < 6, f"an empty box of {window._frames[window._spark][0]}")
        for group in explorer.GROUPS.values():
            for i in range(len(getattr(window.project, group))):
                check(show(group, i) > 0, f"the picture of {group}/{i}")
        window.shown = None
        window.refresh()
        window.root.update()
        window.go_to_seed(EXAMPLE_SEED + 1)
        window.turn()
        _check_tools(window, folder, check, show)
        check(any("warning" in window.output.tag_names(f"{n}.0") for n in range(1, 40)) or bool(window.check()), "checking the test mod")
        for loader in sorted(EXPORTERS):
            path = window.export_to(loader, folder)
            check(path is not None and any(path.rglob("*.*")), f"exporting for {loader}")
        window.start_new("tiny", "Tiny mod")
        check(window.canvas.find_all() != (), "the picture of an empty mod")
        explorer.add_block(window.session, "ruby_ore", "ore")
        window._show_last("blocks")
        window.set_property("hardness", "4.5")
        explorer.add_item(window.session, "ruby_sword", "diamond_sword")
        window.refresh()
        window.undo()
        check(not window.project.items and window.project.blocks[0].hardness == 4.5, "undo")
        window.redo()
        window.save_file(folder / "tiny.json")
        window.open_file(folder / "tiny.json")
        check([b.block_id for b in window.project.blocks] + [i.item_id for i in window.project.items] == ["ruby_ore", "ruby_sword"], "saving and opening")
        check(not window.check(), "problems in the new mod")
        check(window.export_to("fabric", folder) is not None, "exporting the new mod")
        window.root.update()
    except Exception:
        wrong.append(traceback.format_exc())
    finally:
        window.root.destroy()
    return wrong


def _check_tools(window: StudioWindow, folder: Path, check, show) -> None:
    """Draw a texture, scrub through seeds, and change a server's settings."""
    paint, canvas = window.painter, window.canvas
    show("blocks", 0)
    check(len(canvas.find_withtag("cube")) > 500 and bool(paint.row.winfo_ismapped()), "the texture editor")

    def mouse(kind: str, x: int, y: int) -> None:
        left, top, size = paint._place
        canvas.event_generate(kind, x=int(left + (x + 0.5) * size), y=int(top + (y + 0.5) * size))
        window.root.update()

    before = paint.editor.texture
    paint.set_color("#ff0000")
    mouse("<Button-1>", 2, 3)
    mouse("<B1-Motion>", 6, 3)
    mouse("<ButtonRelease-1>", 6, 3)
    check([paint.editor.pick(x, 3) for x in range(2, 7)] == ["#ff0000"] * 5, "a stroke with the mouse")
    window.undo()
    check(paint.editor.texture == before, "undoing a stroke")
    for tool, x in (("Fill", 0), ("Line", 9), ("Erase", 4), ("Pick", 0)):
        paint.tool.set(tool)
        mouse("<Button-1>", x, 0)
        mouse("<ButtonRelease-1>", x, 9)
    check(paint.editor.pick(4, 0) == "#00000000", "the eraser")
    paint.tool.set("Pencil")
    paint.change(lambda e: e.start("ore", "#b0204a"))
    window.root.update()
    paint.pick_side("up")
    paint.change(lambda e: e.start("planks", "#00aa44"))
    top = window.thing.sides["up"]
    check(paint.editor.texture_id == f"block/{top}" and paint.sides["text"] == "Side: top", "a picture for the top alone")
    check(len({color for _, color in paint.editor.cube()}) > 20, "a block with two pictures")
    paint.forget_side()
    check("up" not in window.thing.sides and paint.side is None, "the usual picture again")

    explorer.add_look(window.session, "minecraft:stone", explorer.NEW_PICTURE)
    window._show_last("block_looks")
    check(paint.editor is not None and paint.editor.texture_id == "block/stone_look", "a new look for Minecraft's stone")
    window.shown = None
    window.refresh()
    window.use_colors("black and white")
    window.root.update()
    shown = {canvas.itemcget(i, "fill") for i in canvas.find_all() if canvas.type(i) == "polygon"}
    check(len(shown) > 5 and all(c[1:3] == c[3:5] == c[5:7] for c in shown), "a village in black and white")
    window.use_colors(None)
    (folder / "mine.fsh").write_text("#version 150\nvoid main() {}\n")
    window.add_shader(folder / "mine.fsh")
    window._show_last("shaders")
    check(any("void main" in canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text"), "the code of a shader")
    window.undo()
    show("entities", 0)
    window.draw_texture()
    window.root.update()
    check(paint.editor is not None and paint.editor.texture.width == 64, "a mob's texture")
    window.draw_texture()

    show("biomes", 0)
    check(bool(canvas.find_withtag("map")) and bool(window.worlds.row.winfo_ismapped()), "the map of the biomes")
    window.worlds.slider.set(77)
    window.root.after(200, window.root.quit)
    window.root.mainloop()
    check(window.seed == 77 and "seed 77" in window.caption["text"], "scrubbing through seeds")
    window.worlds.next_border()
    border = window.worlds.border
    check(border is not None and window.root.clipboard_get() == border.command, "the next border")

    server = folder / "server"
    (server / "mods").mkdir(parents=True, exist_ok=True)
    exported = export_project(window.project, "fabric", folder / "for a server")
    with zipfile.ZipFile(server / "mods" / "mod.jar", "w") as jar:
        for path in (exported / "src/main/resources").rglob("*.settings.json"):
            jar.write(path, path.relative_to(exported / "src/main/resources").as_posix())
    settings = ServerWindow(window.root, server)
    change = next(s for s in settings.settings.all() if s.kind == "bool")
    settings.set(change.section, change.key, "no" if change.value else "yes")
    window.root.update()
    check(settings.save() and not settings.settings.modified and settings.settings.path.exists(), "saving a server's settings")
    settings.close()


class _Ask(simpledialog.Dialog):
    """Asks for an ID and a template. ``answer`` is None when somebody changed their mind."""

    def __init__(self, parent: tk.Misc, title: str, templates: list[str]) -> None:
        self.templates, self.answer = templates, None
        super().__init__(parent, title)

    def body(self, frame: tk.Frame):
        tk.Label(frame, text="ID, such as ruby_ore:").grid(row=0, sticky="w")
        self.name = tk.Entry(frame, width=30)
        self.name.grid(row=1, pady=(0, 8))
        tk.Label(frame, text="Starts out like:").grid(row=2, sticky="w")
        self.template = ttk.Combobox(frame, values=self.templates, state="readonly", width=28)
        self.template.current(0)
        self.template.grid(row=3)
        return self.name

    def apply(self) -> None:
        if self.name.get().strip():
            self.answer = self.name.get().strip(), self.template.get()
