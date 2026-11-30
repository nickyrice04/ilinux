#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise selected-object stage reports with synthetic metadata and files only."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("status", HERE / "selected_object_status.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)
REFS = {"BOOT021": b"mock-boot021", "31AF": b"mock-31af"}
LAB = "10000000-0000-0000-0000-000000000001"
ORIGINAL = "10000000-0000-0000-0000-000000000002"
SYSTEM_UUID = "10000000-0000-0000-0000-000000000003"
OTHER_UUID = "10000000-0000-0000-0000-000000000004"
PREBOOT_UUID = "10000000-0000-0000-0000-000000000005"
COIH, NSIH = "12" * 48, "34" * 48


class StatusTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lab_mount, self.preboot = map(
            str, (Path(folder.name).resolve() / "lab", Path(folder.name).resolve() / "preboot"))
        Path(self.lab_mount).mkdir()
        self.path = (Path(self.preboot) / LAB / "boot" / NSIH /
                     "System/Library/Caches/com.apple.kernelcaches" / ("kernelcache.custom." + COIH))
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(REFS["BOOT021"])
        self.classifier, self.base = tool.load_frozen()
        self.base.LAB_MOUNT = self.lab_mount
        self.addCleanup(self.patch(tool, "load_frozen", return_value=(self.classifier, self.base)).stop)
        self.addCleanup(self.patch(tool.sys, "platform", "darwin").stop)
        self.addCleanup(self.patch(tool.os, "geteuid", return_value=0).stop)
        self.addCleanup(self.patch(self.base, "load_references", return_value=REFS).stop)
        self.policy = f"Custom boot object (coih): {COIH}\nNext stage (nsih): {NSIH}\n".encode()
        self.original = {"VolumeName": "Macintosh HD", "MountPoint": "/",
                         "APFSVolumeGroupID": ORIGINAL, "VolumeUUID": OTHER_UUID}
        self.disks = {
            self.lab_mount: {"VolumeName": "iLinux Boot Lab", "MountPoint": self.lab_mount,
                             "APFSVolumeGroupID": LAB, "VolumeUUID": SYSTEM_UUID,
                             "APFSContainerReference": "disk5", "DeviceIdentifier": "disk5s1"},
            "/": self.original,
            "disk5s2": {"VolumeName": "Preboot", "MountPoint": self.preboot,
                        "APFSContainerReference": "disk5", "DeviceIdentifier": "disk5s2",
                        "VolumeUUID": PREBOOT_UUID},
        }
        self.apfs = {"Containers": [{"ContainerReference": "disk5", "Volumes": [
            {"Name": "iLinux Boot Lab", "Roles": ["System"],
             "DeviceIdentifier": "disk5s1", "APFSVolumeUUID": SYSTEM_UUID},
            {"Name": "Preboot", "Roles": ["Preboot"],
             "DeviceIdentifier": "disk5s2", "APFSVolumeUUID": PREBOOT_UUID}]}]}
        self.capture = mock.Mock(side_effect=self.synthetic_capture)
        self.addCleanup(self.patch(self.base, "capture", self.capture).stop)

    def patch(self, obj, name, *args, **kwargs):
        change = mock.patch.object(obj, name, *args, **kwargs)
        change.start()
        return change

    def synthetic_capture(self, args, cap=1024 * 1024):
        if args == ["/usr/sbin/sysctl", "-n", "hw.model"]:
            return b"Mac17,6\n"
        if args[:3] == ["/usr/sbin/diskutil", "info", "-plist"]:
            return plistlib.dumps(self.disks[args[3]])
        if args == ["/usr/sbin/diskutil", "apfs", "list", "-plist"]:
            return plistlib.dumps(self.apfs)
        self.assertEqual(args, ["/usr/bin/bputil", "-d", "-v", LAB])
        self.assertEqual(cap, 65536)
        self.base.require(len(self.policy) <= cap)
        return self.policy

    def assert_stage(self, expected):
        result = tool.inspect_live()
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["failed_stage"], expected)
        self.assertFalse(result["settings_changed"])
        self.assertFalse(result["identifiers_returned"])
        for value in (LAB, ORIGINAL, COIH, NSIH, str(self.path), "secret-error"):
            self.assertNotIn(value, json.dumps(result))
        return result

    def test_help_is_inert(self):
        with mock.patch.object(tool, "inspect_live") as live, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tool.main([]), 0)
        live.assert_not_called()
        self.capture.assert_not_called()

    def test_platform_refusal(self):
        with mock.patch.object(tool.os, "geteuid", return_value=501):
            self.assert_stage("PLATFORM_OR_ROOT")
        self.capture.assert_not_called()

    def test_pinned_helper_refusal(self):
        with mock.patch.object(tool, "load_frozen", side_effect=ValueError("secret-error")):
            self.assert_stage("FROZEN_HELPER")
        self.capture.assert_not_called()

    def test_wrong_model_refusal(self):
        self.capture.side_effect = None
        self.capture.return_value = b"Mac16,1"
        self.assert_stage("TARGET_MODEL")
        self.assertEqual(self.capture.call_count, 1)

    def test_reference_failure_precedes_disk_calls(self):
        self.base.load_references.side_effect = ValueError("secret-error")
        self.assert_stage("KNOWN_REFERENCES")
        self.assertEqual(self.capture.call_count, 1)

    def test_wrong_original_refuses_before_policy(self):
        self.original["VolumeName"] = "Synthetic other volume"
        self.assert_stage("LAB_TARGET")
        self.assertFalse(any(call.args[0][0] == "/usr/bin/bputil" for call in self.capture.call_args_list))

    def test_preboot_binding_refuses_wrong_uuid(self):
        self.disks["disk5s2"]["VolumeUUID"] = OTHER_UUID
        self.assert_stage("PREBOOT")
        self.assertFalse(any(call.args[0][0] == "/usr/bin/bputil" for call in self.capture.call_args_list))

    def test_policy_output_cap_refusal_precedes_parse(self):
        self.policy = b"x" * 65537
        self.assert_stage("POLICY_CAPTURE")

    def test_policy_parse_refusal(self):
        self.policy += self.policy
        self.assert_stage("POLICY_PARSE")

    def test_absent_policy_is_distinct_from_missing_file(self):
        self.path.unlink()
        self.policy = f"Custom boot object (coih): absent\nNext stage (nsih): {NSIH}\n".encode()
        result = tool.inspect_live()
        self.assertEqual((result["status"], result["selected_object_state"]), ("OBSERVED", "ABSENT"))

    def test_missing_selected_path(self):
        self.path.unlink()
        result = self.assert_stage("SELECTED_PATH_MISSING")
        self.assertEqual(result["selected_object_state"], "MISSING_PATH")

    def test_symlink_is_unsafe_not_missing(self):
        self.path.unlink()
        self.path.symlink_to("does-not-exist")
        self.assert_stage("SELECTED_PATH_UNSAFE")

    def test_nonregular_selected_file_refused(self):
        self.path.unlink()
        self.path.mkdir()
        self.assert_stage("SELECTED_FILE_UNSAFE")

    def test_oversize_selected_file_refused_without_read(self):
        with self.path.open("wb") as file:
            file.truncate(self.base.MAX_FILE + 1)
        self.assert_stage("SELECTED_FILE_OVERSIZE")

    def test_known_payload_is_not_bootability(self):
        result = tool.inspect_live()
        self.assertEqual((result["status"], result["selected_object_state"], result["payload_relation"]),
                         ("OBSERVED", "PRESENT", "EXACT_BOOT021"))
        self.assertFalse(result["bootability_verified"])
        self.assertFalse(result["default_selection_verified"])
        self.assertFalse(result["restoration_verified"])

    def test_unknown_payload_bytes_are_not_echoed(self):
        self.path.write_bytes(b"SYNTHETIC_PRIVATE")
        result = tool.inspect_live()
        self.assertEqual((result["status"], result["selected_object_state"], result["payload_relation"]),
                         ("OBSERVED", "PRESENT", "NOT_KNOWN"))
        self.assertNotIn("SYNTHETIC_PRIVATE", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
