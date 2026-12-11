#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for ilinux-sitting-check: a fixture system, no real /sys, nothing on this Mac read.

  python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd/sitting-check -p 'test_*.py'
"""
import argparse
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
import wave

HERE = Path(__file__).resolve().parent
TOOL = HERE / "ilinux-sitting-check"
loader = importlib.machinery.SourceFileLoader("ilinux_sitting_check", str(TOOL))
spec = importlib.util.spec_from_loader("ilinux_sitting_check", loader)
check = importlib.util.module_from_spec(spec)
loader.exec_module(check)
make_spec = importlib.util.spec_from_file_location("sitting_check_make_command", HERE / "make_command.py")
make = importlib.util.module_from_spec(make_spec)
make_spec.loader.exec_module(make)

PRIVATE = ("PRIVATESERIAL", "MONSERIAL123", "aa:bb:cc:dd:ee:ff", "11:22:33:44:55:66", "11111111-2222",
           "Owner's Headphones", "UNIQUEID42", "BOOTSERIAL")
TREE_BYTES = {"v9.1": b"fixture tree v9.1", "v9.2-sd": b"fixture tree sd", "v9.2-hdmi": b"fixture tree hdmi",
              "v9.2-all": b"fixture tree all", "v10": b"fixture tree v10"}

INPUT_DEVICES = """\
I: Bus=0019 Vendor=0000 Product=0000 Version=0000
N: Name="Apple SMC power/lid events"
H: Handlers=kbd event0
B: SW=1
B: KEY=10000000000000 0

I: Bus=0018 Vendor=05ac Product=0352 Version=0000
N: Name="Apple MTP keyboard"
U: Uniq=UNIQUEID42
H: Handlers=sysrq kbd leds event1

