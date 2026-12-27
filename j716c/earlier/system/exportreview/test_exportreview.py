#!/usr/bin/python3 -IB
"""Offline tests of the combined Export and Filter patch. In memory only, about 15 s on one core."""
import ctypes
import errno
import inspect
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare
import compose
import guest_case
import guest_drive
import oracle
from oracle import MOVIE, OUTPUT, judge, run

SOURCES = compare.sources()
NEW, OLD, REVIEWED = (SOURCES[k] for k in ('combined', 'current', 'reviewed'))
TOOLS = ('export', 'filter')


def step(tool, disk, name, last=False, sources=NEW):
    """Position of a fake call in an undisturbed run."""
    trace = run(sources, tool, disk).trace
    return len(trace) - 1 - trace[::-1].index(name) if last else trace.index(name)


def blocked(event, args):
    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.fork', 'os.kill', 'socket.connect',
                 'os.link', 'os.rename', 'os.mkdir', 'os.remove', 'tempfile.mkdtemp', 'signal.pthread_kill'):
        raise AssertionError('the tests must stay in memory: ' + event)


sys.addaudithook(blocked)


class Patch(unittest.TestCase):
    def test_current_exact_and_reversible(self):
        texts = compose.versions()
        compose.verify(texts, compose.outputs(texts))

    def test_refuses_other_source_text(self):
        hunks = compose.sections((HERE/'combined.patch').read_text())
        text = compose.versions()['current'][compose.SHARE]
        for changed in (text.replace('import os,sys', 'import sys,os'), text.replace('def main', '\ndef main'), OLD[1]):
            with self.assertRaises(ValueError):
                compose.apply(changed, hunks[compose.SHARE])

    def test_real_library_offers_what_the_fakes_accept(self):
        library = ctypes.CDLL(None)
        for name in ('prctl', 'renameat2', 'syncfs'):
            self.assertTrue(hasattr(library, name))
        inspect.signature(tempfile.TemporaryDirectory).bind(dir='d', prefix='p', ignore_cleanup_errors=True)
        self.assertTrue(all(hasattr(os, name) for name in ('fstatvfs', 'ST_RDONLY', 'O_NOFOLLOW', 'O_PATH')))


class Finished(unittest.TestCase):
    def test_every_disk(self):
        for tool in TOOLS:
            for disk in compare.DISKS:
                with self.subTest(tool=tool, disk=disk):
                    w = run(NEW, tool, disk)
                    self.assertEqual((w.code, judge(w), w.said[1]), (0, [], ''))
                    self.assertEqual(w.after_power_cut(OUTPUT), MOVIE)
                    self.assertFalse([p for p in w.live if '.eyelinux' in p])

    def test_storage_order(self):
        flushes = lambda disk: [c for c in run(NEW, 'export', disk).trace if c.split()[0] in ('flush', 'link', 'rename', 'syncfs')]
        self.assertEqual(flushes('btrfs'), ['flush file', 'link', 'flush folder'])
        self.assertEqual(flushes('fat'), ['flush file', 'link', 'rename', 'flush file', 'flush folder', 'flush folder'])
        self.assertEqual(flushes('hfs'), ['flush file', 'link', 'rename', 'flush file', 'flush folder', 'syncfs', 'flush file'])
        self.assertEqual(flushes('write-only'), ['flush file', 'link', 'syncfs', 'flush file'])

    def test_disk_without_links_or_safe_rename(self):
        for tool in TOOLS:
            w = run(NEW, tool, 'bare')
            self.assertEqual((w.code, judge(w), OUTPUT in w.live), (1, [], False))
            self.assertIn('Invalid argument', w.said[1])

    def test_memory_folder_is_refused_before_encoding(self):
        for tool in TOOLS:
            w = run(NEW, tool, 'tmpfs')
            self.assertEqual((w.code, judge(w), 'spawn encoder' in w.trace), (1, [], False))


