package mcstudio.codegen

import mcstudio.model.*

// What the mod's things are called in Java.

private fun constant(id: String) = id.replace(Regex("[^A-Za-z0-9_]"), "_").uppercase()

/** RubyBlock, or RubyModBlock if another class needs that name. */
private fun className(id: String, ending: String, other: String = "Mod") =
    toPascalCase(id).let { if (it + ending in USED_CLASSES) it + other + ending else it + ending }

val Block.javaConstant get() = constant(blockId)

/** The block's own class. Only a block with a block entity has one. */
val Block.javaClassName get() = className(blockId, "Block")
val Block.entityClassName get() = className(blockId, "BlockEntity")

val Item.javaConstant get() = constant(itemId)
val EntityType.javaConstant get() = constant(entityId)
val EntityType.javaClassName get() = className(entityId, "Entity", "Mob")
val Particle.javaConstant get() = constant(particleId)
val Particle.javaClassName get() = className(particleId, "Particle")
val Particle.spawnMethod get() = "spawn${toPascalCase(particleId)}"
val Potion.javaConstant get() = constant(potionId)
val Sound.javaConstant get() = constant(soundId)

val Screen.javaName get() = toPascalCase(screenId)
val Screen.javaConstant get() = constant(screenId)

/** The class with the slots and buttons, which the server has too. */
val Screen.menuClassName get() = className(screenId, "Menu")
val Screen.screenClassName get() = className(screenId, "Screen")

val Attachment.javaName get() = toPascalCase(attachmentId)
val Attachment.javaConstant get() = constant(attachmentId)
val Attachment.javaClassName get() = className(attachmentId, "Data")
val Packet.javaClassName get() = className(packetId, "Packet")
val CustomRecipeType.javaConstant get() = typeId.uppercase()
val CustomRecipeType.javaClassName get() = "${toPascalCase(typeId)}Recipe"

val DataField.javaName get() = toCamelCase(name)

/** The name as it is in a getter or setter, such as BurnTime. */
val DataField.javaSuffix get() = accessorOf(name)

/** `burn_time` is BurnTime, as in getBurnTime. */
internal fun accessorOf(field: String) = toCamelCase(field).replaceFirstChar(Char::uppercaseChar)

val ModProject.javaPackage get() = "com.$modId.$modId"

/** The main class, with Mod at the end if another class needs that name. */
val ModProject.javaClassName get() = toPascalCase(modId).let { if (it in USED_CLASSES || it in ownClasses()) "${it}Mod" else it }

/** The classes named after one of the mod's things. */
fun ModProject.ownClasses(): List<String> =
    entities.map { it.javaClassName } +
        blocks.filter { it.blockEntity != null }.flatMap { listOf(it.javaClassName, it.entityClassName) } +
        attachments.map { it.javaClassName } + packets.map { it.javaClassName } + recipeTypes.map { it.javaClassName } +
        particles.map { it.javaClassName } + screens.flatMap { listOf(it.menuClassName, it.screenClassName) }

