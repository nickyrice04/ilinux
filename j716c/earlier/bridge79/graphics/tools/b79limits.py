#!/usr/bin/env python3
"""Containment and resource limits of the build 79 graphics runner (summit/bridge79/graphics, tools/b79limits.py).

Standard library only; nothing runs at import. See limits/AUDIT.md.

Containment. `qual.py gpu` runs the whole GPU runner and all its descendants in a transient systemd user scope with
cgroup v2 caps: MemoryMax, MemorySwapMax=0, TasksMax, RuntimeMaxSec, and OOMPolicy=kill (memory.oom.group: an OOM
inside the scope ends the scope, nothing else; no OOM score is changed). A direct `qual.py gpu ...` starts its own
scope (run_scoped); the runner inside verifies the scope from cgroupfs and systemd (contain_inner) before it opens
any device or takes the shared lease, and refuses (exit 2) when any check fails. GPU trials and the shared lease are
also gated in the lab harness (install). `plan`, `cpu`, `d14-guard`, `compare`, `ref58` and probe.py never start a
scope.

Run-time limits (install): sized private tmpfs in the sandbox, a per-file write limit, bounded captures and reads,
bounded kernel-journal handling, a scope guard that stops a step before the cgroup limit, and a preflight of evidence
space and available memory.

Every host access goes through HOST so the tests can replace it.
"""
import collections, ctypes, json, math, os, re, resource, selectors, shutil, signal, stat, struct, \
    subprocess as sp, sys, threading, time, zlib
from pathlib import Path

KiB, MiB, GiB = 1 << 10, 1 << 20, 1 << 30

LIMITS = {
    # private bwrap tmpfs mounts; without --size each may grow to half of RAM (62 GiB here) and there is no swap
    'tmpfs': {'/tmp': 1 * GiB, '/run': 256 * MiB, '/home': 16 * MiB, '/var': 16 * MiB},
    'tmpfs_other': 64 * MiB,    # any other --tmpfs the sandbox may add later
    'fsize': 64 * MiB,          # largest file a sandboxed client may write (7x the largest saved: 9.1 MB stdout)
    'capture': 4 * MiB,         # pipe capture per stream of a helper command (probe, tso-probe, systemctl)
    'text_head': 8 * MiB,       # evidence text read back by an evaluator: first part ...
    'text_tail': 8 * MiB,       # ... and last part
    'journal_lines': 200_000,   # newest kernel journal lines kept by one snapshot
    'journal_bytes': 16 * MiB,  # bound total input as well as the length of any one line
    'line_bytes': 64 * KiB,     # longest journal line kept
    'watch_keep': 1000,         # KernelWatch records kept per plan (stop lines get their own budget)
    'png_bytes': 64 * MiB,      # largest PNG file and largest decoded image
    'mem_floor': 12 * GiB,      # system MemAvailable below this stops the step (any cause) and blocks the next one
    'evidence_free': 8 * GiB,   # free space needed on the evidence file system (a saved smoke run is 43 MB)
    'shm_own': 64 * MiB,        # our own b79g-* scratch left in /dev/shm
    'guard_frac': 0.9,          # the guard stops a step at this fraction of the scope's memory and task caps
    'hz': 5,                    # guard checks per second
}

# Scope caps per plan (limits/caps.json has the derivation from saved data). Memory includes GPU buffers: DRM GEM
# shmem pages are charged to the memory cgroup of the allocating process.
CAPS = {
    's2-d14': {'memory_max': 2 * GiB, 'tasks_max': 256},
    'smoke': {'memory_max': 8 * GiB, 'tasks_max': 1024},
    'full': {'memory_max': 12 * GiB, 'tasks_max': 1024},
}
# Time. RuntimeMaxSec = min(design worst case of the plan, slot + TAIL_S[plan]), per run in plan_caps(). s2-d14 has no
# tail: paired.py gives it a 56 s slot and kills the entry process at 60 s, so its scope ends inside the slot.
# TimeoutStopSec=STOP_S: SIGTERM to every process of the scope at RuntimeMaxSec, SIGKILL STOP_S later.
TAIL_S = {'s2-d14': 0, 'smoke': 60, 'full': 60}
WAIT_S = 30             # wait_ready per GPU step
SNAPSHOT_S = 60         # two kernel snapshots around the plan
STOP_S = 2              # TimeoutStopSec of the scope
OUTER_GRACE_S = 1       # the entry process kills its own scope this long after RuntimeMaxSec + STOP_S
CTL_S = 3               # timeout of every systemctl call
FRESH_S = 30            # the runner's scope must have become active at most this long before the runner checks it
DEFAULT_SLICE = 'b79g.slice'    # own slice: its hierarchical memory.events count only the OOM kills of these scopes
PARENT_MIN = {'memory_max': 256 * MiB, 'pids_max': 16}     # the entry process's own cgroup must allow at least this
INHERITED = {'AS': 64 * GiB, 'DATA': 64 * GiB, 'CPU': None, 'NPROC': 4096, 'NOFILE': 1024}   # rlimit floors (warn)
UNIT_RX = re.compile(r'^b79g-[0-9a-z]+-(s2-d14|smoke|full)-\d{8}-\d{6}-p\d+\.scope$')
STAMP_RX = re.compile(r'^\d{8}-\d{6}$')
SLICE_RX = re.compile(r'^[A-Za-z0-9_.-]+\.slice$')
SHOW = ('ActiveState', 'RuntimeMaxUSec', 'TimeoutStopUSec', 'OOMPolicy', 'CollectMode', 'MemoryMax', 'MemorySwapMax',
        'TasksMax', 'ActiveEnterTimestampMonotonic')
ACTIVE = ('active', 'activating', 'deactivating', 'reloading', 'refreshing')
RLIMITS = ('AS', 'DATA', 'CPU', 'NPROC', 'NOFILE', 'FSIZE', 'MEMLOCK', 'STACK', 'CORE')

PR_SET_PDEATHSIG = 1
_LIBC = None
CONTAINED = None        # set by contain_inner() once the scope is verified; read by the gates and the guard
ENDED = None            # set by the entry process when the scope ended the runner; recorded in the verdict only


class ContainmentError(Exception):
    """Containment could not be established or verified. Deliberately not a RuntimeError (the lock-busy path)."""


class _Terminated(BaseException):
    """SIGTERM reached the entry process while it waited for its scope."""


class Host:
    """Every host access of this module. The tests replace HOST with mocks."""
    cg_root = '/sys/fs/cgroup'
    proc_cgroup = '/proc/self/cgroup'
    proc_swaps = '/proc/swaps'
    meminfo = '/proc/meminfo'
    shm = '/dev/shm'
    systemd_run = '/usr/bin/systemd-run'
    systemctl = '/usr/bin/systemctl'

    def __init__(self):
        self.environ = os.environ
        self.python = sys.executable

    def now(self):
        return time.time()

    def mono(self):
        return time.monotonic()

    def sleep(self, s):
        time.sleep(s)

    def pid(self):
        return os.getpid()

    def ppid(self):
        return os.getppid()

    def set_pdeathsig(self, sig):
        if _libc().prctl(PR_SET_PDEATHSIG, int(sig), 0, 0, 0) != 0:
            raise ContainmentError('prctl(PR_SET_PDEATHSIG) failed')

    def rlimits(self):
        return {n: resource.getrlimit(getattr(resource, 'RLIMIT_' + n)) for n in RLIMITS
                if hasattr(resource, 'RLIMIT_' + n)}

    def on_signal(self, sig, handler):
        return signal.signal(sig, handler)

    def die(self, sig):
        """End this process by `sig` with the default action, as if no handler had been installed."""
        signal.signal(sig, signal.SIG_DFL)
        os.kill(os.getpid(), sig)
        time.sleep(1)
        os._exit(128 + sig)

    def statvfs(self, p):
        return os.statvfs(p)

    def popen(self, *a, **kw):
        return sp.Popen(*a, **kw)

    def spawn(self, argv, env):
        """The scoped runner: stdin, stdout and stderr are inherited, so its output streams as before."""
        return sp.Popen(argv, env=env)

    def run(self, argv, timeout=CTL_S):
        """Short CLI call (systemctl). Returns (rc or None, stdout text, stderr text)."""
        r = bounded_run(argv, timeout=timeout, cap=256 * KiB)
        return (r['rc'] if r['status'] == 'ok' else None, r['stdout'].decode('utf-8', 'replace'),
                r['stderr'].decode('utf-8', 'replace'))


