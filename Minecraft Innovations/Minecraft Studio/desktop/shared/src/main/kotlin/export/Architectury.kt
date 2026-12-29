package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

/*
 * Architectury exporter -- one project whose shared code builds into a mod for each loader.
 *
 * The `common` module has the content, written against the Architectury API. The `fabric`, `neoforge` and
 * `forge` modules start it, and have what Architectury has no working way to share: data attachments, brewing, what draws
 * the particles, and the features and mobs that go into biomes.
 */

internal val ARCHITECTURY: Pins = mapOf(
    "26.4.1" to mapOf("architectury" to "23.3.6"),
    "1.21.11" to mapOf("architectury" to "19.0.1"),
    "1.21.4" to mapOf("architectury" to "15.0.3"),
    "1.21.3" to mapOf("architectury" to "14.0.4"),
    // The last version that Architectury also has for Forge
    "1.20.4" to mapOf("architectury" to "11.1.17", "forge" to "yes"),
)

/** The versions of Loom, of Architectury's own plugin and of Shadow. */
private val TOOLS = Triple("1.10.455", "3.4.164", "8.3.6")
private val NEWER_TOOLS = Triple("1.17.495", "3.5.171", "9.6.1")  // for Minecraft 1.21.11 and up, with Gradle 9

private const val FINISHED_JAR = """shadowJar {
    configurations = [project.configurations.shadowBundle]
    archiveClassifier = 'dev-shadow'
}

remapJar {
    inputFile.set shadowJar.archiveFile
}
"""

// Minecraft 26.1 and up comes with its real names, so there's nothing to translate at the end
private const val FINISHED_JAR_NAMED = """jar {
    archiveClassifier = 'dev'
}

shadowJar {
    configurations = [project.configurations.shadowBundle]
    archiveClassifier = null
}

assemble.dependsOn shadowJar
"""

/** One loader's module: its build file, what describes the mod to the loader, and the class that starts it. */
internal interface LoaderModule {
    val shared: ArchitecturyExporter

    /** The loader's name, and how class names have it. */
    val loader: String
    val label: String
}

private fun <M> M.writeModule(writeParticleClass: () -> Unit) where M : JavaModExporter, M : LoaderModule {
    files.text("$root/build.gradle", buildGradle())
    writeMetadata()
    writeModClass()
    writeBiomeChanges()
    writeBrewing(loader)
    if (project.particles.isNotEmpty()) writeParticleClass()
    if (project.attachments.isNotEmpty()) {
        val code = generateAttachmentsClass(project.attachments, pkg, cls, loader, mc, shared = true)
        writeJava("${cls}AttachmentsImpl", code, loader)
    }
}

private fun LoaderModule.moduleGradle(dependencies: List<String>, extra: String = ""): String {
    val lines = dependencies.joinToString("") { "    $it\n" }
    val elements = if (shared.named) "" else ", configuration: 'namedElements'"
    // Forge makes a module of everything it finds at runtime, and Architectury already gives it the shared code
    val runtime = if (loader == "forge") "" else "    runtimeClasspath.extendsFrom common\n"
    return """plugins {
    id 'com.gradleup.shadow'
}

architectury {
    platformSetupLoomIde()
    ${label[0].lowercase()}${label.drop(1)}()
}
$extra
configurations {
    common {
        canBeResolved = true
        canBeConsumed = false
    }
    compileClasspath.extendsFrom common
$runtime    development$label.extendsFrom common
    // What goes into the finished jar
    shadowBundle {
        canBeResolved = true
        canBeConsumed = false
    }
}

dependencies {
$lines    ${shared.dependency} 'dev.architectury:architectury-$loader:${shared.pins["architectury"]}'
    common(project(path: ':common'$elements)) { transitive = false }
    shadowBundle project(path: ':common', configuration: 'transformProduction$label')
}

${if (shared.named) FINISHED_JAR_NAMED else FINISHED_JAR}"""
}

/** What draws the particles. Architectury has a registry for it, but in 15.0.3 (for 1.21.4) that does nothing. */
private fun DeferredExporter.writeParticleClass(label: String) {
    val name = "$cls${label}Particles"
    val w = writer("$busPackage.IEventBus", more = project.particles.map { "$pkg.client.${it.javaClassName}" }, subPackage = loader)
    w.block("public class $name") {
        w.block("public static void register(IEventBus modEventBus)") { w.line("modEventBus.addListener($name::registerParticles);") }
        w.line()
        writeParticleProviders(w)
    }
    writeJava(name, w.build(), loader)
}

