"""An in-memory Linux for the Export and Filter launchers. Runs their real source on fake system calls.

Every fake call can fail, meet a stop signal before or after it, or see another program or the disk
change. judge() then compares what the launcher claimed with what a power cut would leave.
Nothing here touches a real file, process or signal. The model is pessimistic: nothing reaches the
disk until a call that promises it. Its rules follow the build 58 kernel source, see README.md.
"""
import ast
import contextlib
import ctypes
import errno
import io
import json
import os
from pathlib import PurePosixPath
import signal
import stat
import subprocess
import sys
from types import FunctionType, SimpleNamespace
from unittest import mock

MOVIE, PART, SOURCE = b'complete movie', b'part', b'source'
FOLDER, INPUT, OUTPUT = '/videos', '/videos/in.mp4', '/videos/out.mp4'
LAUNCHER, STOPS = 100, (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
CONSTANTS = {k: getattr(os, k) for k in dir(os) if k.startswith(('O_', 'ST_'))}
FILESYSTEMS = {
    'btrfs': {},
    'exfat': dict(links=False, folder_flushes_disk=True, syncfs_empties_cache=False),
    'fat': dict(links=False, empty_after_rename=True, syncfs_empties_cache=False),
    'hfs': dict(links=False, folder_flush=False),
    'write-only': dict(readable=False),
    'write-only fat': dict(links=False, empty_after_rename=True, syncfs_empties_cache=False, readable=False),
    'bare': dict(links=False, rename=False),
    'tmpfs': dict(kind=b'tmpfs'),
}
TRAITS = dict(links=True, rename=True, folder_flush=True, readable=True, folder_flushes_disk=False,
              empty_after_rename=False, syncfs_empties_cache=True, kind=b'disk')
FAULTS = {
    'mkdtemp': ('ENOSPC', 'EROFS', 'EACCES'), 'spawn': ('ENOMEM',), 'flush file': ('ENOSPC', 'EDQUOT', 'EIO'),
    'link': ('ENOSPC', 'EROFS', 'EIO'), 'rename': ('ENOSPC', 'EROFS', 'EIO'), 'open': ('EMFILE', 'EACCES'),
    'flush folder': ('ENOSPC', 'EROFS', 'EIO', 'EINVAL'), 'syncfs': ('ENOSPC', 'EIO'), 'statvfs': ('EIO',),
    'close': ('EIO',), 'unlink': ('EIO', 'EROFS'), 'rmdir': ('EIO', 'EROFS'),
}


class Dead(BaseException):
    """The launcher no longer exists. No Python cleanup may have any effect after this."""


class ChildExit(BaseException):
    pass


class File:
    count = 10

    def __init__(self, data, stored=None):
        File.count += 1
        self.ino, self.data, self.stored, self.empty_name = File.count, data, stored, False


class Child:
    def __init__(self, role, out=None):
        self.role, self.out, self.tied, self.rc, self.asked = role, out, False, None, False


class World:
    def __init__(self, filesystem='btrfs', plan=(), exits=(), stubborn=(), stuck=(), ignored=(), storm=None, orphan=False):
        self.fs = SimpleNamespace(**{**TRAITS, **FILESYSTEMS[filesystem]})
        self.plan, self.exits, self.stubborn, self.stuck = dict(plan), dict(exits), stubborn, stuck
        self.storm, self.orphan = storm, orphan
        self.trace, self.children, self.problems, self.finalizers, self.fds = [], [], [], [], {}
        source = File(SOURCE, SOURCE)
        self.live = {FOLDER: 'folder', INPUT: source}
        self.disk = {FOLDER: ('folder', False), INPUT: (source, False)}
        self.cache, self.rival = None, None
        self.handlers = {n: signal.SIG_IGN if n in ignored else signal.SIG_DFL for n in STOPS}
        self.handlers[signal.SIGINT] = self.default_interrupt
        self.now, self.errno, self.forking, self.dead, self.read_only = 50., 0, None, None, False
        self.out, self.err = io.StringIO(), io.StringIO()

    # What a power cut would keep.
    def store_names(self, within=None):
        """Bring the stored names up to date, for one folder or for the whole disk."""
        mine = lambda p: within is None or str(PurePosixPath(p).parent) == within or p == within
        for path in [p for p in self.disk if mine(p) and p not in self.live]:
            del self.disk[path]
        for path, item in self.live.items():
            if mine(path):
                self.disk[path] = (item, item != 'folder' and item.empty_name)

    def empty_cache(self):
        if self.cache:
            self.disk, stored = self.cache
            for item, data in stored:
                item.stored = data
            self.cache = None

    def after_power_cut(self, path):
        item, empty = self.disk.get(path, (None, False))
        return None if item is None else b'' if empty else item.stored

    # One fake system call: event, effect or failure, event.
    @staticmethod
    def default_interrupt(*_):
        raise KeyboardInterrupt

    def die(self, reason):
        self.dead = reason
        self.said = self.out.getvalue(), self.err.getvalue()
        raise Dead

    def event(self, key):
        what = self.plan.get(key)
        if what is None and self.storm and self.fired(key):
            what = self.storm[1]
        if what is None:
            return
        if isinstance(what, tuple):
            self.now += what[0]
            what = what[1]
        if what == 'rival':
            if OUTPUT not in self.live:
                self.rival = File(b'someone else', b'someone else')
                self.live[OUTPUT], self.disk[OUTPUT] = self.rival, (self.rival, False)
        elif what == 'read-only':
            self.read_only = True
        elif what == signal.SIGKILL:
            self.die('SIGKILL')
        else:
            handler = self.handlers[what]
            if handler == signal.SIG_DFL:
                self.die('default action')
            if handler != signal.SIG_IGN:
                handler(what, None)

    def fired(self, key):
        return (key[0], key[1] == 'after') >= (self.storm[0][0], self.storm[0][1] == 'after')

    def call(self, name, effect=lambda: None, writes=False):
        if self.dead:
            raise Dead
        i = len(self.trace)
        self.trace.append(name)
        self.now += .001
        self.event((i, 'before'))
        fault, performed = self.plan.get((i, 'fault'), (None, False))
        if fault and not performed:
            self.fail(fault)
        if writes and self.read_only:
            self.fail('EROFS')
        result = effect()
        if fault:
            self.fail(fault)
        self.event((i, 'after'))
        return result

    @staticmethod
    def fail(name):
        number = getattr(errno, name)
        raise OSError(number, os.strerror(number))

    # Files.
    def open(self, path, flags):
        path = str(path)

        def effect():
            item = self.live.get(path)
            if item is None:
                self.fail('ENOENT')
            if path == FOLDER and not self.fs.readable and not flags & os.O_PATH:
                self.fail('EACCES')
            fd = 3 + len(self.fds)
            self.fds[fd] = (path, item)
            return fd
        return self.call('open ' + ('folder' if self.live.get(path) == 'folder' else 'file'), effect)

    def flush(self, fd):
        path, item = self.fds[fd]
        folder = item == 'folder'
        clean = not folder and item.stored == item.data and not item.empty_name

        def effect():
            if self.read_only:
                return  # A clean file reports success even here.
            if folder and not self.fs.folder_flush:
                self.fail('EINVAL')
            self.empty_cache()
            if not folder:
                item.stored, item.empty_name = item.data, False
                for name, (entry, _) in self.disk.items():
                    if entry is item:
                        self.disk[name] = (item, False)
            else:
                self.store_names(None if self.fs.folder_flushes_disk else path)
        return self.call('flush ' + ('folder' if folder else 'file'), effect, writes=not clean)

    def syncfs(self, fd):
        def effect():
            if self.read_only:
                return  # Linux skips a read-only disk and reports success.
            saved = dict(self.disk), [(f, f.stored) for f in self.live.values() if f != 'folder']
            for item in self.live.values():
                if item != 'folder':
                    item.stored, item.empty_name = item.data, False
            self.store_names()
            if not self.fs.syncfs_empties_cache:
                self.cache = dict(self.disk), [(f, f.stored) for f in self.live.values() if f != 'folder']
                self.disk = saved[0]
                for item, data in saved[1]:
                    item.stored = data
        self.call('syncfs', effect)

    def name(self, old, new, move):
        def effect():
            if not (self.fs.rename if move else self.fs.links):
                self.fail('EINVAL' if move else 'EPERM')
            if new in self.live:
                self.fail('EEXIST')
            item = self.live[old]
            if item.data != MOVIE or item.stored != MOVIE:
                self.problems.append('named the movie before its content was stored')
            self.live[new] = item
            if move:
                del self.live[old]
                item.empty_name = self.fs.empty_after_rename
        self.call('rename' if move else 'link', effect, writes=True)

    def status(self, item):
        if item is None:
            self.fail('ENOENT')
        if item == 'folder':
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_dev=1, st_ino=2)
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_dev=1, st_ino=item.ino, st_size=len(item.data),
                               st_mtime_ns=1, st_ctime_ns=1)

    def exit(self):
        """What the kernel and Python do when the launcher ends."""
        if not self.dead:
            for cleanup in self.finalizers[:]:
                with contextlib.suppress(OSError):
                    cleanup()
            self.said = self.out.getvalue(), self.err.getvalue()
        for child in self.children:
            if child.rc is None and child.tied:
                child.rc = -9
        self.survivors = [c.role for c in self.children if c.rc is None]


