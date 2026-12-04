#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the Omarchy kit tools. Inputs are synthetic. Where a private build output is on
this machine, it is also checked against what the tools promise; elsewhere those tests skip."""
import gzip
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location("usb1_omarchy_test_" + name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


firmware = load("firmware")
build_kit = load("build_kit")
desktop_dt = load("desktop_dt")


def load_script(name, path):
    from importlib.machinery import SourceFileLoader
    loader = SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


wifi_report = load_script("ilinux_wifi_report", HERE / "overlay-root/usr/local/bin/ilinux-wifi-report")
thermald = load_script("ilinux_thermald", HERE / "overlay-root/usr/local/lib/ilinux/thermald")
thermal_qual = load_script("ilinux_thermal_qual", HERE / "overlay-root/usr/local/bin/ilinux-thermal-qual")
desktop_defaults = load_script("ilinux_desktop_defaults", HERE / "overlay-root/usr/local/lib/ilinux/desktop-defaults")
power_check = load_script("ilinux_power_check", HERE / "overlay-root/usr/local/bin/ilinux-power-check")
notch_tool = load_script("ilinux_notch", HERE / "overlay-root/usr/local/bin/ilinux-notch")
_spec = importlib.util.spec_from_file_location("thermal_summary", ROOT / "benchmarks/thermal_summary.py")
thermal_summary = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(thermal_summary)
_spec = importlib.util.spec_from_file_location("native_parity", ROOT / "benchmarks/native_parity.py")
native_parity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(native_parity)
FAKE_BENCH = [(name, mode, b"\x7fELF fake" if pin else b"text") for name, (_, mode, pin) in build_kit.BENCH_FILES.items()]
FAKE_MODULE = b"\x7fELF" + b"\0" * 60 + b"vermagic=" + build_kit.RELEASE.encode() + b" SMP preempt mod_unload aarch64\0"


# ---- a small DER writer, for synthetic manifests and images ----

def tlv(identifier, body):
    length = len(body)
    head = bytes([length]) if length < 0x80 else bytes([0x80 | (length.bit_length() + 7) // 8]) + \
        length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes(identifier) + head + body


def private(name, value):
    """[private 4CC] SEQUENCE { IA5String 4CC, value }"""
    number = int.from_bytes(name, "big")
    digits = []
    while True:
        digits.append(number & 0x7f)
        number >>= 7
        if not number:
            break
    tag = bytes([0xff] + [d | 0x80 for d in reversed(digits[1:])] + [digits[0]])
    return tlv(tag, tlv(b"\x30", tlv(b"\x16", name) + value))


def properties(items):
    return tlv(b"\x31", b"".join(private(name, value) for name, value in items))


def make_ftab(parts):
    count = len(parts)
    header = bytearray(0x30 + 16 * count)
    header[0x20:0x28] = b"rkosftab"
    struct.pack_into("<I", header, 0x28, count)
    data = bytearray()
    for index, (tag, body) in enumerate(parts):
        struct.pack_into("<4sIII", header, 0x30 + 16 * index, tag, len(header) + len(data), len(body), 0)
        data += body
    return bytes(header + data)


def make_manifest(ftab_parts, chip=0x2026, board=0x841, extra=()):
    board_set = properties([(b"CHIP", tlv(b"\x02", chip.to_bytes(2, "big"))),
                            (b"BORD", tlv(b"\x02", board.to_bytes(2, "big"))),
                            (b"CPRO", tlv(b"\x01", b"\xff")), (b"CSEC", tlv(b"\x01", b"\xff"))] + list(extra))
    images = b"".join(private(tag, properties([(b"DGST", tlv(b"\x04", hashlib.sha384(body).digest()))]))
                      for tag, body in ftab_parts)
    manb = private(b"MANB", tlv(b"\x31", private(b"MANP", board_set) + images))
    return tlv(b"\x30", tlv(b"\x16", b"IM4M") + tlv(b"\x02", b"\0") + tlv(b"\x31", manb)
               + tlv(b"\x04", b"signature") + tlv(b"\x30", b""))


def build_manifest(ftab_parts, chip=0x2026, board=0x841):
    entries = {f"Wireless1,{tag.decode()}": {"Info": {"Path": firmware.FTAB_MEMBER},
                                             "Digest": hashlib.sha384(body).digest()}
               for tag, body in ftab_parts}
    return {"BuildIdentities": [{"Info": {"DeviceClass": "J716cAP"}, "Manifest": entries,
                                 "Wireless1,ChipID": chip, "Wireless1,BoardID": board},
                                {"Info": {"DeviceClass": "j999ap"}, "Manifest": {}}]}


PARTS = [(b"rkos", b"A" * 64), (b"cfg0", b"B" * 32)]


class Der(unittest.TestCase):
    def test_short_long_and_high_tag_forms(self):
        self.assertEqual(firmware.der(b"\x04\x02ab", 0, 4), (0x04, 4, 2, 4))
        blob = tlv(b"\x04", b"x" * 300)
        self.assertEqual(firmware.der(blob, 0, len(blob)), (0x04, 4, 4, 304))
        wrapped = private(b"MANB", tlv(b"\x31", b""))
        first, number, start, end = firmware.der(wrapped, 0, len(wrapped))
        self.assertEqual((first & 0xe0, number.to_bytes(4, "big"), end), (0xe0, b"MANB", len(wrapped)))

    def test_truncation_is_refused(self):
        for blob in (b"\x04", b"\x04\x05ab", b"\x04\x85\0\0\0\0\1x", b"\xff\x80"):
            with self.assertRaises(firmware.Refused):
                firmware.der(blob, 0, len(blob))


class WirelessFile(unittest.TestCase):
    def test_ticket_is_appended_and_recorded_in_the_header(self):
        ftab = make_ftab(PARTS)
        ticket = make_manifest(PARTS)
        output, report = firmware.build_n1(ftab, ticket, build_manifest(PARTS))
        self.assertEqual(output[:0x10], ftab[:0x10])
        self.assertEqual(struct.unpack_from("<II", output, 0x10), (len(ftab), len(ticket)))
        self.assertEqual(output[0x18:len(ftab)], ftab[0x18:])
        self.assertEqual(output[len(ftab):], ticket)
        self.assertEqual((report["entries"], report["signed_images"]), (2, 2))

    def test_refusals(self):
        ftab, ticket, manifest = make_ftab(PARTS), make_manifest(PARTS), build_manifest(PARTS)
        cases = {
            "another board": (ftab, make_manifest(PARTS, board=0x842), manifest),
            "another chip": (ftab, make_manifest(PARTS, chip=0x2027), manifest),
            "per-unit ticket": (ftab, make_manifest(PARTS, extra=[(b"ECID", tlv(b"\x02", b"\x01"))]), manifest),
            "nonce-bound ticket": (ftab, make_manifest(PARTS, extra=[(b"BNCH", tlv(b"\x04", b"n"))]), manifest),
            "changed firmware byte": (make_ftab([(b"rkos", b"A" * 63 + b"Z"), PARTS[1]]), ticket, manifest),
            "image the build does not list": (ftab, ticket, build_manifest(PARTS[:1])),
            "ticket already present": (ftab[:0x10] + struct.pack("<II", 1, 1) + ftab[0x18:], ticket, manifest),
            "trailing bytes": (ftab + b"\0\0\0\0", ticket, manifest),
            "not an ftab": (b"\0" * 0x20 + b"notanftb" + ftab[0x28:], ticket, manifest),
            "no identity for this board": (ftab, ticket, {"BuildIdentities": []}),
        }
        for name, arguments in cases.items():
            with self.subTest(name), self.assertRaises(firmware.Refused):
                firmware.build_n1(*arguments)

    def test_entries_must_not_overlap_or_repeat(self):
        ftab = bytearray(make_ftab(PARTS))
        struct.pack_into("<I", ftab, 0x30 + 16 + 4, struct.unpack_from("<I", ftab, 0x34)[0] + 8)
        with self.assertRaisesRegex(firmware.Refused, "overlapping"):
            firmware.ftab_entries(bytes(ftab))
        with self.assertRaisesRegex(firmware.Refused, "repeated"):
            firmware.ftab_entries(make_ftab([PARTS[0], PARTS[0]]))


def entries(interfaces=1):
    config = {"Type": "Config", "Config": {"Interface Config": [
        {"bInterfaceNumber": 9, "Report": b"\x05\x0d"} for _ in range(interfaces)]
        + [{"HIDRecorder Descriptor": b"\x01", "bInterfaceNumber": 3}]}}
    return [config, {"Type": "Binary", "Payload": b"\xaa" * 5, "Flag": True, "Count": 70000, "Name": "x"}]


class TrackpadFile(unittest.TestCase):
    def test_header_and_single_patch_point(self):
        data = firmware.hidf(entries())
        magic, version, header, length, patch_at = struct.unpack_from("<4sIIII", data, 0)
        self.assertEqual((magic, version, header, length), (b"HIDF", 1, 32, len(data) - 32))
        self.assertEqual(data[20:32], bytes(12))
        body = data[32:]
        self.assertEqual(body[0], 0x82)                      # an array of two entries
        self.assertEqual(body[patch_at], 0)                  # the interface number, left for the driver
        self.assertIn(b"bInterfaceNumber\0\x03", body)       # the recorder's own number is kept
        self.assertNotIn(b"bInterfaceNumber\0\x09", body)
        at = body.index(b"\x59\x00\x05" + b"\xaa" * 5)
        self.assertEqual((at + 3) % 4, 0)                    # data starts on a four-byte boundary
        # Whatever precedes a data item, its bytes start aligned, and padding is really used.
        for lead in ("", "a", "ab", "abc"):
            shifted = firmware.hidf([entries()[0], {"k" + lead: b"\xbb" * 7}])[32:]
            at = shifted.index(b"\x59\x00\x07" + b"\xbb" * 7)
            self.assertEqual((at + 3) % 4, 0, lead)
        pads = {firmware.hidf([entries()[0], {"k" + lead: b"\xbb" * 7}])[32:].count(b"\xd3") for lead in ("", "a", "ab", "abc")}
        self.assertGreater(len(pads), 1)
        self.assertIn(b"\x1a" + struct.pack(">I", 70000), body)
        self.assertIn(b"\xf5", body)

    def test_refusals(self):
        for bad in (entries(0), entries(2), [{"Type": "Config", "Config": {"Interface Config": [{"x": 1.5}]}}],
                    [{"Type": "Config", "Config": {"Interface Config": [{"n": -1}]}}]):
            with self.assertRaises(firmware.Refused):
                firmware.hidf(bad)

    def test_image_container_and_shared_objects(self):
        xml = (b'<dict><key>C1FD0001</key><array><dict ID="1"><key>Type</key><string>Config</string>'
               b'<key>Config</key><dict><key>Interface Config</key><array><dict><key>a</key><integer>1</integer>'
               b'</dict></array></dict></dict></array><key>Other</key><dict IDREF="1"/></dict>\0')
        image = tlv(b"\x30", tlv(b"\x16", b"IM4P") + tlv(b"\x16", b"mtfw") + tlv(b"\x16", b"v") + tlv(b"\x04", xml))
        data, report = firmware.build_trackpad(image)
        self.assertEqual((data[:4], report["entries"], report["patch_offset"] > 0), (b"HIDF", 1, True))
        other = tlv(b"\x30", tlv(b"\x16", b"IM4P") + tlv(b"\x16", b"sepi") + tlv(b"\x16", b"v") + tlv(b"\x04", xml))
        with self.assertRaises(firmware.Refused):
            firmware.build_trackpad(other)
        with self.assertRaisesRegex(firmware.Refused, "DTD"):
            firmware.load_object_graph(b'<!DOCTYPE plist><dict/>')

    def test_private_outputs_keep_their_shape(self):
        out = ROOT / "build/usb1-omarchy-firmware-v1"
        if not out.is_dir():
            self.skipTest("private firmware output not on this machine")
        trackpad = (out / firmware.OUTPUTS["trackpad"]).read_bytes()
        magic, version, header, length, patch_at = struct.unpack_from("<4sIIII", trackpad, 0)
        self.assertEqual((magic, version, header, length), (b"HIDF", 1, 32, len(trackpad) - 32))
        self.assertTrue(0 < patch_at < length)
        n1 = (out / firmware.OUTPUTS["n1"]).read_bytes()
        offset, size = struct.unpack_from("<II", n1, 0x10)
        self.assertEqual(offset + size, len(n1))
        board, images = firmware.manifest_images(n1[offset:])
        self.assertFalse({b"ECID", b"BNCH"} & set(board))
        found, _ = firmware.ftab_entries(n1[:offset])
        for tag, image in images.items():
            start, length = found[tag]
            self.assertEqual(hashlib.sha384(n1[start:start + length]).digest(), image[b"DGST"][1])


def read_newc(data):
    """A strict reader for what the kit builder writes."""
    found, at = [], 0
    while True:
        assert data[at:at + 6] == b"070701", at
        fields = [int(data[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        inode, mode, uid, gid, links, mtime, size = fields[:7]
        name_len = fields[11]
        name = data[at + 110:at + 110 + name_len - 1].decode()
        assert data[at + 110 + name_len - 1] == 0
        start = (at + 110 + name_len + 3) & ~3
        body = data[start:start + size]
        at = (start + size + 3) & ~3
        if name == "TRAILER!!!":
            return found, at
        found.append((name, mode, uid, gid, links, mtime, body, inode))


class Archive(unittest.TestCase):
    def setUp(self):
        # The private rebuilt module is not on every machine; the archive logic is tested with a stand-in.
        for name, value in (("wifi_module", FAKE_MODULE), ("bench_files", FAKE_BENCH)):
            patcher = patch.object(build_kit, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_round_trip_and_fixed_metadata(self):
        wanted = [("d", stat.S_IFDIR | 0o755, b""), ("d/file", stat.S_IFREG | 0o640, b"hello"),
                  ("d/link", stat.S_IFLNK | 0o777, b"/dev/null")]
        data = build_kit.newc(wanted)
        found, end = read_newc(data)
        self.assertEqual(end, len(data))
        self.assertEqual(len(data) % 4, 0)
        self.assertEqual([(n, m, b) for n, m, _, _, _, _, b, _ in found], wanted)
        self.assertEqual({(uid, gid, links, mtime) for _, _, uid, gid, links, mtime, _, _ in found},
                         {(0, 0, 1, build_kit.MTIME)})
        self.assertEqual(len({inode for *_, inode in found}), 3)
        self.assertEqual(data, build_kit.newc(wanted))

    def firmware_dir(self, base):
        for source in build_kit.FIRMWARE_FILES.values():
            path = Path(base) / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"firmware:" + source.encode())
        return Path(base)

    def test_add_on_lists_every_overlay_file_once_and_parents_first(self):
        with tempfile.TemporaryDirectory() as base:
            entries = build_kit.addon_entries(self.firmware_dir(base))
        names = [name for name, _, _ in entries]
        self.assertEqual(len(names), len(set(names)))
        for name in list(build_kit.PUBLIC_FILES) + list(build_kit.FIRMWARE_FILES) + list(build_kit.LINKS):
            self.assertIn(name, names)
        modes = {name: mode for name, mode, _ in entries}
        self.assertEqual(stat.S_IMODE(modes["etc/sudoers.d/90-ilinux-ram-session"]), 0o440)
        for name in ("usr/local/bin/ilinux-cpu", "usr/local/bin/ilinux-hw-report", "usr/local/bin/ilinux-battery",
                     "usr/local/lib/ilinux/session-setup"):
            self.assertEqual(stat.S_IMODE(modes[name]), 0o755)
        for directory in build_kit.NEW_DIRECTORIES:
            self.assertTrue(stat.S_ISDIR(modes[directory]))
            inside = [n for n in names if n.startswith(directory + "/")]
            self.assertTrue(inside and all(names.index(directory) < names.index(n) for n in inside))
        self.assertTrue(all(stat.S_ISLNK(modes[name]) for name in build_kit.LINKS))
        self.assertTrue(set(build_kit.REPLACED) <= set(build_kit.PUBLIC_FILES) | {build_kit.WIFI_MODULE})
        self.assertEqual(stat.S_IMODE(modes[build_kit.WIFI_MODULE]), 0o644)
        data = {name: body for name, _, body in entries}
        self.assertEqual(data[build_kit.WIFI_MODULE], FAKE_MODULE)
        self.assertEqual(data["usr/share/ilinux/wifi-module.sha256"],
                         (hashlib.sha256(FAKE_MODULE).hexdigest() + "  /" + build_kit.WIFI_MODULE + "\n").encode())

    def test_overlay_and_table_must_agree(self):
        with tempfile.TemporaryDirectory() as base:
            firmware_dir = self.firmware_dir(base)
            with patch.dict(build_kit.PUBLIC_FILES, {"usr/local/bin/not-there": 0o755}), \
                    self.assertRaisesRegex(ValueError, "list different files"):
                build_kit.addon_entries(firmware_dir)
            trimmed = dict(build_kit.PUBLIC_FILES)
            trimmed.pop("etc/environment")
            with patch.object(build_kit, "PUBLIC_FILES", trimmed), \
                    self.assertRaisesRegex(ValueError, "list different files"):
                build_kit.addon_entries(firmware_dir)
            (firmware_dir / build_kit.FIRMWARE_FILES["usr/lib/firmware/apple/tpmtfw-j716c.bin"]).unlink()
            with self.assertRaisesRegex(ValueError, "firmware file missing"):
                build_kit.addon_entries(firmware_dir)

    def test_placement_rules(self):
        with tempfile.TemporaryDirectory() as base:
            firmware_dir = self.firmware_dir(base)
            with patch.object(build_kit, "NEW_DIRECTORIES", build_kit.NEW_DIRECTORIES[1:] + build_kit.NEW_DIRECTORIES[:1]), \
                    self.assertRaisesRegex(ValueError, "directory listed after its content|known parent"):
                build_kit.addon_entries(firmware_dir)
            with patch.dict(build_kit.LINKS, {"somewhere/else/unit.service": "/dev/null"}), \
                    self.assertRaisesRegex(ValueError, "known parent"):
                build_kit.addon_entries(firmware_dir)
            with patch.dict(build_kit.LINKS, {"../escape": "/dev/null"}), self.assertRaises(ValueError):
                build_kit.addon_entries(firmware_dir)

    def listing(self, extra=()):
        lines = ["drwxr-xr-x  0 0 0 0 Oct 16 23:02 %s/" % name for name in build_kit.BASE_DIRECTORIES]
        lines += ["-rw-r--r--  0 0 0 12 Oct 16 23:02 %s" % name for name in build_kit.REPLACED]
        lines += ["lrwxrwxrwx  0 0 0 0 Oct 16 23:02 usr/bin/qs -> /usr/bin/quickshell"]
        return "\n".join(lines + list(extra)) + "\n"

    def test_listing_reader(self):
        listing = build_kit.base_listing(self.listing())
        self.assertEqual(listing["etc"], "d")
        self.assertEqual(listing["etc/environment"], "-")
        self.assertEqual(listing["usr/bin/qs"], "l")

    def test_add_on_is_checked_against_the_base_root(self):
        with tempfile.TemporaryDirectory() as base:
            entries = build_kit.addon_entries(self.firmware_dir(base))
        build_kit.check_against_base(entries, build_kit.base_listing(self.listing()))
        clashes = {
            "a new file already exists": "-rwxr-xr-x  0 0 0 5 Oct 16 23:02 usr/local/bin/ilinux-cpu",
            "a new link already exists": "lrwxrwxrwx  0 0 0 0 Oct 16 23:02 etc/systemd/system/ufw.service -> /dev/null",
            "a new directory already exists": "drwxr-xr-x  0 0 0 0 Oct 16 23:02 etc/systemd/sleep.conf.d/",
        }
        for name, line in clashes.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "already has"):
                build_kit.check_against_base(entries, build_kit.base_listing(self.listing([line])))
        text = self.listing().replace("-rw-r--r--  0 0 0 12 Oct 16 23:02 etc/environment\n", "")
        with self.assertRaisesRegex(ValueError, "no plain file"):
            build_kit.check_against_base(entries, build_kit.base_listing(text))
        text = self.listing().replace("drwxr-xr-x  0 0 0 0 Oct 16 23:02 etc/modprobe.d/\n", "")
        with self.assertRaisesRegex(ValueError, "lacks directory"):
            build_kit.check_against_base(entries, build_kit.base_listing(text))


class WifiModule(unittest.TestCase):
    def test_pin_and_version_magic_are_enforced(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "module.ko"
            path.write_bytes(FAKE_MODULE)
            pins = {"WIFI_MODULE_BYTES": len(FAKE_MODULE), "WIFI_MODULE_SHA256": hashlib.sha256(FAKE_MODULE).hexdigest()}
            with patch.multiple(build_kit, **pins):
                self.assertEqual(build_kit.wifi_module(path), FAKE_MODULE)
                other = FAKE_MODULE.replace(b"bringup-unified", b"bringup-unifiex")
                path.write_bytes(other)
                with self.assertRaisesRegex(ValueError, "differs from its pin"):
                    build_kit.wifi_module(path)
            pins = {"WIFI_MODULE_BYTES": len(other), "WIFI_MODULE_SHA256": hashlib.sha256(other).hexdigest()}
            with patch.multiple(build_kit, **pins), self.assertRaisesRegex(ValueError, "not built for"):
                build_kit.wifi_module(path)

    def test_the_pinned_module_is_the_rebuild(self):
        if not build_kit.WIFI_MODULE_SOURCE.is_file():
            self.skipTest("private module not on this machine")
        receipt = json.loads((build_kit.WIFI_MODULE_SOURCE.parent / "comparison.json").read_text())
        self.assertEqual(receipt["module"], {"bytes": build_kit.WIFI_MODULE_BYTES, "sha256": build_kit.WIFI_MODULE_SHA256})
        self.assertTrue(receipt["image_identical_to_pinned"])
        self.assertEqual(receipt["replaced"], build_kit.WIFI_MODULE.split(build_kit.RELEASE + "/", 1)[1])
        build_kit.wifi_module()


class Baseline(unittest.TestCase):
    def test_programs_are_pinned_and_text_files_come_from_the_repository(self):
        pinned = {name for name, (_, _, pin) in build_kit.BENCH_FILES.items() if pin is not None}
        self.assertEqual(pinned, {build_kit.BENCH_DIR + "/cpubench", build_kit.BENCH_DIR + "/membench"})
        for name, (source, mode, pin) in build_kit.BENCH_FILES.items():
            self.assertEqual(mode, 0o755 if pin else 0o644)
            if pin is None:
                self.assertTrue(source.is_relative_to(ROOT / "benchmarks"), name)
        with tempfile.TemporaryDirectory() as base:
            program = Path(base) / "cpubench"
            program.write_bytes(b"\x7fELF program")
            files = {build_kit.BENCH_DIR + "/cpubench": (program, 0o755, hashlib.sha256(b"\x7fELF program").hexdigest())}
            with patch.object(build_kit, "BENCH_FILES", files):
                self.assertEqual(build_kit.bench_files()[0][2], b"\x7fELF program")
                program.write_bytes(b"\x7fELF changed")
                with self.assertRaisesRegex(ValueError, "differs from its pin"):
                    build_kit.bench_files()

    def test_both_systems_read_the_same_test_list(self):
        listed = [line.split()[0] for line in (ROOT / "benchmarks/native-parity-set.txt").read_text().splitlines()
                  if line.strip() and not line.startswith("#")]
        self.assertEqual(set(listed), {"cpubench", "membench", "glbench"})
        runner = (ROOT / "benchmarks/macos/run_native_parity.sh").read_text()
        tool = (HERE / "overlay-root/usr/local/bin/ilinux-baseline").read_text()
        for text in (runner, tool):
            self.assertIn("native-parity-set.txt", text)
        for label in native_parity.POWER_PHASES:
            self.assertIn(label, runner)
            self.assertIn(label, tool)
        self.assertIn('fma -t 18 -s 60 -r 1', runner)
        self.assertIn('"fma", "-t", "18", "-s", "60", "-r", "1"', tool)
        self.assertIn("-O3 -mcpu=apple-m4 -pthread", runner)
        self.assertIn("-O3 -mcpu=apple-m4 -pthread", (ROOT / "virtualization/jobs/102-native-bench-build/run.sh").read_text())

    def test_metrics_and_parity(self):
        with tempfile.TemporaryDirectory() as base:
            mac, linux = Path(base) / "mac", Path(base) / "linux"
            for run, fma, triad, lat, idle in ((mac, 120.0, 140.0, 110.0, 8000), (linux, 60.0, 70.0, 220.0, 16000)):
                run.mkdir()
                (run / "cpu.jsonl").write_text(json.dumps({"bench": "cpu", "kernel": "fma", "threads": 1,
                                                           "unit": "GFLOP/s", "aggregate_median": fma}) + "\nnot json\n")
                (run / "mem.jsonl").write_text("\n".join(json.dumps(r) for r in (
                    {"bench": "mem", "test": "stream_triad", "threads": 18, "unit": "GB/s", "median": triad},
                    {"bench": "mem", "test": "latency_random_chase", "dit": 0, "size_KiB": 16, "unit": "ns", "best": 1.0},
                    {"bench": "mem", "test": "latency_random_chase", "dit": 0, "size_KiB": 2097152, "unit": "ns", "best": lat})))
                # 60 samples; only the last 25 s count, so the stale first half does not.
                (run / "power.jsonl").write_text("\n".join(json.dumps({"label": "idle-60s", "t": 1000 + s,
                                                                       "system_mw": (idle if s >= 35 else 99999)})
                                                           for s in range(60)))
            m, l = native_parity.metrics(mac), native_parity.metrics(linux)
            self.assertEqual(m["cpu fma 1t"], (120.0, "GFLOP/s"))
            self.assertEqual(l["mem latency 2048MiB"], (220.0, "ns"))
            self.assertEqual(l["power idle W"], (16.0, "W"))
            self.assertEqual(native_parity.parity("cpu fma 1t", 120.0, 60.0), 50.0)
            self.assertEqual(native_parity.parity("mem latency 2048MiB", 110.0, 220.0), 50.0)
            self.assertIsNone(native_parity.parity("power idle W", 8.0, 16.0))
            table = native_parity.table(m, l)
            self.assertIn("cpu fma 1t", table)
            self.assertRegex(table, r"cpu fma 1t .* 50%")


class WifiReport(unittest.TestCase):
    def test_redaction(self):
        redact = wifi_report.Redactor()
        redact.learn("Home Net 5G")
        text = ("Activation: starting connection 'Home Net 5G' to aa:bb:cc:dd:ee:ff from 192.168.1.20 "
                "fe80::1c2d:3e4f:5a6b:7c8d ssid=" + "Home Net 5G".encode().hex() + " at 12:34:56")
        clean = redact(text)
        for secret in ("Home Net 5G", "aa:bb:cc:dd:ee:ff", "192.168.1.20", "fe80::1c2d", "486f6d65"):
            self.assertNotIn(secret, clean)
        self.assertIn("<network-1>", clean)
        self.assertIn("12:34:56", clean)
        self.assertEqual(redact.label("Home Net 5G"), "<network-1>")
        self.assertEqual(redact.label("Other"), "<network-2>")

    def test_scan_dump_parsing(self):
        dump = ("BSS 11:22:33:44:55:66(on wlan0)\n\tfreq: 5180.0\n\tsignal: -48.00 dBm\n\tSSID: Home Net 5G\n"
                "\tRSN:\t * Version: 1\n\t\t * Group cipher: CCMP\n\t\t * Pairwise ciphers: CCMP\n"
                "\t\t * Authentication suites: PSK SAE\n\t\t * Capabilities: 1-PTKSA-RC MFP-capable (0x0080)\n"
                "\tWPS:\t * Version: 1.0\n\t\t * Authentication: not part of RSN\n"
                "BSS 11:22:33:44:55:77(on wlan0)\n\tfreq: 2437\n\tSSID: Old\n\tWPA:\t * Version: 1\n")
        with patch.object(wifi_report, "run", return_value=dump):
            entries = wifi_report.scan_dump("wlan0")
        self.assertEqual([(e["ssid"], e["freq"], e["wpa1"]) for e in entries],
                         [("Home Net 5G", 5180, False), ("Old", 2437, True)])
        self.assertEqual(entries[0]["rsn"], ["Group cipher: CCMP", "Pairwise ciphers: CCMP",
                                             "Authentication suites: PSK SAE", "Capabilities: 1-PTKSA-RC MFP-capable (0x0080)"])
        self.assertEqual([wifi_report.band(f) for f in (2437, 5180, 5955, 0)], ["2.4 GHz", "5 GHz", "6 GHz", "?"])


class CommandLine(unittest.TestCase):
    def test_default_and_listed_extras(self):
        words = build_kit.command_line().split()
        self.assertEqual(words[:7], "console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0".split())
        self.assertEqual(words[7:], ["arm64.nomte"])
        self.assertEqual(build_kit.command_line(["j716c.wfi=probe"]).split()[-1], "j716c.wfi=probe")
        self.assertLess(len(build_kit.command_line(build_kit.EXTRA_BOOTARGS)), 1024)

    def test_refusals(self):
        for extra in (["root=/dev/nvme0n1p2"], ["j716c.wfi=probe", "j716c.wfi=probe"], ["init=/bin/sh"], [""]):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                build_kit.command_line(extra)
        self.assertNotIn("root=", build_kit.command_line(build_kit.EXTRA_BOOTARGS))

    def test_nothing_reaches_storage_or_wakes_the_idle_path_by_default(self):
        line = build_kit.command_line()
        for word in ("root=", "resume=", "j716c.wfi", "nvme", "init=/"):
            self.assertNotIn(word, line.replace("rdinit=/init", ""))


class Overlay(unittest.TestCase):
    def read(self, name):
        return (HERE / "overlay-root" / name).read_text()

    def test_no_proxy_and_no_identifiers(self):
        for line in self.read("etc/environment").splitlines():
            self.assertTrue(not line or line.startswith("#"))
        for name in build_kit.PUBLIC_FILES:
            text = self.read(name)
            self.assertNotRegex(text, r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
            self.assertNotRegex(text, r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}")

    def test_units_and_switches(self):
        provision = self.read("etc/systemd/system/omarchy-provision-hardware.service")
        self.assertIn("ConditionKernelCommandLine=ilinux.omarchy_provision=1\n", provision)
        self.assertIn("ExecStart=/usr/bin/omarchy-provision-hardware\n", provision)
        sleep = self.read("etc/systemd/sleep.conf.d/omarchy-sleep-disabled.conf")
        for key in ("AllowSuspend", "AllowHibernation", "AllowSuspendThenHibernate", "AllowHybridSleep"):
            self.assertIn(key + "=no\n", sleep)
        logind = self.read("etc/systemd/logind.conf.d/90-ilinux-no-suspend.conf")
        for key in ("HandleLidSwitch", "HandleLidSwitchExternalPower", "HandleLidSwitchDocked", "HandleSuspendKey"):
            self.assertIn(key + "=ignore\n", logind)
        self.assertIn("\nblacklist macsmc_power\n", "\n" + self.read("etc/modprobe.d/ilinux-j716c.conf"))
        battery = self.read("etc/systemd/system/ilinux-battery.service")
        self.assertIn("ConditionKernelCommandLine=!ilinux.battery=off\n", battery)
        for unit in ("ilinux-cpu-ceiling.service", "ilinux-session.service"):
            self.assertIn("Before=display-manager.service\n", self.read("etc/systemd/system/" + unit))
        self.assertEqual(self.read("usr/share/ilinux/session-account").count("\n"), 1)
        self.assertTrue(self.read("usr/share/ilinux/session-account").startswith("omarchy:"))
        self.assertEqual(build_kit.LINKS["etc/systemd/system/ufw.service"], "/dev/null")
        self.assertEqual(self.read("etc/sudoers.d/90-ilinux-ram-session").splitlines()[-1],
                         "omarchy ALL=(ALL:ALL) NOPASSWD: ALL")


class DeviceTree(unittest.TestCase):
    def setUp(self):
        if not desktop_dt.REFERENCE.is_file():
            self.skipTest("private reference tree not on this machine")
        self.source = desktop_dt.REFERENCE.read_bytes()
        if hashlib.sha256(self.source).hexdigest() != desktop_dt.REFERENCE_SHA256:
            self.skipTest("reference tree differs from its pin")

    def nodes(self, data):
        root, _, _ = desktop_dt.fdt.parse(data)
        return dict(desktop_dt.fdt.walk(root))

    def test_variants_differ_only_in_what_they_ask_of_the_loader(self):
        accelerated, report = desktop_dt.transform(self.source)
        framebuffer, other = desktop_dt.transform(self.source, "framebuffer")
        a, f = self.nodes(accelerated), self.nodes(framebuffer)
        self.assertEqual({k: v for k, v in a["/chosen"].props.items() if k.startswith("j716c,")},
                         {"j716c,gpu-handoff": struct.pack(">I", 1), "j716c,dcp-handoff": struct.pack(">I", 1)})
        self.assertEqual({k: v for k, v in f["/chosen"].props.items() if k.startswith("j716c,")},
                         {"j716c,dcp-handoff": struct.pack(">I", 2)})
        self.assertEqual({p: n.props for p, n in a.items() if p != "/chosen"},
                         {p: n.props for p, n in f.items() if p != "/chosen"})
        self.assertEqual((report["graphics"], other["graphics"], report["cpu_nodes"]), ("accelerated", "framebuffer", 18))
        self.assertEqual(desktop_dt.transform(self.source), (accelerated, report))
        with self.assertRaises(ValueError):
            desktop_dt.transform(self.source, "other")

    def test_storage_clock_and_right_port_are_off_and_input_is_untouched(self):
        before, after = self.nodes(self.source), self.nodes(desktop_dt.transform(self.source)[0])
        for group in (desktop_dt.STORAGE, desktop_dt.CLOCK, desktop_dt.ATC2):
            for path in group:
                self.assertEqual(after[path].props["status"], b"disabled\0")
        for path in desktop_dt.LOADER_ENABLED:
            self.assertEqual(after[path].props["status"], b"disabled\0")   # Stage 2 turns these on itself
        for path in desktop_dt.KEPT:
            self.assertEqual(before[path].props, after[path].props)
        self.assertFalse(any("apple,thunderbolt-drom" in node.props for node in after.values()))
        self.assertEqual(list(before), list(after))

    def test_a_tree_that_already_asks_is_refused(self):
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        dict(desktop_dt.fdt.walk(root))["/chosen"].props["j716c,dcp-handoff"] = struct.pack(">I", 1)
        with self.assertRaisesRegex(ValueError, "already carries"):
            desktop_dt.transform(desktop_dt.fdt.encode(root, reservations, boot))

    def test_a_loader_owned_node_that_is_already_on_is_refused(self):
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        dict(desktop_dt.fdt.walk(root))[desktop_dt.LOADER_ENABLED[0]].props["status"] = b"okay\0"
        with self.assertRaisesRegex(ValueError, "expects this node disabled"):
            desktop_dt.transform(desktop_dt.fdt.encode(root, reservations, boot))

    def test_built_kits_carry_these_trees(self):
        for graphics, directory, extra in (("accelerated", "usb1-omarchy-kit-v7", []),
                                           ("accelerated", "usb1-omarchy-kit-v7-wfi", ["j716c.wfi=probe"]),
                                           ("framebuffer", "usb1-omarchy-kit-v7-framebuffer", [])):
            manifest = ROOT / "build" / directory / "manifest.json"
            if not manifest.is_file():
                self.skipTest("private kits not on this machine")
            record = json.loads(manifest.read_text())
            tree, report = desktop_dt.transform(self.source, graphics)
            self.assertEqual(record["device_tree"]["sha256"], hashlib.sha256(tree).hexdigest())
            self.assertEqual(record["graphics"], graphics)
            kit = (manifest.parent / "omarchy-kit.bin").read_bytes()
            self.assertEqual(kit[build_kit.STAGE2_BYTES:build_kit.STAGE2_BYTES + len(tree)], tree)
            self.assertEqual(record["bootargs"], build_kit.command_line(extra))


class DeviceTreeV8(unittest.TestCase):
    """Kit v8's projection of the Aurora testing-20261202.3 J716c tree."""

    def setUp(self):
        if not desktop_dt.V8_REFERENCE.is_file():
            self.skipTest("private v8 reference tree not on this machine")
        self.source = desktop_dt.V8_REFERENCE.read_bytes()
        if hashlib.sha256(self.source).hexdigest() != desktop_dt.V8_REFERENCE_SHA256:
            self.skipTest("v8 reference tree differs from its pin")

    def nodes(self, data):
        root, _, _ = desktop_dt.fdt.parse(data)
        return dict(desktop_dt.fdt.walk(root))

    def test_only_the_ssd_the_clock_and_foreign_droms_change(self):
        tree, report = desktop_dt.transform_v8(self.source)
        before, after = self.nodes(self.source), self.nodes(tree)
        self.assertEqual(report["changed_nodes"], 6)
        self.assertEqual(report["drom_properties_removed"], 4)
        self.assertEqual(report["cpu_nodes"], 18)
        for path in desktop_dt.V8_DISABLED:
            self.assertEqual(after[path].props["status"], desktop_dt.DISABLED)
        self.assertFalse(any("apple,thunderbolt-drom" in n.props for n in after.values()))
        # What the community enables stays enabled: the power-management processor, sound, USB.
        for path in ("/soc@200000000/pmp@284e00000", "/sound", "/soc@200000000/usb@2aa280000"):
            self.assertTrue(desktop_dt.enabled(after, path), path)
        # The loader still decides the GPU and the display, and nothing asks it to.
        for path in desktop_dt.V8_LOADER_ENABLED:
            self.assertEqual(after[path].props["status"], desktop_dt.DISABLED)
        self.assertFalse(any(k.startswith("j716c,") for k in after["/chosen"].props))
        self.assertEqual(before["/cpus"].props, after["/cpus"].props)

    def test_an_already_disabled_ssd_or_a_new_drom_count_is_refused(self):
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        nodes = dict(desktop_dt.fdt.walk(root))
        nodes["/soc@200000000/nvme@45dcc0000"].props["status"] = desktop_dt.DISABLED
        with self.assertRaisesRegex(ValueError, "already disabled"):
            desktop_dt.transform_v8(desktop_dt.fdt.encode(root, reservations, boot))
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        nodes = dict(desktop_dt.fdt.walk(root))
        nodes["/soc@200000000/acio@2a1ac0000/nhi@f00000"].props.pop("apple,thunderbolt-drom")
        with self.assertRaisesRegex(ValueError, "populated DROMs"):
            desktop_dt.transform_v8(desktop_dt.fdt.encode(root, reservations, boot))

    def test_built_v8_kits_carry_this_tree_and_their_stage2(self):
        tree, _ = desktop_dt.transform_v8(self.source)
        for graphics, directory in (("accelerated", "usb1-omarchy-kit-v8"),
                                    ("framebuffer", "usb1-omarchy-kit-v8-framebuffer")):
            manifest = ROOT / "build" / directory / "manifest.json"
            if not manifest.is_file():
                self.skipTest("private v8 kits not on this machine")
            record = json.loads(manifest.read_text())
            self.assertEqual((record["stack"], record["graphics"]), ("v8", graphics))
            self.assertEqual(record["device_tree"]["sha256"], hashlib.sha256(tree).hexdigest())
            path, size, digest = build_kit.V8_STAGE2[graphics]
            kit = (manifest.parent / "omarchy-kit.bin").read_bytes()
            self.assertEqual(hashlib.sha256(kit[:size]).hexdigest(), digest)
            self.assertEqual(kit[size:size + len(tree)], tree)
            self.assertEqual(record["bootargs"], build_kit.command_line((), "v8"))
            self.assertEqual(record["kernel_release"], build_kit.V8_RELEASE)


