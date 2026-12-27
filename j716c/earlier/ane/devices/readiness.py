#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Privacy-preserving hardware readiness check for Apple silicon laptops (J716c first).

Reads only driver and public metadata: sysfs attributes, device tree compatible
and status strings, a fixed allowlist of udev database keys, symlink targets
and firmware file names. It never opens a device node, never reads camera or
microphone data, and never reads user files. It records no serial numbers,
MAC or Bluetooth addresses, USB vendor/product IDs, UUIDs or network names.

  readiness.py [check] [--root DIR] [--json OUT]
  readiness.py baseline --out FILE [--root DIR] [--force]
  readiness.py drift --baseline FILE [--root DIR] [--json OUT]

--root points at a fixture tree with the same layout as / (sys, proc, run/udev,
lib/firmware, lib/modules). baseline records a fingerprint of public build
artifacts (kernel release, allowlisted firmware version strings, sha256 of the
device kernel modules and of the board's camera setfile, bound drivers, video
node layout, issue ids); drift compares the system against it. Stable exit
codes: check 0 ready, 1 issues; baseline 0 written, 3 refused (file exists);
drift 0 no drift, 1 drift; every command 2 when the tree is not Apple silicon
or an input is unusable. JSON output carries a "schema" field.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

# udev database keys this tool may read; everything else in the record is ignored.
UDEV_KEYS = ("ID_V4L_CAPABILITIES", "ID_V4L_PRODUCT", "ID_V4L_VERSION")
CAMERA_DRIVERS = {"apple-isp": "built-in", "uvcvideo": "usb"}
M2M_DRIVERS = {"apple-avd", "apple-ave", "apple-jpeg", "apple-prores", "apple-scaler"}
M2M_NAME = re.compile(r"(decoder|encoder|codec|scaler|csc|jpeg|prores|m2m)", re.I)
# Calibration setfile the Aurora apple-isp driver loads for each board's sensor
# (drivers/media/platform/apple/isp/isp-cam.c, aurora-silicon/linux 072cb474).
BOARD_SETFILES = {"apple,j716c": ["isp_2224_01XX.dat"]}
FIRMWARE_DIRS = ("lib/firmware/apple", "lib/firmware/vendor/apple", "run/aurora-firmware/apple",
                 "usr/lib/firmware/apple")
VERSION = "0.1.0"
SCHEMA = "device-readiness/1"
BASELINE_SCHEMA = "device-readiness-baseline/1"
DRIFT_SCHEMA = "device-readiness-drift/1"
# /chosen properties that are public build versions or firmware checksums. Never
# read: UUIDs (apfs-preboot-uuid, efi-system-partition), bootargs, kaslr-seed,
# speaker-id, kblang-code.
CHOSEN_ALLOW = ("asahi,os-fw-version", "asahi,system-fw-version", "asahi,iboot1-version",
                "asahi,iboot2-version", "asahi,m1n1-stage1-version", "asahi,m1n1-stage2-version",
                "aurora,ave-text-crc32", "aurora,ave-data-crc32")
# Kernel modules behind the devices this tool reports on (camera, codecs, USB,
# audio, Wi-Fi/BT, ANE); their files are hashed, nothing is loaded or opened.
DRIFT_MODULES = ("apple_isp", "apple_avd", "apple_ave", "apple_ave_dma", "apple_jpeg", "apple_prores",
                 "apple_scaler", "ane_t6021", "ane_h16_load", "ane_h16_program", "ane_h16_hwx",
                 "ane_h16_preload", "ane_fw_pages", "dwc3", "dwc3_apple", "thunderbolt_apple",
                 "snd_soc_macaudio", "snd_soc_t8152_aop_audio", "t6050_aop", "apple_centauri_t6050",
                 "btcentauri_t6050", "apple_rtkit_helper", "apple_dart", "apple_sart")
DRIFT_HINTS = {
    "firmware": "system firmware changed: Aurora kernels pin firmware builds (ANE, ISP, AVE); re-run the "
                "ANE preflight and this check before relying on the accelerator or camera",
    "kernel": "kernel or device modules changed: re-run this check; compare driver tables before trusting "
              "earlier qualification results",
    "camera": "camera layout, driver or calibration changed: re-run this check and the lab",
    "issues": "the set of readiness issues changed",
    "board": "the baseline was taken on a different board or device tree",
    "drivers": "a USB, audio, Wi-Fi or Bluetooth driver binding changed",
}


