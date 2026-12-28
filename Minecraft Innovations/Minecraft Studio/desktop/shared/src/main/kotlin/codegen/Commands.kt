package mcstudio.codegen

import mcstudio.model.*

// Command Java codegen -- one Brigadier tree that all loaders share, and each loader's way to register it.

private const val BRIGADIER = "com.mojang.brigadier.arguments"
private const val ARGUMENTS = "net.minecraft.commands.arguments"
// Names a handler already uses
val RESERVED_NAMES = setOf("context", "source", "reply")

/** A type of argument: how Minecraft calls it, the Java type of the value, how to read it, and how a reply shows it. */
private class ArgumentInfo(val argument: String, val java: String, val read: String, val shown: String, vararg val imports: String)

private val TYPES: Map<ArgumentType, ArgumentInfo> = mapOf(
    ArgumentType.WORD to ArgumentInfo(
        "StringArgumentType.word()", "String", "StringArgumentType.getString", "{}", "$BRIGADIER.StringArgumentType",
    ),
    ArgumentType.STRING to ArgumentInfo(
        "StringArgumentType.string()", "String", "StringArgumentType.getString", "{}", "$BRIGADIER.StringArgumentType",
    ),
    ArgumentType.TEXT to ArgumentInfo(
        "StringArgumentType.greedyString()", "String", "StringArgumentType.getString", "{}", "$BRIGADIER.StringArgumentType",
    ),
    ArgumentType.INTEGER to ArgumentInfo(
        "IntegerArgumentType.integer({limits})", "int", "IntegerArgumentType.getInteger", "String.valueOf({})",
        "$BRIGADIER.IntegerArgumentType",
    ),
    ArgumentType.DECIMAL to ArgumentInfo(
        "FloatArgumentType.floatArg({limits})", "float", "FloatArgumentType.getFloat", "String.valueOf({})",
        "$BRIGADIER.FloatArgumentType",
    ),
    ArgumentType.BOOLEAN to ArgumentInfo(
        "BoolArgumentType.bool()", "boolean", "BoolArgumentType.getBool", "String.valueOf({})", "$BRIGADIER.BoolArgumentType",
    ),
    ArgumentType.PLAYER to ArgumentInfo(
        "EntityArgument.player()", "ServerPlayer", "EntityArgument.getPlayer", "{}.getDisplayName()",
        "$ARGUMENTS.EntityArgument", "net.minecraft.server.level.ServerPlayer",
    ),
    ArgumentType.PLAYERS to ArgumentInfo(
        "EntityArgument.players()", "Collection<ServerPlayer>", "EntityArgument.getPlayers", "String.valueOf({}.size())",
        "$ARGUMENTS.EntityArgument", "net.minecraft.server.level.ServerPlayer", "java.util.Collection",
    ),
    ArgumentType.ENTITY to ArgumentInfo(
        "EntityArgument.entity()", "Entity", "EntityArgument.getEntity", "{}.getDisplayName()",
        "$ARGUMENTS.EntityArgument", "net.minecraft.world.entity.Entity",
    ),
    ArgumentType.ENTITIES to ArgumentInfo(
        "EntityArgument.entities()", "Collection<? extends Entity>", "EntityArgument.getEntities", "String.valueOf({}.size())",
        "$ARGUMENTS.EntityArgument", "net.minecraft.world.entity.Entity", "java.util.Collection",
    ),
    ArgumentType.BLOCK_POS to ArgumentInfo(
        "BlockPosArgument.blockPos()", "BlockPos", "BlockPosArgument.getLoadedBlockPos", "{}.toShortString()",
        "$ARGUMENTS.coordinates.BlockPosArgument", "net.minecraft.core.BlockPos",
    ),
    ArgumentType.ITEM to ArgumentInfo(
        "ItemArgument.item(buildContext)", "Item", "ItemArgument.getItem", "new ItemStack({}).getHoverName()",
        "$ARGUMENTS.item.ItemArgument", "net.minecraft.world.item.Item",
    ),
    ArgumentType.BLOCK to ArgumentInfo(
        "BlockStateArgument.block(buildContext)", "BlockState", "BlockStateArgument.getBlock", "{}.getBlock().getName()",
        "$ARGUMENTS.blocks.BlockStateArgument", "net.minecraft.world.level.block.state.BlockState",
    ),
)
private val AFTER_READING = mapOf(ArgumentType.ITEM to ".getItem()", ArgumentType.BLOCK to ".getState()")
private val PLACEHOLDER = Regex("\\{([^{}\\s]+)\\}")

/** The arguments a reply asks for. */
fun placeholders(reply: String): List<String> = PLACEHOLDER.findAll(reply).map { it.groupValues[1] }.toList()

/** Each method that runs a command, with its command and the arguments before it. */
private typealias Handlers = LinkedHashMap<String, Pair<CommandNode, List<CommandNode>>>

