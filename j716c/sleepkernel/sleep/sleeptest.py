#!/usr/bin/env python3
"""One step of the deep sleep tests on our own kernel eye1. DANGER: every step except "check" can hang the Mac.
Then the kernel's own timer resets it after 120 s, and the next start is build 58. Nothing is retried.
Steps, in this order, each once: devices, platform, timed, then either everyday (the way a closed lid does it) and charger (the same with the charger connected),
and after these video-devices and video (like devices and everyday, while the video decoder is at work; started by video/decoder-sleep.sh),
or the ladder of kernel 100: owner, lid, long, power. Any surprise ends sleep tests for this boot.
Everything it changes for a step (pm_test, the wake alarm, Wi-Fi and Bluetooth) lives in memory and is put back."""
import glob, json, os, re, signal, subprocess, sys, time

ORDER = ["devices", "platform", "timed", "owner", "lid", "long", "power"]
REAL, LID = ("timed", "everyday", "charger", "video", "owner", "lid", "long", "power"), ("lid", "long", "power")   # really sleeps; with the lid closed. "long" and "power" are "lid" again
ALARM = {"devices": 60, "platform": 60, "timed": 30, "everyday": 60, "charger": 60, "video-devices": 60, "video": 60, "owner": 120, "lid": 900, "long": 7200, "power": 1800}   # seconds until the clock wakes it
EVERY = ("everyday", "charger", "video")
CHAIN = ORDER[:3] + ["everyday", "charger", "video-devices", "video"]
MODE = {"video-devices": "devices"}   # the kernel's name of the test mode, where it is not the step's
KERNELS = {"7.3.0-1-100-eye1-ARCH"}
QUIET_KB, QUIET_S, QUIET_TRIES = 2048, 5, 12   # the drive must be quiet before each sleep (linux #3338)
# Words that end the tests at once, whatever the rest says.
STOP = [r"refused", r"veto", r"suspend entry \(s2idle\)", r"falling back to s2idle", r"crash", r"Some devices failed", r"failed to (suspend|resume)",
        r"(late|noirq) suspend of devices failed", r"\bhang\b|hung task", r"fw event .*fault", r"(?i)btrfs.*(error|corrupt)", r"I/O error", r"never (stopped|came)", r"did not acknowledge", r"(?<!\(0 )timed out", r"Call trace", r"\bBUG\b", r"\bOops\b", r"SError", r"WARNING:", r"Triggering forced shutdown"]
# Seen on the same model after a deep sleep that worked (linux #8050, #8053). Reported, but no reason to stop.
KNOWN = [r"failed to restore PCIe L1SS after sleep: -5", r"unmap buffer \d+ address mismatch", r"releasing buffer \d+ while still mapped", r"AFK\[ep:\w+\]: unable to match service",
         r"current common clock configuration is inconsistent"]
# "platform" turns back before the power chip is told to stop. Its driver then always writes this on the normal way out (pmp-export.c of build 100,
# apple_pmp_resume_early). Only in this step, only this line, at most once: a person still has to accept it. A crash has a line of its own.
TURNED_BACK = {"platform": r"^apple_pmp \S+: sleep refused before the commit: firmware never stopped$"}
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
        if "pmu-rtc" in mac.read(q + "/name") and mac.read(q + "/device/power/wakeup") == "enabled": return q
    raise Stop("no clock that says it can wake this Mac")


def set_alarm(mac, clock, seconds):
    """Read back, because without this alarm nothing wakes the Mac by itself."""
    mac.write(clock + "/wakealarm", f"+{seconds}")
    try: left = int(mac.read(clock + "/wakealarm")) - int(mac.read(clock + "/since_epoch"))
    except ValueError: left = None
    if left is None or not seconds - 3 <= left <= seconds + 1: raise Stop(f"the wake alarm was not taken: {left} s instead of {seconds}")


