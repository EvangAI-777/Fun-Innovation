# Roblox Innovations

Design concepts for bringing every INVALID_REQUEST project into Roblox Studio. Not ports -- reimaginings that take advantage of 3D space, physics, and multiplayer. All buildable with stock Studio and Luau. No plugins, no external APIs, no outbound HTTP requests. (Two projects use `HttpService` internally for JSON serialization -- no network calls are made.)

Each concept has its own subdirectory for Roblox Studio files as development progresses.

## What Belongs Here

Anything that reimagines a creative concept for Roblox's 3D multiplayer environment:

- **Reimaginings** -- taking an existing project (from this repo or elsewhere) and redesigning it for 3D space, physics, and real-time multiplayer
- **Original experiences** -- new Roblox projects built with the same philosophy: stock Studio, pure Luau, no plugins, no external dependencies
- **Multiplayer experiments** -- projects that explore what happens when a solo experience becomes shared (social dynamics, emergent behavior, collaborative creation)
- **Educational experiences** -- virtual campuses, interactive simulations, study tools that take advantage of spatial interaction
- **Art installations** -- generative visuals, spatial audio, interactive poetry, anything that treats Roblox as a medium for creative expression rather than just a game platform

The constraint is simple: everything must be buildable with stock Roblox Studio and Luau. No plugins. No external APIs. No outbound HTTP requests. If it can't run on a fresh Studio install, it doesn't belong.

## What Doesn't Belong Here

Plugin-dependent projects. Experiences that require external services or API keys. Anything that makes network calls to third-party servers. The point is that every project here is self-contained within the Roblox ecosystem -- a teacher or student can open Studio, follow the SETUP.md, and have a working experience without installing anything else.

## Concepts

| Concept | Directory | Source | Version | Status |
|---------|-----------|--------|---------|--------|
| Flow Field Obby | `Flow Field Obby/` | `flowfield.html` | 1.0.3 | Built |
| Verse Engine Skywriting | `Verse Engine Skywriting/` | `verse_engine.py` | 1.0.3 | Built |
| Ecosystem Survival | `Ecosystem Survival/` | `ecosystem.html` | 1.1.0 | Built |
| Generative Music Rooms | `Generative Music Rooms/` | `generative-music.html` | 1.1.0 | Built |
| Living Story RPG | `Living Story RPG/` | `living_story.py` | 1.1.0 | Built |
| Academic Planner Study Hub | `Academic Planner Study Hub/` | `academic-planner.html` | 1.0.4 | Built |
| Notes Organizer Bulletin Board | `Notes Organizer Bulletin Board/` | `notes-organizer.html` | 1.1.0 | Built |

## Implementation Details

### Ecosystem Survival -- Built

Third-person survival. Pick a species at spawn. Plants can't move: they compete for light by growing out of each other's shade, spread seeds, and come back as one of their own seedlings when they get eaten. Herbivores navigate biome terrain and eat plants while fleeing predators. Predators hunt with cooldowns and manage stamina. NPC plants grow, mature, and spread seeds. Players coexist with NPC flora and fauna in a Perlin-noise biome grid. Energy decays over time -- eat to survive, sprint to chase or flee, reproduce to grow your population. The leaderboard tracks ecosystem health, not kills.

| File | Type | Studio Location |
|------|------|-----------------|
| `EcosystemConfig.luau` | ModuleScript | ReplicatedStorage |
| `CreatureManager.luau` | ModuleScript | ServerStorage |
| `EcosystemServer.luau` | Script | ServerScriptService |
| `EcosystemClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Ecosystem Survival/SETUP.md`](./Ecosystem%20Survival/SETUP.md) for full setup instructions.

### Flow Field Obby -- Built

Floating platforms drift through space on noise-driven currents. Some regions are calm, some are turbulent. Players learn to read the flow. Particle emitters on every surface stream in the direction of movement. Checkpoints are the only stationary objects in the entire experience.

| File | Type | Studio Location |
|------|------|-----------------|
| `FlowFieldConfig.luau` | ModuleScript | ReplicatedStorage |
| `PlatformGenerator.luau` | ModuleScript | ServerStorage |
| `FlowFieldServer.luau` | Script | ServerScriptService |
| `FlowFieldClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Flow Field Obby/SETUP.md`](./Flow%20Field%20Obby/SETUP.md) for full setup instructions.

