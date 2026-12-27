#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fixture tests for readiness.py: synthetic sysfs/udev/firmware trees, no device.

  python3 -I -B devices/test_readiness.py WORKDIR
Builds one root per variant under WORKDIR and checks the verdict and issues.
"""
import importlib.util
import io
import json
import os
import re
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("readiness", HERE / "readiness.py")
rd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rd)

PLANTED = ("SHOULD-NOT-LEAK", "02:00:5e:10:20:30", "deadbeefcafe0001", "05ac")
# node, minor, driver, compat, udev caps, product, platform device
LIVE = [
    ("video0", 6, "apple-isp", "apple,t6050-isp", ":capture:", "MacBook Pro Camera", "580000000.isp"),
    ("video10", 0, "apple-prores", "apple,t6050-prores", ":", "Apple ProRes encoder", "48d000000.prores"),
    ("video11", 1, "apple-prores", "apple,t6050-prores", ":", "Apple ProRes decoder", "48d000000.prores"),
    ("video12", 2, "apple-jpeg", "apple,t6050-jpeg", ":", "Apple JPEG encoder", "2281000000.jpeg"),
    ("video13", 3, "apple-jpeg", "apple,t6050-jpeg", ":", "Apple JPEG encoder", "2281060000.jpeg"),
    ("video14", 4, "apple-ave", "apple,t6050-ave", ":", "Apple AVE video encoder", "2283100000.video-encoder"),
    ("video15", 5, "apple-scaler", "apple,t6050-scaler", ":", "Apple scaler/CSC", "2285000000.scaler"),
    ("video16", 7, "apple-scaler", "apple,t6050-scaler", ":", "Apple scaler/CSC", "23a1000000.scaler"),
]


def w(root, rel, data=""):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data)


def link(root, rel, target):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (root / target).mkdir(parents=True, exist_ok=True)
    os.symlink(os.path.relpath(root / target, p.parent), p)


def build(root, nodes=LIVE, udev=True, setfile="lib/firmware/apple", dwc3_bound=True, board="apple,j716c",
          uvc=False, host_partner=False):
    dt = "sys/firmware/devicetree/base"
    w(root, f"{dt}/compatible", f"{board}\0apple,t6050\0apple,arm-platform\0")
    w(root, f"{dt}/soc@200000000/isp@580000000/compatible", "apple,t6050-isp\0apple,isp\0")
    w(root, f"{dt}/soc@200000000/usb@2a2280000/compatible", "apple,t6050-dwc3\0apple,t8103-dwc3\0")
    w(root, f"{dt}/soc@200000000/usb@38a280000/compatible", "apple,t6050-dwc3\0apple,t8103-dwc3\0")
    w(root, f"{dt}/soc@200000000/usb@38a280000/status", "disabled\0")
    w(root, f"{dt}/soc@200000000/acio@2a1ac0000/compatible", "apple,t6050-usb4-acio\0")
    if dwc3_bound:
        link(root, "sys/bus/platform/devices/2a2280000.usb/driver", "sys/bus/platform/drivers/dwc3-apple")
    link(root, "sys/bus/platform/devices/2a1ac0000.acio/driver", "sys/bus/platform/drivers/thunderbolt-apple-acio")
    for name, minor, drv, comp, caps, product, plat in nodes:
        base = f"sys/class/video4linux/{name}"
        w(root, f"{base}/name", drv if drv != "uvcvideo" else product)
        w(root, f"{base}/dev", f"81:{minor}")
        dev = f"sys/devices/platform/{plat}"
        if not (root / dev / "driver").is_symlink():  # one platform device may own two nodes
            link(root, f"{dev}/driver", f"sys/bus/platform/drivers/{drv}")
            w(root, f"{dev}/of_node/compatible", f"{comp}\0")
        os.symlink(os.path.relpath(root / dev, (root / base)), root / base / "device")
        if udev:
            w(root, f"run/udev/data/c81:{minor}",
              f"E:ID_V4L_CAPABILITIES={caps}\nE:ID_V4L_PRODUCT={product}\nE:ID_V4L_VERSION=2\n"
              f"E:ID_SERIAL={PLANTED[0]}\nE:ID_VENDOR_ID={PLANTED[3]}\nE:ID_PATH=platform-{plat}\n"
              f"S:v4l/by-path/platform-{plat}-video-index0\nG:uaccess\nG:seat\nQ:uaccess\nQ:seat\n")
    if setfile:
        w(root, f"{setfile}/isp_2224_01XX.dat", "")
    for i in range(4):
        p = f"sys/class/typec/port{i}"
        w(root, f"{p}/data_role", "[host] device" if (host_partner and i == 1) else "host [device]")
        w(root, f"{p}/power_role", "source [sink]")
        link(root, f"{p}/device/driver", "sys/bus/i2c/drivers/sn201202x")
    (root / "sys/class/typec/port0-partner").mkdir(parents=True)
    if host_partner:
        (root / "sys/class/typec/port1-partner").mkdir(parents=True)
    if uvc:
        w(root, "sys/bus/usb/devices/usb1/speed", "480")
        w(root, "sys/bus/usb/devices/1-1/idVendor", PLANTED[3])
        w(root, "sys/bus/usb/devices/1-1/serial", PLANTED[0])
        w(root, "sys/bus/usb/devices/1-1/1-1:1.0/bInterfaceClass", "0e")
        link(root, "sys/bus/usb/devices/1-1/1-1:1.0/driver", "sys/bus/usb/drivers/uvcvideo")
    w(root, "sys/class/sound/card1/id", "AppleJ716")
    link(root, "sys/class/sound/card1/device/driver", "sys/bus/platform/drivers/snd-soc-macaudio")
    w(root, "sys/class/net/wlan0/address", PLANTED[1])
    (root / "sys/class/net/wlan0/phy80211").mkdir(parents=True)
    link(root, "sys/class/net/wlan0/device/driver", "sys/bus/pci/drivers/apple_centauri_t6050")
    w(root, "sys/class/bluetooth/hci0/address", PLANTED[1])
    link(root, "sys/class/bluetooth/hci0/device/driver", "sys/bus/platform/drivers/btcentauri_t6050")
    return root


def run(root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = rd.main(["--root", str(root)])
    return code, json.loads(buf.getvalue()), buf.getvalue()


def renumber(nodes, numbers, minors):
    return [(f"video{n}", m) + x[2:] for x, n, m in zip(nodes, numbers, minors)]


def cases():
    swapped = renumber(LIVE[1:] + LIVE[:1], range(8), [10, 11, 12, 13, 14, 15, 16, 17])
    mis = [x if x[2] != "apple-jpeg" else x[:4] + (":capture:",) + x[5:] for x in LIVE]
    uvc_nodes = [("video0", 20, "uvcvideo", "usb", ":capture:", "USB Camera", "usbcam"),
                 ("video1", 21, "uvcvideo", "usb", ":", "USB Camera", "usbcam")] + \
        renumber(LIVE, [2] + list(range(10, 17)), [x[1] for x in LIVE])
    return [
        ("live layout", {}, 0, [], "ready"),
        ("minors renumbered", {"nodes": renumber(LIVE, [0] + list(range(10, 17)), [0, 7, 6, 5, 4, 3, 2, 1])}, 0, [], "ready"),
        ("controller order swapped (codecs first)", {"nodes": swapped}, 0, ["first_node_not_camera"], "ready"),
        ("ISP driver missing", {"nodes": LIVE[1:]}, 1, ["isp_driver_missing"], "issues"),
        ("udev database missing", {"udev": False}, 1,
         ["udev_data_missing", "camera_no_seat_access", "camera_no_by_path"], "issues"),
        ("codec tagged as capture", {"nodes": mis}, 0, ["codec_marked_capture"], "ready"),
        ("calibration setfile missing", {"setfile": None}, 1, ["camera_calibration_missing"], "issues"),
        ("setfile in custom firmware path", {"setfile": "opt/fw/apple", "custom_fw": "/opt/fw"}, 0, [], "ready"),
        ("USB webcam takes video0", {"nodes": uvc_nodes, "uvc": True}, 0, [], "ready"),
        ("dwc3 controller unbound", {"dwc3_bound": False}, 1, ["usb_controller_unbound"], "issues"),
        ("host partner without USB bus", {"host_partner": True}, 0, ["usb_host_without_bus"], "ready"),
    ]


def main(workdir):
    work = Path(workdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    results = []
    for i, (name, opts, want_code, want_issues, want_verdict) in enumerate(cases()):
        root = work / f"case{i:02d}"
        custom = opts.pop("custom_fw", None)
        build(root, **opts)
        if custom:
            w(root, "sys/module/firmware_class/parameters/path", custom)
        code, rep, raw = run(root)
        got = sorted({x["id"] for x in rep["issues"]})
        leaks = [p for p in PLANTED if p in raw] + re.findall(r"\b[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}\b", raw)
        ok = code == want_code and got == sorted(want_issues) and rep["verdict"] == want_verdict and not leaks
        cams = [c["node"] for c in rep["camera"]["cameras"]]
        results.append({"case": name, "ok": ok, "exit": code, "issues": got, "cameras": cams, "leaks": leaks})
        print(("PASS " if ok else "FAIL ") + f"{name}: exit {code}, cameras {cams}, issues {got}")
    non_apple = build(work / "non-apple", board="acme,board")
    w(non_apple, "sys/firmware/devicetree/base/compatible", "acme,board\0")
    code, _, _ = run(non_apple)
    results.append({"case": "non-Apple tree", "ok": code == 2})
    print(("PASS" if code == 2 else "FAIL") + f" non-Apple tree: exit {code}")
    try:
        rd.Root(work / "case00").read("dev/video0")
        guard = False
    except PermissionError:
        guard = True
    results.append({"case": "never opens /dev", "ok": guard})
    print(("PASS" if guard else "FAIL") + " never opens /dev paths")
    failed = [r["case"] for r in results if not r["ok"]]
    (work / "results.json").write_text(json.dumps({"results": results, "failed": failed}, indent=1))
    print(f"{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "work/devices-fixtures"))
