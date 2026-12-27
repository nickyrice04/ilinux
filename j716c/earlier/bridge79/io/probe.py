#!/usr/bin/python3
"""Read-only storage and connectivity snapshot for builds 58 and 79 on the J716c.

    python3 -IB summit/bridge79/io/probe.py [--expect auto|58|79] [--links] [--pretty]

One JSON object on stdout. Exit 0 pass, 1 regression, 2 unavailable. It reads /proc, /sys
and allowlisted udev keys, and runs one bounded `journalctl -k -b 0 -p notice -o json` for kernel
I/O error counts (rules apply at warning and above; notice lines prove the journal is readable).
It writes nothing, opens no device node, sends no network traffic and issues no device command.
It never reads serial numbers, NQNs, MAC or Bluetooth addresses, card CIDs, filesystem UUIDs or
labels, SSIDs or user paths, and it prints no external device names. `--links` adds PCIe link
speed and width, which the kernel reads from configuration space.

Contract: every run that is not `unavailable` emits exactly CHECK_IDS, in that order, plus
`kernel.build` first when --expect is 58 or 79 and `pcie.links` after `pcie.endpoints` with
--links. A clean 58 or 79 system passes all of them; a `skip` means a check could not be
evaluated (journal.io_errors: see journal.state), never that it passed.
See README.md for what each check protects and the 58 to 79 transition decision.
"""
import argparse
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True  # no __pycache__ even when run without -B
SCHEMA = "eyelinux.bridge79.io.probe/1"
BUDGET_S = 1.8
HERE = os.path.dirname(os.path.abspath(__file__))
SUMMIT = os.path.dirname(os.path.dirname(HERE))
RELEASES = {"7.3.0-1-58-ARCH": "58", "7.3.0-1-79-ARCH": "79"}
KERNEL_IDS = {"58": "ba9748c3cb3342c723a8046ad1f0fdb7090ea4b0",
              "79": "2389aa22acac41230190e8051893809813dcfda4"}
MODULE_IDS = {  # GNU build-ids of the packaged I/O driver modules (evidence/expect.json, tools/expect.py)
    "58": {
        "apple_centauri": "e7a900bf2eff37d13b5a720c767731ab38180270",
        "apple_centauri_t6050": "aad71b21638a0f8db983e6dc6b00acd2b454e63c",
        "apple_dockchannel": "b61ff62737062354432f2c1f9abc1963e67ae774",
        "apple_rtkit_helper": "be5f688561876889af6a65e7af24daca76439a5d",
        "apple_sart": "165608dcac90482d33c6fafa7e7ed602a836ca9a",
        "bluetooth": "bbd838d237fc77821e8b71a67a8f2e23384f484c",
        "btcentauri": "3747b8273110ee4ae1eda881041c96ec6f71452e",
        "btcentauri_t6050": "c97bfd0a7e514da8b07ad3cb3ef44487b3c52329",
        "btrfs": "b521a2bc34150cb487e2c7f09fdcf9650403ddbf",
        "dockchannel_hid": "1ccac36af23473d6b5183be624ac4cac6593a817",
        "dwc3": "bec436a4447804864bf72654caa7c022523dc36c",
        "dwc3_apple": "f46008cc53626f708ea604bd91096d94dbafca89",
        "hid_apple": "14ca98f03edeb9071f728f5b75979e7778845bc9",
        "hid_magicmouse": "608b456a3d38963941a4030cad5e779a88c359d3",
        "macsmc_input": "035b94093153b75875f9aeaf014474a4a2318db8",
        "mmc_block": "6272e953cb1c83046647ea16bf49ecb8f2482bbe",
        "mmc_core": "1cbad5ddbe847c7d52518af704a81a1550c9f7f5",
        "nvme_apple": "7536ea92ceee24ff5410be001be758e269ce075f",
        "phy_apple_atc": "ab937b7b0aac183ed5c7338405128818d30eea4d",
        "sdhci": "ec49931cea87a61b5b7aa24b744815ca05b2bbdc",
        "sdhci_pci": "bfb5ffffe44d63734b5e54a87ebe6f834e444dca",
        "sn201202x": "0b996f905ccbb62aabfd81bb76a97877303ec156",
        "thunderbolt": "77ac38bb053d160d0a5d02a93ea84c194640ce1c",
        "tps6598x": "ffde466d583240393e9445dc4d433c5978ff25e9",
        "tps6598x_core": "e6389220a4628627cd35fa153e292bf81d64b2a8",
        "typec": "19b97d6f3e9a93e6f6f9c1d8fc52faeefdc4becc",
        "xhci_plat_hcd": "2f6fae3493135576c791205fb92f0b4fb8110389",
    },
    "79": {
        "apple_centauri": "d88a858cd7fea82726680ef9420f66f3954699fe",
        "apple_centauri_t6050": "a385225ff1f55f1db27b54b29dba64216c7e5729",
        "apple_dockchannel": "a67d6903b6922da9377693cb2110c9bee96c8bb7",
        "apple_rtkit_helper": "4a50441514ec14e2317bea275b3f59b5e1451eab",
        "apple_sart": "8501072285a4260250ece77ff20b004b264a1608",
        "bluetooth": "9983a9310f6dd6ef94c2a1ff621ccc150ff17885",
        "btcentauri": "002a3deeffc97f7f340bd8105152b278891f977c",
        "btcentauri_t6050": "2f02c9a05ae3ade868fa2f37159ad58ba46928dc",
        "btrfs": "4c12bea420cec01f1f699da7f2f5befbc406b6fc",
        "dockchannel_hid": "a2681c3ba2b493b386e633d28c309cf786c72823",
        "dwc3": "94123937bfc67150a94e5fc9759098fc1af78043",
        "dwc3_apple": "dd73744db1b299f4196652a1ba2edd44f52b1fd1",
        "hid_apple": "095ebe17d1dfc2ff227fd0648fb41089467d15d2",
        "hid_magicmouse": "1a969fd266e9019b1ef16e767078e0a2eada0db8",
        "macsmc_input": "2ca145cb22175d4ee2519b38c67b06e8bf6cc7b4",
        "mmc_block": "1dab9ae3c37ca6ec7073a7db5a9ad0b40ad5bc95",
        "mmc_core": "1fd6c7fbfe7288ec3f129f17e21a1622d55e93b0",
        "nvme_apple": "a6e67eb3048bcee7989b73bb86c39ff9d1eda625",
        "phy_apple_atc": "af25c44d0aac56e2f4f550fbcb9bde98eab80036",
        "sdhci": "7b640c48c6e5acc612be1468f886187dde495ee4",
        "sdhci_pci": "e382424a3fe4c4263523b0fb57967b8e810fb7f3",
        "sn201202x": "06a7b47bd013c346ede284437aafc7051a370cdd",
        "thunderbolt": "f2af9c8ce24fccb5ab25eacb1ee7595d2ec53d83",
        "tps6598x": "55c095e2d45d81901436f860edb8aaea4f2258bc",
        "tps6598x_core": "d21a9e229212d9b5b695d608ceeffb30b409a04e",
        "typec": "284f91222f62345015a0d62df21c9fd275fd3d31",
        "xhci_hcd": "b91c572932dec2fe0f866f37bfdbac9cd9248946",
        "xhci_pci": "37a90a4b822069d9d5bd1fea8134f8bbb4b0a511",
        "xhci_plat_hcd": "6da2d19ecc6b4d33fd22ae65db5285434ac32257",
    },
}
REQUIRED_MODULES = ("nvme_apple", "apple_sart", "btrfs", "sdhci_pci", "apple_centauri_t6050", "btcentauri_t6050",
                    "sn201202x", "dwc3_apple", "dockchannel_hid", "hid_apple", "hid_magicmouse", "macsmc_input")
