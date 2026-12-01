#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Apply the frozen one-paste transport fixtures to the actual v3 launcher."""
import hashlib
import importlib.util
from pathlib import Path
import re
import subprocess
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("transport", HERE / "test_recovery_transport_v2.py")
transport = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transport)


class TestTransportV3(unittest.TestCase):
    def test_v3_pinned_command_and_fixture_dispatch(self):
        command = (HERE / "ram1-v3-recovery-command.txt").read_text()
        script = (HERE / "enroll_recovery_v3.sh").read_bytes()
        digest = hashlib.sha256(script).hexdigest()
        self.assertIn(digest, command)
        self.assertEqual(len(command.splitlines()), 1)
        self.assertIn("d878ed0b90c6e8f7fc820fbd1ad7e4905fa37532/tools/ram1-enrollment/enroll_recovery_v3.sh'", command)
        self.assertGreaterEqual(int(re.search(r"--max-filesize (\d+)", command)[1]), len(script))
        subprocess.run(["/bin/bash", "-n", "-c", command], check=True)
        with patch.multiple(transport, COMMAND=command, REVIEWED_SHA=digest):
            transport.RecoveryTransportTests().test_transport_refusals_and_exact_invocation()


if __name__ == "__main__":
    unittest.main(verbosity=2)
