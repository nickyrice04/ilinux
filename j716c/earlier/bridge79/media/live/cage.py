#!/usr/bin/python3 -IB
"""Process, storage and memory boundaries for this lab. 'check' starts a real, small isolated scope.

No background unit or timer. A foreground systemd scope contains the Python
parent as well as its descendants. Its private mounts disappear on last exit.
"""
from contextlib import contextmanager
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import resource
import secrets
import selectors
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
M = 1 << 20
K = 1024
DEFAULT = dict(memory=1024*M, high=768*M, tasks=96, work=384*M, shm=8*M, file=64*M, seconds=120)
TINY = dict(memory=128*M, high=96*M, tasks=16, work=M, shm=256*K, file=64*K, seconds=15)
NAME = re.compile(r'eyelinux-media-[a-f0-9]{16}\.scope')
SLICE = 'eyelinuxmedia.slice'
CGROUPS = Path('/sys/fs/cgroup')
STOP_S = 2
MIN_AVAILABLE_KIB = 8 * 1024 * 1024
MAX_REPORT = 256 * K
MAX_DIAGNOSTICS = 64 * K


class Refusal(RuntimeError):
    pass


def check(test, msg):
    if not test:
        raise Refusal(msg)


def command(args, *, limits=DEFAULT, devices=(), writable=(), private_pid=True):
    """Only called from the two trusted entry points below and run.py."""
    to = limits
    check(to == TINY or to == DEFAULT, 'unknown resource policy')
    check(os.getuid() == os.geteuid() != 0, 'desktop owner only')
    name = 'eyelinux-media-' + secrets.token_hex(8) + '.scope'
    cmd = ['/usr/bin/systemd-run', '--scope', '--user', '--collect', '--quiet', '--unit=' + name,
           '--slice=' + SLICE,
           '-p', 'MemoryHigh=' + str(to['high']), '-p', 'MemoryMax=' + str(to['memory']),
           '-p', 'MemorySwapMax=0', '-p', 'TasksMax=' + str(to['tasks']),
           '-p', 'RuntimeMaxSec=' + str(to['seconds']) + 's', '-p', 'OOMPolicy=kill',
           '-p', 'TimeoutStopSec=' + str(STOP_S) + 's',
           '--', '/usr/bin/prlimit', '--core=0', '--fsize=' + str(to['file']),
           '--as=' + str(3072*M), '--nofile=512', '--', '/usr/bin/nice', '-n', '15',
           '/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-user', '--unshare-ipc',
           '--unshare-net', '--unshare-uts', '--cap-drop', 'ALL',
           '--ro-bind', '/', '/', '--dev', '/dev',
           '--size', str(to['work']), '--tmpfs', '/tmp',
           '--size', str(to['shm']), '--tmpfs', '/dev/shm',
           '--chdir', '/', '--clearenv', '--setenv', 'PATH', '/usr/bin',
           '--setenv', 'LC_ALL', 'C.UTF-8', '--setenv', 'HOME', str(Path.home()),
           '--setenv', 'TMPDIR', '/tmp']
    # The live device tests need host process visibility for fuser. The
    # software controls and tiny proof have no such dependency.
    if private_pid:
        cmd.extend(('--unshare-pid', '--proc', '/proc'))
    for path in devices:
        check(to == DEFAULT and re.fullmatch(r'/dev/(video|media)[0-9]+', path)
              and Path(path).is_char_device() and Path(path).resolve() == Path(path), 'unexpected device')
        cmd.extend(('--dev-bind', path, path))
    check(not writable, 'only the parent may save evidence')
    return [*cmd, '--', '/usr/bin/python3', '-IB', *map(str, args)]


def task_limits(path, limits):
    usage = {}
    for file, maximum in [('memory.max', limits['memory']), ('memory.high', limits['high']),
                          ('memory.swap.max', 0), ('pids.max', limits['tasks'])]:
        value = kernel_text(path/file).strip()
        check(value.isascii() and value.isdecimal() and len(value) < 21 and
              int(maximum != 0) <= int(value) <= maximum, 'invalid scope limit: ' + file)
        usage[file] = int(value)
    return usage


