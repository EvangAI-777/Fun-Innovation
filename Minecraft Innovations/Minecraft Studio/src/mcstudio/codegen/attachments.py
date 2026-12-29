"""Data attachment Java codegen -- Fabric and NeoForge attachments, and Forge capabilities."""

from __future__ import annotations

from mcstudio.codegen import data
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter
from mcstudio.model.attachment import Attachment, AttachmentTarget

_TARGETS = {
    AttachmentTarget.PLAYER: ("Player", "net.minecraft.world.entity.player.Player"),
    AttachmentTarget.ENTITY: ("Entity", "net.minecraft.world.entity.Entity"),
    AttachmentTarget.CHUNK: ("LevelChunk", "net.minecraft.world.level.chunk.LevelChunk"),
    AttachmentTarget.WORLD: ("ServerLevel", "net.minecraft.server.level.ServerLevel"),
}
# Field names the data class can't have, because its methods use them
RESERVED_FIELDS = {"tag", "class"}


def generate_data_class(attachment: Attachment, pkg: str, loader: str, version: McVersion) -> str:
    """The class with an attachment's values, and how they are saved."""
    name = attachment.java_class_name
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import("net.minecraft.nbt.CompoundTag", *data.imports(attachment.fields))
    w.line()
    if loader == "forge" and version.newest:
        w.add_import("net.minecraftforge.common.capabilities.AutoRegisterCapability")
        w.annotation("AutoRegisterCapability")
    w.open_block(f"public class {name}")
    if loader != "forge":
        w.add_import("com.mojang.serialization.Codec")
        w.field("public static final", f"Codec<{name}>", "CODEC", f"CompoundTag.CODEC.xmap({name}::new, {name}::save)")
        w.line()
    for f in attachment.fields:
        w.field("private", data.java_type(f), f.java_name, data.default_value(f))
    if attachment.fields:
        w.line()
    w.open_block(f"public {name}()")
    w.close_block()
    if loader != "forge":
        w.line()
        w.open_block(f"public {name}(CompoundTag tag)")
        w.line("load(tag);")
        w.close_block()
    data.write_accessors(w, attachment.fields)
    w.line()
    w.open_block("public CompoundTag save()")
    w.line("CompoundTag tag = new CompoundTag();")
    data.write_save(w, attachment.fields)
    w.line("return tag;")
    w.close_block()
    w.line()
    w.open_block("public final void load(CompoundTag tag)")
    data.write_load(w, attachment.fields, version)
    w.close_block()
    w.close_block()
    return w.build()


def generate_attachments_class(
    attachments: list[Attachment], pkg: str, cls_name: str, loader: str, version: McVersion, shared: bool = False,
) -> str:
    """The class that registers all attachments, with a method to get each one.

    ``shared`` writes a loader's half of a class that shared code calls. Architectury looks for that half in a package
    named after the loader, in a class that has Impl at the end of its name.
    """
    w = JavaWriter()
    w.set_package(f"{pkg}.{loader}" if shared else pkg)
    if shared:
        w.add_import(f"{pkg}.{cls_name}", *(f"{pkg}.{a.java_class_name}" for a in attachments))
    w.line()
    if loader == "architectury":
        w.open_block(f"public class {cls_name}Attachments")
        _write_expected(w, attachments)
        w.close_block()
        return w.build()
    w.add_import("net.minecraft.resources.ResourceLocation")
    name = f"{cls_name}Attachments{'Impl' if shared else ''}"
    w.open_block(f"public class {name}")
    write = {"forge": _write_forge, "neoforge": _write_neoforge}.get(loader, _write_fabric)
    write(w, attachments, cls_name, version, name)
    w.close_block()
    return w.build()


def _write_expected(w: JavaWriter, attachments: list[Attachment]) -> None:
    w.add_import("dev.architectury.injectables.annotations.ExpectPlatform")
    for i, a in enumerate(attachments):
        target, target_import = _TARGETS[a.target]
        w.add_import(target_import)
        if i:
            w.line()
        w.annotation("ExpectPlatform")
        w.open_block(f"public static {a.java_class_name} get{a.java_name}({target} target)")
        w.comment("Each loader's module has the code that replaces this")
        w.line("throw new AssertionError();")
        w.close_block()


def _write_getters(w: JavaWriter, attachments: list[Attachment], version: McVersion, expression: str) -> None:
    for a in attachments:
        target, target_import = _TARGETS[a.target]
        w.add_import(target_import)
        w.line()
        w.open_block(f"public static {a.java_class_name} get{a.java_name}({target} target)")
        if a.target == AttachmentTarget.CHUNK:
            w.comment("Chunks are only saved when something says they changed, and the caller may be about to")
            w.line("target.markUnsaved();" if version.modern else "target.setUnsaved(true);")
        w.line(f"return {expression.format(constant=a.java_constant, name=a.java_class_name)};")
        w.close_block()


