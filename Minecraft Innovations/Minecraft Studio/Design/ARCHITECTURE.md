# Minecraft Studio Architecture

Full technical design for the Minecraft modding IDE.

## System Overview

Minecraft Studio is a monolithic desktop application with five major subsystems that communicate through an internal event bus and shared project model.

```
+------------------+     +------------------+     +------------------+
|   Explorer       |     |   3D Viewport    |     |   Properties     |
|   Panel          |<--->|   (Embedded MC)  |<--->|   Panel          |
+--------+---------+     +--------+---------+     +--------+---------+
         |                        |                        |
         v                        v                        v
+--------+------------------------+------------------------+---------+
|                         Project Model                              |
|   (Registry, AST, Resources, Metadata -- backed by SQLite)        |
+--------+------------------------+------------------------+---------+
         |                        |                        |
         v                        v                        v
+------------------+     +------------------+     +------------------+
|   Code Editor    |     |  Visual Editors  |     |  Export Engine   |
+------------------+     +------------------+     +------------------+
```

## Component Details

### 1. IDE Shell (`src/app/`)

The outer application frame. Manages window layout, panel docking, menus, keybindings, preferences, and the plugin system.

**Technology:** Compose Desktop. JavaFX is the conservative choice (mature, well-documented, Java-native). Compose Desktop is the modern choice (Kotlin-first, declarative, better DPI scaling). We built the same window in both, and Charlie picked Compose. See [`PICKME.md`](../desktop/PICKME.md).

**Responsibilities:**
- Window management and panel layout (dockable, resizable, hideable)
- Global keybinding system
- Preferences/settings persistence
- Theme support (light/dark, customizable)
- Update mechanism
- Plugin API for third-party extensions

### 2. Explorer Panel (`src/explorer/`)

A tree view of the mod's registry entries, organized by type. Mirrors Roblox Studio's Explorer but structured around Minecraft's registry system.

**Registry Nodes:**

| Node | Registry | Contents |
|------|----------|----------|
| Blocks | `BuiltInRegistries.BLOCK` | Custom block definitions |
| Items | `BuiltInRegistries.ITEM` | Custom item definitions |
| Entities | `BuiltInRegistries.ENTITY_TYPE` | Custom entity types |
| World Generation | Multiple | Biomes, features, structures, noise settings |
| Recipes | `BuiltInRegistries.RECIPE_TYPE` | All recipe types |
| Loot Tables | Resource location references | Block drops, mob drops, chest loot |
| Events | Studio event bus | Custom event handlers |
| GUI | Screen registry | Custom screens and HUDs |
| Networking | Channel registry | Custom packet definitions |
| Data Packs | File system | Functions, tags, advancements |
| Resource Pack | File system | Textures, models, sounds, lang, looks for blocks, shaders |

**Behavior:**
- Double-click opens the appropriate visual editor or code file
- Right-click context menu: rename, duplicate, delete, show in code
- Drag-and-drop for reordering and cross-referencing
- Search/filter across all registry types
- Badges showing warnings (missing texture, invalid reference, deprecation)

### 3. 3D Viewport (`src/viewport/`)

An embedded Minecraft client instance running inside the IDE process.

**Classloader Isolation:**
```
Studio ClassLoader (parent)
  |-- Studio Classes (IDE, editors, UI)
  |-- Minecraft ClassLoader (child, isolated)
       |-- Minecraft Core Classes (vanilla)
       |-- Mod ClassLoader (child, disposable)
            |-- Compiled Mod Classes
```

On hot-reload:
1. Incremental compiler produces updated `.class` files
2. Mod ClassLoader is discarded
3. New Mod ClassLoader created with updated classes
4. Minecraft instance state preserved (world, entities, player position)
5. Registries re-initialized with new mod content
6. Elapsed time: < 2 seconds

**Editor Overlays:**
- Chunk boundary wireframes (toggle: F3+G equivalent)
- Light level display (sky light, block light)
- Entity AI visualization (pathfinding, goals, targets)
- Block state inspector (hover to see all properties)
- Redstone signal strength overlay with update order
- World gen debug (biome boundaries, feature placement, structure bounding boxes)
- Freeze/step mode (pause tick, advance one tick at a time)

