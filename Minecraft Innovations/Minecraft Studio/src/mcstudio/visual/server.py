"""Settings for server owners: change what a mod does on a server, without code and without the mod's project.

::

    server = ServerFolder("C:/my-server")
    server.mods()                                   # every mod in there that came from the Studio and has settings
    settings = server.settings("magic")
    settings.set("mining", "ore_chance", "12")      # says no to anything that the mod wouldn't take
    settings.changes()                              # what is different from the server now
    settings.save()                                 # keeps a copy of the old file next to it

To try something out first, open a test server the same way, and ``settings.save_to(real_server)`` when it is good.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from mcstudio.codegen.settings import FOLDER, config_file, settings_info
from mcstudio.model.config import ConfigEntry, ModConfig
from mcstudio.model.project import ModProject

try:
    import tomllib
except ImportError:  # Python 3.10. Without it nothing checks the parts of a file that we don't use
    tomllib = None

_TEXT = r"""(?:"(?:[^"\\]|\\.)*"|'[^']*')"""  # a text in a TOML file
Value = bool | int | float | str
_NUMBERS = {"int": (-(2**31), 2**31 - 1), "float": (-math.inf, math.inf)}


@dataclass(frozen=True)
class Setting:
    """One thing that can be changed."""
    section: str
    key: str
    kind: str  # "bool", "int", "float" or "string"
    value: Value
    default: Value
    comment: str = ""
    lowest: int | float | None = None
    highest: int | float | None = None

    @property
    def changed(self) -> bool:
        """Whether it is different from what the mod comes with."""
        return self.value != self.default

    @property
    def limits(self) -> str:
        if self.lowest is None and self.highest is None:
            return ""
        if self.lowest is None:
            return f"at most {self.highest}"
        return f"at least {self.lowest}" if self.highest is None else f"{self.lowest} to {self.highest}"


class ServerFolder:
    """A server, or any other game folder with ``mods`` and ``config`` in it."""

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)
        if not self.folder.is_dir():
            raise ValueError(f"There is no folder {self.folder}")
        self._mods = {info["mod_id"]: info for info in self._look()}

    def mods(self) -> dict[str, str]:
        """The mods whose settings can be changed here: ID and name."""
        return {mod_id: info["name"] for mod_id, info in sorted(self._mods.items())}

    def settings(self, mod_id: str) -> ServerSettings:
        if mod_id not in self._mods:
            known = ", ".join(self.mods()) or "none"
            raise ValueError(f"There is no mod {mod_id!r} with settings from the Studio in {self.folder}. Found: {known}")
        info = self._mods[mod_id]
        return ServerSettings(self.folder / "config" / info["file"], info["name"], ModConfig.from_dict(info["config"]))

    def _look(self):
        for jar in sorted(self.folder.glob("mods/*.jar")):
            try:
                with zipfile.ZipFile(jar) as inside:
                    for name in inside.namelist():
                        if name.startswith(f"{FOLDER}/") and name.endswith(".settings.json") and inside.getinfo(name).file_size < 5_000_000:
                            info = json.loads(inside.read(name))
                            if _is_info(info):
                                yield info
            except (zipfile.BadZipFile, OSError, ValueError, KeyError, RuntimeError):
                continue  # not a mod that we can read. The game will tell what is wrong with it


def _is_info(info) -> bool:
    """A jar can hold anything. The file it names has to stay in the config folder."""
    return (
        isinstance(info, dict) and isinstance(info.get("config"), dict) and all(isinstance(info.get(k), str) for k in ("mod_id", "name", "file"))
        and info["file"] in (f"{info['mod_id']}.json", f"{info['mod_id']}-common.toml") and re.fullmatch(r"[a-z][a-z0-9_]{1,63}", info["mod_id"]) is not None
    )


