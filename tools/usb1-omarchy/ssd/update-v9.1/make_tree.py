#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make v9.1's device tree from the v9 tree installed on the EFI partition.

  python3 -I -B make_tree.py FDT_READ V9_TREE OUT

FDT_READ is virtualization/jobs/096-j716c-community-kernel/fdt_read.py, the reader and writer the
trees were built with. v9.1's tree is v9's without the HDMI wiring: three nodes get back the
properties the pinned community tree gives them. Only those properties are here: register ranges,
compatible strings, names, status and references to other nodes, the same on every J716c. Every
other byte comes from the installed tree. The installed tree must be kit v9's SSD tree, byte for
byte. The result must be v9.1's, byte for byte, as tools/usb1-omarchy/desktop_dt.py builds it
(transform_v9_ssd with hdmi=False). The trees themselves stay private, because the community tree
carries another unit's data.
"""
import hashlib
import importlib.util
from pathlib import Path
import sys

V9_TREE_SHA256 = "07da659cc8320b5598cc10ca5164905d4c02a00ff8b1fbeb1eb410d00372f8b1"
V91_TREE_SHA256 = "b138bbd6741a481a63c1c8275e82118d583ec35489ff78787e0f08b4335a6805"
# Node -> its properties in v9.1's order. A hex value replaces v9's, None keeps v9's. v9's HDMI
# properties, not listed, are dropped.
PATCH = {
    '/soc@200000000/dcp@2b2e00000': (
        ('compatible', None),
        ('reg', None),
        ('reg-names', None),
        ('mboxes', None),
        ('mbox-names', None),
        ('iommus', None),
        ('apple,bw-scratch', None),
        ('apple,dcp-index', None),
        ('apple,clock-ids', None),
        ('status', None),
        ('apple,connector-type', '5553422d4300'),
        ('apple,dptx-die', None),
        ('apple,typec-dptx-phys', None),
        ('apple,typec-mux-indices', None),
        ('phys', '0000004d000000060000004e000000060000004f00000006'),
        ('phy-names', '747970656330007479706563310074797065633200'),
        ('mux-controls', ('0000005000000000000000500000000100000050000000020000005000000003'
             '0000005000000004000000510000000000000051000000010000005100000002'
             '0000005100000003000000510000000400000052000000000000005200000001'
             '000000520000000200000052000000030000005200000004')),
        ('mux-control-names', ('747970656330007479706563302d6470696e30007479706563302d6470696e31'
             '007479706563302d6470696e32007479706563302d6470696e33007479706563'
             '31007479706563312d6470696e30007479706563312d6470696e310074797065'
             '63312d6470696e32007479706563312d6470696e330074797065633200747970'
             '6563322d6470696e30007479706563322d6470696e31007479706563322d6470'
             '696e32007479706563322d6470696e3300')),
        ('apple,firmware-version', None),
        ('apple,firmware-compat', None),
        ('apple,sleep-power-args', None),
        ('apple,sleep-a500-args', None),
        ('phandle', None),
    ),
    '/soc@200000000/phy@38b000000': (
        ('compatible', '6170706c652c74363035302d636f6d626f2d70687900'),
        ('reg', ('000000038b000000000000000002c000000000038aa900000000000000004000'
             '000000038a8000000000000000004000000000038b2000000000000000004000'
             '000000038b244000000000000000400000000003880000000000000000008000'
             '00000003880200000000000000004000000000038b2500000000000000004000'
             '000000038b1400000000000000004000000000038b0c00000000000000010000'
             '000000038aa840000000000000004000')),
        ('reg-names', ('636f7265007573623270687900757362322d6469676974616c00726573657400'
             '66616272696300617869326166006c696f6100636f6d6d6f6e2d636667007573'
             '622d636f6e74726f6c006669726d776172652d64617461007069706568616e64'
             '6c657200')),
        ('#phy-cells', '00000001'),
        ('#reset-cells', None),
        ('apple,port-index', None),
        ('apple,guest-port-reserved', ''),
        ('mode-switch', ''),
        ('orientation-switch', ''),
        ('mboxes', '00000084'),
        ('power-domains', '00000049000000230000008500000086'),
        ('power-domain-names', '7573622d616f6e00636f6d6d6f6e00777261707065720075736200'),
        ('status', '64697361626c656400'),
        ('phandle', None),
    ),
    '/soc@200000000/mux@38b24c000': (
        ('compatible', None),
        ('reg', None),
        ('#mux-control-cells', None),
        ('power-domains', None),
        ('power-domain-names', None),
        ('status', '64697361626c656400'),
    ),
}


def load_fdt(path):
    spec = importlib.util.spec_from_file_location("ilinux_update_fdt", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make(fdt, data):
    if hashlib.sha256(data).hexdigest() != V9_TREE_SHA256:
        raise ValueError("the installed device tree is not kit v9's SSD tree")
    root, reservations, boot = fdt.parse(data)
    nodes = dict(fdt.walk(root))
    for path, props in PATCH.items():
        old = nodes[path].props
        nodes[path].props = {name: old[name] if value is None else bytes.fromhex(value) for name, value in props}
    result = fdt.encode(root, reservations, boot)
    if hashlib.sha256(result).hexdigest() != V91_TREE_SHA256:
        raise ValueError("the result is not v9.1's device tree")
    return result


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    fdt_read, source, out = (Path(arg) for arg in argv)
    out.write_bytes(make(load_fdt(fdt_read), source.read_bytes()))
    print(f"v9.1 device tree made: {V91_TREE_SHA256}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
