"""Particle Java codegen -- what a particle does in a player's game, and the burst the server sends."""

from __future__ import annotations

import math

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter
from mcstudio.model.particle import Particle, ParticleShape

_ANY_WAY = "new Vec3(random.nextGaussian(), random.nextGaussian(), random.nextGaussian()).normalize()"

# Every loader can make one like this. The constructor is protected, and only some loaders open it up
NEW_TYPE = "new SimpleParticleType(false) {}"


def generate_particle_class(particle: Particle, package: str, version: McVersion) -> str:
    """The particle and its factory, which only exist in a player's game."""
    p, name = particle, particle.java_class_name
    w = JavaWriter().set_package(f"{package}.client")
    w.add_import(
        "net.minecraft.client.multiplayer.ClientLevel", "net.minecraft.client.particle.Particle",
        "net.minecraft.client.particle.ParticleProvider",
        "net.minecraft.client.particle.SpriteSet", "net.minecraft.client.particle.TextureSheetParticle",
        "net.minecraft.core.particles.SimpleParticleType",
    )
    # Since 1.21.9 a particle gets its picture right away, and says itself how it's drawn
    picture, wanted, random = (", TextureAtlasSprite picture", ", picture", ", RandomSource random") if version.newer else ("", "", "")
    if version.newer:
        w.add_import("net.minecraft.client.renderer.texture.TextureAtlasSprite", "net.minecraft.util.RandomSource")
    else:
        w.add_import("net.minecraft.client.particle.ParticleRenderType")
    gradient = len(p.colors) > 1
    changes = gradient or p.fade_out
    w.open_block(f"public class {name} extends TextureSheetParticle")
    if gradient:
        w.add_import("net.minecraft.util.Mth")
        w.field("private static final", "int[]", "COLORS", "{" + ", ".join(f"0x{c:06X}" for c in p.colors) + "}")
        w.line()
    w.open_block(
        f"protected {name}(ClientLevel level, double x, double y, double z, double speedX, double speedY, double speedZ{picture})"
    )
    w.line(f"super(level, x, y, z{wanted});")
    for axis in "xyz":
        w.line(f"{axis}d = speed{axis.upper()};")
    span = p.max_lifetime - p.min_lifetime
    w.line(f"lifetime = {p.min_lifetime}{f' + random.nextInt({span + 1})' if span else ''};")
    w.line(f"gravity = {p.gravity}f;")
    w.line(f"hasPhysics = {str(p.collision).lower()};")
    w.line(f"quadSize = {p.scale / 2}f;")
    if changes:
        w.line("updateLook();")
    if not gradient:
        w.line(f"setColor({', '.join(f'{(p.colors[0] >> shift & 255) / 255:.4f}f' for shift in (16, 8, 0))});")
    w.close_block()
    if changes:
        w.line()
        w.annotation("Override")
        w.open_block("public void tick()")
        w.line("super.tick();")
        w.line("updateLook();")
        w.close_block()
        w.line()
        w.open_block("private void updateLook()")
        w.line("float life = Math.min((float) age / lifetime, 1);")
        if gradient:
            w.line("int color = Math.min((int) (life * (COLORS.length - 1)), COLORS.length - 2);")
            w.line("float mix = life * (COLORS.length - 1) - color;")
            w.line("setColor(mixed(color, mix, 16), mixed(color, mix, 8), mixed(color, mix, 0));")
        if p.fade_out:
            w.line("setAlpha(1 - life);")
        w.close_block()
    if gradient:
        w.line()
        w.open_block("private static float mixed(int color, float mix, int shift)")
        w.line("return Mth.lerp(mix, COLORS[color] >> shift & 255, COLORS[color + 1] >> shift & 255) / 255;")
        w.close_block()
    if p.glowing:
        w.line()
        w.annotation("Override")
        w.open_block("protected int getLightColor(float partialTick)")
        w.line("return 0xF000F0;")
        w.close_block()
    w.line()
    w.annotation("Override")
    if version.newer:
        w.open_block("protected Layer getLayer()")
        w.line(f"return Layer.TRANSLUCENT{'_TERRAIN' if version.newest else ''};")
    else:
        w.open_block("public ParticleRenderType getRenderType()")
        w.line("return ParticleRenderType.PARTICLE_SHEET_TRANSLUCENT;")
    w.close_block()
    w.line()
    w.open_block("public static class Provider implements ParticleProvider<SimpleParticleType>")
    w.field("private final", "SpriteSet", "sprites")
    w.line()
    w.open_block("public Provider(SpriteSet sprites)")
    w.line("this.sprites = sprites;")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block(
        "public Particle createParticle(SimpleParticleType type, ClientLevel level, double x, double y, double z, "
        f"double speedX, double speedY, double speedZ{random})"
    )
    if version.newer:
        w.line(f"return new {name}(level, x, y, z, speedX, speedY, speedZ, sprites.get(random));")
    else:
        w.line(f"{name} particle = new {name}(level, x, y, z, speedX, speedY, speedZ);")
        w.line("particle.pickSprite(sprites);")
        w.line("return particle;")
    w.close_block()
    w.close_block()
    w.close_block()
    return w.build()


def write_bursts(w: JavaWriter, particles: list[Particle], got: str) -> None:
    """Add a method per particle that shows its burst to everyone nearby. ``got`` is what gets a type from its holder."""
    w.add_import(
        "net.minecraft.server.level.ServerLevel", "net.minecraft.util.RandomSource", "net.minecraft.world.phys.Vec3",
    )
    for p in particles:
        w.line()
        w.open_block(f"public static void {p.spawn_method}(ServerLevel level, double x, double y, double z)")
        w.line("RandomSource random = level.getRandom();")
        w.open_block(f"for (int i = 0; i < {p.count}; i++)")
        place = "Vec3.ZERO"
        if p.shape == ParticleShape.CONE:
            w.line(f"double tilt = Math.acos(1 - random.nextDouble() * {1 - math.cos(math.radians(p.angle)):.6f});")
            w.line("double turn = random.nextDouble() * 2 * Math.PI;")
            way = "new Vec3(Math.sin(tilt) * Math.cos(turn), Math.cos(tilt), Math.sin(tilt) * Math.sin(turn))"
        elif p.shape == ParticleShape.RING:
            w.line(f"double turn = 2 * Math.PI * i / {p.count};")
            way = "new Vec3(Math.cos(turn), 0, Math.sin(turn))"
        else:
            way = _ANY_WAY
        if p.shape in (ParticleShape.SPHERE, ParticleShape.RING):
            place = f"way.scale({p.size})"
        elif p.shape == ParticleShape.LINE:
            place = f"new Vec3(0, {p.size} * i / {max(p.count - 1, 1)}, 0)"
        w.line(f"Vec3 way = {way};")
        w.line(f"Vec3 place = {place};")
        if p.spread:
            w.line(f"place = place.add(new Vec3(random.nextGaussian(), random.nextGaussian(), random.nextGaussian()).scale({p.spread}));")
        w.comment("With a count of 0, the game makes one particle that flies exactly this way")
        w.line(
            f"level.sendParticles({p.java_constant}{got}, x + place.x, y + place.y, z + place.z, "
            f"0, way.x, way.y, way.z, {p.speed});"
        )
        w.close_block()
        w.close_block()
