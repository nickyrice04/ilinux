#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Assemble the Omarchy boot kit for the enrolled USB1 Lab. Offline: no USB, no target.

The kit is the small file that changes between builds. It carries Aura Stage 2, the desktop
device tree, the full J716c kernel, an add-on archive and the kernel command line. Three stacks:
v7 (--stack v7) is kits v4-v7, the physically proven quiet Stage 2 of the exact-board fork with
its kernel; v8 is the Aurora testing-20261202.3 kernel with Aura 1.0.0b19; v9 (the default) is
v8's kernel and Stage 2 on job 104's base root (the speaker engine, locked, and Aurora's PipeWire)
with kit v9's device tree (SMC power channels, keyboard light, HDMI) and add-on (camera tuning,
the staged speaker test). The 2.8 GB base root is not copied: the kit only records its length,
and the M1 sender stages the base root between the kit's two halves.

The add-on archive is an uncompressed cpio that the kernel unpacks after the base root. It
adds this Mac's firmware files and the files under overlay-root/ without rebuilding the root.

--ssd builds the SSD install kit on stack v9 (native/storage/j716c-ssd-install-plan.md): v9 with
the internal SSD reachable (its controller on in the device tree, its driver no longer refused),
plus ilinux-ssd-install and the files it writes to the EFI system partition: this kit's Stage 2,
kernel and device tree, and a manifest of them. Regular kits carry none of this.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STAGE2_SOURCE = ROOT / "build/j716c-inline-candidate-usb1-quiet-v1/job/out/usb1-quiet-stage2.bin"
STAGE2_BYTES = 4063232
STAGE2_SHA256 = "9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d"
IMAGE = ROOT / "build/j716c-community-kernel/build-v4/job/out/Image"
IMAGE_SHA256 = "623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae"
BASE = ROOT / "build/j716c-31az-build-v4/job/out/omarchy-31az.cpio.zst"
BASE_BYTES = 2819350337
BASE_SHA256 = "7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0"
# The first six words are the command line of the 18-CPU boot on this Mac. arm64.nomte keeps
# memory tagging off: this Stage 2 hands the tag store to Linux as ordinary RAM.
BOOTARGS = "console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0 arm64.nomte"
# Words a later kit may add with --extra-bootargs, each a deliberate experiment.
EXTRA_BOOTARGS = ("j716c.wfi=probe", "ilinux.cpu=full", "ilinux.battery=off", "nomodeset", "loglevel=7")
MTIME = 1796083200  # 2026-12-01 00:00 UTC, fixed so the archive is reproducible
RELEASE = "7.3.0-j716c-bringup-unified"
WIFI_MODULE_DIR = f"usr/lib/modules/{RELEASE}/kernel/drivers/net/wireless/apple/centauri/t6050"
WIFI_MODULE = WIFI_MODULE_DIR + "/apple_centauri_t6050.ko"
# The Wi-Fi module rebuilt with the upstream fixes by virtualization/jobs/101-centauri-wifi-fix.
# It replaces the base root's copy; the kernel and every other module stay as built.
WIFI_MODULE_SOURCE = ROOT / "build/centauri-wifi-module-v1/job/out/apple_centauri_t6050.ko"
WIFI_MODULE_BYTES = 75520
WIFI_MODULE_SHA256 = "ba96f7629ff8cba93c3c71f42fcaac8007aacb947d067bb7ba66ed89a1d8b01f"

