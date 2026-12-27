#!/usr/bin/env python3
"""Offline checks on made-up cameras. No device, browser, service or shell."""
import itertools
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EARLIER = HERE.parent / "camera"
sys.path[:0] = [str(HERE), str(EARLIER)]
import camera_call as earlier
import order
from order import FIVE, FULL, HD, IDEAS, SMALL, STRICT, VGA, Camera, chromium_call, chromium_formats, \
    chromium_pick, obs_open, pipewire_link

ISP = "drivers/media/platform/apple/isp/"
ANY = (1, 1), (4096, 4096)
at_least = lambda w, h: {"width": {"min": w}, "height": {"min": h}}
prefers = lambda w, h: {"width": {"ideal": w}, "height": {"ideal": h}}


def subsets():
    for n in range(len(SMALL) + 1):
        for extra in itertools.combinations(SMALL, n):
            yield [FULL, *extra]


def driver(build, name):
    return (EARLIER / f"reference/linux-{build}" / ISP / name).read_text()


class ChromiumOwnTests(unittest.TestCase):
    """Expected values copied from Chromium 153's unit tests, not from my reading of its code."""
    HIGH = [((600, 400), 10), ((640, 480), 10), ((480, 640), 30), ((640, 480), 30), (HD, 60), (FULL, 60),
            ((2304, 1536), 10)]
    LOW = [((40, 30), 20), ((320, 240), 30), ((640, 480), 30), ((800, 600), 20)]
    SQUARE = [((200, 200), 40), ((500, 500), 40), ((1000, 1000), 20)]

    def test_selection(self):
        top = (2304, 1536)
        cases = (
            (self.SQUARE, {}, (500, 500), None),
            (self.HIGH, {"height": {"exact": 1500}}, top, (2250, 1500)),
            (self.HIGH, {"height": {"min": 1500}}, top, None),
            (self.HIGH, {"height": {"min": 700, "max": 800}}, HD, None),
            (self.HIGH, {"height": {"ideal": 1079}}, FULL, (1918, 1079)),
            (self.HIGH, {"height": {"ideal": 1200}}, top, (1800, 1200)),
            (self.HIGH, {"width": {"exact": 2000}}, top, (2000, 1333)),
            (self.HIGH, {"width": {"min": 1900, "max": 2000}}, FULL, None),
            (self.HIGH, {"width": {"ideal": 321}}, (480, 640), (321, 428)),
            (self.HIGH, {"width": {"ideal": 3000}}, top, None),
            (self.LOW, {"height": {"min": 550, "max": 650}}, (800, 600), None),
            (self.LOW, {"width": {"ideal": 320}}, (320, 240), None),
            (self.SQUARE, {"aspectRatio": {"exact": 4 / 3}}, (500, 500), (500, 375)),
            (self.SQUARE, {"aspectRatio": {"max": .5}}, (500, 500), (250, 500)),
            (self.SQUARE, {"aspectRatio": {"ideal": .5}}, (500, 500), (250, 500)),
            (self.HIGH, {"width": {"exact": 360}, "height": {"min": 360, "max": 720}, "aspectRatio": {"max": .5}},
             HD, (360, 720)),
            (self.HIGH, {"height": {"min": 600}, "aspectRatio": {"min": 3, "max": 4}}, FULL, (1920, 640)),
            (self.HIGH, {"aspectRatio": {"ideal": 1500}}, HD, (1280, 1)),
            (self.HIGH, {"aspectRatio": {"ideal": 2000}}, FULL, (1920, 1)),
            (self.HIGH, {"aspectRatio": {"ideal": 4000}}, top, (2304, 1)),
        )
        for formats, rules, opened, scaled in cases:
            with self.subTest(rules):
                got = chromium_pick(formats, rules)
                self.assertEqual((got[0], got[2]), (opened, scaled or opened))
        for rule, name in (({"exact": 123467890}, "width"), ({"max": 0}, "width")):
            self.assertEqual(chromium_pick(self.HIGH, {name: rule}), name)
        self.assertEqual(chromium_pick(self.HIGH, {"aspectRatio": {"min": 123467890}}), "aspectRatio")

    def test_geometry(self):
        box = order.Box((100, 1000), (100, 1000), (.5, 2))
        near = self.assertAlmostEqual
        for rules, want in (({"height": {"ideal": 500}}, (500 * 4 / 3, 500)), ({"width": {"ideal": 1000}}, (1000, 750)),
                            ({"aspectRatio": {"ideal": 1.5}}, (720, 480)), (prefers(1000, 500), (1000, 500)),
                            ({"height": {"ideal": 500}, "aspectRatio": {"ideal": 1.5}}, (750, 500))):
            for got, value in zip(box.ideal(rules, VGA), want):
                near(got, value)
        triangle = order.Box((100, 1000), (100, 1000), (0, 1))
        for rules, want in (({"height": {"ideal": 50}}, (100, 100)), ({"width": {"ideal": 1100}}, (1000, 1000)),
                            ({"aspectRatio": {"ideal": .09}}, (100, 1000)), ({"height": {"ideal": 1100}}, (1000, 1000)),
                            ({"width": {"ideal": 50}}, (100, 100)), ({"aspectRatio": {"ideal": 11}}, (640, 640))):
            for got, value in zip(triangle.ideal(rules, VGA), want):
                near(got, value)


