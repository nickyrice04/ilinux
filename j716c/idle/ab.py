#!/usr/bin/env python3
"""A/B one idle change at a time against total system power, under the lab lock.

    python3 -IB ab.py list
    python3 -IB ab.py null                      # changes nothing: measures the noise
    python3 -IB ab.py run kbdlight              # ABBA BAAB..., restores at the end
    python3 -IB ab.py run custom --on CMD --off CMD --read CMD
    python3 -IB ab.py report runs/FILE.json

Protocol. Arms of 25 s, the first 5 s of each dropped. Arms go in groups of four
(ABBA, then BAAB), so steady drift cancels inside each group. Two groups per lock
hold (about 3.5 min), several holds. One number per group: mean(B) - mean(A).
The answer is the mean of those numbers with a 95% t interval.

The SMC refreshes its power value once a second. It is polled at 4 Hz and only
new values count. Seconds with input, a CPU burst or a burst of drawing are
dropped by a rule that never sees the arm or the watts.

Restoring. A helper process holds the undo command and runs it if this program
dies for any reason, including SIGKILL.
"""
import argparse, fcntl, glob, json, math, os, re, shlex, signal, statistics as st, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
LOCK = os.environ.get("AB_TEST_LOCK") or os.path.join(os.path.dirname(HERE), "lab.lock")
KBD = "/sys/class/leds/kbd_backlight/brightness"
PANEL = "/sys/class/backlight/apple-panel-bl/brightness"
GOV = "/sys/devices/system/cpu/cpuidle/current_governor"
AGENTS = {"orca-ide", "orca-sidecar", "orca-agents", "claude", "codex", "ChatGPT", "node", "chromium"}
T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 11: 2.20,
       12: 2.18, 13: 2.16, 14: 2.14, 15: 2.13, 19: 2.09, 23: 2.07, 31: 2.04}


def rd(p):
    with open(p) as f:
        return f.read().strip()


