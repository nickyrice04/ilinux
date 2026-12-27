"""CPU-side verification of saved H17 graph and runtime results. Physical device never used."""
from pathlib import Path
import copy
import json
import math
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import attention as a
import check_add as c
from runtime import scan_report

ARTIFACTS=['20261222-024941-attention-3d68a','20261222-024948-attention-acb47']
HWX='52d81bc2dc2c3a1e58ef3f34120342880ad10221ca07e3a5c8cc9cfab3dda05c'


def evidence(name):
    d=json.loads(c.data(c.LOG/(name+'.json')))
    c.must(d['ac'] is True and d['retired'] is True and d['vane']==c.SHA and d['profile']=='balanced',
           'scope or identity')
    u=d['job']['finished']['usage']
    c.must(not any(u['memory.events'].values()) and not any(u['pids.events'].values()),'limit')
    res=d['job']['result']
    c.must(res['ok'] is True and d['max_die']<68000,'result')
    return res


class Verify(unittest.TestCase):
    def test_two_builds(self):
        results=[]
        for name in ARTIFACTS:
            r=evidence(name)
            self.assertEqual(r['onnx'],a.hashof(a.program()))
            self.assertEqual(r['flags'],[True,False])
            self.assertEqual(r['stable_prefix'],a.PIVOT)
            self.assertEqual([q['rc'] for q in r['calls']],[0]*5)
            self.assertEqual(r['programs'][0]['tasks'],15)
            self.assertEqual(r['programs'][0]['sha256'],HWX)
            results.append((r['programs'],r['cases']))
        self.assertEqual(results[0],results[1])

    def test_real_chain_joins(self):
        stock=evidence('20261222-025133-go-basejoin-c237d')
        mod=evidence('20261222-025142-go-join-7b5af')
        self.assertNotEqual(stock['engine'],mod['engine'])
        self.assertEqual(mod['accel'],a.hashof(c.data(HERE/'runtime/scan_arm64.s')))
        for r in (stock,mod):
            self.assertEqual([r['rc'],r['top'],r['passed'],r['custom'],r['skips']],
                             [0,1,3,['TestEyeAttention'],[]])

    def test_saved_builds(self):
        for phase,top,count in [('go-fast',152,611),('go-neon',154,613),('go-pure',153,612)]:
            path,=c.LOG.glob('*-'+phase+'-*.json')
            v=evidence(path.stem)
            self.assertEqual((v['top'],v['passed']),(top,count))
            self.assertEqual(len(v['skips']),1)
            self.assertIn('TestRealMoonshineTokenizerIfPresent',v['skips'][0])
            self.assertIn('TestEyeScanEveryEncoding',v['custom'])

    def test_timing_reproduction(self):
        for phase in scan_report.ORDERS:
            files=sorted(c.LOG.glob('*-'+phase+'-*.json'))
            x=scan_report.summary(files,phase)
            self.assertEqual(x,json.loads(c.data(HERE/'runtime/checks.json'))[phase])
            for field,val in [('arm','Z'),('error',1),('passes',0),('bytes',4097),('round',1),('ns',0)]:
                corrupt=json.loads(c.data(files[0]))
                corrupt['job']['result']['measurements'][0][field]=val
                with self.assertRaises(ValueError):
                    scan_report.verify(corrupt,phase)
            with self.assertRaises(ValueError):
                scan_report.summary([files[0]]*3,phase)

    def test_causality_reference(self):
        x=a.reference(*a.case('mix'))
        y=a.reference(*a.case('future'))
        self.assertEqual(x[:a.PIVOT],y[:a.PIVOT])
        self.assertNotEqual(x[a.PIVOT:],y[a.PIVOT:])
        for which in ('mix','weights','future'):
            q,k,v=a.case(which)
            vals=a.reference(q,k,v)
            a.assess(which,a.pack(vals))
            for wrong in [a.pack(a.reference(q,k,v,False)),a.pack(vals[::-1]),
                          a.pack(vals)[:-2],b'\x00\x00'*1024,b'\xff\xff'*1024]:
                with self.assertRaises(ValueError):
                    a.assess(which,wrong)

    def test_leaking_lane(self):
        vals=a.reference(*a.case('weights'))
        vals[0][-1]=2**-10
        with self.assertRaisesRegex(ValueError,'causal'):
            a.assess('weights',a.pack(vals))

    def test_pack(self):
        p=dict(slots=[{'from':'input','index':i,'bytes':64,'dst_offset':64*i} for i in (0,1)])
        p['from']='packed'
        inputs=[bytes([i])*64 for i in (1,2)]
        self.assertEqual(a.get(p,inputs,{},b'',128),b''.join(inputs))
        for field,v in [('dst_offset',62),('dst_offset',-4),('dst_offset',66),
                        ('from','packed'),('from','unknown'),('bytes',63),('index',False)]:
            bad=copy.deepcopy(p)
            bad['slots'][1][field]=v
            with self.assertRaises(ValueError):
                a.get(bad,inputs,{},b'',128)

    def test_exact_private_artifacts(self):
        # Optional scratch holds the complete raw inputs and outputs while available.
        prior=None
        for name in ARTIFACTS:
            r=evidence(name)
            self.assertRegex(r['dir'],r'^attention-[a-z0-9_]{8}$')
            root=c.SCRATCH/r['dir']
            if not root.exists():
                self.skipTest('private compiler directory was retired')
            c.plain(root)
            saved={p.name:c.data(p) for p in root.iterdir()}
            self.assertEqual(saved['attention.onnx'],a.program())
            self.assertEqual(a.hashof(saved['program.hwx']),HWX)
            blob=c.sdk().sections_module().build(saved['program.hwx'])
            self.assertEqual(list(map(bytes,blob[0])),[saved[n] for n in c.AUX])
            self.assertEqual(blob[3],15)
            mask=a.pack(a.matrix(lambda i,j: -1000 if j>i else 0))
            for which in ('weights','mix','future'):
                q,k,v=map(a.pack,a.case(which))
                self.assertEqual([saved[f'{which}_0_{i}.in'] for i in range(3)],[q,k+v,mask])
                raw=saved[which+'_0.out']
                self.assertEqual(raw,saved[which+'.result'])
                self.assertEqual(a.assess(which,raw),r['cases'][which])
            self.assertEqual(saved['mix.result'][:a.PIVOT*64],saved['future.result'][:a.PIVOT*64])
            if prior is not None:self.assertEqual(set(prior),set(saved))
            if prior is not None:self.assertTrue(all(prior[k]==saved[k] for k in saved))
            prior=saved


if __name__=='__main__':
    unittest.main()
