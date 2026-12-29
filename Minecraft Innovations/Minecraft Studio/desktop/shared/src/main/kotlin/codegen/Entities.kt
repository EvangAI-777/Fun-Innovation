package mcstudio.codegen

import mcstudio.model.*

// Entity Java class code generation.

// Map EntityBase enum to Minecraft Java class names
private val BASE_CLASS_MAP = mapOf(
    EntityBase.LIVING_ENTITY to Pair("LivingEntity", "net.minecraft.world.entity.LivingEntity"),
    EntityBase.MOB to Pair("Mob", "net.minecraft.world.entity.Mob"),
    EntityBase.PATH_FINDER_MOB to Pair("PathfinderMob", "net.minecraft.world.entity.PathfinderMob"),
    EntityBase.ANIMAL to Pair("Animal", "net.minecraft.world.entity.animal.Animal"),
    EntityBase.MONSTER to Pair("Monster", "net.minecraft.world.entity.monster.Monster"),
    EntityBase.WATER_ANIMAL to Pair("WaterAnimal", "net.minecraft.world.entity.animal.WaterAnimal"),
    EntityBase.FLYING_MOB to Pair("FlyingMob", "net.minecraft.world.entity.FlyingMob"),
    EntityBase.TAMABLE_ANIMAL to Pair("TamableAnimal", "net.minecraft.world.entity.TamableAnimal"),
)
// Map AIGoalType to Minecraft goal class names and imports
private val GOAL_CLASS_MAP = mapOf(
    AIGoalType.FLOAT_SWIM to Pair("FloatGoal", "net.minecraft.world.entity.ai.goal.FloatGoal"),
    AIGoalType.MELEE_ATTACK to Pair("MeleeAttackGoal", "net.minecraft.world.entity.ai.goal.MeleeAttackGoal"),
    AIGoalType.RANGED_ATTACK to Pair("RangedAttackGoal", "net.minecraft.world.entity.ai.goal.RangedAttackGoal"),
    AIGoalType.WANDER_RANDOMLY to Pair("WaterAvoidingRandomStrollGoal", "net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal"),
    AIGoalType.LOOK_AT_PLAYER to Pair("LookAtPlayerGoal", "net.minecraft.world.entity.ai.goal.LookAtPlayerGoal"),
    AIGoalType.RANDOM_LOOK_AROUND to Pair("RandomLookAroundGoal", "net.minecraft.world.entity.ai.goal.RandomLookAroundGoal"),
    AIGoalType.FLEE_ENTITY to Pair("AvoidEntityGoal", "net.minecraft.world.entity.ai.goal.AvoidEntityGoal"),
    AIGoalType.PANIC to Pair("PanicGoal", "net.minecraft.world.entity.ai.goal.PanicGoal"),
    AIGoalType.BREED to Pair("BreedGoal", "net.minecraft.world.entity.ai.goal.BreedGoal"),
    AIGoalType.TEMPT to Pair("TemptGoal", "net.minecraft.world.entity.ai.goal.TemptGoal"),
    AIGoalType.FOLLOW_PARENT to Pair("FollowParentGoal", "net.minecraft.world.entity.ai.goal.FollowParentGoal"),
    AIGoalType.EAT_BLOCK to Pair("EatBlockGoal", "net.minecraft.world.entity.ai.goal.EatBlockGoal"),
    AIGoalType.LEAP_AT_TARGET to Pair("LeapAtTargetGoal", "net.minecraft.world.entity.ai.goal.LeapAtTargetGoal"),
    AIGoalType.HURT_BY_TARGET to Pair("HurtByTargetGoal", "net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal"),
    AIGoalType.NEAREST_ATTACKABLE_TARGET to Pair(
        "NearestAttackableTargetGoal", "net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal",
    ),
    AIGoalType.FOLLOW_OWNER to Pair("FollowOwnerGoal", "net.minecraft.world.entity.ai.goal.FollowOwnerGoal"),
    AIGoalType.SIT_WHEN_ORDERED to Pair("SitWhenOrderedToGoal", "net.minecraft.world.entity.ai.goal.SitWhenOrderedToGoal"),
    AIGoalType.OWNER_HURT_BY_TARGET to Pair("OwnerHurtByTargetGoal", "net.minecraft.world.entity.ai.goal.target.OwnerHurtByTargetGoal"),
    AIGoalType.OWNER_HURT_TARGET to Pair("OwnerHurtTargetGoal", "net.minecraft.world.entity.ai.goal.target.OwnerHurtTargetGoal"),
)
// Map attribute names to Minecraft Attributes constants
private val ATTRIBUTE_MAP = mapOf(
    "max_health" to "Attributes.MAX_HEALTH", "movement_speed" to "Attributes.MOVEMENT_SPEED",
    "attack_damage" to "Attributes.ATTACK_DAMAGE", "armor" to "Attributes.ARMOR", "armor_toughness" to "Attributes.ARMOR_TOUGHNESS",
    "knockback_resistance" to "Attributes.KNOCKBACK_RESISTANCE", "follow_range" to "Attributes.FOLLOW_RANGE",
    "attack_speed" to "Attributes.ATTACK_SPEED", "attack_knockback" to "Attributes.ATTACK_KNOCKBACK",
    "spawn_reinforcements" to "Attributes.SPAWN_REINFORCEMENTS_CHANCE",
)
// What a goal's constructor accepts. Goals not listed work on any Mob.
private val PATHFINDER_GOALS = setOf(
    AIGoalType.MELEE_ATTACK, AIGoalType.WANDER_RANDOMLY, AIGoalType.FLEE_ENTITY, AIGoalType.PANIC, AIGoalType.TEMPT,
    AIGoalType.HURT_BY_TARGET,
)
private val ANIMAL_GOALS = setOf(AIGoalType.BREED, AIGoalType.FOLLOW_PARENT)
private val OWNER_GOALS = setOf(AIGoalType.FOLLOW_OWNER, AIGoalType.SIT_WHEN_ORDERED, AIGoalType.OWNER_HURT_BY_TARGET, AIGoalType.OWNER_HURT_TARGET)
private val TARGET_GOALS = setOf(
    AIGoalType.HURT_BY_TARGET, AIGoalType.NEAREST_ATTACKABLE_TARGET, AIGoalType.OWNER_HURT_BY_TARGET, AIGoalType.OWNER_HURT_TARGET,
)
private val ANIMAL_BASES = setOf(EntityBase.ANIMAL, EntityBase.TAMABLE_ANIMAL)
private val NOT_PATHFINDERS = setOf(EntityBase.MOB, EntityBase.FLYING_MOB, EntityBase.LIVING_ENTITY)

