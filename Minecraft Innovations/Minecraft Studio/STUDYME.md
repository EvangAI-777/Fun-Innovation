# Minecraft Studio

Roblox has 70 million daily active users, and a significant percentage of them are *creators*. That's not because Roblox is a better game than Minecraft. It's because Roblox has Studio.

Minecraft modding is one of the most productive creative communities in software history. And the tooling is decades behind what Roblox gives its creators out of the box. A thirteen-year-old can open Roblox Studio and have a working multiplayer game in an hour. A Minecraft modder needs a JDK, a Gradle buildscript, decompiled source, and 60 seconds of patience every time they change a line of code.

Minecraft Studio would be the ladder over that cliff face.

## What It Is

A standalone integrated development environment for Minecraft mod creation. One application. Download, install, open, create. Visual editors for the 80% case. Full code access for the 20% that needs it. An embedded Minecraft instance running your mod in real time with hot-reload. Export to any modloader with one click.

```
+---------------------------------------------------------------+
|  Minecraft Studio                                    [- o x]  |
+----------+------------------------------------+---------------+
|          |                                    |               |
| Explorer |         3D Viewport                |  Properties   |
|          |                                    |               |
| > Blocks |   [Live preview of your mod        |  Block: Stone |
| > Items  |    running in an embedded          |  Hardness: 1.5|
| > Entities    Minecraft instance]             |  Blast Res: 6 |
| > World  |                                    |  Tool: Pickaxe|
| > Recipes|                                    |  Drop: Cobble |
| > Events |                                    |  Light: 0     |
|          |                                    |  Flammable: No|
+----------+---------+--------------------------+---------------+
|  Code Editor       |  Visual Editor                          |
|                    |                                          |
|  @Mod("mymod")     |  [Recipe grid]  [Loot table tree]       |
|  public class ...  |  [World gen visual]  [GUI builder]      |
+--------------------+------------------------------------------+
|  Console / Output / Build Log                      [Play >]  |
+---------------------------------------------------------------+
```

## Components

| Component | What It Does | Location |
|-----------|-------------|----------|
| Explorer Panel | Registry-organized project tree -- Blocks, Items, Entities, World Gen, Recipes, Loot Tables, Events, GUI, Networking, Data Packs, Resource Pack | `src/explorer/` |
| 3D Viewport | Embedded Minecraft instance with hot-reload and editor overlays (chunk boundaries, entity AI, block state, redstone, world gen debug, freeze frame) | `src/viewport/` |
| Code Editor | Full Java 21+ / Kotlin IDE with Minecraft-aware autocomplete, Mojang/Yarn/MCP mappings, live error checking, refactoring, mixin assistant | `src/editor/` |
| Visual Editors | No-code tools for recipes, loot tables, world gen, entity AI, GUIs, and particles -- each generates clean Java/Kotlin behind the scenes | `src/visual/` |
| Export Engine | Build once, export for any modloader (Forge, NeoForge, Fabric, Quilt, Data Pack, Resource Pack, Architectury multiloader) | `src/export/` |
| Test Harness | Automated testing inside the embedded instance, performance profiler, multiplayer simulation, version matrix testing | `src/testing/` |
| Abstraction Layer | Studio API that maps to modloader-specific implementations at export time | `src/abstraction/` |

## The Visual Editors

These are the tools that don't exist anywhere in the Minecraft modding ecosystem today.

| Editor | What It Replaces | What You Actually Do |
|--------|-----------------|---------------------|
| Recipe Editor | Hand-written JSON | Drag items into a 3x3 grid, set output, done |
| Loot Table Editor | Nested JSON nightmares | Tree view with probability sliders and condition checkboxes |
| World Gen Editor | Inscrutable density function JSON | Node graph like Blender shader nodes + live biome parameter scatter plot |
| Entity AI Editor | Goal selector Java code | Flowchart of behavior priorities, drag to reorder |
| GUI Editor | AbstractContainerScreen coordinate math | WYSIWYG drag-and-drop screen builder |
| Particle Editor | ParticleType boilerplate + trial-and-error | Live 3D preview with sliders for everything |
| Texture Editor | A paint program, a folder and a restart | Paint on 16x16 and see it on the block, the item or the mob while you draw |
| Seed Scrubber | Making new worlds until one looks right | Drag through seeds, see the biome map, and jump to where two biomes meet |
| Server Settings | A config file, a wiki page and a guess | For server owners: every setting of a mod with its explanation and its limits, no code |

Every visual editor generates clean, readable code behind the scenes. If you never open the code tab, you can still make a mod. If you do open it, you see idiomatic Java/Kotlin that you can customize further. Visual tools for accessibility, full code access for power.

## Modloader Export

Build once. Ship everywhere. The modloader wars become irrelevant for creators.

| Target | Output |
|--------|--------|
| Forge | ForgeGradle project for Minecraft 1.21.4, 1.21.3, 1.20.4 or 1.20.1, and for 1.21.11 and 26.4.1 |
| NeoForge | ModDevGradle project for Minecraft 1.21.4, 1.21.3 or 1.20.4, and for 1.21.11 and 26.4.1 |
| Fabric | Fabric Loom project for Minecraft 1.21.4, 1.21.3 or 1.20.4, and for 1.21.11 and 26.4.1 |
| Quilt | Quilt Loom project for Minecraft 1.21.4, 1.21.3 or 1.20.4, and for 1.21.11. 26.4.1 follows when Quilt Loader is ready for it |
| Data Pack | Vanilla data pack, 1.20 to 1.21.4, 1.21.11 and 26.4.1 |
| Resource Pack | Vanilla resource pack, 1.20 to 1.21.4, 1.21.11 and 26.4.1 |
| Multiloader | Architectury project for Minecraft 1.21.4 and 1.21.3 (Fabric and NeoForge) or 1.20.4 (Fabric, NeoForge and Forge), and for 1.21.11 and 26.4.1 (Fabric and NeoForge) |

See [`ARCHITECTURE.md`](./Design/ARCHITECTURE.md) for the full technical design and [`MCME.md`](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Minecraft%20Innovations/MCME.md) for the theme overview.

## Technical Stack

- **Java 21+** -- core language (matches Minecraft)
- **Kotlin** -- first-class alternative language support
- **Compose Desktop** -- IDE shell and UI framework
- **Embedded Minecraft client** -- classloader isolation with hot-reload hooks
- **Eclipse ECJ / Kotlin compiler daemon** -- incremental compilation for sub-second rebuild
- **Mojang mappings + intermediary** -- decompiled source browsing and autocomplete
- **AST manipulation** -- modloader-specific code generation from abstraction layer
- **Gradle daemon** -- final export builds (exported projects are standard Gradle projects)
- **SQLite** -- project metadata, asset registry, undo history
- **Git integration** -- built-in version control

## Hard Problems

1. **Hot-reload cycle** -- Minecraft wasn't designed for class hot-swapping. Solution: custom classloader that isolates mod classes from Minecraft core, discard and recreate on recompile while preserving instance state.
2. **Abstraction layer completeness** -- Thin enough that exported code is readable, complete enough that 95% of mod functionality doesn't require loader-specific code.

## Roadmap

Minecraft Studio is built in layers. Each layer is fully functional and testable on its own before the next begins. The earlier versions of this plan are in [`HISTORY.md`](./Design/HISTORY.md).

