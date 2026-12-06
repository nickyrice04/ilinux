#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests of the v9.2 update: python3 -I -B tools/usb1-omarchy/ssd/update-v9.2/test_update.py"""
import hashlib
import importlib.util
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SCRIPT = (HERE / "apply-update").read_text()
TOOLS = [tuple(m) for m in re.findall(r'^\s+"([^|"/\n]+)\|([^|\n]+)\|([0-9a-f]{64})"$', SCRIPT, re.M)]
VARIANTS = dict(re.findall(r'^\s+"([a-z]+)\|([0-9a-f]{64})"$', SCRIPT, re.M))
TREE_V91 = re.search(r"^TREE_V91=([0-9a-f]{64})\b", SCRIPT, re.M).group(1)
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


make = load("update_v92_command", HERE / "make_command.py")
maker = load("update_v92_tree", HERE / "make_tree.py")
fdt = maker.load_fdt(ROOT / "virtualization/jobs/096-j716c-community-kernel/fdt_read.py")


def private_v91():
    """v9.1's SSD tree, built from the private community tree, or None on other machines."""
    dt = load("update_v92_dt", ROOT / "tools/usb1-omarchy/desktop_dt.py")
    if not dt.V8_REFERENCE.is_file():
        return None
    return dt.transform_v9_ssd(dt.V8_REFERENCE.read_bytes(), hdmi=False)[0]


