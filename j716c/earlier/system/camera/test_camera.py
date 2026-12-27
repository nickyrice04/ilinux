#!/usr/bin/env python3
"""Offline tests on made-up device trees, sizes and tuning files. No camera, browser or service."""
import contextlib
import io
import os
import random
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camera_call as cam

ISP = "drivers/media/platform/apple/isp/"
DTS = "arch/arm64/boot/dts/apple/"
BOARD = cam.Preset((5, (1920, 2160), (1920, 1080), (0, 0, 1920, 1080)))
FIVE = [(1920, 1080), (640, 480), (1280, 720), (1280, 960), (1080, 1080)]
NO_SCALING = {**cam.box("exact", 1280, 720), "resizeMode": {"exact": "none"}}


def source(build, name):
    return (HERE / f"reference/linux-{build}" / name).read_text()


def outputs(presets):
    return [p.output for p in presets]


def parse_presets(text):
    """Presets written as device tree source."""
    rows = re.findall(r"preset\d+ \{(.*?)\};", text, re.S)
    grab = lambda row, name: tuple(map(int, re.search(rf"apple,{name} = <([\d ]+)>", row)[1].split()))
    return [cam.Preset((grab(r, "config-index")[0], grab(r, "input-size"), grab(r, "output-size"),
                        grab(r, "crop"))) for r in rows]


def added(patch):
    return "\n".join(line[1:] for line in (HERE / "candidate" / patch).read_text().splitlines()
                     if line.startswith("+") and not line.startswith("+++"))


def make_dtb(presets, compatible=b"apple,t6050-isp\0apple,isp\0"):
    """A tiny device tree holding one camera processor."""
    names, body = bytearray(), bytearray()

    def pad(data):
        return data + b"\0" * (-len(data) % 4)

    def prop(name, value):
        at = names.find(name.encode() + b"\0")
        if at < 0:
            at = len(names)
            names.extend(name.encode() + b"\0")
        body.extend(struct.pack(">3I", 3, len(value), at) + pad(value))

    def node(name):
        body.extend(struct.pack(">I", 1) + pad(name.encode() + b"\0"))

    def close():
        body.extend(struct.pack(">I", 2))

    node("")
    node("soc")
    node("isp@580000000")
    prop("compatible", compatible)
    node("sensor-presets")
    for number, p in enumerate(presets):
        node(f"preset{number}")
        prop("apple,config-index", struct.pack(">I", p.config))
        prop("apple,input-size", struct.pack(">2I", *p.input))
        prop("apple,output-size", struct.pack(">2I", *p.output))
        prop("apple,crop", struct.pack(">4I", *p.crop))
        close()
    for _ in range(4):
        close()
    body.extend(struct.pack(">I", 9))
    start = 56
    total = start + len(body) + len(names)
    head = struct.pack(">10I", 0xD00DFEED, total, start, start + len(body), 40, 17, 16, 0, len(names), len(body))
    return head + b"\0" * 16 + bytes(body) + bytes(names)


class DriverSource(unittest.TestCase):
    """The hand-written rules still match both kernels' source."""

    def test_tables(self):
        for build in (58, 79):
            with self.subTest(build=build):
                code = source(build, ISP + "isp-cam.c")
                table = re.search(r"isp_call_sizes\[\] = \{(.*?)\};", code, re.S)[1]
                self.assertEqual(tuple((int(a), int(b)) for a, b in re.findall(r"\{ (\d+), (\d+) \}", table)),
                                 cam.CALL_SIZES)
                rates = re.search(r"isp_frame_rates\[\] = \{(.*?)\}", source(build, ISP + "isp-v4l2.c"))[1]
                self.assertEqual(tuple(map(int, rates.split(","))), cam.RATES)
                self.assertRegex(code, r'\[ISP_IMX958_2224_01\] = \{0x958, "imx958-uw", 0x22240106, '
                                       r'"apple/isp_2224_01XX.dat", 0x6ff4,\s+0,')
                self.assertIn("err = isp_ch_load_setfile(isp, ch);\n\tif (err && err != -ENOENT)\n\t\treturn err;", code)

    def test_camera_is_detected_after_registration(self):
        for build in (58, 79):
            with self.subTest(build=build):
                drv = source(build, ISP + "isp-drv.c")
                board = re.search(r"apple_isp_hw_t6050 = \{(.*?)\n\};", drv, re.S)[1]
                self.assertIn(".deferred_start = true", board)
                self.assertNotIn(".desk_view", board)
                self.assertNotIn(".fps60", board)
                probe = drv.index("if (!isp->hw->deferred_start) {")
                self.assertLess(probe, drv.index("err = apple_isp_setup_video(isp);", probe))
                self.assertEqual(source(build, ISP + "isp-cam.c").count("= isp_add_call_sizes(isp);"), 1)

    def test_board_lists_one_size(self):
        for build in (58, 79):
            self.assertEqual(parse_presets(source(build, DTS + "t6050-isp.dtsi")), [BOARD])
            self.assertNotIn("sensor-presets", source(build, DTS + "t6050-j716c.dts"))


