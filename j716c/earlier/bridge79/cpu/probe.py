#!/usr/bin/python3
"""Fast unprivileged read-only CPU and thermal snapshot for builds 58 and 79 on the J716c.

    python3 -IB summit/bridge79/cpu/probe.py [--expect auto|58|79]
            [--requester auto|active|masked|any] [--samples 1-3] [--pretty]

Prints one JSON object on stdout. Exit 0 pass, 1 regression, 2 unavailable.
Reads sysfs, /proc and /run files and runs one `systemctl show` (2 s timeout).
Writes nothing, opens no device node, makes no D-Bus call of its own and prints no
serial numbers, machine IDs, hostnames, PARTUUIDs, user names or home paths.
See PROBE.md for the field list and README.md for what each check means.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time

SCHEMA = "eyelinux.bridge79.cpu.probe/1"
BUDGET_S = 4.5
HERE = os.path.dirname(os.path.abspath(__file__))

MC_TABLE = [300000, 1344000, 1644000, 1992000, 2304000, 2652000, 2964000, 3240000, 3504000,
            3696000, 3876000, 4044000, 4176000, 4284000, 4308000, 4380000]
PC_TABLE = [300000, 1308000, 1620000, 1980000, 2292000, 2580000, 2880000, 3180000, 3432000,
            3648000, 3828000, 3984000, 4104000, 4188000, 4236000, 4284000, 4308000, 4332000,
            4428000, 4512000, 4608000]
POLICIES = {"policy0": ("0 1 2 3 4 5", 4380000, MC_TABLE),
            "policy6": ("6 7 8 9 10 11", 4380000, MC_TABLE),
            "policy12": ("12 13 14 15 16 17", 4608000, PC_TABLE)}
STOCK = {"policy0": 1992000, "policy6": 1992000, "policy12": 1980000}
BASE_KHZ = 2100000
STAGE_A_MAX_KHZ = 2964000  # candidate/eyelinux-cpu79.py ADMITTED: no light levels on 79
THERMAL_DEFAULTS = {"die_high_c": 106.0, "die_low_c": 102.0, "die_hard_c": 110.0, "raise_after_s": 3,
                    "hard_hold_s": 10, "safe_mhz": 2100, "floor_mhz": 1344, "fan_assist": True,
                    "fan_engage_c": 92.0, "fan_setpoint_c": 100.0, "fan_gain_rpm_per_c": 40.0,
                    "fan_rise_rpm_s": 300.0, "fan_fall_rpm_s": 50.0, "fan_release_c": 85.0,
                    "fan_release_s": 30}

# Exact kernel identities (evidence/identity.json). Build-ids come from /sys/kernel/notes
# and /sys/module/<m>/notes, both world-readable.
BUILDS = {
    "58": {"release": "7.3.0-1-58-ARCH",
           "version": "#1 SMP PREEMPT_DYNAMIC Thu, 10 Dec 2026 06:36:39 +0000",
           "kernel_build_id": "ba9748c3cb3342c723a8046ad1f0fdb7090ea4b0",
           "modules": {"apple_soc_cpufreq": "d7dfc66148bcfc39e0586560d157ffac505397ce",
                       "macsmc_hwmon": "dff91e4c1f1096247254e4733bdb69ae657fe0db"},
           "dt_cpu_zone": False},
    "79": {"release": "7.3.0-1-79-ARCH",
           "version": "#1 SMP PREEMPT_DYNAMIC Sat, 19 Dec 2026 17:10:09 +0000",
           "kernel_build_id": "2389aa22acac41230190e8051893809813dcfda4",
           "modules": {"apple_soc_cpufreq": "e5bbc27d0dc4618065ea3ce41e5535c117598932",
                       "macsmc_hwmon": "5013d1091ab30442bc354018726699962b1cb235"},
           "dt_cpu_zone": True},
}
# The 79 device tree zone (t6050-cpu-thermal.dtsi @eaa4888ea110) and its cooling devices.
DT_ZONE = {"type": "soc-die-thermal", "policy": "step_wise", "trip": ("passive", 100000, 20000),
           "cdevs": {"cpufreq-cpu0": 15, "cpufreq-cpu6": 15, "cpufreq-cpu12": 20}}
FILES = {  # installed 58 files; a mismatch means drift since this probe was written
    "/usr/local/lib/ilinux/thermald": "e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413",
    "/usr/local/bin/ilinux-cpu": "4e30c8d5a4fa25f48cf8137835c9be6683df750ce80735efcdfa0dc40e0908fe",
    "/etc/ilinux/thermal.json": "0580dc93d14dc9d41c6d57a3466e52fd76938fe09397889b4150ec0d5c8c4b6d",
    "/usr/local/lib/eyelinux-thermal-light.py": "4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae",
    "/usr/local/lib/eyelinux-cpu-cadence.py": "d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3",
    "/etc/systemd/system/eyelinux-cpu.service": "7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff",
    "/etc/systemd/system/eyelinux-cpu.service.d/90-eyelinux-cadence.conf": "e6541880eb60545245180b5eaad4b214cb31e610cdf7825089ea7ceaf9b262bc",
    "/etc/systemd/system/ilinux-thermald.service": "6c0df3f7aa8a6be16b89a4d37e09c10136dcde368e67d5a80ed27b4c566c9741",
    "/etc/systemd/system/ilinux-thermald.service.d/80-eyelinux-thermal.conf": "a302eeb9a96f1b876f9a830d877531800b2b0269d4b610a4c236a142e95e8cba",
    "/etc/systemd/system/ilinux-cpu-ceiling.service": "b784d5c82bbbe488190d3f3830c8021a97f0803104f18695746ad4c817b9cc6e",
}
UNITS = ("ilinux-thermald.service", "ilinux-cpu-ceiling.service", "eyelinux-cpu.service",
         "eyelinux-cpu79.service")
CMDLINE_WORDS = ("systemd.mask=eyelinux-cpu.service", "ilinux.cpu=full", "module_blacklist=apple_sep",
                 "panic=10", "watchdog.open_timeout=900", "idle=nop", "arm64.nowfxt")
CANDIDATE_PINS = os.path.join(HERE, "candidate", "PINS.json")
REQUESTER_PROGRAM = {"58": "/usr/local/lib/eyelinux-cpu-cadence.py",  # 90-eyelinux-cadence.conf
                     "79": "/usr/local/lib/eyelinux-cpu79.py"}        # candidate/eyelinux-cpu79.service


class Budget(Exception):
    pass


class Probe:
    def __init__(self, root="/", now=time.time, mono=time.monotonic, systemctl=None,
                 stat=os.stat, sleep=time.sleep):
        self.root = root
        self.now, self.mono = now, mono
        self.stat, self.sleep = stat, sleep  # replaced only by the fixture tests
        self.systemctl = systemctl
        self.checks = []
        self.unavailable = []

    # -- reading -------------------------------------------------------------------------
    def p(self, path):
        return path if self.root == "/" else os.path.join(self.root, path.lstrip("/"))

    def raw(self, path, limit=1 << 20):
        try:
            with open(self.p(path), "rb") as f:
                return f.read(limit)
        except OSError:
            return None

    def text(self, path):
        data = self.raw(path, 65536)
        return None if data is None else data.decode("utf-8", "replace").strip()

    def num(self, path):
        t = self.text(path)
        return int(t) if t is not None and re.fullmatch(r"-?\d+", t) else None

    def listdir(self, path):
        try:
            return sorted(os.listdir(self.p(path)))
        except OSError:
            return []

    def sha(self, path):
        data = self.raw(path, 8 << 20)
        return None if data is None else hashlib.sha256(data).hexdigest()

    def check(self, cid, status, value=None, expect=None, note=None):
        row = {"id": cid, "status": status}
        if value is not None:
            row["value"] = value
        if expect is not None:
            row["expect"] = expect
        if note:
            row["note"] = note
        self.checks.append(row)
        return status

    # -- identity ------------------------------------------------------------------------
    @staticmethod
    def gnu_build_id(blob):
        pos = 0
        while blob and pos + 12 <= len(blob):
            namesz, descsz, ntype = struct.unpack_from("<III", blob, pos)
            if namesz > 64 or descsz > 4096:
                return None
            pos += 12
            name = blob[pos:pos + namesz].rstrip(b"\0")
            pos += (namesz + 3) & ~3
            desc = blob[pos:pos + descsz]
            pos += (descsz + 3) & ~3
            if name == b"GNU" and ntype == 3:
                return desc.hex()
        return None

    def kernel(self):
        release = self.text("/proc/sys/kernel/osrelease")
        version = self.text("/proc/sys/kernel/version")
        build = next((b for b, v in BUILDS.items() if v["release"] == release), None)
        info = {"release": release, "build": build, "known": build is not None,
                "build_id": self.gnu_build_id(self.raw("/sys/kernel/notes", 4096)),
                "modules": {m: self.gnu_build_id(self.raw(f"/sys/module/{m}/notes/.note.gnu.build-id", 4096))
                            for m in ("apple_soc_cpufreq", "macsmc_hwmon")}}
        info["version_match"] = build is not None and version == BUILDS[build]["version"]
        return info

    # -- sections ------------------------------------------------------------------------
    def cpufreq(self):
        base = "/sys/devices/system/cpu/cpufreq"
        out = {"online": self.text("/sys/devices/system/cpu/online"), "policies": {}}
        for name in self.listdir(base):
            if not name.startswith("policy"):
                continue
            d = f"{base}/{name}"
            table = self.text(f"{d}/scaling_available_frequencies")
            out["policies"][name] = {
                "driver": self.text(f"{d}/scaling_driver"), "governor": self.text(f"{d}/scaling_governor"),
                "cpus": self.text(f"{d}/related_cpus"), "cpuinfo_min": self.num(f"{d}/cpuinfo_min_freq"),
                "cpuinfo_max": self.num(f"{d}/cpuinfo_max_freq"), "min": self.num(f"{d}/scaling_min_freq"),
                "max": self.num(f"{d}/scaling_max_freq"), "cur": self.num(f"{d}/scaling_cur_freq"),
                "table": [int(w) for w in table.split() if w.isdigit()] if table else None}
        return out

    def hwmon(self):
        out = {"present": False}
        for h in self.listdir("/sys/class/hwmon"):
            d = f"/sys/class/hwmon/{h}"
            if self.text(f"{d}/name") != "macsmc_hwmon":
                continue
            out = {"present": True, "die_channel": None, "die_c": None, "fans": [],
                   "power1_label": self.text(f"{d}/power1_label"),
                   "thermal_pressure_level": self.num(f"{d}/thermal_pressure_level"),
                   "thermal_pressure_present": os.path.exists(self.p(f"{d}/thermal_pressure_level"))}
            for f in self.listdir(d):
                if f.startswith("temp") and f.endswith("_label") and self.text(f"{d}/{f}") == "TCMb":
                    chan = f[:-len("_label")]
                    out["die_channel"] = chan
                    v = self.num(f"{d}/{chan}_input")
                    out["die_c"] = None if v is None else v / 1000
                    out["_die_path"] = f"{d}/{chan}_input"
            for f in self.listdir(d):
                m = re.fullmatch(r"(fan\d+)_input", f)
                if not m:
                    continue
                fan = m.group(1)
                try:
                    st = self.stat(self.p(f"{d}/{fan}_target"))
                    target_mode = {"root_owned": st.st_uid == 0, "owner_write": bool(st.st_mode & 0o200),
                                   "others_write": bool(st.st_mode & 0o002)}
                except OSError:
                    target_mode = None
                out["fans"].append({"name": fan, "rpm": self.num(f"{d}/{fan}_input"),
                                    "min": self.num(f"{d}/{fan}_min"), "max": self.num(f"{d}/{fan}_max"),
                                    "target_mode": target_mode})
            break
        return out

    def thermal(self):
        zones, cdevs = [], {}
        for c in self.listdir("/sys/class/thermal"):
            if c.startswith("cooling_device"):
                d = f"/sys/class/thermal/{c}"
                cdevs[c] = {"type": self.text(f"{d}/type"), "cur": self.num(f"{d}/cur_state"),
                            "max": self.num(f"{d}/max_state")}
        for z in self.listdir("/sys/class/thermal"):
            if not z.startswith("thermal_zone"):
                continue
            d = f"/sys/class/thermal/{z}"
            trips = []
            for i in range(8):
                ttype = self.text(f"{d}/trip_point_{i}_type")
                if ttype is None:
                    break
                trips.append([ttype, self.num(f"{d}/trip_point_{i}_temp"), self.num(f"{d}/trip_point_{i}_hyst")])
            bound = []
            for f in self.listdir(d):
                if re.fullmatch(r"cdev\d+", f):
                    try:
                        bound.append(os.path.basename(os.readlink(self.p(f"{d}/{f}"))))
                    except OSError:
                        pass
            temp = self.num(f"{d}/temp")
            zones.append({"zone": z, "type": self.text(f"{d}/type"), "policy": self.text(f"{d}/policy"),
                          "mode": self.text(f"{d}/mode"), "temp_c": None if temp is None else temp / 1000,
                          "trips": trips, "cdevs": sorted(cdevs.get(b, {}).get("type") or b for b in bound)})
        return {"zones": zones, "cooling_devices": sorted(cdevs.values(), key=lambda c: str(c["type"]))}

    def services(self):
        if self.systemctl is not None:
            out = self.systemctl
        else:
            try:
                out = subprocess.run(
                    ["/usr/bin/systemctl", "show", "--no-pager", "--no-ask-password", "-p",
                     "Id,LoadState,ActiveState,SubState,UnitFileState,NRestarts,Result,MainPID", *UNITS],
                    capture_output=True, text=True, timeout=2, check=False, cwd="/",
                    env={"PATH": "/usr/bin:/bin", "LANG": "C", "SYSTEMD_PAGER": "", "SYSTEMD_COLORS": "0"}
                    ).stdout  # stdin is inherited: no pipe to write and no /dev/null to open
            except (OSError, subprocess.SubprocessError):
                return None
        units, cur = {}, {}
        for line in out.splitlines() + [""]:
            if not line.strip():
                if cur.get("Id"):
                    units[cur["Id"]] = cur
                cur = {}
                continue
            k, _, v = line.partition("=")
            cur[k] = v
        result = {}
        for u in UNITS:
            s = units.get(u, {})
            pid = s.get("MainPID", "0")
            program = None
            if pid.isdigit() and pid != "0":
                cmd = self.raw(f"/proc/{pid}/cmdline", 4096)
                if cmd:
                    words = [w.decode("utf-8", "replace") for w in cmd.split(b"\0") if w]
                    program = next((w for w in words if w.startswith("/usr/local/")), words[0] if words else None)
            result[u] = {"load": s.get("LoadState"), "active": s.get("ActiveState"), "sub": s.get("SubState"),
                         "enabled": s.get("UnitFileState") or None, "restarts": s.get("NRestarts"),
                         "result": s.get("Result"), "program": program}
        return result

    def state_file(self, path):
        data = self.raw(path, 65536)
        if data is None:
            return None
        try:
            return json.loads(data)
        except ValueError:
            return {"invalid": True}

    # -- evaluation ----------------------------------------------------------------------
    def run(self, expect="auto", requester="auto", samples=2, deadline=None):
        t0 = self.mono()
        doc = {"schema": SCHEMA}
        k = self.kernel()
        doc["kernel"] = {key: k[key] for key in ("release", "build", "known", "version_match")}
        compat = (self.raw("/proc/device-tree/compatible", 4096) or b"").split(b"\0")
        board = b"apple,j716c" in compat
        doc["board_j716c"] = board
        build = k["build"] if expect == "auto" else expect
        doc["expect"] = {"build": build, "requester": requester}
        if not board:
            self.unavailable.append("not a J716c")
        if k["build"] is None:
            self.unavailable.append(f"kernel release {k['release']!r} has no profile")
        if self.unavailable:
            return self.finish(doc, t0)
        if build != k["build"]:
            self.check("kernel.build", "fail", k["build"], build, "running build differs from --expect")
        prof = BUILDS[k["build"]]
        ident_ok = (k["version_match"] and k["build_id"] == prof["kernel_build_id"])
        self.check("kernel.identity", "pass" if ident_ok else "fail",
                   {"version_match": k["version_match"], "build_id": k["build_id"]},
                   prof["kernel_build_id"], None if ident_ok else "same release string, different kernel build")
        mods = {m: k["modules"][m] for m in prof["modules"]}
        self.check("kernel.modules", "pass" if mods == prof["modules"] else "fail", mods, prof["modules"])

        flags_raw = (self.text("/proc/cmdline") or "").split()
        doc["cmdline_flags"] = {w: w in flags_raw for w in CMDLINE_WORDS}
        up = self.text("/proc/uptime")
        uptime = float(up.split()[0]) if up else None
        doc["uptime_s"] = None if uptime is None else round(uptime, 1)

        cf = self.cpufreq()
        doc["cpufreq"] = cf
        if not cf["policies"]:
            self.check("cpufreq.present", "fail", 0, 3, "no CPU frequency policies")
        else:
            self.eval_cpufreq(cf)
        hw = self.hwmon()
        if not hw["present"] or hw.get("die_c") is None:
            self.check("hwmon.die_sensor", "fail", hw.get("die_c"), "TCMb on macsmc_hwmon",
                       "SoC hotspot sensor missing or unreadable")
        services = self.services()
        doc["services"] = services
        first = self.state_file("/run/ilinux-cpu/thermal.json")
        first_t = self.mono()
        later, die_samples = first, [hw.get("die_c")]
        for _ in range(max(0, samples - 1)):
            if deadline is not None and self.mono() + 1.3 > deadline:
                break
            self.sleep(max(0.0, 1.1 - (self.mono() - first_t)))
            later = self.state_file("/run/ilinux-cpu/thermal.json")
            if hw.get("_die_path"):
                v = self.num(hw["_die_path"])
                die_samples.append(None if v is None else v / 1000)
        th = self.thermal()
        doc["thermal"] = th
        doc["hwmon"] = {key: v for key, v in hw.items() if not key.startswith("_")}
        doc["hwmon"]["die_samples_c"] = die_samples
        self.eval_hwmon(hw, prof)
        self.eval_manager(first, later, samples, hw, prof)
        throttled = self.eval_kernel_thermal(th, hw, prof, uptime)
        self.eval_ceiling(*self.coherent_ceiling(), hw, uptime, throttled)
        self.eval_services(services, k["build"], requester)
        self.eval_files(doc)
        doc["runtime"] = {"thermal_state": self.summary(later),
                          "requester_status": self.state_file("/run/eyelinux-cpu/status"),
                          "requester79_status": self.state_file("/run/eyelinux-cpu79/status"),
                          "ac_online": self.num("/sys/class/power_supply/macsmc-ac/online"),
                          "panel_brightness": self.num("/sys/class/backlight/apple-panel-bl/actual_brightness"),
                          "platform_profile": next((self.text(f"/sys/class/platform-profile/{p}/profile")
                                                   for p in self.listdir("/sys/class/platform-profile")), None)}
        doc["untested"] = self.untested(k["build"])
        return self.finish(doc, t0)

    def summary(self, s):
        if not isinstance(s, dict) or s.get("invalid"):
            return s
        return {"age_s": None if s.get("t") is None else round(self.now() - s["t"], 2),
                "die_c": s.get("die_c"), "cap_khz": s.get("cap_khz"), "requested_khz": s.get("requested_khz"),
                "fans_rpm": s.get("fans_rpm"), "fan_assist": (s.get("fan_assist") or {}).get("status"),
                "events": s.get("events"), "config_default": s.get("config") == THERMAL_DEFAULTS}

    def eval_cpufreq(self, cf):
        pols = cf["policies"]
        layout = {n: (p["cpus"], p["cpuinfo_max"]) for n, p in pols.items()}
        want = {n: (v[0], v[1]) for n, v in POLICIES.items()}
        self.check("cpufreq.layout", "pass" if layout == want and cf["online"] == "0-17" else "fail",
                   {"online": cf["online"], "policies": sorted(pols)}, {"online": "0-17", "policies": sorted(POLICIES)})
        drv = {n: (p["driver"], p["governor"]) for n, p in pols.items()}
        self.check("cpufreq.driver", "pass" if all(v == ("apple-cpufreq", "schedutil") for v in drv.values())
                   else "fail", sorted(set(drv.values())), [["apple-cpufreq", "schedutil"]])
        tables = all(pols.get(n, {}).get("table") == v[2] and pols[n]["cpuinfo_min"] == 300000
                     for n, v in POLICIES.items())
        self.check("cpufreq.tables", "pass" if tables else "fail", None, "58 OPP tables (unchanged in 79 DT)")
        mins = {n: p["min"] for n, p in pols.items()}
        pinned = any((m or 0) >= 1308000 for m in mins.values())
        self.check("cpufreq.min", "warn" if pinned else "pass", mins, 300000,
                   "a minimum frequency request is active (another tool pins the clusters)" if pinned else None)

    def eval_hwmon(self, hw, prof):
        if not hw["present"]:
            return
        die = hw.get("die_c")
        if die is not None:
            self.check("hwmon.die_sensor", "pass" if 1 < die < 110 else "fail", die, "1..110 C")
        fans = hw["fans"]
        ok = (len(fans) == 2 and all(f["target_mode"] and f["target_mode"]["root_owned"] and
                                     f["target_mode"]["owner_write"] and not f["target_mode"]["others_write"]
                                     and (f["min"] or 0) > 0 and (f["max"] or 0) > (f["min"] or 0) for f in fans))
        self.check("hwmon.fans", "pass" if ok else "fail", len(fans), "2 root-settable fans with a range")
        self.check("hwmon.power_label", "pass" if hw["power1_label"] == "Total System Power" else "fail",
                   hw["power1_label"], "Total System Power", "the requester's power budget reads power1")
        if prof["dt_cpu_zone"]:
            lvl, present = hw["thermal_pressure_level"], hw["thermal_pressure_present"]
            if not present or lvl is None:
                # The 79 DT names the mTPL key; the candidate reads it before every raise.
                self.check("hwmon.thermal_pressure", "fail", lvl, "readable integer",
                           "missing or unreadable: the 79 candidate would hold stock permanently")
            else:
                self.check("hwmon.thermal_pressure", "untested" if lvl == 0 else "warn", lvl, 0,
                           "mTPL semantics unqualified; nonzero is treated as pressure by the candidate")
        elif hw["thermal_pressure_present"]:
            self.check("hwmon.thermal_pressure", "fail", hw["thermal_pressure_level"], "absent on 58")

    def eval_manager(self, first, later, samples, hw, prof):
        if not isinstance(later, dict) or later.get("invalid"):
            self.check("thermal.manager_state", "fail", None, "/run/ilinux-cpu/thermal.json", "missing or invalid")
            return
        age = self.now() - later.get("t", 0)
        self.check("thermal.manager_fresh", "pass" if -0.5 < age < 3 else "fail", round(age, 2), "< 3 s")
        if samples > 1 and isinstance(first, dict) and not first.get("invalid"):
            alive = later.get("t", 0) > first.get("t", 0)
            self.check("thermal.manager_alive", "pass" if alive else "fail", alive, True,
                       "state did not advance between samples" if not alive else None)
        cfg = later.get("config")
        self.check("thermal.config", "pass" if cfg == THERMAL_DEFAULTS else "fail",
                   None if cfg == THERMAL_DEFAULTS else cfg, "vendor defaults")
        ev = later.get("events") or {}
        bad = {k: ev[k] for k in ("hard", "sensor-lost") if ev.get(k)}
        down = ev.get("down", 0)
        self.check("thermal.events", "fail" if bad else ("warn" if down else "pass"), ev, "no hard/sensor-lost")
        fa = (later.get("fan_assist") or {}).get("status")
        self.check("thermal.fan_assist", "pass" if fa in ("idle", "engaged") else "fail", fa, "idle|engaged")
        cap, req = later.get("cap_khz"), later.get("requested_khz")
        if prof["dt_cpu_zone"] and isinstance(req, int):
            own = self.state_file("/run/eyelinux-cpu79/status")
            own_req = own.get("request_khz") if isinstance(own, dict) else None
            if isinstance(own_req, int) and own_req > STAGE_A_MAX_KHZ:
                self.check("thermal.stage_a_request", "fail", own_req, f"<= {STAGE_A_MAX_KHZ}",
                           "eyelinux-cpu79 requested a light level")
            else:
                self.check("thermal.stage_a_request", "pass" if req <= STAGE_A_MAX_KHZ else "warn", req,
                           f"<= {STAGE_A_MAX_KHZ}", None if req <= STAGE_A_MAX_KHZ else
                           "external request above the stage A ceiling (not from eyelinux-cpu79)")
        self.check("thermal.cap_le_request", "pass" if isinstance(cap, int) and isinstance(req, int) and cap <= max(req, 1992000)
                   else "fail", [cap, req])
        die, mgr = hw.get("die_c"), later.get("die_c")
        if die is not None and isinstance(mgr, (int, float)):
            drift = round(abs(die - mgr), 2)
            self.check("thermal.drift_manager", "pass" if drift <= 3 else "fail", drift, "<= 3 C",
                       "direct TCMb read vs thermal manager reading")

    def eval_kernel_thermal(self, th, hw, prof, uptime):
        """Checks the kernel thermal layer; returns True when CPU cooling is active and explained."""
        zones = {z["type"]: z for z in th["zones"]}
        cpu_cdevs = [c for c in th["cooling_devices"] if str(c["type"]).startswith("cpufreq-")]
        die = hw.get("die_c")
        soc = zones.get("macsmc_soc_die")
        if not prof["dt_cpu_zone"]:
            ok = DT_ZONE["type"] not in zones and not cpu_cdevs
            self.check("kernel_thermal.layer", "pass" if ok else "fail",
                       {"zones": sorted(zones), "cpu_cooling_devices": len(cpu_cdevs)},
                       "no DT CPU zone, no CPU cooling devices (58)")
            if soc:
                self.check("kernel_thermal.soc_die_zone", "pass" if not soc["trips"] else "fail",
                           soc["trips"], "no trips on 58")
            return False
        z = zones.get(DT_ZONE["type"])
        if z is None:
            self.check("kernel_thermal.layer", "fail", sorted(zones), DT_ZONE["type"])
            return False
        trip_ok = bool(z["trips"]) and tuple(z["trips"][0]) == DT_ZONE["trip"]
        cd = {c["type"]: c["max"] for c in cpu_cdevs}
        ok = (z["policy"] == DT_ZONE["policy"] and z["mode"] == "enabled" and trip_ok and
              cd == DT_ZONE["cdevs"] and sorted(z["cdevs"]) == sorted(DT_ZONE["cdevs"]))
        self.check("kernel_thermal.layer", "pass" if ok else "fail",
                   {"policy": z["policy"], "mode": z["mode"], "trips": z["trips"], "cdevs": cd,
                    "bound": z["cdevs"]},
                   {"policy": "step_wise", "trip": list(DT_ZONE["trip"]), "cdevs": DT_ZONE["cdevs"]})
        states = {c["type"]: c["cur"] for c in cpu_cdevs}
        throttled = any((s or 0) > 0 for s in states.values())
        status = "pass" if not throttled else ("warn" if die is not None and die >= 80 else "fail")
        self.check("kernel_thermal.cpu_throttle", status, states, 0,
                   None if not throttled else "kernel CPU cooling active" +
                   ("" if status == "warn" else " below 80 C: stuck or unexplained"))
        if z["temp_c"] is not None and die is not None:
            drift = round(abs(z["temp_c"] - die), 2)
            self.check("kernel_thermal.drift_zone", "pass" if drift <= 2 else "fail", drift, "<= 2 C",
                       "kernel zone temperature vs direct TCMb read")
        if soc:
            want = [["passive", 100000, 0], ["hot", 110000, 0]]
            got = [[t[0], t[1], t[2] or 0] for t in soc["trips"]]
            self.check("kernel_thermal.soc_die_zone", "pass" if got == want else "fail", soc["trips"], want)
        return status == "warn"

    @staticmethod
    def expected_max(cap):
        """What the thermal manager's apply() writes for @cap on each policy."""
        return {n: max([f for f in POLICIES[n][2] + [POLICIES[n][1]] if f <= cap] or [POLICIES[n][2][0]])
                for n in POLICIES}

    def coherent_ceiling(self, attempts=4):
        """Read state, ceilings, state; retry when the manager moved in between.

        The manager writes its state after applying a cap, so a mismatch seen with the
        same cap on both sides of the read, several times over, is a real kernel limit.
        """
        base = "/sys/devices/system/cpu/cpufreq"
        state = actual = None
        for i in range(attempts):
            s1 = self.state_file("/run/ilinux-cpu/thermal.json")
            actual = {n: self.num(f"{base}/{n}/scaling_max_freq") for n in POLICIES}
            state = self.state_file("/run/ilinux-cpu/thermal.json")
            if not (isinstance(s1, dict) and isinstance(state, dict)):
                break
            if s1.get("cap_khz") == state.get("cap_khz") and isinstance(state.get("cap_khz"), int) and \
                    actual == self.expected_max(state["cap_khz"]):
                break
            if i + 1 < attempts:
                self.sleep(0.06)
        return actual, state

    def eval_ceiling(self, actual, state, hw, uptime, cooling):
        if not actual or not isinstance(state, dict) or not isinstance(state.get("cap_khz"), int):
            return
        cap = state["cap_khz"]
        expected = self.expected_max(cap)
        low = {n: actual[n] for n in POLICIES if actual[n] is not None and actual[n] < expected[n]}
        high = {n: actual[n] for n in POLICIES if actual[n] is None or actual[n] > expected[n]}
        die = hw.get("die_c")
        if high:
            self.check("cpufreq.ceiling", "fail", actual, expected, "a cluster is above the thermal manager's cap")
        elif low:
            settling = uptime is not None and uptime < 35
            # The 79 zone keeps cooling down to 80 C after a 100 C crossing (hysteresis 20 C).
            hot = die is not None and (die >= 90 or (cooling and die >= 80))
            note = ("PMP fast-die fallback window after boot" if settling else
                    "kernel limit while hot (fast-die or CPU cooling hysteresis)" if hot else
                    "kernel limit below the cap at a cool die: PMP fallback or cooling stuck")
            self.check("cpufreq.ceiling", "warn" if settling or hot else "fail", actual, expected, note)
        else:
            self.check("cpufreq.ceiling", "pass", actual, expected)
        if state.get("requested_khz") == BASE_KHZ and cap == 1992000:
            ok = actual == STOCK
            self.check("cpufreq.stock_ceiling", "pass" if ok else ("warn" if low else "fail"), actual, STOCK)

    def eval_services(self, svc, build, requester):
        if svc is None:
            self.check("services.query", "fail", None, "systemctl show", "service manager query failed")
            return
        for u in ("ilinux-thermald.service", "ilinux-cpu-ceiling.service"):
            s = svc[u]
            self.check(f"services.{u}", "pass" if (s["load"], s["active"]) == ("loaded", "active") else "fail",
                       [s["load"], s["active"], s["sub"]], ["loaded", "active"])
        prog = svc["ilinux-thermald.service"]["program"]
        want_prog = "/usr/local/lib/eyelinux-thermal-light.py" if build == "58" else "/usr/local/lib/ilinux/thermald"
        self.check("services.thermal_program", "pass" if prog == want_prog else "fail", prog, want_prog,
                   "79 must run the vendor manager (wrapper's exact-build fallback)" if build == "79" else None)
        mode = requester
        if mode == "auto":
            mode = "active" if build == "58" else "masked"
        s = svc["eyelinux-cpu.service"]
        if mode != "any":
            if mode == "masked":
                ok = s["load"] == "masked" and s["active"] in ("inactive", "failed")
                cand = svc["eyelinux-cpu79.service"]
                self.check("services.eyelinux-cpu79.service",
                           "pass" if cand["load"] in ("not-found", None) else "warn",
                           [cand["load"], cand["active"]], "not installed (current plan)")
            else:
                unit = "eyelinux-cpu.service" if build == "58" else "eyelinux-cpu79.service"
                if build == "79":
                    old = svc["eyelinux-cpu.service"]
                    self.check("services.requester58_off",
                               "pass" if old["active"] in ("inactive", "failed", None) else "fail",
                               [old["load"], old["active"]], "inactive", "one requester at a time")
                s = svc[unit]
                ok = (s["load"], s["active"], s["sub"]) == ("loaded", "active", "running") and s["restarts"] in ("0", None)
                want = REQUESTER_PROGRAM[build]
                self.check("services.requester_program", "pass" if s["program"] == want else "fail",
                           s["program"], want, None if s["program"] == want else "another drop-in or program runs")
            self.check("services.requester", "pass" if ok else "fail",
                       [s["load"], s["active"], s["sub"], s["restarts"]], mode)

    def eval_files(self, doc):
        got = {path: self.sha(path) for path in FILES}
        drift = sorted(p for p, h in got.items() if h != FILES[p])
        self.check("files.identity", "pass" if not drift else "fail", drift or None, "installed 58 hashes")
        pins = None
        try:
            with open(CANDIDATE_PINS, "rb") as f:
                pins = json.load(f)
        except (OSError, ValueError):
            pass
        if pins:
            inst = {p: self.sha(p) for p in pins.get("installed_paths", {})}
            present = {p: h for p, h in inst.items() if h is not None}
            if present:
                bad = sorted(p for p, h in present.items() if h != pins["installed_paths"][p])
                self.check("files.candidate", "pass" if not bad else "fail", bad or sorted(present),
                           "staged candidate hashes")

    def untested(self, build):
        notes = ["Fan assist above 92 C, thermal manager down/hard steps and sensor-lost paths are only simulated"]
        if build == "79":
            notes += ["79 kernel CPU zone (step_wise, passive 100 C) has never throttled on hardware",
                      "79 PMP fast-die limit under load never observed; only the boot fallback (1344/1308 MHz) was logged",
                      "79 stock ceiling after the PMP starts (1992/1992/1980 MHz) is inferred, not recorded",
                      "mTPL thermal_pressure_level semantics unknown",
                      "79 requester candidate (eyelinux-cpu79) has never run on hardware"]
        return notes

    def finish(self, doc, t0):
        statuses = [c["status"] for c in self.checks]
        if self.unavailable:
            verdict, code = "unavailable", 2
            doc["unavailable"] = self.unavailable
        elif "fail" in statuses:
            verdict, code = "regression", 1
        else:
            verdict, code = "pass", 0
        doc["verdict"], doc["exit"] = verdict, code
        doc["checks"] = self.checks
        doc["counts"] = {s: statuses.count(s) for s in ("pass", "fail", "warn", "untested", "skip")}
        doc["elapsed_ms"] = int((self.mono() - t0) * 1000)
        return doc, code


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--expect", choices=("auto", "58", "79"), default="auto")
    a.add_argument("--requester", choices=("auto", "active", "masked", "any"), default="auto")
    a.add_argument("--samples", type=int, choices=(1, 2, 3), default=2)
    a.add_argument("--pretty", action="store_true")
    a.add_argument("--root", default="/", help=argparse.SUPPRESS)          # fixtures (tests only)
    a.add_argument("--systemctl-file", default=None, help=argparse.SUPPRESS)  # fixtures (tests only)
    args = a.parse_args(argv)
    start = time.monotonic()

    def expired(*_):
        raise Budget()

    probe = Probe(root=args.root)
    signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, BUDGET_S)
        if args.systemctl_file:
            with open(args.systemctl_file, "rb") as f:
                probe.systemctl = f.read().decode("utf-8", "replace")
        doc, code = probe.run(args.expect, args.requester, args.samples, deadline=start + BUDGET_S - 0.5)
    except Budget:
        probe.unavailable.append(f"time budget {BUDGET_S} s exceeded")
        doc, code = probe.finish({"schema": SCHEMA}, start)
    except Exception as exc:  # never a traceback on stdout; the verdict says unavailable
        probe.unavailable.append(f"internal error: {type(exc).__name__}")
        doc, code = probe.finish({"schema": SCHEMA}, start)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    sys.stdout.write(json.dumps(doc, indent=1 if args.pretty else None, sort_keys=True) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