HOST = Host()


def _libc():
    global _LIBC
    if _LIBC is None:
        _LIBC = ctypes.CDLL(None, use_errno=True)
    return _LIBC


def _read(path, limit=1 << 20):
    with open(path, 'rb') as f:
        return f.read(limit).decode('utf-8', 'replace')


# ------------------------------------------------------------------------------------------- caps and scope
def design_worst(plan, steps, tail=0):
    """Longest a plan may legitimately take when every step runs to its timeout after the longest readiness wait."""
    return sum(int(steps[s]['timeout']) + (WAIT_S if steps[s].get('gpu') else 0) for s in plan) + SNAPSHOT_S + tail


def plan_caps(subset, plan, steps, need, until, now=None):
    base = CAPS.get(subset)
    if not base:
        raise ContainmentError(f'no caps for plan {subset}')
    now = HOST.now() if now is None else now
    tail = TAIL_S[subset]
    worst = design_worst(plan, steps, tail)
    runtime = int(min(worst, max(0, until - now) + tail))
    if runtime < need:
        raise ContainmentError(f'runtime cap {runtime} s is below the plan bound {need} s')
    return {'subset': subset, 'memory_max': int(base['memory_max']), 'swap_max': 0, 'tasks_max': int(base['tasks_max']),
            'runtime_s': runtime, 'stop_s': STOP_S, 'tail_s': tail, 'need_s': int(need), 'design_worst_s': worst,
            'oom_policy': 'kill'}


def unit_name(build, subset, stamp, pid):
    """The scope of one entry process: the run's stamp plus the entry process's pid, so no two runs share a name."""
    u = f'b79g-{build}-{subset}-{stamp}-p{pid}.scope'
    if not UNIT_RX.match(u):
        raise ContainmentError(f'invalid scope name {u!r}')
    return u


def slice_from_env():
    s = HOST.environ.get('B79G_SLICE')
    if s and not SLICE_RX.match(s):
        raise ContainmentError(f'invalid B79G_SLICE {s!r}')
    return s or DEFAULT_SLICE


def scope_argv(unit, caps, inner, slice_=DEFAULT_SLICE):
    """systemd-run in scope mode: it registers the scope with its own pid and then execs the runner in place, so the
    runner is the first process of the scope and every descendant stays in it. --collect: the unit is unloaded when
    it ends, failed or not, so nothing of a run outlives it. No OOMScoreAdjust."""
    return [HOST.systemd_run, '--user', '--scope', '--quiet', '--collect', f'--unit={unit}', f'--slice={slice_}',
            '--description=bridge79 graphics GPU runner',
            '-p', f'MemoryMax={caps["memory_max"]}', '-p', 'MemorySwapMax=0', '-p', f'TasksMax={caps["tasks_max"]}',
            '-p', f'RuntimeMaxSec={caps["runtime_s"]}', '-p', f'TimeoutStopSec={caps.get("stop_s", STOP_S)}',
            '-p', 'OOMPolicy=kill', '--', *inner]


def entry_path(evid, unit):
    return Path(evid) / '.entry' / f'{unit}.json'


def _entry_dir(path):
    parent = Path(path).parent
    info = parent.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022
            or parent.resolve(strict=True) != parent.absolute()):
        raise OSError('unexpected entry directory')
    return parent


def _unlink_same(path, before):
    try:
        if os.path.samestat(path.lstat(), before):
            path.unlink()
    except FileNotFoundError:
        pass


def write_entry(path, data):
    """Publish a complete record without replacing a file left by another run."""
    path = Path(path)
    _entry_dir(path)
    tmp = path.with_name(path.name + '.tmp')
    payload = json.dumps(data, indent=1, sort_keys=True, default=str).encode('utf-8')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    own = os.fstat(fd)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(payload)
        if not os.path.samestat(own, tmp.lstat()):
            raise OSError('entry temporary changed')
        os.link(tmp, path, follow_symlinks=False)
    finally:
        _unlink_same(tmp, own)


def _entry_snapshot(path):
    try:
        path = Path(path)
        _entry_dir(path)
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or info.st_mode & 0o022 or not 0 < info.st_size <= 131072):
            return None, None
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
            if not os.path.samestat(os.fstat(f.fileno()), info):
                return None, None
            raw = f.read(info.st_size + 1)
            if len(raw) != info.st_size or os.fstat(f.fileno()).st_ctime_ns != info.st_ctime_ns:
                return None, None
        d = json.loads(raw)
        if isinstance(d, dict):
            return d, info
    except (OSError, ValueError, RecursionError):
        pass
    return None, None


def read_entry(path):
    return _entry_snapshot(path)[0]


UNITS = {'us': 1e-6, 'usec': 1e-6, 'ms': 1e-3, 'msec': 1e-3, 's': 1, 'sec': 1, 'm': 60, 'min': 60, 'h': 3600,
         'hr': 3600, 'd': 86400, 'w': 604800, 'month': 2629800, 'M': 2629800, 'y': 31557600}


def parse_timespan(text):
    """systemd's time span text ('4min 50s', '500ms', 'infinity', or bare microseconds) in seconds; None for
    infinity or anything unparsable."""
    t = (text or '').strip()
    if not t or t == 'infinity':
        return None
    if t.isdigit():
        return int(t) / 1e6
    parts = re.findall(r'(\d+(?:\.\d+)?)\s*([A-Za-z]+)', t)
    if not parts or re.sub(r'(\d+(?:\.\d+)?)\s*([A-Za-z]+)', '', t).strip():
        return None
    total = 0.0
    for n, u in parts:
        if u not in UNITS:
            return None
        total += float(n) * UNITS[u]
    return total


def parse_show(text):
    out = {}
    for line in text.splitlines():
        k, sep, v = line.partition('=')
        if sep:
            out[k.strip()] = v.strip()
    return out


def self_cgroup():
    lines = [l for l in _read(HOST.proc_cgroup).splitlines() if l.strip()]
    if len(lines) != 1 or not lines[0].startswith('0::/'):
        raise ContainmentError('not a pure cgroup v2 process (/proc/self/cgroup)')
    return lines[0][3:]


def cg_file(path, name):
    return os.path.join(HOST.cg_root, path.lstrip('/'), name)


def _limit(text):
    t = text.strip()
    return math.inf if t == 'max' else int(t)


def effective(path, name):
    """The tightest value of a cgroup limit file along the path to the root (what the kernel enforces)."""
    vals, p = [], path
    while True:
        f = cg_file(p, name)
        if os.path.exists(f):
            vals.append(_limit(_read(f)))
        if p in ('/', ''):
            break
        p = os.path.dirname(p)
    return min(vals) if vals else None


