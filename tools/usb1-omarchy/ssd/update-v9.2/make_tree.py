#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make a v9.2 device tree from the v9.1 tree installed on the EFI partition.

  python3 -I -B make_tree.py FDT_READ V91_TREE OUT VARIANT

FDT_READ is virtualization/jobs/096-j716c-community-kernel/fdt_read.py, the reader and writer the
trees were built with. VARIANT names what v9.2 adds to v9.1's tree:

  sd    the SD card reader: a Genesys Logic GL9755 on port 1 of the PCIe controller that also
        carries Wi-Fi. No community T6050 tree describes that port. The values below come from
        macOS's device tree on this Mac (IODeviceTree) and are the same on every J716c.
  hdmi  the HDMI port, as kit v9 wired it, with the one fix the December 5 logs pointed to: the
        HDMI port's PHY gets its whole core register bank (see add_hdmi).
  all   both.

Every other byte comes from the installed tree, which must be v9.1's, byte for byte. Each result
is pinned. The trees themselves stay private, because the community tree carries another unit's
data. tools/usb1-omarchy/desktop_dt.py builds the same trees for future kits through make().
"""
import hashlib
import importlib.util
from pathlib import Path
import struct
import sys

V91_TREE_SHA256 = "b138bbd6741a481a63c1c8275e82118d583ec35489ff78787e0f08b4335a6805"
RESULTS = {
    "sd": "7bb6ab47cdff5145d25eff643a85f8302f44a4133de63efebd5c24c084c97692",
    "hdmi": "c9ac956fc4b081294fdc497a3357855c2dfd578c262393a4c1a001a4d6f05647",
    "all": "ede481089e744e9d63508285402ec8debe148cbdb3e63da4895eaf0bfe3c5938",
}

SOC = "/soc@200000000"
RC = "/pcie@1cb0000000"  # macOS: apcie0 (apcie,t6050)
PORT0, PORT1 = RC + "/pci@0,0", RC + "/pci@1,0"
DART1 = SOC + "/iommu@411000000"  # macOS: dart-apcie1; the community tree has it, disabled
PINCTRL_AP = SOC + "/pinctrl@29c000000"  # macOS's AP GPIO, which has port 0's PERST# too
SMC_GPIO = SOC + "/smc@28c600000/gpio"

# What macOS's device tree says about apcie0's port 1 and the reader on it:
#   - apcie0's register groups repeat per port. Port N's own block sits at 0x2_1N02_8000 (0x8000),
#     its PHY at 0x2_1701_0000 + 0x4000 * N and its interrupt bridge at 0x2_1N02_4000. Linux
#     addresses add 0x2_0000_0000, as port 0's in the tree do.
#   - apcie0's interrupts are 0x5f3, 0x5fb, 0x603 and 0x60b, one per port.
#   - pci-bridge1 (apcie-port 1): function-perst is AP GPIO pin 0x51 (port 0's is 0x50).
#   - pcie-sdreader: pci17a0,9755, class 080501, card-detect-polarity 1, write-protect-polarity 1,
#     and function-sd_pwr_en, an SMC "pcIO" output command with words 0x00190000 and 0.
#   - dart-apcie1 (mapper-apcie1): stream ID 1 for the reader.
EXPECTED_RC_REGS = (("config", 0x1CB0000000, 0x10000000), ("rc", 0x414000000, 0x4000),
                    ("port0", 0x410028000, 0x8000), ("phy0", 0x417010000, 0x4000),
                    ("intr2axi0", 0x410024000, 0x4000))
PORT1_REGS = (("port1", 0x411028000, 0x8000), ("phy1", 0x417014000, 0x4000),
              ("intr2axi1", 0x411024000, 0x4000))
PORT0_IRQ, PORT1_IRQ = 0x5F3, 0x5FB
PORT0_PERST, PORT1_PERST = 0x50, 0x51
SD_BUS, SD_STREAM = 2, 1
SMC_COMMANDS = ((0x001A0000, 0), (0x000F0000, 0x00800000), (0x011C0000, 0x00010000))  # dp2hdmi, hdmi, other
SD_POWER = (0x00190000, 0)
GPIO_ACTIVE_LOW = 1
AIC_IRQ, IRQ_LEVEL_HIGH = 0, 4

# HDMI. macOS drives the HDMI port from the fourth Type-C PHY block (ATC3), in DisplayPort mode,
# through a DP-to-HDMI converter: atc3-dpphy names dp2hdmi-gpio0 (hot-plug on AOP GPIO pin 14,
# power from SMC output commands 0 and 1 of the table above) and the port's crossbar, and macOS's
# display crossbar can feed it from any external display engine. Kit v9 gave it to the first
# engine, as every M1-M4 MacBook Pro tree in the same kernel package does: the HDMI port's PHY and
# crossbar first, its Type-C routes after them ("hybrid" in the display driver). The December 5
# logs show why that failed: the PHY driver refused the PHY with -EINVAL ("probe ... failed with
# error -22"), the engine then waited for it, and the USB-C port controllers waited for the engine.
# The driver requires a fixed DP PHY's "core" bank to span at least 0x2c400 bytes (a combo PHY's,
# 0x2c000), and kit v9 kept the combo PHY's 0x2c000. macOS's atc-phy3 has core registers up to
# 0x2d000, so 0x2c400 is real hardware. Everything else kit v9 wrote matches what the display and
# PHY drivers read, and Aura b19 fills a DP PHY's nine tables from macOS's atc-phy3 at boot.
HDMI_DCP = SOC + "/dcp@2b2e00000"
HDMI_PHY = SOC + "/phy@38b000000"
HDMI_XBAR = SOC + "/mux@38b24c000"
HDMI_HPD_PINCTRL, HDMI_HPD_PIN = SOC + "/pinctrl@290824000", 14
HDMI_POWER = (("hdmi-pwren-gpios", 1), ("dp2hdmi-pwren-gpios", 0))  # entries of the SMC output table
HDMI_PHY_BANKS = ("core", "reset", "fabric", "axi2af", "lioa", "common-cfg")
HDMI_PHY_DOMAINS = ("usb-aon", "common", "wrapper")
HDMI_CORE = (0x38B000000, 0x2C000, 0x2C400)  # address, the combo PHY's size, a fixed DP PHY's
HDMI_DPTX_PHY = 3  # the display crossbar output of ATC3


def load_fdt(path):
    spec = importlib.util.spec_from_file_location("ilinux_update_fdt", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def u32s(*values):
    return struct.pack(">%dI" % len(values), *values)


def cells(value):
    return struct.unpack(">%dI" % (len(value) // 4), value)


def strings(*names):
    return b"".join(name.encode("ascii") + b"\0" for name in names)


def reg64(address, size):
    return u32s(address >> 32, address & 0xFFFFFFFF, size >> 32, size & 0xFFFFFFFF)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(fdt, node, name):
    return fdt.text(node.props[name]) if name in node.props else None


def add_sd(fdt, root, nodes, handles):
    """Port 1 of the Wi-Fi's PCIe controller, its IOMMU and the reader on it (see above)."""
    rc, port0, dart1 = nodes[RC], nodes[PORT0], nodes[DART1]
    pinctrl, smc = nodes[PINCTRL_AP], nodes[SMC_GPIO]
    require(text(fdt, rc, "compatible")[:1] == ["apple,t6050-pcie"], "unexpected PCIe controller")
    require(rc.props["reg"] == b"".join(reg64(a, s) for _, a, s in EXPECTED_RC_REGS)
            and text(fdt, rc, "reg-names") == [n for n, _, _ in EXPECTED_RC_REGS],
            "the PCIe controller's registers differ from v9.1's")
    require(rc.props["interrupts"] == u32s(AIC_IRQ, 0, PORT0_IRQ, IRQ_LEVEL_HIGH)
            and text(fdt, rc, "interrupt-names") == ["port0"], "the PCIe controller's interrupts differ")
    require(cells(rc.props["bus-range"]) == (0, 4) and [c.name for c in rc.children] == ["pci@0,0"],
            "the PCIe controller already has other ports")
    dart0_handle = cells(rc.props["iommu-map"])[1]
    require(cells(rc.props["iommu-map"]) == (0x100, dart0_handle, 1, 3), "unexpected PCIe IOMMU map")
    require(port0.props.get("reset-gpios") == pinctrl.props["phandle"] + u32s(PORT0_PERST, GPIO_ACTIVE_LOW)
            and cells(port0.props["bus-range"]) == (1, 1), "unexpected Wi-Fi port")
    require(text(fdt, dart1, "compatible") == ["apple,t6050-dart", "apple,t8110-dart"]
            and dart1.props["reg"] == reg64(0x411000000, 0x20000)
            and dart1.props["interrupts"] == u32s(AIC_IRQ, 0, 0x5FC, IRQ_LEVEL_HIGH)
            and text(fdt, dart1, "status") == ["disabled"] and "phandle" in dart1.props
            and "apple,gapf-slice" not in dart1.props, "unexpected IOMMU for port 1")
    commands = cells(smc.props["apple,output-commands"])
    require(text(fdt, smc, "compatible") == ["apple,smc-pcio-gpio"]
            and commands == tuple(word for pair in SMC_COMMANDS for word in pair),
            "unexpected SMC output commands")

    # The SD reader's power: a fourth SMC output line, as macOS's function-sd_pwr_en writes.
    power_line = len(SMC_COMMANDS)
    smc.props["apple,output-commands"] += u32s(*SD_POWER)
    # Port 1's IOMMU, on. It keeps no GAPF slice, as the community tree has it.
    dart1.props["status"] = b"okay\0"
    dart1_handle = cells(dart1.props["phandle"])[0]
    # The controller: port 1's registers, interrupt and stream mapping after port 0's.
    rc.props["reg"] += b"".join(reg64(a, s) for _, a, s in PORT1_REGS)
    rc.props["reg-names"] += strings(*(n for n, _, _ in PORT1_REGS))
    rc.props["interrupts"] += u32s(AIC_IRQ, 0, PORT1_IRQ, IRQ_LEVEL_HIGH)
    rc.props["interrupt-names"] += strings("port1")
    rc.props["iommu-map"] += u32s(SD_BUS << 8, dart1_handle, SD_STREAM, 1)
    # The port, shaped like port 0 without its boot-loader and sleep properties.
    port1_handle = handles()
    port1 = fdt.Node("pci@1,0")
    port1.props = {
        "device_type": b"pci\0",
        "reg": u32s(1 << 11, 0, 0, 0, 0),
        "bus-range": u32s(SD_BUS, SD_BUS),
        "reset-gpios": pinctrl.props["phandle"] + u32s(PORT1_PERST, GPIO_ACTIVE_LOW),
        "pwren-gpios": smc.props["phandle"] + u32s(power_line, 0),
        "#address-cells": u32s(3),
        "#size-cells": u32s(2),
        "ranges": b"",
        "interrupt-controller": b"",
        "#interrupt-cells": u32s(1),
        "interrupt-map-mask": u32s(0, 0, 0, 7),
        "interrupt-map": b"".join(u32s(0, 0, 0, pin + 1, port1_handle, 0, 0, 0, pin) for pin in range(4)),
        "phandle": u32s(port1_handle),
    }
    reader = fdt.Node("mmc@0,0")
    reader.props = {
        "compatible": b"pci17a0,9755\0",
        "reg": u32s(SD_BUS << 16, 0, 0, 0, 0),
        "cd-inverted": b"",  # macOS: card-detect-polarity 1
        "wp-inverted": b"",  # macOS: write-protect-polarity 1
    }
    port1.children.append(reader)
    rc.children.insert(rc.children.index(port0) + 1, port1)
    return {"port": PORT1, "iommu": DART1, "reader": PORT1 + "/mmc@0,0", "power_line": power_line,
            "perst_pin": PORT1_PERST}


