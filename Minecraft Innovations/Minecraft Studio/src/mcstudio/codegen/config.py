"""Config codegen -- loader-specific configuration class generation."""

from __future__ import annotations

import json
import re

from mcstudio.model.config import ModConfig, ConfigSection, ConfigEntry
from mcstudio.codegen.java import JavaWriter, to_java_string, to_pascal_case


def generate_config_class(
    config: ModConfig,
    pkg: str,
    cls_name: str,
    mod_id: str,
    loader: str,
) -> str:
    """Generate a Java config class for the given loader.

    Args:
        config: The mod configuration.
        pkg: Java package name.
        cls_name: Base mod class name.
        mod_id: Mod identifier.
        loader: One of "forge", "neoforge", "fabric", "quilt", "architectury".

    Returns:
        Java source code string.
    """
    if loader in ("forge", "neoforge"):
        return _generate_spec_config(config, pkg, cls_name, loader)
    elif loader in ("fabric", "quilt"):
        return _generate_json_config(
            config, pkg, cls_name, mod_id, "net.fabricmc.loader.api.FabricLoader", "getInstance().getConfigDir()",
        )
    elif loader == "architectury":
        return _generate_json_config(
            config, pkg, cls_name, mod_id, "dev.architectury.platform.Platform", "getConfigFolder()",
        )
    else:
        raise ValueError(f"Unsupported loader for config: {loader!r}")


def generate_config_json(config: ModConfig) -> str:
    """Generate a default JSON config file for Fabric, Quilt and Architectury mods."""
    data: dict = {}
    for section in config.sections:
        section_data: dict = {}
        for entry in section.entries:
            section_data[entry.key] = entry.default
        data[section.name] = section_data
    return json.dumps(data, indent=2) + "\n"


def _java_type(value_type: str) -> str:
    return {"bool": "boolean", "int": "int", "float": "double", "string": "String"}[value_type]


def _java_default(entry: ConfigEntry) -> str:
    if entry.value_type == "bool":
        return "true" if entry.default else "false"
    elif entry.value_type == "string":
        return to_java_string(str(entry.default))
    elif entry.value_type == "float":
        return f"{entry.default}"
    else:
        return str(entry.default)


# Names the generated class uses itself, and the one Java keeps for itself
RESERVED_CONSTANTS = {"SPEC", "CONFIG_PATH", "_"}


def _constants(config: ModConfig) -> dict[tuple[str, str], str]:
    """Java constant for each (section, key). A key that is reserved or used in two sections gets its section as a prefix."""
    keys = [e.key for s in config.sections for e in s.entries]

    def constant(text: str) -> str:
        name = re.sub(r"\W+", "_", text).upper()
        return f"_{name}" if name[:1].isdigit() else name

    return {
        (s.name, e.key): constant(f"{s.name}_{e.key}" if keys.count(e.key) > 1 or constant(e.key) in RESERVED_CONSTANTS else e.key)
        for s in config.sections for e in s.entries
    }


def _limits(entry: ConfigEntry) -> tuple[str, str] | None:
    """Java min and max for a number, or None when it has neither."""
    if entry.value_type not in ("int", "float") or (entry.min_value is None and entry.max_value is None):
        return None
    low, high = ("Integer.MIN_VALUE", "Integer.MAX_VALUE") if entry.value_type == "int" else ("-Double.MAX_VALUE", "Double.MAX_VALUE")
    return (
        low if entry.min_value is None else str(entry.min_value),
        high if entry.max_value is None else str(entry.max_value),
    )


def _generate_spec_config(config: ModConfig, pkg: str, cls_name: str, loader: str) -> str:
    """Generate a config spec class: ForgeConfigSpec on Forge, ModConfigSpec on NeoForge."""
    spec, spec_import = {
        "forge": ("ForgeConfigSpec", "net.minecraftforge.common.ForgeConfigSpec"),
        "neoforge": ("ModConfigSpec", "net.neoforged.neoforge.common.ModConfigSpec"),
    }[loader]
    names = _constants(config)
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(spec_import)
    w.line()
    w.open_block(f"public class {cls_name}Config")

    w.field("public static final", spec, "SPEC")
    w.line()
    for section in config.sections:
        for entry in section.entries:
            w.field("public static final", f"{spec}.{_spec_value_type(entry.value_type)}", names[section.name, entry.key])

    w.line()
    w.open_block("static")
    w.line(f"{spec}.Builder builder = new {spec}.Builder();")
    for section in config.sections:
        if section.comment:
            w.line(f"builder.comment({to_java_string(section.comment)});")
        w.line(f"builder.push({to_java_string(section.name)});")
        for entry in section.entries:
            if entry.comment:
                w.line(f"builder.comment({to_java_string(entry.comment)});")
            args = [to_java_string(entry.key), _java_default(entry)]
            method = "define"
            if entry.value_type in ("int", "float"):
                method = "defineInRange"
                args += _limits(entry) or (
                    ("Integer.MIN_VALUE", "Integer.MAX_VALUE") if entry.value_type == "int"
                    else ("-Double.MAX_VALUE", "Double.MAX_VALUE")
                )
            w.line(f"{names[section.name, entry.key]} = builder.{method}({', '.join(args)});")
        w.line("builder.pop();")
    w.line("SPEC = builder.build();")
    w.close_block()

    w.close_block()
    return w.build()


