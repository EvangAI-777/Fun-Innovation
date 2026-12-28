package mcstudio.model

import mcstudio.desktop.Json
import java.nio.file.Path
import kotlin.io.path.createParentDirectories
import kotlin.io.path.readText
import kotlin.io.path.writeText

/** A whole mod. It never changes: a change makes a new one, with `copy`. */
data class ModProject(
    val modId: String,
    val name: String,
    val version: String,
    val description: String,
    val authors: List<String>,
    val mcVersion: String,
    val license: String,
    val creativeTabLabel: String?,  // none = the mod's name
    val blocks: List<Block>,
    val items: List<Item>,
    val entities: List<EntityType>,
    val biomes: List<Biome>,
    val recipes: List<Recipe>,
    val recipeTypes: List<CustomRecipeType>,
    val lootTables: List<LootTable>,
    val advancements: List<Advancement>,
    val eventHandlers: List<EventHandler>,
    val sounds: List<Sound>,
    val particles: List<Particle>,
    val potions: List<Potion>,
    val commands: List<Command>,
    val attachments: List<Attachment>,
    val packets: List<Packet>,
    val screens: List<Screen>,
    val textures: List<Texture>,  // hand-drawn ones. Everything else gets a placeholder
    val blockLooks: List<BlockLook>,  // other looks for blocks, Minecraft's too
    val shaders: List<Shader>,
    val colorFilter: ColorFilter?,  // the colors of the whole world. none = as they are
    val config: ModConfig?,
    val structurePieces: List<StructurePiece>,
    val structurePools: List<StructurePool>,
    val processorLists: List<ProcessorList>,
    val structures: List<Structure>,
    val terrain: Terrain?,  // the land of the mod's own dimension. none = like the Overworld
) {
    init {
        require(Regex("[a-z][a-z0-9_]{1,63}").matches(modId)) {
            "Invalid mod ID: ${quoted(modId)}. Must be lowercase, start with a letter, contain only a-z, 0-9, underscore, and be 2-64 characters."
        }
        once("block ID", blocks) { it.blockId }
        once("item ID", items) { it.itemId }
        once("entity ID", entities) { it.entityId }
        once("biome ID", biomes) { it.biomeId }
        once("recipe type ID", recipeTypes) { it.typeId }
        once("recipe ID", recipes) { it.recipeId }
        once("advancement ID", advancements) { it.advancementId }
        once("sound ID", sounds) { it.soundId }
        once("particle ID", particles) { it.particleId }
        once("potion ID", potions) { it.potionId }
        once("command", commands) { it.name }
        once("attachment ID", attachments) { it.attachmentId }
        once("packet ID", packets) { it.packetId }
        once("screen ID", screens) { it.screenId }
        once("texture ID", textures) { it.textureId }
        once("block look", blockLooks, { full(it.blockId) }) { it.blockId }
        once("shader", shaders, { it.place }) { it.shaderId }
        once("structure piece ID", structurePieces) { it.pieceId }
        once("structure pool ID", structurePools) { it.poolId }
        once("processor list ID", processorLists) { it.listId }
        once("structure ID", structures) { it.structureId }
    }

    /** Refuses two things with the same name, or with names that mean the same. */
    private fun <T> once(what: String, things: List<T>, meaning: ((T) -> Any)? = null, name: (T) -> String) {
        val seen = mutableSetOf<Any>()
        things.find { !seen.add((meaning ?: name)(it)) }?.let { throw IllegalArgumentException("Duplicate $what: ${quoted(name(it))}") }
    }

    /** An ID with this mod's own name in front, unless it has one. */
    fun full(id: String) = if (':' in id) id else "$modId:$id"

    fun data(): Thing = mapOf(
        "mod_id" to modId, "name" to name, "version" to version, "description" to description, "authors" to authors, "mc_version" to mcVersion,
        "license" to license, "creative_tab_label" to creativeTabLabel,
        "blocks" to blocks.map { it.data() },
        "items" to items.map { it.data() },
        "entities" to entities.map { it.data() },
        "biomes" to biomes.map { it.data() },
        "recipes" to recipes.map { it.data() },
        "recipe_types" to recipeTypes.map { it.data() },
        "loot_tables" to lootTables.map { it.data() },
        "advancements" to advancements.map { it.data() },
        "event_handlers" to eventHandlers.map { it.data() },
        "sounds" to sounds.map { it.data() },
        "particles" to particles.map { it.data() },
        "potions" to potions.map { it.data() },
        "commands" to commands.map { it.data() },
        "attachments" to attachments.map { it.data() },
        "packets" to packets.map { it.data() },
        "screens" to screens.map { it.data() },
        "textures" to textures.map { it.data() },
        "block_looks" to blockLooks.map { it.data() },
        "shaders" to shaders.map { it.data() },
        "color_filter" to colorFilter?.data(),
        "config" to config?.data(),
        "structure_pieces" to structurePieces.map { it.data() },
        "structure_pools" to structurePools.map { it.data() },
        "processor_lists" to processorLists.map { it.data() },
        "structures" to structures.map { it.data() },
        "terrain" to terrain?.data(),
    )

    fun save(file: Path) = file.createParentDirectories().writeText(Json.write(data()))

    companion object {
        fun load(file: Path) = read(Json.read(file.readText()))

        fun read(data: Any?): ModProject {
            @Suppress("UNCHECKED_CAST")
            val mod = requireNotNull(data as? Thing) { "This isn't a mod project" }
            return Fields(mod, "the mod").run {
                ModProject(
                    text("mod_id"), text("name"), text("version", "1.0.0"), text("description", ""), texts("authors"),
                    text("mc_version", "1.21.4"), text("license", "All Rights Reserved"), textOrNull("creative_tab_label"),
                    things("blocks", Block::read), things("items", Item::read), things("entities", EntityType::read),
                    things("biomes", Biome::read), things("recipes", Recipe::read), things("recipe_types", CustomRecipeType::read),
                    things("loot_tables", LootTable::read), things("advancements", Advancement::read),
                    things("event_handlers", EventHandler::read), things("sounds", Sound::read), things("particles", Particle::read),
                    things("potions", Potion::read), things("commands", Command::read), things("attachments", Attachment::read),
                    things("packets", Packet::read), things("screens", Screen::read), things("textures", Texture::read),
                    things("block_looks", BlockLook::read), things("shaders", Shader::read), filled("color_filter", ColorFilter::read),
                    filled("config", ModConfig::read), things("structure_pieces", StructurePiece::read),
                    things("structure_pools", StructurePool::read), things("processor_lists", ProcessorList::read),
                    things("structures", Structure::read), filled("terrain", Terrain::read),
                )
            }
        }
    }
}
