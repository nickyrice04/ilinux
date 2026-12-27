"""Shots' real reuse code on fake files in memory. Nothing is installed, started or written.
probe.py uses the same steps on small real files.

versions() applies the patches to pinned sources in memory. Disk stands in for the few file calls the
reuse path makes and counts every read. Only FFprobe and the encoders are replaced, by small readers of a
made-up movie format. The scan, Blender and the final fsync and rename are not run here."""
from collections import Counter
import errno
from fractions import Fraction
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from types import ModuleType, SimpleNamespace

HERE = Path(__file__).resolve().parent
SUMMIT = HERE.parents[1]
MEDIA = 'summit/media/'
COMBINED = SUMMIT/'system/mediacompose/candidate.patch'
COMBINED_PIN = '7cddea54764d00ad74719a04d10cb83ebf09f084bc2541a87c877bafb7f656cd'
PATCH = HERE/'reuse.patch'
PINS = {  # In import order.
    'runtime.py': 'dbff4f8100dd3dd49e3f787bf6a7209d1724006c49d8a3d4acb541cd76592497',
    'frames.py': 'f26b3819a86c9f9ae6d9dbe6268b8bdf5f854cabd848cc45a562618cf66d9737',
    'movie.py': '866e0f5484dad55c88caeb04be53b822b35787e68ec9542c7171044540e145f2',
    'studio.py': '94142d5f44d32ba23803c022fce4fc3a7267119b965a6d4d2d28e81e0af41568',
    'shots/native.py': '6b60b86b91744c155a3e5b7a66f02b0ae7ed7487e645e86e58b7cd9c1d7f8b0c',
    'shots/inputs.py': '45caea526555f1de174faacd5274c329f5d339f924c9b94e8e35b7a341018e1c',
    'shots/timeline.py': '599ad96713dc43da19de3973938a2698c8bc737187096f271a0a70f68c076a2e',
    'shots/encode.py': '5c12e8047ca7aaa85af060a9e1716addff782e901464a501aa832ae6b6b630cf',
    'shots/ledger.py': 'bb9524d6b44671d75f07795e7846157af2ff3b08e18c5315ea5cd9ab55600fc4',
}
BLOCK = 65536
FICLONE = 0x40049409


def pinned(path, pin):
    text = path.read_text()
    if pin and hashlib.sha256(text.encode()).hexdigest() != pin:
        raise SystemExit('Review needed, source changed: ' + str(path))
    return text


def apply(files, patch, reverse=False):
    """Apply a unified diff with exact positions and context. Files that are not listed are skipped."""
    out = dict(files)
    for part in re.split(r'^--- a/', patch, flags=re.M)[1:]:
        name, body = part.split('\n', 1)
        rel = name.removeprefix(MEDIA)
        if rel not in files:
            continue
        src, new, at = files[rel].splitlines(True), [], 0
        for hunk in re.split(r'^@@ -', body, flags=re.M)[1:]:
            head, *rows = hunk.splitlines(True)
            starts = [int(n) for n in re.match(r'(\d+)(?:,\d+)? \+(\d+)', head).groups()]
            start = starts[reverse] - 1
            new += src[at:start]
            at = start
            for row in rows:
                sign, text = row[0], row[1:]
                if reverse and sign in '+-':
                    sign = '-' if sign == '+' else '+'
                if sign in ' -':
                    if src[at] != text:
                        raise ValueError(f'{rel}:{at + 1} does not match the patch')
                    at += 1
                if sign in ' +':
                    new.append(text)
        out[rel] = ''.join(new + src[at:])
    return out


def once(files, rel, *pairs):
    text = files[rel]
    for old, new in pairs:
        if text.count(old) != 1:
            raise ValueError(f'{rel}: expected one match for {old!r}')
        text = text.replace(old, new)
    return {**files, rel: text}


def sources():
    now = {rel: pinned(SUMMIT/'media'/rel, pin) for rel, pin in PINS.items()}
    return now, apply(now, pinned(COMBINED, COMBINED_PIN))


HASH_ONE = "    need(native.sha(dest)==info['sha256'],'A prior delivery failed SHA-256 verification.')\n"
HASH_TWO = "        info['sha256']=native.sha(path)\n"
SAME = "        if prior and rt.signature(path.lstat())==prior['identity']:\n"


