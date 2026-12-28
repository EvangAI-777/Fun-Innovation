"""Screen Java codegen -- the menu both sides have, the screen only a player's game has, and their registration."""

from __future__ import annotations

import re

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.model.block import Block
from mcstudio.model.data import DataField, DataType
from mcstudio.model.packet import Packet, PacketDirection
from mcstudio.model.project import ModProject
from mcstudio.model.screen import Screen, Widget, WidgetType

TEXT_PACKET = "set_screen_text"
MAX_TEXT = 256
_PLACEHOLDER = re.compile(r"\{([a-z0-9_]+)\}")
_WHITE, _GREY, _PANEL, _SHADE, _DARK, _BLACK = "0xFFFFFFFF", "0xFF8B8B8B", "0xFFC6C6C6", "0xFF555555", "0xFF373737", "0xFF000000"


def title_key(mod_id: str, screen: Screen) -> str:
    return f"container.{mod_id}.{screen.screen_id.replace('/', '.')}"


def screen_of(project: ModProject, block: Block) -> Screen | None:
    """The screen that a block opens."""
    if not block.block_entity:
        return None
    return next((s for s in project.screens if s.block and block_of(project, s) is block), None)


def block_of(project: ModProject, screen: Screen) -> Block | None:
    name = (screen.block or "").removeprefix(f"{project.mod_id}:")
    return next((b for b in project.blocks if b.block_id == name and b.block_entity), None)


def placeholders(text: str) -> list[str]:
    return _PLACEHOLDER.findall(text)


def text_packet(project: ModProject) -> Packet | None:
    """What a screen sends when a player types in a text field."""
    screens = [s for s in project.screens if s.of_type(WidgetType.TEXT_FIELD)]
    if not screens:
        return None
    return Packet(
        TEXT_PACKET, PacketDirection.TO_SERVER,
        [DataField("menu_id"), DataField("text_field"), DataField("text", DataType.TEXT)],
        [
            f"if (player.containerMenu.containerId != menuId || text.length() > {MAX_TEXT}) return;",
            *(
                f"if (player.containerMenu instanceof {s.menu_class_name} menu && menu.stillValid(player)) menu.setText(textField, text);"
                for s in screens
            ),
        ],
    )


def _slots(screen: Screen) -> list[Widget]:
    """Slots that take items first, so that shift-clicking only fills those."""
    return sorted(screen.of_type(WidgetType.SLOT), key=lambda w: w.take_only)


