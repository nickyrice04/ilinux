#!/usr/bin/env python3
"""Offline tests of the containment and limits patch (limits/graphics79-limits.patch) for bridge79/graphics.

    nice -n 19 python3 -IB limits/test_contain.py        # exit 0 when every case behaves as expected

One niced Python process. No subprocess, fork, exec, signal to any process, device, journal, scope or GPU, and no
read of /proc, /sys, /dev or /run: an audit hook refuses all of these and the run fails if anything tried. Mocks
stand in for cgroupfs (a small directory tree), systemd (CLI answers), clocks, and processes (pipes inside this
process). Replays the archived patch in a fresh directory under limits/, then tests the integrated sources.
Pass --proposal to exercise the archived version alone, --keep to retain the private scratch directory.
"""
import ast, contextlib, datetime as dt, importlib.machinery, importlib.util, io, json, os, re, shutil, signal, \
    struct, subprocess as sp, sys, tempfile, threading, time, traceback, types, zlib
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
G = HERE.parent
TMP = ORIG = NEW = None
INTEGRATED = True
RUN58 = 'evidence/runs/58-s2-d14-20261221-140732'
COPY = ['qual.py', 'probe.py', 'pins.json', 'INTERFACE.md', 'README.md', 'contract-s2-d14.json', 'refs', 'lab',
        'launch', 'tools', 'bin', RUN58, 'evidence/runs/LATEST-s2d14-58.json']
GiB, MiB, KiB = 1 << 30, 1 << 20, 1 << 10
ROWS, VIOL = [], []

# ------------------------------------------------------------------------------------------- sandbox
FORBID_EV = {'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.fork', 'os.forkpty',
             'os.kill', 'os.killpg', 'pty.spawn', 'socket.connect'}
FORBID_PATH = ('/proc', '/sys', '/dev/', '/run/', '/var/log')
ARMED = [False]


def _audit(ev, args):
    if not ARMED[0]:
        return
    bad = None
    if ev in FORBID_EV:
        bad = f'{ev} {str(args[:2])[:120]}'
    elif ev in ('open', 'os.listdir', 'os.scandir') and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if p.startswith(FORBID_PATH) and p != '/dev/null':
            bad = f'{ev} {p}'
    if bad:
        VIOL.append(bad)
        raise RuntimeError('test sandbox: ' + bad)


sys.addaudithook(_audit)


def check(name, ok, detail=''):
    ROWS.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:400]})
    print(f'{"ok  " if ok else "FAIL"} {name:66s} {str(detail)[:100]}', flush=True)


# ------------------------------------------------------------------------------------------- trees and patch
def build_trees(mk):
    global TMP, ORIG, NEW
    TMP = Path(tempfile.mkdtemp(prefix='.contain-', dir=HERE))
    ORIG, NEW = TMP / 'orig', TMP / 'new'
    for root in (ORIG, NEW):
        for rel in COPY:
            src, dst = G / rel, root / rel
            if not src.exists():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True,
                                ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'b79limits.py'))
            else:
                shutil.copy2(src, dst)
        for name in mk.BASE:
            dest = root / name
            if dest.is_symlink() or not dest.is_file():
                raise RuntimeError('expected regular base file ' + name)
            shutil.copyfile(HERE / 'before' / (name + '.txt'), dest)
        (root / 'scratch').mkdir(exist_ok=True)


HUNK = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def parse_patch(text):
    files, cur, lines, i = [], None, text.splitlines(True), 0
    while i < len(lines):
        l = lines[i]
        if l.startswith('--- ') and i + 1 < len(lines) and lines[i + 1].startswith('+++ '):
            cur = {'old': l[4:].strip(), 'new': lines[i + 1][4:].strip(), 'hunks': []}
            files.append(cur)
            i += 2
            continue
        m = HUNK.match(l)
        if m and cur is not None:
            a, an = int(m[1]), int(m[2]) if m[2] is not None else 1
            b, bn = int(m[3]), int(m[4]) if m[4] is not None else 1
            body, ca, cb, i = [], 0, 0, i + 1
            while i < len(lines) and (ca < an or cb < bn):
                t = lines[i]
                i += 1
                if t.startswith('\\'):
                    continue
                body.append((t[0], t[1:]))
                ca += t[0] in ' -'
                cb += t[0] in ' +'
                if t[0] not in ' -+':
                    raise ValueError(f'bad hunk line {i}: {t[:40]!r}')
            if (ca, cb) != (an, bn):
                raise ValueError(f'hunk at line {i} has {ca},{cb} lines, header says {an},{bn}')
            cur['hunks'].append((a, an, b, bn, body))
            continue
        if cur is None and (l.startswith('#') or not l.strip()):
            i += 1
            continue
        raise ValueError(f'unexpected patch line {i + 1}: {l[:60]!r}')
    return files


def apply_patch(root, files, reverse=False):
    """Strict: every context and removed line must match at the stated position; no fuzz, no offset."""
    out = {}
    for f in files:
        old_name, new_name = (f['new'], f['old']) if reverse else (f['old'], f['new'])
        rel = (f['new'] if f['new'] != '/dev/null' else f['old'])[2:]
        if old_name == '/dev/null':
            if (Path(root) / rel).exists():
                raise ValueError(f'{rel} exists already')
            old = []
        else:
            old = (Path(root) / rel).read_text().splitlines(True)
        new, pos = [], 0
        for a, an, b, bn, body in f['hunks']:
            if reverse:
                a, an, b, bn = b, bn, a, an
                body = [({'+': '-', '-': '+'}.get(t, t), s) for t, s in body]
            start = a - 1 if an else a
            if start < pos:
                raise ValueError(f'{rel}: overlapping hunks')
            new += old[pos:start]
            k = start
            for tag, s in body:
                if tag in ' -':
                    if k >= len(old) or old[k] != s:
                        raise ValueError(f'{rel}: line {k + 1} differs from the patch context')
                    k += 1
                if tag in ' +':
                    new.append(s)
            pos = k
        new += old[pos:]
        out[rel] = None if new_name == '/dev/null' else ''.join(new)
    return out


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    loader.exec_module(m)
    return m


