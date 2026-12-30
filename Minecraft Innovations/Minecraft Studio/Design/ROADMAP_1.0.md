# Minecraft Studio -- Roadmap to 1.0

What needs to happen between v0.6.1 (where we are) and v1.0.0 (a usable desktop application that can create, preview, and export Minecraft mods).

The Python export engine is the modular development/testing phase — each layer (model, codegen, export) is built and tested as a Python module, then compiled into the `mcstudio.exe` desktop IDE. The x64 binary is a full desktop application drawing from Roblox Studio's panel-based UX, not just a compiled CLI. Remaining roadmap features continue as planned; they're building the modules that ship inside the application.

## Where We Are (v0.6.1)

Layers 1-3 are complete, and there is a first desktop window, `mcstudio.exe`. Next to it is the new window of Layer 4, in Kotlin: start a mod, add to it, change it, and export it. The Python testing phase proves the core abstraction: define a mod once as structured data, export it to Fabric, Forge, NeoForge, Quilt, all of them at once with Architectury, vanilla data pack, or resource pack. 1845 tests, zero external dependencies, CLI-driven. All modeled types generate correct output for all 7 export targets, checked by building one mod that uses everything on all 16 loader and Minecraft version combinations and loading it in a real server.

**What works:**
- Full data model: blocks (with tags), items (with tags), recipes (all 8 vanilla types, brewing and custom types), loot tables, entities (8 base classes, 19 AI goals), biomes/world gen (11 feature types), terrain, structures, particles, potions, advancements, event handlers (14 event types), mod configs (typed entries with ranges), sounds, commands, block entities, data attachments, packets, screens
- Java code generation: JavaWriter, entity class generator, worldgen codegen, per-loader event handler codegen, per-loader config class codegen
- Fabric export: ModInitializer, Registry.register, entity registry, BiomeModifications API, FabricItemGroup creative tab, event callbacks, JSON config loader, advancements, lang file, tag JSONs
- Forge export: @Mod, DeferredRegister, @SubscribeEvent events, ForgeConfigSpec config, advancements, lang file, tag JSONs
- NeoForge export: DeferredBlock/DeferredItem/DeferredHolder, NeoForge.EVENT_BUS events, ModConfigSpec config, advancements, lang file, tag JSONs
- Quilt export: quilt.mod.json, Quilt's own library (QSL) where it exists and Fabric API on Quilt Loader where it doesn't yet, ModContainer initializer, event callbacks, JSON config, advancements
- Architectury export: one Gradle project with a common module and a module per loader, Architectury API registries, events, networking and screens, attachments through @ExpectPlatform, biome changes in each loader's own way
- Data pack export: recipes, loot tables, tags, worldgen JSONs, advancements
- Resource pack export: pack.mcmeta, blockstate/model JSONs, lang file, textures, sounds.json, shaders
- Blocks with a picture on each side, other looks for any block and any of its states, and color filters for the whole world
- Textures: draw them in the Studio, or get placeholders (stdlib-only PNG reader and writer)
- Java data generation: `RecipeProvider` and `LootTableProvider` classes, and `gradle generateData`
- Seed scrubbing: biome maps of your dimension for any seed, and the way to the next border between biomes
- Settings for server owners: change a mod's config without code, in the window or in a terminal
- Minecraft 1.21.4, 1.21.3 and 1.20.4 on every mod loader, plus 1.20.1 on Forge, and 1.21.11 and 26.4.1 on Fabric, NeoForge and Forge, 1.21.11 on Quilt, and 1.21.11 and 26.4.1 on Architectury
- Validation engine: finds broken references, bad IDs and impossible settings before Minecraft does, with "did you mean" suggestions from the game's own names
- Visual editors as APIs: recipes, recipe types, loot tables, entity AI, world gen, terrain, structures, blocks, items, screens and particles, all with undo. Terrain and structure previews match a real server block for block
- CLI: new, add-block, add-item, validate, export, info, loaders, window, server

What this said at v0.4.0, with the first priorities of every task, is in [`HISTORY.md`](./HISTORY.md).

## The Layers to 1.0

### Layer 1 (v0.3.0) -- Export Engine ✓ DONE

All core export tasks complete. Every modeled type generates correct output for every loader.

