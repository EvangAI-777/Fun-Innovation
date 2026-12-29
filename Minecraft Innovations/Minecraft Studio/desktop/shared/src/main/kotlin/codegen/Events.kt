package mcstudio.codegen

import mcstudio.model.*

// Event handler Java codegen -- loader-specific event registration and handling.

/** One loader's event: its class, the field to listen to, the names of what it hands over, and what else the handler needs. */
private class EventInfo(
    val type: String, val method: String = "", val params: String = "", val guard: String? = null, val returns: String? = null,
    val imports: List<String> = emptyList(),
) {
    val field get() = "${type.substringAfterLast('.')}.$method"

    /** The start of the handler, its body, and what it returns. */
    fun lines(body: List<String>) = listOfNotNull(guard) + body + listOfNotNull(returns?.let { "return $it;" })
}

// Fabric and Quilt: callbacks. Fabric has no event for placing alone, so that is a right-click with a block in hand
private val FABRIC_EVENTS: Map<EventType, EventInfo> = mapOf(
    EventType.PLAYER_JOIN to EventInfo(
        type = "net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents", method = "JOIN",
        params = "handler, sender, server",
    ),
    EventType.PLAYER_LEAVE to EventInfo(
        type = "net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents", method = "DISCONNECT",
        params = "handler, server",
    ),
    EventType.BLOCK_BREAK to EventInfo(
        type = "net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents", method = "BEFORE",
        params = "world, player, pos, state, entity", returns = "true",
    ),
    EventType.BLOCK_PLACE to EventInfo(
        type = "net.fabricmc.fabric.api.event.player.UseBlockCallback", method = "EVENT",
        params = "player, world, hand, hitResult",
        guard = "if (!(player.getItemInHand(hand).getItem() instanceof BlockItem)) return InteractionResult.PASS;",
        returns = "InteractionResult.PASS",
        imports = listOf("net.minecraft.world.InteractionResult", "net.minecraft.world.item.BlockItem"),
    ),
    EventType.PLAYER_ATTACK_ENTITY to EventInfo(
        type = "net.fabricmc.fabric.api.event.player.AttackEntityCallback", method = "EVENT",
        params = "player, world, hand, entity, hitResult", returns = "InteractionResult.PASS",
        imports = listOf("net.minecraft.world.InteractionResult"),
    ),
    EventType.SERVER_STARTING to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents", method = "SERVER_STARTING", params = "server",
    ),
    EventType.SERVER_STARTED to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents", method = "SERVER_STARTED", params = "server",
    ),
    EventType.SERVER_STOPPING to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents", method = "SERVER_STOPPING", params = "server",
    ),
    EventType.WORLD_TICK to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents", method = "END_WORLD_TICK", params = "world",
    ),
    EventType.WORLD_LOAD to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerWorldEvents", method = "LOAD", params = "server, world",
    ),
    EventType.ENTITY_SPAWN to EventInfo(
        type = "net.fabricmc.fabric.api.event.lifecycle.v1.ServerEntityEvents", method = "ENTITY_LOAD", params = "entity, world",
    ),
    EventType.ENTITY_DEATH to EventInfo(
        type = "net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents", method = "AFTER_DEATH",
        params = "entity, damageSource",
    ),
    EventType.PLAYER_RESPAWN to EventInfo(
        type = "net.fabricmc.fabric.api.entity.event.v1.ServerPlayerEvents", method = "AFTER_RESPAWN",
        params = "oldPlayer, newPlayer, alive",
    ),
    EventType.PLAYER_INTERACT_BLOCK to EventInfo(
        type = "net.fabricmc.fabric.api.event.player.UseBlockCallback", method = "EVENT",
        params = "player, world, hand, hitResult", returns = "InteractionResult.PASS",
        imports = listOf("net.minecraft.world.InteractionResult"),
    ),
)
// Forge: @SubscribeEvent annotation on MinecraftForge.EVENT_BUS
private val FORGE_EVENTS: Map<EventType, EventInfo> = mapOf(
    EventType.PLAYER_JOIN to EventInfo(type = "net.minecraftforge.event.entity.player.PlayerEvent.PlayerLoggedInEvent"),
    EventType.PLAYER_LEAVE to EventInfo(type = "net.minecraftforge.event.entity.player.PlayerEvent.PlayerLoggedOutEvent"),
    EventType.PLAYER_RESPAWN to EventInfo(type = "net.minecraftforge.event.entity.player.PlayerEvent.PlayerRespawnEvent"),
    EventType.PLAYER_ATTACK_ENTITY to EventInfo(type = "net.minecraftforge.event.entity.player.AttackEntityEvent"),
    EventType.PLAYER_INTERACT_BLOCK to EventInfo(type = "net.minecraftforge.event.entity.player.PlayerInteractEvent.RightClickBlock"),
    EventType.BLOCK_BREAK to EventInfo(type = "net.minecraftforge.event.level.BlockEvent.BreakEvent"),
    EventType.BLOCK_PLACE to EventInfo(type = "net.minecraftforge.event.level.BlockEvent.EntityPlaceEvent"),
    EventType.ENTITY_SPAWN to EventInfo(type = "net.minecraftforge.event.entity.EntityJoinLevelEvent"),
    EventType.ENTITY_DEATH to EventInfo(type = "net.minecraftforge.event.entity.living.LivingDeathEvent"),
    EventType.SERVER_STARTING to EventInfo(type = "net.minecraftforge.event.server.ServerStartingEvent"),
    EventType.SERVER_STARTED to EventInfo(type = "net.minecraftforge.event.server.ServerStartedEvent"),
    EventType.SERVER_STOPPING to EventInfo(type = "net.minecraftforge.event.server.ServerStoppingEvent"),
    EventType.WORLD_TICK to EventInfo(type = "net.minecraftforge.event.TickEvent.LevelTickEvent.Post"),
    EventType.WORLD_LOAD to EventInfo(type = "net.minecraftforge.event.level.LevelEvent.Load"),
)
// NeoForge: @EventBusSubscriber with NeoForge.EVENT_BUS
private val NEOFORGE_EVENTS: Map<EventType, EventInfo> = mapOf(
    EventType.PLAYER_JOIN to EventInfo(type = "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerLoggedInEvent"),
    EventType.PLAYER_LEAVE to EventInfo(type = "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerLoggedOutEvent"),
    EventType.PLAYER_RESPAWN to EventInfo(type = "net.neoforged.neoforge.event.entity.player.PlayerEvent.PlayerRespawnEvent"),
    EventType.PLAYER_ATTACK_ENTITY to EventInfo(type = "net.neoforged.neoforge.event.entity.player.AttackEntityEvent"),
    EventType.PLAYER_INTERACT_BLOCK to EventInfo(type = "net.neoforged.neoforge.event.entity.player.PlayerInteractEvent.RightClickBlock"),
    EventType.BLOCK_BREAK to EventInfo(type = "net.neoforged.neoforge.event.level.BlockEvent.BreakEvent"),
    EventType.BLOCK_PLACE to EventInfo(type = "net.neoforged.neoforge.event.level.BlockEvent.EntityPlaceEvent"),
    EventType.ENTITY_SPAWN to EventInfo(type = "net.neoforged.neoforge.event.entity.EntityJoinLevelEvent"),
    EventType.ENTITY_DEATH to EventInfo(type = "net.neoforged.neoforge.event.entity.living.LivingDeathEvent"),
    EventType.SERVER_STARTING to EventInfo(type = "net.neoforged.neoforge.event.server.ServerStartingEvent"),
    EventType.SERVER_STARTED to EventInfo(type = "net.neoforged.neoforge.event.server.ServerStartedEvent"),
    EventType.SERVER_STOPPING to EventInfo(type = "net.neoforged.neoforge.event.server.ServerStoppingEvent"),
    EventType.WORLD_TICK to EventInfo(type = "net.neoforged.neoforge.event.tick.LevelTickEvent.Post"),
    EventType.WORLD_LOAD to EventInfo(type = "net.neoforged.neoforge.event.level.LevelEvent.Load"),
)
private const val PASS = "EventResult.pass()"
private val PASS_IMPORT = listOf("dev.architectury.event.EventResult")
// Architectury: one set of events that works on every loader. Names match the Fabric ones where both have them
private val ARCHITECTURY_EVENTS: Map<EventType, EventInfo> = mapOf(
    EventType.PLAYER_JOIN to EventInfo(method = "PLAYER_JOIN", params = "player", type = "PlayerEvent"),
    EventType.PLAYER_LEAVE to EventInfo(method = "PLAYER_QUIT", params = "player", type = "PlayerEvent"),
    EventType.PLAYER_RESPAWN to EventInfo(method = "PLAYER_RESPAWN", params = "newPlayer, alive", type = "PlayerEvent"),
    EventType.PLAYER_ATTACK_ENTITY to EventInfo(
        method = "ATTACK_ENTITY", params = "player, world, entity, hand, hitResult", type = "PlayerEvent", returns = PASS, imports = PASS_IMPORT,
    ),
    EventType.PLAYER_INTERACT_BLOCK to EventInfo(
        method = "RIGHT_CLICK_BLOCK", params = "player, hand, pos, face", type = "InteractionEvent", returns = PASS, imports = PASS_IMPORT,
    ),
    EventType.BLOCK_BREAK to EventInfo(method = "BREAK", params = "world, pos, state, player, xp", type = "BlockEvent", returns = PASS, imports = PASS_IMPORT),
    EventType.BLOCK_PLACE to EventInfo(method = "PLACE", params = "world, pos, state, placer", type = "BlockEvent", returns = PASS, imports = PASS_IMPORT),
    EventType.ENTITY_SPAWN to EventInfo(
        method = "ADD", params = "entity, world", type = "EntityEvent", returns = PASS, imports = PASS_IMPORT, guard = "if (world.isClientSide()) return EventResult.pass();",
    ),
    EventType.ENTITY_DEATH to EventInfo(method = "LIVING_DEATH", params = "entity, damageSource", type = "EntityEvent", returns = PASS, imports = PASS_IMPORT),
    EventType.SERVER_STARTING to EventInfo(method = "SERVER_STARTING", params = "server", type = "LifecycleEvent"),
    EventType.SERVER_STARTED to EventInfo(method = "SERVER_STARTED", params = "server", type = "LifecycleEvent"),
    EventType.SERVER_STOPPING to EventInfo(method = "SERVER_STOPPING", params = "server", type = "LifecycleEvent"),
    EventType.WORLD_TICK to EventInfo(method = "SERVER_LEVEL_POST", params = "world", type = "TickEvent"),
    EventType.WORLD_LOAD to EventInfo(method = "SERVER_LEVEL_LOAD", params = "world", type = "LifecycleEvent"),
)
// Both loaders fire these on the client too. Fabric's versions are server only, so match that
private val SERVER_ONLY = setOf(EventType.WORLD_LOAD, EventType.ENTITY_SPAWN)

