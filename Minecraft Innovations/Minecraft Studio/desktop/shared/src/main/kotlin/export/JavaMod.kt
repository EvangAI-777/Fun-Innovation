package mcstudio.export

import mcstudio.codegen.*
import mcstudio.desktop.Json
import mcstudio.model.*

// What every Java mod export has in common: resources, entity classes and the Gradle files.

const val GRADLE_VERSION = "8.14.3"
const val NEWER_GRADLE_VERSION = "9.9.4"  // for Minecraft 1.21.11 and up

/** The versions of everything a loader needs, for each Minecraft version it is made for. */
typealias Pins = Map<String, Map<String, String>>

/** Single-quoted Groovy literal, which leaves `$` alone. */
fun groovyString(text: String): String = "'${text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")}'"

/** Base for the mod loaders. */
abstract class JavaModExporter(project: ModProject, files: Files, final override val loader: String, versions: Pins) : Exporter(project, files) {
    internal val pins = versions[project.mcVersion] ?: throw IllegalArgumentException(
        "The $loader exporter doesn't support Minecraft ${project.mcVersion}. Supported: ${versions.keys.joinToString()}",
    )
    final override val hasCode = true

    /** What turns a registry field into the registered thing. */
    internal open val get = ""

    /** Mods the export needs next to its loader, with their oldest version. */
    internal open val requires: Map<String, String> = emptyMap()

    internal val cls = project.javaClassName
    internal val pkg = project.javaPackage

    /** The mod's ID as the Java says it. */
    internal val namespace = "$cls.MOD_ID"

    /** The folder that has the src folder. */
    internal open val module get() = root
    internal val resources get() = "$module/src/main/resources"

    // What the Java data generation can make. The JSON files are there either way
    internal val dataRecipes = builderRecipes(project)
    internal val dataTables = builderTables(loot.tables, modId)
    internal val generatesData = dataRecipes.isNotEmpty() || dataTables.isNotEmpty()

    override fun write() {
        files.text("$root/build.gradle", buildGradle())
        files.text("$root/settings.gradle", settingsGradle())
        files.text("$root/gradle.properties", gradleProperties())
        files.text(
            "$root/gradle/wrapper/gradle-wrapper.properties",
            """
            distributionBase=GRADLE_USER_HOME
            distributionPath=wrapper/dists
            distributionUrl=https\://services.gradle.org/distributions/gradle-${if (mc.newer) NEWER_GRADLE_VERSION else GRADLE_VERSION}-bin.zip
            zipStoreBase=GRADLE_USER_HOME
            zipStorePath=wrapper/dists

            """.trimIndent(),
        )
        writeMetadata()
        writeModClass()
        writeDataGeneration()
        if (project.blocks.isNotEmpty()) writeBlocks()
        if (entityBlocks.isNotEmpty()) writeBlockEntities()
        if (project.items.isNotEmpty()) writeItems()
        if (project.sounds.isNotEmpty()) writeSoundRegistry()
        if (project.potions.isNotEmpty()) writePotionRegistry()
        writeBrewing()
        if (needsRecipeRegistry) writeRecipeRegistry()
        for (kind in project.recipeTypes) writeJava(kind.javaClassName, generateRecipeClass(kind, pkg, cls, mc, get))
        if (project.particles.isNotEmpty()) writeParticleRegistry()
        for (particle in project.particles) writeJava(particle.javaClassName, generateParticleClass(particle, pkg, mc), "client")
        if (project.entities.isNotEmpty()) writeEntities()
        if (hasClientClass) writeClientClass()
        if (tabEntries.isNotEmpty()) writeCreativeTab()
        if (project.eventHandlers.isNotEmpty()) {
            writeJava("${cls}Events", generateEventHandlerClass(project.eventHandlers, pkg, cls, loader, mc))
        }
        if (project.attachments.isNotEmpty()) {
            for (attachment in project.attachments) writeJava(attachment.javaClassName, generateDataClass(attachment, pkg, loader, mc))
            writeJava("${cls}Attachments", generateAttachmentsClass(project.attachments, pkg, cls, loader, mc))
        }
        for (screen in project.screens) {
            val block = blockOf(project, screen)
            writeJava(screen.menuClassName, generateMenuClass(screen, block, pkg, cls, get, mc))
            writeJava(screen.screenClassName, generateScreenClass(screen, block, pkg, cls, mc, project.packets), "client")
        }
        if (project.screens.isNotEmpty()) writeScreenRegistry()
        if (packets.isNotEmpty()) {
            for (packet in packets) writeJava(packet.javaClassName, generatePacketClass(packet, pkg, cls, loader, mc))
            writeJava("${cls}Network", generateNetworkClass(packets, pkg, cls, loader, mc))
            writeJava("${cls}ClientNetwork", generateClientNetworkClass(packets, pkg, cls, loader, mc), "client")
        }
        if (project.commands.isNotEmpty()) writeJava("${cls}Commands", generateCommandsClass(project.commands, pkg, cls, loader))
        if (project.config != null) {
            writeJava("${cls}Config", generateConfigClass(project.config, pkg, cls, modId, loader))
            files.json("$resources/${settingsPath(modId)}", settingsInfo(modId, project.name, loader, project.config))
            if (loader !in SPEC_LOADERS) files.text("$resources/$modId.config.json", generateConfigJson(project.config))
        }
        writeData("$resources/data")
        writeAssets("$resources/assets")
        writeBiomeChanges()
    }

