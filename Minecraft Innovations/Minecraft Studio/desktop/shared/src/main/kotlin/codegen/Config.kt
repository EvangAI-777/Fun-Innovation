package mcstudio.codegen

import mcstudio.desktop.Json
import mcstudio.model.*

// Config codegen -- loader-specific configuration class generation.

/** The class with the settings, and the file it keeps them in. The loader is forge, neoforge, fabric, quilt or architectury. */
fun generateConfigClass(config: ModConfig, pkg: String, clsName: String, modId: String, loader: String): String {
    return when (loader) {
        "forge", "neoforge" -> generateSpecConfig(config, pkg, clsName, loader)
        "fabric", "quilt" ->
            generateJsonConfig(config, pkg, clsName, modId, "net.fabricmc.loader.api.FabricLoader", "getInstance().getConfigDir()")
        "architectury" -> generateJsonConfig(config, pkg, clsName, modId, "dev.architectury.platform.Platform", "getConfigFolder()")
        else -> throw IllegalArgumentException("Unsupported loader for config: ${quoted(loader)}")
    }
}

/** Generate a default JSON config file for Fabric, Quilt and Architectury mods. */
fun generateConfigJson(config: ModConfig): String {
    val data = config.sections.associate { section -> section.name to section.entries.associate { it.key to it.default } }
    return Json.write(data) + "\n"
}

private fun javaType(valueType: String): String =
    mapOf("bool" to "boolean", "int" to "int", "float" to "double", "string" to "String").getValue(valueType)

private fun javaDefault(entry: ConfigEntry): String = when (entry.valueType) {
    "bool" -> entry.default.given.toString()
    "string" -> toJavaString(plain(entry.default))
    else -> plain(entry.default)
}

// Names the generated class uses itself, and the one Java keeps for itself
val RESERVED_CONSTANTS = setOf("SPEC", "CONFIG_PATH", "_")

/** Java constant for each (section, key). A key that is reserved or used in two sections gets its section as a prefix. */
private fun constants(config: ModConfig): Map<Pair<String, String>, String> {
    val keys = config.sections.flatMap { s -> s.entries.map { it.key } }
    fun constant(text: String): String {
        val name = Regex("[^\\p{L}\\p{N}_]+").replace(text, "_").uppercase()
        return if (name.firstOrNull()?.isDigit() == true) "_$name" else name
    }
    return config.sections.flatMap { s -> s.entries.map { s.name to it.key } }.associateWith { (section, key) ->
        constant(if (keys.count { it == key } > 1 || constant(key) in RESERVED_CONSTANTS) "${section}_$key" else key)
    }
}

/** Java's smallest and largest number of a type. */
private fun every(valueType: String) =
    if (valueType == "int") "Integer.MIN_VALUE" to "Integer.MAX_VALUE" else "-Double.MAX_VALUE" to "Double.MAX_VALUE"

/** Java min and max for a number, or null when it has neither. */
private fun limits(entry: ConfigEntry): Pair<String, String>? {
    if (entry.valueType !in listOf("int", "float") || entry.minValue == null && entry.maxValue == null) return null
    val (low, high) = every(entry.valueType)
    return (entry.minValue?.shown ?: low) to (entry.maxValue?.shown ?: high)
}

/** Generate a config spec class: ForgeConfigSpec on Forge, ModConfigSpec on NeoForge. */
private fun generateSpecConfig(config: ModConfig, pkg: String, clsName: String, loader: String): String {
    val (spec, specImport) = if (loader == "forge") {
        "ForgeConfigSpec" to "net.minecraftforge.common.ForgeConfigSpec"
    } else {
        "ModConfigSpec" to "net.neoforged.neoforge.common.ModConfigSpec"
    }
    val names = constants(config)
    val w = JavaWriter(pkg)
    w.addImport(specImport)
    w.line()
    w.block("public class ${clsName}Config") {
        w.field("public static final", spec, "SPEC")
        w.line()
        for (section in config.sections) {
            for (entry in section.entries) {
                w.field("public static final", "$spec.${specValueType(entry.valueType)}", names.getValue(section.name to entry.key))
            }
        }
        w.line()
        w.block("static") {
            w.line("$spec.Builder builder = new $spec.Builder();")
            for (section in config.sections) {
                if (section.comment.isNotEmpty()) w.line("builder.comment(${toJavaString(section.comment)});")
                w.line("builder.push(${toJavaString(section.name)});")
                for (entry in section.entries) {
                    if (entry.comment.isNotEmpty()) w.line("builder.comment(${toJavaString(entry.comment)});")
                    var args = listOf(toJavaString(entry.key), javaDefault(entry))
                    var method = "define"
                    if (entry.valueType in listOf("int", "float")) {
                        method = "defineInRange"
                        args += (limits(entry) ?: every(entry.valueType)).toList()
                    }
                    w.line("${names.getValue(section.name to entry.key)} = builder.$method(${args.joinToString()});")
                }
                w.line("builder.pop();")
            }
            w.line("SPEC = builder.build();")
        }
    }
    return w.build()
}

