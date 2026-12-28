# Generative Music Rooms -- Studio Setup

**Version 1.1.0** -- Every room has its own reverb and chorus, worked out from its shape

Six mood-themed rooms arranged in a hexagonal ring around a central lobby. Each room is built from waveform-shaped walls (sine, sawtooth, square, triangle, noise) and a grid of floor tiles that pulse on the beat. Walk between rooms and the music cross-fades. The composition reacts to player count and activity — more players means more layers, running adds percussion, jumping triggers melodic hits, standing still lets the ambient bed breathe.

The visual rhythm system is fully self-contained and works without any audio assets. To add actual sound, populate `MusicConfig.SoundAssets` with Roblox audio asset IDs from the Creator Store.

## Architecture

```
MusicConfig.luau        (ModuleScript → ReplicatedStorage)
  Room definitions, scales, layer thresholds, room acoustics, visual parameters

SoundscapeEngine.luau   (ModuleScript → ServerStorage)
  Waveform math, room geometry builder, beat clock, scale helpers

MusicServer.luau        (Script → ServerScriptService)
  Beat clock, player room tracking, activity detection, layer activation

MusicClient.luau        (LocalScript → StarterPlayerScripts)
  Sound crossfade, reverb and chorus per room, visual beat pulses, activity reporting, HUD
```

## Setup Steps

1. **Open** a new Roblox Studio baseplate (or empty place)

2. **Delete** the default baseplate part — the experience generates its own geometry

3. **Create the module scripts:**
   - In **ReplicatedStorage**, create a **ModuleScript** named `MusicConfig`
   - Paste the contents of `MusicConfig.luau`
   - In **ServerStorage**, create a **ModuleScript** named `SoundscapeEngine`
   - Paste the contents of `SoundscapeEngine.luau`

4. **Create the server script:**
   - In **ServerScriptService**, create a **Script** named `MusicServer`
   - Paste the contents of `MusicServer.luau`

5. **Create the client script:**
   - In **StarterPlayer → StarterPlayerScripts**, create a **LocalScript** named `MusicClient`
   - Paste the contents of `MusicClient.luau`

6. **Press Play** to test

## What You'll See

- A central **lobby** with a glowing pedestal and directional signs pointing to each room
- **Six rooms** radiating outward, each with distinct wall shapes and color palettes:
  - **Calm** — gentle sine walls, cool blue, slow pulse
  - **Dreamy** — flowing sine walls with open sky, purple with floating particles
  - **Tense** — jagged sawtooth walls, deep red, fast aggressive pulse
  - **Uplifting** — triangle wave walls with open sky, bright green, energetic
  - **Dark** — blocky square walls, near-black with purple glow, heavy pulse
  - **Chaos** — noise-driven walls with open sky, orange, rapid everything
- **Floor tiles** pulse in ripple patterns on each beat
- **Neon walls** flash to the room's pulse color on every beat
- **Particle emitters** burst on downbeats
- The **HUD** shows current room name, BPM/scale, active layers, player count, and your activity

## How Layers Work

Each room has five sound layers: **bass**, **pad**, **melody**, **arp**, and **percussion**. Layers activate based on:

| Condition | Effect |
|-----------|--------|
| Player count meets threshold | Layer activates (thresholds vary per room) |
| Any player running | Percussion activates regardless of count |
| Any player jumping | Melody activates regardless of count |
| Any player standing still 3+ seconds | Pad activates regardless of count |

The layer panel (bottom-left HUD) shows green dots for active layers in real time.

## How Rooms Sound

Every sound in a room goes through a chorus and a reverb, and both come from the room itself:

| The room | What you hear |
|---|---|
| Bigger | The echo lasts longer |
| Open sky | A short, quiet echo: most of the sound flies away |
| Soft walls (sine, noise) | The echo is a cloud |
| Blocky walls (square) | You can hear single echoes |
| More waves in the wall | The chorus wobbles faster |

So Dark rings for three seconds, and Dreamy, with no ceiling, for about one. You'll hear it once a room has sounds:

## Adding Audio

The experience is designed to work as a visual installation by default. To add actual music:

1. **Find loops** on the [Creator Store](https://create.roblox.com/store) (search for "ambient loop", "bass loop", "percussion loop", etc.)
2. **Copy the asset ID** for each sound (format: `rbxassetid://123456789`)
3. **Edit `MusicConfig.luau`** — find the `SoundAssets` table and fill in IDs:
   ```lua
   calm = {
       bass       = "rbxassetid://YOUR_BASS_ID",
       pad        = "rbxassetid://YOUR_PAD_ID",
       melody     = "rbxassetid://YOUR_MELODY_ID",
       arp        = "rbxassetid://YOUR_ARP_ID",
       percussion = "rbxassetid://YOUR_PERCUSSION_ID",
   },
   ```
4. Each room can have completely different sounds — the system handles crossfade and layer mixing automatically

## Controls

| Key | Action |
|-----|--------|
| Walk between rooms | Crossfade to new room's audio + visuals |
| Run (hold Shift) | Activates percussion layer |
| Jump (Space) | Triggers melodic layer |
| Stand still 3+ seconds | Boosts ambient pad layer |
| H | Toggle HUD |

## Configuration

All tuning is in `MusicConfig.luau`:

- **Room layout**: `LobbyRadius`, `RoomSize`, `HallwayWidth`
- **Scales**: 10 musical scales (pentatonic, major, minor, dorian, phrygian, lydian, mixolydian, blues, japanese, arabic)
- **Per-room**: wall style, BPM, root note, layer thresholds, colors, particle rates
- **Acoustics**: `WallAcoustics`, `OpenSkyDecay`, `ChorusMix`
- **Activity**: speed thresholds for running/still detection, jump cooldown
- **Visual**: wave resolution, amplitude, floor tile size, pulse duration, crossfade time

## What Needs a Person

Nobody has played this in Roblox Studio yet. [How the seven games were checked instead](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Roblox%20Innovations/FUNME.md#for-later-what-needs-a-person-and-roblox-studio) is in the theme overview. To try here:

- [ ] Do the walls look like their waves, and do the floors pulse on the beat?
- [ ] Pick real sounds from the Creator Store (the game comes without any). Do they fade when you walk from room to room?
- [ ] With the same sound in two rooms: does Dark echo longer than Dreamy, and is the chorus nice or seasick?
- [ ] Do more players, running, jumping and standing still really change the music?
- [ ] Does everybody see the beat at the same moment?

## Notes

- No plugins, no external APIs, no HTTP calls — runs on stock Roblox Studio
- The waveform geometry is deterministic: same config always produces the same walls
- Beat clock syncs from server epoch, so all players see the same visual pulses
- Floor tile ripples use a modular pattern `(gridX + gridZ) % beatsPerMeasure` for satisfying wave propagation
- Rooms are spaced 80 studs from center in a hexagonal ring — plenty of room to walk between them
- The Chaos room has all layer thresholds at 1, so even a solo player gets the full experience there

## Version History

- **1.1.0** -- Every room has its own reverb and chorus, worked out from its shape
- **1.0.3** -- Per-room BPM (beat events now fire at each room's configured tempo), `sound.Playing` fixed to `sound.IsPlaying`, `tick()` replaced with `os.clock()`
- **1.0.2** -- Deprecated API fix: Velocity replaced with AssemblyLinearVelocity for activity detection
- **1.0.1** -- API audit: font enums updated to BuilderSans/BuilderSansBold, service access normalized to GetService
- **1.0.0** -- First version

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. Its four scripts only need each other. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*Reimagined from `generative-music.html` — from solo Web Audio synthesis to shared spatial soundscape.*

*First built with Claude, February 2026. Checked against Roblox's documentation and finished by Claude (Opus 5.6) and Charlie, December 2026.*

*The code follows [Roblox's own documentation](https://create.roblox.com/docs). Not made or endorsed by Roblox.*
