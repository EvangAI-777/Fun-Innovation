package com.fullmod.fullmod;

import io.netty.buffer.Unpooled;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import com.mojang.brigadier.exceptions.CommandSyntaxException;

import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.gametest.framework.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.FriendlyByteBuf;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.ItemTags;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.entity.animal.Animal;
import net.minecraft.world.entity.animal.Chicken;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerLevelAccess;
import net.minecraft.world.inventory.CraftingMenu;
import net.minecraft.world.inventory.SmithingMenu;
import net.minecraft.world.inventory.StonecutterMenu;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.NoiseColumn;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.AbstractFurnaceBlockEntity;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BrewingStandBlockEntity;
import net.minecraft.world.level.block.entity.FurnaceBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.NoiseBasedChunkGenerator;
import net.minecraft.world.level.levelgen.RandomState;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import net.minecraft.world.level.levelgen.structure.PoolElementStructurePiece;
import net.minecraft.world.level.levelgen.structure.Structure;
import net.minecraft.world.level.levelgen.structure.StructureStart;
import net.minecraft.world.level.levelgen.structure.placement.RandomSpreadStructurePlacement;
import net.minecraft.world.level.storage.loot.LootParams;
import net.minecraft.world.level.storage.loot.LootTable;
import net.minecraft.world.level.storage.loot.parameters.LootContextParamSets;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.minecraft.world.phys.AABB;
//IMPORTS

/** Runs inside a real server with the exported test mod loaded. build_exports.py fills in the marked parts. */
//ANNOTATIONS
public class ServerChecks {
    private static final List<String> PROBLEMS = new ArrayList<>();
    private static final StringBuilder SAID = new StringBuilder();

    private static ResourceLocation id(String text) {
        return ResourceLocation.tryParse(text);
    }

    private static void check(boolean ok, String what) {
        if (!ok) PROBLEMS.add(what);
    }

    private static void checkFood(Animal mob, Item food) {
        check(mob.isFood(new ItemStack(food)) && !mob.isFood(new ItemStack(Items.WHEAT)), "food of " + mob.getType());
    }

    /** Runs a command. Returns what it returned, or -1 if it failed, and leaves what it said in SAID. */
    private static int run(ServerLevel level, int permission, String command) {
        SAID.setLength(0);
        CommandSource listener = new CommandSource() {
            @Override public void sendSystemMessage(Component message) { SAID.append(message.getString()); }
            @Override public boolean acceptsSuccess() { return true; }
            @Override public boolean acceptsFailure() { return true; }
            @Override public boolean shouldInformAdmins() { return false; }
        };
        CommandSourceStack source = level.getServer().createCommandSourceStack().withSource(listener).withPermission(permission);
        try {
            return level.getServer().getCommands().getDispatcher().execute(command, source);
        } catch (CommandSyntaxException error) {
            return -1;
        }
    }

    private static void checkReply(ServerLevel level, String command, String reply) {
        check(run(level, 0, command) == 1 && SAID.toString().equals(reply), "/" + command + " said " + SAID);
    }

    private static void checkCommands(ServerLevel level) {
        checkReply(level, "fulltest word hi", "word is hi! {nothing}");
        checkReply(level, "ft string \"a b\"", "string is a b! {nothing}");
        checkReply(level, "ft text a b c", "text is a b c! {nothing}");
        checkReply(level, "ft integer -3", "integer is -3! {nothing}");
        checkReply(level, "ft decimal 1.5", "decimal is 1.5! {nothing}");
        checkReply(level, "ft boolean true", "boolean is true! {nothing}");
        checkReply(level, "ft item minecraft:stick", "item is Stick! {nothing}");
        checkReply(level, "ft block minecraft:oak_log[axis=x]", "block is Oak Log! {nothing}");
        checkReply(level, "add", "Say what to add");
        check(run(level, 2, "add 2 40") == 42, "/add 2 40");
        check(run(level, 0, "add 2 40") == -1, "/add without permission");
        check(run(level, 2, "add 0 40") == -1 && run(level, 2, "add 1 101") == -1, "limits of /add");
        check(run(level, 0, "add 1 half-of 6") == 0 && run(level, 0, "add 1 half-of 0.5") == 1, "/add half-of");
    }

    private static ServerPlayer connectedPlayer(GameTestHelper helper) {
        /*CONNECTED_PLAYER*/
    }

