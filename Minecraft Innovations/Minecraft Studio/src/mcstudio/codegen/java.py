"""Java source code generation utilities."""

from __future__ import annotations

import re
from io import StringIO

# Classes from Java, Minecraft and the loaders that exported code uses by name. A mod's own classes can't share them
USED_CLASSES = set((
    "AbstractArrow AbstractContainerMenu AbstractContainerScreen AddPackFindersEvent AgeableMob Animal ArchitecturySpawnEggItem "
    "ArrayList AssertionError AttachCapabilitiesEvent AttachmentRegistry AttachmentTarget AttachmentType "
    "AttackEntityCallback AttackEntityEvent AttributeSupplier Attributes AutoRegisterCapability AvoidEntityGoal AxeItem "
    "BaseEntityBlock BiConsumer BiomeModifications BiomeSelectors Block BlockBehaviour BlockEntity "
    "BlockEntityTicker BlockEntityType BlockEvent BlockHitResult BlockItem BlockPos BlockPosArgument "
    "BlockRenderLayerMap BlockState BlockStateArgument BlockTags BoolArgumentType Boolean BreakEvent "
    "BreedGoal BrewingRecipeRegisterEvent BrewingRecipeRegistry BuildCreativeModeTabContentsEvent "
    "BuiltInPackSource BuiltInRegistries BusGroup Button ByteBufCodecs Capability CapabilityManager CapabilityToken ChannelBuilder "
    "ChestMenu Class ClientGamePacketListener ClientLevel ClientModInitializer ClientPlayNetworking "
    "ClientRegistries ClientboundBlockEntityDataPacket Codec Collection CommandBuildContext CommandContext CommandDispatcher "
    "CommandRegistrationCallback CommandRegistrationEvent CommandSourceStack CommandSyntaxException "
    "Commands Component CompoundTag Consumables Container ContainerHelper Containers CreativeModeTab "
    "CreativeModeTabs CreativeTabRegistry CustomPacketPayload DamageSource DataComponents DeferredBlock "
    "DeferredHolder DeferredItem DeferredRegister DeferredSpawnEggItem Difficulty Direction Dist Double "
    "EatBlockGoal EditBox Entity EntityArgument EntityAttributeCreationEvent EntityAttributeRegistry "
    "EntityEvent EntityJoinLevelEvent EntityPlaceEvent EntityRendererProvider EntityRendererRegistry "
    "EntityRenderersEvent EntitySpawnReason EntityType Env EquipmentSlot Event EventBuses EventPriority "
    "EventResult Exception ExpectPlatform ExtendedScreenHandlerFactory ExtendedScreenHandlerType "
    "ExtraCodecs FMLClientSetupEvent FMLCommonSetupEvent FMLEnvironment FMLJavaModLoadingContext "
    "FabricBlockEntityTypeBuilder FabricBrewingRecipeRegistry FabricBrewingRecipeRegistryBuilder "
    "FabricDefaultAttributeRegistry FabricItemGroup FabricLoader FeatureFlags Files Float FloatArgumentType "
    "FloatGoal FluidTags FlyingMob FollowOwnerGoal FollowParentGoal FoodProperties ForgeConfigSpec "
    "ForgeRegistries ForgeSpawnEggItem FriendlyByteBuf Function GatherDataEvent GenerationStep GsonBuilder GsonHelper "
    "GuiGraphics Heightmap HoeItem Holder HolderLookup HopperMenu HumanoidArm HumanoidModel "
    "HumanoidRenderState HurtByTargetGoal IBrewingRecipe ICapabilitySerializable IEventBus IForgeMenuType "
    "IMenuTypeExtension IOException IPayloadRegistrar Ingredient Integer IntegerArgumentType "
    "InteractionEvent InteractionHand InteractionResult Inventory Item ItemArgument ItemGroupEvents "
    "ItemStack Items Iterable JsonObject JsonOps JsonParser JsonSyntaxException LazyOptional "
    "LeapAtTargetGoal Level LevelChunk LevelTickEvent LifecycleEvent List LivingDeathEvent LivingEntity "
    "LivingEntityRenderer Load LocalPlayer LogUtils Logger Long LookAtPlayerGoal MapCodec MapColor Math "
    "MeleeAttackGoal MenuProvider MenuRegistry MenuScreenRegistry MenuScreens MenuType MethodHandles Minecraft MinecraftForge Mob "
    "MobCategory MobEffect MobEffectInstance MobRenderer MobSpawnType Mod ModConfig ModConfigSpec "
    "ModContainer ModInitializer ModList ModLoadingContext ModelLayers Monster Mth NearestAttackableTargetGoal "
    "NeoForge NeoForgeRegistries NetworkDirection NetworkHooks NetworkManager NetworkRegistry NonNullList "
    "Object Optional Override OwnerHurtByTargetGoal OwnerHurtTargetGoal Pack PackSource Packet PacketByteBufs "
    "PacketDistributor PanicGoal Particle ParticleFactoryRegistry ParticleProvider ParticleProviderRegistry "
    "ParticleRenderType ParticleResources ParticleType Path PathPackResources PathfinderMob PayloadRegistrar PayloadTypeRegistry PickaxeItem "
    "PlacementInfo Platform Player PlayerBlockBreakEvents PlayerEvent PlayerLoggedInEvent "
    "PlayerLoggedOutEvent PlayerRespawnEvent Post Potion PotionItem PotionUtils Priority ProjectileUtil Provider "
    "QuiltLoader RandomLookAroundGoal RandomSource RandomizableContainerBlockEntity RangedAttackGoal "
    "RangedAttackMob Reader Recipe RecipeBookCategories RecipeBookCategory RecipeHolder RecipeInput "
    "RecipeManager RecipeSerializer RecipeType RecordCodecBuilder RegisterBrewingRecipesEvent "
    "RegisterCapabilitiesEvent RegisterCommandsEvent RegisterEvent RegisterMenuScreensEvent "
    "RegisterParticleProvidersEvent RegisterPayloadHandlerEvent RegisterPayloadHandlersEvent "
    "RegisterSpawnPlacementsEvent Registries Registry RegistryAccess RegistryFriendlyByteBuf RegistryObject "
    "RegistrySupplier ReloadListenerRegistry ResourceLoaderEvents ResourceManagerReloadListener PackType RenderShape RenderType RenderTypeRegistry ResourceKey ResourceLocation "
    "RightClickBlock Runtime RuntimeException ServerEntityEvents ServerLevel ServerLevelAccessor "
    "ServerLifecycleEvents ServerLivingEntityEvents ServerPlayConnectionEvents ServerPlayNetworking "
    "ServerPlayer ServerPlayerEvents ServerStartedEvent ServerStartingEvent ServerStoppingEvent "
    "ServerTickEvents ServerWorldEvents Set ShapedRecipe ShovelItem SimpleChannel SimpleContainer "
    "SimpleMenuProvider SimpleParticleType SitWhenOrderedToGoal Slot SmithingTransformRecipe SoundEvent "
    "SoundType SpawnEggItem SpawnPlacementRegisterEvent SpawnPlacementTypes SpawnPlacements "
    "SpawnPlacementsRegistry SpriteSet StreamCodec String StringArgumentType SubscribeEvent "
    "SuppressWarnings SwordItem System TagKey TagParser TamableAnimal TemptGoal TextureSheetParticle "
    "TickEvent Tiers ToolMaterial Unpooled UnsupportedOperationException UseBlockCallback Vec3 Void "
    "WaterAnimal WaterAvoidingRandomStrollGoal "
    # Minecraft 1.21.11 and 26.4
    "BlockSoundSets BooleanArgument BreakBlockEvent BuiltInClientRegistries ChunkSectionLayer ClientPacketDistributor "
    "CreativeModeTabEvents DependentDeferredRegister EntityRenderers EntityTypes "
    "ExtendedMenuDataProvider ExtendedMenuProvider ExtendedMenuType FabricCreativeModeTab FloatArgument GuiGraphicsExtractor GuiPipeline HolderGetter Identifier IntegerArgument "
    "ItemStackTemplate KeyEvent PermissionCheck Permissions RenderPipelines ServerLevelEvents SingleQuadParticle StringArgument "
    "TextureAtlasSprite ValueInput ValueOutput WritableRegistry"
).split())


