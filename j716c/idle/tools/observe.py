#!/usr/bin/env python3
"""Read-only idle attribution: who woke, who used CPU, which interrupts fired.

Two snapshots of /proc, N seconds apart, plus the SMC power reading once a
second in between. Unprivileged. Prints process names (comm) and unit names,
never command lines or window titles.
"""
import argparse, collections, glob, json, os, re, sys, time

TICK = os.sysconf("SC_CLK_TCK")


def rd(p):
    try:
        with open(p, "rb") as f:
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def interrupts():
    out = {}
    for line in rd("/proc/interrupts").splitlines()[1:]:
        k, _, rest = line.partition(":")
        nums, name = [], []
        for w in rest.split():
            if not name and w.isdigit():
                nums.append(int(w))
            else:
                name.append(w)
        out[k.strip()] = (sum(nums), " ".join(name)[-60:])
    return out


def softirqs():
    out = {}
    for line in rd("/proc/softirqs").splitlines()[1:]:
        k, _, rest = line.partition(":")
        out[k.strip()] = sum(map(int, rest.split()))
    return out


def threads():
    out = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        unit = rd(f"/proc/{p}/cgroup").strip().rsplit("/", 1)[-1]
        pcomm = rd(f"/proc/{p}/comm").strip()
        try:
            tids = os.listdir(f"/proc/{p}/task")
        except OSError:
            continue
        for t in tids:
            st = rd(f"/proc/{p}/task/{t}/stat")
            sc = rd(f"/proc/{p}/task/{t}/schedstat").split()
            sta = rd(f"/proc/{p}/task/{t}/status")
            if not st or not sta:
                continue
            f = st.rsplit(")", 1)[1].split()
            v = re.search(r"^voluntary_ctxt_switches:\s+(\d+)", sta, re.M)
            n = re.search(r"^nonvoluntary_ctxt_switches:\s+(\d+)", sta, re.M)
            out[(int(p), int(t), f[19])] = dict(
                comm=st[st.index("(") + 1:st.rindex(")")], pcomm=pcomm, unit=unit,
                kthread=f[1] == "2" or p == "2",
                cpu=int(sc[0]) / 1e9 if len(sc) == 3 and int(sc[0]) else (int(f[11]) + int(f[12])) / TICK,
                v=int(v[1]) if v else 0, n=int(n[1]) if n else 0)
    return out


def gpu_clients():
    """Own processes only: DRM fdinfo engine time, each client once."""
    out = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            fds = os.listdir(f"/proc/{p}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                if not os.readlink(f"/proc/{p}/fd/{fd}").startswith("/dev/dri/"):
                    continue
            except OSError:
                continue
            t = rd(f"/proc/{p}/fdinfo/{fd}")
            m = re.search(r"^drm-client-id:\s*(\d+)", t, re.M)
            if not m:
                continue
            ns = sum(int(x) for x in re.findall(r"^drm-engine-(?!capacity)[\w-]+:\s*(\d+) ns", t, re.M))
            c = out.get(m[1])
            if c is None or int(p) < c[0]:
                out[m[1]] = (int(p), rd(f"/proc/{p}/comm").strip(), ns)
    return out


def cpuidle():
    u = 0
    for f in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpuidle/state*/usage"):
        u += int(rd(f) or 0)
    return u


def power_file(label="Total System Power"):
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if rd(h + "/name").strip() == "macsmc_hwmon":
            for l in glob.glob(h + "/power*_label"):
                if rd(l).strip() == label:
                    return l.replace("_label", "_input")
    sys.exit("no SMC power sensor")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--seconds", type=int, default=180)
    a.add_argument("--json")
    a.add_argument("--top", type=int, default=40)
    a = a.parse_args()
    pf = power_file()
    s0 = (time.monotonic(), interrupts(), softirqs(), threads(), gpu_clients(), cpuidle())
    watts, end = [], s0[0] + a.seconds
    while time.monotonic() < end:
        time.sleep(1)
        watts.append(int(rd(pf) or 0) / 1e6)
    s1 = (time.monotonic(), interrupts(), softirqs(), threads(), gpu_clients(), cpuidle())
    dt = s1[0] - s0[0]
    watts.sort()
    res = {"seconds": round(dt, 2), "watts_mean": round(sum(watts) / len(watts), 3),
           "watts_median": watts[len(watts) // 2], "watts_p10": watts[len(watts) // 10],
           "watts_p90": watts[len(watts) * 9 // 10],
           "idle_entries_per_s": round((s1[5] - s0[5]) / dt, 1)}
    irq = [((v[0] - s0[1].get(k, (0,))[0]) / dt, k, v[1]) for k, v in s1[1].items()]
    res["interrupts_per_s"] = [[round(r, 2), k, n] for r, k, n in sorted(irq, reverse=True) if r >= 0.05]
    res["softirqs_per_s"] = {k: round((v - s0[2].get(k, 0)) / dt, 1) for k, v in s1[2].items() if v != s0[2].get(k, 0)}
    th, pr, un = [], collections.defaultdict(lambda: [0, 0, 0]), collections.defaultdict(lambda: [0, 0, 0])
    me = os.getpid()
    for k, v in s1[3].items():
        o = s0[3].get(k, dict(cpu=0, v=0, n=0))
        c, w, n = v["cpu"] - o["cpu"], v["v"] - o["v"], v["n"] - o["n"]
        if k[0] == me or c <= 0 and w <= 0:
            continue
        kind = "kernel" if v["kthread"] else v["unit"]
        th.append((w / dt, c / dt * 1000, n / dt, k[0], v["pcomm"], v["comm"], kind))
        for d, key in ((pr, (k[0], v["pcomm"], kind)), (un, kind)):
            d[key][0] += w / dt
            d[key][1] += c / dt * 1000
            d[key][2] += n / dt
    r3 = lambda x: [round(x[0], 2), round(x[1], 3), round(x[2], 2)]
    res["columns"] = "voluntary switches/s, CPU ms/s, involuntary/s"
    res["units"] = [r3(v) + [k] for k, v in sorted(un.items(), key=lambda x: -x[1][1])][:a.top]
    res["processes"] = [r3(v) + list(k) for k, v in sorted(pr.items(), key=lambda x: -x[1][1])][:a.top]
    res["threads_by_wakes"] = [r3(t) + list(t[3:]) for t in sorted(th, reverse=True)][:a.top]
    res["gpu_ms_per_s"] = sorted(([round((v[2] - s0[4].get(k, (0, 0, 0))[2]) / 1e6 / dt, 3), v[0], v[1]]
                                  for k, v in s1[4].items() if v[2] > s0[4].get(k, (0, 0, 0))[2]), reverse=True)
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    for k, v in res.items():
        if isinstance(v, list):
            print(f"\n== {k}")
            for row in v[:a.top]:
                print("  " + "  ".join(f"{x}" for x in row))
        else:
            print(f"{k}: {v}")


main()
