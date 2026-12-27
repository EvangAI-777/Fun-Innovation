package com.fullmod.fullmod;

import com.fullmod.fullmod.client.DialScreen;
import com.fullmod.fullmod.client.FullmodClientNetwork;
import com.fullmod.fullmod.client.GemPressScreen;
import com.fullmod.fullmod.client.WelcomeScreen;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.gui.Gui;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import org.lwjgl.glfw.GLFW;

/** Runs inside the real game window with the exported test mod: looks at it, clicks, types and takes pictures. */
public class ClientChecks {
    private static final List<String> problems = new ArrayList<>();

    private static void check(boolean ok, String what) {
        if (!ok) problems.add(what);
    }

    private static ServerPlayer player(MinecraftServer server) {
        return server.getPlayerList().getPlayers().get(0);
    }

    /** Called when the mod starts. The checks wait in a thread of their own until the game is ready. */
    public static void start() {
        Thread thread = new Thread(() -> {
            try {
                GameWindow window = new GameWindow();
                try {
                    play(window);
                    if (problems.isEmpty()) Fullmod.LOGGER.info("CLIENT CHECKS PASSED");
                    else Fullmod.LOGGER.error("CLIENT CHECKS FAILED, missing or wrong: " + String.join("; ", problems));
                } catch (Throwable e) {
                    Fullmod.LOGGER.error("CLIENT CHECKS FAILED", e);
                }
                window.quit();
            } catch (Throwable e) {
                Fullmod.LOGGER.error("CLIENT CHECKS FAILED", e);
                Runtime.getRuntime().halt(1);
            }
        }, "Client checks");
        thread.setDaemon(true);
        thread.start();
    }

    private static void play(GameWindow window) throws Exception {
        window.createWorld();
        BlockPos press = new BlockPos(0, 100, 3), ticker = new BlockPos(0, 100, -3);
        window.command("gamerule doMobSpawning false");
        window.command("time set noon");
        window.command("fill -12 99 -12 12 99 12 minecraft:smooth_stone");
        window.command("setblock 0 100 3 fullmod:gem-press");
        window.command("setblock 0 100 -3 fullmod:machines/ticker");
        window.command("gamemode survival @p");
        window.command("give @p minecraft:diamond 5");
        window.onServer(server -> {
            GemPressBlockEntity entity = (GemPressBlockEntity) server.overworld().getBlockEntity(press);
            entity.setItem(0, new ItemStack(Items.EMERALD, 12));
            entity.setItem(2, new ItemStack(Items.GOLD_INGOT, 3));
            return null;
        });

        // Right-click the block, like a player would
        window.command("tp @p 0.5 100 1.5 0 35");
        window.waitTicks(50);
        window.takeScreenshot("block");
        window.pressMouse(1);
        window.waitForScreen(GemPressScreen.class);
        window.waitTicks(30);
        window.takeScreenshot("gem_press");
        boolean synced = window.onClient(client -> {
            GemPressMenu menu = (GemPressMenu) client.player.containerMenu;
            return menu.entity.getProgress() > 0 && menu.entity.getGoal() == 80 && menu.slots.get(0).getItem().getCount() == 12;
        });
        check(synced, "a screen's fields and slots reaching the player's game");

        window.click(176, 166, 138 + 10, 34 + 7);
        window.click(176, 166, 74 + 76, 62 + 7);
        for (int i = 0; i < 5; i++) window.pressKey(GLFW.GLFW_KEY_BACKSPACE);
        window.pressKey(GLFW.GLFW_KEY_E);
        window.type("Eel press");
        window.waitTicks(10);
        window.takeScreenshot("gem_press_typed");
        check(window.onClient(client -> client.screen instanceof GemPressScreen), "typing an E closed the screen");
        String[] server = window.onServer(s -> {
            GemPressBlockEntity entity = (GemPressBlockEntity) s.overworld().getBlockEntity(press);
            return new String[] {entity.getLabel(), String.valueOf(entity.getGoal())};
        });
        check(server[0].equals("Eel press"), "typing in a text field, got " + server[0]);
        check(server[1].equals("20"), "clicking a button, got " + server[1]);
        window.click(176, 166, 138 + 10, 18 + 7);
        window.waitForScreen(null);

        // A block without an inventory
        window.command("tp @p 0.5 100 -1.5 180 35");
        window.waitTicks(10);
        window.pressMouse(1);
        window.waitForScreen(DialScreen.class);
        window.waitTicks(20);
        window.takeScreenshot("dial");
        window.closeScreen();

        // A screen without a block
        window.onServer(s -> {
            player(s).setHealth(5);
            FullmodScreens.openWelcome(player(s));
            return null;
        });
        window.waitForScreen(WelcomeScreen.class);
        window.waitTicks(5);
        window.takeScreenshot("welcome");
        window.click(200, 80, 100, 56);
        check(window.onServer(s -> player(s).getHealth() >= 9), "the button of a screen without a block");
        check(window.onServer(s -> FullmodAttachments.getMana(player(s)).getSomeInteger() == 7), "the packet a button sends");
        window.closeScreen();

        // To the server and back
        window.onClient(client -> {
            FullmodClientNetwork.sendToServer(new CastSpellPacket(true, 42, 1L << 40, 2.5f, "Mana ", new BlockPos(1, 2, 3)));
            return null;
        });
        window.waitTicks(10);
        check(window.onServer(s -> FullmodAttachments.getMana(player(s)).getSomeInteger() == 42), "a packet to the server");
        String shown = window.onClient(client -> {
            var field = Gui.class.getDeclaredField("overlayMessageString");
            field.setAccessible(true);
            Component message = (Component) field.get(client.gui);
            return message == null ? "nothing" : message.getString();
        });
        check(shown.equals("Mana 42"), "a packet to the player, which showed " + shown);
        window.takeScreenshot("packet");

        // Everything else the mod adds, to look at
        window.command("gamemode spectator @p");
        int x = -9;
        for (String mob : new String[] {/*MOBS*/}) {
            window.command("summon " + mob + " " + x + " 100 9 {NoAI:1b,Rotation:[180f,0f]}");
            x += 2;
        }
        x = -9;
        for (String block : new String[] {/*BLOCKS*/}) {
            window.command("setblock " + x + " 100 6 " + block);
            x += 2;
        }
        window.command("tp @p 0.5 102 -2 0 15");
        window.waitTicks(60);
        window.takeScreenshot("mobs");
    }
}
