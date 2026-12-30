# AGENTS.md: Fun-Innovation

For coding agents other than Claude Code, and for Codex code review most of all. Claude Code reads `CLAUDE.md`. Where the two overlap, they say the same.

## What this repository is

A creative monorepo by Charlie (the human, who decides) and Claude (the AI). Projects in Python, Luau (Roblox), Kotlin and HTML/JavaScript, sorted by theme. It's experimental and playful on purpose. No linter, formatter or type checker, and no enterprise patterns.

`CLAUDE.md` has the map of the projects, the commands and all the rules. Each project's main doc (`*ME.md`) says what it does and promises.

## Commands

`make install`, then `make test`. `make install-luau` first, or the Roblox tests get skipped. One suite alone: `make test-geovox`, `test-roblox`, `test-originals`, `test-automuse`, `test-mcstudio`, `test-omniversal`, `test-modular`.

## The Codex Standard

Claude follows the Codex Standard in `CLAUDE.md` for every change, steps 0 to 8, in order: start, code, tests, docs, consistency, commit and push, pull request, merge. A PR that skips one of its steps is a finding, for example a doc that the table under step 4 asks for. Its shared part has the same words in Fun-Innovation, Blended and Possibility (Blended writes Charles for Charlie); changing it in only one is a finding, too. Each repository gets the change in a pull request of its own, so for a short while one can be ahead of the others: the pull request says so, and that isn't a finding. What only Fun-Innovation needs stands right after the shared part.

Each of the three works on its own. Nothing here reads, needs or waits for another repository: no test, workflow, doc or release. The check of the standard compares this repository's copy with a fingerprint, and that's on purpose.

## Review guidelines

Check these first. Most of them come from something that really went wrong here:

1. **Docs aren't downgraded.** When the docs promise something the code doesn't do, the code gets fixed. A roadmap line is a promise that's still open, not a mistake.
2. **Nothing gets written over.** Features, version notes, plans and open questions that disappear from a diff without standing somewhere else are a finding. So is a button or function that a restyle dropped.
3. **Dependencies.** AutoMuse and Minecraft Studio have none, GeoVox only numpy and Pillow. A new one needs a reason.
4. **Every project works alone.** Nothing in a project's folder points outside of it, except full `https://` links. Its tests, license and docs are inside.
5. **Names that Windows allows.** No file or folder name ends with a dot or a space, or contains `< > : " | ? *`.
6. **Minecraft Studio.** A change for one loader (Fabric, NeoForge, Forge, Quilt, Architectury) or Minecraft version is checked against all the others. The Python exporters and the Kotlin window (`desktop/`) make the same files. What often slipped through:
   - Text that goes into Java, JSON, SNBT or TOML: quotes, backslashes, newlines and carriage returns, also in map keys. Numbers beyond 32 bits, very small ones, and `null`.
   - IDs with and without their namespace (`mymod:thing` and `thing`), IDs that clash with files the exporter makes itself, and names Windows reserves (`con`, `nul`, `com1`).
   - The preview has to show what the export does.
   - Undo, New, Open and closing the window never lose unsaved work.
7. **Roblox.** Text from players goes through Roblox's filter before others see it, private text only goes to its writer, and a save that can't be read is never overwritten. The server checks who may do something, and how much of it, before it calls the filter or the storage. Those calls wait, so what was true before them is checked again after them: the player may have left, or changed it again. The 7 games share the same `pretend_roblox.luau`, `pretend_roblox.py` and `test_scripts.py`.
8. **Tests.** New behavior has a test that fails on the old code. No test depends on luck, and none is skipped or weakened to get green.
9. **Counts, versions and credits** match everywhere they're written: `CLAUDE.md`, `README.md`, `index.html` and the project's docs. `tools/versions.py` knows every place of a version or test count, and opens every document to look for more. A new place, or a new project, that isn't in its list is a finding.
10. **Accuracy.** A claim in a doc, comment, commit or PR that the diff or the record contradicts is a finding.
11. **Web pages.** Full or blocked storage, a refused library and a failed import are said, not reported as success. Omniversal Calculator: a fix for one formula has to hold for the whole kind (negative, scientific, already in parentheses).
12. **This repository works alone, too.** A test, workflow or release that reads or waits for another repository of Charlie's is a finding.
13. **Workflows.** Actions run on Node.js 24, and permissions are as small as they can be.
14. **Private things.** No keys, email addresses or other private information, anywhere.
15. **OvertaleRPG** uses nothing of the original creators' work for now, and credits them.

### Not a finding

- A roadmap or plan that isn't built yet, and things marked as not tried in Roblox Studio (`FUNME.md` lists them).
- The playful tone, and jokes about bugs in the stories (`STUDYME.md`).
- Bundled code of others, such as `three.min.js` in The Kitchen.
- Older notes that say what was true then, when the new state stands next to them.

A finding should name the input or the steps that lead to the failure. Judge the change, not who made it.

---

*Written by Claude (Opus 5.6) and Charlie, December 2026, after Blended's `AGENTS.md`. For [Codex](https://openai.com/codex/) by OpenAI, which reviews the pull requests here.*
