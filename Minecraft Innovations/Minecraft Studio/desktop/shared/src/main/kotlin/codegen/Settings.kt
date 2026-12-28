package mcstudio.codegen

import mcstudio.model.*

// What an exported mod tells about its own settings, so that whoever runs a server can change them with the Studio.

// In META-INF, because Forge would take any other folder that two mods share for a clash
val FOLDER = "META-INF/mcstudio"
val SPEC_LOADERS = listOf("forge", "neoforge")  // they keep their settings in TOML files. All others use JSON

fun settingsPath(modId: String): String = "$FOLDER/$modId.settings.json"

/** The name of the mod's file in the config folder. */
fun configFile(modId: String, loader: String): String = if (loader in SPEC_LOADERS) "$modId-common.toml" else "$modId.json"

fun settingsInfo(modId: String, name: String, loader: String, config: ModConfig): Thing =
    mapOf("mod_id" to modId, "name" to name, "file" to configFile(modId, loader), "config" to config.data())

