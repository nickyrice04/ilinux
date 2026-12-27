"""Exercise the temporary systemd transaction against a mock root and mocked service manager."""
import contextlib,hashlib,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import reserve_guard as g,generate

class Trial(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        d=self.d=Path(temp.name)
        root=d/'run'
        drop=d/'drop'
        self.current='base'
        self.calls=[]
        self.fault=None
        self.files=0
        payload=generate.image().encode()
        self.assertEqual(g.digest(payload),g.PIN)
        def action(*args):
            self.calls.append(args)
            self.assertIn(args,[('daemon-reload',),('restart',g.UNIT)])
            if self.fault==len(self.calls):raise RuntimeError('simulated interruption')
            if args[0]=='restart':self.current='trial' if g.OVERRIDE.exists() else 'base'
        def state(unit,trial=False,*,pid_check=True):
            if unit==g.SAFE:return 5
            self.assertEqual(unit,g.UNIT)
            self.assertEqual(g.OVERRIDE.exists(),trial)
            if pid_check:self.assertEqual(self.current,'trial' if trial else 'base')
            return 10 if trial else 9
        self.real_create=original=g.create
        def owner(path,uid=0):return path.lstat()
        def create(path,data,mode,uid=0):
            self.files+=1
            if self.fault==-self.files:raise RuntimeError('test write')
            original(path,data,mode)
        p=patch.multiple(g,ROOT=root,DROP=drop,SCRIPT=root/'requester.py',OVERRIDE=drop/'96.conf',
                         KEY=root/'selection',check_host=lambda:(5,9),hold=contextlib.nullcontext,
                         state=state,health=lambda n:None,controls=lambda:(1,),neutral=lambda:True,
                         owner=owner,parent=lambda d:None,PAYLOAD=payload,system=action)
        p.start()
        self.addCleanup(p.stop)
        self.enterContext(patch.object(g,'create',create))
    def closed(self):
        self.assertEqual(self.current,'base')
        self.assertEqual(list(self.d.iterdir()),[])
    def test_success(self):
        t=g.Trial()
        t.start()
        self.assertEqual(g.KEY.read_bytes(),b'0')
        self.assertEqual(g.KEY.stat().st_mode&0o777,0o640)
        self.assertEqual(g.OVERRIDE.read_bytes(),g.CONFIG)
        self.assertEqual(g.SCRIPT.read_bytes(),g.PAYLOAD)
        self.assertEqual(self.current,'trial')
        g.KEY.write_bytes(b'T')
        t.finish()
        self.closed()
    def test_selector_group(self):
        with patch.object(g.os,'fchown') as chown:
            # Test the underlying ownership call even without root.
            self.real_create(self.d/'switch',b'0',0o640,1000)
            self.assertEqual(chown.call_args.args[1:],(1000,0))
            self.assertEqual((self.d/'switch').stat().st_mode&0o777,0o640)
    def test_key_edit(self):
        t=g.Trial()
        t.start()
        g.KEY.chmod(0o000)
        t.finish()
        self.closed()
    def test_failures(self):
        for k in [-1,-2,-3,1,2]:
            with self.subTest(k=k):
                self.calls=[]
                self.files=0
                self.fault=k
                t=g.Trial()
                with self.assertRaises(RuntimeError):t.start()
                t.finish()
                self.closed()
    def test_drift(self):
        with patch.object(g,'PAYLOAD',b'bad'):
            with self.assertRaises(RuntimeError):g.Trial().start()
        self.closed()
    def test_cancellation(self):
        for key in (b'R',b'?',b''):
            with self.subTest(key=key):
                t=g.Trial()
                try:
                    t.start()
                    r,w=os.pipe()
                    try:
                        os.write(w,key)
                        os.close(w)
                        t.safe=t.pid=os.getpid()
                        try:
                            if key==b'R':t.observe(r)
                            else:
                                with self.assertRaises(RuntimeError):t.observe(r)
                        finally:t.safe=5
                    finally:os.close(r)
                finally:t.finish()
                self.closed()
    def test_deadline(self):
        t=g.Trial()
        try:
            t.start()
            with patch.object(g,'CLOCK',side_effect=[1.,1512.]):
                with self.assertRaisesRegex(RuntimeError,'deadline'):t.observe(-1)
        finally:t.finish()
        self.closed()
    def test_busy(self):
        t=g.Trial()
        g.ROOT.mkdir()
        g.KEY.write_text('existing')
        with self.assertRaises(FileExistsError):t.start()
        t.finish()
        self.assertEqual(g.KEY.read_text(),'existing')
    def test_neutral(self):
        for n in [1,2,3]:
            t=g.Trial()
            visits=iter([True]*(n-1)+[False]+[True]*10)
            with patch.object(g,'neutral',side_effect=visits):
                with self.assertRaises(RuntimeError):t.start()
                t.finish()
            self.closed()

if __name__=='__main__':unittest.main()
