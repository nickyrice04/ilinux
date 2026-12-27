#!/usr/bin/python3 -IB
"""Read-only 58 vs. supervised 79 inference preflight. Never launches a client."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import stat
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bindings as b
from bindings import need

GIB = 1 << 30
DRM = Path('/sys/class/drm')
DT = Path('/sys/firmware/devicetree/base')
TASKS = ('mlx_cli', 'dsh', 'fast_chat', 'reader')
BOOT_APPEND = ['idle=nop', 'arm64.nowfxt']


def read(path):
    """Only kernel metadata and root-owned runtime files. Never open a node."""
    path = Path(path)
    need(path.parts[:2] in (('/', 'sys'), ('/', 'proc'), ('/', 'run')), 'metadata_path')
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        delegated = (path == Path('/proc/self/cgroup') or
                     path.is_relative_to('/sys/fs/cgroup'))
        need(stat.S_ISREG(st.st_mode) and (st.st_uid == 0 or
             (delegated and st.st_uid == os.getuid())), 'metadata_type')
        with open(f'/proc/self/fd/{fd}', 'rb') as f:
            data = f.read(65537)
        need(len(data) <= 65536, 'metadata_size')
        return data
    finally:
        os.close(fd)


def exists(path):
    try:
        Path(path).lstat()
        return True
    except FileNotFoundError:
        return False


def check_measurements(raw, expected):
    seen = {}
    for line in raw.splitlines():
        row = line.split()
        need(len(row) == 5 and row[2] not in seen, 'measurement_format')
        seen[row[2]] = row[4]
    need(seen == expected, 'boot_measurements')


def boot(release):
    plan = json.loads(b.pinned(b.PLAN, b.PLAN_SHA, 'guarded_plan', data=True))
    guarded = release == b.TRIAL
    expected = plan['expect' if guarded else 'base']
    check_measurements(read('/sys/firmware/aurora/boot_security/measurements').decode(),
                       expected['measurements'])
    words = plan['expect']['cmdline_words']
    if not guarded:
        words = ['panic=0' if v.startswith('panic=') else v for v in words[:10]]
    need(read('/proc/cmdline').decode().split() == words + BOOT_APPEND, 'boot_arguments')
    marker = DT/'chosen/aurora,trial'
    if guarded:
        need(exists(marker) and read(marker) in (b'aurora/stage2-eye79.bin\0',
                                                b'aurora/stage2-eye79.bin'), 'trial_marker')
        need(not exists('/sys/module/apple_sep'), 'sep_unexpected')
        need(not exists('/run/eyelinux-cpu/status'), 'adaptive_status_unexpected')
    else:
        need(not exists(marker), 'trial_marker')
    need(read('/sys/module/watchdog/parameters/handle_boot_enabled').strip() == b'Y' and
         int(read('/sys/module/watchdog/parameters/open_timeout')) == (900 if guarded else 0) and
         int(read('/proc/sys/kernel/panic')) == (10 if guarded else 0), 'watchdog_policy')
    need(hashlib.sha256(read(DT/'compatible')).hexdigest() == b.BOARD, 'board')
    return 'guarded_trial' if guarded else 'default'


def render():
    result = [p for p in DRM.iterdir() if re.fullmatch(r'renderD[0-9]+', p.name)]
    need(len(result) == 1, 'render_count')
    return result[0]


def check_gpu_note(release, note):
    build_id, _ = b.AURORA[release]
    need(note == bytes.fromhex('040000001400000003000000474e5500' + build_id), 'aurora_live')


def gpu(release):
    _, digest = b.AURORA[release]
    b.pinned(Path('/usr/lib/modules')/release/'kernel/drivers/gpu/drm/asahi/aurora.ko',
             digest, 'aurora_file', owner=0)
    check_gpu_note(release, read('/sys/module/aurora/notes/.note.gnu.build-id'))
    need(read('/sys/module/aurora/initstate').strip() == b'live' and
         not read('/sys/module/aurora/taint').strip(), 'aurora_state')
    r = render()
    device = r/'device'
    need(read(r/'dev').strip() == f'226:{int(r.name[7:])}'.encode() and
         (device/'driver').resolve(strict=True).name == 'aurora' and
         (device/'driver/module').resolve(strict=True) == Path('/sys/module/aurora') and
         read(device/'of_node/compatible') == b'apple,agx-g17c\0apple,agx-g17s\0', 'gpu_identity')
    return 'g17c_aurora'


def handoff():
    # Both supervisors require a non-null lease.pause even if the adaptive
    # service is masked. Check metadata only. The actual locks stay untouched.
    inhibit = Path('/var/lib/eyelinux-cpu/inhibit')
    st = inhibit.lstat()
    need(inhibit.resolve(strict=True) == inhibit and stat.S_ISREG(st.st_mode)
         and st.st_uid == 0 and not st.st_mode & 0o022 and st.st_nlink == 1
         and os.access(inhibit, os.R_OK), 'cpu_inhibit_file')
    runtime = Path('/run/user/1000')
    b.directory(runtime, 0o700, 'runtime_directory')
    lock = runtime/'eyelinux-v10.lock'
    if exists(lock):
        st = lock.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_uid == 1000 and st.st_nlink == 1
             and stat.S_IMODE(st.st_mode) == 0o600, 'session_lock_type')
    return 'metadata_only'


def memory():
    avail, = [v for v in read('/proc/meminfo').splitlines() if v.startswith(b'MemAvailable:')]
    _, amount, unit = avail.split()
    need(unit == b'kB' and int(amount) > 0, 'memory_format')
    ram = int(amount) * 1024
    # Do not count reclaimable pages within the cgroup's high/max limits.
    root = Path('/sys/fs/cgroup')
    group, = [s[3:] for s in read('/proc/self/cgroup').decode().splitlines() if s.startswith('0::')]
    need(group.startswith('/') and '..' not in Path(group).parts, 'memory_group')
    current = root/group.lstrip('/')
    while current != root:
        for key in ('memory.max', 'memory.high'):
            try:
                cap = read(current/key).strip()
            except FileNotFoundError:
                continue
            if cap != b'max':
                used = int(read(current/'memory.current'))
                need(min(used, int(cap)) >= 0, 'memory_group')
                ram = min(ram, int(cap) - used)
        current = current.parent
    counts = {}
    for line in read(render()/'device/gpu_memory').splitlines():
        k, v = line.split()
        need(k not in counts, 'gpu_memory_duplicate')
        counts[k] = int(v)
    limit, committed = counts[b'held_limit'], counts[b'user_committed']
    need(limit > 0 and committed >= 0, 'gpu_memory_format')
    return max(0, ram), max(0, limit - committed)


def thermal(state, now):
    need(all(type(state[k]) in (int, float) and math.isfinite(state[k]) for k in ('t', 'die_c')),
         'thermal_format')
    need(-1 < now - state['t'] < 4, 'thermal_stale')
    need(0 < state['die_c'] < 85 and state['fan_assist']['status'] in ('idle', 'engaged')
         and len(state['fans_rpm']) == 2 and
         all(type(n) is int and n >= 0 for n in state['fans_rpm']) and
         not any(state['events'].get(k) for k in ('sensor-lost', 'down', 'hard')), 'thermal_guard')


def snapshot():
    ram, gpu_free = memory()
    state = json.loads(read('/run/ilinux-cpu/thermal.json'))
    thermal(state, time.time())
    ceilings = [int(read(f'/sys/devices/system/cpu/cpufreq/policy{i}/scaling_max_freq'))
                for i in (0, 6, 12)]
    stock = (int(read('/run/ilinux-cpu/request')) == state['requested_khz'] == 2100000 and
             state['cap_khz'] == 1992000 and ceilings == [1992000, 1992000, 1980000])
    ac = int(read('/sys/class/power_supply/macsmc-ac/online'))
    need(ac in (0, 1), 'power_source')
    return dict(ac_online=bool(ac), stock_clocks=stock, fresh_thermal=True,
                die_c=round(state['die_c'], 1),
                mlx_cool=state['die_c'] < 64.5, gguf_cool=state['die_c'] < 62,
                ram_gt_64g=ram > 64*GIB, mlx_gpu_gt_52g=gpu_free > 52*GIB,
                gguf_gpu_gt_46g=gpu_free > 46*GIB)


class Deadline(BaseException):
    pass


def timeout(*_):
    raise Deadline()


def probe():
    result = dict(schema='bridge79.inference.probe/1', authorized=False, stack=b.STACK, kernel={'build': 'other'},
                  checks={}, regressions=[], unavailable=[], holds=[], snapshot={},
                  workloads=dict.fromkeys(TASKS, 'unverified'),
                  blockers=['build79_workloads_unqualified'],
                  untested=['device_node_access', 'session_lease_and_cpu_handoff',
                            'direct_smc_and_power', 'model_integrity', 'full_desktop_manifest',
                            'vulkan_compute', 'output_correctness', 'latency_and_throughput'])
    def check(name, fn):
        try:
            value = fn()
            result['checks'][name] = 'pass' if value is None else value
        except b.Mismatch as exc:
            result['regressions'].append(str(exc))
        except FileNotFoundError:
            result['regressions'].append(name + '_missing')
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
            result['regressions'].append(name + '_malformed')
        except (OSError, RuntimeError):
            result['unavailable'].append(name + '_unreadable')

    def collect():
        release = os.uname().release
        if release not in b.AURORA or os.uname().machine != 'aarch64' or os.sysconf('SC_PAGE_SIZE') != 16384:
            result['unavailable'].append('unsupported_host')
            return
        if not (os.getuid() == os.geteuid() == 1000 and Path.home() == b.HOME):
            result['unavailable'].append('owner_session_required')
            return
        uptime = int(float(read('/proc/uptime').split()[0]))
        trial = release == b.TRIAL
        result['kernel'] = dict(build=79 if trial else 58, uptime_s=uptime)
        if trial:
            result['blockers'].append('private_vulkan_release_pin_is_58')
            if uptime < 205 or uptime >= 720:
                result['holds'].append('outside_conservative_window')
        check('boot', lambda: boot(release))
        check('gpu', lambda: gpu(release))
        check('drivers', b.drivers)
        check('handoff', handoff)
        check('mlx', b.mlx)
        check('gguf', b.gguf)
        check('telemetry', lambda: result.update(snapshot=snapshot()))
        result['holds'].extend(k for k, ok in result['snapshot'].items() if ok is False)
        for task in TASKS:
            family = 'mlx' if task in ('mlx_cli', 'dsh') else 'gguf'
            if all(k in result['checks'] for k in ('boot', 'gpu', 'drivers', 'handoff', family)):
                result['workloads'][task] = 'blocked_by_release' if trial else 'static_match_only'

    start = time.monotonic()
    previous = signal.signal(signal.SIGALRM, timeout)
    try:
        signal.setitimer(signal.ITIMER_REAL, 4)
        collect()
    except Deadline:
        result['unavailable'].append('deadline')
    except Exception:
        result['unavailable'].append('probe_error')
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    rc = 1 if result['regressions'] else 2 if result['unavailable'] else 0
    result.update(verdict=('pass', 'regression', 'unavailable')[rc], exit=rc,
                  elapsed_ms=round(1000*(time.monotonic()-start)))
    return result


if __name__ == '__main__':
    if len(sys.argv) != 1:
        print(json.dumps(dict(schema='bridge79.inference.probe/1', verdict='unavailable',
                              exit=2, authorized=False, unavailable=['no_arguments'])))
        raise SystemExit(2)
    output = probe()
    print(json.dumps(output, sort_keys=True, allow_nan=False))
    raise SystemExit(output['exit'])
