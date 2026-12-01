#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline desktop guard tests. No host policy commands or device access."""
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock


SPEC = importlib.util.spec_from_file_location("verify_selected_fixture", Path(__file__).with_name("verify_selected.py"))
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


class TestVerifySelected(unittest.TestCase):
    def test_policy_format_refuses_duplicate_or_unrecognized_modes(self):
        self.assertEqual(verify.policy_value(b"Security Mode: Full Security\r\n", "mode"), "Full")
        self.assertEqual(verify.policy_value(b"Security Mode: Full\nSecurity Mode: invalid\n", "mode"), "UNKNOWN")
        self.assertEqual(verify.policy_value(b"Security Mode: Fullish\n", "mode"), "UNKNOWN")
        self.assertEqual(verify.policy_value(b"Kernel CTRR Status: Enabled\n", "ctrr"), "Enabled")
        self.assertEqual(verify.policy_value(b"", "ctrr"), "UNKNOWN")

    def test_detailed_bputil_mode_rows_match_recovery_policy_fixtures(self):
        self.assertEqual(verify.policy_value(b"Security Mode: Full (smb0): absent\n", "mode"), "Full")
        self.assertEqual(verify.policy_value(b"Security Mode: Reduced (smb0): 1\n", "mode"), "Reduced")
        self.assertEqual(verify.policy_value(b"Security Mode: Permissive (smb0, smb1): 1\n", "mode"),
                         "Permissive")
        self.assertEqual(verify.policy_value(b"Security Mode: Full (smb0): 1\n", "mode"), "UNKNOWN")

    def test_installed_formatter_and_conflicting_annotations(self):
        lab = (b"Security Mode:               Permissive (smb0 && smb1): 1\r\n"
               b"Kernel CTRR Status:          Enabled    (sip2): absent\n")
        self.assertEqual(verify.policy_value(lab, "mode"), "Permissive")
        self.assertEqual(verify.policy_value(lab, "ctrr"), "Enabled")
        disabled = lab.replace(b"Enabled    (sip2): absent", b"Disabled   (sip2): 1")
        self.assertEqual(verify.policy_value(disabled, "ctrr"), "Disabled")
        for malformed in (lab.replace(b"absent", b"1"), lab.replace(b"sip2", b"sip3"),
                          lab + b"Kernel CTRR Status   : Disabled\n"):
            self.assertEqual(verify.policy_value(malformed, "ctrr"), "UNKNOWN")
        for malformed in (lab.replace(b"&&", b"||"), lab.replace(b"): 1", b"): 0"),
                          lab + b"Security Mode   : Full\n"):
            self.assertEqual(verify.policy_value(malformed, "mode"), "UNKNOWN")

    def test_stock_requires_full_modes_and_absent_object(self):
        self.assertTrue(verify.phase_passed("stock", "Full", "Full", "UNKNOWN", False, False))
        self.assertFalse(verify.phase_passed("stock", "Full", "Full", "Enabled", True, True))
        self.assertFalse(verify.phase_passed("stock", "Reduced", "Full", "Enabled", False, False))

    def test_ram1_requires_exact_object_and_both_modes(self):
        self.assertTrue(verify.phase_passed("ram1", "Full", "Permissive", "Enabled", True, True))
        for index, substitute in enumerate(("Reduced", "Full", "Disabled", False, False)):
            args = ["Full", "Permissive", "Enabled", True, True]
            args[index] = substitute
            self.assertFalse(verify.phase_passed("ram1", *args))

    def test_reduced_preflight_requires_original_full_and_absent_object(self):
        self.assertTrue(verify.phase_passed("reduced", "Full", "Reduced", "Enabled", False, False))
        self.assertFalse(verify.phase_passed("reduced", "Full", "Reduced", "Enabled", True, True))
        self.assertFalse(verify.phase_passed("reduced", "Reduced", "Reduced", "Enabled", False, False))
        self.assertFalse(verify.phase_passed("reduced", "Full", "Full", "Enabled", False, False))

    def test_classifier_receipt_requires_exact_length_and_runs_without_root(self):
        def receipt(logical_bytes):
            return mock.Mock(returncode=0, stdout=json.dumps({
                "schema": "ilinux-ram1-candidate-classifier-v1", "status": "OBSERVED",
                "exact_ram1": True, "logical_bytes": logical_bytes,
            }).encode())

        binary = Path("/build/ram1-classify")
        with mock.patch.object(verify, "helper_checked", return_value=(binary, ("fixed",))), \
             mock.patch.dict(verify.os.environ, {"SUDO_UID": "501", "SUDO_GID": "20"}), \
             mock.patch.object(verify.subprocess, "run", side_effect=[receipt(verify.RAM1_BYTES), receipt(1)]) as run:
            self.assertTrue(verify.run_classifier(binary, io.BytesIO()))
            self.assertFalse(verify.run_classifier(binary, io.BytesIO()))
            self.assertEqual(run.call_args.kwargs["user"], 501)
            self.assertEqual(run.call_args.kwargs["group"], 20)
            self.assertEqual(run.call_args.kwargs["extra_groups"], [])

    def test_changed_policy_never_passes_after_exact_readback(self):
        state = ("Full", "Permissive", "Enabled", True, Path("/synthetic/object"))
        base = mock.Mock(Refused=ValueError)
        with mock.patch.object(verify, "source_reader", return_value=base), \
             mock.patch.object(verify.sys, "platform", "darwin"), \
             mock.patch.object(verify.os, "geteuid", return_value=0), \
             mock.patch.object(verify, "selected_snapshot", side_effect=[(state, "one"), (state, "two")]), \
             mock.patch.object(verify, "classify", return_value=True):
            result = verify.inspect("ram1", None)
        self.assertEqual(result["failed_stage"], "STABLE_POLICY")
        self.assertFalse(result["phase_verified"])
        self.assertFalse(result["identifiers_returned"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