# ---- stack v8: Linux 9177b2d474f8 (linux-aurora 7.3.0.aurora1-51), Aura 1.0.0b19, base from job 103 ----
V8_RELEASE = "7.3.0-1-51-ARCH"
V8_IMAGE = ROOT / f"build/j716c-v8-kernel-extract/usr/lib/modules/{V8_RELEASE}/vmlinuz"
V8_IMAGE_SHA256 = "16dfbbf589e88680522a10e12f945442851e93869fdf2848af632c632811df53"
V8_BASE = ROOT / "build/j716c-v8-root-v1/job/out/omarchy-v8.cpio.zst"
V8_BASE_BYTES = 2857166061
V8_BASE_SHA256 = "74bc8d69b5172b59423edaf9fdf302445645b249a6e5dc9117e4a708cf1253dd"
# Stage 2 per graphics variant, from kernel/experiments/j716c-inline-candidate/usb1-v8.sh:
# accelerated adds this board's 26B131 display image to Aura's table; framebuffer is the
# community's release build, which leaves the panel to iBoot. (path, bytes, sha256)
V8_STAGE2_BUILD = ROOT / "build/j716c-inline-candidate-usb1-v8-v3/job/out"
V8_STAGE2 = {
    "accelerated": (V8_STAGE2_BUILD / "usb1-v8-v8-stage2.bin", 3899392,
                    "17a03caf6d8f59b25f3fa7fd36e36e8a83abe63f4fac7e6a4d3717904995903e"),
    "framebuffer": (V8_STAGE2_BUILD / "usb1-v8-framebuffer-stage2.bin", 3899392,
                    "b04a247910b264e85533958040702e6db5c4c94f8c4c4a240a9092141d3003aa"),
}
# The kernel's own Wi-Fi module carries the upstream fixes job 101 applied to v7, so v8 replaces
# nothing; the Wi-Fi report checks the module on disk against this digest.
V8_WIFI_MODULE = f"usr/lib/modules/{V8_RELEASE}/kernel/drivers/net/wireless/apple/centauri/t6050/apple_centauri_t6050.ko"
V8_WIFI_MODULE_SHA256 = "afe49b1324a7dd8c9c98ee6669c05d07999f6eb845f99001374b02c2299a320a"
# This kernel idles in WFI by default and has no j716c.wfi switch.
V8_EXTRA_BOOTARGS = ("ilinux.cpu=full", "ilinux.battery=off", "nomodeset", "loglevel=7")
# The v7 kernel had no nftables, so v7 masked the firewall unit; v8's has it as modules.
V7_ONLY_LINKS = ("etc/systemd/system/ufw.service",)

# ---- stack v9: v8's kernel and Stage 2 on its own base root; kit v9's device tree and add-on ----
# Job 104 (virtualization/jobs/104-j716c-v9-speaker-root) builds this root from v8's: the speaker
# protection engine with every one of its units masked, Aurora's PipeWire 1.6.11 and the audio
# profiles (alsa-ucm-conf-aurora) as signed packages. The add-on adds no package files.
V9_BASE = ROOT / "build/j716c-v9-speaker-root-v4/job/out/omarchy-v9.cpio.zst"
V9_BASE_BYTES = 2870527497
V9_BASE_SHA256 = "a4aeeb4c7a732c1c5b1d36d2d867e7f4558fc01ef8619886aa03d4f90b952a1f"
# The camera driver's IMX958 tuning, which firmware.py (schema v2) copies out of macOS.
V9_FIRMWARE_FILES = {"usr/lib/firmware/apple/isp_2224_01XX.dat": "apple/isp_2224_01XX.dat"}
STACKS = ("v7", "v8", "v9")

# ---- the SSD install kit (--ssd, stack v9 only) ----
SSD_TOOL = "usr/local/bin/ilinux-ssd-install"
SSD_DIR = "usr/local/lib/ilinux/ssd"
SSD_MARKER = "usr/share/ilinux/ssd-install-kit"
# Hides macOS's partitions from the desktop's disk tools (native/storage/j716c-ssd-install-plan.md).
SSD_UDEV_RULE = "etc/udev/rules.d/90-ilinux-macos-partitions.rules"
SSD_BASE_DIRECTORIES = ("etc/udev", "etc/udev/rules.d")
SSD_LABEL = "v9"  # the folder under aurora/ on the EFI system partition
SSD_STAGE2, SSD_KERNEL, SSD_TREE = "stage2.bin", "Image.gz", "t6050-j716c.dtb"
MODPROBE = "etc/modprobe.d/ilinux-j716c.conf"
# The SSD's speed against macOS on this Mac, for the installed system: the wrapper, storbench built by
# virtualization/jobs/105-ssd-bench-build, its runner and the macOS reference. Root path -> (source,
# mode, pinned SHA-256 or None for a repository file).
SSD_BENCH = {
    "usr/local/bin/ilinux-ssd-bench": (HERE / "ssd/ilinux-ssd-bench", 0o755, None),
    "usr/local/lib/ilinux/bench/storbench": (ROOT / "build/ssd-bench-105-v1/job/out/storbench", 0o755,
                                             "8e68fb1f5a153d3cbfabcad7e30e7ed6ca7cf8a29c7e61d7130b5016176f296a"),
    "usr/local/lib/ilinux/bench/storage_parity.py": (ROOT / "benchmarks/storage_parity.py", 0o644, None),
    "usr/local/lib/ilinux/bench/macos-storage-reference.json":
        (ROOT / "benchmarks/results/macos-2026-12-03-storage/reference.json", 0o644, None),
}
# The hardware report's SSD row: the RAM kits expect no SSD; the SSD kit and the system it installs
# expect it, so the install kit carries the row turned around.
HW_REPORT = "usr/local/bin/ilinux-hw-report"
SSD_REPORT_ROW = ('[ "${#blocks[@]}" = 0 ] && row "Internal SSD" OK "not visible to Linux, as intended" '
                  '|| row "Internal SSD" FAIL "visible to Linux"\n')
