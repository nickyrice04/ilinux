#!/usr/bin/python3 -IB
"""Offline fixtures for reserve trial matching and independence checks."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_detail as d


class Pair(unittest.TestCase):
    def setUp(self):
        self.trace=[dict(t=.125*i,W=10.,input_W=11.,applied=3696,C=47.,busy=1. if 4<=.125*i<8 else .2,
                    groups=[0.,0.,1.],cur=[300,300,3588],charge_A=0.) for i in range(161)]
        self.job=dict(start=4.,end=8.,enabled=False,horizon=16.,case='light')
        self.a=d.window(self.trace,self.job)
        self.b=d.window(self.trace,dict(self.job,end=7.,enabled=True))

    def test_window(self):
        self.assertEqual(self.a['system_J'],160)
        self.assertEqual(self.a['adapter_J'],176)
        self.assertEqual(self.a['applied_s'],4.)
        self.assertAlmostEqual(self.a['tail_busy'],.2)

    def test_cluster_weighting(self):
        self.trace[2].update(groups=[1.,0.,0.],cur=[1900,300,300])
        out=d.clusters(self.trace,.0625,.1875)
        self.assertEqual(out['busy_s'],[.0625,0.,.0625])
        self.assertEqual(out['large_cluster_share'],50.)
        self.assertEqual(out['mean_MHz'],[1900,None,3588])
        self.trace[2]['cur'][0]=0
        with self.assertRaises(ValueError):d.clusters(self.trace,0.,.5)

    def test_balance(self):
        q=d.report([self.a,self.b,self.b,self.a])['light']
        self.assertEqual(q['faster'],2)
        self.assertEqual(q['flags'],0)
        self.assertTrue(q['balanced_order'])
        self.assertEqual(q['pct']['s'],-25)
        self.assertEqual(q['pct']['system_J'],0)
        self.assertEqual(q['pct']['through_J'],100*(.9-1))
        self.assertFalse(d.report([self.b,self.a])['light']['balanced_order'])

    def test_foreign(self):
        for change in (dict(trial=False),dict(case='encode'),dict(window=15.)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                d.join(self.a,dict(self.b,**change))

    def test_contamination(self):
        for change in (dict(start_C=52.),dict(idle_W=20.),dict(tail_busy=.8),dict(excess_s=1.)):
            with self.subTest(change=change):
                q=d.report([self.a,dict(self.b,**change)])['light']
                self.assertEqual(q['flags'],1)
                self.assertEqual(q['faster'],1)  # do not discard pairs silently

    def test_window_cut(self):
        with self.assertRaises(ValueError):d.window(self.trace,dict(self.job,horizon=10))
        with self.assertRaises(ValueError):d.window(self.trace[:-1],self.job)
        with self.assertRaises(ValueError):d.window(self.trace[:47]+self.trace[53:],self.job)

    def test_odd(self):
        with self.assertRaises(ValueError):d.report([self.a])


if __name__=='__main__':unittest.main()
