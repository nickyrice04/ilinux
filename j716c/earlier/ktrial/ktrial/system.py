"""Where ktrial reads and writes: a root volume, an EFI volume and probes of the running kernel.

`sandbox(path)` gives a fully private system for rehearsals and tests: <path>/root, <path>/efi and
<path>/probe/state.json (what /proc, /sys and systemd would report; the Aura simulator writes it at each
simulated start). `live()` gives the real machine; it is only constructed by the CLI after every live gate.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

from . import bootchain as bc
from .common import need
from .volume import Faults, Volume

RECORD = "etc/ilinux/update-v10.json"
CLEANUP_UNIT = "etc/systemd/system/linux-modules-cleanup.service"
CLEANUP_WANTS = "etc/systemd/system/basic.target.wants/linux-modules-cleanup.service"
MODULES = "usr/lib/modules"
JOURNALS = "var/lib/eyelinux-ktrial"
UNIT_PROPS = ("LoadState", "ActiveState", "SubState", "UnitFileState", "Result")


class Probe:
    """What the running system reports about itself."""

    def uname(self) -> str: raise NotImplementedError
    def chosen(self, name: str) -> bytes | None: raise NotImplementedError
    def measurements(self) -> dict[str, str] | None: raise NotImplementedError
    def cmdline(self) -> str: raise NotImplementedError
    def units(self, names: list[str]) -> dict[str, dict[str, str]]: raise NotImplementedError
    def modules(self) -> set[str]: raise NotImplementedError
    def value(self, path: str) -> str | None: raise NotImplementedError
    def link(self, path: str) -> str | None: raise NotImplementedError   # last component of its target
    def compatible(self) -> bytes: raise NotImplementedError


class LiveProbe(Probe):
    """Read-only views of /proc, /sys and systemd. No writes, no privileges needed."""

    def uname(self) -> str:
        return os.uname().release

    def chosen(self, name: str) -> bytes | None:
        try:
            return Path("/proc/device-tree/chosen", name).read_bytes().rstrip(b"\0")
        except OSError:
            return None

    def measurements(self) -> dict[str, str] | None:
        try:
            return bc.parse_measurements(Path("/sys/firmware/aurora/boot_security/measurements").read_text())
        except OSError:
            return None

    def cmdline(self) -> str:
        return Path("/proc/cmdline").read_text().strip()

    def units(self, names: list[str]) -> dict[str, dict[str, str]]:
        out = {}
        for name in names:
            done = subprocess.run(["/usr/bin/systemctl", "show", "--no-pager", "-p", ",".join(UNIT_PROPS), name],
                                  capture_output=True, text=True, timeout=10, check=False,
                                  env={"PATH": "/usr/bin", "LC_ALL": "C"}, cwd="/")
            props = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
            out[name] = {k: props.get(k, "") for k in UNIT_PROPS}
        return out

    def modules(self) -> set[str]:
        return {line.split()[0] for line in Path("/proc/modules").read_text().splitlines()}

    def value(self, path: str) -> str | None:
        need(path.startswith(("/proc/", "/sys/", "/run/")), "probe values come from /proc, /sys or /run")
        try:
            return Path(path).read_text().strip()
        except OSError:
            return None

    def link(self, path: str) -> str | None:
        need(path.startswith("/sys/"), "probe links come from /sys")
        try:
            target = os.readlink(path)
        except OSError:
            return None
        return Path(target).name

    def compatible(self) -> bytes:
        return Path("/proc/device-tree/compatible").read_bytes()


class SandboxProbe(Probe):
    """Answers from <sandbox>/probe/state.json (written by the fixtures and the Aura simulator)."""

    def __init__(self, path: Path):
        self.file = Path(path)

    def state(self) -> dict:
        return json.loads(self.file.read_text())

    def save(self, state: dict) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, self.file)

    def uname(self) -> str:
        return self.state()["uname"]

    def chosen(self, name: str) -> bytes | None:
        value = self.state()["chosen"].get(name)
        return None if value is None else value.encode()

    def measurements(self) -> dict[str, str] | None:
        return self.state().get("measurements")

    def cmdline(self) -> str:
        return self.state()["cmdline"]

    def units(self, names: list[str]) -> dict[str, dict[str, str]]:
        known = self.state().get("units", {})
        return {n: known.get(n, {"LoadState": "not-found", "ActiveState": "inactive", "SubState": "dead",
                                 "UnitFileState": "", "Result": "success"}) for n in names}

    def modules(self) -> set[str]:
        return set(self.state().get("modules", []))

    def value(self, path: str) -> str | None:
        return self.state().get("values", {}).get(path)

    def link(self, path: str) -> str | None:
        return self.state().get("links", {}).get(path)

    def compatible(self) -> bytes:
        return self.state().get("compatible", "apple,j716c\0apple,t6050\0apple,arm-platform\0").encode()


class System:
    def __init__(self, root: Volume, efi: Volume, probe: Probe, live: bool):
        self.root, self.efi, self.probe, self.live = root, efi, probe, live

    # Root-filesystem facts read through the root volume (sandbox or /), never through the probe.
    def record(self) -> dict | None:
        data = self.root.read(RECORD, limit=1 << 16)
        return None if data is None else json.loads(data)

    def readlink(self, rel: str) -> str | None:
        path = self.root.path(rel)
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return None
        return os.readlink(path) if stat.S_ISLNK(st.st_mode) else ""

    def module_dirs(self) -> list[str]:
        return [n for n in self.root.listdir(MODULES)]

    def running_trial(self) -> str | None:
        value = self.probe.chosen("aurora,trial")
        return None if value is None else value.decode("ascii", "replace")


def sandbox(path: Path, faults: Faults | None = None, root_owner: tuple[int, int] | None = None) -> System:
    path = Path(path)
    root = Volume(path / "root", "root", faults, owner=root_owner, file_mode=0o644, dir_mode=0o755,
                  global_sync=False)
    efi = Volume(path / "efi", "efi", faults, casefold=True, global_sync=False)
    return System(root, efi, SandboxProbe(path / "probe/state.json"), live=False)


def live(faults: Faults | None = None) -> System:
    """The real machine. Only the CLI calls this, after the live gates in cli.py."""
    root = Volume(Path("/"), "root", faults, owner=(0, 0), file_mode=0o644, dir_mode=0o755)
    efi = Volume(Path("/boot/efi"), "efi", faults, casefold=True)
    return System(root, efi, LiveProbe(), live=True)


ESP_DEVICE = "/dev/nvme0n1p3"


def flush_esp() -> None:
    """os.sync(), then BLKFLSBUF on the ESP device (as alarm-aurora update-aura's flush_esp)."""
    os.sync()
    subprocess.run(["/usr/bin/blockdev", "--flushbufs", ESP_DEVICE], check=True, timeout=60,
                   env={"PATH": "/usr/bin"}, cwd="/")


def efi_mount_ok() -> bool:
    """/boot/efi is the vfat partition Aura itself read this start: ESP_DEVICE, and the PARTUUID that Stage 1
    published as /chosen/asahi,efi-system-partition resolves to it (read-only checks)."""
    done = subprocess.run(["/usr/bin/findmnt", "-no", "SOURCE,FSTYPE", "--mountpoint", "/boot/efi"],
                          capture_output=True, text=True, timeout=10, check=False, env={"PATH": "/usr/bin"})
    if done.stdout.strip() != f"{ESP_DEVICE} vfat":
        return False
    try:
        uuid = Path("/proc/device-tree/chosen/asahi,efi-system-partition").read_bytes().rstrip(b"\0").decode()
    except OSError:
        return False
    return re.fullmatch(r"[0-9a-f-]{36}", uuid) is not None and \
        os.path.realpath(f"/dev/disk/by-partuuid/{uuid}") == ESP_DEVICE


def open_esp():
    """(Fat reader of the raw ESP partition, the partition's start on the disk in bytes). Root only; read-only.
    Call after flush_esp() so dirty vfat buffers are on the medium and clean ones dropped."""
    from . import fat
    start = int(Path("/sys/class/block", Path(ESP_DEVICE).name, "start").read_text()) * 512
    return fat.open_device(ESP_DEVICE), start
