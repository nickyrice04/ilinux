#!/usr/bin/env python3
"""Read the ANE driver's limits out of saved sources and packaged modules.

Offline and read-only. Opens regular files only, refuses /dev, /proc and /sys,
and never calls ioctl or mmap. See README.md.

  python3 -I -B anelimits.py table   [--builds DIR] [--labels 58,79,84,main]
  python3 -I -B anelimits.py modules LABEL=DIR [LABEL=DIR ...]
  python3 -I -B anelimits.py report OUT.json LABEL=DIR ...
"""
import hashlib
import json
import os
import re
import stat
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDS = HERE / "sources" / "builds"
ANE = "drivers/accel/ane/"
UAPI = "include/uapi/drm/ane_accel.h"
ACCEL, PROG, PROGH = ANE + "ane_h16_accel.c", ANE + "ane_h16_program.c", ANE + "ane_h16_program.h"
HWX, HWXH, LOADH = ANE + "ane_h16_hwx.c", ANE + "ane_h16_hwx.h", ANE + "ane_h16_load.h"
COLD, TRANS, PLAT = ANE + "ane_fw_cold.c", ANE + "ane_fw_transport.h", ANE + "ane_fw_platform.c"
MAX_FILE = 4 << 20
SIG_MAGIC = b"~Module signature appended~\n"


def read_file(path):
    """Bytes of a regular file of bounded size, never of a device or pseudo file."""
    real = Path(os.path.realpath(path))
    if real.parts[1:2] and real.parts[1] in ("dev", "proc", "sys"):
        raise ValueError(f"refusing {real}")
    if not stat.S_ISREG(os.stat(real).st_mode):
        raise ValueError(f"not a regular file: {real}")
    with open(real, "rb") as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError(f"too large: {real}")
    return data


class Source:
    """One build's driver files, searched by regular expression with line numbers."""

    def __init__(self, root):
        self.root = Path(root)
        self.cache = {}

    def text(self, name):
        if name not in self.cache:
            p = self.root / name
            self.cache[name] = read_file(p).decode() if p.is_file() else ""
        return self.cache[name]

    def code(self, name):
        """The text with comments blanked, so offsets and line numbers stay right."""
        key = "code:" + name
        if key not in self.cache:
            self.cache[key] = re.sub(r"/\*.*?\*/|//[^\n]*",
                                     lambda m: re.sub(r"[^\n]", " ", m.group()),
                                     self.text(name), flags=re.S)
        return self.cache[key]

    def find(self, name, pattern, code=True, start=0, end=None):
        t = self.code(name) if code else self.text(name)
        m = re.compile(pattern, re.S | re.M).search(t, start, len(t) if end is None else end)
        if not m:
            return None
        return m, f"{name.rsplit('/', 1)[-1]}:{t.count(chr(10), 0, m.start()) + 1}"

    def body(self, name, func):
        """(start, end) of a function's braces in the comment-free text."""
        t = self.code(name)
        for m in re.finditer(r"^[A-Za-z_][^\n;{}()]*\b" + re.escape(func) + r"\([^;{}]*\)\s*\{", t, re.M):
            depth, i = 0, m.end() - 1
            while i < len(t):
                depth += {"{": 1, "}": -1}.get(t[i], 0)
                if not depth:
                    return m.end(), i
                i += 1
        return None

    def in_body(self, name, func, pattern):
        span = self.body(name, func)
        return self.find(name, pattern, True, *span) if span else None


SIZES = {f"SZ_{n}{u}": n << s for u, s in (("K", 10), ("M", 20), ("G", 30))
         for n in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)}
SIZES["NSEC_PER_SEC"] = 10 ** 9


def number(expr):
    """Value of a constant made of integers, SZ_* names, + and * only."""
    expr = re.sub(r"\b(0x[0-9a-fA-F]+|\d+)[uUlL]*\b", r"\1", expr.strip().strip("()"))
    total = 0
    for term in expr.split("+"):
        product = 1
        for factor in term.split("*"):
            factor = factor.strip()
            product *= SIZES[factor] if factor in SIZES else int(factor, 0)
        total += product
    return total


