package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

// What every export has: the mod's data, its models, textures, sounds and names.

/** The tool that mines a material, for blocks that need the right tool but name none in their tags. */
private val MINING_TOOLS = mapOf(
    BlockMaterial.WOOD to "axe", BlockMaterial.DIRT to "shovel", BlockMaterial.SAND to "shovel", BlockMaterial.LEAVES to "hoe",
    BlockMaterial.PLANT to "hoe", BlockMaterial.SCULK to "hoe",
)
private val VANILLA_MINING_TAGS = listOf("axe", "hoe", "pickaxe", "shovel").map { "mineable/$it" }

/** The full name of a side's texture. A short one is a picture of this mod, in its block folder. */
fun sideTexture(project: ModProject, name: String): String = if (":" in name) name else "${project.modId}:block/$name"

/** A full block. `main` is for the sides that name nothing. */
fun cubeModel(project: ModProject, sides: Map<String, String>, main: String?): Thing {
    val rest = sides["all"] ?: main.orEmpty()
    val named = SIDES.map { it to sides[it].orEmpty().ifEmpty { rest } }.filter { it.second.isNotEmpty() }.associate { (side, name) -> side to sideTexture(project, name) }
    if (named.size == SIDES.size && named.values.toSet().size == 1) {
        return mapOf("parent" to "minecraft:block/cube_all", "textures" to mapOf("all" to named["up"]))
    }
    // The particle is what flies around when the block breaks
    val particle = if (rest.isNotEmpty() && SIDES.any { it !in sides }) sideTexture(project, rest) else named["north"] ?: "minecraft:missingno"
    return mapOf("parent" to "minecraft:block/cube", "textures" to mapOf("particle" to particle) + named)
}

/** The full name of a model. `ruby_ore` is this mod's block/ruby_ore. */
fun modelId(project: ModProject, model: String): String =
    if (":" in model) model else "${project.modId}:${if (model.startsWith("block/")) model else "block/$model"}"

/** Whether the mod has a file in place of one of Minecraft's: a look, a shader or the colors of the world. */
val ModProject.changesMinecraft get() =
    colorFilter != null || shaders.any { it.place.first == "minecraft" } || blockLooks.any { it.blockId.startsWith("minecraft:") }

fun subtitleKey(project: ModProject, sound: Sound): String = "subtitles.${project.modId}.${sound.soundId.replace('/', '.')}"

/** Writes one mod for one place where it can go: a loader, a data pack or a resource pack. */
abstract class Exporter(val project: ModProject, val files: Files) {
    internal val mc = McVersion(project.mcVersion)
    protected val modId = project.modId
    protected val loot = LootJson(project, mc)

    abstract val loader: String

    /** Whether the export has the mod's Java, and not only its files. */
    open val hasCode = false

    /** The export's own folder. */
    open val root get() = "$modId-$loader"

    abstract fun write()

    /** What the game shows for everything in English. */
    private fun language(): Thing {
        val lang = linkedMapOf<String, String>()
        fun add(kind: String, id: String, suffix: String = "") {
            // Minecraft looks names up with dots where the ID has slashes
            lang["$kind.$modId.${id.replace('/', '.')}${suffix.lowercase().replace(' ', '_')}"] = titled(id) + suffix
        }
        for (block in project.blocks) add("block", block.blockId)
        for (item in project.items) add("item", item.itemId)
        for (entity in project.entities) {
            add("entity", entity.entityId)
            if (isMob(entity)) add("item", entity.entityId, " Spawn Egg")
        }
        for (advancement in project.advancements) {
            lang["advancement.$modId.${advancement.advancementId}.title"] = advancement.display.title
            lang["advancement.$modId.${advancement.advancementId}.description"] = advancement.display.description
        }
        for (sound in project.sounds) if (!sound.subtitle.isNullOrEmpty()) lang[subtitleKey(project, sound)] = sound.subtitle
        for (screen in project.screens) lang[titleKey(modId, screen)] = screen.title
        for (potion in project.potions) {
            for ((item, name) in listOf(
                "potion" to "Potion of", "splash_potion" to "Splash Potion of", "lingering_potion" to "Lingering Potion of", "tipped_arrow" to "Arrow of",
            )) lang["item.minecraft.$item.effect.${potionName(project, potion)}"] = "$name ${potion.displayName}"
        }
        if (lang.isNotEmpty()) lang["itemGroup.$modId"] = project.creativeTabLabel.orEmpty().ifEmpty { project.name }
        return lang
    }

