"""A picture that somebody drew for the mod, in place of the plain placeholder."""

from __future__ import annotations

import base64
import re
import zlib
from dataclasses import dataclass, field

KINDS = ("block", "item", "entity", "particle", "gui")
LARGEST = 1024

Color = tuple[int, int, int, int]  # red, green, blue, and how solid it is. All from 0 to 255
CLEAR: Color = (0, 0, 0, 0)


@dataclass
class Texture:
    """``texture_id`` is the file's place in the mod's textures folder, without ``.png``: ``block/ruby_ore``."""

    texture_id: str
    width: int = 16
    height: int = 16
    pixels: bytes = field(default=b"", repr=False)  # four bytes for each pixel, row by row. Empty means see-through

    def __post_init__(self) -> None:
        kind, _, name = self.texture_id.partition("/")
        if kind not in KINDS or not re.fullmatch(r"[a-z0-9_./-]+", name) or ".." in name:
            raise ValueError(f"Invalid texture ID: {self.texture_id!r}. It starts with {', '.join(f'{k}/' for k in KINDS)} and goes on with a name in lowercase")
        if not (1 <= self.width <= LARGEST and 1 <= self.height <= LARGEST):
            raise ValueError(f"A texture is 1 to {LARGEST} pixels wide and high, got {self.width}x{self.height}")
        self.pixels = bytes(self.pixels) or bytes(self.width * self.height * 4)
        if len(self.pixels) != self.width * self.height * 4:
            raise ValueError(f"{self.texture_id} needs {self.width * self.height * 4} bytes of pixels, got {len(self.pixels)}")

    def at(self, x: int, y: int) -> Color:
        spot = (y * self.width + x) * 4
        return tuple(self.pixels[spot:spot + 4])

    def to_dict(self) -> dict:
        return {
            "texture_id": self.texture_id, "width": self.width, "height": self.height,
            "pixels": base64.b64encode(zlib.compress(self.pixels, 9)).decode(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Texture:
        width, height = data.get("width", 16), data.get("height", 16)
        texture = cls(data["texture_id"], width, height)  # checks the size before anything gets unpacked
        try:
            unpacker = zlib.decompressobj()
            pixels = unpacker.decompress(base64.b64decode(data["pixels"], validate=True), width * height * 4 + 1)
        except (ValueError, zlib.error) as error:
            raise ValueError(f"The pixels of {texture.texture_id} are damaged ({error})") from error
        return cls(texture.texture_id, width, height, pixels)
