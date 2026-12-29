"""Data files for Minecraft 1.21.11 and 26.4, made from the ones for 1.21.4.

Everything else in the Studio writes the older form, and what Minecraft renamed since then is all in here. Minecraft
skips names it doesn't know without a word, so ``tests/try_packs.py`` looks at what the game does with these files.
"""

from __future__ import annotations

from collections.abc import Callable

from mcstudio.codegen.compat import McVersion

# These only kept a value for later. Minecraft works out by itself how, except that one of them also looks at height 0
_CACHES = ("cache_once", "cache_2d")
_ONE_INPUT = ("abs", "square", "cube", "half_negative", "quarter_negative", "squeeze", "blend_density")
_TWO_INPUTS = ("add", "mul", "min", "max")


def worldgen_files(files: dict[str, dict], version: McVersion) -> dict[str, dict]:
    """The same files, by the same kind of path, as this version wants them."""
    if not version.at_least("1.21.11"):
        return files
    changes: dict[str, Callable[[dict], object]] = {"worldgen/biome/": _biome}
    if not version.at_least("26.4"):
        return {path: _changed(path, data, changes | {"worldgen/noise_settings/": _surface_level}) for path, data in files.items()}
    changes = {
        "worldgen/biome/": lambda data: _biome_spawns(_biome(data)),
        "worldgen/configured_feature/": lambda data: _feature(data)[0],
        "worldgen/placed_feature/": _placed, "worldgen/processor_list/": _states,
        "worldgen/density_function/": _density, "worldgen/noise/": _noise, "worldgen/noise_settings/": _noise_settings,
    }
    done = {}
    for path, data in files.items():
        changed = _changed(path, data, changes)
        if path.startswith("worldgen/placed_feature/"):
            # A patch isn't a feature of its own any more, but one block that is placed many times
            feature = files.get(path.replace("placed_feature", "configured_feature"))
            changed["placement"] += _feature(feature)[1] if feature else []
        done[path.replace("worldgen/configured_feature/", "worldgen/feature/")] = changed
    return done


def _changed(path: str, data: dict, changes: dict[str, Callable[[dict], object]]):
    return next((change(data) for start, change in changes.items() if path.startswith(start)), data)


# --- Blocks ---


def _state(state: dict) -> str | dict:
    """``{"Name": ...}`` is only the name now, or has small letters if there is more to say."""
    if properties := state.get("Properties"):
        return {"id": state["Name"], "properties": properties}
    return state["Name"]


def _provider(provider: dict) -> dict:
    """Something that picks a block. Ours always pick the same one."""
    state = _state(provider["state"])
    return {"id": state} if isinstance(state, str) else state


def _states(data):
    """Everything that ``data`` has, with every block in the new form."""
    if isinstance(data, list):
        return [_states(d) for d in data]
    if not isinstance(data, dict):
        return data
    if data.get("type") == "minecraft:simple_state_provider":
        return _provider(data)
    if "Name" in data:
        return _state(data)
    return {key: _states(value) for key, value in data.items()}


# --- Biomes and features ---


def _biome(data: dict) -> dict:
    """The colors of the air moved from ``effects`` to ``attributes``, and colors are text."""
    effects = {key: f"#{value:06x}" if key.endswith("_color") else value for key, value in data["effects"].items()}
    attributes = {f"minecraft:visual/{name}": effects.pop(name) for name in ("sky_color", "fog_color", "water_fog_color") if name in effects}
    return {**data, "attributes": attributes, "effects": effects}


def _biome_spawns(data: dict) -> dict:
    data = dict(data)
    spawns = {"spawn_costs": data.pop("spawn_costs"), "spawns_by_category": data.pop("spawners")}
    data["attributes"] = data["attributes"] | {"minecraft:gameplay/natural_mob_spawns": {"modifier": "overlay", "argument": spawns}}
    return data


def group_size(least: int, most: int) -> int | dict:
    """How many of a mob come at once, for 26.4."""
    return least if least == most else {"type": "minecraft:uniform", "min_inclusive": least, "max_inclusive": most}


