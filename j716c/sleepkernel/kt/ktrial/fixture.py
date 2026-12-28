"""Sandbox worlds for tests and rehearsals, and a simulated power-on that updates the sandbox probes.

world="real":      root and EFI rebuilt from this machine's own files (read-only copies: the v10 record, unit
                   files, the analyzed scripts, build 58's module tree, the owner's EFI readback of the default
                   Stage 2, the byte-identical v10 payload reconstruction, the reconstructed spent marker).
world="synthetic": the same structure with small generated payloads and module trees and the real Aura b20
                   body (so Stage 2 pins hold), for fast exhaustive crash matrices.
Nothing here writes outside the sandbox directory.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
from pathlib import Path

from . import aura
from . import bootchain as bc
from . import bundle as B
from . import services
from .common import need, project_root, sha256
from .system import SandboxProbe, System, sandbox

PROJECT = project_root()
KERNEL = PROJECT / "kernel"
SPENT_FOCUS2 = b"spent\naurora/stage2-focus2.bin\n"   # sha 382908c5..., the owner's 2026-12-17 EFI readback
BOOT_ID = "/proc/sys/kernel/random/boot_id"
LOADED_58 = None


def _clone(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    B._copy_file(src, dst)


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def loaded_58() -> list[str]:
    report = json.loads((KERNEL / "trial-71/report.json").read_text())
    return report["modules"]["loaded_on_58"]


DEFAULT_UNITS = {
    "eyelinux-cpu.service": ("loaded", "active"), "ilinux-thermald.service": ("loaded", "active"),
    "ilinux-cpu-ceiling.service": ("loaded", "active"), "linux-modules-cleanup.service": ("masked", "inactive"),
    "speakerguardd-v2.service": ("loaded", "active"), "speakerguardd-v2-selfcheck.service": ("loaded", "inactive"),
    "ilinux-touchid-load.service": ("loaded", "active"), "aurora-sep-host-state-repair.service": ("loaded", "active"),
    "aurora-touchid-boot.service": ("loaded", "active"), "ilinux-battery.service": ("loaded", "inactive"),
    "greetd.service": ("loaded", "active"),
}


def _units(pairs: dict[str, tuple[str, str]]) -> dict:
    return {u: {"LoadState": l, "ActiveState": a, "SubState": "running" if a == "active" else "dead",
                "UnitFileState": "masked" if l == "masked" else "enabled", "Result": "success"}
            for u, (l, a) in pairs.items()}


def make_world(dest: Path, world: str = "synthetic", *, full_modules: bool = False) -> dict:
    """Create a sandbox at dest. Returns facts the tests need (record, default stage2 bytes, ...)."""
    dest = Path(dest)
    need(not os.path.lexists(dest), f"{dest} exists")
    root, efi = dest / "root", dest / "efi"
    for d in (root, efi, dest / "probe"):
        d.mkdir(parents=True)
    default = (KERNEL / "loaders-58-71/aurora/stage2.bin").read_bytes()
    need(sha256(default) == B.TRIAL71["default_stage2_sha256"], "default Stage 2 readback copy changed")
    if world == "real":
        record_raw = Path("/etc/ilinux/update-v10.json").read_bytes()
        record = json.loads(record_raw)
        v10 = {n: KERNEL / "trial-71/fallback/aurora/v10" / n for n in bc.PAYLOAD}
        for n, src in v10.items():
            need(B.sha256_file(src)[0] == record["files"][n], f"v10 reconstruction {n} changed")
            _clone(src, efi / bc.V10_SLOT / n)
        stage2 = default
    else:
        stage = bc.parse_stage2(default)
        fake = {n: f"synthetic v10 {n}\n".encode() * 64 for n in bc.PAYLOAD}
        for n, data in fake.items():
            _write(efi / bc.V10_SLOT / n, data)
        stage2 = bc.Stage2(stage.body, "00000000-1111-2222-3333-444444444444", bc.V10_SLOT,
                           tuple(w if not w.startswith("root=PARTUUID=") else
                                 "root=PARTUUID=55555555-6666-7777-8888-999999999999" for w in stage.bootargs)).encode()
        record = {"update": "v10", "kernel": services.BASE_RELEASE, "state": "committed",
                  "committed": "aurora/stage2-v10-j716s.bin",
                  "files": {n: sha256(d) for n, d in fake.items()},
                  "stage2_files": {"aurora/stage2-v10-j716s.bin": sha256(stage2)},
                  "initramfs_modules": ["apple-sart.ko", "nvme-apple.ko", "raid6_pq.ko", "xor.ko", "btrfs.ko"]}
        record_raw = (json.dumps(record, indent=1) + "\n").encode()
    _write(root / "etc/ilinux/update-v10.json", record_raw)
    _write(efi / bc.DEFAULT_STAGE2, stage2)
    _write(efi / "aurora/stage2-v10-j716s.bin", stage2)
    _write(efi / "aurora/staged/aura-b20-v10-log.bin", stage2[:bc.BODY_BYTES])
    _write(efi / "aurora/staged/aura-b20-v10.bin", b"placeholder: quiet b20 build not available offline\n")
    # v9 fallback: its bytes are not available offline. A labelled stand-in of the right shape.
    _write(efi / bc.V9_STAGE2, b"\0" * bc.BODY_BYTES + b"boot=00000000-0000-0000-0000-000000000000;"
           b"aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz\nchosen.bootargs=placeholder\n")
    for n in ("Image.gz", "t6050-j716c.dtb", "initramfs.cpio.gz"):
        _write(efi / "aurora/v9" / n, f"placeholder v9 {n}\n".encode())
    _write(efi / "ilinux-logs/README", b"placeholder\n")
    _write(efi / bc.MARKER, SPENT_FOCUS2)
    # Root: services and module folders.
    sysd = root / "etc/systemd/system"
    (sysd / "basic.target.wants").mkdir(parents=True)
    os.symlink("/dev/null", sysd / "linux-modules-cleanup.service")
    for rel in services.ANALYZED:
        src = Path("/") / rel
        if src.exists():
            _clone(src, root / rel)
    modules = root / "usr/lib/modules"
    (modules / ".old").mkdir(parents=True)
    for rel_release in (services.BASE_RELEASE, services.V9_RELEASE):
        live_dir = Path("/usr/lib/modules") / rel_release
        if full_modules and rel_release == services.BASE_RELEASE:
            for dirpath, dirnames, filenames in os.walk(live_dir):
                for name in filenames:
                    src = Path(dirpath) / name
                    _clone(src, modules / rel_release / src.relative_to(live_dir))
        else:
            _write(modules / rel_release / "modules.dep", f"placeholder for {rel_release}\n".encode())
    for d, _, files in os.walk(root / "usr/lib/modules"):
        os.chmod(d, 0o755)
        for f in files:
            os.chmod(Path(d) / f, 0o644)
    stage = bc.parse_stage2(stage2)
    state = {"uname": services.BASE_RELEASE,
             "chosen": {"asahi,m1n1-stage1-version": "1.0.0b19", "asahi,m1n1-stage2-version": "1.0.0b20"},
             "measurements": {"esp-kernel": record["files"]["Image.gz"], "esp-dtb": record["files"][bc.TREE],
                              "esp-initramfs": record["files"]["initramfs.cpio.gz"], "next-stage": sha256(stage2)},
             "cmdline": " ".join(stage.bootargs + bc.AURA_APPENDS), "units": _units(DEFAULT_UNITS),
             "modules": loaded_58(), "values": {"/proc/sys/kernel/panic": "0", BOOT_ID: "sandbox-boot-0",
                                                   "/proc/uptime": "3600.00 0.00"},
             "world": world, "starts": []}
    SandboxProbe(dest / "probe/state.json").save(state)
    return {"record": record, "default": stage2}


SYNTHETIC_PROVENANCE = {"kind": "upstream-signed", "package": "synthetic test bundle (no real package)",
                        "package_sha256": "0" * 64, "signature_sha256": "0" * 64, "signer": B.PUBLISHER,
                        "release_tag": "synthetic", "kernel_commit": "0" * 40}


def synthetic_bundle(dest: Path, default: bytes, slot: str = "aurora/eye71",
                     release: str = "7.3.0-1-71-ARCH", files: int = 6, provenance: dict | None = None,
                     policies: tuple[str, ...] = ("plain", "guarded"),
                     modules: dict[str, bytes] | None = None) -> B.Bundle:
    """A small bundle with the real loader derivation, for exhaustive crash tests. `modules` adds files
    (path under the module tree -> bytes), for example GPU modules with a .modinfo section."""
    work = Path(str(dest) + ".src")
    payload, mods = work / "payload", work / "modules"
    for n in bc.PAYLOAD:
        _write(payload / n, f"synthetic {release} {n}\n".encode() * 256)
    layout = ["modules.dep", "vmlinuz", "kernel/drivers/a.ko", "kernel/drivers/b.ko", "kernel/fs/btrfs.ko",
              "extra/apfs.ko", "dtbs/t6050-j716c.dtb", "kernel/sound/x.ko"][:max(1, files)]
    for i, rel in enumerate(layout):
        _write(mods / rel, f"{rel} {i}\n".encode() * (i + 1))
    for rel, data in (modules or {}).items():
        _write(mods / rel, data)
    (mods / "kernel/empty/dir").mkdir(parents=True)
    b = B.assemble(Path(dest), slot=slot, release=release, payload_dir=payload, modules_dir=mods,
                   default_stage2=default, provenance=provenance or SYNTHETIC_PROVENANCE, policies=policies)
    shutil.rmtree(work)
    return b


# ------------------------------------------------------------------------------- simulated starts
def gpu_binding(release: str, words: tuple[str, ...]) -> tuple[str | None, set[str]]:
    """(module that binds the G17C GPU, extra modules loaded) as build 84's drivers decide
    (asahi/driver.rs should_bind_generation; aurora/driver.rs probe): drm/asahi binds M3 and later only
    with aurora.g15_plus_support > 0, because its default yields whenever drm/aurora is built; drm/aurora
    binds unless refused (module_blacklist= in the kernel, modprobe.blacklist= in libkmod's alias load) or
    drm_aurora.g15_plus_support=0. If both are willing, the winner depends on load order, so the model
    assumes the worse one (drm/aurora)."""
    if release not in bc.LEGACY_GPU_RELEASES and release not in bc.NEW_GPU_RELEASES:
        return "aurora", set()                      # builds with drm/asahi only
    params = dict(w.split("=", 1) for w in words if "=" in w and "." in w.split("=", 1)[0])
    refused = {m for w in words if w.startswith(("module_blacklist=", "modprobe.blacklist="))
               for m in w.split("=", 1)[1].split(",")}
    asahi = int(params.get("aurora.g15_plus_support", "-1")) > 0
    new_loaded = "drm_aurora" not in refused
    new = new_loaded and int(params.get("drm_aurora.g15_plus_support", "-1")) != 0
    return ("drm_aurora" if new else "aurora" if asahi else None), ({"drm_aurora"} if new_loaded else set())


def power_on(system: System, known: dict[str, str]) -> aura.Start:
    """Simulate a power-on of the sandbox: Stage 1's marker write, then what Linux would report.
    `known` maps an Image.gz sha256 to its kernel release."""
    probe = system.probe
    assert isinstance(probe, SandboxProbe)
    start = aura.power_on(system.efi)
    state = probe.state()
    state["starts"].append({"kind": start.kind, "stage2": start.stage2, "reason": start.reason})
    if start.kind != "default" and start.kind != "trial":
        state["uname"] = f"none ({start.kind} start)"
        probe.save(state)
        return start
    release = known.get(start.measurements["esp-kernel"], "unknown")
    words = tuple(start.cmdline.split())
    state["uname"] = release
    state["chosen"].pop("aurora,trial", None)
    if start.kind == "trial":
        state["chosen"]["aurora,trial"] = start.stage2
    state["measurements"] = start.measurements
    state["cmdline"] = start.cmdline
    prediction = services.predict("observed", release, words)
    units = {}
    for e in prediction.expectations:
        load, active = e.states[0].split("/")
        units[e.unit] = (load, active)
    state["units"] = _units(units if release != services.BASE_RELEASE else DEFAULT_UNITS)
    state["modules"] = [m for m in loaded_58() if m not in prediction.absent_modules]
    panic = [w.split("=", 1)[1] for w in words if w.startswith("panic=")]
    state["values"] = {"/proc/sys/kernel/panic": panic[-1] if panic else "0",
                       BOOT_ID: f"sandbox-boot-{len(state['starts'])}", "/proc/uptime": "600.00 0.00"}
    for w in words:
        if w.startswith("watchdog.open_timeout="):
            state["values"]["/sys/module/watchdog/parameters/open_timeout"] = w.split("=", 1)[1]
    binder, extra = gpu_binding(release, words)
    state["modules"] = sorted(set(state["modules"]) | extra)
    state["links"] = {}
    if binder is not None:
        state["links"] = {f"{bc.GPU_DEVICE}/driver/module": binder,
                          "/sys/class/drm/renderD128/device/driver/module": binder}
    if binder == "aurora" and release in bc.LEGACY_GPU_RELEASES:     # only these drm/asahi builds have it
        given = [w.split("=", 1)[1] for w in words if w.startswith("aurora.g15_plus_support=")]
        state["values"]["/sys/module/aurora/parameters/g15_plus_support"] = given[-1] if given else "-1"
    state["values"]["/sys/class/drm/card1-eDP-1/status"] = "connected"
    probe.save(state)
    return start


def known_kernels(record: dict, *bundles: B.Bundle) -> dict[str, str]:
    out = {record["files"]["Image.gz"]: services.BASE_RELEASE}
    for b in bundles:
        out[b.meta["files"][f"efi/{b.slot}/Image.gz"][0]] = b.release
    return out


def encode_marker(data: bytes | None) -> str | None:
    return None if data is None else base64.b64encode(data).decode()
