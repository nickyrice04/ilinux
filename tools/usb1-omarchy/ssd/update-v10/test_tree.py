#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for v10's tree tool (make_tree.py).

  python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd/update-v10 -p 'test_*.py'

The packaged -58 tree carries another unit's data, so it is never in the repository. The tests that
need it read it from the private build/ folder and skip when it isn't there.
"""
import hashlib
import importlib.util
from pathlib import Path
import struct
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FDT_READ = ROOT / "virtualization/jobs/096-j716c-community-kernel/fdt_read.py"
SOURCE = ROOT / "build/v10-inputs/extract/linux-aurora-58/usr/lib/modules/7.3.0-1-58-ARCH/dtbs/t6050-j716c.dtb"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = load("v10_make_tree", HERE / "make_tree.py")
fdt = tool.load_fdt(FDT_READ)
desktop = load("desktop_dt", ROOT / "tools/usb1-omarchy/desktop_dt.py")


def nodes(data):
    return {path: dict(node.props) for path, node in fdt.walk(fdt.parse(data)[0])}


def cells(value):
    return list(struct.unpack(">%dI" % (len(value) // 4), value))


class Constants(unittest.TestCase):
    def test_the_kit_rules_are_the_kits(self):
        self.assertEqual(tool.DROMS, desktop.V8_DROMS)
        self.assertEqual(set(tool.DISABLE) | {tool.SSD}, set(desktop.V8_DISABLED))
        self.assertEqual(tool.LOADER_ENABLED, desktop.V8_LOADER_ENABLED)
        self.assertEqual(tool.POWER_KEYS, desktop.V9_POWER_KEYS)
        self.assertEqual(tool.COMMUNITY_POWER_KEYS, desktop.V9_COMMUNITY_POWER_KEYS)
        self.assertEqual(tool.POWER_LABELS, desktop.V9_POWER_LABELS)
        self.assertEqual(tool.HWMON, desktop.V9_HWMON)

    def test_the_hdmi_banks_are_upstreams(self):
        # t6050-atc3-hdmi.dtsi: core 0x2d000 at 0x38b000000, then reset, fabric, axi2af, lioa, common-cfg
        self.assertEqual(tool.HDMI_BANKS[0], ("core", 0x38B000000, 0x2D000))
        self.assertEqual([b[0] for b in tool.HDMI_BANKS], ["core", "reset", "fabric", "axi2af", "lioa", "common-cfg"])
        self.assertEqual(tool.AOP_RESERVED[1], [0, 14, 15, 62, 78, 1, 80, 1, 82, 3])  # J716s's, pin 14 open
        self.assertEqual(tool.AP_RESERVED[1], [0, 80, 82, 24, 108, 26, 135, 1, 140, 81])  # #2291's, pin 81 open
        self.assertEqual(tool.VARIANTS, {"j716s": ("dcpext1", 2)})


@unittest.skipUnless(SOURCE.exists(), "the packaged -58 tree is private and not here")
class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.before = nodes(cls.source)
        cls.made = {v: tool.made(fdt, cls.source, v) for v in tool.VARIANTS}

    def test_each_variant_is_its_pin(self):
        for variant, (data, report) in self.made.items():
            self.assertEqual(hashlib.sha256(data).hexdigest(), tool.RESULTS[variant])
            self.assertEqual(report["variant"], variant)

    def test_another_tree_is_refused(self):
        for bad in (self.source[:-4] + b"\0\0\0\0", self.made["j716s"][0]):
            with self.assertRaises(tool.Error):
                tool.make(fdt, bad, "j716s")
        with self.assertRaises(tool.Error):
            tool.make(fdt, self.source, "both")

    def test_the_v8_part_matches_the_kit(self):
        kit = nodes(desktop.transform_v8(self.source)[0])
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            for path, props in self.before.items():
                if "apple,thunderbolt-drom" in props:
                    self.assertNotIn("apple,thunderbolt-drom", after[path])
                    self.assertEqual(after[path], kit[path])
            self.assertEqual(after[tool.SOC + "/smc@28c600000/rtc"]["status"], b"disabled\0")
            self.assertNotIn("status", after[tool.SSD])  # the SSD stays on: the system lives on it

    def test_only_the_planned_nodes_change(self):
        parts, subsystem = self.engine_parts()
        planned = {tool.PCIE0, tool.DART_APCIE1, tool.ATC3_PHY, tool.ATC3_XBAR, tool.USB_DRD3, tool.PINCTRL_AOP,
                   tool.PINCTRL_AP, tool.SMC_PCIO, tool.SOC + "/smc@28c600000/rtc", *tool.ENGINES.values(),
                   *tool.POWER_STATES.values(), subsystem, *(q for three in parts.values() for q in three)}
        planned |= {p for p, props in self.before.items() if "apple,thunderbolt-drom" in props}
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            changed = {p for p in self.before if p in after and self.before[p] != after[p]}
            self.assertLessEqual(changed, planned, variant)
            removed = set(self.before) - set(after)
            self.assertTrue(all("/typec-routes/route@" in p or "/connector/ports/port@2" in p for p in removed))
            added = set(after) - set(self.before)
            self.assertEqual({p for p in added if p.startswith(tool.HWMON)},
                             {tool.HWMON + "/power-" + key for key in tool.POWER_KEYS})
            self.assertEqual(added - {tool.HWMON + "/power-" + key for key in tool.POWER_KEYS},
                             {tool.PCIE0 + "/pci@1,0", tool.PCIE0 + "/pci@1,0/mmc@0,0"} |
                             {e + "/typec-routes" for e in tool.ENGINES.values()
                              if e + "/typec-routes" not in self.before and e != tool.ENGINES[tool.VARIANTS[variant][0]]})

    def test_hdmi_follows_upstream(self):
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            phy = after[tool.ATC3_PHY]
            self.assertEqual(phy["compatible"], b"apple,t6050-dp-phy\0")
            self.assertEqual(phy["status"], b"disabled\0")  # Aura b20 enables it at the hand-over
            self.assertEqual(cells(phy["reg"])[:4], [0x3, 0x8B000000, 0x0, 0x2D000])
            self.assertEqual(cells(phy["#phy-cells"]), [0])
            self.assertEqual(after[tool.ATC3_XBAR]["status"], b"disabled\0")
            engine = after[tool.ENGINES[tool.VARIANTS[variant][0]]]
            self.assertEqual(engine["apple,connector-type"], b"HDMI-A\0")
            self.assertEqual(cells(engine["mux-index"]), [tool.VARIANTS[variant][1]])
            self.assertEqual(cells(engine["hdmi-hpd-gpios"])[1:], [14, 0])
            self.assertEqual(cells(engine["apple,dptx-phy"]), [3])
            reserved = cells(after[tool.PINCTRL_AOP]["gpio-reserved-ranges"])
            self.assertFalse(any(start <= 14 < start + count for start, count in zip(reserved[::2], reserved[1::2])))

    def test_usb_c_routes_come_from_the_loader(self):
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            hdmi = tool.VARIANTS[variant][0]
            for engine, path in tool.ENGINES.items():
                if engine == hdmi and engine == "dcpext1":
                    self.assertNotIn(path + "/typec-routes", after)
                    continue
                self.assertIn(path + "/typec-routes", after)
                self.assertFalse([p for p in after if p.startswith(path + "/typec-routes/")])
                if engine != hdmi:
                    self.assertEqual(after[path]["apple,connector-type"], b"USB-C\0")
                    self.assertFalse(set(tool.STATIC_ROUTE_PROPS) & set(after[path]))
            for ports in tool.PD_PORTS:
                self.assertNotIn(ports + "/port@2", after)
                self.assertIn(ports + "/port@0", after)  # USB data stays described
            handles = {cells(p["phandle"])[0] for p in after.values() if "phandle" in p}
            self.assertTrue(all(cells(p["remote-endpoint"])[0] in handles for p in after.values() if "remote-endpoint" in p))

    def engine_parts(self):
        """Each external engine's mailbox, DART and display DART paths, and the display subsystem."""
        handles = {struct.unpack(">I", props["phandle"][:4])[0]: p for p, props in self.before.items() if "phandle" in props}
        parts = {}
        for path in tool.ENGINES.values():
            mbox = struct.unpack(">I", self.before[path]["mboxes"][:4])[0]
            dart = struct.unpack(">I", self.before[path]["iommus"][:4])[0]
            pio = struct.unpack(">I", self.before[path + "/piodma"]["iommus"][:4])[0]
            parts[path] = (handles[mbox], handles[dart], handles[pio])
        return parts, "/display-subsystem"

    def test_external_engines_are_left_to_aura(self):
        """Upstream's J716s and J714s pattern: Aura b20 enables each engine, its mailbox and its DARTs
        as it hands it over, and appends its display DART to the display subsystem."""
        parts, subsystem = self.engine_parts()
        source_io = self.before[subsystem]["iommus"]
        self.assertEqual(len(source_io), 4 * (2 + 2 * len(tool.ENGINES)))
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            for path, (mbox, dart, pio) in parts.items():
                for q in (path, mbox, dart, pio):
                    self.assertEqual(self.before[q].get("status", b"okay\0"), b"okay\0", q)
                    self.assertEqual(after[q]["status"], b"disabled\0", (variant, q))
            self.assertEqual(after[subsystem]["iommus"], source_io[:8], variant)  # the internal stream only
            self.assertEqual({k: v for k, v in after[subsystem].items() if k != "iommus"},
                             {k: v for k, v in self.before[subsystem].items() if k != "iommus"})

    def test_sd_follows_2291(self):
        for variant, (data, _) in self.made.items():
            after = nodes(data)
            rc = after[tool.PCIE0]
            self.assertEqual(fdt.text(rc["reg-names"])[-4:], ["port1", "phy1", "intr2axi1", "phy-shared"])
            self.assertEqual(cells(rc["interrupts"])[4:], [0, 0, 1531, 4])
            port = after[tool.PCIE0 + "/pci@1,0"]
            self.assertEqual(cells(port["reset-gpios"])[1:], [81, 1])
            self.assertEqual(cells(port["pwren-gpios"])[1:], [3, 0])
            self.assertEqual(after[tool.PCIE0 + "/pci@1,0/mmc@0,0"]["compatible"], b"pci17a0,9755\0")
            self.assertEqual(after[tool.DART_APCIE1]["status"], b"okay\0")
            self.assertEqual(cells(after[tool.SMC_PCIO]["apple,output-commands"])[6:], [0x00190000, 0])
            reserved = cells(after[tool.PINCTRL_AP]["gpio-reserved-ranges"])
            self.assertFalse(any(start <= 81 < start + count for start, count in zip(reserved[::2], reserved[1::2])))
            for path in tool.POWER_STATES.values():
                self.assertEqual(after[path]["status"], b"okay\0")


if __name__ == "__main__":
    unittest.main()
