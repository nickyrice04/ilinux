#!/usr/bin/env python3
"""Offline checks on made-up records, archived private runs and pinned sources."""
import json, sys, tempfile, unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUMMIT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "stutter/versions")]
import made_up as m
import signature
import stamps

B58 = SUMMIT / "sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/apple"
HYPR = SUMMIT / "cutout/lab/hypr/src"
FRAMES = 1320


def run(gpu, late, seed, edit=None, refresh=8.3333, **kw):
    if late:
        kw = {"every": 4, "hitch": (7100, 13100), **kw}
    trace = m.flips(gpu, FRAMES, seed=seed, **kw)
    text, info = m.record(trace, gpu, refresh)
    info["warmup"] = 120
    rows = stamps.parse(text)
    for i, r in enumerate(rows):
        if late and i % 4 == 3:
            r["event"] = "alloc"
    if edit:
        edit(rows, info)
    return rows, info


def trial(edit=None, where=(1, 2), build=58, gpu=(3000, 4000), quiet={}, **late):
    e = lambda i: edit if i in where else None
    return stamps.verdict(build, [run(300, 0, 1, e(0), **quiet), run(gpu[0], 1, 2, e(1), **late),
                                  run(gpu[1], 1, 3, e(2), **late), run(300, 0, 4, e(3), **quiet)])


def gaps(rows, start, size, count, step=20):
    """Bring `count` neighbouring pairs to `size` us apart, keeping the counter the driver would send."""
    for k in range(count):
        rows[start + k * step + 1]["present_ns"] = rows[start + k * step]["present_ns"] + size * 1000


class Detects(unittest.TestCase):
    def test_build_58_is_seen_up_to_a_1_ms_message_delay(self):
        for offset in (300, 1000):
            for shared in (False, True):
                answer, n = trial(offset=offset, shared=shared)
                self.assertTrue(answer.startswith("wrong times reported"), (offset, shared, answer, n))

    def test_a_2_ms_delay_hides_it_and_leaves_under_a_quarter_ms(self):
        self.assertTrue(trial(offset=2000)[0].startswith("not seen"))
        t = m.flips(3000, FRAMES, every=4, hitch=(7100, 13100), offset=2000)
        e = [s - true for _, s, true in t]
        self.assertLess(max(abs(b - a) for a, b in zip(e, e[1:])), 300)

    def test_correct_times_are_not_accused(self):
        for shared in (False, True):
            self.assertTrue(trial(policy="firmware", shared=shared)[0].startswith("not seen"))
        self.assertTrue(trial(policy="firmware", free=True)[0].startswith("no"))   # a screen without fixed ticks
        self.assertTrue(trial(policy="late_clock")[0].startswith("not seen"))


class Table(unittest.TestCase):
    def test_readme_counts(self):
        def tally(policy, offset):
            c = Counter()
            for s in range(12):
                for shared in (False, True):
                    kw = dict(policy=policy, offset=offset, shared=shared)
                    answer = stamps.verdict(58, [run(300, 0, 1), run(1000 + 250 * s, 1, 100 + s, **kw),
                                                 run(2000 + 250 * s, 1, 200 + s, **kw), run(300, 0, 4)])[0]
                    c[answer.split(":")[0]] += 1
            return dict(c)
        for offset in (300, 1000, 1500):
            self.assertEqual(tally("stock", offset), {"wrong times reported": 24})
        self.assertEqual(tally("stock", 2000), {"not seen": 21, "unclear": 3})
        self.assertEqual(tally("firmware", 300), {"not seen": 18, "no verdict": 6})


