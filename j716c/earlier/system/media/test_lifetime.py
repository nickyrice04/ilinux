#!/usr/bin/python3 -IB
"""Stop real export entry points at a bad moment and see what is left. Mock codecs only.

test_lifetime.py           run the tests
test_lifetime.py measure   also save the before and after table to measured.json
"""
import hashlib
import json
import os
from pathlib import Path
import resource
import select
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build

DRIVER = HERE/'mocks/driver.py'
FRAMES = 24
ROLES = {'studio': ['writer'], 'export': ['writer'], 'shots': ['reader', 'writer'],
         'filter': ['reader', 'relay', 'writer']}
ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'}
LAB = TREES = None


def payload():
    return b''.join(bytes([65 + i]) * 4096 for i in range(FRAMES))


def make_tree(name, files):
    """Private copy of the media sources with some files replaced."""
    base = LAB/name
    for path in [*(build.ROOT/'summit/media').glob('*.py'), *(build.ROOT/'summit/media/shots').glob('*.py'),
                 build.ROOT/'summit/media/playback/guard.py']:
        rel = path.relative_to(build.ROOT)
        (base/rel).parent.mkdir(parents=True, exist_ok=True)
        (base/rel).write_bytes(path.read_bytes())
    for rel, text in files.items():
        (base/rel).parent.mkdir(parents=True, exist_ok=True)
        (base/rel).write_text(text)
    return base


def setUpModule():
    global LAB, TREES
    LAB = Path(tempfile.mkdtemp(prefix='.lab-', dir=HERE))
    unittest.addModuleCleanup(shutil.rmtree, LAB)
    texts = build.patches()[1]
    TREES = {name: make_tree(name, files) for name, files in texts.items()}


class Run:
    """One launcher in its own session, like a job in a terminal, with handles on every mock child."""
    def __init__(self, tree, kind, mode='slow', wait=True, ignore_hup=False, **options):
        self.dir = Path(tempfile.mkdtemp(dir=LAB))
        self.work, status = self.dir/'work', self.dir/'status'
        self.work.mkdir()
        status.mkdir()
        (self.work/'in.mp4').write_bytes(payload())
        config = dict(tree=str(TREES.get(tree, tree)), kind=kind, mode=mode, work=str(self.work), status=str(status),
                      patched=tree not in ('before', 'pending'), **options)
        self.log = open(self.dir/'log', 'w+b')
        self.child = sp.Popen([str(DRIVER), json.dumps(config)], stdin=sp.DEVNULL, stdout=self.log, stderr=self.log,
                              env=ENV, start_new_session=True,
                              preexec_fn=(lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)) if ignore_hup else None)
        self.codecs = {}
        try:
            self.attach(kind, status, wait)
        except BaseException:
            self.close()
            raise

    def attach(self, kind, status, wait):
        if wait:
            end = time.monotonic() + 8
            while len(self.codecs) < len(ROLES[kind]):
                for role in ROLES[kind]:
                    if role not in self.codecs and (status/role).exists():
                        self.codecs[role] = os.pidfd_open(int((status/role).read_text()))
                if time.monotonic() > end or self.child.poll() is not None:
                    raise AssertionError('mock did not start: ' + self.text())
                time.sleep(.01)

    def text(self):
        self.log.seek(0)
        return self.log.read(4000).decode(errors='replace')

    def finish(self, seconds=9):
        self.status = self.child.wait(seconds)
        return self.status

    def survivors(self, seconds):
        """Codecs still running after the grace period. Sleeps on process handles, not a timer loop."""
        end, left = time.monotonic() + seconds, []
        for role, fd in self.codecs.items():
            ready = select.poll()
            ready.register(fd, select.POLLIN)
            if not ready.poll(max(0, end - time.monotonic()) * 1000):
                left.append(role)
        return left

    def leftovers(self):
        found = [p for p in self.work.rglob('*') if any(part.startswith('.eyelinux') for part in p.relative_to(self.work).parts)]
        return dict(names=len(found), bytes=sum(p.stat().st_size for p in found if p.is_file()))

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


