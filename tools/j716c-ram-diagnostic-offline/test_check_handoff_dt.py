#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the J716c handoff checker using only synthetic DTBs."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    'j716c_handoff_check_test', Path(__file__).with_name('check_handoff_dt.py'))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
fdt = check.fdt


class HandoffTests(unittest.TestCase):
    def setUp(self):
        handle = bytes((0, 0, 0, 1))
        self.ans = fdt.Node('nvme@45dcc0000', {
            'compatible': b'apple,t6050-nvme-ans2\0apple,nvme-ans2\0',
            'apple,sart': handle,
            'status': check.prepare.DISABLED,
        })
        self.sart = fdt.Node('iommu@41dc50000', {
            'compatible': b'apple,t6050-sart\0',
            'phandle': handle,
        })
        self.isp = fdt.Node('isp', {
            'compatible': b'apple,t6050-isp\0',
            'status': check.prepare.DISABLED,
        })
        self.parts = fdt.Node('soc@200000000', children=[self.ans, self.sart, self.isp])
        self.root = fdt.Node('', {'compatible': b'apple,j716c\0apple,t6050\0'}, [self.parts])

    def image(self):
        return fdt.encode(self.root, [], 0)

    def test_valid_handoff_reports_only_structural_facts(self):
        receipt = check.inspect(self.image())
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['ans_status'], 'DISABLED')
        self.assertTrue(receipt['ans_sart_binding_valid'])
        self.assertTrue(receipt['peripheral_profile_preserved'])
        self.assertEqual(receipt['peripheral_status_counts']['isp'],
                         {'disabled': 1, 'not_explicitly_disabled': 0})
        self.assertFalse(receipt['capture_provenance_verified'])
        self.assertFalse(receipt['hardware_storage_isolation_verified'])

    def test_refuses_malformed_tree_and_wrong_board(self):
        with self.assertRaisesRegex(check.Refused, '^MALFORMED_DTB$'):
            check.inspect(self.image()[:-1])
        self.root.props['compatible'] = b'apple,j714s\0apple,t6050\0'
        with self.assertRaisesRegex(check.Refused, '^BOARD_IDENTITY$'):
            check.inspect(self.image())

    def test_refuses_enabled_absent_or_noncanonical_ans_status(self):
        for status in (None, b'okay\0', b'ok\0', b'disabled', b'disabled\0okay\0'):
            with self.subTest(status=status):
                if status is None:
                    self.ans.props.pop('status', None)
                else:
                    self.ans.props['status'] = status
                with self.assertRaisesRegex(check.Refused, '^ANS_STATUS_NOT_DISABLED$'):
                    check.inspect(self.image(), observe_profile=True)

    def test_refuses_wrong_ans_path_or_additional_driver_match(self):
        self.ans.name = 'nvme@12'
        with self.assertRaisesRegex(check.Refused, '^ANS_NODE_IDENTITY$'):
            check.inspect(self.image())
        self.ans.name = 'nvme@45dcc0000'
        self.parts.children.append(fdt.Node('nvme@12', {
            'compatible': b'apple,nvme-ans2\0', 'status': check.prepare.DISABLED}))
        with self.assertRaisesRegex(check.Refused, '^ANS_NODE_IDENTITY$'):
            check.inspect(self.image())

    def test_refuses_sart_mismatch_duplicate_handle_and_conflicting_alias(self):
        self.sart.props['phandle'] = b'\0\0\0\x02'
        with self.assertRaisesRegex(check.Refused, '^ANS_SART_BINDING$'):
            check.inspect(self.image())
        self.sart.props['phandle'] = self.ans.props['apple,sart']
        self.parts.children.append(fdt.Node('alias@0', {'linux,phandle': self.sart.props['phandle']}))
        with self.assertRaisesRegex(check.Refused, '^ANS_SART_BINDING$'):
            check.inspect(self.image())
        self.parts.children.pop()
        self.sart.props['linux,phandle'] = b'\0\0\0\x02'
        with self.assertRaisesRegex(check.Refused, '^ANS_SART_BINDING$'):
            check.inspect(self.image())

    def test_reports_profile_drift_without_disclosing_drom(self):
        self.isp.props['status'] = b'okay\0'
        self.isp.props['apple,thunderbolt-drom'] = b'synthetic-opaque-data'
        strict = check.inspect(self.image())
        observed = check.inspect(self.image(), observe_profile=True)
        self.assertEqual(strict['status'], 'REFUSED')
        self.assertEqual(strict['failure'], 'PERIPHERAL_PROFILE_CHANGED')
        self.assertEqual(observed['status'], 'OBSERVED')
        self.assertFalse(observed['peripheral_profile_preserved'])
        self.assertEqual(observed['drom_property_count'], 1)
        self.assertEqual(observed['peripheral_status_counts']['isp'],
                         {'disabled': 0, 'not_explicitly_disabled': 1})
        self.assertNotIn('synthetic-opaque-data', json.dumps(observed))

    def test_refuses_following_symlink_and_nonregular_input(self):
        with tempfile.TemporaryDirectory(dir=check.prepare.verify.ROOT) as temp:
            root = Path(temp)
            image = root / 'image.dtb'
            image.write_bytes(self.image())
            self.assertEqual(check.read_candidate(image), self.image())
            symbolic = root / 'symbolic.dtb'
            symbolic.symlink_to(image)
            with self.assertRaises(OSError):
                check.read_candidate(symbolic)
            pipe = root / 'fifo'
            os.mkfifo(pipe)
            with self.assertRaisesRegex(check.Refused, '^INPUT_TYPE_OR_SIZE$'):
                check.read_candidate(pipe)


if __name__ == '__main__':
    unittest.main()
