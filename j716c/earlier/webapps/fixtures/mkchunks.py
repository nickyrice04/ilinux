#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Turn the IVF (VP9, AV1) and Annex B (H.264) fixtures into chunks.js for the
WebCodecs page: one entry per shown frame with timestamp (us), key flag and
base64 data, plus the codec string read from the bitstream itself.

  python3 -I -B mkchunks.py FIXTUREDIR > chunks.js

Pages load it with <script src>, so no fetch() of file:// URLs is needed.
Fails (exit 1) if a stream is not 60 frames with key frames at 0 and 30.
"""
import base64
import json
import struct
import sys
from pathlib import Path

FPS, FRAMES, KEYS = 30, 60, [0, 30]


def ivf(path):
    data = Path(path).read_bytes()
    if data[:4] != b"DKIF":
        raise SystemExit(f"{path}: not IVF")
    hdr_len = struct.unpack_from("<H", data, 6)[0]
    fourcc = data[8:12].decode()
    w, h, den, num = struct.unpack_from("<HHII", data, 12)
    off, frames = hdr_len, []
    while off + 12 <= len(data):
        size, pts = struct.unpack_from("<IQ", data, off)
        frames.append((round(pts * num * 1_000_000 / den), data[off + 12:off + 12 + size]))
        off += 12 + size
    return fourcc, w, h, frames


def vp9_key(p):
    b = p[0]
    return (b >> 6) == 2 and not (b >> 3) & 1 and not (b >> 2) & 1  # marker, !show_existing, frame_type 0


def leb128(buf, off):
    val, i = 0, 0
    while True:
        byte = buf[off + i]
        val |= (byte & 0x7F) << (7 * i)
        i += 1
        if not byte & 0x80:
            return val, i


def av1_obus(tu):
    off = 0
    while off < len(tu):
        h = tu[off]
        typ, ext, has_size = (h >> 3) & 0xF, (h >> 2) & 1, (h >> 1) & 1
        hl = 1 + ext
        if has_size:
            size, n = leb128(tu, off + hl)
            hl += n
        else:
            size = len(tu) - off - hl
        yield typ, tu[off + hl:off + hl + size]
        off += hl + size


class Bits:
    def __init__(self, b):
        self.b, self.i = b, 0

    def f(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.b[self.i // 8] >> (7 - self.i % 8)) & 1)
            self.i += 1
        return v


def av1_codec(seq):
    r = Bits(seq)
    profile, _still, reduced = r.f(3), r.f(1), r.f(1)
    tier = 0
    if reduced:
        level = r.f(5)
    else:
        if r.f(1):  # timing_info_present_flag: not produced by these settings
            return f"av01.{profile}.00M.08"
        r.f(1)  # initial_display_delay_present_flag
        r.f(5)  # operating_points_cnt_minus_1
        r.f(12)  # operating_point_idc[0]
        level = r.f(5)
        if level > 7:
            tier = r.f(1)
    return f"av01.{profile}.{level:02d}{'H' if tier else 'M'}.08"


def annexb_units(data):
    """Split Annex B into NAL units (without start codes)."""
    starts, i = [], 0
    while True:
        j = data.find(b"\x00\x00\x01", i)
        if j < 0:
            break
        starts.append(j + 3)
        i = j + 3
    units = []
    for k, s in enumerate(starts):
        e = starts[k + 1] - 3 if k + 1 < len(starts) else len(data)
        unit = data[s:e]
        while unit.endswith(b"\x00"):  # the zero of a following 4-byte start code
            unit = unit[:-1]
        units.append(unit)
    return units


def h264(path):
    aus, sps = [], None
    for u in annexb_units(Path(path).read_bytes()):
        t = u[0] & 0x1F
        if t == 9 or not aus:
            aus.append([])
        aus[-1].append(u)
        if t == 7 and sps is None:
            sps = u
    codec = "avc1.%02X%02X%02X" % (sps[1], sps[2], sps[3])
    frames = []
    for i, au in enumerate(aus):
        data = b"".join(b"\x00\x00\x00\x01" + u for u in au)
        frames.append((round(i * 1_000_000 / FPS), data, any((u[0] & 0x1F) == 5 for u in au)))
    return codec, frames


def entry(codec, frames, extra=None):
    keys = [i for i, f in enumerate(frames) if f[2]]
    if len(frames) != FRAMES or keys != KEYS:
        raise SystemExit(f"{codec}: {len(frames)} frames, key frames {keys} (want {FRAMES}, {KEYS})")
    e = {"codec": codec, "frames": len(frames), "key_frames": keys,
         "chunks": [[ts, 1 if key else 0, base64.b64encode(d).decode()] for ts, d, key in frames]}
    e.update(extra or {})
    return e


def main(d):
    d = Path(d)
    out = {"meta": {"width": 256, "height": 144, "fps": FPS, "frames": FRAMES,
                    "pattern": "rows 0-63: bit k of the frame index in 32-px block k (white = 1); "
                               "rows 64-79 grey 128; rows 80-143 red, green, blue, white patches of 64 px"}}
    fourcc, w, h, fr = ivf(d / "clip-vp9.ivf")
    out["vp9"] = entry("vp09.00.10.08", [(ts, p, vp9_key(p)) for ts, p in fr], {"container": "ivf/" + fourcc})
    fourcc, w, h, fr = ivf(d / "clip-av1.ivf")
    seq = next(obu for typ, obu in av1_obus(fr[0][1]) if typ == 1)
    av1 = [(ts, p, any(typ == 1 for typ, _ in av1_obus(p))) for ts, p in fr]
    out["av1"] = entry(av1_codec(seq), av1, {"container": "ivf/" + fourcc})
    codec, fr = h264(d / "clip-h264.264")
    out["h264"] = entry(codec, fr, {"container": "annexb", "avc": {"format": "annexb"}})
    print("// SPDX-License-Identifier: MIT")
    print("// Generated by mkchunks.py from the synthetic fixtures; see make_fixtures.sh.")
    print("window.FIXTURES = " + json.dumps(out, separators=(",", ":")) + ";")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
