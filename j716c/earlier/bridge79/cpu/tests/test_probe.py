"""The read-only snapshot (probe.py) against 58 and 79 fixtures, the live system and its own source.

    python3 -IB summit/bridge79/cpu/tests/test_probe.py

Fixture cases run the real thermal manager (58: the installed wrapper, 79: the vendor manager)
in sim/world.py, so the state file, ceilings and sensor files the probe reads are produced by the
real code. Each regression case also asserts the check id that caught it, so a probe that fails
for an unrelated reason does not count as a pass. Live cases only read: they run the probe as it
will be run on the next supervised boot and trace every open with a Python audit hook.
"""
import ast
import contextlib
import importlib.util
import io
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CPU = HERE.parent
PROBE = CPU / "probe.py"
sys.path.insert(0, str(CPU / "sim"))
import world as W  # noqa: E402

spec = importlib.util.spec_from_file_location("probe_under_test", PROBE)
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

SCRATCH = CPU / "scratch"
PIDS = {"ilinux-thermald.service": "4242", "eyelinux-cpu.service": "4343", "eyelinux-cpu79.service": "4444"}


def unit(load="loaded", active="active", sub="running", enabled="enabled", pid="0", restarts="0"):
    return {"LoadState": load, "ActiveState": active, "SubState": sub, "UnitFileState": enabled,
            "MainPID": pid, "Result": "success", "NRestarts": restarts}


def show(build, **over):
    """`systemctl show` text as the live system prints it (property order differs from -p)."""
    units = {"ilinux-thermald.service": unit(pid=PIDS["ilinux-thermald.service"]),
             "ilinux-cpu-ceiling.service": unit(sub="exited"),
             "eyelinux-cpu.service": unit(pid=PIDS["eyelinux-cpu.service"]) if build == "58" else
             unit("masked", "inactive", "dead", "masked-runtime"),
             "eyelinux-cpu79.service": unit("not-found", "inactive", "dead", "")}
    units.update(over)
    return "\n".join("Id=%s\n" % u + "\n".join(f"{k}={v}" for k, v in props.items()) + "\n"
                     for u, props in units.items())


def failed(doc):
    return {c["id"] for c in doc["checks"] if c["status"] == "fail"}


def by_id(doc, cid):
    return next(c for c in doc["checks"] if c["id"] == cid)


class Fixture(unittest.TestCase):
    def world(self, build="79", thermal=True, settle=30, files=True, **kw):
        SCRATCH.mkdir(exist_ok=True)
        w = W.World(tempfile.mkdtemp(dir=SCRATCH, prefix="p-"), build, **kw)
        self.addCleanup(self.shutdown, w)
        if files:
            for path in P.FILES:  # the installed bytes, read-only, so files.identity can pass
                if not w.f(path).exists():
                    w.put(path, Path(path).read_bytes())
        prog = W.WRAPPER58 if build == "58" else W.VENDOR
        w.put(f"/proc/{PIDS['ilinux-thermald.service']}/cmdline", f"/usr/bin/python3\0-I\0{prog}\0")
        w.put(f"/proc/{PIDS['eyelinux-cpu.service']}/cmdline", f"/usr/bin/python3\0-I\0{W.REQUESTER58}\0")
        w.put(f"/proc/{PIDS['eyelinux-cpu79.service']}/cmdline", "/usr/bin/python3\0-I\0/usr/local/lib/eyelinux-cpu79.py\0")
        if thermal:
            W.start_thermal(w, prog)
            w.run(settle)
        return w

    @staticmethod
    def shutdown(w):
        for name in list(w.sched.actors):
            w.sched.stop(name)
        w.cleanup()

    def probe(self, w, systemctl=None, expect="auto", requester="auto", samples=2, root_owned=True, frozen=False):
        """frozen: the world does not advance while the probe sleeps (for edits the model cannot run with)."""
        def stat(path):
            st = os.stat(path)
            return W.StatView(st, 0) if root_owned and w.root_owned(path) else st
        w.put("/proc/uptime", f"{w.clock.t:.2f} 100.00\n")
        pr = P.Probe(root=w.root, now=lambda: w.clock.wall0 + w.clock.t, stat=stat,
                     sleep=(lambda dt: None) if frozen else w.run,
                     systemctl=show(w.build) if systemctl is None else systemctl)
        doc, code = pr.run(expect, requester, samples)
        json.dumps(doc)  # the document must serialize as printed
        return doc, code

    def assertVerdict(self, doc, code, verdict, *fail_ids):
        self.assertEqual((doc["verdict"], code), (verdict, {"pass": 0, "regression": 1, "unavailable": 2}[verdict]),
                         [c for c in doc["checks"] if c["status"] != "pass"] or doc.get("unavailable"))
        for cid in fail_ids:
            self.assertIn(cid, failed(doc), doc["checks"])


