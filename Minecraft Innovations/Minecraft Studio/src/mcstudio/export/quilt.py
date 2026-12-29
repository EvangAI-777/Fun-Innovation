"""Quilt mod project exporter -- generates a complete Quilt Loom Gradle project.

The code is the Fabric exporter's. What differs is the Gradle plugin, the loader, quilt.mod.json and an
initializer that knows its Quilt ModContainer.

Where Quilt's own library (QSL) has a version for the Minecraft version, the mod is built on that, together with Quilted
Fabric API, which is Fabric's API made out of QSL. For the others it's Fabric API itself, which runs on Quilt Loader. A new
QSL only needs a ``qfapi`` line below.
"""

from __future__ import annotations

from .base import _register
from .fabric import FabricExporter

# Quilt Loom 1.15.1 looks at the number of LWJGL to see whether an old Minecraft needs a newer one, and trips over the
# "3.4.3-mojang" that Minecraft 26.4 has. Its other steps are all still there
_LIBRARY_STEPS = """
// All of Quilt Loom's own steps except LWJGL3Upgrade, which can't read Minecraft's "3.4.3-mojang" and isn't needed here
def loomLibrary = 'net.fabricmc.loom.configuration.providers.minecraft.library.'
def loomLibraryStep = loom.class.classLoader.loadClass(loomLibrary + 'LibraryProcessorManager$LibraryProcessorFactory')
loom.libraryProcessors = ['ArmNatives', 'RiscVNatives', 'LegacyASM', 'LoomNativeSupport', 'LWJGL2Maven', 'ObjcBridgeUpgrade', 'RuntimeLog4j'].collect { name ->
    def step = loom.class.classLoader.loadClass(loomLibrary + 'processors.' + name + 'LibraryProcessor')
    return { platform, context -> step.newInstance(platform, context) }.asType(loomLibraryStep)
}
"""


@_register
class QuiltExporter(FabricExporter):
    versions = {
        "26.4.1": {"fabric_api": "0.170.1+26.4.1", "loader": "0.30.2", "loom": "1.15.1"},
        "1.21.11": {"fabric_api": "0.141.7+1.21.11", "loader": "0.30.2", "loom": "1.15.1"},
        "1.21.4": {"fabric_api": "0.119.4+1.21.4", "loader": "0.29.2", "loom": "1.11.1"},
        "1.21.3": {"fabric_api": "0.114.1+1.21.3", "loader": "0.29.2", "loom": "1.11.1"},
        "1.20.4": {"qfapi": "9.0.0-alpha.8+0.97.0-1.20.4", "loader": "0.29.2", "loom": "1.11.1"},
    }

    loom_plugin = "org.quiltmc.loom"
    named_loom_plugin = "org.quiltmc.loom.no_remap"
    loader_artifact = "org.quiltmc:quilt-loader"
    mavens = ["https://maven.quiltmc.org/repository/release/", "https://maven.fabricmc.net/"]

    def loader_name(self) -> str:
        return "quilt"

    @property
    def _own_library(self) -> bool:
        """Whether Quilt has its own library for this Minecraft version."""
        return "qfapi" in self.pins

    def _build_gradle(self) -> str:
        return super()._build_gradle() + (_LIBRARY_STEPS if self.mc.newest else "")

    def _api_artifact(self) -> str:
        if self._own_library:
            return f"org.quiltmc.quilted-fabric-api:quilted-fabric-api:{self.pins['qfapi']}"
        return super()._api_artifact()

    def _entrypoints(self) -> dict[str, list[str]]:
        points = super()._entrypoints()
        if self._own_library:
            points = {"init" if name == "main" else name: classes for name, classes in points.items()}
        return points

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
                    {"id": "quilted_fabric_api" if self._own_library else "fabric-api", "versions": "*"},
                    *([{"id": "quilt_base", "versions": "*"}] if self._own_library else []),
                    {"id": "minecraft", "versions": f"~{project.mc_version}"},
                    {"id": "java", "versions": f">={self.mc.java}"},
                ],
            },
        })

    def _write_mod_class(self) -> None:
        if self._own_library:
            w = self._writer("org.quiltmc.loader.api.ModContainer", "org.quiltmc.qsl.base.api.entrypoint.ModInitializer")
            self._start_mod_class(w, f"public class {self.cls} implements ModInitializer")
            w.annotation("Override")
            w.open_block("public void onInitialize(ModContainer mod)")
            self._write_startup(w)
            w.close_block()
            w.close_block()
            self._write_java(self.cls, w.build())
            return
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

    def _write_config_reload(self, w) -> None:
        if not self._own_library:
            return super()._write_config_reload(w)
        w.add_import("org.quiltmc.qsl.resource.loader.api.ResourceLoaderEvents")
        w.line(f"ResourceLoaderEvents.END_DATA_PACK_RELOAD.register(context -> {self.cls}Config.load());")