def interrupt(run, how):
    if how == 'killed':       # The kernel's out-of-memory choice, or kill -9.
        run.child.send_signal(signal.SIGKILL)
    elif how == 'terminal':   # Window closed. The shell and then the kernel hang up the whole job.
        os.killpg(run.child.pid, signal.SIGHUP)
        time.sleep(.03)
        try:
            os.killpg(run.child.pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
    else:
        run.child.send_signal(signal.SIGTERM)
    run.finish()


def outcome(tree, kind, how, **options):
    run = Run(tree, kind, **options)
    try:
        time.sleep(.1)
        interrupt(run, how)
        first = run.leftovers()['bytes']
        alive = run.survivors(.6)
        after = run.leftovers()
        return dict(survivors=len(alive), left_names=after['names'], left_bytes=after['bytes'],
                    still_growing=after['bytes'] > first, published=(run.work/'out.mp4').exists())
    finally:
        run.close()


class Case(unittest.TestCase):
    def start(self, *args, **options):
        run = Run(*args, **options)
        self.addCleanup(run.close)
        return run


class Interrupted(Case):
    """Nothing keeps running and nothing incomplete is published, for each way a job can end."""
    def check(self, tree, kind, how, residue=False, **options):
        with self.subTest(tree=tree, kind=kind, how=how, **options):
            got = outcome(tree, kind, how, **options)
            self.assertEqual(got['survivors'], 0, got)
            self.assertFalse(got['published'])
            self.assertFalse(got['still_growing'])
            if not residue:
                self.assertEqual((got['left_names'], got['left_bytes']), (0, 0), got)

    def test_the_problem_is_real(self):
        for kind in ('studio', 'shots', 'export', 'filter'):
            got = outcome('before', kind, 'killed')
            self.assertEqual(got['survivors'], len(ROLES[kind]), (kind, got))
        self.assertGreater(outcome('before', 'studio', 'terminal')['left_bytes'], 0)
        self.assertEqual(outcome('before', 'export', 'terminated')['survivors'], 1)

    def test_launcher_killed(self):
        for kind in ('studio', 'shots', 'export', 'filter'):
            self.check('after', kind, 'killed', residue=True)
        self.check('after', 'studio', 'killed', flags=['--unnamed'])

    def test_terminal_closed_and_terminated(self):
        for how in ('terminal', 'terminated'):
            for kind in ('studio', 'shots', 'export'):
                self.check('after', kind, how)
            self.check('after', 'studio', how, flags=['--unnamed'])

    def test_on_top_of_pending_patch(self):
        for how in ('killed', 'terminal'):
            self.check('stacked', 'studio', how, flags=['--unnamed'])
            for kind in ('shots', 'export'):
                self.check('stacked', kind, how, residue=how == 'killed')

    def test_codec_that_ignores_requests(self):
        # The codec ignores SIGTERM and SIGHUP, so only SIGKILL from the kernel or the launcher ends it.
        for kind, options in (('shots', {}), ('studio', dict(flags=['--unnamed']))):
            self.check('after', kind, 'killed', residue=kind == 'shots', mode='stubborn', **options)
        self.check('after', 'shots', 'terminal', mode='stubborn')


    def test_second_hangup_during_cleanup(self):
        # Placed exactly while the staging folder is being removed. In practice this window is short.
        for kind in ('studio', 'shots'):
            self.check('after', kind, 'terminal', hup_in_cleanup=True)


class Completed(Case):
    def test_studio_output(self):
        for tree in ('before', 'after', 'stacked'):
            for flags in ([], ['--unnamed']) if tree != 'before' else ([],):
                for options in ({}, dict(no_link=True), dict(no_tmpfile=True)):
                    if options.get('no_link') and flags:
                        continue  # Anonymous files need links. The named route covers exFAT.
                    with self.subTest(tree=tree, flags=flags, **options):
                        run = self.start(tree, 'studio', 'fast', wait=False, flags=flags, **options)
                        self.assertEqual(run.finish(), 0, run.text())
                        out = run.work/'out.mp4'
                        self.assertEqual(out.read_bytes(), payload())
                        self.assertEqual((out.stat().st_mode & 0o777, out.stat().st_nlink), (0o600, 1))
                        self.assertEqual(run.leftovers()['names'], 0)
                        report = json.loads(run.text())
                        self.assertEqual(report.get('staging'), None if not flags else
                                         'named' if options.get('no_tmpfile') else 'unnamed')

    def test_bad_output_is_never_published(self):
        reasons = dict(short='frame count', torn='packet location', corrupt='changed during muxing',
                       fail='mock encoder failure')
        for flags in ([], ['--unnamed']):
            for mode, reason in reasons.items():
                with self.subTest(mode=mode, flags=flags):
                    run = self.start('after', 'studio', mode, wait=False, flags=flags)
                    self.assertEqual(run.finish(), 1)
                    self.assertIn(reason, run.text())
                    self.assertEqual([p.name for p in run.work.iterdir()], ['in.mp4'])

    def test_never_replaces_a_file(self):
        for flags in ([], ['--unnamed']):
            # Another program creates the name while the movie is being written.
            run = self.start('after', 'studio', 'paced', flags=flags)
            (run.work/'out.mp4').write_bytes(b'mine')
            self.assertEqual(run.finish(), 1)
            self.assertEqual((run.work/'out.mp4').read_bytes(), b'mine')
            self.assertEqual(run.leftovers()['names'], 0)

    def test_nohup_still_works(self):
        run = self.start('after', 'studio', 'slow', ignore_hup=True)
        os.killpg(run.child.pid, signal.SIGHUP)
        self.assertEqual(run.survivors(.3), ['writer'])
        self.assertIsNone(run.child.poll())

    def test_export_without_hard_links(self):
        for tree, status in (('before', 1), ('pending', 1), ('after', 0), ('stacked', 0)):
            run = self.start(tree, 'export', 'fast', wait=False, no_link=True)
            self.assertEqual(run.finish(), status, run.text())
            self.assertEqual((run.work/'out.mp4').exists(), not status)
            self.assertEqual(run.leftovers()['names'], 0)

    def test_shots_conversion(self):
        for tree in ('before', 'after', 'stacked'):
            run = self.start(tree, 'convert', 'fast', wait=False)
            self.assertEqual(run.finish(), 0, run.text())
            self.assertEqual(json.loads(run.text())['output_bytes'], FRAMES * 1024)
            self.assertEqual((run.work/'review/0001-A.mp4').stat().st_size, FRAMES * 1024 // 4096 * 4096)


class Helpers(Case):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(TREES['after']/'summit/media'))
        import runtime
        cls.rt = runtime

    def sleeper(self, seconds=5, ignore=False, **options):
        code = 'import signal,time;' + ('signal.signal(15,signal.SIG_IGN);' if ignore else '') + \
               f'print(flush=True);time.sleep({seconds})'
        child = sp.Popen(['/usr/bin/python3', '-ISc', code], stdout=sp.PIPE, env=ENV, **options)
        child.stdout.readline()
        child.stdout.close()
        self.addCleanup(lambda: (child.kill(), child.wait(3)))
        return child

    def test_launcher_already_dead(self):
        # A child that starts after its launcher died must not run at all.
        tie = self.rt.tied()
        real, os.getppid = os.getppid, lambda: 1
        try:
            child = sp.Popen(['/usr/bin/true'], preexec_fn=tie, env=ENV)
        finally:
            os.getppid = real
        self.assertEqual(child.wait(3), 127)

    def test_stuck_child_does_not_shield_the_next(self):
        first, second = self.sleeper(ignore=True), self.sleeper(ignore=True)
        started = time.monotonic()
        self.rt.stop((None, first, second), .2)
        self.assertEqual([first.returncode, second.returncode], [-9, -9])
        self.assertLess(time.monotonic() - started, 2)

    def test_unkillable_child_is_reported(self):
        class Stuck:
            def poll(self): return None
            def terminate(self): pass
            kill = terminate
            def wait(self, seconds): raise sp.TimeoutExpired('mock', seconds)
        child = self.sleeper()
        stuck = Stuck()
        stuck.pid = self.sleeper().pid
        with self.assertRaisesRegex(self.rt.Error, 'has not exited'):
            self.rt.stop((stuck, child), .05)
        self.assertEqual(child.wait(2), -15)

    def test_wait_reacts_to_either_child_and_never_spins(self):
        quick, slow = self.sleeper(.15), self.sleeper()
        started = time.monotonic()
        self.rt.wait_any((slow, quick), 3)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertIsNotNone(quick.poll())
        started = time.monotonic()
        self.rt.wait_any((slow, quick), .2)  # The finished child must not cause a busy loop.
        self.assertGreater(time.monotonic() - started, .15)
        before = len(os.listdir('/proc/self/fd'))
        self.rt.wait_any((slow,), .01)
        self.assertEqual(len(os.listdir('/proc/self/fd')), before)


class Mutants(Case):
    """Remove each safeguard in turn. The scenario that needs it has to notice."""
    def mutate(self, name, rel, old, new):
        files = build.patches()[1]['after']
        self.assertEqual(files[rel].count(old), 1)
        return make_tree('mutant-' + name, {**files, rel: files[rel].replace(old, new)})

    def test_parent_death_signal_is_needed(self):
        tree = self.mutate('signal', 'summit/media/runtime.py', 'PR_SET_PDEATHSIG = 1', 'PR_SET_PDEATHSIG = 7')  # PR_GET_KEEPCAPS, no effect
        self.assertEqual(outcome(tree, 'studio', 'killed')['survivors'], 1)

    def test_repeated_hangup_needs_the_one_shot_handler(self):
        tree = self.mutate('repeat', 'summit/media/runtime.py', '        if not fired:\n', '        if True:\n')
        got = outcome(tree, 'studio', 'terminal', hup_in_cleanup=True)
        self.assertTrue(got['left_names'], got)

    def test_unnamed_output_needs_overwrite(self):
        tree = self.mutate('flag', 'summit/media/studio.py', "'-y' if isinstance(stage,rt.Unnamed) else '-n'", "'-n'")
        run = self.start(tree, 'studio', 'fast', wait=False, flags=['--unnamed'])
        self.assertEqual(run.finish(), 1)


class Existing(Case):
    def test_original_offline_suites(self):
        """The project's own Studio and Shots tests, with process creation blocked."""
        hook = ('import sys,runpy\n'
                'def block(event,args):\n'
                '    if event in ("subprocess.Popen","os.system","os.exec","os.posix_spawn","os.fork","socket.connect"):\n'
                '        raise AssertionError("offline suite attempted external work")\n'
                'sys.addaudithook(block)\n'
                'path=sys.argv[1]\nsys.argv[:]=[path]\nrunpy.run_path(path,run_name="__main__")\n')
        for tree in ('before', 'after', 'stacked'):
            for rel, count in (('summit/media/test_offline.py', 13), ('summit/media/shots/test_offline.py', 19)):
                with self.subTest(tree=tree, suite=rel):
                    home = Path(tempfile.mkdtemp(dir=LAB))
                    done = sp.run(['/usr/bin/python3', '-IB', '-c', hook, str(TREES[tree]/rel)], stdin=sp.DEVNULL,
                                  stdout=sp.PIPE, stderr=sp.STDOUT, timeout=40, cwd=home,
                                  env={**ENV, 'HOME': str(home), 'TMPDIR': str(home)})
                    text = done.stdout.decode(errors='replace')
                    self.assertEqual(done.returncode, 0, text[-1500:])
                    self.assertIn(f'Ran {count} tests', text)
                    self.assertNotIn('skipped', text)


def wakeups(seconds=2):
    """Launcher sleeps during one idle mock conversion, at the half-second interval Shots uses."""
    sys.path.insert(0, str(TREES['after']/'summit/media'))
    import runtime as rt

    def old(child):
        try:
            child.wait(.5)
        except sp.TimeoutExpired:
            pass
    result = {}
    for name, wait in (('before', old), ('after', lambda child: rt.wait_any((child,), .5))):
        child = sp.Popen(['/usr/bin/sleep', str(seconds)], env=ENV)
        start = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw
        while child.poll() is None:
            wait(child)
        result[name] = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw - start
    return dict(seconds=seconds, voluntary_context_switches=result)


def measure():
    rows = []
    for kind in ('studio', 'shots', 'export', 'filter'):
        for how in ('killed', 'terminal', 'terminated'):
            if kind == 'filter' and how != 'killed':
                continue  # The driver runs its process chain only, without its signal setup.
            variants = [('before', {}), ('after', {})]
            if kind == 'studio':
                variants.append(('after', dict(flags=['--unnamed'])))
            for tree, options in variants:
                label = 'before' if tree == 'before' else 'tied, unnamed' if options else 'tied'
                rows.append(dict(tool=kind, event=how, version=label, codecs=len(ROLES[kind]),
                                 **outcome(tree, kind, how, **options)))
    record = dict(note='Mock codecs writing 4 KiB every 20 ms. Counts, not performance. Bytes depend on timing.',
                  kernel=os.uname().release, python=sys.version.split()[0],
                  patches={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.glob('*.patch'))},
                  rows=rows, idle_wait=wakeups())
    (HERE/'measured.json').write_text(json.dumps(record, indent=1) + '\n')
    for row in rows:
        print('{tool:7} {event:11} {version:14} survivors {survivors}/{codecs}  left {left_names} names '
              '{left_bytes:>7,} B'.format(**row))
    print(record['idle_wait'])


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] == ['measure']:
        setUpModule()
        try:
            measure()
        finally:
            shutil.rmtree(LAB)
    else:
        unittest.main()