def _events(path, name):
    """A flat-keyed cgroup file (memory.events, pids.events, memory.stat) as {key: int}; None when unreadable."""
    try:
        text = _read(cg_file(path, name)).strip()
    except OSError:
        return None
    out = {}
    for line in text.splitlines():
        f = line.split()
        if len(f) != 2 or f[0] in out or not re.fullmatch('[0-9]{1,20}', f[1]):
            return None
        out[f[0]] = int(f[1])
    return out


def _int_or_inf(v):
    if v in (None, ''):
        return None
    return math.inf if v == 'infinity' else int(v) if v.isdigit() else None


def verify(unit, caps):
    """Explicit checks of the running scope. Reads cgroupfs and one `systemctl --user show`; opens no device."""
    checks = []

    def chk(name, ok, got, want):
        checks.append({'check': name, 'ok': bool(ok), 'got': 'max' if got is math.inf else got, 'want': want})
    path = None
    try:
        path = self_cgroup()
        leaf = os.path.basename(path)
        chk('scope unit', leaf == unit, leaf, unit)
        procs = sorted(int(x) for x in _read(cg_file(path, 'cgroup.procs')).split())
        chk('runner alone in the scope', procs == [HOST.pid()], procs, [HOST.pid()])
        ctrl = _read(cg_file(path, 'cgroup.controllers')).split()
        chk('memory and pids controllers', {'memory', 'pids'} <= set(ctrl), ctrl, ['memory', 'pids'])
        mem = effective(path, 'memory.max')
        chk('memory.max', mem is not None and mem <= caps['memory_max'], mem, f'<= {caps["memory_max"]}')
        swp = effective(path, 'memory.swap.max')
        chk('memory.swap.max', swp == 0, swp, 0)
        pids = effective(path, 'pids.max')
        chk('pids.max', pids is not None and pids <= caps['tasks_max'], pids, f'<= {caps["tasks_max"]}')
        grp = _read(cg_file(path, 'memory.oom.group')).strip()
        chk('memory.oom.group', grp == '1', grp, '1')
    except (OSError, ValueError, ContainmentError) as e:
        chk('cgroup files', False, f'{type(e).__name__}: {e}'[:200], 'readable cgroup v2 scope')
    rc, out, err = HOST.run([HOST.systemctl, '--user', 'show', '-p', ','.join(SHOW), unit])
    props = parse_show(out) if rc == 0 else {}
    chk('systemd show', rc == 0, rc if rc == 0 else f'{rc}: {err.strip()[:160]}', 0)
    chk('systemd ActiveState', props.get('ActiveState') == 'active', props.get('ActiveState'), 'active')
    rt = parse_timespan(props.get('RuntimeMaxUSec'))
    chk('systemd RuntimeMaxSec', rt is not None and caps['need_s'] <= rt <= caps['runtime_s'] + 5,
        props.get('RuntimeMaxUSec'), f'{caps["need_s"]}..{caps["runtime_s"] + 5} s')
    stop = parse_timespan(props.get('TimeoutStopUSec'))
    chk('systemd TimeoutStopSec', stop is not None and stop <= caps.get('stop_s', STOP_S), props.get('TimeoutStopUSec'),
        f'<= {caps.get("stop_s", STOP_S)} s')
    chk('systemd OOMPolicy', props.get('OOMPolicy') == 'kill', props.get('OOMPolicy'), 'kill')
    chk('systemd CollectMode', props.get('CollectMode') == 'inactive-or-failed', props.get('CollectMode'),
        'inactive-or-failed')
    m = _int_or_inf(props.get('MemoryMax'))
    chk('systemd MemoryMax', m is not None and m <= caps['memory_max'], props.get('MemoryMax'),
        f'<= {caps["memory_max"]}')
    chk('systemd MemorySwapMax', props.get('MemorySwapMax') == '0', props.get('MemorySwapMax'), '0')
    t = _int_or_inf(props.get('TasksMax'))
    chk('systemd TasksMax', t is not None and t <= caps['tasks_max'], props.get('TasksMax'), f'<= {caps["tasks_max"]}')
    enter = props.get('ActiveEnterTimestampMonotonic') or ''
    age = HOST.mono() - int(enter) / 1e6 if enter.isdigit() and int(enter) > 0 else None
    chk('scope is new', age is not None and -1 <= age <= FRESH_S, None if age is None else round(age, 2),
        f'activated 0..{FRESH_S} s ago')
    bad = [c for c in checks if not c['ok']]
    return {'ok': not bad, 'cgroup': path, 'checks': checks,
            'ends_mono': int(enter) / 1e6 + rt if age is not None and rt is not None else None,
            'problems': [f'{c["check"]}: got {c["got"]}, want {c["want"]}' for c in bad]}


def observe(path):
    """Usage counters of a cgroup (memory.peak and pids.peak need Linux 5.19 and 6.12; absent ones are None)."""
    def num(n):
        try:
            v = _read(cg_file(path, n)).strip()
        except OSError:
            return None
        return int(v) if re.fullmatch('[0-9]{1,20}', v) else None
    st = _events(path, 'memory.stat') or {}
    cur = num('memory.current')
    # what reclaim cannot free without swap: everything but clean and dirty file cache (tmpfs/shmem stays)
    held = None if cur is None else cur - max(0, st.get('file', 0) - st.get('shmem', 0))
    return {'memory_current': cur, 'memory_held': held, 'memory_peak': num('memory.peak'),
            'memory_stat': {k: st[k] for k in ('anon', 'file', 'shmem', 'kernel') if k in st} or None,
            'memory_events': _events(path, 'memory.events'), 'swap_current': num('memory.swap.current'),
            'pids_current': num('pids.current'), 'pids_peak': num('pids.peak'),
            'pids_events': _events(path, 'pids.events')}


def observation_problem(obs, caps):
    """Check the kernel counters even if the client exited normally between samples."""
    if type(obs) is not dict:
        return 'missing resource observation'
    for field, ceiling in (('memory', 'memory_max'), ('pids', 'tasks_max')):
        now, peak = obs.get(field + '_current'), obs.get(field + '_peak')
        if type(now) is not int or type(peak) is not int or not 0 < now <= peak <= caps[ceiling]:
            return 'invalid ' + field + ' counters'
    if type(obs.get('swap_current')) is not int or obs['swap_current'] != 0:
        return 'invalid swap counter'
    for group, keys in (('memory_events', ('high', 'max', 'oom', 'oom_kill', 'oom_group_kill')),
                        ('pids_events', ('max',))):
        events = obs.get(group)
        if type(events) is not dict or any(type(events.get(k)) is not int or events[k] != 0 for k in keys):
            return 'missing or nonzero ' + group
    return None


def _parent_info(env):
    try:
        text = env.get('B79G_PARENT') or 'null'
        return json.loads(text) if len(text) <= 64 * KiB else None
    except ValueError:
        return None


