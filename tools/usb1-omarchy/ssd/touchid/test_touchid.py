#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the Touch ID kit (apply-touchid, touchid-activate, the units).

  python3 -I -B -m unittest tools/usb1-omarchy/ssd/touchid/test_touchid.py

The scripts run for real in a sandbox: system paths moved into a temporary folder, the downloads
served from this checkout and from fake packages, and the system commands answered by small
fakes. Nothing here touches the host's devices. Pin checks against the downloaded packages and
the kernel's driver skip when those private inputs are not on this machine.
"""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SCRIPT = HERE / "apply-touchid"
ACTIVATE = HERE / "touchid-activate"
INPUTS = ROOT / "build/j716c-touchid-inputs"
MODULE_COPY = ROOT / "build/touchid-study/kmod/usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/soc/apple/apple-sep.ko"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
LOGIN = ("#%PAM-1.0\n\nauth       requisite    pam_nologin.so\nauth       include      system-local-login\n"
         "account    include      system-local-login\nsession    include      system-local-login\n"
         "password   include      system-local-login\n")
TOUCHID_CONF = "# Touch ID settings (aurora-touchid-rearm).\n#require_password_after_boot = yes\n"
SYSTEM_PATHS = ("/usr/lib/modules", "/usr/lib/firmware", "/dev/disk/by-partlabel", "/dev/sep-bio",
                "/proc/device-tree", "/boot/efi", "/var/lib", "/run/ilinux-touchid", "/etc/ilinux",
                "/etc/modprobe.d", "/etc/pam.d", "/etc/aurora", "/etc/systemd/system", "/etc/udev/rules.d",
                "/usr/local/lib/ilinux", "/usr/local/bin", "/usr/local/share/doc/ilinux",
                "/sys/bus/platform/drivers", "/sys/module", "/proc/sys/kernel/random")


def load_make_command():
    spec = importlib.util.spec_from_file_location("make_command_touchid", HERE / "make_command.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pins(text):
    """{name: (url, sha256, install)} from apply-touchid's PACKAGES, with $AURORA and $ALARM expanded."""
    aurora = re.search(r"^AURORA=(\S+)$", text, re.M)[1]
    aurora_new = re.search(r"^AURORA_NEW=(\S+)$", text, re.M)[1]
    alarm = re.search(r"^ALARM=(\S+)$", text, re.M)[1]
    core = re.search(r"^ALARM_CORE=(\S+)$", text, re.M)[1]
    found = {}
    for name, url, digest, install in re.findall(r'^    "([^"|]+)\|([^"|]+)\|([0-9a-f]{64})\|([01])"$', text, re.M):
        url = url.replace("$AURORA_NEW", aurora_new).replace("$AURORA", aurora)
        found[name] = (url.replace("$ALARM_CORE", core).replace("$ALARM", alarm), digest, install)
    return found