    /** Every tag file with what is in it. */
    private fun tags(): Map<String, Set<String>> {
        val tags = linkedMapOf<String, MutableSet<String>>()
        fun add(kind: String, tag: String, id: String) {
            val (namespace, path) = idParts(tag)
            tags.getOrPut("${namespace.ifEmpty { "minecraft" }}/tags/${mc.dataDir(kind)}/$path", ::linkedSetOf) += "$modId:$id"
        }
        for (block in project.blocks) {
            for (tag in block.tags) add("blocks", tag, block.blockId)
            if (block.requiresTool && block.tags.none { it.removePrefix("minecraft:") in VANILLA_MINING_TAGS }) {
                add("blocks", "mineable/${MINING_TOOLS[block.material] ?: "pickaxe"}", block.blockId)
            }
            if (project.terrain != null && fullBlockId(project, project.terrain.block) == "$modId:${block.blockId}") {
                add("blocks", "stone_ore_replaceables", block.blockId)  // or the ground would have no ores
            }
        }
        for (item in project.items) {
            for (tag in item.tags) add("items", tag, item.itemId)
            if (item.isTool) add("items", toolTag(item), item.itemId)
            if (item.food?.isMeat == true && mc.atLeast("1.20.5")) add("items", "meat", item.itemId)
        }
        return tags
    }

    /** Recipes, loot tables, advancements, tags, structures and worlds under `data/`. */
    protected fun writeData(folder: String) {
        val mod = "$folder/$modId"
        val (structures, pieces) = structureFiles(project, mc)
        structures.forEach { (path, data) -> files.json("$mod/$path", data) }
        pieces.forEach { (path, content) -> files.bytes("$mod/$path", content) }
        for (recipe in project.recipes) {
            if (recipe is BrewingRecipe) {
                writeBrewingFiles("$mod/${mc.dataDir("recipes")}/brewing", recipe)
                continue
            }
            if (recipe is CustomRecipe && !hasCode) continue  // Only the mod knows this type
            files.json("$mod/${mc.dataDir("recipes")}/${recipe.recipeId}.json", recipeJson(recipe))
        }
        val tables = "$mod/${mc.dataDir("loot_tables")}"
        for (table in loot.tables) {
            files.json("$tables/${table.tableId}.json", lootTable(loot.table(table), mc))
            for (entry in table.pools.flatMap { it.entries }.filter { it.entryType == LootEntryType.TAG }) {
                val tag = fullName(entry.itemId, modId)
                val any = mapOf("type" to "minecraft:tag", "name" to tag, "expand" to true)
                files.json("$tables/${tagTable(tag, loot.taken)}.json", lootTable(onlyPool("generic", any), mc))
            }
        }
        for (entity in project.entities) {
            // Minecraft looks for a mob's drops under its own ID, so that is where the chosen table is linked from
            val own = "entities/${entity.entityId}"
            val chosen = entity.lootTableId.orEmpty()
            if (chosen.isNotEmpty() && chosen.removePrefix("$modId:") != own) files.json("$tables/$own.json", onlyPool("entity", loot.link(project.full(chosen))))
        }
        for (advancement in project.advancements) {
            files.json("$mod/${mc.dataDir("advancements")}/${advancement.advancementId}.json", advancementJson(advancement))
        }
        for ((path, values) in tags()) files.json("$folder/$path.json", mapOf("replace" to false, "values" to values.toList()))
        for ((path, data) in generateWorldgenFiles(project, mc)) files.json("$mod/$path", data)
    }

    /** One recipe for each kind of bottle, the way Minecraft has them from 26.4 on. Before that it had no file for these, so mods add them in Java. */
    private fun writeBrewingFiles(folder: String, recipe: BrewingRecipe) {
        val (base, result) = fullPotionId(project, recipe.base) to fullPotionId(project, recipe.result)
        val own = project.potions.map { "$modId:${it.potionId}" }
        if (!mc.newest || !hasCode && (base in own || result in own)) return
        for (bottle in listOf("potion", "splash_potion", "lingering_potion")) {
            files.json("$folder/${bottle}_${recipe.recipeId}.json", mapOf(
                "type" to "minecraft:brewing",
                "input" to mapOf("item" to "minecraft:$bottle", "potion_contents" to mapOf("potions" to base)),
                "reagent" to mapOf("item" to fullItemId(project, recipe.ingredient)),
                "output" to mapOf("id" to "minecraft:$bottle", "components" to mapOf("minecraft:potion_contents" to mapOf("potion" to result))),
            ))
        }
    }

    private fun onlyPool(type: String, entry: Thing) =
        mapOf("type" to "minecraft:$type", "pools" to listOf(mapOf("rolls" to 1, "entries" to listOf(entry))))

