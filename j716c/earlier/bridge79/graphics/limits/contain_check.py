#!/usr/bin/env python3
"""Non-GPU integration check of the graphics containment (b79limits.py) against the real systemd user manager.

    python3 -IB limits/contain_check.py              # plan: prints every scenario, command and expectation; runs nothing
    python3 -IB limits/contain_check.py run --approved [SCENARIO ...]
                                                      # owner-approved only: starts small transient scopes

Each scenario starts this file's `inner` payload in a transient user scope through the same run_scoped() that
`qual.py gpu` uses. The payload runs the real containment step (contain_inner: cgroupfs and `systemctl show` checks,
parent-death signal, entry file) and then does one small thing: exits, allocates, writes tmpfs, starts threads or
sleeps. Each case uses a fixed 64 MiB and 16 tasks for 3 to 30 s. A sleeping companion gets 40 s.
An independent 65 MiB input cap bounds the heap and anonymous shmem probes. No named tmpfs, GPU, devices,
builds or sudo. A failed check stops the sequence. Reports go to limits/evidence/contain-check-<stamp>-p<PID>.json.

Run mode needs the owner's approval because it creates real scopes. It is not part of test_contain.py, which checks
plan(), judge() and run() against mocks only.
"""
import json, os, signal, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import b79limits as L

MiB = L.MiB
BUILD, SUBSET = 'chk', 's2-d14'
PLAN = ['C1']
STEPS = {'C1': {'timeout': 1, 'gpu': False, 'expected': 1}}
SMALL = {'memory_max': 64 * MiB, 'tasks_max': 16}
COMPANION_S = 40        # outlasts every bounded wait of a two-scope scenario, so its own end is never mistaken for harm
GONE = ('not-found', 'inactive')

SCENARIOS = {
    'verify': dict(runtime=20, payload='ok', expect={'state': 'finished', 'rc': 0, 'checks_ok': True, 'gone': True},
                   why='scope created with every property (incl. TimeoutStopSec, --collect, slice); the runner is its '
                       'only process; all checks pass; entry handshake and environment survive the exec'),
    'passthrough': dict(runtime=20, payload='exit7', expect={'state': 'finished', 'rc': 7, 'stdout': 'B79G-CHK-OUT',
                                                             'gone': True},
                        why="the runner's stdout and exit status reach the caller unchanged"),
    'memory': dict(runtime=20, payload='alloc', expect={'state': 'killed', 'reason': 'memory', 'gone': True,
                                                       'rc': -signal.SIGKILL, 'outer_killed': False},
                   why='anonymous memory over MemoryMax: the kernel kills inside the scope only; with --collect the '
                       'unit is unloaded and the entry side still classifies memory (memory.events)'),
    'shm': dict(runtime=20, payload='shm', expect={'state': 'killed', 'reason': 'memory', 'gone': True,
                                                  'rc': -signal.SIGKILL, 'outer_killed': False},
                why='anonymous memfd pages are charged to this scope and end it the same way. The kernel '
                    'releases them when the descriptor closes'),
    'tasks': dict(runtime=20, payload='threads', expect={'state': 'finished', 'rc': 0, 'threads_below': 16,
                                                          'gone': True},
                  why='TasksMax: thread creation fails at the cap; pids.events max counts it'),
    'runtime': dict(runtime=3, payload='sleep', expect={'state': 'killed', 'reason': 'timeout', 'gone': True,
                                                        'rc': -signal.SIGTERM, 'outer_killed': False,
                                                        'wall_below': 3 + L.STOP_S + L.OUTER_GRACE_S + 1},
                    why='RuntimeMaxSec ends a scope that outlives it (SIGTERM, SIGKILL after TimeoutStopSec)'),
    'outer-kill': dict(runtime=30, grace=-27 - L.STOP_S, payload='ignore-term',
                       expect={'state': 'killed', 'reason': 'timeout', 'outer_killed': True, 'gone': True,
                               'rc': -signal.SIGKILL},
                       why='the entry process kills its own scope when systemd has not ended it in time'),
    'refusal': dict(runtime=20, payload='ok', direct=True, expect={'state': 'refused', 'rc': 2},
                    why='the same runner started without systemd-run (no scope) refuses, and says why'),
    'preexisting': dict(runtime=15, payload='sleep', other=True, expect={'same': 2, 'busy': 6, 'other_alive': True},
                        why='with another b79g scope active, a new entry is not ready (6); a unit of the same name '
                            'is refused (2); the existing scope is not touched'),
    'sigterm': dict(runtime=15, payload='sleep', other=True, signal='SIGTERM',
                    expect={'own_gone': True, 'other_alive': True},
                    why='SIGTERM to an entry process ends its own scope within ~1 s and nothing of another run'),
    'sigkill': dict(runtime=15, payload='sleep', other=True, signal='SIGKILL',
                    expect={'own_gone': True, 'other_alive': True},
                    why='SIGKILL to an entry process (a hard deadline) ends its runner by the parent-death signal; '
                        'another run is not touched'),
}


