#!/usr/bin/python3
"""Fixture tests for the offline xHCI packaging and NVMe FUA source checks (CPU only, no device access).

    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/test_offline.py [-v]

Module trees, initramfs images (newc cpio, raw/gzip/zstd/xz) and NVMe driver sources are synthesised
under this directory and removed afterwards. The tools run in-process under an audit hook: any write,
subprocess, socket or /dev access while they run fails the test, and so does any input path in their
output. RealInputTests reads the installed 58/79 module trees and the 58 source tree when present
(read-only) and skips otherwise; the staged initramfs is not read here (8 MB, see README).
"""
import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import lzma
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
TESTS = os.path.dirname(os.path.abspath(__file__))
IO = os.path.dirname(TESTS)
SUMMIT = os.path.dirname(os.path.dirname(IO))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


probe = load("io_probe_offline", os.path.join(IO, "probe.py"))
xhci = load("io_xhci_under_test", os.path.join(IO, "tools", "xhci_packaging.py"))
fua = load("io_fua_under_test", os.path.join(IO, "tools", "fua_source.py"))
PLANTED = "planted-user"

# ----------------------------------------------------------------------------- audit
EVENTS, RECORDING = [], [False]
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
WATCH = ("open", "os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.truncate", "os.chmod", "subprocess.Popen",
         "socket.connect", "socket.bind", "shutil.rmtree", "os.symlink", "os.link", "os.system", "os.exec")


def hook(event, args):
    if RECORDING[0] and event in WATCH:
        EVENTS.append((event, args))


sys.addaudithook(hook)


def run_tool(tool, argv):
    """(exit code, parsed output, raw output, forbidden events) of one in-process tool run."""
    out = io.StringIO()
    EVENTS.clear()
    RECORDING[0] = True
    try:
        with contextlib.redirect_stdout(out):
            code = tool.main(argv)
    finally:
        RECORDING[0] = False
    bad = []
    for ev, args in EVENTS:
        if ev == "open":
            path, mode, flags = args
            if (isinstance(mode, str) and re.search(r"[wax+]", mode)) or (isinstance(flags, int) and flags & WRITE_FLAGS):
                bad.append((ev, path))
            elif isinstance(path, str) and path.startswith("/dev"):
                bad.append((ev, path))
        else:
            bad.append((ev, args[0] if args else None))
    text = out.getvalue()
    return code, json.loads(text), text, bad


def statuses(doc):
    return {c["id"]: c["status"] for c in doc["checks"]}


def failing(doc):
    return {c["id"] for c in doc["checks"] if c["status"] != "pass"}


def value(doc, cid):
    return next(c["value"] for c in doc["checks"] if c["id"] == cid)


class AuditedCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix=".offline-", dir=TESTS)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def assert_clean(self, text, bad):
        self.assertEqual(bad, [], "a tool wrote, spawned, connected or touched /dev")
        self.assertNotIn(PLANTED, text, "input path leaked into the output")
        self.assertNotIn(self.tmp, text)


# ----------------------------------------------------------------------------- module trees and images
def elf(build_id=None, note_type=3):
    """A minimal little-endian ELF64 relocatable file with one SHT_NOTE section."""
    note = b"" if build_id is None else struct.pack("<III", 4, 20, note_type) + b"GNU\0" + bytes.fromhex(build_id)
    shoff = 64 + len(note) + (-len(note)) % 8
    ehdr = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\0" * 8 + struct.pack(
        "<HHIQQQIHHHHHH", 1, 183, 1, 0, 0, shoff, 0, 64, 0, 0, 64, 2, 0)
    body = note + b"\0" * ((-len(note)) % 8)
    shdrs = b"\0" * 64 + struct.pack("<IIQQQQIIQQ", 0, 7, 2, 0, 64, len(note), 0, 0, 4, 0)
    return ehdr + body + shdrs


PATHS = {
    "dwc3_apple": "kernel/drivers/usb/dwc3/dwc3-apple.ko", "dwc3": "kernel/drivers/usb/dwc3/dwc3.ko",
    "phy_apple_atc": "kernel/drivers/phy/apple/phy-apple-atc.ko",
    "phy_apple_t6040_usb2": "kernel/drivers/phy/apple/phy-apple-t6040-usb2.ko",
    "typec": "kernel/drivers/usb/typec/typec.ko", "udc_core": "kernel/drivers/usb/gadget/udc/udc-core.ko",
    "xhci_plat_hcd": "kernel/drivers/usb/host/xhci-plat-hcd.ko", "xhci_hcd": "kernel/drivers/usb/host/xhci-hcd.ko",
    "xhci_pci": "kernel/drivers/usb/host/xhci-pci.ko", "nvme_apple": "kernel/drivers/nvme/host/nvme-apple.ko",
    "btrfs": "kernel/fs/btrfs/btrfs.ko",
}
COMPRESS = {".ko": lambda b: b, ".ko.gz": gzip.compress, ".ko.xz": lzma.compress}
try:
    from compression import zstd
    COMPRESS[".ko.zst"] = zstd.compress
except ImportError:
    zstd = None


