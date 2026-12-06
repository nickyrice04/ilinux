#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Project the pinned J716c device tree into the one a desktop RAM-root boot uses.

The pinned tree leaves the GPU and the internal display disabled until Aura Stage 2 has
checked the loaded firmware; two /chosen values ask Stage 2 to do that. The "framebuffer"
variant asks for neither: Stage 2 only validates the display state and records its verdict,
and Linux keeps the picture the firmware set up. Everything else here removes or disables,
following the exact-board owner's qualified runtime:

  * the other unit's Thunderbolt DROM is removed, and USB4, SEP and ISP nodes stay disabled,
    as in the diagnostic tree that already booted on this Mac;
  * the onboard SSD controller is disabled, so Linux cannot reach macOS storage;
  * the SMC clock node is disabled, so Linux cannot rewrite the clock offset macOS shares;
  * the right USB-C port group (ATC2) is disabled, as the owner's runtime keeps it.

The private result stays under the ignored build directory.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "build/j716c-community-kernel/build-v4/job/out/t6050-j716c.PRIVATE.dtb"
REFERENCE_SHA256 = "c36c9e3934487b614ebe0f3d4774ec8585e14305354bb602a6bb221168b0fbf9"
DISABLED = b"disabled\0"
SOC = "/soc@200000000"
# What each variant asks of Stage 2. For the display, 1 hands over and 2 only validates.
GRAPHICS = {
    "accelerated": {"j716c,gpu-handoff": 1, "j716c,dcp-handoff": 1},
    "framebuffer": {"j716c,dcp-handoff": 2},
}
OPT_INS = GRAPHICS["accelerated"]
# Path -> first compatible string the node must carry before it is disabled.
STORAGE = {SOC + "/nvme@45dcc0000": "apple,t6050-nvme-ans2"}
CLOCK = {SOC + "/smc@28c600000/rtc": "apple,smc-rtc"}
ATC2 = {
    SOC + "/usb@382280000": "apple,t6050-dwc3",
    SOC + "/phy@383000000": "apple,t6050-combo-phy",
    SOC + "/mailbox@383148000": "apple,t6050-asc-mailbox",
    SOC + "/iommu@382f00000": "apple,t6050-dart",
    SOC + "/iommu@382f80000": "apple,t6050-dart",
    SOC + "/spmi@28a1a8000": "apple,t6050-spmi",
    SOC + "/mailbox@381108000": "apple,t6050-asc-mailbox",
    SOC + "/reset-controller@280620000": "apple,t6050-cio-reset",
    SOC + "/pinctrl@290824000": "apple,t6050-pinctrl",
    "/pcie-tunnel-2/pcie@1c70000000": "apple,t6050-pciec",
    "/pcie-tunnel-2/iommu@384000000": "apple,t6050-dart",
}
# Stage 2 enables these itself; a tree that already enables one is refused by Stage 2.
LOADER_ENABLED = ("/soc@2300000000/gpu@2302600000", SOC + "/dcp@48ae00000", "/display-subsystem",
                  "/pcie@1cb0000000/pci@0,0")
# Described and left exactly as the pinned tree has them.
KEPT = (SOC + "/fifo@294b14000/input@8000", SOC + "/mtp@294600000", SOC + "/smc@28c600000",
        SOC + "/smc@28c600000/hwmon", SOC + "/watchdog@28836c000", SOC + "/iommu@41dc50000",
        "/pcie@1cb0000000", "/pcie@1cb0000000/pci@0,0/control@0,0", "/pcie@1cb0000000/pci@0,0/wifi@0,1",
        "/pcie@1cb0000000/pci@0,0/bluetooth@0,2")


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fdt = load("usb1_omarchy_fdt", "virtualization/jobs/096-j716c-community-kernel/fdt_read.py")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compatible(node):
    return fdt.text(node.props["compatible"]) if "compatible" in node.props else []


def enabled(nodes, path):
    """A node is enabled only if it and every ancestor are."""
    while path:
        if nodes[path].props.get("status", b"okay\0") not in (b"okay\0", b"ok\0"):
            return False
        path = path.rsplit("/", 1)[0]
    return True


