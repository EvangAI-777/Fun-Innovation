package mcstudio.codegen

import mcstudio.model.*

// Screen Java codegen -- the menu both sides have, the screen only a player's game has, and their registration.

const val TEXT_PACKET = "set_screen_text"
const val MAX_TEXT = 256
private val PLACEHOLDER = Regex("\\{([a-z0-9_]+)\\}")
const val WHITE = "0xFFFFFFFF"
const val GREY = "0xFF8B8B8B"
const val PANEL = "0xFFC6C6C6"
const val SHADE = "0xFF555555"
const val DARK = "0xFF373737"
const val BLACK = "0xFF000000"

fun titleKey(modId: String, screen: Screen): String = "container.$modId.${screen.screenId.replace("/", ".")}"

/** The screen that a block opens. */
fun screenOf(project: ModProject, block: Block): Screen? {
    if (block.blockEntity == null) return null
    return project.screens.find { !it.block.isNullOrEmpty() && blockOf(project, it) == block }
}

fun blockOf(project: ModProject, screen: Screen): Block? {
    val name = screen.block.orEmpty().removePrefix("${project.modId}:")
    return project.blocks.find { it.blockId == name && it.blockEntity != null }
}

/** The fields a label shows. */
fun labelFields(text: String): List<String> = PLACEHOLDER.findAll(text).map { it.groupValues[1] }.toList()

/** What a screen sends when a player types in a text field. */
fun textPacket(project: ModProject): Packet? {
    val screens = project.screens.filter { it.ofType(WidgetType.TEXT_FIELD).isNotEmpty() }
    if (screens.isEmpty()) return null
    return Packet(
        TEXT_PACKET, PacketDirection.TO_SERVER, listOf(DataField("menu_id", DataType.INTEGER, null), DataField("text_field", DataType.INTEGER, null), DataField("text", DataType.TEXT, null)),
        listOf(
            "if (player.containerMenu.containerId != menuId || text.length() > $MAX_TEXT) return;",
        ) + screens.map { "if (player.containerMenu instanceof ${it.menuClassName} menu && menu.stillValid(player)) menu.setText(textField, text);" },
    )
}

/** Slots that take items first, so that shift-clicking only fills those. */
private fun slots(screen: Screen): List<Widget> = screen.ofType(WidgetType.SLOT).sortedBy { it.takeOnly }

