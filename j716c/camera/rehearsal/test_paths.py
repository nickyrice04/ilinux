"""Offline checks of the live scripts' safety paths. Uses the stand-in camera only."""
import json, os, subprocess, sys, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lab


def msg(text, prio=6, cur="c"):
    return {"MESSAGE": text, "PRIORITY": str(prio), "__CURSOR": cur}


class Paths(unittest.TestCase):
    def cam(self, fail="", used=True):
        c = lab.Camera(rehearse=True)
        c.env["FAKECAM_FAIL"] = fail
        if used:
            open(c.state, "w").close()
        elif os.path.exists(c.state):
            os.unlink(c.state)
        return c

    def klog(self, *new):
        k = lab.KernelLog.__new__(lab.KernelLog)
        k.known = {lab.template("apple_pmp 284500000.pmp: RTKit: refused auxiliary buffer request 0080000500000a00")}
        k.cursor, k.notes = "c", []
        k._journal = lambda extra: list(new)
        return k

    def test_stall_and_refusal_stop(self):
        for fail in ("stall", "start"):
            t = time.monotonic()
            with self.assertRaises(lab.Stop):
                self.cam(fail).stream(1280, 720, 30, 5, 0)
            self.assertLess(time.monotonic() - t, 8)

    def test_error_frames_are_counted(self):
        self.assertGreater(lab.timing(self.cam("bad").stream(640, 480, 30, 3, 0))["bad"], 2)

    def test_one_size_then_five(self):
        c = self.cam(used=False)
        self.assertEqual(len(c.info()["sizes"]), 1)
        self.assertEqual(c.info()["asked_1280x720_got"]["width"], 1920)
        c.stream(1920, 1080, 30, 1, 0)
        self.assertEqual(len(c.info()["sizes"]), 5)

    def test_known_noise(self):
        p = lab.picture(self.cam().stream(1920, 1080, 30, 2, 5))
        self.assertAlmostEqual(p["noise_space"], 2.0, delta=0.2)
        self.assertAlmostEqual(p["noise_time"], 2.0, delta=0.2)

    def test_kernel_log(self):
        self.klog(msg("apple-isp 580000000.isp: ch 0: sensor 0x958, 13 configs, platform 0x75, setfile x"),
                  msg("apple_pmp 284500000.pmp: RTKit: refused auxiliary buffer request 0080000600000c00", 3),
                  msg("something new but harmless", 6)).check("t")
        for bad in (msg("apple-isp 580000000.isp: failed to boot firmware: -110", 3),
                    msg("apple-isp 580000000.isp: IO: timed out on request [0x1, 0x2, 0x3]", 4),
                    msg("WARNING: CPU: 3 PID: 1 at foo", 4), msg("apple-dart 5828c0000.iommu: translation fault", 3),
                    msg("nvme: a brand new error", 3)):
            with self.assertRaises(lab.Stop):
                self.klog(bad).check("t")

    def test_strict_page_is_refused(self):
        r = lab.browser({"width": {"exact": 1234}, "height": {"exact": 777}, "resizeMode": {"exact": "none"}}, fake=True)
        self.assertEqual((r["ok"], r["error"]), (False, "OverconstrainedError"), r)

    def test_killed_script_takes_the_tool_with_it(self):
        env = dict(os.environ, LD_PRELOAD=os.path.join(ROOT, "rehearsal", "fakecam.so"),
                   FAKECAM_STATE=os.path.join(ROOT, "rehearsal", "used"))
        p = subprocess.Popen([sys.executable, "-c", "import subprocess,sys,time\nq=subprocess.Popen(sys.argv[1:],stdout=-3)\nprint(q.pid,flush=True)\ntime.sleep(30)",
                              lab.CAMSTAT, "stream", "/dev/fakecam", "1920", "1080", "30", "20", "0"], stdout=subprocess.PIPE, text=True, env=env)
        pid = int(p.stdout.readline())
        time.sleep(1)
        self.assertTrue(os.path.exists(f"/proc/{pid}"))
        p.kill(); p.wait()
        time.sleep(0.5)
        self.assertFalse(os.path.exists(f"/proc/{pid}") and "Z" not in open(f"/proc/{pid}/stat").read().split()[2])


unittest.main(verbosity=1)