class Failed(unittest.TestCase):
    def test_existing_file_is_kept(self):
        for tool in TOOLS:
            for disk in ('btrfs', 'fat'):
                early = run(NEW, tool, disk, taken=True)
                naming = 'link' if disk == 'btrfs' else 'rename'
                late = run(NEW, tool, disk, plan={(step(tool, disk, naming), 'before'): 'rival'})
                for w in (early, late):
                    self.assertEqual((w.code, judge(w), w.live[OUTPUT]), (1, [], w.rival))
                self.assertIn('File exists', late.said[1])

    def test_no_space(self):
        for tool in TOOLS:
            for disk, name in (('btrfs', 'flush file'), ('btrfs', 'link'), ('exfat', 'rename')):
                w = run(NEW, tool, disk, plan={(step(tool, disk, name), 'fault'): ('ENOSPC', False)})
                self.assertEqual((w.code, judge(w), OUTPUT in w.live), (1, [], False))
                self.assertIn('No space left', w.said[1])
            w = run(NEW, tool, exits=dict(encoder=1))
            self.assertEqual((w.code, judge(w), OUTPUT in w.live), (1, [], False))

    def test_name_not_confirmed(self):
        for tool, start in zip(TOOLS, ('Export stopped. ', 'Filter stopped. ')):
            for code in ('ENOSPC', 'EIO', 'EROFS'):
                w = run(NEW, tool, plan={(step(tool, 'btrfs', 'flush folder'), 'fault'): (code, False)})
                self.assertEqual((w.code, judge(w), w.live[OUTPUT].data), (1, [], MOVIE))
                last = w.said[1].strip().splitlines()[-1]  # The desktop window shows this line, up to 300 characters.
                self.assertTrue(last.startswith(start + 'The movie was written, but Linux could not confirm'), last)
                self.assertIn(OUTPUT, last)
                self.assertLess(len(last), 300)

    def test_lost_reply_is_not_called_a_failure(self):
        for disk, name in (('btrfs', 'link'), ('exfat', 'rename')):
            w = run(NEW, 'export', disk, plan={(step('export', disk, name), 'fault'): ('EIO', True)})
            self.assertEqual((w.code, judge(w)), (1, []))
            self.assertIn('The movie was written', w.said[1])

    def test_read_only_disk(self):
        w = run(NEW, 'export', plan={(0, 'before'): 'read-only'})
        self.assertEqual((w.code, judge(w), 'spawn encoder' in w.trace), (1, [], False))
        # syncfs reports success on a disk that an error has just made read-only.
        w = run(NEW, 'export', 'write-only', plan={(step('export', 'write-only', 'syncfs'), 'before'): 'read-only'})
        self.assertEqual((w.code, judge(w), w.after_power_cut(OUTPUT)), (1, [], None))
        self.assertIn('could not confirm', w.said[1])


