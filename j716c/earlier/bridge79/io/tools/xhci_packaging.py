#!/usr/bin/python3
"""xHCI packaging regression check on a module tree and optionally an initramfs (offline, read-only, CPU only).

    python3 -IB summit/bridge79/io/tools/xhci_packaging.py --build 58|79 MODULES_DIR [--initramfs IMAGE]

MODULES_DIR is /usr/lib/modules/<release> or a staged copy of it. IMAGE is a newc cpio archive, raw or
gzip, zstd or xz compressed (one format per file; gzip may have several members).

79 turns xhci_hcd and xhci_pci from built in into modules. USB host on the Type-C ports still comes up
only if dwc3_apple pulls in xhci_plat_hcd (softdep) and xhci_plat_hcd pulls in xhci_hcd (modules.dep).
probe.py usb.xhci checks the running system; this checks the packaging before a boot:

  xhci.release      MODULES_DIR is the build's release
  xhci.config       config: USB_XHCI_HCD/USB_XHCI_PCI y on 58 and m on 79; XHCI_PLATFORM, DWC3, DWC3_APPLE m
  xhci.packaging    modules.builtin / modules.dep agree with that (probe.XHCI_EXPECT for xhci_hcd, xhci_plat_hcd)
  xhci.dep          xhci-plat-hcd.ko (and xhci-pci.ko when modular) depend on xhci-hcd.ko exactly when it is a module
  xhci.softdep      softdep dwc3_apple pre: xhci_plat_hcd
  xhci.alias        alias platform:xhci-hcd xhci_plat_hcd (dwc3 registers that platform device)
  xhci.closure      every module dwc3_apple pulls in (modules.dep plus softdeps) is a file in the tree
  xhci.build_ids    GNU build-ids of those modules and the xhci modules equal probe.MODULE_IDS[build]
with --initramfs, also
  initramfs.release    the image holds exactly the build's module tree
  initramfs.xhci       if the image carries dwc3_apple, it also carries its whole closure, with the same
                       packaging, modules.dep line and softdep as above
  initramfs.build_ids  build-ids of the xhci and dwc3_apple closure modules in the image equal the pins

Exit 0 pass, 1 regression, 2 unavailable. Input paths are never printed; files are identified by sha256.
Archive member names are only used as dictionary keys and nothing is extracted.
"""
import argparse
import collections
import gzip
import hashlib
import importlib.util
import json
import lzma
import os
import re
import struct
import sys
import zlib

sys.dont_write_bytecode = True
IO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = "eyelinux.bridge79.io.xhci_packaging/1"
CHECK_IDS = ("xhci.release", "xhci.config", "xhci.packaging", "xhci.dep", "xhci.softdep", "xhci.alias",
             "xhci.closure", "xhci.build_ids")
IMAGE_CHECK_IDS = ("initramfs.release", "initramfs.xhci", "initramfs.build_ids")
CONFIG_EXPECT = {
    "58": {"CONFIG_MODULES": "y", "CONFIG_USB_XHCI_HCD": "y", "CONFIG_USB_XHCI_PCI": "y",
           "CONFIG_USB_XHCI_PLATFORM": "m", "CONFIG_USB_DWC3": "m", "CONFIG_USB_DWC3_APPLE": "m"},
    "79": {"CONFIG_MODULES": "y", "CONFIG_USB_XHCI_HCD": "m", "CONFIG_USB_XHCI_PCI": "m",
           "CONFIG_USB_XHCI_PLATFORM": "m", "CONFIG_USB_DWC3": "m", "CONFIG_USB_DWC3_APPLE": "m"},
}
SYMBOL_MODULE = {"CONFIG_USB_XHCI_HCD": "xhci_hcd", "CONFIG_USB_XHCI_PCI": "xhci_pci",
                 "CONFIG_USB_XHCI_PLATFORM": "xhci_plat_hcd", "CONFIG_USB_DWC3": "dwc3",
                 "CONFIG_USB_DWC3_APPLE": "dwc3_apple"}
PACKAGING = {b: {SYMBOL_MODULE[s]: {"y": "builtin", "m": "module"}[v] for s, v in sorted(c.items()) if s in SYMBOL_MODULE}
             for b, c in CONFIG_EXPECT.items()}
