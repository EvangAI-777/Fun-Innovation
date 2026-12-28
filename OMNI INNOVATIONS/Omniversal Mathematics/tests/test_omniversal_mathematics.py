"""The math playground: the page stands on its own, and its math is right.

The math block of the page runs in Node exactly as it is, and Python works out the same things its own way.
"""

import json
import math
import re
import shutil
import subprocess
from itertools import permutations
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1]
PAGE = (FOLDER / "omniversal-mathematics.html").read_text(encoding="utf-8")
NOTATION = (FOLDER / "MATHME.md").read_text(encoding="utf-8")
MATH = re.search(r'<script id="math">(.*?)</script>', PAGE, re.S)[1]


def js(expression):
    if not shutil.which("node"):
        pytest.skip("needs Node")
    program = MATH + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


class TestPage:
    def test_stands_on_its_own(self):
        assert not re.search(r"""(?:src|href)=["'](?:https?:)?//(?!evangai-777\.github\.io)""", PAGE)
        assert "fetch(" not in PAGE and "innerHTML" not in PAGE

    def test_every_tab_has_its_room(self):
        rooms = re.findall(r'role="tab" id="tab-(\w+)" aria-controls="(\w+)"', PAGE)
        assert [a for a, _ in rooms] == [b for _, b in rooms] == ["proofs", "numbers", "algebra", "paths", "categories"]
        for room, _ in rooms:
            assert f'id="{room}" role="tabpanel" aria-labelledby="tab-{room}"' in PAGE

    def test_opens_at_the_top(self):
        """The address names the open room. Without this, a browser scrolls past the title and the tabs."""
        assert re.search(r"section\.room \{[^}]*scroll-margin-top: 100vh;", PAGE)

    def test_ids_exist_once(self):
        ids = re.findall(r'\sid="([\w-]+)"', PAGE)
        assert len(ids) == len(set(ids))
        assert set(re.findall(r"\$\('([\w-]+)'\)", PAGE)) <= set(ids)

    def test_every_picture_says_what_it_shows(self):
        for tag in re.findall(r"<(?:svg|canvas)[^>]*>", PAGE):
            assert 'role="img"' in tag and "aria-label" in tag, tag

    def test_the_docs_know_the_page(self):
        assert "omniversal-mathematics.html" in NOTATION


class TestNumbers:
    def test_primes(self):
        slow = [n for n in range(2000) if n > 1 and all(n % d for d in range(2, math.isqrt(n) + 1))]
        assert js("[...MathCore.sieve(1999)].flatMap((p, n) => p ? [n] : [])") == slow
        assert js("[0, 1, 2].map(n => MathCore.sieve(n).length)") == [1, 2, 3]

    def test_factors(self):
        found = js("[...Array(3000).keys()].map(n => n ? MathCore.factor(n) : [0])")
        assert all(math.prod(f) == n for n, f in enumerate(found))
        assert found[475] == [5, 5, 19] and found[1] == [] and found[2999] == [2999]

    def test_spiral_goes_one_step_at_a_time_and_nowhere_twice(self):
        way = js("[...Array(2601).keys()].map(n => MathCore.ulam(n + 1))")
        assert way[:9] == [[0, 0], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]]
        assert len({tuple(p) for p in way}) == 2601 and max(abs(x) for p in way for x in p) == 25
        assert all(abs(a - c) + abs(b - d) == 1 for (a, b), (c, d) in zip(way, way[1:]))

    @pytest.mark.parametrize("a,b", [(45, 28), (100, 75), (9999, 1), (7, 7), (610, 377)])
    def test_euclid_fills_the_rectangle(self, a, b):
        steps = js(f"MathCore.euclid({a}, {b})")
        assert sum(s["squares"] * s["b"] ** 2 for s in steps) == a * b
        assert steps[-1]["b"] == js(f"MathCore.gcd({a}, {b})") == math.gcd(a, b)

    def test_collatz(self):
        way = js("MathCore.collatz(27)")
        assert len(way) - 1 == 111 and max(way) == 9232 and way[-1] == 1
        assert js("Math.max(...[...Array(9999).keys()].map(n => MathCore.collatz(n + 1).length))") < 1000


GROUPS = {"cyclic(12)": (12, True), "dihedral(3)": (6, False), "dihedral(4)": (8, False), "dihedral(6)": (12, False), "symmetric(3)": (6, False),
          "quaternions()": (8, False), "product(MathCore.cyclic(2), MathCore.cyclic(3))": (6, True)}


