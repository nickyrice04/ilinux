#!/usr/bin/python3 -IB
"""Does a saved movie survive a power cut, and does the message tell the truth? Made-up disks in memory.

test_moviedurable.py          run the tests
test_moviedurable.py table    print the counts for every version as JSON"""
from collections import Counter
import contextlib
import errno
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compose as c
import model as m


def guard(event, args):
    """Fail if anything tries to start a program, write a real file or open a device."""
    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.fork', 'os.forkpty', 'os.posix_spawn'):
        raise RuntimeError('a test tried to start a program')
    if event == 'open' and (isinstance(args[2], int) and args[2] & 0o3 or str(args[0]).startswith(('/proc', '/dev', '/sys'))):
        raise RuntimeError(f'a test tried to open {args[0]}')


def refuse(*_):
    raise RuntimeError('a test tried to flush a real disk')


sys.addaudithook(guard)
os.fsync = os.fdatasync = os.sync = refuse  # Python has no audit event for these.

TODAY, STACK = c.pristine('main'), c.stacked()
NEW = c.edited(STACK)
APPS, DISKS = ('studio', 'shots'), ('btrfs, ext4 or XFS', 'FAT', 'exFAT')
CLEANUP = 'remove hidden folder'


def whole_disk(files):
    """The simplest alternative: always flush the whole disk after publishing."""
    return c.h.once(files, c.RUNTIME, ('''        for folder in folders:
            parent = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
''', '''        fail = OSError(errno.EINVAL, '')
        raise fail
'''))


VERSIONS = {'today': TODAY, 'three patches': STACK, 'four patches': NEW, 'whole-disk flush': whole_disk(NEW)}


def count(files, disks=m.FILESYSTEMS):
    total, cases = Counter(), 0
    for app in APPS:
        for disk in disks:
            for unreadable in (False, True):
                for call, fault, problems, _ in m.survey(files, app, disk, unreadable):
                    cases += 1
                    late = call == CLEANUP and fault in ('stop', 'stop after')
                    total.update((app, 'stopped during the final cleanup, so reported as cancelled' if late else p) for p in problems)
    return cases, total


def table():
    out = {}
    for name, files in VERSIONS.items():
        for group, disks in (('local disks', DISKS), ('HFS, network and FUSE', [d for d in m.FILESYSTEMS if d not in DISKS])):
            cases, total = count(files, disks)
            out[f'{name}, {group}'] = dict(cases=cases, **{f'{app}: {p}': n for (app, p), n in sorted(total.items())})
    out['flushes per save'] = {f'{app}, {disk}': {name: m.run(files, app, disk).flushes for name, files in VERSIONS.items()}
                               for app in APPS for disk in DISKS}
    return out


class Today(unittest.TestCase):
    def test_the_gaps_are_real(self):
        lost, corrupt = 'said saved, lost by a power cut', 'said saved, corrupt after a power cut'
        silent = 'saved, but reported only as a failure'
        expected = {  # app, disk, unreadable folder: today, three patches
            ('studio', DISKS[0], False): ([lost], []), ('studio', DISKS[0], True): ([lost], [lost]),
            ('studio', 'FAT', False): ([lost], [corrupt]), ('studio', 'exFAT', False): ([lost], []),
            ('shots', DISKS[0], False): ([], []), ('shots', DISKS[0], True): ([silent], [silent]),
            ('shots', 'FAT', False): ([corrupt], [corrupt]), ('shots', 'exFAT', False): ([], []),
        }
        for (app, disk, unreadable), wanted in expected.items():
            with self.subTest(app=app, disk=disk, unreadable=unreadable):
                self.assertEqual(tuple(m.judge(m.run(files, app, disk, unreadable)) for files in (TODAY, STACK)), wanted)


