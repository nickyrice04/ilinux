#!/usr/bin/python3
"""Fixture tests for probe.py and perf.py (no live writes, no device nodes, no network).

    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/test_probe.py [-v]

Fixture trees are built under this directory and removed afterwards. An audit hook records every
open, mkdir, unlink, rename, subprocess and socket event while probe or perf code runs; the tests
fail on any write, any /dev path, any forbidden attribute (serial, NQN, MAC, CID, label) or any
connection. perf.py `run` is only exercised on refusal paths; its writer is replaced by a tripwire.
"""
import contextlib
import io
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
TESTS = os.path.dirname(os.path.abspath(__file__))
IO = os.path.dirname(TESTS)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


probe = load("io_probe_under_test", os.path.join(IO, "probe.py"))
perf = load("io_perf_under_test", os.path.join(IO, "perf.py"))
contract_tool = load("io_contract_under_test", os.path.join(IO, "tools", "contract.py"))

# ----------------------------------------------------------------------------- audit
EVENTS = []
RECORDING = [False]
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
WATCH = ("open", "os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.truncate", "os.chmod",
         "subprocess.Popen", "socket.connect", "socket.bind", "shutil.rmtree", "os.symlink", "os.link")


def hook(event, args):
    if RECORDING[0] and event in WATCH:
        EVENTS.append((event, args))


sys.addaudithook(hook)


@contextlib.contextmanager
def audited():
    EVENTS.clear()
    RECORDING[0] = True
    try:
        yield EVENTS
    finally:
        RECORDING[0] = False


def writes(events):
    bad = []
    for ev, args in events:
        if ev == "open":
            path, mode, flags = args
            if (isinstance(mode, str) and re.search(r"[wax+]", mode)) or (isinstance(flags, int) and flags & WRITE_FLAGS):
                bad.append((ev, path))
        elif ev != "open" and not ev.startswith("subprocess"):
            bad.append((ev, args[0] if args else None))
    return bad


FORBIDDEN_FILES = re.compile(r"/(serial|subsysnqn|address|macaddress|cid|manfid|label|hostname|cmdline)$")


def opened(events):
    return [str(a[0]) for e, a in events if e == "open" and isinstance(a[0], (str, bytes, os.PathLike))]


# ----------------------------------------------------------------------------- fixture
SECRETS = ("S3CRETSERIAL", "nqn.2014-08.secret", "aa:bb:cc:dd:ee:ff", "12:34:56:78:9a:bc", "0123456789abcdef0cid",
           "4f2d6c1e-0b6b-4d7e-9a3e-2b1c0d9e8f7a", "MYLABEL", "Sam's Earbuds", "planted-user", "HomeNetSSID")


def jlog(*messages, prio=4, banner=True):
    """journalctl -o json lines as the probe reads them: two notice lines (boot banner, command line with
    a planted UUID) prove the journal is readable; messages follow at `prio`."""
    rows = []
    if banner:
        rows += [("5", "Linux version 7.3.0-1-58-ARCH (builder@build) (clang 23) #1 SMP PREEMPT_DYNAMIC"),
                 ("5", f"Kernel command line: root=UUID={SECRETS[5]} rw quiet")]
    rows += [(str(prio), m) for m in messages]
    return "".join(json.dumps({"PRIORITY": pr, "MESSAGE": m, "_BOOT_ID": "0" * 32, "__CURSOR": "s=0"}) + "\n"
                   for pr, m in rows)


def note(build_id_hex):
    desc = bytes.fromhex(build_id_hex)
    return struct.pack("<III", 4, len(desc), 3) + b"GNU\0" + desc


