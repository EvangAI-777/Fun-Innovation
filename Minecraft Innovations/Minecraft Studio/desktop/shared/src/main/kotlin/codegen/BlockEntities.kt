package mcstudio.codegen

import mcstudio.model.*

// Java for blocks with a block entity: the block's own class, and the block entity that holds its data.

// Names of fields that the class, or Minecraft's or a loader's own block entity class, already uses in every version.
// A getter such as getLevel() can't have a second meaning
val BLOCK_ENTITY_FIELDS = (
    "attached attachedOrCreate screenOpeningData attachedOrThrow blockPos blockState capabilities changed class " +
        "components containerSize customName data defaultName displayName existingData item items level lootTable " +
        "lootTableSeed maxStackSize modelData name openNess persistentData posFromTag removed renderAttachmentData " +
        "renderBoundingBox renderData type updatePacket updateTag slots tag registries worldPosition"
    ).split(" ").toSet()
private const val ENTITY = "net.minecraft.world.level.block.entity"

/** The block's class. `get` is `.get()` on loaders that register through a holder, and `screen` what it opens. */
fun generateBlockClass(
    block: Block, pkg: String, clsName: String, version: McVersion, get: String = "", loader: String = "fabric", screen: Screen? = null,
): String {
    val be = block.blockEntity!!
    val name = block.javaClassName
    val entityName = block.entityClassName
    val w = JavaWriter(pkg)
    w.addImport(
        "net.minecraft.core.BlockPos", "net.minecraft.world.level.block.BaseEntityBlock", "net.minecraft.world.level.block.RenderShape",
        "net.minecraft.world.level.block.state.BlockBehaviour", "net.minecraft.world.level.block.state.BlockState", "$ENTITY.BlockEntity",
    )
    w.line()
    w.block("public class $name extends BaseEntityBlock") {
        w.block("public $name(BlockBehaviour.Properties properties)") {
            w.line("super(properties);")
        }
        if (version.atLeast("1.20.3") && !version.newest) {
            w.addImport("com.mojang.serialization.MapCodec")
            w.line()
            w.annotation("Override")
            w.block("protected MapCodec<? extends BaseEntityBlock> codec()") {
                w.line("return simpleCodec($name::new);")
            }
        }
        w.line()
        w.annotation("Override")
        w.block("public BlockEntity newBlockEntity(BlockPos pos, BlockState state)") {
            w.line("return new $entityName(pos, state);")
        }
        w.line()
        w.annotation("Override")
        w.block("public RenderShape getRenderShape(BlockState state)") {
            w.line("return RenderShape.MODEL;")
        }
        if (be.tickLines.isNotEmpty()) {
            w.addImport("$ENTITY.BlockEntityTicker", "$ENTITY.BlockEntityType", "net.minecraft.world.level.Level")
            w.line()
            w.annotation("Override")
            w.block(
                "public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type)",
            ) {
                w.line("if (level.isClientSide()) return null;")
                w.line("return createTickerHelper(type, ${clsName}BlockEntities.${block.javaConstant}$get, $entityName::tick);")
            }
        }
        if (screen != null || be.inventorySize != 0 && vanillaMenu(be.inventorySize) != null) {
            writeUse(w, version, if (screen != null) loader else "", entityName)
        }
        if (be.inventorySize != 0) if (version.newer) writeInventoryBlockNewer(w) else writeInventoryBlock(w)
    }
    return w.build()
}

/** Open the block's screen. All but Fabric and Quilt have to be told to send the position to an `own_screen`. */
private fun writeUse(w: JavaWriter, version: McVersion, ownScreen: String, entityName: String) {
    w.addImport(
        "net.minecraft.world.InteractionResult", "net.minecraft.world.entity.player.Player", "net.minecraft.world.level.Level",
        "net.minecraft.world.phys.BlockHitResult",
    )
    var method = "useWithoutItem"
    var hand = ""
    if (!version.atLeast("1.20.5")) {
        method = "use"
        hand = "InteractionHand hand, "
        w.addImport("net.minecraft.world.InteractionHand")
    }
    val provider = "state.getMenuProvider(level, pos)"
    w.line()
    w.annotation("Override")
    w.block("public InteractionResult $method(BlockState state, Level level, BlockPos pos, Player player, ${hand}BlockHitResult hit)") {
        if (ownScreen in listOf("forge", "neoforge")) {
            w.addImport("net.minecraft.server.level.ServerPlayer")
            val opening = if (version.newest && ownScreen == "neoforge") {
                "opener.openMenu($provider);"  // the block entity says where it is
            } else if (version.atLeast("1.20.2")) {
                "opener.openMenu($provider, pos);"
            } else {
                w.addImport("net.minecraftforge.network.NetworkHooks")
                "NetworkHooks.openScreen(opener, $provider, pos);"
            }
            w.line("if (player instanceof ServerPlayer opener) $opening")
        } else if (ownScreen == "architectury") {
            w.addImport("dev.architectury.registry.menu.MenuRegistry", "net.minecraft.server.level.ServerPlayer")
            if (version.newest) {  // the block entity says where it is
                w.block("if (player instanceof ServerPlayer opener && level.getBlockEntity(pos) instanceof $entityName entity)") {
                    w.line("MenuRegistry.openExtendedMenu(opener, entity);")
                }
            } else {
                w.block("if (player instanceof ServerPlayer opener)") {
                    w.line("MenuRegistry.openExtendedMenu(opener, $provider, buffer -> buffer.writeBlockPos(pos));")
                }
            }
        } else {
            w.line("if (!level.isClientSide()) player.openMenu($provider);")
        }
        w.line("return InteractionResult.SUCCESS;")
    }
}