def _write_fabric(w: JavaWriter, attachments: list[Attachment], cls_name: str, version: McVersion, cls: str) -> None:
    package = "net.fabricmc.fabric.api.attachment.v1"
    w.add_import(f"{package}.AttachmentRegistry", f"{package}.AttachmentTarget", f"{package}.AttachmentType")
    for a in attachments:
        name = a.java_class_name
        value = f"AttachmentRegistry.<{name}>builder().persistent({name}.CODEC).initializer({name}::new)"
        if a.copy_on_death:
            value += ".copyOnDeath()"
        value += f".buildAndRegister({version.location(f'{cls_name}.MOD_ID', a.attachment_id)})"
        w.field("public static final", f"AttachmentType<{name}>", a.java_constant, value)
    _write_getters(w, attachments, version, "((AttachmentTarget) target).getAttachedOrCreate({constant})")
    w.line()
    w.comment("Loading this class is what registers its fields")
    w.open_block("public static void register()")
    w.close_block()


def _write_neoforge(w: JavaWriter, attachments: list[Attachment], cls_name: str, version: McVersion, cls: str) -> None:
    w.add_import(
        "net.neoforged.bus.api.IEventBus",
        "net.neoforged.neoforge.attachment.AttachmentType",
        "net.neoforged.neoforge.registries.DeferredHolder",
        "net.neoforged.neoforge.registries.DeferredRegister",
        "net.neoforged.neoforge.registries.NeoForgeRegistries",
    )
    w.field(
        "public static final", "DeferredRegister<AttachmentType<?>>", "ATTACHMENTS",
        f"DeferredRegister.create(NeoForgeRegistries.Keys.ATTACHMENT_TYPES, {cls_name}.MOD_ID)",
    )
    w.line()
    for a in attachments:
        name = a.java_class_name
        codec = f"{name}.CODEC"
        if version.newer:
            w.add_import("com.mojang.serialization.MapCodec")
            codec = f"MapCodec.assumeMapUnsafe({codec})"  # it is one: a CompoundTag
        value = f"AttachmentType.builder(() -> new {name}()).serialize({codec})"
        if a.copy_on_death:
            value += ".copyOnDeath()"
        w.field(
            "public static final", f"DeferredHolder<AttachmentType<?>, AttachmentType<{name}>>", a.java_constant,
            f'ATTACHMENTS.register("{a.attachment_id}", () -> {value}.build())',
        )
    _write_getters(w, attachments, version, "target.getData({constant})")
    w.line()
    w.open_block("public static void register(IEventBus modEventBus)")
    w.line("ATTACHMENTS.register(modEventBus);")
    w.close_block()


def _attaching(target: str) -> str:
    """Forge's event for giving data to a kind of thing."""
    return "AttachCapabilitiesEvent." + {"Entity": "Entities", "LevelChunk": "LevelChunks", "Level": "Levels"}[target]


