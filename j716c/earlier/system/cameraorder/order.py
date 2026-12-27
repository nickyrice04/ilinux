#!/usr/bin/env python3
"""Which size do apps open when they don't insist on one? Made-up camera, no device.

  order.py          compare today's driver, the two fixes and each idea for a version C
  order.py calls    what a browser page gets on its first call, per request

Hand-written from the driver, Chromium, PipeWire and OBS source named in SOURCES.txt.
"""
import sys
from math import fabs, gcd, hypot, inf, isfinite

FULL, VGA, HD = (1920, 1080), (640, 480), (1280, 720)
RATES = (30, 25, 24, 20, 15)
CALL_SIZES = (VGA, HD, FULL, (1080, 1920), (1760, 1328), (1328, 1760), (1552, 1552), (1280, 960), (960, 1280))
BOARD = ((1920, 2160), (0, 0, 1920, 1080), FULL)  # input, crop, output: t6050-isp.dtsi preset0


# Driver --------------------------------------------------------------------

def cut(preset, size):
    """isp_size_from_crop()"""
    (iw, ih), (x, y, cw, ch), _ = preset
    w, h = size
    if not w or not h or w % 2 or h % 2 or not cw or not ch or x % 2 or y % 2 or max(cw, ch) > 16384 \
            or x + cw > iw or y + ch > ih:
        return None
    unit = gcd(w, h)
    scale = min(cw * unit // w, ch * unit // h) // 2 * 2
    if scale < unit:
        return None
    nw, nh = w // unit * scale, h // unit * scale
    return preset[0], (x + (cw - nw) // 4 * 2, y + (ch - nh) // 4 * 2, nw, nh), size


def derive(presets):
    """isp_add_call_sizes(), run after the first stream today and before registration with fix B."""
    square = max((side for p in presets for side in [min(p[1][2:]) // 2 * 2] if cut(p, (side, side))), default=0)
    out = list(presets)
    for size in (*CALL_SIZES, (square, square)):
        cuts = [c for c in (cut(p, size) for p in presets) if c]
        if cuts and all(p[2] != size for p in out):
            out.append(max(cuts, key=lambda c: c[1][2] * c[1][3]))
    return out


class Camera:
    """The parts of isp-v4l2.c that an app can see. Sizes are in the driver's order."""

    def __init__(self, sizes, after=None, unlisted=(), stepwise=()):
        self.sizes, self.after = list(sizes), list(after or sizes)
        self.unlisted, self.stepwise = list(unlisted), set(stepwise)
        self.current = self.sizes[0]      # apple_isp_setup_video(): presets[0]
        self.browser = None               # the size a browser tab is holding open

    def list(self):
        return list(self.sizes)           # VIDIOC_ENUM_FRAMESIZES

    def rates(self, size):                # VIDIOC_ENUM_FRAMEINTERVALS; None is EINVAL
        return RATES if size in self.sizes else None

    def set(self, size):                  # VIDIOC_S_FMT: isp_select_preset(), and it stays set
        choices = self.sizes + self.unlisted
        self.current = min(choices, key=lambda s: abs(s[0] - size[0]) + abs(s[1] - size[1])) \
            if size[0] and size[1] else self.sizes[0]
        return self.current

    def stream(self):                     # the first stream detects the camera
        self.sizes = list(self.after)


# Chromium ------------------------------------------------------------------

def chromium_formats(camera):
    """Lists afresh for each request on Linux, unless a tab already holds the camera."""
    if camera.browser:                    # GetVideoInputFormats(try_in_use_first=true)
        return [camera.browser]
    formats = {(size, rate) for size in camera.list() if size not in camera.stepwise
               for rate in camera.rates(size)}
    # ConsolidateCaptureFormats(): the driver's order ends here.
    return sorted(formats, key=lambda f: (f[0][0] * f[0][1], -f[0][0], -f[1]))


def near(a, b):
    return fabs(a - b) <= 1e-5 or fabs(a - b) <= 1e-5 * min(fabs(a), fabs(b))


def distance(a, b):
    return 0.0 if fabs(a - b) <= 1e-5 else fabs(a - b) / max(fabs(a), fabs(b))


def bounds(rule, low, high):
    return max(low, rule.get("exact", rule.get("min", low))), min(high, rule.get("exact", rule.get("max", high)))


class Box:
    """ResolutionSet: a width range, a height range and a shape range."""

    def __init__(self, w, h, a):
        self.w, self.h, self.a = w, h, a

    def meet(self, w=(0, inf), h=(0, inf), a=(0, inf)):
        both = lambda p, q: (max(p[0], q[0]), min(p[1], q[1]))
        return Box(both(self.w, w), both(self.h, h), both(self.a, a))

    def shapes(self):
        return self.w[0] / self.h[1], self.w[1] / self.h[0] if self.h[0] else inf

    def empty(self):
        """The first rule that leaves nothing, in Chromium's order."""
        if self.w[0] > self.w[1] or self.w[1] <= 0:
            return "width"
        if self.h[0] > self.h[1] or self.h[1] <= 0:
            return "height"
        (low, high), (thin, wide) = self.a, self.shapes()
        over = lambda p, q: p > q and not (isfinite(p) and isfinite(q) and near(p, q))
        return "aspectRatio" if over(low, high) or over(low, wide) or over(thin, high) else None

    def holds(self, p):
        w, h = p
        if not (self.w[0] <= w <= self.w[1] and self.h[0] <= h <= self.h[1]):
            return False
        a = w / h if h else inf
        return (a >= self.a[0] or near(a, self.a[0])) and (a <= self.a[1] or near(a, self.a[1]))

    def corners(self):
        (w0, w1), (h0, h1) = self.w, self.h
        low, high = (r if isfinite(r) and r > 0 else None for r in self.a)
        points = [(w0, h0)]
        points += [(w0, w0 / r) for r in (high, low) if r] + [(w0, h1)]
        points += [(h1 * r, h1) for r in (low, high) if r] + [(w1, h1)]
        points += [(w1, w1 / r) for r in (low, high) if r] + [(w1, h0)]
        points += [(h0 * r, h0) for r in (high, low) if r]
        out = []
        for p in points:
            if self.holds(p) and (not out or (out[-1] != p and out[0] != p)):
                out.append(p)
        return out

    def closest(self, p):
        if self.holds(p):
            return p
        c = self.corners()
        return min((on_segment(p, c[i], c[(i + 1) % len(c)]) for i in range(len(c))),
                   key=lambda q: hypot(q[0] - p[0], q[1] - p[1]))

    def shaped(self, a, native):
        """SelectClosestPointToIdealAspectRatio()"""
        line, (w, h) = self.meet(a=(a, a)), native
        if not line.empty():
            pick = line.closest
        else:
            ends = self.nearest(lambda p: p[0] / p[1], a)
            a = ends[0][0] / ends[0][1]
            pick = lambda p: on_segment(p, ends[0], ends[-1])
        one, two = pick((h * a, h)), pick((w, w / a))
        return one if one[0] * one[1] > two[0] * two[1] else two

    def nearest(self, key, value):
        c = self.corners()
        best = min(fabs(key(p) - value) for p in c)
        return [p for p in c if fabs(key(p) - value) == best]

    def ideal(self, rules, native):
        """SelectClosestPointToIdeal()"""
        w, h, a = (rules.get(k, {}).get("ideal") for k in ("width", "height", "aspectRatio"))
        shape = native[0] / native[1]
        if w is None and h is None:
            return self.shaped(shape if a is None else a, native)
        if (w is None) + (h is None) + (a is None) == 2:
            axis, value = (0, w) if h is None else (1, h)
            line = self.meet(**{"wh"[axis]: (value, value)})
            full = lambda v: (v, v / shape) if axis == 0 else (v * shape, v)
            if not line.empty():
                return line.closest(full(value))
            ends = self.nearest(lambda p: p[axis], value)
            return on_segment(full(ends[0][axis]), ends[0], ends[-1])
        return self.closest((h * a if w is None else w, w / a if h is None else h))


def on_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if not dx and not dy:
        return a
    m = min(1, max(0, (dx * (p[0] - a[0]) + dy * (p[1] - a[1])) / (dx * dx + dy * dy)))
    return a[0] + m * dx, a[1] + m * dy


def chromium_pick(formats, rules=None, default=(640, 480, 30)):
    """SelectSettingsVideoDeviceCapture() for one camera: (opened, fps, delivered) or the failed rule."""
    rules = rules or {}
    if set(rules) - {"width", "height", "aspectRatio", "frameRate", "resizeMode"}:
        raise ValueError("not modelled")
    width, height, shape, fps, resize = (rules.get(k, {}) for k in (
        "width", "height", "aspectRatio", "frameRate", "resizeMode"))
    best, result, failed = None, None, None
    for size, rate in formats:
        exact = resize.get("exact")
        want = Box(bounds(width, 0, inf), bounds(height, 0, inf), bounds(shape, 0, inf))
        box = Box((1, size[0]), (1, size[1]), (0, inf)).meet(want.w, want.h, want.a)
        if exact == "none":
            box = box.meet((size[0], size[0]), (size[1], size[1]), (size[0] / size[1],) * 2)
        slow, fast = bounds(fps, 0, 1000)
        why = box.empty() or ("frameRate" if slow > rate or fast <= 0 or slow > fast else None)
        if why:
            failed = why
            continue
        got = min(rate, min(max(fps.get("ideal", fast), slow), fast))

        def fitness(w, h, mode):
            pairs = ((w / h, shape), (h, height), (w, width), (got, fps))
            return sum(distance(v, rule["ideal"]) for v, rule in pairs if "ideal" in rule) + \
                ("ideal" in resize and resize["ideal"] != mode)

        x, y = box.ideal(rules, size)
        scaled = int(x + .5), int(y + .5)
        with_scale = inf if exact == "none" else fitness(*scaled, "crop-and-scale")
        without = fitness(*size, "none") if exact != "crop-and-scale" and want.holds(size) else inf

        def spare(rule, low, high, native):
            return distance(native, min(max(rule["ideal"], low), high) if "ideal" in rule else high)

        score = (min(without, with_scale),
                 spare(width, *box.w, size[0]) + spare(height, *box.h, size[1]) +
                 spare(fps, slow, min(fast, rate), rate),
                 (size[0] - default[0]) ** 2 + (size[1] - default[1]) ** 2,  # "closest to the default"
                 distance(rate, default[2]))
        if best is None or score < best:
            best, result = score, (size, rate, size if without <= with_scale else scaled)
    return result or failed


def chromium_call(camera, rules=None, hold=False):
    """One getUserMedia(): list, choose, set the size, stream."""
    choice = chromium_pick(chromium_formats(camera), rules)
    if isinstance(choice, tuple):
        if not camera.browser:
            camera.set(choice[0])
            camera.stream()
        if hold:
            camera.browser = choice[:2]
    return choice


# OBS and PipeWire ----------------------------------------------------------

def obs_open(camera, size=None):
    """v4l2_set_format(): "Leave Unchanged" only reads the camera's current size."""
    got = camera.set(size) if size else camera.current
    camera.stream()
    return got


def pipewire_link(camera, default=None, low=None, high=None):
    """One app linked straight to the camera. Returns the size, or None when the link fails.

    default alone is a fixed size; with low and high it is a preference inside a range.
    """
    if default is None:                   # no size named: the first one the driver lists
        want = next((s for s in camera.list() if low is None or
                     all(a <= b <= c for a, b, c in zip(low, s, high))), None)
        if want is None:
            return None
    else:
        # spa_pod_filter_make() pins the preference, and spa_v4l2_enum_format() then offers
        # that exact size without looking at the driver's list.
        want = default
    if camera.set(want) != want:          # spa_v4l2_set_format() without the NEAREST flag
        return None
    camera.stream()
    return want


# Comparison ----------------------------------------------------------------

FIVE = [p[2] for p in derive([BOARD])]
SMALL = FIVE[1:]
IDEAS = {
    "Today": lambda: Camera([FULL], FIVE),
    "Fix A or B: list all five first": lambda: Camera(FIVE),
    "C1. Smallest size first": lambda: Camera([VGA, *(s for s in FIVE if s != VGA)]),
    "C2. Leave 640x480 out": lambda: Camera([s for s in FIVE if s != VGA]),
    "C3. Accept the small sizes, don't list them": lambda: Camera([FULL], unlisted=SMALL),
    "C4. List the small sizes as ranges": lambda: Camera(FIVE, stepwise=SMALL),
}
STRICT = {"width": {"exact": 1280}, "height": {"exact": 720}, "resizeMode": {"exact": "none"}}
SHAPE = {"aspectRatio": {"ideal": 16 / 9}}


def goals(new):
    """The owner's two goals, then what other apps see. Each on a freshly started camera."""
    camera = new()
    before = camera.list()
    camera.stream()
    page = chromium_call(new())
    return {
        "browser_1080p": page[0] == FULL,
        "browser_strict": isinstance(chromium_call(new(), STRICT), tuple),
        "driver_1080p": new().current == FULL and pipewire_link(new()) == FULL,
        "pipewire_720p": pipewire_link(new(), HD, (1, 1), (4096, 4096)) == HD,
        "steady_list": before == camera.list(),
    }


CALLS = (("no size", {}), ("prefers 16:9, no size", SHAPE),
         ("prefers 1280x720", {"width": {"ideal": 1280}, "height": {"ideal": 720}}),
         ("prefers width 1280", {"width": {"ideal": 1280}}),
         ("prefers 1920x1080", {"width": {"ideal": 1920}, "height": {"ideal": 1080}}),
         ("at least 1280x720", {"width": {"min": 1280}, "height": {"min": 720}}),
         ("exactly 1280x720, no scaling", STRICT))


def main(args):
    show = lambda c: f"fails ({c})" if isinstance(c, str) else \
        f"{c[0][0]}x{c[0][1]}" + ("" if c[0] == c[2] else f" -> {c[2][0]}x{c[2][1]}")
    if args == ["calls"]:
        for name, rules in CALLS:
            print(f"{name:30}" + "".join(f"{show(chromium_call(IDEAS[k](), rules)):26}" for k in list(IDEAS)[:2]))
    elif not args:
        for name, new in IDEAS.items():
            print(f"{name:45}" + "  ".join(f"{k}={'yes' if v else 'NO'}" for k, v in goals(new).items()))
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
