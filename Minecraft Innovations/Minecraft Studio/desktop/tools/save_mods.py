"""Saves mods the way the Python side reads and writes them, for the tests of the Kotlin side.

It takes the example mod apart into its things. Each gets saved as it is, with every value left out once, and with every
value changed to something else. Next to it goes what Python makes of it, or the words it refuses it with. What a bare mod
has anyway is left out there. Python lets a null pass in many places where it means nothing. Kotlin may refuse those, so
they are marked. With --all, values that were in another thing of the same kind already get their turn too.
"""
import copy, gzip, json, sys, tempfile
from pathlib import Path
import mcstudio.app
from mcstudio.model.project import ModProject

OTHERS = {bool: [], int: [-1, 0, 7, 100000], float: [-3.5, 0, 0.00001, 250.0, 3e16], str: ["", "No good!", "gem", "it's"], list: [[]], dict: [{}]}


BARE = ModProject("gems", "Gems").to_dict()


def places(value, at=()):
    """Every value in a thing, by the way to it. One of each kind of thing in a list is enough."""
    for key, inner in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
        yield (*at, key)
        yield from places(inner, (*at, key))


def shape(value):
    return sorted((k, shape(v)) for k, v in value.items()) if isinstance(value, dict) else type(value).__name__


def changes(thing, seen):
    """The thing itself, and then with one change each, and whether that is a null. ``seen`` has the places that had their turn."""
    yield thing, False
    yield {**thing, "not_a_real_name": 1}, False
    for *way, last in places(thing):
        kinds, inside = [], thing
        for step in (*way, None):
            if isinstance(inside, dict):
                kinds += [inside.get(k) for k in ("type", "kind", "widget_type", "entry_type")]
            inside = inside[step] if step is not None else None
        place = str(([0 if isinstance(step, int) else step for step in (*way, last)], kinds))
        if place in seen:
            continue
        if "--all" not in sys.argv:
            seen.add(place)
        def put(*new):
            changed = inside = copy.deepcopy(thing)
            for step in way:
                inside = inside[step]
            if new:
                inside[last] = new[0]
            else:
                del inside[last]
            return changed
        old = thing
        for step in (*way, last):
            old = old[step]
        yield put(), False
        yield put(None), True
        for new in [not old] if isinstance(old, bool) else OTHERS.get(type(old), []):
            yield put(new), False


def result(mod, folder):
    """What the mod is after opening and saving it, or the words Python refuses it with. No words when they are Python's own."""
    file = folder / "mod.json"
    file.write_text(json.dumps(mod), "utf-8")
    try:
        saved = json.loads(ModProject.load(file).save(file).read_text("utf-8"))
        return {"saved": {k: v for k, v in saved.items() if v != BARE.get(k)}}
    except ValueError as error:
        return {"refused": "" if "is not a valid" in str(error) else str(error)}
    except (KeyError, TypeError, AttributeError):
        return {"refused": ""}


def main(out):
    example = json.loads((Path(mcstudio.app.__file__).parent / "example_mod.json").read_text("utf-8"))
    bare = {"mod_id": "gems", "name": "Gems"}
    seen, cases = set(), []
    with tempfile.TemporaryDirectory() as folder:
        def add(mod, null=False):
            text = json.dumps(mod)
            if text not in seen:
                seen.add(text)
                cases.append({"mod": mod, **({"null": True} if null else {}), **result(mod, Path(folder))})
        for changed, null in changes({k: v for k, v in example.items() if not isinstance(v, (list, dict))}, set()):
            add(changed, null)
        add(bare)
        add({**bare, "name": 'Ünï "\\/\b\f\n\r\t\x7f\u2028 🐔', "authors": ["Charlie", "Claude"]})
        for group, things in example.items():
            if isinstance(things, dict):
                for changed, null in changes({group: things}, set()):
                    add({**bare, **changed}, null)
            elif isinstance(things, list) and group != "authors":
                add({**bare, group: [things[0], things[0]]})
                shapes, had = set(), set()
                for thing in things:
                    if group == "structure_pieces":  # a few blocks are enough
                        thing = {**thing, "blocks": dict(list(thing["blocks"].items())[:2])}
                    if str(shape(thing)) not in shapes:
                        shapes.add(str(shape(thing)))
                        for changed, null in changes(thing, had):
                            add({**bare, group: [changed]}, null)
    text = json.dumps(cases, separators=(",", ":"))
    (out / "mods.json.gz").write_bytes(gzip.compress(text.encode(), mtime=0))
    print(len(cases), "mods,", sum("refused" in c for c in cases), "of them refused")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