### Layer 2 (v0.4.0) -- Abstraction Layer ✓ DONE

| Task | Status |
|------|--------|
| Event model (14 event types, per-loader codegen for Fabric/Forge/NeoForge/Quilt) | **Done** |
| Config model (typed entries with ranges, ForgeConfigSpec/ModConfigSpec + JSON config codegen) | **Done** |
| Advancement model (display, criteria, triggers, requirements, JSON export) | **Done** |
| Quilt exporter (quilt.mod.json, QSL on 1.20.4, Fabric API on Quilt Loader for newer versions, ModContainer initializer) | **Done** |
| QSL for 1.21.3 and later | Waiting for Quilt: QSL's newest version is for 1.21.1. It's one line here once it exists |
| Quilt for 26.4.1 | Waiting for Quilt: Fabric API needs Fabric Loader 0.20 there, and the newest Quilt Loader (0.30.2, and the beta of 0.31) stands in for 0.19.5. Quilt Loom 1.15.1 can't read that Minecraft's `3.4.3-mojang` yet, either |
| Resource pack exporter (pack.mcmeta, models, textures, lang, sounds) | **Done** |
| Networking model (custom packet definitions, serialization schema) | **Done** |
| Capability/data attachment model | **Done** |
| Command model (brigadier command tree) | **Done** |
| GUI/screen model (container screen layout) | **Done** |
| Sound event model | **Done** |
| Architectury/multiloader exporter | **Done** |
| Block entity / tile entity model | **Done** |

**Exit criteria (met):** A mod using events and configs can be defined in the model and exported. The abstraction layer is thin enough that generated code is readable.

### Layer 3 (v0.5.0) -- Visual Editor APIs (headless) ✓ DONE

Build the editor logic as Python APIs that manipulate the model programmatically. No GUI yet -- these are the "brains" that the visual editors will use.

