#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test the SSD install kit in the project VM, on a disk laid out like this Mac's SSD.

  python3 tools/usb1-omarchy/ssd/vm_install_check.py build/usb1-omarchy-kit-v9-ssd RUN_NAME

1. A sparse image of the SSD's exact size gets the recorded partition table (512-byte sectors,
   the same byte offsets) and random marker blocks in the three Apple partitions, nothing else.
2. The install kit boots on its exact kernel and root with the image as its NVMe drive. A probe
   makes the EFI partition what macOS left (an empty FAT32), checks the refusals, runs the dry run
   and the install, checks the result from inside and powers off (vm-install-smoke.sh).
3. The host checks that the image holds data only where the installer may write (the two Linux
   partitions), that the partition table and every marker are unchanged, and reads the EFI
   partition: Stage 2 with its two lines, the kernel, the tree and the initramfs.
4. The VM boots the installed system from the image with that initramfs and command line, as
   Stage 2 would on the Mac; the VM's own NVMe drive stands in for Apple's. A probe checks the
   mounts, the account and the units (vm-boot-smoke.sh). The host checks the image again.

Nothing here touches a real disk. The image (2 TB, sparse) lives in the system temp folder and is
deleted after the run unless --keep-image. Results: build/RUN_NAME/result.json.
"""
import argparse
from contextlib import ExitStack
import gzip
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import uuid
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SECTOR = 512
ENTRIES, ENTRY = 128, 128
HEAD = 24576   # protective MBR and primary GPT, up to the first partition
TAIL = 20480   # the backup GPT's blocks at the end of the disk
MIB = 1 << 20
GRAIN = 16384   # the host file system's data granularity (APFS on Apple silicon)
SENTINELS = 16  # 4 KiB random blocks spread through each Apple partition, besides its first and last MiB
INSTALL_UNIT = b"""[Unit]
Description=SSD install kit VM test, phase 1
ConditionKernelCommandLine=ilinux.vm_ssd_install=1
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/local/lib/ilinux-ssd-smoke/vm-install-smoke.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=1500s
"""
BOOT_UNIT = b"""[Unit]
Description=SSD install kit VM test, phase 2
ConditionKernelCommandLine=ilinux.vm_ssd_boot=1
After=multi-user.target

[Service]
Type=oneshot
ExecStartPre=/usr/bin/sleep 20
ExecStart=/usr/local/lib/ilinux-ssd-smoke/vm-boot-smoke.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=900s
"""


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise ValueError(message)


# ---- the test disk ----

def gpt(disk_bytes, layout, disk_guid, part_guids):
    """(bytes for offset 0, bytes for the end of the disk): protective MBR, both GPT copies."""
    lbas = disk_bytes // SECTOR
    entries = bytearray(ENTRIES * ENTRY)
    names = {"apple": "Apple", "esp": "EFI system partition", "root": "Linux"}
    for index, ((kind, offset, size, role), guid) in enumerate(zip(layout, part_guids)):
        struct.pack_into("<16s16sQQQ72s", entries, index * ENTRY, uuid.UUID(kind).bytes_le, guid.bytes_le,
                         offset // SECTOR, (offset + size) // SECTOR - 1, 0, names[role].encode("utf-16-le"))
    entry_sectors = len(entries) // SECTOR

    def header(current, backup, entries_lba):
        data = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x00010000, 92, 0, 0, current, backup,
                                     2 + entry_sectors, lbas - 2 - entry_sectors, disk_guid.bytes_le,
                                     entries_lba, ENTRIES, ENTRY, zlib.crc32(entries)))
        struct.pack_into("<I", data, 16, zlib.crc32(data))
        return bytes(data) + bytes(SECTOR - len(data))

    mbr = bytearray(SECTOR)
    struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\x00\x02\x00", 0xEE, b"\xff\xff\xff", 1, min(lbas - 1, 0xFFFFFFFF))
    mbr[510:512] = b"\x55\xaa"
    return bytes(mbr) + header(1, lbas - 1, 2) + bytes(entries), bytes(entries) + header(lbas - 1, 1, lbas - 1 - entry_sectors)


def marker_ranges(layout):
    """[(offset, bytes)] of the marker blocks: each Apple partition's first and last MiB and sentinels."""
    found = []
    for _, offset, size, role in layout:
        if role != "apple":
            continue
        found += [(offset, MIB), (offset + size - MIB, MIB)]
        step = (size - 2 * MIB) // (SENTINELS + 1) // 4096 * 4096
        found += [(offset + MIB + step * (i + 1), 4096) for i in range(SENTINELS)]
    return found


