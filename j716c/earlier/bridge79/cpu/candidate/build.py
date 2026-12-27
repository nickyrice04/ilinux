#!/usr/bin/python3
"""Build the staged 79 CPU requester (stage A) from the installed, pinned 58 requester.

    python3 -IB summit/bridge79/cpu/candidate/build.py          # write outputs, print pins
    python3 -IB summit/bridge79/cpu/candidate/build.py --check  # rebuild and compare, write nothing

Inputs (read-only): /usr/local/lib/eyelinux-cpu-cadence.py and /etc/systemd/system/eyelinux-cpu.service,
both pinned by SHA-256. Every substitution must match exactly once. Outputs in this folder:
eyelinux-cpu79.py, eyelinux-cpu79.service, requester79.diff, unit79.diff, PINS.json.

Stage A changes only the requester, as a separate unit that runs on the exact 79 build. The
thermal service is untouched: on 79 its wrapper already hands over to the vendor manager.
"""
import difflib
import hashlib
import json
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
SRC = Path("/usr/local/lib/eyelinux-cpu-cadence.py")
SRC_SHA = "d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3"
UNIT = Path("/etc/systemd/system/eyelinux-cpu.service")
UNIT_SHA = "7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff"
TARGET = "/usr/local/lib/eyelinux-cpu79.py"
TARGET_UNIT = "/etc/systemd/system/eyelinux-cpu79.service"
IDENTITY = json.loads((D.parent / "evidence" / "identity.json").read_text())["79"]


def sub(text, old, new):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"substitution matched {n} times: {old[:70]!r}")
    return text.replace(old, new)


KERNEL79 = '''
# Build 79 port (summit/bridge79/cpu, stage A). Exact identity of the one 79 build that was
# booted on this board, from /sys/kernel/notes and the loaded drivers' GNU build-ids.
K79 = {'release': %(release)r,
       'version': %(version)r,
       'kernel': %(kernel)r,
       'modules': {'apple_soc_cpufreq': %(cpufreq)r,
                   'macsmc_hwmon': %(hwmon)r}}
THERMAL = Path('/sys/class/thermal')
# 79's device tree CPU zone (t6050-cpu-thermal.dtsi @eaa4888ea110): one passive trip at 100 C,
# 20 C hysteresis, step_wise, bound to the three cluster cooling devices (max states = OPPs - 1).
CDEVS = {'cpufreq-cpu0': 15, 'cpufreq-cpu6': 15, 'cpufreq-cpu12': 20}

def gnu_id(blob):
    pos = 0
    while pos+12 <= len(blob):
        namesz, descsz, kind = (int.from_bytes(blob[pos+i:pos+i+4],'little') for i in (0,4,8))
        check(namesz<=64 and descsz<=4096, 'invalid note')
        pos += 12
        name = blob[pos:pos+namesz].rstrip(b'\\0')
        pos += (namesz+3) & ~3
        desc = blob[pos:pos+descsz]
        pos += (descsz+3) & ~3
        if name==b'GNU' and kind==3:
            return desc.hex()
    return None

def identity79():
    u = os.uname()
    check(u.release==K79['release'] and u.version==K79['version'] and
          gnu_id(Path('/sys/kernel/notes').read_bytes())==K79['kernel'] and
          all(gnu_id(Path(f'/sys/module/{m}/notes/.note.gnu.build-id').read_bytes())==b
              for m,b in K79['modules'].items()), 'different kernel build')

def kernel_zone():
    """The CPU zone and its cooling devices, exactly as qualified offline."""
    zones = [z for z in THERMAL.glob('thermal_zone*') if (z/'type').read_text().strip()=='soc-die-thermal']
    check(len(zones)==1, 'kernel CPU zone missing')
    z, = zones
    check((z/'policy').read_text().strip()=='step_wise' and (z/'mode').read_text().strip()=='enabled' and
          (z/'trip_point_0_type').read_text().strip()=='passive' and
          int((z/'trip_point_0_temp').read_text())==100000 and
          int((z/'trip_point_0_hyst').read_text())==20000 and
          not (z/'trip_point_1_type').exists(), 'kernel CPU zone changed')
    # cdevN links only: sysfs also has cdevN_trip_point and cdevN_weight beside them.
    devs = [THERMAL/os.readlink(c).split('/')[-1] for c in z.glob('cdev*') if c.name[4:].isdigit()]
    check({(d/'type').read_text().strip(): int((d/'max_state').read_text()) for d in devs}==CDEVS and
          len(devs)==3, 'kernel CPU cooling changed')
    return z, tuple(devs)

def kernel_quiet(devs, hot):
    """False while the kernel throttles a cluster or the SMC reports thermal pressure."""
    if any(int((d/'cur_state').read_bytes())!=0 for d in devs):
        return False
    # mTPL: present on 79 (apple,thermal-pressure-key). Unknown scale, so only 0 admits a raise.
    return int((hot.parent/'thermal_pressure_level').read_bytes())==0

def kernel_limited(cap):
    """True while any cluster's effective ceiling is below what the manager applied for cap:
    a kernel frequency limit (PMP fast-die fallback or effort, CPU cooling, low-power profile)."""
    for p in POL:
        offered = {int(w) for w in (p/'scaling_available_frequencies').read_text().split()}
        offered.add(int((p/'cpuinfo_max_freq').read_text()))
        chosen = max([f for f in offered if f<=cap] or [min(offered)])
        if int((p/'scaling_max_freq').read_bytes())<chosen:
            return True
    return False

def zone_drift(zone, raw):
    """Fail closed when the kernel zone and the hwmon channel disagree on the same SMC key."""
    check(abs(int((zone/'temp').read_bytes())/1000-raw)<=2, 'die sensors disagree')

'''