    /** Spawning on the block that is given, and taming, obeying and hunting. */
    private static void checkHound(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos floor = helper.absolutePos(new BlockPos(1, 1, 2));
        level.setBlockAndUpdate(floor, Blocks.STONE.defaultBlockState());
        check(!spawns(FullmodEntities.GEM_HOUND/*GET*/, level, floor), "not spawning on stone");
        level.setBlockAndUpdate(floor, Blocks.OAK_PLANKS.defaultBlockState());
        check(spawns(FullmodEntities.GEM_HOUND/*GET*/, level, floor), "spawning on a block tag");
        level.setBlockAndUpdate(floor, FullmodBlocks.MAGIC_ORE/*GET*/.defaultBlockState());
        check(spawns(FullmodEntities.GEM_HOUND/*GET*/, level, floor), "spawning on the mod's own block");
        check(!spawns(FullmodEntities.DAY_FIEND/*GET*/, level, floor), "not spawning below min_y");

        GemHoundEntity hound = FullmodEntities.GEM_HOUND/*GET*/.create(level/*SPAWN_REASON*/);
        ServerPlayer player = connectedPlayer(helper);
        player.setGameMode(GameType.SURVIVAL);
        player.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(Items.WHEAT, 64));
        for (int i = 0; i < 64 && !hound.isTame(); i++) hound.mobInteract(player, InteractionHand.MAIN_HAND);
        check(hound.isTame() && hound.isOwnedBy(player), "taming");
        check(player.getMainHandItem().getCount() < 64, "taming costs food");
        player.setItemInHand(InteractionHand.MAIN_HAND, ItemStack.EMPTY);
        hound.mobInteract(player, InteractionHand.MAIN_HAND);
        check(hound.isOrderedToSit(), "sitting");
        hound.mobInteract(player, InteractionHand.MAIN_HAND);
        check(!hound.isOrderedToSit(), "standing up");

