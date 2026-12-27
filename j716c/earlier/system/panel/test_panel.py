"""Synthetic checks for replay.py and policy.py, plus text anchors in the saved sources."""
import hashlib, json, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import policy, replay

SUMMIT = HERE.parents[1]
APPLE = SUMMIT / ('sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964/'
                  'drivers/gpu/drm/apple')
HYPR = SUMMIT / 'cutout/lab/hypr/src'


def meter(real, delay=1.5, step=0.25, length=40):
    """A meter that reports the true power `delay` seconds late."""
    n = int(length / step)
    return [dict(t=i * step, PSTR=real(i * step - delay)) for i in range(n + 1)]


class Replay(unittest.TestCase):
    def test_energy_interpolates_and_refuses_gaps(self):
        rows = [dict(t=float(t), PSTR=float(t)) for t in range(11)]
        self.assertAlmostEqual(replay.energy(rows, 0.5, 9.5), 45.0)
        with self.assertRaises(ValueError):
            replay.energy(rows, 5, 11)

    def test_late_meter_adds_no_transition_cost(self):
        rows = meter(lambda t: 13.6 if 10 <= t < 22 else 8.2)
        self.assertAlmostEqual(replay.transition(rows, 10, 22, 8.2, 13.6), 0, delta=0.7)

    def test_real_transition_cost_is_seen(self):
        rows = meter(lambda t: 18.6 if 10 <= t < 11 else 13.6 if 11 <= t < 22 else 8.2)
        self.assertAlmostEqual(replay.transition(rows, 10, 22, 8.2, 13.6), 5, delta=0.7)


class Pace(unittest.TestCase):
    def test_first_frame_after_rest_is_not_held(self):
        self.assertEqual(policy.latency(0, False), policy.latency(policy.SLOW, False))

    def test_steady_rates(self):
        for pace, hz in ((0, 120), (policy.SLOW, 60)):
            panel, now, shown = policy.Panel(), 0.0, []
            for _ in range(240):
                shown.append(panel.show(now + 0.002, pace))
                now = shown[-1]
            self.assertAlmostEqual(239 / (shown[-1] - shown[0]), hz, delta=0.6)

    def test_never_faster_than_120(self):
        panel = policy.Panel()
        shown = [panel.show(i * 0.001, 0) for i in range(300)]
        self.assertGreaterEqual(min(b - a for a, b in zip(shown, shown[1:])), policy.FAST - 1e-9)

    def test_never_shown_before_it_arrives(self):
        panel = policy.Panel()
        first = panel.show(0.0, policy.SLOW)
        for late in (-0.001, 0.0005, 0.001, 0.003):
            panel.next, panel.last = first + policy.SLOW, first
            now = first + policy.SLOW + late
            self.assertGreaterEqual(panel.show(now, policy.SLOW), now)

    def test_no_burst_when_motion_resumes(self):
        panel, now = policy.Panel(), 0.0
        for _ in range(5):
            now = panel.show(now + 0.002, policy.SLOW)
        now, shown = now + 1.0, []
        for _ in range(30):
            now = panel.show(now + 0.002, policy.SLOW)
            shown.append(now)
        self.assertGreater(min(b - a for a, b in zip(shown, shown[1:])), 0.016)

    def test_moving_picture_costs_delay_at_60(self):
        fast, slow = policy.latency(0, True), policy.latency(policy.SLOW, True)
        self.assertAlmostEqual(slow['mean_ms'] - fast['mean_ms'], 12.5, delta=0.3)


class Policies(unittest.TestCase):
    def test_nothing_to_save_on_a_still_picture(self):
        for p in ('none', 'sixty', 'output', 'window', 'stop'):
            self.assertEqual(policy.saving('nobody there, still picture', p, 5.4, 0.5, 5), 0)

    def test_rate_changes_only_cost_when_reading(self):
        self.assertLess(policy.saving('reading, scroll 2 s every 20 s', 'output', 5.4, 0.5, 5), 0)

    def test_output_policy_never_beats_window_policy_or_stop(self):
        for scene in policy.SCENES:
            for k in (0, 0.25, 0.5):
                for j in (0, 1, 5):
                    out, win, stop = (policy.saving(scene, p, 5.4, k, j) for p in ('output', 'window', 'stop'))
                    self.assertLessEqual(out, win + 1e-9)
                    self.assertLessEqual(win, stop / 2 + 1e-9)

    def test_no_benefit_without_a_saving_at_60(self):
        for scene in policy.SCENES:
            self.assertLessEqual(policy.saving(scene, 'output', 15.2, 0, 1), 0)


class Anchors(unittest.TestCase):
    """The claims about build 58 and Hyprland rest on these lines."""
    def test_build_58(self):
        dcp, iomfb, rule = ((APPLE / n).read_text() for n in ('dcp.c', 'iomfb.c', 'dcp-refresh.h'))
        t6050 = dcp.split('apple_dcp_hw_t6050 = {')[1].split('\n};')[0]
        self.assertIn('.only_120hz_modes = true', t6050)
        self.assertIn('v27_idle_cache stays off', t6050)
        self.assertIn("120 -> 60 Hz crashes it", dcp)
        self.assertIn('#define IOMFB_PACE_LEAD_NS\t(2 * NSEC_PER_MSEC)', iomfb)
        self.assertIn('already refreshes at the pace of the swaps', rule)

    def test_hyprland_0562(self):
        want = {'config/values/ConfigValues.cpp': 'a76f05079454e1f6', 'output/Monitor.cpp': '9cf88e154eb5dae6',
                'config/shared/monitor/MonitorRuleManager.cpp': '17d46685c2623657'}
        for name, digest in want.items():
            self.assertEqual(hashlib.sha256((HYPR / name).read_bytes()).hexdigest()[:16], digest)

    def test_saved_results_are_current(self):
        self.assertEqual(json.loads((HERE / 'model.json').read_text()), policy.report())


if __name__ == '__main__':
    unittest.main()
