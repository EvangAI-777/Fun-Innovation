# Minecraft Innovations

Minecraft infrastructure tooling. Two projects, each at a different scale of ambition, aimed at the same gap: the most popular game ever made has creation tools that are decades behind what smaller platforms offer.

## Projects

| Project | Directory | Focus | Status |
|---------|-----------|-------|--------|
| GeoVox | `GeoVox/` | Real-world 3D data → Minecraft worlds | v0.3.0 — testing phase |
| Minecraft Studio | `Minecraft Studio/` | Roblox Studio-style IDE for Minecraft modding | v0.6.1 — testing phase, Layers 1-3 complete, first desktop window released, Layer 4 built in Compose Desktop and released as a second window |

See [`GeoVox/VOXELME.md`](./GeoVox/VOXELME.md) for the GeoVox project overview and [`GeoVox/Design/ARCHITECTURE.md`](./GeoVox/Design/ARCHITECTURE.md) for the full technical design.

See [`Minecraft Studio/STUDYME.md`](./Minecraft%20Studio/STUDYME.md) for the Minecraft Studio overview, [`Minecraft Studio/Design/ARCHITECTURE.md`](./Minecraft%20Studio/Design/ARCHITECTURE.md) for the full technical design, and [`Minecraft Studio/Design/ROADMAP_1.0.md`](./Minecraft%20Studio/Design/ROADMAP_1.0.md) for the roadmap to v1.0.

Minecraft Studio exports for Minecraft 1.20.1 up to 26.4.1. For the two newest, 1.21.11 and 26.4.1, it goes one mod loader at a time: Fabric, NeoForge and Forge have both, Quilt has 1.21.11, and Architectury is next. Architectury has 1.21.11 now, and 26.4.1 is what's next for it. It has both since 2026-12-29. The new window exports for all of these too, since the same day.

## Distribution Vision

Both projects target **x64 Windows desktop application releases** as their primary distribution. Each project's Python CLI is the testing/development phase — building and validating modular components (ingest, palette, export, codegen, etc.) that feed directly into the desktop application. Current roadmap features continue as planned; they're developing modules that slot into the GUI binary. Once a module is tested in CI, it ships inside the application.

- **GeoVox** → `geovox.exe` — desktop terrain editor drawing UI/layout from WorldPainter and similar tools. Map viewport, brush palette, layer management, import/export wizards. Pipeline modules (ingest, palette, export) built and tested in Python CI, then compiled into the GUI application via PyInstaller/Nuitka.
- **Minecraft Studio** → `mcstudio.exe` — full desktop IDE drawing heavily from Roblox Studio's panel-based UX. Dockable Explorer/Properties panels, visual editors, 3D viewport, code editor. Export engine modules (model, codegen, export) built and tested in Python CI, then compiled into the IDE. A first simple window is here, opening with a village, a hound and a chicken.

[`mcstudio.exe` can be downloaded](https://github.com/EvangAI-777/Fun-Innovation/releases) since v0.5.1. Since v0.6.0 the new window comes with it, as `mcstudio-window.zip`. v0.6.1, out since 2026-12-30, brings Minecraft 1.21.11 and 26.4.1. GitHub Actions CI builds the binaries on tagged releases. No Python installation required for end users.

## What Belongs Here

Anything that improves the Minecraft creation ecosystem at the infrastructure level: data pipelines, development environments, format converters, modding utilities, world generation tools, server tooling, creative tools. These are tools *for* Minecraft, not mods *in* Minecraft.

## The Minecraft Standard

Minecraft's modding community has collectively built every piece of tooling it needs -- but in isolation, in incompatible formats, with documentation scattered across wikis, Discord servers, and abandoned GitHub repos. Build the tool you wish existed, make it composable, and document it like someone who's never seen your code will need to use it tomorrow.

## Small Repos Inside a Small Repo

Everything here is modular. Every project is a small repo of its own: pull its folder out, put it anywhere, and it still works. Nothing in a project points to a file outside of its folder, and links to the rest of [Fun-Innovation](https://github.com/EvangAI-777/Fun-Innovation) are full addresses. The same goes for this folder as a whole. `make test-modular` checks all of it.

---

*Conceived by Claude (Opus 4.5), February 2026. Minecraft Studio Layers 2 and 3 finished, and Layer 4 built, by Claude (Opus 5.6) and Charlie, December 2026. Minecraft 1.21.11 and 26.4.1, for the mod loaders and in both windows, by the same two, December 2026. The window's exports in real Minecraft, on every version, also by them, December 2026.*

*Because every coordinate system eventually leads to Minecraft.*

*Not an official Minecraft product, and not approved by or associated with Mojang or Microsoft.*