SSD_REPORT_ROW_SSD = ('[ "${#blocks[@]}" = 0 ] && row "Internal SSD" FAIL "not visible to Linux; the SSD kit should see it" '
                      '|| row "Internal SSD" OK "visible on purpose: SSD kit or installed system; macOS partitions hidden from the desktop"\n')
# The RAM kits' refusal of the SSD driver, which the install kit leaves out.
SSD_REFUSAL = ("\n# The internal SSD holds macOS and stays out of reach of this RAM session. The device tree\n"
               "# already disables its controller; this also refuses its driver if anything asks for it.\n"
               "install nvme_apple /bin/false\n")

# Directories the base root does not have. An existing directory is never listed: the kernel
# would reset its mode and owner to the values given here.
NEW_DIRECTORIES = ("usr/lib/firmware/apple", "usr/lib/firmware/apple/centauri",
                   "etc/systemd/system/bluetooth.target.wants", "etc/systemd/sleep.conf.d",
                   "usr/local/lib/ilinux/bench", "etc/ilinux", "usr/share/omarchy-platform",
                   "etc/wireplumber", "etc/wireplumber/wireplumber.conf.d")
# Path in the root -> (mode, path under overlay-root/)
# Every file under overlay-root/ appears here with its mode: nothing is picked up by accident.
PUBLIC_FILES = {
    "usr/local/bin/ilinux-cpu": 0o755,
    "usr/local/bin/ilinux-hw-report": 0o755,
    "usr/local/bin/ilinux-battery": 0o755,
    "usr/local/bin/ilinux-wifi-report": 0o755,
    "usr/local/bin/ilinux-baseline": 0o755,
    "usr/local/bin/ilinux-thermal-qual": 0o755,
    "usr/local/bin/ilinux-gpu-report": 0o755,
    "usr/local/bin/ilinux-power-check": 0o755,
    "usr/local/bin/ilinux-notch": 0o755,
    "usr/local/bin/ilinux-speaker-test": 0o755,
    # Speakers locked: the audio profile's raw speaker output stays hidden while no protection
    # engine owns the speakers, and the desktop's sound service keeps off the speaker devices.
    "etc/tmpfiles.d/ilinux-speakers-locked.conf": 0o644,
    "etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf": 0o644,
    "usr/share/omarchy-platform/display-cutouts.json": 0o644,
    "usr/local/lib/ilinux/thermald": 0o755,
    "etc/ilinux/thermal.json": 0o644,
    "etc/systemd/system/ilinux-thermald.service": 0o644,
    "usr/local/lib/ilinux/session-setup": 0o755,
    "usr/local/lib/ilinux/desktop-defaults": 0o755,
    "etc/systemd/system/ilinux-pacman-keyring.service": 0o644,
    "usr/share/ilinux/build-info.txt": 0o644,
    "usr/share/ilinux/session-account": 0o644,
    "usr/lib/clock-epoch": 0o644,
    "etc/environment": 0o644,
    "etc/modprobe.d/ilinux-j716c.conf": 0o644,
    "etc/sudoers.d/90-ilinux-ram-session": 0o440,
    "etc/systemd/logind.conf.d/90-ilinux-no-suspend.conf": 0o644,
    "etc/systemd/sleep.conf.d/omarchy-sleep-disabled.conf": 0o644,
    "etc/systemd/system/ilinux-cpu-ceiling.service": 0o644,
    "etc/systemd/system/ilinux-session.service": 0o644,
    "etc/systemd/system/ilinux-battery.service": 0o644,
    "etc/systemd/system/omarchy-provision-hardware.service": 0o644,
}
# Base-root files the add-on is meant to replace. Any other name must be new.
REPLACED = ("etc/environment", "etc/systemd/system/omarchy-provision-hardware.service",
            "usr/share/ilinux/build-info.txt", WIFI_MODULE)