### 4. Code Editor (`src/editor/`)

A full-featured Java/Kotlin editor embedded in the IDE.

**Language Support:**
- Java 21+ (records, sealed classes, pattern matching, virtual threads)
- Kotlin (coroutines, data classes, extension functions, DSL builders)
- JSON (for data packs, resource packs, configs)
- TOML (for mod configs)
- `.mcfunction` (Minecraft function files with syntax highlighting)

**Editor Features:**
- Syntax highlighting with Minecraft-aware semantic tokens
- Autocomplete against decompiled Minecraft source (configurable mapping set)
- Inline documentation on hover (Minecraft classes, mod API, Studio API)
- Live error checking (red squiggles on compile errors, yellow on deprecation)
- Refactoring: rename (updates registry references), extract method, move class, inline
- Go to definition (works across mod code and decompiled Minecraft source)
- Find usages (includes registry references, JSON references, annotation processors)
- Snippets: `new block`, `new item`, `new entity`, `new biome` generators
- Mixin assistant: browse Minecraft source visually, click a method, generate mixin class

**Compilation:**
- Eclipse ECJ for Java (incremental, sub-second for single-file changes)
- Kotlin compiler daemon for Kotlin (persistent daemon, incremental)
- Error output to Console panel with clickable line references

### 5. Visual Editors (`src/visual/`)

No-code tools that generate Java/Kotlin source behind the scenes. All visual editors maintain a bidirectional link with code -- changes in the visual editor update the code, and hand-edits to the generated code update the visual editor (where possible).

#### Recipe Editor (`src/visual/recipe/`)
- Grid layouts: 3x3 shaped, 2x2 shaped, shapeless, smithing, stonecutting, brewing, campfire, blasting, smoking
- Drag items from a searchable palette into grid slots
- Set output item, count, and NBT
- Custom recipe type schema builder for non-vanilla recipes
- Generates: `RecipeProvider` data generation class + runtime recipe registration

#### Loot Table Editor (`src/visual/loot/`)
- Tree view: table → pools → entries
- Pool config: rolls (min/max), bonus rolls per luck level
- Entry types: item (with count, enchantment, NBT functions), table reference, tag, empty
- Conditions as checkboxes/sliders: killed by player, looting bonus, biome filter, random chance
- Functions: set count, enchant randomly, set NBT, copy name, exploration map
- Generates: `LootTableProvider` data generation class

#### World Generation Editor (`src/visual/worldgen/`)
- **Biome parameter visualizer:** 2D/3D scatter plot of temperature, humidity, continentalness, erosion, depth, weirdness. Custom biomes shown as colored points. Drag to reposition. Real-time conflict detection.
- **Density function graph:** Node-based editor (like Blender shader nodes). Nodes: add, multiply, noise, spline, clamp, cache, blend, abs, square, half_negative. Connect nodes. Live cross-section preview.
- **Feature placement previewer:** Toggle features on/off, see placement patterns across chunks, adjust count/spread/chance with sliders.
- **Structure template editor:** 3D editor for structure pieces, jigsaw connection points, processor lists, pool weights.
- Generates: biome JSON, density function JSON, feature placement JSON, structure template NBT

#### Entity AI Editor (`src/visual/entity/`)
- Flowchart of goal selector priorities
- Each goal as a configurable node: wander, flee, attack, follow, eat, breed, swim, panic, look at player
- Target selector configuration: nearest attackable, hurt by, owner
- Drag to reorder priority
- Attribute editor: health, speed, attack damage, follow range, knockback resistance
- Spawn rule configuration: biome, light level, block, height range
- Generates: entity class with `registerGoals()`, attributes, spawn rules

#### GUI Editor (`src/visual/gui/`)
- WYSIWYG screen layout canvas
- Draggable widgets: slots, buttons, labels, progress bars, text fields, images
- Slot binding to inventory (player, container, custom)
- Button wiring to packet sends
- Layout guides and snapping
- Generates: `AbstractContainerScreen` + `AbstractContainerMenu` + slot definitions + packet handlers

