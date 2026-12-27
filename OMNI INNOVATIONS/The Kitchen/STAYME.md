---
title: The Kitchen
subtitle: A horror game that takes a working kitchen as its map
version: 0.3.0
status: Playable prototype (two levels)
theme: OMNI INNOVATIONS
type: First-person 3D game (HTML, browser-based)
entry: lights-on.html
dependencies: none to install (three.js r160 is bundled in vendor/)
authors: Charlie and Claude
---

# The Kitchen

The horror is not a monster. It is what everyone in the building sees and nobody names. You are the only one who notices.

## Quick Start

Open `lights-on.html` in any modern browser with WebGL and press **STAY**. Sound helps. No install, no build, no server, no network. Keep the `vendor/` folder beside the HTML files, because both levels load it.

## The Levels

| Level | File | What happens |
|-------|------|--------------|
| **Lights On** (second build) | `lights-on.html` | Walk down the stairs, clock in, work a 2.5 minute shift, and be there when the lights go off. Start here |
| **Night Corridor** (first build) | `night-corridor.html` | The same corridor after closing, on its own. Racks, a chained freezer, and one tube that will not hold |

Lights On ends in the state Night Corridor begins in. It is one place with the lights changed.

## Controls

| | Keyboard and mouse | Touch |
|---|---|---|
| Walk | W A S D or arrow keys | Left thumb |
| Look | Mouse | Right thumb |
| Put your hand on something (Lights On) | Click, or E | Tap it |
| Fall / get up (Night Corridor) | FALL button | FALL button |

In Lights On, look down. You are there.

## What You Can Touch

| Thing | What it does |
|-------|--------------|
| Time clock | Punches you in or out |
| Film on a speed rack | Dents under your hand and springs back |
| Chain on the freezer door | Rattles |
| A knife on the magnetic strip | Comes off and falls. Mind your feet |
| Door at the top of the stairs | Ends the shift, once you have clocked out |

## How It Works

**No hitbox.** Nothing is triggered by a radius around the player. In Lights On each foot is planted on the real floor mesh, the body stops against the real surfaces, and a hand only affects what it actually reaches. Night Corridor is the earlier build, with simpler movement limits and no visible body.

**Walking.** Sidestepping is its own step: one foot goes out and the other closes up beside it. On the stairs, each step is one tread.

**Saving.** Lights On keeps your shift in this browser's `localStorage` under `theKitchen.lightsOn.v1`, so you can close the tab and come back to the same spot. **START OVER** on the title screen clears it, and so does walking out. Nothing is sent anywhere.

**Everything is drawn by code.** There are no image, model or sound files. Textures are painted onto canvases when the page opens, and sound is synthesized.

**Slow devices.** Lights On lowers its own resolution if it cannot keep up.

## Known Gaps

- The shift has nothing to do in it yet except walk and touch things.
- Nobody else is in the building. Yet.
- Hands and shoes are blocky.
- Spinning or changing direction sharply while you walk can still cross the feet, or show a leg through the apron for a moment.

## Working on It

`GAME-CONCEPT.md` holds the design: modes, characters, bosses, levels, and what to build next.

Each level is one HTML file. Both expose `window.__dbg` in the browser console. In Lights On, `__dbg.sim(seconds)` fast-forwards the game and `__dbg.lightsOff()` ends the shift early.

`vendor/three.min.js` is the unmodified three.js r160 build, under the MIT license in `vendor/three-LICENSE.txt`. It is the last release line with a plain-script build, which is what lets the levels open straight from disk. It logs a deprecation warning in the console; that is expected.

**To run the tests,** use `make test-omniversal` from the repo root. They check structure, self-containment and the shift's logic as text. They don't run the 3D scene, so play a level after changing it.

## Changelog

### [v0.3.0] - 2026-12-27

All in Lights On, from the December 17 playtest.

- **Fixed** -- the leg no longer cuts through the apron on the stairs. The whole leg pushes the cloth now, not just the thigh.
- **Fixed** -- legs that looked stretched. The bones were never stretching; planted shoes were sliding and feet were crossing.
- **Added** -- a real sidestep.
- **Added** -- the shift is saved, with START OVER.

### [v0.2.0] - 2026-12-27

First version in this repo, ported from Charlie's Claude artifacts. The untouched originals are preserved in git history as the first commit of each HTML file.

- **Changed** -- three.js is bundled instead of loaded from a CDN, so both levels work offline.

### Before the repo

- **2026-12-17** -- Lights On built, and played start to finish by Charlie on his phone.
- **2026-11-26** -- Night Corridor built.

---

*Built by Charlie and Claude.*

*Look down.*