# Written by the builder, not kept under overlay-root/.
GENERATED = ("usr/share/ilinux/wifi-module.sha256", "usr/share/ilinux/kit-stack")
# The matched baseline (ilinux-baseline): root path -> (source, mode, pinned SHA-256 or None for a
# repository file). The two programs come from virtualization/jobs/102-native-bench-build.
BENCH_DIR = "usr/local/lib/ilinux/bench"
BENCH_BUILD = ROOT / "build/native-bench-v5/job/out"
BENCH_FILES = {
    BENCH_DIR + "/cpubench": (BENCH_BUILD / "cpubench", 0o755,
                              "ced1898b04a936d909db3585f9a165368c0ffcb7b062da29bb03529d0869293e"),
    BENCH_DIR + "/membench": (BENCH_BUILD / "membench", 0o755,
                              "1dc54d9bda8e32d2d6db661cfece3593bfb9cb013ba2ab86ede8c230daab915e"),
    BENCH_DIR + "/glbench.c": (ROOT / "benchmarks/src/glbench.c", 0o644, None),
    BENCH_DIR + "/native-parity-set.txt": (ROOT / "benchmarks/native-parity-set.txt", 0o644, None),
    BENCH_DIR + "/native_parity.py": (ROOT / "benchmarks/native_parity.py", 0o644, None),
    BENCH_DIR + "/macos-reference.json":
        (ROOT / "benchmarks/results/macos-2026-12-02-native-parity/reference.json", 0o644, None),
    BENCH_DIR + "/macos-thermal-reference.json":
        (ROOT / "benchmarks/results/macos-2026-12-02-thermal/reference.json", 0o644, None),
    BENCH_DIR + "/thermal_summary.py": (ROOT / "benchmarks/thermal_summary.py", 0o644, None),
    BENCH_DIR + "/macos-smc-power-reference.json":
        (ROOT / "benchmarks/results/macos-2026-12-02-smc-power/reference.json", 0o644, None),
}
# Path in the root -> path under the private firmware directory
FIRMWARE_FILES = {
    "usr/lib/firmware/apple/centauri/j716c-ftab.bin": "apple/centauri/j716c-ftab.bin",
    "usr/lib/firmware/apple/tpmtfw-j716c.bin": "apple/tpmtfw-j716c.bin",
}
# New symbolic links. The kernel cannot replace an existing link, so none of these may exist.
LINKS = {
    "etc/systemd/system/multi-user.target.wants/ilinux-cpu-ceiling.service":
        "/etc/systemd/system/ilinux-cpu-ceiling.service",
    "etc/systemd/system/multi-user.target.wants/ilinux-session.service":
        "/etc/systemd/system/ilinux-session.service",
    "etc/systemd/system/multi-user.target.wants/ilinux-thermald.service":
        "/etc/systemd/system/ilinux-thermald.service",
    "etc/systemd/system/multi-user.target.wants/ilinux-pacman-keyring.service":
        "/etc/systemd/system/ilinux-pacman-keyring.service",
    "etc/systemd/system/graphical.target.wants/ilinux-battery.service":
        "/etc/systemd/system/ilinux-battery.service",
    "etc/systemd/system/bluetooth.target.wants/bluetooth.service":
        "/usr/lib/systemd/system/bluetooth.service",
    # The image's firewall drives nftables, which this kernel is built without: the unit can
    # only fail. Masked so it does not hide other failures; the hardware report says it is off.
    "etc/systemd/system/ufw.service": "/dev/null",
}
# Parents that must already exist in the base root for the entries above.
BASE_DIRECTORIES = ("etc", "etc/tmpfiles.d", "usr/lib", "usr/lib/firmware", "usr/local/bin", "usr/local/lib/ilinux",
                    "usr/share", "usr/share/ilinux", "etc/modprobe.d", "etc/sudoers.d", "etc/systemd",
                    "etc/systemd/logind.conf.d", "etc/systemd/system",
                    "etc/systemd/system/multi-user.target.wants",
                    "etc/systemd/system/graphical.target.wants", WIFI_MODULE_DIR)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def newc(entries):
    """entries: (name, mode with type bits, data) in order. Root-owned, one link each."""
    out = bytearray()
    for inode, (name, mode, data) in enumerate(entries + [("TRAILER!!!", 0, b"")], start=1):
        path = name.encode("ascii") + b"\0"
        trailer = name == "TRAILER!!!"
        fields = (0 if trailer else inode, mode, 0, 0, 1, 0 if trailer else MTIME, len(data),
                  0, 0, 0, 0, len(path), 0)
        out += b"070701" + b"".join(b"%08x" % field for field in fields) + path
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return bytes(out)