class Baselines(Fixture):
    def test_58_installed_stack_passes(self):
        doc, code = self.probe(self.world("58"))
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "cpufreq.stock_ceiling")["status"], "pass")
        self.assertEqual(by_id(doc, "services.thermal_program")["value"], W.WRAPPER58)
        self.assertEqual(by_id(doc, "kernel_thermal.layer")["status"], "pass")

    def test_79_current_plan_passes_with_untested_labels(self):
        doc, code = self.probe(self.world("79"))
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "hwmon.thermal_pressure")["status"], "untested")
        self.assertEqual(by_id(doc, "services.requester")["expect"], "masked")
        self.assertEqual(by_id(doc, "services.eyelinux-cpu79.service")["status"], "pass")
        self.assertEqual(by_id(doc, "cpufreq.ceiling")["value"],
                         {"policy0": 1992000, "policy6": 1992000, "policy12": 1980000})
        self.assertTrue(any("never run on hardware" in n for n in doc["untested"]))
        self.assertTrue(any("inferred, not recorded" in n for n in doc["untested"]))

    def test_79_stage_a_running_passes_under_load(self):
        w = self.world("79")
        W.start_requester(w, W.REQUESTER79)
        w.set_load(range(18))
        w.run(8)
        req = w.state()["requested_khz"]
        self.assertGreater(req, P.BASE_KHZ)  # the candidate is really raising
        doc, code = self.probe(w, show("79", **{"eyelinux-cpu79.service": unit(pid=PIDS["eyelinux-cpu79.service"])}),
                               requester="active")
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "thermal.stage_a_request")["status"], "pass")
        self.assertEqual(by_id(doc, "services.requester58_off")["status"], "pass")
        self.assertEqual(doc["runtime"]["requester79_status"]["state"], "work")


