"""Screens: the model, their Java for each loader and what the validator says about them."""

import struct

import pytest

from mcstudio.codegen.block_entity import generate_block_class, generate_block_entity_class
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.screens import generate_menu_class, generate_screen_class
from mcstudio.export.base import export_project
from mcstudio.model.block import Block, BlockEntity
from mcstudio.model.data import DataField, DataType
from mcstudio.model.packet import Packet
from mcstudio.model.project import ModProject
from mcstudio.model.screen import Screen, Widget, WidgetType
from mcstudio.validate import validate

W = WidgetType
FIELDS = [DataField("fuel"), DataField("max_fuel"), DataField("label", DataType.TEXT), DataField("pos", DataType.BLOCK_POS)]


def press(size: int = 3) -> Block:
    return Block("press", block_entity=BlockEntity(list(FIELDS), inventory_size=size))


def screen(*widgets: Widget, block: str | None = "press", **settings) -> Screen:
    return Screen("press_ui", block=block, widgets=list(widgets), **settings)


def menu_java(s: Screen, block: Block | None = None) -> str:
    return generate_menu_class(s, block, "com.mm.mm", "Mm")


def screen_java(s: Screen, block: Block | None = None, version: str = "1.21.4") -> str:
    return generate_screen_class(s, block, "com.mm.mm", "Mm", McVersion(version))


def found(*widgets: Widget, size: int = 3, block: str | None = "press", **settings) -> list[str]:
    s = screen(*widgets, block=block, **settings)
    return [str(p) for p in validate(ModProject("mm", "M", blocks=[press(size)], screens=[s]))]


class TestModel:
    def test_round_trip(self, tmp_path):
        p = ModProject("mm", "M", blocks=[press()], screens=[
            screen(Widget(W.SLOT, 1, 2, slot=2, take_only=True), Widget(W.PROGRESS_BAR, 3, 4, max_value="max_fuel"),
                   Widget(W.BUTTON, 1, 1, text="Go", body_lines=["x();"]), show_player_inventory=False),
        ])
        assert ModProject.load(p.save(tmp_path / "p.json")).screens == p.screens

    @pytest.mark.parametrize("make", [
        lambda: Screen("Bad"), lambda: Widget(W.LABEL, 0, 0, color=0x1000000), lambda: Widget(W.IMAGE, 0, 0, width=-1),
        lambda: ModProject("mm", "M", screens=[Screen("a")]).add_screen(Screen("a")),
    ])
    def test_limits(self, make):
        with pytest.raises(ValueError):
            make()

    def test_defaults(self):
        assert Screen("gem_press").title == "Gem Press"
        assert (Widget(W.BUTTON, 0, 0).width, Widget(W.SLOT, 0, 0, 5, 5).width) == (60, 18)

    def test_names_avoid_minecrafts(self):
        assert Screen("abstract_container").screen_class_name == "AbstractContainerModScreen"
        assert Screen("chest").menu_class_name == "ChestModMenu"


class TestMenu:
    def test_slots(self):
        code = menu_java(screen(Widget(W.SLOT, 10, 20, slot=1, take_only=True), Widget(W.SLOT, 30, 20)), press())
        # Slots that can be filled come first, and shift-clicking only reaches those
        assert code.index("new Slot(container, 0, 31, 21)") < code.index("new Slot(container, 1, 11, 21)")
        assert "moveItemStackTo(stack, 0, 1, false)" in code and "moveItemStackTo(stack, 2, slots.size(), true)" in code
        assert "new SimpleContainer(3)" in code

    def test_buttons_and_text_fields(self):
        code = menu_java(screen(
            Widget(W.BUTTON, 0, 0, body_lines=["entity.setFuel(1);"]), Widget(W.TEXT_FIELD, 0, 0, field_name="label"),
        ), press())
        assert "case 0 -> {\n                entity.setFuel(1);" in code and "case 0 -> entity.setLabel(text);" in code

    def test_without_a_block(self):
        code = menu_java(screen(block=None, show_player_inventory=False))
        assert "public PressUiMenu(int id, Inventory inventory) {" in code and "Slot" not in code and "entity;" not in code

    def test_player_inventory(self):
        assert "slot < 36" in menu_java(screen(), press())
        assert "slot < 36" not in menu_java(screen(show_player_inventory=False), press())