/** Spawn eggs, goals and natural spawning only exist for mobs. */
fun isMob(entity: EntityType): Boolean = entity.baseClass != EntityBase.LIVING_ENTITY

/** A plain Mob can't take path-finding goals, so it is generated as a PathfinderMob when it has any. */
private fun javaBase(entity: EntityType): EntityBase {
    if (entity.baseClass == EntityBase.MOB && entity.goals.any { it.goalType in PATHFINDER_GOALS }) return EntityBase.PATH_FINDER_MOB
    return entity.baseClass
}

private fun hasSpawnLimits(entity: EntityType): Boolean {
    val rules = entity.spawnRules
    return isMob(entity) && rules != null && (
        rules.blocks.isNotEmpty() || listOf(rules.minLight, rules.maxLight, rules.minY, rules.maxY).any { it != null }
    )
}

/** Where a mob may spawn: placement type, the class with the rule, and the rule method. */
fun spawnPlacement(entity: EntityType, pkg: String): Triple<String, String, String> {
    if (hasSpawnLimits(entity)) {
        val placement = if (entity.baseClass == EntityBase.WATER_ANIMAL) "IN_WATER" else "ON_GROUND"
        return Triple(placement, "$pkg.${entity.javaClassName}", "checkSpawnRules")
    }
    if (entity.baseClass == EntityBase.WATER_ANIMAL) {
        return Triple("IN_WATER", "net.minecraft.world.entity.animal.WaterAnimal", "checkSurfaceWaterAnimalSpawnRules")
    }
    if (entity.baseClass == EntityBase.MONSTER) {
        return Triple("ON_GROUND", "net.minecraft.world.entity.monster.Monster", "checkMonsterSpawnRules")
    }
    if (entity.baseClass in ANIMAL_BASES) return Triple("ON_GROUND", "net.minecraft.world.entity.animal.Animal", "checkAnimalSpawnRules")
    return Triple("ON_GROUND", "net.minecraft.world.entity.Mob", "checkMobSpawnRules")
}

