"""Tiny in-memory reproducer. Starts no child, sends no signal and opens no device or scratch file.

The original Gap cases reproduced two false passes. They now require refusal
on those same paths. Kernel membership and the local runner lock are fakes.
"""
import contextlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import signal
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from live import cage, guard  # noqa: E402

DENIED = []


def no_live(event, args):
    if event == 'open':
        if not args or not isinstance(args[0], (str, bytes)):
            return
        if not (os.fsdecode(args[0]) + '/').startswith(('/dev/', '/proc/', '/run/', '/sys/', '/tmp/')):
            return
    elif not event.startswith(('socket.', 'subprocess.', 'os.fork', 'os.exec', 'os.posix_spawn', 'os.kill', 'os.system')):
        return
    DENIED.append(event)
    raise AssertionError('live operation in offline check')


class FakePath(PurePosixPath):
    def resolve(self):
        return self


class Job:
    """The Popen leader is the bwrap monitor. The payload is in its own session."""

    def __init__(self, leader_obeys_term):
        self.pid, self.returncode, self.now = 4242, None, 0.0
        self.obeys, self.signals, self.payload_alive = leader_obeys_term, [], True

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.now += timeout
            raise subprocess.TimeoutExpired('fake', timeout)
        return self.returncode

    def killpg(self, group, sig):
        assert group == self.pid
        self.signals.append(sig)
        if sig == signal.SIGKILL or self.obeys:
            self.returncode = -sig
        # payload_alive stays True: it models a kernel wait that no signal ends.


def timed_out(job):
    def members():
        return (job.pid,) if job.signals and job.payload_alive else ()

    with patch.object(guard, 'Path', FakePath), \
         patch.object(guard.cage, 'verify', return_value={}) as verify, \
         patch.object(guard.cage, 'members', members), \
         patch.object(guard.time,'sleep'), \
         patch.object(guard.tempfile, 'TemporaryFile', lambda dir: contextlib.closing(io.BytesIO())), \
         patch.object(guard.sp, 'Popen', return_value=job), \
         patch.object(guard.os, 'killpg', job.killpg), \
         patch.object(guard.time, 'monotonic', lambda: job.now):
        try:
            guard.run(['fake'], Mock(), cwd=FakePath('/tmp/fake'), timeout=1)
        except (guard.Deadline,cage.Refusal) as exc:
            return exc, verify.call_count
    raise AssertionError('no deadline')


def collected(hanging=False, survives=True):
    """cage.collect with a valid 'aborted' reply, while the fake scope still holds a process."""
    line = cage.command(['fake'], limits=cage.TINY)
    unit = next(x[7:] for x in line if x.startswith('--unit='))
    rd, wr = os.pipe()
    os.write(wr, json.dumps({'unit': unit, 'slice':cage.SLICE,
                             'report': {'verdict': 'aborted', 'exit': 2}}).encode())
    if not hanging:
        os.close(wr)
    err_rd, err_wr = os.pipe()
    os.close(err_wr)
    child = Mock(stdout=os.fdopen(rd, 'rb', buffering=0),
                 stderr=os.fdopen(err_rd, 'rb', buffering=0))
    child.wait.return_value, child.poll.return_value = 2, None if hanging else 2
    reads = []

    def kernel_text(path, cap=4096):
        reads.append(str(path))
        return 'MemAvailable: 9000000 kB\n' if path.name == 'meminfo' else 'populated 1\n'

    def empty():
        reads.append('population')
        return reads.count('population') == 1 or not survives

    try:
        with patch.object(cage.subprocess, 'Popen', return_value=child), \
             patch.object(cage, 'exclusive', contextlib.nullcontext), \
             patch.object(cage, 'slice_empty', empty), \
             patch.object(cage.time,'sleep'), \
             patch.object(cage, 'kernel_text', kernel_text), \
             patch.object(cage.time, 'monotonic', side_effect=[0] + [19 if hanging else 1] * 15):
            return cage.collect(line), reads, child
    except cage.Refusal as exc:
        return exc, reads, child
    finally:
        if hanging:
            os.close(wr)


class Regressions(unittest.TestCase):
    def test_runner_detects_a_surviving_payload(self):
        argv = guard.bwrap(['fake'], [], '/work')
        self.assertIn('--new-session', argv)  # so killpg on the leader's group misses the payload
        job = Job(leader_obeys_term=True)
        error, verifications = timed_out(job)
        self.assertEqual(job.signals, [signal.SIGTERM])
        self.assertTrue(job.payload_alive)
        self.assertIsInstance(error, cage.Refusal)
        self.assertIn('left tasks behind', str(error))
        self.assertEqual(verifications, 1)

    def test_caller_rejects_a_reply_from_a_populated_scope(self):
        result, reads, child = collected()
        self.assertIsInstance(result, cage.Refusal)
        self.assertIn('shutdown not confirmed for eyelinux-media-', str(result))
        self.assertEqual(reads.count('population'), 2+cage.STOP_S*20)
        child.kill.assert_not_called()


class Control(unittest.TestCase):
    def test_clean_deadline_and_empty_scope(self):
        job = Job(leader_obeys_term=True)
        job.payload_alive = False
        error, _ = timed_out(job)
        self.assertIsInstance(error, guard.Deadline)
        result, reads, _ = collected(survives=False)
        self.assertEqual(result, (2, {'verdict': 'aborted', 'exit': 2}))
        self.assertEqual(reads.count('population'), 2)

    def test_stubborn_leader_is_killed(self):
        job = Job(leader_obeys_term=False)
        self.assertIsInstance(timed_out(job)[0], cage.Refusal)
        self.assertEqual(job.signals, [signal.SIGTERM, signal.SIGKILL])

    def test_held_pipe_is_refused(self):
        result, _, child = collected(hanging=True,survives=False)
        self.assertIsInstance(result, cage.Refusal)
        child.kill.assert_called_once()


if __name__ == '__main__':
    sys.addaudithook(no_live)
    result = unittest.main(exit=False, verbosity=2).result
    raise SystemExit(bool(DENIED or not result.wasSuccessful()))
