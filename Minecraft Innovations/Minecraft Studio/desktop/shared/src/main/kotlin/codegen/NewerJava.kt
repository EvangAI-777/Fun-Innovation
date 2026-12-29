package mcstudio.codegen

/*
 * Java for Minecraft 1.21.11 and 26.4, made from the code for 1.21.4.
 *
 * This is for what only got another name or moved: the same thing for every mod loader, so it's all in one place. Where
 * the code itself is different, the parts that write it ask [McVersion].
 */

// Since -> the full old name -> the full new one
private val MOVED = mapOf(
    "1.21.11" to mapOf(
        "net.minecraft.resources.ResourceLocation" to "net.minecraft.resources.Identifier",
        "net.minecraft.world.entity.projectile.AbstractArrow" to "net.minecraft.world.entity.projectile.arrow.AbstractArrow",
        "net.minecraft.world.entity.animal.WaterAnimal" to "net.minecraft.world.entity.animal.fish.WaterAnimal",
        "net.minecraft.client.particle.TextureSheetParticle" to "net.minecraft.client.particle.SingleQuadParticle",
        "net.minecraft.advancements.critereon." to "net.minecraft.advancements.criterion.",
    ),
    "26.4" to mapOf(
        "net.minecraft.advancements.criterion." to "net.minecraft.advancements.predicates.",
        "net.minecraft.world.level.block.SoundType" to "net.minecraft.world.level.block.sounds.BlockSoundSets",
        "net.minecraft.client.gui.GuiGraphics" to "net.minecraft.client.gui.GuiGraphicsExtractor",
        // What a command can take. The old ones still compile, and then the game stops at the start
        "com.mojang.brigadier.arguments.StringArgumentType" to "net.minecraft.commands.arguments.StringArgument",
        "com.mojang.brigadier.arguments.IntegerArgumentType" to "net.minecraft.commands.arguments.IntegerArgument",
        "com.mojang.brigadier.arguments.FloatArgumentType" to "net.minecraft.commands.arguments.FloatArgument",
        "com.mojang.brigadier.arguments.BoolArgumentType" to "net.minecraft.commands.arguments.BooleanArgument",
        // Fabric's own library
        "net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerFactory" to "net.fabricmc.fabric.api.menu.v1.ExtendedMenuProvider",
        "net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerType" to "net.fabricmc.fabric.api.menu.v1.ExtendedMenuType",
        "net.fabricmc.fabric.api.itemgroup.v1.ItemGroupEvents" to "net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents",
        "net.fabricmc.fabric.api.itemgroup.v1.FabricItemGroup" to "net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab",
        "net.fabricmc.fabric.api.event.lifecycle.v1.ServerWorldEvents" to "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLevelEvents",
        "net.fabricmc.fabric.api.datagen.v1.FabricDataOutput" to "net.fabricmc.fabric.api.datagen.v1.FabricPackOutput",
        "net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry" to "net.minecraft.client.renderer.entity.EntityRenderers",
        "net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry" to "net.fabricmc.fabric.api.client.particle.v1.ParticleProviderRegistry",
    ),
)

// What the permission levels 0 to 4 are called
private val LEVELS = listOf("ALL", "MODERATORS", "GAMEMASTERS", "ADMINS", "OWNERS")
private val PERMISSIONS = listOf("", "MODERATOR", "GAMEMASTER", "ADMIN", "OWNER")
private val PERMISSION = Regex("""source -> source\.hasPermission\((\d)\)""")

// Since -> what the code says -> what it says there
private val REWORDED = mapOf(
    "1.21.11" to listOf(
        Regex("""\.isClientSide\b(?!\()""") to ".isClientSide()",
        Regex("""\bTagParser\.parseTag\(""") to "TagParser.parseCompoundFully(",
        Regex("""\.noCollission\(\)""") to ".noCollision()",
    ),
    "26.4" to listOf(
        Regex("""\bSoundType\.AMETHYST\b""") to "SoundType.AMETHYST_BLOCK",
        Regex("""\bEND_WORLD_TICK\b""") to "END_LEVEL_TICK",
        Regex("""\.playC2S\(\)""") to ".serverboundPlay()",
        Regex("""\.playS2C\(\)""") to ".clientboundPlay()",
        Regex("""\bItemGroupEvents\.modifyEntriesEvent\b""") to "ItemGroupEvents.modifyOutputEvent",
        Regex("""\b(ItemArgument\.item|BlockStateArgument\.block)\(buildContext\)""") to "$1()",
        Regex("""\b(ItemArgument\.getItem\([^()]*\))\.getItem\(\)""") to "$1.item().value()",
        Regex("""\bgetLightColor\(""") to "getLightCoords(",
        Regex("""\bgetUpdateTag\(HolderLookup\.Provider""") to "getUpdateTag(HolderGetter.Provider",
    ),
)

