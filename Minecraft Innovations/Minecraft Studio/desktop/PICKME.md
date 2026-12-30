# Pick me!

**Charlie picked Compose Desktop: "Compose 100,000%".** Layer 4 continues with that one.

This is how we found out. Layer 4 of the [roadmap](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Minecraft%20Innovations/Minecraft%20Studio/STUDYME.md#roadmap) said "JavaFX or Compose Desktop", so we built the same small window twice. The JavaFX one has done its job and is gone. It's still in the repo's history, in [pull request #124](https://github.com/EvangAI-777/Fun-Innovation/pull/124).

## Try it

GitHub builds it for Windows after every change here.

1. Open the newest green run of [Minecraft Studio desktop](https://github.com/EvangAI-777/Fun-Innovation/actions/workflows/mcstudio-desktop.yml). You have to be signed in to GitHub.
2. Download `mcstudio-desktop` at the bottom, and unzip all of it.
3. Double-click `compose/build/app/StudioCompose/StudioCompose.exe`.

From v0.6.0 on, it also comes with every [release](https://github.com/EvangAI-777/Fun-Innovation/releases), as `mcstudio-window.zip`. Unzip that and double-click `StudioCompose/StudioCompose.exe`.

It needs no Java and no installation. It isn't signed, so Windows may ask whether you trust it.

## What to try

Both windows could do exactly the same things:

- Drag the picture, zoom with the wheel, and press Turn and Fit.
- Click a mob, a structure piece or a particle to see it. Yes, the chicken is in there.
- Search in the Explorer.
- Double-click a property, change it, then undo it. Try a word where a number belongs.
- Grab a panel by its title and drop it somewhere else. The window remembers where it was.
- Switch between light and dark.
- Open and save a mod.

New in the Compose one since then:

- Press New to start a mod of your own. If you have changes that would be lost, the window asks first.
- Press Shortcuts, click one, and press the keys you want for it. The window remembers them.
- Press Add, pick a block, an item, a mob or a recipe, and say what it should be like. It works as it is, and everything about it can be changed.
- Click a list in the properties to open it. The + puts one more in, and the × takes one out.
- Take out removes the whole thing you picked. Undo brings it back.
- Press Export, pick a loader, and get a whole project. The window doesn't look for mistakes yet, so run `mcstudio validate` or press Check in `mcstudio.exe` first.
- Change `mc_version` in the mod's properties to 1.21.11 or 26.4.1, and export for the newest Minecrafts.

What counted was how it feels: does it scroll nicely, does the text look good, is it nice to drag things around?

## What we measured

| | JavaFX | Compose Desktop |
|---|---|---|
| Size of the app on Windows | 85 MB | 104 MB |
| Drawing the village once, on GitHub's Windows | 39 ms | 14 ms |
| Starting it and clicking through everything there | 15.0 s | 10.9 s |
| Code for this window | about 410 lines | about 465 lines |

GitHub's computers have no real graphics card, and each number is from one run. On your own computer both should be faster.

| | JavaFX | Compose Desktop |
|---|---|---|
| Trees, tables and split panels | Come with it | We made our own, so they look the way we want |
| How it looks | Styled with CSS | Styled in Kotlin |
| Embedding Minecraft later (Layer 7) | Not tried yet | Not tried yet |

## How it's built

- `shared/` has everything that isn't a window: the mod itself, undo, the panels, and drawing blocks. Both windows used it.
- `shared/src/main/kotlin/model/` is what a mod is made of: blocks, items, mobs, recipes and everything else. It checks every value like the Python side, and saves the same file, letter for letter.
- `shared/src/main/kotlin/codegen/` writes the Java and the data files, and `export/` makes whole projects of them: Fabric, Quilt, Forge, NeoForge, Architectury, data packs and resource packs.
- `compose/` is the window.
- The village and the particles are saved pictures from the Python side, made by `tools/save_pictures.py`.
- `tools/save_mods.py` asks Python what becomes of 3,292 mods, most of them with something missing or wrong. A test has Kotlin do the same ones. With `--all` it's 9,372. The two differ in one thing: Python lets a `null` pass in many places where it means nothing, and Kotlin says which one it is.
- `tools/save_exports.py` has Python export those mods, each for another loader and Minecraft version, and the example mod for all of them. A test has Kotlin make the same files: every line, every pixel and every structure. If something is different, `--files` saves the files too, and then the test says which line it is. With `--everywhere` every mod goes to every loader and version. On 2026-12-29, when 1.21.11 and 26.4.1 came to the window, that was 96,696 exports, and all of them were the same.
- `--check` also exports the example mod from the window itself, for every loader and every Minecraft version. When a loader doesn't have a version, the window has to say so and make no files.
- Those exports go into the real game as well, since 2026-12-30: `python tests/build_exports.py --window some_folder`, from the Studio's folder, builds them and runs their data, server and game window. How far it is stands in `STUDYME.md`, under "Checked against the real game".

Layer 4 goes in four steps:

- [x] The mod data moves to Kotlin
- [x] The exporters move to Kotlin, all 7 of them. Each makes the same files as the Python one
- [x] Adding things in the window: blocks, items, mobs and recipes, and editing lists
- [x] Your own keyboard shortcuts, and everything for the v0.6.0 release. Charlie makes the release itself, and did on 2026-12-28

And since then:

- [x] Minecraft 1.21.11 and 26.4.1 in the window, for every loader that has them

With Java 21 and Gradle 9.9: `gradle :compose:run`, `gradle :shared:test` for the tests, and `gradle :compose:packageApp` for a finished app. Start the app with `--check some_folder` to let it click through itself.

*Modular: this belongs to Minecraft Studio, a small repo of its own inside [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation). Take the project's folder out and it still works, these documents included. So does this `desktop/` folder alone. Only the scripts in `tools/` ask for the Studio itself (`pip install` its folder).*

---

*Both windows built by Claude (Opus 5.6), and picked by Charlie, December 2026. Minecraft 1.21.11 and 26.4.1 came to the window by the same two, December 2026. So did the round that plays the window's exports in real Minecraft, on every version. Made with [Compose Multiplatform](https://www.jetbrains.com/compose-multiplatform/) by JetBrains.*
