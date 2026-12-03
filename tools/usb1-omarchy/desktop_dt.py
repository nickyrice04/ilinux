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
