#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build synthetic roots that both readiness.py and systemd's libudev accept.

  python3 -I -B mkroot.py OUTDIR

For each lab scenario it writes OUTDIR/<slug>/root (sys, run/udev, lib/firmware,
device tree) and OUTDIR/<slug>/devfiles/videoN (empty regular files; the lab
binds them over /dev/videoN inside the sandbox so PipeWire's access() check
passes, and its open/fstat path then refuses them as "no device"). Video nodes
are real directories under sys/devices with uevent, dev and subsystem entries,
reached through sys/class/video4linux symlinks, as on a running kernel.
Writes OUTDIR/scenarios.json with what each scenario expects under each rule
variant (no rule, the prefix rule in devices/fixes, the exact-name rule in
devices/m2m-rule), and OUTDIR/names.tsv, the product names the WirePlumber
matcher (match_rules.c) is asked about.
"""
import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("test_readiness", HERE.parent / "test_readiness.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)

RULE_FILES = {"prefix": HERE.parent / "fixes" / "51-apple-m2m-not-cameras.conf",
              "exact": HERE.parent / "m2m-rule" / "51-apple-m2m-exact.conf"}
VARIANTS = ("off", "prefix", "exact")
SCENARIOS = ("live layout", "minors renumbered", "controller order swapped (codecs first)",
             "codec tagged as capture", "USB webcam takes video0", "ISP driver missing")
# An external USB capture device whose name starts like an engine's. PipeWire
# names it from ID_MODEL_ENC (\x20-escaped USB product string), as for a real UVC
# camera. Its syspath sorts after the JPEG/AVE/scaler engines and before ProRes
# and the ISP, so the lab sees the rule's decision for it.
WEBCAM = ("video2", 8, "uvcvideo", "usb", ":capture:", "Apple ProRes Webcam: Apple ProRes",
          "2a2280000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.0",
          {"ID_BUS": "usb", "ID_MODEL_ENC": r"Apple\x20ProRes\x20Webcam", "ID_MODEL": "Apple_ProRes_Webcam",
           "ID_USB_DRIVER": "uvcvideo", "ID_PATH": "platform-xhci-hcd.0.auto-usb-0:1:1.0"})
# Engine nodes the drivers can create but build 58 does not (card names from the
# driver sources). The AVD platform device and its address are synthetic.
FUTURE = [("video17", 8, "apple-jpeg", "apple,t6050-jpeg", ":", "Apple JPEG decoder", "2281000000.jpeg"),
          ("video18", 9, "apple-ave", "apple,t6050-ave", ":", "Apple AVE MCTF", "2283100000.video-encoder"),
          ("video19", 10, "avd", "lab,synthetic-avd", ":", "avd", "26c000000.avd")]
# Lab-only scenarios: (name, build kwargs, readiness exit, issues, verdict).
LAB_ONLY = {
    "external capture named Apple ProRes Webcam": ({"nodes": tr.LIVE + [WEBCAM], "uvc": True}, 0, [], "ready"),
    "future engines (JPEG decoder, AVE MCTF, AVD)": ({"nodes": tr.LIVE + FUTURE}, 0, [], "ready"),
}
NAME_KEYS = ("ID_MODEL_FROM_DATABASE", "ID_MODEL_ENC", "ID_MODEL", "ID_V4L_PRODUCT")
# Names for the WirePlumber matcher: the five live names (seven nodes), the
# driver-only names, and near misses an external device could carry.
PROBE_NAMES = ["Apple ProRes encoder", "Apple ProRes decoder", "Apple JPEG encoder", "Apple AVE video encoder",
               "Apple scaler/CSC", "Apple JPEG decoder", "Apple AVE MCTF", "avd",
               "MacBook Pro Camera", "FaceTime HD Camera", "Desk View Camera", "Apple ProRes Webcam",
               "Apple ProRes encoder ", " Apple ProRes encoder", "apple prores encoder", "Apple ProRes encoder 2",
               "Apple ProRes", "USB Apple JPEG encoder", "Apple JPEG encoder (USB)", "Apple AVE video encoder HD",
               "Apple scaler/CSC capture", "Apple AVD", "AVD", "avd2", "Avd", "Apple AVE", "Apple"]


def rule_values(path):
    text = "\n".join(ln for ln in path.read_text().splitlines() if not ln.lstrip().startswith("#"))
    return re.findall(r'device\.product\.name\s*=\s*"([^"]*)"', text)


def matcher(values):
    """WirePlumber's semantics: "~..." is an unanchored POSIX regex search, anything else exact."""
    tests = [(lambda s, r=re.compile(v[1:]): bool(r.search(s))) if v.startswith("~") else (lambda s, v=v: s == v)
             for v in values]
    return lambda s: any(t(s) for t in tests)


MATCH = {k: matcher(rule_values(p)) for k, p in RULE_FILES.items()}


def disabled_by(variant, name):
    return variant != "off" and name is not None and MATCH[variant](name)


def extras(n):
    return n[7] if len(n) > 7 else {}


def pw_name(n):
    """device.product.name as PipeWire's v4l2 monitor sets it (v4l2-udev.c)."""
    props = dict(extras(n))
    props.setdefault("ID_V4L_PRODUCT", n[5])
    for k in NAME_KEYS:
        if props.get(k):
            v = props[k]
            return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), v) if k == "ID_MODEL_ENC" else v
    return None


