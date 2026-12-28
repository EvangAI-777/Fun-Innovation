"""The shaders behind a color filter.

Nearly everything in Minecraft's world gets its fog from one small file, include/fog.glsl: the ground, mobs, particles, clouds.
So that is where its colors change. A few things never pass through it, such as the sun and the glow of enchanted things, and
get a small shader each.

The items in an inventory and the letters of the chat use the same file as the world does, but they should keep their colors.
What tells them apart is gl_FragCoord.w: it gets smaller with the distance in the world, and is always 1 on a flat screen.
"""

from __future__ import annotations

from mcstudio.model.look import ColorFilter

from .compat import McVersion

FOG = "include/fog.glsl"
COLORS = "include/studio_colors.glsl"  # since 1.21.5: 26.x refuses a shader that names the fog and wasn't given any
_TOP = "#version 150\n\n#moj_import <fog.glsl>\n\n// Made with Minecraft Studio. Minecraft's own does the same, without the color filter\n"


def filter_shaders(look: ColorFilter, version: McVersion) -> dict[str, str]:
    """Every file of a color filter, by its place in the shaders folder."""
    if version.at_least("1.21.5"):
        return _newer_shaders(look, version)
    # Black stays black here, because these get added to what is behind them
    glints = ("glint",) if version.at_least("1.21.2") else tuple(
        f"rendertype_{name}" for name in ("glint", "glint_direct", "glint_translucent", "entity_glint", "entity_glint_direct", "armor_glint", "armor_entity_glint"))
    invisible = "color.a == 0.0" if version.at_least("1.21.2") else "color.a < 0.1"
    fog = "uniform float FogStart;\nuniform float FogEnd;\n"
    return {
        FOG: _fog(look, version),
        "core/position.vsh": _sky_shape(version),
        "core/position.fsh": _SKY,
        # The world border, and until 1.21.1 the sun and the moon
        "core/position_tex.fsh": _simple("uniform sampler2D Sampler0;\n", "in vec2 texCoord0;\n", "texture(Sampler0, texCoord0)", "color.a == 0.0", "studio_light(color * ColorModulator)"),
        # The colors of a sunrise
        "core/position_color.fsh": _simple("", "in vec4 vertexColor;\n", "vertexColor", "color.a == 0.0", "studio_see(color * ColorModulator)"),
        # The sky of the End, and since 1.21.2 the sun and the moon
        "core/position_tex_color.fsh": _simple(
            "uniform sampler2D Sampler0;\n", "in vec2 texCoord0;\nin vec4 vertexColor;\n", "texture(Sampler0, texCoord0) * vertexColor", invisible, "studio_light(color * ColorModulator)"),
        "core/rendertype_translucent_moving_block.fsh": _simple(
            "uniform sampler2D Sampler0;\n", "in vec4 vertexColor;\nin vec2 texCoord0;\n", "texture(Sampler0, texCoord0) * vertexColor", "", "studio_see(color * ColorModulator)"),
        "core/rendertype_lightning.fsh": _simple(
            fog, "in float vertexDistance;\nin vec4 vertexColor;\n", "vertexColor", "", "studio_light(color * ColorModulator * linear_fog_fade(vertexDistance, FogStart, FogEnd))"),
        **{f"core/{name}.fsh": _simple(
            f"uniform sampler2D Sampler0;\n{fog}uniform float GlintAlpha;\n", "in float vertexDistance;\nin vec2 texCoord0;\n", "texture(Sampler0, texCoord0) * ColorModulator",
            "color.a < 0.1", "studio_light(vec4(color.rgb * linear_fog_fade(vertexDistance, FogStart, FogEnd) * GlintAlpha, color.a))") for name in glints},
    }


def _simple(uniforms: str, inputs: str, color: str, invisible: str, result: str) -> str:
    discard = f"    if ({invisible}) discard;\n" if invisible else ""
    return f"{_TOP}{uniforms}uniform vec4 ColorModulator;\n\n{inputs}\nout vec4 fragColor;\n\nvoid main() {{\n    vec4 color = {color};\n{discard}    fragColor = {result};\n}}\n"


