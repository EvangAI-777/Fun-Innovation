"""Event handler Java codegen -- loader-specific event registration and handling."""

from __future__ import annotations

from mcstudio.model.event import EventType, EventHandler, EventPriority
from mcstudio.codegen.compat import DEFAULT_VERSION, McVersion
from mcstudio.codegen.java import JavaWriter

# Fabric/Quilt: callback-based event registration
_FABRIC_EVENTS: dict[EventType, dict] = {
    EventType.PLAYER_JOIN: {
        "class": "net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents",
        "method": "JOIN",
        "params": "handler, sender, server",
    },
    EventType.PLAYER_LEAVE: {
        "class": "net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents",
        "method": "DISCONNECT",
        "params": "handler, server",
    },
    EventType.BLOCK_BREAK: {
        "class": "net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents",
        "method": "BEFORE",
        "params": "world, player, pos, state, entity",
        "returns": "true",
    },
    EventType.BLOCK_PLACE: {
        "class": "net.fabricmc.fabric.api.event.player.UseBlockCallback",
        "method": "EVENT",
        "params": "player, world, hand, hitResult",
        # Fabric has no event for placing alone, so this is a right-click with a block in hand
        "guard": "if (!(player.getItemInHand(hand).getItem() instanceof BlockItem)) return InteractionResult.PASS;",
        "returns": "InteractionResult.PASS",
        "imports": ["net.minecraft.world.InteractionResult", "net.minecraft.world.item.BlockItem"],
    },
    EventType.PLAYER_ATTACK_ENTITY: {
        "class": "net.fabricmc.fabric.api.event.player.AttackEntityCallback",
        "method": "EVENT",
        "params": "player, world, hand, entity, hitResult",
        "returns": "InteractionResult.PASS",
        "imports": ["net.minecraft.world.InteractionResult"],
    },
    EventType.SERVER_STARTING: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents",
        "method": "SERVER_STARTING",
        "params": "server",
    },
    EventType.SERVER_STARTED: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents",
        "method": "SERVER_STARTED",
        "params": "server",
    },
    EventType.SERVER_STOPPING: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents",
        "method": "SERVER_STOPPING",
        "params": "server",
    },
    EventType.WORLD_TICK: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents",
        "method": "END_WORLD_TICK",
        "params": "world",
    },
    EventType.WORLD_LOAD: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerWorldEvents",
        "method": "LOAD",
        "params": "server, world",
    },
    EventType.ENTITY_SPAWN: {
        "class": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerEntityEvents",
        "method": "ENTITY_LOAD",
        "params": "entity, world",
    },
    EventType.ENTITY_DEATH: {
        "class": "net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents",
        "method": "AFTER_DEATH",
        "params": "entity, damageSource",
    },
    EventType.PLAYER_RESPAWN: {
        "class": "net.fabricmc.fabric.api.entity.event.v1.ServerPlayerEvents",
        "method": "AFTER_RESPAWN",
        "params": "oldPlayer, newPlayer, alive",
    },
    EventType.PLAYER_INTERACT_BLOCK: {
        "class": "net.fabricmc.fabric.api.event.player.UseBlockCallback",
        "method": "EVENT",
        "params": "player, world, hand, hitResult",
        "returns": "InteractionResult.PASS",
        "imports": ["net.minecraft.world.InteractionResult"],
    },
}