def kernel_text(path, cap=4096):
    with path.open('rb') as stream:
        data = stream.read(cap+1)
    check(0 < len(data) <= cap, 'empty or oversized kernel data')
    return data.decode('ascii', errors='surrogateescape')


def lab_slice(cgroups=CGROUPS):
    """Only the desktop owner's systemd user manager on the target host is supported."""
    uid = os.getuid()
    return cgroups/'user.slice'/f'user-{uid}.slice'/f'user@{uid}.service'/SLICE


def own_group(proc=Path('/proc'), cgroups=CGROUPS):
    cg = kernel_text(proc/'self/cgroup').strip()
    leaf = cg.rsplit('/',1)[-1]
    check(NAME.fullmatch(leaf), 'missing media scope identity')
    path = lab_slice(cgroups)/leaf
    check(cg == '0::/' + str(path.relative_to(cgroups)) and path.resolve(strict=True) == path,
          'not in the dedicated media slice')
    return path


def _populated(path):
    counters = {}
    for line in kernel_text(path/'cgroup.events').splitlines():
        fields = line.split()
        check(len(fields) == 2 and fields[0] not in counters and fields[1].isascii()
              and fields[1].isdecimal(), 'invalid cgroup events')
        counters[fields[0]] = fields[1]
    check(counters.get('populated') in ('0','1'), 'missing cgroup population')
    return counters['populated'] == '1'


def slice_empty(cgroups=CGROUPS):
    """The kernel reports live descendants recursively, including a payload in another session."""
    path = lab_slice(cgroups)
    try:
        manager = path.parent
        check(manager.resolve(strict=True) == manager and _populated(manager),
              'cannot confirm the user manager')
        try:
            check(stat.S_ISDIR(path.lstat().st_mode), 'unexpected media slice path')
            return not _populated(path)
        except FileNotFoundError:
            # A collected slice may have disappeared between lstat and open.
            # A directory that exists without cgroup.events is never proof of exit.
            try:
                path.lstat()
            except FileNotFoundError:
                check(_populated(manager), 'user manager disappeared')
                return True
            raise Refusal('cannot verify the media slice')
    except OSError as exc:
        raise Refusal('media slice state unreadable') from exc


def members(proc=Path('/proc'), cgroups=CGROUPS):
    """Ephemeral per-job baseline. Keep all process identities out of saved evidence."""
    try:
        path = own_group(proc,cgroups)
        pids = kernel_text(path/'cgroup.procs').splitlines()
        tasks = kernel_text(path/'pids.current').strip()
        check(all(x.isascii() and x.isdecimal() and 0 < len(x) < 12 and int(x)>0 for x in pids)
              and tasks.isascii() and tasks.isdecimal() and len(tasks)<12, 'bad media task census')
        visible = frozenset(map(int,pids))
        check(os.getpid() in visible and len(visible) <= int(tasks) <= DEFAULT['tasks'],
              'unconfirmed media task census')
        return path.name, visible, int(tasks)
    except OSError as exc:
        raise Refusal('media task census unreadable') from exc


def _wait_empty(test, message):
    """Bound cleanup after the leader exits, never target a potentially reused PID."""
    for _ in range(STOP_S*20):
        if test():
            return
        time.sleep(.05)
    check(test(),message)


def confirm_members(before):
    _wait_empty(lambda: members() == before, 'media job left tasks behind')


@contextmanager
def job():
    baseline = members()
    try:
        yield
    finally:
        # Also runs when the launcher was reaped and the job timed out or raised.
        confirm_members(baseline)


