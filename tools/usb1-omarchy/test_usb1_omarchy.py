#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the Omarchy kit tools. Inputs are synthetic. Where a private build output is on
this machine, it is also checked against what the tools promise; elsewhere those tests skip."""
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import struct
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
        self.assertEqual((self.cfg["die_high_c"], self.cfg["die_low_c"], self.cfg["die_hard_c"]), (106.0, 100.0, 110.0))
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
