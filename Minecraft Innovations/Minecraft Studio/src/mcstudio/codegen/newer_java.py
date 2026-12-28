"""Java for Minecraft 1.21.11 and 26.4, made from the code for 1.21.4.

This is for what only got another name or moved: the same thing for every mod loader, so it's all in one place. Where
the code itself is different, the parts that write it ask ``McVersion``.
"""

from __future__ import annotations

import re

from mcstudio.codegen.compat import McVersion

# Since -> the full old name -> the full new one
_MOVED = {
    "1.21.11": {
        "net.minecraft.resources.ResourceLocation": "net.minecraft.resources.Identifier",
        "net.minecraft.world.entity.projectile.AbstractArrow": "net.minecraft.world.entity.projectile.arrow.AbstractArrow",
        "net.minecraft.world.entity.animal.WaterAnimal": "net.minecraft.world.entity.animal.fish.WaterAnimal",
        "net.minecraft.client.particle.TextureSheetParticle": "net.minecraft.client.particle.SingleQuadParticle",
        "net.minecraft.advancements.critereon.": "net.minecraft.advancements.criterion.",
    },
    "26.4": {
        "net.minecraft.advancements.criterion.": "net.minecraft.advancements.predicates.",
        "net.minecraft.world.level.block.SoundType": "net.minecraft.world.level.block.sounds.BlockSoundSets",
        "net.minecraft.client.gui.GuiGraphics": "net.minecraft.client.gui.GuiGraphicsExtractor",
        # What a command can take. The old ones still compile, and then the game stops at the start
        **{f"com.mojang.brigadier.arguments.{old}ArgumentType": f"net.minecraft.commands.arguments.{new}Argument"
           for old, new in (("String", "String"), ("Integer", "Integer"), ("Float", "Float"), ("Bool", "Boolean"))},
        # Fabric's own library
        "net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerFactory": "net.fabricmc.fabric.api.menu.v1.ExtendedMenuProvider",
        "net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerType": "net.fabricmc.fabric.api.menu.v1.ExtendedMenuType",
        "net.fabricmc.fabric.api.itemgroup.v1.ItemGroupEvents": "net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents",
        "net.fabricmc.fabric.api.itemgroup.v1.FabricItemGroup": "net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab",
        "net.fabricmc.fabric.api.event.lifecycle.v1.ServerWorldEvents": "net.fabricmc.fabric.api.event.lifecycle.v1.ServerLevelEvents",
        "net.fabricmc.fabric.api.datagen.v1.FabricDataOutput": "net.fabricmc.fabric.api.datagen.v1.FabricPackOutput",
        "net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry": "net.minecraft.client.renderer.entity.EntityRenderers",
        "net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry": "net.fabricmc.fabric.api.client.particle.v1.ParticleProviderRegistry",
    },
}

# What the permission levels 0 to 4 are called
_LEVELS = ("ALL", "MODERATORS", "GAMEMASTERS", "ADMINS", "OWNERS")
_PERMISSIONS = ("", "MODERATOR", "GAMEMASTER", "ADMIN", "OWNER")

# Since -> what the code says -> what it says there
_REWORDED = {
    "1.21.11": {
        r"\.isClientSide\b(?!\()": ".isClientSide()",
        r"\bTagParser\.parseTag\(": "TagParser.parseCompoundFully(",
        r"\.noCollission\(\)": ".noCollision()",
    },
    "26.4": {
        r"\bSoundType\.AMETHYST\b": "SoundType.AMETHYST_BLOCK",
        r"\bEND_WORLD_TICK\b": "END_LEVEL_TICK",
        r"\.playC2S\(\)": ".serverboundPlay()",
        r"\.playS2C\(\)": ".clientboundPlay()",
        r"\bItemGroupEvents\.modifyEntriesEvent\b": "ItemGroupEvents.modifyOutputEvent",
        r"\b(ItemArgument\.item|BlockStateArgument\.block)\(buildContext\)": r"\1()",
        r"\b(ItemArgument\.getItem\([^()]*\))\.getItem\(\)": r"\1.item().value()",
        r"\bgetLightColor\(": "getLightCoords(",
        r"\bgetUpdateTag\(HolderLookup\.Provider": "getUpdateTag(HolderGetter.Provider",
    },
}


