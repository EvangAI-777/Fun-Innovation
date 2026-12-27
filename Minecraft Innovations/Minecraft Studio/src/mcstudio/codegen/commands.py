"""Command Java codegen -- one Brigadier tree that all loaders share, and each loader's way to register it."""

from __future__ import annotations

import re

from mcstudio.codegen.java import JavaWriter, to_java_string, to_pascal_case
from mcstudio.model.command import ArgumentType, Command, CommandNode

_BRIGADIER = "com.mojang.brigadier.arguments"
_ARGUMENTS = "net.minecraft.commands.arguments"

# Names a handler already uses
RESERVED_NAMES = {"context", "source", "reply"}

# Type -> (argument, Java type of the value, how to read it, how a reply shows it, imports)
_TYPES: dict[ArgumentType, tuple[str, str, str, str, list[str]]] = {
    ArgumentType.WORD: (
        "StringArgumentType.word()", "String", "StringArgumentType.getString", "{}", [f"{_BRIGADIER}.StringArgumentType"]),
    ArgumentType.STRING: (
        "StringArgumentType.string()", "String", "StringArgumentType.getString", "{}", [f"{_BRIGADIER}.StringArgumentType"]),
    ArgumentType.TEXT: (
        "StringArgumentType.greedyString()", "String", "StringArgumentType.getString", "{}",
        [f"{_BRIGADIER}.StringArgumentType"]),
    ArgumentType.INTEGER: (
        "IntegerArgumentType.integer({limits})", "int", "IntegerArgumentType.getInteger", "String.valueOf({})",
        [f"{_BRIGADIER}.IntegerArgumentType"]),
    ArgumentType.DECIMAL: (
        "FloatArgumentType.floatArg({limits})", "float", "FloatArgumentType.getFloat", "String.valueOf({})",
        [f"{_BRIGADIER}.FloatArgumentType"]),
    ArgumentType.BOOLEAN: (
        "BoolArgumentType.bool()", "boolean", "BoolArgumentType.getBool", "String.valueOf({})",
        [f"{_BRIGADIER}.BoolArgumentType"]),
    ArgumentType.PLAYER: (
        "EntityArgument.player()", "ServerPlayer", "EntityArgument.getPlayer", "{}.getDisplayName()",
        [f"{_ARGUMENTS}.EntityArgument", "net.minecraft.server.level.ServerPlayer"]),
    ArgumentType.PLAYERS: (
        "EntityArgument.players()", "Collection<ServerPlayer>", "EntityArgument.getPlayers", "String.valueOf({}.size())",
        [f"{_ARGUMENTS}.EntityArgument", "net.minecraft.server.level.ServerPlayer", "java.util.Collection"]),
    ArgumentType.ENTITY: (
        "EntityArgument.entity()", "Entity", "EntityArgument.getEntity", "{}.getDisplayName()",
        [f"{_ARGUMENTS}.EntityArgument", "net.minecraft.world.entity.Entity"]),
    ArgumentType.ENTITIES: (
        "EntityArgument.entities()", "Collection<? extends Entity>", "EntityArgument.getEntities",
        "String.valueOf({}.size())",
        [f"{_ARGUMENTS}.EntityArgument", "net.minecraft.world.entity.Entity", "java.util.Collection"]),
    ArgumentType.BLOCK_POS: (
        "BlockPosArgument.blockPos()", "BlockPos", "BlockPosArgument.getLoadedBlockPos", "{}.toShortString()",
        [f"{_ARGUMENTS}.coordinates.BlockPosArgument", "net.minecraft.core.BlockPos"]),
    ArgumentType.ITEM: (
        "ItemArgument.item(buildContext)", "Item", "ItemArgument.getItem", "new ItemStack({}).getHoverName()",
        [f"{_ARGUMENTS}.item.ItemArgument", "net.minecraft.world.item.Item"]),
    ArgumentType.BLOCK: (
        "BlockStateArgument.block(buildContext)", "BlockState", "BlockStateArgument.getBlock", "{}.getBlock().getName()",
        [f"{_ARGUMENTS}.blocks.BlockStateArgument", "net.minecraft.world.level.block.state.BlockState"]),
}
_AFTER_READING = {ArgumentType.ITEM: ".getItem()", ArgumentType.BLOCK: ".getState()"}

_PLACEHOLDER = re.compile(r"\{([^{}\s]+)\}")


def placeholders(reply: str) -> list[str]:
    """The arguments a reply asks for."""
    return _PLACEHOLDER.findall(reply)


