import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import model as m
import sources as facts


class Arithmetic(unittest.TestCase):
    def test_published_ciede2000_pairs(self):
        for one, two, expected in (
                ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
                ((50, 0, 0), (50, -1, 2), 2.3669),
                ((50, 2.5, 0), (73, 25, -18), 27.1492),
                ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
                ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
                ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082)):
            self.assertAlmostEqual(m.delta_e(one, two), expected, 4)
            self.assertAlmostEqual(m.delta_e(two, one), expected, 4)

    def test_published_srgb_matrix_and_round_trip(self):
        self.assertAlmostEqual(m.XYZ["srgb"][0][0], 0.4124, 3)
        self.assertAlmostEqual(m.XYZ["srgb"][1][1], 0.7152, 3)
        for code in m.cube(4):
            back = m.convert(m.convert(code, "srgb", "bt2020"), "bt2020", "srgb")
            for a, b in zip(code, back):
                self.assertAlmostEqual(a, b, 9)

    def test_zero_primaries_are_refused(self):
        with self.assertRaises(ValueError):
            m.inverse([[0, 0, 0], [0, 0, 0], [0, 0, 1]])


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = compare.matrix()

    def test_default_shows_srgb_exactly_and_loses_p3(self):
        row = self.rows["build 58"]["srgb"]
        self.assertTrue(row["agree"])
        self.assertEqual(row["srgb"]["max"], 0)
        self.assertGreater(row["p3"]["max"], 2)

    def test_every_other_58_preset_disagrees(self):
        for preset in ("edid", "dp3", "wide"):
            self.assertFalse(self.rows["build 58"][preset]["agree"])
            self.assertGreater(self.rows["build 58"][preset]["srgb"]["max"], 2)

    def test_a_repairs_edid_only_and_adds_no_p3(self):
        rows = self.rows["A: EDID says sRGB"]
        self.assertTrue(rows["edid"]["agree"])
        self.assertEqual(rows["edid"]["p3"], rows["srgb"]["p3"])
        self.assertFalse(rows["dp3"]["agree"] or rows["wide"]["agree"])

    def test_b_repairs_wide_for_both_kinds_of_picture(self):
        row = self.rows["B: follow Colorspace"]["wide"]
        self.assertTrue(row["agree"])
        self.assertEqual(row["srgb"]["max"], 0)
        self.assertLess(row["p3"]["max"], 1)

    def test_p3_red_is_just_outside_bt2020(self):
        red = m.mul(m.CONVERT["p3", "bt2020"], (1, 0, 0))
        self.assertTrue(-0.002 < min(red) < 0)
        for code in ((0, 1, 0), (0, 0, 1)):
            self.assertGreaterEqual(min(m.mul(m.CONVERT["p3", "bt2020"], code)), 0)

    def test_b_leaves_the_default_unchanged(self):
        self.assertEqual(self.rows["B: follow Colorspace"]["srgb"], self.rows["build 58"]["srgb"])

    def test_b_needs_the_hyprland_fix_for_edid(self):
        self.assertEqual(self.rows["B: follow Colorspace"]["edid"]["tag"], "bt2020")
        self.assertEqual(self.rows["B with Hyprland fix"]["edid"]["tag"], "bt709")
        self.assertFalse(self.rows["B with Hyprland fix"]["edid"]["agree"])

    def test_white_cannot_reveal_the_fault(self):
        for drawn in ("srgb", "p3", "bt2020"):
            self.assertLess(m.error((1, 1, 1), "srgb", drawn, "bt709"), 1e-6)

    def test_ten_bits_are_needed_for_wide(self):
        rows = compare.rounding()
        self.assertGreater(rows["bt2020 8-bit"]["max_delta_e"], rows["bt2020 10-bit"]["max_delta_e"])
        self.assertLess(rows["bt2020 8-bit"]["blue_ramp_steps_of_256"], 256)

    def test_faults_are_visible(self):
        for name, row in compare.faults().items():
            self.assertGreater(row["max"], 2, name)


class Sources(unittest.TestCase):
    def test_finder_reports_absence_and_line(self):
        self.assertIsNone(facts.find("a\nb\n", "c"))
        self.assertEqual(facts.find("a\nb\n", "b"), 2)

    def test_panel_record_must_be_unique(self):
        node = {"apple,artwork-display-gamut": "P3", "apple,firmware-version": ["0x1b", "0x2", "0x0"]}
        self.assertEqual(facts.panel_record({"dcp": node}), ("dcp", "P3", "27.2.0"))
        for tree in ({}, {"a": node, "b": node}):
            with self.assertRaises(ValueError):
                facts.panel_record(tree)


if __name__ == "__main__":
    unittest.main()