private fun goalFits(goalType: AIGoalType, base: EntityBase): Boolean {
    if (base == EntityBase.LIVING_ENTITY) return false
    if (goalType in ANIMAL_GOALS) return base in ANIMAL_BASES
    if (goalType in OWNER_GOALS) return base == EntityBase.TAMABLE_ANIMAL
    return goalType !in PATHFINDER_GOALS || base !in NOT_PATHFINDERS
}

/** ID of what this animal eats, from its tempt goal, or wheat. */
private fun foodItem(entity: EntityType): String {
    for (goal in entity.goals) {
        if (goal.goalType == AIGoalType.TEMPT && "item" in goal.params) return plain(goal.params["item"])
    }
    return "minecraft:wheat"
}

/** Vanilla attribute builder to start from, and its import. */
private fun attributeBase(entity: EntityType, version: McVersion): Pair<String, String> {
    if (!isMob(entity)) return "LivingEntity.createLivingAttributes()" to "net.minecraft.world.entity.LivingEntity"
    if (entity.baseClass == EntityBase.MONSTER) return "Monster.createMonsterAttributes()" to "net.minecraft.world.entity.monster.Monster"
    if (entity.baseClass in ANIMAL_BASES && version.modern) {
        return "Animal.createAnimalAttributes()" to "net.minecraft.world.entity.animal.Animal"
    }
    return "Mob.createMobAttributes()" to "net.minecraft.world.entity.Mob"
}

/** Attributes the goals read but the builder doesn't have. The game crashes on a missing one. */
private fun neededAttributes(entity: EntityType, version: McVersion): List<Pair<String, Number>> {
    val base = javaBase(entity)
    val goals = entity.goals.map { it.goalType }.toSet()
    val own = entity.attributes.map { it.attribute }.toSet()
    val needed = mutableListOf<Pair<String, Number>>()
    if (AIGoalType.MELEE_ATTACK in goals && goalFits(AIGoalType.MELEE_ATTACK, base) && base != EntityBase.MONSTER) {
        needed.add("attack_damage" to 2.0)
    }
    if (version.modern && AIGoalType.TEMPT in goals && goalFits(AIGoalType.TEMPT, base) && base !in ANIMAL_BASES) {
        needed.add("tempt_range" to 10.0)
    }
    return needed.filter { it.first !in own }
}

/** Expression for the attributes to register, and the import it needs. Every living entity needs them. */
fun defaultAttributes(entity: EntityType, version: McVersion = DEFAULT_VERSION): Pair<String, String?> {
    if (entity.attributes.isNotEmpty() || neededAttributes(entity, version).isNotEmpty()) {
        return "${entity.javaClassName}.createAttributes()" to null
    }
    return attributeBase(entity, version)
}

