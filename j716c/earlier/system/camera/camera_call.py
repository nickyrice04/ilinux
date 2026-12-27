#!/usr/bin/env python3
"""Rehearse which camera sizes a call can pick on this laptop, from files only.

  camera_call.py sizes DTB...    sizes offered before and after the first stream
  camera_call.py calls DTB...    what a browser would open for common requests
  camera_call.py tuning FILE     would the driver accept this tuning file?

It opens only the files you name. It never opens a camera, a browser or a service.
The rules are hand-written from the driver and Chromium source in reference/.
"""
import os
import stat
import struct
import sys
from math import gcd, inf

RATES = (30, 25, 24, 20, 15)                # isp-v4l2.c isp_frame_rates[]
CALL_SIZES = ((640, 480), (1280, 720), (1920, 1080), (1080, 1920), (1760, 1328),
              (1328, 1760), (1552, 1552), (1280, 960), (960, 1280))
DEFAULT_W, DEFAULT_H, DEFAULT_FPS = 640, 480, 30  # media_stream_video_source.h
TUNING_SIZE, TUNING_MAGIC = 0x6FF4, 0x22240106    # isp-cam.c, imx958-uw row
MAX_DTB = 4 << 20


class Preset(tuple):
    """(config, input (w, h), output (w, h), crop (x, y, w, h))"""
    config, input, output, crop = (property(lambda s, i=i: s[i]) for i in range(4))


# Device tree ---------------------------------------------------------------

