package mcstudio.codegen

import mcstudio.model.*

/*
 * The shaders behind a color filter.
 *
 * Nearly everything in Minecraft's world gets its fog from one small file, include/fog.glsl: the ground, mobs, particles, clouds.
 * So that is where its colors change. A few things never pass through it, such as the sun and the glow of enchanted things, and
 * get a small shader each.
 *
 * The items in an inventory and the letters of the chat use the same file as the world does, but they should keep their colors.
 * What tells them apart is gl_FragCoord.w: it gets smaller with the distance in the world, and is always 1 on a flat screen.
 */

const val FOG = "include/fog.glsl"
private const val COLORS = "include/studio_colors.glsl"  // since 1.21.5: 26.x refuses a shader that names the fog and wasn't given any
private const val TOP = "#version 150\n\n#moj_import <fog.glsl>\n\n// Made with Minecraft Studio. Minecraft's own does the same, without the color filter\n"

/** Every file of a color filter, by its place in the shaders folder. */
fun filterShaders(look: ColorFilter, version: McVersion): Map<String, String> {
    if (version.atLeast("1.21.5")) return newerShaders(look, version)
    // Black stays black here, because these get added to what is behind them
    val glints = if (version.atLeast("1.21.2")) {
        listOf("glint")
    } else {
        listOf("glint", "glint_direct", "glint_translucent", "entity_glint", "entity_glint_direct", "armor_glint", "armor_entity_glint")
            .map { "rendertype_$it" }
    }
    val invisible = if (version.atLeast("1.21.2")) "color.a == 0.0" else "color.a < 0.1"
    val fog = "uniform float FogStart;\nuniform float FogEnd;\n"
    return mapOf(
        FOG to fog(look, version), "core/position.vsh" to skyShape(version), "core/position.fsh" to SKY,
        // The world border, and until 1.21.1 the sun and the moon
        "core/position_tex.fsh" to simple(
            "uniform sampler2D Sampler0;\n", "in vec2 texCoord0;\n", "texture(Sampler0, texCoord0)", "color.a == 0.0",
            "studio_light(color * ColorModulator)",
        ),
        // The colors of a sunrise
        "core/position_color.fsh" to simple(
            "", "in vec4 vertexColor;\n", "vertexColor", "color.a == 0.0", "studio_see(color * ColorModulator)",
        ),
        // The sky of the End, and since 1.21.2 the sun and the moon
        "core/position_tex_color.fsh" to simple(
            "uniform sampler2D Sampler0;\n", "in vec2 texCoord0;\nin vec4 vertexColor;\n", "texture(Sampler0, texCoord0) * vertexColor",
            invisible, "studio_light(color * ColorModulator)",
        ),
        "core/rendertype_translucent_moving_block.fsh" to simple(
            "uniform sampler2D Sampler0;\n", "in vec4 vertexColor;\nin vec2 texCoord0;\n", "texture(Sampler0, texCoord0) * vertexColor",
            "", "studio_see(color * ColorModulator)",
        ),
        "core/rendertype_lightning.fsh" to simple(
            fog, "in float vertexDistance;\nin vec4 vertexColor;\n", "vertexColor", "",
            "studio_light(color * ColorModulator * linear_fog_fade(vertexDistance, FogStart, FogEnd))",
        ),
    ) + glints.associate {
        "core/$it.fsh" to simple(
            "uniform sampler2D Sampler0;\n${fog}uniform float GlintAlpha;\n", "in float vertexDistance;\nin vec2 texCoord0;\n",
            "texture(Sampler0, texCoord0) * ColorModulator", "color.a < 0.1",
            "studio_light(vec4(color.rgb * linear_fog_fade(vertexDistance, FogStart, FogEnd) * GlintAlpha, color.a))",
        )
    }
}

private fun simple(uniforms: String, inputs: String, color: String, invisible: String, result: String): String {
    val discard = if (invisible.isNotEmpty()) "    if ($invisible) discard;\n" else ""
    return "$TOP${uniforms}uniform vec4 ColorModulator;\n\n$inputs\nout vec4 fragColor;\n\nvoid main() {\n    vec4 color = $color;\n$discard    fragColor = $result;\n}\n"
}

