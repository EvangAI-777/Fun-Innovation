"""Resource Pack exporter -- generates a standalone Minecraft resource pack."""

from __future__ import annotations

from pathlib import Path

from mcstudio.codegen.compat import McVersion
from mcstudio.model.project import ModProject
from .base import Exporter, _register


@_register
class ResourcePackExporter(Exporter):
    def loader_name(self) -> str:
        return "resourcepack"

    def export(self, project: ModProject, output_dir: Path) -> Path:
        root = output_dir / f"{project.mod_id}-resourcepack"
        version = McVersion(project.mc_version)
        assets = root / "assets" / project.mod_id
        self._write_json(root / "pack.mcmeta", {
            "pack": {
                **version.pack_formats(version.resource_pack_format),
                "description": project.description or f"{project.name} resource pack",
            }
        })
        self._write_assets(assets, project, version)
        if not project.sounds:
            self._write_json(assets / "sounds.json", {})
        return root
