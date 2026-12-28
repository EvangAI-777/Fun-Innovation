package mcstudio.model

import java.io.ByteArrayOutputStream
import java.util.Base64
import java.util.zip.DataFormatException
import java.util.zip.Deflater
import java.util.zip.Inflater

// Pictures, other looks for blocks, shaders, particles, potions and sounds.

val SIDES = listOf("up", "down", "north", "south", "west", "east")

internal fun checkSides(sides: Map<String, String>, where: String, also: List<String> = emptyList()) {
    sides.keys.find { it !in SIDES + also }?.let {
        throw IllegalArgumentException("$where has no side ${quoted(it)}. The sides are ${(SIDES + also).joinToString()}")
    }
}

/** `axis=y,lit=true` as names with values. An empty state fits always. */
fun parseLookState(state: String): Map<String, String> {
    if (state.isEmpty()) return emptyMap()
    val pairs = state.split(",").map { it.split("=") }
    val word = Regex("[a-z0-9_]+")
    require(pairs.all { it.size == 2 && it.all(word::matches) } && pairs.distinctBy { it[0] }.size == pairs.size) {
        "A state looks like axis=y or facing=north,lit=true, got ${quoted(state)}"
    }
    return pairs.associate { (name, value) -> name to value }
}

/** One look of a block. Several with the same state take turns by chance, like the stones in Minecraft's own ground. */
data class LookVariant(
    val state: String,  // when it counts: axis=y, facing=north,lit=true, or empty for always
    val model: String,  // a model that is there already, such as minecraft:block/gold_block. Empty = a full block made from the sides
    val sides: Map<String, String>,  // the texture of each side, and "all" for the ones that aren't named
    val turnX: Int,  // quarter turns in degrees: 0, 90, 180 or 270
    val turnY: Int,
    val uvlock: Boolean,  // keeps the textures upright while the block turns
    val weight: Int,  // how often this one gets picked, compared to the others
) {
    init {
        parseLookState(state)
        checkSides(sides, "A block", listOf("all"))
        for (turn in listOf(turnX, turnY)) require(turn in listOf(0, 90, 180, 270)) { "A block turns by 0, 90, 180 or 270 degrees, got $turn" }
        require(weight >= 1) { "The weight is at least 1, got $weight" }
    }

    fun data() = mapOf(
        "state" to state, "model" to model, "sides" to sides, "turn_x" to turnX, "turn_y" to turnY, "uvlock" to uvlock, "weight" to weight,
    )

    companion object {
        fun read(data: Thing) = exactly(data, "a look") {
            LookVariant(text("state", ""), text("model", ""), textMap("sides"), whole("turn_x", 0), whole("turn_y", 0), yes("uvlock"), whole("weight", 1))
        }
    }
}

/** Another look for a block: one of the mod's own, one of Minecraft's, or one of another mod. */
data class BlockLook(
    val blockId: String,  // minecraft:stone, or only the name for a block of this mod
    val variants: List<LookVariant>,
) {
    fun data() = mapOf("block_id" to blockId, "variants" to variants.map { it.data() })

    companion object {
        fun read(data: Thing) = Fields(data, "a block's look").run { BlockLook(text("block_id"), things("variants", LookVariant::read)) }
    }
}