def _write_forge(w: JavaWriter, attachments: list[Attachment], cls_name: str, version: McVersion, cls: str) -> None:
    capabilities = "net.minecraftforge.common.capabilities"
    w.add_import(
        "java.util.function.BiConsumer",
        "java.util.function.Function",
        "net.minecraft.core.Direction",
        "net.minecraft.nbt.CompoundTag",
        f"{capabilities}.Capability",
        f"{capabilities}.CapabilityManager",
        f"{capabilities}.CapabilityToken",
        f"{capabilities}.ICapabilitySerializable",
        "net.minecraftforge.common.util.LazyOptional",
        "net.minecraftforge.event.AttachCapabilitiesEvent",
    )
    # Each event has a bus of its own since 1.21.6, and in 26.4 an annotation registers the data
    w.add_import("net.minecraftforge.eventbus.api.bus.BusGroup" if version.newer else "net.minecraftforge.eventbus.api.IEventBus")
    if not version.newer:
        w.add_import("net.minecraftforge.common.MinecraftForge")
    if not version.newest:
        w.add_import(f"{capabilities}.RegisterCapabilitiesEvent")
    for a in attachments:
        w.field(
            "public static final", f"Capability<{a.java_class_name}>", a.java_constant,
            "CapabilityManager.get(new CapabilityToken<>() {})",
        )
    _write_getters(w, attachments, version, "target.getCapability({constant}).orElseGet({name}::new)")

    players = [a for a in attachments if a.target == AttachmentTarget.PLAYER]
    groups = [
        ("Entity", "net.minecraft.world.entity.Entity", "attachToEntity",
         [a for a in attachments if a.target == AttachmentTarget.ENTITY], players),
        ("LevelChunk", "net.minecraft.world.level.chunk.LevelChunk", "attachToChunk",
         [a for a in attachments if a.target == AttachmentTarget.CHUNK], []),
        ("Level", "net.minecraft.world.level.Level", "attachToLevel",
         [a for a in attachments if a.target == AttachmentTarget.WORLD], []),
    ]
    groups = [g for g in groups if g[3] or g[4]]
    w.line()
    w.open_block(f"public static void register({'BusGroup' if version.newer else 'IEventBus'} modEventBus)")
    if not version.newest:
        listen = "RegisterCapabilitiesEvent.BUS" if version.newer else "modEventBus"
        w.line(f"{listen}.addListener({cls}::registerCapabilities);")
    for target, _, method, _, _ in groups:
        if version.newer:
            w.line(f"{_attaching(target)}.BUS.addListener({cls}::{method});")
        else:
            w.line(f"MinecraftForge.EVENT_BUS.addGenericListener({target}.class, {cls}::{method});")
    if players:
        w.line(f"{'PlayerEvent.Clone.BUS' if version.newer else 'MinecraftForge.EVENT_BUS'}.addListener({cls}::copyToNewPlayer);")
    w.close_block()
    if not version.newest:
        w.line()
        w.open_block("private static void registerCapabilities(RegisterCapabilitiesEvent event)")
        for a in attachments:
            w.line(f"event.register({a.java_class_name}.class);")
        w.close_block()

    def attach(a: Attachment) -> None:
        name = a.java_class_name
        location = version.location(f"{cls_name}.MOD_ID", a.attachment_id)
        w.line(
            f"event.addCapability({location}, "
            f"new Provider<>({a.java_constant}, new {name}(), {name}::save, {name}::load));"
        )

    for target, target_import, method, everything, only_players in groups:
        w.add_import(target_import)
        w.line()
        event = _attaching(target) if version.newer else f"AttachCapabilitiesEvent<{target}>"
        w.open_block(f"private static void {method}({event} event)")
        for a in everything:
            attach(a)
        if only_players:
            w.open_block("if (event.getObject() instanceof Player)")
            for a in only_players:
                attach(a)
            w.close_block()
        w.close_block()

    if players:
        w.add_import("net.minecraftforge.event.entity.player.PlayerEvent")
        w.line()
        w.comment("A player who dies or comes back from the End is a new player to the game")
        w.open_block("private static void copyToNewPlayer(PlayerEvent.Clone event)")
        w.line("event.getOriginal().reviveCaps();")
        for a in players:
            check = "" if a.copy_on_death else "if (!event.isWasDeath()) "
            w.line(f"{check}get{a.java_name}(event.getEntity()).load(get{a.java_name}(event.getOriginal()).save());")
        w.line("event.getOriginal().invalidateCaps();")
        w.close_block()
    _write_forge_provider(w, version)


def _write_forge_provider(w: JavaWriter, version: McVersion) -> None:
    parameter = ""
    if version.at_least("1.20.5"):
        w.add_import("net.minecraft.core.HolderLookup")
        parameter = "HolderLookup.Provider registries"
    comma = ", " if parameter else ""
    w.line()
    w.open_block("private static class Provider<T> implements ICapabilitySerializable<CompoundTag>")
    for kind, name in (
        ("Capability<T>", "capability"), ("T", "data"), ("Function<T, CompoundTag>", "save"),
        ("BiConsumer<T, CompoundTag>", "load"), ("LazyOptional<T>", "holder"),
    ):
        w.line(f"private final {kind} {name};")
    w.line()
    w.open_block(
        "Provider(Capability<T> capability, T data, Function<T, CompoundTag> save, BiConsumer<T, CompoundTag> load)"
    )
    for name in ("capability", "data", "save", "load"):
        w.line(f"this.{name} = {name};")
    w.line("this.holder = LazyOptional.of(() -> data);")
    w.close_block()
    for header, line in (
        ("public <C> LazyOptional<C> getCapability(Capability<C> wanted, Direction side)", "return capability.orEmpty(wanted, holder);"),
        (f"public CompoundTag serializeNBT({parameter})", "return save.apply(data);"),
        (f"public void deserializeNBT({parameter}{comma}CompoundTag tag)", "load.accept(data, tag);"),
    ):
        w.line()
        w.annotation("Override")
        w.open_block(header)
        w.line(line)
        w.close_block()
    w.close_block()