def cells(value):
    return struct.unpack(">%dI" % (len(value) // 4), value)


def pinned_commit():
    lines = sorted(HERE.glob("*-command.txt"))
    if not lines:
        return None
    return re.search(r"/nickyrice04/ilinux/([0-9a-f]{40})/", lines[0].read_text()).group(1)


def repo_bytes(path):
    """A file as the pinned commit holds it, or from the working tree before the lines are pinned."""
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
        self.assertEqual([(name, path.split("/")[-1]) for name, path, _ in TOOLS],
                         [("make_tree.py", "make_tree.py"), ("fdt_read.py", "fdt_read.py")])
        for name, path, digest in TOOLS:
            with self.subTest(path):
                self.assertEqual(hashlib.sha256(repo_bytes(path)).hexdigest(), digest)
        self.assertEqual(VARIANTS, maker.RESULTS)
        self.assertEqual(list(VARIANTS), list(maker.VARIANTS))
        self.assertEqual(TREE_V91, maker.V91_TREE_SHA256)
        v91 = load("update_v91_tree", ROOT / "tools/usb1-omarchy/ssd/update-v9.1/make_tree.py")
        self.assertEqual(TREE_V91, v91.V91_TREE_SHA256)

    def test_no_tree_is_published(self):
        # The community tree carries another unit's data: the trees stay under build/, and the
        # update makes v9.2's on the Mac from the installed v9.1 tree.
        self.assertEqual(sorted(HERE.glob("*.dtb")), [])
        self.assertNotIn(".dtb|", SCRIPT)


class SdReader(unittest.TestCase):
    def setUp(self):
        self.v91 = private_v91()
        if self.v91 is None:
            self.skipTest("private reference tree not on this machine")

    def test_v91_is_the_installed_tree(self):
        self.assertEqual(hashlib.sha256(self.v91).hexdigest(), maker.V91_TREE_SHA256)

    def test_the_sd_tree_is_pinned_and_changes_only_the_port(self):
        tree = maker.made(fdt, self.v91, "sd")
        before, after = dict(fdt.walk(fdt.parse(self.v91)[0])), dict(fdt.walk(fdt.parse(tree)[0]))
        self.assertEqual([p for p in after if p not in before], [maker.PORT1, maker.PORT1 + "/mmc@0,0"])
        self.assertEqual([p for p in before if p not in after], [])
        self.assertEqual(sorted(p for p in before if before[p].props != after[p].props),
                         sorted([maker.RC, maker.DART1, maker.SMC_GPIO]))
        rc, old_rc = after[maker.RC], before[maker.RC]
        self.assertEqual(set(rc.props) ^ set(old_rc.props), set())
        for name in ("reg", "reg-names", "interrupts", "interrupt-names", "iommu-map"):
            self.assertTrue(rc.props[name].startswith(old_rc.props[name]), name)  # port 0's stays first
        self.assertEqual(fdt.text(rc.props["reg-names"])[-3:], ["port1", "phy1", "intr2axi1"])
        self.assertEqual(cells(rc.props["interrupts"])[-4:], (0, 0, 0x5FB, 4))
        dart1 = after[maker.DART1]
        self.assertEqual(cells(rc.props["iommu-map"])[-4:], (0x200, cells(dart1.props["phandle"])[0], 1, 1))
        self.assertEqual(dart1.props["status"], b"okay\0")
        self.assertEqual({k: v for k, v in dart1.props.items() if k != "status"},
                         {k: v for k, v in before[maker.DART1].props.items() if k != "status"})
        smc = after[maker.SMC_GPIO]
        self.assertEqual(cells(smc.props["apple,output-commands"])[-2:], (0x00190000, 0))
        port = after[maker.PORT1]
        self.assertEqual(cells(port.props["reg"]), (0x800, 0, 0, 0, 0))
        self.assertEqual(cells(port.props["bus-range"]), (2, 2))
        self.assertEqual(cells(port.props["reset-gpios"])[1:], (0x51, 1))
        self.assertEqual(port.props["reset-gpios"][:4], after[maker.PINCTRL_AP].props["phandle"])
        self.assertEqual(port.props["pwren-gpios"], smc.props["phandle"] + struct.pack(">2I", 3, 0))
        handle = cells(port.props["phandle"])[0]
        self.assertNotIn(handle, [cells(n.props["phandle"])[0] for n in before.values() if "phandle" in n.props])
        self.assertEqual(cells(port.props["interrupt-map"])[4::9], (handle,) * 4)
        reader = after[maker.PORT1 + "/mmc@0,0"]
        self.assertEqual(reader.props, {"compatible": b"pci17a0,9755\0", "reg": struct.pack(">5I", 0x20000, 0, 0, 0, 0),
                                        "cd-inverted": b"", "wp-inverted": b""})
        # Port 0 (Wi-Fi) is untouched, and stays the controller's first child.
        self.assertEqual(after[maker.PORT0].props, before[maker.PORT0].props)
        self.assertEqual([c.name for c in fdt.parse(tree)[0].children if c.name == "pcie@1cb0000000"][0], "pcie@1cb0000000")

    def test_it_refuses_any_other_input(self):
        for other in (maker.made(fdt, self.v91, "sd"), self.v91[:-4] + b"\0\0\0\0"):
            with self.assertRaises(ValueError):
                maker.make(fdt, other, "sd")
        with self.assertRaises(ValueError):
            maker.make(fdt, self.v91, "everything")


class Hdmi(unittest.TestCase):
    def setUp(self):
        self.v91 = private_v91()
        if self.v91 is None:
            self.skipTest("private reference tree not on this machine")
        dt = sys.modules["update_v92_dt"]
        self.v9 = dt.transform_v9_ssd(dt.V8_REFERENCE.read_bytes(), hdmi=True)[0]

    def test_the_hdmi_tree_is_kit_v9s_with_the_whole_core_bank(self):
        tree = maker.made(fdt, self.v91, "hdmi")
        v9, v92, v91 = (dict(fdt.walk(fdt.parse(t)[0])) for t in (self.v9, tree, self.v91))
        self.assertEqual(list(v92), list(v91))
        self.assertEqual(sorted(p for p in v91 if v91[p].props != v92[p].props),
                         sorted([maker.HDMI_PHY, maker.HDMI_XBAR, maker.HDMI_DCP]))
        # Kit v9's wiring, byte for byte, apart from the size of the PHY's core bank.
        self.assertEqual([p for p in v9 if v9[p].props != v92[p].props], [maker.HDMI_PHY])
        old, new = v9[maker.HDMI_PHY].props, v92[maker.HDMI_PHY].props
        self.assertEqual([k for k in old if old[k] != new[k]], ["reg"])
        self.assertEqual(list(old), list(new))
        self.assertEqual(cells(old["reg"])[:4], (0x3, 0x8B000000, 0, 0x2C000))
        self.assertEqual(cells(new["reg"])[:4], (0x3, 0x8B000000, 0, 0x2C400))
        self.assertEqual(old["reg"][16:], new["reg"][16:])
        self.assertEqual(fdt.text(new["compatible"]), ["apple,t6050-dp-phy"])
        self.assertEqual(fdt.text(new["reg-names"]), list(maker.HDMI_PHY_BANKS))
        self.assertEqual(fdt.text(new["power-domain-names"]), list(maker.HDMI_PHY_DOMAINS))
        dcp = v92[maker.HDMI_DCP].props
        self.assertEqual(fdt.text(dcp["apple,connector-type"]), ["HDMI-A"])
        self.assertEqual(fdt.text(dcp["phy-names"])[0], "dp-phy")
        self.assertEqual(fdt.text(dcp["mux-control-names"])[0], "dp-xbar")
        self.assertEqual(dcp["phys"][:4], new["phandle"])
        self.assertEqual(cells(dcp["mux-controls"])[:2], (cells(v92[maker.HDMI_XBAR].props["phandle"])[0], 0))

    def test_all_is_both(self):
        both = dict(fdt.walk(fdt.parse(maker.made(fdt, self.v91, "all"))[0]))
        sd = dict(fdt.walk(fdt.parse(maker.made(fdt, self.v91, "sd"))[0]))
        hdmi = dict(fdt.walk(fdt.parse(maker.made(fdt, self.v91, "hdmi"))[0]))
        for path, node in both.items():
            # Each node is the SD tree's, or the HDMI tree's; only the crossbar's new handle and the
            # engine's reference to it move past the SD port's.
            if path in (maker.HDMI_XBAR, maker.HDMI_DCP):
                self.assertEqual(set(node.props), set(hdmi[path].props), path)
                continue
            self.assertIn(node.props, (sd.get(path, fdt.Node("")).props, hdmi.get(path, fdt.Node("")).props), path)
        handles = [cells(n.props["phandle"])[0] for n in both.values() if "phandle" in n.props]
        self.assertEqual(len(handles), len(set(handles)))
        self.assertEqual(cells(both[maker.HDMI_DCP].props["mux-controls"])[0],
                         cells(both[maker.HDMI_XBAR].props["phandle"])[0])


class Lines(unittest.TestCase):
    def test_one_paste_lines(self):
        line = make.command(COMMIT, "sd")
        self.assertEqual(line.count("\n"), 0)
        self.assertIn(hashlib.sha256(SCRIPT.encode()).hexdigest(), line)
        self.assertTrue(line.endswith(f'sudo bash "$t" {COMMIT} sd)'))
        back = make.command(COMMIT, "--revert")
        self.assertTrue(back.endswith('sudo bash "$t" --revert)'))
        self.assertIn(f"/{COMMIT}/tools/", back)  # the script still comes from the pin
        for variant in ("hdmi", "all"):
            self.assertTrue(make.command(COMMIT, variant).endswith(f'sudo bash "$t" {COMMIT} {variant})'))
        for bad in (("main", "sd"), (COMMIT, "hdmi2"), (COMMIT, "")):
            with self.assertRaises(ValueError):
                make.command(*bad)
        commit = pinned_commit()
        if commit:
            for variant in VARIANTS:
                self.assertEqual((HERE / f"update-{variant}-command.txt").read_text(),
                                 make.command(commit, variant) + "\n")
            self.assertEqual((HERE / "revert-command.txt").read_text(), make.command(commit, "--revert") + "\n")


class Run(unittest.TestCase):
    """The real script in a sandbox: system paths moved into a temporary folder, the downloads
    served from this checkout, and the system commands it asks answered by small fakes."""

    def run_script(self, base, *args, tamper=False):
        root = Path(base)
        text = SCRIPT
        for real in ("/boot/efi", "/usr/local/bin", "/etc/ilinux", "/proc/device-tree", "/sys/bus/platform/drivers",
                     "/sys/kernel/debug", "/proc/cmdline", "/proc/modules", "/sys/bus/pci/devices", "/sys/class",
                     "/sys/bus/usb/devices"):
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
                    f'path=${{url#*/ilinux/*/}}; cp "{ROOT}/$path" "$out"' + (' && printf x >> "$out"' if tamper else ""),
        }
        for name, body in fakes.items():
            (bin_dir / name).write_text("#!/bin/bash\n" + body + "\n")
            (bin_dir / name).chmod(0o755)
        script = root / "apply-update"
        script.write_text(text)
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "LC_ALL": "C", "HOME": str(root)}
        return subprocess.run(["/bin/bash", str(script), *args], capture_output=True, text=True, env=env, timeout=60)

    def tree(self, base, dtb=b"neither v9.1 nor v9.2"):
        root = Path(base)
        for path in ("boot/efi/aurora/v9", "usr/local/bin", "etc/ilinux", "home/omarchy", "sys/kernel/debug",
                     "proc/device-tree/display-subsystem", "proc/device-tree/pcie@1cb0000000/pci@0,0",
                     "sys/bus/platform/drivers/apple-pcie", "sys/bus/pci/devices/0000:01:00.1", "sys/class/drm/card0",
                     "sys/bus/usb/devices/usb1"):
            (root / path).mkdir(parents=True, exist_ok=True)
        (root / "etc/ilinux/installed.json").write_text("{}\n")
        (root / "boot/efi/aurora/v9/t6050-j716c.dtb").write_bytes(dtb)
        (root / "proc/cmdline").write_text("root=PARTUUID=1234-abcd rw\n")
        (root / "proc/modules").write_text("btrfs 1 0\n")
        (root / "sys/kernel/debug/devices_deferred").write_text("\n")
        for name, value in (("vendor", "0x106b"), ("device", "0x1902"), ("class", "0x028000")):
            (root / "sys/bus/pci/devices/0000:01:00.1" / name).write_text(value + "\n")
        report = root / "usr/local/bin/ilinux-hw-report"
        report.write_text('#!/bin/bash\necho report\necho "detail 12:34:56:78:9a:bc" > "$HOME/ilinux-hw-report.txt"\n')
        report.chmod(0o755)
        return root

    def test_install_switch_rerun_and_revert(self):
        v91 = private_v91()
        if v91 is None:
            self.skipTest("private reference tree not on this machine")
        sd = maker.made(fdt, v91, "sd")
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base, v91)
            dtb = root / "boot/efi/aurora/v9/t6050-j716c.dtb"
            proc = self.run_script(base, COMMIT, "sd")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("v9.2 (sd) is installed", proc.stdout)
            self.assertEqual((dtb.read_bytes(), Path(f"{dtb}.v9.1").read_bytes()), (sd, v91))
            self.assertIn('"variant": "sd"', (root / "etc/ilinux/update-v9.2.json").read_text())
            logs = sorted((root / "home/omarchy").glob("ilinux-logs-*"))
            self.assertEqual(len(logs), 1)
            names = sorted(f.name for f in logs[0].iterdir())
            self.assertEqual(names, ["deferred.txt", "device-tree.txt", "drivers.txt", "hw-report.txt",
                                     "ilinux-hw-report.txt", "kernel.log", "state.txt"])
            saved = "".join(f.read_text() for f in logs[0].iterdir())
            for private in ("1234-abcd", "abcd-ef01", "ABC123XYZ", "01234567-89ab", "12:34:56:78"):
                self.assertNotIn(private, saved)
            state = (logs[0] / "state.txt").read_text()
            self.assertIn("pci 0000:01:00.1 0x106b:0x1902 class 0x028000 driver \n", state)
            self.assertIn(f"device tree: {TREE_V91}", state)
            self.assertIn("/pcie@1cb0000000/pci@0,0: -; status okay", (logs[0] / "device-tree.txt").read_text())
            self.assertEqual(sorted(f.name for f in next((root / "boot/efi/ilinux-logs").iterdir()).iterdir()), names)
            # A second run on the v9.2 tree makes it again from the v9.1 copy, which it keeps.
            again = self.run_script(base, COMMIT, "sd")
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual((dtb.read_bytes(), Path(f"{dtb}.v9.1").read_bytes()), (sd, v91))
            # Switching variants: each is made from the v9.1 copy and says what to check.
            for variant, needle in (("hdmi", "HDMI-A-1"), ("all", "mmcblk0")):
                switched = self.run_script(base, COMMIT, variant)
                self.assertEqual(switched.returncode, 0, switched.stderr)
                self.assertEqual(dtb.read_bytes(), maker.made(fdt, v91, variant))
                self.assertEqual(Path(f"{dtb}.v9.1").read_bytes(), v91)
                self.assertIn(needle, switched.stdout)
            self.assertIn("revert", switched.stdout)
            self.assertIn("HDMI-A-1", switched.stdout)  # "all" lists both sets of checks
            proc = self.run_script(base, "--revert")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(dtb.read_bytes(), v91)
            self.assertFalse((root / "etc/ilinux/update-v9.2.json").exists())
            self.assertIn("v9.1's device tree is back", proc.stdout)

    def test_a_tampered_download_replaces_nothing(self):
        v91 = private_v91()
        if v91 is None:
            self.skipTest("private reference tree not on this machine")
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base, v91)
            proc = self.run_script(base, COMMIT, "sd", tamper=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("differs from its pin; nothing was replaced", proc.stderr)
            self.assertEqual((root / "boot/efi/aurora/v9/t6050-j716c.dtb").read_bytes(), v91)
            self.assertFalse((root / "boot/efi/aurora/v9/t6050-j716c.dtb.v9.1").exists())

    def test_an_unknown_tree_replaces_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.tree(base)
            proc = self.run_script(base, COMMIT, "sd")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("neither v9.1's nor a v9.2 tree", proc.stderr)
            self.assertEqual((root / "boot/efi/aurora/v9/t6050-j716c.dtb").read_bytes(), b"neither v9.1 nor v9.2")
            self.assertEqual(list((root / "home/omarchy").iterdir()), [])  # refused before saving logs

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as base:
            self.tree(base)
            self.assertIn("full commit", self.run_script(base, "main", "sd").stderr)
            self.assertIn("unknown variant", self.run_script(base, COMMIT, "hdmi2").stderr)
            self.assertIn("usage", self.run_script(base).stderr)
            self.assertIn("usage", self.run_script(base, COMMIT).stderr)
            self.assertIn("no v9.1 copy", self.run_script(base, "--revert").stderr)
            (Path(base) / "etc/ilinux/installed.json").unlink()
            self.assertIn("not the system installed", self.run_script(base, COMMIT, "sd").stderr)


if __name__ == "__main__":
    unittest.main()
