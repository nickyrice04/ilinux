#!/usr/bin/python3
"""Static storage and connectivity expectations for builds 58 and 79, from local artifacts only.

    python3 -IB summit/bridge79/io/tools/expect.py > summit/bridge79/io/evidence/expect.json

Reads, never writes or loads: /usr/lib/modules/<release>/{modules.dep,modules.builtin,config} and
the I/O driver .ko files (ELF notes and .modinfo), the live 58 device tree (/proc/device-tree) and
the staged 79 DTB. For device tree nodes it keeps compatible, status and property *names*; no
property value that could hold an address, serial or calibration is printed.
"""
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
IO = HERE.parent
SUMMIT = IO.parent.parent
sys.path.insert(0, str(IO.parent / "cpu" / "tools"))
import fdt  # noqa: E402  (summit/bridge79/cpu/tools/fdt.py, read-only DT reader)

RELEASES = {"58": "7.3.0-1-58-ARCH", "79": "7.3.0-1-79-ARCH"}
DTB79 = SUMMIT / "kernel/bundles/eye79/efi/aurora/eye79/t6050-j716c-j716s.dtb"
IO_MODULES = ("nvme_apple", "apple_sart", "btrfs", "sdhci", "sdhci_pci", "mmc_core", "mmc_block",
              "apple_centauri", "apple_centauri_t6050", "btcentauri", "btcentauri_t6050", "bluetooth",
              "tps6598x", "tps6598x_core", "sn201202x", "typec", "dwc3", "dwc3_apple", "xhci_hcd",
              "xhci_plat_hcd", "xhci_pci", "thunderbolt", "phy_apple_atc", "dockchannel_hid",
              "apple_dockchannel", "hid_apple", "hid_magicmouse", "macsmc_input", "apple_rtkit_helper")
CONFIG_IO = re.compile(r"CONFIG_(USB|NVME|BLK|MMC|BT|CFG80211|MAC80211|WLAN|BTRFS|HID|INPUT|TYPEC|"
                       r"THUNDERBOLT|USB4|PCI|IOSCHED|MQ_IOSCHED|FAT|VFAT|EXFAT|DM_|MD_|LSM|IMA|"
                       r"MODULE_SIG|SECURITY_LOCKDOWN|APPLE_)")
DT_PICK = re.compile(r"nvme|ans|sart|pcie|wifi|bluetooth|mmc|sdhci|sdreader|dockchannel|mtp|hid|keyboard|"
                     r"usb-pd|tps6598|cd321x|sn2012|dwc3|atcphy|acio|usb4|typec|smc-input|macsmc-input")
DT_SECRET = re.compile(r"(?i)address|serial|uuid|mac|bd-addr|calib|antenna|cal-blob|board-type|module-instance")


def norm(name):
    return name.replace("-", "_")


def modules(release):
    base = Path("/usr/lib/modules") / release
    files = {}
    for line in (base / "modules.dep").read_text().splitlines():
        path = line.split(":", 1)[0]
        files[norm(re.sub(r"\.ko(\.\w+)?$", "", os.path.basename(path)))] = path
    builtin = {norm(re.sub(r"\.ko$", "", os.path.basename(x))) for x in
               (base / "modules.builtin").read_text().split()}
    out = {}
    for m in IO_MODULES:
        if m in files:
            out[m] = dict(packaging="module", path=files[m], **elf_info(base / files[m]))
        elif m in builtin:
            out[m] = {"packaging": "builtin"}
        else:
            out[m] = {"packaging": "absent"}
    return out


