"""Entity Java class code generation."""

from __future__ import annotations

from mcstudio.model.entity import EntityType, EntityBase, AIGoalType
from mcstudio.codegen.compat import DEFAULT_VERSION, McVersion
from mcstudio.codegen.java import JavaWriter

# Map EntityBase enum to Minecraft Java class names
_BASE_CLASS_MAP = {
    EntityBase.LIVING_ENTITY: ("LivingEntity", "net.minecraft.world.entity.LivingEntity"),
    EntityBase.MOB: ("Mob", "net.minecraft.world.entity.Mob"),
    EntityBase.PATH_FINDER_MOB: ("PathfinderMob", "net.minecraft.world.entity.PathfinderMob"),
    EntityBase.ANIMAL: ("Animal", "net.minecraft.world.entity.animal.Animal"),
    EntityBase.MONSTER: ("Monster", "net.minecraft.world.entity.monster.Monster"),
    EntityBase.WATER_ANIMAL: ("WaterAnimal", "net.minecraft.world.entity.animal.WaterAnimal"),
    EntityBase.FLYING_MOB: ("FlyingMob", "net.minecraft.world.entity.FlyingMob"),
    EntityBase.TAMABLE_ANIMAL: ("TamableAnimal", "net.minecraft.world.entity.TamableAnimal"),
}

# Map AIGoalType to Minecraft goal class names and imports
_GOAL_CLASS_MAP = {
    AIGoalType.FLOAT_SWIM: ("FloatGoal", "net.minecraft.world.entity.ai.goal.FloatGoal"),
    AIGoalType.MELEE_ATTACK: ("MeleeAttackGoal", "net.minecraft.world.entity.ai.goal.MeleeAttackGoal"),
    AIGoalType.RANGED_ATTACK: ("RangedAttackGoal", "net.minecraft.world.entity.ai.goal.RangedAttackGoal"),
    AIGoalType.WANDER_RANDOMLY: ("WaterAvoidingRandomStrollGoal", "net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal"),
    AIGoalType.LOOK_AT_PLAYER: ("LookAtPlayerGoal", "net.minecraft.world.entity.ai.goal.LookAtPlayerGoal"),
    AIGoalType.RANDOM_LOOK_AROUND: ("RandomLookAroundGoal", "net.minecraft.world.entity.ai.goal.RandomLookAroundGoal"),
    AIGoalType.FLEE_ENTITY: ("AvoidEntityGoal", "net.minecraft.world.entity.ai.goal.AvoidEntityGoal"),
    AIGoalType.PANIC: ("PanicGoal", "net.minecraft.world.entity.ai.goal.PanicGoal"),
    AIGoalType.BREED: ("BreedGoal", "net.minecraft.world.entity.ai.goal.BreedGoal"),
    AIGoalType.TEMPT: ("TemptGoal", "net.minecraft.world.entity.ai.goal.TemptGoal"),
    AIGoalType.FOLLOW_PARENT: ("FollowParentGoal", "net.minecraft.world.entity.ai.goal.FollowParentGoal"),
    AIGoalType.EAT_BLOCK: ("EatBlockGoal", "net.minecraft.world.entity.ai.goal.EatBlockGoal"),
    AIGoalType.LEAP_AT_TARGET: ("LeapAtTargetGoal", "net.minecraft.world.entity.ai.goal.LeapAtTargetGoal"),
    AIGoalType.HURT_BY_TARGET: ("HurtByTargetGoal", "net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal"),
    AIGoalType.NEAREST_ATTACKABLE_TARGET: ("NearestAttackableTargetGoal", "net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal"),
    AIGoalType.FOLLOW_OWNER: ("FollowOwnerGoal", "net.minecraft.world.entity.ai.goal.FollowOwnerGoal"),
    AIGoalType.SIT_WHEN_ORDERED: ("SitWhenOrderedToGoal", "net.minecraft.world.entity.ai.goal.SitWhenOrderedToGoal"),
    AIGoalType.OWNER_HURT_BY_TARGET: ("OwnerHurtByTargetGoal", "net.minecraft.world.entity.ai.goal.target.OwnerHurtByTargetGoal"),
    AIGoalType.OWNER_HURT_TARGET: ("OwnerHurtTargetGoal", "net.minecraft.world.entity.ai.goal.target.OwnerHurtTargetGoal"),
}