        // It hunts chickens, so give it one
        GemHoundEntity hunter = FullmodEntities.GEM_HOUND/*GET*/.create(level/*SPAWN_REASON*/);
        Chicken chicken = EntityType.CHICKEN.create(level/*SPAWN_REASON*/);
        BlockPos pos = helper.absolutePos(new BlockPos(0, 2, 0));
        hunter.moveTo(pos.getX() + 0.5, pos.getY(), pos.getZ() + 0.5, 0, 0);
        chicken.moveTo(pos.getX() + 1.5, pos.getY(), pos.getZ() + 0.5, 0, 0);
        level.addFreshEntity(hunter);
        level.addFreshEntity(chicken);
        // Every second tick it has a chance of 1 in 5 to look for something, so 50 ticks fail once in 265 runs
        helper.runAfterDelay(170, () -> check(
            hunter.getTarget() == chicken || chicken.getHealth() < chicken.getMaxHealth(), "hunting what it is told to"
        ));
    }

    private static boolean spawns(EntityType<?> type, ServerLevel level, BlockPos floor) {
        return SpawnPlacements.checkSpawnRules(type, level, /*NATURAL*/, floor.above(), level.random);
    }

    private static void checkLoot(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        MinecraftServer server = level.getServer();
        String table = "fullmod:chests/surprise";
        // Some test servers make a random world, and this loot depends on the biome. Biomes blur into the ones next to them
        BlockPos chest = helper.absolutePos(BlockPos.ZERO), from = chest.offset(-8, -4, -8), to = chest.offset(8, 8, 8);
        server.getCommands().performPrefixedCommand(server.createCommandSourceStack().withLevel(level), String.format(
            "fillbiome %d %d %d %d %d %d minecraft:plains", from.getX(), from.getY(), from.getZ(), to.getX(), to.getY(), to.getZ()));
        check(level.getBiome(chest).is(id("minecraft:plains")), "filling in the plains");
        LootParams params = new LootParams.Builder(level)
            .withParameter(LootContextParams.ORIGIN, helper.absolutePos(BlockPos.ZERO).getCenter()).create(LootContextParamSets.CHEST);
        List<ItemStack> loot = /*LOOT_TABLE*/.getRandomItems(params);
        check(loot.size() == 3, "loot of " + loot);
        if (loot.size() != 3) return;
        check(loot.get(0).is(ItemTags.PLANKS) && loot.get(0).getCount() == 3, "loot from a tag, got " + loot.get(0));
        check(loot.get(1).is(FullmodItems.MAGIC_GEM/*GET*/), "loot from another table, got " + loot.get(1));
        check(loot.get(2).is(Items.STICK) && isCharged(loot.get(2)), "loot with NBT, got " + loot.get(2));
    }

    private static boolean isCharged(ItemStack stack) {
        return String.valueOf(/*NBT*/).contains("Charge:5");
    }

    private static ItemStack craft(AbstractContainerMenu menu, int result, Item... items) {
        for (int i = 0; i < items.length; i++) menu.getSlot(result == 0 ? i + 1 : i).set(new ItemStack(items[i]));
        return menu.getSlot(result).getItem();
    }

    /** Makes items with extra data in the real crafting table, furnace, stonecutter and smithing table. */
    private static void checkCrafting(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        ServerPlayer player = connectedPlayer(helper);
        BlockPos pos = helper.absolutePos(new BlockPos(2, 1, 3));
        ContainerLevelAccess access = ContainerLevelAccess.create(level, pos);
        Item ore = FullmodBlocks.MAGIC_ORE/*GET*/.asItem(), gem = FullmodItems.MAGIC_GEM/*GET*/;

        ItemStack gems = craft(new CraftingMenu(1, player.getInventory(), access), 0, ore, Items.STICK);
        check(gems.is(gem) && gems.getCount() == 4 && isCharged(gems), "crafting with NBT, got " + gems);
        ItemStack axe = craft(new SmithingMenu(1, player.getInventory(), access), 3, Items.NETHERITE_UPGRADE_SMITHING_TEMPLATE, Items.IRON_AXE, gem);
        check(axe.is(FullmodItems.MAGIC_AXE/*GET*/) && isCharged(axe), "smithing with NBT, got " + axe);
        StonecutterMenu cutter = new StonecutterMenu(1, player.getInventory(), access);
        craft(cutter, 1, ore);
        cutter.clickMenuButton(player, 0);
        ItemStack cut = cutter.getSlot(1).getItem();
        check(cut.is(gem) && cut.getCount() == 2 && isCharged(cut), "stonecutting with NBT, got " + cut);

        level.setBlockAndUpdate(pos, Blocks.FURNACE.defaultBlockState());
        FurnaceBlockEntity furnace = (FurnaceBlockEntity) level.getBlockEntity(pos);
        furnace.setItem(0, new ItemStack(ore));
        furnace.setItem(1, new ItemStack(Items.COAL));
        for (int i = 0; i < 202; i++) AbstractFurnaceBlockEntity.serverTick(level, pos, level.getBlockState(pos), furnace);
        check(furnace.getItem(2).is(gem) && isCharged(furnace.getItem(2)), "smelting with NBT, got " + furnace.getItem(2));
        level.removeBlock(pos, false);
    }

    /** Recipes of the mod's own types: found by what is in the slots, and the same after being sent to a player. */
    private static void checkCustomRecipes(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        ItemStack ore = new ItemStack(FullmodBlocks.MAGIC_ORE/*GET*/), planks = new ItemStack(Items.OAK_PLANKS), none = ItemStack.EMPTY;
        CrushingRecipe crush = CrushingRecipe.find(level, ore, planks, none).orElse(null);
        check(crush != null, "finding a custom recipe");
        if (crush == null) return;
        /*SEND_RECIPE*/
        for (CrushingRecipe recipe : new CrushingRecipe[] {crush, sent}) {
            String which = recipe == crush ? "" : " after sending it";
            check(recipe.time == 40 && recipe.needsWater && recipe.energy == 6_000_000_000L && recipe.bonusChance == 0.5f
                && recipe.soundName.equals("a \"loud\" one") && recipe.spot.equals(new BlockPos(1, 64, -5)), "values of a custom recipe" + which);
            check(recipe.result.is(FullmodItems.MAGIC_GEM/*GET*/) && recipe.result.getCount() == 3 && isCharged(recipe.result),
                "result of a custom recipe" + which + ", got " + recipe.result);
            check(recipe.ingredients.size() == 2 && recipe.ingredients.get(1).test(planks) && !recipe.ingredients.get(1).test(ore),
                "ingredients of a custom recipe" + which);
        }
        check(CrushingRecipe.find(level, planks, ore, none).isEmpty(), "ingredients in the wrong slots");
        check(CrushingRecipe.find(level, ore, planks, ore).isEmpty(), "something extra in the last slot");
        check(CrushingRecipe.find(level, ore).isEmpty(), "a missing ingredient");
        CrushingRecipe dirt = CrushingRecipe.find(level, new ItemStack(Items.DIRT), none, none).orElse(null);
        check(dirt != null && dirt.time == 100 && !dirt.needsWater && dirt.energy == 5_000_000_000L && dirt.bonusChance == 0.25f
            && dirt.soundName.equals("crunch") && dirt.spot.equals(BlockPos.ZERO), "defaults of a custom recipe");
        check(MeltingRecipe.find(level, new ItemStack(Items.SAND)).filter(r -> r.result.is(Items.GLASS) && r.result.getCount() == 2).isPresent(),
            "a recipe type without fields");
    }

    /** Which biome is where, compared with the seed scrubber's map. */
    private static void checkBiomes(MinecraftServer server) {
        ServerLevel own = server.getLevel(ResourceKey.create(Registries.DIMENSION, id("fullmod:fullmod")));
        NoiseBasedChunkGenerator generator = (NoiseBasedChunkGenerator) own.getChunkSource().getGenerator();
        RandomState state = RandomState.create(
            generator.generatorSettings().value(), server.registryAccess().lookupOrThrow(Registries.NOISE), /*SEED*/L);
        String[] spots = "/*BIOME_MAP*/".split(" ");
        int wrong = 0;
        for (int i = 0; i < spots.length; i += 3) {
            var biome = generator.getBiomeSource().getNoiseBiome(Integer.parseInt(spots[i]) >> 2, 16, Integer.parseInt(spots[i + 1]) >> 2, state.sampler());
            if (!biome.is(id("fullmod:" + spots[i + 2]))) wrong++;
        }
        check(spots.length > 3000 && wrong == 0, wrong + " of " + spots.length / 3 + " spots on the biome map");
    }

    /** The land of the mod's dimension, compared with what the editor's preview says about the same seed. */
    private static void checkTerrain(MinecraftServer server) {
        ServerLevel own = server.getLevel(ResourceKey.create(Registries.DIMENSION, id("fullmod:fullmod")));
        NoiseBasedChunkGenerator generator = (NoiseBasedChunkGenerator) own.getChunkSource().getGenerator();
        RandomState state = RandomState.create(
            generator.generatorSettings().value(), server.registryAccess().lookupOrThrow(Registries.NOISE), /*SEED*/L);
        double[][] values = {/*DENSITIES*/};
        for (double[] v : values) {
            double density = state.router().initialDensityWithoutJaggedness().compute(
                new DensityFunction.SinglePointContext((int) v[0], (int) v[1], (int) v[2]));
            check(Math.abs(density - v[3]) < 1e-6, "terrain at " + (int) v[0] + " " + (int) v[1] + " " + (int) v[2] + ", got " + density + " for " + v[3]);
        }
        String[][] columns = {/*COLUMNS*/};
        for (String[] c : columns) {
            NoiseColumn column = generator.getBaseColumn(Integer.parseInt(c[0]), Integer.parseInt(c[1]), own, state);
            StringBuilder real = new StringBuilder();
            for (int y = -64; y < 320; y++) {
                BlockState block = column.getBlock(y);
                real.append(block.isAir() ? ' ' : block.is(Blocks.WATER) ? '~' : block.is(Blocks.LAVA) ? 'L' : block.is(FullmodBlocks.STONE_BLOCK/*GET*/) ? '#' : '?');
            }
            check(real.toString().equals(c[2]), "the ground at " + c[0] + " " + c[1] + ", got\n" + real + "\nfor\n" + c[2]);
        }
        // Grass, dirt and bedrock go on in a real chunk
        int grass = 0, dirt = 0;
        own.getChunk(3, 3);
        for (int x = 48; x < 64; x++) for (int z = 48; z < 64; z++) {
            for (int y = -64; y < 200; y++) {
                BlockState block = own.getBlockState(new BlockPos(x, y, z));
                if (block.is(Blocks.GRASS_BLOCK)) grass++;
                if (block.is(Blocks.COARSE_DIRT)) dirt++;
            }
            check(own.getBlockState(new BlockPos(x, -64, z)).is(Blocks.BEDROCK), "bedrock");
        }
        check(dirt > 50, "dirt on the ground, got " + dirt + " and " + grass + " grass");
    }

    /** Builds the towers of one seed, and compares every piece and block with what the editor's preview says. */
    private static void checkStructures(MinecraftServer server) {
        ServerLevel own = server.getLevel(ResourceKey.create(Registries.DIMENSION, id("fullmod:fullmod")));
        var generator = own.getChunkSource().getGenerator();
        RandomState state = RandomState.create(
            ((NoiseBasedChunkGenerator) generator).generatorSettings().value(), server.registryAccess().lookupOrThrow(Registries.NOISE), /*SEED*/L);
        var registry = /*STRUCTURE*/;
        Structure tower = registry./*GET_ITEM*/(id("fullmod:tower"));
        var placement = (RandomSpreadStructurePlacement) /*STRUCTURE_SET*/./*GET_ITEM*/(id("fullmod:tower")).placement();
        List<String> lines;
        try (var file = ServerChecks.class.getResourceAsStream("/data/fullmod/expected_structures.txt")) {
            lines = new String(file.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8).lines().toList();
        } catch (java.io.IOException error) {
            throw new RuntimeException(error);
        }
        List<String> real = new ArrayList<>(), expected = new ArrayList<>();
        List<String> notPath = new ArrayList<>();
        int blocks = 0, wrong = 0, chests = 0, paths = 0, onLand = 0;
        for (String line : lines) {
            String[] w = line.split(" ", 5);
            if (w[0].equals("chunk")) {
                int cell = placement.spacing();
                ChunkPos chunk = placement.getPotentialStructureChunk(/*SEED*/L, Integer.parseInt(w[1]) * cell, Integer.parseInt(w[2]) * cell);
                expected.add(line);
                real.add("chunk " + w[1] + " " + w[2] + " " + chunk.x + " " + chunk.z);
                StructureStart start = tower.generate(/*WHICH*/server.registryAccess(), generator, generator.getBiomeSource(), state,
                    server.getStructureManager(), /*SEED*/L, chunk, 0, own, biome -> true);
                for (var piece : start.getPieces()) {
                    var part = (PoolElementStructurePiece) piece;
                    BlockPos at = part.getPosition();
                    BoundingBox box = part.getBoundingBox();
                    String name = part.getElement().toString().replaceAll(".*fullmod:([a-z_]+).*", "$1");
                    real.add("piece " + name + " " + part.getRotation().ordinal() + " " + at.getX() + " " + at.getY() + " " + at.getZ()
                        + " " + box.minX() + " " + box.minY() + " " + box.minZ() + " " + box.maxX() + " " + box.maxY() + " " + box.maxZ());
                }
                if (w[1].equals("0") && w[2].equals("0")) {
                    // A chunk's trees and ponds can reach into the next one, so let all of them finish first
                    BoundingBox all = start.getBoundingBox();
                    for (int x = (all.minX() >> 4) - 2; x <= (all.maxX() >> 4) + 2; x++) {
                        for (int z = (all.minZ() >> 4) - 2; z <= (all.maxZ() >> 4) + 2; z++) own.getChunk(x, z);
                    }
                    // As when a world is made, blocks may go at any height. A path can lie far above or below the rest
                    BoundingBox open = new BoundingBox(all.minX(), -64, all.minZ(), all.maxX(), 319, all.maxZ());
                    start.placeInChunk(own, own.structureManager(), generator, net.minecraft.util.RandomSource.create(5), open, chunk);
                }
            } else if (w[0].equals("path")) {
                int x = Integer.parseInt(w[1]), z = Integer.parseInt(w[2]);
                own.getChunk(x >> 4, z >> 4);
                paths++;
                int top = own.getHeight(Heightmap.Types.WORLD_SURFACE, x, z) - 1;
                BlockState surface = own.getBlockState(new BlockPos(x, top, z));
                if (surface.is(Blocks.DIRT_PATH)) onLand++;
                else notPath.add(x + " " + top + " " + z + " " + surface);
            } else if (w[0].equals("piece")) {
                expected.add(line);
            } else {
                BlockPos pos = new BlockPos(Integer.parseInt(w[1]), Integer.parseInt(w[2]), Integer.parseInt(w[3]));
                BlockState found = own.getBlockState(pos);
                String block = w[4].split("\\[")[0], rest = w[4].contains("[") ? w[4].substring(w[4].indexOf('[') + 1, w[4].length() - 1) : "";
                if (block.equals("stone_block")) block = "fullmod:stone_block";
                boolean same = found.is(BuiltInRegistries.BLOCK./*GET_ITEM*/(id(block)));
                for (String property : rest.split(",")) same &= found.toString().contains(property);
                blocks++;
                if (!same && wrong++ < 5) check(false, "structure block at " + pos.toShortString() + ", got " + found + " for " + w[4]);
                if (found.is(Blocks.CHEST) && own.getBlockEntity(pos) instanceof net.minecraft.world.level.block.entity.ChestBlockEntity chest) {
                    for (int slot = 0; slot < 27; slot++) if (chest.getItem(slot).is(FullmodItems.MAGIC_GEM/*GET*/)) chests++;
                }
            }
        }
        check(real.equals(expected), "structure pieces, got\n" + String.join("\n", real) + "\nfor\n" + String.join("\n", expected));
        check(wrong == 0 && blocks > 500, wrong + " of " + blocks + " structure blocks wrong");
        check(paths > 0 && onLand > paths * 0.8, "paths on the land, " + onLand + " of " + paths + ", and " + notPath);
        check(chests > 0, "loot in a structure's chest");
        // A test server builds no structures by itself, but its world still knows which ones fit its biomes
        check(!own.getChunkSource().getGeneratorState().getPlacementsForStructure(registry.wrapAsHolder(tower)).isEmpty(), "a place for a structure");
    }

    private static ItemStack bottle(Item item, String potion) {
        return /*BOTTLE*/;
    }

    private static String potionOf(ItemStack stack) {
        return /*POTION_OF*/;
    }

    /** Brews in a real brewing stand: a bottle, a splash potion and one that doesn't fit. */
    private static void checkBrewing(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos pos = helper.absolutePos(new BlockPos(2, 1, 3));
        level.setBlockAndUpdate(pos, Blocks.BREWING_STAND.defaultBlockState());
        BrewingStandBlockEntity stand = (BrewingStandBlockEntity) level.getBlockEntity(pos);
        stand.setItem(4, new ItemStack(Items.BLAZE_POWDER, 2));
        stand.setItem(0, bottle(Items.POTION, "minecraft:awkward"));
        stand.setItem(1, bottle(Items.SPLASH_POTION, "minecraft:awkward"));
        stand.setItem(2, bottle(Items.POTION, "minecraft:water"));
        stand.setItem(3, new ItemStack(BuiltInRegistries.ITEM./*GET_ITEM*/(id("fullmod:magic_gem"))));
        for (int i = 0; i < 402; i++) BrewingStandBlockEntity.serverTick(level, pos, level.getBlockState(pos), stand);
        check(potionOf(stand.getItem(0)).equals("fullmod:focus") && stand.getItem(0).is(Items.POTION), "brewing, got " + potionOf(stand.getItem(0)));
        check(potionOf(stand.getItem(1)).equals("fullmod:focus") && stand.getItem(1).is(Items.SPLASH_POTION), "brewing a splash potion");
        check(/*KEEPS_BOTTLES*/, "leaving water alone, got " + stand.getItem(2));
        check(stand.getItem(3).isEmpty(), "using up the ingredient, left " + stand.getItem(3));
        stand.setItem(3, new ItemStack(Items.REDSTONE));
        for (int i = 0; i < 402; i++) BrewingStandBlockEntity.serverTick(level, pos, level.getBlockState(pos), stand);
        check(potionOf(stand.getItem(0)).equals("fullmod:deep/focus-2"), "brewing the mod's own potion further");
        check(stand.getItem(0).getHoverName().toString().contains("effect.fullmod.deep.focus-2"), "name of a potion, got " + stand.getItem(0).getHoverName());
        level.removeBlock(pos, false);
    }

    private static void checkScreens(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos pos = helper.absolutePos(new BlockPos(1, 1, 3));
        level.setBlockAndUpdate(pos, FullmodBlocks.GEM_PRESS/*GET*/.defaultBlockState());
        GemPressBlockEntity press = (GemPressBlockEntity) level.getBlockEntity(pos);
        ServerPlayer player = connectedPlayer(helper);
        player.setPos(pos.getX(), pos.getY(), pos.getZ());

        check(press.getDisplayName().getContents().toString().contains("container.fullmod.gem_press"), "title of a screen");
        AbstractContainerMenu made = press.createMenu(5, player.getInventory(), player);
        check(made instanceof GemPressMenu && made.getType() == FullmodScreens.GEM_PRESS/*GET*/, "making a menu");
        GemPressMenu menu = (GemPressMenu) made;
        check(menu.slots.size() == 39 && menu.stillValid(player), "slots of a menu");
        check(menu.clickMenuButton(player, 1) && press.getGoal() == 20 && !menu.clickMenuButton(player, 2), "clicking buttons");

        check(menu.slots.get(0).mayPlace(new ItemStack(Items.DIAMOND)) && !menu.slots.get(2).mayPlace(new ItemStack(Items.DIAMOND)), "take-only slots");
        press.setItem(2, new ItemStack(Items.DIAMOND, 1));
        player.getInventory().setItem(0, new ItemStack(Items.DIAMOND, 10));
        menu.quickMoveStack(player, 3);
        check(press.getItem(0).getCount() == 10 && press.getItem(2).getCount() == 1 && player.getInventory().getItem(0).isEmpty(), "shift-clicking into a block");
        menu.quickMoveStack(player, 2);
        check(press.getItem(2).isEmpty() && player.getInventory().countItem(Items.DIAMOND) == 1, "shift-clicking out of a block");

        player.containerMenu = menu;
        new SetScreenTextPacket(4, 0, "wrong menu").handle(player);
        new SetScreenTextPacket(5, 7, "wrong field").handle(player);
        check(press.getLabel().equals("Press"), "text for another screen");
        new SetScreenTextPacket(5, 0, "Typed").handle(player);
        check(press.getLabel().equals("Typed"), "typing in a text field");
        player.setPos(pos.getX() + 100, pos.getY(), pos.getZ());
        new SetScreenTextPacket(5, 0, "from far away").handle(player);
        check(!menu.stillValid(player) && press.getLabel().equals("Typed"), "a screen that is too far away");
        player.containerMenu = player.inventoryMenu;

        player.setPos(pos.getX(), pos.getY(), pos.getZ());
        FullmodScreens.openWelcome(player);
        check(player.containerMenu instanceof WelcomeMenu, "opening a screen without a block");
        player.setHealth(5);
        check(player.containerMenu.clickMenuButton(player, 0) && player.getHealth() == 9, "button on a screen without a block");
        player.closeContainer();
        MachinesTickerBlockEntity machine = new MachinesTickerBlockEntity(pos, FullmodBlocks.MACHINES_TICKER/*GET*/.defaultBlockState());
        check(machine.createMenu(1, player.getInventory(), player) instanceof DialMenu, "menu of a block without an inventory");
        level.getServer().getPlayerList().remove(player);
    }

    private static void checkPackets(GameTestHelper helper) {
        CastSpellPacket packet = new CastSpellPacket(true, -5, 1L << 40, 1.5f, "hi", new BlockPos(1, -2, 3));
        FriendlyByteBuf buffer = new FriendlyByteBuf(Unpooled.buffer());
        packet.write(buffer);
        CastSpellPacket copy = CastSpellPacket.read(buffer);
        check(copy.equals(packet) && !buffer.isReadable(), "sending every type of field");
        ServerPlayer player = connectedPlayer(helper);
        try {
            copy.handle(player);
        } catch (UnsupportedOperationException refused) {
            // Newer NeoForge won't send a mod's packet to a game without the mod, and this player isn't a real game
            check(refused.getMessage().contains("fullmod:show-mana may not be sent"), refused.getMessage());
        }
        check(FullmodAttachments.getMana(player).getSomeInteger() == -5 && FullmodAttachments.getMana(player).getSomeText().equals("hi1, -2, 3"), "handling a packet");
        new PingPacket().handle(player);
        helper.getLevel().getServer().getPlayerList().remove(player);
    }

    private static void checkAttachments(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        /*PLAYER*/
        ManaData mana = FullmodAttachments.getMana(player);
        check(mana.getSomeInteger() == 7 && mana.getSomeText().equals("say \"hi\"") && mana.getSomeLong() == 1L << 40, "attachment defaults");
        mana.setSomeInteger(99);
        FullmodAttachments.getLostOnDeath(player).setCount(50);
        CompoundTag saved = player.saveWithoutId(new CompoundTag());
        /*OTHER_PLAYER*/
        check(FullmodAttachments.getMana(other).getSomeInteger() == 7, "players sharing an attachment");
        other.load(saved);
        check(FullmodAttachments.getMana(other).getSomeInteger() == 99 && FullmodAttachments.getLostOnDeath(other).getCount() == 50,
            "saving a player's attachment");

        ServerPlayer real = connectedPlayer(helper);
        FullmodAttachments.getMana(real).setSomeInteger(123);
        FullmodAttachments.getLostOnDeath(real).setCount(50);
        ServerPlayer reborn = level.getServer().getPlayerList().respawn(real, /*AFTER_DEATH*/);
        check(FullmodAttachments.getMana(reborn).getSomeInteger() == 123, "attachment kept after death");
        check(FullmodAttachments.getLostOnDeath(reborn).getCount() == 1, "attachment lost after death");
        ServerPlayer back = level.getServer().getPlayerList().respawn(reborn, /*FROM_THE_END*/);
        check(FullmodAttachments.getMana(back).getSomeInteger() == 123, "attachment after the End");
        level.getServer().getPlayerList().remove(back);

        FullmodAttachments.getWorldInfo(level).setCount(8);
        check(FullmodAttachments.getWorldInfo(level).getCount() == 8, "world attachment");
        LevelChunk chunk = level.getChunkAt(helper.absolutePos(BlockPos.ZERO));
        FullmodAttachments.getChunkInfo(chunk).setCount(9);
        check(FullmodAttachments.getChunkInfo(chunk).getCount() == 9 && chunk.isUnsaved(), "chunk attachment");
        Entity pig = EntityType.PIG.create(level/*SPAWN_REASON*/), copy = EntityType.PIG.create(level/*SPAWN_REASON*/);
        FullmodAttachments.getEntityInfo(pig).setCount(10);
        copy.load(pig.saveWithoutId(new CompoundTag()));
        check(FullmodAttachments.getEntityInfo(copy).getCount() == 10, "saving an entity's attachment");
    }

    private static void checkBlockEntities(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        BlockPos ticker = helper.absolutePos(new BlockPos(1, 1, 1)), crate = ticker.east(2);
        level.setBlockAndUpdate(ticker, FullmodBlocks.MACHINES_TICKER/*GET*/.defaultBlockState());
        level.setBlockAndUpdate(crate, FullmodBlocks.CRATE/*GET*/.defaultBlockState());

        MachinesTickerBlockEntity machine = (MachinesTickerBlockEntity) level.getBlockEntity(ticker);
        check(machine.getSomeBoolean() && machine.getSomeInteger() == 7 && machine.getSomeLong() == 1L << 40
            && machine.getSomeDecimal() == 1.5f && machine.getSomeText().equals("say \"hi\"")
            && machine.getSomeBlockPos().equals(BlockPos.ZERO) && machine.getPlain() == 0, "defaults of a block entity");
        machine.setSomeBlockPos(new BlockPos(1, -2, 3));
        machine.setSomeText("changed");
        machine.setSomeBoolean(false);
        BlockEntity copy = BlockEntity.loadStatic(ticker, machine.getBlockState(), machine.saveWithFullMetadata(/*REGISTRIES*/)/*AND_REGISTRIES*/);
        check(copy instanceof MachinesTickerBlockEntity saved && saved.getSomeBlockPos().equals(new BlockPos(1, -2, 3))
            && saved.getSomeText().equals("changed") && !saved.getSomeBoolean() && saved.getSomeLong() == 1L << 40, "saving a block entity");
        check(machine.getUpdateTag(/*REGISTRIES*/).getString("some_text").equals("changed"), "syncing a block entity");
        helper.runAfterDelay(20, () -> check(machine.getSomeInteger() > 15, "ticking, got " + machine.getSomeInteger()));

        CrateBlockEntity box = (CrateBlockEntity) level.getBlockEntity(crate);
        box.setItem(26, new ItemStack(Items.DIAMOND, 3));
        BlockEntity boxCopy = BlockEntity.loadStatic(crate, box.getBlockState(), box.saveWithFullMetadata(/*REGISTRIES*/)/*AND_REGISTRIES*/);
        check(boxCopy instanceof CrateBlockEntity saved && saved.getItem(26).getCount() == 3, "saving an inventory");
        check(box.getBlockState().getAnalogOutputSignal(level, crate) == 1, "comparator next to an inventory");
        check(box.getDisplayName().getString().equals("block.fullmod.crate") || box.getDisplayName().getString().equals("Crate"), "crate name");
        /*PLAYER*/
        AbstractContainerMenu menu = box.createMenu(1, player.getInventory(), player);
        check(menu != null && menu.slots.size() == 27 + 36, "opening an inventory");
        level.removeBlock(crate, false);
        check(level.getEntitiesOfClass(ItemEntity.class, new AABB(crate).inflate(2)).stream()
            .anyMatch(item -> item.getItem().is(Items.DIAMOND) && item.getItem().getCount() == 3), "dropping an inventory");
        check(level.getBlockEntity(crate) == null, "removing a block entity");
    }

    @GameTest(template = "/*TEMPLATE*/", timeoutTicks = 400)
    public /*STATIC*/ void exportedModWorks(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        MinecraftServer server = level.getServer();

        for (String block : new String[] {/*BLOCKS*/}) check(BuiltInRegistries.BLOCK.containsKey(id(block)), "block " + block);
        for (String item : new String[] {/*ITEMS*/}) check(BuiltInRegistries.ITEM.containsKey(id(item)), "item " + item);
        for (String recipe : new String[] {/*RECIPES*/}) check(/*HAS_RECIPE*/, "recipe " + recipe);
        for (String table : new String[] {/*LOOT*/}) check(/*LOOT_TABLE*/ != LootTable.EMPTY, "loot table " + table);
        for (String advancement : new String[] {/*ADVANCEMENTS*/}) check(/*ADVANCEMENT*/ != null, "advancement " + advancement);

        for (String type : new String[] {/*BLOCK_ENTITIES*/}) check(BuiltInRegistries.BLOCK_ENTITY_TYPE.containsKey(id(type)), "block entity " + type);
        for (String sound : new String[] {/*SOUNDS*/}) check(BuiltInRegistries.SOUND_EVENT.containsKey(id(sound)), "sound " + sound);
        for (String particle : new String[] {/*PARTICLES*/}) check(BuiltInRegistries.PARTICLE_TYPE.containsKey(id(particle)), "particle " + particle);
        for (String potion : new String[] {/*POTIONS*/}) check(BuiltInRegistries.POTION.containsKey(id(potion)), "potion " + potion);

        check(FullmodBlocks.MAGIC_ORE/*GET*/.defaultBlockState().is(BlockTags.NEEDS_IRON_TOOL), "block tag");
        check(FullmodBlocks.WOOD_BLOCK/*GET*/.defaultBlockState().is(BlockTags.MINEABLE_WITH_AXE), "mining tool from material");
        check(FullmodBlocks.ODD_TAGGED/*GET*/.defaultBlockState().is(BlockTags.MINEABLE_WITH_PICKAXE), "tool tag next to a custom one");
        check(new ItemStack(FullmodItems.MAGIC_PICKAXE/*GET*/).getMaxDamage() == 77, "tool durability");
        check(new ItemStack(FullmodItems.MAGIC_PICKAXE/*GET*/).is(ItemTags.PICKAXES) && new ItemStack(FullmodItems.IRON_MAGIC_SWORD/*GET*/).is(ItemTags.SWORDS), "tool tags");
        check(/*CAN_ENCHANT*/, "enchanting a tool");
        check(/*WISE_HOE*/ == 30, "enchantability");
        check(new ItemStack(FullmodItems.MAGIC_AXE/*GET*/).hasFoil(), "glint on a tool");
        check(new ItemStack(FullmodItems.STAR/*GET*/).hasFoil(), "glint on an item");
        check(FullmodConfig.MAX_RANGE/*GET*/ == 64 && FullmodConfig.OTHER_NAME/*GET*/.equals("x"), "config values, with the ones that the Studio's server settings wrote before the start");
        check(Files.exists(Path.of("config", "/*CONFIG_FILE*/")), "config file");

        checkCommands(level);
        checkBlockEntities(helper);
        checkAttachments(helper);
        checkPackets(helper);
        checkScreens(helper);
        checkCrafting(helper);
        checkCustomRecipes(helper);
        checkBrewing(helper);
        checkLoot(helper);
        checkHound(helper);

        for (String name : new String[] {/*MOBS*/}) {
            EntityType<?> type = EntityType.byString(name).orElse(null);
            check(type != null, "entity " + name);
            if (type == null) continue;
            Entity entity = type.create(level/*SPAWN_REASON*/);
            check(entity != null, "creating " + name);
            if (entity == null) continue;
            if (entity instanceof NibblerEntity mob) checkFood(mob, FullmodItems.STEAK_2/*GET*/);
            if (entity instanceof ShadowBeastEntity mob) {
                check(MobSounds.of(mob, level.damageSources().generic()).equals(List.of(
                    FullmodSounds.ENTITY_SHADOW_BEAST_GROWL/*GET*/, FullmodSounds.BELL/*GET*/, SoundEvents.WOLF_DEATH
                )), "mob sounds");
            }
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
            checkTerrain(server);
            checkBiomes(server);
            checkStructures(server);
            int ores = 0;
            for (int x = 0; x < 32; x++) for (int z = 0; z < 32; z++) {
                own.getChunk(x >> 4, z >> 4);
                for (int y = -64; y < 100; y++) {
                    if (own.getBlockState(new BlockPos(x, y, z)).is(FullmodBlocks.MAGIC_ORE/*GET*/)) ores++;
                }
            }
            check(ores > 0, "ore in generated chunks");
            for (String biome : new String[] {/*BIOMES*/}) {
                check(own.findClosestBiome3d(holder -> holder.is(id(biome)), new BlockPos(0, 64, 0), 12800, 64, 64) != null,
                    "finding biome " + biome + " with seed " + own.getSeed());
            }
            check(own.getBiome(new BlockPos(0, 64, 0)).is(key -> key.location().getNamespace().equals("fullmod")), "custom biome");
        }

        // Give the mobs time to tick their goals
        helper.runAfterDelay(180, () -> {
            /*RELOAD*/
            if (!PROBLEMS.isEmpty()) helper.fail("Missing or wrong: " + String.join("; ", PROBLEMS));
            Fullmod.LOGGER.info("SERVER CHECKS PASSED");
            helper.succeed();
        });
    }
}
