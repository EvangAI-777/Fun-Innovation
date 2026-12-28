"""The texture editor, the pictures in the export, and reading and writing PNG files."""

import struct
import zlib

import pytest

from full_project import make_full_project
from mcstudio.export.base import export_project
from mcstudio.model import Block, Item, ModProject, Texture
from mcstudio.png import read_png, write_png
from mcstudio.validate import validate
from mcstudio.visual import EditSession, TextureEditor
from mcstudio.visual.texture import TEMPLATES, line_spots

RED, BLUE = (255, 0, 0, 255), (0, 0, 255, 255)


@pytest.fixture
def session():
    project = ModProject("gems", "Gems")
    project.add_block(Block("ruby_ore"))
    project.add_item(Item("ruby"))
    return EditSession(project)


@pytest.fixture
def editor(session):
    return TextureEditor.open(session, "block/ruby_ore")


def spots(texture, color):
    return {(x, y) for x in range(texture.width) for y in range(texture.height) if texture.at(x, y) == color}


# --- PNG ---

def make_png(color, depth, rows, extra=b"", interlaced=0):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    width = {(0, 1): 8, (3, 2): 4}.get((color, depth), 2)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(rows), depth, color, 0, 0, interlaced)) + extra
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def test_png_there_and_back():
    pixels = bytes(range(240))
    assert read_png(write_png(10, 6, pixels)) == (10, 6, pixels)


@pytest.mark.parametrize("kind", range(5))
def test_png_filters(kind):
    """Paint programs write each row as the difference to its neighbours, in five ways."""
    rows = [bytes([10, 20, 30, 255, 200, 100, 0, 128]), bytes([12, 18, 33, 255, 90, 110, 7, 0])]
    out, above = [], bytes(8)
    for row in rows:
        def guess(i):
            a, b, c = row[i - 4] if i > 3 else 0, above[i], above[i - 4] if i > 3 else 0
            nearest = min((a, b, c), key=lambda v: abs(a + b - c - v))
            return (0, a, b, (a + b) // 2, nearest)[kind]
        out.append(bytes([kind]) + bytes((row[i] - guess(i)) % 256 for i in range(8)))
        above = row
    assert read_png(make_png(6, 8, out)) == (2, 2, b"".join(rows))


def test_png_kinds():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + b"\0\0\0\0"
    assert read_png(make_png(2, 8, [b"\0\1\2\3\4\5\6"]))[2] == bytes([1, 2, 3, 255, 4, 5, 6, 255])
    assert read_png(make_png(4, 8, [b"\0\x09\x80\x07\xff"]))[2] == bytes([9, 9, 9, 128, 7, 7, 7, 255])
    assert read_png(make_png(0, 1, [b"\0\xa0"]))[2][:12] == bytes([255] * 4 + [0, 0, 0, 255] + [255] * 4)
    assert read_png(make_png(0, 16, [b"\0\xff\xff\0\0"]))[2] == bytes([255] * 4 + [0, 0, 0, 255])
    palette = chunk(b"PLTE", bytes([9, 8, 7, 1, 2, 3])) + chunk(b"tRNS", b"\0")
    assert read_png(make_png(3, 2, [bytes([0, 0b01000100])], palette))[2] == bytes([1, 2, 3, 255, 9, 8, 7, 0] * 2)


@pytest.mark.parametrize("data, why", [
    (b"GIF89a", "isn't a PNG"),
    (b"\x89PNG\r\n\x1a\n", "damaged"),
    (write_png(4, 4, bytes(64))[:45], "damaged"),
    (make_png(2, 8, [b"\0\1\2"]), "the end is missing"),
    (make_png(3, 8, [b"\0\1\2"]), "damaged"),
    (make_png(6, 8, [b"\7" + bytes(8)]), "no filter 7"),
    (make_png(6, 8, [bytes(9)], interlaced=1), "interlaced"),
    (write_png(1025, 1, bytes(4100)), "At most"),
])
def test_png_that_does_not_work(data, why):
    with pytest.raises(ValueError, match=why):
        read_png(data)


# --- The model ---

def test_texture_saves_with_the_project(session, editor, tmp_path):
    editor.draw([(1, 2)], RED)
    loaded = ModProject.load(session.save(tmp_path / "gems.json"))
    assert loaded.textures == session.project.textures
    assert loaded.get_texture("block/ruby_ore").at(1, 2) == RED


@pytest.mark.parametrize("name", ["ruby", "blocks/ruby", "block/Ruby", "block/../../ruby", "block/"])
def test_texture_names(name):
    with pytest.raises(ValueError, match="Invalid texture ID"):
        Texture(name)


def test_damaged_pixels():
    good = Texture("item/a").to_dict()
    for bad in ({"pixels": "x"}, {"pixels": good["pixels"][:8]}, {"width": 8}, {"width": 99999}):
        with pytest.raises(ValueError):
            Texture.from_dict(good | bad)


def test_duplicate_texture(session):
    session.project.add_texture(Texture("item/ruby"))
    with pytest.raises(ValueError, match="Duplicate"):
        session.project.add_texture(Texture("item/ruby"))


# --- Drawing ---

def test_starts_as_the_placeholder(session, editor):
    assert not editor.drawn and not session.modified
    assert editor.texture.at(0, 0)[3] == 255
    editor.draw([(0, 0)], RED)
    assert editor.drawn
    editor.reset()
    assert not editor.drawn


def test_nothing_uses_it(session):
    with pytest.raises(ValueError, match="Nothing in the mod uses"):
        TextureEditor.open(session, "block/nope")


def test_a_stroke_is_one_step(session, editor):
    before = editor.texture
    for x in range(5):
        editor.draw([(x, 3), (99, -1)], "#ff0000", drag="1")
    assert spots(editor.texture, RED) == {(x, 3) for x in range(5)}
    editor.draw([(9, 9)], "#ff0000", drag="2")
    session.undo()
    assert len(spots(editor.texture, RED)) == 5
    session.undo()
    assert editor.texture == before


def test_drawing_the_same_color_is_no_step(session, editor):
    editor.draw([(0, 0)], RED)
    steps = session.undo_label
    editor.erase([(5, 5)])
    editor.draw([(5, 5)], (0, 0, 0, 0))
    session.undo()
    assert session.undo_label == steps


def test_lines_have_no_gaps():
    line = line_spots((0, 0), (9, 4))
    assert line[0] == (0, 0) and line[-1] == (9, 4)
    assert all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1 for a, b in zip(line, line[1:]))
    assert line_spots((3, 3), (3, 3))[0] == (3, 3)