/** Generate an event handler class for the given loader. Handler bodies can use `LOGGER`. */
fun generateEventHandlerClass(
    handlers: List<EventHandler>, pkg: String, clsName: String, loader: String, version: McVersion = DEFAULT_VERSION,
): String {
    val w = JavaWriter(pkg)
    w.addImport("org.slf4j.Logger")
    w.line()
    w.block("public class ${clsName}Events") {
        w.field("private static final", "Logger", "LOGGER", "$clsName.LOGGER")
        when (loader) {
            "fabric", "quilt" -> writeFabricEvents(w, handlers, clsName, version)
            "forge", "neoforge" -> writeBusEvents(w, handlers, loader, version)
            "architectury" -> writeArchitecturyEvents(w, handlers, version)
            else -> throw IllegalArgumentException("Unsupported loader for events: ${quoted(loader)}")
        }
    }
    return w.build()
}

private fun writeFabricEvents(w: JavaWriter, handlers: List<EventHandler>, clsName: String, version: McVersion) {
    // Fabric orders listeners by named phases, and a phase is only known to the events it is added to
    val used = handlers.map { it.priority }.toSet() - setOf(EventPriority.NORMAL)
    if (used.isNotEmpty()) w.addImport("net.fabricmc.fabric.api.event.Event", "net.minecraft.resources.ResourceLocation")
    for (priority in used.sorted()) {
        val location = version.location("$clsName.MOD_ID", "${priority.id}_priority")
        w.field("private static final", "ResourceLocation", priority.name, location)
    }
    w.line()
    w.block("public static void register()") {
        for ((event, listeners) in handlers.groupBy { FABRIC_EVENTS.getValue(it.eventType).field }) {
            val phases = (listeners.map { it.priority } + EventPriority.NORMAL).distinct().sorted().map(::phase)
            for ((first, second) in phases.zip(phases.drop(1))) {
                w.line("$event.addPhaseOrdering($first, $second);")
            }
        }
        for (h in handlers) {
            val info = FABRIC_EVENTS.getValue(h.eventType)
            w.addImport(info.type)
            w.addImports(info.imports)
            val phase = if (h.priority == EventPriority.NORMAL) "" else "${h.priority.name}, "
            w.comment(h.handlerName)
            w.line("${info.field}.register($phase(${info.params}) -> {")
            info.lines(h.bodyLines).forEach { w.line("    $it") }
            w.line("});")
        }
    }
}

