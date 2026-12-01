#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test the one-paste chain with harmless offline files."""

import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


HERE = Path(__file__).resolve().parent
COMMAND = (HERE / "ram1-v2-recovery-command.txt").read_text()
REVIEWED_SHA = "c711c8ae802cd9f79b09ea328889f954cf770ce1256981458dd6e56f01819a67"
FIXTURE = b'[[ "$#" = 1 && "$1" = --enroll-approved ]] || exit 2\nprintf "%s\\n" FIXTURE_RAN\n'


class RecoveryTransportTests(unittest.TestCase):
    def test_reviewed_file_pin_and_single_line(self):
        self.assertEqual(len(COMMAND.splitlines()), 1)
        self.assertIn("133d8f2898093c764eacc363becd5007fa6f4660", COMMAND)
        self.assertIn(REVIEWED_SHA, COMMAND)
        self.assertEqual(
            hashlib.sha256((HERE / "enroll_recovery_v2.sh").read_bytes()).hexdigest(),
            REVIEWED_SHA,
        )
        subprocess.run(["/bin/bash", "-n", "-c", COMMAND], check=True, timeout=5)

    def test_transport_refusals_and_exact_invocation(self):
        cases = (
            ("approved", FIXTURE, FIXTURE, 0, True),
            ("changed download", FIXTURE + b"\n", FIXTURE, 0, False),
            ("failed download", FIXTURE, FIXTURE, 22, False),
            ("unavailable hash tool", FIXTURE, FIXTURE, 0, False),
            ("invalid syntax", FIXTURE + b"if (\n", FIXTURE + b"if (\n", 0, False),
        )
        for name, body, expected_body, status, allowed in cases:
            with self.subTest(name=name), TemporaryDirectory() as directory:
                sandbox = Path(directory)
                downloaded = sandbox / "downloaded.sh"
                fixture = sandbox / "fixture.sh"
                fixture.write_bytes(body)
                digest = hashlib.sha256(expected_body).hexdigest()
                command = COMMAND.replace(REVIEWED_SHA, digest)
                command = command.replace("/usr/bin/mktemp", "fake_mktemp")
                command = command.replace("/usr/bin/curl", "fake_download")
                command = command.replace("/sbin/sha256", "fake_hash")
                functions = '''
fake_mktemp() { printf '%s\\n' "$DOWNLOADED"; }
fake_download() { /bin/cp "$FIXTURE" "$DOWNLOADED" && return "$CURL_STATUS"; }
fake_hash() { [ "$NO_HASH" = 0 ] && /sbin/sha256 "$@"; }
'''
                outcome = subprocess.run(
                    ["/bin/bash", "-c", functions + command],
                    env={"FIXTURE": str(fixture), "DOWNLOADED": str(downloaded),
                         "CURL_STATUS": str(status), "NO_HASH": str(int(name == "unavailable hash tool"))},
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(outcome.returncode, 0 if allowed else 1)
                self.assertEqual(outcome.stdout, "FIXTURE_RAN\n" if allowed else "")
                if not allowed:
                    self.assertIn("download or verification failed", outcome.stderr)
                self.assertFalse(downloaded.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