def transform(source, graphics="accelerated"):
    require(graphics in GRAPHICS, "unknown graphics variant")
    opt_ins = GRAPHICS[graphics]
    root, reservations, boot = fdt.parse(source)
    require(compatible(root)[:1] == ["apple,j716c"], "not the J716c tree")
    before = {path: dict(node.props) for path, node in fdt.walk(root)}
    nodes = dict(fdt.walk(root))
    removed = []
    for path, node in nodes.items():
        if "apple,thunderbolt-drom" in node.props:
            removed.append(len(node.props.pop("apple,thunderbolt-drom")) > 1)
        if any(name.startswith(("apple,t6050-usb4-", "apple,t6050-sep", "apple,t6050-isp"))
               for name in compatible(node)):
            node.props["status"] = DISABLED
    require(sorted(removed) == [False, True], "expected one populated and one placeholder DROM")
    for group in (STORAGE, CLOCK, ATC2):
        for path, name in group.items():
            require(path in nodes and compatible(nodes[path])[:1] == [name], "unexpected node at " + path)
            nodes[path].props["status"] = DISABLED
    for path in LOADER_ENABLED:
        require(path in nodes and nodes[path].props.get("status") == DISABLED,
                "Stage 2 expects this node disabled: " + path)
    chosen = nodes["/chosen"]
    for name in sorted(set().union(*GRAPHICS.values())):
        require(name not in chosen.props, "tree already carries " + name)
    for name, value in opt_ins.items():
        chosen.props[name] = struct.pack(">I", value)
    data = fdt.encode(root, reservations, boot)

    result, result_reservations, result_boot = fdt.parse(data)
    after = {path: dict(node.props) for path, node in fdt.walk(result)}
    result_nodes = dict(fdt.walk(result))
    require(list(after) == list(before) and (result_reservations, result_boot) == (reservations, boot),
            "node set or header changed")
    changed = sorted(path for path in before if before[path] != after[path])
    for path in changed:
        old, new = before[path], after[path]
        if path == "/chosen":
            require({k: v for k, v in new.items() if k not in opt_ins} == old
                    and {k: new.get(k) for k in opt_ins} == {k: struct.pack(">I", v) for k, v in opt_ins.items()},
                    "unexpected /chosen change")
            continue
        added = dict(new)
        dropped = dict(old)
        added.pop("status", None)
        dropped.pop("status", None)
        dropped.pop("apple,thunderbolt-drom", None)
        require(added == dropped and new.get("status", DISABLED) == DISABLED, "unexpected change at " + path)
    for path in KEPT:
        require(path in after and before[path] == after[path], "pinned node changed: " + path)
    require(all(before[p] == after[p] for p in before if p == "/cpus" or p.startswith("/cpus/")),
            "CPU tree changed")
    for group in (STORAGE, CLOCK, ATC2):
        require(not any(enabled(result_nodes, path) for path in group), "node still enabled")
    require(not any(enabled(result_nodes, path) for path, node in result_nodes.items()
                    if any(name.startswith(("apple,t6050-usb4-", "apple,t6050-sep", "apple,t6050-isp",
                                            "apple,t6050-dwc3", "apple,t6050-nvme"))
                           for name in compatible(node))), "an excluded device is still enabled")
    require(not any("apple,thunderbolt-drom" in props for props in after.values()), "DROM left in the tree")
    report = {
        "schema": "ilinux-j716c-desktop-dt-v1",
        "reference_sha256": hashlib.sha256(source).hexdigest(),
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "changed_nodes": len(changed), "drom_properties_removed": len(removed),
        "graphics": graphics, "opt_ins": {name: opt_ins[name] for name in sorted(opt_ins)},
        "storage_disabled": sorted(STORAGE), "clock_disabled": sorted(CLOCK),
        "atc2_disabled": len(ATC2), "cpu_nodes": sum(1 for p in after if p.startswith("/cpus/cpu@")),
        "native_tested": False,
    }
    return data, report