def sh(cmd):
    r = subprocess.run(cmd if isinstance(cmd, list) else shlex.split(cmd), capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise RuntimeError(f"{cmd}: {r.stderr.strip() or r.returncode}")
    return r.stdout.strip()


# ---------------------------------------------------------------- the changes
def level(path, dev, new):
    old = rd(path)
    if int(old) < 20:
        raise RuntimeError(f"{dev} is at {old}, too low to compare (stop eyelinux-kbdlight first if it is installed)")
    return dict(before=old, on=["brightnessctl", "-q", "-d", dev, "set", str(new(int(old)))],
                off=["brightnessctl", "-q", "-d", dev, "set", old], read=lambda: rd(path), want=str(new(int(old))))


def governor(name):
    old = rd(GOV)
    if old != "menu":
        raise RuntimeError(f"expected the menu governor, found {old}")
    w = lambda g: ["sudo", "-n", "sh", "-c", f"echo {g} > {GOV}"]
    return dict(before=old, on=w(name), off=w(old), read=lambda: rd(GOV), want=name)


def wifi():
    dev = re.search(r"Interface (\S+)", sh("iw dev"))[1]
    get = lambda: sh(["iw", "dev", dev, "get", "power_save"]).split(":")[1].strip()
    old = get()
    if old != "off":
        raise RuntimeError(f"expected Wi-Fi power save off, found {old}")
    w = lambda s: ["sudo", "-n", "iw", "dev", dev, "set", "power_save", s]
    return dict(before=old, on=w("on"), off=w("off"), read=get, want="on")


def freeze(unit):
    get = lambda: sh(["systemctl", "--user", "show", "-P", "FreezerState", unit])
    if get() != "running":
        raise RuntimeError(f"{unit} is not running normally")
    return dict(before="running", on=["systemctl", "--user", "freeze", unit],
                off=["systemctl", "--user", "thaw", unit], read=get, want="frozen")


CHANGES = {
    "null": (lambda: dict(before="-", on=["true"], off=["true"], read=lambda: "-", want="-"),
             "Nothing. Shows what noise alone looks like."),
    "panel8": (lambda: level(PANEL, "apple-panel-bl", lambda v: v - 8),
               "Check of the method: panel 8 of 600 levels lower, about 0.1 W by the saved slope. Barely visible."),
    "kbdlight": (lambda: level(KBD, "kbd_backlight", lambda v: 0), "Keyboard light off instead of its current level."),
    "ladder": (lambda: governor("ladder"), "cpuidle governor that never keeps the 1000 Hz tick. Root."),
    "teo": (lambda: governor("teo"), "cpuidle governor that keeps the tick less often. Root."),
    "superwhisper": (lambda: freeze("superwhisper.service"),
                     "Upper bound only: dictation frozen for 25 s at a time."),
    "wifips": (wifi, "Wi-Fi power save on. Root. Owner present, on battery."),
}


def guard(off):
    """Child that runs `off` if the parent disappears without saying 'done'."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.setsid()
        os.close(w)
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN)
        got = b""
        while True:
            b = os.read(r, 16)
            if not b:
                break
            got += b
        if b"done" not in got:
            subprocess.run(off, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os._exit(0)
    os.close(r)
    return pid, w


# ---------------------------------------------------------------- sampling
def power_path():
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if rd(h + "/name") == "macsmc_hwmon":
            for l in glob.glob(h + "/power*_label"):
                if rd(l) == "Total System Power":
                    return l.replace("_label", "_input")
    raise SystemExit("no Total System Power sensor")


class Meter:
    def __init__(self):
        self.p = power_path()
        self.tick = os.sysconf("SC_CLK_TCK")
        self.prev = None

    def counters(self):
        c = dict(hid=0, dcp=0, timer=0, nvme=0, wifi=0, ipi=0)
        for l in open("/proc/interrupts"):
            w = l.split()
            n = 0
            key = ("hid" if "dockchannel" in l else "dcp" if "48ae08000.mailbox-recv" in l else
                   "timer" if "arch_timer" in l else "nvme" if "nvme-apple" in l else
                   "wifi" if "centauri" in l else "ipi" if w and w[0] == "IPI1:" else None)
            if key:
                for x in w[1:]:
                    if not x.isdigit():
                        break
                    n += int(x)
                c[key] += n
        f = rd("/proc/stat").splitlines()[0].split()[1:9]
        c["busy"] = (sum(map(int, f)) - int(f[3]) - int(f[4])) * 1000 // self.tick
        a = 0
        for p in os.listdir("/proc"):
            if p.isdigit():
                try:
                    s = rd(f"/proc/{p}/stat")
                    if s[s.index("(") + 1:s.rindex(")")] in AGENTS:
                        v = s.rsplit(")", 1)[1].split()
                        a += int(v[11]) + int(v[12])
                except OSError:
                    pass
        c["agent"] = a * 1000 // self.tick
        return c

    def second(self, until):
        """Next fresh SMC value, with counter rates since the last one."""
        last = rd(self.p)
        while True:
            time.sleep(.25)
            now = rd(self.p)
            if now != last:
                break
            if time.monotonic() > until:
                return None
        t, c = time.monotonic(), self.counters()
        row = dict(t=t, W=int(now) / 1e6)
        if self.prev:
            d = t - self.prev[0]
            row.update({k: round((c[k] - self.prev[1][k]) / d, 1) for k in c})
        self.prev = (t, c)
        return row if "busy" in row else None


def conditions():
    ac = any(rd(p) == "1" for p in glob.glob("/sys/class/power_supply/*/online"))
    b = [p for p in glob.glob("/sys/class/power_supply/*") if rd(p + "/type") == "Battery"]
    dpms = [rd(p) for p in glob.glob("/sys/class/drm/card*-eDP-1/dpms")]
    return dict(ac=ac, screen=dpms[0] if dpms else "?", battery=rd(b[0] + "/status") if b else "", panel=rd(PANEL), kbd=rd(KBD), governor=rd(GOV),
                profile=sh("powerprofilesctl get"))


# ---------------------------------------------------------------- statistics
def med_mad(v):
    m = st.median(v)
    return m, 1.4826 * st.median(abs(x - m) for x in v)


def keep_rule(rows):
    """Arm-blind and watt-blind: limits from the pooled counters of one hold."""
    lim = {}
    for k in ("agent", "busy", "dcp"):
        m, s = med_mad([r[k] for r in rows])
        lim[k] = m + 4 * max(s, {"agent": 15, "busy": 20, "dcp": 8}[k])
    return lambda r: r["hid"] <= 2 and all(r[k] <= lim[k] for k in lim)


def analyse(holds):
    """holds: list of lists of arms, each {code, rows}. Returns the result dict."""
    groups, kept, total, second = [], 0, 0, {"A": [], "B": []}
    for arms in holds:
        pool = [r for a in arms for r in a["rows"]]
        if len(pool) < 40:
            continue
        ok = keep_rule(pool)
        total += len(pool)
        for i in range(0, len(arms) - 3, 4):
            m = {"A": [], "B": []}
            for a in arms[i:i + 4]:
                g = [r for r in a["rows"] if ok(r)]
                kept += len(g)
                if len(g) >= 8:
                    m[a["code"]].append(st.mean(r["W"] for r in g))
                    second[a["code"]] += g
            if len(m["A"]) == 2 and len(m["B"]) == 2:
                groups.append(st.mean(m["B"]) - st.mean(m["A"]))
    out = dict(groups=[round(g, 4) for g in groups], kept_pct=round(100 * kept / max(total, 1), 1))
    n = len(groups)
    if n < 4:
        return dict(out, verdict=f"not enough quiet groups ({n}); quiet the desktop and repeat")
    mean, half = st.mean(groups), T95.get(n - 1, 2.0) * st.stdev(groups) / math.sqrt(n)
    out.update(change_W=round(mean, 3), ci95=[round(mean - half, 3), round(mean + half, 3)], half_width_W=round(half, 3),
               power_A_W=round(st.mean(r["W"] for r in second["A"]), 3),
               counters={k: [round(st.mean(r[k] for r in second[c]), 1) for c in "AB"] for k in
                         ("timer", "ipi", "busy", "agent", "dcp", "wifi", "nvme")})
    if half > .1:
        v = f"too noisy: this run cannot see 0.1 W (resolution ±{half:.2f} W)"
    elif mean + half < 0:
        v = f"B draws less: {-mean:.3f} W ({-mean-half:.3f} to {-mean+half:.3f})"
    elif mean - half > 0:
        v = f"B draws more: {mean:.3f} W"
    else:
        v = f"no difference larger than {max(abs(mean - half), abs(mean + half)):.2f} W"
    return dict(out, verdict=v)


# ---------------------------------------------------------------- running
def quiet(meter, secs=12):
    rows, end = [], time.monotonic() + secs
    while time.monotonic() < end:
        r = meter.second(end)
        if r:
            rows.append(r)
    if len(rows) < 6:
        return False, "no fresh power readings"
    w = sorted(r["W"] for r in rows)
    iqr, agent = w[len(w) * 3 // 4] - w[len(w) // 4], st.median(r["agent"] for r in rows)
    hid = max(r["hid"] for r in rows)
    # A steady runaway process has little spread, so total CPU needs its own limit.
    busy = st.median(r["busy"] for r in rows)
    good = iqr < .5 and agent < 60 and busy < 150 and hid <= 2
    return good, (f"power {st.median(w):.2f} W, spread {iqr:.2f} W, all CPU {busy:.0f} ms/s, "
                  f"agent apps {agent:.0f} ms/s, input events {hid:.0f}/s")


def run(a):
    if a.change == "custom":
        if not (a.on and a.off and a.read):
            raise SystemExit("custom needs --on, --off and --read")
        before = sh(["sh", "-c", a.read])
        ch = dict(before=before, on=["sh", "-c", a.on], off=["sh", "-c", a.off],
                  read=lambda: sh(["sh", "-c", a.read]), want=None)
    else:
        if a.change == "wifips" and not a.owner_present:
            raise SystemExit("wifips is for the owner to test: add --owner-present, on battery")
        ch = CHANGES[a.change][0]()
    if not os.path.exists(os.path.expanduser("~/.local/state/omarchy/indicators/stay-awake")):
        raise SystemExit("Turn on Stay Awake first (omarchy toggle idle), or the screen dims, locks and blanks during the run")
    start, meter, holds, reason = conditions(), Meter(), [], None
    varies = {"panel8": "panel", "kbdlight": "kbd", "ladder": "governor", "teo": "governor"}.get(a.change)
    same = lambda c: {k: v for k, v in c.items() if k not in ("battery", varies)}
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    path = os.path.join(HERE, "runs", time.strftime(f"{a.change}-%m%d-%H%M%S.json"))
    pid, pipe = guard(ch["off"])
    stop, waiting = [], []

    def on_signal(n, _):
        stop.append(n)
        if waiting:
            raise InterruptedError

    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, on_signal)
    state = "A"
    try:
        for attempt in range(a.holds * (5 if a.wait_quiet else 1)):
            h = len(holds)
            if stop or reason or h == a.holds:
                break
            with open(LOCK) as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    print("waiting for the lab lock", flush=True)
                    waiting.append(1)       # a signal now raises, so the wait can end
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX)
                    except InterruptedError:
                        break
                    finally:
                        waiting.clear()
                if stop:
                    break
                began = time.monotonic()
                good, why = quiet(meter)
                while not good and a.wait_quiet and not stop and time.monotonic() - began < 20:
                    good, why = quiet(meter)
                print(f"hold {h+1}/{a.holds}: {why}{'' if good else '  NOT QUIET'}", flush=True)
                if not good and not a.anyway:
                    if a.wait_quiet:
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        time.sleep(30)
                        continue
                    reason = "the desktop is not quiet (see --wait-quiet)"
                    break
                order = ("ABBABAAB", "BAABABBA")[h % 2]
                arms = []
                for code in order:
                    if stop:
                        break
                    if code != state:
                        sh(ch["on"] if code == "B" else ch["off"])
                        state = code
                    t0, rows = time.monotonic(), []
                    end = t0 + a.settle + a.seconds
                    while time.monotonic() < end and not stop:
                        r = meter.second(end)
                        if r and r["t"] - t0 >= a.settle:
                            rows.append(r)
                    now = ch["read"]()
                    if ch["want"] is not None and now != (ch["want"] if code == "B" else ch["before"]):
                        reason = f"someone changed the setting (now {now}); left as found"
                        break
                    if same(conditions()) != same(start):
                        reason = f"conditions changed: {start} -> {conditions()}"
                        break
                    arms.append(dict(code=code, rows=rows))
                if state == "B" and not (reason or "").startswith("someone"):
                    sh(ch["off"])
                    state = "A"
                if len(arms) == 8:
                    holds.append(arms)
                if time.monotonic() - began > 238:
                    print("warning: this hold passed four minutes", flush=True)
            if len(holds) < a.holds and not stop and not reason:
                time.sleep(a.gap)
    finally:
        if state == "B" and not (reason or "").startswith("someone"):
            sh(ch["off"])
        os.write(pipe, b"done")
        os.close(pipe)
        os.waitpid(pid, 0)
    res = dict(change=a.change, conditions=start, seconds=a.seconds, settle=a.settle, stopped=reason or ("signal" if stop else None),
               restored=ch["read"]() == ch["before"], result=analyse(holds), holds=holds)
    json.dump(res, open(path, "w"))
    show(res)
    print("saved", path)
    return 0 if res["restored"] else 1


def show(res):
    r = res["result"]
    print(f"\n{res['change']}: {r['verdict']}")
    for k in ("change_W", "ci95", "power_A_W", "kept_pct", "groups"):
        if k in r:
            print(f"  {k}: {r[k]}")
    for k, v in r.get("counters", {}).items():
        print(f"  {k}/s: A {v[0]}  B {v[1]}")
    print(f"  restored: {res['restored']}   stopped early: {res['stopped']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("list")
    for name in ("run", "null"):
        q = s.add_parser(name)
        if name == "run":
            q.add_argument("change", choices=[*CHANGES, "custom"])
        q.add_argument("--holds", type=int, default=4)
        q.add_argument("--seconds", type=int, default=20)
        q.add_argument("--settle", type=int, default=5)
        q.add_argument("--gap", type=int, default=10)
        q.add_argument("--wait-quiet", action="store_true", help="wait for quiet spells, up to five tries per hold, instead of stopping")
        q.add_argument("--anyway", action="store_true", help="measure even if the desktop is busy")
        q.add_argument("--owner-present", action="store_true")
        for o in ("--on", "--off", "--read"):
            q.add_argument(o)
    q = s.add_parser("report")
    q.add_argument("file")
    a = p.parse_args()
    if a.cmd == "list":
        for k, v in CHANGES.items():
            print(f"{k:13} {v[1]}")
        return 0
    if a.cmd == "report":
        d = json.load(open(a.file))
        d["result"] = analyse(d["holds"])
        show(d)
        return 0
    if a.cmd == "null":
        a.change = "null"
    if not (2 <= a.holds <= 20 and 10 <= a.seconds <= 22 and 3 <= a.settle <= 6):
        raise SystemExit("2-20 holds, 10-22 s arms, 3-6 s settle (keeps each hold under four minutes)")
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
