"""Block entities and typed data fields: the model, their Java and what the validator says about them."""

import pytest

from mcstudio.codegen.block_entity import generate_block_class, generate_block_entity_class
from mcstudio.codegen.compat import McVersion
from mcstudio.export.base import export_project
from mcstudio.model.block import Block, BlockEntity
from mcstudio.model.data import DataField, DataType
from mcstudio.model.entity import EntityType
from mcstudio.model.project import ModProject
from mcstudio.validate import validate

VERSIONS = ["1.20.1", "1.20.4", "1.21.4"]


def block(*fields: DataField, block_id: str = "box", **settings) -> Block:
    return Block(block_id, block_entity=BlockEntity(list(fields), **settings))


def java(b: Block, version: str = "1.21.4", get: str = "") -> str:
    return generate_block_entity_class(b, "com.mm.mm", "Mm", "mm", McVersion(version), get)


def found(*blocks: Block) -> list[str]:
    return [str(p) for p in validate(ModProject("mm", "M", blocks=list(blocks)))]


class TestModel:
    def test_round_trip(self, tmp_path):
        p = ModProject("mm", "M", blocks=[
            block(DataField("a", DataType.TEXT, "x"), DataField("b"), inventory_size=9, tick_lines=["x();"], synced=True),
            Block("plain"),
        ])
        assert ModProject.load(p.save(tmp_path / "p.json")).blocks == p.blocks

    @pytest.mark.parametrize("make", [
        lambda: DataField("Upper"), lambda: DataField("9a"), lambda: DataField("a-b"),
        lambda: BlockEntity(inventory_size=-1), lambda: BlockEntity(inventory_size=257),
    ])
    def test_limits(self, make):
        with pytest.raises(ValueError):
            make()

    def test_class_names_avoid_minecrafts(self):
        assert Block("base_entity").java_class_name == "BaseEntityModBlock"
        assert Block("randomizable_container").entity_class_name == "RandomizableContainerModBlockEntity"
        assert Block("a/b-c").entity_class_name == "ABCBlockEntity"


