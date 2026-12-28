package mcstudio.model

// Events, commands, packets, attachments, settings and screens: what runs, and what players type and click.

enum class EventType {
    PLAYER_JOIN, PLAYER_LEAVE, PLAYER_RESPAWN, PLAYER_ATTACK_ENTITY, PLAYER_INTERACT_BLOCK, BLOCK_BREAK, BLOCK_PLACE, ENTITY_SPAWN,
    ENTITY_DEATH, SERVER_STARTING, SERVER_STARTED, SERVER_STOPPING, WORLD_TICK, WORLD_LOAD,
}

enum class EventPriority { HIGHEST, HIGH, NORMAL, LOW, LOWEST }

data class EventHandler(val eventType: EventType, val handlerName: String, val priority: EventPriority, val bodyLines: List<String>) {
    fun data() = mapOf("event_type" to eventType.id, "handler_name" to handlerName, "priority" to priority.id, "body_lines" to bodyLines)

    companion object {
        fun read(data: Thing) = Fields(data, "an event handler").run {
            EventHandler(kind("event_type"), text("handler_name"), kind("priority", EventPriority.NORMAL), texts("body_lines"))
        }
    }
}

/** What a player can type for an argument. */
enum class ArgumentType {
    WORD,  // without spaces
    STRING,  // in quotes if it has spaces
    TEXT,  // everything to the end of the line
    INTEGER, DECIMAL, BOOLEAN, PLAYER, PLAYERS, ENTITY, ENTITIES, BLOCK_POS, ITEM, BLOCK,
}

private val WORD = Regex("[A-Za-z0-9_.+-]+")

/**
 * A word of a command, or an argument when it has an `argument` type. It can be run when it has a `reply` or `bodyLines`. The
 * reply can use arguments, as in "Healed {target}". The body is Java, with `context`, `source` and a variable for each argument.
 */
data class CommandNode(
    val name: String,
    val argument: ArgumentType?,
    val minValue: Number?,  // for integer and decimal
    val maxValue: Number?,
    val reply: String?,
    val permission: Int,  // 0 = everyone, 2 = operators and command blocks, 4 = server owners
    val bodyLines: List<String>,
    val children: List<CommandNode>,
) {
    init {
        require(WORD.matches(name)) {
            "Invalid command word: ${quoted(name)}. It can only have letters, digits, underscore, dot, plus and hyphen, " +
                "and it doesn't start with a slash."
        }
        require(permission in 0..4) { "Permission must be 0-4, got $permission" }
    }

    fun data(): Thing = mapOf("name" to name).with("argument", argument?.id) +
        listOfNotNull(minValue?.let { "min_value" to it }, maxValue?.let { "max_value" to it }, reply?.let { "reply" to it }) +
        mapOf("permission" to permission, "body_lines" to bodyLines, "children" to children.map { it.data() })

    companion object {
        fun read(data: Thing): CommandNode = Fields(data, "a command").run {
            CommandNode(
                text("name"), if (any("argument") == "") null else kindOrNull<ArgumentType>("argument"), numberOrNull("min_value"),
                numberOrNull("max_value"), textOrNull("reply"), whole("permission", 0), texts("body_lines"), things("children", ::read),
            )
        }
    }
}

/** A command such as /heal. Aliases are other names for all of it. */
data class Command(val root: CommandNode, val aliases: List<String>) {
    val name get() = root.name

    init {
        require(root.argument == null) { "Command ${quoted(name)} has to start with a word, not an argument" }
        aliases.find { !WORD.matches(it) }?.let { throw IllegalArgumentException("Invalid alias: ${quoted(it)}") }
    }

    fun data(): Thing = root.data() + ("aliases" to aliases)

    companion object {
        fun read(data: Thing) = Command(CommandNode.read(data), Fields(data, "a command").texts("aliases"))
    }
}

enum class PacketDirection { TO_SERVER, TO_CLIENT }

/**
 * A message with typed fields. `bodyLines` are Java that runs when it arrives, with every field by its name (`burn_time` is
 * `burnTime`) and `player`: on the server the one who sent it, and in the player's game the player. There, `client` is
 * Minecraft itself.
 */
data class Packet(val packetId: String, val direction: PacketDirection, val fields: List<DataField>, val bodyLines: List<String>) {
    init {
        checkId(packetId, "packet")
    }

    fun data() = mapOf("packet_id" to packetId, "direction" to direction.id, "fields" to fields.map { it.data() }, "body_lines" to bodyLines)

    companion object {
        fun read(data: Thing) = Fields(data, "a packet").run {
            Packet(text("packet_id"), kind("direction", PacketDirection.TO_SERVER), things("fields", DataField::read), texts("body_lines"))
        }
    }
}

enum class AttachmentTarget { PLAYER, ENTITY, CHUNK, WORLD }

/** Values a mod saves on players, mobs, chunks and worlds that aren't its own. */
data class Attachment(
    val attachmentId: String, val target: AttachmentTarget, val fields: List<DataField>,
    val copyOnDeath: Boolean,  // whether a player keeps them after dying
) {
    init {
        checkId(attachmentId, "attachment")
    }

    fun data() = mapOf(
        "attachment_id" to attachmentId, "target" to target.id, "fields" to fields.map { it.data() }, "copy_on_death" to copyOnDeath,
    )

    companion object {
        fun read(data: Thing) = Fields(data, "an attachment").run {
            Attachment(text("attachment_id"), kind("target", AttachmentTarget.PLAYER), things("fields", DataField::read), yes("copy_on_death"))
        }
    }
}