def add_hdmi(fdt, root, nodes, handles):
    """The HDMI port on the first external display engine (see HDMI_* above)."""
    dcp, phy, xbar = nodes[HDMI_DCP], nodes[HDMI_PHY], nodes[HDMI_XBAR]
    pinctrl, smc = nodes[HDMI_HPD_PINCTRL], nodes[SMC_GPIO]
    names = text(fdt, dcp, "mux-control-names") or []
    require(text(fdt, dcp, "compatible") == ["apple,t6050-dcpext", "apple,dcpext"] 
            and text(fdt, dcp, "status") in (None, ["okay"]) and text(fdt, dcp, "apple,connector-type") == ["USB-C"]
            and dcp.props.get("apple,dcp-index") == u32s(1)
            and text(fdt, dcp, "phy-names") == ["typec0", "typec1", "typec2"] and "dp-xbar" not in names
            and not any(name in dcp.props for name in ("apple,dptx-phy", "mux-index", "hdmi-hpd-gpios",
                                                       *(n for n, _ in HDMI_POWER))),
            "unexpected first external display engine")
    require(text(fdt, phy, "compatible") == ["apple,t6050-combo-phy"] and text(fdt, phy, "status") == ["disabled"]
            and phy.props.get("apple,port-index") == u32s(3) and "phandle" in phy.props
            and all(n in phy.props for n in ("apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes")),
            "unexpected HDMI port PHY")
    banks, regs = text(fdt, phy, "reg-names"), cells(phy.props["reg"])
    domains, domain_cells = text(fdt, phy, "power-domain-names"), cells(phy.props["power-domains"])
    require(len(regs) == 4 * len(banks) and all(b in banks for b in HDMI_PHY_BANKS) and banks[0] == "core"
            and regs[:4] == (HDMI_CORE[0] >> 32, HDMI_CORE[0] & 0xFFFFFFFF, 0, HDMI_CORE[1])
            and tuple(domains[:3]) == HDMI_PHY_DOMAINS and len(domain_cells) == len(domains),
            "unexpected HDMI port PHY banks")
    require(text(fdt, xbar, "compatible")[:1] == ["apple,t6050-display-crossbar"]
            and text(fdt, xbar, "status") == ["disabled"] and "phandle" not in xbar.props
            and xbar.props.get("#mux-control-cells") == u32s(1), "unexpected HDMI port crossbar")
    require(text(fdt, pinctrl, "status") in (None, ["okay"]) and pinctrl.props.get("#gpio-cells") == u32s(2)
            and "phandle" in pinctrl.props and smc.props.get("#gpio-cells") == u32s(2)
            and cells(smc.props["apple,output-commands"])[:4] == SMC_COMMANDS[0] + SMC_COMMANDS[1],
            "unexpected HDMI hot-plug or power controllers")

    # The PHY as a fixed DisplayPort PHY: its DP banks, the whole core bank, three domains, no USB side.
    keep = [i for i, name in enumerate(banks) if name in HDMI_PHY_BANKS]
    phy.props["compatible"] = strings("apple,t6050-dp-phy")
    phy.props["reg"] = b"".join(u32s(*regs[4 * i:4 * i + 4]) for i in keep).replace(
        reg64(HDMI_CORE[0], HDMI_CORE[1]), reg64(HDMI_CORE[0], HDMI_CORE[2]), 1)
    phy.props["reg-names"] = strings(*(banks[i] for i in keep))
    phy.props["#phy-cells"] = u32s(0)
    for name in ("apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes"):
        del phy.props[name]
    phy.props["power-domains"] = u32s(*domain_cells[:3])
    phy.props["power-domain-names"] = strings(*HDMI_PHY_DOMAINS)
    phy.props["status"] = b"okay\0"
    # The crossbar, on, with a handle for the engine.
    xbar_handle = handles()
    xbar.props["status"] = b"okay\0"
    xbar.props["phandle"] = u32s(xbar_handle)
    # The engine: the fixed HDMI output first, its Type-C routes after it.
    dcp.props["apple,connector-type"] = strings("HDMI-A")
    dcp.props["phys"] = phy.props["phandle"] + dcp.props["phys"]
    dcp.props["phy-names"] = strings("dp-phy") + dcp.props["phy-names"]
    dcp.props["mux-controls"] = u32s(xbar_handle, 0) + dcp.props["mux-controls"]
    dcp.props["mux-control-names"] = strings("dp-xbar") + dcp.props["mux-control-names"]
    dcp.props["mux-index"] = u32s(0)  # this engine's crossbar input, as its Type-C routes use
    dcp.props["apple,dptx-phy"] = u32s(HDMI_DPTX_PHY)
    dcp.props["hdmi-hpd-gpios"] = pinctrl.props["phandle"] + u32s(HDMI_HPD_PIN, 0)
    for name, entry in HDMI_POWER:
        dcp.props[name] = smc.props["phandle"] + u32s(entry, 0)
    return {"engine": HDMI_DCP, "phy": HDMI_PHY, "crossbar": HDMI_XBAR, "core_bytes": HDMI_CORE[2],
            "dptx_phy": HDMI_DPTX_PHY, "hotplug_pin": HDMI_HPD_PIN}


