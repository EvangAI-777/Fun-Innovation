"""Networking Java codegen -- a record for each packet, and each loader's way to register, send and receive them.

Mods send with ``<Mod>Network.sendTo(player, new XPacket(...))`` and ``<Mod>ClientNetwork.sendToServer(new
XPacket(...))``. Each method only takes packets that go that way.
"""

from __future__ import annotations

from mcstudio.codegen import data
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter
from mcstudio.model.packet import Packet, PacketDirection

# Field names a packet can't have: what Java forbids in records, what packets have already, and what handlers use
RESERVED_FIELDS = set(
    "clone finalize getClass hashCode notify notifyAll toString wait type id player client packet buffer".split()
)
_PAYLOAD = "net.minecraft.network.protocol.common.custom.CustomPacketPayload"


def _payload_style(loader: str, version: McVersion) -> str:
    """How a packet is written for this loader: the game's payload types, its older payloads, or plain."""
    if loader == "forge":
        return "plain"
    if version.at_least("1.20.5"):
        return "typed"
    return "payload" if loader == "neoforge" else "id"


def split(packets: list[Packet]) -> tuple[list[Packet], list[Packet]]:
    """Packets to the server, and packets to players."""
    return (
        [p for p in packets if p.direction == PacketDirection.TO_SERVER],
        [p for p in packets if p.direction == PacketDirection.TO_CLIENT],
    )


def generate_packet_class(packet: Packet, pkg: str, cls_name: str, loader: str, version: McVersion) -> str:
    name, style = packet.java_class_name, _payload_style(loader, version)
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import("net.minecraft.network.FriendlyByteBuf", *data.imports(packet.fields))
    w.line()
    parameters = ", ".join(f"{data.java_type(f)} {f.java_name}" for f in packet.fields)
    implements = ""
    if style in ("typed", "payload"):
        w.add_import(_PAYLOAD)
        implements = " implements CustomPacketPayload"
    w.open_block(f"public record {name}({parameters}){implements}")
    location = version.location(f"{cls_name}.MOD_ID", packet.packet_id)
    if style != "plain":
        w.add_import("net.minecraft.resources.ResourceLocation")
    if style == "typed":
        w.add_import("net.minecraft.network.codec.StreamCodec")
        w.field("public static final", f"CustomPacketPayload.Type<{name}>", "TYPE", f"new CustomPacketPayload.Type<>({location})")
        w.field(
            "public static final", f"StreamCodec<FriendlyByteBuf, {name}>", "CODEC",
            f"CustomPacketPayload.codec({name}::write, {name}::read)",
        )
        w.line()
    elif style != "plain":
        w.field("public static final", "ResourceLocation", "ID", location)
        w.line()
    w.open_block(f"public static {name} read(FriendlyByteBuf buffer)")
    w.line(f"return new {name}({', '.join(data.buffer_read(f) for f in packet.fields)});")
    w.close_block()
    w.line()
    if style == "payload":
        w.annotation("Override")
    w.open_block("public void write(FriendlyByteBuf buffer)")
    for f in packet.fields:
        w.line(f"{data.buffer_write(f)};")
    w.close_block()
    if style == "typed":
        w.line()
        w.annotation("Override")
        w.open_block("public CustomPacketPayload.Type<? extends CustomPacketPayload> type()")
        w.line("return TYPE;")
        w.close_block()
    elif style == "payload":
        w.line()
        w.annotation("Override")
        w.open_block("public ResourceLocation id()")
        w.line("return ID;")
        w.close_block()
    if packet.direction == PacketDirection.TO_SERVER:
        w.add_import("net.minecraft.server.level.ServerPlayer")
        w.line()
        w.comment("Runs on the server. Players can send anything, so check what they are allowed to do")
        w.open_block("public void handle(ServerPlayer player)")
        for line in packet.body_lines:
            w.line(line)
        w.close_block()
    w.close_block()
    return w.build()


def generate_network_class(packets: list[Packet], pkg: str, cls_name: str, loader: str, version: McVersion) -> str:
    """The class that registers all packets, and sends the ones that go to players."""
    w = JavaWriter()
    w.set_package(pkg)
    w.line()
    w.open_block(f"public class {cls_name}Network")
    write = {
        "forge": _write_forge, "neoforge": _write_neoforge, "architectury": _write_architectury,
    }.get(loader, _write_fabric)
    send = write(w, packets, pkg, cls_name, version)
    for packet in split(packets)[1]:
        w.add_import("net.minecraft.server.level.ServerPlayer")
        w.line()
        w.open_block(f"public static void sendTo(ServerPlayer player, {packet.java_class_name} packet)")
        for line in send:
            w.line(line.format(name=packet.java_class_name))
        w.close_block()
    w.close_block()
    return w.build()


