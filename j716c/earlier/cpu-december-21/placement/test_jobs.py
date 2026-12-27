#!/usr/bin/python3 -IB
"""Cross-run integrity checks. One editor workload with two background widths."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_placement
import jobs


class Compare(unittest.TestCase):
    def setUp(self):
        fixture=test_placement.Pairs()
        fixture.setUp()
        self.left=dict(path='first',plan=dict(order=fixture.order,task=dict(
            passes=3,jobs=8,companion=True)),rows=fixture.rows,trace=fixture.trace,audit=dict(complete=True))
        self.right=deepcopy(self.left)
        self.right['path']='second'
        self.right['plan']['task']['jobs']=12
        for row in self.right['rows']:row['output']['threads']=12

    def inspect(self):
        return jobs.inspect(self.left,self.right)

    def test_equal_work(self):
        doc=self.inspect()
        self.assertEqual(doc['stats']['8A'],doc['stats']['12A'])
        self.assertEqual(doc['stats']['8B']['p95_ms'],120.)
        self.assertEqual(doc['issues'],[])

    def test_mismatched_program(self):
        self.right['plan']['task']['passes']=4
        with self.assertRaises(ValueError):self.inspect()

    def test_new_inputs(self):
        self.right['plan']['different']=True
        with self.assertRaises(ValueError):self.inspect()

    def test_foreign_output(self):
        self.right['rows'][2]['output']['outputs'][2]=4096
        with self.assertRaises(ValueError):self.inspect()

    def test_wrong_screen(self):
        self.right['trace'][8]['panel']+=10
        with self.assertRaises(ValueError):self.inspect()

    def test_cross_run_temperatures(self):
        for row in self.right['rows']:row['initial']+=4
        self.assertEqual(len(self.inspect()['issues']),4)

    def test_order(self):
        with self.assertRaises(ValueError):jobs.inspect(self.right,self.left)

    def test_overlap(self):
        self.left['rows'][1]['start']=14
        with self.assertRaises(ValueError):self.inspect()

    def test_short_tail(self):
        del self.left['trace'][-50:]
        with self.assertRaises(ValueError):self.inspect()

    def test_propagate_failure(self):
        self.right['audit']['complete']=False
        self.assertEqual(self.inspect()['issues'],['paired quality gate at 12'])


if __name__=='__main__':unittest.main()