class TestJava:
    def test_fields(self):
        code = java(block(
            DataField("burn_time", default=5), DataField("on", DataType.BOOLEAN, True), DataField("big", DataType.LONG),
            DataField("speed", DataType.DECIMAL, 2), DataField("label", DataType.TEXT, 'a"b'), DataField("goal", DataType.BLOCK_POS),
        ))
        for line in (
            "private int burnTime = 5;", "private boolean on = true;", "private long big = 0L;", "private float speed = 2.0f;",
            r'private String label = "a\"b";', "private BlockPos goal = BlockPos.ZERO;",
            "public int getBurnTime() {", "public void setBurnTime(int burnTime) {", 'tag.putInt("burn_time", burnTime);',
            'if (tag.contains("burn_time")) burnTime = tag.getInt("burn_time");',
            'tag.putLong("goal", goal.asLong());', 'goal = BlockPos.of(tag.getLong("goal"));',
        ):
            assert line in code

    @pytest.mark.parametrize("version", VERSIONS)
    def test_storage_methods(self, version):
        code = java(block(DataField("a"), inventory_size=9, synced=True), version)
        new = version == "1.21.4"
        assert ("loadAdditional(CompoundTag tag, HolderLookup.Provider registries)" in code) == new
        assert ("public void load(CompoundTag tag)" in code) != new
        assert ("ContainerHelper.saveAllItems(tag, slots, registries)" in code) == new
        assert ("getUpdateTag(HolderLookup.Provider registries)" in code) == new
        # Players nearby get to know the fields, not what is in the inventory
        assert "saveAllItems" not in code[code.index("getUpdateTag("):code.index("getUpdatePacket(")]

    @pytest.mark.parametrize("size,menu", [
        (5, "new HopperMenu(id, inventory, this)"), (9, "GENERIC_9x1, id, inventory, this, 1)"),
        (54, "GENERIC_9x6, id, inventory, this, 6)"), (7, "return null;"), (63, "return null;"),
    ])
    def test_menus(self, size, menu):
        b = block(inventory_size=size)
        assert menu in java(b)
        assert ("useWithoutItem" in generate_block_class(b, "p", "Mm", McVersion("1.21.4"))) == (menu != "return null;")

    @pytest.mark.parametrize("version", VERSIONS)
    def test_block_class(self, version):
        code = generate_block_class(block(inventory_size=9, tick_lines=["x();"]), "p", "Mm", McVersion(version), ".get()")
        assert ("codec()" in code) == (version != "1.20.1")
        assert ("InteractionHand hand" in code) == (version != "1.21.4")
        assert "createTickerHelper(type, MmBlockEntities.BOX.get(), BoxBlockEntity::tick)" in code
        assert "return RenderShape.MODEL;" in code

    def test_only_what_is_needed(self):
        code = java(block(DataField("a")))
        assert "extends BlockEntity " in code and "tick(" not in code and "getUpdateTag" not in code and "slots" not in code
        assert "public void setA(int a) {\n        this.a = a;\n        setChanged();" in code

    @pytest.mark.parametrize("loader", ["fabric", "quilt", "forge", "neoforge"])
    @pytest.mark.parametrize("version", ["1.20.4", "1.21.4"])
    def test_registration(self, loader, version, tmp_path):
        p = ModProject("mm", "M", mc_version=version, blocks=[block(DataField("a")), Block("plain")])
        root = export_project(p, loader, tmp_path)
        files = {f.name: f.read_text() for f in root.rglob("*.java")}
        assert "new BoxBlock(BlockBehaviour" in files["MmBlocks.java"] and "new Block(BlockBehaviour" in files["MmBlocks.java"]
        assert "MmBlockEntities.register(" in files["Mm.java"] and "PlainBlock.java" not in files
        create = {
            "fabric": "FabricBlockEntityTypeBuilder.create(BoxBlockEntity::new, MmBlocks.BOX).build()",
            "forge": "new BlockEntityType<>(BoxBlockEntity::new, Set.of(MmBlocks.BOX.get())" + ("" if version == "1.21.4" else ", null") + ")",
        }[{"quilt": "fabric", "neoforge": "forge"}.get(loader, loader)]
        assert create in files["MmBlockEntities.java"]


class TestValidate:
    def test_good(self):
        assert found(
            block(DataField("burn_time", default=5), inventory_size=27, tick_lines=["x();"], synced=True),
            block(DataField("a", DataType.LONG, 2**40), DataField("p", DataType.BLOCK_POS), block_id="b"),
        ) == []

    @pytest.mark.parametrize("bad,message", [
        (block(), "warning: block 'box': its block entity does nothing"),
        (block(inventory_size=7), "no Minecraft screen shows 7 slots"),
        (block(inventory_size=9, synced=True), "has no fields to send"),
        (block(DataField("a_b"), DataField("a__b")), "more than one field that Java would call 'aB'"),
        (block(DataField("level")), "field 'level' has a name that Java or Minecraft already uses"),
        (block(DataField("block_pos")), "field 'block_pos' has a name"),
        (block(DataField("class")), "field 'class' has a name"),
        (block(DataField("a", DataType.TEXT, 5)), "the default of field 'a' must be text, got 5"),
        (block(DataField("a", DataType.INTEGER, 2**40)), "must be a whole number"),
        (block(DataField("a", DataType.LONG, 2**70)), "must be a whole number"),
        (block(DataField("a", DataType.BLOCK_POS, 5)), "must be left out"),
    ])
    def test_mistakes(self, bad, message):
        problems = found(bad)
        assert len(problems) == 1 and message in problems[0]

    def test_a_mob_with_the_same_class(self):
        p = ModProject("mm", "M", blocks=[block(DataField("a"))], entities=[EntityType("box_block")])
        assert [str(x) for x in validate(p)] == [
            "error: block 'box': turns into the same Java name as entity 'box_block'. Rename one of them",
        ]
        p.blocks[0].block_entity = None
        assert validate(p) == []