class Fixture:
    """A minimal J716c sysfs/procfs tree for one build, with planted secrets the probe must not leak."""

    def __init__(self, build="58"):
        self.root = tempfile.mkdtemp(prefix=".fixture-", dir=TESTS)
        self.build = build
        self.make()

    def w(self, rel, data):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else (data + "\n").encode())

    def ln(self, rel, target):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.lexists(path):
            os.unlink(path)
        os.symlink(target, path)

    def rm(self, rel):
        path = os.path.join(self.root, rel)
        if os.path.islink(path) or os.path.isfile(path):
            os.unlink(path)
        else:
            shutil.rmtree(path)

    def make(self):
        b = self.build
        self.w("proc/sys/kernel/osrelease", f"7.3.0-1-{b}-ARCH")
        self.w("sys/firmware/devicetree/base/compatible", b"apple,j716c\0apple,t6050\0apple,arm-platform\0")
        self.w("sys/kernel/notes", note(probe.KERNEL_IDS[b]))
        for m in sorted(set(probe.REQUIRED_MODULES) | set(probe.MODULE_IDS[b])):
            self.w(f"sys/module/{m}/initstate", "live")
            self.w(f"sys/module/{m}/notes/.note.gnu.build-id",
                   note(probe.MODULE_IDS[b].get(m, "ab" * 20)))
        # xHCI: 58 core built in, 79 core modular; platform glue a module in both
        self.w("sys/module/xhci_hcd/parameters/quirks", "0")
        if b == "79":
            self.w("sys/module/xhci_hcd/initstate", "live")
        self.w("sys/module/xhci_plat_hcd/initstate", "live")
        # NVMe
        c = "sys/class/nvme/nvme0"
        self.ln(f"{c}/device/driver", "../../../bus/platform/drivers/nvme-apple")
        for k, v in dict(transport="apple-nvme", state="live", firmware_rev="241.40.4", queue_count="2",
                         io_timeout="30000", serial=SECRETS[0], subsysnqn=SECRETS[1], model="APPLE SSD AP2048Z").items():
            self.w(f"{c}/{k}", v)
        for n, size in (("nvme0n1", 3908420240), ("nvme0n2", 6144), ("nvme0n3", 262144)):
            os.makedirs(os.path.join(self.root, c, n), exist_ok=True)
            q = f"sys/block/{n}/queue"
            self.w(f"sys/block/{n}/size", str(size))
            self.w(f"sys/block/{n}/ro", "0")
            self.w(f"sys/block/{n}/stat", "1 0 2 3 4 0 5000 6 0 7 8 0 0 0 0 0 0")
            self.w(f"{q}/logical_block_size", "4096")
            self.w(f"{q}/write_cache", "write back")
            self.w(f"{q}/fua", "0")
            self.w(f"{q}/discard_max_bytes", "2199023255040")
            self.w(f"{q}/scheduler", "none [kyber] mq-deadline")
        # mounts: allowlisted ones plus a removable disk with a personal label
        self.mounts = [
            "/dev/nvme0n1p4 / btrfs rw,noatime,compress=zstd:3,ssd,discard=async,space_cache=v2,subvolid=256,subvol=/@ 0 0",
            "/dev/nvme0n1p4 /home btrfs rw,noatime,compress=zstd:3,ssd,discard=async,space_cache=v2,subvol=/@home 0 0",
            "/dev/nvme0n1p4 /.snapshots btrfs rw,noatime,compress=zstd:3,ssd,discard=async,subvol=/@snapshots 0 0",
            "/dev/nvme0n1p3 /boot/efi vfat rw,relatime,fmask=0077,dmask=0077,errors=remount-ro 0 0",
            f"/dev/sda1 /run/media/{SECRETS[8]}/{SECRETS[6]} exfat rw,nosuid,uid=1000 0 0",
            "proc /proc proc rw,nosuid 0 0"]
        self.write_mounts()
        # btrfs (fsid directory is a UUID)
        f = f"sys/fs/btrfs/{SECRETS[5]}"
        os.makedirs(os.path.join(self.root, "sys/fs/btrfs/features"), exist_ok=True)
        self.w(f"{f}/label", SECRETS[6])
        self.w(f"{f}/devinfo/1/error_stats", "write_errs 0\nread_errs 0\nflush_errs 0\ncorruption_errs 0\ngeneration_errs 0")
        self.w(f"{f}/devinfo/1/missing", "0")
        self.w(f"{f}/devinfo/1/writeable", "1")
        self.w(f"{f}/commit_stats", "commits 124\nlast_commit_ms 49\nmax_commit_ms 98\ntotal_commit_ms 3000")
        self.w(f"{f}/devices/nvme0n1p4/size", str(900 * (1 << 30) // 512))
        for k, tot, used in (("data", 242674040832, 240054902784), ("metadata", 2147483648, 1926119424),
                             ("system", 33554432, 49152)):
            self.w(f"{f}/allocation/{k}/total_bytes", str(tot))
            self.w(f"{f}/allocation/{k}/bytes_used", str(used))
        # PCIe
        pci = {"0000:00:00.0": ("0x060400", None, "pcieport"), "0000:00:01.0": ("0x060400", None, "pcieport"),
               "0000:01:00.0": ("0xff0000", "control@0,0", "apple_centauri_t6050"),
               "0000:01:00.1": ("0x0d2000", "wifi@0,1", None),
               "0000:01:00.2": ("0x0d1100", "bluetooth@0,2", "btcentauri_t6050"),
               "0000:02:00.0": ("0x080501", "mmc@0,0", "sdhci-pci")}
        for d, (cls, node, drv) in pci.items():
            base = f"sys/bus/pci/devices/{d}"
            self.w(f"{base}/class", cls)
            if node:
                self.ln(f"{base}/of_node", f"../../../../firmware/devicetree/base/soc/pcie/port/{node}")
            if drv:
                self.ln(f"{base}/driver", f"../../../bus/pci/drivers/{drv}")
            for k in ("correctable", "fatal", "nonfatal"):
                tot = {"correctable": "TOTAL_ERR_COR", "fatal": "TOTAL_ERR_FATAL", "nonfatal": "TOTAL_ERR_NONFATAL"}[k]
                self.w(f"{base}/aer_dev_{k}", f"RxErr 0\n{tot} 0")
            self.w(f"{base}/current_link_speed", "8.0 GT/s PCIe")
            self.w(f"{base}/max_link_speed", "8.0 GT/s PCIe")
            self.w(f"{base}/current_link_width", "1")
            self.w(f"{base}/max_link_width", "1")
        # Wi-Fi, Bluetooth, rfkill
        n = "sys/class/net/wlp1s0f0"
        os.makedirs(os.path.join(self.root, n, "phy80211"), exist_ok=True)
        self.ln(f"{n}/device/driver", "../../../bus/pci/drivers/apple_centauri_t6050")
        self.w(f"{n}/address", SECRETS[2])
        self.w(f"{n}/operstate", "up")
        self.w("sys/class/ieee80211/phy0/macaddress", SECRETS[2])
        self.ln("sys/class/bluetooth/hci0/device/driver", "../../../bus/pci/drivers/btcentauri_t6050")
        self.w("sys/class/bluetooth/hci0/address", SECRETS[3])
        for i, (t, name) in enumerate((("wlan", "phy0"), ("bluetooth", "hci0"))):
            r = f"sys/class/rfkill/rfkill{i}"
            self.w(f"{r}/type", t)
            self.w(f"{r}/name", name)
            self.w(f"{r}/soft", "0")
            self.w(f"{r}/hard", "0")
        # SD reader
        self.ln("sys/class/mmc_host/mmc0/device/driver", "../../../bus/pci/drivers/sdhci-pci")
        self.w("sys/class/mmc_host/mmc0/mmc0:aaaa/cid", SECRETS[4])
        self.w("sys/class/mmc_host/mmc0/mmc0:aaaa/serial", SECRETS[0])
        # USB / Type-C via the readiness layout
        dt = "sys/firmware/devicetree/base/soc@200000000"
        for addr in ("b02280000", "b02a80000"):
            self.w(f"{dt}/usb@{addr}/compatible", b"apple,t6050-dwc3\0apple,dwc3\0")
            self.w(f"{dt}/usb@{addr}/status", b"okay\0")
            self.ln(f"sys/bus/platform/devices/{addr}.usb/driver", "../../../bus/platform/drivers/dwc3-apple")
        for p in range(4):
            t = f"sys/class/typec/port{p}"
            self.ln(f"{t}/device/driver", "../../../bus/i2c/drivers/sn201202x")
            self.w(f"{t}/data_role", "host [device]" if p else "[device]")  # port0: charger (live 58)
            self.w(f"{t}/power_role", "source [sink]" if p else "[sink]")
            for a in range(2):
                os.makedirs(os.path.join(self.root, t, f"port{p}.{a}"), exist_ok=True)
        os.makedirs(os.path.join(self.root, "sys/class/typec/port0-partner"), exist_ok=True)
        # input: SMC lid, MTP keyboard and touchpad, jack; one external Bluetooth device with a personal name
        self.input(0, "soc@200000000/28c600000.smc/macsmc-input", "Apple SMC power/lid events", "macsmc-input",
                   "1", 64, ["ID_INPUT=1", "ID_INPUT_SWITCH=1"])
        hid = "soc@200000000/294b14000.fifo/294b30000.input/0019:05AC:035A"
        self.input(6, f"{hid}.0003", "Apple MTP keyboard", "apple", "0", 66,
                   ["ID_INPUT=1", "ID_INPUT_KEY=1", "ID_INPUT_KEYBOARD=1"])
        self.input(7, f"{hid}.0002", "Apple MTP multi-touch", "magicmouse", "0", 67,
                   ["ID_INPUT=1", "ID_INPUT_TOUCHPAD=1", "ID_INPUT_TOUCHPAD_INTEGRATION=internal"])
        self.input(9, "sound/sound/card1", "MacBook Pro J716 Headphone Jack", None, "14", 69, ["ID_INPUT=1"])
        self.input(12, "virtual/misc/uhid/0005:004C:200E.0009", SECRETS[7], "hid-generic", "0", 72,
                   ["ID_INPUT=1", "ID_INPUT_KEY=1"], platform=False)
        # power context (perf gates)
        self.w("sys/class/power_supply/macsmc-ac/online", "1")
        self.w("sys/class/power_supply/macsmc-battery/present", "1")
        self.w("sys/class/power_supply/macsmc-battery/capacity", "100")
        self.w("sys/class/hwmon/hwmon3/name", "macsmc_soc_die")
        self.w("sys/class/hwmon/hwmon3/temp1_input", "45000")
        self.w("proc/pressure/io", "some avg10=0.00 avg60=0.00 avg300=0.00 total=1\nfull avg10=0.00 avg60=0.00")
        self.w("proc/uptime", "3600.00 3000.00")
        self.w("proc/loadavg", "0.10 0.10 0.10 1/500 1234")
        self.w("proc/cmdline", f"root=UUID={SECRETS[5]} rw quiet")
        self.w("etc/hostname", SECRETS[8])

    def input(self, n, path, name, driver, sw, minor, udev, platform=True):
        dev = f"sys/devices/{'platform/' if platform else ''}{path}/input/input{n}"
        self.w(f"{dev}/name", name)
        self.w(f"{dev}/capabilities/sw", sw)
        if driver:
            self.ln(f"{dev}/device/driver", f"../../../../bus/hid/drivers/{driver}")
        self.w(f"{dev}/event{n}/dev", f"13:{minor}")
        self.ln(f"sys/class/input/input{n}", os.path.relpath(os.path.join(self.root, dev),
                                                             os.path.join(self.root, "sys/class/input")))
        self.w(f"run/udev/data/c13:{minor}", "\n".join(f"E:{u}" for u in udev) + "\nG:power-switch")

    def write_mounts(self):
        self.w("proc/self/mounts", "\n".join(self.mounts))

    def close(self):
        shutil.rmtree(self.root)


def run_probe(root, journal=None, argv=(), live_journal=False):
    """journal: fixture text for --journal-file (default: a clean, readable log); live_journal=True uses
    probe.run_journalctl instead (tests replace it, so no process is started)."""
    if journal is None and not live_journal:
        journal = jlog()
    jf = None
    if journal is not None and not live_journal:
        jf = os.path.join(root, "journal.txt")
        with open(jf, "w") as f:
            f.write(journal)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), audited() as ev:
        code = probe.main(["--root", root] + (["--journal-file", jf] if jf else []) + list(argv))
        events = list(ev)
    doc = json.loads(out.getvalue())
    return code, doc, events, out.getvalue()


def status(doc, cid):
    return next((c["status"] for c in doc["checks"] if c["id"] == cid), None)


def value(doc, cid):
    return next((c.get("value") for c in doc["checks"] if c["id"] == cid), None)


def core_ids(doc):
    return [c["id"] for c in doc["checks"] if c["id"] not in probe.OPTIONAL_CHECKS]


EXPECTED_IDS = ["kernel.identity", "kernel.io_modules", "storage.nvme_controller", "storage.nvme_firmware",
                "storage.nvme_namespaces", "storage.nvme_queue", "fs.root", "fs.root_options", "fs.readonly_mounts",
                "fs.efi", "fs.btrfs_errors", "fs.btrfs_space", "fs.btrfs_commit", "pcie.aer", "pcie.endpoints",
                "wifi.driver", "bluetooth.driver", "wifi.rfkill", "bluetooth.rfkill", "sd.controller", "typec.ports",
                "usb.controllers", "usb.xhci", "input.keyboard", "input.touchpad", "input.lid_switch",
                "journal.io_errors"]


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture("58")

    def tearDown(self):
        self.fx.close()

    def assert_clean(self, events, text):
        self.assertEqual(writes(events), [], "probe wrote or changed something")
        self.assertFalse([p for p in opened(events) if p.startswith("/dev/") or "/dev/" in p.replace(self.fx.root, "")])
        self.assertFalse([p for p in opened(events) if FORBIDDEN_FILES.search(p)], "read a forbidden attribute")
        self.assertFalse([e for e, _ in events if e.startswith(("socket", "subprocess"))])
        for s in SECRETS:
            self.assertNotIn(s, text, f"leaked {s!r}")
        self.assertNotIn("05AC", text)

    def test_58_pass_and_contract(self):
        code, doc, ev, text = run_probe(self.fx.root)
        self.assertEqual((code, doc["exit"], doc["verdict"]), (0, 0, "pass"), [c for c in doc["checks"] if c["status"] == "fail"])
        self.assertEqual([c["id"] for c in doc["checks"]], EXPECTED_IDS)
        self.assertEqual(doc["schema"], "eyelinux.bridge79.io.probe/1")
        self.assertEqual(doc["input"]["external"], {"usb": 0, "bluetooth": 1, "other": 0})
        self.assertEqual(status(doc, "pcie.endpoints"), "pass")
        self.assertLess(doc["elapsed_ms"], 2000)
        self.assert_clean(ev, text)

    def test_79_pass(self):
        self.fx.close()
        self.fx = Fixture("79")
        code, doc, ev, text = run_probe(self.fx.root)
        self.assertEqual(code, 0, [c for c in doc["checks"] if c["status"] != "pass"])
        self.assertEqual(doc["kernel"]["build"], "79")
        self.assertTrue(any("79 btrfs" in u for u in doc["untested"]))
        self.assert_clean(ev, text)

    def test_expect_mismatch(self):
        code, doc, _, _ = run_probe(self.fx.root, argv=["--expect", "79"])
        self.assertEqual((code, status(doc, "kernel.build")), (1, "fail"))

    def regress(self, mutate, cid, want="fail", journal=None):
        mutate(self.fx)
        code, doc, ev, text = run_probe(self.fx.root, journal)
        self.assertEqual(status(doc, cid), want, json.dumps([c for c in doc["checks"] if c["id"] == cid]))
        self.assertEqual(core_ids(doc), EXPECTED_IDS, "check contract broken on a regression path")
        self.assertEqual(code, 1 if want == "fail" else 0)
        self.assert_clean(ev, text)
        return doc

    def test_regressions(self):
        cases = [
            ("nvme resetting", lambda f: f.w("sys/class/nvme/nvme0/state", "resetting"), "storage.nvme_controller"),
            ("nvme rebound", lambda f: f.ln("sys/class/nvme/nvme0/device/driver", "../nvme"), "storage.nvme_controller"),
            ("namespace ro", lambda f: f.w("sys/block/nvme0n1/ro", "1"), "storage.nvme_namespaces"),
            ("namespace gone", lambda f: f.rm("sys/class/nvme/nvme0/nvme0n3"), "storage.nvme_namespaces"),
            ("no flush", lambda f: f.w("sys/block/nvme0n1/queue/write_cache", "write through"), "storage.nvme_queue"),
            ("no discard", lambda f: f.w("sys/block/nvme0n1/queue/discard_max_bytes", "0"), "storage.nvme_queue"),
            ("fua trusted", lambda f: f.w("sys/block/nvme0n1/queue/fua", "1"), "storage.nvme_queue"),
            ("root ro", lambda f: (f.mounts.__setitem__(0, f.mounts[0].replace(" rw,", " ro,")), f.write_mounts()),
             "fs.root"),
            ("home ro", lambda f: (f.mounts.__setitem__(1, f.mounts[1].replace(" rw,", " ro,")), f.write_mounts()),
             "fs.readonly_mounts"),
            ("btrfs write errors", lambda f: f.w(f"sys/fs/btrfs/{SECRETS[5]}/devinfo/1/error_stats",
                                                 "write_errs 3\nread_errs 0\ncorruption_errs 0"), "fs.btrfs_errors"),
            ("btrfs device missing", lambda f: f.w(f"sys/fs/btrfs/{SECRETS[5]}/devinfo/1/missing", "1"),
             "fs.btrfs_errors"),
            ("btrfs enospc", lambda f: (f.w(f"sys/fs/btrfs/{SECRETS[5]}/devices/nvme0n1p4/size",
                                            str((244855078912 + (512 << 20)) // 512)),
                                        f.w(f"sys/fs/btrfs/{SECRETS[5]}/allocation/metadata/bytes_used",
                                            str(2100000000))), "fs.btrfs_space"),
            ("aer fatal", lambda f: f.w("sys/bus/pci/devices/0000:02:00.0/aer_dev_fatal", "TOTAL_ERR_FATAL 1"),
             "pcie.aer"),
            ("wifi function lost", lambda f: f.rm("sys/bus/pci/devices/0000:01:00.0/driver"), "pcie.endpoints"),
            ("wifi netdev gone", lambda f: f.rm("sys/class/net/wlp1s0f0"), "wifi.driver"),
            ("wifi hard blocked", lambda f: f.w("sys/class/rfkill/rfkill0/hard", "1"), "wifi.rfkill"),
            ("bt gone", lambda f: f.rm("sys/class/bluetooth/hci0"), "bluetooth.driver"),
            ("bt rfkill gone", lambda f: f.rm("sys/class/rfkill/rfkill1"), "bluetooth.rfkill"),
            ("sd unbound", lambda f: f.rm("sys/class/mmc_host/mmc0/device/driver"), "sd.controller"),
            ("typec port lost", lambda f: f.rm("sys/class/typec/port3"), "typec.ports"),
            ("altmode lost", lambda f: f.rm("sys/class/typec/port1/port1.1"), "typec.ports"),
            ("dwc3 unbound", lambda f: f.rm("sys/bus/platform/devices/b02a80000.usb/driver"), "usb.controllers"),
            ("xhci glue missing", lambda f: f.rm("sys/module/xhci_plat_hcd"), "usb.xhci"),
            ("host partner, no bus", lambda f: (f.w("sys/class/typec/port2/data_role", "[host] device"),
                                                os.makedirs(os.path.join(f.root, "sys/class/typec/port2-partner"))),
             "usb.controllers"),
            ("keyboard lost", lambda f: f.rm("sys/class/input/input6"), "input.keyboard"),
            ("touchpad untagged", lambda f: f.w("run/udev/data/c13:67", "E:ID_INPUT=1\nE:ID_INPUT_MOUSE=1"),
             "input.touchpad"),
            ("touchpad external", lambda f: f.w("run/udev/data/c13:67", "E:ID_INPUT_TOUCHPAD=1\n"
                                                "E:ID_INPUT_TOUCHPAD_INTEGRATION=external"), "input.touchpad"),
            ("lid lost", lambda f: f.w("sys/devices/platform/soc@200000000/28c600000.smc/macsmc-input/input/input0/"
                                       "capabilities/sw", "0"), "input.lid_switch"),
            ("module from another build", lambda f: f.w("sys/module/nvme_apple/notes/.note.gnu.build-id",
                                                        note("cd" * 20)) if probe.MODULE_IDS["58"] else
             f.rm("sys/module/nvme_apple"), "kernel.io_modules"),
            ("kernel id", lambda f: f.w("sys/kernel/notes", note("00" * 20)), "kernel.identity"),
        ]
        for name, mutate, cid in cases:
            with self.subTest(name):
                self.fx.close()
                self.fx = Fixture("58")
                self.regress(mutate, cid)

    def test_79_xhci_core_builtin_is_regression(self):
        self.fx.close()
        self.fx = Fixture("79")
        self.regress(lambda f: f.rm("sys/module/xhci_hcd/initstate"), "usb.xhci")

    def test_journal(self):
        cases = [("nvme nvme0: I/O tag 12 (3000) QID 1 timeout, reset controller", "fail"),
                 ("BTRFS error (device nvme0n1p4): bdev /dev/nvme0n1p4 errs: wr 1, rd 0, flush 0, corrupt 0", "fail"),
                 ("pcieport 0000:00:01.0: AER: Uncorrected (Non-Fatal) error message received", "fail"),
                 ("mmc0: Timeout waiting for hardware interrupt.", "warn"),
                 ("nvme-apple 45dcc0000.nvme: refusing queue setup with unresolved M5 shutdown", "fail"),
                 ("btcentauri_t6050 0000:01:00.2: Dropping malformed event (ring=7 head=1 tail=2 len=3 plen=4)", "warn"),
                 ("apple-pcie 590000000.pcie: port /soc/pcie/pci@1,0 not back after the deep sleep: -110", "warn"),
                 ("apple_centauri_t6050 0000:01:00.0: firmware crash, restarting", "warn")]
        for line, want in cases:
            with self.subTest(line):
                code, doc, ev, text = run_probe(self.fx.root, jlog(line))
                self.assertEqual(status(doc, "journal.io_errors"), want)
                self.assertEqual(code, 1 if want == "fail" else 0)
        code, doc, _, text = run_probe(self.fx.root, jlog(f"brcmfmac: connected to {SECRETS[9]} bssid {SECRETS[2]} "
                                                          "centauri error"))
        self.assertNotIn(SECRETS[9], text)
        self.assertNotIn(SECRETS[2], text)
        code, doc, _, text = run_probe(self.fx.root, jlog(f"input: {SECRETS[7]} as /devices/virtual/misc/uhid/"
                                                          "0005:004C:200E.0009/input/input12 dockchannel error",
                                                          f"hid-magicmouse 0005:004C:0269.000A: [{SECRETS[7]}] timeout"))
        self.assertEqual(status(doc, "journal.io_errors"), "warn")
        self.assertNotIn(SECRETS[7], text)
        self.assertNotIn("004C", text)

    def test_soft_states_warn_not_fail(self):
        for name, mutate, cid in [
                ("wifi soft block", lambda f: f.w("sys/class/rfkill/rfkill0/soft", "1"), "wifi.rfkill"),
                ("firmware update", lambda f: f.w("sys/class/nvme/nvme0/firmware_rev", "250.1.0"),
                 "storage.nvme_firmware"),
                ("wifi@0,1 bound", lambda f: f.ln("sys/bus/pci/devices/0000:01:00.1/driver", "../x/apple_centauri"),
                 "pcie.endpoints"),
                ("aer corrected", lambda f: f.w("sys/bus/pci/devices/0000:01:00.0/aer_dev_correctable",
                                                "TOTAL_ERR_COR 4"), "pcie.aer"),
                ("slow commit", lambda f: f.w(f"sys/fs/btrfs/{SECRETS[5]}/commit_stats", "max_commit_ms 9000"),
                 "fs.btrfs_commit"),
                ("efi unmounted", lambda f: (f.mounts.pop(3), f.write_mounts()), "fs.efi")]:
            with self.subTest(name):
                self.fx.close()
                self.fx = Fixture("58")
                self.regress(mutate, cid, "warn")

    def test_unavailable(self):
        for name, mutate in [("other board", lambda f: f.w("sys/firmware/devicetree/base/compatible", b"apple,j414s\0")),
                             ("other kernel", lambda f: f.w("proc/sys/kernel/osrelease", "7.4.0-1-90-ARCH"))]:
            with self.subTest(name):
                self.fx.close()
                self.fx = Fixture("58")
                mutate(self.fx)
                code, doc, _, _ = run_probe(self.fx.root)
                self.assertEqual((code, doc["verdict"]), (2, "unavailable"))

    def test_internal_error_and_budget_are_unavailable(self):
        orig = probe.Probe.storage
        probe.Probe.storage = lambda self, b: 1 / 0
        try:
            code, doc, _, _ = run_probe(self.fx.root)
        finally:
            probe.Probe.storage = orig
        self.assertEqual((code, doc["unavailable"]), (2, ["internal error: ZeroDivisionError"]))
        budget = probe.BUDGET_S
        probe.BUDGET_S = 0.001
        orig = probe.Probe.inputs
        probe.Probe.inputs = lambda self: time.sleep(0.2)
        try:
            code, doc, _, _ = run_probe(self.fx.root)
        finally:
            probe.BUDGET_S, probe.Probe.inputs = budget, orig
        self.assertEqual(code, 2)
        self.assertIn("time budget", doc["unavailable"][0])

    def test_links_opt_in(self):
        _, doc, _, _ = run_probe(self.fx.root)
        self.assertIsNone(status(doc, "pcie.links"))
        self.assertNotIn("link", doc["pcie"]["0000:02:00.0"])
        self.fx.w("sys/bus/pci/devices/0000:02:00.0/current_link_speed", "2.5 GT/s PCIe")
        self.fx.w("sys/bus/pci/devices/0000:02:00.0/max_link_speed", "5.0 GT/s PCIe")
        code, doc, _, _ = run_probe(self.fx.root, argv=["--links"])
        self.assertEqual((code, status(doc, "pcie.links")), (0, "warn"))


class ContractTests(unittest.TestCase):
    """The lane contract: exactly these 27 checks, in this order, all `pass` on clean 58 and 79."""

    def test_ids_pinned(self):
        self.assertEqual(len(EXPECTED_IDS), 27)
        self.assertEqual(list(probe.CHECK_IDS), EXPECTED_IDS)
        self.assertEqual(set(probe.OPTIONAL_CHECKS), {"kernel.build", "pcie.links"})
        self.assertEqual(probe.SCHEMA, "eyelinux.bridge79.io.probe/1")
        for b in ("58", "79"):
            self.assertLessEqual(set(probe.REQUIRED_MODULES), set(probe.MODULE_IDS[b]), b)
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{40}", h) for h in probe.MODULE_IDS[b].values()))
        self.assertEqual(set(probe.MODULE_IDS["79"]) - set(probe.MODULE_IDS["58"]), {"xhci_hcd", "xhci_pci"})

    def test_evidence_contract_is_current(self):
        with open(os.path.join(IO, "evidence", "contract.json")) as f:
            saved = json.load(f)
        self.assertEqual(saved, json.loads(json.dumps(contract_tool.build(probe))))

    def test_clean_58_and_79(self):
        for b in ("58", "79"):
            with self.subTest(b):
                fx = Fixture(b)
                try:
                    code, doc, ev, text = run_probe(fx.root)
                finally:
                    fx.close()
                self.assertEqual((code, doc["exit"], doc["verdict"]), (0, 0, "pass"))
                self.assertEqual([(c["id"], c["status"]) for c in doc["checks"]], [(i, "pass") for i in EXPECTED_IDS])
                self.assertEqual(doc["counts"], {"pass": 27, "fail": 0, "warn": 0, "untested": 0, "skip": 0})
                expect = {c["id"]: c.get("expect") for c in doc["checks"]}
                self.assertEqual(expect["kernel.identity"], probe.KERNEL_IDS[b])
                self.assertEqual(expect["usb.xhci"], probe.XHCI_EXPECT[b])
                self.assertEqual(value(doc, "usb.xhci"), probe.XHCI_EXPECT[b])
                self.assertEqual(doc["kernel"]["uptime_s"], 3600.0)
                self.assertEqual(doc["kernel"]["build"], b)
                self.assertEqual(sorted(doc["kernel"]["io_modules_loaded"]), sorted(probe.MODULE_IDS[b]))
                self.assertEqual((doc["journal"]["state"], doc["journal"]["boot_banner"]), ("clean", True))
                self.assertEqual(doc["schema"], "eyelinux.bridge79.io.probe/1")

    def test_optional_checks_positions(self):
        for b in ("58", "79"):
            fx = Fixture(b)
            try:
                code, doc, _, _ = run_probe(fx.root, argv=["--expect", b, "--links"])
            finally:
                fx.close()
            ids = [c["id"] for c in doc["checks"]]
            self.assertEqual(code, 0)
            self.assertEqual(ids[0], "kernel.build")
            self.assertEqual(ids[ids.index("pcie.endpoints") + 1], "pcie.links")
            self.assertEqual(core_ids(doc), EXPECTED_IDS)
            self.assertEqual(len(ids), 29)

    def test_contract_violation_is_unavailable(self):
        orig = probe.Probe.sd
        probe.Probe.sd = lambda self: {"hosts": 0, "drivers": [], "card_present": False}  # emits no check
        fx = Fixture("58")
        try:
            code, doc, _, _ = run_probe(fx.root)
        finally:
            probe.Probe.sd = orig
            fx.close()
        self.assertEqual((code, doc["verdict"], doc["unavailable"]), (2, "unavailable", ["internal error: check contract"]))


class ModuleNoteTests(unittest.TestCase):
    """Loaded, pinned, modular drivers must carry a readable GNU build-id note equal to the pin."""

    def io_modules(self, build, mutate):
        fx = Fixture(build)
        try:
            mutate(fx)
            code, doc, ev, _ = run_probe(fx.root)
        finally:
            fx.close()
        self.assertEqual(writes(ev), [])
        self.assertEqual(core_ids(doc), EXPECTED_IDS)
        return code, status(doc, "kernel.io_modules"), value(doc, "kernel.io_modules"), doc

    def test_refused(self):
        x = "sys/module/xhci_hcd/notes/.note.gnu.build-id"
        cases = [
            ("79 xhci_hcd note missing", "79", lambda f: f.rm(x), {"notes_missing": ["xhci_hcd"]}),
            ("79 xhci_hcd notes dir missing", "79", lambda f: f.rm("sys/module/xhci_hcd/notes"),
             {"notes_missing": ["xhci_hcd"]}),
            ("79 xhci_hcd note empty", "79", lambda f: f.w(x, b""), {"notes_unreadable": ["xhci_hcd"]}),
            ("79 xhci_hcd note garbage", "79", lambda f: f.w(x, b"\x07not a note at all"),
             {"notes_unreadable": ["xhci_hcd"]}),
            ("79 xhci_hcd note truncated id", "79", lambda f: f.w(x, note("ab" * 10)),
             {"notes_unreadable": ["xhci_hcd"]}),
            ("79 xhci_hcd note is not GNU", "79",
             lambda f: f.w(x, struct.pack("<III", 6, 20, 3) + b"Linux\0\0\0" + b"\x01" * 20),
             {"notes_unreadable": ["xhci_hcd"]}),
            ("79 xhci_hcd from another build", "79", lambda f: f.w(x, note("cd" * 20)),
             {"different_build": ["xhci_hcd"]}),
            ("79 xhci_hcd carries the 58 id of xhci_plat_hcd", "79",
             lambda f: f.w(x, note(probe.MODULE_IDS["58"]["xhci_plat_hcd"])), {"different_build": ["xhci_hcd"]}),
            ("79 xhci_hcd built in", "79", lambda f: f.rm("sys/module/xhci_hcd/initstate"),
             {"not_modular": ["xhci_hcd"]}),
            ("79 xhci_pci note missing", "79", lambda f: f.rm("sys/module/xhci_pci/notes"),
             {"notes_missing": ["xhci_pci"]}),
            ("79 xhci_plat_hcd note missing", "79",
             lambda f: f.rm("sys/module/xhci_plat_hcd/notes/.note.gnu.build-id"), {"notes_missing": ["xhci_plat_hcd"]}),
            ("58 nvme_apple note missing", "58", lambda f: f.rm("sys/module/nvme_apple/notes/.note.gnu.build-id"),
             {"notes_missing": ["nvme_apple"]}),
            ("58 required driver not loaded", "58", lambda f: f.rm("sys/module/hid_apple"), {"missing": ["hid_apple"]}),
            ("58 two problems at once", "58", lambda f: (f.rm("sys/module/btrfs/notes"),
                                                       f.w("sys/module/dwc3/notes/.note.gnu.build-id", note("ee" * 20))),
             {"notes_missing": ["btrfs"], "different_build": ["dwc3"]}),
        ]
        for name, build, mutate, want in cases:
            with self.subTest(name):
                code, st, val, _ = self.io_modules(build, mutate)
                self.assertEqual((code, st, val), (1, "fail", want))

    def test_unreadable_by_permission(self):
        if os.geteuid() == 0:
            self.skipTest("root reads mode 000 files")
        code, st, val, _ = self.io_modules("79", lambda f: os.chmod(
            os.path.join(f.root, "sys/module/xhci_hcd/notes/.note.gnu.build-id"), 0))
        self.assertEqual((code, st, val), (1, "fail", {"notes_unreadable": ["xhci_hcd"]}))

    def test_not_refused(self):
        cases = [("79 pinned xhci_pci not loaded", "79", lambda f: f.rm("sys/module/xhci_pci")),
                 ("58 pinned mmc_block not loaded", "58", lambda f: f.rm("sys/module/mmc_block")),
                 ("58 built-in xhci_hcd has no notes and no pin", "58", lambda f: None),
                 ("unpinned built-in module dir", "58", lambda f: f.w("sys/module/foo/parameters/bar", "1"))]
        for name, build, mutate in cases:
            with self.subTest(name):
                code, st, _, doc = self.io_modules(build, mutate)
                self.assertEqual((code, st), (0, "pass"))

    def test_kernel_notes(self):
        for name, mutate, want in [("missing", lambda f: f.rm("sys/kernel/notes"), "missing"),
                                   ("garbage", lambda f: f.w("sys/kernel/notes", b"\0" * 7), "unreadable")]:
            with self.subTest(name):
                fx = Fixture("79")
                try:
                    mutate(fx)
                    code, doc, _, _ = run_probe(fx.root)
                finally:
                    fx.close()
                self.assertEqual((code, status(doc, "kernel.identity"), value(doc, "kernel.identity")), (1, "fail", want))


class JournalStateTests(unittest.TestCase):
    """A journal that could not be read is `skip` with its state, never a clean `pass`."""

    def setUp(self):
        self.fx = Fixture("58")
        self.orig = probe.run_journalctl

    def tearDown(self):
        probe.run_journalctl = self.orig
        self.fx.close()

    def live(self, result):
        def fake():
            if isinstance(result, BaseException):
                raise result
            return result
        probe.run_journalctl = fake
        return run_probe(self.fx.root, live_journal=True)

    def test_states(self):
        leak = "/var/log/journal/0123456789abcdef0123456789abcdef/system.journal"
        cases = [
            ("clean", (0, jlog(), ""), "pass", "clean", 0),
            ("findings", (0, jlog("nvme nvme0: I/O tag 1 QID 1 timeout, reset controller"), ""), "fail", "findings", 1),
            ("warn findings", (0, jlog("mmc0: Timeout waiting for hardware interrupt."), ""), "warn", "findings", 0),
            ("empty, exit 0", (0, "", ""), "skip", "no_access", 0),
            ("hint, exit 0", (0, "", "Hint: You are currently not seeing messages from other users and the system."),
             "skip", "no_access", 0),
            ("permissions, exit 1", (1, "", "No journal files were opened due to insufficient permissions."),
             "skip", "no_access", 0),
            ("other error, exit 1", (1, "", f"Failed to open {leak}: Bad message"), "skip", "failed", 0),
            ("not JSON", (0, "-- Boot abc --\nplain text line\n", ""), "skip", "failed", 0),
            ("only user-journal noise", (0, "-- No entries --\n", ""), "skip", "no_access", 0),
            ("timeout", subprocess.TimeoutExpired(cmd="journalctl", timeout=0.9), "skip", "timeout", 0),
            ("no binary", FileNotFoundError(2, "No such file or directory"), "skip", "failed", 0),
            ("spawn error", PermissionError(13, "Permission denied"), "skip", "failed", 0),
        ]
        for name, result, want, state, code_want in cases:
            with self.subTest(name):
                code, doc, ev, text = self.live(result)
                self.assertEqual((status(doc, "journal.io_errors"), doc["journal"]["state"], code),
                                 (want, state, code_want))
                self.assertEqual(core_ids(doc), EXPECTED_IDS)
                self.assertEqual(doc["counts"]["skip"], 1 if want == "skip" else 0)
                self.assertNotIn("0123456789abcdef0123456789abcdef", text)
                self.assertNotIn(SECRETS[5], text)
                self.assertFalse([e for e, _ in ev if e.startswith("subprocess")], "a process was started")
                self.assertIn(doc["journal"]["state"], probe.JOURNAL_STATES)

    def test_priority_and_encoding(self):
        notice = jlog("nvme nvme0: I/O tag 1 QID 1 timeout, reset controller", prio=5)
        code, doc, _, _ = run_probe(self.fx.root, notice)
        self.assertEqual((code, status(doc, "journal.io_errors")), (0, "pass"))
        raw = jlog() + json.dumps({"PRIORITY": "3", "MESSAGE": list(b"nvme nvme0: I/O error, dev nvme0n1 \xff")}) + "\n"
        code, doc, _, _ = run_probe(self.fx.root, raw)
        self.assertEqual((code, status(doc, "journal.io_errors")), (1, "fail"))
        code, doc, _, _ = run_probe(self.fx.root, jlog(banner=False) + jlog("unrelated", prio=5, banner=False))
        self.assertEqual((code, doc["journal"]["state"], doc["journal"]["boot_banner"]), (0, "clean", False))
        code, doc, _, _ = run_probe(self.fx.root, "")
        self.assertEqual((code, status(doc, "journal.io_errors"), doc["journal"]["state"]), (0, "skip", "no_access"))


class BoundaryTests(unittest.TestCase):
    """Uptime is part of every successful run; early-exit paths still emit the whole contract."""

    def run_mutated(self, mutate, build="58"):
        fx = Fixture(build)
        try:
            mutate(fx)
            return run_probe(fx.root)
        finally:
            fx.close()

    def test_uptime(self):
        code, doc, _, _ = self.run_mutated(lambda f: f.w("proc/uptime", "12.34 56.78"))
        self.assertEqual((code, doc["kernel"]["uptime_s"]), (0, 12.34))
        for name, mutate in [("missing", lambda f: f.rm("proc/uptime")), ("garbage", lambda f: f.w("proc/uptime", "x"))]:
            with self.subTest(name):
                code, doc, _, _ = self.run_mutated(mutate)
                self.assertEqual((code, doc["verdict"], doc["checks"]), (2, "unavailable", []))
                self.assertIn("/proc/uptime unreadable", doc["unavailable"])

    def test_early_paths_keep_contract(self):
        cases = [("no nvme controller", lambda f: f.rm("sys/class/nvme/nvme0"),
                  {"storage.nvme_controller": "fail", "storage.nvme_firmware": "skip",
                   "storage.nvme_namespaces": "fail", "storage.nvme_queue": "fail"}),
                 ("namespace n1 gone", lambda f: f.rm("sys/class/nvme/nvme0/nvme0n1"),
                  {"storage.nvme_namespaces": "fail", "storage.nvme_queue": "fail"}),
                 ("root is ext4", lambda f: (f.mounts.__setitem__(0, "/dev/nvme0n1p4 / ext4 rw,relatime 0 0"),
                                             f.write_mounts()), {"fs.root": "fail", "fs.root_options": "skip"}),
                 ("no mounts", lambda f: f.w("proc/self/mounts", ""), {"fs.root": "fail", "fs.efi": "warn"}),
                 ("lid capability garbage", lambda f: f.w(
                     "sys/devices/platform/soc@200000000/28c600000.smc/macsmc-input/input/input0/capabilities/sw", "zz"),
                  {"input.lid_switch": "fail"}),
                 ("no btrfs in sysfs", lambda f: f.rm("sys/fs/btrfs"), {"fs.btrfs_errors": "pass"})]
        for name, mutate, want in cases:
            with self.subTest(name):
                code, doc, ev, _ = self.run_mutated(mutate)
                self.assertEqual(core_ids(doc), EXPECTED_IDS)
                self.assertEqual({k: status(doc, k) for k in want}, want)
                self.assertIn(code, (0, 1))
                self.assertEqual(writes(ev), [])


class PerfTests(unittest.TestCase):
    GOOD = dict(root="/", euid=1000, probe_verdict="pass", probe_failed=[], build="58", ac_online=1,
                battery_percent=90, die_mC=45000, max_mC=50000, unallocated_gib=600.0, metadata_used=0.5,
                root_free_pct=70.0, io_pressure=0.0, trial_boot=False, uptime_s=3600.0, settle_s=240,
                probe_skipped=[],
                device_counter=True, scratch_leftover=[], target_mount="/home", target_fs="btrfs",
                target_on_nvme=True, target_rw=True)

    def gates(self, mib=256, confirm=256, sup=False, mode="run", **change):
        obs = dict(self.GOOD, **change)
        return [r["gate"] for r in perf.decide(obs, mib, confirm, sup, mode)]

    def test_clean_state_is_allowed_by_gates(self):
        self.assertEqual(self.gates(), [])
        self.assertEqual(self.gates(mode="plan", confirm=None), [])

    def test_each_gate_refuses(self):
        cases = {"confirm": dict(confirm=None), "live_root": dict(root="/tmp/x"), "size": dict(mib=4096, confirm=4096),
                 "user": dict(euid=0), "probe": dict(probe_verdict="regression"),
                 "probe_skip": dict(probe_skipped=["journal.io_errors"]), "build": dict(build=None),
                 "trial": dict(trial_boot=True), "build79": dict(build="79"), "settle": dict(uptime_s=30.0),
                 "ac": dict(ac_online=0), "battery": dict(battery_percent=10), "thermal": dict(die_mC=80000),
                 "io_pressure": dict(io_pressure=30.0), "space": dict(unallocated_gib=2.0),
                 "metadata": dict(metadata_used=0.97, unallocated_gib=12.0), "target": dict(target_fs="exfat"),
                 "device_counter": dict(device_counter=False), "leftover": dict(scratch_leftover=["perf-scratch.lock"])}
        for gate, change in cases.items():
            with self.subTest(gate):
                kw = {k: change.pop(k) for k in ("mib", "confirm") if k in change}
                self.assertIn(gate.split("_skip")[0], self.gates(**kw, **change))
        self.assertNotIn("build79", self.gates(build="79", sup=True))
        self.assertIn("thermal", self.gates(die_mC=None))
        self.assertEqual(self.gates(metadata_used=0.97), [])  # plenty unallocated: btrfs allocates a new chunk

    def test_die_reading(self):
        power = load("power_for_test", os.path.join(os.path.dirname(IO), "power", "probe.py"))
        fx = Fixture("58")
        try:
            self.assertEqual(perf.die_reading(power, fx.root), (45000, None))
            fx.rm("sys/class/hwmon/hwmon3/temp1_input")
            self.assertEqual(perf.die_reading(power, fx.root), (None, "die temperature unreadable"))
            fx.rm("sys/class/hwmon")
            self.assertEqual(perf.die_reading(power, fx.root), (None, "no die sensor"))
        finally:
            fx.close()

        class Slow:  # the power Reader's deadline: TimeoutError is an OSError, it must not look like an I/O error
            class Reader:
                def __init__(self, root):
                    raise TimeoutError("deadline")
        self.assertEqual(perf.die_reading(Slow, "/"), (None, "die read failed (TimeoutError)"))

    def test_run_on_fixture_refuses_without_writing(self):
        fx = Fixture("58")
        tripped = []
        orig = perf.execute
        perf.execute = lambda *a: tripped.append(a) or {}
        try:
            for argv in (["run", "--mib", "256"], ["run", "--mib", "256", "--confirm-write-mib", "256"],
                         ["plan"]):
                with self.subTest(argv):
                    jf = os.path.join(fx.root, "journal.txt")
                    with open(jf, "w") as f:
                        f.write(jlog())
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out), audited() as ev:
                        code = perf.main(argv + ["--root", fx.root, "--journal-file", jf])
                        events = list(ev)
                    doc = json.loads(out.getvalue())
                    self.assertEqual(writes(events), [])
                    if argv[0] == "run":
                        self.assertEqual((code, doc["verdict"]), (2, "refused"))
                        self.assertIn("live_root", [r["gate"] for r in doc["refusals"]])
                    else:
                        self.assertIn(code, (0, 2))
                    for s in SECRETS:
                        self.assertNotIn(s, out.getvalue())
                    self.assertNotIn(IO, out.getvalue())
        finally:
            perf.execute = orig
            fx.close()
        self.assertEqual(tripped, [], "perf.execute was reached")


class LiveTests(unittest.TestCase):
    """Run the real probe once on this machine (read-only, one journalctl). Skipped off J716c."""

    def test_live_quick(self):
        t0 = time.monotonic()
        res = subprocess.run([sys.executable, "-IB", os.path.join(IO, "probe.py")], capture_output=True, text=True,
                             timeout=10, cwd="/")
        wall = time.monotonic() - t0
        self.assertIn(res.returncode, (0, 1, 2))
        doc = json.loads(res.stdout)
        if doc["verdict"] == "unavailable" and "not a J716c" in doc.get("unavailable", []):
            self.skipTest("not a J716c")
        self.assertEqual(doc["exit"], res.returncode)
        self.assertLess(wall, 2.0, f"wall {wall:.2f} s")
        self.assertEqual(res.stderr, "")
        user = os.path.basename(os.path.expanduser("~"))  # never written into this file
        for needle in (user, os.uname().nodename, "/home/", "/run/media", "nqn.", "AP2048Z-"):
            self.assertNotIn(needle, res.stdout)
        self.assertIsNone(re.search(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", res.stdout, re.I))
        self.assertIsNone(re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", res.stdout, re.I))
        if doc["verdict"] != "unavailable":
            self.assertEqual(core_ids(doc), EXPECTED_IDS)
            self.assertGreater(doc["kernel"]["uptime_s"], 0)
            self.assertIn(doc["journal"]["state"], probe.JOURNAL_STATES)


if __name__ == "__main__":
    unittest.main()