/** Generate a Java entity class extending the appropriate base class. */
fun generateEntityClass(entity: EntityType, pkg: String, version: McVersion = DEFAULT_VERSION): String {
    val base = javaBase(entity)
    // Minecraft took its FlyingMob out in 1.21.6, and gave the ghast what was in it
    val flies = base == EntityBase.FLYING_MOB && version.newer
    val (baseName, baseImport) = BASE_CLASS_MAP.getValue(if (flies) EntityBase.MOB else base)
    val clsName = entity.javaClassName
    var goals = entity.goals.sortedBy { it.priority }
    if (!entity.canSwim) goals = goals.filter { it.goalType != AIGoalType.FLOAT_SWIM }
    val ranged = goals.any { it.goalType == AIGoalType.RANGED_ATTACK && goalFits(it.goalType, base) }
    val w = JavaWriter(pkg)
    w.addImport(baseImport, "net.minecraft.world.entity.EntityType", "net.minecraft.world.level.Level")
    w.line()
    w.block("public class $clsName extends $baseName" + (if (ranged) " implements RangedAttackMob" else "")) {
        w.block("public $clsName(EntityType<? extends $baseName> entityType, Level level)") {
            w.line("super(entityType, level);")
        }
        if (goals.isNotEmpty() && base != EntityBase.LIVING_ENTITY) {
            w.line()
            w.annotation("Override")
            w.block("protected void registerGoals()") {
                for (goal in goals) {
                    val (name, goalImport) = GOAL_CLASS_MAP.getValue(goal.goalType)
                    if (!goalFits(goal.goalType, base)) {
                        val needs = when (goal.goalType) {
                            in OWNER_GOALS -> "a TamableAnimal"
                            in ANIMAL_GOALS -> "an Animal"
                            else -> "a PathfinderMob"
                        }
                        w.comment("$name needs $needs, so it is left out")
                        continue
                    }
                    w.addImport(goalImport)
                    val selector = if (goal.goalType in TARGET_GOALS) "targetSelector" else "goalSelector"
                    val expr = goalConstructor(goal, version)
                    if ("LivingEntity.class" in expr) w.addImport("net.minecraft.world.entity.LivingEntity")
                    if ("target" in goal.params && "BuiltInRegistries." in expr) {
                        w.addImports(version.lookup("ENTITY_TYPE", plain(goal.params["target"])).second)
                    }
                    if ("Player.class" in expr) w.addImport("net.minecraft.world.entity.player.Player")
                    if (goal.goalType == AIGoalType.TEMPT) w.addImports(version.foodChoice(plain(goal.params["item"] ?: "minecraft:wheat")).second)
                    if ("Ingredient." in expr) w.addImport("net.minecraft.world.item.crafting.Ingredient")
                    w.line("this.$selector.addGoal(${goal.priority}, $expr);")
                }
            }
        }
        val attributes = entity.attributes.map { it.attribute to it.value } + neededAttributes(entity, version)
        if (attributes.isNotEmpty()) {
            val (builder, builderImport) = attributeBase(entity, version)
            w.addImport(
                "net.minecraft.world.entity.ai.attributes.AttributeSupplier", "net.minecraft.world.entity.ai.attributes.Attributes",
                builderImport,
            )
            w.line()
            w.block("public static AttributeSupplier.Builder createAttributes()") {
                val added = attributes.joinToString("") { (name, value) ->
                    "\n            .add(${ATTRIBUTE_MAP[name] ?: "Attributes.${name.uppercase()}"}, ${value.shown})"
                }
                w.line("return $builder$added;")
            }
        }
        if (ranged) writeRangedAttack(w, version)
        if (base in ANIMAL_BASES) writeAnimalMethods(w, entity, version)
        if (base == EntityBase.TAMABLE_ANIMAL) writeTaming(w, goals.any { it.goalType == AIGoalType.SIT_WHEN_ORDERED })
        if (hasSpawnLimits(entity)) writeSpawnRules(w, entity, baseName, version)
        if (base == EntityBase.LIVING_ENTITY) writeLivingMethods(w, version)
        if (flies) writeFlying(w, version)
        writeSounds(w, entity, base, version)
    }
    return w.build()
}

private fun writeFlying(w: JavaWriter, version: McVersion) {
    w.addImport("net.minecraft.core.BlockPos", "net.minecraft.world.level.block.state.BlockState", "net.minecraft.world.phys.Vec3")
    val distance = if (version.newest) "" else "double distance, "
    for (
        (header, line) in listOf(
            "protected void checkFallDamage(${distance}boolean onGround, BlockState state, BlockPos pos)" to "",
            "public void travel(Vec3 input)" to "travelFlying(input, 0.02f);", "public boolean onClimbable()" to "return false;",
        )
    ) {
        w.line()
        w.annotation("Override")
        w.block(header) { if (line.isNotEmpty()) w.line(line) }
    }
}

private fun writeRangedAttack(w: JavaWriter, version: McVersion) {
    w.addImport(
        "net.minecraft.world.entity.LivingEntity", "net.minecraft.world.entity.monster.RangedAttackMob",
        "net.minecraft.world.entity.projectile.AbstractArrow", "net.minecraft.world.entity.projectile.ProjectileUtil",
        "net.minecraft.world.item.ItemStack", "net.minecraft.world.item.Items",
    )
    val weapon = if (version.modern) ", null" else ""
    w.line()
    w.annotation("Override")
    w.block("public void performRangedAttack(LivingEntity target, float power)") {
        w.line("AbstractArrow arrow = ProjectileUtil.getMobArrow(this, new ItemStack(Items.ARROW), power$weapon);")
        w.line("double x = target.getX() - getX();")
        w.line("double y = target.getY(0.33) - arrow.getY();")
        w.line("double z = target.getZ() - getZ();")
        w.line("arrow.shoot(x, y + Math.sqrt(x * x + z * z) * 0.2, z, 1.6f, 8f);")
        w.line("level().addFreshEntity(arrow);")
    }
}

