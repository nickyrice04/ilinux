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


class Pretend(S.Mac):
    def __init__(self, release="7.3.0-1-79-ARCH"):
        self.root = tempfile.mkdtemp(dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "work")); self.kmsg = [(6, SC + "deep sleep is the default: boot object resumes 0"), (6, "apple_wdt: adopting running WD2 backstop, refreshing to 150 s")]
        self.boot_t, self.mono_t, self.commands, self.script, self.lid, self.watchdog, self.failed = 1000.0, 1000.0, [], [], False, "1min", ""
        for p, v in {"/proc/sys/kernel/osrelease": release, "/proc/sys/kernel/random/boot_id": "11111111-2222", "/proc/cmdline": "rw panic=10 watchdog.open_timeout=900",
                     "/sys/power/mem_sleep": "s2idle [deep]", "/sys/power/pm_test": "[none] core processors platform devices freezer", "/sys/power/state": "",
                     "/sys/power/suspend_stats/success": "0", "/sys/power/suspend_stats/fail": "0", "/sys/class/rtc/rtc1/name": "apple-pmu-rtc 28a014000.spmi:pmic@e:rtc",
                     "/sys/class/rtc/rtc1/wakealarm": "", "/sys/bus/platform/drivers/apple_sep/502600000.sep/x": "", "/sys/devices/system/cpu/online": "0-17",
                     "/sys/class/power_supply/macsmc-battery/capacity": "80", "/sys/class/power_supply/macsmc-battery/energy_now": "70000000",
                     "/sys/class/net/wlp1s0f0/x": "", "/sys/class/backlight/apple-panel-bl/brightness": "300", "/dev/kmsg": "",
                     "/proc/bus/input/devices": 'N: Name="Apple Internal Keyboard"\nN: Name="Apple Internal Trackpad"\n', "/sys/class/drm/card1-eDP-1/status": "connected"}.items(): self.put(p, v)
    def put(self, p, v): os.makedirs(os.path.dirname(self.path(p)), exist_ok=True); open(self.path(p), "w").write(v)
    def clocks(self): return self.boot_t, self.mono_t
    def wait(self, s): self.boot_t += s; self.mono_t += s
    def log(self): return [json.dumps({"PRIORITY": str(p), "MESSAGE": m}) for p, m in self.kmsg]
    def run(self, *c):
        self.commands.append(" ".join(c))
        if c[0] == "busctl": return "b true" if self.lid else "b false"
        if c[:2] == ("systemctl", "show"): return self.watchdog
        if c[:2] == ("systemctl", "list-units"): return self.failed
        if c[:2] == ("bluetoothctl", "show"): return "Powered: yes"
        return ""
    def write(self, p, text):
        self.commands.append(f"{p}={text.strip()}")
        if p == "/sys/power/pm_test": text = "[none] x" if text == "none" else f"none [{text}]"
        super().write(p, text)
        if p == "/sys/power/state":
            do = self.script.pop(0); self.kmsg += do.get("log", []); self.boot_t += do.get("s", 0)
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
        self.assertTrue(self.mac.read("/sys/power/pm_test").startswith("[none]")); self.assertEqual(self.mac.read("/sys/class/rtc/rtc1/wakealarm"), "0")
        if "bluetoothctl power off" in c: self.assertIn("bluetoothctl power on", c); self.assertIn("nmcli device set wlp1s0f0 managed yes", c)
    def upto(self, n):
        for s, log, sec in [("devices", TEST, 5), ("platform", TEST, 5), ("timed", GOOD, 30), ("owner", GOOD, 40)][:n]: self.assertEqual(self.go(s, log=log, s=sec), 0, self.out)

    def test_whole_ladder(self):
        self.upto(4); self.mac.lid = True
        self.assertEqual(self.go("lid", log=GOOD, s=600, lid=False, put={"/sys/class/power_supply/macsmc-battery/energy_now": "69960000"}), 0, self.out)
        self.assertEqual(self.last()["watt"], 0.24); self.restored(); self.assertEqual(self.go("check"), 0); self.assertIn("nothing more", self.out)
    def test_order_and_no_repeat(self):
        for s in S.ORDER[1:]: self.assertEqual(self.go(s), 1); self.assertIn("steps before", self.out)
        self.upto(1); self.assertEqual(self.go("devices"), 1)
        self.assertEqual(sum(c == "/sys/power/state=mem" for c in self.mac.commands), 1)
    def test_not_ready(self):
        for p, v, word in [("/proc/sys/kernel/osrelease", "7.3.0-1-58-ARCH", "not a kernel"), ("/proc/cmdline", "rw", "guarded"), ("/sys/power/mem_sleep", "[s2idle] deep", "default"),
                           ("/sys/class/typec/port0-partner/x", "", "plugged"), ("/sys/bus/usb/devices/1-1/x", "", "USB device"), ("/sys/class/drm/card1-HDMI-A-1/status", "connected", "external screen"),
                           ("/sys/class/mmc_host/mmc0/mmc0:1234/x", "", "card"), ("/sys/class/power_supply/macsmc-battery/capacity", "20", "battery"), ("/sys/power/suspend_stats/fail", "1", "failed earlier"),
                           ("/proc/asound/card0/pcm0p/sub0/status", "state: RUNNING", "sound")]:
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


if __name__ == "__main__":
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"), exist_ok=True); unittest.main()