def run_cli(q, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = q.main(list(argv))
    return rc, buf.getvalue()


def json_objects(text):
    dec, out, i = json.JSONDecoder(), [], 0
    for m in re.finditer(r'(?m)^\{', text):
        if m.start() < i:
            continue
        try:
            obj, end = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        out.append(obj)
        i = end
    return out


# ------------------------------------------------------------------------------------------- fakes
class Died(BaseException):
    pass


class ScopeKill(BaseException):
    """Raised inside the emulated runner: the scope ends it here (kind: oom, timeout, hang, external)."""
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class FakeProc:
    def __init__(self, pid, rc=None, on_poll=None):
        self.pid, self.returncode, self.killed, self.on_poll, self.polls = pid, rc, False, on_poll, 0

    def poll(self):
        self.polls += 1
        if self.on_poll:
            self.on_poll(self)
        return self.returncode

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


def fmt_span(sec):
    sec = int(sec)
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return ' '.join(x for x in (f'{h}h' if h else '', f'{m}min' if m else '', f'{s}s' if s or not (h or m) else '')
                    if x)


class FakeHost:
    """Replaces b79limits.HOST: one object plays the entry process and, while an emulated runner runs, the runner."""
    systemd_run, systemctl = '/usr/bin/systemd-run', '/usr/bin/systemctl'

    def __init__(self, root, L):
        self.L, self.root = L, Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.cg_root = str(self.root / 'cg')
        self.meminfo = str(self.root / 'meminfo')
        self.shm = str(self.root / 'shm')
        self.proc_swaps = str(self.root / 'swaps')
        Path(self.shm).mkdir()
        self.set_meminfo(100 * GiB)
        self.outer_cg = '/user.slice/user-1000.slice/user@1000.service/app.slice/paired-1.scope'
        self.proc_cgroup = str(self.root / 'outer-cgroup')
        Path(self.proc_cgroup).write_text(f'0::{self.outer_cg}\n')
        self.cg(self.outer_cg, {'memory.max': 'max', 'memory.swap.max': 'max', 'pids.max': 'max'})
        self.environ = {'PATH': '/usr/bin', 'LANG': 'C.UTF-8'}
        self.python = '/usr/bin/python3'
        self.t, self.my_pid, self.parent_pid = 5000.0, 4242, 4000
        self.free = 100 * GiB
        self.lims = {'AS': (-1, -1), 'NOFILE': (65536, 65536), 'CPU': (-1, -1), 'NPROC': (500000, 500000)}
        self.calls, self.signals, self.pdeath, self.died, self.popen_fn = [], {}, None, None, None
        self.systemd = FakeSystemd(self)

    def set_meminfo(self, avail):
        Path(self.meminfo).write_text(f'MemTotal: {125 * GiB // 1024} kB\nMemAvailable: {avail // 1024} kB\n')

    def cg(self, path, files):
        d = Path(self.cg_root) / path.lstrip('/')
        d.mkdir(parents=True, exist_ok=True)
        for k, v in files.items():
            (d / k).write_text(v if v.endswith('\n') else v + '\n')
        return d

    def now(self):
        return time.time()

    def mono(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def pid(self):
        return self.my_pid

    def ppid(self):
        return self.parent_pid

    def set_pdeathsig(self, sig):
        self.pdeath = sig

    def rlimits(self):
        import resource
        return {k: tuple(resource.RLIM_INFINITY if x == -1 else x for x in v) for k, v in self.lims.items()}

    def on_signal(self, sig, handler):
        old = self.signals.get(sig)
        self.signals[sig] = handler
        return old

    def die(self, sig):
        self.died = sig
        raise Died(sig)

    def statvfs(self, p):
        return types.SimpleNamespace(f_bavail=self.free // 4096, f_frsize=4096)

    def popen(self, *a, **kw):
        if not self.popen_fn:
            raise AssertionError('unexpected popen')
        return self.popen_fn(*a, **kw)

    def spawn(self, argv, env):
        self.calls.append(('spawn', list(argv)))
        return self.spawn_fn(argv, env)

    def run(self, argv, timeout=3):
        self.calls.append(('run', list(argv)))
        return self.systemd.ctl(list(argv))

    def kill(self, pid, sig):
        self.calls.append(('kill', pid, sig))

    def ctl_calls(self, verb):
        return [c[1] for c in self.calls if c[0] == 'run' and len(c[1]) > 2 and c[1][2] == verb]


class FakeSystemd:
    """The user manager as far as b79limits sees it: systemd-run --scope, systemctl show/list-units/kill."""
    def __init__(self, h):
        self.h, self.units, self.procs = h, {}, {}
        self.file_faults, self.show_faults, self.refuse_create = {}, {}, False
        self.user = '/user.slice/user-1000.slice/user@1000.service'
        h.cg(self.user, {'memory.max': 'max', 'memory.swap.max': 'max', 'pids.max': 'max'})

    @staticmethod
    def parse(argv):
        i = argv.index('--')
        opts, inner = argv[1:i], argv[i + 1:]
        props, unit, slice_, flags, j = {}, None, None, set(), 0
        while j < len(opts):
            o = opts[j]
            if o == '-p':
                k, v = opts[j + 1].split('=', 1)
                props[k] = v
                j += 2
                continue
            if o.startswith('--unit='):
                unit = o[7:]
            elif o.startswith('--slice='):
                slice_ = o[8:]
            else:
                flags.add(o.split('=')[0])
            j += 1
        return unit, slice_ or 'app.slice', props, flags, inner

    def slice_path(self, slice_):
        return f'{self.user}/{slice_}'

    def create(self, unit, slice_, props, flags, pid):
        if unit in self.units or self.refuse_create:
            return None
        sl = self.slice_path(slice_)
        if not (Path(self.h.cg_root) / sl.lstrip('/') / 'memory.events').exists():
            self.h.cg(sl, {'memory.max': 'max', 'memory.swap.max': 'max', 'pids.max': 'max',
                           'memory.events': 'low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0'})
        path = f'{sl}/{unit}'
        files = {'cgroup.procs': f'{pid}', 'cgroup.controllers': 'cpu memory pids',
                 'memory.max': props.get('MemoryMax', 'max'), 'memory.swap.max': props.get('MemorySwapMax', 'max'),
                 'pids.max': props.get('TasksMax', 'max'),
                 'memory.oom.group': '1' if props.get('OOMPolicy') == 'kill' else '0',
                 'memory.current': str(8 * MiB), 'memory.peak': str(8 * MiB),
                 'memory.stat': f'anon {6 * MiB}\nfile {2 * MiB}\nshmem 0\nkernel {MiB}',
                 'memory.events': 'low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0',
                 'memory.swap.current': '0', 'pids.current': '1', 'pids.peak': '1', 'pids.events': 'max 0'}
        files.update(self.file_faults)
        self.h.cg(path, files)
        cgf = self.h.root / f'cgroup-{unit}'
        cgf.write_text(f'0::{path}\n')
        u = {'LoadState': 'loaded', 'ActiveState': 'active', 'Result': 'success',
             'RuntimeMaxUSec': fmt_span(props['RuntimeMaxSec']) if 'RuntimeMaxSec' in props else 'infinity',
             'TimeoutStopUSec': fmt_span(props['TimeoutStopSec']) if 'TimeoutStopSec' in props else '1min 30s',
             'OOMPolicy': props.get('OOMPolicy', 'stop'),
             'CollectMode': 'inactive-or-failed' if '--collect' in flags else 'inactive',
             'MemoryMax': props.get('MemoryMax', 'infinity'), 'MemorySwapMax': props.get('MemorySwapMax', 'infinity'),
             'TasksMax': props.get('TasksMax', '4915'), 'ActiveEnterTimestampMonotonic': str(int(self.h.t * 1e6)),
             '_path': path, '_cgfile': str(cgf), '_props': props, '_flags': flags}
        u.update(self.show_faults)
        self.units[unit] = u
        return u

    def end(self, unit, result):
        u = self.units.get(unit)
        if not u:
            return
        if result == 'oom-kill':
            for p in (u['_path'], os.path.dirname(u['_path'])):
                f = Path(self.h.cg_root) / p.lstrip('/') / 'memory.events'
                ev = dict(l.split() for l in f.read_text().split('\n') if l.strip())
                ev['oom'] = str(int(ev['oom']) + 1)
                ev['oom_kill'] = str(int(ev['oom_kill']) + 1)
                ev['oom_group_kill'] = str(int(ev['oom_group_kill']) + 1)
                f.write_text(''.join(f'{k} {v}\n' for k, v in ev.items()))
        shutil.rmtree(Path(self.h.cg_root) / u['_path'].lstrip('/'), ignore_errors=True)
        if u['CollectMode'] == 'inactive-or-failed':
            del self.units[unit]
        else:
            u.update(ActiveState='inactive' if result == 'success' else 'failed', Result=result)

    def ctl(self, argv):
        if argv[:2] != [self.h.systemctl, '--user']:
            return 1, '', 'not systemctl --user'
        verb = argv[2]
        if verb == 'show':
            props, unit = argv[argv.index('-p') + 1].split(','), argv[-1]
            u = self.units.get(unit) or {'LoadState': 'not-found', 'ActiveState': 'inactive', 'Result': 'success'}
            return 0, ''.join(f'{p}={u.get(p, "")}\n' for p in props), ''
        if verb == 'list-units':
            return 0, ''.join(f'{n} {u["LoadState"]} {u["ActiveState"]} running bridge79 graphics GPU runner\n'
                              for n, u in self.units.items() if n.startswith('b79g-')), ''
        if verb == 'kill':
            unit = argv[-1]
            if unit not in self.units:
                return 5, '', f'Unit {unit} not loaded.'
            p = self.procs.get(unit)
            if p and p.returncode is None:
                p.returncode = -9
            self.end(unit, 'signal')
            return 0, '', ''
        return 1, '', f'unexpected verb {verb}'


def make_spawn(h, runner, runner_pid=7777, direct=False):
    """systemd-run --scope as seen from the entry process: create the scope (or fail when the unit exists), then run
    `runner(inner_argv, env)` in this process as the scope's first process, then end the scope as the runner did."""
    L = h.L

    def spawn(argv, env):
        if direct:
            unit, u, inner = None, None, list(argv)
        else:
            unit, slice_, props, flags, inner = FakeSystemd.parse(argv)
            u = h.systemd.create(unit, slice_, props, flags, runner_pid)
            if u is None:
                return FakeProc(runner_pid, 1)       # systemd-run: unit exists / failed; nothing ran
        proc = FakeProc(runner_pid)
        if unit:
            h.systemd.procs[unit] = proc
        saved = (h.environ, h.my_pid, h.parent_pid, h.proc_cgroup)
        h.environ, h.my_pid, h.parent_pid = dict(env), runner_pid, saved[1]
        if u:
            h.proc_cgroup = u['_cgfile']
        try:
            proc.returncode = runner(inner, env)
            if unit:
                h.systemd.end(unit, 'success')
        except ScopeKill as k:
            if k.kind == 'oom':
                proc.returncode = -9
                h.systemd.end(unit, 'oom-kill')
            elif k.kind == 'timeout':
                h.t += int(u['_props']['RuntimeMaxSec'])
                proc.returncode = -15
                h.systemd.end(unit, 'timeout')
            elif k.kind == 'external':
                proc.returncode = -9
                h.systemd.end(unit, 'signal')
            # 'hang': the runner keeps running until someone kills the scope
        finally:
            h.environ, h.my_pid, h.parent_pid, h.proc_cgroup = saved
            L.CONTAINED = None
        return proc
    return spawn


class Stubs:
    """The lab harness and the journal, stubbed inside qual.py (orig or new): no device, no journalctl."""
    def __init__(self, q, L, gated, kill_at=None, kind=None, busy=False):
        self.q, self.L, self.gated, self.kill_at, self.kind, self.busy = q, L, gated, kill_at, kind, busy
        self.events, self.saved = [], {}

    def __enter__(self):
        q, L, st = self.q, self.L, self

        class Lock:
            def acquire(self, max_wait=3600, log=None):
                st.events.append(('acquire', max_wait))
                if st.busy:
                    raise RuntimeError('busy')

            def release(self):
                st.events.append(('release',))

        class Guard:
            soft = deadline = kernel = None

        class Watch:
            hit, lines = None, []

            def begin(self):
                st.events.append(('watch',))
                return self

            def close(self):
                pass

        def lab():
            ent = None
            if L.CONTAINED:
                ent = L.read_entry(L.entry_path(q.EVID, L.CONTAINED['unit']))
            st.events.append(('lab', L.CONTAINED is not None, (ent or {}).get('state')))
            q._LAB['Guard'] = Guard
            return types.SimpleNamespace(SharedLock=L.gated_lock(Lock) if st.gated else Lock)

        def run_step(ctx, sid):
            st.events.append(('step', sid))
            if sid == st.kill_at:
                raise ScopeKill(st.kind)
            row = {'status': 'pass'}
            if sid == 'S0':
                row['probe_exit'] = 0
            return q.finish_step(ctx, sid, row)
        repl = {'lab': lab, 'kernel_snapshot': lambda: (L.Lines(['k1']), L.Lines()), 'KernelWatch': Watch,
                'wait_ready': lambda ctx, max_wait=30: {'ready': True}, 'run_step': run_step,
                'build_of': lambda pins, release=None: '58'}
        for k, v in repl.items():
            self.saved[k] = getattr(q, k)
            setattr(q, k, v)
        return self

    def __exit__(self, *a):
        for k, v in self.saved.items():
            setattr(self.q, k, v)
        self.q._LAB.clear()


class PipeProc:
    """A child process stand-in with real pipes inside this process (no fork). Only its feeder thread writes to and
    closes the write ends, so a closed descriptor number reused by a later pipe is never written to."""
    def __init__(self, out=b'', err=b'', rc=0, close=True, pid=999999):
        r1, w1 = os.pipe()
        r2, w2 = os.pipe()
        self.stdout, self.stderr = os.fdopen(r1, 'rb'), os.fdopen(r2, 'rb')
        self._rc, self.pid, self.returncode, self.done, self.killed = rc, pid, None, close, False
        self._kill = threading.Event()

        def feed():
            try:
                for fd, data in ((w1, out), (w2, err)):
                    view = memoryview(data)
                    while view and not self._kill.is_set():
                        try:
                            n = os.write(fd, view[:65536])
                        except OSError:
                            break
                        view = view[n:]
                if not close:
                    self._kill.wait()
            finally:
                os.close(w1)
                os.close(w2)
        threading.Thread(target=feed, daemon=True).start()

    def kill_group(self):
        self.killed = True
        self._kill.set()

    def wait(self, timeout=None):
        self.returncode = -9 if self.killed and not self.done else self._rc
        return self.returncode

    def poll(self):
        return self.returncode


def png_bytes(w, h, data=None, ctype=6):
    def chunk(k, b):
        return struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b) & 0xffffffff)
    raw = data if data is not None else b''.join(b'\0' + b'\x80' * (w * 4) for _ in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, ctype, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


# ------------------------------------------------------------------------------------------- test groups
def group_patch(mk):
    text = (HERE / 'graphics79-limits.patch').read_text()
    built, files = mk.build(root=ORIG)
    check('P1 patch file is exactly what mkpatch builds from the published base', built == text,
          f'{len(text)} bytes, {text.count(chr(10) + "@@ ")} hunks')
    parsed = parse_patch(text)
    got = apply_patch(ORIG, parsed)
    check('P2 strict applier: every hunk applies at its line with exact context', set(got) == set(files) and
          all(got[k] == files[k] for k in files), sorted(got))
    for rel, t in got.items():
        p = NEW / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t)
    os.chmod(NEW / 'launch/eyelinux-gfx79', 0o755)
    bad = []
    for rel, t in got.items():
        if rel.endswith('.py') or rel == 'launch/eyelinux-gfx79':
            try:
                compile(t, rel, 'exec', dont_inherit=True)
            except SyntaxError as e:
                bad.append(f'{rel}: {e}')
    check('P3 every patched Python file compiles', not bad, bad or f'{len(got)} files')
    check('P4 tools/b79limits.py in the patch is limits/b79limits.py',
          (NEW / 'tools/b79limits.py').read_text() == (HERE / 'b79limits.py').read_text())
    oom = re.findall(r'oom_score_adj|OOMScoreAdjust=|choom|/proc/self/oom', text)
    check('P5 no OOM score change anywhere in the patch', not oom, oom)
    back = apply_patch(NEW, parsed, reverse=True)
    same = all((back[k] is None and not (ORIG / k).exists()) or back[k] == (ORIG / k).read_text() for k in back)
    check('P6 reverse patch restores every published file', same, sorted(back))
    drift = TMP / 'drift'
    for rel in mk.BASE:
        (drift / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ORIG / rel, drift / rel)
    (drift / 'qual.py').write_text((ORIG / 'qual.py').read_text().replace('Exit: 0 pass', 'Exit: 0 passes', 1))
    try:
        mk.build(root=drift)
        msg = None
    except SystemExit as e:
        msg = str(e)
    check('P7 a changed base file stops the build (no silent drift)', msg and 'changed since the proposal' in msg, msg)
    changed = {rel: [l for l in apply_diff_lines(ORIG / rel, NEW / rel)] for rel in
               ('tools/cpufix.py', 'tools/uapi_abi.py', 'launch/test_gfx79.py')}
    ok = all(ls and all('scratch' in l or "dir='/dev/shm'" in l for l in ls) for ls in changed.values())
    check('P8 cpufix, uapi_abi, test_gfx79: only the scratch directory moves off /dev/shm', ok,
          {k: len(v) for k, v in changed.items()})


def apply_diff_lines(a, b):
    import difflib
    return [l for l in difflib.unified_diff(a.read_text().splitlines(), b.read_text().splitlines(), lineterm='', n=0)
            if l[:1] in '+-' and not l.startswith(('+++', '---'))]


def group_units(L, h):
    caps = L.plan_caps('s2-d14', ['S0'], {'S0': {'timeout': 10, 'gpu': False}}, 5, h.now() + 56)
    check('C1 s2-d14 runtime is bounded to its slot (no tail), stop 2 s',
          caps['runtime_s'] in (55, 56) and caps['tail_s'] == 0 and caps['stop_s'] == 2, caps)
    c2 = L.plan_caps('smoke', ['S0'] * 3, {'S0': {'timeout': 100, 'gpu': True}}, 5, h.now() + 100)
    check('C2 smoke runtime: slot + 60 s, at most the design worst case', c2['runtime_s'] in (159, 160), c2)
    try:
        L.plan_caps('s2-d14', ['S0'], {'S0': {'timeout': 10, 'gpu': False}}, 50, h.now() + 20)
        e = None
    except L.ContainmentError as x:
        e = str(x)
    check('C3 runtime below the plan bound refuses', e and 'below the plan bound' in e, e)
    u = L.unit_name('58', 's2-d14', '20261221-140732', 4242)
    bad = []
    for args in (('5 8', 's2-d14', '20261221-140732', 1), ('58', 'other', '20261221-140732', 1),
                 ('58', 's2-d14', '2026-12-21', 1), ('../x', 'smoke', '20261221-140732', 1)):
        try:
            L.unit_name(*args)
            bad.append(args)
        except L.ContainmentError:
            pass
    check('C4 unit names: build, plan, stamp and entry pid; nothing else accepted',
          u == 'b79g-58-s2-d14-20261221-140732-p4242.scope' and not bad, u)
    a = L.scope_argv(u, caps, ['py', 'q', 'gpu'], 'b79g.slice')
    want = ['--user', '--scope', '--quiet', '--collect', f'--unit={u}', '--slice=b79g.slice', 'MemorySwapMax=0',
            f'MemoryMax={2 * GiB}', 'TasksMax=256', f'RuntimeMaxSec={caps["runtime_s"]}', 'TimeoutStopSec=2',
            'OOMPolicy=kill']
    check('C5 systemd-run argv: collect, slice, every cap, runner after --',
          all(w in a for w in want) and a[a.index('--') + 1:] == ['py', 'q', 'gpu'] and
          not any('OOMScore' in x for x in a), ' '.join(a[:8]))
    spans = {'1min 30s': 90, '55s': 55, '2s': 2, '500ms': 0.5, 'infinity': None, '3600000000': 3600, '1h 2min': 3720,
             '': None, 'x5s': None, '5 parsecs': None}
    res = {k: L.parse_timespan(k) for k in spans}
    check('C6 systemd time spans parse (human, bare microseconds, infinity)', res == spans, res)
    h.environ['B79G_SLICE'] = 'bad/slice'
    try:
        L.slice_from_env()
        e = None
    except L.ContainmentError as x:
        e = str(x)
    h.environ.pop('B79G_SLICE')
    check('C7 slice: b79g.slice by default, B79G_SLICE validated', e and L.slice_from_env() == 'b79g.slice', e)
    cases = [(None, 'oom-kill', 1, 55, False, False, 'memory'), (-9, None, 3, 55, False, True, 'memory'),
             (-15, 'timeout', 55, 55, False, False, 'timeout'), (-15, None, 54.5, 55, False, False, 'timeout'),
             (-9, None, 3, 55, True, False, 'timeout'), (-9, None, 3, 55, False, False, 'killed'),
             (-9, 'signal', 10, 55, False, False, 'killed')]
    got = [L.classify_end(*c[:6]) for c in cases]
    check('C8 classify_end: memory, timeout, killed', got == [c[6] for c in cases], got)


def fake_scope(h, faults=None, show=None, props=None, pid=7777):
    """A created scope with the runner as its only process, plus the runner's view (pid, cgroup file)."""
    L = h.L
    h.systemd.file_faults, h.systemd.show_faults = faults or {}, show or {}
    caps = L.plan_caps('s2-d14', ['S0'], {'S0': {'timeout': 10, 'gpu': False}}, 5, h.now() + 56)
    unit = L.unit_name('58', 's2-d14', '20261221-140732', h.my_pid)
    argv = L.scope_argv(unit, caps, ['x'])
    _, slice_, p, flags, _ = FakeSystemd.parse(argv)
    p.update(props or {})
    u = h.systemd.create(unit, slice_, p, flags, pid)
    h.systemd.file_faults, h.systemd.show_faults = {}, {}
    return unit, caps, u


@contextlib.contextmanager
def as_runner(h, u, pid=7777):
    saved = (h.my_pid, h.parent_pid, h.proc_cgroup)
    h.my_pid, h.parent_pid, h.proc_cgroup = pid, saved[0], u['_cgfile']
    try:
        yield
    finally:
        h.my_pid, h.parent_pid, h.proc_cgroup = saved


def group_verify(L, h):
    unit, caps, u = fake_scope(h)
    with as_runner(h, u):
        r = L.verify(unit, caps)
    check('V1 a correct scope passes every check', r['ok'] and len(r['checks']) == 17 and r['ends_mono'],
          r['problems'] or f'{len(r["checks"])} checks')
    h.systemd.units.pop(unit, None)
    faults = [
        ('V2 memory.max unlimited', {'memory.max': 'max'}, {}, None, 'memory.max'),
        ('V3 swap allowed', {'memory.swap.max': 'max'}, {}, None, 'memory.swap.max'),
        ('V4 pids.max above the cap', {'pids.max': '100000'}, {}, None, 'pids.max'),
        ('V5 memory.oom.group off', {'memory.oom.group': '0'}, {}, None, 'memory.oom.group'),
        ('V6 another process in the scope', {'cgroup.procs': '7777\n8888'}, {}, None, 'runner alone'),
        ('V7 pids controller missing', {'cgroup.controllers': 'cpu memory'}, {}, None, 'controllers'),
        ('V8 systemd RuntimeMaxSec infinite', {}, {'RuntimeMaxUSec': 'infinity'}, None, 'RuntimeMaxSec'),
        ('V9 systemd OOMPolicy stop', {}, {'OOMPolicy': 'stop'}, None, 'OOMPolicy'),
        ('V10 systemd MemorySwapMax infinite', {}, {'MemorySwapMax': 'infinity'}, None, 'MemorySwapMax'),
        ('V11 systemd TasksMax larger', {}, {'TasksMax': '4915'}, None, 'TasksMax'),
        ('V12 systemd TimeoutStopSec default 90 s', {}, {'TimeoutStopUSec': '1min 30s'}, None, 'TimeoutStopSec'),
        ('V13 not collected (no --collect)', {}, {'CollectMode': 'inactive'}, None, 'CollectMode'),
        ('V14 scope not active', {}, {'ActiveState': 'deactivating'}, None, 'ActiveState'),
        ('V15 scope activated long ago (pre-existing)', {}, {'ActiveEnterTimestampMonotonic': '1000000'}, None,
         'scope is new'),
        ('V16 systemd MemoryMax larger', {}, {'MemoryMax': str(8 * GiB)}, None, 'systemd MemoryMax'),
    ]
    for name, ff, sf, props, key in faults:
        h.t += 1
        unit, caps, u = fake_scope(h, ff, sf, props)
        with as_runner(h, u):
            r = L.verify(unit, caps)
        check(name + ' refuses', not r['ok'] and any(key in p for p in r['problems']), r['problems'][:2])
        h.systemd.units.pop(unit, None)
    unit, caps, u = fake_scope(h, {}, {}, {'MemoryMax': 'infinity'})
    h.cg(os.path.dirname(u['_path']), {'memory.max': str(GiB)})       # a tighter slice still bounds it
    with as_runner(h, u):
        f = Path(h.cg_root) / u['_path'].lstrip('/') / 'memory.max'
        f.write_text('max\n')
        r = L.verify(unit, caps)
    check('V17 effective limit along ancestors: a 1 GiB slice over an unlimited scope counts',
          any(c['check'] == 'memory.max' and c['ok'] for c in r['checks']), [c for c in r['checks']
                                                                           if c['check'] == 'memory.max'])
    h.cg(os.path.dirname(u['_path']), {'memory.max': 'max'})
    h.systemd.units.pop(unit, None)
    unit, caps, u = fake_scope(h)
    with as_runner(h, u):
        Path(u['_cgfile']).write_text('12:pids:/x\n0::/y\n')
        r = L.verify(unit, caps)
    check('V18 a hybrid cgroup v1/v2 process refuses', not r['ok'] and 'cgroup files' in str(r['problems']),
          r['problems'][:1])
    h.systemd.units.pop(unit, None)
    unit, caps, u = fake_scope(h)
    saved = h.systemd.ctl
    h.systemd.ctl = lambda argv: (1, '', 'Failed to connect to bus')
    with as_runner(h, u):
        r = L.verify(unit, caps)
    h.systemd.ctl = saved
    check('V19 systemctl unreachable refuses', not r['ok'] and 'systemd show' in str(r['problems']), r['problems'][:1])
    h.systemd.units.pop(unit, None)


def contain_env(h, L, unit, stamp, evid, outer=None):
    entry = L.entry_path(evid, unit)
    entry.parent.mkdir(parents=True, exist_ok=True)
    return dict(h.environ, B79G_SCOPE=unit, B79G_STAMP=stamp, B79G_ENTRY=str(entry),
                B79G_OUTER_PID=str(outer if outer is not None else h.my_pid), B79G_PARENT='{"warnings": []}')


def group_contain(L, h):
    evid = h.root / 'evid'
    plan, steps = ['S0'], {'S0': {'timeout': 10, 'gpu': False}}
    unit, caps, u = fake_scope(h)
    env0 = h.environ
    h.environ = contain_env(h, L, unit, '20261221-140732', evid)
    with as_runner(h, u):
        r = L.contain_inner(unit, '58', 's2-d14', plan, steps, 5, h.now() + 56, evid)
    ent = L.read_entry(L.entry_path(evid, unit))
    check('I1 contained: entry written, CONTAINED set, parent-death signal armed, start observed',
          r['ok'] and ent['state'] == 'contained' and L.CONTAINED and h.pdeath == signal.SIGKILL and
          ent['start']['memory_current'] == 8 * MiB and ent['slice_events'] is not None, r['problems'])
    left = L.scope_left()
    check('I2 the runner knows when its scope ends (S7 journal budget)', left and 50 < left <= 56.5 and
          L.snapshot_timeout() <= 30, left)
    L.CONTAINED, h.pdeath = None, None
    variants = [('I3 invalid stamp', {'B79G_STAMP': '2026'}, 'invalid B79G_STAMP'),
                ('I4 entry process is not the parent', {'B79G_OUTER_PID': '1'}, 'not the parent'),
                ('I5 unit of another run', {'B79G_SCOPE': unit.replace('-p4242', '-p4243')}, 'is not'),
                ('I6 entry file elsewhere', {'B79G_ENTRY': str(evid / 'x.json')}, 'B79G_ENTRY')]
    for name, change, key in variants:
        h.environ = dict(contain_env(h, L, unit, '20261221-140732', evid), **change)
        with as_runner(h, u):
            r = L.contain_inner(h.environ['B79G_SCOPE'], '58', 's2-d14', plan, steps, 5, h.now() + 56, evid)
        check(name + ' refuses before any check', not r['ok'] and key in str(r['problems']) and L.CONTAINED is None
              and h.pdeath is None, r['problems'][:1])
    h.environ = contain_env(h, L, unit, '20261221-140732', evid)
    shutil.rmtree(evid / '.entry')
    with as_runner(h, u):
        r = L.contain_inner(unit, '58', 's2-d14', plan, steps, 5, h.now() + 56, evid)
    check('I7 entry file not writable refuses', not r['ok'] and 'entry file' in str(r['problems']) and
          L.CONTAINED is None, r['problems'][-1:])
    h.environ = contain_env(h, L, unit, '20261221-140732', evid)
    h.systemd.units.pop(unit)
    h.t += 1
    h.pdeath = None
    unit2, caps2, u2 = fake_scope(h, {'memory.max': 'max'})
    h.environ = contain_env(h, L, unit2, '20261221-140732', evid)
    with as_runner(h, u2):
        r = L.contain_inner(unit2, '58', 's2-d14', plan, steps, 5, h.now() + 56, evid)
    ent = L.read_entry(L.entry_path(evid, unit2))
    check('I8 failed check: refusal recorded in the entry file, no parent-death signal', not r['ok'] and
          ent['state'] == 'refused' and h.pdeath is None and L.CONTAINED is None, r['problems'][:1])
    h.systemd.units.pop(unit2)
    h.environ = env0


def group_run_scoped(L, h):
    evid = h.root / 'evid-rs'
    plan, steps = ['S0'], {'S0': {'timeout': 10, 'gpu': False}}
    stamp = '20261221-150000'

    def runner(action):
        def run(inner, env):
            r = L.contain_inner(env['B79G_SCOPE'], '58', 's2-d14', plan, steps, 5, h.now() + 56, evid)
            if not r['ok']:
                return 2
            if action in ('oom', 'timeout', 'hang', 'external'):
                raise ScopeKill(action)
            return action
        return run

    def go(action, before=None, faults=None):
        h.t += 100
        h.calls.clear()
        unit = L.unit_name('58', 's2-d14', stamp, h.my_pid)
        caps = L.plan_caps('s2-d14', plan, steps, 5, h.now() + 56)
        h.systemd.file_faults = faults or {}
        h.spawn_fn = action if callable(action) and not isinstance(action, int) else make_spawn(h, runner(action))
        if before:
            before(unit)
        end = L.run_scoped(unit, caps, ['py', 'qual.py', 'gpu'], L.entry_path(evid, unit), stamp, 'b79g.slice',
                           {'warnings': []})
        h.systemd.file_faults = {}
        return unit, end

    def boom(argv, env):
        raise FileNotFoundError('systemd-run')
    unit, e = go(boom)
    check('R1 systemd-run missing: not-established, nothing else touched', e['state'] == 'not-established' and
          len(h.calls) == 1, e.get('error'))
    unit, e = go(0)
    check('R2 normal run: finished, exit passes through, entry file removed',
          e['state'] == 'finished' and e['rc'] == 0 and not L.entry_path(evid, unit).exists() and
          not h.ctl_calls('kill'), e['state'])
    unit, e = go(7)
    check('R3 any runner exit status passes through', e['state'] == 'finished' and e['rc'] == 7, e['rc'])
    unit, e = go(0, faults={'memory.max': 'max'})
    check('R4 runner refuses (bad scope): state refused, the runner printed it', e['state'] == 'refused' and
          e['rc'] == 2, e['state'])
    unit, e = go(lambda argv, env: FakeProc(7777, 6))
    check('R5 runner stopped before containment with exit 6: runner-exited, no extra refusal',
          e['state'] == 'runner-exited' and e['rc'] == 6 and not h.ctl_calls('show'), e['state'])
    unit, e = go(0, before=lambda u: h.systemd.create(u, 'b79g.slice', {'RuntimeMaxSec': '60'}, set(), 1234))
    check('R6 unit already exists: systemd-run fails; that unit is neither signalled nor queried',
          e['state'] == 'not-established' and not h.ctl_calls('kill') and not h.ctl_calls('show') and
          unit in h.systemd.units, e.get('error'))
    h.systemd.units.pop(unit, None)
    unit, e = go('oom')
    check('R7 OOM kill, unit collected: classified memory from the slice memory.events',
          e['state'] == 'killed' and e['reason'] == 'memory' and e['result'] is None and unit not in h.systemd.units,
          (e['state'], e['reason'], e['result']))
    unit, e = go('timeout')
    check('R8 RuntimeMaxSec reached: classified timeout', e['state'] == 'killed' and e['reason'] == 'timeout', e)
    unit, e = go('external')
    check('R9 killed for another reason: classified killed', e['state'] == 'killed' and e['reason'] == 'killed',
          e['reason'])
    t0 = h.t
    unit, e = go('hang')
    waited = h.t - t0 - 100
    kills = h.ctl_calls('kill')
    check('R10 runner outlives its scope: the entry kills exactly its own unit after runtime + 2 + 1 s',
          e['state'] == 'killed' and e['outer_killed'] and e['reason'] == 'timeout' and
          kills == [[h.systemctl, '--user', 'kill', '--signal=SIGKILL', unit]] and
          e['caps']['runtime_s'] + 3 <= waited <= e['caps']['runtime_s'] + 3.5, (round(waited, 1), kills))
    # SIGTERM to the entry process while its runner runs: only its own unit is killed, then it dies by SIGTERM
    h.systemd.create('b79g-58-smoke-20261221-140000-p999.scope', 'b79g.slice', {'RuntimeMaxSec': '60'}, set(), 999)

    def hang_then_term(argv, env):
        p = make_spawn(h, runner('hang'))(argv, env)

        def on_poll(proc):
            if proc.polls == 3:
                h.signals[signal.SIGTERM](signal.SIGTERM, None)
        p.on_poll = on_poll
        return p
    try:
        unit, e = go(hang_then_term)
        died = None
    except Died as d:
        died = d
    kills = h.ctl_calls('kill')
    check('R11 SIGTERM: own scope killed, the other run untouched, then SIGTERM default action',
          died is not None and h.died == signal.SIGTERM and len(kills) == 1 and '-p4242.scope' in kills[0][-1] and
          'b79g-58-smoke-20261221-140000-p999.scope' in h.systemd.units and
          h.signals[signal.SIGTERM] == signal.SIG_DFL, kills)
    h.systemd.units.pop('b79g-58-smoke-20261221-140000-p999.scope')
    h.died = None
    # SIGTERM before the runner wrote its entry: only the own child process is killed, no unit command

    def early_term(argv, env):
        p = FakeProc(7777)

        def on_poll(proc):
            if proc.polls == 2:
                h.signals[signal.SIGTERM](signal.SIGTERM, None)
        p.on_poll = on_poll
        return p
    try:
        go(early_term)
    except Died:
        pass
    check('R12 SIGTERM before the runner is contained: no unit command, own child killed',
          not h.ctl_calls('kill') and h.died == signal.SIGTERM, h.calls[-2:])
    h.died = None
    ok = True
    for args in (('show',), ('kill',)):
        for argv in h.ctl_calls(args[0]):
            ok = ok and L.UNIT_RX.match(argv[-1]) is not None
    check('R13 the entry side only ever names b79g units it created', ok)
    if INTEGRATED:
        target = L.entry_path(evid, unit)
        tmp = target.with_name(target.name + '.tmp')
        other = target.parent / 'someones-data'
        other.write_bytes(b'preserve me')
        def no_start(*args):
            raise AssertionError('handshake collision still spawned a helper')
        for name, path in (('entry', target), ('temporary', tmp)):
            for kind in ('regular', 'symlink', 'fifo'):
                if kind == 'regular':
                    path.write_bytes(b'unrelated')
                elif kind == 'symlink':
                    path.symlink_to(other)
                else:
                    os.mkfifo(path, 0o600)
                info = path.lstat()
                _, end = go(no_start)
                try:
                    L.write_entry(target, {'test': True})
                except FileExistsError:
                    rejected = True
                else:
                    rejected = False
                check('R14 ' + name + ' ' + kind + ' collision stops before spawn and cannot be replaced',
                      end['state'] == 'not-established' and rejected and other.read_bytes() == b'preserve me'
                      and os.path.samestat(info, path.lstat()) and L.read_entry(path) is None)
                path.unlink()
        def wrong_pid(argv, env):
            L.write_entry(target, dict(unit=unit, pid=999, outer_pid=h.my_pid, stamp=stamp))
            return FakeProc(7777, 0)
        _, end = go(wrong_pid)
        check('R15 unrelated handshake left intact', end['state'] == 'not-established'
              and L.read_entry(target)['pid'] == 999 and not h.ctl_calls('kill'))
        target.unlink()


def group_before(L, h):
    unit = L.unit_name('58', 's2-d14', '20261221-160000', h.my_pid)
    h.calls.clear()
    stop, par = L.before_scope(unit)
    check('B1 clear: no b79g unit, entry cgroup roomy', stop is None and par['cgroup'] == h.outer_cg and
          not par['problems'], par)
    h.systemd.create(unit, 'b79g.slice', {'RuntimeMaxSec': '60'}, set(), 1)
    stop, _ = L.before_scope(unit)
    check('B2 a unit of the same name exists: refused (2), not touched', stop and stop['exit'] == 2 and
          'already exists' in stop['error'] and not h.ctl_calls('kill'), stop)
    h.systemd.units.pop(unit)
    other = 'b79g-58-smoke-20261221-150000-p77.scope'
    h.systemd.create(other, 'b79g.slice', {'RuntimeMaxSec': '60'}, set(), 2)
    stop, _ = L.before_scope(unit)
    check('B3 another b79g scope still active: not ready (6)', stop and stop['exit'] == 6 and other in stop['error'],
          stop)
    h.systemd.units[other]['ActiveState'] = 'failed'
    stop, _ = L.before_scope(unit)
    check('B4 a failed, stopped b79g unit holds nothing: no obstacle', stop is None, stop)
    h.systemd.units.pop(other)
    saved = h.systemd.ctl
    h.systemd.ctl = lambda argv: (None, '', '')
    stop, _ = L.before_scope(unit)
    h.systemd.ctl = saved
    check('B5 systemctl list-units fails: refused', stop and stop['exit'] == 2, stop)
    Path(h.proc_cgroup).write_text('0::/user.slice/user-1000.slice/user@1000.service/b79g.slice/'
                                   'b79g-58-full-20261221-150000-p1.scope\n')
    stop, _ = L.before_scope(unit)
    check('B6 entry process inside a b79g scope (nested run): refused', stop and stop['exit'] == 2 and
          'nested' in stop['error'], stop)
    Path(h.proc_cgroup).write_text(f'0::{h.outer_cg}\n')
    h.cg(h.outer_cg, {'pids.max': '8'})
    stop, par = L.before_scope(unit)
    check('B7 entry process cgroup too tight (pids.max 8): refused', stop and stop['exit'] == 2 and
          'pids_max 8' in stop['error'], stop)
    h.cg(h.outer_cg, {'pids.max': '512', 'memory.max': str(4 * GiB)})
    h.lims['AS'] = (8 * GiB, 8 * GiB)
    stop, par = L.before_scope(unit)
    check('B8 parent caps recorded; a finite RLIMIT_AS is a warning (inherited by the runner)', stop is None and
          par['memory_max'] == 4 * GiB and par['pids_max'] == 512 and any('RLIMIT_AS' in w for w in par['warnings']),
          par['warnings'])
    h.lims['AS'] = (-1, -1)
    h.cg(h.outer_cg, {'pids.max': 'max', 'memory.max': 'max'})


def group_guard(L, h):
    lim = dict(L.LIMITS)
    c = {'caps': {'memory_max': 1000, 'tasks_max': 100}}
    cases = [({'memory_held': 950, 'pids_current': 1}, 100 * GiB, 'mem-scope'),
             ({'memory_held': 100, 'memory_current': 990, 'pids_current': 1}, 100 * GiB, None),
             ({'memory_held': 100, 'pids_current': 95}, 100 * GiB, 'tasks-scope'),
             ({'memory_held': 100, 'pids_current': 1}, 8 * GiB, 'mem-low'),
             (None, 100 * GiB, None), (None, 8 * GiB, 'mem-low')]
    got = [L.scope_reason(dict(c, obs=o) if o else None, a, lim) for o, a, _ in cases]
    check('G1 guard decisions: held memory, tasks, system floor; page cache alone never stops',
          got == [x[2] for x in cases], got)
    path = '/user.slice/user-1000.slice/user@1000.service/b79g.slice/guard.scope'
    h.cg(path, {'memory.current': '1000', 'memory.stat': 'anon 300\nfile 700\nshmem 200\nkernel 10',
                'memory.peak': '1200', 'memory.events': 'max 3\noom 0\noom_kill 0', 'pids.current': '4',
                'pids.peak': '9', 'pids.events': 'max 0'})
    o = L.observe(path)
    check('G2 observe: held = current - (file - shmem); peaks and events', o['memory_held'] == 500 and
          o['memory_peak'] == 1200 and o['pids_peak'] == 9 and o['memory_events']['max'] == 3, o)
    if INTEGRATED:
        h.cg(path, {'memory.events': 'oom_kill 7\noom_kill 0'})
        check('G4 conflicting event counters refuse', L.observe(path)['memory_events'] is None)
        h.cg(path, {'memory.events': 'high 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0',
                    'memory.swap.current': '0'})
        sample = L.observe(path)
        caps = {'memory_max': 2000, 'tasks_max': 16}
        check('G5 complete quiet sample passes', L.observation_problem(sample, caps) is None)
        for key, bad in (('memory_peak', 999), ('pids_peak', None), ('memory_current', True),
                         ('memory_peak', 2001), ('swap_current', 1), ('swap_current', False),
                         ('memory_events', {}), ('pids_events', {'max': 1}),
                         ('memory_events', dict(sample['memory_events'], oom=1)),
                         ('memory_events', dict(sample['memory_events'], high=1))):
            check('G6 missing, invalid or pressured sample ' + key + ' ' + str(bad),
                  L.observation_problem(dict(sample, **{key: bad}), caps))

    class Base(threading.Thread):
        def __init__(self):
            super().__init__(daemon=True)
            self.stop, self.rows, self.over = threading.Event(), [], None

        def run(self):
            while not self.stop.is_set():
                self.rows.append({'C': 40})
                self.stop.wait(0.01)
    h.cg(path, {'memory.current': '980', 'memory.stat': 'anon 970\nfile 10\nshmem 0'})
    L.CONTAINED = {'cgroup': path, 'caps': {'memory_max': 1000, 'tasks_max': 100}}
    g = L.limited_guard(Base, dict(lim, hz=50))()
    g.start()
    t0 = time.monotonic()
    while (g.over is None or not any('limits' in r for r in g.rows)) and time.monotonic() - t0 < 3:
        time.sleep(0.02)
    g.stop.set()
    g.join(2)
    L.CONTAINED = None
    check('G3 ScopeGuard stops the trial at 0.9 x MemoryMax and logs limits in the sensor rows',
          g.over == 'mem-scope' and any('limits' in r for r in g.rows), (g.over, g.rows[-1:]))


def next_second():
    """Runs within one second share a stamp and so a run directory: start each emulated run in a new second."""
    s = time.strftime('%Y%m%d-%H%M%S')
    while time.strftime('%Y%m%d-%H%M%S') == s:
        time.sleep(0.05)


def group_qual(L, h, QO, QN):
    # ---------------- direct entry, contained, paired 56 s slot
    until = dt.datetime.fromtimestamp(time.time() + 56).isoformat(timespec='seconds')
    h.calls.clear()
    h.spawn_fn = make_spawn(h, lambda inner, env: QN.main(inner[3:]))
    next_second()
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    objs = json_objects(out)
    spawn = [c[1] for c in h.calls if c[0] == 'spawn']
    argv = spawn[0] if spawn else []
    rt = int(next((a.split('=')[1] for a in argv if a.startswith('RuntimeMaxSec=')), 0))
    run = QN.EVID / Path(objs[-1]['run']).name if objs else None
    v = json.loads((run / 'verdict.json').read_text()) if run else {}
    con = (v.get('guards') or {}).get('containment') or {}
    check('Q1 direct entry: one scope, runner inside, exit and summary as before', rc == 0 and len(objs) == 1 and
          objs[0]['verdict'] == 'pass' and len(spawn) == 1, (rc, [o.get('verdict') for o in objs]))
    check('Q2 paired slot 56 s: RuntimeMaxSec within the slot, TimeoutStopSec 2, --collect, own slice',
          47 <= rt <= 56 and 'TimeoutStopSec=2' in argv and '--collect' in argv and '--slice=b79g.slice' in argv,
          (rt, [a for a in argv if a.startswith('--')]))
    lab = [e for e in st.events if e[0] == 'lab']
    order = [e[0] for e in st.events]
    check('Q3 containment verified before the lab harness, the lock and any step', lab == [('lab', True, 'contained')]
          and order.index('lab') < order.index('acquire') < order.index('step'), order[:5])
    check('Q4 verdict records the scope, its checks, start and end use; tools include b79limits',
          con.get('state') == 'contained' and con.get('end') and len(con.get('checks', [])) == 17 and
          any('b79limits' in k for k in v.get('tools', {})) and v['guards'].get('limits'), sorted(con)[:6])
    check('Q5 S2-d14 receipt and LATEST pointer written as before', (run / 'S2-d14/receipt.json').is_file() and
          json.loads((QN.EVID / 'LATEST-s2d14-58.json').read_text())['run'] == run.name, run.name)
    check('Q6 entry file removed after the run; nothing signalled', not list((QN.EVID / '.entry').glob('*.json'))
          and not h.ctl_calls('kill'), h.ctl_calls('kill'))
    # ---------------- the same run without the patch: same summary and verdict apart from the additions
    with Stubs(QO, L, gated=False):
        rc_o, out_o = run_cli(QO, ['gpu', 's2-d14', '--until', until])
    oo = json_objects(out_o)
    vo = json.loads((QO.EVID / Path(oo[-1]['run']).name / 'verdict.json').read_text())
    norm = lambda o: dict(o, run=Path(o['run']).name.rsplit('-', 2)[0])
    extra_keys = set(v) ^ set(vo)
    gk = set(v['guards']) - set(vo['guards'])
    tk = {k.replace(f'/{TMP.name}/new/', '/') for k in v['tools']} - {
        k.replace(f'/{TMP.name}/orig/', '/') for k in vo['tools']}
    same_steps = {k: s.get('status') for k, s in v['step_results'].items()} == \
        {k: s.get('status') for k, s in vo['step_results'].items()}
    check('Q7 output contract: summary identical to the unpatched runner; verdict only gains guards.limits, '
          'guards.containment and the b79limits tool hash', rc == rc_o and norm(objs[0]) == norm(oo[0]) and
          not extra_keys and gk == {'limits', 'containment'} and len(tk) == (2 if INTEGRATED else 1) and same_steps,
          (extra_keys, gk, tk))
    # ---------------- refusals
    cases = []
    h.calls.clear()

    def no_systemd(argv, env):
        raise FileNotFoundError('/usr/bin/systemd-run')
    h.spawn_fn = no_systemd
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    o = json_objects(out)
    cases.append(('Q8 no systemd-run: refused, exit 2, no run, no lab', rc == 2 and len(o) == 1 and
                  o[0]['verdict'] == 'refused' and o[0]['error'].startswith('containment: ') and
                  not [e for e in st.events if e[0] == 'lab'], o))
    h.systemd.file_faults = {'memory.max': 'max'}
    h.spawn_fn = make_spawn(h, lambda inner, env: QN.main(inner[3:]))
    runs0 = set(QN.EVID.iterdir())
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    h.systemd.file_faults = {}
    o = json_objects(out)
    cases.append(('Q9 scope present but unverified: exactly one refusal line, exit 2, no device, no run dir',
                  rc == 2 and len(o) == 1 and 'memory.max' in o[0]['error'] and not st.events and
                  set(QN.EVID.iterdir()) == runs0, o))
    h.environ['B79G_SCOPE'] = 'b79g-58-s2-d14-20261221-140732-p1.scope'
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    h.environ.pop('B79G_SCOPE')
    o = json_objects(out)
    cases.append(('Q10 scope variable set outside any scope: refused, exit 2, no lab', rc == 2 and len(o) == 1 and
                  o[0]['verdict'] == 'refused' and not st.events, o))
    other = 'b79g-58-smoke-20261221-150000-p77.scope'
    h.systemd.create(other, 'b79g.slice', {'RuntimeMaxSec': '60'}, set(), 2)
    h.calls.clear()
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    h.systemd.units.pop(other)
    o = json_objects(out)
    cases.append(('Q11 another contained run active: not-ready, exit 6, no spawn', rc == 6 and len(o) == 1 and
                  o[0]['verdict'] == 'not-ready' and not [c for c in h.calls if c[0] == 'spawn'], o))
    h.spawn_fn = make_spawn(h, lambda inner, env: QN.main(inner[3:]))
    with Stubs(QN, L, gated=True, busy=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    o = json_objects(out)
    cases.append(('Q12 lock busy inside the scope: not-ready 6, same message as before', rc == 6 and
                  o == [{'verdict': 'not-ready', 'exit': 6, 'error': 'shared GPU lock busy'}], o))
    h.free = 1 * GiB
    with Stubs(QN, L, gated=True) as st:
        rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
    h.free = 100 * GiB
    o = json_objects(out)
    cases.append(('Q13 evidence space short: not-ready 6 before the lab harness', rc == 6 and len(o) == 1 and
                  'evidence file system' in o[0]['error'] and not st.events, o))
    for name, ok, d in cases:
        check(name, ok, d)
    # ---------------- the scope ends the runner
    for kind, reason, label in (('oom', 'memory', 'Q14 OOM kill in S2-d14'), ('timeout', 'timeout',
                                                                              'Q15 RuntimeMaxSec in S2-d14'),
                                ('hang', 'timeout', 'Q16 runner outlives its scope (entry kills it)')):
        h.calls.clear()
        h.spawn_fn = make_spawn(h, lambda inner, env: QN.main(inner[3:]))
        next_second()
        with Stubs(QN, L, gated=True, kill_at='S2-d14', kind=kind):
            rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
        o = json_objects(out)
        last = o[-1] if o else {}
        run = QN.EVID / Path(last.get('run', 'x')).name
        v = json.loads((run / 'verdict.json').read_text()) if (run / 'verdict.json').exists() else {}
        rec = json.loads((run / 'S2-d14/receipt.json').read_text()) if (run / 'S2-d14/receipt.json').exists() else {}
        sbs = last.get('status_by_step', {})
        check(f'{label}: safety stop {reason}, exit 5, steps kept, receipt and verdict written',
              rc == 5 and len(o) == 1 and last.get('safety_kind') == reason and
              sbs == {'S0': 'pass', 'S2-sys': 'pass', 'S2-d14': 'safety-stop', 'S7': 'skipped'} and
              rec.get('status') == 'safety-stop' and v['guards']['containment']['ended']['reason'] == reason,
              (rc, last.get('safety_kind'), sbs))
    # ---------------- unchanged commands: byte-identical output and exit
    frozen = time.time()
    fixed = types.SimpleNamespace(time=lambda: frozen, strftime=time.strftime, monotonic=time.monotonic,
                                  sleep=time.sleep, localtime=time.localtime)
    past = '2025-12-21T10:00:00'
    cmds = [['plan', 'smoke'], ['plan', 'full'], ['plan', 's2-d14'], ['plan', 'x'], ['ref58'], [], ['bogus'], ['gpu'],
            ['gpu', 'x'], ['gpu', 'smoke'], ['gpu', 's2-d14', '--until', past], ['gpu', 'full', '--until', 'xx'],
            ['compare'], ['compare', 'no-such-run'], ['compare', Path(RUN58).name]]
    diffs = []
    h.calls.clear()
    for cmd in cmds:
        res = []
        for q in (QO, QN):
            saved = q.time, q.build_of
            q.time, q.build_of = fixed, (lambda pins, release=None: '58')
            try:
                rc, out = run_cli(q, cmd)
            finally:
                q.time, q.build_of = saved
            res.append((rc, out.replace(str(ORIG), '<ROOT>').replace(str(NEW), '<ROOT>')))
        if res[0] != res[1]:
            diffs.append(cmd)
    check('Q17 plan, ref58, usage, gpu argument/slot errors and compare: identical output and exit', not diffs,
          diffs or f'{len(cmds)} commands')
    check('Q18 none of these commands started a scope or called systemctl', not h.calls, h.calls[:2])
    pins = QN.load_pins()
    fake_so = h.root / 'd14.so'
    fake_so.write_bytes(b'not the driver')
    g = [q.d14_guard(pins, so=fake_so, dirp=h.root, icd=h.root / 'icd.json', env={}, write_icd=False)
         for q in (QO, QN)]
    check('Q19 d14-guard: identical result', g[0] == g[1], g[0].get('ok'))
    if INTEGRATED:
        h.spawn_fn = make_spawn(h, lambda inner, env: QN.main(inner[3:]))
        original = L.observe_end
        def late_pressure():
            path = L.CONTAINED['cgroup']
            h.cg(path, {'pids.events': 'max 1'})
            return original()
        next_second()
        until = dt.datetime.fromtimestamp(time.time() + 56).isoformat(timespec='seconds')
        try:
            L.observe_end = late_pressure
            with Stubs(QN, L, gated=True):
                rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
        finally:
            L.observe_end = original
        last = json_objects(out)[-1]
        ptr = json.loads((QN.EVID / 'LATEST-s2d14-58.json').read_text())
        check('Q20 late task pressure overrides passing scenes and the success pointer',
              rc == 5 and last.get('safety_kind') == 'resources' and set(last['status_by_step'].values()) == {'pass'}
              and ptr['status'] == 'safety-stop' and ptr['run'] == Path(last['run']).name, last)
        h.systemd.file_faults = {'memory.swap.current': '-'}
        try:
            with Stubs(QN, L, gated=True) as st:
                rc, out = run_cli(QN, ['gpu', 's2-d14', '--until', until])
        finally:
            h.systemd.file_faults = {}
        check('Q21 missing initial swap counter refuses before the lab', rc == 2 and not st.events
              and 'invalid swap counter' in out, out)


def group_runtime(L, h, q):
    """Feed synthetic runs from the actual producer into both downstream decisions."""
    gate = q.evidence_gate
    probe = load('probe_promotion', NEW / 'probe.py')
    h.spawn_fn = make_spawn(h, lambda args, env: q.main(args[3:]))
    saved = q.EVID
    try:
        def synth(build, subset, partial=False):
            q.EVID = Path(tempfile.mkdtemp(prefix='fixture-', dir=TMP))
            deadline = dt.datetime.fromtimestamp(time.time() + 480).isoformat(timespec='seconds')
            argv = ['gpu', subset, '--until', deadline]
            if partial:
                argv.extend(['--steps', 'S2-sys'])
            with Stubs(q, L, gated=True):
                q.build_of = lambda *a, **kw: build
                rc, out = run_cli(q, argv)
            final = json_objects(out)[-1]
            if not final.get('run'):
                raise AssertionError(f'no {subset} output for synthetic {build} (exit {rc}) {str(final)[:380]}')
            name = Path(final['run']).name
            f = q.EVID / name / 'verdict.json'
            v = gate.read_json(f)
            v['release'] = q.load_pins()['kernels'][build]['release']
            f.write_text(json.dumps(v))
            return rc, f, v

        for subset in ('smoke', 'full'):
            rc, path, v = synth('79', subset)
            def assessment():
                p = probe.Probe({}, release=v['release'], evidence=q.EVID)
                return p.runtime('79', v['userspace'])['status']
            check('P9 complete supervised mock ' + subset + ' accepted',
                  rc == 0 and assessment() == 'qualified', (rc, assessment()))
            for key in ('guards', 'tools', 'step_results', 'status_by_step'):
                drop = dict(v)
                del drop[key]
                path.write_text(json.dumps(drop))
                check('P10 incomplete ' + subset + ' without ' + key + ' cannot qualify',
                      assessment() == 'untested')
            path.write_text(json.dumps(dict(v, verdict='safety-stop', safety_kind='memory')))
            check('P11 ' + subset + ' memory stop counts as failure', assessment() == 'failed')
            rc, path, v = synth('79', subset, partial=True)
            check('P12 selected steps cannot qualify ' + subset,
                  rc == 6 and v['verdict'] == 'incomplete' and assessment() == 'untested', (rc, v['verdict']))
            path.write_text(json.dumps(dict(v, verdict='pass', exit=0)))
            check('P13 false pass for ' + subset + ' cannot qualify', assessment() == 'untested')
        rc, path, v = synth('58', 'smoke')
        ctx = types.SimpleNamespace(fp=v['userspace'], out=None, exclude=None)
        check('P14 passing 58 complete reference found', q.find_ref(ctx, 'S2-sys') is not None)
        path.write_text(json.dumps(dict(v, verdict='safety-stop', safety_kind='kernel')))
        check('P15 step in a stopped run cannot supply a reference', q.find_ref(ctx, 'S2-sys') is None)
        path.write_text('{"status":"fail","status":"pass"}')
        check('P16 duplicate keys refuse', gate.read_json(path) is None)
        path.unlink()
        os.mkfifo(path, 0o600)
        check('P17 named pipe refuses without opening', gate.read_json(path) is None)
        def kill_late(args, env):
            if q.main(args[3:]) != 0:
                raise AssertionError('expected a successful preliminary result')
            partial = next(q.EVID.glob('*/verdict.json'))
            v = gate.read_json(partial)
            check('P18 unconfirmed result is ineligible even if the verdict says pass',
                  v['verdict'] == 'pass' and not gate.complete(v, partial.parent.name)
                  and not (q.EVID / 'LATEST-s2d14-58.json').exists())
            raise ScopeKill('oom')
        h.spawn_fn = make_spawn(h, kill_late)
        rc, path, v = synth('58', 's2-d14')
        ptr = gate.read_json(q.EVID / 'LATEST-s2d14-58.json')
        check('P19 killed after result cannot publish a pass', rc == 5 and v['safety_kind'] == 'memory'
              and ptr['status'] == 'safety-stop' and not gate.complete(v, path.parent.name), (rc, ptr))
        h.spawn_fn = make_spawn(h, lambda args, env: q.main(args[3:]))
        q.EVID = Path(tempfile.mkdtemp(prefix='fixture-', dir=TMP))
        with Stubs(q, L, gated=True) as st:
            def no_log():
                bad = L.Lines()
                bad.status = 'failed'
                return bad, bad
            q.kernel_snapshot = no_log
            deadline = dt.datetime.fromtimestamp(time.time() + 56).isoformat(timespec='seconds')
            rc, out = run_cli(q, ['gpu', 's2-d14', '--until', deadline])
        check('P20 failed opening journal prevents all steps', rc == 2 and
              not any(event[0] in ('watch', 'step') for event in st.events), (rc, st.events))
    finally:
        q.EVID = saved


def group_ast(QO, QN):
    to = ast.parse((ORIG / 'qual.py').read_text())
    tn = ast.parse((NEW / 'qual.py').read_text())
    fo = {n.name: n for n in to.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    fn = {n.name: n for n in tn.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    changed = {k for k in fo if k in fn and ast.dump(fo[k]) != ast.dump(fn[k])}
    added = set(fn) - set(fo)
    check('A1 qual.py: only the intended functions change or are added',
          changed == {'lab', 'run_s0', 'run_tso', 'eval_s2', 'eval_s3', 'run_s7', 'cmd_gpu', 'write_verdict',
                      'tool_hashes'} | ({'find_ref', 'eval_s1', 'dump'} if INTEGRATED else set()) and added == {
                                                    'limits', 'output_problems', 'gpu_outer', 'scope_ended',
                                                    'scope_record'} | ({'write_pointer', 'complete_scope'}
                                                    if INTEGRATED else set()) and not set(fo) - set(fn), (changed, added))

    def names(node):
        out = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name):
                out.add(n.id)
            elif isinstance(n, ast.Attribute):
                out.add(n.attr)
        return out
    scope_api = {'contain_inner', 'run_scoped', 'before_scope', 'gpu_outer', 'scope_ended', 'unit_name'}
    users = {k for k, n in fn.items() if names(n) & scope_api}
    check('A2 only cmd_gpu and its entry side (gpu_outer) reach the scope API', users == {'cmd_gpu', 'gpu_outer'},
          users)
    body = ast.get_source_segment((NEW / 'qual.py').read_text(), fn['cmd_gpu'])
    pos = [body.find(s) for s in ('gpu_outer(', 'contain_inner(', 'preflight(', 'gfx = lab()', 'SharedLock()',
                                   'acquire(', 'Ctx(')]
    check('A3 cmd_gpu order: entry side, containment, preflight, lab, lock, run', all(p > 0 for p in pos) and
          pos == sorted(pos), pos)
    def funcs(tree, pre=''):
        out = {}
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                out[pre + n.name] = ast.dump(n) if isinstance(n, ast.FunctionDef) else None
                if isinstance(n, ast.ClassDef):
                    out.update(funcs(n, pre + n.name + '.'))
        return out
    po, pn = funcs(ast.parse((ORIG / 'probe.py').read_text())), funcs(ast.parse((NEW / 'probe.py').read_text()))
    diff = sorted(k for k in set(po) | set(pn) if po.get(k) != pn.get(k))
    check('A4 probe.py: only Probe.runtime changes',
          diff == ['Probe.runtime'], diff)
    check('A5 main(), cmd_cpu, cmd_plan, cmd_compare, d14_guard unchanged (no scope for cpu, plan, compare, guard)',
          not ({'main', 'cmd_cpu', 'cmd_plan', 'cmd_compare', 'd14_guard'} & changed))


def group_helpers(L, h, QN):
    saved = (L._exited, L.kill_group)
    killed = []
    procs = {}

    def popen_with(**kw):
        def popen(*a, **k):
            p = PipeProc(**kw)
            procs[p.pid] = p
            return p
        return popen

    def kill(pid, sig=signal.SIGKILL):
        killed.append(pid)
        procs[pid].kill_group()
        return True
    L.kill_group = kill
    L._exited = lambda pid: procs[pid].done
    try:
        h.popen_fn = popen_with(out=b'hello', err=b'e')
        r = L.bounded_run(['x'], timeout=2)
        a = r['status'] == 'ok' and r['stdout'] == b'hello' and r['stderr'] == b'e'
        h.popen_fn = popen_with(out=b'x' * 200000)
        r = L.bounded_run(['x'], timeout=5, cap=1000)
        b = r['status'] == 'output-cap' and len(r['stdout']) == 1000 and r['stdout_bytes'] > 1000
        h.popen_fn = popen_with(out=b'part', close=False)
        procs.clear()
        r = L.bounded_run(['x'], timeout=0.3)
        c = r['status'] == 'timeout' and r['stdout'] == b'part'
        def held(*a, **k):
            p = PipeProc(out=b'x', close=False)
            p.done = True
            procs[p.pid] = p
            return p
        h.popen_fn = held
        r = L.bounded_run(['x'], timeout=5, grace=0.2)
        d = r['status'] == 'held-open'
        check('H1 bounded_run: ok, output cap, timeout, pipe held open by a descendant; session killed each time',
              a and b and c and d and len(killed) == 4, (a, b, c, d, len(killed)))
        # run_s0 and run_tso on bounded captures
        ctx = QN.Ctx(h.root / 'ctx', '58', QN.load_pins(), soft=True)
        h.popen_fn = popen_with(out=json.dumps({'failed': []}).encode(), rc=0)
        s0 = QN.run_s0(ctx, 'S0')
        h.popen_fn = popen_with(out=json.dumps({'failed': ['runtime.latest_gpu_run']}).encode(), rc=1)
        s1 = QN.run_s0(ctx, 'S0b')
        check('H2 S0 on the bounded capture: pass, re-qualify rule kept', s0['status'] == 'pass' and
              s0['probe_exit'] == 0 and s1['status'] == 'pass' and s1['notes'], (s0['status'], s1['notes']))
        t = QN.STEPS['S0']['timeout']
        QN.STEPS['S0']['timeout'] = 0.3
        h.popen_fn = popen_with(out=b'{', close=False)
        s3 = QN.run_s0(ctx, 'S0d')
        QN.STEPS['S0']['timeout'] = t
        check('H3 S0 probe hangs: unavailable with a note, no exception', s3['status'] == 'unavailable' and
              s3['probe_exit'] is None and 'timeout' in s3['notes'][0], s3['notes'])
        x86 = QN.X86_SHA
        QN.X86_SHA = {}
        h.popen_fn = popen_with(out=b'{"get_after": 1}\n')
        t1 = QN.run_tso(ctx, 'T1', with_litmus=False)
        h.popen_fn = popen_with(out=b'x' * 100000)
        t2 = QN.run_tso(ctx, 'T2', with_litmus=False)
        QN.X86_SHA = x86
        check('H4 tso-probe on the bounded capture: pass; flooding output is a regression, not a hang',
              t1['status'] == 'pass' and t2['status'] == 'regression', (t1['status'], t2['status']))
    finally:
        L._exited, L.kill_group = saved
        h.popen_fn = None
    # evaluators: truncated evidence text is a problem of its own
    lim0 = dict(L.LIMITS)
    L.LIMITS.update(text_head=1024, text_tail=1024)
    try:
        out = h.root / 'S3-x'
        out.mkdir()
        (out / 'stdout.txt').write_text('{"glmatrix": "1.0"}\n' + 'y' * 4000 + '\n')
        ctx = QN.Ctx(h.root / 'ctx2', '58', QN.load_pins(), soft=True)
        s = QN.eval_s3(ctx, 'S3-x', out, {'status': 'ok', 'rc': 0}, 'soft', [])
        out2 = h.root / 'S2-x'
        out2.mkdir()
        (out2 / 'stdout.txt').write_text('z' * 5000)
        (out2 / 'stderr.txt').write_text('')
        meta = {'driver': 'lvp', 'refkey': 'S2-x', 'size': 'cpu', 'validation': False, 'uses': ['vulkan'],
                'argv': [], 'env': {}}
        s2 = QN.eval_s2(ctx, 'S2-x', out2, {'status': 'ok', 'rc': 0}, meta)
        check('H5 evaluators read at most head + tail and report the cut as a problem',
              any('only the first 1024' in p for p in s['problems']) and s['status'] != 'pass' and
              any('stdout is 5000 bytes' in p for p in s2['problems']), (s['problems'][-1:], s2['problems'][-1:]))
    finally:
        L.LIMITS.clear()
        L.LIMITS.update(lim0)
    ctx = QN.Ctx(h.root / 'ctx3', '58', QN.load_pins(), soft=True)
    snap = QN.kernel_snapshot
    a, b = L.Lines(['l1']), L.Lines()
    a2, b2 = L.Lines(['l1']), L.Lines()
    a2.status = b2.status = 'timeout'
    QN.kernel_snapshot = lambda: (a2, b2)
    s7a = QN.run_s7(ctx, (a, b), None, 'S7a')
    QN.kernel_snapshot = lambda: (L.Lines(['l1', 'usb 1-1: new device']), L.Lines())
    s7b = QN.run_s7(ctx, (a, b), None, 'S7b')
    QN.kernel_snapshot = snap
    check('H6 S7: a journal read cut short is unavailable, never a pass; a full read passes as before',
          s7a['status'] == 'unavailable' and 'kernel journal read: timeout' in s7a['problems'][-1] and
          s7b['status'] == 'pass', (s7a['status'], s7b['status']))
    # journal streaming and the bounded watch
    lines = [json.dumps({'MESSAGE': f'm{i}', 'PRIORITY': '6'}) for i in range(5)] + \
        [json.dumps({'MESSAGE': 'bad', 'PRIORITY': '3'}), json.dumps({'MESSAGE': list(b'raw\xffbytes'),
                                                                       'PRIORITY': '6'}),
         json.dumps({'MESSAGE': 'x' * 500, 'PRIORITY': '6'})]
    data = ('\n'.join(lines) + '\n').encode()
    kl = []
    a, e = L.kernel_snapshot(keep=3, max_line=200, timeout=2, popen=lambda *x, **k: PipeProc(out=data),
                             kill=lambda pid: kl.append(pid))
    check('H7 kernel snapshot keeps a bounded tail and reports over-long lines',
          list(a) == ['m4', 'bad', 'raw�bytes'] and list(e) == ['bad'] and a.total == 7 and a.truncated and
          (a.status == 'invalid' and not kl if INTEGRATED else a.status == 'ok' and kl), (list(a), a.total, a.status))
    if INTEGRATED:
        okrow = b'{"MESSAGE":"normal","PRIORITY":"6"}\n'
        words = ('changed', 'change', 'changes', 'changing', 'default', 'defaults')
        alerts = ('hang', 'GPU timeout', 'hung task', 'hangcheck', 'kernel panic',
                  'pagefault', 'segfault', 'fault', 'default device hung', 'RTKit')
        check('H7a ordinary words are benign only at non-error levels',
              all(not QN.kernel_line_stops(w) and QN.kernel_line_stops(w, 3) for w in words)
              and all(QN.kernel_line_stops(w) for w in alerts))
        for name, raw, exitcode, budget, keep, want in [
                ('ok', okrow, 0, 100, 3, 'ok'), ('failed producer', okrow, 1, 100, 3, 'failed'),
                ('missing log', b'', 0, 100, 3, 'empty'), ('byte cap', okrow * 4, 0, 100, 9, 'oversize'),
                ('record cap', okrow * 2, 0, 100, 1, 'overflow'),
                ('cut JSON', b'{"MESSAGE":', 0, 100, 3, 'invalid'),
                ('null message', b'{"MESSAGE":null,"PRIORITY":"3"}', 0, 100, 3, 'invalid'),
                ('priority', b'{"MESSAGE":"agx","PRIORITY":"foo"}', 0, 100, 3, 'invalid'),
                ('duplicate', b'{"MESSAGE":"m","PRIORITY":1,"PRIORITY":6}', 0, 100, 3, 'invalid'),
                ('invalid byte', b'{"MESSAGE":[-1],"PRIORITY":6}', 0, 100, 3, 'invalid')]:
            rows = L.kernel_snapshot(keep=keep, max_line=200, max_bytes=budget, timeout=2,
                                     popen=lambda *x, **k: PipeProc(out=raw, rc=exitcode), kill=kl.append)
            check('H7b kernel log ' + name, all(x.status == want for x in rows), rows[0].status)
        try:
            QN.kernel_snapshot = lambda: (L.Lines(['changed']), L.Lines())
            rotated = QN.run_s7(ctx, (L.Lines(['first']), L.Lines()), None, 'S7-rotation')
            check('H7c rotation cannot hide records', rotated['status'] == 'unavailable')
        finally:
            QN.kernel_snapshot = snap
    W = L.bounded_kernel_watch(QN, dict(L.LIMITS, watch_keep=2))
    w = W()
    w.proc = types.SimpleNamespace(stdout=io.BytesIO(('\n'.join(
        [json.dumps({'MESSAGE': f'usb {i}', 'PRIORITY': '6'}) for i in range(5)] +
        [json.dumps({'MESSAGE': 'agx: GPU timeout', 'PRIORITY': '3'})]) + '\n').encode()))
    w.run()
    check('H8 kernel watch: bounded records, stop lines always kept, first hit recorded',
          len(w.lines) == 3 and w.total == 6 and w.dropped == 3 and w.hit and 'agx' in w.hit, (len(w.lines), w.hit))
    if INTEGRATED:
        for label, data in (('empty', b''), ('malformed', b'{"MESSAGE":'), ('cut', b'x' * 65537),
                            ('ended after success', okrow)):
            w = W()
            w.proc = types.SimpleNamespace(stdout=io.BytesIO(data))
            w.run()
            check('H8b kernel watch ' + label, w.incomplete and w.hit == 'kernel journal watch unavailable')
        quiet = W()
        quiet.closing = True
        quiet.proc = types.SimpleNamespace(stdout=io.BytesIO(okrow))
        quiet.run()
        check('H8c normal watch shutdown is clean', quiet.hit is None and not quiet.incomplete)
    old, new = ['a', 'b', 'a'], ['a', 'b', 'a', 'c', 'a']
    check('H9 new_lines: same result as qual.new_lines on a growing log, multiset on a rotated one',
          L.new_lines(old, new) == QN.__dict__['new_lines'](old, new) == ['c', 'a'] and
          L.new_lines(['a', 'a', 'b'], ['b', 'a', 'a', 'a']) == ['a'])


def group_files(L, h):
    p = h.root / 'f.png'
    p.write_bytes(png_bytes(4, 4))
    ok = L.png_check(p)
    errs = []
    for name, blob, mb in (('huge', png_bytes(100000, 100000, data=b'\0'), None),
                           ('bomb', png_bytes(4, 4, data=b'\0' * (1 << 20)), None),
                           ('notpng', b'GIF89a' + b'\0' * 30, None), ('big file', png_bytes(4, 4), 50)):
        q = h.root / f'{name}.png'
        q.write_bytes(blob)
        try:
            L.png_check(q, mb)
            errs.append(f'{name} accepted')
        except ValueError:
            pass
    check('F1 png_check: a valid PNG passes; declared size, zlib bomb, wrong type and big file refuse',
          ok == {'w': 4, 'h': 4, 'inflated': 4 * 17} and not errs, errs or ok)
    f = h.root / 'big.txt'
    f.write_bytes(b'H' * 100 + b'M' * 1000 + b'T' * 100)
    t, info = L.read_bounded(f, head=100, tail=100)
    t2, info2 = L.read_bounded(f, head=1000, tail=1000)
    check('F2 read_bounded: head and tail kept, middle marked, size reported', info['truncated'] and
          t.startswith('H' * 100) and t.endswith('T' * 100) and '1000 bytes of 1200 omitted' in t and
          not info2['truncated'] and len(t2) == 1200, info)
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--tmpfs', '/tmp', '--size', '5', '--tmpfs', '/run', '--tmpfs', '/home',
           '--tmpfs', '/opt', '--', 'app', '--tmpfs', '/x']
    out = L.add_tmpfs_sizes(cmd)
    want = ['/usr/bin/bwrap', '--unshare-all', '--size', str(GiB), '--tmpfs', '/tmp', '--size', '5', '--tmpfs',
            '/run', '--size', str(16 * MiB), '--tmpfs', '/home', '--size', str(64 * MiB), '--tmpfs', '/opt', '--',
            'app', '--tmpfs', '/x']
    check('F3 every sandbox tmpfs gets a size; explicit sizes and the app argv untouched', out == want, out)
    shm = Path(h.shm)
    (shm / 'b79g-old').mkdir()
    (shm / 'b79g-old/f').write_bytes(b'x' * 8192)
    (shm / 'b79g-new').write_bytes(b'y')
    (shm / 'other-old').write_bytes(b'z')
    old = time.time() - 7200
    os.utime(shm / 'b79g-old', (old, old))
    os.utime(shm / 'other-old', (old, old))
    dry = L.sweep_stale(apply=False)
    if INTEGRATED:
        refused = False
        try:
            L.sweep_stale(apply=True)
        except L.ContainmentError:
            refused = True
        check('F4 sweep_stale only lists and never removes', dry == ['b79g-old'] and refused and
              (shm / 'b79g-old/f').read_bytes() == b'x' * 8192 and (shm / 'b79g-new').exists()
              and (shm / 'other-old').exists(), dry)
    else:
        done = L.sweep_stale(apply=True)
        check('F4 sweep_stale: only our own old entries, dry run first', dry == ['b79g-old'] and done == ['b79g-old']
              and not (shm / 'b79g-old').exists() and (shm / 'b79g-new').exists() and (shm / 'other-old').exists(), dry)
    (shm / 'b79g-scratch').write_bytes(b'x' * 16384)
    h.free, lim = 4 * GiB, dict(L.LIMITS, shm_own=4096)
    h.set_meminfo(8 * GiB)
    pre = L.preflight(h.root / 'no/such/evidence', lim)
    h.free = 100 * GiB
    h.set_meminfo(100 * GiB)
    pre2 = L.preflight(h.root, dict(L.LIMITS))
    check('F5 preflight: evidence space, MemAvailable floor, own tmpfs scratch; a missing run dir uses its parent fs',
          len(pre['problems']) == 3 and not pre2['problems'], pre['problems'])


def group_install(L, QN):
    lab = TMP / 'fakelab/src/lab'
    lab.mkdir(parents=True)
    (lab / 'gfx.py').write_text('''
import threading
RUNS = GEN = QUIET = None
CALLS = []
def sandbox(home, out, binds=(), display=None, gpu=True):
    return ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--tmpfs', '/tmp', '--tmpfs', '/run', '--']
def _no_core():
    pass
class Sampler(threading.Thread):
    def __init__(self, root_pid_fn, hz=10, limit_C=90.0):
        super().__init__(daemon=True)
        self.root_pid_fn, self.hz, self.limit_C = root_pid_fn, hz, limit_C
        self.stop, self.rows, self.over = threading.Event(), [], None
def trial(out, argv, env, *, home, binds=(), display=None, timeout=120, uses=('vulkan',), expect=None,
          client_match=None, soft=False):
    CALLS.append(soft)
    return {'status': 'ok'}
class SharedLock:
    def acquire(self, max_wait=3600, log=None):
        CALLS.append('acquire')
    def release(self):
        pass
def kernel_gpu_lines():
    return []
''')
    (lab / 'png.py').write_text('def read(path):\n    return open(path, "rb").read()\n')
    saved_lab, saved_mods = QN.LAB, {k: sys.modules.get(k) for k in ('gfx', 'png')}
    QN.LAB = TMP / 'fakelab'
    QN._LAB.clear()
    orig = {n: getattr(QN, n) for n in ('new_lines', 'kernel_snapshot', 'KernelWatch', 'wait_ready')}
    try:
        gfx = QN.lab()
        import png
        Guard = QN._LAB['Guard']
        errs = []
        try:
            gfx.trial('o', [], {}, home='h', soft=False)
            errs.append('GPU trial ran outside a scope')
        except L.ContainmentError:
            pass
        r = gfx.trial('o', [], {}, home='h', soft=True)
        try:
            gfx.SharedLock().acquire(max_wait=0)
            errs.append('lease taken outside a scope')
        except RuntimeError:
            errs.append('ContainmentError looks like lock busy')
        except L.ContainmentError:
            pass
        L.CONTAINED = {'unit': 'u', 'cgroup': None, 'caps': None}
        gfx.SharedLock().acquire(max_wait=0)
        gfx.trial('o', [], {}, home='h', soft=False)
        L.CONTAINED = None
        bad = TMP / 'fakelab/bomb.png'
        bad.write_bytes(png_bytes(4, 4, data=b'\0' * (1 << 20)))
        try:
            png.read(bad)
            errs.append('png bomb read')
        except ValueError:
            pass
        sizes = gfx.sandbox('h', 'o')
        check('N1 lab() installs the gates: GPU trial and lease only inside a verified scope; CPU trials pass',
              not errs and r == {'status': 'ok'} and sys.modules['gfx'].CALLS[-2:] == ['acquire', False], errs)
        check('N2 lab() installs the limits: sized tmpfs, scope guard over the 75 C guard, png check, bounded journal',
              '--size' in sizes and issubclass(gfx.Sampler, Guard) and gfx.Sampler is not Guard and
              QN.new_lines is L.new_lines and issubclass(QN.KernelWatch, orig['KernelWatch']) and
              QN.wait_ready.__wrapped__ is orig['wait_ready'], gfx.Sampler.__name__)
        L.uninstall()
        check('N3 uninstall restores every hook', all(getattr(QN, n) is v for n, v in orig.items()) and
              gfx.Sampler is Guard and not hasattr(gfx.trial, '__wrapped__'))
        try:
            L.install(QN, types.SimpleNamespace(sandbox=1), png)
            e = None
        except L.ContainmentError as x:
            e = str(x)
        check('N4 a lab harness without the expected hooks refuses instead of running unguarded',
              e and 'missing' in e, e)
    finally:
        L.uninstall()
        L.CONTAINED = None
        QN.LAB = saved_lab
        QN._LAB.clear()
        for k, v in saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def group_launcher():
    lo = load('gfx79_launch_orig', ORIG / 'launch/eyelinux-gfx79')
    ln = load('gfx79_launch_new', NEW / 'launch/eyelinux-gfx79')
    procs = {}

    class OsProxy:
        def __getattr__(self, n):
            return getattr(os, n)

        @staticmethod
        def killpg(pid, sig):
            procs[pid].kill_group()

    def popen_fn(**kw):
        def popen(argv, **k):
            if kw.get('missing'):
                raise FileNotFoundError(argv[0])
            p = PipeProc(**{x: y for x, y in kw.items() if x != 'missing'})
            procs[p.pid] = p
            return p
        return popen

    def run_fn(**kw):
        def run(argv, **k):
            if kw.get('missing'):
                raise FileNotFoundError(argv[0])
            if kw.get('hang'):
                raise sp.TimeoutExpired(argv, 5)
            return sp.CompletedProcess(argv, kw.get('rc', 0), kw.get('out', b'').decode(), None)
        return run
    cases = [('ok', dict(out=b'{"build": "79", "runtime": {"status": "qualified"}}', rc=0)),
             ('regression', dict(out=b'{"failed": ["x"]}', rc=1)), ('bad json', dict(out=b'not json', rc=0)),
             ('missing', dict(missing=True)), ('hang', dict(out=b'{', close=False, hang=True))]
    res = {}
    ln.os = OsProxy()
    for name, kw in cases:
        ln.sp = types.SimpleNamespace(Popen=popen_fn(**{k: v for k, v in kw.items() if k != 'hang'}), PIPE=sp.PIPE,
                                      DEVNULL=sp.DEVNULL)
        lo.sp = types.SimpleNamespace(run=run_fn(**kw), PIPE=sp.PIPE, DEVNULL=sp.DEVNULL,
                                      TimeoutExpired=sp.TimeoutExpired)
        res[name] = (lo.run_probe('probe.py'), ln.run_probe('probe.py', timeout=0.3))
    ln.sp = types.SimpleNamespace(Popen=popen_fn(out=b'x' * 5000), PIPE=sp.PIPE, DEVNULL=sp.DEVNULL)
    cap = ln.run_probe('probe.py', cap=1000)
    same = {k: a == b for k, (a, b) in res.items()}
    check('L1 launcher run_probe: same results and error strings as before (ok, exit 1, bad JSON, missing, hang)',
          all(same.values()), {k: v[1] for k, v in res.items() if not same[k]} or same)
    check('L2 launcher run_probe: flooding output is capped and refused, the probe session killed',
          cap == (2, {'error': 'probe: output over the cap'}) and all(p.killed for p in procs.values()), cap)


def group_sizing():
    sz = load('b79_sizing', HERE / 'sizing.py')
    obs = {'runs': [{'subset': 's2-d14', 'gpu': True, 'wall_s': 5, 'steps': {'S2-d14': 2}, 'memory_peak': 700 * MiB,
                     'pids_peak': 40},
                    {'subset': 'smoke', 'gpu': True, 'wall_s': 50, 'steps': {'S4': 8}, 'memory_peak': 3 * GiB,
                     'pids_peak': 300},
                    {'subset': 'smoke', 'gpu': False, 'wall_s': 1, 'steps': {}, 'memory_peak': 64 * GiB}],
           'largest_file': (9 * MiB, 'x'), 'largest_run_dir': (84 * MiB, 'y'), 'apps': {}, 'clients': {}}
    plans = {'s2-d14': ['A'], 'smoke': ['A', 'B'], 'full': ['A', 'B', 'C']}
    steps = {k: {'timeout': 10, 'gpu': True, 'expected': 5} for k in 'ABC'}
    caps = {'s2-d14': {'memory_max': 2 * GiB, 'tasks_max': 256}, 'smoke': {'memory_max': 8 * GiB, 'tasks_max': 1024},
            'full': {'memory_max': 12 * GiB, 'tasks_max': 1024}}
    lim = {'fsize': 64 * MiB, 'evidence_free': 8 * GiB}
    dw = lambda plan, st, tail=0: sum(st[s]['timeout'] + 30 for s in plan) + 60 + tail
    d = sz.derive(obs, plans, steps, lambda p: 10 * len(p) + 15, caps, lim, dw,
                  {'tail_s': {'s2-d14': 0, 'smoke': 60, 'full': 60}, 'stop_s': 2, 'outer_grace_s': 1})
    check('S1 sizing: 3x memory.peak and 4x pids.peak of GPU runs only, rounded; CPU runs ignored',
          d['s2-d14']['memory_recommended'] == 2304 * MiB and d['s2-d14']['tasks_recommended'] == 192 and
          d['smoke']['memory_recommended'] == 9 * GiB and d['smoke']['tasks_recommended'] == 1216,
          (d['s2-d14']['memory_recommended'], d['smoke']['memory_recommended']))
    check('S2 sizing: caps below the measured basis are flagged', d['s2-d14']['below_basis'] == ['memory_max'] and
          d['smoke']['below_basis'] == ['memory_max', 'tasks_max'] and d['full']['below_basis'] == [],
          [d[s]['below_basis'] for s in ('s2-d14', 'smoke', 'full')])
    p = d['paired_s2_d14']
    check('S3 sizing: paired s2-d14 fits (plan bound, scope gone and entry action before the 60 s kill)',
          p['runtime_max_s'] == 56 and p['scope_gone_by_s'] == 58 and p['entry_kills_own_scope_at_s'] == 59 and
          all(d['checks'].values()), p)


def group_check(L, h):
    cc = load('b79_contain_check', HERE / 'contain_check.py')
    cc.L = L                                         # the module under test (tools/b79limits.py of the patched tree)

    class Boom:
        def __getattr__(self, n):
            raise AssertionError(f'plan touched HOST.{n}')
    saved = L.HOST
    L.HOST = types.SimpleNamespace(python='/usr/bin/python3', systemctl='/usr/bin/systemctl',
                                   systemd_run='/usr/bin/systemd-run')
    try:
        p = cc.plan(1766300000.0, 4242)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cc.main(['run'])
    finally:
        L.HOST = saved
    scoped = [r for r in p if '--scope' in r['argv']]
    check('X1 contain_check plan: 11 scenarios, tiny caps, collect and stop timeout, nothing started',
          len(p) == 11 and all('--collect' in r['argv'] and 'TimeoutStopSec=2' in r['argv'] and
                                'MemoryMax=67108864' in r['argv'] for r in scoped) and len(scoped) == 10, len(p))
    check('X2 contain_check run without --approved refuses (exit 2)', rc == 2 and 'approval' in buf.getvalue(), rc)
    j = cc.judge
    good = {'payload': 'ok', 'contained': True, 'problems': [], 'checks_ok': True}
    cases = [(j('verify', {'state': 'finished', 'rc': 0}, good, after={'LoadState': 'not-found'}),
              False),
             (j('verify', {'state': 'finished', 'rc': 0}, good, after={'LoadState': 'loaded'}), True),
             (j('memory', {'state': 'killed', 'reason': 'killed'}, {}), True),
             (j('tasks', {'state': 'finished', 'rc': 0},
                {**good, 'payload': 'threads', 'threads': 15, 'error': 'thread creation failed',
                 'pids': {'pids_current': 16, 'pids_peak': 16, 'pids_events': {'max': 1}}},
                after={'LoadState': 'not-found'}), False),
             (j('tasks', {'state': 'finished', 'rc': 0}, {'threads': 64, 'error': None}), True),
             (j('refusal', {'state': 'refused', 'rc': 2, 'entry': {'problems': ['scope unit: got x']}}, {}), False),
             (j('preexisting', None, None, extra={'same': 2, 'busy': 6, 'other_state': 'active'}), False),
             (j('sigterm', None, None, extra={'own_state': 'active', 'other_state': 'active'}), True),
             (j('sigkill', None, None, extra={'own_state': 'not-found', 'other_state': 'inactive'}), True)]
    check('X3 contain_check judge: expectations per scenario', all(bool(b) == want for b, want in cases),
          [bool(b) for b, _ in cases])
    # run() end to end against the mocked user manager: payloads run in this process
    h.calls.clear()
    out_file = h.root / 'cc-stdout.txt'
    h.out = out_file

    def runner(inner, env):
        payload = inner[-1]
        buf = io.StringIO()
        exercise = cc._exercise
        def fake_exercise(kind, held, rep):
            if kind in ('exit7', 'ok'):
                return exercise(kind, held, rep)
            print(json.dumps(rep))
            return 0
        try:
            cc._exercise = fake_exercise
            with contextlib.redirect_stdout(buf):
                rc = cc.inner(payload)
        finally:
            cc._exercise = exercise
        out_file.write_text(buf.getvalue())
        if rc != 0 and payload != 'exit7':
            return rc
        if payload in ('alloc', 'shm'):
            raise ScopeKill('oom')
        if payload == 'sleep':
            raise ScopeKill('timeout' if L.HOST.environ['B79G_CAPS'].count('"runtime_s": 3,') else 'hang')
        if payload == 'ignore-term':
            raise ScopeKill('hang')
        return rc

    def spawn(argv, env):
        direct = argv[0] != h.systemd_run
        p = make_spawn(h, runner, direct=direct)(argv, env)
        if direct:
            p.wait = lambda timeout=None: p.returncode
        elif p.returncode is None:
            # The sleeping companion is the unit's sole task. Simulate --collect
            # on direct child termination as well as on a manager-issued kill.
            unit, _, _, _, _ = FakeSystemd.parse(argv)
            child_kill = p.kill
            def finish():
                child_kill()
                h.systemd.end(unit, 'signal')
            p.kill = finish
        return p
    h.spawn_fn = spawn
    plan_caps = L.plan_caps
    try:
        res = cc.run(['verify', 'passthrough', 'memory', 'runtime', 'outer-kill', 'refusal', 'preexisting'], host=h,
                     root=TMP / 'cc')
    finally:
        L.plan_caps = plan_caps
    probs = {r['scenario']: r['problems'] for r in res['scenarios']}
    check('X4 contain_check run() against the mocked user manager: subset passes without full credit',
          res['ok'] and not res['full_pass'] and len(res['scenarios']) == 7,
          {k: v for k, v in probs.items() if v} or list(probs))


# ------------------------------------------------------------------------------------------- main
def main(argv):
    global INTEGRATED
    if set(argv) - {'--proposal', '--keep'}:
        raise SystemExit('usage: test_contain.py [--proposal] [--keep]')
    INTEGRATED = '--proposal' not in argv
    os.nice(19 - os.nice(0))
    t0 = time.monotonic()
    ARMED[0] = True
    mk = load('b79_mkpatch', HERE / 'mkpatch.py')
    build_trees(mk)
    groups = [('patch', lambda: group_patch(mk))]
    state = {}

    def setup():
        if INTEGRATED:
            for name in [*mk.BASE, *mk.NEW]:
                shutil.copyfile(G / name, NEW / name)
            check('T1 integrated runner and helper are the sources under test', all(
                (G / name).read_bytes() == (NEW / name).read_bytes() for name in [*mk.BASE, *mk.NEW]))
        sys.path.insert(0, str(NEW / 'tools'))
        import b79limits as L
        state['L'] = L
        state['QO'] = load('qual_orig', ORIG / 'qual.py')
        state['QN'] = load('qual_new', NEW / 'qual.py')
        state['h'] = FakeHost(TMP / 'host', L)
        L.HOST = state['h']
        check('T0 modules load from the trees (orig, patched) with the mocked host', state['QN'].limits() is L)
    groups.append(('setup', setup))
    S = state
    groups += [('units', lambda: group_units(S['L'], S['h'])), ('verify', lambda: group_verify(S['L'], S['h'])),
               ('contain', lambda: group_contain(S['L'], S['h'])),
               ('run_scoped', lambda: group_run_scoped(S['L'], S['h'])),
               ('before', lambda: group_before(S['L'], S['h'])), ('guard', lambda: group_guard(S['L'], S['h'])),
               ('qual', lambda: group_qual(S['L'], S['h'], S['QO'], S['QN'])),
               ('ast', lambda: group_ast(S['QO'], S['QN'])),
               ('helpers', lambda: group_helpers(S['L'], S['h'], S['QN'])),
               ('files', lambda: group_files(S['L'], S['h'])), ('install', lambda: group_install(S['L'], S['QN'])),
               ('launcher', group_launcher), ('sizing', group_sizing), ('check', lambda: group_check(S['L'], S['h']))]
    if INTEGRATED:
        groups.append(('runtime', lambda: group_runtime(S['L'], S['h'], S['QN'])))
    for name, fn in groups:
        try:
            fn()
        except BaseException as e:          # a group that crashes is a failure, never a skip
            if isinstance(e, KeyboardInterrupt):
                raise
            check(f'{name}: group completed', False, ''.join(traceback.format_exception(e))[-600:])
            print(''.join(traceback.format_exception(e))[-3000:], file=sys.stderr)
    ARMED[0] = False
    check('Z1 sandbox: no subprocess, fork, signal, /proc, /sys, /dev or /run access was attempted', not VIOL, VIOL[:3])
    bad = [r['name'] for r in ROWS if not r['ok']]
    stamp = time.strftime('%Y%m%d-%H%M%S')
    ev = HERE / 'evidence'
    ev.mkdir(exist_ok=True)
    which = 'integrated' if INTEGRATED else 'proposal'
    receipt = ev / f'test_contain-{which}-{stamp}-{os.getpid()}.json'
    with receipt.open('x') as out:
        out.write(json.dumps(
        {'tool': 'limits/test_contain.py', 'target': which, 'stamp': stamp, 'passed': len(ROWS) - len(bad),
         'failed': bad, 'source_sha256': {n: mk.sha((NEW / n).read_text()) for n in
                [*mk.BASE, *mk.NEW] + (['tools/b79evidence.py'] if INTEGRATED else [])},
         'cases': ROWS, 'sandbox_violations': VIOL, 'patch_sha256': mk.sha((HERE / 'graphics79-limits.patch')
                                                                            .read_text()),
         'wall_s': round(time.monotonic() - t0, 1), 'nice': os.nice(0)}, indent=1))
    print(f'{len(ROWS) - len(bad)}/{len(ROWS)} passed, {round(time.monotonic() - t0, 1)} s, nice {os.nice(0)}; '
          f'evidence/{receipt.name}')
    if '--keep' not in argv:
        shutil.rmtree(TMP)
    else:
        print(TMP)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
