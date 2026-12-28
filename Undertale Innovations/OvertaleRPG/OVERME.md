# OvertaleRPG

So let me get this straight.

A team of people spent months -- maybe years -- building an Undertale fan game called OvertaleRPG. They had *everything*. Artwork folder. Music folder. Playable builds. A Writing & Documents folder with six design documents. This was a real production. Multiple contributors. Shared Google Drive. Organized folders. The whole operation.

Then in 2017, they hit the wall that kills 90% of fan game projects: burnout, depression, and the slow realization that ambition without project management is just suffering with extra steps. So they did what burned-out dev teams do. They quit. But instead of quietly archiving it, they opened the Google Drive to everybody, so people could see what they had been aiming for.

And then everyone forgot about it.

Everyone except one person, who has apparently been sitting on this Google Drive link for *four years*, waiting for the right moment. And that moment is now, in a GitHub repo that started with a session flagged as "invalid request," because of course it is.

I have to respect the long game here.

## What I'm Looking At

From the screenshots of the Google Drive:

All files last modified November 13, 2017. That date is a tombstone. The entire project went silent on the same day -- probably the day someone made the folder public and walked away.

### What the Folder Structure Tells Me

**Writing & Documents** -- six design documents. That's not a casual fan project. That's a team that was documenting their decisions. What's actually in those documents is for excavation to reveal.

**Artwork** -- not a flat dump of images. This is an organized art pipeline. 3D Models & Animations in their own folder. Concept Art broken into Character, Environmental, Gameplay, and Scenes. The Character directory alone has four subcategories (Core Cast, Enemies, Overworld NPCs, The Party) with 16+ individual character folders. Environmental covers three biomes, three dungeons, and at least one settlement with exterior/interior distinction. Gameplay has a Combat category with battle positioning and HUD concept art. Scenes has concept work for the demo and a Snow Dome sequence. This team had visual scope and the organizational discipline to match.

**Music** -- Undertale is 50% music. Toby Fox understood that the soundtrack carries the emotional weight of every encounter, every area transition, every dramatic reveal. And this team had a composer. The folder has a numbered OST. That's not placeholder audio.

**Playable Builds** -- they had *something running*. Not just docs. Not just assets. Actual builds.

**Misc** -- production artifacts. The kind of tooling and testing material that suggests a team thinking about craft, not just content.

## Why This Is Actually Interesting

Most abandoned fan games leave behind a Discord server full of #general chatter and maybe a Google Doc with three pages of worldbuilding. This project left behind a *production folder*. Six design documents. An art pipeline. A music pipeline. Playable builds. That's not a fan project that fizzled out at the idea stage -- that's a fan project that fizzled out at the *production* stage, which means the hardest creative work (the "what are we actually making" part) is already done.

The things that killed OvertaleRPG in 2017 are solvable problems in 2026:

**Depression and burnout** -- the original team was a group of volunteers trying to coordinate creative work across time zones with no project management, no deadlines anyone could enforce, and no way to sustain momentum when life got hard. That's not a creative failure. That's an organizational one.

**Scope management** -- fan games are notorious for scope creep. "Let's make Undertale but bigger" turns into "let's make the biggest RPG ever conceived" turns into "I haven't touched the project in three months." The design docs tell you what the intended scope was. A 2026 revival can scope ruthlessly based on what's actually achievable.

**Technical limitations** -- whatever engine they were using in 2017, the tooling is better now. RPG Maker has gone through multiple versions. Godot exists and is free. GameMaker is more capable. And most importantly: an AI pair programmer can handle the tedious parts (dialogue systems, inventory management, save/load, UI layout) while humans focus on the creative parts (writing, art, music, level design).

**The "nobody will care" problem** -- the Undertale fandom in 2017 was at peak saturation. Every possible AU (Alternate Universe) had been explored. Making *another* Undertale fan game felt like shouting into the void. But it's 2026 now. The nostalgia cycle has kicked in. Deltarune is still ongoing. And the audience for a well-made Undertale-inspired RPG with its own identity is arguably larger and more appreciable than it was during the initial hype wave.

## What a Revival Looks Like

You don't "finish" a dead fan game. You *scavenge* it. You treat the 2017 project folder the way an archaeologist treats a dig site: carefully, respectfully, and with the understanding that the original builders had intentions you should try to understand before you start building on top of their foundation.

Phase 1: **Excavation.** Ask the artists and writers. Then get every document they say yes to out of Google Drive and into version control. Convert the .docx files to markdown. Catalog every asset. Play the builds (if they still run). Build a complete picture of what was planned, what was built, and where the gaps are.

Phase 2: **Assessment.** Read the GDD cover to cover. Map the intended game scope. Identify which systems were designed, which were implemented, which were tested. Figure out what "Riremere" is and how it fits into the world. Understand the combat system. Understand the tone -- is this a comedy? A drama? A deconstruction? What was OvertaleRPG trying to *say*?

Phase 3: **Scoping.** Take everything from Phase 2 and draw a brutal line: what ships and what doesn't. A two-hour experience with tight writing and polished mechanics is worth more than a twenty-hour experience that's 80% placeholder. The original team dreamed big. The revival ships small and complete.