class TestGroups:
    @pytest.mark.parametrize("make", GROUPS)
    def test_is_a_group(self, make):
        size, abelian = GROUPS[make]
        g = js(f"(g => ({{ n: g.labels.length, names: new Set(g.labels).size, ok: MathCore.isGroup(g), abelian: MathCore.abelian(g) }}))(MathCore.{make})")
        assert g == {"n": size, "names": size, "ok": True, "abelian": abelian}

    @pytest.mark.parametrize("make", GROUPS)
    def test_lagrange(self, make):
        found = js(f"(g => g.labels.map((_, a) => [MathCore.order(g, a), MathCore.generate(g, [a]).length]))(MathCore.{make})")
        assert all(order == built and GROUPS[make][0] % order == 0 for order, built in found)

    def test_quaternions_say_what_hamilton_carved_into_the_bridge(self):
        assert js("(g => { const at = x => g.labels.indexOf(x), m = (a, b) => g.labels[g.table[at(a)][at(b)]];"
                  " return [m('i', 'i'), m('j', 'j'), m('k', 'k'), m(m('i', 'j'), 'k'), m('i', 'j'), m('j', 'i')]; })(MathCore.quaternions())") == ["-1"] * 4 + ["k", "-k"]

    def test_the_shape_moves_like_the_table(self):
        """Doing two moves to the corners one after the other is the move that the table names."""
        assert js("""[3, 4, 6].every(n => { const g = MathCore.dihedral(n), go = (a, i) => { const { turn, flip } = g.moves.of(a); return (((flip ? -i : i) + turn) % n + n) % n; };
            return g.table.every((row, a) => row.every((x, b) => [...Array(n).keys()].every(i => go(b, go(a, i)) === go(x, i)))); })""")

    def test_s3_is_all_orders_of_three(self):
        assert js("MathCore.symmetric(3).labels.length") == len(list(permutations(range(3))))
        assert js("(g => [MathCore.normal(g, MathCore.generate(g, [1])), MathCore.normal(g, MathCore.generate(g, [3]))])(MathCore.dihedral(3))") == [True, False]


class TestPaths:
    def state(self, text):
        return js(f"(p => p.error || p.steps[p.steps.length - 1].state)(MathCore.parsePath({json.dumps(text)}))")

    def test_the_example_from_the_notation(self):
        want = {"d": 3, "theta": 90, "phi": 0, "p": 1, "wave": "collapsed", "b": 1, "marks": 1, "mode": "normal"}
        assert self.state("Earth ⟿ ⊕[3]⟲[90°]◬⊠∿ ⟿ Celestial_Realm") == want
        assert self.state("Earth -> ascend[3] cw[90] boundary intersect wave -> Celestial_Realm") == want

    def test_every_symbol_and_word_of_the_notation(self):
        rows = re.findall(r"^\| `(.)(\[.*?\])?` \| `(\w+)(?:\[.*?\])?` \| (?:`(\w+)(?:\[.*?\])?`|--) \|", NOTATION, re.M)
        assert len(rows) == 14
        for symbol, _, long, short in rows:
            for word in filter(None, (symbol, long, short, long.upper())):
                assert js(f"MathCore.parsePath({json.dumps(word)}).steps?.[0].symbol") == symbol, word

    def test_the_laws_of_the_notation(self):
        assert self.state("⇄⇄")["p"] == 1 and self.state("∿∿")["wave"] == "expanded" and self.state("◬◬◬")["b"] == 3
        void = self.state("⊕[5]⟲[30]⥁[20]⇄◬∅")
        assert (void["d"], void["theta"], void["phi"], void["p"], void["b"], void["wave"]) == (0, 0, 0, 1, 0, "collapsed")
        assert self.state("⟳[90]⟳[300]")["theta"] == 330 and self.state("⊕")["d"] == 1

    @pytest.mark.parametrize("text", ["A -> fly[3] -> B", "⊕[x]", "⊕[1.5]", "∿[2]", "A -> B", "⊕[]", "⊕[1]" * 201])
    def test_nonsense_gets_an_answer(self, text):
        assert isinstance(js(f"MathCore.parsePath({json.dumps(text)}).error"), str)

    def test_a_circle_comes_back(self):
        """Eight turns of 45° go all the way around. Turning alone doesn't change the height."""
        points = js("MathCore.trace(MathCore.parsePath('⟲[45]'.repeat(8)))")
        assert math.hypot(points[-1]["x"], points[-1]["y"]) < 1e-9 and {p["z"] for p in points} == {0}
        assert js("MathCore.trace(MathCore.parsePath('⊕[4]⊕[2]∅')).map(p => p.z)") == [0, 4, 6, 0]


class TestCategories:
    def test_composition(self):
        assert js("MathCore.compose([10, 20, 30], [2, 0, 0, 1])") == [30, 10, 10, 20]
        assert js("""[...Array(200)].every(() => { const f = () => [0, 0, 0].map(() => Math.floor(Math.random() * 3)), [a, b, c] = [f(), f(), f()], o = MathCore.compose;
            return o(o(c, b), a).join() === o(c, o(b, a)).join(); })""")

    def test_it_says_where_a_diagram_breaks(self):
        arrows = "{ f: { map: [0, 1] }, g: { map: [1, 0] }, h: { map: [1, 1] } }"
        assert js(f"MathCore.commutes({arrows}, [[['f', 'g'], ['h']]])") == {"ok": False, "at": 1, "one": ["f", "g"], "other": ["h"], "a": 0, "b": 1}
        assert js(f"MathCore.commutes({arrows.replace('[1, 1]', '[1, 0]')}, [[['f', 'g'], ['h']]])") == {"ok": True}