private fun writeInventoryBlock(w: JavaWriter) {
    w.addImport(
        "net.minecraft.world.Container", "net.minecraft.world.Containers", "net.minecraft.world.inventory.AbstractContainerMenu",
        "net.minecraft.world.level.Level",
    )
    w.line()
    w.annotation("Override")
    w.block("public void onRemove(BlockState state, Level level, BlockPos pos, BlockState newState, boolean moved)") {
        w.block("if (!state.is(newState.getBlock()) && level.getBlockEntity(pos) instanceof Container container)") {
            w.line("Containers.dropContents(level, pos, container);")
            w.line("level.updateNeighbourForOutputSignal(pos, this);")
        }
        w.line("super.onRemove(state, level, pos, newState, moved);")
    }
    w.line()
    w.annotation("Override")
    w.block("public boolean hasAnalogOutputSignal(BlockState state)") {
        w.line("return true;")
    }
    w.line()
    w.annotation("Override")
    w.block("public int getAnalogOutputSignal(BlockState state, Level level, BlockPos pos)") {
        w.line("return AbstractContainerMenu.getRedstoneSignalFromBlockEntity(level.getBlockEntity(pos));")
    }
}

/** The block entity drops its items by itself since 1.21.5, so what's left is telling the neighbors. */
private fun writeInventoryBlockNewer(w: JavaWriter) {
    w.addImport(
        "net.minecraft.core.Direction", "net.minecraft.server.level.ServerLevel", "net.minecraft.world.Containers",
        "net.minecraft.world.inventory.AbstractContainerMenu", "net.minecraft.world.level.Level",
    )
    overrides(
        w,
        "protected void affectNeighborsAfterRemoval(BlockState state, ServerLevel level, BlockPos pos, boolean moved)" to
            "Containers.updateNeighboursAfterDestroy(state, level, pos);",
        "public boolean hasAnalogOutputSignal(BlockState state)" to "return true;",
        "public int getAnalogOutputSignal(BlockState state, Level level, BlockPos pos, Direction side)" to
            "return AbstractContainerMenu.getRedstoneSignalFromBlockEntity(level.getBlockEntity(pos));",
    )
}

/** Methods with one line each. */
private fun overrides(w: JavaWriter, vararg methods: Pair<String, String>) {
    for ((header, line) in methods) {
        w.line()
        w.annotation("Override")
        w.block(header) { w.line(line) }
    }
}

/** One of Minecraft's own screens that shows this many slots. */
fun vanillaMenu(size: Int): Pair<String, List<String>>? {
    val pkg = "net.minecraft.world.inventory"
    if (size == 5) return "new HopperMenu(id, inventory, this)" to listOf("$pkg.HopperMenu")
    if ((size % 9) == 0 && size <= 54) {
        val rows = size / 9
        return "new ChestMenu(MenuType.GENERIC_9x$rows, id, inventory, this, $rows)" to listOf("$pkg.ChestMenu", "$pkg.MenuType")
    }
    return null
}

