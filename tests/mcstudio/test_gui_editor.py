"""The GUI editor: layout with guides, slots, fields and buttons."""

import json

import pytest

from mcstudio.codegen.screens import _java_value
from mcstudio.export.base import export_project
from mcstudio.model import Block, ModProject
from mcstudio.model.block import BlockEntity
from mcstudio.model.data import DataField, DataType
from mcstudio.model.packet import Packet, PacketDirection
from mcstudio.model.screen import Screen, Widget, WidgetType
from mcstudio.validate import validate
from mcstudio.visual import EditSession, ScreenEditor
from mcstudio.visual.gui import Guide


@pytest.fixture
def session():
    project = ModProject("gems", "Gems")
    project.add_block(Block("press", block_entity=BlockEntity(
        [DataField("progress"), DataField("goal"), DataField("label", DataType.TEXT)], inventory_size=3,
    )))
    project.add_packet(Packet("start", fields=[DataField("speed")]))
    project.add_packet(Packet("tell", PacketDirection.TO_CLIENT))
    return EditSession(project)


@pytest.fixture
def editor(session):
    return ScreenEditor.create(session, "press_screen", "press")


def places(editor):
    return [(w.x, w.y) for w in editor.screen.widgets]


class TestWidgets:
    def test_slots_number_themselves(self, session, editor):
        assert [editor.add("slot", 20 * i, 20) for i in range(1, 4)] == [0, 1, 2]
        assert [w.slot for w in editor.screen.widgets] == [0, 1, 2] and editor.free_slots() == []
        with pytest.raises(ValueError, match="no free slot"):
            editor.add("slot", 100, 20)
        editor.remove([1])
        assert editor.free_slots() == [1] and editor.widget(editor.add("slot", 100, 20)).slot == 1
        assert editor.problems() == []

    def test_finding_and_restacking(self, editor):
        editor.add("image", 0, 0, width=100, height=70, texture="back")
        editor.add("button", 10, 20, text="Go")
        assert (editor.widget_at(12, 22), editor.widget_at(90, 60), editor.widget_at(170, 5)) == (1, 0, None)
        assert editor.widget_at(70, 22) == 0, "the button ends before its right edge"
        editor.restack(1, 0)
        assert editor.widget_at(12, 22) == 1 and editor.widget(1).widget_type == WidgetType.IMAGE

    def test_values(self, session, editor):
        editor.add("label", 8, 20, text="Hi")
        for color in (0x111111, 0x222222):
            editor.set(0, color=color, drag="color")
        session.undo()
        assert editor.widget(0).color == 0x404040
        for change in (lambda: editor.set(0, color=-1), lambda: editor.set(0, shape="round"), lambda: editor.set(1, text="x"),
                       lambda: editor.set(True, text="x"), lambda: editor.remove([]), lambda: editor.add("knob", 1, 1)):
            with pytest.raises(ValueError):
                change()
        assert session.undo_label == "Add label to press_screen"

    def test_overlaps(self, editor):
        editor.add("button", 10, 20)
        editor.add("slot", 60, 25)
        editor.add("slot", 70, 43)
        editor.add("image", 0, 0, width=170, height=70, texture="back")
        assert editor.overlaps() == [(0, 1)]
        editor.add("button", 8, 80)
        assert editor.overlaps() == [(-1, 4), (0, 1)]


class TestLayout:
    def test_snapping(self, editor):
        editor.add("slot", 44, 20)
        editor.add("progress_bar", 100, 50)
        placed = editor.move([1], 73, 22)
        assert (placed.x, placed.y) == (76, 20) and placed.guides == (Guide("x", 88), Guide("y", 20))
        placed = editor.move([1], 61, 27)
        assert (placed.x, placed.y, placed.guides) == (62, 26, (Guide("x", 62), Guide("y", 29))), "next to it, and in its middle"
        placed = editor.move([1], 73, 27, snap=False)
        assert (placed.x, placed.y, placed.guides) == (73, 27, ())

    def test_staying_on_the_screen(self, editor):
        editor.add("button", 10, 20)
        assert editor.move([0], 500, -40) .x == 176 - 60 and editor.widget(0).y == 0
        assert editor.move([0], -9, 900).guides == () and places(editor) == [(0, 146)]

    def test_moving_several(self, session, editor):
        editor.add("slot", 40, 30)
        editor.add("slot", 60, 50)
        editor.move([1, 0], 70, 50, snap=False)
        editor.move([1, 0], 80, 55, snap=False)
        assert places(editor) == [(60, 35), (80, 55)]
        session.undo()
        assert places(editor) == [(40, 30), (60, 50)]

    def test_align(self, editor):
        editor.add("button", 20, 20, width=60, height=20)
        editor.add("slot", 90, 50)
        for edge, place in (("left", (20, 50)), ("right", (62, 50)), ("center", (41, 50)), ("top", (41, 20)),
                            ("bottom", (41, 22)), ("middle", (41, 21))):
            editor.align([0, 1], edge)
            assert places(editor) == [(20, 20), place]
        with pytest.raises(ValueError, match="Unknown edge"):
            editor.align([0, 1], "corner")

    def test_distribute(self, editor):
        for x in (10, 90, 33):
            editor.add("slot", x, 20)
        editor.distribute([0, 1, 2])
        assert places(editor) == [(10, 20), (90, 20), (50, 20)]
        with pytest.raises(ValueError, match="at least 3"):
            editor.distribute([0, 1])
        with pytest.raises(ValueError, match="x or y"):
            editor.distribute([0, 1, 2], "z")