fun generateMenuClass(screen: Screen, block: Block?, pkg: String, clsName: String, get: String, version: McVersion): String {
    val name = screen.menuClassName
    val slots = slots(screen)
    val size = block?.blockEntity?.inventorySize ?: 0
    val w = JavaWriter(pkg)
    w.addImport(
        "net.minecraft.world.entity.player.Inventory", "net.minecraft.world.entity.player.Player",
        "net.minecraft.world.inventory.AbstractContainerMenu", "net.minecraft.world.item.ItemStack",
    )
    if (slots.isNotEmpty() || screen.showPlayerInventory) w.addImport("net.minecraft.world.inventory.Slot")
    w.line()
    w.block("public class $name extends AbstractContainerMenu") {
        if (block != null) {
            val entity = block.entityClassName
            w.addImport("net.minecraft.core.BlockPos", "net.minecraft.world.Container")
            w.field("public final", entity, "entity")
            w.line()
            w.comment("For the player's game, which finds the block's data by its position")
            w.block("public $name(int id, Inventory inventory, BlockPos pos)") {
                var container = ""
                if (size != 0) {
                    w.addImport("net.minecraft.world.SimpleContainer")
                    container = ", new SimpleContainer($size)"
                }
                w.line("this(id, inventory, ($entity) inventory.player.level().getBlockEntity(pos)$container);")
            }
            w.line()
            if (size != 0) {
                w.block("public $name(int id, Inventory inventory, $entity entity)") {
                    w.line("this(id, inventory, entity, entity);")
                }
                w.line()
            }
        }
        val parameters = when {
            block == null -> ""
            size == 0 -> ", ${block.entityClassName} entity"
            else -> ", ${block.entityClassName} entity, Container container"
        }
        w.block("${if (size != 0) "private" else "public"} $name(int id, Inventory inventory$parameters)") {
            w.line("super(${clsName}Screens.${screen.javaConstant}$get, id);")
            if (block != null) w.line("this.entity = entity;")
            for (slot in slots) {
                // 26.4 wants to know what a slot is for, so that players can get around with a keyboard
                val section = if (version.newest) ", Slot.Section.${if (slot.takeOnly) "RESULT" else "CONTAINER"}" else ""
                val new = "new Slot(container, ${slot.slot}, ${slot.x + 1}, ${slot.y + 1}$section)"
                if (slot.takeOnly) {
                    w.block("addSlot($new", ");") {
                        w.annotation("Override")
                        w.block("public boolean mayPlace(ItemStack stack)") {
                            w.line("return false;")
                        }
                    }
                } else {
                    w.line("addSlot($new);")
                }
            }
            if (screen.showPlayerInventory) {
                val left = (screen.width - 162).floorDiv(2) + 1
                val top = screen.height - 82
                w.block("for (int slot = 0; slot < 36; slot++)") {
                    w.comment("The first nine are the hotbar, which goes at the bottom")
                    w.line("int y = slot < 9 ? ${top + 58} : $top + (slot / 9 - 1) * 18;")
                    val section = if (version.newest) ", slot < 9 ? Slot.Section.HOTBAR : Slot.Section.INVENTORY" else ""
                    w.line("addSlot(new Slot(inventory, slot, $left + slot % 9 * 18, y$section));")
                }
            }
        }
        writeQuickMove(w, slots.size, slots.count { !it.takeOnly })
        w.line()
        w.annotation("Override")
        w.block("public boolean stillValid(Player player)") {
            w.line(if (block != null) "return Container.stillValidBlockEntity(entity, player);" else "return true;")
        }
        writeButtons(w, screen.ofType(WidgetType.BUTTON))
        val fields = screen.ofType(WidgetType.TEXT_FIELD)
        if (block != null && fields.isNotEmpty()) {
            w.line()
            w.comment("Runs on the server after a player types in a text field")
            w.block("public void setText(int textField, String text)") {
                w.block("switch (textField)") {
                    for ((number, widget) in fields.withIndex()) {
                        w.line("case $number -> entity.set${DataField(widget.fieldName, DataType.TEXT, null).javaSuffix}(text);")
                    }
                    w.line("default -> { }")
                }
            }
        }
    }
    return w.build()
}

private fun writeQuickMove(w: JavaWriter, slots: Int, fillable: Int) {
    w.line()
    w.comment("Shift-clicking moves a stack between the block and the player")
    w.annotation("Override")
    w.block("public ItemStack quickMoveStack(Player player, int index)") {
        if (slots != 0) {
            w.line("Slot slot = slots.get(index);")
            w.line("if (!slot.hasItem()) return ItemStack.EMPTY;")
            w.line("ItemStack stack = slot.getItem();")
            w.line("ItemStack before = stack.copy();")
            w.line("boolean moved = index < $slots")
            w.line("    ? moveItemStackTo(stack, $slots, slots.size(), true)")
            w.line("    : moveItemStackTo(stack, 0, $fillable, false);")
            w.line("if (!moved || stack.getCount() == before.getCount()) return ItemStack.EMPTY;")
            w.line("if (stack.isEmpty()) slot.setByPlayer(ItemStack.EMPTY);")
            w.line("else slot.setChanged();")
            w.line("slot.onTake(player, stack);")
            w.line("return before;")
        } else {
            w.line("return ItemStack.EMPTY;")
        }
    }
}

private fun writeButtons(w: JavaWriter, buttons: List<Widget>) {
    if (buttons.isEmpty()) return
    w.addImport("net.minecraft.server.level.ServerPlayer")
    w.line()
    w.comment("Runs on the server when a player clicks a button")
    w.annotation("Override")
    w.block("public boolean clickMenuButton(Player clicker, int button)") {
        w.line("if (!(clicker instanceof ServerPlayer player)) return false;")
        w.block("switch (button)") {
            for ((number, widget) in buttons.withIndex()) {
                w.block("case $number ->") {
                    widget.bodyLines.forEach { w.line(it) }
                }
            }
            w.block("default ->") {
                w.line("return false;")
            }
        }
        w.line("return true;")
    }
}