class Modules:
    """The xHCI-relevant part of /usr/lib/modules/<release> for one build, as data, written on demand."""

    def __init__(self, build):
        self.build = build
        self.release = {b: r for r, b in probe.RELEASES.items()}[build]
        modular = build == "79"
        self.dep = {"dwc3_apple": ["phy_apple_t6040_usb2", "phy_apple_atc", "dwc3", "udc_core", "typec"],
                    "dwc3": ["udc_core"], "phy_apple_atc": ["typec"], "phy_apple_t6040_usb2": [], "typec": [],
                    "udc_core": [], "xhci_plat_hcd": ["xhci_hcd"] if modular else [], "nvme_apple": [], "btrfs": []}
        if modular:
            self.dep.update(xhci_hcd=[], xhci_pci=["xhci_hcd"])
        self.builtin = [] if modular else ["xhci_hcd", "xhci_pci"]
        self.softdep = ["softdep dwc3_apple pre: xhci_plat_hcd"]
        self.alias = ["alias of:N*T*Cgeneric-xhci xhci_plat_hcd", "alias platform:xhci-hcd xhci_plat_hcd"]
        self.config = dict(xhci.CONFIG_EXPECT[build])
        pins = probe.MODULE_IDS[build]
        self.ids = {m: pins.get(m) or hashlib.sha1(m.encode()).hexdigest() for m in PATHS}
        self.blobs = {}  # module -> raw bytes overriding the ELF
        self.suffix = ".ko"
        self.missing = set()

    def path(self, m):
        return PATHS[m][:-3] + self.suffix

    def files(self, metadata=True, only=None):
        out = {}
        if metadata:
            out["modules.dep"] = "".join(f"{self.path(m)}: {' '.join(self.path(d) for d in deps)}".rstrip() + "\n"
                                         for m, deps in self.dep.items())
            out["modules.builtin"] = "".join(PATHS[m] + "\n" for m in self.builtin)
            out["modules.softdep"] = "# Soft dependencies extracted from modules themselves.\n" + \
                "".join(s + "\n" for s in self.softdep)
            out["modules.alias"] = "# Aliases extracted from modules themselves.\n" + "".join(a + "\n" for a in self.alias)
        for m in self.dep:
            if m in self.missing or (only is not None and m not in only):
                continue
            raw = self.blobs.get(m, elf(self.ids[m]))
            out[self.path(m)] = COMPRESS[self.suffix](raw)
        return out

    def write(self, parent):
        root = os.path.join(parent, PLANTED, "modules", self.release)
        for rel, data in self.files().items():
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data.encode() if isinstance(data, str) else data)
        if self.config is not None:
            with open(os.path.join(root, "config"), "w") as f:
                f.write("".join(f"{k}={v}\n" if v != "n" else f"# {k} is not set\n" for k, v in self.config.items()))
        return root


def newc(entries):
    """A newc cpio archive of (name, mode, data) entries, trailer included, padded to 512 bytes."""
    out = bytearray()
    for ino, (name, mode, data) in enumerate(list(entries) + [("TRAILER!!!", 0, b"")], 1):
        name_b = name.encode() + b"\0"
        fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name_b), 0)
        out += b"070701" + b"".join(b"%08X" % v for v in fields) + name_b
        out += b"\0" * ((-len(out)) % 4) + data
        out += b"\0" * ((-len(out)) % 4)
    return bytes(out + b"\0" * ((-len(out)) % 512))


def image_entries(mods, metadata=True, only=None, prefix="usr/lib/modules"):
    entries = [("init", 0o100755, b"#!/usr/bin/bash\nexec switch_root /new_root /sbin/init\n"),
               ("usr", 0o040755, b""), (f"{prefix}/{mods.release}", 0o040755, b"")]
    for rel, data in sorted(mods.files(metadata, only).items()):
        entries.append((f"{prefix}/{mods.release}/{rel}", 0o100644, data.encode() if isinstance(data, str) else data))
    return entries


def compress_image(raw, fmt):
    return {"raw": lambda b: b, "gzip": gzip.compress, "xz": lzma.compress,
            "zstd": (zstd.compress if zstd else None)}[fmt](raw)


