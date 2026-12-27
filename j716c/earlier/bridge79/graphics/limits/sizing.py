#!/usr/bin/env python3
"""Derives the scope caps of b79limits.CAPS from saved run data and writes limits/caps.json. Reads files only: it
opens no device, starts no process, and reads no journal.

    nice -n 19 python3 -IB limits/sizing.py            # writes limits/caps.json, exit 1 if a cap is below its basis

Saved data used:
- bridge79 GPU runs: evidence/runs/*/verdict.json (step and run wall time; scope peaks once recorded)
- summit/graphics lab runs: runs/apps-*/*/result.json and sensors.jsonl (app wall time, GPU client processes)
- largest file and largest run directory under both run trees (file-size and evidence-space limits)
Saved runs before the scope existed hold no memory or task counts. Until a contained run records memory.peak and
pids.peak, the memory and task caps rest on the saved process composition (which programs each plan runs) and
stay as set; with peaks, the recommendation is 3x the memory peak and 4x the task peak, rounded up.
"""
import datetime as dt, json, math, os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LAB_RUNS = ROOT.parents[1] / 'graphics' / 'runs'
sys.dont_write_bytecode = True
MiB, GiB = 1 << 20, 1 << 30

# what each plan runs (qual.py PLANS and STEPS), with the GPU clients the saved sensors show for those step kinds
COMPOSITION = {
    's2-d14': 'runner, journalctl, probe, vkqual smoke on two Vulkan drivers (one bwrap trial at a time)',
    'smoke': 's2 composition plus glmatrix (GL, Zink), Godot Forward+ and Compatibility-on-Zink under Weston, '
             'Blender Vulkan and GL-on-Zink under Weston and Xwayland, Box64 litmus; one trial at a time',
    'full': 'smoke plus vkqual full size, the vkqual repeat, Vulkan validation layers with synchronization '
            'validation, Godot Mobile and Compatibility; one trial at a time',
}


def ceil_to(n, q):
    return int(math.ceil(n / q) * q)


def collect(evid, lab_runs):
    """Raw observations from saved files."""
    obs = {'runs': [], 'apps': {}, 'clients': {}, 'largest_file': (0, None), 'largest_run_dir': (0, None)}
    for v in sorted(Path(evid).glob('*/verdict.json')):
        try:
            d = json.loads(v.read_text())
        except (OSError, ValueError):
            continue
        try:
            wall = (dt.datetime.fromisoformat(d['finished']) - dt.datetime.fromisoformat(d['started'])).total_seconds()
        except (KeyError, TypeError, ValueError):
            wall = None
        steps = {}
        for sid, s in (d.get('step_results') or {}).items():
            t = (s.get('trial') or {}).get('wall_s')
            ts = [x.get('wall_s') for x in (s.get('trials') or {}).values() if x.get('wall_s') is not None]
            steps[sid] = t if t is not None else (sum(ts) if ts else None)
        end = ((d.get('guards') or {}).get('containment') or {}).get('end') or {}
        obs['runs'].append({'run': v.parent.name, 'subset': d.get('subset'), 'verdict': d.get('verdict'),
                            'gpu': d.get('gpu'), 'wall_s': wall, 'steps': steps,
                            'memory_peak': end.get('memory_peak'), 'pids_peak': end.get('pids_peak')})
    for r in sorted(Path(lab_runs).glob('apps-*/*/result.json')):
        try:
            d = json.loads(r.read_text())
        except (OSError, ValueError):
            continue
        m = re.match(r'\d+-(godot|blender)_\w+?_(forward_plus|mobile|compat-zink|compat|vulkan|gl-zink|gl)$',
                     r.parent.name)
        if not m or d.get('status') != 'ok' or d.get('wall_s') is None:
            continue
        key = f'{m.group(1)}:{m.group(2)}'
        obs['apps'][key] = max(obs['apps'].get(key, 0), d['wall_s'])
        try:
            for line in (r.parent / 'sensors.jsonl').read_text().splitlines()[:2000]:
                for c in (json.loads(line).get('tree_gpu_ns') or {}):
                    obs['clients'].setdefault(key, set()).add(c)
        except (OSError, ValueError):
            pass
    for root in (Path(evid), Path(lab_runs)):
        if not root.is_dir():
            continue
        for run in root.iterdir():
            if not run.is_dir():
                continue
            total = 0
            for d, _, files in os.walk(run):
                for f in files:
                    try:
                        n = os.lstat(os.path.join(d, f)).st_size
                    except OSError:
                        continue
                    total += n
                    if n > obs['largest_file'][0] and not f.endswith('.so'):   # installed driver copies are not output
                        obs['largest_file'] = (n, os.path.relpath(os.path.join(d, f), root.parent))
            if total > obs['largest_run_dir'][0]:
                obs['largest_run_dir'] = (total, os.path.relpath(run, root.parent))
    obs['clients'] = {k: sorted(v) for k, v in obs['clients'].items()}
    return obs


PAIRED = {'slot_s': 56, 'kill_s': 60}      # bridge79/paired.py: local slot of `gpu s2-d14` and its outer kill


