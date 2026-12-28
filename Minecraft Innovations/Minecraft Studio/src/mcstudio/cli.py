"""mcstudio CLI -- create, configure, and export Minecraft mod projects."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mcstudio.model.project import ModProject
from mcstudio import __version__
from mcstudio.codegen.compat import PACK_VERSIONS
from mcstudio.model.block import Block, BlockMaterial
from mcstudio.model.item import Item, FoodProperties, CreativeTab
from mcstudio.model.recipe import ShapedRecipe, ShapelessRecipe, SmeltingRecipe
from mcstudio.model.loot import LootTable
from mcstudio.export.base import EXPORTERS, export_project, loader_name
from mcstudio.validate import ERROR, Problem, left_out, validate
from mcstudio.visual.server import ServerFolder


def _load(path: str) -> ModProject:
    try:
        return ModProject.load(path)
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as error:
        reason = f"{error} is missing" if isinstance(error, KeyError) else error
        sys.exit(f"mcstudio: can't read {path}: {reason}")


def cmd_new(args: argparse.Namespace) -> None:
    """Create a new mod project."""
    project = ModProject(
        mod_id=args.mod_id,
        name=args.name or args.mod_id.replace("_", " ").title(),
        description=args.description or "",
        mc_version=args.mc_version,
    )
    path = project.save(args.output or f"{args.mod_id}.json")
    print(f"Created project: {project.name} ({project.mod_id})")
    print(f"Saved to: {path}")


def cmd_add_block(args: argparse.Namespace) -> None:
    """Add a block to an existing project."""
    project = _load(args.project)
    material = BlockMaterial(args.material) if args.material else BlockMaterial.STONE
    block = Block(
        block_id=args.block_id,
        material=material,
        hardness=args.hardness,
        resistance=args.resistance,
        luminance=args.luminance,
        requires_tool=args.requires_tool,
    )
    project.add_block(block)
    # Auto-add self-drop loot table
    lt = LootTable.block_self_drop(block.block_id)
    project.add_loot_table(lt)
    project.save(args.project)
    print(f"Added block: {block.block_id} (material={material.value})")


def cmd_add_item(args: argparse.Namespace) -> None:
    """Add an item to an existing project."""
    project = _load(args.project)
    food = None
    if args.food:
        food = FoodProperties(nutrition=args.nutrition, saturation=args.saturation)
    item = Item(
        item_id=args.item_id,
        max_stack_size=args.stack_size,
        food=food,
    )
    project.add_item(item)
    project.save(args.project)
    print(f"Added item: {item.item_id}")


def _count(problems: list[Problem]) -> str:
    errors = sum(p.severity == ERROR for p in problems)
    amounts = ((errors, "error"), (len(problems) - errors, "warning"))
    return " and ".join(f"{n} {word}{'' if n == 1 else 's'}" for n, word in amounts if n)


def cmd_validate(args: argparse.Namespace) -> None:
    """Look for mistakes in a project. Exits with 1 when there are errors."""
    project = _load(args.project)
    problems = validate(project)
    for problem in problems:
        print(problem)
    print(f"\n{project.name}: {_count(problems)}" if problems else f"{project.name}: no problems found")
    if any(p.severity == ERROR for p in problems):
        sys.exit(1)


def cmd_export(args: argparse.Namespace) -> None:
    """Export a project to a modloader-specific Gradle project."""
    project = _load(args.project)
    try:
        loader = loader_name(args.loader)
    except ValueError as error:
        sys.exit(f"mcstudio: {error}")
    problems = validate(project)
    for problem in problems + left_out(project, loader):
        print(problem, file=sys.stderr)
    if any(p.severity == ERROR for p in problems) and not args.force:
        sys.exit(f"mcstudio: {project.name} has {_count(problems)}. Fix the errors, or export anyway with --force")
    output_dir = Path(args.output or ".")
    try:
        path = export_project(project, loader, output_dir)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        sys.exit(f"mcstudio: {error}")
    print(f"Exported {project.name} for {loader}: {path}")


def cmd_window(args: argparse.Namespace) -> None:
    """Open the desktop app."""
    try:
        from mcstudio.app.window import StudioWindow, check_window
    except ImportError as error:
        sys.exit(f"mcstudio: this Python has no windows ({error}). On Linux, install python3-tk")
    if args.check:
        folder = Path(args.check)
        folder.mkdir(parents=True, exist_ok=True)
        wrong = check_window(folder)
        report = "\n".join(wrong) if wrong else "WINDOW CHECK PASSED"
        (folder / "report.txt").write_text(report + "\n", encoding="utf-8")
        print(report)
        sys.exit(1 if wrong else 0)
    if args.project:
        _load(args.project)  # says what is wrong with it, if anything
    StudioWindow(args.project).run()


def cmd_server(args: argparse.Namespace) -> None:
    """Show or change the settings of the Studio's mods on a server."""
    try:
        server = ServerFolder(args.folder)
        if not args.mod_id:
            for mod_id, name in server.mods().items():
                print(f"{mod_id}: {name}")
            if not server.mods():
                sys.exit("mcstudio: there are no mods with settings from the Studio in there")
            return
        settings = server.settings(args.mod_id)
        for text in settings.ignored:
            print(f"The mod ignores this one: {text}", file=sys.stderr)
        for place in args.reset:
            settings.reset(*(() if place == "all" else place.rpartition(".")[::2]))
        for change in args.set:
            place, found, value = change.partition("=")
            section, dot, key = place.rpartition(".")
            if not (found and dot):
                raise ValueError(f"A change looks like section.key=value, got {change!r}")
            settings.set(section, key, value)
        if not (args.set or args.reset):
            for s in settings.all():
                notes = ", ".join(filter(None, (s.limits, s.changed and f"comes with {s.default}", s.comment.replace("\n", " "))))
                print(f"{s.section}.{s.key} = {s.value}" + (f"   ({notes})" if notes else ""))
            return
        changes = settings.changes()
        path = settings.save_to(args.to) if args.to else settings.save()
    except (OSError, ValueError) as error:
        sys.exit(f"mcstudio: {error}")
    print("\n".join(changes) or "Nothing is different.")
    print(f"Saved {path}. On a server that runs, /reload or a restart makes it count")


