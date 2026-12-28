"""World generation: biome, feature and dimension JSON, and Fabric's biome modifications."""

from __future__ import annotations

from dataclasses import replace

from mcstudio.codegen.compat import DEFAULT_VERSION, McVersion
from mcstudio.codegen.java import JavaWriter, to_pascal_case
from mcstudio.codegen.newer import worldgen_files
from mcstudio.codegen.terrain import terrain_files
from mcstudio.model.project import ModProject
from mcstudio.model.worldgen import Biome, FeatureType, HeightRangeType, PlacedFeature, PlacementConfig

# GenerationStep.Decoration, in the order a biome lists its features
_STEPS = [
    "RAW_GENERATION", "LAKES", "LOCAL_MODIFICATIONS", "UNDERGROUND_STRUCTURES", "SURFACE_STRUCTURES",
    "STRONGHOLDS", "UNDERGROUND_ORES", "UNDERGROUND_DECORATION", "FLUID_SPRINGS", "VEGETAL_DECORATION",
    "TOP_LAYER_MODIFICATION",
]

_FEATURE_STEPS = {
    FeatureType.ORE: "UNDERGROUND_ORES",
    FeatureType.TREE: "VEGETAL_DECORATION",
    FeatureType.FLOWER: "VEGETAL_DECORATION",
    FeatureType.VEGETATION_PATCH: "VEGETAL_DECORATION",
    FeatureType.RANDOM_PATCH: "VEGETAL_DECORATION",
    FeatureType.LAKE: "LAKES",
    FeatureType.SPRING: "FLUID_SPRINGS",
    FeatureType.GEODE: "LOCAL_MODIFICATIONS",
    FeatureType.FOSSIL: "UNDERGROUND_STRUCTURES",
    FeatureType.DISK: "UNDERGROUND_ORES",
    FeatureType.ICEBERG: "LOCAL_MODIFICATIONS",
}

# Features that sit on the surface unless they are given a height range of their own
_SURFACE_FEATURES = {
    FeatureType.TREE, FeatureType.FLOWER, FeatureType.VEGETATION_PATCH, FeatureType.RANDOM_PATCH,
    FeatureType.LAKE, FeatureType.DISK, FeatureType.ICEBERG,
}

_FLUIDS = {"minecraft:water", "minecraft:lava"}


