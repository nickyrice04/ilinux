#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regression checks for the bounds between retained bytes and VM controls."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest


spec = importlib.util.spec_from_file_location('j716c_ram_diagnostic_verify',
                                              Path(__file__).with_name('verify.py'))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class OfflineVerifierTests(unittest.TestCase):
    def config(self):
        required = {name: 'y' for name in verify.PID1_CONFIG}
        required.update(dict(NVME_APPLE='y', APPLE_SART='y', APPLE_WATCHDOG='y',
                             WATCHDOG_HANDLE_BOOT_ENABLED='y', WATCHDOG_OPEN_TIMEOUT='0', USB_CONFIGFS='m'))
        return b'\n'.join(f'CONFIG_{key}={value}'.encode() for key, value in sorted(required.items()))

    def test_built_in_elf_support_is_required_for_static_pid1(self):
        with self.assertRaisesRegex(ValueError, 'CONFIG_PID1_BUILTINS'):
            verify.inspect_config(self.config().replace(b'CONFIG_BINFMT_ELF=y', b'CONFIG_BINFMT_ELF=m'))

    def test_config_requires_observed_entries_and_rejects_duplicates(self):
        value = self.config()
        with self.assertRaisesRegex(ValueError, 'CONFIG_OBSERVATION_INCOMPLETE'):
            verify.inspect_config(value.replace(b'CONFIG_USB_CONFIGFS=m', b''))
        with self.assertRaisesRegex(ValueError, 'CONFIG_DUPLICATE'):
            verify.inspect_config(value + b'\n# CONFIG_USB_CONFIGFS is not set')
        self.assertEqual(verify.inspect_config(value)['USB_CONFIGFS'], 'm')

    def test_no_link_components_or_same_size_corruptions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'real').mkdir()
            exact = root / 'real/file.bin'
            exact.write_bytes(b'known')
            (root / 'parent-alias').symlink_to(root / 'real')
            (root / 'real/file-alias').symlink_to(exact)
            pinned = (5, verify.inline.digest(b'known'), 'fixture')
            self.assertEqual(verify.read_pinned(root, 'real/file.bin', *pinned), b'known')
            for path in ('parent-alias/file.bin', 'real/file-alias'):
                with self.assertRaises(OSError):
                    verify.read_pinned(root, path, *pinned)
            exact.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'HASH_MISMATCH'):
                verify.read_pinned(root, 'real/file.bin', *pinned)

    def test_aura_requires_expected_role_header_and_no_extra_bytes(self):
        raw = bytearray(verify.inline.PAGE)
        raw[0x808:0x810] = b'AURALOAD'
        struct.pack_into('<Q', raw, 0x818, len(raw))
        raw[:len(verify.STAGE1_TAG)] = verify.STAGE1_TAG
        self.assertEqual(verify.inspect_runtime(raw, len(raw), verify.STAGE1_TAG), len(raw))
        with self.assertRaisesRegex(ValueError, 'AURA_BUILD_TAG'):
            verify.inspect_runtime(raw, len(raw), verify.STAGE2_TAG)
        with self.assertRaisesRegex(ValueError, 'AURA_RUNTIME_SIZE'):
            verify.inspect_runtime(raw + b'x', len(raw), verify.STAGE1_TAG)
        raw[0x808] = 0
        with self.assertRaisesRegex(ValueError, 'AURA_LOAD_HEADER'):
            verify.inspect_runtime(raw, len(raw), verify.STAGE1_TAG)

    def test_reference_tree_emits_counts_not_per_unit_property_bytes(self):
        fdt = verify.inline.fdt
        root = fdt.Node('', {'compatible': b'apple,j716c\0apple,t6050\0'})
        nvme = fdt.Node('ssd', {'compatible': b'apple,t6050-nvme-ans2\0'})
        watchdog = fdt.Node('wdt', {'compatible': b'apple,t6050-wdt\0'})
        root.children = [nvme, watchdog, fdt.Node('port1', {'apple,thunderbolt-drom': b'private-a'}),
                         fdt.Node('port2', {'apple,thunderbolt-drom': b'private-b'})]
        self.assertEqual(verify.inspect_reference_dt(fdt.encode(root, [], 0)),
                         dict(drom_properties=2, enabled_nvme_nodes=1, enabled_watchdog_nodes=1))
        nvme.props['status'] = b'disabled\0'
        with self.assertRaisesRegex(ValueError, 'REFERENCE_DT_OBSERVATION_CHANGED'):
            verify.inspect_reference_dt(fdt.encode(root, [], 0))


if __name__ == '__main__':
    unittest.main()
