#!/usr/bin/python3 -IB
"""Synthetic counter traces. No model, hardware, radio or boot access."""
from pathlib import Path
import sys
import tempfile
import unittest as u
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import idle as app


def fixture(watts=5,kernel=app.STOCK,origin=600):
    points=[]
    for i in range(121):
        t=i*5
        points.append(dict(t=t+origin,since_boot=t+origin,ac=0,status='Discharging',percent=80,
            links={k:dict.fromkeys(app.STATES,kernel==app.REL) for k in app.DRIVERS},
            battery_C=28,die_C=43,charge_uAh=2000000-round(watts*t/(.0036*12)),
            voltage_uV=12000000,power_uW=-int(watts*1000000),system_W=watts-.04,
            keyboard=0,blank=0,profile='balanced',policy='default',panel=150,max_panel=600,
            radio='up',usb=0,sd=False,traffic=i*100,cpu_total=i*9000,cpu_busy=i*20))
    return dict(schema=app.SCHEMA,kernel=kernel,cores=18,samples=points)


def three():
    return [fixture(),fixture(4.2,app.REL,700),fixture(5.02,origin=800)]


class Idle(u.TestCase):
    def test_units(self):
        r=app.analyze(fixture())
        self.assertAlmostEqual(5,r['battery_W'],places=4)
        self.assertAlmostEqual(.04,r['CPU_cores'],places=4)
        self.assertEqual(r['flags'],[])
        self.assertAlmostEqual(5,r['gauge_W'])
        self.assertEqual(len(r['blocks_W']),5)

    def test_aba(self):
        r=app.compare(three())
        self.assertTrue(r['usable'])
        self.assertAlmostEqual(r['estimated_saving_mW'],810,delta=.08)

    def test_bab(self):
        r=app.compare([fixture(4.2,app.REL),fixture(),fixture(4.22,app.REL,800)])
        self.assertTrue(r['usable'])
        self.assertEqual(set(r['new_L1_policy']),set(app.DRIVERS))
        self.assertAlmostEqual(r['estimated_saving_mW'],790,delta=.08)
        self.assertGreater(min(r['gauge_differences_mW']),779)

    def test_link_observation(self):
        with tempfile.TemporaryDirectory() as scratch,patch.object(app,'SYS',Path(scratch)):
            for drv in app.DRIVERS.values():
                folder=app.SYS/'bus/pci/drivers'/drv/'0000:00:10.6/link'
                folder.mkdir(parents=True)
                (folder/'clkpm').write_text('0\n')
            links=app.links()
            self.assertIs(links['reader']['clkpm'],False)
            self.assertIsNone(links['wifi']['l1_aspm'])
            self.assertNotIn('0000:',str(links))
            (folder/'l1_aspm').write_text('1\n')
            self.assertIs(app.links()['reader']['l1_aspm'],True)
            (folder/'clkpm').write_text('unknown\n')
            with self.assertRaises(ValueError):app.links()
            (folder.parent.parent/'0000:01:00.1').mkdir()
            with self.assertRaisesRegex(ValueError,'ambiguous'):app.links()

    def test_link_gate(self):
        a,b,c=three()
        for s in b['samples']:s['links']=a['samples'][0]['links']
        r=app.compare([a,b,c])
        self.assertFalse(r['usable'])
        self.assertIn('no new L1 policy on candidate',r['issues'])
        self.assertIsNone(r['estimated_saving_mW'])
        a,b,c=three()
        b['samples'][60]['links']['wifi']['clkpm']=False
        with self.assertRaisesRegex(ValueError,'policy'):app.compare([a,b,c])
        a,b,c=three()
        for s in c['samples']:s['links']['reader']['l1_aspm']=None
        with self.assertRaisesRegex(ValueError,'policy'):app.compare([a,b,c])
        c['samples'][0]['links']['reader']['clkpm']=1
        with self.assertRaisesRegex(ValueError,'sampling'):app.analyze(c)

    def test_sign(self):
        packets=three()
        for packet in packets:
            for s in packet['samples']:
                s['charge_uAh']=-s['charge_uAh']
                s['power_uW']=-s['power_uW']
        self.assertAlmostEqual(app.compare(packets)['estimated_saving_mW'],810,delta=.08)
        with self.assertRaisesRegex(ValueError,'conditions'):
            app.compare([fixture(),packets[1],packets[2]])

    def test_polarity(self):
        packets=three()
        packets[1]=fixture(5.8,app.REL)
        r=app.compare(packets)
        self.assertTrue(r['usable'])
        self.assertAlmostEqual(r['estimated_saving_mW'],-790,delta=.1)

    def test_protocol(self):
        a,b,c=three()
        for case in ([a,b],[a,b,a],[b,a,c],[a,c,b],[a,fixture(4.2,app.BASELINE),c]):
            with self.assertRaises(ValueError):app.compare(case)

    def test_reject(self):
        failures=dict(ac=1,status='Charging',percent=18,battery_C=45,die_C=76,
                      charge_uAh=1,voltage_uV=0,power_uW=float('nan'),
                      system_W=float('inf'),t=270,since_boot=3999,traffic=-1,
                      cpu_total=40,cpu_busy=900001,usb=1,radio='down',sd=True,blank=4,
                      panel=0,keyboard=100,policy='powersave',profile='high-performance')
        for k,v in failures.items():
            doc=fixture()
            doc['samples'][45][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):app.analyze(doc)
        doc=fixture()
        doc['samples'].pop()
        with self.assertRaises(ValueError):app.analyze(doc)

    def test_repeated_reading_allowed_but_reset_fails(self):
        doc=fixture()
        doc['samples'][6]['charge_uAh']=doc['samples'][5]['charge_uAh']
        self.assertFalse(app.analyze(doc)['flags'])
        for s in doc['samples']:s['charge_uAh']=1
        with self.assertRaises(ValueError):app.analyze(doc)

    def test_score_denied(self):
        for k,v in [('system_W',10),('power_uW',-5800000),('start_C',52),('start_pack_C',33),
                    ('traffic',200000),('cpu_busy',160)]:
            docs=three()
            for i,s in enumerate(docs[1]['samples']):
                if k=='start_C':s['die_C']=v
                elif k=='start_pack_C':s['battery_C']=v
                else:s[k]=v*i if k in ('traffic','cpu_busy') else v
            with self.subTest(k=k):
                r=app.compare(docs)
                self.assertFalse(r['usable'])
                self.assertIsNone(r['estimated_saving_mW'])

    def test_changing_conditions(self):
        docs=three()
        for s in docs[2]['samples']:s['panel']=160
        with self.assertRaises(ValueError):app.compare(docs)
        for power in (4.97,5.2):
            r=app.compare([fixture(),fixture(power,app.REL),fixture(5.3)])
            self.assertFalse(r['usable'])
            self.assertIsNone(r['estimated_saving_mW'])


if __name__=='__main__':u.main()