/** The class that Forge and NeoForge start, which starts the shared one. `first` gets `modEventBus` ready. */
private fun <M> M.writeBusClass(imports: List<String>, parameters: String, first: (JavaWriter) -> Unit) where M : DeferredExporter, M : LoaderModule {
    val w = writer("$pkg.$cls", "$busPackage.IEventBus", more = imports, subPackage = loader)
    w.annotation("Mod($namespace)")
    w.block("public class $cls$label") {
        w.block("public $cls$label($parameters)") {
            first(w)
            w.line("$cls.init();")
            if (project.attachments.isNotEmpty()) w.line("${cls}AttachmentsImpl.register(modEventBus);")
            if (brews) w.line(startBrewing)
            if (shared.hasClientClass) {
                w.addImports(distImports + "$pkg.client.${cls}Client")
                w.line("if (FMLEnvironment.$dist == Dist.CLIENT) ${cls}Client.register();")
            }
            if (project.particles.isNotEmpty()) w.line("if (FMLEnvironment.$dist == Dist.CLIENT) $cls${label}Particles.register(modEventBus);")
            if (needsOwnPack) {
                w.line("${cls}Packs.register(modEventBus);")
                writePackClass(loader)
            }
        }
    }
    writeJava("$cls$label", w.build(), loader)
}

private class FabricModule(override val shared: ArchitecturyExporter) : FabricExporter(shared.project, shared.files), LoaderModule {
    override val label = "Fabric"
    override val root get() = "${shared.root}/$loader"
    override val requires get() = shared.needs

    override fun write() = writeModule(::writeParticleClass)

    override fun buildGradle(): String {
        val widener = "\nloom {\n    accessWidenerPath = file('src/main/resources/${shared.widener}')\n}\n"
        return moduleGradle(
            listOf(
                "${shared.dependency} 'net.fabricmc:fabric-loader:${pins["loader"]}'",
                "${shared.dependency} 'net.fabricmc.fabric-api:fabric-api:${pins["fabric_api"]}'",
            ),
            if (shared.needsWidener) widener else "",
        ) + dataRun("../common/src/main/resources")
    }

    override fun metadata(): Thing {
        if (!shared.needsWidener) return super.metadata()
        val names = if (shared.named) "official" else "named"
        files.text("$resources/${shared.widener}", "accessWidener v2 $names\n" + shared.opened.joinToString(""))
        return super.metadata() + ("accessWidener" to shared.widener)
    }

    override fun entrypoints(): Map<String, List<String>> {
        val points = mutableMapOf("main" to listOf("$pkg.fabric.${cls}Fabric"))
        if (shared.hasClientClass) points["client"] = listOf("$pkg.fabric.${cls}FabricClient")
        if (generatesData) points["fabric-datagen"] = listOf("$pkg.fabric.${cls}DataGenerator")
        return points
    }

    override fun writeModClass() {
        writeStarter("", "ModInitializer", "onInitialize", "$pkg.$cls", buildList {
            add("$cls.init();")
            if (project.attachments.isNotEmpty()) add("${cls}AttachmentsImpl.register();")
            if (changesBiomes) add("${cls}FabricBiomes.register();")
            if (brews) add("${cls}Brewing.register();")
        })
        if (generatesData) writeJava("${cls}DataGenerator", dataEntry(loader), loader)
        if (!shared.hasClientClass) return
        writeStarter("Client", "ClientModInitializer", "onInitializeClient", "$pkg.client.${cls}Client", buildList {
            add("${cls}Client.register();")
            if (project.particles.isNotEmpty()) add("${cls}FabricParticles.register();")
        })
    }

    private fun writeStarter(suffix: String, type: String, method: String, starts: String, lines: List<String>) {
        val w = writer("net.fabricmc.api.$type", starts, subPackage = loader)
        w.block("public class ${cls}Fabric$suffix implements $type") {
            w.annotation("Override")
            w.block("public void $method()") { lines.forEach(w::line) }
        }
        writeJava("${cls}Fabric$suffix", w.build(), loader)
    }