    // --- What each loader does its own way ---

    internal abstract fun buildGradle(): String
    internal abstract fun settingsGradle(): String
    internal open fun gradleProperties(): String = "org.gradle.jvmargs=-Xmx3G\n"

    /** The file that tells the loader about the mod. */
    internal abstract fun writeMetadata()
    internal abstract fun writeModClass()
    internal abstract fun writeBlocks()
    internal abstract fun writeBlockEntityRegistry()
    internal abstract fun writeItems()
    internal abstract fun writeSoundRegistry()
    internal abstract fun writeParticleRegistry()
    internal abstract fun writePotionRegistry()
    internal abstract fun writeRecipeRegistry()
    internal abstract fun writeScreenRegistry()
    internal abstract fun writeEntityRegistry()
    internal abstract fun writeClientClass()
    internal abstract fun writeCreativeTab()

    /** Adds the project's features and mob spawns to existing biomes. */
    internal abstract fun writeBiomeChanges()

    // --- Data generation ---

    /** Java classes that make the recipes and loot tables again, for whoever goes on in Java. */
    private fun writeDataGeneration() {
        fun full(id: String) = fullItemId(project, id)
        if (dataRecipes.isNotEmpty()) {
            writeJava("${cls}RecipeProvider", generateRecipeProvider(project, dataRecipes, pkg, cls, mc, ::full), "datagen")
        }
        if (dataTables.isNotEmpty()) {
            val provider = generateLootTableProvider(project, dataTables, pkg, cls, mc, ::full) { tagTable(fullName(it, modId), loot.taken) }
            writeJava("${cls}LootTableProvider", provider, "datagen")
        }
        if (generatesData) writeDataEntry()
    }

    internal open fun writeDataEntry() = writeJava("${cls}DataGenerator", dataEntry(), "datagen")

    internal fun dataEntry(subPackage: String = "") = generateDataEntry(pkg, cls, loader, mc, dataRecipes.isNotEmpty(), dataTables.isNotEmpty(), subPackage)

    /** The Gradle task that puts the generated files where the mod has its data. */
    internal fun dataTask(run: String, into: String = "src/main/resources"): String = if (!generatesData) "" else """
// Makes the recipes and loot tables from the Java classes in the datagen package
tasks.register('generateData', Copy) {
    dependsOn '$run'
    from('build/datagen') {
        exclude '.cache/**'
    }
    into file('$into')
}
"""

    // --- Shared pieces ---

    internal val needsRecipeRegistry get() = project.recipeTypes.isNotEmpty() || nbtSerializers(project, mc).isNotEmpty()

    override fun recipeJson(recipe: Recipe): Thing {
        val data = super.recipeJson(recipe)
        return if (recipe.resultNbt.isNotEmpty() && !mc.modern) wrapWithNbt(project, recipe, data) else data
    }

    /** Whether the mod needs Java for its brewing. 26.4 has recipe files for it. */
    internal val brews get() = !mc.newest && project.recipes.any { it is BrewingRecipe }

    /** Every loader has its own way to add brewing recipes. */
    internal open fun writeBrewing(subPackage: String = "") {
        if (brews) writeJava("${cls}Brewing", generateBrewingClass(project, mc, inside(subPackage), "${cls}Brewing", loader), subPackage)
    }

    internal open val hasClientClass get() = project.entities.isNotEmpty() || project.screens.isNotEmpty() || project.particles.isNotEmpty()

    /** The mod's own packets, and the one its text fields send. */
    internal val packets = project.packets + listOfNotNull(textPacket(project))
    internal val clientPackets get() = split(packets).second

    /** The classes named after the mod that it starts with, in their order. */
    internal fun parts(vararg without: String): List<String> = listOf(
        "Blocks" to project.blocks.isNotEmpty(), "BlockEntities" to entityBlocks.isNotEmpty(), "Items" to project.items.isNotEmpty(),
        "Sounds" to project.sounds.isNotEmpty(), "Particles" to project.particles.isNotEmpty(), "Potions" to project.potions.isNotEmpty(),
        "Brewing" to brews, "Recipes" to needsRecipeRegistry, "Attachments" to project.attachments.isNotEmpty(), "Network" to packets.isNotEmpty(),
        "Screens" to project.screens.isNotEmpty(), "Entities" to project.entities.isNotEmpty(), "CreativeTab" to tabEntries.isNotEmpty(),
        "Events" to project.eventHandlers.isNotEmpty(), "Commands" to project.commands.isNotEmpty(),
    ).filter { (part, present) -> present && part !in without }.map { it.first }

