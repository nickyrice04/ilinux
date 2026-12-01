#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline checks for the RAM1 Recovery policy-format repair."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "enroll_recovery_v2.sh"
SOURCE = SCRIPT.read_text()


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior = load("test_enroll_recovery")
desktop = load("verify_selected")


class TestRecoveryV2(prior.TestRecovery):
    def setUp(self):
        functions = "\nLAB=" + SOURCE.split("\nmain() {", 1)[0].split("\nLAB=", 1)[1]
        for key, value in (("SCRIPT", SCRIPT), ("FUNCTIONS", functions)):
            patcher = mock.patch.object(prior, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_review_script_refuses_default_execution(self):
        outcome = subprocess.run(["/bin/bash", str(SCRIPT)], capture_output=True, text=True, timeout=8)
        self.assertEqual(outcome.returncode, 1)
        self.assertIn("missing approved enrollment invocation", outcome.stderr)
        self.assertEqual(outcome.stdout, "")

    def test_desktop_recovery_agree_on_full_mode_rows(self):
        agreed_full = (
            "Security Mode: Full",
            "Security Mode: Full Security",
            "Security Mode: Full (smb0): absent",
            "Security Mode: Full (smb0): 0",
            "Security Mode: Full (smb0): false",
            "Security Mode:\tFull  (smb0): false  \r\n",
        )
        refused_full = (
            "Security Mode: Full (smb0): true",
            "Security Mode: Full (smb0): 1",
            "Security Mode: Full (smb0): unknown",
            "Security Mode: Full\nSecurity Mode: Full",
            "Security Mode: Permissive (smb0, smb1): 1",
            "Security Mode: Reduced (smb0): 1",
        )
        for expected, rows in ((True, agreed_full), (False, refused_full)):
            for row in rows:
                with self.subTest(row=row):
                    self.assertEqual(desktop.policy_value(row.encode(), "mode") == "Full", expected)
                    self.assertEqual(self.check('policy_matches "$POLICY" Full', POLICY=row) == 0, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