class ServerSettings:
    """The settings of one mod in one file. Nothing is written before ``save``."""

    def __init__(self, path: str | Path, name: str, config: ModConfig) -> None:
        self.path, self.name, self.config = Path(path), name, config
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self.ignored: list[str] = []  # what the file has, but the mod wouldn't take
        self._saved = self._read()
        self._values = dict(self._saved)

    @classmethod
    def for_project(cls, project: ModProject, loader: str, server: str | Path) -> ServerSettings:
        """For whoever has the project itself: works before the mod was ever built."""
        if not project.config:
            raise ValueError(f"{project.name} has no settings")
        info = settings_info(project.mod_id, project.name, loader, project.config)
        return cls(Path(server) / "config" / config_file(project.mod_id, loader), info["name"], project.config)

    # --- Looking ---

    def all(self) -> list[Setting]:
        """Everything that can be changed, in the mod's own order."""
        return [
            Setting(s.name, e.key, e.value_type, self._values[s.name, e.key], e.default, e.comment, e.min_value, e.max_value)
            for s in self.config.sections for e in s.entries
        ]

    def get(self, section: str, key: str) -> Setting:
        self._entry(section, key)
        return next(s for s in self.all() if (s.section, s.key) == (section, key))

    def changes(self) -> list[str]:
        """What saving would change in the file."""
        return [f"{s}.{k}: {_show(self._saved[s, k])} -> {_show(v)}" for (s, k), v in self._values.items() if not _same(v, self._saved[s, k])]

    @property
    def modified(self) -> bool:
        return bool(self.changes())

    # --- Changing ---

    def set(self, section: str, key: str, value: Value) -> None:
        """Change one setting. Text is fine for every kind: ``"12"``, ``"0.5"``, ``"yes"``."""
        entry = self._entry(section, key)
        self._step({(section, key): _fitting(entry, value)})

    def reset(self, section: str | None = None, key: str | None = None) -> None:
        """Back to what the mod comes with: one setting, a section, or everything."""
        chosen = {(s.name, e.key): e.default for s in self.config.sections for e in s.entries if section in (None, s.name) and key in (None, e.key)}
        if not chosen:
            raise ValueError(f"The mod has no setting {'.'.join(filter(None, (section, key)))}")
        self._step(chosen)

    def undo(self) -> bool:
        return self._move(self._undo, self._redo)

    def redo(self) -> bool:
        return self._move(self._redo, self._undo)

    # --- Saving ---

    def save(self) -> Path:
        """Write the file. Everything in it that isn't a setting of this mod stays the way it is."""
        self._write(self.path)
        self._saved = dict(self._values)
        return self.path

    def save_to(self, server: str | Path) -> Path:
        """Give another server the same settings, for example the real one after a try on a test server."""
        path = Path(server) / "config" / self.path.name
        if not Path(server).is_dir():
            raise ValueError(f"There is no folder {server}")
        self._write(path)
        return path

    # --- Inside ---

    def _entry(self, section: str, key: str) -> ConfigEntry:
        found = next((e for s in self.config.sections if s.name == section for e in s.entries if e.key == key), None)
        if found is None:
            raise ValueError(f"The mod has no setting {section}.{key}")
        return found

    def _step(self, new: dict) -> None:
        if all(_same(self._values[k], v) for k, v in new.items()):
            return
        self._undo.append(dict(self._values))
        self._redo.clear()
        self._values |= new

    def _move(self, source: list[dict], target: list[dict]) -> bool:
        if not source:
            return False
        target.append(self._values)
        self._values = source.pop()
        return True

    def _read(self) -> dict[tuple[str, str], Value]:
        data = _load(self.path)
        found = {}
        for section in self.config.sections:
            inside = data
            for part in _parts(self.path, section.name):
                inside = inside.get(part) if isinstance(inside, dict) else None
            for entry in section.entries:
                value = inside.get(entry.key) if isinstance(inside, dict) else None
                try:
                    found[section.name, entry.key] = entry.default if value is None else _fitting(entry, value)
                except ValueError as error:
                    self.ignored.append(f"{section.name}.{error}")
                    found[section.name, entry.key] = entry.default
        return found

    def _write(self, path: Path) -> None:
        data = _load(path)  # says no before anything gets lost
        old = path.read_text("utf-8-sig") if path.exists() else ""
        if path.suffix == ".toml":
            text = _write_toml(old, self.config, self._values)
            _read_toml(text)  # never leave a file behind that the game can't read
        else:
            for (section, key), value in self._values.items():
                if not isinstance(data.get(section), dict):
                    data[section] = {}
                data[section][key] = value
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if text == old:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        if old:
            shutil.copyfile(path, path.with_name(path.name + ".old"))
        fresh = path.with_name(path.name + ".new")
        fresh.write_text(text, encoding="utf-8")
        fresh.replace(path)  # in one go, so that a running server never reads half a file


def _parts(path: Path, section: str) -> list[str]:
    """A dot in a section's name makes a section inside of a section in TOML, because Forge splits it there."""
    return section.split(".") if path.suffix == ".toml" else [section]


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text("utf-8-sig")
    try:
        data = _read_toml(text) if path.suffix == ".toml" else json.loads(text)
    except ValueError as error:
        raise ValueError(f"{path} can't be read ({error}). Fix it or move it away first, so that nothing in it gets lost") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path} isn't a settings file")
    return data


