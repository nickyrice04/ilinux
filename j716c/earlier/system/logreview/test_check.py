"""python3 -IBS test_check.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import decide, parse, split_builds, study  # noqa: E402

HEAD = "# ninja log v7\n"
T0 = 1_797_930_000_000


def log(*builds):
    """Each build: (minutes after T0, [(start, end, output[, hash[, late]])])."""
    out = HEAD
    for minutes, rows in builds:
        for start, end, name, *more in rows:
            digest, late = (more + ["a", 0][len(more):])
            at = (T0 + minutes * 60_000 + start + late) * 1_000_000
            out += "%d\t%d\t%d\t%s\t%s\n" % (start, end, at, name, digest)
    return out


# Two jobs, one long object started last: 60 ms of work could fit 1000 ms.
FULL = [(0, 200, "a.o"), (0, 200, "b.o"), (200, 400, "c.o"),
        (200, 1200, "big.o")]


class Checker(unittest.TestCase):
    def answer(self, text, same=True, memory=True):
        return decide(text, same, memory)[0]

    def test_offer_needs_every_condition(self):
        text = log((0, FULL))
        self.assertEqual(self.answer(text), "offer")
        self.assertEqual(self.answer(text, same=False), "ordinary")
        self.assertEqual(self.answer(text, memory=False), "ordinary")
        self.assertEqual(decide(text)[0], "ordinary")

    def test_unusable_logs(self):
        good = log((0, FULL))
        for text in ("", HEAD, good.replace("v7", "v8"), good + "12\t9",
                     good + "9\t3\t5\tx.o\ta\n", good + "a\tb\tc\td\te\n",
                     good + "0\t5\t0\tx.o\ta\n"):
            self.assertEqual(self.answer(text), "ordinary", text[-20:])

    def test_builds_are_told_apart_without_order(self):
        text = log((0, FULL), (5, [(0, 210, "a.o")]))
        lines = text.splitlines()
        shuffled = "\n".join([lines[0], *reversed(lines[1:])])
        for t in (text, shuffled):
            self.assertEqual(sorted(map(len, split_builds(parse(t)))), [1, 4])

    def test_restat_time_stays_in_its_build(self):
        rows = FULL + [(100, 700, "gen.h", "a", 550)]
        self.assertEqual(len(split_builds(parse(log((0, rows))))), 1)

    def test_long_command_after_a_short_build_is_separate(self):
        short = log((0, [(0, 30, "a.o"), (0, 40, "b.o")]))
        later = "0\t9000\t%d\ta.o\ta\n" % ((T0 + 2000) * 1_000_000)
        self.assertEqual(len(split_builds(parse(short + later))), 2)

    def test_small_edits_keep_the_offer(self):
        self.assertEqual(self.answer(log((0, FULL), (5, [(0, 230, "a.o")]),
                                         (9, [(0, 170, "c.o")]))), "offer")

    def test_partial_builds_only(self):
        self.assertEqual(self.answer(log((0, FULL[:2]), (5, FULL[2:]))),
                         "ordinary")

    def test_drop_after_a_real_build(self):
        hit = [(0, 5, "a.o"), (0, 5, "b.o"), (5, 10, "c.o"), (5, 15, "big.o")]
        self.assertEqual(self.answer(log((0, FULL), (5, hit))), "ordinary")

    def test_changed_command(self):
        rows = [(0, 1000, "big.o", "other")]
        self.assertEqual(self.answer(log((0, FULL), (5, rows))), "ordinary")

    def test_quick_objects(self):
        rows = [(0, 5, "a.o"), (5, 200, "b.o"), (0, 5, "c.o"),
                (200, 1200, "big.o"), (5, 300, "d.o")]
        self.assertGreater(study(log((0, rows)))["quick"], .05)
        self.assertEqual(self.answer(log((0, rows))), "ordinary")

    def test_several_outputs_count_once(self):
        twice = [r for n, m in ((r, (r[0], r[1], r[2] + ".d")) for r in FULL)
                 for r in (n, m)]
        self.assertEqual(study(log((0, FULL)))["idle"],
                         study(log((0, twice)))["idle"])

    def test_already_prioritized_build_says_ordinary(self):
        # A limit of the rule: repeat an earlier decision, do not re-ask.
        rows = [(0, 1000, "big.o"), (0, 200, "a.o"), (200, 400, "b.o"),
                (400, 600, "c.o"), (600, 1000, "d.o")]
        self.assertEqual(self.answer(log((0, rows))), "ordinary")

    def test_uniform_cache_hits_look_fine_together(self):
        # Another limit: scaled-down times are the same shape. Only the user
        # can say the next build will not be served from the cache.
        tiny = [(a // 20, b // 20, n) for a, b, n in FULL]
        self.assertEqual(self.answer(log((0, tiny))), "offer")
        self.assertEqual(self.answer(log((0, tiny)), same=False), "ordinary")


if __name__ == "__main__":
    unittest.main()