# ---- kit v8: the J716c tree of the Aurora testing-20261202.3 kernel (Linux 9177b2d474f8) ----
#
# Aura 1.0.0b19 decides the GPU and display handoffs itself, from the ADT, and ignores the j716c,*
# requests above, so v8 adds none: the graphics variant is the choice of Stage 2 instead (see
# build_kit.py). The community tree now also starts the power-management processor, the audio
# graph, all three USB-C port groups and the external display engines; v8 keeps all of that.
# It removes or disables only:
#   * the onboard SSD controller, so Linux cannot reach macOS storage (its driver is also a module
#     the kit blocks);
#   * the SMC clock node, so Linux cannot rewrite the clock offset macOS shares;
#   * every apple,thunderbolt-drom: the three populated ones carry another unit's identity, and
#     Aura 1.0.0b19 refills a DROM only through usb4-N-nhi aliases this tree does not have.
V8_REFERENCE = ROOT / "build/j716c-v8-kernel-extract/usr/lib/modules/7.3.0-1-51-ARCH/dtbs/t6050-j716c.dtb"
V8_REFERENCE_SHA256 = "43161a78d3e60e4b990400635f28607363db6fec716e69b31f695d1bf535b410"
V8_DISABLED = {SOC + "/nvme@45dcc0000": "apple,t6050-nvme-ans2", SOC + "/smc@28c600000/rtc": "apple,smc-rtc"}
V8_LOADER_ENABLED = ("/soc@2300000000/gpu@2302600000", SOC + "/dcp@48ae00000", "/display-subsystem")
V8_DROMS = [1, 108, 108, 108]  # property lengths in the reference tree


def transform_v8(source):
    root, reservations, boot = fdt.parse(source)
    require(compatible(root)[:1] == ["apple,j716c"], "not the J716c tree")
    before = {path: dict(node.props) for path, node in fdt.walk(root)}
    nodes = dict(fdt.walk(root))
    removed = sorted(len(node.props.pop("apple,thunderbolt-drom"))
                     for node in nodes.values() if "apple,thunderbolt-drom" in node.props)
    require(removed == V8_DROMS, "expected three populated DROMs and one placeholder")
    for path, name in V8_DISABLED.items():
        require(path in nodes and compatible(nodes[path])[:1] == [name], "unexpected node at " + path)
        require(enabled(nodes, path), "already disabled: " + path)
        nodes[path].props["status"] = DISABLED
    for path in V8_LOADER_ENABLED:
        require(path in nodes and nodes[path].props.get("status") == DISABLED,
                "Stage 2 expects this node disabled: " + path)
    require(not any(name in nodes["/chosen"].props for name in set().union(*GRAPHICS.values())),
            "tree already carries a j716c handoff request")
    data = fdt.encode(root, reservations, boot)

    result, result_reservations, result_boot = fdt.parse(data)
    after = {path: dict(node.props) for path, node in fdt.walk(result)}
    result_nodes = dict(fdt.walk(result))
    require(list(after) == list(before) and (result_reservations, result_boot) == (reservations, boot),
            "node set or header changed")
    changed = sorted(path for path in before if before[path] != after[path])
    for path in changed:
        old, new = dict(before[path]), dict(after[path])
        old.pop("apple,thunderbolt-drom", None)
        if path in V8_DISABLED:
            old.pop("status", None)
            require(new.pop("status") == DISABLED, "not disabled: " + path)
        require(old == new, "unexpected change at " + path)
    require(set(changed) <= set(V8_DISABLED) | {p for p, props in before.items() if "apple,thunderbolt-drom" in props},
            "a node outside the plan changed")
    require(all(before[p] == after[p] for p in before if p == "/cpus" or p.startswith("/cpus/")), "CPU tree changed")
    require(not any(enabled(result_nodes, path) for path, node in result_nodes.items()
                    if any(name.startswith("apple,t6050-nvme") for name in compatible(node))),
            "an SSD controller is still enabled")
    require(not any("apple,thunderbolt-drom" in props for props in after.values()), "DROM left in the tree")
    report = {
        "schema": "ilinux-j716c-desktop-dt-v8",
        "reference_sha256": hashlib.sha256(source).hexdigest(),
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "changed_nodes": len(changed), "drom_properties_removed": len(removed),
        "disabled": sorted(V8_DISABLED), "handoff_requests": {},
        "cpu_nodes": sum(1 for p in after if p.startswith("/cpus/cpu@")),
        "native_tested": False,
    }
    return data, report


