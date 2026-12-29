package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

private const val FORGE_GRADLE = "7.0.42"

internal val FORGE: Pins = mapOf(
    "26.4.1" to mapOf("forge" to "68.0.2", "loader_range" to "[68,)", "validator" to "7.0.6"),
    "1.21.11" to mapOf("forge" to "61.2.6", "loader_range" to "[61,)", "validator" to "7.0.5"),
    "1.21.4" to mapOf("forge" to "54.1.0", "loader_range" to "[54,)"),
    "1.21.3" to mapOf("forge" to "53.1.0", "loader_range" to "[53,)"),
    "1.20.4" to mapOf("forge" to "49.2.0", "loader_range" to "[49,)"),
    "1.20.1" to mapOf("forge" to "47.3.0", "loader_range" to "[47,)"),
)

/** A complete ForgeGradle project. */
open class ForgeExporter(project: ModProject, files: Files) : DeferredExporter(project, files, "forge", FORGE) {
    override val rootPackage = "net.minecraftforge"
    override val busPackage get() = "net.minecraftforge.eventbus.api${if (mc.newer) ".bus" else ""}"
    override val distImports = listOf("net.minecraftforge.api.distmarker.Dist", "net.minecraftforge.fml.loading.FMLEnvironment")
    override val eventBus = "MinecraftForge" to "net.minecraftforge.common.MinecraftForge"

    // --- Events. Since 1.21.6 each one has a bus of its own ---
    override val busType get() = if (mc.newer) "BusGroup" else "IEventBus"

    override fun listen(event: String, method: String): String {
        if (!mc.newer) return super.listen(event, method)
        // A few still belong to the mod that listens
        val bus = if (event in listOf("GatherDataEvent", "FMLClientSetupEvent")) "getBus(modEventBus)" else "BUS"
        return "$event.$bus.addListener($method);"
    }

    override fun listenToTheGame(w: JavaWriter) {
        if (!mc.newer) return super.listenToTheGame(w)
        if (generatesData) w.addImport("net.minecraftforge.data.event.GatherDataEvent")
        if (project.eventHandlers.isNotEmpty()) {
            w.addImport("java.lang.invoke.MethodHandles")
            w.line("BusGroup.DEFAULT.register(MethodHandles.lookup(), ${cls}Events.class);")
        }
        if (project.commands.isNotEmpty()) {
            w.addImport("net.minecraftforge.event.RegisterCommandsEvent")
            w.line("RegisterCommandsEvent.BUS.addListener(${cls}Commands::register);")
        }
    }

    // --- Gradle and metadata ---
    /** Forge looks for a mod's classes and its mods.toml in the same place, and ForgeGradle 7 only puts them together when it's told to. */
    override fun gradleProperties() = super.gradleProperties() + if (mc.newer) "net.minecraftforge.gradle.merge-source-sets=true\n" else ""

    /** For ForgeGradle 7. It finds the mod by itself. */
    private fun newerGradle(): String {
        val vendor = groovyString(project.authors.joinToString().ifEmpty { modId })
        val opened = if (opened.isEmpty()) "" else "    accessTransformers = files('src/main/resources/META-INF/accesstransformer.cfg')\n"
        val mappings = if (mc.newest) "" else "    mappings channel: 'official', version: '${project.mcVersion}'\n"
        // Forge 26.4 stumbles over its own client registries when it's asked for the server's data alone
        val data = if (!generatesData) "" else """        register('data') {
            args '--mod', '$modId', '--all', '--output', file('build/datagen'), '--existing', file('src/main/resources')
        }
"""
        return """plugins {
    id 'java'
    id 'eclipse'
    id 'idea'
    id 'net.minecraftforge.gradle' version '$FORGE_GRADLE'
}

version = ${groovyString(project.version)}
group = 'com.$modId'

base {
    archivesName = '$modId'
}

java.toolchain.languageVersion = JavaLanguageVersion.of(${mc.java})

minecraft {
$mappings$opened    runs {
        configureEach {
            workingDir = layout.projectDirectory.dir('run')
        }
        register('client')
        register('server') {
            args '--nogui'
        }
$data    }
}

repositories {
    minecraft.mavenizer(it)
    maven fg.forgeMaven
    maven fg.minecraftLibsMaven
    mavenCentral()
}

dependencies {
    implementation minecraft.dependency('net.minecraftforge:forge:${project.mcVersion}-${pins["forge"]}')
    // Checks the event listeners while it compiles
    annotationProcessor 'net.minecraftforge:eventbus-validator:${pins["validator"]}'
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
}

tasks.withType(JavaCompile).configureEach {
    options.encoding = 'UTF-8'
}
${dataTask("runData")}"""
    }

    /** What the mod uses of Minecraft that Forge 26.4 leaves closed, as its access transformer has it. */
    private val opened: List<String> get() = if (!mc.newest) emptyList() else buildList {
        if (project.particles.isNotEmpty()) {
            add("# Forge has no way yet to register a particle that has pictures. This is how Minecraft registers its own")
            add(
                "public net.minecraft.client.particle.ParticleResources register(Lnet/minecraft/core/WritableRegistry;" +
                    "Lnet/minecraft/core/particles/ParticleType;Lnet/minecraft/client/particle/ParticleResources\$SpriteParticleRegistration;)V",
            )
        }
        if (dataTables.hasMaps) {
            add("# For the Java data generation: what a treasure map is when it leads nowhere")
            add("public net.minecraft.world.level.storage.loot.functions.SetItemFunction <init>(Ljava/util/Optional;Lnet/minecraft/core/Holder;)V")
        }
    }