# Map attribute names to Minecraft Attributes constants
_ATTRIBUTE_MAP = {
    "max_health": "Attributes.MAX_HEALTH",
    "movement_speed": "Attributes.MOVEMENT_SPEED",
    "attack_damage": "Attributes.ATTACK_DAMAGE",
    "armor": "Attributes.ARMOR",
    "armor_toughness": "Attributes.ARMOR_TOUGHNESS",
    "knockback_resistance": "Attributes.KNOCKBACK_RESISTANCE",
    "follow_range": "Attributes.FOLLOW_RANGE",
    "attack_speed": "Attributes.ATTACK_SPEED",
    "attack_knockback": "Attributes.ATTACK_KNOCKBACK",
    "spawn_reinforcements": "Attributes.SPAWN_REINFORCEMENTS_CHANCE",
}


# What a goal's constructor accepts. Goals not listed work on any Mob.
_PATHFINDER_GOALS = {
    AIGoalType.MELEE_ATTACK, AIGoalType.WANDER_RANDOMLY, AIGoalType.FLEE_ENTITY, AIGoalType.PANIC,
    AIGoalType.TEMPT, AIGoalType.HURT_BY_TARGET,
}
_ANIMAL_GOALS = {AIGoalType.BREED, AIGoalType.FOLLOW_PARENT}
_OWNER_GOALS = {
    AIGoalType.FOLLOW_OWNER, AIGoalType.SIT_WHEN_ORDERED, AIGoalType.OWNER_HURT_BY_TARGET, AIGoalType.OWNER_HURT_TARGET,
}
_TARGET_GOALS = {
    AIGoalType.HURT_BY_TARGET, AIGoalType.NEAREST_ATTACKABLE_TARGET, AIGoalType.OWNER_HURT_BY_TARGET,
    AIGoalType.OWNER_HURT_TARGET,
}

_ANIMAL_BASES = {EntityBase.ANIMAL, EntityBase.TAMABLE_ANIMAL}
_NOT_PATHFINDERS = {EntityBase.MOB, EntityBase.FLYING_MOB, EntityBase.LIVING_ENTITY}


def is_mob(entity: EntityType) -> bool:
    """Spawn eggs, goals and natural spawning only exist for mobs."""
    return entity.base_class != EntityBase.LIVING_ENTITY


def _java_base(entity: EntityType) -> EntityBase:
    """A plain Mob can't take path-finding goals, so it is generated as a PathfinderMob when it has any."""
    if entity.base_class == EntityBase.MOB and any(g.goal_type in _PATHFINDER_GOALS for g in entity.goals):
        return EntityBase.PATH_FINDER_MOB
    return entity.base_class


def _has_spawn_limits(entity: EntityType) -> bool:
    rules = entity.spawn_rules
    return bool(is_mob(entity) and rules and (
        rules.blocks or any(v is not None for v in (rules.min_light, rules.max_light, rules.min_y, rules.max_y))
    ))


def spawn_placement(entity: EntityType, package: str) -> tuple[str, str, str]:
    """Where a mob may spawn: placement type, the class with the rule, and the rule method."""
    if _has_spawn_limits(entity):
        placement = "IN_WATER" if entity.base_class == EntityBase.WATER_ANIMAL else "ON_GROUND"
        return placement, f"{package}.{entity.java_class_name}", "checkSpawnRules"
    if entity.base_class == EntityBase.WATER_ANIMAL:
        return "IN_WATER", "net.minecraft.world.entity.animal.WaterAnimal", "checkSurfaceWaterAnimalSpawnRules"
    if entity.base_class == EntityBase.MONSTER:
        return "ON_GROUND", "net.minecraft.world.entity.monster.Monster", "checkMonsterSpawnRules"
    if entity.base_class in _ANIMAL_BASES:
        return "ON_GROUND", "net.minecraft.world.entity.animal.Animal", "checkAnimalSpawnRules"
    return "ON_GROUND", "net.minecraft.world.entity.Mob", "checkMobSpawnRules"


