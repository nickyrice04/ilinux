# SPDX-License-Identifier: MIT
"""Offline tests for the live scripts. Nothing here opens the engine. Run: python3 -I -B test/test_live.py"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SUMMIT = ROOT.parents[1]
sys.path[:0] = [str(ROOT / "live"), str(HERE)]
import engine
import live

HEADER = SUMMIT / "ane/upstream/linux-58/include"
EXPECT = {  # scenario: (script, verdict, exit code, words the reason must contain)
    ("first", "clean"): ("PASS", 0, ""), ("first", "noisy"): ("PASS", 0, ""),
    ("first", "bringup"): ("STOPPED", 1, "first firmware start"), ("first", "load"): ("STOPPED", 1, "ETIMEDOUT"),
    ("first", "wrong"): ("STOPPED", 1, "wrong answer, 1 of 128"), ("first", "stale"): ("STOPPED", 1, "'untouched': True"),
    ("first", "warning"): ("STOPPED", 1, "telemetry busy"), ("first", "awake"): ("STOPPED", 1, "still powered"),
    ("first", "camera"): ("STOPPED", 1, "apple-isp"), ("first", "camera-busy"): ("REFUSED", 2, "camera is in use"),
    ("first", "used"): ("REFUSED", 2, "brought-up"), ("first", "counter"): ("STOPPED", 1, "job counter"),
    ("first", "hang"): ("STOPPED", 1, "no answer within"), ("first", "died"): ("STOPPED", 1, "ended early"),
    ("repeat", "clean"): ("PASS", 0, ""), ("repeat", "late-wrong"): ("STOPPED", 1, "addition 8 of 20"),
    ("repeat", "run"): ("STOPPED", 1, "ETIMEDOUT"), ("repeat", "churn"): ("PASS", 0, ""),
}


def rehearse(script, scenario, *more):
    p = subprocess.run([str(ROOT / f"live-{script}.sh"), "--rehearse", scenario, *more],
                       capture_output=True, text=True, timeout=120)
    path = p.stdout.strip().splitlines()[-1].split("  ")[-1]
    return p, json.loads(Path(path).read_text())


class Scripts(unittest.TestCase):
    def test_every_outcome(self):
        for (script, scenario), (verdict, code, words) in EXPECT.items():
            with self.subTest(script=script, scenario=scenario):
                p, r = rehearse(script, scenario)
                self.assertEqual((r["verdict"], p.returncode), (verdict, code), p.stdout + p.stderr)
                self.assertIn(words, r.get("reason", ""))
                self.assertEqual(p.stderr, "")
                if scenario == "bringup":
                    self.assertIn("until the laptop restarts", r["advice"])
                elif code == 1:
                    self.assertIn("No restart is needed", r["advice"])

    def test_direct_replacement_finds_the_known_fault(self):
        p, r = rehearse("repeat", "churn", "--provoke")
        self.assertEqual((r["verdict"], p.returncode), ("STOPPED", 1))
        self.assertIn("direct replacement 1 of 20", r["reason"])
        p, r = rehearse("repeat", "clean", "--provoke")
        self.assertEqual(r["verdict"], "PASS", p.stdout)

    def test_no_run_without_the_word_go(self):
        for script in ("first", "repeat"):
            for args in ([], ["--provoke"], ["go"], ["--go", "x"]):
                p = subprocess.run([str(ROOT / f"live-{script}.sh"), *args], capture_output=True, text=True, timeout=20)
                self.assertEqual(p.returncode, 2, args)
                self.assertNotIn("  ok", p.stdout)

    def test_repeat_needs_a_pass_from_this_start(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "work") as d:
            d = Path(d)
            self.assertFalse(live.passed_first("b", d))
            (d / "first-1.json").write_text('{"boot": "b", "verdict": "PASS"}')
            self.assertTrue(live.passed_first("b", d))
            self.assertFalse(live.passed_first("other", d))
            (d / "first-2.json").write_text('{"boot": "b", "verdict": "STOPPED"}')
            self.assertFalse(live.passed_first("b", d))

    def test_interrupted_run_leaves_a_report(self):
        p = subprocess.Popen([sys.executable, "-I", "-B", "-c",
                              f"import sys; sys.path.insert(0, {str(ROOT / 'live')!r}); sys.argv=['l','repeat','--rehearse','awake'];"
                              "import live; sys.exit(live.main())"], stdout=subprocess.PIPE, text=True)
        time.sleep(0.8)
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=20)
        self.assertIn("STOPPED", out.splitlines()[-1])


class Stuck(unittest.TestCase):
    def test_a_request_stuck_in_the_kernel_is_reported_not_waited_for(self):
        class Never:
            pid, stdin = 1, open(os.devnull, "w")
            def poll(self): return None
            def send_signal(self, s): pass
            def wait(self, t): raise subprocess.TimeoutExpired("x", t)
        run = live.Run.__new__(live.Run)
        run.proc = Never()
        with self.assertRaises(live.Stuck):
            run.end()


class Interface(unittest.TestCase):
    def test_structures_match_the_kernel_header(self):
        names = {"drm_ane_get_caps": engine.CAPS, "drm_ane_h16_section": engine.SECTION, "drm_ane_h16_load": engine.LOAD,
                 "drm_ane_h16_buffer": engine.BUFFER, "drm_ane_h16_exec": engine.EXEC}
        offsets = {"drm_ane_h16_load": ["hwx_ptr", "hwx_size", "sections_ptr", "section_count", "flags", "surface_count", "pad",
                                        "surface_size", "surface_direction"]}
        lines = [f'printf("%zu\\n", sizeof(struct {n}));' for n in names]
        lines += [f'printf("%zu\\n", offsetof(struct {s}, {f}));' for s, fs in offsets.items() for f in fs]
        lines += [f'printf("%lu\\n", (unsigned long){n});' for n in
                  ("DRM_IOCTL_ANE_GET_CAPS", "DRM_IOCTL_ANE_H16_LOAD", "DRM_IOCTL_ANE_H16_EXEC")]
        code = '#include <stdio.h>\n#include <stddef.h>\n#include <drm/ane_accel.h>\nint main(void){' + "".join(lines) + "}"
        with tempfile.TemporaryDirectory(dir=ROOT / "work") as d:
            subprocess.run(["gcc", "-x", "c", "-", "-isystem", str(HEADER / "uapi"), "-I/usr/include/libdrm", "-o", f"{d}/t"],
                           input=code, text=True, check=True)
            got = [int(x) for x in subprocess.run([f"{d}/t"], capture_output=True, text=True, check=True).stdout.split()]
        want = [s.size for s in names.values()] + [0, 8, 16, 24, 28, 32, 36, 40, 72]
        self.assertEqual(got, want + [engine.GET_CAPS, engine.H16_LOAD, engine.H16_EXEC])

    def test_sections_match_the_kernels_own_builder(self):
        import importlib.util
        path = SUMMIT / "ane/upstream/linux-58/tools/testing/selftests/drivers/ane/h16-sections.py"
        spec = importlib.util.spec_from_file_location("sections", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for d in (ROOT / "programs").iterdir():
            built = module.build((d / "program.hwx").read_bytes())[0]
            self.assertEqual([bytes(b) for b in built], [(d / s).read_bytes() for s in engine.SECTIONS], d.name)


class KernelLog(unittest.TestCase):
    def follow(self, *lines):
        with tempfile.NamedTemporaryFile("w", dir=ROOT / "work", suffix=".log") as f:
            log = live.Log(f.name)
            f.write("".join(x + "\n" for x in lines))
            f.flush()
            return log.poll(), log

    def test_ordinary_driver_lines_pass(self):
        dev = "ane_t6021 508000000.neural-processor: "
        bad, log = self.follow(*(f"6,1,5,-;{dev}{t}" for t in (
            "H17 ANE: first bring-up for a request: 0", "H17 ANE: up for a request", "H17 ANE: powered down",
            "H17 ANE: EXCLAVE_MODE_STOP (0x31) completed on channel 1", "H17 ANE: mcache size 0x400000, spill DSID 0x1",
            "H17 ANE: SUSPEND reply 24 00 fa 11", "H17 ANE: idle: parked until the next request",
            "H17 ANE: firmware stopped, status 0x2e", "ANE map: firmware heap tail at 0x1 bytes 0x2")))
        self.assertEqual(bad, [])
        self.assertEqual(len(log.lines), 9)

    def test_surprises_stop(self):
        dev = "ane_t6021 508000000.neural-processor: "
        for line in (f"6,1,5,-;{dev}H17 ANE: up for a request FAILED", f"6,1,5,-;{dev}H17 ANE: first bring-up for a request: -110",
                     f"4,1,5,-;{dev}anything at warning level", "3,1,5,-;apple-dart 509800000.iommu: translation fault",
                     "4,1,5,-;apple-isp 580000000.isp: firmware refused", "1,1,5,-;Unable to handle kernel paging request",
                     "0,1,5,-;SError Interrupt on CPU3", f"6,1,5,-;{dev}SHAREDMALLOC refused tuple=1/2/3 error=-12",
                     "3,1,5,-;INFO: task python3:123 blocked for more than 120 seconds."):
            self.assertEqual(len(self.follow(line)[0]), 1, line)

    def test_unrelated_lines_do_not_stop(self):
        bad, log = self.follow("4,1,5,-;brcmfmac: roam failed", "3,1,5,-;usb 1-1: device descriptor read error", " SUBSYSTEM=usb")
        self.assertEqual((bad, log.other), ([], 2))

    def test_todays_real_log_reads_cleanly(self):
        log = live.Log("/dev/kmsg")
        os.lseek(log.fd, 0, os.SEEK_SET)
        log.poll()
        self.assertGreater(len(log.lines) + log.other, 500)
        self.assertEqual([x for x in log.bad if "neural" in x or "isp" in x], [])


if __name__ == "__main__":
    unittest.main()
