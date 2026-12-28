plugins {
    kotlin("jvm")
    application
    id("org.openjfx.javafxplugin")
}

javafx {
    version = "21.0.9"
    modules = listOf("javafx.controls", "javafx.swing")
}

dependencies {
    implementation(project(":shared"))
}

application {
    mainClass = "mcstudio.desktop.fx.MainKt"
}

/** The finished app for the computer this runs on, with its own Java inside. */
val packageApp by tasks.registering(Exec::class) {
    dependsOn(tasks.installDist)
    val out = layout.buildDirectory.dir("app").get().asFile
    val lib = layout.buildDirectory.dir("install/${project.name}/lib").get().asFile
    doFirst { out.deleteRecursively() }
    commandLine(
        File(System.getProperty("java.home"), "bin/jpackage").path, "--type", "app-image", "--dest", out.path, "--name", "StudioJavaFX",
        "--input", lib.path, "--main-jar", "${project.name}-$version.jar", "--main-class", application.mainClass.get(),
        "--add-modules", "java.desktop,jdk.unsupported", "--jlink-options", "--strip-debug --no-header-files --no-man-pages",
    )
}
