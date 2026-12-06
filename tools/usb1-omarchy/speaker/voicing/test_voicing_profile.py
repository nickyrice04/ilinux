#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for make_voicing_profile.py (standard library only).

The vendor text here is a stand-in written for these tests in the shape speakerguardd's
generator gives the J716 (a protect module, then the voicing module appended to the same
`context.modules` list). Job 106 runs the tool on the generator's real output in a VM and
loads the result into PipeWire 1.6.11.
"""

import math
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_voicing_profile as mvp  # noqa: E402

PROTECT = '''# stand-in protect stage
context.modules = [
    {   name = libpipewire-module-filter-chain
        flags = [ nofail ]
        args = {
            filter.graph = {
                nodes = [
                    { type = lv2 name = sgv2 plugin = "https://aurora-silicon.org/lv2/sgv2#6ch-vi" }
                ]
                inputs  = [ "sgv2:in_0" "sgv2:in_1" "sgv2:in_2" "sgv2:in_3" "sgv2:in_4" "sgv2:in_5" ]
                outputs = [ "sgv2:out_0" "sgv2:out_1" "sgv2:out_2" "sgv2:out_3" "sgv2:out_4" "sgv2:out_5" ]
            }
            capture.props = {
                node.name          = "alsa_output.platform-sound.RawSpeakers"
                sgv2.stage         = "protect"
                sgv2.wiring        = "cbba18ec53f0a442"
            }
        }
    }
'''

VOICING = '''
    { name = libpipewire-module-filter-chain
       flags = [ nofail ]
       args = {
           node.description = "MacBook Pro Speakers"
           filter.graph = {
               nodes = [ { type = lv2 name = voicing plugin = "https://aurora-silicon.org/lv2/sgv2#voicing-6ch" }{extra} ]{links}
               inputs = [ "voicing:in_0" "voicing:in_1" ]
               outputs = [ {outputs} ]
               capture.volumes = [ { control = "voicing:volume" min = 0.0 max = 1.0 scale = cubic } ]
           }
           capture.props = {
               node.name = "sgv2.voicing.j716"
               media.class = "Audio/Sink"
               sgv2.stage = "voicing-pre"
               sgv2.machine = "j716"
           }
           playback.props = {
               node.name = "sgv2.voicing.j716.out"
               target.object = "alsa_output.platform-sound.RawSpeakers"
           }
       }
    }
'''


def vendor(unit=(0, 1, 2, 3, 4, 5), trims=(), full=True):
    outputs = " ".join(f'"b{k}:Out"' if k in trims else f'"voicing:out_{k}"' for k in unit)
    extra = "".join(f' {{ type = builtin name = b{k} label = linear control = {{ "Mult" = 0.995 "Add" = 0.0 }} }}' for k in trims)
    links = ("\n               links = [" + "".join(f' {{ output = "voicing:out_{k}" input = "b{k}:In" }}' for k in trims) + " ]") if trims else ""
    v = VOICING.replace("{outputs}", outputs).replace("{extra}", extra).replace("{links}", links)
    return PROTECT + v + "]\n" if full else v


def controls(text, node):
    m = re.search(r"name = " + node + r" label = clamp control = \{ \"Min\" = (\S+) \"Max\" = (\S+) \}", text)
    return (float(m.group(1)), float(m.group(2))) if m else None


class Profile(unittest.TestCase):
    def test_stage_a_mapping_and_ceilings(self):
        src = vendor()
        out = mvp.profile(src, "A")
        self.assertIn('capture.volumes = [ { control = "voicing:volume" min = 0.0 max = 0.350000 scale = cubic } ]', out)
        for k in range(6):
            lo, hi = controls(out, f"ilc{k}")
            want = 10 ** ((-7.7 if k < 4 else -16.7) / 20)
            self.assertAlmostEqual(hi, want, places=8)
            self.assertAlmostEqual(lo, -want, places=8)
            self.assertIn(f'{{ output = "voicing:out_{k}" input = "ilc{k}:In" }}', out)
        self.assertRegex(out, r'outputs = \[ "ilc0:Out" "ilc1:Out" "ilc2:Out" "ilc3:Out" "ilc4:Out" "ilc5:Out" \]')
        self.assertIn('ilinux.voicing.profile = "stage A; s_cap 0.35', out)
        self.assertTrue(mvp._balanced(out))

    def test_protect_stage_is_byte_identical(self):
        src = vendor()
        out = mvp.profile(src, "B")
        protect_in = src[: src.index("\n    { name = libpipewire-module-filter-chain")]
        self.assertTrue(out.startswith(protect_in))
        self.assertEqual(src.count('sgv2.stage = "protect"'), out.count('sgv2.stage = "protect"'))
        self.assertTrue(out.endswith("]\n"))
        # nothing in the protect module mentions the profile's nodes
        protect_out = out[: out.index("# iLinux capped voicing profile")]
        self.assertEqual(protect_out.rstrip(" "), protect_in + "\n")

    def test_fragment_and_physical_order(self):
        unit = (1, 0, 3, 2, 5, 4)
        out = mvp.profile(vendor(unit=unit, full=False), "C")
        self.assertRegex(out, r'outputs = \[ "ilc1:Out" "ilc0:Out" "ilc3:Out" "ilc2:Out" "ilc5:Out" "ilc4:Out" \]')
        self.assertIn("max = 0.575000", out)
        self.assertAlmostEqual(controls(out, "ilc5")[1], 10 ** (-9.3 / 20), places=8)

    def test_vendor_trims_stay_in_front_of_the_ceiling(self):
        out = mvp.profile(vendor(trims=(0, 1)), "A")
        self.assertIn('{ output = "voicing:out_0" input = "b0:In" }', out)
        self.assertIn('{ output = "b0:Out" input = "ilc0:In" }', out)
        self.assertIn('{ output = "voicing:out_2" input = "ilc2:In" }', out)
        self.assertEqual(len(re.findall(r"^\s*links = \[", out, re.M)), 1)

    def test_optional_bass_trim(self):
        out = mvp.profile(vendor(), "A", bass_trim_db=-3.0)
        for k in range(4):
            self.assertIn(f'name = ilt{k} label = bq_lowshelf control = {{ "Freq" = 150.0 "Q" = 0.7070 "Gain" = -3.00 }}', out)
            self.assertIn(f'{{ output = "voicing:out_{k}" input = "ilt{k}:In" }}', out)
            self.assertIn(f'{{ output = "ilt{k}:Out" input = "ilc{k}:In" }}', out)
        for k in (4, 5):
            self.assertNotIn(f"name = ilt{k} ", out)
            self.assertIn(f'{{ output = "voicing:out_{k}" input = "ilc{k}:In" }}', out)
        self.assertNotIn("bq_lowshelf", mvp.profile(vendor(), "A"))

    def test_refusals(self):
        src = vendor()
        once = mvp.profile(src, "A")
        cases = [
            lambda: mvp.profile(once, "A"),                                      # already a profile
            lambda: mvp.profile(PROTECT + "]\n", "A"),                           # no voicing module
            lambda: mvp.profile(src.replace("max = 1.0", "max = 0.5"), "A"),     # mapping not the vendor's
            lambda: mvp.profile(src.replace('"voicing:out_3"', '"voicing:out_9"'), "A"),
            lambda: mvp.profile(src.replace('"voicing:out_3"', '"x:Out"'), "A"),
            lambda: mvp.profile(src, "A", s_cap=1.5),
            lambda: mvp.profile(src, "A", woofer_dbfs=3.0),
            lambda: mvp.profile(src, "A", bass_trim_db=2.0),                     # a boost
            lambda: mvp.profile(src, "Z"),
            lambda: mvp.profile(src + VOICING, "A"),                             # two voicing modules
        ]
        for i, case in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(mvp.Refused):
                case()

    def test_comment_hash_inside_strings_does_not_break_parsing(self):
        self.assertTrue(mvp._balanced('a = [ { x = "y#z" } ] # } ] unbalanced in a comment\n'))
        self.assertFalse(mvp._balanced('a = [ { x = "y#z" } \n'))


class Curve(unittest.TestCase):
    def test_volume_law(self):
        # macOS's law for this Mac's speakers: -63.5 dB * (1 - sqrt(s)); checked on macOS 26.6.2
        # against the live device (scalar 0.8125 reads -6.262 dB) in the study.
        self.assertAlmostEqual(mvp.volume_db(0.8125), -6.262, places=3)
        self.assertAlmostEqual(mvp.volume_db(0.5), -18.600, places=2)
        self.assertAlmostEqual(mvp.volume_db(1.0), 0.0)
        self.assertEqual(mvp.volume_db(0.0), float("-inf"))

    def test_profile_curve(self):
        rows = dict((x, (s, db)) for x, s, db in mvp.curve(0.35))
        self.assertAlmostEqual(rows[1.0][0], 0.35)
        self.assertAlmostEqual(rows[1.0][1], -25.93, places=2)
        self.assertAlmostEqual(rows[0.5][1], -36.936, places=3)

    def test_stage_table(self):
        caps = [mvp.STAGES[s][0] for s in "ABC"]
        self.assertEqual(caps, sorted(caps))
        for s in "ABC":
            cap, w, t, _ = mvp.STAGES[s]
            self.assertTrue(0 < cap <= 1 and t < w <= 0)
        self.assertTrue(all(math.isfinite(mvp.volume_db(c)) for c in caps))


if __name__ == "__main__":
    unittest.main()