class TestScreen:
    def test_widgets(self):
        code = screen_java(screen(
            Widget(W.LABEL, 5, 6, text="Fuel: {fuel} at {pos}, {nope}", color=0xFF),
            Widget(W.PROGRESS_BAR, 8, 9, 20, 4, color=0xAA0000, field_name="fuel", max_value="max_fuel"),
            Widget(W.PROGRESS_BAR, 8, 9, 4, 20, field_name="fuel", max_value=50, upward=True),
            Widget(W.TEXT_FIELD, 1, 2, field_name="label"), Widget(W.BUTTON, 3, 4, text='Say "hi"'),
        ), press())
        for line in (
            '"Fuel: " + menu.entity.getFuel() + " at " + menu.entity.getPos().toShortString() + ", {nope}", 5, 6, 0x0000FF',
            "x + 8 + filled(menu.entity.getFuel(), menu.entity.getMaxFuel(), 20)", "filled(menu.entity.getFuel(), 50, 20)",
            "textField0.setValue(menu.entity.getLabel());", "new SetScreenTextPacket(menu.containerId, 0, text)",
            r'Component.literal("Say \"hi\"")', "handleInventoryButtonClick(menu.containerId, 0)", "0xFFAA0000",
        ):
            assert line in code

    @pytest.mark.parametrize("version,line", [
        ("1.20.4", 'graphics.blit(new ResourceLocation(Mm.MOD_ID, "textures/gui/icon.png"), x + 1, y + 2, 0, 0, 16, 16, 16, 16);'),
        ("1.21.4", "graphics.blit(RenderType::guiTextured, ResourceLocation.fromNamespaceAndPath("),
    ])
    def test_images(self, version, line):
        assert line in screen_java(screen(Widget(W.IMAGE, 1, 2, texture="icon")), press(), version)

    def test_only_the_oldest_version_draws_the_dark_background_itself(self):
        assert "renderBackground(graphics);" in screen_java(screen(), press(), "1.20.1")
        assert "renderBackground(" not in screen_java(screen(), press(), "1.20.4")


class TestBlock:
    @pytest.mark.parametrize("loader,version,line", [
        ("fabric", "1.21.4", "player.openMenu(state.getMenuProvider(level, pos));"),
        ("neoforge", "1.20.4", "opener.openMenu(state.getMenuProvider(level, pos), pos);"),
        ("forge", "1.20.1", "NetworkHooks.openScreen(opener, state.getMenuProvider(level, pos), pos);"),
        ("forge", "1.21.4", "opener.openMenu(state.getMenuProvider(level, pos), pos);"),
    ])
    @pytest.mark.parametrize("size", [0, 3])
    def test_opening(self, loader, version, line, size):
        assert line in generate_block_class(press(size), "p", "Mm", McVersion(version), "", loader, screen())

    @pytest.mark.parametrize("loader,version,interface", [
        ("fabric", "1.20.4", "ExtendedScreenHandlerFactory {"), ("fabric", "1.21.4", "ExtendedScreenHandlerFactory<BlockPos> {"),
        ("forge", "1.21.4", ""),
    ])
    def test_block_entity(self, loader, version, interface):
        for size in (0, 3):
            code = generate_block_entity_class(press(size), "p", "Mm", "mm", McVersion(version), "", loader, screen())
            assert "new PressUiMenu(id, inventory, this)" in code and interface in code and "container.mm.press_ui" in code
            assert "implements MenuProvider" in code if not size else "MenuProvider" not in code
            # The screen shows the fields, so they are sent to players even without asking for it
            assert "getUpdateTag" in code