def wifi_module(path=None):
    """The rebuilt Wi-Fi module, checked against its pin and the kernel it must load into."""
    data = (path or WIFI_MODULE_SOURCE).read_bytes()
    require(len(data) == WIFI_MODULE_BYTES and hashlib.sha256(data).hexdigest() == WIFI_MODULE_SHA256,
            "Wi-Fi module differs from its pin")
    require(data[:4] == b"\x7fELF" and b"vermagic=" + RELEASE.encode() + b" " in data,
            "Wi-Fi module is not built for " + RELEASE)
    return data


def bench_files():
    """[(root path, mode, data)] for the baseline tool, each checked against its pin."""
    found = []
    for name, (source, mode, pin) in BENCH_FILES.items():
        require(source.is_file() and not source.is_symlink(), "baseline file missing: " + str(source.name))
        data = source.read_bytes()
        require(0 < len(data) < 8 << 20, "unexpected baseline file size: " + name)
        if pin is not None:
            require(hashlib.sha256(data).hexdigest() == pin, "baseline program differs from its pin: " + name)
            require(data[:4] == b"\x7fELF", "baseline program is not an ELF file: " + name)
        found.append((name, mode, data))
    return found


def firmware_files(stack="v7"):
    return dict(FIRMWARE_FILES, **V9_FIRMWARE_FILES) if stack == "v9" else FIRMWARE_FILES