NOTE_PATH = "/sys/module/{}/notes/.note.gnu.build-id"
# dwc3-apple instantiates xHCI only on attach; the stack must already be loaded (58 core built in, 79 modular).
XHCI_EXPECT = {"58": {"xhci_hcd": "builtin", "xhci_plat_hcd": "module"},
               "79": {"xhci_hcd": "module", "xhci_plat_hcd": "module"}}
CHECK_IDS = ("kernel.identity", "kernel.io_modules", "storage.nvme_controller", "storage.nvme_firmware",
             "storage.nvme_namespaces", "storage.nvme_queue", "fs.root", "fs.root_options", "fs.readonly_mounts",
             "fs.efi", "fs.btrfs_errors", "fs.btrfs_space", "fs.btrfs_commit", "pcie.aer", "pcie.endpoints",
             "wifi.driver", "bluetooth.driver", "wifi.rfkill", "bluetooth.rfkill", "sd.controller", "typec.ports",
             "usb.controllers", "usb.xhci", "input.keyboard", "input.touchpad", "input.lid_switch",
             "journal.io_errors")
OPTIONAL_CHECKS = {"kernel.build": "--expect 58|79 (first)", "pcie.links": "--links (after pcie.endpoints)"}
JOURNALCTL = ("/usr/bin/journalctl", "-k", "-b", "0", "-p", "notice", "-o", "json",
              "--output-fields=MESSAGE,PRIORITY", "--no-pager")
JOURNAL_TIMEOUT_S = 0.9
JOURNAL_STATES = ("clean", "findings", "no_access", "failed", "timeout")  # first two: the journal was read
JOURNAL_NO_ACCESS = re.compile(r"(?i)insufficient permissions|not seeing messages|permission denied|"
                               r"no journal files")
WARNING = 4  # syslog priority: rules apply to warning (4) and above (0..3)
ROOT_OPTIONS = ("compress=zstd:3", "ssd", "discard=async", "space_cache=v2")
KNOWN_MOUNTS = ("/", "/home", "/.snapshots", "/boot/efi")
PCI_EXPECT = {  # DT node name of the endpoint -> driver (None = unbound on 58)
    "control@0,0": "apple_centauri_t6050", "wifi@0,1": None, "bluetooth@0,2": "btcentauri_t6050",
    "mmc@0,0": "sdhci-pci"}
NVME_FIRMWARE = "241.40.4"
GIB = 1 << 30
UDEV_INPUT_KEYS = ("ID_INPUT", "ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_TOUCHPAD", "ID_INPUT_SWITCH",
                   "ID_INPUT_TOUCHPAD_INTEGRATION", "ID_INPUT_MOUSE")