def versions():
    """The shipped code, both proposals, and the other ways to save a read, all from the same sources."""
    now, combined = sources()
    new = apply(combined, PATCH.read_text())
    ledger, encode = 'shots/ledger.py', 'shots/encode.py'
    return {
        'current': now,
        'combined': combined,
        'candidate': new,
        # Keep both reads, but make the second one count.
        'compare both': once(new, encode, (SAME, '        if False:\n')),
        # Skip the first read and compare after FFprobe.
        'hash last': once(once(new, encode, (SAME, '        if False:\n')), ledger, (HASH_ONE, '')),
        # Without copy-on-write, hash the bytes on their way from the old file to the new one.
        'hash while copying': once(new, ledger,
            ("                with os.fdopen(os.dup(src.fd),'rb') as f:\n"
             "                    shutil.copyfileobj(f,out,4<<20)\n",
             "                running=hashlib.sha256()\n"
             "                with os.fdopen(os.dup(src.fd),'rb') as f:\n"
             "                    while block:=f.read(4<<20):\n"
             "                        running.update(block)\n"
             "                        out.write(block)\n"),
            (HASH_ONE, HASH_ONE.replace('native.sha(dest)',
                                        '(native.sha(dest) if cloned else running.hexdigest())'))),
        # Save each movie's identity in the receipt and skip hashing while it still matches.
        'trust timestamps': once(once(new, encode, (HASH_TWO, HASH_TWO +
            "        info['saved']=list(rt.signature(path.lstat()))\n"),
            ("            info['sha256']=prior['sha256']", "            info['saved']=list(prior['identity'])\n"
             "            info['sha256']=prior['sha256']")), ledger,
            ("{mode:(row['file'],row['bytes'],row['sha256'])", "{mode:(row['file'],row['bytes'],row['sha256'],row['saved'])"),
            ("            name,size,digest=old[variant]\n", "            name,size,digest,saved=old[variant]\n"),
            ("'sha256':digest}", "'sha256':digest,'saved':saved}"),
            (HASH_ONE, HASH_ONE.replace('need(', "need(list(src.before)==info['saved'] or "))),
    }


@lru_cache(maxsize=None)
def code(text, name):
    return compile(text, name, 'exec')


def load(files):
    """Import one set of sources by their usual names, then forget the names."""
    kept, mods = sys.path[:], {}
    try:
        for rel, text in files.items():
            name = Path(rel).stem
            mods[name] = sys.modules[name] = ModuleType(name)
            mods[name].__file__ = str(SUMMIT/'media'/rel)
            exec(code(text, mods[name].__file__), mods[name].__dict__)
    finally:
        sys.path[:] = kept
        for rel in files:
            sys.modules.pop(Path(rel).stem, None)
    return SimpleNamespace(**mods)


class Node:
    def __init__(self, ino, mode, data=b'', target=None):
        self.ino, self.mode, self.data, self.target = ino, mode, bytearray(data), target
        self.mtime = self.ctime = 0