def cmd_info(args: argparse.Namespace) -> None:
    """Show project information."""
    project = _load(args.project)
    print(f"Project: {project.name}")
    print(f"Mod ID:  {project.mod_id}")
    print(f"Version: {project.version}")
    print(f"MC:      {project.mc_version}")
    print(f"Blocks:  {len(project.blocks)}")
    print(f"Items:   {len(project.items)}")
    print(f"Recipes: {len(project.recipes)}")
    print(f"Loot:    {len(project.loot_tables)}")
    if project.blocks:
        print("\nBlocks:")
        for b in project.blocks:
            print(f"  {b.block_id} ({b.material.value}, hardness={b.hardness})")
    if project.items:
        print("\nItems:")
        for i in project.items:
            extra = " [food]" if i.is_food else ""
            print(f"  {i.item_id} (stack={i.max_stack_size}{extra})")


def cmd_loaders(args: argparse.Namespace) -> None:
    """List available export loaders and the Minecraft versions they support."""
    print("Available loaders:")
    for name in sorted(EXPORTERS):
        versions = getattr(EXPORTERS[name], "versions", None)
        print(f"  {name:12s}  {', '.join(versions) if versions else PACK_VERSIONS}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="mcstudio",
        description="Minecraft Studio -- mod data model and export engine",
    )
    sub = parser.add_subparsers(dest="command")

    parser.add_argument("--version", action="version", version=f"mcstudio {__version__}")

    # new
    p_new = sub.add_parser("new", help="Create a new mod project")
    p_new.add_argument("mod_id", help="Mod ID (lowercase, e.g. cool_mod)")
    p_new.add_argument("--name", help="Display name")
    p_new.add_argument("--description", help="Mod description")
    p_new.add_argument("--mc-version", default="1.21.4", help="Minecraft version")
    p_new.add_argument("--output", "-o", help="Output file path")

    # add-block
    p_block = sub.add_parser("add-block", help="Add a block to a project")
    p_block.add_argument("project", help="Project JSON file")
    p_block.add_argument("block_id", help="Block ID (e.g. custom_ore)")
    p_block.add_argument("--material", default="stone", help="Block material")
    p_block.add_argument("--hardness", type=float, default=1.5)
    p_block.add_argument("--resistance", type=float, default=6.0)
    p_block.add_argument("--luminance", type=int, default=0)
    p_block.add_argument("--requires-tool", action="store_true")

    # add-item
    p_item = sub.add_parser("add-item", help="Add an item to a project")
    p_item.add_argument("project", help="Project JSON file")
    p_item.add_argument("item_id", help="Item ID (e.g. magic_dust)")
    p_item.add_argument("--stack-size", type=int, default=64)
    p_item.add_argument("--food", action="store_true", help="Mark as food item")
    p_item.add_argument("--nutrition", type=int, default=4)
    p_item.add_argument("--saturation", type=float, default=0.3)

    # export
    p_export = sub.add_parser("export", help="Export project to a modloader")
    p_export.add_argument("project", help="Project JSON file")
    p_export.add_argument("loader", help=f"Target loader ({', '.join(sorted(EXPORTERS))})")
    p_export.add_argument("--output", "-o", help="Output directory")
    p_export.add_argument("--force", action="store_true", help="Export even if the project has errors")

    # validate
    p_validate = sub.add_parser("validate", help="Check a project for mistakes")
    p_validate.add_argument("project", help="Project JSON file")

    # info
    p_info = sub.add_parser("info", help="Show project information")
    p_info.add_argument("project", help="Project JSON file")

    # server
    p_server = sub.add_parser("server", help="Change the settings of mods on a server, without code")
    p_server.add_argument("folder", help="The server's folder, the one with mods and config in it")
    p_server.add_argument("mod_id", nargs="?", help="The mod. Leave it out to see which ones there are")
    p_server.add_argument("--set", action="append", default=[], metavar="SECTION.KEY=VALUE", help="Change a setting (as many times as you like)")
    p_server.add_argument("--reset", action="append", default=[], metavar="SECTION.KEY", help="Back to what the mod comes with. 'all' resets everything")
    p_server.add_argument("--to", metavar="FOLDER", help="Save to this server instead, for example after a try on a test server")

    # window
    p_window = sub.add_parser("window", help="Open the desktop app")
    p_window.add_argument("project", nargs="?", help="Project JSON file (default: the test mod)")
    p_window.add_argument("--check", metavar="FOLDER", help="Try out the whole window, write a report to FOLDER, and close it again")

    # loaders
    sub.add_parser("loaders", help="List available export loaders")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    commands = {
        "new": cmd_new,
        "add-block": cmd_add_block,
        "add-item": cmd_add_item,
        "export": cmd_export,
        "validate": cmd_validate,
        "info": cmd_info,
        "server": cmd_server,
        "window": cmd_window,
        "loaders": cmd_loaders,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
