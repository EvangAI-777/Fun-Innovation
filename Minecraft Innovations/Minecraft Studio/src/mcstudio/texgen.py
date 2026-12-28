"""Writes the mod's textures -- zero external dependencies.

What somebody drew in the texture editor goes in as it is. Everything else gets a plain color, so that an exported mod
runs right away without missing-texture checkerboards.
"""

from __future__ import annotations

from pathlib import Path

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.entity import is_mob
from mcstudio.model.look import SIDES
from mcstudio.model.project import ModProject
from mcstudio.model.screen import WidgetType
from mcstudio.model.texture import LARGEST
from mcstudio.png import write_png

# Material -> (R, G, B) mapping for placeholder block textures
_MATERIAL_COLORS: dict[str, tuple[int, int, int]] = {
    "stone": (128, 128, 128),
    "wood": (139, 90, 43),
    "dirt": (134, 96, 67),
    "metal": (192, 192, 192),
    "sand": (219, 211, 160),
    "wool": (233, 233, 233),
    "glass": (180, 215, 230),
    "ice": (160, 200, 255),
    "leaves": (60, 140, 50),
    "plant": (80, 180, 60),
    "coral": (230, 100, 120),
    "amethyst": (140, 80, 200),
    "nether": (130, 40, 40),
    "sculk": (10, 40, 50),
}

# Default color for items
_ITEM_COLOR: tuple[int, int, int] = (200, 180, 120)
_ENTITY_COLOR: tuple[int, int, int] = (110, 110, 130)


_SIDE_LIGHT = {"up": 1.12, "all": 1.0, "down": 0.72}

# Minecraft had a blank egg for every mob until 1.21.4. Since 1.21.5 each egg needs a picture of its own
_EGG = """
................
......####......
.....######.....
....##oo####....
....#oo#####....
...######oo##...
...#o####oo##...
..##oo########..
..######o#####..
..#####ooo#oo#..
..#oo###o##oo#..
..#oo#########..
...######oo##...
....#o###oo#....
.....######.....
................
""".split()
_EGG_COLORS = {".": bytes(4), "#": bytes((0x33, 0x33, 0x33, 255)), "o": bytes((0x99, 0x99, 0x99, 255))}


def own_texture(project: ModProject, name: str) -> str | None:
    """The texture ID behind the name of a side's texture. None when it's Minecraft's or another mod's."""
    if ":" not in name:
        return f"block/{name}"
    return name.partition(":")[2] if name.startswith(f"{project.mod_id}:") else None


def placeholders(project: ModProject) -> dict[str, tuple[int, int, bytes]]:
    """Every texture the mod uses, by its ID such as ``block/ruby_ore``: width, height and pixels of a plain one."""
    found: dict[str, tuple[int, int, bytes]] = {}

    def add(texture_id: str, color: tuple[int, int, int], width: int = 16, height: int = 16) -> None:
        found[texture_id] = width, height, bytes((*color, 255)) * (width * height)

    def side(name: str, color: tuple[int, int, int], place: str) -> None:
        """A side's own picture. Lighter on top and darker below, so that the sides can be told apart before anybody draws them."""
        texture_id = own_texture(project, name)
        if texture_id and texture_id not in found:
            add(texture_id, tuple(min(255, round(c * _SIDE_LIGHT.get(place, 0.88))) for c in color))

    for block in project.blocks:
        color = _MATERIAL_COLORS.get(block.material.value, (128, 128, 128))
        if len(block.sides) < len(SIDES):
            add(f"block/{block.block_id}", color)
    for block in project.blocks:
        for place, name in block.sides.items():
            side(name, _MATERIAL_COLORS.get(block.material.value, (128, 128, 128)), place)
    for look in project.block_looks:
        for variant in look.variants:
            for place, name in variant.sides.items():
                side(name, (128, 128, 128), place)
    for item in project.items:
        add(f"item/{item.item_id}", (200, 120, 80) if item.is_food else (160, 160, 170) if item.is_tool else _ITEM_COLOR)
    for entity in project.entities:
        add(f"entity/{entity.entity_id}", _ENTITY_COLOR, 64, 64)  # the size the humanoid model reads
        if is_mob(entity) and McVersion(project.mc_version).at_least("1.21.5"):
            found[f"item/{entity.entity_id}_spawn_egg"] = 16, 16, b"".join(_EGG_COLORS[dot] for line in _EGG for dot in line)
    for particle in project.particles:
        add(f"particle/{particle.particle_id}", (255, 255, 255), 8, 8)  # white, so that it shows in the particle's own colors
    for screen in project.screens:
        for image in screen.of_type(WidgetType.IMAGE):
            add(f"gui/{image.texture}", _ITEM_COLOR, min(max(image.width, 1), LARGEST), min(max(image.height, 1), LARGEST))  # stretched if it shows bigger
    return found


def generate_project_textures(project: ModProject, assets_dir: Path) -> list[Path]:
    """Write every texture of a project: the ones somebody drew, and placeholders for the rest.

    ``assets_dir`` should be the ``assets/<mod_id>`` directory inside the exported project's resources.
    Returns the files.
    """
    pictures = placeholders(project) | {t.texture_id: (t.width, t.height, t.pixels) for t in project.textures}
    generated = []
    for texture_id, picture in pictures.items():
        path = assets_dir / "textures" / f"{texture_id}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(write_png(*picture))
        generated.append(path)
    return generated