/** A plain number with the ending Java wants for it. Anything else is Java already. */
private fun javaValue(field: DataField, value: String): String {
    if (!Regex("-?\\d+(\\.\\d+)?").matches(value.trim())) return value
    return value.trim() + when (field.dataType) {
        DataType.DECIMAL -> "f"
        DataType.LONG -> "L"
        else -> ""
    }
}

fun generateScreenClass(
    screen: Screen, block: Block?, pkg: String, clsName: String, version: McVersion, packets: List<Packet> = emptyList(),
): String {
    val name = screen.screenClassName
    val menu = screen.menuClassName
    val fields = block?.blockEntity?.fields.orEmpty().associateBy { it.name }
    val w = JavaWriter("$pkg.client")
    w.addImport(
        "$pkg.$menu", "net.minecraft.client.gui.GuiGraphics", "net.minecraft.client.gui.screens.inventory.AbstractContainerScreen",
        "net.minecraft.network.chat.Component", "net.minecraft.world.entity.player.Inventory",
    )
    w.line()
    w.block("public class $name extends AbstractContainerScreen<$menu>") {
        val textFields = screen.ofType(WidgetType.TEXT_FIELD)
        for ((number, _) in textFields.withIndex()) {
            w.addImport("net.minecraft.client.gui.components.EditBox")
            w.field("private", "EditBox", "textField$number")
        }
        if (textFields.isNotEmpty()) w.line()
        w.block("public $name($menu menu, Inventory inventory, Component title)") {
            if (version.newest) {
                w.line("super(menu, inventory, title, ${screen.width}, ${screen.height});")
            } else {
                w.line("super(menu, inventory, title);")
                w.line("imageWidth = ${screen.width};")
                w.line("imageHeight = ${screen.height};")
            }
            if (screen.showPlayerInventory) {
                w.line("inventoryLabelX = ${(screen.width - 162).floorDiv(2) + 1};")
                w.line("inventoryLabelY = ${screen.height - 94};")
            }
        }
        val buttons = screen.ofType(WidgetType.BUTTON)
        if (buttons.isNotEmpty() || textFields.isNotEmpty()) {
            w.line()
            w.annotation("Override")
            w.block("protected void init()") {
                w.line("super.init();")
                for ((number, b) in buttons.withIndex()) {
                    w.addImport("net.minecraft.client.gui.components.Button")
                    val packet = packets.find { it.packetId == b.packet }
                    val clicks = mutableListOf<String>()
                    if (b.bodyLines.isNotEmpty() || packet == null) {
                        clicks.add("minecraft.gameMode.handleInventoryButtonClick(menu.containerId, $number)")
                    }
                    if (packet != null) {
                        w.addImport("$pkg.${packet.javaClassName}")
                        val values = packet.fields.zip(b.packetValues).joinToString { (f, v) -> javaValue(f, v) }
                        clicks.add("${clsName}ClientNetwork.sendToServer(new ${packet.javaClassName}($values))")
                    }
                    w.line("addRenderableWidget(Button.builder(Component.literal(${toJavaString(b.text)}), button ->")
                    w.line(if (clicks.size == 1) "    ${clicks[0]})" else "    { ${clicks.joinToString(" ") { "$it;" }} })")
                    w.line("    .bounds(leftPos + ${b.x}, topPos + ${b.y}, ${b.width}, ${b.height}).build());")
                }
                for ((number, t) in textFields.withIndex()) {
                    w.addImport("$pkg.SetScreenTextPacket")
                    val box = "textField$number"
                    val getter = "menu.entity.get${DataField(t.fieldName, DataType.TEXT, null).javaSuffix}()"
                    w.line(
                        "$box = addRenderableWidget(new EditBox(font, leftPos + ${t.x}, topPos + ${t.y}, ${t.width}, ${t.height}, Component.empty()));",
                    )
                    w.line("$box.setMaxLength($MAX_TEXT);")
                    w.line("$box.setValue($getter);")
                    w.line(
                        "$box.setResponder(text -> ${clsName}ClientNetwork.sendToServer(new SetScreenTextPacket(menu.containerId, $number, text)));",
                    )
                }
            }
        }
        if (textFields.isNotEmpty()) {
            w.line()
            w.comment("Without this, typing an E in a text field would close the screen")
            w.annotation("Override")
            if (version.newer) w.addImport("net.minecraft.client.input.KeyEvent")
            val arguments = if (version.newer) "event" else "key, scanCode, modifiers"
            w.block("public boolean keyPressed(${if (version.newer) "KeyEvent event" else "int key, int scanCode, int modifiers"})") {
                w.block("if (${if (version.newer) "!event.isEscape()" else "key != 256"} && getFocused() instanceof EditBox box && box.canConsumeInput())") {
                    w.line("box.keyPressed($arguments);")
                    w.line("return true;")
                }
                w.line("return super.keyPressed($arguments);")
            }
        }
        if (!version.newest) writeRender(w, version)
        writeBackground(w, screen, fields, clsName, pkg, version)
        writeLabels(w, screen, fields, version)
        if (screen.ofType(WidgetType.PROGRESS_BAR).isNotEmpty()) {
            w.line()
            w.block("private static int filled(double value, double max, int size)") {
                w.line("return max <= 0 ? 0 : (int) (size * Math.max(0, Math.min(1, value / max)));")
            }
        }
    }
    return w.build()
}