class StackV8(unittest.TestCase):
    def test_addon_has_no_module_swap_or_firewall_mask_and_pins_the_kernels_module(self):
        with tempfile.TemporaryDirectory() as base:
            firmware = Path(base)
            for source in build_kit.FIRMWARE_FILES.values():
                (firmware / source).parent.mkdir(parents=True, exist_ok=True)
                (firmware / source).write_bytes(b"x")
            entries = {name: data for name, _, data in build_kit.addon_entries(firmware, "v8")}
        self.assertNotIn(build_kit.WIFI_MODULE, entries)
        self.assertNotIn("etc/systemd/system/ufw.service", entries)
        self.assertEqual(entries[build_kit.GENERATED[0]],
                         f"{build_kit.V8_WIFI_MODULE_SHA256}  /{build_kit.V8_WIFI_MODULE}\n".encode())
        self.assertIn("install nvme_apple /bin/false", entries["etc/modprobe.d/ilinux-j716c.conf"].decode())
        self.assertIn(build_kit.V8_RELEASE, build_kit.V8_WIFI_MODULE)

    def test_v8_refuses_the_retired_idle_switch(self):
        with self.assertRaisesRegex(ValueError, "not a listed extra boot argument for stack v8"):
            build_kit.command_line(["j716c.wfi=probe"], "v8")
        self.assertIn("j716c.wfi=probe", build_kit.command_line(["j716c.wfi=probe"], "v7"))

    def test_v8_addon_fits_the_v8_base_listing(self):
        listing = ROOT / "build/usb1-omarchy-v8-base-listing.txt"
        firmware = ROOT / "build/usb1-omarchy-firmware-v1"
        if not listing.is_file() or not firmware.is_dir():
            self.skipTest("private v8 base listing or firmware not on this machine")
        entries = build_kit.addon_entries(firmware, "v8")
        build_kit.check_against_base(entries, build_kit.base_listing(listing.read_text()), "v8")