/** The same class, with the names that this version knows. */
fun newerJava(original: String, version: McVersion): String {
    var code = original
    for ((since, reworded) in REWORDED) {
        if (version.atLeast(since)) reworded.forEach { (old, new) -> code = old.replace(code, new) }
    }
    if (version.newest) {
        code = newest(code)
    } else if (version.newer) {
        code = PERMISSION.replace(code) { "Commands.hasPermission(Commands.LEVEL_${LEVELS[it.groupValues[1].toInt()]})" }
    }
    val names = linkedMapOf<String, String>()
    for ((since, moved) in MOVED) {
        if (!version.atLeast(since)) continue
        for ((old, new) in moved) {
            if (old !in code) continue
            code = code.replace(old, new)
            names[old.substringAfterLast('.')] = new.substringAfterLast('.')
        }
    }
    val changed = names.filter { (old, new) -> old != new }.keys
    if (changed.isEmpty()) return code
    // Whole words only, and nothing that a player reads
    val words = Regex("\"(?:[^\"\\\\\n]|\\\\.)*\"|(?<![\\w.])(?:" + changed.joinToString("|", transform = Regex::escape) + ")(?!\\w)")
    return words.replace(code) { names[it.value] ?: it.value }
}

/** What 26.4 put in classes that the code didn't need before. */
private fun newest(original: String): String {
    var code = original
    if (PERMISSION in code) {
        code = PERMISSION.replace(code) {
            val level = it.groupValues[1].toInt()
            if (level == 0) "source -> true"
            else "Commands.hasPermission(new PermissionCheck.Require(Permissions.COMMANDS_${PERMISSIONS[level]}))"
        }
        if ("PermissionCheck." in code) {
            code = import(code, "net.minecraft.server.permissions.PermissionCheck", "net.minecraft.server.permissions.Permissions")
        }
    }
    // Minecraft's own mobs have a class for themselves
    val mobs = Regex("(?<![\\w.])EntityType\\.(?=[A-Z][A-Z_]+\\b)")
    if (mobs in code) {
        code = import(mobs.replace(code, "EntityTypes."), "net.minecraft.world.entity.EntityTypes")
        code = withoutUnused(code, "net.minecraft.world.entity.EntityType")
    }
    if ("HolderGetter.Provider" in code) {
        code = withoutUnused(import(code, "net.minecraft.core.HolderGetter"), "net.minecraft.core.HolderLookup")
    }
    return overlayMessages(code)
}

/** Takes out an import that nothing needs any more. */
private fun withoutUnused(code: String, name: String): String {
    val line = "import $name;"
    val used = Regex("\\b${name.substringAfterLast('.')}\\b") in code.replace(line, "")
    return if (used) code else code.replace("$line\n", "")
}

/** Puts imports where they belong in the alphabet. */
private fun import(original: String, vararg names: String): String {
    var code = original
    for (name in names) {
        val line = "import $name;\n"
        if (line in code) continue
        val others = Regex("^import (?!static |java)[\\w.]+;\n", RegexOption.MULTILINE).findAll(code).toList()
        val after = others.find { it.value > line }?.range?.first ?: others.lastOrNull()?.let { it.range.last + 1 } ?: (code.indexOf(";\n") + 2)
        code = code.take(after) + line + code.drop(after)
    }
    return code
}

/** `displayClientMessage(text, true)` has a name of its own, and so has the one that goes to the chat. */
private fun overlayMessages(original: String): String {
    val call = ".displayClientMessage("
    var code = original
    var at = code.indexOf(call)
    while (at >= 0) {
        val start = at + call.length
        var end = start
        var depth = 1
        var comma = -1
        var quoted = false
        while (end < code.length && depth > 0) {
            val letter = code[end]
            if (quoted) {
                if (letter == '\\') end++
                quoted = letter != '"'
            } else {
                when (letter) {
                    '"' -> quoted = true
                    '(', '[', '{' -> depth++
                    ')', ']', '}' -> depth--
                    ',' -> if (depth == 1) comma = end
                }
            }
            end++
        }
        val overlay = if (comma > 0) code.substring(comma + 1, maxOf(comma + 1, minOf(end, code.length) - 1)).trim() else ""
        if (overlay == "true" || overlay == "false") {
            val name = if (overlay == "true") "sendOverlayMessage" else "sendSystemMessage"
            code = "${code.take(at)}.$name(${code.substring(start, comma)})${code.drop(end)}"
        }
        at = code.indexOf(call, at + 1)
    }
    return code
}