def modules(w):
    """Stand-ins for the modules that reach the operating system."""
    class Path(PurePosixPath):
        @classmethod
        def home(cls): return cls('/home/omarchy')
        def resolve(self): return self
        def absolute(self): return type(self)('/videos')/self
        def is_dir(self): return w.live.get(str(self)) == 'folder'
        def is_file(self): return isinstance(w.live.get(str(self)), File)

        @contextlib.contextmanager
        def open(self, mode):
            fd = w.open(self, os.O_RDONLY)
            yield SimpleNamespace(fileno=lambda: fd)

    def link(old, new, follow_symlinks=True):
        w.name(str(old), str(new), False)

    def lstat(path):
        return w.call('lstat', lambda: w.status(w.live.get(str(path))))

    def leave(code):
        raise ChildExit(code)

    fake_os = SimpleNamespace(
        **CONSTANTS, strerror=os.strerror, fsencode=os.fsencode,
        open=w.open, fsync=w.flush, link=link, lstat=lstat, umask=lambda n: None, _exit=leave,
        close=lambda fd: w.call('close', lambda: w.fds[fd]), fstat=lambda fd: w.status(w.fds[fd][1]),
        fstatvfs=lambda fd: w.call('statvfs', lambda: SimpleNamespace(f_flag=os.ST_RDONLY if w.read_only else 0)),
        getpid=lambda: LAUNCHER, getppid=lambda: 1 if w.orphan else LAUNCHER,
        path=SimpleNamespace(lexists=lambda p: str(p) in w.live, samestat=os.path.samestat))

    class LibC:
        class prctl:
            def __call__(self, option, value, *_):
                if (option, value) == (1, signal.SIGKILL):
                    w.forking.tied = True
                return 0
        prctl = prctl()

        @staticmethod
        def checked(call, *args):
            try:
                call(*args)
                return 0
            except OSError as e:
                w.errno = e.errno
                return -1

        def renameat2(self, a, old, b, new, flags):
            assert (a, b, flags) == (-100, -100, 1), 'must refuse to replace'
            return self.checked(w.name, old.decode(), new.decode(), True)

        def syncfs(self, fd):
            return self.checked(w.syncfs, fd)

    class TemporaryDirectory:
        def __init__(self, suffix=None, prefix=None, dir=None, ignore_cleanup_errors=False):
            self.name, self.ignore = f'{dir}/{prefix}x1', ignore_cleanup_errors
            w.call('mkdtemp', lambda: w.live.__setitem__(self.name, 'folder'), writes=True)
            self.remove = lambda: self.cleanup()
            w.finalizers.append(self.remove)

        def __enter__(self): return self.name
        def __exit__(self, *_): self.cleanup()

        def cleanup(self):
            if self.remove in w.finalizers:
                w.finalizers.remove(self.remove)

            def rmdir():
                if any(c.rc is None and str(c.out).startswith(self.name) for c in w.children):
                    w.fail('ENOTEMPTY')  # A live encoder can put its file back.
                del w.live[self.name]
            try:
                for path in [p for p in w.live if p.startswith(self.name + '/')]:
                    w.call('unlink', lambda: w.live.pop(path), writes=True)
                w.call('rmdir', rmdir, writes=True)
            except OSError:
                if not self.ignore:
                    raise

    process = processes(w)
    run = FunctionType(subprocess.run.__code__, {**vars(subprocess), 'Popen': process}, 'run', subprocess.run.__defaults__)
    run.__kwdefaults__ = subprocess.run.__kwdefaults__
    return dict(
        os=fake_os, pathlib=SimpleNamespace(Path=Path), tempfile=SimpleNamespace(
            TemporaryDirectory=TemporaryDirectory, TemporaryFile=io.BytesIO),
        subprocess=SimpleNamespace(**{**vars(subprocess), 'Popen': process, 'run': run}),
        time=SimpleNamespace(monotonic=lambda: w.now),
        ctypes=SimpleNamespace(CDLL=lambda *a, **k: LibC(), get_errno=lambda: w.errno, c_int=ctypes.c_int, c_ulong=ctypes.c_ulong),
        signal=SimpleNamespace(**{k: getattr(signal, k) for k in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGKILL', 'SIG_IGN', 'SIG_DFL')},
                               getsignal=w.handlers.get, signal=w.handlers.__setitem__))


def probe(w, args):
    """The replies the launchers expect from ffprobe, for a three-frame clip."""
    path = str(args[-1])
    item = w.live.get(path) or w.fds[int(path.rsplit('/', 1)[1])][1]
    good = item.data in (SOURCE, MOVIE)
    if '-show_packets' in args:
        if 'v:0' in args:
            return b''.join(b'pts=%d|duration=3000|flags=K__\n' % (i * 3000) for i in range(3 if good else 1))
        return (b'pts=0|dts=0|duration=1024|flags=K__|size=9|data_hash=SHA256:aa\n'
                b'extradata_hash=SHA256:bb|time_base=1/48000\n')
    colors = dict(color_space='bt709', color_transfer='bt709', color_primaries='bt709', color_range='tv')
    video = dict(codec_type='video', codec_name='h264', disposition=dict(attached_pic=0), width=1920, height=1080,
                 sample_aspect_ratio='1:1', pix_fmt='yuv420p', field_order='progressive', avg_frame_rate='30/1',
                 r_frame_rate='30/1', nb_frames='3' if good else '1', duration='0.1' if good else '0.03334', has_b_frames=0,
                 chroma_location='left', time_base='1/90000', **colors)
    audio = dict(codec_type='audio', codec_name='aac', channels=2, sample_rate='48000', duration='0.1')
    return json.dumps(dict(streams=[video, audio])).encode()


def processes(w):
    class Stream:
        def __init__(self, data): self.data = data
        def __iter__(self): return iter(w.call('read', lambda: self.data).splitlines(keepends=True))
        def close(self): pass

    class Popen:
        def __init__(self, args, stdin=None, stdout=None, stderr=None, pass_fds=(), env=None, preexec_fn=None):
            self.args, self.notes, last = args, stderr, str(args[-1])
            role = ('probe' if str(args[0]).endswith('ffprobe') else 'worker' if str(args[0]).endswith('/filter') else
                    'reader' if last == 'pipe:1' else 'encoder')
            self.child = Child(role, last if role == 'encoder' else None)
            self.data = probe(w, args) if role == 'probe' else b''
            self.stdout = Stream(self.data) if stdout == subprocess.PIPE else None

            def start():
                w.children.append(self.child)
                if preexec_fn:
                    w.forking = self.child
                    try:
                        preexec_fn()
                    except ChildExit as e:
                        self.child.rc = e.args[0]
                        return
                if role == 'encoder':
                    w.live[last] = File(PART)
            w.call('spawn ' + role, start)

        def __enter__(self): return self
        def poll(self): return self.child.rc
        returncode = property(poll)

        def __exit__(self, kind, value, trace):
            if kind is not KeyboardInterrupt:
                self.wait()

        def finish(self):
            child = self.child
            if child.rc is None:
                child.rc = w.exits.get(child.role, 0)
                if child.role == 'encoder' and not child.rc:
                    w.live[child.out].data = MOVIE
                if child.role == 'worker' and not child.rc:
                    self.notes.write(b'frames 3\n')

        def wait(self, timeout=None):
            child = self.child

            def effect():
                if child.rc is None and (child.asked or child.role in w.stuck):
                    assert timeout is not None, 'the launcher would wait forever'
                    w.now += timeout
                    raise subprocess.TimeoutExpired('fake', timeout)
                self.finish()
                return child.rc
            return w.call('wait ' + child.role, effect)

        def communicate(self, input=None, timeout=None):
            self.wait(timeout)
            return self.data, None

        def terminate(self):
            self.child.asked = True
            if self.child.rc is None and self.child.role not in (*w.stubborn, *w.stuck):
                self.child.rc = -15

        def kill(self):
            self.child.asked = True
            if self.child.rc is None and self.child.role not in w.stuck:
                self.child.rc = -9
    return Popen


CODE = {}


def compiled(text):
    """The definitions and the final __main__ block, so tests can replace the tool checks in between."""
    if text not in CODE:
        tree = ast.parse(text)
        assert isinstance(tree.body[-1], ast.If)
        main = ast.Module([tree.body.pop()], [])
        CODE[text] = compile(tree, 'definitions', 'exec'), compile(main, 'main', 'exec')
    return CODE[text]


def load(w, text, fakes, name):
    real = __import__

    def importer(module, *args):
        return fakes[module] if module in fakes else real(module, *args)

    def opened(path, mode):
        kind = w.fs.kind
        return io.BytesIO(b'mnt_id:\t7\n' if 'fdinfo' in path else b'7 1 0:1 / /videos rw - ' + kind + b' none rw\n')
    builtins = {**vars(__import__('builtins')), '__import__': importer, 'open': opened}
    space = {'__name__': name, '__file__': '/home/omarchy/.local/bin/' + name, '__builtins__': builtins}
    exec(compiled(text)[0], space)
    return space


def run(sources, tool, filesystem='btrfs', taken=False, **options):
    """Run one launcher from its first line to its exit. sources is (share.py text, frame-file.py text)."""
    w = World(filesystem, **options)
    if taken:
        w.rival = File(b'mine', b'mine')
        w.live[OUTPUT], w.disk[OUTPUT] = w.rival, (w.rival, False)
    fakes = modules(w)
    share = load(w, sources[0], fakes, 'share')
    share['tools'] = lambda apr: ['/usr/bin/ffmpeg']
    space = share
    if tool == 'filter':
        space = load(w, sources[1], fakes, 'filter')
        space['checked'] = lambda: (SimpleNamespace(**share), ['/usr/bin/ffmpeg'])
    space['__name__'] = '__main__'
    w.code = 0
    with (mock.patch.object(sys, 'argv', ['tool', INPUT, OUTPUT]), contextlib.redirect_stdout(w.out),
          contextlib.redirect_stderr(w.err)):
        try:
            exec(compiled(sources[tool == 'filter'])[1], space)
        except SystemExit as e:
            w.code = e.code
            if isinstance(e.code, str):
                w.code = 1
                print(e.code, file=sys.stderr)
        except Dead:
            w.code = None
    w.exit()
    return w


def judge(w):
    """Every way the outcome breaks a promise. An empty list is a pass."""
    bad, (out, err) = list(dict.fromkeys(w.problems)), w.said
    item = w.live.get(OUTPUT)
    ours = item is not None and item is not w.rival
    if w.rival and (item is not w.rival or w.disk[OUTPUT][0] is not w.rival or w.rival.data == MOVIE):
        bad.append('replaced an existing file')
    if ours and item.data != MOVIE:
        bad.append('published an incomplete movie')
    if w.survivors:
        bad.append('left a codec running')
    saved = 'Saved' in out
    if saved and w.after_power_cut(OUTPUT) != MOVIE:
        bad.append('said saved, but a power cut would lose the movie')
    if saved != (w.code == 0):
        bad.append('the exit status and the message disagree')
    if ours and not saved and not w.dead and 'The movie was written, but' not in err:
        bad.append('stopped without saying that the movie is there')
    if not ours and ('The movie was written' in err or saved):
        bad.append('claimed a movie that is not there')
    left = [p for p, item in w.live.items() if item == 'folder' and p != FOLDER]
    if left and w.dead != 'SIGKILL' and left[0] not in err:
        bad.append('left a hidden folder without saying so')
    return bad


def situations(trace):
    """One change at a time, at every fake system call of a normal run."""
    for i, name in enumerate(trace):
        for when in ('before', 'after'):
            for number in STOPS:
                yield 'stop once', dict(plan={(i, when): number})
                yield 'stop repeatedly', dict(storm=((i, when), number))
            yield 'killed', dict(plan={(i, when): signal.SIGKILL})
            yield 'stop after a 20 s stall', dict(plan={(i, when): (20, signal.SIGINT)})
        yield 'name taken during the job', dict(plan={(i, 'before'): 'rival'})
        yield 'disk turns read-only', dict(plan={(i, 'before'): 'read-only'})
        for kind, faults in FAULTS.items():
            if name.startswith(kind):
                for fault in faults:
                    yield 'a call fails', dict(plan={(i, 'fault'): (fault, False)})
        if name in ('link', 'rename'):
            yield 'a call fails', dict(plan={(i, 'fault'): ('EIO', True)})  # Performed, but the reply was lost.


def survey(sources, tool, filesystem, only=None):
    """Count the cases per situation, and those that break each promise."""
    normal = run(sources, tool, filesystem)
    rows = [('nothing goes wrong', {}, judge(normal))]
    for label, options in situations(normal.trace):
        if only is None or label in only:
            rows.append((label, options, judge(run(sources, tool, filesystem, **options))))
    return normal, rows