/** The colors of the whole world, as a shader. The menus and the inventory keep theirs. */
data class ColorFilter(
    val saturation: Number,  // 0 = black and white, 2 = very colorful
    val contrast: Number,
    val brightness: Number,
    val tint: String,  // everything gets seen through a glass of this color
    val steps: Int,  // how many shades each color has left, like in a comic. 0 = all of them
) {
    init {
        for ((name, value, most) in listOf(
            Triple("saturation", saturation, 4), Triple("contrast", contrast, 4), Triple("brightness", brightness, 4), Triple("steps", steps, 64),
        )) require(value.d in 0.0..most.toDouble()) { "The $name is 0 to $most, got ${value.shown}" }
        require(steps != 1) { "One shade is no picture. Use 0 for all of them, or at least 2 steps" }
        require(Regex("#[0-9a-fA-F]{6}").matches(tint)) { "A tint looks like #ffd0a0, got ${quoted(tint)}" }
    }

    /** How much red, green and blue the tint lets through. */
    val glass get() = tint.drop(1).chunked(2).map { it.toInt(16) / 255.0 }

    fun data() = mapOf("saturation" to saturation, "contrast" to contrast, "brightness" to brightness, "tint" to tint, "steps" to steps)

    companion object {
        fun read(data: Thing) = exactly(data, "the color filter") {
            ColorFilter(number("saturation", 1.0), number("contrast", 1.0), number("brightness", 1.0), text("tint", "#ffffff"), whole("steps", 0))
        }
    }
}

/** A shader file of your own, or one in place of Minecraft's. */
data class Shader(
    val shaderId: String,  // its place in the shaders folder: core/rendertype_solid.fsh. With a namespace in front it isn't Minecraft's folder
    val code: String,
) {
    init {
        require(FILE.matches(shaderId) && ".." !in shaderId) {
            "A shader is a file such as core/rendertype_solid.fsh, ending in .vsh, .fsh, .glsl or .json. Got ${quoted(shaderId)}"
        }
    }

    /** The namespace, and the path in its shaders folder. */
    val place get() = shaderId.substringBefore(":", "minecraft") to shaderId.substringAfter(":")

    fun data() = mapOf("shader_id" to shaderId, "code" to code)

    companion object {
        private val FILE = Regex("""([a-z0-9_.-]+:)?[a-z0-9_.-]+(/[a-z0-9_.-]+)*\.(vsh|fsh|glsl|json)""")

        fun read(data: Thing) = Fields(data, "a shader").run { Shader(text("shader_id"), text("code", "")) }
    }
}

/**
 * A picture that somebody drew for the mod. `textureId` is its place in the mod's textures folder, without .png:
 * `block/ruby_ore`. The pixels are four bytes each, row by row: red, green, blue, and how solid it is.
 */
class Texture(val textureId: String, val width: Int, val height: Int, val pixels: ByteArray) {
    init {
        check(textureId, width, height)
        require(pixels.size == width * height * 4) { "$textureId needs ${width * height * 4} bytes of pixels, got ${pixels.size}" }
    }

    override fun equals(other: Any?) = other is Texture && textureId == other.textureId && width == other.width && pixels.contentEquals(other.pixels)

    override fun hashCode() = textureId.hashCode()

    fun data() = mapOf("texture_id" to textureId, "width" to width, "height" to height, "pixels" to pack(pixels))

    companion object {
        private val KINDS = listOf("block", "item", "entity", "particle", "gui")
        private const val LARGEST = 1024

        private fun check(id: String, width: Int, height: Int) {
            val name = id.substringAfter("/", "")
            require(id.substringBefore("/") in KINDS && Regex("[a-z0-9_./-]+").matches(name) && ".." !in name) {
                "Invalid texture ID: ${quoted(id)}. It starts with ${KINDS.joinToString { "$it/" }} and goes on with a name in lowercase"
            }
            require(width in 1..LARGEST && height in 1..LARGEST) { "A texture is 1 to $LARGEST pixels wide and high, got ${width}x$height" }
        }

        fun read(data: Thing) = Fields(data, "a texture").run {
            val (id, width, height) = Triple(text("texture_id"), whole("width", 16), whole("height", 16))
            check(id, width, height)  // before anything gets unpacked
            val size = width * height * 4
            val pixels = try {
                unpack(text("pixels"), size + 1)
            } catch (error: DataFormatException) {
                throw IllegalArgumentException("The pixels of $id are damaged (${error.message})", error)
            }
            Texture(id, width, height, if (pixels.isEmpty()) ByteArray(size) else pixels)
        }

        private fun unpack(text: String, most: Int): ByteArray {
            val packed = try {
                Base64.getDecoder().decode(text).also { require(text.length % 4 == 0) { "letters are missing" } }
            } catch (error: IllegalArgumentException) {
                throw DataFormatException(error.message)
            }
            val unpacker = Inflater().apply { setInput(packed) }
            try {
                val pixels = ByteArray(most)
                var size = 0
                while (size < most) size += unpacker.inflate(pixels, size, most - size).also { if (it == 0) return pixels.copyOf(size) }
                return pixels
            } finally {
                unpacker.end()
            }
        }

        private fun pack(pixels: ByteArray): String {
            val packer = Deflater(Deflater.BEST_COMPRESSION).apply { setInput(pixels); finish() }
            try {
                val packed = ByteArrayOutputStream()
                val part = ByteArray(8192)
                while (!packer.finished()) packed.write(part, 0, packer.deflate(part))
                return Base64.getEncoder().encodeToString(packed.toByteArray())
            } finally {
                packer.end()
            }
        }
    }
}

