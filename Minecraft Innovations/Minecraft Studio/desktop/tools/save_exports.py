"""Saves what the Python side exports, for the test that the Kotlin side exports the same files.

Takes the mods that save_mods.py left in a folder. Each goes to one loader and one Minecraft version, and the next mod to the
next one, so all of them get their turn. The example mod goes everywhere. Next to a mod is a hash of all its files, or the
words Python refuses it with. These help to find a difference:

    --files       save the files themselves, so the test can say which line is different
    --everywhere  every mod goes to every loader and version
"""
import gzip, hashlib, json, re, sys, tempfile
from multiprocessing import Pool
from pathlib import Path
import mcstudio.app
from mcstudio.export import export_project
from mcstudio.export.architectury import ArchitecturyExporter
from mcstudio.export.fabric import FabricExporter
from mcstudio.export.forge import ForgeExporter
from mcstudio.export.neoforge import NeoForgeExporter
from mcstudio.export.quilt import QuiltExporter
from mcstudio.model.project import ModProject
from mcstudio.png import read_png

PACKS = ["1.21.4", "1.21.3", "1.21.1", "1.20.6", "1.20.4", "1.20.2", "1.20.1"]
PLACES = [(target, version) for target, versions in {
    "fabric": FabricExporter.versions, "quilt": QuiltExporter.versions, "neoforge": NeoForgeExporter.versions,
    "forge": ForgeExporter.versions, "architectury": ArchitecturyExporter.versions, "datapack": PACKS, "resourcepack": PACKS,
}.items() for version in versions if version in PACKS]  # the ones that the new window can write so far

# Java that Python writes for a value that `mcstudio check` refuses. It means nothing, so nobody has to write the same
NONSENSE = re.compile(r"= (None|True|False);|\bNonef")


def shown(file):
    """A text as it is, and anything else by what is in it. How well a file is packed doesn't matter."""
    content = file.read_bytes()
    if file.suffix == ".png":
        width, height, pixels = read_png(content, 100000)
        content = f"{width} {height} ".encode() + bytes(pixels)
    elif file.suffix == ".nbt":
        content = gzip.decompress(content)
    elif file.suffix != ".ogg":
        return content.decode()
    return "#" + hashlib.sha256(content).hexdigest()


def result(job):
    mod, number, null, target, version = job
    row = {"mod": number, "target": target, "version": version, **({"null": True} if null else {})}
    with tempfile.TemporaryDirectory() as folder:
        file, out = Path(folder, "mod.json"), Path(folder, "out")
        file.write_text(json.dumps({**mod, "mc_version": version}), "utf-8")
        try:
            export_project(ModProject.load(file), target, out)
        except ValueError as error:
            words, _, supported = str(error).partition("Supported: ")
            # The new window can't write all of them yet, so it doesn't say that it can
            known = ", ".join(v for v in supported.split(", ") if v in PACKS)
            return {**row, "refused": f"{words}Supported: {known}" if supported else words}
        except (KeyError, TypeError, AttributeError):  # a value that nothing can be made of
            return None
        files = {path.relative_to(out).as_posix(): shown(path) for path in out.rglob("*") if path.is_file()}
    if any(NONSENSE.search(text) for path, text in files.items() if path.endswith(".java")):
        return None
    if "--files" in sys.argv:
        return {**row, "files": files}
    return {**row, "tree": hashlib.sha256("\0".join(f"{path}\0{files[path]}" for path in sorted(files)).encode()).hexdigest()[:16]}


def main(folder):
    example = json.loads((Path(mcstudio.app.__file__).parent / "example_mod.json").read_text("utf-8"))
    jobs = [(example, "example", False, *place) for place in PLACES + [("fabric", "1.19.2"), ("architectury", "1.20.1")]]
    for number, case in enumerate(json.loads(gzip.decompress((folder / "mods.json.gz").read_bytes()))):
        if "refused" not in case:
            places = PLACES if "--everywhere" in sys.argv else [PLACES[number % len(PLACES)]]
            jobs += [(case["mod"], number, case.get("null"), *place) for place in places]
    count = 0
    with Pool() as pool, open(folder / "exports.json.gz", "wb") as file, gzip.GzipFile("", "wb", fileobj=file, mtime=0) as out:
        for row in pool.imap(result, jobs, 16):
            if row:
                out.write(json.dumps(row, separators=(",", ":")).encode() + b"\n")
                count += 1
    print(count, "exports")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
