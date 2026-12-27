#!/usr/bin/python3 -IB
"""Compare current sources, each proposal alone and the combined candidate. Mock tools and tiny files only.

test_compose.py          run the tests
test_compose.py table    also save what is left after each kind of stop to results.json"""
import compileall
import json
import os
from pathlib import Path
import select
import shutil
import signal
import struct
import subprocess as sp
import sys
import tempfile
import time
import unittest
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build

LIFETIME = 'summit/system/media/lifetime.patch'
LIFETIME_PIN = 'a5a772c7b6e609be843d5c330f44ee9b96f06e1bccd70ce5723db7ddf86deab5'
ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'}
MAKE = ['make', '{work}/Renders', '--fps', '24', '--start-tc', '01:00:00:00', '--variants', 'edit,proxy,review',
        '--vse', 'review', '--json', '-o', '{work}/Batch']
STUDIO = ['--json', '--engine', 'cpu']
JOBS = {
    'Studio, movie': ('studio', ['review', *STUDIO, '{work}/in.mp4', '{work}/out.mp4'], 'encode', ['encode']),
    'Studio, images': ('studio', ['review', *STUDIO, '--fps', '24', '{work}/Images', '{work}/out.mp4'], 'encode', ['encode']),
    'Shots, encoding': ('shots', MAKE, 'render', ['render', 'encode']),
    'Shots, Blender': ('shots', MAKE, 'blender', ['blender']),
}
LAB = None
TREES = {}


def tree(name, files):
    """Private copy of the media sources with some files replaced."""
    folder = LAB/name/'summit/media'
    root = build.ROOT/build.MEDIA
    for path in [*root.glob('*.py'), *(root/'shots').glob('*.py'), root/'shots/worker.cpp', root/'playback/guard.py']:
        copy = folder/path.relative_to(root)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(path.read_bytes())
    for rel, text in files.items():
        (folder/rel).write_text(text)
    TREES[name] = LAB/name
    return LAB/name


def setUpModule():
    global LAB
    LAB = Path(tempfile.mkdtemp(prefix='.lab-', dir=HERE))
    unittest.addModuleCleanup(shutil.rmtree, LAB)
    if shared := os.environ.get('TREES'):  # Built once by run_tests.sh and only read here.
        TREES.update((path.name, path) for path in Path(shared).iterdir())
    else:
        prepare()


def prepare():
    now = build.current()
    memory, new = build.compose(now)
    build.pinned(LIFETIME, LIFETIME_PIN)
    for name, files in (('current', now), ('memory only', memory), ('candidate', new),
                        ('shutdown only', build.apply(now, build.ROOT/LIFETIME))):
        tree(name, files)
    for version in build.RELEASES:
        files = build.release(version)
        tree(version, files)
        tree(version + ' patched', build.compose(files)[1])
    compileall.compile_dir(LAB, quiet=1)  # Otherwise every launch compiles the same sources again.


def png(path, seed, filler=0):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    body = zlib.compress(bytes([seed]) * 784) + bytes(filler)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 16, 16, 8, 2, 0, 0, 0)) +
                     chunk(b'sRGB', b'\0') + chunk(b'IDAT', body) + chunk(b'IEND', b''))


def fixtures(work, filler=0):
    head = dict(codec='h264', tag='avc1', pix='yuv420p', size=[1280, 720], rate='24', timecode=None)
    (work/'in.mp4').write_bytes(b''.join(
        ((json.dumps(head) + '\n').encode() if not i else b'%d' % i).ljust(4096) for i in range(24)))
    (work/'Images').mkdir()
    for i in range(1, 9):
        png(work/f'Images/frame.{i:03}.png', i, filler)
    renders = work/'Renders'
    renders.mkdir()
    # Mixed padding and suffix case, more than one digit count, a space, an accent and an emoji.
    for i, name in enumerate(('Scene A.0009.png', 'Scene A.0010.PNG', 'Scene A.0011.png', 'Café 🎬.8.png',
                              'Café 🎬.9.pNg', 'Café 🎬.10.png', 'b_01.png', 'b_02.png')):
        png(renders/name, 100 + i)


