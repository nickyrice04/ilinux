#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Made-up /sys trees on this laptop's real port wiring (board-58.json), and the cases to run on them."""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODES = json.loads((HERE / "board-58.json").read_text())["nodes"]
DT, SOC = "sys/firmware/devicetree/base", "sys/devices/platform/soc@200000000"
# port name -> (SPMI bus, address, USB controller, USB4 router). Port numbers follow the archived report, where port0 is MagSafe.
PORTS = {"magsafe": ("28a188000", "8", None, None),
         "left-front": ("28a188000", "a", "2aa280000", "2a9ac0000"),
         "left-rear": ("28a188000", "c", "2a2280000", "2a1ac0000"),
         "right": ("28a1a8000", "c", "382280000", "381ac0000")}
# Must never be printed.
PLANTED = ("SERIAL-C02XYZ", "Acme SuperDock 9000", "05ac", "ff8005ac")
HUB2, HUB3, STICK, MOUSE = ("09", "480"), ("09", "10000"), ("00", "10000"), ("00", "12")
HUB, BRICK, ADAPTER, SILENT = 1 << 27, 3 << 23, 5 << 27, 0


def put(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())


def link(root, rel, target):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (root / target).mkdir(parents=True, exist_ok=True)
    p.symlink_to(os.path.relpath(root / target, p.parent))


def build(root, plugs=(), screens=0, hdmi=0, order=tuple(PORTS), gone=(), extra_bus=False):
    """plugs maps a port to what is in it: role, power, id, usb (None: never started), display, tb, liquid, partner."""
    root, plugs, bus = Path(root), dict(plugs), 0
    for n, props in NODES.items():
        for k, v in props.items():
            put(root, f"{DT}{n if n != '/' else ''}/{k}", bytes.fromhex(v))
    for n, props in NODES.items():
        name = n.rsplit("/", 1)[1]
        if n.count("/") == 2 and name.startswith(("usb@", "acio@")) and b"disabled" not in bytes.fromhex(props.get("status", "")):
            kind, addr = name.split("@")
            link(root, f"sys/bus/platform/devices/{addr}.{kind}/driver",
                 "sys/bus/platform/drivers/" + ("dwc3-apple" if kind == "usb" else "thunderbolt-apple-acio"))
    for i, name in enumerate(x for x in order if x not in gone):
        spmi, addr, usb, router = PORTS[name]
        p = {"role": "device", "power": "sink", "partner": name in plugs, "liquid": "none", "usb": None, "id": None,
             "supply": 0, "display": False, "tb": False, **plugs.get(name, {})}
        dev, port = f"{SOC}/{spmi}.spmi/{addr}", f"port{i}"
        real = f"{dev}/typec/{port}"
        link(root, f"{dev}/of_node", f"{DT}/soc@200000000/spmi@{spmi}/usb-pd@{addr}")
        link(root, f"{dev}/driver", "sys/bus/spmi/drivers/sn201202x")
        put(root, f"{dev}/power_supply/tps6598x-source-psy-{addr}/online", f"{p['supply']}\n")
        link(root, f"sys/class/typec/{port}", real)
        link(root, f"{real}/device", dev)
        if name == "magsafe":
            put(root, f"{real}/data_role", "[device]\n")
            put(root, f"{real}/power_role", "[sink]\n")
        else:
            put(root, f"{real}/data_role", "[host] device\n" if p["role"] == "host" else "host [device]\n")
            put(root, f"{real}/power_role", "[source] sink\n" if p["power"] == "source" else "source [sink]\n")
            if p["liquid"]:
                put(root, f"{real}/contaminant", p["liquid"] + "\n")
        if p["partner"]:
            mate = f"{real}/{port}-partner"
            link(root, f"sys/class/typec/{port}-partner", mate)
            put(root, f"{mate}/supports_usb_power_delivery", "yes\n")
            if p["id"] is not None:
                put(root, f"{mate}/identity/id_header", f"0x{p['id'] | 0x05ac:08x}\n")
                put(root, f"{mate}/identity/product", PLANTED[3])
            if p["display"]:
                put(root, f"{mate}/{port}-partner.0/svid", "ff01\n")
                put(root, f"{mate}/{port}-partner.0/active", "yes\n")
        if p["tb"]:
            d = f"{SOC}/{router}.acio/domain0/0-0/0-1"
            put(root, f"{d}/device_name", PLANTED[1])
            link(root, "sys/bus/thunderbolt/devices/0-0", f"{SOC}/{router}.acio/domain0/0-0")
            link(root, "sys/bus/thunderbolt/devices/0-1", d)
        if p["usb"] is not None:
            for fast in (False, True):  # every controller has a USB 2 and a USB 3 bus
                bus += 1
                d = f"{SOC}/{usb}.usb/xhci-hcd.{i}.auto/usb{bus}"
                put(root, f"{d}/speed", "10000\n" if fast else "480\n")
                put(root, f"{d}/bDeviceClass", "09\n")
                link(root, f"sys/bus/usb/devices/usb{bus}", d)
                for j, (cls, speed) in enumerate(x for x in p["usb"] if (int(x[1]) >= 5000) == fast):
                    e = f"{d}/{bus}-{j + 1}"
                    put(root, f"{e}/bDeviceClass", cls + "\n")
                    put(root, f"{e}/speed", speed + "\n")
                    put(root, f"{e}/serial", PLANTED[0])
                    put(root, f"{e}/product", PLANTED[1])
                    put(root, f"{e}/idVendor", PLANTED[2])
                    link(root, f"sys/bus/usb/devices/{bus}-{j + 1}", e)
    if extra_bus:  # a USB controller that belongs to none of the ports
        d = f"{SOC}/1c70000000.pcie/pci0000:00/0000:01:00.0/usb9"
        put(root, f"{d}/speed", "480\n")
        link(root, "sys/bus/usb/devices/usb9", d)
        put(root, f"{d}/9-1/speed", "480\n")
        link(root, "sys/bus/usb/devices/9-1", f"{d}/9-1")
    for i in range(3):
        put(root, f"sys/class/drm/card1-DP-{i + 1}/status", "connected\n" if i < screens else "disconnected\n")
    put(root, "sys/class/drm/card1-HDMI-A-1/status", "connected\n" if hdmi else "disconnected\n")
    put(root, "sys/class/drm/card1-eDP-1/status", "connected\n")
    return root


