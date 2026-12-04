#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests of the v9.1 update: python3 -I -B tools/usb1-omarchy/ssd/update-v9.1/test_update.py"""
import hashlib
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SCRIPT = (HERE / "apply-update").read_text()
ENTRIES = [tuple(m) for m in re.findall(r'^\s+"([^|"]+)\|([^|]+)\|([^|]+)\|([0-9a-f]{64})"$', SCRIPT, re.M)]
TOOLS = [tuple(m) for m in re.findall(r'^\s+"([^|"/]+)\|([^|]+)\|([0-9a-f]{64})"$', SCRIPT, re.M)]
PIN = dict(re.findall(r"^(TREE_V91?)=([0-9a-f]{64})\b", SCRIPT, re.M))
DCP, PHY, MUX = "/soc@200000000/dcp@2b2e00000", "/soc@200000000/phy@38b000000", "/soc@200000000/mux@38b24c000"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


make = load("update_v91_command", HERE / "make_command.py")
maker = load("update_v91_tree", HERE / "make_tree.py")


def private_trees():
    """(v9's SSD tree, v9.1's), built from the private community tree, or None on other machines."""
    dt = load("update_v91_dt", ROOT / "tools/usb1-omarchy/desktop_dt.py")
    if not dt.V8_REFERENCE.is_file():
        return None
    reference = dt.V8_REFERENCE.read_bytes()
    return dt.transform_v9_ssd(reference, hdmi=True)[0], dt.transform_v9_ssd(reference, hdmi=False)[0]


def pinned_commit():
    line = HERE / "update-command.txt"
    if not line.is_file():
        return None
    return re.search(r"/nickyrice04/ilinux/([0-9a-f]{40})/", line.read_text()).group(1)


def repo_bytes(path):
    """A file as the pinned commit holds it, or from the working tree before the line is pinned."""
    commit = pinned_commit()
    if commit is None:
        return (ROOT / path).read_bytes()
    shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{path}"], capture_output=True)
    if shown.returncode:
        raise unittest.SkipTest("the pinned commit is not in this checkout")
    return shown.stdout


