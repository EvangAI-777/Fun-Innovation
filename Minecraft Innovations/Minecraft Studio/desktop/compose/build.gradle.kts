plugins {
    kotlin("jvm")
    kotlin("plugin.compose")
    id("org.jetbrains.compose")
    application
}

dependencies {
    implementation(project(":shared"))
    val system = System.getProperty("os.name").lowercase()
    val name = if ("win" in system) "windows" else if ("mac" in system) "macos" else "linux"
    val chip = if (System.getProperty("os.arch") in setOf("aarch64", "arm64")) "arm64" else "x64"
    implementation("org.jetbrains.compose.desktop:desktop-jvm-$name-$chip:1.13.0")  // the same version as the plugin
}

application {
    mainClass = "mcstudio.desktop.compose.MainKt"
}

/** The finished app for the computer this runs on, with its own Java inside. */
tasks.register<Exec>("packageApp") {
    val jars = files(tasks.jar, configurations.runtimeClasspath)
    inputs.files(jars)
    val out = layout.buildDirectory.dir("app").get().asFile
    val lib = layout.buildDirectory.dir("jars").get().asFile
    doFirst {
        out.deleteRecursively()
        lib.deleteRecursively()
        // Compose has two different files called runtime-saveable-desktop, and the app needs both
        for (jar in jars) jar.copyTo(generateSequence(lib.resolve(jar.name)) { it.resolveSibling("also-${it.name}") }.first { !it.exists() })
    }
    commandLine(
        File(System.getProperty("java.home"), "bin/jpackage").path, "--type", "app-image", "--dest", out.path, "--name", "StudioCompose",
        "--input", lib.path, "--main-jar", "${project.name}-$version.jar", "--main-class", application.mainClass.get(),
        "--add-modules", "java.desktop,jdk.unsupported", "--jlink-options", "--strip-debug --no-header-files --no-man-pages",
    )
}
