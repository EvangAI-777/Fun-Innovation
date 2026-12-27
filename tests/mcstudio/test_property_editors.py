"""The block and item property editors, their templates, and enchantability."""

import json

import pytest

from mcstudio.codegen.compat import McVersion
from mcstudio.export.base import export_project
from mcstudio.model import Item, ModProject
from mcstudio.model.block import BlockDrop, BlockMaterial
from mcstudio.model.item import CreativeTab, ToolProperties, ToolTier
from mcstudio.validate import validate
from mcstudio.visual import BlockEditor, EditSession, ItemEditor
from mcstudio.visual.properties import BLOCK_TEMPLATES, ENCHANTABILITY, FOOD_TEMPLATES, TOOL_TEMPLATES


@pytest.fixture
def session():
    return EditSession(ModProject("gems", "Gems"))


@pytest.fixture
def ore(session):
    return BlockEditor.create(session, "ruby_ore", "ore")


class TestBlocks:
    @pytest.mark.parametrize("version", ["1.20.1", "1.20.4", "1.21.3", "1.21.4"])
    def test_every_template_is_fine(self, session, version):
        session.project.mc_version = version
        for name in BLOCK_TEMPLATES:
            BlockEditor.create(session, name, name)
        assert validate(session.project) == []

    def test_templates_dont_share_their_tags(self, session, ore):
        ore.toggle_tag("gems:shiny")
        assert BlockEditor.create(session, "other", "ore").block.tags == ["needs_iron_tool"]
        assert BLOCK_TEMPLATES["ore"]["tags"] == ["needs_iron_tool"]

    def test_changing_the_template(self, session, ore):
        ore.toggle_tag("gems:shiny")
        ore.set(drops=[BlockDrop("ruby")])
        ore.apply_template("planks")
        block = ore.block
        assert (block.material, block.hardness, block.requires_tool) == (BlockMaterial.WOOD, 2.0, False)
        assert block.tags == ["gems:shiny", "mineable/axe"] and block.drops == [BlockDrop("ruby")]
        session.undo()
        assert ore.block.hardness == 3.0 and ore.block.tags == ["needs_iron_tool", "gems:shiny"]

    def test_values(self, session, ore):
        for value in (3.5, 4.0):
            ore.set(hardness=value, drag="hardness")
        ore.set(luminance=7, slipperiness=0.8)
        assert session.undo_label == "Set luminance, slipperiness of ruby_ore"
        session.undo()
        session.undo()
        assert ore.block.hardness == 3.0 and ore.block.luminance == 0
        with pytest.raises(ValueError, match="no 'color'"):
            ore.set(color="red")
        with pytest.raises(ValueError, match="0-15"):
            ore.set(hardness=1.0, luminance=16)
        with pytest.raises(ValueError, match="no 'block_id'"):
            ore.set(block_id="x")
        assert ore.block.hardness == 3.0

    def test_tags(self, ore):
        assert ore.toggle_tag("minecraft:needs_iron_tool") is False and ore.block.tags == []
        assert ore.toggle_tag("beacon_base_blocks") is True and ore.block.tags == ["beacon_base_blocks"]

    def test_tool_levels(self, ore):
        assert ore.tool_level == "iron"
        for level in ("stone", "diamond", "wood", None, "iron"):
            ore.set_tool_level(level)
            assert ore.tool_level == level and ore.problems() == []
        assert ore.block.tags == ["needs_iron_tool"]
        with pytest.raises(ValueError, match="Unknown tool level"):
            ore.set_tool_level("cheese")

    def test_break_times(self, session, ore):
        """Worked out by hand from how Minecraft does it: speed / hardness / 30, or / 100 without drops, 20 times a second."""
        assert [ore.break_time(t) for t in (None, "wood", "stone", "iron", "diamond", "netherite", "gold")] == [
            15, 7.5, 3.75, 0.75, 0.6, 0.5, 1.25]
        stone = BlockEditor.create(session, "rock", "stone")
        assert [stone.break_time(t) for t in (None, "wood", "stone", "iron", "diamond")] == [7.5, 1.15, 0.6, 0.4, 0.3]
        obsidian = BlockEditor.create(session, "dark", "obsidian")
        assert (obsidian.break_time(), obsidian.break_time("diamond")) == (250, 9.4)
        planks = BlockEditor.create(session, "board", "planks")
        assert (planks.break_time(), planks.break_time("wood")) == (3, 1.5)
        assert BlockEditor.create(session, "end", "bedrock").break_time("netherite") is None
        assert BlockEditor.create(session, "weed", "plant").break_time() == 0
        assert BlockEditor.create(session, "pane", "glass").break_time("diamond") == 0.45, "a tool doesn't help"
        with pytest.raises(ValueError, match="Unknown tier"):
            ore.break_time("cheese")

    def test_mistakes(self, session, ore):
        with pytest.raises(ValueError, match="already has a block"):
            BlockEditor.create(session, "ruby_ore")
        with pytest.raises(ValueError, match="Unknown template"):
            BlockEditor.create(session, "x", "cheese")
        with pytest.raises(ValueError, match="no block 'x'"):
            BlockEditor(session, "x")
        assert session.undo_label == "Add block ruby_ore"