def battery(mac):
    """uAh really used, and uV. Never charge_now or energy_now: those are estimates that move by 100 mAh with the load, also upwards in a sleep."""
    return [int(mac.read("/sys/class/power_supply/macsmc-battery/" + n, "0") or 0) for n in ("charge_counter", "voltage_now")]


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
    need(release in KERNELS, f"kernel {release} is not our own kernel prepared here")
    need("panic=10" in cmdline and "watchdog.open_timeout=900" in cmdline, "this is not a guarded one-time start")
    need(mac.run("systemctl", "show", "-p", "RuntimeWatchdogUSec", "--value") not in ("", "0", "infinity"), "ktrial keep has not run: the start would end by itself")
    need("[deep]" in mac.read("/sys/power/mem_sleep"), "deep sleep is not the default")
    need(mac.read("/sys/power/pm_test").startswith("[none]"), "a sleep test mode is already set")
    need(mac.glob("/sys/bus/platform/drivers/apple_sep/*.sep"), "the Touch ID driver is not running. Without it this kernel refuses every deep sleep")
    log = [m for _, m in messages(mac)]
    need(any("deep sleep is the default" in m for m in log), "the kernel did not announce deep sleep")
    need(any("WD2" in m for m in log), "the kernel did not announce its reset timer (WD2)")
    old = [m for m in log if re.search(r"^PM:.*(refused|vetoed)|sleep-controller: .*(refused|vetoed|crashed)", m)]
    need(not old, "a sleep was refused earlier in this boot: " + (old[0] if old else ""))
    need(mac.read("/sys/power/suspend_stats/fail", "0") == "0", "a sleep failed earlier in this boot")
    if step != "check":
        want = CHAIN[:CHAIN.index(step)] if step in CHAIN else ORDER[:ORDER.index(step)]
        need([d["step"] for d in done] == want, f"the steps before this one were {[d['step'] for d in done]}, expected {want}")
        need(all(d["result"] == "PASS" for d in done), "an earlier step did not pass")
    need(mac.glob("/sys/bus/platform/drivers/*/2302600000.gpu"), "no graphics driver is bound")
    if step == "charger": need(mac.read("/sys/class/power_supply/macsmc-ac/online", "0") == "1", "the charger is not connected")
    elif step.startswith("video"): need(mac.glob("/sys/bus/platform/drivers/avd/*.avd"), "the video decoder is off")
    else:
        need(mac.read("/sys/class/power_supply/macsmc-ac/online", "0") == "0", "the charger is connected")
        need(not mac.glob("/sys/class/typec/port*-partner"), "something is plugged into a USB-C or MagSafe port")
    need(not [p for p in mac.glob("/sys/bus/usb/devices/*") if re.fullmatch(r"\d+-[\d.]+", os.path.basename(p))], "a USB device is connected")
    need(not mac.glob("/sys/class/mmc_host/*/mmc*:*"), "a memory card is inserted")
    need(not [p for p in mac.glob("/sys/class/drm/card*-*/status") if "eDP" not in p and open(p).read().strip() == "connected"], "an external screen is connected")
    need(int(mac.read("/sys/class/power_supply/macsmc-battery/capacity", "0") or 0) >= 40, "the battery is below 40%")
    need(not [p for p in mac.glob("/proc/asound/card*/pcm*/sub*/status") if "RUNNING" in open(p).read()], "sound is playing or recording")
    if step not in ("check", *LID): need(not lid_closed(mac), "the lid is closed")
    return bad


