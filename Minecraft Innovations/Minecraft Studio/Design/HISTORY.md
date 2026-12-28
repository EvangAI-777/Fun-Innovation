# Minecraft Studio -- What the Docs Said Before

The other documents say where Minecraft Studio is today. This one keeps where it was, word for word, so that nothing gets lost when a plan comes true. Newest first. For today, see [`ROADMAP_1.0.md`](./ROADMAP_1.0.md), [`ARCHITECTURE.md`](./ARCHITECTURE.md) and [`STUDYME.md`](../STUDYME.md).

*Modular: this belongs to Minecraft Studio, a small repo of its own inside [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation). Take the project's folder out and it still works, these documents included.*

## April 2026: The Roadmap at v0.4.0

What needs to happen between v0.4.0 (where we are) and v1.0.0 (a usable desktop application that can create, preview, and export Minecraft mods).

### Where We Are (v0.4.0)

Layers 1-2 are complete. The Python testing phase proves the core abstraction: define a mod once as structured data, export it to Fabric, Forge, NeoForge, Quilt, vanilla data pack, or resource pack. 219 tests, zero external dependencies, CLI-driven. All modeled types generate correct output for all 6 loaders.

**What works:**
- Full data model: blocks (with tags), items (with tags), recipes (all 7 types), loot tables, entities (8 base classes, 15 AI goals), biomes/world gen (11 feature types), advancements, event handlers (14 event types), mod configs (typed entries with ranges)
- Java code generation: JavaWriter, entity class generator, worldgen codegen, per-loader event handler codegen, per-loader config class codegen
- Fabric export: ModInitializer, Registry.register, entity registry, BiomeModifications API, FabricItemGroup creative tab, event callbacks, JSON config loader, advancements, lang file, tag JSONs
- Forge export: @Mod, DeferredRegister, @SubscribeEvent events, ForgeConfigSpec config, advancements, lang file, tag JSONs
- NeoForge export: DeferredBlock/DeferredItem/DeferredHolder, NeoForge.EVENT_BUS events, ForgeConfigSpec config, advancements, lang file, tag JSONs
- Quilt export: quilt.mod.json, QSL dependencies, ModContainer initializer, event callbacks, JSON config, advancements
- Data pack export: recipes, loot tables, tags, worldgen JSONs, advancements
- Resource pack export: pack.mcmeta, blockstate/model JSONs, lang file, textures, sounds.json
- Placeholder texture generation (stdlib-only PNG writer)
- CLI: new, add-block, add-item, export, info, loaders

### Layer 2 (v0.4.0) -- Abstraction Layer ✓ DONE

| Task | Status |
|------|--------|
| Event model (14 event types, per-loader codegen for Fabric/Forge/NeoForge/Quilt) | **Done** |
| Config model (typed entries with ranges, ForgeConfigSpec + JSON config codegen) | **Done** |
| Advancement model (display, criteria, triggers, requirements, JSON export) | **Done** |
| Quilt exporter (quilt.mod.json, QSL, ModContainer initializer) | **Done** |
| Resource pack exporter (pack.mcmeta, models, textures, lang, sounds) | **Done** |
| Networking model (custom packet definitions, serialization schema) | Remaining |
| Capability/data attachment model | Remaining |
| Command model (brigadier command tree) | Remaining |
| GUI/screen model (container screen layout) | Remaining |
| Sound event model | Remaining |
| Architectury/multiloader exporter | Remaining |
| Block entity / tile entity model | Remaining |

**Exit criteria (met for events/config/advancements):** A mod using events and configs can be defined in the model and exported. The abstraction layer is thin enough that generated code is readable.

### Layer 3 (v0.5.0) -- Visual Editor APIs (headless)

Build the editor logic as Python APIs that manipulate the model programmatically. No GUI yet -- these are the "brains" that the visual editors will use.

| Task | Effort | Priority |
|------|--------|----------|
| Recipe editor API (place items in grid, validate patterns, generate model objects) | Small | High |
| Loot table editor API (add/remove pools, entries, conditions, set probabilities) | Small | High |
| Entity AI editor API (goal ordering, parameter validation, goal compatibility checks) | Medium | High |
| World gen editor API (biome parameter conflict detection, feature preview data) | Medium | High |
| Block property editor API (material presets, property templates) | Small | Medium |
| Item property editor API (food/tool templates, enchantability presets) | Small | Medium |
| Validation engine (cross-reference checking: recipes reference valid items, loot tables reference valid blocks, etc.) | Medium | High |
| Undo/redo system for model mutations | Medium | High |

