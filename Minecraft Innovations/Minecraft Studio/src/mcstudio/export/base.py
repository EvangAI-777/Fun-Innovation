"""Base exporter interface and dispatch."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

from mcstudio.codegen.compat import SPAWN_EGG_COLORS, McVersion, tool_tag
from mcstudio.codegen.newer import loot_table
from mcstudio.codegen.structure import structure_files
from mcstudio.codegen.entity import is_mob
from mcstudio.codegen.screens import title_key
from mcstudio.codegen.potions import potion_name
from mcstudio.codegen.shaders import filter_shaders
from mcstudio.model.recipe import BrewingRecipe, CustomRecipe
from mcstudio.model.block import Block, BlockMaterial
from mcstudio.model.look import SIDES, BlockLook, LookVariant, parse_look_state
from mcstudio.model.loot import LootCondition, LootEntry, LootEntryType, LootFunction, LootPool, LootTable
from mcstudio.model.project import ModProject
from mcstudio.model.screen import WidgetType
from mcstudio.model.sound import Sound, SoundVariant

PLACEHOLDER_SOUND = Path(__file__).parents[1] / "placeholder.ogg"

# The tool that mines a material, for blocks that need the right tool but name none in their tags
_MINING_TOOLS = {
    BlockMaterial.WOOD: "axe",
    BlockMaterial.DIRT: "shovel",
    BlockMaterial.SAND: "shovel",
    BlockMaterial.LEAVES: "hoe",
    BlockMaterial.PLANT: "hoe",
    BlockMaterial.SCULK: "hoe",
}
_VANILLA_MINING_TAGS = {f"mineable/{tool}" for tool in ("axe", "hoe", "pickaxe", "shovel")}


def full_item_id(project: ModProject, item_id: str) -> str:
    """Give one of the project's own items or #tags its namespace. Other IDs stay as they are."""
    if item_id.startswith("#"):
        own_tag = f"{project.mod_id}:{item_id[1:]}"
        return f"#{own_tag}" if any(own_tag in i.tags for i in project.items) else item_id
    own = {i.item_id for i in project.items} | {b.block_id for b in project.blocks if b.has_block_item}
    own |= {f"{e.entity_id}_spawn_egg" for e in project.entities if is_mob(e)}
    return f"{project.mod_id}:{item_id}" if item_id in own else item_id


def full_potion_id(project: ModProject, potion_id: str) -> str:
    """Give one of the project's own potions its namespace, and Minecraft's theirs."""
    if ":" in potion_id:
        return potion_id
    return f"{project.mod_id if any(p.potion_id == potion_id for p in project.potions) else 'minecraft'}:{potion_id}"


def _brewing_files(recipe: BrewingRecipe, project: ModProject) -> dict[str, dict]:
    """One recipe for each kind of bottle, the way Minecraft has them from 26.4 on. A splash potion stays one."""
    base, result = full_potion_id(project, recipe.base), full_potion_id(project, recipe.result)
    return {bottle: {
        "type": "minecraft:brewing",
        "input": {"item": f"minecraft:{bottle}", "potion_contents": {"potions": base}},
        "reagent": {"item": full_item_id(project, recipe.ingredient)},
        "output": {"id": f"minecraft:{bottle}", "components": {"minecraft:potion_contents": {"potion": result}}},
    } for bottle in ("potion", "splash_potion", "lingering_potion")}


def full_block_id(project: ModProject, block_id: str) -> str:
    """Give one of the project's own blocks or #tags its namespace. Other IDs stay as they are."""
    if block_id.startswith("#"):
        own_tag = f"{project.mod_id}:{block_id[1:]}"
        return f"#{own_tag}" if any(own_tag in b.tags for b in project.blocks) else block_id
    return f"{project.mod_id}:{block_id}" if any(b.block_id == block_id for b in project.blocks) else block_id


def side_texture(project: ModProject, name: str) -> str:
    """The full name of a side's texture. A short one is a picture of this mod, in its block folder."""
    return name if ":" in name else f"{project.mod_id}:block/{name}"


