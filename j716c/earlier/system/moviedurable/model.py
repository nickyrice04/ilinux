"""Run the real Studio and Shots main(), from staging to the exit message, on made-up disks in memory.

A World keeps three copies of every name and file: what programs see, what the drive has received, and what
survives a power cut. The rules per filesystem come from the Linux 58 source, listed in the README. Planning,
FFmpeg, FFprobe, timelines and the receipt are stand-ins. Nothing here flushes, starts or writes anything real."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import make_dataclass
import errno
import io
import os
from pathlib import PurePosixPath
from types import SimpleNamespace

import compose as c

DEST = {'studio': '/v/out.mov', 'shots': '/v/batch'}
HIDDEN = {'studio': '/v/.eyelinux-studio-test', 'shots': '/v/.eyelinux-shots-test'}
FILES = {'studio': {'': b'movie'}, 'shots': {'/edit/0001-a.mov': b'movie', '/edit.otio': b'timeline', '/shots.json': b'receipt'}}
# links: hard links work. names: how a folder flush stores names. drive: a flush also empties the drive's cache.
FILESYSTEMS = {
    'btrfs, ext4 or XFS': dict(links=True, names='journal', drive=True),
    'FAT': dict(links=False, names='lazy', drive=True),
    'exFAT': dict(links=False, names='disk', drive=True),
    'HFS': dict(links=False, names='none', drive=False),
    'network or FUSE': dict(links=True, names='ignored', drive=True),
    'old FUSE': dict(links=False, names='ignored', drive=True, rename=False),
}


def fail(number, path=None):
    raise OSError(number, os.strerror(number), *([str(path)] if path else []))


class Node:
    def __init__(self, folder=False, data=b''):
        self.names, self.data = ({} if folder else None), data


class Slot:
    """A name in a folder. On FAT it has no contents until its file or folder is flushed."""
    def __init__(self, node, filled):
        self.node, self.filled = node, filled


class World:
    def __init__(self, filesystem='btrfs, ext4 or XFS', unreadable=False, plan=()):
        self.rules, self.unreadable, self.plan = {'rename': True, **FILESYSTEMS[filesystem]}, unreadable, dict(plan)
        self.root, self.fds, self.trace, self.flushes = Node(True), {}, [], 0
        self.sent, self.safe = {}, {}  # What the drive has received, and what survives a power cut.
        self.waiting, self.readonly, self.rival, self.live = [], False, None, False
        self.root.names['v'] = Slot(Node(True), True)
        self.store_all()
        self.empty_cache()

    # Names
    def find(self, path):
        node = self.root
        for part in PurePosixPath(path).parts[1:]:
            if node.names is None or part not in node.names:
                fail(errno.ENOENT, path)
            node = node.names[part].node
        return node

    def exists(self, path):
        try:
            return bool(self.find(path))
        except OSError:
            return False

    def edit(self, *changes):
        """Each change is (folder, name, slot or None). They reach the disk together."""
        for folder, name, slot in changes:
            if slot:
                folder.names[name] = slot
            else:
                del folder.names[name]
        self.waiting.append(changes)

    def add(self, path, node, filled=None):
        lazy = self.rules['names'] == 'lazy' and node.names is None
        path = PurePosixPath(path)
        self.edit((self.find(path.parent), path.name, Slot(node, not lazy if filled is None else filled)))
        return node

    def tree(self, path):
        node = self.find(path)
        if node.names is None:
            return {'': node.data}
        return {f'/{name}{below}': data for name in node.names for below, data in self.tree(f'{path}/{name}').items()}

    # Storage
    def send(self, change):
        for folder, name, slot in change:
            self.sent[folder, name] = slot and (slot.node, slot.filled)

    def send_own(self, node):
        """Fill in this file's own entry, wherever its name is now."""
        if node.names is None:
            self.sent[node] = node.data
        for folder in self.folders(self.root):
            for name, slot in folder.names.items():
                if slot.node is node:
                    slot.filled = True
                    if self.rules['names'] == 'lazy':
                        self.sent[folder, name] = (node, True)

    def folders(self, node):
        yield node
        for slot in list(node.names.values()):
            if slot.node.names is not None:
                yield from self.folders(slot.node)

    def store_all(self):
        for folder in self.folders(self.root):
            for slot in folder.names.values():
                slot.filled = True
                if slot.node.names is None:
                    self.sent[slot.node] = slot.node.data
        for change in self.waiting:
            self.send(change)
        self.waiting.clear()
        for folder in self.folders(self.root):
            for name, slot in folder.names.items():
                self.sent[folder, name] = slot.node, True

    def empty_cache(self):
        self.safe = dict(self.sent)

    def flush(self, node):
        names = self.rules['names']
        if node.names is not None and names == 'none':
            fail(errno.EINVAL)
        if self.readonly or node.names is not None and names == 'ignored':
            return  # Success without writing, as Linux can report.
        self.send_own(node)
        if names in ('disk', 'none'):
            for change in self.waiting:
                self.send(change)
            self.waiting.clear()
        elif node.names is not None:
            mine = [i for i, change in enumerate(self.waiting) if any(folder is node for folder, _, _ in change)]
            if names == 'journal':  # Changes are stored in order, up to the last one in this folder.
                mine = range(max(mine, default=-1) + 1)
            for i in mine:
                self.send(self.waiting[i])
            self.waiting = [change for i, change in enumerate(self.waiting) if i not in mine]
        if self.rules['drive']:
            self.empty_cache()

    def after_power_cut(self, path, stored=None):
        """The files at path, 'missing', 'corrupt', or 'shared' if another name uses the same space."""
        stored = self.safe if stored is None else stored
        seen = []

        def read(folder, prefix):
            for key, value in stored.items():
                if isinstance(key, tuple) and key[0] is folder and value:
                    node, filled = value
                    seen.append((f'{prefix}/{key[1]}', node, filled))
                    if node.names is not None and filled:
                        read(node, f'{prefix}/{key[1]}')
        read(self.root, '')
        here = [(node, filled) for name, node, filled in seen if name == path]
        if not here:
            return 'missing'
        if not here[0][1]:
            return 'corrupt'
        if self.rules['names'] == 'lazy' and sum(node is here[0][0] for _, node, _ in seen) > 1:
            return 'shared'
        if here[0][0].names is None:
            return {'': stored.get(here[0][0], b'')}
        return {name.removeprefix(path): stored.get(node, b'') for name, node, _ in seen
                if name.startswith(path + '/') and node.names is None}

    # Calls from the code under test
    def call(self, name, effect, writes=False):
        """Every call is a place where a fault can happen."""
        fault = self.plan.get(len(self.trace)) if self.live else None
        if self.live:
            self.trace.append(name)
        if fault == 'stop':
            raise KeyboardInterrupt
        if fault == 'read-only':
            self.readonly = True
        if fault == 'rival' and not self.exists(self.dest):
            self.rival = self.add(self.dest, Node(data=b'not ours'), True)
        if isinstance(fault, int):
            fail(fault)
        if writes and self.readonly:
            fail(errno.EROFS)
        result = effect()
        if fault == 'stop after':
            raise KeyboardInterrupt
        if fault == 'error after':
            fail(errno.EIO)
        return result

    def open(self, path, flags=0):
        def effect():
            node = self.find(path)
            if self.unreadable and str(path) == '/v':
                fail(errno.EACCES, path)
            fd = 10_000_000 + len(self.fds) + len(self.trace)  # Far outside any real descriptor.
            while fd in self.fds:
                fd += 1
            self.fds[fd] = node
            return fd
        return self.call('open folder' if flags & os.O_DIRECTORY else 'open file', effect)

    def fsync(self, fd):
        self.flushes += self.live
        node = self.fds[fd]
        self.call('flush file' if node.names is None else 'flush folder', lambda: self.flush(node))

    def syncfs(self, fd):
        assert fd in self.fds

        def effect():
            if not self.readonly and self.rules['names'] != 'ignored':
                self.store_all()
                if self.rules['names'] == 'journal':
                    self.empty_cache()
        self.flushes += self.live
        self.call('flush whole disk', effect)

    def link(self, old, new, follow_symlinks):
        def effect():
            if self.exists(new):
                fail(errno.EEXIST, new)
            if not self.rules['links']:
                fail(errno.EPERM, new)
            self.add(new, self.find(old), True)
        assert not follow_symlinks
        self.call('link', effect, True)

    def rename(self, old, new):
        def effect():
            if self.exists(new):
                fail(errno.EEXIST, new)
            if not self.rules['rename']:
                fail(errno.EINVAL, new)
            a, b, node = PurePosixPath(old), PurePosixPath(new), self.find(old)
            lazy = self.rules['names'] == 'lazy'
            changes = (self.find(b.parent), b.name, Slot(node, not lazy)), (self.find(a.parent), a.name, None)
            if lazy:  # FAT has no journal, so the two folders are stored separately.
                for change in changes:
                    self.edit(change)
            else:
                self.edit(*changes)
        self.call('rename', effect, True)

    def remove(self, path):
        path = PurePosixPath(path)
        self.edit((self.find(path.parent), path.name, None))


