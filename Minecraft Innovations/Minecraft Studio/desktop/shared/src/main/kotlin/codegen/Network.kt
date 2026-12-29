package mcstudio.codegen

import mcstudio.model.*

// Networking: a record for each packet, and each loader's way to register, send and receive them. Mods send with
// `<Mod>Network.sendTo(player, new XPacket(...))` and `<Mod>ClientNetwork.sendToServer(new XPacket(...))`. Each method only
// takes packets that go that way.

// Field names a packet can't have: what Java forbids in records, what packets have already, and what handlers use
val PACKET_FIELDS =
    "clone finalize getClass hashCode notify notifyAll toString wait type id player client packet buffer".split(" ").toSet()
private const val PAYLOAD = "net.minecraft.network.protocol.common.custom.CustomPacketPayload"

/** How a packet is written for this loader: the game's payload types, its older payloads, or plain. */
private fun payloadStyle(loader: String, version: McVersion): String {
    if (loader == "forge") return "plain"
    if (version.atLeast("1.20.5")) return "typed"
    return if (loader == "neoforge") "payload" else "id"
}

/** The Java that sends a packet, for the name of its class. */
private typealias Sending = (String) -> List<String>

/** Packets to the server, and packets to players. */
fun split(packets: List<Packet>): Pair<List<Packet>, List<Packet>> =
    packets.filter { it.direction == PacketDirection.TO_SERVER } to packets.filter { it.direction == PacketDirection.TO_CLIENT }

fun generatePacketClass(packet: Packet, pkg: String, clsName: String, loader: String, version: McVersion): String {
    val name = packet.javaClassName
    val style = payloadStyle(loader, version)
    val w = JavaWriter(pkg)
    w.addImport("net.minecraft.network.FriendlyByteBuf")
    w.addImports(importsOf(packet.fields))
    w.line()
    val parameters = packet.fields.joinToString { "${it.javaType} ${it.javaName}" }
    var implements = ""
    if (style in listOf("typed", "payload")) {
        w.addImport(PAYLOAD)
        implements = " implements CustomPacketPayload"
    }
    w.block("public record $name($parameters)$implements") {
        val location = version.location("$clsName.MOD_ID", packet.packetId)
        if (style != "plain") w.addImport("net.minecraft.resources.ResourceLocation")
        if (style == "typed") {
            w.addImport("net.minecraft.network.codec.StreamCodec")
            w.field("public static final", "CustomPacketPayload.Type<$name>", "TYPE", "new CustomPacketPayload.Type<>($location)")
            w.field(
                "public static final", "StreamCodec<FriendlyByteBuf, $name>", "CODEC",
                "CustomPacketPayload.codec($name::write, $name::read)",
            )
            w.line()
        } else if (style != "plain") {
            w.field("public static final", "ResourceLocation", "ID", location)
            w.line()
        }
        w.block("public static $name read(FriendlyByteBuf buffer)") {
            w.line("return new $name(${packet.fields.joinToString { bufferRead(it) }});")
        }
        w.line()
        if (style == "payload") w.annotation("Override")
        w.block("public void write(FriendlyByteBuf buffer)") {
            for (f in packet.fields) {
                w.line("${bufferWrite(f)};")
            }
        }
        if (style == "typed") {
            w.line()
            w.annotation("Override")
            w.block("public CustomPacketPayload.Type<? extends CustomPacketPayload> type()") {
                w.line("return TYPE;")
            }
        } else if (style == "payload") {
            w.line()
            w.annotation("Override")
            w.block("public ResourceLocation id()") {
                w.line("return ID;")
            }
        }
        if (packet.direction == PacketDirection.TO_SERVER) {
            w.addImport("net.minecraft.server.level.ServerPlayer")
            w.line()
            w.comment("Runs on the server. Players can send anything, so check what they are allowed to do")
            w.block("public void handle(ServerPlayer player)") {
                packet.bodyLines.forEach { w.line(it) }
            }
        }
    }
    return w.build()
}

/** The class that registers all packets, and sends the ones that go to players. */
fun generateNetworkClass(packets: List<Packet>, pkg: String, clsName: String, loader: String, version: McVersion): String {
    val w = JavaWriter(pkg)
    w.line()
    w.block("public class ${clsName}Network") {
        val send: Sending = when (loader) {
            "forge" -> writeForge(w, packets, pkg, clsName, version)
            "neoforge" -> writeNeoforge(w, packets, pkg, clsName, version)
            "architectury" -> writeArchitectury(w, packets, clsName, version)
            else -> writeFabric(w, packets, version)
        }
        for (packet in split(packets).second) {
            w.addImport("net.minecraft.server.level.ServerPlayer")
            w.line()
            w.block("public static void sendTo(ServerPlayer player, ${packet.javaClassName} packet)") {
                send(packet.javaClassName).forEach { w.line(it) }
            }
        }
    }
    return w.build()
}