# ----------------------------------------------------------------------------- xHCI tests
class XhciTests(AuditedCase):
    def run_xhci(self, mods, build=None, image=None):
        root = mods.write(self.tmp)
        argv = ["--build", build or mods.build, root]
        if image is not None:
            ipath = os.path.join(self.tmp, PLANTED, "initramfs.img")
            with open(ipath, "wb") as f:
                f.write(image)
            argv += ["--initramfs", ipath]
        code, doc, text, bad = run_tool(xhci, argv)
        self.assert_clean(text, bad)
        return code, doc

    def test_contract(self):
        for b in ("58", "79"):
            for m, state in probe.XHCI_EXPECT[b].items():
                self.assertEqual(xhci.PACKAGING[b][m], state, f"{b} {m} disagrees with probe.XHCI_EXPECT")
            self.assertEqual({m for m in xhci.XHCI if m in probe.MODULE_IDS[b]},
                             {m for m in xhci.XHCI if xhci.PACKAGING[b][m] == "module"})

    def test_clean_trees(self):
        for b in ("58", "79"):
            with self.subTest(build=b):
                code, doc = self.run_xhci(Modules(b))
                self.assertEqual((code, doc["verdict"]), (0, "pass"), json.dumps(doc["checks"])[:2000])
                self.assertEqual([c["id"] for c in doc["checks"]], list(xhci.CHECK_IDS))
                ids = value(doc, "xhci.build_ids")
                self.assertEqual(set(ids["verified"]), {m for m in PATHS if m in probe.MODULE_IDS[b]} -
                                 {"nvme_apple", "btrfs"})
                self.assertEqual(value(doc, "xhci.dep"), {"58": {"xhci_plat_hcd": []},
                                                          "79": {"xhci_plat_hcd": ["xhci_hcd"],
                                                                 "xhci_pci": ["xhci_hcd"]}}[b])
                self.assertEqual("xhci_hcd" in value(doc, "xhci.closure")["modules"], b == "79")

    def test_compressed_modules(self):
        for suffix in sorted(COMPRESS):
            with self.subTest(suffix=suffix):
                m = Modules("79")
                m.suffix = suffix
                code, doc = self.run_xhci(m)
                self.assertEqual(code, 0, json.dumps(value(doc, "xhci.build_ids")) if doc["checks"] else doc)
                shutil.rmtree(os.path.join(self.tmp, PLANTED))

    def regressions(self):
        def builtin_core(m):  # 79 tree that went back to a built-in xhci_hcd
            m.config["CONFIG_USB_XHCI_HCD"] = "y"
            del m.dep["xhci_hcd"]
            m.builtin.append("xhci_hcd")
            m.dep["xhci_plat_hcd"] = []
            m.dep["xhci_pci"] = []

        def drop_pci(m):
            del m.dep["xhci_pci"]

        return [
            ("79 checked as 58", "79", lambda m: None, "58",
             {"xhci.release", "xhci.config", "xhci.packaging", "xhci.dep", "xhci.build_ids"}),
            ("58 checked as 79", "58", lambda m: None, "79",
             {"xhci.release", "xhci.config", "xhci.packaging", "xhci.dep", "xhci.closure", "xhci.build_ids"}),
            ("79 xhci_hcd built in again", "79", builtin_core, None,
             {"xhci.config", "xhci.packaging", "xhci.dep", "xhci.closure", "xhci.build_ids"}),
            ("79 xhci_hcd both built in and module", "79", lambda m: m.builtin.append("xhci_hcd"), None,
             {"xhci.packaging"}),
            ("79 config says y", "79", lambda m: m.config.__setitem__("CONFIG_USB_XHCI_HCD", "y"), None,
             {"xhci.config"}),
            ("79 dwc3_apple not set", "79", lambda m: m.config.__setitem__("CONFIG_USB_DWC3_APPLE", "n"), None,
             {"xhci.config"}),
            ("config missing", "79", lambda m: setattr(m, "config", None), None, {"xhci.config"}),
            ("79 plat lost its xhci_hcd dependency", "79", lambda m: m.dep.__setitem__("xhci_plat_hcd", []), None,
             {"xhci.dep", "xhci.closure"}),
            ("79 pci lost its xhci_hcd dependency", "79", lambda m: m.dep.__setitem__("xhci_pci", []), None,
             {"xhci.dep"}),
            ("58 plat depends on a built-in", "58", lambda m: m.dep.__setitem__("xhci_plat_hcd", ["xhci_hcd"]), None,
             {"xhci.dep"}),
            ("79 xhci_pci not packaged", "79", drop_pci, None, {"xhci.packaging", "xhci.build_ids"}),
            ("softdep gone", "79", lambda m: setattr(m, "softdep", []), None, {"xhci.softdep", "xhci.closure"}),
            ("softdep turned post", "79", lambda m: setattr(m, "softdep", ["softdep dwc3_apple post: xhci_plat_hcd"]),
             None, {"xhci.softdep"}),
            ("softdep moved to dwc3 (closure still reaches it)", "58",
             lambda m: setattr(m, "softdep", ["softdep dwc3 pre: xhci_plat_hcd"]), None, {"xhci.softdep"}),
            ("softdep names a ghost", "79",
             lambda m: setattr(m, "softdep", ["softdep dwc3_apple pre: xhci_plat_hcd ghost_hcd"]), None,
             {"xhci.closure"}),
            ("platform alias gone", "79", lambda m: m.alias.remove("alias platform:xhci-hcd xhci_plat_hcd"), None,
             {"xhci.alias"}),
            ("platform alias to another driver", "58",
             lambda m: m.alias.__setitem__(1, "alias platform:xhci-hcd ehci_platform"), None, {"xhci.alias"}),
            ("79 xhci-hcd.ko file missing", "79", lambda m: m.missing.add("xhci_hcd"), None,
             {"xhci.closure", "xhci.build_ids"}),
            ("typec.ko file missing", "58", lambda m: m.missing.add("typec"), None, {"xhci.closure", "xhci.build_ids"}),
            ("79 xhci_hcd from another build", "79",
             lambda m: m.ids.__setitem__("xhci_hcd", "b91c572932dec2fe0f866f37bfdbac9cd9248947"), None,
             {"xhci.build_ids"}),
            ("58 plat carries the 79 build-id", "58",
             lambda m: m.ids.__setitem__("xhci_plat_hcd", probe.MODULE_IDS["79"]["xhci_plat_hcd"]), None,
             {"xhci.build_ids"}),
            ("79 xhci_pci without a build-id note", "79", lambda m: m.blobs.__setitem__("xhci_pci", elf(None)), None,
             {"xhci.build_ids"}),
            ("79 xhci_hcd with a non-GNU note", "79",
             lambda m: m.blobs.__setitem__("xhci_hcd", elf(m.ids["xhci_hcd"], note_type=1)), None, {"xhci.build_ids"}),
            ("79 xhci_hcd not an ELF file", "79", lambda m: m.blobs.__setitem__("xhci_hcd", b"\x7fELF" + b"\xff" * 40),
             None, {"xhci.build_ids"}),
            ("79 truncated dwc3_apple", "79", lambda m: m.blobs.__setitem__("dwc3_apple", elf(m.ids["dwc3_apple"])[:80]),
             None, {"xhci.build_ids"}),
        ]

    def test_regressions(self):
        for name, build, mutate, check_as, want in self.regressions():
            with self.subTest(name):
                m = Modules(build)
                mutate(m)
                code, doc = self.run_xhci(m, check_as)
                self.assertEqual(failing(doc), want, json.dumps(doc["checks"])[:3000])
                self.assertEqual(code, 1)
                self.assertEqual([c["id"] for c in doc["checks"]], list(xhci.CHECK_IDS))
                shutil.rmtree(os.path.join(self.tmp, PLANTED))

    def test_unavailable(self):
        m = Modules("79")
        root = m.write(self.tmp)
        os.unlink(os.path.join(root, "modules.dep"))
        code, doc, text, bad = run_tool(xhci, ["--build", "79", root])
        self.assert_clean(text, bad)
        self.assertEqual((code, doc["verdict"], doc["checks"]), (2, "unavailable", []))
        code, doc, text, bad = run_tool(xhci, ["--build", "79", os.path.join(self.tmp, PLANTED, "nowhere")])
        self.assertEqual((code, doc["unavailable"]), (2, ["modules.dep unreadable"]))

    # ------------------------------------------------------------------- initramfs
    def run_image(self, image, build="79", mods=None):
        code, doc = self.run_xhci(mods or Modules(build), image=image)
        shutil.rmtree(os.path.join(self.tmp, PLANTED))
        return code, doc

    def test_image_formats(self):
        fmts = ["raw", "gzip", "xz"] + (["zstd"] if zstd else [])
        for fmt in fmts:
            for build in ("58", "79"):
                with self.subTest(fmt=fmt, build=build):
                    code, doc = self.run_image(compress_image(newc(image_entries(Modules(build))), fmt), build)
                    self.assertEqual(code, 0, json.dumps(doc)[:3000])
                    self.assertEqual([c["id"] for c in doc["checks"]], list(xhci.CHECK_IDS + xhci.IMAGE_CHECK_IDS))
                    info = doc["inputs"]["initramfs"]
                    self.assertEqual(info["format"], fmt)
                    self.assertIn("xhci_plat_hcd", value(doc, "initramfs.xhci")["modules"])

    def test_image_members_compressed_and_concatenated(self):
        m = Modules("79")
        m.suffix = ".ko.zst" if zstd else ".ko.xz"
        entries = image_entries(m)
        first, second = newc(entries[:5]), newc(entries[5:])
        code, doc = self.run_image(gzip.compress(first) + gzip.compress(second), mods=Modules("79"))
        self.assertEqual(code, 0, json.dumps(doc)[:3000])

    def test_minimal_image_without_usb(self):
        """The staged eye79 image: a hand-written init, five modules, no modules.* metadata."""
        m = Modules("79")
        img = gzip.compress(newc(image_entries(m, metadata=False, only={"nvme_apple", "btrfs"})))
        code, doc = self.run_image(img)
        self.assertEqual(code, 0, json.dumps(doc)[:3000])
        v = value(doc, "initramfs.xhci")
        self.assertEqual((v["metadata"], v["modules"]), ("none", ["btrfs", "nvme_apple"]))
        self.assertEqual(value(doc, "initramfs.build_ids")["verified"], ["btrfs", "nvme_apple"])

    def test_image_regressions(self):
        def stale(m):
            m.ids["nvme_apple"] = probe.MODULE_IDS["58"]["nvme_apple"]

        def two_releases(entries):
            return entries + [("usr/lib/modules/7.3.0-1-58-ARCH/kernel/fs/btrfs/btrfs.ko", 0o100644, elf("00" * 20))]

        cases = [
            ("dwc3_apple without xhci_hcd", lambda m: m.missing.add("xhci_hcd"), None, True, {"initramfs.xhci"}),
            ("dwc3_apple without xhci_plat_hcd", lambda m: (m.missing.add("xhci_plat_hcd"), m.dep.pop("xhci_plat_hcd")),
             None, True, {"initramfs.xhci"}),
            ("dwc3_apple without softdep", lambda m: setattr(m, "softdep", []), None, True, {"initramfs.xhci"}),
            ("dwc3_apple without the alias", lambda m: setattr(m, "alias", []), None, True, {"initramfs.xhci"}),
            ("plat without its dependency", lambda m: m.dep.__setitem__("xhci_plat_hcd", []), None, True,
             {"initramfs.xhci"}),
            ("xhci_hcd built in inside the image", lambda m: m.builtin.append("xhci_hcd"), None, True,
             {"initramfs.xhci"}),
            ("dwc3_apple with no metadata", lambda m: None, None, False, {"initramfs.xhci"}),
            ("stale nvme_apple", stale, None, True, {"initramfs.build_ids"}),
            ("stale xhci_hcd", lambda m: m.ids.__setitem__("xhci_hcd", "11" * 20), None, True, {"initramfs.build_ids"}),
            ("second release", lambda m: None, two_releases, True, {"initramfs.release"}),
        ]
        for name, mutate, edit, metadata, want in cases:
            with self.subTest(name):
                m = Modules("79")
                mutate(m)
                entries = image_entries(m, metadata=metadata)
                code, doc = self.run_image(gzip.compress(newc(edit(entries) if edit else entries)))
                self.assertEqual(failing(doc), want, json.dumps(doc["checks"])[:3000])
                self.assertEqual(code, 1)
                if not metadata:
                    self.assertEqual(value(doc, "initramfs.xhci")["metadata"], "no modules.dep in the image")

    def test_image_for_another_build(self):
        code, doc = self.run_image(gzip.compress(newc(image_entries(Modules("58")))), build="79")
        self.assertEqual(failing(doc), {"initramfs.release"})
        self.assertEqual(value(doc, "initramfs.xhci")["metadata"], "none")

    def test_58_image_without_builtin_list(self):
        m = Modules("58")
        entries = [e for e in image_entries(m) if not e[0].endswith("modules.builtin")]
        code, doc = self.run_image(gzip.compress(newc(entries)), build="58")
        self.assertEqual(code, 0, json.dumps(doc["checks"])[:3000])

    def test_hostile_member_names(self):
        m = Modules("79")
        entries = image_entries(m, metadata=False, only={"btrfs"}) + [
            ("../../../etc/" + PLANTED, 0o100644, b"x"), ("/usr/lib/modules/bad name$(id)/x.ko", 0o100644, b"x"),
            ("usr/lib/modules/7.3.0-1-79-ARCH/kernel/x/link.ko", 0o120777, b"/" + PLANTED.encode()),
            ("dev/console", 0o020600, b"")]
        code, doc = self.run_image(gzip.compress(newc(entries)))
        self.assertEqual(failing(doc), {"initramfs.release"})
        self.assertEqual(value(doc, "initramfs.release"), ["7.3.0-1-79-ARCH", "<unprintable>"])

    def test_bad_images(self):
        good = newc(image_entries(Modules("79")))
        cases = {"truncated gzip": gzip.compress(good)[:-200], "truncated archive": gzip.compress(good[:3000]),
                 "not an archive": gzip.compress(b"hello world " * 100), "unknown format": b"BZh91AY&SY" + b"\0" * 64,
                 "empty": b"", "bad header": gzip.compress(b"070701" + b"zz" * 60)}
        for name, img in cases.items():
            with self.subTest(name):
                code, doc = self.run_image(img)
                self.assertEqual((code, doc["verdict"], doc["checks"]), (2, "unavailable", []))
                self.assertTrue(doc["unavailable"][0].startswith("initramfs unreadable ("), doc["unavailable"])

    def test_image_size_cap(self):
        old = xhci.MAX_IMAGE
        xhci.MAX_IMAGE = 4096
        try:
            code, doc = self.run_image(gzip.compress(newc(image_entries(Modules("79")))))
        finally:
            xhci.MAX_IMAGE = old
        self.assertEqual(code, 2)
        self.assertIn("uncompressed", doc["unavailable"][0])