| Layer | Name | What It Delivers | Status |
|-------|------|-----------------|--------|
| **1** | **Data Model + Export Engine** | Complete mod content model, Java code generation, multi-loader project export, entity/worldgen codegen, lang files, tags, creative tabs, CLI | **v0.3.0 -- complete** |
| **2** | **Abstraction Layer** | Events, configs, advancements, sounds, commands, block entities, data attachments, packets, screens, and the Quilt, Architectury and resource pack exporters | **v0.4.0 -- complete** |
| **3** | **Visual Editors (headless)** | Recipe, loot table, entity AI, world gen, terrain, structure, block, item, GUI, particle and texture editors, looks for blocks and colors for the world, a seed scrubber and settings for server owners -- as programmatic APIs with undo that generate model objects (no GUI yet), plus the validation engine they share | **v0.5.0 -- complete** |
| | **Binary Milestone** | `mcstudio.exe` — x64 desktop IDE with Roblox Studio-inspired panel UX. Export engine modules compiled via PyInstaller/Nuitka, built by GitHub Actions CI | **v0.5.1 -- released**, with the first window. Built and tried out on Windows for every change |
| **4** | **IDE Shell + Explorer** | Compose Desktop application frame, Explorer panel, Properties panel, project management | **v0.6.0 -- released**, as `mcstudio-window.zip`. It started with the same window built in JavaFX and Compose, and [Charlie picked Compose](./desktop/PICKME.md) |
| **5** | **Code Editor** | Embedded Java/Kotlin editor with Minecraft-aware autocomplete, ECJ incremental compilation | Planned |
| **6** | **Visual Editor GUI** | Wire the Layer 3 APIs into interactive Compose panels with drag-and-drop | Planned |
| **7** | **3D Viewport** | Embedded Minecraft client with classloader isolation and hot-reload | Planned |
| **8** | **Testing + Publishing** | In-viewport test harness, performance profiler, one-click CurseForge/Modrinth publish | Planned |
| | **Fonts and Design** | Fonts and design work, so the Studio looks more like Minecraft, looks better, and looks more professional | Later on |

## Status

### Layer 1: Data Model + Export Engine -- v0.3.0 (complete)

Zero external dependencies. Python 3.10+. `pip install -e .` then `mcstudio` to use.

**Data model** (`mcstudio.model`):

| Module | What it does |
|--------|-------------|
| `project` | Complete mod project container with JSON save/load, registry management, Java class/package name generation, creative tab label, duplicate ID enforcement across all registries |
| `block` | Block definitions -- 14 material types, hardness, resistance, luminance, tool requirements, drops, collision, transparency, tags. Resource location ID validation |
| `item` | Item definitions -- stack sizes, creative tabs, food properties (nutrition, saturation, meat, always-edible), tool properties (tier, damage, speed, durability), tags. Resource location ID validation |
| `recipe` | All 8 vanilla recipe types -- shaped, shapeless, smelting, blasting, smoking, campfire cooking, stonecutting, smithing transform -- plus brewing, and recipe types of your own |
| `loot` | Loot tables with pools, weighted entries (items, tags, other tables or nothing), conditions such as biome, looting and tools, and functions such as NBT, enchanting and exploration maps |
| `entity` | Entity type definitions -- 8 base classes (LivingEntity through TamableAnimal), 19 AI goal types (with a choice of whom to attack or flee from, and an owner to follow, defend and obey), entity attributes, spawn rules with biomes, light, blocks, height and mob categories, hitbox dimensions |
| `worldgen` | World generation -- biomes with multi-noise parameters (temperature, humidity, continentalness, erosion, depth, weirdness), sky/fog/water/grass colors, 11 feature types, placement configs with height ranges |
| `terrain` | The land of the mod's dimension -- a graph of density functions, noises of your own, sea level, and what the ground, the sea and the surface are made of |
| `structure` | Structures -- pieces made of blocks, jigsaws between them, weighted pools, processors for decay and swapped blocks, and which biomes they are built in, how often and how deep |

### Layer 2: Abstraction Layer -- v0.4.0 (complete)

Building on Layer 1's foundation with cross-cutting mod features: events, configs, advancements, sounds, commands, block entities, data attachments, packets, screens, and three new exporters.

**New model types** (`mcstudio.model`):

| Module | What it does |
|--------|-------------|
| `advancement` | Custom advancements -- display (icon, title, description, frame), criteria with trigger types (inventory_changed, placed_block, player_killed_entity, etc.), requirements (AND/OR logic), parent chains |
| `event` | Event handler model -- 14 event types (player join/leave/respawn, block break/place, entity spawn/death, server lifecycle, world tick/load), priority levels, custom body lines |
| `config` | Typed mod configuration -- ConfigEntry (bool/int/float/string with defaults, comments, min/max ranges), ConfigSection, ModConfig. Per-loader codegen |
| `sound` | Sound events -- one or more files with volume, pitch, weight and streaming, subtitles, hearing range. Mobs can use them by name |
| `command` | Commands as a tree of words and typed arguments, with permission levels, aliases, replies that fill in the arguments, and custom body lines |
| `block` (block entities) | Blocks that remember things -- saved fields, inventories with a vanilla or custom screen, comparator output, code that runs every tick, values that players' games can see |
| `attachment` | Extra saved data on players, entities, chunks and worlds, kept or lost on death |
| `packet` | Messages between the server and players' games, with typed fields and code for when they arrive |
| `screen` | Container screens -- slots, buttons, labels that show live values, progress bars, text fields and images. Opened by a block or by code |
| `data` | The typed fields that block entities, attachments and packets share |

**New code generation** (`mcstudio.codegen`):

| Module | What it does |
|--------|-------------|
| `events` | Per-loader event handler Java class generation. Fabric/Quilt: callback-based registration (ServerPlayConnectionEvents, PlayerBlockBreakEvents, etc.) with priorities as event phases. Forge: @SubscribeEvent on MinecraftForge.EVENT_BUS. NeoForge: @SubscribeEvent on NeoForge.EVENT_BUS |
| `config` | Per-loader config class generation. Forge: ForgeConfigSpec.Builder, NeoForge: ModConfigSpec.Builder, both with defineInRange, comments, sections. Fabric/Quilt: JSON config class that reads the file in the config folder at startup, keeps numbers in range and writes a default file if there is none |
| `commands`, `block_entity`, `attachments`, `network`, `screens` | The Java for the models above, each in the loader's own way: Fabric attachments, NeoForge attachments or Forge capabilities, payload types, plain channels or Architectury's network manager |
| `datagen` | `RecipeProvider` and `LootTableProvider` classes for people who go on in code: change them, run `gradle generateData`, and the mod's JSON files follow |
| `compat` | What differs between Minecraft 1.20.x and 1.21.x: registry keys, food and tool classes, data pack folders and formats |

**New exporters** (`mcstudio.export`):

| Module | What it does |
|--------|-------------|
| `quilt` | Full Quilt Loom project export -- quilt.mod.json (schema_version 1, quilt_loader section), ModContainer-based initializer. Where Quilt has its own library (QSL) for the Minecraft version, the mod is built on that and on Quilted Fabric API: that's 1.20.4 today. QSL's newest version is for 1.21.1, so for 1.21.3, 1.21.4 and 1.21.11 it's Fabric API, which runs on Quilt Loader. As soon as QSL has them, they get it with one line |
| `architectury` | One Gradle project that builds the mod for several loaders. The `common` module has all the content, written against the Architectury API. The `fabric`, `neoforge` and `forge` modules start it, and have what Architectury has no working way to share: data attachments, brewing, what draws the particles, and the features and mobs that go into biomes. (It does have APIs for biomes and particles, but our checks in the real game showed that the first does nothing on NeoForge, and the second does nothing on 1.21.4.) Architectury has no event priorities, so handlers run in priority order within your own mod |
| `resourcepack` | Standalone resource pack export -- pack.mcmeta, blockstate/model JSONs, other looks for your blocks and Minecraft's, color filters and shaders, lang file, placeholder textures, sounds.json with the mod's sounds and a placeholder for each |

**Export engine additions** (all exporters):
- Advancement JSON export under `data/<mod_id>/advancement/`
- Event handler class generation with mod class registration calls
- Config class generation with loader-specific patterns
- Advancement lang entries auto-generated

1845 passing tests across 34 test files. 7 export targets: Fabric, Forge, NeoForge, Quilt, Architectury, Data Pack, Resource Pack.