#### Particle Editor (`src/visual/particle/`)
- Live 3D preview in viewport
- Sliders: count, speed, spread, lifetime, gravity, collision
- Color picker with gradient support
- Shape presets: point, sphere, ring, cone, line
- Generates: `ParticleType` registration + client particle factory + server spawn packet

#### Texture Editor (`src/visual/texture.py`)
- Pencil, eraser, line, rectangle, bucket, replace, pick, shift, flip, turn, roughen
- Templates: plain, stone, ore, bricks, planks, gem
- Live preview on the block in 3D, in a 3x3 tile, in the hand and on a mob
- Generates: the PNG files of the mod's resources

#### Looks and Colors (`src/visual/look.py`)
- A texture for each side of a block, with `top`, `bottom`, `ends` and `around` for several at once
- Block states: a model, a turn and a chance for every state of any block, and a list of the states that are missing
- Color filters for the world: saturation, contrast, brightness, tint, steps, with a preview that does the shader's math
- Generates: `blockstates` and model files, and shaders for each Minecraft version

#### Seed Scrubber (`src/visual/seeds.py`)
- A slider through seeds, with the biome map, shares of the land and the nearest biome of a kind
- Teleport to biome transitions: the next border between two biomes, as a `/tp` command
- The same noise and the same nearest-climate search as Minecraft

#### Server Settings (`src/visual/server.py`)
- For server owners, no code: every mod's settings with explanation, default and limits
- Reads what each export says about its settings (`META-INF/mcstudio/<mod_id>.settings.json`)
- Generates: the mod's config file in the server's folder, JSON or TOML, with the owner's comments kept

### 6. Export Engine (`src/export/`)

Transforms the Studio project model into modloader-specific projects.

**Abstraction Layer (`src/abstraction/`):**

Studio code is authored against the abstraction API:

```java
// Studio abstraction (what you write)
Studio.registerBlock("mymod:custom_block", MyBlock::new, properties);

// Forge export (what gets generated)
public static final DeferredRegister<Block> BLOCKS = DeferredRegister.create(ForgeRegistries.BLOCKS, "mymod");
public static final RegistryObject<Block> CUSTOM_BLOCK = BLOCKS.register("custom_block", () -> new MyBlock(properties));

// Fabric export (what gets generated)
public static final Block CUSTOM_BLOCK = Registry.register(BuiltInRegistries.BLOCK, ResourceLocation.fromNamespaceAndPath("mymod", "custom_block"), new MyBlock(properties));
```

**Export Targets:**

Each exporter generates a complete, buildable project:

| Target | Build System | Key Patterns |
|--------|-------------|--------------|
| Forge (`src/export/forge/`) | Forge Gradle | `@Mod`, `DeferredRegister`, Forge event bus |
| NeoForge (`src/export/neoforge/`) | ModDevGradle | `@Mod`, NeoForge registry, NeoForge events |
| Fabric (`src/export/fabric/`) | Fabric Loom | `ModInitializer`, `Registry.register`, Fabric callbacks |
| Quilt (`src/export/quilt/`) | Quilt Loom | `ModInitializer` with its Quilt `ModContainer`; QSL and Quilted Fabric API where Quilt has them (1.20.4), Fabric API on Quilt Loader for newer versions, up to 1.21.11. 26.4.1 follows once Quilt Loader is ready for it |
| Architectury (`src/export/architectury/`) | Architectury Loom | Common module on the Architectury API, `@ExpectPlatform`, a small module per loader |
| Data Pack (`src/export/datapack/`) | None | `.mcfunction` files, JSON, `pack.mcmeta` |
| Resource Pack (`src/export/resourcepack/`) | None | Textures, models, sounds, blockstate overrides, shaders |

**Multiloader (Architectury):**
- Common module with shared code (Studio abstraction layer compiled to Architectury API)
- Per-loader modules generated from common module
- Architectury Gradle buildscript