class Package(unittest.TestCase):
    def test_the_script_parses_and_pins_its_files(self):
        subprocess.run(["/bin/bash", "-n", str(HERE / "apply-update")], check=True, timeout=5)
        self.assertEqual([e[0].split("/")[-1] for e in ENTRIES],
                         ["ilinux-speaker-test", "desktop-defaults", "ilinux-hw-report"])
        self.assertEqual([(name, path.split("/")[-1]) for name, path, _ in TOOLS],
                         [("make_tree.py", "make_tree.py"), ("fdt_read.py", "fdt_read.py")])
        for path, digest in [(e[2], e[3]) for e in ENTRIES] + [(e[1], e[2]) for e in TOOLS]:
            with self.subTest(path):
                self.assertEqual(hashlib.sha256(repo_bytes(path)).hexdigest(), digest)
        self.assertEqual(PIN, {"TREE_V9": maker.V9_TREE_SHA256, "TREE_V91": maker.V91_TREE_SHA256})

    def test_no_tree_is_published(self):
        # The community tree carries another unit's data: the trees stay under build/, and the
        # update makes v9.1's on the Mac from the installed v9 tree.
        self.assertEqual(sorted(HERE.glob("*.dtb")), [])
        self.assertNotIn(".dtb|", SCRIPT)

    def test_the_patch_holds_only_wiring(self):
        self.assertEqual(list(maker.PATCH), [DCP, PHY, MUX])
        replaced = {name for props in maker.PATCH.values() for name, value in props if value is not None}
        self.assertEqual(replaced, {"apple,connector-type", "phys", "phy-names", "mux-controls", "mux-control-names",
                                    "compatible", "reg", "reg-names", "#phy-cells", "apple,guest-port-reserved",
                                    "mode-switch", "orientation-switch", "mboxes", "power-domains",
                                    "power-domain-names", "status"})

    def test_the_patch_turns_v9s_tree_into_v9_1s(self):
        trees = private_trees()
        if trees is None:
            self.skipTest("private reference tree not on this machine")
        v9, v91 = trees
        fdt = maker.load_fdt(ROOT / TOOLS[1][1])
        self.assertEqual(maker.make(fdt, v9), v91)
        self.assertEqual(hashlib.sha256(v9).hexdigest(), maker.V9_TREE_SHA256)
        before, after = dict(fdt.walk(fdt.parse(v9)[0])), dict(fdt.walk(fdt.parse(v91)[0]))
        self.assertEqual([path for path in before if before[path].props != after[path].props], list(maker.PATCH))
        for other in (v91, v9[:-4] + b"\0\0\0\0"):
            with self.assertRaises(ValueError):
                maker.make(fdt, other)

    def test_the_report_is_the_ssd_kits(self):
        kit = load("update_v91_kit", ROOT / "tools/usb1-omarchy/build_kit.py")
        overlay = repo_bytes("tools/usb1-omarchy/overlay-root/" + kit.HW_REPORT).decode()
        self.assertEqual(repo_bytes(ENTRIES[2][2]).decode(), overlay.replace(kit.SSD_REPORT_ROW, kit.SSD_REPORT_ROW_SSD))

    def test_one_paste_line(self):
        line = make.command("0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(line.count("\n"), 0)
        self.assertIn(hashlib.sha256(SCRIPT.encode()).hexdigest(), line)
        self.assertTrue(line.endswith('sudo bash "$t" 0123456789abcdef0123456789abcdef01234567)'))
        back = make.command("0123456789abcdef0123456789abcdef01234567", revert=True)
        self.assertTrue(back.endswith('sudo bash "$t" --revert)'))
        self.assertIn("/0123456789abcdef0123456789abcdef01234567/tools/", back)  # the script still comes from the pin
        commit = pinned_commit()
        if commit:
            self.assertEqual((HERE / "update-command.txt").read_text(), make.command(commit) + "\n")
            self.assertEqual((HERE / "revert-command.txt").read_text(), make.command(commit, revert=True) + "\n")


class Run(unittest.TestCase):
    """The real script in a sandbox: system paths moved into a temporary folder, the downloads
    served from this checkout, and the system commands it asks answered by small fakes."""

    def run_script(self, base, *args, tamper=None):
        root = Path(base)
        text = SCRIPT
        for real in ("/boot/efi", "/usr/local/bin", "/usr/local/lib/ilinux", "/etc/ilinux", "/proc/device-tree",
                     "/sys/bus/platform/drivers", "/sys/kernel/debug", "/proc/cmdline", "/proc/modules",
                     "/sys/block", "/var/tmp"):
            # System paths only: not the same words inside repository paths (overlay-root/usr/local/bin/...).
            text = re.sub(r"(?<![\w.-])" + re.escape(real), lambda m: str(root) + m.group(0), text)
        bin_dir = root / "bin"
        bin_dir.mkdir(exist_ok=True)
        fakes = {
            "id": "echo 0", "uname": "echo 7.3.0-1-51-ARCH",
            "journalctl": "printf '%s\\n' 'kernel: root=PARTUUID=abcd-ef01' 'usb 3-1: SerialNumber: ABC123XYZ' "
                          "'BTRFS: device fsid 01234567-89ab-cdef-0123-456789abcdef devid 1' "
                          "'r8152 4-1:1.0 eth0: MAC 12:34:56:78:9a:bc'",
            "mountpoint": "exit 0", "mount": "exit 0", "chown": "exit 0",
            "ip": "echo 'enp1s0 UP 12:34:56:78:9a:bc <BROADCAST,MULTICAST,UP>'",
            "getent": f"echo 'omarchy:x:1000:1000::{root}/home/omarchy:/bin/bash'",
            "findmnt": 'case "$1$2" in -noSOURCE) echo /dev/nvme0n1p4;; -noFSTYPE) '
                       '[ "$3" = / ] && echo btrfs || echo vfat;; esac',
            "sha256sum": 'shasum -a 256 "$1"',
            "curl": f'out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; url=$1; shift; done; '
                    f'path=${{url#*/ilinux/*/}}; cp "{ROOT}/$path" "$out"' + (f' && printf x >> "$out"'
                                                                            if tamper else ""),
        }
        for name, body in fakes.items():
            (bin_dir / name).write_text("#!/bin/bash\n" + body + "\n")
            (bin_dir / name).chmod(0o755)
        report = root / "usr/local/bin/ilinux-hw-report"
        report.write_text('#!/bin/bash\necho report\necho "detail 12:34:56:78:9a:bc" > "$HOME/ilinux-hw-report.txt"\n')
        report.chmod(0o755)
        script = root / "apply-update"
        script.write_text(text)
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "LC_ALL": "C", "HOME": str(root)}
        return subprocess.run(["/bin/bash", str(script), *args], capture_output=True, text=True, env=env, timeout=30)

    def tree(self, base, dtb=b"neither v9 nor v9.1"):
        root = Path(base)
        for path in ("boot/efi/aurora/v9", "usr/local/bin", "usr/local/lib/ilinux", "etc/ilinux", "home/omarchy",
                     "proc/device-tree/display-subsystem", "sys/bus/platform/drivers/dwc3", "sys/kernel/debug",
                     "sys/block/nvme0n1/queue", "var/tmp"):
            (root / path).mkdir(parents=True, exist_ok=True)
        (root / "etc/ilinux/installed.json").write_text("{}\n")
        (root / "boot/efi/aurora/v9/t6050-j716c.dtb").write_bytes(dtb)
        (root / "usr/local/bin/ilinux-speaker-test").write_text("v9 speaker test\n")
        (root / "usr/local/lib/ilinux/desktop-defaults").write_text("v9 defaults\n")
        (root / "proc/cmdline").write_text("root=PARTUUID=1234-abcd rw\n")
        (root / "proc/modules").write_text("btrfs 1 0\n")
        (root / "sys/kernel/debug/devices_deferred").write_text("soc:dcp@2b2e00000 waiting for phy\n")
        (root / "sys/block/nvme0n1/stat").write_text(" ".join(["7"] * 17) + "\n")
        (root / "sys/block/nvme0n1/queue/write_cache").write_text("write back\n")
        (root / "sys/block/nvme0n1/queue/fua").write_text("0\n")
        return root

    def test_update_saves_logs_installs_and_reverts(self):
        trees = private_trees()
        if trees is None:
            self.skipTest("private reference tree not on this machine")
        v9, v91 = trees
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base, v9)
            dtb = root / "boot/efi/aurora/v9/t6050-j716c.dtb"
            commit = "0123456789abcdef0123456789abcdef01234567"
            proc = self.run_script(base, commit)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("v9.1 is installed", proc.stdout)
            self.assertEqual(dtb.read_bytes(), v91)
            self.assertEqual(Path(f"{dtb}.v9").read_bytes(), v9)
            for target, mode, path, digest in ENTRIES:
                placed = root / target.lstrip("/")
                self.assertEqual(hashlib.sha256(placed.read_bytes()).hexdigest(), digest, target)
                self.assertTrue(Path(str(placed) + ".v9").exists(), target)
            # A second run finds v9.1's tree in place and keeps the v9 copies.
            again = self.run_script(base, commit)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual((dtb.read_bytes(), Path(f"{dtb}.v9").read_bytes()), (v91, v9))
            self.assertEqual((root / "usr/local/bin/ilinux-speaker-test.v9").read_text(), "v9 speaker test\n")
            logs = sorted((root / "home/omarchy").glob("ilinux-logs-*"))[:1]
            self.assertEqual(len(logs), 1)
            self.assertIn("waiting for phy", (logs[0] / "deferred.txt").read_text())
            names = sorted(f.name for f in logs[0].iterdir())
            self.assertEqual(names, ["deferred.txt", "device-tree.txt", "drivers.txt", "hw-report.txt",
                                     "ilinux-hw-report.txt", "kernel.log", "state.txt"])
            saved = "".join(f.read_text() for f in logs[0].iterdir())
            for private in ("1234-abcd", "abcd-ef01", "ABC123XYZ", "01234567-89ab", "12:34:56:78"):
                self.assertNotIn(private, saved)
            self.assertIn("eth0: MAC <mac>", (logs[0] / "kernel.log").read_text())
            state = (logs[0] / "state.txt").read_text()
            self.assertRegex(state, r"sync probe: 200 synced 4 KiB writes, [0-9.]+ ms each, 0.00 drive flushes each")
            self.assertIn("nvme0n1 write_cache: write back\nnvme0n1 fua: 0\n", state)
            self.assertEqual(list((root / "var/tmp").iterdir()), [])  # the probe's file is gone
            self.assertIn("/display-subsystem: -; status okay; handoff -", (logs[0] / "device-tree.txt").read_text())
            self.assertEqual("report\n", (logs[0] / "hw-report.txt").read_text())
            copies = sorted((root / "boot/efi/ilinux-logs").iterdir())
            self.assertIn(len(copies), (1, 2))  # one per run, or one if both runs fell in the same second
            self.assertEqual(sorted(f.name for f in copies[0].iterdir()), names)
            self.assertIn(commit, (root / "etc/ilinux/update-v9.1.json").read_text())
            proc = self.run_script(base, "--revert")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(dtb.read_bytes(), v9)
            self.assertEqual((root / "usr/local/bin/ilinux-speaker-test").read_text(), "v9 speaker test\n")
            self.assertFalse((root / "etc/ilinux/update-v9.1.json").exists())

    def test_a_tampered_download_replaces_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base)
            proc = self.run_script(base, "0123456789abcdef0123456789abcdef01234567", tamper=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("differs from its pin; nothing was replaced", proc.stderr)
            self.assertEqual((root / "boot/efi/aurora/v9/t6050-j716c.dtb").read_bytes(), b"neither v9 nor v9.1")
            self.assertFalse((root / "boot/efi/aurora/v9/t6050-j716c.dtb.v9").exists())

    def test_an_unknown_tree_replaces_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base)
            proc = self.run_script(base, "0123456789abcdef0123456789abcdef01234567")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("neither v9's nor v9.1's; nothing was replaced", proc.stderr)
            self.assertEqual(sorted(p.name for p in root.rglob("*.v9")), [])
            self.assertEqual((root / "usr/local/bin/ilinux-speaker-test").read_text(), "v9 speaker test\n")

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as base:
            self.tree(base)
            self.assertIn("full commit", self.run_script(base, "main").stderr)
            self.assertIn("usage", self.run_script(base).stderr)
            (Path(base) / "etc/ilinux/installed.json").unlink()
            self.assertIn("not the system installed", self.run_script(base, "0" * 40).stderr)


if __name__ == "__main__":
    unittest.main()