class Disk:
    """Files in memory. Every change gets a new ctime, as on Btrfs, ext4 and XFS since Linux 6.13."""
    def __init__(self, cow=True):
        self.cow, self.clock, self.inos = cow, 10**18, iter(range(256, 10**6))
        self.nodes, self.fds, self.reads = {'/': Node(1, stat.S_IFDIR | 0o700)}, {}, Counter()
        self.reader, self.on_read, self.garble = 'shots', None, False

    # Changes
    def tick(self, node, data=True):
        self.clock += 1
        node.ctime = self.clock
        if data:
            node.mtime = self.clock

    def add(self, path, data=b'', kind=stat.S_IFREG, target=None):
        node = self.nodes[str(path)] = Node(next(self.inos), kind | 0o600, data, target)
        self.tick(node)
        return node

    def mkdir(self, path):
        for part in [*reversed(PurePosixPath(path).parents), path]:
            if str(part) not in self.nodes:
                self.add(part, kind=stat.S_IFDIR)

    def rename(self, old, new):
        old, new = str(old), str(new)
        for name in [n for n in self.nodes if n == old or n.startswith(old + '/')]:
            self.nodes[new + name[len(old):]] = self.nodes.pop(name)
        self.tick(self.nodes[new], data=False)

    # What the code under test calls
    def find(self, path, follow=True):
        path = str(path)
        if path.startswith('/proc/self/fd/'):
            return self.fds[int(path.rsplit('/', 1)[1])][1]
        if path not in self.nodes:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)
        node = self.nodes[path]
        return self.find(node.target) if node.target and follow else node

    def stat(self, path, follow=True):
        return self.status(self.find(path, follow))

    @staticmethod
    def status(node):
        return SimpleNamespace(st_mode=node.mode, st_dev=30, st_ino=node.ino, st_size=len(node.data),
                               st_mtime_ns=node.mtime, st_ctime_ns=node.ctime)

    def open(self, path, flags, mode=0o600):
        if flags & os.O_CREAT:
            if str(path) in self.nodes:
                raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(path))
            node = self.add(path)
        else:
            node = self.find(path, follow=False)
            if node.target:
                if flags & os.O_NOFOLLOW:
                    raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), str(path))
                node = self.find(path)
        return self.attach(str(path), node)

    def attach(self, path, node):
        fd = 10_000_000 + next(self.inos)  # Far outside any real descriptor.
        self.fds[fd] = [path, node, 0]
        return fd

    def read(self, fd, count, offset=None):
        entry = self.fds[fd]
        path, node, at = entry
        at = at if offset is None else offset
        if self.on_read:
            self.on_read(path, at)
        data = bytes(node.data[at:at + count])
        if offset is None:
            entry[2] += len(data)
        self.reads[self.reader, path, 'calls'] += 1
        self.reads[self.reader, path, 'bytes'] += len(data)
        return data

    def write(self, fd, data):
        entry = self.fds[fd]
        entry[1].data[entry[2]:entry[2] + len(data)] = data
        if self.garble:  # A drive that accepts a write and stores something else.
            entry[1].data[entry[2] + BLOCK - 1] ^= 1
        entry[2] += len(data)
        self.tick(entry[1])
        return len(data)

    def ioctl(self, out, request, src):
        assert request == FICLONE
        if not self.cow:
            raise OSError(errno.EOPNOTSUPP, os.strerror(errno.EOPNOTSUPP))
        self.fds[out][1].data[:] = self.fds[src][1].data
        self.tick(self.fds[out][1])

    def total(self, kind, reader='shots', suffix=('.mov', '.mp4')):
        """Bytes or calls, for movies only. Receipts, timelines and playlists are the same in every version."""
        return sum(n for (who, path, what), n in self.reads.items()
                   if (who, what) == (reader, kind) and path.endswith(suffix))


class Raw(io.RawIOBase):
    def __init__(self, disk, fd, mode):
        self.disk, self.fd, self.how = disk, fd, mode

    def readable(self):
        return self.how == 'r'

    def writable(self):
        return self.how == 'w'

    def fileno(self):
        return self.fd

    def readinto(self, into):
        data = self.disk.read(self.fd, len(into))
        into[:len(data)] = data
        return len(data)

    def write(self, data):
        return self.disk.write(self.fd, bytes(data))

    def close(self):
        if not self.closed:
            super().close()
            del self.disk.fds[self.fd]


def stream(disk, fd, mode):
    size = 1 << 17  # Python 3.14 uses 128 KiB for ordinary files.
    raw = Raw(disk, fd, 'r' if 'r' in mode else 'w')
    return io.BufferedReader(raw, size) if 'r' in mode else io.BufferedWriter(raw, size)


class FakePath(PurePosixPath):
    disk = None

    def absolute(self):
        return self

    def resolve(self):
        node = self.disk.nodes.get(str(self))
        return type(self)(node.target) if node and node.target else self

    def lstat(self):
        return self.disk.stat(self, follow=False)

    def is_dir(self):
        return stat.S_ISDIR(self.disk.stat(self).st_mode)

    def is_file(self):
        return stat.S_ISREG(self.disk.stat(self).st_mode)

    def open(self, mode='r', encoding=None):
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY if 'x' in mode else os.O_RDONLY
        out = stream(self.disk, self.disk.open(self, flags), mode)
        return out if 'b' in mode else io.TextIOWrapper(out, encoding)

    def read_bytes(self):
        with self.open('rb') as file:
            return file.read()

    def read_text(self, encoding=None):
        return self.read_bytes().decode(encoding or 'utf-8')


