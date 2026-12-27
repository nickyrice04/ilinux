#!/usr/bin/env python3
"""One step of the first deep sleep tests on kernel 79. DANGER: every step except "check" can hang the Mac.
Then the kernel's own timer resets it after 120 s, and the next start is build 58. Nothing is retried.
Steps, in this order, each once: devices, platform, timed, owner, lid. Any surprise ends sleep tests for this boot.
Everything it changes for a step (pm_test, the wake alarm, Wi-Fi and Bluetooth) lives in memory and is put back."""
import glob, json, os, re, signal, subprocess, sys, time

ORDER = ["devices", "platform", "timed", "owner", "lid"]
ALARM = {"devices": 60, "platform": 60, "timed": 30, "owner": 120, "lid": 900}   # seconds until the clock wakes it
KERNELS = {"7.3.0-1-79-ARCH", "7.3.0-1-79-clk1-ARCH"}
# Words that end the tests at once, whatever the rest says.
STOP = [r"refused", r"veto", r"suspend entry \(s2idle\)", r"falling back to s2idle", r"crash", r"Some devices failed", r"failed to (suspend|resume)",
        r"(late|noirq) suspend of devices failed", r"(?<!\(0 )timed out", r"Call trace", r"\bBUG\b", r"\bOops\b", r"SError", r"WARNING:", r"Triggering forced shutdown"]
NOTE = r"back from sleep|wake (record|events|status)|woken for|suspend (entry|exit)|dark wake|PM: (resume|suspend) of devices complete"


class Stop(Exception): pass


class Mac:
    """The real machine. Tests replace this class."""
    root = "/"
    def path(self, p): return os.path.join(self.root, p.lstrip("/"))
    def read(self, p, default=""):
        try:
            with open(self.path(p)) as f: return f.read().strip()
        except OSError: return default
    def write(self, p, text):
        with open(self.path(p), "w") as f: f.write(text)
    def glob(self, p): return sorted(glob.glob(self.path(p)))
    def run(self, *cmd):
        try: return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError): return ""
    def log(self): return self.run("journalctl", "-k", "-b", "0", "-q", "--no-pager", "-o", "json", "--output-fields=PRIORITY,MESSAGE").splitlines()
    def mark(self, text): self.write("/dev/kmsg", f"<6>eyelinux sleep test: {text}\n")
    def clocks(self): return time.clock_gettime(time.CLOCK_BOOTTIME), time.clock_gettime(time.CLOCK_MONOTONIC)
    def wait(self, s): time.sleep(s)


def messages(mac):
    out = []
    for line in mac.log():
        try: m = json.loads(line)
        except ValueError: continue
        if isinstance(m.get("MESSAGE"), str): out.append((int(m.get("PRIORITY", 6)), m["MESSAGE"]))
    return out


def rtc(mac):
    for p in mac.glob("/sys/class/rtc/rtc*"):
        q = "/" + os.path.relpath(p, mac.root)
        if "pmu-rtc" in mac.read(q + "/name") and mac.read(q + "/device/power/wakeup", "enabled") == "enabled": return q
    raise Stop("no clock that can wake this Mac")


def lid_closed(mac): return mac.run("busctl", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "LidClosed") == "b true"


def state(mac):
    b = "/sys/class/power_supply/macsmc-battery/"
    return {"inputs": sorted(set(re.findall(r'^N: Name="(.*)"', mac.read("/proc/bus/input/devices"), re.M))),
            "cpus": mac.read("/sys/devices/system/cpu/online"), "net": sorted(os.path.basename(p) for p in mac.glob("/sys/class/net/*")),
            "backlight": {os.path.basename(p): mac.read("/" + os.path.relpath(p, mac.root) + "/brightness") for p in mac.glob("/sys/class/backlight/*")},
            "clocks": {os.path.basename(p): mac.read("/" + os.path.relpath(p, mac.root) + "/scaling_max_freq") for p in mac.glob("/sys/devices/system/cpu/cpufreq/policy*")},
            "services": mac.run("systemctl", "is-active", "speakerguardd-v2.service", "ilinux-touchid-load.service", "ilinux-thermald.service").split(),
            "failed_units": sorted(l.split()[0] for l in mac.run("systemctl", "list-units", "--failed", "--plain", "--no-legend").splitlines() if l.strip()),
            "energy_uwh": int(mac.read(b + "energy_now", "0") or 0), "charge_uah": int(mac.read(b + "charge_now", "0") or 0), "percent": int(mac.read(b + "capacity", "0") or 0),
            "stats": {k: mac.read("/sys/power/suspend_stats/" + k) for k in ("success", "fail", "last_failed_dev", "last_failed_errno", "last_failed_step")}}


