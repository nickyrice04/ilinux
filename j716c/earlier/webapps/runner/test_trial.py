# SPDX-License-Identifier: MIT
"""Tests for trial.py without a browser or GPU: pure logic, then a fake
"browser" that speaks DevTools over fds 3/4 inside the real bubblewrap sandbox
(software-mode layout, no device nodes) and reports what it can see.
Run: python3 -I -B runner/test_trial.py"""
import datetime as dt
import fcntl
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trial  # noqa: E402

FAKE = r'''#!/usr/bin/python3 -IB
import json, os, socket, sys, time
from pathlib import Path
beh = json.loads(Path(__file__).with_name("behaviour.json").read_text())
def status(key):
    for ln in open("/proc/self/status"):
        if ln.startswith(key + ":"):
            return ln.split(":", 1)[1].strip()
def nested_userns():
    pid = os.fork()
    if pid == 0:
        try:
            os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWPID | os.CLONE_NEWNET)
            os._exit(0)
        except OSError:
            os._exit(1)
    return os.waitpid(pid, 0)[1] == 0
def net():
    try:
        socket.create_connection(("192.0.2.1", 9), timeout=1).close()
        return "connected"
    except OSError as e:
        return type(e).__name__
home = []
for root, dirs, files in os.walk("/home"):
    home.append(root)
    if len(home) > 50:
        break
facts = {
    "argv": sys.argv[1:], "env": sorted(os.environ), "uid": os.getuid(), "pid": os.getpid(),
    "hostname": socket.gethostname(), "machine_id": Path("/etc/machine-id").read_text().strip(),
    "dev_dri": os.path.exists("/dev/dri"), "dev": sorted(os.listdir("/dev")),
    "net_ifaces": sorted(l.split(":")[0].strip() for l in open("/proc/net/dev").readlines()[2:]),
    "connect": net(), "run": sorted(os.listdir("/run")), "run_user": os.path.exists("/run/user"),
    "home_dirs": home, "no_new_privs": status("NoNewPrivs"), "nested_userns": nested_userns(),
    "fds": sorted(int(x) for x in os.listdir("/proc/self/fd")), "cwd": os.getcwd(),
}
sys.stderr.write("[1:1:WARNING:gpu_init.cc(1)] fake gpu line 0xdeadbeef\n")
sys.stderr.write("[1:1:INFO:other.cc(1)] unrelated line that must not be kept\n")
sys.stderr.flush()
if "--remote-debugging-pipe" not in sys.argv:
    sys.exit(9)
rd, wr = os.fdopen(3, "rb", buffering=0), os.fdopen(4, "wb", buffering=0)
buf, url, evals = b"", "", 0
def send(obj):
    wr.write(json.dumps(obj).encode() + b"\0")
PAGE = {"schema": "webapps-page/1", "checks": [{"name": "fake check", "pass": True, "detail": ""}], "passed": 1,
        "failed": 0, "available": {}, "metrics": {"raf_interval_ms": {"n": 119, "median": 16.7, "p95": 17.1, "jank_pct": 0}},
        "notes": [json.dumps(facts)]}
while True:
    chunk = rd.read(65536)
    if not chunk:
        sys.exit(0)
    buf += chunk
    while b"\0" in buf:
        raw, buf = buf.split(b"\0", 1)
        m = json.loads(raw)
        mid, meth, p = m["id"], m["method"], m.get("params", {})
        res = None
        if meth == "Browser.getVersion":
            if beh.get("die"):
                sys.exit(3)
            res = {"product": "FakeBrowser/1.0", "revision": "r1", "jsVersion": "0", "userAgent": "ua"}
        elif meth == "Target.getTargets":
            res = {"targetInfos": [{"targetId": "T1", "type": "page"}]}
        elif meth == "Target.attachToTarget":
            res = {"sessionId": "S1"}
        elif meth == "Page.navigate":
            url, evals = p["url"], 0
            res = {"frameId": "F1"}
        elif meth == "Runtime.evaluate":
            evals += 1
            if beh.get("crash_after") and evals >= beh["crash_after"]:
                sys.stderr.write("[1:1:ERROR:gpu_process_host.cc(1)] GPU process exited unexpectedly: exit_code=139\n")
                sys.stderr.flush()
                time.sleep(60)
            if beh.get("init_fallback") and evals == 1:
                sys.stderr.write("[1:1:WARNING:gpu_main.cc(397)] gpu initialization completed init_success:0\n"
                                 "[1:1:ERROR:gpu_process_host.cc(1054)] GPU process exited unexpectedly: exit_code=1024\n")
                sys.stderr.flush()
            if url.startswith("file://"):
                name = url.rsplit("/", 1)[1].split(".")[0]
                page = dict(PAGE, page=name, mode=url.split("mode=")[-1])
                if name == "webgl2":
                    page["renderer"] = {"renderer": "FakeGL (hardware)", "software": False}
                val = "" if evals < 2 or beh.get("hang") else json.dumps(page)
            elif url == "chrome://sandbox":
                val = ("Sandbox Status\nLayer 1 Sandbox\tNamespace\nPID namespaces\tYes\nNetwork namespaces\tYes\n"
                       "Seccomp-BPF sandbox\tYes\nSeccomp-BPF sandbox supports TSYNC\tYes\nYou are adequately sandboxed.")
            elif url == "chrome://gpu":
                val = ("Graphics Feature Status\nWebGL: Hardware accelerated\nProblems Detected\n"
                       "Accelerated video decode has been disabled 0x1234abcd\nLog Messages\n[1:1] fake log\n"
                       "Version Information\nData exported\n")
            else:
                val = ""
            res = {"result": {"type": "string", "value": val}}
        elif meth == "SystemInfo.getInfo" and beh.get("no_sysinfo"):
            res = None
        elif meth == "SystemInfo.getInfo":
            res = {"gpu": {"devices": [{"vendorId": 4203, "deviceId": 4660, "vendorString": "Fake", "deviceString": "FakeGPU",
                                        "driverVendor": "Mesa", "driverVersion": "26.3"}],
                           "auxAttributes": {"glRenderer": "FakeGL", "sandboxed": True, "secret": "x"},
                           "featureStatus": {"gpu_compositing": "enabled", "webgl2": "enabled", "video_decode": "disabled_software",
                                             "bogus": "x"},
                           "driverBugWorkarounds": ["a", "b"], "videoDecoding": [{"profile": "vp9 profile0"}], "videoEncoding": []}}
        elif meth == "Browser.close":
            send({"id": mid, "result": {}})
            sys.exit(0)
        if res is None:
            send({"id": mid, "error": {"message": "unknown " + meth}})
        else:
            if "sessionId" in m:
                send({"method": "Fake.event", "params": {}, "sessionId": m["sessionId"]})
            send({"id": mid, "result": res})
'''