class FakeOS:
    """Only what the reuse path needs. Anything else fails instead of reaching the real system."""
    fsencode, fspath, strerror = staticmethod(os.fsencode), staticmethod(os.fspath), staticmethod(os.strerror)
    O_RDONLY, O_CLOEXEC, O_NONBLOCK, O_NOFOLLOW = os.O_RDONLY, os.O_CLOEXEC, os.O_NONBLOCK, os.O_NOFOLLOW

    def __init__(self, disk):
        self.disk, self.open = disk, disk.open

    def close(self, fd):
        del self.disk.fds[fd]

    def fstat(self, fd):
        return self.disk.status(self.disk.fds[fd][1])

    def pread(self, fd, count, offset):
        return self.disk.read(fd, count, offset)

    def dup(self, fd):
        path, node, _ = self.disk.fds[fd]
        return self.disk.attach(path, node)

    def fdopen(self, fd, mode):
        return stream(self.disk, fd, mode)


# A made-up movie. One line describes it, each 64 KiB block is a frame, then an optional run of samples.
@lru_cache(maxsize=16)
def picture(frames, seed):
    return b''.join(hashlib.shake_128(b'%d %d' % (seed, i)).digest(BLOCK) for i in range(frames))


def film(head, frames, sound=b'', seed=1):
    text = (json.dumps(dict(head, frames=frames, sound=len(sound))) + '\n').encode()
    return text + picture(frames, seed)[len(text):] + sound


class Probe:
    """Stands in for FFprobe. Like FFprobe's packet list, it reads every packet but does not judge the picture."""
    def __init__(self, disk, colors):
        self.disk, self.colors, self.midway = disk, colors, None

    def head(self, source):
        self.disk.reader = 'ffprobe'
        try:
            return json.loads(self.disk.read(source.fd, 4096, 0).split(b'\n')[0])
        finally:
            self.disk.reader = 'shots'

    def probe(self, source, wav=False):
        head = self.head(source)
        sound = dict(index=1, codec_type='audio', codec_name=head['audio'], profile='LC', channels=2,
                     sample_rate='48000', start_pts=0, duration_ts=head['samples'], time_base='1/48000')
        if wav:
            return [sound]
        rate = Fraction(head['rate'])
        out = [dict(index=0, codec_type='video', codec_name=head['codec'], codec_tag_string=head['tag'],
                    width=head['size'][0], height=head['size'][1], pix_fmt=head['pix'], start_pts=0,
                    field_order='progressive', nb_frames=str(head['frames']), duration_ts=head['frames']*1000,
                    avg_frame_rate=str(rate), time_base=str(1/(rate*1000)), **self.colors)]
        if head['sound']:
            out.append(sound)
        if code := head['timecode']:
            out[0]['tags'] = {'timecode': code}
            out.append(dict(index=2, codec_type='data', codec_tag_string='tmcd', nb_frames='1',
                            avg_frame_rate=str(rate), tags={'timecode': code}))
        return out

    def packets(self, source, wav=False):
        head = self.head(source)
        for i in range(head['frames']):
            self.pull(source, i*BLOCK, BLOCK)
            if self.midway and i == head['frames']//2:
                self.midway(source.path)
            yield dict(stream_index=0, pts=i*1000, dts=i*1000, duration=1000, flags='K__', pos=i*BLOCK, size=BLOCK)
        if head['sound']:
            at = source.before[2] - head['sound']
            self.pull(source, at, head['sound'])
            yield dict(stream_index=1, pts=0, dts=0, duration=head['samples'], flags='K__', pos=at, size=head['sound'])

    def pull(self, source, at, size):
        self.disk.reader = 'ffprobe'
        try:
            self.disk.read(source.fd, size, at)
        finally:
            self.disk.reader = 'shots'