MAG = {"magsafe": {"supply": 1}}
DOCK = {"role": "host", "id": HUB, "usb": [HUB2, HUB3, STICK]}
CHARGED = {**DOCK, "supply": 1}
DEAD = {"role": "host", "id": SILENT, "usb": None}

# (name, tree, what the user plugged in and wants, does it work?)
CASES = [
    ("empty, on MagSafe (as archived)", {"plugs": MAG}, [], True),
    ("empty, on battery", {}, [], True),
    ("dock works and charges", {"plugs": {"right": CHARGED}}, ["right=data,usb3,charge"], True),
    ("docks on two ports", {"plugs": {**MAG, "right": DOCK, "left-front": DOCK}}, ["right=data", "left-front=data"], True),
    ("display adapter without USB", {"plugs": {"right": {"role": "host", "id": ADAPTER, "display": True}}, "screens": 1}, ["right=display"], True),
    ("USB-C charger", {"plugs": {"left-rear": {"id": BRICK, "supply": 1}}}, ["left-rear=charge"], True),
    ("USB-C charger with no identity", {"plugs": {"left-rear": {"id": SILENT, "supply": 1}}}, ["left-rear=charge"], True),
    ("mouse", {"plugs": {"left-front": {"role": "host", "usb": [MOUSE]}}}, ["left-front=data"], True),
    ("dock, screen and USB 2", {"plugs": {"right": {**CHARGED, "usb": [HUB2, MOUSE], "display": True}}, "screens": 1}, ["right=data,display"], True),
    ("Thunderbolt dock with screen", {"plugs": {"right": {**CHARGED, "tb": True}}, "screens": 1}, ["right=data,display"], True),

    ("dock never detected", {"plugs": MAG}, ["right=data"], False),
    ("dock in a wet port", {"plugs": {**MAG, "right": {"liquid": "liquid", "partner": False}}}, ["right=data"], False),
    ("dock in a port still being checked", {"plugs": {**MAG, "right": {"liquid": "unknown", "partner": False}}}, ["right=data"], False),
    ("dock charges, no data", {"plugs": {"right": {"id": HUB, "supply": 1}}}, ["right=data"], False),
    ("dock charges, no data, no identity", {"plugs": {"right": {"id": SILENT, "supply": 1}}}, ["right=data"], False),
    ("USB never starts", {"plugs": {"right": DEAD}}, ["right=data"], False),
    ("USB never starts, mouse works elsewhere", {"plugs": {"right": DEAD, "left-front": {"role": "host", "usb": [MOUSE]}}}, ["right=data"], False),
    ("USB starts, dock silent", {"plugs": {"right": {**DOCK, "usb": []}}}, ["right=data"], False),
    ("dock stuck at USB 2", {"plugs": {"right": {**DOCK, "usb": [HUB2, MOUSE]}}}, ["right=usb3"], False),
    ("dock data fine, no video link", {"plugs": {"right": DOCK}}, ["right=data,display"], False),
    ("video link, dark screen", {"plugs": {"right": {**DOCK, "display": True}}}, ["right=display"], False),
    ("dock works, doesn't charge", {"plugs": {"right": DOCK}}, ["right=data,charge"], False),
    ("port controller missing", {"plugs": MAG, "gone": ("right",)}, ["right=data"], False),
]