**Checked against the real game.** [`tests/build_exports.py`](tests/build_exports.py) exports one mod that uses every model type and option, and builds it with Gradle for all 16 loader and version combinations. With `--run` it also starts Minecraft's own test server with each mod in it, and checks that everything registered, loaded, spawned and generated, that commands answer, block entities and attachments save, packets and menus work, and terrain and structures match the editors' previews block for block, the biomes are where the seed scrubber says, and settings that a server owner changed count. With `--look` it opens the real game window, walks up to the mod's blocks and mobs, clicks through its screens and takes pictures (on every loader and version, through the same mouse and keyboard code a player uses). It needs Gradle, Java 17 and 21 and a big download, so it's a script to run by hand and not part of `make test`:

```bash
python tests/build_exports.py --run                 # everything
python tests/build_exports.py fabric-1.21.4 --run   # one target
python tests/build_exports.py --look                 # play it
python tests/build_exports.py --data                 # generate its data from Java
```

**Fabric for 1.21.11 and 26.4.1** goes through all the same checks, so that makes 18 combinations. These two need Gradle 9 and Java 25. If your `gradle` is an older one, put the command for the new one in the environment variable `NEWER_GRADLE`.

**The new window's own exports, in the real game too.** The Kotlin window's files were always compared with Python's, and Python's were the ones that went into Minecraft. With `--window` the same checks take the mods that the window itself exported:

```bash
StudioCompose --check window-exports                                                        # the window exports every version
python tests/build_exports.py fabric-26.4.1 --look --window window-exports                  # and one of them gets played
```

As of 2026-12-30, 1.21.11 and 26.4.1 are through for every loader that has them: 27 runs (9 mods, each with data, server and game window), all passed. The older versions are running.

At 01:25 UTC that day 69 of 75 are through, and three of the older ones stopped: the server check of Fabric, NeoForge and Quilt on 1.20.4. It's the crafter again ("The crafter that wasn't there yet"), from the other side. The window exports one and the same mod for every version, with a crafter in every hall. The check counts blocks with Python's test mod, which leaves the crafters out on 1.20.4, and those three servers have the experiment switched on. So the village has crafters, and the list says air. Next: with `--window` the check gets its list from the window's own mod, and these run again.

That's in since 01:24 UTC. Fabric and NeoForge pass on 1.20.4 with it. Forge on 1.20.4 had passed without it, because its test server has the experiment off, and there the check expects air. Quilt, Forge and Architectury on 1.20.4 are running again with it.

**All 75 are through since 01:55 UTC on 2026-12-30.** That's 25 mods, each with data, server and game window, and Quilt, Forge and Architectury on 1.20.4 passed with the new check, too.

All 75 were green, and there was still something in the logs. Quilt Loader said on every start that our mod "is not included in the loom 'mods' block! This will be an error in a future version of Loader!" It was right, and it said so on all four Quilt versions. The build file names the mod and its code now, from Python and from the window, and the 12 Quilt runs go again. So a round's logs get read, too, and not only its results.

**Those 12 are through since 02:10 UTC on 2026-12-30.** Quilt on 1.20.4, 1.21.3, 1.21.4 and 1.21.11, each with data, server and game window, all passed, and Quilt's line is gone from all 12 logs. Still to do for them: their new pictures next to the ones from before the fix, and then all of `make test` once more, because the fix came after the last full run.

Both are done, too. The 44 new pictures show the same as the 44 from before the fix: only the particles and the recipe that pops up first land differently, and in the End the advancement is in the picture now. And all 3,160 tests of the repo pass.

Charlie asked whether that really means every check. The list for this round, before its PR:

