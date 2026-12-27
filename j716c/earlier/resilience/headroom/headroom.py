#!/usr/bin/python3 -IB
"""Take one read-only sample of shared-memory space, available RAM, memory stalls and OOM kills.

Useful when an app stalls or closes. It cannot tell which program is responsible, and it is not a
go-ahead for a large job. Exit 0: no low reading. 1: something is low. 2: nothing low, but a reading is missing.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

SCHEMA = 'eyelinux-headroom/1'
SHM = Path('/dev/shm')
FILES = {'meminfo': '/proc/meminfo', 'pressure': '/proc/pressure/memory', 'vmstat': '/proc/vmstat'}
LIMIT = 65536
MIB = 1 << 20
# Proposed defaults. They mark readings worth a look, not the point where something fails.
SHARED_USED, SHARED_FREE_MIB = 90, 256      # Percent used, or less than this free.
RAM_FREE, RAM_FREE_MIB = 5, 2048            # Percent available, or less than this.
STALL_SOME, STALL_FULL = 10, 5              # Percent of the last 10 seconds.

ATTENTION = {
    'shared-space-low': 'Shared memory is nearly full. The desktop and apps can fail or close when they need more of it, '
                        'even if RAM is available.',
    'shared-files-low': 'Shared memory can hold few more files. New ones can fail even if space is free.',
    'ram-low': 'Little RAM is available. Apps may stall, or the system may close one to recover.',
    'memory-stalls': 'Programs were recently waiting for memory. This can make apps stall.',
}
NOTES = {
    'no-swap': 'There is no swap, so there is less time to react when RAM runs out.',
    'swap-full': 'Swap is nearly full.',
    'oom-earlier': 'The kernel has closed at least one process for lack of memory since startup. '
                   'This count does not show which one or when.',
    'space-is-not-ram': 'Free shared memory is a size limit, not reserved RAM. It is larger than the RAM available now.',
}
UNKNOWN = {
    'shared-memory': 'Shared-memory space could not be read.',
    'ram': 'Available RAM could not be read.',
    'swap': 'Swap could not be read.',
    'stalls': 'Memory stalls could not be read.',
    'oom-kills': 'The OOM kill count could not be read.',
}
CAVEAT = ('One sample only. It does not show which program uses the memory or why, and it cannot tell whether '
          'a job will fit. Limits set for a single app are not included.')
ADVICE = ('Save your work if you can, then close programs you no longer need. Closing a program does not always free '
          'its shared memory. If the low reading stays, save everything and restart when convenient.')


def need(ok):
    if not ok:
        raise ValueError('unusable reading')


def read_file(name):
    """Read a kernel text file to its end, but never more than LIMIT."""
    fd = os.open(FILES[name], os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        data = bytearray()
        while piece := os.read(fd, LIMIT + 1 - len(data)):
            data.extend(piece)
            need(len(data) <= LIMIT)
        return bytes(data)
    finally:
        os.close(fd)


def read_shared():
    """Space limits of the shared-memory mount. A plain folder would describe some other file system."""
    st = os.lstat(SHM)
    need(stat.S_ISDIR(st.st_mode) and st.st_dev != os.lstat(SHM.parent).st_dev)
    return os.statvfs(SHM)


def field(data, pattern):
    """Exactly one matching line, with a number of sane length."""
    need(len(data) <= LIMIT)
    found = re.findall(rb'^' + pattern + rb'$', data, re.M)
    need(len(found) == 1)
    return found[0]


def percent(part, whole):
    return round(100 * part / whole, 1)


def shared(fs):
    size, free = fs.f_blocks * fs.f_frsize, fs.f_bavail * fs.f_frsize
    need(0 < size < 1 << 60 and 0 <= free <= size and 0 <= fs.f_favail <= fs.f_files)
    view = dict(size_mib=size // MIB, free_mib=free // MIB, used_pct=percent(size - free, size),
                files_used_pct=percent(fs.f_files - fs.f_favail, fs.f_files) if fs.f_files else None)
    return (view, 100*(size-free) >= SHARED_USED*size or free < SHARED_FREE_MIB*MIB,
            fs.f_files > 0 and 100*(fs.f_files-fs.f_favail) >= SHARED_USED*fs.f_files)


def ram(data):
    total, free = (int(field(data, name + rb': +(\d{1,15}) kB')) for name in (b'MemTotal', b'MemAvailable'))
    need(0 < total and free <= total)
    try:
        everywhere = int(field(data, rb'Shmem: +(\d{1,15}) kB')) // 1024
    except ValueError:
        everywhere = None
    view = dict(total_mib=total // 1024, available_mib=free // 1024, available_pct=percent(free, total),
                all_shared_mib=everywhere)
    return view, 100*free < RAM_FREE*total or free < RAM_FREE_MIB*1024


def swap(data):
    total, free = (int(field(data, name + rb': +(\d{1,15}) kB')) for name in (b'SwapTotal', b'SwapFree'))
    need(free <= total)
    return dict(total_mib=total // 1024, free_mib=free // 1024), total == 0, 10*free < total


def stalls(data):
    rows = {}
    for kind in ('some', 'full'):
        values = field(data, kind.encode() + rb' avg10=(\d{1,3}\.\d\d) avg60=(\d{1,3}\.\d\d) avg300=\d{1,3}\.\d\d total=\d{1,20}')
        rows[kind + '_10s_pct'], rows[kind + '_60s_pct'] = map(float, values)
    need(max(rows.values()) <= 100)
    return rows


def oom_kills(data):
    return int(field(data, rb'oom_kill (\d{1,15})'))


def sample(read=read_file, read_space=read_shared):
    """Each reading stands alone. One that is missing or malformed becomes None, never zero."""
    def attempt(parse, source, *args):
        try:
            return parse(source(*args))
        except (OSError, ValueError, TypeError, AttributeError):
            return None
    # Compare raw counts. Rounding 4.99% to 5.0% can otherwise hide low RAM.
    space, low_bytes, low_files = attempt(shared, read_space) or (None, False, False)
    try:
        info = read('meminfo')
    except (ValueError, OSError):
        info = b''
    memory, low_ram = attempt(ram, lambda: info) or (None, False)
    swaps, no_swap, swap_full = attempt(swap, lambda: info) or (None, False, False)
    waits, kills = attempt(stalls, read, 'pressure'), attempt(oom_kills, read, 'vmstat')
    low, notes = [], []
    if low_bytes:
        low.append('shared-space-low')
    if low_files:
        low.append('shared-files-low')
    if low_ram:
        low.append('ram-low')
    if waits and (waits['some_10s_pct'] >= STALL_SOME or waits['full_10s_pct'] >= STALL_FULL):
        low.append('memory-stalls')
    if no_swap:
        notes.append('no-swap')
    elif swap_full:
        notes.append('swap-full')
    if kills:
        notes.append('oom-earlier')
    if space and memory and space['free_mib'] > memory['available_mib']:
        notes.append('space-is-not-ram')
    values = {'shared-memory': space, 'ram': memory, 'swap': swaps, 'stalls': waits, 'oom-kills': kills}
    return dict(schema=SCHEMA, shared_memory=space, ram=memory, swap=swaps, stalls=waits, oom_kills_since_start=kills,
                attention={k: ATTENTION[k] for k in low}, notes={k: NOTES[k] for k in notes},
                unknown={k: UNKNOWN[k] for k, v in values.items() if v is None}, caveat=CAVEAT)


def size(mib):
    return f'{mib / 1024:.1f} GiB' if mib >= 1024 else f'{mib} MiB'


def text(r):
    space, memory, swaps, waits, kills = (r[k] for k in ('shared_memory', 'ram', 'swap', 'stalls', 'oom_kills_since_start'))
    rows = [('Shared memory', space and f"{size(space['free_mib'])} free of {size(space['size_mib'])}, {space['used_pct']}% used"),
            ('Shared files', space and (f"{space['files_used_pct']}% of the limit used" if space['files_used_pct'] is not None
                                        else 'no limit reported')),
            ('RAM', memory and f"{size(memory['available_mib'])} available of {size(memory['total_mib'])}"),
            ('Swap', swaps and (f"{size(swaps['free_mib'])} free of {size(swaps['total_mib'])}" if swaps['total_mib'] else 'none')),
            ('Memory stalls', waits and f"{waits['some_10s_pct']}% some, {waits['full_10s_pct']}% full, over 10 seconds"),
            ('OOM kills', None if kills is None else f'{kills} since startup')]
    out = [f'{name:<15}{value or "unknown"}' for name, value in rows]
    for title, key in (('Low', 'attention'), ('Also', 'notes'), ('Unknown', 'unknown')):
        out += ['', title, *('- ' + line for line in r[key].values())] if r[key] else []
    if not r['attention']:
        out += ['', 'No low reading in this sample.' if not r['unknown'] else 'Nothing low among the available readings.']
    else:
        out += ['', ADVICE]
    return '\n'.join([*out, '', r['caveat']])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--json', action='store_true', help='print the sample as JSON')
    options = parser.parse_args(argv)
    r = sample()
    print(json.dumps(r, allow_nan=False) if options.json else text(r))
    return 1 if r['attention'] else 2 if r['unknown'] else 0


if __name__ == '__main__':
    sys.exit(main())
