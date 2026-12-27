import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import linkproof as l


class Links(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, plan, _, rehearsal = l.receipts.find('eye58d','guarded')
        cls.saved = [l.read(l.KT/'bundles/eye58d/bundle.json'), l.read(l.SIGNATURES),
                     plan, rehearsal, l.read(l.GUEST), l.cli.tool_digest()]

    def test_control(self):
        l.link(*self.saved)

    def test_mixed_receipts(self):
        for branch in ((0,'provenance','signed_by_upstream'), (1,'verified'),
                       (1,'module_sha256','kernel/crypto/842.ko'), (2,'tool_sha256'),
                       (2,'base','measurements','esp-dtb'), (2,'id'), (3,'world'), (3,'efi_restored_exactly'),
                       (3,'policy'), (4,'trials',0,'kernel_gz'), (4,'trials',1,'initramfs'),
                       (4,'trials',2,'witness'), (4,'trials',2,'initramfs')):
            sample = copy.deepcopy(self.saved)
            target = sample
            for key in branch[:-1]:
                target = target[key]
            target[branch[-1]] = 'changed'
            with self.subTest(branch=branch), self.assertRaises(ValueError):
                l.link(*sample)


if __name__ == '__main__':
    unittest.main()
