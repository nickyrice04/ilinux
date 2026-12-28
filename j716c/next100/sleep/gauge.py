#!/usr/bin/env python3
"""Reads the battery every 5 s into a file. Changes nothing. record FILE | read FILE
"read" finds the sleep (boot time runs on, the monotonic clock does not) and works out its power: the charge that is gone,
less what the Mac used while awake (its own current reading). It reads charge_counter, which really counts. charge_now is an estimate that moves by
100 mAh with the load (gauge-long.txt of December 27, 2026 was made with that one and says nothing about sleep)."""
import os, sys, time
B = "/sys/class/power_supply/macsmc-battery/"


def record(path):
    with open(path, "a", buffering=1) as f:
        while True:
            v = [open(B + n).read().strip() for n in ("charge_counter", "current_now", "voltage_now")]
            f.write(f"{time.clock_gettime(time.CLOCK_BOOTTIME):.1f} {time.monotonic():.1f} {' '.join(v)}\n"); time.sleep(5)


def work(rows, least=300):
    """[(minutes since the wake, watt)], seconds asleep, and the same sum over the time before the sleep as a test of the counter."""
    k = max(range(1, len(rows)), key=lambda i: (rows[i][0] - rows[i - 1][0]) - (rows[i][1] - rows[i - 1][1]))
    asleep = (rows[k][0] - rows[k - 1][0]) - (rows[k][1] - rows[k - 1][1])
    if asleep < least: raise SystemExit("no long sleep in this file")
    awake, out, volt = 0.0, [], (rows[k - 1][4] + rows[k][4]) / 2e6
    for i in range(k, len(rows)):
        awake += (rows[i][1] - rows[i - 1][1]) * -(rows[i][3] + rows[i - 1][3]) / 2 / 3600   # uAh used awake
        out.append(((rows[i][1] - rows[k][1]) / 60, (rows[k - 1][2] - rows[i][2] - awake) / 1e6 * volt * 3600 / asleep))
    pre = rows[:k]; ran = sum((b[1] - a[1]) * -(a[3] + b[3]) / 2 / 3600 for a, b in zip(pre, pre[1:]))
    return out, asleep, (pre[0][2] - pre[-1][2], ran)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("record", "read"): print(__doc__); sys.exit(2)
    if sys.argv[1] == "record": record(sys.argv[2])
    out, asleep, (counter, ran) = work([[float(x) for x in l.split()] for l in open(sys.argv[2]) if len(l.split()) == 5])
    print(f"asleep {asleep:.0f} s. Awake before it: counter {counter / 1000:.0f} mAh, current reading {ran / 1000:.0f} mAh")
    for m in range(int(out[-1][0]) + 1):
        w = [x for t, x in out if m <= t < m + 1]
        if w: print(f"minute {m + 1:2} after the wake: {sum(w) / len(w):6.2f} W")
