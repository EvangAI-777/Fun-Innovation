package mcstudio.codegen

import mcstudio.model.*

// Data attachment Java codegen -- Fabric and NeoForge attachments, and Forge capabilities.

private val TARGETS = mapOf(
    AttachmentTarget.PLAYER to ("Player" to "net.minecraft.world.entity.player.Player"),
    AttachmentTarget.ENTITY to ("Entity" to "net.minecraft.world.entity.Entity"),
    AttachmentTarget.CHUNK to ("LevelChunk" to "net.minecraft.world.level.chunk.LevelChunk"),
    AttachmentTarget.WORLD to ("ServerLevel" to "net.minecraft.server.level.ServerLevel"),
)
// Field names the data class can't have, because its methods use them
val ATTACHMENT_FIELDS = setOf("tag", "class")

/** The class with an attachment's values, and how they are saved. */
fun generateDataClass(attachment: Attachment, pkg: String, loader: String, version: McVersion): String {
    val name = attachment.javaClassName
    val w = JavaWriter(pkg)
    w.addImport("net.minecraft.nbt.CompoundTag")
    w.addImports(importsOf(attachment.fields))
    w.line()
    if (loader == "forge" && version.newer) {
        w.addImport("net.minecraftforge.common.capabilities.AutoRegisterCapability")
        w.annotation("AutoRegisterCapability")
    }
    w.block("public class $name") {
        if (loader != "forge") {
            w.addImport("com.mojang.serialization.Codec")
            w.field("public static final", "Codec<$name>", "CODEC", "CompoundTag.CODEC.xmap($name::new, $name::save)")
            w.line()
        }
        for (f in attachment.fields) {
            w.field("private", f.javaType, f.javaName, f.defaultJava)
        }
        if (attachment.fields.isNotEmpty()) w.line()
        w.block("public $name()") {}
        if (loader != "forge") {
            w.line()
            w.block("public $name(CompoundTag tag)") {
                w.line("load(tag);")
            }
        }
        writeAccessors(w, attachment.fields)
        w.line()
        w.block("public CompoundTag save()") {
            w.line("CompoundTag tag = new CompoundTag();")
            writeSave(w, attachment.fields)
            w.line("return tag;")
        }
        w.line()
        w.block("public final void load(CompoundTag tag)") {
            writeLoad(w, attachment.fields, version)
        }
    }
    return w.build()
}

/**
 * The class that registers all attachments, with a method to get each one.
 * `shared` writes a loader's half of a class that shared code calls. Architectury looks
 * for that half in a package named after the loader, in a class that has Impl at the end of its name.
 */
fun generateAttachmentsClass(
    attachments: List<Attachment>, pkg: String, clsName: String, loader: String, version: McVersion, shared: Boolean = false,
): String {
    val w = JavaWriter(if (shared) "$pkg.$loader" else pkg)
    if (shared) w.addImports(attachments.map { "$pkg.${it.javaClassName}" } + "$pkg.$clsName")
    w.line()
    if (loader == "architectury") {
        w.block("public class ${clsName}Attachments") {
            writeExpected(w, attachments)
        }
        return w.build()
    }
    w.addImport("net.minecraft.resources.ResourceLocation")
    val name = "${clsName}Attachments${if (shared) "Impl" else ""}"
    w.block("public class $name") {
        when (loader) {
            "forge" -> writeForge(w, attachments, clsName, version, name)
            "neoforge" -> writeNeoforge(w, attachments, clsName, version)
            else -> writeFabric(w, attachments, clsName, version)
        }
    }
    return w.build()
}

private fun writeExpected(w: JavaWriter, attachments: List<Attachment>) {
    w.addImport("dev.architectury.injectables.annotations.ExpectPlatform")
    for ((i, a) in attachments.withIndex()) {
        val (target, targetImport) = TARGETS.getValue(a.target)
        w.addImport(targetImport)
        if (i > 0) w.line()
        w.annotation("ExpectPlatform")
        w.block("public static ${a.javaClassName} get${a.javaName}($target target)") {
            w.comment("Each loader's module has the code that replaces this")
            w.line("throw new AssertionError();")
        }
    }
}

private fun writeGetters(w: JavaWriter, attachments: List<Attachment>, version: McVersion, expression: (Attachment) -> String) {
    for (a in attachments) {
        val (target, targetImport) = TARGETS.getValue(a.target)
        w.addImport(targetImport)
        w.line()
        w.block("public static ${a.javaClassName} get${a.javaName}($target target)") {
            if (a.target == AttachmentTarget.CHUNK) {
                w.comment("Chunks are only saved when something says they changed, and the caller may be about to")
                w.line(if (version.modern) "target.markUnsaved();" else "target.setUnsaved(true);")
            }
            w.line("return ${expression(a)};")
        }
    }
}