I: Bus=0018 Vendor=05ac Product=0352 Version=0000
N: Name="Apple MTP multi-touch"
H: Handlers=mouse0 event2
"""


def monitors(*extra):
    panel = {"name": "eDP-1", "make": "Apple", "model": "Built-in", "serial": "MONSERIAL123",
             "description": "Apple Built-in MONSERIAL123", "width": 3456, "height": 2234,
             "refreshRate": 60.0, "scale": 2.0, "disabled": False, "availableModes": ["3456x2234@60.00Hz"]}
    return json.dumps([panel, *extra])


def sinks(port="Speaker", headphones="not available", volume="40%"):
    return json.dumps([{"name": "speakers", "description": "Speakers", "mute": False, "active_port": port,
                        "volume": {"front-left": {"value_percent": volume}},
                        "ports": [{"name": "Speaker", "availability": "available"},
                                  {"name": "Headphones", "availability": headphones}]}])


def commands():
    return {
        "nmcli": "wlan0:wifi:connected\nlo:loopback:unmanaged\n",
        "failed": "",
        "warnings": "warn one\nwarn two\n",
        "bluetoothctl-show": "Controller aa:bb:cc:dd:ee:ff (public)\n\tName: omarchy\n\tPowered: yes\n",
        "bluetoothctl-paired": "",
        "bluetoothctl-connected": "",
        "bluetoothctl-info": "Device 11:22:33:44:55:66 (public)\n\tName: Owner's Headphones\n\tIcon: audio-headphones\n",
        "hyprctl-monitors": monitors(),
        "pactl-default-sink": "speakers\n",
        "pactl-sinks": sinks(),
        "pactl-default-source": "mics\n",
        "pactl-sources": json.dumps([{"name": "mics", "description": "Built-in mics", "mute": False,
                                      "active_port": None, "volume": {"mono": {"value_percent": "100%"}},
                                      "ports": []}]),
        "kernel-log": "[    1.000000] omarchyhost kernel: apple-t6050-dp-phy 38b000000.phy: probed\n"
                      "[    2.000000] omarchyhost kernel: unrelated line\n",
    }


class Fixture:
    def __init__(self, root, tree="v9.1"):
        self.root = Path(root)
        self.files = {
            "proc/self/mounts": "/dev/nvme0n1p6 / btrfs rw,relatime,subvol=/@ 0 0\n/dev/nvme0n1p5 /boot/efi vfat rw 0 0\n",
            "proc/sys/kernel/osrelease": "7.3.0-1-51-ilinux\n",
            "proc/uptime": "123.45 456.78\n",
            "proc/cmdline": "root=PARTUUID=11111111-2222-3333-4444-555555555555 rw quiet\n",
            "proc/bus/input/devices": INPUT_DEVICES,
            "proc/asound/cards": " 0 [J716C          ]: macaudio - J716C\n                      J716C\n",
            "proc/device-tree/chosen/aurora,s2r-mailbox": "x",
            "proc/device-tree/serial-number": "BOOTSERIAL",
            "sys/devices/system/cpu/online": "0-17\n",
            "etc/ilinux/installed.json": "{}\n",
            "etc/ilinux/update-v9.1.json": "{}\n",
            "sys/class/drm/card0-eDP-1/status": "connected\n",
            "sys/class/drm/card0-eDP-1/enabled": "enabled\n",
            "sys/class/drm/card0-eDP-1/modes": "3456x2234\n",
            "sys/class/drm/card1-DP-1/status": "disconnected\n",
            "sys/class/drm/card1-DP-1/enabled": "disabled\n",
            "sys/class/drm/card1-DP-1/modes": "",
            "sys/class/backlight/apple-panel-bl/brightness": "300\n",
            "sys/class/backlight/apple-panel-bl/max_brightness": "500\n",
            "sys/class/leds/kbd_backlight/brightness": "0\n",
            "sys/class/leds/kbd_backlight/max_brightness": "255\n",
            "sys/bus/usb/devices/usb1/idVendor": "1d6b\n",
            "sys/bus/usb/devices/usb1/idProduct": "0002\n",
            "sys/bus/usb/devices/usb1/serial": "PRIVATESERIAL\n",
            "sys/bus/usb/devices/1-0:1.0/bInterfaceClass": "09\n",
            "sys/class/net/wlan0/operstate": "up\n",
            "sys/class/net/wlan0/carrier": "1\n",
            "sys/class/net/wlan0/address": "aa:bb:cc:dd:ee:ff\n",
            "sys/class/net/lo/operstate": "unknown\n",
            "sys/class/power_supply/macsmc-battery/type": "Battery\n",
            "sys/class/power_supply/macsmc-battery/status": "Discharging\n",
            "sys/class/power_supply/macsmc-battery/capacity": "80\n",
            "sys/class/power_supply/macsmc-battery/serial_number": "PRIVATESERIAL\n",
            "sys/class/power_supply/macsmc-ac/type": "Mains\n",
            "sys/class/power_supply/macsmc-ac/online": "0\n",
            "sys/class/video4linux/video0/name": "apple-isp\n",
            "sys/kernel/debug/devices_deferred": "",
            f"boot/efi/{check.TREE_V10 if tree == 'v10' else check.TREE}": TREE_BYTES[tree],
        }
        if tree == "v10":  # kernel -58: no USB host until a plug, a role switch per controller
            self.files["proc/sys/kernel/osrelease"] = check.V10_KERNEL + "\n"
            for name in ("usb1", "1-0:1.0"):
                for key in [k for k in self.files if k.startswith(f"sys/bus/usb/devices/{name}/")]:
                    del self.files[key]
        for port in ("port0", "port1", "port2"):
            self.files[f"sys/class/typec/{port}/data_role"] = "[host] device\n"
            self.files[f"sys/class/typec/{port}/power_role"] = "[source] sink\n"
        self.dirs = ["sys/class/bluetooth/hci0", "sys/class/net/wlan0/wireless", "sys/class/drm/card0",
                     "sys/class/drm/card1", "sys/class/net/wlan0/device"]
        self.links = {"sys/class/drm/card0/device/driver": "../../../bus/platform/drivers/apple-drm",
                      "sys/class/drm/card1/device/driver": "../../../bus/platform/drivers/apple-drm",
                      "sys/class/net/wlan0/device/driver": "../../../bus/pci/drivers/brcmfmac"}
        self.write()

    def write(self):
        for name in self.dirs:
            (self.root / name).mkdir(parents=True, exist_ok=True)
        for name, content in self.files.items():
            self.put(name, content)
        for name, target in self.links.items():
            self.link(name, target)

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def link(self, name, target):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            path.unlink()
        os.symlink(target, path)

    def remove(self, name):
        path = self.root / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            for child in sorted(path.rglob("*"), reverse=True):
                child.unlink() if child.is_file() or child.is_symlink() else child.rmdir()
            path.rmdir()

    def hdmi(self):
        self.put("sys/class/drm/card1-HDMI-A-1/status", "disconnected\n")
        self.put("sys/class/drm/card1-HDMI-A-1/enabled", "disabled\n")
        self.put("sys/class/drm/card1-HDMI-A-1/modes", "")
        self.link(f"sys/bus/platform/devices/{check.HDMI_PHY}/driver", "../../../bus/platform/drivers/apple-t6050-dp-phy")

    def sd(self, card=False):
        base = f"sys/bus/pci/devices/{check.SD_PCI}"
        self.put(f"{base}/vendor", "0x17a0\n")
        self.put(f"{base}/device", "0x9755\n")
        self.link(f"{base}/driver", "../../../bus/pci/drivers/sdhci-pci")
        self.link("sys/class/mmc_host/mmc0/device", f"../../../devices/pci0000:00/0000:00:01.0/{check.SD_PCI}")
        if card:
            (self.root / "sys/class/mmc_host/mmc0/mmc0:aaaa").mkdir(parents=True, exist_ok=True)


@contextlib.contextmanager
def fixture_trees():
    saved = dict(check.TREES)
    check.TREES.clear()
    check.TREES.update({hashlib.sha256(data).hexdigest(): name for name, data in TREE_BYTES.items()})
    try:
        yield
    finally:
        check.TREES.clear()
        check.TREES.update(saved)


def assert_private_free(case, text):
    for secret in PRIVATE:
        case.assertNotIn(secret, text)


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.trees = fixture_trees()
        self.trees.__enter__()
        self.addCleanup(self.trees.__exit__, None, None, None)

    def system(self, tree="v9.1"):
        self.fixture = Fixture(self.temp.name, tree)
        return check.System(self.temp.name, commands(), {"/dev/input/event0": 0})

    def labels(self, rows):
        return {label: (state, detail) for label, state, detail in rows}


class Baseline(Base):
    def test_a_healthy_v91_boot_passes(self):
        facts, rows, code = check.baseline(self.system())
        table = self.labels(rows)
        failed = {k: v for k, v in table.items() if v[0] == "FAIL"}
        self.assertEqual(failed, {})
        self.assertEqual(code, 0)
        self.assertEqual(table["Device tree"], ("INFO", "v9.1"))
        self.assertEqual(table["SD reader"][0], "INFO")
        self.assertEqual(table["HDMI"][0], "INFO")
        self.assertIn("open", table["Lid switch"][1])
        self.assertIn("port Speaker", table["Sound"][1])
        self.assertEqual(table["USB"], ("OK", "1 host buses, 0 devices"))
        self.assertEqual(facts["boot"]["loader_properties"], ["aurora,s2r-mailbox"])
        text = check.render("baseline", "stamp", rows) + check.blank(json.dumps(facts, default=str))
        assert_private_free(self, text)

    def test_a_missing_display_driver_fails(self):
        system = self.system()
        self.fixture.remove("sys/class/drm/card0/device/driver")
        self.fixture.remove("sys/class/drm/card1/device/driver")
        _, rows, code = check.baseline(system)
        self.assertEqual(self.labels(rows)["Display"][0], "FAIL")
        self.assertEqual(code, 2)

    def test_a_healthy_v10_boot_passes_without_a_usb_host(self):
        system = self.system("v10")
        for n in range(3):
            (self.fixture.root / f"sys/class/usb_role/{n}.usb-role-switch").mkdir(parents=True)
        self.fixture.hdmi()
        self.fixture.sd()
        _, rows, code = check.baseline(system)
        table = self.labels(rows)
        self.assertEqual(table["Device tree"], ("INFO", "v10"))
        self.assertEqual(table["USB"][0], "OK")
        self.assertIn("0 host buses, 0 devices, 3 role switches", table["USB"][1])
        self.assertEqual(table["HDMI"][0], "OK")
        self.assertEqual(table["SD reader"][0], "OK")
        self.assertEqual(code, 0)

    def test_v10_without_role_switches_fails_usb(self):
        system = self.system("v10")
        _, rows, _ = check.baseline(system)
        self.assertEqual(self.labels(rows)["USB"], ("FAIL", "0 host buses, 0 devices"))

    def test_v92_trees_expect_their_hardware(self):
        system = self.system("v9.2-all")
        _, rows, code = check.baseline(system)
        table = self.labels(rows)
        self.assertEqual(table["SD reader"][0], "FAIL")
        self.assertEqual(table["HDMI"][0], "FAIL")
        self.fixture.hdmi()
        self.fixture.sd(card=True)
        _, rows, code = check.baseline(system)
        table = self.labels(rows)
        self.assertEqual(table["SD reader"][0], "OK")
        self.assertIn("card in", table["SD reader"][1])
        self.assertEqual(table["HDMI"], ("OK", "card1-HDMI-A-1 disconnected"))
        self.assertEqual(code, 0)

    def test_forbidden_files_are_never_read(self):
        system = self.system()
        for name in ("/sys/bus/usb/devices/usb1/serial", "/proc/device-tree/serial-number",
                     "/sys/class/power_supply/macsmc-battery/serial_number"):
            with self.assertRaises(PermissionError):
                system.path(name)
            self.assertIsNone(system.read(name))
        opened = []
        real_open = open

        def spy(path, *args, **kwargs):
            opened.append(str(path))
            return real_open(path, *args, **kwargs)

        check.open = spy
        try:
            check.baseline(system)
        finally:
            del check.open
        self.assertTrue(opened)
        self.assertFalse([p for p in opened if "serial" in p or "unique_id" in p])


class Update(Base):
    def test_hdmi_passes_when_the_phy_and_connector_come_up(self):
        system = self.system("v9.2-hdmi")
        self.fixture.hdmi()
        facts, rows, code = check.v92(system, "hdmi")
        table = self.labels(rows)
        self.assertEqual(code, 0, rows)
        self.assertEqual(table["HDMI PHY"], ("OK", f"{check.HDMI_PHY} bound to apple-t6050-dp-phy"))
        self.assertTrue(table["Verdict"][1].startswith("PASS"))
        self.assertIn("Plug the HDMI display in next", table["Verdict"][1])
        self.assertEqual(facts["kernel_lines"], ["[    1.000000] apple-t6050-dp-phy 38b000000.phy: probed"])

    def test_the_v9_cascade_means_revert(self):
        system = self.system("v9.2-hdmi")
        self.fixture.remove("sys/class/drm/card0/device/driver")
        self.fixture.remove("sys/class/drm/card1/device/driver")
        self.fixture.remove("sys/bus/usb/devices/usb1")
        self.fixture.put("sys/kernel/debug/devices_deferred",
                         "2b2e00000.dcp\tplatform: supplier 38b000000.phy not ready\n1-000c\tspmi: wait for supplier\n")
        _, rows, code = check.v92(system, "hdmi")
        table = self.labels(rows)
        self.assertEqual(code, 3)
        self.assertTrue(table["Verdict"][1].startswith("REVERT"))
        self.assertEqual(table["Waiting drivers"][0], "FAIL")
        self.assertIn("38b000000.phy", table["Waiting drivers"][1])

    def test_a_missing_connector_with_working_display_asks_for_a_check(self):
        system = self.system("v9.2-hdmi")
        _, rows, code = check.v92(system, "hdmi")
        table = self.labels(rows)
        self.assertEqual(code, 2)
        self.assertEqual(table["HDMI connector"], ("FAIL", "none"))
        self.assertTrue(table["Verdict"][1].startswith("CHECK"))

    def test_sd_passes_with_the_reader_bound(self):
        system = self.system("v9.2-sd")
        self.fixture.sd()
        _, rows, code = check.v92(system, "sd")
        table = self.labels(rows)
        self.assertEqual(code, 0, rows)
        self.assertIn("driver sdhci-pci, host mmc0, card none", table["SD reader"][1])
        self.assertNotIn("HDMI PHY", table)

    def test_the_wrong_tree_is_reported(self):
        system = self.system("v9.1")
        self.fixture.sd()
        _, rows, code = check.v92(system, "sd")
        table = self.labels(rows)
        self.assertEqual(table["Device tree"], ("FAIL", "v9.1 (expected v9.2-sd)"))
        self.assertEqual(code, 2)

    def test_all_checks_both(self):
        system = self.system("v9.2-all")
        self.fixture.hdmi()
        self.fixture.sd()
        _, rows, code = check.v92(system, "all")
        table = self.labels(rows)
        self.assertEqual(code, 0, rows)
        self.assertIn("HDMI PHY", table)
        self.assertIn("SD reader", table)


class Watch(Base):
    def run_watch(self, system, steps, save_dir=None):
        args = argparse.Namespace(label="ports", minutes=10.0, interval=2.0, no_save=save_dir is None,
                                  save_dir=[save_dir] if save_dir else None)
        clock = iter(range(0, 1000, 2))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            events = check.watch(system, args, "20261207-000000", sleep=lambda s: None,
                                 clock=lambda: next(clock), before_tick=lambda t: steps.get(t, lambda: None)(),
                                 ticks=len(steps) + 1)
        return events, out.getvalue()

    def test_plugging_in_shows_each_event(self):
        system = self.system()
        f = self.fixture

        def display():
            f.put("sys/class/drm/card1-DP-1/status", "connected\n")
            f.put("sys/class/drm/card1-DP-1/modes", "3840x2160\n1920x1080\n")
            f.put("sys/class/typec/port1-partner/type", "unknown\n")
            f.put("sys/class/typec/port1-partner/port1-partner.0/svid", "ff01\n")
            f.put("sys/class/typec/port1-partner/port1-partner.0/active", "yes\n")
            system.commands["hyprctl-monitors"] = monitors(
                {"name": "DP-1", "make": "Dell", "model": "U2720Q", "serial": "MONSERIAL123", "width": 3840,
                 "height": 2160, "refreshRate": 59.997, "scale": 1.5, "disabled": False,
                 "availableModes": ["3840x2160@60.00Hz", "1920x1080@60.00Hz"]})

        def things():
            f.put("sys/bus/usb/devices/3-1/idVendor", "0bda\n")
            f.put("sys/bus/usb/devices/3-1/idProduct", "8153\n")
            f.put("sys/bus/usb/devices/3-1/product", "USB 10/100/1000 LAN\n")
            f.put("sys/bus/usb/devices/3-1/serial", "PRIVATESERIAL\n")
            f.put("sys/class/net/enp1/operstate", "up\n")
            f.put("sys/class/net/enp1/carrier", "1\n")
            f.put("sys/class/net/enp1/speed", "1000\n")
            f.link("sys/class/net/enp1/device/driver", "../../../bus/usb/drivers/cdc_ncm")
            f.put("sys/class/power_supply/macsmc-ac/online", "1\n")
            f.put("sys/class/backlight/apple-panel-bl/brightness", "100\n")
            system.switch_states["/dev/input/event0"] = 1
            system.commands["pactl-sinks"] = sinks(port="Headphones", headphones="available", volume="45%")
            system.commands["bluetoothctl-connected"] = "Device 11:22:33:44:55:66 Owner's Headphones\n"

        def unplug():
            f.remove("sys/bus/usb/devices/3-1")
            system.switch_states["/dev/input/event0"] = 0

        events, out = self.run_watch(system, {1: display, 2: things, 3: unplug})
        lines = "\n".join(e["line"] for e in events)
        expected = ["display card1-DP-1: status disconnected -> connected (mode 3840x2160, modes 2)",
                    "usb-c port1: modes None -> DisplayPort active; partner False -> True",
                    "monitor DP-1: added (mode 3840x2160@60.00Hz, maker Dell, model U2720Q, "
                    "preferred 3840x2160@60.00Hz, scale 1.5)",
                    "usb 3-1: added (id 0bda:8153, product USB 10/100/1000 LAN)",
                    "network enp1: added (kind wired, operstate up, carrier 1, speed 1000, driver cdc_ncm)",
                    "power macsmc-ac: online 0 -> 1",
                    "light apple-panel-bl: brightness 300 -> 100",
                    "lid lid: closed False -> True",
                    "audio sink speakers: active_port Speaker -> Headphones; ports Headphones: not available; "
                    "Speaker: available -> Headphones: available; Speaker: available; volume 40% -> 45%",
                    "bluetooth audio-headphones 1: added (connected True)",
                    "usb 3-1: removed (was id 0bda:8153, product USB 10/100/1000 LAN)",
                    "lid lid: closed True -> False"]
        for line in expected:
            self.assertIn(line, lines)
        assert_private_free(self, lines + out)

    def test_a_saved_watch_writes_its_timeline(self):
        system = self.system()
        save = Path(self.temp.name) / "saved"
        save.mkdir()

        def plug():
            self.fixture.put("sys/class/power_supply/macsmc-ac/online", "1\n")

        events, out = self.run_watch(system, {1: plug}, str(save))
        folder = save / "sitting-watch-ports-20261207-000000"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["facts.json", "report.txt", "timeline.jsonl"])
        timeline = [json.loads(l) for l in (folder / "timeline.jsonl").read_text().splitlines()]
        self.assertEqual([(e["source"], e["key"], e["changes"]) for e in timeline],
                         [("power", "macsmc-ac", {"online": ["0", "1"]})])
        report = (folder / "report.txt").read_text()
        self.assertIn("power macsmc-ac: online 0 -> 1", report)
        assert_private_free(self, report + (folder / "facts.json").read_text())

    def test_a_source_that_cannot_answer_makes_no_events(self):
        system = self.system()

        def gone():
            system.commands["hyprctl-monitors"] = None
            system.commands["pactl-sinks"] = "not json"

        events, _ = self.run_watch(system, {1: gone})
        self.assertEqual(events, [])


class MicAndCamera(Base):
    def test_a_recording_is_measured(self):
        path = Path(self.temp.name) / "rec.wav"
        rate = 48000
        with wave.open(str(path), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(rate)
            amplitude = int(32768 * 10 ** (-20 / 20))
            frames = b"".join(struct.pack("<hh", int(amplitude * math.sin(2 * math.pi * 440 * i / rate)), 0)
                              for i in range(rate))
            out.writeframes(frames)
        system = self.system()
        facts, rows, code = check.mic(system, 1, self.temp.name, "stamp", analyze=str(path))
        table = self.labels(rows)
        self.assertEqual(code, 0, rows)  # channel 1 is silent; the signal row goes by the loudest channel
        self.assertEqual(table["Signal"][0], "OK")
        self.assertEqual(table["Clipping"], ("OK", "0 clipped samples"))
        self.assertIn("peak -20.0 dBFS", table["Channel 0"][1])
        self.assertIn("peak None dBFS", table["Channel 1"][1])
        self.assertEqual(table["Recording"][0], "OK")
        self.assertEqual(facts["source"], "mics")
        silent = Path(self.temp.name) / "silent.wav"
        with wave.open(str(silent), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(b"\0\0" * rate)
        _, rows, code = check.mic(system, 1, self.temp.name, "stamp", analyze=str(silent))
        self.assertEqual(self.labels(rows)["Signal"][0], "FAIL")
        self.assertEqual(code, 2)

    def test_frames_are_summarized_without_keeping_them(self):
        width, height = check.CAMERA_SIZE
        size = width * height
        still = bytes([100]) * size + bytes([128]) * (size // 2)
        noisy = bytes((100 + (i * 7) % 11) for i in range(size)) + bytes([128]) * (size // 2)
        stats = check.frame_stats(still + still + noisy, width, height)
        self.assertEqual(stats["frames"], 3)
        self.assertEqual(stats["chroma_spread_u"], 0.0)
        self.assertGreater(stats["frame_to_frame"], 0)
        system = self.system()
        system.commands["camera"] = (still * 150).hex()
        facts, rows, code = check.camera(system, 5)
        table = self.labels(rows)
        self.assertEqual(table["Stream"][0], "OK")
        self.assertEqual(table["Frame rate"], ("OK", "30.0 fps"))
        self.assertEqual(code, 0)
        self.assertNotIn("raw", json.dumps(facts))


class Tool(Base):
    def test_main_saves_baseline_reports(self):
        self.system()
        save = Path(self.temp.name) / "saved"
        save.mkdir()
        cmds = Path(self.temp.name) / "commands.json"
        cmds.write_text(json.dumps(commands()))
        switches = Path(self.temp.name) / "switches.json"
        switches.write_text(json.dumps({"/dev/input/event0": 0}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main(["baseline", "--root", self.temp.name, "--commands", str(cmds), "--switches",
                               str(switches), "--save-dir", str(save), "--stamp", "20261207-000000"])
        self.assertEqual(code, 0, out.getvalue())
        folder = save / "sitting-baseline-20261207-000000"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["facts.json", "report.txt"])
        assert_private_free(self, out.getvalue() + (folder / "facts.json").read_text())
        with self.assertRaises(FileExistsError):
            check.main(["baseline", "--root", self.temp.name, "--commands", str(cmds), "--switches", str(switches),
                        "--save-dir", str(save), "--stamp", "20261207-000000"])

    def test_bad_arguments_are_refused(self):
        for argv in (["watch", "--label", "Bad Label"], ["watch", "--minutes", "500"], ["mic", "--seconds", "0"],
                     ["v92", "both"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                check.main(argv)

    def test_the_tool_changes_nothing(self):
        source = TOOL.read_text()
        code = source.split('"""', 2)[2]
        for word in ("modprobe", "rmmod", "insmod", "/sys/power/state", "pm_test", "rtcwake", "systemctl start",
                     "systemctl stop", "systemctl restart", '"tee"', "echo ", "unlink(", "rmtree", "chmod("):
            self.assertNotIn(word, code)
        self.assertEqual(len(re.findall(r"open\([^)]*\"w", code)), 0)
        self.assertEqual(sorted(set(re.findall(r'(?<![\w\])])\["(\w[\w-]*)"', code))),
                         ["bluetoothctl", "ffmpeg", "hyprctl", "journalctl", "nmcli", "pactl", "pw-record", "systemctl"])
        self.assertIn('["systemctl", "--failed"', code)
        # The account's commands run without PAM (runuser, su, sudo -u would write a login record and
        # journal lines on every poll; the VM smoke run caught runuser's lastlog2 write).
        for word in ("runuser", '"su"', '"sudo"', "login"):
            self.assertNotIn(word, code.replace("no login record", ""))

    def test_the_account_drops_privileges_without_pam(self):
        system = check.System("/")
        real_geteuid, real_getpwnam = check.os.geteuid, check.pwd.getpwnam
        entry = type("Entry", (), {"pw_uid": 1000, "pw_gid": 1000, "pw_dir": "/home/omarchy"})
        check.os.geteuid = lambda: 0
        check.pwd.getpwnam = lambda name: entry
        real_groups = check.os.getgrouplist
        check.os.getgrouplist = lambda name, gid: [1000, 985]
        try:
            options = system.as_account()
        finally:
            check.os.geteuid, check.pwd.getpwnam, check.os.getgrouplist = real_geteuid, real_getpwnam, real_groups
        self.assertEqual((options["user"], options["group"], options["extra_groups"]), (1000, 1000, [1000, 985]))
        self.assertEqual(options["env"]["XDG_RUNTIME_DIR"], "/run/user/1000")
        self.assertEqual(options["env"]["HOME"], "/home/omarchy")