    override fun buildGradle(): String {
        if (mc.newer) return newerGradle()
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
    id 'org.gradle.toolchains.foojay-resolver-convention' version '${if (mc.newer) "1.0.0" else "0.8.0"}'
}

rootProject.name = '$modId'
"""

    override fun writeMetadata() {
        writeInfo("mods.toml", "mandatory=true")
        if (opened.isNotEmpty()) files.text("$resources/META-INF/accesstransformer.cfg", opened.joinToString("\n") + "\n")
    }

    // --- Java ---
    override fun constructor(w: JavaWriter): Constructor {
        w.addImport("net.minecraftforge.fml.common.Mod", "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext")
        if (project.config != null) w.addImport("net.minecraftforge.fml.config.ModConfig")
        val register = "registerConfig(ModConfig.Type.COMMON, ${cls}Config.SPEC);"
        if (mc.modern) {
            val bus = if (mc.newer) "BusGroup modEventBus = context.getModBusGroup();" else "IEventBus modEventBus = context.getModEventBus();"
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

    /** In 26.4 what only the client has is in registries too, and Forge fills them like all others. */
    override fun writeClientClass() {
        if (!mc.newest) return super.writeClientClass()
        val client = "${cls}Client"
        val registries = "net.minecraft.client.core.registries.ClientRegistries"
        val (entities, screens, particles) = Triple(project.entities, project.screens, project.particles)
        val w = writer("$busPackage.BusGroup", subPackage = "client")
        w.block("public class $client") {
            val starts = mutableListOf<String>()
            fun register(kind: String, field: String, key: String) {
                w.addImport(registries, "net.minecraftforge.registries.DeferredRegister", "$pkg.$cls")
                w.field("private static final", "DeferredRegister<$kind>", field, "DeferredRegister.create(ClientRegistries.$key, $namespace)")
                starts.add("$field.register(modEventBus);")
            }
            if (entities.isNotEmpty()) register("EntityRendererProvider<?>", "RENDERERS", "ENTITY_RENDERER")
            if (screens.isNotEmpty()) register("MenuScreens.ScreenConstructor<?, ?>", "SCREENS", "MENU_SCREEN")
            w.line()
            w.block("public static void register(BusGroup modEventBus)") {
                if (entities.isNotEmpty()) w.addImport("net.minecraft.client.renderer.entity.EntityRendererProvider")
                for (entity in entities) {
                    val name = entity.javaClassName
                    w.addImport("$pkg.$name")
                    w.line("RENDERERS.register(\"${entity.entityId}\", () -> (EntityRendererProvider<$name>) ${name}Renderer::new);")
                }
                if (screens.isNotEmpty()) w.addImport("net.minecraft.client.gui.screens.MenuScreens")
                for (screen in screens) {
                    val (menu, shown) = screen.menuClassName to screen.screenClassName
                    w.addImport("$pkg.$menu")
                    w.line("SCREENS.register(\"${screen.screenId}\", () -> (MenuScreens.ScreenConstructor<$menu, $shown>) $shown::new);")
                }
                starts.forEach(w::line)
                if (particles.isNotEmpty()) {
                    w.addImport("net.minecraftforge.registries.RegisterEvent")
                    w.line("RegisterEvent.getBus(modEventBus).addListener($client::registerParticles);")
                }
            }
            if (particles.isEmpty()) return@block
            w.addImport(
                registries, "net.minecraft.client.particle.ParticleProvider", "net.minecraft.client.particle.ParticleResources",
                "net.minecraft.core.WritableRegistry", "$pkg.${cls}Particles",
            )
            w.line()
            w.block("private static void registerParticles(RegisterEvent event)") {
                w.line("if (!event.getRegistryKey().equals(ClientRegistries.PARTICLE_PROVIDER)) return;")
                w.line("WritableRegistry<ParticleProvider<?>> registry = (WritableRegistry<ParticleProvider<?>>) event.<ParticleProvider<?>>getVanillaRegistry();")
                for (particle in particles) {
                    w.line("ParticleResources.register(registry, ${cls}Particles.${particle.javaConstant}.get(), ${particle.javaClassName}.Provider::new);")
                }
            }
        }
        writeJava(client, w.build(), "client")
    }

    override fun writeScreenFactories(w: JavaWriter, calls: List<String>) {
        w.addImport("net.minecraft.client.gui.screens.MenuScreens", "net.minecraftforge.fml.event.lifecycle.FMLClientSetupEvent")
        w.block("private static void registerScreens(FMLClientSetupEvent event)") {
            w.comment("Mods start at the same time as each other, and this list isn't made for that")
            w.block("event.enqueueWork(() ->", ");") { for (call in calls) w.line("MenuScreens.$call") }
        }
    }
}

