"""Offline checks of a kernel candidate: will Aura b20 on this Mac load it, and does it carry what a ktrial
start and the installed system need? Read-only, pure Python (no privileges, nothing executed from the
candidate).

Rules and their sources:
  Aura b20 boot_storage.c / kboot.c (research/aura-trial-semantics.md sections 4.4 and 5): a single-member
  Image.gz with nothing after it, ISIZE = inflated size; arm64 header magic, little-endian, text_offset below
  2 MiB and 4 KiB aligned, image_size >= file size and <= 512 MiB; on this Mac text_offset + image_size must
  fit the 128 MiB CTXR execute window (/proc/device-tree/chosen/aurora,ctxr-exec-window). DTB passes a
  structure walk, totalsize = file size, root compatible includes apple,j716c. Initramfs is gzip, zstd or
  newc cpio. Every file 1 byte .. 256 MiB.
  linux-aurora packaging (PKGBUILD gates, kernel/prepare.py): dtb-abi 1, IKCONFIG = config file, 16K pages,
  CTXR_EXECMEM, initrd + gzip + devtmpfs, vermagic of every module.
  ktrial: the watchdog auto-return needs APPLE_WATCHDOG=y and WATCHDOG_HANDLE_BOOT_ENABLED=y; bootargs
  must not be overridden (CMDLINE_FORCE); the guarded policy sets panic= and watchdog.open_timeout=.
  Aura b21+ renamed /chosen properties to aurora,* (b23 src/kboot_legacy.c, MIT, aurora-silicon/aura
  11f47bfd); this Mac's b20 publishes the asahi,* names, so a reader of only the new name finds nothing.
"""
from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path

from . import bootchain as bc
from .common import sha256
from .services import Check

ARM64_MAGIC = 0x644D5241          # "ARM\x64"
SIG_MARKER = b"~Module signature appended~\n"   # kernel module signing trailer (scripts/sign-file)
IMAGE_CAP = 512 << 20
TEXT_OFFSET_MAX = 2 << 20
CTXR_WINDOW = 0x8000000           # 128 MiB on this Mac (observed 2026-12-21, base 0x10006c00000)
BOARD = b"apple,j716c"
FDT_MAGIC = 0xD00DFEED
PAGE_SIZES = {0: "unspecified", 1: "4K", 2: "16K", 3: "64K"}

REQUIRED_CONFIG = {
    "CONFIG_ARM64_16K_PAGES": "y",            # this installation's page size
    "CONFIG_ARM64_CTXR_EXECMEM": "y",         # confines executable memory to Aura's window; Aura does not check
    "CONFIG_BLK_DEV_INITRD": "y",
    "CONFIG_RD_GZIP": "y",                    # v10 initramfs.cpio.gz
    "CONFIG_DEVTMPFS": "y",
    "CONFIG_MODULES": "y",
    "CONFIG_APPLE_WATCHDOG": "y",             # built in: adopts Aura's running trial watchdog before modules
    "CONFIG_WATCHDOG_CORE": "y",
    "CONFIG_WATCHDOG_HANDLE_BOOT_ENABLED": "y",  # kernel feeds a running watchdog until userspace/open_timeout
    "CONFIG_IKCONFIG": "y",
}
FORBIDDEN_CONFIG = {"CONFIG_CMDLINE_FORCE": "y"}     # would ignore chosen.bootargs (root=, policy words)
NOTED_CONFIG = ("CONFIG_WATCHDOG_OPEN_TIMEOUT", "CONFIG_PANIC_TIMEOUT", "CONFIG_DRM_ASAHI", "CONFIG_DRM_AURORA",
                "CONFIG_SCHED_CLASS_EXT", "CONFIG_MODULE_SIG", "CONFIG_MODULE_SIG_FORCE", "CONFIG_APPLE_SEP",
                "CONFIG_BTRFS_FS", "CONFIG_NVME_APPLE", "CONFIG_APPLE_SART", "CONFIG_PSTORE", "CONFIG_ENERGY_MODEL")

# Aura b23 src/kboot_legacy.c: /chosen names b21+ publish as aurora,* that b20 publishes as asahi,* only
# (exact names, plus every name of the SoC families listed there; for this Mac only t6050- applies).
LEGACY_PROPS = ("os-fw-version", "system-fw-version", "iboot1-version", "iboot2-version", "aura-stage1-version",
                "aura-stage2-version", "efi-system-partition", "speaker-id", "show-notch", "m3-defaults",
                "wifi-mac-address", "kblang-code", "aura-oslog-overlap")
