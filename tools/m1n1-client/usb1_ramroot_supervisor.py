#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bounded one-shot sender for a RAM-root boot on the enrolled USB1 Lab.

Default mode checks files and never touches USB. Only --arm runs the pinned upstream
sender, rendered in memory for a boot kit plus a base root. Raw output and registry data
are never saved; the event stream holds fixed labels and elapsed seconds.

The ssd-boot profiles send one plain image instead: the Stage 2 file that ilinux-ssd-install
wrote to the EFI partition, so Stage 2 boots the system installed on the internal SSD (step 5b
of native/storage/j716c-ssd-install-plan.md). That file names this Mac's partitions and stays
private, so it is bound by structure rather than by digest: kit v9's pinned Stage 2, then exactly
its two lines, nothing else.
"""
import argparse
import contextlib
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import runpy
import signal
import subprocess
import sys
import time
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
PREP = "build/m1-usb1-sender-preparation-2026-12-01"
BINDING_SHA = "b645b8f022383204a03c8b6a92a8ed244eab593743c13ad4892675f0963b3133"
VERIFIED_SENDER = "proxyclient/tools/chainload_usb1_verified.py"
UPSTREAM_SENDER = "proxyclient/tools/chainload.py"
RENDERED_SHA = "852f08bc64452b0666604e9d7106e201fe9c4ef6819528547bde003deb0b37aa"
RENDERED_SSD_BOOT_SHA = "dcb30832182a7fddff27343185ffa8c43955d9bd484f6abf7ea1b2cea1c6e4fe"
FLAGS = ["--raw", "--relocate", "--vector-only", "--t6050-run-base"]
DEADLINE = 1800
DEADLINE_RANGE = (300, 3600)


class Payload(NamedTuple):
    path: str
    size: int
    sha256: str


class Profile(NamedTuple):
    kit: Payload
    base: Payload
    head_bytes: int


# Private files M5 hands to M1. A kit changes with each build; the base root does not.
BASE = Payload("build/usb1-omarchy-m1/omarchy-base.cpio.zst", 2819350337,
               "7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0")
# Kit v8 runs on its own base root (virtualization/jobs/103-j716c-v8-root): the Aurora
# testing-20261202.3 kernel's modules and Mesa. Kits v4-v7 keep BASE.
BASE_V8 = Payload("build/usb1-omarchy-m1/omarchy-base-v8.cpio.zst", 2857166061,
                  "74bc8d69b5172b59423edaf9fdf302445645b249a6e5dc9117e4a708cf1253dd")
# Kit v9 runs on job 104's root (virtualization/jobs/104-j716c-v9-speaker-root): v8's root with
# the speaker protection engine (every unit masked), Aurora's PipeWire and the audio profiles.
BASE_V9 = Payload("build/usb1-omarchy-m1/omarchy-base-v9.cpio.zst", 2870527497,
                  "a4aeeb4c7a732c1c5b1d36d2d867e7f4558fc01ef8619886aa03d4f90b952a1f")
PROFILES = {
    # The GPU and the internal panel are handed to Linux. Kit v7: the CPU thermal manager, the
    # thermal qualification and the GPU report, with v6's command line (idle cores spin).
    "desktop": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v7.bin", 54136465,
                               "7b03cdeffd817830dcdd6626d8e62a2925d3454efa14c136610dfea99abe9417"),
                       BASE, 20937568),
    # The same kit, plus j716c.wfi=probe: the kernel saves the registers WFI loses on these
    # cores and idles them in WFI instead of spinning. An experiment; "desktop" is its fallback.
    "desktop-wfi": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v7-wfi.bin", 54136481,
                                   "e4582ed23e285c99f39b17a54f316dbf8f71f3fac3bcccf0587dfb6b018e2650"),
                           BASE, 20937568),
    # Fallback with the same root: the firmware's picture stays and rendering is in software.
    "framebuffer": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v7-framebuffer.bin", 54136431,
                                   "9cf97a94bcb619c5a54f9c235740e141df08cc456bd78b667da6ff45d7fce71e"),
                           BASE, 20937534),
    # Kit v8: Linux 9177b2d474f8 with Aura 1.0.0b19, plus this board's display row in Aura's table,
    # on the v8 base root. Idle cores sleep in WFI by default in this kernel.
    "desktop-v8": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v8.bin", 50863039,
                                  "245f52640220063c1f9f0394b731023244eeaebc9b574afe3446b1ffae351391"),
                          BASE_V8, 17729390),
    # The same kit and root with the row left out: Aura leaves the panel to iBoot.
    "framebuffer-v8": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v8-framebuffer.bin", 50863039,
                                      "4ac48d4dfd6c853cc2f358881da5fa91eca7281322d511e9fa699cc730e029c7"),
                              BASE_V8, 17729390),
    # Kit v9: v8's kernel and Stage 2 on the v9 base root, with SMC power channels, the keyboard
    # light and HDMI in the device tree, the fan assist, the notch switch, camera tuning and the
    # staged speaker test.
    "desktop-v9": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v9.bin", 50993389,
                                  "d5f570973de1edc344d244e65c46883817d7556eeb6894b5f40e4ca85dc9c599"),
                          BASE_V9, 17734532),
    "framebuffer-v9": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v9-framebuffer.bin", 50993389,
                                      "45fdf0b0709fae8ed17355cade7b496b81e0001098bff51edbfa5c991d1b04b3"),
                              BASE_V9, 17734532),
    # The SSD install kit: kit v9 with the internal SSD reachable and ilinux-ssd-install, which
    # writes only the EFI and Linux partitions (native/storage/j716c-ssd-install-plan.md).
    "ssd-install-v9": Profile(Payload("build/usb1-omarchy-m1/omarchy-kit-v9-ssd.bin", 69632093,
                                      "c0cfbf9da923749cd6dc4089580bcce459a4a91cc11e2c6424f11ed934f47eb3"),
                              BASE_V9, 17734508),
}
OMARCHY = PROFILES["desktop"]


class SsdBoot(NamedTuple):
    path: str
    stage2_bytes: int
    stage2_sha256: str
    bootargs: str
    label: str


# Step 5b: the EFI partition's Stage 2 file from an SSD install of kit v9 (its Stage 2 is the
# desktop-v9 kit's, accelerated), copied off the install session by the M1.
SSD_BOOT = {
    "ssd-boot-v9": SsdBoot("build/usb1-omarchy-m1/ssd-boot-v9.PRIVATE.bin", 3899392,
                           "17a03caf6d8f59b25f3fa7fd36e36e8a83abe63f4fac7e6a4d3717904995903e",
                           "console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0 arm64.nomte", "v9"),
}
PARTUUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def load_ramroot():
    spec = importlib.util.spec_from_file_location("usb1_ramroot", HERE / "usb1_ramroot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    """Streamed, so a multi-gigabyte root is never held in memory."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe input file")
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            checksum.update(block)
    return checksum.hexdigest()