def _spec_value_type(value_type: str) -> str:
    return {
        "bool": "BooleanValue",
        "int": "IntValue",
        "float": "DoubleValue",
        "string": "ConfigValue<String>",
    }[value_type]


def _generate_json_config(
    config: ModConfig, pkg: str, cls_name: str, mod_id: str, owner: str, folder: str,
) -> str:
    """Generate a config class that uses a JSON file in ``owner.folder``. Gson ships with Minecraft, so it adds no dependency."""
    names = _constants(config)
    w = JavaWriter()
    w.set_package(pkg)
    w.add_import(
        "java.io.IOException",
        "java.io.Reader",
        "java.nio.file.Files",
        "java.nio.file.Path",
        "com.google.gson.GsonBuilder",
        "com.google.gson.JsonObject",
        "com.google.gson.JsonParser",
        owner,
    )
    w.line()
    w.open_block(f"public class {cls_name}Config")

    for section in config.sections:
        if section.comment:
            w.comment(section.comment.replace("\n", " "))
        for entry in section.entries:
            if entry.comment:
                w.comment(entry.comment.replace("\n", " "))
            w.field("public static", _java_type(entry.value_type), names[section.name, entry.key], _java_default(entry))

    w.line()
    w.field("private static final", "Path", "CONFIG_PATH", f'{owner.rsplit(".", 1)[1]}.{folder}.resolve("{mod_id}.json")')

    w.line()
    w.comment("Reads the file, or writes one with the defaults if there is none yet")
    w.open_block("public static void load()")
    w.open_block("if (!Files.exists(CONFIG_PATH))")
    w.line("save();")
    w.line("return;")
    w.close_block()
    w.open_block("try (Reader reader = Files.newBufferedReader(CONFIG_PATH))")
    w.line("JsonObject root = JsonParser.parseReader(reader).getAsJsonObject();")
    w.line("JsonObject section;")
    for section in config.sections:
        name = to_java_string(section.name)
        w.line(f"section = root.has({name}) ? root.getAsJsonObject({name}) : new JsonObject();")
        for entry in section.entries:
            key = to_java_string(entry.key)
            getter = {"bool": "Boolean", "int": "Int", "float": "Double", "string": "String"}[entry.value_type]
            value = f"section.get({key}).getAs{getter}()"
            limits = _limits(entry)
            if limits:
                value = f"Math.max({limits[0]}, Math.min({limits[1]}, {value}))"
            w.line(f"if (section.has({key})) {names[section.name, entry.key]} = {value};")
    w._indent -= 1
    w.open_block("} catch (IOException | RuntimeException e)")
    w.line(f'{cls_name}.LOGGER.error("Could not read config, keeping the defaults for the rest", e);')
    w.close_block()
    w.close_block()

    w.line()
    w.open_block("public static void save()")
    w.line("JsonObject root = new JsonObject();")
    w.line("JsonObject section;")
    for section in config.sections:
        w.line("section = new JsonObject();")
        for entry in section.entries:
            w.line(f"section.addProperty({to_java_string(entry.key)}, {names[section.name, entry.key]});")
        w.line(f"root.add({to_java_string(section.name)}, section);")
    w.open_block("try")
    w.line("Files.createDirectories(CONFIG_PATH.getParent());")
    w.line("Files.writeString(CONFIG_PATH, new GsonBuilder().setPrettyPrinting().create().toJson(root));")
    w._indent -= 1
    w.open_block("} catch (IOException e)")
    w.line(f'{cls_name}.LOGGER.error("Could not save config", e);')
    w.close_block()
    w.close_block()

    w.close_block()
    return w.build()
