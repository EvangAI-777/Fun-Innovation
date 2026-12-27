package com.fullmod.fullmod;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.gametest.framework.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.entity.animal.Animal;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.storage.loot.LootTable;
//IMPORTS

/** Runs inside a real server with the exported test mod loaded. build_exports.py fills in the marked parts. */
//ANNOTATIONS
public class ServerChecks {
    private static final List<String> PROBLEMS = new ArrayList<>();

    private static ResourceLocation id(String text) {
        return ResourceLocation.tryParse(text);
    }

    private static void check(boolean ok, String what) {
        if (!ok) PROBLEMS.add(what);
    }

    private static void checkFood(Animal mob, Item food) {
        check(mob.isFood(new ItemStack(food)) && !mob.isFood(new ItemStack(Items.WHEAT)), "food of " + mob.getType());
    }

    @GameTest(template = "/*TEMPLATE*/", timeoutTicks = 200)
    public /*STATIC*/ void exportedModWorks(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        MinecraftServer server = level.getServer();

        for (String block : new String[] {/*BLOCKS*/}) check(BuiltInRegistries.BLOCK.containsKey(id(block)), "block " + block);
        for (String item : new String[] {/*ITEMS*/}) check(BuiltInRegistries.ITEM.containsKey(id(item)), "item " + item);
        for (String recipe : new String[] {/*RECIPES*/}) check(/*HAS_RECIPE*/, "recipe " + recipe);
        for (String table : new String[] {/*LOOT*/}) check(/*LOOT_TABLE*/ != LootTable.EMPTY, "loot table " + table);
        for (String advancement : new String[] {/*ADVANCEMENTS*/}) check(/*ADVANCEMENT*/ != null, "advancement " + advancement);

        check(FullmodBlocks.MAGIC_ORE/*GET*/.defaultBlockState().is(BlockTags.NEEDS_IRON_TOOL), "block tag");
        check(FullmodBlocks.WOOD_BLOCK/*GET*/.defaultBlockState().is(BlockTags.MINEABLE_WITH_AXE), "mining tool from material");
        check(FullmodBlocks.ODD_TAGGED/*GET*/.defaultBlockState().is(BlockTags.MINEABLE_WITH_PICKAXE), "tool tag next to a custom one");
        check(new ItemStack(FullmodItems.MAGIC_PICKAXE/*GET*/).getMaxDamage() == 77, "tool durability");
        check(new ItemStack(FullmodItems.MAGIC_AXE/*GET*/).hasFoil(), "glint on a tool");
        check(new ItemStack(FullmodItems.STAR/*GET*/).hasFoil(), "glint on an item");
        check(FullmodConfig.MAX_RANGE/*GET*/ == 32 && FullmodConfig.OTHER_NAME/*GET*/.equals("x"), "config values");
        check(Files.exists(Path.of("config", "/*CONFIG_FILE*/")), "config file");

        for (String name : new String[] {/*MOBS*/}) {
            EntityType<?> type = EntityType.byString(name).orElse(null);
            check(type != null, "entity " + name);
            if (type == null) continue;
            Entity entity = type.create(level/*SPAWN_REASON*/);
            check(entity != null, "creating " + name);
            if (entity == null) continue;
            if (entity instanceof NibblerEntity mob) checkFood(mob, FullmodItems.STEAK_2/*GET*/);
            if (entity instanceof OreEaterEntity mob) checkFood(mob, FullmodBlocks.MAGIC_ORE/*GET*/.asItem());
            if (entity instanceof PlankEaterEntity mob) checkFood(mob, Items.OAK_PLANKS);
            BlockPos pos = helper.absolutePos(new BlockPos(2, 2, 2));
            entity.moveTo(pos.getX() + 0.5, pos.getY(), pos.getZ() + 0.5, 0, 0);
            check(level.addFreshEntity(entity), "spawning " + name);
        }

        // What the mod changes in vanilla biomes
        Biome plains = /*PLAINS*/;
        check(plains.getMobSettings().getMobs(MobCategory.MONSTER).unwrap().toString().contains("shadow_beast"), "natural spawning");
        check(/*OWN_BIOME*/.getMobSettings().getMobs(MobCategory.MONSTER).unwrap().stream()
            .filter(entry -> entry.toString().contains("shadow_beast")).count() == 1, "spawning once in the mod's own biome");
        check(plains.getMobSettings().getMobs(MobCategory.CREATURE).unwrap().toString().contains("nibbler"), "spawning in the whole Overworld");
        check(SpawnPlacements.getHeightmapType(/*PUDDLER*/) == Heightmap.Types.MOTION_BLOCKING_NO_LEAVES
            && /*PUDDLER_PLACEMENT*/, "spawn placement");
        for (String feature : new String[] {/*FEATURES*/}) {
            check(plains.getGenerationSettings().features().stream().flatMap(set -> set.stream())
                .anyMatch(holder -> holder.is(id(feature))), "feature in plains " + feature);
        }

        // The mod's own dimension, with its biomes and features
        ServerLevel own = server.getLevel(ResourceKey.create(Registries.DIMENSION, id("fullmod:fullmod")));
        check(own != null, "dimension");
        if (own != null) {
            int ores = 0;
            for (int x = 0; x < 32; x++) for (int z = 0; z < 32; z++) {
                own.getChunk(x >> 4, z >> 4);
                for (int y = -64; y < 100; y++) {
                    if (own.getBlockState(new BlockPos(x, y, z)).is(FullmodBlocks.MAGIC_ORE/*GET*/)) ores++;
                }
            }
            check(ores > 0, "ore in generated chunks");
            for (String biome : new String[] {/*BIOMES*/}) {
                check(own.findClosestBiome3d(holder -> holder.is(id(biome)), new BlockPos(0, 64, 0), 6400, 32, 64) != null,
                    "finding biome " + biome);
            }
            check(own.getBiome(new BlockPos(0, 64, 0)).is(key -> key.location().getNamespace().equals("fullmod")), "custom biome");
        }

        // Give the mobs time to tick their goals
        helper.runAfterDelay(60, () -> {
            if (!PROBLEMS.isEmpty()) helper.fail("Missing or wrong: " + String.join("; ", PROBLEMS));
            Fullmod.LOGGER.info("SERVER CHECKS PASSED");
            helper.succeed();
        });
    }
}
