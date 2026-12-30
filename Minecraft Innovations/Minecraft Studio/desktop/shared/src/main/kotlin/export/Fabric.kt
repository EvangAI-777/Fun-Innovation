package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

private const val CLIENT_REGISTRIES = "net.minecraft.client.core.registries"

internal val FABRIC: Pins = mapOf(
    "26.4.1" to mapOf("fabric_api" to "0.170.1+26.4.1", "loader" to "0.20.1", "loom" to "1.20.2"),
    // Built with the newest loader, but Fabric API asks for this one there, and Quilt Loader stands in for 0.19.5
    "1.21.11" to mapOf("fabric_api" to "0.141.7+1.21.11", "loader" to "0.20.1", "loom" to "1.20.2", "oldest_loader" to "0.17.3"),
    "1.21.4" to mapOf("fabric_api" to "0.119.4+1.21.4", "loader" to "0.16.10", "loom" to "1.9.2"),
    "1.21.3" to mapOf("fabric_api" to "0.114.1+1.21.3", "loader" to "0.16.10", "loom" to "1.9.2"),
    "1.20.4" to mapOf("fabric_api" to "0.97.3+1.20.4", "loader" to "0.16.10", "loom" to "1.9.2"),
)

/** A complete Fabric Loom Gradle project. */
open class FabricExporter(project: ModProject, files: Files, loader: String = "fabric", versions: Pins = FABRIC) :
    JavaModExporter(project, files, loader, versions) {
    // Where Quilt differs
    internal open val loomPlugin = "fabric-loom"
    internal open val loaderArtifact = "net.fabricmc:fabric-loader"
    internal open val mavens = listOf("https://maven.fabricmc.net/")

    // --- Gradle and metadata ---
    internal open fun apiArtifact(): String = "net.fabricmc.fabric-api:fabric-api:${pins["fabric_api"]}"

    private fun mavenLines(indent: String): String = mavens.joinToString("") { "${indent}maven { url = '$it' }\n" }

    override fun buildGradle(): String {
        // Minecraft 26.1 and up comes with its real names, so there's nothing to translate
        val named = mc.atLeast("26.1")
        val plugin = if (named) "net.fabricmc.fabric-loom" else loomPlugin
        val mappings = if (named) "" else "    mappings loom.officialMojangMappings()\n"
        val dependency = if (named) "implementation" else "modImplementation"
        return """plugins {
    id '$plugin' version '${pins["loom"]}'
}

version = ${groovyString(project.version)}
group = 'com.$modId'

base {
    archivesName = '$modId'
}

repositories {
${mavenLines("    ")}}

dependencies {
    minecraft 'com.mojang:minecraft:${project.mcVersion}'
$mappings    $dependency '$loaderArtifact:${pins["loader"]}'
    $dependency '${apiArtifact()}'
}

java {
    withSourcesJar()
}

tasks.withType(JavaCompile).configureEach {
    options.encoding = 'UTF-8'
    options.release = ${mc.java}
}
${namedCode()}${dataRun()}"""
    }

    /** Which code belongs to the mod. Only Quilt wants to be told. */
    internal open fun namedCode(): String = ""

    /** The run that generates data, and the task that uses it. */
    internal fun dataRun(into: String = "src/main/resources"): String {
        if (!generatesData) return ""
        return """
loom {
    runs {
        datagen {
            inherit server
            name 'Data Generation'
            vmArg '-Dfabric-api.datagen'
            vmArg "-Dfabric-api.datagen.output-dir=${'$'}{file('build/datagen')}"
            vmArg '-Dfabric-api.datagen.modid=$modId'
            runDir 'build/datagen-run'
        }
    }
}
""" + dataTask("runDatagen", into)
    }

    override fun settingsGradle(): String =
        """pluginManagement {
    repositories {
${mavenLines("        ")}        mavenCentral()
        gradlePluginPortal()
    }
}

rootProject.name = '$modId'
"""

    override val hasClientClass get() = super.hasClientClass || transparentBlocks.isNotEmpty() && !mc.newest || clientPackets.isNotEmpty()

    internal open fun entrypoints(): Map<String, List<String>> {
        val points = mutableMapOf("main" to listOf("$pkg.$cls"))
        if (hasClientClass) points["client"] = listOf("$pkg.client.${cls}Client")
        if (generatesData) points["fabric-datagen"] = listOf("$pkg.datagen.${cls}DataGenerator")
        return points
    }

    override fun writeMetadata() {
        files.json("$resources/fabric.mod.json", metadata())
    }

    internal open fun metadata(): Thing {
        return mapOf(
            "schemaVersion" to 1, "id" to modId, "version" to project.version, "name" to project.name,
            "description" to project.description, "authors" to project.authors, "contact" to emptyMap<String, Any?>(), "license" to project.license,
            "environment" to "*", "entrypoints" to entrypoints(),
            "depends" to mapOf(
                "fabricloader" to ">=${pins["oldest_loader"] ?: pins["loader"]}", "minecraft" to "~${project.mcVersion}", "java" to ">=${mc.java}",
                "fabric-api" to "*",
            ) + requires.mapValues { ">=${it.value}" },
        )
    }

    // --- Java ---
    override fun writeModClass() {
        val w = writer("net.fabricmc.api.ModInitializer")
        modClass(w, "public class $cls implements ModInitializer") {
            w.annotation("Override")
            w.block("public void onInitialize()") { writeStartup(w) }
        }
        writeJava(cls, w.build())
    }

    internal open fun writeConfigReload(w: JavaWriter) {
        w.addImport("net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents")
        w.line("ServerLifecycleEvents.END_DATA_PACK_RELOAD.register((server, resources, success) -> ${cls}Config.load());")
    }

    internal fun writeStartup(w: JavaWriter) {
        if (project.config != null) {
            w.line("${cls}Config.load();")
            w.comment("/reload reads the settings again, so nobody has to restart a server for them")
            writeConfigReload(w)
        }
        for (part in parts()) w.line("$cls$part.register();")
        for (biome in project.biomes.filter { it.features.isNotEmpty() }) w.line("${toPascalCase(biome.biomeId)}BiomeFeatures.register();")
        w.line(greeting)
    }

    private fun registerExpr(registry: String, path: String, value: String): String =
        "Registry.register(BuiltInRegistries.$registry, ${mc.location(namespace, path)}, $value)"

    private val registryImports = listOf(
        "net.minecraft.core.Registry", "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
    )

    private fun emptyRegister(w: JavaWriter) {
        w.line()
        w.comment("Loading this class is what registers its fields")
        w.block("public static void register()") {}
    }

    override fun writeBlocks() {
        val w = writer(more = registryImports + mc.blockImports())
        w.block("public class ${cls}Blocks") {
            for (block in project.blocks) {
                val name = block.javaConstant
                var value = mc.newBlock(block, namespace)
                w.field("public static final", "Block", name, registerExpr("BLOCK", block.blockId, value))
                if (block.hasBlockItem) {
                    val props = mc.newItemProperties(namespace, block.blockId, blockItem = true)
                    value = "new BlockItem($name, $props)"
                    w.field("public static final", "Item", "${name}_ITEM", registerExpr("ITEM", block.blockId, value))
                }
            }
            emptyRegister(w)
        }
        writeJava("${cls}Blocks", w.build())
    }

    override fun writeBlockEntityRegistry() {
        val w = writer(
            "net.fabricmc.fabric.api.object.builder.v1.block.entity.FabricBlockEntityTypeBuilder",
            "net.minecraft.world.level.block.entity.BlockEntityType",
            more = registryImports,
        )
        w.block("public class ${cls}BlockEntities") {
            for (block in entityBlocks) {
                val name = block.javaConstant
                val entity = block.entityClassName
                val value = "FabricBlockEntityTypeBuilder.create($entity::new, ${cls}Blocks.$name).build()"
                w.field("public static final", "BlockEntityType<$entity>", name, registerExpr("BLOCK_ENTITY_TYPE", block.blockId, value))
            }
            emptyRegister(w)
        }
        writeJava("${cls}BlockEntities", w.build())
    }

    override fun writeItems() {
        val items = project.items
        val w = writer(
            "net.fabricmc.fabric.api.itemgroup.v1.ItemGroupEvents",
            "net.minecraft.world.item.CreativeModeTabs",
            more = registryImports + mc.itemImports(items),
        )
        w.block("public class ${cls}Items") {
            for (item in items) {
                val value = mc.newItem(item, namespace)
                w.field("public static final", "Item", item.javaConstant, registerExpr("ITEM", item.itemId, value))
            }
            w.line()
            w.block("public static void register()") {
                for (item in items) {
                    val tab = "CreativeModeTabs.${item.creativeTab.name}"
                    w.line("ItemGroupEvents.modifyEntriesEvent($tab).register(entries -> entries.accept(${item.javaConstant}));")
                }
            }
        }
        writeJava("${cls}Items", w.build())
    }

    override fun writeSoundRegistry() {
        val w = writer("net.minecraft.sounds.SoundEvent", more = registryImports)
        w.block("public class ${cls}Sounds") {
            for (sound in project.sounds) {
                val value = mc.soundEvent(sound, namespace)
                w.field("public static final", "SoundEvent", sound.javaConstant, registerExpr("SOUND_EVENT", sound.soundId, value))
            }
            emptyRegister(w)
        }
        writeJava("${cls}Sounds", w.build())
    }

    override fun writeParticleRegistry() {
        val w = writer("net.minecraft.core.particles.SimpleParticleType", more = registryImports)
        w.block("public class ${cls}Particles") {
            for (particle in project.particles) {
                w.field(
                    "public static final", "SimpleParticleType", particle.javaConstant,
                    registerExpr("PARTICLE_TYPE", particle.particleId, NEW_TYPE),
                )
            }
            writeBursts(w, project.particles, "")
            emptyRegister(w)
        }
        writeJava("${cls}Particles", w.build())
    }

    override fun writePotionRegistry() {
        val w = writer("net.minecraft.world.item.alchemy.Potion", more = registryImports)
        w.block("public class ${cls}Potions") {
            for (potion in project.potions) {
                w.field(
                    "public static final", "Potion", potion.javaConstant,
                    registerExpr("POTION", potion.potionId, newPotion(project, potion)),
                )
            }
            writeEffectLookup(w, mc)
            emptyRegister(w)
        }
        writeJava("${cls}Potions", w.build())
    }

    override fun writeRecipeRegistry() {
        val w = writer("net.minecraft.world.item.crafting.RecipeSerializer", more = registryImports)
        w.block("public class ${cls}Recipes") {
            for (kind in project.recipeTypes) {
                w.addImport("net.minecraft.world.item.crafting.RecipeType")
                val name = kind.javaConstant
                val recipe = kind.javaClassName
                w.field(
                    "public static final", "RecipeType<$recipe>", name,
                    registerExpr("RECIPE_TYPE", kind.typeId, newRecipeType(project, kind)),
                )
                w.field(
                    "public static final", "RecipeSerializer<$recipe>", "${name}_SERIALIZER",
                    registerExpr("RECIPE_SERIALIZER", kind.typeId, newSerializer(kind, mc)),
                )
            }
            for ((name, javaClass) in nbtSerializers(project, mc)) {
                val value = registerExpr("RECIPE_SERIALIZER", name, "new $javaClass()")
                w.field("public static final", "RecipeSerializer<?>", name.uppercase(), value)
            }
            emptyRegister(w)
            if (project.recipeTypes.isNotEmpty()) writeSimpleType(w)
            writeNbtSerializers(w, project, mc)
        }
        writeJava("${cls}Recipes", w.build())
    }

    override fun writeScreenRegistry() {
        val w = writer("net.minecraft.world.inventory.MenuType", more = registryImports)
        w.block("public class ${cls}Screens") {
            for (screen in project.screens) {
                val menu = screen.menuClassName
                val value: String
                if (blockOf(project, screen) == null) {
                    w.addImport("net.minecraft.world.flag.FeatureFlags")
                    value = "new MenuType<>($menu::new, FeatureFlags.VANILLA_SET)"
                } else {
                    w.addImport("net.fabricmc.fabric.api.screenhandler.v1.ExtendedScreenHandlerType")
                    val arguments: String
                    if (mc.atLeast("1.20.5")) {
                        w.addImport("net.minecraft.core.BlockPos")
                        arguments = "(id, inventory, pos) -> new $menu(id, inventory, pos), BlockPos.STREAM_CODEC"
                    } else {
                        arguments = "(id, inventory, buffer) -> new $menu(id, inventory, buffer.readBlockPos())"
                    }
                    value = "new ExtendedScreenHandlerType<>($arguments)"
                }
                w.field("public static final", "MenuType<$menu>", screen.javaConstant, registerExpr("MENU", screen.screenId, value))
            }
            writeOpeners(w, project)
            emptyRegister(w)
        }
        writeJava("${cls}Screens", w.build())
    }

    override fun writeEntityRegistry() {
        val w = writer(
            "net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry",
            "net.minecraft.world.entity.EntityType", "net.minecraft.world.entity.MobCategory",
            more = registryImports + mc.idImports(),
        )
        w.block("public class ${cls}Entities") {
            for (entity in project.entities) {
                val name = entity.javaConstant
                w.field(
                    "public static final", "EntityType<${entity.javaClassName}>", name,
                    registerExpr("ENTITY_TYPE", entity.entityId, mc.entityType(entity, namespace)),
                )
                if (isMob(entity)) {
                    w.addImport("net.minecraft.world.item.Item", "net.minecraft.world.item.SpawnEggItem")
                    val egg = "new SpawnEggItem(${mc.spawnEggArgs(entity, name, namespace)})"
                    w.field("public static final", "Item", "${name}_SPAWN_EGG", registerExpr("ITEM", "${entity.entityId}_spawn_egg", egg))
                }
            }
            w.line()
            w.block("public static void register()") {
                for (entity in project.entities) {
                    val (attributes, attributesImport) = defaultAttributes(entity, mc)
                    if (attributesImport != null) w.addImport(attributesImport)
                    w.line("FabricDefaultAttributeRegistry.register(${entity.javaConstant}, $attributes);")
                }
                for ((entity, rules) in spawningMobs) writeSpawning(w, entity, rules)
            }
        }
        writeJava("${cls}Entities", w.build())
    }

    private fun writeSpawning(w: JavaWriter, entity: EntityType, rules: SpawnRules) {
        val (placement, ruleImport, rule) = spawnPlacement(entity, pkg)
        val (typeExpr, typeImport) = mc.spawnPlacementType(placement)
        w.addImport("net.minecraft.world.entity.SpawnPlacements", "net.minecraft.world.level.levelgen.Heightmap", typeImport, ruleImport)
        val name = entity.javaConstant
        w.line(
            "SpawnPlacements.register($name, $typeExpr, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, ${ruleImport.substringAfterLast('.')}::$rule);",
        )
        writeBiomeSpawn(w, rules, name)
    }

    internal fun writeBiomeSpawn(w: JavaWriter, rules: SpawnRules, name: String) {
        w.addImport("net.fabricmc.fabric.api.biome.v1.BiomeModifications", "net.fabricmc.fabric.api.biome.v1.BiomeSelectors")
        val selectors = spawnBiomes(rules).map { biome ->
            w.addImport("net.minecraft.core.registries.Registries")
            val location = mc.fullLocation(biome.removePrefix("#"))
            if (biome.startsWith("#")) {
                w.addImport("net.minecraft.tags.TagKey")
                "BiomeSelectors.tag(TagKey.create(Registries.BIOME, $location))"
            } else {
                w.addImport("net.minecraft.resources.ResourceKey")
                "BiomeSelectors.includeByKey(ResourceKey.create(Registries.BIOME, $location))"
            }
        }.ifEmpty { listOf("BiomeSelectors.foundInOverworld()") }
        val selector = selectors[0] + selectors.drop(1).joinToString("") { ".or($it)" }
        w.line(
            "BiomeModifications.addSpawn($selector, MobCategory.${rules.category.name}, $name, ${rules.weight}, ${rules.minGroup}, ${rules.maxGroup});",
        )
    }

    override fun writeClientClass() {
        val w = writer("net.fabricmc.api.ClientModInitializer", subPackage = "client")
        val blocks = if (mc.newest) emptyList() else transparentBlocks  // 26.4 sees for itself in a block's picture that it has holes
        if (project.entities.isNotEmpty()) {
            w.addImport("net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry", "$pkg.${cls}Entities")
        }
        if (blocks.isNotEmpty() && mc.newer) {
            w.addImport(
                "$pkg.${cls}Blocks", "net.minecraft.client.renderer.chunk.ChunkSectionLayer",
                "net.fabricmc.fabric.api.client.rendering.v1.BlockRenderLayerMap",
            )
        } else if (blocks.isNotEmpty()) {
            w.addImport(
                "net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap", "net.minecraft.client.renderer.RenderType",
                "$pkg.${cls}Blocks",
            )
        }
        w.block("public class ${cls}Client implements ClientModInitializer") {
            w.annotation("Override")
            w.block("public void onInitializeClient()") {
                for (block in blocks) {
                    w.line(
                        if (mc.newer) "BlockRenderLayerMap.putBlock(${cls}Blocks.$block, ChunkSectionLayer.CUTOUT);"
                        else "BlockRenderLayerMap.INSTANCE.putBlock(${cls}Blocks.$block, RenderType.cutout());",
                    )
                }
                for (entity in project.entities) {
                    var where = ""
                    if (mc.newest) {
                        w.addImport("$CLIENT_REGISTRIES.BuiltInClientRegistries")
                        where = "BuiltInClientRegistries.ENTITY_RENDERER, "
                    }
                    w.line("EntityRendererRegistry.register($where${cls}Entities.${entity.javaConstant}, ${entity.javaClassName}Renderer::new);")
                }
                for (particle in project.particles) {
                    w.addImport("net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry", "$pkg.${cls}Particles")
                    w.line(
                        "ParticleFactoryRegistry.getInstance().register(${cls}Particles.${particle.javaConstant}, ${particle.javaClassName}.Provider::new);",
                    )
                }
                for (screen in project.screens) {
                    w.addImport("net.minecraft.client.gui.screens.MenuScreens", "$pkg.${cls}Screens")
                    var where = ""
                    if (mc.newest) {
                        w.addImport("$CLIENT_REGISTRIES.BuiltInClientRegistries", "net.minecraft.core.WritableRegistry")
                        where = "(WritableRegistry<MenuScreens.ScreenConstructor<?, ?>>) BuiltInClientRegistries.MENU_SCREEN, "
                    }
                    w.line("MenuScreens.register($where${cls}Screens.${screen.javaConstant}, ${screen.screenClassName}::new);")
                }
                if (clientPackets.isNotEmpty()) w.line("${cls}ClientNetwork.register();")
            }
        }
        writeJava("${cls}Client", w.build(), "client")
    }

    override fun writeCreativeTab() {
        val entries = tabEntries
        val w = writer(
            "net.fabricmc.fabric.api.itemgroup.v1.FabricItemGroup", "net.minecraft.network.chat.Component",
            "net.minecraft.world.item.CreativeModeTab", "net.minecraft.world.item.ItemStack",
            more = registryImports,
        )
        w.block("public class ${cls}CreativeTab") {
            w.line("public static final CreativeModeTab TAB = FabricItemGroup.builder()")
            w.line("    .title(Component.translatable(\"itemGroup.$modId\"))")
            w.line("    .icon(() -> new ItemStack(${entries[0]}))")
            w.line("    .displayItems((params, output) -> {")
            for (entry in entries) w.line("        output.accept($entry);")
            w.line("    })")
            w.line("    .build();")
            w.line()
            w.block("public static void register()") {
                w.line("${registerExpr("CREATIVE_MODE_TAB", "creative_tab", "TAB")};")
            }
        }
        writeJava("${cls}CreativeTab", w.build())
    }

    override fun writeBiomeChanges() {
        val added = mutableSetOf<String>()
        for (biome in project.biomes.filter { it.features.isNotEmpty() }) {
            // A feature that several biomes share is added to the Overworld once
            val features = biome.features.filter { it.featureId !in added }
            added += features.map { it.featureId }
            writeJava("${toPascalCase(biome.biomeId)}BiomeFeatures", generateFabricBiomeModifications(biome, pkg, cls, mc, features))
        }
    }
}