# ---- kit v9: v8's tree, plus SMC power readings, the keyboard light and HDMI ----
#
# Power readings. The community tree reads three SMC power keys (PSTR, PHPC, PDTR). macOS on this
# Mac lists 81 "P" keys of type flt, read once each with benchmarks/src/smcread.c -L P. v9 adds the
# other 76 as hwmon power channels, so a Linux session can see which rail carries the power that
# Linux draws beyond macOS. Two keys are left out because their values are limits, not readings
# (PHPB read 200 W and PZT0 343 W at idle). The driver skips any key it cannot read. Only PMVR
# has a known meaning: the community's J716s tree labels it.
V9_HWMON = SOC + "/smc@28c600000/hwmon"
V9_COMMUNITY_POWER_KEYS = ("PSTR", "PHPC", "PDTR")
V9_POWER_KEYS = (
    "P3F2", "P5SR", "PCMC", "PD3C", "PDBC", "PDBR", "PFLR", "PH0R", "PH1R", "PHCR", "PHDR", "PHP1",
    "PHP2", "PHPM", "PHPS", "PIDR", "PINC", "PMVR", "PN00", "PP0b", "PP1b", "PP1l", "PP2b", "PP2l",
    "PP4b", "PP5l", "PP7l", "PP8l", "PP9b", "PP9l", "PPBR", "PPMC", "PPSC", "PPSM", "PPal", "PPbb",
    "PPdb", "PPdl", "PPeb", "PPkl", "PR0b", "PR1b", "PR2b", "PR3b", "PR3l", "PR4b", "PR7b", "PR8l",
    "PR9b", "PR9l", "PRal", "PRbb", "PReb", "PS0b", "PS1b", "PS2b", "PS3b", "PS4b", "PS7b", "PS7l",
    "PS9b", "PS9l", "PSVR", "PSal", "PSbb", "PSbl", "PSdb", "PSdl", "PTHS", "PW3C", "PZC0", "PZC1",
    "PZCB", "PZCU", "PZD1", "Pb0f",
)
V9_POWER_LABELS = {"PMVR": "3.8 V Rail Power"}
# Keyboard light. On macOS this Mac's I/O registry has kbd-backlight@0 under pwm0@5040000, the
# FPWM controller at 0x505040000, with default-hz 25000. Every other MacBook tree in the same
# kernel package, the 14-inch M5 Max (J714c) included, drives its keyboard light from channel 0
# of that controller at a 40000 ns period through pwm-leds. The J716c tree leaves the controller
# disabled and has no LED node, so v9 enables the controller and adds the node those trees use.
# The controller's power domain (fpwm0) is already enabled in the J716c tree.
V9_PWM = SOC + "/pwm@505040000"
V9_PWM_DOMAIN = SOC + "/power-management@280900000/power-controller@2a8"
V9_LED_PERIOD_NS = 40000
V9_LED_COLOR_WHITE = 0  # LED_COLOR_ID_WHITE
# HDMI. macOS on this Mac drives the HDMI port from the fourth Type-C PHY block (ATC3, at
# 0x38b000000), which the 16-inch's three USB-C ports leave free, in DisplayPort mode: its
# atc3-dpphy node names the DP-to-HDMI converter's GPIO node (dp2hdmi-gpio0) and sits at output 3
# of the display crossbar. That GPIO node takes the converter's hotplug from aop-gpio0 pin 14
# (Linux: pinctrl@290824000) and its two power enables from SMC output commands that are entries
# 1 (hdmi_pwr_en) and 0 (dp2hdmi_pwr_en) of the J716c tree's own apple,smc-pcio-gpio table.
# Every M1-M4 MacBook Pro tree in the same kernel package drives HDMI the same way: the external
# display engine with the Type-C routes also takes the HDMI port's DP PHY first (dp-phy), that
# port's crossbar (dp-xbar, mux-index), connector type HDMI-A and apple,dptx-phy 3, and lends its
# pipeline to a Type-C display while HDMI is idle. The T6050 K-series trees describe that PHY
# (apple,t6050-dp-phy, six banks, three power domains) and those GPIOs for this SoC.
V9_HDMI_DCP = SOC + "/dcp@2b2e00000"
V9_HDMI_PHY = SOC + "/phy@38b000000"
V9_HDMI_XBAR = SOC + "/mux@38b24c000"
V9_HDMI_HPD_PINCTRL, V9_HDMI_HPD_PIN = SOC + "/pinctrl@290824000", 14
V9_SMC_GPIO = SOC + "/smc@28c600000/gpio"
# Entry -> (word, word) of apple,output-commands: what macOS's dp2hdmi-gpio0 functions write.
V9_HDMI_POWER = {"dp2hdmi-pwren-gpios": (0, (0x001A0000, 0)), "hdmi-pwren-gpios": (1, (0x000F0000, 0x00800000))}
V9_HDMI_PHY_BANKS = ("core", "reset", "fabric", "axi2af", "lioa", "common-cfg")
V9_HDMI_PHY_DOMAINS = ("usb-aon", "common", "wrapper")
V9_HDMI_DPTX_PHY = 3  # display crossbar output of ATC3, as macOS's atc3-dpphy and the K-series trees say


