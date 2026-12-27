"""The particle editor: sliders, a color gradient, and a preview that flies the way Minecraft does it.

::

    editor = ParticleEditor.create(session, "gem_spark", preset="sparks")
    editor.set(count=40, gravity=0.8)
    editor.add_color(0xFF4400)           # the gradient now ends in this
    editor.color_at(0.5)                 # what it looks like halfway through its life
    for frame in editor.preview():       # one per tick, until the last particle is gone
        for dot in frame: ...

Every method changes the project right away, as one step to undo.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, fields, replace

from mcstudio.model.particle import Particle, ParticleShape
from mcstudio.validate import Problem

from .session import EditSession

Vec = tuple[float, float, float]

PRESETS: dict[str, dict] = {
    "sparks": {"count": 30, "speed": 0.25, "gravity": 1.0, "min_lifetime": 10, "max_lifetime": 25, "scale": 0.1,
               "colors": [0xFFFFFF, 0xFFD040, 0xFF5000], "glowing": True},
    "smoke": {"shape": ParticleShape.CONE, "angle": 20.0, "count": 15, "speed": 0.05, "gravity": -0.05, "spread": 0.1,
              "min_lifetime": 30, "max_lifetime": 60, "scale": 0.5, "colors": [0x404040, 0xA0A0A0], "fade_out": True},
    "fountain": {"shape": ParticleShape.CONE, "angle": 15.0, "count": 60, "speed": 0.5, "gravity": 1.0, "min_lifetime": 40,
                 "max_lifetime": 60, "scale": 0.15, "colors": [0xB0E0FF, 0x3060FF]},
    "shockwave": {"shape": ParticleShape.RING, "size": 0.5, "count": 60, "speed": 0.4, "min_lifetime": 15, "max_lifetime": 15,
                  "colors": [0xFFFFFF], "fade_out": True, "collision": False},
    "aura": {"shape": ParticleShape.SPHERE, "size": 1.2, "count": 40, "speed": 0.01, "min_lifetime": 30, "max_lifetime": 50,
             "scale": 0.12, "colors": [0xC060FF, 0x6020FF], "fade_out": True, "glowing": True},
    "beam": {"shape": ParticleShape.LINE, "size": 8.0, "count": 80, "speed": 0.0, "min_lifetime": 20, "max_lifetime": 30,
             "colors": [0xFFFFC0, 0xFFFF40], "fade_out": True, "glowing": True, "collision": False},
}

_FRICTION = 0.98  # how much speed a particle keeps every tick, in every version of the game so far
_GROUND_FRICTION = 0.7
MOST_ALIVE = 16384  # the game drops the oldest particles beyond this


@dataclass(frozen=True)
class Dot:
    """One particle at one moment. Its place is relative to where the burst was spawned."""
    x: float
    y: float
    z: float
    color: int
    alpha: float


def _tick(particle: Particle, place: Vec, speed: Vec, stopped: bool, ground: float | None) -> tuple[Vec, Vec, bool]:
    """What Minecraft's own ``Particle.tick`` does, over flat ground."""
    (x, y, z), (dx, dy, dz) = place, speed
    dy -= 0.04 * particle.gravity
    landed = False
    if not stopped:
        fall = dy
        if ground is not None and particle.collision and y >= ground - 1e-7 and y + dy < ground:
            fall, landed = ground - y, True
        # A particle that wanted to fall and couldn't never moves again after this tick
        stopped = abs(dy) >= 1e-5 > abs(fall)
        x, y, z = x + dx, y + fall, z + dz
    slow = _FRICTION * (_GROUND_FRICTION if landed or stopped else 1)
    return (x, y, z), (dx * slow, dy * _FRICTION, dz * slow), stopped


def fly(particle: Particle, place: Vec, speed: Vec, ticks: int, ground: float | None = None) -> Vec:
    """Where one particle is after some ticks."""
    stopped = False
    for _ in range(ticks):
        place, speed, stopped = _tick(particle, place, speed, stopped, ground)
    return place


