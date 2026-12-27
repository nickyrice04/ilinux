#!/usr/bin/python3 -IB
"""Supervisor for a single d14 packed dispatch. plan/check/report never submit work."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import bindings as b
from bindings import need
import candidate
import probe
from shape import check, limits, proof, s2, watch

USAGE = ('trial.py plan | report 58|79 | check|run --s2 LATEST-s2d14-BUILD.json '
         '--until HH:MM:SS [--reference PACKED_58.json]')
STATUS = {0:'pass', 1:'regression', 2:'unavailable', 5:'safety-stop', 6:'not-ready'}


def plan():
    return dict(usage=USAGE, hardware_tested=False, authorized=False, scope='synthetic_only',
                builds=[58,79], stock_default=58, driver='d14', binary_sha256=check.BINARY,
                driver_sha256=b.SO, spirv_sha256=check.SPIRV,
                max_wall_s=watch.MAX_WALL, dispatch_timeout_s=10, fence_timeout_s=2,
                resource_limits=limits.policy(),
                slot_s=[watch.MAX_WALL,900], clock='local_same_day',
                trial79=dict(first_uptime_s=watch.FIRST_TRIAL, stop_before_s=watch.LAST_TRIAL,
                             reference='exact packed 58 receipt from paired latest 58 S2'),
                needs=['supervised_slot', 'matching_installed_release', 'current_paired_s2',
                       'shared_session_lease', 'cpu_inhibitor_and_stock_policy', 'clean_kernel_log',
                       'AC', 'start_under_60C_75W', 'gpu_busy_below_40ms_per_s', 'memory_headroom'],
                live_limits=dict(die_below_C=70, battery_below_C=41, power_below_W=165),
                one_attempt_per_s2=True, shader_cache=False, launches=0, models=0,
                expected=dict(check.GOOD,engine='d14'))


def parse(args):
    need(len(args) in (5, 7) and args[0] in ('check', 'run'), 'arguments')
    options = dict(zip(args[1::2], args[2::2], strict=True))
    need(len(options)*2+1 == len(args) and set(options) in
         ({'--s2','--until'}, {'--s2','--until','--reference'}), 'arguments')
    return options


def handoff(build, lease, window):
    watch.lease_valid(lease)
    # The stock limits can precede the thermal service's next publication.
    # Only the pre-existing 58 host gets a brief wait, with no device work.
    stop = watch.boot_time() + 1.4
    while True:
        report = probe.probe()
        state = watch.before_lease(report, build)
        if state != 'awaiting_inhibitor':
            candidate.verify_snapshot(report, build)
            watch.lease_valid(lease)
            return
        watch.ready(watch.boot_time() < stop, 'cpu_handoff_not_confirmed')
        window.admit(16)
        time.sleep(.1)


def prepare(build, options):
    need((build == 79) == ('--reference' in options), 'reference_required_only_on_79')
    watch.environment()
    window = watch.Window(build, options['--until'])
    state = watch.before_lease(probe.probe(), build)
    for path, key in (watch.SMC_SOURCE, watch.LOCK_SOURCE):
        b.pinned(path, key, 'supervisor_source')
    check.sources()
    paired, reference = proof.inputs(build, options['--s2'], options.get('--reference'), live=True)
    receipt = proof.receipt_path(paired)
    watch.ready(not probe.exists(receipt), 's2_already_consumed')
    expected = proof.expected(build, paired, reference)
    window.admit(38)
    return window, expected, state


def live(build, options, window, expected, output):
    def recheck():
        pair, baseline = proof.inputs(build, options['--s2'], options.get('--reference'), live=True)
        need(expected == proof.expected(build, pair, baseline), 'evidence_or_policy_changed')
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.packed-') as tmp:
        folder = Path(tmp)
        check.build(folder)
        window.admit(23)
        with watch.acquire() as lease:
            handoff(build, lease, window)
            window.admit(16)
            node = watch.render_node()
            meter = watch.Meter(lease, window)
            meter.sample(starting=True)
            cursor = watch.kernel_cursor()
            load = watch.room(meter)
            recheck()
            b.drivers()
            b.pinned(folder/'check', check.BINARY, 'scene_binary', mode=0o500)
            command = watch.sandbox(folder/'check', node)
            need(watch.render_node() == node, 'render_node_changed')
            watch.unchanged(cursor)
            meter.sample(starting=True)
            window.admit(14)
            path = proof.receipt_path(expected['s2'])
            with proof.reserve(expected['s2']) as out:
                output['attempted'] = True
                result = watch.execute(command, meter, cursor)
                meter.sample()
                recheck()
                candidate.verify_identity(probe.probe(), build)
                watch.unchanged(cursor)
                meter.sample()
                window.during()
                document = dict(expected, result=result, started_uptime_s=window.start,
                                finished_uptime_s=watch.boot_time(), meter=meter.summary, busy_ms_s=load)
                proof.verify(document, build, expected['s2'], expected['reference_58'])
                key = proof.commit(out, path, document)
                output.update(hardware_tested=True, meter=meter.summary, result=result, busy_ms_s=load,
                              receipt=str(path.relative_to(b.ROOT)), receipt_sha256=key)


def perform(args, output):
    if args == ['plan']:
        output.update(plan())
        return
    if len(args) == 2 and args[0] == 'report' and args[1] in ('58', '79'):
        build = int(args[1])
        doc, key = proof.recorded(build, current=False)
        output.update(build=build, hardware_tested=True, historical=True,
                      result=doc['result'], receipt_sha256=key, meter=doc['meter'])
        return
    options = parse(args)
    release = os.uname().release
    need(release in b.AURORA, 'unsupported_host')
    build = 79 if release == b.TRIAL else 58
    output.update(build=build, driver='d14')
    if args[0] == 'run':
        check.restrict()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, watch.interrupted)
    window, expected, state = prepare(build, options)
    output.update(s2=expected['s2']['run'], cpu=state, stack=b.STACK)
    if args[0] == 'check':
        output.update(untested=['session_lease', 'smc', 'render_access', 'kernel_cursor',
                                'activity', 'runtime_binary', 'gpu_dispatch'])
        return
    live(build, options, window, expected, output)


def main(args):
    report = dict(schema='bridge79.inference.shape-trial/1', authorized=False,
                  attempted=False, hardware_tested=False, models=0, scope='synthetic_only')
    rc = 0
    try:
        perform(args, report)
    except watch.NotReady as exc:
        rc = 5 if report['attempted'] else 6
        report.update(reason=str(exc))
    except watch.Stop as exc:
        rc = 5
        report.update(reason=str(exc))
    except b.Mismatch as exc:
        rc = 2 if str(exc) in ('arguments','unsupported_host','invalid_deadline') else 1
        report.update(reason=str(exc))
    except FileNotFoundError:
        rc = 5 if report['attempted'] else 2
        report.update(reason='missing_evidence_or_dependency')
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError, RuntimeError,
            OverflowError, RecursionError, subprocess.SubprocessError, KeyboardInterrupt):
        rc = 5 if report['attempted'] else 2
        report.update(reason='incomplete_or_unavailable')
    report.update(exit=rc, verdict=STATUS[rc])
    return report


if __name__ == '__main__':
    result = main(sys.argv[1:])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    raise SystemExit(result['exit'])
