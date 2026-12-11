#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Sandbox tests for apply-v10: a fake root and EFI partition, the real tree tool, no network.

  python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd/update-v10 -p 'test_*.py'

The packaged -58 tree is private (another unit's data), so the tests that make trees read it from
build/ and skip when it isn't there. The real initramfs builder needs Linux: VM job 108 runs it.
"""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TREE = ROOT / "build/v10-inputs/extract/linux-aurora-58/usr/lib/modules/7.3.0-1-58-ARCH/dtbs/t6050-j716c.dtb"
loader = importlib.machinery.SourceFileLoader("apply_v10", str(HERE / "apply-v10"))
spec = importlib.util.spec_from_loader("apply_v10", loader)
apply = importlib.util.module_from_spec(spec)
loader.exec_module(apply)
tree_spec = importlib.util.spec_from_file_location("v10_tree_for_apply", HERE / "make_tree.py")
make_tree = importlib.util.module_from_spec(tree_spec)
tree_spec.loader.exec_module(make_tree)

UUID = "0123abcd-0000-4000-8000-0123456789ab"
BOOTARGS = "console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 root=PARTUUID=fixture"
COMMIT = "a" * 40
OLD = "7.3.0-1-51-ARCH"
ORIGINAL = {name: getattr(apply, name) for name in ("V9_STAGE2", "STAGED", "KERNEL")}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(tree, extra=()):
    """A small linux-aurora-like package: the kernel's folder and one file outside it."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as archive:
        for name, data in ((f"usr/lib/modules/{apply.RELEASE}/vmlinuz", b"KERNEL IMAGE" * 100),
                           (f"usr/lib/modules/{apply.RELEASE}/modules.dep", b""),
                           (f"usr/lib/modules/{apply.RELEASE}/dtbs/t6050-j716c.dtb", tree),
                           (f"usr/lib/modules/{apply.RELEASE}/kernel/drivers/nvme/host/nvme-apple.ko", b"MODULE"),
                           ("usr/share/somewhere-else", b"must not be unpacked")):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o644
            archive.addfile(info, io.BytesIO(data))
        for info in extra:
            archive.addfile(info)
    return buf.getvalue()


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(lambda: [setattr(apply, k, v) for k, v in ORIGINAL.items()])
        self.v9_prefix = b"AURA B19 STAGE 2" * 8
        apply.V9_STAGE2 = (len(self.v9_prefix), sha(self.v9_prefix))
        self.v9 = self.v9_prefix + (f"boot={UUID};aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;"
                                    f"aurora/v9/initramfs.cpio.gz\nchosen.bootargs={BOOTARGS}\n").encode()
        self.b20 = {"log": b"AURA B20 WITH LOG" * 9, "quiet": b"AURA B20 QUIET" * 9}
        apply.STAGED = {k: (ORIGINAL["STAGED"][k][0], len(v), sha(v)) for k, v in self.b20.items()}
        self.efi = self.root / "boot/efi"
        (self.efi / "aurora/staged").mkdir(parents=True)
        (self.efi / "aurora/stage2.bin").write_bytes(self.v9)
        for which, data in self.b20.items():
            (self.efi / apply.STAGED[which][0]).write_bytes(data)
        (self.root / "etc/ilinux").mkdir(parents=True)
        (self.root / "etc/ilinux/installed.json").write_text("{}")
        (self.root / "usr/lib/modules/7.3.0-1-51-ARCH").mkdir(parents=True)
        (self.root / "usr/lib/modules/7.3.0-1-51-ARCH/modules.dep").write_text("")
        (self.root / "etc/systemd/system/basic.target.wants").mkdir(parents=True)
        os.symlink("/usr/lib/systemd/system/linux-modules-cleanup.service",
                   self.root / "etc/systemd/system/basic.target.wants/linux-modules-cleanup.service")
        self.tree = TREE.read_bytes() if TREE.exists() else b"no tree"
        self.package = package(self.tree)
        apply.KERNEL = dict(ORIGINAL["KERNEL"], bytes=len(self.package), sha256=sha(self.package))
        self.fetched = []

    def fetch(self, url):
        self.fetched.append(url)
        if url == apply.KERNEL["url"]:
            return self.package
        for path, _ in apply.TOOLS.values():
            if url == f"{apply.REPO}/{COMMIT}/{path}":
                return (ROOT / path).read_bytes()
        raise AssertionError("unexpected download " + url)

    def system(self, uname=OLD):
        return apply.System(self.root, fetch=self.fetch, uname=uname, run=lambda argv: f"output of {argv[0]}\n",
                            initramfs=lambda root, release: (b"INITRAMFS for " + release.encode(), ["/m/nvme-apple.ko"]))

    def run_main(self, *argv, uname=OLD):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = apply.main(list(argv), system=self.system(uname))
        return code, out.getvalue(), err.getvalue()

    def in_trial(self, name):
        chosen = self.root / "proc/device-tree/chosen"
        chosen.mkdir(parents=True, exist_ok=True)
        (chosen / "aurora,trial").write_bytes(name.encode() + b"\0")
        (self.efi / "aura-try").write_text(f"spent\n{name}\n")  # Stage 1 spends it before loading


class Pins(unittest.TestCase):
    def test_the_pins_are_the_files(self):
        for name, (path, pin) in apply.TOOLS.items():
            self.assertEqual(sha((ROOT / path).read_bytes()), pin, name)
        self.assertEqual(apply.KERNEL["bytes"], 41540372)
        local = ROOT / "build/v10-inputs/alarm-aurora-testing-20261210.1/linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz"
        if local.exists():
            self.assertEqual(sha(local.read_bytes()), apply.KERNEL["sha256"])
        out = ROOT / "build/j716c-inline-candidate-v10-stage2-v1/job/out"
        for which, name in (("quiet", "v10-v10-stage2.bin"), ("log", "v10-v10-log-stage2.bin")):
            if (out / name).exists():
                self.assertEqual(sha((out / name).read_bytes()), apply.STAGED[which][2])
        script = (HERE / "stage-from-macos").read_text()
        for path, _, pin in apply.STAGED.values():
            self.assertIn(pin, script)
            self.assertIn(os.path.basename(path), script)
        self.assertIn(apply.V9_STAGE2[1], script)

    def test_trial_names_are_ones_stage1_takes(self):
        """b19's valid_fat_path: printable ASCII without ; or \\, no empty, . or .. components."""
        for variant in apply.VARIANTS:
            for quiet in (False, True):
                name = apply.stage2_name(variant, quiet)
                self.assertRegex(name, r"\A[ -:<-\[\]-~]+\Z")
                self.assertTrue(all(part not in ("", ".", "..") for part in name.split("/")))
                self.assertTrue(apply.TRIAL_NAME.fullmatch(name))
                self.assertLess(len(f"armed\n{name}\n"), 4096)

    def test_the_prepare_line_pins_this_script(self):
        """prepare-command.txt (rendered after the push) must name this script's current digest."""
        line_file = HERE / "prepare-command.txt"
        if not line_file.exists():
            self.skipTest("prepare-command.txt is rendered after the push")
        line = line_file.read_text().strip()
        self.assertIn(sha((HERE / "apply-v10").read_bytes()), line)
        commits = set(re.findall(r"/ilinux/([0-9a-f]{40})/", line)) | set(re.findall(r"prepare ([0-9a-f]{40})\)", line))
        self.assertEqual(len(commits), 1, line)
        maker = importlib.util.spec_from_file_location("v10_make_command", HERE / "make_command.py")
        module = importlib.util.module_from_spec(maker)
        maker.loader.exec_module(module)
        self.assertEqual(line, module.command(commits.pop()))

    def test_blanking(self):
        text = apply.blank("root=PARTUUID=abcd-01 fs 0123abcd-0000-4000-8000-0123456789ab "
                           "wlan aa:bb:cc:dd:ee:ff SerialNumber: C02XYZ")
        self.assertEqual(text, "root=PARTUUID=<id> fs <id> wlan <mac> SerialNumber <serial>")


@unittest.skipUnless(TREE.exists(), "the packaged -58 tree is private and not here")
class Trial(Sandbox):
    def test_prepare_arms_one_trial_and_keeps_v9(self):
        for name in apply.STALE:  # the first prepare's j714s files
            (self.efi / name).parent.mkdir(parents=True, exist_ok=True)
            (self.efi / name).write_bytes(b"old")
        code, out, err = self.run_main("prepare", COMMIT)
        self.assertEqual(code, 0, err)
        self.assertFalse(any((self.efi / name).exists() for name in apply.STALE))
        self.assertEqual((self.efi / "aurora/stage2.bin").read_bytes(), self.v9)  # v9 stays the default
        self.assertEqual((self.efi / "aurora/stage2.bin.v9").read_bytes(), self.v9)
        self.assertEqual((self.efi / "aura-try").read_text(), "armed\naurora/stage2-v10-j716s.bin\n")
        for variant in apply.VARIANTS:
            tree = (self.efi / f"aurora/v10/t6050-j716c-{variant}.dtb").read_bytes()
            self.assertEqual(sha(tree), make_tree.RESULTS[variant])
            lines = (f"boot={UUID};aurora/v10/Image.gz;aurora/v10/t6050-j716c-{variant}.dtb;"
                     f"aurora/v10/initramfs.cpio.gz\nchosen.bootargs={BOOTARGS}\n").encode()
            self.assertEqual((self.efi / f"aurora/stage2-v10-{variant}.bin").read_bytes(), self.b20["log"] + lines)
            self.assertEqual((self.efi / f"aurora/stage2-v10-{variant}-quiet.bin").read_bytes(), self.b20["quiet"] + lines)
        self.assertEqual((self.efi / "aurora/v10/initramfs.cpio.gz").read_bytes(), b"INITRAMFS for " + apply.RELEASE.encode())
        kernel = self.root / "usr/lib/modules" / apply.RELEASE
        self.assertTrue((kernel / "vmlinuz").is_file() and (kernel / "kernel/drivers/nvme/host/nvme-apple.ko").is_file())
        self.assertFalse((self.root / "usr/share/somewhere-else").exists())
        self.assertEqual((self.root / "usr/local/lib/ilinux/apply-v10").read_bytes(), (HERE / "apply-v10").read_bytes())
        wrapper = self.root / "usr/local/bin/ilinux-v10"
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("python3 -I -B /usr/local/lib/ilinux/apply-v10", wrapper.read_text())
        self.assertEqual(sorted(u.rsplit("/", 1)[1] for u in self.fetched),
                         sorted(["linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz", "make_tree.py", "fdt_read.py",
                                 "ilinux-ssd-install"]))
        record = json.loads((self.root / "etc/ilinux/update-v10.json").read_text())
        self.assertEqual((record["state"], record["armed"], record["kernel_files"]),
                         ("armed", "aurora/stage2-v10-j716s.bin", "unpacked"))
        unit = self.root / "etc/systemd/system/linux-modules-cleanup.service"
        self.assertEqual(os.readlink(unit), "/dev/null")
        self.assertFalse(os.path.lexists(self.root / "etc/systemd/system/basic.target.wants/linux-modules-cleanup.service"))
        guard = self.root / "usr/local/lib/ilinux/wait-for-display"
        self.assertTrue(os.access(guard, os.X_OK) and "apple-drm" in guard.read_text())
        self.assertIn("ExecStartPre=/usr/local/lib/ilinux/wait-for-display",
                      (self.root / "etc/systemd/system/sddm.service.d/ilinux-wait-for-display.conf").read_text())
        self.assertEqual(record["protected"]["cleanup_masked"], True)
        code, out, err = self.run_main("try", "j716s", "--quiet")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.efi / "aura-try").read_text(), "armed\naurora/stage2-v10-j716s-quiet.bin\n")
        code, out, err = self.run_main("prepare", COMMIT)  # again: the kernel is kept
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads((self.root / "etc/ilinux/update-v10.json").read_text())["kernel_files"], "kept")

    def test_prepare_wants_v9_modules(self):
        (self.root / "usr/lib/modules/7.3.0-1-51-ARCH/modules.dep").unlink()
        code, _, err = self.run_main("prepare", COMMIT)
        self.assertEqual(code, 1)
        self.assertIn("run the repair start first", err)
        self.assertFalse((self.efi / "aura-try").exists())

    def test_commit_only_in_the_trial_then_revert(self):
        self.assertEqual(self.run_main("prepare", COMMIT)[0], 0)
        code, _, err = self.run_main("commit", uname=apply.RELEASE)
        self.assertEqual(code, 1)
        self.assertIn("not a v10 trial", err)
        self.assertIn("default Stage 2 is v9", err)
        self.in_trial("aurora/stage2-v10-j716s.bin")
        code, _, err = self.run_main("commit")
        self.assertEqual(code, 1)
        self.assertIn(f"runs {OLD}", err)
        code, out, err = self.run_main("commit", uname=apply.RELEASE)
        self.assertEqual(code, 0, err)
        self.assertEqual((self.efi / "aurora/stage2.bin").read_bytes(),
                         (self.efi / "aurora/stage2-v10-j716s.bin").read_bytes())
        self.assertFalse((self.efi / "aura-try").exists())
        code, out, err = self.run_main("status", uname=apply.RELEASE)
        self.assertEqual(json.loads(out)["default"], "v10")
        code, out, err = self.run_main("revert")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.efi / "aurora/stage2.bin").read_bytes(), self.v9)
        self.assertEqual(json.loads((self.root / "etc/ilinux/update-v10.json").read_text())["state"], "reverted")

    def test_prepare_after_a_commit_wants_a_revert_first(self):
        self.assertEqual(self.run_main("prepare", COMMIT)[0], 0)
        self.in_trial("aurora/stage2-v10-j716s.bin")
        self.assertEqual(self.run_main("commit", uname=apply.RELEASE)[0], 0)
        before = {p: p.read_bytes() for p in (self.efi / "aurora/v10").iterdir()}
        code, _, err = self.run_main("prepare", COMMIT, uname=apply.RELEASE)
        self.assertEqual(code, 1)
        self.assertIn("run revert first", err)
        self.assertEqual(before, {p: p.read_bytes() for p in (self.efi / "aurora/v10").iterdir()})

    def test_commit_needs_the_v9_copy(self):
        self.assertEqual(self.run_main("prepare", COMMIT)[0], 0)
        self.in_trial("aurora/stage2-v10-j716s.bin")
        (self.efi / "aurora/stage2.bin.v9").unlink()
        code, _, err = self.run_main("commit", uname=apply.RELEASE)
        self.assertEqual(code, 1)
        self.assertIn("copy is missing", err)
        self.assertEqual((self.efi / "aurora/stage2.bin").read_bytes(), self.v9)

    def test_commit_refuses_a_changed_trial_file(self):
        self.assertEqual(self.run_main("prepare", COMMIT)[0], 0)
        self.in_trial("aurora/stage2-v10-j716s.bin")
        (self.efi / "aurora/stage2-v10-j716s.bin").write_bytes(self.b20["log"] + b"boot=elsewhere\n")
        code, _, err = self.run_main("commit", uname=apply.RELEASE)
        self.assertEqual(code, 1)
        self.assertIn("changed since this start", err)
        self.assertEqual((self.efi / "aurora/stage2.bin").read_bytes(), self.v9)

    def test_refusals_leave_the_boot_files_alone(self):
        before = {p: p.read_bytes() for p in self.efi.rglob("*") if p.is_file()}
        for argv, setup, message in (
            (("prepare", "abc"), None, "full commit"),
            (("prepare", COMMIT), lambda: (self.efi / apply.STAGED["quiet"][0]).write_bytes(b"other"), "not the pinned b20"),
            (("prepare", COMMIT), lambda: (self.efi / "aurora/stage2.bin").write_bytes(b"x" * 300), "not v9's"),
            (("try", "j716s"), None, "missing: run prepare first"),
            (("revert",), None, "no v9 copy"),
        ):
            if setup:
                setup()
            code, _, err = self.run_main(*argv)
            self.assertEqual(code, 1, argv)
            self.assertIn(message, err)
            self.assertFalse((self.efi / "aura-try").exists())
            for path, data in before.items():
                path.write_bytes(data)
        apply.KERNEL = dict(apply.KERNEL, sha256="0" * 64)
        code, _, err = self.run_main("prepare", COMMIT)
        self.assertEqual(code, 1)
        self.assertIn("kernel package", err)
        self.assertFalse((self.efi / "aura-try").exists() or (self.root / "usr/lib/modules" / apply.RELEASE).exists())

    def test_a_package_with_a_link_is_refused(self):
        link = tarfile.TarInfo(f"usr/lib/modules/{apply.RELEASE}/build")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc"
        self.package = package(self.tree, extra=[link])
        apply.KERNEL = dict(apply.KERNEL, bytes=len(self.package), sha256=sha(self.package))
        code, _, err = self.run_main("prepare", COMMIT)
        self.assertEqual(code, 1)
        self.assertIn("unexpected kernel package", err)
        self.assertFalse((self.root / "usr/lib/modules" / apply.RELEASE).exists())


