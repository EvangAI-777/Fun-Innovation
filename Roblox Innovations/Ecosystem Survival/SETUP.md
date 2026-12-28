# Ecosystem Survival -- Studio Setup

**Version 1.1.0** -- You can be a plant! Animals can bite players now, and the world no longer ends up empty after ten minutes

## Overview

A multiplayer ecosystem simulation where players choose to be plants, herbivores or predators and coexist with NPC flora and fauna. The world is a 600-stud biome grid generated with Perlin noise -- forests, plains, deserts, and wetlands. Plants grow and spread. NPC herbivores eat plants and flee predators. NPC predators hunt herbivores. Players do the same things but with full third-person control -- except plants, which stay where their seed landed, live on light, and compete for it. Energy decays over time. Eat to survive. Sprint to chase or flee. Reproduce when you have enough energy. The leaderboard tracks ecosystem health, not kills.

## Scripts

| File | Type | Place In |
|------|------|----------|
| `EcosystemConfig.luau` | ModuleScript | ReplicatedStorage |
| `CreatureManager.luau` | ModuleScript | ServerStorage |
| `EcosystemServer.luau` | Script | ServerScriptService |
| `EcosystemClient.luau` | LocalScript | StarterPlayer > StarterPlayerScripts |

## Setup Steps

1. Open Roblox Studio and create a new Baseplate experience (or an empty place)
2. **Delete the default Baseplate** -- the server generates the entire terrain
3. Create a **ModuleScript** in **ReplicatedStorage**, rename it to `EcosystemConfig`, paste the contents of `EcosystemConfig.luau`
4. Create a **ModuleScript** in **ServerStorage**, rename it to `CreatureManager`, paste the contents of `CreatureManager.luau`
5. Create a **Script** in **ServerScriptService**, rename it to `EcosystemServer`, paste the contents of `EcosystemServer.luau`
6. Create a **LocalScript** in **StarterPlayer > StarterPlayerScripts**, rename it to `EcosystemClient`, paste the contents of `EcosystemClient.luau`
7. Press **Play** to test

## What You Should See

- A species selection screen with Plant, Herbivore and Predator cards showing stats
- After choosing, a biome-tiled terrain stretching 600 studs with forests, plains, deserts, and wetlands
- Your character colored to match your species (blue for herbivore, red for predator). As a plant you're a stem with leaves and a glowing flower instead
- Glowing green plant NPCs scattered across the terrain
- Blue NPC herbivores wandering, seeking plants, fleeing predators
- Red NPC predators stalking and hunting herbivores
- Bottom energy bar showing your current energy level
- Action toolbar: Eat, Sprint, Reproduce (for a plant: Grow and Seeds, and how much light you get)
- Top-left population HUD with ecosystem health score
- Top-right event log showing ecosystem events in real time

## Controls

- **WASD** -- Move your character (plants have roots)
- **E** -- Eat (herbivores eat nearest plant, predators eat nearest herbivore). As a plant: grow one height
- **Shift** (hold) -- Sprint (faster movement, extra energy drain)
- **R** -- Reproduce (costs energy, spawns an NPC of your species nearby). As a plant: spread two seeds
- **H** -- Toggle the population HUD
- Click toolbar buttons as alternatives to keyboard shortcuts

## Features

| Feature | How It Works |
|---------|-------------|
| Species selection | Choose plant, herbivore or predator at spawn with stat previews |
| Being a plant | You can't move. Light is your food: most in the desert, least in the forest |
| Competing for light | Every taller plant nearby takes some of your light, other players included. Growing gets you out of the shade, and puts them in yours |
| Seeds | Spend energy to spread them. If you die, you come back as one of your own plants, if one is still standing |
| Getting eaten | Herbivores bite player plants, and predators catch player herbivores, whether NPC or player. It costs energy, and a weak plant gets shorter. Then you have a few seconds of peace |
| Biome terrain | 6x6 grid of noise-assigned biomes (forest, plains, desert, wetland) |
| NPC plants | Grow, mature, reproduce by spreading seeds nearby |
| NPC herbivores | Wander, seek plants when hungry, flee predators in vision range |
| NPC predators | Wander, hunt herbivores in vision range, cooldown after kills |
| Player energy | Decays over time, sprinting drains faster, eat to restore |
| Player death | Energy hits 0, red overlay, respawn after 5 seconds |
| Reproduction | Spend energy to spawn an NPC of your species |
| Ecosystem health | 0-100 score based on population balance and species diversity |
| Emergency seeding | Plants auto-seed if population drops below threshold |
| Wanderers | When herbivores or predators are about to die out, a few come in from the edge of the world |
| Event log | Real-time notifications for extinctions, kills, spawns |