@contextmanager
def exclusive():
    """Serialize local preflight and launch without creating a lock file."""
    fd = os.open(HERE, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Refusal('media lab busy or cannot lock') from exc
        yield
    finally:
        os.close(fd)


def available(proc=Path('/proc')):
    try:
        lines = kernel_text(proc/'meminfo', 64*K).splitlines()
        rows = [x.split() for x in lines if x.startswith('MemAvailable:')]
        check(len(rows)==1 and len(rows[0])==3 and rows[0][2]=='kB' and rows[0][1].isdecimal()
              and int(rows[0][1]) >= MIN_AVAILABLE_KIB, 'under 8 GiB available or invalid memory sample')
    except (OSError, ValueError) as exc:
        raise Refusal('available memory unreadable') from exc


def pressure(group):
    """A fresh scope must not have hit a hard limit, even if its last worker exited normally."""
    check(kernel_text(group/'memory.oom.group').strip() == '1', 'group OOM handling missing')
    for name, required in (('memory.events', {'max','oom','oom_kill'}), ('pids.events', {'max'})):
        seen = {}
        for row in kernel_text(group/name).splitlines():
            parts = row.split()
            check(len(parts)==2 and parts[0] not in seen and parts[1].isdecimal() and len(parts[1])<=20,
                  'bad scope counter')
            seen[parts[0]] = int(parts[1])
        check(required <= set(seen), 'missing scope counters')
        for key in required | {'oom_group_kill'}:
            check(not seen.get(key), f'scope limit reached: {name}.{key}')


def verify(limits=DEFAULT, *, private_pid=False, proc=Path('/proc'), cgroups=Path('/sys/fs/cgroup')):
    """Refuse uncontained invocations even if the caller passes the internal flag."""
    try:
        check(limits == DEFAULT or limits == TINY, 'unknown limits')
        available(proc)
        path = own_group(proc,cgroups)
        usage = task_limits(path, limits)
        pressure(path)
        if private_pid:
            check(kernel_text(proc/'1/comm').strip() == 'bwrap', 'software control needs a private PID namespace')
        for which, ceiling in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, 3072*M),
                               (resource.RLIMIT_FSIZE, limits['file']), (resource.RLIMIT_NOFILE, 512)):
            soft, hard = resource.getrlimit(which)
            check(int(ceiling != 0) <= soft <= hard <= ceiling, 'missing process bound')
        mounts = kernel_text(proc/'self/mountinfo', M).splitlines()
        for mount, key in (('/tmp', 'work'), ('/dev/shm', 'shm')):
            rows = [line for line in mounts if line.split()[4] == mount]
            check(rows and rows[-1].split(' - ')[1].split()[0] == 'tmpfs', 'private tmpfs required')
            fs = os.statvfs(mount)
            size = fs.f_frsize * fs.f_blocks
            check(0 < size <= limits[key], 'shared or unbounded mount')
            usage[key] = size
        check(os.stat('/tmp').st_dev != os.stat('/dev/shm').st_dev, 'mounts overlap')
        return usage
    except (OSError, IndexError, ValueError) as exc:
        raise Refusal('cannot verify containment') from exc


def emit(report):
    """Send a single bounded reply to the caller. The caller also checks EOF and exit status."""
    unit = own_group().name
    raw = json.dumps({'unit':unit,'slice':SLICE,'report':report}, allow_nan=False, separators=(',',':'))
    check(len(raw) < MAX_REPORT, 'oversized reply')
    print(raw, flush=True)


def _one(pairs):
    fields = dict(pairs)
    check(len(fields) == len(pairs), 'repeated response field')
    return fields


def _collect(child, end):
    """Drain both pipes fairly. Only the bounded report may reach the caller."""
    data = bytearray()
    diagnostics = 0
    with child.stdout, child.stderr, selectors.DefaultSelector() as poll:
        poll.register(child.stdout, selectors.EVENT_READ)
        poll.register(child.stderr, selectors.EVENT_READ)
        while poll.get_map():
            left = end - time.monotonic()
            ready = poll.select(left) if left > 0 else ()
            check(ready, 'output deadline')
            for key, _ in ready:
                report = key.fileobj is child.stdout
                room = MAX_REPORT - len(data) if report else MAX_DIAGNOSTICS - diagnostics
                block = os.read(key.fd, min(16384, room + 1))
                if not block:
                    poll.unregister(key.fileobj)
                elif report:
                    data.extend(block)
                    check(len(data) <= MAX_REPORT, 'oversized scope response')
                else:
                    diagnostics += len(block)
                    check(diagnostics <= MAX_DIAGNOSTICS, 'oversized scope diagnostics')
    rc = child.wait(timeout=max(0,end-time.monotonic()))
    check(type(rc) is int and rc in (0,1,2) and time.monotonic() < end, 'scope killed or ended late')
    return rc, data