    private fun writeParticleClass() {
        val particles = "${cls}Particles"
        val w = writer(
            "net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry", "$pkg.$particles",
            more = project.particles.map { "$pkg.client.${it.javaClassName}" }, subPackage = loader,
        )
        w.block("public class ${cls}FabricParticles") {
            w.block("public static void register()") {
                for (particle in project.particles) {
                    w.line(
                        "ParticleFactoryRegistry.getInstance().register($particles.${particle.javaConstant}.get(), ${particle.javaClassName}.Provider::new);",
                    )
                }
            }
        }
        writeJava("${cls}FabricParticles", w.build(), loader)
    }

    private val changesBiomes get() = uniqueFeatures(project.biomes).isNotEmpty() || spawningMobs.isNotEmpty()

    override fun writeBiomeChanges() {
        if (!changesBiomes) return
        val w = writer("net.fabricmc.fabric.api.biome.v1.BiomeModifications", subPackage = loader)
        w.block("public class ${cls}FabricBiomes") {
            w.block("public static void register()") {
                for (feature in uniqueFeatures(project.biomes)) {
                    w.addImport(
                        "$pkg.$cls", "net.fabricmc.fabric.api.biome.v1.BiomeSelectors", "net.minecraft.core.registries.Registries",
                        "net.minecraft.resources.ResourceKey", "net.minecraft.resources.ResourceLocation",
                        "net.minecraft.world.level.levelgen.GenerationStep",
                    )
                    val step = featureToGenerationStep(feature.featureType)
                    val key = mc.keyExpr("PLACED_FEATURE", namespace, feature.featureId)
                    w.line("BiomeModifications.addFeature(BiomeSelectors.foundInOverworld(), GenerationStep.Decoration.$step, $key);")
                }
                for ((entity, rules) in spawningMobs) {
                    w.addImport("$pkg.${cls}Entities", "net.minecraft.world.entity.MobCategory")
                    writeBiomeSpawn(w, rules, "${cls}Entities.${entity.javaConstant}.get()")
                }
            }
        }
        writeJava("${cls}FabricBiomes", w.build(), loader)
    }
}

private class NeoForgeModule(override val shared: ArchitecturyExporter) : NeoForgeExporter(shared.project, shared.files), LoaderModule {
    override val label = "NeoForge"
    override val root get() = "${shared.root}/$loader"
    override val requires get() = shared.needs

    override fun write() = writeModule { if (mc.newest) writeNewestParticleClass() else writeParticleClass(label) }

    private fun writeNewestParticleClass() {
        val (register, particles) = "DependentDeferredRegister" to "${cls}Particles"
        val w = writer(
            "$busPackage.IEventBus", "net.neoforged.neoforge.client.registries.$register", "$pkg.$cls", "$pkg.$particles",
            "net.minecraft.core.particles.ParticleType", "net.minecraft.core.particles.SimpleParticleType",
            "net.minecraft.core.registries.Registries", "net.neoforged.neoforge.registries.DeferredHolder",
            more = project.particles.map { "$pkg.client.${it.javaClassName}" }, subPackage = loader,
        )
        val name = "${cls}NeoForgeParticles"
        val holder = "DeferredHolder.<ParticleType<?>, SimpleParticleType>create"
        w.block("public class $name") {
            w.field("private static final", "$register.ParticleProviders", "PARTICLES", "$register.createParticleProviders($namespace)")
            w.line()
            w.block("public static void register(IEventBus modEventBus)") {
                for (particle in project.particles) {
                    w.line(
                        "PARTICLES.registerSpriteRegistration($holder(Registries.PARTICLE_TYPE, $particles.${particle.javaConstant}.getId()), ${particle.javaClassName}.Provider::new);",
                    )
                }
                w.line("PARTICLES.register(modEventBus);")
            }
        }
        writeJava(name, w.build(), loader)
    }

    override fun buildGradle(): String = moduleGradle(listOf("neoForge 'net.neoforged:neoforge:${pins["neoforge"]}'"))
    override fun writeModClass() = writeBusClass(listOf("net.neoforged.fml.common.Mod"), "IEventBus modEventBus") {}
}

