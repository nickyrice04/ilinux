"""Regression tests use synthetic dictionaries only, without controller access."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check as installed
import scaling
import sensitivity


def samples(mode="H", high=True):
    def record(t):
        raised = high and 2 <= t <= 5
        return dict(t=t, mode=mode, busy=5., request=2652 if raised else 2100,
                    applied=2652 if raised else 2100,
                    cur=[2652, 2652, 2580] if raised else [300, 300, 300],
                    high=[2652, 2652, 2580] if raised else [1992, 1992, 1980])
    item = dict(event="job", job=dict(begin=1, end=4),
                stats=dict(s=3, busy=5., raised_pct=75 if high else 0,
                           raised_s=1 if high else None, restored_s=2 if high else 0))
    return [item], [record(t) for t in range(8)]


class Observations(unittest.TestCase):
    def test_count_actual_returns(self):
        active = scaling.sample_jobs(*samples())
        quiet = scaling.sample_jobs(*samples(high=False))
        control = scaling.sample_jobs(*samples("S", high=False))
        spans = [dict(first=0, last=8, panel=240, services={"service": [1, 0]})]
        result = scaling.report(active+quiet+control, spans)
        self.assertEqual(result["modes"], {"H": 2, "S": 1})
        summary = result["parallel"]
        self.assertEqual((summary["jobs"], summary["raised"], summary["returned"]), (2, 1, 1))
        self.assertEqual(summary["first_s"]["median"], 1)
        self.assertEqual(summary["release_s"]["median"], 2)
        self.assertEqual(summary["time_with_raised_ceiling_pct"]["median"], 37.5)
        self.assertEqual(summary["current_mhz_observations"]["all_three_at_once"], 1)
        self.assertEqual(result["stock"]["current_mhz_observations"]["exceeded_stock"], 0)

    def test_limit_can_rise_without_current_frequency(self):
        jobs, trace = samples()
        for row in trace:
            row["cur"] = [1992, 1992, 1980]
        row, = scaling.sample_jobs(jobs, trace)
        self.assertIsNotNone(row["first"])
        self.assertIsNone(row["current"])
        self.assertIsNone(row["recovered"])
        self.assertFalse(row["all_clusters"])

    def test_delayed_frequency_on_one_cluster(self):
        jobs, trace = samples()
        for row in trace:
            row["cur"] = [300, 300, 1992 if 3 <= row["t"] <= 6 else 1980]
        row, = scaling.sample_jobs(jobs, trace)
        self.assertEqual((row["first"], row["current"]), (1, 2))
        self.assertEqual((row["release"], row["recovered"]), (2, 3))
        self.assertFalse(row["all_clusters"])
        self.assertEqual(row["clock_pct"], 50)

    def test_bad_reading(self):
        jobs, trace = samples()
        trace[3]["cur"] = [300, 300]
        with self.assertRaisesRegex(ValueError, "frequency sample"):
            scaling.sample_jobs(jobs, trace)

    def test_no_credit_for_return_at_next_launch(self):
        jobs, trace = samples()
        jobs.append(dict(event="job", job=dict(begin=6, end=7)))
        with self.assertRaisesRegex(ValueError, "release"):
            scaling.sample_jobs(jobs, trace)

    def test_declines_wrong_release(self):
        jobs, trace = samples()
        trace[6]["applied"] = 2652
        with self.assertRaisesRegex(ValueError, "release"):
            scaling.sample_jobs(jobs, trace)

    def test_declines_late_return(self):
        jobs, trace = samples()
        for row in trace[6:]:
            row["t"] += 6
        jobs[0]["stats"]["restored_s"] = 8
        with self.assertRaisesRegex(ValueError, "release"):
            scaling.sample_jobs(jobs, trace)

    def test_mixed_mode(self):
        jobs, trace = samples()
        trace[2]["mode"] = "F"
        with self.assertRaises(ValueError):
            scaling.sample_jobs(jobs, trace)

    def test_probe_excluded(self):
        jobs, trace = samples()
        jobs[0]["event"] = "setup"
        self.assertEqual(scaling.sample_jobs(jobs, trace), [])

    def test_out_of_order(self):
        jobs, trace = samples()
        trace[4]["t"] = 3
        with self.assertRaises(ValueError):
            scaling.sample_jobs(jobs, trace)

    def test_setup(self):
        live = dict(display=["eDP-1", 3456, 2234, 120.0], selection="adaptive", timing="short",
                    single_mhz=3696, wake=True, balanced=True, animations="false")
        self.assertEqual(installed.profile(live), [])
        self.assertEqual(installed.profile(dict(live, selection="stock")), ["selection"])
        self.assertEqual(installed.profile(dict(live, display=["eDP-1", 3456, 2234, 60.])),
                         ["refresh rate"])


class PrelaunchChecks(unittest.TestCase):
    def test_choose_before_comparing_effects(self):
        def pair(busy, power, seconds):
            return (dict(idle_busy=0, base_W=8, s=4),
                    dict(idle_busy=busy, base_W=power, s=seconds))
        data = [pair(.10, 12, 2), pair(.35, 8, 6), pair(.25, 10, 3)]
        result = sensitivity.summarize(data, ["s"])
        self.assertEqual(result["selected"], {"idle_busy": [0, 2], "base_W": [1, 2]})
        stats = result["changes"]["s"]
        self.assertEqual(stats["all"], -25)
        self.assertEqual(stats["quieter"], -37.5)
        self.assertEqual(stats["lower_power"], 12.5)
        self.assertEqual(stats["leave_one_range"], [-37.5, 12.5])
        reversed_pairs = [(z, a) for a, z in data]
        self.assertEqual(sensitivity.summarize(reversed_pairs, ["s"])["selected"], result["selected"])

    def test_repeats_and_denominators(self):
        ref = dict(idle_busy=.1, base_W=10, s=4)
        with self.assertRaisesRegex(ValueError, "repeat"):
            sensitivity.summarize([(ref, ref)], ["s"])
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            sensitivity.summarize([(ref, ref), (dict(ref, s=0), ref)], ["s"])


if __name__ == "__main__":
    unittest.main()
