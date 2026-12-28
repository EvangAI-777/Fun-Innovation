"""What an exported mod tells about its own settings, so that whoever runs a server can change them with the Studio."""

from __future__ import annotations

from mcstudio.model.config import ModConfig

# In META-INF, because Forge would take any other folder that two mods share for a clash
FOLDER = "META-INF/mcstudio"
SPEC_LOADERS = ("forge", "neoforge")  # they keep their settings in TOML files. All others use JSON


def settings_path(mod_id: str) -> str:
    return f"{FOLDER}/{mod_id}.settings.json"


def config_file(mod_id: str, loader: str) -> str:
    """The name of the mod's file in the config folder."""
    return f"{mod_id}-common.toml" if loader in SPEC_LOADERS else f"{mod_id}.json"


def settings_info(mod_id: str, name: str, loader: str, config: ModConfig) -> dict:
    return {"mod_id": mod_id, "name": name, "file": config_file(mod_id, loader), "config": config.to_dict()}
