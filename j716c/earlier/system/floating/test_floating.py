"""python3 -IB test_floating.py [results.json]. Pure Python, offline, one core."""
import collections
import hashlib
import json
import pathlib
import re
import sys
import unittest
here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import model as m
import reproduce
import scenes

root = here.parents[2]
REVIEW = here.parent / "workspacereview"
BASES = {
    "candidate": (REVIEW / "candidate/cutout.lua", "dfd003a72898788a45770b54a76238a6199ba32629912b5434a7b25f2cb727bf",
                  "c6bbeff05e9f0b612446970c957c58702f9498a60a3e2d473efe67ac0ecc9bcf"),
    "installed": (root / "summit/cutout/cutout.lua", "210c09e1e083c3832de31f67a53377970f987d832ab06e2dc713e7a28c863cf8",
                  "c4e897b4e0678604d91da8e5f215a1558f439311b78ac0750a8a4f73be8bcb1c"),
}
RESULTS = {}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def apply(base, patch):
    """A strict unified-diff apply: every context and removed line has to match."""
    src, out, at = base.splitlines(True), [], 0
    for line in patch.splitlines(True)[2:]:
        if line.startswith("@@"):
            start = int(re.match(r"@@ -(\d+)", line).group(1)) - 1
            out += src[at:start]
            at = start
        elif line[0] == "+":
            out.append(line[1:])
        else:
            assert src[at] == line[1:], (at, line)
            if line[0] == " ":
                out.append(line[1:])
            at += 1
    return "".join(out + src[at:])


def rounds(modules, count, names, **o):
    """Every module against stock on the same random sequences."""
    out = {c.__name__: collections.Counter() for c in modules}
    for seed in range(1, count + 1):
        p = m.plan(seed, 40, names)
        a = m.play(None, p, remember=True, **o)[0]
        for c in modules:
            b, left, wakes = m.play(c, p, remember=True, **o)
            r = m.compare(p, a, b)
            t = out[c.__name__]
            t["differ"] += bool(r and r[0] == "bad")
            t["deliberate"] += bool(r and r[0] != "bad")
            t["wrong strip"] += sum(x[1] != x[2] for x in b[:r[1] if r else None])
            t["left over"] += left
            t["idle wakeups"] += wakes
    return {k: dict(v) for k, v in out.items()}


class Port(unittest.TestCase):
    def test_reproduces_saved_cpp_results(self):
        saved = (REVIEW / "evidence/compare.txt").read_text()
        block = lambda h: re.split(r"\n(?:example|==|-- )", saved.split(h + "\n", 1)[1])[0].strip()
        for module, head in ((m.Installed, "== ../../cutout/cutout.lua"), (m.Candidate, "== candidate/cutout.lua")):
            text, examples, bad = reproduce.report(module, head[3:], show=12)
            self.assertEqual(text.split("\n", 1)[1], block(head))
            RESULTS[f"port {module.__name__}"] = {"sequences": 2000, "differ": len(bad), "same as saved": True}
        first = saved[saved.index("-- sequence"):]
        self.assertEqual("\n".join(examples), first[:first.index("\nsequences 2000")])