def generate_menu_class(screen: Screen, block: Block | None, pkg: str, cls_name: str, get: str = "", version: McVersion | None = None) -> str:
    name = screen.menu_class_name
    slots = _slots(screen)
    size = block.block_entity.inventory_size if block else 0
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(
        "net.minecraft.world.entity.player.Inventory", "net.minecraft.world.entity.player.Player",
        "net.minecraft.world.inventory.AbstractContainerMenu", "net.minecraft.world.item.ItemStack",
    )
    if slots or screen.show_player_inventory:
        w.add_import("net.minecraft.world.inventory.Slot")
    w.line()
    w.open_block(f"public class {name} extends AbstractContainerMenu")
    if block:
        entity = block.entity_class_name
        w.add_import("net.minecraft.core.BlockPos", "net.minecraft.world.Container")
        w.field("public final", entity, "entity")
        w.line()
        w.comment("For the player's game, which finds the block's data by its position")
        w.open_block(f"public {name}(int id, Inventory inventory, BlockPos pos)")
        container = ""
        if size:
            w.add_import("net.minecraft.world.SimpleContainer")
            container = f", new SimpleContainer({size})"
        w.line(f"this(id, inventory, ({entity}) inventory.player.level().getBlockEntity(pos){container});")
        w.close_block()
        w.line()
        if size:
            w.open_block(f"public {name}(int id, Inventory inventory, {entity} entity)")
            w.line("this(id, inventory, entity, entity);")
            w.close_block()
            w.line()
            w.open_block(f"private {name}(int id, Inventory inventory, {entity} entity, Container container)")
        else:
            w.open_block(f"public {name}(int id, Inventory inventory, {entity} entity)")
    else:
        w.open_block(f"public {name}(int id, Inventory inventory)")
    w.line(f"super({cls_name}Screens.{screen.java_constant}{get}, id);")
    if block:
        w.line("this.entity = entity;")
    for slot in slots:
        # 26.4 wants to know what a slot is for, so that players can get around with a keyboard
        section = f", Slot.Section.{'RESULT' if slot.take_only else 'CONTAINER'}" if version and version.newest else ""
        new = f"new Slot(container, {slot.slot}, {slot.x + 1}, {slot.y + 1}{section})"
        if slot.take_only:
            w.open_block(f"addSlot({new}")
            w.annotation("Override")
            w.open_block("public boolean mayPlace(ItemStack stack)")
            w.line("return false;")
            w.close_block()
            w.close_block(");")
        else:
            w.line(f"addSlot({new});")
    if screen.show_player_inventory:
        left, top = (screen.width - 162) // 2 + 1, screen.height - 82
        w.open_block("for (int slot = 0; slot < 36; slot++)")
        w.comment("The first nine are the hotbar, which goes at the bottom")
        w.line(f"int y = slot < 9 ? {top + 58} : {top} + (slot / 9 - 1) * 18;")
        w.line(f"addSlot(new Slot(inventory, slot, {left} + slot % 9 * 18, y{', slot < 9 ? Slot.Section.HOTBAR : Slot.Section.INVENTORY' if version and version.newest else ''}));")
        w.close_block()
    w.close_block()

    _write_quick_move(w, len(slots), sum(not s.take_only for s in slots))
    w.line()
    w.annotation("Override")
    w.open_block("public boolean stillValid(Player player)")
    w.line("return Container.stillValidBlockEntity(entity, player);" if block else "return true;")
    w.close_block()
    _write_buttons(w, screen.of_type(WidgetType.BUTTON))
    fields = screen.of_type(WidgetType.TEXT_FIELD)
    if block and fields:
        w.line()
        w.comment("Runs on the server after a player types in a text field")
        w.open_block("public void setText(int textField, String text)")
        w.open_block("switch (textField)")
        for number, widget in enumerate(fields):
            w.line(f"case {number} -> entity.set{DataField(widget.field_name).java_suffix}(text);")
        w.line("default -> { }")
        w.close_block()
        w.close_block()
    w.close_block()
    return w.build()


def _write_quick_move(w: JavaWriter, slots: int, fillable: int) -> None:
    w.line()
    w.comment("Shift-clicking moves a stack between the block and the player")
    w.annotation("Override")
    w.open_block("public ItemStack quickMoveStack(Player player, int index)")
    if slots:
        w.line("Slot slot = slots.get(index);")
        w.line("if (!slot.hasItem()) return ItemStack.EMPTY;")
        w.line("ItemStack stack = slot.getItem();")
        w.line("ItemStack before = stack.copy();")
        w.line(f"boolean moved = index < {slots}")
        w.line(f"    ? moveItemStackTo(stack, {slots}, slots.size(), true)")
        w.line(f"    : moveItemStackTo(stack, 0, {fillable}, false);")
        w.line("if (!moved || stack.getCount() == before.getCount()) return ItemStack.EMPTY;")
        w.line("if (stack.isEmpty()) slot.setByPlayer(ItemStack.EMPTY);")
        w.line("else slot.setChanged();")
        w.line("slot.onTake(player, stack);")
        w.line("return before;")
    else:
        w.line("return ItemStack.EMPTY;")
    w.close_block()