def judge(step, a, b, new, slept, woke_early):
    """What the step showed. Anything here means: no more sleep in this boot."""
    turned = [m for _, m in new if step in TURNED_BACK and re.search(TURNED_BACK[step], m)][:1]
    bad = [f"kernel: {m}" for i, (_, m) in enumerate(new) if any(re.search(p, m) for p in STOP) and not (turned and m == turned[0] and m not in [x for _, x in new[:i]])]
    other = [f"expected when the test turns back: {m}" for m in turned] + [f"unknown warning: {m}" for p, m in new if p <= 4 and f"kernel: {m}" not in bad and not any(re.search(k, m) for k in KNOWN)]
    if sum("suspend entry (deep)" in m for _, m in new) != 1: bad.append("the kernel did not start exactly one deep sleep")
    if not any("suspend exit" in m for _, m in new): bad.append("the kernel did not report the end of the sleep")
    if a["stats"]["fail"] != b["stats"]["fail"]: bad.append(f"the kernel counts a failed sleep: {b['stats']}")
    gone = [n for n in a["inputs"] if n not in b["inputs"]]
    if gone: bad.append(f"no longer there after waking: {gone}")
    for k, text in (("cpus", "processor cores"), ("net", "Wi-Fi")):
        if a[k] != b[k]: bad.append(f"changed after waking, {text}: {a[k]} -> {b[k]}")
    if a["backlight"].keys() != b["backlight"].keys(): bad.append("the screen's brightness control is gone")
    elif a["backlight"] != b["backlight"] and step not in LID: other.append(f"screen brightness changed: {a['backlight']} -> {b['backlight']}")
    if a["clocks"].keys() != b["clocks"].keys(): bad.append("the clock groups of the processor changed")
    if a["services"] != b["services"]: bad.append(f"services: {a['services']} -> {b['services']}")
    extra = sorted(set(b["failed_units"]) - set(a["failed_units"]))
    if extra: bad.append(f"services failed: {extra}")
    if step in REAL:
        if not any("back from sleep" in m for _, m in new): bad.append("the Mac did not really sleep")
        elif woke_early: other.append(f"it woke after {slept:.1f} s, earlier than anyone asked")
    return bad, other


def quiet(mac):
    """Deep sleep right after heavy writing can fail to resume on this chip (linux #3338). Wait until the drive rests."""
    def moved(): return sum(int(f[2]) + int(f[6]) for f in (mac.read("/" + os.path.relpath(p, mac.root)).split() for p in mac.glob("/sys/block/nvme*n1/stat")) if len(f) > 8) // 2
    last = moved()
    for _ in range(QUIET_TRIES):
        mac.wait(QUIET_S); now = moved()
        if now - last <= QUIET_KB: return now - last
        last = now
    raise Stop("the drive does not come to rest. Something is still reading or writing")


def save(folder, name, data):
    tmp = os.path.join(folder, name + ".new")
    with open(tmp, "w") as f: json.dump(data, f, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, os.path.join(folder, name))
    d = os.open(folder, os.O_RDONLY); os.fsync(d); os.close(d)


def radio_state(mac):
    """Wi-Fi: device up, looked after by NetworkManager. Bluetooth: powered. What cannot be read is never assumed."""
    known, out = dict(l.rsplit(":", 1) for l in mac.run("nmcli", "-t", "-f", "DEVICE,STATE", "device").splitlines() if ":" in l), {}
    for n in map(os.path.basename, mac.glob("/sys/class/net/wl*")):
        flags = mac.read(f"/sys/class/net/{n}/flags")
        if not flags or n not in known: raise Stop(f"the state of Wi-Fi ({n}) cannot be read")
        out[n] = [bool(int(flags, 16) & 1), known[n] != "unmanaged"]
    blue = re.search(r"Powered: (yes|no)", mac.run("bluetoothctl", "show"))
    if not out or not blue: raise Stop("no Wi-Fi device" if not out else "the state of Bluetooth cannot be read")
    return {"wifi": out, "bluetooth": blue[1] == "yes"}


def radios(mac, want):
    """Sets them, for this boot only, and waits up to 15 s until they really are so. Returns what is still different."""
    for n, (up, managed) in want["wifi"].items():
        if not managed: mac.run("nmcli", "device", "set", n, "managed", "no")
        mac.run("ip", "link", "set", n, "up" if up else "down")
        if managed: mac.run("nmcli", "device", "set", n, "managed", "yes")
    mac.run("bluetoothctl", "power", "on" if want["bluetooth"] else "off")
    for _ in range(15):
        try: now = radio_state(mac)
        except Stop as e: now = str(e)
        if now == want: return None
        mac.wait(1)
    return f"{now} instead of {want}"