class Regressions79(Fixture):
    def test_pmp_fallback_warns_early_and_fails_late(self):
        w = self.world("79", pmp_start=1e9, settle=15)  # uptime 25 s: still the boot window
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "cpufreq.ceiling")["status"], "warn")
        self.assertEqual(by_id(doc, "cpufreq.ceiling")["value"]["policy12"], 1308000)
        self.assertEqual(by_id(doc, "cpufreq.stock_ceiling")["status"], "warn")
        w.run(20)  # 45 s: the PMP never started
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "cpufreq.ceiling")

    def test_stuck_kernel_cooling_fails(self):
        for state, extra in ((2, ()), (13, ("cpufreq.ceiling",))):  # 13 puts the M clusters at 1644 MHz
            with self.subTest(state=state):
                w = self.world("79")
                w.faults["cooling_stuck"] = state
                w.run(2)
                doc, code = self.probe(w)
                self.assertVerdict(doc, code, "regression", "kernel_thermal.cpu_throttle", *extra)
                if not extra:  # the top OPPs only: the stock ceiling is untouched
                    self.assertEqual(by_id(doc, "cpufreq.ceiling")["status"], "pass")

    def test_cooling_hysteresis_tail_is_not_a_regression(self):
        """A real crossing: full clocks heat the die past 100 C, the zone throttles, then the load stops.
        Until the die is below 80 C the kernel keeps state >= 1 (gov_step_wise.c), which is not a fault."""
        w = self.world("79", settle=26, die=88.0)  # a warm machine, so the crossing comes within minutes
        w.f("/run/ilinux-cpu/request").write_text("4608000\n")  # as `sudo ilinux-cpu 4608` does
        w.set_load(range(18))
        for _ in range(400):
            w.run(1)
            if w.metrics["max_cool"]:
                break
        self.assertTrue(w.metrics["max_cool"], ("zone never throttled", w.metrics["max_die"]))
        w.f("/run/ilinux-cpu/request").write_text("2100000\n")
        w.set_load([], 0)
        for _ in range(120):
            w.run(1)
            if w.t_die < 88:
                break
        self.assertTrue(80 <= w.t_die < 90 and max(w.cool_state.values()) >= 1, (w.t_die, w.cool_state))
        doc, code = self.probe(w)
        self.assertEqual(by_id(doc, "kernel_thermal.cpu_throttle")["status"], "warn", doc["checks"])
        self.assertNotIn("cpufreq.ceiling", failed(doc), doc["checks"])
        self.assertNotIn("kernel_thermal.cpu_throttle", failed(doc))

    def test_cooling_below_a_high_cap_depends_on_die_temperature(self):
        """Cooling state 6 clips the M clusters to 3696 MHz under a 4608 MHz request. With the die at
        85 C that is the zone's hysteresis tail (warn); at 75 C the zone should have released (fail)."""
        for die, verdict, fails in ((85.0, "pass", ()), (75.0, "regression",
                                                         ("kernel_thermal.cpu_throttle", "cpufreq.ceiling"))):
            with self.subTest(die=die):
                w = self.world("79", plant=False, die=die, settle=26)
                w.f("/run/ilinux-cpu/request").write_text("4608000\n")
                w.run(40)
                self.assertEqual(w.state()["cap_khz"], 4608000)
                w.faults["cooling_stuck"] = 6
                w.run(2)
                doc, code = self.probe(w)
                self.assertVerdict(doc, code, verdict, *fails)
                self.assertEqual(by_id(doc, "cpufreq.ceiling")["value"]["policy0"], 3696000)
                if verdict == "pass":
                    self.assertEqual(by_id(doc, "cpufreq.ceiling")["status"], "warn")

    def test_zone_drift_fails(self):
        w = self.world("79")
        w.faults["zone_drift"] = 4.0
        w.run(2)
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "kernel_thermal.drift_zone")

    def test_zone_missing_or_changed_fails(self):
        edits = {"missing": lambda w: shutil.rmtree(w.f("/sys/class/thermal/thermal_zone1")),
                 "hysteresis": lambda w: w.f("/sys/class/thermal/thermal_zone1/trip_point_0_hyst").write_text("10000\n"),
                 "governor": lambda w: w.f("/sys/class/thermal/thermal_zone1/policy").write_text("power_allocator\n"),
                 "cooling range": lambda w: w.f("/sys/class/thermal/cooling_device2/max_state").write_text("19\n"),
                 "unbound cluster": lambda w: os.unlink(w.f("/sys/class/thermal/thermal_zone1/cdev1")),
                 "soc die trips": lambda w: w.f("/sys/class/thermal/thermal_zone2/trip_point_1_temp").write_text("115000\n")}
        for label, edit in edits.items():
            with self.subTest(label):
                w = self.world("79", settle=26)
                edit(w)
                doc, code = self.probe(w, frozen=True)
                want = "kernel_thermal.soc_die_zone" if label == "soc die trips" else "kernel_thermal.layer"
                self.assertVerdict(doc, code, "regression", want)

    def test_thermal_pressure(self):
        w = self.world("79")
        w.faults["pressure"] = 2
        w.run(1)
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "hwmon.thermal_pressure")["status"], "warn")
        for label, edit in (("missing", lambda w: os.unlink(w.f("/sys/class/hwmon/hwmon4/thermal_pressure_level"))),
                            ("unreadable", lambda w: w.f("/sys/class/hwmon/hwmon4/thermal_pressure_level").write_text("x\n"))):
            with self.subTest(label):
                w = self.world("79", settle=26)
                edit(w)
                doc, code = self.probe(w, frozen=True)
                self.assertVerdict(doc, code, "regression", "hwmon.thermal_pressure")

    def test_identity_mismatches_fail(self):
        good = W.IDENT["79"]
        cases = (("kernel build id", {"kernel_id": "00" * 20}, "kernel.identity"),
                 ("version string", {"version": good["version"].replace("17:10", "17:11")}, "kernel.identity"),
                 ("cpufreq module", {"modules": {"apple_soc_cpufreq": "11" * 20,
                                                 "macsmc_hwmon": good["modules_on_disk"]["macsmc_hwmon"]}},
                  "kernel.modules"),
                 ("58 ids on a 79 release", {"kernel_id": W.IDENT["58"]["kernel_build_id"]}, "kernel.identity"))
        for label, kw, cid in cases:
            with self.subTest(label):
                doc, code = self.probe(self.world("79", thermal=False, **kw), samples=1)
                self.assertVerdict(doc, code, "regression", cid)

    def test_expect_mismatch_fails(self):
        doc, code = self.probe(self.world("79", thermal=False), expect="58", samples=1)
        self.assertVerdict(doc, code, "regression", "kernel.build")

    def test_manager_stopped_or_stale_fails(self):
        w = self.world("79")
        w.sched.stop("thermal")
        w.run(4)
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "thermal.manager_fresh", "thermal.manager_alive")

    def test_sensor_loss_fails(self):
        w = self.world("79")
        w.faults["sensor_lost"] = True
        w.run(4)
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "thermal.events", "hwmon.die_sensor")

    def test_changed_thermal_config_fails(self):
        w = self.world("79", settle=26)
        cfg = json.loads(w.f("/etc/ilinux/thermal.json").read_text())
        cfg["die_high_c"] = 108.0
        w.f("/etc/ilinux/thermal.json").write_text(json.dumps(cfg))
        w.run(2)  # the manager re-reads its config every second
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "thermal.config", "files.identity")

    def test_requester_expectations(self):
        w = self.world("79")
        cases = (("58 requester unmasked", show("79", **{"eyelinux-cpu.service": unit(pid=PIDS["eyelinux-cpu.service"])}),
                  "auto", "services.requester"),
                 ("both requesters", show("79", **{"eyelinux-cpu.service": unit(pid=PIDS["eyelinux-cpu.service"]),
                                                   "eyelinux-cpu79.service": unit(pid=PIDS["eyelinux-cpu79.service"])}),
                  "active", "services.requester58_off"),
                 ("candidate restarting", show("79", **{"eyelinux-cpu79.service": unit(restarts="2", pid="4444")}),
                  "active", "services.requester"),
                 ("candidate not running", show("79"), "active", "services.requester"),
                 ("thermal unit down", show("79", **{"ilinux-thermald.service": unit(active="failed", sub="failed")}),
                  "auto", "services.ilinux-thermald.service"),
                 ("ceiling unit down", show("79", **{"ilinux-cpu-ceiling.service": unit(active="inactive", sub="dead")}),
                  "auto", "services.ilinux-cpu-ceiling.service"),
                 ("no service manager", None, "auto", "services.query"))
        for label, text, mode, cid in cases:
            with self.subTest(label):
                pr = P.Probe(root=w.root, now=lambda: w.clock.wall0 + w.clock.t, sleep=w.run,
                             stat=lambda p: W.StatView(os.stat(p), 0) if w.root_owned(p) else os.stat(p),
                             systemctl=text)
                if text is None:
                    pr.services = lambda: None
                doc, code = pr.run("auto", mode, 1)
                self.assertVerdict(doc, code, "regression", cid)
        doc, code = self.probe(w, show("79", **{"eyelinux-cpu79.service": unit("loaded", "inactive", "dead", "disabled")}))
        self.assertEqual(by_id(doc, "services.eyelinux-cpu79.service")["status"], "warn")

    def test_wrapper_still_running_on_79_fails(self):
        w = self.world("79")
        w.put(f"/proc/{PIDS['ilinux-thermald.service']}/cmdline", f"/usr/bin/python3\0-I\0{W.WRAPPER58}\0")
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "services.thermal_program")

    def test_stage_a_request_ceiling(self):
        w = self.world("79")
        w.f("/run/ilinux-cpu/request").write_text("3240000\n")  # as `sudo ilinux-cpu 3240` does
        w.run(2)
        doc, code = self.probe(w)
        self.assertEqual(by_id(doc, "thermal.stage_a_request")["status"], "warn")
        w.f("/run/eyelinux-cpu79/status").write_text(json.dumps({"state": "headroom", "request_khz": 3240000}))
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "thermal.stage_a_request")

    def test_staged_candidate_hash(self):
        pins = json.loads((CPU / "candidate" / "PINS.json").read_text())
        path = next(p for p in pins["installed_paths"] if p.endswith(".py"))
        w = self.world("79")
        w.put(path, (CPU / "candidate" / "eyelinux-cpu79.py").read_bytes())
        doc, code = self.probe(w)
        self.assertEqual(by_id(doc, "files.candidate")["status"], "pass")
        w.put(path, (CPU / "candidate" / "eyelinux-cpu79.py").read_bytes() + b"\n# edited\n")
        doc, code = self.probe(w)
        self.assertVerdict(doc, code, "regression", "files.candidate")