def _feature(data: dict) -> tuple[dict, list[dict]]:
    """A feature, and what a place for it has to say in addition."""
    kind, config = data["type"].removeprefix("minecraft:"), _states(data["config"])
    if kind in ("flower", "random_patch"):
        inner = config["feature"]

        def around(spread: int) -> dict:
            return {"type": "minecraft:trapezoid", "min": -spread, "max": spread, "plateau": 0}

        return {"type": inner["feature"]["type"], **inner["feature"]["config"]}, [
            {"type": "minecraft:count", "count": config["tries"]},
            {"type": "minecraft:offset", "x": around(config["xz_spread"]), "y": around(config["y_spread"]), "z": around(config["xz_spread"])},
            *inner["placement"],
        ]
    if kind == "tree":
        del config["force_dirt"]
        # The same dirt as before, and only where there is none yet
        del config["dirt_provider"]
        config["below_trunk_provider"] = "minecraft:soil_beneath_tree"
    if kind == "lake":
        def everything_but(tag: str) -> dict:
            return {"type": "minecraft:not", "predicate": {"type": "minecraft:matching_block_tag", "tag": f"minecraft:{tag}"}}

        config |= {
            "can_place_feature": {"type": "minecraft:true"},
            "can_replace_with_air_or_fluid": everything_but("features_cannot_replace"),
            "can_replace_with_barrier": everything_but("lava_pool_stone_cannot_replace"),
        }
        # Its middle goes where its corner went before. Without this, only a third as many lakes find a good place
        return {"type": data["type"], **config}, [{"type": "minecraft:offset", "x": 8, "y": 0, "z": 8}]
    if kind == "spring_feature":
        fluid = config["state"]["id"] if isinstance(config["state"], dict) else config["state"]
        config["state"] = {"id": fluid, "properties": {"level": "8", "source": "true"}}
    if kind == "disk":
        config["state_provider"] = config["state_provider"]["fallback"]
    if kind == "vegetation_patch":
        config["vegetation_feature"] = {"feature": {"type": "minecraft:no_op"}, "placement": []}
    return {"type": data["type"], **config}, []


def _placed(data: dict) -> dict:
    placement = []
    for modifier in _states(data["placement"]):
        if modifier["type"] == "minecraft:random_offset":
            sideways, up = modifier["xz_spread"], modifier["y_spread"]
            modifier = {"type": "minecraft:offset", "x": sideways, "y": up, "z": sideways}
        placement.append(modifier)
    return {**data, "placement": placement}


# --- Terrain ---


def _density(data):
    """A density function, with everything inside it."""
    if not isinstance(data, dict):
        return data
    kind = data["type"].removeprefix("minecraft:")
    if kind == "constant":
        return data["argument"]
    if kind in _CACHES:
        return {"type": "minecraft:cache", "input": _density(data["argument"])}
    if kind == "flat_cache":
        at_zero = {"type": "minecraft:slice", "axis": "y", "coordinate": 0, "input": _density(data["argument"])}
        return {"type": "minecraft:cache", "input": at_zero}
    if kind == "interpolated":
        sizes = {axis: {"cell_size": size, "mode": "interpolate_linear"} for axis, size in (("x", 4), ("y", 8), ("z", 4))}
        return {"type": "minecraft:upscale", "input": _density(data["argument"]), **sizes}
    if kind == "y_clamped_gradient":
        return {
            "type": "minecraft:gradient", "axis": "y", "from_coordinate": data["from_y"], "to_coordinate": data["to_y"],
            "from_value": data["from_value"], "to_value": data["to_value"],
        }
    if kind in _ONE_INPUT:
        return {"type": data["type"], "input": _density(data["argument"])}
    if kind in _TWO_INPUTS:
        return {"type": data["type"], "left": _density(data["argument1"]), "right": _density(data["argument2"])}
    if kind == "clamp":
        return {**data, "input": _density(data["input"])}
    if kind == "spline":
        return {**data, "spline": {**data["spline"], "coordinate": _density(data["spline"]["coordinate"])}}
    return data


def _noise(data: dict) -> dict:
    return {
        "base_octave": data["firstOctave"], "octave_count": len(data["amplitudes"]), "amplitude_modifiers": data["amplitudes"],
        "normalize": "legacy",  # as strong as it always was
    }


def _top_of(density, add: Callable[[float, object], dict]) -> dict:
    """The height of the ground, for the places that only need it roughly."""
    return {
        "type": "minecraft:find_top_surface", "density": add(-0.390625, density),
        "lower_bound": -64, "upper_bound": 320.0, "cell_height": 8,
    }


def _surface_level(data: dict) -> dict:
    router = dict(data["noise_router"])
    density = router.pop("initial_density_without_jaggedness")
    router["preliminary_surface_level"] = _top_of(density, lambda a, b: {"type": "minecraft:add", "argument1": a, "argument2": b})
    return {**data, "noise_router": router}