fun generateBlockEntityClass(
    block: Block, pkg: String, clsName: String, modId: String, version: McVersion, get: String = "", loader: String = "fabric",
    screen: Screen? = null,
): String {
    val be = block.blockEntity!!
    val name = block.entityClassName
    // A screen shows the fields, so the player's game has to know them
    val synced = be.fields.isNotEmpty() && (be.synced || screen != null)
    val base = if (be.inventorySize != 0) "RandomizableContainerBlockEntity" else "BlockEntity"
    val w = JavaWriter(pkg)
    w.addImport(
        "net.minecraft.core.BlockPos", "net.minecraft.world.level.block.state.BlockState", "$ENTITY.$base",
    )
    w.addImports(importsOf(be.fields))
    w.line()
    val interfaces = mutableListOf<String>()
    if (screen != null && be.inventorySize == 0) {
        w.addImport("net.minecraft.world.MenuProvider")
        interfaces.add("MenuProvider")
    }
    if (screen != null && loader in listOf("fabric", "quilt")) {
        w.addImport("net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerFactory")
        interfaces.add("ExtendedScreenHandlerFactory" + (if (version.atLeast("1.20.5")) "<BlockPos>" else ""))
    }
    if (screen != null && loader == "architectury" && version.newest) {
        w.addImport("dev.architectury.registry.menu.ExtendedMenuDataProvider")
        interfaces.clear()
        interfaces.add("ExtendedMenuDataProvider<BlockPos>")
    }
    val implements = if (interfaces.isNotEmpty()) " implements ${interfaces.joinToString()}" else ""
    w.block("public class $name extends $base$implements") {
        for (f in be.fields) {
            w.field("private", f.javaType, f.javaName, f.defaultJava)
        }
        if (be.inventorySize != 0) {
            w.addImport("net.minecraft.core.NonNullList", "net.minecraft.world.item.ItemStack")
            w.field("private", "NonNullList<ItemStack>", "slots", "NonNullList.withSize(${be.inventorySize}, ItemStack.EMPTY)")
        }
        if (be.fields.isNotEmpty() || be.inventorySize != 0) w.line()
        w.block("public $name(BlockPos pos, BlockState state)") {
            w.line("super(${clsName}BlockEntities.${block.javaConstant}$get, pos, state);")
        }
        writeAccessors(w, be.fields, if (synced) "changed();" else "setChanged();")
        if (synced) writeSync(w, be, version)
        if (be.tickLines.isNotEmpty()) {
            w.addImport("net.minecraft.world.level.Level")
            w.line()
            w.comment("Runs 20 times a second on the server while the block's chunk is loaded")
            w.block("public static void tick(Level level, BlockPos pos, BlockState state, $name entity)") {
                be.tickLines.forEach { w.line(it) }
            }
        }
        if (be.inventorySize != 0) writeInventory(w, block, modId, screen)
        if (screen != null) writeMenuProvider(w, block, modId, version, loader, screen)
        if (be.fields.isNotEmpty() || be.inventorySize != 0) writeStorage(w, be, version)
    }
    return w.build()
}

private fun writeSync(w: JavaWriter, be: BlockEntity, version: McVersion) {
    w.addImport(
        "net.minecraft.nbt.CompoundTag", "net.minecraft.network.protocol.Packet",
        "net.minecraft.network.protocol.game.ClientGamePacketListener",
        "net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket",
    )
    w.line()
    w.block("private void changed()") {
        w.line("setChanged();")
        w.line("if (level != null) level.sendBlockUpdated(worldPosition, getBlockState(), getBlockState(), 3);")
    }
    w.line()
    w.annotation("Override")
    val parameter = if (version.atLeast("1.20.5")) "HolderLookup.Provider registries" else ""
    if (parameter.isNotEmpty()) w.addImport("net.minecraft.core.HolderLookup")
    w.block("public CompoundTag getUpdateTag($parameter)") {
        w.comment("Only the fields. What is in an inventory is nobody's business until they open it")
        w.line("CompoundTag tag = new CompoundTag();")
        writeSave(w, be.fields)
        w.line("return tag;")
    }
    w.line()
    w.annotation("Override")
    w.block("public Packet<ClientGamePacketListener> getUpdatePacket()") {
        w.line("return ClientboundBlockEntityDataPacket.create(this);")
    }
}

private fun writeInventory(w: JavaWriter, block: Block, modId: String, screen: Screen?) {
    val size = block.blockEntity!!.inventorySize
    w.addImport(
        "net.minecraft.network.chat.Component", "net.minecraft.world.entity.player.Inventory",
        "net.minecraft.world.inventory.AbstractContainerMenu",
    )
    val (menu, menuImports) =
        if (screen != null) "new ${screen.menuClassName}(id, inventory, this)" to emptyList() else vanillaMenu(size) ?: ("null" to emptyList())
    w.addImports(menuImports)
    val key = if (screen != null) titleKey(modId, screen) else "block.$modId.${block.blockId.replace("/", ".")}"
    for (
        (header, line) in listOf(
            "public int getContainerSize()" to "return $size;", "protected NonNullList<ItemStack> getItems()" to "return slots;",
            "protected void setItems(NonNullList<ItemStack> items)" to "slots = items;",
            "protected Component getDefaultName()" to "return Component.translatable(\"$key\");",
            "protected AbstractContainerMenu createMenu(int id, Inventory inventory)" to "return $menu;",
        )
    ) {
        w.line()
        w.annotation("Override")
        w.block(header) {
            w.line(line)
        }
    }
}