class FourPatches(unittest.TestCase):
    def test_every_single_fault(self):
        for app in APPS:
            for disk in DISKS:
                for unreadable in (False, True):
                    for call, fault, problems, w in m.survey(NEW, app, disk, unreadable):
                        with self.subTest(app=app, disk=disk, unreadable=unreadable, call=call, fault=fault):
                            late = call == CLEANUP and fault in ('stop', 'stop after')  # Known, see the README.
                            self.assertEqual(problems, ['saved, but reported only as a failure'] if late else [])
                            if call is None:
                                self.assertEqual(w.code, 0)

    def test_two_faults_after_the_name_exists(self):
        cases = 0
        for app in APPS:
            for disk in DISKS:
                clean = m.run(NEW, app, disk).trace
                start = clean.index('link' if 'link' in clean else 'rename')
                for at, _, fault in m.faults(clean, start):
                    first = m.run(NEW, app, disk, plan={at: fault})
                    for later, name, second in m.faults(first.trace, at + 1):
                        if name != CLEANUP or not str(second).startswith('stop'):
                            cases += 1
                            problems = m.judge(m.run(NEW, app, disk, plan={at: fault, later: second}))
                            self.assertEqual(problems, [], (app, disk, at, fault, later, name, second))
        self.assertGreater(cases, 1000)

    def test_messages(self):
        for app, kind in (('studio', 'movie'), ('shots', 'batch')):
            clean = m.run(NEW, app)
            last = len(clean.trace) - 1 - clean.trace[::-1].index('flush folder')
            for fault, reason in ((errno.EIO, 'Input/output error'), ('stop', 'cancelled'), ('read-only', 'read-only')):
                w = m.run(NEW, app, plan={last: fault})
                self.assertEqual(w.code, 1)
                self.assertIn(f'The {kind} was written, but Linux could not confirm that it is stored', w.said)
                self.assertIn(reason, w.said)
                self.assertIn(f'Check {m.DEST[app]} before you unplug', w.said)

    def test_existing_names_are_kept(self):
        """The same checks as test_atomic and test_publication_never_overwrites, which flush real files."""
        for files in (STACK, NEW):
            for app in APPS:
                for disk in DISKS:
                    trace = m.run(files, app, disk).trace
                    for name in {'link', 'rename'} & set(trace):
                        w = m.run(files, app, disk, plan={trace.index(name): 'rival'})
                        self.assertEqual((w.code, m.judge(w), w.find(w.dest).data), (1, [], b'not ours'))
                        self.assertIn('File exists', w.said)
                        self.assertNotIn('was written', w.said)

    def test_the_last_look_stays_next_to_the_rename(self):
        for files in (STACK, NEW):
            trace = m.run(files, 'shots').trace
            self.assertEqual(trace[trace.index('rename') - 1], 'last look')
            before = trace[:trace.index('rename')]
            self.assertEqual(before.count('flush file') + before.count('flush folder'), 5)

    def test_limits(self):
        """Linux gives no way to notice these, so 'Saved' still claims too much."""
        self.assertEqual(m.judge(m.run(NEW, 'studio', 'HFS')), ["said saved, still in the drive's cache"])
        for app in APPS:
            self.assertEqual(m.judge(m.run(NEW, app, 'network or FUSE')), ['said saved, lost by a power cut'])
            w = m.run(NEW, app, 'old FUSE')  # No safe rename. Refused, and nothing is published.
            self.assertEqual((w.code, w.exists(w.dest)), (1, False))
        w = m.run(NEW, 'shots', 'HFS')  # Refused after all the encoding, as today.
        self.assertEqual((w.code, w.exists(w.dest)), (1, False))

    def test_every_safeguard_is_needed(self):
        once, R, L = c.h.once, c.RUNTIME, c.LEDGER
        mutants = {
            'no second movie flush': once(NEW, R, ('                os.fsync(fd)  # FAT leaves', '                pass  # FAT leaves')),
            'no second batch flush': once(NEW, L, ('            os.fsync(fd)  # FAT shows', '            pass  # FAT shows')),
            'old movie folder not flushed': once(NEW, R, ('folders.append(staged.parent)', 'pass')),
            'old batch folder not flushed': once(NEW, L, ('(dest.parent,base.parent)', '(dest.parent,)')),
            'no whole-disk fallback': once(NEW, R, ('        if LIBC.syncfs(fd):', '        if 0:')),
            'fallback leaves the drive cache': once(NEW, R, ('            raise OSError(number, os.strerror(number))\n        os.fsync(fd)\n',
                                                             '            raise OSError(number, os.strerror(number))\n')),
            'every flush error ignored': once(NEW, R, ('errno.EOPNOTSUPP, errno.ENOSYS):\n            raise\n        # The folder is',
                                                       'errno.EOPNOTSUPP, errno.ENOSYS):\n            return\n        # The folder is')),
            'read-only disk not noticed': once(NEW, R, ("    need(not os.fstatvfs(fd).f_flag & os.ST_RDONLY, 'the disk became read-only')\n", '')),
            'plain message, movie': once(NEW, R, ("        with publishing(fd, dest, 'movie'):", '        if 1:')),
            'plain message, batch': once(NEW, L, ("        with publishing(fd,dest,'batch'):", '        if 1:')),
            'claims a file that is not ours': once(NEW, R, ('        if not there:\n            raise\n', '')),
            'cleanup hides the message, movie': once(NEW, c.STUDIO, (',ignore_cleanup_errors=True', '')),
            'cleanup hides the message, batch': once(NEW, c.SHOTS, (',ignore_cleanup_errors=True', '')),
            'last look before the folder is opened': once(NEW, L, ('        if check:\n            check()  # After the slow writes to disk, right before the rename.\n', ''),
                                                          ('    fd=os.open(base,', '    if check:\n        check()\n    fd=os.open(base,')),
        }
        known = count(NEW, DISKS)[1]
        unnoticed = [name for name, files in mutants.items() if count(files, DISKS)[1] == known]
        self.assertEqual(unnoticed, [])


