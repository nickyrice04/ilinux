#!/usr/bin/env python3
"""Rehearsal of the sleep ladder on a pretend Mac. Nothing here touches the real /sys."""
import contextlib, io, json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sleeptest as S

SC = "apple-sleep 280600000.sleep-controller: "
# Message texts from public reports of deep sleeps on this chip (linux #7985, #6580).
GOOD = [(6, "PM: suspend entry (deep)"), (6, SC + "14 coprocessors up and stopped"), (6, SC + "entry: idle words lowered 0x0 (0 timed out), capped at 4 0x0"),
        (6, SC + "wake events: SMC.OutboxNotEmpty"), (6, SC + "back from sleep, boot object resumes 0 -> 1"), (6, "PM: suspend exit")]
TEST = [(6, "PM: suspend entry (deep)"), (6, "PM: suspend debug: Waiting for 5 second(s)."), (6, "PM: suspend exit")]


B = "/sys/class/power_supply/macsmc-battery/"


class Pretend(S.Mac):
    def __init__(self, release="7.3.0-1-100-eye1-ARCH"):
        self.root = tempfile.mkdtemp(dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "work")); self.kmsg = [(6, SC + "deep sleep is the default: boot object resumes 0"), (6, "apple_wdt: adopting running WD2 backstop, refreshing to 150 s")]
        self.boot_t, self.mono_t, self.commands, self.script, self.lid, self.watchdog, self.failed = 1000.0, 1000.0, [], [], False, "1min", ""
        self.unit = "inactive"; self.managed, self.blue, self.deaf, self.broken, self.slow_log = True, True, (), {}, 0   # deaf: beginnings of commands that do nothing
        for p, v in {"/proc/sys/kernel/osrelease": release, "/proc/sys/kernel/random/boot_id": "11111111-2222", "/proc/cmdline": "rw panic=10 watchdog.open_timeout=900",
                     "/sys/power/mem_sleep": "s2idle [deep]", "/sys/power/pm_test": "[none] core processors platform devices freezer", "/sys/power/state": "",
                     "/sys/power/suspend_stats/success": "0", "/sys/power/suspend_stats/fail": "0", "/sys/class/rtc/rtc1/name": "apple-pmu-rtc 28a014000.spmi:pmic@e:rtc",
                     "/sys/class/rtc/rtc1/wakealarm": "", "/sys/class/rtc/rtc1/since_epoch": "5000", "/sys/class/rtc/rtc1/device/power/wakeup": "enabled", "/sys/class/net/wlp1s0f0/flags": "0x1003", "/sys/bus/platform/drivers/apple_sep/502600000.sep/x": "", "/sys/devices/system/cpu/online": "0-17",
                     "/sys/class/power_supply/macsmc-battery/capacity": "80", "/sys/class/power_supply/macsmc-battery/energy_now": "70000000", B + "charge_counter": "-500000", B + "voltage_now": "12000000",
                     "/sys/class/backlight/apple-panel-bl/brightness": "300", "/dev/kmsg": "",
                     "/proc/bus/input/devices": 'N: Name="Apple Internal Keyboard"\nN: Name="Apple Internal Trackpad"\n', "/sys/class/drm/card1-eDP-1/status": "connected", "/sys/bus/platform/drivers/drm_aurora/2302600000.gpu/x": "", "/sys/class/power_supply/macsmc-ac/online": "0", "/sys/block/nvme0n1/stat": "1 0 1000 5 1 0 1000 5 0 5 10"}.items(): self.put(p, v)
    def put(self, p, v): os.makedirs(os.path.dirname(self.path(p)), exist_ok=True); open(self.path(p), "w").write(v)
    def clocks(self): return self.boot_t, self.mono_t
    def read(self, p, default=""):
        if p.endswith("/since_epoch"): return str(int(4000 + self.boot_t))
        return super().read(p, default)
    def wait(self, s): self.boot_t += s; self.mono_t += s
    def log(self):
        self.wait(self.slow_log); return [json.dumps({"PRIORITY": str(p), "MESSAGE": m}) for p, m in self.kmsg]
    def run(self, *c):
        self.commands.append(" ".join(c))
        if c[0] == "busctl": return "b true" if self.lid else "b false"
        if c == ("systemctl", "suspend"):
            if self.script: self.sleep()
            return ""
        if c[:2] == ("systemctl", "is-active") and c[2] == "systemd-suspend.service": return self.unit
        if c[:2] == ("systemctl", "show"): return self.watchdog
        if c[:2] == ("systemctl", "list-units"): return self.failed
        if any(" ".join(c).startswith(d) for d in self.deaf): return ""
        if c[:2] == ("bluetoothctl", "show"): return "Powered: " + ("yes" if self.blue else "no")
        if c[:2] == ("bluetoothctl", "power"): self.blue = c[2] == "on"
        if c[0] == "nmcli" and c[-1] == "device": return "wlp1s0f0:" + ("connected" if self.managed else "unmanaged") + "\nlo:connected (externally)"
        if c[:3] == ("nmcli", "device", "set"): self.managed = c[-1] == "yes"
        if c[:3] == ("ip", "link", "set"): self.put("/sys/class/net/wlp1s0f0/flags", "0x1003" if c[-1] == "up" else "0x1002")
        return ""
    def write(self, p, text):
        self.commands.append(f"{p}={text.strip()}")
        if self.broken.get(p) == text.strip(): raise OSError(5, "Input/output error")
        if p in self.deaf: return
        if p == "/sys/power/pm_test": text = "[none] x" if text == "none" else f"none [{text}]"
        if p.endswith("/wakealarm"): text = "" if text == "0" else str(int(4000 + self.boot_t) + int(text))
        super().write(p, text)
        if p == "/sys/power/state": self.sleep()
    def sleep(self):
            self.left = int(self.read("/sys/class/rtc/rtc1/wakealarm") or 0) - int(self.read("/sys/class/rtc/rtc1/since_epoch")); do = self.script.pop(0); self.kmsg += do.get("log", []); self.boot_t += do.get("s", 0)
            for q, v in do.get("put", {}).items(): self.put(q, v)
            self.lid = do.get("lid", self.lid)
            if "raise" in do: raise do["raise"]


