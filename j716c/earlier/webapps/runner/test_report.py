# SPDX-License-Identifier: MIT
"""Tests for report.py on synthetic evidence. Run: python3 -I -B runner/test_report.py"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402

PACE = {"raf_interval_ms": {"n": 119, "median": 16.7, "p95": 17.2, "jank_pct": 0.8}}


def page(passed=5, failed=0, **kw):
    return dict({"passed": passed, "failed": failed, "checks": [], "metrics": PACE}, **kw)


def mode(name, hw=True, **over):
    m = {"mode": name, "browser": {"product": "Chrome/153"}, "aborted": None, "sandbox": {"adequate": True},
         "gpu":{"aux":{"sandboxed":True,"inProcessGpu":False}},
         "gpu_process": {"verdict": "ok"},
         "pages": {"webgl2": page(renderer={"renderer": "ANGLE (Mesa)" if hw else "SwiftShader", "software": not hw}),
                   "canvas2d": page(), "video": page(), "webcodecs": page(), "webgpu": page(0, 0)}}
    m.update(over)
    return m


class T(unittest.TestCase):
    def run_report(self, modes, guard=None):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "results.json").write_text(json.dumps({"modes": modes}))
            Path(d, "guard.json").write_text(json.dumps(guard or {"aborted": None}))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = report.main([d])
        return rc, out.getvalue()

    def test_first_qualified_gpu_mode_wins(self):
        bad_default = mode("default", hw=False)
        rc, out = self.run_report([mode("software", hw=False), bad_default, mode("angle-gl"), mode("angle-vulkan")])
        self.assertEqual(rc, 0)
        self.assertIn("default       not qualified: WebGL 2 not on the hardware renderer", out)
        self.assertIn("suggested per-app profile: angle-gl", out)

    def test_failures_and_unsteady_pacing_disqualify(self):
        g = mode("default")
        g["pages"]["video"] = page(3, 1)
        v = mode("angle-vulkan")
        v["pages"]["canvas2d"]["metrics"] = {"raf_interval_ms": {"n": 119, "median": 33.4, "jank_pct": 12}}
        rc, out = self.run_report([mode("software", hw=False), g, v])
        self.assertIn("video not passing", out)
        self.assertIn("canvas2d pacing unsteady", out)
        self.assertIn("suggested per-app profile: software", out)

    def test_abort_and_offered_failing_webgpu(self):
        a = mode("default", aborted="SoC die 71.0 C > 70 C")
        w = mode("angle-gl")
        w["pages"]["webgpu"] = page(1, 1, adapter={"vendor": "x"})
        rc, out = self.run_report([a, w], {"aborted": "SoC die 71.0 C > 70 C", "modes_not_run": ["angle-vulkan"]})
        self.assertIn("aborted: SoC die", out)
        self.assertIn("webgpu offered but failing", out)
        self.assertIn("none (keep apps as they are)", out)

    def test_wayland_requires_real_window_and_successful_compositor(self):
        m=mode("wl-vulkan", surface="xwayland")
        self.assertFalse(report.judge(m)[0])
        m.update(surface="xdg_shell",compositor="gles2")
        self.assertFalse(report.judge(m)[0])
        m["class"]={"accelerated":True}
        self.assertTrue(report.judge(m)[0])
        m["pages"]["webgl2"]["page"]="canvas2d"
        self.assertFalse(report.judge(m)[0])

    def test_webgpu_hardware_qualification(self):
        m=mode("wl-vulkan",surface="xdg_shell")
        w=page(4,0,adapter={"fallback":False,"software":False},page="webgpu",mode="wl-vulkan")
        m["pages"]["webgpu"]=w
        self.assertIn("hardware WebGPU: angle-vulkan",self.run_report([m])[1])
        for k in ("software","fallback"):
            w["adapter"][k]=True
            self.assertFalse(report.hardware_webgpu(m))
            w["adapter"][k]=False
        m["pages"]["webwork"]=page(4,1)
        self.assertFalse(report.judge(m)[0])

    def test_abort_cancels_partial_success(self):
        rc,out=self.run_report([mode("default")],{"aborted":"kernel warning"})
        self.assertIn("none (keep apps as they are)",out)

    def test_browser_status_does_not_replace_gpu_process_proof(self):
        for aux in ({},{"sandboxed":False,"inProcessGpu":False},{"sandboxed":True,"inProcessGpu":True}):
            m=mode("wl-vulkan",surface="xdg_shell",gpu={"aux":aux})
            self.assertIn("GPU process sandbox",self.run_report([m])[1])
            self.assertFalse(report.judge(m)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
