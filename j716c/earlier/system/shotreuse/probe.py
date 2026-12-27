#!/usr/bin/python3 -IB
"""Count the kernel's own view of a reuse, and check the Linux rules the patch relies on.

Uses 1 MiB made-up files in a private folder beside this script, which it removes. No timing, codec, child
process or device. probe.py writes measured.json."""
import errno
import fcntl
import gzip
import hashlib
import json
import mmap
import os
from pathlib import Path
import signal
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness as h

IO = os.open('/proc/self/io', os.O_RDONLY)


def io():
    rows = dict(line.split(b': ') for line in os.pread(IO, 512, 0).splitlines())
    return [int(rows[key]) for key in (b'rchar', b'syscr', b'read_bytes')]


def cost(call):
    """Bytes asked for, read calls and bytes from the drive, without the cost of looking."""
    quiet = [b - a for a, b in zip(io(), io())]
    before = io()
    result = call()
    return result, [b - a - q for a, b, q in zip(before, io(), quiet)]


class RealDisk:
    def add(self, path, data=b''):
        with open(path, 'xb') as file:
            file.write(data)

    def mkdir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    def rename(self, old, new):
        os.rename(old, new)


class Quiet(h.Probe):
    """FFprobe's answers without its reads, so the counters show only what Shots itself reads."""
    heads = {}

    def head(self, source):
        return self.heads[source.path.name]

    def pull(self, source, at, size):
        pass


class RealLab(h.Lab):
    def __init__(self, files, folder, cow):
        self.m, self.root, self.disk, self.P = h.load(files), str(folder), RealDisk(), Path
        if not cow:
            def refuse(*_):
                raise OSError(errno.EOPNOTSUPP, os.strerror(errno.EOPNOTSUPP))
            self.m.ledger.fcntl = SimpleNamespace(ioctl=refuse)
        self.prepare(Quiet(None, self.m.movie.COLORS))

    def encode(self, job, base, wave, show=False):
        result = super().encode(job, base, wave, show)
        for path in (base/'edit').iterdir():
            Quiet.heads[path.name] = json.loads(path.read_bytes().split(b'\n')[0])
        return result


def reuse(files, folder, cow):
    lab, steps = RealLab(files, folder, cow), {}
    lab.make('/out/one', names='a', modes=['edit'])
    for module, name, label in ((lab.m.ledger, 'checked_copy', 'copy and first hash'),
                                (lab.m.encode, 'validate', 'checks after the copy')):
        def measured(*args, _real=getattr(module, name), _label=label):
            result, spent = cost(lambda: _real(*args))
            steps[_label] = dict(zip(('read_bytes', 'read_calls', 'bytes_from_drive'), spent))
            return result
        setattr(module, name, measured)
    made = lab.make('/out/two', '/out/one', names='a', modes=['edit'])
    lab.verify('/out/two')
    row, = made['shots']
    old, new = (Path(folder, 'out', n, 'edit/0001-a.mov') for n in ('one', 'two'))
    assert old.stat().st_ino != new.stat().st_ino and old.read_bytes() == new.read_bytes()
    # The in-memory tests must count the same reads as the kernel, or their numbers mean nothing.
    model = h.Lab(files, cow)
    model.make('/out/one', names='a', modes=['edit'])
    model.disk.reads.clear()
    model.make('/out/two', '/out/one', names='a', modes=['edit'])
    for kind in ('bytes', 'calls'):
        assert model.disk.total(kind) == sum(step['read_' + kind] for step in steps.values()), (steps, kind)
    return dict(method=row['processing']['recovered']['edit'], movie_bytes=row['outputs']['edit']['bytes'], **steps)


def rules(folder):
    """What Linux really does on this filesystem. Each answer is an observation."""
    signature = h.load({'runtime.py': h.sources()[1]['runtime.py']}).runtime.signature
    path, out = folder/'file', {}
    path.write_bytes(os.urandom(1 << 20))
    fd = os.open(path, os.O_RDWR)
    missed = {'write': 0, 'write, then old modification time': 0}
    for i in range(400):
        before, kind = os.stat(path), list(missed)[i % 2]
        os.pwrite(fd, bytes([i & 255]), 5000)
        if i % 2:
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        missed[kind] += signature(os.stat(path)) == signature(before)
    out['changes hidden from the identity, of 200 each'] = missed

    before = signature(os.stat(path))
    os.fsync(fd)
    out['identity unchanged by saving to the drive'] = signature(os.stat(path)) == before

    with mmap.mmap(fd, 1 << 20) as view:
        view[9000] ^= 1
        before, first = signature(os.stat(path)), hashlib.sha256(path.read_bytes()).digest()
        view[9001] ^= 1
        out['second mapped write'] = dict(identity_changed=signature(os.stat(path)) != before,
                                          contents_changed=hashlib.sha256(path.read_bytes()).digest() != first)

        clone = folder/'clone'
        with clone.open('xb') as file:
            fcntl.ioctl(file.fileno(), h.FICLONE, fd)
        kept = hashlib.sha256(clone.read_bytes()).digest()
        view[9002] ^= 1
        os.pwrite(fd, b'later', 20000)
        out['clone unchanged by later writes to the original'] = hashlib.sha256(clone.read_bytes()).digest() == kept

        def lease():
            """A read lease means nobody can write to the file, by any route, until it is broken."""
            with open(path, 'rb') as reader:
                fcntl.fcntl(reader, fcntl.F_SETLEASE, fcntl.F_RDLCK)
                try:
                    os.close(os.open(path, os.O_WRONLY | os.O_NONBLOCK))
                    writer = 'allowed'
                except BlockingIOError:
                    writer = 'refused'
                state = fcntl.fcntl(reader, fcntl.F_GETLEASE)
                fcntl.fcntl(reader, fcntl.F_SETLEASE, fcntl.F_UNLCK)
                return dict(new_writer=writer, holder_can_tell=state == fcntl.F_UNLCK)
        signal.signal(signal.SIGIO, signal.SIG_IGN)  # A broken lease sends SIGIO, which would end this process.
        os.close(fd)
        try:
            lease()
            out['read lease while a mapping can still write'] = 'granted'
        except BlockingIOError:
            out['read lease while a mapping can still write'] = 'refused'
    out['read lease with no writer'] = lease()
    with gzip.open('/proc/config.gz', 'rt') as config:
        out['fs-verity in this kernel'] = 'CONFIG_FS_VERITY=y\n' in config.read()
    return out


def main():
    versions, rows = h.versions(), {}
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.probe-') as folder:
        for name in ('combined', 'candidate', 'hash while copying'):
            for cow in (True, False):
                place = Path(folder, f'{name}-{cow}'.replace(' ', '-'))
                place.mkdir()
                rows[f"{name}, {'clone' if cow else 'copy'}"] = reuse(versions[name], place, cow)
        checks = rules(Path(folder))
    mounts = [line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
    mount = max((m for m in mounts if str(HERE).startswith(m[4].rstrip('/') + '/')), key=lambda m: len(m[4]))
    result = dict(kernel=os.uname().release, filesystem=mount[mount.index('-') + 1], one_reused_movie=rows, rules=checks)
    (HERE/'measured.json').write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