class Behaviour(unittest.TestCase):
    def test_named(self):
        for c in (m.Installed, m.InstalledFloating, m.Candidate, m.RestoreAfter, m.Patched):
            r = scenes.scenes(c)
            RESULTS[f"named {c.__name__}"] = {"passed": sum(x[2] == x[3] for x in r), "of": len(r), "failed": [f"{x[0]}: {x[1]}" for x in r if x[2] != x[3]]}
        self.assertEqual(RESULTS["named Patched"]["failed"], [])
        failed = " ".join(RESULTS["named InstalledFloating"]["failed"])
        self.assertNotRegex(failed, "floating|titlebar|game")

    def test_random_normal_workspace(self):
        r = RESULTS["random, normal workspace, with carrying"] = rounds((m.Installed, m.Candidate, m.Patched), 1000, m.MORE)
        self.assertLess(r["Patched"]["differ"], r["Candidate"]["differ"] / 2)
        for k in ("wrong strip", "left over", "idle wakeups"):
            self.assertEqual(r["Patched"][k], 0)

    def test_random_as_reviewed(self):
        r = RESULTS["random, the review's actions"] = rounds((m.Candidate, m.Patched), 2000, m.NAMES)
        self.assertLess(r["Patched"]["differ"], r["Candidate"]["differ"] / 2)

    def test_random_floating_workspace(self):
        r = RESULTS["random, floating workspace, titlebars"] = rounds(
            (m.Installed, m.InstalledFloating, m.Candidate, m.RestoreAfter, m.Patched), 1000, m.MORE, floating=(1, 2), titles=True)
        self.assertLess(r["Patched"]["differ"], r["Candidate"]["differ"] / 5)
        for k in ("wrong strip", "left over", "idle wakeups"):
            self.assertEqual(r["Patched"][k], 0)

    def test_costs(self):
        def cost(module, floating, before, action):
            s = m.Rig(module, floating, True)
            before(s); s.run(200)
            a = s.messages, s.wakes, s.sim.rechecks, s.sim.guarded
            action(s); s.run(200)
            return [x - y for x, y in zip((s.messages, s.wakes, s.sim.rechecks, s.sim.guarded), a)]

        def game(s):
            s.g = s.sim.open(1, 1, True); s.g.game = True; s.run(); s.sim.client(s.g, True)
        for label, f, before, action in (
                ("F11 on", (), lambda s: s.sim.open(1), lambda s: s.sim.client(s.sim.windows[0], True)),
                ("F11 in a game", (), lambda s: (game(s), s.run(), s.sim.client(s.g, False)), lambda s: s.sim.client(s.g, True)),
                ("F11 out of a game", (), game, lambda s: s.sim.client(s.g, False)),
                ("Alt+Tab from a full-screen game to a tiled window", (), lambda s: (s.sim.open(2), game(s)), lambda s: s.sim.focus(s.sim.windows[0])),
                ("window opens over a full-screen game, floating workspace", (1,), game, lambda s: s.sim.open(2, 1, True))):
            RESULTS[f"cost, {label}"] = {"columns": "messages to apps, timer wakeups, idle rechecks, real idle changes",
                                         **{c.__name__ if c else "stock": cost(c, f, before, action) for c in (None, m.Installed, m.Candidate, m.RestoreAfter, m.Patched)}}
        r = RESULTS["cost, window opens over a full-screen game, floating workspace"]
        self.assertEqual(r["Patched"][0], r["stock"][0])
        self.assertEqual(r["Patched"][3], 0)


class Faults(unittest.TestCase):
    def test_each_part_is_needed(self):
        P = m.Patched

        class NoBar(P):
            def __init__(self, rig):
                super().__init__(rig); self.sim.no_bar = False

        class Unset(P):
            unset_maximized = m.Installed.unset_maximized

        class Inherit(P):
            def inherited(self, w): return False

        class Forget(P):
            hand_over = m.Candidate.hand_over

        class Always(P):
            def heir(self, w): return super().heir(w) or w

        class External(P):
            record = lambda self, *_: None

        class Undo(P):
            stop = m.Installed.stop

        class Unasked(P):
            def inherited(self, w): return True
        for c, text in ((NoBar, "titlebar rule missing"), (Unset, "unset still obeyed"), (Inherit, "carried window not adopted"),
                        (Forget, "toolbar view forgotten"), (Always, "toolbar view remembered after leaving"),
                        (External, "maximize on the external display not recorded"), (Undo, "undo leaves a tag"), (Unasked, "maximized never recorded")):
            r = scenes.scenes(c)
            bad = [x[1] for x in r if x[2] != x[3]]
            RESULTS.setdefault("faults caught", {})[text] = bad
            self.assertTrue(bad, text)


class Files(unittest.TestCase):
    def test_patches(self):
        for name, (path, old, new) in BASES.items():
            base = path.read_bytes()
            self.assertEqual(sha(base), old, f"{name} changed since this patch was made")
            done = apply(base.decode(), (here / f"{name}.patch").read_text())
            self.assertEqual(sha(done.encode()), new)
            RESULTS.setdefault("files", {})[name] = {"base": old, "patched": new}
            code = re.sub(r'--[^\n]*|"[^"\n]*"', "", done)  # blocks still balance
            count = lambda w: len(re.findall(rf"\b(?:{w})\b", code))
            self.assertEqual(count("function|then|do") - count("elseif"), count("end"))
        self.assertEqual((here / "candidate/cutout.lua").read_text(), apply(BASES["candidate"][0].read_text(), (here / "candidate.patch").read_text()))


if __name__ == "__main__":
    out = sys.argv.pop() if len(sys.argv) > 1 else None
    done = unittest.main(exit=False, verbosity=2).result
    if out:
        pathlib.Path(out).write_text(json.dumps(RESULTS, indent=1) + "\n")
    sys.exit(not done.wasSuccessful())
