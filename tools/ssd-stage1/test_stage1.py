#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the SSD Stage 1 tools. Fixtures only: no policy, disk or Recovery access."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import tempfile
import unittest
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = (HERE / "enroll_recovery.sh").read_text()
REVIEWED = (ROOT / "tools/usb1-ctrr/reenroll_recovery.sh").read_text()
spec = importlib.util.spec_from_file_location("ssd_stage1_prepare", HERE / "prepare.py")
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
ESP = "0b1c2d3e-4f50-4a6b-8c9d-aeb0c1d2e3f4"  # made up for the tests
FUNCTIONS = SCRIPT[SCRIPT.index("LAB='/Volumes"):SCRIPT.index("main() {\n")]  # constants and functions
ENABLED = "Kernel CTRR Status:          Enabled    (sip2): absent"
DISABLED = "Kernel CTRR Status:          Disabled   (sip2): 1"
PERMISSIVE = "Security Mode:               Permissive (smb0 && smb1): 1"
FULL = "Security Mode: Full (smb0): absent\n"


def fake_object(fields_offset=1000, size=8192):
    """A small stand-in boot object: noise, the magic and an empty block at fields_offset."""
    data = bytearray(hashlib.sha256(b"seed").digest() * (size // 32))
    at = fields_offset - 4 - len(prepare.MAGIC)
    data[at:at + len(prepare.MAGIC)] = prepare.MAGIC
    data[fields_offset - 4:fields_offset] = struct.pack("<I", 1)
    data[fields_offset:fields_offset + prepare.FIELDS.size] = bytes(prepare.FIELDS.size)
    assert bytes(data).count(prepare.MAGIC) == 1
    return bytes(data)


def policy(ctrr=DISABLED, mode=PERMISSIVE, reference="a" * 96, pairing="Paired"):
    rows = ["OS Type                                       : one true recoveryOS",
            "OS Pairing Status                             : " + pairing,
            "Pairing Integrity                             : Valid",
            "CustomKC or fuOS Image4 Hash            (coih): " + reference, mode, ctrr]
    return "\n".join(row for row in rows if row) + "\n"


class Prepare(unittest.TestCase):
    def test_fields_follow_auras_block(self):
        filled = prepare.fields(ESP)
        window, uuid, path, crc = prepare.FIELDS.unpack(filled)
        self.assertEqual((window, uuid.rstrip(b"\0").decode(), path.rstrip(b"\0").decode()),
                         (0, ESP, ";aurora/stage2.bin"))
        # src/stage1_config.c: CRC-32 from the version to the end of the path.
        self.assertEqual(crc, zlib.crc32(struct.pack("<I", 1) + filled[:-4]))
        for bad in (ESP.upper(), ESP[:-1], ""):
            with self.assertRaises(ValueError):
                prepare.fields(bad)

    def test_fill_takes_only_one_empty_block_where_the_build_put_it(self):
        data = fake_object()
        filled = prepare.fill(data, ESP, 1000)
        self.assertEqual(len(filled), len(data))
        self.assertEqual(filled[1000:1000 + 240], prepare.fields(ESP))
        self.assertEqual(filled[:1000] + bytes(240) + filled[1240:], data)
        with self.assertRaisesRegex(ValueError, "not where"):
            prepare.fill(data, ESP, 1004)
        with self.assertRaisesRegex(ValueError, "not empty"):
            prepare.fill(filled, ESP, 1000)
        with self.assertRaisesRegex(ValueError, "exactly once"):
            prepare.fill(data + prepare.MAGIC, ESP, 1000)
        with self.assertRaisesRegex(ValueError, "version"):
            prepare.fill(data[:996] + struct.pack("<I", 2) + data[1000:], ESP, 1000)

    def test_sparse_writing_keeps_holes_and_bytes(self):
        data = b"head" + bytes(64 << 20) + b"tail"  # APFS fills short gaps; the build's is 144 MiB
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "object"
            prepare.write_sparse(path, data)
            self.assertEqual(path.read_bytes(), data)
            self.assertLess(path.stat().st_blocks * 512, len(data) // 2)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_esp_id_takes_the_one_planned_partition(self):
        def diskutil(listing, infos):
            return lambda *args: listing if args == ("list",) else infos[args[1]]
        listing = {"AllDisksAndPartitions": [
            {"DeviceIdentifier": "disk0", "Partitions": [{"Content": "Apple_APFS", "DeviceIdentifier": "disk0s2"},
                                                         {"Content": "EFI", "DeviceIdentifier": "disk0s7"}]},
            {"DeviceIdentifier": "disk4", "Partitions": [{"Content": "EFI", "DeviceIdentifier": "disk4s1"}]}]}
        good = {"PartitionMapPartitionOffset": prepare.ESP_OFFSET, "TotalSize": prepare.ESP_BYTES,
                "Internal": True, "DiskUUID": ESP.upper()}
        other = {"PartitionMapPartitionOffset": 20480, "TotalSize": 209715200, "Internal": False, "DiskUUID": "x"}
        self.assertEqual(prepare.esp_id(diskutil(listing, {"disk0s7": good, "disk4s1": other})), ESP)
        with self.assertRaisesRegex(ValueError, "found 2"):
            prepare.esp_id(diskutil(listing, {"disk0s7": good, "disk4s1": good}))
        with self.assertRaisesRegex(ValueError, "found 0"):
            prepare.esp_id(diskutil(listing, {"disk0s7": dict(good, TotalSize=1 << 30), "disk4s1": other}))

    def test_diskutil_takes_plist_before_the_device(self):
        # diskutil info refuses "info disk0s3 -plist"; the fake above cannot show that.
        self.assertEqual(prepare.diskutil_argv("list"), ["/usr/sbin/diskutil", "list", "-plist"])
        self.assertEqual(prepare.diskutil_argv("info", "disk0s3"), ["/usr/sbin/diskutil", "info", "-plist", "disk0s3"])

    def test_this_mac_has_the_planned_partition(self):
        # Read-only, on the M5 itself: the real diskutil finds exactly one planned EFI partition.
        model = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.model"], capture_output=True, text=True)
        if model.returncode or model.stdout.strip() != "Mac17,6":
            self.skipTest("not the M5")
        self.assertTrue(prepare.UUID.fullmatch(prepare.esp_id()))  # the ID itself is never printed

    def test_pins_match_the_build(self):
        receipt = ROOT / "build/j716c-inline-candidate-ssd-stage1-v1/job/out/candidate.json"
        if not receipt.is_file():
            self.skipTest("private Stage 1 build not on this machine")
        record = json.loads(receipt.read_text())
        self.assertEqual((prepare.BOOT_BYTES, prepare.BOOT_SHA256, prepare.FIELDS_OFFSET),
                         (record["boot_object"]["bytes"], record["boot_object"]["sha256"],
                          record["config"]["fields_offset"]))
        data = prepare.pinned_build()
        filled = prepare.fill(data, ESP, prepare.FIELDS_OFFSET)
        at = prepare.FIELDS_OFFSET
        self.assertEqual(hashlib.sha256(filled[:at] + bytes(240) + filled[at + 240:]).hexdigest(), prepare.BOOT_SHA256)
        self.assertEqual(record["flags"], "RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora LAB_PROXY=1 DEBUGUSB_PROXY=1")

    def test_one_paste_line(self):
        line = prepare.command("0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(line.count("\n"), 0)
        self.assertIn(hashlib.sha256(SCRIPT.encode()).hexdigest(), line)
        self.assertIn("/tools/ssd-stage1/enroll_recovery.sh'", line)
        self.assertTrue(line.endswith('/bin/bash "$t" --enroll-approved)'))
        self.assertLess(len(SCRIPT.encode()), prepare.MAX_SCRIPT_BYTES)
        with self.assertRaises(ValueError):
            prepare.command("HEAD")


class RecoveryLine(unittest.TestCase):
    def test_the_committed_line_downloads_this_exact_script(self):
        line = (HERE / "recovery-command.txt").read_text()
        self.assertTrue(line.endswith("\n") and line.count("\n") == 1)
        commit = re.search(r"/nickyrice04/ilinux/([0-9a-f]{40})/tools/ssd-stage1/enroll_recovery.sh", line).group(1)
        self.assertEqual(line[:-1], prepare.command(commit))  # re-render after any script change
        stored = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:tools/ssd-stage1/enroll_recovery.sh"],
                                capture_output=True)
        if stored.returncode:
            self.skipTest("the pinned commit is not in this checkout")
        self.assertEqual(stored.stdout, SCRIPT.encode())


class Script(unittest.TestCase):
    def test_syntax_guard_and_constants(self):
        subprocess.run(["/bin/bash", "-n", "-c", SCRIPT], check=True, timeout=5)
        proc = subprocess.run(["/bin/bash", str(HERE / "enroll_recovery.sh")], capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing approved enrollment invocation", proc.stderr)
        values = dict(re.findall(r"^([A-Z0-9_]+)='?([^'\n]*)'?$", SCRIPT, re.M))
        self.assertEqual((int(values["IMAGE_BYTES"]), values["UNFILLED_SHA"], int(values["FIELDS_OFFSET"])),
                         (prepare.BOOT_BYTES, prepare.BOOT_SHA256, prepare.FIELDS_OFFSET))
        self.assertEqual((int(values["ESP_OFFSET"]), int(values["ESP_BYTES"]), values["STAGE2_PATH"]),
                         (prepare.ESP_OFFSET, prepare.ESP_BYTES, ";" + prepare.STAGE2_PATH))
        self.assertEqual(values["IMAGE"].strip('"'), "$KIT/" + prepare.NAME)
        self.assertEqual(values["KIT"].strip('"'), "$DATA/" + prepare.KIT)

    def test_reviewed_blocks_are_reused_verbatim(self):
        shared = REVIEWED[REVIEWED.index("plist() {\n"):REVIEWED.index("main() {\n")]
        self.assertIn(shared, SCRIPT)
        environment = REVIEWED[REVIEWED.index('    [ "$(/usr/bin/id -u)" = 0 ] &&'):
                               REVIEWED.index("    policies_checked\n    [ \"$ctrr\" != Unknown ]")]
        self.assertIn(environment, SCRIPT)
        writer = '/usr/bin/kmutil configure-boot --custom-boot-object "$IMAGE" --volume "$LAB" --compress </dev/tty'
        self.assertEqual((SCRIPT.count(writer), REVIEWED.count(writer)), (1, 1))

    def test_only_reviewed_tools(self):
        tools = sorted(set(re.findall(r"(?<![\w/])/(?:usr/)?s?bin/[a-z0-9]+", SCRIPT)))
        self.assertEqual(tools, ["/bin/bash", "/bin/dd", "/sbin/sha256", "/usr/bin/bputil", "/usr/bin/head",
                                 "/usr/bin/id", "/usr/bin/kmutil", "/usr/bin/od", "/usr/bin/openssl",
                                 "/usr/bin/plutil", "/usr/bin/shasum", "/usr/bin/stat", "/usr/bin/tail",
                                 "/usr/bin/tr", "/usr/sbin/diskutil", "/usr/sbin/sysctl"])
        self.assertNotIn("bputil -nc", SCRIPT)  # this script never changes the policy


class StagedObject(unittest.TestCase):
    """The real staged_object() against real files; only ownership is faked (no root here)."""

    def run_check(self, data, esp=ESP, size=None, owner="0:700 0:600"):
        unfilled = fake_object()
        text = FUNCTIONS.replace("/usr/bin/stat", "fake_stat")
        kit_owner, image_owner = owner.split()
        fake = (f"fake_stat() {{ case \"$2\" in '%u:%Lp') [ \"$3\" = \"$KIT\" ] && echo {kit_owner} || echo {image_owner} ;;"
                " *) /usr/bin/stat \"$@\" ;; esac; }\n")
        with tempfile.TemporaryDirectory() as base:
            kit = Path(base) / "kit"
            kit.mkdir()
            image = kit / "ssd-stage1.macho"
            image.write_bytes(data)
            body = (fake + text + f"\nKIT={kit}; IMAGE={image}; FIELDS_OFFSET=1000; IMAGE_BYTES={size or len(unfilled)}; "
                    f"UNFILLED_SHA={hashlib.sha256(unfilled).hexdigest()}\nidentity=\nstaged_object {esp}\necho PASSED\n")
            return subprocess.run(["/bin/bash", "-eu", "-c", body], capture_output=True, text=True, timeout=10,
                                  env={"LC_ALL": "C"})

    def test_the_filled_build_passes(self):
        proc = self.run_check(prepare.fill(fake_object(), ESP, 1000))
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "PASSED"), proc.stderr)

    def test_anything_else_stops(self):
        good = bytearray(prepare.fill(fake_object(), ESP, 1000))
        other = "1a2b3c4d-5e6f-4071-8293-a4b5c6d7e8f9"
        cases = {
            "staged EFI partition ID": (bytes(good), {"esp": other}),
            "differs from the pinned build": (bytes(good[:5000]) + b"\xff" + bytes(good[5001:]), {}),
            "staged proxy window": (prepare.fill(fake_object(), ESP, 1000)[:1000] + struct.pack("<I", 5)
                                    + bytes(good[1004:]), {}),
            "staged Stage 2 path": (bytes(good[:1044]) + b";aurora/other.bin\0" + bytes(good[1062:]), {}),
            "staged checksum": (bytes(good[:1236]) + bytes(4) + bytes(good[1240:]), {}),
            "staged object length": (bytes(good) + b"\0", {}),
            "staged object ownership": (bytes(good), {"owner": "501:700 0:600"}),
        }
        for reason, (data, options) in cases.items():
            with self.subTest(reason):
                proc = self.run_check(data, **options)
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertIn(reason, proc.stderr)
                self.assertNotIn(ESP, proc.stdout + proc.stderr)


class EspId(unittest.TestCase):
    """The real esp_id() with diskutil answering from fixtures; plutil is the real one."""

    def run_esp(self, partitions, infos, stores=1):
        files = {}
        inventory = {"Containers": [{"ContainerReference": "disk3",
                                     "PhysicalStores": [{"DeviceIdentifier": "disk0s2"}] * stores}]}
        files["store"] = plistlib.dumps({"ParentWholeDisk": "disk0"})
        files["list"] = plistlib.dumps({"AllDisksAndPartitions": [{"DeviceIdentifier": "disk0", "Partitions": partitions}]})
        for name, info in infos.items():
            files[name] = plistlib.dumps(info)
        with tempfile.TemporaryDirectory() as base:
            for name, data in files.items():
                (Path(base) / name).write_bytes(data)
            fake = (f"fake_diskutil() {{ case \"$1 $2\" in 'info -plist') case \"$3\" in disk0s2) cat {base}/store ;;"
                    f" *) cat {base}/$3 ;; esac ;; 'list -plist') cat {base}/list ;; esac; }}\n")
            body = (fake + FUNCTIONS.replace("/usr/sbin/diskutil", "fake_diskutil")
                    + f"\ninventory=$(cat {base}/inventory); container_index=0\nesp_id\n")
            (Path(base) / "inventory").write_bytes(plistlib.dumps(inventory))
            return subprocess.run(["/bin/bash", "-eu", "-c", body], capture_output=True, text=True, timeout=10,
                                  env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})

    def test_the_planned_partition_and_nothing_else(self):
        parts = [{"Content": "Apple_APFS", "DeviceIdentifier": "disk0s2"}, {"Content": "EFI", "DeviceIdentifier": "disk0s7"},
                 {"Content": "Linux Filesystem", "DeviceIdentifier": "disk0s4"}]
        good = {"PartitionMapPartitionOffset": 493594738688, "TotalSize": 2147483648, "DiskUUID": ESP.upper()}
        proc = self.run_esp(parts, {"disk0s7": good})
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, ESP), proc.stderr)
        self.assertEqual(self.run_esp(parts, {"disk0s7": dict(good, TotalSize=1 << 30)}).returncode, 1)
        self.assertEqual(self.run_esp(parts, {"disk0s7": dict(good, PartitionMapPartitionOffset=4096)}).returncode, 1)
        twice = parts + [{"Content": "EFI", "DeviceIdentifier": "disk0s8"}]
        self.assertEqual(self.run_esp(twice, {"disk0s7": good, "disk0s8": good}).returncode, 1)
        self.assertEqual(self.run_esp(parts, {"disk0s7": good}, stores=2).returncode, 1)
        foreign = [{"Content": "EFI", "DeviceIdentifier": "disk5s1"}]
        self.assertEqual(self.run_esp(foreign, {"disk5s1": good}).returncode, 1)