VARIANTS = {"sd": (add_sd,), "hdmi": (add_hdmi,), "all": (add_sd, add_hdmi)}


def make(fdt, data, variant):
    """(tree, report): VARIANT's v9.2 tree from v9.1's."""
    require(variant in VARIANTS, "unknown variant " + repr(variant))
    require(hashlib.sha256(data).hexdigest() == V91_TREE_SHA256, "the installed device tree is not v9.1's")
    root, reservations, boot = fdt.parse(data)
    nodes = dict(fdt.walk(root))
    top = max(cells(n.props["phandle"])[0] for n in nodes.values() if "phandle" in n.props)
    counter = iter(range(top + 1, top + 64))
    report = {"variant": variant}
    for patch in VARIANTS[variant]:
        report[patch.__name__[4:]] = patch(fdt, root, nodes, lambda: next(counter))
    return fdt.encode(root, reservations, boot), report


def made(fdt, data, variant):
    """VARIANT's tree, checked against its pin."""
    tree, _ = make(fdt, data, variant)
    require(hashlib.sha256(tree).hexdigest() == RESULTS[variant], f"the result is not v9.2's {variant} tree")
    return tree


def main(argv):
    if len(argv) != 4:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    fdt_read, source, out, variant = argv
    Path(out).write_bytes(made(load_fdt(fdt_read), Path(source).read_bytes(), variant))
    print(f"v9.2 {variant} device tree made: {RESULTS[variant]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