def make_disk(path, installer):
    """Write the test disk; returns its record (partition IDs are test values, made here)."""
    disk_guid = uuid.uuid4()
    part_guids = [uuid.uuid4() for _ in installer.LAYOUT]
    head, tail = gpt(installer.DISK_BYTES, installer.LAYOUT, disk_guid, part_guids)
    markers = []
    with path.open("xb") as stream:
        stream.truncate(installer.DISK_BYTES)
        stream.seek(0)
        stream.write(head)
        stream.seek(installer.DISK_BYTES - len(tail))
        stream.write(tail)
        for offset, size in marker_ranges(installer.LAYOUT):
            data = os.urandom(size)
            stream.seek(offset)
            stream.write(data)
            markers.append((offset, size, hashlib.sha256(data).hexdigest()))
    return {"head_sha256": hashlib.sha256(head).hexdigest(), "head_bytes": len(head),
            "tail_sha256": hashlib.sha256(tail).hexdigest(), "tail_bytes": len(tail),
            "markers": markers, "partitions": [str(g) for g in part_guids]}


def data_ranges(path):
    """[(start, end)] of the image's allocated data, from the file system's own map."""
    found = []
    fd = os.open(path, os.O_RDONLY)
    try:
        end, position = os.fstat(fd).st_size, 0
        while position < end:
            try:
                start = os.lseek(fd, position, os.SEEK_DATA)
            except OSError:
                break
            stop = os.lseek(fd, start, os.SEEK_HOLE)
            found.append((start, stop))
            position = stop
    finally:
        os.close(fd)
    return found


def merge(ranges):
    merged = []
    for start, stop in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], stop))
        else:
            merged.append((start, stop))
    return merged


def outside(start, stop, cover):
    """Parts of [start, stop) not in cover (merged ranges)."""
    parts = []
    for begin, end in cover:
        if end <= start or begin >= stop:
            continue
        if begin > start:
            parts.append((start, begin))
        start = max(start, end)
    if start < stop:
        parts.append((start, stop))
    return parts


