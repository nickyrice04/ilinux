#!/usr/bin/python3 -IBS
"""Offline checks. Uses in-memory files and a fake sync call. Copies nothing and starts nothing."""
import ast
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import types
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KERNEL = ROOT / 'summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964'
spec = importlib.util.spec_from_file_location('model', HERE / 'model.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def patched():
    """Return paced_copy from the patch text, without importing the Shots modules."""
    added = [line[1:] for line in (HERE / 'candidate/paced-copy.patch').read_text().splitlines()
             if line.startswith('+') and not line.startswith('+++')]
    tree = ast.parse('\n'.join(added[:-1]))
    return compile(tree, 'paced-copy.patch', 'exec'), added[-1]


class Stop(Exception):
    pass


class Out(io.BytesIO):
    def fileno(self):
        return 7


def copy(data, window=8, fail_at=None, code=0, symbol=True):
    calls = []

    def push(fd, start, size, flags):
        calls.append((start, size, flags))
        return -1 if fail_at is not None and len(calls) == fail_at else 0

    def need(ok, why):
        if not ok:
            raise Stop(why)

    lib = types.SimpleNamespace(**({'sync_file_range': push} if symbol else {}))
    fake = types.SimpleNamespace(CDLL=lambda *a, **k: lib, get_errno=lambda: code,
                                 c_int=int, c_int64=int, c_uint=int)
    space = dict(ctypes=fake, errno=errno, os=os, need=need)
    exec(patched()[0], space)
    space['WINDOW'] = window
    out = Out()
    space['paced_copy'](io.BytesIO(data), out)
    return out.getvalue(), calls


class Candidate(unittest.TestCase):
    def test_bytes_and_coverage(self):
        for size in (0, 1, 7, 8, 9, 16, 17, 40, 43):
            data = bytes(range(size))
            got, calls = copy(data)
            self.assertEqual(got, data)
            started = [c for c in calls if c[2] == 2]
            self.assertEqual(sum(c[1] for c in started), size)
            self.assertEqual([c[0] for c in started], list(range(0, size, 8)))

    def test_at_most_two_windows_pending(self):
        _, calls = copy(bytes(80))
        done, peak = 0, 0
        for start, size, flags in calls:
            if flags == 7:
                self.assertEqual(start, done)
                done = start + size
            else:
                peak = max(peak, start + size - done)
        self.assertEqual(peak, 16)

    def test_write_error_stops(self):
        for code in (errno.EIO, errno.ENOSPC, errno.EDQUOT):
            with self.assertRaises(Stop):
                copy(bytes(40), fail_at=3, code=code)

    def test_unsupported_call_still_copies(self):
        for code in (errno.ENOSYS, errno.EINVAL, errno.ESPIPE, errno.EOPNOTSUPP):
            got, calls = copy(bytes(40), fail_at=1, code=code)
            self.assertEqual((got, len(calls)), (bytes(40), 1))
        self.assertEqual(copy(bytes(40), symbol=False), (bytes(40), []))

    def test_patch_replaces_only_the_fallback(self):
        text = (HERE / 'candidate/paced-copy.patch').read_text()
        removed = [x for x in text.splitlines() if x.startswith('-') and not x.startswith('---')]
        self.assertEqual([x[1:].strip() for x in removed], ['shutil.copyfileobj(f,out,4<<20)'])
        self.assertEqual(patched()[1].strip(), 'paced_copy(f,out)')
        self.assertIn(removed[0][1:], (ROOT / 'summit/media/shots/ledger.py').read_text())


class Port(unittest.TestCase):
    def test_control_line(self):
        set_ = (m.FREERUN + m.THRESH) // 2
        self.assertEqual(m.polynom(set_, set_, m.THRESH), 1024)
        self.assertGreaterEqual(m.polynom(set_, m.FREERUN, m.THRESH), 2040)
        self.assertLessEqual(m.polynom(set_, m.THRESH, m.THRESH), 4)

    def test_recorded_limits(self):
        for run in ('buffered-yku3a6p_', 'storage-ppvyt44e', 'transactions-2uqsnjnp'):
            row = json.loads((ROOT / f'parity/runs/drive-{run}/report.json').read_text())['settings']['settings']
            self.assertEqual((row['dirty_bytes'], row['dirty_background_bytes'], row['page']),
                             (m.DIRTY_BYTES, m.BG_BYTES, m.PAGE))
            self.assertIn('[kyber]', row['nvme0n1']['scheduler'])
        live = json.loads((ROOT / 'summit/bridge79/io/evidence/probe-58-live.json').read_text())
        self.assertIn('"scheduler": "kyber"', json.dumps(live))
        self.assertIn('7.3.0-1-58-ARCH', json.dumps(live))

    def test_saved_results(self):
        self.assertEqual(m.main(), json.loads((HERE / 'model.json').read_text()))


class Anchors(unittest.TestCase):
    """The source facts the report depends on."""
    def text(self, name):
        return (KERNEL / name).read_text()

    def test_priority_is_ignored(self):
        for name in ('block/kyber-iosched.c', 'block/blk-wbt.c', 'mm/page-writeback.c', 'fs/fs-writeback.c',
                     'drivers/nvme/host/core.c', 'drivers/nvme/host/apple.c'):
            self.assertIsNone(re.search(r'ioprio|IOPRIO', self.text(name)), name)
        self.assertIn('currently supported by bfq and\nmq-deadline', self.text('Documentation/block/ioprio.rst'))

    def test_memory_group_counters(self):
        body = self.text('mm/memcontrol.c')
        self.assertIn('#define FLUSH_TIME (2UL*HZ)', body)
        self.assertRegex(body, r'void mem_cgroup_wb_stats\((?s:.){0,300}mem_cgroup_flush_stats_ratelimited')

    def test_btrfs(self):
        self.assertNotIn('FOP_DONTCACHE', self.text('fs/btrfs/file.c'))
        self.assertIn('SB_I_CGROUPWB', self.text('fs/btrfs/super.c'))
        self.assertIn('goto buffered', self.text('fs/btrfs/direct-io.c'))
        self.assertIn('WQ_MEM_RECLAIM | WQ_FREEZABLE | WQ_UNBOUND', self.text('fs/btrfs/disk-io.c'))

    def test_public_sources(self):
        unit = (HERE / 'sources/systemd-user@.service.in').read_text()
        self.assertIn('\nDelegate=pids memory cpu\n', unit)
        xnu = (HERE / 'sources/xnu-spec_vnops.c').read_text()
        for tier, window, period in ((1, 25, 5), (2, 100, 15), (3, 500, 25)):
            self.assertRegex(xnu, rf'LOWPRI_TIER{tier}_WINDOW_MSECS +{window}\n')
            self.assertRegex(xnu, rf'LOWPRI_TIER{tier}_IO_PERIOD_SSD_MSECS +{period}\n')


if __name__ == '__main__':
    unittest.main()