class FakeGuard:
    def __init__(self, abort_after=None):
        self.n, self.abort_after = 0, abort_after

    def tick(self):
        self.n += 1
        if self.abort_after and self.n >= self.abort_after:
            raise trial.Abort("fake guard abort")


class Pure(unittest.TestCase):
    def test_modes_and_common_flags_are_safe(self):
        for m in trial.MODES.values():
            trial.check_flags(trial.COMMON + m["flags"])
        for bad in ("--no-sandbox", "--disable-gpu-sandbox", "--ignore-gpu-blocklist", "--enable-unsafe-webgpu",
                    "--enable-unsafe-swiftshader", "--allow-file-access-from-files", "--remote-debugging-port=9222",
                    "--single-process", "--in-process-gpu", "--disable-web-security", "--no-zygote", "--test-type"):
            with self.assertRaises(SystemExit, msg=bad):
                trial.check_flags(["--headless", bad])
        trial.check_flags(["--enable-features=Vulkan", "--use-angle=gl", "--disable-gpu"])

    def test_bwrap_layout(self):
        sw = trial.bwrap_cmd("software", "/usr/bin/chromium", "/tmp/mid", dri=["/dev/dri/renderD128"])
        gl = trial.bwrap_cmd("angle-gl", "/usr/bin/chromium", "/tmp/mid", dri=["/dev/dri/renderD128"])
        for c in (sw, gl):
            for f in ("--unshare-user", "--unshare-pid", "--unshare-net", "--unshare-ipc", "--unshare-uts",
                      "--die-with-parent", "--new-session", "--clearenv"):
                self.assertIn(f, c)
            self.assertNotIn("--disable-userns", c)           # Chromium's own sandbox needs nested namespaces
            self.assertNotIn("/run/user", " ".join(c))
            self.assertNotIn("/dev/dri/card", " ".join(c))    # never the display nodes
        self.assertNotIn("/dev/dri/renderD128", sw)
        i = gl.index("--dev-bind")
        self.assertEqual(gl[i:i + 3], ["--dev-bind", "/dev/dri/renderD128", "/dev/dri/renderD128"])
        self.assertEqual(gl[-4:], ["--enable-gpu", "--use-gl=angle", "--use-angle=gl-egl", "about:blank"])
        j = gl.index("EGL_PLATFORM")
        self.assertEqual(gl[j - 1:j + 2], ["--setenv", "EGL_PLATFORM", "surfaceless"])
        self.assertLess(j, gl.index("/usr/bin/chromium"))
        self.assertNotIn("EGL_PLATFORM", sw)

    def test_kernel_filter(self):
        t = trial.kmsg_trouble
        self.assertTrue(t("aurora 2302600000.gpu: RTKit: Initializing (protocol version 12)"))
        self.assertFalse(t("aurora 2302600000.gpu: RTKit: Initializing (protocol version 12)", any_gpu_line=False))
        self.assertTrue(t("aurora 2302600000.gpu: GPU fault at 0x1234", any_gpu_line=False))
        self.assertTrue(t("[drm:foo_bar] *ERROR* flip_done timed out", any_gpu_line=False))
        self.assertTrue(t("WARNING: CPU: 3 PID: 1 at drivers/gpu/drm/x.c:1 f+0x1/0x2", any_gpu_line=False))
        self.assertTrue(t("apple-dcp 48ae00000.dcp: RTKit: firmware crashed", any_gpu_line=False))
        for ok in ("apple-dcp 48ae00000.dcp: RTKit: syslog message: UPTSQManager.cpp:131: IOMFB: clearing M3 reset",
                   "apple-dcp 48ae00000.dcp: RTKit: syslog message: peDCP_H17GSCD.cpp:19345: ERB: Early release buffer "
                   "feature not recommended, check timings for the platform",
                   "apple-dcp 48ae00000.dcp: RTKit: syslog message: peDCP_H17GSCD.cpp:13519: IOMFB: panel charge parity violation",
                   "DCP: [RIN] Not enabling kIOMFBSupportRelbufInfoCb for clients",
                   "usb 1-1: new high-speed USB device number 3",
                   "[UFW BLOCK] IN=x OUT= MAC=aa:bb:cc:dd:ee:ff SRC=192.0.2.1 gpu error"):
            self.assertFalse(t(ok), ok)
        self.assertEqual(trial.redact("x 0xdeadbeef y 0x12"), "x 0x… y 0x12")

    def test_gpu_process_verdict(self):
        v = lambda s: trial.gpu_process_verdict(s)[0]
        old_init = "Exiting GPU process due to errors during initialization\n"
        init = "[1:1:WARNING:gpu_main.cc(397)] gpu initialization completed init_success:0\n"
        ex = "[1:1:ERROR:gpu_process_host.cc(1054)] GPU process exited unexpectedly: exit_code=%d\n"
        self.assertEqual(v("all fine\n[x] gpu initialization completed init_success:1"), "ok")
        for sig in (139, 11, 133, 5, 134, 6, 159, 31, 9, 4):      # raw wait status of a signal death
            self.assertEqual(v(init + ex % sig), "crash", sig)
        self.assertEqual(v(ex % 1024), "init_fallback")          # exit(RESULT_CODE_GPU_DEAD_ON_ARRIVAL)
        self.assertEqual(v(init + ex % 1024), "init_fallback")
        self.assertEqual(v(init + ex % 8704), "init_fallback")    # another exit code, but init failure was logged
        self.assertEqual(v(ex % 8704), "crash")                   # unexplained exit: conservative
        self.assertEqual(v(old_init + ex % 8704), "init_fallback")
        self.assertEqual(v(init + ex % 1024 + ex % 139), "crash")  # fallback, then a real crash
        self.assertEqual(v("GPU process isn't usable. Goodbye."), "crash")
        self.assertEqual(v(init + ex % 1024 + "GPU process isn't usable. Goodbye."), "init_fallback")

    def test_sandbox_and_gpu_page_parsing(self):
        st = trial.sandbox_status("Layer 1 Sandbox\tNamespace\nPID namespaces\tYes\nSeccomp-BPF sandbox\tYes\n"
                                  "Seccomp-BPF sandbox supports TSYNC\tYes\nYou are adequately sandboxed.")
        self.assertEqual(st["Layer 1 Sandbox"], "Namespace")
        self.assertEqual(st["Seccomp-BPF sandbox"], "Yes")
        self.assertTrue(st["adequate"])
        self.assertFalse(trial.sandbox_status("Layer 1 Sandbox\tNone\nYou are not adequately sandboxed.")["adequate"])
        g = trial.gpu_page_sections("Graphics Feature Status\nWebGL: on\nProblems Detected\nbad 0xabcdef12\n"
                                    "Version Information\nx\nLog Messages\nm1\n")
        self.assertEqual(g, {"Problems Detected": ["bad 0x…"], "Log Messages": ["m1"]})

    def test_sensors_from_fake_sysfs(self):
        with tempfile.TemporaryDirectory() as d:
            def w(p, s):
                Path(d, p).parent.mkdir(parents=True, exist_ok=True)
                Path(d, p).write_text(s)
            w("class/thermal/thermal_zone0/type", "macsmc-battery\n")
            w("class/thermal/thermal_zone0/temp", "28500\n")
            w("class/thermal/thermal_zone1/type", "macsmc_soc_die\n")
            w("class/thermal/thermal_zone1/temp", "47200\n")
            w("class/hwmon/hwmon3/temp1_input", "61500\n")
            w("class/power_supply/macsmc-ac/type", "Mains\n")
            w("class/power_supply/macsmc-ac/online", "1\n")
            self.assertEqual(trial.soc_die_c(d), 47.2)
            self.assertEqual(trial.all_temps_max_c(d), 61.5)
            self.assertTrue(trial.on_mains(d))
            w("class/power_supply/macsmc-ac/online", "0\n")
            self.assertFalse(trial.on_mains(d))

    def test_window(self):
        now = dt.datetime(2026, 12, 21, 6, 50, tzinfo=trial.TZ)
        a, b = trial.parse_window("06:47-07:03", now)
        self.assertTrue(a <= now < b)
        self.assertEqual((b - a).total_seconds(), 16 * 60)

    def test_classify_and_summary(self):
        r = {"mode": "default", "why": "w", "flags": [], "errors": [], "aborted": None, "exit_code": 0,
             "browser": {"product": "Chrome/153"}, "sandbox": {"adequate": True, "Layer 1 Sandbox": "Namespace"},
             "gpu": {"feature_status": {"gpu_compositing": "enabled", "2d_canvas": "enabled"}},
             "gpu_process": {"verdict": "ok"},
             "pages": {"webgl2": {"renderer": {"renderer": "ANGLE (Mesa)", "software": False}, "passed": 9, "failed": 0,
                                  "checks": [], "metrics": {"raf_interval_ms": {"n": 119, "median": 16.7, "p95": 17, "jank_pct": 0}}},
                       "webgpu": {"passed": 0, "failed": 0, "checks": []},
                       "video": {"passed": 1, "failed": 1, "checks": [{"name": "vp9-mse: x", "pass": False}],
                                 "metrics": {"vp9-mse": {"presentation_interval_ms": {"median": 33.3}, "dropped": 0}}}}}
        c = trial.classify(r)
        self.assertTrue(c["accelerated"])
        self.assertEqual(c["webgpu"], "unavailable")
        r["class"] = c
        s = trial.summarize([r], {"now": "n", "window": "w"})
        self.assertIn("ACCELERATED: yes", s)
        self.assertIn("webgpu    unavailable", s)
        self.assertIn("video     fail", s)
        self.assertIn("rAF median 16.7 ms", s)
        self.assertIn("vp9-mse 33.3 ms drop 0", s)