def check_disk(path, record, installer):
    """Problems found: the GPT, the markers and where data lies. [] is a pass.

    The host file system reports data in GRAIN-sized pieces, so a marker shows up with padding
    around it. Data may lie only in the Linux partitions, the GPT and the markers, or in that
    padding, which must still read as zeros.
    """
    problems = []
    with path.open("rb") as stream:
        stream.seek(0)
        if hashlib.sha256(stream.read(record["head_bytes"])).hexdigest() != record["head_sha256"]:
            problems.append("the primary partition table changed")
        stream.seek(installer.DISK_BYTES - record["tail_bytes"])
        if hashlib.sha256(stream.read(record["tail_bytes"])).hexdigest() != record["tail_sha256"]:
            problems.append("the backup partition table changed")
        for offset, size, digest in record["markers"]:
            stream.seek(offset)
            if hashlib.sha256(stream.read(size)).hexdigest() != digest:
                problems.append(f"marker at {offset} changed")
        exact = [(0, HEAD), (installer.DISK_BYTES - TAIL, installer.DISK_BYTES)]
        exact += [(offset, offset + size) for offset, size, _ in record["markers"]]
        exact += [(offset, offset + size) for _, offset, size, role in installer.LAYOUT if role != "apple"]
        exact = merge(exact)
        padded = merge([(start // GRAIN * GRAIN, -(-stop // GRAIN) * GRAIN) for start, stop in exact])
        for start, stop in data_ranges(path):
            for begin, end in outside(start, stop, exact):
                if outside(begin, end, padded):
                    problems.append(f"data outside the Linux partitions and markers: {begin}..{end}")
                    continue
                stream.seek(begin)
                if stream.read(end - begin).strip(b"\0"):
                    problems.append(f"nonzero bytes beside a marker: {begin}..{end}")
    return problems


# ---- reading the EFI partition from the image ----

def fat32_files(path, offset):
    """{path: bytes} of every file on the FAT32 volume at offset in the image."""
    with path.open("rb") as stream:
        def read(position, size):
            stream.seek(offset + position)
            return stream.read(size)

        boot = read(0, 512)
        require(boot[82:90] == b"FAT32   " and boot[510:512] == b"\x55\xaa", "no FAT32 on the EFI partition")
        sector, per_cluster, reserved, fats = struct.unpack_from("<HBHB", boot, 11)
        fat_sectors, root_cluster = struct.unpack_from("<I", boot, 36)[0], struct.unpack_from("<I", boot, 44)[0]
        fat = read(reserved * sector, fat_sectors * sector)
        data_start, cluster_bytes = (reserved + fats * fat_sectors) * sector, per_cluster * sector

        def content(cluster, length=None):
            parts = []
            while 2 <= cluster < 0x0FFFFFF8:
                parts.append(read(data_start + (cluster - 2) * cluster_bytes, cluster_bytes))
                cluster = struct.unpack_from("<I", fat, cluster * 4)[0] & 0x0FFFFFFF
            data = b"".join(parts)
            return data if length is None else data[:length]

        files = {}

        def walk(cluster, prefix):
            data, long_name = content(cluster), []
            for index in range(0, len(data), 32):
                entry = data[index:index + 32]
                if entry[0] == 0:
                    break
                if entry[0] == 0xE5:
                    long_name = []
                    continue
                attributes = entry[11]
                if attributes == 0x0F:
                    long_name.insert(0, entry[1:11] + entry[14:26] + entry[28:32])
                    continue
                if attributes & 0x08:
                    long_name = []
                    continue
                if long_name:
                    name = b"".join(long_name).decode("utf-16-le").split("\0")[0]
                else:
                    base, ext = entry[0:8].decode("ascii").rstrip(), entry[8:11].decode("ascii").rstrip()
                    base = base.lower() if entry[12] & 0x08 else base
                    ext = ext.lower() if entry[12] & 0x10 else ext
                    name = base + ("." + ext if ext else "")
                long_name = []
                if name in (".", ".."):
                    continue
                first = (struct.unpack_from("<H", entry, 20)[0] << 16) | struct.unpack_from("<H", entry, 26)[0]
                if attributes & 0x10:
                    walk(first, prefix + name + "/")
                else:
                    files[prefix + name] = content(first, struct.unpack_from("<I", entry, 28)[0]) if first else b""

        walk(root_cluster, "")
        return files


def newc_names(data):
    """{name: (mode, data, rdevmajor, rdevminor)} of a newc archive."""
    found, position = {}, 0
    while True:
        require(data[position:position + 6] == b"070701", "not a newc archive")
        fields = [int(data[position + 6 + 8 * k:position + 14 + 8 * k], 16) for k in range(13)]
        name = data[position + 110:position + 110 + fields[11] - 1].decode()
        position = (position + 110 + fields[11] + 3) & ~3
        body = data[position:position + fields[6]]
        position = (position + fields[6] + 3) & ~3
        if name == "TRAILER!!!":
            return found
        found[name] = (fields[1], body, fields[9], fields[10])


def check_esp(files, payload, record, bootargs):
    """Problems with what the installer wrote to the EFI partition; returns (problems, cmdline)."""
    problems, esp_id, root_id = [], record["partitions"][2], record["partitions"][3]
    expected = {"aurora/v9/Image.gz": payload["Image.gz"], "aurora/v9/t6050-j716c.dtb": payload["t6050-j716c.dtb"]}
    for name, data in expected.items():
        if files.get(name) != data:
            problems.append(f"{name} differs from the kit's payload")
    stage2 = files.get("aurora/stage2.bin", b"")
    lines = (f"boot={esp_id};aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz\n"
             f"chosen.bootargs={bootargs} root=PARTUUID={root_id} rootflags=subvol=@,noatime,compress=zstd\n")
    if stage2 != payload["stage2.bin"] + lines.encode():
        problems.append("aurora/stage2.bin is not the kit's Stage 2 with the two expected lines")
    archive = newc_names(gzip.decompress(files.get("aurora/v9/initramfs.cpio.gz", b"")))
    for name in ("init", "usr/bin/bash", "usr/bin/kmod", "usr/bin/blkid", "usr/bin/switch_root"):
        if name not in archive:
            problems.append("initramfs lacks " + name)
    mode, _, major, minor = archive.get("dev/console", (0, b"", 0, 0))
    if not (stat.S_ISCHR(mode) and (major, minor) == (5, 1)):
        problems.append("initramfs lacks /dev/console")
    init = archive.get("init", (0, b""))[1].decode(errors="replace")
    loads = [line.split()[1].rsplit("/", 1)[1] for line in init.splitlines() if line.startswith("insmod ")]
    for module in ("apple-sart.ko", "nvme-apple.ko", "btrfs.ko"):
        if module not in loads:
            problems.append("initramfs does not load " + module)
    if {"apple-sart.ko", "nvme-apple.ko"} <= set(loads) and loads.index("apple-sart.ko") > loads.index("nvme-apple.ko"):
        problems.append("initramfs loads the SSD driver before its SART dependency")
    return problems, lines.splitlines()[1].split("=", 1)[1]


# ---- the VM ----

def vm_cmdline(bootargs, switch):
    # The Mac's panel console stays; the VM's serial console comes last, so it is /dev/console.
    return (bootargs.replace("console=tty0 earlycon keep_bootcon", "console=tty0 console=hvc0")
            + f" {switch}=1 systemd.show_status=1 panic=20")


def run_vm(host, image_path, kernel, initrd, cmdline, log, timeout):
    # vzrun attaches its first disk as a virtio root disk and --nvme applies to the disks after it,
    # so a small blank disk goes first and the test image becomes the guest's NVMe drive.
    blank = image_path.with_name(image_path.name.replace(".PRIVATE.img", "-blank.PRIVATE.img"))
    with blank.open("wb") as stream:
        stream.truncate(MIB)
    command = ["/usr/bin/caffeinate", "-i", str(host.VM / "bin/vzrun"), "--cpus", "8", "--mem", "32", "--no-net",
               "--nvme", "--disk", str(blank), "--disk", str(image_path), "--kernel", str(kernel),
               "--initrd", str(initrd), "--cmdline", cmdline]
    try:
        code = host.launch(command, log, timeout)
    except subprocess.TimeoutExpired:
        code = "timeout"
    finally:
        blank.unlink(missing_ok=True)
    text = log.read_text(errors="replace")
    return code, text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kit", type=Path, help="SSD install kit directory written by build_kit.py --ssd")
    parser.add_argument("run_name", help="new directory under build/")
    parser.add_argument("--image-dir", type=Path, default=Path(tempfile.gettempdir()),
                        help="where the 2 TB sparse test image lives during the run (default: the system temp "
                             "folder, which Time Machine skips)")
    parser.add_argument("--keep-image", action="store_true", help="keep the test image after the run")
    args = parser.parse_args()
    host = load("job098_host_ssd", ROOT / "virtualization/jobs/098-j716c-omarchy-root/run-host.py")
    kit_tools = load("usb1_omarchy_build_kit_ssd", HERE.parent / "build_kit.py")
    ramroot = load("usb1_ramroot_ssd", ROOT / "tools/m1n1-client/usb1_ramroot.py")
    installer = load("ilinux_ssd_install_vm", HERE / "ilinux-ssd-install")

    kit_dir = args.kit.resolve()
    manifest = json.loads((kit_dir / "manifest.json").read_text())
    kit = (kit_dir / "omarchy-kit.bin").read_bytes()
    require(hashlib.sha256(kit).hexdigest() == manifest["kit"]["sha256"], "kit differs from its manifest")
    require(manifest["stack"] == "v9" and manifest.get("ssd_install"), "not an SSD install kit")
    base, base_bytes, image = kit_tools.V9_BASE, kit_tools.V9_BASE_BYTES, kit_tools.V8_IMAGE
    require(base.stat().st_size == base_bytes == manifest["base_root"]["bytes"], "base root differs from the kit's record")
    kernel = image.read_bytes()
    require(hashlib.sha256(kernel).hexdigest() == manifest["kernel_sha256"], "kernel differs from the kit's record")
    head_bytes, initramfs_bytes = ramroot.ramroot_layout(kit, base_bytes)
    tail = kit[head_bytes:head_bytes + initramfs_bytes - base_bytes]
    bootargs = kit[head_bytes + len(tail):].split(b"\n")[0].decode().split("=", 1)[1]
    addon = newc_names(tail[-manifest["addon"]["bytes"]:])
    payload = {name.rsplit("/", 1)[1]: data for name, (_, data, _, _) in addon.items()
               if name.startswith(kit_tools.SSD_DIR + "/")}
    require(gzip.decompress(payload["Image.gz"]) == kernel, "the payload kernel is not the kit's kernel")

    out = (ROOT / "build" / args.run_name).resolve()
    require(out.parent == ROOT / "build" and not out.exists(), "choose a new run name")
    probe = kit_tools.newc([
        ("usr/local/lib/ilinux-ssd-smoke", stat.S_IFDIR | 0o755, b""),
        ("usr/local/lib/ilinux-ssd-smoke/vm-install-smoke.sh", stat.S_IFREG | 0o755, (HERE / "vm-install-smoke.sh").read_bytes()),
        ("usr/local/lib/ilinux-ssd-smoke/vm-boot-smoke.sh", stat.S_IFREG | 0o755, (HERE / "vm-boot-smoke.sh").read_bytes()),
        ("usr/local/lib/ilinux-ssd-smoke/ilinux-ssd-boot-smoke.service", stat.S_IFREG | 0o644, BOOT_UNIT),
        ("etc/systemd/system/ilinux-ssd-install-smoke.service", stat.S_IFREG | 0o644, INSTALL_UNIT),
        ("etc/systemd/system/multi-user.target.wants/ilinux-ssd-install-smoke.service", stat.S_IFLNK | 0o777,
         b"/etc/systemd/system/ilinux-ssd-install-smoke.service")])
    result = {"schema": "ilinux-ssd-install-vm-v1", "kit_sha256": manifest["kit"]["sha256"], "phases": {}}
    with ExitStack() as stack:
        for repo in (host.ROOT, host.SIBLING):
            for key in ("quiet", "vm"):
                host.lock(repo, key, "acquire")
                stack.callback(host.lock, repo, key, "release")
        require(subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], stdout=subprocess.DEVNULL).returncode == 1,
                "a VM is already running")
        out.mkdir(mode=0o700)
        disk = args.image_dir.resolve() / f"ilinux-{args.run_name}.PRIVATE.img"
        stack.callback(lambda: disk.unlink(missing_ok=True) if not args.keep_image else None)
        record = make_disk(disk, installer)
        (out / "disk.json").write_text(json.dumps(record, indent=1) + "\n")
        problems = check_disk(disk, record, installer)
        require(not problems, "the fresh test disk fails its own check: " + "; ".join(problems))

        # Phase 1: install from the kit's RAM session.
        initrd = out / "initramfs.PRIVATE"
        if subprocess.run(["/bin/cp", "-c", str(base), str(initrd)]).returncode:
            raise ValueError("could not clone the base root")
        with initrd.open("ab") as stream:
            stream.write(tail)
            require(stream.tell() == initramfs_bytes, "initramfs length differs from the kit's record")
            stream.write(probe)
        try:
            code, text = run_vm(host, disk, image, initrd, vm_cmdline(bootargs, "ilinux.vm_ssd_install"),
                                out / "install-console.log", 1800)
        finally:
            initrd.unlink()
        lines = [line[line.index("VMINSTALL"):] for line in text.splitlines() if "VMINSTALL" in line]
        passed = code == 0 and "ILINUX_SSD_INSTALL_VM_PASS" in text
        problems = check_disk(disk, record, installer)
        result["phases"]["install"] = {"vm_exit": code, "guest_pass": passed, "disk_problems": problems,
                                       "guest_failures": [l for l in lines if "FAIL" in l]}
        print("\n".join(lines))
        esp_problems, cmdline = ["the install did not pass"], None
        if passed:
            files = fat32_files(disk, installer.LAYOUT[2][1])
            esp_problems, cmdline = check_esp(files, payload, record, bootargs)
            result["phases"]["install"]["esp_files"] = {name: len(data) for name, data in sorted(files.items())}
            (out / "initramfs.cpio.gz").write_bytes(files["aurora/v9/initramfs.cpio.gz"])
        result["phases"]["install"]["esp_problems"] = esp_problems

        # Phase 2: boot the installed system from the disk, as Stage 2 would.
        if passed and not problems and not esp_problems:
            code, text = run_vm(host, disk, image, out / "initramfs.cpio.gz", vm_cmdline(cmdline, "ilinux.vm_ssd_boot"),
                                out / "boot-console.log", 1500)
            lines = [line[line.index("VMBOOT"):] for line in text.splitlines() if "VMBOOT" in line]
            print("\n".join(lines))
            boot_problems = check_disk(disk, record, installer)
            result["phases"]["boot"] = {"vm_exit": code, "guest_pass": code == 0 and "ILINUX_SSD_BOOT_VM_PASS" in text,
                                        "disk_problems": boot_problems,
                                        "guest_failures": [l for l in lines if "FAIL" in l],
                                        "initramfs_lines": [l.strip() for l in text.splitlines() if "ilinux initramfs" in l]}
    phases = result["phases"]
    result["result"] = "PASS" if (phases["install"]["guest_pass"] and not phases["install"]["disk_problems"]
                                  and not phases["install"]["esp_problems"] and phases.get("boot", {}).get("guest_pass")
                                  and not phases.get("boot", {}).get("disk_problems", ["no boot"])) else "FAILED"
    result["image"] = str(disk) if args.keep_image else "deleted after the run"
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"result": result["result"], "run": out.name,
                      "install": {k: v for k, v in phases["install"].items() if k != "esp_files"},
                      "boot": phases.get("boot")}, indent=1))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