def _colors(look: ColorFilter) -> str:
    """What every fog file starts with: the colors of the filter."""
    tint = ", ".join(f"{part:.4f}" for part in look.glass)
    steps = f"\n    color = floor(color * {look.steps - 1}.0 + 0.5) / {look.steps - 1}.0;" if look.steps else ""
    return f"""// Made with Minecraft Studio. Nearly everything in the world passes through here, so this is where its colors change
vec3 studio_colors(vec3 color) {{
    color *= {look.brightness:.4f};
    float gray = dot(color, vec3(0.299, 0.587, 0.114));
    color = clamp((mix(vec3(gray), color, {look.saturation:.4f}) - 0.5) * {look.contrast:.4f} + 0.5, 0.0, 1.0) * vec3({tint});{steps}
    return color;
}}

// Things on a flat screen, such as the items in an inventory, have a w of exactly 1 and keep their colors
bool studio_flat(float w) {{
    return abs(w - 1.0) < 0.000001;
}}

vec4 studio_seen(vec4 color, float w) {{
    return studio_flat(w) ? color : vec4(studio_colors(color.rgb), color.a);
}}

vec4 studio_lit(vec4 color, float w) {{
    return studio_flat(w) ? color : vec4(max(studio_colors(color.rgb) - studio_colors(vec3(0.0)), 0.0), color.a);
}}

"""


def _fog(look: ColorFilter, version: McVersion) -> str:
    """Minecraft's fog, and after it the colors of the filter."""
    # Until 1.20.4 the camera's matrix came along. From 1.20.5 on, places are already seen from the camera
    if version.at_least("1.20.5"):
        distance = """float fog_distance(vec3 pos, int shape) {
    return shape == 0 ? length(pos) : max(length(pos.xz), abs(pos.y));
}"""
    else:
        distance = """float fog_distance(mat4 modelViewMat, vec3 pos, int shape) {
    if (shape == 0) return length((modelViewMat * vec4(pos, 1.0)).xyz);
    return max(length((modelViewMat * vec4(pos.x, 0.0, pos.z, 1.0)).xyz), length((modelViewMat * vec4(0.0, pos.y, 0.0, 1.0)).xyz));
}"""
    return f"""#version 150

{_colors(look)}vec4 studio_fog(vec4 inColor, float vertexDistance, float fogStart, float fogEnd, vec4 fogColor) {{
    float fog = vertexDistance <= fogStart ? 0.0 : vertexDistance < fogEnd ? smoothstep(fogStart, fogEnd, vertexDistance) : 1.0;
    return vec4(mix(inColor.rgb, fogColor.rgb, fog * fogColor.a), inColor.a);
}}

// Only the last step of a shader knows gl_FragCoord. Others load this file, too, so these can't be functions
#define studio_see(color) studio_seen(color, gl_FragCoord.w)
#define studio_light(color) studio_lit(color, gl_FragCoord.w)
#define linear_fog(color, distance, start, end, fog) studio_seen(studio_fog(color, distance, start, end, fog), gl_FragCoord.w)

float linear_fog_fade(float vertexDistance, float fogStart, float fogEnd) {{
    return vertexDistance <= fogStart ? 1.0 : vertexDistance >= fogEnd ? 0.0 : smoothstep(fogEnd, fogStart, vertexDistance);
}}

{distance}
"""


def _sky_shape(version: McVersion) -> str:
    """The sky is a flat round plate, 16 blocks above the eyes and 512 wide each way. Below its edge there is no shader at all,
    only the color that the picture starts with, and no filter gets there. So the plate becomes a tent that goes down to the ground."""
    distance = "fog_distance(Position, FogShape)" if version.at_least("1.20.5") else "fog_distance(ModelViewMat, Position, FogShape)"
    return f"""{_TOP}in vec3 Position;

uniform mat4 ProjMat;
uniform mat4 ModelViewMat;
uniform int FogShape;

out float vertexDistance;
out float isSky;
out vec3 direction;

void main() {{
    float wide = length(Position.xz);
    isSky = abs(Position.y - 16.0) < 0.001 && (wide < 0.001 || wide > 500.0) ? 1.0 : 0.0;
    direction = isSky > 0.5 && wide > 500.0 ? vec3(Position.xz / wide * 8.0, -64.0).xzy : Position;
    gl_Position = ProjMat * ModelViewMat * vec4(direction, 1.0);
    vertexDistance = {distance};
}}
"""