class Package(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text()

    def test_the_scripts_parse(self):
        for script in (SCRIPT, ACTIVATE):
            subprocess.run(["/bin/bash", "-n", str(script)], check=True, timeout=5)

    def test_the_kit_files_are_pinned(self):
        make = load_make_command()
        self.assertEqual(make.pinned(self.text), self.text, "run make_command.py --pin")
        found = make.entries(self.text)
        self.assertEqual(len(found), 10)
        self.assertEqual(found[0][3], "SELF")
        for target, mode, path, digest in found[1:]:
            self.assertEqual(sha((ROOT / path).read_bytes()), digest, path)
            self.assertTrue(target.startswith(("/etc/", "/usr/local/")), target)

    def test_one_paste_line(self):
        line = load_make_command().command(COMMIT)
        self.assertIn(f"/nickyrice04/ilinux/{COMMIT}/tools/usb1-omarchy/ssd/touchid/apply-touchid", line)
        self.assertIn(sha(SCRIPT.read_bytes()), line)
        self.assertTrue(line.endswith(f'sudo bash "$t" install {COMMIT})'))
        with self.assertRaises(ValueError):
            load_make_command().command("main")

    def test_the_packages_are_the_ones_downloaded_and_checked(self):
        sums = INPUTS / "SHA256SUMS"
        if not sums.is_file():
            self.skipTest("the downloaded packages are not on this machine")
        listed = {}
        for line in sums.read_text().splitlines():
            digest, path = line.split(maxsplit=1)
            listed[path.removeprefix("./")] = digest
        found = pins(self.text)
        folders = {"/testing-20261202.3/": "alarm-aurora-20261202.3", "/testing-20261210.1/": "alarm-aurora-20261210.1",
                   "/aarch64/extra/": "alarm-extra", "/aarch64/core/": "alarm-core"}
        for name, (url, digest, install) in found.items():
            folder = [f for key, f in folders.items() if key in url]
            self.assertEqual(len(folder), 1, url)
            self.assertEqual(listed[f"{folder[0]}/{name}"], digest, name)
            self.assertIn(f"{folder[0]}/{name}.sig", listed)
            self.assertTrue(url.endswith("/" + name), url)
        self.assertEqual({n for n, p in found.items() if p[2] == "0"}, {"openssl-4.1.1-1-aarch64.pkg.tar.xz"})
        self.assertIn("aurora-sep-host-state-1-2-any.pkg.tar.xz", found)
        self.assertNotIn("aurora-sep-1-31-any.pkg.tar.xz", found)  # the driver reads the factory records itself
        self.assertEqual(len(found), 6)

    def test_the_openssl_library_pin_is_the_packaged_file(self):
        package = INPUTS / "alarm-core/openssl-4.1.1-1-aarch64.pkg.tar.xz"
        if not package.is_file():
            self.skipTest("the downloaded packages are not on this machine")
        with tarfile.open(package) as tar:
            data = tar.extractfile("usr/lib/libcrypto.so.4").read()
        self.assertEqual(re.search(r"^OPENSSL4_SHA256=([0-9a-f]{64})", self.text, re.M)[1], sha(data))

    def test_the_driver_pin_is_the_installed_kernels(self):
        if not MODULE_COPY.is_file():
            self.skipTest("the kernel's driver is not on this machine")
        self.assertEqual(re.search(r"^MODULE_SHA256=([0-9a-f]{64})", self.text, re.M)[1], sha(MODULE_COPY.read_bytes()))

    def test_the_units_wait_for_the_owner(self):
        load = (HERE / "ilinux-touchid-load.service").read_text()
        activate = (HERE / "ilinux-touchid-activate.service").read_text()
        boot = (HERE / "aurora-touchid-boot-ilinux.conf").read_text()
        for unit in (load, activate, boot):
            self.assertIn("ConditionPathExists=/etc/ilinux/touchid-on\n", unit)
        self.assertIn("ExecStart=/usr/bin/modprobe apple_sep\n", load)
        self.assertIn("Wants=aurora-sep-host-state-repair.service\n", load)
        self.assertIn("After=local-fs.target aurora-sep-host-state-repair.service\n", load)
        repair = (HERE / "host-state-repair-ilinux.conf").read_text()
        self.assertIn("ConditionPathExists=/etc/ilinux/touchid-on\nBefore=ilinux-touchid-load.service\n", repair)
        self.assertIn("WantedBy=multi-user.target\n", load)
        self.assertIn("ExecCondition=/usr/local/lib/ilinux/touchid-activate --needed\n", activate)
        rule = (HERE / "94-ilinux-touchid.rules").read_text()
        self.assertIn('KERNEL=="sep-bio", TAG+="systemd", ENV{SYSTEMD_WANTS}+="ilinux-touchid-activate.service"', rule)
        dropin = (HERE / "fprintd-ilinux-touchid.conf").read_text()
        self.assertIn("After=ilinux-touchid-load.service ilinux-touchid-activate.service\n", dropin)
        self.assertIn("[Service]\nEnvironment=LD_LIBRARY_PATH=/usr/local/lib/ilinux/touchid/openssl4\n", dropin)

    def test_no_private_data_in_the_kit(self):
        for path in list(HERE.iterdir()) + [ROOT / "native/boot/26b131-touchid-update.md"]:
            # This test file holds made-up identifiers on purpose, to check that logs blank them.
            if path.is_file() and path.suffix != ".pyc" and not path.name.startswith("test_"):
                text = path.read_text()
                self.assertIsNone(re.search(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", text), path)
                self.assertIsNone(re.search(r"\b([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b", text), path)
                self.assertNotIn("/Users/", text, path)


class Sandbox:
    """A fake installed system under a temporary folder, and the real script run against it."""

    def __init__(self, base, diag="ready"):
        self.root = Path(base)
        self.pkgs = self.root / "fake-packages"
        self.bin = self.root / "bin"
        for path in ("proc/device-tree/soc@200000000/spi@505108000/fingerprint@0", "dev/disk/by-partlabel",
                     "usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/soc/apple", "usr/lib/firmware",
                     "etc/ilinux", "etc/pam.d", "etc/modprobe.d", "boot/efi", "var/lib", "fake-packages", "bin"):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        dt = self.root / "proc/device-tree"
        (dt / "compatible").write_bytes(b"apple,j716c\0apple,t6050\0apple,arm-platform\0")
        sensor = dt / "soc@200000000/spi@505108000/fingerprint@0"
        (sensor / "compatible").write_bytes(b"apple,mesa-fingerprint\0")
        (sensor / "firmware-name").write_bytes(b"apple/mesacal-j716c.bin\0apple/msrk-j716c.bin\0")
        (dt / "chosen").mkdir()
        (dt / "chosen/apfs-preboot-uuid").write_bytes(b"made-up volume group\0")
        self.module = b"fake apple-sep.ko"
        (self.root / "usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/soc/apple/apple-sep.ko").write_bytes(self.module)
        (self.root / "dev/disk/by-partlabel/iBootSystemContainer").write_bytes(b"iSC" * 1000)
        (self.root / "etc/ilinux/installed.json").write_text("{}\n")
        (self.root / "etc/pam.d/login").write_text(LOGIN)
        (self.root / "diag-mode").write_text(diag)
        (self.root / "proc/sys/kernel/random").mkdir(parents=True, exist_ok=True)
        (self.root / "proc/sys/kernel/random/boot_id").write_text("boot-1\n")
        (self.root / "klog.txt").write_text("")
        self.packages = {}
        for name in ("libgusb-0.4.9-2-aarch64.pkg.tar.xz", "libfprint-aurora-1.94.100-11-aarch64.pkg.tar.xz",
                     "fprintd-aurora-1.94.5-6-aarch64.pkg.tar.xz", "aurora-touchid-rearm-1-8-aarch64.pkg.tar.xz",
                     "aurora-sep-host-state-1-2-any.pkg.tar.xz"):
            data = ("fake package " + name).encode()
            (self.pkgs / name).write_bytes(data)
            self.packages[name] = (sha(data), "1")
        self.libcrypto = b"fake libcrypto.so.4"
        openssl = self.pkgs / "openssl-4.1.1-1-aarch64.pkg.tar.xz"
        with tarfile.open(openssl, "w:xz") as tar:
            info = tarfile.TarInfo("usr/lib/libcrypto.so.4")
            info.size, info.mode = len(self.libcrypto), 0o755
            tar.addfile(info, io.BytesIO(self.libcrypto))
        self.packages[openssl.name] = (sha(openssl.read_bytes()), "0")
        self.fakes()

    def fakes(self):
        r = self.root
        diag = r / "sys/bus/platform/drivers/apple_sep/502600000.sep/diag"
        fakes = {
            "id": "echo 0",
            "uname": "echo 7.3.0-1-58-ARCH",
            "findmnt": 'case "$1$2" in -noSOURCE) echo /dev/nvme0n1p4;; -noFSTYPE) [ "$3" = / ] && echo btrfs || echo vfat;; esac',
            "sha256sum": 'shasum -a 256 "$@"',
            "curl": ('out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && { out=$2; shift; }; url=$1; shift; done; '
                     'case "$url" in */nickyrice04/ilinux/*) path=${url#*/ilinux/*/}; cp "' + str(ROOT) + '/$path" "$out";; '
                     '*) cp "' + str(self.pkgs) + '/${url##*/}" "$out";; esac; '
                     '[ -e "' + str(r) + '/tamper" ] && printf x >> "$out"; exit 0'),
            "pacman": ('echo "$*" >> "' + str(r) + '/pacman.log"; case "$1" in '
                       '-Q) [ -e "' + str(r) + '/installed" ];; '
                       '-U) touch "' + str(r) + '/installed"; mkdir -p "' + str(r) + '/etc/aurora"; '
                       f"printf '%s' '{TOUCHID_CONF}' > \"{r}/etc/aurora/touchid.conf\";; "
                       '-R) rm -f "' + str(r) + '/installed";; esac'),
            "systemctl": ('echo "$*" >> "' + str(r) + '/systemctl.log"; '
                          'if [ "$1 $2" = "start ilinux-touchid-activate.service" ]; then '
                          'ILINUX_TOUCHID_NODE="' + str(r) + '/dev/sep-bio" ILINUX_TOUCHID_DRIVER="' + str(r) +
                          '/sys/bus/platform/drivers/apple_sep" ILINUX_TOUCHID_RUN="' + str(r) +
                          '/run/ilinux-touchid" ILINUX_TOUCHID_WAIT=1 ILINUX_TOUCHID_STEP=0.1 '
                          'exec /bin/bash "' + str(r) + '/usr/local/lib/ilinux/touchid-activate"; fi'),
            "udevadm": "exit 0",
            "modprobe": ('echo "$*" >> "' + str(r) + '/modprobe.log"; mode=$(cat "' + str(r) + '/diag-mode"); '
                         '[ "$mode" = noload ] && exit 1; mkdir -p "' + str(r) + '/sys/module/apple_sep" "' + str(diag) + '"; '
                         '[ "$mode" = nonode ] && exit 0; '
                         'touch "' + str(r) + '/dev/sep-bio" "' + str(r) + '/var/lib/aurora-sep-keybag.bin"; '
                         'for kv in touchid=ready sensor_attach=attached restore=empty matching=unverified '
                         'profile="T6050/J714s, K116s, J716c" xart_guard=1; do echo "${kv#*=}" > "' + str(diag) + '/${kv%%=*}"; done; '
                         '[ "$mode" = failed ] && echo failed > "' + str(diag) + '/touchid"; '
                         'base=0x0; [ "$mode" = outside ] && base=0x100000; '
                         'printf "%s\\n" "apple_sep: xART guard level 1: 10 session records exist, 0 created by Linux; the other 10 are protected" '
                         '"apple_sep 502600000.sep: xART: APFS-resolved .gl extent (base $base); 170 slots, 12 live records, max revision 3226, 0 malformed" '
                         '"apple_sep 502600000.sep: xarm: op 0x05 request_len 32 reply_status 0x00 reply_len 64" '
                         '"apple_sep 502600000.sep: xarm: op 0x06 request_len 96 reply_status 0x00 reply_len 0" '
                         '"apple_sep 502600000.sep: xarm: op 0x01 request_len 900 reply_status 0x00 reply_len 0" '
                         '"apple_sep 502600000.sep: sensor: apple/mesacal-j716c.bin is not packaged; using this Mac\'s factory calibration from its iBoot System Container, rebuilt with its seal and trust bundle" '
                         '"apple_sep 502600000.sep: sensor: apple/msrk-j716c.bin is not packaged; using this Mac\'s factory root key from its iBoot System Container, rebuilt with its seal and trust bundle" '
                         '>> "' + str(r) + '/klog.txt"; '
                         'printf "K" | dd of="' + str(r) + '/dev/disk/by-partlabel/iBootSystemContainer" bs=1 seek=10 conv=notrunc 2>/dev/null; '
                         'exit 0'),
            "blockdev": "echo 3000",
            "df": "printf 'Avail\\n 99999999999\\n'",
            "zstd": 'files=(); for a in "$@"; do case "$a" in -*) ;; *) files+=("$a");; esac; done; cat "${files[@]}"',
            "journalctl": ("printf '%s\\n' 'apple_sep 502600000.sep: xART: OS identity 01234567-89ab-cdef-0123-456789abcdef' "
                           "'apple_sep: sensor ECID 0x1234ABCD' 'usb 3-1: unrelated' 'apple_sep: link 12:34:56:78:9a:bc'; "
                           f"cat \"{r}/klog.txt\""),
            "stat": '[ -e "${@: -1}" ] && echo "1 2 3"',
        }
        for name, body in fakes.items():
            (self.bin / name).write_text("#!/bin/bash\n" + body + "\n")
            (self.bin / name).chmod(0o755)

    def script(self, tty=False, short_waits=True):
        text = SCRIPT.read_text()
        start, end = text.index("# --- pins (tests replace this block) ---"), text.index("# --- end of pins ---")
        lines = ["# --- pins (tests replace this block) ---", "PACKAGES=("]
        for name, (digest, install) in self.packages.items():
            lines.append(f'    "{name}|https://fake.example/{name}|{digest}|{install}"')
        lines += [")", "INSTALLED_PACKAGES=(libgusb libfprint-aurora fprintd-aurora aurora-touchid-rearm aurora-sep-host-state)",
                  f"OPENSSL4_SHA256={sha(self.libcrypto)}", ""]
        text = text[:start] + "\n".join(lines) + text[end:]
        text = re.sub(r"^MODULE_SHA256=\S+", f"MODULE_SHA256={sha(self.module)}", text, flags=re.M)
        text = text.replace('[ -b "$ISC" ]', '[ -e "$ISC" ]')
        if tty:
            text = text.replace("[ -t 0 ]", "[ 1 = 1 ]")
        if short_waits:
            text = text.replace("attempt < 900", "attempt < 3")
        for real in SYSTEM_PATHS:
            text = re.sub(r"(?<![\w.-])" + re.escape(real), lambda m: str(self.root) + m.group(0), text)
        return text

    def run(self, *args, tty=False, answer="", tamper=False):
        if tamper:
            (self.root / "tamper").write_text("x")
        path = self.root / "apply-touchid"
        path.write_text(self.script(tty=tty))
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "LC_ALL": "C", "HOME": str(self.root)}
        return subprocess.run(["/bin/bash", str(path), *args], input=answer, capture_output=True, text=True,
                              env=env, timeout=180)

    def read(self, path):
        return (self.root / path.lstrip("/")).read_text()

    def exists(self, path):
        return (self.root / path.lstrip("/")).exists()


class Run(unittest.TestCase):
    def test_install_places_the_kit_and_leaves_touch_id_off(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            proc = box.run("install", COMMIT)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("Touch ID itself is still off", proc.stdout)
            self.assertIn("Turn it on with: sudo ilinux-touchid on", proc.stdout)
            make = load_make_command()
            for target, mode, path, digest in make.entries(SCRIPT.read_text())[1:]:
                self.assertEqual(sha((box.root / target.lstrip("/")).read_bytes()), digest, target)
            self.assertTrue(box.exists("/usr/local/bin/ilinux-touchid"))
            self.assertFalse(box.exists("/usr/local/lib/ilinux/touchid/aurora-touchid-setup"))
            self.assertEqual((box.root / "usr/local/lib/ilinux/touchid/openssl4/libcrypto.so.4").read_bytes(), box.libcrypto)
            self.assertNotIn("openssl-4.1.1", box.read("/pacman.log"))
            self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1], "install apple_sep /bin/false")
            self.assertTrue(box.read("/etc/aurora/touchid.conf").endswith("require_password_after_boot = no\n"))
            self.assertFalse(box.exists("/etc/ilinux/touchid-on"))
            self.assertIn(COMMIT, box.read("/etc/ilinux/touchid.json"))
            pacman = box.read("/pacman.log")
            self.assertIn("-U --noconfirm --needed", pacman)
            for name in ("libgusb-", "libfprint-aurora-", "fprintd-aurora-", "aurora-touchid-rearm-", "aurora-sep-host-state-"):
                self.assertIn(name, pacman)
            self.assertNotIn("aurora-sep-1-", pacman)
            self.assertIn("enable ilinux-touchid-load.service", box.read("/systemctl.log"))
            self.assertIn("enable aurora-touchid-rearm.socket aurora-touchid-boot.service", box.read("/systemctl.log"))
            self.assertFalse(box.exists("/modprobe.log"))
            self.assertEqual(box.read("/etc/pam.d/login"), LOGIN)
            again = box.run("install", COMMIT)  # a second run changes nothing it shouldn't
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(box.read("/etc/aurora/touchid.conf").count("require_password_after_boot = no"), 1)

    def test_install_in_a_terminal_offers_to_turn_it_on(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            proc = box.run("install", COMMIT, tty=True, answer="\n")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("shares this Mac's Secure Enclave with macOS", proc.stdout)  # read -p prompts only on a terminal
            self.assertIn("Touch ID stays off.", proc.stdout)
            self.assertIn("Turn it on later with: sudo ilinux-touchid on", proc.stdout)
            self.assertFalse(box.exists("/etc/ilinux/touchid-on"))
            self.assertFalse(box.exists("/modprobe.log"))

    def test_a_tampered_download_installs_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            proc = box.run("install", COMMIT, tamper=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("differs from its pin; nothing was installed", proc.stderr)
            self.assertFalse(box.exists("/pacman.log"))
            self.assertFalse(box.exists("/usr/local/bin/ilinux-touchid"))

    def test_refusals_before_anything_changes(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            self.assertIn("full commit", box.run("install", "main").stderr)
            self.assertIn("usage", box.run().stderr)
            (box.root / "proc/device-tree/compatible").write_bytes(b"apple,j714s\0apple,t6050\0")
            self.assertIn("not the 16-inch MacBook Pro with M5 Max", box.run("install", COMMIT).stderr)
            (box.root / "proc/device-tree/compatible").write_bytes(b"apple,j716c\0apple,t6050\0")
            module = box.root / "usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/soc/apple/apple-sep.ko"
            module.write_bytes(b"other build")
            self.assertIn("not the build this kit was checked with", box.run("install", COMMIT).stderr)
            module.write_bytes(box.module)
            preboot = box.root / "proc/device-tree/chosen/apfs-preboot-uuid"
            preboot.unlink()
            self.assertIn("did not pass the volume group", box.run("install", COMMIT).stderr)
            preboot.write_bytes(b"made-up volume group\0")
            packaged = box.root / "usr/lib/firmware/apple/mesacal-j716c.bin"
            packaged.parent.mkdir(parents=True)
            packaged.write_bytes(b"someone else's file")
            self.assertIn("expects the driver to read this Mac's own factory records", box.run("install", COMMIT).stderr)
            packaged.unlink()
            allow = box.root / "var/lib/aurora-sep-xart-allow-once.bin"
            allow.write_bytes(b"AXGA")
            self.assertIn("one-time xART allowance", box.run("install", COMMIT).stderr)
            allow.unlink()
            self.assertFalse(box.exists("/pacman.log"))
            self.assertEqual(box.run("install", COMMIT).returncode, 0)

    def install(self, box):
        proc = box.run("install", COMMIT)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_on_asks_backs_up_loads_and_activates(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            self.install(box)
            proc = box.run("on", tty=True, answer="Turn on Touch ID\n")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("shares this Mac's Secure Enclave with macOS", proc.stdout)
            self.assertIn("Touch ID is on: Linux's key store exists", proc.stdout)
            self.assertIn("Checkpoint B", proc.stdout)
            self.assertIn("checkpoint 001 'before-on'", proc.stdout)
            self.assertIn("checkpoint 002 'after-on'", proc.stdout)
            self.assertIn("shared root writes 1, session-record writes 1, deletes 0", proc.stdout)
            self.assertIn("1 block(s) changed since the last checkpoint", proc.stdout)
            reports = sorted(p.name for p in (box.root / "boot/efi/ilinux-logs/touchid-evidence").iterdir())
            self.assertEqual(reports, ["001-before-on.txt", "002-after-on.txt"])
            self.assertTrue(box.exists("/etc/ilinux/touchid-on"))
            self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1],
                             "options apple_sep xart_guard=1 xarm_trace=1")
            backups = list((box.root / "var/lib/ilinux-touchid/rollback").iterdir())
            self.assertEqual(len(backups), 1)
            image = backups[0] / "iboot-system-container.img.zst"
            self.assertEqual(image.read_bytes(), b"iSC" * 1000)  # the fake zstd copies
            self.assertIn("iboot-system-container.img.zst", (backups[0] / "SHA256SUMS").read_text())
            for name in ("mesacal-j716c.bin", "msrk-j716c.bin"):
                self.assertFalse(box.exists(f"/usr/lib/firmware/apple/{name}"))  # the driver read the factory records
            self.assertIn("using this Mac's factory calibration from its iBoot System Container", proc.stdout)
            self.assertIn("using this Mac's factory root key from its iBoot System Container", proc.stdout)
            self.assertIn("sensor records this boot: this Mac's factory records used 2 time(s), refused 0", proc.stdout)
            login = box.read("/etc/pam.d/login").splitlines()
            at = login.index("auth       include      system-local-login")
            self.assertTrue(login[at + 1].startswith("# iLinux: a password at a console login re-arms Touch ID"))
            self.assertEqual(login[at + 2], "-auth      optional     pam_aurora_touchid.so")
            self.assertEqual(box.read("/run/ilinux-touchid/status"), "ready\n")
            self.assertIn("apple_sep", box.read("/modprobe.log"))
            self.assertIn("try-restart fprintd.service", box.read("/systemctl.log"))
            logs = sorted((box.root / "boot/efi/ilinux-logs").glob("touchid-*.log"))  # beside touchid-evidence/
            self.assertEqual(len(logs), 1)
            saved = logs[0].read_text()
            self.assertIn("OS identity <id>", saved)
            self.assertNotIn("01234567-89ab", saved)
            self.assertNotIn("12:34:56:78", saved)
            self.assertNotIn("1234ABCD", saved)
            self.assertNotIn("unrelated", saved)
            status = box.run("status")
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertIn("turned on: yes", status.stdout)
            self.assertIn("T6050/J714s, K116s, J716c", status.stdout)
            self.assertIn("mesacal-j716c.bin    this Mac's factory record", status.stdout)
            again = box.run("on", tty=True)
            self.assertIn("already on", again.stdout)

    def test_on_without_the_phrase_changes_nothing(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            self.install(box)
            proc = box.run("on", tty=True, answer="yes\n")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Touch ID stays off.", proc.stdout)
            self.assertFalse(box.exists("/etc/ilinux/touchid-on"))
            self.assertFalse(box.exists("/var/lib/ilinux-touchid/rollback"))
            self.assertFalse(box.exists("/modprobe.log"))
            self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1], "install apple_sep /bin/false")
            self.assertIn("run it in a terminal", box.run("on").stderr)

    def test_a_failed_activation_turns_it_off_again(self):
        for mode, message in (("outside", "checkpoint after turning it on said STOP"),
                              ("failed", "did not become ready (failed"),
                              ("nonode", "never appeared"),
                              ("noload", "the driver did not load")):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as base:
                box = Sandbox(base, diag=mode)
                self.install(box)
                proc = box.run("on", tty=True, answer="turn on touch id\n")
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertIn(message, proc.stderr)
                self.assertIn("Touch ID stays off from the next start", proc.stderr)
                self.assertFalse(box.exists("/etc/ilinux/touchid-on"))
                self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1],
                                 "install apple_sep /bin/false")
                self.assertEqual(box.read("/etc/pam.d/login"), LOGIN)

    def test_off_then_remove(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            self.install(box)
            self.assertEqual(box.run("on", tty=True, answer="turn on touch id\n").returncode, 0)
            refused = box.run("remove")
            self.assertIn("turn Touch ID off first", refused.stderr)
            proc = box.run("off")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse(box.exists("/etc/ilinux/touchid-on"))
            self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1], "install apple_sep /bin/false")
            self.assertEqual(box.read("/etc/pam.d/login"), LOGIN)
            self.assertTrue(box.exists("/var/lib/aurora-sep-keybag.bin"))  # Linux's key store stays
            self.assertIn("restart first", box.run("remove").stderr)  # the fake driver is still loaded
            (box.root / "sys/module/apple_sep").rmdir()
            proc = box.run("remove")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("-R --noconfirm aurora-sep-host-state aurora-touchid-rearm fprintd-aurora libfprint-aurora libgusb",
                          box.read("/pacman.log"))
            for target in ("/usr/local/bin/ilinux-touchid", "/etc/systemd/system/ilinux-touchid-load.service",
                           "/etc/systemd/system/aurora-sep-host-state-repair.service.d/50-ilinux-touchid.conf",
                           "/etc/ilinux/touchid.json", "/usr/local/lib/ilinux/touchid"):
                self.assertFalse(box.exists(target), target)
            self.assertEqual(box.read("/etc/modprobe.d/ilinux-touchid.conf").splitlines()[-1], "install apple_sep /bin/false")

    def test_an_unexpected_login_stack_is_left_alone(self):
        with tempfile.TemporaryDirectory() as base:
            box = Sandbox(base)
            changed = LOGIN.replace("account", "auth       optional     pam_extra.so\naccount", 1)
            (box.root / "etc/pam.d/login").write_text(changed)
            self.install(box)
            proc = box.run("on", tty=True, answer="turn on touch id\n")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("is not laid out as expected", proc.stderr)
            self.assertEqual(box.read("/etc/pam.d/login"), changed)