/** Generate the class that registers a mod's commands and runs them. Bodies can use `LOGGER`. */
fun generateCommandsClass(commands: List<Command>, pkg: String, clsName: String, loader: String): String {
    val w = JavaWriter(pkg)
    w.addImport(
        "com.mojang.brigadier.CommandDispatcher", "net.minecraft.commands.CommandBuildContext",
        "net.minecraft.commands.CommandSourceStack", "net.minecraft.commands.Commands", "org.slf4j.Logger",
    )
    w.line()
    w.block("public class ${clsName}Commands") {
        w.field("private static final", "Logger", "LOGGER", "$clsName.LOGGER")
        w.line()
        if (loader in listOf("fabric", "quilt")) {
            w.addImport("net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback")
            w.block("public static void register()") {
                w.line(
                    "CommandRegistrationCallback.EVENT.register((dispatcher, buildContext, environment) -> addCommands(dispatcher, buildContext));",
                )
            }
        } else if (loader == "architectury") {
            w.addImport("dev.architectury.event.events.common.CommandRegistrationEvent")
            w.block("public static void register()") {
                w.line(
                    "CommandRegistrationEvent.EVENT.register((dispatcher, buildContext, selection) -> addCommands(dispatcher, buildContext));",
                )
            }
        } else {
            w.addImport("${if (loader == "forge") "net.minecraftforge" else "net.neoforged.neoforge"}.event.RegisterCommandsEvent")
            w.block("public static void register(RegisterCommandsEvent event)") {
                w.line("addCommands(event.getDispatcher(), event.getBuildContext());")
            }
        }
        w.line()
        val handlers: Handlers = linkedMapOf()
        w.block("private static void addCommands(CommandDispatcher<CommandSourceStack> dispatcher, CommandBuildContext buildContext)") {
            for (command in commands) {
                fun register(name: String) =
                    "dispatcher.register(${tree(w, clsName, command.root, emptyList(), handlers, name)});".split("\n").forEach { w.line(it) }
                if (command.aliases.isEmpty()) {
                    register(toJavaString(command.name))
                } else {
                    val names = (listOf(command.name) + command.aliases).joinToString(transform = ::toJavaString)
                    w.block("for (String name : new String[] {$names})") { register("name") }
                }
            }
        }
        for ((method, run) in handlers) writeHandler(w, method, run.first, run.second)
    }
    return w.build()
}

/** The builder expression of a node and everything under it, one call per line. `name` is Java for its name. */
private fun tree(
    w: JavaWriter, clsName: String, node: CommandNode, above: List<CommandNode>, handlers: Handlers, name: String = toJavaString(node.name),
): String {
    val path = above + node
    val lines = mutableListOf<String>()
    if (node.argument != null) {
        val type = TYPES.getValue(node.argument)
        w.addImport(*type.imports)
        lines.add("Commands.argument($name, ${type.argument.replace("{limits}", limits(node))})")
    } else {
        lines.add("Commands.literal($name)")
    }
    if (node.permission != 0) lines.add("    .requires(source -> source.hasPermission(${node.permission}))")
    if (node.runs) {
        var method = "run" + path.joinToString("") { toPascalCase(it.name) }
        if (method in handlers) method += "_${handlers.size}"
        handlers[method] = node to path.filter { it.argument != null }
        lines.add("    .executes(${clsName}Commands::$method)")
    }
    for (child in node.children) lines.add("    .then(${tree(w, clsName, child, path, handlers).replace("\n", "\n    ")})")
    return lines.joinToString("\n")
}

/** Brigadier takes no limits, a minimum, or both. */
private fun limits(node: CommandNode): String {
    if (node.minValue == null && node.maxValue == null) return ""
    val decimal = node.argument == ArgumentType.DECIMAL
    fun limit(number: Number) = number.shown + if (decimal) "f" else ""
    val low = node.minValue?.let(::limit) ?: if (decimal) "-Float.MAX_VALUE" else "Integer.MIN_VALUE"
    return if (node.maxValue == null) low else "$low, ${limit(node.maxValue)}"
}

private fun writeHandler(w: JavaWriter, method: String, node: CommandNode, arguments: List<CommandNode>) {
    w.addImport("com.mojang.brigadier.context.CommandContext", "com.mojang.brigadier.exceptions.CommandSyntaxException")
    w.line()
    w.block("private static int $method(CommandContext<CommandSourceStack> context) throws CommandSyntaxException") {
        w.line("CommandSourceStack source = context.getSource();")
        for (argument in arguments) {
            val type = TYPES.getValue(argument.argument!!)
            val after = AFTER_READING[argument.argument] ?: ""
            w.line("${type.java} ${argument.name} = ${type.read}(context, ${toJavaString(argument.name)})$after;")
        }
        if (node.reply != null) {
            w.addImport("net.minecraft.network.chat.Component")
            w.line("Component reply = ${reply(w, node.reply, arguments)};")
            w.line("source.sendSuccess(() -> reply, false);")
        }
        node.bodyLines.forEach { w.line(it) }
        val last = node.bodyLines.lastOrNull { it.isNotBlank() }.orEmpty().trim()
        if (!Regex("(return|throw)\\b").matchesAt(last, 0)) w.line("return 1;")
    }
}

private fun reply(w: JavaWriter, reply: String, arguments: List<CommandNode>): String {
    val types = arguments.associate { it.name to it.argument }
    val places = PLACEHOLDER.findAll(reply).toList()
    val texts = PLACEHOLDER.split(reply)  // before, between and after the places
    val pieces = mutableListOf(toJavaString(texts[0]))
    for ((place, after) in places.zip(texts.drop(1))) {
        val name = place.groupValues[1]
        val type = types[name]
        if (type == null) {
            pieces.add(toJavaString("{$name}$after"))
            continue
        }
        if (type == ArgumentType.ITEM) w.addImport("net.minecraft.world.item.ItemStack")
        pieces.add(TYPES.getValue(type).shown.replace("{}", name))
        if (after.isNotEmpty()) pieces.add(toJavaString(after))
    }
    return "Component.literal(${pieces[0]})" + pieces.drop(1).joinToString("") { ".append($it)" }
}
