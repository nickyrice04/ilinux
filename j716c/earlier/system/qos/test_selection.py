"""Review gate boundaries independently of a release or a real run."""
from pathlib import Path
import unittest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import selection as s

class Tests(unittest.TestCase):
    def setUp(self):
        self.b = dict(n=4,seconds=10.,syntax_s=2.,p95_all=400.,p95_open=400.,p95_mutex=360.,
                      wake_p99_us=80,missed=0)
        self.c = dict(self.b,seconds=9.5,syntax_s=2.04,p95_all=408.,wake_p99_us=499)
        self.pairs = [(9.5,10.)]*4

    def pick(self,**kw):
        return s.select(dict(self.c,**kw),self.b,self.pairs)['meets_timing_criteria']

    def test_exact(self):
        self.assertTrue(self.pick())

    def test_wake(self):
        self.assertFalse(self.pick(wake_p99_us=500))

    def test_miss(self):
        self.assertFalse(self.pick(missed=1))

    def test_syntax(self):
        self.assertFalse(self.pick(syntax_s=2.04001))

    def test_pool(self):
        self.assertFalse(self.pick(p95_all=408.01))

    def test_report_both_sources(self):
        # Control is pooled, per-source tails remain available separately.
        r=s.select(dict(self.c,p95_open=440.),self.b,self.pairs)
        self.assertTrue(r['meets_timing_criteria'])
        self.assertAlmostEqual(r['cost_pct']['p95_open'],10.)

    def test_one_lost(self):
        self.pairs=[(10.,10.),(9.,10.),(9.5,10.),(9.5,10.)]
        self.assertFalse(self.pick())

    def test_gain(self):
        self.pairs=[(9.51,10.)]*4
        self.assertFalse(self.pick(seconds=9.51))

    def test_missing(self):
        self.pairs.pop()
        with self.assertRaises(ValueError):self.pick()

    def test_mismatch(self):
        with self.assertRaises(ValueError):self.pick(seconds=8)

    def test_nan(self):
        with self.assertRaises(ValueError):self.pick(p95_all=float('nan'))

    def test_duplicate(self):
        with self.assertRaises(ValueError):s.controls([Path('/nonexistent')]*4)

    def test_confirm(self):
        r=s.decision([s.HERE/'evidence'/name for name in s.NAMES])
        self.assertEqual(16,len(r['controls']['raw_sha256']))
        self.assertIsNone(r['energy_claim'])
        self.assertFalse(r['installed_default_changed'])

if __name__=='__main__':unittest.main()