def define(src, name, macro):
    hit = src.find(name, r"^#define\s+" + macro + r"[ \t]+([^\n]+)$")
    return (number(hit[0].group(1)), hit[1]) if hit else (None, None)


def h17_target(src):
    """Most surfaces and outputs of an H17 (subtype 9) program, as LOAD enforces them."""
    row = src.find(HWX, r"\{\s*\.subtype = ANE_HWX_SUBTYPE_H17,[^}]*\}")
    top, where = define(src, HWXH, "ANE_H16_SURFACES_MAX")
    if row and top and "max_surfaces = ANE_H16_SURFACES_MAX" in row[0].group() \
            and "max_outputs = ANE_H16_SURFACES_MAX - 1" in row[0].group():
        return (top, top - 1), row[1]
    legacy, where = define(src, HWXH, "ANE_H16_SURFACES")
    one = src.find(PROG, r"seen\[1\] != 1\b")
    if legacy and one:
        return (legacy, 1), one[1]
    return None, None


def firmware_pins(src):
    pins = []
    for m in re.finditer(r"ane_fw_platform ane_t6050_platform\w* = \{(.*?)^\};", src.code(PLAT), re.S | re.M):
        pins += re.findall(r'\.build_name = "([^"]+)"', m.group(1))
    hit = src.find(PLAT, r"ane_fw_platform ane_t6050_platform = \{")
    return sorted(pins), hit[1] if hit else None


def rules(src):
    """key -> (value, anchor). None means the rule found nothing: treat it as unknown."""
    out = {}

    def put(key, hit, value=None):
        out[key] = (None, None) if hit is None else (value(hit[0]) if value else True, hit[1])

    def flag(key, hit, anchor=None):
        out[key] = (bool(hit), hit[1] if hit else anchor)

    put("minor", src.find(ACCEL, r"\.minor = (\d+),"), lambda m: int(m.group(1)))
    put("syncobj", src.find(ACCEL, r"\.driver_features = ([^,]+),"),
        lambda m: "DRIVER_SYNCOBJ_TIMELINE" in m.group(1))
    out["h17_surfaces_outputs"] = h17_target(src)
    out["records"] = define(src, PROGH, "ANE_H16_RECORDS")
    out["hwx_bytes"] = define(src, HWXH, "ANE_H16_HWX_MAX")
    out["program_bytes"] = define(src, LOADH, "ANE_H16_LOAD_BYTES_MAX")
    out["window_bytes"] = define(src, COLD, "ANE_FW_WINDOW")
    banks, where = define(src, PROGH, "ANE_H16_MAX_BANKS")
    out["banks"] = (banks or 1, where or "no bank code")
    put("depth", src.find(PROG, r"static unsigned int execute_depth = (\d+);"), lambda m: int(m.group(1)))
    put("depth_range", src.find(PROG, r"clamp\(execute_depth, (\d)U, (\d)U\)"),
        lambda m: [int(m.group(1)), int(m.group(2))])
    flag("async_one_queue", src.find(ACCEL, r'alloc_ordered_workqueue\("ane-h16-sync"'))
    flag("timeline_ioctl", src.find(ACCEL, r"DRM_IOCTL_DEF_DRV\(ANE_H16_EXEC_TIMELINE"))
    flag("orders_own_jobs", src.find(ACCEL, r"bank_last_fence\[bank\] = dma_fence_get"))
    flag("surface_create", src.find(ACCEL, r"DRM_IOCTL_DEF_DRV\(ANE_H16_SURFACE_CREATE"))
    ext = src.find(ACCEL, r"dma_buf_get\(fds\[i\]\)")
    flag("external_load", ext)
    foreign = src.find(ACCEL, r"dmabuf->ops != &ane_h16_dmabuf_rw_ops")
    out["foreign_dmabuf"] = ("refused" if ext and foreign else "no import" if not ext else None,
                             (foreign or ext or (None, "no dma_buf_get"))[1])
    cap = src.find(ACCEL, r"\.cap_flags = ([^,]+),")
    out["cap_flags"] = (len(re.findall(r"DRM_ANE_CAP_\w+", cap[0].group(1))) if cap else 0,
                        cap[1] if cap else "field absent")
    flag("cpu_access_hooks", src.find(ACCEL, r"\.begin_cpu_access = "))
    nowait = src.in_body(ACCEL, "ane_h16_mmap_entered", r"ane_h16_file_lock\(f, true\)")
    waits = src.in_body(ACCEL, "ane_h16_mmap_entered", r"ane_h16_file_lock\(f, filp->f_flags & O_NONBLOCK\)")
    out["mmap_when_parked"] = ("-EAGAIN" if nowait else "waits" if waits else None,
                               (nowait or waits or (None, None))[1])
    flag("headroom_checks", src.find(HWX, r"ane_mem_has_headroom\("))
    out["firmware_timeout_ns"] = define(src, COLD, "ANE_FW_TIMEOUT_NS")
    out["idle_off_ms"] = define(src, COLD, "ANE_FW_AUTOSUSPEND_MS")
    burst, where = define(src, COLD, "ANE_FW_RECOVER_BURST")
    window, _ = define(src, COLD, "ANE_FW_RECOVER_WINDOW_S")
    out["recoveries"] = ([burst, window], where)
    out["spares"] = ([define(src, PROGH, "ANE_H16_SPARES")[0], define(src, PROGH, "ANE_H16_SPARES_KEEP")[0],
                      define(src, PROGH, "ANE_H16_SPARE_BYTES")[0]], define(src, PROGH, "ANE_H16_SPARES")[1])
    checked = src.in_body(PROG, "h16_take_spare", r"h16_spare_holds\(")
    blind = src.in_body(PROG, "h16_take_spare", r"surface\.size != size")
    out["reuses_changed_code"] = (False if checked else True if blind else None,
                                  (checked or blind or (None, None))[1])
    pins, where = firmware_pins(src)
    out["t6050_firmware"] = (pins, where)
    return out


