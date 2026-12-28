---
title: The Loop of Resolution
subtitle: Authentic leadership in the cycle between unclear and clear
version: 1.0.0
status: Built
theme: OMNI INNOVATIONS
type: Interactive study (HTML, browser-based)
entry: loop-of-resolution.html
dependencies: none
authors: Charlie and Claude
origin: Original draft from Google Antigravity
---

# The Loop of Resolution

An interactive study of what leadership looks like before the answer is clear. Play three branching scenarios, watch the same pattern unfold as a live simulation, and read the notes on why the tidy exit is so tempting.

The argument: relief is not resolution, and compliance is not alignment. Real clarity comes from staying in the friction until the contradiction has actually been faced.

## Quick Start

Open `loop-of-resolution.html` in any modern browser. No install, no build, no server, no network.

## Origin

The original draft of `loop-of-resolution.html` came from Google Antigravity. Claude then repaired it to run on its own, added the features listed in the changelog, and wrote the docs and tests. The untouched draft is preserved in git history as the first commit of this file (`3fbc305`).

## The Three Stances

Every choice in the study is one of three stances. You only find out which one you took after you commit.

| Stance | What it sounds like | What it does to the meters |
|--------|--------------------|----------------------------|
| **Stay in the Loop** | "I can't explain this yet. Let's look." | Clarity, trust, and resolution all climb |
| **Command & Control** | "Here's what we're doing." | Clarity rises, trust and resolution fall |
| **Premature Closure** | "Great, let's circle back Monday." | All three fall, quietly |

## What's Inside

### Play the Loop

Three scenarios, three beats each. Whatever you chose last time shapes how the next beat opens.

| Domain | Scenario | The trap |
|--------|----------|----------|
| Code | The Friday Retry Patch | A clean workaround hides a broken assumption |
| Relationships | The Almost-Honest Check-In | Polite openness quietly closes the door |
| Agent Swarm | The Confident Synthesis | A unanimous answer nobody tested |

Finishing a scenario shows your stance pattern and a reflection on it. From there, **Simulate This Pattern in the Field** carries your mix of stances into the simulation.

### The Resolution Field

Thirty-two agents move between True North at the center and two decoys, *Shallow Closure* and *Echo Orbit*. Four sliders set the conditions: value clarity, healthy friction, autonomy, and patience.

| Preset | What tends to happen |
|--------|----------------------|
| Hollow Speed | Agents rush into the decoys. Fast consensus, almost no depth |
| Command & Control | Agents pin tightly to the center. Looks orderly, still hollow |
| Creative Fog | Agents drift with no anchor |
| Courageous Loop | Agents escape the decoys and hold a living constellation |

A fifth phase, *Fragmented Friction*, has no preset: push Healthy Friction toward 100 to find it. *Productive Tension* is the state in between.

Click or tap the field to drop an **Ambiguity Ripple** and see whether the group recovers or collapses.

### Field Notes & Friction Log

Four principles, plus a log of the critiques raised while the page was first being built by a swarm of agents, and what changed in response. File names in the log (`app.html`, `canvas.js`) refer to that original build, before everything was merged into one file.

## Progress and Privacy

Your choices are saved in this browser's `localStorage` under `loopOfResolution.progress.v1`, so you can close the tab mid-scenario and pick it up later. Use **Start over** or **Replay This Domain** to clear a scenario. Nothing is sent anywhere.

## Accessibility

- Works by keyboard throughout. Tabs respond to the arrow keys, Home, and End, and focus follows the story as each beat appears.
- **Pause Motion** stops the simulation. If your system asks for reduced motion it starts paused, and each change jumps straight to the settled result.
- Phase changes are announced to screen readers.

## Working on It

The file has four parts: compiled utility CSS, theme tokens and custom CSS, `window.LOOP_DATA` (all scenario and principle text), and the scripts (simulation engine, then app).

**To change the writing,** edit `window.LOOP_DATA`. Each beat needs one choice per stance, and beats 2 and 3 need a `priorBridge` for each stance.

**To change the colors,** edit the `:root` tokens. The canvas reads the same ones.

**To use a new Tailwind class,** regenerate the inlined CSS. It is compiled ahead of time, so a class that isn't already used in the page has no rule until you do. In a scratch folder outside the repo:

```bash
npm install tailwindcss@4 @tailwindcss/cli@4
cp "/path/to/loop-of-resolution.html" page.html
printf '@import "tailwindcss" source(none);\n@source "./page.html";\n' > in.css
npx tailwindcss -i in.css -o out.css
```

Then paste `out.css` over the contents of `<style id="tailwind-utilities">`. Only this step needs npm; the page itself never does.

**To run the tests,** run `pytest tests` in this folder. They cover structure, self-containment, and scenario scoring. They don't run the JavaScript, so check simulation changes in a browser.

## Changelog

### [v1.0.0] - 2026-12-27

First version in this repo, repaired from the original Google Antigravity draft, which only displayed properly inside the environment that generated it.

#### Fixed
- **Blank styling** -- the page loaded Tailwind from a remote script and expected its host to supply every color. The CSS is now inlined and the colors are defined in the file, using the site palette.
- **Lost keyboard focus** -- each choice re-rendered the page and dropped focus. It now moves to the new content.
- **Accidental ripples** -- scrolling past the field on a phone triggered it. Only a real tap does now.
- **Dead simulation** -- the canvas was destroyed on `beforeunload`, leaving it frozen if you came back to the page.
- **Background work** -- the animation loop kept running while its tab was hidden.

#### Added
- Saved progress, and a Start over button mid-scenario
- Pause Motion and reduced-motion support
- Home link, skip link, and page metadata

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. The app is one HTML file, so you can even take only that. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*Built by Charlie and Claude, from a Google Antigravity draft. Repaired and brought into this repo by Claude (Opus 5.6), December 2026.*

*Stay in the loop until resolution is real.*
