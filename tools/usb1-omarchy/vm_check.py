#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Boot the exact kernel with the exact initramfs the kit describes, on virtual hardware.

The initramfs is rebuilt as the Mac will see it: base root, padding, add-on archive. A third
test-only archive adds one systemd unit that checks the result and powers the guest off.
The guest boots the image's own default target, so everything that runs before the login
screen on the Mac runs here too. No disks, no network, no host share, no display hardware.
"""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MARKER = "ILINUX_USB1_OMARCHY_VM_PASS"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


host = load("job098_host", ROOT / "virtualization/jobs/098-j716c-omarchy-root/run-host.py")
kit_tools = load("usb1_omarchy_build_kit", HERE / "build_kit.py")
ramroot = load("usb1_ramroot_vm", ROOT / "tools/m1n1-client/usb1_ramroot.py")

UNIT = b"""[Unit]
Description=USB1 Omarchy add-on VM check
ConditionKernelCommandLine=ilinux.vm_smoke=1
After=multi-user.target

[Service]
Type=oneshot
ExecStartPre=/usr/bin/sleep 20
ExecStart=/usr/local/lib/ilinux-usb1-smoke/vm-smoke.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=480s
"""
WANTS = "etc/systemd/system/graphical.target.wants/ilinux-usb1-smoke.service"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="kit directory written by build_kit.py")
    parser.add_argument("--firmware", type=Path, required=True)
    args = parser.parse_args()
    kit_dir = args.kit.resolve()
    manifest = json.loads((kit_dir / "manifest.json").read_text())
    kit = (kit_dir / "omarchy-kit.bin").read_bytes()
    if hashlib.sha256(kit).hexdigest() != manifest["kit"]["sha256"]:
        raise ValueError("Kit differs from its manifest")
    stack = manifest.get("stack", "v7")
    if stack == "v9":
        base, base_bytes, image = kit_tools.V9_BASE, kit_tools.V9_BASE_BYTES, kit_tools.V8_IMAGE
    elif stack == "v8":
        base, base_bytes, image = kit_tools.V8_BASE, kit_tools.V8_BASE_BYTES, kit_tools.V8_IMAGE
    else:
        base, base_bytes, image = kit_tools.BASE, kit_tools.BASE_BYTES, kit_tools.IMAGE
    if manifest["base_root"]["bytes"] != base_bytes or base.stat().st_size != base_bytes:
        raise ValueError("Base root differs from the kit's record")
    if hashlib.sha256(image.read_bytes()).hexdigest() != manifest["kernel_sha256"]:
        raise ValueError("Kernel differs from the kit's record")
    head_bytes, initramfs_bytes = ramroot.ramroot_layout(kit, base_bytes)
    tail = kit[head_bytes:head_bytes + initramfs_bytes - base_bytes]
    bootargs = kit[head_bytes + len(tail):].split(b"\n")[0].decode().split("=", 1)[1]
    sums = b"".join(
        hashlib.sha256((args.firmware / source).read_bytes()).hexdigest().encode() + b"  /" + name.encode() + b"\n"
        for name, source in kit_tools.firmware_files(stack).items())
    probe = kit_tools.newc([
        ("usr/local/lib/ilinux-usb1-smoke", stat.S_IFDIR | 0o755, b""),
        ("usr/local/lib/ilinux-usb1-smoke/vm-smoke.sh", stat.S_IFREG | 0o755, (HERE / "vm-smoke.sh").read_bytes()),
        ("usr/local/lib/ilinux-usb1-smoke/firmware.sha256", stat.S_IFREG | 0o644, sums),
        ("etc/systemd/system/ilinux-usb1-smoke.service", stat.S_IFREG | 0o644, UNIT),
        (WANTS, stat.S_IFLNK | 0o777, b"/etc/systemd/system/ilinux-usb1-smoke.service")])
    with ExitStack() as stack:
        for repo in (host.ROOT, host.SIBLING):
            for key in ("quiet", "vm"):
                host.lock(repo, key, "acquire")
                stack.callback(host.lock, repo, key, "release")
        if subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError("VM already running or process check failed")
        out = Path(tempfile.mkdtemp(prefix="vm-check-", dir=kit_dir))
        initrd = out / "initramfs.PRIVATE"
        # An APFS clone keeps the base archive untouched and avoids a second physical copy.
        if subprocess.run(["/bin/cp", "-c", str(base), str(initrd)]).returncode:
            shutil.copyfile(base, initrd)
        with initrd.open("ab") as stream:
            stream.write(tail)
            if stream.tell() != initramfs_bytes:
                raise ValueError("Initramfs length differs from the kit's record")
            stream.write(probe)
        try:
            command = ["/usr/bin/caffeinate", "-i", str(host.VM / "bin/vzrun"), "--cpus", "8", "--mem", "32",
                       "--no-net", "--kernel", str(image), "--initrd", str(initrd), "--cmdline",
                       # The Mac's panel console stays (tty0, there from early boot, as on the
                       # Mac); the VM's serial console comes last, so it is /dev/console.
                       bootargs.replace("console=tty0 earlycon keep_bootcon", "console=tty0 console=hvc0")
                       + " ilinux.vm_smoke=1 systemd.show_status=1 panic=20"]
            code = host.launch(command, out / "console.log", 660)
        finally:
            initrd.unlink()
        lines = (out / "console.log").read_text(errors="replace").splitlines()
        passed = code == 0 and any(MARKER in line for line in lines)
        for line in lines:
            if "VMCHECK" in line or "VM_FAILED" in line:
                print(line[line.index("VMCHECK") if "VMCHECK" in line else 0:].strip())
        print(json.dumps({"vm_exit": code, "result": "PASS" if passed else "FAILED", "log": out.name,
                          "initramfs_bytes": initramfs_bytes, "kit_sha256": manifest["kit"]["sha256"]}))
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
