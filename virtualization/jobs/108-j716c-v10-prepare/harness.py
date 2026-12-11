#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 108's checks, run inside the kit v9 root by run.sh: apply-v10 on the root's own Python,
kmod, ldd and bash, with a real FAT EFI partition at /boot/efi. Writes /tmp/out/summary.txt.

The VM's root isn't the SSD, so the System is marked not live: that skips only the checks of the
mounts (findmnt) and the copy of the logs to the account's home. Everything else runs as on the Mac:
the kernel package is unpacked, the trees are made, and the pinned installer builds the initramfs.
"""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys

IN = Path("/tmp/in")
TOOLS = Path("/tmp/tools")
OUT = Path("/tmp/out")
EFI = Path("/boot/efi")
COMMIT = "0" * 40  # offline: the tools come from --tools, still checked against their pins
OLD = "7.3.0-1-51-ARCH"
results = []


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


apply = load("/tmp/apply-v10", "apply_v10")
maker = load(TOOLS / "make_tree.py", "v10_make_tree")
PACKAGE = IN / os.path.basename(apply.KERNEL["url"])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def note(name, ok, detail=""):
    results.append(f"{'PASS' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
    return ok


def run(*argv):
    system = apply.System("/", uname=OLD)
    system.live = False
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = apply.main(list(argv), system=system)
    with (OUT / "runs.txt").open("a") as log:
        log.write(f"$ apply-v10 {' '.join(argv)}\nexit {code}\n{out.getvalue()}{err.getvalue()}\n")
    return code, out.getvalue(), err.getvalue()


def newc(data):
    """{name: (mode, bytes)} of a newc archive."""
    entries, at = {}, 0
    while True:
        assert data[at:at + 6] == b"070701", "not newc at %d" % at
        fields = [int(data[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        mode, size, name_size = fields[1], fields[6], fields[11]
        name = data[at + 110:at + 110 + name_size - 1].decode()
        at = (at + 110 + name_size + 3) & ~3
        if name == "TRAILER!!!":
            return entries
        entries[name] = (mode, data[at:at + size])
        at = (at + size + 3) & ~3


def check_prepared(v9, staged, armed):
    lines = v9[apply.V9_STAGE2[0]:]
    uuid, bootargs = apply.LINE.match(lines).groups()
    ok = note("v9 stays the default", (EFI / apply.STAGE2).read_bytes() == v9)
    ok &= note("v9's copy kept", (EFI / apply.STAGE2_V9).read_bytes() == v9)
    ok &= note("one trial armed", (EFI / apply.TRIAL).read_bytes() == f"armed\n{armed}\n".encode())
    for variant in apply.VARIANTS:
        tree = (EFI / f"aurora/v10/t6050-j716c-{variant}.dtb").read_bytes()
        ok &= note(f"{variant} tree is the pinned result", sha(tree) == maker.RESULTS[variant])
        tail = (f"boot={uuid.decode()};aurora/v10/Image.gz;aurora/v10/t6050-j716c-{variant}.dtb;"
                f"aurora/v10/initramfs.cpio.gz\nchosen.bootargs={bootargs.decode()}\n").encode()
        for quiet in (False, True):
            name = apply.stage2_name(variant, quiet)
            ok &= note(name, (EFI / name).read_bytes() == staged["quiet" if quiet else "log"] + tail)
    vmlinuz = Path(apply.MODULES, "vmlinuz").read_bytes()
    ok &= note("Image.gz is the package's kernel", gzip.decompress((EFI / "aurora/v10/Image.gz").read_bytes()) == vmlinuz)
    ok &= note("the kernel image is an arm64 Image", vmlinuz[56:60] == b"ARMd", vmlinuz[56:60].hex())
    entries = newc(gzip.decompress((EFI / "aurora/v10/initramfs.cpio.gz").read_bytes()))
    init = entries.get("init", (0, b""))[1].decode()
    modules = sorted(name for name in entries if name.endswith((".ko", ".ko.zst", ".ko.xz")))
    ok &= note("initramfs modules are -58's", modules and all(m.startswith(apply.MODULES.lstrip("/") + "/") for m in modules),
               " ".join(os.path.basename(m) for m in modules))
    for wanted in ("apple-sart.ko", "nvme-apple.ko", "btrfs.ko"):
        ok &= note(f"initramfs has {wanted}", any(os.path.basename(m).startswith(wanted) for m in modules))
    ok &= note("init loads -58's modules", init.count(f"insmod {apply.MODULES}/") == len(modules))
    for program in ("usr/bin/bash", "usr/bin/kmod", "usr/bin/mount", "usr/bin/switch_root", "usr/bin/blkid"):
        ok &= note(f"initramfs has {program}", program in entries)
    work = OUT / "modules"
    work.mkdir(exist_ok=True)
    for module in modules:
        target = work / os.path.basename(module)
        target.write_bytes(entries[module][1])
        magic = subprocess.run(["modinfo", "-F", "vermagic", str(target)], capture_output=True, text=True).stdout
        ok &= note(f"{target.name} vermagic", magic.startswith(apply.RELEASE + " "), magic.strip())
    record = json.loads(Path(apply.RECORD).read_text())
    ok &= note("record", record["state"] == "armed" and record["armed"] == armed, json.dumps(record)[:200])
    installed, command = Path(apply.INSTALLED), Path(apply.COMMAND)
    ok &= note("prepare installs itself", installed.read_bytes() == Path("/tmp/apply-v10").read_bytes()
               and os.access(installed, os.X_OK) and os.access(command, os.X_OK))
    done = subprocess.run([str(command), "status"], capture_output=True, text=True)
    ok &= note("ilinux-v10 runs and refuses a root that isn't the SSD",
               done.returncode == 1 and "the root is not the SSD" in done.stderr, done.stderr.strip()[:160])
    unit = Path(apply.CLEANUP_UNIT)
    ok &= note("prepare masks linux-modules-cleanup.service", unit.is_symlink() and os.readlink(unit) == "/dev/null")
    ok &= note("prepare drops its basic.target link", not os.path.lexists(apply.CLEANUP_WANTS))
    guard = Path(apply.GUARD)
    ok &= note("prepare installs the display guard", os.access(guard, os.X_OK) and Path(apply.GUARD_DROPIN).is_file())
    done = subprocess.run(["bash", "-n", str(guard)], capture_output=True, text=True)
    ok &= note("the guard passes bash -n", done.returncode == 0, done.stderr.strip())
    leftovers = [str(p) for p in EFI.rglob("*.tmp")]
    ok &= note("no temporary files left on the EFI partition", not leftovers, " ".join(leftovers))
    return ok


def main():
    OUT.mkdir(exist_ok=True)
    v9 = (EFI / apply.STAGE2).read_bytes()
    staged = {name: (EFI / path).read_bytes() for name, (path, _, _) in apply.STAGED.items()}
    code, out, err = run("prepare", COMMIT, "--package", str(PACKAGE), "--tools", str(TOOLS))
    if note("prepare", code == 0, err.strip()):
        check_prepared(v9, staged, "aurora/stage2-v10-j716s.bin")
    code, out, err = run("try", "j716s", "--quiet")
    note("try j716s --quiet", code == 0 and (EFI / apply.TRIAL).read_text() == "armed\naurora/stage2-v10-j716s-quiet.bin\n")
    code, out, err = run("check")
    note("check on v9's kernel", code == 0 and "NOT V10" in out, out.strip()[-120:])
    code, out, err = run("commit")
    note("commit refused outside a trial", code == 1 and "not a v10 trial" in err and "default Stage 2 is v9" in err)
    code, out, err = run("status")
    state = json.loads(out) if code == 0 else {}
    note("status", state.get("default") == "v9" and state.get("aura_try", [""])[0] == "armed", out.strip()[:200])
    code, out, err = run("revert")
    note("revert", code == 0 and (EFI / apply.STAGE2).read_bytes() == v9 and not (EFI / apply.TRIAL).exists())
    code, out, err = run("logs")
    folders = sorted((EFI / "ilinux-logs").glob("*-previous"))
    note("logs", code == 0 and len(folders) == 1 and sorted(p.name for p in folders[0].iterdir()) == ["kernel.log", "warnings.log"])
    code, out, err = run("prepare", COMMIT, "--package", str(PACKAGE), "--tools", str(TOOLS))
    note("prepare again keeps the kernel", code == 0 and json.loads(Path(apply.RECORD).read_text())["kernel_files"] == "kept")
    if code == 0:
        check_prepared(v9, staged, "aurora/stage2-v10-j716s.bin")
    quiet = EFI / apply.STAGED["quiet"][0]
    quiet.write_bytes(b"not the build")
    code, out, err = run("prepare", COMMIT, "--package", str(PACKAGE), "--tools", str(TOOLS))
    note("a changed staged build is refused", code == 1 and "not the pinned b20" in err)
    quiet.write_bytes(staged["quiet"])
    (OUT / "summary.txt").write_text("\n".join(results) + "\n")
    return 0 if all(line.startswith("PASS") for line in results) else 1


if __name__ == "__main__":
    sys.exit(main())
