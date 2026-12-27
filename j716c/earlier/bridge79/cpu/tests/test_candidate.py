"""Real service code against 58 and 79 fixtures, including unknown builds and faults.

    python3 -IB summit/bridge79/cpu/tests/test_candidate.py

The vendor manager, the installed 58 wrapper and requester and the staged 79 requester run
unchanged (see sim/world.py for what is replaced and what is modelled).
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CPU = HERE.parent
sys.path.insert(0, str(CPU / "sim"))
import world as W  # noqa: E402

SCRATCH = CPU / "scratch"
BASE = 2100000


class Case(unittest.TestCase):
    def world(self, build="79", **kw):
        SCRATCH.mkdir(exist_ok=True)
        w = W.World(tempfile.mkdtemp(dir=SCRATCH, prefix="t-"), build, **kw)
        self.addCleanup(self.shutdown, w)
        return w

    @staticmethod
    def shutdown(w):
        for name in list(w.sched.actors):
            w.sched.stop(name)
        w.cleanup()

    def stack(self, build="79", requester=W.REQUESTER79, thermal=W.VENDOR, settle=3, **kw):
        w = self.world(build, **kw)
        W.start_thermal(w, thermal)
        if requester:
            W.start_requester(w, requester)
        w.run(settle)
        return w

    def assertHealthy(self, w):
        """A healthy fixture never drives the requester into a fail-closed state: a fallback that
        holds stock would otherwise hide a broken path behind a passing frequency bound."""
        bad = {"telemetry unavailable", "kernel cooling or pressure", "kernel limit", "cooling"}
        self.assertFalse(bad & {r for t, r in w.states}, w.states)

    def requester_error(self, w):
        err = w.sched.errors.get("requester")
        return str(err[0]) if err else None


class Builds(Case):
    def test_candidate_build_is_reproducible(self):
        r = subprocess.run([sys.executable, "-IB", str(CPU / "candidate" / "build.py"), "--check"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unit_is_inert_on_58(self):
        """systemd.unit(5): with Conflicts= an enabled 79 unit would stop the 58 requester at a 58 boot
        (the conflicted unit is stopped before the 79 unit's condition skips it)."""
        unit = (CPU / "candidate" / "eyelinux-cpu79.service").read_text()
        self.assertNotRegex(unit, r"(?m)^(Conflicts|Requires|Requisite|BindsTo|PropagatesStopTo|StopPropagatedFrom)=")
        self.assertRegex(unit, r"(?m)^ConditionKernelVersion=7\.3\.0-1-79-ARCH$")
        self.assertNotRegex(unit, r"(?m)^ConditionKernelVersion=.*[*?\[]")
        self.assertRegex(unit, r"(?m)^ConditionKernelCommandLine=!ilinux\.cpu=full$")
        self.assertRegex(unit, r"(?m)^RuntimeDirectory=eyelinux-cpu79$")
        self.assertRegex(unit, r"(?m)^ExecStopPost=/usr/bin/python3 -I -S -B /usr/local/lib/eyelinux-cpu79\.py --restore$")
        for line in ("ProtectSystem=strict", "ReadWritePaths=/run/ilinux-cpu/request", "CapabilityBoundingSet=",
                     "NoNewPrivileges=yes", "PrivateDevices=yes", "ProtectKernelTunables=yes"):
            self.assertIn(line + "\n", unit)  # the 58 sandbox is kept

    def test_installed_58_requester_refuses_79(self):
        w = self.stack("79", W.REQUESTER58)
        self.assertEqual(self.requester_error(w), "different board or kernel")
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)

    def test_candidate_refuses_58(self):
        w = self.stack("58", W.REQUESTER79, thermal=W.WRAPPER58)
        self.assertEqual(self.requester_error(w), "different kernel build")

    def test_candidate_refuses_other_79_builds(self):
        good = W.IDENT["79"]
        for label, kw in (("release 84", {"release": "7.3.0-1-84-ARCH"}),
                          ("rebuilt 79, new version string", {"version": good["version"].replace("17:10", "17:11")}),
                          ("rebuilt 79, new kernel id", {"kernel_id": "00" * 20}),
                          ("rebuilt cpufreq module", {"modules": {"apple_soc_cpufreq": "11" * 20,
                                                                  "macsmc_hwmon": good["modules_on_disk"]["macsmc_hwmon"]}}),
                          ("58 kernel ids on a 79 release", {"kernel_id": W.IDENT["58"]["kernel_build_id"]})):
            with self.subTest(label):
                w = self.stack("79", **kw)
                self.assertEqual(self.requester_error(w), "different kernel build")
                self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)

    def test_candidate_refuses_changed_kernel_zone(self):
        edits = {"hysteresis": ("thermal_zone1/trip_point_0_hyst", "10000\n"),
                 "governor": ("thermal_zone1/policy", "power_allocator\n"),
                 "trip": ("thermal_zone1/trip_point_0_temp", "105000\n"),
                 "disabled": ("thermal_zone1/mode", "disabled\n"),
                 "cooling range": ("cooling_device2/max_state", "19\n")}
        for label, (rel, value) in edits.items():
            with self.subTest(label):
                w = self.world("79")
                w.f("/sys/class/thermal/" + rel).write_text(value)
                W.start_thermal(w)
                W.start_requester(w, W.REQUESTER79)
                w.run(2)
                self.assertEqual(self.requester_error(w), "kernel CPU cooling changed" if label == "cooling range"
                                 else "kernel CPU zone changed")

    def test_wrapper_hands_other_builds_to_vendor(self):
        for build, release, execs in (("58", None, False), ("79", None, True),
                                      ("79", "7.3.0-1-84-ARCH", True)):
            with self.subTest(release or build):
                w = self.world(build, release=release)
                g = w.program(W.WRAPPER58)
                try:
                    g["ey_original"]()
                    got = None
                except W.SimExec as e:
                    got = e.argv
                if execs:
                    self.assertTrue(got and got[0].endswith("/usr/local/lib/ilinux/thermald"), got)
                else:
                    self.assertIsNone(got)


