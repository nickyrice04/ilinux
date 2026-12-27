"""Runtime guards for one foreground synthetic dispatch. Importing performs no probes."""
import datetime as dt
import math
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import time
import types

import bindings as b
from bindings import need
import candidate
import probe
from shape import check, limits, s2

MAX_WALL = 45
FIRST_TRIAL = 205
LAST_TRIAL = 450
LOCK = Path('/run/user/1000/eyelinux-v10.lock')
INHIBIT = Path('/var/lib/eyelinux-cpu/inhibit')
LOCK_SOURCE = (b.ROOT/'reuse/session_lock.py',
               '00074cda4a60de22ab0a04cdedb8b25745c581fdb984c28e234c4d2f32bdc457')
SMC_SOURCE = (b.ROOT/'summit/toolchain/smc.py',
              'ea20ec3d09f5bc34cae82f9bd467fd02c9eee25b1a1e34bf3ff53875ba4bc9f3')
PREFIXES = ('VK_', 'MESA_', 'AGX_', 'ASAHI_', 'HK_', 'BRL_', 'AURORA_', 'EYELINUX_',
            'LIBGL_', 'GALLIUM_', 'LD_', 'DRI_', 'MLX_', '__EGL_', '__GLX_')


class NotReady(RuntimeError):
    """An admission condition held. Nothing was launched."""


class Stop(RuntimeError):
    """Live conditions changed or an active dispatch could not be verified."""


def ready(ok, label):
    if not ok:
        raise NotReady(label)


def guard(ok, label):
    if not ok:
        raise Stop(label)


def interrupted(*_):
    raise Stop('interrupted')


def boot_time():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def environment():
    need(sys_isolated(), 'isolated_python_required')
    need(not any(k.startswith(PREFIXES) for k in os.environ), 'driver_environment')
    need(os.environ.get('TZ', 'America/New_York') == 'America/New_York', 'timezone_override')
    need(os.getuid() == os.geteuid() == 1000 and Path.home() == b.HOME and
         check.HERE == b.ROOT/'summit/bridge79/inference/shape', 'owner_or_location')


def sys_isolated():
    import sys
    return sys.flags.isolated and sys.flags.dont_write_bytecode


class Window:
    """A same-day local slot. Clock changes or suspension cannot extend the budget."""
    def __init__(self, build, until):
        need(build in s2.KERNEL and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d', until),
             'invalid_deadline')
        self.start = boot_time()
        self.trial = build == 79
        wall = time.time()
        local = dt.datetime.fromtimestamp(wall)
        self.wall_end = dt.datetime.combine(local.date(), dt.time.fromisoformat(until)).timestamp()
        ready(MAX_WALL <= self.wall_end - wall <= 900, 'slot_length')
        if self.trial:
            ready(FIRST_TRIAL <= self.start and self.start + MAX_WALL < LAST_TRIAL,
                  'trial_too_early_or_late')
        self.end = self.start + MAX_WALL

    def time_left(self):
        return min(self.end - boot_time(), self.wall_end - time.time())

    def admit(self, remaining):
        ready(self.time_left() >= remaining, 'insufficient_time')

    def during(self):
        guard(self.time_left() > 0, 'slot_expired')


def before_lease(report, build):
    """Only build 58 may still be yielding its CPU policy before the inhibitor is held."""
    state = candidate.verify_identity(report, build)
    if build == 58 and report['holds'] == ['stock_clocks'] and state['stock_clocks'] is False:
        ready(all(state[k] is True for k in candidate.FLAG_KEYS if k != 'stock_clocks'),
              'other_runtime_hold')
        c = state['die_c']
        ready(type(c) in (float, int) and math.isfinite(c) and 0 < c < 60, 'cooldown')
        return 'awaiting_inhibitor'
    ready(report['holds'] == [], 'runtime_hold')
    ready(candidate.verify_snapshot(report, build) < 60, 'cooldown')
    return 'already_stock'


def helper(source):
    location, expected = source
    code = b.pinned(location, expected, 'supervisor_source', data=True)
    module = types.ModuleType(location.stem)
    module.__file__ = str(location)
    exec(compile(code, str(location), 'exec'), module.__dict__)
    return module


def acquire():
    try:
        return helper(LOCK_SOURCE).acquire()
    except RuntimeError:
        raise NotReady('session_busy_or_cpu_handoff') from None


def same_file(file, path):
    return file is not None and not file.closed and os.path.samestat(os.fstat(file.fileno()), path.lstat())


def lease_valid(lease):
    guard(same_file(lease, LOCK) and same_file(lease.pause, INHIBIT), 'lost_session_or_inhibitor')


def render_node():
    """Validate the single accessible render node using metadata. Never open a node here."""
    r = probe.render()
    node = Path('/dev/dri')/r.name
    dev = node.lstat()
    minor = int(r.name[7:])
    need(node.resolve(strict=True) == node and stat.S_ISCHR(dev.st_mode) and dev.st_uid == 0
         and dev.st_rdev == os.makedev(226, minor) and probe.read(r/'dev').strip() == f'226:{minor}'.encode()
         and os.access(node, os.R_OK | os.W_OK), 'render_node')
    return node