def u32(value):
    return struct.pack(">I", value)


def string(value):
    return value.encode("ascii") + b"\0"


def cells(value):
    return list(struct.unpack(">%dI" % (len(value) // 4), value))


def v9_hdmi(nodes, handle):
    """Give the first external display engine the HDMI port (see V9_HDMI_*). `handle` is the new
    phandle for ATC3's crossbar. Returns the report entry."""
    dcp, phy, xbar = nodes[V9_HDMI_DCP], nodes[V9_HDMI_PHY], nodes[V9_HDMI_XBAR]
    pinctrl, smc = nodes[V9_HDMI_HPD_PINCTRL], nodes[V9_SMC_GPIO]
    require(compatible(dcp) == ["apple,t6050-dcpext", "apple,dcpext"] and enabled(nodes, V9_HDMI_DCP)
            and fdt.text(dcp.props.get("apple,connector-type", b"\0")) == ["USB-C"]
            and dcp.props.get("apple,dcp-index") == u32(1)
            and fdt.text(dcp.props.get("phy-names", b"\0")) == ["typec0", "typec1", "typec2"]
            and "dp-xbar" not in fdt.text(dcp.props.get("mux-control-names", b"\0"))
            and not any(name in dcp.props for name in ("apple,dptx-phy", "mux-index", *V9_HDMI_POWER, "hdmi-hpd-gpios")),
            "unexpected first external display engine")
    require(compatible(phy) == ["apple,t6050-combo-phy"] and phy.props.get("status") == DISABLED
            and phy.props.get("apple,port-index") == u32(3) and "phandle" in phy.props
            and all(name in phy.props for name in ("apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes")),
            "unexpected ATC3 PHY")
    banks, regs = fdt.text(phy.props["reg-names"]), phy.props["reg"]
    domains, domain_cells = fdt.text(phy.props["power-domain-names"]), cells(phy.props["power-domains"])
    require(len(regs) == 16 * len(banks) and all(name in banks for name in V9_HDMI_PHY_BANKS)
            and domains[:3] == list(V9_HDMI_PHY_DOMAINS) and len(domain_cells) == len(domains), "unexpected ATC3 PHY banks")
    require(compatible(xbar)[:1] == ["apple,t6050-display-crossbar"] and xbar.props.get("status") == DISABLED
            and "phandle" not in xbar.props and xbar.props.get("#mux-control-cells") == u32(1), "unexpected ATC3 crossbar")
    require(enabled(nodes, V9_HDMI_HPD_PINCTRL) and pinctrl.props.get("#gpio-cells") == u32(2) and "phandle" in pinctrl.props
            and enabled(nodes, V9_SMC_GPIO) and compatible(smc) == ["apple,smc-pcio-gpio"]
            and smc.props.get("#gpio-cells") == u32(2) and "phandle" in smc.props, "unexpected HDMI GPIO controllers")
    commands = cells(smc.props["apple,output-commands"])
    for name, (entry, words) in V9_HDMI_POWER.items():
        require(tuple(commands[2 * entry:2 * entry + 2]) == words, "SMC output command differs from macOS's: " + name)

    # ATC3 as a DisplayPort-only PHY: its DP banks and domains, no USB side.
    keep = [i for i, name in enumerate(banks) if name in V9_HDMI_PHY_BANKS]
    phy.props["compatible"] = string("apple,t6050-dp-phy")
    phy.props["reg"] = b"".join(regs[16 * i:16 * i + 16] for i in keep)
    phy.props["reg-names"] = b"".join(string(banks[i]) for i in keep)
    phy.props["#phy-cells"] = u32(0)
    for name in ("apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes"):
        del phy.props[name]
    phy.props["power-domains"] = struct.pack(">3I", *domain_cells[:3])
    phy.props["power-domain-names"] = b"".join(string(name) for name in V9_HDMI_PHY_DOMAINS)
    # On, as the tree's other display PHYs and crossbars are: the engine waits for both.
    phy.props["status"] = b"okay\0"
    xbar.props["status"] = b"okay\0"
    xbar.props["phandle"] = u32(handle)
    # The engine: the fixed HDMI output first, its Type-C routes after it.
    dcp.props["apple,connector-type"] = string("HDMI-A")
    dcp.props["phys"] = phy.props["phandle"] + dcp.props["phys"]
    dcp.props["phy-names"] = string("dp-phy") + dcp.props["phy-names"]
    dcp.props["mux-controls"] = struct.pack(">2I", handle, 0) + dcp.props["mux-controls"]
    dcp.props["mux-control-names"] = string("dp-xbar") + dcp.props["mux-control-names"]
    dcp.props["mux-index"] = u32(0)  # this engine's crossbar input, as its Type-C routes use (apple,typec-mux-indices)
    dcp.props["apple,dptx-phy"] = u32(V9_HDMI_DPTX_PHY)
    dcp.props["hdmi-hpd-gpios"] = pinctrl.props["phandle"] + struct.pack(">2I", V9_HDMI_HPD_PIN, 0)
    for name, (entry, _) in sorted(V9_HDMI_POWER.items(), key=lambda item: item[1][0], reverse=True):
        dcp.props[name] = smc.props["phandle"] + struct.pack(">2I", entry, 0)
    return {"engine": V9_HDMI_DCP, "phy": V9_HDMI_PHY, "crossbar": V9_HDMI_XBAR, "dptx_phy": V9_HDMI_DPTX_PHY,
            "hotplug": [V9_HDMI_HPD_PINCTRL, V9_HDMI_HPD_PIN],
            "power_commands": {name: entry for name, (entry, _) in V9_HDMI_POWER.items()}}


def transform_v9(source, hdmi=True):
    """(tree, report): transform_v8's tree with the power channels and keyboard light added, and with
    hdmi (kit v9) the HDMI wiring. v9.1 (hdmi=False) keeps v8's display setup: on the Mac, v9's HDMI
    wiring left the display driver unbound and no USB device enumerated (M1 result, December 3;
    native/boot/26b131-v9-ssd-m1-2026-12-03-result.md). v8 started both with the same kernel and
    Stage 2, and every community T6050 tree keeps ATC3 a disabled combo PHY."""
    v8_data, v8_report = transform_v8(source)
    root, reservations, boot = fdt.parse(v8_data)
    nodes = dict(fdt.walk(root))
    before = {path: dict(node.props) for path, node in nodes.items()}

    hwmon = nodes[V9_HWMON]
    require(compatible(hwmon) == ["apple,smc-hwmon"] and enabled(nodes, V9_HWMON), "unexpected SMC hwmon node")
    present = {fdt.text(nodes[path].props["apple,key-id"])[0]
               for path in nodes if path.startswith(V9_HWMON + "/power-")}
    require(present == set(V9_COMMUNITY_POWER_KEYS), "the tree's SMC power channels changed")
    require(len(set(V9_POWER_KEYS)) == len(V9_POWER_KEYS) == 76 and not present & set(V9_POWER_KEYS)
            and all(len(key) == 4 and key.isascii() and key.isalnum() and key[0] == "P" for key in V9_POWER_KEYS),
            "bad power key list")
    for key in V9_POWER_KEYS:
        label = V9_POWER_LABELS.get(key, "SMC " + key)
        require(len(label) < 32, "label too long for the driver: " + label)
        hwmon.children.append(fdt.Node("power-" + key, {"apple,key-id": string(key), "label": string(label)}))

    pwm = nodes[V9_PWM]
    domain = nodes[V9_PWM_DOMAIN]
    require(compatible(pwm) == ["apple,t6050-fpwm", "apple,s5l-fpwm"] and pwm.props.get("status") == DISABLED
            and "phandle" not in pwm.props and pwm.props.get("#pwm-cells") == u32(2),
            "unexpected keyboard light controller")
    require(fdt.text(domain.props.get("label", b"\0")) == ["fpwm0"] and enabled(nodes, V9_PWM_DOMAIN)
            and pwm.props.get("power-domains") == domain.props.get("phandle"),
            "unexpected keyboard light power domain")
    require("/led-controller" not in nodes and not any(
        "pwm-leds" in compatible(node) or "pwms" in node.props for node in nodes.values()),
        "the tree already has a PWM LED")
    handles = [struct.unpack(">I", node.props["phandle"])[0] for node in nodes.values() if "phandle" in node.props]
    require(len(handles) == len(set(handles)), "duplicate phandles")
    handle = max(handles) + 1
    pwm.props["status"] = b"okay\0"
    pwm.props["phandle"] = u32(handle)
    led = fdt.Node("led-0", {
        "pwms": struct.pack(">3I", handle, 0, V9_LED_PERIOD_NS),
        "label": string("kbd_backlight"), "function": string("kbd_backlight"),
        "color": u32(V9_LED_COLOR_WHITE), "max-brightness": u32(255), "default-state": string("keep"),
    })
    root.children.append(fdt.Node("led-controller", {"compatible": string("pwm-leds")}, [led]))
    hdmi_report = v9_hdmi(nodes, handle + 1) if hdmi else None
    data = fdt.encode(root, reservations, boot)

    result, result_reservations, result_boot = fdt.parse(data)
    after = {path: dict(node.props) for path, node in fdt.walk(result)}
    added = [path for path in after if path not in before]
    require(list(before) == [path for path in after if path in before]
            and (result_reservations, result_boot) == (reservations, boot), "v8 node set or header changed")
    require(added == [V9_HWMON + "/power-" + key for key in V9_POWER_KEYS]
            + ["/led-controller", "/led-controller/led-0"], "unexpected nodes added")
    changed = [path for path in before if before[path] != after[path]]
    planned = [V9_PWM] + ([V9_HDMI_PHY, V9_HDMI_XBAR, V9_HDMI_DCP] if hdmi else [])
    require(sorted(changed) == sorted(planned), "a node outside the plan changed")
    old, new = dict(before[V9_PWM]), dict(after[V9_PWM])
    require(new.pop("status") == b"okay\0" and new.pop("phandle") == u32(handle) and old.pop("status") == DISABLED
            and old == new, "unexpected change at " + V9_PWM)
    if hdmi:
        check_v9_hdmi(before, after, handle)
    require(all(after[path] == before[path] for path in before if path in V8_DISABLED), "v8's disabled nodes changed")
    report = dict(v8_report)
    report.update({
        "schema": "ilinux-j716c-desktop-dt-v9" if hdmi else "ilinux-j716c-desktop-dt-v9.1",
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "v8_tree_sha256": v8_report["sha256"],
        "power_channels_added": len(V9_POWER_KEYS), "power_channels": len(V9_POWER_KEYS) + len(present),
        "keyboard_light": {"controller": V9_PWM, "channel": 0, "period_ns": V9_LED_PERIOD_NS,
                           "phandle": handle, "name": "kbd_backlight"},
        "hdmi": hdmi_report,
    })
    return data, report


def check_v9_hdmi(before, after, handle):
    """The HDMI wiring's own changes, and nothing else, at the three nodes it touches."""
    old, new = dict(before[V9_HDMI_XBAR]), dict(after[V9_HDMI_XBAR])
    require(new.pop("status") == b"okay\0" and new.pop("phandle") == u32(handle + 1) and old.pop("status") == DISABLED
            and old == new, "unexpected change at " + V9_HDMI_XBAR)
    old, new = dict(before[V9_HDMI_DCP]), dict(after[V9_HDMI_DCP])
    added = {"mux-index", "apple,dptx-phy", "hdmi-hpd-gpios", "hdmi-pwren-gpios", "dp2hdmi-pwren-gpios"}
    grown = {"phys": 4, "phy-names": len(b"dp-phy\0"), "mux-controls": 8, "mux-control-names": len(b"dp-xbar\0")}
    require(set(new) - set(old) == added and set(old) <= set(new)
            and all(new[k] == old[k] for k in old if k not in grown and k != "apple,connector-type")
            and all(new[k][grown[k]:] == old[k] for k in grown) and new["apple,connector-type"] == b"HDMI-A\0",
            "unexpected change at " + V9_HDMI_DCP)
    old, new = before[V9_HDMI_PHY], after[V9_HDMI_PHY]
    require(set(old) - set(new) == {"apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes"}
            and set(new) <= set(old) and new["compatible"] == b"apple,t6050-dp-phy\0" and new["status"] == b"okay\0"
            and all(new[k] == old[k] for k in ("#reset-cells", "apple,port-index", "phandle")),
            "unexpected change at " + V9_HDMI_PHY)


# ---- the SSD install kit and the installed system (native/storage/j716c-ssd-install-plan.md) ----
#
# v9's tree with the internal SSD's controller as the community tree has it: v8 added
# status = "disabled" to a node that has no status in that tree. Its mailbox and SART are
# enabled in both. Nothing else differs from v9.
V9_SSD = SOC + "/nvme@45dcc0000"


def transform_v9_ssd(source, hdmi=True):
    """(tree, report): transform_v9's tree (v9.1's with hdmi=False) with the SSD controller turned on."""
    v9_data, v9_report = transform_v9(source, hdmi)
    reference = dict(fdt.walk(fdt.parse(source)[0]))[V9_SSD].props
    root, reservations, boot = fdt.parse(v9_data)
    nodes = dict(fdt.walk(root))
    before = {path: dict(node.props) for path, node in nodes.items()}
    nvme = nodes[V9_SSD]
    require(compatible(nvme)[:1] == ["apple,t6050-nvme-ans2"] and nvme.props.get("status") == DISABLED
            and "status" not in reference, "unexpected SSD controller")
    del nvme.props["status"]
    data = fdt.encode(root, reservations, boot)

    result, result_reservations, result_boot = fdt.parse(data)
    after = {path: dict(node.props) for path, node in fdt.walk(result)}
    require(list(after) == list(before) and (result_reservations, result_boot) == (reservations, boot),
            "node set or header changed")
    changed = [path for path in before if before[path] != after[path]]
    require(changed == [V9_SSD] and after[V9_SSD] == dict(reference), "a node outside the plan changed")
    require(enabled(dict(fdt.walk(result)), V9_SSD), "the SSD controller is still off")
    report = dict(v9_report)
    report.update({"schema": "ilinux-j716c-desktop-dt-v9-ssd" if hdmi else "ilinux-j716c-desktop-dt-v9.1-ssd",
                   "bytes": len(data),
                   "sha256": hashlib.sha256(data).hexdigest(), "v9_tree_sha256": v9_report["sha256"],
                   "ssd_controller": V9_SSD})
    return data, report


def transform_v92_ssd(source, variant):
    """(tree, report): v9.1's SSD tree with a v9.2 variant added, by the same code the v9.2 update
    runs on the Mac (tools/usb1-omarchy/ssd/update-v9.2/make_tree.py), so kits and updates agree."""
    v91_data, v91_report = transform_v9_ssd(source, hdmi=False)
    maker = load("usb1_omarchy_v92_tree", "tools/usb1-omarchy/ssd/update-v9.2/make_tree.py")
    data = maker.made(fdt, v91_data, variant)
    report = dict(v91_report)
    report.update({"schema": "ilinux-j716c-desktop-dt-v9.2-ssd", "variant": variant, "bytes": len(data),
                   "sha256": hashlib.sha256(data).hexdigest(), "v91_tree_sha256": v91_report["sha256"],
                   "v9.2": maker.make(fdt, v91_data, variant)[1]})
    return data, report


def prepare(output, graphics="accelerated"):
    output = output.resolve()
    require(output.parent == ROOT / "build" and not output.exists(), "choose a new directory directly under build/")
    source = REFERENCE.read_bytes()
    require(hashlib.sha256(source).hexdigest() == REFERENCE_SHA256, "pinned reference tree changed")
    data, report = transform(source, graphics)
    output.mkdir(mode=0o700)
    with (output / "t6050-j716c-desktop.PRIVATE.dtb").open("xb") as stream:
        stream.write(data)
    (output / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("output", type=Path, help="new directory under build/")
    cli.add_argument("--graphics", choices=sorted(GRAPHICS), default="accelerated")
    try:
        options = cli.parse_args()
        print(json.dumps(prepare(options.output, options.graphics), indent=2))
    except (ValueError, OSError, KeyError, struct.error) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1)
