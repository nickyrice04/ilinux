#!/usr/bin/python3 -IB
"""Staged, inactive selector for reviewed, supervised 79 test clients only."""
import json
import math
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bindings as b
from bindings import need
import probe

from reviewed_79 import REVIEWED
RECEIPTS = Path(__file__).resolve().parent/'reviewed'
FLAG_KEYS = ('ac_online', 'stock_clocks', 'fresh_thermal', 'mlx_cool', 'gguf_cool',
             'ram_gt_64g', 'mlx_gpu_gt_52g', 'gguf_gpu_gt_46g')


def verify_identity(report, build):
    """Check the immutable software and kernel observations before a CPU handoff."""
    need(build in (58, 79), 'unsupported_release')
    guarded = build == 79
    need(report['schema'] == 'bridge79.inference.probe/1' and report['stack'] == b.STACK
         and report['authorized'] is False, 'wrong_probe_or_stack')
    need(report['verdict'] == 'pass' and type(report['exit']) is int and report['exit'] == 0
         and report['unavailable'] == [] and report['regressions'] == [], 'probe_failure')
    kernel = report['kernel']
    need(type(kernel['build']) is int and kernel['build'] == build, 'wrong_release')
    need(type(kernel['uptime_s']) is int and kernel['uptime_s'] > 0 and
         (not guarded or 205 <= kernel['uptime_s'] < 720), 'trial_window')
    need(report['checks'] == {
        'boot': 'guarded_trial' if guarded else 'default', 'drivers': 'pass', 'gpu': 'g17c_aurora',
        'telemetry': 'pass', 'handoff': 'metadata_only', 'gguf': dict(receipts=3, pins=33, binaries=11),
        'mlx': dict(sources=55, extensions=b.ACTIVE['extensions'], runtime=13)}, 'incomplete_preflight')
    expected = 'blocked_by_release' if guarded else 'static_match_only'
    need(report['workloads'] == dict.fromkeys(probe.TASKS, expected), 'unexpected_workload_status')
    expected_blocks = ['build79_workloads_unqualified']
    if guarded:
        expected_blocks.append('private_vulkan_release_pin_is_58')
    need(report['blockers'] == expected_blocks, 'unexpected_policy')
    return report['snapshot']


def verify_snapshot(report, build):
    """Check the full runtime observation, including post-handoff clock and resource limits."""
    state = verify_identity(report, build)
    need(report['holds'] == [] and all(state[key] is True for key in FLAG_KEYS), 'runtime_hold')
    c = state['die_c']
    need(type(c) in (int, float) and math.isfinite(c) and 0 < c < 62, 'wait_for_cooldown')
    return c


def reasons(workload, report):
    if workload not in probe.TASKS:
        return ['unknown_client']
    build = report['kernel']['build']
    if build == 58:
        return ['use_unchanged_58_guard'] if report['exit'] == 0 else ['preflight_failed']
    if build != 79:
        return ['unsupported_release']
    result = []
    try:
        verify_snapshot(report, 79)
    except b.Mismatch as exc:
        result.append(str(exc))
    except (KeyError, TypeError, ValueError, OverflowError):
        result.append('incomplete_preflight')
    matches = [digest for name, stack, digest in REVIEWED
               if name == workload and stack == b.STACK]
    if len(matches) != 1:
        result.append('no_reviewed_79_receipt')
    else:
        try:
            # Exact immutable receipt for a supervised test on the private driver.
            path = RECEIPTS/(workload + '.json')
            receipt = json.loads(b.pinned(path, matches[0], 'receipt', mode=0o400, data=True))
            need(receipt['scope'] == 'supervised-test-only' and receipt['client'] == workload
                 and receipt['stack'] == b.STACK and receipt['private_driver'] == b.SO
                 and receipt['plan'] == b.PLAN_SHA and receipt['release'] == b.TRIAL,
                 'wrong_scope')
            for item, suffix, mode in [('private_compute', '.compute.json', 0o400),
                                       ('safety_review', '.review.json', 0o400),
                                       ('test_wrapper', '.py', 0o500)]:
                b.pinned(RECEIPTS/(workload + suffix), receipt[item], 'evidence', mode=mode)
            from shape import proof
            need(proof.recorded(79, current=True)[1] == receipt['private_compute'], 'stale_compute')
        except (KeyError, ValueError, OSError, TypeError, RuntimeError):
            result.append('invalid_79_receipt')
    return result


def private_index_for_supervised_trial(workload):
    """For a future test wrapper only. Never fall back to a system ICD on failure.

    The caller still owns the live lease, CPU inhibitor, workload-specific guard
    and timeout. Never redirect the shared driver's selected() or stock().
    """
    need(os.uname().release == b.TRIAL, 'wrong_release')
    need(not reasons(workload, probe.probe()), 'not_qualified')
    need(Path(sys.argv[0]).resolve(strict=True) == RECEIPTS/(workload + '.py'), 'wrong_wrapper')
    return b.PRIVATE/'asahi.json'


def main():
    if len(sys.argv) != 1:
        return dict(verdict='unavailable', exit=2, authorized=False, reason='no_arguments')
    report = probe.probe()
    blocked = {name: reasons(name, report) for name in probe.TASKS}
    return dict(schema='bridge79.inference.candidate/1', kernel=report['kernel'],
                blocked=blocked, authorized=False, exit=report['exit'], verdict=report['verdict'])


if __name__ == '__main__':
    output = main()
    print(json.dumps(output, sort_keys=True))
    raise SystemExit(output['exit'])
