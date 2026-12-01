#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""RAM1 v3 offline policy and writer-boundary regression tests."""
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
V2 = (HERE / "enroll_recovery_v2.sh").read_text()
V3 = (HERE / "enroll_recovery_v3.sh").read_text()
FUNCTIONS = V3.split("policy_mode() {", 1)[1].split("digest_image() {", 1)[0]
FUNCTIONS = "stop() { echo \"$1\" >&2; exit 1; }\npolicy_mode() {" + FUNCTIONS
ROWS = (
    ("Security Mode", "Reduced (smb0): 1"),
    ("OS Type", "one true recoveryOS"),
    ("OS Pairing Status", "Paired"),
    ("Pairing Integrity", "Valid"),
    ("CustomKC or fuOS Image4 Hash            (coih)", "absent"),
)


def policy(rows=ROWS, gap=" ", ending="\n"):
    # Mode is parsed by the existing mode parser. Other rows model the
    # padded label format independently seen in the 26B131 Lab executable.
    return ending.join(k + (gap if i else "") + ": " + v for i, (k, v) in enumerate(rows)) + ending


def run_guard(raw):
    script = FUNCTIONS + '\n[ "$(policy_mode "$RAW")" = Reduced ] && lab_recovery_guard "$RAW"'
    return subprocess.run(["/bin/bash", "-eu", "-c", script], env={"LC_ALL": "C", "RAW": raw},
                          capture_output=True, text=True, timeout=5)


