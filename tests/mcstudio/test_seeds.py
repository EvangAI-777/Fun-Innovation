"""Scrubbing through seeds. The numbers of the real game are compared in ServerChecks.java, on a server."""

import itertools

import pytest

from full_project import make_full_project
from mcstudio.model import Biome, ModProject
from mcstudio.visual import EditSession, SeedScrubber
from mcstudio.visual.seeds import seed_number


@pytest.fixture
def seeds():
    project = ModProject("moods", "Moods")
    project.add_biome(Biome("cold", temperature=-0.2, humidity=0.0))
    project.add_biome(Biome("warm", temperature=0.2, humidity=0.0))
    project.add_biome(Biome("wet", temperature=0.2, humidity=0.4))
    return SeedScrubber(EditSession(project))


@pytest.mark.parametrize("typed, number", [
    ("12", 12), (" -5 ", -5), (7, 7), ("a", 97), ("gargamel", -1623774494), ("Hello World", -862545276),
    ("99999999999999999999", None), ("\U0001f414", 0xD83D * 31 + 0xDC14), ("", 0),
])
def test_seeds_like_in_the_game(typed, number):
    assert seed_number(typed) == number or number is None and -(2**31) <= seed_number(typed) < 2**31


@pytest.mark.parametrize("bad", [2**63, 1.5, True, None])
def test_what_is_no_seed(bad):
    with pytest.raises(ValueError, match="A seed is"):
        seed_number(bad)


def test_map(seeds):
    world = seeds.world(5)
    rows = world.biome_map(100, -40, size=8, step=64)
    assert len(rows) == 8 and all(len(r) == 8 for r in rows)
    assert rows[4][4] == world.biome_at(100, -40)
    assert rows[0][7] == world.biome_at(100 + 3 * 64, -40 - 4 * 64)
    assert rows == seeds.world(5).biome_map(100, -40, 8, 64)
    assert len({str(seeds.world(s).biome_map(100, -40, 8, 200)) for s in range(6)}) > 3
    with pytest.raises(ValueError, match="at least 1"):
        world.biome_map(size=0)


def test_shares(seeds):
    shares = seeds.world(5).shares(size=40, step=200)
    assert set(shares) == {"cold", "warm", "wet"} and sum(shares.values()) == pytest.approx(1)
    assert list(shares.values()) == sorted(shares.values(), reverse=True)


def test_border_is_a_real_change(seeds):
    world = seeds.world(5)
    border = world.next_border()
    near = {world.biome_at(border.x + dx, border.z + dz) for dx in (0, 4) for dz in (0, 4)}
    assert world.biome_at(border.x, border.z) == border.here != border.there and border.there in near
    assert border.command == f"/execute in moods:moods run tp @s {border.x} 200 {border.z}"


def test_going_from_border_to_border(seeds):
    borders = list(itertools.islice(seeds.world(5).borders(), 8))
    assert len({(b.x, b.z) for b in borders}) == 8 and all(b.here != b.there for b in borders)
    assert abs(borders[0].x) + abs(borders[0].z) < abs(borders[-1].x) + abs(borders[-1].z)


def test_find(seeds):
    world = seeds.find("warm", within=128)
    x, z = world.nearest("warm", within=128)
    assert world.biome_at(x, z) == "warm" and max(abs(x), abs(z)) <= 128
    assert all(seeds.world(s).nearest("warm", within=128) is None for s in range(world.seed))
    assert seeds.find("warm", within=128, first=world.seed + 1).seed > world.seed
    assert seeds.find("warm", within=0, tries=0) is None
    with pytest.raises(ValueError, match="no biome 'dry'"):
        seeds.find("dry")


def test_scrubbing(seeds):
    assert [w.seed for w in itertools.islice(seeds.worlds(3), 4)] == [3, 4, 5, 6]


def test_one_biome_is_everywhere_and_quick(seeds):
    del seeds.session.project.biomes[1:]
    world = seeds.world(1)
    assert world.climate(0, 0) == {} and world.shares() == {"cold": 1} and world.next_border(within=64) is None


def test_without_biomes():
    with pytest.raises(ValueError, match="no biomes yet"):
        SeedScrubber(EditSession(ModProject("a_mod", "A"))).world(0)


def test_depth_is_a_guess(seeds):
    assert seeds.world(0).exact
    seeds.session.project.biomes[0].depth = 0.5
    assert not seeds.world(0).exact


def test_teleport_lands_on_top():
    world = SeedScrubber(EditSession(make_full_project())).world(1)
    x, z = 40, 40
    height = int(world.teleport(x, z).split()[-2])
    assert world.terrain.surface(x, z) < height
