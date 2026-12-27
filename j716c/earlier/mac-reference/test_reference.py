"""Offline regressions for the reference reader and its two pinned inputs."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog as c
import coverage as cv


class Reference(unittest.TestCase):
    def test_wrong_hash_or_length(self):
        pin = hashlib.sha384(b'ab').hexdigest()
        for length, data in ((2, b'ac'), (3, b'ab')):
            with self.assertRaises(ValueError):
                c.verify(data, length, pin)

    def test_no_unverified_cache_write_or_overwrite(self):
        pkg = object.__new__(c.Package)
        pkg.fetch = True
        with tempfile.TemporaryDirectory(dir=c.HERE) as tmp:
            pkg.folder = Path(tmp)
            pin = hashlib.sha384(b'ok').hexdigest()
            with self.assertRaises(ValueError):
                pkg.cached('test', 2, pin, lambda: b'xx')
            self.assertEqual(list(pkg.folder.iterdir()), [])
            target = pkg.folder / 'test'
            target.write_bytes(b'xx')
            with self.assertRaises(ValueError):
                pkg.cached('test', 2, pin, lambda: b'ok')
            self.assertEqual(target.read_bytes(), b'xx')

    def test_bounded_requests(self):
        p = c.Package('25G83', False)
        with patch.object(c.urllib.request, 'build_opener', side_effect=AssertionError):
            with self.assertRaises(ValueError):
                p.request(0, 1)
            p.fetch = True
            for off, n in ((-1, 1), (p.size, 1), (0, 5<<20)):
                with self.assertRaises(ValueError):
                    p.request(off, n)

    def test_no_full_transfer(self):
        p = c.Package('25G83', False)
        p.fetch = True
        with patch.object(c.urllib.request, 'build_opener') as op:
            resp = op.return_value.open.return_value.__enter__.return_value
            resp.url = p.url
            for resp.status in (200, 206):
                resp.getheader.return_value = 'bytes 10-11/1000'
                with self.assertRaises(ValueError):
                    p.request(0, 2)
                resp.read.assert_not_called()

    def test_wrong_board(self):
        with self.assertRaises(ValueError):
            c.selection({'BuildIdentities': [dict(Info=dict(DeviceClass='j716sap'))]})

    def test_different_variants(self):
        rows = [dict(Info=dict(DeviceClass='j716cap', Variant=x), ApBoardID='0xe',
                     ApChipID='0x6050', Manifest=dict(KernelCache=dict(Info=dict(Path=x))))
                for x in ('one', 'two', 'three')]
        with self.assertRaisesRegex(ValueError, 'variants disagree'):
            c.selection({'BuildIdentities': rows})

    def test_bad_containers(self):
        for blob in (b'', b'\x30\x80', b'\x30\x02a', b'\x30\x05\x16\x03abc'):
            with self.assertRaises(ValueError):
                cv.payload(blob, b'krnl')

    def test_offline_replay(self):
        expected = json.loads((c.HERE / 'catalog.json').read_text())
        with patch.object(c.Package, 'request', side_effect=AssertionError):
            for build in c.BUILDS:
                self.assertEqual(c.catalog(build), expected[build])

    def test_scope(self):
        records = json.loads((c.HERE / 'coverage.json').read_text())
        for build, matches, count, same in [('25G83', 9, 365, False), ('26B123', 0, 369, True)]:
            r = records[build]
            self.assertEqual(len(r['archived_kext_uuid_matches']), matches)
            self.assertEqual(len(r['components']), count)
            self.assertIs(r['ane_matches_linux_preflight'], same)
            for item in ('com.apple.AGXG17X', 'com.apple.driver.AppleT6050ANEHAL',
                         'com.apple.driver.AppleANELoadBalancer', 'com.apple.iokit.IOGPUFamily'):
                self.assertIn(item, r['components'])


if __name__ == '__main__':
    unittest.main()