private fun writeAnimalMethods(w: JavaWriter, entity: EntityType, version: McVersion) {
    val (food, foodImports) = version.foodChoice(foodItem(entity))
    w.addImports(foodImports)
    w.addImport(
        "net.minecraft.server.level.ServerLevel", "net.minecraft.world.entity.AgeableMob",
        "net.minecraft.world.item.ItemStack",
    )
    var reason = ""
    if (version.modern) {
        w.addImport("net.minecraft.world.entity.EntitySpawnReason")
        reason = ", EntitySpawnReason.BREEDING"
    }
    w.line()
    w.annotation("Override")
    w.block("public boolean isFood(ItemStack stack)") {
        w.line("return stack.is($food);")
    }
    w.line()
    w.annotation("Override")
    w.block("public AgeableMob getBreedOffspring(ServerLevel level, AgeableMob partner)") {
        w.line("return (AgeableMob) getType().create(level$reason);")
    }
}

/** Feeding it makes a player its owner, one time out of three, like a wolf. */
private fun writeTaming(w: JavaWriter, sits: Boolean) {
    w.addImport("net.minecraft.world.InteractionHand", "net.minecraft.world.InteractionResult", "net.minecraft.world.entity.player.Player")
    w.line()
    w.annotation("Override")
    w.block("public InteractionResult mobInteract(Player player, InteractionHand hand)") {
        w.line("ItemStack stack = player.getItemInHand(hand);")
        w.block("if (!isTame() && isFood(stack))") {
            w.block("if (!level().isClientSide)") {
                w.line("if (!player.getAbilities().instabuild) stack.shrink(1);")
                w.line("boolean tamed = random.nextInt(3) == 0;")
                w.line("if (tamed) tame(player);")
                w.line("level().broadcastEntityEvent(this, (byte) (tamed ? 7 : 6)); // hearts or smoke")
            }
            w.line("return InteractionResult.SUCCESS;")
        }
        if (sits) {
            w.block("if (isTame() && isOwnedBy(player) && !isFood(stack))") {
                w.line("if (!level().isClientSide) setOrderedToSit(!isOrderedToSit());")
                w.line("return InteractionResult.SUCCESS;")
            }
        }
        w.line("return super.mobInteract(player, hand);")
    }
}