def contain_inner(unit, build, subset, plan, steps, need, until, evid):
    """In the scoped runner, before any device or the lease: validate what the entry process passed, compute the caps
    independently, verify the scope, tie the runner's life to the entry process, and record the result in the entry
    file. Returns {'ok', 'problems', ...}."""
    global CONTAINED
    env = HOST.environ
    problems, entry, stamp, outer = [], None, env.get('B79G_STAMP', ''), env.get('B79G_OUTER_PID', '')
    res = {'cgroup': None, 'checks': []}
    caps = None
    try:
        if not STAMP_RX.match(stamp):
            raise ContainmentError(f'invalid B79G_STAMP {stamp!r}')
        if not outer.isdigit() or int(outer) != HOST.ppid():
            raise ContainmentError('B79G_OUTER_PID is not the parent of this runner')
        want = unit_name(build, subset, stamp, int(outer))
        if unit != want:
            raise ContainmentError(f'B79G_SCOPE {unit!r} is not {want!r}')
        entry = entry_path(evid, unit)
        if env.get('B79G_ENTRY') != str(entry):
            entry = None
            raise ContainmentError('B79G_ENTRY is not the entry file of this scope')
        caps = plan_caps(subset, plan, steps, need, until)
        res = verify(unit, caps)
        problems = res['problems']
        if not problems:
            HOST.set_pdeathsig(signal.SIGKILL)      # the runner, and with it its sandboxes, end with the entry process
            if HOST.ppid() != int(outer):
                problems = ['the entry process ended during the containment step']
    except ContainmentError as e:
        problems = [str(e)]
    state = {'state': 'refused' if problems else 'contained', 'unit': unit, 'stamp': stamp, 'pid': HOST.pid(),
             'outer_pid': int(outer) if outer.isdigit() else None, 'cgroup': res['cgroup'], 'caps': caps,
             'checks': res['checks'], 'problems': problems, 'ends_mono': res.get('ends_mono'),
             'parent_process': _parent_info(env),
             'started': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(HOST.now()))}
    if not problems:
        state['start'] = observe(res['cgroup'])
        state['slice_events'] = _events(os.path.dirname(res['cgroup']), 'memory.events')
        problem = observation_problem(state['start'], caps)
        if problem:
            problems = [problem]
            state.update(state='refused', problems=problems)
    if entry is not None:
        try:
            write_entry(entry, state)
        except OSError as e:
            problems = problems + [f'entry file: {type(e).__name__}']
            state.update(state='refused', problems=problems)
    if not problems:
        CONTAINED = dict(state)
    return dict(state, ok=not problems)


def observe_end():
    if CONTAINED and CONTAINED.get('cgroup'):
        CONTAINED['end'] = observe(CONTAINED['cgroup'])
        problem = observation_problem(CONTAINED['end'], CONTAINED['caps'])
        if not problem and any(CONTAINED['end'][k] < CONTAINED['start'][k] for k in ('memory_peak', 'pids_peak')):
            problem = 'resource peaks reset'
        if problem:
            CONTAINED['problems'].append(problem)
    return CONTAINED


def record():
    """What the verdict says about containment: the verified scope (runner), how the scope ended the runner (entry
    process), or None (cpu, compare: no scope)."""
    return CONTAINED if CONTAINED is not None else ENDED


def scope_left(margin=0.0):
    """Seconds until RuntimeMaxSec ends the verified scope (None outside a scope)."""
    if not CONTAINED or CONTAINED.get('ends_mono') is None:
        return None
    return CONTAINED['ends_mono'] - HOST.mono() - margin


def snapshot_timeout(default=30):
    """A kernel journal read never runs into the scope's end: S7 then reports a short read instead of being killed."""
    left = scope_left(2)
    return default if left is None else max(0.5, min(default, left))


# ------------------------------------------------------------------------------------------- entry side
def parent_check():
    """The entry process stays outside the scope (it starts no GPU work). What bounds it: its own cgroup (it must
    allow the entry side to run, and must not be a b79g scope: no nested runs) and its rlimits, which the runner and
    every GPU client inherit. Problems refuse; warnings are recorded with the run."""
    out = {'problems': [], 'warnings': []}
    try:
        path = self_cgroup()
        out['cgroup'] = path
        if os.path.basename(path).startswith('b79g-'):
            out['problems'].append(f'the entry process is itself in {os.path.basename(path)} (nested gpu run)')
        for key, name in (('memory_max', 'memory.max'), ('swap_max', 'memory.swap.max'), ('pids_max', 'pids.max')):
            v = effective(path, name)
            out[key] = 'max' if v is math.inf else v
        for key, floor in PARENT_MIN.items():
            if isinstance(out.get(key), int) and out[key] < floor:
                out['problems'].append(f'the entry process cgroup allows {key} {out[key]}, below {floor}')
    except (OSError, ValueError, ContainmentError) as e:
        out['problems'].append(f'entry process cgroup: {type(e).__name__}: {e}'[:200])
    rl = {n: ['max' if x == resource.RLIM_INFINITY else x for x in v] for n, v in HOST.rlimits().items()}
    out['rlimits'] = rl
    for n, floor in INHERITED.items():
        soft = rl.get(n, ['max'])[0]
        if soft != 'max' and (floor is None or soft < floor):
            out['warnings'].append(f'RLIMIT_{n} {soft} of the entry process is inherited by the runner and GPU clients')
    return out


def existing_units():
    """b79g units the user manager knows now: {name: {'load', 'active', 'sub'}}, or {'error': ...}."""
    rc, out, err = HOST.run([HOST.systemctl, '--user', 'list-units', '--all', '--plain', '--no-legend', '--no-pager',
                             'b79g-*'])
    if rc != 0:
        return {'error': f'systemctl list-units: {rc}: {err.strip()[:160]}'}
    units = {}
    for line in out.splitlines():
        f = line.split(None, 4)
        if len(f) >= 4 and f[0].startswith('b79g-'):
            units[f[0]] = {'load': f[1], 'active': f[2], 'sub': f[3]}
    return {'units': units}