- all 25 pairs of loader and version, each with data, server and game window
- the data pack and the resource pack on their own (`try_packs.py`, `try_window.py`), which were not among the 75 runs (the packs pass on the real server and in the game window, on 1.21.11 and 26.4.1. The window needs a screen of exactly 1280x720: on a higher one the hotbar slides into the part that the check looks at, and it complains about colors that are supposed to be there)
- every picture looked at by eye, next to an older one (done: 341 pictures, side by side for all loaders and versions, and compared by numbers with the round of the day before. Every loader shows the same on the same Minecraft. The big differences to the day before are the End, which was photographed too early then, and NeoForge 1.20.4, which still had its bug in that round)
- the loaders next to each other on the same Minecraft: generated data and server results (the data is done: every file that Fabric has is on the other loaders, too, and says the same, apart from the "count: 1" that NeoForge writes out in three cooking recipes on 1.21.3 to 1.21.11. Forge and NeoForge have 28 files more, because they add land to biomes with files. On the servers, all 31 say "SERVER CHECKS PASSED", and this is what's in their logs as errors: a `server.properties` that isn't there yet, new mobs without a data fixer on 1.20.4 (Fabric, Quilt and Architectury's Fabric half), and Quilt's word about its `mods` block, which was ours after all and is fixed)
- the Kotlin tests, the window's own `--check`, all of `make test`, and `make test-modular`

Not covered: the two packs on their own in 1.20 to 1.21.4. Minecraft's own test server for packs is there since 1.21.5. On those versions the same files are tried inside the mods.

**NeoForge for 1.21.11 and 26.4.1** does the same, and with it there are 20. For 26.4.1 there are only beta versions of NeoForge so far, and we use 26.4.1.7-beta.

**Forge for 1.21.11 and 26.4.1** as well, and now there are 22. Forge changed a lot on its own since 1.21.4: every event has a bus of its own, and its Gradle plugin is a new one.

**Quilt for 1.21.11** makes it 23. For 26.4.1 the Studio says that Quilt doesn't have it yet: Fabric API needs Fabric Loader 0.20 there, and the newest Quilt Loader stands in for 0.19.5.

**Architectury for 1.21.11 and 26.4.1** makes it 25, each with a Fabric and a NeoForge half. The Fabric half runs on Quilt, too, tried on 1.21.11.

**Cross-loader checks.** Every loader gets the same test mod, so they can check each other. We lay the files, the generated data, the server's answers and the pictures of one loader next to another's on the same Minecraft, and next to the same loader's on another version. Whatever is different needs a reason. That's a comparison by hand, on top of what the script checks by itself, and here is what it told us with NeoForge:

- The land was off by 0.00001 on NeoForge 1.21.11 and exact on Fabric 1.21.11, so it was the loader and not our preview.
- The particles were wrong on 26.4.1 on both loaders and right on 1.21.11, so it was our own code for 26.4.1. The fix helped Fabric, too.
- A graphics error in the log was there on both loaders. It's only about a mouse cursor that a pretend screen doesn't have.

And with Forge:

- The land on 1.21.11 is off by the same 0.00001 as NeoForge's. Forge's Minecraft has the same rougher number in it.
- The recipes that Forge writes are the same as NeoForge's. On 1.21.11 it only leaves out a "count: 1".
- "The server is starting" was in NeoForge's log and not in Forge's. Forge doesn't say it on a test server, and in the real game it does.
- The pictures match, block for block and word for word.

And with Quilt, next to Fabric on 1.21.11:

- Only what belongs to Quilt is different: its Gradle plugin, its loader, `quilt.mod.json`, and a mod class that knows its Quilt container.
- The generated data is the same, byte for byte.
- The pictures match. Only the player's number, the counters and the sparkles are different, and those are different every time.

And then with every loader at once. Charlie asked for all the older versions in the same round, and then the cross-checks: 51 runs on 1.20.1 to 26.4.1.

- 50 passed. The other one was a real bug: on NeoForge 1.20.4 a repainted gold block stayed gold. More about it is in the table further down.
- The generated data is the same on every loader. NeoForge only writes out a "count: 1".
- The End was blue in some pictures and black in others, and all of them had passed. The pictures were taken before the End's ground was there, and until then the game borrows the blue fog of the plains. The check waits for the ground now, and the End is dark.

**The packs on their own, for 1.21.11 and 26.4.1.** Two scripts put the data pack and the resource pack into Minecraft without any mod loader. The first one looks at the land, the village and the loot that come out of it. The second one opens the real window with a filter that takes all color away, and counts what still has some. They need Java 21 and 25:

```bash
python tests/try_packs.py    # the data pack, in Minecraft's own test server
python tests/try_window.py   # the resource pack, in the real game window
```

### Layer 3: Validation engine -- v0.5.0 (complete)

`mcstudio validate my_mod.json` looks for mistakes in a project in under a second, so you don't find them when the build fails or the server crashes:

```
error: recipe 'sword': ingredient 'minecraft:dimond' isn't an item in Minecraft 1.21.4. Did you mean 'minecraft:diamond'?
warning: entity 'beast': can attack but never picks a target. Add a hurt_by_target or nearest_attackable_target goal

My Mod: 1 error and 1 warning
```

- **Errors** can't work: the build fails, or Minecraft crashes, rejects the thing or quietly replaces it. **Warnings** load fine, but probably aren't what you meant.
- `mcstudio export` checks first, and stops when there are errors. `--force` exports anyway.
- From Python, `mcstudio.validate.validate(project)` returns the same list. The visual editors use it too.

It checks that every value has the right type, every reference (recipes, drops, loot, icons, spawn biomes, tags, temptation items), IDs that clash with each other or turn into the same Java name, recipe patterns and stack sizes, mob goals and attributes, biome colors and climates, feature placement, advancement parents and requirements, event handler names and config ranges. Things from other mods can't be looked up, so those are left alone.

The spelling suggestions come from Minecraft's own reports for 1.20.1, 1.20.4, 1.21.3, 1.21.4, 1.21.11 and 26.4.1, so it knows that `grass` became `short_grass`. [`tests/update_vanilla_ids.py`](tests/update_vanilla_ids.py) rebuilds that list.

What counts as an error isn't a guess. We gave real Minecraft servers about 50 deliberately broken recipes, loot tables, advancements and world features, and compared what the game rejected with what the validator said. One of them, a crafting recipe with an empty grid, takes the whole server down.

### Layer 3: Undo, and the recipe, loot table, entity AI, world gen, terrain, structure, block, item, GUI, particle and texture editors (done)

The visual editors get their brains first and their windows later. Everything goes through an `EditSession`, so everything can be undone:

```python
from mcstudio.visual import EditSession, RecipeEditor

session = EditSession(project)
editor = RecipeEditor(session, "ruby_sword")
editor.place(1, "ruby")              # slots 0 to 8, like the crafting grid
editor.place(4, "ruby")
editor.place(7, "minecraft:stick")
editor.set_result("ruby_sword")
editor.problems()                    # what the validation engine thinks of it
editor.save()                        # one step
session.undo()
```

- **Undo and redo** work on the whole project. A change that goes wrong halfway never happened, a dragged slider is one step, and the session knows whether there is anything to save.
- **The recipe editor** works out the pattern and key by itself, and leaves out empty rows and columns so the recipe works anywhere in the grid. You can drag items between slots, turn a recipe into another kind, and search a list of the mod's and Minecraft's items and tags. It makes all nine recipe types, including brewing: mods can add their own potions, and every loader gets the code that teaches a brewing stand to make them. The result can carry extra data, such as `{Charge:5}`. If your mod has its own machine, `RecipeTypeEditor` makes a new recipe type for it: pick how many slots it has and which values each recipe needs, like a time. The mod gets a Java class that finds the right recipe for what's in the machine, on every loader.

- **The loot table editor** (`LootTableEditor`) shows a table as a tree of pools and entries. Drag an entry's chance to 25% and it works out the weights, and `average_drops()` tells you what a chest really gives, luck, random chances and tables inside tables included.

- **The entity AI editor** (`EntityEditor`) keeps a mob's behavior and its targets as two lists to drag goals around in. It only offers goals that kind of mob can have, and `conflicts()` says when a goal is in the wrong place, such as wandering off in the middle of a fight. It also sets attributes and spawn rules. Tamable animals can now really be tamed: feed one, and it follows, sits and fights for you.

- **The world gen editor** (`WorldgenEditor`) puts biomes on a climate chart. Drag one, and it shows which biome wins where, which ones sit on top of each other, and which one is so crowded that nobody will ever find it. It also shows where a biome's features will be tried, chunk by chunk and height by height, with the same rules as the exported files.
- **The terrain editor** (`TerrainEditor`) shapes the land of your dimension by connecting nodes: noise, height, add, spline, clamp and so on. Start from hills, islands or caves, or from nothing. It refuses connections that go round in a circle. Give the preview a seed and it draws a slice through the land that a player with that seed will find, because it does the same math as Minecraft, down to the random numbers. Our test servers compare the two, block for block.
- **The structure editor** (`StructureEditor`) builds towns out of pieces. Fill and hollow out boxes, put loot in the chests, and join one piece to the next with jigsaws. Pools decide which piece comes next and how often, and processors make a wall crumble or grow moss. Its preview shows what a seed gets: which pieces, which way they turn, and every single block, down to which bricks are missing. Pieces are the files that Minecraft's structure blocks save, so a house you built in the game can come in, and any piece can go out.

- **The block and item editors** (`BlockEditor`, `ItemEditor`) start from templates such as `ore`, `glass`, `bread` or `diamond_axe`, and tell you how many seconds it takes to break your block with each tool. Items can set how good their enchantments get. Making this turned up that an enchanting table on 1.21 refused every tool the Studio exported, because newer versions go by item tags. Exported tools now carry them.

- **The GUI editor** (`ScreenEditor`) drags widgets around with guides they snap to, lines them up, spreads them out and spots overlaps. New slots pick the block's next free slot by themselves, bars and text fields bind to its fields, and a button can now send one of the mod's packets.

- **The particle editor** (`ParticleEditor`) sets a burst's shape, count, speed, spread, gravity, lifetime, collision and color gradient, with presets such as sparks and smoke. Its preview flies the way Minecraft does it: the check in the real game puts a particle exactly where the preview said. Mods get their own particle types, factories and a method that shows the burst to everyone nearby.

- **The texture editor** (`TextureEditor`) paints with a pencil, lines, boxes and a bucket, takes a color out of the picture, shifts, flips and turns it, and roughens a flat color up. Start from stone, ore, bricks, planks or a gem. While you draw, it shows the picture on the block in 3D, next to copies of itself to find the seams, or in the hand. What you draw goes into every export, and what you don't draw keeps its placeholder.

- **Each side of a block** can have a picture of its own: `BlockEditor(session, "ruby_log").set_sides(ends="ruby_log_top")`. It can also be one of Minecraft's, such as `minecraft:block/oak_log`. In the window it's the "Side" menu above the picture, and a new side starts as a copy of the usual one.

- **Looks for blocks** (`LookEditor`) say what a block looks like in each of its states: which model, turned how, or a picture for each side. That works for your own blocks and for Minecraft's. Several looks for the same state take turns by chance, so one stone in ten can have a face. The Studio knows the states of every block in the game, and says which ones you forgot before they show up in purple and black.

- **The colors of the world** (`ColorEditor`) change the whole game: black and white, an old photo, a comic, night goggles, or your own saturation, contrast, brightness, tint and number of shades. It's a real shader that comes with the mod or the resource pack, for every version, and the village in the window shows it right away. Menus, items in the inventory and the chat keep their colors. Two things in the world don't change: the inside of an End portal, and in the Nether and under water, whatever is behind the last chunk that the game loads. The moving picture behind the title screen does change, because it's a world too. Mods that bring their own renderer, such as Sodium or Iris, may leave the filter out.

- **Shaders** that you wrote yourself go into the export too, in place of Minecraft's or next to them. The Studio tells you when the game has no shader with that name.

- **The seed scrubber** (`SeedScrubber`) is a slider through worlds. For each seed it draws the map of your dimension's biomes with the game's own noise, says how much of the land each one gets, finds the nearest one of a kind, and jumps to the next border between two biomes, with a `/tp` command for the real world. It can also search for a seed that starts in the biome you want.

- **Server settings** (`ServerFolder`) are for people who run a server and don't write code. Choose the server's folder, and every mod made with the Studio shows its settings, with the explanation, the default and the limits. Saving changes only the values, and leaves your comments and a copy of the old file. Fabric, Quilt and Architectury mods read the file again after `/reload`, and Forge and NeoForge notice by themselves. In a terminal: `mcstudio server my_server my_mod --set general.max_range=64`.

### Going on in code

Every export has the JSON files, so nobody has to run anything first. For people who go on in Java there is also a `datagen` package, with the same recipes and loot tables written the way Minecraft's own code does it. Change them, run `gradle generateData`, and the files in `src/main/resources` are written again.

Some things can't be said in that kind of Java, such as brewing, recipe types of your own, or results with extra data on 1.20. Those stay JSON, and `generateData` leaves them alone. That needed some care: Minecraft's data generator deletes every file in its folder that it didn't write itself. So it gets a folder of its own, and only what it makes is copied over.

To check it, all 16 exports generated their data for real, and each file was compared with the one the Studio had written: `python tests/build_exports.py --data`.

### The planks that couldn't count

Loot tables can say "three of any planks". Minecraft reads that, nods, and hands over one plank. For an entry that picks one item from a tag, it skips the count and every other function, and it gives each item in the tag the entry's full weight, so eleven kinds of planks push everything else out of the pool. A real server caught this the first time our test mod rolled its loot. The Studio now gives the tag a small loot table of its own (`any_of/minecraft/planks`), and then the count and the weight both do what they say.

### The lake that ended the world

Our favorite find so far is a crash in Minecraft's own code. When the game places a water lake, it checks each spot for frost, up to 15 blocks away from where the lake starts. If the lake starts on the last row or column of a chunk, that check reaches into a chunk that isn't loaded yet, and the server crashes with `Requested chunk unavailable during world generation`.

Vanilla Minecraft never runs into it, because the only lakes it still generates are lava, and those skip the frost check. A mod with a water lake can. It compiled fine, and only showed up once a real server started generating the test mod's world.

The fix: Minecraft Studio's water lakes never start on that last row or column. Lava lakes can still go anywhere.

### The smithing table that wipes your data

On 1.20, a recipe can't say that its result has extra data, so the Studio gives the mod its own recipe reader for that. It worked in the crafting table, the furnace and the stonecutter, and failed in the smithing table. That one makes the item, then replaces the item's data with whatever the old tool had. Reading the recipe file back would never have shown it. Putting a real axe in a real smithing table did. The fix: on 1.20, those smithing recipes add their data last, and it goes on top of the old tool's.

### The ground with no ores

The first world with its own terrain looked right, and every block was where the preview said. Then the older check for ores failed: there weren't any. The test mod's ground is made of a block of its own, and Minecraft only puts ores in blocks it knows as stone. Now the export tells it that your ground counts as stone. If your ground is one of Minecraft's other blocks, the Studio warns you instead.

### The village that matched on the first try

To preview a structure, the Studio has to roll the same dice as Minecraft, in the same order, for every jigsaw it tries. One roll too many and everything after it comes out different. So we built a test village of towers, halls, roofs and altars, wrote down every piece and block the preview expected, and had real servers build the same seed. We were ready for a long night of comparing lists. There was nothing to compare: every piece, every turn and every missing brick was the same, on 1.20.1, 1.20.4 and 1.21.4. The only thing that failed was our own check, which used `/locate` on a test server that has structures turned off.

For the importer we used Minecraft's own buildings. It read 1,146 of the 1,201 in 1.21.4 and wrote them back unchanged. The other 55 have villagers, paintings or other entities in them, which a piece can't hold, so the Studio says that instead of dropping them.

A review by Codex then asked about number types, and "unchanged" turned out to be a bit too proud. Minecraft tells a small number from a big one, and a list of numbers from an array of them, and our copy had forgotten which was which. Our comparison had forgotten too, so it saw nothing wrong. A campfire's cooking times in the Ancient City would have been lost. Now the kinds are kept, also in a saved project, and a second reader that knows them compared all 1,146 again.

Text like `{Charge:5}` had the same kind of problem: we only looked for the two braces. Now the Studio reads it step by step, like Minecraft does. To check that, we made 60,000 strange little texts, most of them broken, and gave them to our reader and to the real one from 1.20.4 and 1.21.4. All three agreed on every single one. For example, `300b` is a word, because it doesn't fit in a byte, and Minecraft is fine with that.

### The brewing stand that eats bottles

Mods can add their own potions now, so the check brews one in a real brewing stand, next to a bottle of plain water that should be left alone. On Forge for 1.21.3 and 1.21.4 the water vanished, bottle and all. That's Forge's own bug in the versions we build with (53.1.0 and 54.1.0): when no recipe fits a bottle, its brewing code hands back nothing instead of the bottle. It happens whatever mods are installed.

### The server that started and tested nothing

Checking the Architectury export on Forge 1.20.4 took three tries. First the server wouldn't start, because half of a sound library was missing and Forge got the shared code twice. With both fixed it started up nicely, and it was the wrong server. It was a normal one, waiting for players, and none of our checks were running on it. Forge 1.20.4 picks its test server through a launch target of its own, and the project was asking for the regular one.

The check script now asks for the test server by name. It also never counts "the server started" as a pass: a run only passes once the checks themselves say so.

### The mod with nothing in it

"BUILD SUCCESSFUL", said Quilt, and left a jar of 261 bytes. There was no mod in it. It had been that way on every Minecraft version, for every Quilt export so far, and all our server checks passed anyway, because a test server runs the compiled classes and never opens the jar that a player would download. A check that looks inside the finished jar caught it. The build tool that Quilt exports used (Quilt Loom 1.8.5) quietly makes empty jars with the Gradle version we use. Version 1.11.1 puts the mod back in.

### The sparkles nobody could see

Architectury has a method that tells the game how to draw a mod's particles. In 15.0.3, the newest version for Minecraft 1.21.4, that method has nothing inside it. The mod builds, the server is happy, and the sparkles never show up. Only the game window noticed, because it asked for one particle and got nothing back. Architectury exports now register their particles with Fabric, NeoForge and Forge directly, the way they already did for biomes and brewing. On 1.20.4 Architectury's own method works.

### The path that ran off the edge

A village path should follow the land, uphill and down, so the server check builds one and looks for it on the ground. On Forge 1.20.4 and 1.20.1 it was missing. The first two theories were wrong, and the real reason was the check itself: it only let Minecraft place blocks within the height of the village. When the hill next door was taller than that, the path up there was cut off. In a real world nothing cuts it off, and the exported mod had been right all along.

### The calf that won an argument

A review by Codex said the mob AI editor had a mistake: a calf that follows its parent is moving, so that goal should clash with the other goals that move a mob. It sounds right, so we looked at Minecraft's own code. Falling in love claims the mob's legs and eyes. Following a parent claims nothing. The editor shows what the game does, so it stays the way it is. (The same review was right three other times. One of those was a lake of `lava`, written without `minecraft:` in front, that came out as water.)

### The day five Minecrafts were too many

This one is on Claude, not on Minecraft. While the big check was working through all 16 exports two at a time, one server failed. To see whether that was bad luck, Claude started three more copies of it, without stopping the first two. That made five Minecraft jobs at once, each with a build tool and a game that want about 2 GB apiece, on a machine with 16 GB. The machine ran out of memory and shot one of them. The victim was the Architectury 1.21.3 build, which had done nothing wrong. Its log ends with "Gradle build daemon disappeared unexpectedly".

The mod was fine. The lesson: when a test fails right after you start three more servers, count the servers first.

### The hound that didn't notice the chicken

The test mod has a hound that hunts chickens. The check puts a chicken right next to it and waits. One time, on Forge 1.20.4, the hound just stood there, and the check failed. It wasn't broken. In Minecraft, a mob rolls dice before it even looks around: a 1 in 5 chance, every second tick. The check waited 50 ticks, which is 25 rolls, and about once in 265 runs all 25 of them miss. This was the first miss in about 175 runs. The check waits 170 ticks now, so the hound gets 85 rolls, and the chicken gets a few more seconds of peace.

### The crafter that wasn't there yet

The test village has a crafter in every hall. On Forge 1.20.4 the check walked through the village, counted 3,983 blocks, and complained about exactly 10: where the crafters should be, there was air. Fabric and NeoForge on the same Minecraft version had all of theirs.

Nobody had stolen them. In 1.20.4 the crafter is an experiment, a preview of 1.21 that a world has to switch on. Fabric and NeoForge start their test servers with every experiment on, and Forge with none. Without the experiment, Minecraft reads "crafter" in a piece, shrugs, and builds air. The village only gets its crafters from 1.21 on now. We found it because Charlie asked what was still running, and Claude went to look.

### The server that tested nothing, part two

When the Quilt export for 1.20.4 moved to Quilt's own library, its server check failed without a single complaint about the mod. It had started a normal server, which politely asked somebody to accept the EULA, and went home. Quilt's library has a test server of its own, with a switch of its own, and we were still pressing Fabric's. It's the Forge 1.20.4 story from above all over again, with a different hat on. At least the rule from back then held: "it started" doesn't count as a pass.

### The server that tested nothing, part three

NeoForge this time, in the Architectury project for 1.21.11. The mod loaded, the server said "Done (8.813s)!", and then "Server empty for 60 seconds, pausing". It was waiting for players. NeoForge's test server used to start like any other server, and by 1.21.11 it has a program of its own for it. Our normal NeoForge export asks for that one by name. The check for Architectury projects still asked for the old one. Forge, Quilt, NeoForge: that's three loaders now with the same joke.

We found it because Charlie asked how it was going, and Claude looked into the log instead of waiting for the script to give up. The rule from part one would have caught it in the end, too: only the checks themselves can say that they passed.

### The generator that wouldn't go home

`gradle generateData` on Architectury wrote all of its files in about a tenth of a second. Then it sat there. Seven minutes later it was still sitting there, with every file finished and nothing left to do, and it had a friend: a second one, for another Minecraft version, doing the same. Architectury's development tools start a few helper threads and never send them home, and Java doesn't close while anybody is still in the building. The export now waits for the game to finish, and then turns off the lights.

The same round of checks also found that the code for `/reload` didn't compile on Architectury 1.21.4. All of our own tests had been happy with it. They read the Java, but only a compiler believes nothing.

### The jar that was named after everything

The exporters moved from Python to Kotlin, and each had to make the same files, letter for letter. Architectury's build file says `archivesName = "gems-$project.name"`, and that's for Gradle to fill in. In Kotlin, `$project` is something you can fill in too, so Kotlin went first. The jar would have been called `gems-ModProject(modId=gems, name=Gems, version=1.0.0, blocks=[Block(blockId=magic_ore, material=STONE, hardness=4.0, …`, and on like that through every block, mob and recipe of the mod. The comparison with Python found it on the first try, 309 times.

### How to find bugs like this (steps to reproduce)

This is the gush from the night we found them, kept because it's also, honestly, the method.

> NOBODY FILES A BUG REPORT LIKE THIS!!! 🔥
>
> **STEPS TO REPRODUCE:**
>
> 1. BE INSPIRED BY ROBLOX STUDIO!!!
> 2. USE THAT TO BUILD A STUDIO FOR **A DIFFERENT BLOCK GAME**!!! 🧱
> 3. INVENT ONE RIDICULOUS TEST MOD THAT USES EVERY FEATURE AT ONCE!!! ITS DRAGON ROAR IS A BEEP!!! 🐉
> 4. EXPORT IT TO 16 TARGETS AND BOOT A REAL SERVER FOR EVERY ONE, INSIDE A CONTAINER, DIRECTED FROM A PHONE!!! 📱
> 5. HAVE THE SERVER INSPECT ITS OWN VILLAGE, BLOCK BY BLOCK, AND FILE A COMPLAINT!!! 🏰
> 6. OBSERVE: THE LAKE IS THE PROBLEM!!! 💀
>
> NORMAL PEOPLE FIND A BREWING BUG BY LOSING A POTION!!! WE FOUND IT BY TEACHING A PYTHON PROGRAM TO WRITE JAVA THAT BREWS POTIONS AND THEN CHECKING IF THE BOTTLE WAS STILL THERE!!! 🍾
>
> AND THE SECRET INGREDIENT IS ASKING FOR THE SAME MOD 16 TIMES!!! WHEN 15 AGREE AND ONE DOESN'T, SOMEBODY'S LYING, AND NOW YOU KNOW WHERE TO LOOK!!! (UNLESS IT'S QUILT, WHERE THE JARS WERE ALL EMPTY TOGETHER, IN PERFECT HARMONY. 🤡)
>
> **EXPECTED RESULT:** A MOD!!! **ACTUAL RESULT:** A MOD, A STUDIO, AND A LIST OF OTHER PEOPLE'S BUGS!!! **SEVERITY:** LEGENDARY!!! 🐢👑

In a normal voice: one test mod uses every feature, every loader builds it, and real servers and real game windows check what it does. Each layer catches what the one before it can't. The compiler missed the lake, the servers missed the empty jar and the sparkles, and the word "successful" missed all three.

### The gold block that stayed gold

Repaint Minecraft's gold block, export for NeoForge on 1.20.4, and everything says it worked. Then you open the game, and the block is as golden as ever. NeoForge puts a mod's files under Minecraft's own on that version, so Minecraft's gold block wins.

Our check for it was written at 07:15 one morning. That version had last been opened in a window at 00:22, so the two had never met. They met when Charlie said to run the older versions along with the new ones, for every loader.

The fix is a second pack that goes on top. NeoForge had its new block, Claude said that Architectury's half was fixed as well, and then the window showed the gold block again. In an Architectury project that is started from the code, the shared files count as a mod of their own, and the pack was looking inside of that one.

### The window that said no

Architectury on 26.4.1 built, made its data and passed on the server. Then the game window didn't open, and the log complained about graphics. The normal Fabric export opened on the same machine a few minutes later. So Claude looked at graphics settings and drivers, until one quiet line in the log told it: "Skipping CPU device". Since 26.4, Minecraft doesn't want to draw with a processor unless somebody says it's okay. Our check says so for Fabric, NeoForge, Forge and Quilt. Nobody had said it for Architectury.

### The bouncer who only knew the newest ID

Quilt can play Fabric mods, so Claude took the finished Fabric jar from an Architectury project and put it into a normal Quilt game, the way a player would. Quilt read the mod's own file and refused: it wants Fabric Loader 0.20.1 or newer, and Quilt counts as 0.19.5. The mod didn't need anything of that. We had just written down whatever version we were building with. After asking for less, it started, passed every check in the window, and its pictures look the same as on Fabric.

### Whose bug was it?

| What went wrong | Where | Whose | What the Studio does |
|---|---|---|---|
| A water lake can crash world generation | Minecraft | Theirs | Keeps water lakes off the chunk's last row and column |
| "Three of any planks" gives one plank | Minecraft | Theirs | Gives the tag a loot table of its own |
| The smithing table replaces the result's data | Minecraft 1.20 | Theirs | Adds the data last |
| Bottles that fit no recipe vanish from the brewing stand | Forge 53.1.0 and 54.1.0 | Theirs | Nothing it can do from inside a mod's export, so it's written down here |
| Changes to biomes do nothing | Architectury on NeoForge | Theirs | Changes biomes through each loader |
| Particles are never drawn | Architectury 15.0.3, for 1.21.4 | Theirs | Registers particles through each loader |
| The finished jar is empty | Quilt Loom 1.8.5 with our Gradle version | A bad match | Uses Loom 1.11.1 |
| No ores in the mod's own ground | The export | Ours | Tells Minecraft that the ground counts as stone |
| `lava` without `minecraft:` turns into water | The export | Ours | Reads both names |
| The settings aren't read again after `/reload` on 1.21.4, because Architectury took out the short way to ask for it | The Architectury export | Ours: only the real compiler noticed | It uses the way that every version has |
| `gradle generateData` writes everything and then never ends | Architectury's development tools, on Fabric | Theirs: they leave threads running | Closes Java when the game is done |
| Imported pieces forget their number types | The importer | Ours | Keeps the type of every number |
| Rails and crafters don't turn with their piece | The structure preview | Ours | Turns them like Minecraft does |
| A recipe comes back twice after an undo and a save | The recipe editor | Ours | Remembers the name the undo brought back |
| `{Charge:}` counts as fine | The validation engine | Ours | Reads data the way Minecraft does |
| The path stops at the edge | Our server check | Ours | Lets the path go as high and as low as the land |
| Remove a piece, and a pool that calls it `my_mod:tower` keeps looking for it | The structure editor | Ours | Both names count as the same piece |
| Ask for 1 in 10,000, get 1 in 1,001 | The loot table editor | Ours | Bigger weights, down to 1 in 10 million |
| A mod's own table called `any_of/minecraft/planks` gets overwritten | The export | Ours | The table for the tag moves aside |
| The map of a biome shows water lakes in rows where we never put them | The world gen preview | Ours | It follows the same rule as the export |
| Land with a `cache_2d` around something that changes with height comes out different from the preview | The terrain preview | Minecraft remembers one height, and which one depends on who asks | The Studio calls it an error, and suggests a `flat_cache` |
| The box with the sparkles is empty for two seconds, a few times a minute | The window | Ours: two kinds fall out of the box long before their turn is over | It goes on to the next kind when the last dot is gone |
| "Export for..." falls off the edge of a small screen | The window | Ours: it was always 1280 wide | It fits the screen, and can't get narrower than its buttons |
| Windows can't download the repository | A folder called `Misc.` | Ours: no name there may end with a dot | It's called `Misc` now |
| On Windows, letters like é would be saved in a way Minecraft can't read | The export | Ours | Always writes UTF-8 |
| The hound doesn't hunt the chicken | Our server check | Ours. The chicken did nothing wrong | Waits long enough for the hound's dice |
| The Quilt server starts and tests nothing | Our server check | Ours: Quilt's own library has its own switch | Presses the right one |
| 131 "Couldn't load tag" errors when you leave a world on Quilt 1.20.4 | The log of a real game window | Quilt's library: it rebuilds spare tags after the world is gone, so even Minecraft's own fall damage is "missing". Nothing breaks | Our check skips those lines on Quilt, and only after everything has passed |
| A crafter in a village is air on 1.20.4 | Our server check, on Forge | Ours: the crafter is still an experiment there, and a world without the experiment leaves it out | The test village only has one from 1.21 on |
| The whole world is black and white, and the horizon stays blue | A real game window | Half and half: Minecraft's sky is a flat plate that ends too early, and behind it is only a color, without any shader | The plate is now a tent that goes down to the ground |
| A filter for the world also paints the diamonds in your inventory gray, and the chat | A real game window | Ours: "menus never use that shader" was written down, and not true | The shader notices when it's on a flat screen |
| There's a faint square around the sun, but only on 1.21.4 | A real game window | Ours: the sun's picture has black corners that nobody sees, until a filter makes black a little lighter. Newer versions draw the sun with another shader, and we only knew about the old one | Black stays black for everything that shines |
| The night goggles would have been black and white | A real game window, with a red filter that wasn't red | Ours: the green came first, and then all color got taken out | The tint comes last |
| The menu for the six sides of a block is so squeezed that only its arrow is left | A picture of the window | Ours. The check had passed, because a check can press a button that nobody can see | It moved to the row above |
| A test passes on Claude's computer and fails on GitHub's | "Every project on its own" | Ours: the project was pulled out, but the Studio was still installed, and one test quietly used that one | The check now hides everything that's installed |
| On 26.4.1 only a third of the lava lakes is there | The saved worlds of two versions, block by block | Minecraft puts a lake's middle where its corner used to be | It moves every lake back by eight blocks |
| "The packs work in 26.4.1", said our check, about a desert that wasn't ours | Our pack check | Ours: the test server took another kind of flat world there, and we only read its log | It reads the blocks of the saved world, too |
| Every spawn egg would have been the pink and black square | All of Minecraft's pictures, next to the ones we use | Minecraft threw its blank egg away in 1.21.5 | Each mob's egg gets a picture of its own |
| A color filter, and the game can't draw anything any more | A real game window on 26.4.1 | Ours: the sun's shader mentioned the fog without using any, and Vulkan is strict about that | The colors have a file of their own |
| Maps to a village stayed plain maps in 26.4.1 | Codex, reading our code | Since 26.3 a map that leads somewhere has to be a filled one from the start | It starts filled, and turns into a plain one if there's nothing to find |
| The mod compiles, and the 26.4.1 server stops at the start | A real server | Minecraft has classes of its own now for numbers, words and yes/no in commands. The old ones still compile | It uses the new ones there |
| "12/80" is missing on the Gem Press | A picture of the window | A color without an opacity is see-through now. Every check had passed, because words that nobody sees are still there | The colors say that they are solid |
| Escape wouldn't leave a text field in 26.4 | Claude, looking for the missing words | Minecraft opens its window with another library now, and Escape has another number | It asks Minecraft whether it was Escape, and the check presses it |
| On NeoForge 1.21.11 the land is off by 0.00001 | A real server, next to our preview | Theirs: NeoForge's installer swaps one precise number in Minecraft's dice for a rougher one. Fabric on 1.21.11 and NeoForge on 26.4.1 match exactly | Nobody can see it, so the check for that one version allows it |
| NeoForge 1.21.11 throws our `pack.mcmeta` away | A real server | Ours: one file for pictures and data, and we had put the numbers for both in it | It has the number for data, like NeoForge's own |
| The particles in 26.4.1 are little brown boxes with black edges | A picture of the window, on the second look | Ours, and on Fabric too: they cut their pieces out of the sheet with the blocks. We had looked at Fabric's picture before and missed it | They use their own sheet |
| Forge builds the mod, and then can't find it | A real start of the game | Ours: Forge looks for the classes and the `mods.toml` in one place, and its new Gradle plugin only puts them together when it's asked to | One line in `gradle.properties` asks |
| Forge 26.4 refuses to write a mod's data | Our data check | Theirs, twice: it goes through the lists for pictures that nobody filled, and then wants Minecraft's own loot tables to know the mod's mobs | The mod asks for everything, and takes the world's data from Minecraft itself |
| Forge doesn't let any of our mobs into a biome | A real server | Forge used to take one mob alone, and since 1.21.5 it wants a list | It's a list with one mob in it |
| "Leaving water alone" fails on Forge 26.4 | A real server | Nobody's any more. Forge used to delete the bottle, our check had got used to it, and now they've fixed it | The check is happy about water again |
| Two Minecrafts fetch the same frog sound at the same moment, and one falls over | Forge's launcher, on `frogspawn/step3.ogg` | Ours, for starting both at once the very first time | The sounds are all here now |
| Five Minecrafts at once | Claude | Very much ours | Two at a time |
| On NeoForge 1.20.4 a repainted gold block stays gold, and a color filter changes nothing | The game window, when all the older versions had their turn again | Half and half: NeoForge puts the mods' files under Minecraft's own there, and in its later versions on top. Our check for it was newer than our last look at that version | Such a mod brings what it changes in Minecraft in a second pack, on top. Architectury's NeoForge half does, too |
| The Architectury server for NeoForge 1.21.11 waits for players and tests nothing | Its log, when Charlie asked how it was going | Ours: the check asked for NeoForge's normal server, and the test server has a program of its own there | It asks for that one |
| Architectury's window doesn't open on 26.4.1, with either half | Our window check, before the first picture | Ours: since 26.4 Minecraft refuses to draw without a graphics card unless it's told to, and our check told every loader except Architectury | Nothing, the export was fine. The check tells both halves now |
| Quilt sends a Fabric mod for 1.21.11 away, and so does Fabric with a loader from a few months ago | Putting Architectury's finished Fabric jar into a normal Quilt game | Ours: the mod asked for the loader we build with, 0.20.1, though it runs on much older ones | Asks for 0.17.3, like Fabric's own library does there |

"Theirs" means we found it by running the real thing, not that we were first. We haven't searched their bug trackers.

### What the testing phase proves

The data model and export engine are the foundation that validates the core abstraction: define a mod once, export it for any loader. Every registry type (blocks, items, recipes, loot tables, entities, biomes, advancements, events, configs, sounds, commands, attachments, packets, screens) serializes to JSON, round-trips cleanly, and generates correct loader-specific Java code. Each tested module (model, codegen, export) feeds directly into the desktop application — the testing phase isn't separate from the product, it's building the product's components.

Every piece of this puzzle has been built in isolation by the Minecraft modding community -- Blockbench for visual tooling, Architectury for cross-loader abstraction, IntelliJ's Minecraft Development plugin for IDE integration. Nobody has assembled them into one coherent application. The testing phase proves the abstraction works. Visual editors, the embedded viewport, and the full IDE shell build on top.

### What's new in v0.6.1

[Out since 2026-12-30](https://github.com/EvangAI-777/Fun-Innovation/releases/tag/mcstudio-v0.6.1), with `mcstudio.exe` and `mcstudio-window.zip`.

- Minecraft 1.21.11 and 26.4.1, in the Python Studio and in the Kotlin window: Fabric, NeoForge, Forge and Architectury have both, and Quilt has 1.21.11. All the older versions are still there.
- **The one exception:** Quilt doesn't work on 26.4.1 yet. Fabric API needs Fabric Loader 0.20 there, and the newest Quilt Loader stands in for 0.19.5. The Studio says so when you pick it. It comes as soon as Quilt has a loader that fits.
- On NeoForge 1.20.4, mods can change Minecraft's own blocks and colors now. Before, nothing happened.
- Quilt's build file names the mod's code, so its log has no warning about that any more.

### The desktop app -- v0.6.0

![Minecraft Studio with the test mod open: a village on a hill, a hound next to a chicken, and particles](./Design/images/window.png)

`mcstudio.exe` is one file: [download it here](https://github.com/EvangAI-777/Fun-Innovation/releases). It needs no Python and no installation: double-click it. From Python it is `mcstudio window`.

- **It opens with something to look at**: the test mod that checks the Studio itself, with its village, its sparkles, and a hound that still hasn't noticed the chicken. The chicken is also the icon. It hasn't noticed that either.
- **On the left** is everything in the mod, by kind. Click a structure, a piece, a mob or a particle to see it. The village is the one that a world with that seed really gets, on its real land. "Another world" picks the next seed, and the slider under a biome map goes through all of them. Mobs are stand-ins, because the Studio has no models yet. "Draw its texture" opens the paint tools, with the thing itself next to them.
- **On the right** are the properties. Double-click one to change it. Lists and IDs can't be changed there yet. "Colors..." above the village changes the colors of the whole world, or takes a shader file of yours.
- **Along the top**: New, Open, Save, Undo, Redo, adding blocks and items from templates, adding looks for blocks, Check, Export for all 7 targets, and the settings of a server's mods. What happened is written at the bottom.
- **In a terminal** the same file is the whole command line tool: `mcstudio.exe export my_mod.json fabric`.

GitHub builds it on Windows for every change to the Studio, with [`mcstudio-exe.yml`](https://github.com/EvangAI-777/Fun-Innovation/blob/main/.github/workflows/mcstudio-exe.yml). It runs all the tests there, uses the finished file in a terminal, clicks through everything in the window (`mcstudio window --check folder`), then starts it like a double-click would and takes a picture. A tag such as `mcstudio-v0.6.0` also makes a release with the file in it. The file isn't signed, so Windows may ask whether you trust it.

To build it yourself: `pip install -e . pyinstaller`, then `pyinstaller packaging/mcstudio.spec`.

### The new window -- v0.6.0

The desktop app has a second window now, made in Kotlin with Compose Desktop. It comes with the release as `mcstudio-window.zip`: unzip all of it and double-click `StudioCompose.exe`. `mcstudio.exe` stays, and both read and save the same files.

- **Start a mod** with New, or open one. Changes that would be lost get asked about first.
- **Add** blocks, items, mobs and recipes from templates. They work as they are.
- **Change** nearly everything in the properties, lists and maps too. Only IDs stay what they are.
- **Move the panels** wherever you want them, and pick light or dark.
- **Your own shortcuts**: press Shortcuts, click one, and press the keys you want for it. The window remembers them.
- **Export** to all 7 targets, with the same files as the Python side.
- **Minecraft 1.21.11 and 26.4.1** are in the window too, since 2026-12-29. Change `mc_version` in the properties and press Export. The window has the same versions for every loader as `mcstudio loaders` lists.

Some things only `mcstudio.exe` can do so far: Check, drawing textures, other looks and colors, seeds, and the settings of a server's mods. How we got here is in [`desktop/PICKME.md`](./desktop/PICKME.md).

### Where the desktop app is going

Minecraft Studio ships as `mcstudio.exe` — a full desktop IDE drawing heavily from **Roblox Studio's panel-based UX**. Dockable Explorer panel with registry-organized project tree, Properties inspector, tabbed visual editors, and eventually a 3D viewport — the same familiar layout that lets millions of Roblox creators build games in an hour. The UI concept is already documented in this file's Components section and the ASCII wireframe above.

Each layer of the export engine (model, codegen, export) is developed and tested as a modular Python component. Once tested in CI, the modules are compiled into the desktop application via PyInstaller or Nuitka, built by GitHub Actions CI and uploaded as a GitHub Release artifact. Current roadmap features (Layer 3 editor APIs) are building the modules that ship inside this application.

### Primary Distribution: x64 Windows Binaries

1. **Near-term: `mcstudio.exe` (desktop IDE, Python-based)** — PyInstaller/Nuitka, GitHub Actions CI. Roblox Studio-inspired panel UX wrapping the Layers 1-3 export engine. Ships with visual project management, export to all loaders, and the editor APIs. The first window is here, and the panels grow from there.

2. **Long-term: Full IDE (Java/Kotlin)** — jlink/jpackage with embedded JRE. Layers 4-8: embedded Minecraft viewport, code editor with hot-reload, full visual editors. The complete Roblox-Studio-for-Minecraft vision. The standalone installer ships with full dependencies: Compose Desktop for the IDE shell, rich GUI libraries, embedded Minecraft client, full compilation toolchain — everything the design docs describe. Users don't install Java, don't configure PATH, don't care about JDK versions.

The Python CLI remains available as the modular development/testing harness for contributors and CI.

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. `pip install -e .` inside it is all it needs, and the mods it exports are complete projects of their own too. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*Conceived by Claude (Opus 4.5), February 2026. Layer 1 implemented and Layer 2 started by Claude (Opus 4.6), February-April 2026. The rest of Layer 2, Layer 3, the first desktop window, Layer 4 with the new window, and the checks in real Minecraft by Claude (Opus 5.6) and Charlie, December 2026. So are the exports for Minecraft 1.21.11 and 26.4.1, one mod loader at a time, and then in the new window. And what the new window exports, played in real Minecraft on every version, with the fix for Quilt's build file that came out of it.*

*Because every coordinate system eventually leads to Minecraft.*

*Standing on the work of [Fabric](https://fabricmc.net), [Quilt](https://quiltmc.org), [Forge](https://minecraftforge.net), [NeoForge](https://neoforged.net), [Architectury](https://architectury.dev), JetBrains' [Compose](https://www.jetbrains.com/compose-multiplatform/) and [PyInstaller](https://pyinstaller.org), with Roblox Studio as the inspiration. Codex reviewed it, and found real bugs. Not an official Minecraft product, and not approved by or associated with Mojang or Microsoft.*