## Architecture

```
Client (EcosystemClient)
  |-- Species selection: three cards with stats, click to choose
  |-- Energy bar: color-coded fill (green/yellow/red), cooldown indicator
  |-- Action buttons: Eat [E], Sprint [Shift], Reproduce [R]
  |-- Population HUD: plant/herbivore/predator counts + health score
  |-- Event log: fading notification feed
  |-- Death overlay: red screen with respawn countdown

Server (EcosystemServer)
  |-- Heartbeat simulation loop for NPC AI (every 0.5s)
  |-- Plant growth tick (every 2s): aging, maturity, reproduction
  |-- Population check (every 10s): broadcast counts + health
  |-- Player energy decay per frame, sprint drain, death + respawn
  |-- Eat/reproduce handlers with range checks and cooldowns
  |-- Character coloring on species selection and respawn
  |-- Emergency plant seeding when population collapses, and animals wandering in
  |-- Player plants: light every 0.5s, growing, seeds, bites, coming back from a seed

CreatureManager
  |-- Terrain generation: Perlin noise biome assignment per tile
  |-- Plant models: green parts with neon glow tops; player plants with leaves for every height
  |-- Light: the biome's sunlight, minus what taller plants nearby take
  |-- NPC creature models: body + head + eyes (predators get spikes)
  |-- Herbivore AI: wander / seek food / flee predator priority
  |-- Predator AI: wander / hunt with hunt cooldown
  |-- Ecosystem health calculation and labeling
  |-- World wrapping for NPC movement

Shared (EcosystemConfig)
  |-- Biome definitions: color, material, plant density, speed modifier
  |-- Species stats: speed, energy, vision, eat range, reproduction
  |-- NPC caps and spawn counts
  |-- Simulation tick rates
  |-- Health metric ideals
```

## Tuning

Key values in `EcosystemConfig.luau`:

- `WorldSize` -- Terrain size in studs (default 600)
- `NPC.plantCount` / `herbivoreCount` / `predatorCount` -- Initial NPC populations
- `NPC.maxPlants` / `maxHerbivores` / `maxPredators` -- Population caps
- `NPC.plantGrowthRate` -- Chance per tick a mature plant reproduces (default 0.015)
- `Species.herbivore.baseSpeed` / `predator.baseSpeed` -- Player movement speeds
- `Species.*.energyDecayRate` -- Energy drain per second
- `Species.*.eatGain` -- Energy gained from eating
- `Species.*.reproductionThreshold` -- Minimum energy to reproduce
- `SimTickRate` -- Seconds between NPC AI updates (default 0.5)
- `PlayerPlant` -- Everything about being a plant: light, growing, shade, seeds, bites
- `Wanderers` -- When animals wander in, and how many
- `EmergencyPlantThreshold` -- Plant count that triggers emergency seeding

## What Needs a Person

Nobody has played this in Roblox Studio yet. [How the seven games were checked instead](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Roblox%20Innovations/FUNME.md#for-later-what-needs-a-person-and-roblox-studio) is in the theme overview. To try here:

- [ ] Play a herbivore and a predator for 10 minutes each. Is it too easy, or too hard?
- [ ] Play a plant for 10 minutes. Is standing still fun? Do you look out from the top as you grow?
- [ ] Two plants next to each other: does growing taller really feel like a race?
- [ ] Does the ecosystem feel alive after half an hour? (In a pretend Roblox it does, every time the tests run. Before 1.1.0 every animal was gone after ten minutes.)
- [ ] What happens when you run out of energy: red screen, then back after 5 seconds?
- [ ] Can you play it on a phone? The buttons are there, but nobody has pressed them.

## No Dependencies

Everything is self-contained. No Terrain service, no DataStore, no plugins, no HTTP calls, no external assets. Terrain is built from standard Parts with biome colors.

## Version History

- **1.1.0** -- You can be a plant! Animals can bite players now, and the world no longer ends up empty after ten minutes
- **1.0.3** -- No code changes (clean audit). Version bump for consistency.
- **1.0.2** -- Bug fix: deadHerbs iteration used value instead of key, eaten herbivores were never removed
- **1.0.1** -- API audit: font enums updated to BuilderSans/BuilderSansBold
- **1.0.0** -- First version

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. Its four scripts only need each other. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*First built with Claude, February 2026. Checked against Roblox's documentation and finished by Claude (Opus 5.6) and Charlie, December 2026.*

*The code follows [Roblox's own documentation](https://create.roblox.com/docs). Not made or endorsed by Roblox.*