class Regressions58(Fixture):
    def test_false_pass_guards(self):
        cpu = "/sys/devices/system/cpu/cpufreq"
        hw = "/sys/class/hwmon/hwmon4"
        cases = {
            "policy missing": (lambda w: shutil.rmtree(w.f(f"{cpu}/policy12")), "cpufreq.layout"),
            "cpu offline": (lambda w: w.f("/sys/devices/system/cpu/online").write_text("0-15\n"), "cpufreq.layout"),
            "governor": (lambda w: w.f(f"{cpu}/policy6/scaling_governor").write_text("performance\n"), "cpufreq.driver"),
            "driver": (lambda w: w.f(f"{cpu}/policy0/scaling_driver").write_text("cpufreq-dt\n"), "cpufreq.driver"),
            "table": (lambda w: w.f(f"{cpu}/policy12/scaling_available_frequencies").write_text(
                " ".join(map(str, P.PC_TABLE[:-1])) + "\n"), "cpufreq.tables"),
            "power label": (lambda w: w.f(f"{hw}/power1_label").write_text("Heatpipe Power\n"), "hwmon.power_label"),
            "fan target world-writable": (lambda w: os.chmod(w.f(f"{hw}/fan2_target"), 0o666), "hwmon.fans"),
            "one fan": (lambda w: [os.unlink(w.f(f"{hw}/fan2_{k}")) for k in ("input", "min", "max", "target")],
                        "hwmon.fans"),
            "mTPL on 58": (lambda w: w.put(f"{hw}/thermal_pressure_level", "0\n"), "hwmon.thermal_pressure"),
            "sensor label": (lambda w: w.f(f"{hw}/temp7_label").write_text("TCMz\n"), "hwmon.die_sensor"),
            "cluster above cap": (lambda w: w.pol(0, "scaling_max_freq").write_text("4380000\n"), "cpufreq.ceiling"),
            "soc die trips on 58": (lambda w: w.put("/sys/class/thermal/thermal_zone1/trip_point_0_type", "hot\n"),
                                    "kernel_thermal.soc_die_zone"),
            "DT zone on 58": (lambda w: w.put("/sys/class/thermal/cooling_device0/type", "cpufreq-cpu0\n"),
                              "kernel_thermal.layer"),
            "installed file drift": (lambda w: w.f(W.WRAPPER58).write_bytes(w.f(W.WRAPPER58).read_bytes() + b"#\n"),
                                     "files.identity"),
        }
        for label, (edit, cid) in cases.items():
            with self.subTest(label):
                w = self.world("58", settle=4)
                edit(w)
                doc, code = self.probe(w, samples=1, frozen=True)
                self.assertVerdict(doc, code, "regression", cid)

    def test_fan_target_owner_must_be_root(self):
        doc, code = self.probe(self.world("58", settle=4), samples=1, root_owned=False)
        self.assertVerdict(doc, code, "regression", "hwmon.fans")

    def test_requester_down_or_vendor_manager_on_58_fails(self):
        w = self.world("58", settle=4)
        doc, code = self.probe(w, show("58", **{"eyelinux-cpu.service": unit(active="activating", sub="auto-restart",
                                                                              restarts="3")}), samples=1)
        self.assertVerdict(doc, code, "regression", "services.requester")
        w.put(f"/proc/{PIDS['ilinux-thermald.service']}/cmdline", f"/usr/bin/python3\0{W.VENDOR}\0")
        doc, code = self.probe(w, samples=1)
        self.assertVerdict(doc, code, "regression", "services.thermal_program")

    def test_requester_program_is_checked(self):
        """An extra drop-in that swaps ExecStart changes no pinned hash; the running program shows it."""
        w = self.world("58", settle=4)
        doc, code = self.probe(w, samples=1)
        self.assertEqual(by_id(doc, "services.requester_program")["status"], "pass")
        w.put(f"/proc/{PIDS['eyelinux-cpu.service']}/cmdline", "/usr/bin/python3\0-I\0/usr/local/lib/eyelinux-cpu-light.py\0")
        doc, code = self.probe(w, samples=1)
        self.assertVerdict(doc, code, "regression", "services.requester_program")

    def test_min_pin_warns_only(self):
        w = self.world("58", settle=4)
        w.pol(6, "scaling_min_freq").write_text("1992000\n")
        doc, code = self.probe(w, samples=1)
        self.assertVerdict(doc, code, "pass")
        self.assertEqual(by_id(doc, "cpufreq.min")["status"], "warn")


