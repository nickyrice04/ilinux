#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the static J716c diagnostic DT projection and rejection paths."""
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location('j716c_prepare_dt', Path(__file__).with_name('prepare_dt.py'))
prepare_dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare_dt)
fdt = prepare_dt.fdt


class DiagnosticTreeTests(unittest.TestCase):
    def setUp(self):
        self.root = fdt.Node('', {'compatible': b'apple,j716c\0apple,t6050\0'})
        self.cpus = fdt.Node('cpus')
        for index, mpidr in enumerate(prepare_dt.verify.inline.dtcheck.EXPECTED):
            self.cpus.children.append(fdt.Node(f'cpu@{mpidr:x}', {
                'reg': struct.pack('>Q', mpidr),
                'cpu-release-addr': bytes(8),
                'enable-method': b'spin-table\0',
                'capacity-dmips-mhz': struct.pack('>I', 794 if index < 12 else 1024),
            }))
        self.soc = fdt.Node('soc@200000000')
        self.root.children = [self.cpus, self.soc, fdt.Node('chosen')]
        self.ans = fdt.Node('nvme@45dcc0000', {'compatible': b'apple,t6050-nvme-ans2\0',
                                              'apple,sart': b'\0\0\0\x01'})
        self.sart = fdt.Node('iommu@41dc50000', {'compatible': b'apple,t6050-sart\0',
                                                'phandle': b'\0\0\0\x01'})
        self.watchdog = fdt.Node('watchdog@28836c000', {'compatible': b'apple,t6050-wdt\0'})
        self.usb4 = fdt.Node('nhi1', {'compatible': b'apple,t6050-usb4-nhi\0',
                                      'apple,thunderbolt-drom': b'private-reference-fixture'})
        self.placeholder = fdt.Node('nhi2', {'compatible': b'apple,t6050-usb4-nhi\0',
                                              'apple,thunderbolt-drom': bytes(1)})
        self.soc.children = [self.ans, self.sart, self.watchdog, self.usb4, self.placeholder]

    def source(self):
        return fdt.encode(self.root, [(0x400000, 0x4000)], 7)

    def test_complete_projection_is_narrow_and_retains_topology_and_sart(self):
        source = self.source()
        data, receipt = prepare_dt.transform(source)
        expected = dict(fdt.walk(self.root))
        tree, reserved, boot = fdt.parse(data)
        actual = dict(fdt.walk(tree))
        self.assertEqual(list(actual), list(expected))
        for path, node in expected.items():
            props = dict(node.props)
            if node is self.ans or node in (self.usb4, self.placeholder):
                props['status'] = prepare_dt.DISABLED
            props.pop('apple,thunderbolt-drom', None)
            self.assertEqual(actual[path].props, props, path)
        self.assertEqual((reserved, boot), ([(0x400000, 0x4000)], 7))
        self.assertEqual((receipt['output']['cpu_nodes'], receipt['output']['cluster_core_types']),
                         (18, ['M', 'M', 'P']))
        self.assertEqual(receipt['output']['sha256'], prepare_dt.verify.inline.digest(data))
        self.assertNotIn(b'private-reference-fixture', data)
        self.assertNotIn('private-reference-fixture', json.dumps(receipt))
        self.assertFalse(receipt['native_storage_isolation_verified'])
        self.assertFalse(receipt['restart_ready'])
        self.assertEqual(self.source(), source)

    def test_refuses_changed_ans_and_sart_identity(self):
        self.ans.name = 'nvme@1'
        with self.assertRaisesRegex(ValueError, 'ANS_NODE_IDENTITY'):
            prepare_dt.transform(self.source())
        self.ans.name = 'nvme@45dcc0000'
        self.sart.props['phandle'] = b'\0\0\0\x04'
        with self.assertRaisesRegex(ValueError, 'ANS_SART_BINDING'):
            prepare_dt.transform(self.source())

    def test_refuses_extra_disabled_controller(self):
        self.soc.children.append(fdt.Node('nvme@1', {'compatible': b'apple,t6050-nvme-ans2\0',
                                                   'status': prepare_dt.DISABLED}))
        with self.assertRaisesRegex(ValueError, 'ANS_NODE_IDENTITY'):
            prepare_dt.transform(self.source())

    def test_refuses_changed_reference_topology_and_drom_shape(self):
        self.cpus.children.pop()
        with self.assertRaisesRegex(ValueError, 'eighteen static CPU nodes'):
            prepare_dt.transform(self.source())
        self.setUp()
        del self.placeholder.props['apple,thunderbolt-drom']
        with self.assertRaisesRegex(ValueError, 'REFERENCE_DT_OBSERVATION_CHANGED'):
            prepare_dt.transform(self.source())

    def test_refuses_different_watchdog_node(self):
        self.watchdog.name = 'watchdog@1'
        with self.assertRaisesRegex(ValueError, 'WATCHDOG_NODE_IDENTITY'):
            prepare_dt.transform(self.source())

    def test_workspace_output_refuses_replacement_and_escape(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'build').mkdir()
            (root / 'build/escape').symlink_to(root, target_is_directory=True)
            source = self.source()
            with (patch.object(prepare_dt.verify, 'ROOT', root),
                  patch.object(prepare_dt.verify, 'manifests', return_value=(
                      {'components': {'kernel': {'source_commit': 'fixture'}}}, {})),
                  patch.object(prepare_dt.verify, 'read_role', return_value=source)):
                for outside in (root / 'outside', root / 'build/escape/trial'):
                    with self.assertRaisesRegex(ValueError, 'OUTPUT_IN_BUILD_REQUIRED'):
                        prepare_dt.prepare(outside)
                target = root / 'build/trial'
                receipt = prepare_dt.prepare(target)
                with self.assertRaises(FileExistsError):
                    prepare_dt.prepare(target)
            data = (target / prepare_dt.DT_NAME).read_bytes()
            self.assertEqual(receipt['output']['sha256'], prepare_dt.verify.inline.digest(data))
            self.assertEqual(receipt, json.loads((target / 'receipt.json').read_text()))


if __name__ == '__main__':
    unittest.main()