/** What every fog file starts with: the colors of the filter. */
private fun colors(look: ColorFilter): String {
    val tint = look.glass.joinToString(transform = ::fourPlaces)
    val steps = if (look.steps != 0) "\n    color = floor(color * ${look.steps - 1}.0 + 0.5) / ${look.steps - 1}.0;" else ""
    return """// Made with Minecraft Studio. Nearly everything in the world passes through here, so this is where its colors change
vec3 studio_colors(vec3 color) {
    color *= ${fourPlaces(look.brightness)};
    float gray = dot(color, vec3(0.299, 0.587, 0.114));
    color = clamp((mix(vec3(gray), color, ${fourPlaces(look.saturation)}) - 0.5) * ${fourPlaces(look.contrast)} + 0.5, 0.0, 1.0) * vec3($tint);$steps
    return color;
}

// Things on a flat screen, such as the items in an inventory, have a w of exactly 1 and keep their colors
bool studio_flat(float w) {
    return abs(w - 1.0) < 0.000001;
}

vec4 studio_seen(vec4 color, float w) {
    return studio_flat(w) ? color : vec4(studio_colors(color.rgb), color.a);
}

vec4 studio_lit(vec4 color, float w) {
    return studio_flat(w) ? color : vec4(max(studio_colors(color.rgb) - studio_colors(vec3(0.0)), 0.0), color.a);
}

"""
}

/** Minecraft's fog, and after it the colors of the filter. */
private fun fog(look: ColorFilter, version: McVersion): String {
    // Until 1.20.4 the camera's matrix came along. From 1.20.5 on, places are already seen from the camera
    val distance = if (version.atLeast("1.20.5")) {
        "float fog_distance(vec3 pos, int shape) {\n    return shape == 0 ? length(pos) : max(length(pos.xz), abs(pos.y));\n}"
    } else {
        "float fog_distance(mat4 modelViewMat, vec3 pos, int shape) {\n    if (shape == 0) return length((modelViewMat * vec4(pos, 1.0)).xyz);\n    return max(length((modelViewMat * vec4(pos.x, 0.0, pos.z, 1.0)).xyz), length((modelViewMat * vec4(0.0, pos.y, 0.0, 1.0)).xyz));\n}"
    }
    return """#version 150

${colors(look)}vec4 studio_fog(vec4 inColor, float vertexDistance, float fogStart, float fogEnd, vec4 fogColor) {
    float fog = vertexDistance <= fogStart ? 0.0 : vertexDistance < fogEnd ? smoothstep(fogStart, fogEnd, vertexDistance) : 1.0;
    return vec4(mix(inColor.rgb, fogColor.rgb, fog * fogColor.a), inColor.a);
}

// Only the last step of a shader knows gl_FragCoord. Others load this file, too, so these can't be functions
#define studio_see(color) studio_seen(color, gl_FragCoord.w)
#define studio_light(color) studio_lit(color, gl_FragCoord.w)
#define linear_fog(color, distance, start, end, fog) studio_seen(studio_fog(color, distance, start, end, fog), gl_FragCoord.w)

float linear_fog_fade(float vertexDistance, float fogStart, float fogEnd) {
    return vertexDistance <= fogStart ? 1.0 : vertexDistance >= fogEnd ? 0.0 : smoothstep(fogEnd, fogStart, vertexDistance);
}

$distance
"""
}

/**
 * The sky is a flat round plate, 16 blocks above the eyes and 512 wide each way. Below its edge there is no shader at all,
 * only the color that the picture starts with, and no filter gets there. So the plate becomes a tent that goes down to the ground.
 */
private fun skyShape(version: McVersion): String {
    val distance = if (version.atLeast("1.20.5")) "fog_distance(Position, FogShape)" else "fog_distance(ModelViewMat, Position, FogShape)"
    return """${TOP}in vec3 Position;

uniform mat4 ProjMat;
uniform mat4 ModelViewMat;
uniform int FogShape;

out float vertexDistance;
out float isSky;
out vec3 direction;

void main() {
    float wide = length(Position.xz);
    isSky = abs(Position.y - 16.0) < 0.001 && (wide < 0.001 || wide > 500.0) ? 1.0 : 0.0;
    direction = isSky > 0.5 && wide > 500.0 ? vec3(Position.xz / wide * 8.0, -64.0).xzy : Position;
    gl_Position = ProjMat * ModelViewMat * vec4(direction, 1.0);
    vertexDistance = $distance;
}
"""
}