_PERMISSION = re.compile(r"source -> source\.hasPermission\((\d)\)")


def newer_java(code: str, version: McVersion) -> str:
    """The same class, with the names that this version knows."""
    for since, reworded in _REWORDED.items():
        if version.at_least(since):
            for old, new in reworded.items():
                code = re.sub(old, new, code)
    if version.newest:
        code = _newest(code)
    elif version.newer:
        code = _PERMISSION.sub(lambda m: f"Commands.hasPermission(Commands.LEVEL_{_LEVELS[int(m[1])]})", code)
    names: dict[str, str] = {}
    for since, moved in _MOVED.items():
        if version.at_least(since):
            for old, new in moved.items():
                if old in code:
                    code = code.replace(old, new)
                    names[old.rpartition(".")[2]] = new.rpartition(".")[2]
    names = {old: new for old, new in names.items() if old != new}
    if not names:
        return code
    # Whole words only, and nothing that a player reads
    words = re.compile(r'"(?:[^"\\\n]|\\.)*"|(?<![\w.])(?:' + "|".join(map(re.escape, names)) + r")(?!\w)")
    code = words.sub(lambda m: names.get(m[0], m[0]), code)
    return code


def _newest(code: str) -> str:
    """What 26.4 put in classes that the code didn't need before."""
    found = _PERMISSION.search(code)
    if found:
        code = _PERMISSION.sub(lambda m: (
            f"Commands.hasPermission(new PermissionCheck.Require(Permissions.COMMANDS_{_PERMISSIONS[int(m[1])]}))" if m[1] != "0" else "source -> true"), code)
        if "PermissionCheck." in code:
            code = _import(code, "net.minecraft.server.permissions.PermissionCheck", "net.minecraft.server.permissions.Permissions")
    # Minecraft's own mobs have a class for themselves
    code, mobs = re.subn(r"(?<![\w.])EntityType\.(?=[A-Z][A-Z_]+\b)", "EntityTypes.", code)
    if mobs:
        code = _import(code, "net.minecraft.world.entity.EntityTypes")
        if not re.search(r"\bEntityType\b", code.replace("import net.minecraft.world.entity.EntityType;", "")):
            code = code.replace("import net.minecraft.world.entity.EntityType;\n", "")
    if "HolderGetter.Provider" in code:
        code = _import(code, "net.minecraft.core.HolderGetter")
        if not re.search(r"\bHolderLookup\b", code.replace("import net.minecraft.core.HolderLookup;", "")):
            code = code.replace("import net.minecraft.core.HolderLookup;\n", "")
    return _overlay_messages(code)


def _import(code: str, *names: str) -> str:
    """Puts imports where they belong in the alphabet."""
    for name in names:
        line = f"import {name};\n"
        if line in code:
            continue
        others = [m for m in re.finditer(r"^import (?!static |java)[\w.]+;\n", code, re.M)]
        after = next((m.start() for m in others if m[0] > line), others[-1].end() if others else code.index(";\n") + 2)
        code = code[:after] + line + code[after:]
    return code


def _overlay_messages(code: str) -> str:
    """``displayClientMessage(text, true)`` has a name of its own, and so has the one that goes to the chat."""
    call, at = ".displayClientMessage(", 0
    while (at := code.find(call, at)) >= 0:
        start = end = at + len(call)
        depth, comma, quoted = 1, -1, False
        while end < len(code) and depth:
            letter = code[end]
            if quoted:
                end += letter == "\\"
                quoted = letter != '"'
            elif letter == '"':
                quoted = True
            elif letter in "([{":
                depth += 1
            elif letter in ")]}":
                depth -= 1
            elif letter == "," and depth == 1:
                comma = end
            end += 1
        overlay = code[comma + 1:end - 1].strip() if comma > 0 else ""
        if overlay in ("true", "false"):
            name = "sendOverlayMessage" if overlay == "true" else "sendSystemMessage"
            code = f"{code[:at]}.{name}({code[start:comma]}){code[end:]}"
        at += 1
    return code
