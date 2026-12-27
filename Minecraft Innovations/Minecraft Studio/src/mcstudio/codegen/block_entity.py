"""Java for blocks with a block entity: the block's own class, and the block entity that holds its data."""

from __future__ import annotations

from mcstudio.codegen import data
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter
from mcstudio.model.block import Block

# Names of fields that the class, or Minecraft's or a loader's own block entity class, already uses in every version.
# A getter such as getLevel() can't have a second meaning
RESERVED_FIELDS = set(
    "attached attachedOrCreate attachedOrThrow blockPos blockState capabilities changed class components containerSize "
    "customName data defaultName displayName existingData item items level lootTable lootTableSeed maxStackSize modelData "
    "name openNess persistentData posFromTag removed renderAttachmentData renderBoundingBox renderData type updatePacket "
    "updateTag slots tag registries worldPosition".split()
)

_ENTITY = "net.minecraft.world.level.block.entity"


def generate_block_class(block: Block, pkg: str, cls_name: str, version: McVersion, get: str = "") -> str:
    """The block's class. ``get`` is ``.get()`` on loaders that register through a holder."""
    be = block.block_entity
    name, entity_name = block.java_class_name, block.entity_class_name
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(
        "net.minecraft.core.BlockPos",
        "net.minecraft.world.level.block.BaseEntityBlock",
        "net.minecraft.world.level.block.RenderShape",
        "net.minecraft.world.level.block.state.BlockBehaviour",
        "net.minecraft.world.level.block.state.BlockState",
        f"{_ENTITY}.BlockEntity",
    )
    w.line()
    w.open_block(f"public class {name} extends BaseEntityBlock")
    w.open_block(f"public {name}(BlockBehaviour.Properties properties)")
    w.line("super(properties);")
    w.close_block()
    if version.at_least("1.20.3"):
        w.add_import("com.mojang.serialization.MapCodec")
        w.line()
        w.annotation("Override")
        w.open_block("protected MapCodec<? extends BaseEntityBlock> codec()")
        w.line(f"return simpleCodec({name}::new);")
        w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public BlockEntity newBlockEntity(BlockPos pos, BlockState state)")
    w.line(f"return new {entity_name}(pos, state);")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public RenderShape getRenderShape(BlockState state)")
    w.line("return RenderShape.MODEL;")
    w.close_block()

    if be.tick_lines:
        w.add_import(
            f"{_ENTITY}.BlockEntityTicker", f"{_ENTITY}.BlockEntityType", "net.minecraft.world.level.Level",
        )
        w.line()
        w.annotation("Override")
        w.open_block(
            "public <T extends BlockEntity> BlockEntityTicker<T> getTicker("
            "Level level, BlockState state, BlockEntityType<T> type)"
        )
        w.line("if (level.isClientSide()) return null;")
        w.line(f"return createTickerHelper(type, {cls_name}BlockEntities.{block.java_constant}{get}, {entity_name}::tick);")
        w.close_block()
    if be.inventory_size:
        _write_inventory_block(w, version, opens=vanilla_menu(be.inventory_size) is not None)
    w.close_block()
    return w.build()


def _write_inventory_block(w: JavaWriter, version: McVersion, opens: bool) -> None:
    w.add_import(
        "net.minecraft.world.Container",
        "net.minecraft.world.Containers",
        "net.minecraft.world.inventory.AbstractContainerMenu",
        "net.minecraft.world.level.Level",
    )
    if opens:
        w.add_import(
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.entity.player.Player",
            "net.minecraft.world.phys.BlockHitResult",
        )
        method, hand = "useWithoutItem", ""
        if not version.at_least("1.20.5"):
            method, hand = "use", "InteractionHand hand, "
            w.add_import("net.minecraft.world.InteractionHand")
        w.line()
        w.annotation("Override")
        w.open_block(
            f"public InteractionResult {method}(BlockState state, Level level, BlockPos pos, Player player, {hand}BlockHitResult hit)"
        )
        w.line("if (!level.isClientSide()) player.openMenu(state.getMenuProvider(level, pos));")
        w.line("return InteractionResult.SUCCESS;")
        w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public void onRemove(BlockState state, Level level, BlockPos pos, BlockState newState, boolean moved)")
    w.open_block("if (!state.is(newState.getBlock()) && level.getBlockEntity(pos) instanceof Container container)")
    w.line("Containers.dropContents(level, pos, container);")
    w.line("level.updateNeighbourForOutputSignal(pos, this);")
    w.close_block()
    w.line("super.onRemove(state, level, pos, newState, moved);")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public boolean hasAnalogOutputSignal(BlockState state)")
    w.line("return true;")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public int getAnalogOutputSignal(BlockState state, Level level, BlockPos pos)")
    w.line("return AbstractContainerMenu.getRedstoneSignalFromBlockEntity(level.getBlockEntity(pos));")
    w.close_block()


def vanilla_menu(size: int) -> tuple[str, list[str]] | None:
    """One of Minecraft's own screens that shows this many slots."""
    package = "net.minecraft.world.inventory"
    if size == 5:
        return "new HopperMenu(id, inventory, this)", [f"{package}.HopperMenu"]
    if size % 9 == 0 and size <= 54:
        rows = size // 9
        return f"new ChestMenu(MenuType.GENERIC_9x{rows}, id, inventory, this, {rows})", [
            f"{package}.ChestMenu", f"{package}.MenuType",
        ]
    return None