class Rejects(unittest.TestCase):
    def refused(self, answer, text):
        self.assertTrue(answer.startswith("no verdict"), answer)
        self.assertIn(text, answer)

    def test_archived_private_runs_are_not_display_times(self):
        for name in ("sysnative-wayland-20261221-090812", "syszink-wayland-20261221-090805"):
            rows, info = stamps.read(SUMMIT / "graphics/runs" / f"pace-{name}")
            self.assertTrue(all(r["msc"] == 0 for r in rows))
            why = stamps.examine(rows, info, False)[1]
            self.assertTrue(any("made up by the desktop" in w for w in why), why)

    def test_variable_refresh_and_other_displays(self):
        self.refused(trial(quiet={"refresh": 10.0})[0], "fixed 120 Hz")     # pace --hz 100 fallback
        self.refused(trial(refresh=6.9444)[0], "fixed 120 Hz")

    def test_wrong_clock_and_time_travel(self):
        self.refused(trial(lambda r, i: i.update(clock_id=4))[0], "clock")
        self.refused(trial(lambda r, i: r[500].update(present_ns=r[500]["submit_ns"] // 1000 * 1000 - 1000))[0], "before it was sent")
        self.refused(trial(lambda r, i: r[500].update(msc=1))[0], "backwards")

    def test_desktop_clock_times(self):
        def edit(rows, info):
            for r in rows[::10]:
                r["present_ns"] += 7
        self.refused(trial(edit)[0], "made up by the desktop")

    def test_cancelled_flips_are_dropped(self):
        def edit(rows, info):
            for r in rows[200::50]:
                r.update(present_ns=r["present_ns"] - 6000123, msc=0)
        self.assertTrue(trial(edit, policy="firmware")[0].startswith("not seen"))

    def test_one_flip_answered_twice(self):
        def edit(rows, info):
            for a, b in zip(rows[200::50], rows[201::50]):
                b.update(present_ns=a["present_ns"], msc=a["msc"])
        answer, n = trial(edit, policy="firmware")
        self.assertTrue(answer.startswith("not seen"), answer)
        self.assertGreater(n[1]["same_flip"], 20)
        rows, _ = run(3000, 1, 3, edit, policy="firmware")
        self.assertGreater(signature.shape([r["present_ns"] / 1000 for r in rows])["impossible"], 20)

    def test_uneven_or_faulty_quiet_run(self):
        self.refused(trial(lambda r, i: gaps(r, 300, 7800, 1), where=(3,))[0], "quiet run already")
        self.refused(trial(quiet={"every": 20, "hitch": (15000, 19000)})[0], "not steady")

    def test_wrong_load(self):
        self.refused(trial(gpu=(1500, 7000))[0], "over 5 ms")
        self.refused(trial(lambda r, i: [x.update(event="none") for x in r])[0],
                     "every fourth frame")

    def test_no_verdict_without_late_frames(self):
        self.refused(trial(hitch=(0, 0), policy="firmware")[0], "too few frames missed")
        # Lost and repeated flips leave long gaps too. They are not late frames.
        def edit(rows, info):
            for r in rows[200::50]:
                r.update(msc=0)
            for a, b in zip(rows[210::50], rows[211::50]):
                b.update(present_ns=a["present_ns"], msc=a["msc"])
        answer, n = trial(edit, hitch=(0, 0), policy="firmware")
        self.refused(answer, "too few frames missed")
        self.assertEqual(n[1]["missed"], 0)

    def test_too_short(self):
        self.refused(trial(lambda r, i: r.__delitem__(slice(700, None)))[0], "usable frames")


class Holds(unittest.TestCase):
    def test_isolated_gaps_are_not_a_cause(self):
        answer, _ = trial(lambda r, i: gaps(r, 300, 7800, 3), policy="firmware")
        self.assertTrue(answer.startswith("unclear: a few isolated"), answer)

    def test_a_panel_that_can_go_faster_is_not_the_fault(self):
        answer, _ = trial(lambda r, i: gaps(r, 300, 4167, 30), policy="firmware")
        self.assertTrue(answer.startswith("unclear: impossible gaps, but not the size"), answer)

    def test_newer_builds_need_no_trial(self):
        self.assertTrue(stamps.verdict(80, [])[0].startswith("not needed"))


class EarlierPlan(unittest.TestCase):
    """The steady GPU load in versions/README.md, on a window that works one frame ahead."""
    def old(self, gpu):
        q = lambda s: [x[1] for x in m.flips(300, FRAMES, seed=s)]
        t = m.flips(gpu, FRAMES)
        e = [s - true for _, s, true in t][30:]
        return signature.verdict({"quiet": q(1), "gpu": [x[1] for x in t], "cpu": q(3), "quiet_again": q(4)}), max(e) - min(e)

    def test_suggested_load_shows_nothing(self):
        (answer, s), spread = self.old(5000)
        self.assertTrue(answer.startswith("no verdict"))
        self.assertLess(spread, 50)

    def test_heavier_steady_load_clears_a_faulty_driver(self):
        (answer, s), spread = self.old(9500)
        self.assertTrue(answer.startswith("flip times are possible: the panel itself moved"))
        self.assertGreater(spread, 900)


class Sources(unittest.TestCase):
    def has(self, path, *parts):
        text = " ".join(path.read_text().split())
        for p in parts:
            self.assertIn(" ".join(p.split()), text)

    def test_counter_comes_from_the_reported_time(self):
        self.has(B58 / "dcp.c", "seq = dcp_crtc_next_flip_seq(crtc, flip);", "e->event.vbl.tv_usec = tv.tv_nsec / 1000;")

    def test_flags_always_claim_a_hardware_clock(self):
        self.has(HERE.parent / "stutter/upstream/aquamarine-DRM.cpp",
                 "uint32_t flags = IOutput::AQ_OUTPUT_PRESENT_HW_CLOCK | IOutput::AQ_OUTPUT_PRESENT_HW_COMPLETION")

    def test_desktop_passes_time_through_and_zeroes_variable_refresh(self):
        self.has(HYPR / "output/Monitor.cpp", "ts = *event.when;", "clock_gettime(CLOCK_MONOTONIC, &ts);")
        self.has(HYPR / "protocols/PresentationTime.cpp",
                 "m_resource->version() == 1 && data->m_monitor->m_vrrActive && data->m_monitor->m_output->vrrCapable ? 0")

    def test_pace_options_used(self):
        self.has(SUMMIT / "graphics/src/pace/pace.c", "&wp_presentation_interface, 1)", "if (!O.wayland) { if (i == 0) t0",
                 "O.wayland ? (g_refresh_ns ? g_refresh_ns : period) : period", '"--event-every"', "alarm((unsigned)(30 + O.frames / 10))",
                 m.HEADER)


class Files(unittest.TestCase):
    def test_saved_runs_round_trip(self):
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            text, info = m.record(m.flips(300, 200), 300)
            (Path(d) / "frames.csv").write_text(text)
            (Path(d) / "pace.json").write_text(json.dumps(info))
            rows, back = stamps.read(d)
            self.assertEqual((len(rows), back), (200, info))
            (Path(d) / "frames.csv").write_bytes(b"x" * (stamps.MAX_BYTES + 1))
            self.assertRaises(ValueError, stamps.read, d)


if __name__ == "__main__":
    unittest.main()
