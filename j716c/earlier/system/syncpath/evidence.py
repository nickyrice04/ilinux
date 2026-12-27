"""Print the saved small-write results this report compares. Reads old results only."""
import json
from pathlib import Path

HOME = Path.home()
PARITY = HOME/'Projects/eyelinux/parity/runs'
MAC = HOME/'eyelinux/benchmarks/results'


def jobs(path):
    for line in path.read_text().splitlines():
        row = json.loads(line)
        value = row.get('job', {}).get('value')
        yield json.loads(value) if value else row


def linux(rows, threads=1):
    rows = [r for r in rows if r.get('test') in ('syncwrite', 'fullsyncwrite') and r['threads'] == threads]
    return [r['lat_us_p50'] for r in rows], [r['lat_us_p99'] for r in rows], [r['IOPS'] for r in rows]


def storage():
    match = HOME/'eyelinux/build/match/raw/e1-storage'
    return {
        '51': linux(jobs(HOME/'ilinux-ssd-bench-20261204-010318/runs.jsonl')),
        '51, 4 threads': linux(jobs(HOME/'ilinux-ssd-bench-20261204-010318/runs.jsonl'), 4),
        '58': linux([json.loads((match/f'fullsyncwrite-1-4-{n}.out').read_text()) for n in (1, 2, 3)]),
        'kernel not recorded': linux(jobs(PARITY/'drive-storage-ppvyt44e/events.jsonl')),
    }


if __name__ == '__main__':
    for name, (p50, p99, iops) in storage().items():
        print(f'Linux {name}: p50 {p50} us, p99 {p99} us, IOPS {iops}')
    metrics = json.loads((MAC/'macos-2026-12-12-match/storage.json').read_text())['metrics']
    for key in metrics:
        if 'syncwrite' in key and 'lat' in key:
            print('macOS', key, {k: metrics[key][k] for k in ('low', 'median', 'high')})
    first = json.loads((MAC/'macos-2026-12-11-eyelinux/storage.json').read_text())
    for key, value in first.items():
        if 'syncwrite' in key:
            print('macOS, one earlier pass,', key, value)
