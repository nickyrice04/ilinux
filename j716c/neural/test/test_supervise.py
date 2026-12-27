# SPDX-License-Identifier: MIT
"""The watcher ends a command at the first surprise. On a made-up machine; the watched command is only a sleep."""
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "live"), str(ROOT / "test")]
import fake
import live
import supervise


class Watcher(unittest.TestCase):
    def go(self, command, limit=20, after=None):
        fake.build("repeat", "clean")
        e = fake.Engine("clean")
        folder = Path(tempfile.mkdtemp(dir=ROOT / "work"))
        (folder / "results").mkdir()
        self.addCleanup(shutil.rmtree, folder)
        m = live.Machine(fake.BASE)
        def before(run, _):
            run.rep["before"] = {"engine": m.engine(), "camera": m.camera(), "counters": m.counters()}
        if after:
            threading.Timer(0.6, after, [e]).start()
        with mock.patch.object(supervise, "Machine", lambda: m), mock.patch.object(supervise, "ready", before), \
             mock.patch.object(live, "ROOT", folder), mock.patch.object(sys, "argv", ["x", "t", str(limit), *command]):
            code = supervise.main()
        rep = json.loads(next((folder / "results").glob("*.json")).read_text())
        return code, rep

    def test_clean(self):
        self.assertEqual(self.go(["sleep", "0.5"])[0], 0)

    def test_surprises_end_the_command(self):
        cases = {"kernel": lambda e: e.log(4, "H17 ANE: telemetry busy"), "wedged": lambda e: e.put("wedged", "1"),
                 "camera": lambda e: (fake.BASE / "sys/bus/platform/devices/580000000.isp/power/runtime_status").write_text("active\n")}
        for word, do in cases.items():
            with self.subTest(word):
                start = time.monotonic()
                code, rep = self.go(["sleep", "30"], after=do)
                self.assertLess(time.monotonic() - start, 0.6 + 0.25 + 1)      # noticed and ended at once
                self.assertEqual((code, rep["verdict"]), (1, "STOPPED"))
                self.assertIn(word, rep["reason"])

    def test_failure_and_time_limit(self):
        self.assertIn("code 1", self.go(["false"])[1]["reason"])
        self.assertIn("still running", self.go(["sleep", "30"], limit=1)[1]["reason"])


if __name__ == "__main__":
    threading.excepthook = lambda _: None
    unittest.main(verbosity=2)
