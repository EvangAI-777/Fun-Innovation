package mcstudio.export

import mcstudio.model.*

/** A vanilla Minecraft data pack, for worlds without a mod loader. */
class DataPackExporter(project: ModProject, files: Files) : Exporter(project, files) {
    override val loader = "datapack"

    override fun write() {
        val pack = mc.packFormats(mc.dataPackFormat) + ("description" to project.description.ifEmpty { "${project.name} data pack" })
        files.json("$root/pack.mcmeta", mapOf("pack" to pack))
        writeData("$root/data")
    }
}

/** The mod's looks and sounds as a resource pack. */
class ResourcePackExporter(project: ModProject, files: Files) : Exporter(project, files) {
    override val loader = "resourcepack"

    override fun write() {
        val pack = mc.packFormats(mc.resourcePackFormat) + ("description" to project.description.ifEmpty { "${project.name} resource pack" })
        files.json("$root/pack.mcmeta", mapOf("pack" to pack))
        writeAssets("$root/assets")
        if (project.sounds.isEmpty()) files.json("$root/assets/$modId/sounds.json", emptyMap<String, Any?>())
    }
}