/** The class only a player's game loads: it sends packets to the server and handles the ones that arrive. */
fun generateClientNetworkClass(packets: List<Packet>, pkg: String, clsName: String, loader: String, version: McVersion): String {
    val (toServer, toClient) = split(packets)
    val w = JavaWriter("$pkg.client")
    w.addImports(packets.map { "$pkg.${it.javaClassName}" })
    w.line()
    w.block("public class ${clsName}ClientNetwork") {
        val new = version.atLeast("1.20.5")
        val fabric = loader in listOf("fabric", "quilt")
        if (fabric) {
            w.addImport("net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking")
            w.block("public static void register()") {
                for (p in toClient) {
                    val name = p.javaClassName
                    if (new) {
                        w.line("ClientPlayNetworking.registerGlobalReceiver($name.TYPE, (packet, context) -> handle(packet));")
                    } else {
                        w.block("ClientPlayNetworking.registerGlobalReceiver($name.ID, (client, connection, buffer, sender) ->", ");") {
                            w.line("$name packet = $name.read(buffer);")
                            w.line("client.execute(() -> handle(packet));")
                        }
                    }
                }
            }
        }
        if (loader == "architectury") {
            w.addImport("dev.architectury.networking.NetworkManager")
            w.block("public static void register()") {
                for (p in toClient) {
                    val name = p.javaClassName
                    if (new) {
                        w.line("NetworkManager.registerReceiver(NetworkManager.${if (version.newest) "s2c" else "serverToClient"}(), $name.TYPE, $name.CODEC,")
                        w.line("    (packet, context) -> context.queue(() -> handle(packet)));")
                    } else {
                        w.block("NetworkManager.registerReceiver(NetworkManager.serverToClient(), $name.ID, (buffer, context) ->", ");") {
                            w.line("$name packet = $name.read(buffer);")
                            w.line("context.queue(() -> handle(packet));")
                        }
                    }
                }
            }
        }
        val send: Sending = {
            when {
                loader == "architectury" && new -> listOf("NetworkManager.sendToServer(packet);")
                loader == "architectury" -> listOf(
                    "FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());", "packet.write(buffer);",
                    "NetworkManager.sendToServer($it.ID, buffer);",
                )
                fabric && new -> listOf("ClientPlayNetworking.send(packet);")
                fabric -> listOf(
                    "FriendlyByteBuf buffer = PacketByteBufs.create();", "packet.write(buffer);",
                    "ClientPlayNetworking.send($it.ID, buffer);",
                )
                loader == "neoforge" ->
                    listOf(if (new) "${if (version.newer) "Client" else ""}PacketDistributor.sendToServer(packet);" else "PacketDistributor.SERVER.noArg().send(packet);")
                !version.atLeast("1.20.2") -> listOf("${clsName}Network.CHANNEL.sendToServer(packet);")
                else -> listOf("${clsName}Network.CHANNEL.send(packet, PacketDistributor.SERVER.noArg());")
            }
        }
        for (p in toServer) {
            if (fabric && !new) {
                w.addImport("net.fabricmc.fabric.api.networking.v1.PacketByteBufs", "net.minecraft.network.FriendlyByteBuf")
            } else if (loader == "architectury" && !new) {
                w.addImport("io.netty.buffer.Unpooled", "net.minecraft.network.FriendlyByteBuf")
            } else if (loader == "neoforge") {
                w.addImport("net.neoforged.neoforge.${if (version.newer) "client.network.Client" else "network."}PacketDistributor")
            } else if (loader == "forge") {
                w.addImport("$pkg.${clsName}Network")
                if (version.atLeast("1.20.2")) w.addImport("net.minecraftforge.network.PacketDistributor")
            }
            w.line()
            w.block("public static void sendToServer(${p.javaClassName} packet)") {
                send(p.javaClassName).forEach { w.line(it) }
            }
        }
        for (p in toClient) {
            w.addImport("net.minecraft.client.Minecraft", "net.minecraft.client.player.LocalPlayer")
            w.addImports(importsOf(p.fields))
            w.line()
            w.block("public static void handle(${p.javaClassName} packet)") {
                w.line("Minecraft client = Minecraft.getInstance();")
                w.line("LocalPlayer player = client.player;")
                w.line("if (player == null) return;")
                for (f in p.fields) {
                    w.line("${f.javaType} ${f.javaName} = packet.${f.javaName}();")
                }
                p.bodyLines.forEach { w.line(it) }
            }
        }
    }
    return w.build()
}

