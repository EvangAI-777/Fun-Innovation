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

Open `lights-on.html` in any modern browser with WebGL and press **STAY**. Sound helps. No install, no build, no server, no network. Both levels load three.js from the `vendor/` folder beside them. Take one HTML file out alone, and it gets the same three.js from the web instead.

## The Levels

| Level | File | What happens |
|-------|------|--------------|
| **Lights On** (second build) | `lights-on.html` | Walk down the stairs, clock in, work a 2.5 minute shift, and be there when the lights go off. You are not always alone. Start here |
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
| Film on a speed rack | Dents under your hand and springs back. Where it hangs loose, it presses flat |
| Temperature log by the freezer | Writes a line, once you are clocked in |
| Chain on the freezer door | Rattles |
| A knife on the magnetic strip | Comes off and falls. Mind your feet |
| A knife on the floor | You bend down and pick it up. Touch the strip to hang it back |
| Door at the top of the stairs | Ends the shift, once you have clocked out |

## The Shift

Three things to do, in any order:

- **Write down the freezer temperature**
- **Press the loose film down** on three racks
- **Hang the knife back up**

The lights go off after 2.5 minutes whether you are finished or not. The clock won't let you out until the list is done, so whatever is left, you do in the dark.

Twice during the shift, the tall boss comes down the stairs. He says one thing and leaves. The second time he is carrying long knives, pointed outward, and the points are real. Go around him.

## How It Works

**No hitbox.** Nothing is triggered by a radius around the player. In Lights On each foot is planted on the real floor mesh, the body stops against the real surfaces, and a hand only affects what it actually reaches. Night Corridor is the earlier build, with simpler movement limits and no visible body.

**Walking.** Sidestepping is its own step: one foot goes out and the other closes up beside it. On the stairs, each step is one tread.

**One body for everyone.** The tall boss walks on the player's own code: the same feet, stairs, knees and arms, scaled up. `be(person)` switches whose body the rules are moving.

**Sculpting.** Hands, shoes, his face and his shirt are distance functions, turned into a mesh when the page opens.

**Voices.** He speaks as a buzz through three moving resonances, so you hear the shape of the words. The words are on screen.

**Saving.** Lights On keeps your shift in this browser's `localStorage` under `theKitchen.lightsOn.v1`, so you can close the tab and come back to the same spot. **START OVER** on the title screen clears it, and so does walking out. Each place you play keeps its own save, so a shift started in the Claude artifact won't show up on the website. Nothing is sent anywhere.

**Everything is drawn by code.** There are no image, model or sound files. Textures are painted onto canvases when the page opens, and sound is synthesized.

**Slow devices.** Lights On lowers its own resolution if it cannot keep up.

## Known Gaps

- Only one other person, and he only does one thing.
- His face doesn't move when he talks.
- Spinning without stopping while you walk can make you dip low for a moment.
- This version has only been tested with emulated phone touches. The last one played on a real phone was the December 17 build.

## Working on It

`GAME-CONCEPT.md` holds the design: modes, characters, bosses, levels, and what to build next.

Each level is one HTML file. Both expose `window.__dbg` in the browser console. In Lights On, `__dbg.sim(seconds)` fast-forwards the game and `__dbg.lightsOff()` ends the shift early, and `__dbg.bossEnter()` sends him down.

`vendor/three.min.js` is the unmodified three.js r160 build, under the MIT license in `vendor/three-LICENSE.txt`. It is the last release line with a plain-script build, which is what lets the levels open straight from disk. It logs a deprecation warning in the console; that is expected.

**To run the tests,** run `pytest tests` in this folder. They check structure, self-containment and the shift's logic as text. They don't run the 3D scene, so play a level after changing it.

## Changelog

### [v0.3.0] - 2026-12-27

All in Lights On.

- **Fixed** -- the leg no longer cuts through the apron on the stairs. The whole leg pushes the cloth now, not just the thigh.
- **Fixed** -- legs that looked stretched. The bones were never stretching; planted shoes were sliding and feet were crossing.
- **Fixed** -- feet no longer cross on a hard turn. The hips wait for the feet.
- **Added** -- a real sidestep.
- **Added** -- three things to do during the shift, and a clock that won't let you out until they are done.
- **Added** -- the tall boss, the first other person in the building.
- **Added** -- picking knives up off the floor.
- **Changed** -- hands and shoes are sculpted instead of built from boxes, and the door at the top of the stairs opens.
- **Added** -- the shift is saved, with START OVER.
- **Fixed** -- saving and START OVER work inside a Claude artifact too. The newest save always wins, so a shift you let go of can't come back.

### [v0.2.0] - 2026-12-27

First version in this repo, ported from Charlie's Claude artifacts. The untouched originals are preserved in git history as the first commit of each HTML file.

- **Changed** -- three.js is bundled instead of loaded from a CDN, so both levels work offline.

### Before the repo

- **2026-12-17** -- Lights On built, and played start to finish by Charlie on his phone.
- **2026-11-26** -- Night Corridor built.

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. The 3D library comes along in `vendor/`, so it doesn't even need the internet. Each level also works alone, as one file, and then it does. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. three.js has its own MIT license in `vendor/`. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*Built by Charlie and Claude (Fable 5.2), November-December 2026. Brought into this repo and taken to v0.3.0 by Claude (Opus 5.6) and Charlie, December 2026.*

*Look down.*

*The 3D is drawn with [three.js](https://threejs.org), under the MIT license. Its license is in [`vendor/three-LICENSE.txt`](./vendor/three-LICENSE.txt).*