private class ForgeModule(override val shared: ArchitecturyExporter) : ForgeExporter(shared.project, shared.files), LoaderModule {
    override val label = "Forge"
    override val root get() = "${shared.root}/$loader"
    override val requires get() = shared.needs

    override fun write() = writeModule { writeParticleClass(label) }

    override fun buildGradle(): String = moduleGradle(
        listOf("forge 'net.minecraftforge:forge:${project.mcVersion}-${pins["forge"]}'"),
        """

// Loom leaves the client's libraries out of server runs, but not their native halves, which Forge can't start with
configurations.minecraftClientRuntimeLibraries.extendsFrom configurations.minecraftNatives
""".drop(1),
    )

    override fun writeModClass() = writeBusClass(
        listOf(
            "dev.architectury.platform.forge.EventBuses", "net.minecraftforge.fml.common.Mod",
            "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext",
        ),
        "",
    ) { w ->
        w.line("IEventBus modEventBus = FMLJavaModLoadingContext.get().getModEventBus();")
        w.comment("Architectury registers the shared code's content on this bus")
        w.line("EventBuses.registerModEventBus($namespace, modEventBus);")
    }
}

class ArchitecturyExporter(project: ModProject, files: Files) : DeferredExporter(project, files, "architectury", ARCHITECTURY) {
    override val rootPackage get() = nothing()
    override val busPackage get() = nothing()
    override val distImports get() = nothing()
    override val eventBus get() = nothing()
    override val spawnPlacementEvent get() = nothing()
    override fun constructor(w: JavaWriter) = nothing()
    override fun writeScreenFactories(w: JavaWriter, calls: List<String>) = nothing()

    private fun nothing(): Nothing = throw UnsupportedOperationException("Architectury has its own way for this, or leaves it to the loaders' modules")

    override val bus = ""
    override val module get() = "$root/common"
    internal val widener = "$modId.accesswidener"

    /** Whether Minecraft comes with its real names. */
    internal val named = mc.atLeast("26.1")
    internal val dependency = if (named) "implementation" else "modImplementation"

    /** What the shared code uses of Minecraft that is closed there. The loaders' own libraries open the most of it. */
    internal val opened: List<String> = buildList {
        val level = "net/minecraft/world/level"
        // Minecraft only lets itself create block entity types since 1.21.2
        if (mc.modern && entityBlocks.isNotEmpty()) {
            val type = "$level/block/entity/BlockEntityType"
            add("accessible method $type <init> (L$type\$BlockEntitySupplier;Ljava/util/Set;)V\n")
        }
        // For the Java data generation: what a treasure map is when it leads nowhere
        if (mc.newest && dataTables.hasMaps) {
            add("accessible method $level/storage/loot/functions/SetItemFunction <init> (Ljava/util/Optional;Lnet/minecraft/core/Holder;)V\n")
        }
    }
    internal val needsWidener = opened.isNotEmpty()

    /** What every loader's module needs. */
    internal val needs = mapOf("architectury" to pins.getValue("architectury"))

    private val modules: List<JavaModExporter> by lazy {
        listOfNotNull(FabricModule(this), NeoForgeModule(this), if ("forge" in pins) ForgeModule(this) else null)
    }

    /** The Fabric module does it for all of them. */
    override fun writeDataEntry() {}

