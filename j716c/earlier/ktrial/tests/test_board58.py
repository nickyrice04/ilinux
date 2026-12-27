"""Read-only regression against the pinned raw 58 tree and the v10 handoff."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ktrial import payload as p


class Board58(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m, cls.f, _ = p.tools()
        cls.source = (p.BASE / p.BOARD).read_bytes()
        cls.ref, _ = cls.m.made(cls.f, cls.source, "j716s")

    def test_pinned(self):
        port = self.m.PCIE0 + "/pci@1,0"
        self.assertNotIn(port, self.m.Tree(self.f, self.source).nodes)
        dt, facts = p.board_tree(self.m, self.f, self.source, self.ref)
        self.assertEqual(dt, self.ref)
        self.assertEqual(p.sha256(dt), p.record()["files"][p.bc.TREE])
        self.assertTrue(self.m.Tree(self.f, dt).enabled(port + "/mmc@0,0"))
        self.assertEqual(facts["source_sha256"], self.m.SOURCE_SHA256)

    def test_no_guessing(self):
        t = self.m.Tree(self.f, self.source)
        t.nodes["/"].props["model"] = b"variant\0"
        with self.assertRaisesRegex(p.Refused, "SD"):
            p.board_tree(self.m, self.f, t.encode(), self.ref)

    def test_changed_reference(self):
        t = self.m.Tree(self.f, self.ref)
        t.nodes["/"].props["model"] = b"variant\0"
        with self.assertRaisesRegex(p.Refused, "SD handoff"):
            p.board_tree(self.m, self.f, self.source, t.encode())

    def test_dangling_map(self):
        t = self.m.Tree(self.f, self.ref)
        t.nodes[self.m.PCIE0].props["iommu-map"] = b"\x00" * 4
        with self.assertRaisesRegex(p.Refused, "invalid SD reference"):
            p.sd_equivalent(self.m, self.m.Tree(self.f, self.ref), t)

    def test_reset_pin_change(self):
        t = self.m.Tree(self.f, self.ref)
        port = t.nodes[self.m.PCIE0 + "/pci@1,0"]
        key = "reset-gpios"
        data = port.props[key]
        port.props[key] = data[:7] + bytes([data[7] ^ 1]) + data[8:]
        with self.assertRaisesRegex(p.Refused, "wiring changed"):
            p.sd_equivalent(self.m, self.m.Tree(self.f, self.ref), t)


if __name__ == "__main__":
    unittest.main()
