# Pick me!

The same small window, built twice. Layer 4 of the [roadmap](../STUDYME.md#roadmap) says "JavaFX or Compose Desktop", and this is how we find out which. Try both, and Charlie picks the one that feels better.

## Try them

GitHub builds both for Windows after every change here.

1. Open the newest green run of [Minecraft Studio desktop](https://github.com/EvangAI-777/Fun-Innovation/actions/workflows/mcstudio-desktop.yml). You have to be signed in to GitHub.
2. Download `mcstudio-desktop-prototypes` at the bottom, and unzip all of it.
3. Double-click `javafx/build/app/StudioJavaFX/StudioJavaFX.exe`, then `compose/build/app/StudioCompose/StudioCompose.exe`.

They need no Java and no installation. They aren't signed, so Windows may ask whether you trust them.

## What to try

Both can do exactly the same things:

- Drag the picture, zoom with the wheel, and press Turn and Fit.
- Click a mob, a structure piece or a particle to see it. Yes, the chicken is in there.
- Search in the Explorer.
- Double-click a property, change it, then undo it. Try a word where a number belongs.
- Grab a panel by its title and drop it somewhere else. The window remembers where it was.
- Switch between light and dark.
- Open and save a mod.

What counts is how it feels: does it scroll nicely, does the text look good, is it nice to drag things around?

## What we measured

| | JavaFX | Compose Desktop |
|---|---|---|
| Size of the app on Windows | 85 MB | 104 MB |
| Drawing the village once, on GitHub's Windows | 39 ms | 14 ms |
| Starting it and clicking through everything there | 15.0 s | 10.9 s |
| Code for this window | about 410 lines | about 465 lines |

GitHub's computers have no real graphics card, and each number is from one run. On your own computer both should be faster.

| | JavaFX | Compose Desktop |
|---|---|---|
| Trees, tables and split panels | Come with it | We made our own, so they look the way we want |
| How it looks | Styled with CSS | Styled in Kotlin |
| Embedding Minecraft later (Layer 7) | Not tried yet | Not tried yet |

## How it's built

- `shared/` has everything that isn't a window: reading and saving a mod, undo, the panels, and drawing blocks. Both windows use it, so whichever one wins, this part stays.
- `javafx/` and `compose/` are the two windows.
- The village and the particles are saved pictures from the Python side, made by `tools/save_pictures.py`. The Studio's own engine moves in after the choice.

With Java 21 and Gradle 8.14: `gradle :javafx:run` or `gradle :compose:run`, `gradle :shared:test` for the tests, and `gradle :javafx:packageApp` for a finished app. Start an app with `--check some_folder` to let it click through itself.
