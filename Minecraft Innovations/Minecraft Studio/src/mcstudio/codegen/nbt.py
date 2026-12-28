"""Minecraft's own file format for structures and saved blocks.

Python has fewer kinds of numbers than Minecraft. Where the kind matters, a value is written as a dict that names it, such
as ``{"$byte": 1}`` or ``{"$int_array": [0, 0]}``, so it can also be saved in a project.
"""

from __future__ import annotations

import gzip
import struct

_NUMBERS = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
_ARRAYS = {7: 1, 11: 3, 12: 4}  # lists that say up front what they hold
_KINDS = {"$byte": 1, "$short": 2, "$long": 4, "$float": 5, "$byte_array": 7, "$int_array": 11, "$long_array": 12}
_KIND_NAMES = {tag: name for name, tag in _KINDS.items()}


def write_nbt(data: dict) -> bytes:
    """Whole numbers become ints or longs, numbers with a point become doubles, and true and false become bytes."""
    # The time stamp is left out, so the same project always gives the same file
    return gzip.compress(b"\x0a\x00\x00" + _payload(data), mtime=0)


def _text(text: str) -> bytes:
    # Java writes characters past U+FFFF as two halves, and never a zero byte
    halves = text.encode("utf-16-be", "surrogatepass")
    units = (chr(halves[i] << 8 | halves[i + 1]) for i in range(0, len(halves), 2))
    data = "".join(units).encode("utf-8", "surrogatepass").replace(b"\0", b"\xc0\x80")
    if len(data) > 65535:
        raise ValueError("Minecraft can't save a text this long")
    return struct.pack(">H", len(data)) + data


def _kind(value) -> str | None:
    """The kind that ``{"$byte": 1}`` and the like name."""
    return next((k for k in value if k in _KINDS), None) if isinstance(value, dict) and len(value) == 1 else None


def _tag(value) -> int:
    if kind := _kind(value):
        return _KINDS[kind]
    if isinstance(value, bool):
        return 1
    if isinstance(value, int):
        return 3 if -(2**31) <= value < 2**31 else 4
    for kind, tag in ((float, 6), (str, 8), ((list, tuple), 9), (dict, 10)):
        if isinstance(value, kind):
            return tag
    raise ValueError(f"Minecraft can't save {value!r}")


def _payload(value, tag: int | None = None) -> bytes:
    tag = tag or _tag(value)
    if kind := _kind(value):
        value = value[kind]
    if tag in _ARRAYS:
        if not isinstance(value, (list, tuple)):
            raise ValueError(f"{kind} needs a list of numbers, got {value!r}")
        return struct.pack(">i", len(value)) + b"".join(_payload(v, _ARRAYS[tag]) for v in value)
    if tag in _NUMBERS:
        try:
            return struct.pack(_NUMBERS[tag], value)
        except struct.error:
            raise ValueError(f"{value!r} isn't a number that fits here") from None
    if tag == 8:
        return _text(value)
    if tag == 9:
        tags = {_tag(v) for v in value}
        if len(tags) > 1:
            if not tags <= {3, 4, 6}:
                raise ValueError("Everything in a saved list has to be of the same kind")
            tags = {max(tags)}
        kind = tags.pop() if tags else 0
        return struct.pack(">bi", kind, len(value)) + b"".join(_payload(v, kind) for v in value)
    return b"".join(bytes([_tag(v)]) + _text(k) + _payload(v) for k, v in value.items()) + b"\x00"


def read_nbt(data: bytes) -> dict:
    """Read a file, packed or not. Writing the result gives every value the kind it had."""
    try:
        data = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
        if data[:1] != b"\x0a":
            raise ValueError
        value, _ = _read(data, 3 + struct.unpack_from(">H", data, 1)[0], 10)
    except (ValueError, OSError, EOFError, struct.error, IndexError, RecursionError):
        raise ValueError("This isn't one of Minecraft's NBT files") from None
    return value


def _read_text(data: bytes, at: int) -> tuple[str, int]:
    end = at + 2 + struct.unpack_from(">H", data, at)[0]
    text = data[at + 2:end].replace(b"\xc0\x80", b"\0").decode("utf-8", "surrogatepass")
    return text.encode("utf-16-be", "surrogatepass").decode("utf-16-be", "replace"), end


def _read(data: bytes, at: int, tag: int):
    if tag in _KIND_NAMES:
        value, at = _read_plain(data, at, tag)
        # Numbers too big for an int are longs without being told
        return (value if tag == 4 and _tag(value) == 4 else {_KIND_NAMES[tag]: value}), at
    return _read_plain(data, at, tag)


def _read_plain(data: bytes, at: int, tag: int):
    if tag in _NUMBERS:
        return struct.unpack_from(_NUMBERS[tag], data, at)[0], at + struct.calcsize(_NUMBERS[tag])
    if tag == 8:
        return _read_text(data, at)
    if tag in _ARRAYS or tag == 9:
        inside = _ARRAYS.get(tag)
        if inside is None:
            inside, at = data[at], at + 1
        count, at, values = struct.unpack_from(">i", data, at)[0], at + 4, []
        if inside == 0:
            return [], at
        for _ in range(count):
            value, at = (_read if tag == 9 else _read_plain)(data, at, inside)
            values.append(value)
        return values, at
    if tag != 10:
        raise ValueError
    result = {}
    while (inside := data[at]) != 0:
        name, at = _read_text(data, at + 1)
        result[name], at = _read(data, at, inside)
    return result, at + 1
