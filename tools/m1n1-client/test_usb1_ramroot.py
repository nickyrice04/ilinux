#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Original tests for the RAM-root layout, staging helpers and supervisor. No upstream code runs,
no USB, no registry. The pinned upstream sender is only read and edited as text."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ramroot = load("usb1_ramroot")
supervisor = load("usb1_ramroot_supervisor")


def stage2(pages=2):
    data = bytearray(pages * 0x4000)
    struct.pack_into("<8sIIQQ", data, 0x808, b"AURALOAD", 1, 1, len(data), 0)
    return bytes(data)


def tree(extra=12):
    return struct.pack(">II", 0xd00dfeed, 40 + extra) + bytes(32 + extra)


def image(size=4096):
    data = bytearray(b"K" * size)
    data[56:60] = b"ARM\x64"
    return bytes(data)


def cpio(name=b"TRAILER!!!"):
    header = b"070701" + b"".join(b"%08x" % v for v in (0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name) + 1, 0))
    data = header + name + b"\0"
    return data + bytes(-len(data) % 4)


def kit(base_bytes=1000, bootargs="rdinit=/init rw", addon=None):
    return ramroot.compose_kit(stage2(), tree(), image(), base_bytes, addon or cpio(), bootargs)


class Layout(unittest.TestCase):
    def test_round_trip_for_every_base_alignment(self):
        for base_bytes in (1000, 1001, 1002, 1003, 2819350337):
            data = kit(base_bytes)
            head, initramfs = ramroot.ramroot_layout(data, base_bytes)
            pad = -base_bytes % 4
            self.assertEqual(initramfs, base_bytes + pad + len(cpio()))
            self.assertEqual(data[head - 18:head - 4], b"aura_initramfs")
            self.assertEqual(data[head:head + pad], bytes(pad))
            self.assertEqual(data[head + pad:head + pad + 6], b"070701")
            self.assertTrue(data.endswith(b"chosen.bootargs=rdinit=/init rw\n" + bytes(64)))
            self.assertEqual(initramfs % 4, 0)

    def test_every_boundary_is_checked(self):
        good = kit(1001)
        head, _ = ramroot.ramroot_layout(good, 1001)

        def changed(offset, value):
            data = bytearray(good)
            data[offset:offset + len(value)] = value
            return bytes(data)
        record = head - 18
        cases = {
            "stage magic": changed(0x808, b"XURALOAD"),
            "prepatched run base": changed(0x820, struct.pack("<Q", 0x4000)),
            "unaligned footprint": changed(0x818, struct.pack("<Q", 0x8001)),
            "tree magic": changed(0x8000, b"\0\0\0\0"),
            "tree size": changed(0x8004, struct.pack(">I", 8)),
            "kernel not gzip": changed(0x8000 + 52, b"XX"),
            "record tag": changed(record, b"aura_initramfz"),
            "record short by four": changed(record + 14, struct.pack("<I", 1001 + 3 + len(cpio()) - 4)),
            "record long by four": changed(record + 14, struct.pack("<I", 1001 + 3 + len(cpio()) + 4)),
            "record unaligned": changed(record + 14, struct.pack("<I", 1001 + 3 + len(cpio()) + 1)),
            "padding not zero": changed(head, b"\x01"),
            "tail not cpio": changed(head + 3, b"070702"),
            "no command line": changed(head + 3 + len(cpio()), b"chosen.bootarg_="),
            "end marker": good[:-1] + b"\x01",
            "trailing byte": good + b"\0",
            "truncated": good[:-1],
        }
        for name, data in cases.items():
            with self.subTest(name=name), self.assertRaises((ValueError, struct.error)):
                ramroot.ramroot_layout(data, 1001)
        for base_bytes in (0, 1000, 1002, 1 << 32):
            with self.subTest(base_bytes=base_bytes), self.assertRaises(ValueError):
                ramroot.ramroot_layout(good, base_bytes)

    def test_kernel_must_be_one_arm64_image(self):
        wrong = bytearray(image())
        wrong[56:60] = b"ARM\x65"
        with self.assertRaises(ValueError):
            ramroot.compose_kit(stage2(), tree(), bytes(wrong), 1000, cpio(), "x")
        for addon in (b"", cpio()[:-1], b"070702" + cpio()[6:]):
            with self.assertRaises(ValueError):
                ramroot.compose_kit(stage2(), tree(), image(), 1000, addon, "x")
        for line in ("a\nb", "a\0b", "x" * 1100, "caf\u00e9"):
            with self.assertRaises((ValueError, UnicodeEncodeError)):
                ramroot.compose_kit(stage2(), tree(), image(), 1000, cpio(), line)


