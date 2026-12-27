#!/usr/bin/env python3
"""Read-only: per-CPU timer and IPI rates, DVFS transitions, disk writes by own process."""
import glob, os, re, sys, time
S = int(sys.argv[1]) if len(sys.argv) > 1 else 30
rd = lambda p: open(p).read()
def irq():
    o = {}
    for l in rd("/proc/interrupts").splitlines()[1:]:
        w = l.split()
        if w[0] in ("37:", "IPI0:", "IPI1:", "IPI5:") or "nvme" in l or "48ae08000" in l:
            o[w[0]] = [int(x) for x in w[1:19]]
    return o
def idle():
    return [sum(int(rd(f)) for f in glob.glob(f"/sys/devices/system/cpu/cpu{c}/cpuidle/state*/usage")) for c in range(18)]
def trans():
    return {p[-2:].strip("y"): int(rd(p + "/stats/total_trans")) for p in sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*")) if os.path.exists(p + "/stats/total_trans")}
def tis():
    return {p: dict(map(lambda l: (int(l.split()[0]), int(l.split()[1])), rd(p + "/stats/time_in_state").splitlines())) for p in sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*")) if os.path.exists(p + "/stats/time_in_state")}
def io():
    o = {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                m = dict(l.split(": ") for l in rd(f"/proc/{p}/io").splitlines())
                o[p] = (rd(f"/proc/{p}/comm").strip(), int(m["write_bytes"]), int(m["syscw"]), int(m["syscr"]), int(m["read_bytes"]))
            except (OSError, KeyError, ValueError):
                pass
    return o
def disk():
    for l in rd("/proc/diskstats").splitlines():
        w = l.split()
        if w[2] == "nvme0n1":
            return [int(x) for x in w[3:20]]
def stat():
    return [list(map(int, l.split()[1:9])) for l in rd("/proc/stat").splitlines() if re.match(r"cpu\d", l)]
a = (irq(), idle(), trans(), io(), disk(), stat(), tis()); t = time.monotonic(); time.sleep(S)
b = (irq(), idle(), trans(), io(), disk(), stat(), tis()); d = time.monotonic() - t
print("cpu      " + " ".join(f"{c:6d}" for c in range(18)))
for k in a[0]:
    print(f"{k:8s} " + " ".join(f"{(y-x)/d:6.1f}" for x, y in zip(a[0][k], b[0][k])))
print("idle-ent " + " ".join(f"{(y-x)/d:6.1f}" for x, y in zip(a[1], b[1])))
print("busy ‰   " + " ".join(f"{1000*(1-((y[3]+y[4]-x[3]-x[4])/max(1,sum(y)-sum(x)))):6.1f}" for x, y in zip(a[5], b[5])))
print("freq transitions/s", {k: round((b[2][k] - a[2][k]) / d, 1) for k in a[2]})
for p in a[6]:
    tot = sum(b[6][p][f] - a[6][p][f] for f in b[6][p]) or 1
    print(" ", p[-8:], {f // 1000: f"{100*(b[6][p][f]-a[6][p][f])/tot:.0f}%" for f in b[6][p] if (b[6][p][f] - a[6][p][f]) / tot > .01})
x, y = a[4], b[4]
print(f"disk: reads/s {(y[0]-x[0])/d:.1f}  writes/s {(y[4]-x[4])/d:.1f}  write KiB/s {(y[6]-x[6])/2/d:.1f}  flushes/s {(y[15]-x[15])/d if len(y)>15 else -1:.2f}  busy ms/s {(y[9]-x[9])/d:.1f}")
r = sorted(((b[3][p][1] - v[1], p, v[0], b[3][p][2] - v[2], b[3][p][3] - v[3], b[3][p][4]-v[4]) for p, v in a[3].items() if p in b[3]), reverse=True)
print("own processes: write KiB/s, pid, name, write calls/s, read calls/s, read KiB/s")
for w in [z for z in r if z[0] > 0 or z[3] + z[4] > 5 * d][:20]:
    print(f"  {w[0]/1024/d:8.1f} {w[1]:>8} {w[2]:16} {w[3]/d:8.1f} {w[4]/d:8.1f} {w[5]/1024/d:8.1f}")