def _goal_fits(goal_type: AIGoalType, base: EntityBase) -> bool:
    if base == EntityBase.LIVING_ENTITY:
        return False
    if goal_type in _ANIMAL_GOALS:
        return base in _ANIMAL_BASES
    if goal_type in _OWNER_GOALS:
        return base == EntityBase.TAMABLE_ANIMAL
    return goal_type not in _PATHFINDER_GOALS or base not in _NOT_PATHFINDERS


def _food_item(entity: EntityType) -> str:
    """ID of what this animal eats, from its tempt goal, or wheat."""
    for goal in entity.goals:
        if goal.goal_type == AIGoalType.TEMPT and "item" in goal.params:
            return goal.params["item"]
    return "minecraft:wheat"


def _attribute_base(entity: EntityType, version: McVersion) -> tuple[str, str]:
    """Vanilla attribute builder to start from, and its import."""
    if not is_mob(entity):
        return "LivingEntity.createLivingAttributes()", "net.minecraft.world.entity.LivingEntity"
    if entity.base_class == EntityBase.MONSTER:
        return "Monster.createMonsterAttributes()", "net.minecraft.world.entity.monster.Monster"
    if entity.base_class in _ANIMAL_BASES and version.modern:
        return "Animal.createAnimalAttributes()", "net.minecraft.world.entity.animal.Animal"
    return "Mob.createMobAttributes()", "net.minecraft.world.entity.Mob"


def _needed_attributes(entity: EntityType, version: McVersion) -> list[tuple[str, float]]:
    """Attributes the goals read but the builder doesn't have. The game crashes on a missing one."""
    base, goals = _java_base(entity), {g.goal_type for g in entity.goals}
    own = {a.attribute for a in entity.attributes}
    needed = []
    if AIGoalType.MELEE_ATTACK in goals and _goal_fits(AIGoalType.MELEE_ATTACK, base) and base != EntityBase.MONSTER:
        needed.append(("attack_damage", 2.0))
    if version.modern and AIGoalType.TEMPT in goals and _goal_fits(AIGoalType.TEMPT, base) and base not in _ANIMAL_BASES:
        needed.append(("tempt_range", 10.0))
    return [(name, value) for name, value in needed if name not in own]


def default_attributes(entity: EntityType, version: McVersion = DEFAULT_VERSION) -> tuple[str, str | None]:
    """Expression for the attributes to register, and the import it needs. Every living entity needs them."""
    if entity.attributes or _needed_attributes(entity, version):
        return f"{entity.java_class_name}.createAttributes()", None
    return _attribute_base(entity, version)