def before(mac, step, done):
    """Everything that has to be true. Returns the list of what is not."""
    bad = []
    def need(ok, text):
        if not ok: bad.append(text)
    release, cmdline = mac.read("/proc/sys/kernel/osrelease"), mac.read("/proc/cmdline").split()
    need(release in KERNELS, f"kernel {release} is not a kernel 79 prepared here")
    need("panic=10" in cmdline and "watchdog.open_timeout=900" in cmdline, "this is not a guarded one-time start")
    need(mac.run("systemctl", "show", "-p", "RuntimeWatchdogUSec", "--value") not in ("", "0", "infinity"), "ktrial keep has not run: the start would end by itself")
    need("[deep]" in mac.read("/sys/power/mem_sleep"), "deep sleep is not the default")
    need(mac.read("/sys/power/pm_test").startswith("[none]"), "a sleep test mode is already set")
    need(mac.glob("/sys/bus/platform/drivers/apple_sep/*.sep"), "the Touch ID driver is not running. Without it kernel 79 refuses every deep sleep")
    log = [m for _, m in messages(mac)]
    need(any("deep sleep is the default" in m for m in log), "the kernel did not announce deep sleep")
    need(any("WD2" in m for m in log), "the kernel did not announce its reset timer (WD2)")
    old = [m for m in log if re.search(r"^PM:.*(refused|vetoed)|sleep-controller: .*(refused|vetoed|crashed)", m)]
    need(not old, "a sleep was refused earlier in this boot: " + (old[0] if old else ""))
    need(mac.read("/sys/power/suspend_stats/fail", "0") == "0", "a sleep failed earlier in this boot")
    if step != "check":
        want = ORDER[:ORDER.index(step)]
        need([d["step"] for d in done] == want, f"the steps before this one were {[d['step'] for d in done]}, expected {want}")
        need(all(d["result"] == "PASS" for d in done), "an earlier step did not pass")
    need(not mac.glob("/sys/class/typec/port*-partner"), "something is plugged into a USB-C or MagSafe port")
    need(not [p for p in mac.glob("/sys/bus/usb/devices/*") if re.fullmatch(r"\d+-[\d.]+", os.path.basename(p))], "a USB device is connected")
    need(not mac.glob("/sys/class/mmc_host/*/mmc*:*"), "a memory card is inserted")
    need(not [p for p in mac.glob("/sys/class/drm/card*-*/status") if "eDP" not in p and open(p).read().strip() == "connected"], "an external screen is connected")
    need(int(mac.read("/sys/class/power_supply/macsmc-battery/capacity", "0") or 0) >= 40, "the battery is below 40%")
    need(not [p for p in mac.glob("/proc/asound/card*/pcm*/sub*/status") if "RUNNING" in open(p).read()], "sound is playing or recording")
    if step not in ("check", "lid"): need(not lid_closed(mac), "the lid is closed")
    return bad


def judge(step, a, b, new, slept, woke_early):
    """What the step showed. Anything here means: no more sleep in this boot."""
    bad = [f"kernel: {m}" for _, m in new if any(re.search(p, m) for p in STOP)]
    other = [f"unknown warning: {m}" for p, m in new if p <= 4 and f"kernel: {m}" not in bad]
    if sum("suspend entry (deep)" in m for _, m in new) != 1: bad.append("the kernel did not start exactly one deep sleep")
    if not any("suspend exit" in m for _, m in new): bad.append("the kernel did not report the end of the sleep")
    if a["stats"]["fail"] != b["stats"]["fail"]: bad.append(f"the kernel counts a failed sleep: {b['stats']}")
    gone = [n for n in a["inputs"] if n not in b["inputs"]]
    if gone: bad.append(f"no longer there after waking: {gone}")
    for k, text in (("cpus", "processor cores"), ("net", "Wi-Fi")):
        if a[k] != b[k]: bad.append(f"changed after waking, {text}: {a[k]} -> {b[k]}")
    if a["backlight"].keys() != b["backlight"].keys(): bad.append("the screen's brightness control is gone")
    elif a["backlight"] != b["backlight"] and step != "lid": other.append(f"screen brightness changed: {a['backlight']} -> {b['backlight']}")
    if a["clocks"].keys() != b["clocks"].keys(): bad.append("the clock groups of the processor changed")
    if a["services"] != b["services"]: bad.append(f"services: {a['services']} -> {b['services']}")
    extra = sorted(set(b["failed_units"]) - set(a["failed_units"]))
    if extra: bad.append(f"services failed: {extra}")
    if step in ("timed", "owner", "lid"):
        if not any("back from sleep" in m for _, m in new): bad.append("the Mac did not really sleep")
        elif woke_early: other.append(f"it woke after {slept:.1f} s, earlier than anyone asked")
    return bad, other


def save(folder, name, data):
    tmp = os.path.join(folder, name + ".new")
    with open(tmp, "w") as f: json.dump(data, f, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, os.path.join(folder, name))
    d = os.open(folder, os.O_RDONLY); os.fsync(d); os.close(d)


