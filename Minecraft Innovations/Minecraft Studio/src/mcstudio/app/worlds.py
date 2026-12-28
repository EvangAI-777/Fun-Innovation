"""The row for scrubbing through seeds, and the map of the mod's biomes."""

from __future__ import annotations

import tkinter as tk
from tkinter import simpledialog, ttk

from mcstudio.model.worldgen import Biome
from mcstudio.png import write_png
from mcstudio.visual.seeds import Border, SeedScrubber, WorldPreview, seed_number

MOST = 500  # how far the slider goes. Any other seed can be typed
_CELLS, _STEP = 48, 24  # the map: 48x48 spots, 24 blocks apart
_COLORS = ("#6fae5a", "#d9c27a", "#5b8fc9", "#b56fb0", "#d97f4a", "#7fcfc0", "#8d7f6a", "#e3e3e8", "#c94f5b", "#4f6b3f")


class Worlds:
    def __init__(self, window, parent: tk.Misc) -> None:
        self.window, self.center = window, (0, 0)
        self.border: Border | None = None
        self._borders = None
        self._world: tuple | None = None
        self._photo: tk.PhotoImage | None = None
        self._waiting: str | None = None
        self.row = row = ttk.Frame(parent, padding=(6, 4))
        self.seed_button = ttk.Button(row, text="Seed 0", command=self.type_seed)
        self.seed_button.pack(side="left", padx=2)
        self.slider = tk.Scale(row, from_=0, to=MOST, orient="horizontal", showvalue=False, command=self._slid, bg="#474d56", troughcolor="#1b1d21",
                               activebackground="#3c8dde", highlightthickness=0, bd=0, relief="flat", sliderrelief="flat")
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        self.find_button = ttk.Button(row, text="Find this biome", command=self.find)
        self.next_button = ttk.Button(row, text="Next border", command=self.next_border)

    # --- Seeds ---

    def show_seed(self, biome: bool) -> None:
        """Keep the row in step with the window."""
        seed = self.window.seed
        self.seed_button["text"] = f"Seed {seed}"
        if 0 <= seed <= MOST and self.slider.get() != seed:
            self.slider.set(seed)
        for button in (self.next_button, self.find_button):
            button.pack(side="right", padx=2) if biome else button.pack_forget()

    def _slid(self, value: str) -> None:
        seed = int(value)
        if seed == self.window.seed or not 0 <= self.window.seed <= MOST and seed in (0, MOST):
            return
        self.window.seed = seed
        self.seed_button["text"] = f"Seed {seed}"
        if self._waiting:
            self.window.root.after_cancel(self._waiting)
        self._waiting = self.window.root.after(30, self._stopped)  # only draw where the slider rests for a moment

    def _stopped(self) -> None:
        self._waiting = None
        self.window.draw()

    def type_seed(self) -> None:
        text = simpledialog.askstring("Seed", "Any number or text, like in Minecraft:", initialvalue=str(self.window.seed), parent=self.window.root)
        if text is not None:
            self.window._try(lambda: self.window.go_to_seed(seed_number(text)))

    # --- The map ---

    @property
    def world(self) -> WorldPreview:
        made_from = self.window.seed, repr((self.window.project.biomes, self.window.project.terrain))
        if self._world is None or self._world[0] != made_from:
            self._world = made_from, SeedScrubber(self.window.session).world(self.window.seed)
            self.center, self.border, self._borders = (0, 0), None, None
        return self._world[1]

    def next_border(self) -> None:
        """Go to where one biome turns into another, and put the command that takes a player there on the clipboard."""
        world = self.world
        if self._borders is None:
            self._borders = world.borders()
        self.border = next(self._borders, None)
        if self.border is None:
            self._borders = None
            self.window.say("There is no other border within 8192 blocks. Try another seed.")
            return
        self.center = self.border.x, self.border.z
        self.window.root.clipboard_clear()
        self.window.root.clipboard_append(self.border.command)
        self.window.say(f"{self.border.here} turns into {self.border.there}. In a world with seed {world.seed}, this command is on your clipboard: {self.border.command}")
        self.window.draw()

    def find(self) -> None:
        biome = self.window.thing.biome_id
        found = SeedScrubber(self.window.session).find(biome, first=max(0, self.window.seed + 1), tries=60)
        if found is None:
            self.window.say(f"The next 60 seeds have no {biome} within 256 blocks of the middle.")
            return
        self.window.go_to_seed(found.seed)
        self.window.say(f"Seed {found.seed} has {biome} at {', '.join(map(str, found.nearest(biome)))}.")

    def draw(self, biome: Biome, wide: int, high: int) -> None:
        world, canvas = self.world, self.window.canvas
        names = [b.biome_id for b in self.window.project.biomes]
        colors = {name: _COLORS[i % len(_COLORS)] for i, name in enumerate(names)}
        rows = world.biome_map(*self.center, _CELLS, _STEP)
        pixels = b"".join(bytes.fromhex(colors[name][1:]) + b"\xff" for row in rows for name in row)
        size = max(1, int(min(wide - 200, high - 30) / _CELLS))
        self._photo = tk.PhotoImage(master=self.window.root, data=write_png(_CELLS, _CELLS, pixels)).zoom(size)
        left, top = 14, max(14, (high - size * _CELLS) // 2)
        canvas.create_rectangle(0, 0, wide, high, fill="#23262b", outline="")
        canvas.create_image(left, top, image=self._photo, anchor="nw", tags="map")
        self._mark(left + size * _CELLS / 2, top + size * _CELLS / 2, f"{self.center[0]}, {self.center[1]}" if self.border else "0, 0")
        count, x = {name: 0 for name in names}, left + size * _CELLS + 16
        for row in rows:
            for name in row:
                count[name] += 1
        for i, name in enumerate(sorted(names, key=lambda n: -count[n])[:max(1, (high - 40) // 26)]):
            y = top + i * 26
            canvas.create_rectangle(x, y, x + 16, y + 16, fill=colors[name], outline="white" if name == biome.biome_id else "")
            canvas.create_text(x + 24, y + 8, text=f"{name}  {count[name] * 100 / _CELLS ** 2:.0f}%", anchor="w", fill="#e6e8ea",
                               font=("Segoe UI", 10, "bold" if name == biome.biome_id else "normal"))
        guess = "" if world.exact else ". Some biomes differ in depth, so this map is a guess"
        self.window.caption["text"] = f"{_CELLS * _STEP} blocks of the mod's dimension, in the world with seed {world.seed}{guess}"

    def _mark(self, x: float, y: float, text: str) -> None:
        for wide, color in ((4, "black"), (2, "white")):
            self.window.canvas.create_line(x - 9, y, x + 9, y, width=wide, fill=color)
            self.window.canvas.create_line(x, y - 9, x, y + 9, width=wide, fill=color)
        self.window.canvas.create_text(x + 1, y + 21, text=text, fill="black", font=("Segoe UI", 10, "bold"))
        self.window.canvas.create_text(x, y + 20, text=text, fill="white", font=("Segoe UI", 10, "bold"))
