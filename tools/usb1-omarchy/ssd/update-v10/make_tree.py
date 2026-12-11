#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make iLinux v10's J716c device tree on the Mac, from linux-aurora 7.3.0.aurora1-58's tree.

  python3 -I -B make_tree.py FDT_READ SOURCE OUT VARIANT

SOURCE is the kernel package's /usr/lib/modules/7.3.0-1-58-ARCH/dtbs/t6050-j716c.dtb, pinned below.
The tree is made on the Mac and never published: the packaged tree carries another unit's data.
The plan, with the reasons and sources, is native/boot/26b131-v10-catch-up-plan.md.

Every variant carries:
- kit v8's changes: the three populated Thunderbolt DROMs (another unit's data) out, the SMC clock
  off, and the nodes the boot loader hands over checked disabled. The SSD stays on: the system
  lives on it.
- kit v9's 76 SMC power channels. The keyboard light is upstream's now, and is only checked.
- HDMI as upstream's t6050-atc3-hdmi.dtsi describes it:
  - ATC3 is a fixed DisplayPort PHY with a 0x2d000-byte core bank;
  - the PHY and crossbar stay disabled for Aura b20 to enable when it hands over the engine;
  - the converter's hot-plug pin, AOP GPIO 14, is opened, and its two pcIO power lines named.