def before_scope(unit):
    """Entry side, before systemd-run. Returns (None, parent) when clear; else (refusal or not-ready dict, parent).
    A unit of this name must not exist (it is never touched); another active b79g scope (a run in progress or the
    survivors of one) means not ready; the entry process must pass parent_check()."""
    par = parent_check()
    if par['problems']:
        return {'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + '; '.join(par['problems']),
                'unit': unit}, par
    have = existing_units()
    if 'error' in have:
        return {'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + have['error'], 'unit': unit}, par
    if unit in have['units']:
        return {'verdict': 'refused', 'exit': 2, 'error': f'containment: unit {unit} already exists '
                f'({have["units"][unit]["active"]}); it was not touched', 'unit': unit}, par
    busy = sorted(u for u, s in have['units'].items() if u.endswith('.scope') and s['active'] in ACTIVE)
    if busy:
        return {'verdict': 'not-ready', 'exit': 6, 'error': 'contained GPU run still active: ' + ', '.join(busy[:4]),
                'unit': unit}, par
    return None, par


def _oom_count(ev):
    return (ev or {}).get('oom_kill', 0) + (ev or {}).get('oom_group_kill', 0)


def oom_evidence(ent, last):
    """With --collect the unit, its Result and its cgroup may be gone by the time the entry process looks. An OOM
    kill still shows in the scope's own memory.events (polled while it ran) or in its slice's hierarchical
    memory.events (counted since the runner's containment step)."""
    if last is not None and _oom_count(last) > _oom_count((ent.get('start') or {}).get('memory_events')):
        return True
    if ent.get('slice_events') is not None and ent.get('cgroup'):
        now = _events(os.path.dirname(ent['cgroup']), 'memory.events')
        if now is not None and _oom_count(now) > _oom_count(ent['slice_events']):
            return True
    return False


def classify_end(rc, result, wall_s, runtime_s, outer_killed, oom=False):
    """Why a scope ended a runner that did not exit by itself: 'memory', 'timeout' or 'killed'."""
    if result == 'oom-kill' or oom:
        return 'memory'
    if result == 'timeout' or outer_killed or (rc is not None and rc < 0 and wall_s >= runtime_s - 1):
        return 'timeout'
    return 'killed'


def run_scoped(unit, caps, inner, entry, stamp, slice_=DEFAULT_SLICE, parent=None):
    """The entry side of `qual.py gpu`: start the runner in its scope, wait, and say how it ended. Never raises for
    scope trouble. state: 'not-established' (no scope or no runner in it), 'refused' (the runner's checks failed; it
    printed its refusal), 'runner-exited' (it stopped before its containment step with exit 2 or 6 and printed why:
    slot, pins, entry file), 'finished' (it exited by itself), or 'killed' (the scope or this process ended it).
    systemd-run exits 1 on its own errors and never 2 or 6.

    Only this run's unit is ever signalled or queried, and only once the runner, this process's own child, has
    written the entry file naming that unit and its pid. SIGTERM to this process ends its own scope and then this
    process (default action). A SIGKILL to it ends the runner by PR_SET_PDEATHSIG, and the runner's sandboxes with it
    (bwrap --die-with-parent); RuntimeMaxSec + TimeoutStopSec bound anything else."""
    entry = Path(entry)
    env = dict(HOST.environ, B79G_SCOPE=unit, B79G_STAMP=stamp, B79G_ENTRY=str(entry), B79G_OUTER_PID=str(HOST.pid()),
               B79G_CAPS=json.dumps(caps, sort_keys=True), B79G_PARENT=json.dumps(parent, sort_keys=True, default=str))
    argv = scope_argv(unit, caps, inner, slice_ or DEFAULT_SLICE)
    out = {'unit': unit, 'caps': caps, 'argv': argv, 'outer_killed': False, 'result': None, 'reason': None,
           'signalled': []}
    try:
        entry.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _entry_dir(entry)
        if os.path.lexists(entry) or os.path.lexists(entry.with_name(entry.name + '.tmp')):
            raise FileExistsError('existing scope entry')
    except OSError as e:
        return dict(out, state='not-established', rc=None, entry=None, wall_s=0.0,
                    error=f'no private handshake available: {type(e).__name__}')
    t0 = HOST.mono()
    try:
        proc = HOST.spawn(argv, env)
    except OSError as e:
        return dict(out, state='not-established', rc=None, entry=None, wall_s=0.0,
                    error=f'systemd-run could not start: {type(e).__name__}: {e}'[:300])

    def ours(clean=False):
        ent, info = _entry_snapshot(entry)
        if not (ent and ent.get('unit') == unit and ent.get('pid') == proc.pid
                and ent.get('stamp') == stamp and ent.get('outer_pid') == HOST.pid()):
            return None
        if clean:
            try:
                _unlink_same(entry, info)
            except OSError:
                pass
        return ent

    def end_own():
        if ours():
            HOST.run([HOST.systemctl, '--user', 'kill', '--signal=SIGKILL', unit])
            out['signalled'].append(unit)
        if proc.poll() is None:
            proc.kill()                             # this process's own child: the runner (or systemd-run before exec)
        t1 = HOST.mono()
        while proc.poll() is None and HOST.mono() - t1 < 1:
            HOST.sleep(0.05)

    def on_term(signum, frame):
        raise _Terminated()
    old = HOST.on_signal(signal.SIGTERM, on_term)
    limit = caps['runtime_s'] + caps.get('stop_s', STOP_S) + OUTER_GRACE_S
    known, last = None, None
    try:
        try:
            while proc.poll() is None:
                if known is None:
                    known = ours()
                if known and known.get('cgroup'):
                    last = _events(known['cgroup'], 'memory.events') or last
                if HOST.mono() - t0 > limit:
                    out['outer_killed'] = True
                    end_own()
                    break
                HOST.sleep(0.2)
        except KeyboardInterrupt:           # the runner is in the same process group and got the same SIGINT
            t1 = HOST.mono()
            while proc.poll() is None and HOST.mono() - t1 < 3:
                HOST.sleep(0.2)
            if proc.poll() is None:
                end_own()
            ours(clean=True)
            raise
        except _Terminated:
            end_own()
            ours(clean=True)
            HOST.die(signal.SIGTERM)
            raise
    finally:
        HOST.on_signal(signal.SIGTERM, old if old is not None else signal.SIG_DFL)
    rc = proc.poll()
    wall = round(HOST.mono() - t0, 2)
    ent = ours(clean=True)
    mine = ent is not None
    if mine:
        src, sout, _ = HOST.run([HOST.systemctl, '--user', 'show', '-p', 'Result,ActiveState,LoadState', unit])
        show = parse_show(sout) if src == 0 else {}
        out['result'] = show.get('Result') if show.get('LoadState') == 'loaded' else None   # gone after --collect
    out.update(rc=rc, entry=ent, wall_s=wall)
    if ent is None:
        if rc in (2, 6) and not out['outer_killed']:
            return dict(out, state='runner-exited')
        return dict(out, state='not-established',
                    error=f'no runner reached the scope (systemd-run exit {rc}; see its message on stderr)')
    if ent.get('state') != 'contained':
        return dict(out, state='refused')
    if rc is not None and rc >= 0 and not out['outer_killed'] and out['result'] in (None, '', 'success'):
        return dict(out, state='finished')
    return dict(out, state='killed', reason=classify_end(rc, out['result'], wall, caps['runtime_s'],
                                                          out['outer_killed'], oom_evidence(ent, last)))


# ------------------------------------------------------------------------------------------- child processes
def child_limits(*, fsize=None, pdeathsig=signal.SIGKILL, core=0):
    """preexec_fn for Popen: no core files, a per-file write limit (SIGXFSZ; subprocess restores its default before
    exec), and a parent-death signal (it follows the forking thread). No OOM score change."""
    libc = _libc() if pdeathsig else None      # resolved before fork; no dlopen in the child
    parent = os.getpid()

    def pre():
        if core is not None:
            resource.setrlimit(resource.RLIMIT_CORE, (core, core))
        if fsize is not None:
            _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
            lim = fsize if hard == resource.RLIM_INFINITY else min(fsize, hard)
            resource.setrlimit(resource.RLIMIT_FSIZE, (lim, lim))
        if pdeathsig:
            libc.prctl(PR_SET_PDEATHSIG, int(pdeathsig), 0, 0, 0)
            if os.getppid() != parent:
                os._exit(127)
    return pre


def _exited(pid):
    """True once the child has exited, without reaping it (its pid and process group stay reserved)."""
    try:
        return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


def kill_group(pid, sig=signal.SIGKILL):
    try:
        os.killpg(pid, sig)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def bounded_run(argv, *, timeout, cap=None, env=None, cwd=None, preexec=None, grace=0.5,
                popen=None, exited=None, kill=None):
    """subprocess.run(stdout=PIPE, stderr=PIPE, timeout=...) with bounded memory and no hang. Keeps at most `cap`
    bytes per stream and stops the command when a stream exceeds it ('output-cap'). The command runs in its own
    session; at the end the whole session is killed, so a descendant that keeps a pipe open neither blocks the
    caller nor survives it ('held-open'). Never raises TimeoutExpired."""
    cap = LIMITS['capture'] if cap is None else cap
    popen = popen or HOST.popen
    exited = exited or _exited
    kill = kill or kill_group
    t0 = time.monotonic()
    p = popen(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, env=env, cwd=cwd, start_new_session=True,
              preexec_fn=preexec)
    keep = {p.stdout: bytearray(), p.stderr: bytearray()}
    seen = {p.stdout: 0, p.stderr: 0}
    sel = selectors.DefaultSelector()
    for f in keep:
        os.set_blocking(f.fileno(), False)
        sel.register(f, selectors.EVENT_READ)
    status, gone = 'ok', None
    try:
        while sel.get_map():
            now = time.monotonic()
            if now - t0 > timeout:
                status = 'timeout'
                break
            if gone is None and exited(p.pid):
                gone = now
            if gone is not None and now - gone > grace:
                status = 'held-open'
                break
            for key, _ in sel.select(0.05):
                f = key.fileobj
                try:
                    chunk = os.read(f.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    sel.unregister(f)
                    continue
                seen[f] += len(chunk)
                room = cap - len(keep[f])
                if room > 0:
                    keep[f] += chunk[:room]
                if seen[f] > cap:
                    status = 'output-cap'
            if status == 'output-cap':
                break
    finally:
        kill(p.pid)
        sel.close()
        p.stdout.close()
        p.stderr.close()
        p.wait()
    return {'status': status, 'rc': p.returncode, 'stdout': bytes(keep[p.stdout]), 'stderr': bytes(keep[p.stderr]),
            'stdout_bytes': seen[p.stdout], 'stderr_bytes': seen[p.stderr], 'wall_s': round(time.monotonic() - t0, 3)}


def iter_lines(f, max_line):
    """Lines of a binary stream, each at most max_line bytes; yields (line, truncated)."""
    while True:
        line = f.readline(max_line + 1)
        if not line:
            return
        if len(line) > max_line and not line.endswith(b'\n'):
            while True:                                   # drop the rest of an over-long line
                rest = f.readline(max_line + 1)
                if not rest or rest.endswith(b'\n'):
                    break
            yield line[:max_line], True
        else:
            yield line.rstrip(b'\n'), False


def stream_lines(argv, on_line, *, timeout, max_line=None, env=None, popen=None, kill=None):
    """Runs argv and hands each stdout line to on_line(bytes, truncated) without keeping the output."""
    max_line = LIMITS['line_bytes'] if max_line is None else max_line
    popen = popen or HOST.popen
    kill = kill or kill_group
    t0 = time.monotonic()
    p = popen(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL, env=env, start_new_session=True)
    timer = threading.Timer(timeout, kill, (p.pid,))
    timer.daemon = True
    timer.start()
    n = 0
    try:
        for line, cut in iter_lines(p.stdout, max_line):
            n += 1
            on_line(line, cut)
        # EOF can precede process exit. Let the producer report its actual exit status.
        try:
            p.wait(timeout=max(0.01, min(0.5, timeout - (time.monotonic() - t0))))
        except sp.TimeoutExpired:
            pass
    finally:
        timer.cancel()
        if p.poll() is None:
            kill(p.pid)
        p.stdout.close()
        p.wait()
    late = time.monotonic() - t0 >= timeout
    return {'status': 'timeout' if late else 'failed' if p.returncode else 'ok', 'rc': p.returncode, 'lines': n,
            'wall_s': round(time.monotonic() - t0, 3)}


# ------------------------------------------------------------------------------------------- files
def read_bounded(path, head=None, tail=None):
    """Text of a file, at most head + tail bytes of it. Returns (text, info); info['truncated'] says whether the
    middle was left out, which a caller must treat as a problem of its own."""
    head = LIMITS['text_head'] if head is None else head
    tail = LIMITS['text_tail'] if tail is None else tail
    with open(path, 'rb') as f:
        size = os.fstat(f.fileno()).st_size
        if size <= head + tail:
            data = f.read(head + tail)
            return data.decode('utf-8', 'replace'), {'bytes': size, 'truncated': False}
        a = f.read(head)
        f.seek(size - tail)
        b = f.read(tail)
    mark = f'\n[b79limits: {size - head - tail} bytes of {size} omitted]\n'
    return a.decode('utf-8', 'replace') + mark + b.decode('utf-8', 'replace'), {'bytes': size, 'truncated': True}


PNG_SIG = b'\x89PNG\r\n\x1a\n'


def png_check(path, max_bytes=None):
    """Refuses a PNG whose file, declared image, or inflated data exceed max_bytes, before anything is decoded."""
    max_bytes = LIMITS['png_bytes'] if max_bytes is None else max_bytes
    size = os.stat(path).st_size
    if size > max_bytes:
        raise ValueError(f'png file of {size} bytes exceeds {max_bytes}')
    with open(path, 'rb') as f:
        data = f.read(max_bytes + 1)
    if data[:8] != PNG_SIG:
        raise ValueError('not png')
    pos, expect, produced, z, dims = 8, None, 0, zlib.decompressobj(), None
    while pos + 8 <= len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body[:13])
            ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype, 4)
            row = (w * ch * depth + 7) // 8
            decoded = w * h * max(ch, 4) * max(1, depth // 8)
            if not w or not h or decoded > max_bytes:
                raise ValueError(f'png {w}x{h} decodes to {decoded} bytes, more than {max_bytes}')
            expect = (row + 1) * h * (2 if inter else 1)
            dims = (w, h)
        elif kind == b'IDAT':
            if expect is None:
                raise ValueError('png data before its header')
            produced += len(z.decompress(body, expect + 1 - produced))
            if produced > expect or z.unconsumed_tail:
                raise ValueError(f'png data inflates beyond the {expect} bytes its header declares')
        elif kind == b'IEND':
            break
        pos += 12 + n
    if dims is None:
        raise ValueError('png without header')
    return {'w': dims[0], 'h': dims[1], 'inflated': produced}


def guarded_png_read(read, max_bytes=None):
    def guarded(path):
        png_check(path, max_bytes)
        return read(path)
    guarded.__wrapped__ = read
    return guarded


# ------------------------------------------------------------------------------------------- tmpfs, space, memory
def add_tmpfs_sizes(cmd, sizes=None, other=None):
    """bwrap argv with --size before every --tmpfs that has none (options before '--' only)."""
    sizes = LIMITS['tmpfs'] if sizes is None else sizes
    other = LIMITS['tmpfs_other'] if other is None else other
    out, i, sized = [], 0, False
    while i < len(cmd):
        a = cmd[i]
        if a == '--':
            out += cmd[i:]
            break
        if a == '--size' and i + 1 < len(cmd):
            out += [a, cmd[i + 1]]
            sized, i = True, i + 2
            continue
        if a == '--tmpfs' and i + 1 < len(cmd):
            if not sized:
                out += ['--size', str(int(sizes.get(cmd[i + 1], other)))]
            out += [a, cmd[i + 1]]
            sized, i = False, i + 2
            continue
        out.append(a)
        sized = False if a.startswith('--') else sized
        i += 1
    return out


def sized_sandbox(sandbox, sizes=None, other=None):
    def wrapped(*a, **kw):
        return add_tmpfs_sizes(sandbox(*a, **kw), sizes, other)
    wrapped.__wrapped__ = sandbox
    return wrapped


def meminfo(path=None):
    out = {}
    with open(path or HOST.meminfo) as f:
        for line in f:
            k, _, v = line.partition(':')
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k] = int(parts[0]) * (1024 if len(parts) > 1 and parts[1] == 'kB' else 1)
    return out