private val SKY = """${TOP}uniform vec4 ColorModulator;
uniform float FogStart;
uniform float FogEnd;
uniform vec4 FogColor;

in float vertexDistance;
in float isSky;
in vec3 direction;

out vec4 fragColor;

void main() {
    // How far away the plate would have been in this direction
    float away = isSky < 0.99 ? vertexDistance : direction.y > 0.0001 ? 16.0 + length(direction.xz) / direction.y * 15.5 : 1000000.0;
    fragColor = linear_fog(ColorModulator, away, FogStart, FogEnd, FogColor);
}
"""

// Since 1.21.5: the fog has more numbers, and they come in a block of their own. Checked with 1.21.11 and 26.4.1

private const val FOR_THE_LAST_STEP = """// Only the last step of a shader knows gl_FragCoord. Others load this file, too, so these can't be functions
#define studio_see(color) studio_seen(color, gl_FragCoord.w)
#define studio_light(color) studio_lit(color, gl_FragCoord.w)
"""

private const val NEWER_FOG = """layout(std140) uniform Fog {
    vec4 FogColor;
    float FogEnvironmentalStart;
    float FogEnvironmentalEnd;
    float FogRenderDistanceStart;
    float FogRenderDistanceEnd;
    float FogSkyEnd;
    float FogCloudsEnd;
};

float linear_fog_value(float vertexDistance, float fogStart, float fogEnd) {
    return vertexDistance <= fogStart ? 0.0 : vertexDistance >= fogEnd ? 1.0 : (vertexDistance - fogStart) / (fogEnd - fogStart);
}

float total_fog_value(float round, float flat_, float nearStart, float nearEnd, float farStart, float farEnd) {
    return max(linear_fog_value(round, nearStart, nearEnd), linear_fog_value(flat_, farStart, farEnd));
}

float fog_spherical_distance(vec3 pos) {
    return length(pos);
}

float fog_cylindrical_distance(vec3 pos) {
    return max(length(pos.xz), abs(pos.y));
}

vec4 studio_fog(vec4 inColor, float fog, vec4 fogColor) {
    return vec4(mix(inColor.rgb, fogColor.rgb, fog * fogColor.a), inColor.a);
}

#define apply_fog(color, round, flat_, nearStart, nearEnd, farStart, farEnd, fog) studio_seen(studio_fog(color, total_fog_value(round, flat_, nearStart, nearEnd, farStart, farEnd), fog), gl_FragCoord.w)
"""

private const val FADE =
    "(1.0 - total_fog_value(sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd))"
private val DISTANCES = listOf("float sphericalVertexDistance", "float cylindricalVertexDistance")
private const val TEXTURE = "uniform sampler2D Sampler0;\n"

/** Writes shaders in the words of one version. */
private class NewerShaders(version: McVersion) {
    // In 26.x, things you can see through get drawn several times: for how far away they are, how much they hide, and their color
    val layers = version.atLeast("26.1")
    val word = if (layers) "#include" else "#moj_import"

    /** A file for others to load. In 26.x one can be loaded twice, and only the first file says which version it is. */
    fun loaded(name: String, code: String) = if (layers) "#ifndef $name\n#define $name\n\n$code\n#endif\n" else "#version 330\n\n$code"