def derive(obs, plans, steps, plan_bound, caps, limits, design_worst, timing):
    """Recommended caps from observations. Pure: the tests call it with synthetic observations. timing: tail_s (per
    plan), stop_s, outer_grace_s."""
    out = {}
    for subset in ('s2-d14', 'smoke', 'full'):
        plan = plans[subset]
        runs = [r for r in obs['runs'] if r['subset'] == subset and r['gpu']]
        walls = [r['wall_s'] for r in runs if r['wall_s'] is not None]
        peaks_m = [r['memory_peak'] for r in runs if r.get('memory_peak')]
        peaks_t = [r['pids_peak'] for r in runs if r.get('pids_peak')]
        step_max = {}
        for r in runs:
            for sid, w in r['steps'].items():
                if w is not None:
                    step_max[sid] = max(step_max.get(sid, 0), w)
        cur = caps[subset]
        if peaks_m:
            mem = max(ceil_to(3 * max(peaks_m), 256 * MiB), 512 * MiB)
            mem_basis = f'3x the largest recorded scope memory.peak ({max(peaks_m)} B over {len(peaks_m)} runs)'
        else:
            mem = cur['memory_max']
            mem_basis = 'no saved memory measurement yet; composition: ' + COMPOSITION[subset]
        if peaks_t:
            tasks = max(ceil_to(4 * max(peaks_t), 64), 64)
            tasks_basis = f'4x the largest recorded scope pids.peak ({max(peaks_t)} over {len(peaks_t)} runs)'
        else:
            tasks = cur['tasks_max']
            tasks_basis = 'no saved task count yet; composition: ' + COMPOSITION[subset]
        out[subset] = {
            'steps': plan, 'plan_bound_s': plan_bound(plan),
            'design_worst_s': design_worst(plan, steps, timing['tail_s'][subset]), 'tail_s': timing['tail_s'][subset],
            'saved_runs': len(runs), 'saved_wall_max_s': max(walls) if walls else None,
            'saved_step_wall_max_s': step_max,
            'runtime_rule': 'RuntimeMaxSec = min(design worst case, slot + tail); never below the plan bound; '
                            f'TimeoutStopSec {timing["stop_s"]} s',
            'memory_max': cur['memory_max'], 'memory_recommended': mem, 'memory_basis': mem_basis,
            'tasks_max': cur['tasks_max'], 'tasks_recommended': tasks, 'tasks_basis': tasks_basis,
            'below_basis': [k for k, a, b in (('memory_max', cur['memory_max'], mem), ('tasks_max', cur['tasks_max'],
                                                                                        tasks)) if a < b],
        }
    big = obs['largest_file'][0]
    out['files'] = {'largest_saved_file': {'bytes': big, 'path': obs['largest_file'][1]},
                    'fsize': limits['fsize'], 'fsize_over_largest': round(limits['fsize'] / big, 1) if big else None,
                    'largest_run_dir': {'bytes': obs['largest_run_dir'][0], 'path': obs['largest_run_dir'][1]},
                    'evidence_free': limits['evidence_free']}
    out['apps_wall_max_s'] = obs['apps']
    out['gpu_clients_by_app'] = obs['clients']
    order = [caps[s]['memory_max'] for s in ('s2-d14', 'smoke', 'full')]
    d14 = plan_bound(plans['s2-d14'])
    run_d14 = min(design_worst(plans['s2-d14'], steps, timing['tail_s']['s2-d14']),
                  PAIRED['slot_s'] + timing['tail_s']['s2-d14'])
    out['paired_s2_d14'] = {
        'slot_s': PAIRED['slot_s'], 'outer_kill_s': PAIRED['kill_s'], 'plan_bound_s': d14, 'runtime_max_s': run_d14,
        'scope_gone_by_s': run_d14 + timing['stop_s'],
        'entry_kills_own_scope_at_s': run_d14 + timing['stop_s'] + timing['outer_grace_s']}
    out['checks'] = {'s2_d14_smallest': order[0] == min(order), 'full_at_least_smoke': order[2] >= order[1],
                     'paired_slot_covers_plan': d14 <= PAIRED['slot_s'],
                     'paired_scope_gone_before_kill': run_d14 + timing['stop_s'] < PAIRED['kill_s'],
                     'paired_entry_acts_before_kill': run_d14 + timing['stop_s'] + timing['outer_grace_s']
                     < PAIRED['kill_s']}
    return out


def main(argv):
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(ROOT))
    import b79limits as L
    import qual as q
    obs = collect(q.EVID, LAB_RUNS)
    d = derive(obs, q.PLANS, q.STEPS, q.plan_bound, L.CAPS, L.LIMITS, L.design_worst,
               {'tail_s': L.TAIL_S, 'stop_s': L.STOP_S, 'outer_grace_s': L.OUTER_GRACE_S})
    d['generated'] = dt.datetime.now().isoformat(timespec='seconds')
    d['sources'] = {'bridge_runs': [r['run'] for r in obs['runs']], 'lab_runs_root': 'summit/graphics/runs'}
    (HERE / 'caps.json').write_text(json.dumps(d, indent=1, sort_keys=True))
    bad = {s: d[s]['below_basis'] for s in ('s2-d14', 'smoke', 'full') if d[s]['below_basis']}
    print(json.dumps({'caps': {s: [d[s]['memory_max'], d[s]['tasks_max']] for s in ('s2-d14', 'smoke', 'full')},
                      'saved_wall_max_s': {s: d[s]['saved_wall_max_s'] for s in ('s2-d14', 'smoke', 'full')},
                      'paired_s2_d14': d['paired_s2_d14'], 'below_basis': bad, 'checks': d['checks']}))
    return 1 if bad or not all(d['checks'].values()) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
