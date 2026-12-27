#!/usr/bin/python3 -IB
"""Offline tests of the Filter qualification patch. Tiny made-up files in .work beside this one, a few seconds.

The patched programs run for real, but the disk type, free space, clock, sensors and every codec are stand-ins.
No program is started, no movie is made and nothing is flushed."""
import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import re
import resource
import shutil
import sys
from types import ModuleType, SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build
import expected

WORK = HERE/'.work'
SRC, RUNS = WORK/'parity/src', WORK/'parity/runs'
OLD, NEW = build.versions()
PAIR = build.exporters()
GIB = 1 << 30
BTRFS = b'35 1 0:30 /@home /home rw,noatime shared:2 - btrfs /dev/nvme0n1p3 rw,ssd'
LIMIT, MORE = 1 << 16, 3 << 16


def blocked(event, args):
    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.fork', 'os.kill', 'os.link', 'socket.connect'):
        raise AssertionError('the tests must stay offline: ' + event)
    if event == 'open' and str(args[0]).startswith(('/dev', '/proc', '/sys', '/run')):
        raise AssertionError('the tests must not read the system: ' + str(args[0]))


def no_flush(*_):
    raise AssertionError('the tests must not flush')


os.fsync = os.fdatasync = os.sync = no_flush
sys.addaudithook(blocked)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def load(name, text, **stubs):
    """Run a source text as a module of the private tree, with stand-ins for what it imports."""
    module = ModuleType(name)
    module.__file__ = str(SRC/(name + '.py'))
    before = {key: sys.modules.get(key) for key in stubs}
    path = sys.path[:]
    sys.modules.update(stubs)
    try:
        exec(compile(text, module.__file__, 'exec'), module.__dict__)
    finally:
        sys.path[:] = path
        for key, value in before.items():
            sys.modules.pop(key) if value is None else sys.modules.__setitem__(key, value)
    return module


def helper(text=None, table=(BTRFS,), free=100*GIB):
    """disk_room.py with small limits, a made-up mount table and made-up free space."""
    text = text or NEW[build.ROOM]
    for old, new in (('FILE=64<<20', f'FILE={LIMIT}'), ('MORE=192<<20', f'MORE={MORE}')):
        need(text.count(old) == 1, 'limits moved')
        text = text.replace(old, new)
    room = load('disk_room', text)
    room.mounts = lambda fd: ([b'pos:\t0', b'mnt_id:\t35'], [b'22 1 0:21 / /proc rw - proc proc rw', *table])
    room.space = free
    room.free = lambda fd: room.space
    return room


def attempt(room, body=lambda path, check: None):
    """Use the folder once. Returns the error, if any."""
    try:
        with room.folder() as (path, check):
            body(path, check)
    except (OSError, ValueError, KeyboardInterrupt) as error:
        return error