- USB-C displays the way the K boards and the J716s (aurora-silicon/linux#5491) take them:
  - each USB-C engine gets an empty typec-routes container;
  - the fixed routes go, with both their ends (the USB-C controllers' DisplayPort ports);
  - the boot loader writes the routes from the ADT.
- The SD card reader as aurora-silicon/linux#2291 describes it for J716c:
  - port 1 of the Wi-Fi's controller, with its PHY-shared bank;
  - PERST# pin 81 opened, SMC pcIO output 3 for power;
  - the reader's DART and its three power states on, with the GL9755 under the port.
- The four external display engines left to Aura b20, as in upstream's J716s and J714s trees:
  each engine, its mailbox and its two DARTs disabled, and the display subsystem's iommus only the
  internal display's stream. Aura enables each engine it hands over, writes its USB-C routes from
  the ADT and, for the HDMI engine (hot-plug pin, no typec-routes), enables the ATC3 PHY and
  crossbar. Engines the tree enables itself, the J716c's legacy pattern, Aura leaves alone: in the
  first v10 trial (December 11) that left the HDMI engine waiting for a PHY nobody enabled. In the
  second, with only the engines disabled, the display subsystem still listed their DARTs, and Aura
  refused the whole hand-off.

VARIANT picks HDMI's display engine (ADT dp-switch-ufp-endpoint, crossbar state 2*ufp+port):
  j716s  dcpext1, state 2, as on the 16-inch M5 Pro. The USB-C engines are dcpext0, 2 and 3.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys

SOURCE_SHA256 = "812fc0f71bb0a9f9b9604eef8dd7ea02325576eb55764dc9c1fa593be49b717e"  # linux-aurora 7.3.0.aurora1-58: t6050-j716c.dtb
SOC = "/soc@200000000"
DISABLED = b"disabled\0"
OKAY = b"okay\0"

# kit v8 (tools/usb1-omarchy/desktop_dt.py: V8_DROMS, V8_DISABLED, V8_LOADER_ENABLED), SSD kept on
DROMS = [1, 108, 108, 108]
DISABLE = {SOC + "/smc@28c600000/rtc": "apple,smc-rtc"}
LOADER_ENABLED = ("/soc@2300000000/gpu@2302600000", SOC + "/dcp@48ae00000", "/display-subsystem")
SSD = SOC + "/nvme@45dcc0000"

# kit v9 (desktop_dt.py: V9_HWMON, V9_COMMUNITY_POWER_KEYS, V9_POWER_KEYS, V9_POWER_LABELS)
HWMON = SOC + "/smc@28c600000/hwmon"
COMMUNITY_POWER_KEYS = ("PSTR", "PHPC", "PDTR")
POWER_KEYS = (
    "P3F2", "P5SR", "PCMC", "PD3C", "PDBC", "PDBR", "PFLR", "PH0R", "PH1R", "PHCR", "PHDR", "PHP1",
    "PHP2", "PHPM", "PHPS", "PIDR", "PINC", "PMVR", "PN00", "PP0b", "PP1b", "PP1l", "PP2b", "PP2l",
    "PP4b", "PP5l", "PP7l", "PP8l", "PP9b", "PP9l", "PPBR", "PPMC", "PPSC", "PPSM", "PPal", "PPbb",
    "PPdb", "PPdl", "PPeb", "PPkl", "PR0b", "PR1b", "PR2b", "PR3b", "PR3l", "PR4b", "PR7b", "PR8l",
    "PR9b", "PR9l", "PRal", "PRbb", "PReb", "PS0b", "PS1b", "PS2b", "PS3b", "PS4b", "PS7b", "PS7l",
    "PS9b", "PS9l", "PSVR", "PSal", "PSbb", "PSbl", "PSdb", "PSdl", "PTHS", "PW3C", "PZC0", "PZC1",
    "PZCB", "PZCU", "PZD1", "Pb0f",
)
POWER_LABELS = {"PMVR": "3.8 V Rail Power"}
KEYBOARD_PWM = SOC + "/pwm@505040000"

# Display engines by apple,dcp-index (1-4 are dcpext0-3; the ADT's dcpextN@ addresses agree)
ENGINES = {"dcpext0": SOC + "/dcp@2b2e00000", "dcpext1": SOC + "/dcp@392e00000",
           "dcpext2": SOC + "/dcp@302e00000", "dcpext3": SOC + "/dcp@306e00000"}
VARIANTS = {"j716s": ("dcpext1", 2)}
STATIC_ROUTE_PROPS = ("apple,typec-dptx-phys", "apple,typec-mux-indices", "phys", "phy-names", "mux-controls",
                      "mux-control-names", "apple,dptx-die")
PD_PORTS = (SOC + "/spmi@28a188000/usb-pd@a/connector/ports", SOC + "/spmi@28a188000/usb-pd@c/connector/ports",
            SOC + "/spmi@28a1a8000/usb-pd@c/connector/ports")

# HDMI (t6050-atc3-hdmi.dtsi; this Mac's ADT: atc3-dpphy port type 6, DPTX target 3; dp2hdmi-gpio0)
ATC3_PHY = SOC + "/phy@38b000000"
ATC3_XBAR = SOC + "/mux@38b24c000"
USB_DRD3 = SOC + "/usb@38a280000"
HDMI_BANKS = (("core", 0x38B000000, 0x2D000), ("reset", 0x38B200000, 0x4000), ("fabric", 0x38B244000, 0x4000),
              ("axi2af", 0x388000000, 0x8000), ("lioa", 0x388020000, 0x4000), ("common-cfg", 0x38B250000, 0x4000))
HDMI_DOMAINS = ("usb-aon", "common", "wrapper")
PINCTRL_AOP = SOC + "/pinctrl@290824000"
AOP_RESERVED = ([0, 77, 78, 1, 80, 1, 82, 3], [0, 14, 15, 62, 78, 1, 80, 1, 82, 3])  # before, after
HPD_PIN, HDMI_PWREN_LINE, DP2HDMI_PWREN_LINE, DPTX_PHY = 14, 1, 0, 3
SMC_PCIO = SOC + "/smc@28c600000/gpio"
PCIO_COMMANDS = [0x001A0000, 0x0, 0x000F0000, 0x00800000, 0x011C0000, 0x00010000]

# SD card reader (aurora-silicon/linux#2291 for J716c)
PCIE0 = "/pcie@1cb0000000"
PCIE0_NEW_REGS = (("port1", 0x411028000, 0x8000), ("phy1", 0x417014000, 0x4000), ("intr2axi1", 0x411024000, 0x4000),
                  ("phy-shared", 0x417020000, 0x4000))
PORT1_IRQ = 1531
DART_APCIE1 = SOC + "/iommu@411000000"
PINCTRL_AP = SOC + "/pinctrl@29c000000"
AP_RESERVED = ([0, 80, 81, 25, 108, 26, 135, 1, 140, 81], [0, 80, 82, 24, 108, 26, 135, 1, 140, 81])
PERST_PIN, SD_PWREN_LINE, SD_BUS = 81, 3, 2
SD_POWER = (0x00190000, 0x0)
POWER_STATES = {"fab6-soc": SOC + "/power-management@280900000/power-controller@138",
                "apcie-gp": SOC + "/power-management@280900000/power-controller@118",
                "apcie-sys-gp": SOC + "/power-management@280900000/power-controller@148"}

RESULTS = {  # variant -> sha256 of the made tree, from the pinned source
    "j716s": "e885adebf1f90e582e59ad07ec315e3e3cc618ad35d675d7fb607601ebd0f8c0",
}


class Error(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Error(message)


def u32s(*values):
    return struct.pack(">%dI" % len(values), *values)


def cells(value):
    return list(struct.unpack(">%dI" % (len(value) // 4), value)) if value is not None else None


def string(*values):
    return b"".join(v.encode("ascii") + b"\0" for v in values)


def load_fdt(path):
    spec = importlib.util.spec_from_file_location("fdt_read", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Tree:
    def __init__(self, fdt, data):
        self.fdt = fdt
        self.root, self.reservations, self.boot = fdt.parse(data)
        self.nodes = dict(fdt.walk(self.root))
        self.handles = [cells(n.props["phandle"])[0] for n in self.nodes.values() if "phandle" in n.props]
        require(len(self.handles) == len(set(self.handles)), "duplicate phandles")

    def text(self, path, name):
        value = self.nodes[path].props.get(name)
        return None if value is None else self.fdt.text(value)

    def compatible(self, path):
        return self.text(path, "compatible") or []

    def enabled(self, path):
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            here = "/".join(parts[:i]) or "/"
            if self.nodes[here].props.get("status", OKAY) not in (OKAY, b"ok\0"):
                return False
        return True

    def handle(self, path):
        node = self.nodes[path]
        if "phandle" not in node.props:
            new = max(self.handles) + 1
            self.handles.append(new)
            node.props["phandle"] = u32s(new)
        return cells(node.props["phandle"])[0]

    def add(self, parent, name, props, children=()):
        node = self.fdt.Node(name, props, list(children))
        self.nodes[parent].children.append(node)
        for path, child in self.fdt.walk(node, parent if parent != "/" else ""):
            self.nodes[path] = child
        return node

    def remove(self, path):
        parent, name = path.rsplit("/", 1)
        parent_node = self.nodes[parent or "/"]
        parent_node.children = [c for c in parent_node.children if c.name != name]
        for key in [p for p in self.nodes if p == path or p.startswith(path + "/")]:
            del self.nodes[key]

    def encode(self):
        return self.fdt.encode(self.root, self.reservations, self.boot)


def v8_and_power(tree):
    removed = sorted(len(node.props.pop("apple,thunderbolt-drom"))
                     for node in tree.nodes.values() if "apple,thunderbolt-drom" in node.props)
    require(removed == DROMS, "expected three populated Thunderbolt DROMs and one placeholder")
    for path, name in DISABLE.items():
        require(path in tree.nodes and tree.compatible(path)[:1] == [name] and tree.enabled(path),
                "unexpected node at " + path)
        tree.nodes[path].props["status"] = DISABLED
    for path in LOADER_ENABLED:
        require(tree.nodes[path].props.get("status") == DISABLED, "Stage 2 expects this node disabled: " + path)
    require(tree.compatible(SSD)[:1] == ["apple,t6050-nvme-ans2"] and tree.enabled(SSD), "the SSD controller is off")
    present = {tree.text(p, "apple,key-id")[0] for p in tree.nodes if p.startswith(HWMON + "/power-")}
    require(tree.compatible(HWMON) == ["apple,smc-hwmon"] and present == set(COMMUNITY_POWER_KEYS),
            "the tree's SMC power channels changed")
    for key in POWER_KEYS:
        tree.add(HWMON, "power-" + key, {"apple,key-id": string(key), "label": string(POWER_LABELS.get(key, "SMC " + key))})
    leds = tree.nodes.get("/led-controller")
    require(tree.enabled(KEYBOARD_PWM) and leds is not None and tree.compatible("/led-controller") == ["pwm-leds"]
            and any(tree.fdt.text(c.props.get("label", b"\0")) == ["kbd_backlight"] for c in leds.children),
            "the keyboard light is not upstream's")
    return {"drom_properties_removed": len(removed), "power_channels_added": len(POWER_KEYS)}


def usb_c_by_loader(tree, engine):
    path = ENGINES[engine]
    node = tree.nodes[path]
    require(tree.compatible(path)[:1] == ["apple,t6050-dcpext"] and tree.enabled(path), "unexpected engine " + engine)
    for name in STATIC_ROUTE_PROPS:
        node.props.pop(name, None)
    node.props["apple,connector-type"] = string("USB-C")
    routes = path + "/typec-routes"
    if routes in tree.nodes:
        tree.remove(routes)
    tree.add(path, "typec-routes", {"#address-cells": u32s(1), "#size-cells": u32s(0)})


def hdmi(tree, engine, state):
    phy = tree.nodes[ATC3_PHY]
    require(tree.compatible(ATC3_PHY) == ["apple,t6050-combo-phy"] and phy.props.get("status") == DISABLED
            and cells(phy.props.get("apple,port-index")) == [3], "unexpected ATC3 PHY")
    names = tree.text(ATC3_PHY, "reg-names")
    regs = cells(phy.props["reg"])
    banks = {name: (regs[4 * i] << 32 | regs[4 * i + 1], regs[4 * i + 2] << 32 | regs[4 * i + 3]) for i, name in enumerate(names)}
    for name, address, size in HDMI_BANKS:
        require(banks.get(name, (None, None))[0] == address, "ATC3 bank moved: " + name)
        require(banks[name][1] == (0x2C000 if name == "core" else size), "ATC3 bank size changed: " + name)
    domains, domain_names = cells(phy.props["power-domains"]), tree.text(ATC3_PHY, "power-domain-names")
    require(domain_names == list(HDMI_DOMAINS) + ["usb"], "unexpected ATC3 power domains")
    phy.props["compatible"] = string("apple,t6050-dp-phy")
    phy.props["reg"] = b"".join(u32s(a >> 32, a & 0xFFFFFFFF, s >> 32, s & 0xFFFFFFFF) for _, a, s in HDMI_BANKS)
    phy.props["reg-names"] = string(*(name for name, _, _ in HDMI_BANKS))
    phy.props["#phy-cells"] = u32s(0)
    for name in ("apple,guest-port-reserved", "mode-switch", "orientation-switch", "mboxes"):
        require(name in phy.props, "ATC3 lacks " + name)
        del phy.props[name]
    phy.props["power-domains"] = u32s(*domains[:3])
    phy.props["power-domain-names"] = string(*HDMI_DOMAINS)

    usb = tree.nodes[USB_DRD3]
    require(tree.compatible(USB_DRD3)[:1] == ["apple,t6050-dwc3"] and usb.props.get("status") == DISABLED,
            "unexpected ATC3 USB controller")
    for name in ("phys", "phy-names", "resets"):
        usb.props.pop(name, None)
    require(tree.compatible(ATC3_XBAR)[:1] == ["apple,t6050-display-crossbar"]
            and tree.nodes[ATC3_XBAR].props.get("status") == DISABLED, "unexpected ATC3 crossbar")

    aop = tree.nodes[PINCTRL_AOP]
    require(cells(aop.props.get("gpio-reserved-ranges")) == AOP_RESERVED[0], "AOP pins changed")
    aop.props["gpio-reserved-ranges"] = u32s(*AOP_RESERVED[1])
    require(cells(tree.nodes[SMC_PCIO].props.get("apple,output-commands"))[:6] == PCIO_COMMANDS,
            "the SMC pcIO outputs changed")

    path = ENGINES[engine]
    node = tree.nodes[path]
    require(tree.compatible(path)[:1] == ["apple,t6050-dcpext"] and tree.enabled(path), "unexpected HDMI engine")
    require(not any(name in node.props for name in ("hdmi-hpd-gpios", "mux-index", "apple,dptx-phy")),
            "the engine already drives HDMI")
    if engine == "dcpext0":  # the hybrid: its USB-C routes come from the loader after HDMI
        usb_c_by_loader(tree, engine)
        node.props["apple,dptx-die"] = u32s(0)
    else:
        require(path + "/typec-routes" not in tree.nodes and not any(
            name in node.props for name in STATIC_ROUTE_PROPS[:-1]), "dcpext1 has routes of its own")
    node.props.update({
        "apple,connector-type": string("HDMI-A"),
        "hdmi-hpd-gpios": u32s(tree.handle(PINCTRL_AOP), HPD_PIN, 0),
        "hdmi-pwren-gpios": u32s(tree.handle(SMC_PCIO), HDMI_PWREN_LINE, 0),
        "dp2hdmi-pwren-gpios": u32s(tree.handle(SMC_PCIO), DP2HDMI_PWREN_LINE, 0),
        "phys": u32s(tree.handle(ATC3_PHY)), "phy-names": string("dp-phy"),
        "mux-controls": u32s(tree.handle(ATC3_XBAR), 0), "mux-control-names": string("dp-xbar"),
        "mux-index": u32s(state), "apple,dptx-phy": u32s(DPTX_PHY),
    })


def usb_c(tree, hdmi_engine):
    for ports in PD_PORTS:
        require(ports in tree.nodes and ports + "/port@2" in tree.nodes, "unexpected USB-C controller graph")
        tree.remove(ports + "/port@2")
    for engine in ENGINES:
        if engine != hdmi_engine:
            usb_c_by_loader(tree, engine)
    left = [p for p, n in tree.nodes.items() if "remote-endpoint" in n.props
            and cells(n.props["remote-endpoint"])[0] not in
            {cells(m.props["phandle"])[0] for m in tree.nodes.values() if "phandle" in m.props}]
    require(not left, "a graph endpoint points at a removed route")


def sd(tree):
    rc = tree.nodes[PCIE0]
    require(tree.compatible(PCIE0) == ["apple,t6050-pcie"] and tree.text(PCIE0, "reg-names") ==
            ["config", "rc", "port0", "phy0", "intr2axi0"] and cells(rc.props["interrupts"]) == [0, 0, 1523, 4]
            and tree.text(PCIE0, "interrupt-names") == ["port0"], "unexpected PCIe controller")
    require([c.name for c in rc.children] == ["pci@0,0"], "the controller already has a second port")
    dart = tree.nodes[DART_APCIE1]
    require(tree.compatible(DART_APCIE1)[:1] == ["apple,t6050-dart"] and dart.props.get("status") == DISABLED,
            "unexpected SD reader DART")
    rc.props["reg"] += b"".join(u32s(a >> 32, a & 0xFFFFFFFF, 0, s) for _, a, s in PCIE0_NEW_REGS)
    rc.props["reg-names"] += string(*(name for name, _, _ in PCIE0_NEW_REGS))
    rc.props["interrupts"] += u32s(0, 0, PORT1_IRQ, 4)
    rc.props["interrupt-names"] = string("port0", "port1")
    rc.props["iommu-map"] += u32s(0x200, tree.handle(DART_APCIE1), 1, 1)
    rc.props["post-init-providers"] = u32s(tree.handle(DART_APCIE1))
    for label, path in POWER_STATES.items():
        node = tree.nodes[path]
        require(tree.text(path, "label") == [label] and node.props.get("status") == DISABLED, "unexpected " + label)
        node.props["apple,firmware-owned"] = b""
        node.props["status"] = OKAY
    dart.props["power-domains"] = u32s(tree.handle(POWER_STATES["apcie-sys-gp"]))
    dart.props["apple,manual-availability"] = b""
    dart.props["status"] = OKAY
    ap = tree.nodes[PINCTRL_AP]
    require(cells(ap.props.get("gpio-reserved-ranges")) == AP_RESERVED[0], "AP pins changed")
    ap.props["gpio-reserved-ranges"] = u32s(*AP_RESERVED[1])
    pcio = tree.nodes[SMC_PCIO]
    require(cells(pcio.props["apple,output-commands"]) == PCIO_COMMANDS, "the SMC pcIO outputs changed")
    pcio.props["apple,output-commands"] += u32s(*SD_POWER)
    port = tree.add(PCIE0, "pci@1,0", {
        "device_type": string("pci"), "reg": u32s(0x800, 0, 0, 0, 0), "bus-range": u32s(SD_BUS, SD_BUS),
        "apple,link-trained-by-bootloader": b"", "reset-gpios": u32s(tree.handle(PINCTRL_AP), PERST_PIN, 1),
        "pwren-gpios": u32s(tree.handle(SMC_PCIO), SD_PWREN_LINE, 0),
        "#address-cells": u32s(3), "#size-cells": u32s(2), "ranges": b"", "interrupt-controller": b"",
        "#interrupt-cells": u32s(1), "interrupt-map-mask": u32s(0, 0, 0, 7)})
    me = tree.handle(PCIE0 + "/pci@1,0")
    port.props["interrupt-map"] = b"".join(u32s(0, 0, 0, pin, me, 0, 0, 0, pin - 1) for pin in range(1, 5))
    tree.add(PCIE0 + "/pci@1,0", "mmc@0,0", {
        "compatible": string("pci17a0,9755"), "reg": u32s(SD_BUS << 16, 0, 0, 0, 0),
        "cd-inverted": b"", "wp-inverted": b""})


def engines_for_aura(tree):
    """Every external engine left for Aura b20 to hand over, as upstream's J716s and J714s trees do.

    - The engine, its mailbox and both its DARTs (the engine's, SID 23, and its piodma's display
      DART, SID 16) disabled. Aura enables each as it hands the engine over; its DART check
      (dcp6_check_iommus) requires the DARTs disabled.
    - The display subsystem's iommus only the internal display's scanout stream. This tree takes
      Aura's prewired path, which refuses the whole hand-off, the internal display's included, if
      an entry after the first is not an enabled engine's display DART (t6050_check_ext_scanout).
      Aura appends each engine's display DART as it hands the engine over.
    """
    by_handle = {cells(n.props["phandle"])[0]: p for p, n in tree.nodes.items() if "phandle" in n.props}
    display_darts = set()
    for path in ENGINES.values():
        node = tree.nodes[path]
        require(node.props.get("status", OKAY) == OKAY, "the J716c tree no longer enables " + path)
        piodma = [c for c in node.children if c.name == "piodma"]
        mbox, dart, pio = (cells(node.props.get("mboxes")), cells(node.props.get("iommus")),
                           cells(piodma[0].props.get("iommus")) if len(piodma) == 1 else None)
        require(mbox and len(mbox) == 1 and dart and len(dart) == 2 and dart[1] == 23 and pio and len(pio) == 2
                and pio[1] == 16, path + ": not one mailbox, one SID 23 DART and a SID 16 piodma DART")
        parts = [by_handle.get(mbox[0]), by_handle.get(dart[0]), by_handle.get(pio[0])]
        require(all(parts) and all(tree.nodes[q].props.get("status", OKAY) == OKAY for q in parts),
                path + ": its mailbox or DARTs are missing or not enabled")
        for q in (path, *parts):
            tree.nodes[q].props["status"] = DISABLED
        display_darts.add(pio[0])
    subsystems = [q for q in tree.nodes if "apple,display-subsystem" in tree.compatible(q)]
    require(len(subsystems) == 1, "expected one display subsystem")
    io = cells(tree.nodes[subsystems[0]].props.get("iommus"))
    require(io and len(io) == 2 + 2 * len(ENGINES) and not any(io[1::2]) and io[0] not in display_darts
            and set(io[2::2]) == display_darts, "the display subsystem doesn't list the internal DART, then the engines'")
    tree.nodes[subsystems[0]].props["iommus"] = u32s(*io[:2])


def make(fdt, data, variant):
    """(tree bytes, report) for VARIANT, from the pinned -58 J716c tree DATA."""
    require(variant in VARIANTS, "unknown variant")
    require(hashlib.sha256(data).hexdigest() == SOURCE_SHA256, "not linux-aurora 7.3.0.aurora1-58's J716c tree")
    tree = Tree(fdt, data)
    require(tree.compatible("/")[:1] == ["apple,j716c"], "not the J716c tree")
    report = v8_and_power(tree)
    engine, state = VARIANTS[variant]
    hdmi(tree, engine, state)
    usb_c(tree, engine)
    engines_for_aura(tree)
    sd(tree)
    out = tree.encode()
    again = Tree(fdt, out)  # the result parses back, with every phandle unique
    require(len(again.nodes) == len(tree.nodes), "the result does not round-trip")
    report.update({"schema": "ilinux-j716c-v10-tree-v2", "variant": variant, "hdmi_engine": engine,
                   "hdmi_crossbar_state": state, "source_sha256": SOURCE_SHA256, "bytes": len(out),
                   "sha256": hashlib.sha256(out).hexdigest(), "native_tested": False})
    return out, report


def made(fdt, data, variant):
    out, report = make(fdt, data, variant)
    if variant in RESULTS:
        require(report["sha256"] == RESULTS[variant], "the result is not v10's %s tree" % variant)
    return out, report


def main(argv):
    if len(argv) != 5:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    fdt = load_fdt(argv[1])
    out, report = made(fdt, Path(argv[2]).read_bytes(), argv[4])
    target = Path(argv[3])
    with open(target, "xb") as handle:
        handle.write(out)
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Error as error:
        print("v10 tree: " + str(error), file=sys.stderr)
        sys.exit(1)