/** The mob's own light, block and height, and Minecraft's rules for whatever isn't given. */
private fun writeSpawnRules(w: JavaWriter, entity: EntityType, baseName: String, version: McVersion) {
    val rules = entity.spawnRules!!
    val base = entity.baseClass
    val reason = if (version.modern) "EntitySpawnReason" else "MobSpawnType"
    val hasLight = rules.minLight != null || rules.maxLight != null
    val hasHeight = rules.minY != null || rules.maxY != null
    val checks = mutableListOf<String>()
    if (base == EntityBase.WATER_ANIMAL) {
        if (hasHeight) {
            w.addImport("net.minecraft.tags.FluidTags")
            checks.add("level.getFluidState(pos.below()).is(FluidTags.WATER)")
        } else {
            checks.add("checkSurfaceWaterAnimalSpawnRules(type, level, reason, pos, random)")
        }
    } else {
        if (base == EntityBase.MONSTER) {
            w.addImport("net.minecraft.world.Difficulty")
            checks.add("level.getDifficulty() != Difficulty.PEACEFUL")
            if (!hasLight) checks.add("isDarkEnoughToSpawn(level, pos, random)")
        } else if (base in ANIMAL_BASES && !hasLight) {
            checks.add("isBrightEnoughToSpawn(level, pos)")
        }
        if (rules.blocks.isEmpty()) {
            if (base in ANIMAL_BASES) {
                w.addImport("net.minecraft.tags.BlockTags")
                checks.add("level.getBlockState(pos.below()).is(BlockTags.ANIMALS_SPAWNABLE_ON)")
            } else {
                checks.add("checkMobSpawnRules(type, level, reason, pos, random)")
            }
        }
    }
    rules.minLight?.let { checks.add("level.getMaxLocalRawBrightness(pos) >= $it") }
    rules.maxLight?.let { checks.add("level.getMaxLocalRawBrightness(pos) <= $it") }
    rules.minY?.let { checks.add("pos.getY() >= $it") }
    rules.maxY?.let { checks.add("pos.getY() <= $it") }
    if (rules.blocks.isNotEmpty()) {
        val options = mutableListOf<String>()
        for (block in rules.blocks) {
            val expr = if (block.startsWith("#")) {
                w.addImport(
                    "net.minecraft.core.registries.Registries", "net.minecraft.resources.ResourceLocation", "net.minecraft.tags.TagKey",
                )
                "TagKey.create(Registries.BLOCK, ${version.fullLocation(block.drop(1))})"
            } else {
                version.lookup("BLOCK", block).let { (found, imports) ->
                    w.addImports(imports)
                    found
                }
            }
            options.add("level.getBlockState(pos.below()).is($expr)")
        }
        checks.add(if (options.size == 1) options[0] else "(${options.joinToString(" || ")})")
    }
    w.addImport(
        "net.minecraft.core.BlockPos", "net.minecraft.util.RandomSource", "net.minecraft.world.entity.$reason",
        "net.minecraft.world.level.ServerLevelAccessor",
    )
    w.line()
    w.block(
        "public static boolean checkSpawnRules(EntityType<? extends $baseName> type, ServerLevelAccessor level, $reason reason, BlockPos pos, RandomSource random)",
    ) {
        w.line("return " + checks.joinToString("\n            && ") + ";")
    }
}

/** LivingEntity leaves equipment abstract. This one carries nothing. */
private fun writeLivingMethods(w: JavaWriter, version: McVersion) {
    if (!version.newer) w.addImport("java.util.List")
    w.addImport(
        "net.minecraft.world.entity.EquipmentSlot", "net.minecraft.world.entity.HumanoidArm",
        "net.minecraft.world.item.ItemStack",
    )
    for (
        (signature, body) in listOfNotNull(
            ("Iterable<ItemStack> getArmorSlots()" to "return List.of();").takeIf { !version.newer },
            "ItemStack getItemBySlot(EquipmentSlot slot)" to "return ItemStack.EMPTY;",
            "void setItemSlot(EquipmentSlot slot, ItemStack stack)" to "", "HumanoidArm getMainArm()" to "return HumanoidArm.RIGHT;",
        )
    ) {
        w.line()
        w.annotation("Override")
        w.block("public $signature") {
            if (body.isNotEmpty()) w.line(body)
        }
    }
}

private fun writeSounds(w: JavaWriter, entity: EntityType, base: EntityBase, version: McVersion) {
    for (
        (sound, method) in listOf(
            (if (base == EntityBase.LIVING_ENTITY) null else entity.ambientSound) to "getAmbientSound()",
            entity.hurtSound to "getHurtSound(DamageSource source)", entity.deathSound to "getDeathSound()",
        )
    ) {
        // Only a Mob makes noise on its own
        if (sound.isNullOrEmpty()) continue
        val (expr, imports) = version.lookup("SOUND_EVENT", sound)
        w.addImports(imports)
        w.addImport("net.minecraft.sounds.SoundEvent")
        if ("DamageSource" in method) w.addImport("net.minecraft.world.damagesource.DamageSource")
        w.line()
        w.annotation("Override")
        w.block("protected SoundEvent $method") {
            w.line("return $expr;")
        }
    }
}