# The J716c's CPU frequency tables (pinned device tree), MHz: two M clusters and one P cluster.
M_MHZ = (300, 1344, 1644, 1992, 2304, 2652, 2964, 3240, 3504, 3696, 3876, 4044, 4176, 4284, 4308, 4380)
P_MHZ = (300, 1308, 1620, 1980, 2292, 2580, 2880, 3180, 3432, 3648, 3828, 3984, 4104, 4188, 4236, 4284,
         4308, 4332, 4428, 4512, 4608)


def fake_policies(base):
    paths = []
    for name, table in (("policy0", M_MHZ), ("policy6", M_MHZ), ("policy12", P_MHZ)):
        policy = Path(base) / name
        policy.mkdir()
        (policy / "scaling_available_frequencies").write_text(" ".join(str(f * 1000) for f in table) + " \n")
        (policy / "cpuinfo_max_freq").write_text(f"{table[-1] * 1000}\n")
        (policy / "scaling_max_freq").write_text(f"{table[-1] * 1000}\n")
        paths.append(policy)
    return paths


class ThermalManager(unittest.TestCase):
    cfg = dict(thermald.DEFAULTS)

    def setUp(self):
        self.base = tempfile.TemporaryDirectory()
        self.paths = fake_policies(self.base.name)
        self.ladder = thermald.steps(self.paths, self.cfg["floor_mhz"] * 1000)

    def tearDown(self):
        self.base.cleanup()

    def step(self, t, cap, requested=thermald.FULL_KHZ, cool=0, hold=0.0, now=100.0):
        return thermald.decide(t, cap, requested, self.ladder, self.cfg, cool, hold, now)

    def test_the_ladder_is_every_step_any_cluster_offers_from_the_floor(self):
        expected = sorted({f * 1000 for f in M_MHZ + P_MHZ if f >= 1344})
        self.assertEqual(self.ladder, expected)
        self.assertEqual(self.ladder[0], 1344000)
        self.assertEqual(self.ladder[-1], 4608000)

    def test_limits_follow_the_macos_measurement(self):
        self.assertEqual((self.cfg["die_high_c"], self.cfg["die_low_c"], self.cfg["die_hard_c"]), (106.0, 102.0, 110.0))
        # The fan assist holds the hotspot below the point where the ceiling may rise again.
        self.assertLess(self.cfg["fan_setpoint_c"], self.cfg["die_low_c"])
        self.assertEqual(json.loads((HERE / "overlay-root/etc/ilinux/thermal.json").read_text()), thermald.DEFAULTS)
        reference = json.loads((ROOT / "benchmarks/results/macos-2026-12-02-thermal/reference.json").read_text())
        peak = reference["fma-18t-300s"]["hotspot_max_c"]
        # Hard limit: macOS's own target, above what macOS reached; the margin starts below it.
        self.assertLess(self.cfg["die_high_c"], peak)
        self.assertLess(peak, self.cfg["die_hard_c"])

    def test_hot_steps_down_and_very_hot_two_steps(self):
        top = self.ladder[-1]
        self.assertEqual(self.step(106.5, top), (self.ladder[-2], 0, 0.0, "down"))
        self.assertEqual(self.step(108.5, top)[0], self.ladder[-3])
        self.assertEqual(self.step(105.9, top), (top, 0, 0.0, None))  # between the limits: hold
        self.assertEqual(self.step(106.5, self.ladder[0])[0], self.ladder[0])  # never under the floor

    def test_hard_limit_drops_to_safe_and_holds(self):
        cap, cool, hold, event = self.step(110.0, self.ladder[-1], now=100.0)
        self.assertEqual((cap, event, hold), (1992000, "hard", 110.0))
        self.assertEqual(self.step(60.0, cap, cool=5, hold=hold, now=105.0)[:2], (cap, 0))  # held
        cap2, _, _, event = self.step(60.0, cap, hold=hold, now=110.0)
        self.assertEqual((cap2, event), (2304000, "up"))  # then two steps a second while cold
        self.assertEqual(self.step(110.0, 1644000)[0], 1644000)  # never raises on the way down

    def test_raising_waits_while_warm_and_stops_at_the_request(self):
        cap, cool = 1992000, 0
        for _ in range(self.cfg["raise_after_s"] - 1):
            cap, cool, _, event = self.step(95.0, cap, cool=cool)
            self.assertIsNone(event)
        cap, cool, _, event = self.step(95.0, cap, cool=cool)
        self.assertEqual((cap, event), (2292000, "up"))
        self.assertEqual(self.step(60.0, 2964000, requested=3000000, cool=9)[0], 2964000)
        self.assertEqual(self.step(60.0, 2580000, requested=3000000, cool=9)[0], 2880000)  # two steps
        self.assertEqual(self.step(60.0, 2880000, requested=3000000, cool=9)[0], 2964000)  # one left
        self.assertEqual(self.step(102.0, 4608000, requested=1992000)[0], 1992000)  # lowered at once

    def test_lost_sensor_means_the_safe_ceiling(self):
        self.assertEqual(self.step(None, 4608000), (1992000, 0, 0.0, "sensor-lost"))
        self.assertEqual(self.step(None, 1644000)[0], 1644000)

    def test_apply_picks_each_clusters_own_step(self):
        thermald.apply(self.paths, 2304000)
        self.assertEqual([(p / "scaling_max_freq").read_text() for p in self.paths], ["2304000", "2304000", "2292000"])
        thermald.apply(self.paths, 1000)
        self.assertEqual([(p / "scaling_max_freq").read_text() for p in self.paths], ["300000", "300000", "300000"])
        thermald.apply(self.paths, thermald.FULL_KHZ)
        self.assertEqual([(p / "scaling_max_freq").read_text() for p in self.paths], ["4380000", "4380000", "4608000"])

    def test_first_request_honours_the_boot_switch(self):
        with patch.object(thermald, "read", return_value="console=tty0 ilinux.cpu=full idle=nop"):
            self.assertEqual(thermald.initial_request(1992000), thermald.FULL_KHZ)
        with patch.object(thermald, "read", return_value="console=tty0 ilinux.cpu=fullish"):
            self.assertEqual(thermald.initial_request(1992000), 1992000)

    def test_unit_restores_the_safe_ceiling_after_any_stop(self):
        unit = (HERE / "overlay-root/etc/systemd/system/ilinux-thermald.service").read_text()
        self.assertIn("ExecStart=/usr/local/lib/ilinux/thermald\n", unit)
        self.assertIn("ExecStopPost=/usr/local/lib/ilinux/thermald --restore-safe\n", unit)
        self.assertIn("After=ilinux-cpu-ceiling.service\n", unit)
        self.assertEqual(build_kit.LINKS["etc/systemd/system/multi-user.target.wants/ilinux-thermald.service"],
                         "/etc/systemd/system/ilinux-thermald.service")
        for name in ("usr/local/lib/ilinux/thermald", "usr/local/bin/ilinux-thermal-qual", "usr/local/bin/ilinux-gpu-report"):
            self.assertEqual(build_kit.PUBLIC_FILES[name], 0o755)
        self.assertIn("etc/ilinux", build_kit.NEW_DIRECTORIES)