class JavaWriter:
    """Builds a Java source file with proper formatting."""

    def __init__(self) -> None:
        self._package: str = ""
        self._imports: list[str] = []
        self._body = StringIO()
        self._indent: int = 0

    def set_package(self, package: str) -> JavaWriter:
        self._package = package
        return self

    def add_import(self, *imports: str) -> JavaWriter:
        for imp in imports:
            if imp not in self._imports:
                self._imports.append(imp)
        return self

    def line(self, text: str = "") -> JavaWriter:
        if text:
            self._body.write("    " * self._indent + text + "\n")
        else:
            self._body.write("\n")
        return self

    def open_block(self, header: str) -> JavaWriter:
        self.line(f"{header} {{")
        self._indent += 1
        return self

    def close_block(self, ending: str = "") -> JavaWriter:
        self._indent = max(0, self._indent - 1)
        self.line("}" + ending)
        return self

    def annotation(self, name: str) -> JavaWriter:
        return self.line(f"@{name}")

    def field(self, modifiers: str, type_name: str, name: str, value: str | None = None) -> JavaWriter:
        if value is not None:
            return self.line(f"{modifiers} {type_name} {name} = {value};")
        return self.line(f"{modifiers} {type_name} {name};")

    def comment(self, text: str) -> JavaWriter:
        """All in one line. Java reads a backslash with a u as a character, in a comment too."""
        text = text.replace("\n", " ").replace("\r", " ").replace("\\u", "\\ u")
        return self.line(f"// {text}")

    def build(self) -> str:
        out = StringIO()
        if self._package:
            out.write(f"package {self._package};\n\n")
        if self._imports:
            # Group imports: java.*, then others
            java_imports = sorted(i for i in self._imports if i.startswith("java."))
            other_imports = sorted(i for i in self._imports if not i.startswith("java."))
            for imp in java_imports:
                out.write(f"import {imp};\n")
            if java_imports and other_imports:
                out.write("\n")
            for imp in other_imports:
                out.write(f"import {imp};\n")
            out.write("\n")
        out.write(self._body.getvalue())
        return out.getvalue()


def to_java_string(value: str) -> str:
    """Wrap a Python string as a Java string literal."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    return f'"{escaped}"'


def to_pascal_case(snake: str) -> str:
    """Convert snake_case to PascalCase."""
    return "".join(word.capitalize() for word in re.split(r"[\W_]+", snake))


def to_camel_case(snake: str) -> str:
    """Convert snake_case to camelCase."""
    parts = snake.split("_")
    return parts[0] + "".join(word.capitalize() for word in parts[1:])