/** What the game asks a block entity for when its screen opens. */
private fun writeMenuProvider(w: JavaWriter, block: Block, modId: String, version: McVersion, loader: String, screen: Screen) {
    if (block.blockEntity!!.inventorySize == 0) {
        w.addImport(
            "net.minecraft.network.chat.Component", "net.minecraft.world.entity.player.Inventory",
            "net.minecraft.world.entity.player.Player", "net.minecraft.world.inventory.AbstractContainerMenu",
        )
        for (
            (header, line) in listOf(
                "public Component getDisplayName()" to "return Component.translatable(\"${titleKey(modId, screen)}\");",
                "public AbstractContainerMenu createMenu(int id, Inventory inventory, Player player)" to "return new ${screen.menuClassName}(id, inventory, this);",
            )
        ) {
            w.line()
            w.annotation("Override")
            w.block(header) {
                w.line(line)
            }
        }
    }
    if (loader in listOf("fabric", "quilt")) {
        w.addImport("net.minecraft.server.level.ServerPlayer")
        w.line()
        w.annotation("Override")
        if (version.atLeast("1.20.5")) {
            w.block("public BlockPos getScreenOpeningData(ServerPlayer player)") { w.line("return worldPosition;") }
        } else {
            w.addImport("net.minecraft.network.FriendlyByteBuf")
            w.block("public void writeScreenOpeningData(ServerPlayer player, FriendlyByteBuf buffer)") {
                w.line("buffer.writeBlockPos(worldPosition);")
            }
        }
    } else if (loader == "architectury" && version.newest) {
        w.addImport(
            "net.minecraft.network.RegistryFriendlyByteBuf", "net.minecraft.network.codec.StreamCodec",
            "net.minecraft.server.level.ServerPlayer",
        )
        overrides(
            w, "public BlockPos getExtraData(ServerPlayer player)" to "return worldPosition;",
            "public StreamCodec<? super RegistryFriendlyByteBuf, BlockPos> getExtraDataCodec()" to "return BlockPos.STREAM_CODEC;",
        )
    } else if (loader == "neoforge" && version.newest) {
        w.addImport("net.minecraft.network.RegistryFriendlyByteBuf", "net.minecraft.world.inventory.AbstractContainerMenu")
        overrides(
            w, "public void writeClientSideData(AbstractContainerMenu menu, RegistryFriendlyByteBuf buffer)" to
                "buffer.writeBlockPos(worldPosition);",
        )
    }
}

private fun writeStorage(w: JavaWriter, be: BlockEntity, version: McVersion) {
    val (reads, writes) = if (version.newer) "ValueInput" to "ValueOutput" else "CompoundTag" to "CompoundTag"
    if (version.newer) {
        w.addImport("net.minecraft.world.level.storage.ValueInput", "net.minecraft.world.level.storage.ValueOutput")
    } else {
        w.addImport("net.minecraft.nbt.CompoundTag")
    }
    var parameter = ""
    var argument = ""
    var load = if (version.newer) "loadAdditional" else "load"
    if (!version.newer && version.atLeast("1.20.5")) {
        w.addImport("net.minecraft.core.HolderLookup")
        parameter = ", HolderLookup.Provider registries"
        argument = ", registries"
        load = "loadAdditional"
    }
    if (be.inventorySize != 0) w.addImport("net.minecraft.world.ContainerHelper")
    w.line()
    w.annotation("Override")
    w.block("protected void saveAdditional($writes tag$parameter)") {
        w.line("super.saveAdditional(tag$argument);")
        writeSave(w, be.fields)
        if (be.inventorySize != 0) w.line("if (!trySaveLootTable(tag)) ContainerHelper.saveAllItems(tag, slots$argument);")
    }
    w.line()
    w.annotation("Override")
    w.block("public void $load($reads tag$parameter)") {
        w.line("super.$load(tag$argument);")
        writeLoad(w, be.fields, version)
        if (be.inventorySize != 0) {
            w.line("slots = NonNullList.withSize(getContainerSize(), ItemStack.EMPTY);")
            w.line("if (!tryLoadLootTable(tag)) ContainerHelper.loadAllItems(tag, slots$argument);")
        }
    }
}

