"""The world gen editor: climate chart, conflicts and feature previews."""

import pytest

from mcstudio.codegen.worldgen import generate_placed_feature_json
from mcstudio.model import Block, ModProject
from mcstudio.model.worldgen import FeatureType, HeightRangeType, PlacedFeature, PlacementConfig
from mcstudio.visual import EditSession, WorldgenEditor


@pytest.fixture
def session():
    project = ModProject("lands", "Lands")
    project.add_block(Block("ruby_ore"))
    return EditSession(project)


@pytest.fixture
def editor(session):
    editor = WorldgenEditor(session)
    editor.create_biome("ice", temperature=-0.8, humidity=0.0)
    editor.create_biome("sands", temperature=0.8, humidity=0.0)
    return editor


class TestClimate:
    def test_nearest_biome_wins(self, editor):
        assert editor.biome_at(temperature=-0.1) == "ice" and editor.biome_at(temperature=0.1) == "sands"
        rows = editor.climate_map(size=5)
        assert len(rows) == 5 and rows[0][0] == rows[4][1] == "ice" and rows[0][4] == rows[4][3] == "sands"
        editor.set_climate("sands", humidity=1.0, temperature=-0.8)
        assert {row[0] for row in editor.climate_map(size=5)[:2]} == {"ice"} and editor.climate_map(size=5)[4][0] == "sands"

    def test_dragging_is_one_step(self, session, editor):
        for value in (0.7, 0.5, 0.3):
            editor.set_climate("sands", temperature=value, drag="point")
        session.undo()
        assert editor.biome("sands").temperature == 0.8 and session.undo_label == "Add biome sands"

    def test_shares(self, editor):
        shares = editor.shares()
        assert sum(shares.values()) == pytest.approx(1) and shares["ice"] == pytest.approx(0.5, abs=0.05)

    def test_conflicts(self, editor):
        assert editor.climate_conflicts() == []
        editor.create_biome("snow", temperature=-0.8, humidity=0.05)
        editor.create_biome("frost", temperature=-0.8, humidity=0.0)
        found = {c.biomes: c.message for c in editor.climate_conflicts()}
        assert "same climate" in found["ice", "frost"] and "0.05 apart" in found["ice", "snow"]
        assert editor.points()["frost"]["weirdness"] == 0.2, "the export moves it aside"

    def test_crowded_out(self, editor):
        for i, name in enumerate(("temperature", "humidity", "continentalness", "erosion", "weirdness", "depth")):
            for side in (-0.15, 0.15):
                editor.create_biome(f"wall_{i}_{'low' if side < 0 else 'high'}", **{"temperature": 0.0, "humidity": 0.0, name: side})
        editor.create_biome("middle", temperature=0.0, humidity=0.0)
        assert "almost no room" in {c.biomes: c.message for c in editor.climate_conflicts()}["middle",]
        assert editor.shares()["wall_1_low"] > 0.05

    @pytest.mark.parametrize("action", [
        lambda e: e.set_climate("ice", heat=1), lambda e: e.set_climate("ice", erosion=3), lambda e: e.set_climate("mud", erosion=1),
        lambda e: e.create_biome("ice"), lambda e: e.create_biome("mud", depth=9), lambda e: e.climate_map("depth", "depth"),
        lambda e: e.biome_at(heat=1), lambda e: e.climate_map(size=1), lambda e: e.feature("x"),
        lambda e: e.add_feature("ice", "x"), lambda e: e.remove_feature("ice", "x"), lambda e: e.add_feature("ice", "x", "ore"),
    ])
    def test_mistakes_change_nothing(self, session, editor, action):
        with pytest.raises(ValueError):
            action(editor)
        assert session.undo_label == "Add biome sands"

    def test_no_biomes_yet(self, session):
        editor = WorldgenEditor(session)
        assert editor.climate_map() == [] and editor.shares() == {} and editor.biome_at() is None