# ----------------------------------------------------------------------------- FUA sources
NVME_H = """\
/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _NVME_H
#define _NVME_H

enum nvme_quirks {
\tNVME_QUIRK_STRIPE_SIZE\t\t\t= (1 << 0),
\tNVME_QUIRK_IDENTIFY_CNS\t\t\t= (1 << 1),
\tNVME_QUIRK_NO_APST\t\t\t= (1 << 4),
\tNVME_QUIRK_NO_DEEPEST_PS\t\t= (1 << 5),
\tNVME_QUIRK_SKIP_CID_GEN\t\t\t= (1 << 17),
\tNVME_QUIRK_ADMIN_PAGE_ALIGN\t\t= (1 << 23),
\tNVME_QUIRK_BROKEN_FUA\t\t\t= (1 << 24),
};

static inline const char *nvme_quirk_name(enum nvme_quirks q)
{
\tswitch (q) {
\tcase NVME_QUIRK_BROKEN_FUA:
\t\treturn "broken_fua: ctrl->quirks &= ~NVME_QUIRK_BROKEN_FUA is never done";
\tdefault:
\t\treturn "unknown";
\t}
}

int nvme_init_ctrl(struct nvme_ctrl *ctrl, struct device *dev,
\t\tconst struct nvme_ctrl_ops *ops, unsigned long quirks);
#endif /* _NVME_H */
"""