def telemetry(state, direct, power, battery, starting):
    guard(all(type(v) in (float, int) and math.isfinite(v) and v > 0
              for v in (direct, state['die_c'], power, battery)), 'invalid_sensor')
    die = max(state['die_c'], direct)
    guard(state['ac_online'] is True, 'ac_lost')
    guard(all(state[k] is True for k in candidate.FLAG_KEYS if k not in ('mlx_cool', 'gguf_cool')),
          'clock_or_resource_hold')
    guard(die < 70 and power < 165 and battery < 41, 'temperature_or_power_limit')
    if starting:
        ready(die < 60 and power < 75, 'cooldown')
    return die


class Meter:
    def __init__(self, lease, window):
        self.lease, self.window = lease, window
        self.smc = helper(SMC_SOURCE).Controller()
        self.summary = dict(samples=0, max_c=0, max_w=0, max_battery_c=0)

    def sample(self, starting=False):
        self.window.during()
        lease_valid(self.lease)
        state = probe.snapshot()
        direct, power = self.smc.read()
        battery = int(probe.read('/sys/class/power_supply/macsmc-battery/temp')) / 10
        die = telemetry(state, direct, power, battery, starting)
        out = self.summary
        out.update(samples=out['samples'] + 1, max_c=max(out['max_c'], die),
                   max_w=max(out['max_w'], power), max_battery_c=max(out['max_battery_c'], battery))
        if starting:
            out.update(start_c=die, start_w=power)
        self.window.during()


def kernel_cursor():
    # Only cursor metadata, never message text. Any new kernel line stops the dispatch.
    cmd = ['/usr/bin/journalctl', '--boot', '--dmesg', '--quiet', '--no-pager',
           '--lines=1', '--output=json', '--output-fields=PRIORITY']
    row = subprocess.run(cmd, cwd='/', env={'PATH': '/usr/bin', 'LANG': 'C'},
                         input=b'', capture_output=True, timeout=1)
    guard(row.returncode == 0 and not row.stderr and 0 < len(row.stdout) < 4096, 'kernel_unavailable')
    cursor = s2.decode(row.stdout)['__CURSOR']
    guard(type(cursor) is str and 0 < len(cursor) < 1024, 'kernel_unavailable')
    return cursor


def unchanged(cursor):
    guard(kernel_cursor() == cursor, 'new_kernel_line')


def busy():
    # This is aggregate qualified firmware telemetry. No desktop client names, IDs or paths.
    values = probe.read(probe.render()/'device/agx_stats').splitlines()
    rows = [k.split() for k in values if k.startswith(b'busy_ns ')]
    ready(len(rows) == 1 and len(rows[0]) == 2 and rows[0][1].isdigit(), 'busy_counter_unavailable')
    return int(rows[0][1])


def activity(start, end, elapsed):
    ready(1 <= elapsed < 2 and end >= start, 'busy_counter_reset')
    ms = (end - start) / 1_000_000 / elapsed
    ready(ms < 40, 'gpu_busy')
    return round(ms, 5)


def room(meter):
    first, start = busy(), boot_time()
    while boot_time() - start < 1:
        meter.sample(starting=True)
        time.sleep(.09)
    return activity(first, busy(), boot_time() - start)


def sandbox(binary, node):
    # Same read-only libdrm sysfs subset as the production GGUF clients.
    cmd = check.base(binary) + ['--dev', '/dev', *limits.small_mount('/dev/shm'),
                              '--dev-bind', str(node), str(node)]
    for path in ('/sys/devices', '/sys/dev', '/sys/class/drm', '/sys/bus',
                 str(b.PRIVATE/'asahi.json'), str(b.PRIVATE/'libvulkan_asahi.so')):
        cmd += ['--ro-bind', path, path]
    cmd += ['--clearenv']
    values = dict(PATH='/usr/bin', HOME='/tmp/home', XDG_RUNTIME_DIR='/run/local', LANG='C',
                  MESA_SHADER_CACHE_DISABLE='true', VK_DRIVER_FILES=str(b.PRIVATE/'asahi.json'))
    for key, value in values.items():
        cmd += ['--setenv', key, value]
    return cmd + ['--', '/lab/check']


def execute(command, meter, cursor):
    """One process, one dispatch. No fallback, retry, cache or output files."""
    start = boot_time()
    proc = subprocess.Popen(limits.scope(command), cwd='/', start_new_session=True, env=limits.MANAGER_ENV,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        proc.stdin.close()
        checked = start
        while proc.poll() is None:
            meter.sample()
            now = boot_time()
            guard(now - start < 10, 'dispatch_timeout')
            if now - checked >= .3:
                unchanged(cursor)
                checked = now
            time.sleep(.08)
        meter.sample()
        unchanged(cursor)
        guard(boot_time() - start < 10, 'dispatch_timeout')
        payload = proc.stdout.read(1025)
        errors = proc.stderr.read(1025)
        guard(proc.returncode in (0, 1), 'sandbox_or_driver_error')
        guard(not errors, 'driver_stderr')
        need(len(payload) <= 1024, 'oversized_result')
        result = s2.decode(payload)
        need(proc.returncode == 0 and result == dict(check.GOOD, engine='d14'), 'result_mismatch')
        for _ in range(10):
            time.sleep(.1)
            meter.sample()
        unchanged(cursor)
        return result
    finally:
        if proc.poll() is None:
            # Own process group only. The sandbox PID namespace dies with its init.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                raise Stop('sandbox_teardown_timeout') from None
        for f in (proc.stdin, proc.stdout, proc.stderr):
            f.close()
