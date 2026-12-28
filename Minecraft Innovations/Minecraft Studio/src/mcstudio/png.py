"""Reads and writes PNG pictures with nothing but Python itself."""

from __future__ import annotations

import struct
import zlib

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # gray, color, palette, gray with alpha, color with alpha


def write_png(width: int, height: int, pixels: bytes) -> bytes:
    """``pixels`` are red, green, blue and alpha for each one, row by row."""
    if len(pixels) != width * height * 4:
        raise ValueError(f"{width}x{height} needs {width * height * 4} bytes, got {len(pixels)}")

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\0" + pixels[y * width * 4:(y + 1) * width * 4] for y in range(height))
    return _SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def read_png(data: bytes, largest: int = 1024) -> tuple[int, int, bytes]:
    """Width, height and the pixels, like ``write_png`` takes them. Knows every kind of PNG except interlaced ones."""
    if not data.startswith(_SIGNATURE):
        raise ValueError("This isn't a PNG picture")
    try:
        return _read(data, largest)
    except (struct.error, zlib.error, IndexError, KeyError) as error:
        raise ValueError(f"This PNG picture is damaged ({error})") from error


def _read(data: bytes, largest: int) -> tuple[int, int, bytes]:
    at, header, packed, palette, clear = 8, None, b"", b"", b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body, at = data[at + 8:at + 8 + size], at + size + 12
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            clear = body
        elif kind == b"IDAT":
            packed += body
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("This PNG picture is damaged (it doesn't say how big it is)")
    width, height, depth, color, _, _, interlaced = header
    if interlaced:
        raise ValueError("This PNG picture is interlaced. Save it again without that")
    if not (1 <= width <= largest and 1 <= height <= largest):
        raise ValueError(f"The picture is {width}x{height}. At most {largest}x{largest} fits")
    channels = _CHANNELS[color]
    length, step = (width * channels * depth + 7) // 8, max(1, channels * depth // 8)
    raw = zlib.decompressobj().decompress(packed, (length + 1) * height)
    if len(raw) < (length + 1) * height:
        raise ValueError("This PNG picture is damaged (the end is missing)")

    out, above = bytearray(), bytearray(length)
    for y in range(height):
        kind, row = raw[y * (length + 1)], bytearray(raw[y * (length + 1) + 1:(y + 1) * (length + 1)])
        _unfilter(kind, row, above, step)
        above = row
        for x in range(width):
            values = _values(row, x, channels, depth)
            out += _pixel(color, depth, values, palette, clear)
    return width, height, bytes(out)


def _unfilter(kind: int, row: bytearray, above: bytearray, step: int) -> None:
    if not kind:
        return
    for i in range(len(row)):
        left, up, corner = row[i - step] if i >= step else 0, above[i], above[i - step] if i >= step else 0
        if kind == 1:
            guess = left
        elif kind == 2:
            guess = up
        elif kind == 3:
            guess = (left + up) // 2
        elif kind == 4:
            middle = left + up - corner
            guess = min((left, up, corner), key=lambda v: abs(middle - v))
        else:
            raise ValueError(f"This PNG picture is damaged (there is no filter {kind})")
        row[i] = row[i] + guess & 255


def _values(row: bytearray, x: int, channels: int, depth: int) -> list[int]:
    if depth == 8:
        return list(row[x * channels:(x + 1) * channels])
    if depth == 16:
        return [int.from_bytes(row[(x * channels + c) * 2:(x * channels + c) * 2 + 2], "big") for c in range(channels)]
    return [row[x * depth // 8] >> (8 - depth - x * depth % 8) & (1 << depth) - 1]


def _pixel(color: int, depth: int, values: list[int], palette: bytes, clear: bytes) -> bytes:
    if color == 3:
        i = values[0]
        if len(palette) < i * 3 + 3:
            raise IndexError("a color that isn't in its palette")
        return palette[i * 3:i * 3 + 3] + bytes([clear[i] if i < len(clear) else 255])
    top, solid = (1 << depth) - 1, 255
    if color in (4, 6):
        solid = values.pop() * 255 // top
    elif clear and values == [int.from_bytes(clear[c:c + 2], "big") for c in range(0, len(clear), 2)]:
        solid = 0
    seen = [v * 255 // top for v in values]
    return bytes((seen * 3 if len(seen) == 1 else seen) + [solid])
