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

**Not checked:**

## Checklist

- [ ] Docs and test counts match the code (we don't downgrade from docs)
- [ ] No new dependencies, or a reason why
- [ ] No private information
- [ ] Every project still works when its folder is pulled out, and new docs say so
- [ ] Credits are up to date: the Claude model, Charlie, and whose libraries and work it stands on

## Before merging

<!-- Do these again at the very end, on the newest commit. Things change while a PR is open. -->

- [ ] New or changed behavior has tests, and out-of-date tests are updated
- [ ] Test counts match a fresh `make test`, everywhere they are written (CLAUDE.md, README.md, index.html)
- [ ] The docs of every project this touches say what it does now, versions included
- [ ] This title and description cover everything in the PR, also what was added later
- [ ] CI is green and Codex is clean on the newest commit
- [ ] Check audit: every box in this description was gone through again just now, and none is left empty