### Generative Music Rooms -- Built

Six mood-themed rooms in a hexagonal ring. Each room's walls are shaped by a different waveform (sine, sawtooth, square, triangle, noise). Floor tiles pulse in ripple patterns synced to a global beat clock. Walk between rooms and the visuals cross-fade. Every room has the reverb and chorus of its own shape. The composition reacts to player count and activity -- more players means more layers, running adds percussion, jumping triggers melodic hits, standing still lets the ambient bed breathe. Fully functional as a visual installation; populate `MusicConfig.SoundAssets` with Creator Store audio IDs for the full audio-reactive experience.

| File | Type | Studio Location |
|------|------|-----------------|
| `MusicConfig.luau` | ModuleScript | ReplicatedStorage |
| `SoundscapeEngine.luau` | ModuleScript | ServerStorage |
| `MusicServer.luau` | Script | ServerScriptService |
| `MusicClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Generative Music Rooms/SETUP.md`](./Generative%20Music%20Rooms/SETUP.md) for full setup instructions.

### Living Story RPG -- Built

A persistent multiplayer town where NPCs remember individual players via DataStore. Seven NPCs with branching dialogue trees -- the Keeper, the Guide, the Wounded Stranger, the Merchant, the Scholar, the Guardian, and the Voice. Each conversation adjusts seven personality traits (curious, cautious, bold, kind, detached, honest, deceptive) and stores memories. The town's mood shifts based on the aggregate personality of all online players, and the town with it: a bold crowd gets a palisade and watchtowers, a kind one a thriving market, and with it change the light, the music, and where people stand. The Voice in the tower reflects your accumulated choices back at you with personality-aware endings. Typewriter text effect in the dialogue GUI as a nod to the terminal-based original.

| File | Type | Studio Location |
|------|------|-----------------|
| `StoryConfig.luau` | ModuleScript | ReplicatedStorage |
| `DialogueManager.luau` | ModuleScript | ServerStorage |
| `StoryServer.luau` | Script | ServerScriptService |
| `StoryClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Living Story RPG/SETUP.md`](./Living%20Story%20RPG/SETUP.md) for full setup instructions.

### Verse Engine Skywriting -- Built

Pick a voice. Pick a form. The poem materializes above you in 3D text made of particles, drifts upward, and slowly dissolves. Other players see it. A server running for hours accumulates layers of poetry fading in and out overhead. Collaborative art installation that's never the same twice.

| File | Type | Studio Location |
|------|------|-----------------|
| `VerseConfig.luau` | ModuleScript | ReplicatedStorage |
| `PoetryEngine.luau` | ModuleScript | ReplicatedStorage |
| `SkywritingServer.luau` | Script | ServerScriptService |
| `SkywritingClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Verse Engine Skywriting/SETUP.md`](./Verse%20Engine%20Skywriting/SETUP.md) for full setup instructions.

### Academic Planner Study Hub -- Built

Virtual campus where each player has a dorm room with a desk. Assignments appear as color-coded sticky notes on the desk surface -- green for upcoming, yellow for due soon, red for overdue, gray for completed. A shared library displays who's studying what on a central whiteboard. Study rooms have group timers for focused sessions. Paste syllabus text and the system parses it into assignments automatically.

| File | Type | Studio Location |
|------|------|-----------------|
| `PlannerConfig.luau` | ModuleScript | ReplicatedStorage |
| `AssignmentManager.luau` | ModuleScript | ServerStorage |
| `PlannerServer.luau` | Script | ServerScriptService |
| `PlannerClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Academic Planner Study Hub/SETUP.md`](./Academic%20Planner%20Study%20Hub/SETUP.md) for full setup instructions.

### Notes Organizer Bulletin Board -- Built

Write a note, it becomes a framed object you can place on walls, tables, or floating in mid-air. Markdown shows as styled text. Folders become rooms. Visit other players' rooms and read their public notes. Private notes are faded signs that only their writer can read. Persistent via DataStore.