### 7. Testing Environment (`src/testing/`)

**Automated Tests:**
```java
@StudioTest
void customBlockDropsItem() {
    world.setBlock(pos, ModBlocks.CUSTOM_BLOCK);
    player.setMainHand(Items.DIAMOND_PICKAXE);
    player.breakBlock(pos);
    assertThat(world.getBlock(pos)).isAir();
    assertThat(player.inventory()).contains(ModItems.CUSTOM_ITEM);
}
```

Tests execute inside the embedded Minecraft instance. No separate server. No `@GameTest` boilerplate.

**Performance Profiler:**
- Server tick time breakdown (per-system: entities, blocks, world gen, networking)
- Entity count and type distribution
- Chunk loading time and queue depth
- Memory allocation rate and GC pauses
- Custom mod hook timing

**Multiplayer Simulation:**
- Spawn N simulated player connections
- Configurable movement patterns (exploring, stationary, building)
- Network latency injection
- Concurrent chunk loading stress test

**Version Matrix:**
- Project compatibility map per Minecraft version
- Automatic API migration hints (renamed methods, moved registries, changed signatures)
- Export and test against multiple versions from one project

## Data Model

### Project File (SQLite)

```
studio_project.db
  |-- registry_entries    (type, id, properties, source_file, visual_editor_state)
  |-- source_files        (path, content_hash, last_modified, compilation_state)
  |-- resources           (path, type, content_hash, preview_thumbnail)
  |-- undo_history        (timestamp, action, before_state, after_state)
  |-- metadata            (project_name, mod_id, version, minecraft_version, authors)
  |-- export_configs      (target, settings, last_export_time)
```

## Implementation Status

This architecture document describes the full vision. The project is being built in layers, with each layer fully functional before the next begins.

### Layers 1 to 3: Data Model, Export Engine, Abstraction Layer and Editor APIs (v0.5.0)

The Python prototype implements the **Project Model** and **Export Engine** subsystems from the diagram above. This is the foundation that proves the cross-loader abstraction works before investing in the full IDE shell.

