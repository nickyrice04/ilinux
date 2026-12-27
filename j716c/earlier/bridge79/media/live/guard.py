"""Guards and the job runner for supervised device tests. Imported only by live/run.py.

Every job runs at nice 10 with a deadline, no core dumps and its own process group. Thermal and
AC are sampled during the job; a breach kills the group. Device jobs run in bubblewrap with a
fresh /dev that holds only the named nodes, so generic V4L2 scanners (FFmpeg v4l2m2m, GStreamer)
cannot reach the camera or any other engine.
"""
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess as sp
import tempfile
import time

from . import bounded, cage

THERMAL = Path('/run/ilinux-cpu/thermal.json')
HWMON = Path('/sys/class/hwmon')
AC = Path('/sys/class/power_supply/macsmc-ac/online')
LEASE = Path('/run/user') / str(os.getuid()) / 'eyelinux-v10.lock'
START_MAX_C, ABORT_C = 60.0, 70.0
SLOT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{5,63}')
ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8', 'OMP_NUM_THREADS': '2', 'PYTHONDONTWRITEBYTECODE': '1'}


class GuardError(RuntimeError):
    """A guard stopped or refused the run: no verdict about the engine."""


class Deadline(GuardError):
    """A job hung past its deadline: counts as a failure of that job."""


def need(ok, msg):
    if not ok:
        raise GuardError(msg)


def _system_owner():
    # In the single-user namespace containing the read-only host tree, host
    # root may appear as the overflow UID. Never accept the desktop UID.
    owner = os.stat('/sys').st_uid
    need(owner in (0, 65534) and owner != os.getuid() and owner == os.stat('/usr').st_uid,
         'system ownership unavailable')
    return owner


def _state(path, *, report=False):
    """Read only a short kernel attribute or one atomically published report."""
    cap = 8192 if report else 128
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb', buffering=0) as f:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid == _system_owner() and
             not st.st_mode & 0o022 and st.st_nlink == 1, 'unsafe monitor file')
        if report:
            need(0 < st.st_size <= cap, 'invalid monitor length')
        # sysfs reports PAGE_SIZE, unrelated to the short value returned.
        raw = f.read(cap+1)
        need(0 < len(raw) <= cap and not f.read(1), 'short or oversized monitor value')
        if report:
            need(len(raw) == st.st_size and os.fstat(fd).st_mtime_ns == st.st_mtime_ns,
                 'monitor changed in place')
        return raw.decode('ascii').strip()


def _unique(pairs):
    d = dict(pairs)
    need(len(d) == len(pairs), 'repeated monitor field')
    return d


def _numeric(value):
    need(type(value) in (float, int) and math.isfinite(value), 'invalid monitor reading')
    return value


class Thermal:
    def __init__(self, path=THERMAL, ac=AC):
        self.path, self.ac, self.peak, self.samples = path, ac, 0.0, 0

    def sample(self):
        try:
            q = json.loads(_state(self.path, report=True), object_pairs_hook=_unique)
            fresh = -0.3 < time.time() - _numeric(q['t']) < 3
            events = q['events']
            need(type(events) is dict and all(type(v) is int and v >= 0 for v in events.values()),
                 'invalid thermal event report')
            sensor = Path(q['sensor'])
            need(sensor.parent.parent == HWMON and re.fullmatch(r'hwmon[0-9]+', sensor.parent.name)
                 and re.fullmatch(r'temp[1-9][0-9]*_input', sensor.name), 'unexpected sensor path')
            need(_state(sensor.parent/'name') == 'macsmc_hwmon' and
                 _state(sensor.with_name(sensor.name.removesuffix('_input')+'_label')) == 'TCMb',
                 'unexpected thermal sensor')
            die, direct = _numeric(q['die_c']), int(_state(sensor)) / 1000
            need(min(die, direct) > 1, 'invalid temperature')
            temp = max(die, direct)
            ac = _state(self.ac) == '1'
        except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
            raise GuardError(f'thermal or power state unreadable: {type(exc).__name__}') from None
        need(ac, 'AC power required')
        need(fresh, 'thermal monitor is stale')
        need(not any(events.get(k) for k in ('hard', 'down', 'sensor-lost')), 'thermal monitor reports an event')
        need(1 < temp < ABORT_C, f'temperature guard at {temp:.1f} C')
        self.peak = max(self.peak, temp)
        self.samples += 1
        return temp