class Staging(unittest.TestCase):
    GIB = 1 << 30

    def test_span_sits_above_the_client_heap(self):
        base, top, ram_end = 0x10010000000, 0x10050000000, 0x10000000000 + 128 * self.GIB
        start, end = ramroot.ramroot_span(base, top, ram_end, 3 * self.GIB)
        self.assertEqual((start, end), (top, top + 3 * self.GIB))
        start, _ = ramroot.ramroot_span(base, top + 0x4000, ram_end, 0x4000)
        self.assertEqual(start, top + 0x2000000)
        self.assertEqual(start % 0x2000000, 0)

    def test_span_refusals(self):
        base, top, ram_end = 0x10010000000, 0x10050000000, 0x10000000000 + 128 * self.GIB
        for args in ((base, top, ram_end, 0), (base, top, ram_end, 0x4001), (base, top, ram_end, 17 * self.GIB),
                     (top + 1, top, ram_end, 0x4000), (0, top, ram_end, 0x4000),
                     (base, top, top + 8 * self.GIB + 0x4000 - 1, 0x4000),
                     (base, top, top + 3 * self.GIB, 0x4000)):
            with self.subTest(args=args), self.assertRaises(MemoryError):
                ramroot.ramroot_span(*args)
        ramroot.ramroot_span(base, top, top + 8 * self.GIB + 0x4000, 0x4000)

    def memory(self):
        cells = {}

        def write(address, data):
            cells[address] = bytes(data)

        def read(address, size):
            for start, data in cells.items():
                if start <= address and address + size <= start + len(data):
                    return data[address - start:address - start + size]
            raise AssertionError("read outside written memory")
        return cells, write, read

    def test_compare_requires_every_byte(self):
        cells, write, read = self.memory()
        data = bytes(range(256)) * 1000
        write(0x1000, data)
        self.assertEqual(ramroot.ramroot_compare(read, 0x1000, bytearray(data)), hashlib.sha256(data).hexdigest())
        for offset in (0, 65535, 65536, len(data) - 1):
            bad = bytearray(data)
            bad[offset] ^= 1
            write(0x1000, bad)
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, "readback differs"):
                ramroot.ramroot_compare(read, 0x1000, data)

    def test_send_streams_compares_and_reports(self):
        data = hashlib.sha256(b"seed").digest() * 110000  # 3.52 MB: four steps
        stored = bytearray(len(data))
        calls = []

        def write(address, block):
            calls.append(len(block))
            stored[address - 0x4000:address - 0x4000 + len(block)] = block

        def read(address, size):
            return bytes(stored[address - 0x4000:address - 0x4000 + size])
        lines = []
        result = ramroot.ramroot_send(write, read, 0x4000, io.BytesIO(data), len(data),
                                      lambda text, flush: lines.append(text))
        self.assertEqual(result, hashlib.sha256(data).hexdigest())
        self.assertEqual(bytes(stored), data)
        self.assertEqual(calls, [1 << 20] * 3 + [len(data) - 3 * (1 << 20)])
        self.assertEqual(lines, [f"USB1 RAM root base: {n}%" for n in range(10, 101, 10)])

    def test_send_refusals(self):
        data = b"\x5a" * (2 * (1 << 20) + 5)
        stored = {}

        def write(address, block):
            stored[address] = bytes(block)

        def read(address, size):
            return stored[address][:size]
        quiet = lambda text, flush: None
        for source, total in ((io.BytesIO(data[:-1]), len(data)), (io.BytesIO(data + b"x"), len(data))):
            with self.assertRaisesRegex(ValueError, "Base root is"):
                ramroot.ramroot_send(write, read, 0, source, total, quiet)
        writes = []

        def corrupting(address, block):
            writes.append(address)
            stored[address] = bytes(block[:-1]) + bytes([block[-1] ^ 1]) if address == 1 << 20 else bytes(block)
        with self.assertRaisesRegex(ValueError, "readback differs"):
            ramroot.ramroot_send(corrupting, read, 0, io.BytesIO(data), len(data), quiet)
        self.assertEqual(writes, [0, 1 << 20])  # Stops at the first differing step.