CORE_C = """\
// SPDX-License-Identifier: GPL-2.0
#include "nvme.h"

/* Historical note: ctrl->quirks &= ~NVME_QUIRK_BROKEN_FUA; lim.features |= BLK_FEAT_FUA; */
static const struct nvme_core_quirk_entry core_quirks[] = {
\t{
\t\t.vid = 0x144d,
\t\t.quirks = NVME_QUIRK_NO_APST,
\t},
};

static int nvme_update_ns_info_block(struct nvme_ns *ns, struct nvme_ns_info *info)
{
\tstruct queue_limits lim;

\tlim = queue_limits_start_update(ns->disk->queue);
\tif ((ns->ctrl->vwc & NVME_CTRL_VWC_PRESENT) && !info->no_vwc)
\t\tlim.features |= BLK_FEAT_WRITE_CACHE | BLK_FEAT_FUA;
\telse
\t\tlim.features &= ~(BLK_FEAT_WRITE_CACHE | BLK_FEAT_FUA);
\tif (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA)
\t\tlim.features &= ~BLK_FEAT_FUA;

\tif (info->is_rotational)
\t\tlim.features |= BLK_FEAT_ROTATIONAL;
\treturn queue_limits_commit_update(ns->disk->queue, &lim);
}

#if 0
static void nvme_trust_fua(struct nvme_ctrl *ctrl)
{
\tctrl->quirks &= ~NVME_QUIRK_BROKEN_FUA;
}
#endif

static void nvme_init_identify_quirks(struct nvme_ctrl *ctrl, int i)
{
\tctrl->quirks |= core_quirks[i].quirks;
\tif (ctrl->vs >= NVME_VS(1, 3, 0))
\t\tctrl->quirks &= ~NVME_QUIRK_NO_DEEPEST_PS;
}

static int nvme_alloc_ns(struct nvme_ctrl *ctrl, struct nvme_ns_info *info)
{
\tstruct queue_limits lim = { };

\treturn blk_mq_alloc_disk(ctrl->tagset, &lim, NULL) ? 0 : -ENOMEM;
}

int nvme_init_ctrl(struct nvme_ctrl *ctrl, struct device *dev,
\t\tconst struct nvme_ctrl_ops *ops, unsigned long quirks)
{
\tctrl->dev = dev;
\tctrl->ops = ops;
\tctrl->quirks = quirks;
\treturn 0;
}
"""

APPLE_C = """\
// SPDX-License-Identifier: GPL-2.0
#include "nvme.h"
#include "apple-m5-sleep.h"

static const struct apple_nvme_hw apple_nvme_t8103_hw = {
\t.has_lsq_nvmmu = false,
\t.quirks = NVME_QUIRK_NO_APST,
};

static int apple_nvme_probe(struct platform_device *pdev)
{
\tstruct apple_nvme *anv = platform_get_drvdata(pdev);
\tint ret;

\t/*
\t * ANS acknowledges a Write with FUA set while the data is still only in
\t * its volatile cache, so the block layer follows each FUA write with a flush.
\t */
\tret = nvme_init_ctrl(&anv->ctrl, anv->dev, &nvme_ctrl_ops,
\t\t\t     NVME_QUIRK_SKIP_CID_GEN | NVME_QUIRK_IDENTIFY_CNS |
\t\t\t     NVME_QUIRK_ADMIN_PAGE_ALIGN | NVME_QUIRK_BROKEN_FUA |
\t\t\t     anv->hw->quirks);
\tif (ret)
\t\treturn ret;
\treturn 0;
}
"""

SLEEP_H = """\
static bool apple_m5_sleep_flush_ok(struct apple_nvme *anv)
{
\treturn anv->ctrl.quirks & NVME_QUIRK_BROKEN_FUA;
}
"""

SOURCES = {"58": {"nvme.h": NVME_H, "core.c": CORE_C, "apple.c": APPLE_C, "apple-m5-sleep.h": SLEEP_H}}
SOURCES["79"] = dict(SOURCES["58"])
SOURCES["79"]["core.c"] = CORE_C.replace("struct queue_limits lim = { };",
                                         "struct queue_limits lim = { .features = ctrl->ns_features };")
SOURCES["79"]["apple.c"] = APPLE_C.replace("\t.quirks = NVME_QUIRK_NO_APST,\n",
                                           "\t.quirks = NVME_QUIRK_NO_APST,\n"
                                           "\t.ns_features = BLK_FEAT_INLINE_CRYPT_WRITES,\n")
