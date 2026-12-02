"""Original orchestration tests: no upstream code, USB or IORegistry calls."""
import importlib.util
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("usb1_supervisor", Path(__file__).with_name("usb1_supervisor.py"))
supervisor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(supervisor)


class SupervisorTests(unittest.TestCase):
    def test_same_size_payload_swap_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            old, new = root / "old", root / "new"
            old.write_bytes(b"before")
            new.write_bytes(b"after!")
            profile = supervisor.Payload(new.name, new.stat().st_size, supervisor.digest(new))
            self.assertEqual(supervisor.verify_payload(root, profile), new)
            new.write_bytes(old.read_bytes())
            with self.assertRaisesRegex(ValueError, "Payload mismatch"):
                supervisor.verify_payload(root, profile)
            self.assertEqual(supervisor.BASELINE.size, supervisor.QUIET.size)
            self.assertNotEqual(supervisor.BASELINE.sha256, supervisor.QUIET.sha256)

    def test_profile_is_preserved_from_parent_preflight_to_child(self):
        root = Path(supervisor.__file__).resolve().parents[2]
        run_dir = root / "build" / "test-fake-receipt"
        for flags, profile in (([], supervisor.BASELINE), (["--quiet-stage2"], supervisor.QUIET),
                               (["--trace-stage2"], supervisor.TRACE)):
            with self.subTest(flags=flags), patch.object(supervisor, "check") as check, \
                    patch.object(supervisor, "supervise") as launch, patch("builtins.print"), \
                    patch.object(supervisor, "load_observation_budget",
                                 return_value={"sender_deadline_s": 23}) as admission, \
                    patch.object(supervisor.signal, "signal"), patch.object(sys, "argv", [
                        "supervisor", "--arm", "--host-tools-root", str(root),
                        "--run-dir", str(run_dir), *flags]):
                launch.return_value = {"status": "CHILD_EXITED", "child_exit": 0}
                self.assertEqual(supervisor.main(), 0)
                check.assert_called_once_with(root, root, profile)
                admission.assert_called_once_with(None, root, profile, run_dir.name)
                self.assertEqual(launch.call_args.kwargs["deadline"], 23)
                child_argv = launch.call_args.args[0]
                with patch.object(supervisor, "child", return_value=0) as child, \
                        patch.object(sys, "argv", child_argv[3:]):
                    self.assertEqual(supervisor.main(), 0)
                    child.assert_called_once_with(root, root, run_dir, profile)

    def test_quiet_preflight_never_arms_sender(self):
        with patch.object(sys, "argv", ["supervisor", "--host-tools-root", ".", "--quiet-stage2"]), \
                patch.object(supervisor, "check") as check, patch.object(supervisor, "supervise") as launch, \
                patch("builtins.print") as printed:
            self.assertEqual(supervisor.main(), 0)
            self.assertEqual(check.call_args.args[2], supervisor.QUIET)
            launch.assert_not_called()
            receipt = json.loads(printed.call_args.args[0])
            self.assertFalse(receipt["port_opened"])
            self.assertFalse(receipt["usb_discovery"])
            self.assertEqual(receipt["payload_sha256"], supervisor.QUIET.sha256)

    def test_filter_suppresses_identifiers_and_overlong_lines(self):
        events = []
        output = supervisor.EventFilter(events.append)
        output.write("serial=PRIVATE_SENTINEL /dev/cu.usbmodemPRIVATE_SENTINEL\n")
        output.write("x" * 10000 + "Vectoring to 0x1; no next-stage proxy request will be sent\n")
        output.write("USB1 full staged image verified: 18377038 bytes " + "a" * 64 + "\n")
        output.write("Vectoring to 0x123; no next-stage proxy request will be sent\n")
        self.assertEqual(events, ["FULL_READBACK_VERIFIED", "VECTOR_CALL_ENTERED"])
        self.assertNotIn("PRIVATE", json.dumps(events))

    def test_filter_requires_complete_correct_count_and_order(self):
        events = []
        output = supervisor.EventFilter(events.append)
        output.write("Vectoring to 0x1; no next-stage proxy request will be sent\n")
        output.write("USB1 full staged image verified: 18377034 bytes " + "a" * 64 + "\n")
        output.write("USB1 full staged image verified: 18377038 bytes " + "a" * 64)
        self.assertEqual(events, [])
        output.write("\n")
        self.assertEqual(events, ["FULL_READBACK_VERIFIED"])

    def test_split_messages_and_duplicate_suppression(self):
        events = []
        output = supervisor.EventFilter(events.append)
        line = "USB1 full staged image verified: 18377038 bytes " + "b" * 64 + "\n"
        for char in line:
            output.write(char)
        output.write(line)
        self.assertEqual(events, ["FULL_READBACK_VERIFIED"])

    def test_one_shot_and_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "spent"
            result = supervisor.supervise([sys.executable, "-I", "-c", "raise SystemExit(7)"], path, 2)
            self.assertEqual(result["child_exit"], 7)
            with self.assertRaises(FileExistsError):
                supervisor.supervise([sys.executable, "-c", "pass"], path, 2)

    def test_deadline_kills_descendant_before_delayed_write(self):
        with tempfile.TemporaryDirectory() as base:
            late = Path(base) / "must-not-exist"
            payload = "import time,pathlib; time.sleep(0.6); pathlib.Path(%r).write_text('bad')" % str(late)
            parent = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-I','-c',%r]); time.sleep(5)" % payload
            result = supervisor.supervise([sys.executable, "-I", "-c", parent], Path(base) / "spent", 0.15)
            self.assertEqual(result["status"], "DEADLINE_KILLED")
            time.sleep(0.7)
            self.assertFalse(late.exists())

    def test_success_and_raw_child_output_not_recorded(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "spent"
            result = supervisor.supervise([sys.executable, "-I", "-c", "print('PRIVATE_SENTINEL')"], path, 2)
            self.assertEqual(result["child_exit"], 0)
            self.assertNotIn("PRIVATE_SENTINEL", "".join(p.read_text() for p in path.iterdir() if p.is_file()))


class ObservationBudgetTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 1, 0, tzinfo=timezone.utc)
        self.cue = {"schema": "ilinux-usb1-observation-cue-v1", "cue_utc": self.now.isoformat(),
                    "observation_limit_s": 120, "one_lab_selection": True,
                    "automatic_retry": False, "run_directory": "fresh-quiet-trial",
                    "payload_sha256": supervisor.QUIET.sha256}

    def budget(self, cue=None):
        return supervisor.observation_budget(self.cue if cue is None else cue,
                                             supervisor.QUIET, "fresh-quiet-trial", self.now)

    def test_utc_age_reduces_actual_child_deadline(self):
        for elapsed, expected in ((0, 90), (30, 85), (60, 55), (105, 10)):
            cue = dict(self.cue, cue_utc=(self.now - timedelta(seconds=elapsed)).isoformat(),
                       cue_monotonic=0.001)
            self.assertEqual(self.budget(cue)["sender_deadline_s"], expected)

    def test_expired_future_unzoned_or_legacy_cue_cannot_launch(self):
        refused = [dict(self.cue, cue_utc=(self.now - timedelta(seconds=age)).isoformat())
                   for age in (105.001, 120, 157.749)]
        refused += [dict(self.cue, cue_utc=(self.now + timedelta(seconds=1)).isoformat()),
                    dict(self.cue, cue_utc="2026-12-02T01:00:00"),
                    dict(self.cue, cue_utc="not a time"),
                    {"cue_monotonic": 0.001, "cue_utc": self.now.isoformat()}]
        for cue in refused:
            with self.subTest(cue=cue), self.assertRaises(ValueError):
                self.budget(cue)

    def test_cue_is_bound_to_one_payload_run_and_limit(self):
        for field, value in (("payload_sha256", supervisor.TRACE.sha256),
                             ("run_directory", "another-trial"), ("one_lab_selection", False),
                             ("automatic_retry", True), ("observation_limit_s", 121),
                             ("observation_limit_s", "120")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.budget(dict(self.cue, **{field: value}))

    def test_arm_without_cue_refuses_before_receipt_or_child(self):
        root = Path(supervisor.__file__).resolve().parents[2]
        with patch.object(supervisor, "check"), patch.object(supervisor, "supervise") as launch, \
                patch.object(supervisor.signal, "signal"), patch.object(sys, "argv", [
                    "supervisor", "--arm", "--quiet-stage2", "--host-tools-root", str(root),
                    "--run-dir", str(root / "build" / "fake-not-created")]):
            with self.assertRaises(ValueError):
                supervisor.main()
            launch.assert_not_called()

    def test_parent_persists_the_admitted_budget(self):
        with tempfile.TemporaryDirectory() as base:
            run_dir = Path(base) / "spent"
            budget = self.budget()
            result = supervisor.supervise([sys.executable, "-I", "-c", "pass"], run_dir,
                                           deadline=2, observation=budget)
            self.assertEqual(result["child_exit"], 0)
            self.assertEqual(json.loads((run_dir / "observation-budget.json").read_text()), budget)


if __name__ == "__main__":
    unittest.main()