def verify_payload(root, payload):
    path = root / payload.path
    if path.is_symlink() or not path.is_file() or path.stat().st_size != payload.size \
            or digest(path) != payload.sha256:
        raise ValueError("Payload mismatch")
    return path


def verify_ssd_image(root, boot):
    """The private SSD boot image: the pinned Stage 2, then exactly its boot= and bootargs lines."""
    path = root / boot.path
    if path.is_symlink() or not path.is_file():
        raise ValueError("SSD boot image missing")
    data = path.read_bytes()
    if not boot.stage2_bytes < len(data) <= boot.stage2_bytes + 1024:
        raise ValueError("SSD boot image length")
    if hashlib.sha256(data[:boot.stage2_bytes]).hexdigest() != boot.stage2_sha256:
        raise ValueError("SSD boot image Stage 2 mismatch")
    folder = f"aurora/{boot.label}"
    try:
        lines = data[boot.stage2_bytes:].decode("ascii")
    except UnicodeDecodeError:
        raise ValueError("SSD boot image lines") from None
    match = re.fullmatch(rf"boot=({PARTUUID});{folder}/Image\.gz;{folder}/t6050-j716c\.dtb;"
                         rf"{folder}/initramfs\.cpio\.gz\n"
                         rf"chosen\.bootargs={re.escape(boot.bootargs)} root=PARTUUID=({PARTUUID}) "
                         rf"rootflags=subvol=@,noatime,compress=zstd\n", lines)
    if not match or match.group(1) == match.group(2):
        raise ValueError("SSD boot image lines")
    return path