GATE = "\tif (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA)\n\t\tlim.features &= ~BLK_FEAT_FUA;\n"
INIT_HEAD = "\tret = nvme_init_ctrl("
INIT_TAIL = "anv->hw->quirks);\n"
SET = "\t\tlim.features |= BLK_FEAT_WRITE_CACHE | BLK_FEAT_FUA;\n"


def append(file, text):
    return (file, "\0END", text)


FUA_REGRESSIONS = [
    # (name, [(file, old, new), ...], failing checks)
    ("quirk dropped from apple init", [("apple.c", "NVME_QUIRK_BROKEN_FUA |\n", "\n")], {"fua.apple_init"}),
    ("quirk only in a comment", [("apple.c", "NVME_QUIRK_BROKEN_FUA |\n", "/* NVME_QUIRK_BROKEN_FUA | */\n")],
     {"fua.apple_init"}),
    ("quirk only in a string", [("apple.c", "NVME_QUIRK_BROKEN_FUA |\n", "\n"),
                                ("apple.c", "\tint ret;\n", "\tint ret;\n\tconst char *s = \"NVME_QUIRK_BROKEN_FUA |\";\n")],
     {"fua.apple_init"}),
    ("quirk made conditional", [("apple.c", "NVME_QUIRK_BROKEN_FUA |\n", "(anv->hw->fua_ok ? 0 : NVME_QUIRK_BROKEN_FUA) |\n")],
     {"fua.apple_init"}),
    ("ternary swallows the OR", [("apple.c", INIT_TAIL, "anv->hw->fua_ok ? 0 : anv->hw->quirks);\n")],
     {"fua.apple_init"}),
    ("logical and swallows the OR", [("apple.c", "     NVME_QUIRK_SKIP_CID_GEN", "     anv->hw->fua_ok && NVME_QUIRK_SKIP_CID_GEN")],
     {"fua.apple_init"}),
    ("logical or in the flags", [("apple.c", "NVME_QUIRK_BROKEN_FUA |\n", "NVME_QUIRK_BROKEN_FUA ||\n")],
     {"fua.apple_init"}),
    ("quirk masked after the OR", [("apple.c", "     NVME_QUIRK_SKIP_CID_GEN", "     (NVME_QUIRK_SKIP_CID_GEN"),
                                   ("apple.c", INIT_TAIL, "anv->hw->quirks) & ~NVME_QUIRK_BROKEN_FUA);\n")],
     {"fua.apple_init", "fua.quirk_kept"}),
    ("init call under #ifdef", [("apple.c", INIT_HEAD, "#ifdef CONFIG_APPLE_FUA_WORKAROUND\n" + INIT_HEAD),
                                ("apple.c", INIT_TAIL, INIT_TAIL + "#endif\n")], {"fua.apple_init"}),
    ("init call in #if 0 with a quirk-less #else", [
        ("apple.c", INIT_HEAD, "#if 0\n" + INIT_HEAD),
        ("apple.c", INIT_TAIL, INIT_TAIL + "#else\n\tret = nvme_init_ctrl(&anv->ctrl, anv->dev, &nvme_ctrl_ops, "
                                           "anv->hw->quirks);\n#endif\n")], {"fua.apple_init"}),
    ("second init call without the quirk", [append("apple.c", "\nstatic int apple_nvme_reinit(struct apple_nvme *anv)\n"
                                                   "{\n\treturn nvme_init_ctrl(&anv->ctrl, anv->dev, &nvme_ctrl_ops, "
                                                   "anv->hw->quirks);\n}\n")], {"fua.apple_init"}),
    ("init quirks argument moved", [("apple.c", "&nvme_ctrl_ops,\n", "&nvme_ctrl_ops, 0,\n")], {"fua.apple_init"}),
    ("no apple init call", [("apple.c", "\tret = nvme_init_ctrl(&anv->ctrl, anv->dev, &nvme_ctrl_ops,",
                             "\tret = nvme_setup_ctrl(&anv->ctrl, anv->dev, &nvme_ctrl_ops,")], {"fua.apple_init"}),
    ("apple clears the quirk", [("apple.c", "\t\treturn ret;\n\treturn 0;",
                                 "\t\treturn ret;\n\tanv->ctrl.quirks &= ~(NVME_QUIRK_NO_APST | NVME_QUIRK_BROKEN_FUA);"
                                 "\n\treturn 0;")], {"fua.quirk_kept"}),
    ("core clears the quirk", [("core.c", "ctrl->quirks &= ~NVME_QUIRK_NO_DEEPEST_PS;",
                                "ctrl->quirks &= ~(NVME_QUIRK_NO_DEEPEST_PS | NVME_QUIRK_BROKEN_FUA);")],
     {"fua.quirk_kept"}),
    ("core overwrites quirks", [("core.c", "ctrl->quirks |= core_quirks[i].quirks;",
                                 "ctrl->quirks = core_quirks[i].quirks;")], {"fua.quirk_kept"}),
    ("core masks quirks", [("core.c", "ctrl->quirks |= core_quirks[i].quirks;",
                            "ctrl->quirks &= core_quirks[i].quirks;")], {"fua.quirk_kept"}),
    ("core toggles quirks", [("core.c", "ctrl->quirks |= core_quirks[i].quirks;",
                              "ctrl->quirks ^= core_quirks[i].quirks;")], {"fua.quirk_kept"}),
    ("nvme_init_ctrl stops storing quirks", [("core.c", "\tctrl->quirks = quirks;\n", "")], {"fua.quirk_kept"}),
    ("nvme_init_ctrl rewrites its argument", [("core.c", "\tctrl->quirks = quirks;\n",
                                               "\tquirks &= NVME_QUIRK_NO_APST;\n\tctrl->quirks = quirks;\n")],
     {"fua.quirk_kept"}),
    ("nvme_init_ctrl stores something else", [("core.c", "\tctrl->quirks = quirks;\n", "\tctrl->quirks = 0;\n")],
     {"fua.quirk_kept"}),
    ("gate removed", [("core.c", GATE, "")], {"fua.core_gate"}),
    ("gate before the set", [("core.c", GATE, ""), ("core.c", "\tif ((ns->ctrl->vwc", GATE + "\tif ((ns->ctrl->vwc")],
     {"fua.core_gate"}),
    ("gate weakened", [("core.c", "if (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA)",
                        "if (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA && ns->head->shared)")], {"fua.core_gate"}),
    ("gate nested", [("core.c", GATE, "\tif (info->is_removed) {\n" + GATE.replace("\t", "\t\t", 1) + "\t}\n")],
     {"fua.core_gate"}),
    ("gate nested after a statement", [("core.c", GATE, "\tif (info->is_removed) {\n\t\tlim.max_hw_sectors = 0;\n" +
                                        GATE.replace("\t", "\t\t", 1) + "\t}\n")], {"fua.core_gate"}),
    ("gate in #if 0", [("core.c", GATE, "#if 0\n" + GATE + "#endif\n")], {"fua.core_gate"}),
    ("gate under #ifdef", [("core.c", GATE, "#ifdef CONFIG_NVME_APPLE\n" + GATE + "#endif\n")], {"fua.core_gate"}),
    ("gate commented out", [("core.c", GATE, "/*\n" + GATE + "*/\n")], {"fua.core_gate"}),
    ("gate clears another struct", [("core.c", "\t\tlim.features &= ~BLK_FEAT_FUA;", "\t\tlim2.features &= ~BLK_FEAT_FUA;")],
     {"fua.core_gate"}),
    ("gate clears the wrong bit", [("core.c", "\t\tlim.features &= ~BLK_FEAT_FUA;",
                                    "\t\tlim.features &= ~BLK_FEAT_ROTATIONAL;")], {"fua.core_gate"}),
    ("gate tests another quirk", [("core.c", "if (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA)",
                                   "if (ns->ctrl->quirks & NVME_QUIRK_NO_APST)")], {"fua.core_gate"}),
    ("FUA set again after the gate", [("core.c", "\tif (info->is_rotational)",
                                       "\tlim.features |= BLK_FEAT_FUA;\n\tif (info->is_rotational)")], {"fua.core_gate"}),
    ("ungated set in another function", [append("core.c", "\nstatic void nvme_update_ns_info_generic(struct nvme_ns *ns)"
                                                 "\n{\n\tstruct queue_limits lim = queue_limits_start_update(ns->disk->"
                                                 "queue);\n\n\tlim.features |= BLK_FEAT_FUA;\n\tqueue_limits_commit_"
                                                 "update(ns->disk->queue, &lim);\n}\n")], {"fua.core_gate"}),
    ("ungated designated initializer", [append("core.c", "\nstatic int nvme_alloc_ns_fua(struct nvme_ctrl *ctrl)\n{\n"
                                               "\tstruct queue_limits lim = { .features = BLK_FEAT_FUA };\n\n"
                                               "\treturn blk_mq_alloc_disk(ctrl->tagset, &lim, NULL) ? 0 : -ENOMEM;"
                                               "\n}\n")], {"fua.core_gate"}),
    ("ungated set through a macro", [("core.c", "#include \"nvme.h\"\n", "#include \"nvme.h\"\n#define NVME_WC_FEATS \\\n"
                                      "\t(BLK_FEAT_WRITE_CACHE | BLK_FEAT_FUA)\n"),
                                     ("core.c", SET, "\t\tlim.features |= NVME_WC_FEATS;\n"), ("core.c", GATE, "")],
     {"fua.core_gate"}),
    ("core never sets FUA", [("core.c", SET, "\t\tlim.features |= BLK_FEAT_WRITE_CACHE;\n")], {"fua.core_gate"}),
    ("apple ns_features carries FUA", [("apple.c", "\t.quirks = NVME_QUIRK_NO_APST,\n",
                                        "\t.quirks = NVME_QUIRK_NO_APST,\n\t.ns_features = BLK_FEAT_FUA,\n")],
     {"fua.apple_features"}),
    ("apple ns_features FUA through a macro", [("apple.c", "#include \"nvme.h\"\n",
                                                "#include \"nvme.h\"\n#define APPLE_NS_FEATS (BLK_FEAT_FUA)\n"),
                                               ("apple.c", "\t.quirks = NVME_QUIRK_NO_APST,\n",
                                                "\t.quirks = NVME_QUIRK_NO_APST,\n\t.ns_features = APPLE_NS_FEATS,\n")],
     {"fua.apple_features"}),
    ("apple helper header sets FUA", [append("apple-m5-sleep.h", "\nstatic void apple_m5_limits(struct queue_limits *lim)"
                                             "\n{\n\tlim->features |= BLK_FEAT_FUA;\n}\n")], {"fua.apple_features"}),
    ("quirk bit shared", [("nvme.h", "NVME_QUIRK_ADMIN_PAGE_ALIGN\t\t= (1 << 23)",
                           "NVME_QUIRK_ADMIN_PAGE_ALIGN\t\t= (1 << 24)")], {"fua.quirk_bit"}),
    ("quirk undefined", [("nvme.h", "\tNVME_QUIRK_BROKEN_FUA\t\t\t= (1 << 24),\n", "")], {"fua.quirk_bit"}),
    ("quirk only in #if 0", [("nvme.h", "\tNVME_QUIRK_BROKEN_FUA\t\t\t= (1 << 24),\n",
                              "#if 0\n\tNVME_QUIRK_BROKEN_FUA\t\t\t= (1 << 24),\n#endif\n")], {"fua.quirk_bit"}),
]

