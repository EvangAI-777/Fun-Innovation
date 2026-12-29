package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

// Java code shared by Forge and NeoForge, which both register content through a DeferredRegister.

/** How a loader names the types that hold what is registered, and creates its register. */
internal class Holder(val register: String, val type: String, val create: String)

/** What the constructor of the mod class looks like, the line that gets it a `modEventBus`, and the one that registers the config. */
internal class Constructor(val header: String, val first: String?, val registerConfig: String)

abstract class DeferredExporter(project: ModProject, files: Files, loader: String, versions: Pins) :
    JavaModExporter(project, files, loader, versions) {
    override val get = ".get()"

    /** net.minecraftforge or net.neoforged.neoforge. */
    internal abstract val rootPackage: String
    internal abstract val busPackage: String
    internal abstract val distImports: List<String>

    /** The class with the game's EVENT_BUS, and its import. */
    internal abstract val eventBus: Pair<String, String>

    /** Where FMLEnvironment says which side this is. */
    internal open val dist get() = "dist"

    /** What the mod gets to register its things with. */
    internal open val busType get() = "IEventBus"

    /** What a DeferredRegister is given to register itself. */
    internal open val bus = "modEventBus"

    // --- What a registered object looks like ---
    internal abstract val blockHolder: Holder
    internal abstract val itemHolder: Holder
    internal abstract fun holder(registryType: String, typeName: String): String
    internal abstract val registryImports: List<String>

    /** The class of the spawn eggs. It must not need the entity type before that is registered. */
    internal abstract val spawnEgg: String

    /** The event that registers spawn placements. */
    internal abstract val spawnPlacementEvent: String

    /** The method that creates menu types which are told a position. */
    internal abstract val menuType: String

    /** The start of the mod's constructor, which has `modEventBus`. */
    internal abstract fun constructor(w: JavaWriter): Constructor

    internal fun plainBlockModel(block: Block?, sides: Map<String, String>): Thing = super.blockModel(block, sides)

    override fun blockModel(block: Block?, sides: Map<String, String>): Thing =
        plainBlockModel(block, sides).let { if (block?.transparent == true && !mc.newest) it + ("render_type" to "minecraft:cutout") else it }

    /** Write `registerScreens`, the listener that says which screen shows which menu. */
    internal abstract fun writeScreenFactories(w: JavaWriter, calls: List<String>)

    // --- Metadata ---
    /** What describes the mod to the loader, and its resources to the game. */
    internal fun writeInfo(name: String, required: String) {
        files.text("$resources/META-INF/$name", toml(required))
        // One file for the mod's resources and its data. The loaders' own have the number for data in it, and NeoForge complains about others
        val formats = mc.packFormats(if (mc.newer) mc.dataPackFormat else mc.resourcePackFormat)
        files.json("$resources/pack.mcmeta", mapOf("pack" to mapOf("description" to project.description) + formats))
    }

    // --- Mod class ---
    override fun writeModClass() {
        val w = writer("$busPackage.$busType")
        w.annotation("Mod($cls.MOD_ID)")
        modClass(w, "public class $cls") {
            val constructor = constructor(w)
            w.block(constructor.header) {
                constructor.first?.let(w::line)
                for (part in parts("Brewing", "Network", "Events", "Commands")) w.line("$cls$part.register(modEventBus);")
                if (brews) w.line(startBrewing)
                if (packets.isNotEmpty()) w.line("${cls}Network.register(${if (loader == "neoforge") "modEventBus" else ""});")
                if (hasClientClass) {
                    w.addImports(distImports + "$pkg.client.${cls}Client")
                    w.line("if (FMLEnvironment.$dist == Dist.CLIENT) ${cls}Client.register(modEventBus);")
                }
                if (generatesData) {
                    w.addImport("$pkg.datagen.${cls}DataGenerator")
                    w.line(listen("GatherDataEvent", "${cls}DataGenerator::gather"))
                }
                if (needsOwnPack) w.line("${cls}Packs.register(modEventBus);")
                listenToTheGame(w)
                if (project.config != null) w.line(constructor.registerConfig)
                w.line(greeting)
            }
        }
        writeJava(cls, w.build())
        if (needsOwnPack) writePackClass()
    }

    /** The line that gives one of the loader's events to a method. */
    internal open fun listen(event: String, method: String): String = "modEventBus.addListener($method);"

    internal open fun listenToTheGame(w: JavaWriter) {
        val (busClass, busImport) = eventBus
        if (project.eventHandlers.isNotEmpty() || project.commands.isNotEmpty()) w.addImport(busImport)
        if (project.eventHandlers.isNotEmpty()) w.line("$busClass.EVENT_BUS.register(${cls}Events.class);")
        if (project.commands.isNotEmpty()) w.line("$busClass.EVENT_BUS.addListener(${cls}Commands::register);")
    }

    /** In 1.20.4 NeoForge puts the mods' files under Minecraft's, and a mod that changes one of Minecraft's changes nothing. */
    internal val needsOwnPack get() = loader == "neoforge" && !mc.modern && project.changesMinecraft

    internal fun writePackClass(subPackage: String = "") {
        val name = "${cls}Packs"
        val w = writer(
            "java.nio.file.Path", "java.util.Set", "net.minecraft.network.chat.Component", "net.minecraft.server.packs.PackType",
            "net.minecraft.server.packs.PathPackResources", "net.minecraft.server.packs.repository.BuiltInPackSource",
            "net.minecraft.server.packs.repository.Pack", "net.minecraft.server.packs.repository.PackSource",
            "net.neoforged.bus.api.IEventBus", "net.neoforged.fml.ModList", "net.neoforged.neoforge.event.AddPackFindersEvent",
            more = if (subPackage.isEmpty()) emptyList() else listOf("$pkg.$cls"), subPackage = subPackage,
        )
        w.comment("NeoForge for 1.20.4 puts the mods' files under Minecraft's own. This puts what the mod changes in Minecraft on top")
        w.block("public class $name") {
            w.block("public static void register(IEventBus modEventBus)") { w.line("modEventBus.addListener($name::addPack);") }
            w.line()
            w.block("private static void addPack(AddPackFindersEvent event)") {
                w.line("if (event.getPackType() != PackType.CLIENT_RESOURCES) return;")
                w.comment("The mod that this class is in. While you work on it, Architectury has the shared files in one of their own")
                w.line("String mod = $cls.class.getModule().getName();")
                w.line("Path files = ModList.get().getModFileById(mod).getFile().getSecureJar().getRootPath();")
                w.line("event.addRepositorySource(packs -> packs.accept(Pack.readMetaAndCreate(")
                w.line("    $namespace + \"_changes\", Component.literal(${toJavaString(project.name)}), true,")
                w.line("    BuiltInPackSource.fromName(id -> new PathPackResources(id, files, true) {")
                w.line("        @Override")
                w.line("        public Set<String> getNamespaces(PackType type) {")
                w.line("            return Set.of(\"minecraft\");")
                w.line("        }")
                w.line("    }), PackType.CLIENT_RESOURCES, Pack.Position.TOP, PackSource.BUILT_IN)));")
            }
        }
        writeJava(name, w.build(), subPackage)
    }

    internal val startBrewing get() = "${cls}Brewing.register(${if (mc.modern) "" else "modEventBus"});"

    // --- Registries ---
    internal open fun createRegister(registry: String): String = "DeferredRegister.create(Registries.$registry, $namespace)"

    /** A class with a DeferredRegister. `inside` writes its fields, and says which lines `register` runs. */
    private fun registry(w: JavaWriter, part: String, inside: () -> List<String>) {
        w.addImports(registryImports)
        w.block("public class $cls$part") {
            val lines = inside()
            w.line()
            if (bus.isNotEmpty()) w.addImport("$busPackage.$busType")
            w.block("public static void register(${if (bus.isEmpty()) "" else "$busType $bus"})") { lines.forEach(w::line) }
        }
        writeJava("$cls$part", w.build())
    }

    override fun writeBlocks() {
        val w = writer(more = mc.blockImports())
        registry(w, "Blocks") {
            w.field("public static final", blockHolder.register, "BLOCKS", blockHolder.create)
            w.field("public static final", itemHolder.register, "BLOCK_ITEMS", itemHolder.create)
            w.line()
            for (block in project.blocks) {
                val name = block.javaConstant
                w.field("public static final", blockHolder.type, name, "BLOCKS.register(\"${block.blockId}\", () -> ${mc.newBlock(block, namespace)})")
                if (block.hasBlockItem) {
                    val props = mc.newItemProperties(namespace, block.blockId, blockItem = true)
                    w.field(
                        "public static final", itemHolder.type, "${name}_ITEM",
                        "BLOCK_ITEMS.register(\"${block.blockId}\", () -> new BlockItem($name.get(), $props))",
                    )
                }
            }
            listOf("BLOCKS.register($bus);", "BLOCK_ITEMS.register($bus);")
        }
    }

    override fun writeBlockEntityRegistry() {
        val w = writer(
            "java.util.Set", "net.minecraft.core.registries.Registries", "net.minecraft.world.level.block.entity.BlockEntityType",
        )
        registry(w, "BlockEntities") {
            w.field("public static final", "DeferredRegister<BlockEntityType<?>>", "BLOCK_ENTITIES", createRegister("BLOCK_ENTITY_TYPE"))
            w.line()
            val dataFixer = if (mc.modern) "" else ", null"
            for (block in entityBlocks) {
                val name = block.javaConstant
                val entity = block.entityClassName
                val value = "new BlockEntityType<>($entity::new, Set.of(${cls}Blocks.$name.get())$dataFixer)"
                w.field(
                    "public static final", holder("BlockEntityType<?>", "BlockEntityType<$entity>"), name,
                    "BLOCK_ENTITIES.register(\"${block.blockId}\", () -> $value)",
                )
            }
            listOf("BLOCK_ENTITIES.register($bus);")
        }
    }

    override fun writeItems() {
        val items = project.items
        val w = writer("net.minecraft.world.item.CreativeModeTabs", more = mc.itemImports(items))
        registry(w, "Items") {
            w.field("public static final", itemHolder.register, "ITEMS", itemHolder.create)
            w.line()
            for (item in items) {
                w.field(
                    "public static final", itemHolder.type, item.javaConstant, "ITEMS.register(\"${item.itemId}\", () -> ${mc.newItem(item, namespace)})",
                )
            }
            listOf("ITEMS.register($bus);") + writeTabs(w)
        }
    }

    /** Put the items into the game's creative tabs. Returns the lines that `register` runs for it. */
    internal open fun writeTabs(w: JavaWriter): List<String> {
        w.addImport("$rootPackage.event.BuildCreativeModeTabContentsEvent")
        w.line()
        w.block("private static void addToTabs(BuildCreativeModeTabContentsEvent event)") {
            for (item in project.items) {
                w.line("if (event.getTabKey() == CreativeModeTabs.${item.creativeTab.name}) event.accept(${item.javaConstant}.get());")
            }
        }
        return listOf(listen("BuildCreativeModeTabContentsEvent", "${cls}Items::addToTabs"))
    }

    override fun writeSoundRegistry() {
        val w = writer(
            "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation", "net.minecraft.sounds.SoundEvent",
        )
        registry(w, "Sounds") {
            w.field("public static final", "DeferredRegister<SoundEvent>", "SOUNDS", createRegister("SOUND_EVENT"))
            w.line()
            for (sound in project.sounds) {
                w.field(
                    "public static final", holder("SoundEvent", "SoundEvent"), sound.javaConstant,
                    "SOUNDS.register(\"${sound.soundId}\", () -> ${mc.soundEvent(sound, namespace)})",
                )
            }
            listOf("SOUNDS.register($bus);")
        }
    }

    override fun writeParticleRegistry() {
        val w = writer(
            "net.minecraft.core.particles.ParticleType", "net.minecraft.core.particles.SimpleParticleType",
            "net.minecraft.core.registries.Registries",
        )
        registry(w, "Particles") {
            w.field("public static final", "DeferredRegister<ParticleType<?>>", "PARTICLES", createRegister("PARTICLE_TYPE"))
            w.line()
            for (particle in project.particles) {
                w.field(
                    "public static final", holder("ParticleType<?>", "SimpleParticleType"), particle.javaConstant,
                    "PARTICLES.register(\"${particle.particleId}\", () -> $NEW_TYPE)",
                )
            }
            writeBursts(w, project.particles, ".get()")
            listOf("PARTICLES.register($bus);")
        }
    }

    override fun writePotionRegistry() {
        val w = writer("net.minecraft.core.registries.Registries", "net.minecraft.world.item.alchemy.Potion")
        registry(w, "Potions") {
            w.field("public static final", "DeferredRegister<Potion>", "POTIONS", createRegister("POTION"))
            w.line()
            for (potion in project.potions) {
                w.field(
                    "public static final", holder("Potion", "Potion"), potion.javaConstant,
                    "POTIONS.register(\"${potion.potionId}\", () -> ${newPotion(project, potion)})",
                )
            }
            writeEffectLookup(w, mc)
            listOf("POTIONS.register($bus);")
        }
    }

    override fun writeRecipeRegistry() {
        val w = writer("net.minecraft.core.registries.Registries", "net.minecraft.world.item.crafting.RecipeSerializer")
        registry(w, "Recipes") {
            val starts = mutableListOf("SERIALIZERS.register($bus);")
            w.field("public static final", "DeferredRegister<RecipeSerializer<?>>", "SERIALIZERS", createRegister("RECIPE_SERIALIZER"))
            w.line()
            if (project.recipeTypes.isNotEmpty()) {
                w.addImport("net.minecraft.world.item.crafting.RecipeType")
                w.field("public static final", "DeferredRegister<RecipeType<?>>", "TYPES", createRegister("RECIPE_TYPE"))
                starts.add("TYPES.register($bus);")
            }
            for (kind in project.recipeTypes) {
                val name = kind.javaConstant
                val recipe = kind.javaClassName
                val made = if (mc.newest) "() -> ${newSerializer(kind, mc)}" else "$recipe.Serializer::new"
                w.field(
                    "public static final", holder("RecipeType<?>", "RecipeType<$recipe>"), name,
                    "TYPES.register(\"${kind.typeId}\", () -> ${newRecipeType(project, kind)})",
                )
                w.field(
                    "public static final", holder("RecipeSerializer<?>", "RecipeSerializer<$recipe>"), "${name}_SERIALIZER",
                    "SERIALIZERS.register(\"${kind.typeId}\", $made)",
                )
            }
            if (project.recipeTypes.isNotEmpty()) writeSimpleType(w)
            for ((name, javaClass) in nbtSerializers(project, mc)) {
                w.field(
                    "public static final", holder("RecipeSerializer<?>", "RecipeSerializer<?>"), name.uppercase(),
                    "SERIALIZERS.register(\"$name\", () -> new $javaClass())",
                )
            }
            writeNbtSerializers(w, project, mc)
            starts
        }
    }

    override fun writeScreenRegistry() {
        val w = writer("net.minecraft.core.registries.Registries", "net.minecraft.world.inventory.MenuType")
        registry(w, "Screens") {
            w.field("public static final", "DeferredRegister<MenuType<?>>", "MENUS", createRegister("MENU"))
            w.line()
            for (screen in project.screens) {
                val menu = screen.menuClassName
                val value: String
                if (blockOf(project, screen) != null) {
                    val (creator, method) = menuType.let { it.substringBeforeLast('.') to it.substringAfterLast('.') }
                    w.addImport(creator)
                    val create = "${creator.substringAfterLast('.')}.$method"
                    if (mc.newest && loader == "architectury") {
                        w.addImport("net.minecraft.core.BlockPos")
                        value = "$create((id, inventory, pos) -> new $menu(id, inventory, pos), BlockPos.STREAM_CODEC)"
                    } else {
                        value = "$create((id, inventory, buffer) -> new $menu(id, inventory, buffer.readBlockPos()))"
                    }
                } else {
                    w.addImport("net.minecraft.world.flag.FeatureFlags")
                    value = "new MenuType<>($menu::new, FeatureFlags.VANILLA_SET)"
                }
                w.field(
                    "public static final", holder("MenuType<?>", "MenuType<$menu>"), screen.javaConstant,
                    "MENUS.register(\"${screen.screenId}\", () -> $value)",
                )
            }
            writeOpeners(w, project)
            listOf("MENUS.register($bus);")
        }
    }

    override fun writeEntityRegistry() {
        val eggClass = spawnEgg.substringAfterLast('.')
        val w = writer(
            "net.minecraft.core.registries.Registries", "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.MobCategory", "net.minecraft.world.item.Item",
            more = mc.idImports(),
        )
        registry(w, "Entities") {
            w.field("public static final", "DeferredRegister<EntityType<?>>", "ENTITY_TYPES", createRegister("ENTITY_TYPE"))
            w.field("public static final", itemHolder.register, "SPAWN_EGGS", itemHolder.create)
            w.line()
            for (entity in project.entities) {
                val name = entity.javaConstant
                val entityType = "EntityType<${entity.javaClassName}>"
                w.field(
                    "public static final", holder("EntityType<?>", entityType), name,
                    "ENTITY_TYPES.register(\"${entity.entityId}\", () -> ${mc.entityType(entity, namespace)})",
                )
                if (isMob(entity)) {
                    w.addImport(spawnEgg)
                    // The older egg classes take the holder itself, the vanilla one takes the entity type
                    val typeExpr = if (eggClass == "SpawnEggItem") "$name.get()" else name
                    val args = mc.spawnEggArgs(entity, typeExpr, namespace)
                    w.field(
                        "public static final", holder("Item", "Item"), "${name}_SPAWN_EGG",
                        "SPAWN_EGGS.register(\"${entity.entityId}_spawn_egg\", () -> new $eggClass($args))",
                    )
                }
            }
            listOf("ENTITY_TYPES.register($bus);", "SPAWN_EGGS.register($bus);") + writeEntitySetup(w)
        }
    }

    /** Give the entities their attributes and spawn rules. Returns the lines that `register` runs for it. */
    internal open fun writeEntitySetup(w: JavaWriter): List<String> {
        w.addImport("$rootPackage.event.entity.EntityAttributeCreationEvent")
        w.line()
        w.block("private static void registerAttributes(EntityAttributeCreationEvent event)") {
            for (entity in project.entities) {
                val (attributes, attributesImport) = defaultAttributes(entity, mc)
                if (attributesImport != null) w.addImport(attributesImport)
                w.line("event.put(${entity.javaConstant}.get(), $attributes.build());")
            }
        }
        val lines = mutableListOf(listen("EntityAttributeCreationEvent", "${cls}Entities::registerAttributes"))
        if (spawningMobs.isNotEmpty()) {
            lines.add(listen(spawnPlacementEvent.substringAfterLast('.'), "${cls}Entities::registerSpawnPlacements"))
            writeSpawnPlacements(w)
        }
        return lines
    }

    private fun writeSpawnPlacements(w: JavaWriter) {
        val event = spawnPlacementEvent
        val eventClass = event.substringAfterLast('.')
        w.addImport(event, "net.minecraft.world.level.levelgen.Heightmap")
        w.line()
        w.block("private static void registerSpawnPlacements($eventClass event)") {
            for ((entity, _) in spawningMobs) {
                val (placement, ruleImport, rule) = spawnPlacement(entity, pkg)
                val (typeExpr, typeImport) = mc.spawnPlacementType(placement)
                w.addImport(typeImport, ruleImport)
                w.line(
                    "event.register(${entity.javaConstant}.get(), $typeExpr, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, ${ruleImport.substringAfterLast('.')}::$rule, $eventClass.Operation.REPLACE);",
                )
            }
        }
    }

    override fun writeClientClass() {
        val w = writer("$busPackage.$busType", subPackage = "client")
        val client = "${cls}Client"
        val entities = project.entities
        val screens = project.screens
        val particles = project.particles
        w.block("public class $client") {
            w.block("public static void register($busType modEventBus)") {
                if (entities.isNotEmpty()) w.line(listen("EntityRenderersEvent.RegisterRenderers", "$client::registerRenderers"))
                if (screens.isNotEmpty()) w.line(listen("FMLClientSetupEvent", "$client::registerScreens"))
                if (particles.isNotEmpty()) w.line(listen("RegisterParticleProvidersEvent", "$client::registerParticles"))
            }
            if (entities.isNotEmpty()) {
                w.addImport("$rootPackage.client.event.EntityRenderersEvent", "$pkg.${cls}Entities")
                w.line()
                w.block("private static void registerRenderers(EntityRenderersEvent.RegisterRenderers event)") {
                    for (entity in entities) {
                        w.line(
                            "event.registerEntityRenderer(${cls}Entities.${entity.javaConstant}.get(), ${entity.javaClassName}Renderer::new);",
                        )
                    }
                }
            }
            if (screens.isNotEmpty()) {
                w.addImport("$pkg.${cls}Screens")
                w.line()
                writeScreenFactories(w, screens.map { "register(${cls}Screens.${it.javaConstant}.get(), ${it.screenClassName}::new);" })
            }
            if (particles.isNotEmpty()) {
                w.line()
                writeParticleProviders(w)
            }
        }
        writeJava(client, w.build(), "client")
    }

    internal fun writeParticleProviders(w: JavaWriter) {
        w.addImport("$rootPackage.client.event.RegisterParticleProvidersEvent", "$pkg.${cls}Particles")
        w.block("private static void registerParticles(RegisterParticleProvidersEvent event)") {
            for (particle in project.particles) {
                w.line("event.registerSpriteSet(${cls}Particles.${particle.javaConstant}.get(), ${particle.javaClassName}.Provider::new);")
            }
        }
    }

    /** What comes before and after the settings of a creative tab. */
    internal open fun tabBuilder(w: JavaWriter): Pair<String, String> = "CreativeModeTab.builder()" to ".build()"

    override fun writeCreativeTab() {
        val entries = tabEntries
        val w = writer(
            "net.minecraft.core.registries.Registries", "net.minecraft.network.chat.Component", "net.minecraft.world.item.CreativeModeTab",
            "net.minecraft.world.item.ItemStack",
        )
        registry(w, "CreativeTab") {
            w.field("public static final", "DeferredRegister<CreativeModeTab>", "TABS", createRegister("CREATIVE_MODE_TAB"))
            w.line()
            val holder = holder("CreativeModeTab", "CreativeModeTab")
            val (start, end) = tabBuilder(w)
            w.line("public static final $holder TAB = TABS.register(\"creative_tab\", () -> $start")
            w.line("    .title(Component.translatable(\"itemGroup.$modId\"))")
            w.line("    .icon(() -> new ItemStack(${entries[0]}.get()))")
            w.line("    .displayItems((params, output) -> {")
            for (entry in entries) w.line("        output.accept($entry.get());")
            w.line("    })")
            w.line("    $end);")
            listOf("TABS.register($bus);")
        }
    }

    // --- Biome modifiers ---
    override fun writeBiomeChanges() {
        val folder = "$resources/data/$modId/$loader/biome_modifier"
        for (feature in uniqueFeatures(project.biomes)) {
            files.json(
                "$folder/add_${feature.featureId}.json",
                mapOf(
                    "type" to "$loader:add_features", "biomes" to "#minecraft:is_overworld",
                    "features" to listOf("$modId:${feature.featureId}"),
                    "step" to featureToGenerationStep(feature.featureType).lowercase(),
                ),
            )
        }
        for ((entity, rules) in spawningMobs) {
            // One modifier takes either a list of biomes or one tag
            val (tags, ids) = spawnBiomes(rules).partition { it.startsWith("#") }
            val groups = (if (ids.isEmpty()) emptyList<Any>() else listOf(ids)) + tags
            val size = if (mc.newest) mapOf("count" to groupSize(rules.minGroup, rules.maxGroup))
                else mapOf("minCount" to rules.minGroup, "maxCount" to rules.maxGroup)
            val spawner = mapOf("type" to "$modId:${entity.entityId}", "weight" to rules.weight) + size
            groups.ifEmpty { listOf("#minecraft:is_overworld") }.forEachIndexed { i, biomes ->
                files.json(
                    "$folder/spawn_${entity.entityId}${if (i > 0) "_${i + 1}" else ""}.json",
                    mapOf(
                        "type" to "$loader:add_spawns", "biomes" to biomes,
                        // Forge takes one alone only until 1.21.4
                        "spawners" to if (loader == "forge" && mc.newer) listOf(spawner) else spawner,
                    ),
                )
            }
        }
    }
}
