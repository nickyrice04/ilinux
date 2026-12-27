#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only Neural Engine preflight for the 16-inch M5 Max (J716c, T6050).

Never opens /dev/accel/*, never sends an ioctl, never writes sysfs, debugfs or
module parameters, never loads firmware. It reads only:
  * the device tree, uname and this boot's kernel log (journalctl -k -b),
  * sysfs attributes whose build-58 show() functions emit software state only
    (uevent, firmware_stage, wedged, ane_stats, power/runtime_status),
  * installed module files (hashing), AC state and process fd links (readlink).
The device node is examined with stat()/access() only.

Usage:  python3 -I -B preflight.py [--json OUT] [--quiet]
Exit 0: every check passed and the board is in the expected pre-bring-up or
qualified state. Exit 1: a check failed (see "failures"). Exit 2: wrong machine.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

DEV = Path("/dev/accel/accel0")
SYSDEV = Path("/sys/class/accel/accel0/device")
DT_NODE = Path("/sys/firmware/devicetree/base/soc@200000000/neural-processor@508000000")
RELEASE = "7.3.0-1-58-ARCH"
MODDIR = Path(f"/lib/modules/{RELEASE}/kernel/drivers/accel/ane")
# SHA-256 of the build 58 ANE modules. Identical to the recovery copy in
# kernel/trial-71/fallback (checked 2026-12-21). Source: aurora-silicon/linux 84734bd09c79.
MODULES = {
    "ane_t6021.ko": "4c363af2dce1003326b0ebe376f78c9770b89e68df21428af0c9ae327b607d9b",
    "ane_h16_program.ko": "8e1c733e942c51a2b8678e64d89865f9bdd7b4b167117976a4ceaab5fcb83062",
    "ane_h16_load.ko": "a1f5aa686b816092ecd40b010717f5266cf5e016319b9cd01355b17572a2612e",
    "ane_h16_hwx.ko": "6396d8949167a78f7eeeed98a25ba239fb49f5e4b828851f7f23445c0f2701f7",
    "ane_h16_preload.ko": "fa18ecd623eea7aaf39085c19d70dd25617f774709c5480778aaf0a8321fd588",
    "ane_fw_pages.ko": "aaf4d5f80eeb10732eebdae52af63e64235fa5b3ebd7c8b4c475a782af7eaff8",
    "ane.ko": "5343e62a85846dca5ccd083b05d907c97a2744c943704a841a385cb2e75a7079",
}
# ane_fw_platform.c at 84734bd09c79: T6050 TEXT code pins (environment zeroed).
CODE_PINS = {
    "9f3cc82b43c61680df6806471050c3d469d6947c6d7b9d845663ffe5891ac719": "27.2 26B123",
    "8d552dcd27c4f539e89a285c5af893849ab8ae2e3efffed0aba8944e44e431a8": "27.2 26B8125",
    "f81414390871d7d5eb1b4f7ddd5bdb258bd941446ecce1983ce870124882db29": "27.0 26A428",
}
STAGES = ("unverified", "probe", "map", "boot", "startup", "program", "quarantined")
BAD = re.compile(r"quarantin|hung|timed? ?out|refus|fail|error|oops|warn|abort|wedge", re.I)


def read(p):
    p = Path(p)
    if str(p).startswith("/dev/"):
        raise PermissionError(f"preflight never opens device nodes: {p}")
    return p.read_bytes()


def text(p):
    return read(p).decode("utf-8", "replace").strip()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def kernel_log():
    out = subprocess.run(["journalctl", "-k", "-b", "-o", "short-monotonic", "--no-pager"],
                         capture_output=True, text=True, timeout=60)
    lines = [l for l in out.stdout.splitlines()
             if "508000000.neural-processor" in l or " ane_t6021" in l or "] ane " in l
             or "ane-firmware" in l or "H17 ANE" in l or "[drm] H17 accel" in l]
    return out.returncode, lines


def node_users(dev_rdev):
    """Processes holding the node, matched by char-device identity (stat of the
    /proc fd link, which does not open the device), as aurora-diag does. Each
    hit records the DRM client id from fdinfo. Other users' processes are not
    visible without privilege, so an empty result covers this user only."""
    users = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        fd_dir = f"/proc/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                st = os.stat(f"{fd_dir}/{fd}")
            except OSError:
                continue
            if not stat.S_ISCHR(st.st_mode) or st.st_rdev != dev_rdev:
                continue
            client = None
            try:
                for line in Path(f"/proc/{pid}/fdinfo/{fd}").read_text().splitlines():
                    if line.startswith("drm-client-id:"):
                        client = int(line.split(":", 1)[1])
            except (OSError, ValueError):
                pass
            users.append({"pid": int(pid), "fd": int(fd), "drm_client_id": client})
    return users


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="also write the report to this new file")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    r = {"sample_unix": time.time(), "opened_device": False, "ioctls": 0, "writes": 0}
    fails = []

    def check(name, ok, detail=None):
        r.setdefault("checks", {})[name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            fails.append(name)

    try:
        compat = text("/sys/firmware/devicetree/base/compatible").split("\0")
    except OSError as e:
        print(json.dumps({"error": "device tree not readable", "detail": str(e)}))
        return 2
    r["board"] = compat
    if "apple,j716c" not in compat or "apple,t6050" not in compat:
        print(json.dumps({"error": "not a J716c/T6050", "compatible": compat}))
        return 2
    r["release"] = os.uname().release
    check("kernel_build_58", r["release"] == RELEASE, r["release"])

    # Module identity (file hashes) and binding.
    mods = {}
    for name, want in MODULES.items():
        p = MODDIR / name
        got = sha256(p) if p.exists() else None
        mods[name] = {"sha256": got, "pinned": got == want}
    r["modules"] = mods
    check("module_hashes_match_build_58", all(m["pinned"] for m in mods.values()))
    check("ane_t6021_loaded", Path("/sys/module/ane_t6021").is_dir())

    # Device tree: preloaded firmware and reserved memory exist.
    check("dt_compatible_t6050_ane", text(DT_NODE / "compatible").rstrip("\0") == "apple,t6050-ane")
    check("dt_firmware_preloaded", (DT_NODE / "apple,firmware-preloaded").exists())
    rm = sorted(x.name for x in Path("/sys/firmware/devicetree/base/reserved-memory").iterdir()
                if x.name.startswith("ane-firmware"))
    check("dt_reserved_ane_firmware", len(rm) == 2, rm)

    # sysfs (software state only; see the build-58 show() functions).
    ue = dict(l.split("=", 1) for l in text(SYSDEV / "uevent").splitlines())
    drv = (SYSDEV / "driver").resolve().name
    stage = text(SYSDEV / "firmware_stage")
    wedged = text(SYSDEV / "wedged")
    stats = dict(l.split() for l in text(SYSDEV / "ane_stats").splitlines())
    pm = text(SYSDEV / "power/runtime_status")
    r["sysfs"] = {"driver": drv, "of_compatible": ue.get("OF_COMPATIBLE_0"), "firmware_stage": stage,
                  "wedged": wedged, "ane_stats": stats, "runtime_status": pm,
                  "of_fullname": ue.get("OF_FULLNAME")}
    check("driver_bound", drv == "ane_t6021" and ue.get("OF_COMPATIBLE_0") == "apple,t6050-ane")
    check("firmware_stage_known", stage in STAGES, stage)
    check("not_quarantined", stage != "quarantined" and wedged == "0", {"stage": stage, "wedged": wedged})
    r["state"] = ("pre-bring-up" if stage == "probe" and stats.get("jobs") == "0"
                  else "brought-up" if stage == "program" else stage)

    # Device node: stat and access only.
    st = os.stat(DEV)
    major, minor = map(int, text(Path("/sys/class/accel/accel0/dev")).split(":"))
    r["node"] = {"mode": oct(stat.S_IMODE(st.st_mode)), "uid": st.st_uid, "gid": st.st_gid,
                 "rdev": f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}",
                 "user_rw_permitted": os.access(DEV, os.R_OK | os.W_OK)}
    check("node_is_char_device", stat.S_ISCHR(st.st_mode) and (os.major(st.st_rdev), os.minor(st.st_rdev)) == (major, minor))
    r["node"]["visible_holders"] = node_users(st.st_rdev)
    check("no_visible_holder", not r["node"]["visible_holders"], r["node"]["visible_holders"])

    # Kernel log for this boot.
    rc, lines = kernel_log()
    r["kernel_log"] = lines
    joined = "\n".join(lines)
    m = re.search(r"firmware ([0-9.]+ [0-9A-Z/]+), TEXT code sha256 ([0-9a-f]{64}) \(code pin\)", joined)
    r["firmware"] = {"build": m.group(1) if m else None, "code_sha256": m.group(2) if m else None,
                     "pin": CODE_PINS.get(m.group(2)) if m else None}
    check("journal_readable", rc == 0 and bool(lines))
    check("firmware_code_pin_matches_driver", bool(m) and m.group(2) in CODE_PINS, r["firmware"])
    check("loader_handoff_verified", "loader hand-off verified" in joined)
    check("cold_probe_verified_no_writes", "raw-boot evidence and cold child power verified; no writes" in joined)
    check("abi3_node_ready", "Initialized ane 3." in joined and "accel node ready" in joined)
    # DRM version from the probe log, so a client can pick its uapi (3.2: base
    # structs only; 3.3+: GET_CAPS ext; 3.4: banks) without opening the node.
    v = re.search(r"\[drm\] Initialized ane (\d+)\.(\d+)\.(\d+)", joined)
    r["drm_version"] = ".".join(v.groups()) if v else None
    check("drm_version_3_2", r["drm_version"] == "3.2.0", r["drm_version"])
    bad = [l for l in lines if BAD.search(l.split(": ", 1)[-1])]
    check("no_ane_errors_or_warnings", not bad, bad)
    r["first_bringup_logged"] = [l for l in lines if "first bring-up" in l]

    # Power and sleep context.
    try:
        r["ac_online"] = text("/sys/class/power_supply/macsmc-ac/online") == "1"
    except OSError:
        r["ac_online"] = None
    check("ac_online", r["ac_online"] is True)
    r["failures"] = fails
    r["ready_for_owner_stage"] = "Q1" if not fails and r["state"] == "pre-bring-up" else (
        "Q2+" if not fails and r["state"] == "brought-up" else None)
    out = json.dumps(r, indent=1, sort_keys=True)
    if args.json:
        with open(args.json, "x") as f:
            f.write(out + "\n")
    if not args.quiet:
        print(out)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