/** Where a burst's particles start, and which way they fly. */
enum class ParticleShape {
    POINT,  // from one place, in all directions
    SPHERE,  // on a sphere, away from its middle
    RING,  // on a flat ring, away from its middle
    CONE,  // from one place, upwards within an angle
    LINE,  // along a line going up, in all directions
}

/** One kind of particle, and the burst the mod spawns it in. Distances are in blocks and times in ticks, of which a second has 20. */
data class Particle(
    val particleId: String,
    val shape: ParticleShape,
    val count: Int,
    val size: Number,  // the radius of a sphere or ring, or the height of a line
    val angle: Number,  // how far from straight up a cone goes, in degrees
    val spread: Number,  // scatters the starting places by about this much
    val speed: Number,  // blocks per tick
    val minLifetime: Int,
    val maxLifetime: Int,
    val gravity: Number,  // 1 falls 0.04 blocks per tick faster every tick, and less than 0 rises
    val collision: Boolean,
    val colors: List<Int>,  // goes from the first to the last over its life
    val fadeOut: Boolean,
    val glowing: Boolean,  // as bright in the dark
    val scale: Number,  // how wide the picture is
) {
    init {
        checkId(particleId, "particle")
        require(count in 1..MAX_COUNT) { "Count must be 1 to $MAX_COUNT, got $count" }
        for ((name, value) in listOf("Size" to size, "Spread" to spread, "Speed" to speed))
            require(value.d in 0.0..100.0) { "$name must be 0 to 100, got ${value.shown}" }
        require(angle.d in 0.0..180.0) { "Angle must be 0 to 180, got ${angle.shown}" }
        require(minLifetime in 1..maxLifetime && maxLifetime <= 72000) {
            "Lifetimes must be 1 to 72000 with the shorter one first, got $minLifetime and $maxLifetime"
        }
        require(gravity.d in -100.0..100.0) { "Gravity must be -100 to 100, got ${gravity.shown}" }
        require(scale.d > 0 && scale.d <= 100) { "Scale must be more than 0 and at most 100, got ${scale.shown}" }
        require(colors.isNotEmpty() && colors.all { it in 0..0xFFFFFF }) { "A particle needs at least one color, each from 0x000000 to 0xFFFFFF" }
    }

    fun data() = mapOf(
        "particle_id" to particleId, "shape" to shape.id, "count" to count, "size" to size, "angle" to angle, "spread" to spread,
        "speed" to speed, "min_lifetime" to minLifetime, "max_lifetime" to maxLifetime, "gravity" to gravity, "collision" to collision,
        "colors" to colors, "fade_out" to fadeOut, "glowing" to glowing, "scale" to scale,
    )

    companion object {
        const val MAX_COUNT = 1000  // each particle of a burst is a message to every player nearby

        fun read(data: Thing) = exactly(data, "a particle") {
            Particle(
                text("particle_id"), kind("shape", ParticleShape.POINT), whole("count", 20), number("size", 1.0), number("angle", 25.0),
                number("spread", 0.0), number("speed", 0.1), whole("min_lifetime", 20), whole("max_lifetime", 40), number("gravity", 0.0),
                yes("collision", true), wholes("colors", listOf(0xFFFFFF)), yes("fade_out"), yes("glowing"),
                number("scale", 0.25),
            )
        }
    }
}