@pytest.mark.parametrize("loader", ["fabric", "quilt", "forge", "neoforge"])
@pytest.mark.parametrize("version", ["1.20.4", "1.21.4"])
def test_export(loader, version, tmp_path):
    p = ModProject("mm", "M", mc_version=version, blocks=[press()], screens=[
        screen(Widget(W.TEXT_FIELD, 0, 0, field_name="label"), Widget(W.IMAGE, 0, 0, 30, 12, texture="a/icon"), title="Press!"),
        Screen("info"),
    ])
    root = export_project(p, loader, tmp_path)
    files = {f.name: f.read_text() for f in root.rglob("*.java")}
    assert "MmScreens.register(" in files["Mm.java"] and "PressUiScreen::new" in files["MmClient.java"]
    assert "openInfo(ServerPlayer player)" in files["MmScreens.java"] and "openPressUi" not in files["MmScreens.java"]
    assert "player.containerMenu instanceof PressUiMenu menu && menu.stillValid(player)" in files["SetScreenTextPacket.java"]
    assert '"container.mm.press_ui": "Press!"' in next(root.rglob("en_us.json")).read_text()
    image = next(root.rglob("textures/gui/a/icon.png")).read_bytes()
    assert struct.unpack(">II", image[16:24]) == (30, 12)


class TestValidate:
    def test_good(self):
        assert found(
            Widget(W.SLOT, 10, 10), Widget(W.SLOT, 30, 10, slot=2, take_only=True), Widget(W.LABEL, 5, 5, text="{fuel}"),
            Widget(W.BUTTON, 60, 30, text="Go", body_lines=["x();"]), Widget(W.IMAGE, 1, 1, texture="a/b"),
            Widget(W.PROGRESS_BAR, 50, 10, field_name="fuel", max_value="max_fuel"),
            Widget(W.TEXT_FIELD, 50, 60, field_name="label"),
        ) == []

    @pytest.mark.parametrize("widget,message", [
        (Widget(W.SLOT, 0, 0, slot=3), "shows slot 3, but its block has 3 slots, counted from 0"),
        (Widget(W.SLOT, 170, 0), "partly outside the 176x166 screen"),
        (Widget(W.BUTTON, 0, 0, text="Go"), "the button at 0, 0 does nothing"),
        (Widget(W.BUTTON, 0, 0, body_lines=["x();"]), "has no text"),
        (Widget(W.LABEL, 0, 0), "has no text"),
        (Widget(W.LABEL, 0, 0, text="{nope}"), "has {nope}, but its block has no field with that name"),
        (Widget(W.PROGRESS_BAR, 0, 0, field_name="label"), "needs a field_name of its block that holds a number, got 'label'"),
        (Widget(W.PROGRESS_BAR, 0, 0, field_name="fuel", max_value="nope"), "is full at 'nope'"),
        (Widget(W.PROGRESS_BAR, 0, 0, field_name="fuel", max_value=0), "needs a max_value of at least 1"),
        (Widget(W.TEXT_FIELD, 0, 0, field_name="fuel"), "needs a field_name of its block that holds text"),
        (Widget(W.IMAGE, 0, 0, texture="Bad Name"), "needs a texture"),
    ])
    def test_widget_mistakes(self, widget, message):
        problems = found(widget)
        assert len(problems) == 1 and message in problems[0]

    def test_screen_mistakes(self):
        assert "isn't one of the mod's blocks with a block entity" in found(block="nope")[0]
        assert "its block has no inventory" in found(Widget(W.SLOT, 0, 0), size=0)[0]
        assert "more than once" in found(Widget(W.SLOT, 0, 0), Widget(W.SLOT, 20, 0))[0]
        assert "too small for the player's inventory" in found(width=100)[0]
        assert "more than 128 buttons" in found(*[Widget(W.BUTTON, 0, 0, text="a", body_lines=["x();"])] * 129)[0]

    def test_two_screens_for_one_block(self):
        p = ModProject("mm", "M", blocks=[press()], screens=[Screen("a", block="press"), Screen("b", block="mm:press")])
        assert [str(x) for x in validate(p)] == [
            "error: block 'press': more than one screen belongs to it, and it can only open one",
        ]

    def test_the_packet_of_text_fields_is_taken(self):
        text = Widget(W.TEXT_FIELD, 0, 0, field_name="label")
        p = ModProject("mm", "M", blocks=[press()], screens=[screen(text)],
                       packets=[Packet("set_screen_text", body_lines=["x();"])])
        assert "has the ID that text fields on screens use" in str(validate(p)[0])
