"""Synthetic evidence only. No launcher, device, real model or GPU access."""
import copy
import datetime as dt
import hashlib
import importlib.util
import functools
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bindings as b
from shape import check, proof, s2, trial, watch
from test_probe import example

CASES = ('sys', 'd14')
ICDS = {'sys':'1'*64, 'd14':'2'*64}
RUN = {build:f'{build}-s2-d14-20300103-120000' for build in (58,79)}


def row(build, case):
    scene_hash = ('3' if case == 'sys' else '4')*16
    vk = f"Mesa {s2.VERSION[case]}-devel (git-{s2.MESA[case][:10]}), Borealis, derived from Honeykrisp"
    ref = None if build == 58 else dict(match=True, mismatches=[], build='58', run=RUN[58])
    return dict(schema='bridge79.s2.receipt/1', case='S2-'+case, run=RUN[build],
                build=str(build), kernel_release=s2.KERNEL[build], userspace_fingerprint=s2.USERSPACE,
                driver=dict(id=case, mesa=s2.MESA[case], so_path=s2.LIB[case], so_sha256=s2.SO[case],
                            icd_sha256=ICDS[case], device='Apple M5 Max (G17C B1)', driver_info=vk,
                            mapped=True, other_vulkan_drivers_mapped=[]),
                guard=dict(ok=True, problems=[]),
                workload=dict(tool_sha256=s2.VKQUAL, applications=[], layers=[],
                              env={'VK_DRIVER_FILES': str(s2.INDEX[case]).replace(str(b.HOME)+'/', '~/')},
                              argv=['nice','-n','10','vkqual','--size','smoke','--timeout-ms','5000']),
                scenes={k:dict(status='pass',first_bad='',hash=None if k=='timestamps' else scene_hash)
                        for k in s2.SCENES}, reference=ref,
                safety=dict(trial_status='ok', kernel_new_lines=0, C_start=42, C_max=48, wall_s=4.9),
                problems=[], status='pass', exit=0)


def save(path, report):
    path.parent.mkdir(exist_ok=True, parents=True)
    data = proof.encode(report)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


@functools.lru_cache(maxsize=2)
def scoped(build):
    """Pass the real graphics producer's scope record through the consumer using fake cgroupfs."""
    spec = importlib.util.spec_from_file_location('gfx_fixture', s2.GFX/'limits/test_contain.py')
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    lim = fixture.load('test_shape_graphics_limit', s2.GFX/'tools/b79limits.py')
    producer = fixture.load('test_shape_graphics_qual', s2.GFX/'qual.py')
    stamp = RUN[build][-15:]
    plan = producer.PLANS['s2-d14']
    bound = producer.plan_bound(plan)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        fixture.ARMED[0] = True
        try:
            host = lim.HOST = fixture.FakeHost(Path(tmp)/'fake', lim)
            unit = lim.unit_name(str(build), 's2-d14', stamp, host.pid())
            until = host.now() + 55
            caps = lim.plan_caps('s2-d14', plan, producer.STEPS, bound, until)
            _, slice_, props, flags, _ = fixture.FakeSystemd.parse(lim.scope_argv(unit, caps, ['stub']))
            cg = host.systemd.create(unit, slice_, props, flags, 7777)
            host.environ = fixture.contain_env(host, lim, unit, stamp, host.root)
            with fixture.as_runner(host, cg):
                state = lim.contain_inner(unit, str(build), 's2-d14', plan, producer.STEPS, bound, until, host.root)
                if not state['ok']:
                    raise AssertionError(state['problems'])
                lim.observe_end()
        finally:
            fixture.ARMED[0] = False
    if fixture.VIOL:
        raise AssertionError('unexpected host access')
    return (dict(containment=dict(lim.record(), clean_exit=True), limits=lim.LIMITS, start_below_C=producer.START_C,
                 stop_above_C=producer.STOP_C, foreign_gpu_ms_s_below=producer.FOREIGN_MS),
            {producer.tilde(path):producer.sha(path) for path in s2.scope_receipt.SOURCES})