XHCI = ("xhci_hcd", "xhci_pci", "xhci_plat_hcd")
ROOT = "dwc3_apple"
SOFTDEP = (ROOT, "pre", "xhci_plat_hcd")
ALIAS = ("platform:xhci-hcd", "xhci_plat_hcd")
KO = re.compile(r"\.ko(\.(?:zst|xz|gz))?$")
IMAGE_PATH = re.compile(r"^(?:\./)?/*(?:usr/)?lib/modules/([^/]+)/(.+)$")
SAFE = re.compile(r"^[\w.+\-]{1,64}$")
TEXT_FILES = ("modules.dep", "modules.builtin", "modules.softdep", "modules.alias")
MAX_TEXT = 16 << 20
MAX_KO = 64 << 20
MAX_IMAGE = 512 << 20
MAX_ENTRIES = 200000


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def modname(path):
    return KO.sub("", os.path.basename(path)).replace("-", "_")


def decompress(name, data):
    """Uncompressed bytes of a .ko, .ko.zst, .ko.xz or .ko.gz, at most MAX_KO."""
    if name.endswith(".zst"):
        from compression import zstd
        return zstd.ZstdDecompressor().decompress(data, max_length=MAX_KO)
    if name.endswith(".xz"):
        return lzma.LZMADecompressor().decompress(data, max_length=MAX_KO)
    if name.endswith(".gz"):
        return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, MAX_KO)
    return data


def elf_build_id(data, gnu_id):
    """GNU build-id from the SHT_NOTE sections of a little-endian ELF64 image, or None."""
    try:
        if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
            return None
        shoff, = struct.unpack_from("<Q", data, 0x28)
        shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
        if shentsize < 0x28 or shnum > 4096:
            return None
        for i in range(shnum):
            sh = shoff + i * shentsize
            if struct.unpack_from("<I", data, sh + 4)[0] != 7:
                continue
            off, size = struct.unpack_from("<QQ", data, sh + 0x18)
            if off + size > len(data):
                return None
            found = gnu_id(data[off:off + size])
            if found:
                return found
    except struct.error:
        return None
    return None


class Tree:
    """Module metadata and build-ids of one module tree (a directory or the inside of an image)."""

    def __init__(self, texts, kos):
        self.texts = texts
        self.kos = kos  # relative path -> build-id (or None) for images, or a loader for directories
        self.dep, self.builtin, self.softdep, self.aliases = {}, set(), {}, set()
        for line in texts.get("modules.dep", "").splitlines():
            if ":" in line:
                path, deps = line.split(":", 1)
                self.dep[modname(path)] = (path.strip(), deps.split())
        for line in texts.get("modules.builtin", "").splitlines():
            if line.strip():
                self.builtin.add(modname(line.strip()))
        for line in texts.get("modules.softdep", "").splitlines():
            words = line.split()
            if len(words) >= 2 and words[0] == "softdep":
                kind, entry = None, self.softdep.setdefault(words[1].replace("-", "_"), {"pre": [], "post": []})
                for w in words[2:]:
                    if w in ("pre:", "post:"):
                        kind = w[:-1]
                    elif kind:
                        entry[kind].append(w.replace("-", "_"))
        for line in texts.get("modules.alias", "").splitlines():
            words = line.split()
            if len(words) == 3 and words[0] == "alias" and words[1] == ALIAS[0]:
                self.aliases.add(words[2].replace("-", "_"))

    def state(self, m):
        if m in self.builtin and m in self.dep:
            return "conflict"
        return "builtin" if m in self.builtin else "module" if m in self.dep else "absent"

    def deps_of(self, m):
        return [modname(p) for p in self.dep.get(m, ("", []))[1]]

    def closure(self, root=ROOT):
        """(modules dwc3_apple pulls in, with root; names that resolve to nothing)."""
        seen, missing, todo = set(), set(), [root]
        while todo:
            m = todo.pop()
            if m in seen or m in missing:
                continue
            if m not in self.dep:
                if m not in self.builtin:
                    missing.add(m)
                continue
            seen.add(m)
            sd = self.softdep.get(m, {})
            todo += self.deps_of(m) + sd.get("pre", []) + sd.get("post", [])
        return sorted(seen), sorted(missing)

    def has_file(self, m):
        return self.dep.get(m, (None,))[0] in self.kos

    def build_id(self, m):
        ko = self.kos.get(self.dep[m][0])
        return ko() if callable(ko) else ko