class Alternative(unittest.TestCase):
    def test_whole_disk_flush_is_as_safe_but_not_smaller(self):
        self.assertEqual(count(VERSIONS['whole-disk flush'], DISKS)[1], count(NEW, DISKS)[1])
        for app in APPS:
            self.assertIn('flush whole disk', m.run(VERSIONS['whole-disk flush'], app).trace)
            self.assertNotIn('flush whole disk', m.run(NEW, app).trace)


class Patches(unittest.TestCase):
    def test_saved_patches_are_fresh_and_fit(self):
        made = c.outputs()
        c.check(made)
        for name, text in made.items():
            self.assertEqual((c.HERE/name).read_text(), text)

    def test_kernel_lines(self):
        """The rules in model.py still match the kernel source they came from."""
        for row in (c.HERE/'anchors.txt').read_text().splitlines()[1:]:
            name, line, text, _ = row.split('|')
            with (c.h.SUMMIT/'sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964/fs'/name).open() as file:
                self.assertIn(text, next(x for i, x in enumerate(file, 1) if i == int(line)), row)

    def test_scope(self):
        self.assertEqual([rel for rel in sorted(NEW) if NEW[rel] != STACK[rel]], [c.RUNTIME, c.LEDGER, c.SHOTS, c.STUDIO])
        self.assertNotIn('sync_folder', ''.join(NEW.values()))

    def test_the_receipt_code_is_untouched(self):
        for name in ('def receipt', 'def verify', 'def read_batch', 'class Seal', 'class Reuse'):
            old, new = (files[c.LEDGER].split(name, 1)[1].split('\n\n\n', 1)[0] for files in (STACK, NEW))
            self.assertEqual(old, new)


def seal_suite():
    """The existing seal tests on the four patches. Its fakes gain only the calls the fourth patch adds."""
    s, versions, start = c.s, c.s.versions, c.s.SealLab.__init__

    def patched(tree='main'):
        return {name: c.edited(files) if name in ('sealed', 'stop on any touch') else files
                for name, files in versions(tree).items()}

    def init(lab, *args):
        start(lab, *args)
        lab.m.runtime.os, lab.m.runtime.LIBC = lab.m.ledger.os, SimpleNamespace(syncfs=refuse)
        lab.m.ledger.os.path.samestat = os.path.samestat
        plain = lab.staging
        lab.m.shots.tempfile = SimpleNamespace(TemporaryDirectory=lambda ignore_cleanup_errors=False, **k: plain(**k))
    s.versions, s.SealLab.__init__ = patched, init
    s.SealOS.ST_RDONLY, s.SealOS.fstatvfs = os.ST_RDONLY, lambda self, fd: SimpleNamespace(f_flag=0)
    s.SealOS.lstat = lambda self, path: self.disk.stat(path, follow=False)
    import test_seal
    # This one compares seal.patch with the code before it, so it cannot apply to a fourth patch.
    del test_seal.Patch.test_applies_and_reverses_on_every_tree
    return unittest.defaultTestLoader.loadTestsFromModule(test_seal)


def load_tests(loader, tests, pattern):
    tests.addTests(seal_suite())
    return tests


if __name__ == '__main__':
    if sys.argv[1:] == ['table']:
        print(json.dumps(table(), indent=1))
    else:
        unittest.main()