def cube_model(project: ModProject, sides: dict[str, str], main: str | None) -> dict:
    """A full block. ``main`` is for the sides that name nothing."""
    main = sides.get("all", main)
    named = {side: side_texture(project, sides.get(side) or main) for side in SIDES if sides.get(side) or main}
    if len(set(named.values())) == 1 and len(named) == len(SIDES):
        return {"parent": "minecraft:block/cube_all", "textures": {"all": named["up"]}}
    # The particle is what flies around when the block breaks
    particle = side_texture(project, main) if main and any(side not in sides for side in SIDES) else named.get("north", "minecraft:missingno")
    return {"parent": "minecraft:block/cube", "textures": {"particle": particle, **named}}


def model_id(project: ModProject, model: str) -> str:
    """The full name of a model. ``ruby_ore`` is this mod's block/ruby_ore."""
    return model if ":" in model else f"{project.mod_id}:{model if model.startswith('block/') else f'block/{model}'}"


def full_entity_id(project: ModProject, entity_id: str) -> str:
    """Give one of the project's own entities its namespace. Other IDs stay as they are."""
    return f"{project.mod_id}:{entity_id}" if any(e.entity_id == entity_id for e in project.entities) else entity_id


def full_sound_id(project: ModProject, sound_id: str) -> str:
    """Give one of the project's own sounds its namespace. Other IDs stay as they are."""
    return f"{project.mod_id}:{sound_id}" if any(s.sound_id == sound_id for s in project.sounds) else sound_id


def changes_minecraft(project: ModProject) -> bool:
    """Whether the mod has a file in place of one of Minecraft's: a look, a shader or the colors of the world."""
    return bool(project.color_filter) or any(s.place[0] == "minecraft" for s in project.shaders) or any(
        look.block_id.startswith("minecraft:") for look in project.block_looks)


def subtitle_key(project: ModProject, sound: Sound) -> str:
    return f"subtitles.{project.mod_id}.{sound.sound_id.replace('/', '.')}"


def _full_name(name: str, mod_id: str) -> str:
    name = name.removeprefix("#")
    return name if ":" in name else f"{mod_id}:{name}"


def _tag_table(tag: str, taken: Collection[str]) -> str:
    """The loot table that gives one random item with a tag. The mod's own tables keep their names."""
    folder, name = "any_of", tag.replace(":", "/")
    while f"{folder}/{name}" in taken:
        folder += "_"
    return f"{folder}/{name}"


def leaves_folder(thing_id: str) -> bool:
    """Whether a file named after this ID could land outside its own folder."""
    return any(part in ("", ".", "..") for part in re.split(r"[:/\\]", thing_id))


def _check_paths(project: ModProject) -> None:
    """Refuse to write anywhere but the export's own folder, even for a project nobody validated."""
    ids = [
        project.mod_id,
        *(b.block_id for b in project.blocks), *(i.item_id for i in project.items),
        *(e.entity_id for e in project.entities), *(b.biome_id for b in project.biomes),
        *(f.feature_id for b in project.biomes for f in b.features), *(r.recipe_id for r in project.recipes),
        *(t.table_id for t in project.loot_tables), *(a.advancement_id for a in project.advancements),
        *(a.attachment_id for a in project.attachments),
        *(p.piece_id for p in project.structure_pieces), *(p.pool_id for p in project.structure_pools),
        *(p.list_id for p in project.processor_lists), *(s.structure_id for s in project.structures),
        *(p.packet_id for p in project.packets), *(p.particle_id for p in project.particles), *(p.potion_id for p in project.potions), *(s.screen_id for s in project.screens),
        *(w.texture for s in project.screens for w in s.of_type(WidgetType.IMAGE)),
        *(name for b in project.blocks for name in b.sides.values()), *(x.block_id for x in project.block_looks), *(s.shader_id for s in project.shaders),
        *(name for x in project.block_looks for v in x.variants for name in v.sides.values()),
        *(s.sound_id for s in project.sounds), *(v.sound for s in project.sounds for v in s.played),
        *(tag for thing in [*project.blocks, *project.items] for tag in thing.tags),
    ]
    if unsafe := [i for i in ids if leaves_folder(i)]:
        raise ValueError(f"{unsafe[0]!r} can't be used as an ID, because its file would land in the wrong folder")