| Architecture Component | Implementation | Status |
|----------------------|----------------|--------|
| Project Model -- Block registry | `mcstudio.model.block` -- 14 materials, full property set | Done |
| Project Model -- Item registry | `mcstudio.model.item` -- food, tool, creative tab support | Done |
| Project Model -- Recipe registry | `mcstudio.model.recipe` -- all 8 vanilla types, brewing, and the mod's own types | Done |
| Project Model -- Loot table registry | `mcstudio.model.loot` -- pools, conditions, functions | Done |
| Project Model -- Entity registry | `mcstudio.model.entity` -- 8 base classes, 19 AI goals, spawn rules, per-loader Java codegen | Done |
| Project Model -- World gen registry | `mcstudio.model.worldgen` -- biomes, features, placement, codegen | Done |
| Project Model -- Terrain | `mcstudio.model.terrain` -- a graph of 19 kinds of density function nodes, own noises, sea level and blocks | Done |
| Project Model -- Structures | `mcstudio.model.structure` -- pieces, jigsaws, weighted pools, processors, and where they are built | Done |
| Project Model -- Advancements | `mcstudio.model.advancement` -- display, criteria, requirements | Done |
| Project Model -- Events | `mcstudio.model.event` -- 14 event types, per-loader codegen | Done |
| Project Model -- Configs | `mcstudio.model.config` -- typed entries with ranges, per-loader codegen | Done |
| Project Model -- Sounds | `mcstudio.model.sound` -- variants, streaming, subtitles | Done |
| Project Model -- Commands | `mcstudio.model.command` -- argument trees, permissions, aliases | Done |
| Project Model -- Block entities | `mcstudio.model.block` -- saved fields, inventories, ticking, sync to players | Done |
| Project Model -- Data attachments | `mcstudio.model.attachment` -- on players, entities, chunks and worlds | Done |
| Project Model -- Networking | `mcstudio.model.packet` -- typed packets in both directions | Done |
| Project Model -- Screens | `mcstudio.model.screen` -- slots, buttons, labels, progress bars, text fields, images | Done |
| Project Model -- Serialization | JSON save/load with full round-trip | Done |
| Export Engine -- Fabric | Complete Fabric Loom project generation | Done |
| Export Engine -- Forge | Complete Forge Gradle project generation | Done |
| Export Engine -- NeoForge | Complete ModDevGradle project generation | Done |
| Export Engine -- Data Pack | Vanilla data pack generation | Done |
| Export Engine -- Quilt | Quilt Loom project generation | Done |
| Export Engine -- Resource Pack | Standalone resource pack generation | Done |
| Export Engine -- Multiloader | Architectury project generation | Done |
| Code Generation | `mcstudio.codegen.java` -- JavaWriter with formatting | Done |
| Java Data Generation | `mcstudio.codegen.datagen` -- `RecipeProvider` and `LootTableProvider` classes, checked against the JSON files | Done |
| Texture Generation | `mcstudio.texgen` -- placeholder PNGs from stdlib, for whatever isn't drawn yet | Done |
| Validation Engine | `mcstudio.validate` -- references, IDs and impossible settings, checked against real servers | Done |
| CLI | 9 commands: new, add-block, add-item, validate, export, info, loaders, window, server | Done |
| First window | `mcstudio.app` -- one simple version of the explorer, the pictures and the properties, shipped as `mcstudio.exe` | Done |
| Explorer Panel | A first version in `mcstudio.app.explorer`; the full one comes with the IDE shell: it's in `desktop/compose` | Done (Layer 4) |
| 3D Viewport | -- | Not started (Layer 7) |
| Code Editor | -- | Not started (Layer 5) |
| Visual Editors -- Textures, seeds, server settings | `mcstudio.visual.texture`, `seeds` and `server`, with simple panels in the first window | Done |
| Block looks, color filters and shaders | `mcstudio.visual.look` and `mcstudio.codegen.shaders`, looked at in the real game | Done |
| Visual Editors -- APIs | `mcstudio.visual` -- every editor in section 5, with undo and previews | Done |
| Visual Editors -- Panels, sync with code | -- | Not started (Layer 6) |
| Testing Environment | -- | Not started (Layer 8) |
| IDE Shell | Compose Desktop, picked after trying the same window in JavaFX too. The first window is in `desktop/compose` | Done (Layer 4) |

Layers 1 to 3 are complete. The task tables are in [`ROADMAP_1.0.md`](./ROADMAP_1.0.md), and what this table looked like at v0.2.0 is in [`HISTORY.md`](./HISTORY.md).

**What this proves:** A mod can be defined once as a structured data model and exported to four different modloaders (Fabric, Forge, NeoForge, Quilt), or to one Architectury project for several of them, plus vanilla data packs and resource packs, producing correct, buildable Gradle projects with idiomatic registration patterns. The abstraction works.

1845 passing tests, plus a build and server check on all 16 loader and version combinations (`tests/build_exports.py`). Zero external dependencies.

With 1.21.11 and 26.4.1 there are 23 combinations by now: Fabric, NeoForge and Forge on both, and Quilt on 1.21.11. Architectury on 1.21.11 makes it 24, and on 26.4.1 it makes 25. The new window in Kotlin writes the same files for all of them.

**When a mod changes Minecraft itself** (another look for one of its blocks, a shader, a color filter), its files have to be on top of Minecraft's own. Every loader does that by itself, except NeoForge on 1.20.4. There, the export writes one more class, `<Mod>Packs.java`. It gives the game the mod's files a second time, as a pack that is always on, always on top, and only has what's in the `minecraft` folder. `changes_minecraft` in `mcstudio.export.base` decides whether a mod needs it. Architectury's NeoForge module gets the same class.

*Modular: this belongs to Minecraft Studio, a small repo of its own inside [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation). Take the project's folder out and it still works, these documents included.*

---

*Theme overview: [`../MCME.md`](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Minecraft%20Innovations/MCME.md)*
