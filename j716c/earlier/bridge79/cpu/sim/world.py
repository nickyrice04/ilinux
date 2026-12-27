"""Run the real CPU and thermal service code against a fixture root, for builds 58 and 79.

What is real: the installed vendor manager (/usr/local/lib/ilinux/thermald), the installed 58
thermal wrapper and requester, and the staged 79 requester. They are loaded from their files
unchanged; only their absolute paths are re-rooted into a private fixture directory, and the
clock, uname, uid view, syslog, sd_notify and the power-profile D-Bus query are replaced.

What is modelled (and labelled as such in every report): the kernel (cpufreq QoS, the 79
step_wise CPU zone from gov_step_wise.c and the macsmc trend rule, the PMP fast-die limit from
apple-soc-cpufreq.c, all at eaa4888ea110), the SMC fan firmware curve and a two-node thermal
plant. The plant is qualitative: it is tuned to the recorded 72 C at 2652 MHz all-core and to the
documented ~110 C at full clocks with the firmware fan curve, not fitted.
"""
import ctypes  # noqa: F401  (the wrapper's inotify uses the real libc)
import hashlib
import json
import os
import select as real_select
import shutil
import stat as stat_mod
import struct
import threading
import time as real_time
import traceback
from pathlib import Path, PosixPath, PurePosixPath

HERE = Path(__file__).resolve().parent
CPU_DIR = HERE.parent
IDENT = json.loads((CPU_DIR / "evidence" / "identity.json").read_text())

VENDOR = "/usr/local/lib/ilinux/thermald"
WRAPPER58 = "/usr/local/lib/eyelinux-thermal-light.py"
REQUESTER58 = "/usr/local/lib/eyelinux-cpu-cadence.py"
REQUESTER79 = str(CPU_DIR / "candidate" / "eyelinux-cpu79.py")
COPIED = (VENDOR, "/usr/local/bin/ilinux-cpu", "/etc/ilinux/thermal.json")

MC = [300000, 1344000, 1644000, 1992000, 2304000, 2652000, 2964000, 3240000, 3504000, 3696000,
      3876000, 4044000, 4176000, 4284000, 4308000, 4380000]
PC = [300000, 1308000, 1620000, 1980000, 2292000, 2580000, 2880000, 3180000, 3432000, 3648000,
      3828000, 3984000, 4104000, 4188000, 4236000, 4284000, 4308000, 4332000, 4428000, 4512000, 4608000]
POLICIES = {0: (range(0, 6), MC), 6: (range(6, 12), MC), 12: (range(12, 18), PC)}
TICKS = os.sysconf("SC_CLK_TCK")


class SimStop(BaseException):
    pass


class SimExec(BaseException):
    def __init__(self, argv):
        super().__init__(argv)
        self.argv = argv


# --------------------------------------------------------------------------- scheduler
class Clock:
    def __init__(self, start=10.0):
        self.t = start
        self.wall0 = 1_797_870_000.0


class Scheduler:
    """Cooperative discrete-event scheduler: real code runs in threads, one at a time."""

    def __init__(self, clock):
        self.clock, self.cv = clock, threading.Condition()
        self.wake, self.running, self.actors, self.errors, self.stopping = {}, None, set(), {}, set()

    def spawn(self, name, fn):
        def wrap():
            threading.current_thread().sim_name = name
            try:
                fn()
            except SimStop:
                pass
            except BaseException as exc:  # recorded and asserted on by the tests
                self.errors[name] = (exc, traceback.format_exc())
            finally:
                with self.cv:
                    self.actors.discard(name)
                    self.wake.pop(name, None)
                    self.running = None
                    self.cv.notify_all()
        with self.cv:
            self.actors.add(name)
            self.running = name
        threading.Thread(target=wrap, daemon=True).start()
        with self.cv:
            self.cv.wait_for(lambda: self.running is None)

    def sleep(self, dt):
        name = getattr(threading.current_thread(), "sim_name", None)
        if name is None:  # called from the driver itself
            self.clock.t += max(dt, 0.0)
            return
        with self.cv:
            self.wake[name] = self.clock.t + max(dt, 1e-4)
            self.running = None
            self.cv.notify_all()
            self.cv.wait_for(lambda: self.running == name)
        if name in self.stopping:
            raise SimStop()

    def resume(self, name):
        with self.cv:
            self.wake.pop(name, None)
            self.running = name
            self.cv.notify_all()
            self.cv.wait_for(lambda: self.running is None)

    def run_until(self, t_end, step, after):
        while True:
            with self.cv:
                nxt = min(self.wake.items(), key=lambda kv: kv[1]) if self.wake else (None, t_end)
            name, when = nxt
            target = min(when, t_end)
            while self.clock.t < target - 1e-9:
                dt = min(0.05, target - self.clock.t)
                self.clock.t += dt
                step(dt)
            if name is None or when > t_end:
                return
            self.resume(name)
            after(name)

    def stop(self, name):
        if name in self.actors:
            self.stopping.add(name)
            self.resume(name)