class Root:
    def __init__(self, root):
        self.root = Path(root)

    def p(self, rel):
        return self.root / rel.lstrip("/")

    def read(self, rel, default=None):
        path = self.p(rel)
        if str(rel).lstrip("/").startswith("dev/"):
            raise PermissionError(f"never opens device nodes: {rel}")
        try:
            return path.read_bytes().decode("utf-8", "replace").strip("\0\n ")
        except OSError:
            return default

    def sha256(self, rel):
        if str(rel).lstrip("/").startswith("dev/"):
            raise PermissionError(f"never opens device nodes: {rel}")
        h = hashlib.sha256()
        try:
            with open(self.p(rel), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        except OSError:
            return None
        return h.hexdigest()

    def ls(self, rel):
        try:
            return sorted(os.listdir(self.p(rel)))
        except OSError:
            return []

    def link_name(self, rel):
        try:
            return os.path.basename(os.readlink(self.p(rel)))
        except OSError:
            return None

    def compat(self, rel):
        raw = self.read(rel)
        return [c for c in raw.split("\0") if c] if raw else []


def udev_record(r, major_minor):
    keys, tags, links = {}, set(), []
    text = r.read(f"run/udev/data/c{major_minor}")
    if text is None:
        return None
    for line in text.splitlines():
        if line.startswith("E:"):
            k, _, v = line[2:].partition("=")
            if k in UDEV_KEYS:
                keys[k] = v
        elif line.startswith(("G:", "Q:")):
            tags.add(line[2:])
        elif line.startswith("S:") and line[2:].startswith("v4l/by-path/"):
            links.append(line[2:])
    return {"keys": keys, "tags": sorted(tags), "by_path_links": len(links)}


def classify(node):
    driver, caps, name = node["driver"], node["udev_capabilities"], node["name"]
    if driver in M2M_DRIVERS or (caps is None and M2M_NAME.search(name or "")):
        kind = "codec"
    elif driver == "uvcvideo" and caps is not None and ":capture:" not in caps:
        kind = "uvc-metadata"
    elif caps is not None:
        kind = "camera" if ":capture:" in caps else ("codec" if M2M_NAME.search(name or "") else "other")
    else:
        kind = "camera" if driver in CAMERA_DRIVERS else "unknown"
    return kind


def video_nodes(r, issues):
    nodes = []
    for n in r.ls("sys/class/video4linux"):
        base = f"sys/class/video4linux/{n}"
        mm = r.read(f"{base}/dev")
        node = {"node": n, "number": int(re.sub(r"\D", "", n) or -1), "dev": mm,
                "name": r.read(f"{base}/name"), "driver": r.link_name(f"{base}/device/driver"),
                "of_compatible": r.compat(f"{base}/device/of_node/compatible")[:1]}
        rec = udev_record(r, mm) if mm else None
        node["udev_capabilities"] = rec["keys"].get("ID_V4L_CAPABILITIES") if rec else None
        node["product"] = rec["keys"].get("ID_V4L_PRODUCT") if rec else None
        node["seat_access"] = bool(rec and "uaccess" in rec["tags"] and "seat" in rec["tags"])
        node["by_path_link"] = bool(rec and rec["by_path_links"])
        node["kind"] = classify(node)
        if node["driver"] in M2M_DRIVERS and node["udev_capabilities"] and ":capture:" in node["udev_capabilities"]:
            issues.append({"id": "codec_marked_capture", "severity": "warn", "node": n,
                           "detail": "udev marks a codec as a capture device; apps may list it as a camera"})
        nodes.append(node)
    if nodes and any(x["udev_capabilities"] is None for x in nodes):
        issues.append({"id": "udev_data_missing", "severity": "warn",
                       "detail": "no udev record for some video nodes: PipeWire and apps using udev cannot "
                                 "classify them; check systemd-udevd and 60-persistent-v4l.rules"})
    return sorted(nodes, key=lambda x: x["number"])


def dt_isp(r):
    soc = [d for d in r.ls("sys/firmware/devicetree/base") if d.startswith("soc")]
    found = []
    for s in soc:
        for d in r.ls(f"sys/firmware/devicetree/base/{s}"):
            if d.startswith("isp@"):
                c = r.compat(f"sys/firmware/devicetree/base/{s}/{d}/compatible")
                st = r.read(f"sys/firmware/devicetree/base/{s}/{d}/status") or "okay"
                found.append({"node": d, "compatible": c[:1], "status": st})
    return found


def firmware_dirs(r):
    dirs = list(FIRMWARE_DIRS)
    custom = r.read("sys/module/firmware_class/parameters/path")
    if custom:
        dirs.append(custom.strip("/") + "/apple")
    return dirs


def camera_report(r, board, nodes, issues):
    isp_dt = dt_isp(r)
    builtin = [x for x in nodes if x["driver"] == "apple-isp"]
    cams = [x for x in nodes if x["kind"] == "camera"]
    setfiles = sorted({f for d in firmware_dirs(r) for f in r.ls(d) if f.startswith("isp_") and f.endswith(".dat")})
    want = BOARD_SETFILES.get(board)
    rep = {"isp_in_device_tree": [x for x in isp_dt if x["status"] == "okay"], "builtin_nodes": builtin,
           "cameras": [{k: x[k] for k in ("node", "driver", "product", "udev_capabilities")} for x in cams],
           "codec_nodes": [x["node"] for x in nodes if x["kind"] == "codec"],
           "setfiles_present": setfiles, "setfiles_expected": want}
    if rep["isp_in_device_tree"] and not builtin:
        issues.append({"id": "isp_driver_missing", "severity": "error",
                       "detail": "device tree has an enabled ISP but no apple-isp video node: module not "
                                 "built, not loaded or probe failed"})
    for x in builtin:
        if x["kind"] != "camera":
            issues.append({"id": "builtin_camera_not_capture", "severity": "error", "node": x["node"],
                           "detail": f"apple-isp node classified as {x['kind']}"})
        if not x["seat_access"]:
            issues.append({"id": "camera_no_seat_access", "severity": "error", "node": x["node"],
                           "detail": "no uaccess/seat udev tags: the desktop user gets no access"})
        if not x["by_path_link"]:
            issues.append({"id": "camera_no_by_path", "severity": "warn", "node": x["node"],
                           "detail": "no /dev/v4l/by-path link: apps that store a persistent path lose the camera"})
    if builtin and want is not None and not set(want) & set(setfiles):
        issues.append({"id": "camera_calibration_missing", "severity": "error",
                       "detail": f"no {want} in {firmware_dirs(r)}: apple-isp cannot load the sensor "
                                 "setfile; extract it from macOS (installer vendorfw, aurora-firmware)"})
    first = nodes[0] if nodes else None
    if first and first["kind"] not in ("camera",) and cams:
        issues.append({"id": "first_node_not_camera", "severity": "warn", "node": first["node"],
                       "detail": "the lowest-numbered video node is not a camera; apps that default to it "
                                 "(or to /dev/video0) will open a codec or metadata node"})
    rep["ready"] = bool(builtin) and not any(i["severity"] == "error" for i in issues
                                              if i["id"].startswith(("isp_", "builtin_", "camera_")))
    return rep


def usb_report(r, issues):
    soc = [d for d in r.ls("sys/firmware/devicetree/base") if d.startswith("soc")]
    dt = []
    for s in soc:
        for d in r.ls(f"sys/firmware/devicetree/base/{s}"):
            c = r.compat(f"sys/firmware/devicetree/base/{s}/{d}/compatible")
            if any(x.endswith("-dwc3") or x.endswith("-usb4-acio") for x in c):
                st = r.read(f"sys/firmware/devicetree/base/{s}/{d}/status") or "okay"
                addr = d.split("@", 1)[-1]
                kind = "dwc3" if any(x.endswith("-dwc3") for x in c) else "acio"
                plat = f"{addr}.{'usb' if kind == 'dwc3' else 'acio'}"
                drv = r.link_name(f"sys/bus/platform/devices/{plat}/driver")
                dt.append({"kind": kind, "status": st, "driver": drv})
    enabled = [x for x in dt if x["status"] == "okay"]
    unbound = [x for x in enabled if not x["driver"]]
    if unbound:
        issues.append({"id": "usb_controller_unbound", "severity": "error",
                       "detail": f"{len(unbound)} enabled USB/USB4 controller(s) have no driver"})
    buses = [b for b in r.ls("sys/bus/usb/devices") if b.startswith("usb")]
    attached = [d for d in r.ls("sys/bus/usb/devices") if re.fullmatch(r"\d+-[\d.]+", d)]
    classes = []
    for d in attached:  # class codes and bound drivers only; no IDs or strings
        for i in r.ls(f"sys/bus/usb/devices/{d}"):
            if re.fullmatch(rf"{re.escape(d)}:\d+\.\d+", i):
                classes.append({"interface_class": r.read(f"sys/bus/usb/devices/{d}/{i}/bInterfaceClass"),
                                "driver": r.link_name(f"sys/bus/usb/devices/{d}/{i}/driver")})
    ports = []
    for p in r.ls("sys/class/typec"):
        if re.fullmatch(r"port\d+", p):
            ports.append({"port": p, "driver": r.link_name(f"sys/class/typec/{p}/device/driver"),
                          "partner": os.path.exists(r.p(f"sys/class/typec/{p}-partner")),
                          "data_role": r.read(f"sys/class/typec/{p}/data_role"),
                          "power_role": r.read(f"sys/class/typec/{p}/power_role")})
    host_partner = [p for p in ports if p["partner"] and "[host]" in (p["data_role"] or "")]
    if host_partner and not buses:
        issues.append({"id": "usb_host_without_bus", "severity": "warn",
                       "detail": "a Type-C partner is attached in host role but no USB bus exists"})
    unbound_if = [c for c in classes if not c["driver"]]
    if unbound_if:
        issues.append({"id": "usb_interface_without_driver", "severity": "info",
                       "detail": f"{len(unbound_if)} attached USB interface(s) have no driver"})
    return {"controllers": dt, "usb_buses": len(buses), "attached_devices": len(attached),
            "interfaces": classes, "typec_ports": ports,
            "note": "dwc3-apple instantiates xHCI only while a device is attached; 0 buses with "
                    "nothing attached is normal"}


def onboard_report(r):
    cards = [{"card": c, "id": r.read(f"sys/class/sound/{c}/id"), "driver": r.link_name(f"sys/class/sound/{c}/device/driver")}
             for c in r.ls("sys/class/sound") if re.fullmatch(r"card\d+", c)]
    wifi = [{"driver": r.link_name(f"sys/class/net/{n}/device/driver")} for n in r.ls("sys/class/net")
            if os.path.isdir(r.p(f"sys/class/net/{n}/phy80211"))]
    bt = [{"driver": r.link_name(f"sys/class/bluetooth/{h}/device/driver")} for h in r.ls("sys/class/bluetooth")
          if re.fullmatch(r"hci\d+", h)]
    return {"sound_cards": cards, "wifi": wifi, "bluetooth": bt}


def build_report(r):
    board_compat = r.compat("sys/firmware/devicetree/base/compatible")
    if not any(c.startswith("apple,") for c in board_compat):
        return None
    board = board_compat[0]
    issues = []
    nodes = video_nodes(r, issues)
    report = {"schema": SCHEMA, "tool_version": VERSION, "board": board, "soc": board_compat[1:2],
              "privacy": "metadata only; no device node opened; no serials, addresses, vendor/product "
                         "IDs, UUIDs or network names recorded",
              "video_nodes": [{k: x[k] for k in ("node", "dev", "name", "driver", "kind", "udev_capabilities",
                                                  "seat_access", "by_path_link")} for x in nodes]}
    report["camera"] = camera_report(r, board, nodes, issues)
    report["usb"] = usb_report(r, issues)
    report["onboard"] = onboard_report(r)
    report["issues"] = issues
    blocking = [i for i in issues if i["severity"] == "error"]
    report["verdict"] = "ready" if report["camera"]["ready"] and not blocking else "issues"
    return report


def module_files(r, release):
    files, builtin = {}, set()
    for line in (r.read(f"lib/modules/{release}/modules.dep") or "").splitlines():
        path = line.split(":", 1)[0].strip()
        if path:
            files[re.sub(r"\.ko(\.(zst|xz|gz))?$", "", os.path.basename(path)).replace("-", "_")] = path
    for line in (r.read(f"lib/modules/{release}/modules.builtin") or "").splitlines():
        builtin.add(re.sub(r"\.ko$", "", os.path.basename(line.strip())).replace("-", "_"))
    return files, builtin


def fingerprint(r, report):
    """Public build artifacts only: versions, hashes of shipped files, driver names, issue ids."""
    release = r.read("proc/sys/kernel/osrelease")
    files, builtin = module_files(r, release) if release else ({}, set())
    mods = {}
    for m in DRIFT_MODULES:
        loaded = os.path.isdir(r.p(f"sys/module/{m}"))
        h = r.sha256(f"lib/modules/{release}/{files[m]}") if m in files else ("builtin" if m in builtin else None)
        if loaded or h:
            mods[m] = {"loaded": loaded, "sha256": h}
    fw = {k: r.read(f"sys/firmware/devicetree/base/chosen/{k}") for k in CHOSEN_ALLOW}
    setfiles = {}
    for d in firmware_dirs(r):
        for f in r.ls(d):
            if f.startswith("isp_") and f.endswith(".dat"):
                setfiles.setdefault(f, r.sha256(f"{d}/{f}"))
    onboard = report["onboard"]
    return {"schema": BASELINE_SCHEMA, "tool_version": VERSION,
            "board": {"compatible": report["board"], "soc": report["soc"]},
            "firmware": {k: v for k, v in fw.items() if v},
            "kernel": {"release": release, "modules": mods},
            "camera": {"nodes": {x["node"]: {"driver": x["driver"], "kind": x["kind"], "caps": x["udev_capabilities"]}
                                 for x in report["video_nodes"]},
                       "setfiles": setfiles},
            "drivers": {"usb": sorted(f"{c['kind']}:{c['status']}:{c['driver']}" for c in report["usb"]["controllers"]),
                        "sound": sorted(f"{c['id']}:{c['driver']}" for c in onboard["sound_cards"]),
                        "wifi": sorted(str(w["driver"]) for w in onboard["wifi"]),
                        "bluetooth": sorted(str(b["driver"]) for b in onboard["bluetooth"])},
            "issues": sorted({i["id"] for i in report["issues"]})}


def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict) and v:
            out.update(flatten(v, f"{prefix}{k}/"))
        else:
            out[f"{prefix}{k}"] = v
    return out