private fun phase(priority: EventPriority): String = if (priority == EventPriority.NORMAL) "Event.DEFAULT_PHASE" else priority.name

private fun writeArchitecturyEvents(w: JavaWriter, handlers: List<EventHandler>, version: McVersion) {
    w.line()
    w.block("public static void register()") {
        // Architectury has no priorities. It runs listeners in the order they came, so this keeps the mod's own order
        for (h in handlers.sortedBy { it.priority }) {
            val info = ARCHITECTURY_EVENTS.getValue(h.eventType)
            val clicked = version.modern && !version.newest && h.eventType == EventType.PLAYER_INTERACT_BLOCK
            val params = when {
                version.modern && h.eventType == EventType.PLAYER_RESPAWN -> "${info.params}, removalReason"
                version.newest && h.eventType == EventType.BLOCK_BREAK -> "world, pos, state, player"
                else -> info.params
            }
            w.addImport("dev.architectury.event.events.common.${info.type}")
            w.addImports(if (clicked) listOf("net.minecraft.world.InteractionResult") else info.imports)
            w.comment(h.handlerName)
            w.line("${info.field}.register(($params) -> {")
            info.lines(h.bodyLines).dropLast(if (clicked) 1 else 0).forEach { w.line("    $it") }
            if (clicked) w.line("    return InteractionResult.PASS;")
            w.line("});")
        }
    }
}