class TestItems:
    def test_every_template_is_fine(self, session):
        for name in FOOD_TEMPLATES | TOOL_TEMPLATES:
            ItemEditor.create(session, name, name)
        assert validate(session.project) == [] and len(TOOL_TEMPLATES) == 30

    def test_templates(self, session):
        editor = ItemEditor.create(session, "ruby_axe", "diamond_axe")
        assert editor.item.tool == ToolProperties(ToolTier.DIAMOND, 5.0, -3.0, 1561)
        assert editor.item.creative_tab == CreativeTab.TOOLS_AND_UTILITIES
        editor.set(glint=True)
        editor.apply_template("bread")
        assert editor.item.tool is None and editor.item.food.nutrition == 5 and editor.item.glint
        session.undo()
        assert editor.item.food is None and editor.item.tool.durability == 1561

    def test_parts(self, session):
        editor = ItemEditor.create(session, "ruby")
        assert editor.enchantability is None
        editor.set_food(nutrition=6, drag="nutrition")
        editor.set_food(nutrition=7, drag="nutrition")
        assert editor.item.food.nutrition == 7
        session.undo()
        assert editor.item.food is None
        editor.set_tool(tier="gold")
        assert editor.enchantability == 22
        editor.set_tool(enchantability=ENCHANTABILITY["stone"])
        assert editor.enchantability == 5 and editor.item.tool.tier == ToolTier.GOLD
        for change in (lambda: editor.set_tool(sharpness=1), lambda: editor.set_food(taste=1), lambda: editor.set(max_stack_size=65)):
            with pytest.raises(ValueError):
                change()


class TestEnchanting:
    def test_save_files(self):
        tool = ToolProperties(enchantability=0)
        assert ToolProperties.from_dict(json.loads(json.dumps(tool.to_dict()))) == tool
        assert "enchantability" not in ToolProperties().to_dict()

    def test_java(self):
        item = Item("wand", tool=ToolProperties(enchantability=30), glint=True)
        assert ", 30, ToolMaterial.IRON.repairItems()" in McVersion("1.21.4").new_item(item, "gems")
        old = McVersion("1.20.4").new_item(item, "gems")
        assert "isFoil" in old and "int getEnchantmentValue() { return 30; }" in old
        item.tool = ToolProperties()
        assert "ToolMaterial.IRON.enchantmentValue()" in McVersion("1.21.4").new_item(item, "gems")
        assert "getEnchantmentValue" not in McVersion("1.20.4").new_item(item, "gems")

    def test_negative(self, session):
        session.project.add_item(Item("wand", tool=ToolProperties(enchantability=-1)))
        assert "can't be negative" in validate(session.project)[0].message

    @pytest.mark.parametrize("version, folder", [("1.20.4", "items"), ("1.21.4", "item")])
    def test_tools_are_in_minecrafts_groups(self, session, tmp_path, version, folder):
        """Without this, an enchanting table refuses them from 1.20.5 on."""
        session.project.mc_version = version
        for name in ("ruby_pickaxe", "ruby_axe", "ruby_shovel", "ruby_hoe", "ruby_sword", "wand"):
            session.project.add_item(Item(name, tool=ToolProperties()))
        out = export_project(session.project, "fabric", tmp_path)
        tags = {p.stem: json.loads(p.read_text())["values"] for p in out.rglob(f"minecraft/tags/{folder}/*.json")}
        assert tags == {
            "pickaxes": ["gems:ruby_pickaxe"], "axes": ["gems:ruby_axe"], "shovels": ["gems:ruby_shovel"],
            "hoes": ["gems:ruby_hoe"], "swords": ["gems:ruby_sword", "gems:wand"],
        }