def size_text(n):
    for unit, k in (('GiB', GiB), ('MiB', MiB), ('KiB', KiB)):
        if n >= k:
            return f'{n / k:.1f} {unit}'
    return f'{n} B'


def own_scratch(root=None, prefix='b79g-'):
    """Bytes held by our own prefix entries under a tmpfs (directories walked without following links)."""
    root = root or HOST.shm
    total, uid = 0, os.getuid()
    try:
        names = [n for n in os.listdir(root) if n.startswith(prefix)]
    except OSError:
        return 0
    for n in names:
        p = os.path.join(root, n)
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if st.st_uid != uid:
            continue
        if stat.S_ISDIR(st.st_mode):
            for d, _, files in os.walk(p):
                for x in files:
                    try:
                        total += os.lstat(os.path.join(d, x)).st_blocks * 512
                    except OSError:
                        pass
        else:
            total += st.st_blocks * 512
    return total


def sweep_stale(root=None, prefix='b79g-', older_s=3600, now=None, apply=False):
    """List candidates only. Names and timestamps cannot prove exclusive ownership."""
    if apply:
        raise ContainmentError('automatic scratch removal disabled')
    root = root or HOST.shm
    now = HOST.now() if now is None else now
    gone, uid = [], os.getuid()
    try:
        names = sorted(n for n in os.listdir(root) if n.startswith(prefix))
    except OSError:
        return gone
    for n in names:
        p = os.path.join(root, n)
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if st.st_uid != uid or now - st.st_mtime < older_s:
            continue
        gone.append(n)
    return gone