FUA_PASSES = [
    ("gate with braces", [("core.c", GATE, "\tif (ns->ctrl->quirks & NVME_QUIRK_BROKEN_FUA) {\n"
                                           "\t\tlim.features &= ~BLK_FEAT_FUA;\n\t}\n")]),
    ("gate clearing more bits", [("core.c", "\t\tlim.features &= ~BLK_FEAT_FUA;",
                                  "\t\tlim.features &= ~(BLK_FEAT_FUA | BLK_FEAT_ROTATIONAL);")]),
    ("gated set through a macro", [("core.c", "#include \"nvme.h\"\n", "#include \"nvme.h\"\n#define NVME_WC_FEATS "
                                    "(BLK_FEAT_WRITE_CACHE | BLK_FEAT_FUA)\n"),
                                   ("core.c", SET, "\t\tlim.features |= NVME_WC_FEATS;\n")]),
    ("BIT() quirk definitions", [("nvme.h", "(1 << 24)", "BIT(24)"), ("nvme.h", "(1 << 23)", "BIT(23)")]),
    ("quirk read elsewhere", [append("core.c", "\nstatic bool nvme_fua_broken(struct nvme_ctrl *ctrl)\n{\n"
                                     "\treturn ctrl->quirks & NVME_QUIRK_BROKEN_FUA;\n}\n")]),
    ("apple clears FUA itself", [append("apple.c", "\nstatic void apple_limits(struct queue_limits *lim)\n{\n"
                                        "\tlim->features &= ~BLK_FEAT_FUA;\n}\n")]),
]


