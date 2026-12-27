"""Read-only by default. Only for the J716c v10 build.
Device testing forced a restart here. Do not proceed to suspend on this build.
"""
import argparse
import fcntl
import os
from pathlib import Path
import signal
import sys
import time

PM = Path('/sys/power')
LEVEL = PM / 'pm_test'
STATS = PM / 'suspend_stats'
BAT = Path('/sys/class/power_supply/macsmc-battery')
MODES = ('freezer', 'devices', 'platform')
STOP_REASON = ('J716c v10 device test did not recover and required a restart. '
               'Device and platform tests are disabled in this helper. '
               'See lid/README.md. No power settings changed.')


def need(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def read(path):
    return path.read_text().strip()


def put(path, value):
    if path == LEVEL and value in ('devices', 'platform'):
        raise RuntimeError(STOP_REASON)
    data = (value + '\n').encode()
    with path.open('wb', buffering=0) as handle:
        need(handle.write(data) == len(data), 'short power-control write')


def trial(mode, get=read, send=put):
    need(mode in MODES, 'unsupported test')
    need('[none]' in get(LEVEL).split(), 'another PM test is active')
    try:
        send(LEVEL, mode)
        need('[' + mode + ']' in get(LEVEL).split(), 'test selector did not latch')
        send(PM / 'state', 'freeze')
    finally:
        value = get(LEVEL).split()
        if '[' + mode + ']' in value:
            send(LEVEL, 'none')
        need('[none]' in get(LEVEL).split(), 'check /sys/power/pm_test before continuing')


def counts():
    return tuple(int(read(STATS / name)) for name in ('success', 'fail'))


def check():
    need(os.uname().release == '7.3.0-1-58-ARCH' and b'apple,j716c' in
         Path('/proc/device-tree/compatible').read_bytes().split(b'\0'), 'unexpected build or model')
    need('freeze' in read(PM / 'state').split(), 'no s2idle interface')
    levels = read(LEVEL).split()
    need('[none]' in levels and all(x in levels for x in MODES), 'unexpected PM test configuration')
    need(read(Path('/sys/module/suspend/parameters/pm_test_delay')) == '5', 'unexpected delay')
    need(int(read(BAT / 'capacity')) >= 40, 'charge the battery first')
    need(read(Path('/sys/class/input/input0/name')) == 'Apple SMC power/lid events', 'lid input changed')
    print('J716c v10 ·', read(PM / 'mem_sleep'), '· suspend qualification stopped after a forced restart')
    print('Suspend counters (including tests), successes and failures', *counts())
    print('Battery', read(BAT / 'capacity') + '%', read(BAT / 'status'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', choices=MODES, help='one supervised kernel self-test')
    mode = parser.parse_args().test
    if mode in ('devices', 'platform'):
        raise RuntimeError(STOP_REASON)
    check()
    if not mode:
        print('Read-only check complete. No suspend attempted.')
        return
    need(os.geteuid() == 0 and sys.stdin.isatty(), 'run from a local administrator terminal')
    print('Save work. Disconnect docks, external storage and external displays. Keep the lid open.')
    print('The screen may go dark. A driver hang may require a forced restart.')
    need(input('Type ' + mode + ' to run this single test or Enter to cancel: ') == mode, 'cancelled')
    with LEVEL.open('rb') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check()
        need(not any(read(p) == 'connected' for p in Path('/sys/class/drm').glob('card*-*/status')
                     if 'eDP-' not in str(p)), 'external display connected')
        need(not any(p.name.startswith(('sd', 'mmcblk')) for p in Path('/sys/block').iterdir()),
             'disconnect external storage')
        os.sync()
        initial = counts()
        before = read(PM / 'mem_sleep')
        print('Starting', mode, flush=True)
        signals = {signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGQUIT, signal.SIGTSTP}
        saved = signal.pthread_sigmask(signal.SIG_BLOCK, signals)
        try:
            start = time.clock_gettime(time.CLOCK_BOOTTIME)
            trial(mode)
            duration = time.clock_gettime(time.CLOCK_BOOTTIME) - start
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, saved)
        print('Elapsed seconds', round(duration, 2), '· PM test reset to none')
        need(read(PM / 'mem_sleep') == before and counts() == (initial[0]+1, initial[1])
             and 4.5 <= duration <= 30, 'unexpected result, stop testing')
        print('Kernel self-test returned. Check the display, input, network and kernel log.')
        print('This does not prove sleep, lid wake or battery savings.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, EOFError) as exc:
        sys.exit('Stopped. ' + str(exc))