def radios(mac, on):
    """For this boot only: neither command is remembered over a restart."""
    for n in mac.glob("/sys/class/net/wl*"):
        n = os.path.basename(n)
        if on: mac.run("ip", "link", "set", n, "up"); mac.run("nmcli", "device", "set", n, "managed", "yes")
        else: mac.run("nmcli", "device", "set", n, "managed", "no"); mac.run("ip", "link", "set", n, "down")
    mac.run("bluetoothctl", "power", "on" if on else "off")


def step(mac, name, folder, done):
    bad = before(mac, name, done)
    if bad: raise Stop("; ".join(bad))
    clock, real, blue = rtc(mac), name in ("timed", "owner", "lid"), "Powered: yes" in mac.run("bluetoothctl", "show")
    if name == "lid":
        for _ in range(90):
            if lid_closed(mac): break
            mac.wait(1)
        else: raise Stop("the lid was not closed within 90 s")
        mac.wait(15)   # lock, panel off
        if not lid_closed(mac): raise Stop("the lid was opened again")
    record = {"step": name, "result": "STARTED, NOT FINISHED: the Mac did not come back from this step", "kernel": mac.read("/proc/sys/kernel/osrelease"),
              "boot": mac.read("/proc/sys/kernel/random/boot_id"), "time": time.strftime("%F %T"), "alarm_s": ALARM[name], "before": state(mac)}
    save(folder, f"{len(done) + 1}-{name}.json", record)
    os.sync()
    try:
        if real: radios(mac, False); mac.wait(3)
        else: mac.write("/sys/power/pm_test", name)
        mac.write(clock + "/wakealarm", "0"); mac.write(clock + "/wakealarm", f"+{ALARM[name]}")
        seen = len(messages(mac)); mac.mark(f"{name} starts"); a = state(mac); t = mac.clocks(); error = None
        try: mac.write("/sys/power/state", "mem")
        except OSError as e: error = str(e)
        u = mac.clocks()
    finally:
        if not real: mac.write("/sys/power/pm_test", "none")
        mac.write(clock + "/wakealarm", "0")
        if real: radios(mac, True); blue or mac.run("bluetoothctl", "power", "off")
    mac.wait(5)
    b, new = state(mac), messages(mac)[seen:]
    asleep = (u[0] - t[0]) - (u[1] - t[1])
    early = {"timed": asleep < ALARM["timed"] - 5, "owner": asleep < 3, "lid": lid_closed(mac) and asleep < ALARM["lid"] - 30}.get(name, False)
    bad, other = judge(name, a, b, new, asleep, early)
    if error: bad.insert(0, f"the kernel returned: {error}")
    used = a["energy_uwh"] - b["energy_uwh"]
    record.update(result="STOP" if bad else "LOOK" if other else "PASS", stop=bad, look=other, away_s=round(u[0] - t[0], 2), asleep_s=round(asleep, 2),
                  energy_mwh=used / 1000, watt=round(used / 1e6 * 3600 / asleep, 3) if asleep > 300 and used > 0 else None,
                  wake=[m for _, m in new if re.search(NOTE, m)][:40], before=a, after=b, log=[f"<{p}> {m}" for p, m in new][:2000])
    save(folder, f"{len(done) + 1}-{name}.json", record)
    return record


def history(folder, boot):
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "[0-9]-*.json"))):
        with open(p) as f: d = json.load(f)
        if d["boot"] == boot: out.append(d)
    return out


def main(argv, mac=None, base=None):
    mac = mac or Mac()
    if len(argv) < 2 or argv[1] not in ["check", "accept", "show"] + ORDER: print(__doc__); return 2
    base = base or os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    boot = mac.read("/proc/sys/kernel/random/boot_id"); folder = os.path.join(base, boot[:8]); done = history(folder, boot)
    if argv[1] == "show":
        for d in done: print(d["step"], d["result"], d.get("asleep_s"), "s asleep", d.get("watt"), "W", *d.get("stop", []), *d.get("look", []), sep="  ")
        return 0
    if argv[1] == "check":
        bad = before(mac, "check", done); print("ready for: " + (ORDER[len(done)] if len(done) < 5 else "nothing more") if not bad else "NOT READY\n  " + "\n  ".join(bad)); return 1 if bad else 0
    if argv[1] == "accept":   # someone read the unknown warnings of the last step and found them harmless
        if not done or done[-1]["result"] != "LOOK" or argv[2:] != [done[-1]["step"]]: print("nothing to accept"); return 1
        done[-1].update(result="PASS", accepted=done[-1]["look"]); save(folder, f"{len(done)}-{done[-1]['step']}.json", done[-1]); print("accepted"); return 0
    os.makedirs(folder, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(Stop("time limit")))
    try: r = step(mac, argv[1], folder, done)
    except Stop as e: print(f"NOT RUN: {e}"); return 1
    print(json.dumps({k: r[k] for k in ("step", "result", "stop", "look", "away_s", "asleep_s", "energy_mwh", "watt", "wake")}, indent=1))
    return 0 if r["result"] == "PASS" else 1


if __name__ == "__main__": sys.exit(main(sys.argv))