class Evidence(unittest.TestCase):
    """touchid-evidence on its own: a fake container, kernel log, driver and host files."""

    def setUp(self):
        self.base = tempfile.TemporaryDirectory()
        self.root = Path(self.base.name)
        self.isc = self.root / "isc.img"
        self.isc.write_bytes(bytes(64 * 4096))
        self.klog = self.root / "klog.txt"
        self.klog.write_text("")
        self.varlib = self.root / "varlib"
        self.varlib.mkdir()
        self.drivers = self.root / "drivers"
        self.env = {"PATH": "/usr/bin:/bin", "ILINUX_TOUCHID_ISC": str(self.isc),
                    "ILINUX_TOUCHID_DRIVER": str(self.drivers), "ILINUX_TOUCHID_STATE": str(self.root / "state"),
                    "ILINUX_TOUCHID_VARLIB": str(self.varlib), "ILINUX_TOUCHID_EFI_LOGS": str(self.root / "efi"),
                    "ILINUX_TOUCHID_KLOG_FILE": str(self.klog), "ILINUX_TOUCHID_BOOT_ID": "boot-1"}

    def tearDown(self):
        self.base.cleanup()

    def driver(self, **values):
        diag = self.drivers / "502600000.sep/diag"
        diag.mkdir(parents=True, exist_ok=True)
        base = {"xart_guard": "1", "touchid": "ready", "restore": "empty", "matching": "unverified",
                "xart_guard_refusals": "0", "xarm_failures": "0"}
        for name, value in dict(base, **values).items():
            (diag / name).write_text(value + "\n")

    def log(self, *lines):
        with self.klog.open("a") as out:
            out.write("".join(line + "\n" for line in lines))

    def poke(self, offset):
        with self.isc.open("r+b") as out:
            out.seek(offset)
            out.write(b"X")

    def run_evidence(self, label, **env):
        return subprocess.run([sys.executable, "-I", "-B", str(HERE / "touchid-evidence"), label],
                              capture_output=True, text=True, env=dict(self.env, **env), timeout=180)

    STORE = ("apple_sep: xART guard level 1: 10 session records exist, 0 created by Linux; the other 10 are protected",
             "apple_sep x.sep: xART: APFS-resolved .gl extent (base 0x8000); 170 slots, 12 live records, max revision 7, 0 malformed")

    def test_a_keybag_creation_inside_the_gigalocker_passes(self):
        first = self.run_evidence("before-on")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("driver: not loaded", first.stdout)
        self.assertIn("first checkpoint", first.stdout)
        self.driver()
        self.log(*self.STORE, "x: xarm: op 0x06 request_len 96 reply_status 0x00 reply_len 0",
                 "x: xarm: op 0x01 request_len 900 reply_status 0x00 reply_len 0",
                 "apple_sep: xART guard: allowed one rewrite of kind-4 record 00 while Linux's identity keybag was created")
        (self.varlib / "aurora-sep-xart-owned.bin").write_bytes(bytes(32))
        self.poke(0x8000 + 100)
        second = self.run_evidence("after-on")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("shared root writes 1, session-record writes 1, deletes 0, "
                      "rewrites of records Linux did not create 1, refused 0, failed 0", second.stdout)
        self.assertIn("Linux's own xART records listed: 1", second.stdout)
        self.assertIn("1 block(s) changed since the last checkpoint", second.stdout)
        saved = json.loads((self.root / "state/evidence/002-after-on.json").read_text())
        self.assertEqual(saved["verdict"], "PASS")
        self.assertTrue((self.root / "efi/touchid-evidence/002-after-on.txt").exists())
        self.assertNotIn(" 00 ", (self.root / "efi/touchid-evidence/002-after-on.txt").read_text())

    def test_stop_rules(self):
        self.run_evidence("before-on")
        self.driver()
        self.log(*self.STORE)
        self.poke(0)  # outside the gigalocker, which starts at 0x8000
        outside = self.run_evidence("after-on")
        self.assertEqual(outside.returncode, 3)
        self.assertIn("STOP: 1 block(s) of the iBoot System Container changed outside the gigalocker", outside.stdout)
        self.driver(xart_guard_refusals="1", matching="blocked")
        self.log("apple_sep: xART guard: refused to rewrite kind-4 record 00, which this Linux install did not create",
                 "x: xarm: op 0x06 request_len 96 reply_status 0x16 reply_len 0")
        refused = self.run_evidence("after-match")
        self.assertEqual(refused.returncode, 3)
        for reason in ("diag xart_guard_refusals is 1", "the guard refused 1 request(s)", "1 xART request(s) failed",
                       "a match could not save its state"):
            self.assertIn(reason, refused.stdout)
        self.driver(xart_guard="0")
        self.assertIn("the xART guard reads 0, not 1", self.run_evidence("level").stdout)
        self.driver(restore="refused")
        self.assertIn("the enclave refused Linux's stored fingerprints", self.run_evidence("refused").stdout)
        self.driver()
        self.log("apple_sep x.sep: sensor: calibration apple/mesacal-j716c.bin is not packaged and this Mac's factory "
                 "calibration cannot be used (no seal); Touch ID is unavailable")
        self.assertIn("could not use this Mac's factory records", self.run_evidence("factory").stdout)
        (self.varlib / "aurora-sep-xart-allow-once.bin").write_bytes(b"AXGA")
        self.assertIn("a one-time xART allowance", self.run_evidence("allowance").stdout)

    def test_changes_without_the_driver_stop_and_another_boot_only_reports(self):
        self.run_evidence("one")
        self.poke(5 * 4096)
        quiet = self.run_evidence("two")
        self.assertEqual(quiet.returncode, 3)
        self.assertIn("changed while the Touch ID driver was not loaded", quiet.stdout)
        self.poke(6 * 4096)
        later = self.run_evidence("after-macos", ILINUX_TOUCHID_BOOT_ID="boot-2")
        self.assertEqual(later.returncode, 0, later.stdout)
        self.assertIn("another boot in between", later.stdout)

    def test_refuses_a_bad_label(self):
        self.assertEqual(self.run_evidence("../x").returncode, 2)


