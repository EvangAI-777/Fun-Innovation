package mcstudio.codegen

import mcstudio.model.*
import java.util.Locale
import kotlin.math.cos
import kotlin.math.max

// Particle Java codegen -- what a particle does in a player's game, and the burst the server sends.

private const val ANY_WAY = "new Vec3(random.nextGaussian(), random.nextGaussian(), random.nextGaussian()).normalize()"
// Every loader can make one like this. The constructor is protected, and only some loaders open it up
const val NEW_TYPE = "new SimpleParticleType(false) {}"

/** The particle and its factory, which only exist in a player's game. */
fun generateParticleClass(particle: Particle, pkg: String, version: McVersion): String {
    val p = particle
    val name = particle.javaClassName
    val w = JavaWriter("$pkg.client")
    w.addImport(
        "net.minecraft.client.multiplayer.ClientLevel", "net.minecraft.client.particle.Particle",
        "net.minecraft.client.particle.ParticleProvider", "net.minecraft.client.particle.SpriteSet",
        "net.minecraft.client.particle.TextureSheetParticle",
        "net.minecraft.core.particles.SimpleParticleType",
    )
    // Since 1.21.9 a particle gets its picture right away, and says itself how it's drawn
    val (picture, wanted, random) =
        if (version.newer) Triple(", TextureAtlasSprite picture", ", picture", ", RandomSource random") else Triple("", "", "")
    if (version.newer) {
        w.addImport("net.minecraft.client.renderer.texture.TextureAtlasSprite", "net.minecraft.util.RandomSource")
    } else {
        w.addImport("net.minecraft.client.particle.ParticleRenderType")
    }
    val gradient = p.colors.size > 1
    val changes = gradient || p.fadeOut
    w.block("public class $name extends TextureSheetParticle") {
        if (gradient) {
            w.addImport("net.minecraft.util.Mth")
            w.field("private static final", "int[]", "COLORS", "{" + p.colors.joinToString { "0x${hex(it)}" } + "}")
            w.line()
        }
        w.block("protected $name(ClientLevel level, double x, double y, double z, double speedX, double speedY, double speedZ$picture)") {
            w.line("super(level, x, y, z$wanted);")
            for (axis in "xyz") {
                w.line("${axis}d = speed${axis.uppercase()};")
            }
            val span = p.maxLifetime - p.minLifetime
            w.line("lifetime = ${p.minLifetime}${if (span != 0) " + random.nextInt(${span + 1})" else ""};")
            w.line("gravity = ${p.gravity.shown}f;")
            w.line("hasPhysics = ${p.collision};")
            w.line("quadSize = ${(p.scale.d / 2).shown}f;")
            if (changes) w.line("updateLook();")
            if (!gradient) {
                w.line("setColor(${listOf(16, 8, 0).joinToString { "${fourPlaces(((p.colors[0] shr it) and 255) / 255.0)}f" }});")
            }
        }
        if (changes) {
            w.line()
            w.annotation("Override")
            w.block("public void tick()") {
                w.line("super.tick();")
                w.line("updateLook();")
            }
            w.line()
            w.block("private void updateLook()") {
                w.line("float life = Math.min((float) age / lifetime, 1);")
                if (gradient) {
                    w.line("int color = Math.min((int) (life * (COLORS.length - 1)), COLORS.length - 2);")
                    w.line("float mix = life * (COLORS.length - 1) - color;")
                    w.line("setColor(mixed(color, mix, 16), mixed(color, mix, 8), mixed(color, mix, 0));")
                }
                if (p.fadeOut) w.line("setAlpha(1 - life);")
            }
        }
        if (gradient) {
            w.line()
            w.block("private static float mixed(int color, float mix, int shift)") {
                w.line("return Mth.lerp(mix, COLORS[color] >> shift & 255, COLORS[color + 1] >> shift & 255) / 255;")
            }
        }
        if (p.glowing) {
            w.line()
            w.annotation("Override")
            w.block("protected int getLightColor(float partialTick)") {
                w.line("return 0xF000F0;")
            }
        }
        w.line()
        w.annotation("Override")
        if (version.newer) {
            w.block("protected Layer getLayer()") { w.line("return Layer.TRANSLUCENT;") }
        } else {
            w.block("public ParticleRenderType getRenderType()") { w.line("return ParticleRenderType.PARTICLE_SHEET_TRANSLUCENT;") }
        }
        w.line()
        w.block("public static class Provider implements ParticleProvider<SimpleParticleType>") {
            w.field("private final", "SpriteSet", "sprites")
            w.line()
            w.block("public Provider(SpriteSet sprites)") {
                w.line("this.sprites = sprites;")
            }
            w.line()
            w.annotation("Override")
            w.block(
                "public Particle createParticle(SimpleParticleType type, ClientLevel level, double x, double y, double z, double speedX, double speedY, double speedZ$random)",
            ) {
                if (version.newer) {
                    w.line("return new $name(level, x, y, z, speedX, speedY, speedZ, sprites.get(random));")
                    return@block
                }
                w.line("$name particle = new $name(level, x, y, z, speedX, speedY, speedZ);")
                w.line("particle.pickSprite(sprites);")
                w.line("return particle;")
            }
        }
    }
    return w.build()
}

/** Add a method per particle that shows its burst to everyone nearby. `got` is what gets a type from its holder. */
fun writeBursts(w: JavaWriter, particles: List<Particle>, got: String) {
    w.addImport("net.minecraft.server.level.ServerLevel", "net.minecraft.util.RandomSource", "net.minecraft.world.phys.Vec3")
    for (p in particles) {
        w.line()
        w.block("public static void ${p.spawnMethod}(ServerLevel level, double x, double y, double z)") {
            w.line("RandomSource random = level.getRandom();")
            w.block("for (int i = 0; i < ${p.count}; i++)") {
                var place = "Vec3.ZERO"
                val way = if (p.shape == ParticleShape.CONE) {
                    w.line("double tilt = Math.acos(1 - random.nextDouble() * ${"%.6f".format(Locale.ROOT, 1 - cos(Math.toRadians(p.angle.d)))});")
                    w.line("double turn = random.nextDouble() * 2 * Math.PI;")
                    "new Vec3(Math.sin(tilt) * Math.cos(turn), Math.cos(tilt), Math.sin(tilt) * Math.sin(turn))"
                } else if (p.shape == ParticleShape.RING) {
                    w.line("double turn = 2 * Math.PI * i / ${p.count};")
                    "new Vec3(Math.cos(turn), 0, Math.sin(turn))"
                } else {
                    ANY_WAY
                }
                if (p.shape in listOf(ParticleShape.SPHERE, ParticleShape.RING)) {
                    place = "way.scale(${p.size.shown})"
                } else if (p.shape == ParticleShape.LINE) {
                    place = "new Vec3(0, ${p.size.shown} * i / ${max(p.count - 1, 1)}, 0)"
                }
                w.line("Vec3 way = $way;")
                w.line("Vec3 place = $place;")
                if (p.spread.d != 0.0) {
                    w.line(
                        "place = place.add(new Vec3(random.nextGaussian(), random.nextGaussian(), random.nextGaussian()).scale(${p.spread.shown}));",
                    )
                }
                w.comment("With a count of 0, the game makes one particle that flies exactly this way")
                w.line(
                    "level.sendParticles(${p.javaConstant}$got, x + place.x, y + place.y, z + place.z, 0, way.x, way.y, way.z, ${p.speed.shown});",
                )
            }
        }
    }
}