class Run:
    """One launcher in its own session, like a job in a terminal, with handles on every mock child."""
    def __init__(self, tree, job, how='fast', work=None, args=None, ignore_hup=False, filler=0, **options):
        app, default, slow, self.roles = JOBS[job]
        self.dir = Path(tempfile.mkdtemp(dir=LAB))
        self.work = work or self.dir/'work'
        status = self.dir/'status'
        status.mkdir()
        if not work:
            self.work.mkdir()
            fixtures(self.work, filler)
        cfg = dict(tree=str(TREES[tree]), app=app, how=how, slow=slow if how != 'fast' else '', status=str(status),
                   args=[a.replace('{work}', str(self.work)) for a in args or default], **options)
        self.log = open(self.dir/'log', 'w+b')
        self.codecs = {}
        self.child = sp.Popen([str(HERE/'mocks/launch.py'), json.dumps(cfg)], stdin=sp.DEVNULL, stdout=self.log,
                              stderr=self.log, env=ENV, cwd=self.dir, start_new_session=True,
                              preexec_fn=lambda: self.terminal(ignore_hup))
        try:
            if how in ('slow', 'stubborn', 'stuck'):
                self.attach(status)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def terminal(ignore_hup):
        # A shell script starts background jobs with SIGINT ignored. A job in a terminal has the default.
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGHUP, signal.SIG_IGN if ignore_hup else signal.SIG_DFL)

    def attach(self, status):
        end = time.monotonic() + 9
        while len(self.codecs) < len(self.roles):
            if time.monotonic() > end or self.child.poll() is not None:
                raise AssertionError('mock did not start: ' + self.text())
            for role in self.roles:
                if role not in self.codecs and (status/role).exists():
                    self.codecs[role] = os.pidfd_open(int((status/role).read_text()))
            time.sleep(.01)

    def text(self):
        self.log.seek(0)
        return self.log.read(200000).decode(errors='replace')

    def finish(self, seconds=11):
        self.status = self.child.wait(seconds)
        return self.status

    def interrupt(self, how):
        if how == 'killed':          # The kernel's out-of-memory choice, or kill -9.
            self.child.kill()
        elif how == 'terminal':      # Window closed. The shell and then the kernel hang up the whole job.
            os.killpg(self.child.pid, signal.SIGHUP)
            time.sleep(.03)
            try:
                os.killpg(self.child.pid, signal.SIGHUP)
            except ProcessLookupError:
                pass
        elif how in ('ctrl-c', 'hangup'):
            os.killpg(self.child.pid, signal.SIGINT if how == 'ctrl-c' else signal.SIGHUP)
        else:
            self.child.terminate()

    def survivors(self, seconds=.6):
        end, left = time.monotonic() + seconds, []
        for role, fd in self.codecs.items():
            ready = select.poll()
            ready.register(fd, select.POLLIN)
            if not ready.poll(max(0, end - time.monotonic()) * 1000):
                left.append(role)
        return left

    def leftovers(self):
        found = [p for p in self.work.rglob('*') if str(p.relative_to(self.work)).startswith('.eyelinux')]
        return len(found), sum(p.stat().st_size for p in found if p.is_file())

    def published(self):
        return (self.work/'out.mp4').exists() or (self.work/'Batch').exists()

    def close(self):
        for fd in self.codecs.values():
            try:
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.close(fd)
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait(5)
        self.log.close()


def outcome(tree, job, how, mode='slow', wait=.1, **options):
    run = Run(tree, job, mode, **options)
    try:
        time.sleep(wait)
        (run.dir/'status/closed').touch()
        started = time.monotonic()
        run.interrupt(how)
        run.finish()
        seconds = time.monotonic() - started
        first = run.leftovers()[1]
        alive = run.survivors()
        names, size = run.leftovers()
        return dict(running=len(alive), of=len(run.roles), files=names, bytes=size, growing=size > first,
                    published=run.published(), seconds=round(seconds, 2),
                    exit=run.status)
    finally:
        run.close()