def dir_tree(path, gnu_id):
    texts, unreadable = {}, []
    for name in TEXT_FILES + ("config",):
        try:
            with open(os.path.join(path, name), "rb") as f:
                texts[name] = f.read(MAX_TEXT).decode("utf-8", "replace")
        except OSError as e:
            unreadable.append(f"{name} ({type(e).__name__})")

    def loader(rel):
        def read():
            try:
                with open(os.path.join(path, rel), "rb") as f:
                    return elf_build_id(decompress(rel, f.read(MAX_KO + 1)), gnu_id)
            except (OSError, ValueError, lzma.LZMAError, zlib.error, EOFError):
                return None
        return read

    kos = {}
    for line in texts.get("modules.dep", "").splitlines():
        rel = line.split(":", 1)[0].strip()
        if rel and ".." not in rel.split("/") and not rel.startswith("/") and os.path.isfile(os.path.join(path, rel)):
            kos[rel] = loader(rel)
    return texts, kos, unreadable


class ImageError(ValueError):
    """A malformed or oversized image; the message is ours, never archive content."""


class HashingReader:
    def __init__(self, f):
        self.f, self.sha, self.n = f, hashlib.sha256(), 0

    def read(self, n=-1):
        b = self.f.read(n)
        self.sha.update(b)
        self.n += len(b)
        return b

    def drain(self):
        while self.read(1 << 20):
            pass


def read_exact(f, n):
    out = bytearray()
    while len(out) < n:
        b = f.read(min(n - len(out), 1 << 20))
        if not b:
            raise ImageError("truncated archive")
        out += b
    return bytes(out)