def _write_buttons(w: JavaWriter, buttons: list[Widget]) -> None:
    if not buttons:
        return
    w.add_import("net.minecraft.server.level.ServerPlayer")
    w.line()
    w.comment("Runs on the server when a player clicks a button")
    w.annotation("Override")
    w.open_block("public boolean clickMenuButton(Player clicker, int button)")
    w.line("if (!(clicker instanceof ServerPlayer player)) return false;")
    w.open_block("switch (button)")
    for number, widget in enumerate(buttons):
        w.open_block(f"case {number} ->")
        for line in widget.body_lines:
            w.line(line)
        w.close_block()
    w.open_block("default ->")
    w.line("return false;")
    w.close_block()
    w.close_block()
    w.line("return true;")
    w.close_block()


def _java_value(field: DataField, value: str) -> str:
    """A plain number with the ending Java wants for it. Anything else is Java already."""
    if re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
        return value.strip() + {DataType.DECIMAL: "f", DataType.LONG: "L"}.get(field.data_type, "")
    return value


def generate_screen_class(
    screen: Screen, block: Block | None, pkg: str, cls_name: str, version: McVersion, packets: list[Packet] | None = None,
) -> str:
    name, menu = screen.screen_class_name, screen.menu_class_name
    fields = {f.name: f for f in block.block_entity.fields} if block else {}
    w = JavaWriter()
    w.set_package(f"{pkg}.client")
    w.add_import(
        f"{pkg}.{menu}",
        "net.minecraft.client.gui.GuiGraphics",
        "net.minecraft.client.gui.screens.inventory.AbstractContainerScreen",
        "net.minecraft.network.chat.Component",
        "net.minecraft.world.entity.player.Inventory",
    )
    w.line()
    w.open_block(f"public class {name} extends AbstractContainerScreen<{menu}>")
    text_fields = screen.of_type(WidgetType.TEXT_FIELD)
    for number, _ in enumerate(text_fields):
        w.add_import("net.minecraft.client.gui.components.EditBox")
        w.field("private", "EditBox", f"textField{number}")
    if text_fields:
        w.line()
    w.open_block(f"public {name}({menu} menu, Inventory inventory, Component title)")
    if version.newest:
        w.line(f"super(menu, inventory, title, {screen.width}, {screen.height});")
    else:
        w.line("super(menu, inventory, title);")
        w.line(f"imageWidth = {screen.width};")
        w.line(f"imageHeight = {screen.height};")
    if screen.show_player_inventory:
        w.line(f"inventoryLabelX = {(screen.width - 162) // 2 + 1};")
        w.line(f"inventoryLabelY = {screen.height - 94};")
    w.close_block()

    buttons = screen.of_type(WidgetType.BUTTON)
    if buttons or text_fields:
        w.line()
        w.annotation("Override")
        w.open_block("protected void init()")
        w.line("super.init();")
        for number, b in enumerate(buttons):
            w.add_import("net.minecraft.client.gui.components.Button")
            packet = next((p for p in packets or [] if p.packet_id == b.packet), None)
            clicks = []
            if b.body_lines or not packet:
                clicks.append(f"minecraft.gameMode.handleInventoryButtonClick(menu.containerId, {number})")
            if packet:
                w.add_import(f"{pkg}.{packet.java_class_name}")
                values = ", ".join(_java_value(f, v) for f, v in zip(packet.fields, b.packet_values))
                clicks.append(f"{cls_name}ClientNetwork.sendToServer(new {packet.java_class_name}({values}))")
            w.line(f"addRenderableWidget(Button.builder(Component.literal({to_java_string(b.text)}), button ->")
            w.line(f"    {clicks[0]})" if len(clicks) == 1 else f"    {{ {' '.join(c + ';' for c in clicks)} }})")
            w.line(f"    .bounds(leftPos + {b.x}, topPos + {b.y}, {b.width}, {b.height}).build());")
        for number, t in enumerate(text_fields):
            w.add_import(f"{pkg}.SetScreenTextPacket")
            box, getter = f"textField{number}", f"menu.entity.get{DataField(t.field_name).java_suffix}()"
            w.line(
                f"{box} = addRenderableWidget(new EditBox(font, leftPos + {t.x}, topPos + {t.y}, {t.width}, {t.height}, "
                "Component.empty()));"
            )
            w.line(f"{box}.setMaxLength({MAX_TEXT});")
            w.line(f"{box}.setValue({getter});")
            w.line(
                f"{box}.setResponder(text -> {cls_name}ClientNetwork.sendToServer("
                f"new SetScreenTextPacket(menu.containerId, {number}, text)));"
            )
        w.close_block()
    if text_fields:
        w.line()
        w.comment("Without this, typing an E in a text field would close the screen")
        w.annotation("Override")
        parameters, arguments, key = "int key, int scanCode, int modifiers", "key, scanCode, modifiers", "key"
        if version.newer:
            w.add_import("net.minecraft.client.input.KeyEvent")
            parameters, arguments, key = "KeyEvent event", "event", "event.key()"
        w.open_block(f"public boolean keyPressed({parameters})")
        w.open_block(f"if ({'!event.isEscape()' if version.newer else key + ' != 256'} && getFocused() instanceof EditBox box && box.canConsumeInput())")
        w.line(f"box.keyPressed({arguments});")
        w.line("return true;")
        w.close_block()
        w.line(f"return super.keyPressed({arguments});")
        w.close_block()

    if not version.newest:
        _write_render(w, version)
    _write_background(w, screen, fields, cls_name, pkg, version)
    _write_labels(w, screen, fields, version)
    if screen.of_type(WidgetType.PROGRESS_BAR):
        w.line()
        w.open_block("private static int filled(double value, double max, int size)")
        w.line("return max <= 0 ? 0 : (int) (size * Math.max(0, Math.min(1, value / max)));")
        w.close_block()
    w.close_block()
    return w.build()


