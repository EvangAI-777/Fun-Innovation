package mcstudio.export

import mcstudio.codegen.*
import mcstudio.model.*

// 26.4.1 comes once a Quilt Loader stands in for Fabric Loader 0.20, which Fabric API needs there (0.30.2 is a 0.19.5)
internal val QUILT: Pins = mapOf(
    "1.21.11" to mapOf("fabric_api" to "0.141.7+1.21.11", "loader" to "0.30.2", "loom" to "1.15.1"),
    "1.21.4" to mapOf("fabric_api" to "0.119.4+1.21.4", "loader" to "0.29.2", "loom" to "1.11.1"),
    "1.21.3" to mapOf("fabric_api" to "0.114.1+1.21.3", "loader" to "0.29.2", "loom" to "1.11.1"),
    "1.20.4" to mapOf("qfapi" to "9.0.0-alpha.8+0.97.0-1.20.4", "loader" to "0.29.2", "loom" to "1.11.1"),
)

/**
 * A complete Quilt Loom Gradle project.
 *
 * The code is the Fabric exporter's. What differs is the Gradle plugin, the loader, quilt.mod.json and an
 * initializer that knows its Quilt ModContainer.
 *
 * Where Quilt's own library (QSL) has a version for the Minecraft version, the mod is built on that, together with Quilted
 * Fabric API, which is Fabric's API made out of QSL. For the others it's Fabric API itself, which runs on Quilt Loader. A new
 * QSL only needs a `qfapi` line above.
 */
class QuiltExporter(project: ModProject, files: Files) : FabricExporter(project, files, "quilt", QUILT) {
    override val loomPlugin = "org.quiltmc.loom"
    override val loaderArtifact = "org.quiltmc:quilt-loader"
    override val mavens = listOf("https://maven.quiltmc.org/repository/release/", "https://maven.fabricmc.net/")

    /** Whether Quilt has its own library for this Minecraft version. */
    private val ownLibrary get() = "qfapi" in pins

    override fun apiArtifact(): String =
        if (ownLibrary) "org.quiltmc.quilted-fabric-api:quilted-fabric-api:${pins["qfapi"]}" else super.apiArtifact()

    override fun namedCode(): String =
        """
// Tells Quilt which code belongs to the mod
loom {
    mods {
        register('$modId') {
            sourceSet 'main'
        }
    }
}
"""

    override fun entrypoints() = super.entrypoints().mapKeys { (name, _) -> if (name == "main" && ownLibrary) "init" else name }

    override fun writeMetadata() {
        val metadata = mapOf(
            "name" to project.name, "description" to project.description, "contributors" to project.authors.associate { it to "Owner" },
            // As plain text Quilt only takes SPDX identifiers, and "All Rights Reserved" isn't one
            "license" to mapOf("name" to project.license, "id" to project.license, "url" to "", "description" to ""),
        )
        val depends = listOfNotNull(
            "quilt_loader" to ">=${pins["loader"]}", (if (ownLibrary) "quilted_fabric_api" else "fabric-api") to "*",
            if (ownLibrary) "quilt_base" to "*" else null, "minecraft" to "~${project.mcVersion}", "java" to ">=${mc.java}",
        )
        files.json("$resources/quilt.mod.json", mapOf(
            "schema_version" to 1,
            "quilt_loader" to mapOf(
                "group" to "com.$modId", "id" to modId, "version" to project.version, "metadata" to metadata,
                "intermediate_mappings" to "net.fabricmc:intermediary", "entrypoints" to entrypoints(),
                "depends" to depends.map { (id, versions) -> mapOf("id" to id, "versions" to versions) },
            ),
        ))
    }

    override fun writeModClass() {
        val w = writer("org.quiltmc.loader.api.ModContainer")
        modClass(w, "public class $cls implements ModInitializer") {
            w.annotation("Override")
            if (ownLibrary) {
                w.addImport("org.quiltmc.qsl.base.api.entrypoint.ModInitializer")
                w.block("public void onInitialize(ModContainer mod)") { writeStartup(w) }
            } else {
                w.addImport("net.fabricmc.api.ModInitializer", "org.quiltmc.loader.api.QuiltLoader")
                w.block("public void onInitialize()") { w.line("onInitialize(QuiltLoader.getModContainer(MOD_ID).orElseThrow());") }
                w.line()
                w.block("private void onInitialize(ModContainer mod)") { writeStartup(w) }
            }
        }
        writeJava(cls, w.build())
    }

    override fun writeConfigReload(w: JavaWriter) {
        if (!ownLibrary) return super.writeConfigReload(w)
        w.addImport("org.quiltmc.qsl.resource.loader.api.ResourceLoaderEvents")
        w.line("ResourceLoaderEvents.END_DATA_PACK_RELOAD.register(context -> ${cls}Config.load());")
    }
}