# Forge: @SubscribeEvent annotation on MinecraftForge.EVENT_BUS
_FORGE_EVENTS: dict[EventType, dict] = {
    EventType.PLAYER_JOIN: {"class": "net.minecraftforge.event.entity.player.PlayerEvent.PlayerLoggedInEvent"},
    EventType.PLAYER_LEAVE: {"class": "net.minecraftforge.event.entity.player.PlayerEvent.PlayerLoggedOutEvent"},
    EventType.PLAYER_RESPAWN: {"class": "net.minecraftforge.event.entity.player.PlayerEvent.PlayerRespawnEvent"},
    EventType.PLAYER_ATTACK_ENTITY: {"class": "net.minecraftforge.event.entity.player.AttackEntityEvent"},
    EventType.PLAYER_INTERACT_BLOCK: {"class": "net.minecraftforge.event.entity.player.PlayerInteractEvent.RightClickBlock"},
    EventType.BLOCK_BREAK: {"class": "net.minecraftforge.event.level.BlockEvent.BreakEvent"},
    EventType.BLOCK_PLACE: {"class": "net.minecraftforge.event.level.BlockEvent.EntityPlaceEvent"},
    EventType.ENTITY_SPAWN: {"class": "net.minecraftforge.event.entity.EntityJoinLevelEvent"},
    EventType.ENTITY_DEATH: {"class": "net.minecraftforge.event.entity.living.LivingDeathEvent"},
    EventType.SERVER_STARTING: {"class": "net.minecraftforge.event.server.ServerStartingEvent"},
    EventType.SERVER_STARTED: {"class": "net.minecraftforge.event.server.ServerStartedEvent"},
    EventType.SERVER_STOPPING: {"class": "net.minecraftforge.event.server.ServerStoppingEvent"},
    EventType.WORLD_TICK: {"class": "net.minecraftforge.event.TickEvent.LevelTickEvent.Post"},
    EventType.WORLD_LOAD: {"class": "net.minecraftforge.event.level.LevelEvent.Load"},
}

# NeoForge: @EventBusSubscriber with NeoForge.EVENT_BUS
_NEOFORGE_EVENTS: dict[EventType, dict] = {
    EventType.PLAYER_JOIN: {"class": "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerLoggedInEvent"},
    EventType.PLAYER_LEAVE: {"class": "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerLoggedOutEvent"},
    EventType.PLAYER_RESPAWN: {"class": "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerRespawnEvent"},
    EventType.PLAYER_ATTACK_ENTITY: {"class": "net.neoforged.neoforge.event.entity.player.AttackEntityEvent"},
    EventType.PLAYER_INTERACT_BLOCK: {"class": "net.neoforged.neoforge.event.entity.player.PlayerInteractEvent.RightClickBlock"},
    EventType.BLOCK_BREAK: {"class": "net.neoforged.neoforge.event.level.BlockEvent.BreakEvent"},
    EventType.BLOCK_PLACE: {"class": "net.neoforged.neoforge.event.level.BlockEvent.EntityPlaceEvent"},
    EventType.ENTITY_SPAWN: {"class": "net.neoforged.neoforge.event.entity.EntityJoinLevelEvent"},
    EventType.ENTITY_DEATH: {"class": "net.neoforged.neoforge.event.entity.living.LivingDeathEvent"},
    EventType.SERVER_STARTING: {"class": "net.neoforged.neoforge.event.server.ServerStartingEvent"},
    EventType.SERVER_STARTED: {"class": "net.neoforged.neoforge.event.server.ServerStartedEvent"},
    EventType.SERVER_STOPPING: {"class": "net.neoforged.neoforge.event.server.ServerStoppingEvent"},
    EventType.WORLD_TICK: {"class": "net.neoforged.neoforge.event.tick.LevelTickEvent.Post"},
    EventType.WORLD_LOAD: {"class": "net.neoforged.neoforge.event.level.LevelEvent.Load"},
}

_PASS = {"returns": "EventResult.pass()", "imports": ["dev.architectury.event.EventResult"]}

