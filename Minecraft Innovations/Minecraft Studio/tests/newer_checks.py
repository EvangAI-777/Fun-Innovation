"""What ServerChecks.java and ClientChecks.java say in Minecraft 1.21.11 and 26.4, where the game's own names changed."""

import re

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.newer_java import newer_java

# Since -> what the checks say -> what they say there. The checks only call these, the exported mods don't
_REWORDED = {
    "1.21.11": {
        r"net\.minecraft\.world\.entity\.animal\.Chicken;": "net.minecraft.world.entity.animal.chicken.Chicken;",
        r"\.withPermission\(permission\)":
            ".withPermission(net.minecraft.server.permissions.LevelBasedPermissionSet.forLevel(net.minecraft.server.permissions.PermissionLevel.byId(permission)))",
        r"\.moveTo\(": ".snapTo(",
        r"\.location\(\)": ".identifier()",
        r"getAnalogOutputSignal\(level, crate\)": "getAnalogOutputSignal(level, crate, net.minecraft.core.Direction.NORTH)",
        r"SoundEvents\.WOLF_DEATH": 'BuiltInRegistries.SOUND_EVENT.getValue(id("minecraft:entity.wolf.death"))',
        r'\.getString\("some_text"\)': '.getStringOr("some_text", "")',
        # Things that get saved are written and read through these now
        r"CompoundTag saved = player\.saveWithoutId\(new CompoundTag\(\)\)": "CompoundTag saved = save(player)",
        r"other\.load\(saved\)": "load(other, saved)",
        r"copy\.load\(pig\.saveWithoutId\(new CompoundTag\(\)\)\)": "load(copy, save(pig))",
        r"(?=    private static void check\((?=[^}]*\}\n\n    private static void checkFood))": """    private static CompoundTag save(Entity entity) {
        var out = net.minecraft.world.level.storage.TagValueOutput.createWithContext(
            net.minecraft.util.ProblemReporter.DISCARDING, entity.level().registryAccess());
        entity.saveWithoutId(out);
        return out.buildResult();
    }

    private static void load(Entity entity, CompoundTag tag) {
        entity.load(net.minecraft.world.level.storage.TagValueInput.create(
            net.minecraft.util.ProblemReporter.DISCARDING, entity.level().registryAccess(), tag));
    }

""",
        # The window
        r"import net\.minecraft\.world\.level\.GameRules;": "import net.minecraft.world.level.gamerules.GameRules;",
        r"gamerule doMobSpawning": "gamerule spawn_mobs",
        r"time set noon": "time set 6000",
        r"client\.getBlockRenderer\(\)\.getBlockModel\(state\)\.getQuads\(state, direction, RandomSource\.create\(1\)\)\.get\(0\)\.getSprite\(\)":
            "client.getBlockRenderer().getBlockModel(state).collectParts(RandomSource.create(1)).get(0).getQuads(direction).get(0).sprite()",
        r"\.serverLevel\(\)": ".level()",
        r"getWindow\(\)\.getWindow\(\)": "getWindow().handle()",
        r'"onPress", window, (\w+), ([\w.]+), 0\)': r'"onButton", window, new net.minecraft.client.input.MouseButtonInfo(\1, 0), \2)',
        r"keyboardHandler\.keyPress\((.+?), key, 0, action, 0\)":
            r'keyboardHandler, KeyboardHandler.class, "keyPress", \1, action, new net.minecraft.client.input.KeyEvent(key, 0, 0))',
        r"c\.keyboardHandler, KeyboardHandler\.class, \"keyPress\"": 'call(c.keyboardHandler, KeyboardHandler.class, "keyPress"',
        r"\(int\) letter, 0\)": "new net.minecraft.client.input.CharacterEvent(letter, 0))",
        r"getMainRenderTarget\(\), saved": "getMainRenderTarget(), 1, saved",
    },
    "26.4": {
        r"net\.minecraft\.world\.level\.NoiseColumn;": "net.minecraft.world.level.levelgen.NoiseColumn;",
        r"import net\.minecraft\.world\.level\.levelgen\.DensityFunction;\n": "",
        r"try \{\s*return level\.getServer\(\)\.getCommands\(\)\.getDispatcher\(\)\.execute\(command, source\);\s*"
        r"\} catch \(CommandSyntaxException error\) \{\s*return -1;\s*\}": """int[] result = {-1};
        level.getServer().getCommands().performPrefixedCommand(source.withCallback((worked, number) -> { if (worked) result[0] = number; }), command);
        return result[0];""",
        r"\blevel\.random\b": "level.getRandom()",
        r"helper\.absolutePos\(BlockPos\.ZERO\)\.getCenter\(\)": "net.minecraft.world.phys.Vec3.atCenterOf(helper.absolutePos(BlockPos.ZERO))",
        r"\b(recipe|r)\.result\b": r"\1.result.create()",
        r"RandomState\.create\(\s*(\(*(?:\(NoiseBasedChunkGenerator\) )?generator\)?)\.generatorSettings\(\)\.value\(\), "
        r"(server\.registryAccess\(\)\.lookupOrThrow\(Registries\.NOISE\)), (\d+L)\)": r"RandomState.createForGenerator(\2, \3, generator, own)",
        r"generator\.getBiomeSource\(\)\.getNoiseBiome\((.+), state\.sampler\(\)\)": r"generator.getBiomeSource().createUncachedResolver(state).getNoiseBiome(\1)",
        r"generator\.getBiomeSource\(\), state,":
            "generator.getBiomeSource(), state.createClimateSampler(net.minecraft.world.level.levelgen.densityfunction.SamplerContext.EMPTY_UNCACHED), state,",
        # The ground is the same everywhere until its blocks get chosen, and here that is null
        r"real\.append\(block\.isAir\(\)": "real.append(column.isSolid(y) ? '#' : block.isAir()",
        r"chunk, 0, own, biome -> true": "chunk, own, biome -> true",
        r"\bchunk\.([xz])\b": r"chunk.\1()",
        r"server\.getStructureManager\(\)": "server.getStructureTemplateManager()",
        r"EntityType\.byString\(name\)": "BuiltInRegistries.ENTITY_TYPE.getOptional(id(name))",
        # The window. SDL opens it now, and it counts mouse buttons and keys in another way
        r"import org\.lwjgl\.glfw\.GLFW;": "import com.mojang.blaze3d.platform.InputConstants;",
        r"GLFW\.GLFW_": "InputConstants.",
        r"pressMouse\(1\)": "pressMouse(3)",
        r"MouseButtonInfo\(0, 0\)": "MouseButtonInfo(1, 0)",
        r"KeyEvent\(key, 0, 0\)": "KeyEvent(key, key == InputConstants.KEY_BACKSPACE ? 8 : 0, 0, false)",
        r"CharacterEvent\(letter, 0\)": "CharacterEvent(letter)",
        r'"onMove", window, atX, atY\)': '"onMove", window, atX, atY, 0.0, 0.0)',
        r"\b(c|client)\.screen\b": r"\1.gui.screen()",
        r" && c\.getOverlay\(\) == null": "",
        r"Integer\.parseInt\(client\.particleEngine\.countParticles\(\)\)":
            'java.util.Arrays.stream(client.particleEngine.countParticles().split("[^0-9]+")).filter(n -> !n.isEmpty()).mapToInt(Integer::parseInt).sum()',
        r"Gui\.class": "net.minecraft.client.gui.Hud.class",
        r"field\.get\(client\.gui\)": "field.get(client.gui.hud)",
        r"c\.getMainRenderTarget\(\)": "c.gameRenderer.mainRenderTarget()",
        r"false, Difficulty\.NORMAL, true,\s*new GameRules\(.*?\), WorldDataConfiguration": "new LevelSettings.DifficultySettings(Difficulty.NORMAL, false, false), true, WorldDataConfiguration",
        r"client\.getBlockRenderer\(\)\.getBlockModel\(state\)\.collectParts\(RandomSource\.create\(1\)\)\.get\(0\)\.getQuads\(direction\)\.get\(0\)\.sprite\(\)":
            "parts(client.getModelManager().getBlockStateModelSet().get(state)).get(0).getQuads(direction).get(0).materialInfo().sprite()",
        r"(?=    private static ServerPlayer player\()": """    private static List<net.minecraft.client.renderer.block.dispatch.BlockStateModelPart> parts(
        net.minecraft.client.renderer.block.dispatch.BlockStateModel model) {
        List<net.minecraft.client.renderer.block.dispatch.BlockStateModelPart> parts = new ArrayList<>();
        model.collectParts(RandomSource.create(1), parts);
        return parts;
    }

""",
        r"\.getMobSettings\(\)\.getMobs\(": """.getAttributes().applyModifier(
            net.minecraft.world.attribute.EnvironmentAttributes.NATURAL_MOB_SPAWNS, net.minecraft.world.level.biome.MobSpawnSettings.EMPTY).getMobsInCategory(""",
    },
}


def newer_checks(code: str, version: McVersion) -> str:
    """The same checks, in the words of this version."""
    if not version.newer:
        return code
    land = 'server.registryAccess().lookupOrThrow(Registries.DENSITY_FUNCTION).getValue(id("fullmod:land"))'
    if version.newest:
        code = re.sub(r"state\.router\(\)\.initialDensityWithoutJaggedness\(\)\.compute\(\s*new DensityFunction\.SinglePointContext\((.+)\)\);",
                      lambda m: f"state.sampleBlockValueUncached({land}, {m[1]});", code)
        code = code.replace("Math.abs(density - v[3]) < 1e-6", "Math.abs(density - v[3]) < 1e-4")  # they are smaller numbers now
    else:
        # A place in the settings that this dimension doesn't use. build_exports.py puts the land there
        code = code.replace("initialDensityWithoutJaggedness()", "veinGap()")
    for since, reworded in _REWORDED.items():
        if version.at_least(since):
            for old, new in reworded.items():
                code = re.sub(old, new, code)
    return newer_java(code, version)