class Case(unittest.TestCase):
    def start(self, *args, **options):
        run = Run(*args, **options)
        self.addCleanup(run.close)
        return run

    def clean(self, tree, job, how, residue=False, limit=5, **options):
        with self.subTest(tree=tree, job=job, how=how, **options):
            got = outcome(tree, job, how, **options)
            self.assertEqual((got['running'], got['growing'], got['published']), (0, False, False), got)
            if not residue:
                self.assertEqual((got['files'], got['bytes']), (0, 0), got)
            self.assertLess(got['seconds'], limit, got)
            if how != 'killed' and not options.get('window'):
                # A second hangup can also end Python while it exits, after cleanup is complete.
                self.assertIn(got['exit'], (130, -signal.SIGHUP) if how == 'terminal' else (130,), got)


class Killed(Case):
    def test_which_versions_leave_children(self):
        expected = {'current': (1, 1, 2, 1), 'memory only': (1, 1, 2, 1), 'shutdown only': (0, 0, 0, 1),
                    'candidate': (0, 0, 0, 0)}
        for name, counts in expected.items():
            for job, count in zip(JOBS, counts):
                with self.subTest(tree=name, job=job):
                    got = outcome(name, job, 'killed')
                    self.assertEqual(got['running'], count, got)
                    self.assertFalse(got['published'])

    def test_child_that_ignores_requests(self):
        for job in JOBS:
            self.clean('candidate', job, 'killed', residue=True, mode='stubborn')


class Cancelled(Case):
    def test_terminal_closed(self):
        for job in JOBS:
            self.clean('candidate', job, 'terminal')

    def test_single_signals(self):
        for job in JOBS:
            for how in ('terminated', 'ctrl-c', 'hangup'):
                self.clean('candidate', job, how)

    def test_second_signal_during_cleanup(self):
        # The Files guide turns Ctrl+C into SIGINT for the whole job and then SIGTERM for Shots.
        for job in ('Studio, movie', 'Shots, encoding'):
            self.assertTrue(outcome('memory only', job, 'ctrl-c', in_cleanup='SIGTERM')['files'], job)
            for how, second in (('ctrl-c', 'SIGTERM'), ('terminal', 'SIGHUP')):
                self.clean('candidate', job, how, in_cleanup=second)

    def test_stuck_children_end_before_the_callers_give_up(self):
        # More image data than a pipe holds, so Studio is blocked while writing to an encoder that never reads.
        # The desktop chooser kills a job after 7 s, the Blender extension after 6 s and the Files guide after 8 s.
        self.clean('candidate', 'Studio, images', 'terminated', mode='stuck', filler=200000, limit=7)
        self.clean('candidate', 'Shots, encoding', 'terminated', mode='stubborn', limit=6)

    def test_window_closed_and_no_longer_writable(self):
        # Progress and messages now fail. Shots starts showing progress after two seconds.
        for job, wait in (('Studio, movie', .3), ('Shots, encoding', 2.3)):
            args = [a for a in JOBS[job][1] if a != '--json']
            self.clean('candidate', job, 'terminal', wait=wait, args=args, window=True)

    def test_nohup_still_works(self):
        run = self.start('candidate', 'Studio, movie', 'slow', ignore_hup=True)
        os.killpg(run.child.pid, signal.SIGHUP)
        self.assertEqual(run.survivors(.3), ['encode'])
        self.assertIsNone(run.child.poll())


def content(folder):
    """Every published byte except what must differ between versions: timings and the build identity."""
    def plain(value):
        if isinstance(value, dict):
            return {k: plain(v) for k, v in value.items()
                    if k not in ('elapsed_s', 'conversion_s', 'total_s', 'fingerprint', 'cli')}
        return [plain(v) for v in value] if isinstance(value, list) else value
    files = {str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mode) for p in folder.rglob('*') if p.is_file()}
    text, mode = files.pop('shots.json')
    return files, mode, json.dumps(plain(json.loads(text)), indent=2)