class Lab:
    """One version of Shots on its own disk, with two rendered shots. The second has sound."""
    FRAMES, SAMPLES, MODES = 16, 32000, ['edit', 'proxy', 'review']

    def __init__(self, files, cow=True):
        self.m, self.root = load(files), ''
        self.disk = disk = Disk(cow)
        self.P = type('P', (FakePath,), {'disk': disk})
        self.m.native.Path = self.P
        fake = FakeOS(disk)
        for mod in (self.m.runtime, self.m.movie, self.m.timeline, self.m.encode, self.m.ledger):
            mod.os = fake
        self.m.ledger.fcntl = SimpleNamespace(ioctl=disk.ioctl)
        self.prepare(Probe(disk, self.m.movie.COLORS))

    def prepare(self, probe):
        m, disk = self.m, self.disk
        for mod in vars(m).values():
            mod.sp = None  # No child process is possible.
        m.encode.shutil = SimpleNamespace(disk_usage=lambda _: SimpleNamespace(free=1 << 40))
        m.encode.time = SimpleNamespace(monotonic=lambda: 0)  # Receipts can then be compared exactly.
        self.probe = probe
        m.movie.probe, m.movie.packets = probe.probe, probe.packets
        m.encode.convert = self.encode
        self.encoded = []
        disk.mkdir(self.root + '/renders')
        disk.mkdir(self.root + '/out')
        for shot in 'ab':
            for i in range(1, self.FRAMES + 1):
                disk.add(f'{self.root}/renders/{shot}.{i:04}.png', b'pixels %d' % i)
        self.sound = bytes(range(256)) * 16
        disk.add(self.root + '/renders/b.wav', film(dict(audio='pcm_s16le', samples=self.SAMPLES), 0, self.sound))

    def encode(self, job, base, wave, show=False):
        self.encoded.append(job.shot.name)
        for mode, p in job.plans.items():
            review = mode == 'review'
            head = dict(codec='h264' if review else 'prores', pix='yuv420p' if review else 'yuv422p10le',
                        tag='avc1' if review else self.m.movie.PROFILES[p.profile], size=p.size,
                        rate=str(job.clip.rate), timecode=p.timecode, samples=self.SAMPLES,
                        audio='aac' if review else 'pcm_s16le')
            sound = self.sound if wave else b''
            self.disk.add(base/self.m.encode.relative_name(job.shot.name, mode),
                          film(head, self.FRAMES, sound, seed=len(self.encoded)))
        return dict(frames=job.clip.frames)

    def shots(self, names):
        m = self.m
        for i, name in enumerate(names, 1):
            frames = [m.inputs.Frame(n, path, m.inputs.checked_status(path)) for n in range(1, self.FRAMES + 1)
                      for path in [self.P(f'{self.root}/renders/{name}.{n:04}.png')]]
            shot = m.inputs.Shot(f'{i:04}-{name}', name, self.P(self.root + '/renders'), name + '.', 'png', frames,
                                 dict(width=1920, height=1080, rate_n=0, rate_d=1), 'Standard', 'None', 0., True,
                                 None, True)
            if name == 'b':
                shot.audio_path = self.P(self.root + '/renders/b.wav')
                with m.runtime.Source(shot.audio_path) as wave:
                    shot.audio_info, shot.audio_status = m.movie.wav_info(wave), wave.before
            yield shot

    def make(self, dest, reuse=None, names='ab', modes=None, code='01:00:00:00', tool='x'):
        """The same order as shots.prepare, from the plan to the finished folder."""
        m, modes, rate = self.m, modes or self.MODES, Fraction(24)
        prior = m.ledger.Reuse(self.P(self.root + reuse)) if reuse else None
        first = m.timeline.timecode_frame(code, rate)
        data = dict(tool='eyelinux-shots', version=1, build=tool, fps='24', variants=modes, start_tc=code,
                    total_frames=len(names)*self.FRAMES, shots=[])
        opt = SimpleNamespace(make=modes, engine='cpu', profile='standard', workers=None, threads=8, planar=False)
        jobs = []
        for shot in self.shots(names):
            offset = len(jobs)*self.FRAMES
            job = m.encode.plan(shot, rate, m.timeline.frame_timecode(first + offset, rate, False), offset, opt,
                                False, False)
            details = job.describe()
            details['fingerprint'] = m.ledger.fingerprint(job, details, tool)
            jobs.append(job)
            data['shots'].append(details)
        base = self.P(self.root + '/out/.staging')
        for mode in modes:
            self.disk.mkdir(base/mode)
        for job, details in zip(jobs, data['shots']):
            m.encode.execute(job, base, details, prior)
        m.timeline.write(data, base)
        m.ledger.receipt(base, data)
        self.disk.rename(base, self.root + dest)
        return data

    def verify(self, dest):
        return self.m.ledger.verify(self.P(self.root + dest))
