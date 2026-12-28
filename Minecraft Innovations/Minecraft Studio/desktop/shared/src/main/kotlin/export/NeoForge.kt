package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

private const val MOD_DEV_GRADLE = "2.0.152"

internal val NEOFORGE: Pins = mapOf(
    "1.21.4" to mapOf("neoforge" to "21.4.157", "loader_range" to "[4,)"),
    "1.21.3" to mapOf("neoforge" to "21.3.97", "loader_range" to "[4,)"),
    "1.20.4" to mapOf("neoforge" to "20.4.251", "loader_range" to "[2,)"),
)

/** A complete ModDevGradle project. */
open class NeoForgeExporter(project: ModProject, files: Files) : DeferredExporter(project, files, "neoforge", NEOFORGE) {
    override val rootPackage = "net.neoforged.neoforge"
    override val busPackage = "net.neoforged.bus.api"
    override val distImports = listOf("net.neoforged.api.distmarker.Dist", "net.neoforged.fml.loading.FMLEnvironment")
    override val eventBus = "NeoForge" to "net.neoforged.neoforge.common.NeoForge"

    // --- Gradle and metadata ---
    override fun buildGradle(): String {
        val data = if (!generatesData) "" else """        data {
            ${if (mc.atLeast("1.21.4")) "serverData" else "data"}()
            programArguments.addAll '--mod', '$modId', '--server', '--output', file('build/datagen').absolutePath, '--existing', file('src/main/resources').absolutePath
        }
"""
        return """plugins {
    id 'java-library'
    id 'net.neoforged.moddev' version '$MOD_DEV_GRADLE'
}

version = ${groovyString(project.version)}
group = 'com.$modId'

base {
    archivesName = '$modId'
}

neoForge {
    version = '${pins["neoforge"]}'
    runs {
        client {
            client()
        }
        server {
            server()
            programArgument '--nogui'
        }
$data    }
    mods {
        $modId {
            sourceSet sourceSets.main
        }
    }
}

tasks.withType(JavaCompile).configureEach {
    options.encoding = 'UTF-8'
    options.release = ${mc.java}
}
${dataTask("runData")}"""
    }

    override fun settingsGradle(): String =
        """pluginManagement {
    repositories {
        gradlePluginPortal()
        maven { url = 'https://maven.neoforged.net/releases' }
    }
}

plugins {
    // Downloads the right Java if it isn't installed
    id 'org.gradle.toolchains.foojay-resolver-convention' version '0.8.0'
}

rootProject.name = '$modId'
"""

    override fun writeMetadata() = writeInfo(if (mc.modern) "neoforge.mods.toml" else "mods.toml", "type=\"required\"")

    // --- Java ---
    override fun constructor(w: JavaWriter): Constructor {
        w.addImport("net.neoforged.fml.common.Mod")
        if (project.config != null) w.addImport("net.neoforged.fml.config.ModConfig")
        val spec = "ModConfig.Type.COMMON, ${cls}Config.SPEC"
        if (mc.modern) {
            w.addImport("net.neoforged.fml.ModContainer")
            return Constructor("public $cls(IEventBus modEventBus, ModContainer modContainer)", null, "modContainer.registerConfig($spec);")
        }
        if (project.config != null) w.addImport("net.neoforged.fml.ModLoadingContext")
        return Constructor("public $cls(IEventBus modEventBus)", null, "ModLoadingContext.get().registerConfig($spec);")
    }

    override val blockHolder get() = Holder("DeferredRegister.Blocks", "DeferredBlock<Block>", "DeferredRegister.createBlocks($namespace)")

    override val itemHolder get() = Holder("DeferredRegister.Items", "DeferredItem<Item>", "DeferredRegister.createItems($namespace)")

    override fun holder(registryType: String, typeName: String): String = "DeferredHolder<$registryType, $typeName>"

    override val registryImports: List<String> get() {
        val pkg = "net.neoforged.neoforge.registries"
        return listOf("DeferredBlock", "DeferredHolder", "DeferredItem", "DeferredRegister").map { "$pkg.$it" }
    }

    override val spawnEgg get() = if (mc.modern) "net.minecraft.world.item.SpawnEggItem" else "net.neoforged.neoforge.common.DeferredSpawnEggItem"

    override val spawnPlacementEvent: String get() {
        val name = if (mc.modern) "RegisterSpawnPlacementsEvent" else "SpawnPlacementRegisterEvent"
        return "net.neoforged.neoforge.event.entity.$name"
    }

    override val menuType: String get() = "net.neoforged.neoforge.common.extensions.IMenuTypeExtension.create"

    override fun writeScreenFactories(w: JavaWriter, calls: List<String>) {
        w.addImport("net.neoforged.neoforge.client.event.RegisterMenuScreensEvent")
        w.block("private static void registerScreens(RegisterMenuScreensEvent event)") {
            for (call in calls) w.line("event.$call")
        }
    }
}