class Path(PurePosixPath):
    world = None

    def absolute(self): return self
    def resolve(self): return self
    def is_dir(self): return self.world.exists(self) and self.world.find(self).names is not None
    def lstat(self): return SimpleNamespace(st_dev=1, st_ino=id(self.world.find(self)))
    def mkdir(self, mode=0o777): self.world.add(self, Node(True), True)

    @contextmanager
    def open(self, mode):
        assert mode == 'rb'
        fd = self.world.open(self)
        try:
            yield SimpleNamespace(fileno=lambda: fd)
        finally:
            del self.world.fds[fd]


def system(w):
    """Only what the save step needs. Anything else fails instead of reaching the real system."""
    def walk(base, topdown):
        assert not topdown
        node = w.find(base)
        for name, slot in list(node.names.items()):
            if slot.node.names is not None:
                yield from walk(f'{base}/{name}', topdown)
        yield str(base), [], [name for name, slot in node.names.items() if slot.node.names is None]

    def status(node): return SimpleNamespace(st_dev=1, st_ino=id(node))
    return SimpleNamespace(
        O_RDONLY=os.O_RDONLY, O_DIRECTORY=os.O_DIRECTORY, O_CLOEXEC=os.O_CLOEXEC, ST_RDONLY=os.ST_RDONLY,
        fsencode=os.fsencode, strerror=os.strerror, umask=lambda mask: None, open=w.open, close=w.fds.pop,
        fsync=w.fsync, link=w.link, walk=walk, fstat=lambda fd: status(w.fds[fd]), lstat=lambda path: status(w.find(path)),
        fstatvfs=lambda fd: w.call('disk status', lambda: SimpleNamespace(f_flag=os.ST_RDONLY*w.readonly)),
        path=SimpleNamespace(lexists=w.exists, samestat=os.path.samestat))