def caps_for(name):
    s = SCENARIOS[name]
    return {'subset': SUBSET, 'memory_max': SMALL['memory_max'], 'swap_max': 0, 'tasks_max': SMALL['tasks_max'],
            'runtime_s': s['runtime'], 'stop_s': L.STOP_S, 'tail_s': 0, 'need_s': 1, 'design_worst_s': s['runtime'],
            'oom_policy': 'kill'}


def companion_caps():
    return dict(caps_for('sigterm'), runtime_s=COMPANION_S, design_worst_s=COMPANION_S)


def inner_argv(name, payload=None):
    return [L.HOST.python, '-IB', str(Path(__file__).resolve()), 'inner', payload or SCENARIOS[name]['payload']]


def scenario_stamp(t, i):
    """One stamp per scenario: the minute of the run plus the scenario index in the seconds field."""
    return time.strftime('%Y%m%d-%H%M', time.localtime(t)) + f'{i:02d}'


def plan(t=0.0, pid=1):
    """Everything run mode would do, without touching the host (t, pid: examples for the unit names)."""
    out = []
    for i, (name, s) in enumerate(SCENARIOS.items()):
        unit = L.unit_name(BUILD, SUBSET, scenario_stamp(t, i), pid)
        argv = inner_argv(name) if s.get('direct') else L.scope_argv(unit, caps_for(name), inner_argv(name))
        row = {'scenario': name, 'why': s['why'], 'argv': argv, 'expect': s['expect'],
               'after': [L.HOST.systemctl, '--user', 'show', '-p', 'Result,ActiveState,LoadState', unit]}
        if s.get('other'):
            row['other'] = 'a second b79g-chk scope (sleep) started first by this check and ended by it afterwards'
        if s.get('signal'):
            row['entry_process'] = [L.HOST.python, '-IB', str(Path(__file__).resolve()), 'outer', name, '<work dir>',
                                    scenario_stamp(t, i)]
        out.append(row)
    return out


# ------------------------------------------------------------------------------------------- inside the scope
def _expected_caps(payload, encoded):
    """No inherited value may select larger caps or a different kind of payload."""
    if not isinstance(encoded, str) or len(encoded) > 1024:
        return None
    if payload == 'sleep':
        companion = companion_caps()
        if json.dumps(companion, sort_keys=True) == encoded:
            return companion
    for name, scenario in SCENARIOS.items():
        if payload == scenario['payload']:
            expected = caps_for(name)
            if json.dumps(expected, sort_keys=True) == encoded:
                return expected
    return None