    /** `main` leaves its color in `color`, or writes everything itself. */
    fun shader(
        loads: String, uniforms: String, inputs: List<String>, main: String, seenThrough: Boolean = false,
        outputs: List<String> = listOf("vec4 fragColor"),
    ): String {
        fun places(way: String, all: List<String>) =
            all.withIndex().joinToString("") { (n, what) -> "${if (layers) "layout(location = $n) " else ""}$way $what;\n" }
        val layered = seenThrough && layers
        var outs = places("out", outputs)
        var end = if ("vec4 color" in main) "    fragColor = color;\n" else ""
        if (layered) {
            outs = "#ifndef OIT_ALPHA_ONLY\n$outs#endif\n"
            end = "#ifdef OIT_ALPHA_ONLY\n    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);\n#else\n" +
                "#ifdef OIT_ACCUMULATE\n    color = sampleColorForAccumulation(color);\n#endif\n    fragColor = color;\n#endif\n"
        }
        val top = "#version 330\n" + if (layers) "#extension GL_ARB_separate_shader_objects : require\n" else ""
        val files = (loads.split(" ") + if (layered) listOf("oit") else emptyList()).joinToString("") { "$word <minecraft:$it.glsl>\n" }
        return "$top\n$files\n// Made with Minecraft Studio. Minecraft's own does the same, without the color filter\n" +
            "$uniforms\n${places("in", inputs)}\n$outs\nvoid main() {\n$main$end}\n"
    }

    fun picture(color: String, seen: String) = "    vec4 color = $color;\n    if (color.a == 0.0) discard;\n    color = $seen;\n"
}

private fun newerShaders(look: ColorFilter, version: McVersion): Map<String, String> = NewerShaders(version).run {
    val border = if (layers) "world_border" else "rendertype_world_border"
    val plain = "studio_colors dynamictransforms"
    val withPicture = "texture(Sampler0, texCoord0)"
    val files = mapOf(
        COLORS to loaded("STUDIO_COLORS_GLSL", colors(look) + FOR_THE_LAST_STEP),
        FOG to loaded("MINECRAFT_FOG_GLSL", "$word <minecraft:studio_colors.glsl>\n\n$NEWER_FOG"),
        "core/sky.vsh" to shader(
            "fog dynamictransforms projection", "", listOf("vec3 Position"), NEWER_SKY_SHAPE,
            outputs = DISTANCES + listOf("float isSky", "vec3 direction"),
        ),
        "core/sky.fsh" to shader("fog dynamictransforms", "", DISTANCES + listOf("float isSky", "vec3 direction"), NEWER_SKY),
        "core/stars.fsh" to shader(plain, "", emptyList(), "    vec4 color = studio_light(ColorModulator);\n"),
        // The sun and the moon
        "core/position_tex.fsh" to shader(plain, TEXTURE, listOf("vec2 texCoord0"), picture(withPicture, "studio_light(color * ColorModulator)")),
        // The colors of a sunrise
        "core/position_color.fsh" to shader(plain, "", listOf("vec4 vertexColor"), picture("vertexColor", "studio_see(color * ColorModulator)"), true),
        // The sky of the End
        "core/position_tex_color.fsh" to shader(
            plain, TEXTURE, listOf("vec2 texCoord0", "vec4 vertexColor"), picture("$withPicture * vertexColor", "studio_light(color * ColorModulator)"),
        ),
        "core/$border.fsh" to shader(plain, TEXTURE, listOf("vec2 texCoord0"), picture(withPicture, "studio_light(color * ColorModulator)"), true),
        "core/rendertype_lightning.fsh" to shader(
            "fog dynamictransforms", "", DISTANCES + "vec4 vertexColor", "    vec4 color = studio_light(vertexColor * ColorModulator * $FADE);\n", true,
        ),
        "core/glint.fsh" to shader(
            "fog globals dynamictransforms", TEXTURE, DISTANCES + "vec2 texCoord0",
            "    vec4 color = $withPicture * ColorModulator;\n    if (color.a < 0.1) discard;\n" +
                "    color = studio_light(vec4(color.rgb * $FADE * GlintAlpha, color.a));\n",
        ),
        "core/${if (layers) "" else "rendertype_"}clouds.fsh" to shader(
            "fog", "", listOf("float vertexDistance", "vec4 vertexColor"),
            "    vec4 color = studio_see(vertexColor);\n    color.a *= 1.0 - linear_fog_value(vertexDistance, 0.0, FogCloudsEnd);\n",
        ),
    )
    if (!layers) return files
    files + mapOf(
        "core/sky_occluder.fsh" to shader(plain, OCCLUDER_ANGLES, listOf("vec3 viewDirection"), OCCLUDER),
        "core/terrain.fsh" to shader(
            "fog globals texture_sampling terrainglobals", TERRAIN_PICTURES,
            DISTANCES + listOf("vec4 vertexColor", "vec2 texCoord0", "float chunkVisibility"), TERRAIN, true,
        ),
    )
}

