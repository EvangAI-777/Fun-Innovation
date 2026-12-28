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
private const val TOP = "#version 150\n\n#moj_import <fog.glsl>\n\n// Made with Minecraft Studio. Minecraft's own does the same, without the color filter\n"

/** Every file of a color filter, by its place in the shaders folder. */
fun filterShaders(look: ColorFilter, version: McVersion): Map<String, String> {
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

/** Minecraft's fog, and after it the colors of the filter. */
private fun fog(look: ColorFilter, version: McVersion): String {
    val tint = look.glass.joinToString(transform = ::fourPlaces)
    val steps = if (look.steps != 0) "\n    color = floor(color * ${look.steps - 1}.0 + 0.5) / ${look.steps - 1}.0;" else ""
    // Until 1.20.4 the camera's matrix came along. From 1.20.5 on, places are already seen from the camera
    val distance = if (version.atLeast("1.20.5")) {
        "float fog_distance(vec3 pos, int shape) {\n    return shape == 0 ? length(pos) : max(length(pos.xz), abs(pos.y));\n}"
    } else {
        "float fog_distance(mat4 modelViewMat, vec3 pos, int shape) {\n    if (shape == 0) return length((modelViewMat * vec4(pos, 1.0)).xyz);\n    return max(length((modelViewMat * vec4(pos.x, 0.0, pos.z, 1.0)).xyz), length((modelViewMat * vec4(0.0, pos.y, 0.0, 1.0)).xyz));\n}"
    }
    return """#version 150

// Made with Minecraft Studio. Nearly everything in the world passes through here, so this is where its colors change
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

vec4 studio_fog(vec4 inColor, float vertexDistance, float fogStart, float fogEnd, vec4 fogColor) {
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