class Check(Sandbox):
    def fake_boot(self, display=True, hdmi=True, sd=True, desktop="card2", online="0-17", gpu=True, roles=3,
                  handoff=None):
        r = self.root
        for n in range(roles):  # kernel -58's dwc3-apple: a role switch per port, no host until a plug
            (r / f"sys/class/usb_role/{n}.usb-role-switch").mkdir(parents=True)
            (r / f"sys/class/typec/port{n}").mkdir(parents=True)
            (r / f"sys/class/typec/port{n}-partner").mkdir(parents=True, exist_ok=True)
        if handoff:
            (r / "proc/device-tree/chosen").mkdir(parents=True, exist_ok=True)
            (r / "proc/device-tree/chosen/asahi,t6050-dcp-handoff").write_bytes(handoff.encode() + b"\0")
        for engine in ("dcp@2b2e00000", "dcp@392e00000"):
            (r / f"proc/device-tree/soc@200000000/{engine}").mkdir(parents=True, exist_ok=True)
            (r / f"proc/device-tree/soc@200000000/{engine}/compatible").write_bytes(b"apple,t6050-dcpext\0apple,dcpext\0")
        (r / "proc/device-tree/soc@200000000/dcp@48ae00000").mkdir(parents=True, exist_ok=True)
        (r / "proc/device-tree/soc@200000000/dcp@48ae00000/compatible").write_bytes(b"apple,t6050-dcp\0apple,dcp\0")
        for card, name in (("card0", "simple-framebuffer"), ("card2", "apple-drm" if display else None)):
            (r / f"sys/class/drm/{card}/device").mkdir(parents=True)
            if name:
                os.symlink(f"../../bus/platform/drivers/{name}", r / f"sys/class/drm/{card}/device/driver")
        if display:
            (r / "sys/class/drm/card2-eDP-1").mkdir(parents=True)
            (r / "sys/class/drm/card2-eDP-1/status").write_text("connected\n")
        if gpu:
            (r / "sys/class/drm/renderD128/device/of_node").mkdir(parents=True)
            (r / "sys/class/drm/renderD128/device/of_node/compatible").write_bytes(b"apple,agx-t6050\0apple,agx-g17c\0")
            os.symlink("../../bus/platform/drivers/aurora", r / "sys/class/drm/renderD128/device/driver")
        (r / "sys/devices/system/cpu").mkdir(parents=True)
        (r / "sys/devices/system/cpu/online").write_text(online + "\n")
        (r / "sys/devices/system/cpu/present").write_text("0-17\n")
        (r / "proc/4242/fd").mkdir(parents=True)
        (r / "proc/4242/comm").write_text("Hyprland\n")
        os.symlink(f"/dev/dri/{desktop}", r / "proc/4242/fd/12")
        unit = r / "etc/systemd/system/linux-modules-cleanup.service"
        if not unit.is_symlink():
            os.symlink("/dev/null", unit)
        (r / "sys/class/net/wlan0/wireless").mkdir(parents=True)
        if hdmi:
            (r / "sys/class/drm/card2-HDMI-A-1").mkdir(parents=True)
            (r / "sys/bus/platform/devices/38b000000.phy").mkdir(parents=True)
            os.symlink("../../drivers/apple-t6050-dp-phy", r / "sys/bus/platform/devices/38b000000.phy/driver")
        (r / "proc/device-tree/soc@200000000/dcp@2b2e00000/typec-routes/route@0").mkdir(parents=True)
        (r / "sys/bus/pci/devices/0000:02:00.0").mkdir(parents=True)
        (r / "sys/bus/pci/devices/0000:02:00.0/class").write_text("0x080501\n")
        if sd:
            os.symlink("../../drivers/sdhci-pci", r / "sys/bus/pci/devices/0000:02:00.0/driver")

    def test_a_good_trial_says_keep_and_saves_logs(self):
        self.fake_boot()
        self.in_trial("aurora/stage2-v10-j716s.bin")
        code, out, err = self.run_main("check", uname=apply.RELEASE)
        self.assertEqual(code, 0, err)
        self.assertIn("KEEP: run commit", out)
        self.assertIn("eDP-1 connected", out)
        logs = list((self.efi / "ilinux-logs").glob("*-v10"))
        self.assertEqual(len(logs), 1)
        self.assertEqual(sorted(p.name for p in logs[0].iterdir()), ["kernel.log", "report.txt", "state.txt", "warnings.log"])

    def test_a_desktop_on_the_boot_framebuffer_says_back(self):
        self.fake_boot(desktop="card0")
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("BACK"), rows)
        self.assertIn(("Desktop on", "FAIL", "card0 simple-framebuffer"), rows)

    def test_usb_without_a_plug_is_its_role_switches(self):
        self.fake_boot()
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("KEEP"), rows)
        usb = [row for row in rows if row[0] == "USB"][0]
        self.assertEqual(usb[:2], ("USB", "OK"))
        self.assertIn("3 role switches, 3 USB-C ports, 0 host buses", usb[2])
        self.assertIn(("External engines", "INFO", "2 enabled: dcp@2b2e00000, dcp@392e00000"), rows)

    def test_no_usb_role_switch_says_back(self):
        self.fake_boot(roles=0)
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("BACK"))

    def test_a_refused_handoff_is_a_fail_row(self):
        self.fake_boot(display=False, handoff="refused")
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertIn(("Display hand-off", "FAIL", "refused"), rows)
        self.assertTrue(verdict.startswith("BACK"))

    def test_one_cpu_says_back(self):
        self.fake_boot(online="0")
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("BACK"))
        self.assertIn(("CPUs", "FAIL", "1 of 18 online"), rows)

    def test_no_gpu_says_back(self):
        self.fake_boot(gpu=False)
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("BACK"))

    def test_no_display_says_back(self):
        self.fake_boot(display=False)
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("BACK"))

    def test_no_hdmi_says_check(self):
        self.fake_boot(hdmi=False)
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("CHECK"), rows)

    def test_no_sd_driver_says_check(self):
        self.fake_boot(sd=False)
        rows, verdict = apply.check(self.system(apply.RELEASE))
        self.assertTrue(verdict.startswith("CHECK"), rows)
        self.assertIn(("SD reader", "FAIL", "0000:02:00.0 no driver"), rows)

    def test_v9_start_says_not_v10_and_saves_nothing(self):
        self.fake_boot()
        code, out, err = self.run_main("check")
        self.assertIn("NOT V10", out)
        self.assertFalse((self.efi / "ilinux-logs").exists())

    def test_logs_of_the_previous_start(self):
        code, out, err = self.run_main("logs")
        self.assertEqual(code, 0, err)
        folders = list((self.efi / "ilinux-logs").glob("*-previous"))
        self.assertEqual(sorted(p.name for p in folders[0].iterdir()), ["kernel.log", "warnings.log"])


if __name__ == "__main__":
    unittest.main()