class Exports(Case):
    def finish(self, *args, status=0, **options):
        run = self.start(*args, **options)
        self.assertEqual(run.finish(), status, run.text())
        self.assertEqual(run.leftovers(), (0, 0))
        return run

    def test_studio_exports_are_identical(self):
        jobs = {'copy': ['review', *STUDIO, '{work}/in.mp4', '{work}/out.mp4'],
                'review': ['review', *STUDIO, '--fps', '24', '{work}/Images', '{work}/out.mp4'],
                'edit': ['edit', *STUDIO, '--fps', '30000/1001', '{work}/Images', '{work}/out.mov']}
        for name, args in jobs.items():
            results = []
            for version in ('current', 'memory only', 'shutdown only', 'candidate'):
                run = self.finish(version, 'Studio, movie', args=args)
                out, = run.work.glob('out.*')
                report = json.loads(run.text())
                report = {k: v for k, v in report.items() if k not in ('conversion_s', 'total_s', 'output')}
                st = out.stat()
                results.append((out.read_bytes(), st.st_mode & 0o777, st.st_nlink, report))
            self.assertEqual(results[0][1:3], (0o600, 1))
            for other in results[1:]:
                self.assertEqual(other, results[0], name)

    def test_batches_are_identical_and_interchangeable(self):
        batches = {name: self.finish(name, 'Shots, encoding') for name in TREES}
        reference = content(batches['current'].work/'Batch')
        self.assertEqual(len(reference[0]), 3 * 3 + 2 * 3 + 1)  # Movies, timelines and playlists, Blender project.
        for name, run in batches.items():
            self.assertEqual(content(run.work/'Batch'), reference, name)
        for reader, writer in (('current', 'candidate'), ('candidate', 'current'), ('2.2', '2.2 patched'),
                               ('2.2 patched', '2.2')):
            verify = self.finish(reader, 'Shots, encoding', work=batches[writer].work,
                                 args=['verify', '--json', '{work}/Batch'])
            self.assertEqual(len(json.loads(verify.text())['shots']), 3)
        for name, prior, reused in (('candidate', 'candidate', 3), ('candidate', 'current', 0)):
            # A new build does not reuse older shots. It encodes them again and says so.
            args = [*MAKE[:-1], '{work}/Again', '--reuse', '{work}/Batch']
            run = self.finish(name, 'Shots, encoding', work=batches[prior].work, args=args)
            self.assertEqual(sum(s['reused'] for s in json.loads(run.text())['shots']), reused)
            self.assertEqual(content(run.work/'Again')[0], reference[0])
            shutil.rmtree(run.work/'Again')

    def test_altered_batch_is_refused(self):
        run = self.finish('candidate', 'Shots, encoding')
        for name in ('edit.otio', 'review.m3u', 'review/0001-b.mp4'):
            path = run.work/'Batch'/name
            good = path.read_bytes()
            path.write_bytes(good[:-2] + b'!\n')
            bad = self.finish('candidate', 'Shots, encoding', work=run.work, status=1,
                              args=['verify', '--json', '{work}/Batch'])
            self.assertIn('Modified', bad.text())
            path.write_bytes(good)

    def test_failures_publish_nothing(self):
        for job in ('Studio, movie', 'Studio, images', 'Shots, encoding'):
            for how, reason in (('short', 'frame count'), ('fail', 'mock encoder failure')):
                with self.subTest(job=job, how=how):
                    run = self.finish('candidate', job, how, status=1)
                    self.assertIn(reason, run.text())
                    self.assertFalse(run.published())

    def test_saved_movie_in_a_write_only_folder_is_not_reported_as_failed(self):
        for name, status in (('current', 0), ('shutdown only', 1), ('candidate', 0)):
            work = Path(tempfile.mkdtemp(dir=LAB))
            fixtures(work)
            (work/'drop').mkdir(mode=0o300)
            self.addCleanup((work/'drop').chmod, 0o700)
            run = self.start(name, 'Studio, movie', work=work,
                             args=['review', *STUDIO, '{work}/in.mp4', '{work}/drop/out.mp4'])
            self.assertEqual(run.finish(), status, run.text())
            self.assertEqual((work/'drop/out.mp4').read_bytes(), (work/'in.mp4').read_bytes())

    def test_never_replaces_a_name(self):
        for job, name in (('Studio, movie', 'out.mp4'), ('Shots, encoding', 'Batch')):
            run = self.start('candidate', job)
            (run.work/name).mkdir()  # Another program takes the name first, or while the job runs.
            (run.work/name/'mine').write_text('mine')
            self.assertEqual(run.finish(), 1, run.text())
            self.assertEqual([p.name for p in (run.work/name).iterdir()], ['mine'])
            self.assertEqual(run.leftovers(), (0, 0))

    def test_source_change_during_export_is_caught(self):
        run = self.start('candidate', 'Shots, Blender', 'slow')
        os.utime(run.work/'Renders/b_01.png', ns=(1, 1))  # Every movie is already finished and checked.
        (run.dir/'status/finish').touch()
        self.assertEqual(run.finish(), 1, run.text())
        self.assertIn('A source frame changed during export', run.text())
        self.assertFalse(run.published())
        self.assertEqual(run.leftovers(), (0, 0))