private const val NEWER_SKY_SHAPE = """    float wide = length(Position.xz);
    isSky = abs(Position.y - 16.0) < 0.001 && (wide < 0.001 || wide > 500.0) ? 1.0 : 0.0;
    direction = isSky > 0.5 && wide > 500.0 ? vec3(Position.xz / wide * 8.0, -64.0).xzy : Position;
    gl_Position = ProjMat * ModelViewMat * vec4(direction, 1.0);
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
"""

private const val NEWER_SKY = """    // How far away the plate would have been in this direction
    bool plate = isSky >= 0.99;
    float away = direction.y > 0.0001 ? 16.0 + length(direction.xz) / direction.y * 15.5 : 1000000.0;
    fragColor = apply_fog(ColorModulator, plate ? away : sphericalVertexDistance, plate ? away : cylindricalVertexDistance, 0.0, FogSkyEnd, FogSkyEnd, FogSkyEnd, FogColor);
"""

private const val OCCLUDER_ANGLES = """layout(std140) uniform SkyOccluderInfo {
    float OcclusionStartAngle;
    float OcclusionEndAngle;
};
"""

private const val OCCLUDER = """    // This one covers the whole screen, so its w says nothing
    vec3 looking = normalize(transpose(mat3(ModelViewMat)) * viewDirection);
    float up = degrees(asin(clamp(looking.y, -1.0, 1.0)));
    fragColor = vec4(studio_colors(ColorModulator.rgb), smoothstep(OcclusionStartAngle, OcclusionEndAngle, up));
"""

private const val TERRAIN_PICTURES = """#ifndef MULTIDRAW_TERRAIN
#include <minecraft:chunksection.glsl>
#endif

uniform sampler2D Sampler0;
#ifdef IMPROVED_FOG
uniform sampler2D SkySampler;
#ifdef CLOUDS_IN_FOG
uniform sampler2D CloudsSampler;
uniform sampler2D CloudsDepthSampler;
#endif
#endif
#ifdef CHECK_WATER_MASK
uniform sampler2D WaterMaskSampler;
#endif
"""

private const val TERRAIN = """    vec2 pixel = 1.0 / vec2(TextureSize);
    vec4 color = (UseRgss == 1 ? sampleRGSS(Sampler0, texCoord0, pixel) : sampleNearest(Sampler0, texCoord0, pixel)) * vertexColor;
#ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) discard;
#endif
#ifdef CHECK_WATER_MASK
    if (gl_FragCoord.z <= texelFetch(WaterMaskSampler, ivec2(gl_FragCoord.xy), 0).r) discard;
#endif
#ifndef OIT_ALPHA_ONLY
    float close = linear_fog_value(sphericalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd);
    float far = linear_fog_value(cylindricalVertexDistance, FogRenderDistanceStart, FogRenderDistanceEnd);
    float fog = max(close, far);
#ifdef IMPROVED_FOG
    // Far away, the land turns into the sky behind it. That already went through the filter, so it comes in after it
    vec3 behind = texelFetch(SkySampler, ivec2(gl_FragCoord.xy), 0).rgb;
#ifdef CLOUDS_IN_FOG
    vec4 cloud = texelFetch(CloudsSampler, ivec2(gl_FragCoord.xy), 0);
    float cloudBehind = step(texelFetch(CloudsDepthSampler, ivec2(gl_FragCoord.xy), 0).r, gl_FragCoord.z);
    behind = mix(behind, cloud.rgb / (cloud.a > 0.0 ? cloud.a : 1.0), cloud.a * cloudBehind);
#endif
    float sky = fog * max(smoothstep(0.9, 1.0, close), far);
    float gray = sky < 1.0 ? (fog - sky) / (1.0 - sky) : 0.0;
    vec3 seen = mix(studio_see(vec4(mix(color.rgb, FogColor.rgb, gray), 1.0)).rgb, behind, sky);
    color.rgb = mix(behind, seen, chunkVisibility);
#else
    color.rgb = studio_see(vec4(mix(FogColor.rgb, mix(color.rgb, FogColor.rgb, fog), chunkVisibility), 1.0)).rgb;
#endif
#endif
"""