class AgainstTheEarlierModel(unittest.TestCase):
    def test_same_sizes_and_crops(self):
        self.assertEqual(FIVE, [FULL, VGA, HD, (1280, 960), (1080, 1080)])
        rng, grew = random.Random(1), 0
        for _ in range(1500):
            presets = []
            for _ in range(rng.randint(1, 3)):
                iw, ih = rng.randint(2, 4000), rng.randint(2, 4000)
                crop = rng.randint(0, iw // 2), rng.randint(0, ih // 2), rng.randint(1, iw), rng.randint(1, ih)
                presets.append(((iw, ih), crop, (crop[2] & ~1, crop[3] & ~1)))
            mine = order.derive(presets)
            theirs = earlier.add_call_sizes([earlier.Preset((5, i, o, c)) for i, c, o in presets])
            self.assertEqual(mine, [(p.input, p.crop, p.output) for p in theirs])
            self.assertEqual(order.derive(mine), mine)   # detection adds nothing after fix B
            grew += len(mine) > len(presets)
        self.assertGreater(grew, 300)

    def test_same_choices(self):
        rng, compared = random.Random(2), 0
        for _ in range(1000):
            rules = {}
            for name, top in (("width", 2200), ("height", 1300), ("frameRate", 70)):
                if rng.random() < .6:
                    rules[name] = {rng.choice(("ideal", "min", "max", "exact")): rng.randint(1, top)}
            if rng.random() < .3:
                rules["resizeMode"] = {rng.choice(("exact", "ideal")): rng.choice(("none", "crop-and-scale"))}
            for sizes in subsets():
                mine = chromium_pick(chromium_formats(Camera(sizes)), rules)
                theirs = earlier.browser_choice(sizes, rules)
                if isinstance(mine, str):
                    self.assertIsInstance(theirs, str)   # which rule gets the blame depends on list order
                else:
                    self.assertEqual(mine[:2], theirs[:2], rules)
                    # They round a scaled size from slightly different sums.
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(mine[2], theirs[2])), 1, rules)
                    compared += 1
        self.assertGreater(compared, 5000)


class VersionC(unittest.TestCase):
    """No list a driver can offer meets both goals in Chromium."""

    def test_order_never_reaches_chromium(self):
        requests = [{}, order.SHAPE, STRICT, at_least(*HD), prefers(*HD), prefers(*FULL), {"width": {"ideal": 1280}},
                    {"frameRate": {"ideal": 60}}]
        want = [chromium_call(Camera(FIVE), r) for r in requests]
        for sizes in itertools.permutations(FIVE):
            self.assertEqual([chromium_call(Camera(sizes), r) for r in requests], want)
            raw = [(s, r) for s in sizes for r in order.RATES]   # and not only because of the sort
            self.assertEqual([chromium_pick(raw, r) for r in requests], want)

    def test_any_smaller_size_ends_the_1080p_default(self):
        for sizes in subsets():
            with self.subTest(sizes):
                page = chromium_call(Camera(sizes))[0]
                self.assertEqual(page == FULL, sizes == [FULL])
                strict = chromium_call(Camera(sizes), STRICT)
                self.assertEqual(strict == (HD, 30, HD), HD in sizes)
                self.assertFalse(page == FULL and strict == (HD, 30, HD))

    def test_no_frame_rates_escape_it(self):
        """Offering the small sizes at other rates doesn't help: size is compared first."""
        rng = random.Random(3)
        for _ in range(2000):
            formats = [(FULL, r) for r in order.RATES] + [(HD, rng.choice((0, 1, 5, 15, 30, 60)))]
            self.assertEqual(chromium_pick(formats)[0], HD)

    def test_the_first_size_is_the_default_elsewhere(self):
        for sizes in itertools.permutations(FIVE):
            self.assertEqual(obs_open(Camera(sizes)), sizes[0])
            self.assertEqual(pipewire_link(Camera(sizes)), sizes[0])
            self.assertEqual(Camera(sizes).set((0, 0)), sizes[0])

    def test_scoreboard(self):
        both = {name: (g["browser_1080p"], g["browser_strict"]) for name, new in IDEAS.items()
                for g in [order.goals(new)]}
        self.assertNotIn((True, True), both.values())
        keys = ("driver_1080p", "pipewire_720p", "steady_list")
        rest = {name[:2]: tuple(order.goals(new)[k] for k in keys) for name, new in IDEAS.items()}
        self.assertEqual(rest, {"To": (True, False, False), "Fi": (True,) * 3, "C1": (False, True, True),
                                "C2": (True,) * 3, "C3": (True,) * 3, "C4": (True,) * 3})
        self.assertEqual(chromium_call(IDEAS["C2. Leave 640x480 out"]())[0], HD)