def id_path(n):
    return extras(n).get("ID_PATH", f"platform-{n[6]}")


def wp_device_name(n):
    """The name create-device.lua logs: v4l2_device.<bus path, unsafe characters as _>."""
    return "v4l2_device." + re.sub(r"[^A-Za-z0-9_.\-]", "_", id_path(n))


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def rel_link(path, target):
    path.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    os.symlink(os.path.relpath(target, path.parent), path)


def add_video_nodes(root, nodes):
    index = {}
    for n in nodes:
        name, minor, drv, comp, caps, product, plat = n[:7]
        dev = root / "sys/devices/platform" / plat
        if not (dev / "driver").is_symlink():
            rel_link(dev / "driver", root / "sys/bus/platform/drivers" / drv)
            rel_link(dev / "subsystem", root / "sys/bus/platform")
            (dev / "of_node").mkdir(parents=True, exist_ok=True)
            (dev / "of_node/compatible").write_text(f"{comp}\0")
            (dev / "uevent").write_text(f"DRIVER={drv}\nOF_COMPATIBLE_0={comp}\n")
        k = index.get(plat, 0)
        index[plat] = k + 1
        vdir = dev / "video4linux" / name
        vdir.mkdir(parents=True)
        (vdir / "uevent").write_text(f"MAJOR=81\nMINOR={minor}\nDEVNAME={name}\n")
        (vdir / "dev").write_text(f"81:{minor}\n")
        (vdir / "name").write_text((drv if drv != "uvcvideo" else product) + "\n")
        ex = dict(extras(n))
        (vdir / "index").write_text(f"{k}\n")
        rel_link(vdir / "subsystem", root / "sys/class/video4linux")
        os.symlink(os.path.relpath(dev, vdir), vdir / "device")
        (root / "sys/class/video4linux").mkdir(parents=True, exist_ok=True)
        os.symlink(os.path.relpath(vdir, root / "sys/class/video4linux"), root / "sys/class/video4linux" / name)
        db = root / "run/udev/data" / f"c81:{minor}"
        db.parent.mkdir(parents=True, exist_ok=True)
        props = {"ID_V4L_VERSION": "2", "ID_V4L_PRODUCT": product, "ID_V4L_CAPABILITIES": caps,
                 "ID_PATH": f"platform-{plat}", **ex}
        db.write_text("I:1000000\n" + "".join(f"E:{k}={v}\n" for k, v in props.items()) +
                      f"S:v4l/by-path/{props['ID_PATH']}-video-index{k}\n"
                      f"G:uaccess\nG:seat\nQ:uaccess\nQ:seat\nV:1\n")


def expectations(nodes):
    """WirePlumber handles v4l2 devices one at a time in libudev (syspath) order.
    In the lab every device it really creates fails to open (the /dev entries are
    empty files), and WirePlumber 0.5.18 then never finishes that device
    (pw_core_export fails, wp_proxy_set_pw_proxy asserts, the async hook never
    completes), so nothing after the first attempted device is processed."""
    order = sorted(nodes, key=lambda n: (n[6], n[0]))  # path order: platform device, then node
    exp = {"nodes": [n[0] for n in nodes], "syspath_order": [n[0] for n in order],
           "product_names": {n[0]: pw_name(n) for n in nodes}}
    for v in VARIANTS:
        exp[f"keeps_{v}"] = sorted(f"/dev/{n[0]}" for n in nodes if not disabled_by(v, pw_name(n)))
        exp[f"disables_{v}"] = sorted(f"/dev/{n[0]}" for n in nodes if disabled_by(v, pw_name(n)))
        names, attempted = [], None
        for n in order:
            if disabled_by(v, pw_name(n)):
                names.append(wp_device_name(n))
            else:
                attempted = f"/dev/{n[0]}"
                break
        exp[f"rule_{v}"] = {"disabled": len(names), "disabled_names": sorted(names),
                            "attempted": [attempted] if attempted else []}
    return exp


def main(out):
    out = Path(out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    cases = {c[0]: c for c in tr.cases()}
    cases.update({k: (k,) + v for k, v in LAB_ONLY.items()})
    manifest = []
    for name in SCENARIOS + tuple(LAB_ONLY):
        _, kw, code, issues, verdict = cases[name]
        kw = dict(kw)
        nodes = kw.pop("nodes", tr.LIVE)
        kw.pop("custom_fw", None)
        base = out / slug(name)
        root = base / "root"
        tr.build(root, nodes=[], **kw)
        add_video_nodes(root, nodes)
        (base / "devfiles").mkdir()
        for n in nodes:
            f = base / "devfiles" / n[0]
            f.write_bytes(b"")
            f.chmod(0o600)
        manifest.append({"scenario": name, "slug": slug(name), "readiness_exit": code,
                         "readiness_issues": issues, "readiness_verdict": verdict, **expectations(nodes)})
    (out / "scenarios.json").write_text(json.dumps(manifest, indent=1) + "\n")
    probes = [{"name": x, "prefix": disabled_by("prefix", x), "exact": disabled_by("exact", x)} for x in PROBE_NAMES]
    (out / "names.json").write_text(json.dumps(probes, indent=1) + "\n")
    (out / "names.tsv").write_text("".join(f"{x}\t:\t\n" for x in PROBE_NAMES))
    print(json.dumps([m["slug"] for m in manifest]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
