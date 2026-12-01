#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only pairing diagnostic tests. All policy inputs are synthetic."""
from pathlib import Path
import subprocess
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "observe_recovery_pairing.sh"
SOURCE = SCRIPT.read_text()
FUNCTIONS = SOURCE.split("\nLAB=", 1)[1].split("\nmain() {", 1)[0]
FUNCTIONS = "LAB=" + FUNCTIONS
BASE = """Security Mode: Reduced (smb0): 1
OS Type                                       : one true recoveryOS
OS Pairing Status                             : Paired
Pairing Integrity                             : Valid
CustomKC or fuOS Image4 Hash            (coih): absent
"""


def fields(policy):
    runner = FUNCTIONS + '\nraw=$(cat); policy_summary LAB "$raw"'
    out = subprocess.run(["/bin/bash", "-eu", "-c", runner], input=policy, text=True,
                         capture_output=True, timeout=5, check=True)
    if out.stderr:
        raise AssertionError(out.stderr)
    return dict(token.split("=", 1) for token in out.stdout.split()[1:])


class ObserveTests(unittest.TestCase):
    def test_exact_legacy_predicate_and_binary_format(self):
        previous = (HERE / "enroll_recovery_v2.sh").read_text()
        for s in ("policy_mode", "policy_matches", "role_matches", "digest_image"):
            self.assertEqual(previous.split(s + "() {", 1)[1].split("\n}", 1)[0],
                             SOURCE.split(s + "() {", 1)[1].split("\n}", 1)[0])
        for sep in ("\n", "\r\n"):
            result = fields(BASE.replace("\n", sep))
            self.assertEqual(result, dict(mode="Reduced", os="ONE_TRUE_RECOVERY", current="UNSEEN",
                pairing="PAIRED", integrity="VALID", coih="ABSENT", legacy_env_rows="0", v2_guard="REFUSED",
                v2_environment_ok="NO", v2_pair_ok="YES", v2_reference_ok="YES"))
        plain = BASE.replace("OS Type                                       :", "OS Type:")
        self.assertEqual(fields(plain)["v2_guard"], "PASS")

    def test_negative_and_ambiguous_observations(self):
        cases = [
            ("one true recoveryOS", "macOS", "os", "MACOS"),
            ("one true recoveryOS", "one true recoveryOS (overriden)", "os", "OVERRIDE"),
            ("one true recoveryOS", "undocumented", "os", "OTHER"),
            ("OS Type", "Different field", "os", "UNSEEN"),
            (": Paired", ": Not Paired", "pairing", "UNPAIRED"),
            ("OS Pairing Status", "Unrelated field", "pairing", "UNSEEN"),
            (": Valid", ": Invalid", "integrity", "INVALID"),
            (": absent", ": " + "a" * 96, "coih", "PRESENT"),
            (": absent", ": private-sentinel", "coih", "OTHER"),
        ]
        for old, new, key, value in cases:
            with self.subTest(key=key, value=value):
                self.assertEqual(fields(BASE.replace(old, new))[key], value)
        self.assertEqual(fields(BASE + "Pairing: Not Paired\n")["pairing"], "MULTIPLE")
        self.assertEqual(fields(BASE + "Unrelated: Not Paired\n")["v2_pair_ok"], "NO")
        self.assertEqual(fields(BASE.replace(": absent", ": OTHER"))["v2_reference_ok"], "NO")
        self.assertEqual(fields(BASE + "(coih): absent\n")["coih"], "MULTIPLE")
        self.assertEqual(fields(BASE + "Current OS environment: macOS\n")["current"], "MACOS")
        self.assertNotIn("private-sentinel", str(fields(BASE.replace("absent", "private-sentinel"))))

    def test_observer_has_no_enrollment_entry_point(self):
        for arg in ([], ["--enroll-approved"], ["--observe", "extra"]):
            p = subprocess.run(["/bin/bash", str(SCRIPT), *arg], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("expected --observe", p.stderr)
        self.assertNotIn("kmutil", SOURCE)
        self.assertEqual(SOURCE.count("/usr/bin/bputil"), 2)
        self.assertEqual(SOURCE.count("/usr/bin/bputil -d -v"), 2)
        self.assertIn("staged_image=EXACT writer_run=NO", SOURCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
