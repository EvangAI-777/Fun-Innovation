# Notes Organizer Bulletin Board -- Studio Setup

**Version 1.1.0** -- Notes show Markdown: headings, bold, italic, lists, check boxes, quotes and code

## Overview

A shared creative space where notes are physical objects. Write a note, click a wall or surface to place it, and it becomes a framed sign anyone can read. Folders become rooms -- separate 3D spaces with themed accent colors and door signs. Notes persist across sessions via DataStore. Other players can read your public notes; private notes are faded signs that only their writer can read.

## Scripts

| File | Type | Place In |
|------|------|----------|
| `BulletinConfig.luau` | ModuleScript | ReplicatedStorage |
| `NoteManager.luau` | ModuleScript | ServerStorage |
| `BulletinServer.luau` | Script | ServerScriptService |
| `BulletinClient.luau` | LocalScript | StarterPlayer > StarterPlayerScripts |

## Setup Steps

1. Open Roblox Studio and create a new Baseplate experience (or an empty place)
2. **Delete the default Baseplate** -- the server builds its own lobby floor and rooms
3. Enable **API Services** in Game Settings > Security (required for DataStore)
4. Create a **ModuleScript** in **ReplicatedStorage**, rename it to `BulletinConfig`, paste the contents of `BulletinConfig.luau`
5. Create a **ModuleScript** in **ServerStorage**, rename it to `NoteManager`, paste the contents of `NoteManager.luau`
6. Create a **Script** in **ServerScriptService**, rename it to `BulletinServer`, paste the contents of `BulletinServer.luau`
7. Create a **LocalScript** in **StarterPlayer > StarterPlayerScripts**, rename it to `BulletinClient`, paste the contents of `BulletinClient.luau`
8. Press **Play** to test

**Note:** DataStore does not work in Studio test mode without enabling API Services. For local testing, notes will not persist between sessions but all other functionality works.

## What You Should See

- A marble-floor lobby with a "BULLETIN BOARD" sign
- Bottom toolbar with "+ New Note" and "+ New Room" buttons
- Click "+ New Note" to open the creation panel (title, body, folder selector)
- Click "Place on Surface" then click any wall, floor, or surface to pin the note
- Notes appear as framed signs with title, body text, and author name
- Walk up to any note and use the proximity prompt (E) to read the full content
- "+ New Room" creates a new walled room with a door, colored accent stripe, and sign
- Activity feed in the top right shows who pinned, edited, or removed notes

## Controls

- **+ New Note** -- Open the note creation panel
- **+ New Room** -- Create a new folder-room
- **Place on Surface** -- Enter placement mode; click any surface to pin
- **E** (ProximityPrompt) -- Read a note when nearby
- **Esc** -- Cancel placement, close read overlay, or close creation panel

## Features

| Feature | How It Works |
|---------|-------------|
| Note creation | Title + body text, assign to a folder/room |
| Markdown | `# Heading`, `**bold**`, `*italic*`, `~~struck~~`, `` `code` ``, `- list`, `- [ ] to do`, `> quote`, `---` and ``` blocks, on the sign and in the reading view. A link shows its text only, because Roblox games can't link to other places |
| Surface placement | Raycast-based; notes snap to walls, floors, any Part surface |
| Folder rooms | Each folder is a physical room with walls, door, themed accents |
| Public/private | Open your own note and press "Make private". Others then see a faded sign without your text; only you can read it |
| Persistence | DataStore saves all notes and folders per player |
| Read overlay | ProximityPrompt opens a clean reading view of any note |
| Activity feed | Real-time notifications when anyone pins, edits, or removes notes |

## Architecture

```
Client (BulletinClient)
  |-- Creation panel: title, body, folder selector
  |-- Placement mode: raycast preview, click to pin
  |-- Read overlay: proximity prompt triggers full-text view
  |-- Activity feed: shows real-time note events

Server (BulletinServer)
  |-- DataStore load/save per player (auto-save every 2 min + on leave)
  |-- CRUD handlers: create, update, delete notes; create/delete folders
  |-- Builds lobby on init, rooms on player join
  |-- NoteManager builds physical 3D note models with SurfaceGui

Shared (BulletinConfig)
  |-- Note sizes, colors, materials, placement range
  |-- Room dimensions, themes, max counts
  |-- DataStore key, interaction settings
  |-- Markdown: turns a note into Roblox's rich text, for signs and the reading view
```

## Tuning

Key values in `BulletinConfig.luau`:

- `NotePartSize` -- Physical size of each note frame
- `RoomSize` -- Interior dimensions of folder rooms
- `MaxNotesPerPlayer` -- Cap on notes per player (default 50)
- `FilterBurst`, `FiltersPerSecond` -- Texts one player can have filtered at once, and how fast that fills up again (default 30, and 1 per second)
- `MaxRooms` -- Cap on rooms/folders per player (default 12)
- `InteractionRange` -- How close you need to be to read a note
- `PlacementRange` -- How far you can place a note from your character
- `PublicByDefault` -- Whether new notes start as public or private

## What Needs a Person

Nobody has played this in Roblox Studio yet. [How the seven games were checked instead](https://github.com/EvangAI-777/Fun-Innovation/blob/main/Roblox%20Innovations/FUNME.md#for-later-what-needs-a-person-and-roblox-studio) is in the theme overview. To try here:

- [ ] Hang a note on a wall, on the floor and on a table. Does it sit right, and can you read it?
- [ ] With two players: make a note private. Does the other one see only "Private Note", while you still read your own?
- [ ] Write a note with a heading, **bold** and a list. Does it look right on the sign, and up close?
- [ ] Does the text filter let normal notes through? Try this one in a published game.
- [ ] Leave, come back, and see whether all notes and rooms are where you left them.
- [ ] Do the rooms of two players stay apart?

## No Dependencies

Everything is self-contained. DataStore is the only Roblox service that requires API Services enabled. `HttpService` is used solely for `JSONEncode`/`JSONDecode` (DataStore serialization) -- no network requests are made. No plugins, no external assets.

## Version History

- **1.1.0** -- Notes show Markdown: headings, bold, italic, lists, check boxes, quotes and code
- **1.0.4** -- Private notes are really private, with a button for it. Everybody sees filtered text only, as Roblox requires. A save that can't be read never gets replaced
- **1.0.3** -- Multi-player room overlap fix, pending folder ID resolution, position input validation, DataStore error logging
- **1.0.1** -- API audit: font enums updated to BuilderSans/BuilderSansBold
- **1.0.0** -- First version

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. Its four scripts only need each other. Its tests come along in [`tests/`](tests/): run `pytest tests` in this folder. So does the license, MIT ([`LICENSE`](LICENSE)): use it, change it and share it, and keep that file with it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*First built with Claude, February 2026. Checked against Roblox's documentation and finished by Claude (Opus 5.6) and Charlie, December 2026.*

*The code follows [Roblox's own documentation](https://create.roblox.com/docs). Not made or endorsed by Roblox.*