def _fitting(entry: ConfigEntry, value: Value) -> Value:
    """The value the way the mod takes it. Says no to everything else."""
    kind, text = entry.value_type, value.strip() if isinstance(value, str) else None
    if kind == "string":
        if not isinstance(value, str):
            raise ValueError(f"{entry.key} has to be text, got {_show(value)}")
        return value
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if text is not None and text.lower() in ("true", "yes", "on", "false", "no", "off"):
            return text.lower() in ("true", "yes", "on")
        raise ValueError(f"{entry.key} is either true or false, got {_show(value)}")
    try:
        if isinstance(value, bool):
            raise ValueError
        number = (int if kind == "int" else float)(text if text is not None else value)
        if kind == "int" and text is None and number != value or not math.isfinite(number):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{entry.key} has to be a {'whole ' if kind == 'int' else ''}number, got {_show(value)}") from None
    lowest, highest = (limit if own is None else own for own, limit in zip((entry.min_value, entry.max_value), _NUMBERS[kind]))
    if not lowest <= number <= highest:
        raise ValueError(f"{entry.key} goes from {lowest} to {highest}, got {number}")
    return number


def _same(a: Value, b: Value) -> bool:
    return type(a) is type(b) and a == b


def _show(value: Value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _write_toml(text: str, config: ModConfig, values: dict[tuple[str, str], Value]) -> str:
    """Change the values in a TOML file the way Forge writes it. Comments, order and everything else stay."""
    lines = text.splitlines()
    at, seen = _find(lines)
    added: dict[tuple, list[str]] = {}
    for part in config.sections:
        for entry in part.entries:
            place, value = tuple(part.name.split(".")), _toml(values[part.name, entry.key])
            if (*place, entry.key) in at:
                number, start, end = at[(*place, entry.key)]
                lines[number] = lines[number][:start] + value + lines[number][end:]
            else:
                added.setdefault(place, []).extend([*(f"\t#{c}" for c in entry.comment.splitlines()), f"\t{_name(entry.key)} = {value}"])
    # From the end to the start, so that the numbers of the lines before stay right
    for place, new in sorted(added.items(), key=lambda kv: -seen.get(kv[0], -1)):
        if place in seen:
            lines[seen[place] + 1:seen[place] + 1] = new
    for place, new in added.items():
        if place not in seen:
            lines += ["", f"[{'.'.join(map(_name, place))}]", *new]
    return "\n".join(lines).lstrip("\n") + "\n"


def _find(lines: list[str]) -> tuple[dict[tuple, tuple[int, int, int]], dict[tuple, int]]:
    """Where every value is: its line, start and end. And the last line of every section."""
    at, seen, section = {}, {}, ()
    for number, line in enumerate(lines):
        if head := re.fullmatch(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?", line):
            section = tuple(_names(head[1]))
            seen[section] = number
        elif pair := re.match(rf"\s*({_TEXT}|[\w-]+)\s*=\s*({_TEXT}|[^#]*[^#\s])", line):
            at[(*section, _names(pair[1])[0])] = number, *pair.span(2)
            seen[section] = number
    return at, seen


def _read_toml(text: str) -> dict:
    """The plain values in a TOML file: text, numbers, true and false. Lists and dates aren't settings of the Studio's mods."""
    if tomllib:
        tomllib.loads(text)
    lines, data = text.splitlines(), {}
    for place, (number, start, end) in _find(lines)[0].items():
        value = lines[number][start:end]
        inside = data
        for part in place[:-1]:
            inside = inside.setdefault(part, {})
        if value[0] in "\"'":
            inside[place[-1]] = _names(value)[0] if len(value) > 2 else ""
        elif value in ("true", "false"):
            inside[place[-1]] = value == "true"
        elif re.fullmatch(r"[+-]?[\d_]+", value):
            inside[place[-1]] = int(value.replace("_", ""))
        elif re.fullmatch(r"[+-]?[\d_.]+(?:[eE][+-]?\d+)?", value):
            inside[place[-1]] = float(value.replace("_", ""))
    return data


def _names(text: str) -> list[str]:
    """The parts of a TOML name, without their quotes."""
    found = re.findall(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'|([\w-]+)", text)
    return [_unescape(a) if a else b or c for a, b, c in found]


def _unescape(text: str) -> str:
    return re.sub(r"\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|.)", lambda m: chr(int(m[1][1:], 16)) if m[1][0] in "uU" else {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}.get(m[1], m[1]), text)


def _name(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-z0-9_-]+", text) else json.dumps(text)


def _toml(value: Value) -> str:
    if isinstance(value, float):
        return repr(value) if "." in repr(value) or "e" in repr(value) else f"{value}.0"
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
