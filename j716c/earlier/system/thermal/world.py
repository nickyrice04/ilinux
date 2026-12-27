"""A synthetic J716c for the thermal manager: small files, a virtual clock, no live paths.

Every absolute path in the manager is rewritten to a private folder beside this file. An audit
hook stops the process if anything opens or lists a live system path.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal as real_signal
import sys
import tempfile
import types

HERE = Path(__file__).resolve().parent
LIVE = ("/sys", "/run", "/proc", "/etc", "/var", "/dev", "/usr/local")
QUOTED = re.compile(r"""(["'])/(sys|run|proc|etc|var|usr)/""")
STEPS = {0: (1344, 1644, 1992, 2304, 2652, 2964, 3240, 3504, 3696, 3876, 4044, 4176, 4284, 4380),
         6: (1344, 1644, 1992, 2304, 2652, 2964, 3240, 3504, 3696, 3876, 4044, 4176, 4284, 4380),
         12: (1332, 1620, 1980, 2292, 2580, 2880, 3180, 3432, 3648, 3840, 4032, 4200, 4308, 4608)}

# The values installed on this Mac on December 22. They equal the program's defaults.
SETTINGS = {"die_high_c": 106.0, "die_low_c": 102.0, "die_hard_c": 110.0, "raise_after_s": 3,
            "hard_hold_s": 10, "safe_mhz": 2100, "floor_mhz": 1344, "fan_assist": True, "fan_engage_c": 92.0,
            "fan_setpoint_c": 100.0, "fan_gain_rpm_per_c": 40.0, "fan_rise_rpm_s": 300.0,
            "fan_fall_rpm_s": 50.0, "fan_release_c": 85.0, "fan_release_s": 30}

HOOK = None  # set by a World that records


def _audit(event, args):
    if event in ("open", "os.scandir", "os.listdir"):
        path = args[0]
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if isinstance(path, str):
            if path.startswith(LIVE):
                os.write(2, f"refused live path: {path}\n".encode())
                os._exit(97)
            if HOOK is not None:
                HOOK(event, path, args)


def guard():
    """Refuse live paths for the rest of this process. Import everything first."""
    sys.addaudithook(_audit)


class Stop(BaseException):
    """Ends a replay. The manager has no handler for it."""


class Clock:
    """Virtual monotonic, wall and boot clocks. Waiting runs the scheduled events."""
    CLOCK_BOOTTIME = 7

    def __init__(self, world, work=0.0):
        self.world, self.now, self.offset, self.work = world, 1000.0, 1797360000.0, work
        self.waits = []

    def monotonic(self):
        return self.now

    def clock_gettime(self, _):
        return self.now + 50

    def time(self):
        self.now += self.work  # the one wall-clock read per cycle stands for the cycle's own time
        return self.now + self.offset

    def advance(self, until, watch=False):
        events = self.world.events
        while events and events[0][0] <= until:
            when, action = events.pop(0)
            self.now = max(self.now, when)
            before = self.world.request_edits
            action(self.world)
            if watch and self.world.request_edits != before:
                return True
        self.now = max(self.now, until)
        return False

    def sleep(self, seconds):
        self.waits.append(round(seconds, 6))
        self.advance(self.now + seconds)
        self.world.end_cycle()

    def select(self, reads, _w, _x, timeout):
        if self.world.pending:
            return reads, [], []
        if self.advance(self.now + timeout, watch=True):
            return reads, [], []
        return [], [], []


class Libc:
    """inotify on the request file, backed by a pipe."""

    def __init__(self, world):
        self.world = world

    def inotify_init1(self, _):
        self.world.pipe = os.pipe()
        os.set_blocking(self.world.pipe[0], False)
        return self.world.pipe[0]

    def inotify_add_watch(self, fd, path, mask):
        if mask != 2 or os.fsdecode(path) != str(self.world.root / "run/ilinux-cpu/request"):
            raise AssertionError("unexpected watch")
        if not os.path.exists(path):
            return -1
        self.world.watched = True
        return 1


class Osmod:
    """The os module as root sees it."""

    def __init__(self, world):
        self.world = world

    def __getattr__(self, name):
        return getattr(os, name)

    def geteuid(self):
        return 0

    def read(self, fd, size):
        data = os.read(fd, size)
        if self.world.pipe and fd == self.world.pipe[0]:
            self.world.pending = False
        return data

    def close(self, fd):
        if self.world.pipe and fd == self.world.pipe[0]:
            os.close(self.world.pipe[1])
            self.world.pipe, self.world.watched, self.world.pending = None, False, False
        os.close(fd)


class World:
    def __init__(self, source, temps=12, others=10, work=0.0, cpufreq=True, hwmon=True, record=True):
        self.root = Path(tempfile.mkdtemp(prefix="scratch-", dir=HERE))
        self.temps, self.others = temps, others
        self.events, self.cycles, self.log = [], [], []
        self.request_edits, self.pipe, self.watched, self.pending = 0, None, False, False
        self.opens, self.lists, self.hits, self.busy = [], [], [], False
        self.limit, self.record, self.serial = 10**9, record, 0
        self.clock = Clock(self, work)
        for folder in ("sys/class/hwmon", "sys/class/thermal", "sys/devices/system/cpu/cpufreq",
                       "run/ilinux-cpu", "run/eyelinux-cpu", "etc/ilinux", "proc",
                       "var/lib/eyelinux-response", "sys/class/power_supply/macsmc-ac",
                       "sys/class/backlight/apple-panel-bl"):
            (self.root / folder).mkdir(parents=True)
        self.put("proc/cmdline", "quiet\n")
        self.put("etc/ilinux/thermal.json", json.dumps(SETTINGS, indent=2) + "\n")
        self.put("var/lib/eyelinux-response/active", "1")
        self.put("sys/class/power_supply/macsmc-ac/online", "1\n")
        self.put("sys/class/backlight/apple-panel-bl/actual_brightness", "512\n")
        if cpufreq:
            self.add_cpufreq()
        if hwmon:
            self.add_all_hwmon()
        self.space = self.load(source)

    # Files

    def path(self, name):
        return self.root / name

    def put(self, name, text):
        self.path(name).write_text(text)

    def add_cpufreq(self):
        for policy, steps in STEPS.items():
            folder = self.path(f"sys/devices/system/cpu/cpufreq/policy{policy}")
            folder.mkdir()
            (folder / "scaling_available_frequencies").write_text(
                " ".join(str(s * 1000) for s in (300, *steps)) + " \n")
            (folder / "cpuinfo_max_freq").write_text(f"{steps[-1] * 1000}\n")
            (folder / "scaling_max_freq").write_text(f"{steps[-1] * 1000}\n")
            (folder / "scaling_min_freq").write_text("300000\n")

    def add_all_hwmon(self):
        for n in range(self.others):
            self.add_hwmon(n if n < 10 else n + 1, "other", {"temp1_input": "40000\n", "temp1_label": "x\n"})
        self.add_smc(10)

    def add_hwmon(self, n, name, files):
        self.serial += 1
        real = self.path(f"sys/devices/dev{self.serial}/hwmon{n}")
        real.mkdir(parents=True)
        (real / "power").mkdir()
        (real / "name").write_text(name + "\n")
        (real / "uevent").write_text("")
        for key, value in files.items():
            (real / key).write_text(value)
        self.path(f"sys/class/hwmon/hwmon{n}").symlink_to(real)
        return real

    def add_smc(self, n, fans=2):
        files = {}
        for i in range(1, self.temps + 1):
            files[f"temp{i}_input"] = "44000\n"
            files[f"temp{i}_label"] = "TCMb\n" if i == 7 else f"T{i:03d}\n"
        for i in range(1, fans + 1):
            files.update({f"fan{i}_input": "0\n", f"fan{i}_label": f"Fan {i}\n", f"fan{i}_min": "1350\n",
                          f"fan{i}_max": f"{5000 + 777 * i}\n", f"fan{i}_target": "0\n"})
        for i, label in enumerate(("Total System Power", "Heatpipe Power", "AC Input Power"), 1):
            files[f"power{i}_input"], files[f"power{i}_label"] = "9000000\n", label + "\n"
        files["in0_input"], files["in0_label"], files["thermal_pressure"] = "12000\n", "Battery Voltage\n", "0\n"
        self.smc = f"sys/class/hwmon/hwmon{n}"
        return self.add_hwmon(n, "macsmc_hwmon", files)

    def drop_hwmon(self, n):
        self.path(f"sys/class/hwmon/hwmon{n}").unlink(missing_ok=True)

    def die(self, value):
        self.put(self.smc + "/temp7_input", value if isinstance(value, str) else f"{int(value * 1000)}\n")

    def request(self, value, owner=None, light=None):
        """Write a request in place. owner: 'from' or 'pending' as the governor records it."""
        path = self.path("run/ilinux-cpu/request")
        path.write_text(f"{value}\n")
        stamp = int((self.clock.now + self.clock.offset) * 1e9)
        os.utime(path, ns=(stamp, stamp))
        if owner:
            record = {"from": [value, stamp] if owner == "from" else [1, 1],
                      "pending": value if owner == "pending" else None}
            self.put("run/eyelinux-cpu/owned", json.dumps(record))
        if light is not None:
            now = self.clock.clock_gettime(7)
            self.put("run/eyelinux-cpu/light-ok", json.dumps([value, now, now - light]))
        self.request_edits += 1
        if self.watched:
            os.write(self.pipe[1], b"x")
            self.pending = True

    # Program

    def load(self, source):
        source = QUOTED.sub(lambda m: f"{m[1]}{self.root}/{m[2]}/", source)
        if QUOTED.search(source):
            raise RuntimeError("a live path remains")
        space = {"__name__": "offline_copy"}
        exec(compile(source, "<offline copy>", "exec"), space)
        space["time"] = self.clock
        space["select"] = types.SimpleNamespace(select=self.clock.select)
        space["ctypes"] = types.SimpleNamespace(CDLL=lambda _: Libc(self))
        space["syslog"] = types.SimpleNamespace(openlog=lambda _: None, syslog=self.log.append)
        space["signal"] = types.SimpleNamespace(SIGTERM=real_signal.SIGTERM, signal=lambda *_: None)
        space["sys"] = types.SimpleNamespace(argv=["thermald"], stderr=sys.stderr)
        space["os"] = Osmod(self)
        return space

    def text(self, name):
        try:
            return self.path(name).read_bytes()
        except OSError as error:
            return type(error).__name__

    def hardware(self):
        values = [self.text(f"sys/devices/system/cpu/cpufreq/policy{p}/scaling_max_freq") for p in STEPS]
        try:
            devices = sorted(os.listdir(self.path("sys/class/hwmon")))
        except OSError:
            devices = ["closed"]
        for hw in devices:
            for i in (1, 2, 3):
                values.append(self.text(f"sys/class/hwmon/{hw}/fan{i}_target"))
        return values

    def end_cycle(self):
        global HOOK
        if self.record:
            HOOK = None
            state = self.text("run/ilinux-cpu/thermal.json")
            self.cycles.append({"now": round(self.clock.now, 6), "state": state, "hardware": self.hardware(),
                                "opens": self.opens, "log": list(self.log), "waits": list(self.clock.waits)})
            self.opens = []
            self.log.clear()
            self.clock.waits.clear()
        self.limit -= 1
        if self.limit <= 0:
            raise Stop
        if self.record:
            HOOK = self.hook

    def hook(self, event, path, args):
        if self.busy or not path.startswith(str(self.root)):
            return
        name = path[len(str(self.root)) + 1:]
        if event == "open":
            if len(self.opens) > 5000:
                raise AssertionError("a cycle never ends")
            self.opens.append((name.rstrip("/"), "write" if args[2] & os.O_ACCMODE else "read"))
            for hit in list(self.hits):  # change the machine just before the nth open of the replay
                hit[0] -= 1
                if hit[0] <= 0:
                    self.hits.remove(hit)
                    self.busy = True
                    try:
                        hit[1](self)
                    finally:
                        self.busy = False
        else:
            self.lists.append(name.rstrip("/"))

    def run(self, cycles, argv=()):
        """main() for a number of cycles. Returns how it ended."""
        global HOOK
        self.limit = cycles
        self.space["sys"].argv = ["thermald", *argv]
        if self.record:
            HOOK = self.hook
        try:
            end = ("returned", self.space["main"]())
        except Stop:
            end = ("stopped", None)
        except BaseException as error:
            end = (type(error).__name__, str(error).replace(str(self.root), ""))
        finally:
            HOOK = None
        self.final = {"end": end, "hardware": self.hardware(), "opens": self.opens, "log": list(self.log)}
        return end

    def result(self):
        text = str(self.root).encode()
        for cycle in self.cycles:
            if isinstance(cycle["state"], bytes):
                cycle["state"] = cycle["state"].replace(text, b"")
            cycle["log"] = [line.replace(str(self.root), "") for line in cycle["log"]]
        self.final["log"] = [line.replace(str(self.root), "") for line in self.final["log"]]
        return self.cycles, self.final

    def close(self):
        if self.pipe:
            for fd in self.pipe:
                os.close(fd)
            self.pipe = None
        if self.root.parent != HERE or not self.root.name.startswith("scratch-"):
            raise RuntimeError("refusing to remove an unexpected folder")
        for folder, _, _ in os.walk(self.root):
            os.chmod(folder, 0o700)
        shutil.rmtree(self.root)