private fun writeRender(w: JavaWriter, version: McVersion) {
    w.line()
    w.annotation("Override")
    w.block("public void render(GuiGraphics graphics, int mouseX, int mouseY, float partialTick)") {
        if (!version.atLeast("1.20.2")) w.line("renderBackground(graphics);")
        w.line("super.render(graphics, mouseX, mouseY, partialTick);")
        w.line("renderTooltip(graphics, mouseX, mouseY);")
    }
}

private fun writeBackground(w: JavaWriter, screen: Screen, fields: Map<String, DataField>, clsName: String, pkg: String, version: McVersion) {
    fun fill(x: String, y: String, x2: String, y2: String, color: String) {
        w.line("graphics.fill($x, $y, $x2, $y2, $color);")
    }
    w.line()
    w.annotation("Override")
    val method = if (version.newest) "public void extractBackground(GuiGraphics graphics)" else "protected void renderBg(GuiGraphics graphics, float partialTick, int mouseX, int mouseY)"
    w.block(method) {
        if (version.newest) w.line("super.extractBackground(graphics);")
        w.line("int x = leftPos, y = topPos, right = x + imageWidth, bottom = y + imageHeight;")
        fill("x", "y", "right", "bottom", BLACK)
        fill("x + 1", "y + 1", "right - 1", "bottom - 1", SHADE)
        fill("x + 1", "y + 1", "right - 3", "bottom - 3", WHITE)
        fill("x + 3", "y + 3", "right - 3", "bottom - 3", PANEL)
        if (screen.ofType(WidgetType.SLOT).isNotEmpty() || screen.showPlayerInventory) {
            w.addImport("net.minecraft.world.inventory.Slot")
            w.block("for (Slot slot : menu.slots)") {
                w.line("int slotX = x + slot.x - 1, slotY = y + slot.y - 1;")
                fill("slotX", "slotY", "slotX + 18", "slotY + 18", WHITE)
                fill("slotX", "slotY", "slotX + 17", "slotY + 17", DARK)
                fill("slotX + 1", "slotY + 1", "slotX + 17", "slotY + 17", GREY)
            }
        }
        for (image in screen.ofType(WidgetType.IMAGE)) {
            w.addImport("net.minecraft.resources.ResourceLocation", "$pkg.$clsName")
            val location = version.location("$clsName.MOD_ID", "textures/gui/${image.texture}.png")
            var where = "$location, x + ${image.x}, y + ${image.y}, 0, 0, ${image.width}, ${image.height}, ${image.width}, ${image.height}"
            if (version.newest) {
                w.addImport("net.minecraft.client.gui.GuiPipeline")
                where = "GuiPipeline.TEXTURED, " + where
            } else if (version.newer) {
                w.addImport("net.minecraft.client.renderer.RenderPipelines")
                where = "RenderPipelines.GUI_TEXTURED, " + where
            } else if (version.modern) {
                w.addImport("net.minecraft.client.renderer.RenderType")
                where = "RenderType::guiTextured, " + where
            }
            w.line("graphics.blit($where);")
        }
        for (bar in screen.ofType(WidgetType.PROGRESS_BAR)) {
            val value = fields[bar.fieldName]?.let { "menu.entity.get${it.javaSuffix}()" } ?: "0"
            val full = fields[bar.maxValue.toString()]?.let { "menu.entity.get${it.javaSuffix}()" } ?: plain(bar.maxValue)
            val left = "x + ${bar.x}"
            val top = "y + ${bar.y}"
            val x2 = "x + ${bar.x + bar.width}"
            val y2 = "y + ${bar.y + bar.height}"
            fill(left, top, x2, y2, GREY)
            val color = "0xFF${hex(bar.color)}"
            if (bar.upward) {
                fill(left, "$y2 - filled($value, $full, ${bar.height})", x2, y2, color)
            } else {
                fill(left, top, "$left + filled($value, $full, ${bar.width})", y2, color)
            }
        }
    }
}

