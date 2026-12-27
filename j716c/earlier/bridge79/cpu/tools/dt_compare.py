#!/usr/bin/python3
"""Compare the CPU frequency and thermal parts of two device trees.

    python3 -IB summit/bridge79/cpu/tools/dt_compare.py OLD NEW > out.json

OLD/NEW are .dtb files or a /proc/device-tree directory. Prints JSON with, for
each tree: CPU nodes, their OPP tables, the cluster cpufreq nodes, the PMP report
node, the SMC hwmon node and every thermal zone, then a list of differences.
Read-only; no device is opened (/proc/device-tree is a firmware snapshot in procfs).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fdt  # noqa: E402

WANT_HWMON_PROPS = ("compatible", "apple,thermal-pressure-key", "apple,soc-die-keys",
                    "apple,soc-die-passive-millicelsius", "apple,soc-die-hot-millicelsius",
                    "apple,soc-die-fan-trip-millicelsius", "#thermal-sensor-cells",
                    "apple,discover-temperatures", "status")


def text(value):
    s = fdt.strings(value)
    return s if len(s) != 1 else s[0]


def summarize(root):
    ph = fdt.phandles(root)
    out = {"cpus": {}, "opp_tables": {}, "clusters": {}, "pmp_report": {}, "hwmon": {}, "thermal_zones": {}}
    cpus = fdt.find(root, "/cpus") or {"children": {}}
    for name, node in sorted(cpus["children"].items()):
        if not name.startswith("cpu@"):
            continue
        p = node["props"]
        opp = fdt.cells(p.get("operating-points-v2", b""))
        perf = fdt.cells(p.get("performance-domains", b""))
        out["cpus"][name] = {
            "reg": fdt.cells(p.get("reg", b"")),
            "opp_table": ph.get(opp[0]) if opp else None,
            "performance_domain": ph.get(perf[0]) if perf else None,
            "cooling_cells": fdt.cells(p.get("#cooling-cells", b"")),
            "dynamic_power_coefficient": fdt.cells(p.get("dynamic-power-coefficient", b"")),
            "capacity_dmips_mhz": fdt.cells(p.get("capacity-dmips-mhz", b"")),
        }
    tables = sorted({c["opp_table"] for c in out["cpus"].values() if c["opp_table"]})
    for t in tables:
        node = fdt.find(root, t)
        rows = []
        for oname, o in sorted(node["children"].items()):
            op = o["props"]
            hz = fdt.u64s(op.get("opp-hz", b""))
            rows.append({"node": oname, "khz": hz[0] // 1000 if hz else None,
                         "level": (fdt.cells(op.get("opp-level", b"")) or [None])[0],
                         "microwatt": (fdt.cells(op.get("opp-microwatt", b"")) or [None])[0],
                         "turbo": "turbo-mode" in op, "status": text(op.get("status", b"")) or None})
        rows.sort(key=lambda r: (r["khz"] or 0))
        out["opp_tables"][t] = rows
    for path, node in fdt.walk(root):
        p = node["props"]
        compat = fdt.strings(p.get("compatible", b""))
        if any(c.endswith("-cluster-cpufreq") for c in compat):
            eff = fdt.cells(p.get("apple,fast-die-effort", b""))
            out["clusters"][path] = {
                "compatible": compat,
                "firmware_managed_thermal": "apple,firmware-managed-thermal" in p,
                "fast_die_effort": {"report": ph.get(eff[0]), "lane": eff[1]} if eff and len(eff) == 2 else None,
                "status": text(p.get("status", b"")) or "okay",
            }
        if any("pmp-report" in c for c in compat):
            out["pmp_report"][path] = {"compatible": compat, "status": text(p.get("status", b"")) or "okay"}
        if "apple,smc-hwmon" in compat:
            h = {k: (fdt.cells(v) if k.endswith(("millicelsius", "cells")) else text(v))
                 for k, v in p.items() if k in WANT_HWMON_PROPS}
            h["children"] = sorted(node["children"])
            h["status"] = h.get("status") or "okay"
            out["hwmon"][path] = h
    zones = fdt.find(root, "/thermal-zones")
    for zname, z in sorted((zones or {"children": {}})["children"].items()):
        zp = z["props"]
        sensors = fdt.cells(zp.get("thermal-sensors", b""))
        trips = {}
        for tname, t in sorted(z["children"].get("trips", {"children": {}})["children"].items()):
            tp = t["props"]
            trips[tname] = {"temp_mc": (fdt.cells(tp.get("temperature", b"")) or [None])[0],
                            "hyst_mc": (fdt.cells(tp.get("hysteresis", b"")) or [None])[0],
                            "type": text(tp.get("type", b""))}
        maps = {}
        for mname, m in sorted(z["children"].get("cooling-maps", {"children": {}})["children"].items()):
            mp = m["props"]
            cd = fdt.cells(mp.get("cooling-device", b"")) or []
            devs = [ph.get(cd[i]) for i in range(0, len(cd), 3)]
            trip = fdt.cells(mp.get("trip", b""))
            maps[mname] = {"trip": ph.get(trip[0]) if trip else None,
                           "devices": devs,
                           "limits": [[cd[i + 1], cd[i + 2]] for i in range(0, len(cd) - 2, 3)]}
        out["thermal_zones"][zname] = {
            "sensor": ph.get(sensors[0]) if sensors else None,
            "sensor_id": sensors[1] if sensors and len(sensors) > 1 else None,
            "polling_ms": (fdt.cells(zp.get("polling-delay", b"")) or [None])[0],
            "passive_polling_ms": (fdt.cells(zp.get("polling-delay-passive", b"")) or [None])[0],
            "trips": trips, "cooling_maps": maps,
        }
    return out


def diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                yield {"path": f"{path}/{k}", "only_in": "new", "new": b[k]}
            elif k not in b:
                yield {"path": f"{path}/{k}", "only_in": "old", "old": a[k]}
            else:
                yield from diff(a[k], b[k], f"{path}/{k}")
    elif a != b:
        yield {"path": path, "old": a, "new": b}


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    old, new = summarize(fdt.load(argv[1])), summarize(fdt.load(argv[2]))
    json.dump({"old_source": os.path.basename(argv[1].rstrip("/")),
               "new_source": os.path.basename(argv[2]),
               "old": old, "new": new, "differences": list(diff(old, new))},
              sys.stdout, indent=1, sort_keys=True)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