def test_fill_stops_at_a_line(editor):
    editor.line((8, 0), (8, 15), RED)
    editor.fill(0, 0, BLUE)
    assert spots(editor.texture, BLUE) == {(x, y) for x in range(8) for y in range(16)}
    editor.fill(0, 0, BLUE)
    with pytest.raises(ValueError, match="outside"):
        editor.fill(16, 0, RED)


def test_rectangles(editor):
    editor.rectangle((12, 12), (30, 30), RED)
    assert len(spots(editor.texture, RED)) == 16
    editor.rectangle((1, 1), (4, 4), BLUE, filled=False)
    assert len(spots(editor.texture, BLUE)) == 12


def test_pick_replace_palette(editor):
    editor.start("plain", BLUE)
    editor.draw([(2, 2)], "#ff000080")
    assert editor.pick(2, 2) == "#ff000080" and editor.palette() == ["#0000ff", "#ff000080"]
    editor.replace("#0000ff", RED)
    assert editor.palette() == ["#ff0000", "#ff000080"]


def test_moving_the_whole_picture(editor):
    editor.draw([(0, 0)], RED)
    editor.shift(-1, 2)
    assert spots(editor.texture, RED) == {(15, 2)}
    editor.flip()
    assert spots(editor.texture, RED) == {(0, 2)}
    editor.flip(upside_down=True)
    assert spots(editor.texture, RED) == {(0, 13)}
    editor.turn()
    assert spots(editor.texture, RED) == {(2, 0)}


@pytest.mark.parametrize("template", TEMPLATES)
def test_templates(editor, template):
    editor.start(template, "#b0204a", seed=4)
    first = editor.texture
    editor.start(template, "#b0204a", seed=4)
    assert editor.texture == first, "the same seed draws the same picture"
    assert template == "plain" or len(editor.palette()) > 2
    assert (template == "gem") == bool(spots(first, (0, 0, 0, 0)))