class Helpers(Case):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(TREES['candidate']/'summit/media'))
        import runtime
        cls.rt = runtime

    def sleeper(self, seconds=5, ignore=False):
        code = 'import signal,time;' + ('signal.signal(15,signal.SIG_IGN);' if ignore else '') + \
               f'print(flush=True);time.sleep({seconds})'
        child = sp.Popen(['/usr/bin/python3', '-ISc', code], stdout=sp.PIPE, env=ENV)
        child.stdout.readline()
        child.stdout.close()
        self.addCleanup(lambda: (child.kill(), child.wait(3)))
        return child

    def test_child_of_a_dead_launcher_never_runs(self):
        tie = self.rt.tied()
        real, os.getppid = os.getppid, lambda: 1
        try:
            child = sp.Popen(['/usr/bin/true'], preexec_fn=tie, env=ENV)
        finally:
            os.getppid = real
        self.assertEqual(child.wait(3), 127)

    def test_stuck_child_does_not_shield_the_next(self):
        class Stuck:
            def poll(self): return None
            def terminate(self): pass
            kill = terminate
            def wait(self, seconds): raise sp.TimeoutExpired('mock', seconds)
        first, second = self.sleeper(ignore=True), self.sleeper(ignore=True)
        self.rt.stop((None, first, second), .2)
        self.assertEqual([first.returncode, second.returncode], [-9, -9])
        stuck, child = Stuck(), self.sleeper()
        stuck.pid = self.sleeper().pid
        with self.assertRaisesRegex(self.rt.Error, 'has not exited'):
            self.rt.stop((stuck, child), .05)
        self.assertEqual(child.wait(2), -15)

    def test_wait_reacts_to_either_child_and_never_spins(self):
        quick, slow = self.sleeper(.15), self.sleeper()
        handles = len(os.listdir('/proc/self/fd'))
        started = time.monotonic()
        self.rt.wait_any((slow, quick), 3)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertIsNotNone(quick.poll())
        started = time.monotonic()
        self.rt.wait_any((slow, quick), .2)
        self.assertGreater(time.monotonic() - started, .15)
        self.assertEqual(len(os.listdir('/proc/self/fd')), handles)

    def test_repeat_works_again_if_cleanup_is_stuck(self):
        numbers = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
        kept, clock = {n: signal.getsignal(n) for n in numbers}, time.monotonic
        now = 100.
        try:
            time.monotonic = lambda: now
            self.rt.cancellable()
            with self.assertRaises(KeyboardInterrupt):
                signal.raise_signal(signal.SIGHUP)
            now += self.rt.CLEANUP_S
            for number in numbers:
                signal.raise_signal(number)
            now += .1
            with self.assertRaises(KeyboardInterrupt):
                signal.raise_signal(signal.SIGTERM)
        finally:
            time.monotonic = clock
            for number, handler in kept.items():
                signal.signal(number, handler)
        self.assertGreater(self.rt.CLEANUP_S, 5 + 3)  # Longest stop: Studio's grace, then the final wait.


class Mutants(Case):
    """Remove each safeguard. The scenario that needs it has to notice."""
    def mutate(self, name, rel, old, new):
        files = {path: (TREES['candidate']/'summit/media'/path).read_text() for path in build.PINS}
        self.assertEqual(files[rel].count(old), 1)
        tree(name, {**files, rel: files[rel].replace(old, new)})
        return name

    def test_kernel_link(self):
        name = self.mutate('no link', 'runtime.py', 'PR_SET_PDEATHSIG = 1', 'PR_SET_PDEATHSIG = 7')  # PR_GET_KEEPCAPS
        self.assertEqual(outcome(name, 'Shots, encoding', 'killed')['running'], 2)

    def test_blender_link(self):
        name = self.mutate('no blender link', 'shots/vse.py', ',preexec_fn=tied())', ')')
        self.assertEqual(outcome(name, 'Shots, Blender', 'killed')['running'], 1)

    def test_repeat_guard(self):
        name = self.mutate('no guard', 'runtime.py', 'if last is None or', 'if True or')
        self.assertTrue(outcome(name, 'Shots, encoding', 'ctrl-c', in_cleanup='SIGTERM')['files'])