def ssd_payload(stage2, tree, image, bootargs):
    """[(name, mode, data)] for SSD_DIR: what ilinux-ssd-install writes to the EFI system partition."""
    files = {SSD_STAGE2: stage2, SSD_KERNEL: gzip.compress(image, compresslevel=9, mtime=0), SSD_TREE: tree}
    manifest = {"schema": "ilinux-ssd-payload-v1", "label": SSD_LABEL, "release": V8_RELEASE,
                "stage2": SSD_STAGE2, "kernel": SSD_KERNEL, "tree": SSD_TREE, "bootargs": bootargs,
                "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                          for name, data in files.items()}}
    return [(name, 0o644, data) for name, data in files.items()] + [
        ("manifest.json", 0o644, (json.dumps(manifest, indent=1) + "\n").encode())]


def addon_entries(firmware, stack="v7", ssd=None):
    """The add-on's entries. ssd: ssd_payload()'s entries for the SSD install kit, else None."""
    require(stack in STACKS, "unknown stack " + stack)
    require(ssd is None or stack == "v9", "the SSD install kit is built on stack v9")
    entries = [(name, stat.S_IFDIR | 0o755, b"") for name in NEW_DIRECTORIES + ((SSD_DIR,) if ssd else ())]
    overlay = HERE / "overlay-root"
    present = sorted(str(path.relative_to(overlay)) for path in overlay.rglob("*")
                     if not path.is_dir() and path.name != ".DS_Store")
    require(present == sorted(PUBLIC_FILES), "overlay-root/ and PUBLIC_FILES list different files")
    for name, mode in PUBLIC_FILES.items():
        path = overlay / name
        require(path.is_file() and not path.is_symlink(), "overlay entry is not a plain file: " + name)
        data = path.read_bytes()
        require(data and len(data) < 1 << 20, "unexpected overlay file size: " + name)
        if ssd and name == MODPROBE:
            text = data.decode("ascii")
            require(text.count(SSD_REFUSAL) == 1, "the SSD driver refusal changed in " + name)
            data = text.replace(SSD_REFUSAL, "").encode("ascii")
        if ssd and name == HW_REPORT:
            text = data.decode("utf-8")
            require(text.count(SSD_REPORT_ROW) == 1, "the SSD row changed in " + name)
            data = text.replace(SSD_REPORT_ROW, SSD_REPORT_ROW_SSD).encode("utf-8")
        entries.append((name, stat.S_IFREG | mode, data))
    if ssd:
        tool = HERE / "ssd" / "ilinux-ssd-install"
        require(tool.is_file() and not tool.is_symlink(), "ssd/ilinux-ssd-install is missing")
        entries.append((SSD_TOOL, stat.S_IFREG | 0o755, tool.read_bytes()))
        entries.append((SSD_UDEV_RULE, stat.S_IFREG | 0o644, (HERE / "ssd" / SSD_UDEV_RULE.rsplit("/", 1)[1]).read_bytes()))
        entries.append((SSD_MARKER, stat.S_IFREG | 0o644,
                        b"This RAM session is the SSD install kit: see ilinux-ssd-install --help.\n"))
        for name, (source, mode, pin) in SSD_BENCH.items():
            require(source.is_file() and not source.is_symlink(), "SSD benchmark file missing: " + source.name)
            data = source.read_bytes()
            require(pin is None or (hashlib.sha256(data).hexdigest() == pin and data[:4] == b"\x7fELF"),
                    "SSD benchmark program differs from its pin: " + name)
            entries.append((name, stat.S_IFREG | mode, data))
        names = sorted(name for name, _, _ in ssd)
        require(names == sorted([SSD_STAGE2, SSD_KERNEL, SSD_TREE, "manifest.json"]), "unexpected SSD payload")
        entries.extend((f"{SSD_DIR}/{name}", stat.S_IFREG | mode, data) for name, mode, data in ssd)
    for name, source in firmware_files(stack).items():
        path = firmware / source
        require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 64 << 20,
                "firmware file missing: " + source)
        entries.append((name, stat.S_IFREG | 0o644, path.read_bytes()))
    for name, mode, data in bench_files():
        entries.append((name, stat.S_IFREG | mode, data))
    entries.append((GENERATED[1], stat.S_IFREG | 0o644, f"{stack}\n".encode()))
    if stack == "v7":
        module = wifi_module()
        entries.append((WIFI_MODULE, stat.S_IFREG | 0o644, module))
        entries.append((GENERATED[0], stat.S_IFREG | 0o644,
                        f"{hashlib.sha256(module).hexdigest()}  /{WIFI_MODULE}\n".encode()))
    else:
        entries.append((GENERATED[0], stat.S_IFREG | 0o644, f"{V8_WIFI_MODULE_SHA256}  /{V8_WIFI_MODULE}\n".encode()))
    for name, target in LINKS.items():
        if stack == "v7" or name not in V7_ONLY_LINKS:
            entries.append((name, stat.S_IFLNK | 0o777, target.encode("ascii")))
    names = [name for name, _, _ in entries]
    require(len(set(names)) == len(names) and all(
        n and not n.startswith("/") and ".." not in n.split("/") for n in names), "unsafe entry name")
    bases = base_directories(stack) + (SSD_BASE_DIRECTORIES if ssd else ())
    known = set(NEW_DIRECTORIES) | set(bases) | {name for name, mode, _ in entries if stat.S_ISDIR(mode)}
    for index, name in enumerate(names):
        parent = name.rsplit("/", 1)[0]
        require(parent in known, "entry without a known parent directory: " + name)
        require(parent in bases or parent in names[:index], "directory listed after its content")
    return entries


