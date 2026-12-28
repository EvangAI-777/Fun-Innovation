"""Quilt mod project exporter -- generates a complete Quilt Loom Gradle project.

The code is the Fabric exporter's. What differs is the Gradle plugin, the loader, quilt.mod.json and an
initializer that knows its Quilt ModContainer. It uses Fabric API, which runs on Quilt Loader: Quilt's own
libraries (QSL) stopped at Minecraft 1.21.1.
"""

from __future__ import annotations

from .base import _register
from .fabric import FabricExporter


@_register
class QuiltExporter(FabricExporter):
    versions = {
        "1.21.4": {"fabric_api": "0.119.4+1.21.4", "loader": "0.29.2", "loom": "1.11.1"},
        "1.21.3": {"fabric_api": "0.114.1+1.21.3", "loader": "0.29.2", "loom": "1.11.1"},
        "1.20.4": {"fabric_api": "0.97.3+1.20.4", "loader": "0.29.2", "loom": "1.11.1"},
    }

    loom_plugin = "org.quiltmc.loom"
    loader_artifact = "org.quiltmc:quilt-loader"
    mavens = ["https://maven.quiltmc.org/repository/release/", "https://maven.fabricmc.net/"]

    def loader_name(self) -> str:
        return "quilt"

    def _write_metadata(self) -> None:
        project = self.project
        self._write_json(self.resources / "quilt.mod.json", {
            "schema_version": 1,
            "quilt_loader": {
                "group": f"com.{project.mod_id}",
                "id": project.mod_id,
                "version": project.version,
                "metadata": {
                    "name": project.name,
                    "description": project.description,
                    "contributors": {a: "Owner" for a in project.authors},
                    # As plain text Quilt only takes SPDX identifiers, and "All Rights Reserved" isn't one
                    "license": {"name": project.license, "id": project.license, "url": "", "description": ""},
                },
                "intermediate_mappings": "net.fabricmc:intermediary",
                "entrypoints": self._entrypoints(),
                "depends": [
                    {"id": "quilt_loader", "versions": f">={self.pins['loader']}"},
                    {"id": "fabric-api", "versions": "*"},
                    {"id": "minecraft", "versions": f"~{project.mc_version}"},
                    {"id": "java", "versions": f">={self.mc.java}"},
                ],
            },
        })

    def _write_mod_class(self) -> None:
        w = self._writer(
            "net.fabricmc.api.ModInitializer",
            "org.quiltmc.loader.api.ModContainer",
            "org.quiltmc.loader.api.QuiltLoader",
        )
        self._start_mod_class(w, f"public class {self.cls} implements ModInitializer")
        w.annotation("Override")
        w.open_block("public void onInitialize()")
        w.line("onInitialize(QuiltLoader.getModContainer(MOD_ID).orElseThrow());")
        w.close_block()
        w.line()
        w.open_block("private void onInitialize(ModContainer mod)")
        self._write_startup(w)
        w.close_block()
        w.close_block()
        self._write_java(self.cls, w.build())