JOURNAL_RULES = (  # (subsystem, severity, pattern) on current-boot kernel messages at warning or above
    ("storage", "fail", r"nvme\S*:.*(timeout|reset|I/O error|failed|abort|refusing|quarantin|did not clear|"
                        r"disabled at panic)|blk_update_request|I/O error|apple-ans|\bsart\b.*(fail|error)"),
    ("filesystem", "fail", r"BTRFS (error|critical|warning).*(corrupt|csum|error|failed|abort|read-only)|"
                           r"BTRFS: error|forced readonly|remount.*read-only|FAT-fs \(.*\): error"),
    ("sd", "warn", r"mmc\d+:.*(error|timeout|failed|reset)|sdhci.*(error|timeout|failed)"),
    ("wifi", "warn", r"(?<!bt)centauri.*(error|fail|timeout|crash|restart|reset)|wlp\S*:.*(error|fail)"),
    ("bluetooth", "warn", r"(btcentauri|Bluetooth: hci\d).*(error|fail|timeout|reset|dropping)"),
    ("pcie", "fail", r"AER:.*(Uncorrected|Fatal)|pcieport.*(error|link down)"),
    ("radio_link", "warn", r"not back after the deep sleep|radio ASPM .* not restored|radio sleep:"),
    ("pcie_corrected", "warn", r"AER:.*Corrected"),
    ("usb_typec", "warn", r"(sn201202x|tps6598x|typec|dwc3|xhci|atcphy|usb \d+-).*(error|fail|timeout|died|"
                          r"unable|not accepting)"),
    ("input", "warn", r"(dockchannel|mtp|hid-apple|magicmouse|macsmc-input).*(error|fail|timeout|crash)"),
)
JOURNAL_DROP = re.compile(r"(?i)([0-9a-f]{2}[:-]){5}[0-9a-f]{2}|ssid|serial|uuid|label|/home/|/media/|"
                          r"product:|manufacturer:|[0-9a-f]{8}-[0-9a-f]{4}-")


class Budget(Exception):
    pass


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_journalctl():
    """The probe's only subprocess. Returns (returncode, stdout, stderr); raises on spawn failure or timeout.
    stderr is classified, never printed: it can name journal files under the machine id."""
    res = subprocess.run(JOURNALCTL, capture_output=True, timeout=JOURNAL_TIMEOUT_S, check=False, cwd="/",
                         env={"PATH": "/usr/bin", "LANG": "C", "SYSTEMD_COLORS": "0", "SYSTEMD_PAGER": ""})
    return (res.returncode, res.stdout.decode("utf-8", "replace"), res.stderr.decode("utf-8", "replace"))


def parse_journal(returncode, out, err):
    """journalctl JSON lines -> (state, [(priority, message)], detail). Seeing no kernel line at notice or
    above for the running boot means the journal was not readable: a clean log always has some."""
    if returncode != 0:
        return ("no_access" if JOURNAL_NO_ACCESS.search(err or "") else "failed"), [], f"journalctl exit {returncode}"
    entries, bad = [], 0
    for line in (out or "").splitlines():
        if not line.strip() or line.startswith("-- "):
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            bad += 1
            continue
        msg = rec.get("MESSAGE") if isinstance(rec, dict) else None
        if isinstance(msg, list):  # journald encodes non-UTF-8 messages as byte arrays
            try:
                msg = bytes(msg).decode("utf-8", "replace")
            except (TypeError, ValueError):
                msg = None
        if not isinstance(msg, str):
            continue
        try:
            prio = int(rec.get("PRIORITY"))
        except (TypeError, ValueError):
            prio = None
        entries.append((prio, msg))
    if not entries:
        if bad:
            return "failed", [], "journalctl output was not JSON"
        hint = " (journal access hint on stderr)" if JOURNAL_NO_ACCESS.search(err or "") else ""
        return "no_access", [], "no kernel message at notice or above visible for this boot" + hint
    return "read", entries, None


def sw_bits(text):
    try:
        return int(text.split()[-1], 16)
    except (AttributeError, IndexError, ValueError):
        return 0