    private fun advancementJson(advancement: Advancement): Thing {
        val (id, display) = advancement.advancementId to advancement.display
        val parent = advancement.parent.orEmpty()
        val shown = mapOf(
            "icon" to mc.item(fullItemId(project, display.icon)), "title" to mapOf("translate" to "advancement.$modId.$id.title"),
            "description" to mapOf("translate" to "advancement.$modId.$id.description"), "frame" to display.frame.id,
            "show_toast" to display.showToast, "announce_to_chat" to display.announceToChat, "hidden" to display.hidden,
        )
        // The tab's backdrop, which only a root advancement has
        val backdrop = (if (mc.atLeast("1.21.5")) "minecraft:gui/advancements/backgrounds/stone" else "minecraft:textures/gui/advancements/backgrounds/stone.png")
            .takeIf { parent.isEmpty() }
        val criteria = advancement.criteria.associate { it.name to mapOf("trigger" to it.trigger).with("conditions", it.conditions) }
        return emptyMap<String, Any?>().with("parent", if (parent.isEmpty()) null else project.full(parent)) + mapOf(
            "display" to shown.with("background", backdrop),
            // Minecraft rejects an advancement without criteria. This one can only be granted by command
            "criteria" to criteria.ifEmpty { mapOf("granted" to mapOf("trigger" to "minecraft:impossible")) },
        ) + listOfNotNull(advancement.requirements?.let { "requirements" to it })
    }

    protected open fun recipeJson(recipe: Recipe): Thing {
        val components = mc.atLeast("1.20.5")
        fun ingredient(id: String) = mc.ingredient(fullItemId(project, id))
        fun result(count: Int? = null) = mc.item(fullItemId(project, recipe.result)).with("count", count)
            .with("components", if (components && recipe.resultNbt.isNotEmpty()) mapOf("minecraft:custom_data" to recipe.resultNbt) else null)
        return when (recipe) {
            is ShapedRecipe -> mapOf(
                "type" to "minecraft:crafting_shaped", "pattern" to recipe.pattern, "key" to recipe.key.mapValues { ingredient(it.value) },
                "result" to result(recipe.count),
            )
            is ShapelessRecipe -> mapOf(
                "type" to "minecraft:crafting_shapeless", "ingredients" to recipe.ingredients.map(::ingredient), "result" to result(recipe.count),
            )
            is CookingRecipe -> mapOf(
                "type" to "minecraft:${recipe.type}", "ingredient" to ingredient(recipe.ingredient),
                "result" to if (components) result() else fullItemId(project, recipe.result),
                "experience" to recipe.experience, "cookingtime" to recipe.cookingTime,
            )
            is StonecuttingRecipe -> mapOf("type" to "minecraft:stonecutting", "ingredient" to ingredient(recipe.ingredient)) +
                if (components) mapOf("result" to result(recipe.count)) else mapOf("result" to fullItemId(project, recipe.result), "count" to recipe.count)
            is SmithingRecipe -> mapOf(
                "type" to "minecraft:smithing_transform", "template" to ingredient(recipe.template), "base" to ingredient(recipe.base),
                "addition" to ingredient(recipe.addition), "result" to result(),
            )
            is CustomRecipe -> mapOf(
                "type" to "$modId:${recipe.typeId}", "ingredients" to recipe.ingredients.map(::ingredient), "result" to result(recipe.count),
            ) + recipe.values
            is BrewingRecipe -> error("Brewing recipes have files of their own")
        }
    }