def generate_entity_class(entity: EntityType, package: str, version: McVersion = DEFAULT_VERSION) -> str:
    """Generate a Java entity class extending the appropriate base class."""
    base = _java_base(entity)
    # Minecraft took its FlyingMob out in 1.21.6, and gave the ghast what was in it
    flies = base == EntityBase.FLYING_MOB and version.newer
    base_name, base_import = _BASE_CLASS_MAP[EntityBase.MOB if flies else base]
    cls_name = entity.java_class_name
    goals = sorted(entity.goals, key=lambda g: g.priority)
    if not entity.can_swim:
        goals = [g for g in goals if g.goal_type != AIGoalType.FLOAT_SWIM]
    ranged = any(g.goal_type == AIGoalType.RANGED_ATTACK and _goal_fits(g.goal_type, base) for g in goals)

    w = JavaWriter()
    w.set_package(package)
    w.add_import(base_import, "net.minecraft.world.entity.EntityType", "net.minecraft.world.level.Level")

    w.line()
    w.open_block(f"public class {cls_name} extends {base_name}" + (" implements RangedAttackMob" if ranged else ""))

    w.open_block(f"public {cls_name}(EntityType<? extends {base_name}> entityType, Level level)")
    w.line("super(entityType, level);")
    w.close_block()

    if goals and base != EntityBase.LIVING_ENTITY:
        w.line()
        w.annotation("Override")
        w.open_block("protected void registerGoals()")
        for goal in goals:
            name, goal_import = _GOAL_CLASS_MAP[goal.goal_type]
            if not _goal_fits(goal.goal_type, base):
                needs = "an Animal" if goal.goal_type in _ANIMAL_GOALS else "a PathfinderMob"
                needs = "a TamableAnimal" if goal.goal_type in _OWNER_GOALS else needs
                w.comment(f"{name} needs {needs}, so it is left out")
                continue
            w.add_import(goal_import)
            selector = "targetSelector" if goal.goal_type in _TARGET_GOALS else "goalSelector"
            expr = _goal_constructor(goal, version)
            if "LivingEntity.class" in expr:
                w.add_import("net.minecraft.world.entity.LivingEntity")
            if "target" in goal.params and "BuiltInRegistries." in expr:
                w.add_import(*version.lookup("ENTITY_TYPE", goal.params["target"])[1])
            if "Player.class" in expr:
                w.add_import("net.minecraft.world.entity.player.Player")
            if goal.goal_type == AIGoalType.TEMPT:
                w.add_import(*version.food_choice(goal.params.get("item", "minecraft:wheat"))[1])
            if "Ingredient." in expr:
                w.add_import("net.minecraft.world.item.crafting.Ingredient")
            w.line(f"this.{selector}.addGoal({goal.priority}, {expr});")
        w.close_block()

    attributes = [(a.attribute, a.value) for a in entity.attributes] + _needed_attributes(entity, version)
    if attributes:
        builder, builder_import = _attribute_base(entity, version)
        w.add_import(
            "net.minecraft.world.entity.ai.attributes.AttributeSupplier",
            "net.minecraft.world.entity.ai.attributes.Attributes",
            builder_import,
        )
        w.line()
        w.open_block("public static AttributeSupplier.Builder createAttributes()")
        for name, value in attributes:
            builder += f"\n            .add({_ATTRIBUTE_MAP.get(name, f'Attributes.{name.upper()}')}, {value})"
        w.line(f"return {builder};")
        w.close_block()

    if ranged:
        _write_ranged_attack(w, version)
    if base in _ANIMAL_BASES:
        _write_animal_methods(w, entity, version)
    if base == EntityBase.TAMABLE_ANIMAL:
        _write_taming(w, any(g.goal_type == AIGoalType.SIT_WHEN_ORDERED for g in goals))
    if _has_spawn_limits(entity):
        _write_spawn_rules(w, entity, base_name, version)
    if base == EntityBase.LIVING_ENTITY:
        _write_living_methods(w, version)
    if flies:
        _write_flying(w, version)
    _write_sounds(w, entity, base, version)

    w.close_block()
    return w.build()


def _write_flying(w: JavaWriter, version: McVersion) -> None:
    w.add_import(
        "net.minecraft.core.BlockPos", "net.minecraft.world.level.block.state.BlockState", "net.minecraft.world.phys.Vec3",
    )
    distance = "" if version.newest else "double distance, "
    for header, line in (
        (f"protected void checkFallDamage({distance}boolean onGround, BlockState state, BlockPos pos)", None),
        ("public void travel(Vec3 input)", "travelFlying(input, 0.02f);"),
        ("public boolean onClimbable()", "return false;"),
    ):
        w.line()
        w.annotation("Override")
        w.open_block(header)
        if line:
            w.line(line)
        w.close_block()


def _write_ranged_attack(w: JavaWriter, version: McVersion) -> None:
    w.add_import(
        "net.minecraft.world.entity.LivingEntity",
        "net.minecraft.world.entity.monster.RangedAttackMob",
        "net.minecraft.world.entity.projectile.AbstractArrow",
        "net.minecraft.world.entity.projectile.ProjectileUtil",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.item.Items",
    )
    weapon = ", null" if version.modern else ""
    w.line()
    w.annotation("Override")
    w.open_block("public void performRangedAttack(LivingEntity target, float power)")
    w.line(f"AbstractArrow arrow = ProjectileUtil.getMobArrow(this, new ItemStack(Items.ARROW), power{weapon});")
    w.line("double x = target.getX() - getX();")
    w.line("double y = target.getY(0.33) - arrow.getY();")
    w.line("double z = target.getZ() - getZ();")
    w.line("arrow.shoot(x, y + Math.sqrt(x * x + z * z) * 0.2, z, 1.6f, 8f);")
    w.line("level().addFreshEntity(arrow);")
    w.close_block()