def test_unknown_template_and_color(editor):
    with pytest.raises(ValueError, match="Unknown template"):
        editor.start("lava")
    for bad in ("red", "#12345", (1, 2), (1, 2, 300), (True, 0, 0)):
        with pytest.raises(ValueError):
            editor.draw([(0, 0)], bad)


def test_roughen_keeps_what_is_see_through(session):
    editor = TextureEditor.open(session, "item/ruby")
    editor.start("gem", "#b0204a")
    clear = spots(editor.texture, (0, 0, 0, 0))
    editor.roughen(0.2, seed=1)
    assert spots(editor.texture, (0, 0, 0, 0)) == clear


# --- What it looks like ---

def test_cube_shows_three_sides(editor):
    editor.start("plain", (200, 200, 200, 255))
    editor.draw([(0, 0)], (0, 0, 0, 0))
    cube = editor.cube()
    assert len(cube) == 3 * 255
    assert {c for _, c in cube} == {(200, 200, 200, 255), (160, 160, 160, 255), (120, 120, 120, 255)}
    xs, ys = [x for s, _ in cube for x, _ in s], [y for s, _ in cube for _, y in s]
    assert round(max(xs) - min(xs), 2) == 1.73 and round(max(ys) - min(ys), 1) == 2


def test_tiled(editor):
    editor.draw([(1, 0)], RED)
    wall = editor.tiled(2)
    assert (wall.width, wall.height) == (32, 32) and spots(wall, RED) == {(1, 0), (17, 0), (1, 16), (17, 16)}


def test_live_preview_in_an_exported_mod(session, editor, tmp_path):
    path = export_project(session.project, "fabric", tmp_path)
    files = editor.live(path)
    assert [f.relative_to(path).as_posix() for f in files] == ["src/main/resources/assets/gems/textures/block/ruby_ore.png"]
    editor.draw([(3, 3)], RED)
    assert read_png(files[0].read_bytes())[2] == editor.texture.pixels
    with pytest.raises(ValueError, match="isn't an export"):
        editor.live(tmp_path / "gems-fabric" / "gradle")


# --- In the mod ---

@pytest.mark.parametrize("loader", ["fabric", "quilt", "forge", "neoforge", "architectury"])
def test_exports_have_the_drawn_texture(session, editor, tmp_path, loader):
    editor.start("ore", "#b0204a")
    path = export_project(session.project, loader, tmp_path)
    [drawn] = path.rglob("textures/block/ruby_ore.png")
    assert read_png(drawn.read_bytes()) == (16, 16, editor.texture.pixels)
    assert read_png(next(path.rglob("textures/item/ruby.png")).read_bytes())[2] == TextureEditor.open(session, "item/ruby").texture.pixels


def test_load_a_picture(editor, tmp_path):
    (tmp_path / "a.png").write_bytes(write_png(32, 32, bytes(RED) * 1024))
    editor.load(tmp_path / "a.png")
    assert editor.texture.width == 32 and editor.palette() == ["#ff0000"]
    assert read_png(editor.png()) == (32, 32, editor.texture.pixels)


def test_every_texture_of_the_test_mod_can_be_edited():
    from mcstudio.texgen import placeholders
    session = EditSession(make_full_project())
    for texture_id in placeholders(session.project):
        editor = TextureEditor.open(session, texture_id)
        editor.draw([(0, 0)], RED)
        assert editor.texture.at(0, 0) == RED
    assert not [p for p in validate(session.project) if "texture" in p.where]


def test_checks(session):
    session.project.textures = [Texture("block/ruby_ore", 16, 32), Texture("item/lost")]
    assert [str(p.message) for p in validate(session.project)] == ["is 16x32. The game squeezes it into a square", "nothing in the mod uses it"]


def test_a_huge_image_and_an_odd_name_still_make_a_project(tmp_path):
    project = make_full_project()
    project.name = "Two\r\nlines"
    image = next(w for s in project.screens for w in s.widgets if w.texture == "gem_icon")
    image.width = 2_000_000
    export_project(project, "fabric", tmp_path)
    icon = next(tmp_path.rglob("textures/gui/gem_icon.png"))
    assert read_png(icon.read_bytes())[:2] == (1024, 16)
    java = [p.read_bytes() for p in tmp_path.rglob("*.java")]
    assert any(b"Initializing Two\\r\\nlines" in j for j in java) and not any(b"\r" in j for j in java)