def preflight(evidence, lim=None, *, shm=None, prefix='b79g-'):
    """Before the lease and before every GPU step: free space for evidence, available memory, and our own tmpfs
    scratch. Returns {'problems': [...], ...}; any problem means not ready."""
    lim = LIMITS if lim is None else lim
    ev = Path(evidence)
    while not ev.exists() and ev != ev.parent:     # a fresh tree: the file system the run directory will be made on
        ev = ev.parent
    v = HOST.statvfs(str(ev))
    free = v.f_bavail * v.f_frsize
    avail = meminfo().get('MemAvailable')
    shm = shm or HOST.shm
    own = own_scratch(shm, prefix)
    problems = []
    if free < lim['evidence_free']:
        problems.append(f'evidence file system has {size_text(free)} free, needs {size_text(lim["evidence_free"])}')
    if avail is None or avail < lim['mem_floor']:
        problems.append(f'MemAvailable {size_text(avail or 0)}, needs {size_text(lim["mem_floor"])}')
    if own > lim['shm_own']:
        problems.append(f'{size_text(own)} of {prefix}* scratch in {shm}, at most {size_text(lim["shm_own"])}')
    return {'problems': problems, 'evidence_free_gib': round(free / GiB, 1),
            'mem_available_gib': round((avail or 0) / GiB, 1), 'shm_own_mib': round(own / MiB, 1)}


# ------------------------------------------------------------------------------------------- guard and gates
def scope_reason(c, avail, lim=None):
    """Pure decision of the guard. c: CONTAINED (or None outside a scope), with 'obs' the current observation."""
    lim = LIMITS if lim is None else lim
    if c and c.get('caps') and c.get('obs'):
        o, caps = c['obs'], c['caps']
        held = o.get('memory_held', o.get('memory_current'))     # page cache is reclaimed before any OOM kill
        if held is not None and held >= lim['guard_frac'] * caps['memory_max']:
            return 'mem-scope'
        if o.get('pids_current') is not None and o['pids_current'] >= lim['guard_frac'] * caps['tasks_max']:
            return 'tasks-scope'
    if avail is not None and avail < lim['mem_floor']:
        return 'mem-low'
    return None


def limited_guard(base, lim=None):
    """Subclass of the lab Sampler (qual.py's Guard): also stops a trial when the scope nears its memory or task cap
    ('mem-scope', 'tasks-scope') or system memory runs low ('mem-low'), as a recorded safety stop before the kernel
    would kill the scope. The current and peak use go into the sensor rows (sensors.jsonl)."""
    lim = LIMITS if lim is None else lim

    class ScopeGuard(base):
        def run(self):
            peak = {'memory': 0, 'pids': 0, 'avail_min': None}

            def side():
                while not self.stop.is_set():
                    c = CONTAINED
                    try:
                        obs = observe(c['cgroup']) if c and c.get('cgroup') else {}
                        avail = meminfo().get('MemAvailable')
                    except (OSError, ValueError):
                        obs, avail = {}, None
                    peak['memory'] = max(peak['memory'], obs.get('memory_held') or 0)
                    peak['pids'] = max(peak['pids'], obs.get('pids_current') or 0)
                    if avail is not None:
                        peak['avail_min'] = avail if peak['avail_min'] is None else min(peak['avail_min'], avail)
                    reason = scope_reason(dict(c, obs=obs) if c else None, avail, lim)
                    if avail is None or (c and observation_problem(obs, c['caps'])):
                        reason = reason or 'mem-scope'
                        if c:
                            c['sample_problem'] = True
                    if self.rows:
                        self.rows[-1]['limits'] = {'scope_held_mib': round(peak['memory'] / MiB, 1),
                                                   'scope_tasks': peak['pids'],
                                                   'avail_min_gib': None if peak['avail_min'] is None else
                                                   round(peak['avail_min'] / GiB, 2)}
                    if reason and self.over is None:
                        self.over = reason
                    self.stop.wait(1 / lim['hz'])
            threading.Thread(target=side, daemon=True, name='b79limits').start()
            super().run()
    ScopeGuard.__name__ = ScopeGuard.__qualname__ = f'Scope{base.__name__}'
    return ScopeGuard


def gated_trial(trial):
    """gfx.trial that refuses a GPU trial (soft=False) outside a verified scope. CPU trials pass."""
    def gated(*a, **kw):
        if not kw.get('soft') and CONTAINED is None:
            raise ContainmentError('GPU trial outside a verified scope (run it through `qual.py gpu`)')
        return trial(*a, **kw)
    gated.__wrapped__ = trial
    return gated


def gated_lock(lock_cls):
    """gfx.SharedLock whose acquire() refuses outside a verified scope."""
    class ScopedLock(lock_cls):
        def acquire(self, *a, **kw):
            if CONTAINED is None:
                raise ContainmentError('the shared GPU lease is only taken inside a verified scope')
            return super().acquire(*a, **kw)
    ScopedLock.__name__ = ScopedLock.__qualname__ = f'Scoped{lock_cls.__name__}'
    return ScopedLock


# ------------------------------------------------------------------------------------------- kernel journal
class Lines(list):
    """A list of the newest lines plus how many there were in total."""
    total = 0
    truncated = False
    status = 'ok'


def journal_row(raw, cut):
    if cut:
        raise ValueError('cut journal line')
    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError('duplicate journal key')
        return d
    d = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(d, dict):
        raise ValueError('journal object expected')
    msg, pri = d.get('MESSAGE'), d.get('PRIORITY')
    if isinstance(msg, list) and all(type(i) is int and 0 <= i <= 255 for i in msg):
        msg = bytes(msg).decode('utf-8', 'replace')
    if type(msg) is not str or type(pri) not in (str, int) or not re.fullmatch('[0-7]', str(pri)):
        raise ValueError('incomplete journal row')
    return msg, int(pri)


