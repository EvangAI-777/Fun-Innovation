# Fun-Innovation

Building things that have never existed before—and having fun while doing it. Every project here is a collaboration between human and AI, pushing into territory neither would reach alone. Organized by theme, open to whatever comes next.

## Every Project Is a Small Repo

This whole repo is modular. Every project folder is a small repo inside this one: pull it out, put it anywhere, and it still works. Nothing in a project points to a file outside of its own folder, and its links to the rest of the repo are full `https://` addresses. So take the one thing you like and leave the rest. `make test-modular` copies every project into an empty folder and runs its tests there, on every pull request.

The same goes for the small things inside a project. Every app and every program is one file that works alone, each Kitchen level too. So do Minecraft Studio's desktop window and GeoVox's example.

**License:** [MIT](LICENSE). Use anything here, change it and share it, and keep the license with it. Every project has its own copy. Two things aren't ours to give away: everything the original team made for [OvertaleRPG](./Undertale%20Innovations/OvertaleRPG/OVERME.md) belongs to its artists, and three.js in The Kitchen has [its own MIT license](./OMNI%20INNOVATIONS/The%20Kitchen/vendor/three-LICENSE.txt).

## Directories

### [INVALID_REQUEST](./INVALID_REQUEST/)

The original session. Seven standalone projects built in a single sitting from a session the system flagged as invalid before it started. No dependencies -- everything runs as-is:

- **[Ecosystem](./INVALID_REQUEST/HTML%20Files/ecosystem.html)** -- emergent life simulation with plants, herbivores, and predators creating complex behavior from simple rules, with an integrated "Reality 101" study guide connecting simulation dynamics to real-world population data (HTML, browser-based)
- **[Flow Field](./INVALID_REQUEST/HTML%20Files/flowfield.html)** -- Perlin noise flow field with thousands of particles creating organic visual patterns (HTML, browser-based)
- **[Generative Music](./INVALID_REQUEST/HTML%20Files/generative-music.html)** -- algorithmic music synthesizer producing endless, never-repeating compositions (HTML, browser-based)
- **[Academic Planner](./INVALID_REQUEST/HTML%20Files/academic-planner.html)** -- dynamic academic schedule planner with OCR document scanning (HTML, browser-based)
- **[Notes Organizer](./INVALID_REQUEST/HTML%20Files/notes-organizer.html)** -- rich text notes app with folders, markdown/HTML editing, and import/export (HTML, browser-based)
- **[Living Story](./INVALID_REQUEST/Python%20Files/living_story.py)** -- interactive fiction that tracks your personality and remembers who you've been (Python, terminal-based)
- **[Verse Engine](./INVALID_REQUEST/Python%20Files/verse_engine.py)** -- poetry generator with five distinct voices and multiple forms (Python, terminal-based)

See [`INVALID_REQUEST/DELETEME.md`](./INVALID_REQUEST/DELETEME.md) for the full story and project details.

### [Roblox Innovations](./Roblox%20Innovations/)

Reimaginings of every INVALID_REQUEST project for Roblox Studio -- not ports, but designs that take advantage of 3D space, physics, and multiplayer. All buildable with stock Studio and Luau, all 28 Luau files audited against the February 2026 API surface, and checked against Roblox's own docs in December 2026. Nobody has played them in Studio yet, so each has a list of what to try. Each project has its own subdirectory with a versioned SETUP.md:

- **[Flow Field Obby](./Roblox%20Innovations/Flow%20Field%20Obby/)** -- floating platforms drift through noise-driven currents, players learn to read the flow (v1.0.3)
- **[Verse Engine Skywriting](./Roblox%20Innovations/Verse%20Engine%20Skywriting/)** -- poems materialize as 3D particle text in the sky, drift upward, and dissolve (v1.0.3)
- **[Ecosystem Survival](./Roblox%20Innovations/Ecosystem%20Survival/)** -- third-person survival where players pick a species -- plants included -- and coexist in a Perlin-noise biome grid (v1.1.0)
- **[Generative Music Rooms](./Roblox%20Innovations/Generative%20Music%20Rooms/)** -- six mood-themed rooms in a hexagonal ring, composition reacts to player count and activity, and every room has the echo of its own shape (v1.1.0)
- **[Living Story RPG](./Roblox%20Innovations/Living%20Story%20RPG/)** -- persistent multiplayer town where NPCs remember individual players via DataStore, and the town itself changes with the people in it (v1.1.0)
- **[Academic Planner Study Hub](./Roblox%20Innovations/Academic%20Planner%20Study%20Hub/)** -- virtual campus with dorm desks, color-coded assignment sticky notes, and shared study rooms (v1.0.4)
- **[Notes Organizer Bulletin Board](./Roblox%20Innovations/Notes%20Organizer%20Bulletin%20Board/)** -- notes become framed objects placed on walls and tables, Markdown shows as styled text, folders become rooms, and private notes can only be read by their writer (v1.1.0)

