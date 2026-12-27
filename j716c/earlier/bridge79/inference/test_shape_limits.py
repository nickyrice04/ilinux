"""Private files and fakes. No compiler, systemd unit, GPU or client is started."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bindings as b
from shape import check, limits as l, proof, trial, watch

UNIT='eye-packed-0123456789abcdef.scope'


class Safety(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ent=self.root/'user.slice'/UNIT
        self.ent.mkdir(parents=True)
        for name,v in l.CONTROL.items():
            (self.ent/name).write_text(str(v)+'\n')
        (self.ent/'cgroup.procs').write_text(str(os.getpid())+'\n')
        self.enterContext(patch.object(l,'ROOT',self.root))
        read=l.read
        self.cg='0::/user.slice/'+UNIT
        self.enterContext(patch.object(l,'read',lambda p:self.cg if p=='/proc/self/cgroup' else read(p)))
        self.cmd=watch.sandbox(Path('/lab/fixture'),Path('/dev/dri/renderD209'))

    def test_actual_leaf_values(self):
        self.assertEqual(l.verify(UNIT), l.CONTROL)
        for name,v in l.CONTROL.items():
            p=self.ent/name
            for wrong in ['max','',str(v+1),str(-1),'2.5','9'*5000]:
                p.write_text(wrong)
                with self.subTest(name=name,bad=wrong[:12]), self.assertRaises(l.Refuse):
                    l.verify(UNIT)
            p.write_text(str(v))
        (self.ent/'memory.max').write_text('65536')
        with self.assertRaises(l.Refuse):l.verify(UNIT)

    def test_other_scope_or_process(self):
        for bad in ('', '0::/','0::/user.slice/test.scope','1::/'+UNIT,'0::/../'+UNIT,
                    '0::/user.slice/'+UNIT+'\n0::/user.slice/'+UNIT):
            self.cg=bad
            with self.assertRaises(l.Refuse):l.verify(UNIT)
        self.cg='0::/user.slice/'+UNIT
        for other in ('1','1\n'+str(os.getpid()),str(os.getpid())+'\n2'):
            (self.ent/'cgroup.procs').write_text(other)
            with self.assertRaises(l.Refuse):l.verify(UNIT)

    def test_requested_values(self):
        with patch.object(l.secrets,'token_hex',return_value='0123456789abcdef'):
            argv=l.scope(self.cmd)
        self.assertIn('--unit='+UNIT,argv)
        for arg in ('--scope','--user','--collect','MemorySwapMax=0','OOMPolicy=kill',
                    'TasksMax=128','MemoryMax=2147483648','MemoryHigh=1610612736',
                    'RuntimeMaxSec=12s'):
            self.assertEqual(argv.count(arg),1)
        self.assertEqual(argv[argv.index(UNIT)+1:], [str(os.getpid()),*self.cmd])
        self.assertFalse(any('--on-' in k for k in argv))
        self.assertEqual(trial.plan()['resource_limits'],l.policy())

    def test_checked_exec_and_missing_controls(self):
        with patch.object(l.ctypes,'CDLL') as lib,patch.object(l,'files') as files,\
                patch.object(l.os,'getppid',return_value=42),patch.object(l.os,'execve') as ex:
            lib.return_value.prctl.return_value=0
            l.enter(UNIT,'42',self.cmd)
            files.assert_called_once()
            ex.assert_called_once_with('/usr/bin/bwrap',self.cmd,{'PATH':'/usr/bin','LANG':'C'})
            ex.reset_mock()
            changes=[]
            for flag in ('--unshare-all','--die-with-parent','--new-session','--clearenv','--cap-drop',
                         '--dev-bind','--tmpfs','/lab/check'):
                alt=self.cmd.copy()
                alt.remove(flag)
                changes.append(alt)
            for i,flag in enumerate(self.cmd):
                if flag=='--size':
                    alt=self.cmd.copy()
                    alt[i+1]=str(2**36)
                    changes.append(alt)
            changes.extend([self.cmd[:-2]+['--bind','/','/any']+self.cmd[-2:],
                            [x.replace('renderD209','card0') for x in self.cmd]])
            for i,cmd in enumerate(changes):
                with self.subTest(case=i),self.assertRaises(l.Refuse):l.enter(UNIT,'42',cmd)
            with self.assertRaises(l.Refuse):l.enter(UNIT,'15',self.cmd)
            (self.ent/'pids.max').write_text('max')
            with self.assertRaises(l.Refuse):l.enter(UNIT,'42',self.cmd)
            ex.assert_not_called()

    def test_no_limit_increases(self):
        for current,expected in [((100,200),50), ((10,100),10), ((-1,-1),50), ((38,-1),38)]:
            with patch.object(l.resource,'getrlimit',return_value=current),\
                    patch.object(l.resource,'setrlimit') as setlimit:
                l.cap(0,50)
                setlimit.assert_called_once_with(0,(expected,expected))

    def test_bounded_build_records(self):
        output=self.root/'dummy'
        output.write_bytes(b'x'*11)
        self.assertEqual(check.product(output,11),b'x'*11)
        with self.assertRaises(b.Mismatch):check.product(output,10)
        def make(data,status=0):
            def job(argv,**kw):
                kw['stdout'].write(data)
                return Mock(wait=Mock(return_value=status),poll=Mock(return_value=status))
            return job
        with patch.object(check.subprocess,'Popen',make(b'abc')):
            self.assertEqual(check.command(self.root,['fake']),b'abc')
        for data,code in ((b'a'*65537,0),(b'abc',1)):
            with patch.object(check.subprocess,'Popen',make(data,code)),self.assertRaises(b.Mismatch):
                check.command(self.root,['fake'])

    def test_policy_and_no_plan_side_effects(self):
        with patch.object(watch.subprocess,'Popen',side_effect=AssertionError('launched')), \
                patch.object(l.os,'execve',side_effect=AssertionError('launched')), \
                patch.object(l,'read',side_effect=AssertionError('opened controller')):
            a=trial.main(['plan'])
        self.assertFalse(a['authorized'] or a['attempted'])
        self.assertIn(HERE/'shape/limits.py',proof.POLICY)
        d=proof.expected(58,{},None)
        d['resource_limits']['cgroup']['memory.max']+=1
        self.assertEqual(l.CONTROL['memory.max'],2**31)
        self.assertNotEqual(d['resource_limits'],l.policy())


if __name__=='__main__':
    unittest.main()