class DriverModel(unittest.TestCase):
    def test_against_the_drivers_own_unit_tests(self):
        window = cam.Preset((7, (1936, 1096), (1920, 1080), (8, 8, 1920, 1080)))
        self.assertEqual(cam.size_from_crop(window, (640, 480)),
                         (7, (1936, 1096), (640, 480), (248, 8, 1440, 1080)))
        for size in ((1080, 1920), (1760, 1328), (1552, 1552), (1922, 1080), (0, 480), (641, 480)):
            self.assertIsNone(cam.size_from_crop(BOARD, size))
        for x in (2, 2**32 - 1):
            self.assertIsNone(cam.size_from_crop(cam.Preset((5, (1920, 2160), (1920, 1080), (x, 0, 1920, 1080))), (640, 480)))
        square = cam.Preset((7, (1920, 1920), (1920, 1920), (0, 0, 1920, 1920)))
        self.assertEqual(outputs(cam.add_call_sizes([square])), [(1920, 1920), *cam.CALL_SIZES])
        three = [BOARD, cam.Preset((5, (1920, 2160), (1280, 720), (0, 0, 1280, 720))),
                 cam.Preset((9, (1536, 3024), (1536, 3024), (0, 0, 1536, 3024)))]
        result = outputs(cam.add_call_sizes(three))
        self.assertEqual((len(result), result[8]), (9, (1536, 1536)))

    def test_board_sizes(self):
        after = cam.add_call_sizes([BOARD])
        self.assertEqual(outputs(after), FIVE)
        self.assertEqual([p.crop for p in after], [(0, 0, 1920, 1080), (240, 0, 1440, 1080), (0, 0, 1920, 1080),
                                                   (240, 0, 1440, 1080), (420, 0, 1080, 1080)])
        self.assertEqual(cam.nearest([BOARD], (1280, 720)), (1920, 1080))
        self.assertEqual(cam.nearest(after, (1280, 720)), (1280, 720))

    def test_deriving_twice_adds_nothing(self):
        """Candidate B derives at start-up and again at detection."""
        rng, grew = random.Random(958), 0
        for _ in range(3000):
            presets = []
            for _ in range(rng.randint(1, 4)):
                iw, ih = rng.randint(2, 4000), rng.randint(2, 4000)
                x, y = rng.randint(0, iw // 2), rng.randint(0, ih // 2)
                w, h = rng.randint(1, iw), rng.randint(1, ih)
                presets.append(cam.Preset((rng.randint(0, 9), (iw, ih), (w & ~1, h & ~1), (x, y, w, h))))
            once = cam.add_call_sizes(presets)
            self.assertEqual(cam.add_call_sizes(once), once)
            self.assertEqual(once[:len(presets)], presets)
            grew += len(once) > len(presets)
            for p in once[len(presets):]:
                x, y, w, h = p.crop
                self.assertFalse((x | y | w | h) & 1)
                self.assertTrue(x + w <= p.input[0] and y + h <= p.input[1])
                self.assertTrue(w >= p.output[0] and w * p.output[1] == h * p.output[0])
        self.assertGreater(grew, 500)  # the check must not be vacuous


class DeviceTree(unittest.TestCase):
    def test_round_trip(self):
        listed = cam.add_call_sizes([BOARD])
        self.assertEqual(cam.dtb_presets(make_dtb(listed)), listed)

    def test_bad_files(self):
        good = make_dtb([BOARD])
        for bad in (b"", good[:39], b"\0" * len(good), good[:-1], good[:40],
                    make_dtb([BOARD], b"other\0")):
            with self.assertRaises(ValueError):
                cam.dtb_presets(bad)
        rng = random.Random(6050)
        for _ in range(1500):
            data = bytearray(good)
            for _ in range(rng.randint(1, 4)):
                data[rng.randrange(len(data))] = rng.randrange(256)
            try:
                cam.dtb_presets(bytes(data))
            except (ValueError, KeyError, IndexError, struct.error):
                pass  # main() reports exactly these as an unreadable file


class Candidates(unittest.TestCase):
    def test_a_lists_what_the_driver_adds(self):
        for build in (58, 79):
            with self.subTest(build=build):
                text = added(f"a-list-sizes-{build}.patch")
                listed = [BOARD, *parse_presets(text)]
                self.assertEqual(listed, cam.add_call_sizes([BOARD]))
                self.assertEqual(cam.add_call_sizes(listed), listed)
                self.assertEqual(text.count("{"), text.count("}"))

    def test_b_derives_before_registration(self):
        for build in (58, 79):
            with self.subTest(build=build):
                patch = (HERE / f"candidate/b-derive-early-{build}.patch").read_text()
                drv = patch[patch.index("+++ b/" + ISP + "isp-drv.c"):]
                self.assertIn("+\t} else {\n+\t\terr = apple_isp_offer_call_sizes(isp);\n+\t\tif (err)\n+\t\t\tgoto disable_rpm;\n \t}\n", drv)
                self.assertLess(drv.index("apple_isp_offer_call_sizes"), drv.index("apple_isp_setup_video"))
                self.assertNotRegex(patch, r"(?m)^-(?!--)")

    def test_first_call_matches_later_calls(self):
        after = outputs(cam.add_call_sizes([BOARD]))
        for name in ("a-list-sizes-58.patch", "a-list-sizes-79.patch"):
            first = outputs(cam.dtb_presets(make_dtb([BOARD, *parse_presets(added(name))])))
            for label, request in cam.REQUESTS:
                self.assertEqual(cam.browser_choice(first, request), cam.browser_choice(after, request), label)


class Browser(unittest.TestCase):
    before, after = [BOARD.output], FIVE

    def test_source_defaults(self):
        folder = HERE / "reference/chromium"
        header = (folder / "media_stream_video_source.h").read_text()
        for name, value in (("Width", 640), ("Height", 480), ("FrameRate", 30)):
            self.assertRegex(header, rf"kDefault{name} = {value}\b")
        code = (folder / "media_stream_constraints_util_video_device.cc").read_text()
        for anchor in ("if (track_fitness_without_rescale <= track_fitness_with_rescale)",
                       "ResolutionSet::Point(default_height, default_width));",
                       "ResolutionSet::FromExactResolution(NativeWidth(),"):
            self.assertIn(anchor, code)

    def test_requests(self):
        hd, vga, full = (1280, 720), (640, 480), (1920, 1080)
        want = {
            "no size": ((full, 30, full), (vga, 30, vga)),
            "prefers 640x480": ((full, 30, vga), (vga, 30, vga)),
            "prefers 1280x720": ((full, 30, hd), (hd, 30, hd)),
            "prefers 1920x1080": ((full, 30, full), (full, 30, full)),
            "at least 1280x720": ((full, 30, full), (hd, 30, hd)),
            "exactly 1280x720": ((full, 30, hd), (hd, 30, hd)),
            "exactly 1280x720, no scaling": ("width", (hd, 30, hd)),
            "exactly 640x480, no scaling": ("width", (vga, 30, vga)),
            "prefers 60 fps": ((full, 30, full), (vga, 30, vga)),
            "at least 60 fps": ("frameRate", "frameRate"),
            "at least 3840x2160": ("width", "width"),
        }
        self.assertEqual(set(want), {name for name, _ in cam.REQUESTS})
        for name, request in cam.REQUESTS:
            with self.subTest(name):
                self.assertEqual((cam.browser_choice(self.before, request),
                                  cam.browser_choice(self.after, request)), want[name])

    def test_more_rules(self):
        choose = cam.browser_choice
        self.assertEqual(choose(self.before, cam.box("max", 640, 480))[2], (640, 360))
        self.assertEqual(choose(self.before, {"width": {"ideal": 1280}})[2], (1280, 720))
        self.assertEqual(choose(self.before, {"height": {"ideal": 480}})[2], (853, 480))
        self.assertEqual(choose(self.before, cam.box("exact", 1280, 960))[2], (1280, 960))
        self.assertEqual(choose(self.after, {"frameRate": {"exact": 24}})[1], 24)
        self.assertEqual(choose([], {}), None)
        with self.assertRaises(ValueError):
            choose(self.after, {"aspectRatio": {"ideal": 1.5}})

    def test_random_requests_obey_their_limits(self):
        rng = random.Random(153)
        for _ in range(3000):
            request = {}
            for name, top in (("width", 2200), ("height", 1300)):
                if rng.random() < .7:
                    kind = rng.choice(("ideal", "min", "max", "exact"))
                    request[name] = {kind: rng.randint(1, top)}
            for sizes in (self.before, self.after):
                result = cam.browser_choice(sizes, request)
                if isinstance(result, str):
                    needed = [max(r.get("min", 0), r.get("exact", 0)) for r in
                              (request.get("width", {}), request.get("height", {}))]
                    self.assertFalse(any(w >= needed[0] and h >= needed[1] for w, h in sizes))
                    continue
                opened, _, got = result
                self.assertIn(opened, sizes)
                for value, native, rule in zip(got, opened, (request.get("width", {}), request.get("height", {}))):
                    self.assertTrue(rule.get("min", 1) <= value <= min(native, rule.get("max", native)))
                    self.assertEqual(value, rule.get("exact", value))

    def test_fixed_size_client(self):
        code = (HERE / "reference/pipewire/v4l2-utils.c").read_text()
        self.assertIn("nothing matches the filter, get next frame size", code)
        self.assertFalse(cam.fixed_size_ok(self.before, (1280, 720)))
        self.assertTrue(cam.fixed_size_ok(self.after, (1280, 720)))


class Tuning(unittest.TestCase):
    def run_tool(self, path):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cam.main(["tuning", str(path)])
        return status, out.getvalue(), err.getvalue()

    def test_files(self):
        magic = struct.pack(">I", cam.TUNING_MAGIC)
        full = magic + b"\xa5" * (cam.TUNING_SIZE - 4)
        cases = ((full, 0, "accepted"), (full + b"x", 0, "accepted"), (full[:-1], 1, "too short"), (b"", 1, "too short"),
                 (struct.pack("<I", cam.TUNING_MAGIC) + full[4:], 1, "wrong version"))
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            path = Path(folder) / "tuning.dat"
            self.assertEqual(self.run_tool(path)[:2], (0, "missing: the camera works without its tuning\n"))
            for data, status, verdict in cases:
                path.write_bytes(data)
                got = self.run_tool(path)
                self.assertEqual((got[0], got[1].split(":")[0], got[2]), (status, verdict, ""))
            os.mkfifo(Path(folder) / "pipe")
            for odd in (Path(folder) / "pipe", Path(folder)):
                status, out, err = self.run_tool(odd)
                self.assertEqual((status, out), (1, ""))
                self.assertIn("not a regular file", err)


class Breakages(unittest.TestCase):
    """Each deliberate mistake must change a result the tests above pin down."""

    def broken(self, old, new):
        text = (HERE / "camera_call.py").read_text()
        self.assertEqual(text.count(old), 1, old)
        scope = {"__name__": "broken"}
        exec(compile(text.replace(old, new), "broken", "exec"), scope)
        return scope

    def test_mistakes_are_visible(self):
        sizes = lambda m: [tuple(p) for p in m["add_call_sizes"]([m["Preset"](BOARD)])]
        right = [tuple(p) for p in cam.add_call_sizes([BOARD])]
        for old, new in (("if scale < divisor:", "if scale < 1:"),
                         ("scale = min(cw // aw, ch // ah) & ~1", "scale = max(cw // aw, ch // ah) & ~1"),
                         ("(x + ((cw - nw) // 2 & ~1)", "(x + ((cw - nw) & ~1)"),
                         ("    append((side, side))\n", "")):
            self.assertNotEqual(sizes(self.broken(old, new)), right, old)
        no_size = lambda m: m["browser_choice"](FIVE, {})
        self.assertNotEqual(no_size(self.broken("(size[0] - DEFAULT_W) ** 2 + (size[1] - DEFAULT_H) ** 2", "0")),
                            cam.browser_choice(FIVE, {}))
        strict = lambda m: m["browser_choice"]([(1920, 1080)], NO_SCALING)
        self.assertNotEqual(strict(self.broken('may_scale, may_native = resize.get("exact") != "none"',
                                               'may_scale, may_native = True')), "width")
        self.assertEqual(self.broken("if size < TUNING_SIZE:", "if size < 4:")["tuning_verdict"](
            8, struct.pack(">I", cam.TUNING_MAGIC))[0], "accepted")


if __name__ == "__main__":
    unittest.main()