class ThermalQualification(unittest.TestCase):
    def test_reference_phases_match_the_macos_runner(self):
        runner = (ROOT / "benchmarks/macos/run_thermal_reference.sh").read_text()
        reference = json.loads((ROOT / "benchmarks/results/macos-2026-12-02-thermal/reference.json").read_text())
        plan = thermal_qual.plan()
        matched = [(label, threads, seconds) for label, step, threads, seconds, _, _ in plan if step is None]
        self.assertEqual(matched, [("fma-1t-180s", 1, 180), ("fma-18t-300s", 18, 300)])
        for label, threads, seconds in matched:
            self.assertIn(f"phase {label} ", runner)
            self.assertIn(f"fma -t {threads} -s {seconds} -r 1", runner)
            self.assertIn(label, reference)
        self.assertIn("cool-120s", [rest for *_, rest, _ in plan])
        source = (HERE / "overlay-root/usr/local/bin/ilinux-thermal-qual").read_text()
        self.assertIn('"fma", "-t", str(threads), "-s", str(seconds), "-r", "1"', source)
        for label in ("idle-120s", "settle-120s", "cool-180s"):
            self.assertIn(f'"{label}"', source)
        self.assertEqual([step for _, step, *_ in plan if step is not None], [3000, 3500, 4000, "full"])

    def test_loads_report_their_rate_every_second(self):
        source = (HERE / "overlay-root/usr/local/bin/ilinux-thermal-qual").read_text()
        self.assertIn('"-r", "1",\n                              "-p", "1"]', source)
        bench = (ROOT / "benchmarks/src/cpubench.c").read_text()
        self.assertIn('else if (!strcmp(argv[i], "-p") && i + 1 < argc) every = atof(argv[++i]);', bench)
        self.assertIn('\\"bench\\":\\"cpu-rate\\"', bench)

    def test_a_stop_signal_ends_the_run_in_order(self):
        import signal
        source = (HERE / "overlay-root/usr/local/bin/ilinux-thermal-qual").read_text()
        for name in ("SIGTERM", "SIGHUP", "SIGINT"):
            self.assertIn(f'"{name}"', source)
        self.assertIn('state = "interrupted"', source)
        self.assertIn('write_summary(out, results, notes, logger.hottest, "running")', source)
        saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
        try:
            with self.assertRaises(thermal_qual.Interrupted) as raised:
                thermal_qual.on_signal(signal.SIGTERM, None)
            self.assertEqual(str(raised.exception), "SIGTERM")
            # Further signals are ignored so the safe ceiling and the summary are still written.
            for s in saved:
                self.assertEqual(signal.getsignal(s), signal.SIG_IGN)
        finally:
            for s, handler in saved.items():
                signal.signal(s, handler)

    def test_emergency_stop_sits_above_the_managers_hard_limit(self):
        source = (HERE / "overlay-root/usr/local/bin/ilinux-thermal-qual").read_text()
        self.assertIn("limit = hard + 2", source)
        baseline = (HERE / "overlay-root/usr/local/bin/ilinux-baseline").read_text()
        self.assertIn(f"STOP_AT_C = {thermald.DEFAULTS['die_hard_c'] + 2}\n", baseline)