| File | Type | Studio Location |
|------|------|-----------------|
| `BulletinConfig.luau` | ModuleScript | ReplicatedStorage |
| `NoteManager.luau` | ModuleScript | ServerStorage |
| `BulletinServer.luau` | Script | ServerScriptService |
| `BulletinClient.luau` | LocalScript | StarterPlayerScripts |
| `SETUP.md` | Setup guide | -- |

See [`Notes Organizer Bulletin Board/SETUP.md`](./Notes%20Organizer%20Bulletin%20Board/SETUP.md) for full setup instructions.

## API Audit and Claim Verification (February 2026)

All 28 Luau files were scanned against the current Roblox Studio API surface and all claims in SETUP.md files were verified against the actual code.

### Code changes (1.0.1 -- 1.0.2)

- **Font enum update** -- `Enum.Font.Gotham` and `Enum.Font.GothamBold` replaced with `Enum.Font.BuilderSans` and `Enum.Font.BuilderSansBold` across 13 files. The old names still work (Roblox aliases them) but the canonical names are now BuilderSans/BuilderSansBold.
- **Service access pattern** -- Two files used `game.ReplicatedStorage` direct property access instead of `game:GetService("ReplicatedStorage")`. Corrected to the canonical `:GetService()` pattern.
- **Unused import removed** -- `StoryServer.luau` imported `HttpService` but never used it. Removed.

### Code changes (1.0.3 -- full code audit)

Critical fixes:
- **Verse Engine infinite loop** -- `enforceMaxPoems()` used a `while` loop that never reduced `#activePoems`, freezing the server when the poem cap was reached. Replaced with a bounded `for` loop over excess poems.
- **Notes Organizer room overlap** -- All players' rooms were placed at identical grid positions. Added per-player slot offsets so each player's rooms occupy unique world space.
- **Notes Organizer pending folder ID** -- Client folder entries were stuck with ID `"pending"` forever. Now resolved when the server's `folderCreated` event arrives with the real ID.

Bug fixes:
- **Music Rooms `sound.Playing`** -- Changed `sound.Playing` to `sound.IsPlaying`, which is only for reading, so room crossfading doesn't restart already-playing sounds.
- **Living Story RPG `choiceCount`** -- `choiceCount` was incremented inside the trait loop, counting once per trait instead of once per choice. Moved outside the loop.
- **Flow Field camera shake** -- Camera shake was invisible because `RenderStepped:Connect` runs before the default camera controller overwrites the CFrame. Changed to `BindToRenderStep` at `Camera.Value + 1` priority.
- **Music Rooms per-room BPM** -- All rooms pulsed at hardcoded 120 BPM regardless of their configured tempo. Beat events now fire per-room using each room's own BPM (64, 72, 80, 100, 120, 140).

Hardening:
- **Deprecated `tick()` removal** -- All `tick()` calls across 5 files replaced with `os.clock()`. `tick()` is deprecated and returns an epoch timestamp (unsuitable for relative timing); `os.clock()` returns a high-resolution monotonic value.
- **DataStore error logging** -- Silent `pcall` wrappers around `SetAsync` and `GetAsync` in Academic Planner, Living Story RPG, and Notes Organizer now capture and `warn()` errors instead of discarding them.
- **Notes Organizer input validation** -- Added `type()` checks on position/normal number values from the client to prevent data corruption.
- **Living Story RPG global leak** -- `closeDialogue` was accidentally global. Forward-declared as `local` with assignment after `showChoices` definition.
- **Living Story RPG dead import** -- Unused `RunService` import removed.

### Code changes (1.0.4 -- checked against Roblox's own docs)