    /** Block states, models, item definitions, textures, sounds and names, in the folder `assets`. */
    protected fun writeAssets(folder: String) {
        val mod = "$folder/$modId"
        fun itemDefinition(id: String, model: Thing) {
            // From 1.21.4 on, an item without one of these shows as the missing model
            if (mc.atLeast("1.21.4")) files.json("$mod/items/$id.json", mapOf("model" to mapOf("type" to "minecraft:model") + model))
        }
        for (block in project.blocks) {
            val id = block.blockId
            val model = "$modId:block/$id"
            files.json("$mod/blockstates/$id.json", mapOf("variants" to mapOf("" to mapOf("model" to model))))
            files.json("$mod/models/block/$id.json", blockModel(block, block.sides))
            if (block.hasBlockItem) {
                files.json("$mod/models/item/$id.json", mapOf("parent" to model))
                itemDefinition(id, mapOf("model" to model))
            }
        }
        for (item in project.items) {
            val model = "$modId:item/${item.itemId}"
            val parent = if (item.isTool) "minecraft:item/handheld" else "minecraft:item/generated"
            files.json("$mod/models/item/${item.itemId}.json", mapOf("parent" to parent, "textures" to mapOf("layer0" to model)))
            itemDefinition(item.itemId, mapOf("model" to model))
        }
        for (entity in project.entities.filter(::isMob)) {
            val egg = "${entity.entityId}_spawn_egg"
            if (mc.atLeast("1.21.5")) {  // the blank egg is gone, so this one has a picture of its own
                val picture = "$modId:item/$egg"
                files.json("$mod/models/item/$egg.json", mapOf("parent" to "minecraft:item/generated", "textures" to mapOf("layer0" to picture)))
                itemDefinition(egg, mapOf("model" to picture))
                continue
            }
            val template = "minecraft:item/template_spawn_egg"
            files.json("$mod/models/item/$egg.json", mapOf("parent" to template))
            itemDefinition(egg, mapOf("model" to template, "tints" to SPAWN_EGG_COLORS.map { mapOf("type" to "minecraft:constant", "value" to it) }))
        }
        for (look in project.blockLooks) writeLook(folder, look)
        project.colorFilter?.let { look -> filterShaders(look, mc).forEach { (path, code) -> files.text("$folder/minecraft/shaders/$path", code) } }
        for (shader in project.shaders) files.text("$folder/${shader.place.first}/shaders/${shader.place.second}", shader.code)
        for ((id, picture) in textures(project)) files.bytes("$mod/textures/$id.png", png(picture.width, picture.height, picture.pixels))
        writeSounds(mod)
        for (particle in project.particles) {
            files.json("$mod/particles/${particle.particleId}.json", mapOf("textures" to listOf("$modId:${particle.particleId}")))
        }
        language().let { if (it.isNotEmpty()) files.json("$mod/lang/en_us.json", it) }
    }

    /** sounds.json, and a short beep for every sound file the mod names. */
    private fun writeSounds(mod: String) {
        if (project.sounds.isEmpty()) return
        files.json("$mod/sounds.json", project.sounds.associate { sound ->
            val played = sound.played.map { variant ->
                val (namespace, path) = idParts(variant.sound)
                if (!variant.isEvent && namespace in listOf("", modId)) files.bytes("$mod/sounds/$path.ogg", BEEP)
                val name = if (variant.isEvent) fullSoundId(project, variant.sound) else "${namespace.ifEmpty { modId }}:$path"
                mapOf("name" to name).with("type", if (variant.isEvent) "event" else null)
                    .with("volume", variant.volume.takeIf { it.d != 1.0 }).with("pitch", variant.pitch.takeIf { it.d != 1.0 })
                    .with("weight", variant.weight.takeIf { it != 1 }).with("stream", variant.stream.takeIf { it })
                    .with("attenuation_distance", variant.attenuationDistance.takeIf { it != 16 })
            }
            sound.soundId to mapOf("sounds" to played).with("subtitle", if (sound.subtitle.isNullOrEmpty()) null else subtitleKey(project, sound))
        })
    }

    /** The model of a full block. `block` is the mod's own, if it is one. */
    protected open fun blockModel(block: Block?, sides: Map<String, String>): Thing = cubeModel(project, sides, block?.blockId)

    /** The block state file in place of the block's usual one, and a model for every variant that brings none. */
    private fun writeLook(folder: String, look: BlockLook) {
        val (namespace, path) = idParts(project.full(look.blockId))
        val block = if (namespace == modId) project.blocks.find { it.blockId == path } else null
        fun modelOf(variant: LookVariant, number: Int): String {
            if (variant.model.isNotEmpty()) return modelId(project, variant.model)
            if (block != null && variant.sides.isEmpty()) return "$modId:block/$path"
            val name = "block/looks/${if (block != null) "" else "$namespace/"}${path}_$number"
            val sides = if (block != null && "all" !in variant.sides) block.sides + variant.sides else variant.sides
            files.json("$folder/$modId/models/$name.json", blockModel(block, sides))
            return "$modId:$name"
        }

        val states = look.variants.withIndex().groupBy(
            { (_, variant) -> parseLookState(variant.state).toSortedMap().entries.joinToString(",") },
        ) { (i, variant) ->
            mapOf("model" to modelOf(variant, i + 1)).with("x", variant.turnX.takeIf { it != 0 }).with("y", variant.turnY.takeIf { it != 0 })
                .with("uvlock", variant.uvlock.takeIf { it }).with("weight", variant.weight.takeIf { it != 1 })
        }
        if (states.isNotEmpty()) files.json("$folder/$namespace/blockstates/$path.json", mapOf("variants" to states.mapValues { it.value.singleOrNull() ?: it.value }))
    }

    private companion object {
        val BEEP: ByteArray by lazy { Exporter::class.java.getResourceAsStream("/placeholder.ogg")!!.use { it.readBytes() } }
    }
}