def came_back(mac, want):
    """After an everyday sleep nobody here touches the radios: the system must bring them back itself, within 30 s."""
    for _ in range(30):
        try: now = radio_state(mac)
        except Stop as e: now = str(e)
        if now == want: return None
        mac.wait(1)
    return f"{now} instead of {want}"


def everyday(mac):
    """logind, NetworkManager, the radio switch and the system's own hooks take part. Returns what went wrong."""
    def count(): return [mac.read(f"/sys/power/suspend_stats/{x}", "0") for x in ("success", "fail")]
    n = count(); mac.run("systemctl", "suspend")
    for _ in range(60):
        if count() != n: break
        mac.wait(1)
    else: return "systemd did not put the Mac to sleep"
    for _ in range(30):
        if mac.run("systemctl", "is-active", "systemd-suspend.service") in ("inactive", "failed"): return None
        mac.wait(1)
    return "systemd-suspend.service does not end"


def put_back(parts):
    """Every part gets its turn, whatever happened to the one before. Returns what went wrong."""
    wrong = []
    for text, do in parts:
        try: e = do()
        except Exception as x: e = f"{type(x).__name__}: {x}"
        if e: wrong.append(f"not put back, {text}: {e}")
    return wrong


def step(mac, name, folder, done):
    bad = before(mac, name, done)
    if bad: raise Stop("; ".join(bad))
    clock, real = rtc(mac), name in REAL; were = radio_state(mac); silent = {"wifi": {n: [False, False] for n in were["wifi"]}, "bluetooth": False}
    if name in LID:
        for _ in range(90):
            if lid_closed(mac): break
            mac.wait(1)
        else: raise Stop("the lid was not closed within 90 s")
        mac.wait(15)   # lock, panel off
        if not lid_closed(mac): raise Stop("the lid was opened again")
    record = {"step": name, "result": "STARTED, NOT FINISHED: the Mac did not come back from this step", "kernel": mac.read("/proc/sys/kernel/osrelease"),
              "boot": mac.read("/proc/sys/kernel/random/boot_id"), "time": time.strftime("%F %T"), "alarm_s": ALARM[name], "radios": were, "before": state(mac)}
    save(folder, f"{len(done) + 1}-{name}.json", record)
    os.sync()
    file, tried, parts, why = f"{len(done) + 1}-{name}.json", False, [], None
    try:
        record["drive_kb_in_5_s"] = quiet(mac)
        if name in EVERY: parts.append(("Wi-Fi and Bluetooth", lambda: came_back(mac, were)))
        elif real:
            parts.append(("Wi-Fi and Bluetooth", lambda: radios(mac, were)))
            still = radios(mac, silent)
            if still: raise Stop(f"Wi-Fi and Bluetooth did not go off: {still}")
            mac.wait(3)
        else:
            parts.append(("the test mode", lambda: mac.write("/sys/power/pm_test", "none")))
            mac.write("/sys/power/pm_test", MODE.get(name, name))
            if f"[{MODE.get(name, name)}]" not in mac.read("/sys/power/pm_test"): raise Stop("the kernel did not take the test mode, so this would be a real sleep")
        seen = len(messages(mac)); mac.mark(f"{name} starts"); a = state(mac); error = None
        other_alarm = mac.read(clock + "/wakealarm", "unreadable")
        if other_alarm: raise Stop(f"another wake alarm is already set, or it cannot be read: {other_alarm}")
        parts.append(("the wake alarm", lambda: mac.write(clock + "/wakealarm", "0")))
        c = battery(mac)
        set_alarm(mac, clock, ALARM[name])   # last of all: nothing slow may come between the alarm and the sleep
        t = mac.clocks(); tried = True
        try: error = everyday(mac) if name in EVERY else mac.write("/sys/power/state", "mem")
        except OSError as e: error = str(e)
        u = mac.clocks(); d = battery(mac)
    except (Stop, OSError) as e:
        why = str(e)
        if tried: raise
    finally:
        lost = put_back(parts)
        for x in lost: print("STOP:", x)
    if why is not None:   # nothing slept. The step may be asked for again, unless something could not be put back
        if lost: record.update(result="STOP", stop=[f"not run: {why}", *lost]); save(folder, file, record)
        else: os.remove(os.path.join(folder, file))
        raise Stop("; ".join([why, *lost]))
    mac.wait(5)
    b, new = state(mac), messages(mac)[seen:]
    asleep = (u[0] - t[0]) - (u[1] - t[1])
    early = {"timed": asleep < ALARM["timed"] - 5, "owner": asleep < 3, "everyday": asleep < 20, "charger": asleep < 20, "video": asleep < 20, **{n: lid_closed(mac) and asleep < ALARM[n] - 30 for n in LID}}.get(name, False)
    bad, other = judge(name, a, b, new, asleep, early)
    if error: bad.insert(0, f"the kernel returned: {error}")
    bad += lost
    used = (c[0] - d[0]) * (c[1] + d[1]) / 2e9 if c[0] and d[0] else 0   # mWh
    record.update(result="STOP" if bad else "LOOK" if other else "PASS", stop=bad, look=other, known=sorted({m for _, m in new if any(re.search(k, m) for k in KNOWN)}), away_s=round(u[0] - t[0], 2), asleep_s=round(asleep, 2),
                  counter=[c, d], energy_mwh=round(used, 3), watt=round(used / 1e3 * 3600 / asleep, 3) if asleep > 300 and used > 0 else None,
                  wake=[m for _, m in new if re.search(NOTE, m)][:40], before=a, after=b, log=[f"<{p}> {m}" for p, m in new][:2000])
    save(folder, file, record)
    return record