def generate_client_network_class(packets: list[Packet], pkg: str, cls_name: str, loader: str, version: McVersion) -> str:
    """The class only a player's game loads: it sends packets to the server and handles the ones that arrive."""
    to_server, to_client = split(packets)
    w = JavaWriter()
    w.set_package(f"{pkg}.client")
    w.add_import(*(f"{pkg}.{p.java_class_name}" for p in packets))
    w.line()
    w.open_block(f"public class {cls_name}ClientNetwork")
    new = version.at_least("1.20.5")
    fabric = loader in ("fabric", "quilt")
    if fabric:
        w.add_import("net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking")
        w.open_block("public static void register()")
        for p in to_client:
            name = p.java_class_name
            if new:
                w.line(f"ClientPlayNetworking.registerGlobalReceiver({name}.TYPE, (packet, context) -> handle(packet));")
            else:
                w.open_block(
                    f"ClientPlayNetworking.registerGlobalReceiver({name}.ID, (client, connection, buffer, sender) ->"
                )
                w.line(f"{name} packet = {name}.read(buffer);")
                w.line("client.execute(() -> handle(packet));")
                w.close_block(");")
        w.close_block()
    if loader == "architectury":
        w.add_import("dev.architectury.networking.NetworkManager")
        s2c = "s2c" if version.newest else "serverToClient"
        w.open_block("public static void register()")
        for p in to_client:
            name = p.java_class_name
            if new:
                w.line(f"NetworkManager.registerReceiver(NetworkManager.{s2c}(), {name}.TYPE, {name}.CODEC,")
                w.line("    (packet, context) -> context.queue(() -> handle(packet)));")
            else:
                w.open_block(
                    f"NetworkManager.registerReceiver(NetworkManager.serverToClient(), {name}.ID, (buffer, context) ->"
                )
                w.line(f"{name} packet = {name}.read(buffer);")
                w.line("context.queue(() -> handle(packet));")
                w.close_block(");")
        w.close_block()
        send = ["NetworkManager.sendToServer(packet);"] if new else [
            "FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());", "packet.write(buffer);",
            "NetworkManager.sendToServer({name}.ID, buffer);",
        ]
    elif fabric and new:
        send = ["ClientPlayNetworking.send(packet);"]
    elif fabric:
        send = [
            "FriendlyByteBuf buffer = PacketByteBufs.create();", "packet.write(buffer);",
            "ClientPlayNetworking.send({name}.ID, buffer);",
        ]
    elif loader == "neoforge":
        send = [f"{'Client' * version.newer}PacketDistributor.sendToServer(packet);" if new else "PacketDistributor.SERVER.noArg().send(packet);"]
    elif not version.at_least("1.20.2"):
        send = [f"{cls_name}Network.CHANNEL.sendToServer(packet);"]
    else:
        send = [f"{cls_name}Network.CHANNEL.send(packet, PacketDistributor.SERVER.noArg());"]
    for p in to_server:
        if fabric and not new:
            w.add_import("net.fabricmc.fabric.api.networking.v1.PacketByteBufs", "net.minecraft.network.FriendlyByteBuf")
        elif loader == "architectury" and not new:
            w.add_import("io.netty.buffer.Unpooled", "net.minecraft.network.FriendlyByteBuf")
        elif loader == "neoforge":
            w.add_import("net.neoforged.neoforge.client.network.ClientPacketDistributor" if version.newer else
                         "net.neoforged.neoforge.network.PacketDistributor")
        elif loader == "forge":
            w.add_import(f"{pkg}.{cls_name}Network")
            if version.at_least("1.20.2"):
                w.add_import("net.minecraftforge.network.PacketDistributor")
        w.line()
        w.open_block(f"public static void sendToServer({p.java_class_name} packet)")
        for line in send:
            w.line(line.format(name=p.java_class_name))
        w.close_block()
    for p in to_client:
        w.add_import("net.minecraft.client.Minecraft", "net.minecraft.client.player.LocalPlayer", *data.imports(p.fields))
        w.line()
        w.open_block(f"public static void handle({p.java_class_name} packet)")
        w.line("Minecraft client = Minecraft.getInstance();")
        w.line("LocalPlayer player = client.player;")
        w.line("if (player == null) return;")
        for f in p.fields:
            w.line(f"{data.java_type(f)} {f.java_name} = packet.{f.java_name}();")
        for line in p.body_lines:
            w.line(line)
        w.close_block()
    w.close_block()
    return w.build()