def upstream_sender():
    """The pinned upstream text from either Mac's private inputs, never executed here."""
    m1 = ROOT / supervisor.PREP / "source" / supervisor.UPSTREAM_SENDER
    if m1.is_file():
        return m1.read_bytes()
    m5 = ROOT / "build/j716c-ram2-upstream-comparison/cc-chainload.tar.gz"
    if m5.is_file():
        with tarfile.open(m5) as archive:
            return archive.extractfile(
                "aura-77e769dc6ed1fd204119fa50f930eb1a56ce7861/proxyclient/tools/chainload.py").read()
    return None


class Rendering(unittest.TestCase):
    def test_pinned_source_renders_to_the_pinned_sender(self):
        source = upstream_sender()
        if source is None:
            self.skipTest("pinned upstream sender not on this machine")
        rendered = ramroot.render(source)
        self.assertEqual(hashlib.sha256(rendered).hexdigest(), supervisor.RENDERED_SHA)
        text = rendered.decode()
        import inspect
        for function in ramroot.COPIED:
            self.assertEqual(text.count(inspect.getsource(function)), 1)
        for needle in ("p.memalign(PAGE_SIZE, packed_size)", "image.extend(b\"\\0\" * 4)"):
            self.assertNotIn(needle, text)
        self.assertEqual(text.count("vector(staged + RAW_ENTRY, bootargs_addr)"), 1)
        # Readback of all three parts precedes the only vector call in the staging function.
        order = [text.index(marker) for marker in (
            "ramroot_compare(iface.readmem, staged, image)", "ramroot_send(iface.writemem",
            "ramroot_compare(iface.readmem, ramroot_tail_addr", "vector(staged + RAW_ENTRY")]
        self.assertEqual(order, sorted(order))
        with self.assertRaisesRegex(ValueError, "Unqualified sender revision"):
            ramroot.render(source + b"\n")

    def test_header_rule_accepts_run_base_stages_only(self):
        """The rendered sender's AURALOAD check: RUN_BASE must be set, and only the three bits
        Aura defines may be (9da61857 Stage 2: 1; 1.0.0b19: 7)."""
        source = upstream_sender()
        if source is None:
            self.skipTest("pinned upstream sender not on this machine")
        text = ramroot.render(source).decode()
        line = next(l for l in text.splitlines() if "(b'AURALOAD', 1, 0)" in l).strip()
        self.assertTrue(line.startswith("if ((") and line.endswith(" or"))
        rule = line[len("if ("):-len(" or")]  # the header clauses; the footprint test follows
        refused = lambda flags: eval(rule, {"magic": b"AURALOAD", "version": 1, "run_base": 0, "flags": flags})
        self.assertEqual({flags: bool(refused(flags)) for flags in (0, 1, 2, 3, 5, 7, 8, 9, 15)},
                         {0: True, 1: False, 2: True, 3: False, 5: False, 7: False, 8: True, 9: True,
                          15: True})

    def test_edit_sites_must_be_unique(self):
        source = upstream_sender()
        if source is None:
            self.skipTest("pinned upstream sender not on this machine")
        doubled = source.replace(b"    p.dc_cvac(staged, packed_size)\n", b"    p.dc_cvac(staged, packed_size)\n" * 2)
        with patch.object(ramroot, "UPSTREAM_SENDER_SHA256", hashlib.sha256(doubled).hexdigest()), \
                self.assertRaisesRegex(ValueError, "edit site"):
            ramroot.render(doubled)


