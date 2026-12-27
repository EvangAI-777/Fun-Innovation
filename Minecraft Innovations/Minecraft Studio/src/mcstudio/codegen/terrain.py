"""Terrain data files: density functions, noises and noise settings."""

from __future__ import annotations

from mcstudio.model.terrain import DensityNode, NodeKind, Terrain

# Minecraft's own names, where they differ from the Studio's
_TYPES = {NodeKind.MULTIPLY: "mul", NodeKind.Y_GRADIENT: "y_clamped_gradient", NodeKind.BLEND: "blend_density"}


def terrain_files(terrain: Terrain, mod_id: str, full_block) -> dict[str, dict]:
    """Every file of the terrain, by its path under ``data/<mod_id>/worldgen/``. ``full_block`` completes block IDs."""
    used = terrain.used_by(terrain.output)
    files = {f"density_function/{name}.json": _function(terrain, terrain.get_node(name), mod_id) for name in used}
    for noise in terrain.noises:
        files[f"noise/{noise.noise_id}.json"] = {"firstOctave": noise.first_octave, "amplitudes": noise.amplitudes}
    files[f"noise_settings/{mod_id}.json"] = _noise_settings(terrain, mod_id, full_block)
    return files


def _reference(value: str | float | int, mod_id: str) -> str | float | int:
    return f"{mod_id}:{value}" if isinstance(value, str) else value


def _function(terrain: Terrain, node: DensityNode, mod_id: str) -> dict:
    kind = node.kind
    data: dict = {"type": f"minecraft:{_TYPES.get(kind, kind.value)}"}
    inputs = [_reference(node.input(name), mod_id) for name in kind.inputs]
    if kind == NodeKind.CONSTANT:
        return data | {"argument": node.setting("value")}
    if kind == NodeKind.NOISE:
        noise = node.setting("noise")
        data["noise"] = f"{mod_id}:{noise}" if terrain.get_noise(noise) else noise
        return data | {"xz_scale": node.setting("xz_scale"), "y_scale": node.setting("y_scale")}
    if kind == NodeKind.CLAMP:
        # The only one that Minecraft doesn't let refer to another file, so what it needs goes inside
        source = terrain.get_node(node.input("input")) if isinstance(node.input("input"), str) else None
        inner = _function(terrain, source, mod_id) if source else inputs[0]
        return data | {"input": inner, "min": node.setting("min"), "max": node.setting("max")}
    if kind == NodeKind.SPLINE:
        points = [{"location": at, "value": value, "derivative": slope} for at, value, slope in node.setting("points")]
        # A spline wants a function, and a plain number isn't one
        coordinate = inputs[0] if isinstance(inputs[0], str) else {"type": "minecraft:constant", "argument": inputs[0]}
        return data | {"spline": {"coordinate": coordinate, "points": points}}
    if len(inputs) == 2:
        return data | {"argument1": inputs[0], "argument2": inputs[1]}
    if inputs:
        return data | {"argument": inputs[0]}
    return data | {name: node.setting(name) for name in kind.settings}


def _noise_settings(terrain: Terrain, mod_id: str, full_block) -> dict:
    density = _reference(terrain.output, mod_id)

    def climate(noise: str) -> dict:
        return {
            "type": "minecraft:shifted_noise", "noise": f"minecraft:{noise}", "shift_x": "minecraft:shift_x", "shift_y": 0.0,
            "shift_z": "minecraft:shift_z", "xz_scale": 0.25, "y_scale": 0.0,
        }

    def block(block_id: str) -> dict:
        return {"type": "minecraft:block", "result_state": {"Name": full_block(block_id)}}

    def near_surface(add_depth: bool, then: dict) -> dict:
        return {"type": "minecraft:condition", "then_run": then, "if_true": {
            "type": "minecraft:stone_depth", "surface_type": "floor", "offset": 0, "add_surface_depth": add_depth, "secondary_depth_range": 0,
        }}

    dry = {"type": "minecraft:water", "offset": 0, "surface_depth_multiplier": 0, "add_stone_depth": False}
    return {
        "sea_level": terrain.sea_level,
        "disable_mob_generation": False,
        "aquifers_enabled": False,
        "ore_veins_enabled": False,
        "legacy_random_source": False,
        "default_block": {"Name": full_block(terrain.block)},
        "default_fluid": {"Name": terrain.fluid} | ({"Properties": {"level": "0"}} if terrain.fluid in ("minecraft:water", "minecraft:lava") else {}),
        "noise": {"min_y": -64, "height": 384, "size_horizontal": 1, "size_vertical": 2},
        "noise_router": {
            # Where biomes go stays as it is in the Overworld, so their climate values mean the same
            "temperature": climate("temperature"), "vegetation": climate("vegetation"),
            **{name: f"minecraft:overworld/{name}" for name in ("continents", "erosion", "depth", "ridges")},
            # Only every fourth block sideways and every eighth up is worked out, and the rest is filled in between
            "final_density": {
                "type": "minecraft:interpolated", "argument": {"type": "minecraft:blend_density", "argument": density},
            },
            "initial_density_without_jaggedness": density,
            **dict.fromkeys(
                ("barrier", "fluid_level_floodedness", "fluid_level_spread", "lava", "vein_toggle", "vein_ridged", "vein_gap"), 0.0),
        },
        "spawn_target": [],
        "surface_rule": {"type": "minecraft:sequence", "sequence": [
            {"type": "minecraft:condition", "then_run": block("minecraft:bedrock"), "if_true": {
                "type": "minecraft:vertical_gradient", "random_name": "minecraft:bedrock_floor",
                "true_at_and_below": {"above_bottom": 0}, "false_at_and_above": {"above_bottom": 5},
            }},
            near_surface(False, {"type": "minecraft:condition", "if_true": dry, "then_run": block(terrain.top_block)}),
            near_surface(True, block(terrain.under_block)),
        ]},
    }