# Architectury: one set of events that works on every loader. Names match the Fabric ones where both have them
_ARCHITECTURY_EVENTS: dict[EventType, dict] = {
    EventType.PLAYER_JOIN: {"method": "PLAYER_JOIN", "params": "player", "class": "PlayerEvent"},
    EventType.PLAYER_LEAVE: {"method": "PLAYER_QUIT", "params": "player", "class": "PlayerEvent"},
    EventType.PLAYER_RESPAWN: {"method": "PLAYER_RESPAWN", "params": "newPlayer, alive", "class": "PlayerEvent"},
    EventType.PLAYER_ATTACK_ENTITY: {
        "method": "ATTACK_ENTITY", "params": "player, world, entity, hand, hitResult", "class": "PlayerEvent", **_PASS,
    },
    EventType.PLAYER_INTERACT_BLOCK: {
        "method": "RIGHT_CLICK_BLOCK", "params": "player, hand, pos, face", "class": "InteractionEvent", **_PASS,
    },
    EventType.BLOCK_BREAK: {"method": "BREAK", "params": "world, pos, state, player, xp", "class": "BlockEvent", **_PASS},
    EventType.BLOCK_PLACE: {"method": "PLACE", "params": "world, pos, state, placer", "class": "BlockEvent", **_PASS},
    EventType.ENTITY_SPAWN: {
        "method": "ADD", "params": "entity, world", "class": "EntityEvent", **_PASS,
        "guard": "if (world.isClientSide()) return EventResult.pass();",
    },
    EventType.ENTITY_DEATH: {"method": "LIVING_DEATH", "params": "entity, damageSource", "class": "EntityEvent", **_PASS},
    EventType.SERVER_STARTING: {"method": "SERVER_STARTING", "params": "server", "class": "LifecycleEvent"},
    EventType.SERVER_STARTED: {"method": "SERVER_STARTED", "params": "server", "class": "LifecycleEvent"},
    EventType.SERVER_STOPPING: {"method": "SERVER_STOPPING", "params": "server", "class": "LifecycleEvent"},
    EventType.WORLD_TICK: {"method": "SERVER_LEVEL_POST", "params": "world", "class": "TickEvent"},
    EventType.WORLD_LOAD: {"method": "SERVER_LEVEL_LOAD", "params": "world", "class": "LifecycleEvent"},
}

# Both loaders fire these on the client too. Fabric's versions are server only, so match that
_SERVER_ONLY = {EventType.WORLD_LOAD, EventType.ENTITY_SPAWN}

_PRIORITY_ORDER = list(EventPriority)


def generate_event_handler_class(
    handlers: list[EventHandler],
    pkg: str,
    cls_name: str,
    loader: str,
    version: McVersion = DEFAULT_VERSION,
) -> str:
    """Generate an event handler class for the given loader. Handler bodies can use ``LOGGER``."""
    if loader in ("fabric", "quilt"):
        write = _write_fabric_events
    elif loader in ("forge", "neoforge"):
        write = _write_bus_events
    elif loader == "architectury":
        write = _write_architectury_events
    else:
        raise ValueError(f"Unsupported loader for events: {loader!r}")

    w = JavaWriter()
    w.set_package(pkg)
    w.add_import("org.slf4j.Logger")
    w.line()
    w.open_block(f"public class {cls_name}Events")
    w.field("private static final", "Logger", "LOGGER", f"{cls_name}.LOGGER")
    write(w, handlers, cls_name, loader, version)
    w.close_block()
    return w.build()


def _write_fabric_events(
    w: JavaWriter, handlers: list[EventHandler], cls_name: str, loader: str, version: McVersion,
) -> None:
    # Fabric orders listeners by named phases, and a phase is only known to the events it is added to
    used = {h.priority for h in handlers} - {EventPriority.NORMAL}
    if used:
        w.add_import("net.fabricmc.fabric.api.event.Event", "net.minecraft.resources.ResourceLocation")
    for priority in filter(used.__contains__, _PRIORITY_ORDER):
        location = version.location(f"{cls_name}.MOD_ID", f"{priority.value}_priority")
        w.field("private static final", "ResourceLocation", priority.name, location)

    w.line()
    w.open_block("public static void register()")
    by_event: dict[str, set[EventPriority]] = {}
    for h in handlers:
        info = _FABRIC_EVENTS[h.event_type]
        by_event.setdefault(_fabric_event(info), {EventPriority.NORMAL}).add(h.priority)
    for event, priorities in by_event.items():
        phases = [_phase(p) for p in _PRIORITY_ORDER if p in priorities]
        for first, second in zip(phases, phases[1:]):
            w.line(f"{event}.addPhaseOrdering({first}, {second});")

    for h in handlers:
        info = _FABRIC_EVENTS[h.event_type]
        w.add_import(info["class"], *info.get("imports", []))
        phase = "" if h.priority == EventPriority.NORMAL else f"{h.priority.name}, "
        w.comment(h.handler_name)
        w.line(f"{_fabric_event(info)}.register({phase}({info['params']}) -> {{")
        for line in ([info["guard"]] if "guard" in info else []) + h.body_lines:
            w.line(f"    {line}")
        if "returns" in info:
            w.line(f"    return {info['returns']};")
        w.line("});")
    w.close_block()