def source_tree(root):
    """The frozen sender preparation: every upstream member, and nothing but the old rendering."""
    prep = root / PREP
    binding_path = prep / "source-binding.json"
    if digest(binding_path) != BINDING_SHA:
        raise ValueError("Source binding mismatch")
    expected = json.loads(binding_path.read_text())["member_sha256"]
    for name, checksum in expected.items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Unsafe source member")
        if digest(prep / "source" / name) != checksum:
            raise ValueError("Source member mismatch")
    members = {str(p.relative_to(prep / "source")) for p in (prep / "source").rglob("*") if not p.is_dir()}
    if members != set(expected) | {VERIFIED_SENDER} or UPSTREAM_SENDER not in expected:
        raise ValueError("Unexpected source members")
    return prep / "source"


def check(root, host, profile=OMARCHY):
    source = source_tree(root)
    rendered = load_ramroot().render((source / UPSTREAM_SENDER).read_bytes())
    if hashlib.sha256(rendered).hexdigest() != RENDERED_SHA:
        raise ValueError("Rendered sender mismatch")
    kit = verify_payload(root, profile.kit)
    base = verify_payload(root, profile.base)
    head_bytes, initramfs_bytes = load_ramroot().ramroot_layout(kit.read_bytes(), profile.base.size)
    if head_bytes != profile.head_bytes:
        raise ValueError("Boot kit layout mismatch")
    return source, rendered, kit, base, host_tools(host)


def check_ssd_boot(root, host, boot):
    source = source_tree(root)
    rendered = load_ramroot().render_ssd_boot((source / UPSTREAM_SENDER).read_bytes())
    if hashlib.sha256(rendered).hexdigest() != RENDERED_SSD_BOOT_SHA:
        raise ValueError("Rendered sender mismatch")
    return source, rendered, verify_ssd_image(root, boot), host_tools(host)


def host_tools(host):
    for package, version in (("construct", "2.10.70"), ("pyserial", "3.5")):
        if importlib.metadata.version(package) != version:
            raise ValueError("Dependency version mismatch")
    llvm = host / "third_party/LLVM-23.1.3-macOS-ARM64/bin"
    for name in ("clang", "ld.lld", "llvm-objcopy", "llvm-nm"):
        if not (llvm / name).is_file() or not os.access(llvm / name, os.X_OK):
            raise ValueError("Missing existing toolchain")
    return llvm


class EventFilter(io.TextIOBase):
    """Drop all text except exact known stage messages, in order, bounded per line."""
    def __init__(self, emit, profile):
        self.emit = emit
        self.profile = profile
        self.tail_bytes = profile.kit.size - profile.head_bytes + 4  # One appended zero word.
        self.line = ""
        self.dropping = False
        self.step = 0  # 1 head, 2 base, 3 tail, 4 vector
        self.tenths = 0

    def writable(self):
        return True

    def write(self, value):
        for char in value:
            if char in "\r\n":
                if not self.dropping:
                    self.accept(self.line)
                self.line = ""
                self.dropping = False
            elif not self.dropping:
                if len(self.line) >= 4096:
                    self.line = ""
                    self.dropping = True
                else:
                    self.line += char
        return len(value)

    def accept(self, line):
        hexdigest = "[0-9a-f]{64}"
        if re.fullmatch(r"aura base: 0x[0-9a-f]+", line):
            self.emit("PROXY_SETUP_REACHED")
        elif re.fullmatch(r"T6050 staging: raw \[0x[0-9a-f]+, 0x[0-9a-f]+\), BootArgs 0x[0-9a-f]+, run_base 0x[0-9a-f]+", line):
            self.emit("BOARD_AND_STAGING_GUARDS_PASSED")
        elif self.step == 0 and re.fullmatch(rf"USB1 RAM root head verified: {self.profile.head_bytes} bytes {hexdigest}", line):
            self.step = 1
            self.emit("HEAD_READBACK_VERIFIED")
        elif self.step == 1 and line == f"USB1 RAM root base: {(self.tenths + 1) * 10}%" and self.tenths < 10:
            self.tenths += 1
            self.emit(f"BASE_{self.tenths * 10}_PERCENT")
        elif (self.step == 1 and self.tenths == 10 and
              line == f"USB1 RAM root base verified: {self.profile.base.size} bytes {self.profile.base.sha256}"):
            self.step = 2
            self.emit("BASE_READBACK_VERIFIED")
        elif self.step == 2 and re.fullmatch(rf"USB1 RAM root tail verified: {self.tail_bytes} bytes {hexdigest}", line):
            self.step = 3
            self.emit("TAIL_READBACK_VERIFIED")
        elif self.step == 3 and re.fullmatch(r"Vectoring to 0x[0-9a-f]+; no next-stage proxy request will be sent", line):
            self.step = 4
            self.emit("VECTOR_CALL_ENTERED")


