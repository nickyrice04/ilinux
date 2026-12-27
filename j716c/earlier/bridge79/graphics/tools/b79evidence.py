"""Offline validation for GPU references, application routing and paired kernel trials."""
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

GFX = Path(__file__).resolve().parents[1]
HOME = Path('/home/omarchy')
SOURCES = (GFX / 'qual.py', GFX / 'probe.py', GFX / 'tools/b79limits.py', GFX / 'tools/b79evidence.py')
SMOKE = ('S0', 'S1', 'S2-sys', 'S3-zink', 'S3-native', 'S4-forward_plus', 'S4-compat-zink',
         'S5-vulkan', 'S5-gl-zink', 'S6-tso', 'S7')
FULL = SMOKE + ('S2-sys-repeat', 'S2-sys-full', 'S2-sys-validation', 'S4-mobile', 'S4-compat')
PLANS = {
    's2-d14': (('S0', 'S2-sys', 'S2-d14', 'S7'), 2 << 30, 256, 47, 290, 0),
    'smoke': (SMOKE, 8 << 30, 1024, 161, 1325, 60),
    'full': (FULL, 12 << 30, 1024, 276, 2075, 60),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read_bytes(path, maximum):
    path = Path(path)
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.getuid()
         and not st.st_mode & 0o022 and 0 < st.st_size <= maximum
         and path.resolve(strict=True) == path.absolute(), 'evidence_file')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        need(os.path.samestat(st, os.fstat(f.fileno())), 'evidence_changed')
        raw = f.read(st.st_size + 1)
        need(len(raw) == st.st_size and os.fstat(f.fileno()).st_ctime_ns == st.st_ctime_ns
             and os.path.samestat(st, path.lstat()), 'evidence_changed')
    return raw


def read_json(path):
    def unique(rows):
        obj = dict(rows)
        need(len(rows) == len(obj), 'duplicate_key')
        return obj

    def finite(text):
        number = float(text)
        need(math.isfinite(number), 'nonfinite_number')
        return number

    try:
        return json.loads(read_bytes(path, 4 << 20), object_pairs_hook=unique,
                          parse_constant=finite, parse_float=finite)
    except (ValueError, OSError, RecursionError, OverflowError):
        return None


def complete(v, run):
    try:
        verify(v, run)
        return True
    except (AttributeError, KeyError, TypeError, ValueError, OSError, OverflowError):
        return False


REQUIRED = frozenset((
    'scope unit', 'runner alone in the scope', 'memory and pids controllers',
    'memory.max', 'memory.swap.max', 'pids.max', 'memory.oom.group',
    'systemd show', 'systemd ActiveState', 'systemd RuntimeMaxSec', 'systemd TimeoutStopSec',
    'systemd OOMPolicy', 'systemd CollectMode', 'systemd MemoryMax',
    'systemd MemorySwapMax', 'systemd TasksMax', 'scope is new',
))


def between(n, low, high):
    return type(n) is int and low <= n <= high


def seconds(value):
    # systemctl displays whole seconds as e.g. 52s or 4min 50s, and can emit microseconds.
    need(type(value) is str and 1 <= len(value) <= 32, 'scope_time')
    if re.fullmatch('[0-9]{1,12}', value):
        return int(value) / 1_000_000
    m = re.fullmatch(r'(?:(\d{1,3})min(?: )?)?(?:(\d{1,7})(s|ms|us))?', value)
    need(m is not None, 'scope_time')
    return int(m[1] or 0) * 60 + int(m[2] or 0) / {'s': 1, 'ms': 1000, 'us': 1_000_000, None: 1}[m[3]]


def counters(o, mem, tasks):
    need(type(o) is dict and between(o.get('swap_current'), 0, 0), 'scope_swap')
    for name, cap in (('memory', mem), ('pids', tasks)):
        peak = o.get(name + '_peak')
        need(between(peak, 1, cap) and between(o.get(name + '_current'), 1, peak), 'scope_peak')
    for group, keys in (('memory_events', ('high', 'max', 'oom', 'oom_kill', 'oom_group_kill')),
                        ('pids_events', ('max',))):
        events = o.get(group)
        need(type(events) is dict and all(between(events.get(k), 0, 0) for k in keys), 'scope_pressure')


