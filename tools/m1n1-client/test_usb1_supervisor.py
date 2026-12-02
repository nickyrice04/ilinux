"""Original orchestration tests: no upstream code, USB or IORegistry calls."""
import importlib.util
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
                    patch.object(supervisor.signal, "signal"), patch.object(sys, "argv", [
                        "supervisor", "--arm", "--host-tools-root", str(root),
                        "--run-dir", str(run_dir), *flags]):
                launch.return_value = {"status": "CHILD_EXITED", "child_exit": 0}
                self.assertEqual(supervisor.main(), 0)
                check.assert_called_once_with(root, root, profile)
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


if __name__ == "__main__":
    unittest.main()
