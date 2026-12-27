package com.fullmod.fullmod;

import com.fullmod.fullmod.client.DialScreen;
import com.fullmod.fullmod.client.FullmodClientNetwork;
import com.fullmod.fullmod.client.GemPressScreen;
import com.fullmod.fullmod.client.WelcomeScreen;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.fabric.api.client.gametest.v1.FabricClientGameTest;
import net.fabricmc.fabric.api.client.gametest.v1.context.ClientGameTestContext;
import net.fabricmc.fabric.api.client.gametest.v1.context.TestSingleplayerContext;
import net.minecraft.client.gui.Gui;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/** Runs inside the real game window with the exported test mod: looks at it, clicks, types and takes pictures. */
public class ClientChecks implements FabricClientGameTest {
    private static final List<String> problems = new ArrayList<>();

    private static void check(boolean ok, String what) {
        if (!ok) problems.add(what);
    }

    private static ServerPlayer player(MinecraftServer server) {
        return server.getPlayerList().getPlayers().get(0);
    }

    /** Click a spot, counted from the top left corner of a screen of this size. */
    private static void click(ClientGameTestContext context, int width, int height, int x, int y) {
        double[] spot = context.computeOnClient(client -> {
            double scale = client.getWindow().getGuiScale();
            return new double[] {
                ((client.screen.width - width) / 2 + x) * scale, ((client.screen.height - height) / 2 + y) * scale,
            };
        });
        context.getInput().setCursorPos(spot[0], spot[1]);
        context.waitTick();
        context.getInput().pressMouse(0);
        context.waitTicks(5);
    }

    @Override
    public void runTest(ClientGameTestContext context) {
        try (TestSingleplayerContext world = context.worldBuilder().create()) {
            BlockPos press = new BlockPos(0, 100, 3), ticker = new BlockPos(0, 100, -3);
            world.getServer().runCommand("gamerule doMobSpawning false");
            world.getServer().runCommand("time set noon");
            world.getServer().runCommand("fill -12 99 -12 12 99 12 minecraft:smooth_stone");
            world.getServer().runCommand("setblock 0 100 3 fullmod:gem-press");
            world.getServer().runCommand("setblock 0 100 -3 fullmod:machines/ticker");
            world.getServer().runCommand("gamemode survival @p");
            world.getServer().runCommand("give @p minecraft:diamond 5");
            world.getServer().runOnServer(server -> {
                GemPressBlockEntity entity = (GemPressBlockEntity) server.overworld().getBlockEntity(press);
                entity.setItem(0, new ItemStack(Items.EMERALD, 12));
                entity.setItem(2, new ItemStack(Items.GOLD_INGOT, 3));
            });

            // Right-click the block, like a player would
            world.getServer().runCommand("tp @p 0.5 100 1.5 0 35");
            world.getClientWorld().waitForChunksRender();
            context.waitTicks(10);
            context.takeScreenshot("block");
            context.getInput().pressKey(options -> options.keyUse);
            context.waitForScreen(GemPressScreen.class);
            context.waitTicks(30);
            context.takeScreenshot("gem_press");
            boolean synced = context.computeOnClient(client -> {
                GemPressMenu menu = (GemPressMenu) client.player.containerMenu;
                return menu.entity.getProgress() > 0 && menu.entity.getGoal() == 80 && menu.slots.get(0).getItem().getCount() == 12;
            });
            check(synced, "a screen's fields and slots reaching the player's game");

            click(context, 176, 166, 138 + 10, 34 + 7);
            click(context, 176, 166, 74 + 76, 62 + 7);
            for (int i = 0; i < 5; i++) context.getInput().pressKey(org.lwjgl.glfw.GLFW.GLFW_KEY_BACKSPACE);
            context.getInput().pressKey(org.lwjgl.glfw.GLFW.GLFW_KEY_E);
            context.getInput().typeChars("Eel press");
            context.waitTicks(10);
            context.takeScreenshot("gem_press_typed");
            check(context.computeOnClient(client -> client.screen instanceof GemPressScreen), "typing an E closed the screen");
            String[] server = world.getServer().computeOnServer(s -> {
                GemPressBlockEntity entity = (GemPressBlockEntity) s.overworld().getBlockEntity(press);
                return new String[] {entity.getLabel(), String.valueOf(entity.getGoal())};
            });
            check(server[0].equals("Eel press"), "typing in a text field, got " + server[0]);
            check(server[1].equals("20"), "clicking a button, got " + server[1]);
            click(context, 176, 166, 138 + 10, 18 + 7);
            context.waitForScreen(null);

            // A block without an inventory
            world.getServer().runCommand("tp @p 0.5 100 -1.5 180 35");
            context.waitTicks(10);
            context.getInput().pressKey(options -> options.keyUse);
            context.waitForScreen(DialScreen.class);
            context.waitTicks(20);
            context.takeScreenshot("dial");
            context.setScreen(() -> null);
            context.waitTicks(5);

            // A screen without a block
            world.getServer().runOnServer(s -> {
                player(s).setHealth(5);
                FullmodScreens.openWelcome(player(s));
            });
            context.waitForScreen(WelcomeScreen.class);
            context.waitTicks(5);
            context.takeScreenshot("welcome");
            click(context, 200, 80, 100, 56);
            check(world.getServer().computeOnServer(s -> player(s).getHealth() >= 9), "the button of a screen without a block");
            context.setScreen(() -> null);

            // To the server and back
            context.runOnClient(client -> FullmodClientNetwork.sendToServer(
                new CastSpellPacket(true, 42, 1L << 40, 2.5f, "Mana ", new BlockPos(1, 2, 3))));
            context.waitTicks(10);
            check(world.getServer().computeOnServer(s -> FullmodAttachments.getMana(player(s)).getSomeInteger() == 42), "a packet to the server");
            String shown = context.computeOnClient(client -> {
                var field = Gui.class.getDeclaredField("overlayMessageString");
                field.setAccessible(true);
                Component message = (Component) field.get(client.gui);
                return message == null ? "nothing" : message.getString();
            });
            check(shown.equals("Mana 42"), "a packet to the player, which showed " + shown);
            context.takeScreenshot("packet");

            // Everything else the mod adds, to look at
            world.getServer().runCommand("gamemode spectator @p");
            int x = -9;
            for (String mob : new String[] {/*MOBS*/}) {
                world.getServer().runCommand("summon " + mob + " " + x + " 100 9 {NoAI:1b,Rotation:[180f,0f]}");
                x += 2;
            }
            x = -9;
            for (String block : new String[] {/*BLOCKS*/}) {
                world.getServer().runCommand("setblock " + x + " 100 6 " + block);
                x += 2;
            }
            world.getServer().runCommand("tp @p 0.5 102 -2 0 15");
            context.waitTicks(20);
            world.getClientWorld().waitForChunksRender();
            context.takeScreenshot("mobs");
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
        if (!problems.isEmpty()) throw new AssertionError("Missing or wrong: " + String.join("; ", problems));
        Fullmod.LOGGER.info("CLIENT CHECKS PASSED");
    }
}