def base_directories(stack="v7"):
    return BASE_DIRECTORIES if stack == "v7" else tuple(d for d in BASE_DIRECTORIES if d != WIFI_MODULE_DIR)


def replaced(stack="v7"):
    return REPLACED if stack == "v7" else tuple(name for name in REPLACED if name != WIFI_MODULE)


def check_against_base(entries, listing, stack="v7"):
    """listing: {path: type letter} of the base root, as 'tar -tv' prints it."""
    ssd = any(name == SSD_TOOL for name, _, _ in entries)
    for name in base_directories(stack) + (SSD_BASE_DIRECTORIES if ssd else ()):
        require(listing.get(name) == "d", "base root lacks directory " + name)
    if stack in ("v8", "v9"):
        require(listing.get(V8_WIFI_MODULE) == "-", "base root lacks the kernel's Wi-Fi module")
    for name, mode, _ in entries:
        if name in replaced(stack):
            require(stat.S_ISREG(mode) and listing.get(name) == "-", "base root has no plain file at " + name)
        else:
            require(name not in listing, "base root already has " + name)


def base_listing(text):
    listing = {}
    for line in text.splitlines():
        fields = line.split(None, 8)
        if len(fields) == 9:
            listing[fields[8].split(" -> ")[0].rstrip("/")] = line[0]
    return listing


def command_line(extra=(), stack="v7"):
    words = BOOTARGS.split()
    allowed = EXTRA_BOOTARGS if stack == "v7" else V8_EXTRA_BOOTARGS
    for word in extra:
        require(word in allowed, "not a listed extra boot argument for stack " + stack + ": " + word)
        require(word not in words, "boot argument given twice: " + word)
        words.append(word)
    return " ".join(words)