class Ladder(unittest.TestCase):
    def setUp(self):
        self.mac = Pretend(); self.base = tempfile.mkdtemp(dir=os.path.dirname(self.mac.root))
        self.addCleanup(shutil.rmtree, self.mac.root); self.addCleanup(shutil.rmtree, self.base)
    def go(self, *a, **do):
        if do: self.mac.script = [do]
        with contextlib.redirect_stdout(io.StringIO()) as out: code = S.main(["x", *a], self.mac, self.base)
        self.out = out.getvalue(); return code
    def last(self):
        f = os.path.join(self.base, "11111111"); return json.load(open(os.path.join(f, sorted(os.listdir(f))[-1])))
    def restored(self):
        c = self.mac.commands
        self.assertTrue(self.mac.read("/sys/power/pm_test").startswith("[none]")); self.assertEqual(self.mac.read("/sys/class/rtc/rtc1/wakealarm"), "")
        if "bluetoothctl power off" in c: self.assertIn("bluetoothctl power on", c); self.assertIn("nmcli device set wlp1s0f0 managed yes", c)
    def upto(self, n):
        for s, log, sec in [("devices", TEST, 5), ("platform", TEST, 5), ("timed", GOOD, 30), ("owner", GOOD, 40)][:n]: self.assertEqual(self.go(s, log=log, s=sec), 0, self.out)

    def test_whole_ladder(self):
        self.upto(4); self.mac.lid = True
        self.assertEqual(self.go("lid", log=GOOD, s=600, lid=False, put={B + "charge_counter": "-503333", B + "voltage_now": "12000000", B + "energy_now": "71000000"}), 0, self.out)
        self.assertEqual(self.last()["watt"], 0.24); self.restored(); self.assertEqual(self.go("check"), 0); self.assertIn("ready for: long", self.out)
    def test_everyday(self):
        done = {"/sys/power/suspend_stats/success": "1"}; self.upto(3); self.assertEqual(self.go("check"), 0); self.assertIn("owner or everyday", self.out); before = len(self.mac.commands)
        self.assertEqual(self.go("everyday", log=GOOD, s=52, put=done), 0, self.out); self.assertEqual(self.mac.left, 60); c = self.mac.commands[before:]
        self.assertIn("systemctl suspend", c); self.assertNotIn("/sys/power/state=mem", c); self.assertFalse([x for x in c if x.startswith(("bluetoothctl power", "ip link", "nmcli device set"))])
        self.assertEqual(self.go("check"), 0); self.assertIn("ready for: charger", self.out); self.assertEqual(self.go("owner"), 1)
        self.assertEqual(self.go("charger", log=GOOD, s=52), 1); self.assertIn("not connected", self.out)
        self.mac.put("/sys/class/power_supply/macsmc-ac/online", "1"); self.mac.put("/sys/class/typec/port0-partner/x", ""); self.assertEqual(self.go("everyday"), 1)
        self.assertEqual(self.go("charger", log=GOOD, s=52, put={"/sys/power/suspend_stats/success": "2"}), 0, self.out); self.assertEqual(self.go("charger"), 1)
    def upto_charger(self):
        self.upto(3); self.assertEqual(self.go("everyday", log=GOOD, s=52, put={"/sys/power/suspend_stats/success": "1"}), 0, self.out); self.mac.put("/sys/class/power_supply/macsmc-ac/online", "1")
        self.assertEqual(self.go("charger", log=GOOD, s=52, put={"/sys/power/suspend_stats/success": "2"}), 0, self.out)
    def test_video(self):
        self.upto_charger(); self.assertEqual(self.go("video-devices", log=TEST), 1); self.assertIn("decoder is off", self.out); self.mac.put("/sys/bus/platform/drivers/avd/2309080000.avd/x", ""); before = len(self.mac.commands)
        self.assertEqual(self.go("video", log=GOOD, s=52), 1); self.assertIn("steps before", self.out); self.assertEqual(self.go("video-devices", log=TEST), 0, self.out); c = self.mac.commands[before:]
        self.assertIn("/sys/power/pm_test=devices", c); self.assertLess(c.index("/sys/power/pm_test=devices"), c.index("/sys/power/state=mem")); self.assertIn("/sys/power/pm_test=none", c); self.assertNotIn("systemctl suspend", c)
        self.assertEqual(self.go("video", log=GOOD, s=52, put={"/sys/power/suspend_stats/success": "3"}), 0, self.out); self.assertEqual(self.go("video"), 1)
    def test_video_decoder_complains(self):
        for line, result in (((3, "avd 2309080000.avd: frame tag 0x1 timed out (HEVC, state 2, 1 in flight, x)"), "STOP"), ((4, "avd 2309080000.avd: recover: start (runtime active, irq on)"), "LOOK")):
            self.setUp(); self.upto_charger(); self.mac.put("/sys/bus/platform/drivers/avd/2309080000.avd/x", ""); self.assertEqual(self.go("video-devices", log=[*TEST, line]), 1); self.assertEqual(self.last()["result"], result, self.out); self.assertEqual(self.go("video", log=GOOD, s=52), 1)
    def test_charger_needs_everyday(self):
        self.upto(3); self.mac.put("/sys/class/power_supply/macsmc-ac/online", "1"); self.assertEqual(self.go("charger", log=GOOD, s=52), 1); self.assertIn("steps before", self.out); self.assertNotIn("systemctl suspend", self.mac.commands)
    def test_everyday_radios_stay_away(self):
        self.upto(3); self.assertEqual(self.go("everyday", log=GOOD, s=52, put={"/sys/power/suspend_stats/success": "1", "/sys/class/net/wlp1s0f0/flags": "0x1002"}), 1); self.assertEqual(self.last()["result"], "STOP"); self.assertIn("Wi-Fi and Bluetooth", self.out)
    def test_everyday_that_never_sleeps(self):
        self.upto(3); self.assertEqual(self.go("everyday"), 1); self.assertEqual(self.last()["result"], "STOP"); self.assertIn("did not put the Mac to sleep", self.out); self.assertEqual(self.mac.read("/sys/class/rtc/rtc1/wakealarm"), "")
    def test_everyday_needs_timed(self):
        self.upto(2); self.assertEqual(self.go("everyday", log=GOOD, s=52), 1); self.assertIn("steps before", self.out); self.assertNotIn("systemctl suspend", self.mac.commands)
    def closed(self):
        self.upto(4); self.mac.lid = True; self.assertEqual(self.go("lid", log=GOOD, s=600, lid=False), 0, self.out)
    def test_long_sleep_after_the_lid(self):
        self.closed(); self.assertEqual(self.go("check"), 0); self.assertIn("ready for: long", self.out); self.mac.lid = True
        self.assertEqual(self.go("long", log=GOOD, s=5400, lid=False), 0, self.out); self.assertEqual(self.mac.left, 7200); self.restored()
        self.assertEqual((self.last()["step"], self.last()["result"]), ("long", "PASS")); self.assertEqual(self.go("check"), 0); self.assertIn("ready for: power", self.out); self.assertEqual(self.go("long"), 1)
    def test_power(self):
        self.closed(); self.mac.lid = True; self.assertEqual(self.go("long", log=GOOD, s=5400, lid=False), 0); self.mac.lid = True
        self.assertEqual(self.go("power", log=GOOD, s=900, lid=False, put={B + "charge_counter": "-502500"}), 0, self.out); self.assertEqual(self.mac.left, 1800); self.restored()
        self.assertEqual(self.last()["watt"], 0.12); self.assertEqual(self.go("check"), 0); self.assertIn("nothing more", self.out)
    def test_long_sleep_keeps_the_rules(self):
        self.upto(4); self.mac.lid = True; self.assertEqual(self.go("long"), 1); self.assertIn("steps before", self.out)
        self.assertEqual(self.go("lid", log=GOOD, s=600, lid=False), 0); self.assertEqual(self.go("long"), 1); self.assertIn("not closed", self.out); self.mac.lid = True
        self.assertEqual(self.go("long", log=GOOD, s=600), 1); self.assertEqual(self.last()["result"], "LOOK"); self.assertIn("earlier", self.out)
    def test_long_sleep_that_was_refused(self):
        self.closed(); self.mac.lid = True; self.assertEqual(self.go("long", log=GOOD + [(3, "PM: sleep refused")], s=5400, lid=False), 1); self.assertEqual(self.last()["result"], "STOP")
    def test_order_and_no_repeat(self):
        for s in S.ORDER[1:]: self.assertEqual(self.go(s), 1); self.assertIn("steps before", self.out)
        self.upto(1); self.assertEqual(self.go("devices"), 1)
        self.assertEqual(sum(c == "/sys/power/state=mem" for c in self.mac.commands), 1)
    def test_not_ready(self):
        for p, v, word in [("/proc/sys/kernel/osrelease", "7.3.0-1-58-ARCH", "not our own kernel"), ("/proc/cmdline", "rw", "guarded"), ("/sys/power/mem_sleep", "[s2idle] deep", "default"),
                           ("/sys/class/typec/port0-partner/x", "", "plugged"), ("/sys/bus/usb/devices/1-1/x", "", "USB device"), ("/sys/class/drm/card1-HDMI-A-1/status", "connected", "external screen"),
                           ("/sys/class/mmc_host/mmc0/mmc0:1234/x", "", "card"), ("/sys/class/power_supply/macsmc-battery/capacity", "20", "battery"), ("/sys/power/suspend_stats/fail", "1", "failed earlier"),
                           ("/proc/asound/card0/pcm0p/sub0/status", "state: RUNNING", "sound"), ("/sys/class/power_supply/macsmc-ac/online", "1", "charger"),
                           ("/proc/sys/kernel/osrelease", "7.3.0-1-79-ARCH", "not our own kernel")]:
            self.mac = Pretend(); self.addCleanup(shutil.rmtree, self.mac.root); self.mac.put(p, v)
            self.assertEqual(self.go("devices"), 1, p); self.assertIn(word, self.out); self.assertNotIn("/sys/power/state=mem", self.mac.commands)
    def test_no_touch_id_driver(self):
        shutil.rmtree(self.mac.path("/sys/bus/platform/drivers/apple_sep")); self.assertEqual(self.go("devices"), 1); self.assertIn("refuses every deep sleep", self.out)
    def test_not_kept(self): self.mac.watchdog = "0"; self.assertEqual(self.go("devices"), 1); self.assertIn("ktrial keep", self.out)
    def test_surprises_stop(self):
        for extra in ["PM: deep sleep refused (-16), falling back to s2idle", SC + "deep sleep vetoed by 382280000.usb", SC + "refused at .enter: check: -62", "PM: Some devices failed to suspend, or early wake event detected",
                      SC + "display power-down past the last refusal failed: -110 timed out", "Call trace:"]:
            self.mac = Pretend(); self.addCleanup(shutil.rmtree, self.mac.root); shutil.rmtree(self.base); os.mkdir(self.base)
            self.assertEqual(self.go("devices", log=TEST + [(6, extra)], s=5), 1, extra); self.assertEqual(self.last()["result"], "STOP"); self.restored()
            self.assertEqual(self.go("platform"), 1); self.assertIn("did not pass", self.out)
    def test_new_stop_words(self):
        for extra in ["BTRFS error (device nvme0n1p6): something", "blk_update_request: I/O error, dev nvme0n1", "aurora 2302600000.gpu: compute queue hang", "apple_pmp 284500000.pmp: PMP did not acknowledge requests 0x1"]:
            self.mac = Pretend(); self.addCleanup(shutil.rmtree, self.mac.root); shutil.rmtree(self.base); os.mkdir(self.base)
            self.assertEqual(self.go("devices", log=TEST + [(6, extra)], s=5), 1, extra); self.assertEqual(self.last()["result"], "STOP")
    def test_the_rehearsal_turns_back(self):
        line = (6, "apple_pmp 284500000.pmp: sleep refused before the commit: firmware never stopped"); crash = (3, "apple_pmp 284500000.pmp: RTKit: co-processor has crashed")
        def fresh(n): self.mac = Pretend(); self.addCleanup(shutil.rmtree, self.mac.root); shutil.rmtree(self.base); os.mkdir(self.base); self.upto(n)
        fresh(1); self.assertEqual(self.go("platform", log=TEST + [line], s=5), 1); self.assertEqual(self.last()["result"], "LOOK"); self.assertEqual(self.go("timed"), 1); self.assertIn("did not pass", self.out)
        self.assertEqual(self.go("accept", "platform"), 0); self.assertEqual(self.go("timed", log=GOOD, s=30), 0, self.out)
        for n, s, log in [(1, "platform", TEST + [crash, line]), (1, "platform", TEST + [line, line]), (1, "platform", TEST + [line, (6, "PM: deep sleep refused (-16)")]),
                          (0, "devices", TEST + [line]), (2, "timed", GOOD + [line]), (3, "owner", GOOD + [line])]:
            fresh(n); self.assertEqual(self.go(s, log=log, s=30), 1, s); self.assertEqual(self.last()["result"], "STOP", (s, log[-2:])); self.assertEqual(self.go("accept", s), 1)
    def test_known_messages_do_not_stop(self):
        self.upto(2); known = [(4, "apple_centauri_t6050 0000:01:00.0: failed to restore PCIe L1SS after sleep: -5"), (4, "apple-dcp 48ae00000.dcp: unmap buffer 3 address mismatch memdesc.dva:1ffffd60000 dva:1000001ff")]
        self.assertEqual(self.go("timed", log=GOOD + known, s=30), 0, self.out); self.assertEqual(len(self.last()["known"]), 2); self.assertIn("L1SS", self.out)
    def test_busy_drive(self):
        real, count = self.mac.wait, [0]
        def busy(s): real(s); count[0] += 1; self.mac.put("/sys/block/nvme0n1/stat", f"1 0 {1000 + count[0] * 100000} 5 1 0 1000 5 0 5 10")
        self.mac.wait = busy; self.assertEqual(self.go("devices"), 1); self.assertIn("rest", self.out); self.assertNotIn("/sys/power/state=mem", self.mac.commands)
        self.mac.wait = real; self.assertEqual(self.go("devices", log=TEST, s=5), 0, self.out)
    def test_light_sleep_instead(self):
        self.assertEqual(self.go("devices", log=[(6, "PM: suspend entry (s2idle)"), (6, "PM: suspend exit")], s=5), 1); self.assertEqual(self.last()["result"], "STOP")
    def test_refused_by_the_kernel(self):
        self.upto(2); self.assertEqual(self.go("timed", log=[(6, "PM: suspend entry (deep)"), (6, "PM: suspend exit")], **{"raise": OSError(16, "busy")}), 1); self.assertIn("busy", self.out); self.restored()
    def test_unknown_warning_waits_for_a_person(self):
        self.assertEqual(self.go("devices", log=TEST + [(4, "something new")], s=5), 1); self.assertEqual(self.last()["result"], "LOOK")
        self.assertEqual(self.go("platform"), 1); self.assertEqual(self.go("accept", "platform"), 1); self.assertEqual(self.go("accept", "devices"), 0); self.assertEqual(self.go("platform", log=TEST, s=5), 0)
    def test_woke_too_early(self): self.upto(2); self.assertEqual(self.go("timed", log=GOOD, s=1), 1); self.assertEqual(self.last()["result"], "LOOK"); self.assertIn("earlier", self.out)
    def test_keyboard_gone(self):
        self.upto(2); self.assertEqual(self.go("timed", log=GOOD, s=30, put={"/proc/bus/input/devices": 'N: Name="Apple Internal Trackpad"\n'}), 1); self.assertIn("Keyboard", self.out); self.assertEqual(self.last()["result"], "STOP")
    def test_mac_does_not_come_back(self):
        class Reset(BaseException): pass
        self.upto(2); self.mac.script = [{"raise": Reset()}]
        with self.assertRaises(Reset): self.go("timed")
        self.assertIn("did not come back", self.last()["result"]); self.assertEqual(self.go("owner"), 1); self.assertIn("did not pass", self.out)
    def test_lid_not_closed(self): self.upto(4); self.assertEqual(self.go("lid"), 1); self.assertIn("not closed", self.out)
    def test_radios_only_for_real_sleep(self):
        self.upto(2); self.assertNotIn("bluetoothctl power off", self.mac.commands); self.assertEqual(self.go("timed", log=GOOD, s=30), 0); self.assertIn("bluetoothctl power off", self.mac.commands); self.restored()

    def never(self, step, word):
        """The step does not run, nothing slept, everything is back, and it may be asked for again."""
        self.assertEqual(self.go(step), 1); self.assertIn("NOT RUN", self.out); self.assertIn(word, self.out); self.assertNotIn("/sys/power/state=mem", self.mac.commands[self.mark:])
    def ready(self): self.upto(2); self.mark = len(self.mac.commands)
    def test_radio_that_does_not_go_off(self):
        self.ready()
        for d in ("bluetoothctl power off", "ip link set wlp1s0f0 down", "nmcli device set wlp1s0f0 managed no"):
            self.mac.deaf = (d,); self.never("timed", "did not go off"); self.assertTrue(self.mac.managed and self.mac.blue); self.assertEqual(self.mac.read("/sys/class/net/wlp1s0f0/flags"), "0x1003")
        self.mac.deaf = (); self.assertEqual(self.go("timed", log=GOOD, s=30), 0, self.out)
    def test_radio_that_cannot_be_read(self):
        self.ready(); self.mac.deaf = ("bluetoothctl show",); self.never("timed", "Bluetooth cannot be read"); self.mac.deaf = ("nmcli -t",); self.never("timed", "cannot be read")
        self.mac.deaf = (); shutil.rmtree(self.mac.path("/sys/class/net")); self.never("timed", "no Wi-Fi device")
    def test_radios_that_were_off_stay_off(self):
        self.ready(); self.mac.blue = False; self.mac.managed = False; self.mac.put("/sys/class/net/wlp1s0f0/flags", "0x1002")
        self.assertEqual(self.go("timed", log=GOOD, s=30), 0, self.out); self.assertFalse(self.mac.blue or self.mac.managed); self.assertEqual(self.mac.read("/sys/class/net/wlp1s0f0/flags"), "0x1002")
    def test_radio_that_does_not_come_back(self):
        self.ready(); self.mac.deaf = ("bluetoothctl power on",); self.assertEqual(self.go("timed", log=GOOD, s=30), 1); self.assertIn("not put back, Wi-Fi and Bluetooth", self.out); self.assertEqual(self.last()["result"], "STOP")
    def test_clock_that_cannot_wake(self):
        for v in ("disabled", ""):
            self.mac = Pretend(); self.addCleanup(shutil.rmtree, self.mac.root); self.mark = 0; self.mac.put("/sys/class/rtc/rtc1/device/power/wakeup", v); self.never("devices", "can wake this Mac")
        os.remove(self.mac.path("/sys/class/rtc/rtc1/device/power/wakeup")); self.never("devices", "can wake this Mac")
    def test_alarm_of_somebody_else(self):
        self.ready(); self.mac.put("/sys/class/rtc/rtc1/wakealarm", "9999"); self.never("timed", "already set"); self.assertEqual(self.mac.read("/sys/class/rtc/rtc1/wakealarm"), "9999")
    def test_alarm_that_is_not_taken(self): self.ready(); self.mac.deaf = ("/sys/class/rtc/rtc1/wakealarm",); self.never("timed", "not taken")
    def test_mode_that_is_not_taken(self): self.mark = 0; self.mac.deaf = ("/sys/power/pm_test",); self.never("devices", "would be a real sleep")

    def test_slow_log_does_not_eat_the_alarm(self):
        self.ready(); self.mac.slow_log = 20; self.assertEqual(self.go("timed", log=GOOD, s=30), 0, self.out); self.assertGreaterEqual(self.mac.left, 29); self.restored()
    def test_alarm_that_cannot_be_cleared(self):
        self.ready(); self.mac.broken = {"/sys/class/rtc/rtc1/wakealarm": "0"}; self.assertEqual(self.go("timed", log=GOOD, s=30), 1)
        self.assertTrue(self.mac.managed and self.mac.blue); self.assertEqual(self.last()["result"], "STOP"); self.assertTrue(any("the wake alarm" in x and "Input/output" in x for x in self.last()["stop"])); self.assertEqual(self.go("owner"), 1); self.assertIn("did not pass", self.out)
    def test_mode_that_cannot_be_cleared(self):
        self.mac.broken = {"/sys/power/pm_test": "none"}; self.assertEqual(self.go("devices", log=TEST, s=5), 1); self.assertEqual(self.mac.read("/sys/class/rtc/rtc1/wakealarm"), ""); self.assertTrue(any("the test mode" in x for x in self.last()["stop"]))
    def test_not_run_and_not_put_back(self):
        """Never slept, but Bluetooth stays off: no second try in this start."""
        self.ready(); self.mac.deaf = ("ip link set wlp1s0f0 down", "bluetoothctl power on"); self.never("timed", "did not go off"); self.assertIn("not put back", self.out); self.assertTrue(self.mac.managed)
        self.assertEqual(self.last()["result"], "STOP"); self.mac.deaf = (); self.assertEqual(self.go("timed"), 1); self.assertNotIn("/sys/power/state=mem", self.mac.commands[self.mark:])


if __name__ == "__main__":
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"), exist_ok=True); unittest.main()
