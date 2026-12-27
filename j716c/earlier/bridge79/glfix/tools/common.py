"""Shared paths, pins, hashing, sensors and the build/run guard for summit/bridge79/glfix.

Standard library only. Nothing here writes outside summit/bridge79/glfix or WORK, a private
sized tmpfs that exists only inside a containment/contain.py session. No device is opened; sensors are read from sysfs.
"""
import hashlib
import json
import os
import signal
import subprocess as sp
import sys
import threading
import time
from pathlib import Path

GLFIX = Path(__file__).resolve().parents[1]
SUMMIT = GLFIX.parents[1]
GRAPHICS = SUMMIT / 'graphics'
SCRATCH = GLFIX / 'scratch'
EVIDENCE = GLFIX / 'evidence'
OUT = GLFIX / 'out'                       # installed private trees: out/<variant>/usr/...
WORK = SCRATCH / 'work'                   # mount point of the session's private tmpfs (sources, build dirs)
TMP_SIZE = str(512 << 20)                 # each inner sandbox's /tmp, charged to the session as well

# --- pinned inputs -------------------------------------------------------------------------------------
MESA_COMMIT = 'd1c183b2c39e8be2a5ffd3b99c350c241b793725'   # installed mesa-aurora 26.3.0_devel...d1c183b2c39-1
MESA_TREE = 'd7929e02189a23595e2990ae7ff77bd7d0707db6'     # tree of MESA_COMMIT (git, SHA-1 object ids)
MESA_REPO = GRAPHICS / 'dist/mesa'                         # shared shallow clone: read through alternates only
PATCH_DIR = GRAPHICS / 'native-fixes/patches'
PATCHES = {
    '0001-asahi-clear-buffer-on-the-CPU-on-M5.patch': None,          # sha256 filled by pins.json
    '0002-asahi-query-buffer-results-on-the-CPU-on-M5.patch': None,
}
PIGLIT_COMMIT = '81f9eac8cc0b8b12ace3629a24e934aac8f2c37c'  # d1c .gitlab-ci/container/build-piglit.sh REV
PIGLIT_URL = 'https://gitlab.freedesktop.org/mesa/piglit.git'
BUILDENV = GRAPHICS / 'dist/build'                           # staged by summit/graphics/src/build/stage.py
GLMATRIX = GRAPHICS / 'bin/glmatrix'
GLMATRIX_SHA = 'b7ce5a8e363ad904b6a34161c58f12bf9eba330cc4a13c2a17f2ccad64c9c206'   # GRAPHICS-EXT.md
VARIANTS = ('stock', 'cand')
# Both builds carry MESA_GIT_SHA1_OVERRIDE=VERSION_SHA, so GL_VERSION ends in "(git-d1c183b2c3+glfix)": that
# proves a private build answered (the installed driver says "(git-d1c183b2c3)"). The tag is the same for both
# variants so that the stock control is built identically; which variant answered is proved by the mapped
# library path (/opt/glfix/<variant>/...) and the inventory hash, checked by tools/route.py.
VERSION_SHA = 'd1c183b2c3+glfix'

# --- guard limits ----------------------------------------------------------------------------------------
BUILD_HOT_C, BUILD_COOL_C = 80.0, 70.0     # pause builds at 80 C until 70 C (summit/graphics convention)
GPU_START_MAX_C, GPU_STOP_C = 60.0, 75.0   # GPU runs: start below 60 C, stop at 75 C
MIN_AVAIL_MIB = 8192                       # stop a job when MemAvailable falls below this
COOL_MAX_S = 120                           # longest total cooling pause of one job, then it stops
LOG_MAX = 16 << 20                         # job output kept, then the job stops


