"""Particles: the model, the exported Java, and the editor with its preview."""

import json
import math

import pytest

from mcstudio.export.base import export_project
from mcstudio.model import ModProject
from mcstudio.model.particle import Particle, ParticleShape
from mcstudio.validate import validate
from mcstudio.visual import EditSession, ParticleEditor
from mcstudio.visual.particle import PRESETS, fly


@pytest.fixture
def session():
    return EditSession(ModProject("gems", "Gems"))


def java_of(particle, tmp_path, loader="fabric"):
    project = ModProject("gems", "Gems")
    project.add_particle(particle)
    out = export_project(project, loader, tmp_path)
    return {p.name: p.read_text() for p in out.rglob("*.java")}, out


class TestModel:
    def test_save_files(self, tmp_path):
        project = ModProject("gems", "Gems")
        project.add_particle(Particle("puff", ParticleShape.CONE, colors=[1, 2], fade_out=True))
        project.save(tmp_path / "gems.json")
        again = ModProject.load(tmp_path / "gems.json")
        assert again.particles == project.particles and again.particles[0].shape == ParticleShape.CONE
        with pytest.raises(ValueError, match="Duplicate"):
            project.add_particle(Particle("puff"))

    @pytest.mark.parametrize("values", [
        {"count": 0}, {"count": 1001}, {"speed": -1}, {"spread": -0.1}, {"size": 101}, {"angle": 181}, {"scale": 0}, {"colors": []},
        {"colors": [0x1000000]}, {"min_lifetime": 0}, {"min_lifetime": 50}, {"gravity": 101}, {"shape": "star"}, {"speed": float("nan")},
    ])
    def test_limits(self, values):
        with pytest.raises(ValueError):
            Particle("puff", **values)

    def test_problems(self):
        project = ModProject("gems", "Gems")
        for particle_id in ("a-b", "a_b", "con"):
            project.add_particle(Particle(particle_id))
        found = [(p.where, p.message) for p in validate(project)]
        assert any(w == "particle 'a_b'" and "same Java name" in m for w, m in found)
        assert any(w == "particle 'con'" and "Windows" in m for w, m in found)


class TestExport:
    def test_plain(self, tmp_path):
        java, out = java_of(Particle("puff", colors=[0xFF8000], min_lifetime=20, max_lifetime=20, collision=False), tmp_path)
        puff = java["PuffParticle.java"]
        assert "setColor(1.0000f, 0.5020f, 0.0000f);" in puff and "lifetime = 20;" in puff and "hasPhysics = false;" in puff
        assert "tick()" not in puff and "getLightColor" not in puff
        assets = next(out.rglob("assets/gems"))
        assert json.loads((assets / "particles/puff.json").read_text()) == {"textures": ["gems:puff"]}
        assert (assets / "textures/particle/puff.png").exists()

    def test_everything(self, tmp_path):
        java, _ = java_of(Particle("puff", colors=[0xFF0000, 0x00FF00], fade_out=True, glowing=True), tmp_path)
        puff = java["PuffParticle.java"]
        assert "COLORS = {0xFF0000, 0x00FF00};" in puff and "setAlpha(1 - life);" in puff and "return 0xF000F0;" in puff
        assert "lifetime = 20 + random.nextInt(21);" in puff

    @pytest.mark.parametrize("shape, code", [
        ("point", "Vec3 place = Vec3.ZERO;"), ("sphere", "Vec3 place = way.scale(1.0);"), ("ring", "Math.PI * i / 20;"),
        ("cone", "Math.acos("), ("line", "new Vec3(0, 1.0 * i / 19, 0)"),
    ])
    def test_shapes(self, tmp_path, shape, code):
        java, _ = java_of(Particle("puff", shape), tmp_path)
        assert code in java["GemsParticles.java"] and "spawnPuff(ServerLevel level, double x" in java["GemsParticles.java"]

    @pytest.mark.parametrize("loader, call", [
        ("fabric", "ParticleFactoryRegistry.getInstance().register(GemsParticles.PUFF, PuffParticle.Provider::new);"),
        ("quilt", "ParticleFactoryRegistry.getInstance().register(GemsParticles.PUFF, PuffParticle.Provider::new);"),
        ("neoforge", "event.registerSpriteSet(GemsParticles.PUFF.get(), PuffParticle.Provider::new);"),
        ("forge", "event.registerSpriteSet(GemsParticles.PUFF.get(), PuffParticle.Provider::new);"),
    ])
    def test_registration(self, tmp_path, loader, call):
        java, _ = java_of(Particle("puff"), tmp_path, loader)
        assert call in java["GemsClient.java"] and "GemsParticles.register(" in java["Gems.java"]

    @pytest.mark.parametrize("version", ["1.21.4", "1.20.4"])
    def test_architectury_leaves_it_to_the_loaders(self, tmp_path, version):
        """Architectury 15.0.3 has a registry for this that does nothing, so no particle would ever be drawn."""
        project = ModProject("gems", "Gems", mc_version=version)
        project.add_particle(Particle("puff"))
        root = export_project(project, "architectury", tmp_path)
        java = {p.name: p.read_text() for p in root.rglob("*.java")}
        assert not any("ParticleProviderRegistry" in text for text in java.values())
        assert "getInstance().register(GemsParticles.PUFF.get(), PuffParticle.Provider::new);" in java["GemsFabricParticles.java"]
        assert "GemsFabricParticles.register();" in java["GemsFabricClient.java"]
        for loader in ("NeoForge", "Forge")[:1 if version == "1.21.4" else 2]:
            assert "event.registerSpriteSet(GemsParticles.PUFF.get(), " in java[f"Gems{loader}Particles.java"]
            assert f"Dist.CLIENT) Gems{loader}Particles.register(modEventBus);" in java[f"Gems{loader}.java"]


