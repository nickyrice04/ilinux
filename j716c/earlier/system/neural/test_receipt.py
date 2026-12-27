"""No engine, no fresh system probes. Only the preflight is from a real archive."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receipt
import check_add as pkg


def synthetic():
    recorded = pkg.ANE / "evidence/preflight-20261221T022737.json"
    f = json.loads(recorded.read_bytes())
    before = dict(firmware_stage="probe", runtime_status="suspended", wedged="0", jobs=0, busy_ns=0)
    after = dict(before, firmware_stage="program", runtime_status="active", jobs=1, busy_ns=75000)
    stdout = (
        "sections built: buffer IDs {'in0': 5, 'in1': 6, 'y': 4}, BAR refs [(6, 5), (7, 6), (8, 4)], tasks 1\n"
        "device /dev/accel/accel0, H17\n"
        "loaded in 14.3 ms: 3 surfaces, sizes [256, 256, 256], directions [1, 1, 2]\n"
        "case 0 run 0: 128/128 exact, max 0 ulp\n"
        "host latency over 1 runs: p50 150.4 us, p90 150.4 us, p99 150.4 us, mean 150.4 us\n"
        "PASS\n"
    )
    s = dict(name="q2 first load+execute", argv=pkg.sdk().ane_run_argv(pkg.PKG, 1),
             rc=0, stderr="", seconds=0.27, stdout=stdout, kernel_log=[],
             before=before, after=after)
    return dict(stage="q2", started_unix=f["sample_unix"], result="PASS", steps=[s],
                preflight=f, package=pkg.verify())


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.row = synthetic()

    def test_synthetic(self):
        r = receipt.inspect(self.row)
        self.assertEqual(r["exact"], 128)
        self.assertEqual(r["single_host_us"], 150.4)
        self.assertIn("unsigned", r["evidence"])

    def test_reject(self):
        for path, value in [
            ("result", "ABORT"), ("stage", "q3"), ("started_unix", float("nan")),
            ("steps", []), ("steps", self.row["steps"] * 2), ("steps.0.rc", False),
            ("steps.0.argv.-1", "1"), ("steps.0.argv.3", "other-runner"),
            ("steps.0.stderr", "warning"), ("steps.0.seconds", .002),
            ("steps.0.after.wedged", "1"), ("steps.0.after.jobs", True),
            ("steps.0.before.jobs", 1), ("steps.0.after.jobs", 2),
            ("steps.0.after.busy_ns", 0), ("steps.0.after.busy_ns", 400000000),
            ("steps.0.after.firmware_stage", "probe"), ("steps.0.kernel_log", ["ANE: timed out"]),
            ("preflight.release", "7.3.0-1-79-ARCH"), ("preflight.failures", ["oops"]),
            ("preflight.state", "brought-up"), ("preflight.ac_online", False),
            ("preflight.sysfs.ane_stats.jobs", "1"), ("preflight.checks", {}),
            ("preflight.checks.journal_readable.ok", False), ("preflight.node.visible_holders", [1]),
            ("package.buffer_ids.y", 3), ("package.tasks", True), ("package.cases", 0)
        ]:
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                r = copy.deepcopy(self.row)
                obj = r
                names = path.split(".")
                for name in names[:-1]:
                    obj = obj[int(name)] if type(obj) is list else obj[name]
                obj[int(names[-1]) if type(obj) is list else names[-1]] = value
                receipt.inspect(r)

    def test_stdout(self):
        original = self.row["steps"][0]["stdout"]
        for a,b in [("128/128", "0/0"), ("128/128", "127/128"), ("128/128", "129/129"),
                    ("max 0", "max 1"), ("H17", "H16"), ("case 0 run 0", "case 0 run 1"),
                    ("tasks 1", "tasks 0"), ("directions [1, 1, 2]", "directions [1, 2, 1]"),
                    ("256", "16384"), ("p99 150.4", "p99 200.0"), ("PASS", ""),
                    ("PASS", "PASS\nPASS"), ("PASS", "FAIL\nPASS"), ("1 runs", "0 runs")]:
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                r = copy.deepcopy(self.row)
                r["steps"][0]["stdout"] = original.replace(a,b)
                receipt.inspect(r)

    def test_parser(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as d:
            p=Path(d)/"no-report"
            for bad in (b'{"x":1,"x":1}',b'{"x":NaN}',b'{"x":-Infinity}'):
                p.write_bytes(bad)
                with self.assertRaises(ValueError):
                    receipt.read(p)


if __name__ == "__main__":
    unittest.main()
