"""Original orchestration tests: no upstream code, USB or IORegistry calls."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

spec = importlib.util.spec_from_file_location("usb1_supervisor", Path(__file__).with_name("usb1_supervisor.py"))
supervisor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(supervisor)


class SupervisorTests(unittest.TestCase):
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