class TestEditor:
    def test_values(self, session):
        editor = ParticleEditor.create(session, "puff", count=5)
        for count in (10, 20):
            editor.set(count=count, drag="count")
        session.undo()
        assert editor.particle.count == 5
        for change in (lambda: editor.set(count=0), lambda: editor.set(wind=1), lambda: editor.use_preset("rain"),
                       lambda: editor.remove_color(0), lambda: editor.set_color(4, 0), lambda: ParticleEditor(session, "x"),
                       lambda: ParticleEditor.create(session, "puff"), lambda: editor.alive_at_once(0)):
            with pytest.raises(ValueError):
                change()
        assert session.undo_label == "Add particle puff"

    def test_presets(self, session):
        editor = ParticleEditor.create(session, "puff")
        for name, values in PRESETS.items():
            editor.use_preset(name)
            assert all(getattr(editor.particle, k) == v for k, v in values.items())
            assert editor.problems() == [] and editor.preview()
        editor.add_color(1)
        assert 1 not in PRESETS["beam"]["colors"]

    def test_gradient(self, session):
        editor = ParticleEditor.create(session, "puff", colors=[0xFF0000])
        assert editor.color_at(0.7) == 0xFF0000
        editor.add_color(0x0000FF)
        editor.add_color(0x00FF00, at=1)
        assert [editor.color_at(t) for t in (0, 0.25, 0.5, 1, 9)] == [0xFF0000, 0x808000, 0x00FF00, 0x0000FF, 0x0000FF]
        editor.set_color(0, 0)
        editor.remove_color(1)
        assert editor.particle.colors == [0, 0x0000FF]

    def test_flying(self):
        particle = Particle("puff", gravity=1.0)
        assert fly(particle, (0, 10, 0), (0.1, 0, 0), 2) == pytest.approx((0.198, 10 - 0.04 - 0.0792, 0))
        assert fly(particle, (0, 0.05, 0), (0.1, 0, 0), 100, ground=0) == fly(particle, (0, 0.05, 0), (0.1, 0, 0), 9, ground=0)
        assert fly(particle, (0, 0.05, 0), (0, 0, 0), 100, ground=0)[1] == pytest.approx(0)
        assert fly(Particle("puff", gravity=1.0, collision=False), (0, 0.05, 0), (0, 0, 0), 100, ground=0)[1] < -10

    def test_preview(self, session):
        editor = ParticleEditor.create(session, "puff", min_lifetime=5, max_lifetime=10, fade_out=True, count=50)
        frames = editor.preview()
        assert len(frames) == 11 and len(frames[0]) == 50 and 0 < len(frames[10]) < 50
        assert frames[0][0].alpha == 1 and frames[10][0].alpha == 0
        assert editor.preview() == frames != editor.preview(seed=1)

    def test_shapes(self, session):
        editor = ParticleEditor.create(session, "puff", count=40, size=2.0, speed=0.5)

        def starts(shape):
            editor.set(shape=shape)
            return editor.burst()

        for place, speed in starts("sphere"):
            assert math.hypot(*place) == pytest.approx(2) and speed == pytest.approx([v / 4 for v in place])
        assert all(place[1] == 0 and math.hypot(*place) == pytest.approx(2) for place, _ in starts("ring"))
        assert all(speed[1] >= 0.5 * math.cos(math.radians(25)) - 1e-9 for _, speed in starts("cone"))
        assert [starts("line")[i][0] for i in (0, -1)] == [(0, 0, 0), (0, 2, 0)]
        assert all(place == (0, 0, 0) for place, _ in starts("point"))

    def test_alive_at_once(self, session):
        editor = ParticleEditor.create(session, "puff", count=100, max_lifetime=40)
        assert (editor.alive_at_once(1), editor.alive_at_once(20), editor.alive_at_once(100)) == (4100, 300, 100)