class ThermalSummary(unittest.TestCase):
    def write(self, base, samples, results):
        run = Path(base)
        (run / "smc.jsonl").write_text("".join(json.dumps(s) + "\n" for s in samples) + "garbage\n")
        (run / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
        return run

    def test_phases_and_throughput(self):
        samples = [{"label": "idle-120s", "t": 1000 + s, "TCMb": 40.0 + s, "F0Ac": 0, "F1Ac": 0, "PSTR": 9.0}
                   for s in range(3)]
        samples += [{"label": "fma-18t-300s", "t": 1003 + s, "TCMb": 90.0 + s, "F0Ac": 0 if s < 2 else 1300,
                     "F1Ac": 0 if s < 2 else 1400, "PSTR": 75.0} for s in range(4)]
        with tempfile.TemporaryDirectory() as base:
            found = thermal_summary.phases(self.write(base, samples, [
                {"bench": "power", "seconds": 4}, {"bench": "cpu", "aggregate_median": 1700.0}]))
            self.assertEqual(found["idle-120s"], {"seconds": 2, "hotspot_max_c": 42.0, "hotspot_last60_c": 41.0,
                                                  "fans_max_rpm": 0, "fans_start_s": None, "power_last25_w": 9.0})
            self.assertEqual(found["fma-18t-300s"]["fans_start_s"], 2)
            self.assertEqual(found["fma-18t-300s"]["fans_max_rpm"], 1400)
            self.assertEqual(found["fma-18t-300s"]["gflops"], 1700.0)  # unlabelled: loads in order
            labelled = thermal_summary.phases(self.write(base, samples, [
                {"label": "fma-18t-300s", "bench": "cpu", "aggregate_median": 900.0}]))
            self.assertEqual(labelled["fma-18t-300s"]["gflops"], 900.0)
            text = thermal_summary.compare(labelled, {"fma-18t-300s": found["fma-18t-300s"]})
            self.assertRegex(text, r"fma-18t-300s .* 900\.0 GFLOP/s\n +macOS: .* 1700\.0 GFLOP/s")

    def test_rate_profile_counts_only_full_seconds(self):
        samples = [{"label": "fma-18t-full", "t": 1000 + s, "TCMb": 100.0, "F0Ac": 0, "F1Ac": 0, "PSTR": 70.0}
                   for s in range(80)]
        rates = [{"label": "fma-18t-full", "bench": "cpu-rate", "t": s + 1.0, "threads_done": 0,
                  "rate": 1700.0 if s < 10 else 1400.0} for s in range(75)]
        rates.append({"label": "fma-18t-full", "bench": "cpu-rate", "t": 76.0, "threads_done": 6, "rate": 200.0})
        with tempfile.TemporaryDirectory() as base:
            found = thermal_summary.phases(self.write(base, samples, rates + [
                {"label": "fma-18t-full", "bench": "cpu", "aggregate_median": 1450.0}]))["fma-18t-full"]
        self.assertEqual((found["rate_first10_gflops"], found["rate_last60_gflops"], found["rate_min_gflops"],
                          found["rate_seconds"]), (1700.0, 1400.0, 1400.0, 75))
        self.assertIn("(each second: first 10 s 1700.0, last minute 1400.0, lowest 1400.0)",
                      thermal_summary.line("fma-18t-full", found))


class DesktopDefaults(unittest.TestCase):
    IMAGE_LAYOUT = {"position": "top", "layout": {
        "left": [{"id": "omarchy.menu"}, {"id": "omarchy.workspaces"}],
        "centerBegin": [{"id": "omarchy.indicators"}],
        "center": [{"id": "omarchy.clock", "format": "dddd HH:mm"}],
        "centerEnd": [{"id": "omarchy.elsewhen"}, {"id": "omarchy.system-update"}],
        "right": [{"id": "omarchy.tray"}, {"id": "omarchy.network"}, {"id": "omarchy.power"}]}}

    def test_the_bar_middle_is_emptied_as_on_macos(self):
        moved = desktop_defaults.notch_layout({"version": 1, "bar": self.IMAGE_LAYOUT})
        layout = moved["bar"]["layout"]
        ids = {k: [w["id"] for w in v] for k, v in layout.items()}
        self.assertEqual(ids["left"], ["omarchy.menu", "omarchy.workspaces", "omarchy.indicators"])
        self.assertEqual(ids["right"], ["omarchy.elsewhen", "omarchy.system-update", "omarchy.tray",
                                        "omarchy.network", "omarchy.clock", "omarchy.power"])
        self.assertEqual([layout[k] for k in ("centerBegin", "center", "centerEnd")], [[], [], []])
        self.assertEqual(layout["right"][4]["format"], "dddd HH:mm")
        self.assertEqual(moved["version"], 1)

    def test_a_bar_elsewhere_or_already_clear_is_left_alone(self):
        self.assertIsNone(desktop_defaults.notch_layout({"bar": dict(self.IMAGE_LAYOUT, position="bottom")}))
        clear = desktop_defaults.notch_layout({"bar": self.IMAGE_LAYOUT})
        self.assertIsNone(desktop_defaults.notch_layout(clear))

    def test_only_the_images_default_files_change_once(self):
        with tempfile.TemporaryDirectory() as base:
            shell, input_file = Path(base) / "shell.json", Path(base) / "input.lua"
            shell.write_text(json.dumps({"bar": self.IMAGE_LAYOUT}, indent=2) + "\n")
            input_file.write_text("-- template\n")
            shell.chmod(0o640)
            self.assertEqual(desktop_defaults.apply(shell, input_file), [])  # not the image's bytes
            with patch.object(desktop_defaults, "SHELL_DEFAULT_SHA256", desktop_defaults.sha256(shell)), \
                 patch.object(desktop_defaults, "INPUT_DEFAULT_SHA256", desktop_defaults.sha256(input_file)):
                self.assertEqual(len(desktop_defaults.apply(shell, input_file)), 2)
                self.assertEqual(desktop_defaults.apply(shell, input_file), [])  # the bytes changed
            self.assertEqual(stat.S_IMODE(shell.stat().st_mode), 0o640)
            self.assertTrue(input_file.read_text().endswith("hl.config({ input = { sensitivity = -0.15 } })\n"))
            self.assertEqual(json.loads(shell.read_text())["bar"]["layout"]["center"], [])

    def test_the_keyboard_light_gets_keys_this_keyboard_has(self):
        with tempfile.TemporaryDirectory() as base:
            bindings = Path(base) / "bindings.lua"
            bindings.write_text("-- Keep only your personal keybinding overrides here.\n")
            bindings.chmod(0o644)
            missing = Path(base) / "absent"
            self.assertEqual(desktop_defaults.apply(missing, missing, bindings), [])  # not the image's bytes
            with patch.object(desktop_defaults, "BINDINGS_DEFAULT_SHA256", desktop_defaults.sha256(bindings)):
                self.assertEqual(desktop_defaults.apply(missing, missing, bindings), ["keyboard light on Control + F1/F2"])
                self.assertEqual(desktop_defaults.apply(missing, missing, bindings), [])  # once only
            text = bindings.read_text()
            self.assertEqual(text.count('o.bind("CTRL + XF86MonBrightnessUp"'), 1)
            self.assertIn('"omarchy-brightness-keyboard down"', text)
            self.assertEqual(stat.S_IMODE(bindings.stat().st_mode), 0o644)
        # Omarchy binds SHIFT and ALT with these keys for the screen, and nothing to CTRL.
        self.assertNotIn("SHIFT + XF86MonBrightness", desktop_defaults.BINDINGS_ADDITION)

    def test_registered_in_the_kit_and_run_before_the_desktop(self):
        self.assertEqual(build_kit.PUBLIC_FILES["usr/local/lib/ilinux/desktop-defaults"], 0o755)
        self.assertEqual(build_kit.PUBLIC_FILES["etc/systemd/system/ilinux-pacman-keyring.service"], 0o644)
        self.assertEqual(
            build_kit.LINKS["etc/systemd/system/multi-user.target.wants/ilinux-pacman-keyring.service"],
            "/etc/systemd/system/ilinux-pacman-keyring.service")
        unit = (HERE / "overlay-root/etc/systemd/system/ilinux-session.service").read_text()
        self.assertIn("ExecStart=/usr/local/lib/ilinux/desktop-defaults\n", unit)
        self.assertIn("Before=display-manager.service", unit)
        keyring = (HERE / "overlay-root/etc/systemd/system/ilinux-pacman-keyring.service").read_text()
        self.assertIn("ExecStart=/usr/bin/pacman-key --populate archlinuxarm\n", keyring)
        self.assertIn("ConditionPathExists=!/etc/pacman.d/gnupg/trustdb.gpg", keyring)


class IdleReport(unittest.TestCase):
    def test_report_matches_the_kernels_messages(self):
        """The hardware report recognises the pinned kernel's WFI messages, word for word."""
        import tarfile
        source = ROOT / "build/j716c-community-kernel/inputs/linux-a59e709c7377.tar.gz"
        if not source.is_file():
            self.skipTest("private kernel source not on this machine")
        report = (HERE / "overlay-root/usr/local/bin/ilinux-hw-report").read_text()
        with tarfile.open(source) as archive:
            member = archive.getmember("linux-a59e709c737777495c84541c6afb6c862bb79227/arch/arm64/kernel/idle.c")
            idle = archive.extractfile(member).read().decode()
        for message in ("idling in WFI, ignoring idle=nop", "J716c shallow-WFI probe refused",
                        "preserving registers across WFI"):
            self.assertIn(f'"Apple: {message}', idle)
            self.assertIn(message, report)
        self.assertIn('early_param("j716c.wfi", setup_j716c_wfi_probe);', idle)
        self.assertIn("j716c.wfi=probe", build_kit.EXTRA_BOOTARGS)


# ---- kit v9 ----

class FanAssist(unittest.TestCase):
    """The fan assist in ilinux-thermald, against this Mac's fan ranges (SMC F0Mn/F0Mx, F1Mn/F1Mx)."""
    cfg = dict(thermald.DEFAULTS)
    MINS, MAXES = [1350, 1350], [5349, 5777]

    def decide(self, t, engaged=False, level=0.0, calm=0, floor=0.0, actual=(0, 0)):
        return thermald.fan_decide(t, engaged, level, calm, floor, self.cfg, self.MINS, self.MAXES, list(actual))

    def test_engages_where_macos_does_from_each_fans_minimum(self):
        self.assertEqual(self.decide(91.9), (False, 0.0, 0, 0.0, None))
        engaged, level, _, floor, event = self.decide(92.0)
        self.assertEqual((engaged, event, level), (True, "engage", floor))
        # macOS's first targets in the reference run: 1350 and 1458 RPM.
        self.assertEqual(thermald.fan_targets(level, self.MINS, self.MAXES), [1350, 1458])

    def test_taking_over_never_slows_the_fans(self):
        _, level, _, floor, _ = self.decide(95.0, actual=(3000, 3300))
        targets = thermald.fan_targets(level, self.MINS, self.MAXES)
        self.assertGreaterEqual(targets[0], 3000)
        self.assertGreaterEqual(targets[1], 3300)
        self.assertEqual(self.decide(40.0, True, level, 0, floor)[1], floor)  # not below that while engaged

    def test_the_target_follows_the_hotspot_within_its_limits(self):
        def change(t, level=0.5):
            return (self.decide(t, True, level, 0, 0.25)[1] - level) * self.MAXES[0]
        self.assertAlmostEqual(change(101.0), self.cfg["fan_gain_rpm_per_c"])
        self.assertAlmostEqual(change(109.0), self.cfg["fan_rise_rpm_s"])
        self.assertAlmostEqual(change(95.0), -self.cfg["fan_fall_rpm_s"])
        self.assertEqual(change(self.cfg["fan_setpoint_c"]), 0.0)
        self.assertEqual(self.decide(108.0, True, 0.99, 0, 0.25)[1], 1.0)  # never above the maximum

    def test_the_hard_limit_means_full_speed(self):
        self.assertEqual(self.decide(110.0, True, 0.3, 0, 0.25)[1], 1.0)
        self.assertEqual(self.decide(111.0)[1], 1.0)
        self.assertEqual(thermald.fan_targets(1.0, self.MINS, self.MAXES), self.MAXES)

    def test_hands_back_after_a_calm_spell_at_the_minimum(self):
        floor = 1350 / 5349
        state = (True, floor, 0, floor)
        for _ in range(self.cfg["fan_release_s"] - 1):
            *state, event = self.decide(50.0, *state)
            self.assertTrue(state[0])
            self.assertIsNone(event)
        self.assertEqual(self.decide(50.0, *state), (False, 0.0, 0, 0.0, "release"))
        self.assertTrue(self.decide(50.0, True, 0.6, 40, floor)[0])  # not while still above the minimum
        self.assertEqual(self.decide(86.0, True, floor, 29, floor)[2], 0)  # a warm second starts over

    def test_a_lost_sensor_hands_the_fans_back(self):
        self.assertEqual(self.decide(None, True, 0.7, 3, 0.25), (False, 0.0, 0, 0.0, "release-sensor"))
        self.assertEqual(self.decide(None), (False, 0.0, 0, 0.0, None))

    def test_in_a_model_of_the_macos_run_the_hotspot_stays_below_the_throttle(self):
        """Two-node model fitted to the macOS reference: die 0.6 K/W above a 80 J/K sink, fans
        0.3 + rpm/4000 * 2.48 W/K. With macOS's pace the model peaks at about 110 C, like macOS."""
        def run(cfg):
            sink, die, state, rpm, peak, above = 40.0, 40.0, (False, 0.0, 0, 0.0), [0, 0], 0.0, 0
            for second in range(520):
                power = 75.0 if second < 400 else 8.0
                die += (sink + 0.6 * power - die) * 0.45
                *state, _ = thermald.fan_decide(die, *state, cfg, self.MINS, self.MAXES, rpm)
                targets = thermald.fan_targets(state[1], self.MINS, self.MAXES) if state[0] else [0, 0]
                rpm = [r + max(-300, min(300, t - r)) if state[0] else max(0, r - 50) for r, t in zip(rpm, targets)]
                sink += (power - (0.3 + rpm[0] / 4000 * 2.48) * (sink - 30)) / 80.0
                if second < 400:
                    peak, above = max(peak, die), above + (die > cfg["die_high_c"])
            return peak, above, die, state[0]
        peak, above, end, engaged = run(self.cfg)
        self.assertLess(peak, self.cfg["die_high_c"])
        self.assertEqual(above, 0)
        self.assertFalse(engaged)  # handed back after the load
        macos_pace = dict(self.cfg, fan_setpoint_c=102.0, fan_rise_rpm_s=47.0, fan_fall_rpm_s=42.0)
        self.assertGreater(run(macos_pace)[0], 108.0)

    def fake_fans(self, base):
        hw = Path(base) / "hwmon3"
        hw.mkdir()
        for index, (low, top) in enumerate(zip(self.MINS, self.MAXES), start=1):
            for part, value in (("min", low), ("max", top), ("input", 0), ("target", 0)):
                (hw / f"fan{index}_{part}").write_text(f"{value}\n")
        return hw

    def test_the_assist_sets_targets_and_hands_them_back(self):
        with tempfile.TemporaryDirectory() as base:
            hw = self.fake_fans(base)
            assist = thermald.FanAssist()
            assist.channels = [hw / "fan1", hw / "fan2"]
            targets = lambda: [(hw / f"fan{i}_target").read_text() for i in (1, 2)]
            self.assertIsNone(assist.step(80.0, self.cfg))
            self.assertEqual(assist.state()["status"], "idle")
            self.assertEqual(assist.step(93.0, self.cfg), "engage")
            self.assertEqual(targets(), ["1350", "1458"])
            assist.step(104.0, self.cfg)
            self.assertEqual(targets(), [str(1350 + 160), str(round((1350 + 160) / 5349 * 5777))])
            self.assertEqual(assist.state()["engagements"], 1)
            self.assertEqual(assist.step(104.0, dict(self.cfg, fan_assist=False)), "release-config")
            self.assertEqual(targets(), ["0", "0"])
            self.assertEqual(assist.state()["status"], "off")

    def test_a_refused_target_leaves_the_fans_with_the_firmware_for_the_run(self):
        with tempfile.TemporaryDirectory() as base:
            hw = self.fake_fans(base)
            (hw / "fan2_target").unlink()
            (hw / "fan2_target").mkdir()  # writing it fails
            assist = thermald.FanAssist()
            assist.channels = [hw / "fan1", hw / "fan2"]
            self.assertEqual(assist.step(95.0, self.cfg), "unavailable")
            self.assertTrue(assist.state()["status"].startswith("unavailable"))
            self.assertEqual((hw / "fan1_target").read_text(), "0")
            self.assertIsNone(assist.step(108.0, self.cfg))
            self.assertFalse(assist.state()["engaged"])

    def test_settings_of_the_wrong_kind_are_ignored(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "thermal.json"
            path.write_text(json.dumps({"fan_assist": "yes", "fan_setpoint_c": True, "die_high_c": 105,
                                        "fan_rise_rpm_s": 200.0, "unknown": 1}))
            with patch.object(thermald, "CONFIG", path):
                cfg = thermald.config()
        self.assertIs(cfg["fan_assist"], True)
        self.assertEqual((cfg["fan_setpoint_c"], cfg["die_high_c"], cfg["fan_rise_rpm_s"]), (100.0, 105, 200.0))
        self.assertNotIn("unknown", cfg)

    def test_every_stop_hands_the_fans_back(self):
        with patch.object(thermald, "policies", return_value=[]), \
                patch.object(thermald, "release_fans") as release:
            thermald.restore_safe()
        release.assert_called_once_with()
        source = (HERE / "overlay-root/usr/local/lib/ilinux/thermald").read_text()
        self.assertIn('"fan_assist": assist.state()', source)


class DeviceTreeV9(unittest.TestCase):
    """Kit v9: v8's tree with every SMC power key macOS reads, and the keyboard light."""

    def setUp(self):
        if not desktop_dt.V8_REFERENCE.is_file():
            self.skipTest("private v8 reference tree not on this machine")
        self.source = desktop_dt.V8_REFERENCE.read_bytes()
        if hashlib.sha256(self.source).hexdigest() != desktop_dt.V8_REFERENCE_SHA256:
            self.skipTest("v8 reference tree differs from its pin")

    def nodes(self, data):
        root, _, _ = desktop_dt.fdt.parse(data)
        return dict(desktop_dt.fdt.walk(root))

    def test_power_channels_are_the_keys_macos_reads(self):
        tree, report = desktop_dt.transform_v9(self.source)
        after = self.nodes(tree)
        prefix = desktop_dt.V9_HWMON + "/power-"
        keys = [desktop_dt.fdt.text(after[p].props["apple,key-id"])[0] for p in after if p.startswith(prefix)]
        reference = json.loads((ROOT / "benchmarks/results/macos-2026-12-02-smc-power/reference.json").read_text())
        self.assertEqual(len(keys), 79)
        self.assertEqual(set(keys), set(reference["keys"]))
        self.assertTrue({"PHPB", "PZT0"}.isdisjoint(keys))
        self.assertEqual(after[prefix + "PDBR"].props["label"], b"SMC PDBR\0")
        self.assertEqual(after[prefix + "PMVR"].props["label"], b"3.8 V Rail Power\0")
        self.assertEqual(after[prefix + "PSTR"].props["label"], b"Total System Power\0")
        self.assertEqual((report["power_channels"], report["power_channels_added"]), (79, 76))

    def test_the_keyboard_light_matches_the_sibling_trees(self):
        tree, report = desktop_dt.transform_v9(self.source)
        after = self.nodes(tree)
        pwm = after[desktop_dt.V9_PWM]
        handle = struct.unpack(">I", pwm.props["phandle"])[0]
        self.assertEqual(pwm.props["status"], b"okay\0")
        handles = [struct.unpack(">I", n.props["phandle"])[0] for n in after.values() if "phandle" in n.props]
        self.assertEqual(len(handles), len(set(handles)))
        led = after["/led-controller/led-0"].props
        self.assertEqual(led["pwms"], struct.pack(">3I", handle, 0, 40000))
        self.assertEqual(report["keyboard_light"]["period_ns"], 40000)
        dtbs = desktop_dt.V8_REFERENCE.parent
        for sibling in ("t6050-j714c.dtb", "t6050-j716s.dtb"):
            if not (dtbs / sibling).is_file():
                continue
            theirs = self.nodes((dtbs / sibling).read_bytes())
            self.assertEqual(theirs["/led-controller"].props, after["/led-controller"].props)
            mine, other = dict(led), dict(theirs["/led-controller/led-0"].props)
            self.assertEqual(mine.pop("pwms")[4:], other.pop("pwms")[4:])
            self.assertEqual(mine, other)

    def test_nothing_else_changes_from_v8(self):
        tree, _ = desktop_dt.transform_v9(self.source)
        v8_tree, _ = desktop_dt.transform_v8(self.source)
        before, after = self.nodes(v8_tree), self.nodes(tree)
        changed = sorted(p for p in before if before[p].props != after[p].props)
        self.assertEqual(changed, sorted([desktop_dt.V9_PWM, desktop_dt.V9_HDMI_PHY, desktop_dt.V9_HDMI_XBAR,
                                          desktop_dt.V9_HDMI_DCP]))
        added = [p for p in after if p not in before]
        self.assertEqual(len(added), 78)
        for path in desktop_dt.V8_DISABLED:
            self.assertEqual(after[path].props["status"], desktop_dt.DISABLED)

    def test_hdmi_follows_the_macbook_pro_pattern_with_this_macs_wiring(self):
        tree, report = desktop_dt.transform_v9(self.source)
        before, after = self.nodes(self.source), self.nodes(tree)
        handles = {struct.unpack(">I", n.props["phandle"])[0]: p for p, n in after.items() if "phandle" in n.props}
        dcp = after[desktop_dt.V9_HDMI_DCP].props
        text = desktop_dt.fdt.text
        # The M1-M4 MacBook Pro layout: the fixed HDMI output first, the Type-C routes after it.
        self.assertEqual(text(dcp["phy-names"]), ["dp-phy", "typec0", "typec1", "typec2"])
        self.assertEqual(text(dcp["mux-control-names"])[0], "dp-xbar")
        self.assertEqual(text(dcp["mux-control-names"])[1:], text(before[desktop_dt.V9_HDMI_DCP].props["mux-control-names"]))
        self.assertEqual(text(dcp["apple,connector-type"]), ["HDMI-A"])
        self.assertEqual((dcp["apple,dptx-phy"], dcp["mux-index"]), (desktop_dt.u32(3), desktop_dt.u32(0)))
        phys = desktop_dt.cells(dcp["phys"])
        self.assertEqual(handles[phys[0]], desktop_dt.V9_HDMI_PHY)
        self.assertEqual(handles[desktop_dt.cells(dcp["mux-controls"])[0]], desktop_dt.V9_HDMI_XBAR)
        # This Mac's wiring, from macOS's dp2hdmi-gpio0: hotplug on AOP pin 14, power from the SMC
        # output commands macOS writes, which are entries 1 and 0 of the tree's own table.
        hpd = desktop_dt.cells(dcp["hdmi-hpd-gpios"])
        self.assertEqual((handles[hpd[0]], hpd[1:]), (desktop_dt.V9_HDMI_HPD_PINCTRL, [14, 0]))
        commands = desktop_dt.cells(after[desktop_dt.V9_SMC_GPIO].props["apple,output-commands"])
        for name, entry, words in (("hdmi-pwren-gpios", 1, (0x000F0000, 0x00800000)),
                                   ("dp2hdmi-pwren-gpios", 0, (0x001A0000, 0))):
            gpio = desktop_dt.cells(dcp[name])
            self.assertEqual((handles[gpio[0]], gpio[1:]), (desktop_dt.V9_SMC_GPIO, [entry, 0]))
            self.assertEqual(tuple(commands[2 * entry:2 * entry + 2]), words)
        # ATC3 as a DisplayPort-only PHY, as the T6050 K-series trees describe it.
        phy = after[desktop_dt.V9_HDMI_PHY].props
        self.assertEqual(text(phy["compatible"]), ["apple,t6050-dp-phy"])
        self.assertEqual(text(phy["reg-names"]), list(desktop_dt.V9_HDMI_PHY_BANKS))
        self.assertEqual(text(phy["power-domain-names"]), list(desktop_dt.V9_HDMI_PHY_DOMAINS))
        self.assertEqual((phy["#phy-cells"], phy["apple,port-index"], phy["status"]),
                         (desktop_dt.u32(0), desktop_dt.u32(3), b"okay\0"))
        self.assertEqual([after[handles[h]].props.get("label") for h in desktop_dt.cells(phy["power-domains"])],
                         [b"atc3_usb_aon\0", b"atc3_common\0", b"atc3_phymxwrap\0"])
        old_regs = before[desktop_dt.V9_HDMI_PHY].props
        banks = text(old_regs["reg-names"])
        expected = b"".join(old_regs["reg"][16 * banks.index(b):16 * banks.index(b) + 16] for b in desktop_dt.V9_HDMI_PHY_BANKS)
        self.assertEqual(phy["reg"], expected)
        self.assertEqual(after[desktop_dt.V9_HDMI_XBAR].props["status"], b"okay\0")
        self.assertEqual(report["hdmi"]["dptx_phy"], 3)
        # The other engine keeps its Type-C routes, so USB-C displays still have one of their own.
        other = after["/soc@200000000/dcp@302e00000"].props
        self.assertEqual(other, before["/soc@200000000/dcp@302e00000"].props)

    def test_a_tree_with_a_light_or_new_power_keys_is_refused(self):
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        dict(desktop_dt.fdt.walk(root))[desktop_dt.V9_PWM].props["status"] = b"okay\0"
        with self.assertRaisesRegex(ValueError, "keyboard light controller"):
            desktop_dt.transform_v9(desktop_dt.fdt.encode(root, reservations, boot))
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        hwmon = dict(desktop_dt.fdt.walk(root))[desktop_dt.V9_HWMON]
        hwmon.children.append(desktop_dt.fdt.Node("power-PDBR", {"apple,key-id": b"PDBR\0", "label": b"x\0"}))
        with self.assertRaisesRegex(ValueError, "power channels changed"):
            desktop_dt.transform_v9(desktop_dt.fdt.encode(root, reservations, boot))
        # HDMI is wired only into the expected engine, and only with macOS's SMC commands.
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        nodes = dict(desktop_dt.fdt.walk(root))
        nodes[desktop_dt.V9_HDMI_DCP].props["apple,connector-type"] = b"HDMI-A\0"
        with self.assertRaisesRegex(ValueError, "first external display engine"):
            desktop_dt.transform_v9(desktop_dt.fdt.encode(root, reservations, boot))
        root, reservations, boot = desktop_dt.fdt.parse(self.source)
        smc = dict(desktop_dt.fdt.walk(root))[desktop_dt.V9_SMC_GPIO]
        table = desktop_dt.cells(smc.props["apple,output-commands"])
        smc.props["apple,output-commands"] = struct.pack(">%dI" % len(table), *(table[2:4] + table[0:2] + table[4:]))
        with self.assertRaisesRegex(ValueError, "SMC output command differs"):
            desktop_dt.transform_v9(desktop_dt.fdt.encode(root, reservations, boot))

    def test_v9_1_keeps_v8s_display_setup(self):
        tree, report = desktop_dt.transform_v9(self.source, hdmi=False)
        v8_tree, _ = desktop_dt.transform_v8(self.source)
        before, after = self.nodes(v8_tree), self.nodes(tree)
        self.assertEqual([p for p in before if before[p].props != after[p].props], [desktop_dt.V9_PWM])
        self.assertEqual(len([p for p in after if p not in before]), 78)
        for path in (desktop_dt.V9_HDMI_PHY, desktop_dt.V9_HDMI_XBAR, desktop_dt.V9_HDMI_DCP):
            self.assertEqual(after[path].props, before[path].props, path)
        self.assertEqual(desktop_dt.fdt.text(after[desktop_dt.V9_HDMI_PHY].props["compatible"]), ["apple,t6050-combo-phy"])
        self.assertEqual(after[desktop_dt.V9_HDMI_PHY].props["status"], desktop_dt.DISABLED)
        self.assertEqual((report["schema"], report["hdmi"], report["power_channels"]),
                         ("ilinux-j716c-desktop-dt-v9.1", None, 79))
        ssd_tree, ssd_report = desktop_dt.transform_v9_ssd(self.source, hdmi=False)
        ssd = self.nodes(ssd_tree)
        self.assertEqual([p for p in after if after[p].props != ssd[p].props], [desktop_dt.V9_SSD])
        self.assertEqual(ssd_report["schema"], "ilinux-j716c-desktop-dt-v9.1-ssd")
        # Kit v9's trees are unchanged by the switch.
        self.assertEqual(desktop_dt.transform_v9(self.source)[0], desktop_dt.transform_v9(self.source, hdmi=True)[0])

    def test_the_ssd_tree_only_turns_the_controller_on(self):
        tree, _ = desktop_dt.transform_v9(self.source)
        ssd_tree, report = desktop_dt.transform_v9_ssd(self.source)
        before, after = self.nodes(tree), self.nodes(ssd_tree)
        self.assertEqual(sorted(after), sorted(before))
        self.assertEqual([p for p in before if before[p].props != after[p].props], [desktop_dt.V9_SSD])
        self.assertEqual(before[desktop_dt.V9_SSD].props["status"], desktop_dt.DISABLED)
        self.assertNotIn("status", after[desktop_dt.V9_SSD].props)
        self.assertEqual(after[desktop_dt.V9_SSD].props, self.nodes(self.source)[desktop_dt.V9_SSD].props)
        self.assertEqual(desktop_dt.fdt.text(after[desktop_dt.V9_SSD].props["compatible"])[0], "apple,t6050-nvme-ans2")
        self.assertEqual((report["ssd_controller"], report["v9_tree_sha256"]),
                         (desktop_dt.V9_SSD, hashlib.sha256(tree).hexdigest()))

    def test_built_v9_kits_carry_this_tree(self):
        tree, _ = desktop_dt.transform_v9(self.source)
        for graphics, directory in (("accelerated", "usb1-omarchy-kit-v9"),
                                    ("framebuffer", "usb1-omarchy-kit-v9-framebuffer")):
            manifest = ROOT / "build" / directory / "manifest.json"
            if not manifest.is_file():
                self.skipTest("private v9 kits not on this machine")
            record = json.loads(manifest.read_text())
            self.assertEqual((record["stack"], record["graphics"]), ("v9", graphics))
            self.assertEqual(record["device_tree"]["sha256"], hashlib.sha256(tree).hexdigest())
            path, size, digest = build_kit.V8_STAGE2[graphics]
            kit = (manifest.parent / "omarchy-kit.bin").read_bytes()
            self.assertEqual(hashlib.sha256(kit[:size]).hexdigest(), digest)
            self.assertEqual(kit[size:size + len(tree)], tree)
            self.assertEqual(record["bootargs"], build_kit.command_line((), "v9"))
            self.assertEqual(record["kernel_release"], build_kit.V8_RELEASE)


class StackV9(unittest.TestCase):
    def addon(self, stack):
        with tempfile.TemporaryDirectory() as base:
            firmware = Path(base)
            for source in build_kit.firmware_files(stack).values():
                (firmware / source).parent.mkdir(parents=True, exist_ok=True)
                (firmware / source).write_bytes(b"x")
            return build_kit.addon_entries(firmware, stack)

    def test_camera_tuning_speaker_lock_and_the_stack_record(self):
        entries = {name: (mode, data) for name, mode, data in self.addon("v9")}
        self.assertEqual(entries["usr/share/ilinux/kit-stack"][1], b"v9\n")
        self.assertIn("usr/lib/firmware/apple/isp_2224_01XX.dat", entries)
        # The audio profiles are a package in job 104's base root, so the add-on carries none.
        self.assertFalse([n for n in entries if n.startswith("usr/share/alsa/") or "alsa-ucm-conf-aurora" in n])
        tmpfiles = "etc/tmpfiles.d/ilinux-speakers-locked.conf"
        rules = "etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf"
        for name in (tmpfiles, rules):
            self.assertEqual(entries[name][0], stat.S_IFREG | 0o644)
        self.assertIn(b"/run/speakerguardd-graph/speakerguardd-owns-speakers", entries[tmpfiles][1])
        self.assertIn(b"hw:AppleJ716,1", entries[rules][1])
        self.assertIn(b"api.acp.disable-pro-audio = true", entries[rules][1])
        for name in ("etc/wireplumber", "etc/wireplumber/wireplumber.conf.d"):
            self.assertEqual(entries[name][0], stat.S_IFDIR | 0o755)
        v8 = {name: data for name, _, data in self.addon("v8")}
        self.assertEqual(v8["usr/share/ilinux/kit-stack"], b"v8\n")
        self.assertFalse([n for n in v8 if n.endswith(".dat")])

    def test_v9_boots_like_v8_on_its_own_base(self):
        self.assertEqual(build_kit.command_line((), "v9"), build_kit.command_line((), "v8"))
        with self.assertRaisesRegex(ValueError, "stack v9"):
            build_kit.command_line(["j716c.wfi=probe"], "v9")
        self.assertEqual(build_kit.replaced("v9"), build_kit.replaced("v8"))
        self.assertEqual(build_kit.base_directories("v9"), build_kit.base_directories("v8"))
        self.assertNotEqual(build_kit.V9_BASE_SHA256, build_kit.V8_BASE_SHA256)
        self.assertTrue((ROOT / "virtualization/jobs/104-j716c-v9-speaker-root").is_dir())
        self.assertIn("build/j716c-v9-speaker-root-v4/", build_kit.V9_BASE.as_posix())

    def test_v9_addon_fits_the_v9_base_listing(self):
        listing = ROOT / "build/usb1-omarchy-v9-base-listing.txt"
        firmware = ROOT / "build/usb1-omarchy-firmware-v2"
        if not listing.is_file() or not firmware.is_dir():
            self.skipTest("private v9 base listing or firmware v2 not on this machine")
        found = build_kit.base_listing(listing.read_text())
        build_kit.check_against_base(build_kit.addon_entries(firmware, "v9"), found, "v9")
        # The base itself carries this Mac's audio profiles and masks every speaker unit.
        self.assertEqual(found.get("usr/share/alsa/ucm2/conf.d/macaudio/MacBook Pro J716.conf"), "-")
        masks = [name for name, kind in found.items() if kind == "l" and (
            name.startswith("etc/systemd/system/speakerguardd-v2") or name.startswith("etc/systemd/user/speakerguardd-v2")
            or name == "etc/systemd/system/aurora-speaker-upgrade.service")]
        self.assertEqual(len(masks), 10)


def load_installer():
    loader = importlib.machinery.SourceFileLoader("ilinux_ssd_install_kit", str(HERE / "ssd/ilinux-ssd-install"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class DisplayHandoffRow(unittest.TestCase):
    """The report's display line reads Aura's own marks in the device tree."""

    def status(self, subsystem, handoff):
        report = (HERE / "overlay-root/usr/local/bin/ilinux-hw-report").read_text()
        start = report.index('status=""\nnote=')
        snippet = report[start:report.index("display=\"\"; gpu=\"\"")]
        with tempfile.TemporaryDirectory() as base:
            dt = Path(base)
            (dt / "display-subsystem").mkdir()
            if subsystem is not None:
                (dt / "display-subsystem/status").write_bytes(subsystem.encode() + b"\0")
            for name, compat in (("dcp@48ae00000", b"apple,t6050-dcp\0apple,dcp\0"),
                                 ("dcp@2b2e00000", b"apple,t6050-dcpext\0apple,dcpext\0")):
                (dt / "soc@200000000" / name).mkdir(parents=True)
                (dt / "soc@200000000" / name / "compatible").write_bytes(compat)
                if handoff:
                    (dt / "soc@200000000" / name / "apple,rtkit-handoff").write_bytes(b"dcp-live-v1\0")
            body = snippet.replace("/proc/device-tree", str(dt)) + '\nprintf "%s" "$status"\n'
            return subprocess.run(["/bin/bash", "-c", body], capture_output=True, text=True, timeout=5).stdout

    def test_handed_over_and_not(self):
        self.assertEqual(self.status("okay", True),
                         "display subsystem okay, internal display processor handed over live (dcp-live-v1)")
        self.assertEqual(self.status("disabled", False),
                         "display subsystem disabled, internal display processor not handed over")
        self.assertEqual(self.status(None, False),
                         "display subsystem okay, internal display processor not handed over")

class SsdInstallKit(unittest.TestCase):
    """--ssd: kit v9 with the internal SSD reachable, ilinux-ssd-install and what it writes."""
    PAYLOAD = (b"STAGE2", b"\xd0\x0d\xfe\xedTREE", b"MZ-IMAGE" * 100, "console=tty0 rw")

    def entries(self, ssd=True, stack="v9"):
        with tempfile.TemporaryDirectory() as base:
            firmware = Path(base)
            for source in build_kit.firmware_files(stack).values():
                (firmware / source).parent.mkdir(parents=True, exist_ok=True)
                (firmware / source).write_bytes(b"x")
            return build_kit.addon_entries(firmware, stack, build_kit.ssd_payload(*self.PAYLOAD) if ssd else None)

    def test_the_kit_reaches_the_ssd_and_carries_the_installer(self):
        entries = {name: (mode, data) for name, mode, data in self.entries()}
        modprobe = entries[build_kit.MODPROBE][1].decode()
        self.assertNotIn("nvme_apple", modprobe)
        self.assertIn("blacklist macsmc_power", modprobe)
        regular = {name: data for name, _, data in self.entries(ssd=False)}
        self.assertIn("install nvme_apple /bin/false", regular[build_kit.MODPROBE].decode())
        self.assertFalse([n for n in regular if "ssd" in n])
        self.assertEqual(set(entries) - set(regular), {build_kit.SSD_DIR, build_kit.SSD_TOOL, build_kit.SSD_MARKER,
                                                        build_kit.SSD_UDEV_RULE} | set(build_kit.SSD_BENCH) | {
            f"{build_kit.SSD_DIR}/{n}" for n in ("stage2.bin", "Image.gz", "t6050-j716c.dtb", "manifest.json")})
        self.assertEqual(entries[build_kit.SSD_TOOL], (stat.S_IFREG | 0o755, (HERE / "ssd/ilinux-ssd-install").read_bytes()))
        self.assertEqual(entries[build_kit.SSD_DIR][0], stat.S_IFDIR | 0o755)
        self.assertEqual(entries[f"{build_kit.SSD_DIR}/stage2.bin"], (stat.S_IFREG | 0o644, b"STAGE2"))
        self.assertEqual(entries["usr/local/lib/ilinux/bench/storbench"][0], stat.S_IFREG | 0o755)
        reference = json.loads(entries["usr/local/lib/ilinux/bench/macos-storage-reference.json"][1])
        self.assertEqual(reference["storage seqread 8192 KiB 4t"][1], "GB/s")
        report = entries[build_kit.HW_REPORT][1].decode()
        self.assertNotIn(build_kit.SSD_REPORT_ROW, report)
        self.assertIn(build_kit.SSD_REPORT_ROW_SSD, report)
        self.assertIn(build_kit.SSD_REPORT_ROW, regular[build_kit.HW_REPORT].decode())
        mode, rule = entries[build_kit.SSD_UDEV_RULE]
        self.assertEqual(mode, stat.S_IFREG | 0o644)
        hidden = __import__("re").findall(rb'ID_PART_ENTRY_TYPE}=="([0-9a-f-]{36})", ENV{UDISKS_IGNORE}="1"', rule)
        installer = load_installer()
        self.assertEqual(sorted(g.decode().upper() for g in hidden),
                         sorted(kind for kind, _, _, role in installer.LAYOUT if role == "apple"))

    def test_the_payload_manifest_is_what_the_installer_reads(self):
        payload = {name: data for name, _, data in build_kit.ssd_payload(*self.PAYLOAD)}
        manifest = json.loads(payload["manifest.json"])
        self.assertEqual(gzip.decompress(payload["Image.gz"]), self.PAYLOAD[2])
        self.assertEqual(payload["Image.gz"][4:8], bytes(4))  # no timestamp: reproducible
        for name, entry in manifest["files"].items():
            self.assertEqual((entry["bytes"], entry["sha256"]),
                             (len(payload[name]), hashlib.sha256(payload[name]).hexdigest()))
        self.assertEqual(sorted(manifest["files"]), ["Image.gz", "stage2.bin", "t6050-j716c.dtb"])
        self.assertEqual((manifest["label"], manifest["release"], manifest["bootargs"]),
                         ("v9", build_kit.V8_RELEASE, "console=tty0 rw"))
        installer = (HERE / "ssd/ilinux-ssd-install").read_text()
        used = set(__import__("re").findall(r"manifest\[[\"']([a-z0-9]+)[\"']\]", installer))
        self.assertEqual(used, {"label", "release", "stage2", "kernel", "tree", "bootargs", "files"})
        self.assertTrue(used <= set(manifest))

    def test_only_on_stack_v9(self):
        with self.assertRaisesRegex(ValueError, "stack v9"):
            self.entries(stack="v8")

    def test_the_ssd_addon_fits_the_v9_base_listing(self):
        listing = ROOT / "build/usb1-omarchy-v9-base-listing.txt"
        if not listing.is_file():
            self.skipTest("private v9 base listing not on this machine")
        found = build_kit.base_listing(listing.read_text())
        build_kit.check_against_base(self.entries(), found, "v9")
        for program in ("sfdisk", "blkid", "mkfs.vfat", "mkfs.btrfs", "btrfs", "rsync", "chpasswd", "visudo",
                        "kmod", "switch_root", "bash", "ldd", "mount", "umount", "fsck.fat", "sleep", "cat", "mkdir"):
            self.assertIn(found.get("usr/bin/" + program), ("-", "l"), program)
        modules = [n for n in found if n.startswith(f"usr/lib/modules/{build_kit.V8_RELEASE}/")]
        for module in ("nvme-apple.ko", "apple-sart.ko", "btrfs.ko"):
            self.assertEqual(len([n for n in modules if n.endswith("/" + module)]), 1, module)


class CameraTuning(unittest.TestCase):
    MAGIC, SIZE = firmware.CAMERA_MAGIC, firmware.CAMERA_BYTES

    def daemon(self, copies=2, size=None, at=0x1000, tamper=False):
        length = size or self.SIZE
        block = struct.pack(">I", self.MAGIC) + (bytes(range(1, 256)) * (length // 255 + 1))[:length - 4]
        data = bytearray(b"\xaa" * at)
        for index in range(copies):
            data += block if not (tamper and index) else block[:-1] + b"\x01"
            data += bytes(-len(data) % 0x1000) + struct.pack(">I", 0x19220201) + bytes(0xffc)
        return bytes(data)

    def test_one_block_per_slice_agreeing(self):
        block, info = firmware.camera_setfile(self.daemon())
        self.assertEqual((len(block), info["copies"], block[:4]), (self.SIZE, 2, struct.pack(">I", self.MAGIC)))

    def test_refusals(self):
        with self.assertRaisesRegex(firmware.Refused, "no tuning block"):
            firmware.camera_setfile(b"\0" * 0x4000)
        with self.assertRaisesRegex(firmware.Refused, "unaligned"):
            firmware.camera_setfile(self.daemon(at=0x1004))
        with self.assertRaisesRegex(firmware.Refused, "disagree"):
            firmware.camera_setfile(self.daemon(tamper=True))
        with self.assertRaisesRegex(firmware.Refused, "longer than expected"):
            firmware.camera_setfile(self.daemon(size=self.SIZE + 8))

    def test_the_private_file_matches_the_kernels_table(self):
        receipt = ROOT / "build/usb1-omarchy-firmware-v2/receipt.json"
        if not receipt.is_file():
            self.skipTest("private firmware v2 not on this machine")
        record = json.loads(receipt.read_text())["files"]["apple/isp_2224_01XX.dat"]
        self.assertEqual((record["bytes"], record["magic"]), (self.SIZE, f"0x{self.MAGIC:08x}"))
        self.assertEqual(build_kit.V9_FIRMWARE_FILES["usr/lib/firmware/apple/isp_2224_01XX.dat"],
                         firmware.OUTPUTS["camera"])


class PowerCheck(unittest.TestCase):
    def test_phase_means_skip_the_settling_seconds(self):
        rows = [{"label": "baseline", "power_w": {"PSTR": v, "PDBR": 1.0}} for v in (40.0, 30.0, 20.0, 22.0)]
        means = power_check.means(rows, "baseline")
        self.assertEqual(means, {"PSTR": 21.0, "PDBR": 1.0})

    def test_summary_ranks_the_excess_over_macos(self):
        macos = {"PSTR": {"mean": 9.6}, "PDBR": {"mean": 2.2}, "PPSM": {"mean": 2.7}}
        results = {"baseline": {"PSTR": 31.0, "PDBR": 2.4, "PPSM": 12.0, "PX00": 3.0},
                   "backlight": {"10%": {"PSTR": 29.5, "PDBR": 0.6, "PPSM": 12.0}}}
        text = power_check.summary_text(results, macos)
        lines = text.splitlines()
        self.assertIn("Total system power (PSTR): 31.00 W; macOS 9.60 W", lines[0])
        ranked = [line.split()[0] for line in lines if line.startswith("  P")][:3]
        self.assertEqual(ranked, ["PPSM", "PX00", "PDBR"])
        self.assertIn("(-1.50 vs baseline)", text)
        self.assertIn("PDBR -1.80", text)

    def test_refuses_without_power_channels_or_with_unknown_options(self):
        with patch.object(power_check, "power_channels", return_value={}):
            self.assertEqual(power_check.main([]), 1)
        self.assertEqual(power_check.main(["--everything"]), 2)

    def test_registered_with_its_macos_reference(self):
        self.assertEqual(build_kit.PUBLIC_FILES["usr/local/bin/ilinux-power-check"], 0o755)
        source, mode, pin = build_kit.BENCH_FILES[build_kit.BENCH_DIR + "/macos-smc-power-reference.json"]
        self.assertEqual((mode, pin), (0o644, None))
        self.assertEqual(len(json.loads(source.read_text())["keys"]), 79)


class SpeakerLock(unittest.TestCase):
    def test_the_staged_test_is_a_command_and_nothing_starts_the_speakers(self):
        self.assertEqual(build_kit.PUBLIC_FILES["usr/local/bin/ilinux-speaker-test"], 0o755)
        self.assertEqual(build_kit.PUBLIC_FILES["etc/tmpfiles.d/ilinux-speakers-locked.conf"], 0o644)
        self.assertEqual(build_kit.PUBLIC_FILES["etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf"], 0o644)
        # No unit or link of the add-on starts a speaker unit; the base root masks them all.
        self.assertFalse([name for name in build_kit.LINKS if "speaker" in name])
        self.assertFalse([name for name in build_kit.PUBLIC_FILES if "speaker" in name and name.startswith("etc/systemd")])


class Notch(unittest.TestCase):
    MONITORS = [{"name": "eDP-1", "width": 3456, "height": 2234, "scale": 2.0, "activeWorkspace": {"id": 3}}]

    def hypr(self, clients):
        return lambda what: {"monitors": self.MONITORS, "clients": clients}[what]

    def test_only_true_fullscreen_on_the_panels_workspace_hides_the_notch(self):
        cases = (([{"workspace": {"id": 3}, "fullscreen": 2}], True),
                 ([{"workspace": {"id": 3}, "fullscreen": 1}], False),  # maximised: the bar stays
                 ([{"workspace": {"id": 4}, "fullscreen": 2}], False),
                 ([], False))
        for clients, expected in cases:
            with patch.object(notch_tool, "hypr_json", self.hypr(clients)):
                self.assertIs(notch_tool.fullscreen_on_panel(), expected)

    def test_without_the_kernel_switch_nothing_is_written(self):
        with patch.object(notch_tool, "attribute", return_value=None), \
                patch.object(notch_tool, "panel_monitor", return_value=None), \
                patch.object(notch_tool.subprocess, "run") as run:
            self.assertEqual(notch_tool.main([]), 1)
            self.assertEqual(notch_tool.main(["hidden"]), 1)
            self.assertEqual(notch_tool.main(["sideways"]), 2)
        run.assert_not_called()

    def test_the_bar_floor_is_macos_safe_area(self):
        cutouts = json.loads((HERE / "overlay-root/usr/share/omarchy-platform/display-cutouts.json").read_text())
        panel = cutouts["panels"][0]
        self.assertEqual((panel["connector"], panel["width"], panel["height"]), ("eDP", 3456, 2234))
        # macOS on this Mac: safe area top inset 32 pt at 2x; the bar's floor at scale 2 is the same 32.
        self.assertEqual(panel["top"], 32 * 2)
        self.assertEqual(-(-panel["top"] * 1728 // panel["width"]), 32)
        self.assertIn("usr/share/omarchy-platform", build_kit.NEW_DIRECTORIES)
        self.assertEqual(build_kit.PUBLIC_FILES["usr/share/omarchy-platform/display-cutouts.json"], 0o644)
        self.assertEqual(build_kit.PUBLIC_FILES["usr/local/bin/ilinux-notch"], 0o755)


if __name__ == "__main__":
    unittest.main(verbosity=2)
