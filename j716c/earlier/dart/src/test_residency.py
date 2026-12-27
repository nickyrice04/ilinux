#!/usr/bin/python3 -IB
from pathlib import Path
import json,sys,unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import residency as r

class Residency(unittest.TestCase):
    def setUp(self):
        base=HERE.parent/'evidence'
        self.a,self.b=[json.loads((base/name).read_bytes()) for name in ('stock-a.json','stock-c.json')]
        self.s=r.select(self.b)[1]

    def compare(self):return r.compare(self.a,self.b)

    def test_control(self):
        result=self.compare()
        self.assertEqual(result['suppliers'],36)
        self.assertEqual(result['active_percent'],100)
        self.assertEqual(result['observation'],'stayed active')
        self.assertFalse(result['domain_sampled_off'])

    def test_disabled_domain(self):
        for snap in [self.a,self.b]:
            snap['kernel']=r.CANDIDATE
            row=r.select(snap)[1]
            row['runtime_status']='suspended'
            row['runtime_suspended_time']=row['runtime_active_time']
            row['runtime_active_time']=0
            snap['power_domains']=['avd_sys             off-0             0']
        c=self.compare()
        self.assertTrue(c['domain_sampled_off'])
        self.assertEqual(c['observation'],'stayed suspended')
        self.assertEqual(c['active_percent'],0)
        self.b['power_domains']=['avd_sys         on           0']
        self.assertFalse(self.compare()['domain_sampled_off'])

    def test_missing_domain(self):
        self.b.pop('power_domains')
        with self.assertRaises(ValueError):self.compare()
        self.a.pop('power_domains')
        self.assertFalse(self.compare()['domain_sampled_off'])

    def test_stale(self):
        self.b['boot_seconds']-=21
        with self.assertRaises(ValueError):self.compare()

    def test_wrong_host(self):
        self.a['compatible'][0]='apple,j716s'
        with self.assertRaises(ValueError):self.compare()

    def test_changed_kernel(self):
        self.b['kernel']=r.CANDIDATE
        with self.assertRaises(ValueError):self.compare()

    def test_binding(self):
        self.s['consumers'][0]['driver']='apple-avd'
        with self.assertRaises(ValueError):self.compare()

    def test_deleted_dependency(self):
        self.s['consumers'][0]['link']['runtime_pm']='0'
        with self.assertRaises(ValueError):self.compare()

    def test_driver_disappearance(self):
        self.b['darts']=[d for d in self.b['darts'] if d['name']!=r.SUPPLIER]
        with self.assertRaises(KeyError):self.compare()

    def test_partial(self):
        self.s['runtime_active_time']-=11
        self.s['runtime_suspended_time']+=11
        self.assertEqual(self.compare()['observation'],'transition or mixed interval')

    def test_bad_counter(self):
        self.s['runtime_active_time']=3
        with self.assertRaises(ValueError):self.compare()

    def test_forged_success(self):
        self.s['runtime_status']='suspended'
        self.assertEqual(self.compare()['observation'],'transition or mixed interval')

    def test_ambiguous_domain(self):
        self.b['power_domains'].append('avd_sys     off-0  0')
        with self.assertRaises(ValueError):self.compare()

if __name__=='__main__':unittest.main()
