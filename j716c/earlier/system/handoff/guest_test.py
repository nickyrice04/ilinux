"""Read only the fixture mounted by test.py. Never import DSH or open the host controller."""
import ast
import fcntl
import io
import os
import json
from pathlib import Path
import queue
import struct
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch
sys.path.insert(0,'/')
from guest import check, emit, ready, spec
D=spec()
check(Path('/spec.json').exists() and not Path('/run/ilinux-cpu').exists())

def load(path, source):
    m=types.ModuleType('session_lock')
    exec(compile(source,'session_lock.py','exec'),vars(m))
    m.LOCK=path/'lock'
    m.acquire.__defaults__=(m.LOCK,)
    m.INHIBIT=path/'inhibit'
    m.REQUEST=path/'limits'/'request'
    m.STATUS=path/'cpu'/'status'
    m.THERMAL=m.REQUEST.with_name('thermal.json')
    m.POLS=path/'pol'
    return m

def save(path,**kwargs):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(kwargs))
    tmp.replace(path)

def set_limits(m, up=False):
    for i,v in zip((0,6,12),(2652000,2652000,2580000) if up else (1992000,1992000,1980000)):
        path=m.POLS/f'policy{i}'/'scaling_max_freq'
        if not path.parent.is_dir():path.parent.mkdir(parents=True)
        # A sysfs read returns a whole value. Use atomic replacement in the fixture.
        tmp=path.with_suffix('.tmp')
        tmp.write_text(str(v)+'\n')
        tmp.replace(path)

def request(m,up=False):
    fd=os.open(m.REQUEST,os.O_WRONLY|os.O_CREAT,0o600)
    try:check(os.pwrite(fd,b'2652000\n' if up else b'2100000\n',0)==8)
    finally:os.close(fd)

def status(m,kind='inhibited',target=2100000):
    save(m.STATUS,state=kind,profile='H',request_khz=target,since=time.monotonic())

def cycle(m, up=False):
    save(m.THERMAL,requested_khz=2652000 if up else 2100000,cap_khz=2652000 if up else 1992000,
         t=round(time.time(),1))

def init(m):
    m.INHIBIT.touch()
    for p in [m.STATUS.parent,m.REQUEST.parent]:
        p.mkdir(exist_ok=True)
    request(m)
    set_limits(m)
    cycle(m)
    status(m)

class FakeTime:
    def __init__(self, when=lambda _:None):
        self.v=0
        self.when=when
    def monotonic(self):return self.v
    def sleep(self,seconds):
        if seconds<=0:raise RuntimeError('nonpositive sleep')
        self.v+=seconds
        self.when(self.v)