class Exporter(ABC):
    """Base class for all mod project exporters."""

    has_code = False  # whether the export has the mod's Java, and not only its files

    @abstractmethod
    def loader_name(self) -> str: ...

    @abstractmethod
    def export(self, project: ModProject, output_dir: Path) -> Path: ...

    def _write_file(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    def _write_bytes(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def _write_json(self, path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")

    def _generate_lang(self, project: ModProject) -> dict[str, str]:
        """Generate en_us.json translation entries from project content."""
        lang: dict[str, str] = {}
        mid = project.mod_id

        def add(kind: str, thing_id: str, suffix: str = "") -> None:
            # Minecraft looks names up with dots where the ID has slashes
            key = f"{kind}.{mid}.{thing_id.replace('/', '.')}"
            lang[key + suffix.lower().replace(" ", "_")] = thing_id.replace("_", " ").title() + suffix

        for block in project.blocks:
            add("block", block.block_id)
        for item in project.items:
            add("item", item.item_id)
        for entity in project.entities:
            add("entity", entity.entity_id)
            if is_mob(entity):
                add("item", entity.entity_id, " Spawn Egg")
        for adv in project.advancements:
            lang[f"advancement.{mid}.{adv.advancement_id}.title"] = adv.display.title
            lang[f"advancement.{mid}.{adv.advancement_id}.description"] = adv.display.description
        for sound in project.sounds:
            if sound.subtitle:
                lang[subtitle_key(project, sound)] = sound.subtitle
        for screen in project.screens:
            lang[title_key(mid, screen)] = screen.title
        for potion in project.potions:
            for item, name in (("potion", "Potion of"), ("splash_potion", "Splash Potion of"),
                               ("lingering_potion", "Lingering Potion of"), ("tipped_arrow", "Arrow of")):
                lang[f"item.minecraft.{item}.effect.{potion_name(project, potion)}"] = f"{name} {potion.display_name}"
        if lang:
            tab_label = project.creative_tab_label or project.name
            lang[f"itemGroup.{mid}"] = tab_label
        return lang

    def _generate_tags(self, project: ModProject, version: McVersion) -> dict[str, list[str]]:
        """Generate tag file -> list of entries mapping from blocks and items."""
        tags: dict[str, list[str]] = {}

        def add(kind: str, tag: str, entry_id: str) -> None:
            namespace, _, path = tag.rpartition(":")
            key = f"{namespace or 'minecraft'}/tags/{version.data_dir(kind)}/{path}"
            entries = tags.setdefault(key, [])
            if (entry := f"{project.mod_id}:{entry_id}") not in entries:
                entries.append(entry)

        for block in project.blocks:
            for tag in block.tags:
                add("blocks", tag, block.block_id)
            if block.requires_tool and not _VANILLA_MINING_TAGS & {tag.removeprefix("minecraft:") for tag in block.tags}:
                add("blocks", f"mineable/{_MINING_TOOLS.get(block.material, 'pickaxe')}", block.block_id)
            if project.terrain and full_block_id(project, project.terrain.block) == f"{project.mod_id}:{block.block_id}":
                add("blocks", "stone_ore_replaceables", block.block_id)  # or the ground would have no ores
        for item in project.items:
            for tag in item.tags:
                add("items", tag, item.item_id)
            if item.is_tool:
                add("items", tool_tag(item), item.item_id)
            if item.is_food and item.food.is_meat and version.at_least("1.20.5"):
                add("items", "meat", item.item_id)
        return tags

    def _write_data(self, data_dir: Path, project: ModProject, version: McVersion) -> None:
        """Write recipes, loot tables, advancements and tags under ``data/``."""
        mod_dir = data_dir / project.mod_id
        files, pieces = structure_files(project, version)
        for path, data in files.items():
            self._write_json(mod_dir / path, data)
        for path, content in pieces.items():
            self._write_bytes(mod_dir / path, content)
        for recipe in project.recipes:
            if isinstance(recipe, BrewingRecipe):
                # Before 26.4 Minecraft had no file for these, so mods add them in Java
                own = {f"{project.mod_id}:{p.potion_id}" for p in project.potions}
                if version.newest and (self.has_code or not {full_potion_id(project, recipe.base), full_potion_id(project, recipe.result)} & own):
                    for bottle, data in _brewing_files(recipe, project).items():
                        self._write_json(mod_dir / version.data_dir("recipes") / "brewing" / f"{bottle}_{recipe.recipe_id}.json", data)
                continue
            if isinstance(recipe, CustomRecipe) and not self.has_code:
                continue  # Only the mod knows this type
            path = mod_dir / version.data_dir("recipes") / f"{recipe.recipe_id}.json"
            self._write_json(path, self._recipe_to_json(recipe, project, version))
        tables = self._loot_tables(project)
        taken = {t.table_id for t in tables}
        for table in tables:
            path = mod_dir / version.data_dir("loot_tables") / f"{table.table_id}.json"
            self._write_json(path, loot_table(self._loot_table_to_json(self._name_tools(table, project), project.mod_id, version, taken), version))
            for entry in (e for pool in table.pools for e in pool.entries if e.entry_type == LootEntryType.TAG):
                tag = _full_name(entry.item_id, project.mod_id)
                path = mod_dir / version.data_dir("loot_tables") / f"{_tag_table(tag, taken)}.json"
                self._write_json(path, loot_table({"type": "minecraft:generic", "pools": [
                    {"rolls": 1, "entries": [{"type": "minecraft:tag", "name": tag, "expand": True}]},
                ]}, version))
        for entity in project.entities:
            # Minecraft looks for a mob's drops under its own ID, so that is where the chosen table is linked from
            own_table = f"entities/{entity.entity_id}"
            chosen = entity.loot_table_id
            if chosen and chosen.removeprefix(f"{project.mod_id}:") != own_table:
                self._write_json(mod_dir / version.data_dir("loot_tables") / f"{own_table}.json", {
                    "type": "minecraft:entity",
                    "pools": [{"rolls": 1, "entries": [{
                        "type": "minecraft:loot_table",
                        "value" if version.at_least("1.20.5") else "name":
                            chosen if ":" in chosen else f"{project.mod_id}:{chosen}",
                    }]}],
                })
        for adv in project.advancements:
            path = mod_dir / version.data_dir("advancements") / f"{adv.advancement_id}.json"
            display = replace(adv.display, icon=full_item_id(project, adv.display.icon))
            self._write_json(path, replace(adv, display=display).to_json(project.mod_id, version))
        for tag_path, values in self._generate_tags(project, version).items():
            self._write_json(data_dir / f"{tag_path}.json", {"replace": False, "values": values})

    def _name_tools(self, table: LootTable, project: ModProject) -> LootTable:
        """The table with full IDs for the tools and biomes its conditions ask for."""
        own_biomes = {b.biome_id for b in project.biomes}

        def full_biome(biome: str) -> str:
            tag, name = "#" * biome.startswith("#"), biome.removeprefix("#")
            if ":" not in name:
                name = f"{project.mod_id if name in own_biomes and not tag else 'minecraft'}:{name}"
            return tag + name

        def named(part):
            params = dict(part.condition_params or {})
            for condition, key, full in (
                ("match_tool", "items", lambda i: full_item_id(project, i)), ("biome", "biomes", full_biome),
            ):
                settings = params.get(condition) or {}
                if key in settings:
                    names = [settings[key]] if isinstance(settings[key], str) else settings[key]
                    params[condition] = {**settings, key: [full(n) for n in names]}
            return replace(part, condition_params=params)

        return replace(table, pools=[
            named(replace(pool, entries=[named(entry) for entry in pool.entries])) for pool in table.pools
        ])

    def _loot_tables(self, project: ModProject) -> list[LootTable]:
        """The project's tables, plus one for each block that lists drops but has no table."""
        tables = list(project.loot_tables)
        defined = {t.table_id for t in tables}
        for block in project.blocks:
            if block.drops and f"blocks/{block.block_id}" not in defined:
                tables.append(LootTable(f"blocks/{block.block_id}", "block", [
                    LootPool(entries=[LootEntry(
                        d.item_id, count_min=d.count_min, count_max=d.count_max,
                        conditions=[LootCondition.SILK_TOUCH if d.requires_silk_touch else LootCondition.SURVIVES_EXPLOSION],
                    )])
                    for d in block.drops
                ]))
        return tables

    def _write_assets(self, assets_dir: Path, project: ModProject, version: McVersion) -> None:
        """Write block states, models, item definitions, placeholder textures and the lang file."""
        from mcstudio.texgen import generate_project_textures

        mid = project.mod_id

        def item_definition(item_id: str, model: dict) -> None:
            # From 1.21.4 on, an item without one of these shows as the missing model
            if version.at_least("1.21.4"):
                self._write_json(assets_dir / "items" / f"{item_id}.json", {"model": {"type": "minecraft:model", **model}})

        for block in project.blocks:
            bid = block.block_id
            self._write_json(assets_dir / "blockstates" / f"{bid}.json", {"variants": {"": {"model": f"{mid}:block/{bid}"}}})
            self._write_json(assets_dir / "models" / "block" / f"{bid}.json", self._cube_model(project, block, block.sides))
            if block.has_block_item:
                self._write_json(assets_dir / "models" / "item" / f"{bid}.json", {"parent": f"{mid}:block/{bid}"})
                item_definition(bid, {"model": f"{mid}:block/{bid}"})
        for item in project.items:
            self._write_json(assets_dir / "models" / "item" / f"{item.item_id}.json", {
                "parent": "minecraft:item/handheld" if item.is_tool else "minecraft:item/generated",
                "textures": {"layer0": f"{mid}:item/{item.item_id}"},
            })
            item_definition(item.item_id, {"model": f"{mid}:item/{item.item_id}"})
        for entity in filter(is_mob, project.entities):
            egg = f"{entity.entity_id}_spawn_egg"
            if version.at_least("1.21.5"):  # the blank egg is gone, so this one has a picture of its own
                self._write_json(assets_dir / "models" / "item" / f"{egg}.json", {
                    "parent": "minecraft:item/generated", "textures": {"layer0": f"{mid}:item/{egg}"},
                })
                item_definition(egg, {"model": f"{mid}:item/{egg}"})
                continue
            template = "minecraft:item/template_spawn_egg"
            self._write_json(assets_dir / "models" / "item" / f"{egg}.json", {"parent": template})
            item_definition(egg, {
                "model": template,
                "tints": [{"type": "minecraft:constant", "value": color} for color in SPAWN_EGG_COLORS],
            })

        for look in project.block_looks:
            self._write_look(assets_dir, project, look)
        if project.color_filter:
            for path, code in filter_shaders(project.color_filter, version).items():
                self._write_file(assets_dir.parent / "minecraft" / "shaders" / path, code)
        for shader in project.shaders:
            namespace, path = shader.place
            self._write_file(assets_dir.parent / namespace / "shaders" / path, shader.code)
        generate_project_textures(project, assets_dir)
        self._write_sounds(assets_dir, project)
        for particle in project.particles:
            self._write_json(assets_dir / "particles" / f"{particle.particle_id}.json", {"textures": [f"{mid}:{particle.particle_id}"]})
        lang = self._generate_lang(project)
        if lang:
            self._write_json(assets_dir / "lang" / "en_us.json", lang)

    def _write_sounds(self, assets_dir: Path, project: ModProject) -> None:
        """Write sounds.json, and a short beep for every sound file the mod names."""
        if not project.sounds:
            return
        events = {}
        for sound in project.sounds:
            entries = []
            for variant in sound.played:
                namespace, _, path = variant.sound.rpartition(":")
                if variant.is_event:
                    name = full_sound_id(project, variant.sound)
                else:
                    name = f"{namespace or project.mod_id}:{path}"
                    if namespace in ("", project.mod_id):
                        self._write_bytes(assets_dir / "sounds" / f"{path}.ogg", PLACEHOLDER_SOUND.read_bytes())
                entry = {"name": name}
                if variant.is_event:
                    entry["type"] = "event"
                defaults = SoundVariant("")
                for setting in ("volume", "pitch", "weight", "stream", "attenuation_distance"):
                    if (value := getattr(variant, setting)) != getattr(defaults, setting):
                        entry[setting] = value
                entries.append(entry)
            events[sound.sound_id] = {"sounds": entries}
            if sound.subtitle:
                events[sound.sound_id]["subtitle"] = subtitle_key(project, sound)
        self._write_json(assets_dir / "sounds.json", events)

    def _cube_model(self, project: ModProject, block: Block | None, sides: dict[str, str]) -> dict:
        """The model of a full block. ``block`` is the mod's own, if it is one."""
        return cube_model(project, sides, block and block.block_id)

    def _write_look(self, assets_dir: Path, project: ModProject, look: BlockLook) -> None:
        """The block state file in place of the block's usual one, and a model for every variant that brings none."""
        namespace, _, path = look.block_id.rpartition(":")
        namespace = namespace or project.mod_id
        block = project.get_block(path) if namespace == project.mod_id else None
        states: dict[str, list[dict]] = {}

        def model_of(variant: LookVariant, number: int) -> str:
            if variant.model:
                return model_id(project, variant.model)
            if block and not variant.sides:
                return f"{project.mod_id}:block/{path}"
            name = f"block/looks/{'' if block else f'{namespace}/'}{path}_{number}"
            sides = {**block.sides, **variant.sides} if block and "all" not in variant.sides else variant.sides
            self._write_json(assets_dir / "models" / f"{name}.json", self._cube_model(project, block, sides))
            return f"{project.mod_id}:{name}"

        for number, variant in enumerate(look.variants, 1):
            entry: dict = {"model": model_of(variant, number)}
            entry |= {key: value for key, value in (("x", variant.turn_x), ("y", variant.turn_y), ("uvlock", variant.uvlock)) if value}
            if variant.weight != 1:
                entry["weight"] = variant.weight
            states.setdefault(",".join(f"{k}={v}" for k, v in sorted(parse_look_state(variant.state).items())), []).append(entry)
        if states:
            self._write_json(assets_dir.parent / namespace / "blockstates" / f"{path}.json", {
                "variants": {state: entries[0] if len(entries) == 1 else entries for state, entries in states.items()}})

    def _recipe_to_json(self, recipe, project: ModProject, version: McVersion) -> dict:
        """Convert a recipe model to vanilla Minecraft recipe JSON."""
        from mcstudio.model.recipe import (
            ShapedRecipe, ShapelessRecipe, SmeltingRecipe, BlastingRecipe,
            SmokingRecipe, CampfireRecipe, StonecuttingRecipe, SmithingRecipe,
        )
        components = version.at_least("1.20.5")

        def full(item_id: str) -> str:
            return full_item_id(project, item_id)

        def ingredient(item_id: str) -> str | dict:
            return version.ingredient(full(item_id))

        def result(count: int | None = None) -> dict:
            made = version.item(full(recipe.result)) | ({} if count is None else {"count": count})
            if recipe.result_nbt and components:
                made["components"] = {"minecraft:custom_data": recipe.result_nbt}
            return made

        if isinstance(recipe, ShapedRecipe):
            return {
                "type": "minecraft:crafting_shaped",
                "pattern": recipe.pattern,
                "key": {k: ingredient(v) for k, v in recipe.key.items()},
                "result": result(recipe.count),
            }
        if isinstance(recipe, ShapelessRecipe):
            return {
                "type": "minecraft:crafting_shapeless",
                "ingredients": [ingredient(i) for i in recipe.ingredients],
                "result": result(recipe.count),
            }
        if isinstance(recipe, (SmeltingRecipe, BlastingRecipe, SmokingRecipe, CampfireRecipe)):
            type_map = {
                SmeltingRecipe: "minecraft:smelting",
                BlastingRecipe: "minecraft:blasting",
                SmokingRecipe: "minecraft:smoking",
                CampfireRecipe: "minecraft:campfire_cooking",
            }
            return {
                "type": type_map[type(recipe)],
                "ingredient": ingredient(recipe.ingredient),
                "result": result() if components else full(recipe.result),
                "experience": recipe.experience,
                "cookingtime": recipe.cooking_time,
            }
        if isinstance(recipe, StonecuttingRecipe):
            data = {"type": "minecraft:stonecutting", "ingredient": ingredient(recipe.ingredient)}
            if components:
                return data | {"result": result(recipe.count)}
            return data | {"result": full(recipe.result), "count": recipe.count}
        if isinstance(recipe, SmithingRecipe):
            return {
                "type": "minecraft:smithing_transform",
                "template": ingredient(recipe.template),
                "base": ingredient(recipe.base),
                "addition": ingredient(recipe.addition),
                "result": result(),
            }
        if isinstance(recipe, CustomRecipe):
            return {
                "type": f"{project.mod_id}:{recipe.type_id}",
                "ingredients": [ingredient(i) for i in recipe.ingredients],
                "result": result(recipe.count),
            } | recipe.values
        raise ValueError(f"Unknown recipe type: {type(recipe)}")

    def _condition_to_json(self, condition: LootCondition, params: dict | None, version: McVersion) -> dict:
        """Convert a single loot condition to Minecraft JSON."""
        match condition:
            case LootCondition.RANDOM_CHANCE:
                return {"condition": "minecraft:random_chance", "chance": (params or {}).get("chance", 0.5)}
            case LootCondition.SILK_TOUCH:
                return {"condition": "minecraft:match_tool", "predicate": version.silk_touch()}
            case LootCondition.WITHOUT_SILK_TOUCH:
                return {
                    "condition": "minecraft:inverted",
                    "term": {"condition": "minecraft:match_tool", "predicate": version.silk_touch()},
                }
            case LootCondition.MATCH_TOOL:
                items = (params or {}).get("items", [])
                if len(items) == 1 and items[0].startswith("#"):
                    # A tag stands alone, not in a list
                    predicate = {"items": items[0]} if version.at_least("1.20.5") else {"tag": items[0][1:]}
                else:
                    predicate = {"items": items} if items else {}
                return {"condition": "minecraft:match_tool", "predicate": predicate}
            case LootCondition.BIOME:
                biomes = (params or {}).get("biomes", [])
                if version.at_least("1.20.5"):
                    predicate = {"biomes": biomes[0] if len(biomes) == 1 else biomes} if biomes else {}
                    return {"condition": "minecraft:location_check", "predicate": predicate}
                # Older versions check a single biome at a time
                checks = [{"condition": "minecraft:location_check", "predicate": {"biome": b}} for b in biomes]
                if len(checks) > 1:
                    return {"condition": "minecraft:any_of", "terms": checks}
                return checks[0] if checks else {"condition": "minecraft:location_check", "predicate": {}}
            case LootCondition.RANDOM_CHANCE_WITH_LOOTING:
                chance = (params or {}).get("chance", 0.025)
                more = (params or {}).get("looting_multiplier", 0.01)
                if version.at_least("1.21"):
                    return {
                        "condition": "minecraft:random_chance_with_enchanted_bonus", "enchantment": "minecraft:looting",
                        "unenchanted_chance": chance,
                        "enchanted_chance": {"type": "minecraft:linear", "base": chance + more, "per_level_above_first": more},
                    }
                return {"condition": "minecraft:random_chance_with_looting", "chance": chance, "looting_multiplier": more}
        return {"condition": f"minecraft:{condition.value}"}

    def _function_to_json(self, function: LootFunction, version: McVersion, params: dict | None = None) -> dict:
        """Convert a loot function to Minecraft JSON, with vanilla's usual settings."""
        name = f"minecraft:{function.value}"
        params = params or {}
        match function:
            case LootFunction.ENCHANT_RANDOMLY if params.get("enchantments"):
                return {"function": name, "options" if version.at_least("1.21") else "enchantments": params["enchantments"]}
            case LootFunction.SET_NBT:
                if version.at_least("1.20.5"):
                    name = "minecraft:set_custom_data"
                return {"function": name, "tag": params.get("nbt", "{}")}
            case LootFunction.EXPLORATION_MAP:
                return {
                    "function": name, "destination": params.get("destination", "minecraft:on_treasure_maps"),
                    "decoration": params.get("decoration", "red_x"), "zoom": params.get("zoom", 2),
                    "skip_existing_chunks": params.get("skip_existing_chunks", True),
                }
            case LootFunction.APPLY_BONUS:
                return {"function": name, "enchantment": "minecraft:fortune", "formula": "minecraft:ore_drops"}
            case LootFunction.COPY_NAME:
                return {"function": name, "source": "block_entity"}
            case LootFunction.LOOTING_ENCHANT:
                count = {"type": "minecraft:uniform", "min": params.get("min", 0), "max": params.get("max", 1)}
                if version.at_least("1.21"):
                    return {"function": "minecraft:enchanted_count_increase", "enchantment": "minecraft:looting", "count": count}
                return {"function": name, "count": count}
        return {"function": name}

    def _build_conditions(self, conditions, condition_params: dict | None, version: McVersion) -> list[dict]:
        """Convert a list of LootCondition enums to Minecraft JSON conditions."""
        params = condition_params or {}
        return [self._condition_to_json(c, params.get(c.value), version) for c in conditions]

    def _loot_table_to_json(self, loot_table: LootTable, mod_id: str, version: McVersion, taken: Collection[str] = ()) -> dict:
        """Convert a loot table model to vanilla Minecraft loot table JSON."""
        pools = []
        for pool in loot_table.pools:
            entries = []
            for entry in pool.entries:
                name = _full_name(entry.item_id, mod_id)
                table_key = "value" if version.at_least("1.20.5") else "name"
                e: dict
                match entry.entry_type:
                    case LootEntryType.TAG:
                        # Minecraft gives every item in a tag the full weight, and skips the entry's functions.
                        # A table of its own for the tag makes both work.
                        e = {"type": "minecraft:loot_table", table_key: f"{mod_id}:{_tag_table(name, taken)}"}
                    case LootEntryType.TABLE:
                        e = {"type": "minecraft:loot_table", table_key: name}
                    case LootEntryType.EMPTY:
                        e = {"type": "minecraft:empty"}
                    case _:
                        e = {"type": "minecraft:item", "name": name}
                if entry.weight != 1:
                    e["weight"] = entry.weight
                functions = [
                    self._function_to_json(f, version, entry.function_params.get(f.value))
                    for f in entry.functions if f != LootFunction.SET_COUNT
                ]
                if entry.count_min != 1 or entry.count_max != 1:
                    functions.insert(0, {
                        "function": "minecraft:set_count",
                        "count": {"type": "minecraft:uniform", "min": entry.count_min, "max": entry.count_max},
                    })
                if functions:
                    e["functions"] = functions
                if entry.conditions:
                    e["conditions"] = self._build_conditions(
                        entry.conditions, entry.condition_params, version,
                    )
                entries.append(e)
            p: dict = {
                "rolls": pool.rolls_min if pool.rolls_min == pool.rolls_max else {
                    "type": "minecraft:uniform", "min": pool.rolls_min, "max": pool.rolls_max,
                },
                "entries": entries,
            }
            if pool.bonus_rolls:
                p["bonus_rolls"] = pool.bonus_rolls
            if pool.conditions:
                p["conditions"] = self._build_conditions(
                    pool.conditions, pool.condition_params, version,
                )
            pools.append(p)
        return {
            "type": f"minecraft:{loot_table.table_type}",
            "pools": pools,
        }


EXPORTERS: dict[str, type[Exporter]] = {}


def _register(cls: type[Exporter]) -> type[Exporter]:
    EXPORTERS[cls.__name__.replace("Exporter", "").lower()] = cls
    return cls


def loader_name(loader: str) -> str:
    """The name in EXPORTERS for what somebody typed, such as ``DATA_PACK``."""
    loader = loader.lower().strip()
    if loader == "data_pack":
        loader = "datapack"
    if loader not in EXPORTERS:
        raise ValueError(
            f"Unknown loader: {loader!r}. Available: {', '.join(sorted(EXPORTERS))}"
        )
    return loader


def export_project(project: ModProject, loader: str, output_dir: str | Path) -> Path:
    """Export a project using the named loader."""
    loader = loader_name(loader)
    _check_paths(project)
    exporter = EXPORTERS[loader]()
    return exporter.export(project, Path(output_dir))


# Import submodules to trigger registration
def _init_exporters() -> None:
    from . import fabric, forge, neoforge, datapack, quilt, resourcepack  # noqa: F401

_init_exporters()
