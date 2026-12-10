#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a private diagnostic fileset in the retained offline ARM64 Linux VM."""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / "build"
TOOLS = Path("tools/j716c-ram-diagnostic-offline")
JOBS = Path("virtualization/jobs")
GUEST = Path("kernel/experiments/j716c-inline-candidate")
COLLECTOR = "initramfs-j716c-ram1.cpio.gz"


def load(relative):
    spec = importlib.util.spec_from_file_location(relative.stem, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy(relative, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / relative, destination)


def stage_usb1_v8(job, inputs):
    """Aura 1.0.0b19 for kit v8: its pinned source and crate closure, the community's published
    binary for comparison, and the variant script with this board's display row."""
    copy(GUEST / "cargo-inputs-v8.json", job / "cargo-inputs.json")
    source = json.loads((ROOT / GUEST / "aura-b19-source.json").read_text())["sources"][0]
    if source["name"] != "aura" or source["revision"] != "b226aae125ac8ada2a227a786d1c57aeb9ac99f4":
        raise ValueError("Unexpected v8 source record")
    (job / "aura-source.json").write_text(json.dumps({"sources": [source]}) + "\n")
    v8, retained = BUILD / "j716c-v8-inputs", BUILD / "community31ay-inputs"
    cargo = json.loads((job / "cargo-inputs.json").read_text())
    shutil.copyfile(v8 / "aura-src" / source["filename"], inputs / source["filename"])
    shutil.copyfile(retained / cargo["cargo_component"]["filename"], inputs / cargo["cargo_component"]["filename"])
    shutil.copytree(retained / "crates", inputs / "crates")
    shutil.copyfile(v8 / "crates/ed25519-compact-2.6.1.crate", inputs / "crates/ed25519-compact-2.6.1.crate")
    shutil.copyfile(v8 / "trio-kit/aura-1.0.0b19-b226aae1-clang.bin", inputs / "aura-1.0.0b19-b226aae1-clang.bin")
    # The fork's display handoff source, from its pinned archive, supplies this board's image id.
    fork = json.loads((ROOT / JOBS / "097-j716c-community-graphics/sources.json").read_text())["sources"][0]
    archive = retained / fork["filename"]
    if fork["name"] != "aura" or hashlib.sha256(archive.read_bytes()).hexdigest() != fork["sha256"]:
        raise ValueError("Fork archive differs from its pin")
    with tarfile.open(archive) as source:
        member = source.getmember(fork["prefix"] + "/src/kboot_display_handoff.c")
        (inputs / "fork-kboot_display_handoff.c").write_bytes(source.extractfile(member).read())
    for name in ("usb1-v8.sh", "add_j716c_dcp_row.py"):
        copy(GUEST / name, job / name)
    return job, inputs


def stage_ssd_stage1(job, inputs):
    """Aura 1.0.0b19's lab Stage 1 for the SSD install: kit v8's pinned source and crate closure."""
    job, inputs = stage_usb1_v8(job, inputs)
    for name in ("usb1-v8.sh", "add_j716c_dcp_row.py"):
        (job / name).unlink()
    (inputs / "aura-1.0.0b19-b226aae1-clang.bin").unlink()
    (inputs / "fork-kboot_display_handoff.c").unlink()
    copy(GUEST / "ssd-stage1.sh", job / "ssd-stage1.sh")
    return job, inputs


def stage_v10_stage2(job, inputs):
    """Aura 1.0.0b20 for v10: its pinned source (the same Rust lock and crate closure as 1.0.0b19),
    Aurora's packaged aura.bin for comparison, and the variant script with this board's display row."""
    job, inputs = stage_usb1_v8(job, inputs)
    for name in ("usb1-v8.sh", "aura-source.json"):
        (job / name).unlink()
    (inputs / "aura-1.0.0b19-b226aae1-clang.bin").unlink()
    for name in list(inputs.iterdir()):
        if name.name.startswith("aura-b226aae1"):
            name.unlink()
    source = json.loads((ROOT / GUEST / "aura-b20-source.json").read_text())["sources"][0]
    if source["name"] != "aura" or source["revision"] != "faaeed17ca249a81b1a377b64afef770c19c7b6b":
        raise ValueError("Unexpected v10 source record")
    (job / "aura-source.json").write_text(json.dumps({"sources": [source]}) + "\n")
    v10 = BUILD / "v10-inputs"
    archive = v10 / "aura-src" / source["filename"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError("Aura 1.0.0b20 archive differs from its pin")
    shutil.copyfile(archive, inputs / source["filename"])
    package = v10 / "extract/aura-b20/usr/lib/aurora-boot/aura.bin"
    if len(package.read_bytes()) != 3899392:
        raise ValueError("Unexpected packaged aura.bin")
    shutil.copyfile(package, inputs / "aura-1.0.0b20-package.bin")
    copy(GUEST / "v10-stage2.sh", job / "v10-stage2.sh")
    return job, inputs


def stage(out, collector, ram2=False, usb1_quiet=False, usb1_trace=False, usb1_v8=False, ssd_stage1=False,
          v10_stage2=False):
    job = out / "job"
    job.mkdir(mode=0o700)
    inputs = out / "inputs"
    inputs.mkdir(mode=0o700)
    tree = job / "tree"
    graphics = JOBS / "097-j716c-community-graphics"
    compiler = JOBS / "096-j716c-community-kernel"
    old = Path("kernel/experiments")
    for relative in (
        GUEST / "prepare_aura.py", GUEST / "aura_diag.h", GUEST / "assemble.py",
        TOOLS / "check_handoff_dt.py", TOOLS / "verify.py", TOOLS / "prepare_dt.py",
        Path("native/stack/j716c-community/validate.py"),
        old / "direct31ah/linux/fdt_read.py", old / "direct31ah/linux/check_dtb.py",
        old / "direct31ah/linux/make_diag_dt.py", old / "direct31ah/aura/pad_boot.py",
        old / "direct31ai/transport/inline.py", old / "direct31ai/transport/extend_exec.py",
    ):
        copy(relative, tree / relative)
    copy(TOOLS / "test_aura_gate.c", tree / GUEST / "test_aura_gate.c")
    if ram2:
        for name in ("prepare_ram2.py", "ram2_config.h", "test_ram2_config.c", "replay_payload.c"):
            copy(GUEST / name, tree / GUEST / name)
    for name in ("validate_sources.py", "seed_cargo.py", "cargo-inputs.json"):
        copy(graphics / name, job / name)
    copy(compiler / "prepare.py", job / "kernel-prepare.py")
    copy(compiler / "inputs.json", job / "inputs.json")
    copy(GUEST / "run.sh", job / "run.sh")
    (job / "run.sh").chmod(0o700)
    if v10_stage2:
        return stage_v10_stage2(job, inputs)
    if usb1_v8:
        return stage_usb1_v8(job, inputs)
    if ssd_stage1:
        return stage_ssd_stage1(job, inputs)
    source = json.loads((ROOT / graphics / "sources.json").read_text())["sources"][0]
    if source["name"] != "aura":
        raise ValueError("Unexpected source manifest record")
    (job / "aura-source.json").write_text(json.dumps({"sources": [source]}) + "\n")
    retained = BUILD / "community31ay-inputs"
    cargo = json.loads((job / "cargo-inputs.json").read_text())
    for name in (source["filename"], cargo["cargo_component"]["filename"]):
        shutil.copyfile(retained / name, inputs / name)
    shutil.copytree(retained / "crates", inputs / "crates")

    if usb1_quiet or usb1_trace:
        copy(GUEST / "usb1-quiet.sh", job / "usb1-quiet.sh")
        if usb1_trace:
            for name in ("prepare_trace.py", "trace_slots.S", "trace_report.h",
                         "test_trace_slots.c", "check_trace_elf.py"):
                copy(GUEST / name, job / name)
        shutil.copyfile(BUILD / "usb1-quiet-upstream.patch", job / "upstream.patch")
        shutil.copyfile(BUILD / "usb1-integration-v4/job/out/diagnostic-stage2.bin",
                        inputs / "usb1-reference.bin")
        for name in ("rehearse_usb.py", "usb_integrity.py"):
            copy(JOBS / "099-aura-usb-offline" / name, job / name)
        return job, inputs

    verify = load(TOOLS / "verify.py")
    stack, _ = verify.manifests()
    image = verify.read_role(ROOT, stack["components"]["kernel"], "Image")
    (inputs / "Image").write_bytes(image)
    dt_report = load(TOOLS / "prepare_dt.py").prepare(out / "projection")
    shutil.copyfile(out / "projection" / dt_report["filename"],
                    inputs / "t6050-j716c-diagnostic.PRIVATE.dtb")
    data = verify.inline.read_regular(collector, verify.inline.MAX_INITRD)
    verify.inline.initrd_info(data)
    (inputs / COLLECTOR).write_bytes(data)
    (inputs / "artifact-pins.json").write_text(json.dumps({
        "Image": verify.inline.digest(image),
        "t6050-j716c-diagnostic.PRIVATE.dtb": dt_report["output"]["sha256"],
        COLLECTOR: verify.inline.digest(data),
    }, sort_keys=True) + "\n")
    return job, inputs


def run(name, collector, ram2=False, usb1_quiet=False, usb1_trace=False, usb1_v8=False, ssd_stage1=False,
        v10_stage2=False):
    out = BUILD / name
    runner = load(JOBS / "098-j716c-omarchy-root/run-host.py")
    owner = f"codex-j716c-ram1-{os.getpid()}"
    with ExitStack() as held:
        for repo in (ROOT, runner.SIBLING):
            for kind in ("quiet", "vm"):
                lock = ["/bin/bash", str(repo / "tools/lock.sh")]
                subprocess.run([*lock, "acquire", kind, owner, "J716c RAM1 diagnostic build", "15"], check=True)
                held.callback(subprocess.run, [*lock, "release", kind, owner], check=True)
        if subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError("Retained VM must be idle")
        out.mkdir(mode=0o700)
        job, inputs = stage(out, collector, ram2, usb1_quiet, usb1_trace, usb1_v8, ssd_stage1, v10_stage2)
        vm = runner.VM
        command = [
            "/usr/bin/caffeinate", "-i", str(vm / "bin/vzrun"), "--cpus", "6", "--mem", "16", "--no-net",
            "--kernel", str(vm / "images/alarm/Image-7.1.6-vzrun2-pkg"),
            "--cmdline", "console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3",
            "--disk", str(vm / "images/alarm/root-btrfs.img"),
        ]
        dep = BUILD / "direct31ah-deps/job/cargo"
        for tag, path in (
            ("job", job), ("inputs", inputs),
            ("kernel-inputs", BUILD / "j716c-community-kernel/inputs"),
            ("cargo-crates", dep / "registry/cache/index.crates.io-1949cf8c6b5b557f"),
            ("fatfs-packs", dep / "git/db/fatfs-0832648bee8099b7/objects/pack"),
        ):
            if path.is_symlink() or not path.is_dir():
                raise ValueError(f"Required build share absent: {tag}")
            command.extend(("--share", f"{path}:{tag}" + ("" if tag == "job" else ":ro")))
        vm_status = runner.launch(command, out / "console.log",
                                  3600 if v10_stage2 else 2400 if usb1_v8 or ssd_stage1 else 900)
        result = job / "out/guest-exit.txt"
        receipt = job / "out/candidate.json"
        success = vm_status == 0 and result.is_file() and result.read_text() == "0\n" and receipt.is_file()
        if not success:
            raise RuntimeError(f"Offline build failed. See {name}/job/out/run-detail.log")
        print(receipt.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_name")
    parser.add_argument("--collector", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ram2", action="store_true", help="Build the read-only input diagnostic")
    modes.add_argument("--usb1-quiet", action="store_true", help="Build the USB1 Stage 2 console comparison")
    modes.add_argument("--usb1-trace", action="store_true", help="Observe per-core startup in the quiet USB1 stage")
    modes.add_argument("--usb1-v8", action="store_true", help="Build the Aura 1.0.0b19 Stage 2 of kit v8")
    modes.add_argument("--ssd-stage1", action="store_true",
                       help="Build the Aura 1.0.0b19 lab Stage 1 boot object for the SSD install")
    modes.add_argument("--v10-stage2", action="store_true",
                       help="Build the Aura 1.0.0b20 Stage 2 of v10, with this board's display row")
    args = parser.parse_args()
    if re.fullmatch(r"j716c-inline-candidate-[A-Za-z0-9-]{1,48}", args.run_name) is None:
        parser.error("Choose a fresh j716c-inline-candidate-* directory")
    usb1 = args.usb1_quiet or args.usb1_trace or args.usb1_v8 or args.ssd_stage1 or args.v10_stage2
    if usb1 and args.collector is not None:
        parser.error("The USB1 comparison reuses the pinned Linux payload")
    if not usb1 and (args.collector is None or args.collector.is_symlink() or
                                not args.collector.resolve().is_relative_to(BUILD.resolve())):
        parser.error("Use a locally built collector in build/")
    run(args.run_name, args.collector, args.ram2, args.usb1_quiet, args.usb1_trace, args.usb1_v8, args.ssd_stage1,
        args.v10_stage2)


if __name__ == "__main__":
    main()