class Sandboxed(unittest.TestCase):
    """The fake browser runs inside the same bubblewrap layout as the real one (software mode)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="webapps-test-")
        self.d = Path(self.tmp.name)
        self.fake = self.d / "fake-chromium"
        self.fake.write_text(FAKE)
        self.fake.chmod(0o755)
        self.out = self.d / "out"
        self.out.mkdir()
        self.mid = self.d / "machine-id"
        self.mid.write_text("0eb0a99500000000000000000000beef\n")
        self.behave({})

    def tearDown(self):
        self.tmp.cleanup()

    def behave(self, b):
        (self.d / "behaviour.json").write_text(json.dumps(b))

    def run_fake(self, guard=None, pages=("webgl2", "canvas2d"), mode="software"):
        return trial.run_mode(mode, list(pages), str(self.fake), guard or FakeGuard(), self.out, self.mid,
                              dri=[], extra_ro=[self.d])

    def test_end_to_end_and_isolation(self):
        t0 = time.time()
        r = self.run_fake()
        self.assertEqual(r["errors"], [])
        self.assertIsNone(r["aborted"])
        self.assertEqual(r["exit_code"], 0)
        self.assertEqual(r["browser"]["product"], "FakeBrowser/1.0")
        self.assertEqual(trial.page_status(r["pages"]["webgl2"]), "pass")
        self.assertTrue(r["sandbox"]["adequate"])
        self.assertEqual(r["gpu"]["feature_status"], {"gpu_compositing": "enabled", "webgl2": "enabled",
                                                      "video_decode": "disabled_software"})
        self.assertEqual(r["gpu"]["devices"], [{"vendorString": "Fake", "deviceString": "FakeGPU", "driverVendor": "Mesa",
                                                "driverVersion": "26.3"}])     # no numeric IDs kept
        self.assertNotIn("secret", r["gpu"]["aux"])
        self.assertEqual(r["gpu_page"]["Problems Detected"], ["Accelerated video decode has been disabled 0x…"])
        self.assertLess(time.time() - t0, 20)
        f = json.loads(r["pages"]["webgl2"]["notes"][0])
        self.assertEqual(set(f["env"]), {"PATH", "LANG", "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "TMPDIR", "PWD"})
        self.assertFalse(f["dev_dri"])
        self.assertEqual(f["net_ifaces"], ["lo"])
        self.assertNotEqual(f["connect"], "connected")
        self.assertEqual(f["run"], [])
        self.assertEqual(f["hostname"], "webapps-lab")
        self.assertEqual(f["machine_id"], "0eb0a99500000000000000000000beef")
        self.assertEqual(f["no_new_privs"], "1")
        self.assertTrue(f["nested_userns"], "Chromium's namespace sandbox needs nested user namespaces")
        self.assertEqual(f["cwd"], "/tmp/home")
        self.assertLessEqual(set(f["fds"]), {0, 1, 2, 3, 4, 5}, "only stdio, the two pipe fds and the listing fd")
        self.assertIn(3, f["fds"])
        self.assertIn(4, f["fds"])
        visible = [p for p in f["home_dirs"] if p.startswith(str(trial.ROOT)) and p != str(trial.ROOT)]
        self.assertTrue(all(p.startswith((str(trial.ROOT / "pages"), str(trial.ROOT / "fixtures"))) for p in visible), visible)
        self.assertFalse(any(Path(p).name in ("evidence", "runner", "perapp", "docs") for p in f["home_dirs"]))
        self.assertIn("--remote-debugging-pipe", f["argv"])
        self.assertIn("--disable-gpu", f["argv"])
        log = (self.out / "software.chromium.log").read_text()
        self.assertIn("fake gpu line 0x…", log)
        self.assertNotIn("unrelated line", log)
        self.assertFalse((self.out / "software.chromium.raw.log").exists())

    def test_gpu_process_crash_aborts_and_kills(self):
        self.behave({"crash_after": 1})
        t0 = time.time()
        r = self.run_fake()
        self.assertIn("GPU process crash", r["aborted"])
        self.assertNotEqual(r["exit_code"], 0)
        self.assertLess(time.time() - t0, 15)
        self.assertEqual(r["gpu_process"]["verdict"], "crash")
        time.sleep(0.5)
        left = [p for p in os.listdir("/proc") if p.isdigit() and str(self.fake).encode() in self._cmdline(p)]
        self.assertEqual(left, [], "no sandboxed process may outlive an abort")

    @staticmethod
    def _cmdline(pid):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                return f.read()
        except OSError:
            return b""

    def test_missing_system_info_is_recorded_not_fatal(self):
        self.behave({"no_sysinfo": True})
        r = self.run_fake(pages=("webgl2",))
        self.assertIsNone(r["aborted"])
        self.assertEqual(r["exit_code"], 0)
        self.assertTrue(r["sandbox"]["adequate"])
        self.assertTrue(any(e.startswith("gpu: RuntimeError") for e in r["errors"]), r["errors"])

    def test_init_fallback_is_a_result(self):
        self.behave({"init_fallback": True})
        r = self.run_fake()
        self.assertIsNone(r["aborted"])
        self.assertEqual(r["gpu_process"]["verdict"], "init_fallback")
        self.assertEqual(r["exit_code"], 0)

    def test_guard_abort_kills_browser(self):
        t0 = time.time()
        r = self.run_fake(guard=FakeGuard(abort_after=3))
        self.assertEqual(r["aborted"], "fake guard abort")
        self.assertNotEqual(r["exit_code"], 0)
        self.assertLess(time.time() - t0, 15)

    def test_page_timeout_and_browser_death(self):
        self.behave({"hang": True})
        with mock.patch.object(trial, "PAGE_TIMEOUT_DEFAULT", 1):
            r = self.run_fake(pages=("canvas2d",))
        self.assertEqual(trial.page_status(r["pages"]["canvas2d"]), "timeout")
        self.assertIsNone(r["aborted"])
        self.behave({"die": True})
        r = self.run_fake()
        self.assertTrue(r["errors"] and "BrowserGone" in r["errors"][0], r["errors"])

    def test_main_guards_and_full_run(self):
        now = dt.datetime.now(trial.TZ)
        win = f"{(now - dt.timedelta(minutes=1)):%H:%M}-{(now + dt.timedelta(minutes=10)):%H:%M}"
        if (now + dt.timedelta(minutes=10)).date() != now.date():
            self.skipTest("too close to midnight")
        lock = self.d / "test.lock"
        base = ["--window", win, "--lock", str(lock), "--chromium", str(self.fake), "--modes", "software",
                "--pages", "webgl2", "--budget", "120"]
        with mock.patch.object(trial, "on_mains", return_value=True), \
                mock.patch.object(trial, "soc_die_c", return_value=45.0), \
                mock.patch.object(trial, "all_temps_max_c", return_value=50.0), \
                mock.patch.object(trial, "kernel_gpu_lines", return_value=[]), \
                mock.patch.object(trial, "EXTRA_RO", [self.d]), \
                mock.patch.object(trial, "render_nodes", return_value=[]):
            self.assertEqual(trial.main(base[:1] + ["00:00-00:01"] + base[2:] + ["--out", str(self.d / "o1")]), 3)
            fd = os.open(lock, os.O_RDWR | os.O_CREAT)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertTrue(trial.lock_held_elsewhere(str(lock)))
            self.assertEqual(trial.main(base + ["--out", str(self.d / "o2")]), 3)
            os.close(fd)
            self.assertFalse(trial.lock_held_elsewhere(str(lock)))
            with mock.patch.object(trial, "soc_die_c", return_value=61.0):
                self.assertEqual(trial.main(base + ["--out", str(self.d / "o3")]), 3)
            with mock.patch.object(trial, "on_mains", return_value=False):
                self.assertEqual(trial.main(base + ["--out", str(self.d / "o4")]), 3)
            with mock.patch.object(trial, "kernel_gpu_lines", return_value=["aurora x: GPU fault"]):
                self.assertEqual(trial.main(base + ["--out", str(self.d / "o5")]), 3)
            self.assertEqual(trial.main(base + ["--modes", "nope"]), 2)
            self.assertEqual(trial.main(base + ["--out", str(self.d / "o6")]), 0)
            self.assertEqual(sorted(p.name for p in (self.d / "o6").iterdir()),
                             ["guard.json", "results.json", "software.chromium.log", "summary.txt"])
            g = json.loads((self.d / "o6" / "guard.json").read_text())
            self.assertTrue(g["lock_taken"])
            self.assertIsNone(g["aborted"])
            self.assertIn("software", (self.d / "o6" / "summary.txt").read_text())
            calls = [0]

            def warming(sysfs="/sys"):
                calls[0] += 1
                return 45.0 if calls[0] == 1 else 71.5

            with mock.patch.object(trial, "soc_die_c", side_effect=warming):
                self.assertEqual(trial.main(base + ["--out", str(self.d / "o7")]), 4)
            self.assertIn("> 70 C", json.loads((self.d / "o7" / "guard.json").read_text())["aborted"])
        self.assertFalse(any(p.name.startswith("o") for p in (trial.ROOT / "evidence").iterdir()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