private fun writeFabric(w: JavaWriter, attachments: List<Attachment>, clsName: String, version: McVersion) {
    val pkg = "net.fabricmc.fabric.api.attachment.v1"
    w.addImport("$pkg.AttachmentRegistry", "$pkg.AttachmentTarget", "$pkg.AttachmentType")
    for (a in attachments) {
        val name = a.javaClassName
        var value = "AttachmentRegistry.<$name>builder().persistent($name.CODEC).initializer($name::new)"
        if (a.copyOnDeath) {
            value += ".copyOnDeath()"
        }
        value += ".buildAndRegister(${version.location("$clsName.MOD_ID", a.attachmentId)})"
        w.field("public static final", "AttachmentType<$name>", a.javaConstant, value)
    }
    writeGetters(w, attachments, version) { "((AttachmentTarget) target).getAttachedOrCreate(${it.javaConstant})" }
    w.line()
    w.comment("Loading this class is what registers its fields")
    w.block("public static void register()") {}
}

private fun writeNeoforge(w: JavaWriter, attachments: List<Attachment>, clsName: String, version: McVersion) {
    w.addImport(
        "net.neoforged.bus.api.IEventBus", "net.neoforged.neoforge.attachment.AttachmentType",
        "net.neoforged.neoforge.registries.DeferredHolder", "net.neoforged.neoforge.registries.DeferredRegister",
        "net.neoforged.neoforge.registries.NeoForgeRegistries",
    )
    w.field(
        "public static final", "DeferredRegister<AttachmentType<?>>", "ATTACHMENTS",
        "DeferredRegister.create(NeoForgeRegistries.Keys.ATTACHMENT_TYPES, $clsName.MOD_ID)",
    )
    w.line()
    for (a in attachments) {
        val name = a.javaClassName
        var codec = "$name.CODEC"
        if (version.newer) {
            w.addImport("com.mojang.serialization.MapCodec")
            codec = "MapCodec.assumeMapUnsafe($codec)"  // it is one: a CompoundTag
        }
        var value = "AttachmentType.builder(() -> new $name()).serialize($codec)"
        if (a.copyOnDeath) {
            value += ".copyOnDeath()"
        }
        w.field(
            "public static final", "DeferredHolder<AttachmentType<?>, AttachmentType<$name>>", a.javaConstant,
            "ATTACHMENTS.register(\"${a.attachmentId}\", () -> $value.build())",
        )
    }
    writeGetters(w, attachments, version) { "target.getData(${it.javaConstant})" }
    w.line()
    w.block("public static void register(IEventBus modEventBus)") {
        w.line("ATTACHMENTS.register(modEventBus);")
    }
}

/** Forge's event for giving data to a kind of thing. */
private fun attaching(target: String) =
    "AttachCapabilitiesEvent." + mapOf("Entity" to "Entities", "LevelChunk" to "LevelChunks", "Level" to "Levels").getValue(target)