def collect(command_line):
    """Only a completed, matching scope can supply a result. No persistent writes in the scope."""
    before = command_line[:command_line.index('--')]
    times = [x for x in before if x.startswith('RuntimeMaxSec=')]
    units = [x[7:] for x in before if x.startswith('--unit=')]
    allowed = {'RuntimeMaxSec='+str(t['seconds'])+'s':t['seconds'] for t in (TINY,DEFAULT)}
    check(len(times)==1 and times[0] in allowed, 'invalid scope deadline')
    check(len(units)==1 and NAME.fullmatch(units[0]), 'unknown scope identity')
    check([x for x in before if x.startswith('--slice')] == ['--slice='+SLICE], 'wrong media slice')
    with exclusive():
        check(slice_empty(), 'a previous media scope is still populated')
        budget = allowed[times[0]]
        started = time.monotonic()
        try:
            result = _launch(command_line, units[0], budget, started)
        finally:
            # Even an error or a valid aborted reply can leave a driver task in D state.
            _wait_empty(slice_empty, 'shutdown not confirmed for '+units[0]+' in '+SLICE)
        check(time.monotonic()-started < budget, 'scope cleanup reached the deadline')
        return result


def _launch(command_line, unit, budget, started):
    available()
    child = subprocess.Popen(command_line, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
    try:
        rc, data = _collect(child, started+budget+STOP_S)
        check(time.monotonic()-started < budget, 'scope took the full time budget')
        obj = json.loads(data, object_pairs_hook=_one, parse_constant=lambda _: check(False,'non-finite result'))
        check(type(obj) is dict and set(obj)=={'unit','slice','report'} and obj['unit']==unit
              and obj['slice']==SLICE and
              type(obj['report']) is dict, 'missing or unrelated scope response')
        available()
        return rc, obj['report']
    except (ValueError, RecursionError, subprocess.TimeoutExpired) as exc:
        raise Refusal('incomplete scope response') from exc
    finally:
        if child.poll() is None:
            child.kill()
            try:
                child.wait(timeout=STOP_S+1)
            except subprocess.TimeoutExpired as exc:
                raise Refusal('scope shutdown not confirmed') from exc


def run(command_line, *, control=None, count=None):
    """Check the receipt of a non-device test. Neither type earns hardware credit."""
    rc, result = collect(command_line)
    check(rc == 0, 'control failed')
    if control is None:
        check(result.get('file_stopped') is True and result.get('quota_stopped') is True and
              result.get('file') == TINY['file'] and result.get('work') == TINY['work'],
              'missing or partial quota proof')
    else:
        check(control in ('software-play','contained') and result.get('control') == control
              and type(result.get('tests')) is int and result['tests'] == count
              and result.get('hardware_credit') is False, 'missing or incomplete software checks')
    print(json.dumps(result, sort_keys=True))
    return 0


def proof():
    """No apps, media, GPU or real devices. Never stress the memory controller."""
    usage = verify(TINY, private_pid=True)
    # Even if the checks above become broken, the largest attempted write is
    # 80 KiB per file. Test the temporary mount, never the desktop's /dev/shm.
    block = b'x' * 16384
    prefix = 'safe-' + secrets.token_hex(9)
    file_stopped = quota_stopped = False
    for i in range(18):
        try:
            with open('/tmp/' + prefix + str(i), 'xb', buffering=0) as f:
                for _ in range(5):
                    check(f.write(block) == len(block), 'unexpected short write')
        except OSError as exc:
            if exc.errno == errno.EFBIG:
                file_stopped = True
            elif exc.errno == errno.ENOSPC:
                quota_stopped = True
                break
            else:
                raise
    check(file_stopped and quota_stopped, 'required file and volume limits not enforced')
    check(verify(TINY, private_pid=True) == usage, 'scope changed')
    usage.update(file=resource.getrlimit(resource.RLIMIT_FSIZE)[1],
                 file_stopped=file_stopped, quota_stopped=quota_stopped)
    emit(usage)


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['check']:
            sys.exit(run(command([HERE/'cage.py', '_proof'], limits=TINY)))
        if sys.argv[1:] == ['_proof']:
            proof()
        else:
            sys.exit('usage: cage.py check')
    except (OSError, Refusal) as exc:
        print('Stopped:', exc, file=sys.stderr)
        sys.exit(2)