def drift(base, cur):
    areas = ("board", "firmware", "kernel", "camera", "drivers", "issues")
    a = flatten({k: base.get(k, {}) for k in areas})
    b = flatten({k: cur.get(k, {}) for k in areas})
    changes = [{"area": key.split("/", 1)[0], "key": key, "before": a.get(key, "(absent)"),
                "after": b.get(key, "(absent)")} for key in sorted(set(a) | set(b)) if a.get(key) != b.get(key)]
    hit = sorted({c["area"] for c in changes})
    return {"schema": DRIFT_SCHEMA, "tool_version": VERSION, "baseline_tool_version": base.get("tool_version"),
            "drift": bool(changes), "areas": hit, "changes": changes,
            "hints": [DRIFT_HINTS[x] for x in hit if x in DRIFT_HINTS]}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv and argv[0] in ("check", "baseline", "drift") else "check"
    ap = argparse.ArgumentParser(prog=f"readiness.py {cmd}", description=__doc__.splitlines()[0])
    ap.add_argument("--root", default="/")
    ap.add_argument("--version", action="version", version=f"readiness.py {VERSION}")
    if cmd == "baseline":
        ap.add_argument("--out", required=True, help="baseline file to create")
        ap.add_argument("--force", action="store_true", help="replace an existing baseline")
    else:
        ap.add_argument("--json", help="also write the report to this new file")
    if cmd == "drift":
        ap.add_argument("--baseline", required=True, help="file written by 'readiness.py baseline'")
    args = ap.parse_args(argv)
    r = Root(args.root)
    report = build_report(r)
    if report is None:
        print(json.dumps({"schema": SCHEMA, "error": "not an Apple silicon device tree", "root": args.root}))
        return 2
    if cmd == "baseline":
        if os.path.exists(args.out) and not args.force:
            print(json.dumps({"schema": BASELINE_SCHEMA, "error": f"{args.out} exists; pass --force to replace"}))
            return 3
        fp = fingerprint(r, report)
        tmp = f"{args.out}.tmp{os.getpid()}"
        with open(tmp, "x") as f:
            f.write(json.dumps(fp, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, args.out)
        print(json.dumps({"schema": BASELINE_SCHEMA, "written": args.out, "kernel": fp["kernel"]["release"],
                          "firmware": fp["firmware"].get("asahi,system-fw-version"),
                          "modules": len(fp["kernel"]["modules"]), "setfiles": len(fp["camera"]["setfiles"])}))
        return 0
    if cmd == "drift":
        try:
            with open(args.baseline) as f:
                base = json.load(f)
        except (OSError, ValueError) as e:
            print(json.dumps({"schema": DRIFT_SCHEMA, "error": f"baseline unreadable: {e}"}))
            return 2
        if not isinstance(base, dict) or base.get("schema") != BASELINE_SCHEMA:
            print(json.dumps({"schema": DRIFT_SCHEMA, "error": "not a device-readiness baseline"}))
            return 2
        out = drift(base, fingerprint(r, report))
        code = 1 if out["drift"] else 0
    else:
        out = report
        code = 0 if report["verdict"] == "ready" else 1
    text = json.dumps(out, indent=1, sort_keys=True)
    if args.json:
        with open(args.json, "x") as f:
            f.write(text + "\n")
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
