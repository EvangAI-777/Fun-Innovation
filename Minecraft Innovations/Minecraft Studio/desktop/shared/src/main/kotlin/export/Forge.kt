package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

internal val FORGE: Pins = mapOf(
    "1.21.4" to mapOf("forge" to "54.1.0", "loader_range" to "[54,)"),
    "1.21.3" to mapOf("forge" to "53.1.0", "loader_range" to "[53,)"),
    "1.20.4" to mapOf("forge" to "49.2.0", "loader_range" to "[49,)"),
    "1.20.1" to mapOf("forge" to "47.3.0", "loader_range" to "[47,)"),
)

/** A complete ForgeGradle project. */
open class ForgeExporter(project: ModProject, files: Files) : DeferredExporter(project, files, "forge", FORGE) {
    override val rootPackage = "net.minecraftforge"
    override val busPackage = "net.minecraftforge.eventbus.api"
    override val distImports = listOf("net.minecraftforge.api.distmarker.Dist", "net.minecraftforge.fml.loading.FMLEnvironment")
    override val eventBus = "MinecraftForge" to "net.minecraftforge.common.MinecraftForge"

    // --- Gradle and metadata ---
    override fun buildGradle(): String {
        val vendor = groovyString(project.authors.joinToString().ifEmpty { modId })
        // Forge ran on SRG names up to 1.20.4 and on official names since
        val reobf = if (mc.modern) "" else "    finalizedBy 'reobfJar'\n"
        val noReobf = if (mc.modern) "    reobf = false\n" else ""
        val run = """            workingDirectory project.file('run')
            property 'forge.logging.console.level', 'debug'
            mods { $modId { source sourceSets.main } }"""
        val data = if (!generatesData) "" else """        data {
$run
            args '--mod', '$modId', '--server', '--output', file('build/datagen'), '--existing', file('src/main/resources')
        }
"""
        return """plugins {
    id 'eclipse'
    id 'idea'
    id 'net.minecraftforge.gradle' version '[6.0.24,6.2)'
}

version = ${groovyString(project.version)}
group = 'com.$modId'

base {
    archivesName = '$modId'
}

minecraft {
    mappings channel: 'official', version: '${project.mcVersion}'
$noReobf    runs {
        client {
$run
        }
        server {
$run
            args '--nogui'
        }
$data    }
}

dependencies {
    minecraft 'net.minecraftforge:forge:${project.mcVersion}-${pins["forge"]}'
}

tasks.named('jar', Jar).configure {
    manifest {
        attributes([
            'Specification-Title'   : '$modId',
            'Specification-Vendor'  : $vendor,
            'Specification-Version' : '1',
            'Implementation-Title'  : '$modId',
            'Implementation-Version': project.version,
            'Implementation-Vendor' : $vendor,
        ])
    }
$reobf}

tasks.withType(JavaCompile).configureEach {
    options.encoding = 'UTF-8'
    options.release = ${mc.java}
}

// Forge expects a mod's classes and resources in one folder
sourceSets.each {
    def dir = layout.buildDirectory.dir("sourcesSets/${'$'}it.name")
    it.output.resourcesDir = dir
    it.java.destinationDirectory = dir
}
${dataTask("runData")}"""
    }

    override fun settingsGradle(): String =
        """pluginManagement {
    repositories {
        gradlePluginPortal()
        maven { url = 'https://maven.minecraftforge.net/' }
    }
}

plugins {
    // Downloads the right Java if it isn't installed
    id 'org.gradle.toolchains.foojay-resolver-convention' version '0.8.0'
}

rootProject.name = '$modId'
"""

    override fun writeMetadata() = writeInfo("mods.toml", "mandatory=true")

    // --- Java ---
    override fun constructor(w: JavaWriter): Constructor {
        w.addImport("net.minecraftforge.fml.common.Mod", "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext")
        if (project.config != null) w.addImport("net.minecraftforge.fml.config.ModConfig")
        val register = "registerConfig(ModConfig.Type.COMMON, ${cls}Config.SPEC);"
        if (mc.modern) {
            val bus = "IEventBus modEventBus = context.getModEventBus();"
            return Constructor("public $cls(FMLJavaModLoadingContext context)", bus, "context.$register")
        }
        // Older versions can't pass the context in, and it doesn't register configs itself yet
        if (project.config != null) w.addImport("net.minecraftforge.fml.ModLoadingContext")
        val bus = "IEventBus modEventBus = FMLJavaModLoadingContext.get().getModEventBus();"
        return Constructor("public $cls()", bus, "ModLoadingContext.get().$register")
    }

    override val blockHolder get() = Holder("DeferredRegister<Block>", "RegistryObject<Block>", "DeferredRegister.create(ForgeRegistries.BLOCKS, $namespace)")

    override val itemHolder get() = Holder("DeferredRegister<Item>", "RegistryObject<Item>", "DeferredRegister.create(ForgeRegistries.ITEMS, $namespace)")

    override fun holder(registryType: String, typeName: String): String = "RegistryObject<$typeName>"

    override val registryImports: List<String> get() = listOf(
        "net.minecraftforge.registries.DeferredRegister", "net.minecraftforge.registries.ForgeRegistries",
        "net.minecraftforge.registries.RegistryObject",
    )

    override val spawnEgg get() = if (mc.modern) "net.minecraft.world.item.SpawnEggItem" else "net.minecraftforge.common.ForgeSpawnEggItem"

    override val spawnPlacementEvent: String get() = "net.minecraftforge.event.entity.SpawnPlacementRegisterEvent"

    override val menuType: String get() = "net.minecraftforge.common.extensions.IForgeMenuType.create"

    override fun writeScreenFactories(w: JavaWriter, calls: List<String>) {
        w.addImport("net.minecraft.client.gui.screens.MenuScreens", "net.minecraftforge.fml.event.lifecycle.FMLClientSetupEvent")
        w.block("private static void registerScreens(FMLClientSetupEvent event)") {
            w.comment("Mods start at the same time as each other, and this list isn't made for that")
            w.block("event.enqueueWork(() ->", ");") { for (call in calls) w.line("MenuScreens.$call") }
        }
    }
}