private fun writeForge(w: JavaWriter, attachments: List<Attachment>, clsName: String, version: McVersion, cls: String) {
    val capabilities = "net.minecraftforge.common.capabilities"
    w.addImport(
        "java.util.function.BiConsumer", "java.util.function.Function", "net.minecraft.core.Direction", "net.minecraft.nbt.CompoundTag",
        "$capabilities.Capability", "$capabilities.CapabilityManager", "$capabilities.CapabilityToken",
        "$capabilities.ICapabilitySerializable", "net.minecraftforge.common.util.LazyOptional",
        "net.minecraftforge.event.AttachCapabilitiesEvent",
    )
    // Each event has a bus of its own since 1.21.6, and an annotation registers the data
    w.addImport(if (version.newer) "net.minecraftforge.eventbus.api.bus.BusGroup" else "net.minecraftforge.eventbus.api.IEventBus")
    if (!version.newer) w.addImport("net.minecraftforge.common.MinecraftForge", "$capabilities.RegisterCapabilitiesEvent")
    for (a in attachments) {
        w.field(
            "public static final", "Capability<${a.javaClassName}>", a.javaConstant, "CapabilityManager.get(new CapabilityToken<>() {})",
        )
    }
    writeGetters(w, attachments, version) { "target.getCapability(${it.javaConstant}).orElseGet(${it.javaClassName}::new)" }
    val players = attachments.filter { it.target == AttachmentTarget.PLAYER }
    // What Minecraft calls the thing, the method that attaches to it, and what gets attached. Players are entities too
    val groups = listOf(
        Triple("Entity" to "net.minecraft.world.entity.Entity", "attachToEntity", AttachmentTarget.ENTITY),
        Triple("LevelChunk" to "net.minecraft.world.level.chunk.LevelChunk", "attachToChunk", AttachmentTarget.CHUNK),
        Triple("Level" to "net.minecraft.world.level.Level", "attachToLevel", AttachmentTarget.WORLD),
    ).filter { (_, _, kind) -> attachments.any { it.target == kind } || kind == AttachmentTarget.ENTITY && players.isNotEmpty() }
    w.line()
    w.block("public static void register(${if (version.newer) "BusGroup" else "IEventBus"} modEventBus)") {
        if (!version.newer) w.line("modEventBus.addListener($cls::registerCapabilities);")
        for ((target, method) in groups) {
            w.line(
                if (version.newer) "${attaching(target.first)}.BUS.addListener($cls::$method);"
                else "MinecraftForge.EVENT_BUS.addGenericListener(${target.first}.class, $cls::$method);",
            )
        }
        val clone = if (version.newer) "PlayerEvent.Clone.BUS" else "MinecraftForge.EVENT_BUS"
        if (players.isNotEmpty()) w.line("$clone.addListener($cls::copyToNewPlayer);")
    }
    if (!version.newer) {
        w.line()
        w.block("private static void registerCapabilities(RegisterCapabilitiesEvent event)") {
            for (a in attachments) {
                w.line("event.register(${a.javaClassName}.class);")
            }
        }
    }
    fun attach(a: Attachment) {
        val name = a.javaClassName
        val location = version.location("$clsName.MOD_ID", a.attachmentId)
        w.line("event.addCapability($location, new Provider<>(${a.javaConstant}, new $name(), $name::save, $name::load));")
    }
    for ((target, method, kind) in groups) {
        w.addImport(target.second)
        w.line()
        val event = if (version.newer) attaching(target.first) else "AttachCapabilitiesEvent<${target.first}>"
        w.block("private static void $method($event event)") {
            attachments.filter { it.target == kind }.forEach(::attach)
            if (kind == AttachmentTarget.ENTITY && players.isNotEmpty()) {
                w.block("if (event.getObject() instanceof Player)") { players.forEach(::attach) }
            }
        }
    }
    if (players.isNotEmpty()) {
        w.addImport("net.minecraftforge.event.entity.player.PlayerEvent")
        w.line()
        w.comment("A player who dies or comes back from the End is a new player to the game")
        w.block("private static void copyToNewPlayer(PlayerEvent.Clone event)") {
            w.line("event.getOriginal().reviveCaps();")
            for (a in players) {
                val check = if (a.copyOnDeath) "" else "if (!event.isWasDeath()) "
                w.line("${check}get${a.javaName}(event.getEntity()).load(get${a.javaName}(event.getOriginal()).save());")
            }
            w.line("event.getOriginal().invalidateCaps();")
        }
    }
    writeForgeProvider(w, version)
}

private fun writeForgeProvider(w: JavaWriter, version: McVersion) {
    var parameter = ""
    if (version.atLeast("1.20.5")) {
        w.addImport("net.minecraft.core.HolderLookup")
        parameter = "HolderLookup.Provider registries"
    }
    val comma = if (parameter.isNotEmpty()) ", " else ""
    w.line()
    w.block("private static class Provider<T> implements ICapabilitySerializable<CompoundTag>") {
        for (
            (kind, name) in listOf(
                "Capability<T>" to "capability", "T" to "data", "Function<T, CompoundTag>" to "save",
                "BiConsumer<T, CompoundTag>" to "load", "LazyOptional<T>" to "holder",
            )
        ) {
            w.line("private final $kind $name;")
        }
        w.line()
        w.block("Provider(Capability<T> capability, T data, Function<T, CompoundTag> save, BiConsumer<T, CompoundTag> load)") {
            for (name in listOf("capability", "data", "save", "load")) {
                w.line("this.$name = $name;")
            }
            w.line("this.holder = LazyOptional.of(() -> data);")
        }
        for (
            (header, line) in listOf(
                "public <C> LazyOptional<C> getCapability(Capability<C> wanted, Direction side)" to "return capability.orEmpty(wanted, holder);",
                "public CompoundTag serializeNBT($parameter)" to "return save.apply(data);",
                "public void deserializeNBT($parameter${comma}CompoundTag tag)" to "load.accept(data, tag);",
            )
        ) {
            w.line()
            w.annotation("Override")
            w.block(header) {
                w.line(line)
            }
        }
    }
}

