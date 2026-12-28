"""Draws the chicken for mcstudio.exe and its window. Only needed after a change to the chicken: python packaging/draw_icon.py"""

import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "src"))

from mcstudio.app.scene import CHICKEN, draw  # noqa: E402

_SKY = 0x8CC4EC
_FINE = 4  # every pixel is the average of 4 x 4 spots


def _inside(points, x: float, y: float) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(points, [*points[1:], points[0]]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _on_the_sky(x: float, y: float) -> bool:
    """Whether a spot of the picture, from 0 to 1, is on the square with round corners."""
    aside, down = (max(0.0, abs(v - 0.5) - 0.32) for v in (x, y))
    return aside ** 2 + down ** 2 < 0.18 ** 2


def picture(size: int) -> bytes:
    """The chicken as a PNG, with a piece of sky so that it shows on a white taskbar too."""
    shapes = draw(CHICKEN)
    xs, ys = zip(*(p for s in shapes for p in s.points))
    scale = size * 0.84 / max(max(xs) - min(xs), max(ys) - min(ys))
    left, top = (max(xs) + min(xs) - size / scale) / 2, (max(ys) + min(ys) - size / scale) / 2
    rows = bytearray()
    for row in range(size):
        rows.append(0)
        for column in range(size):
            found = []
            for spot in range(_FINE * _FINE):
                x = left + (column + (spot % _FINE + 0.5) / _FINE) / scale
                y = top + (row + (spot // _FINE + 0.5) / _FINE) / scale
                color = next((s.color for s in reversed(shapes) if _inside(s.points, x, y)), None)
                if color is None and _on_the_sky((column + 0.5) / size, (row + 0.5) / size):
                    color = _SKY
                if color is not None:
                    found.append(color)
            rows += bytes(sum(c >> shift & 255 for c in found) // max(1, len(found)) for shift in (16, 8, 0))
            rows.append(255 * len(found) // _FINE ** 2)

    def part(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(bytes(rows), 9)) + part(b"IEND", b"")


def icon(sizes=(16, 24, 32, 48, 64, 256)) -> bytes:
    """All sizes in one .ico file."""
    pictures = [picture(size) for size in sizes]
    start = 6 + 16 * len(sizes)
    entries = b""
    for size, data in zip(sizes, pictures):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), start)
        start += len(data)
    return struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(pictures)


if __name__ == "__main__":
    (HERE / "chicken.ico").write_bytes(icon())
    app = HERE.parent / "src/mcstudio/app"  # the window's own picture. Not there when this folder was pulled out alone
    if app.is_dir():
        (app / "chicken.png").write_bytes(picture(64))