private fun specValueType(valueType: String): String = mapOf(
    "bool" to "BooleanValue", "int" to "IntValue", "float" to "DoubleValue", "string" to "ConfigValue<String>",
).getValue(valueType)

/** Generate a config class that uses a JSON file in `owner.folder`. Gson ships with Minecraft, so it adds no dependency. */
private fun generateJsonConfig(config: ModConfig, pkg: String, clsName: String, modId: String, owner: String, folder: String): String {
    val names = constants(config)
    val w = JavaWriter(pkg)
    w.addImport(
        "java.io.IOException", "java.io.Reader", "java.nio.file.Files", "java.nio.file.Path", "com.google.gson.GsonBuilder",
        "com.google.gson.JsonObject", "com.google.gson.JsonParser", owner,
    )
    w.line()
    w.block("public class ${clsName}Config") {
        for (section in config.sections) {
            if (section.comment.isNotEmpty()) w.comment(section.comment.replace("\n", " "))
            for (entry in section.entries) {
                if (entry.comment.isNotEmpty()) w.comment(entry.comment.replace("\n", " "))
                w.field("public static", javaType(entry.valueType), names.getValue(section.name to entry.key), javaDefault(entry))
            }
        }
        w.line()
        w.field("private static final", "Path", "CONFIG_PATH", "${owner.substringAfterLast('.')}.$folder.resolve(\"$modId.json\")")
        w.line()
        w.comment("Reads the file, or writes one with the defaults if there is none yet")
        w.block("public static void load()") {
            w.block("if (!Files.exists(CONFIG_PATH))") {
                w.line("save();")
                w.line("return;")
            }
            w.block("try (Reader reader = Files.newBufferedReader(CONFIG_PATH))") {
                w.line("JsonObject root = JsonParser.parseReader(reader).getAsJsonObject();")
                w.line("JsonObject section;")
                for (section in config.sections) {
                    val name = toJavaString(section.name)
                    w.line("section = root.has($name) ? root.getAsJsonObject($name) : new JsonObject();")
                    for (entry in section.entries) {
                        val key = toJavaString(entry.key)
                        val getter = mapOf("bool" to "Boolean", "int" to "Int", "float" to "Double", "string" to "String").getValue(entry.valueType)
                        var value = "section.get($key).getAs$getter()"
                        val limits = limits(entry)
                        if (limits != null) {
                            value = "Math.max(${limits.first}, Math.min(${limits.second}, $value))"
                        }
                        w.line("if (section.has($key)) ${names.getValue(section.name to entry.key)} = $value;")
                    }
                }
                w.otherwise("catch (IOException | RuntimeException e)")
                w.line("$clsName.LOGGER.error(\"Could not read config, keeping the defaults for the rest\", e);")
            }
        }
        w.line()
        w.block("public static void save()") {
            w.line("JsonObject root = new JsonObject();")
            w.line("JsonObject section;")
            for (section in config.sections) {
                w.line("section = new JsonObject();")
                for (entry in section.entries) {
                    w.line("section.addProperty(${toJavaString(entry.key)}, ${names.getValue(section.name to entry.key)});")
                }
                w.line("root.add(${toJavaString(section.name)}, section);")
            }
            w.block("try") {
                w.line("Files.createDirectories(CONFIG_PATH.getParent());")
                w.line("Files.writeString(CONFIG_PATH, new GsonBuilder().setPrettyPrinting().create().toJson(root));")
                w.otherwise("catch (IOException e)")
                w.line("$clsName.LOGGER.error(\"Could not save config\", e);")
            }
        }
    }
    return w.build()
}