def libc(w):
    """ctypes and libc. Failures set errno and return -1."""
    last = [0]

    def c_call(run, *args):
        try:
            run(*args)
            return 0
        except OSError as error:
            last[0] = error.errno
            return -1

    class Rename:
        def __call__(self, a, old, b, new, flags):
            assert (a, b, flags) == (-100, -100, 1)  # Never replace an existing name.
            return c_call(w.rename, os.fsdecode(old), os.fsdecode(new))
    lib = SimpleNamespace(renameat2=Rename(), syncfs=lambda fd: c_call(w.syncfs, fd))
    return SimpleNamespace(CDLL=lambda *_, **__: lib, get_errno=lambda: last[0], c_int=0, c_uint=0, c_char_p=0), lib


LOADED = {}


def run(files, app, filesystem='btrfs, ext4 or XFS', unreadable=False, plan=()):
    """One export. Returns the world, with the exit code and message as the user would see them."""
    key = tuple(files.values())
    m = LOADED.get(key) or LOADED.setdefault(key, c.h.load(files))
    w = World(filesystem, unreadable, plan)
    w.app, w.dest, P = app, DEST[app], type('P', (Path,), {'world': w})
    fake, (c_types, lib) = system(w), libc(w)
    for mod in (m.runtime, m.studio, m.ledger, m.shots):
        mod.os, mod.Path, mod.sp = fake, P, SimpleNamespace(SubprocessError=ValueError)
    for mod in (m.runtime, m.ledger):
        mod.ctypes = c_types
    m.runtime.LIBC = lib
    m.runtime.cancellable = m.runtime.verify_host = lambda: None
    m.runtime.check_storage = lambda folder: None

    @contextmanager
    def staging(dir, prefix, ignore_cleanup_errors=False):
        folder = f'{dir}/{prefix}test'
        P(folder).mkdir()
        try:
            yield folder
        finally:
            try:
                w.call('remove hidden folder', lambda: w.remove(folder), True)
            except OSError:
                if not ignore_cleanup_errors:
                    raise
    disk = SimpleNamespace(disk_usage=lambda _: SimpleNamespace(free=1 << 40))
    clock = SimpleNamespace(monotonic=lambda: 0)
    m.studio.tempfile = m.shots.tempfile = SimpleNamespace(TemporaryDirectory=staging)
    m.studio.shutil, m.studio.time, m.shots.time = disk, clock, clock
    out, err = io.StringIO(), io.StringIO()

    def begin(*_):
        w.live = True  # Everything from here on is the save step.
    if app == 'studio':
        details = make_dataclass('P', [(n, object, None) for n in ('frames', 'summary', 'notes', 'video_copy', 'audio_copy')])
        m.studio.resource = SimpleNamespace(RLIMIT_CORE=0, setrlimit=lambda *_: None)
        m.studio.arguments = lambda _: SimpleNamespace(mode='edit', output=P(w.dest), plan=False, json=False, threads=2)
        m.studio.inspect = lambda *_: (None, None, None, None)
        m.studio.plan = lambda *_: details(8, 'plan', [])
        m.studio.command = lambda p, m, video, wave, staged, *_: staged
        m.studio.convert = lambda staged, *_: w.add(staged, Node(data=b'movie'))
        m.studio.verify_result = lambda *_: begin()
        main = m.studio.main
    else:
        opt = SimpleNamespace(action='make', json=False, output=w.dest, reuse=None, make=['edit'], vse=None)
        m.shots.native.BUNDLED, m.shots.arguments, m.shots.plan = False, lambda _: opt, lambda _: (dict(shots=[]), [])
        m.shots.inputs.direct, m.shots.inputs.verify_shots = P, lambda _: None
        m.shots.encode.available = lambda _: None
        m.shots.present = lambda opt, data: print('Saved', opt.output)
        m.shots.timeline.write = lambda data, base: [w.add(str(base) + n, Node(data=d)) for n, d in FILES['shots'].items()]
        m.shots.ledger.receipt = begin
        if hasattr(m.ledger, 'Seal'):
            m.ledger.Seal.check = lambda *_: w.call('last look', lambda: None)
        main = m.shots.main
    with redirect_stdout(out), redirect_stderr(err):
        w.code = main([])
    w.said = out.getvalue() + err.getvalue()
    return w