def generate_block_entity_class(
    block: Block, pkg: str, cls_name: str, mod_id: str, version: McVersion, get: str = "",
) -> str:
    be = block.block_entity
    name = block.entity_class_name
    base = "RandomizableContainerBlockEntity" if be.inventory_size else "BlockEntity"
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(
        "net.minecraft.core.BlockPos",
        "net.minecraft.world.level.block.state.BlockState",
        f"{_ENTITY}.{base}",
        *data.imports(be.fields),
    )
    w.line()
    w.open_block(f"public class {name} extends {base}")
    for f in be.fields:
        w.field("private", data.java_type(f), f.java_name, data.default_value(f))
    if be.inventory_size:
        w.add_import("net.minecraft.core.NonNullList", "net.minecraft.world.item.ItemStack")
        w.field("private", "NonNullList<ItemStack>", "slots", f"NonNullList.withSize({be.inventory_size}, ItemStack.EMPTY)")
    if be.fields or be.inventory_size:
        w.line()
    w.open_block(f"public {name}(BlockPos pos, BlockState state)")
    w.line(f"super({cls_name}BlockEntities.{block.java_constant}{get}, pos, state);")
    w.close_block()

    data.write_accessors(w, be.fields, "changed();" if be.synced else "setChanged();")
    if be.synced:
        _write_sync(w, version)
    if be.tick_lines:
        w.add_import("net.minecraft.world.level.Level")
        w.line()
        w.comment("Runs 20 times a second on the server while the block's chunk is loaded")
        w.open_block(f"public static void tick(Level level, BlockPos pos, BlockState state, {name} entity)")
        for line in be.tick_lines:
            w.line(line)
        w.close_block()
    if be.inventory_size:
        _write_inventory(w, block, mod_id)
    if be.fields or be.inventory_size:
        _write_storage(w, be, version)
    w.close_block()
    return w.build()


def _write_sync(w: JavaWriter, version: McVersion) -> None:
    w.add_import(
        "net.minecraft.nbt.CompoundTag",
        "net.minecraft.network.protocol.Packet",
        "net.minecraft.network.protocol.game.ClientGamePacketListener",
        "net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket",
    )
    w.line()
    w.open_block("private void changed()")
    w.line("setChanged();")
    w.line("if (level != null) level.sendBlockUpdated(worldPosition, getBlockState(), getBlockState(), 3);")
    w.close_block()
    w.line()
    w.annotation("Override")
    if version.at_least("1.20.5"):
        w.add_import("net.minecraft.core.HolderLookup")
        w.open_block("public CompoundTag getUpdateTag(HolderLookup.Provider registries)")
        w.line("return saveCustomOnly(registries);")
    else:
        w.open_block("public CompoundTag getUpdateTag()")
        w.line("return saveWithoutMetadata();")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public Packet<ClientGamePacketListener> getUpdatePacket()")
    w.line("return ClientboundBlockEntityDataPacket.create(this);")
    w.close_block()


def _write_inventory(w: JavaWriter, block: Block, mod_id: str) -> None:
    size = block.block_entity.inventory_size
    w.add_import(
        "net.minecraft.network.chat.Component",
        "net.minecraft.world.entity.player.Inventory",
        "net.minecraft.world.inventory.AbstractContainerMenu",
    )
    menu, menu_imports = vanilla_menu(size) or ("null", [])
    w.add_import(*menu_imports)
    key = f"block.{mod_id}.{block.block_id.replace('/', '.')}"
    for header, line in (
        ("public int getContainerSize()", f"return {size};"),
        ("protected NonNullList<ItemStack> getItems()", "return slots;"),
        ("protected void setItems(NonNullList<ItemStack> items)", "slots = items;"),
        ("protected Component getDefaultName()", f'return Component.translatable("{key}");'),
        ("protected AbstractContainerMenu createMenu(int id, Inventory inventory)", f"return {menu};"),
    ):
        w.line()
        w.annotation("Override")
        w.open_block(header)
        w.line(line)
        w.close_block()


def _write_storage(w: JavaWriter, be, version: McVersion) -> None:
    w.add_import("net.minecraft.nbt.CompoundTag")
    parameter, argument, load = "", "", "load"
    if version.at_least("1.20.5"):
        w.add_import("net.minecraft.core.HolderLookup")
        parameter, argument, load = ", HolderLookup.Provider registries", ", registries", "loadAdditional"
    if be.inventory_size:
        w.add_import("net.minecraft.world.ContainerHelper")
    w.line()
    w.annotation("Override")
    w.open_block(f"protected void saveAdditional(CompoundTag tag{parameter})")
    w.line(f"super.saveAdditional(tag{argument});")
    data.write_save(w, be.fields)
    if be.inventory_size:
        w.line(f"if (!trySaveLootTable(tag)) ContainerHelper.saveAllItems(tag, slots{argument});")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block(f"public void {load}(CompoundTag tag{parameter})")
    w.line(f"super.{load}(tag{argument});")
    data.write_load(w, be.fields)
    if be.inventory_size:
        w.line("slots = NonNullList.withSize(getContainerSize(), ItemStack.EMPTY);")
        w.line(f"if (!tryLoadLootTable(tag)) ContainerHelper.loadAllItems(tag, slots{argument});")
    w.close_block()