def history(folder, boot):
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "[0-9]-*.json"))):
        with open(p) as f: d = json.load(f)
        if d["boot"] == boot: out.append(d)
    return out


def main(argv, mac=None, base=None):
    mac = mac or Mac()
    if len(argv) < 2 or argv[1] not in ["check", "accept", "show"] + CHAIN + ORDER: print(__doc__); return 2
    base = base or os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    boot = mac.read("/proc/sys/kernel/random/boot_id"); folder = os.path.join(base, boot[:8]); done = history(folder, boot)
    if argv[1] == "show":
        for d in done: print(d["step"], d["result"], d.get("asleep_s"), "s asleep", d.get("watt"), "W", *d.get("stop", []), *d.get("look", []), sep="  ")
        return 0
    if argv[1] == "check":
        bad = before(mac, "check", done); print("ready for: " + ((CHAIN + ["nothing more"])[len(done)] if len(done) > 3 and [d["step"] for d in done] == CHAIN[:len(done)] else (ORDER + ["nothing more"])[len(done)] + (" or everyday" if len(done) == 3 else "")) if not bad else "NOT READY\n  " + "\n  ".join(bad)); return 1 if bad else 0
    if argv[1] == "accept":   # someone read the unknown warnings of the last step and found them harmless
        if not done or done[-1]["result"] != "LOOK" or argv[2:] != [done[-1]["step"]]: print("nothing to accept"); return 1
        done[-1].update(result="PASS", accepted=done[-1]["look"]); save(folder, f"{len(done)}-{done[-1]['step']}.json", done[-1]); print("accepted"); return 0
    os.makedirs(folder, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(Stop("time limit")))
    try: r = step(mac, argv[1], folder, done)
    except Stop as e: print(f"NOT RUN: {e}"); return 1
    print(json.dumps({k: r[k] for k in ("step", "result", "stop", "look", "known", "away_s", "asleep_s", "energy_mwh", "watt", "wake")}, indent=1))
    return 0 if r["result"] == "PASS" else 1


if __name__ == "__main__": sys.exit(main(sys.argv))