class Probe:
    def __init__(self, root="/", journal=None, links=False):
        self.root, self.journal_text, self.links = root, journal, links
        self.checks, self.unavailable = [], []
        # Reused probes: device readiness (USB, Type-C, Wi-Fi and Bluetooth binding) and GNU build-ids.
        self.readiness = load_module("readiness", os.path.join(SUMMIT, "ane", "devices", "readiness.py"))
        self.buildid = load_module("buildid", os.path.join(SUMMIT, "bridge79", "cpu", "tools", "buildid.py"))
        self.r = self.readiness.Root(root)

    # -- reading ---------------------------------------------------------------------------
    def p(self, path):
        return path if self.root == "/" else os.path.join(self.root, path.lstrip("/"))

    def text(self, path):
        if path.startswith("/dev/"):
            raise PermissionError("device nodes are never opened")
        try:
            with open(self.p(path), "rb") as f:
                return f.read(65536).decode("utf-8", "replace").strip()
        except OSError:
            return None

    def num(self, path):
        t = self.text(path)
        return int(t) if t is not None and re.fullmatch(r"-?\d+", t) else None

    def ls(self, path):
        try:
            return sorted(os.listdir(self.p(path)))
        except OSError:
            return []

    def link(self, path):
        try:
            return os.path.basename(os.readlink(self.p(path)))
        except OSError:
            return None

    def exists(self, path):
        return os.path.exists(self.p(path))

    def check(self, cid, status, value=None, expect=None, note=None):
        row = {"id": cid, "status": status}
        if value is not None:
            row["value"] = value
        if expect is not None:
            row["expect"] = expect
        if note:
            row["note"] = note
        self.checks.append(row)

    def build_id(self, blob):
        return self.buildid.gnu_id(blob) if blob else None

    def raw(self, path):
        try:
            with open(self.p(path), "rb") as f:
                return f.read(4096)
        except OSError:
            return None

    def note_id(self, path):
        """(build_id, None) or (None, "missing" | "unreadable"); a note without a full 20-byte GNU id is
        unreadable, so a truncated or foreign note can never pass as a match."""
        try:
            with open(self.p(path), "rb") as f:
                blob = f.read(4096)
        except FileNotFoundError:
            return None, "missing"
        except OSError:
            return None, "unreadable"
        try:
            gid = self.build_id(blob)
        except Exception:  # a malformed note must not become an internal error
            gid = None
        return (gid, None) if gid and len(gid) == 40 else (None, "unreadable")

    # -- sections --------------------------------------------------------------------------
    def identity(self, expect):
        release = self.text("/proc/sys/kernel/osrelease")
        build = RELEASES.get(release)
        board = "apple,j716c" in self.r.compat("sys/firmware/devicetree/base/compatible")
        doc = {"release": release, "build": build, "board_j716c": board}
        try:
            doc["uptime_s"] = round(float(self.text("/proc/uptime").split()[0]), 2)
        except (AttributeError, IndexError, ValueError):
            self.unavailable.append("/proc/uptime unreadable")
        if not board:
            self.unavailable.append("not a J716c")
        if build is None:
            self.unavailable.append(f"kernel release {release!r} has no profile")
        if self.unavailable:
            return doc
        if expect != "auto":
            self.check("kernel.build", "pass" if expect == build else "fail", build, expect,
                       None if expect == build else "running build differs from --expect")
        kid, err = self.note_id("/sys/kernel/notes")
        self.check("kernel.identity", "pass" if kid == KERNEL_IDS[build] else "fail", kid or err, KERNEL_IDS[build])
        # Every pinned module that is loaded must be a loadable module with a readable GNU build-id equal to
        # the pin: a missing or unreadable note is refused, never skipped (79: xhci_hcd, xhci_pci too).
        pins = MODULE_IDS[build]
        problems = {"missing": [], "not_modular": [], "notes_missing": [], "notes_unreadable": [],
                    "different_build": []}
        verified = []
        for m in sorted(set(REQUIRED_MODULES) | set(pins)):
            if not self.exists(f"/sys/module/{m}"):
                if m in REQUIRED_MODULES:
                    problems["missing"].append(m)
                continue
            if m not in pins:
                continue
            if not self.exists(f"/sys/module/{m}/initstate"):
                problems["not_modular"].append(m)  # built in here, a module in this build
                continue
            gid, err = self.note_id(NOTE_PATH.format(m))
            if err:
                problems[f"notes_{err}"].append(m)
            elif gid != pins[m]:
                problems["different_build"].append(m)
            else:
                verified.append(m)
        bad = {k: v for k, v in problems.items() if v}
        self.check("kernel.io_modules", "fail" if bad else "pass", bad or len(verified),
                   "every required I/O driver loaded; every loaded pinned module modular, with a readable GNU "
                   "build-id equal to this build's")
        doc["io_modules_loaded"] = verified
        return doc

    def mounts(self):
        rows = []
        for line in (self.text("/proc/self/mounts") or "").splitlines():
            parts = line.split()
            if len(parts) >= 4:
                rows.append((parts[1].replace("\\040", " "), parts[2], parts[3].split(",")))
        return rows

    def storage(self, build):
        ctrls = [c for c in self.ls("/sys/class/nvme") if re.fullmatch(r"nvme\d+", c)]
        out = {"controllers": len(ctrls)}
        ns = {}
        if len(ctrls) != 1:
            self.check("storage.nvme_controller", "fail", len(ctrls), 1)
            self.check("storage.nvme_firmware", "skip", None, NVME_FIRMWARE, "no single NVMe controller")
            nss, prefix = [], "nvme0"
        else:
            c = f"/sys/class/nvme/{ctrls[0]}"
            ctrl = {"driver": self.link(f"{c}/device/driver"), "transport": self.text(f"{c}/transport"),
                    "state": self.text(f"{c}/state"), "firmware": self.text(f"{c}/firmware_rev"),
                    "queue_count": self.num(f"{c}/queue_count"), "io_timeout": self.num(f"{c}/io_timeout")}
            out["controller"] = ctrl
            ok = (ctrl["driver"], ctrl["transport"], ctrl["state"]) == ("nvme-apple", "apple-nvme", "live")
            self.check("storage.nvme_controller", "pass" if ok else "fail",
                       [ctrl["driver"], ctrl["transport"], ctrl["state"]], ["nvme-apple", "apple-nvme", "live"])
            self.check("storage.nvme_firmware", "pass" if ctrl["firmware"] == NVME_FIRMWARE else "warn",
                       ctrl["firmware"], NVME_FIRMWARE, None if ctrl["firmware"] == NVME_FIRMWARE else
                       "SSD firmware changed (a macOS update); re-baseline both builds")
            prefix = ctrls[0]
            nss = sorted(n for n in self.ls(c) if re.fullmatch(rf"{prefix}n\d+", n))
        for n in nss:
            q = f"/sys/block/{n}/queue"
            sched = self.text(f"{q}/scheduler") or ""
            ns[n] = {"size_gib": round((self.num(f"/sys/block/{n}/size") or 0) * 512 / GIB, 1),
                     "ro": self.num(f"/sys/block/{n}/ro"), "lbs": self.num(f"{q}/logical_block_size"),
                     "write_cache": self.text(f"{q}/write_cache"), "fua": self.num(f"{q}/fua"),
                     "discard": (self.num(f"{q}/discard_max_bytes") or 0) > 0,
                     "scheduler": (re.search(r"\[(\S+)\]", sched) or [None, None])[1]}
        out["namespaces"] = ns
        main = ns.get(f"{prefix}n1")
        ok = (len(ns) == 3 and main is not None and main["ro"] == 0 and main["size_gib"] > 64 and main["lbs"] == 4096)
        self.check("storage.nvme_namespaces", "pass" if ok else "fail",
                   {k: [v["size_gib"], v["ro"]] for k, v in ns.items()}, "3 namespaces, n1 writable, 4 KiB blocks")
        if not main:
            self.check("storage.nvme_queue", "fail", None, {"write_cache": "write back", "fua": 0, "discard": True},
                       "namespace n1 missing: flush, FUA and discard semantics unknown")
        else:
            # ANS acknowledges FUA writes still in its volatile cache (apple.c, NVME_QUIRK_BROKEN_FUA in 58
            # and 79): the block layer must see a write-back cache without FUA, so every fsync is a flush.
            ok = main["write_cache"] == "write back" and main["fua"] == 0 and main["discard"]
            self.check("storage.nvme_queue", "pass" if ok else "fail",
                       {"write_cache": main["write_cache"], "fua": main["fua"], "discard": main["discard"],
                        "scheduler": main["scheduler"]}, {"write_cache": "write back", "fua": 0, "discard": True},
                       None if ok else "flush, FUA or discard semantics changed: fsync durability and "
                       "btrfs discard=async depend on them")
        return out

    def filesystems(self):
        mounts = self.mounts()
        out = {"known": {}, "other_writable_by_type": {}}
        for mp, fs, opts in mounts:
            if mp in KNOWN_MOUNTS:
                out["known"][mp] = {"type": fs, "rw": "rw" in opts,
                                    "options": [o for o in opts if not o.startswith(("subvol", "uid=", "gid="))]}
            elif fs in ("btrfs", "ext4", "xfs", "vfat", "exfat", "f2fs", "apfs"):
                out["other_writable_by_type"][fs] = out["other_writable_by_type"].get(fs, 0) + 1
        root = out["known"].get("/")
        if root is None or root["type"] != "btrfs":
            self.check("fs.root", "fail", root and root["type"], "btrfs")
            self.check("fs.root_options", "skip", None, list(ROOT_OPTIONS), "root is not btrfs")
        else:
            self.check("fs.root", "pass" if root["rw"] else "fail", "rw" if root["rw"] else "ro", "rw",
                       None if root["rw"] else "root is read-only: btrfs aborted a transaction or a mount failed")
            missing = [o for o in ROOT_OPTIONS if o not in root["options"]]
            self.check("fs.root_options", "pass" if not missing else "warn", missing or None, list(ROOT_OPTIONS))
        ro = sorted(mp for mp, v in out["known"].items() if not v["rw"])
        self.check("fs.readonly_mounts", "pass" if not ro else "fail", ro or None, "none")
        efi = out["known"].get("/boot/efi")
        self.check("fs.efi", "pass" if efi and efi["type"] == "vfat" else "warn", efi and efi["type"], "vfat",
                   None if efi else "EFI partition not mounted: kernel and boot updates would not land")
        out["btrfs"] = self.btrfs()
        try:
            st = os.statvfs(self.p("/"))
            out["root_free_pct"] = round(100 * st.f_bavail / max(st.f_blocks, 1), 1)
        except OSError:
            out["root_free_pct"] = None
        return out

    def btrfs(self):
        fsids = [d for d in self.ls("/sys/fs/btrfs") if d != "features"]
        res = {"filesystems": len(fsids), "errors": {}, "max_commit_ms": 0, "last_commit_ms": 0}
        unalloc = []
        meta = []
        for fsid in fsids:  # the fsid is a UUID: used as a path only, never printed
            base = f"/sys/fs/btrfs/{fsid}"
            for dev in self.ls(f"{base}/devinfo"):
                for line in (self.text(f"{base}/devinfo/{dev}/error_stats") or "").splitlines():
                    k, _, v = line.partition(" ")
                    if v.strip().isdigit():
                        res["errors"][k] = res["errors"].get(k, 0) + int(v)
                if self.text(f"{base}/devinfo/{dev}/missing") == "1" or self.text(f"{base}/devinfo/{dev}/writeable") == "0":
                    res["errors"]["missing_or_readonly_device"] = res["errors"].get("missing_or_readonly_device", 0) + 1
            for line in (self.text(f"{base}/commit_stats") or "").splitlines():
                k, _, v = line.partition(" ")
                if k in ("max_commit_ms", "last_commit_ms") and v.strip().isdigit():
                    res[k] = max(res[k], int(v))
            size = 0
            for name in self.ls(f"{base}/devices"):
                blocks = self.num(f"{base}/devices/{name}/size")
                size += (blocks or 0) * 512
            alloc = sum(self.num(f"{base}/allocation/{k}/total_bytes") or 0 for k in ("data", "metadata", "system"))
            if size:
                unalloc.append(size - alloc)
            mt, mu = self.num(f"{base}/allocation/metadata/total_bytes"), self.num(f"{base}/allocation/metadata/bytes_used")
            if mt:
                meta.append(mu / mt)
        errs = {k: v for k, v in res["errors"].items() if v}
        self.check("fs.btrfs_errors", "pass" if not errs else "fail", errs or None, "all device error counters 0",
                   None if not errs else "persistent counters: review the journal, then reset with btrfs device stats -z")
        res["unallocated_gib"] = round(min(unalloc) / GIB, 1) if unalloc else None
        res["metadata_used"] = round(max(meta), 3) if meta else None
        low = unalloc and min(unalloc) < 1 * GIB
        tight = unalloc and min(unalloc) < 8 * GIB
        full_meta = meta and max(meta) > 0.9
        self.check("fs.btrfs_space", "fail" if low and full_meta else ("warn" if tight else "pass"),
                   [res["unallocated_gib"], res["metadata_used"]], "unallocated >= 8 GiB",
                   "metadata almost full with no unallocated space: ENOSPC on the next chunk" if low and full_meta
                   else None)
        self.check("fs.btrfs_commit", "pass" if res["max_commit_ms"] < 5000 else "warn", res["max_commit_ms"],
                   "< 5000 ms", None if res["max_commit_ms"] < 5000 else "a transaction commit stalled for seconds")
        return res

    def pcie(self):
        out = {}
        for d in self.ls("/sys/bus/pci/devices"):
            base = f"/sys/bus/pci/devices/{d}"
            cls = self.text(f"{base}/class") or ""
            node = self.link(f"{base}/of_node")
            row = {"class": cls[:6], "node": node, "driver": self.link(f"{base}/driver")}
            aer = {}
            for f in ("aer_dev_correctable", "aer_dev_fatal", "aer_dev_nonfatal"):
                for line in (self.text(f"{base}/{f}") or "").splitlines():
                    if line.startswith("TOTAL_"):
                        k, _, v = line.partition(" ")
                        aer[k] = int(v) if v.strip().isdigit() else None
            row["aer"] = aer
            if self.links:
                row["link"] = [self.text(f"{base}/current_link_speed"), self.text(f"{base}/max_link_speed"),
                               self.text(f"{base}/current_link_width"), self.text(f"{base}/max_link_width")]
            out[d] = row
        bad = {d: r["aer"] for d, r in out.items() if (r["aer"].get("TOTAL_ERR_FATAL") or 0) +
               (r["aer"].get("TOTAL_ERR_NONFATAL") or 0)}
        cor = {d: r["aer"].get("TOTAL_ERR_COR") for d, r in out.items() if r["aer"].get("TOTAL_ERR_COR")}
        self.check("pcie.aer", "fail" if bad else ("warn" if cor else "pass"), bad or cor or None,
                   "no AER errors since boot")
        by_node = {r["node"]: r["driver"] for r in out.values() if r["node"] in PCI_EXPECT}
        missing = sorted(set(PCI_EXPECT) - set(by_node))
        wrong = {n: drv for n, drv in by_node.items() if PCI_EXPECT[n] and drv != PCI_EXPECT[n]}
        newly = {n: drv for n, drv in by_node.items() if PCI_EXPECT[n] is None and drv}
        self.check("pcie.endpoints", "fail" if missing or wrong else ("warn" if newly else "pass"),
                   {"missing": missing, "wrong_driver": wrong, "newly_bound": newly} if missing or wrong or newly
                   else len(by_node), PCI_EXPECT)
        if self.links:
            slow = {d: r["link"] for d, r in out.items() if r["node"] in PCI_EXPECT and r["link"][0] != r["link"][1]}
            self.check("pcie.links", "warn" if slow else "pass", slow or None, "endpoints at their maximum speed")
        return out

    def radios(self):
        onboard = self.readiness.onboard_report(self.r)
        wifi, bt = onboard["wifi"], onboard["bluetooth"]
        # Association is context only (operstate), never judged: no SSID, address or traffic is read.
        oper = [self.text(f"/sys/class/net/{n}/operstate") for n in self.ls("/sys/class/net")
                if self.exists(f"/sys/class/net/{n}/phy80211")]
        rf = {}
        for r in self.ls("/sys/class/rfkill"):
            t = self.text(f"/sys/class/rfkill/{r}/type")
            rf.setdefault(t, []).append({"soft": self.num(f"/sys/class/rfkill/{r}/soft"),
                                         "hard": self.num(f"/sys/class/rfkill/{r}/hard")})
        out = {"wifi": wifi, "wifi_operstate": oper, "bluetooth": bt, "rfkill": rf}
        ok = [w["driver"] for w in wifi] == ["apple_centauri_t6050"]
        self.check("wifi.driver", "pass" if ok else "fail", [w["driver"] for w in wifi], ["apple_centauri_t6050"])
        ok = [b["driver"] for b in bt] == ["btcentauri_t6050"]
        self.check("bluetooth.driver", "pass" if ok else "fail", [b["driver"] for b in bt], ["btcentauri_t6050"])
        for kind, cid in (("wlan", "wifi.rfkill"), ("bluetooth", "bluetooth.rfkill")):
            rows = rf.get(kind, [])
            hard = any(x["hard"] for x in rows)
            soft = any(x["soft"] for x in rows)
            self.check(cid, "fail" if hard or not rows else ("warn" if soft else "pass"), rows or None,
                       "present, not blocked", "hard block: no switch exists on this board, so the driver reports it"
                       if hard else ("blocked in software (user or airplane mode)" if soft else None))
        return out

    def sd(self):
        hosts = [h for h in self.ls("/sys/class/mmc_host") if re.fullmatch(r"mmc\d+", h)]
        drivers = [self.link(f"/sys/class/mmc_host/{h}/device/driver") for h in hosts]
        cards = sum(1 for h in hosts for c in self.ls(f"/sys/class/mmc_host/{h}") if c.startswith(h + ":"))
        ok = drivers == ["sdhci-pci"]
        self.check("sd.controller", "pass" if ok else "fail", drivers, ["sdhci-pci"])
        return {"hosts": len(hosts), "drivers": drivers, "card_present": bool(cards)}

    def usb(self):
        issues = []
        rep = self.readiness.usb_report(self.r, issues)
        ports = rep["typec_ports"]
        alt = {p["port"]: len([a for a in self.ls(f"/sys/class/typec/{p['port']}")
                               if re.fullmatch(rf"{p['port']}\.\d+", a)]) for p in ports}
        drivers = sorted({p["driver"] for p in ports})
        ok = len(ports) == 4 and drivers == ["sn201202x"] and all(v == 2 for v in alt.values())
        self.check("typec.ports", "pass" if ok else "fail", {"ports": len(ports), "drivers": drivers, "altmodes": alt},
                   {"ports": 4, "drivers": ["sn201202x"], "altmodes_each": 2})
        bad = [i["id"] for i in issues if i["severity"] in ("error", "warn")]
        self.check("usb.controllers", "fail" if bad else "pass", bad or len(rep["controllers"]),
                   "every enabled dwc3/ACIO controller bound; a host-role partner has a bus")
        partners = [p for p in ports if p["partner"]]
        tb = [d for d in self.ls("/sys/bus/thunderbolt/devices") if d.startswith("domain")]
        return {"controllers": rep["controllers"], "usb_buses": rep["usb_buses"],
                "attached_devices": rep["attached_devices"], "typec_ports": len(ports), "partners": len(partners),
                "partner_roles": [[p["data_role"], p["power_role"]] for p in partners],
                "thunderbolt_domains": len(tb)}

    def packaging(self, mod):
        if not self.exists(f"/sys/module/{mod}"):
            return None
        return "module" if self.exists(f"/sys/module/{mod}/initstate") else "builtin"

    def xhci(self, build, usb):
        """dwc3-apple creates its xHCI only while a device is attached, so the host stack must be ready
        before that: `softdep dwc3_apple pre: xhci_plat_hcd` loads xhci_plat_hcd at boot. 58 builds the
        xHCI core in; 79 makes xhci_hcd (and xhci_pci) modules that xhci_plat_hcd must pull in."""
        want = XHCI_EXPECT[build]
        got = {m: self.packaging(m) for m in want}
        ok = got == want
        self.check("usb.xhci", "pass" if ok else "fail", got, want, None if ok else
                   "USB host mode would fail on the next attach: xHCI core or platform glue not loaded")
        return got

    def inputs(self):
        internal, external = [], {"usb": 0, "bluetooth": 0, "other": 0}
        for i in self.ls("/sys/class/input"):
            if not re.fullmatch(r"input\d+", i):
                continue
            base = f"/sys/class/input/{i}"
            real = os.path.realpath(self.p(base))
            if self.root != "/":
                real = real[len(os.path.realpath(self.root)):]
            if "/platform/" not in real or "/usb" in real or "bluetooth" in real or "uhid" in real:
                kind = "usb" if "/usb" in real else ("bluetooth" if "bluetooth" in real or "uhid" in real else "other")
                external[kind] += 1  # never named: Bluetooth names are often personal
                continue
            event = next((e for e in self.ls(base) if re.fullmatch(r"event\d+", e)), None)
            udev = {}
            if event:
                dev = self.text(f"{base}/{event}/dev")
                for line in (self.text(f"/run/udev/data/c{dev}") or "").splitlines():
                    k, _, v = line[2:].partition("=")
                    if line.startswith("E:") and k in UDEV_INPUT_KEYS:
                        udev[k] = v
            internal.append({"name": self.text(f"{base}/name"), "driver": self.link(f"{base}/device/driver"),
                             "sw": self.text(f"{base}/capabilities/sw"), "udev": udev})
        names = {x["name"]: x for x in internal}
        kb = names.get("Apple MTP keyboard")
        tp = names.get("Apple MTP multi-touch")
        lid = next((x for x in internal if sw_bits(x["sw"]) & 1), None)  # SW_LID is bit 0
        self.check("input.keyboard", "pass" if kb and kb["udev"].get("ID_INPUT_KEYBOARD") == "1" else "fail",
                   kb and [kb["driver"], kb["udev"].get("ID_INPUT_KEYBOARD")], ["apple", "1"])
        tp_ok = tp and tp["udev"].get("ID_INPUT_TOUCHPAD") == "1" and \
            tp["udev"].get("ID_INPUT_TOUCHPAD_INTEGRATION") == "internal"
        self.check("input.touchpad", "pass" if tp_ok else "fail",
                   tp and [tp["driver"], tp["udev"].get("ID_INPUT_TOUCHPAD"), tp["udev"].get("ID_INPUT_TOUCHPAD_INTEGRATION")],
                   ["magicmouse", "1", "internal"], None if tp_ok else
                   "libinput needs ID_INPUT_TOUCHPAD and internal integration for palm and typing rejection")
        self.check("input.lid_switch", "pass" if lid and lid["udev"].get("ID_INPUT_SWITCH") == "1" else "fail",
                   lid and [lid["name"], lid["udev"].get("ID_INPUT_SWITCH")], "SMC lid switch with udev ID_INPUT_SWITCH")
        return {"internal": [{k: x[k] for k in ("name", "driver", "udev")} for x in internal], "external": external}

    def journal(self):
        """journal.state: clean or findings when this boot's kernel journal was read; no_access, failed or
        timeout when it was not (the check is then `skip`, never `pass`)."""
        expect = "this boot's kernel journal readable; no storage, filesystem or PCIe errors"
        if self.journal_text is not None:  # fixture: journalctl JSON output, parsed exactly like a live run
            state, entries, detail = parse_journal(0, self.journal_text, "")
        else:
            try:
                state, entries, detail = parse_journal(*run_journalctl())
            except subprocess.TimeoutExpired:
                state, entries, detail = "timeout", [], f"journalctl took over {JOURNAL_TIMEOUT_S} s"
            except (OSError, subprocess.SubprocessError) as exc:
                state, entries, detail = "failed", [], f"journalctl could not run ({type(exc).__name__})"
        if state != "read":
            self.check("journal.io_errors", "skip", None, expect, f"{state}: {detail}")
            return {"state": state, "detail": detail, "entries": 0, "boot_banner": None, "counts": {},
                    "examples": {}}
        counts, examples = {}, {}
        banner = any(m.startswith("Linux version ") for _, m in entries)
        for prio, line in entries:
            if prio is None or prio > WARNING:
                continue
            for sub, sev, pat in JOURNAL_RULES:
                if re.search(pat, line, re.I):
                    counts[sub] = counts.get(sub, 0) + 1
                    if sub not in examples and not JOURNAL_DROP.search(line):
                        t = re.sub(r"input: .*? as ", "input: <name> as ", line)
                        t = re.sub(r"\[[^\]]*\]", "[<name>]", t)
                        t = re.sub(r"\b[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}(\.[0-9A-Fa-f]{4})?", "<hid>", t)
                        t = re.sub(r"0x[0-9a-fA-F]+|\b[0-9a-f]{6,}\b", "<hex>", t)
                        examples[sub] = re.sub(r"\b\d+(\.\d+)?\b", "<n>", t)[:160]
                    break
        fails = {s: n for s, n in counts.items() if dict((r[0], r[1]) for r in JOURNAL_RULES)[s] == "fail"}
        self.check("journal.io_errors", "fail" if fails else ("warn" if counts else "pass"), counts or None, expect)
        return {"state": "findings" if counts else "clean", "detail": None, "entries": len(entries),
                "boot_banner": banner, "counts": counts, "examples": examples}

    # -- run -------------------------------------------------------------------------------
    def run(self, expect="auto"):
        t0 = time.monotonic()
        doc = {"schema": SCHEMA}
        ident = self.identity(expect)
        doc["kernel"] = ident
        if self.unavailable:
            return self.finish(doc, t0)
        build = ident["build"]
        doc["storage"] = self.storage(build)
        doc["filesystems"] = self.filesystems()
        doc["pcie"] = self.pcie()
        doc["radios"] = self.radios()
        doc["sd"] = self.sd()
        doc["usb"] = self.usb()
        doc["usb"]["xhci"] = self.xhci(build, doc["usb"])
        doc["input"] = self.inputs()
        doc["journal"] = self.journal()
        doc["untested"] = untested(build, doc)
        return self.finish(doc, t0)

    def finish(self, doc, t0):
        if not self.unavailable:
            ids = [c["id"] for c in self.checks]
            core = [i for i in ids if i not in OPTIONAL_CHECKS]
            optional_ok = ("kernel.build" not in ids or ids[0] == "kernel.build") and \
                ("pcie.links" not in ids or ids[ids.index("pcie.links") - 1] == "pcie.endpoints")
            if core != list(CHECK_IDS) or len(set(ids)) != len(ids) or not optional_ok:
                self.unavailable.append("internal error: check contract")  # a probe bug is not a regression
        statuses = [c["status"] for c in self.checks]
        if self.unavailable:
            verdict, code = "unavailable", 2
            doc["unavailable"] = self.unavailable
        elif "fail" in statuses:
            verdict, code = "regression", 1
        else:
            verdict, code = "pass", 0
        doc.update(verdict=verdict, exit=code, checks=self.checks,
                   counts={s: statuses.count(s) for s in ("pass", "fail", "warn", "untested", "skip")},
                   elapsed_ms=int((time.monotonic() - t0) * 1000))
        return doc, code