/** Generate a goal constructor expression. */
private fun goalConstructor(goal: AIGoal, version: McVersion = DEFAULT_VERSION): String {
    val (name, _) = GOAL_CLASS_MAP.getValue(goal.goalType)
    val params = goal.params
    fun param(name: String, usual: Any) = plain(params[name] ?: usual)
    val speed = param("speed", 1.0)
    val target = param("target", "minecraft:player")
    val isTarget = "target.getType() == ${entityType(target, version)}"
    var args = when (goal.goalType) {
        AIGoalType.FOLLOW_OWNER -> ", $speed, ${param("start", 10.0)}f, ${param("stop", 2.0)}f" + (if (version.modern) "" else ", false")
        AIGoalType.MELEE_ATTACK -> ", $speed, true"
        AIGoalType.WANDER_RANDOMLY, AIGoalType.PANIC, AIGoalType.BREED, AIGoalType.FOLLOW_PARENT -> ", $speed"
        AIGoalType.LOOK_AT_PLAYER -> ", Player.class, ${param("distance", 8.0)}f"
        AIGoalType.LEAP_AT_TARGET -> ", ${param("motion_y", 0.4)}f"
        AIGoalType.NEAREST_ATTACKABLE_TARGET -> ", Player.class, true"
        AIGoalType.FLEE_ENTITY -> ", Player.class, ${param("distance", 6.0)}f, $speed, ${(((params["speed"] ?: 1.0) as Number).d * 1.5).shown}"
        AIGoalType.RANGED_ATTACK -> ", $speed, ${param("interval", 20)}, ${param("range", 15.0)}f"
        else -> ""
    }
    if (target !in listOf("player", "minecraft:player")) {
        if (goal.goalType == AIGoalType.NEAREST_ATTACKABLE_TARGET) {
            val names = if (version.modern) "(target, level)" else "target"
            args = ", LivingEntity.class, 10, true, false, $names -> $isTarget"
        } else if (goal.goalType == AIGoalType.FLEE_ENTITY) {
            args = ", LivingEntity.class, target -> $isTarget${args.removePrefix(", Player.class")}, target -> true"
        }
    }
    if (goal.goalType == AIGoalType.TEMPT) {
        val (item, _) = version.foodChoice(param("item", "minecraft:wheat"))
        val food = if (version.modern) "stack -> stack.is($item)" else "Ingredient.of($item)"
        args = ", $speed, $food, false"
    }
    val generic = if ("LivingEntity.class" in args) "<>" else ""
    return "new $name$generic(this$args)"
}

private fun entityType(entityId: String, version: McVersion): String {
    val (namespace, path) = idParts(entityId)
    if (namespace in listOf("", "minecraft")) return "EntityType.${path.uppercase()}"
    return version.lookup("ENTITY_TYPE", entityId).first
}

/** Generate a renderer that draws the entity with the vanilla humanoid model. */
fun generateEntityRenderer(entity: EntityType, pkg: String, modClass: String, version: McVersion = DEFAULT_VERSION): String {
    val clsName = entity.javaClassName
    val parent = if (isMob(entity)) "MobRenderer" else "LivingEntityRenderer"
    val generics: String
    val argument: String
    if (version.modern) {
        generics = "$clsName, HumanoidRenderState, HumanoidModel<HumanoidRenderState>"
        argument = "HumanoidRenderState state"
    } else {
        generics = "$clsName, HumanoidModel<$clsName>"
        argument = "$clsName entity"
    }
    val w = JavaWriter(pkg + ".client")
    w.addImport(
        "net.minecraft.client.model.HumanoidModel", "net.minecraft.client.model.geom.ModelLayers",
        "net.minecraft.client.renderer.entity.EntityRendererProvider", "net.minecraft.client.renderer.entity.$parent",
        "net.minecraft.resources.ResourceLocation", "$pkg.$clsName", "$pkg.$modClass",
    )
    w.line()
    w.comment("Draws $clsName with the vanilla humanoid model. Swap in your own model here")
    w.block("public class ${clsName}Renderer extends $parent<$generics>") {
        val texture = version.location("$modClass.MOD_ID", "textures/entity/${entity.entityId}.png")
        w.field("private static final", "ResourceLocation", "TEXTURE", texture)
        w.line()
        w.block("public ${clsName}Renderer(EntityRendererProvider.Context context)") {
            w.line("super(context, new HumanoidModel<>(context.bakeLayer(ModelLayers.ZOMBIE)), 0.5f);")
        }
        if (version.modern) {
            w.addImport("net.minecraft.client.renderer.entity.state.HumanoidRenderState")
            w.line()
            w.annotation("Override")
            w.block("public HumanoidRenderState createRenderState()") {
                w.line("return new HumanoidRenderState();")
            }
        }
        w.line()
        w.annotation("Override")
        w.block("public ResourceLocation getTextureLocation($argument)") {
            w.line("return TEXTURE;")
        }
    }
    return w.build()
}