class Filter(unittest.TestCase):
    PROFILE = supervisor.Profile(supervisor.Payload("kit", 5000, "c" * 64),
                                 supervisor.Payload("base", 123456, "b" * 64), 4000)
    GOOD = (["aura base: 0x10004000000",
             "T6050 staging: raw [0x10050000000, 0x100f8000000), BootArgs 0x100f8004000, run_base 0x10004010000",
             "USB1 RAM root head verified: 4000 bytes " + "a" * 64]
            + [f"USB1 RAM root base: {n}%" for n in range(10, 101, 10)]
            + ["USB1 RAM root base verified: 123456 bytes " + "b" * 64,
               "USB1 RAM root tail verified: 1004 bytes " + "d" * 64,
               "Vectoring to 0x10050000800; no next-stage proxy request will be sent"])
    EVENTS = (["PROXY_SETUP_REACHED", "BOARD_AND_STAGING_GUARDS_PASSED", "HEAD_READBACK_VERIFIED"]
              + [f"BASE_{n}_PERCENT" for n in range(10, 101, 10)]
              + ["BASE_READBACK_VERIFIED", "TAIL_READBACK_VERIFIED", "VECTOR_CALL_ENTERED"])

    def run_lines(self, lines):
        events = []
        output = supervisor.EventFilter(events.append, self.PROFILE)
        for line in lines:
            output.write(line + "\n")
        return events, output

    def test_complete_ordered_stream(self):
        events, output = self.run_lines(self.GOOD)
        self.assertEqual(events, self.EVENTS)
        self.assertEqual(output.step, 4)

    def test_identifiers_and_overlong_lines_are_dropped(self):
        events, _ = self.run_lines(["serial=PRIVATE_SENTINEL /dev/cu.usbmodemPRIVATE", "x" * 10000 + self.GOOD[2]])
        self.assertEqual(events, [])

    def test_vector_needs_all_three_readbacks_in_order(self):
        for missing in (2, 8, 13, 14):
            events, output = self.run_lines(self.GOOD[:missing] + self.GOOD[missing + 1:])
            with self.subTest(missing=missing):
                self.assertNotIn("VECTOR_CALL_ENTERED", events)
                self.assertLess(output.step, 4)
        wrong = list(self.GOOD)
        wrong[13] = "USB1 RAM root base verified: 123456 bytes " + "e" * 64
        self.assertNotIn("VECTOR_CALL_ENTERED", self.run_lines(wrong)[0])
        wrong = list(self.GOOD)
        wrong[2] = "USB1 RAM root head verified: 4001 bytes " + "a" * 64
        self.assertNotIn("HEAD_READBACK_VERIFIED", self.run_lines(wrong)[0])
        wrong = list(self.GOOD)
        wrong[14] = "USB1 RAM root tail verified: 1000 bytes " + "d" * 64
        self.assertNotIn("VECTOR_CALL_ENTERED", self.run_lines(wrong)[0])
        self.assertEqual(self.run_lines(self.GOOD + self.GOOD[-1:])[0], self.EVENTS)