class Stage79(Case):
    def test_bursts_stay_at_or_below_2964(self):
        w = self.stack()
        w.set_load(range(18))
        w.run(10)
        st = w.status()
        self.assertEqual(st["state"], "work")
        self.assertIn(st["request_khz"], (2652000, 2964000))
        w.set_load([], 0)
        w.run(4)
        self.assertEqual(w.status()["request_khz"], BASE)
        self.assertLessEqual(w.metrics["max_request"], 2964000)
        self.assertEqual(w.metrics["violations"], [])
        self.assertEqual(w.sched.errors, {})
        self.assertHealthy(w)

    def test_single_thread_never_reaches_light_levels(self):
        """The same workload drives the installed 58 stack to 3696 MHz, so the check can fail."""
        w58 = self.stack("58", W.REQUESTER58, thermal=W.WRAPPER58)
        w79 = self.stack("79")
        for w in (w58, w79):
            for i in range(6):
                w.set_load([3], 1.0)
                w.run(3)
                w.set_load([], 0)
                w.run(4)
        self.assertGreaterEqual(w58.metrics["max_request"], 3240000, w58.requests[-10:])
        self.assertLessEqual(w79.metrics["max_request"], 2964000, w79.requests[-10:])
        self.assertEqual(w79.sched.errors, {})
        self.assertHealthy(w79)
        self.assertHealthy(w58)

    def test_kernel_cooling_forces_stock_and_holds(self):
        w = self.stack()
        w.set_load(range(18))
        w.run(5)
        self.assertGreater(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)
        w.faults["cooling_stuck"] = 3
        t0 = w.clock.t
        w.run(2)
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)
        self.assertIn("kernel cooling or pressure", [r for t, r in w.states if t >= t0])
        # Once released, the existing recovery rule still needs the die at 61 C or below.
        w.faults["cooling_stuck"] = 0
        for _ in range(8):
            w.run(1)
            if w.t_die > 61.5:
                self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE, w.states[-3:])

    def test_pmp_fallback_blocks_raises(self):
        w = self.stack(pmp_start=1e9)
        self.assertEqual(int(w.pol(0, "scaling_max_freq").read_text()), 1344000)
        w.set_load(range(18))
        w.run(6)
        self.assertEqual(w.metrics["max_request"], BASE, w.requests)
        self.assertIn("kernel limit", {r for t, r in w.states}, w.states)

    def test_sensor_drift_and_pressure_block_raises(self):
        for fault, value, states in (("zone_drift", 5.0, ("telemetry unavailable",)),
                                     ("pressure", 1, ("kernel cooling or pressure",))):
            with self.subTest(fault):
                w = self.stack()
                w.faults[fault] = value
                w.set_load(range(18))
                w.run(6)
                self.assertEqual(w.metrics["max_request"], BASE, (fault, w.requests))
                self.assertTrue(set(states) & {r for t, r in w.states}, w.states)

    def test_sensor_loss_drops_to_safe_and_stock(self):
        w = self.stack()
        w.set_load(range(18))
        w.run(5)
        w.faults["sensor_lost"] = True
        w.run(6)
        st = w.state()
        self.assertGreaterEqual(st["events"].get("sensor-lost", 0), 1)
        self.assertLessEqual(st["cap_khz"], 1992000)
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)

    def test_thermal_manager_stop_restores_safe_and_requester_backs_off(self):
        w = self.stack()
        w.set_load(range(18))
        w.run(5)
        w.sched.stop("thermal")
        w.kernel_sync()
        self.assertEqual([int(w.pol(p, "scaling_max_freq").read_text()) for p in (0, 6, 12)],
                         [1992000, 1992000, 1980000])
        w.run(5)
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)
        self.assertIn("telemetry unavailable", {r for t, r in w.states}, w.states)

    def test_stop_restores_request_and_clears_ownership(self):
        w = self.stack()
        w.set_load(range(18))
        w.run(5)
        self.assertTrue(w.f("/run/eyelinux-cpu79/owned").exists())
        W.stop_requester(w)
        self.assertNotIn("requester", w.sched.actors)
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), BASE)
        self.assertFalse(w.f("/run/eyelinux-cpu79/owned").exists())
        self.assertFalse(w.f("/run/eyelinux-cpu/owned").exists())  # the 58 unit's runtime is untouched

    def test_external_request_is_respected(self):
        w = self.stack()
        w.f("/run/ilinux-cpu/request").write_text("3000000\n")  # as `sudo ilinux-cpu 3000` does
        w.set_load(range(18))
        w.run(4)
        self.assertEqual(int(w.f("/run/ilinux-cpu/request").read_text()), 3000000)
        self.assertEqual(w.status()["state"], "external control")

    def test_battery_and_power_saver_hold_stock(self):
        for label, edit in (("battery", lambda w: w.f("/sys/class/power_supply/macsmc-ac/online").write_text("0\n")),
                            ("power saver", lambda w: setattr(w, "profile", "power-saver"))):
            with self.subTest(label):
                w = self.stack()
                edit(w)
                w.set_load(range(18))
                w.run(5)
                self.assertEqual(w.metrics["max_request"], BASE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
