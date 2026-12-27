#!/usr/bin/env python3
"""Source, patch and replay checks. In memory only."""
import json, re, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_patch, model

HERE = Path(__file__).resolve().parent
TREE = build_patch.TREE
APPLE = TREE / "drivers/gpu/drm/apple"


def source(name):
    return (TREE / name).read_text()


def function(text, start):
    """The definition that begins with start, not a declaration of it."""
    at = text.index(start)
    while text.find(";", at) < text.index("{", at):
        at = text.index(start, at + 1)
    return text[at:text.index("\n}\n", at)]


def apply(patch, reverse=False):
    """Strict in-memory unified diff. Returns {name: (before, after)}."""
    out = {}
    for part in re.split(r"(?m)^--- a/", patch)[1:]:
        name, body = part.split("\n", 1)
        text = source(name)
        after = text
        for hunk in re.split(r"(?m)^@@.*@@.*\n", body)[1:]:
            lines = hunk.splitlines(True)
            old = "".join(l[1:] for l in lines if l[0] in " -")
            new = "".join(l[1:] for l in lines if l[0] in " +")
            if after.count(old) != 1:
                raise AssertionError(name)
            after = after.replace(old, new)
        if reverse:
            back = after
            for hunk in re.split(r"(?m)^@@.*@@.*\n", body)[1:]:
                lines = hunk.splitlines(True)
                old = "".join(l[1:] for l in lines if l[0] in " +")
                new = "".join(l[1:] for l in lines if l[0] in " -")
                if back.count(old) != 1:
                    raise AssertionError(name)
                back = back.replace(old, new)
            out[name] = (text, back)
        else:
            out[name] = (text, after)
    return out


class Source(unittest.TestCase):
    def test_panel_flip_time_is_taken_late(self):
        text = function(source("drivers/gpu/drm/apple/iomfb_template.c"),
                        "static void dcp_swap_complete_id")
        self.assertIn("dcp_is_ext26(dcp) ? ns_to_ktime(dcp->ext26_rx_ns) : ktime_get()", text)
        text = function(source("drivers/gpu/drm/apple/dcp.c"), "static void dcp_recv_msg_timed")
        self.assertIn("if (dcp_is_ext26(dcp) && endpoint == IOMFB_ENDPOINT)", text)
        rtkit = source("drivers/soc/apple/rtkit.c")
        self.assertIn("u64 received_ns = ktime_get_ns();",
                      function(rtkit, "static void apple_rtkit_rx(struct apple_mbox"))
        self.assertIn('alloc_ordered_workqueue("rtkit-%s", WQ_HIGHPRI', rtkit)
        # Only the GPU's mailbox reads in an interrupt thread. The display's does it at once.
        self.assertIn("mbox->rx_threaded = apple_mbox_is_g17(mbox);", source("drivers/soc/apple/mailbox.c"))

    def test_correction_matches_the_model(self):
        text = function(source("drivers/gpu/drm/apple/dcp.c"),
                        "static void dcp_crtc_send_page_flip_event")
        for line in ("if (delta <= 500)", "else if (delta >= 2500)",
                     "flip = ktime_sub_us(now, 1000);",
                     "flip = ktime_sub_us(now, (delta - 500) / 2);"):
            self.assertIn(line, text)

    def test_other_panel_path_already_does_this(self):
        text = source("drivers/gpu/drm/apple/iomfb_v26_6.c")
        self.assertIn("not when this worker got to run", text)
        self.assertIn("dcp->swap_start = KTIME_MIN;\n\tdcp_drm_crtc_page_flip(dcp, presented);", text)

    def test_this_panel_uses_firmware_27(self):
        text = source("drivers/gpu/drm/apple/dcp.c")
        data = text[text.index("apple_dcp_hw_t6050 = {"):]
        self.assertIn(".firmware_compat = DCP_FIRMWARE_V_27_0", data[:data.index("};")])

    def test_gpu_deadline_is_dropped_at_both_ends(self):
        users = [p.name for p in APPLE.glob("*.c") if "drm_vblank_init(" in p.read_text()]
        self.assertEqual(users, ["iboot_drm.c"])
        self.assertIn("appledrm-$(CONFIG_DRM_APPLE_DCP_T8152) += iomfb_iboot.o iboot_drm.o",
                      (APPLE / "Makefile").read_text())
        self.assertIn("if (!drm_dev_has_vblank(crtc->dev))\n\t\treturn -EINVAL;",
                      function(source("drivers/gpu/drm/drm_vblank.c"), "int drm_crtc_next_vblank_start"))
        self.assertIn("set_deadline: None,", source("rust/kernel/dma_fence.rs"))
        self.assertIn("impl FenceOps for CompletionFence", source("drivers/gpu/drm/asahi/g17/fence.rs"))

    def test_compositor_passes_the_stamp_on(self):
        text = (HERE / "upstream/aquamarine-DRM.cpp").read_text()
        self.assertIn("timespec presented = {.tv_sec = sc<time_t>(sec), .tv_nsec = sc<long>(usec * 1000)};", text)
        text = (HERE.parents[1] / "cutout/lab/hypr/src/output/Monitor.cpp").read_text()
        self.assertIn("PROTO::presentation->onPresented(m_self.lock(), ts, event.refresh, event.seq, flags);", text)


