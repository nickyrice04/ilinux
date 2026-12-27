#!/usr/bin/python3 -IB
"""Run the project glfix suite in place on either source version, using no child processes."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
PATCH = HERE/'glfix-containment.patch'
DIGEST = 'ec34c294b88c8e875a332e58ad2c3d4f1fd96e8177fdf21a1de72b5ffb39da5a'
BLOCK = ('/dev/', '/sys/', '/proc/', '/run/')
forbidden = []


def audit(event, args):
    if event in ('open','os.listdir','os.scandir'):
        if not args or not isinstance(args[0], (str,bytes)) or not (os.fsdecode(args[0])+'/').startswith(BLOCK):
            return
    elif not (event.startswith(('socket.', 'subprocess.', 'os.spawn', 'os.posix_spawn', 'os.exec', 'os.fork'))
              or event in ('os.system','os.kill','os.killpg')):
        return
    forbidden.append(event)
    raise AssertionError('forbidden host interaction')


class Simulation:
    """Only sleep, wait, stop, continue and termination are needed by tests/test_glfix.py."""
    def __init__(self):
        self.now = 100.0
        self.child = None
        self.calls = []

    def time(self):
        return self.now

    monotonic = time

    def start(self, argv, **kw):
        if argv[0] != '/usr/bin/sleep' or len(argv)!=2 or (self.child and self.child.poll() is None):
            raise AssertionError('unexpected command')
        self.child = Delay(self, float(argv[1]))
        self.calls.append(argv[1])
        return self.child

    def signal(self,pid,sig):
        if pid != self.child.pid:
            raise AssertionError('wrong child')
        if sig == signal.SIGSTOP:
            self.child.paused=True
        elif sig == signal.SIGCONT:
            self.child.paused=False
        elif sig in (signal.SIGTERM,signal.SIGKILL):
            self.child.returncode=-sig
        else:
            raise AssertionError('unexpected signal')


class Delay:
    def __init__(self,sim,seconds):
        self.sim,self.left=sim,seconds
        self.pid,self.paused,self.returncode=42,False,None
        self.stdout=io.BytesIO()

    def poll(self):
        return self.returncode

    def wait(self,timeout):
        if self.returncode is None:
            duration = timeout if self.paused else min(self.left, timeout)
            self.sim.now+=duration
            if not self.paused:
                self.left-=duration
            if self.left>0:
                raise subprocess.TimeoutExpired('delay', timeout)
            self.returncode=0
        return self.returncode


def load(name, relative, staged, proposal):
    mod = ModuleType(name)
    mod.__file__ = str(HERE.parent / relative)
    src = proposal.versions(relative)[staged]
    sys.modules[name] = mod
    exec(compile(src, mod.__file__, 'exec'), mod.__dict__)
    return mod


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--original',action='store_true')
    index=int(not p.parse_args().original)
    sys.addaudithook(audit)
    if hashlib.sha256(PATCH.read_bytes()).hexdigest()!=DIGEST:
        raise SystemExit('recheck proposal')
    import test_contain as proposal
    with tempfile.TemporaryDirectory(dir=HERE,prefix='.suite-') as scratch:
        tempfile.tempdir=scratch
        os.environ.update(HOME=scratch, TMPDIR=scratch)
        core=load('common','tools/common.py',index,proposal)
        for name in ('src','build','piglit','launch','runner'):
            load(name,'tools/'+name+'.py',index,proposal)
        tests=load('glfix_suite','tests/test_glfix.py',index,proposal)
        fake=Simulation()
        with patch.object(core,'time',fake), patch.object(tests,'time',fake), \
             patch.object(core,'signal_tree',fake.signal), patch.object(subprocess,'Popen',fake.start):
            suite=unittest.defaultTestLoader.loadTestsFromModule(tests)
            result=unittest.TextTestRunner().run(suite)
        if forbidden or result.testsRun!=39 or result.skipped or not result.wasSuccessful():
            raise SystemExit('incomplete suite')
        # Negative control for the two cases missing from the first scratch run.
        with patch.object(core,'sha',return_value='0'*64):
            changed=unittest.defaultTestLoader.loadTestsFromTestCase(tests.Pins).run(unittest.TestResult())
        if len(changed.failures)!=2 or changed.errors or forbidden:
            raise SystemExit('pin controls failed')
        print(('original','integrated')[index], '39 passed, 2 pin mutations refused, simulated timers',len(fake.calls))


if __name__=='__main__':
    main()