def _write_animal_methods(w: JavaWriter, entity: EntityType, version: McVersion) -> None:
    food, food_imports = version.food_choice(_food_item(entity))
    w.add_import(
        *food_imports,
        "net.minecraft.server.level.ServerLevel",
        "net.minecraft.world.entity.AgeableMob",
        "net.minecraft.world.item.ItemStack",
    )
    reason = ""
    if version.modern:
        w.add_import("net.minecraft.world.entity.EntitySpawnReason")
        reason = ", EntitySpawnReason.BREEDING"
    w.line()
    w.annotation("Override")
    w.open_block("public boolean isFood(ItemStack stack)")
    w.line(f"return stack.is({food});")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public AgeableMob getBreedOffspring(ServerLevel level, AgeableMob partner)")
    w.line(f"return (AgeableMob) getType().create(level{reason});")
    w.close_block()


def _write_taming(w: JavaWriter, sits: bool) -> None:
    """Feeding it makes a player its owner, one time out of three, like a wolf."""
    w.add_import(
        "net.minecraft.world.InteractionHand",
        "net.minecraft.world.InteractionResult",
        "net.minecraft.world.entity.player.Player",
    )
    w.line()
    w.annotation("Override")
    w.open_block("public InteractionResult mobInteract(Player player, InteractionHand hand)")
    w.line("ItemStack stack = player.getItemInHand(hand);")
    w.open_block("if (!isTame() && isFood(stack))")
    w.open_block("if (!level().isClientSide)")
    w.line("if (!player.getAbilities().instabuild) stack.shrink(1);")
    w.line("boolean tamed = random.nextInt(3) == 0;")
    w.line("if (tamed) tame(player);")
    w.line("level().broadcastEntityEvent(this, (byte) (tamed ? 7 : 6)); // hearts or smoke")
    w.close_block()
    w.line("return InteractionResult.SUCCESS;")
    w.close_block()
    if sits:
        w.open_block("if (isTame() && isOwnedBy(player) && !isFood(stack))")
        w.line("if (!level().isClientSide) setOrderedToSit(!isOrderedToSit());")
        w.line("return InteractionResult.SUCCESS;")
        w.close_block()
    w.line("return super.mobInteract(player, hand);")
    w.close_block()


def _write_spawn_rules(w: JavaWriter, entity: EntityType, base_name: str, version: McVersion) -> None:
    """The mob's own light, block and height, and Minecraft's rules for whatever isn't given."""
    rules, base = entity.spawn_rules, entity.base_class
    reason = "EntitySpawnReason" if version.modern else "MobSpawnType"
    has_light, has_height = (any(v is not None for v in pair) for pair in (
        (rules.min_light, rules.max_light), (rules.min_y, rules.max_y),
    ))
    checks = []
    if base == EntityBase.WATER_ANIMAL:
        if has_height:
            w.add_import("net.minecraft.tags.FluidTags")
            checks.append("level.getFluidState(pos.below()).is(FluidTags.WATER)")
        else:
            checks.append("checkSurfaceWaterAnimalSpawnRules(type, level, reason, pos, random)")
    else:
        if base == EntityBase.MONSTER:
            w.add_import("net.minecraft.world.Difficulty")
            checks.append("level.getDifficulty() != Difficulty.PEACEFUL")
            if not has_light:
                checks.append("isDarkEnoughToSpawn(level, pos, random)")
        elif base in _ANIMAL_BASES and not has_light:
            checks.append("isBrightEnoughToSpawn(level, pos)")
        if not rules.blocks:
            if base in _ANIMAL_BASES:
                w.add_import("net.minecraft.tags.BlockTags")
                checks.append("level.getBlockState(pos.below()).is(BlockTags.ANIMALS_SPAWNABLE_ON)")
            else:
                checks.append("checkMobSpawnRules(type, level, reason, pos, random)")
    for limit, sign, value in (
        (rules.min_light, ">=", "level.getMaxLocalRawBrightness(pos)"), (rules.max_light, "<=", "level.getMaxLocalRawBrightness(pos)"),
        (rules.min_y, ">=", "pos.getY()"), (rules.max_y, "<=", "pos.getY()"),
    ):
        if limit is not None:
            checks.append(f"{value} {sign} {limit}")
    if rules.blocks:
        options = []
        for block in rules.blocks:
            if block.startswith("#"):
                expr = f"TagKey.create(Registries.BLOCK, {version.full_location(block[1:])})"
                w.add_import(
                    "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation",
                    "net.minecraft.tags.TagKey",
                )
            else:
                expr, imports = version.lookup("BLOCK", block)
                w.add_import(*imports)
            options.append(f"level.getBlockState(pos.below()).is({expr})")
        checks.append(options[0] if len(options) == 1 else f"({' || '.join(options)})")
    w.add_import(
        "net.minecraft.core.BlockPos", "net.minecraft.util.RandomSource", f"net.minecraft.world.entity.{reason}",
        "net.minecraft.world.level.ServerLevelAccessor",
    )
    w.line()
    w.open_block(
        f"public static boolean checkSpawnRules(EntityType<? extends {base_name}> type, ServerLevelAccessor level, "
        f"{reason} reason, BlockPos pos, RandomSource random)"
    )
    w.line("return " + "\n            && ".join(checks) + ";")
    w.close_block()