class Flow(unittest.TestCase):
    """The real end of main, from the policy checks to the writer, with Apple tools replaced."""
    FAKES = r'''
fake_bputil() {
    local n
    case "$3" in
        LAB) n=$(cat "$STATE"); echo $((n + 1)) > "$STATE"; eval "printf '%s' \"\$RAW$n\"" ;;
        ORIGINAL) printf '%s' "$ORIG" ;;
    esac
}
fake_writer() { printf 'kmutil %s\n' "$*" >> "$EVENT"; return "$WRITER_EXIT"; }
fake_stat() { printf '%s\n' "$IDENT"; }
mount_info() { printf 'group'; }
plist() { printf '%s\n' "$FINAL_GROUP"; }
esp_id() { [ "$ESP_OK" = 1 ] && printf '%s\n' 0b1c2d3e-4f50-4a6b-8c9d-aeb0c1d2e3f4; }
staged_object() { [ "$OBJECT_OK" = 1 ] || stop 'staged object differs from the pinned build'; identity=$IDENT; }
lab_group=LAB; orig_group=ORIGINAL; data_group=LAB; IMAGE=/staged/ssd-stage1.macho
'''

    def run_flow(self, **changes):
        start = SCRIPT.index("    policies_checked\n    [ \"$ctrr\" = Disabled ]")
        tail = SCRIPT[start:SCRIPT.index('\nif [ "$#" -ne 1 ]')]
        text = FUNCTIONS + self.FAKES + "main() {\n    local lab_policy orig_policy orig_mode lab_mode identity ctrr esp final=Unknown\n" + tail + "\nmain"
        # policies_checked reads policies through bputil; the fakes stand in for Apple's tools.
        for real, fake in (("/usr/bin/bputil", "fake_bputil"), ("/usr/bin/kmutil", "fake_writer"),
                           ("/usr/bin/stat", "fake_stat"), ("</dev/tty", "</dev/null")):
            text = text.replace(real, fake)
        with tempfile.TemporaryDirectory() as base:
            state, event = Path(base) / "state", Path(base) / "events"
            state.write_text("0\n")
            env = {"LC_ALL": "C", "STATE": str(state), "EVENT": str(event), "RAW0": policy(), "RAW1": policy(),
                   "ORIG": FULL, "WRITER_EXIT": "0", "IDENT": "same", "FINAL_GROUP": "LAB", "ESP_OK": "1",
                   "OBJECT_OK": "1", "LAB": "/Volumes/iLinux Boot Lab"}
            env.update(changes)
            proc = subprocess.run(["/bin/bash", "-eu", "-c", text], env=env, capture_output=True, text=True, timeout=10)
            return proc, (event.read_text().splitlines() if event.exists() else [])

    def test_a_disabled_lab_with_the_right_object_is_enrolled(self):
        proc, events = self.run_flow()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(events, ["kmutil configure-boot --custom-boot-object /staged/ssd-stage1.macho "
                                  "--volume /Volumes/iLinux Boot Lab --compress"])
        self.assertIn("SSD Stage 1 enrolled with Lab Kernel CTRR Disabled", proc.stdout)
        self.assertNotIn("0b1c2d3e", proc.stdout + proc.stderr)

    def test_nothing_is_written_unless_every_check_passes(self):
        for changes, reason in (({"RAW0": policy(ENABLED)}, "Lab Kernel CTRR not Disabled"),
                                ({"RAW0": policy(mode="Security Mode: Reduced (smb0): 1")}, "Lab Permissive"),
                                ({"ORIG": "Security Mode: Reduced (smb0): 1\n"}, "Macintosh HD Full"),
                                ({"RAW0": policy(pairing="Not Paired")}, "Lab pairing value"),
                                ({"RAW0": policy(reference="not-a-reference!")}, "Lab custom reference value"),
                                ({"ESP_OK": "0"}, "EFI partition identity"),
                                ({"OBJECT_OK": "0"}, "differs from the pinned build"),
                                ({"FINAL_GROUP": "OTHER"}, "last target check")):
            with self.subTest(reason):
                proc, events = self.run_flow(**changes)
                self.assertEqual((proc.returncode, events), (1, []), proc.stdout)
                self.assertIn(reason, proc.stderr)

    def test_writer_failure_and_an_unconfirmed_readback(self):
        proc, events = self.run_flow(WRITER_EXIT="9")
        self.assertEqual((proc.returncode, len(events)), (1, 1))
        self.assertIn("Apple writer outcome unconfirmed", proc.stderr)
        proc, events = self.run_flow(RAW1=policy(""))
        self.assertEqual((proc.returncode, len(events)), (4, 1))
        self.assertIn("Lab Kernel CTRR reads Unknown", proc.stderr)


if __name__ == "__main__":
    unittest.main()
