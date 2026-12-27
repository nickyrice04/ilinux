#!/usr/bin/python3 -IB
"""Synthetic samples for profile accounting. No sensor, service or benchmark access."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import profile_detail as d

class Residency(unittest.TestCase):
    def setUp(self):
        self.trace=[dict(t=.25*i,k=3 if i<3 else 1) for i in range(6)]

    def total(self,a,b):
        return d.exposure(self.trace,a,b,lambda x:x['k'])

    def test_edges(self):
        self.assertEqual(self.total(.125,1.125),{3:.5,1:.5})

    def test_single_side(self):
        self.assertEqual(self.total(.2,.45),{3:.25})

    def test_outside(self):
        with self.assertRaises(ValueError):self.total(-1,.4)

    def test_missing(self):
        del self.trace[2:4]
        with self.assertRaises(ValueError):self.total(.1,1.1)

    def test_reverse(self):
        self.trace[2],self.trace[3]=self.trace[3],self.trace[2]
        with self.assertRaises(ValueError):self.total(.05,1.1)

    def test_whole_trial(self):
        r=self.total(0,1.25)
        self.assertEqual(sum(r.values()),1.25)
        self.assertEqual(r[3],.625)


if __name__=='__main__':unittest.main()