def _write_fabric(w: JavaWriter, packets: list[Packet], pkg: str, cls_name: str, version: McVersion) -> list[str]:
    api = "net.fabricmc.fabric.api.networking.v1"
    to_server, to_client = split(packets)
    w.add_import(f"{api}.ServerPlayNetworking")
    new = version.at_least("1.20.5")
    w.open_block("public static void register()")
    if new:
        w.add_import(f"{api}.PayloadTypeRegistry")
        for group, side in ((to_server, "playC2S"), (to_client, "playS2C")):
            for p in group:
                w.line(f"PayloadTypeRegistry.{side}().register({p.java_class_name}.TYPE, {p.java_class_name}.CODEC);")
        for p in to_server:
            w.line(
                f"ServerPlayNetworking.registerGlobalReceiver({p.java_class_name}.TYPE, "
                "(packet, context) -> packet.handle(context.player()));"
            )
        w.close_block()
        return ["ServerPlayNetworking.send(player, packet);"]
    for p in to_server:
        name = p.java_class_name
        w.open_block(
            f"ServerPlayNetworking.registerGlobalReceiver({name}.ID, (server, player, connection, buffer, sender) ->"
        )
        w.line(f"{name} packet = {name}.read(buffer);")
        w.line("server.execute(() -> packet.handle(player));")
        w.close_block(");")
    w.close_block()
    if to_client:
        w.add_import(f"{api}.PacketByteBufs", "net.minecraft.network.FriendlyByteBuf")
    return [
        "FriendlyByteBuf buffer = PacketByteBufs.create();", "packet.write(buffer);",
        "ServerPlayNetworking.send(player, {name}.ID, buffer);",
    ]


def _write_architectury(w: JavaWriter, packets: list[Packet], pkg: str, cls_name: str, version: McVersion) -> list[str]:
    to_server, to_client = split(packets)
    new = version.at_least("1.20.5")
    w.add_import("dev.architectury.networking.NetworkManager")
    if to_server:
        w.add_import("net.minecraft.server.level.ServerPlayer")
    c2s = "c2s" if version.newest else "clientToServer"
    w.open_block("public static void register()")
    for p in to_server:
        name = p.java_class_name
        if new:
            w.line(f"NetworkManager.registerReceiver(NetworkManager.{c2s}(), {name}.TYPE, {name}.CODEC,")
            w.line("    (packet, context) -> context.queue(() -> packet.handle((ServerPlayer) context.getPlayer())));")
        else:
            w.open_block(
                f"NetworkManager.registerReceiver(NetworkManager.clientToServer(), {name}.ID, (buffer, context) ->"
            )
            w.line(f"{name} packet = {name}.read(buffer);")
            w.line("context.queue(() -> packet.handle((ServerPlayer) context.getPlayer()));")
            w.close_block(");")
    if new and to_client:
        w.add_import("dev.architectury.platform.Platform", "dev.architectury.utils.Env")
        w.comment(f"A player's game gets to know these in {cls_name}ClientNetwork, together with what handles them")
        w.open_block("if (Platform.getEnvironment() == Env.SERVER)")
        for p in to_client:
            w.line(f"NetworkManager.registerS2CPayloadType({p.java_class_name}.TYPE, {p.java_class_name}.CODEC);")
        w.close_block()
    w.close_block()
    if new:
        return ["NetworkManager.sendToPlayer(player, packet);"]
    if to_client:
        w.add_import("io.netty.buffer.Unpooled", "net.minecraft.network.FriendlyByteBuf")
    return [
        "FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());", "packet.write(buffer);",
        "NetworkManager.sendToPlayer(player, {name}.ID, buffer);",
    ]