def _write_living_methods(w: JavaWriter, version: McVersion) -> None:
    """LivingEntity leaves equipment abstract. This one carries nothing."""
    w.add_import(
        *(() if version.newer else ("java.util.List",)),
        "net.minecraft.world.entity.EquipmentSlot",
        "net.minecraft.world.entity.HumanoidArm",
        "net.minecraft.world.item.ItemStack",
    )
    for signature, body in (
        *(() if version.newer else (("Iterable<ItemStack> getArmorSlots()", "return List.of();"),)),
        ("ItemStack getItemBySlot(EquipmentSlot slot)", "return ItemStack.EMPTY;"),
        ("void setItemSlot(EquipmentSlot slot, ItemStack stack)", None),
        ("HumanoidArm getMainArm()", "return HumanoidArm.RIGHT;"),
    ):
        w.line()
        w.annotation("Override")
        w.open_block(f"public {signature}")
        if body:
            w.line(body)
        w.close_block()


def _write_sounds(w: JavaWriter, entity: EntityType, base: EntityBase, version: McVersion) -> None:
    for sound, method in (
        # Only a Mob makes noise on its own
        (None if base == EntityBase.LIVING_ENTITY else entity.ambient_sound, "getAmbientSound()"),
        (entity.hurt_sound, "getHurtSound(DamageSource source)"),
        (entity.death_sound, "getDeathSound()"),
    ):
        if not sound:
            continue
        expr, imports = version.lookup("SOUND_EVENT", sound)
        w.add_import(*imports, "net.minecraft.sounds.SoundEvent")
        if "DamageSource" in method:
            w.add_import("net.minecraft.world.damagesource.DamageSource")
        w.line()
        w.annotation("Override")
        w.open_block(f"protected SoundEvent {method}")
        w.line(f"return {expr};")
        w.close_block()


