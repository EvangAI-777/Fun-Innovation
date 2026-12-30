## Summary

<!-- What does this do, and why? A sentence or two that makes sense without reading the code. -->

## What's new

<!-- The changes someone would notice, one per line. -->

-

## Findings

<!-- Bugs found along the way, how they were caught, and whether they're fixed. Write "None" if there were none. -->

-

## Testing

<!-- Tick only what was really done. Say what was not checked, too. -->

- [ ] `make test` passes (how many tests?)
- [ ] Tried for real: in the browser, the game, or the command line
- [ ] CI
- [ ] Codex review

### The home page

<!-- For index.html, and for anything it talks about: projects, versions, test counts. Otherwise write "Not touched". -->

- [ ] Opened in a browser: no errors in the console, and every card looks right on a wide and a narrow screen
- [ ] Every link was clicked, and every browser project opens from it
- [ ] Versions and test counts on it match the projects

### The tests that are easy to forget

<!-- `make test` doesn't run these. Keep the ones this PR needs, and take the others out. -->

- [ ] `make test-modular`: a folder still works when it's pulled out, and the Kotlin window's file from Python is up to date
- [ ] Skipped tests: which ones, why, and whether what's missing can be installed (`make install-luau` for the Roblox games)
- [ ] The new tests fail on the old code
- [ ] Minecraft Studio's exports for real: build, generated data, server and game window (`tests/build_exports.py --look`), for every loader and Minecraft version it touches
- [ ] The new window's own exports, when the window or its exporters change: the same checks with `--window` (`StudioCompose --check` makes them)
- [ ] The older versions and the cross-checks: next to the other loaders, and next to the same loader's other versions
- [ ] The data pack and the resource pack in Minecraft without a mod loader (`tests/try_packs.py`), and the resource pack in the game window (`tests/try_window.py`, on a screen of exactly 1280x720)
- [ ] The pictures were looked at by eye, next to the other ones
- [ ] `mcstudio.exe` and the new window: the Windows runs built them and tried them out
- [ ] Browser projects and The Kitchen: played with mouse and keyboard
- [ ] Python programs: started from the command line, with wrong input too
- [ ] Refused sites: none during the runs, or allowed by Charlie and the step run again from the start
- [ ] Every type for every kind of issue: the whole table was checked, not only the case that came up

**Not checked:**

## Checklist

- [ ] The Codex Standard in `CLAUDE.md` was followed, steps 0 to 8, and a step was only skipped on purpose
- [ ] Every claim here was checked against its source: the diff, the output, the record, the actual words. What isn't verified says so (1.4)
- [ ] Workflows, if any changed: `actionlint`, and the YAML parses (2.4, 2.5)
- [ ] A new check was tried against a planted mistake, and run against the whole repository (3.1, 3.4)
- [ ] The docs table in the Codex Standard was gone through row by row, `AGENTS.md` included (4)
- [ ] The whole diff was read, every line. What was removed still stands somewhere, or Charlie said yes (5)
- [ ] The title and description match the final diff (7.1)
- [ ] Docs and test counts match the code (we don't downgrade from docs)
- [ ] No new dependencies, or a reason why
- [ ] No private information
- [ ] Every project still works when its folder is pulled out, and new docs say so
- [ ] This repo works on its own: nothing in here reads, needs or waits for Blended or Possibility
- [ ] Credits are up to date: the Claude model, Charlie, and whose libraries and work it stands on

## Before merging

<!-- Do these again at the very end, on the newest commit. Things change while a PR is open. -->

- [ ] New or changed behavior has tests, and out-of-date tests are updated
- [ ] Every version and test count is current: `python3 tools/versions.py`
- [ ] Test counts match a fresh `make test`, everywhere they are written (CLAUDE.md, README.md, index.html)
- [ ] The docs of every project this touches say what it does now, versions included
- [ ] This title and description cover everything in the PR, also what was added later
- [ ] CI is green and Codex is clean on the newest commit
- [ ] Check audit: every box in this description was gone through again just now, and none is left empty

## Check audit

<!-- The very last step before merging, on the newest commit. Read this description from GitHub again and go through every box in it. -->

- [ ] Every test above was really run on the newest commit, or run again if something changed since, and its result is written next to it
- [ ] Every test this PR needs is in the list, the home page and the ones that are easy to forget included
- [ ] Nothing was skipped, or it says what and why
- [ ] What wasn't tested is said, and Charlie knows
- [ ] Docs, credit lines and Claude's memory say what is true now, and the test files, their comments and counts were looked through for old information
- [ ] Nothing found on the way is only in the chat: every list, test and table is up to date, and what waits on the side branch is written down here or goes into the next PR
- [ ] Codex's findings, if there were any: each one checked in the code and answered, and the fixes and everything held for this repository are on this PR. Every thread has its answer and is resolved
- [ ] This template still lists every kind of test we do; what's new got a line
- [ ] CI is green and Codex is clean on the newest commit
- [ ] Waiting was quiet: one check in the background, no PR watched, and no message that only said it's waiting (0)
- [ ] No box is left empty: `gh api repos/EvangAI-777/Fun-Innovation/pulls/<number> --jq .body | grep -E '^ *- \[ \]'` finds nothing

## After merging

<!-- These can only be done once it's on main, so they're a list and not boxes. Say in the PR how they went. -->

- CI on main is green
- GitHub Pages is through, and the live home page and the changed projects open
- For a release: both files are there, `mcstudio.exe` and `mcstudio-window.zip`
- The PR isn't watched any more, and the branch is restarted from `main`
- What the next session needs is in the doc it belongs to, and in Claude's memory
- The next PR is made ready from what's held on the branch
