#!/usr/bin/env python3
"""Bounded one-shot USB1 sender. Default mode checks files, never USB.

Only --arm admits the reviewed upstream runtime. Raw output and registry data
are never saved; the event stream contains fixed labels and elapsed seconds.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import importlib.metadata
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

PREP = "build/m1-usb1-sender-preparation-2026-12-01"
BINDING_SHA = "b645b8f022383204a03c8b6a92a8ed244eab593743c13ad4892675f0963b3133"
RENDERED_SHA = "15128c7d6b5ba3ee9f7b101d42bdbb75228613d807545fe1e76e09425f1a27c7"
class Payload(NamedTuple):
    path: str
    size: int
    sha256: str


BASELINE = Payload("build/m1-session26b131-usb1-2026-12-01/private-transfer/diagnostic-stage2.bin",
                   18377034, "313cffae2b60a913c6468b722063c1880a233dcd344b78bc75568c733e528f72")
QUIET = Payload("build/usb1-quiet-m1/usb1-quiet-stage2.bin",
                18377034, "81aa06e0dfa6bb9225e213f6cb1509aa961caad555deca491fa069ad504d6979")
TRACE = Payload("build/usb1-trace-m1/usb1-trace-stage2.bin",
                18377034, "95027ca54f7bd914bfdd8209f55b4906aa1a75a38ba75cffbba75f7ea2c8fdd0")
PAYLOAD_MODES = {"--quiet-stage2": QUIET, "--trace-stage2": TRACE}
DEADLINE = 90
OBSERVATION_SECONDS = 120
OBSERVATION_MARGIN = 5
MIN_SEND_SECONDS = 10
FLAGS = ["--raw", "--relocate", "--vector-only", "--t6050-run-base"]


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe input file")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_payload(root, profile):
    payload = root / profile.path
    if payload.stat().st_size != profile.size or digest(payload) != profile.sha256:
        raise ValueError("Payload mismatch")
    return payload


def observation_budget(cue, profile, run_name, now=None):
    """Admit one bound cue using UTC; never compare clocks from separate calls."""
    if (cue.get("schema") != "ilinux-usb1-observation-cue-v1"
            or type(cue.get("observation_limit_s")) is not int
            or cue["observation_limit_s"] != OBSERVATION_SECONDS
            or cue.get("one_lab_selection") is not True
            or cue.get("automatic_retry") is not False
            or cue.get("run_directory") != run_name
            or cue.get("payload_sha256") != profile.sha256):
        raise ValueError("Observation cue binding refused")
    text = cue.get("cue_utc")
    if not isinstance(text, str) or not text.endswith("+00:00"):
        raise ValueError("UTC selection cue required")
    selected = datetime.fromisoformat(text)
    now = datetime.now(timezone.utc) if now is None else now
    if selected.tzinfo is None or now.tzinfo is None:
        raise ValueError("Aware UTC clock required")
    elapsed = (now - selected).total_seconds()
    remaining = OBSERVATION_SECONDS - elapsed - OBSERVATION_MARGIN
    if elapsed < 0 or remaining < MIN_SEND_SECONDS:
        raise ValueError("Observation window unavailable")
    return {"cue_utc": text, "admitted_utc": now.astimezone(timezone.utc).isoformat(),
            "elapsed_since_cue_s": elapsed, "observation_limit_s": OBSERVATION_SECONDS,
            "margin_s": OBSERVATION_MARGIN, "sender_deadline_s": min(DEADLINE, remaining),
            "payload_sha256": profile.sha256, "run_directory": run_name,
            "clock": "UTC_ADMISSION_THEN_SINGLE_PROCESS_MONOTONIC_TIMEOUT"}


def load_observation_budget(path, root, profile, run_name):
    if path is None or path.is_symlink() or not path.is_file():
        raise ValueError("Selection cue file required")
    path = path.resolve()
    if root / "build" not in path.parents or not 0 < path.stat().st_size <= 4096:
        raise ValueError("Workspace selection cue required")
    cue = json.loads(path.read_text(encoding="ascii"))
    if not isinstance(cue, dict):
        raise ValueError("Selection cue object required")
    return observation_budget(cue, profile, run_name)


def check(root, host, profile=BASELINE):
    prep = root / PREP
    binding_path = prep / "source-binding.json"
    if digest(binding_path) != BINDING_SHA:
        raise ValueError("Source binding mismatch")
    binding = json.loads(binding_path.read_text())
    expected = binding["member_sha256"]
    for name, checksum in expected.items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Unsafe source member")
        if digest(prep / "source" / name) != checksum:
            raise ValueError("Source member mismatch")
    rendered = "proxyclient/tools/chainload_usb1_verified.py"
    members = {str(p.relative_to(prep / "source"))
               for p in (prep / "source").rglob("*") if not p.is_dir()}
    if members != set(expected) | {rendered}:
        raise ValueError("Unexpected source members")
    sender = prep / "source" / rendered
    if digest(sender) != RENDERED_SHA:
        raise ValueError("Rendered sender mismatch")
    payload = verify_payload(root, profile)
    for package, version in (("construct", "2.10.70"), ("pyserial", "3.5")):
        if importlib.metadata.version(package) != version:
            raise ValueError("Dependency version mismatch")
    llvm = host / "third_party/LLVM-23.1.3-macOS-ARM64/bin"
    for name in ("clang", "ld.lld", "llvm-objcopy", "llvm-nm"):
        if not (llvm / name).is_file() or not os.access(llvm / name, os.X_OK):
            raise ValueError("Missing existing toolchain")
    return sender, payload, llvm


class EventFilter(io.TextIOBase):
    """Drop all text except exact known stage messages, bounded per line."""
    def __init__(self, emit, payload_bytes=BASELINE.size):
        self.emit = emit
        self.submitted_bytes = payload_bytes + 4  # Upstream appends one zero word.
        self.line = ""
        self.dropping = False
        self.readback = False
        self.vector = False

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
        if re.fullmatch(r"aura base: 0x[0-9a-f]+", line):
            self.emit("PROXY_SETUP_REACHED")
        elif re.fullmatch(r"T6050 staging: raw \[0x[0-9a-f]+, 0x[0-9a-f]+\), BootArgs 0x[0-9a-f]+, run_base 0x[0-9a-f]+", line):
            self.emit("BOARD_AND_STAGING_GUARDS_PASSED")
        elif re.fullmatch(rf"USB1 full staged image verified: {self.submitted_bytes} bytes [0-9a-f]{{64}}", line) and not self.readback:
            self.readback = True
            self.emit("FULL_READBACK_VERIFIED")
        elif re.fullmatch(r"Vectoring to 0x[0-9a-f]+; no next-stage proxy request will be sent", line) and self.readback and not self.vector:
            self.vector = True
            self.emit("VECTOR_CALL_ENTERED")


def event_writer(path):
    start = time.monotonic()
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    stream = os.fdopen(fd, "w", buffering=1)

    def emit(label):
        stream.write(json.dumps({"event": label, "elapsed_s": round(time.monotonic() - start, 3)}) + "\n")
        stream.flush()
    return emit, stream


def child(root, host, run_dir, profile=BASELINE):
    # Called only in the parent's new, deadline-bound process group.
    emit, events = event_writer(run_dir / "events.jsonl")
    capture = EventFilter(emit, profile.size)
    try:
        sender, payload, llvm = check(root, host, profile)
        sys.path.insert(0, str(Path(__file__).parent))
        from usb_identity import discover, select_primary
        emit("WAITING_FOR_PRIMARY")
        while True:
            ports = discover()  # Cached registry only. No serial open.
            candidates = [port for port in ports if port.primary]
            if candidates:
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
        sys.argv = [str(sender)] + FLAGS + [str(payload)]
        emit("SENDER_ENTERED_ONCE")
        with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
            try:
                runpy.run_path(str(sender), run_name="__main__")
                rc = 1  # A normal fallthrough is not the qualified vector exit.
            except SystemExit as result:
                rc = result.code if isinstance(result.code, int) else 1
        if rc == 0 and capture.readback and capture.vector:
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


def supervise(argv, run_dir, deadline=DEADLINE, observation=None):
    """Spend a fresh receipt before launching exactly one process group."""
    run_dir.mkdir(mode=0o700)  # Existing receipt is never reset or re-armed.
    (run_dir / "tmp").mkdir(mode=0o700)
    (run_dir / "consumed.json").write_text(json.dumps({"one_shot": True, "deadline_s": deadline}) + "\n")
    if observation is not None:
        (run_dir / "observation-budget.json").write_text(json.dumps(observation) + "\n")
    integrity = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                                  "virtualization/jobs/099-aura-usb-offline/usb_integrity.py"))
    status = "STOPPED"
    rc = None
    try:
        rc = integrity["run_once"](argv, deadline, stdin=subprocess.DEVNULL,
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
    parser.add_argument("--selection-cue", type=Path,
                        help="Fresh UTC cue bound to this payload and run directory; required with --arm")
    parser.add_argument("--arm", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    for flag in PAYLOAD_MODES:
        modes.add_argument(flag, dest="mode", action="store_const", const=flag,
                           help="Select the pinned " + flag[2:] + " image")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    host = args.host_tools_root.resolve()
    profile = PAYLOAD_MODES.get(args.mode, BASELINE)
    if args.child:
        return child(root, host, args.run_dir.resolve(), profile)
    check(root, host, profile)
    if not args.arm:
        receipt = {"offline_check": "PASS", "usb_discovery": False, "port_opened": False}
        if args.mode:
            receipt["payload_sha256"] = profile.sha256
        print(json.dumps(receipt))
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
            "--host-tools-root", str(host), "--run-dir", str(run_dir), "--child"]
    if args.mode:
        argv.append(args.mode)
    budget = load_observation_budget(args.selection_cue, root, profile, run_dir.name)
    result = supervise(argv, run_dir, deadline=budget["sender_deadline_s"], observation=budget)
    print(json.dumps(result))
    return 0 if result["status"] == "CHILD_EXITED" and result["child_exit"] == 0 else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, importlib.metadata.PackageNotFoundError):
        print('{"status":"PREFLIGHT_REFUSED","port_opened":false}')
        raise SystemExit(2)
