#!/usr/bin/python3 -IB
"""Resource boundary for glfix sessions. Nothing runs at import.

  contain.py run light|build|shim     one fixed session in a foreground scope, only inside a granted window
  contain.py plan light|build|shim    print the exact command and limits. Starts nothing

The whole session, including Python, shares one cgroup and one PID namespace. Its scratch is a private, sized
tmpfs charged to that cgroup. When the session ends for any reason, its processes and scratch go with it.
There is no GPU or network session. The scope pattern follows ../../graphics/limits/b79limits.py and
../../media/live/cage.py, which stay separate because their limits and unit names belong to other lanes.
"""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import resource
import secrets
import shutil
import subprocess as sp
import sys
import time

GLFIX = Path(__file__).resolve().parents[1]
MiB, GiB = 1 << 20, 1 << 30
FSIZE = GiB                 # Largest single file. The Mesa tar is just under half of this.
RUN_TMPFS = MiB
STOP_S = 3                  # From SIGTERM to SIGKILL at the scope's time limit.
DISK_FREE = 4 * GiB         # For evidence/ and out/, the only writable disk folders.
JOBS = ('--jobs', '3')
# scratch and tmp count toward memory. least: do not start with less window than this many seconds.
PROFILES = {
    'light': dict(memory=4*GiB, tasks=128, scratch=2*GiB, tmp=256*MiB, seconds=420, least=120, light=True,
                  steps=(('src.py', 'export'), ('build.py', 'preflight'))),
    'build': dict(memory=12*GiB, tasks=256, scratch=6*GiB, tmp=256*MiB, seconds=2400, least=1200, light=False,
                  steps=(('src.py', 'export'), ('build.py', 'all', *JOBS), ('inventory.py', 'diff'),
                         ('inventory.py', 'system'), ('piglit.py', 'build', *JOBS))),
    'shim': dict(memory=4*GiB, tasks=256, scratch=64*MiB, tmp=256*MiB, seconds=900, least=300, light=False,
                 steps=(('runner.py', 'routing'), ('runner.py', 'glmatrix', 'shim', '--repeat'),
                        ('runner.py', 'piglit', 'shim'))),
}
UNIT = re.compile(r'glfix-(light|build|shim)-[0-9a-f]{16}\.scope')


class Refused(SystemExit):
    """Printed by Python with exit status 1 if a tool does not catch it."""


def need(ok, why):
    if not ok:
        raise Refused('glfix containment: ' + why)


def command(kind, unit, seconds, work, writable):
    """systemd-run registers a foreground scope and execs in place, so no process stays outside it.
    MemoryHigh stays off. With no swap it could throttle a full session almost to a halt instead of ending it."""
    p = PROFILES[kind]
    cmd = ['/usr/bin/systemd-run', '--user', '--scope', '--quiet', '--collect', '--unit=' + unit,
           '-p', f"MemoryMax={p['memory']}", '-p', 'MemoryHigh=infinity', '-p', 'MemorySwapMax=0',
           '-p', f"TasksMax={p['tasks']}", '-p', 'OOMPolicy=kill',
           '-p', f'RuntimeMaxSec={seconds}', '-p', f'TimeoutStopSec={STOP_S}', '--',
           '/usr/bin/prlimit', '--core=0', f'--fsize={FSIZE}', '--nofile=4096', '--',
           '/usr/bin/nice', '-n', '15', '/usr/bin/ionice', '-c', '3',
           '/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-user', '--unshare-pid', '--unshare-ipc',
           '--unshare-net', '--cap-drop', 'ALL', '--ro-bind', '/', '/', '--proc', '/proc', '--dev', '/dev',
           '--size', str(RUN_TMPFS), '--tmpfs', '/run', '--size', str(p['tmp']), '--tmpfs', '/tmp']
    for path in writable:
        cmd += ['--bind', str(path), str(path)]
    cmd += ['--perms', '0700', '--size', str(p['scratch']), '--tmpfs', str(work), '--chdir', '/', '--clearenv']
    # The real home, read-only here: piglit.py finds the staged cmake through it. Temporary files go to TMPDIR.
    home = pwd.getpwuid(os.getuid()).pw_dir
    for k, v in (('PATH', '/usr/bin'), ('LC_ALL', 'C.UTF-8'), ('HOME', home), ('TMPDIR', '/tmp')):
        cmd += ['--setenv', k, v]
    return cmd + ['--', '/usr/bin/python3', '-IB', str(Path(__file__).resolve()), '_session', kind, str(seconds)]