LEGACY_FAMILIES = ("t6050-",)
LEGACY_RENAMES = {"aura-stage1-version": "m1n1-stage1-version", "aura-stage2-version": "m1n1-stage2-version"}
# What this Mac's b20 publishes under /chosen as asahi,* (observed 2026-12-21, plain start).
B20_ASAHI_CHOSEN = ("efi-system-partition", "iboot1-version", "iboot2-version", "kblang-code", "m1n1-stage1-version",
                    "m1n1-stage2-version", "os-fw-version", "show-notch", "speaker-id", "system-fw-version",
                    "t6050-dcp-handoff")


# --------------------------------------------------------------------------------------------- kernel
def gunzip_strict(data: bytes, cap: int = IMAGE_CAP) -> bytes:
    """Inflate exactly one gzip member that covers the whole file, as Aura's tinf_gzip_uncompress does."""
    if len(data) < 18 or data[:2] != b"\x1f\x8b":
        raise ValueError("not gzip")
    d = zlib.decompressobj(31)
    try:
        out = d.decompress(data, cap + 1)
    except zlib.error as e:          # bad CRC, ISIZE or deflate stream
        raise ValueError(f"gzip: {e}") from None
    if len(out) > cap or d.unconsumed_tail:
        raise ValueError("inflates past the cap")
    if not d.eof or d.unused_data:
        raise ValueError("trailing bytes or a second member after the first gzip member")
    isize = struct.unpack("<I", data[-4:])[0]
    if isize == 0 or isize != len(out) & 0xFFFFFFFF:
        raise ValueError("ISIZE does not match the inflated size")
    return out


def arm64_header(img: bytes) -> dict:
    if len(img) < 64:
        raise ValueError("shorter than the arm64 header")
    _c0, _c1, text_offset, image_size, flags = struct.unpack_from("<IIQQQ", img, 0)
    magic = struct.unpack_from("<I", img, 0x38)[0]
    return {"magic_ok": magic == ARM64_MAGIC, "text_offset": text_offset, "image_size": image_size,
            "flags": flags, "big_endian": bool(flags & 1), "page_size": PAGE_SIZES[(flags >> 1) & 3],
            "phys_anywhere": bool(flags & 8)}


def ikconfig(img: bytes) -> str | None:
    start = img.find(b"IKCFG_ST")
    if start < 0:
        return None
    end = img.find(b"IKCFG_ED", start + 8)
    if end < 0:
        return None
    return zlib.decompress(img[start + 8:end], 31).decode()