def requester():
    data = SRC.read_bytes()
    if hashlib.sha256(data).hexdigest() != SRC_SHA:
        raise SystemExit(f"{SRC} changed; refusing to build from an unreviewed base")
    t = data.decode()
    t = sub(t, '"""Load-aware J716c CPU requests. The iLinux thermal manager alone owns the hardware."""',
            '"""Load-aware J716c CPU requests. The iLinux thermal manager alone owns the hardware.\n\n'
            'Build 79 port, stage A (summit/bridge79/cpu): exact 79 identity, the kernel CPU zone,\n'
            'fast-die limit, sensor agreement and thermal pressure as extra gates, and no request\n'
            'above 2964 MHz because 79 runs the vendor thermal manager without the receipt gate."""')
    t = sub(t, "ADMITTED = frozenset((1344, 1644, BASE, 2304, 2652, 2964, 3240, 3696, 4044, 4308, 4608))",
            "# Stage A: the single-thread levels (3240 and up) need the thermal wrapper's receipt gate,\n"
            "# which does not run on 79. They are not admitted at all.\n"
            "ADMITTED = frozenset((1344, 1644, BASE, 2304, 2652, 2964))")
    t = sub(t, "RUNTIME = Path('/run/eyelinux-cpu')", "RUNTIME = Path('/run/eyelinux-cpu79')")
    t = sub(t, "def check(ok, msg):\n    if not ok:\n        raise RuntimeError(msg)\n",
            "def check(ok, msg):\n    if not ok:\n        raise RuntimeError(msg)\n" +
            KERNEL79 % {"release": IDENTITY["release"], "version": IDENTITY["version"],
                        "kernel": IDENTITY["kernel_build_id"],
                        "cpufreq": IDENTITY["modules_on_disk"]["apple_soc_cpufreq"],
                        "hwmon": IDENTITY["modules_on_disk"]["macsmc_hwmon"]})
    t = sub(t, "    check(os.uname().release=='7.3.0-1-58-ARCH' and\n",
            "    identity79()\n    kernel_zone()\n    check(")
    t = sub(t, "        self.light = Light()\n",
            "        self.light = Light()\n        self.zone, self.cdevs = kernel_zone()\n")
    t = sub(t, "                  all((p/'scaling_governor').read_text().strip()=='schedutil' for p in POL),\n"
               "                  'CPU policy changed')\n",
            "                  all((p/'scaling_governor').read_text().strip()=='schedutil' for p in POL),\n"
               "                  'CPU policy changed')\n"
            "            self.zone, self.cdevs = kernel_zone()\n")
    t = sub(t, "        temperature = health(s,time.time())\n",
            "        temperature = health(s,time.time())\n"
            "        if not kernel_quiet(self.cdevs,self.hot):\n"
            "            # Like a 76 C reading: hold for 6 s and until the die is back at 61 C.\n"
            "            self.cooling = True\n"
            "            self.until = now+6\n"
            "            return self.normal('kernel cooling or pressure')\n")
    t = sub(t, "            raw = int(self.hot.read_bytes())/1000\n            check(1<raw<100,'hotspot invalid')\n"
               "            if max(temperature,raw)>=76:\n",
            "            raw = int(self.hot.read_bytes())/1000\n            check(1<raw<100,'hotspot invalid')\n"
            "            zone_drift(self.zone,raw)\n"
            "            if kernel_limited(s['cap_khz']):\n"
            "                self.until = now+4\n"
            "                return self.normal('kernel limit')\n"
            "            if max(temperature,raw)>=76:\n")
    t = sub(t, "            if target==2964 and code==b'H':\n"
               "                target=self.light.limit(CLOCK(),self.policy,target,code,busy,top,max(temperature,raw),self.hot)\n",
            "            # Stage A: no single-thread level above 2964 (see ADMITTED).\n")
    compile(t, TARGET, "exec")
    return t.encode()