class TestFeatures:
    def test_every_kind_starts_out_fine(self, editor):
        for kind in FeatureType:
            editor.add_feature("ice", kind.value, kind, "minecraft:oak_log" if kind == FeatureType.TREE else "ruby_ore")
        assert editor.problems() == [] and len(editor.preview("ice", chunks=8)) > 100

    def test_a_shared_feature_is_one_feature(self, session, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        editor.add_feature("sands", "ruby")
        editor.set_feature("ruby", count=3, size=5, height_range_type="uniform")
        for biome in ("ice", "sands"):
            feature, = editor.biome(biome).features
            assert (feature.size, feature.placement.count) == (5, 3)
            assert feature.placement.height_range_type == HeightRangeType.UNIFORM
        assert editor.problems() == []
        editor.create_biome("mud")
        with pytest.raises(ValueError, match="to share it"):
            editor.add_feature("mud", "ruby", "ore", "minecraft:stone")
        with pytest.raises(ValueError, match="has no 'spread'"):
            editor.set_feature("ruby", spread=3)
        editor.remove_feature("ice", "ruby")
        assert editor.feature("ruby").size == 5
        while session.undo_label != "Add ruby to sands":
            session.undo()
        assert editor.feature("ruby").size == 9


class TestPreview:
    def test_counts_and_places(self, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        editor.set_feature("ruby", count=6, height_min=0, height_max=40)
        found = editor.preview("ice", chunks=3)
        assert len(found) == 54 and all(0 <= a.x < 48 and 0 <= a.z < 48 and 0 <= a.y <= 40 for a in found)
        assert found == editor.preview("ice", chunks=3) != editor.preview("ice", chunks=3, seed=1)

    def test_hiding_one_leaves_the_others(self, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        editor.add_feature("ice", "trees", "tree", "minecraft:oak_log")
        both = editor.preview("ice")
        assert editor.preview("ice", hidden=["ruby"]) == [a for a in both if a.feature_id == "trees"]
        assert {a.y for a in both if a.feature_id == "trees"} == {None}

    def test_rarity(self, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        editor.set_feature("ruby", count=2, rarity=4)
        assert editor.attempts_per_chunk("ruby") == 0.5
        assert len(editor.preview("ice", chunks=40)) == pytest.approx(800, rel=0.15)

    @pytest.mark.parametrize("block, last", [("minecraft:water", 14), ("minecraft:lava", 15)])
    def test_water_lakes_stay_off_the_last_row(self, editor, block, last):
        """Like in the exported files, because Minecraft crashes there."""
        editor.biome("ice").features[:] = [PlacedFeature("pond", FeatureType.LAKE, block, placement=PlacementConfig(count=20))]
        found = editor.preview("ice", chunks=8)
        assert max(t.x % 16 for t in found) == max(t.z % 16 for t in found) == last

    def test_heights(self, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        editor.set_feature("ruby", height_min=0, height_max=159, height_range_type="triangle")
        triangle = editor.heights("ruby")
        assert max(triangle, key=triangle.get) in (64, 80) and triangle[0] < 0.04 and sum(triangle.values()) == pytest.approx(1)
        editor.set_feature("ruby", height_range_type="trapezoid")
        assert editor.heights("ruby")[48] == pytest.approx(editor.heights("ruby")[96], abs=0.03)
        editor.set_feature("ruby", height_range_type="uniform")
        assert all(share == pytest.approx(0.1, abs=0.03) for share in editor.heights("ruby").values())
        editor.add_feature("ice", "trees", "tree", "minecraft:oak_log")
        assert editor.heights("trees") is None

    def test_same_heights_as_the_export(self, editor):
        editor.add_feature("ice", "ruby", "ore", "ruby_ore")
        height = generate_placed_feature_json(editor.feature("ruby"), "lands")["placement"][2]["height"]
        assert height == {"type": "minecraft:trapezoid", "min_inclusive": {"absolute": -64}, "max_inclusive": {"absolute": 64}, "plateau": 0}
