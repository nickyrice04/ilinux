#!/usr/bin/python3 -IB
"""No device access. Exercise order, time and evidence handling with synthetic child responses."""
import datetime as dt
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired as p
import screening as s
import test_screening as base

WALL = dt.datetime(2026,12,21,10,0,0).timestamp()


class Budget(unittest.TestCase):
    def test_bounds(self):
        for when in [239, 240, 275, 275.01, 374, 2000]:
            with self.subTest(when=when),patch.object(p,'clock',return_value=(WALL,when)):
                if 240<=when<=275:
                    self.assertEqual(p.Window('79','10:02:10').deadline,when+130)
                else:
                    with self.assertRaises(s.Stop):p.Window('79','10:10:00')
                p.Window('58','10:15:00')

    def test_deadline(self):
        with patch.object(p,'clock',return_value=(WALL,250)):
            for until in ('10:02:09','10:15:01','09:49:45','25:01:00','01','02:00','tomorrow'):
                with self.assertRaises(s.Stop):p.Window('79',until)
            w=p.Window('79','10:02:20')
        for t,u in ((WALL-1,251),(WALL+20,250),(WALL+130,380),(WALL+124,374)):
            with patch.object(p,'clock',return_value=(t,u)),self.assertRaises(s.Stop):
                w.remaining(7)
        with patch.object(p,'clock',return_value=(WALL+120,370)):
            self.assertEqual(w.remaining(10),10)