private fun writeBusEvents(w: JavaWriter, handlers: List<EventHandler>, loader: String, version: McVersion) {
    val forge = loader == "forge"
    val events = if (forge) FORGE_EVENTS else NEOFORGE_EVENTS
    val listener = forge && version.newer
    val bus = if (listener) "net.minecraftforge.eventbus.api.listener" else if (forge) "net.minecraftforge.eventbus.api" else "net.neoforged.bus.api"
    val priority = if (listener) "Priority" else "EventPriority"
    w.addImport("$bus.SubscribeEvent")
    for (h in handlers) {
        var eventClass = events.getValue(h.eventType).type
        var guard: String? = null
        val bothSides = !forge && version.newest && h.eventType == EventType.BLOCK_BREAK
        if (bothSides) eventClass = "net.neoforged.neoforge.event.level.block.BreakBlockEvent"
        if (h.eventType in SERVER_ONLY || bothSides) {
            guard = "if (event.getLevel().isClientSide()) return;"
        } else if (h.eventType == EventType.WORLD_TICK) {
            if (version.modern) {
                val level = if (listener) "event.level()" else if (forge) "event.level" else "event.getLevel()"
                guard = "if ($level.isClientSide()) return;"
            } else {
                val pkg = if (forge) "net.minecraftforge" else "net.neoforged.neoforge"
                eventClass = "$pkg.event.TickEvent.LevelTickEvent"
                w.addImport("$pkg.event.TickEvent")
                guard = "if (event.phase != TickEvent.Phase.END || event.level.isClientSide()) return;"
            }
        }
        w.addImport(eventClass)
        var annotation = "SubscribeEvent"
        if (h.priority != EventPriority.NORMAL) {
            w.addImport("$bus.$priority")
            annotation += "(priority = $priority.${h.priority.name})"
        }
        w.line()
        w.annotation(annotation)
        w.block("public static void ${h.handlerName}(${eventClass.substringAfterLast('.')} event)") {
            (listOfNotNull(guard) + h.bodyLines).forEach { w.line(it) }
        }
    }
}