    // --- Gradle and metadata ---
    override fun buildGradle(): String {
        val (loom, plugin, shadow) = if (mc.newer) NEWER_TOOLS else TOOLS
        val loomId = if (named) "dev.architectury.loom-no-remap" else "dev.architectury.loom"
        val license = if (named) "" else "    loom {\n        silentMojangMappingsLicense()\n    }\n\n"
        val mappings = if (named) "" else "        mappings loom.officialMojangMappings()\n"
        return """plugins {
    id '$loomId' version '$loom' apply false
    id 'architectury-plugin' version '$plugin'
    id 'com.gradleup.shadow' version '$shadow' apply false
}

architectury {
    minecraft = '${project.mcVersion}'
}

allprojects {
    group = 'com.$modId'
    version = ${groovyString(project.version)}
}

subprojects {
    apply plugin: '$loomId'
    apply plugin: 'architectury-plugin'

    base {
        archivesName = "$modId-${'$'}project.name"
    }

    // Without this, Gradle asks every other repository for these first. The pattern leaves out Loom's own
    // patched copies, which have a code after the group's name
    repositories {
        [
            'dev.architectury'  : 'https://maven.architectury.dev/',
            'net.fabricmc'      : 'https://maven.fabricmc.net/',
            'net.minecraftforge': 'https://maven.minecraftforge.net/',
            'net.neoforged'     : 'https://maven.neoforged.net/releases/',
            'cpw.mods'          : 'https://maven.neoforged.net/releases/',
            'de.oceanlabs.mcp'  : 'https://maven.minecraftforge.net/',
        ].each { groupName, address ->
            exclusiveContent {
                forRepository { maven { url = address } }
                filter { includeGroupByRegex(groupName.replace('.', '\\.') + '(\\.[a-z-]+)?') }
            }
        }
    }

$license    dependencies {
        minecraft 'com.mojang:minecraft:${project.mcVersion}'
$mappings    }

    java {
        withSourcesJar()
    }

    tasks.withType(JavaCompile).configureEach {
        options.encoding = 'UTF-8'
        options.release = ${mc.java}
    }
}
"""
    }

    override fun settingsGradle(): String {
        val modules = this.modules.joinToString("") { "include '${it.loader}'\n" }
        return """pluginManagement {
    repositories {
        maven { url = 'https://maven.architectury.dev/' }
        maven { url = 'https://maven.fabricmc.net/' }
        maven { url = 'https://maven.minecraftforge.net/' }
        maven { url = 'https://maven.neoforged.net/releases/' }
        mavenCentral()
        gradlePluginPortal()
    }
}

rootProject.name = '$modId'

include 'common'
$modules"""
    }

    /** The common module's build file, and the modules of the loaders. */
    override fun writeMetadata() {
        val names = modules.joinToString { "'${it.loader}'" }
        // Fabric looks for this file in its own module when the game starts. The other loaders allow it anyway
        val loom = if (!needsWidener) "" else "\nloom {\n    accessWidenerPath = project(':fabric').file('src/main/resources/$widener')\n}\n"
        files.text("$module/build.gradle", """architectury {
    common($names)
}
$loom
dependencies {
    // Only for its @Environment annotation. Shared code can't use anything else of Fabric's
    $dependency 'net.fabricmc:fabric-loader:${FABRIC.getValue(project.mcVersion)["loader"]}'
    $dependency 'dev.architectury:architectury:${pins["architectury"]}'
}
""")
        for (module in modules) {
            module.write()
            if (module.loader != "fabric") files.text("${module.root}/gradle.properties", "loom.platform=${module.loader}\n")
        }
    }

    // --- Startup ---
    override val hasClientClass get() = super.hasClientClass || transparentBlocks.isNotEmpty() && !mc.newest || clientPackets.isNotEmpty()

    override fun writeModClass() {
        val w = writer()
        modClass(w, "public class $cls") {
            w.comment("Every loader's own mod class calls this")
            w.block("public static void init()") {
                if (project.config != null) {
                    w.addImport(
                        "dev.architectury.registry.ReloadListenerRegistry", "net.minecraft.server.packs.PackType",
                        "net.minecraft.server.packs.resources.ResourceManagerReloadListener", "net.minecraft.resources.ResourceLocation",
                    )
                    w.line("${cls}Config.load();")
                    w.comment("/reload reads the settings again, so nobody has to restart a server for them")
                    val listener = "(ResourceManagerReloadListener) manager -> ${cls}Config.load()"
                    w.line("ReloadListenerRegistry.register(PackType.SERVER_DATA, $listener, ${mc.location("MOD_ID", "config")});")
                }
                for (part in parts("Brewing", "Attachments")) w.line("$cls$part.register();")
                w.line(greeting)
            }
        }
        writeJava(cls, w.build())
    }