def parse_config(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            k, v = line.split("=", 1)
            out[k] = v
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            out[line[2:-11]] = "n"
    return out


def kernel_checks(image_gz: bytes, release: str, config_file: bytes | None = None,
                  window: int = CTXR_WINDOW) -> tuple[list[Check], dict]:
    rows: list[Check] = []
    facts: dict = {"image_gz_sha256": sha256(image_gz), "image_gz_bytes": len(image_gz)}
    rows.append(Check("Image.gz size within Aura's 256 MiB file limit", 0 < len(image_gz) <= bc.FILE_MAX,
                      f"{len(image_gz)} bytes"))
    try:
        img = gunzip_strict(image_gz)
        rows.append(Check("Image.gz: one gzip member, nothing after it, ISIZE matches", True, f"{len(img)} bytes"))
    except ValueError as e:
        rows.append(Check("Image.gz: one gzip member, nothing after it, ISIZE matches", False, str(e)))
        return rows, facts
    h = arm64_header(img)
    facts.update(image_bytes=len(img), image_sha256=sha256(img), header=h)
    rows.append(Check("arm64 Image header", h["magic_ok"] and not h["big_endian"], f"magic {'ok' if h['magic_ok'] else 'BAD'}, "
                      f"{'big' if h['big_endian'] else 'little'}-endian"))
    rows.append(Check("text_offset below 2 MiB and 4 KiB aligned",
                      h["text_offset"] < TEXT_OFFSET_MAX and h["text_offset"] % 4096 == 0, f"{h['text_offset']:#x}"))
    rows.append(Check("image_size covers the file and is at most 512 MiB",
                      len(img) <= h["image_size"] <= IMAGE_CAP, f"{h['image_size']:#x}"))
    fits = h["text_offset"] + h["image_size"] <= window
    rows.append(Check("fits the 128 MiB CTXR execute window", fits,
                      f"{(h['text_offset'] + h['image_size']) / 2**20:.1f} MiB of {window / 2**20:.0f} MiB"))
    rows.append(Check("16K pages in the header", h["page_size"] == "16K", h["page_size"]))
    banner = re.search(rb"Linux version (\S+) ", img)
    facts["banner_release"] = banner.group(1).decode() if banner else None
    rows.append(Check("Linux version is the release", facts["banner_release"] == release, f"{facts['banner_release']}"))
    text = ikconfig(img)
    if text is None:
        rows.append(Check("embedded config (IKCONFIG)", False, "absent"))
        return rows, facts
    if config_file is not None:
        rows.append(Check("embedded config = packaged config", text.encode() == config_file,
                          "identical" if text.encode() == config_file else "differs"))
    cfg = parse_config(text)
    facts["config_sha256"] = sha256(text.encode())
    facts["config"] = {k: cfg.get(k, "absent") for k in NOTED_CONFIG}
    missing = [f"{k}={cfg.get(k, 'absent')}" for k, v in REQUIRED_CONFIG.items() if cfg.get(k) != v]
    rows.append(Check("required kernel options", not missing, ", ".join(missing) or f"{len(REQUIRED_CONFIG)} present"))
    bad = [k for k, v in FORBIDDEN_CONFIG.items() if cfg.get(k) == v]
    rows.append(Check("bootargs not overridden by the kernel", not bad, ", ".join(bad) or "CMDLINE_FORCE unset"))
    facts["_image"] = img      # for later scans; dropped from reports
    return rows, facts


# ------------------------------------------------------------------------------------------------ DTB
def fdt(data: bytes) -> dict:
    """Walk a flattened device tree with bounds checks; return header facts and the root properties."""
    if len(data) < 40:
        raise ValueError("shorter than the FDT header")
    (magic, total, off_struct, off_strings, off_rsv, version, last_comp, _boot, size_strings,
     size_struct) = struct.unpack_from(">10I", data, 0)
    if magic != FDT_MAGIC:
        raise ValueError("bad FDT magic")
    if total != len(data):
        raise ValueError(f"totalsize {total} != file size {len(data)}")
    if version < 17 or last_comp > 17:
        raise ValueError(f"FDT version {version}/{last_comp}")
    if off_struct % 4 or off_rsv % 8:
        raise ValueError("misaligned block")
    for off, size in ((off_struct, size_struct), (off_strings, size_strings), (off_rsv, 16)):
        if off + size > total:
            raise ValueError("block outside totalsize")
    strings = data[off_strings:off_strings + size_strings]
    pos, end, depth, nodes = off_struct, off_struct + size_struct, 0, 0
    root_props: dict[str, bytes] = {}
    seen_end = False
    while pos + 4 <= end:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 1:          # BEGIN_NODE
            name_end = data.index(b"\0", pos, end)
            pos = (name_end + 4) & ~3
            depth += 1
            nodes += 1
        elif token == 2:        # END_NODE
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced END_NODE")
        elif token == 3:        # PROP
            length, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            if pos + length > end or nameoff >= len(strings):
                raise ValueError("property outside the blocks")
            name = strings[nameoff:strings.index(b"\0", nameoff)].decode()
            if depth == 1:
                root_props[name] = data[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 4:        # NOP
            continue
        elif token == 9:        # END
            seen_end = True
            break
        else:
            raise ValueError(f"bad token {token:#x}")
    if not seen_end or depth != 0:
        raise ValueError("structure block does not end cleanly")
    return {"totalsize": total, "version": version, "nodes": nodes, "root": root_props}


def dtb_checks(dtb: bytes, board: bytes = BOARD) -> tuple[list[Check], dict]:
    rows = [Check("device tree size within Aura's 256 MiB file limit", 0 < len(dtb) <= bc.FILE_MAX,
                  f"{len(dtb)} bytes")]
    try:
        info = fdt(dtb)
    except (ValueError, struct.error) as e:
        rows.append(Check("device tree structure, totalsize = file size", False, str(e)))
        return rows, {}
    rows.append(Check("device tree structure, totalsize = file size", True,
                      f"{info['nodes']} nodes, version {info['version']}"))
    compat = info["root"].get("compatible", b"").split(b"\0")
    rows.append(Check(f"root compatible includes {board.decode()}", board in compat,
                      " ".join(c.decode() for c in compat if c)))
    return rows, {"dtb_sha256": sha256(dtb), "nodes": info["nodes"],
                  "compatible": [c.decode() for c in compat if c]}


# ------------------------------------------------------------------------------------------ initramfs
def cpio_newc(data: bytes) -> list[tuple[str, int, bytes]]:
    """(name, mode, content) for each member of a newc (070701/070702) archive; refuses anything odd."""
    out, pos = [], 0
    while True:
        if pos + 110 > len(data):
            raise ValueError("truncated cpio header")
        head = data[pos:pos + 110]
        if head[:6] not in (b"070701", b"070702"):
            raise ValueError(f"bad cpio magic at {pos}")
        fields = [int(head[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        mode, filesize, namesize = fields[1], fields[6], fields[11]
        name_start = pos + 110
        name = data[name_start:name_start + namesize - 1].decode("utf-8", "replace")
        pos = (name_start + namesize + 3) & ~3
        if name == "TRAILER!!!":
            return out
        if pos + filesize > len(data):
            raise ValueError(f"truncated member {name}")
        out.append((name.lstrip("./") if name not in (".", "./") else ".", mode, data[pos:pos + filesize]))
        pos = (pos + filesize + 3) & ~3


def initramfs_checks(blob: bytes, release: str, module_root: Path | None) -> tuple[list[Check], dict]:
    rows = [Check("initramfs size within Aura's 256 MiB file limit", 0 < len(blob) <= bc.FILE_MAX,
                  f"{len(blob)} bytes")]
    kind = ("gzip" if blob[:2] == b"\x1f\x8b" else "zstd" if blob[:4] == b"\x28\xb5\x2f\xfd" else
            "newc" if blob[:6] in (b"070701", b"070702") else "unknown")
    rows.append(Check("initramfs format Aura accepts", kind in ("gzip", "zstd", "newc"), kind))
    if kind != "gzip" and kind != "newc":
        return rows, {"format": kind}
    try:
        raw = zlib.decompress(blob, 31) if kind == "gzip" else blob
        members = cpio_newc(raw)
    except (ValueError, zlib.error) as e:
        rows.append(Check("initramfs archive readable", False, str(e)))
        return rows, {"format": kind}
    names = {n: (m, c) for n, m, c in members}
    init = names.get("init")
    rows.append(Check("initramfs /init is an executable file", init is not None and init[0] & 0o170000 == 0o100000
                      and init[0] & 0o111 != 0, "present" if init else "missing"))
    prefix = f"usr/lib/modules/{release}/"
    mods = sorted(n for n in names if n.startswith(prefix) and n.endswith((".ko", ".ko.zst", ".ko.xz", ".ko.gz")))
    others = sorted({n.split("/")[3] for n in names if n.startswith("usr/lib/modules/") and n.count("/") > 3
                     and not n.startswith(prefix)})
    rows.append(Check("initramfs modules belong to this release", bool(mods) and not others,
                      f"{len(mods)} modules" + (f"; other releases: {', '.join(others)}" if others else "")))
    text = init[1].decode("utf-8", "replace") if init else ""
    rows.append(Check("initramfs /init mounts root by PARTUUID and switches root",
                      "root=PARTUUID=" in text and "switch_root" in text, "found" if text else "no init"))
    unloaded = [m for m in mods if "/" + m not in text and m not in text]
    rows.append(Check("initramfs /init loads every bundled module", not unloaded, ", ".join(unloaded) or "all"))
    if module_root is not None:
        diff = []
        for m in mods:
            f = module_root / m
            if not f.is_file() or f.read_bytes() != names[m][1]:
                diff.append(Path(m).name)
        rows.append(Check("initramfs modules = module tree files", not diff, ", ".join(diff) or f"{len(mods)} identical"))
    return rows, {"format": kind, "members": len(members), "modules": [Path(m).name for m in mods],
                  "initramfs_sha256": sha256(blob)}


# ------------------------------------------------------------------------------------------- modules
def modinfo(ko: bytes) -> dict[str, list[str]]:
    """Key/values of an ELF64 little-endian module's .modinfo section."""
    if ko[:4] != b"\x7fELF" or ko[4] != 2 or ko[5] != 1:
        raise ValueError("not an ELF64 little-endian object")
    shoff = struct.unpack_from("<Q", ko, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", ko, 0x3A)
    if shentsize != 64 or shoff + shnum * 64 > len(ko) or shstrndx >= shnum:
        raise ValueError("bad section table")

    def section(i):
        name, _type, _flags, _addr, off, size = struct.unpack_from("<IIQQQQ", ko, shoff + i * 64)
        return name, off, size
    _n, stroff, strsize = section(shstrndx)
    for i in range(shnum):
        name, off, size = section(i)
        end = ko.index(b"\0", stroff + name)
        if ko[stroff + name:end] == b".modinfo":
            if off + size > len(ko):
                raise ValueError(".modinfo outside the file")
            out: dict[str, list[str]] = {}
            for item in ko[off:off + size].split(b"\0"):
                if b"=" in item:
                    k, v = item.decode("utf-8", "replace").split("=", 1)
                    out.setdefault(k, []).append(v)
            return out
    raise ValueError("no .modinfo section")


def norm(name: str) -> str:
    return name.replace("-", "_")


def module_tree_checks(tree: Path, release: str, loaded: list[str], *, base_tree: Path | None = None
                       ) -> tuple[list[Check], dict]:
    rows: list[Check] = []
    abi = (tree / "dtb-abi").read_text().strip() if (tree / "dtb-abi").is_file() else None
    rows.append(Check("dtb-abi is 1 (the v10 tree generation)", abi == "1", f"{abi}"))
    for f in ("modules.dep", "modules.builtin", "modules.order", "modules.alias"):
        if not (tree / f).is_file():
            rows.append(Check(f"{f} present", False, "missing"))
    files = sorted(p for p in tree.rglob("*.ko*") if p.is_file())
    names, wrong, firmware, broken, unsigned = {}, [], {}, [], []
    for f in files:
        data = f.read_bytes()
        if not data.endswith(SIG_MARKER):
            unsigned.append(str(f.relative_to(tree)))
        try:
            info = modinfo(data)
        except ValueError as e:
            broken.append(f"{f.name}: {e}")
            continue
        name = norm(info.get("name", [f.name.split(".ko")[0]])[0])
        names[name] = f
        vm = info.get("vermagic", [""])[0]
        if not vm.startswith(release + " "):
            wrong.append(f"{f.name}: {vm or 'none'}")
        firmware[name] = sorted(set(info.get("firmware", [])))
    rows.append(Check("every module readable (ELF .modinfo)", not broken, "; ".join(broken[:5]) or f"{len(files)}"))
    rows.append(Check("every module's vermagic is this release", not wrong, "; ".join(wrong[:5]) or f"{len(files)} match"))
    rows.append(Check("every module carries an appended signature", not unsigned,
                      ", ".join(unsigned[:5]) or f"{len(files)} signed", block=False))
    builtin = {norm(Path(line).name.split(".ko")[0]) for line in
               (tree / "modules.builtin").read_text().splitlines()} if (tree / "modules.builtin").is_file() else set()
    missing = [m for m in loaded if norm(m) not in names and norm(m) not in builtin]
    rows.append(Check("drivers loaded on build 58 exist (module or built in)", not missing,
                      ", ".join(missing) or f"{len(loaded)} covered", block=False))
    facts = {"modules": len(files), "builtin": len(builtin), "missing_from_58": missing, "unsigned": unsigned}
    if base_tree is not None:
        base_fw: set[str] = set()
        for f in base_tree.rglob("*.ko*"):
            try:
                base_fw.update(modinfo(f.read_bytes()).get("firmware", []))
            except ValueError:
                continue
        new_fw = sorted({fw for m in loaded for fw in firmware.get(norm(m), [])} - base_fw)
        rows.append(Check("no new firmware names for drivers loaded on 58", not new_fw, ", ".join(new_fw[:8]) or
                          "none", block=False))
        facts["new_firmware"] = new_fw
        base_names = {norm(f.name.split(".ko")[0]) for f in base_tree.rglob("*.ko*")}
        facts["added_modules"] = sorted(set(names) - base_names)
        facts["removed_modules"] = sorted(base_names - set(names))
    return rows, facts


# -------------------------------------------------------------------------------- /chosen name readers
_AURORA = re.compile(rb"aurora,([a-z0-9][a-z0-9-]{1,60})")
_ASAHI = re.compile(rb"asahi,([a-z0-9][a-z0-9-]{1,60})")


def chosen_name_checks(blobs: list[bytes]) -> tuple[list[Check], dict]:
    """Heuristic string scan: aurora,<x> names a b21+ Aura renamed, read without the asahi,<x> twin that this
    Mac's b20 Stage 2 publishes. (Names built at run time from format strings are not seen.)"""
    aurora, asahi = set(), set()
    for b in blobs:
        aurora.update(m.decode() for m in _AURORA.findall(b))
        asahi.update(m.decode() for m in _ASAHI.findall(b))
    renamed = [x for x in sorted(aurora) if x in LEGACY_PROPS or x.startswith(LEGACY_FAMILIES)]
    # A t6050-* string may be a compatible or a node name rather than a /chosen property: only names b20
    # actually publishes here, or exact legacy property names, count.
    renamed = [x for x in renamed if x in LEGACY_PROPS or LEGACY_RENAMES.get(x, x) in B20_ASAHI_CHOSEN]
    only_new = [x for x in renamed if LEGACY_RENAMES.get(x, x) not in asahi]
    return ([Check("reads b20's asahi,* names where Aura b21 renamed them", not only_new,
                   ", ".join(f"aurora,{x}" for x in only_new) or f"{len(renamed)} renamed names, all with twins",
                   block=False)],
            {"aurora_names": sorted(aurora), "asahi_names": sorted(asahi), "only_new_name": only_new})


def summarize(rows: list[Check]) -> str:
    hard = sum(1 for c in rows if not c.ok and c.block)
    soft = sum(1 for c in rows if not c.ok and not c.block)
    return "FAIL" if hard else ("WARN" if soft else "PASS")


def check_tree(root: Path, *, payload: Path | None = None, loaded: list[str] | None = None,
               base_tree: Path | None = None) -> dict:
    """Check a package or bundle root (usr/lib/modules/<release>/...) and optionally a built payload
    (Image.gz, the board tree, initramfs.cpio.gz). Returns rows and facts for an evidence report."""
    trees = sorted(p for p in (root / "usr/lib/modules").iterdir() if p.is_dir() and bc.ANY_RELEASE.fullmatch(p.name))
    if len(trees) != 1:
        raise ValueError(f"expected one release under {root}/usr/lib/modules, found {[t.name for t in trees]}")
    tree = trees[0]
    release = tree.name
    rows: list[Check] = []
    facts: dict = {"release": release}
    config = (tree / "config").read_bytes() if (tree / "config").is_file() else None
    if payload is not None:
        image_gz = (payload / "Image.gz").read_bytes()
    else:
        import gzip
        image_gz = gzip.compress((tree / "vmlinuz").read_bytes(), compresslevel=9, mtime=0)
        facts["image_gz_note"] = "built in memory from vmlinuz as kernel/prepare.py does (gzip -9, mtime 0)"
    r, f = kernel_checks(image_gz, release, config)
    image = f.pop("_image", b"")
    rows += r
    facts["kernel"] = f
    board = payload / bc.TREE if payload is not None else tree / "dtbs/t6050-j716c.dtb"
    if board.is_file():
        r, f = dtb_checks(board.read_bytes())
        rows += [Check(f"{board.name}: {c.name}", c.ok, c.detail, c.block) for c in r]
        facts["dtb"] = dict(f, file=board.name)
    else:
        rows.append(Check("board device tree present", False, str(board)))
    if payload is not None:
        r, f = initramfs_checks((payload / "initramfs.cpio.gz").read_bytes(), release, root)
        rows += r
        facts["initramfs"] = f
    r, f = module_tree_checks(tree, release, loaded or [], base_tree=base_tree)
    rows += r
    facts["modules"] = f
    blobs = [image] + [p.read_bytes() for p in tree.rglob("*.ko*") if p.is_file()]
    r, f = chosen_name_checks(blobs)
    rows += r
    facts["chosen_names"] = f
    pkginfo = root / ".PKGINFO"
    if pkginfo.is_file():
        facts["pkginfo"] = [line for line in pkginfo.read_text().splitlines()
                            if line.startswith(("pkgver", "depend", "conflict", "provides"))]
    return {"release": release, "verdict": summarize(rows),
            "rows": [[c.name, c.ok, c.block, c.detail] for c in rows], "facts": facts}
