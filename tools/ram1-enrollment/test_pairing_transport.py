#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the observation command against the original offline transport cases."""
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


class PairingTransportTests(unittest.TestCase):
    def test_pinned_observation_only(self):
        command = (HERE / "ram1-pairing-command.txt").read_text()
        body = (HERE / "observe_recovery_pairing.sh").read_bytes()
        pin = hashlib.sha256(body).hexdigest()
        self.assertEqual(len(command.splitlines()), 1)
        self.assertIn(pin, command)
        self.assertIn("/observe_recovery_pairing.sh'", command)
        self.assertTrue(command.strip().endswith('/bin/bash "$t" --observe)'))
        self.assertGreaterEqual(int(re.search(r"--max-filesize (\d+)", command)[1]), len(body))
        subprocess.run(["/bin/bash", "-n", "-c", command], check=True)
        with patch.multiple(transport, COMMAND=command, REVIEWED_SHA=pin,
                            FIXTURE=transport.FIXTURE.replace(b"--enroll-approved", b"--observe")):
            transport.RecoveryTransportTests().test_transport_refusals_and_exact_invocation()


if __name__ == "__main__":
    unittest.main(verbosity=2)
