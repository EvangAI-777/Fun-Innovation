"""Saves the village and the particles, the way the Python side works them out, for the two prototype windows."""
import json, sys
from pathlib import Path
from mcstudio.app import scene, window
from mcstudio.model.project import ModProject
from mcstudio.visual import EditSession, ParticleEditor
out = Path(sys.argv[1])
p = ModProject.load(window.EXAMPLE)
blocks = scene.village(p, p.structures[0].structure_id, window.EXAMPLE_SEED)
names = sorted(set(blocks.values()))
number = {n: i for i, n in enumerate(names)}
low = [min(k[i] for k in blocks) for i in range(3)]
flat = [v for (x, y, z), s in sorted(blocks.items()) for v in (x - low[0], y - low[1], z - low[2], number[s])]
sep = (",", ":")
(out / "village.json").write_text(json.dumps({"seed": window.EXAMPLE_SEED, "names": names, "blocks": flat}, separators=sep), "utf-8")
session, found = EditSession(p), {}
for q in p.particles:
    frames = ParticleEditor(session, q.particle_id).preview(seed=3, ground=None)[:70]
    found[q.particle_id] = [[v for d in f for v in (round(d.x, 2), round(d.y, 2), round(d.z, 2), d.color, round(d.alpha, 2))] for f in frames]
(out / "sparkles.json").write_text(json.dumps(found, separators=sep), "utf-8")
print(len(blocks), "blocks", {k: (len(v), max(map(len, v)) // 5) for k, v in found.items()})
