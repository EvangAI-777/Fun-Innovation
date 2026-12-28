package mcstudio.codegen

import mcstudio.model.*

// The full names of a mod's own things. Any other ID stays as it is.

fun fullItemId(project: ModProject, itemId: String): String {
    if (itemId.startsWith("#")) {
        val ownTag = "${project.modId}:${itemId.drop(1)}"
        return if (project.items.any { ownTag in it.tags }) "#$ownTag" else itemId
    }
    val own = project.items.any { it.itemId == itemId } || project.blocks.any { it.hasBlockItem && it.blockId == itemId } ||
        project.entities.any { isMob(it) && "${it.entityId}_spawn_egg" == itemId }
    return if (own) "${project.modId}:$itemId" else itemId
}

/** One of the mod's potions, or else one of Minecraft's. */
fun fullPotionId(project: ModProject, potionId: String): String {
    if (":" in potionId) return potionId
    return "${if (project.potions.any { it.potionId == potionId }) project.modId else "minecraft"}:$potionId"
}

fun fullBlockId(project: ModProject, blockId: String): String {
    if (blockId.startsWith("#")) {
        val ownTag = "${project.modId}:${blockId.drop(1)}"
        return if (project.blocks.any { ownTag in it.tags }) "#$ownTag" else blockId
    }
    return if (project.blocks.any { it.blockId == blockId }) "${project.modId}:$blockId" else blockId
}

fun fullEntityId(project: ModProject, entityId: String): String =
    if (project.entities.any { it.entityId == entityId }) "${project.modId}:$entityId" else entityId

fun fullSoundId(project: ModProject, soundId: String): String =
    if (project.sounds.any { it.soundId == soundId }) "${project.modId}:$soundId" else soundId