**Exit criteria:** Every visual editor described in ARCHITECTURE.md has a programmatic API that can be driven from tests. A comprehensive validation pass catches dangling references, invalid IDs, and impossible configurations.

### Binary Milestone: x64 Desktop IDE

Before the Java/Kotlin transition, the Python export engine ships as `mcstudio.exe` — a standalone Windows x64 desktop IDE with Roblox Studio-inspired panel UX, built via GitHub Actions CI using PyInstaller or Nuitka. This is the first binary release. Users download it and create mod projects without installing Python.

| Task | Effort | Priority |
|------|--------|----------|
| PyInstaller/Nuitka build configuration | Small | Critical |
| GitHub Actions workflow: build + upload release artifact | Small | Critical |
| GitHub Release automation on tag push | Small | High |
| Smoke tests for the built binary | Small | High |

### The Shipping Plan

- **v0.3.0** -- **Shipped.** Complete CLI tool for generating mod projects with entity/worldgen codegen, lang files, tags, and creative tabs.
- **v0.4.0** -- **Shipped.** Abstraction layer with events, configs, advancements, Quilt and resource pack exporters. 6 export targets, 219 tests.
- **v0.5.x** -- **x64 desktop IDE.** `mcstudio.exe` with Roblox Studio-inspired panel UX, wrapping the export engine. Downloadable from GitHub Releases.

## April 2026: STUDYME.md at v0.4.0

| Target | Output |
|--------|--------|
| Forge | Forge MDK project |
| NeoForge | NeoForge MDK project |
| Fabric | Fabric Loom project |
| Quilt | Quilt Loom project |
| Data Pack | Vanilla data pack |
| Resource Pack | Vanilla resource pack |
| Multiloader | Architectury project |

| Layer | Name | What It Delivers | Status |
|-------|------|-----------------|--------|
| **1** | **Data Model + Export Engine** | Complete mod content model, Java code generation, multi-loader project export, entity/worldgen codegen, lang files, tags, creative tabs, CLI | **v0.3.0 -- complete** |
| **2** | **Abstraction Layer** | Event model + codegen, config model + codegen, Quilt exporter, resource pack exporter, advancement model + export | **v0.4.0 -- in progress** |
| **3** | **Visual Editors (headless)** | Recipe editor, loot table editor, entity AI editor, world gen editor -- as programmatic APIs that generate model objects (no GUI yet) | Planned |
| | **Binary Milestone** | `mcstudio.exe` — x64 desktop IDE with Roblox Studio-inspired panel UX. Export engine modules compiled via PyInstaller/Nuitka, built by GitHub Actions CI | **Next after Layer 3** |
| **4** | **IDE Shell + Explorer** | JavaFX or Compose Desktop application frame, Explorer panel, Properties panel, project management | Planned |
| **5** | **Code Editor** | Embedded Java/Kotlin editor with Minecraft-aware autocomplete, ECJ incremental compilation | Planned |
| **6** | **Visual Editor GUI** | Wire the Layer 3 APIs into interactive JavaFX/Compose panels with drag-and-drop | Planned |
| **7** | **3D Viewport** | Embedded Minecraft client with classloader isolation and hot-reload | Planned |
| **8** | **Testing + Publishing** | In-viewport test harness, performance profiler, one-click CurseForge/Modrinth publish | Planned |

### Layer 1: Data Model + Export Engine -- v0.3.0 (complete)

Zero external dependencies. Python 3.10+. `pip install -e .` then `mcstudio` to use.

**Data model** (`mcstudio.model`):

| Module | What it does |
|--------|-------------|
| `project` | Complete mod project container with JSON save/load, registry management, Java class/package name generation, creative tab label, duplicate ID enforcement across all registries |
| `block` | Block definitions -- 14 material types, hardness, resistance, luminance, tool requirements, drops, collision, transparency, tags. Resource location ID validation |
| `item` | Item definitions -- stack sizes, creative tabs, food properties (nutrition, saturation, meat, always-edible), tool properties (tier, damage, speed, durability), tags. Resource location ID validation |
| `recipe` | All 7 vanilla recipe types -- shaped, shapeless, smelting, blasting, smoking, stonecutting, smithing transform |
| `loot` | Loot tables with pools, weighted entries, all 6 condition types (silk touch, without silk touch, match tool, explosion, player kill, random chance with configurable probability), functions (set count, enchant, looting) |
| `entity` | Entity type definitions -- 8 base classes (LivingEntity through TamableAnimal), 15 AI goal types, entity attributes, spawn rules with biome targeting and mob categories, hitbox dimensions |
| `worldgen` | World generation -- biomes with multi-noise parameters (temperature, humidity, continentalness, erosion, depth, weirdness), sky/fog/water/grass colors, 11 feature types, placement configs with height ranges |