class Interrupted(unittest.TestCase):
    def test_nothing_left_running_at_any_point(self):
        """One change at every fake call, on every disk. The only gap left is while the hidden folder is being made."""
        for tool in TOOLS:
            for disk in compare.DISKS:
                normal, rows = oracle.survey(NEW, tool, disk)
                gap = normal.trace.index('mkdtemp'), 'after'
                for label, options, problems in rows:
                    at = options['storm'][0] if 'storm' in options else next(iter(options.get('plan', {})), None)
                    if at == gap and label.startswith('stop'):
                        self.assertEqual(problems, ['left a hidden folder without saying so'])
                    else:
                        self.assertEqual(problems, [], (tool, disk, label, options))

    def test_stop_after_naming_still_reports_saved(self):
        for tool in TOOLS:
            w = run(NEW, tool, storm=((step(tool, 'btrfs', 'link'), 'after'), signal.SIGINT))
            self.assertEqual((w.code, judge(w)), (0, []))

    def test_stop_while_cleaning_up_after_a_failure(self):
        noisy = compose.edit(NEW[0], ('        quiet()\n        try:tmp.cleanup()', '        try:tmp.cleanup()')), NEW[1]
        for sources, left in ((NEW, False), (noisy, True)):
            i = run(sources, 'export', exits=dict(encoder=1)).trace.index('unlink')
            w = run(sources, 'export', exits=dict(encoder=1), plan={(i, 'before'): signal.SIGINT})
            self.assertEqual((judge(w), any('.eyelinux' in p for p in w.live)), ([], left))

    def test_nohup(self):
        for tool in TOOLS:
            w = run(NEW, tool, ignored=(signal.SIGHUP,), storm=((0, 'before'), signal.SIGHUP))
            self.assertEqual((w.code, judge(w)), (0, []))

    def test_second_stop_works_once_cleanup_is_stuck(self):
        i = step('export', 'btrfs', 'spawn encoder')
        w = run(NEW, 'export', plan={(i, 'after'): signal.SIGINT, (i + 1, 'before'): (20, signal.SIGINT)})
        self.assertEqual((w.code, judge(w)), (130, []))

    def test_codecs_that_do_not_react(self):
        encoding = {sources: step('filter', 'btrfs', 'spawn encoder', sources=sources) + 1 for sources in (NEW, REVIEWED)}

        def stop(sources, **options):
            w = run(sources, 'filter', plan={(encoding[sources], 'before'): signal.SIGINT}, **options)
            return w, w.now, {c.role: c.rc for c in w.children if c.role != 'probe'}
        stubborn = dict(stubborn=('reader', 'worker', 'encoder'))
        w, new_time, ends = stop(NEW, **stubborn)
        self.assertEqual((w.code, judge(w), set(ends.values())), (130, [], {-9}))
        self.assertAlmostEqual(stop(REVIEWED, **stubborn)[1] - new_time, 6, places=1)  # 9 s of grace before, 3 s now.
        # A reader stuck in the kernel must not protect the others.
        for sources, others in ((REVIEWED, None), (NEW, -9)):
            ended = []
            real = oracle.World.exit
            try:
                oracle.World.exit = lambda w: (ended.extend(c.rc for c in w.children if c.role in ('worker', 'encoder')), real(w))[1]
                stop(sources, stuck=('reader',), stubborn=('worker', 'encoder'))
            finally:
                oracle.World.exit = real
            self.assertEqual(ended, [others, others])

    def test_child_of_a_dead_launcher_never_starts(self):
        w = run(NEW, 'export', orphan=True)
        self.assertEqual({c.rc for c in w.children}, {127})
        self.assertEqual((w.code, OUTPUT in w.live), (1, False))


class Guest(unittest.TestCase):
    """The guest program was never run here. These check its logic and its fit with the existing harness."""
    def life(self, **changes):
        """A stand-in for test_lifetime that behaves as the candidate should, except for the given changes."""
        behave = dict(kept=b'mine', survivors=0, tmp='uses RAM', write_only=0, read_only=1) | changes

        class File:
            def __init__(self, job): self.job = job
            def write_bytes(self, data): self.job.data = data
            def read_bytes(self): return self.job.data
            def exists(self): return self.job.data is not None
            def stat(self): return SimpleNamespace(st_mode=0o100600, st_nlink=1)

        class Job:
            def __init__(self, tree, kind, mode='slow', wait=True, ignore_hup=False, **options):
                self.data, self.rights, self.memory, self.work = None, 0o700, fake.LAB == Path('/tmp'), self

            def __truediv__(self, name): return File(self)
            def chmod(self, mode): self.rights = mode
            def leftovers(self): return dict(names=0)
            def close(self): pass
            def text(self): return self.said

            def finish(self):
                if self.data:
                    self.data, self.said = behave['kept'], 'File exists'
                    return 1
                if self.memory or self.rights == 0o500:
                    self.said = behave['tmp'] if self.memory else 'Could not remove the temporary folder'
                    return behave['read_only']
                self.data, self.said = b'movie', 'Saved 24 frames'
                return behave['write_only'] if self.rights == 0o300 else 0
        fake = SimpleNamespace(LAB=Path('/work'), Run=Job, payload=lambda: b'movie', outcome=lambda *a, **k: dict(
            survivors=behave['survivors'], published=False, still_growing=False, left_names=0))
        return fake

    def test_logic(self):
        def require(value, message):
            if not value:
                raise RuntimeError(message)
        self.assertEqual(len(guest_case.paths(self.life(), require)), 9)
        self.assertEqual(len(guest_case.rights(self.life(), require)), 2)
        for case, change in (('paths', dict(kept=b'movie')), ('paths', dict(survivors=1)), ('paths', dict(tmp='Saved')),
                             ('rights', dict(write_only=1)), ('rights', dict(read_only=0))):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                getattr(guest_case, case)(self.life(**change), require)

    def test_fits_the_harness(self):
        sys.path.insert(0, str(compose.ROOT/'summit/system/media'))
        import test_lifetime as life
        inspect.signature(life.Run).bind(guest_case.TREE, 'export', 'fast', wait=False, no_link=True)
        inspect.signature(life.outcome).bind(guest_case.TREE, 'filter', 'killed', mode='stubborn')
        source = inspect.getsource(life.outcome) + inspect.getsource(life.Run)
        for name in ('survivors', 'published', 'still_growing', 'left_names', 'def finish', 'def text', 'def leftovers', 'self.work'):
            self.assertIn(name, source)
        for name in guest_drive.HARNESS:
            path = compose.ROOT/name
            self.assertTrue(path.is_file() and path.resolve() == path and ('mocks' not in name or os.access(path, os.X_OK)))