def verify(v, run, *, paired=False):
    """Require every step in the selected plan and evidence for the complete scope."""
    subset = v.get('subset')
    need(subset in PLANS and (not paired or subset == 's2-d14'), 'plan_kind')
    names, memory_max, tasks_max, bound, worst, tail = PLANS[subset]
    need(v.get('schema') == 1 and v.get('tool') == 'bridge79/graphics/qual.py'
         and v.get('gpu') is True and v.get('build') in ('58', '79')
         and type(run) is str and re.fullmatch(v['build'] + '-' + subset + r'-[0-9]{8}-[0-9]{6}', run)
         and v.get('verdict') == 'pass' and between(v.get('exit'), 0, 0)
         and type(v.get('finished')) is str
         and v.get('steps') == v.get('passed') == len(names)
         and v.get('status_by_step') == dict.fromkeys(names, 'pass'), 'incomplete_plan')
    maximum = 56 if paired else worst
    tools = v.get('tools')
    need(type(tools) is dict, 's2_tools')
    for path in SOURCES:
        digest = tools.get('~/' + str(path.relative_to(HOME)))
        need(type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest), 's2_tool_digest')
        need(hashlib.sha256(read_bytes(path, 262144)).hexdigest() == digest, 'tool_identity')
    guards = v.get('guards')
    need(type(guards) is dict and guards.get('start_below_C') == 60
         and guards.get('stop_above_C') == 75 and guards.get('foreign_gpu_ms_s_below') == 40,
         'scope_guards')
    limits = guards.get('limits')
    need(type(limits) is dict and limits.get('mem_floor') == 12 << 30
         and limits.get('fsize') == 64 << 20 and limits.get('guard_frac') == 0.9, 'scope_limits')
    c = guards.get('containment')
    need(type(c) is dict and c.get('state') == 'contained' and c.get('problems') == [] and c.get('clean_exit') is True
         and 'ended' not in c and 'sample_problem' not in c, 'scope_incomplete')
    pid, outer = c.get('pid'), c.get('outer_pid')
    need(between(pid, 2, 1 << 22) and between(outer, 2, 1 << 22) and pid != outer, 'scope_pids')
    unit = f'b79g-{run}-p{outer}.scope'
    cg = c.get('cgroup')
    need(c.get('stamp') == run[-15:] and c.get('unit') == unit
         and type(cg) is str and cg.startswith('/') and not {'', '.', '..'} & set(cg.split('/')[1:])
         and cg.endswith('/' + unit), 'scope_identity')
    caps = c.get('caps')
    need(type(caps) is dict and caps.get('subset') == subset and caps.get('oom_policy') == 'kill'
         and between(caps.get('runtime_s'), bound, maximum), 'scope_policy')
    for k, want in (('memory_max', memory_max), ('tasks_max', tasks_max), ('swap_max', 0), ('stop_s', 2),
                    ('tail_s', tail), ('need_s', bound), ('design_worst_s', worst)):
        need(between(caps.get(k), want, want), 'scope_cap')
    rows = c.get('checks')
    need(type(rows) is list and len(rows) == len(REQUIRED) and
         all(type(r) is dict and r.get('ok') is True and type(r.get('check')) is str and 'got' in r
             for r in rows), 'scope_checks')
    got = {r['check']: r['got'] for r in rows}
    need(set(got) == REQUIRED, 'scope_check_set')
    for k, want in (('scope unit', unit), ('runner alone in the scope', [pid]),
                    ('memory.oom.group', '1'), ('systemd ActiveState', 'active'),
                    ('systemd OOMPolicy', 'kill'), ('systemd CollectMode', 'inactive-or-failed'),
                    ('systemd MemorySwapMax', '0'), ('systemd MemoryMax', str(memory_max)),
                    ('systemd TasksMax', str(tasks_max))):
        need(got[k] == want, 'scope_inconsistent')
    controllers = got['memory and pids controllers']
    need(type(controllers) is list and 'memory' in controllers and 'pids' in controllers
         and between(got['memory.swap.max'], 0, 0) and between(got['systemd show'], 0, 0)
         and between(got['memory.max'], 1, memory_max) and between(got['pids.max'], 1, tasks_max),
         'scope_effective')
    age = got['scope is new']
    need(type(age) in (int, float) and math.isfinite(age) and -1 <= age <= 30 and
         bound <= seconds(got['systemd RuntimeMaxSec']) <= min(maximum, caps['runtime_s'] + 5) and
         0 < seconds(got['systemd TimeoutStopSec']) <= 2, 'scope_time')
    for o in ('start', 'end'):
        counters(c.get(o), got['memory.max'], got['pids.max'])
    need(all(c['start'][k] <= c['end'][k] for k in ('memory_peak', 'pids_peak')), 'scope_peak_reset')
    steps = v.get('step_results')
    need(type(steps) is dict and set(steps) == set(v['status_by_step']) and
         all(type(row) is dict and row.get('status') == 'pass' and row.get('problems') == []
             and between(row.get('exit'), 0, 0) for row in steps.values()) and
         between(steps['S0'].get('probe_exit'), 0, 0) and steps['S7'].get('stop_lines') == []
         and steps['S7'].get('watch_stop_lines') == [] and v.get('safety_kind') is None, 'scope_steps')