/** An effect such as minecraft:speed. The duration is in ticks, and amplifier 0 is level I. */
data class PotionEffect(val effect: String, val duration: Int, val amplifier: Int) {
    init {
        require(duration >= 1) { "Duration must be >= 1, got $duration" }
        require(amplifier in 0..255) { "Amplifier must be 0 to 255, got $amplifier" }
    }

    fun data() = mapOf("effect" to effect, "duration" to duration, "amplifier" to amplifier)

    companion object {
        fun read(data: Thing) = exactly(data, "an effect") { PotionEffect(text("effect"), whole("duration", 3600), whole("amplifier", 0)) }
    }
}

/** A potion. A `BrewingRecipe` says how players make it. The name is what comes after "Potion of". */
data class Potion(val potionId: String, val effects: List<PotionEffect>, val name: String?) {
    init {
        checkId(potionId, "potion")
    }

    val displayName get() = name.orEmpty().ifEmpty { titled(potionId.substringAfterLast('/')) }

    fun data() = mapOf("potion_id" to potionId, "effects" to effects.map { it.data() }, "name" to name)

    companion object {
        fun read(data: Thing) = Fields(data, "a potion").run { Potion(text("potion_id"), things("effects", PotionEffect::read), textOrNull("name")) }
    }
}

/**
 * One thing a sound can play. Minecraft picks a random one each time. `sound` is a file, so `roar` is
 * assets/<mod_id>/sounds/roar.ogg. With `isEvent` it is another sound event, such as minecraft:entity.wolf.growl.
 */
data class SoundVariant(
    val sound: String, val isEvent: Boolean, val volume: Number, val pitch: Number, val weight: Int,
    val stream: Boolean,  // for music and other long files
    val attenuationDistance: Int,  // how many blocks away it fades out
) {
    init {
        require(volume.d > 0 && pitch.d > 0) { "Volume and pitch must be > 0, got ${volume.shown} and ${pitch.shown}" }
        require(weight >= 1) { "Weight must be >= 1, got $weight" }
        require(attenuationDistance >= 1) { "Attenuation distance must be >= 1, got $attenuationDistance" }
    }

    fun data() = mapOf(
        "sound" to sound, "is_event" to isEvent, "volume" to volume, "pitch" to pitch, "weight" to weight, "stream" to stream,
        "attenuation_distance" to attenuationDistance,
    )

    companion object {
        fun read(data: Thing) = exactly(data, "a sound's variant") {
            SoundVariant(
                text("sound"), yes("is_event"), number("volume", 1.0), number("pitch", 1.0), whole("weight", 1), yes("stream"),
                whole("attenuation_distance", 16),
            )
        }
    }
}

/** A sound event. Without variants it plays the file with its own ID. */
data class Sound(
    val soundId: String, val subtitle: String?, val variants: List<SoundVariant>,
    val fixedRange: Number?,  // heard this many blocks away at any volume
) {
    init {
        checkId(soundId, "sound")
        require(fixedRange == null || fixedRange.d > 0) { "Fixed range must be > 0, got ${fixedRange!!.shown}" }
    }

    val played get() = variants.ifEmpty { listOf(SoundVariant(soundId, false, 1.0, 1.0, 1, false, 16)) }

    fun data() = mapOf("sound_id" to soundId, "subtitle" to subtitle, "variants" to variants.map { it.data() }, "fixed_range" to fixedRange)

    companion object {
        fun read(data: Thing) = Fields(data, "a sound").run {
            Sound(text("sound_id"), textOrNull("subtitle"), things("variants", SoundVariant::read), numberOrNull("fixed_range"))
        }
    }
}
