"""Java source code generation utilities."""

from __future__ import annotations

import re
from io import StringIO

# Classes from Java, Minecraft and the loaders that exported code uses by name. A mod's own classes can't share them
USED_CLASSES = set((
    "AbstractArrow AgeableMob Animal AttackEntityCallback AttackEntityEvent AttributeSupplier Attributes "
    "AvoidEntityGoal AxeItem BiomeModifications BiomeSelectors Block BlockBehaviour BlockItem BlockPos "
    "BlockPosArgument BlockRenderLayerMap BlockState BlockStateArgument BoolArgumentType Boolean BreakEvent "
    "BreedGoal BuildCreativeModeTabContentsEvent BuiltInRegistries Class ClientModInitializer Collection "
    "CommandBuildContext CommandContext CommandDispatcher CommandRegistrationCallback CommandSourceStack "
    "CommandSyntaxException Commands Component Consumables CreativeModeTab CreativeModeTabs DamageSource "
    "DataComponents DeferredBlock DeferredHolder DeferredItem DeferredRegister DeferredSpawnEggItem Dist Double "
    "EatBlockGoal Entity EntityArgument EntityAttributeCreationEvent EntityJoinLevelEvent EntityPlaceEvent "
    "EntityRendererProvider EntityRendererRegistry EntityRenderersEvent EntitySpawnReason EntityType EquipmentSlot "
    "Event EventPriority Exception FMLEnvironment FMLJavaModLoadingContext FabricDefaultAttributeRegistry "
    "FabricItemGroup FabricLoader Files Float FloatArgumentType FloatGoal FlyingMob FollowParentGoal FoodProperties "
    "ForgeConfigSpec ForgeRegistries ForgeSpawnEggItem GenerationStep GsonBuilder Heightmap HoeItem HumanoidArm "
    "HumanoidModel HumanoidRenderState HurtByTargetGoal IEventBus IOException Ingredient Integer "
    "IntegerArgumentType InteractionResult Item ItemArgument ItemGroupEvents ItemStack Items Iterable JsonObject "
    "JsonParser LeapAtTargetGoal Level LevelTickEvent List LivingDeathEvent LivingEntity LivingEntityRenderer Load "
    "LogUtils Logger LookAtPlayerGoal MapColor Math MeleeAttackGoal MinecraftForge Mob MobCategory MobRenderer Mod "
    "ModConfig ModConfigSpec ModContainer ModInitializer ModLoadingContext ModelLayers Monster "
    "NearestAttackableTargetGoal NeoForge Object Override PanicGoal Path PathfinderMob PickaxeItem Player "
    "PlayerBlockBreakEvents PlayerLoggedInEvent PlayerLoggedOutEvent PlayerRespawnEvent Post ProjectileUtil "
    "QuiltLoader RandomLookAroundGoal RangedAttackGoal RangedAttackMob Reader RegisterCommandsEvent "
    "RegisterSpawnPlacementsEvent Registries Registry RegistryObject RenderType ResourceKey ResourceLocation "
    "RightClickBlock Runtime RuntimeException ServerEntityEvents ServerLevel ServerLifecycleEvents "
    "ServerLivingEntityEvents ServerPlayConnectionEvents ServerPlayer ServerPlayerEvents ServerStartedEvent "
    "ServerStartingEvent ServerStoppingEvent ServerTickEvents ServerWorldEvents ShovelItem SoundEvent SoundType "
    "SpawnEggItem SpawnPlacementRegisterEvent SpawnPlacementTypes SpawnPlacements String StringArgumentType "
    "SubscribeEvent SuppressWarnings SwordItem System TagKey TamableAnimal TemptGoal TickEvent Tiers ToolMaterial "
    "UseBlockCallback Void WaterAnimal WaterAvoidingRandomStrollGoal"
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

    def close_block(self) -> JavaWriter:
        self._indent = max(0, self._indent - 1)
        self.line("}")
        return self

    def annotation(self, name: str) -> JavaWriter:
        return self.line(f"@{name}")

    def field(self, modifiers: str, type_name: str, name: str, value: str | None = None) -> JavaWriter:
        if value is not None:
            return self.line(f"{modifiers} {type_name} {name} = {value};")
        return self.line(f"{modifiers} {type_name} {name};")

    def comment(self, text: str) -> JavaWriter:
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
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def to_pascal_case(snake: str) -> str:
    """Convert snake_case to PascalCase."""
    return "".join(word.capitalize() for word in re.split(r"[\W_]+", snake))


def to_camel_case(snake: str) -> str:
    """Convert snake_case to camelCase."""
    parts = snake.split("_")
    return parts[0] + "".join(word.capitalize() for word in parts[1:])