def build(output, firmware, listing_path=None, extra_bootargs=(), graphics="accelerated", stack="v7", ssd=False):
    output = output.resolve()
    require(output.parent == ROOT / "build" and not output.exists(), "choose a new directory directly under build/")
    require(stack in STACKS and graphics in ("accelerated", "framebuffer"), "unknown stack or graphics variant")
    require(not ssd or stack == "v9", "--ssd builds on stack v9 only")
    ramroot = load("usb1_ramroot_kit", ROOT / "tools/m1n1-client/usb1_ramroot.py")
    desktop_dt = load("usb1_omarchy_desktop_dt", HERE / "desktop_dt.py")

    if stack == "v7":
        stage2_path, stage2_bytes, stage2_sha256 = STAGE2_SOURCE, STAGE2_BYTES, STAGE2_SHA256
        image_path, image_sha256 = IMAGE, IMAGE_SHA256
        base, base_bytes, base_sha256 = BASE, BASE_BYTES, BASE_SHA256
        reference_path, reference_sha256 = desktop_dt.REFERENCE, desktop_dt.REFERENCE_SHA256
    else:  # v8 and v9 share the kernel and Stage 2; v9 has its own base root
        require(graphics in V8_STAGE2, "the v8 Stage 2 for " + graphics + " is not pinned yet")
        stage2_path, stage2_bytes, stage2_sha256 = V8_STAGE2[graphics]
        image_path, image_sha256 = V8_IMAGE, V8_IMAGE_SHA256
        base, base_bytes, base_sha256 = ((V9_BASE, V9_BASE_BYTES, V9_BASE_SHA256) if stack == "v9"
                                         else (V8_BASE, V8_BASE_BYTES, V8_BASE_SHA256))
        reference_path, reference_sha256 = desktop_dt.V8_REFERENCE, desktop_dt.V8_REFERENCE_SHA256
    stage2 = stage2_path.read_bytes()[:stage2_bytes]
    require(len(stage2) == stage2_bytes and hashlib.sha256(stage2).hexdigest() == stage2_sha256,
            "Stage 2 differs from its pin")
    image = image_path.read_bytes()
    require(hashlib.sha256(image).hexdigest() == image_sha256, "kernel Image differs from the pinned build")
    require(base.stat().st_size == base_bytes and sha256_file(base) == base_sha256, "base root differs from its pin")
    reference = reference_path.read_bytes()
    require(hashlib.sha256(reference).hexdigest() == reference_sha256, "pinned reference tree changed")
    transform = {"v7": lambda: desktop_dt.transform(reference, graphics),
                 "v8": lambda: desktop_dt.transform_v8(reference),
                 "v9": lambda: (desktop_dt.transform_v9_ssd if ssd else desktop_dt.transform_v9)(reference)}
    tree, tree_report = transform[stack]()
    bootargs = command_line(extra_bootargs, stack)
    payload = ssd_payload(stage2, tree, image, bootargs) if ssd else None

    entries = addon_entries(firmware.resolve(), stack, payload)
    checked = False
    if listing_path is not None:
        check_against_base(entries, base_listing(listing_path.read_text()), stack)
        checked = True
    addon = newc(entries)
    kit = ramroot.compose_kit(stage2, tree, image, base_bytes, addon, bootargs)
    head_bytes, initramfs_bytes = ramroot.ramroot_layout(kit, base_bytes)

    output.mkdir(mode=0o700)
    with (output / "omarchy-kit.bin").open("xb") as stream:
        stream.write(kit)
    (output / "omarchy-kit.bin").chmod(0o600)
    manifest = {
        "schema": "ilinux-usb1-omarchy-kit-v2", "private": True, "native_tested": False,
        "stack": stack, "kernel_release": RELEASE if stack == "v7" else V8_RELEASE, "graphics": graphics,
        "kit": {"bytes": len(kit), "sha256": hashlib.sha256(kit).hexdigest(), "head_bytes": head_bytes},
        "base_root": {"bytes": base_bytes, "sha256": base_sha256},
        "initramfs_bytes": initramfs_bytes, "ram_image_bytes": len(kit) + base_bytes,
        "stage2_sha256": stage2_sha256, "kernel_sha256": image_sha256, "device_tree": tree_report,
        "addon": {"bytes": len(addon), "sha256": hashlib.sha256(addon).hexdigest(),
                  "entries": [name for name, _, _ in entries], "replaces_base_files": list(replaced(stack)),
                  "checked_against_base_listing": checked},
        "bootargs": bootargs,
        "ssd_install": None if not payload else {
            "tool_sha256": hashlib.sha256((HERE / "ssd" / "ilinux-ssd-install").read_bytes()).hexdigest(),
            "payload": {name: hashlib.sha256(data).hexdigest() for name, _, data in payload}},
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("output", type=Path, help="new directory under build/")
    cli.add_argument("--firmware", type=Path, required=True, help="private directory written by firmware.py")
    cli.add_argument("--base-listing", type=Path, help="'tar -tvf' listing of the base root, to check the add-on against")
    cli.add_argument("--stack", choices=STACKS, default="v9",
                     help="v9 (default): v8's kernel and Stage 2 with kit v9's device tree and add-on; "
                          "v8: Aurora testing-20261202.3 kernel and Aura 1.0.0b19; v7: kits v4-v7")
    cli.add_argument("--extra-bootargs", nargs="*", default=[], metavar="WORD",
                     help="append to the kernel command line; v7: " + ", ".join(EXTRA_BOOTARGS) +
                          "; v8: " + ", ".join(V8_EXTRA_BOOTARGS))
    cli.add_argument("--graphics", choices=("accelerated", "framebuffer"), default="accelerated",
                     help="v7 framebuffer: no GPU or display hand-off; v8 framebuffer: the community Stage 2, "
                          "which leaves this panel to iBoot")
    cli.add_argument("--ssd", action="store_true",
                     help="the SSD install kit (stack v9): SSD access, ilinux-ssd-install and its payload")
    args = cli.parse_args()
    try:
        result = build(args.output, args.firmware, args.base_listing, args.extra_bootargs, args.graphics,
                       args.stack, args.ssd)
    except (ValueError, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps({k: result[k] for k in ("stack", "graphics", "kit", "base_root", "initramfs_bytes",
                                             "ram_image_bytes", "bootargs")},
                     indent=2))