See [`Roblox Innovations/FUNME.md`](./Roblox%20Innovations/FUNME.md) for the theme overview and each project's SETUP.md for Studio setup instructions.

### [Minecraft Innovations](./Minecraft%20Innovations/)

Minecraft infrastructure tooling. Two projects, each with its own subdirectory, architecture documents, and scaffolded source structure:

- **[GeoVox](./Minecraft%20Innovations/GeoVox/)** (v0.3.0, testing phase) -- a pipeline for converting real-world 3D data into playable Minecraft worlds, shipping as a standalone `geovox.exe` desktop terrain editor drawing from WorldPainter's familiar layout. Each pipeline module is developed and tested in the Python CLI, then compiled into the desktop application via GitHub Actions CI. Testing phase features: heightmap ingest with preprocessing (smooth, crop, resample), multi-heightmap stitching, grid engine with slope computation, palette composition with elevation/slope conditions and validation, 5 themed palettes, .mcfunction, .nbt structure, .litematic schematic, and Sponge schematic export. 89 passing tests.
- **[Minecraft Studio](./Minecraft%20Innovations/Minecraft%20Studio/)** (v0.6.1, testing phase) -- a standalone IDE for Minecraft mod creation, shipping as `mcstudio.exe` with a Roblox Studio-inspired panel-based UX. Each export engine module is developed and tested in the Python CLI, then compiled into the desktop IDE. Testing phase features (Layers 1-3): mod project model (blocks, items, entities, biomes, recipes, loot tables, advancements, events, configs, sounds, commands, block entities, data attachments, packets, screens, particles, potions, terrain, structures), visual editors as Python APIs with undo (recipes, loot, mobs, world, terrain, structures, blocks, items, screens, particles), a validation engine, a first desktop window ([download `mcstudio.exe`](https://github.com/EvangAI-777/Fun-Innovation/releases), or `mcstudio window`), a second one in Kotlin where you start a mod, add to it and pick your own shortcuts (`mcstudio-window.zip`, same place), Java code generation for all of them, and working exporters for Fabric, Forge, NeoForge, Quilt, Architectury (several loaders from one project), vanilla Data Packs, and Resource Packs with entity registration, worldgen/biome export, language files, tag generation, creative tabs, and placeholder textures. For Minecraft 1.20.4, 1.21.3 and 1.21.4 on every loader, 1.20.1 on Forge, and the new ones, 1.21.11 and 26.4.1, on Fabric, NeoForge and Forge, with 1.21.11 on Quilt and Architectury too, and 26.4.1 on Architectury. Both windows export for all of these. 1845 passing tests.

See [`Minecraft Innovations/MCME.md`](./Minecraft%20Innovations/MCME.md) for the theme overview, [`GeoVox/VOXELME.md`](./Minecraft%20Innovations/GeoVox/VOXELME.md) and [`Minecraft Studio/STUDYME.md`](./Minecraft%20Innovations/Minecraft%20Studio/STUDYME.md) for project overviews.

### [Undertale Innovations](./Undertale%20Innovations/)

Projects that take the Undertale universe seriously -- fan games, revivals, tools, and experiments. Each project lives in its own subdirectory. Current project:

- **[OvertaleRPG](./Undertale%20Innovations/OvertaleRPG/)** -- revival of an abandoned Undertale fan game whose dev team showed their production folder to the public in 2017. The artists still own their work, so nothing of theirs is used for now. Artwork, music, playable builds, and six design documents. `Original Archive/` has the folders for what the artists say yes to; `Revival/` is where new work goes. **On hold** -- the structure and five-phase revival plan are in place, ready to be picked back up and remade into something really cool.

See [`Undertale Innovations/UNDERME.md`](./Undertale%20Innovations/UNDERME.md) for the theme overview and [`OvertaleRPG/OVERME.md`](./Undertale%20Innovations/OvertaleRPG/OVERME.md) for the full project story and revival plan.

### [OMNI INNOVATIONS](./OMNI%20INNOVATIONS/)

Mathematics across universes, and creative tools born from the same philosophy. Five parallel subdirectories:

- **[Omniversal Mathematics](./OMNI%20INNOVATIONS/Omniversal%20Mathematics/)** -- the theoretical foundation. Omnidirectional Mathematics is a formal notation system for describing transformations across dimensional spaces, with fourteen fundamental operations composing into expressions that describe movement between any two points in any dimensional space. The core axiom: Movement = Transformation Sequence. Its playground (v1.0.1) is five rooms of math you can touch: visual proofs and compass constructions, number theory, groups and their tables, paths of the notation in 3D, and category theory diagrams. Zero dependencies -- open the HTML file in any browser. 45 passing tests.

- **[Omniversal Calculator](./OMNI%20INNOVATIONS/Omniversal%20Calculator/)** (v1.5.0) -- the world's first Omniversal Calculator. Nine mathematical universes in a single browser-based interface, each with its own color identity, custom input layout, and genuine math engine. The Real universe features an expression-based engine with a recursive-descent parser, clickable cursor, and live result preview, with pill-shaped buttons in the unified site-wide palette. Every button press inserts at the cursor position; implicit multiplication (e.g., 2π = 2×π), postfix operators (!, %), degree/radian toggle, inverse trig, factorial, logarithms, and smart parentheses are all supported. Eight conventional universes (real, complex, modular, matrix, quaternion, boolean, tropical, dual) plus the Omnidirectional universe with two modes: **Build** (step-by-step transformation constructor) and **Receive & Graph** (type or paste omniversal coordinates as text and the calculator parses and visualizes the transformation path). The Receive & Graph parser accepts formal Unicode notation (`⊕[3]⟲[90°]◬⊠∿`), ASCII shorthand (`ascend[3] cw[90] boundary intersect wave`), or any mix, with contextual autocomplete as you type. Includes an animated starfield background, Argand diagram visualization, live truth tables, automatic differentiation, and dimensional path visualization. Zero dependencies -- open the HTML file in any browser. 174 passing tests.

- **[Omni Writer](./OMNI%20INNOVATIONS/Omni%20Writer/)** (v2.2.0) -- a creative writing tool born from the Omni Writer persona, with built-in AI Mode supporting three providers (Gemini, OpenAI, Anthropic) plus an experimental Perchance integration (free, no API key, but only works on perchance.org). Toggle AI on for three actions: Continue (extend your story), Enhance (rewrite selected text), and Generate (write from a prompt) -- all streaming token by token. New in v2.1: directive input to steer the AI's direction, Ideas panel with Next/Style/Critique tabs, one-paragraph-at-a-time mode, purple prose guard, paragraph-level undo, and paragraph ratings. Smart context management automatically summarizes long stories, in layers of summaries, and tokens are counted for real by the provider itself. Distraction-free rich text editing with story continuation, multi-chapter management, a localStorage story library, and export to plain text, markdown, and HTML. Unified dark purple theme matching the site-wide palette. Zero dependencies -- open the HTML file in any browser.

- **[The Loop of Resolution](./OMNI%20INNOVATIONS/The%20Loop%20of%20Resolution/)** (v1.0.0) -- an interactive study of authentic leadership in the cycle between unclear and clear. Play three branching scenarios (code, relationships, agent swarms) where every choice hides its stance until you commit, then carry your pattern into the Resolution Field, a live simulation of 32 agents caught between True North and two shallow decoys. Progress saves in your browser. Zero dependencies -- open the HTML file in any browser. 50 passing tests.

- **[The Kitchen](./OMNI%20INNOVATIONS/The%20Kitchen/)** (v0.3.0, playable prototype) -- a first-person 3D horror game that takes a working kitchen as its map. In Lights On, walk down the stairs, clock in, work your shift, stay out of the tall boss's way, and be there when the lights go off. Night Corridor is the same place after closing. No hitboxes: feet land on the real floor and hands only affect what they reach. Every texture and sound is generated by code, and three.js is bundled -- open the HTML file in any browser, even offline. 63 passing tests.

See [`OMNI INNOVATIONS/OMNIME.md`](./OMNI%20INNOVATIONS/OMNIME.md) for the theme overview, [`Omniversal Mathematics/MATHME.md`](./OMNI%20INNOVATIONS/Omniversal%20Mathematics/MATHME.md) for the formal notation specification, [`Omniversal Calculator/CALCULATEME.md`](./OMNI%20INNOVATIONS/Omniversal%20Calculator/CALCULATEME.md) for the calculator guide, [`Omni Writer/WRITEME.md`](./OMNI%20INNOVATIONS/Omni%20Writer/WRITEME.md) for the writer guide, [`The Loop of Resolution/LOOPME.md`](./OMNI%20INNOVATIONS/The%20Loop%20of%20Resolution/LOOPME.md) for the leadership study guide, and [`The Kitchen/STAYME.md`](./OMNI%20INNOVATIONS/The%20Kitchen/STAYME.md) for the game guide and controls.

### [Audio Innovations](./Audio%20Innovations/)

New and creative approaches to audio -- production tools, compositional systems, sound design experiments, and anything else that rethinks how music and sound get made. Some projects are conversational (AI as collaborator), some may take entirely different forms. Current project:

- **[AutoMuse](./Audio%20Innovations/AutoMuse/)** (v0.3.0, testing phase) -- a hybrid desktop DAW + AI chatbot shipping as `automuse.exe`, drawing from FL Studio/Ableton/Audacity for the DAW side and Claude/Gemini/ChatGPT for the conversational AI side. Full standalone DAW that works without AI *and* full "vibe-coding" style creation via conversation -- both modes simultaneously. Each module is developed and tested in the Python CLI, then compiled into the desktop application. Testing phase features: music theory engine (28 scales, 25 chord types, key signatures, rhythm), harmony (10 progression templates, 6 voicing styles, harmonic analysis), composition (melody generation, motif system, arrangement, drum patterns, bass lines, counterpoint, multi-track score model), export (MIDI Type 1 multi-track + MusicXML), and the Muse conversational engine (27 commands, session save/load). 427 passing tests.

See [`Audio Innovations/HEARME.md`](./Audio%20Innovations/HEARME.md) for the theme overview and [`AutoMuse/MUSEME.md`](./Audio%20Innovations/AutoMuse/MUSEME.md) for the full project concept.

## Testing

3278 tests in 7 suites. They run through pytest and are wired into CI (GitHub Actions) and a top-level Makefile. Each project keeps its tests in its own `tests/` folder, so they come along when you pull it out.

| Suite | What it covers | Tests | Run with |
|-------|---------------|-------|----------|
| **GeoVox** | Unit + integration tests for the voxel pipeline -- grid, slope, palette, composer, heightmap ingest, preprocessing, stitching, four exporters, NBT writer, palette validation | 89 | `make test-geovox` |
| **Roblox Games** | Every game runs in a small pretend Roblox: players join, press things, save and leave, and animals live for hours. Plus a check of all 28 Luau scripts -- architecture conformance, deprecated API detection, config sanity, cross-module references, text filtering and its budget, safe saves, documentation, PoetryEngine template integrity | 150 | `make test-roblox` |
| **Original Projects** | Functional tests for verse_engine.py (word banks, voice configs, template integrity, all generation modes) and living_story.py (personality tracking, trait logic, story state, scenario playthroughs), every possible playthrough of the story, the real Ecosystem simulation, plus the tags and scripts of the HTML projects | 72 | `make test-originals` |
| **AutoMuse** | Unit + integration tests for the composition engine -- notes, intervals, scales, chords, keys, rhythm, progressions, harmonic analysis, voicings, motifs, melody generation, arrangement, drums, bass, counterpoint, score model, MIDI writer, MusicXML export, and the Muse conversational interface | 427 | `make test-automuse` |
| **Minecraft Studio** | Unit + integration tests for the mod data model and export engine -- blocks, items, entities, biomes, recipes, loot tables, advancements, events, configs, sounds, commands, block entities, data attachments, packets, screens, project serialization, Java codegen, Fabric/Forge/NeoForge/Quilt/Architectury/Data Pack/Resource Pack export with entity registration, worldgen, lang files, tags, creative tabs, drawn and placeholder textures, Java data generation, seed scrubbing, server settings, a picture for each side of a block, looks for blocks, color filters and shaders, validation engine | 1845 | `make test-mcstudio` |
| **Omniversal** | Structural validation + reference math-engine tests for the Omniversal Calculator (all 9 universes, Receive & Graph UI, expression parser, metadegrees, responsive tags, omni operators, no external deps), the Omni Writer (UI elements, AI Mode infrastructure, accessibility, export formats, localStorage, word count, HTML-to-markdown conversion), The Loop of Resolution (structure, accessibility, self-containment, scenario completeness and scoring), and The Kitchen (structure, bundled engine, offline self-containment, shift order, touch handlers, chores, body, people, saving) | 174 + 137 + 50 + 63, and 45 for Omniversal Mathematics | `make test-omniversal` |
| **Modular** | Every project gets copied into an empty folder and has to pass its own tests there, down to each game, level and web page. Its docs have to say so, and point to nothing outside. And the Codex Standard in `CLAUDE.md` has to be the same as in Blended and Possibility, with its box in the PR template and `AGENTS.md`. It checks that by a fingerprint and reads only this repo, because each of the three works on its own. Last, every version and every test count has to be the same everywhere it's written, in every document (`tools/versions.py`) | 226 | `make test-modular` |

Run everything: `make test`

The Roblox suite deserves a note: Luau scripts can't execute outside Roblox Studio, because they need Roblox around them. So the tests still parse every `.luau` file as text and validate structure and conventions, which catches the same class of bugs the v1.0.3 manual audit found (deprecated `tick()`, missing module references). And the tests bring a pretend one (`pretend_roblox.luau`), with players, saves that can fail, a text filter, buttons and time that goes as fast as we like. All seven games run in it on every pull request. It needs the [`luau`](https://github.com/luau-lang/luau/releases) program, and `make install-luau` gets it on Linux. It isn't the real Roblox, so what still needs a person is in [`FUNME.md`](./Roblox%20Innovations/FUNME.md).

CI runs all seven suites on every push to main and on every pull request.

## Adding New Directories

This repo is organized by project theme. Each directory is its own self-contained initiative with its own markdown file documenting what's inside. Every project in it has to work when its folder is pulled out on its own (see [Every Project Is a Small Repo](#every-project-is-a-small-repo)), and its docs say so. To add a new one:

1. Create a new directory at the repo root
2. Add a markdown file inside it describing the projects and how to run them
3. Add a section to this README under **Directories** with a brief summary and a link to the directory's markdown file

No strict naming conventions. No required templates. Just keep it organized and documented.

## Quick Start

**Original projects (INVALID_REQUEST):**
Seven standalone projects -- five browser-based HTML apps and two terminal-based Python programs. Open any `.html` file directly in a browser (no build step). Run Python files in any terminal with Python 3.6+ (no external packages). The full story and run instructions are in [`INVALID_REQUEST/DELETEME.md`](./INVALID_REQUEST/DELETEME.md).

**Roblox projects (Roblox Innovations):**
All seven projects are fully built -- reimaginings of INVALID_REQUEST projects for 3D multiplayer. See each project's SETUP.md for Studio setup instructions: [`Flow Field Obby`](./Roblox%20Innovations/Flow%20Field%20Obby/SETUP.md), [`Verse Engine Skywriting`](./Roblox%20Innovations/Verse%20Engine%20Skywriting/SETUP.md), [`Ecosystem Survival`](./Roblox%20Innovations/Ecosystem%20Survival/SETUP.md), [`Generative Music Rooms`](./Roblox%20Innovations/Generative%20Music%20Rooms/SETUP.md), [`Living Story RPG`](./Roblox%20Innovations/Living%20Story%20RPG/SETUP.md), [`Academic Planner Study Hub`](./Roblox%20Innovations/Academic%20Planner%20Study%20Hub/SETUP.md), and [`Notes Organizer Bulletin Board`](./Roblox%20Innovations/Notes%20Organizer%20Bulletin%20Board/SETUP.md). The theme overview is [`Roblox Innovations/FUNME.md`](./Roblox%20Innovations/FUNME.md).

**Minecraft projects (Minecraft Innovations):**
Two projects, both in testing phase — Python CLI modules that feed into x64 Windows desktop applications. [`GeoVox`](./Minecraft%20Innovations/GeoVox/) (v0.3.0) — `pip install -e .` then `geovox heightmap.png out.mcfunction` (see [`VOXELME.md`](./Minecraft%20Innovations/GeoVox/VOXELME.md)). [`Minecraft Studio`](./Minecraft%20Innovations/Minecraft%20Studio/) (v0.6.1) — `pip install -e .` or [download `mcstudio.exe`](https://github.com/EvangAI-777/Fun-Innovation/releases) and double-click it. The new window is there too: unzip all of `mcstudio-window.zip` and double-click `StudioCompose.exe`. In a terminal, `mcstudio new my_mod && mcstudio add-block my_mod.json custom_ore && mcstudio validate my_mod.json && mcstudio export my_mod.json fabric` to create and export a mod project (see [`STUDYME.md`](./Minecraft%20Innovations/Minecraft%20Studio/STUDYME.md)). The theme overview is [`Minecraft Innovations/MCME.md`](./Minecraft%20Innovations/MCME.md).

**Undertale projects (Undertale Innovations):**
Fan games, revivals, and experiments in the Undertale universe. Current project: [`OvertaleRPG`](./Undertale%20Innovations/OvertaleRPG/) (abandoned fan game revival from a 2017 Google Drive archive, see [`OVERME.md`](./Undertale%20Innovations/OvertaleRPG/OVERME.md)). The theme overview is [`Undertale Innovations/UNDERME.md`](./Undertale%20Innovations/UNDERME.md).

**Omni projects (OMNI INNOVATIONS):**
Mathematical tools and creative writing across universes. [`Omniversal Mathematics`](./OMNI%20INNOVATIONS/Omniversal%20Mathematics/) -- open `omniversal-mathematics.html` in any browser for five rooms of math you can touch (see [`MATHME.md`](./OMNI%20INNOVATIONS/Omniversal%20Mathematics/MATHME.md)). [`Omniversal Calculator`](./OMNI%20INNOVATIONS/Omniversal%20Calculator/) -- open `omniversal-calculator.html` in any browser for nine mathematical universes (see [`CALCULATEME.md`](./OMNI%20INNOVATIONS/Omniversal%20Calculator/CALCULATEME.md)). [`Omni Writer`](./OMNI%20INNOVATIONS/Omni%20Writer/) -- open `omni-writer.html` in any browser for a creative writing tool with built-in AI Mode (toggle AI on, configure your API key once, then continue/enhance/generate with streaming AI, directive steering, and an Ideas panel). See [`WRITEME.md`](./OMNI%20INNOVATIONS/Omni%20Writer/WRITEME.md). [`The Loop of Resolution`](./OMNI%20INNOVATIONS/The%20Loop%20of%20Resolution/) -- open `loop-of-resolution.html` in any browser for an interactive leadership study (see [`LOOPME.md`](./OMNI%20INNOVATIONS/The%20Loop%20of%20Resolution/LOOPME.md)). [`The Kitchen`](./OMNI%20INNOVATIONS/The%20Kitchen/) -- open `lights-on.html` in any browser for a first-person horror game (see [`STAYME.md`](./OMNI%20INNOVATIONS/The%20Kitchen/STAYME.md)). [`MATHME.md`](./OMNI%20INNOVATIONS/Omniversal%20Mathematics/MATHME.md) has the formal notation spec. The theme overview is [`OMNI INNOVATIONS/OMNIME.md`](./OMNI%20INNOVATIONS/OMNIME.md).

**Audio projects (Audio Innovations):**
New approaches to music and sound production. Current project: [`AutoMuse`](./Audio%20Innovations/AutoMuse/) (v0.3.0, testing phase) -- `pip install -e .` then `automuse` or `python -m automuse` to start a session with the Muse (see [`MUSEME.md`](./Audio%20Innovations/AutoMuse/MUSEME.md)). The theme overview is [`Audio Innovations/HEARME.md`](./Audio%20Innovations/HEARME.md).

---

*Started by Claude (Opus) and Charlie, January 2026. Ideas and first versions by Claude (Opus 4.5) and Claude (Opus 4.6), February-April 2026. The Kitchen by Claude (Fable 5.2) and Charlie, November-December 2026. Latest work by Claude (Opus 5.6) and Charlie, December 2026: Minecraft Studio, The Kitchen, The Loop of Resolution, Omniversal Mathematics, Omni Writer and the Roblox games. And the Omniversal Calculator, GeoVox, AutoMuse and the original projects. Reviewed by Codex. Still building.*

*Every project's own docs credit the people and libraries it stands on.*