/** Classes from Java, Minecraft and the loaders that exported code uses by name. A mod's own classes can't share them. */
private val USED_CLASSES = """
    AbstractArrow AbstractContainerMenu AbstractContainerScreen AddPackFindersEvent AgeableMob Animal ArchitecturySpawnEggItem ArrayList
    AssertionError AttachCapabilitiesEvent AttachmentRegistry AttachmentTarget AttachmentType AttackEntityCallback
    AttackEntityEvent AttributeSupplier Attributes AvoidEntityGoal AxeItem BaseEntityBlock BiConsumer BiomeModifications
    BiomeSelectors Block BlockBehaviour BlockEntity BlockEntityTicker BlockEntityType BlockEvent BlockHitResult
    BlockItem BlockPos BlockPosArgument BlockRenderLayerMap BlockState BlockStateArgument BlockTags BoolArgumentType
    Boolean BreakEvent BreedGoal BrewingRecipeRegisterEvent BrewingRecipeRegistry BuildCreativeModeTabContentsEvent
    BuiltInPackSource BuiltInRegistries Button ByteBufCodecs Capability CapabilityManager CapabilityToken ChannelBuilder ChestMenu Class
    ClientGamePacketListener ClientLevel ClientModInitializer ClientPlayNetworking ClientboundBlockEntityDataPacket
    Codec Collection CommandBuildContext CommandContext CommandDispatcher CommandRegistrationCallback
    CommandRegistrationEvent CommandSourceStack CommandSyntaxException Commands Component CompoundTag Consumables
    Container ContainerHelper Containers CreativeModeTab CreativeModeTabs CreativeTabRegistry CustomPacketPayload
    DamageSource DataComponents DeferredBlock DeferredHolder DeferredItem DeferredRegister DeferredSpawnEggItem
    Difficulty Direction Dist Double EatBlockGoal EditBox Entity EntityArgument EntityAttributeCreationEvent
    EntityAttributeRegistry EntityEvent EntityJoinLevelEvent EntityPlaceEvent EntityRendererProvider
    EntityRendererRegistry EntityRenderersEvent EntitySpawnReason EntityType Env EquipmentSlot Event EventBuses
    EventPriority EventResult Exception ExpectPlatform ExtendedScreenHandlerFactory ExtendedScreenHandlerType
    ExtraCodecs FMLClientSetupEvent FMLCommonSetupEvent FMLEnvironment FMLJavaModLoadingContext
    FabricBlockEntityTypeBuilder FabricBrewingRecipeRegistry FabricBrewingRecipeRegistryBuilder
    FabricDefaultAttributeRegistry FabricItemGroup FabricLoader FeatureFlags Files Float FloatArgumentType FloatGoal
    FluidTags FlyingMob FollowOwnerGoal FollowParentGoal FoodProperties ForgeConfigSpec ForgeRegistries
    ForgeSpawnEggItem FriendlyByteBuf Function GenerationStep GsonBuilder GsonHelper GuiGraphics Heightmap HoeItem
    Holder HolderLookup HopperMenu HumanoidArm HumanoidModel HumanoidRenderState HurtByTargetGoal IBrewingRecipe
    ICapabilitySerializable IEventBus IForgeMenuType IMenuTypeExtension IOException IPayloadRegistrar Ingredient Integer
    IntegerArgumentType InteractionEvent InteractionHand InteractionResult Inventory Item ItemArgument ItemGroupEvents
    ItemStack Items Iterable JsonObject JsonOps JsonParser JsonSyntaxException LazyOptional LeapAtTargetGoal Level
    LevelChunk LevelTickEvent LifecycleEvent List LivingDeathEvent LivingEntity LivingEntityRenderer Load LocalPlayer
    LogUtils Logger Long LookAtPlayerGoal MapCodec MapColor Math MeleeAttackGoal MenuProvider MenuRegistry MenuScreenRegistry MenuScreens
    MenuType Minecraft MinecraftForge Mob MobCategory MobEffect MobEffectInstance MobRenderer MobSpawnType Mod ModConfig
    ModConfigSpec ModContainer ModInitializer ModList ModLoadingContext ModelLayers Monster Mth NearestAttackableTargetGoal
    NeoForge NeoForgeRegistries NetworkDirection NetworkHooks NetworkManager NetworkRegistry NonNullList Object Optional
    Override OwnerHurtByTargetGoal OwnerHurtTargetGoal Pack PackSource PackType Packet PacketByteBufs PacketDistributor PanicGoal
    Particle ParticleFactoryRegistry ParticleProvider ParticleProviderRegistry ParticleRenderType ParticleType Path PathPackResources
    PathfinderMob PayloadRegistrar PayloadTypeRegistry PickaxeItem PlacementInfo Platform Player PlayerBlockBreakEvents
    PlayerEvent PlayerLoggedInEvent PlayerLoggedOutEvent PlayerRespawnEvent Post Potion PotionItem PotionUtils
    ProjectileUtil Provider QuiltLoader RandomLookAroundGoal RandomSource RandomizableContainerBlockEntity
    RangedAttackGoal RangedAttackMob Reader Recipe RecipeBookCategories RecipeBookCategory RecipeHolder RecipeInput
    RecipeManager RecipeSerializer RecipeType RecordCodecBuilder RegisterBrewingRecipesEvent RegisterCapabilitiesEvent
    RegisterCommandsEvent RegisterMenuScreensEvent RegisterParticleProvidersEvent RegisterPayloadHandlerEvent
    RegisterPayloadHandlersEvent RegisterSpawnPlacementsEvent Registries Registry RegistryAccess RegistryFriendlyByteBuf
    RegistryObject RegistrySupplier ReloadListenerRegistry RenderShape RenderType RenderTypeRegistry ResourceKey
    ResourceLoaderEvents ResourceLocation ResourceManagerReloadListener RightClickBlock Runtime RuntimeException
    ServerEntityEvents ServerLevel ServerLevelAccessor ServerLifecycleEvents ServerLivingEntityEvents
    ServerPlayConnectionEvents ServerPlayNetworking ServerPlayer ServerPlayerEvents ServerStartedEvent
    ServerStartingEvent ServerStoppingEvent ServerTickEvents ServerWorldEvents Set ShapedRecipe ShovelItem SimpleChannel
    SimpleContainer SimpleMenuProvider SimpleParticleType SitWhenOrderedToGoal Slot SmithingTransformRecipe SoundEvent
    SoundType SpawnEggItem SpawnPlacementRegisterEvent SpawnPlacementTypes SpawnPlacements SpawnPlacementsRegistry
    SpriteSet StreamCodec String StringArgumentType SubscribeEvent SuppressWarnings SwordItem System TagKey TagParser
    TamableAnimal TemptGoal TextureSheetParticle TickEvent Tiers ToolMaterial Unpooled UnsupportedOperationException
    UseBlockCallback Vec3 Void WaterAnimal WaterAvoidingRandomStrollGoal
    AutoRegisterCapability BlockSoundSets BooleanArgument BreakBlockEvent BuiltInClientRegistries BusGroup
    ChunkSectionLayer ClientPacketDistributor ClientRegistries CreativeModeTabEvents DependentDeferredRegister
    EntityRenderers EntityTypes ExtendedMenuDataProvider ExtendedMenuProvider ExtendedMenuType FabricCreativeModeTab
    FloatArgument GatherDataEvent GuiGraphicsExtractor GuiPipeline HolderGetter Identifier IntegerArgument
    ItemStackTemplate KeyEvent MethodHandles ParticleResources PermissionCheck Permissions Priority RegisterEvent
    RenderPipelines ServerLevelEvents SingleQuadParticle StringArgument TextureAtlasSprite ValueInput ValueOutput
    WritableRegistry
""".trim().split(Regex("\\s+")).toSet()
