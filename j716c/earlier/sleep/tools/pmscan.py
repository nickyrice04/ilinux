#!/usr/bin/env python3
"""Map bound drivers to their system-sleep callbacks in a kernel source tree.

For each driver in a bound-drivers TSV (bus, driver, count) find the source
files that register it (`.name = "<driver>"`), the dev_pm_ops they define and
which system-sleep phases those ops cover. The output marks which phases a
pm_test=devices run reaches (prepare, suspend, resume, complete) so the
callbacks in that path can be reviewed first. Static and approximate: macros
are matched by name, bus/class/PM-domain callbacks are not followed.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MACROS = {
    "SYSTEM_SLEEP_PM_OPS": ["suspend", "resume"],
    "SET_SYSTEM_SLEEP_PM_OPS": ["suspend", "resume"],
    "SIMPLE_DEV_PM_OPS": ["suspend", "resume"],
    "DEFINE_SIMPLE_DEV_PM_OPS": ["suspend", "resume"],
    "DEFINE_NOIRQ_DEV_PM_OPS": ["suspend_noirq", "resume_noirq"],
    "LATE_SYSTEM_SLEEP_PM_OPS": ["suspend_late", "resume_early"],
    "SET_LATE_SYSTEM_SLEEP_PM_OPS": ["suspend_late", "resume_early"],
    "NOIRQ_SYSTEM_SLEEP_PM_OPS": ["suspend_noirq", "resume_noirq"],
    "SET_NOIRQ_SYSTEM_SLEEP_PM_OPS": ["suspend_noirq", "resume_noirq"],
    "DEFINE_RUNTIME_DEV_PM_OPS": ["suspend", "resume", "runtime"],
    "RUNTIME_PM_OPS": ["runtime"],
    "SET_RUNTIME_PM_OPS": ["runtime"],
}
FIELDS = ["prepare", "complete", "suspend", "resume", "suspend_late", "resume_early",
          "suspend_noirq", "resume_noirq", "freeze", "thaw", "poweroff", "restore"]
DEVICES_TEST = {"prepare", "suspend", "resume", "complete"}


def grep_files(src, pattern):
    out = subprocess.run(["grep", "-rlE", "--include=*.c", pattern, "drivers", "sound",
                          "kernel/power", "arch/arm64"], cwd=src, capture_output=True, text=True)
    return sorted(set(out.stdout.split()))


def pm_ops(text):
    """Return {ops_name: {phase: function}} for dev_pm_ops in text."""
    res = {}
    for m in re.finditer(r"(?:static\s+)?(?:const\s+)?struct\s+dev_pm_ops\s+(\w+)\s*=\s*\{(.*?)\};",
                         text, re.S):
        name, body = m.group(1), m.group(2)
        phases = {}
        for f in FIELDS:
            fm = re.search(rf"\.{f}\s*=\s*([\w&]+)", body)
            if fm:
                phases[f] = fm.group(1)
        for mac, ph in MACROS.items():
            mm = re.search(rf"\b{mac}\s*\(\s*([\w&]+)\s*,\s*([\w&]+)", body)
            if mm:
                for i, p in enumerate(ph[:2]):
                    if p != "runtime":
                        phases.setdefault(p, mm.group(1 + i))
                if "runtime" in ph or mac.startswith(("RUNTIME", "SET_RUNTIME")):
                    phases.setdefault("runtime", "yes")
        res[name] = phases
    for m in re.finditer(r"\b(DEFINE_SIMPLE_DEV_PM_OPS|SIMPLE_DEV_PM_OPS|DEFINE_RUNTIME_DEV_PM_OPS|"
                         r"DEFINE_NOIRQ_DEV_PM_OPS)\s*\(\s*(\w+)\s*,\s*([\w&]+)\s*,\s*([\w&]+)", text):
        ph = MACROS[m.group(1)]
        res[m.group(2)] = {ph[0]: m.group(3), ph[1]: m.group(4)}
    return res


def scan(src, drivers):
    out = []
    for bus, drv in drivers:
        files = grep_files(src, rf'\.name\s*=\s*"{re.escape(drv)}"')
        if not files:
            files = grep_files(src, rf'#define\s+\w*(DRIVER|DRV)_?NAME\w*\s+"{re.escape(drv)}"')
        entry = {"bus": bus, "driver": drv, "files": files, "ops": {}}
        for f in files:
            text = (Path(src) / f).read_text(errors="replace")
            for name, phases in pm_ops(text).items():
                entry["ops"][f"{f}:{name}"] = phases
        phases = set()
        for p in entry["ops"].values():
            phases |= set(p)
        entry["devices_test_phases"] = sorted(phases & DEVICES_TEST)
        entry["other_phases"] = sorted(phases - DEVICES_TEST)
        out.append(entry)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src")
    ap.add_argument("bound_tsv")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    drivers = []
    for line in Path(a.bound_tsv).read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            drivers.append((parts[0], parts[1]))
    res = scan(a.src, drivers)
    if a.json:
        print(json.dumps(res, indent=1))
        return 0
    for e in res:
        flag = "DEVTEST" if e["devices_test_phases"] else ("late/noirq" if e["other_phases"] else "-")
        print(f"{flag:10} {e['driver']:28} {','.join(e['devices_test_phases']) or '-':32} "
              f"{','.join(p for p in e['other_phases'] if p != 'runtime') or '-':40} "
              f"{' '.join(e['files'])[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