private fun writeLabels(w: JavaWriter, screen: Screen, fields: Map<String, DataField>, version: McVersion) {
    val labels = screen.ofType(WidgetType.LABEL)
    if (labels.isEmpty() && screen.showPlayerInventory) return
    w.line()
    w.annotation("Override")
    val text = if (version.newest) "text" else "drawString"
    val solid = if (version.newer) "FF" else ""  // a color without this can't be seen any more
    w.block("protected void ${if (version.newest) "extractLabels(GuiGraphics graphics)" else "renderLabels(GuiGraphics graphics, int mouseX, int mouseY)"}") {
        if (screen.showPlayerInventory) {
            w.line(if (version.newest) "super.extractLabels(graphics);" else "super.renderLabels(graphics, mouseX, mouseY);")
        } else {
            w.line("graphics.$text(font, title, titleLabelX, titleLabelY, 0x${solid}404040, false);")
        }
        for (label in labels) {
            w.line(
                "graphics.$text(font, ${labelText(label.text, fields)}, ${label.x}, ${label.y}, 0x$solid${hex(label.color)}, false);",
            )
        }
    }
}

/** A Java expression for a label, with the value of each {field}. */
private fun labelText(text: String, fields: Map<String, DataField>): String {
    val parts = mutableListOf<String>()
    var end = 0
    for (match in PLACEHOLDER.findAll(text)) {
        val field = fields[match.groupValues[1]] ?: continue
        val before = text.substring(end, match.range.first)
        if (before.isNotEmpty() || parts.isEmpty()) parts.add(toJavaString(before))
        val getter = "menu.entity.get${field.javaSuffix}()"
        parts.add(if (field.dataType == DataType.BLOCK_POS) "$getter.toShortString()" else getter)
        end = match.range.last + 1
    }
    if (text.drop(end).isNotEmpty() || parts.isEmpty()) parts.add(toJavaString(text.drop(end)))
    return parts.joinToString(" + ")
}

/** A method for each screen that no block opens. */
fun writeOpeners(w: JavaWriter, project: ModProject) {
    for (screen in project.screens) {
        if (blockOf(project, screen) != null) continue
        w.addImport(
            "net.minecraft.network.chat.Component", "net.minecraft.server.level.ServerPlayer", "net.minecraft.world.SimpleMenuProvider",
        )
        w.line()
        w.block("public static void open${screen.javaName}(ServerPlayer player)") {
            w.line("player.openMenu(new SimpleMenuProvider(")
            w.line("    (id, inventory, opener) -> new ${screen.menuClassName}(id, inventory),")
            w.line("    Component.translatable(\"${titleKey(project.modId, screen)}\")));")
        }
    }
}