class Tests(unittest.TestCase):
    def setUp(self):
        self.p=tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.p.cleanup)
        self.m=load(Path(self.p.name),D['new'])
        init(self.m)
        self.w=self.m.Handoff()
        self.addCleanup(self.w.close)
        self.assertGreaterEqual(self.w.fd,0)
        self.assertFalse(self.w.drain())
        self.assertFalse(os.get_inheritable(self.w.fd))
    def exclusive(self):
        with self.m.INHIBIT.open('rb') as other:
            fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def test_ordinary_inotify(self):
        m,w=self.m,self.w
        cycle(m)
        self.assertTrue(w.drain())
        status(m)
        self.assertTrue(w.drain())
        request(m,True)
        self.assertFalse(w.drain())
        set_limits(m,True)
        cycle(m,True)
        self.assertTrue(w.drain())
        self.assertFalse(m._applied())
        request(m)
        self.assertFalse(w.drain())
        set_limits(m)
        cycle(m)
        self.assertTrue(w.drain())
        self.assertTrue(m._applied())
    def test_order_after_coalescing(self):
        m,w=self.m,self.w
        for _ in range(5):
            cycle(m)
            request(m,True)
            request(m,False)
        self.assertFalse(w.drain())
        cycle(m)
        self.assertTrue(w.drain())
    def test_fast_with_no_wall_time(self):
        m,w=self.m,self.w
        cycle(m)
        # Equal modification times provide no ordering at all.
        for p in (m.REQUEST,m.THERMAL):os.utime(p,ns=(1000,1000))
        self.assertFalse(w.drain())  # request was touched, lose proof
        w._watch()
        cycle(m)
        with patch.object(w,'_wait',side_effect=AssertionError('unexpected delay')):
            with w.inhibit():
                with self.assertRaises(BlockingIOError):self.exclusive()
        self.exclusive()
    def test_altered_clock(self):
        m,w=self.m,self.w
        cycle(m)
        request(m,True)
        request(m)
        self.assertFalse(w.drain())
        # Even a report seemingly from the future does not authorize an early start.
        os.utime(m.THERMAL,ns=(2_000_000_000_000_000_000,)*2)
        self.assertFalse(w.drain())
    def test_owner_released(self):
        m,w=self.m,self.w
        cycle(m)
        with m.acquire(path=m.LOCK,handoff=w) as lease:
            self.assertIsNotNone(lease.pause)
            with self.assertRaisesRegex(RuntimeError,'benchmark'):m.acquire(path=m.LOCK,handoff=w)
        self.assertIsNone(lease.pause)
        self.exclusive()
    def test_external_control(self):
        status(self.m,'external control')
        cycle(self.m)
        self.w.inhibit().close()
        self.exclusive()
    def test_transient_rise(self):
        m,w=self.m,self.w
        cycle(m)
        request(m,True)
        request(m)
        status(m)
        sequence=[]
        def advance(_):
            sequence.append(1)
            if len(sequence)==1:
                set_limits(m,True)
                cycle(m,True)
            elif len(sequence)==2:
                set_limits(m)
                cycle(m)
            else:raise AssertionError('stuck')
        with patch.object(w,'_wait',side_effect=advance):
            w.inhibit().close()
        self.assertEqual(len(sequence),2)
        self.exclusive()
    def test_high_path(self):
        m,w=self.m,self.w
        set_limits(m,True)
        cycle(m)
        with patch.object(w,'_wait',side_effect=lambda t:set_limits(m)) as wait:
            w.inhibit().close()
            wait.assert_called_once()
    def test_malformed_state(self):
        m=self.m
        m.STATUS.write_text('{}')
        with self.assertRaises(KeyError):self.w.inhibit()
        self.exclusive()
    def test_large_state(self):
        m=self.m
        m.STATUS.write_text(' '*5000)
        with self.assertRaisesRegex(RuntimeError,'coordination'):self.w.inhibit()
        self.exclusive()
    def test_missing_receipt(self):
        self.m.THERMAL.unlink()
        with self.assertRaises(FileNotFoundError):self.w.inhibit()
        self.exclusive()
    def test_busy(self):
        m=self.m
        m.time=FakeTime()
        with m.INHIBIT.open('rb') as x:
            fcntl.flock(x,fcntl.LOCK_EX)
            with self.assertRaisesRegex(RuntimeError,'did not yield'):self.w.inhibit()
        self.assertLess(m.time.v,6.1)
        self.exclusive()
    def test_stale_without_watch(self):
        m=self.m
        m.time=FakeTime()
        with self.assertRaisesRegex(RuntimeError,'timed out'):m.Handoff(False).inhibit()
        self.assertAlmostEqual(m.time.v,6.0)
        self.exclusive()
    def test_no_watch_both_between_polls(self):
        m=self.m
        status(m,'ready')
        def tick(t):
            if t <= .081:
                status(m)
                cycle(m)
        m.time=FakeTime(tick)
        m.Handoff(False).inhibit().close()
        self.assertAlmostEqual(m.time.v,.08)

    def test_no_watch_pending_status(self):
        m=self.m
        status(m,'work',2652000)
        m.time=FakeTime(lambda t:cycle(m))
        with self.assertRaisesRegex(RuntimeError,'timed out'):
            m.Handoff(False).inhibit()
        self.exclusive()

    def test_no_watch(self):
        m=self.m
        m.time=FakeTime(lambda t:cycle(m))
        m.Handoff(False).inhibit().close()
        self.assertAlmostEqual(m.time.v,.08)
        self.exclusive()
    def test_overflow_rejects_ready(self):
        w,m=self.w,self.m
        cycle(m)
        self.assertTrue(w.drain())
        with patch.object(m.os,'read',return_value=struct.pack('iIII',-1,0x4000,0,0)):
            self.assertFalse(w.drain())
        self.assertEqual(w.fd,-1)
        self.assertFalse(w.ack)
    def test_interrupted_read_discards_history(self):
        w,m=self.w,self.m
        cycle(m)
        self.assertTrue(w.drain())
        with patch.object(m.os,'read',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):w.drain()
        self.assertEqual(w.fd,-1)
        self.exclusive()
    def test_loss(self):
        w,m=self.w,self.m
        cycle(m)
        self.assertTrue(w.drain())
        m.REQUEST.rename(m.REQUEST.with_suffix('.gone'))
        request(m)
        self.assertFalse(w.drain())
        self.assertEqual(w.fd,-1)
    def test_session_integration(self):
        # Execute the real engine's run and its lease fragment in a stub object.
        tree=ast.parse(D['engine'])
        cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='Engine')
        code=[f for f in cls.body if isinstance(f,ast.FunctionDef) and f.name=='run'][0]
        body=[f for f in cls.body if isinstance(f,ast.FunctionDef) and f.name=='perform'][0]
        snippet=next(q for q in body.body if isinstance(q,ast.Try))
        v={'session_lock':self.m,'queue':queue,'check':lambda x,y:check(x),'LocalError':RuntimeError}
        exec(compile(ast.Module(body=[code],type_ignores=[]),'engine','exec'),v)
        obj=types.SimpleNamespace(halt=threading.Event(),jobs=queue.Queue())
        obj.halt.set()
        obj.clear=lambda:None
        v['run'](obj)
        self.assertEqual(obj.handoff.fd,-1)
        v['self']=obj
        obj.lease=None
        obj.handoff=self.w
        for _ in range(2):
            cycle(self.m)
            exec(compile(ast.Module(body=[snippet],type_ignores=[]),'engine','exec'),v)
            self.assertFalse(obj.lease.pause.closed)
            obj.lease.pause.close()
            obj.lease.pause=None
        obj.lease.close()
        self.exclusive()
    def test_descriptor_stability(self):
        m,w=self.m,self.w
        n=len(os.listdir('/proc/self/fd'))
        for _ in range(160):
            cycle(m)
            w.inhibit().close()
        self.assertEqual(n,len(os.listdir('/proc/self/fd')))

def tests():
    stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    return {'ran':result.testsRun,'errors':[v.id() for v,t in result.errors+result.failures],
            'diagnostic':stream.getvalue()[-2400:] if not result.wasSuccessful() else ''}

if __name__=='__main__':
    start=ready()
    emit('result',start=start,at=time.monotonic(),suite=tests())
