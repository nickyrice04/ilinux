#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the speaker parity tools.

The signal tests use the standard library only. The comparison tests need numpy and Apple's renders
(render_apple.py, private under build/), so they skip without them; run them with the research venv:
  ../apple-silicon-linux-research/tools/venv/bin/python3 -I -B -m unittest discover -s tools/usb1-omarchy/speaker/parity
"""
import hashlib
import math
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parity_signals as ps  # noqa: E402

try:
    import numpy as np
    import compare_parity as cp
except ImportError:  # the standard-library tests still run
    np = None
APPLE = HERE.parents[3] / "build/speaker-parity/apple"


class Signals(unittest.TestCase):
    def test_pink_is_deterministic_and_at_its_level(self):
        a = ps.pink(ps.SECONDS, -20.0, 11)
        self.assertEqual(hashlib.sha256(repr(a).encode()).hexdigest(), hashlib.sha256(repr(ps.pink(ps.SECONDS, -20.0, 11)).encode()).hexdigest())
        self.assertNotEqual(a[:4800], ps.pink(ps.SECONDS, -20.0, 12)[:4800])
        rms = math.sqrt(sum(v * v for v in a) / len(a))
        self.assertAlmostEqual(20 * math.log10(rms), -20.0, delta=0.1)  # the 50 ms fades take a little off
        self.assertLessEqual(max(abs(v) for v in a), 4 * 10 ** (-20 / 20) + 1e-9)

    def test_cases_and_law(self):
        names = [n for _, _, n in ps.cases()]
        self.assertEqual(len(names), 10)
        self.assertEqual(len(set(names)), 10)
        self.assertAlmostEqual(ps.law_db(1.0), 0.0)
        self.assertAlmostEqual(ps.law_db(0.25), -31.75)

    def test_wav_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.wav"
            frames = [(0.5, -0.25, 0.0, 0.125, 0.0625, -1.0)] * 10
            ps.write_wav(path, frames, 6)
            lanes, rate = ps.read_wav(path)
            self.assertEqual(rate, ps.RATE)
            self.assertEqual([lane[0] for lane in lanes], list(frames[0]))


@unittest.skipIf(np is None or not (APPLE / "pink-20_s1.000.f32").exists(), "needs numpy and Apple's renders")
class Compare(unittest.TestCase):
    def fake_linux(self, folder, gain_db=None):
        """Apple's lanes as the Mac's recording would hold them: silence first, a delay, a WAV."""
        for level, volume, name in ps.cases():
            lanes = cp.apple_lanes(APPLE / f"{name}.f32").astype(np.float64)
            if gain_db and name == gain_db[0]:
                lanes[:, gain_db[1]] *= 10 ** (gain_db[2] / 20)
            padded = np.vstack([np.zeros((24000 + 1234, 6)), lanes, np.zeros((48000, 6))])
            ps.write_wav(folder / f"{name}.wav", [tuple(row) for row in padded.tolist()], 6)

    def test_apple_against_itself_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.fake_linux(folder)
            self.assertEqual(cp.main([str(folder), str(APPLE)]), 0)
            report = __import__("json").loads((folder / "parity-report.json").read_text())
            for case in report["cases"].values():
                self.assertEqual(case["lag_frames"], 24000 + 1234)
                self.assertTrue(all(l["band_max_abs_db"] < 0.01 for l in case["lanes"]))

    def test_one_lane_one_db_off_fails_there(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.fake_linux(folder, ("pink-12_s0.750", 2, 1.0))
            self.assertEqual(cp.main([str(folder), str(APPLE)]), 1)
            report = __import__("json").loads((folder / "parity-report.json").read_text())
            bad = report["cases"]["pink-12_s0.750"]
            self.assertFalse(bad["pass"])
            self.assertAlmostEqual(bad["lanes"][2]["band_max_abs_db"], 1.0, delta=0.02)
            self.assertAlmostEqual(bad["lanes"][2]["peak_diff_db"], 1.0, delta=0.02)
            self.assertTrue(all(c["pass"] for n, c in report["cases"].items() if n != "pink-12_s0.750"))


if __name__ == "__main__":
    unittest.main()
