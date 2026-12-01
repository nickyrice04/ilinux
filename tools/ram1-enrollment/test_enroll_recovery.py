#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the functions in the one-paste Recovery script."""
import os
from pathlib import Path
import plistlib
import subprocess
import unittest

SCRIPT = Path(__file__).with_name("enroll_recovery.sh")
SOURCE = SCRIPT.read_text()
FUNCTIONS = SOURCE.split("\nmain() {", 1)[0].split("\nLAB=", 1)[1]
FUNCTIONS = "\nLAB=" + FUNCTIONS
REDUCED = """Security Mode: Reduced (smb0): 1
Current OS environment: one true recoveryOS
Pairing: Paired
(coih): absent
"""


class TestRecovery(unittest.TestCase):
    def check(self, invocation, **data):
        result = subprocess.run(
            ["/bin/bash", "-ec", FUNCTIONS + "\n" + invocation],
            capture_output=True, text=True, check=False,
            env={**os.environ, **data}, timeout=10,
        )
        return result.returncode

    def test_recovery_shell_parses(self):
        subprocess.run(["/bin/bash", "-n", str(SCRIPT)], timeout=10, check=True)

    def test_detailed_full_and_reduced_policy_modes(self):
        self.assertEqual(self.check('policy_matches "$POLICY" Reduced', POLICY=REDUCED), 0)
        self.assertEqual(self.check('policy_matches "$POLICY" Full', POLICY="Security Mode: Full (smb0): absent"), 0)

    def test_alternate_recovery_label(self):
        older = REDUCED.replace("Current OS environment", "OS Type")
        self.assertEqual(self.check('policy_matches "$POLICY" Reduced', POLICY=older), 0)

    def test_wrong_environment_pairing_or_existing_object_refused(self):
        states = (
            REDUCED.replace("one true recoveryOS", "macOS"),
            REDUCED.replace("Pairing: Paired", "Pairing: Unpaired"),
            REDUCED + "Target: Not Paired\n",
            REDUCED.replace("(coih): absent", "(coih): 12121212"),
            REDUCED + "Security Mode: Reduced\n",
        )
        for policy in states:
            with self.subTest(policy=policy):
                self.assertNotEqual(self.check('policy_matches "$POLICY" Reduced', POLICY=policy), 0)

    def test_plist_bool_and_exact_volume_role(self):
        uuid = "00000000-0000-0000-0000-000000000001"
        info = {"MountPoint": "/Volumes/Test", "VolumeName": "Test", "Internal": True,
                "DeviceIdentifier": "disk3s4", "VolumeUUID": uuid}
        volume = {"DeviceIdentifier": "disk3s4", "APFSVolumeUUID": uuid, "Roles": ["System"]}
        fixture = plistlib.dumps({"Containers": [{"Volumes": [volume]}]}).decode()
        command = ('inventory="$INVENTORY"; container_index=0; volume_count=1; '
                   'mount_matches "$INFO" "/Volumes/Test" Test && role_matches "$INFO" "$ROLE"')
        for role, expected in (("System", 0), ("Data", 1)):
            self.assertEqual(self.check(command, INFO=plistlib.dumps(info).decode(),
                                        INVENTORY=fixture, ROLE=role), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
