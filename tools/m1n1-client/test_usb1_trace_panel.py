import runpy
from pathlib import Path
import subprocess
import tempfile
import unittest

decode = runpy.run_path(str(Path(__file__).with_name("usb1_trace_panel.py")))["decode"]
HEADER = "T3 late valid=1 list=3ffff self=00001 control=00001 unknown=00"
SAMPLE = "T3 reset=20042 stack=00042 c=00042 init=00040 preflag=00040 ack=00041"


class PanelTests(unittest.TestCase):
    def test_firmware_report_and_transcription_agree_with_reordered_logical_ids(self):
        experiment = Path(__file__).resolve().parents[2] / "kernel/experiments/j716c-inline-candidate"
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "report"
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            str(experiment / "test_trace_report.c"), "-o", str(exe)], check=True)
            lines = subprocess.check_output([str(exe)], text=True).splitlines()
        self.assertEqual(len(lines), 4)
        slots = decode(lines[:2])["secondary_slots_by_phase"]
        self.assertEqual(slots["reset"], [1, 17])
        self.assertEqual(slots["ack"], [17])
        with self.assertRaisesRegex(ValueError, "CONTROL_OR_TOPOLOGY"):
            decode(lines[2:])

    def test_partial_progress_and_both_core_classes(self):
        result = decode([HEADER, SAMPLE])
        self.assertEqual(result["secondary_slots_by_phase"]["reset"], [1, 6, 17])
        self.assertEqual(result["secondary_slots_by_phase"]["ack"], [6])

    def test_boot_cpu_alone_does_not_count(self):
        row = "T3 reset=00000 stack=00000 c=00000 init=00000 preflag=00000 ack=00001"
        self.assertEqual(decode([HEADER, row])["observed_secondary_ack_count"], 0)

    def test_control_and_transcription_failures(self):
        for bad in (HEADER.replace("valid=1", "valid=0"), HEADER.replace("list=3ffff", "list=0000f"),
                    HEADER.replace("control=00001", "control=00002"), HEADER.replace("unknown=00", "unknown=01")):
            with self.subTest(header=bad), self.assertRaises(ValueError):
                decode([bad, SAMPLE])
        for bad in (SAMPLE[:-2], SAMPLE.replace("stack=00042", "stack=00842"),
                    SAMPLE.replace("reset=20042", "reset=f0042")):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                decode([HEADER, bad])


if __name__ == "__main__":
    unittest.main()