def untested(build, doc):
    notes = ["Throughput, latency and fsync under load (see perf.py, manual only)",
             "Wi-Fi association, roaming and traffic; Bluetooth pairing and audio",
             "SD card read and write; Type-C hotplug, docks, displays and charging role swaps",
             "Suspend and resume of every I/O device"]
    if build == "79":
        notes += ["79 NVMe M5 policy and sleep changes (apple-m5-policy.h, apple-m5-sleep.h) under load",
                  "79 btrfs data-path changes (bio, direct I/O, ordered extents, tree log) under load and after a crash",
                  "79 SD reader power control (t6050-sdreader-power.dtsi) with a card inserted",
                  "79 USB host mode with a device attached (xHCI core is now a module)"]
    if doc.get("sd", {}).get("card_present"):
        notes.append("an SD card is inserted: only controller binding was checked, the card was not read")
    return notes


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--expect", choices=("auto", "58", "79"), default="auto")
    a.add_argument("--links", action="store_true", help="add PCIe link speed and width (config space reads)")
    a.add_argument("--pretty", action="store_true")
    a.add_argument("--root", default="/", help=argparse.SUPPRESS)          # fixtures (tests only)
    a.add_argument("--journal-file", default=None, help=argparse.SUPPRESS)  # fixtures (tests only)
    args = a.parse_args(argv)
    start = time.monotonic()

    def expired(*_):
        raise Budget()

    probe = None
    signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, BUDGET_S)
        journal = None
        if args.journal_file:
            with open(args.journal_file, "rb") as f:
                journal = f.read().decode("utf-8", "replace")
        probe = Probe(args.root, journal, args.links)
        doc, code = probe.run(args.expect)
    except Budget:
        doc, code = {"schema": SCHEMA, "verdict": "unavailable", "exit": 2,
                     "unavailable": [f"time budget {BUDGET_S} s exceeded"], "checks": []}, 2
    except Exception as exc:  # never a traceback: a probe bug must not read as a regression
        doc, code = {"schema": SCHEMA, "verdict": "unavailable", "exit": 2,
                     "unavailable": [f"internal error: {type(exc).__name__}"], "checks": []}, 2
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    doc.setdefault("elapsed_ms", int((time.monotonic() - start) * 1000))
    sys.stdout.write(json.dumps(doc, indent=1 if args.pretty else None, sort_keys=True) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