def _fabric_event(info: dict) -> str:
    return f"{info['class'].rsplit('.', 1)[1]}.{info['method']}"


def _phase(priority: EventPriority) -> str:
    return "Event.DEFAULT_PHASE" if priority == EventPriority.NORMAL else priority.name


def _write_architectury_events(
    w: JavaWriter, handlers: list[EventHandler], cls_name: str, loader: str, version: McVersion,
) -> None:
    w.line()
    w.open_block("public static void register()")
    # Architectury has no priorities. It runs listeners in the order they came, so this keeps the mod's own order
    for h in sorted(handlers, key=lambda h: _PRIORITY_ORDER.index(h.priority)):
        info = dict(_ARCHITECTURY_EVENTS[h.event_type])
        if version.modern and h.event_type == EventType.PLAYER_RESPAWN:
            info["params"] += ", removalReason"
        if version.newest and h.event_type == EventType.BLOCK_BREAK:
            info["params"] = "world, pos, state, player"
        if version.modern and not version.newest and h.event_type == EventType.PLAYER_INTERACT_BLOCK:
            info |= {"returns": "InteractionResult.PASS", "imports": ["net.minecraft.world.InteractionResult"]}
        w.add_import(f"dev.architectury.event.events.common.{info['class']}", *info.get("imports", []))
        w.comment(h.handler_name)
        w.line(f"{info['class']}.{info['method']}.register(({info['params']}) -> {{")
        for line in ([info["guard"]] if "guard" in info else []) + h.body_lines:
            w.line(f"    {line}")
        if "returns" in info:
            w.line(f"    return {info['returns']};")
        w.line("});")
    w.close_block()


def _write_bus_events(
    w: JavaWriter, handlers: list[EventHandler], cls_name: str, loader: str, version: McVersion,
) -> None:
    events, bus = {
        "forge": (_FORGE_EVENTS, "net.minecraftforge.eventbus.api"),
        "neoforge": (_NEOFORGE_EVENTS, "net.neoforged.bus.api"),
    }[loader]
    priority = "EventPriority"
    if loader == "forge" and version.newer:
        bus, priority = f"{bus}.listener", "Priority"
    w.add_import(f"{bus}.SubscribeEvent")

    for h in handlers:
        event_class, guard = events[h.event_type]["class"], None
        both_sides = loader == "neoforge" and version.newest and h.event_type == EventType.BLOCK_BREAK
        if both_sides:
            event_class = "net.neoforged.neoforge.event.level.block.BreakBlockEvent"
        if h.event_type in _SERVER_ONLY or both_sides:
            guard = "if (event.getLevel().isClientSide()) return;"
        elif h.event_type == EventType.WORLD_TICK:
            if version.modern:
                level = ("event.level()" if version.newer else "event.level") if loader == "forge" else "event.getLevel()"
                guard = f"if ({level}.isClientSide()) return;"
            else:
                package = "net.minecraftforge" if loader == "forge" else "net.neoforged.neoforge"
                event_class = f"{package}.event.TickEvent.LevelTickEvent"
                w.add_import(f"{package}.event.TickEvent")
                guard = "if (event.phase != TickEvent.Phase.END || event.level.isClientSide()) return;"
        w.add_import(event_class)

        annotation = "SubscribeEvent"
        if h.priority != EventPriority.NORMAL:
            w.add_import(f"{bus}.{priority}")
            annotation += f"(priority = {priority}.{h.priority.name})"
        w.line()
        w.annotation(annotation)
        w.open_block(f"public static void {h.handler_name}({event_class.rsplit('.', 1)[1]} event)")
        for line in ([guard] if guard else []) + h.body_lines:
            w.line(line)
        w.close_block()