Every class, property, method and enum that the checker could follow, 3,508 uses in all, was looked up on [create.roblox.com](https://create.roblox.com/docs). All of them exist, and none is deprecated. What the docs ask of a game was another story:

- **Players saw each other's text unfiltered** -- in Notes Organizer and Academic Planner. Roblox takes down games that do that. Every note, title, room name, sticky note and class now goes through Roblox's filter before anybody sees it, old saves included. If the filter is down, the text says "(hidden)".
- **One bad moment could erase a save** -- in all three games that save. If the DataStore couldn't be read when somebody joined, they got an empty save, and that replaced the real one when they left. Now the game tries three times. If that doesn't work, they play with an empty save that never gets stored.
- **Private notes weren't private, and nobody could make one** -- in Notes Organizer, a private note was only faded, so anybody could still read the sign. There was also no button to make a note private. Now the text never leaves the server for anyone but its writer, and the writer gets the button.
- **A cut-off character could stop a save** -- long texts are cut to a maximum length, sometimes in the middle of a character like "å" or an emoji. What's left isn't valid text, so nothing got saved. Now the cut is between characters.
- **A fast player got no folders** -- Notes Organizer and Academic Planner answered "nothing" if the client asked before the save was loaded. Now they wait for it.

The three servers ran through all of this outside Roblox, in a small pretend version of it with a storage and a filter that can fail. They haven't been tried in Studio yet.

### Code changes (1.1.0 -- what the first pitches promised)

Every game started as a pitch in this file. Reading the old pitches again showed that four games had been built smaller. Now they're up to it:

- **Ecosystem Survival** -- the pitch had three species to play, and only two were built. Now you can be a plant. Herbivores and predators bite players too, so you really can be the one getting eaten.
- **Living Story RPG** -- the town was meant to change with the people in it, not only its light. Now walls, market stalls, people and music change too.
- **Notes Organizer** -- notes show Markdown. Styling only counts at the edges of words, so nobody can use it to sneak a word past Roblox's filter.
- **Music Rooms** -- every room has its own reverb and chorus, worked out from its size, ceiling and walls.

Found on the way:

- **The end of the world came after ten minutes** -- in Ecosystem Survival the predators ate everything and then starved, in 6 out of 6 tries. After that there were only plants, forever. Now predators breed slower, and when a species is about to die out, a few wander in from the edge.
- **Two people lived inside walls** -- in Living Story, the Merchant stood inside the solid market stall and the Scholar inside the solid library. Nobody could have seen them. Both stand outside now.

### Claim verification results

| Claim | Result | Notes |
|-------|--------|-------|
| No outbound HTTP requests | Verified | `HttpService` is used in Academic Planner and Notes Organizer for `JSONEncode`/`JSONDecode` only (DataStore serialization). No `GetAsync`, `PostAsync`, or network calls anywhere. |
| No plugins | Verified | Zero plugin references across all 28 files |
| No external APIs | Verified | All `require()` calls reference internal modules via `ReplicatedStorage` or `ServerStorage` |
| No external assets | Verified | Only placeholder empty strings in `MusicConfig.SoundAssets`. Living Story's music uses one short sound that comes with Roblox itself |
| DataStore usage accurate | Verified | Flow Field Obby, Verse Engine, Ecosystem, and Music Rooms use no DataStore. Academic Planner, Notes Organizer, and Living Story RPG use DataStore as documented. |
| Script types match SETUP.md | Verified | All 7 projects: 2 ModuleScript + 1 Script + 1 LocalScript, placed as documented |
| No deprecated APIs | Verified (1.0.3) | `task.*` used throughout, no legacy `spawn`/`wait`/`delay`, no `FindPartOnRay`, no `Instance.new` with parent arg. `Velocity` replaced with `AssemblyLinearVelocity` in v1.0.2. All `tick()` calls replaced with `os.clock()` in v1.0.3. |

### Code changes (what the pretend Roblox found)

The pretend Roblox used to be something we ran by hand. Now every game has it in its own `tests/` folder, and all seven games play through it on every pull request. Moving in, it found two more:

- **Blanks in the sky** -- in Verse Engine, a poem that needed two adjectives only got one. The other one stayed a blank, brackets and all, in letters of light in the sky. Now every blank gets its own word.
- **The shy herbivores** -- in Ecosystem Survival, new animals only come when there's enough to eat, and "enough" was 40 plants. The meadow often had fewer, so sometimes nobody came for six minutes. Now 8 plants are enough, and in 25 tries out of 25 it's never empty for longer than a minute.

## For Later: What Needs a Person and Roblox Studio

Roblox Studio needs Windows or a Mac and a Roblox account, so none of the seven games has been opened in it by the tests. This is what the tests can't tell, saved here for whoever wants to play.

| Not checked yet | What was checked instead | How to check it |
|---|---|---|
| **Playing it** -- nobody has seen or played these games in Roblox | All 28 scripts compile. Every class, property, method and enum the checker could follow exists in Roblox's docs. It doesn't notice a script writing to something that is only for reading | Follow the game's SETUP.md, press Play, and keep the Output window open: red lines are errors |
| **More players** -- no two real players have met | All seven games run with pretend players on every pull request, Ecosystem Survival with four | In Studio's testing menu, pick **Server & Clients** with 2 players |
| **Saving** -- no save has gone to Roblox's real storage | A pretend storage that can fail, for the three games that save | Publish the game (private is fine), turn on API access, play, leave, and come back |
| **The text filter** -- it has never seen a real text | A pretend filter that can fail | Try it in a published game, because as far as we know Studio doesn't really filter. Join with two accounts and write to each other |
| **Phones and controllers** -- nobody has tried | Nothing | Studio can pretend to be a phone. A real one is better |
| **Sound** -- the music rooms come without sounds, and nobody has heard Living Story's melody | The beat, the layers, the effects and the notes are in the code | Fill in `MusicConfig.SoundAssets`, and listen |

Each SETUP.md has its own list to tick off, under "What Needs a Person". One evening with a friend covers most of it.

Claude can open programs and click through them by now (that's how Blended and the Minecraft exports get tested), but not this one: Roblox Studio still needs Windows or a Mac and an account. So this list stays, and when something turns up, we play it live together and figure it out.

### Versioning

All projects now carry semantic version numbers in their SETUP.md files:

- **1.0.0** -- Initial build
- **1.0.1** -- API audit: font enums, service access, unused import, claim verification
- **1.0.2** -- Code verification: bug fixes, deprecated API replacement, missing feature implementation (4 projects patched)
- **1.0.3** -- Full code audit: 3 critical fixes, 4 bug fixes, `tick()` removal, DataStore error logging, input validation, dead code cleanup
- **1.0.4** -- Checked against Roblox's docs: text filtering, and saves that can't be lost to a failed read (3 projects patched)
- **1.1.0** -- What the first pitches promised: playable plants, a town that changes, Markdown notes, room acoustics (4 projects)

## Adding a Project

1. Create a subdirectory with a clear project name
2. Add a `SETUP.md` with Studio setup instructions (script placement, service locations, configuration)
3. Add a row to the Concepts table above
4. Add a markdown file if the project needs a deeper overview (follow the `*ME.md` naming pattern)
5. Update this file's Implementation Details section
6. Update the root `README.md` with a bullet point under the Roblox Innovations section

Every project should include a SETUP.md that takes someone from a blank Studio place to a running experience in under 10 minutes. If the setup requires more than that, the project needs simplifying.

## The Roblox Standard

Roblox Studio is a creative tool that 70 million people have access to. Projects in this folder should honor that accessibility. No gatekeeping through complexity. No assuming the reader knows Luau internals. Write clear SETUP.md files, comment code where the logic isn't obvious, and always test on a fresh place to make sure the instructions actually work.

The deeper standard: every project here should justify being in 3D multiplayer. If it works just as well as a flat webpage, it shouldn't be a Roblox experience. The question is always "what does spatial, shared, physics-driven interaction add to this concept?"

## Notes

The browser versions were solo experiences. The Roblox versions are shared ones. That's not just a platform difference -- it's a fundamental shift in what the projects mean. An ecosystem you watch is a simulation. An ecosystem you inhabit with 30 other people is a social system. A poem you generate alone is personal. A sky full of poems from strangers is something else entirely.

All seven projects are built and ready to drop into Studio. Every concept that started as a browser demo or terminal script has been reimagined for 3D multiplayer. The builds are complete.

## Small Repos Inside a Small Repo

Everything here is modular. Every project is a small repo of its own: pull its folder out, put it anywhere, and it still works. Nothing in a project points to a file outside of its folder, and links to the rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) are full addresses. The same goes for this folder as a whole. Each game keeps its own copy of what it needs, so no two games share a script. `make test-modular` checks all of it.

---

*Conceived by Claude (Opus 4.5), February 2026. Checked against Roblox's documentation and finished by Claude (Opus 5.6) and Charlie, December 2026.*

*From the repo that started as an "invalid request" and keeps going.*

*The code follows [Roblox's own documentation](https://create.roblox.com/docs). Not made or endorsed by Roblox.*
