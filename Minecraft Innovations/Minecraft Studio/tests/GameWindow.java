package com.fullmod.fullmod;

import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import net.minecraft.client.KeyboardHandler;
import net.minecraft.client.Minecraft;
import net.minecraft.client.MouseHandler;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.core.registries.Registries;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import org.lwjgl.glfw.GLFW;

/**
 * Plays the real game: moves the mouse and presses keys through the same methods the window calls.
 *
 * <p>Runs in a thread of its own and uses nothing from any mod loader, so it works the same on all of them.
 */
class GameWindow {
    private static final int SECONDS = 180;

    interface ServerTask<T> {
        T run(MinecraftServer server) throws Exception;
    }

    interface ClientTask<T> {
        T run(Minecraft client) throws Exception;
    }

    final Minecraft client;

    /** Waits for the title screen. */
    GameWindow() throws Exception {
        for (int i = 0; i < SECONDS * 10 && Minecraft.getInstance() == null; i++) Thread.sleep(100);
        client = Minecraft.getInstance();
        waitFor("the title screen", c -> c.screen instanceof TitleScreen && c.getOverlay() == null);
    }

    private static <T> T get(java.util.function.Consumer<Runnable> executor, Callable<T> task) throws Exception {
        CompletableFuture<T> result = new CompletableFuture<>();
        executor.accept(() -> {
            try {
                result.complete(task.call());
            } catch (Throwable e) {
                result.completeExceptionally(e);
            }
        });
        return result.get(SECONDS, TimeUnit.SECONDS);
    }

    <T> T onClient(ClientTask<T> task) throws Exception {
        return get(client::execute, () -> task.run(client));
    }

    <T> T onServer(ServerTask<T> task) throws Exception {
        IntegratedServer server = client.getSingleplayerServer();
        return get(server::execute, () -> task.run(server));
    }

    void command(String command) throws Exception {
        onServer(server -> {
            server.getCommands().performPrefixedCommand(server.createCommandSourceStack().withSuppressedOutput(), command);
            return null;
        });
    }

    void waitTicks(int ticks) throws Exception {
        Thread.sleep(ticks * 50L);
        onClient(c -> null);
        if (client.getSingleplayerServer() != null) onServer(s -> null);
        onClient(c -> null);
    }

    void waitFor(String what, ClientTask<Boolean> condition) throws Exception {
        for (int i = 0; i < SECONDS * 10; i++) {
            if (onClient(condition)) return;
            Thread.sleep(100);
        }
        takeScreenshot("stuck");
        throw new AssertionError("waited too long for " + what + ", the game shows " + onClient(c -> String.valueOf(c.screen)));
    }

    /** Wait until this screen is open, or none if it's null. */
    void waitForScreen(Class<? extends Screen> type) throws Exception {
        waitFor(type == null ? "no screen" : type.getSimpleName(), c -> type == null ? c.screen == null : type.isInstance(c.screen));
    }

    void createWorld() throws Exception {
        client.execute(() -> client.createWorldOpenFlows().createFreshLevel(
            "checks",
            new LevelSettings("checks", GameType.CREATIVE, false, Difficulty.NORMAL, true,
                new GameRules(/*GAME_RULES*/), WorldDataConfiguration.DEFAULT),
            new WorldOptions(1, false, false),
            access -> access./*FLAT_WORLD*/.value().createWorldDimensions()/*LAST_SCREEN*/
        ));
        waitFor("the world", c -> c.player != null && c.level != null && c.screen == null);
    }

    private void call(Object handler, Class<?> type, String name, Object... values) throws Exception {
        for (Method method : type.getDeclaredMethods()) {
            if (method.getName().equals(name) && method.getParameterCount() == values.length) {
                method.setAccessible(true);
                method.invoke(handler, values);
                return;
            }
        }
        throw new NoSuchMethodException(name);
    }

    /** Press and let go of a mouse button, at the mouse's place. */
    void pressMouse(int button) throws Exception {
        long window = onClient(c -> c.getWindow().getWindow());
        for (int action : new int[] {GLFW.GLFW_PRESS, GLFW.GLFW_RELEASE}) {
            onClient(c -> {
                call(c.mouseHandler, MouseHandler.class, "onPress", window, button, action, 0);
                return null;
            });
            waitTicks(2);
        }
    }

    /** Click a spot, counted from the top left corner of a screen of this size. */
    void click(int width, int height, int x, int y) throws Exception {
        onClient(c -> {
            long window = c.getWindow().getWindow();
            double scale = c.getWindow().getGuiScale();
            double atX = ((c.screen.width - width) / 2 + x) * scale, atY = ((c.screen.height - height) / 2 + y) * scale;
            // The game ignores the first move after the mouse was let out of the world
            for (int i = 0; i < 2; i++) call(c.mouseHandler, MouseHandler.class, "onMove", window, atX, atY);
            call(c.mouseHandler, MouseHandler.class, "onPress", window, 0, GLFW.GLFW_PRESS, 0);
            call(c.mouseHandler, MouseHandler.class, "onPress", window, 0, GLFW.GLFW_RELEASE, 0);
            return null;
        });
        waitTicks(5);
    }

    void pressKey(int key) throws Exception {
        onClient(c -> {
            for (int action : new int[] {GLFW.GLFW_PRESS, GLFW.GLFW_RELEASE}) {
                c.keyboardHandler.keyPress(c.getWindow().getWindow(), key, 0, action, 0);
            }
            return null;
        });
        waitTicks(1);
    }

    void type(String text) throws Exception {
        for (char letter : text.toCharArray()) {
            onClient(c -> {
                call(c.keyboardHandler, KeyboardHandler.class, "charTyped", c.getWindow().getWindow(), (int) letter, 0);
                return null;
            });
        }
        waitTicks(1);
    }

    void closeScreen() throws Exception {
        onClient(c -> {
            if (c.screen != null) c.screen.onClose();
            return null;
        });
        waitForScreen(null);
        waitTicks(5);
    }

    void takeScreenshot(String name) throws Exception {
        Path file = client.gameDirectory.toPath().resolve("screenshots").resolve(name + ".png");
        CompletableFuture<Object> saved = new CompletableFuture<>();
        onClient(c -> {
            Files.deleteIfExists(file);
            Screenshot.grab(c.gameDirectory, name + ".png", c.getMainRenderTarget(), saved::complete);
            return null;
        });
        saved.get(SECONDS, TimeUnit.SECONDS);
    }

    /** Leave the game the way its own button does, or by force if that doesn't work. */
    void quit() throws Exception {
        client.execute(client::stop);
        Thread.sleep(30_000);
        Runtime.getRuntime().halt(1);
    }
}
