#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests of ilinux-ssd-install: run with python3 -m unittest discover -s tools/usb1-omarchy/ssd."""
import gzip
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_loader = importlib.machinery.SourceFileLoader("ilinux_ssd_install", str(HERE / "ilinux-ssd-install"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
tool = importlib.util.module_from_spec(_spec)
_loader.exec_module(tool)

ESP_ID = "0b1c2d3e-4f50-4a6b-8c9d-aeb0c1d2e3f4"  # made up for the tests
ROOT_ID = "1a2b3c4d-5e6f-4071-8293-a4b5c6d7e8f9"


def sfdisk_dump(sector=512, layout=tool.LAYOUT, label="gpt"):
    parts = []
    for number, (kind, offset, size, _) in enumerate(layout, start=1):
        parts.append({"node": f"/dev/nvme0n1p{number}", "start": offset // sector, "size": size // sector,
                      "type": kind, "uuid": f"00000000-0000-4000-8000-{number:012d}"})
    return {"label": label, "sectorsize": sector, "partitions": parts[::-1]}  # any order


def parse_newc(data):
    """[(name, mode, data, rdevmajor, rdevminor)] of a newc archive, up to its trailer."""
    found, i = [], 0
    while True:
        assert data[i:i + 6] == b"070701", i
        fields = [int(data[i + 6 + 8 * k:i + 14 + 8 * k], 16) for k in range(13)]
        namesize, filesize = fields[11], fields[6]
        name = data[i + 110:i + 110 + namesize - 1].decode()
        i = (i + 110 + namesize + 3) & ~3
        body = data[i:i + filesize]
        i = (i + filesize + 3) & ~3
        if name == "TRAILER!!!":
            return found, i
        found.append((name, fields[1], body, fields[9], fields[10]))


class Layout(unittest.TestCase):
    def test_the_recorded_table_matches_in_bytes_whatever_the_sector_size(self):
        self.assertTrue(tool.matches(sfdisk_dump(512)))
        self.assertTrue(tool.matches(sfdisk_dump(4096)))
        self.assertFalse(tool.matches(sfdisk_dump(label="dos")))
        moved = list(tool.LAYOUT)
        kind, offset, size, role = moved[3]
        moved[3] = (kind, offset, size - (1 << 20), role)
        self.assertFalse(tool.matches(sfdisk_dump(layout=moved)))
        retyped = list(tool.LAYOUT)
        retyped[2] = (tool.LINUX,) + retyped[2][1:]
        self.assertFalse(tool.matches(sfdisk_dump(layout=retyped)))
        self.assertFalse(tool.matches(sfdisk_dump(layout=tool.LAYOUT[:4])))

    def test_the_layout_is_the_plans_and_fills_the_disk(self):
        plan = (ROOT / "native/storage/j716c-ssd-install-plan.md").read_text()
        section = plan.split("## Space made, December 3", 1)[1].split("\n## ", 1)[0]
        # The plan records exact bytes for the container and the two new partitions.
        rows = re.findall(r"^\| disk0s\d+, [^|]+\| ([\d,]+) B \| ([\d,]+) B", section, re.M)
        recorded = [(int(o.replace(",", "")), int(s.replace(",", ""))) for o, s in rows]
        self.assertEqual(recorded, [(o, s) for _, o, s, _ in tool.LAYOUT[1:4]])
        # 4,096-byte blocks: the GPT takes blocks 0-5 at the start and its backup the last five.
        self.assertEqual(tool.LAYOUT[0][1], 6 * 4096)
        self.assertEqual(tool.DISK_BYTES - (tool.LAYOUT[-1][1] + tool.LAYOUT[-1][2]), 5 * 4096)
        for (_, offset, size, _), (_, following, _, _) in zip(tool.LAYOUT, tool.LAYOUT[1:]):
            self.assertLessEqual(offset + size, following)
        # diskutil placed the new partitions right after the container: 128 KiB aligned, not 1 MiB.
        for _, offset, _, role in tool.LAYOUT:
            if role != "apple":
                self.assertEqual((offset % (128 << 10), offset % (1 << 20)), (0, 640 << 10))

    def test_exactly_one_disk_must_hold_it(self):
        with tempfile.TemporaryDirectory() as base:
            block = Path(base)
            for name, sectors in (("nvme0n1", tool.DISK_BYTES // 512), ("nvme0n2", 8192), ("loop0", 1 << 30),
                                  ("sda", tool.DISK_BYTES // 512)):
                (block / name).mkdir()
                (block / name / "size").write_text(f"{sectors}\n")
            tables = {"/dev/nvme0n1": sfdisk_dump(4096), "/dev/sda": sfdisk_dump(label="dos")}
            node, dump = tool.find_disk(block, lambda node: tables[node])
            self.assertEqual(node, "/dev/nvme0n1")
            tables["/dev/sda"] = sfdisk_dump(512)
            with self.assertRaisesRegex(tool.Refused, "found 2"):
                tool.find_disk(block, lambda node: tables[node])
            tables["/dev/sda"] = tables["/dev/nvme0n1"] = sfdisk_dump(label="dos")
            with self.assertRaisesRegex(tool.Refused, "found 0"):
                tool.find_disk(block, lambda node: tables[node])

    def test_roles_follow_disk_order(self):
        found = tool.roles(sfdisk_dump(4096))
        self.assertEqual([p["node"] for p in found["apple"]], ["/dev/nvme0n1p1", "/dev/nvme0n1p2", "/dev/nvme0n1p5"])
        self.assertEqual(found["esp"][0]["node"], "/dev/nvme0n1p3")
        self.assertEqual(found["root"][0]["node"], "/dev/nvme0n1p4")

    def test_partition_ids_are_lowercase_or_refused(self):
        self.assertEqual(tool.partuuid({"uuid": ESP_ID.upper()}), ESP_ID)
        for bad in ("", "not-a-uuid", ESP_ID + "0", ESP_ID.replace("a", "g")):
            with self.assertRaises(tool.Refused):
                tool.partuuid({"uuid": bad})


class Targets(unittest.TestCase):
    def problem(self, role, signature, names=(), reinstall=False):
        return tool.target_problem(role, "/dev/x", reinstall, lambda node: signature, lambda node: set(names))

    def test_the_first_install_takes_the_partitions_as_macos_left_them(self):
        self.assertIsNone(self.problem("root", ""))
        self.assertIsNone(self.problem("esp", ""))
        self.assertIsNone(self.problem("esp", "vfat"))  # the empty FAT32 diskutil wrote
        self.assertIsNone(self.problem("esp", "vfat", [".fseventsd", ".Trashes"]))

    def test_anything_else_needs_reinstall(self):
        self.assertIn("--reinstall", self.problem("esp", "vfat", ["aurora", ".Trashes"]))
        self.assertIn("aurora", self.problem("esp", "vfat", ["aurora"]))
        self.assertIn("btrfs", self.problem("root", "btrfs"))
        self.assertIn("vfat", self.problem("root", "vfat"))
        self.assertIn("apfs", self.problem("esp", "apfs"))
        self.assertIsNone(self.problem("root", "btrfs", reinstall=True))
        self.assertIsNone(self.problem("esp", "vfat", ["aurora"], reinstall=True))


class Speakers(unittest.TestCase):
    UNITS = {"usr/lib/systemd/system": ["speakerguardd-v2.service", "aurora-speaker-upgrade.service",
                                        "speakerguardd-v2-seat.path", "bluetooth.service"],
             "usr/lib/systemd/user": ["speakerguardd-v2-graph.service"]}

    def make(self, base):
        root = Path(base)
        for source, names in self.UNITS.items():
            masks = root / source.replace("usr/lib", "etc")
            (root / source).mkdir(parents=True)
            masks.mkdir(parents=True, exist_ok=True)
            for name in names:
                (root / source / name).write_text("[Unit]\n")
                if name != "bluetooth.service":
                    (masks / name).symlink_to("/dev/null")
        for name in tool.SPEAKER_LOCKS:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("lock\n")
        return root

    def test_the_shipped_lock_passes(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.make(base)
            self.assertIsNone(tool.speaker_problem(root))
            self.assertEqual(tool.speaker_units(root), 4)

    def test_a_lifted_mask_a_missing_lock_or_a_prepared_test_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.make(base)
            (root / "etc/systemd/user/speakerguardd-v2-graph.service").unlink()
            self.assertIn("speakerguardd-v2-graph.service", tool.speaker_problem(root))
        with tempfile.TemporaryDirectory() as base:
            root = self.make(base)
            mask = root / "etc/systemd/system/speakerguardd-v2.service"
            mask.unlink()
            mask.symlink_to("/usr/lib/systemd/system/speakerguardd-v2.service")
            self.assertIn("not masked", tool.speaker_problem(root))
        with tempfile.TemporaryDirectory() as base:
            root = self.make(base)
            (root / tool.SPEAKER_LOCKS[1]).unlink()
            self.assertIn("lock file missing", tool.speaker_problem(root))
        with tempfile.TemporaryDirectory() as base:
            root = self.make(base)
            (root / "etc/speakerguardd").mkdir()
            self.assertIn("prepared", tool.speaker_problem(root))
        with tempfile.TemporaryDirectory() as base:
            self.assertIn("no speaker units", tool.speaker_problem(Path(base)))


class Files(unittest.TestCase):
    MANIFEST = {"label": "v9", "release": "7.3.0-1-51-ARCH", "stage2": "stage2.bin", "kernel": "Image.gz",
                "tree": "t6050-j716c.dtb", "bootargs": "console=tty0 rw"}

    def test_fstab_names_partitions_by_id_and_tolerates_a_missing_esp(self):
        lines = tool.fstab(ROOT_ID, ESP_ID).splitlines()[1:]
        self.assertEqual([line.split()[1] for line in lines], ["/", "/home", "/.snapshots", "/boot/efi"])
        self.assertTrue(all(line.startswith(f"PARTUUID={ROOT_ID} ") for line in lines[:3]))
        self.assertIn("subvol=@home", lines[1])
        self.assertIn("compress=zstd", lines[0])
        self.assertTrue(lines[3].startswith(f"PARTUUID={ESP_ID} /boot/efi vfat "))
        self.assertIn("nofail", lines[3])

    def test_stage2_gets_two_lines_and_no_terminator(self):
        with tempfile.TemporaryDirectory() as base:
            saved, tool.PAYLOAD = tool.PAYLOAD, Path(base)
            try:
                (Path(base) / "stage2.bin").write_bytes(b"\x00STAGE2\x00")
                data = tool.stage2(self.MANIFEST, ESP_ID, ROOT_ID)
            finally:
                tool.PAYLOAD = saved
        self.assertTrue(data.startswith(b"\x00STAGE2\x00"))
        lines = data[len(b"\x00STAGE2\x00"):].decode().split("\n")
        self.assertEqual(lines[0], f"boot={ESP_ID};aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz")
        self.assertEqual(lines[1], f"chosen.bootargs=console=tty0 rw root=PARTUUID={ROOT_ID} "
                                   "rootflags=subvol=@,noatime,compress=zstd")
        self.assertEqual(lines[2], "")  # newline-terminated, nothing after
        self.assertEqual(len(lines[0].split(";")), 4)

    def test_payload_digests_are_checked(self):
        with tempfile.TemporaryDirectory() as base:
            saved, tool.PAYLOAD = tool.PAYLOAD, Path(base)
            try:
                (Path(base) / "stage2.bin").write_bytes(b"abc")
                entry = {"bytes": 3, "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}
                (Path(base) / "manifest.json").write_text(json.dumps(dict(self.MANIFEST, files={"stage2.bin": entry})))
                self.assertEqual(tool.payload()["label"], "v9")
                (Path(base) / "stage2.bin").write_bytes(b"abd")
                with self.assertRaisesRegex(tool.Refused, "damaged"):
                    tool.payload()
            finally:
                tool.PAYLOAD = saved

    def test_adapt_makes_an_installed_system(self):
        with tempfile.TemporaryDirectory() as base:
            target = Path(base)
            (target / "etc/sudoers.d").mkdir(parents=True)
            (target / "etc/systemd/system").mkdir(parents=True)
            (target / "etc/machine-id").write_text("0123456789abcdef0123456789abcdef\n")
            (target / "etc/machine-id").chmod(0o444)
            (target / tool.SESSION_UNIT).write_text("ExecStart=/usr/local/lib/ilinux/session-setup\n")
            tool.adapt(target, check_sudoers=False)
            machine_id = (target / "etc/machine-id").read_text()
            self.assertRegex(machine_id, r"^[0-9a-f]{32}\n$")
            self.assertNotEqual(machine_id, "0123456789abcdef0123456789abcdef\n")
            self.assertEqual(stat.S_IMODE((target / "etc/machine-id").stat().st_mode), 0o444)
            rule = target / tool.INSTALLED_SUDOERS
            self.assertEqual(stat.S_IMODE(rule.stat().st_mode), 0o440)
            self.assertTrue(rule.read_text().endswith("omarchy ALL=(ALL:ALL) NOPASSWD: ALL\n"))
            self.assertIn("sudo -n", rule.read_text())  # why: the tools' lock-up paths cannot ask
            unit = (target / tool.SESSION_UNIT).read_text()
            self.assertIn("ExecStart=/usr/local/lib/ilinux/desktop-defaults", unit)
            self.assertNotIn("session-setup", unit)
            self.assertNotIn("ConditionPathExists", unit)

    def test_the_boot_copy_for_the_m1_is_private_and_explained(self):
        with tempfile.TemporaryDirectory() as home:
            data = b"STAGE2" + f"boot={ESP_ID};x\n".encode()
            path = tool.save_boot_copy(data, "v9", home, os.getuid(), os.getgid(), stamp="20261203-120000")
            self.assertEqual(path, Path(home) / "ilinux-ssd-20261203-120000" / "ssd-boot-v9.PRIVATE.bin")
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            note = (path.parent / "README.txt").read_text()
            self.assertIn("ssd-boot-v9 profile", note)
            self.assertIn("build/usb1-omarchy-m1/ssd-boot-v9.PRIVATE.bin", note)
            self.assertIn("never commit", note)
            self.assertNotIn(ESP_ID, note)

    def test_the_copy_leaves_out_ram_session_state_but_not_the_owners_files(self):
        for item in ("/usr/share/ilinux/session-account", "/etc/sudoers.d/90-ilinux-ram-session",
                     "/etc/pacman.d/gnupg/*", "/usr/local/bin/ilinux-ssd-install", "/usr/local/lib/ilinux/ssd",
                     "/var/lib/systemd/random-seed"):
            self.assertIn(item, tool.EXCLUDES)
        self.assertFalse([item for item in tool.EXCLUDES if item.startswith(("/home", "/root", "/etc/NetworkManager"))])


class Initramfs(unittest.TestCase):
    RELEASE = "7.3.0-1-51-ARCH"

    def fake_root(self, base):
        """A merged-/usr root: lib and bin are links, one library is an absolute link."""
        root = Path(base)
        (root / "usr/bin").mkdir(parents=True)
        (root / "usr/lib/modules" / self.RELEASE / "kernel/fs/btrfs").mkdir(parents=True)
        (root / "usr/lib/modules" / self.RELEASE / "kernel/drivers/nvme").mkdir(parents=True)
        (root / "lib").symlink_to("usr/lib")
        (root / "bin").symlink_to("usr/bin")
        for program in tool.INITRAMFS_PROGRAMS:
            (root / program.lstrip("/")).write_bytes(b"\x7fELF " + program.encode())
            (root / program.lstrip("/")).chmod(0o755)
        (root / "usr/lib/ld-linux-aarch64.so.1").write_bytes(b"\x7fELF loader")
        (root / "usr/lib/libc.so.6").write_bytes(b"\x7fELF libc")
        (root / "usr/lib/libz.so.1.3.1").write_bytes(b"\x7fELF zlib")
        (root / "usr/lib/libz.so.1").symlink_to("/usr/lib/libz.so.1.3.1")  # absolute, inside the root
        for module in ("kernel/drivers/nvme/apple-sart.ko", "kernel/drivers/nvme/nvme-apple.ko",
                       "kernel/fs/btrfs/xor.ko", "kernel/fs/btrfs/btrfs.ko"):
            (root / "usr/lib/modules" / self.RELEASE / module).write_bytes(b"\x7fELF " + module.encode())
        return root

    def ldd(self, program):
        lines = ["\tlinux-vdso.so.1 (0x0000ffff00000000)", "\tlibc.so.6 => /usr/lib/libc.so.6 (0x1)",
                 "\t/lib/ld-linux-aarch64.so.1 (0x2)"]
        if program.endswith("kmod"):
            lines.insert(1, "\tlibz.so.1 => /usr/lib/libz.so.1 (0x3)")
        return "\n".join(lines) + "\n"

    def show(self, root):
        mods = f"{root}/lib/modules/{self.RELEASE}/kernel"
        answers = {"apple_sart": f"insmod {mods}/drivers/nvme/apple-sart.ko\n",
                   "nvme_apple": f"insmod {mods}/drivers/nvme/apple-sart.ko\ninsmod {mods}/drivers/nvme/nvme-apple.ko\n",
                   "btrfs": f"builtin crc32c\ninsmod {mods}/fs/btrfs/xor.ko\ninsmod {mods}/fs/btrfs/btrfs.ko max_inline=0\n"}
        return lambda name: answers[name]

    def test_a_merged_usr_initramfs_with_its_modules_in_order(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.fake_root(base)
            packed, modules = tool.build_initramfs(root, self.RELEASE, ldd=self.ldd, show=self.show(root))
        data = gzip.decompress(packed)
        self.assertEqual(packed[:10], bytes.fromhex("1f8b08000000000002ff"))  # mtime 0: reproducible
        entries, end = parse_newc(data)
        self.assertEqual(len(data) % 512, 0)
        self.assertFalse(data[end:].strip(b"\0"))
        names = {name: (mode, body, major, minor) for name, mode, body, major, minor in entries}
        self.assertEqual(len(names), len(entries))
        for link, target in tool.TOP_LINKS:
            self.assertEqual((stat.S_ISLNK(names[link][0]), names[link][1]), (True, target.encode()))
        self.assertFalse([n for n in names if n.split("/")[0] in ("lib", "bin", "sbin", "lib64") and "/" in n])
        mode, _, major, minor = names["dev/console"]
        self.assertEqual((stat.S_ISCHR(mode), major, minor), (True, 5, 1))
        self.assertEqual(names["usr/lib/libz.so.1.3.1"][1], b"\x7fELF zlib")
        self.assertEqual(names["usr/lib/libz.so.1"][1], b"/usr/lib/libz.so.1.3.1")
        self.assertTrue(stat.S_ISREG(names["usr/lib/ld-linux-aarch64.so.1"][0]))
        self.assertEqual(names["usr/bin/insmod"][1], b"kmod")
        prefix = f"/usr/lib/modules/{self.RELEASE}/kernel/"
        self.assertEqual(modules, [prefix + "drivers/nvme/apple-sart.ko", prefix + "drivers/nvme/nvme-apple.ko",
                                   prefix + "fs/btrfs/xor.ko", prefix + "fs/btrfs/btrfs.ko"])
        for module in modules:
            self.assertEqual(stat.S_IMODE(names[module.lstrip("/")][0]), 0o644)
        init = names["init"][1].decode()
        self.assertEqual(stat.S_IMODE(names["init"][0]), 0o755)
        loads = re.findall(r"^insmod (\S+)(.*?) \|\|", init, re.M)
        self.assertEqual([path for path, _ in loads], modules)
        self.assertEqual(loads[-1][1], " max_inline=0")
        self.assertIn("exec switch_root /new_root /usr/lib/systemd/systemd", init)
        # Every directory comes before what it holds.
        seen = set()
        for name, mode, _, _, _ in entries:
            parent = name.rsplit("/", 1)[0] if "/" in name else ""
            self.assertTrue(parent == "" or parent in seen, name)
            seen.add(name)

    def test_the_init_script_parses_in_bash(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("no bash on this machine")
        script = tool.INIT.replace("@INSMOD@", 'insmod /usr/lib/x.ko || say "insmod x.ko failed"')
        result = subprocess.run([bash, "-n"], input=script, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_missing_library_or_module_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.fake_root(base)
            with self.assertRaisesRegex(tool.Refused, "missing library"):
                tool.build_initramfs(root, self.RELEASE, ldd=lambda p: "\tlibfoo.so.1 => not found\n",
                                     show=self.show(root))
            with self.assertRaisesRegex(tool.Refused, "modules were not found"):
                tool.build_initramfs(root, self.RELEASE, ldd=self.ldd, show=lambda name: "")
            (root / "usr/lib/libc.so.6").unlink()
            with self.assertRaisesRegex(tool.Refused, "missing in the root"):
                tool.build_initramfs(root, self.RELEASE, ldd=self.ldd, show=self.show(root))

    def test_links_resolve_inside_the_root(self):
        with tempfile.TemporaryDirectory() as base:
            root = self.fake_root(base)
            self.assertEqual(tool.real_path(root, "/lib/libz.so.1"), "usr/lib/libz.so.1.3.1")
            self.assertEqual(tool.real_path(root, "/bin/../lib/libc.so.6"), "usr/lib/libc.so.6")
            (root / "usr/lib/loop").symlink_to("loop")
            with self.assertRaisesRegex(tool.Refused, "too many links"):
                tool.real_path(root, "/usr/lib/loop")
        self.assertEqual(tool.normal("/lib64/ld.so"), "usr/lib/ld.so")
        self.assertEqual(tool.normal("/usr/lib/x"), "usr/lib/x")


if __name__ == "__main__":
    unittest.main()