@contextmanager
def lease(path=LEASE):
    """The shared benchmark lease used by the media and playback labs."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise GuardError('shared benchmark lease file missing or not a regular file') from None
    try:
        st = os.fstat(fd)
        need(st.st_uid == os.getuid() and stat.S_ISREG(st.st_mode) and st.st_nlink == 1, 'invalid lease file')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise GuardError('shared benchmark lease in use') from None
        yield
    finally:
        os.close(fd)


@contextmanager
def workdir():
    """No host memory filesystem is ever used for captures."""
    cage.verify()
    with tempfile.TemporaryDirectory(prefix='b79live-', dir='/tmp') as work:
        yield Path(work)


def node_by_name(name, sysfs=Path('/sys/class/video4linux')):
    """The single /dev/videoN whose sysfs name matches. Reads sysfs only."""
    hits = []
    for entry in sorted(sysfs.glob('video[0-9]*')):
        try:
            if (entry / 'name').read_text().strip() == name:
                hits.append(entry.name)
        except OSError:
            continue
    return f'/dev/{hits[0]}' if len(hits) == 1 else None


def media_node_for(video, sysfs=Path('/sys/class/video4linux')):
    """The /dev/mediaN registered by the same driver instance (stateless decoders need it)."""
    dev = sysfs / Path(video).name / 'device'
    try:
        for entry in sorted(os.listdir(dev)):
            if re.fullmatch(r'media[0-9]+', entry):
                return f'/dev/{entry}'
    except OSError:
        pass
    return None


def idle(node):
    """True when no process holds the node open. fuser inspects /proc; it does not open the device."""
    # Only the existence of an error matters. Read one byte and refuse on
    # any stderr output, without collecting an unbounded diagnostic stream.
    try:
        with sp.Popen(['/usr/bin/fuser', '-s', node], stdin=sp.DEVNULL, stdout=sp.DEVNULL,
                      stderr=sp.PIPE, env=ENV) as proc:
            try:
                if proc.wait(timeout=3) != 1:
                    return False
                os.set_blocking(proc.stderr.fileno(), False)
                return proc.stderr.read(1) == b''
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, sp.TimeoutExpired):
        return False


def bwrap(argv, devices, work, extra_ro=(), env=None, sysfs=False):
    """Wrap argv so it sees only `devices` under /dev, no network and a private /work.

    sysfs=True adds a read-only /sys for GStreamer's udev device discovery; device nodes stay
    limited to `devices`, so discovery of any other engine ends at a missing node."""
    for d in devices:
        need(re.fullmatch(r'/dev/(?:video|media)[0-9]+', d), f'refusing to expose {d}')
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
           '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/bin', '/bin',
           '--symlink', 'usr/lib', '/lib64', '--ro-bind-try', '/etc/ld.so.cache', '/etc/ld.so.cache',
           '--proc', '/proc', '--dev', '/dev', '--size', str(8*bounded.MiB), '--tmpfs', '/dev/shm',
           '--size', str(16*bounded.MiB), '--tmpfs', '/tmp']
    if sysfs:
        cmd += ['--ro-bind', '/sys', '/sys']
    for d in devices:
        cmd += ['--dev-bind', d, d]
    for p in extra_ro:
        cmd += ['--ro-bind-try', str(p), str(p)]
    cmd += ['--bind', str(work), '/work', '--chdir', '/work', '--clearenv']
    for k, v in {**ENV, 'HOME': '/work', 'TMPDIR': '/tmp', **(env or {})}.items():
        cmd += ['--setenv', k, v]
    return cmd + ['--', *map(str, argv)]


def _restrict(file_limit):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))
    resource.setrlimit(resource.RLIMIT_CPU, (30, 32))


def _diagnostics(file, rc):
    # Never materialize a large log. FFmpeg usually puts the actionable
    # error near the top, followed by a cascade of generic errors.
    size = file.seek(0, os.SEEK_END)
    if size <= 8192:
        file.seek(0)
        raw = file.read(8192)
    elif rc:
        file.seek(0)
        raw = file.read(4096)
        file.seek(-4096, os.SEEK_END)
        raw += b'\n...\n' + file.read(4096)
    else:
        file.seek(-8192, os.SEEK_END)
        raw = file.read(8192)
    return raw.decode('utf-8', 'replace')


def run(argv, thermal, *, cwd, timeout=20, stdout_path=None, env=None, file_limit=bounded.FILE):
    """Run one job under the guards. Returns (returncode, stderr tail, seconds)."""
    approved = cage.verify()
    need(type(file_limit) is int and 0 < file_limit <= bounded.FILE, 'unsafe file limit')
    need(0 < timeout <= 20, 'unsafe deadline')
    need(Path(cwd).resolve().parent == Path('/tmp'), 'expected a private work directory')
    if stdout_path is not None:
        need(stdout_path.parent == cwd and stdout_path.name not in ('.', '..'), 'unsafe output path')
        file_limit = min(file_limit, bounded.GRAPH if stdout_path.name == 'graph.json' else bounded.TEXT)
    thermal.sample()
    with cage.job(), tempfile.TemporaryFile(dir=cwd) as err:
        out = open(stdout_path, 'xb') if stdout_path else sp.DEVNULL
        try:
            start = time.monotonic()
            proc = sp.Popen(['/usr/bin/nice', '-n', '10', *map(str, argv)], cwd=cwd, env={**ENV, **(env or {})},
                            stdin=sp.DEVNULL,
                            stdout=out, stderr=err, start_new_session=True,
                            preexec_fn=lambda: _restrict(file_limit))
            try:
                while proc.poll() is None:
                    thermal.sample()
                    if time.monotonic() - start >= timeout:
                        raise Deadline(f'deadline of {timeout} s exceeded')
                    try:
                        proc.wait(0.1)
                    except sp.TimeoutExpired:
                        pass
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                        proc.wait(timeout=2)
                    except sp.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait(timeout=3)
                    except ProcessLookupError:
                        pass
        finally:
            if stdout_path:
                out.close()
        elapsed = time.monotonic() - start
        if elapsed >= timeout:
            raise Deadline(f'deadline of {timeout} s exceeded')
        # A worker can cross a limit and exit between two 100 ms samples.
        thermal.sample()
        need(cage.verify() == approved, 'job containment changed')
        tail = _diagnostics(err, proc.returncode)
        return proc.returncode, tail, round(elapsed, 3)