def make_pair(build):
    root = s2.RUNS/RUN[build]
    save(root/'S2-sys/receipt.json', row(build,'sys'))
    path = root/'S2-d14/receipt.json'
    digest = save(path, row(build,'d14'))
    stop = dt.datetime.now(dt.timezone.utc).isoformat()
    steps = {'S2-'+case:row(build,case) for case in CASES}
    for step in steps.values():
        step['hashes'] = {k:v['hash'] for k,v in step['scenes'].items()}
    steps['S0'] = dict(status='pass', exit=0, problems=[], probe_exit=0)
    steps['S7'] = dict(status='pass', exit=0, problems=[], stop_lines=[], watch_stop_lines=[])
    guards, tools = scoped(build)
    save(root/'verdict.json', dict(release=s2.KERNEL[build], gpu=True, userspace=s2.USERSPACE,
                                  guards=guards, tools=tools, safety_kind=None,
                                  schema=1,build=str(build),tool='bridge79/graphics/qual.py',
                                  steps=4,passed=4,step_results=steps,
                                  status_by_step=dict.fromkeys(('S0','S2-sys','S2-d14','S7'),'pass'),
                                  subset='s2-d14', verdict='pass', exit=0, finished=stop))
    save(s2.pointer_path(build), dict(schema='bridge79.pointer/1', run=RUN[build],
        receipt=str(path),receipt_sha256=digest,status='pass',finished=stop))