class ParticleEditor:
    """One particle of the project."""

    def __init__(self, session: EditSession, particle_id: str) -> None:
        self.session = session
        self.particle_id = particle_id
        self.particle  # noqa: B018 -- complains right away when there is no such particle

    @classmethod
    def create(cls, session: EditSession, particle_id: str, preset: str | None = None, **values) -> ParticleEditor:
        """Add a particle, starting from one of the ``PRESETS`` if you like."""
        if any(p.particle_id == particle_id for p in session.project.particles):
            raise ValueError(f"The project already has a particle {particle_id!r}")
        particle = Particle(particle_id, **{**_preset(preset), **values})
        with session.change(f"Add particle {particle_id}") as project:
            project.add_particle(particle)
        return cls(session, particle_id)

    @property
    def particle(self) -> Particle:
        """The particle as it is now. Look it up again after an undo."""
        found = next((p for p in self.session.project.particles if p.particle_id == self.particle_id), None)
        if found is None:
            raise ValueError(f"The project has no particle {self.particle_id!r}")
        return found

    def problems(self) -> list[Problem]:
        where = f"particle {self.particle_id!r}"
        return [p for p in self.session.problems() if p.where == where]

    def set(self, drag: str | None = None, **values) -> None:
        """Change properties by name, such as ``count``. Give a slider's calls the same ``drag`` to make them one step."""
        names = [f.name for f in fields(Particle) if f.name != "particle_id"]
        if unknown := [v for v in values if v not in names]:
            raise ValueError(f"Particles have no {unknown[0]!r}. Available: {', '.join(names)}")
        changed = replace(self.particle, **values)  # checks the limits before anything changes
        with self.session.change(
            f"Set {', '.join(values)} of {self.particle_id}", drag and f"particle {self.particle_id} {drag}",
        ):
            for name in values:
                setattr(self.particle, name, getattr(changed, name))

    def use_preset(self, preset: str) -> None:
        """Start over from one of the ``PRESETS``."""
        self.set(**{
            **{f.name: getattr(Particle("a"), f.name) for f in fields(Particle) if f.name != "particle_id"}, **_preset(preset),
        })

    # --- Colors ---

    def add_color(self, color: int, at: int | None = None) -> None:
        """Add a color to the gradient, at its end or before the color number ``at``."""
        colors = list(self.particle.colors)
        colors.insert(len(colors) if at is None else at, color)
        self.set(colors=colors)

    def set_color(self, number: int, color: int, drag: str | None = None) -> None:
        colors = list(self.particle.colors)
        self._color(number)
        colors[number] = color
        self.set(colors=colors, drag=drag)

    def remove_color(self, number: int) -> None:
        self._color(number)
        self.set(colors=[c for i, c in enumerate(self.particle.colors) if i != number])

    def color_at(self, life: float) -> int:
        """The gradient's color, from 0 for a new particle to 1 for one that is about to go."""
        colors = self.particle.colors
        if len(colors) == 1:
            return colors[0]
        place = min(max(life, 0), 1) * (len(colors) - 1)
        first = min(int(place), len(colors) - 2)
        mix, a, b = place - first, colors[first], colors[first + 1]
        return sum(round((a >> s & 255) + mix * ((b >> s & 255) - (a >> s & 255))) << s for s in (16, 8, 0))

    def _color(self, number: int) -> None:
        if not 0 <= number < len(self.particle.colors):
            raise ValueError(f"The gradient has no color number {number}")

    # --- Preview ---

    def burst(self, seed: int = 0) -> list[tuple[Vec, Vec]]:
        """The place and the speed that each particle of a burst starts with. The same seed gives the same burst."""
        p, rng = self.particle, random.Random(seed)
        burst = []
        for i in range(p.count):
            turn = 2 * math.pi * i / p.count
            if p.shape == ParticleShape.CONE:
                tilt = math.acos(1 - rng.random() * (1 - math.cos(math.radians(p.angle))))
                turn = rng.random() * 2 * math.pi
                way = (math.sin(tilt) * math.cos(turn), math.cos(tilt), math.sin(tilt) * math.sin(turn))
            elif p.shape == ParticleShape.RING:
                way = (math.cos(turn), 0.0, math.sin(turn))
            else:
                way = (rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
                length = math.hypot(*way) or 1
                way = tuple(v / length for v in way)
            place = (0.0, 0.0, 0.0)
            if p.shape in (ParticleShape.SPHERE, ParticleShape.RING):
                place = tuple(v * p.size for v in way)
            elif p.shape == ParticleShape.LINE:
                place = (0.0, p.size * i / max(p.count - 1, 1), 0.0)
            burst.append((tuple(v + rng.gauss(0, 1) * p.spread for v in place), tuple(v * p.speed for v in way)))
        return burst

    def preview(self, seed: int = 0, ground: float | None = 0.0) -> list[list[Dot]]:
        """The burst tick by tick, until its last particle is gone.

        ``ground`` is how high flat ground is above the burst, usually 0 or less. ``None`` is a burst in the open air.
        """
        p, rng = self.particle, random.Random(seed + 1)
        flying = [(place, speed, False, rng.randint(p.min_lifetime, p.max_lifetime)) for place, speed in self.burst(seed)]
        frames = []
        for age in range(p.max_lifetime + 1):
            # The game removes a particle in the tick after its lifetime is over
            flying = [f for f in flying if age <= f[3]]
            if not flying:
                break
            if age:
                flying = [(*_tick(p, place, speed, stopped, ground), life) for place, speed, stopped, life in flying]
            frames.append([
                Dot(*place, self.color_at(age / life), 1 - age / life if p.fade_out else 1.0) for place, _, _, life in flying
            ])
        return frames

    def alive_at_once(self, every: int) -> int:
        """At most how many there are when something spawns the burst every so many ticks. See ``MOST_ALIVE``."""
        if every < 1:
            raise ValueError(f"Ticks between bursts must be at least 1, got {every}")
        return self.particle.count * math.ceil((self.particle.max_lifetime + 1) / every)


def _preset(name: str | None) -> dict:
    if name is None:
        return {}
    if name not in PRESETS:
        raise ValueError(f"Unknown preset: {name!r}. Available: {', '.join(PRESETS)}")
    return {k: list(v) if isinstance(v, list) else v for k, v in PRESETS[name].items()}