class Activate(unittest.TestCase):
    def run_activate(self, base, values, *args, node=True, wait="1"):
        root = Path(base)
        diag = root / "drivers/502600000.sep/diag"
        diag.mkdir(parents=True, exist_ok=True)
        for name, value in values.items():
            (diag / name).write_text(value + "\n")
        if node:
            (root / "sep-bio").write_text("")
        fake = root / "bin"
        fake.mkdir(exist_ok=True)
        (fake / "stat").write_text('#!/bin/bash\n[ -e "${@: -1}" ] && echo "1 2 3"\n')
        (fake / "stat").chmod(0o755)
        env = {"PATH": f"{fake}:/usr/bin:/bin", "ILINUX_TOUCHID_NODE": str(root / "sep-bio"),
               "ILINUX_TOUCHID_DRIVER": str(root / "drivers"), "ILINUX_TOUCHID_RUN": str(root / "run"),
               "ILINUX_TOUCHID_WAIT": wait, "ILINUX_TOUCHID_STEP": "0.1"}
        proc = subprocess.run(["/bin/bash", str(ACTIVATE), *args], capture_output=True, text=True, env=env, timeout=180)
        status = (root / "run/status").read_text().strip() if (root / "run/status").exists() else None
        return proc, status

    READY = {"touchid": "ready", "sensor_attach": "attached", "restore": "restored", "matching": "unverified"}

    def test_states(self):
        cases = [
            (self.READY, 0, "ready"),
            (dict(self.READY, restore="empty", matching="usable"), 0, "ready"),
            (dict(self.READY, touchid="failed"), 1, "failed"),
            (dict(self.READY, restore="unproven"), 1, "unproven"),
            (dict(self.READY, restore="refused"), 1, "refused"),
            (dict(self.READY, matching="blocked"), 1, "blocked"),
            (dict(self.READY, sensor_attach="not-ready", touchid="not-ready"), 1, "not-ready"),
            (dict(self.READY, sensor_attach="retrying", touchid="unknown"), 1, "not-ready"),  # times out
            ({"touchid": "ready"}, 1, "not-ready"),  # an older driver without the attributes
        ]
        for values, code, expected in cases:
            with self.subTest(values=values), tempfile.TemporaryDirectory() as base:
                proc, status = self.run_activate(base, values)
                self.assertEqual((proc.returncode, status), (code, expected), proc.stderr)

    def test_needed_and_missing_node(self):
        with tempfile.TemporaryDirectory() as base:
            self.assertEqual(self.run_activate(base, self.READY, "--needed")[0].returncode, 0)
            self.run_activate(base, self.READY)
            self.assertEqual(self.run_activate(base, self.READY, "--needed")[0].returncode, 1)
        with tempfile.TemporaryDirectory() as base:
            proc, status = self.run_activate(base, self.READY, node=False)
            self.assertEqual((proc.returncode, status), (1, "not-ready"))


if __name__ == "__main__":
    unittest.main()