class SsdBootFilter(EventFilter):
    """The SSD boot's stage messages: one image staged and read back, then the vector."""
    def __init__(self, emit, image_bytes):
        self.emit = emit
        self.image_bytes = image_bytes + 4  # The sender appends one zero word.
        self.line = ""
        self.dropping = False
        self.step = 0  # 1 image verified, 2 vector

    def accept(self, line):
        if re.fullmatch(r"aura base: 0x[0-9a-f]+", line):
            self.emit("PROXY_SETUP_REACHED")
        elif re.fullmatch(r"T6050 staging: raw \[0x[0-9a-f]+, 0x[0-9a-f]+\), BootArgs 0x[0-9a-f]+, run_base 0x[0-9a-f]+", line):
            self.emit("BOARD_AND_STAGING_GUARDS_PASSED")
        elif self.step == 0 and re.fullmatch(rf"USB1 SSD boot image verified: {self.image_bytes} bytes [0-9a-f]{{64}}", line):
            self.step = 1
            self.emit("IMAGE_READBACK_VERIFIED")
        elif self.step == 1 and re.fullmatch(r"Vectoring to 0x[0-9a-f]+; no next-stage proxy request will be sent", line):
            self.step = 2
            self.emit("VECTOR_CALL_ENTERED")


def event_writer(path):
    start = time.monotonic()
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    stream = os.fdopen(fd, "w", buffering=1)

    def emit(label):
        stream.write(json.dumps({"event": label, "elapsed_s": round(time.monotonic() - start, 3)}) + "\n")
        stream.flush()
    return emit, stream


