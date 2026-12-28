"""Data Pack exporter -- generates a vanilla Minecraft data pack (no modloader)."""

from __future__ import annotations

from pathlib import Path

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.worldgen import generate_worldgen_files
from mcstudio.model.project import ModProject
from .base import Exporter, _register


@_register
class DataPackExporter(Exporter):
    def loader_name(self) -> str:
        return "datapack"

    def export(self, project: ModProject, output_dir: Path) -> Path:
        root = output_dir / f"{project.mod_id}-datapack"
        version = McVersion(project.mc_version)
        self._write_json(root / "pack.mcmeta", {
            "pack": {
                **version.pack_formats(version.data_pack_format),
                "description": project.description or f"{project.name} data pack",
            }
        })
        self._write_data(root / "data", project, version)
        for path, data in generate_worldgen_files(project, version).items():
            self._write_json(root / "data" / project.mod_id / path, data)
        return root