| Task | Effort | Priority |
|------|--------|----------|
| Recipe editor API (place items in grid, validate patterns, generate model objects) | Small | **Done** (`mcstudio.visual.RecipeEditor`, and `RecipeTypeEditor` for custom recipe types) |
| Loot table editor API (add/remove pools, entries, conditions, set probabilities) | Small | **Done** (`mcstudio.visual.LootTableEditor`) |
| Entity AI editor API (goal ordering, parameter validation, goal compatibility checks) | Medium | **Done** (`mcstudio.visual.EntityEditor`) |
| World gen editor API (biome parameter conflict detection, feature preview data) | Medium | **Done** (`mcstudio.visual.WorldgenEditor`) |
| Terrain editor API (density function graph, cross-section preview with the game's own noise) | Large | **Done** (`mcstudio.visual.TerrainEditor`) |
| Structure editor API (pieces, jigsaws, pool weights, processors, template files in and out, exact preview) | Large | **Done** (`mcstudio.visual.StructureEditor`) |
| Block property editor API (material presets, property templates) | Small | **Done** (`mcstudio.visual.BlockEditor`) |
| Item property editor API (food/tool templates, enchantability presets) | Small | **Done** (`mcstudio.visual.ItemEditor`) |
| GUI editor API (drag with snapping and guides, slot and field binding, button wiring to packets) | Medium | **Done** (`mcstudio.visual.ScreenEditor`) |
| Particle editor API (shapes, gradient, sliders, preview with the game's own physics) | Medium | **Done** (`mcstudio.visual.ParticleEditor`) |
| Texture editor with live preview (paint tools, templates, on the block, in the hand, on a mob) | Medium | **Done** (`mcstudio.visual.TextureEditor`) |
| A picture for each side of a block | Small | **Done** (`BlockEditor.set_sides`, and the "Side" menu in the window) |
| Block looks: models, turns and chance for every state, Minecraft's blocks too | Medium | **Done** (`mcstudio.visual.LookEditor`) |
| Colors of the world, and shaders of your own in resource packs and mods | Medium | **Done** (`mcstudio.visual.ColorEditor`, `mcstudio.codegen.shaders`) |
| Seed scrubbing (biome map per seed, teleport to biome transitions) | Medium | **Done** (`mcstudio.visual.SeedScrubber`) |
| Settings mode for server owners (a mod's config with explanations and limits, no code) | Medium | **Done** (`mcstudio.visual.ServerFolder`, `mcstudio server`) |
| Java data generation classes (`RecipeProvider`, `LootTableProvider`) for people who go on in code | Medium | **Done** (`mcstudio.codegen.datagen`, `gradle generateData`) |
| Validation engine (cross-reference checking: recipes reference valid items, loot tables reference valid blocks, etc.) | Medium | **Done** (`mcstudio.validate`) |
| Undo/redo system for model mutations | Medium | **Done** (`mcstudio.visual.EditSession`) |

**Exit criteria (met):** Every visual editor described in ARCHITECTURE.md has a programmatic API that can be driven from tests. A comprehensive validation pass catches dangling references, invalid IDs, and impossible configurations.

### Binary Milestone: x64 Desktop IDE

Before the Java/Kotlin transition, the Python export engine ships as `mcstudio.exe` — a standalone Windows x64 desktop IDE with Roblox Studio-inspired panel UX, built via GitHub Actions CI using PyInstaller or Nuitka. This is the first binary release. Users download it and create mod projects without installing Python.

| Task | Effort | Priority |
|------|--------|----------|
| A first window: project tree, pictures, properties, new/open/save, undo, check and export | Medium | ✓ Done |
| PyInstaller/Nuitka build configuration | Small | ✓ Done (PyInstaller) |
| GitHub Actions workflow: build + upload release artifact | Small | ✓ Done |
| GitHub Release automation on tag push | Small | ✓ Done. The first `mcstudio-v*` tag came with v0.5.1, and v0.6.0 brought two files |
| Smoke tests for the built binary | Small | ✓ Done: the terminal, the whole window, and a double-click |

What the first window already covers of Layer 4, and what is left:

| Layer 4 wants | The first window has | The Compose window has |
|---|---|---|
| Explorer panel | Everything in the mod, sorted by kind | The same, with a search |
| Properties panel | Simple values can be changed. Lists and IDs can't yet | Lists and maps too. IDs can't yet |
| New, open, save | Done | Done |
| Adding things | Blocks and items. Recipes, mobs and the rest are missing | Blocks, items, mobs and recipes. The rest is missing |
| Dockable panels | Panels can be resized, not moved | Resized and moved |
| Light and dark theme | Dark only | Both |
| Keyboard shortcuts | Five fixed ones: Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Z and Ctrl+Y | Twelve, and all of them can be changed |

### Language Transition Point

**Layer 4+ transitions from Python to Java/Kotlin.** The Python testing phase has served its purpose: proving the data model and export abstractions. The IDE shell, code editor, and embedded Minecraft viewport must be Java/Kotlin to share a runtime with Minecraft itself.

The Python model and export engine remain as the reference implementation and can be used standalone (the CLI tool continues to work). The Python-based `mcstudio.exe` desktop IDE continues to ship even after the Java/Kotlin port begins. The Java/Kotlin port of the model layer incorporates everything learned from the testing phase.

### Layer 4 (v0.6.0) -- IDE Shell + Explorer

| Task | Effort | Priority |
|------|--------|----------|
| Choose UI framework (JavaFX vs. Compose Desktop -- prototype both, pick one) -- **done: Compose Desktop** | Medium | Critical |
| Application frame with dockable panels -- **done** | Large | Critical |
| Explorer panel (registry tree view: Blocks, Items, Entities, World Gen, Recipes, Loot, Events) -- **done** | Medium | Critical |
| Adding blocks, items, mobs and recipes from templates, editing lists, and exporting, in the Compose window -- **done** | Medium | High |
| Properties panel (context-sensitive property editor for selected registry entry) -- **done** | Medium | High |
| Project creation/open/save flow -- **done** | Medium | High |
| Port data model from Python to Java/Kotlin -- **done**, in `desktop/shared` | Large | Critical |
| Port export engine from Python to Java/Kotlin -- **done**, in `desktop/shared`. All 7 targets make the same files as the Python one | Large | Critical |
| Theme support (light/dark) -- **done** | Small | Medium |
| Keybinding system -- **done** | Small | Medium |

**Exit criteria:** A desktop application that can create a mod project, add blocks/items/recipes/entities via the Explorer and Properties panels, save to disk, and export to all loaders. No code editing, no viewport -- just the visual project editor.

### Layer 5 (v0.7.0) -- Code Editor

| Task | Effort | Priority |
|------|--------|----------|
| Embed a code editor component (Monaco via JxBrowser, or RSyntaxTextArea, or custom) | Large | Critical |
| Java syntax highlighting with Minecraft-aware semantic tokens | Medium | High |
| Eclipse ECJ integration for incremental compilation | Large | High |
| Error markers (red squiggles on compile errors) | Medium | High |
| Basic autocomplete against Minecraft source (Mojang mappings) | Large | High |
| Go to definition (within mod code) | Medium | Medium |
| Kotlin support (compiler daemon integration) | Large | Medium |
| Snippet generators (new block, new item, new entity templates) | Small | Medium |
| JSON/TOML editing with schema validation | Medium | Medium |

**Exit criteria:** Write Java code in the IDE, see errors in real time, and have the code compile incrementally. Autocomplete works against Minecraft classes.

### Layer 6 (v0.8.0) -- Visual Editor GUI

| Task | Effort | Priority |
|------|--------|----------|
| Recipe editor panel (3x3 grid, item palette, drag-and-drop) | Medium | High |
| Loot table editor panel (tree view, probability sliders, condition checkboxes) | Medium | High |
| Entity AI editor panel (goal flowchart, priority drag-to-reorder) | Large | High |
| World gen editor panel (biome parameter scatter plot, feature placement preview) | Large | High |
| GUI/screen editor panel (WYSIWYG layout canvas) | Large | Medium |
| Particle editor panel (sliders with live preview) | Medium | Medium |
| Bidirectional sync: visual editor changes update code, code changes update visual editor | Large | Critical |

**Exit criteria:** Every visual editor from the ARCHITECTURE.md exists as an interactive panel. Changes in visual editors generate clean Java/Kotlin code. Hand-edits to generated code are preserved where possible.

### Layer 7 (v0.9.0) -- 3D Viewport

| Task | Effort | Priority |
|------|--------|----------|
| Classloader isolation architecture (Studio CL → Minecraft CL → Mod CL) | XL | Critical |
| Embed Minecraft client in a panel (LWJGL context sharing or offscreen rendering) | XL | Critical |
| Hot-reload: discard/recreate Mod ClassLoader on recompile | XL | Critical |
| Registry re-initialization without restarting Minecraft | Large | Critical |
| Editor overlays: chunk boundaries, light levels | Medium | Medium |
| Editor overlays: block state inspector, entity AI visualization | Medium | Medium |
| Freeze/step mode (pause game tick, advance one tick) | Large | Medium |
| Play button (toggle between edit mode and play mode) | Medium | High |

**Exit criteria:** Minecraft runs inside the IDE. Changes to blocks, items, and recipes hot-reload in under 2 seconds. Editor overlays work.

### Layer 8 (v1.0.0) -- Testing + Publishing

| Task | Effort | Priority |
|------|--------|----------|
| In-viewport test runner (@StudioTest annotation, assertion API) | Large | High |
| Performance profiler (tick time breakdown, entity count, chunk loading) | Medium | Medium |
| Multiplayer simulation (N simulated players for load testing) | Large | Low |
| One-click export to CurseForge/Modrinth (API integration) | Medium | High |
| Version matrix support (export for multiple MC versions) | Large | Medium |
| Plugin API for third-party extensions | Large | Low |
| Installer/updater for Windows, macOS, Linux | Medium | High |
| Documentation and tutorials | Large | High |

**Exit criteria:** Minecraft Studio v1.0.0. A downloadable desktop application where you can create a mod from scratch using visual tools or code, preview it in a live Minecraft instance, test it, and publish it -- all without leaving the application.

### Next -- The Newest Minecraft

Charlie's ask, from December 2026: export for the newest Minecraft too, next to the older ones that work today. That's 26.4.1 right now, and 1.21.4 is the newest one the exporters know. A lot changed in between. Minecraft needs Java 25, comes with readable names of its own, and has other rules for data and resource packs.

| Task | Effort | Priority |
|------|--------|----------|
| Data packs and resource packs for the newest Minecraft | Medium | High |
| Fabric, NeoForge, Forge, Quilt and Architectury for it, each as soon as that loader is ready | Large | High |
| The names that Check knows, for the newest Minecraft | Small | High |
| The same in Kotlin, for the new window -- **done**, on 2026-12-29 | Medium | High |
| Build the test mod for it, and run it in a real server and a real game window, like the others | Large | High |
| 1.20.1, 1.20.4, 1.21.3 and 1.21.4 keep working | Medium | High |

1.21.11 comes along too, because it's the last one before the big changes. Done so far, for both: the data packs and resource packs, the names that Check knows, and structures that these versions saved. To find what changed, we laid all of Minecraft next to everything the Studio makes: data, pictures, models, sounds, shaders, structures, commands and names. Sounds and the noise under the land are the same as before. 20 of the 195 classes that our mods' Java code uses moved or are gone, and that is the next part, one loader at a time.

Fabric is the first one that's done, for both versions: built, its data generated from Java and compared, and tried on a real server and in a real game window. The export has the newer tools too (Gradle 9.9.4, Loom 1.20.2, Fabric Loader 0.20.1). Next come NeoForge, Forge, Quilt and Architectury, then the Kotlin window, and at the end all 16 older combinations once more.

NeoForge is the second one that's done, for both versions and through the same steps (NeoForge 21.11.48 and 26.4.1.7-beta, ModDevGradle 2.0.152). Next come Forge, Quilt and Architectury.

Forge is the third one, for both versions and through the same steps (Forge 61.2.6 and 68.0.2, ForgeGradle 7.0.42). Next come Quilt and Architectury. When every loader works on both versions, there's another release.

Quilt is the fourth, and here the two versions part ways. 1.21.11 is done, through the same steps (Quilt Loader 0.30.2, Quilt Loom 1.15.1). 26.4.1 comes later, as soon as Quilt has a loader that fits, because today no mod with Fabric API starts there on Quilt. We could have gone around that, but then everybody who plays such a mod would have to go around it too. So Charlie picked: 1.21.11 now, 26.4.1 later. The next release waits for that, or goes out without Quilt on 26.4.1. (Charlie on 2026-12-30: it goes out without it, as v0.6.1.) Next comes Architectury.

Quilt's round was the first one with all the older versions in it, for every loader that's done so far. It found a bug on NeoForge 1.20.4, and that's fixed: a mod's new look for Minecraft's own blocks, its shaders and its color filters show up there now. The story is in [`STUDYME.md`](../STUDYME.md). Architectury's round gets all of its older versions, too.

Architectury has both new versions already (19.0.1 for 1.21.11 and 23.3.6 for 26.4.1), for Fabric and NeoForge. It has no version for Quilt, and its Forge version ends at 1.20.4. Quilt can run Fabric mods, so Architectury's round also tries the Fabric half on Quilt. Charlie said yes to that on 2026-12-29.

Where Architectury is: the project for 1.21.11 builds, with Architectury Loom 1.17.495, the Architectury plugin 3.5.171 and Shadow 9.6.1, because the older ones don't go with Gradle 9. Screens have a place of their own in the new API (`MenuScreenRegistry`), and see-through blocks use Minecraft's new layers. Still to come for it: its generated data, the real server and the game window. Then 26.4.1, the older versions, the Fabric half on Quilt, and the same in Kotlin.

The real server is done, too: on 1.21.11 it passes with Fabric's half and with NeoForge's.

The generated data and the game window are done as well, so 1.21.11 is through every step (Architectury API 19.0.1, both halves). Its pictures look the same as the ones from the normal Fabric and NeoForge exports. Next is 26.4.1.

26.4.1 builds, generates its data and runs on the real server with both halves (Architectury API 23.3.6, 2026-12-29). In the game window both halves passed too, and that check runs once more, because Minecraft's online service was still blocked in the cloud the first time. After it come the pictures, and then the older versions: 1.21.4 has passed its build, its data and the server so far.

That second run passed as well, with nothing blocked, and its pictures look the same as the ones from the normal Fabric and NeoForge exports. So 26.4.1 is through every step in Python. Next are the older versions, and then the same in Kotlin.

The older ones are done (1.21.4, 1.21.3 and 1.20.4, 2026-12-29): built, data, server and window with every half, nothing blocked, and the pictures match between Fabric, NeoForge and Forge. So Architectury's round in Python is through, and Kotlin is next.

The Fabric half runs on Quilt, tried on 1.21.11 with the finished jar in a normal Quilt server and a normal Quilt game (Quilt Loader 0.30.2, 2026-12-29). For that the mod now asks for Fabric Loader 0.17.3 or newer there instead of 0.20.1. The normal Fabric export does the same.

The Kotlin window is done as well (2026-12-29). It has 1.21.11 and 26.4.1 for every loader that has them, and it writes the same files as the Python side: 96,696 exports compared, every mod for every loader and version, and all of them the same. The window itself was opened, and exported the example mod for each version, too. Next are the older combinations once more, and then the release. That's v0.6.1, and it's out since 2026-12-30.

Following upstream, as of 2026-12-29 (upstream here means the new Minecrafts, and the loaders and tools that follow them):

| | 1.20.4 to 1.21.4 | 1.21.11 | 26.4.1 |
|---|---|---|---|
| Data packs and resource packs | Done | Done | Done |
| Fabric | Done | Done | Done |
| NeoForge | Done | Done | Done |
| Forge (from 1.20.1) | Done | Done | Done |
| Quilt | Done | Done | Waiting for a Quilt Loader that stands in for Fabric Loader 0.20 |
| Architectury | Done, every step once more in December 2026 | Done, in Python and Kotlin | Done, in Python and Kotlin |

### Later on -- Fonts and Design

Charlie's idea, from December 2026. It isn't tied to a layer or a version yet.

| Task | Effort | Priority |
|------|--------|----------|
| Fonts for the Studio | To be decided | Later |
| Design work, so it looks more like Minecraft, looks better, and looks more professional | To be decided | Later |

## Effort Estimates

| Layer | Version | Scope Summary |
|-------|---------|---------------|
| 1 | v0.3.0 | **Done** -- entity/worldgen codegen, lang, tags, creative tabs |
| 2 | v0.4.0 | **Done** -- events, configs, advancements, Quilt, resource pack |
| 3 | v0.5.0 | **Done** -- headless editor APIs, validation, undo |
| Binary | v0.5.x | **First window done (v0.5.1)** -- CI-built `mcstudio.exe` desktop IDE via PyInstaller |
| 4 | v0.6.0 | **Done**, in Compose Desktop -- Java/Kotlin port, desktop app shell, Explorer/Properties |
| 5 | v0.7.0 | Code editor with ECJ, autocomplete |
| 6 | v0.8.0 | Visual editor GUIs, bidirectional sync |
| 7 | v0.9.0 | Embedded Minecraft viewport, hot-reload |
| 8 | v1.0.0 | Testing, publishing, installer |

## Critical Path

The hardest problems on the path to 1.0, in order of risk:

1. **Embedded Minecraft + hot-reload** (Layer 7) -- This is the single highest-risk component. Minecraft's classloading, registry freeze timing, and rendering context are not designed for hot-swap. If this doesn't work, the viewport becomes a separate-process launcher (slower but still viable).

2. **Bidirectional visual-to-code sync** (Layer 6) -- Parsing hand-edited Java back into the visual editor model is fragile. The fallback: visual editors are one-way generators, and hand-edited code is marked "detached" from the visual editor.

3. **Abstraction layer completeness** (Layer 2) -- The layer must be thin enough that generated code is readable but complete enough that 95% of mod functionality doesn't require loader-specific code. v0.4.0 proves this for everything in the model, networking and capabilities included: one description of a packet, attachment or screen turns into each loader's own way of doing it.

4. **Java/Kotlin port** (Layer 4) -- Rewriting the model and export engine from Python to Java/Kotlin is mechanical but large. The Python test suite provides a specification; the Java port must pass equivalent tests.

## What Can Ship Incrementally

Each layer is a usable product on its own:

- **v0.3.0** -- **Shipped.** Complete CLI tool for generating mod projects with entity/worldgen codegen, lang files, tags, and creative tabs.
- **v0.4.0** -- **Shipped.** Abstraction layer with events, configs, advancements, sounds, commands, block entities, data attachments, packets, screens, and Quilt, Architectury and resource pack exporters. 7 export targets.
- **v0.5.0** -- **Shipped.** Every visual editor as a Python API with undo, and the validation engine they share. 1413 tests.
- **v0.5.x** -- **x64 desktop IDE.** `mcstudio.exe` with Roblox Studio-inspired panel UX, wrapping the export engine. **v0.5.1 is out**, with the first window: [download it](https://github.com/EvangAI-777/Fun-Innovation/releases). v0.5.2 adds textures, seeds, settings for server owners and Java data generation. v0.5.3 adds a picture for each side of a block, looks for blocks, and shaders.
- **v0.6.0** -- Desktop project editor (Java/Kotlin). Create mods visually, export to any loader. No code editing or preview, but functional. **It's out** since 2026-12-28: [download](https://github.com/EvangAI-777/Fun-Innovation/releases) `mcstudio-window.zip`, next to `mcstudio.exe`.
- **v0.6.1** -- The two newest Minecrafts, 1.21.11 and 26.4.1, for Fabric, NeoForge, Forge and Architectury, in both windows. Quilt has 1.21.11; 26.4.1 is the one exception, until there's a Quilt Loader that fits. **It's out** since 2026-12-30: [download](https://github.com/EvangAI-777/Fun-Innovation/releases/tag/mcstudio-v0.6.1).
- **v0.7.0** -- Desktop project editor with code editing. Competitive with IntelliJ + Minecraft Development plugin for the visual workflow.
- **v1.0.0** -- The full vision. Roblox Studio for Minecraft.

## For Later: What Needs a Person and a PC

The exports are built and tested automatically, in real Minecraft servers and in the real game window. Three things can't be checked that way. They're outside the scope of the proof of concept, and saved here for when more people join in.

| Not checked yet | What was checked instead | How to check it |
|---|---|---|
| **Sound** -- the test machine has no audio, so nobody has heard the mods' sounds | The sounds are registered, and each has its file. For now that file is a placeholder beep, so don't expect a dragon roar until a modder adds one | Join a world, run `/playsound`, and listen to a mob |
| **Multiplayer** -- no player has joined a separate server | The game window plays on the server inside the game, with packets going both ways | Start a server with the mod, and join it from another copy of the game |
| **A normal install** -- the game runs from the project, the way a modder pressing Run would | What's inside the finished jars | Build the jar, put it in the `mods` folder of a normal Minecraft with the loader installed, and start the game |

One evening covers all three: build one jar, put it in the `mods` folder of a server and of a normal game, join with a real Minecraft Java account, and turn the sound up. The loader and Minecraft version have to match on both sides. Fabric and Quilt mods also need Fabric API in both `mods` folders, and Architectury mods need Architectury API.

**What changed since this was written.** Claude can now start real servers and real game windows in the cloud, and click and type in programs there. So parts of this table may not need a person anymore: joining a separate server that doesn't check accounts, a normal install without Gradle, and recording a mod's sound to see that it isn't silent. None of that has been tried yet, and it's still outside the scope of the proof of concept until Charlie says otherwise. Hearing whether a sound is any good, and playing with friends, stays with people.

**The update cycle.** Tests, then a Gradle build, a real server and a real game window for each export, then CI and Codex. If something slips through all of that, Charlie and Claude play it live together and figure it out.

## Distribution Strategy

1. **Near-term: `mcstudio.exe` (desktop IDE, Python-based)** — PyInstaller/Nuitka, GitHub Actions CI. Roblox Studio-inspired panel UX wrapping the Layers 1-3 export engine. Visual project management, export to all loaders, editor APIs. Ships as a GitHub Release artifact on tagged versions.

2. **v1.0: Full IDE (Java/Kotlin)** — jlink/jpackage with embedded JRE. Embedded Minecraft viewport, code editor with hot-reload, full visual editors — everything described in Layers 4-8. The bundled JRE handles it all. Users download an installer, run it, and start creating mods. The complete Roblox-Studio-for-Minecraft vision.

The Python CLI remains available as the modular development/testing harness for contributors and CI. Both distribution channels serve different users, and both will be maintained.

---

*Modular: this belongs to Minecraft Studio, a small repo of its own inside [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation). Take the project's folder out and it still works, these documents included.*