class Suites(Case):
    HOOK = ('import sys,runpy\n'
            'def block(event,args):\n'
            '    if event in ("subprocess.Popen","os.system","os.exec","os.posix_spawn","os.fork","socket.connect"):\n'
            '        raise AssertionError("offline suite attempted external work")\n'
            'sys.addaudithook(block)\n'
            'path=sys.argv[1]\nsys.argv[:]=sys.argv[1:]\nrunpy.run_path(path,run_name="__main__")\n')

    def suite(self, count, *command):
        home = Path(tempfile.mkdtemp(dir=LAB))
        done = sp.run(['/usr/bin/python3', '-IB', '-c', self.HOOK, *map(str, command)], stdin=sp.DEVNULL,
                      stdout=sp.PIPE, stderr=sp.STDOUT, timeout=60, cwd=home,
                      env={**ENV, 'HOME': str(home), 'TMPDIR': str(home)})
        text = done.stdout.decode(errors='replace')
        self.assertEqual(done.returncode, 0, text[-3000:])
        self.assertIn(f'Ran {count} tests', text)
        self.assertNotIn('skipped', text)
        return text

    def test_original_offline_suites(self):
        for name in ('current', 'candidate'):
            for rel, count in (('test_offline.py', 13), ('shots/test_offline.py', 19)):
                with self.subTest(tree=name, suite=rel):
                    self.suite(count, TREES[name]/'summit/media'/rel)

    def test_reviewed_memory_suites(self):
        lab = tree('memory suites', {})
        for folder in ('apps', 'large-projects', 'movie-read'):
            target = lab/'summit/resilience'/folder
            target.mkdir(parents=True)
            for path in (build.ROOT/'summit/resilience'/folder).iterdir():
                if path.suffix in ('.py', '.patch'):
                    (target/path.name).write_bytes(path.read_bytes())
        (lab/'summit/media/blender').mkdir()
        shutil.copy(build.ROOT/'summit/media/blender/png_patch.py', lab/'summit/media/blender')
        shutil.copytree(TREES['candidate']/'summit/media', lab/'final')
        self.suite(17, HERE/'memory_suites.py', lab, 'listing')
        text = self.suite(19, HERE/'memory_suites.py', lab, 'sidecars')
        if os.environ.get('SHOW'):
            print(*[line for line in text.splitlines() if line.startswith('shots ')], sep='\n')


def rows(job):
    return [dict(job=job, stop=how, version=name, **outcome(name, job, how))
            for how in ('killed', 'terminal') for name in ('current', 'memory only', 'shutdown only', 'candidate')]


def table():
    """One process per job, all on the caller's one core. Nearly all of the time is waiting."""
    parts = [sp.Popen([sys.executable, '-IB', __file__, 'rows', job], stdout=sp.PIPE) for job in JOBS]
    rows = [row for part in parts for row in json.loads(part.communicate()[0])]
    record = dict(note='Mock tools. Counts, not performance. Byte counts depend on timing.', kernel=os.uname().release,
                  python=sys.version.split()[0], candidate=build.check(), rows=rows)
    (HERE/'results.json').write_text(json.dumps(record, indent=1) + '\n')
    for row in rows:
        print('{job:16} {stop:9} {version:14} running {running}/{of}  left {files} files {bytes:>7,} B  growing {growing}'
              .format(**row))


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] == ['table']:
        table()
    elif sys.argv[1:2] == ['prepare']:
        LAB = Path(sys.argv[2])
        prepare()
    elif sys.argv[1:2] == ['rows']:
        setUpModule()
        try:
            print(json.dumps(rows(sys.argv[2])))
        finally:
            shutil.rmtree(LAB)
    else:
        unittest.main()
