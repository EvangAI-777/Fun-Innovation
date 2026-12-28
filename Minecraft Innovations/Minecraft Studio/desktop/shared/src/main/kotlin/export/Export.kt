package mcstudio.export

import mcstudio.model.*

/** Where a mod can go. A loader has the Minecraft versions it is made for, and a pack takes them all. */
class Target(val versions: Set<String>?, val exporter: (ModProject, Files) -> Exporter)

val TARGETS: Map<String, Target> = mapOf(
    "architectury" to Target(ARCHITECTURY.keys, ::ArchitecturyExporter),
    "datapack" to Target(null, ::DataPackExporter),
    "fabric" to Target(FABRIC.keys) { project, files -> FabricExporter(project, files) },
    "forge" to Target(FORGE.keys, ::ForgeExporter),
    "neoforge" to Target(NEOFORGE.keys, ::NeoForgeExporter),
    "quilt" to Target(QUILT.keys, ::QuiltExporter),
    "resourcepack" to Target(null, ::ResourcePackExporter),
)

/** The name in [TARGETS] for what somebody typed, such as `DATA_PACK`. */
fun targetName(typed: String): String {
    val name = typed.lowercase().trim().let { if (it == "data_pack") "datapack" else it }
    require(name in TARGETS) { "Unknown loader: ${quoted(name)}. Available: ${TARGETS.keys.sorted().joinToString()}" }
    return name
}

/** Everything that the mod is made of there. */
fun export(project: ModProject, target: String): Files {
    val name = targetName(target)
    checkPaths(project)
    return Files().also { TARGETS.getValue(name).exporter(project, it).write() }
}

/** Whether a file named after this ID could land outside its own folder. */
fun leavesFolder(id: String): Boolean = id.split(':', '/', '\\').any { it in listOf("", ".", "..") }

/** Refuses to write anywhere but the export's own folder, even for a project nobody validated. */
private fun checkPaths(project: ModProject) = with(project) {
    val ids = listOf(modId) + blocks.map { it.blockId } + items.map { it.itemId } + entities.map { it.entityId } + biomes.map { it.biomeId } +
        biomes.flatMap { it.features }.map { it.featureId } + recipes.map { it.recipeId } + lootTables.map { it.tableId } +
        advancements.map { it.advancementId } + attachments.map { it.attachmentId } + structurePieces.map { it.pieceId } +
        structurePools.map { it.poolId } + processorLists.map { it.listId } + structures.map { it.structureId } + packets.map { it.packetId } +
        particles.map { it.particleId } + potions.map { it.potionId } + screens.map { it.screenId } +
        screens.flatMap { it.ofType(WidgetType.IMAGE) }.map { it.texture } + blocks.flatMap { it.sides.values } + blockLooks.map { it.blockId } +
        shaders.map { it.shaderId } + blockLooks.flatMap { it.variants }.flatMap { it.sides.values } + sounds.map { it.soundId } +
        sounds.flatMap { it.played }.map { it.sound } + blocks.flatMap { it.tags } + items.flatMap { it.tags }
    ids.find(::leavesFolder)?.let { throw IllegalArgumentException("${quoted(it)} can't be used as an ID, because its file would land in the wrong folder") }
}