    private fun inside(subPackage: String) = if (subPackage.isEmpty()) pkg else "$pkg.$subPackage"

    internal fun writeJava(name: String, code: String, subPackage: String = "") =
        files.text("$module/src/main/java/${inside(subPackage).replace('.', '/')}/$name.java", newerJava(code, mc))

    internal fun writer(vararg imports: String, more: Collection<String> = emptyList(), subPackage: String = "") =
        JavaWriter(inside(subPackage), *imports).addImports(more).also { it.line() }

    internal val transparentBlocks get() = project.blocks.filter { it.transparent }.map { it.javaConstant }
    internal val entityBlocks get() = project.blocks.filter { it.blockEntity != null }

    private fun writeBlockEntities() {
        for (block in entityBlocks) {
            val screen = screenOf(project, block)
            writeJava(block.javaClassName, generateBlockClass(block, pkg, cls, mc, get, loader, screen))
            writeJava(block.entityClassName, generateBlockEntityClass(block, pkg, cls, modId, mc, get, loader, screen))
        }
        writeBlockEntityRegistry()
    }

    private fun writeEntities() {
        for (entity in project.entities.map(::named)) {
            writeJava(entity.javaClassName, generateEntityClass(entity, pkg, mc))
            writeJava("${entity.javaClassName}Renderer", generateEntityRenderer(entity, pkg, cls, mc), "client")
        }
        writeEntityRegistry()
    }

    /** The mob with full IDs for everything it knows. */
    private fun named(entity: EntityType): EntityType {
        fun Thing.full(setting: String, full: (ModProject, String) -> String) = if (setting in this) this + (setting to full(project, plain(this[setting]))) else this
        fun sound(id: String?) = if (id.isNullOrEmpty()) id else fullSoundId(project, id)
        return entity.copy(
            goals = entity.goals.map { it.copy(params = it.params.full("item", ::fullItemId).full("target", ::fullEntityId)) },
            spawnRules = entity.spawnRules?.let { rules -> rules.copy(blocks = rules.blocks.map { fullBlockId(project, it) }) },
            ambientSound = sound(entity.ambientSound), hurtSound = sound(entity.hurtSound), deathSound = sound(entity.deathSound),
        )
    }

    internal val mobs get() = project.entities.filter(::isMob)

    /** The mobs that come by themselves, with how they do. */
    internal val spawningMobs get() = mobs.mapNotNull { mob -> mob.spawnRules?.let { mob to it } }

    /** Biomes and tags a mob spawns in, with the mod's own biomes given their full ID. */
    internal fun spawnBiomes(rules: SpawnRules): List<String> = rules.biomes.map { biome -> if (project.biomes.any { it.biomeId == biome }) "$modId:$biome" else biome }

    /** Registry fields shown in the mod's creative tab, items first so one of them is the icon. */
    internal val tabEntries: List<String>
        get() = project.items.map { "${cls}Items.${it.javaConstant}" } +
            project.blocks.filter { it.hasBlockItem }.map { "${cls}Blocks.${it.javaConstant}_ITEM" } +
            mobs.map { "${cls}Entities.${it.javaConstant}_SPAWN_EGG" }

    /** Forge and NeoForge describe a mod the same way, apart from how a dependency is marked required. */
    internal fun toml(required: String): String {
        fun text(value: String) = Json.write(value)  // JSON's texts are also TOML's
        fun needs(mod: String, versions: String, ordering: String = "NONE") = """
[[dependencies.$modId]]
modId="$mod"
$required
versionRange="$versions"
ordering="$ordering"
side="BOTH"
"""
        return """modLoader="javafml"
loaderVersion="${pins["loader_range"]}"
license=${text(project.license)}

[[mods]]
modId="$modId"
version=${text(project.version)}
displayName=${text(project.name)}
description=${text(project.description)}
authors=${text(project.authors.joinToString())}
""" + needs(loader, "[${pins[loader]},)") + needs("minecraft", "[${project.mcVersion}]") +
            requires.map { (mod, version) -> needs(mod, "[$version,)", "AFTER") }.joinToString("")
    }

    /** The mod's main class, with its name and its log on top. */
    internal fun modClass(w: JavaWriter, header: String, inside: () -> Unit) {
        w.addImport("com.mojang.logging.LogUtils", "org.slf4j.Logger")
        w.block(header) {
            w.field("public static final", "String", "MOD_ID", toJavaString(modId))
            w.field("public static final", "Logger", "LOGGER", "LogUtils.getLogger()")
            w.line()
            inside()
        }
    }

    internal val greeting get() = "LOGGER.info(${toJavaString("Initializing ${project.name}")});"
}