class FirstCallAndLater(unittest.TestCase):
    def test_a_fix_only_moves_later_behaviour_to_the_first_call(self):
        for _, rules in order.CALLS:
            used = Camera([FULL], FIVE)
            used.stream()
            self.assertEqual(chromium_call(used, rules), chromium_call(Camera(FIVE), rules))

    def test_shape_only_request(self):
        self.assertEqual(chromium_call(Camera([FULL], FIVE), order.SHAPE), (FULL, 30, FULL))
        self.assertEqual(chromium_call(Camera(FIVE), order.SHAPE), (VGA, 30, (640, 360)))

    def test_second_tab_gets_the_size_already_open(self):
        fixed, today = Camera(FIVE), Camera([FULL], FIVE)
        for camera in (fixed, today):
            chromium_call(camera, hold=True)
        self.assertEqual(chromium_call(fixed, at_least(*HD)), "width")
        self.assertEqual(chromium_call(today, at_least(*HD))[0], FULL)
        self.assertEqual(chromium_call(fixed, prefers(*HD))[2], VGA)
        # The other way round, a held 1080p camera refuses a strict 720p page even with a fix.
        fixed = Camera(FIVE)
        chromium_call(fixed, prefers(*FULL), hold=True)
        self.assertEqual(chromium_call(fixed, STRICT), "width")

    def test_obs_inherits_the_last_size(self):
        camera = Camera(FIVE)
        self.assertEqual(obs_open(camera), FULL)
        chromium_call(camera)
        self.assertEqual(obs_open(camera), VGA)
        self.assertEqual(obs_open(camera, FULL), FULL)


class PipeWire(unittest.TestCase):
    def test_unlisted_size_fails_even_as_a_preference(self):
        for ask in ((HD,), (HD, *ANY)):
            camera = Camera([FULL], FIVE)
            self.assertIsNone(pipewire_link(camera, *ask))
            self.assertEqual(pipewire_link(camera), FULL)      # an app that names no size is fine
            self.assertEqual(pipewire_link(camera, *ask), HD)  # and once it has streamed, so is this one
            self.assertEqual(pipewire_link(Camera(FIVE), *ask), HD)
        self.assertIsNone(pipewire_link(Camera(FIVE), (800, 600), *ANY))  # a fix covers its own sizes only
        self.assertEqual(pipewire_link(Camera(FIVE), None, (1, 1), HD), VGA)
        self.assertIsNone(pipewire_link(Camera([FULL]), None, (1, 1), HD))