_SKY = f"""{_TOP}uniform vec4 ColorModulator;
uniform float FogStart;
uniform float FogEnd;
uniform vec4 FogColor;

in float vertexDistance;
in float isSky;
in vec3 direction;

out vec4 fragColor;

void main() {{
    // How far away the plate would have been in this direction
    float away = isSky < 0.99 ? vertexDistance : direction.y > 0.0001 ? 16.0 + length(direction.xz) / direction.y * 15.5 : 1000000.0;
    fragColor = linear_fog(ColorModulator, away, FogStart, FogEnd, FogColor);
}}
"""


# --- Since 1.21.5: the fog has more numbers, and they come in a block of their own. Checked with 1.21.11 and 26.4.1 ---

_FOR_THE_LAST_STEP = """// Only the last step of a shader knows gl_FragCoord. Others load this file, too, so these can't be functions
#define studio_see(color) studio_seen(color, gl_FragCoord.w)
#define studio_light(color) studio_lit(color, gl_FragCoord.w)
"""

_NEWER_FOG = """layout(std140) uniform Fog {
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

_FADE = "(1.0 - total_fog_value(sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd))"
_DISTANCES = ("float sphericalVertexDistance", "float cylindricalVertexDistance")
_TEXTURE = "uniform sampler2D Sampler0;\n"


def _newer_shaders(look: ColorFilter, version: McVersion) -> dict[str, str]:
    # In 26.x, things you can see through get drawn several times: for how far away they are, how much they hide, and their color
    layers = version.at_least("26.1")
    word = "#include" if layers else "#moj_import"

    def loaded(name: str, code: str) -> str:
        """A file for others to load. In 26.x one can be loaded twice, and only the first file says which version it is."""
        return f"#ifndef {name}\n#define {name}\n\n{code}\n#endif\n" if layers else f"#version 330\n\n{code}"

    def shader(loads: str, uniforms: str, inputs: tuple[str, ...], main: str, seen_through: bool = False, outputs: tuple[str, ...] = ("vec4 fragColor",)) -> str:
        """A shader in the words of this version. ``main`` leaves its color in ``color``, or writes everything itself."""
        place = (lambda n: f"layout(location = {n}) ") if layers else (lambda n: "")
        seen_through = seen_through and layers
        ins = "".join(f"{place(n)}in {what};\n" for n, what in enumerate(inputs))
        outs = "".join(f"{place(n)}out {what};\n" for n, what in enumerate(outputs))
        end = "    fragColor = color;\n" if "vec4 color" in main else ""
        if seen_through:
            outs = f"#ifndef OIT_ALPHA_ONLY\n{outs}#endif\n"
            end = ("#ifdef OIT_ALPHA_ONLY\n    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);\n#else\n"
                   "#ifdef OIT_ACCUMULATE\n    color = sampleColorForAccumulation(color);\n#endif\n    fragColor = color;\n#endif\n")
        top = "#version 330\n" + "#extension GL_ARB_separate_shader_objects : require\n" * layers
        files = "".join(f"{word} <minecraft:{name}.glsl>\n" for name in [*loads.split(), *["oit"] * seen_through])
        return (f"{top}\n{files}\n// Made with Minecraft Studio. Minecraft's own does the same, without the color filter\n"
                f"{uniforms}\n{ins}\n{outs}\nvoid main() {{\n{main}{end}}}\n")

    def picture(color: str, seen: str) -> str:
        return f"    vec4 color = {color};\n    if (color.a == 0.0) discard;\n    color = {seen};\n"

    border = "world_border" if layers else "rendertype_world_border"
    files = {
        COLORS: loaded("STUDIO_COLORS_GLSL", _colors(look) + _FOR_THE_LAST_STEP),
        FOG: loaded("MINECRAFT_FOG_GLSL", f"{word} <minecraft:studio_colors.glsl>\n\n{_NEWER_FOG}"),
        "core/sky.vsh": shader("fog dynamictransforms projection", "", ("vec3 Position",), _NEWER_SKY_SHAPE, outputs=(*_DISTANCES, "float isSky", "vec3 direction")),
        "core/sky.fsh": shader("fog dynamictransforms", "", (*_DISTANCES, "float isSky", "vec3 direction"), _NEWER_SKY),
        "core/stars.fsh": shader("studio_colors dynamictransforms", "", (), "    vec4 color = studio_light(ColorModulator);\n"),
        # The sun and the moon
        "core/position_tex.fsh": shader("studio_colors dynamictransforms", _TEXTURE, ("vec2 texCoord0",), picture("texture(Sampler0, texCoord0)", "studio_light(color * ColorModulator)")),
        # The colors of a sunrise
        "core/position_color.fsh": shader("studio_colors dynamictransforms", "", ("vec4 vertexColor",), picture("vertexColor", "studio_see(color * ColorModulator)"), True),
        # The sky of the End
        "core/position_tex_color.fsh": shader(
            "studio_colors dynamictransforms", _TEXTURE, ("vec2 texCoord0", "vec4 vertexColor"), picture("texture(Sampler0, texCoord0) * vertexColor", "studio_light(color * ColorModulator)")),
        f"core/{border}.fsh": shader("studio_colors dynamictransforms", _TEXTURE, ("vec2 texCoord0",), picture("texture(Sampler0, texCoord0)", "studio_light(color * ColorModulator)"), True),
        "core/rendertype_lightning.fsh": shader(
            "fog dynamictransforms", "", (*_DISTANCES, "vec4 vertexColor"), f"    vec4 color = studio_light(vertexColor * ColorModulator * {_FADE});\n", True),
        "core/glint.fsh": shader(
            "fog globals dynamictransforms", _TEXTURE, (*_DISTANCES, "vec2 texCoord0"),
            "    vec4 color = texture(Sampler0, texCoord0) * ColorModulator;\n    if (color.a < 0.1) discard;\n"
            f"    color = studio_light(vec4(color.rgb * {_FADE} * GlintAlpha, color.a));\n"),
        f"core/{'' if layers else 'rendertype_'}clouds.fsh": shader(
            "fog", "", ("float vertexDistance", "vec4 vertexColor"),
            "    vec4 color = studio_see(vertexColor);\n    color.a *= 1.0 - linear_fog_value(vertexDistance, 0.0, FogCloudsEnd);\n"),
    }
    if layers:
        files["core/sky_occluder.fsh"] = shader("studio_colors dynamictransforms", _OCCLUDER_ANGLES, ("vec3 viewDirection",), _OCCLUDER)
        files["core/terrain.fsh"] = shader(
            "fog globals texture_sampling terrainglobals", _TERRAIN_PICTURES,
            (*_DISTANCES, "vec4 vertexColor", "vec2 texCoord0", "float chunkVisibility"), _TERRAIN, True)
    return files


_NEWER_SKY_SHAPE = """    float wide = length(Position.xz);
    isSky = abs(Position.y - 16.0) < 0.001 && (wide < 0.001 || wide > 500.0) ? 1.0 : 0.0;
    direction = isSky > 0.5 && wide > 500.0 ? vec3(Position.xz / wide * 8.0, -64.0).xzy : Position;
    gl_Position = ProjMat * ModelViewMat * vec4(direction, 1.0);
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
"""

_NEWER_SKY = """    // How far away the plate would have been in this direction
    bool plate = isSky >= 0.99;
    float away = direction.y > 0.0001 ? 16.0 + length(direction.xz) / direction.y * 15.5 : 1000000.0;
    fragColor = apply_fog(ColorModulator, plate ? away : sphericalVertexDistance, plate ? away : cylindricalVertexDistance, 0.0, FogSkyEnd, FogSkyEnd, FogSkyEnd, FogColor);
"""

_OCCLUDER_ANGLES = """layout(std140) uniform SkyOccluderInfo {
    float OcclusionStartAngle;
    float OcclusionEndAngle;
};
"""

_OCCLUDER = """    // This one covers the whole screen, so its w says nothing
    vec3 looking = normalize(transpose(mat3(ModelViewMat)) * viewDirection);
    float up = degrees(asin(clamp(looking.y, -1.0, 1.0)));
    fragColor = vec4(studio_colors(ColorModulator.rgb), smoothstep(OcclusionStartAngle, OcclusionEndAngle, up));
"""

_TERRAIN_PICTURES = """#ifndef MULTIDRAW_TERRAIN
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

_TERRAIN = """    vec2 pixel = 1.0 / vec2(TextureSize);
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