def _noise_settings(data: dict) -> dict:
    router = data["noise_router"]
    surface = _top_of(
        router["initial_density_without_jaggedness"], lambda a, b: {"type": "minecraft:add", "left": a, "right": b},
    )
    return {
        "sea_level": data["sea_level"],
        "disable_mob_generation": data["disable_mob_generation"],
        "legacy_random_source": data["legacy_random_source"],
        "default_fluid": data["default_fluid"]["Name"],
        "noise": {key: data["noise"][key] for key in ("min_y", "height")},
        "noise_router": {
            **{name: f"minecraft:overworld/{name}" for name in ("temperature", "vegetation", "continents", "erosion", "depth", "ridges")},
            # Structures used to dig their place in the ground without being asked
            "final_density": {"type": "minecraft:add", "left": _density(router["final_density"]), "right": {"type": "minecraft:beardifier"}},
            "chunk_surface_level": {
                "type": "minecraft:upscale", "input": surface,
                **{axis: {"cell_size": size, "mode": "interpolate_linear"} for axis, size in (("x", 16), ("y", 1), ("z", 16))},
            },
        },
        "spawn_target": data["spawn_target"],
        # The block that everything is made of comes last
        "material_rule": {"type": "minecraft:sequence", "sequence": [
            *_states(data["surface_rule"]["sequence"]), {"type": "minecraft:block", "result_state": _state(data["default_block"])},
        ]},
    }


# --- Loot ---


def loot_table(data: dict, version: McVersion) -> dict:
    """``conditions`` is one ``condition`` now, ``functions`` are a ``modifier``, and both have a ``type``."""
    if not version.at_least("26.4"):
        return data
    return _loot(data, loot_knows(data["type"]))


def loot_knows(table_type: str) -> set[str]:
    """What Minecraft can tell a table of this type, among the things that ours ask for."""
    name = table_type.removeprefix("minecraft:")
    if name == "generic":
        return {"killer", "player", "tool", "block_entity"}
    if name == "entity":
        return {"killer", "player"}
    if name in ("block", "block_interact", "advancement_location"):
        return {"tool", "block_entity"}
    if name in ("enchanted_damage", "container_process"):
        return {"killer"} if name == "enchanted_damage" else {"block_entity"}
    return {"tool"} if name in ("fishing", "archaeology", "shearing", "vault", "enchanted_item", "entity_interact") else set()


# Since 26.4 a world doesn't start when a table asks for something it can't know. Before, these did nothing or were never true
LOOT_NEEDS = {
    "match_tool": "tool", "killed_by_player": "player", "random_chance_with_enchanted_bonus": "killer",
    "apply_bonus": "tool", "copy_name": "block_entity", "enchanted_count_increase": "killer",
}


def _loot(data, knows: set[str]):
    if isinstance(data, list):
        return [_loot(d, knows) for d in data]
    if not isinstance(data, dict):
        return data
    done = {}
    for key, value in data.items():
        if key == "conditions":
            terms = _loot(value, knows)
            if terms:
                done["condition"] = terms[0] if len(terms) == 1 else {"type": "minecraft:all_of", "terms": terms}
        elif key == "functions":
            if kept := [f for f in value if LOOT_NEEDS.get(f["function"].removeprefix("minecraft:")) in knows | {None}]:
                done["modifier"] = _loot(kept, knows)
        elif key == "condition" and LOOT_NEEDS.get(value.removeprefix("minecraft:")) not in knows | {None}:
            # Without a killer there's no looting either, and that leaves the plain chance
            return {"type": "minecraft:random_chance", "chance": data.get("unenchanted_chance", 0.0)}
        elif key in ("condition", "function"):
            done["type"] = value
        else:
            done[key] = _loot(value, knows)
    if done.get("type") == "minecraft:exploration_map" and not done["destination"].startswith("#"):
        done["destination"] = f"#{done['destination']}"
    if done.get("type") == "minecraft:item" and done["name"] in ("map", "minecraft:map"):
        _real_map(done)
    if done.get("type") == "minecraft:tag" and "name" in done:
        done["items"] = f"#{done.pop('name')}"
    return done


def _real_map(entry: dict) -> None:
    """Since 26.3 an exploration map is a filled map from the start. If there's nothing to find, it's an empty one, as before."""
    modifiers = entry.get("modifier", [])
    at = next((i for i, m in enumerate(modifiers) if m["type"] == "minecraft:exploration_map"), None)
    if at is not None:
        entry["name"] = "minecraft:filled_map"
        modifiers.insert(at + 1, {
            "type": "minecraft:filtered", "item_filter": {"predicates": {"minecraft:map_id": {}}},
            "on_fail": {"type": "minecraft:set_item", "item": "minecraft:map"},
        })