def _write_render(w: JavaWriter, version: McVersion) -> None:
    w.line()
    w.annotation("Override")
    w.open_block("public void render(GuiGraphics graphics, int mouseX, int mouseY, float partialTick)")
    if not version.at_least("1.20.2"):
        w.line("renderBackground(graphics);")
    w.line("super.render(graphics, mouseX, mouseY, partialTick);")
    w.line("renderTooltip(graphics, mouseX, mouseY);")
    w.close_block()


def _write_background(w: JavaWriter, screen: Screen, fields: dict, cls_name: str, pkg: str, version: McVersion) -> None:
    def fill(x: str, y: str, x2: str, y2: str, color: str) -> None:
        w.line(f"graphics.fill({x}, {y}, {x2}, {y2}, {color});")

    w.line()
    w.annotation("Override")
    if version.newest:
        w.open_block("public void extractBackground(GuiGraphics graphics)")
        w.line("super.extractBackground(graphics);")
    else:
        w.open_block("protected void renderBg(GuiGraphics graphics, float partialTick, int mouseX, int mouseY)")
    w.line("int x = leftPos, y = topPos, right = x + imageWidth, bottom = y + imageHeight;")
    fill("x", "y", "right", "bottom", _BLACK)
    fill("x + 1", "y + 1", "right - 1", "bottom - 1", _SHADE)
    fill("x + 1", "y + 1", "right - 3", "bottom - 3", _WHITE)
    fill("x + 3", "y + 3", "right - 3", "bottom - 3", _PANEL)
    if screen.of_type(WidgetType.SLOT) or screen.show_player_inventory:
        w.add_import("net.minecraft.world.inventory.Slot")
        w.open_block("for (Slot slot : menu.slots)")
        w.line("int slotX = x + slot.x - 1, slotY = y + slot.y - 1;")
        fill("slotX", "slotY", "slotX + 18", "slotY + 18", _WHITE)
        fill("slotX", "slotY", "slotX + 17", "slotY + 17", _DARK)
        fill("slotX + 1", "slotY + 1", "slotX + 17", "slotY + 17", _GREY)
        w.close_block()
    for image in screen.of_type(WidgetType.IMAGE):
        w.add_import("net.minecraft.resources.ResourceLocation", f"{pkg}.{cls_name}")
        location = version.location(f"{cls_name}.MOD_ID", f"textures/gui/{image.texture}.png")
        where = f"{location}, x + {image.x}, y + {image.y}, 0, 0, {image.width}, {image.height}, {image.width}, {image.height}"
        if version.newest:
            w.add_import("net.minecraft.client.gui.GuiPipeline")
            where = "GuiPipeline.TEXTURED, " + where
        elif version.newer:
            w.add_import("net.minecraft.client.renderer.RenderPipelines")
            where = "RenderPipelines.GUI_TEXTURED, " + where
        elif version.modern:
            w.add_import("net.minecraft.client.renderer.RenderType")
            where = "RenderType::guiTextured, " + where
        w.line(f"graphics.blit({where});")
    for bar in screen.of_type(WidgetType.PROGRESS_BAR):
        value = f"menu.entity.get{fields[bar.field_name].java_suffix}()" if bar.field_name in fields else "0"
        full = f"menu.entity.get{fields[bar.max_value].java_suffix}()" if bar.max_value in fields else str(bar.max_value)
        left, top = f"x + {bar.x}", f"y + {bar.y}"
        x2, y2 = f"x + {bar.x + bar.width}", f"y + {bar.y + bar.height}"
        fill(left, top, x2, y2, _GREY)
        color = f"0xFF{bar.color:06X}"
        if bar.upward:
            fill(left, f"{y2} - filled({value}, {full}, {bar.height})", x2, y2, color)
        else:
            fill(left, top, f"{left} + filled({value}, {full}, {bar.width})", y2, color)
    w.close_block()