# The other logs are nether stems, which have no leaves
_LEAFY_WOODS = {"oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "pale_oak"}


def generate_biome_json(biome: Biome, mod_id: str, version: McVersion = DEFAULT_VERSION) -> dict:
    """Generate a Minecraft biome JSON. Each loader adds the mod's mobs to it, as it does for vanilla biomes."""

    def hex_to_int(color: str) -> int:
        try:
            return int(color.lstrip("#"), 16)
        except ValueError:
            raise ValueError(f"{color!r} isn't a color. Colors look like #78A7FF") from None

    effects: dict = {
        "sky_color": hex_to_int(biome.sky_color),
        "fog_color": hex_to_int(biome.fog_color),
        "water_color": hex_to_int(biome.water_color),
        "water_fog_color": hex_to_int(biome.water_fog_color),
    }
    if biome.grass_color:
        effects["grass_color"] = hex_to_int(biome.grass_color)
    if biome.foliage_color:
        effects["foliage_color"] = hex_to_int(biome.foliage_color)

    return {
        "has_precipitation": biome.humidity > 0,
        "temperature": biome.temperature,
        "downfall": biome.humidity,
        "effects": effects,
        "spawners": {},
        "spawn_costs": biome.spawn_costs,
        "carvers": [] if version.at_least("1.21.2") else {},
        "features": [
            [f"{mod_id}:{f.feature_id}" for f in biome.features if _feature_to_generation_step(f.feature_type) == step]
            for step in _STEPS
        ],
    }


def _climate_points(biomes: list[Biome]) -> list[dict[str, float]]:
    """Where each biome sits among the climate noises.

    When two biomes share a point the game only ever picks one, so later ones move aside in weirdness.
    """
    names = ("temperature", "humidity", "continentalness", "erosion", "depth", "weirdness")
    points: list[dict[str, float]] = []
    for biome in biomes:
        point = {name: max(-2.0, min(2.0, getattr(biome, name))) for name in names}
        start, tries = point["weirdness"], 0
        while point in points:
            tries += 1
            # 0.2 up, 0.2 down, 0.4 up and so on, then in finer steps once those are used up
            step = 0.2 / (1 + tries // 40)
            shift = step * ((tries % 40 + 1) // 2) * (1 if tries % 2 else -1)
            point["weirdness"] = round(max(-2.0, min(2.0, start + shift)), 4)
        points.append(point)
    return points


def generate_dimension_json(biomes: list[Biome], mod_id: str, settings: str = "minecraft:overworld") -> dict:
    """An overworld-like dimension made of the mod's biomes, laid out by their climate values.

    A biome only generates where a dimension uses it. This is that place: ``/execute in <mod>:<mod>``.
    """

    return {
        "type": "minecraft:overworld",
        "generator": {
            "type": "minecraft:noise",
            "settings": settings,
            "biome_source": {
                "type": "minecraft:multi_noise",
                "biomes": [
                    {
                        "biome": f"{mod_id}:{b.biome_id}",
                        "parameters": {**point, "offset": 0.0},
                    }
                    for b, point in zip(biomes, _climate_points(biomes))
                ],
            },
        },
    }


def _provider(block: str, **properties: str) -> dict:
    state: dict = {"Name": block}
    if properties:
        state["Properties"] = properties
    return {"type": "minecraft:simple_state_provider", "state": state}


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _patch_config(feature: PlacedFeature, version: McVersion) -> dict:
    return {
        "tries": max(1, feature.size),
        "xz_spread": 7,
        "y_spread": 3,
        "feature": {
            "feature": {"type": "minecraft:simple_block", "config": {"to_place": _provider(feature.block)}},
            "placement": [{
                "type": "minecraft:block_predicate_filter",
                "predicate": {"type": "minecraft:matching_blocks", "blocks": "minecraft:air"},
            }],
        },
    }


def _full_id(block: str) -> str:
    return block if ":" in block else f"minecraft:{block}"


def _ore_config(feature: PlacedFeature, version: McVersion) -> dict:
    return {
        "size": _clamp(feature.size, 0, 64),
        "discard_chance_on_air_exposure": 0.0,
        "targets": [
            {
                "target": {"predicate_type": "minecraft:tag_match", "tag": f"minecraft:{tag}"},
                "state": {"Name": feature.block},
            }
            for tag in ("stone_ore_replaceables", "deepslate_ore_replaceables")
        ],
    }


def _tree_config(feature: PlacedFeature, version: McVersion) -> dict:
    """``block`` is the trunk. A log or wood block gets its own leaves, any other block gets oak leaves."""
    wood = feature.block.removeprefix("minecraft:").removeprefix("stripped_").removesuffix("_log").removesuffix("_wood")
    leaves = f"minecraft:{wood if wood in _LEAFY_WOODS else 'oak'}_leaves"
    return {
        "trunk_provider": _provider(feature.block),
        "trunk_placer": {
            "type": "minecraft:straight_trunk_placer",
            "base_height": _clamp(feature.size, 4, 32), "height_rand_a": 2, "height_rand_b": 0,
        },
        "foliage_provider": _provider(leaves),
        "foliage_placer": {"type": "minecraft:blob_foliage_placer", "radius": 2, "offset": 0, "height": 3},
        "dirt_provider": _provider("minecraft:dirt"),
        "minimum_size": {"type": "minecraft:two_layers_feature_size", "limit": 1, "lower_size": 0, "upper_size": 1},
        "decorators": [],
        "ignore_vines": True,
        "force_dirt": False,
    }


def _vegetation_patch_config(feature: PlacedFeature, version: McVersion) -> dict:
    return {
        "surface": "floor",
        "depth": 1,
        "vertical_range": 5,
        "extra_bottom_block_chance": 0.0,
        "extra_edge_column_chance": 0.3,
        "vegetation_chance": 0.0,
        "xz_radius": _clamp(feature.size, 1, 16),
        "replaceable": "#minecraft:moss_replaceable",
        "ground_state": _provider(feature.block),
        "vegetation_feature": {"feature": {"type": "minecraft:no_op", "config": {}}, "placement": []},
    }


def _lake_config(feature: PlacedFeature, version: McVersion) -> dict:
    """``block`` is the fluid if it is one, otherwise the rim of a water lake."""
    fluid = feature.block if feature.block in _FLUIDS else "minecraft:water"
    barrier = "minecraft:stone" if feature.block in _FLUIDS else feature.block
    return {"fluid": _provider(fluid), "barrier": _provider(barrier)}


def _spring_config(feature: PlacedFeature, version: McVersion) -> dict:
    """``block`` is the fluid if it is one, otherwise the rock a water spring comes out of."""
    is_fluid = feature.block in _FLUIDS
    return {
        "state": {"Name": feature.block if is_fluid else "minecraft:water", "Properties": {"falling": "true"}},
        "requires_block_below": True,
        "rock_count": 4,
        "hole_count": 1,
        "valid_blocks": [
            "minecraft:stone", "minecraft:granite", "minecraft:diorite", "minecraft:andesite",
            "minecraft:deepslate", "minecraft:tuff", "minecraft:calcite", "minecraft:dirt",
        ] + ([] if is_fluid else [feature.block]),
    }


def _geode_config(feature: PlacedFeature, version: McVersion) -> dict:
    """``block`` is the inner layer. Only an amethyst geode grows amethyst buds."""
    amethyst = feature.block == "minecraft:amethyst_block"
    wall = _clamp(feature.size // 2 + 1, 2, 20)
    return {
        "blocks": {
            "filling_provider": _provider("minecraft:air"),
            "inner_layer_provider": _provider(feature.block),
            "alternate_inner_layer_provider": _provider("minecraft:budding_amethyst" if amethyst else feature.block),
            "middle_layer_provider": _provider("minecraft:calcite"),
            "outer_layer_provider": _provider("minecraft:smooth_basalt"),
            "inner_placements": [
                {"Name": f"minecraft:{bud}", "Properties": {"facing": "up", "waterlogged": "false"}}
                for bud in ("small_amethyst_bud", "medium_amethyst_bud", "large_amethyst_bud", "amethyst_cluster")
            ],
            "cannot_replace": "#minecraft:features_cannot_replace",
            "invalid_blocks": "#minecraft:geode_invalid_blocks",
        },
        "layers": {"filling": 1.7, "inner_layer": 2.2, "middle_layer": 3.2, "outer_layer": 4.2},
        "crack": {"generate_crack_chance": 0.95, "base_crack_size": 2.0, "crack_point_offset": 2},
        "use_potential_placements_chance": 0.35 if amethyst else 0.0,
        "use_alternate_layer0_chance": 0.083,
        "placements_require_layer0_alternate": True,
        "outer_wall_distance": version.uniform_int(wall - 1, wall),
        "distribution_points": version.uniform_int(3, 4),
        "point_offset": version.uniform_int(1, 2),
        "min_gen_offset": -16,
        "max_gen_offset": 16,
        "noise_multiplier": 0.05,
        "invalid_blocks_threshold": 1,
    }


def _fossil_config(feature: PlacedFeature, version: McVersion) -> dict:
    """Vanilla bones, with ``block`` in place of the coal ore that is scattered through them."""
    shapes = [f"minecraft:fossil/{part}_{n}" for part in ("spine", "skull") for n in range(1, 5)]
    return {
        "fossil_structures": shapes,
        "overlay_structures": [f"{s}_coal" for s in shapes],
        "fossil_processors": "minecraft:fossil_rot",
        "overlay_processors": {"processors": [
            {"processor_type": "minecraft:block_rot", "integrity": 0.1},
            {"processor_type": "minecraft:rule", "rules": [{
                "input_predicate": {"predicate_type": "minecraft:block_match", "block": "minecraft:coal_ore"},
                "location_predicate": {"predicate_type": "minecraft:always_true"},
                "output_state": {"Name": feature.block},
            }]},
        ]},
        "max_empty_corners_allowed": 4,
    }


def _disk_config(feature: PlacedFeature, version: McVersion) -> dict:
    return {
        "state_provider": {"fallback": _provider(feature.block), "rules": []},
        "target": {"type": "minecraft:matching_blocks", "blocks": ["minecraft:dirt", "minecraft:grass_block", "minecraft:sand"]},
        "radius": _clamp(feature.size, 0, 8),
        "half_height": 1,
    }


_CONFIGURED = {
    FeatureType.ORE: ("ore", _ore_config),
    FeatureType.TREE: ("tree", _tree_config),
    FeatureType.FLOWER: ("flower", _patch_config),
    FeatureType.RANDOM_PATCH: ("random_patch", _patch_config),
    FeatureType.VEGETATION_PATCH: ("vegetation_patch", _vegetation_patch_config),
    FeatureType.LAKE: ("lake", _lake_config),
    FeatureType.SPRING: ("spring_feature", _spring_config),
    FeatureType.GEODE: ("geode", _geode_config),
    FeatureType.FOSSIL: ("fossil", _fossil_config),
    FeatureType.DISK: ("disk", _disk_config),
    FeatureType.ICEBERG: ("iceberg", lambda feature, version: {"state": {"Name": feature.block}}),
}


def generate_configured_feature_json(
    feature: PlacedFeature, mod_id: str, version: McVersion = DEFAULT_VERSION,
) -> dict:
    """Generate a configured_feature JSON."""
    name, config = _CONFIGURED[feature.feature_type]
    feature = replace(feature, block=_full_id(feature.block))
    return {"type": f"minecraft:{name}", "config": config(feature, version)}


def height_choice(feature: PlacedFeature) -> tuple[int, int, int | None] | None:
    """Lowest and highest place, and the width of a trapezoid's flat top (None = all heights alike). None = the surface."""
    placement, default = feature.placement, PlacementConfig()
    default_height = all(
        getattr(placement, name) == getattr(default, name) for name in ("height_min", "height_max", "height_range_type")
    )
    if feature.feature_type in _SURFACE_FEATURES and default_height:
        return None
    low, high = placement.height_min, placement.height_max
    # A triangle is a trapezoid without its flat top
    plateau = {HeightRangeType.UNIFORM: None, HeightRangeType.TRIANGLE: 0}.get(placement.height_range_type, (high - low) // 2)
    return low, high, plateau


def chunk_width(feature: PlacedFeature) -> int:
    """How many of a chunk's 16 rows and columns a feature can start on."""
    # In a water lake Minecraft checks for frost. From the chunk's last column that check reaches a chunk
    # that isn't there yet and crashes the game, so stay off that column
    return 15 if feature.feature_type == FeatureType.LAKE and _full_id(feature.block) != "minecraft:lava" else 16


def generate_placed_feature_json(feature: PlacedFeature, mod_id: str, version: McVersion = DEFAULT_VERSION) -> dict:
    """Generate a placed_feature JSON."""
    placement = feature.placement
    modifiers: list[dict] = []
    if placement.rarity is not None:
        modifiers.append({"type": "minecraft:rarity_filter", "chance": placement.rarity})
    modifiers.append({"type": "minecraft:count", "count": placement.count})
    if (width := chunk_width(feature)) < 16:
        spread = version.uniform_int(0, width - 1)
        modifiers.append({"type": "minecraft:random_offset", "xz_spread": spread, "y_spread": 0})
    else:
        modifiers.append({"type": "minecraft:in_square"})

    choice = height_choice(feature)
    if choice is None:
        modifiers.append({"type": "minecraft:heightmap", "heightmap": "WORLD_SURFACE_WG"})
    else:
        low, high, plateau = choice
        height: dict = {
            "type": "minecraft:uniform", "min_inclusive": {"absolute": low}, "max_inclusive": {"absolute": high},
        }
        if plateau is not None:
            height |= {"type": "minecraft:trapezoid", "plateau": plateau}
        modifiers.append({"type": "minecraft:height_range", "height": height})

    if feature.feature_type == FeatureType.TREE:
        modifiers.append({
            "type": "minecraft:block_predicate_filter",
            "predicate": {"type": "minecraft:would_survive", "state": {"Name": "minecraft:oak_sapling"}},
        })
    modifiers.append({"type": "minecraft:biome"})
    return {"feature": f"{mod_id}:{feature.feature_id}", "placement": modifiers}


def generate_worldgen_files(project: ModProject, version: McVersion) -> dict[str, dict]:
    """Every worldgen JSON of a project, keyed by its path under ``data/<mod_id>/``."""
    files: dict[str, dict] = {}
    if not project.biomes:
        return files
    own_blocks = {b.block_id for b in project.blocks}
    features = {
        f.feature_id: replace(f, block=f"{project.mod_id}:{f.block}") if f.block in own_blocks else f
        for f in unique_features(project.biomes)
    }
    order = list(features)
    own_entities = {e.entity_id for e in project.entities}
    for biome in project.biomes:
        costs = {f"{project.mod_id}:{e}" if e in own_entities else e: cost for e, cost in biome.spawn_costs.items()}
        # The game refuses to start when two biomes list the same features in a different order
        in_order = [features[i] for i in sorted({f.feature_id for f in biome.features}, key=order.index)]
        files[f"worldgen/biome/{biome.biome_id}.json"] = generate_biome_json(
            replace(biome, features=in_order, spawn_costs=costs), project.mod_id, version,
        )
    for feature in features.values():
        files[f"worldgen/configured_feature/{feature.feature_id}.json"] = generate_configured_feature_json(
            feature, project.mod_id, version,
        )
        files[f"worldgen/placed_feature/{feature.feature_id}.json"] = generate_placed_feature_json(
            feature, project.mod_id, version,
        )
    settings = "minecraft:overworld"
    if project.terrain:
        settings = f"{project.mod_id}:{project.mod_id}"
        made = terrain_files(project.terrain, project.mod_id, lambda b: f"{project.mod_id}:{b}" if b in own_blocks else b)
        files |= {f"worldgen/{path}": data for path, data in made.items()}
    files[f"dimension/{project.mod_id}.json"] = generate_dimension_json(project.biomes, project.mod_id, settings)
    return worldgen_files(files, version)


def unique_features(biomes: list[Biome]) -> list[PlacedFeature]:
    """Each feature once, even when several biomes share it."""
    return list({f.feature_id: f for b in biomes for f in b.features}.values())


def generate_fabric_biome_modifications(
    biome: Biome, package: str, mod_class: str, version: McVersion = DEFAULT_VERSION,
    features: list[PlacedFeature] | None = None,
) -> str:
    """Generate Fabric BiomeModifications API calls that also add a biome's features to the Overworld."""
    w = JavaWriter()
    w.set_package(package)
    w.add_import(
        "net.fabricmc.fabric.api.biome.v1.BiomeModifications",
        "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.level.levelgen.GenerationStep",
    )

    w.line()
    w.open_block(f"public class {to_pascal_case(biome.biome_id)}BiomeFeatures")
    w.open_block("public static void register()")
    for feature in biome.features if features is None else features:
        step = _feature_to_generation_step(feature.feature_type)
        key = version.key_expr("PLACED_FEATURE", f"{mod_class}.MOD_ID", feature.feature_id)
        w.line(f"BiomeModifications.addFeature(BiomeSelectors.foundInOverworld(), GenerationStep.Decoration.{step}, {key});")
    w.close_block()
    w.close_block()
    return w.build()


def _feature_to_generation_step(feature_type: FeatureType) -> str:
    """Map feature type to GenerationStep.Decoration constant."""
    return _FEATURE_STEPS[feature_type]