class Sources(unittest.TestCase):
    def test_cited_lines(self):
        linux = compose.ROOT/'summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964'
        for row in (HERE/'anchors.txt').read_text().splitlines()[1:]:
            name, number, text, _ = row.split('|')
            base = HERE if name.startswith('sources/') else linux
            with self.subTest(name=name, line=number):
                self.assertIn(text, (base/name).read_text().splitlines()[int(number) - 1])


class Oracle(unittest.TestCase):
    """The checks must notice the earlier behaviour, and the loss of each safeguard."""
    def test_earlier_versions(self):
        lost, silent = 'said saved, but a power cut would lose the movie', 'stopped without saying that the movie is there'
        for tool in TOOLS:
            self.assertIn(lost, judge(run(OLD, tool)))
            self.assertEqual(run(OLD, tool, 'exfat').code, 1)
            for disk in ('fat', 'hfs'):
                self.assertEqual(judge(run(REVIEWED, tool, disk)), [lost])
            self.assertEqual(judge(run(REVIEWED, tool, 'write-only')), [silent])
        killed = {(step('filter', 'btrfs', 'spawn probe', sources=REVIEWED) + 3, 'before'): signal.SIGKILL}
        w = run(REVIEWED, 'filter', plan=killed)
        self.assertEqual((w.trace[-1], w.survivors), ('spawn probe', []))

    def test_each_safeguard_is_needed(self):
        cuts = {
            'parent link': ('LIBC.prctl(1,signal.SIGKILL,0,0,0) or ', ''),
            'first flush': ("    try:\n        os.fsync(fd)\n        quiet()\n", "    try:\n        quiet()\n"),
            'flush after rename': ('            os.fsync(fd) # On FAT the new name leads to an empty file until this.\n', ''),
            'flush after syncfs': ('        os.fsync(fd)\n        # Linux skips', '        # Linux skips'),
            'read-only check': ('.f_flag&os.ST_RDONLY', '.f_flag&0'),
            'honest failure': ('if not named(fd,dest):raise', 'raise'),
            'quiet naming': ("        quiet(float('inf')) # The movie has its name. Finish and report it.\n", ''),
            'cleanup errors': ('ignore_cleanup_errors=True', 'ignore_cleanup_errors=False'),
            'cleanup notice': ('if os.path.lexists(tmp.name):print', 'if False:print'),
            'folder list': ('folders=[dest.parent,staged.parent]', 'folders=[staged.parent]'),
        }
        for name, change in cuts.items():
            with self.subTest(removed=name):
                mutant = compose.edit(NEW[0], change), NEW[1]
                gap = ['left a hidden folder without saying so']
                found = any(problems for disk in ('fat', 'write-only fat', 'write-only', 'btrfs')
                            for normal, rows in [oracle.survey(mutant, 'export', disk)]
                            for label, options, problems in rows
                            if problems and not (problems == gap and (normal.trace.index('mkdtemp'), 'after') in
                                                 (*options.get('plan', {}), *options.get('storm', ())[:1])))
                self.assertTrue(found, 'the oracle did not notice')


if __name__ == '__main__':
    unittest.main()
