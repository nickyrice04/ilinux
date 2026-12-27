"""Synthetic checks of the meter arithmetic and the trial scorer. No sensor, process or saved receipt is used."""
import copy
import itertools
import json
import math
from pathlib import Path
import random
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import meter as m
import score as s

SHAPE = {'A':(1.98,13.12), 'B':(1.69,12.60), 'S':(2.45,12.60)}
PINS = dict(s.frozen(),**{'guest.py':'0'*64})


def fake(arm, idx, release, rng, effect=0., bursts=(), builds=5, phase=None, seconds=None):
    """One run on a simulated register: a mean over each second, shown until the next update.

    bursts are (from, to, watts, CPU seconds per second) relative to release.
    effect is extra energy per build in joules.
    """
    took,cpu = SHAPE[arm]
    took = seconds or took
    parts = [(-12.,22.,8.3,.15)]+[tuple(b) for b in bursts]
    done = []
    at = .004
    for _ in range(builds):
        parts.append((at,at+took,2*cpu/took+effect/took,cpu/took))
        done.append(dict(begin=release+at,end=release+at+took,cpu=cpu,target=s.TARGET))
        at += took+.02
    total = lambda t,i: sum(p[i]*max(0.,min(t,p[1])-p[0]) for p in parts)
    phase = rng.random() if phase is None else phase
    shown = {k:round(1e6*(total(k+phase,2)-total(k+phase-1,2)+rng.gauss(0,.12))) for k in range(-9,22)}
    rows = []
    t = -7.
    while t < 20.4:
        k = math.floor(t-phase)
        n = round(100*(total(t,3)+50))
        rows.append(dict(t=t+7.5,uw=shown[k-1],in_uw=shown[k],batt_uw=0,ticks=[n//18+(i < n%18) for i in range(18)],
            ac=1,soc=45000,die=46000,capacity=100,thermal_alert=False,fans=[0,0],events={},elapsed=.002,
            profile='balanced',mode='H',brightness=210))
        t += .124+rng.random()*.006
    used = {'memory.events':{'high':0,'max':0},'pids.events':{'max':0},'memory.peak':1<<30,
            'cpu.stat':{'usage_usec':round(1e6*(1.2+builds*cpu+.05))}}
    flag,slots = s.ARMS[arm]
    result = dict(ok=True,times=flag,slots=slots,tool=s.TOOL,manifest=s.MANIFEST,start=release,builds=done,
                  exit=release+17.3,cpu_start=1.2,cpu_exit=1.2+builds*cpu+.02)
    return dict(letter=arm,idx=idx,valid=True,hz=100,origin=release-7.5,rows=rows,
                run=dict(start=release,observed_end=release+17.4,jobs=[dict(result=result,finished=dict(usage=used))]))


def study(seed=1, effect=None, **changes):
    """Six synthetic blocks. effect maps an arm to extra joules per build."""
    rng = random.Random(seed)
    at = 1000.
    out = []
    for order in s.ORDERS:
        runs = {}
        for i,arm in enumerate(order):
            runs[arm] = fake(arm,i,at,rng,(effect or {}).get(arm,0.),**changes)
            at += 50
        at += 10
        out.append((order,runs))
    return out


def save(root, blocks, pins=PINS):
    for n,(order,runs) in enumerate(blocks):
        d = Path(root)/f'{n:02}-{order}'
        d.mkdir()
        (d/'plan.json').write_text(json.dumps(dict(protocol=s.PROTOCOL,order=order,builds=5,pins=pins)))
        for i,arm in enumerate(order):
            if arm in runs:
                (d/f'{i}-{arm}.json').write_text(json.dumps(runs[arm]))


class Meter(unittest.TestCase):
    def setUp(self):
        self.d = fake('A',0,1000.,random.Random(3))

    def test_clock_recovers_every_update(self):
        ups = m.updates(self.d['rows'])
        self.assertGreater(len(ups),24)
        self.assertTrue(all(.997 < b[0]-a[0] < 1.003 for a,b in zip(ups,ups[1:])))

    def test_energy_does_not_depend_on_register_phase(self):
        found = []
        for i in range(20):
            d = fake('A',0,1000.,random.Random(5),phase=i/20)
            found.append(s.measure(d,'A',0,5)['raw'])
        self.assertLess(max(found)-min(found),1.2)
        self.assertAlmostEqual(sum(found)/20,16*8.3+5*2*13.12,delta=1.)

    def test_missing_update(self):
        rows = self.d['rows']
        old = rows[80]['in_uw']
        again = next(r['in_uw'] for r in rows[80:] if r['in_uw'] != old)
        for r in rows:
            if r['in_uw'] == again:
                r['in_uw'] = old
        with self.assertRaises(m.Refuse):
            m.updates(rows)

    def test_link_and_split_poll(self):
        self.assertEqual(m.linked(self.d['rows'])[1],0)
        rows = self.d['rows']
        i = next(i for i in range(60,200) if rows[i]['uw'] != rows[i-1]['uw'])
        rows[i]['uw'] = rows[i-1]['uw']
        self.assertEqual(m.linked(rows)[1],1)
        rows[i+1]['uw'] = rows[i-1]['uw']
        with self.assertRaises(m.Refuse):
            m.linked(rows)

    def test_lag(self):
        busy = m.Busy(self.d['rows'],100)
        ups = m.updates(self.d['rows'])
        self.assertLessEqual(abs(m.lag(ups,busy,4.5,26)[0]),.1)
        self.assertAlmostEqual(m.lag([(t+.6,w) for t,w in ups],busy,4.5,25)[0],.6,delta=.1)


class Gates(unittest.TestCase):
    def setUp(self):
        self.d = fake('B',1,1000.,random.Random(4))

    def test_clean_run(self):
        r = s.measure(self.d,'B',1,5)
        self.assertAlmostEqual(r['background_cpu_s'],.15*16,delta=.3)

    def refuse(self, change, why, run=None):
        d = copy.deepcopy(run or self.d)
        change(d)
        with self.assertRaisesRegex(m.Refuse,why):
            s.measure(d,'B',1,5)

    def every(self, **values):
        return lambda d: [r.update(values) for r in d['rows']]

    def test_identity(self):
        result = lambda **v: lambda d: d['run']['jobs'][0]['result'].update(v)
        for change in (result(slots=12),result(times=False),result(tool='0'*64),result(manifest='0'*64),result(ok=False)):
            self.refuse(change,'arm identity')
        self.refuse(lambda d:d.update(letter='S'),'stopped run')
        self.refuse(lambda d:d.update(valid=False),'stopped run')
        self.refuse(lambda d:d['run']['jobs'][0]['result']['builds'].pop(),'build count')
        self.refuse(lambda d:d['run']['jobs'][0]['result']['builds'][2].update(target='0'*64),'build output')
        self.refuse(lambda d:d['run']['jobs'][0]['finished']['usage']['memory.events'].update(high=1),'scope limit')
        self.refuse(result(exit=1016.),'exit time')
        self.refuse(result(cpu_exit=20.),'CPU accounting')

    def test_late_build(self):
        self.refuse(lambda d:None,'late build',fake('B',1,1000.,random.Random(4),seconds=2.9))

    def test_missing_readings(self):
        self.refuse(lambda d:d['rows'].__delitem__(slice(90,96)),'poll gap')
        self.refuse(lambda d:d['rows'].__delitem__(slice(190,None)),'poll coverage')
        self.refuse(lambda d:d['rows'].__delitem__(slice(0,20)),'poll coverage')
        self.refuse(lambda d:d['rows'][60].update(in_uw=None),'power reading')
        self.refuse(lambda d:d['rows'][60].update(uw=True),'power reading')

    def test_frozen_register(self):
        def freeze(d):
            for r in d['rows'][100:]:
                r.update(uw=d['rows'][100]['uw'],in_uw=d['rows'][100]['in_uw'])
        self.refuse(freeze,'lag coverage|shifted|coverage')

    def moved(self, polls, keys):
        def change(d):
            old = copy.deepcopy(d['rows'])
            for i,r in enumerate(d['rows']):
                for k in keys:
                    r[k] = old[max(0,min(len(old)-1,i-polls))][k]
        return change

    def test_shifted_readings(self):
        self.refuse(self.moved(8,('in_uw',)),'registers changed apart|register link')
        for polls in (-8,-5,5,8):
            self.refuse(self.moved(polls,('in_uw','uw')),'power shifted from work')
        for polls in (-8,8):
            self.refuse(self.moved(polls,('in_uw','uw','ticks')),'polls shifted from work')

    def test_host(self):
        self.refuse(self.every(batt_uw=1000),'battery flow')
        self.refuse(self.every(capacity=90),'host state')
        self.refuse(lambda d:d['rows'][50].update(ac=0),'host state')
        self.refuse(lambda d:d['rows'][50].update(die=68000),'host state')
        self.refuse(lambda d:d['rows'][50].update(profile='performance'),'state change')

    def test_background_after_the_builds(self):
        """The pattern that made two baseline runs look expensive in the saved builds."""
        late = fake('B',1,1000.,random.Random(4),bursts=[(9.5,13.,5.3,1.4)])
        self.refuse(lambda d:None,'background work',late)

    def test_power_step_without_cpu_use(self):
        self.refuse(lambda d:None,'rest level moved',fake('B',1,1000.,random.Random(4),bursts=[(13.,22.,5.,0.)]))


class Trial(unittest.TestCase):
    def run_study(self, blocks, gates=False):
        with tempfile.TemporaryDirectory(dir=HERE,prefix='.test-') as root:
            save(root,blocks)
            return s.report(root,gates)

    def test_known_saving(self):
        r = self.run_study(study(effect={'A':1.5,'S':1.5}))
        self.assertTrue(r['complete'])
        # B also uses 0.52 fewer CPU seconds a build, worth 1.04 J in this model.
        self.assertAlmostEqual(r['energy']['B-A']['raw_mean_j'],-5*(1.5+1.04),delta=1.2)
        self.assertEqual(r['energy']['B-A']['verdict'],'lower')
        self.assertEqual(r['energy']['B-S']['verdict'],'lower')
        self.assertAlmostEqual(r['energy']['B-A']['raw_mean_j'],
                               r['energy']['B-S']['raw_mean_j']+r['energy']['S-A']['raw_mean_j'],places=9)

    def test_higher_and_equal(self):
        self.assertEqual(self.run_study(study(effect={'B':3.}))['energy']['B-A']['verdict'],'higher')
        self.assertEqual(self.run_study(study(effect={'B':1.04}))['energy']['B-A']['verdict'],'equal within 1 J per build')

    def test_refused_block_is_repeated_in_full(self):
        blocks = study()
        order,runs = blocks[1]
        bad = copy.deepcopy(runs)
        bad['S']['rows'][50]['ac'] = 0
        for _,later in blocks[1:]:
            for run in later.values():
                self.delay(run,160)
        blocks.insert(1,(order,bad))
        r = self.run_study(blocks)
        self.assertEqual([x['accepted'] for x in r['attempts']],[True,False]+[True]*5)
        self.assertEqual(r['attempts'][1]['why'],'host state')
        self.assertTrue(r['complete'])

    def test_no_energy_before_six_blocks(self):
        for blocks,gates in ((study()[:5],False),(study(),True)):
            r = self.run_study(blocks,gates)
            self.assertEqual(r['energy'],'withheld until six blocks are accepted')
            self.assertNotIn('arms',r)

    def test_missing_receipt(self):
        blocks = study()
        blocks[-1][1].pop('A')
        r = self.run_study(blocks)
        self.assertFalse(r['complete'])
        self.assertEqual(r['attempts'][-1]['why'],'malformed or missing receipt')

    def test_wrong_order_or_extra_attempt(self):
        blocks = study()
        with self.assertRaisesRegex(m.Refuse,'plan'):
            self.run_study(blocks[::-1])
        with self.assertRaisesRegex(m.Refuse,'attempt after the sixth'):
            self.run_study(blocks+[blocks[0]])

    def test_rules_cannot_change_after_the_plan(self):
        for name in s.FROZEN:
            with tempfile.TemporaryDirectory(dir=HERE,prefix='.test-') as root:
                save(root,study()[:1],dict(PINS,**{name:'0'*64}))
                with self.assertRaisesRegex(m.Refuse,'protocol or scorer changed'):
                    s.report(root)

    def test_spacing(self):
        blocks = study()
        self.delay(blocks[2][1]['A'],12)
        self.assertEqual(self.run_study(blocks[:3])['attempts'][2]['why'],'release spacing')

    def test_recovery_also_follows_a_refused_block(self):
        blocks = study()[:2]
        blocks[0][1]['A']['valid'] = False
        order = s.ORDERS[0]
        rng = random.Random(2)
        for late,why in ((0,'release spacing'),(12,None)):
            again = {a:fake(a,i,1140+late+50*i,rng) for i,a in enumerate(order)}
            r = self.run_study([blocks[0],(order,again)])
            self.assertEqual([x['accepted'] for x in r['attempts']],[False,why is None])
            self.assertEqual(r['attempts'][1].get('why'),why)

    @staticmethod
    def delay(run, seconds):
        run['origin'] += seconds
        run['run']['start'] += seconds
        run['run']['observed_end'] += seconds
        result = run['run']['jobs'][0]['result']
        result.update(start=result['start']+seconds,exit=result['exit']+seconds)
        for b in result['builds']:
            b.update(begin=b['begin']+seconds,end=b['end']+seconds)

    def test_changed_state_between_blocks(self):
        blocks = study()
        for r in blocks[3][1].values():
            for row in r['rows']:
                row['brightness'] = 100
        self.assertEqual(self.run_study(blocks[:4])['attempts'][3]['why'],'state differs from accepted blocks')

    def test_file_limits(self):
        with tempfile.TemporaryDirectory(dir=HERE,prefix='.test-') as root:
            big,link = Path(root)/'big',Path(root)/'link'
            big.write_bytes(b' '*(s.FILE_CAP+1))
            link.symlink_to(big)
            for path in (big,link,Path(root)):
                with self.assertRaises(m.Refuse):
                    s.load(path)
            big.write_text('[NaN]')
            with self.assertRaises(m.Refuse):
                s.load(big)


class Decision(unittest.TestCase):
    def test_critical_values(self):
        def tail(t, n=20000, top=400.):
            c = math.gamma(3)/(math.sqrt(5*math.pi)*math.gamma(2.5))
            f = lambda u: c*(1+(t+u*u)**2/5)**-3*2*u      # substitution keeps the tail finite
            h = math.sqrt(top-t)/n
            return h*(f(0)/2+sum(f(i*h) for i in range(1,n))+f(n*h)/2)
        for t,p in ((s.T95,.025),(s.T90,.05),(s.T975,.0125)):
            self.assertAlmostEqual(tail(t),p,places=5)

    def test_one_disagreeing_block_is_enough_to_withhold(self):
        good = [-8.,-7.,-9.,-8.,-7.5,-8.5]
        self.assertEqual(s.verdict(good,good,s.T95),'lower')
        self.assertEqual(s.verdict([.1]+good[1:],good,s.T95),'unresolved')
        self.assertEqual(s.verdict(good,[-8.,9.,-9.,8.,-7.5,1.],s.T95),'unresolved')
        with self.assertRaises(m.Refuse):
            s.verdict(good[:5],good[:5],s.T95)

    def test_saved_pattern_is_unresolved(self):
        """Two large blocks out of six cannot carry a claim."""
        ds = [1.4,3.1,-18.1,-15.,.5,-.4]
        self.assertEqual(s.verdict(ds,ds,s.T95,equal=True),'unresolved')

    def test_orders_are_balanced(self):
        self.assertEqual(set(s.ORDERS),{''.join(p) for p in itertools.permutations('ABS')})
        for half in (s.ORDERS[:3],s.ORDERS[3:]):
            self.assertTrue(all(len({o[i] for o in half}) == 3 for i in range(3)))
        after = [a+b for o in s.ORDERS for a,b in zip(o,o[1:])]
        self.assertTrue(all(after.count(x) == 2 for x in set(after)) and len(set(after)) == 6)


if __name__ == '__main__':
    unittest.main()
