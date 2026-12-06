#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for ilinux-sleep-check: a fixture system, no real /sys, nothing on this Mac read.

  python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd/sleep-check -p 'test_*.py'
"""
import ast
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
TOOL = HERE / "ilinux-sleep-check"
loader = importlib.machinery.SourceFileLoader("ilinux_sleep_check", str(TOOL))
spec = importlib.util.spec_from_loader("ilinux_sleep_check", loader)
check = importlib.util.module_from_spec(spec)
loader.exec_module(check)
make_spec = importlib.util.spec_from_file_location("sleep_check_make_command", HERE / "make_command.py")
make = importlib.util.module_from_spec(make_spec)
make_spec.loader.exec_module(make)

PRIVATE = ("PRIVATESERIAL", "BATTSERIAL42", "SECRET-SPEAKER", "omarchyhost", "11111111-2222",
           "aa:bb:cc:dd:ee", "ABC123SERIAL", "12345678-1234", "MTDLOG", "BOOTARGS-ONLY")

KERNEL_LOG = """\
[    0.000000] omarchyhost kernel: Booting Linux on physical CPU 0x0000000000 [0x612f0390]
[    0.012345] omarchyhost kernel: CPU: All CPU(s) started at EL2
[    1.234567] omarchyhost kernel: apple-sleep 280600000.sleep-controller: 18 of the profile's 18 CPUs: deep sleep is off, s2idle stays the default
[    1.300000] omarchyhost kernel: apple-sleep 280600000.sleep-controller: no aurora,s2r-mailbox from the boot object: no deep sleep
[    2.000000] omarchyhost kernel: centauri 0000:01:00.0: resume quirk for aa:bb:cc:dd:ee:01
[    2.100000] omarchyhost kernel: usb 1-1: suspend support, SerialNumber: ABC123SERIAL
[    2.200000] omarchyhost kernel: BTRFS: resume of device fsid 12345678-1234-1234-1234-123456789abc
[    3.000000] omarchyhost kernel: input: Apple SMC power/lid events as /devices/platform/soc/28c600000.smc/macsmc-input/input/input0
[    3.100000] omarchyhost kernel: rtc-apple-pmu 28a014000.spmi:pmic@e:rtc: registered as rtc0
[    3.200000] omarchyhost kernel: this solid line is invalid, then valid
"""

COMMANDS = {
    "logind-HandleLidSwitch": 's "ignore"\n',
    "logind-HandleLidSwitchExternalPower": 's "ignore"\n',
    "logind-HandleLidSwitchDocked": 's "ignore"\n',
    "logind-HandlePowerKey": 's "poweroff"\n',
    "logind-HandleSuspendKey": 's "ignore"\n',
    "logind-LidClosed": "b false\n",
    "logind-Docked": "b false\n",
    "logind-CanSuspend": 's "na"\n',
    "sleep.conf": "# /etc/systemd/sleep.conf\n[Sleep]\n#AllowSuspend=yes\n\n"
                  "# /etc/systemd/sleep.conf.d/omarchy-sleep-disabled.conf\n[Sleep]\nAllowSuspend=no\n"
                  "AllowHibernation=no\n",
    "logind.conf": "# /etc/systemd/logind.conf\n[Login]\n#HandleLidSwitch=suspend\n"
                   "# /etc/systemd/logind.conf.d/90-ilinux-no-suspend.conf\n[Login]\nHandleLidSwitch=ignore\n"
                   "KillUserProcesses=no\n",
    "sleep-units": "static\nstatic\nstatic\nstatic\nstatic\n",
    "watchdog": "RuntimeWatchdogUSec=0\nRebootWatchdogUSec=10min\n",
}


def put(root, name, data=b"", mode=0o644):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    path.chmod(mode)
    return path


def link(root, name, target):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, path)


def fixture(root, mailbox=False):
    """A system installed on the SSD as the tool would see it, with private values planted."""
    put(root, "proc/sys/kernel/osrelease", "7.3.0-1-51-ARCH\n")
    put(root, "proc/device-tree/compatible", b"apple,j716c\0apple,t6050\0apple,arm-platform\0")
    put(root, "proc/device-tree/serial-number", b"PRIVATESERIAL\0")
    put(root, "proc/mtd", "mtd0: 00100000 00001000 \"MTDLOG\"\n")
    put(root, "proc/device-tree/chosen/bootargs",
        b"root=PARTUUID=11111111-2222-3333-4444-555555555555 BOOTARGS-ONLY\0")
    put(root, "proc/device-tree/chosen/aurora,ctxr-exec-window", bytes(16))
    if mailbox:
        put(root, "proc/device-tree/chosen/aurora,s2r-mailbox", bytes(8))
    else:
        put(root, "proc/device-tree/chosen/aurora,s2r-unavailable", b"no watchdog for the wake's PCIe bring-up\0")
    put(root, "proc/device-tree/sleep-controller@280600000/compatible",
        b"apple,t6050-j716c-sleep\0apple,t6050-sleep\0")
    put(root, "proc/cmdline", "root=PARTUUID=11111111-2222-3333-4444-555555555555 rw apple_sleep.deep=0 quiet\n")
    put(root, "proc/self/mounts", "/dev/nvme0n1p6 / btrfs rw 0 0\n/dev/nvme0n1p5 /boot/efi vfat rw 0 0\n")
    put(root, "boot/efi/aurora/v9/t6050-j716c.dtb", b"\xd0\x0d\xfe\xed not a real tree")
    put(root, "etc/ilinux/installed.json", "{}\n")
    put(root, "sys/devices/system/cpu/online", "0-17\n")
    put(root, "sys/power/state", "freeze mem\n")
    put(root, "sys/power/mem_sleep", "[s2idle]\n")
    put(root, "sys/power/pm_test", "[none] core processors platform devices freezer\n")
    put(root, "sys/power/pm_print_times", "0\n")
    put(root, "sys/power/suspend_stats/success", "0\n")
    put(root, "sys/power/suspend_stats/fail", "0\n")
    put(root, "sys/power/wakeup_count", "BLOCKS-IF-READ\n", mode=0o644)
    for name in ("bind", "unbind", "uevent"):
        put(root, f"sys/bus/platform/drivers/apple-sleep/{name}")
    link(root, "sys/bus/platform/drivers/apple-sleep/280600000.sleep-controller",
         "../../../../devices/platform/280600000.sleep-controller")
    put(root, "sys/module/apple_sleep/parameters/deep", "N\n", 0o644)
    put(root, "sys/module/apple_sleep/parameters/untested_commit", "N\n", 0o644)
    put(root, "sys/module/apple_sleep/parameters/pmu_alarm", "Y\n", 0o444)
    put(root, "sys/module/macsmc_input/parameters/lid_wake_settle_ms", "-1\n", 0o644)
    put(root, "sys/devices/platform/soc/28c600000.smc/macsmc-input/power/wakeup", "enabled\n")
    put(root, "sys/class/wakeup/wakeup0/name", "macsmc-input\n")
    put(root, "sys/class/wakeup/wakeup0/event_count", "0\n")
    put(root, "sys/class/wakeup/wakeup0/wakeup_count", "0\n")
    link(root, "sys/class/wakeup/wakeup0/device", "../../../devices/platform/soc/28c600000.smc/macsmc-input")
    put(root, "sys/class/rtc/rtc0/name", "rtc-apple-pmu\n")
    put(root, "sys/class/rtc/rtc0/wakealarm", "\n")
    put(root, "sys/class/rtc/rtc0/hctosys", "1\n")
    put(root, "sys/class/rtc/rtc0/device/of_node/compatible", b"apple,t6050-pmu-rtc\0apple,t6041-pmu-rtc\0")
    put(root, "sys/class/rtc/rtc1/name", "rtc-macsmc\n")
    put(root, "sys/class/rtc/rtc1/hctosys", "0\n")
    put(root, "proc/bus/input/devices",
        "I: Bus=0019 Vendor=0000 Product=0000 Version=0000\n"
        f'N: Name="{check.SMC_INPUT}"\n'
        "P: Phys=macsmc-input (0)\n"
        "S: Sysfs=/devices/platform/soc/28c600000.smc/macsmc-input/input/input0\n"
        "U: Uniq=\nH: Handlers=kbd event0\nB: PROP=0\nB: EV=23\nB: KEY=10000000000000 0\nB: SW=1\n\n"
        "I: Bus=0005 Vendor=004c Product=0269 Version=0001\n"
        'N: Name="Magic Mouse"\n'
        "U: Uniq=aa:bb:cc:dd:ee:02\nH: Handlers=mouse0 event1\nB: EV=17\n\n")
    put(root, "sys/devices/system/cpu/cpuidle/current_driver", "apple_cpuidle\n")
    put(root, "sys/devices/system/cpu/cpuidle/current_governor", "menu\n")
    for cpu in ("cpu0", "cpu1"):
        for index, (name, s2idle) in enumerate((("WFI", False), ("deep-wfi", True))):
            base = f"sys/devices/system/cpu/{cpu}/cpuidle/state{index}"
            for key, value in (("name", name), ("desc", f"{name} state"), ("latency", "10"),
                               ("residency", "100"), ("disable", "0"), ("usage", "5"), ("time", "50")):
                put(root, f"{base}/{key}", value + "\n")
            if s2idle:
                put(root, f"{base}/s2idle/usage", "0\n")
                put(root, f"{base}/s2idle/time", "0\n")
    put(root, "sys/class/power_supply/macsmc-battery/type", "Battery\n")
    put(root, "sys/class/power_supply/macsmc-battery/status", "Discharging\n")
    put(root, "sys/class/power_supply/macsmc-battery/capacity", "87\n")
    put(root, "sys/class/power_supply/macsmc-battery/serial_number", "BATTSERIAL42\n")
    put(root, "sys/class/power_supply/macsmc-ac/type", "Mains\n")
    put(root, "sys/class/power_supply/macsmc-ac/online", "0\n")
    put(root, "home/omarchy/.config/hypr/hypridle.conf",
        "general {\n  lock_cmd = omarchy-lock-screen\n  before_sleep_cmd = loginctl lock-session\n"
        "  after_sleep_cmd = hyprctl dispatch dpms on\n}\n# before_sleep_cmd = commented out\n"
        "listener {\n  timeout = 300\n  on-timeout = loginctl lock-session\n}\n")
    put(root, "etc/snapper/configs/root", "SUBVOLUME=\"/\"\n")
    (Path(root) / ".snapshots").mkdir()
    put(root, "sys/class/watchdog/watchdog0/identity", "apple-wdt\n")
    put(root, "sys/class/watchdog/watchdog0/state", "inactive\n")
    put(root, "sys/class/watchdog/watchdog0/timeout", "30\n")
    (Path(root) / "sys/fs/pstore").mkdir(parents=True)
    pci = "sys/bus/pci/devices/0000:01:00.0"
    for key, value in (("vendor", "0x106b"), ("device", "0x4434"), ("class", "0x028000"),
                       ("power/runtime_status", "active"), ("power/control", "on"), ("d3cold_allowed", "1")):
        put(root, f"{pci}/{key}", value + "\n")
    link(root, f"{pci}/driver", "../../../bus/pci/drivers/centauri")
    put(root, "sys/bus/usb/devices/usb1/idVendor", "1d6b\n")
    put(root, "sys/bus/usb/devices/1-0:1.0/bInterfaceClass", "09\n")
    put(root, "sys/class/drm/card0-eDP-1/status", "connected\n")
    link(root, "sys/class/drm/card0/device/driver", "../../../bus/platform/drivers/apple-dcp")
    put(root, "var/lib/speakerguardd/state", "SECRET-SPEAKER\n")
    put(root, "etc/speakerguardd/config", "SECRET-SPEAKER\n")
    log = put(root, "kernel.log", KERNEL_LOG)
    commands = put(root, "commands.json", json.dumps(COMMANDS))
    return str(log), str(commands)


def snapshot(root):
    state = {}
    for path in sorted(Path(root).rglob("*")):
        rel = str(path.relative_to(root))
        if path.is_symlink():
            state[rel] = ("link", os.readlink(path))
        elif path.is_file():
            state[rel] = ("file", path.stat().st_mode, hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            state[rel] = ("dir", path.stat().st_mode)
    return state


def run(root, log, commands, out=None, extra=()):
    argv = ["--root", root, "--kernel-log", log, "--commands", commands, "--stamp", "20261206-120000", *extra]
    argv += ["--save-dir", out] if out else ["--no-save"]
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = check.main(argv)
    return code, buffer.getvalue()


class Summary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "root")
        os.mkdir(self.root)
        self.out = os.path.join(self.tmp.name, "out")
        os.mkdir(self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def test_summary_answers_the_plans_questions(self):
        log, commands = fixture(self.root)
        code, out = run(self.root, log, commands)
        self.assertEqual(code, 0)
        for expected in (
            "7.3.0-1-51-ARCH, device tree another tree, CPUs 0-17, kernel at EL2",
            "state: freeze mem; mem_sleep: [s2idle]",
            "pm_test: [none] core processors platform devices freezer",
            "no S2R mailbox; the loader says: no watchdog for the wake's PCIe bring-up",
            "apple-sleep on 280600000.sleep-controller; deep=N, untested_commit=N; 3 parameters, 2 writable at runtime",
            "18 of the profile's 18 CPUs: deep sleep is off, s2idle stays the default",
            "no aurora,s2r-mailbox from the boot object: no deep sleep",
            "switch present, wake enabled; logind LidClosed b false",
            "Power button  present",
            "rtc0 (apple,t6050-pmu-rtc apple,t6041-pmu-rtc) takes wake alarms",
            "apple_cpuidle (menu); suspend-to-idle counters: state1 on 2 CPUs",
            "87%, Discharging",
            'AllowSuspend=no AllowHibernation=no; lid s "ignore"; CanSuspend s "na"',
            "snapper root; watchdogs 1; pstore 0 files",
            "1 registered: macsmc-input",
        ):
            self.assertIn(expected, out)
        self.assertNotIn("section failed", out)
        self.assertNotIn("== ", out, "the screen gets the summary only")

    def test_mailbox_and_full_report(self):
        log, commands = fixture(self.root, mailbox=True)
        _, out = run(self.root, log, commands, extra=("--full",))
        self.assertIn("the loader published the S2R mailbox", out)
        self.assertIn("loader properties in /chosen (names only): aurora,ctxr-exec-window, aurora,s2r-mailbox", out)
        self.assertIn("sleep-related boot arguments: apple_sleep.deep=0 (3 others not shown)", out)
        self.assertIn("apple_sleep.deep = N  (writable at runtime)", out)
        self.assertIn("apple_sleep.pmu_alarm = Y\n", out)
        self.assertIn("macsmc_input.lid_wake_settle_ms = -1  (writable at runtime)", out)
        self.assertIn("before_sleep_cmd = loginctl lock-session | after_sleep_cmd = hyprctl dispatch dpms on", out)
        self.assertNotIn("commented out", out)
        self.assertIn("pci 0000:01:00.0 106b:4434 class 0x028000: driver centauri", out)
        self.assertIn("usb devices: 1 (usb1)", out)
        self.assertIn("card0 driver apple-dcp", out)
        self.assertIn("sleep.conf: # /etc/systemd/sleep.conf | [Sleep] | # /etc/systemd/sleep.conf.d/", out)
        self.assertNotIn("KillUserProcesses", out)
        self.assertNotIn("solid line", out, "word-bounded log filter")

    def test_nothing_private_leaves(self):
        log, commands = fixture(self.root)
        _, screen = run(self.root, log, commands, out=self.out, extra=("--full",))
        folder = Path(self.out) / "sleep-check-20261206-120000"
        for text in (screen, (folder / "report.txt").read_text(), (folder / "facts.json").read_text()):
            for value in PRIVATE:
                self.assertNotIn(value, text)
        self.assertIn("<mac>", screen)
        self.assertIn("SerialNumber <serial>", screen)
        self.assertIn("fsid <id>", screen)
        self.assertIn("[    1.234567] apple-sleep", screen, "host name dropped, time kept")

    def test_read_only_and_saved_once(self):
        log, commands = fixture(self.root)
        before = snapshot(self.root)
        code, screen = run(self.root, log, commands, out=self.out)
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(self.root), before)
        folder = Path(self.out) / "sleep-check-20261206-120000"
        self.assertEqual(sorted(p.name for p in Path(self.out).iterdir()), [folder.name])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["facts.json", "report.txt"])
        self.assertIn(f"Full report: {folder}/report.txt", screen)
        data = json.loads((folder / "facts.json").read_text())
        self.assertEqual(data["facts"]["loader"]["s2r_unavailable"], "no watchdog for the wake's PCIe bring-up")
        self.assertEqual(data["facts"]["lid and power button"]["wakes"], "enabled")
        self.assertNotIn("wakeup_count", (folder / "report.txt").read_text(), "never read: it can block")
        with self.assertRaises(FileExistsError):  # a second run in the same second overwrites nothing
            run(self.root, log, commands, out=self.out)

    def test_an_empty_system_still_reports(self):
        empty_log = os.path.join(self.tmp.name, "empty.log")
        Path(empty_log).write_text("")
        no_commands = os.path.join(self.tmp.name, "none.json")
        Path(no_commands).write_text("{}")
        code, out = run(self.root, empty_log, no_commands, extra=("--full",))
        self.assertEqual(code, 0)
        self.assertNotIn("section failed", out)
        for expected in ("unknown kernel, device tree not found", "pm_test not available",
                         "no word from the loader about S2R", "no sleep driver registered",
                         "no 'Apple SMC power/lid events' device", "no RTC takes wake alarms",
                         "no battery device", "kernel log not readable"):
            self.assertIn(expected, out)


class Guards(unittest.TestCase):
    def test_forbidden_paths_are_never_opened(self):
        with tempfile.TemporaryDirectory() as root:
            fixture(root)
            system = check.System(root)
            for name in ("/proc/device-tree/serial-number", "/proc/mtd", "/var/lib/speakerguardd/state",
                         "/etc/speakerguardd/config", "/sys/class/power_supply/macsmc-battery/serial_number"):
                with self.assertRaises(PermissionError):
                    system.path(name)
                self.assertIsNone(system.read(name))
            self.assertNotIn("serial_number", system.listdir("/sys/class/power_supply/macsmc-battery"))
            self.assertNotIn("/proc/device-tree/serial-number", system.glob("/proc/device-tree/*"))

    def test_blank(self):
        self.assertEqual(check.blank("root=PARTUUID=1234abcd-01 x"), "root=PARTUUID=<id> x")
        self.assertEqual(check.blank("fsid 12345678-1234-1234-1234-123456789abc"), "fsid <id>")
        self.assertEqual(check.blank("addr aa:bb:cc:dd:ee:ff."), "addr <mac>.")
        self.assertEqual(check.blank("SerialNumber: X1Y2, more"), "SerialNumber <serial>, more")
        self.assertEqual(check.blank("U: Uniq=aa-bb"), "U: Uniq=<id>")
        self.assertEqual(check.blank("12:34:56 stays"), "12:34:56 stays")

    def test_bitmaps(self):
        self.assertTrue(check.has_bit(["1"], check.SW_LID))
        self.assertTrue(check.has_bit(["10000000000000", "0"], check.KEY_POWER))
        self.assertFalse(check.has_bit(["0"], check.KEY_POWER))
        self.assertFalse(check.has_bit(None, 0))

    def test_source_writes_only_in_save_and_runs_only_read_only_commands(self):
        tree = ast.parse(TOOL.read_text(), feature_version=(3, 9))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node

        def function_of(node):
            while node in parents:
                node = parents[node]
                if isinstance(node, ast.FunctionDef):
                    return node.name
            return None

        commands = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func) if hasattr(ast, "unparse") else ""
            if name == "open":
                mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                if set(mode) & set("wax+"):
                    self.assertEqual(function_of(node), "save", f"write outside save(): line {node.lineno}")
            if name in ("os.makedirs", "os.mkdir", "os.chown", "os.chmod", "os.remove", "os.unlink", "os.rename",
                        "os.replace", "os.symlink", "os.write", "shutil.rmtree", "shutil.copy", "shutil.move"):
                self.assertEqual(function_of(node), "save", f"{name} outside save(): line {node.lineno}")
            if name.endswith((".write_text", ".write_bytes", ".touch", ".unlink", ".mkdir", ".rename")):
                self.fail(f"{name} at line {node.lineno}")
            if name.startswith("subprocess."):
                self.assertEqual(function_of(node), "run", f"subprocess outside System.run: line {node.lineno}")
            if name.endswith(".run") and len(node.args) >= 2:
                argv = node.args[1]
                if isinstance(argv, ast.List):
                    commands.append([e.value if isinstance(e, ast.Constant) else "*" for e in argv.elts])
        self.assertTrue(commands)
        for argv in commands:
            self.assertIn(argv[0], ("journalctl", "dmesg", "busctl", "systemd-analyze", "systemctl"), argv)
            if argv[0] == "systemctl":
                self.assertIn(argv[1], ("is-enabled", "show"), argv)
            if argv[0] == "busctl":
                self.assertIn(argv[1], ("get-property", "call"), argv)
                if argv[1] == "call":
                    self.assertEqual(argv[-1], "CanSuspend", argv)
            if argv[0] == "systemd-analyze":
                self.assertEqual(argv[1], "cat-config", argv)
        source = TOOL.read_text()
        for never in ("rtcwake", "modprobe", "insmod", "/dev/watchdog", "/dev/input", "systemctl suspend",
                      "loginctl suspend", "ioctl"):
            self.assertNotIn(never, source)

    def test_runs_on_python_3_9(self):
        ast.parse(TOOL.read_text(), feature_version=(3, 9))
        system_python = "/usr/bin/python3"
        if os.path.exists(system_python):
            with tempfile.TemporaryDirectory() as root:
                log, commands = fixture(root)
                done = subprocess.run([system_python, "-I", "-B", str(TOOL), "--root", root, "--kernel-log", log,
                                       "--commands", commands, "--no-save"], capture_output=True, text=True,
                                      timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("takes wake alarms", done.stdout)


class Command(unittest.TestCase):
    def test_line_pins_the_commit_and_the_digest(self):
        data = TOOL.read_bytes()
        line = make.command("a" * 40, data)
        self.assertIn(f"https://raw.githubusercontent.com/nickyrice04/ilinux/{'a' * 40}/{make.PATH}'", line)
        self.assertIn(f"= '{hashlib.sha256(data).hexdigest()}' ]", line)
        for piece in ("--proto '=https'", f"--max-filesize {make.MAX_BYTES}", "ast.parse",
                      'sudo python3 -I -B "$t")', "Stop here."):
            self.assertIn(piece, line)
        self.assertLess(len(data), make.MAX_BYTES)
        self.assertEqual(make.PATH, str(TOOL.relative_to(make.REPO)))

    def test_refusals(self):
        for commit, data in (("abc", b"x"), ("A" * 40, b"x"), ("a" * 40, b""), ("a" * 40, b"x" * make.MAX_BYTES)):
            with self.assertRaises(ValueError):
                make.command(commit, data)

    def test_the_pinned_line_runs_this_tool(self):
        """command.txt is what make_command.py renders for the commit it names, and that commit holds
        this tool byte for byte: change the tool, and the line must be rendered again."""
        pinned = HERE / "command.txt"
        if not pinned.exists():
            self.skipTest("command.txt is rendered after the tool's commit is pushed")
        text = pinned.read_text()
        commits = re.findall(r"/nickyrice04/ilinux/([0-9a-f]{40})/", text)
        self.assertEqual(len(commits), 1)
        self.assertEqual(make.committed(commits[0]), TOOL.read_bytes(), "render command.txt again")
        self.assertEqual(text, make.command(commits[0], TOOL.read_bytes()) + "\n")

    def test_the_line_end_to_end(self):
        """A fake curl serves the tool, or a changed copy; a fake sudo runs it on an empty fixture."""
        for tampered in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                (tmp / "bin").mkdir()
                (tmp / "root").mkdir()
                (tmp / "served").write_bytes(TOOL.read_bytes() + (b"\n# changed\n" if tampered else b""))
                (tmp / "empty.log").write_text("")
                (tmp / "none.json").write_text("{}")
                ran = tmp / "ran"
                fakes = {
                    "curl": '#!/bin/bash\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && '
                            f'{{ cp "{tmp}/served" "$2"; exit 0; }}; shift; done; exit 1\n',
                    "sha256sum": '#!/bin/bash\nexec shasum -a 256 "$@"\n',
                    "sudo": f'#!/bin/bash\ntouch "{ran}"\nexec "$@" --root "{tmp}/root" '
                            f'--kernel-log "{tmp}/empty.log" --commands "{tmp}/none.json" --no-save\n',
                }
                for name, body in fakes.items():
                    (tmp / "bin" / name).write_text(body)
                    (tmp / "bin" / name).chmod(0o755)
                line = make.command("b" * 40, TOOL.read_bytes())
                done = subprocess.run(["/bin/bash", "-c", line], capture_output=True, text=True, timeout=60,
                                      env={"PATH": f"{tmp}/bin:/usr/bin:/bin", "TMPDIR": str(tmp),
                                           "HOME": str(tmp), "LC_ALL": "C"})
                if tampered:
                    self.assertEqual(done.returncode, 1)
                    self.assertIn("Sleep check download or verification failed. Stop here.", done.stderr)
                    self.assertFalse(ran.exists(), "a changed copy never runs")
                else:
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertTrue(ran.exists())
                    self.assertIn("iLinux sleep check (read-only)", done.stdout)
                    self.assertIn("no word from the loader about S2R", done.stdout)
                left = {"bin", "root", "served", "empty.log", "none.json"} | ({"ran"} if not tampered else set())
                self.assertEqual({p.name for p in tmp.iterdir()}, left, "the downloaded copy is removed")


if __name__ == "__main__":
    unittest.main()
