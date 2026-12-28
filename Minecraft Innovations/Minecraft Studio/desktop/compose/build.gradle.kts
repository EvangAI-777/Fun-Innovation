plugins {
    kotlin("jvm")
    kotlin("plugin.compose")
    id("org.jetbrains.compose")
    application
}

dependencies {
    implementation(project(":shared"))
    implementation(compose.desktop.currentOs)
}

application {
    mainClass = "mcstudio.desktop.compose.MainKt"
}

/** The finished app for the computer this runs on, with its own Java inside. */
val packageApp by tasks.registering(Exec::class) {
    dependsOn(tasks.installDist)
    val out = layout.buildDirectory.dir("app").get().asFile
    val lib = layout.buildDirectory.dir("install/${project.name}/lib").get().asFile
    doFirst { out.deleteRecursively() }
    commandLine(
        File(System.getProperty("java.home"), "bin/jpackage").path, "--type", "app-image", "--dest", out.path, "--name", "StudioCompose",
        "--input", lib.path, "--main-jar", "${project.name}-$version.jar", "--main-class", application.mainClass.get(),
        "--add-modules", "java.desktop,jdk.unsupported", "--jlink-options", "--strip-debug --no-header-files --no-man-pages",
    )
}