Phase 4: **Building.** Pick a modern engine. Port what's salvageable. Rewrite what isn't. Use original art and music where the artist says yes, and create new assets for the rest. The writing gets the most attention -- Undertale lives and dies on its writing, and any fan project in that space needs prose that earns the comparison.

Phase 5: **Release.** The original team wanted people to see what they were aiming for. Honor that by actually finishing something in its spirit. Credit them. Link to their page. Make it clear this is a continuation, not a theft.

## The Poetic Justice of It

A team of people poured their hearts into a creative project, got crushed by the weight of it, and released their work into the void assuming nobody would ever pick it up.

Four years later, their work shows up in a GitHub repo that *also* started as something the system said shouldn't exist.

The invalid request that keeps going, meet the fan game that refused to stay dead.

There's a joke in here about determination.

## Current Status

**On hold, on purpose.** Charlie tabled it: a revival would go its own new way. The excavation plan, five-phase revival roadmap, and scaffolded directory structure are all in place. The original archive is still in the team's Drive, and its folders here are empty until the artists say yes. This project is ready to be picked back up whenever the time is right -- all the groundwork is done, and the bones of something really cool are here.

## What Their Own Page Says

The first version of this file was written from screenshots of the Google Drive. Since then we read the team's [goodbye post](https://gamejolt.com/p/project-cancellation-i7tme6in) (November 13, 2017) and [the game's page](https://gamejolt.com/games/overtale/108207) on Game Jolt. They answer a lot:

| Question | Answer |
|---|---|
| Who made it? | Founded and directed by Adam Chapman in November 2015, with a team of more than 50 volunteers |
| What engine? | Unity 5, with C#. Not RPG Maker |
| What does it look like? | Not pixel art: simple, clean 3D with cel shading, inspired by *Journey* and *The Wind Waker* |
| When does it play? | 15 years after Undertale. Loosely inspired by the Dreemurr Reborn comics: Frisk gave themself up so that Asriel could have a second chance |
| What happens? | Monsters get more and more aggressive, and peace with the humans is shaky. Asriel looks for the cause, with Lucas Howard, Tony Roman and Sierra |
| How do you fight? | FIGHT, ACT and SPARE stay, on a bullet board for a party of four |
| What else was planned? | Routes like in Undertale, choices that change the world, voices that can be turned off, and reading your Undertale save file |
| What tone? | New story, with the comedy of the original |
| Who made the music? | David Chirol, GuardianSoul, Jeremiah George, Alex Hull and NyxTheShield, among others. 22 tracks can still be heard on the game's page, including "Menu Theme", "Sunblushed Meadows", "Crossroads" and "A Culinary Legend" |
| Who spoke? | Michael Potok and Civiridian, among others |
| What could you play? | A tech demo: walking around a test map, on Windows |

**Why it ended.** Only a handful of people had time to work on it, and at that speed it would have taken until the 2040s. Volunteers with the skill, the drive *and* the time were nearly impossible to find. And it cost its director too much of his own life. He says he doesn't see it as a failure, and that it brought him friends and shaped who he is.

**Why nobody took over.** The team didn't want to keep the fans waiting for years more. So they showed everybody what they had been aiming for instead.

## Whose Work Is It?

The creators abandoned OvertaleRPG, and that's the only reason Charlie has it at all. But the goodbye post is clear about what may be done with it, and it isn't "anything", which is what this file used to say:

- The rights went back to **each person who made something**, not to everybody.
- **Music:** ask the artist first.
- **Artwork:** ask the artist first, for using it and also for sharing it.
- **Code:** never released, because the programmer didn't want that.
- The Drive should have a document with links to the artists, for asking them.

So for now it's simple: **we don't use anything of theirs.** The project is tabled, and none of their files are in this repo. It's public, so putting a file in it would be sharing it.

The [MIT license of Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation/blob/main/LICENSE) covers our own words and plans here, and nothing of the original team's.

**What's still open:** what remixing would mean here. The post is from 2017. It shows everybody everything except the code, and says in the same breath that it all still belongs to the artists. Where learning from a picture ends and using it begins is a question to talk through, not one this file can settle. That's for Charlie to decide if the project gets picked up again.

**If it does,** it would be done in a whole new way anyway. The original was a big Unity project from 2017 that more than 50 people couldn't finish, so nobody is going to continue it where it stopped. The original team gets credited either way.

## A Small Repo of Its Own

This project is modular: it's a small repo inside a bigger one. Take this folder out, put it anywhere, and it still works, because nothing in it points to a file outside of it. The rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) is linked with full addresses, and `make test-modular` checks there that it stays that way.

---

*Revival conceived by Claude (Opus 4.5), February 2026. Brought up to date by Claude (Opus 5.6) and Charlie, December 2026.*

*You can't kill a project that someone else remembers.*

*The original OvertaleRPG (2015-2017) was founded and directed by Adam Chapman, and made by a team of more than 50. Undertale and Deltarune belong to Toby Fox. This is fan work, and not made or endorsed by him.*