def no_pressure(group):
    """A fresh scope must remain below both hard caps, even if a step returned 0."""
    problems = []
    for name, required in (('memory.events', {'max', 'oom', 'oom_kill'}), ('pids.events', {'max'})):
        rows = (group / name).read_text('ascii').splitlines()
        counts = {}
        for row in rows:
            key, value = row.split()
            if key in counts or not value.isdecimal():
                raise ValueError(name)
            counts[key] = int(value)
        if not required.issubset(counts):
            raise ValueError(name)
        for key in sorted(required | ({'oom_group_kill'} if name == 'memory.events' else set())):
            if counts.get(key, 0):
                problems.append(name + '.' + key)
    return problems


def verify(kinds, work, proc=Path('/proc'), cgroup=Path('/sys/fs/cgroup'), statvfs=os.statvfs,
           getrlimit=resource.getrlimit):
    """Read the limits the kernel applies to this process. An empty list means they are all in place."""
    try:
        line = (proc / 'self/cgroup').read_text().strip()
        parts = line.removeprefix('0::/').split('/')
        unit = UNIT.fullmatch(parts[-1])
        if not line.startswith('0::/') or '\n' in line or any(x in ('', '.', '..') for x in parts) or not unit:
            return ['not inside a glfix session. Use containment/contain.py run']
        if unit[1] not in kinds:
            return [f'this step is not part of a {unit[1]} session']
        p, group, bad = PROFILES[unit[1]], cgroup.joinpath(*parts), []
        for name, most in (('memory.max', p['memory']), ('memory.swap.max', 0), ('pids.max', p['tasks'])):
            value = (group / name).read_text().strip()
            if not value.isdecimal() or int(value) > most:
                bad.append(name)
        if (group / 'memory.oom.group').read_text().strip() != '1':
            bad.append('memory.oom.group')
        bad.extend(no_pressure(group))
        if (proc / '1/comm').read_text().strip() != 'bwrap':
            bad.append('private PID namespace')
        rows = [row.split(' - ') for row in (proc / 'self/mountinfo').read_text().splitlines()]
        for mount, most in ((str(work), p['scratch']), ('/tmp', p['tmp'])):
            types = [right.split()[0] for left, right in rows if left.split()[4] == mount]
            fs = statvfs(mount)
            if types[-1:] != ['tmpfs'] or not 0 < fs.f_frsize * fs.f_blocks <= most:
                bad.append('sized private ' + ('/tmp' if mount == '/tmp' else 'scratch'))
        for which, most, name in ((resource.RLIMIT_CORE, 0, 'core size'), (resource.RLIMIT_FSIZE, FSIZE, 'file size')):
            if not all(0 <= v <= most for v in getrlimit(which)):
                bad.append(name)
        return bad
    except (OSError, ValueError, IndexError) as e:
        return ['limits cannot be read: ' + type(e).__name__]


def require(kinds, work):
    bad = verify(kinds, work)
    need(not bad, '; '.join(bad))


def window_left(windows, light, now):
    """Seconds until the current window ends or a block begins. Zero without a window."""
    when = dt.datetime.fromisoformat
    if any(when(a) <= now < when(b) for a, b, _ in windows.get('blocked', [])):
        return 0
    ends = [when(b) for k in (('light', 'slots') if light else ('slots',)) for a, b, _ in windows.get(k, [])
            if when(a) <= now < when(b)]
    blocks = [when(a) for a, _, _ in windows.get('blocked', []) if when(a) > now]
    return (min([max(ends), *blocks]) - now).total_seconds() if ends else 0


def tools():
    sys.path.insert(0, str(GLFIX / 'tools'))
    import common
    return common