/** One setting. The type is bool, int, float or string. */
data class ConfigEntry(
    val key: String, val valueType: String, val default: Any?, val comment: String, val minValue: Number?, val maxValue: Number?,
) {
    init {
        require(valueType in TYPES) { "Invalid value_type: ${quoted(valueType)}. Must be one of (${TYPES.joinToString { "'$it'" }})" }
    }

    fun data(): Thing = mapOf("key" to key, "value_type" to valueType, "default" to default)
        .with("comment", comment).with("min_value", minValue).with("max_value", maxValue)

    companion object {
        private val TYPES = listOf("bool", "int", "float", "string")

        fun read(data: Thing) = Fields(data, "a setting").run {
            require("default" in data) { "There is no default for a setting" }
            ConfigEntry(text("key"), text("value_type"), any("default"), text("comment", ""), numberOrNull("min_value"), numberOrNull("max_value"))
        }
    }
}

data class ConfigSection(val name: String, val entries: List<ConfigEntry>, val comment: String) {
    fun data() = mapOf("name" to name, "entries" to entries.map { it.data() }).with("comment", comment)

    companion object {
        fun read(data: Thing) = Fields(data, "a section of the settings").run {
            ConfigSection(text("name"), things("entries", ConfigEntry::read), text("comment", ""))
        }
    }
}

data class ModConfig(val sections: List<ConfigSection>) {
    fun data() = mapOf("sections" to sections.map { it.data() })

    companion object {
        fun read(data: Thing) = ModConfig(Fields(data, "the settings").things("sections", ConfigSection::read))
    }
}

/** What can be on a screen, with the size it has when the file says none. */
enum class WidgetType(val width: Int, val height: Int) {
    SLOT(18, 18), BUTTON(60, 20), LABEL(0, 9), PROGRESS_BAR(24, 6), TEXT_FIELD(80, 14), IMAGE(16, 16),
}

/** One thing on a screen. `x` and `y` count pixels from the screen's top left corner. Fields are those of the block entity. */
data class Widget(
    val widgetType: WidgetType,
    val x: Int,
    val y: Int,
    val width: Int,
    val height: Int,
    val text: String,  // of a button or a label. A label can show fields: "Fuel: {fuel}"
    val color: Int,  // of a label or a bar
    val slot: Int,  // which slot of the block's inventory
    val takeOnly: Boolean,  // a slot that players can't put anything in
    val fieldName: String,  // what a bar shows, or a text field changes
    val maxValue: Any,  // when a bar is full: a number, or the name of a field
    val upward: Boolean,  // a bar that fills from the bottom instead of from the left
    val texture: String,  // an image's file in textures/gui, without .png
    val bodyLines: List<String>,  // Java a button runs on the server, with player and entity
    val packet: String,  // a packet of the mod that a button sends to the server
    val packetValues: List<String>,  // Java for each of its fields, with menu and minecraft
) {
    init {
        require(width >= 0 && height >= 0) { "A widget can't have a negative size, got ${width}x$height" }
        require(color in 0..0xFFFFFF) { "Colors go from 0x000000 to 0xFFFFFF, got $color" }
    }

    fun data(): Thing = mapOf(
        "widget_type" to widgetType.id, "x" to x, "y" to y, "width" to width, "height" to height, "text" to text, "color" to color,
        "slot" to slot, "take_only" to takeOnly, "field_name" to fieldName, "max_value" to maxValue, "upward" to upward,
        "texture" to texture, "body_lines" to bodyLines,
    ) + if (packet.isEmpty()) emptyMap() else mapOf("packet" to packet, "packet_values" to packetValues)

    companion object {
        fun read(data: Thing) = exactly(data, "a widget") {
            val type = kind<WidgetType>("widget_type")
            val (width, height) = whole("width", type.width) to whole("height", type.height)
            val slot = type == WidgetType.SLOT  // always has the same size
            Widget(
                type, whole("x"), whole("y"), if (slot) type.width else width, if (slot) type.height else height, text("text", ""),
                whole("color", 0x404040), whole("slot", 0), yes("take_only"), text("field_name", ""), any("max_value") ?: 100,
                yes("upward"), text("texture", ""), texts("body_lines"), text("packet", ""), texts("packet_values"),
            )
        }
    }
}

/** A window. One with a `block` opens when a player right-clicks that block, and shows its block entity. */
data class Screen(
    val screenId: String, val title: String, val block: String?, val width: Int, val height: Int, val widgets: List<Widget>,
    val showPlayerInventory: Boolean,
) {
    init {
        checkId(screenId, "screen")
    }

    fun data() = mapOf(
        "screen_id" to screenId, "title" to title, "block" to block, "width" to width, "height" to height,
        "widgets" to widgets.map { it.data() }, "show_player_inventory" to showPlayerInventory,
    )

    companion object {
        /** gem_furnace is called Gem Furnace. */
        private fun titleOf(id: String) =
            Regex("[a-z]+").replace(id.replace(Regex("[_./-]+"), " ").trim()) { it.value.replaceFirstChar(Char::uppercaseChar) }

        fun read(data: Thing) = Fields(data, "a screen").run {
            val id = text("screen_id")
            Screen(
                id, text("title", "").ifEmpty { titleOf(id) }, textOrNull("block"), whole("width", 176), whole("height", 166),
                things("widgets", Widget::read), yes("show_player_inventory", true),
            )
        }
    }
}