def _write_neoforge(w: JavaWriter, packets: list[Packet], pkg: str, cls_name: str, version: McVersion) -> list[str]:
    to_server, to_client = split(packets)
    new = version.at_least("1.20.5")
    network = "net.neoforged.neoforge.network"
    event = "RegisterPayloadHandlersEvent" if new else "RegisterPayloadHandlerEvent"
    registrar = "PayloadRegistrar" if new else "IPayloadRegistrar"
    w.add_import("net.neoforged.bus.api.IEventBus", f"{network}.event.{event}", f"{network}.registration.{registrar}")
    if to_server and new:
        w.add_import("net.minecraft.server.level.ServerPlayer")
    if to_client:
        w.add_import(f"{network}.PacketDistributor", f"{pkg}.client.{cls_name}ClientNetwork")
    w.open_block("public static void register(IEventBus modEventBus)")
    w.line(f"modEventBus.addListener({cls_name}Network::registerPackets);")
    w.close_block()
    w.line()
    w.open_block(f"private static void registerPackets({event} event)")
    if new:
        w.line('PayloadRegistrar registrar = event.registrar("1");')
        for p in to_server:
            name = p.java_class_name
            w.line(
                f"registrar.playToServer({name}.TYPE, {name}.CODEC, "
                "(packet, context) -> packet.handle((ServerPlayer) context.player()));"
            )
        for p in to_client:
            name = p.java_class_name
            w.line(f"registrar.playToClient({name}.TYPE, {name}.CODEC, (packet, context) -> {cls_name}ClientNetwork.handle(packet));")
        w.close_block()
        return ["PacketDistributor.sendToPlayer(player, packet);"]
    w.line(f'IPayloadRegistrar registrar = event.registrar({cls_name}.MOD_ID).versioned("1");')
    if to_server:
        w.add_import("net.minecraft.server.level.ServerPlayer")
    for p in to_server:
        name = p.java_class_name
        w.open_block(f"registrar.play({name}.ID, {name}::read, handler -> handler.server((packet, context) ->")
        w.open_block("context.workHandler().execute(() ->")
        w.line("if (context.player().orElse(null) instanceof ServerPlayer player) packet.handle(player);")
        w.close_block(");")
        w.close_block("));")
    for p in to_client:
        name = p.java_class_name
        w.line(
            f"registrar.play({name}.ID, {name}::read, handler -> handler.client((packet, context) -> "
            f"context.workHandler().execute(() -> {cls_name}ClientNetwork.handle(packet))));"
        )
    w.close_block()
    return ["PacketDistributor.PLAYER.with(player).send(packet);"]


def _write_forge(w: JavaWriter, packets: list[Packet], pkg: str, cls_name: str, version: McVersion) -> list[str]:
    old = not version.at_least("1.20.2")
    location = version.location(f"{cls_name}.MOD_ID", "main")
    w.add_import("net.minecraft.resources.ResourceLocation", "net.minecraftforge.network.NetworkDirection")
    if old:
        w.add_import("net.minecraftforge.network.NetworkRegistry", "net.minecraftforge.network.simple.SimpleChannel")
        value = f'NetworkRegistry.newSimpleChannel({location}, () -> "1", "1"::equals, "1"::equals)'
    else:
        w.add_import("net.minecraftforge.network.ChannelBuilder", "net.minecraftforge.network.SimpleChannel")
        value = f"ChannelBuilder.named({location}).networkProtocolVersion(1).simpleChannel()"
    w.field("public static final", "SimpleChannel", "CHANNEL", value)
    w.line()
    w.open_block("public static void register()")
    for number, p in enumerate(packets):
        name = p.java_class_name
        to_server = p.direction == PacketDirection.TO_SERVER
        if to_server:
            handler = f"packet.handle(context{'.get()' if old else ''}.getSender())"
        else:
            w.add_import(f"{pkg}.client.{cls_name}ClientNetwork", "net.minecraftforge.network.PacketDistributor")
            handler = f"{cls_name}ClientNetwork.handle(packet)"
        w.line(f"CHANNEL.messageBuilder({name}.class, {number}, NetworkDirection.PLAY_TO_{'SERVER' if to_server else 'CLIENT'})")
        w.line(f"    .encoder({name}::write).decoder({name}::read)")
        w.line(f"    .consumerMainThread((packet, context) -> {handler}).add();")
    if version.at_least("1.20.5"):
        w.line("CHANNEL.build();")
    w.close_block()
    if old:
        return ["CHANNEL.send(PacketDistributor.PLAYER.with(() -> player), packet);"]
    return ["CHANNEL.send(packet, PacketDistributor.PLAYER.with(player));"]