class Lines(unittest.TestCase):
    def test_both_lines_render_and_check_the_digest(self):
        data = TOOL.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        baseline = make.command("baseline", "a" * 40, data)
        fetch = make.command("fetch", "b" * 40, data)
        self.assertIn(digest, baseline)
        self.assertTrue(baseline.endswith('sudo python3 -I -B "$t" baseline)'))
        self.assertIn('install -m 0644 "$t" "$HOME/ilinux-sitting-check"', fetch)
        self.assertNotIn("sudo", fetch)
        self.assertLess(len(data), make.MAX_BYTES)
        for bad in ("abc", "A" * 40):
            with self.assertRaises(ValueError):
                make.command("baseline", bad, data)
        with self.assertRaises(ValueError):
            make.command("run", "a" * 40, data)

    def test_the_pinned_lines_fetch_this_tool(self):
        for name, kind in (("command.txt", "baseline"), ("fetch-command.txt", "fetch")):
            path = HERE / name
            if not path.exists():
                self.skipTest(f"{name} is rendered after the tool's commit")
            line = path.read_text().strip()
            commit = re.search(r"/ilinux/([0-9a-f]{40})/", line).group(1)
            data = make.committed(commit)
            self.assertEqual(line, make.command(kind, commit, data))
            self.assertEqual(data, TOOL.read_bytes(), f"{name} pins {commit[:12]}, but the tool has changed since")


if __name__ == "__main__":
    unittest.main()