def elf_info(path):
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2:
        return {"error": "not ELF64"}
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    sections = []
    for i in range(shnum):
        b = shoff + i * shentsize
        name, kind = struct.unpack_from("<II", data, b)
        off, size = struct.unpack_from("<QQ", data, b + 0x18)
        sections.append((name, kind, off, size))
    _, _, stroff, _ = sections[shstrndx]

    def sname(n):
        end = data.index(b"\0", stroff + n)
        return data[stroff + n:end].decode()
    info = {"build_id": None, "firmware": [], "parameters": [], "aliases": 0}
    for name, kind, off, size in sections:
        blob = data[off:off + size]
        if kind == 7 and info["build_id"] is None:
            pos = 0
            while pos + 12 <= len(blob):
                namesz, descsz, ntype = struct.unpack_from("<III", blob, pos)
                pos += 12
                nm = blob[pos:pos + namesz].rstrip(b"\0")
                pos += (namesz + 3) & ~3
                desc = blob[pos:pos + descsz]
                pos += (descsz + 3) & ~3
                if nm == b"GNU" and ntype == 3:
                    info["build_id"] = desc.hex()
                    break
        elif sname(name) == ".modinfo":
            for field in blob.split(b"\0"):
                k, _, v = field.decode("utf-8", "replace").partition("=")
                if k == "firmware":
                    info["firmware"].append(v)
                elif k == "parmtype":
                    info["parameters"].append(v.split(":", 1)[0])
                elif k == "alias":
                    info["aliases"] += 1
    info["firmware"].sort()
    info["parameters"].sort()
    return info


def config(release):
    rows = {}
    for line in (Path("/usr/lib/modules") / release / "config").read_text().splitlines():
        if line.startswith("CONFIG_") and CONFIG_IO.match(line):
            k, _, v = line.partition("=")
            rows[k] = v
    return rows


def dt_summary(root):
    out = {}
    for path, node in fdt.walk(root):
        props = node["props"]
        comp = fdt.strings(props.get("compatible", b""))
        leaf = path.rsplit("/", 1)[-1]
        if not (DT_PICK.search(" ".join(comp)) or DT_PICK.search(leaf.split("@")[0])):
            continue
        if path.startswith(("/chosen", "/aliases", "/__symbols__", "/memory", "/reserved-memory")):
            continue
        out[path] = {"compatible": comp, "status": (fdt.strings(props.get("status", b"")) or ["okay"])[0],
                     "props": sorted(p for p in props if not DT_SECRET.search(p)
                                     and p not in ("compatible", "status", "phandle", "name"))}
    return out


def diff_dt(a, b):
    rows = []
    for path in sorted(set(a) | set(b)):
        x, y = a.get(path), b.get(path)
        if x is None or y is None:
            rows.append({"node": path, "change": "only_79" if x is None else "only_58",
                         "compatible": (y or x)["compatible"][:1], "status": (y or x)["status"]})
            continue
        ch = {}
        for k in ("compatible", "status"):
            if x[k] != y[k]:
                ch[k] = [x[k], y[k]]
        added, removed = sorted(set(y["props"]) - set(x["props"])), sorted(set(x["props"]) - set(y["props"]))
        if added:
            ch["props_added"] = added
        if removed:
            ch["props_removed"] = removed
        if ch:
            rows.append(dict(node=path, change="changed", **ch))
    return rows


def main():
    doc = {"schema": "eyelinux.bridge79.io.expect/1",
           "sources": {"modules": "/usr/lib/modules/<release>", "dt58": "/proc/device-tree (live 58)",
                       "dt79": str(DTB79.relative_to(SUMMIT.parent))},
           "modules": {b: modules(r) for b, r in RELEASES.items()}}
    c58, c79 = config(RELEASES["58"]), config(RELEASES["79"])
    doc["config_delta"] = {k: [c58.get(k), c79.get(k)] for k in sorted(set(c58) | set(c79)) if c58.get(k) != c79.get(k)}
    live = os.uname().release == RELEASES["58"]
    dt58 = dt_summary(fdt.load("/proc/device-tree")) if live else None
    dt79 = dt_summary(fdt.load(str(DTB79)))
    doc["dt"] = {"nodes58": len(dt58) if dt58 else None, "nodes79": len(dt79),
                 "differences": diff_dt(dt58, dt79) if dt58 else None,
                 "note": "live 58 tree includes bootloader fixups; the 79 file is the DTB before fixups"}
    m58, m79 = doc["modules"]["58"], doc["modules"]["79"]
    doc["module_delta"] = {m: {k: [m58[m].get(k), m79[m].get(k)] for k in ("packaging", "firmware", "parameters")
                               if m58[m].get(k) != m79[m].get(k)}
                           for m in IO_MODULES if any(m58[m].get(k) != m79[m].get(k)
                                                      for k in ("packaging", "firmware", "parameters"))}
    json.dump(doc, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
