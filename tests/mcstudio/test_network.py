"""Packets: the model, their Java for each loader and what the validator says about them."""

import pytest

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.network import generate_client_network_class, generate_network_class, generate_packet_class
from mcstudio.export.base import export_project
from mcstudio.model.data import DataField, DataType
from mcstudio.model.packet import Packet, PacketDirection
from mcstudio.model.project import ModProject
from mcstudio.validate import validate

CAST = Packet("cast_spell", fields=[DataField("spell_id"), DataField("target", DataType.BLOCK_POS)], body_lines=["x();"])
SHOW = Packet("show", PacketDirection.TO_CLIENT, [DataField("text", DataType.TEXT)], ["y(text);"])
TARGETS = [
    ("fabric", "1.20.4"), ("fabric", "1.21.4"), ("neoforge", "1.20.4"), ("neoforge", "1.21.4"),
    ("forge", "1.20.1"), ("forge", "1.20.4"), ("forge", "1.21.4"),
]


def network(loader: str, version: str, *packets: Packet) -> str:
    return generate_network_class(list(packets), "com.mm.mm", "Mm", loader, McVersion(version))


def client(loader: str, version: str, *packets: Packet) -> str:
    return generate_client_network_class(list(packets), "com.mm.mm", "Mm", loader, McVersion(version))


def found(*packets: Packet) -> list[str]:
    return [str(p) for p in validate(ModProject("mm", "M", packets=list(packets)))]


class TestModel:
    def test_round_trip(self, tmp_path):
        p = ModProject("mm", "M", packets=[CAST, SHOW])
        assert ModProject.load(p.save(tmp_path / "p.json")).packets == p.packets

    def test_bad_and_duplicate_ids(self):
        with pytest.raises(ValueError):
            Packet("Cast")
        with pytest.raises(ValueError):
            ModProject("mm", "M", packets=[CAST]).add_packet(CAST)

    def test_class_names(self):
        assert CAST.java_class_name == "CastSpellPacket"
        assert Packet("a/b-c").java_class_name == "ABCPacket"


class TestJava:
    @pytest.mark.parametrize("loader,version", TARGETS)
    def test_packet_class(self, loader, version):
        code = generate_packet_class(CAST, "p", "Mm", loader, McVersion(version))
        for line in (
            "public record CastSpellPacket(int spellId, BlockPos target)", "buffer.writeVarInt(spellId);",
            "buffer.writeBlockPos(target);", "return new CastSpellPacket(buffer.readVarInt(), buffer.readBlockPos());",
            "public void handle(ServerPlayer player) {",
        ):
            assert line in code
        assert ("StreamCodec" in code) == (loader != "forge" and version == "1.21.4")
        assert ("implements CustomPacketPayload" in code) == ((loader, version) in (
            ("fabric", "1.21.4"), ("neoforge", "1.20.4"), ("neoforge", "1.21.4")))
        assert "handle(" not in generate_packet_class(SHOW, "p", "Mm", loader, McVersion(version))

    @pytest.mark.parametrize("target,line,to_player,to_server", [
        (TARGETS[0], "ServerPlayNetworking.registerGlobalReceiver(CastSpellPacket.ID,",
         "ServerPlayNetworking.send(player, ShowPacket.ID, buffer);", "ClientPlayNetworking.send(CastSpellPacket.ID, buffer);"),
        (TARGETS[1], "PayloadTypeRegistry.playC2S().register(CastSpellPacket.TYPE, CastSpellPacket.CODEC);",
         "ServerPlayNetworking.send(player, packet);", "ClientPlayNetworking.send(packet);"),
        (TARGETS[2], "registrar.play(CastSpellPacket.ID, CastSpellPacket::read, handler -> handler.server(",
         "PacketDistributor.PLAYER.with(player).send(packet);", "PacketDistributor.SERVER.noArg().send(packet);"),
        (TARGETS[3], "registrar.playToServer(CastSpellPacket.TYPE, CastSpellPacket.CODEC,",
         "PacketDistributor.sendToPlayer(player, packet);", "PacketDistributor.sendToServer(packet);"),
        (TARGETS[4], "packet.handle(context.get().getSender())",
         "CHANNEL.send(PacketDistributor.PLAYER.with(() -> player), packet);", "MmNetwork.CHANNEL.sendToServer(packet);"),
        (TARGETS[5], "packet.handle(context.getSender())",
         "CHANNEL.send(packet, PacketDistributor.PLAYER.with(player));",
         "MmNetwork.CHANNEL.send(packet, PacketDistributor.SERVER.noArg());"),
        (TARGETS[6], "CHANNEL.build();",
         "CHANNEL.send(packet, PacketDistributor.PLAYER.with(player));",
         "MmNetwork.CHANNEL.send(packet, PacketDistributor.SERVER.noArg());"),
    ])
    def test_registering_and_sending(self, target, line, to_player, to_server):
        code, client_code = network(*target, CAST, SHOW), client(*target, CAST, SHOW)
        assert line in code and to_player in code and to_server in client_code
        assert "sendTo(ServerPlayer player, ShowPacket packet)" in code and "sendToServer(CastSpellPacket packet)" in client_code

    @pytest.mark.parametrize("target", TARGETS)
    def test_each_method_takes_only_packets_that_go_that_way(self, target):
        assert "sendTo(" not in network(*target, CAST)
        assert "ClientNetwork" not in network(*target, CAST)
        assert "sendToServer(ShowPacket" not in client(*target, SHOW)

    def test_client_handler(self):
        code = client("neoforge", "1.21.4", SHOW)
        assert "String text = packet.text();\n        y(text);" in code and "LocalPlayer player = client.player;" in code

    @pytest.mark.parametrize("loader,call", [
        ("fabric", "MmNetwork.register();"), ("quilt", "MmNetwork.register();"), ("forge", "MmNetwork.register();"),
        ("neoforge", "MmNetwork.register(modEventBus);"),
    ])
    def test_export(self, loader, call, tmp_path):
        root = export_project(ModProject("mm", "M", packets=[CAST, SHOW]), loader, tmp_path)
        files = {f.name: f.read_text() for f in root.rglob("*.java")}
        assert call in files["Mm.java"] and {"CastSpellPacket.java", "ShowPacket.java", "MmNetwork.java"} <= set(files)
        if loader in ("fabric", "quilt"):
            assert "MmClientNetwork.register();" in files["MmClient.java"]


class TestValidate:
    def test_good(self):
        assert found(CAST, SHOW) == []

    @pytest.mark.parametrize("bad,message", [
        (Packet("a"), "warning: packet 'a': does nothing when it arrives"),
        (Packet("a", fields=[DataField("player")], body_lines=["x();"]), "error: packet 'a': field 'player' has a name"),
        (Packet("a", fields=[DataField("to_string")], body_lines=["x();"]), "field 'to_string' has a name"),
        (Packet("a", fields=[DataField("n", default=5)], body_lines=["x();"]), "the default of field 'n' does nothing"),
    ])
    def test_mistakes(self, bad, message):
        problems = found(bad)
        assert len(problems) == 1 and message in problems[0]

    def test_same_java_name(self):
        problems = found(Packet("a_b", body_lines=["x();"]), Packet("a.b", body_lines=["x();"]))
        assert problems == ["error: packet 'a.b': turns into the same Java name as packet 'a_b'. Rename one of them"]
