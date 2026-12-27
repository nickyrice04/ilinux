#!/usr/bin/python3 -IB
"""Append one read-only sample of /proc/interrupts for chosen IRQ names.

Reads /proc/interrupts and /proc/uptime only; wakes nothing.
Output: one JSON line {t_boot, sampled, counts{name: total}}.
"""
import datetime, json, re, sys

PAT = re.compile(r'(2b2e|302e|306e|392e|48ae)08000\.mailbox-(recv|send)$')

def sample():
    counts = {}
    with open('/proc/interrupts') as f:
        ncpu = len(f.readline().split())
        for line in f:
            parts = line.split()
            if len(parts) < 2 or not parts[0].endswith(':'):
                continue
            name = parts[-1]
            if PAT.search(name):
                counts[name] = sum(int(x) for x in parts[1:1 + ncpu] if x.isdigit())
    with open('/proc/uptime') as f:
        up = float(f.read().split()[0])
    return dict(t_boot=up, sampled=datetime.datetime.now(datetime.timezone.utc)
                .isoformat(timespec='seconds'), counts=counts)

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else None
    line = json.dumps(sample(), sort_keys=True)
    if out:
        with open(out, 'a') as f:
            f.write(line + '\n')
    print(line)