class FuaTests(AuditedCase):
    def write(self, files, tree=False):
        root = os.path.join(self.tmp, PLANTED, "src")
        d = os.path.join(root, fua.SUBDIR) if tree else root
        os.makedirs(d, exist_ok=True)
        for n, t in files.items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        return root

    def run_fua(self, files, build="79", tree=False):
        root = self.write(files, tree)
        code, doc, text, bad = run_tool(fua, ["--build", build, root])
        self.assert_clean(text, bad)
        shutil.rmtree(os.path.join(self.tmp, PLANTED))
        return code, doc

    @staticmethod
    def mutate(build, edits):
        files = dict(SOURCES[build])
        for name, old, new in edits:
            if old == "\0END":
                files[name] += new
                continue
            assert files[name].count(old) == 1, (name, old, files[name].count(old))
            files[name] = files[name].replace(old, new)
        return files

    def test_clean(self):
        for build in ("58", "79"):
            for tree in (False, True):
                with self.subTest(build=build, tree=tree):
                    code, doc = self.run_fua(SOURCES[build], build, tree)
                    self.assertEqual((code, doc["verdict"]), (0, "pass"), json.dumps(doc["checks"]))
                    self.assertEqual([c["id"] for c in doc["checks"]], list(fua.CHECK_IDS))
                    self.assertEqual(value(doc, "fua.quirk_bit")["bit"], 24)
                    self.assertEqual(value(doc, "fua.core_gate")["functions"],
                                     {"nvme_update_ns_info_block": {"sets": [18], "gate": 21}})
                    self.assertEqual(value(doc, "fua.apple_init"), {"calls": [f"apple.c:{19 + (build == '79')}"]})
                    self.assertEqual(doc["files"]["nvme.h"]["git_blob"], fua.git_blob(NVME_H.encode()))

    def test_git_blob_id(self):
        self.assertEqual(fua.git_blob(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_regressions(self):
        for build in ("58", "79"):
            for name, edits, want in FUA_REGRESSIONS:
                with self.subTest(build=build, case=name):
                    code, doc = self.run_fua(self.mutate(build, edits), build)
                    self.assertEqual(failing(doc), want, json.dumps(doc["checks"])[:3000])
                    self.assertEqual((code, doc["verdict"]), (1, "regression"))

    def test_passes(self):
        for build in ("58", "79"):
            for name, edits in FUA_PASSES:
                with self.subTest(build=build, case=name):
                    code, doc = self.run_fua(self.mutate(build, edits), build)
                    self.assertEqual(code, 0, json.dumps(doc["checks"])[:3000])

    def test_unavailable(self):
        for missing in fua.REQUIRED:
            with self.subTest(missing=missing):
                files = dict(SOURCES["79"])
                del files[missing]
                code, doc = self.run_fua(files)
                self.assertEqual((code, doc["checks"], doc["unavailable"]), (2, [], [f"{missing} missing"]))
        code, doc, text, bad = run_tool(fua, [os.path.join(self.tmp, PLANTED, "nowhere")])
        self.assert_clean(text, bad)
        self.assertEqual((code, doc["unavailable"]), (2, ["source directory unreadable (FileNotFoundError)"]))
        old = fua.MAX_FILE
        fua.MAX_FILE = 1000
        try:
            code, doc = self.run_fua(SOURCES["79"])
        finally:
            fua.MAX_FILE = old
        self.assertEqual(code, 2)
        self.assertIn("core.c unreadable (ValueError)", doc["unavailable"])

    @unittest.skipIf(os.geteuid() == 0, "root reads mode 000 files")
    def test_unreadable(self):
        root = self.write(SOURCES["79"])
        os.chmod(os.path.join(root, "apple.c"), 0)
        code, doc, text, bad = run_tool(fua, [root])
        self.assert_clean(text, bad)
        self.assertEqual((code, doc["unavailable"]), (2, ["apple.c unreadable (PermissionError)"]))


# ----------------------------------------------------------------------------- real inputs (read-only)
SRC58 = os.path.join(SUMMIT, "sleep", "upstream", "src58", "linux-84734bd09c79f298a478c7483a1ba611621d6964")


class RealInputTests(unittest.TestCase):
    def test_installed_module_trees(self):
        for release, build in probe.RELEASES.items():
            path = os.path.join("/usr/lib/modules", release)
            if not os.path.isfile(os.path.join(path, "modules.dep")):
                continue
            with self.subTest(build=build):
                code, doc, text, bad = run_tool(xhci, ["--build", build, path])
                self.assertEqual(bad, [])
                self.assertEqual((code, doc["counts"]), (0, {"pass": 8, "fail": 0}), json.dumps(doc["checks"])[:3000])

    @unittest.skipUnless(os.path.isfile(os.path.join(SRC58, fua.SUBDIR, "core.c")), "58 source tree not present")
    def test_58_source_tree(self):
        code, doc, text, bad = run_tool(fua, ["--build", "58", SRC58])
        self.assertEqual(bad, [])
        self.assertEqual((code, doc["counts"]), (0, {"pass": 5, "fail": 0}), json.dumps(doc["checks"])[:3000])
        self.assertNotIn(SUMMIT, text)


if __name__ == "__main__":
    unittest.main()