class Source(unittest.TestCase):
    """The lines these models rest on. Whitespace is ignored."""

    def has(self, path, *lines):
        text = "".join((HERE / "reference" / path).read_text().split())
        for line in lines:
            self.assertIn("".join(line.split()), text, (path, line))

    def test_chromium(self):
        self.has("chromium/video_capture_system_impl.cc",
                 "std::sort(formats->begin(), formats->end(), IsCaptureFormatSmaller);",
                 "ConsolidateCaptureFormats(&device_info.supported_formats);")
        self.has("chromium/video_capture_device_factory_v4l2.cc", "VIDIOC_ENUM_FRAMESIZES, &frame_size",
                 "// TODO(mcasas): see http://crbug.com/249953, support these devices. NOTIMPLEMENTED_LOG_ONCE(); continue;")
        self.has("chromium/common_features.cc", '"MediaDevicesSystemMonitorCaching", #if BUILDFLAG(IS_MAC) || '
                 'BUILDFLAG(IS_WIN) base::FEATURE_ENABLED_BY_DEFAULT #else base::FEATURE_DISABLED_BY_DEFAULT #endif')
        self.has("chromium/capture_switches.cc", "BASE_FEATURE(kWebRtcPipeWireCamera, base::FEATURE_DISABLED_BY_DEFAULT);")
        self.has("chromium/media_devices_dispatcher_host.cc", "device_info.device_id, true /* try_in_use_first */);")
        self.has("chromium/media_devices_manager.cc", "formats.push_back(format.value()); "
                 "ReplaceInvalidFrameRatesWithFallback(&formats); return formats;")

    def test_pipewire_and_obs(self):
        utils = "".join((EARLIER / "reference/pipewire/v4l2-utils.c").read_text().split())
        for line in ("if (choice == SPA_CHOICE_None) { const struct spa_rectangle *values = SPA_POD_BODY(val);",
                     "port->frmsize.discrete.height = values[0].height; goto have_size;",
                     "port->frmival.stepwise.min.denominator = 120;",
                     "if (!match && !SPA_FLAG_IS_SET(flags, SPA_NODE_PARAM_FLAG_NEAREST)) {"):
            self.assertIn("".join(line.split()), utils)
        self.has("pipewire/impl-link.c", "if (this->output->node->driver) { info[0] = &impl->input;",
                 "spa_pod_filter_make(filter)",
                 "pw_impl_port_set_param(info[1]->port, SPA_PARAM_Format, 0, format)")
        self.has("pipewire/v4l2-source.c", '{ SPA_KEY_NODE_DRIVER, "true" },')
        self.has("pipewire/impl-node.c", "if (node->info.params[i].flags == info->params[i].flags) continue;",
                 "PW_KEY_NODE_CACHE_PARAMS, true")
        self.has("pipewire/videoadapter.c", 'factory_name = spa_dict_lookup(&cinfo, "video.adapt.converter"); '
                 "if (factory_name == NULL) return 0;")
        self.has("wireplumber/v4l2-create-node.lua", 'local node = Node ("spa-node-factory", properties)')
        self.has("obs/v4l2-input.c", 'obs_data_set_default_int(settings, "resolution", -1);')
        self.has("obs/v4l2-helpers.c", "if (v4l2_ioctl(dev, VIDIOC_G_FMT, &fmt) < 0) return -1; "
                 "if (*resolution != -1) {", "if (set && (v4l2_ioctl(dev, VIDIOC_S_FMT, &fmt) < 0))")

    def test_libcamera_does_not_know_this_camera(self):
        self.assertNotIn("apple", (HERE / "reference/libcamera/simple.cpp").read_text().lower())
        self.has("libcamera/uvcvideo.cpp", 'DeviceMatch dm("uvcvideo");')

    def test_driver(self):
        for build in (58, 79):
            video = "".join(driver(build, "isp-v4l2.c").split())
            for line in ("err = isp_set_preset(isp, fmt, &isp->presets[0], V4L2_PIX_FMT_NV12);",
                         "if (!p010) return &isp->presets[0];", "if (index++ == f->index) { preset = &isp->presets[i];",
                         ".release = vb2_fop_release,"):
                self.assertIn("".join(line.split()), video)
            self.assertEqual(video.count("fmt->preset="), 1)   # nothing resets the size on close


class Breakages(unittest.TestCase):
    """Deliberate mistakes in the model must show up."""

    def test_mistakes_are_visible(self):
        text = (HERE / "order.py").read_text()
        page = lambda m: m["chromium_call"](m["Camera"](FIVE))[0]
        strict = lambda m: m["chromium_call"](m["Camera"]([FULL]), STRICT)
        for old, new, probe, right in (
                ("default=(640, 480, 30)", "default=(1920, 1080, 30)", page, VGA),
                ("(size[0] - default[0]) ** 2 + (size[1] - default[1]) ** 2", "-size[0]", page, VGA),
                ('if exact == "none":', "if False:", strict, "width"),
                ("if size not in camera.stepwise", "", lambda m: m["goals"](m["IDEAS"]["C4. List the small sizes as ranges"])
                 ["browser_strict"], False),
                ("if camera.set(want) != want:", "if False:", lambda m: m["pipewire_link"](m["Camera"]([FULL]), HD), None)):
            self.assertEqual(text.count(old), 1, old)
            scope = {"__name__": "broken"}
            exec(compile(text.replace(old, new), "broken", "exec"), scope)
            self.assertNotEqual(probe(scope), right, old)


if __name__ == "__main__":
    unittest.main()