# --------------------------------------------------------------------------- re-rooting
class StatView:
    """os.stat_result with the owner a root-owned file has on the real system."""

    def __init__(self, st, uid):
        self._st, self.st_uid = st, uid

    def __getattr__(self, k):
        return getattr(self._st, k)


def make_path_class(world):
    class FP(PosixPath):
        def stat(self, *, follow_symlinks=True):
            st = os.stat(self, follow_symlinks=follow_symlinks)
            return StatView(st, 0) if world.root_owned(str(self)) else st

        def lstat(self):
            return self.stat(follow_symlinks=False)
    return FP


class OsView:
    """The real os module, except uname, the uid view, fstat ownership and exec."""

    def __init__(self, world):
        self._w = world

    def __getattr__(self, k):
        return getattr(os, k)

    def uname(self):
        u = os.uname()
        return os.uname_result((u.sysname, "sim", self._w.release, self._w.version, u.machine))

    def getuid(self):
        return 0

    geteuid = getuid

    def fstat(self, fd):
        st = os.fstat(fd)
        try:
            path = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            return st
        return StatView(st, 0) if self._w.root_owned(path) else st

    def stat(self, path, *a, **k):
        st = os.stat(self._w.re(path), *a, **k)
        return StatView(st, 0) if self._w.root_owned(self._w.re(path)) else st

    def execv(self, path, argv):
        raise SimExec([str(path), *map(str, argv[1:])])


class TimeView:
    CLOCK_BOOTTIME = real_time.CLOCK_BOOTTIME
    CLOCK_MONOTONIC = real_time.CLOCK_MONOTONIC

    def __init__(self, world):
        self._w = world

    def monotonic(self):
        return self._w.clock.t

    def clock_gettime(self, _clk):
        return self._w.clock.t

    def time(self):
        return self._w.clock.wall0 + self._w.clock.t

    def sleep(self, dt):
        self._w.sched.sleep(dt)


class SelectView:
    """select() that waits in simulated time; readiness of real fds is polled without blocking."""

    def __init__(self, world):
        self._w = world

    def select(self, r, w, x, timeout=None):
        end = self._w.clock.t + (timeout or 0)
        while True:
            ready = real_select.select(r, w, x, 0)
            if any(ready) or self._w.clock.t >= end:
                return ready
            self._w.sched.sleep(min(0.01, end - self._w.clock.t))


class Syslog:
    def __init__(self, world):
        self._w = world

    def openlog(self, *a, **k):
        pass

    def syslog(self, msg, *a):
        self._w.log.append((round(self._w.clock.t, 2), str(msg)))


class SignalView:
    SIGTERM, SIGINT = 15, 2

    def __init__(self):
        self.handlers = {}

    def signal(self, sig, fn):
        self.handlers[sig] = fn


# --------------------------------------------------------------------------- fixture
def notes(build_id_hex):
    gnu = struct.pack("<III", 4, 20, 3) + b"GNU\0" + bytes.fromhex(build_id_hex)
    linux = (struct.pack("<III", 6, 1, 0x100) + b"Linux\0\0\0" + b"\0\0\0\0" +
             struct.pack("<III", 6, 4, 0x101) + b"Linux\0\0\0" + b"\0\0\0\0")
    return linux + gnu