def comments(src):
    """UAPI comment -> (verdict, comment anchor, code anchor), judged from the same build's code.

    A verdict other than "correct" needs the contradicting code to be found. "absent" means
    the header does not say it, "unknown" that the code pattern was not found.
    """
    out = {}

    def judge(key, phrase, hit, verdict):
        said = src.find(UAPI, phrase.replace(" ", r"[\s*]+"), code=False)
        out[key] = ("absent", None, None) if not said else \
            (verdict if hit else "unknown", said[1], hit[1] if hit else None)

    judge("node appears only after the staged opt-in",
          "node exists only after the staged opt-in reached its program stage",
          src.find(COLD, r"accel node ready; firmware starts on the first request"), "stale")
    judge("an H16 firmware boot takes one program, then -EBUSY",
          "On H16 a firmware boot accepts one program",
          src.in_body(TRANS, "ane_fw_transport_switch_safe", r"chip_family >= 15"), "stale")
    judge("any number of programs, one per file", "accepts any number of programs, one per file",
          src.find(PROGH, r"^#define ANE_H16_RECORDS \d+"), "overstated")
    judge("only H16 (T6041) and H17 (T8140)", r"H16 \(T6041\) and H17 \(T8140\)",
          src.find(PLAT, r"ane_fw_platform ane_t6050_platform = \{"), "incomplete")
    said = src.find(UAPI, r"not[\s*]+poisoned[\s*]+first", code=False)
    fills = [n for n in (ACCEL, PROG, HWX) if re.search(r"poison|memset(16|32|64)?\([^;]*,\s*0x[1-9a-fA-F]",
                                                        src.code(n), re.I)]
    out["copying EXEC poisons outputs first (implied)"] = \
        ("absent", None, None) if not said else ("unknown" if fills else "misleading", said[1],
                                               "no fill in ane_h16_{accel,program,hwx}.c")
    judge("EXEC_SYNC with an out fence returns immediately", "returns immediately with a sync_file fd",
          src.find(ACCEL, r"ret = ane_h16_wait_awake\(a, &wake_held\);\s*if \(ret\)\s*goto fail;"), "overstated")
    judge("mmap never waits, returns -EAGAIN", "mmap\\(\\) never waits for a parked engine",
          src.in_body(ACCEL, "ane_h16_mmap_entered", r"ane_h16_file_lock\(f, true\)"), "correct")
    return out