def _write_labels(w: JavaWriter, screen: Screen, fields: dict, version: McVersion) -> None:
    labels = screen.of_type(WidgetType.LABEL)
    if not labels and screen.show_player_inventory:
        return
    w.line()
    w.annotation("Override")
    text = "text" if version.newest else "drawString"
    solid = "FF" if version.newer else ""  # a color without this can't be seen any more
    w.open_block(f"protected void {'extractLabels(GuiGraphics graphics)' if version.newest else 'renderLabels(GuiGraphics graphics, int mouseX, int mouseY)'}")
    if screen.show_player_inventory:
        w.line("super.extractLabels(graphics);" if version.newest else "super.renderLabels(graphics, mouseX, mouseY);")
    else:
        w.line(f"graphics.{text}(font, title, titleLabelX, titleLabelY, 0x{solid}404040, false);")
    for label in labels:
        w.line(f"graphics.{text}(font, {_label_text(label.text, fields)}, {label.x}, {label.y}, 0x{solid}{label.color:06X}, false);")
    w.close_block()


def _label_text(text: str, fields: dict[str, DataField]) -> str:
    """A Java expression for a label, with the value of each {field}."""
    parts, end = [], 0
    for match in _PLACEHOLDER.finditer(text):
        field = fields.get(match[1])
        if not field:
            continue
        if text[end:match.start()] or not parts:
            parts.append(to_java_string(text[end:match.start()]))
        getter = f"menu.entity.get{field.java_suffix}()"
        parts.append(f"{getter}.toShortString()" if field.data_type == DataType.BLOCK_POS else getter)
        end = match.end()
    if text[end:] or not parts:
        parts.append(to_java_string(text[end:]))
    return " + ".join(parts)


def write_openers(w: JavaWriter, project: ModProject) -> None:
    """A method for each screen that no block opens."""
    for screen in project.screens:
        if block_of(project, screen):
            continue
        w.add_import(
            "net.minecraft.network.chat.Component", "net.minecraft.server.level.ServerPlayer",
            "net.minecraft.world.SimpleMenuProvider",
        )
        w.line()
        w.open_block(f"public static void open{screen.java_name}(ServerPlayer player)")
        w.line("player.openMenu(new SimpleMenuProvider(")
        w.line(f"    (id, inventory, opener) -> new {screen.menu_class_name}(id, inventory),")
        w.line(f'    Component.translatable("{title_key(project.mod_id, screen)}")));')
        w.close_block()