def child(root, host, run_dir, profile=OMARCHY):
    # Called only in the parent's new, deadline-bound process group.
    emit, events = event_writer(run_dir / "events.jsonl")
    ssd = isinstance(profile, SsdBoot)
    capture = None if ssd else EventFilter(emit, profile)
    try:
        if ssd:
            source, rendered, image, llvm = check_ssd_boot(root, host, profile)
            capture = SsdBootFilter(emit, image.stat().st_size)
            arguments, finished = [str(image)], 2
        else:
            source, rendered, kit, base, llvm = check(root, host, profile)
            arguments, finished = ["--ramroot-base", str(base), str(kit)], 4
        sender = run_dir / "tmp" / ("chainload_usb1_ssd_boot.py" if ssd else "chainload_usb1_ramroot.py")
        fd = os.open(str(sender), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(rendered)
        sys.path.insert(0, str(HERE))
        from usb_identity import discover, select_primary
        emit("WAITING_FOR_PRIMARY")
        while True:
            ports = discover()  # Cached registry only. No serial open.
            if [port for port in ports if port.primary]:
                port = select_primary(ports)  # Ambiguity/stale path stops.
                break
            time.sleep(0.25)
        emit("PRIMARY_METADATA_SELECTED")
        for key in list(os.environ):
            if key.startswith("AURA"):
                del os.environ[key]
        os.environ["AURADEVICE"] = port  # Kept in memory, never argv or logs.
        os.environ["AURATIMEOUT"] = "3"
        os.environ["TMPDIR"] = str(run_dir / "tmp")
        os.environ["PATH"] = str(llvm) + ":/usr/bin:/bin:/usr/sbin:/sbin"
        os.environ["TOOLCHAIN"] = str(llvm) + "/"
        os.environ["LLDDIR"] = str(llvm) + "/"
        os.environ["ARCH"] = "aarch64-linux-gnu-"
        os.environ["USE_CLANG"] = "1"
        # The rendered file lives in the run directory; the pinned client library stays in place.
        sys.path.insert(0, str(source / "proxyclient"))
        sys.argv = [str(sender)] + FLAGS + arguments
        emit("SENDER_ENTERED_ONCE")
        with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
            try:
                runpy.run_path(str(sender), run_name="__main__")
                rc = 1  # A normal fallthrough is not the qualified vector exit.
            except SystemExit as result:
                rc = result.code if isinstance(result.code, int) else 1
        if rc == 0 and capture.step == finished:
            emit("VECTOR_ACK_RETURNED")
            return 0
        emit("SENDER_STOPPED_WITHOUT_VERIFIED_ACK")
        return 2
    except BaseException as error:
        # Exception text/traceback may contain identifiers; never persist it.
        if type(error).__name__ in {"UartTimeout", "UartChecksumError", "UartRemoteError",
                                    "SerialException", "MemoryError", "ValueError",
                                    "ImportError", "ModuleNotFoundError", "AsmException",
                                    "CalledProcessError"}:
            emit("ERROR_CLASS_" + type(error).__name__)
        emit("SENDER_EXCEPTION_STOP")
        return 2
    finally:
        events.close()


def run_once(argv, deadline, **kwargs):
    """One child process group, one deadline, no reconnect or retry."""
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        try:
            return process.wait(timeout=deadline)
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise


def supervise(argv, run_dir, deadline=DEADLINE, profile=None):
    """Spend a fresh receipt before launching exactly one process group."""
    run_dir.mkdir(mode=0o700)  # Existing receipt is never reset or re-armed.
    (run_dir / "tmp").mkdir(mode=0o700)
    (run_dir / "consumed.json").write_text(json.dumps({"one_shot": True, "deadline_s": deadline,
                                                       "profile": profile}) + "\n")
    status = "STOPPED"
    rc = None
    try:
        rc = run_once(argv, deadline, stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        status = "CHILD_EXITED"
    except subprocess.TimeoutExpired:
        status = "DEADLINE_KILLED"
    except BaseException:
        status = "INTERRUPTED_KILLED"
    result = {"status": status, "child_exit": rc, "retry_allowed": False}
    (run_dir / "supervisor-result.json").write_text(json.dumps(result) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-tools-root", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--deadline-seconds", type=int, default=DEADLINE)
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--profile", choices=sorted(PROFILES) + sorted(SSD_BOOT), default="desktop")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    profile = SSD_BOOT[args.profile] if args.profile in SSD_BOOT else PROFILES[args.profile]
    root = HERE.parents[1]
    host = args.host_tools_root.resolve()
    if not DEADLINE_RANGE[0] <= args.deadline_seconds <= DEADLINE_RANGE[1]:
        parser.error("Deadline outside the reviewed range")
    if args.child:
        return child(root, host, args.run_dir.resolve(), profile)
    if isinstance(profile, SsdBoot):
        image = check_ssd_boot(root, host, profile)[2]
        receipt = {"image_bytes": image.stat().st_size, "stage2_sha256": profile.stage2_sha256}
    else:
        check(root, host, profile)
        receipt = {"kit_sha256": profile.kit.sha256, "base_sha256": profile.base.sha256}
    if not args.arm:
        print(json.dumps({"offline_check": "PASS", "usb_discovery": False, "port_opened": False,
                          "profile": args.profile, **receipt}))
        return 0
    if args.run_dir is None:
        parser.error("--arm requires a fresh --run-dir")
    run_dir = args.run_dir.resolve()
    if run_dir.parent != root / "build":
        parser.error("Run directory must be directly inside workspace build")

    def terminated(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, terminated)
    argv = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
            "--host-tools-root", str(host), "--run-dir", str(run_dir), "--profile", args.profile, "--child"]
    result = supervise(argv, run_dir, deadline=args.deadline_seconds, profile=args.profile)
    print(json.dumps(result))
    return 0 if result["status"] == "CHILD_EXITED" and result["child_exit"] == 0 else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, importlib.metadata.PackageNotFoundError):
        print('{"status":"PREFLIGHT_REFUSED","port_opened":false}')
        raise SystemExit(2)