private fun writeFabric(w: JavaWriter, packets: List<Packet>, version: McVersion): Sending {
    val api = "net.fabricmc.fabric.api.networking.v1"
    val (toServer, toClient) = split(packets)
    w.addImport("$api.ServerPlayNetworking")
    val new = version.atLeast("1.20.5")
    w.block("public static void register()") {
        if (new) {
            w.addImport("$api.PayloadTypeRegistry")
            for ((group, side) in listOf(toServer to "playC2S", toClient to "playS2C")) {
                for (p in group) {
                    w.line("PayloadTypeRegistry.$side().register(${p.javaClassName}.TYPE, ${p.javaClassName}.CODEC);")
                }
            }
            for (p in toServer) {
                w.line(
                    "ServerPlayNetworking.registerGlobalReceiver(${p.javaClassName}.TYPE, (packet, context) -> packet.handle(context.player()));",
                )
            }
        } else {
            for (p in toServer) {
                val name = p.javaClassName
                w.block("ServerPlayNetworking.registerGlobalReceiver($name.ID, (server, player, connection, buffer, sender) ->", ");") {
                    w.line("$name packet = $name.read(buffer);")
                    w.line("server.execute(() -> packet.handle(player));")
                }
            }
        }
    }
    if (new) return { listOf("ServerPlayNetworking.send(player, packet);") }
    if (toClient.isNotEmpty()) w.addImport("$api.PacketByteBufs", "net.minecraft.network.FriendlyByteBuf")
    return {
        listOf(
            "FriendlyByteBuf buffer = PacketByteBufs.create();", "packet.write(buffer);",
            "ServerPlayNetworking.send(player, $it.ID, buffer);",
        )
    }
}

private fun writeArchitectury(w: JavaWriter, packets: List<Packet>, clsName: String, version: McVersion): Sending {
    val (toServer, toClient) = split(packets)
    val new = version.atLeast("1.20.5")
    w.addImport("dev.architectury.networking.NetworkManager")
    if (toServer.isNotEmpty()) w.addImport("net.minecraft.server.level.ServerPlayer")
    w.block("public static void register()") {
        for (p in toServer) {
            val name = p.javaClassName
            if (new) {
                w.line("NetworkManager.registerReceiver(NetworkManager.${if (version.newest) "c2s" else "clientToServer"}(), $name.TYPE, $name.CODEC,")
                w.line("    (packet, context) -> context.queue(() -> packet.handle((ServerPlayer) context.getPlayer())));")
            } else {
                w.block("NetworkManager.registerReceiver(NetworkManager.clientToServer(), $name.ID, (buffer, context) ->", ");") {
                    w.line("$name packet = $name.read(buffer);")
                    w.line("context.queue(() -> packet.handle((ServerPlayer) context.getPlayer()));")
                }
            }
        }
        if (new && toClient.isNotEmpty()) {
            w.addImport("dev.architectury.platform.Platform", "dev.architectury.utils.Env")
            w.comment("A player's game gets to know these in ${clsName}ClientNetwork, together with what handles them")
            w.block("if (Platform.getEnvironment() == Env.SERVER)") {
                for (p in toClient) {
                    w.line("NetworkManager.registerS2CPayloadType(${p.javaClassName}.TYPE, ${p.javaClassName}.CODEC);")
                }
            }
        }
    }
    if (new) return { listOf("NetworkManager.sendToPlayer(player, packet);") }
    if (toClient.isNotEmpty()) w.addImport("io.netty.buffer.Unpooled", "net.minecraft.network.FriendlyByteBuf")
    return {
        listOf(
            "FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());", "packet.write(buffer);",
            "NetworkManager.sendToPlayer(player, $it.ID, buffer);",
        )
    }
}

