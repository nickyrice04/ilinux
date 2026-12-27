#!/usr/bin/python3 -IB
"""Read-only scan of runtime PM state for every device under /sys/devices.

Reads only power/runtime_* and power/control attributes, driver links and
of_node/compatible. Never opens a device node, never writes. Prints one
JSON line per device that is runtime-active with control=auto (or all
with --all), sorted by active share.
"""
import json, os, sys
from pathlib import Path

def rd(p):
    try:
        return p.read_text().strip()
    except OSError:
        return None

def main():
    show_all = '--all' in sys.argv
    seen, rows = set(), []
    for root, dirs, files in os.walk('/sys/devices', followlinks=False):
        p = Path(root)
        if p.name != 'power' or 'runtime_status' not in files:
            continue
        dev = p.parent
        real = os.path.realpath(dev)
        if real in seen:
            continue
        seen.add(real)
        st = rd(p / 'runtime_status')
        ctl = rd(p / 'control')
        if not show_all and not (st == 'active' and ctl == 'auto'):
            continue
        act = rd(p / 'runtime_active_time')
        sus = rd(p / 'runtime_suspended_time')
        drv = dev / 'driver'
        comp = None
        try:
            comp = (dev / 'of_node' / 'compatible').read_bytes().split(b'\0')[0].decode()
        except OSError:
            pass
        a, s = int(act or 0), int(sus or 0)
        rows.append(dict(dev=str(dev)[len('/sys/devices/'):], status=st, control=ctl,
                         active_ms=a, suspended_ms=s,
                         active_share=round(a / (a + s), 4) if a + s else None,
                         driver=os.path.basename(os.readlink(drv)) if drv.is_symlink() else None,
                         compatible=comp))
    rows.sort(key=lambda r: (-(r['active_share'] or 0), r['dev']))
    for r in rows:
        print(json.dumps(r, sort_keys=True))

if __name__ == '__main__':
    main()