def generate_commands_class(commands: list[Command], pkg: str, cls_name: str, loader: str) -> str:
    """Generate the class that registers a mod's commands and runs them. Bodies can use ``LOGGER``."""
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(
        "com.mojang.brigadier.CommandDispatcher",
        "net.minecraft.commands.CommandBuildContext",
        "net.minecraft.commands.CommandSourceStack",
        "net.minecraft.commands.Commands",
        "org.slf4j.Logger",
    )
    w.line()
    w.open_block(f"public class {cls_name}Commands")
    w.field("private static final", "Logger", "LOGGER", f"{cls_name}.LOGGER")
    w.line()
    if loader in ("fabric", "quilt"):
        w.add_import("net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback")
        w.open_block("public static void register()")
        w.line(
            "CommandRegistrationCallback.EVENT.register("
            "(dispatcher, buildContext, environment) -> addCommands(dispatcher, buildContext));"
        )
    elif loader == "architectury":
        w.add_import("dev.architectury.event.events.common.CommandRegistrationEvent")
        w.open_block("public static void register()")
        w.line(
            "CommandRegistrationEvent.EVENT.register("
            "(dispatcher, buildContext, selection) -> addCommands(dispatcher, buildContext));"
        )
    else:
        package = "net.minecraftforge" if loader == "forge" else "net.neoforged.neoforge"
        w.add_import(f"{package}.event.RegisterCommandsEvent")
        w.open_block("public static void register(RegisterCommandsEvent event)")
        w.line("addCommands(event.getDispatcher(), event.getBuildContext());")
    w.close_block()
    w.line()

    handlers: dict[str, tuple[CommandNode, list[CommandNode]]] = {}
    w.open_block(
        "private static void addCommands(CommandDispatcher<CommandSourceStack> dispatcher, CommandBuildContext buildContext)"
    )
    for command in commands:
        if command.aliases:
            names = ", ".join(to_java_string(n) for n in [command.name, *command.aliases])
            w.open_block(f"for (String name : new String[] {{{names}}})")
            tree = _tree(w, cls_name, command, [], handlers, "name")
        else:
            tree = _tree(w, cls_name, command, [], handlers)
        for line in f"dispatcher.register({tree});".split("\n"):
            w.line(line)
        if command.aliases:
            w.close_block()
    w.close_block()

    for method, (node, arguments) in handlers.items():
        _write_handler(w, method, node, arguments)
    w.close_block()
    return w.build()


def _tree(
    w: JavaWriter, cls_name: str, node: CommandNode, above: list[CommandNode], handlers: dict, name: str | None = None,
) -> str:
    """The builder expression of a node and everything under it, one call per line."""
    path = [*above, node]
    name = name or to_java_string(node.name)
    if node.argument:
        argument, *_, imports = _TYPES[node.argument]
        w.add_import(*imports)
        lines = [f"Commands.argument({name}, {argument.replace('{limits}', _limits(node))})"]
    else:
        lines = [f"Commands.literal({name})"]
    if node.permission:
        lines.append(f"    .requires(source -> source.hasPermission({node.permission}))")
    if node.runs:
        method = "run" + "".join(to_pascal_case(n.name) for n in path)
        if method in handlers:
            method += f"_{len(handlers)}"
        handlers[method] = (node, [n for n in path if n.argument])
        lines.append(f"    .executes({cls_name}Commands::{method})")
    for child in node.children:
        first, *rest = _tree(w, cls_name, child, path, handlers).split("\n")
        rest = [f"    {line}" for line in rest]
        lines += [f"    .then({first}", *rest]
        lines[-1] += ")"
    return "\n".join(lines)


def _limits(node: CommandNode) -> str:
    """Brigadier takes no limits, a minimum, or both."""
    if node.min_value is None and node.max_value is None:
        return ""
    if node.argument == ArgumentType.DECIMAL:
        low = f"{node.min_value}f" if node.min_value is not None else "-Float.MAX_VALUE"
        high = f"{node.max_value}f" if node.max_value is not None else None
    else:
        low = str(node.min_value) if node.min_value is not None else "Integer.MIN_VALUE"
        high = str(node.max_value) if node.max_value is not None else None
    return low if high is None else f"{low}, {high}"


def _write_handler(w: JavaWriter, method: str, node: CommandNode, arguments: list[CommandNode]) -> None:
    w.add_import("com.mojang.brigadier.context.CommandContext", "com.mojang.brigadier.exceptions.CommandSyntaxException")
    w.line()
    w.open_block(
        f"private static int {method}(CommandContext<CommandSourceStack> context) throws CommandSyntaxException"
    )
    w.line("CommandSourceStack source = context.getSource();")
    for argument in arguments:
        _, java_type, read, _, _ = _TYPES[argument.argument]
        after = _AFTER_READING.get(argument.argument, "")
        w.line(f"{java_type} {argument.name} = {read}(context, {to_java_string(argument.name)}){after};")
    if node.reply is not None:
        w.add_import("net.minecraft.network.chat.Component")
        w.line(f"Component reply = {_reply(w, node.reply, arguments)};")
        w.line("source.sendSuccess(() -> reply, false);")
    for line in node.body_lines:
        w.line(line)
    last = next((line.strip() for line in reversed(node.body_lines) if line.strip()), "")
    if not re.match(r"(return|throw)\b", last):
        w.line("return 1;")
    w.close_block()


def _reply(w: JavaWriter, reply: str, arguments: list[CommandNode]) -> str:
    types = {a.name: a.argument for a in arguments}
    # Splitting on a group gives text, name, text, name, ... text
    text, *parts = _PLACEHOLDER.split(reply)
    pieces = []
    for name, after in zip(parts[::2], parts[1::2]):
        if name in types:
            if types[name] == ArgumentType.ITEM:
                w.add_import("net.minecraft.world.item.ItemStack")
            pieces += [_TYPES[types[name]][3].format(name), to_java_string(after) if after else None]
        else:
            pieces.append(to_java_string(f"{{{name}}}{after}"))
    return f"Component.literal({to_java_string(text)})" + "".join(f".append({p})" for p in pieces if p)