def judge(w):
    """What was wrong for the user, if anything."""
    found, good, dest = [], FILES[w.app], w.dest
    ours = w.exists(dest) and w.find(dest) is not w.rival
    told = 'was written, but' in w.said
    if w.code == 0:
        now, sent = w.after_power_cut(dest), w.after_power_cut(dest, w.sent)
        w.store_all()  # Whatever Linux writes later must not change the answer.
        later = w.after_power_cut(dest, w.sent)
        if not ours or w.tree(dest) != good or 'Saved' not in w.said:
            found.append('said saved, but it is not there')
        elif now != good and sent == good:
            found.append("said saved, still in the drive's cache")
        elif now != good:
            found.append({'missing': 'said saved, lost by a power cut', 'corrupt': 'said saved, corrupt after a power cut',
                          'shared': 'said saved, two names share its space'}.get(now if isinstance(now, str) else '',
                                                                               'said saved, incomplete after a power cut'))
        elif later != good:
            found.append('said saved, damaged later')
    elif ours and not told:
        found.append('saved, but reported only as a failure')
    elif told and not ours:
        found.append('said written, but it is not there')
    if w.rival and w.find(dest) is not w.rival:
        found.append('replaced a file')
    if w.fds and not any(w.trace[at].startswith('open') and fault == 'stop after' for at, fault in w.plan.items()):
        found.append('left a file open')  # Python itself can lose a descriptor if a stop lands as open() returns.
    if 'last look' in w.trace and 'rename' in w.trace and w.trace[w.trace.index('rename') - 1] != 'last look':
        found.append('work between the last look and the rename')
    return found


FAULTS = {'any': ('stop', 'stop after', 'read-only', errno.EIO), 'flush': (errno.ENOSPC, errno.EROFS, errno.EINVAL, errno.EOPNOTSUPP),
          'open': (errno.EACCES, errno.EMFILE), 'name': ('rival', 'error after', errno.EROFS, errno.ENOSPC)}


def faults(trace, start=0):
    """Every single fault that fits each call."""
    for at, name in list(enumerate(trace))[start:]:
        kinds = FAULTS['any']
        kinds += FAULTS['flush'] if name.startswith('flush') else ()
        kinds += FAULTS['open'] if name.startswith('open') else ()
        kinds += FAULTS['name'] if name in ('link', 'rename') else ()
        for fault in kinds:
            yield at, name, fault


def survey(files, app, filesystem, unreadable):
    """Each case as (call, fault, problems). The first has no fault."""
    clean = run(files, app, filesystem, unreadable)
    yield None, None, judge(clean), clean
    for at, name, fault in faults(clean.trace):
        w = run(files, app, filesystem, unreadable, {at: fault})
        yield name, fault, judge(w), w