def _pressure(payload):
    """Bound even a broken controller to 65 MiB of test data. No desktop tmpfs path."""
    chunks = SMALL['memory_max'] // MiB + 1
    if payload == 'alloc':
        keep = []
        for _ in range(chunks):
            block = bytearray(MiB)
            block[::4096] = b'\1' * (MiB // 4096)
            keep.append(block)
    elif payload == 'shm':
        fd = os.memfd_create('b79g-chk', os.MFD_CLOEXEC)
        try:
            block = b'\1' * MiB
            for _ in range(chunks):
                if os.write(fd, block) != MiB:
                    raise L.ContainmentError('incomplete anonymous shmem write')
        finally:
            os.close(fd)
    else:
        raise ValueError('unknown memory test')


def inner(payload):
    """Verify the scope before any action, including the first byte of pressure."""
    env = L.HOST.environ
    caps = _expected_caps(payload, env.get('B79G_CAPS'))
    if caps is None:
        return 2
    unit = env.get('B79G_SCOPE', '')
    evid = Path(env.get('B79G_ENTRY', '/nonexistent/.entry/x')).parent.parent
    normal = L.plan_caps
    L.plan_caps = lambda *a, **kw: caps
    try:
        held = L.contain_inner(unit, BUILD, SUBSET, PLAN, STEPS, 1, L.HOST.now() + 10, evid)
    finally:
        L.plan_caps = normal
    rep = {'payload': payload, 'contained': held['ok'], 'problems': held['problems'],
           'checks_ok': bool(held['checks']) and all(c['ok'] is True for c in held['checks'])}
    if held['ok'] is not True or not rep['checks_ok'] or held['problems']:
        print(json.dumps(rep), flush=True)
        return 2
    return _exercise(payload, held, rep)


def _exercise(payload, held, rep):
    if payload == 'exit7':
        print('B79G-CHK-OUT', flush=True)
        print(json.dumps(rep), flush=True)
        return 7
    if payload in ('alloc', 'shm'):
        print(json.dumps(rep), flush=True)
        _pressure(payload)
        rep['survived'] = True
    elif payload == 'threads':
        ev = threading.Event()
        started, err = 0, None
        try:
            for _ in range(SMALL['tasks_max']):
                try:
                    threading.Thread(target=ev.wait, daemon=True).start()
                    started += 1
                except RuntimeError:
                    err = 'thread creation failed'
                    break
            rep.update(threads=started, error=err, pids=L.observe(held['cgroup']))
        finally:
            ev.set()
    elif payload in ('sleep', 'ignore-term'):
        if payload == 'ignore-term':
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        print(json.dumps(rep), flush=True)
        L.HOST.sleep(60)
        rep['survived'] = True
    print(json.dumps(rep), flush=True)
    return 0


def outer(name, work, stamp):
    """An entry process of its own (sigterm, sigkill scenarios): run_scoped with a sleep payload, so the check can
    signal it while its scope is active. The check chooses the stamp, so it knows the unit name in advance."""
    host = CaptureHost(work)
    L.HOST = host
    unit = L.unit_name(BUILD, SUBSET, stamp, host.pid())
    end = L.run_scoped(unit, caps_for(name), inner_argv(name), L.entry_path(work, unit), stamp)
    print(json.dumps({k: v for k, v in end.items() if k != 'argv'}, default=str), flush=True)
    return 0


# ------------------------------------------------------------------------------------------- judging
def judge(name, end, report, stdout='', after=None, extra=None):
    """Pure: does the observed end match the scenario's expectation? Returns a list of problems."""
    e, bad, extra = SCENARIOS[name]['expect'], [], extra or {}
    for k in ('state', 'rc', 'reason', 'outer_killed'):
        if k in e and (end or {}).get(k) != e[k]:
            bad.append(f'{k}: got {(end or {}).get(k)!r}, want {e[k]!r}')
    if e.get('gone'):
        if (type(report) is not dict or report.get('contained') is not True or report.get('checks_ok') is not True
                or report.get('payload') != SCENARIOS[name]['payload'] or report.get('problems') != []
                or 'survived' in report):
            bad.append('missing or inconsistent workload confirmation')
    if 'stdout' in e and e['stdout'] not in stdout:
        bad.append('runner stdout did not reach the caller')
    if 'wall_below' in e:
        wall = (end or {}).get('wall_s')
        if type(wall) not in (int, float) or not SCENARIOS[name]['runtime'] - 1 <= wall < e['wall_below']:
            bad.append('deadline did not end the workload in the expected interval')
    if 'threads_below' in e:
        rep = report or {}
        n, limit = rep.get('threads'), e['threads_below']
        seen = rep.get('pids')
        seen = seen if type(seen) is dict else {}
        events = seen.get('pids_events')
        blocked = events.get('max') if type(events) is dict else None
        # The Python error alone might be RLIMIT_NPROC or an unrelated runtime failure.
        if (type(n) is not int or n != limit - 1 or rep.get('error') != 'thread creation failed'
                or any(type(seen.get(k)) is not int or seen[k] != limit for k in ('pids_current', 'pids_peak'))
                or type(blocked) is not int or blocked < 1):
            bad.append('no proof that task creation reached and was blocked by TasksMax')
    if e.get('state') == 'refused':
        probs = ((end or {}).get('entry') or {}).get('problems') or []
        if not any('scope unit' in p or 'cgroup' in p for p in probs):
            bad.append(f'refusal does not name the missing scope: {probs}')
    if e.get('gone') and (after or {}).get('LoadState') != 'not-found':
        bad.append(f'unit still loaded after the run ({after}): --collect not effective')
    for k in ('same', 'busy'):
        if k in e and extra.get(k) != e[k]:
            bad.append(f'{k}: entry check gave {extra.get(k)!r}, want {e[k]!r}')
    if e.get('other_alive') and extra.get('other_state') != 'active':
        bad.append(f'the other run\'s scope is {extra.get("other_state")!r} after this scenario, want active')
    if e.get('own_gone'):
        want = -getattr(signal, SCENARIOS[name]['signal'])
        if extra.get('handshake') is not True or extra.get('own_before') != 'active':
            bad.append(f'nothing tested: handshake {extra.get("handshake")!r}, own scope {extra.get("own_before")!r} '
                       'before the signal, want a verified active scope')
        else:
            if extra.get('own_state') not in GONE:
                bad.append(f'own scope is {extra.get("own_state")!r} ~1 s after the signal, want gone')
            if extra.get('entry_rc') != want:
                bad.append(f'entry process ended with {extra.get("entry_rc")!r}, want {want} (the signal)')
            if not (extra.get('own_left_s') or 0) > 0:
                bad.append('own scope was observed after its RuntimeMaxSec: its end does not show the signal worked')
    return bad


class CaptureHost(L.Host):
    """The real host, with the runner's stdout going to a file so the check can read it."""
    def __init__(self, work):
        super().__init__()
        self.work = Path(work)
        self.out = None

    def spawn(self, argv, env):
        self.out = self.work / f'stdout-{len(list(self.work.glob("stdout-*")))}.txt'
        f = open(self.out, 'xb')
        try:
            return self.popen(argv, env=env, stdout=f)
        finally:
            f.close()

    def kill(self, pid, sig):
        os.kill(pid, sig)


def _state(host, unit):
    rc, out, _ = host.run([host.systemctl, '--user', 'show', '-p', 'Result,ActiveState,LoadState', unit])
    p = L.parse_show(out) if rc == 0 else {}
    return 'not-found' if p.get('LoadState') == 'not-found' else p.get('ActiveState'), p


def _wait(host, cond, limit):
    t0 = host.mono()
    while not cond():
        if host.mono() - t0 >= limit:
            return False
        host.sleep(0.1)
    return True


def start_other(name, work, stamp, host):
    """A second scope of this check (the 'other run'): started, not waited for; ended by end_other()."""
    unit = L.unit_name(BUILD, SUBSET, stamp, host.pid())
    entry = L.entry_path(work, unit)
    entry.parent.mkdir(parents=True, exist_ok=True)
    caps = companion_caps()
    env = dict(host.environ, B79G_SCOPE=unit, B79G_STAMP=stamp, B79G_ENTRY=str(entry), B79G_OUTER_PID=str(host.pid()),
               B79G_CAPS=json.dumps(caps, sort_keys=True), B79G_PARENT='null')
    proc = host.spawn(L.scope_argv(unit, caps, inner_argv(name, 'sleep')), env)
    _wait(host, lambda: L.read_entry(entry) is not None or proc.poll() is not None, 10)
    state = L.read_entry(entry) or {}
    if (state.get('pid') != proc.pid or state.get('unit') != unit or state.get('state') != 'contained'
            or state.get('outer_pid') != host.pid() or state.get('stamp') != stamp):
        end_other(host, unit, proc)
        raise L.ContainmentError('no handshake from the companion scope')
    return unit, proc


def end_other(host, unit, proc):
    if proc.poll() is None:
        proc.kill()   # The sleep-only companion has no descendants.
    return _wait(host, lambda: proc.poll() is not None and _state(host, unit)[0] in GONE, 3)


def end_entry(host, unit, child):
    """Cleanup after a signal scenario, whatever happened: the entry process first (SIGTERM ends its own scope), then
    wait for the bounded lifetime of any survivor. An unverified unit is never signalled."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if child.poll() is None:                # not reaped yet, so the pid is still this child's
            host.kill(child.pid, sig)
            _wait(host, lambda: child.poll() is not None, 5)
    # A failed launch could mean an unrelated unit already owned the name.
    # Let the caller verify cleanup before this fallback. Never target a unit by name.
    if _state(host, unit)[0] == 'active':
        _wait(host, lambda: _state(host, unit)[0] in GONE, caps_for('sigkill')['runtime_s'] + L.STOP_S + 1)


def run_one(name, work, stamp, host):
    s = SCENARIOS[name]
    caps = caps_for(name)
    unit = L.unit_name(BUILD, SUBSET, stamp, host.pid())
    entry = L.entry_path(work, unit)
    grace, extra, end, other, own = L.OUTER_GRACE_S, {}, None, None, None
    try:
        if s.get('other'):
            other = start_other(name, work, scenario_stamp(host.now(), 40 + list(SCENARIOS).index(name)), host)
        if 'grace' in s:
            L.OUTER_GRACE_S = s['grace']
        if name == 'preexisting':
            stop, _ = L.before_scope(other[0])
            extra['same'] = stop and stop['exit']
            stop, _ = L.before_scope(unit)
            extra['busy'] = stop and stop['exit']
        elif s.get('signal'):
            child = host.spawn([host.python, '-IB', str(Path(__file__).resolve()), 'outer', name, str(work), stamp],
                               dict(host.environ, B79G_CHECK_PARENT=str(host.pid())))
            own = (L.unit_name(BUILD, SUBSET, stamp, child.pid), child)
            want = {'state': 'contained', 'unit': own[0], 'stamp': stamp, 'outer_pid': child.pid}
            ent = {}

            def answered():                     # this child's own entry file only: earlier scenarios leave theirs
                ent.update(L.read_entry(L.entry_path(work, own[0])) or {})
                return bool(ent) or child.poll() is not None
            _wait(host, answered, 10)
            unit = own[0]
            runner = ent.get('pid')
            verified = (all(ent.get(k) == v for k, v in want.items()) and
                        type(runner) is int and runner > 0 and runner not in (host.pid(), child.pid, other[1].pid))
            extra.update(own_unit=own[0], handshake=verified,
                         own_before=_state(host, own[0])[0])
            if extra['handshake'] and extra['own_before'] == 'active' and child.poll() is None:
                host.kill(child.pid, getattr(signal, s['signal']))
                _wait(host, lambda: child.poll() is not None, 5)
                extra['entry_rc'] = child.poll()
                host.sleep(1)
                extra['own_state'] = _state(host, own[0])[0]
                extra['own_left_s'] = round((ent.get('ends_mono') or 0) - host.mono(), 2)
        elif s.get('direct'):                   # no systemd-run: the runner alone, with the scope environment
            entry.parent.mkdir(parents=True, exist_ok=True)
            env = dict(host.environ, B79G_SCOPE=unit, B79G_STAMP=stamp, B79G_ENTRY=str(entry),
                       B79G_OUTER_PID=str(host.pid()), B79G_CAPS=json.dumps(caps, sort_keys=True), B79G_PARENT='null')
            t0 = host.mono()
            p = host.spawn(inner_argv(name), env)
            if not _wait(host, lambda: p.poll() is not None, 10):
                p.kill()
                _wait(host, lambda: p.poll() is not None, 3)
                raise L.ContainmentError('direct refusal timed out')
            rc = p.poll()
            ent = L.read_entry(entry)
            end = {'unit': unit, 'caps': caps, 'rc': rc, 'entry': ent, 'wall_s': round(host.mono() - t0, 2),
                   'state': 'refused' if ent and ent.get('state') == 'refused' else 'contained?',
                   'outer_killed': False, 'result': None, 'reason': None}
        else:
            end = L.run_scoped(unit, caps, inner_argv(name), entry, stamp)
        if other:
            extra['other_state'] = _state(host, other[0])[0] if other[1].poll() is None else 'exited'
    finally:
        L.OUTER_GRACE_S = grace
        try:
            if own:
                end_entry(host, *own)
        finally:
            if other:
                extra['other_clean'] = end_other(host, *other)
    stdout = ''
    if getattr(host, 'out', None):
        with host.out.open('rb') as stream:
            raw = stream.read(131073)
        if len(raw) > 131072:
            raise L.ContainmentError('oversized test output')
        stdout = raw.decode('utf-8', 'replace')
    report = next((json.loads(l) for l in reversed(stdout.splitlines()) if l.startswith('{')), None)
    if report is not None and type(report) is not dict:
        raise L.ContainmentError('unexpected report type')
    after = _state(host, unit)[1] if end is not None else None
    issues = judge(name, end, report, stdout, after, extra)
    if other and extra.get('other_clean') is not True:
        issues.append('companion cleanup unconfirmed')
    return {'scenario': name, 'unit': unit, 'end': {k: v for k, v in (end or {}).items() if k != 'argv'},
            'report': report, 'after': after, 'extra': extra,
            'problems': issues}


def selection(names):
    if not names or any(n not in SCENARIOS for n in names) or len(set(names)) != len(names):
        raise ValueError('Choose each known scenario at most once')
    return list(names)


def preflight(name, stamp, host):
    """Check availability before every case. No payload can fix a failed guard."""
    unit = L.unit_name(BUILD, SUBSET, stamp, host.pid())
    if any(key.startswith('B79G_') for key in host.environ):
        return 'unexpected inherited graphics test settings'
    try:
        available = L.meminfo().get('MemAvailable')
        if type(available) is not int or available < L.LIMITS['mem_floor']:
            return 'insufficient or unknown available memory'
        stop, _ = L.before_scope(unit)
    except (OSError, ValueError, L.ContainmentError):
        return 'cannot verify headroom or scope availability'
    if stop is not None:
        return 'parent or scope is not ready'
    return None


def sequence(names, work, host):
    """Do not proceed to another diagnostic after a failure, even in a subset."""
    rows = []
    t = host.now()
    for name in selection(names):
        stamp = scenario_stamp(t, list(SCENARIOS).index(name))
        problem = preflight(name, stamp, host)
        if problem:
            rows.append({'scenario': name, 'problems': [problem]})
            break
        try:
            row = run_one(name, work, stamp, host)
        except (ValueError, OSError, L.ContainmentError) as error:
            row = {'scenario': name, 'problems': ['diagnostic incomplete (' + type(error).__name__ + ')']}
        rows.append(row)
        if row['problems']:
            break
    return rows


def run(names, host=None, root=None):
    names = selection(names)
    host = host or L.HOST
    root = Path(root or HERE)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp0 = time.strftime('%Y%m%d-%H%M%S', time.localtime(host.now()))
    work = Path(tempfile.mkdtemp(prefix=f'.contain-check-{stamp0}-', dir=root))
    if type(host) is L.Host:
        host = CaptureHost(work)
    saved, L.HOST = L.HOST, host
    try:
        rows = sequence(names, work, host)
    finally:
        L.HOST = saved
    ok = ([r.get('scenario') for r in rows] == names and all(r.get('problems') == [] for r in rows))
    res = {'stamp': stamp0, 'requested': names, 'scenarios': rows, 'ok': ok,
           'full_pass': ok and set(names) == set(SCENARIOS)}
    ev = root / 'evidence'
    ev.mkdir(exist_ok=True)
    L.write_entry(ev / f'contain-check-{stamp0}-p{host.pid()}.json', res)
    return res


def main(argv):
    if argv[:1] == ['inner']:
        return inner(argv[1]) if len(argv) == 2 else 2
    if argv[:1] == ['outer']:
        if (len(argv) != 4 or not SCENARIOS.get(argv[1], {}).get('signal')
                or L.HOST.environ.get('B79G_CHECK_PARENT') != str(L.HOST.ppid())
                or not L.STAMP_RX.fullmatch(argv[3])):
            return 2
        return outer(argv[1], Path(argv[2]), argv[3])
    if argv[:1] == ['run']:
        if argv[1:2] != ['--approved']:
            print(json.dumps({'error': "run mode creates real scopes and needs the owner's approval (--approved)"}))
            return 2
        try:
            names = selection(argv[2:] or list(SCENARIOS))
        except ValueError:
            print(json.dumps({'error': 'unknown or duplicate scenarios', 'known': list(SCENARIOS)}))
            return 2
        os.nice(19 - os.nice(0))
        try:
            res = run(names)
        except (OSError, ValueError, L.ContainmentError) as err:
            print(json.dumps({'error': 'diagnostic incomplete', 'reason': type(err).__name__}))
            return 2
        print(json.dumps({'ok': res['ok'], 'full_pass': res['full_pass'],
                          'problems': {r['scenario']: r['problems'] for r in res['scenarios']}}, indent=1))
        return 0 if res['ok'] else 1
    if argv and argv != ['plan']:
        print(json.dumps({'error': 'expected plan or run'}))
        return 2
    print(json.dumps({'mode': 'plan (nothing started)', 'scenarios': plan(time.time(), os.getpid())}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