class Unavailable(Fixture):
    def cli(self, w, *args, systemctl=None):
        f = Path(w.root) / "systemctl.txt"
        f.write_text(systemctl if systemctl is not None else show(w.build))
        t0 = time.monotonic()
        r = subprocess.run([sys.executable, "-IB", str(PROBE), "--root", w.root, "--systemctl-file", str(f), *args],
                           capture_output=True, text=True, timeout=20, check=False)
        self.assertEqual(r.stderr, "")
        doc = json.loads(r.stdout)
        self.assertEqual(doc["exit"], r.returncode)
        return doc, r.returncode, time.monotonic() - t0

    def test_unknown_release_and_board_are_unavailable(self):
        for label, kw, edit in (("release 84", {"release": "7.3.0-1-84-ARCH"}, None),
                                ("no release", {}, lambda w: os.unlink(w.f("/proc/sys/kernel/osrelease"))),
                                ("other board", {}, lambda w: w.put("/proc/device-tree/compatible",
                                                                    b"apple,j614c\0apple,t6050\0"))):
            with self.subTest(label):
                w = self.world("79", thermal=False, **kw)
                if edit:
                    edit(w)
                doc, code, _ = self.cli(w)
                self.assertEqual((doc["verdict"], code), ("unavailable", 2))
                self.assertEqual(doc["checks"], [])

    def test_cli_exit_codes_and_budget(self):
        w = self.world("79", settle=26)
        doc, code, elapsed = self.cli(w)  # plain files: fan targets are not root-owned here
        self.assertEqual((doc["verdict"], code), ("regression", 1))
        # Outside the simulated clock the manager looks stopped; everything else must pass.
        self.assertIn("hwmon.fans", failed(doc))
        self.assertLessEqual(failed(doc), {"hwmon.fans", "thermal.manager_alive", "thermal.manager_fresh"})
        self.assertLess(elapsed, 5)
        self.assertLess(doc["elapsed_ms"], 4500)

    def test_internal_error_is_unavailable_not_a_traceback(self):
        w = self.world("79", thermal=False)
        w.put("/proc/uptime", "garbage\n")
        doc, code, _ = self.cli(w, "--samples", "1")
        self.assertEqual((code, doc["unavailable"]), (2, ["internal error: ValueError"]))

    def test_hung_read_hits_the_budget(self):
        """A sysfs read that never returns (a FIFO here) ends as unavailable within 5 s."""
        for path in ("/sys/class/thermal/thermal_zone1/temp", "/sys/kernel/notes"):
            with self.subTest(path):
                w = self.world("79", thermal=False)
                os.unlink(w.f(path))
                os.mkfifo(w.f(path))
                doc, code, elapsed = self.cli(w)
                self.assertEqual((code, doc["verdict"]), (2, "unavailable"))
                self.assertIn("time budget", doc["unavailable"][0])
                self.assertLess(elapsed, 5.0)

    def test_in_process_main_prints_one_document(self):
        w = self.world("79", thermal=False)
        f = Path(w.root) / "systemctl.txt"
        f.write_text(show("79"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = P.main(["--root", w.root, "--systemctl-file", str(f), "--samples", "1", "--pretty"])
        doc = json.loads(out.getvalue())
        self.assertEqual(code, doc["exit"])
        self.assertIn("thermal.manager_state", failed(doc))  # no manager ran in this fixture


class Source(unittest.TestCase):
    """The probe's code, statically: nothing in it can write, open a device or reach the network."""

    def setUp(self):
        self.tree = ast.parse(PROBE.read_text())

    def test_no_mutating_calls(self):
        banned = {"write_text", "write_bytes", "unlink", "remove", "rename", "replace", "mkdir", "makedirs",
                  "rmdir", "chmod", "chown", "symlink", "link", "truncate", "ioctl", "socket", "connect",
                  "touch", "system", "popen", "fork", "kill", "mknod", "utime", "removedirs", "rmtree"}
        found = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                if name in banned:
                    found.append((node.lineno, name))
                if name == "write" and ast.unparse(node.func.value) != "sys.stdout":
                    found.append((node.lineno, ast.unparse(node.func)))
                if name == "open" and ast.unparse(node.func.value) == "os":
                    found.append((node.lineno, "os.open"))
        self.assertEqual(found, [])

    def test_every_open_is_read_only(self):
        modes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                mode = node.args[1] if len(node.args) > 1 else next(
                    (k.value for k in node.keywords if k.arg == "mode"), ast.Constant("r"))
                modes.append(mode.value if isinstance(mode, ast.Constant) else None)
        self.assertTrue(modes)
        self.assertTrue(all(m in ("r", "rb") for m in modes), modes)

    def test_paths_and_subprocess(self):
        tails = {id(v) for n in ast.walk(self.tree) if isinstance(n, ast.JoinedStr) for v in n.values[1:]}
        paths = {n.value for n in ast.walk(self.tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                 and id(n) not in tails and re.match(r"/[a-z]", n.value) and " " not in n.value}
        self.assertIn("/sys/kernel/notes", paths)
        prefixes = ("/proc/", "/sys/", "/run/", "/etc/", "/usr/", "/bin")
        self.assertEqual(sorted(p for p in paths if not p.startswith(prefixes)), [])
        self.assertFalse([p for p in paths if p.startswith("/dev")])
        runs = [n for n in ast.walk(self.tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "subprocess.run"]
        self.assertEqual(len(runs), 1)
        argv = ast.unparse(runs[0].args[0])
        self.assertTrue(argv.startswith("['/usr/bin/systemctl', 'show', '--no-pager', '--no-ask-password', '-p'"), argv)
        kws = {k.arg: ast.unparse(k.value) for k in runs[0].keywords}
        self.assertEqual((kws.get("timeout"), kws.get("check")), ("2", "False"))
        self.assertFalse({"input", "stdin", "shell"} & set(kws), kws)


AUDIT = r"""
import os, runpy, sys
events = []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
WATCH = {"open", "subprocess.Popen", "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown",
         "os.symlink", "os.link", "os.truncate", "os.utime", "socket.connect", "os.system", "os.exec", "os.posix_spawn",
         "fcntl.ioctl", "shutil.rmtree", "os.kill"}
def hook(event, args):
    if event in WATCH:
        if event == "open":
            path, mode, flags = args
            events.append([event, str(path), mode if isinstance(mode, str) else None,
                           flags if isinstance(flags, int) else None])
        else:
            events.append([event, repr(args)[:200]])
sys.addaudithook(hook)
sys.argv = [sys.argv[1]] + sys.argv[2:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as e:
    code = e.code
else:
    code = 0
sys.stderr.write("AUDIT " + __import__("json").dumps({"code": code, "events": events}) + "\n")
sys.exit(code)
"""


class Live(unittest.TestCase):
    """Read-only runs on this machine, exactly as the supervised run will start the probe."""

    @classmethod
    def setUpClass(cls):
        release = Path("/proc/sys/kernel/osrelease").read_text().strip()
        compat = Path("/proc/device-tree/compatible").read_bytes() if Path("/proc/device-tree/compatible").exists() else b""
        if release not in ("7.3.0-1-58-ARCH", "7.3.0-1-79-ARCH") or b"apple,j716c" not in compat:
            raise unittest.SkipTest("not a J716c on build 58 or 79")
        before = sorted((str(p), p.stat().st_mtime_ns) for p in CPU.rglob("*") if "scratch" not in p.parts)
        t0 = time.monotonic()
        cls.run_ = subprocess.run([sys.executable, "-IB", "-c", AUDIT, str(PROBE)], capture_output=True,
                                  text=True, timeout=30, check=False, cwd="/")
        cls.elapsed = time.monotonic() - t0
        cls.after_tree = sorted((str(p), p.stat().st_mtime_ns) for p in CPU.rglob("*") if "scratch" not in p.parts)
        cls.before_tree = before
        lines = [ln for ln in cls.run_.stderr.splitlines() if ln.startswith("AUDIT ")]
        cls.audit = json.loads(lines[-1][6:]) if lines else None
        cls.doc = json.loads(cls.run_.stdout)

    def test_exit_matches_verdict_and_is_fast(self):
        self.assertIn(self.run_.returncode, (0, 1))
        self.assertEqual(self.doc["exit"], self.run_.returncode)
        self.assertEqual(self.run_.returncode, {"pass": 0, "regression": 1}[self.doc["verdict"]])
        self.assertLess(self.elapsed, 5.0)
        self.assertEqual([ln for ln in self.run_.stderr.splitlines() if not ln.startswith("AUDIT ")], [])

    def test_no_writes_no_device_opens_one_subprocess(self):
        self.assertIsNotNone(self.audit)
        opens = [e for e in self.audit["events"] if e[0] == "open"]
        self.assertTrue(any(e[1] == "/sys/kernel/notes" for e in opens))
        writes = [e for e in opens if (e[2] and set(e[2]) & set("wax+")) or
                  (e[3] is not None and e[3] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))]
        self.assertEqual(writes, [])
        self.assertEqual([e for e in opens if e[1].startswith("/dev")], [])
        other = [e for e in self.audit["events"] if e[0] != "open"]
        self.assertEqual(len(other), 1, other)
        self.assertEqual(other[0][0], "subprocess.Popen")
        self.assertIn("'/usr/bin/systemctl', 'show'", other[0][1])
        self.assertEqual(self.before_tree, self.after_tree)  # no __pycache__, no files in the bundle

    def test_no_private_strings(self):
        out = self.run_.stdout
        user = pwd.getpwuid(os.getuid())
        private = {socket.gethostname(), user.pw_name, user.pw_dir, "/home/"}
        mid = Path("/etc/machine-id")
        if mid.exists():
            private.add(mid.read_text().strip())
        for s in private:
            self.assertNotIn(s, out)
        self.assertIsNone(re.search(r"(?i)\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b", out))
        self.assertNotIn("PARTUUID", out)
        self.assertNotIn("pid", json.dumps(self.doc["services"]).lower())

    def test_schema(self):
        for key in ("schema", "verdict", "exit", "checks", "counts", "elapsed_ms", "kernel", "cpufreq", "thermal",
                    "hwmon", "services", "runtime", "untested", "cmdline_flags", "board_j716c", "expect"):
            self.assertIn(key, self.doc)
        self.assertEqual(self.doc["schema"], P.SCHEMA)
        for c in self.doc["checks"]:
            self.assertIn(c["status"], ("pass", "fail", "warn", "skip", "untested"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