### Layer 2: Abstraction Layer -- v0.4.0

Building on Layer 1's foundation with cross-cutting mod features: events, configs, advancements, and two new exporters.

**New model types** (`mcstudio.model`):

| Module | What it does |
|--------|-------------|
| `advancement` | Custom advancements -- display (icon, title, description, frame), criteria with trigger types (inventory_changed, placed_block, killed_entity, etc.), requirements (AND/OR logic), parent chains |
| `event` | Event handler model -- 14 event types (player join/leave/respawn, block break/place, entity spawn/death, server lifecycle, world tick/load), priority levels, custom body lines |
| `config` | Typed mod configuration -- ConfigEntry (bool/int/float/string with defaults, comments, min/max ranges), ConfigSection, ModConfig. Per-loader codegen |

**New code generation** (`mcstudio.codegen`):

| Module | What it does |
|--------|-------------|
| `events` | Per-loader event handler Java class generation. Fabric/Quilt: callback-based registration (ServerPlayConnectionEvents, PlayerBlockBreakEvents, etc.). Forge: @SubscribeEvent on MinecraftForge.EVENT_BUS. NeoForge: @SubscribeEvent on NeoForge.EVENT_BUS |
| `config` | Per-loader config class generation. Forge/NeoForge: ForgeConfigSpec.Builder with defineInRange, comments, sections. Fabric/Quilt: simple JSON config loader class + default config JSON file |

**New exporters** (`mcstudio.export`):

| Module | What it does |
|--------|-------------|
| `quilt` | Full Quilt Loom project export -- quilt.mod.json (schema_version 1, quilt_loader section), QSL dependencies, ModContainer-based initializer. Registry code reuses Fabric patterns via QSL compatibility |
| `resourcepack` | Standalone resource pack export -- pack.mcmeta, blockstate/model JSONs, lang file, placeholder textures, empty sounds.json |

**Export engine additions** (all 6 exporters):
- Advancement JSON export under `data/<mod_id>/advancement/`
- Event handler class generation with mod class registration calls
- Config class generation with loader-specific patterns
- Advancement lang entries auto-generated

219 passing tests across 3 test files. 6 export targets: Fabric, Forge, NeoForge, Quilt, Data Pack, Resource Pack.

### Next Milestone: x64 Windows Desktop Application

Minecraft Studio ships as `mcstudio.exe` — a full desktop IDE drawing heavily from **Roblox Studio's panel-based UX**. Dockable Explorer panel with registry-organized project tree, Properties inspector, tabbed visual editors, and eventually a 3D viewport — the same familiar layout that lets millions of Roblox creators build games in an hour. The UI concept is already documented in this file's Components section and the ASCII wireframe above.

Each layer of the export engine (model, codegen, export) is developed and tested as a modular Python component. Once tested in CI, the modules are compiled into the desktop application via PyInstaller or Nuitka, built by GitHub Actions CI and uploaded as a GitHub Release artifact. Current roadmap features (remaining Layer 2 items, Layer 3 editor APIs) are building the modules that ship inside this application.

### Primary Distribution: x64 Windows Binaries

1. **Near-term: `mcstudio.exe` (desktop IDE, Python-based)** — PyInstaller/Nuitka, GitHub Actions CI. Roblox Studio-inspired panel UX wrapping the Layers 1-3 export engine. Ships with visual project management, export to all loaders, and the editor APIs. Next milestone.

2. **Long-term: Full IDE (Java/Kotlin)** — jlink/jpackage with embedded JRE. Layers 4-8: embedded Minecraft viewport, code editor with hot-reload, full visual editors. The complete Roblox-Studio-for-Minecraft vision. The standalone installer ships with full dependencies: JavaFX for the IDE shell, rich GUI libraries, embedded Minecraft client, full compilation toolchain — everything the design docs describe. Users don't install Java, don't configure PATH, don't care about JDK versions.

## February 2026: The Architecture at v0.2.0

About the window, before we tried both: **Technology:** JavaFX or Jetpack Compose Desktop. JavaFX is the conservative choice (mature, well-documented, Java-native). Compose Desktop is the modern choice (Kotlin-first, declarative, better DPI scaling). Decision deferred until prototyping.

### Layer 1: Data Model + Export Engine (v0.2.0 -- complete)

The Python prototype implements the **Project Model** and **Export Engine** subsystems from the diagram above. This is the foundation that proves the cross-loader abstraction works before investing in the full IDE shell.

| Architecture Component | Implementation | Status |
|
