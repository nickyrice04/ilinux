"""Offline arithmetic for the build 58 internal panel colour path.

Every number here comes from declared encodings: what the compositor writes,
what the driver labels it as, and an ideal Display P3 panel that obeys the
label. Nothing here describes the real panel's accuracy or calibration.
"""
from math import atan2, cos, degrees, exp, hypot, radians, sin, sqrt

D65 = (0.3127, 0.3290)
PRIMARIES = {
    "srgb": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
    "p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060)),
    "bt2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046)),
}


def mul(m, v):
    return tuple(sum(m[r][c] * v[c] for c in range(3)) for r in range(3))


def matmul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def inverse(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        raise ValueError("singular primaries")
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def xyz(x, y):
    return (x / y, 1.0, (1 - x - y) / y)


def to_xyz(name):
    columns = [xyz(*p) for p in PRIMARIES[name]]
    m = [[columns[c][r] for c in range(3)] for r in range(3)]
    scale = mul(inverse(m), xyz(*D65))
    return [[m[r][c] * scale[c] for c in range(3)] for r in range(3)]


XYZ = {name: to_xyz(name) for name in PRIMARIES}
CONVERT = {(a, b): matmul(inverse(XYZ[b]), XYZ[a]) for a in XYZ for b in XYZ}


def decode(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def encode(v):
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def clip(v):
    return min(1.0, max(0.0, v))


def convert(code, source, target, bits=None):
    """Move code values between primaries, clipping out-of-range channels."""
    if source != target:
        linear = mul(CONVERT[source, target], [decode(v) for v in code])
        code = tuple(encode(clip(v)) for v in linear)
    if bits:
        top = (1 << bits) - 1
        code = tuple(round(v * top) / top for v in code)
    return tuple(code)


def light(code, primaries):
    return mul(XYZ[primaries], [decode(v) for v in code])


def chromaticity(value):
    total = sum(value)
    return (value[0] / total, value[1] / total) if total else D65


def lab(value):
    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = (f(max(0.0, v) / w) for v, w in zip(value, xyz(*D65)))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(one, two):
    """CIEDE2000 between two CIELAB values."""
    (l1, a1, b1), (l2, a2, b2) = one, two
    mean = (hypot(a1, b1) + hypot(a2, b2)) / 2
    g = 0.5 * (1 - sqrt(mean ** 7 / (mean ** 7 + 25 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = hypot(a1, b1), hypot(a2, b2)
    h1 = degrees(atan2(b1, a1)) % 360 if c1 else 0.0
    h2 = degrees(atan2(b2, a2)) % 360 if c2 else 0.0
    dh = 0.0
    if c1 * c2:
        dh = (h2 - h1 + 180) % 360 - 180
    dl, dc = l2 - l1, c2 - c1
    dH = 2 * sqrt(c1 * c2) * sin(radians(dh / 2))
    lm, cm = (l1 + l2) / 2, (c1 + c2) / 2
    if not c1 * c2:
        hm = h1 + h2
    elif abs(h1 - h2) <= 180:
        hm = (h1 + h2) / 2
    else:
        hm = (h1 + h2 + 360) / 2 if h1 + h2 < 360 else (h1 + h2 - 360) / 2
    t = (1 - 0.17 * cos(radians(hm - 30)) + 0.24 * cos(radians(2 * hm))
         + 0.32 * cos(radians(3 * hm + 6)) - 0.20 * cos(radians(4 * hm - 63)))
    turn = 30 * exp(-((hm - 275) / 25) ** 2)
    rc = 2 * sqrt(cm ** 7 / (cm ** 7 + 25 ** 7))
    sl = 1 + 0.015 * (lm - 50) ** 2 / sqrt(20 + (lm - 50) ** 2)
    sc, sh = 1 + 0.045 * cm, 1 + 0.015 * cm * t
    rt = -sin(radians(2 * turn)) * rc
    return sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dH / sh) ** 2
                + rt * (dc / sc) * (dH / sh))


# --- contracts read from the saved sources; sources.py checks each of them ---

def compositor(preset, edid="p3", bt2020_sink=True, fixed_name_check=False):
    """Hyprland 0.56.2: (primaries it draws in, Colorspace it signals).

    `edid` keeps the name BT.2020 beside the EDID primaries, and 0.56.2 tests
    only the name, so it signals BT.2020 while drawing in the EDID primaries.
    `fixed_name_check` is the later upstream test.
    """
    drawn = {"srgb": "srgb", "dp3": "p3", "edid": edid, "wide": "bt2020"}[preset]
    named_2020 = preset == "wide" or (preset == "edid" and not fixed_name_check)
    return drawn, "BT2020_RGB" if bt2020_sink and named_2020 else "Default"


def surface_tag(colorspace, driver="58", firmware=27):
    """The label an internal panel's SDR RGB surface gets."""
    if firmware < 27:
        return "p3"
    if driver == "follow" and colorspace == "BT2020_RGB":
        return "bt2020"
    return "bt709"


# How the firmware might read the index 2 that the driver names BT.709.
READINGS = {"as named": "srgb", "unconverted": "p3"}


def shown(code, content, drawn, tag, bits=None, reading="as named"):
    """Light from an ideal P3 panel after both conversions."""
    frame = convert(code, content, drawn, bits)
    labelled = READINGS[reading] if tag == "bt709" else {"p3": "p3", "bt2020": "bt2020"}[tag]
    return light(convert(frame, labelled, "p3"), "p3")


def error(code, content, drawn, tag, **options):
    return delta_e(lab(light(code, content)), lab(shown(code, content, drawn, tag, **options)))


def cube(steps=9):
    levels = [i / (steps - 1) for i in range(steps)]
    return [(r, g, b) for r in levels for g in levels for b in levels]


def summary(content, drawn, tag, colours=None, **options):
    values = sorted(error(c, content, drawn, tag, **options) for c in colours or cube())
    return {"median": round(values[len(values) // 2], 2),
            "p95": round(values[int(len(values) * 0.95)], 2),
            "max": round(values[-1], 2),
            "over_2_percent": round(100 * sum(v > 2 for v in values) / len(values), 1)}
