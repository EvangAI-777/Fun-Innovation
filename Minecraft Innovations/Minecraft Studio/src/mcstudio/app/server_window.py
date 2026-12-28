"""The window for server owners: the settings of the mods on a server, without any of the mod's own parts."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from mcstudio.visual.server import ServerFolder, ServerSettings, Setting


class ServerWindow:
    def __init__(self, parent: tk.Misc, folder: str | Path) -> None:
        self.server = ServerFolder(folder)
        self.names = self.server.mods()
        if not self.names:
            raise ValueError(f"There are no mods with settings from the Studio in {folder}. It has to be the folder that has the server's mods folder in it.")
        self.settings: ServerSettings | None = None
        self.top = top = tk.Toplevel(parent, bg="#25282d")
        top.title(f"Settings of {Path(folder).name}")
        top.geometry("820x520")
        top.protocol("WM_DELETE_WINDOW", self.close)
        bar = ttk.Frame(top, padding=6)
        bar.pack(fill="x")
        self.mods = tk.StringVar(top)
        self.choice = ttk.Menubutton(bar, textvariable=self.mods)
        menu = tk.Menu(self.choice, tearoff=False)
        for mod_id in self.names:
            menu.add_command(label=self.names[mod_id], command=lambda m=mod_id: self.pick(m))
        self.choice["menu"] = menu
        self.choice.pack(side="left", padx=2)
        self.buttons = {}
        for name, action in (("Undo", self.undo), ("Redo", self.redo), ("Reset", self.reset), ("Reset all", self.reset_all)):
            self.buttons[name] = ttk.Button(bar, text=name, command=action)
            self.buttons[name].pack(side="left", padx=2)
        self.buttons["Save"] = ttk.Button(bar, text="Save", command=self.save)
        self.buttons["Save to another server..."] = ttk.Button(bar, text="Save to another server...", command=self.save_to)
        self.buttons["Save"].pack(side="right", padx=2)
        self.buttons["Save to another server..."].pack(side="right", padx=2)
        self.note = ttk.Label(top, padding=(8, 4), wraplength=800)
        self.note.pack(side="bottom", fill="x")
        self.list = ttk.Treeview(top, columns=("value", "about"), selectmode="browse")
        for column, text, wide in (("#0", "Setting", 200), ("value", "Double-click to change", 160), ("about", "What it does", 420)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=wide)
        self.list.tag_configure("changed", foreground="#e3b341")
        self.list.pack(fill="both", expand=True)
        self.list.bind("<Double-1>", self._edit)
        self.pick(next(iter(self.names)))

    # --- Looking ---

    def pick(self, mod_id: str) -> None:
        if not self._may_leave():
            return
        try:
            self.settings = self.server.settings(mod_id)
        except (OSError, ValueError) as error:
            self.settings = None
            self.note["text"] = str(error)
        else:
            self.note["text"] = ("The mod ignores this in its file: " + "; ".join(self.settings.ignored) if self.settings.ignored
                                 else f"{self.settings.path}. Nothing changes before you save.")
        self.mods.set(self.names[mod_id])
        self.refresh()

    def refresh(self) -> None:
        picked, self.rows = self.list.selection(), {}
        self.list.delete(*self.list.get_children())
        for setting in self.settings.all() if self.settings else ():
            if not self.list.exists(section := f"section {setting.section}"):
                self.list.insert("", "end", section, text=setting.section, open=True, values=("", next(s.comment for s in self.settings.config.sections if s.name == setting.section)))
            row = self.list.insert(section, "end", f"{setting.section}.{setting.key}", text=setting.key, tags=("changed",) if setting.changed else (),
                                   values=(_text(setting), self._about(setting)))
            self.rows[row] = setting
        if picked and self.list.exists(picked[0]):
            self.list.selection_set(picked[0])
        self.buttons["Save"].state(["!disabled" if self.settings and self.settings.modified else "disabled"])

    @staticmethod
    def _about(setting: Setting) -> str:
        parts = setting.comment.replace("\n", " "), setting.limits, setting.changed and f"comes with {setting.default}"
        return ". ".join(filter(None, parts))

    # --- Changing ---

    def set(self, section: str, key: str, text: str) -> None:
        self._try(lambda: self.settings.set(section, key, text))

    def _edit(self, event) -> None:
        setting = self.rows.get(self.list.identify_row(event.y))
        if setting is None:
            return
        if setting.kind == "bool":
            self.set(setting.section, setting.key, "no" if setting.value else "yes")
            return
        about = f"{setting.key}" + (f" ({setting.limits})" if setting.limits else "") + ":"
        text = simpledialog.askstring("Setting", about, initialvalue=str(setting.value), parent=self.top)
        if text is not None:
            self.set(setting.section, setting.key, text)

    def undo(self) -> None:
        self._try(lambda: self.settings.undo())

    def redo(self) -> None:
        self._try(lambda: self.settings.redo())

    def reset(self) -> None:
        if setting := self.rows.get(next(iter(self.list.selection()), None)):
            self._try(lambda: self.settings.reset(setting.section, setting.key))

    def reset_all(self) -> None:
        self._try(lambda: self.settings.reset())

    def save(self) -> bool:
        return self._try(lambda: self._saved(self.settings.save()))

    def save_to(self) -> None:
        if folder := filedialog.askdirectory(title="The other server's folder", parent=self.top):
            self._try(lambda: self._saved(self.settings.save_to(folder)))

    def _saved(self, path: Path) -> None:
        self.note["text"] = f"Saved {path}. On a server that runs, /reload or a restart makes it count."

    def _try(self, action) -> bool:
        if self.settings is None:
            return False
        try:
            action()
        except (OSError, ValueError) as error:
            messagebox.showerror("Minecraft Studio", str(error), parent=self.top)
            return False
        self.refresh()
        return True

    def _may_leave(self) -> bool:
        if not (self.settings and self.settings.modified):
            return True
        answer = messagebox.askyesnocancel("Minecraft Studio", "Save the changes first?", parent=self.top)
        return answer is not None and (not answer or self.save())

    def close(self) -> None:
        if self._may_leave():
            self.top.destroy()


def _text(setting: Setting) -> str:
    return ("yes" if setting.value else "no") if setting.kind == "bool" else str(setting.value)