    override fun writeClientClass() {
        val w = writer(subPackage = "client")
        w.block("public class ${cls}Client") {
            w.block("public static void register()") {
                val (layerImport, layer) =
                    if (mc.newer) "net.minecraft.client.renderer.chunk.ChunkSectionLayer" to "ChunkSectionLayer.CUTOUT"
                    else "net.minecraft.client.renderer.RenderType" to "RenderType.cutout()"
                // 26.4 sees the holes in a picture by itself
                for (block in if (mc.newest) emptyList() else transparentBlocks) {
                    w.addImport("dev.architectury.registry.client.rendering.RenderTypeRegistry", layerImport, "$pkg.${cls}Blocks")
                    w.line("${cls}Blocks.$block.listen(block -> RenderTypeRegistry.register($layer, block));")
                }
                for (entity in project.entities) {
                    w.addImport("dev.architectury.registry.client.level.entity.EntityRendererRegistry", "$pkg.${cls}Entities")
                    w.line("EntityRendererRegistry.register(${cls}Entities.${entity.javaConstant}, ${entity.javaClassName}Renderer::new);")
                }
                val registry = if (mc.newer) "client.gui.MenuScreenRegistry" else "menu.MenuRegistry"
                for (screen in project.screens) {
                    w.addImport("dev.architectury.registry.$registry", "$pkg.${cls}Screens")
                    w.line(
                        "${cls}Screens.${screen.javaConstant}.listen(menu -> ${registry.substringAfterLast('.')}.registerScreenFactory(menu, ${screen.screenClassName}::new));",
                    )
                }
                if (clientPackets.isNotEmpty()) w.line("${cls}ClientNetwork.register();")
            }
        }
        writeJava("${cls}Client", w.build(), "client")
    }

    // --- Registries ---
    override fun createRegister(registry: String): String = "DeferredRegister.create($namespace, Registries.$registry)"

    override val blockHolder get() = Holder("DeferredRegister<Block>", "RegistrySupplier<Block>", createRegister("BLOCK"))

    override val itemHolder get() = Holder("DeferredRegister<Item>", "RegistrySupplier<Item>", createRegister("ITEM"))

    override fun holder(registryType: String, typeName: String): String = "RegistrySupplier<$typeName>"

    override val registryImports get() = listOf(
        "dev.architectury.registry.registries.DeferredRegister", "dev.architectury.registry.registries.RegistrySupplier",
        "net.minecraft.core.registries.Registries",
    )

    override val spawnEgg
        get() = if (mc.modern) "net.minecraft.world.item.SpawnEggItem" else "dev.architectury.core.item.ArchitecturySpawnEggItem"
    override val menuType get() = "dev.architectury.registry.menu.MenuRegistry.ofExtended"

    /** The client class says which blocks are see-through, for all loaders. */
    override fun blockModel(block: Block?, sides: Map<String, String>): Thing = plainBlockModel(block, sides)

    override fun tabBuilder(w: JavaWriter): Pair<String, String> {
        w.addImport("dev.architectury.registry.CreativeTabRegistry")
        return "CreativeTabRegistry.create(builder -> builder" to ")"
    }

    override fun writeTabs(w: JavaWriter): List<String> {
        w.addImport("dev.architectury.registry.CreativeTabRegistry")
        return project.items.map { "CreativeTabRegistry.append(CreativeModeTabs.${it.creativeTab.name}, ${it.javaConstant});" }
    }

    override fun writeEntitySetup(w: JavaWriter): List<String> {
        w.addImport("dev.architectury.registry.level.entity.EntityAttributeRegistry")
        val lines = mutableListOf<String>()
        for (entity in project.entities) {
            val (attributes, attributesImport) = defaultAttributes(entity, mc)
            if (attributesImport != null) w.addImport(attributesImport)
            lines.add("EntityAttributeRegistry.register(${entity.javaConstant}, () -> $attributes);")
        }
        for ((entity, _) in spawningMobs) {
            val (placement, ruleImport, rule) = spawnPlacement(entity, pkg)
            val (typeExpr, typeImport) = mc.spawnPlacementType(placement)
            w.addImport(
                "dev.architectury.registry.level.entity.SpawnPlacementsRegistry", "net.minecraft.world.level.levelgen.Heightmap",
                typeImport, ruleImport,
            )
            lines.add(
                "SpawnPlacementsRegistry.register(${entity.javaConstant}, $typeExpr, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, ${ruleImport.substringAfterLast('.')}::$rule);",
            )
        }
        return lines
    }

    /** Left to the loaders' modules, because Architectury has nothing for it. */
    override fun writeBrewing(subPackage: String) {}

    /** Left to the loaders' modules. Architectury has an API for it, but that does nothing on NeoForge. */
    override fun writeBiomeChanges() {}
}