def document(build, pair, baseline=None):
    return dict(proof.expected(build, pair, baseline), started_uptime_s=250, finished_uptime_s=254,
                busy_ms_s=5.2, meter=dict(start_c=40, max_c=50, start_w=23, max_w=42,
                                         max_battery_c=29, samples=22))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory(dir=HERE))
        location = Path(self.temp)
        self.enterContext(patch.object(s2,'RUNS',location/'runs'))
        self.enterContext(patch.object(proof,'EVIDENCE',location/'evidence'))
        self.enterContext(patch.object(s2,'identities',return_value=ICDS))
        for build in RUN:
            make_pair(build)
        self.first = s2.paired(58,s2.pointer_path(58), ICDS)
        self.second = s2.paired(79,s2.pointer_path(79),ICDS,reference=self.first)

    def save58(self):
        doc = document(58,self.first)
        path = proof.receipt_path(self.first)
        with proof.reserve(self.first) as out:
            digest = proof.commit(out,path,doc)
        return path,digest

    def test_independent_cases(self):
        self.assertNotEqual(self.first['receipts']['sys'], self.first['receipts']['d14'])
        self.assertEqual(self.first['hashes'], self.second['hashes'])
        reference = copy.deepcopy(self.first)
        reference['hashes']['d14'] = reference['hashes']['sys']
        self.assertRaises(b.Mismatch,s2.paired,79,s2.pointer_path(79),ICDS,reference=reference)
        for case in CASES:
            for scene in s2.SCENES:
                for key,value in [('status','skip'),('first_bad','fault'),('hash','7'*16)]:
                    with self.subTest(case=case,scene=scene,key=key):
                        receipt = row(79,case)
                        receipt['scenes'][scene][key] = value
                        self.assertRaises(b.Mismatch,s2.receipt,receipt,case,RUN[79],79,ICDS,self.first)

    def test_not_qualified(self):
        fields = [(None,'case','other'),(None,'run',RUN[58]),(None,'build','58'),
                  (None,'kernel_release',b.PREVIOUS),(None,'problems',['unknown']),
                  (None,'userspace_fingerprint','0'*16),(None,'status','not-ready'),
                  (None,'exit',False),(None,'reference',None),
                  ('driver','id','other'),('driver','mesa','system'),('driver','so_path','moved'),
                  ('driver','so_sha256','x'*64),('driver','icd_sha256','x'*64),
                  ('driver','mapped',False),('driver','mapped',1),('driver','device','llvmpipe'),
                  ('driver','driver_info','Mesa'),('driver','other_vulkan_drivers_mapped',['extra']),
                  ('guard','problems',['drift']),('guard','ok',False),
                  ('workload','tool_sha256','wrong'),('workload','argv',['unexpected']),
                  ('workload','applications',['app']),('workload','layers',['override']),
                  ('workload','env',{'HK_FRAME_ANATOMY':'1'}),
                  ('safety','kernel_new_lines',1),('safety','kernel_new_lines',False),
                  ('safety','C_start',60),('safety','C_start',True),('safety','C_max',75),
                  ('safety','C_max',float('nan')),('safety','wall_s',61),
                  ('safety','trial_status','timeout'),('reference','match',False),
                  ('reference','run',RUN[79]),('reference','mismatches',['timestamps'])]
        for case in CASES:
            for field,key,value in fields:
                with self.subTest(case=case,field=field,key=key):
                    receipt = row(79,case)
                    (receipt[field] if field else receipt)[key] = value
                    self.assertRaises(b.Mismatch,s2.receipt,receipt,case,RUN[79],79,ICDS,self.first)

    def test_pointer_replay(self):
        p = s2.pointer_path(58)
        self.assertRaises(b.Mismatch,s2.paired,58,s2.pointer_path(79),ICDS)
        newer = s2.RUNS/'58-s2-d14-20300103-131300'
        newer.mkdir()
        self.assertRaises(b.Mismatch,s2.paired,58,p,ICDS)
        newer.rmdir()
        original = s2.read(p)[0]
        for key,value in [('receipt',str(s2.RUNS/'other')),('finished','1998-01-01T00:00:00'),
                          ('receipt_sha256','0'*64), ('status','refused'),('run',RUN[79])]:
            save(p,{**original,key:value})
            self.assertRaises(b.Mismatch,s2.paired,58,p,ICDS)
        save(p,original)
        for field,value in [('exit',1),('verdict','regression'),('gpu',False),('userspace','other'),
                            ('subset','smoke'),('release',b.TRIAL)]:
            make_pair(58)
            path = s2.RUNS/RUN[58]/'verdict.json'
            save(path,{**s2.read(path)[0],field:value})
            self.assertRaises(b.Mismatch,s2.paired,58,p,ICDS)

    def test_incomplete_or_contradictory_containment(self):
        path = s2.RUNS/RUN[58]/'verdict.json'
        original = s2.read(path)[0]
        ptr = s2.pointer_path(58)
        for case in ('missing', 'pending', 'stale', 'stopped', 'pid', 'identity', 'borrowed', 'extra',
                     'failed', 'early', 'late', 'swap', 'oom', 'peak', 'pressure', 'memory',
                     'limits', 'policy', 'timeout', 'clock', 'missing-events', 'boolean',
                     'lost-sampler', 'fake-pass', 'admission', 'tool', 'S0', 'S7', 'safety'):
            v = copy.deepcopy(original)
            c = v['guards']['containment']
            checks = {row['check']:row for row in c['checks']}
            if case == 'missing': del v['guards']
            elif case == 'pending': del c['clean_exit']
            elif case == 'stale': c['stamp'] = '19700101-000000'
            elif case == 'stopped': c['ended'] = dict(state='killed')
            elif case == 'pid': c['outer_pid'] = c['pid']
            elif case == 'identity': c['cgroup'] += '-other'
            elif case == 'borrowed': c['unit'] = c['unit'].replace('58-', '79-')
            elif case == 'extra': c['checks'][-1] = c['checks'][0]
            elif case == 'failed': c['checks'][1]['ok'] = False
            elif case == 'early': c['start']['memory_events']['oom_kill'] = 1
            elif case == 'late': c['end']['pids_events']['max'] = 1
            elif case == 'swap': c['start']['swap_current'] = 1
            elif case == 'oom': c['end']['memory_events']['oom'] = 1
            elif case == 'peak': c['start']['memory_peak'] += 1
            elif case == 'pressure': c['end']['memory_events']['high'] = 1
            elif case == 'memory': c['caps']['memory_max'] *= 2
            elif case == 'limits': v['guards']['limits']['fsize'] *= 2
            elif case == 'policy': c['caps']['oom_policy'] = 'ignore'
            elif case == 'timeout': checks['systemd RuntimeMaxSec']['got'] = '57s'
            elif case == 'clock': checks['scope is new']['got'] = 999
            elif case == 'missing-events': del c['end']['pids_events']
            elif case == 'boolean': c['end']['swap_current'] = False
            elif case == 'lost-sampler': c['sample_problem'] = True
            elif case == 'fake-pass': checks['memory.max']['got'] *= 2
            elif case == 'admission': checks['systemd OOMPolicy']['got'] = 'ignore'
            elif case == 'tool': v['tools'][next(k for k in v['tools'] if 'b79limits' in k)] = '0'*64
            elif case == 'S0': v['step_results']['S0']['probe_exit'] = 2
            elif case == 'S7': v['step_results']['S7']['stop_lines'] = ['failure']
            elif case == 'safety': v['safety_kind'] = 'memory'
            save(path, v)
            with self.subTest(case=case):
                self.assertRaises(b.Mismatch, s2.paired, 58, ptr, ICDS)

    def test_stale_or_unsafe_source(self):
        latest = s2.pointer_path(58)
        p = s2.RUNS/RUN[58]/'S2-sys/receipt.json'
        os.utime(p,(1,1))
        self.assertRaises(b.Mismatch,s2.paired,58,latest,ICDS)
        self.assertEqual(s2.paired(58,latest,ICDS,prior=True),self.first)
        p.chmod(0o660)
        self.assertRaises(b.Mismatch,s2.read,p)
        p.chmod(0o600)
        link = p.with_suffix('.alias')
        link.symlink_to(p)
        self.assertRaises(b.Mismatch,s2.read,link)
        link.unlink()
        os.link(p,link)
        self.assertRaises(b.Mismatch,s2.read,p)
        link.unlink()
        p.write_bytes(b'{'+b' '*131072+b'}')
        self.assertRaises(b.Mismatch,s2.read,p)
        for data in (b'{"exit":0,"exit":1}',b'{"C":NaN}',b'{"C":1e999}',b'[]'):
            self.assertRaises(b.Mismatch,s2.decode,data)

    def test_58_then_79(self):
        p79 = s2.pointer_path(79)
        self.assertRaises(FileNotFoundError,proof.inputs,79,p79,proof.receipt_path(self.first),live=True)
        path, digest = self.save58()
        self.assertEqual(proof.recorded(58,current=False)[1],digest)
        self.assertRaises(b.Mismatch,proof.inputs,79,p79,path.with_suffix('.else'),live=True)
        pair, ref = proof.inputs(79,p79,path,live=True)
        self.assertEqual((pair,ref),(self.second,digest))
        doc = document(79,pair,digest)
        with proof.reserve(pair) as out:
            key = proof.commit(out,proof.receipt_path(pair),doc)
        self.assertEqual(proof.recorded(79,current=False),(doc,key))
        with self.assertRaises(FileExistsError), proof.reserve(pair):
            self.fail('accepted a replay')
        path.chmod(0o600)
        self.assertRaises(b.Mismatch,proof.recorded,79,current=False)

    def test_interrupted_is_spent(self):
        with self.assertRaises(InterruptedError), proof.reserve(self.first):
            raise InterruptedError()
        doc, _ = s2.read(proof.receipt_path(self.first),locked=True)
        self.assertEqual(doc,dict(schema='bridge79.inference.aborted/1',authorized=False,exit=5))
        self.assertRaises(b.Mismatch,proof.recorded,58,current=False)
        with self.assertRaises(FileExistsError), proof.reserve(self.first):
            self.fail('accepted a second attempt')

    def test_supervisor_sequence(self):
        # Exercise the assembled 58-only control flow with in-memory sentinels.
        # No real clocks, kernel logs, sensor reads, compilers or children.
        expected = proof.expected(58,self.first,None)
        options = {'--s2':str(s2.pointer_path(58))}
        window = MagicMock(start=250)
        lease = MagicMock()
        lease.__enter__.return_value = lease
        output = {'attempted':False}
        def substitute(source,attr,result=None):
            return self.enterContext(patch.object(source,attr,return_value=result))
        substitute(check,'build',check.BINARY)
        substitute(b,'pinned')
        substitute(b,'drivers')
        substitute(watch,'acquire',lease)
        substitute(watch,'lease_valid')
        substitute(watch,'render_node',Path('/fixture/no-device'))
        substitute(watch,'kernel_cursor','unchanged')
        substitute(watch,'unchanged')
        substitute(watch,'boot_time',254.)
        substitute(trial.probe,'probe',example(58))
        meter = MagicMock(summary=document(58,self.first)['meter'])
        substitute(watch,'Meter',meter)
        gate = substitute(watch,'room',3.)
        dispatch = substitute(watch,'execute',expected['result'])
        gate.side_effect = watch.NotReady('busy')
        self.assertRaises(watch.NotReady,trial.live,58,options,window,expected,output)
        dispatch.assert_not_called()
        self.assertFalse(output['attempted'])
        self.assertFalse(proof.receipt_path(self.first).exists())
        gate.side_effect = None
        trial.live(58,options,window,expected,output)
        self.assertTrue(output['attempted'])
        dispatch.assert_called_once()
        self.assertEqual(lease.__exit__.call_count,2)
        self.assertEqual(output['receipt_sha256'],proof.recorded(58,current=False)[1])

    def test_surface_is_exact(self):
        doc = document(79,self.second,'0'*64)
        for field,key,value in [
            (None,'scope','validated'),(None,'authorized',True),(None,'stack','unknown'),
            (None,'policy','changed'),(None,'kernel',b.PREVIOUS),(None,'binary_sha256','other'),
            (None,'driver','drift'),(None,'reference_58',None),(None,'extra','text'),
            (None,'kernel_new_lines',False),(None,'exit',False),(None,'busy_ms_s',40),
            (None,'started_uptime_s',204),(None,'finished_uptime_s',455),
            ('meter','samples',1),('meter','max_c',70),('meter','start_w',75),
            ('meter','max_w',165),('meter','max_battery_c',41),('meter','max_w',float('inf')),
            ('result','engine','lavapipe'),('result','ok',147),('result','hash','x'*16)]:
            with self.subTest(field=field,key=key):
                changed = copy.deepcopy(doc)
                (changed[field] if field else changed)[key] = value
                self.assertRaises(b.Mismatch,proof.verify,changed,79,self.second,'0'*64)


if __name__ == '__main__':
    unittest.main()