def cpio(f):
    """Yield (name, mode, size, read) for each newc member; read() must be called at most once."""
    entries = 0
    while True:
        head = f.read(4)
        if not head:
            return
        if head == b"\0\0\0\0":  # padding after a trailer, before the next archive
            continue
        head += read_exact(f, 106)
        if head[:6] not in (b"070701", b"070702"):
            raise ImageError("not a newc cpio archive")
        fields = [int(head[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        mode, size, namesize = fields[1], fields[6], fields[11]
        if namesize > 4096:
            raise ImageError("member name too long")
        name = read_exact(f, namesize).rstrip(b"\0").decode("utf-8", "replace")
        read_exact(f, (-(110 + namesize)) % 4)
        if name == "TRAILER!!!":  # another archive may follow
            read_exact(f, size + (-size) % 4)
            continue
        entries += 1
        if entries > MAX_ENTRIES:
            raise ImageError("too many members")
        taken = []

        def read(n=size):
            taken.append(True)
            return read_exact(f, n)
        yield name, mode, size, read
        if not taken:
            left = size
            while left:
                left -= len(read_exact(f, min(left, 1 << 20)))
        read_exact(f, (-size) % 4)


def image_tree(path, gnu_id):
    """(release dirs, texts, build-ids by path, info) from an initramfs; raises ValueError/OSError."""
    releases, texts, kos = set(), collections.defaultdict(dict), collections.defaultdict(dict)
    with open(path, "rb") as raw:
        hr = HashingReader(raw)
        magic = raw.peek(6)[:6] if hasattr(raw, "peek") else b""
        if magic[:2] == b"\x1f\x8b":
            stream, fmt = gzip.GzipFile(fileobj=hr), "gzip"
        elif magic[:4] == b"\x28\xb5\x2f\xfd":
            from compression import zstd
            stream, fmt = zstd.ZstdFile(hr), "zstd"
        elif magic[:6] == b"\xfd7zXZ\0":
            stream, fmt = lzma.LZMAFile(hr), "xz"
        elif magic[:6] in (b"070701", b"070702"):
            stream, fmt = hr, "raw"
        else:
            raise ImageError("unsupported image format")
        counted = CountingReader(stream)
        for name, mode, size, read in cpio(counted):
            m = IMAGE_PATH.match(name)
            if not m or (mode & 0o170000) not in (0o100000, 0o040000):
                continue
            rel_dir, rel = m.group(1), m.group(2)
            releases.add(rel_dir)
            if (mode & 0o170000) != 0o100000:
                continue
            if rel in TEXT_FILES and size <= MAX_TEXT:
                texts[rel_dir][rel] = read().decode("utf-8", "replace")
            elif KO.search(rel) and size <= MAX_KO:
                try:
                    kos[rel_dir][rel] = elf_build_id(decompress(rel, read()), gnu_id)
                except (ValueError, lzma.LZMAError, zlib.error, EOFError):
                    kos[rel_dir][rel] = None
        hr.drain()
    return releases, texts, kos, {"format": fmt, "sha256": hr.sha.hexdigest(), "bytes": hr.n,
                                  "uncompressed_bytes": counted.n}


class CountingReader:
    def __init__(self, f):
        self.f, self.n = f, 0

    def read(self, n=-1):
        b = self.f.read(n)
        self.n += len(b)
        if self.n > MAX_IMAGE:
            raise ImageError("image larger than %d MiB uncompressed" % (MAX_IMAGE >> 20))
        return b


class Check:
    def __init__(self, build, modules_dir, image=None, probe=None, buildid=None):
        self.build, self.modules_dir, self.image = build, modules_dir, image
        self.probe = probe or load("io_probe_xhci", os.path.join(IO, "probe.py"))
        self.buildid = buildid or load("buildid", os.path.join(self.probe.SUMMIT, "bridge79", "cpu", "tools",
                                                               "buildid.py"))
        self.release = {b: r for r, b in self.probe.RELEASES.items()}[build]
        self.pins = self.probe.MODULE_IDS[build]
        self.checks, self.unavailable, self.inputs = [], [], {}

    def check(self, cid, ok, value, expect):
        self.checks.append({"id": cid, "status": "pass" if ok else "fail", "value": value, "expect": expect})

    def run(self):
        texts, kos, unreadable = dir_tree(self.modules_dir, self.buildid.gnu_id)
        if "modules.dep" not in texts:
            self.unavailable.append("modules.dep unreadable")
            return self
        self.inputs["modules_dir"] = {n: hashlib.sha256(t.encode()).hexdigest() for n, t in sorted(texts.items())}
        if unreadable:
            self.inputs["modules_dir"]["unreadable"] = unreadable
        tree = Tree(texts, kos)
        base = os.path.basename(os.path.normpath(self.modules_dir))
        self.check("xhci.release", base == self.release, base if SAFE.match(base) else "<unprintable>", self.release)
        self.config(texts.get("config"))
        self.packaging(tree)
        if self.image:
            self.initramfs()
        return self

    def config(self, text):
        want = CONFIG_EXPECT[self.build]
        got = {}
        for line in (text or "").splitlines():
            m = re.match(r"^(CONFIG_\w+)=(\S+)$|^# (CONFIG_\w+) is not set$", line)
            if m and (m.group(1) or m.group(3)) in want:
                got[m.group(1) or m.group(3)] = m.group(2) or "n"
        got = {s: got.get(s, "absent") for s in want}
        self.check("xhci.config", text is not None and got == want, got if text is not None else "config unreadable",
                   want)

    def analyze(self, tree, image=False):
        """Problems by aspect, the dwc3_apple closure and the build-id result for one tree. In an image a
        module of the build may be left out, but nothing may change between built in and module."""
        want = PACKAGING[self.build]
        got = {m: tree.state(m) for m in want}
        problems = {}
        bad = {m: s for m, s in got.items() if s != want[m] and
               not (image and s == "absent" and (want[m] == "module" or not tree.builtin))}
        if bad:
            problems["packaging"] = got
        dep_want = {m: want["xhci_hcd"] == "module" for m in ("xhci_plat_hcd", "xhci_pci")
                    if want[m] == "module" and m in tree.dep}  # absence is xhci.packaging's finding
        dep_got = {m: tree.deps_of(m) for m in dep_want}
        if any(("xhci_hcd" in dep_got[m]) != v for m, v in dep_want.items()):
            problems["dep"] = dep_got
        pre = tree.softdep.get(SOFTDEP[0], {}).get(SOFTDEP[1], [])
        if SOFTDEP[2] not in pre:
            problems["softdep"] = {f"{SOFTDEP[0]} {SOFTDEP[1]}": pre}
        if ALIAS[1] not in tree.aliases:
            problems["alias"] = sorted(tree.aliases)
        closure, missing = tree.closure()
        nofile = [m for m in closure if not tree.has_file(m)]
        need = {"xhci_plat_hcd", ROOT} | ({"xhci_hcd"} if want["xhci_hcd"] == "module" else set())
        if missing or nofile or not need <= set(closure):
            problems["closure"] = {"modules": closure, "unresolved": missing, "no_file": nofile,
                                   "lacking": sorted(need - set(closure))}
        return got, dep_want, dep_got, pre, closure, need, problems

    def packaging(self, tree):
        got, dep_want, dep_got, pre, closure, need, problems = self.analyze(tree)
        ids = self.build_ids(tree, closure)
        self.check("xhci.packaging", "packaging" not in problems, got, PACKAGING[self.build])
        self.check("xhci.dep", "dep" not in problems, dep_got,
                   {m: ["xhci_hcd"] if v else [] for m, v in dep_want.items()})
        self.check("xhci.softdep", "softdep" not in problems, {f"{SOFTDEP[0]} {SOFTDEP[1]}": pre},
                   f"softdep {SOFTDEP[0]} {SOFTDEP[1]}: {SOFTDEP[2]}")
        self.check("xhci.alias", "alias" not in problems, sorted(tree.aliases), f"alias {ALIAS[0]} {ALIAS[1]}")
        self.check("xhci.closure", "closure" not in problems, problems.get("closure") or {"modules": closure},
                   f"{ROOT} closure resolves to module files and includes {sorted(need)}")
        self.check("xhci.build_ids", not ids["problems"], ids, "pinned modules carry probe.MODULE_IDS build-ids")

    def build_ids(self, tree, closure, image=False):
        """Pinned modules among @closure and the modular xhci drivers must carry their pinned build-id.
        In a module tree a pinned xhci driver must also be packaged as a module; in an image only the
        module files present are checked (a missing file is initramfs.xhci's finding)."""
        names = sorted(set(closure) | {m for m in XHCI if tree.state(m) == "module"})
        if image:
            names = [m for m in names if tree.has_file(m)]
        verified, problems, unpinned = [], {}, []
        for m in names:
            if m not in self.pins:
                unpinned.append(m)
            elif not tree.has_file(m):
                problems[m] = "no file"
            elif tree.build_id(m) == self.pins[m]:
                verified.append(m)
            else:
                problems[m] = tree.build_id(m) or "no GNU build-id note"
        if not image:
            problems.update({m: "pinned but not packaged as a module" for m in XHCI if m in self.pins and m not in names})
        return {"verified": verified, "unpinned": unpinned, "problems": problems}

    def initramfs(self):
        try:
            releases, texts, kos, info = image_tree(self.image, self.buildid.gnu_id)
        except ImageError as e:
            self.unavailable.append(f"initramfs unreadable ({e})")
            return
        except (OSError, ValueError, EOFError, lzma.LZMAError, zlib.error) as e:
            self.unavailable.append(f"initramfs unreadable ({type(e).__name__})")
            return
        self.inputs["initramfs"] = info
        shown = sorted(r if SAFE.match(r) else "<unprintable>" for r in releases)
        self.check("initramfs.release", releases == {self.release}, shown, [self.release])
        t, present = texts.get(self.release, {}), kos.get(self.release, {})
        tree = Tree(t, present)
        metadata = "modules.dep" in t
        if not metadata:  # a hand-written init that insmods its modules: index them by file name
            tree.dep = {modname(p): (p, []) for p in present}
        expect = f"{ROOT} absent, or present with its xhci closure, softdep, alias and modules.dep line"
        ids = self.build_ids(tree, sorted(tree.dep), image=True)
        if ROOT in tree.dep and tree.has_file(ROOT):
            result = self.analyze(tree, image=True)
            closure, problems = result[4], result[6]
            if not metadata:
                problems["metadata"] = "no modules.dep in the image"
            self.check("initramfs.xhci", not problems, problems or {"modules": closure}, expect)
        else:
            self.check("initramfs.xhci", True, {ROOT: "not in image; udev loads it from the root file system "
                                                      "(xhci.* above)", "modules": sorted(tree.dep),
                                                "metadata": "modules.dep" if metadata else "none"}, expect)
        self.check("initramfs.build_ids", not ids["problems"], ids,
                   "modules in the image that probe.py pins carry their pinned build-ids")

    def doc(self):
        ids = [c["id"] for c in self.checks]
        want = list(CHECK_IDS) + (list(IMAGE_CHECK_IDS) if self.image and "initramfs" in self.inputs else [])
        if not self.unavailable and ids != want:
            self.unavailable.append("internal error: check contract")
        if self.unavailable:
            self.checks = []
        counts = {s: sum(c["status"] == s for c in self.checks) for s in ("pass", "fail")}
        verdict = "unavailable" if self.unavailable else "regression" if counts["fail"] else "pass"
        return {"schema": SCHEMA, "build": self.build, "release": self.release, "verdict": verdict,
                "inputs": self.inputs, "checks": self.checks, "counts": counts, "unavailable": self.unavailable}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", choices=("58", "79"), required=True)
    ap.add_argument("--initramfs")
    ap.add_argument("modules_dir")
    a = ap.parse_args(argv)
    doc = Check(a.build, a.modules_dir, a.initramfs).run().doc()
    json.dump(doc, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return {"pass": 0, "regression": 1}.get(doc["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