class TestWiring:
    def test_fields(self, editor):
        bar, text, label = editor.add("progress_bar", 60, 20), editor.add("text_field", 60, 30), editor.add("label", 60, 50, text="At ")
        assert editor.fields_for("progress_bar") == ["progress", "goal"] and editor.fields_for("text_field") == ["label"]
        editor.bind_field(bar, "progress", max_value="goal")
        editor.bind_field(text, "label")
        editor.bind_field(label, "progress")
        assert editor.widget(label).text == "At {progress}" and editor.problems() == []
        for action in (lambda: editor.bind_field(bar, "label"), lambda: editor.bind_field(bar, "progress", "label"),
                       lambda: editor.bind_field(text, "label", 5), lambda: editor.bind_slot(bar, 0)):
            with pytest.raises(ValueError):
                action()

    def test_slots(self, editor):
        editor.add("slot", 20, 20)
        editor.add("slot", 40, 20)
        editor.bind_slot(0, 2, take_only=True)
        assert (editor.widget(0).slot, editor.widget(0).take_only) == (2, True)
        editor.bind_slot(0, 2, take_only=False)
        with pytest.raises(ValueError, match="Free ones: 0"):
            editor.bind_slot(0, 1)

    def test_buttons(self, session, editor, tmp_path):
        button = editor.add("button", 20, 20, text="Go")
        assert "does nothing" in editor.problems()[0].message
        editor.wire_button(button, "start", ["(int) menu.entity.getProgress()"])
        assert editor.problems() == []
        for packet, values, message in (("start", [], "needs values for: speed"), ("tell", [], "can send: start"), ("x", [], "can send")):
            with pytest.raises(ValueError, match=message):
                editor.wire_button(button, packet, values)

        def click():
            out = export_project(session.project, "fabric", tmp_path)
            java = next(out.rglob("PressScreenScreen.java")).read_text()
            return " ".join(java[java.index("button ->"):java.index(".bounds")].split())

        send = "GemsClientNetwork.sendToServer(new StartPacket((int) menu.entity.getProgress()))"
        assert click() == f"button -> {send})"
        editor.wire_button(button, "start", ["(int) menu.entity.getProgress()"], ["player.heal(1);"])
        assert click() == f"button -> {{ minecraft.gameMode.handleInventoryButtonClick(menu.containerId, 0); {send}; }})"
        editor.wire_button(button, lines=["player.heal(1);"])
        assert click() == "button -> minecraft.gameMode.handleInventoryButtonClick(menu.containerId, 0))"

    def test_plain_numbers_become_java(self):
        values = [_java_value(DataField("a", kind), v) for kind, v in (
            (DataType.DECIMAL, "1.5"), (DataType.DECIMAL, "-2"), (DataType.LONG, "8"), (DataType.INTEGER, "8"),
            (DataType.DECIMAL, "menu.speed()"), (DataType.TEXT, '"8"'),
        )]
        assert values == ["1.5f", "-2f", "8L", "8", "menu.speed()", '"8"']

    @pytest.mark.parametrize("packet, values, message", [
        ("nope", [], "isn't one of the mod's packets"), ("tell", [], "goes to players"), ("start", [], "a value for each field"),
    ])
    def test_problems(self, session, packet, values, message):
        session.project.add_screen(Screen("s", widgets=[Widget(WidgetType.BUTTON, 10, 20, text="Go", packet=packet, packet_values=values)]))
        assert [message in p.message for p in validate(session.project) if p.where == "screen 's'"] == [True]

    def test_save_files(self):
        widget = Widget(WidgetType.BUTTON, 1, 2, packet="start", packet_values=["1"])
        assert Widget.from_dict(json.loads(json.dumps(widget.to_dict()))) == widget
        assert "packet" not in Widget(WidgetType.BUTTON, 1, 2).to_dict()