def kernel_snapshot(*, argv=None, keep=None, max_line=None, max_bytes=None, timeout=30, popen=None, kill=None):
    """Bounded replacement of qual.kernel_snapshot: one streamed journalctl call instead of two buffered ones;
    returns (all lines, error-level lines), each the newest `keep`, with .status 'ok' or 'timeout'."""
    keep = LIMITS['journal_lines'] if keep is None else keep
    budget = LIMITS['journal_bytes'] if max_bytes is None else max_bytes
    argv = argv or ['/usr/bin/journalctl', '-b', '-k', '--no-pager', '--all', '-o', 'json',
                    '--output-fields=MESSAGE,PRIORITY']
    every, err = collections.deque(maxlen=keep), collections.deque(maxlen=keep)
    n = {'all': 0, 'err': 0}

    fault = None
    def take(raw, cut):
        nonlocal budget, fault
        budget -= len(raw) + 1
        if budget < 0:
            fault = 'oversize'
            return
        try:
            msg, pri = journal_row(raw, cut)
        except (ValueError, RecursionError):
            fault = 'invalid'
            return
        for line in msg.splitlines() or ['']:
            every.append(line)
            n['all'] += 1
            if pri <= 3:
                err.append(line)
                n['err'] += 1
    r = stream_lines(argv, take, timeout=timeout, max_line=max_line, popen=popen, kill=kill)
    a, e = Lines(every), Lines(err)
    a.total, e.total = n['all'], n['err']
    a.truncated, e.truncated = n['all'] > len(a), n['err'] > len(e)
    if r['status'] == 'ok':
        a.status = e.status = fault or ('empty' if not a else 'overflow' if a.truncated else 'ok')
    else:
        a.status = e.status = r['status']
    return a, e


def new_lines(a, b):
    """Lines of b that are not in a, as a multiset: O(len(a) + len(b)) where qual.new_lines rebuilds set(a) for
    every line of b. Exact for two newest-N windows of one log, and repeated identical lines count."""
    if b[:len(a)] == a:
        return list(b[len(a):])
    left = collections.Counter(a)
    out = []
    for line in b:
        if left[line] > 0:
            left[line] -= 1
        else:
            out.append(line)
    return out


def bounded_kernel_watch(q, lim=None, argv=None):
    """qual.KernelWatch with bounded records, bounded line length and a parent-death signal for journalctl."""
    lim = LIMITS if lim is None else lim
    keep, max_line = lim['watch_keep'], lim['line_bytes']

    class BoundedKernelWatch(q.KernelWatch):
        ARGV = argv or ['/usr/bin/journalctl', '-k', '-f', '-n', '0', '--all', '-o', 'json',
                        '--output-fields=MESSAGE,PRIORITY']

        def __init__(self):
            super().__init__()
            self.total = self.stops = self.dropped = 0
            self.closing = False
            self.incomplete = False

        def begin(self):
            self.proc = HOST.popen(self.ARGV, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                                   preexec_fn=child_limits(pdeathsig=signal.SIGTERM))
            self.start()
            time.sleep(0.5)
            return self

        def close(self):
            if self.proc and self.proc.poll() is not None:
                self.incomplete = True
            self.closing = True
            super().close()
            if self.ident is not None:
                self.join(0.5)
                if self.is_alive():
                    self.incomplete = True

        def run(self):
            try:
                self.follow()
            except (ValueError, OSError, RecursionError):
                self.incomplete = True
            finally:
                if not self.closing:
                    self.incomplete = True
                if self.incomplete and self.hit is None:
                    self.hit = 'kernel journal watch unavailable'

        def follow(self):
            for raw, cut in iter_lines(self.proc.stdout, max_line):
                msg, pri = journal_row(raw, cut)
                stop = q.kernel_line_stops(msg, pri)
                self.total += 1
                self.stops += bool(stop)
                if (len(self.lines) < keep) or (stop and self.stops <= keep):
                    self.lines.append({'t': round(time.time(), 2), 'priority': pri, 'stop': stop,
                                       'message': q.scrub(str(msg))[:300]})
                else:
                    self.dropped += 1
                if stop and self.hit is None:
                    self.hit = q.scrub(str(msg))[:300]
    return BoundedKernelWatch


def ready_with_limits(wait_ready, evidence, lim=None):
    """qual.wait_ready that also needs preflight(): not ready below the memory floor, without evidence space, or
    with our own tmpfs scratch left over."""
    def wrapped(ctx, max_wait=30):
        state = wait_ready(ctx, max_wait)
        pre = preflight(evidence, lim)
        state['limits'] = pre
        if pre['problems']:
            state['ready'] = False
        return state
    wrapped.__wrapped__ = wait_ready
    return wrapped


# ------------------------------------------------------------------------------------------- install
_SAVED = []


def install(q, gfx, png, lim=None):
    """Applies the run-time limits and the containment gates to an imported qual.py and the lab harness modules gfx
    and png. Idempotent; uninstall() restores every original. Refuses (ContainmentError) when the harness no longer
    has the hooks it patches, rather than run without them."""
    if _SAVED:
        return _SAVED[0][3]
    lim = dict(LIMITS, **(lim or {}))
    need = [(gfx, n) for n in ('sandbox', '_no_core', 'Sampler', 'trial', 'SharedLock')] + [(png, 'read')] + \
        [(q, n) for n in ('new_lines', 'kernel_snapshot', 'KernelWatch', 'wait_ready', 'EVID')]
    missing = [f'{getattr(o, "__name__", o)}.{n}' for o, n in need if not hasattr(o, n)]
    if missing:
        raise ContainmentError(f'the lab harness changed; missing {missing}')
    patches = [
        (gfx, 'sandbox', sized_sandbox(gfx.sandbox, lim['tmpfs'], lim['tmpfs_other'])),
        (gfx, '_no_core', child_limits(fsize=lim['fsize'])),
        (gfx, 'Sampler', limited_guard(gfx.Sampler, lim)),
        (gfx, 'trial', gated_trial(gfx.trial)),
        (gfx, 'SharedLock', gated_lock(gfx.SharedLock)),
        (png, 'read', guarded_png_read(png.read, lim['png_bytes'])),
        (q, 'new_lines', new_lines),
        (q, 'kernel_snapshot', lambda: kernel_snapshot(keep=lim['journal_lines'], max_line=lim['line_bytes'],
                                                       max_bytes=lim['journal_bytes'], timeout=snapshot_timeout())),
        (q, 'KernelWatch', bounded_kernel_watch(q, lim)),
        (q, 'wait_ready', ready_with_limits(q.wait_ready, q.EVID, lim)),
    ]
    for obj, name, new in patches:
        _SAVED.append((obj, name, getattr(obj, name), lim))
        setattr(obj, name, new)
    return lim


def uninstall():
    while _SAVED:
        obj, name, old, _ = _SAVED.pop()
        setattr(obj, name, old)


if __name__ == '__main__':
    if sys.argv[1:2] == ['preflight']:
        ev = sys.argv[2] if len(sys.argv) > 2 else str(Path(__file__).resolve().parents[1] / 'evidence')
        r = preflight(ev)
        print(json.dumps(r))
        sys.exit(1 if r['problems'] else 0)
    if sys.argv[1:2] == ['sweep']:
        if len(sys.argv) != 2:
            sys.exit('sweep is read-only')
        names = sweep_stale()
        print(json.dumps({'root': HOST.shm, 'prefix': 'b79g-', 'older_s': 3600, 'applied': False,
                          'entries': names}))
        sys.exit(0)
    if sys.argv[1:2] == ['caps']:
        print(json.dumps({'caps': CAPS, 'tail_s': TAIL_S, 'wait_s': WAIT_S, 'snapshot_s': SNAPSHOT_S, 'stop_s': STOP_S,
                          'outer_grace_s': OUTER_GRACE_S, 'ctl_s': CTL_S, 'slice': DEFAULT_SLICE, 'limits': LIMITS},
                         indent=1))
        sys.exit(0)
    print(__doc__)
    print('commands: preflight [EVIDENCE_DIR] | sweep | caps')