def need(ok, msg):
    if not ok:
        raise SystemExit('glfix: ' + msg)


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def git_blob_id_bytes(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def git_blob_id(path):
    return git_blob_id_bytes(Path(path).read_bytes())


def dump(path, obj):
    """Atomic and durable: a host crash right after a step started left empty evidence files once
    (evidence/build-all-20261221-142206), so the data and the directory entry are synced."""
    path = Path(path)
    tmp = path.with_name(path.name + '.part')
    with open(tmp, 'w') as f:
        f.write(json.dumps(obj, indent=1, sort_keys=True, default=str) + '\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(d)
    finally:
        os.close(d)


def mesa_git(*args, text=True, check=True):
    """git on the private bare repo scratch/mesa.git, whose objects come read-only from the shared clone
    through objects/info/alternates. It has no remote, and lazy fetching is disabled."""
    env = {'PATH': '/usr/bin', 'GIT_DIR': str(SCRATCH / 'mesa.git'), 'GIT_NO_LAZY_FETCH': '1',
           'GIT_CONFIG_NOSYSTEM': '1', 'HOME': str(SCRATCH), 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}
    return sp.run(['git', *args], env=env, capture_output=True, text=text, check=check).stdout


# --- sensors ----------------------------------------------------------------------------------------------
def _hwmon(name):
    for p in Path('/sys/class/hwmon').glob('hwmon*'):
        try:
            if (p / 'name').read_text().strip() == name:
                return p
        except OSError:
            pass
    return None


def sense(root=Path('/')):
    """Die temperature (C), AC online, system power (W) and MemAvailable (MiB). Missing values are None."""
    r = {'t': time.monotonic(), 'C': None, 'ac': None, 'W': None, 'avail_mib': None}
    die = _hwmon('macsmc_soc_die') if root == Path('/') else None
    try:
        r['C'] = int((die / 'temp1_input').read_text()) / 1000 if die else None
    except (OSError, ValueError):
        pass
    try:
        r['ac'] = int(Path('/sys/class/power_supply/macsmc-ac/online').read_text())
    except (OSError, ValueError):
        pass
    smc = _hwmon('macsmc_hwmon')
    if smc:
        for f in smc.glob('power*_label'):
            try:
                if f.read_text().strip() == 'Total System Power':
                    r['W'] = int(f.with_name(f.name.replace('_label', '_input')).read_text()) / 1e6
            except (OSError, ValueError):
                pass
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):
                r['avail_mib'] = int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return r


# --- coordinator windows ----------------------------------------------------------------------------------
WINDOWS = GLFIX / 'windows.json'


def blocked_now(now=None):
    """(blocked, reason). windows.json lists [start, end, what] intervals (local time, ISO) in which builds
    and runs must not proceed; 'slots' lists [start, end, what] intervals in which they may. With slots
    present, anything outside every slot is blocked."""
    import datetime as dt
    now = now or dt.datetime.now()
    try:
        w = json.loads(WINDOWS.read_text())
    except (OSError, ValueError):
        return True, 'windows.json missing or unreadable'
    for a, b, what in w.get('blocked', []):
        if dt.datetime.fromisoformat(a) <= now < dt.datetime.fromisoformat(b):
            return True, f'blocked window until {b}: {what}'
    slots = w.get('slots', [])
    for a, b, what in slots:
        if dt.datetime.fromisoformat(a) <= now < dt.datetime.fromisoformat(b):
            return False, f'slot until {b}: {what}'
    return True, 'no granted slot covers now'


def window_kind(now=None):
    """'slot' (builds and CPU-only shim tests), 'light' (one-core light tests and preflight), 'blocked'
    (explicitly blocked) or 'none' (outside every listed interval: treated as blocked)."""
    import datetime as dt
    now = now or dt.datetime.now()
    try:
        w = json.loads(WINDOWS.read_text())
    except (OSError, ValueError):
        return 'blocked', 'windows.json missing or unreadable'
    inside = lambda iv: dt.datetime.fromisoformat(iv[0]) <= now < dt.datetime.fromisoformat(iv[1])
    for kind in ('blocked', 'slots', 'light'):
        for iv in w.get(kind, []):
            if inside(iv):
                return {'slots': 'slot'}.get(kind, kind), f'{kind} until {iv[1]}: {iv[2]}'
    return 'none', 'no listed interval covers now'


def gpu_slot_now(now=None):
    """(granted, why): GPU runs need an explicit 'gpu_slots' interval in windows.json."""
    import datetime as dt
    now = now or dt.datetime.now()
    try:
        w = json.loads(WINDOWS.read_text())
    except (OSError, ValueError):
        return False, 'windows.json missing or unreadable'
    for a, b, what in w.get('gpu_slots', []):
        if dt.datetime.fromisoformat(a) <= now < dt.datetime.fromisoformat(b):
            return True, f'gpu slot until {b}: {what}'
    return False, 'no GPU slot granted (render node access not allowed)'


def light_ok(now=None):
    """Light work (preflight, one-core tests) may run in a light window or a slot."""
    kind, why = window_kind(now)
    return kind in ('light', 'slot'), why


def slot_end(now=None):
    import datetime as dt
    now = now or dt.datetime.now()
    try:
        w = json.loads(WINDOWS.read_text())
    except (OSError, ValueError):
        return None
    for a, b, what in w.get('slots', []):
        if dt.datetime.fromisoformat(a) <= now < dt.datetime.fromisoformat(b):
            return dt.datetime.fromisoformat(b)
    return None


# --- containment ----------------------------------------------------------------------------------------
def contained(*kinds):
    """Refuse unless the kernel limits of one of these containment/contain.py sessions apply to this process."""
    sys.path.insert(0, str(GLFIX / 'containment'))
    import contain
    contain.require(kinds, WORK)


# --- process-tree guard -----------------------------------------------------------------------------------
def descendants(root):
    kids = {}
    for d in os.listdir('/proc'):
        if d.isdigit():
            try:
                ppid = int(Path(f'/proc/{d}/stat').read_text().rsplit(')', 1)[1].split()[1])
            except (OSError, IndexError, ValueError):
                continue
            kids.setdefault(ppid, []).append(int(d))
    out, todo = [], [root]
    while todo:
        p = todo.pop()
        out.append(p)
        todo.extend(kids.get(p, []))
    return out


def signal_tree(pid, sig):
    for _ in range(2):                       # parents first, then a second sweep for late children
        for k in descendants(pid):
            try:
                os.kill(k, sig)
            except ProcessLookupError:
                pass


def pause_reason(s, paused_for, mode):
    """Why a guarded job must not run now (empty string: it may). Only 'hot' in mode 'build' may pause."""
    if s['ac'] != 1:
        return 'not on AC'
    if s['C'] is None:
        return 'die temperature unreadable'
    if s['avail_mib'] is None:
        return 'available memory unreadable'
    if s['avail_mib'] < MIN_AVAIL_MIB:          # before 'hot', so a cooling pause cannot hide it
        return 'memory'
    if mode == 'gpu':
        return 'hot' if s['C'] >= GPU_STOP_C else ''
    if s['C'] >= BUILD_HOT_C or (paused_for == 'hot' and s['C'] > BUILD_COOL_C):
        return 'hot'
    return ''


def guarded(argv, log_path, sensors_path, timeout_s, env=None, cwd=None, nice=15, mode='build',
            deadline=None, sense_fn=sense, blocked_fn=blocked_now, sleep=0.5):
    """Run argv only if the window, AC, temperature and memory allow it, and stop its process tree (SIGTERM, then
    SIGKILL) when they no longer do, at the timeout, the slot deadline or LOG_MAX of output. A hot build may pause
    (SIGSTOP) to cool for COOL_MAX_S in total, which counts toward the timeout. Returns a record."""
    s = sense_fn()
    blocked, bwhy = blocked_fn()
    refused = ('window: ' + bwhy) if blocked else pause_reason(s, '', mode)
    if deadline is not None and time.time() >= deadline:
        refused = 'slot deadline'
    elif timeout_s <= 0:
        refused = 'timeout'
    if refused:
        return dict(rc=None, stop='not started: ' + refused, wall_s=0.0, paused_s=0.0, C_max=s['C'], J=0)
    t0 = time.monotonic()
    paused, why, paused_s, ps, peak, energy, last = False, '', 0.0, 0.0, 0.0, 0.0, None
    stop, full = '', threading.Event()

    def copy(source):
        """Keep at most LOG_MAX. Past that, or if the log cannot be written, close the pipe and flag the job."""
        left = LOG_MAX
        try:
            with source, open(log_path, 'wb') as log:
                while data := source.read(65536):
                    log.write(data[:left])
                    log.flush()
                    left -= len(data)
                    if left < 0:
                        raise OSError('output limit')
        except OSError:
            full.set()

    def pre():
        os.nice(nice)
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    with open(sensors_path, 'w', buffering=1) as trace:
        p = sp.Popen(argv, env=env if env is not None else {'PATH': '/usr/bin'}, cwd=cwd, stdin=sp.DEVNULL,
                     stdout=sp.PIPE, stderr=sp.STDOUT, bufsize=0, start_new_session=True, preexec_fn=pre)
        reader = threading.Thread(target=copy, args=(p.stdout,), daemon=True)
        reader.start()
        try:
            while p.poll() is None:
                s = sense_fn()
                if s['C'] is not None:
                    peak = max(peak, s['C'])
                if last and s['W'] is not None and last['W'] is not None:
                    energy += (s['t'] - last['t']) * (s['W'] + last['W']) / 2
                last = s
                blocked, bwhy = blocked_fn()
                now_why = ('window: ' + bwhy) if blocked else pause_reason(s, why if paused else '', mode)
                if deadline is not None and time.time() >= deadline:
                    stop = 'slot deadline'
                elif time.monotonic() - t0 >= timeout_s:
                    stop = 'timeout'
                elif full.is_set():
                    stop = 'output incomplete'
                elif now_why and (mode == 'gpu' or now_why != 'hot'):
                    stop = now_why            # waiting would hold its memory until the timeout
                elif paused and paused_s + time.monotonic() - ps >= COOL_MAX_S:
                    stop = 'still hot after the cooling limit'
                if stop:
                    break
                if now_why and not paused:
                    signal_tree(p.pid, signal.SIGSTOP)
                    paused, why, ps = True, now_why, time.monotonic()
                elif paused and not now_why:
                    signal_tree(p.pid, signal.SIGCONT)
                    paused_s += time.monotonic() - ps
                    paused, why = False, ''
                trace.write(json.dumps(dict(s, paused=paused, why=now_why)) + '\n')
                try:
                    p.wait(timeout=sleep)
                except sp.TimeoutExpired:
                    pass
        finally:
            if p.poll() is None:
                signal_tree(p.pid, signal.SIGCONT)
                signal_tree(p.pid, signal.SIGTERM)
                try:
                    p.wait(timeout=10)
                except sp.TimeoutExpired:
                    signal_tree(p.pid, signal.SIGKILL)
                    p.wait(timeout=5)
            if paused:
                paused_s += time.monotonic() - ps
            reader.join(timeout=5)
    # The last successful wait and the log drain can cross a deadline.
    if not stop and deadline is not None and time.time() >= deadline:
        stop = 'slot deadline'
    if not stop and time.monotonic() - t0 >= timeout_s:
        stop = 'timeout'
    if not stop and (full.is_set() or reader.is_alive()):
        stop = 'output incomplete'            # over LOG_MAX, a write error, or a process left in the background
    return dict(rc=p.returncode, stop=stop or None, wall_s=round(time.monotonic() - t0, 1),
                paused_s=round(paused_s, 1), C_max=peak, J=round(energy))