class OneShot(unittest.TestCase):
    def test_receipt_is_spent_once(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "spent"
            result = supervisor.supervise([sys.executable, "-I", "-c", "raise SystemExit(7)"], path, 5)
            self.assertEqual((result["status"], result["child_exit"], result["retry_allowed"]),
                             ("CHILD_EXITED", 7, False))
            with self.assertRaises(FileExistsError):
                supervisor.supervise([sys.executable, "-c", "pass"], path, 5)

    def test_deadline_kills_the_whole_group(self):
        with tempfile.TemporaryDirectory() as base:
            late = Path(base) / "must-not-exist"
            payload = "import time,pathlib; time.sleep(0.6); pathlib.Path(%r).write_text('bad')" % str(late)
            parent = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-I','-c',%r]); time.sleep(5)" % payload
            result = supervisor.supervise([sys.executable, "-I", "-c", parent], Path(base) / "spent", 0.15)
            self.assertEqual(result["status"], "DEADLINE_KILLED")
            time.sleep(0.7)
            self.assertFalse(late.exists())

    def test_child_output_is_not_recorded(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "spent"
            supervisor.supervise([sys.executable, "-I", "-c", "print('PRIVATE_SENTINEL')"], path, 5)
            self.assertNotIn("PRIVATE_SENTINEL", "".join(p.read_text() for p in path.iterdir() if p.is_file()))

    def test_payloads_are_bound_by_size_and_digest(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "f").write_bytes(b"x" * (3 << 20))
            good = supervisor.Payload("f", 3 << 20, hashlib.sha256(b"x" * (3 << 20)).hexdigest())
            self.assertEqual(supervisor.verify_payload(root, good), root / "f")
            for bad in (good._replace(size=1), good._replace(sha256="0" * 64)):
                with self.assertRaisesRegex(ValueError, "Payload mismatch"):
                    supervisor.verify_payload(root, bad)
            (root / "link").symlink_to(root / "f")
            with self.assertRaises(ValueError):
                supervisor.verify_payload(root, good._replace(path="link"))

    def test_default_mode_never_arms(self):
        with patch.object(sys, "argv", ["supervisor", "--host-tools-root", "."]), \
                patch.object(supervisor, "check") as check, patch.object(supervisor, "supervise") as launch, \
                patch("builtins.print") as printed:
            self.assertEqual(supervisor.main(), 0)
            check.assert_called_once()
            launch.assert_not_called()
            receipt = json.loads(printed.call_args.args[0])
            self.assertEqual((receipt["port_opened"], receipt["usb_discovery"]), (False, False))
        for seconds in ("299", "3601"):
            with patch.object(sys, "argv", ["supervisor", "--host-tools-root", ".", "--deadline-seconds", seconds]), \
                    patch.object(supervisor, "check"), patch("sys.stderr"), self.assertRaises(SystemExit):
                supervisor.main()


class Profiles(unittest.TestCase):
    def test_profiles_share_the_base_root_and_differ_in_the_kit(self):
        self.assertEqual(sorted(supervisor.PROFILES),
                         ["desktop", "desktop-v8", "desktop-v9", "desktop-wfi", "framebuffer", "framebuffer-v8",
                          "framebuffer-v9", "ssd-install-v9"])
        self.assertIs(supervisor.OMARCHY, supervisor.PROFILES["desktop"])
        kits = [profile.kit for profile in supervisor.PROFILES.values()]
        self.assertEqual(len({kit.path for kit in kits}), 8)
        self.assertEqual(len({kit.sha256 for kit in kits}), 8)
        # The WFI kit is the desktop kit with one more boot argument: same head, 16 bytes longer.
        desktop, wfi = supervisor.PROFILES["desktop"], supervisor.PROFILES["desktop-wfi"]
        self.assertEqual(wfi.head_bytes, desktop.head_bytes)
        self.assertEqual(wfi.kit.size - desktop.kit.size, len(" j716c.wfi=probe"))
        # The two v8 kits differ only in Stage 2's display row: same length, same head.
        v8, fb8 = supervisor.PROFILES["desktop-v8"], supervisor.PROFILES["framebuffer-v8"]
        self.assertEqual((v8.kit.size, v8.head_bytes), (fb8.kit.size, fb8.head_bytes))
        # So do the two v9 kits, which run on their own base root.
        v9, fb9 = supervisor.PROFILES["desktop-v9"], supervisor.PROFILES["framebuffer-v9"]
        self.assertEqual((v9.kit.size, v9.head_bytes), (fb9.kit.size, fb9.head_bytes))
        # The SSD install kit's tree only drops the SSD controller's status property (24 bytes).
        ssd = supervisor.PROFILES["ssd-install-v9"]
        self.assertEqual(v9.head_bytes - ssd.head_bytes, 24)
        self.assertEqual(len({supervisor.BASE, supervisor.BASE_V8, supervisor.BASE_V9}), 3)
        for name, profile in supervisor.PROFILES.items():
            expected = (supervisor.BASE_V9 if name.endswith("-v9") else
                        supervisor.BASE_V8 if name.endswith("-v8") else supervisor.BASE)
            self.assertIs(profile.base, expected)
            self.assertRegex(profile.kit.sha256, "^[0-9a-f]{64}$")
            self.assertNotEqual(profile.kit.sha256, "0" * 64)
            self.assertTrue(0 < profile.head_bytes < profile.kit.size < 1 << 28)
            self.assertTrue(profile.kit.path.startswith("build/usb1-omarchy-m1/"))

    def test_pinned_kits_parse_to_their_pinned_layout(self):
        # M1 keeps the kits where the profile says; M5 keeps them where the builder wrote them.
        places = {"desktop": ("build/usb1-omarchy-m1/omarchy-kit-v7.bin", "build/usb1-omarchy-kit-v7/omarchy-kit.bin"),
                  "desktop-wfi": ("build/usb1-omarchy-m1/omarchy-kit-v7-wfi.bin",
                                  "build/usb1-omarchy-kit-v7-wfi/omarchy-kit.bin"),
                  "framebuffer": ("build/usb1-omarchy-m1/omarchy-kit-v7-framebuffer.bin",
                                  "build/usb1-omarchy-kit-v7-framebuffer/omarchy-kit.bin"),
                  "desktop-v8": ("build/usb1-omarchy-m1/omarchy-kit-v8.bin", "build/usb1-omarchy-kit-v8/omarchy-kit.bin"),
                  "framebuffer-v8": ("build/usb1-omarchy-m1/omarchy-kit-v8-framebuffer.bin",
                                     "build/usb1-omarchy-kit-v8-framebuffer/omarchy-kit.bin"),
                  "desktop-v9": ("build/usb1-omarchy-m1/omarchy-kit-v9.bin", "build/usb1-omarchy-kit-v9/omarchy-kit.bin"),
                  "framebuffer-v9": ("build/usb1-omarchy-m1/omarchy-kit-v9-framebuffer.bin",
                                     "build/usb1-omarchy-kit-v9-framebuffer/omarchy-kit.bin"),
                  "ssd-install-v9": ("build/usb1-omarchy-m1/omarchy-kit-v9-ssd.bin",
                                     "build/usb1-omarchy-kit-v9-ssd/omarchy-kit.bin")}
        last_word = {"desktop": b"arm64.nomte", "desktop-wfi": b"j716c.wfi=probe", "framebuffer": b"arm64.nomte",
                     "desktop-v8": b"arm64.nomte", "framebuffer-v8": b"arm64.nomte",
                     "desktop-v9": b"arm64.nomte", "framebuffer-v9": b"arm64.nomte", "ssd-install-v9": b"arm64.nomte"}
        checked = 0
        for name, profile in supervisor.PROFILES.items():
            for place in places[name]:
                path = ROOT / place
                if not path.is_file():
                    continue
                kit = path.read_bytes()
                self.assertEqual((len(kit), hashlib.sha256(kit).hexdigest()), (profile.kit.size, profile.kit.sha256))
                head_bytes, initramfs_bytes = ramroot.ramroot_layout(kit, profile.base.size)
                self.assertEqual(head_bytes, profile.head_bytes)
                self.assertLess(initramfs_bytes, 1 << 32)  # Stage 2 reads the record length as 32 bits
                self.assertEqual(kit[head_bytes + initramfs_bytes - profile.base.size:].split(b"\n")[0].split(b" ")[-1],
                                 last_word[name])
                checked += 1
        if not checked:
            self.skipTest("private kits not on this machine")

    def test_profile_reaches_the_receipt_and_the_child(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "spent"
            supervisor.supervise([sys.executable, "-I", "-c", "pass"], path, 5, profile="framebuffer")
            self.assertEqual(json.loads((path / "consumed.json").read_text())["profile"], "framebuffer")
        with tempfile.TemporaryDirectory() as base, \
                patch.object(supervisor, "HERE", Path(base).resolve() / "tools" / "m1n1-client"), \
                patch.object(sys, "argv", ["supervisor", "--host-tools-root", ".", "--arm", "--profile",
                                           "framebuffer", "--run-dir", str(Path(base).resolve() / "build" / "run")]), \
                patch.object(supervisor, "check") as check, patch("builtins.print"), \
                patch.object(supervisor, "supervise", return_value={"status": "CHILD_EXITED", "child_exit": 0}) as launch:
            self.assertEqual(supervisor.main(), 0)
            self.assertIs(check.call_args.args[2], supervisor.PROFILES["framebuffer"])
            argv = launch.call_args.args[0]
            self.assertEqual(argv[argv.index("--profile") + 1], "framebuffer")
            self.assertEqual(launch.call_args.kwargs["profile"], "framebuffer")
        with patch.object(sys, "argv", ["supervisor", "--host-tools-root", ".", "--profile", "other"]), \
                patch("sys.stderr"), self.assertRaises(SystemExit):
            supervisor.main()


class SsdBoot(unittest.TestCase):
    """Step 5b: one plain image, the EFI partition's Stage 2 file, bound by structure."""
    ESP = "0b1c2d3e-4f50-4a6b-8c9d-aeb0c1d2e3f4"   # made up for the tests
    ROOTP = "1a2b3c4d-5e6f-4071-8293-a4b5c6d7e8f9"

    def boot(self, stage2):
        real = supervisor.SSD_BOOT["ssd-boot-v9"]
        return real._replace(path="image", stage2_bytes=len(stage2), stage2_sha256=hashlib.sha256(stage2).hexdigest())

    def lines(self, esp=None, root=None, bootargs=None):
        boot = supervisor.SSD_BOOT["ssd-boot-v9"]
        return (f"boot={esp or self.ESP};aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz\n"
                f"chosen.bootargs={bootargs or boot.bootargs} root=PARTUUID={root or self.ROOTP} "
                "rootflags=subvol=@,noatime,compress=zstd\n").encode()

    def check(self, data, stage2=b"\x00STAGE2" * 100):
        with tempfile.TemporaryDirectory() as base:
            (Path(base) / "image").write_bytes(data)
            return supervisor.verify_ssd_image(Path(base), self.boot(stage2))

    def test_the_stage2_file_with_its_two_lines_passes(self):
        stage2 = b"\x00STAGE2" * 100
        self.assertEqual(self.check(stage2 + self.lines()).name, "image")

    def test_anything_else_is_refused(self):
        stage2 = b"\x00STAGE2" * 100
        good = stage2 + self.lines()
        bad = {
            "another Stage 2": b"\x01" + good[1:],
            "a terminator": good + bytes(4),
            "an extra line": good + b"chosen.extra=1\n",
            "no final newline": good[:-1],
            "an uppercase ID": stage2 + self.lines(esp=self.ESP.upper()),
            "the same ID twice": stage2 + self.lines(root=self.ESP),
            "other boot arguments": stage2 + self.lines(bootargs="console=tty0 rw"),
            "another folder": good.replace(b"aurora/v9/Image.gz", b"aurora/v8/Image.gz"),
            "a file too long": good + b"x" * 2000,
            "nothing after Stage 2": stage2,
        }
        for name, data in bad.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "SSD boot image"):
                self.check(data, stage2)
        with tempfile.TemporaryDirectory() as base:
            (Path(base) / "real").write_bytes(good)
            (Path(base) / "image").symlink_to(Path(base) / "real")
            with self.assertRaisesRegex(ValueError, "missing"):
                supervisor.verify_ssd_image(Path(base), self.boot(stage2))

    def test_pins_match_kit_v9_and_the_installer_writes_what_the_sender_accepts(self):
        kit = load_tool("usb1_omarchy_build_kit_5b", ROOT / "tools/usb1-omarchy/build_kit.py")
        boot = supervisor.SSD_BOOT["ssd-boot-v9"]
        _, size, digest = kit.V8_STAGE2["accelerated"]
        self.assertEqual((boot.stage2_bytes, boot.stage2_sha256), (size, digest))
        self.assertEqual(boot.bootargs, kit.command_line((), "v9"))
        self.assertEqual(boot.label, kit.SSD_LABEL)
        self.assertTrue(boot.path.startswith("build/usb1-omarchy-m1/") and boot.path.endswith(".PRIVATE.bin"))
        installer = load_tool("ilinux_ssd_install_5b", ROOT / "tools/usb1-omarchy/ssd/ilinux-ssd-install")
        stage2 = b"\x00STAGE2" * 100
        manifest = {"label": kit.SSD_LABEL, "stage2": "stage2.bin", "kernel": kit.SSD_KERNEL, "tree": kit.SSD_TREE,
                    "bootargs": kit.command_line((), "v9")}
        with tempfile.TemporaryDirectory() as base:
            (Path(base) / "stage2.bin").write_bytes(stage2)
            with patch.object(installer, "PAYLOAD", Path(base)):
                written = installer.stage2(manifest, self.ESP, self.ROOTP)
        self.assertEqual(self.check(written, stage2).name, "image")

    def test_the_rendered_sender_reads_the_image_back_before_the_vector(self):
        source = upstream_sender()
        if source is None:
            self.skipTest("pinned upstream sender not on this machine")
        rendered = ramroot.render_ssd_boot(source)
        self.assertEqual(hashlib.sha256(rendered).hexdigest(), supervisor.RENDERED_SSD_BOOT_SHA)
        self.assertEqual(hashlib.sha256(ramroot.render(source)).hexdigest(), supervisor.RENDERED_SHA)
        text = rendered.decode()
        order = [text.index(marker) for marker in (
            "u.compressed_writemem(staged, image, True)", "ramroot_compare(iface.readmem, staged, image)",
            "USB1 SSD boot image verified", "vector(staged + RAW_ENTRY")]
        self.assertEqual(order, sorted(order))
        self.assertIn('image.extend(b"\\0" * 4)', text)  # the zero word that ends the payload list
        self.assertNotIn("--ramroot-base", text)
        self.assertIn("(b'AURALOAD', 1, 0) or not flags & 1 or flags & ~7", text)

    def test_filter_needs_the_readback_then_the_vector(self):
        good = ["aura base: 0x10004000000",
                "T6050 staging: raw [0x10050000000, 0x10050400000), BootArgs 0x10050404000, run_base 0x10004010000",
                "USB1 SSD boot image verified: 3899701 bytes " + "a" * 64,
                "Vectoring to 0x10050000800; no next-stage proxy request will be sent"]

        def run(lines):
            events = []
            capture = supervisor.SsdBootFilter(events.append, 3899697)
            for line in lines:
                capture.write(line + "\n")
            return events, capture.step
        self.assertEqual(run(good), (["PROXY_SETUP_REACHED", "BOARD_AND_STAGING_GUARDS_PASSED",
                                      "IMAGE_READBACK_VERIFIED", "VECTOR_CALL_ENTERED"], 2))
        self.assertEqual(run(good[:2] + good[3:])[1], 0)
        wrong = list(good)
        wrong[2] = "USB1 SSD boot image verified: 3899697 bytes " + "a" * 64
        self.assertEqual(run(wrong)[1], 0)

    def test_the_profile_is_offered_and_its_check_prints_no_identifiers(self):
        with tempfile.TemporaryDirectory() as base:
            image = Path(base) / "image"
            image.write_bytes(b"x" * 3899697)
            with patch.object(sys, "argv", ["supervisor", "--host-tools-root", ".", "--profile", "ssd-boot-v9"]), \
                    patch.object(supervisor, "check_ssd_boot", return_value=(None, None, image, None)) as checked, \
                    patch.object(supervisor, "check") as kit_check, patch("builtins.print") as printed:
                self.assertEqual(supervisor.main(), 0)
            self.assertIs(checked.call_args.args[2], supervisor.SSD_BOOT["ssd-boot-v9"])
            kit_check.assert_not_called()
            receipt = json.loads(printed.call_args.args[0])
            self.assertEqual((receipt["profile"], receipt["image_bytes"], receipt["port_opened"]),
                             ("ssd-boot-v9", 3899697, False))
            self.assertNotIn("PARTUUID", printed.call_args.args[0])


def load_tool(name, path):
    import importlib.machinery
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main(verbosity=2)