def dtb_nodes(data):
    """Yield (path, properties) in tree order from a flattened device tree."""
    if len(data) < 40:
        raise ValueError("too short for a device tree")
    magic, total, structs, strings, _, version, _, _, strings_len, structs_len = \
        struct.unpack_from(">10I", data)
    if magic != 0xD00DFEED or version < 17:
        raise ValueError("not a version 17 device tree")
    if total > len(data) or structs + structs_len > total or strings + strings_len > total:
        raise ValueError("device tree is cut short")
    names = data[strings:strings + strings_len]
    pos, end, path, nodes = structs, structs + structs_len, [], []
    while pos + 4 <= end:
        token, = struct.unpack_from(">I", data, pos)
        pos += 4
        if token == 1:
            stop = data.index(b"\0", pos, end)
            path.append(data[pos:stop].decode("ascii"))
            nodes.append(("/".join(path) or "/", {}))
            path_props = nodes[-1][1]
            pos = (stop + 4) & ~3
        elif token == 2:
            path.pop()
        elif token == 3:
            length, name = struct.unpack_from(">2I", data, pos)
            pos += 8
            if pos + length > end or name >= len(names):
                raise ValueError("property runs past the end")
            path_props[names[name:names.index(b"\0", name)].decode("ascii")] = data[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 9:
            if path:
                raise ValueError("unbalanced nodes")
            return nodes
        elif token != 4:
            raise ValueError("unknown token")
    raise ValueError("no end marker")


def cells(value, count):
    if len(value) != 4 * count:
        raise ValueError("unexpected property length")
    return struct.unpack(f">{count}I", value)


def dtb_presets(data):
    """The camera's size presets, in the order the driver reads them."""
    nodes = dtb_nodes(data)
    isp = [path for path, props in nodes if b"apple,isp" in props.get("compatible", b"").split(b"\0")]
    if len(isp) != 1:
        raise ValueError(f"expected one camera processor, found {len(isp)}")
    prefix = isp[0] + "/sensor-presets/"
    return [Preset((cells(p["apple,config-index"], 1)[0], cells(p["apple,input-size"], 2),
                    cells(p["apple,output-size"], 2), cells(p["apple,crop"], 4)))
            for path, p in nodes if path.startswith(prefix)]


# Driver --------------------------------------------------------------------

def size_from_crop(source, size):
    """isp_size_from_crop(): largest centred crop of this shape, never enlarged."""
    (iw, ih), (x, y, cw, ch), (w, h) = source.input, source.crop, size
    if not w or not h or (w | h) & 1 or not cw or not ch or (x | y) & 1 or \
            cw > 16384 or ch > 16384 or x > iw or cw > iw - x or y > ih or ch > ih - y:
        return None
    divisor = gcd(w, h)
    aw, ah = w // divisor, h // divisor
    scale = min(cw // aw, ch // ah) & ~1
    if scale < divisor:
        return None
    nw, nh = aw * scale, ah * scale
    return Preset((source.config, source.input, (w, h),
                   (x + ((cw - nw) // 2 & ~1), y + ((ch - nh) // 2 & ~1), nw, nh)))


def add_call_sizes(presets):
    """isp_add_call_sizes(): what the driver adds once it has detected the camera.

    Leaves out 79's full-frame step, which needs sensor configs this board never reads.
    """
    out = list(presets)

    def append(size):
        if any(p.output == size for p in out):
            return
        found = [c for c in (size_from_crop(p, size) for p in presets) if c]
        if found:
            out.append(max(found, key=lambda c: c.crop[2] * c.crop[3]))

    for size in CALL_SIZES:
        append(size)
    sides = [min(p.crop[2:]) & ~1 for p in presets]
    side = max((s for p, s in zip(presets, sides) if size_from_crop(p, (s, s))), default=0)
    append((side, side))
    return out


def nearest(presets, size):
    """isp_select_preset(): what a program gets when it sets a size directly."""
    return min(presets, key=lambda p: abs(p.output[0] - size[0]) + abs(p.output[1] - size[1])).output


# Browser -------------------------------------------------------------------

def distance(a, b):
    return 0.0 if abs(a - b) <= 1e-5 else abs(a - b) / max(abs(a), abs(b))


def limits(rule, low, high):
    return (max(low, rule.get("exact", rule.get("min", low))),
            min(high, rule.get("exact", rule.get("max", high))))


def track_size(native, box, ideal):
    """SelectClosestPointToIdeal() for width and height rules (no aspectRatio)."""
    (w0, w1), (h0, h1) = box
    aspect = native[0] / native[1]
    clamp = lambda v, lo, hi: min(max(v, lo), hi)
    iw, ih = ideal
    if iw is None and ih is None:
        lo, hi = max(w0, h0 * aspect), min(w1, h1 * aspect)
        if lo <= hi:
            w = clamp(native[0], lo, hi)
            h = w / aspect
        else:
            w, h = (w1, h0) if w1 / h0 < aspect else (w0, h1)
    elif ih is None:
        w = clamp(iw, w0, w1)
        h = clamp(w / aspect, h0, h1)
    elif iw is None:
        h = clamp(ih, h0, h1)
        w = clamp(h * aspect, w0, w1)
    else:
        w, h = clamp(iw, w0, w1), clamp(ih, h0, h1)
    return int(w + 0.5), int(h + 0.5)


def browser_choice(sizes, request=None):
    """SelectSettingsVideoDeviceCapture() for one camera.

    Returns (opened size, fps, delivered size), or the name of the rule that failed.
    """
    request = request or {}
    unknown = set(request) - {"width", "height", "frameRate", "resizeMode"}
    if unknown:
        raise ValueError(f"not modelled: {sorted(unknown)}")
    width, height, fps, resize = (request.get(k, {}) for k in ("width", "height", "frameRate", "resizeMode"))
    best, failed = (inf,), None
    result = None
    for size in sizes:
        for rate in RATES:
            may_scale, may_native = resize.get("exact") != "none", resize.get("exact") != "crop-and-scale"
            wide, high = limits(width, 1, size[0]), limits(height, 1, size[1])
            if not may_scale:
                wide = (max(wide[0], size[0]), wide[1])
                high = (max(high[0], size[1]), high[1])
            if wide[0] > wide[1]:
                failed = "width"
                continue
            if high[0] > high[1]:
                failed = "height"
                continue
            slow, fast = limits(fps, 0, 1000)
            if slow > rate or fast < 1 or slow > fast:
                failed = "frameRate"
                continue
            top_rate = min(fast, rate)
            got_rate = min(rate, min(max(fps.get("ideal", fast), slow, 1), fast))

            def fitness(w, h, mode):
                wanted = resize.get("ideal")
                return sum(distance(value, rule["ideal"]) for value, rule in
                           ((w, width), (h, height), (got_rate, fps)) if "ideal" in rule) + \
                    (wanted is not None and wanted != mode)

            scaled = track_size(size, (wide, high), (width.get("ideal"), height.get("ideal")))
            with_scale = fitness(*scaled, "crop-and-scale") if may_scale else inf
            native_ok = limits(width, 1, inf)[0] <= size[0] <= limits(width, 1, inf)[1] and \
                limits(height, 1, inf)[0] <= size[1] <= limits(height, 1, inf)[1]
            without = fitness(*size, "none") if may_native and native_ok else inf
            delivered = size if without <= with_scale else scaled

            def far(rule, lo, hi, value):
                return distance(value, min(max(rule["ideal"], lo), hi) if "ideal" in rule else hi)

            score = (min(without, with_scale),
                     far(width, *wide, size[0]) + far(height, *high, size[1]) +
                     far(fps, max(slow, 1), top_rate, rate),
                     (size[0] - DEFAULT_W) ** 2 + (size[1] - DEFAULT_H) ** 2,
                     distance(rate, DEFAULT_FPS))
            if score < best:
                best, result = score, (size, rate, delivered)
    return result or failed


def box(rule, w, h):
    return {"width": {rule: w}, "height": {rule: h}}


REQUESTS = (
    ("no size", {}),
    ("prefers 640x480", box("ideal", 640, 480)),
    ("prefers 1280x720", box("ideal", 1280, 720)),
    ("prefers 1920x1080", box("ideal", 1920, 1080)),
    ("at least 1280x720", box("min", 1280, 720)),
    ("exactly 1280x720", box("exact", 1280, 720)),
    ("exactly 1280x720, no scaling", {**box("exact", 1280, 720), "resizeMode": {"exact": "none"}}),
    ("exactly 640x480, no scaling", {**box("exact", 640, 480), "resizeMode": {"exact": "none"}}),
    ("prefers 60 fps", {"frameRate": {"ideal": 60}}),
    ("at least 60 fps", {"frameRate": {"min": 60}}),
    ("at least 3840x2160", box("min", 3840, 2160)),
)


def fixed_size_ok(sizes, size):
    """A PipeWire client that accepts one size only: v4l2-utils.c filter_framesize()."""
    return size in sizes


# Tuning file ---------------------------------------------------------------

def tuning_verdict(size, head):
    """isp_ch_load_setfile(): size is None when the file is missing."""
    if size is None:
        return "missing", "the camera works without its tuning"
    if size < TUNING_SIZE:
        return "too short", "the camera will not start"
    if head != struct.pack(">I", TUNING_MAGIC):
        return "wrong version", "the camera will not start"
    return "accepted", "size and version match; contents not checked"


def tuning_file(path):
    """Reads the size and first four bytes only, and never prints them."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
    except FileNotFoundError:
        return tuning_verdict(None, b"")
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        return tuning_verdict(info.st_size, os.read(fd, 4))
    finally:
        os.close(fd)


# Command line --------------------------------------------------------------

def show(size):
    return f"{size[0]}x{size[1]}"


def describe(choice):
    if isinstance(choice, str):
        return f"fails ({choice})"
    opened, rate, got = choice
    return f"{show(opened)}@{rate}" + ("" if got == opened else f", scaled to {show(got)}")


def read_dtb(path):
    with open(path, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("not a regular file")
        data = f.read(MAX_DTB + 1)
    if len(data) > MAX_DTB:
        raise ValueError("too large for a device tree")
    return dtb_presets(data)


def main(args):
    if len(args) < 2 or args[0] not in ("sizes", "calls", "tuning"):
        print(__doc__.strip())
        return 2
    status = 0
    for path in args[1:]:
        try:
            if args[0] == "tuning":
                verdict, meaning = tuning_file(path)
                print(f"{verdict}: {meaning}")
                status |= verdict not in ("accepted", "missing")
                continue
            before = read_dtb(path)
        except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
            print(f"{path}: cannot read: {error}", file=sys.stderr)
            status = 1
            continue
        after = add_call_sizes(before)
        print(path)
        if args[0] == "sizes":
            for label, presets in (("before first stream", before), ("after first stream", after)):
                print(f"  {label}: " + ", ".join(show(p.output) for p in presets))
            continue
        for name, request in REQUESTS:
            old, new = (describe(browser_choice([p.output for p in ps], request)) for ps in (before, after))
            print(f"  {name:30} {old:34} | {new}")
    return int(status)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