private fun writeNeoforge(w: JavaWriter, packets: List<Packet>, pkg: String, clsName: String, version: McVersion): Sending {
    val (toServer, toClient) = split(packets)
    val new = version.atLeast("1.20.5")
    val network = "net.neoforged.neoforge.network"
    val event = if (new) "RegisterPayloadHandlersEvent" else "RegisterPayloadHandlerEvent"
    val registrar = if (new) "PayloadRegistrar" else "IPayloadRegistrar"
    w.addImport("net.neoforged.bus.api.IEventBus", "$network.event.$event", "$network.registration.$registrar")
    if (toServer.isNotEmpty() && new) w.addImport("net.minecraft.server.level.ServerPlayer")
    if (toClient.isNotEmpty()) w.addImport("$network.PacketDistributor", "$pkg.client.${clsName}ClientNetwork")
    w.block("public static void register(IEventBus modEventBus)") {
        w.line("modEventBus.addListener(${clsName}Network::registerPackets);")
    }
    w.line()
    w.block("private static void registerPackets($event event)") {
        if (new) {
            w.line("PayloadRegistrar registrar = event.registrar(\"1\");")
            for (p in toServer) {
                val name = p.javaClassName
                w.line(
                    "registrar.playToServer($name.TYPE, $name.CODEC, (packet, context) -> packet.handle((ServerPlayer) context.player()));",
                )
            }
            for (p in toClient) {
                val name = p.javaClassName
                w.line("registrar.playToClient($name.TYPE, $name.CODEC, (packet, context) -> ${clsName}ClientNetwork.handle(packet));")
            }
            return@block
        }
        w.line("IPayloadRegistrar registrar = event.registrar($clsName.MOD_ID).versioned(\"1\");")
        if (toServer.isNotEmpty()) w.addImport("net.minecraft.server.level.ServerPlayer")
        for (p in toServer) {
            val name = p.javaClassName
            w.block("registrar.play($name.ID, $name::read, handler -> handler.server((packet, context) ->", "));") {
                w.block("context.workHandler().execute(() ->", ");") {
                    w.line("if (context.player().orElse(null) instanceof ServerPlayer player) packet.handle(player);")
                }
            }
        }
        for (p in toClient) {
            val name = p.javaClassName
            w.line(
                "registrar.play($name.ID, $name::read, handler -> handler.client((packet, context) -> context.workHandler().execute(() -> ${clsName}ClientNetwork.handle(packet))));",
            )
        }
    }
    return { listOf(if (new) "PacketDistributor.sendToPlayer(player, packet);" else "PacketDistributor.PLAYER.with(player).send(packet);") }
}

private fun writeForge(w: JavaWriter, packets: List<Packet>, pkg: String, clsName: String, version: McVersion): Sending {
    val old = !version.atLeast("1.20.2")
    val location = version.location("$clsName.MOD_ID", "main")
    w.addImport("net.minecraft.resources.ResourceLocation", "net.minecraftforge.network.NetworkDirection")
    val value = if (old) {
        w.addImport("net.minecraftforge.network.NetworkRegistry", "net.minecraftforge.network.simple.SimpleChannel")
        "NetworkRegistry.newSimpleChannel($location, () -> \"1\", \"1\"::equals, \"1\"::equals)"
    } else {
        w.addImport("net.minecraftforge.network.ChannelBuilder", "net.minecraftforge.network.SimpleChannel")
        "ChannelBuilder.named($location).networkProtocolVersion(1).simpleChannel()"
    }
    w.field("public static final", "SimpleChannel", "CHANNEL", value)
    w.line()
    w.block("public static void register()") {
        for ((number, p) in packets.withIndex()) {
            val name = p.javaClassName
            val toServer = p.direction == PacketDirection.TO_SERVER
            val handler = if (toServer) {
                "packet.handle(context${if (old) ".get()" else ""}.getSender())"
            } else {
                w.addImport("$pkg.client.${clsName}ClientNetwork", "net.minecraftforge.network.PacketDistributor")
                "${clsName}ClientNetwork.handle(packet)"
            }
            w.line("CHANNEL.messageBuilder($name.class, $number, NetworkDirection.PLAY_TO_${if (toServer) "SERVER" else "CLIENT"})")
            w.line("    .encoder($name::write).decoder($name::read)")
            w.line("    .consumerMainThread((packet, context) -> $handler).add();")
        }
        if (version.atLeast("1.20.5")) w.line("CHANNEL.build();")
    }
    return {
        listOf(
            if (old) "CHANNEL.send(PacketDistributor.PLAYER.with(() -> player), packet);" else "CHANNEL.send(packet, PacketDistributor.PLAYER.with(player));",
        )
    }
}