def enter(kind, C, popen=sp.Popen):
    """Check everything, then run one session in the foreground. Returns True only if every step succeeded."""
    p = PROFILES[kind]
    need(hasattr(C, 'contained'), 'apply glfix-containment.patch first')
    need(os.getuid() == os.geteuid() != 0, 'run as the desktop user')
    if p['light']:
        ok, why = C.light_ok()
    else:
        blocked, why = C.blocked_now()
        ok = not blocked
    need(ok, why)
    left = window_left(json.loads(C.WINDOWS.read_text()), p['light'], dt.datetime.now())
    seconds = min(p['seconds'], int(left) - STOP_S - 5)
    need(seconds >= p['least'], f"{kind} needs at least {p['least']} s of window")
    s = C.sense()
    why = C.pause_reason(s, '', 'build')
    need(not why, why)
    need(s['avail_mib'] * MiB >= p['memory'] + C.MIN_AVAIL_MIB * MiB, 'not enough available memory')
    for path in (C.WORK, C.EVIDENCE, C.OUT):
        need(path.resolve() == path, f'{path.name} has a redirected parent')
        path.mkdir(mode=0o700, exist_ok=True)
        st = path.lstat()
        need(path.resolve() == path and st.st_uid == os.getuid() and not st.st_mode & 0o022,
             f'{path.name} is not a protected folder')
    need(not any(C.WORK.iterdir()), 'the scratch mount point is not empty')
    need(shutil.disk_usage(C.EVIDENCE).free >= DISK_FREE, 'not enough free disk space')
    lock = os.open(C.WORK, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            need(False, 'another session is running')
        need(os.path.samestat(os.fstat(lock), C.WORK.lstat()), 'scratch changed')
        left = window_left(json.loads(C.WINDOWS.read_text()), p['light'], dt.datetime.now())
        seconds = min(seconds, int(left) - STOP_S - 5)
        need(seconds >= p['least'], 'window ended during preflight')
        unit = f'glfix-{kind}-{secrets.token_hex(8)}.scope'
        run = f'/run/user/{os.getuid()}'
        env = dict(PATH='/usr/bin', LC_ALL='C.UTF-8', XDG_RUNTIME_DIR=run, DBUS_SESSION_BUS_ADDRESS=f'unix:path={run}/bus')
        child = popen(command(kind, unit, seconds, C.WORK, (C.EVIDENCE, C.OUT)), stdin=sp.DEVNULL, env=env, cwd='/')
        rc = None
        try:
            rc = child.wait(timeout=seconds + STOP_S + 2)
        except sp.TimeoutExpired:
            pass                # A second time limit, in case the scope's own one did not work.
        finally:
            if child.poll() is None:
                child.kill()    # bwrap is the parent of the PID namespace. Everything in it dies too.
                child.wait(timeout=5)
        return rc == 0
    finally:
        os.close(lock)


def session(kind, seconds, C, run=sp.run, clock=time.monotonic):
    """Inside the scope. Run the fixed steps in order and stop at the first failure."""
    end = clock() + seconds
    for tool, *args in PROFILES[kind]['steps']:
        require((kind,), C.WORK)
        left = end - clock()
        need(left > 0, 'time limit')
        print(f'session {kind}: {tool} {args[0]}', flush=True)
        try:
            rc = run(['/usr/bin/python3', '-IB', str(GLFIX / 'tools' / tool), *args], stdin=sp.DEVNULL,
                     timeout=left).returncode
        except sp.TimeoutExpired:
            rc = 'time limit'
        need(rc == 0, f'{tool} {args[0]} failed ({rc}). Later steps were not started')
    require((kind,), C.WORK)
    need(clock() < end, 'time limit')


def inside(kind, seconds, C):
    """One persistent directory also locks the worker side if its outside caller disappears."""
    p = PROFILES[kind]
    need(p['least'] <= seconds <= p['seconds'], 'unexpected duration')
    require((kind,), C.WORK)
    fd = os.open(C.EVIDENCE, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            need(False, 'another worker is still running')
        def run_checked(argv, **kwargs):
            if p['light']:
                ok, why = C.light_ok()
                need(ok, why)
            else:
                blocked, why = C.blocked_now()
                need(not blocked, why)
            why = C.pause_reason(C.sense(), '', 'build')
            need(not why, why)
            return sp.run(argv, **kwargs)
        session(kind, seconds, C, run=run_checked)
        need(window_left(json.loads(C.WINDOWS.read_text()), p['light'], dt.datetime.now()) > 0, 'window ended')
    finally:
        os.close(fd)


def main(argv):
    os.umask(0o077)
    if len(argv) == 3 and argv[0] == '_session' and argv[1] in PROFILES and argv[2].isdecimal():
        inside(argv[1], int(argv[2]), tools())
        return 0
    if len(argv) != 2 or argv[0] not in ('run', 'plan') or argv[1] not in PROFILES:
        print(__doc__, file=sys.stderr)
        return 2
    C, kind = tools(), argv[1]
    if argv[0] == 'plan':
        cmd = command(kind, f'glfix-{kind}-{"0" * 16}.scope', PROFILES[kind]['seconds'], C.WORK, (C.EVIDENCE, C.OUT))
        print(json.dumps(dict(limits=PROFILES[kind], command=cmd), indent=1))
        return 0
    ok = enter(kind, C)
    print(f'session {kind}: ' + ('done' if ok else 'stopped or failed. See evidence/'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