class World:
    """One fixture root, one modelled kernel and plant, and the real programs as actors."""

    def __init__(self, root, build="79", *, plant=True, pmp_start=3.1, ambient=25.0, die=45.0,
                 profile="balanced", release=None, version=None, kernel_id=None, modules=None, start=10.0):
        self.root = str(Path(root).resolve())
        self.build = build
        ident = IDENT["58" if build == "58" else "79"]
        self.release = release or ident["release"]
        self.version = version or ident["version"]
        self.kernel_id = kernel_id or ident["kernel_build_id"]
        self.modules = modules or {k: ident["modules_on_disk"][k] for k in ("apple_soc_cpufreq", "macsmc_hwmon")}
        self.clock = Clock(start)
        self._shown = {}
        self.busy_f = [0.0] * 18
        self.sched = Scheduler(self.clock)
        self.log, self.requests, self.max_writes, self.fan_writes = [], [], [], []
        self.states = []
        self.profile, self.plant_on = profile, plant
        self.pmp_start, self.pmp_never = pmp_start, False
        self.t_die, self.t_sink, self.ambient = die, die - 8.0, ambient
        self.load = {c: 0.0 for c in range(18)}
        self.busy_ticks = [0] * 18
        self.user_max = {p: 1992000 if p != 12 else 1980000 for p in POLICIES}
        self.cool_state = {p: 0 for p in POLICIES}
        self.zone_threshold, self.zone_ref, self.zone_poll = 100000, None, 0.0
        self.fast_limit = {p: POLICIES[p][1][-1] for p in POLICIES}
        self.fan_rpm, self.fan_target = [0.0, 0.0], [0, 0]
        self.faults = {}
        self.metrics = {"max_die": die, "over": {100: 0.0, 106: 0.0, 110: 0.0}, "max_cool": 0,
                        "min_fast": min(self.fast_limit.values()), "max_eff": 0, "violations": [],
                        "max_request": 0, "max_fan_target": 0, "max_cool_t": None}
        self._root_owned = set()
        self._build_tree()

    # -- paths -------------------------------------------------------------------------
    def re(self, p):
        s = os.fspath(p)
        if s.startswith("/") and not (s == self.root or s.startswith(self.root + "/")):
            return self.root + s
        return s

    def root_owned(self, path):
        return path in self._root_owned

    def f(self, rel):
        return Path(self.root + rel)

    def put(self, rel, data, mode=0o644, root_owned=False):
        p = self.f(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else str(data).encode())
        p.chmod(mode)
        if root_owned:
            self._root_owned.add(str(p))
        return p

    def _build_tree(self):
        put = self.put
        start_uptime = self.clock.t
        put("/proc/sys/kernel/osrelease", self.release + "\n")
        put("/proc/sys/kernel/version", self.version + "\n")
        put("/proc/device-tree/compatible", b"apple,j716c\0apple,t6050\0apple,arm-platform\0")
        put("/proc/cmdline", "console=tty0 rw idle=nop arm64.nowfxt\n")
        put("/proc/uptime", f"{start_uptime:.2f} 3000.00\n")
        put("/sys/kernel/notes", notes(self.kernel_id))
        for m, b in self.modules.items():
            put(f"/sys/module/{m}/notes/.note.gnu.build-id", notes(b)[-36:])
        put("/sys/devices/system/cpu/online", "0-17\n")
        for p, (cpus, table) in POLICIES.items():
            d = f"/sys/devices/system/cpu/cpufreq/policy{p}"
            put(f"{d}/scaling_driver", "apple-cpufreq\n")
            put(f"{d}/scaling_governor", "schedutil\n")
            put(f"{d}/related_cpus", " ".join(map(str, cpus)) + "\n")
            put(f"{d}/affected_cpus", " ".join(map(str, cpus)) + "\n")
            put(f"{d}/cpuinfo_min_freq", "300000\n")
            put(f"{d}/cpuinfo_max_freq", f"{table[-1]}\n")
            put(f"{d}/scaling_available_frequencies", " ".join(map(str, table)) + " \n")
            put(f"{d}/scaling_min_freq", "300000\n")
            put(f"{d}/scaling_max_freq", f"{self.user_max[p]}\n")
            put(f"{d}/scaling_cur_freq", f"{self.user_max[p]}\n")
        h = "/sys/class/hwmon/hwmon4"
        put(f"{h}/name", "macsmc_hwmon\n")
        put(f"{h}/temp7_label", "TCMb\n")
        put(f"{h}/temp7_input", f"{int(self.t_die * 1000)}\n")
        put(f"{h}/power1_label", "Total System Power\n")
        put(f"{h}/power1_input", "12000000\n")
        for i in (1, 2):
            put(f"{h}/fan{i}_label", f"Fan {i}\n")
            put(f"{h}/fan{i}_input", "0\n")
            put(f"{h}/fan{i}_min", "1350\n")
            put(f"{h}/fan{i}_max", "5349\n")
            put(f"{h}/fan{i}_target", "0\n", 0o644, root_owned=True)
        put("/sys/class/hwmon/hwmon5/name", "macsmc_soc_die\n")
        put("/sys/class/hwmon/hwmon5/temp1_input", f"{int(self.t_die * 1000)}\n")
        z = "/sys/class/thermal"
        put(f"{z}/thermal_zone0/type", "macsmc-battery\n")
        put(f"{z}/thermal_zone0/policy", "power_allocator\n")
        put(f"{z}/thermal_zone0/mode", "enabled\n")
        put(f"{z}/thermal_zone0/temp", "27300\n")
        soc = "thermal_zone1" if self.build == "58" else "thermal_zone2"
        put(f"{z}/{soc}/type", "macsmc_soc_die\n")
        put(f"{z}/{soc}/policy", "power_allocator\n")
        put(f"{z}/{soc}/mode", "disabled\n" if self.build == "58" else "enabled\n")
        put(f"{z}/{soc}/temp", f"{int(self.t_die * 1000)}\n")
        if self.build != "58":
            put(f"{z}/{soc}/trip_point_0_type", "passive\n")
            put(f"{z}/{soc}/trip_point_0_temp", "100000\n")
            put(f"{z}/{soc}/trip_point_0_hyst", "0\n")
            put(f"{z}/{soc}/trip_point_1_type", "hot\n")
            put(f"{z}/{soc}/trip_point_1_temp", "110000\n")
            put(f"{z}/{soc}/trip_point_1_hyst", "0\n")
            put(f"{h}/thermal_pressure_level", "0\n")
            d = f"{z}/thermal_zone1"
            put(f"{d}/type", "soc-die-thermal\n")
            put(f"{d}/policy", "step_wise\n")
            put(f"{d}/mode", "enabled\n")
            put(f"{d}/temp", f"{int(self.t_die * 1000)}\n")
            put(f"{d}/trip_point_0_type", "passive\n")
            put(f"{d}/trip_point_0_temp", "100000\n")
            put(f"{d}/trip_point_0_hyst", "20000\n")
            for i, p in enumerate(POLICIES):
                c = f"{z}/cooling_device{i}"
                put(f"{c}/type", f"cpufreq-cpu{p}\n")
                put(f"{c}/max_state", f"{len(POLICIES[p][1]) - 1}\n")
                put(f"{c}/cur_state", "0\n")
                os.symlink(f"../cooling_device{i}", self.f(f"{d}/cdev{i}"))
                put(f"{d}/cdev{i}_trip_point", "0\n")
                put(f"{d}/cdev{i}_weight", "0\n")
        put("/sys/class/power_supply/macsmc-ac/online", "1\n")
        put("/sys/class/backlight/apple-panel-bl/actual_brightness", "240\n")
        put("/sys/class/platform-profile/platform-profile-0/profile", "balanced\n")
        for src in COPIED:
            put(src, Path(src).read_bytes(), 0o755 if not src.endswith(".json") else 0o644, root_owned=True)
        put("/run/ilinux-cpu/request", "2100000\n", 0o644, root_owned=True)
        put("/var/lib/eyelinux-cpu/mode", "H", 0o644)
        put("/var/lib/eyelinux-cpu/inhibit", "", 0o644, root_owned=True)
        put("/var/lib/eyelinux-light/level", "2", 0o644)
        put("/var/lib/eyelinux-response/active", "1", 0o644)
        put("/var/lib/eyelinux-cadence/active", "2", 0o644)
        self.f("/run/eyelinux-cpu").mkdir(parents=True, exist_ok=True)
        self.f("/run/eyelinux-cpu79").mkdir(parents=True, exist_ok=True)
        self._write_stat()

    # -- loading real programs --------------------------------------------------------
    def program(self, path):
        """Execute a real program's source as a module (its __main__ block does not run)."""
        src = Path(path).read_text()
        g = {"__name__": "sim_" + Path(path).stem.replace("-", "_"), "__file__": path}
        exec(compile(src, path, "exec"), g)
        FP = make_path_class(self)
        world = self

        def rooted(*parts):
            return FP(world.re(os.path.join(*map(os.fspath, parts))))

        def rooted_open(file, *a, **k):
            return open(world.re(file) if isinstance(file, (str, PurePosixPath)) else file, *a, **k)

        for k, v in list(g.items()):
            if isinstance(v, PurePosixPath) and v.is_absolute():
                g[k] = rooted(v)
            elif isinstance(v, tuple) and v and all(isinstance(x, PurePosixPath) for x in v):
                g[k] = tuple(rooted(x) for x in v)
        g.update(Path=rooted, open=rooted_open, os=OsView(self), time=TimeView(self),
                 select=SelectView(self), syslog=Syslog(self), signal=SignalView())
        if "balanced" in g:
            g["balanced"] = lambda: self.profile == "balanced"
        if "notify" in g:
            g["notify"] = lambda body: None
        return g

    # -- the modelled kernel ----------------------------------------------------------
    def pol(self, p, name):
        return self.f(f"/sys/devices/system/cpu/cpufreq/policy{p}/{name}")

    def cooling_freq(self, p):
        table = POLICIES[p][1]
        return table[len(table) - 1 - self.cool_state[p]]

    def effective(self, p):
        return min(self.user_max[p], self.cooling_freq(p), self.fast_limit[p])

    def kernel_sync(self):
        """A write to scaling_max_freq sets the user QoS request; reads show the effective max."""
        for p in POLICIES:
            shown = int(self.pol(p, "scaling_max_freq").read_text())
            if shown != self._shown.get(p):
                self.user_max[p] = shown
                self.max_writes.append((round(self.clock.t, 2), p, shown))
            eff = self.effective(p)
            if shown != eff:
                self.pol(p, "scaling_max_freq").write_text(f"{eff}\n")
            self._shown[p] = eff
            self.pol(p, "scaling_cur_freq").write_text(f"{eff}\n")
        for rt in ("eyelinux-cpu79", "eyelinux-cpu"):
            sp = self.f(f"/run/{rt}/status")
            if sp.exists():
                try:
                    reason = json.loads(sp.read_text())["state"]
                except (ValueError, KeyError):
                    continue
                if not self.states or self.states[-1][1] != reason:
                    self.states.append((round(self.clock.t, 2), reason))
        req = int(self.f("/run/ilinux-cpu/request").read_text() or 0)
        if not self.requests or self.requests[-1][1] != req:
            self.requests.append((round(self.clock.t, 2), req))
        self.metrics["max_request"] = max(self.metrics["max_request"], req)
        for i in (1, 2):
            tgt = int(self.f(f"/sys/class/hwmon/hwmon4/fan{i}_target").read_text() or 0)
            if tgt != self.fan_target[i - 1]:
                self.fan_writes.append((round(self.clock.t, 2), i, tgt))
                self.fan_target[i - 1] = tgt
                self.metrics["max_fan_target"] = max(self.metrics["max_fan_target"], tgt)

    def fast_die(self):
        """PMP fast-die FREQ_QOS_MAX (apple-soc-cpufreq.c @eaa4888ea110, lines 115-131, 2028-2050, 2353).

        The driver works on the OPP power table: the fallback is the fastest state with at most a
        third of the top state's power, and an effort e allows (255 - e) / 255 of that power. The
        power table is not modelled; the fallback here is taken on the frequency axis because that
        reproduces the values the 79 boot logged (1344/1344/1308 MHz). The effort rule below
        (none until 108 C, then rising) is a placeholder: the firmware's target is unknown.
        """
        running = not self.pmp_never and self.clock.t >= self.pmp_start
        for p in POLICIES:
            table = POLICIES[p][1]
            fmax = table[-1]
            if not running:
                budget = fmax // 3
            else:
                effort = 0 if self.t_die < 108 else min(255, int((self.t_die - 108) * 60))
                budget = fmax * (255 - effort) // 255
            self.fast_limit[p] = max([f for f in table if f <= budget] or [table[0]])

    def step_wise(self):
        """One poll of the 79 CPU zone: gov_step_wise.c + macsmc_hwmon_die_trend_rule()."""
        if self.faults.get("zone_error"):
            return
        temp = int(self.read_zone_temp() * 1000)
        trip, hyst = 100000, 20000
        if temp >= self.zone_threshold:
            self.zone_threshold = trip - hyst
        elif temp < self.zone_threshold:
            self.zone_threshold = trip
        throttle = temp >= self.zone_threshold
        ref = self.zone_ref
        if temp > trip + 5000:
            trend = "raising"
        elif ref is None or temp == ref:
            trend = "stable"
        elif temp > trip + 1000:
            trend = "raising" if temp > ref else "stable"
        elif temp < trip - 3000:
            trend = "dropping" if temp < ref else "stable"
        else:
            trend = "stable"
        self.zone_ref = temp
        for p in POLICIES:
            cur, upper = self.cool_state[p], len(POLICIES[p][1]) - 1
            if throttle and trend == "raising":
                new = min(cur + 1, upper)
            elif throttle and trend == "dropping":
                new = max(cur - 1, 1)
            elif not throttle and trend == "dropping":
                new = 0
            else:
                new = cur
            if self.faults.get("cooling_stuck") is not None:
                new = self.faults["cooling_stuck"]
            self.cool_state[p] = new
        for i, p in enumerate(POLICIES):
            self.f(f"/sys/class/thermal/cooling_device{i}/cur_state").write_text(f"{self.cool_state[p]}\n")

    def read_zone_temp(self):
        return self.t_die + self.faults.get("zone_drift", 0.0)

    # -- the modelled plant -----------------------------------------------------------
    def _write_stat(self):
        rows = []
        tot = sum(self.busy_ticks)
        rows.append(f"cpu  {tot} 0 0 {10_000_000 - tot % 10_000_000} 0 0 0 0 0 0")
        for i, b in enumerate(self.busy_ticks):
            rows.append(f"cpu{i} {b} 0 0 1000000 0 0 0 0 0 0")
        rows.append("intr 0")
        self.f("/proc/stat").write_text("\n".join(rows) + "\n")

    def core_power(self, khz):
        g = khz / 1e6
        return 0.045 * g ** 3 + 0.2 * g

    def step(self, dt):
        if self.faults.get("pressure") is not None and self.build != "58":
            self.f("/sys/class/hwmon/hwmon4/thermal_pressure_level").write_text(f"{self.faults['pressure']}\n")
        for c in range(18):
            self.busy_f[c] += self.load[c] * TICKS * dt
            self.busy_ticks[c] = int(self.busy_f[c])
        self._write_stat()
        if self.build != "58":
            self.fast_die()
            if self.clock.t - self.zone_poll >= 1.0:
                self.zone_poll = self.clock.t
                self.step_wise()
            self.kernel_sync()
        if not self.plant_on:
            return
        p_cpu = 0.0
        for p, (cpus, _) in POLICIES.items():
            eff = self.effective(p) if self.build != "58" else self.user_max[p]
            self.metrics["max_eff"] = max(self.metrics["max_eff"], eff)
            p_cpu += sum(self.load[c] for c in cpus) * self.core_power(eff) + 0.05 * len(cpus)
        for i in (0, 1):
            tgt = self.fan_target[i]
            want = tgt if tgt > 0 else (0 if self.t_die < 70 else min(5349, 1350 + (self.t_die - 70) * 53))
            step = 500 * dt
            self.fan_rpm[i] += max(-step, min(step, want - self.fan_rpm[i]))
        rpm = sum(self.fan_rpm) / 2
        g_sa = 0.9 + 0.9 * rpm / 1000
        c_d, c_s, r_ds = 15.0, 600.0, 0.55
        q_ds = (self.t_die - self.t_sink) / r_ds
        self.t_die += dt * (p_cpu - q_ds) / c_d
        self.t_sink += dt * (q_ds + 8.0 - (self.t_sink - self.ambient) * g_sa) / c_s
        m = self.metrics
        m["max_die"] = max(m["max_die"], self.t_die)
        for k in m["over"]:
            if self.t_die >= k:
                m["over"][k] += dt
        m["max_cool"] = max(m["max_cool"], max(self.cool_state.values()))
        if m["max_cool"] and m["max_cool_t"] is None:
            m["max_cool_t"] = round(self.clock.t, 2)
        m["min_fast"] = min(m["min_fast"], min(self.fast_limit.values()))
        h = "/sys/class/hwmon/hwmon4"
        if not self.faults.get("sensor_lost"):
            self.f(f"{h}/temp7_input").write_text(f"{int(self.t_die * 1000)}\n")
        else:
            self.f(f"{h}/temp7_input").write_text("")
        for i in (1, 2):
            self.f(f"{h}/fan{i}_input").write_text(f"{int(self.fan_rpm[i - 1])}\n")
        self.f(f"{h}/power1_input").write_text(f"{int((p_cpu + 8) * 1e6)}\n")
        if self.build != "58":
            self.f("/sys/class/thermal/thermal_zone1/temp").write_text(f"{int(self.read_zone_temp() * 1000)}\n")

    # -- driving ----------------------------------------------------------------------
    def after(self, name):
        self.kernel_sync()
        self.invariants()

    def invariants(self):
        """The thermal manager's cap bounds every cluster (checked after each actor runs)."""
        state = self.f("/run/ilinux-cpu/thermal.json")
        if not state.exists():
            return
        try:
            cap = json.loads(state.read_text())["cap_khz"]
        except (ValueError, KeyError):
            return
        for p in POLICIES:
            eff = int(self.pol(p, "scaling_max_freq").read_text())
            allowed = max(f for f in POLICIES[p][1] if f <= max(cap, POLICIES[p][1][0]))
            if eff > allowed and len(self.metrics["violations"]) < 20:
                self.metrics["violations"].append((round(self.clock.t, 2), p, eff, cap))

    def run(self, seconds, script=None):
        end = self.clock.t + seconds
        while self.clock.t < end - 1e-9:
            nxt = min(end, self.clock.t + 1.0)
            if script:
                script(self, self.clock.t)
            self.sched.run_until(nxt, self.step, self.after)

    def set_load(self, cores, util=1.0):
        for c in range(18):
            self.load[c] = util if c in cores else 0.02

    def state(self):
        p = self.f("/run/ilinux-cpu/thermal.json")
        return json.loads(p.read_text()) if p.exists() else None

    def status(self, runtime="eyelinux-cpu79"):
        p = self.f(f"/run/{runtime}/status")
        return json.loads(p.read_text()) if p.exists() else None

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


def start_thermal(world, path=VENDOR):
    g = world.program(path)
    world.thermal = g

    def body():
        try:
            g["run"]()
        finally:
            g["restore_safe"]()  # what main()'s finally and ExecStopPost do
    world.sched.spawn("thermal", body)
    world.kernel_sync()
    return g


def start_requester(world, path):
    g = world.program(path)
    world.requester = g
    world.sched.spawn("requester", g["service"])
    world.kernel_sync()
    return g


def stop_requester(world):
    g = getattr(world, "requester", None)
    if g is None:
        return
    for fn in g["signal"].handlers.values():
        fn()
        break
    if "requester" in world.sched.actors:
        world.sched.resume("requester")
    world.kernel_sync()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mode_bits(path):
    return stat_mod.S_IMODE(os.stat(path).st_mode)