def unit():
    data = UNIT.read_bytes()
    if hashlib.sha256(data).hexdigest() != UNIT_SHA:
        raise SystemExit(f"{UNIT} changed; refusing to build from an unreviewed base")
    t = data.decode()
    t = sub(t, "Description=Load-aware CPU requests for iLinux on J716c\n",
            "Description=Load-aware CPU requests for iLinux on J716c (build 79, stage A)\n"
            # Exact match (the implied glob operator with no wildcard). No Conflicts=: systemd
            # resolves a conflict between two wanted jobs by stopping the conflicted unit before
            # conditions are checked, so an enabled 79 unit would stop the 58 requester on 58.
            # Exclusion comes from each program's exact identity check instead.
            "ConditionKernelVersion=7.3.0-1-79-ARCH\n")
    t = sub(t, "ExecStart=/usr/bin/python3 -I -S -B /usr/local/lib/eyelinux-cpu.py --service\n"
               "ExecStopPost=/usr/bin/python3 -I -S -B /usr/local/lib/eyelinux-cpu.py --restore\n",
            f"ExecStart=/usr/bin/python3 -I -S -B {TARGET} --service\n"
            f"ExecStopPost=/usr/bin/python3 -I -S -B {TARGET} --restore\n")
    t = sub(t, "RuntimeDirectory=eyelinux-cpu\n", "RuntimeDirectory=eyelinux-cpu79\n")
    return t.encode()


def outputs():
    req, svc = requester(), unit()
    diff_r = "".join(difflib.unified_diff(SRC.read_text().splitlines(True), req.decode().splitlines(True),
                                          fromfile=str(SRC), tofile=TARGET))
    diff_u = "".join(difflib.unified_diff(UNIT.read_text().splitlines(True), svc.decode().splitlines(True),
                                          fromfile=str(UNIT), tofile=TARGET_UNIT))
    pins = {"base": {str(SRC): SRC_SHA, str(UNIT): UNIT_SHA},
            "installed_paths": {TARGET: hashlib.sha256(req).hexdigest(),
                                TARGET_UNIT: hashlib.sha256(svc).hexdigest()},
            "stage": "A: requester only; thermal service unchanged (vendor manager on 79)"}
    return {"eyelinux-cpu79.py": req, "eyelinux-cpu79.service": svc,
            "requester79.diff": diff_r.encode(), "unit79.diff": diff_u.encode(),
            "PINS.json": (json.dumps(pins, indent=1, sort_keys=True) + "\n").encode()}


def main(argv):
    out = outputs()
    if argv[1:] == ["--check"]:
        bad = [n for n, data in out.items() if (D / n).read_bytes() != data]
        print("candidate outputs match" if not bad else f"differs: {bad}")
        return 1 if bad else 0
    for n, data in out.items():
        (D / n).write_bytes(data)
    print(json.dumps(json.loads(out["PINS.json"]), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