class Case(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(WORK, ignore_errors=True)
        SRC.mkdir(parents=True)
        RUNS.mkdir(mode=0o700)
        for name, text in {**NEW, **PAIR}.items():
            (WORK/name).write_text(text)
        self.limit = resource.getrlimit(resource.RLIMIT_FSIZE)
        self.addCleanup(shutil.rmtree, WORK, ignore_errors=True)

    def tearDown(self):
        self.assertEqual(resource.getrlimit(resource.RLIMIT_FSIZE), self.limit, 'file limit not restored')


# Each promise returns True if disk_room.py keeps it. The tests also run them against damaged copies.
def promise_normal(make):
    room, seen = make(), []

    def body(path, check):
        info = path.lstat()
        (path/'a').write_bytes(b'x'*100)
        room.inside(path)
        seen.append((info.st_mode & 0o777, info.st_uid, resource.getrlimit(resource.RLIMIT_FSIZE)[0]))
    return attempt(room, body) is None and seen == [(0o700, os.getuid(), LIMIT)] and not room.ROOM.exists()


def promise_storage(make):
    for row in (b'tmpfs tmpfs rw', b'ramfs ramfs rw', b'fuse.sshfs host:/ rw', b'nfs4 host:/x rw', b'overlay overlay rw',
                b'fuseblk /dev/nvme0n1p5 rw', b'vfat /dev/nvme0n1p1 rw', b'ext4 /dev/zram0 rw', b'btrfs /dev/loop0 rw', b'ext4 /dev/ram0 rw', b'btrfs tmpfs rw', b'btrfs', b''):
        room = make(table=(b'35 1 0:30 / /home rw - ' + row,))
        if attempt(room) is None or room.ROOM.exists():
            return False
    for table in ((), (BTRFS, BTRFS), (BTRFS.replace(b'35 ', b'350 ', 1),)):
        if attempt(make(table=table)) is None:
            return False
    return all(attempt(make(table=(BTRFS.replace(b'/dev/nvme0n1p3', b),))) is None for b in (b'/dev/mapper/root', b'/dev/dm-0'))


def promise_space(make):
    room, made = make(free=10*GIB + LIMIT + MORE - 1), []
    if attempt(room, lambda path, check: made.append(path)) is None or made or room.ROOM.exists():
        return False
    room = make()

    def filling(path, check):
        check()
        room.space = 10*GIB - 1
        check()
        made.append(path)
    return 'running out' in str(attempt(room, filling)) and not made and not room.ROOM.exists()


def promise_file_limit(make):
    room = make()

    def body(path, check):
        with (path/'big').open('wb', buffering=0) as f:
            while True:
                f.write(b'x'*5000)
                need(f.tell() <= 2*LIMIT, 'no limit')
    error = attempt(room, body)
    return isinstance(error, OSError) and error.errno == errno.EFBIG and not room.ROOM.exists()


def promise_total(make):
    room = make()

    def body(path, check):
        for i in range(6):
            (path/f'd{i}').mkdir()
            (path/f'd{i}/part').write_bytes(b'x'*(LIMIT - 1))
    return 'too much' in str(attempt(room, body)) and not room.ROOM.exists()


def promise_links(make):
    outside = WORK/'outside'
    outside.mkdir()
    (outside/'mine').write_bytes(b'mine'*2*LIMIT)
    try:
        room = make()

        def body(path, check):
            (path/'dir').symlink_to(outside)
            (path/'file').symlink_to(outside/'mine')
            check()
        if attempt(room, body) is not None or room.ROOM.exists():
            return False
        room.ROOM.symlink_to(outside)
        if attempt(room) is None or not room.ROOM.is_symlink():
            return False
        room.ROOM.unlink()
        RUNS.rename(WORK/'elsewhere')
        RUNS.symlink_to(WORK/'elsewhere')
        refused = attempt(make()) is not None
        RUNS.unlink()
        (WORK/'elsewhere').rename(RUNS)
        RUNS.chmod(0o755)
        refused = refused and attempt(make()) is not None
        RUNS.chmod(0o700)
        return refused and [p.name for p in outside.iterdir()] == ['mine'] and (outside/'mine').stat().st_size == 8*LIMIT
    finally:
        shutil.rmtree(outside)


def promise_interrupted(make):
    for error in (KeyboardInterrupt(), ValueError('codec failed')):
        room = make()

        def body(path, check):
            (path/'partial.mp4').write_bytes(b'half')
            raise error
        if attempt(room, body) is not error or room.ROOM.exists():
            return False
    return True


def promise_leftover(make):
    room = make()
    room.ROOM.mkdir(0o700)
    (room.ROOM/'partial.mp4').write_bytes(b'half')
    try:
        return str(room.ROOM) in str(attempt(room)) and (room.ROOM/'partial.mp4').read_bytes() == b'half'
    finally:
        shutil.rmtree(room.ROOM, ignore_errors=True)


def promise_cleanup_failure(make):
    room, first = make(), ValueError('codec failed')

    def broken(*_, **__):
        raise OSError(errno.EIO, 'cannot remove')

    def body(path, check):
        raise first
    room.shutil = SimpleNamespace(rmtree=broken)
    try:
        quiet = attempt(room)
        shutil.rmtree(room.ROOM, ignore_errors=True)
        loud = attempt(room, body)
        return isinstance(quiet, OSError) and isinstance(loud, OSError) and loud.__context__ is first and attempt(make()) is not None
    finally:
        shutil.rmtree(room.ROOM, ignore_errors=True)


def promise_inside(make):
    room, elsewhere = make(), WORK/'elsewhere'

    def refused(path):
        try:
            room.inside(path)
        except (OSError, ValueError):
            return True
    elsewhere.mkdir(0o700)
    room.ROOM.mkdir(0o700)
    unlimited = [resource.RLIM_INFINITY]*2
    held, room.resource = room.resource, SimpleNamespace(
        getrlimit=lambda _: unlimited, RLIMIT_FSIZE=resource.RLIMIT_FSIZE, RLIM_INFINITY=resource.RLIM_INFINITY)
    try:
        by_hand = refused(room.ROOM)
        room.resource = held
        (room.ROOM/'sub').mkdir(0o700)
        room.inside(room.ROOM/'sub')
        (room.ROOM/'link').symlink_to(elsewhere)
        return bool(by_hand and refused(elsewhere) and refused(room.ROOM/'link') and refused(room.ROOM/'sub/deeper'))
    finally:
        room.resource = held
        elsewhere.rmdir()
        shutil.rmtree(room.ROOM)


PROMISES = {name[8:]: value for name, value in globals().items() if name.startswith('promise_')}


def broken_promises(make):
    failed = []
    for name, promise in PROMISES.items():
        try:
            kept = promise(make)
        except (OSError, ValueError, AssertionError, TypeError, NameError):
            kept = False
        if not kept:
            failed.append(name)
        for left in (RUNS/'media-test', WORK/'elsewhere', WORK/'outside'):
            left.unlink() if left.is_symlink() else shutil.rmtree(left, ignore_errors=True)
        RUNS.unlink() if RUNS.is_symlink() else None
        RUNS.mkdir(mode=0o700, exist_ok=True)
        RUNS.chmod(0o700)
    return failed


# Remove one safeguard at a time. Each loss must break at least one promise.
DAMAGE = {
    'disk type': ("need(kind in (b'btrfs',b'ext4',b'xfs')and ", 'need('),
    'drive': (r"re.fullmatch(rb'/dev/(nvme\d+n\d+(p\d+)?|dm-\d+|mapper/[\w.-]+)',source)", 'True'),
    'one mount': ('need(len(ids)==len(rows)==1,', 'need(rows,'),
    'space before': ("        need(free(parent)>=SPARE+each+MORE,'Not enough free disk space for test movies')\n", ''),
    'space during': ("                need(free(room)>=SPARE,'The disk is running out of space')\n", ''),
    'file limit': ('(each if old[0]==resource.RLIM_INFINITY else min(each,old[0]),old[1])', 'old'),
    'limit restored': ('            resource.setrlimit(resource.RLIMIT_FSIZE,old)\n', ''),
    'total limit': ("                need(used(room)<=each+MORE,'The test wrote too much')\n", ''),
    'final check': ('            yield ROOM,check\n            check()\n', '            yield ROOM,check\n'),
    'links in the size': ('follow_symlinks=False).st_size', 'follow_symlinks=True).st_size'),
    'private parent': ('        private(parent,ROOM.parent)\n', ''),
    'leftover refused': ("        try:os.mkdir(ROOM.name,0o700,dir_fd=parent)\n", "        try:os.makedirs(ROOM,0o700,exist_ok=True)\n"),
    'removal': ('            shutil.rmtree(ROOM.name,dir_fd=parent)\n', ''),
    'removal reported': ('shutil.rmtree(ROOM.name,dir_fd=parent)', 'shutil.rmtree(ROOM.name,dir_fd=parent)if 0 else None'),
    'right place': ('need(ROOM in (path,path.parent)and ', 'need('),
    'limit required': ("and resource.getrlimit(resource.RLIMIT_FSIZE)[0]!=resource.RLIM_INFINITY", ''),
}


class Room(Case):
    def test_keeps_every_promise(self):
        self.assertEqual(broken_promises(helper), [])

    def test_reads_the_right_system_facts(self):
        room, opened = load('disk_room', NEW[build.ROOM]), []

        def fake_open(path, mode):
            opened.append((path, mode))
            return io.BytesIO(b'one\ntwo\n')
        room.open = fake_open
        self.assertEqual(room.mounts(7), ([b'one', b'two'], [b'one', b'two']))
        self.assertEqual(opened, [('/proc/self/fdinfo/7', 'rb'), ('/proc/self/mountinfo', 'rb')])
        room.os = SimpleNamespace(fstatvfs=lambda fd: SimpleNamespace(f_bavail=3, f_bfree=9, f_frsize=4096, f_bsize=1))
        self.assertEqual(room.free(7), 3*4096)

    def test_every_safeguard_matters(self):
        for name, (old, new) in DAMAGE.items():
            text = NEW[build.ROOM]
            self.assertEqual(text.count(old), 1, name)
            with self.subTest(name):
                try:
                    failed = broken_promises(lambda **options: helper(text.replace(old, new), **options))
                finally:
                    resource.setrlimit(resource.RLIMIT_FSIZE, self.limit)
                self.assertTrue(failed, 'nothing noticed the loss')


class Bench:
    """frame-jobs.py and filter-install.py from the patched tree, with a fake clock, sensors and test program."""
    def __init__(self, room, mode='good'):
        self.now, self.mode, self.places, self.names = 1000.0, mode, [], []
        self.fake = {'/lab/reply': '7815489bc7a71df7dfd6cbc7a6d3f3cb2960ffb01ddc02d9d3ff07fe869b2dc7'}
        self.room = room
        sha = lambda path: self.fake.get(str(path)) or digest(path)
        write = lambda path, data: Path(path).write_text(json.dumps(data))
        sensors = SimpleNamespace(take=lambda: dict(t=self.now, charge_A=0, C=40, temp=40, busy=0, rpm=[0, 0], targets=[0, 0]))
        tools = SimpleNamespace(settings=dict, settled=lambda _: True, line=lambda stream, **row: print(json.dumps(row), file=stream),
                                t=SimpleNamespace(lease=contextlib.nullcontext),
                                lab=SimpleNamespace(window=lambda *_: dict(W=1, J=1)))
        lab = SimpleNamespace(b=tools, need=need, read=lambda path: json.loads(Path(path).read_bytes()), write=write, sha=sha,
                              RUNS=RUNS, DOC=None, GAINS=None, ROOT=None)
        self.pin = re.search(r"    BASE:'([0-9a-f]{64})',", PAIR[build.FILTER])[1]
        self.fake['/installed/eyelinux-export'] = self.pin
        fx = SimpleNamespace(checked=lambda: None, PINS={Path('/installed/eyelinux-export'): self.pin}, HERE=SRC/'frame-file.py',
                             WORKER=Path('/lab/filter'), schedule=lambda *_: (12, 1))
        for name in ('flow.py', 'index.json', 'steady.py', 'cyber.py', 'watch.py'):
            self.fake['/lab/' + name] = hashlib.sha256(name.encode()).hexdigest()
        flow = SimpleNamespace(__file__='/lab/flow.py', INDEX=Path('/lab/index.json'), SIZE=1000, command=self.command,
                               frame=SimpleNamespace(verify=lambda: {'binary': 'b'}))
        stubs = {'labkit': lab, 'disk_room': room, 'frame-file': fx, 'frame-flow': flow,
                 'steady-run': SimpleNamespace(PING=Path('/lab/reply'), __file__='/lab/steady.py'),
                 'cyber': SimpleNamespace(control=lambda *_: None, __file__='/lab/cyber.py'),
                 'watch': SimpleNamespace(Sensors=lambda: sensors, peaks=lambda _: dict(die_max_C=40), __file__='/lab/watch.py')}
        self.jobs = load('frame-jobs', NEW[build.JOBS], **stubs)
        self.jobs.m = lambda: self.now
        self.jobs.time = SimpleNamespace(sleep=self.sleep)
        install = (build.ROOT/'parity/src/filter-install.py').read_text()
        self.install = load('filter-install', install, labkit=lab, local_files=SimpleNamespace(), **{'frame-jobs': self.jobs})

    def sleep(self, seconds):
        self.now += seconds

    def command(self, args, work, inp, out, err, seconds, sample):
        """Stands in for frame-fixture.py. Writes a few made-up bytes where the movies would go."""
        if 'check' not in args:
            return self.compare(args[5:], work, out, sample)
        clip = args[args.index('check') + 1]
        need(args[4].endswith('frame-fixture.py') and work.name == clip and not list(work.iterdir()), 'wrong start')
        self.room.inside(work)
        self.places.append(work)
        start = self.now
        for name in ('file.mp4', 'new.mp4', 'baseline.mp4'):
            (work/name).write_bytes(clip.encode()*50)
            self.sleep(.1)
            sample()
        if self.mode == 'fails' and clip == 'pcm':
            raise ValueError('filter failure, see log')
        if self.mode == 'fills' and clip == 'pcm':
            self.room.space = 5*GIB
            sample()
        out.write(f'encoded {clip} {digest(work/"new.mp4")}\n'.encode())
        return dict(a=start, e=self.now, cpu=.1)

    def compare(self, args, work, out, sample):
        self.room.inside(work)
        self.places.append(work)
        start = self.now
        if args[0] == 'make':
            (work/'frames.bin').write_bytes(b'r'*int(args[1])*1000 + b'r'*LIMIT)
            sample()
            (work/'frames.bin').unlink()
        (work/('clip.mp4' if args[0] == 'make' else 'new.mp4')).write_bytes(b'movie')
        self.sleep(1)
        out.write(hashlib.sha256(b'movie').hexdigest().encode())
        return dict(a=start, e=self.now, cpu=.1)

    def run(self, case):
        """The result folder and the error, if any."""
        before, error = set(RUNS.iterdir()), None
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                self.jobs.execute(case)
            except (OSError, ValueError) as caught:
                error = caught
        made, = set(RUNS.iterdir()) - before
        return made, error

    def accepted(self, case):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.install.confirm(case)
            return True
        except ValueError:
            return False


class Chain(Case):
    def test_passing_run_lets_filter_install(self):
        bench = Bench(helper())
        self.assertFalse(bench.accepted('tests'))
        for case, clips in (('verify', ['audio']), ('tests', ['silent', 'pcm', 'untagged', 'uhd'])):
            folder, error = bench.run(case)
            self.assertIsNone(error)
            self.assertEqual([p.name for p in bench.places], clips)
            self.assertTrue(all(p.parent == RUNS/'media-test' for p in bench.places))
            self.assertFalse((RUNS/'media-test').exists())
            self.assertTrue(bench.accepted(case))
            self.assertFalse([p for p in folder.iterdir() if p.suffix not in ('.json', '.jsonl', '.log')], 'a movie was kept')
            bench.places.clear()

    def test_speed_comparison_gets_room_for_its_frames(self):
        bench = Bench(helper())
        folder, error = bench.run('pilotwide')
        self.assertIsNone(error)
        self.assertEqual(bench.places, [RUNS/'media-test']*7)
        self.assertTrue((folder/'report.json').exists() and not (RUNS/'media-test').exists())

    def test_failure_or_full_disk_leaves_no_movie_and_no_receipt(self):
        for mode, words in (('fails', 'filter failure'), ('fills', 'running out')):
            bench = Bench(helper(), mode)
            folder, error = bench.run('tests')
            self.assertIn(words, str(error))
            self.assertEqual(len(bench.places), 2)
            self.assertFalse((RUNS/'media-test').exists() or (folder/'report.json').exists())
            self.assertFalse(bench.accepted('tests'))

    def test_refused_before_any_movie(self):
        for options in (dict(free=GIB), dict(table=(BTRFS.replace(b'btrfs', b'tmpfs'),))):
            bench = Bench(helper(**options))
            folder, error = bench.run('verify')
            self.assertIsInstance(error, ValueError)
            self.assertFalse(bench.places or (RUNS/'media-test').exists() or (folder/'report.json').exists())

    def test_any_changed_file_voids_the_receipt(self):
        bench = Bench(helper())
        self.assertIsNone(bench.run('verify')[1])
        for name in ('disk_room.py', 'share.py', 'frame-file.py', 'frame-fixture.py', 'frame-jobs.py'):
            path = SRC/name
            text = path.read_text()
            path.write_text(text + '\n')
            self.assertFalse(bench.accepted('verify'), name)
            path.write_text(text)
        bench.fake['/installed/eyelinux-export'] = '0'*64
        self.assertFalse(bench.accepted('verify'), 'another Export')
        bench.fake['/installed/eyelinux-export'] = bench.pin
        self.assertTrue(bench.accepted('verify'))

    def test_filter_pins_the_new_export(self):
        self.assertEqual(Bench(helper()).pin, build.digest(PAIR[build.SHARE]))

    def test_old_receipts_do_not_count(self):
        for name in expected.SAVED:
            plan = json.loads((expected.RUNS/name/'plan.json').read_bytes())
            self.assertFalse(any(path.endswith(('/disk_room.py', '/share.py')) for path in plan['commands']))

    def test_program_refuses_to_start_elsewhere(self):
        room, there = helper(), os.getcwd()
        text = NEW[build.FIXTURE]
        stubs = {'share': SimpleNamespace(), 'labkit': SimpleNamespace(sha=digest, need=need), 'disk_room': room,
                 'frame-file': SimpleNamespace(), 'frame-flow': SimpleNamespace()}
        argv, mask = sys.argv, os.umask(0o077)

        def start(folder):
            os.chdir(folder)
            try:
                load('frame-fixture', text.replace("__name__=='__main__'", 'True'), **stubs)
            except ValueError as error:
                return str(error)
        try:
            sys.argv = ['frame-fixture.py', 'nothing']
            self.assertIn('frame-jobs.py', start(WORK))
            with room.folder() as (path, _):
                self.assertEqual(start(path), 'action')
                os.chdir(there)
        finally:
            sys.argv = argv
            os.umask(mask)
            os.chdir(there)


class Desktop(Case):
    def smoke(self, mode='good'):
        room, made = helper(), []

        def movie(path, frames):
            made.append(path.parent)
            path.write_bytes(b'source')

        def launch(args):
            Path(args[2]).write_bytes(b'other' if mode == 'differs' else b'movie')
        fixture = SimpleNamespace(movie=movie, launch=launch, share=SimpleNamespace(metadata=lambda *_: (
            dict(nb_frames=24, codec_name='h264'), dict(codec_name='aac'))))
        module = load('export-install', NEW[build.DESKTOP], disk_room=room, labkit=SimpleNamespace(need=need, sha=digest),
                      local_files=SimpleNamespace(dest=lambda name: WORK/name), **{'frame-fixture': fixture})

        def run(command, args, fail=False):
            if fail:
                return dict(error='That name is taken')
            with args[2].open('wb') as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(b'x'*(2*LIMIT) if mode == 'huge' else b'movie')
            return dict(output=str(args[2]))
        module.run = run
        sys.modules['frame-fixture'] = fixture
        try:
            with contextlib.redirect_stdout(io.StringIO()) as text:
                module.smoke('app', True)
            return made, text.getvalue()
        finally:
            del sys.modules['frame-fixture']
            self.assertEqual(made, [RUNS/'media-test'])
            self.assertFalse(made[0].exists())

    def test_check_uses_the_folder_and_removes_it(self):
        self.assertEqual(self.smoke()[1].count('Exact'), 2)
        for mode, error in (('differs', ValueError), ('huge', OSError)):
            with self.assertRaises(error):
                self.smoke(mode)


class Patch(unittest.TestCase):
    def test_current_exact_and_reversible(self):
        self.assertEqual(build.outputs(OLD, NEW), build.outputs(*build.versions()))
        build.verify(OLD, NEW, build.outputs(OLD, NEW))

    def test_no_memory_folder_left_in_the_chain(self):
        others = ('filter-install.py', 'media-install.py', 'share-check.py')
        texts = {**NEW, **PAIR, **{name: (build.ROOT/'parity/src'/name).read_text() for name in others}}
        self.assertEqual([name for name, text in texts.items() if '/dev/shm' in text], [])

    def test_real_sizes_fit(self):
        room = load('disk_room', NEW[build.ROOM])
        sizes = [int(n) for name in expected.SAVED for log in (expected.RUNS/name).glob('*.log')
                 for n in re.findall(r'^encoded .* (\d+)$', log.read_text(), re.M)]
        self.assertGreater(room.FILE, 60*max(sizes))
        self.assertEqual((room.SPARE, room.FILE, room.MORE), (10*GIB, 64 << 20, 192 << 20))

    def test_saved_movies_are_reproducible(self):
        self.assertEqual(len(expected.known()), 12)

    def test_readme_matches(self):
        text = (HERE/'README.md').read_text()
        self.assertIn(digest(HERE/'qualification.patch'), text)
        self.assertIn(build.COMBINED, text)
        for link in re.findall(r'\]\(([^)#]+)\)', text):
            if not link.startswith('http'):
                self.assertTrue((HERE/link).exists(), link)


if __name__ == '__main__':
    unittest.main()
