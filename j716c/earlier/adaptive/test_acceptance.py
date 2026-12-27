"""Synthetic negative controls for the final, read-only comparison."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acceptance as a


class Memory(unittest.TestCase):
    @staticmethod
    def example(kind, n, rate):
        plan = dict(kind=kind, hashes=dict(benchmark="one"))
        cells = {"18T "+op:dict(unit="GB/s", mac=100,
                                observations={"S":[80]*n, "H":[rate]*n})
                 for op in ("copy", "scale", "add", "triad")}
        return dict(plan=plan, metrics=cells)

    def setUp(self):
        self.first = self.example("memory", 3, 70)
        self.rest = self.example("bandwidth", 7, 90)

    def test_pool_values_instead_of_medians(self):
        copy = a.memory(self.first, self.rest)["copy"]
        self.assertEqual(copy["pct_mac"], 90)
        self.assertEqual(copy["wins"], 7)

    def test_incomplete(self):
        self.rest["metrics"]["18T add"]["observations"]["H"].pop()
        with self.assertRaisesRegex(ValueError, "missing pair"):
            a.memory(self.first, self.rest)

    def test_changed_reference(self):
        self.first["metrics"]["18T triad"]["mac"] = 123
        with self.assertRaisesRegex(ValueError, "memory units"):
            a.memory(self.first, self.rest)

    def test_different_binary(self):
        self.first["plan"]["hashes"]["benchmark"] = "other"
        with self.assertRaisesRegex(ValueError, "different memory"):
            a.memory(self.first, self.rest)


class Prompt(unittest.TestCase):
    def setUp(self):
        stages = [("loading", "inhibited"), ("waiting", "work"),
                  ("answer", "inhibited"), ("done", "ready")]
        trace = [dict(stage=k, state=v, t=i, request=2100, applied=2100, high=[1992,1992,1980])
                 for i,(k,v) in enumerate(stages)]
        trace[1].update(request=3696, applied=3696, high=[3696,3696,3648])
        summary = dict(profile="adaptive", timing="short", selected_single_mhz=3696, workers=1,
                       exit=0, answer_checked=True, original_before_answer=True,
                       profile_resumed=True, peak_wait_mhz=3696)
        self.data = dict(summary=summary, trace=trace)

    def test_checked(self):
        self.assertEqual(a.prompt(self.data, 1)["max_wait_mhz"], 3696)

    def test_delayed_return(self):
        self.data["trace"][2]["applied"] = 2652
        with self.assertRaisesRegex(ValueError, "prompt recovery"):
            a.prompt(self.data, 1)

    def test_profile_changed(self):
        self.data["summary"]["timing"] = "standard"
        with self.assertRaisesRegex(ValueError, "client result"):
            a.prompt(self.data, 1)

    def test_missing_trace(self):
        self.data["trace"].pop()
        with self.assertRaisesRegex(ValueError, "prompt order"):
            a.prompt(self.data, 1)


class Verified(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = f = Path(tmp.name)
        self.service = dict(MainPID="12", NRestarts="0")
        ev = [dict(original="adaptive", timing="short", level=3696, wake="1", service=self.service),
              dict(mode="adaptive")]
        (f/"events.jsonl").write_text("".join(json.dumps(e)+"\n" for e in ev))
        (f/"data.jsonl").write_text("{}\n")
        (f/"complete").write_text("{}")
        report = dict(sources={p.name:a.sha(p) for p in f.iterdir()})
        (f/"report.json").write_text(json.dumps(report))
        self.audit = {f.name:dict(summary_sha256=a.sha(f/"report.json"))}

    def check(self):
        return a.validate_run(self.folder, self.audit, self.service)

    def test_digest(self):
        self.assertEqual(len(self.check()["sources"]), 3)
        (self.folder/"data.jsonl").write_text("[]\n")
        with self.assertRaisesRegex(ValueError, "raw data"):
            self.check()

    def test_wrong_session(self):
        self.service["MainPID"] = "13"
        with self.assertRaisesRegex(ValueError, "wrong controller"):
            self.check()


if __name__ == "__main__":
    unittest.main()
