"""Minecraft's noise, worked out the way the game does it, so a preview shows the real terrain of a seed."""

from __future__ import annotations

import math
from hashlib import md5

_MASK = 2**64 - 1
_GOLDEN = 0x9E3779B97F4A7C15
_SILVER = 0x6A09E667F3BCC909
_GRADIENTS = (
    (1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0), (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1),
    (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1), (1, 1, 0), (0, -1, 1), (-1, 1, 0), (0, -1, -1),
)


def _turn(value: int, bits: int) -> int:
    return (value << bits | value >> (64 - bits)) & _MASK


def _mix(value: int) -> int:
    value = (value ^ value >> 30) * 0xBF58476D1CE4E5B9 & _MASK
    value = (value ^ value >> 27) * 0x94D049BB133111EB & _MASK
    return value ^ value >> 31


class _Random:
    """Xoroshiro128++, which the game uses for terrain since 1.18."""

    def __init__(self, low: int, high: int) -> None:
        self.low, self.high = (low, high) if low or high else (_GOLDEN, _SILVER)

    @classmethod
    def from_seed(cls, seed: int) -> _Random:
        low = (seed ^ _SILVER) & _MASK
        return cls(_mix(low), _mix((low + _GOLDEN) & _MASK))

    def next_long(self) -> int:
        low, high = self.low, self.high
        result = (_turn((low + high) & _MASK, 17) + low) & _MASK
        high ^= low
        self.low = _turn(low, 49) ^ high ^ (high << 21) & _MASK
        self.high = _turn(high, 28)
        return result

    def next_int(self, bound: int) -> int:
        product = (self.next_long() & 0xFFFFFFFF) * bound
        if product & 0xFFFFFFFF < bound:
            least = (2**32 - bound) % bound
            while product & 0xFFFFFFFF < least:
                product = (self.next_long() & 0xFFFFFFFF) * bound
        return product >> 32

    def next_double(self) -> float:
        return (self.next_long() >> 11) * 2.0**-53

    def fork(self) -> tuple[int, int]:
        return self.next_long(), self.next_long()


def _named(fork: tuple[int, int], name: str) -> _Random:
    """The random numbers that belong to a name, the same wherever they are asked for."""
    digest = md5(name.encode(), usedforsecurity=False).digest()
    return _Random(int.from_bytes(digest[:8], "big") ^ fork[0], int.from_bytes(digest[8:], "big") ^ fork[1])


class _Perlin:
    """One octave."""

    def __init__(self, random: _Random) -> None:
        self.offset = [random.next_double() * 256 for _ in range(3)]
        table = list(range(256))
        for i in range(256):
            j = i + random.next_int(256 - i)
            table[i], table[j] = table[j], table[i]
        self.table = table * 2

    def at(self, x: float, y: float, z: float) -> float:
        x, y, z = x + self.offset[0], y + self.offset[1], z + self.offset[2]
        bx, by, bz = math.floor(x), math.floor(y), math.floor(z)
        x, y, z = x - bx, y - by, z - bz
        bx, by, bz = bx & 255, by & 255, bz & 255
        table = self.table
        left, right = table[bx] + by, table[bx + 1] + by
        corners = (table[left], table[right], table[left + 1], table[right + 1])

        def corner(index: int, dx: float, dy: float, dz: float) -> float:
            gx, gy, gz = _GRADIENTS[table[(corners[index] + bz + (dz != z)) & 255] & 15]
            return gx * dx + gy * dy + gz * dz

        u, v, w = (t * t * t * (t * (t * 6 - 15) + 10) for t in (x, y, z))
        planes = []
        for dz in (z, z - 1):
            low = _lerp(u, corner(0, x, y, dz), corner(1, x - 1, y, dz))
            high = _lerp(u, corner(2, x, y - 1, dz), corner(3, x - 1, y - 1, dz))
            planes.append(_lerp(v, low, high))
        return _lerp(w, *planes)


def _lerp(t: float, a: float, b: float) -> float:
    return a + t * (b - a)


class _Octaves:
    def __init__(self, random: _Random, first_octave: int, amplitudes: list[float]) -> None:
        fork = random.fork()
        count = len(amplitudes)
        self.layers = [
            (_Perlin(_named(fork, f"octave_{first_octave + i}")), 2.0 ** (first_octave + i), amplitude * 2.0 ** (count - 1 - i) / (2.0**count - 1))
            for i, amplitude in enumerate(amplitudes) if amplitude
        ]

    def at(self, x: float, y: float, z: float) -> float:
        def wrap(value: float) -> float:
            return value - math.floor(value / 33554432 + 0.5) * 33554432
        return sum(noise.at(wrap(x * scale), wrap(y * scale), wrap(z * scale)) * weight for noise, scale, weight in self.layers)


class GameNoise:
    """A noise of a world, as ``full_id`` names it there: two sets of octaves that hide each other's grid."""

    def __init__(self, seed: int, full_id: str, first_octave: int, amplitudes: list[float]) -> None:
        random = _named(_Random.from_seed(seed).fork(), full_id)
        self.first = _Octaves(random, first_octave, amplitudes)
        self.second = _Octaves(random, first_octave, amplitudes)
        used = [i for i, amplitude in enumerate(amplitudes) if amplitude]
        self.factor = (1 / 6) / (0.1 * (1 + 1 / (used[-1] - used[0] + 1))) if used else 0.0

    def at(self, x: float, y: float, z: float) -> float:
        aside = 1.0181268882175227
        return (self.first.at(x, y, z) + self.second.at(x * aside, y * aside, z * aside)) * self.factor