class Sequence(unittest.TestCase):
    def setUp(self):
        self.a=base.fixture()
        self.b=base.fixture('79',self.a,'b')
        self.ret=base.fixture('58',self.a,'c',self.b)
        self.trial=True
        self.old=False
        self.submitted=[]
        self.err={}
        self.halt=''
        self.names={build:build+'-s2-d14-20261221-122200' for build in ('58','79')}
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.records=Path(self.folder.name).resolve()
        self.safe=p.passive.safe_file
        self.seals={}
        self.digests={}
        for doc in (self.a,self.b):
            b=doc['build']
            self.seals[b]=s.encoded(dict(schema='bridge79.inference.packed/1',build=int(b),
                    stack=doc['lanes']['inference']['stack'],s2=dict(run=self.names[b]),
                    reference_58=self.digests.get('58'),authorized=False,scope='synthetic_only',
                    started_uptime_s=doc['end']+0.1,finished_uptime_s=doc['end']+2))
            self.digests[b]=s.digest(self.seals[b])
        self.digest=self.digests['58']
        for obj,name,func in (
            (p,'invoke',self.fake),
            (p,'clock',lambda:(WALL,self.now())),
            (p.passive,'uptime',self.now),
            (p.passive,'guard',lambda *_:None),
            (p.passive,'machine',lambda:('79','b'*64) if self.trial else ('58','a'*64)),
            (p.passive,'safe_file',self.read),
            (p.passive,'RECORDS',self.records),
            (p.passive,'tools',lambda:base.SUITE),
            (p.passive,'load',self.load),
            (p.passive,'compare',lambda rows:p.passive.lineage(rows)),
            (p,'pointer',lambda b:Path(__file__).resolve().parent/('pointer'+b)),
        ):
            ctx=patch.object(obj,name,func)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.initial=p.pair_record(self.a,self.names['58'],self.digest,None)
        p.binding(self.initial,save=True)
        self.path=self.records/('pair-'+self.digest+'.json')

    def load(self,key):
        for row in (self.a,self.b,self.ret):
            if p.passive.token(row)==key:return row
        raise s.Stop('bad key')

    def now(self):
        return (250 if self.trial else 2744)+(150 if self.old else 0)

    def read(self,path):
        if path.parent==self.records:
            return self.safe(path)
        for build,run in self.names.items():
            if path==p.pointer(build):
                return s.encoded(dict(schema='bridge79.pointer/1',status='pass',run=run))
            if path==p.record(run):
                return self.seals[build]
        raise AssertionError(path)

    def fake(self,label,script,args,seconds,window,*,progress=False):
        self.submitted.append(label)
        if label==self.halt:raise s.Stop('blocked')
        build='79' if self.trial else '58'
        if script==p.GFX:
            if args[0]=='plan':
                data=dict(subset='s2-d14',bound_s=47,steps=[dict(id=k) for k in p.STEPS])
            elif args[0]=='d14-guard':
                data=dict(ok=True)
            else:
                self.assertTrue(progress)
                self.assertEqual(args,('gpu','s2-d14','--until','10:00:56'))
                return None
        else:
            self.assertEqual(script,p.SHAPE)
            if args[0]=='report':
                build=args[1]
            else:
                self.assertEqual('--reference' in args, self.trial)
            run=self.names[build]
            data=dict(schema='bridge79.inference.shape-trial/1',models=0,scope='synthetic_only',
                      authorized=False,exit=0,verdict='pass',build=int(build),s2=run,
                      attempted=args[0]=='run',hardware_tested=args[0]!='check',
                      historical=args[0]=='report',receipt_sha256=self.digests[build],
                      receipt=str(p.record(run).relative_to(p.HERE.parent.parent)),
                      result=dict(ok=148,bad=0,hash='c3ac503c9cd67c2a',engine='d14'))
        data.update(self.err.get(label,{}))
        return data

    def check(self):
        return p.exercise(p.passive.token(self.b if self.trial else self.a),
                          self.digest if self.trial else None,'10:03:00')

    def test_both(self):
        for self.trial in (True,False):
            if not self.trial:
                self.path.unlink()
            self.submitted.clear()
            d=self.check()
            self.assertEqual(d['status'],'pass')
            self.assertIs(d['inference_authorized'],False)
            self.assertEqual(self.submitted.count('one packed dispatch'),1)
            self.assertIn('paired Vulkan',self.submitted)
            self.assertEqual(self.submitted[-1],d['build']+' recorded calculation')
            self.assertEqual(d['receipt_sha256'],self.digests[d['build']])
            proof=self.records/('pair-'+d['receipt_sha256']+'.json')
            self.assertEqual(proof.stat().st_mode&0o777,0o400)
            self.assertEqual(s.decode(proof.read_bytes())['observation'],d['observation'])

    def test_stale_boot_same_clock(self):
        self.a['boot']='c'*64
        self.b['reference']=p.passive.token(self.a)[3:]
        with self.assertRaisesRegex(s.Stop,'different observation'):
            self.check()
        self.assertEqual(self.submitted,['58 recorded calculation'])

    def test_preflight_files_only(self):
        self.trial=False
        key=p.passive.token(self.a)
        d=p.verify_reference(key,self.digest)
        self.assertEqual(d['pair'],self.initial)
        self.assertFalse(d['hardware_tested'])
        self.assertEqual(self.submitted,['58 recorded calculation'])
        with self.assertRaises(s.Stop):p.verify_reference(key,'c'*64)
        self.trial=True
        with self.assertRaisesRegex(s.Stop,'boot has ended'):p.verify_reference(key,self.digest)
        self.assertNotIn('paired Vulkan',self.submitted)

    def test_damaged_or_absent_link(self):
        real=self.path.read_bytes()
        target=self.records/'other'
        target.write_bytes(real)
        target.chmod(0o400)
        for kind in ('absent','symlink','hardlink','changed','mode','empty'):
            with self.subTest(kind=kind):
                self.path.unlink(missing_ok=True)
                if kind=='symlink':
                    self.path.symlink_to(target)
                if kind=='hardlink':
                    os.link(target,self.path)
                if kind in ('changed','mode','empty'):
                    self.path.write_bytes(dict(mode=real,changed=real+b' ',empty=b'')[kind])
                    self.path.chmod(0o600 if kind=='mode' else 0o400)
                with self.assertRaises(s.Stop):self.check()
                self.assertNotIn('graphics plan',self.submitted)

    def test_series(self):
        self.check()
        self.submitted.clear()
        with patch.object(p.passive,'machine',side_effect=AssertionError),\
                patch.object(p.passive,'persist',side_effect=AssertionError):
            doc=p.verify_series(p.passive.token(self.ret))
        self.assertEqual(doc['observations'],[p.passive.token(x) for x in (self.a,self.b,self.ret)])
        self.assertEqual(doc['pairs'][0],self.initial)
        self.assertEqual(doc['pairs'][1]['receipt_sha256'],self.digests['79'])
        self.assertEqual(doc['pairs'][1]['reference_58'],self.digest)
        self.assertEqual(self.submitted,['58 recorded calculation','79 recorded calculation'])
        for f in ('hardware_tested','inference_authorized','promotion_authorized','efi_state_checked'):
            self.assertIs(doc[f],False)

    def test_missing_or_unrelated_series(self):
        with self.assertRaises(s.Stop):p.verify_series(p.passive.token(self.a))
        with self.assertRaises(s.Stop):p.verify_series(p.passive.token(self.b))
        with self.assertRaises(s.Stop):p.verify_series(p.passive.token(self.ret))
        self.assertFalse(self.submitted)
        self.check()
        self.submitted.clear()
        original=self.ret
        for key,bad in (('boot',self.a['boot']),('reference','a'*64),
                        ('after_trial',None),('after_trial',p.passive.token(self.a)),
                        ('after_trial','79-'+'b'*64)):
            self.ret=dict(original,**{key:bad})
            with self.subTest(key=key),self.assertRaises(s.Stop):
                p.verify_series(p.passive.token(self.ret))
        self.assertFalse(self.submitted)

    def test_series_rejects_replacement(self):
        self.check()
        key=p.passive.token(self.ret)
        for build in ('58','79'):
            raw=self.seals[build]
            self.seals[build]=raw+b' '
            with self.assertRaises(s.Stop):p.verify_series(key)
            self.seals[build]=raw
            for change in (dict(historical=False),dict(attempted=True),dict(authorized=True),
                           dict(models=1),dict(receipt_sha256='f'*64)):
                self.err={build+' recorded calculation':change}
                with self.assertRaises(s.Stop):p.verify_series(key)
            self.err={}

    def test_mid_report_changes(self):
        self.check()
        key=p.passive.token(self.ret)
        for change in ('pointer','pair','proof'):
            def changed(label,*args,**kw):
                answer=self.fake(label,*args,**kw)
                if label=='79 recorded calculation':
                    if change=='pointer':
                        self.names['58']='58-s2-d14-20261221-122202'
                    elif change=='pair':
                        self.path.chmod(0o600)
                    else:
                        self.seals['58']+=b' '
                return answer
            with self.subTest(change=change),patch.object(p,'invoke',changed),self.assertRaises(s.Stop):
                p.verify_series(key)
            self.path.chmod(0o400)
            self.names['58']=self.initial['s2']

    def test_no_replacement_and_no_accidental_disclosure(self):
        with self.assertRaises(FileExistsError):p.binding(self.initial,save=True)
        self.assertNotIn(b'boot',self.path.read_bytes())
        self.assertNotIn(b'lanes',self.path.read_bytes())
        self.records.chmod(0o750)
        with self.assertRaises(s.Stop):self.check()
        self.records.chmod(0o700)
        self.assertNotIn('graphics plan',self.submitted)

    def test_earlier_or_incompatible_packed_proof(self):
        raw=self.seals['58']
        for change in (dict(finished_uptime_s=6000),dict(started_uptime_s=1),
                       dict(finished_uptime_s=2741),dict(finished_uptime_s=True),
                       dict(s2=dict(run=self.names['79'])),dict(reference_58='d'*64),
                       dict(stack='d'*64),dict(authorized=True),dict(build=79),
                       dict(schema='old'),dict(scope='real')):
            with self.subTest(change=change),self.assertRaises(s.Stop):
                self.seals['58']=s.encoded(dict(s.decode(raw),**change))
                p.pair_record(self.a,self.names['58'],s.digest(self.seals['58']),None)
        self.seals['58']=raw
        with self.assertRaisesRegex(s.Stop,'outside observation window'):
            p.pair_record(self.a,self.names['58'],self.digest,None,live=True)
        with self.assertRaises(s.Stop):
            p.pair_record(self.b,self.names['79'],self.digests['79'],'c'*64)
        with self.assertRaises(s.Stop):
            p.pair_record(self.b,self.names['79'],self.digest,self.digest)

    def test_fail_stops_before_next(self):
        self.check()
        order=self.submitted.copy()
        for i,self.halt in enumerate(order):
            with self.subTest(label=self.halt):
                self.submitted.clear()
                with self.assertRaises(s.Stop):self.check()
                self.assertEqual(self.submitted,order[:i+1])

    def test_invalid_receipts(self):
        for name,change in [
                ('graphics plan',dict(bound_s=60)),('graphics plan',dict(steps=[])),
                ('driver files',dict(ok=False)),('packed eligibility',dict(s2='stale')),
                ('packed eligibility',dict(exit=1)),('packed eligibility',dict(authorized=True)),
                ('packed eligibility',dict(attempted=True)),('58 recorded calculation',dict(historical=False)),
                ('58 recorded calculation',dict(receipt_sha256='a'*64)),
                ('one packed dispatch',dict(models=1)),('one packed dispatch',dict(receipt='../unexpected')),
                ('one packed dispatch',dict(attempted=False)),('one packed dispatch',dict(result=dict(ok=0))),
                ('79 recorded calculation',dict(receipt_sha256='b'*64))]:
            with self.subTest(name=name,change=change):
                self.err={name:change}
                with self.assertRaises(s.Stop):self.check()

    def test_stale(self):
        self.old=True
        with self.assertRaises(s.Stop):self.check()
        self.old=False
        with self.assertRaises(s.Stop):p.observation(p.passive.token(self.a),None)
        with self.assertRaises(s.Stop):p.observation(p.passive.token(self.b),None)
        self.assertFalse(self.submitted)

    def test_same_pointer(self):
        with patch.object(p.os.path,'lexists',return_value=True),self.assertRaises(s.Stop):
            self.check()
        self.assertNotIn('one packed dispatch',self.submitted)


if __name__=='__main__':
    unittest.main()