class TestRecoveryV3(unittest.TestCase):
    def test_format_and_legacy_labels(self):
        for env_key in ("OS Type", "Current OS environment"):
            for pair_key in ("Pairing", "Recovery pairing", "OS Pairing Status"):
                for gap in ("", " " * 25, "\t"):
                    for ending in ("\n", "\r\n"):
                        raw = policy(gap=gap, ending=ending).replace("OS Type", env_key)
                        with self.subTest(env=env_key, pair=pair_key, gap=gap, ending=ending):
                            self.assertEqual(run_guard(raw.replace("OS Pairing Status", pair_key)).returncode, 0)
        self.assertEqual(run_guard(policy(ROWS[:3] + ROWS[4:])).returncode, 0)

    def test_refusals_and_private_output(self):
        for idx, bad_values in enumerate((
            ("Full", "Permissive", "Reduced (smb0): false"),
            ("macOS", "ordinary recoveryOS", "one true recoveryOS (overriden)", "1TR"),
            ("", "Not Paired", "Unpaired", "Paired trailing"),
            ("Invalid", "unknown"),
            ("a" * 96, "absent:extra", ""),
        )):
            for val in bad_values:
                rows = list(ROWS)
                rows[idx] = (rows[idx][0], val)
                with self.subTest(index=idx, value=val):
                    self.assertNotEqual(run_guard(policy(rows)).returncode, 0)
        for idx in range(len(ROWS)):
            with self.subTest(duplicate=idx):
                self.assertNotEqual(run_guard(policy(ROWS + (ROWS[idx],))).returncode, 0)
            if idx != 3:
                self.assertNotEqual(run_guard(policy(ROWS[:idx] + ROWS[idx+1:])).returncode, 0)
        for extra in ("Current OS environment: macOS", "Current OS environment: one true recoveryOS",
                      "Target: Not Paired", "Unrelated: Paired", "Pairing: Unpaired",
                      "(coih): private-test-sentinel"):
            outcome = run_guard(policy() + extra)
            self.assertNotEqual(outcome.returncode, 0)
            self.assertNotIn("private-test-sentinel", outcome.stdout + outcome.stderr)
        self.assertNotEqual(run_guard(policy().replace("OS Pairing Status", "Other")).returncode, 0)

    def test_target_candidate_and_writer_unchanged(self):
        old_prefix, old_tail = V2.split("policy_matches() {")
        new_prefix, new_tail = V3.split("# Use named rows")
        self.assertEqual(old_prefix.split("policy_mode() {")[0], new_prefix.split("policy_mode() {")[0])
        before = old_tail.split("digest_image() {", 1)[1]
        after = new_tail.split("digest_image() {", 1)[1]
        old_call = 'policy_matches "$lab_policy" Reduced' + " || stop 'Lab pairing or prior custom reference'"
        self.assertEqual(after, before.replace(old_call, 'lab_recovery_guard "$lab_policy"'))
        subprocess.run(["/bin/bash", "-n", "-c", V3], check=True, timeout=5)

    def test_writer_boundary_with_fixture_only(self):
        # Run the real mode/guard logic and final main control flow. Replace
        # hardware discovery, artifact reads and Apple writer with local fakes.
        main = V3.split('    lab_policy=$(/usr/bin/bputil', 1)[1]
        main = '    lab_policy=$(/usr/bin/bputil' + main.split('\nif [ "$#" -ne 1 ]', 1)[0]
        main = main.replace("/usr/bin/bputil", "fake_policy").replace("/usr/bin/stat", "fake_stat")
        main = main.replace("/usr/bin/kmutil", "fake_writer").replace("</dev/tty", "</dev/null")
        fake = '''
fake_policy() { if [ "$3" = LAB ]; then printf '%s' "$RAW"; else printf '%s' "$ORIG"; fi; }
fake_stat() {
    case "$2" in
        '%u:%Lp') if [ "$3" = "$KIT" ]; then echo '0:700'; else echo '0:600'; fi ;;
        '%z') echo 153190400 ;;
        *) echo unchanged ;;
    esac
}
digest_image() { printf '%s' "$DIGEST"; }
mount_info() { printf '%s' "$1"; }
plist() { if [ "$1" = "$LAB" ]; then printf '%s' "$FINAL_GROUP"; else echo LAB; fi; }
fake_writer() { printf '%s\\n' "$@" >> "$EVENT"; return "$WRITER_EXIT"; }
lab_group=LAB; orig_group=ORIGINAL; data_group=LAB; EXPECTED_SHA=fixture; DATA=DATA
main() {
'''
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "ram1.macho"
            image.touch()
            event = Path(tmp) / "events"
            env = {"LC_ALL": "C", "RAW": policy(), "ORIG": "Security Mode: Full",
                   "KIT": tmp, "IMAGE": str(image), "LAB": "/Volumes/iLinux Boot Lab",
                   "EVENT": str(event), "FINAL_GROUP": "LAB", "WRITER_EXIT": "0", "DIGEST": "fixture"}
            argv = ["configure-boot", "--custom-boot-object", str(image), "--volume", env["LAB"], "--compress"]
            for changes, called, ok in [({}, True, True), ({"WRITER_EXIT": "9"}, True, False),
                ({"ORIG": "Security Mode: Full\nSecurity Mode   : Reduced"}, False, False),
                ({"ORIG": "Security Mode: Reduced"}, False, False), ({"FINAL_GROUP": "OTHER"}, False, False),
                ({"DIGEST": "other"}, False, False), ({"RAW": policy().replace(": Paired", ": Unpaired")}, False, False),
                ({"RAW": policy().replace(": one true recoveryOS", ": macOS")}, False, False),
                ({"RAW": policy().replace(": absent", ": present")}, False, False)]:
                with self.subTest(changes=changes):
                    if event.exists():
                        event.unlink()
                    proc = subprocess.run(["/bin/bash", "-eu", "-c", FUNCTIONS + fake + main + "\nmain"],
                                          env={**env, **changes}, capture_output=True, text=True, timeout=5)
                    self.assertEqual(proc.returncode == 0, ok, proc.stderr)
                    self.assertEqual(event.read_text().splitlines() if event.exists() else [], argv if called else [])
        for args in ([], ["--observe"], ["--enroll-approved", "extra"]):
            proc = subprocess.run(["/bin/bash", str(HERE / "enroll_recovery_v3.sh"), *args], capture_output=True)
            self.assertIn(b"missing approved enrollment invocation", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