def _goal_constructor(goal, version: McVersion = DEFAULT_VERSION) -> str:
    """Generate a goal constructor expression."""
    name, _ = _GOAL_CLASS_MAP[goal.goal_type]
    params = goal.params
    speed = params.get("speed", 1.0)
    target = params.get("target", "minecraft:player")
    is_target = f"target.getType() == {_entity_type(target, version)}"
    args = {
        AIGoalType.FOLLOW_OWNER: f", {speed}, {params.get('start', 10.0)}f, {params.get('stop', 2.0)}f"
                                 + ("" if version.modern else ", false"),
        AIGoalType.MELEE_ATTACK: f", {speed}, true",
        AIGoalType.WANDER_RANDOMLY: f", {speed}",
        AIGoalType.LOOK_AT_PLAYER: f", Player.class, {params.get('distance', 8.0)}f",
        AIGoalType.PANIC: f", {speed}",
        AIGoalType.BREED: f", {speed}",
        AIGoalType.FOLLOW_PARENT: f", {speed}",
        AIGoalType.LEAP_AT_TARGET: f", {params.get('motion_y', 0.4)}f",
        AIGoalType.NEAREST_ATTACKABLE_TARGET: ", Player.class, true",
        AIGoalType.FLEE_ENTITY: f", Player.class, {params.get('distance', 6.0)}f, {speed}, {speed * 1.5}",
        AIGoalType.RANGED_ATTACK: f", {speed}, {params.get('interval', 20)}, {params.get('range', 15.0)}f",
    }.get(goal.goal_type, "")
    if target not in ("player", "minecraft:player"):
        if goal.goal_type == AIGoalType.NEAREST_ATTACKABLE_TARGET:
            names = "(target, level)" if version.modern else "target"
            args = f", LivingEntity.class, 10, true, false, {names} -> {is_target}"
        elif goal.goal_type == AIGoalType.FLEE_ENTITY:
            args = f", LivingEntity.class, target -> {is_target}{args.removeprefix(', Player.class')}, target -> true"
    if goal.goal_type == AIGoalType.TEMPT:
        item, _ = version.food_choice(params.get("item", "minecraft:wheat"))
        food = f"stack -> stack.is({item})" if version.modern else f"Ingredient.of({item})"
        args = f", {speed}, {food}, false"
    generic = "<>" if "LivingEntity.class" in args else ""
    return f"new {name}{generic}(this{args})"


def _entity_type(entity_id: str, version: McVersion) -> str:
    namespace, _, path = entity_id.rpartition(":")
    if namespace in ("", "minecraft"):
        return f"EntityType.{path.upper()}"
    return version.lookup("ENTITY_TYPE", entity_id)[0]


def generate_entity_renderer(
    entity: EntityType, package: str, mod_class: str, version: McVersion = DEFAULT_VERSION,
) -> str:
    """Generate a renderer that draws the entity with the vanilla humanoid model."""
    cls_name = entity.java_class_name
    parent = "MobRenderer" if is_mob(entity) else "LivingEntityRenderer"
    if version.modern:
        generics, argument = f"{cls_name}, HumanoidRenderState, HumanoidModel<HumanoidRenderState>", "HumanoidRenderState state"
    else:
        generics, argument = f"{cls_name}, HumanoidModel<{cls_name}>", f"{cls_name} entity"

    w = JavaWriter()
    w.set_package(package + ".client")
    w.add_import(
        "net.minecraft.client.model.HumanoidModel",
        "net.minecraft.client.model.geom.ModelLayers",
        "net.minecraft.client.renderer.entity.EntityRendererProvider",
        f"net.minecraft.client.renderer.entity.{parent}",
        "net.minecraft.resources.ResourceLocation",
        f"{package}.{cls_name}",
        f"{package}.{mod_class}",
    )
    w.line()
    w.comment(f"Draws {cls_name} with the vanilla humanoid model. Swap in your own model here")
    w.open_block(f"public class {cls_name}Renderer extends {parent}<{generics}>")
    texture = version.location(f"{mod_class}.MOD_ID", f"textures/entity/{entity.entity_id}.png")
    w.field("private static final", "ResourceLocation", "TEXTURE", texture)

    w.line()
    w.open_block(f"public {cls_name}Renderer(EntityRendererProvider.Context context)")
    w.line("super(context, new HumanoidModel<>(context.bakeLayer(ModelLayers.ZOMBIE)), 0.5f);")
    w.close_block()

    if version.modern:
        w.add_import("net.minecraft.client.renderer.entity.state.HumanoidRenderState")
        w.line()
        w.annotation("Override")
        w.open_block("public HumanoidRenderState createRenderState()")
        w.line("return new HumanoidRenderState();")
        w.close_block()

    w.line()
    w.annotation("Override")
    w.open_block(f"public ResourceLocation getTextureLocation({argument})")
    w.line("return TEXTURE;")
    w.close_block()

    w.close_block()
    return w.build()