SCALAR = {"__u8": 1, "__u16": 2, "__u32": 4, "__s32": 4, "__u64": 8, "__s64": 8}


def uapi_ioctls(src):
    """ioctl name -> command number, from the header alone (natural alignment)."""
    text = src.code(UAPI).replace("\\\n", " ")
    macros = {}
    for name, value in re.findall(r"^#define\s+(DRM_ANE_\w+)\s+(\S[^\n]*)$", text, re.M):
        macros[name] = value.strip()

    def dim(token):
        token = token.strip()
        for _ in range(4):
            if re.fullmatch(r"0x[0-9a-fA-F]+|\d+", token):
                return int(token, 0)
            token = macros[token].strip("() ")
            if re.fullmatch(r"\w+ - \w+", token):
                a, b = token.split(" - ")
                return dim(a) - dim(b)
        raise ValueError(token)

    sizes = {}
    for name, body in re.findall(r"^struct (drm_ane_\w+) \{(.*?)^\};", text, re.S | re.M):
        offset = align = 0
        for line in filter(None, (s.strip() for s in body.split(";"))):
            m = re.fullmatch(r"(?:struct\s+)?(\w+)\s+\w+(?:\s*\[([^\]]+)\])?", line)
            size, a = (SCALAR[m.group(1)],) * 2 if m.group(1) in SCALAR else sizes[m.group(1)]
            offset = -(-offset // a) * a + size * (dim(m.group(2)) if m.group(2) else 1)
            align = max(align, a)
        sizes[name] = (-(-offset // align) * align, align)
    found = {}
    for name, rw, nr, arg in re.findall(
            r"^#define DRM_IOCTL_(ANE_\w+)\s+DRM_(IOWR|IOW)\(DRM_COMMAND_BASE \+ (\w+),\s*struct (\w+)\)",
            text, re.M):
        found[name] = {"IOWR": 3, "IOW": 1}[rw] << 30 | sizes[arg][0] << 16 | ord("d") << 8 | 0x40 + dim(nr)
    return found


class Module:
    """The few integers this check needs from an ELF64 little-endian kernel module."""

    def __init__(self, data):
        if data[:6] != b"\x7fELF\x02\x01":
            raise ValueError("not a 64-bit little-endian ELF file")
        self.data = data
        shoff, = struct.unpack_from("<Q", data, 40)
        entsize, count, names = struct.unpack_from("<HHH", data, 58)
        raw = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * entsize) for i in range(count)]
        self.sections = [dict(zip(("name", "type", "flags", "addr", "offset", "size", "link", "info",
                                   "align", "entsize"), r)) for r in raw]
        table = self.sections[names]
        for s in self.sections:
            s["name"] = self.string(table, s["name"])
        self.symbols = []
        for s in self.sections:
            if s["type"] == 2:
                strings = self.sections[s["link"]]
                for off in range(s["offset"], s["offset"] + s["size"], 24):
                    n, info, _, shndx, value, size = struct.unpack_from("<IBBHQQ", data, off)
                    self.symbols.append({"name": self.string(strings, n), "section": shndx,
                                         "value": value, "size": size, "type": info & 15})

    def string(self, section, offset):
        at = section["offset"] + offset
        return self.data[at:self.data.index(b"\0", at)].decode("ascii", "replace")

    def symbol(self, name):
        hits = [s for s in self.symbols if s["name"] == name and 0 < s["section"] < 0xff00]
        return hits[0] if len(hits) == 1 else None

    def content(self, sym):
        s = self.sections[sym["section"]]
        if s["type"] == 8:
            return bytes(sym["size"])
        at = s["offset"] + sym["value"]
        return self.data[at:at + sym["size"]]

    def strings_at(self, sym):
        """offset in sym -> string its relocation points to, for string relocations only."""
        out = {}
        for s in self.sections:
            if s["type"] != 4 or s["info"] != sym["section"]:
                continue
            for off in range(s["offset"], s["offset"] + s["size"], 24):
                where, info, addend = struct.unpack_from("<QQq", self.data, off)
                if not sym["value"] <= where < sym["value"] + sym["size"]:
                    continue
                target = self.symbols[info >> 32]
                sec = self.sections[target["section"]] if target["section"] < len(self.sections) else None
                at = target["value"] + addend
                # Strings may be merged into .rodata; skip code and anything unprintable.
                if sec and sec["type"] == 1 and not sec["flags"] & 4 and 0 <= at < sec["size"]:
                    text = self.string(sec, at)
                    if re.fullmatch(r"[ -~]+", text):
                        out[where - sym["value"]] = text
        return out

    def vermagic(self):
        for s in self.sections:
            if s["name"] == ".modinfo":
                for item in self.data[s["offset"]:s["offset"] + s["size"]].split(b"\0"):
                    if item.startswith(b"vermagic="):
                        return item[9:].split(b" ")[0].decode()
        return None

    def signature_bytes(self):
        """Length of the appended signature. Its presence only: it is not verified."""
        if not self.data.endswith(SIG_MAGIC):
            return 0
        return struct.unpack(">I", self.data[-len(SIG_MAGIC) - 4:-len(SIG_MAGIC)])[0]


def module_facts(directory):
    directory = Path(directory)
    raw = read_file(directory / "ane_t6021.ko")
    main = Module(raw)
    prog_raw = read_file(directory / "ane_h16_program.ko")
    prog = Module(prog_raw)
    table = main.symbol("ane_h16_ioctls")
    entry = 24
    words = main.content(table)
    names = main.strings_at(table)
    ioctls = {}
    for i in range(0, len(words), entry):
        cmd, _ = struct.unpack_from("<II", words, i)
        if cmd:
            ioctls[names.get(i + 16, f"slot {i // entry}")] = cmd
    driver = main.symbol("ane_h16_drm_driver")
    at = [o for o, s in main.strings_at(driver).items() if s == "ane"]
    if len(at) != 1:
        raise ValueError("drm_driver layout not recognised")
    block = main.content(driver)
    major, minor, _ = struct.unpack_from("<iii", block, at[0] - 16)
    features, = struct.unpack_from("<I", block, at[0] + 16)
    count, = struct.unpack_from("<i", block, at[0] + 32)
    if count * entry != table["size"]:
        raise ValueError("drm_driver layout not recognised")
    depth, = struct.unpack("<I", prog.content(prog.symbol("execute_depth")))
    return {"vermagic": main.vermagic(), "major": major, "minor": minor,
            "syncobj": bool(features & 1 << 5), "syncobj_timeline": bool(features & 1 << 6),
            "compute_accel": bool(features & 1 << 7), "execute_depth": depth, "ioctls": ioctls,
            "signature_bytes": [main.signature_bytes(), prog.signature_bytes()],
            "sha256": {"ane_t6021.ko": hashlib.sha256(raw).hexdigest(),
                       "ane_h16_program.ko": hashlib.sha256(prog_raw).hexdigest()}}


ROWS = (
    ("DRM minor (major is 3)", "minor"), ("Surfaces, outputs per H17 program", "h17_surfaces_outputs"),
    ("Loaded programs, whole device", "records"), ("Largest program file", "hwx_bytes"),
    ("Mapped memory per program", "program_bytes"), ("Device address window, shared", "window_bytes"),
    ("Banks per program", "banks"), ("Requests in flight", "depth"), ("Allowed depth", "depth_range"),
    ("Fenced jobs share one ordered queue", "async_one_queue"),
    ("Orders its own fenced jobs", "orders_own_jobs"), ("Timeline syncobj ioctl", "timeline_ioctl"),
    ("Allocates shared surfaces", "surface_create"), ("LOAD binds dma-bufs", "external_load"),
    ("dma-bufs from other drivers", "foreign_dmabuf"), ("Capability flags reported", "cap_flags"),
    ("dma-buf CPU access hooks", "cpu_access_hooks"), ("mmap while the engine is off", "mmap_when_parked"),
    ("Memory headroom checks", "headroom_checks"), ("Firmware reply timeout", "firmware_timeout_ns"),
    ("Idle time before power-off", "idle_off_ms"), ("Recoveries, per seconds", "recoveries"),
    ("Closed memory kept: slots, kept, bytes", "spares"),
    ("Reuses closed memory for different code", "reuses_changed_code"),
    ("T6050 firmware accepted", "t6050_firmware"),
)


def show(key, value):
    if value is None:
        return "unknown"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if key.endswith("_bytes"):
        return f"{value >> 20} MiB"
    if key == "firmware_timeout_ns":
        return f"{value / 1e9:g} s"
    if key == "idle_off_ms":
        return f"{value} ms"
    if key == "spares":
        return f"{value[0]}, {value[1]}, {value[2] >> 20} MiB"
    if isinstance(value, (list, tuple)):
        return ", ".join(map(str, value))
    return str(value)


def table(results):
    labels = list(results)
    lines = ["| Limit | " + " | ".join(labels) + " |", "|---" * (len(labels) + 1) + "|"]
    for title, key in ROWS:
        cells = []
        for label in labels:
            value, where = results[label]["limits"][key]
            cells.append(show(key, value) + (f" `{where}`" if where and ":" in where else ""))
        lines.append(f"| {title} | " + " | ".join(cells) + " |")
    lines += ["", "| UAPI comment | " + " | ".join(labels) + " |", "|---" * (len(labels) + 1) + "|"]
    for key in results[labels[0]]["comments"]:
        cells = []
        for label in labels:
            verdict, said, code = results[label]["comments"][key]
            cells.append(verdict + (f" `{said}`" if said else "") + (f" vs `{code}`" if code and ":" in code else ""))
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def analyse(root, labels):
    out = {}
    for label in labels:
        src = Source(Path(root) / label)
        if not src.text(UAPI):
            raise SystemExit(f"no saved source for {label}")
        out[label] = {"limits": rules(src), "comments": comments(src), "ioctls": uapi_ioctls(src)}
    return out


def compare_module(facts, result):
    """Differences between a packaged module and the source that should have built it."""
    bad = []
    if (facts["major"], facts["minor"]) != (3, result["limits"]["minor"][0]):
        bad.append("version")
    if facts["syncobj_timeline"] != result["limits"]["syncobj"][0]:
        bad.append("syncobj")
    if facts["execute_depth"] != result["limits"]["depth"][0]:
        bad.append("execute_depth")
    for name, cmd in facts["ioctls"].items():
        if result["ioctls"].get(name) != cmd:
            bad.append(f"ioctl {name}")
    return bad


def main(argv):
    root, labels = BUILDS, ["58", "79", "84", "main"]
    if len(argv) < 2:
        raise SystemExit(__doc__)
    mode, rest = argv[1], argv[2:]
    if mode == "table":
        while rest:
            key, value = rest[0], rest[1]
            root, labels = (Path(value), labels) if key == "--builds" else (root, value.split(","))
            rest = rest[2:]
        print(table(analyse(root, labels)))
        return 0
    if mode not in ("modules", "report"):
        raise SystemExit(__doc__)
    out = rest.pop(0) if mode == "report" else None
    pairs = [p.split("=", 1) for p in rest]
    results = analyse(root, list(dict.fromkeys(labels + [p[0] for p in pairs])))
    failed, modules = 0, {}
    for label, directory in pairs:
        facts = module_facts(directory)
        facts["differs_from_source"] = compare_module(facts, results[label])
        failed |= bool(facts["differs_from_source"])
        modules[label] = facts
        print(f"{label}: {facts['vermagic']} ane {facts['major']}.{facts['minor']} "
              f"depth {facts['execute_depth']} syncobj {facts['syncobj_timeline']} "
              f"ioctls {len(facts['ioctls'])} signature {facts['signature_bytes']} "
              f"differs {facts['differs_from_source'] or 'no'}")
        for name, cmd in facts["ioctls"].items():
            print(f"  {name:<24} {cmd:#010x}")
    if out:
        target = Path(out).resolve()
        if HERE not in target.parents:
            raise SystemExit("the report must stay inside this directory")
        target.write_text(json.dumps({"builds": results, "modules": modules}, indent=1) + "\n")
    return failed


if __name__ == "__main__":
    sys.exit(main(sys.argv))