class Patch(unittest.TestCase):
    patch = (HERE / "panel-flip-receive-time.patch").read_text()

    def test_reproducible(self):
        self.assertEqual(self.patch, build_patch.build())

    def test_applies_and_reverses(self):
        self.assertEqual(len(apply(self.patch)), 3)
        for before, after in apply(self.patch).values():
            self.assertNotEqual(before, after)
        for before, back in apply(self.patch, True).values():
            self.assertEqual(before, back)

    def test_off_by_default_and_cleared(self):
        after = apply(self.patch)["drivers/gpu/drm/apple/dcp.c"][1]
        self.assertIn("static bool panel_flip_receive_time;\n", after)
        timed = function(after, "static void dcp_recv_msg_timed")
        self.assertLess(timed.index("iomfb_rx_ns = received_ns"), timed.index("dcp_recv_msg("))
        self.assertLess(timed.index("dcp_recv_msg("), timed.index("iomfb_rx_ns = 0"))
        self.assertIn("return ktime_get();", function(after, "ktime_t dcp_swap_complete_time"))


class Replay(unittest.TestCase):
    saved = json.loads((HERE / "model.json").read_text())

    def test_correction_edges(self):
        self.assertEqual([model.correction(10000 + d, 10000) - 10000 for d in (0, 500, 1500, 2500, 9000)],
                         [0, 500, 1000, 1500, 8000])
        self.assertEqual(model.correction(7, None), 7)

    def test_panel_rule(self):
        self.assertAlmostEqual(model.shown_at(100, 0), model.T)
        self.assertAlmostEqual(model.shown_at(model.T + 1, 0), 1.5 * model.T)
        self.assertAlmostEqual(model.shown_at(9 * model.T + 1, 0), 9.5 * model.T)

    def test_browser_rule(self):
        self.assertAlmostEqual(model.snapped(1000, 0, 8000), 8000)
        self.assertAlmostEqual(model.snapped(7600, 0, 8000), 16000)
        self.assertAlmostEqual(model.snapped(8000, 0, 8000), 16000)

    def test_saved_result(self):
        self.assertEqual(json.loads(json.dumps(model.build())), self.saved)

    def test_late_work_moves_stock_stamps_without_a_late_frame(self):
        r = self.saved["replay"]["gpu_late_quiet"]
        self.assertEqual(r["panel_late_pct"], 0)
        self.assertGreater(r["stock"]["stamp_error_p99_us"], 800)
        self.assertGreater(r["receive"]["stamp_error_p99_us"], 800)
        self.assertLessEqual(r["receive_plain"]["stamp_error_max_us"], 20)

    def test_slow_worker_moves_stock_only(self):
        r = self.saved["replay"]["light_cpu_busy"]
        self.assertGreater(r["stock"]["stamp_error_max_us"], 1500)
        self.assertLessEqual(r["receive"]["stamp_error_max_us"], 20)

    def test_plain_wins_everywhere_the_filter_does_not(self):
        for row in self.saved["sensitivity"].values():
            self.assertLess(row["receive_plain"], row["stock"])
        r = self.saved["rests_and_1000ppm"]
        self.assertLess(r["receive_plain"]["stamp_error_max_us"], 25)
        self.assertGreater(r["filtered"]["stamp_error_max_us"], 500)

    def test_archive(self):
        runs = self.saved["archived_frames"].values()
        self.assertEqual(sum(r["frames"] for r in runs), 2280)
        self.assertEqual(sum(r["cpu_over_period"] for r in runs), 8)
        self.assertEqual(sum(r["gpu_over_period"] for r in runs), 0)
        self.assertNotIn("none", [e for r in runs for e in r["over_period_events"]])
        wakes = self.saved["archived_wakes"].values()
        self.assertEqual(sum(w["n"] for w in wakes), 5760)
        self.assertEqual(sum(w["over_period"] for w in wakes), 0)

    def test_faults_are_caught(self):
        def broken(name, value, check):
            old = getattr(model, name)
            setattr(model, name, value)
            try:
                with self.assertRaises(AssertionError):
                    check()
            finally:
                setattr(model, name, old)
        broken("correction", lambda now, start: now, self.test_correction_edges)
        broken("correction", lambda now, start: now - 1000, self.test_correction_edges)
        broken("shown_at", lambda a, p: max(a, p + model.T), self.test_panel_rule)
        broken("snapped", lambda n, b, i: n + i, self.test_browser_rule)
        broken("stamps", lambda t, p, ppm=0: [f[3] for f in t], self.test_saved_result)


if __name__ == "__main__":
    unittest.main()
