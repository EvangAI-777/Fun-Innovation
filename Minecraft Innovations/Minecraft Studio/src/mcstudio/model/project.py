"""Top-level mod project model -- the container for all mod content."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .block import Block
from .item import Item
from .look import BlockLook, ColorFilter, Shader
from .recipe import CustomRecipeType, Recipe
from .loot import LootTable
from .entity import EntityType
from .worldgen import Biome
from .advancement import Advancement
from .event import EventHandler
from .config import ModConfig
from .attachment import Attachment
from .command import Command
from .packet import Packet
from .particle import Particle
from .potion import Potion
from .screen import Screen
from .sound import Sound
from .structure import ProcessorList, Structure, StructurePiece, StructurePool
from .terrain import Terrain
from .texture import Texture


def _validate_mod_id(mod_id: str) -> str:
    """Validate a mod ID follows Minecraft conventions: lowercase, alphanumeric, underscores."""
    if not re.match(r"^[a-z][a-z0-9_]{1,63}$", mod_id):
        raise ValueError(
            f"Invalid mod ID: {mod_id!r}. Must be lowercase, start with a letter, "
            "contain only a-z, 0-9, underscore, and be 2-64 characters."
        )
    return mod_id


@dataclass
class ModProject:
    """A complete Minecraft mod project."""

    mod_id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    authors: list[str] = field(default_factory=list)
    mc_version: str = "1.21.4"
    license: str = "All Rights Reserved"

    creative_tab_label: str | None = None  # Custom creative tab name; None = use mod name

    blocks: list[Block] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    entities: list[EntityType] = field(default_factory=list)
    biomes: list[Biome] = field(default_factory=list)
    recipes: list[Recipe] = field(default_factory=list)
    recipe_types: list[CustomRecipeType] = field(default_factory=list)
    loot_tables: list[LootTable] = field(default_factory=list)
    advancements: list[Advancement] = field(default_factory=list)
    event_handlers: list[EventHandler] = field(default_factory=list)
    sounds: list[Sound] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    potions: list[Potion] = field(default_factory=list)
    commands: list[Command] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    packets: list[Packet] = field(default_factory=list)
    screens: list[Screen] = field(default_factory=list)
    textures: list[Texture] = field(default_factory=list)  # hand-drawn ones. Everything else gets a placeholder
    block_looks: list[BlockLook] = field(default_factory=list)  # other looks for blocks, Minecraft's too
    shaders: list[Shader] = field(default_factory=list)
    color_filter: ColorFilter | None = None  # the colors of the whole world; None = as they are
    config: ModConfig | None = None
    structure_pieces: list[StructurePiece] = field(default_factory=list)
    structure_pools: list[StructurePool] = field(default_factory=list)
    processor_lists: list[ProcessorList] = field(default_factory=list)
    structures: list[Structure] = field(default_factory=list)
    terrain: Terrain | None = None  # the land of the mod's own dimension; None = like the Overworld

    def __post_init__(self) -> None:
        self.mod_id = _validate_mod_id(self.mod_id)

    # --- Registry helpers ---

    def add_block(self, block: Block) -> Block:
        if any(b.block_id == block.block_id for b in self.blocks):
            raise ValueError(f"Duplicate block ID: {block.block_id!r}")
        self.blocks.append(block)
        return block

    def add_item(self, item: Item) -> Item:
        if any(i.item_id == item.item_id for i in self.items):
            raise ValueError(f"Duplicate item ID: {item.item_id!r}")
        self.items.append(item)
        return item

    def add_entity(self, entity: EntityType) -> EntityType:
        if any(e.entity_id == entity.entity_id for e in self.entities):
            raise ValueError(f"Duplicate entity ID: {entity.entity_id!r}")
        self.entities.append(entity)
        return entity

    def get_entity(self, entity_id: str) -> EntityType | None:
        for e in self.entities:
            if e.entity_id == entity_id:
                return e
        return None

    def add_biome(self, biome: Biome) -> Biome:
        if any(b.biome_id == biome.biome_id for b in self.biomes):
            raise ValueError(f"Duplicate biome ID: {biome.biome_id!r}")
        self.biomes.append(biome)
        return biome

    def get_biome(self, biome_id: str) -> Biome | None:
        for b in self.biomes:
            if b.biome_id == biome_id:
                return b
        return None

    def add_structure_piece(self, structure_piece: StructurePiece) -> StructurePiece:
        if self.get_structure_piece(structure_piece.piece_id):
            raise ValueError(f"Duplicate structure piece ID: {structure_piece.piece_id!r}")
        self.structure_pieces.append(structure_piece)
        return structure_piece

    def get_structure_piece(self, piece_id: str) -> StructurePiece | None:
        return next((s for s in self.structure_pieces if s.piece_id == piece_id), None)

    def add_structure_pool(self, structure_pool: StructurePool) -> StructurePool:
        if self.get_structure_pool(structure_pool.pool_id):
            raise ValueError(f"Duplicate structure pool ID: {structure_pool.pool_id!r}")
        self.structure_pools.append(structure_pool)
        return structure_pool

    def get_structure_pool(self, pool_id: str) -> StructurePool | None:
        return next((s for s in self.structure_pools if s.pool_id == pool_id), None)

    def add_processor_list(self, processor_list: ProcessorList) -> ProcessorList:
        if self.get_processor_list(processor_list.list_id):
            raise ValueError(f"Duplicate processor list ID: {processor_list.list_id!r}")
        self.processor_lists.append(processor_list)
        return processor_list

    def get_processor_list(self, list_id: str) -> ProcessorList | None:
        return next((s for s in self.processor_lists if s.list_id == list_id), None)

    def add_structure(self, structure: Structure) -> Structure:
        if self.get_structure(structure.structure_id):
            raise ValueError(f"Duplicate structure ID: {structure.structure_id!r}")
        self.structures.append(structure)
        return structure

    def get_structure(self, structure_id: str) -> Structure | None:
        return next((s for s in self.structures if s.structure_id == structure_id), None)

    def add_recipe(self, recipe: Recipe) -> Recipe:
        if any(r.recipe_id == recipe.recipe_id for r in self.recipes):
            raise ValueError(f"Duplicate recipe ID: {recipe.recipe_id!r}")
        self.recipes.append(recipe)
        return recipe

    def add_recipe_type(self, recipe_type: CustomRecipeType) -> CustomRecipeType:
        if self.get_recipe_type(recipe_type.type_id):
            raise ValueError(f"Duplicate recipe type ID: {recipe_type.type_id!r}")
        self.recipe_types.append(recipe_type)
        return recipe_type

    def get_recipe_type(self, type_id: str) -> CustomRecipeType | None:
        return next((t for t in self.recipe_types if t.type_id == type_id), None)

    def add_loot_table(self, loot_table: LootTable) -> LootTable:
        self.loot_tables.append(loot_table)
        return loot_table

    def add_event_handler(self, handler: EventHandler) -> EventHandler:
        self.event_handlers.append(handler)
        return handler

    def add_sound(self, sound: Sound) -> Sound:
        if any(s.sound_id == sound.sound_id for s in self.sounds):
            raise ValueError(f"Duplicate sound ID: {sound.sound_id!r}")
        self.sounds.append(sound)
        return sound

    def add_particle(self, particle: Particle) -> Particle:
        if any(p.particle_id == particle.particle_id for p in self.particles):
            raise ValueError(f"Duplicate particle ID: {particle.particle_id!r}")
        self.particles.append(particle)
        return particle

    def add_potion(self, potion: Potion) -> Potion:
        if any(p.potion_id == potion.potion_id for p in self.potions):
            raise ValueError(f"Duplicate potion ID: {potion.potion_id!r}")
        self.potions.append(potion)
        return potion

    def add_command(self, command: Command) -> Command:
        if any(c.name == command.name for c in self.commands):
            raise ValueError(f"Duplicate command: {command.name!r}")
        self.commands.append(command)
        return command

    def add_attachment(self, attachment: Attachment) -> Attachment:
        if any(a.attachment_id == attachment.attachment_id for a in self.attachments):
            raise ValueError(f"Duplicate attachment ID: {attachment.attachment_id!r}")
        self.attachments.append(attachment)
        return attachment

    def add_packet(self, packet: Packet) -> Packet:
        if any(p.packet_id == packet.packet_id for p in self.packets):
            raise ValueError(f"Duplicate packet ID: {packet.packet_id!r}")
        self.packets.append(packet)
        return packet

    def add_screen(self, screen: Screen) -> Screen:
        if any(s.screen_id == screen.screen_id for s in self.screens):
            raise ValueError(f"Duplicate screen ID: {screen.screen_id!r}")
        self.screens.append(screen)
        return screen

    def add_texture(self, texture: Texture) -> Texture:
        if self.get_texture(texture.texture_id):
            raise ValueError(f"Duplicate texture ID: {texture.texture_id!r}")
        self.textures.append(texture)
        return texture

    def get_texture(self, texture_id: str) -> Texture | None:
        return next((t for t in self.textures if t.texture_id == texture_id), None)

    def add_block_look(self, look: BlockLook) -> BlockLook:
        if self.get_block_look(look.block_id):
            raise ValueError(f"Duplicate block look: {look.block_id!r}")
        self.block_looks.append(look)
        return look

    def get_block_look(self, block_id: str) -> BlockLook | None:
        """The look of a block, whether or not the ID has this mod's own name in front."""
        return next((x for x in self.block_looks if self._full(x.block_id) == self._full(block_id)), None)

    def _full(self, thing_id: str) -> str:
        return thing_id if ":" in thing_id else f"{self.mod_id}:{thing_id}"

    def add_shader(self, shader: Shader) -> Shader:
        if any(s.place == shader.place for s in self.shaders):
            raise ValueError(f"Duplicate shader: {shader.shader_id!r}")
        self.shaders.append(shader)
        return shader

    def add_advancement(self, advancement: Advancement) -> Advancement:
        if any(a.advancement_id == advancement.advancement_id for a in self.advancements):
            raise ValueError(f"Duplicate advancement ID: {advancement.advancement_id!r}")
        self.advancements.append(advancement)
        return advancement

    def get_block(self, block_id: str) -> Block | None:
        for b in self.blocks:
            if b.block_id == block_id:
                return b
        return None

    def get_item(self, item_id: str) -> Item | None:
        for i in self.items:
            if i.item_id == item_id:
                return i
        return None

    # --- Resource location helpers ---

    def resource_location(self, name: str) -> str:
        """Full resource location: mod_id:name."""
        return f"{self.mod_id}:{name}"

    @property
    def java_package(self) -> str:
        """Java package name derived from mod ID."""
        return f"com.{self.mod_id}.{self.mod_id}"

    @property
    def java_class_name(self) -> str:
        """Main mod class name (PascalCase from mod ID), with Mod at the end if another class needs that name."""
        from mcstudio.codegen.java import USED_CLASSES, to_pascal_case
        name = to_pascal_case(self.mod_id)
        return f"{name}Mod" if name in USED_CLASSES | {c for c, _ in self.own_classes()} else name

    def own_classes(self) -> list[tuple[str, str]]:
        """The Java classes named after one of the mod's things, each with what it is for."""
        classes = [(e.java_class_name, f"entity {e.entity_id!r}") for e in self.entities]
        for block in self.blocks:
            if block.block_entity:
                classes += [(c, f"block {block.block_id!r}") for c in (block.java_class_name, block.entity_class_name)]
        classes += [(a.java_class_name, f"attachment {a.attachment_id!r}") for a in self.attachments]
        classes += [(p.java_class_name, f"packet {p.packet_id!r}") for p in self.packets]
        classes += [(t.java_class_name, f"recipe type {t.type_id!r}") for t in self.recipe_types]
        classes += [(p.java_class_name, f"particle {p.particle_id!r}") for p in self.particles]
        for screen in self.screens:
            classes += [(c, f"screen {screen.screen_id!r}") for c in (screen.menu_class_name, screen.screen_class_name)]
        return classes

    # --- Serialization ---

    def to_dict(self) -> dict:
        return {
            "mod_id": self.mod_id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "authors": self.authors,
            "mc_version": self.mc_version,
            "license": self.license,
            "creative_tab_label": self.creative_tab_label,
            "blocks": [b.to_dict() for b in self.blocks],
            "items": [i.to_dict() for i in self.items],
            "entities": [e.to_dict() for e in self.entities],
            "biomes": [b.to_dict() for b in self.biomes],
            "recipes": [r.to_dict() for r in self.recipes],
            "recipe_types": [t.to_dict() for t in self.recipe_types],
            "loot_tables": [lt.to_dict() for lt in self.loot_tables],
            "advancements": [a.to_dict() for a in self.advancements],
            "event_handlers": [h.to_dict() for h in self.event_handlers],
            "sounds": [s.to_dict() for s in self.sounds],
            "particles": [p.to_dict() for p in self.particles],
            "potions": [p.to_dict() for p in self.potions],
            "commands": [c.to_dict() for c in self.commands],
            "attachments": [a.to_dict() for a in self.attachments],
            "packets": [p.to_dict() for p in self.packets],
            "screens": [s.to_dict() for s in self.screens],
            "textures": [t.to_dict() for t in self.textures],
            "block_looks": [x.to_dict() for x in self.block_looks],
            "shaders": [s.to_dict() for s in self.shaders],
            "color_filter": self.color_filter.to_dict() if self.color_filter else None,
            "config": self.config.to_dict() if self.config else None,
            "structure_pieces": [s.to_dict() for s in self.structure_pieces],
            "structure_pools": [s.to_dict() for s in self.structure_pools],
            "processor_lists": [s.to_dict() for s in self.processor_lists],
            "structures": [s.to_dict() for s in self.structures],
            "terrain": self.terrain.to_dict() if self.terrain else None,
        }

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path

    @classmethod
    def load(cls, path: str | Path) -> ModProject:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        project = cls(
            mod_id=data["mod_id"],
            name=data["name"],
            version=data.get("version", "1.0.0"),
            description=data.get("description", ""),
            authors=data.get("authors", []),
            mc_version=data.get("mc_version", "1.21.4"),
            license=data.get("license", "All Rights Reserved"),
            creative_tab_label=data.get("creative_tab_label"),
        )
        for bd in data.get("blocks", []):
            project.add_block(Block.from_dict(bd))
        for id_ in data.get("items", []):
            project.add_item(Item.from_dict(id_))
        for ed in data.get("entities", []):
            project.add_entity(EntityType.from_dict(ed))
        for bd in data.get("biomes", []):
            project.add_biome(Biome.from_dict(bd))
        from .recipe import recipe_from_dict
        for td in data.get("recipe_types", []):
            project.add_recipe_type(CustomRecipeType.from_dict(td))
        for rd in data.get("recipes", []):
            project.add_recipe(recipe_from_dict(rd))
        for ld in data.get("loot_tables", []):
            project.add_loot_table(LootTable.from_dict(ld))
        for ad in data.get("advancements", []):
            project.add_advancement(Advancement.from_dict(ad))
        for hd in data.get("event_handlers", []):
            project.add_event_handler(EventHandler.from_dict(hd))
        for sd in data.get("sounds", []):
            project.add_sound(Sound.from_dict(sd))
        for pd in data.get("particles", []):
            project.add_particle(Particle.from_dict(pd))
        for pd in data.get("potions", []):
            project.add_potion(Potion.from_dict(pd))
        for cd in data.get("commands", []):
            project.add_command(Command.from_dict(cd))
        for ad in data.get("attachments", []):
            project.add_attachment(Attachment.from_dict(ad))
        for pd in data.get("packets", []):
            project.add_packet(Packet.from_dict(pd))
        for sd in data.get("screens", []):
            project.add_screen(Screen.from_dict(sd))
        for td in data.get("textures", []):
            project.add_texture(Texture.from_dict(td))
        for ld in data.get("block_looks", []):
            project.add_block_look(BlockLook.from_dict(ld))
        for sd in data.get("shaders", []):
            project.add_shader(Shader.from_dict(sd))
        if data.get("color_filter"):
            project.color_filter = ColorFilter.from_dict(data["color_filter"])
        config_data = data.get("config")
        if config_data:
            project.config = ModConfig.from_dict(config_data)
        for sd in data.get("structure_pieces", []):
            project.add_structure_piece(StructurePiece.from_dict(sd))
        for sd in data.get("structure_pools", []):
            project.add_structure_pool(StructurePool.from_dict(sd))
        for sd in data.get("processor_lists", []):
            project.add_processor_list(ProcessorList.from_dict(sd))
        for sd in data.get("structures", []):
            project.add_structure(Structure.from_dict(sd))
        if data.get("terrain"):
            project.terrain = Terrain.from_dict(data["terrain"])
        return project

    def __repr__(self) -> str:
        return (
            f"ModProject({self.mod_id!r}, blocks={len(self.blocks)}, "
            f"items={len(self.items)}, entities={len(self.entities)}, "
            f"recipes={len(self.recipes)})"
        )
