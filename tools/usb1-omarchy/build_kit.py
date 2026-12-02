#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Assemble the Omarchy boot kit for the enrolled USB1 Lab. Offline: no USB, no target.

The kit is the small file that changes between builds. It carries the physically proven quiet
Aura Stage 2, the desktop device tree, the full J716c kernel, an add-on archive and the kernel
command line. The 2.8 GB base root is not copied: the kit only records its length, and the
M1 sender stages the base root between the kit's two halves.

The add-on archive is an uncompressed cpio that the kernel unpacks after the base root. It
adds this Mac's firmware files and the files under overlay-root/ without rebuilding the root.
"""
import argparse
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

# Directories the base root does not have. An existing directory is never listed: the kernel
# would reset its mode and owner to the values given here.
NEW_DIRECTORIES = ("usr/lib/firmware/apple", "usr/lib/firmware/apple/centauri",
                   "etc/systemd/system/bluetooth.target.wants", "etc/systemd/sleep.conf.d",
                   "usr/local/lib/ilinux/bench", "etc/ilinux")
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
    "usr/local/lib/ilinux/thermald": 0o755,
    "etc/ilinux/thermal.json": 0o644,
    "etc/systemd/system/ilinux-thermald.service": 0o644,
    "usr/local/lib/ilinux/session-setup": 0o755,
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
GENERATED = ("usr/share/ilinux/wifi-module.sha256",)
# The matched baseline (ilinux-baseline): root path -> (source, mode, pinned SHA-256 or None for a
# repository file). The two programs come from virtualization/jobs/102-native-bench-build.
BENCH_DIR = "usr/local/lib/ilinux/bench"
BENCH_BUILD = ROOT / "build/native-bench-v4/job/out"
BENCH_FILES = {
    BENCH_DIR + "/cpubench": (BENCH_BUILD / "cpubench", 0o755,
                              "36e2fb7a4d31ebcc8a1d50963267f5b5ffdbd73a840a661d1e5a5d010ab7b87a"),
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
    "etc/systemd/system/graphical.target.wants/ilinux-battery.service":
        "/etc/systemd/system/ilinux-battery.service",
    "etc/systemd/system/bluetooth.target.wants/bluetooth.service":
        "/usr/lib/systemd/system/bluetooth.service",
    # The image's firewall drives nftables, which this kernel is built without: the unit can
    # only fail. Masked so it does not hide other failures; the hardware report says it is off.
    "etc/systemd/system/ufw.service": "/dev/null",
}
# Parents that must already exist in the base root for the entries above.
BASE_DIRECTORIES = ("etc", "usr/lib", "usr/lib/firmware", "usr/local/bin", "usr/local/lib/ilinux",
                    "usr/share/ilinux", "etc/modprobe.d", "etc/sudoers.d", "etc/systemd",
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


def addon_entries(firmware):
    entries = [(name, stat.S_IFDIR | 0o755, b"") for name in NEW_DIRECTORIES]
    overlay = HERE / "overlay-root"
    present = sorted(str(path.relative_to(overlay)) for path in overlay.rglob("*")
                     if not path.is_dir() and path.name != ".DS_Store")
    require(present == sorted(PUBLIC_FILES), "overlay-root/ and PUBLIC_FILES list different files")
    for name, mode in PUBLIC_FILES.items():
        path = overlay / name
        require(path.is_file() and not path.is_symlink(), "overlay entry is not a plain file: " + name)
        data = path.read_bytes()
        require(data and len(data) < 1 << 20, "unexpected overlay file size: " + name)
        entries.append((name, stat.S_IFREG | mode, data))
    for name, source in FIRMWARE_FILES.items():
        path = firmware / source
        require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 64 << 20,
                "firmware file missing: " + source)
        entries.append((name, stat.S_IFREG | 0o644, path.read_bytes()))
    for name, mode, data in bench_files():
        entries.append((name, stat.S_IFREG | mode, data))
    module = wifi_module()
    entries.append((WIFI_MODULE, stat.S_IFREG | 0o644, module))
    entries.append((GENERATED[0], stat.S_IFREG | 0o644,
                    f"{hashlib.sha256(module).hexdigest()}  /{WIFI_MODULE}\n".encode()))
    for name, target in LINKS.items():
        entries.append((name, stat.S_IFLNK | 0o777, target.encode("ascii")))
    names = [name for name, _, _ in entries]
    require(len(set(names)) == len(names) and all(
        n and not n.startswith("/") and ".." not in n.split("/") for n in names), "unsafe entry name")
    known = set(NEW_DIRECTORIES) | set(BASE_DIRECTORIES)
    for index, name in enumerate(names):
        parent = name.rsplit("/", 1)[0]
        require(parent in known, "entry without a known parent directory: " + name)
        require(parent in BASE_DIRECTORIES or parent in names[:index], "directory listed after its content")
    return entries


def check_against_base(entries, listing):
    """listing: {path: type letter} of the base root, as 'tar -tv' prints it."""
    for name in BASE_DIRECTORIES:
        require(listing.get(name) == "d", "base root lacks directory " + name)
    for name, mode, _ in entries:
        if name in REPLACED:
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


def command_line(extra=()):
    words = BOOTARGS.split()
    for word in extra:
        require(word in EXTRA_BOOTARGS, "not a listed extra boot argument: " + word)
        require(word not in words, "boot argument given twice: " + word)
        words.append(word)
    return " ".join(words)


def build(output, firmware, listing_path=None, extra_bootargs=(), graphics="accelerated"):
    output = output.resolve()
    require(output.parent == ROOT / "build" and not output.exists(), "choose a new directory directly under build/")
    ramroot = load("usb1_ramroot_kit", ROOT / "tools/m1n1-client/usb1_ramroot.py")
    desktop_dt = load("usb1_omarchy_desktop_dt", HERE / "desktop_dt.py")

    stage2 = STAGE2_SOURCE.read_bytes()[:STAGE2_BYTES]
    require(hashlib.sha256(stage2).hexdigest() == STAGE2_SHA256, "quiet Stage 2 differs from the proven bytes")
    image = IMAGE.read_bytes()
    require(hashlib.sha256(image).hexdigest() == IMAGE_SHA256, "kernel Image differs from the pinned build")
    require(BASE.stat().st_size == BASE_BYTES and sha256_file(BASE) == BASE_SHA256, "base root differs from its pin")
    reference = desktop_dt.REFERENCE.read_bytes()
    require(hashlib.sha256(reference).hexdigest() == desktop_dt.REFERENCE_SHA256, "pinned reference tree changed")
    tree, tree_report = desktop_dt.transform(reference, graphics)

    entries = addon_entries(firmware.resolve())
    checked = False
    if listing_path is not None:
        check_against_base(entries, base_listing(listing_path.read_text()))
        checked = True
    addon = newc(entries)
    bootargs = command_line(extra_bootargs)
    kit = ramroot.compose_kit(stage2, tree, image, BASE_BYTES, addon, bootargs)
    head_bytes, initramfs_bytes = ramroot.ramroot_layout(kit, BASE_BYTES)

    output.mkdir(mode=0o700)
    with (output / "omarchy-kit.bin").open("xb") as stream:
        stream.write(kit)
    (output / "omarchy-kit.bin").chmod(0o600)
    manifest = {
        "schema": "ilinux-usb1-omarchy-kit-v2", "private": True, "native_tested": False,
        "graphics": graphics,
        "kit": {"bytes": len(kit), "sha256": hashlib.sha256(kit).hexdigest(), "head_bytes": head_bytes},
        "base_root": {"bytes": BASE_BYTES, "sha256": BASE_SHA256},
        "initramfs_bytes": initramfs_bytes, "ram_image_bytes": len(kit) + BASE_BYTES,
        "stage2_sha256": STAGE2_SHA256, "kernel_sha256": IMAGE_SHA256, "device_tree": tree_report,
        "addon": {"bytes": len(addon), "sha256": hashlib.sha256(addon).hexdigest(),
                  "entries": [name for name, _, _ in entries], "replaces_base_files": list(REPLACED),
                  "checked_against_base_listing": checked},
        "bootargs": bootargs,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("output", type=Path, help="new directory under build/")
    cli.add_argument("--firmware", type=Path, required=True, help="private directory written by firmware.py")
    cli.add_argument("--base-listing", type=Path, help="'tar -tvf' listing of the base root, to check the add-on against")
    cli.add_argument("--extra-bootargs", nargs="*", default=[], choices=EXTRA_BOOTARGS, metavar="WORD",
                     help="append to the kernel command line; one of: " + ", ".join(EXTRA_BOOTARGS))
    cli.add_argument("--graphics", choices=("accelerated", "framebuffer"), default="accelerated",
                     help="framebuffer: no GPU or display hand-off; software rendering on the boot picture")
    args = cli.parse_args()
    try:
        result = build(args.output, args.firmware, args.base_listing, args.extra_bootargs, args.graphics)
    except (ValueError, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps({k: result[k] for k in ("graphics", "kit", "base_root", "initramfs_bytes", "ram_image_bytes",
                                             "bootargs")},
                     indent=2))
