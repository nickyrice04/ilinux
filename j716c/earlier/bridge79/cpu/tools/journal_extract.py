#!/usr/bin/python3
"""Extract CPU/thermal evidence from the journal of recent boots (read-only).

    python3 -IB summit/bridge79/cpu/tools/journal_extract.py -2 -1 0 > evidence/journal-cpu-thermal.json

Runs `journalctl -b N -o json` as the desktop user. Keeps only the monotonic time,
the program name and a message that matches a CPU/thermal pattern. Hostnames,
boot IDs, PIDs, PARTUUIDs, MAC addresses and SSIDs are never copied: the kernel
command line is reduced to booleans for a fixed word list.
"""
import json
import re
import subprocess
import sys

KEEP = re.compile(r"cpufreq|thermal|thermald|hwmon|clpc|fast die|fast-die|stay limited|"
                  r"pmp-report|PMP (started|running|not running)|soc-die|macsmc_soc_die|"
                  r"power_allocator|cooling|ilinux-cpu|eyelinux-cpu|cpu-ceiling|Load-aware|"
                  r"CPU thermal manager|Conservative CPU|ceiling|fan assist|hotspot|"
                  r"Linux version|Machine model", re.I)
DROP = re.compile(r"wpa_supplicant|SSID|BSSID|PARTUUID|[0-9a-f]{2}(:[0-9a-f]{2}){5}", re.I)
PROGRAMS = {"kernel", "ilinux-thermald", "ilinux-cpu", "systemd", "eyelinux-cpu-cadence.py",
            "python3", "eyelinux-cpu"}
FLAGS = ("systemd.mask=eyelinux-cpu.service", "ilinux.cpu=full", "module_blacklist=apple_sep",
         "panic=10", "watchdog.open_timeout=900", "idle=nop", "arm64.nowfxt")
EVENT = re.compile(r"ilinux-thermald.*?: (up|down|hard|sensor-lost|fan assist [a-z-]+):")


def boot(n):
    out = subprocess.run(["journalctl", "-b", str(n), "-o", "json", "--no-pager"],
                         capture_output=True, text=True, timeout=120, check=False).stdout
    rows, events, flags, release = [], {}, None, None
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        msg = e.get("MESSAGE")
        if not isinstance(msg, str):
            continue
        prog = e.get("SYSLOG_IDENTIFIER", "")
        if prog == "kernel" and msg.startswith("Kernel command line:"):
            words = msg.split()
            flags = {f: f in words for f in FLAGS}
            continue
        if prog == "kernel" and msg.startswith("Linux version"):
            release = msg.split()[2]
        if prog == "ilinux-thermald":
            m = re.match(r"(up|down|hard|sensor-lost|fan assist [a-z-]+):", msg)
            if m:
                events[m.group(1)] = events.get(m.group(1), 0) + 1
                if m.group(1) == "up":
                    continue  # counted only; thousands on a long boot
        if prog not in PROGRAMS or not KEEP.search(msg) or DROP.search(msg):
            continue
        if prog == "systemd" and not re.search(r"eyelinux-cpu|ilinux-thermald|cpu-ceiling|"
                                               r"Load-aware|CPU thermal|Conservative CPU", msg):
            continue
        t = int(e.get("__MONOTONIC_TIMESTAMP", "0")) / 1e6
        rows.append({"t": round(t, 3), "prog": prog, "msg": msg[:400]})
    return {"release": release, "cmdline_flags": flags, "thermald_events": events,
            "lines": rows[:400], "lines_total": len(rows)}


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    json.dump({str(n): boot(n) for n in argv}, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
