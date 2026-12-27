"""Run the real command text in memory with a pretend lock, clock and process start.

The commands' own argument parsing, lock line, error handling and exit text run unchanged.
Every lock, file open, sleep, subprocess and hardware check they reach is a stand-in. Anything
unexpected raises AssertionError, so a test cannot reach the real lock by accident.
"""
from contextlib import contextmanager
import errno
import fcntl
import io
import os
import stat
import sys
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import candidates

TRAILER = "if __name__=='__main__':"
NEVER = float('inf')
LOCKNAME = 'eyelinux-v10.lock'


class Proxy:
    """A module with some names replaced and dangerous ones refused."""
    def __init__(self, real, refuse=(), **names):
        self.__dict__.update(names)
        self._real, self._refuse = real, refuse

    def __getattr__(self, name):
        if name in self._refuse:
            raise AssertionError('refused '+name)
        return getattr(self._real, name)


class LockFile:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def fileno(self):
        return 900

    def write(self, *_):
        raise AssertionError('wrote to the lock file')

    truncate = write


class World:
    """holds: seconds until the other holder lets go. fail: an unrelated error to raise."""
    def __init__(self, holds=0, open_error=None, lock_error=None, interrupt_after=None):
        self.now = self.start = 1000.
        self.free_at = self.now+holds
        self.open_error, self.lock_error = open_error, lock_error
        self.interrupt_at = None if interrupt_after is None else self.now+interrupt_after
        self.opens, self.tries, self.started = [], [], []
        self.began = None
        self.file = LockFile()
        self.out = io.StringIO()

    # clock
    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        if self.interrupt_at is not None and self.now+seconds >= self.interrupt_at:
            self.now = self.interrupt_at
            raise KeyboardInterrupt
        self.now += seconds

    # lock
    def open(self, path, flags, mode=0o777):
        if not str(path).endswith(LOCKNAME):
            raise AssertionError('unexpected open '+str(path))
        self.opens.append(flags)
        if self.open_error:
            raise OSError(self.open_error, os.strerror(self.open_error), str(path))
        return 900

    def flock(self, handle, operation):
        self.tries.append((self.now, operation))
        if self.lock_error:
            raise OSError(self.lock_error, os.strerror(self.lock_error))
        if self.now < self.free_at:
            raise OSError(errno.EWOULDBLOCK, os.strerror(errno.EWOULDBLOCK))

    # what the command does once it owns the lock
    def begin(self, what):
        if self.now < self.free_at or not self.tries:
            raise AssertionError('started without the lock')
        self.began = self.now-self.start
        self.started.append(what)

    def modules(self):
        def fdopen(fd, *_):
            assert fd == 900
            return self.file
        fake_os = Proxy(os, ('fork', 'write', 'unlink', 'remove', 'replace', 'ftruncate', 'pipe', 'execv', 'kill'),
                        open=self.open, fdopen=fdopen, close=lambda fd: None, umask=lambda mask: 0,
                        fstat=lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=os.getuid(), st_nlink=1))
        fake_fcntl = SimpleNamespace(flock=self.flock, LOCK_EX=fcntl.LOCK_EX, LOCK_NB=fcntl.LOCK_NB,
                                     LOCK_SH=fcntl.LOCK_SH, LOCK_UN=fcntl.LOCK_UN)
        fake_time = Proxy(time, monotonic=self.monotonic, sleep=self.sleep)
        return dict(os=fake_os, fcntl=fake_fcntl, time=fake_time)


class FakePath:
    """Only the two paths main() looks at. No real file is read."""
    def __init__(self, name):
        self.name = str(name)

    @classmethod
    def home(cls):
        return cls('/nowhere')

    def __truediv__(self, other):
        return FakePath(self.name+'/'+str(other))

    def __str__(self):
        return self.name

    def exists(self):
        assert self.name == '/var/lib/eyelinux-cpu/inhibit', self.name
        return True            # as on this Mac, where the CPU service is installed

    def read_text(self):
        assert self.name == '/proc/self/status', self.name
        return 'NoNewPrivs:\t0\n'


def shared_module(world):
    """The real reuse/session_lock.py with the same stand-ins."""
    module = ModuleType('session_lock')
    exec(compile(candidates.SHARED.read_text(), 'session_lock.py', 'exec'), module.__dict__)
    class Absent:
        def open(self, *_):
            raise FileNotFoundError
    module.__dict__.update(world.modules(), INHIBIT=Absent(), Lease=lambda fd, mode: world.file)
    return module


def run(source, args, world):
    """Return (exit status, text shown to the owner)."""
    body, trailer = source.split('\n'+TRAILER, 1)[0], TRAILER+source.rsplit('\n'+TRAILER, 1)[1]
    if source.startswith('#!') and '\nGUARD=' in source:      # GUARD holds its own escaped trailer
        body = source.rsplit('\n'+TRAILER, 1)[0]
    g = {'__name__': 'loaded'}
    exec(compile(body, 'command', 'exec'), g)
    names = world.modules()
    names['Path'] = FakePath
    names['signal'] = Proxy(g['signal'], signal=lambda *_: None)
    names['sys'] = Proxy(sys, stdin=SimpleNamespace(isatty=lambda: True), stderr=world.out, path=[])
    names['print'] = lambda *a, **k: print(*a, file=world.out)
    child = SimpleNamespace(poll=lambda: 0, wait=lambda: 0)

    def popen(command, **_):
        world.begin(command)
        return child
    names['subprocess'] = Proxy(g['subprocess'], ('run', 'call', 'check_call', 'check_output'), Popen=popen)
    if 'monitored' in g:                                       # eyelinux-boost
        @contextmanager
        def monitored():
            yield 901
        names.update(monitored=monitored, supervise=lambda *_: None, preflight=lambda: {'die_c': 45.})
    else:                                                      # eyelinux-auto
        g['g'].baseline = lambda: None
        names['session'] = lambda seconds, log: world.begin('session')
    g.update(names, __name__='__main__')
    status, text = 0, ''
    with patch.object(sys, 'argv', ['command', *args]), patch.dict(sys.modules, session_lock=shared_module(world)):
        try:
            exec(compile(trailer, 'trailer', 'exec'), g)
        except SystemExit as stop:
            status = stop.code if isinstance(stop.code, int) else 0 if stop.code is None else 1
            text = stop.code if isinstance(stop.code, str) else ''
    return status, (world.out.getvalue()+text).strip()
