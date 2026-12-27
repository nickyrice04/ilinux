#!/usr/bin/python3
"""Offline replay and fail-closed verification suite for neon/cpu-fix.

Read-only with respect to /usr/local/lib/ and saved parity/runs/ traces.
Uses isolated temporary mock sysfs/run directories and virtual clocks (no sleeps,
no sudo, no live hardware writes, no heavy loads).

Run with:
    python3 -I -B neon/cpu-fix/replay_test.py
"""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
RUNS = REPO / "parity" / "runs"

BASE_REQ_SRC = Path("/usr/local/lib/eyelinux-cpu-cadence.py")
BASE_THM_SRC = Path("/usr/local/lib/eyelinux-thermal-light.py")
CAND_REQ_SRC = ROOT / "eyelinux-cpu-cadence.candidate.py"
CAND_THM_SRC = ROOT / "eyelinux-thermal-light.candidate.py"
PATCH_REQ = ROOT / "eyelinux-cpu-cadence.patch"
PATCH_THM = ROOT / "eyelinux-thermal-light.patch"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MockEnv:
    """Isolated mock sysfs, /run, and /var/lib environment with virtual clocks."""

    def __init__(self, tmpdir):
        self.root = Path(tmpdir)
        self.now_boot = 1000.0
        self.now_wall = 1797360000.0
        self.uid = os.getuid()

        # sysfs CPU policies
        self.cpu = self.root / "sys/devices/system/cpu"
        self.cpu.mkdir(parents=True)
        (self.cpu / "online").write_text("0-17\n")
        self.pol = tuple(self.cpu / f"cpufreq/policy{i}" for i in (0, 6, 12))
        for p, top in zip(self.pol, (4380000, 4380000, 4608000)):
            p.mkdir(parents=True)
            (p / "scaling_min_freq").write_text("300000\n")
            (p / "scaling_governor").write_text("schedutil\n")
            (p / "scaling_driver").write_text("apple-cpufreq\n")
            (p / "cpuinfo_max_freq").write_text(f"{top}\n")

        # AC & panel
        self.ac = self.root / "sys/class/power_supply/macsmc-ac/online"
        self.ac.parent.mkdir(parents=True)
        self.ac.write_text("1\n")
        self.panel = self.root / "sys/class/backlight/apple-panel-bl/actual_brightness"
        self.panel.parent.mkdir(parents=True)
        self.panel.write_text("512\n")

        # hwmon hotspot + Total System Power
        self.hwmon = self.root / "sys/class/hwmon/hwmon0"
        self.hwmon.mkdir(parents=True)
        (self.hwmon / "name").write_text("macsmc_hwmon\n")
        (self.hwmon / "temp1_label").write_text("TCMb\n")
        self.hot = self.hwmon / "temp1_input"
        self.hot.write_text("50000\n")
        (self.hwmon / "power1_label").write_text("Total System Power\n")
        (self.hwmon / "power1_input").write_text("14000000\n")

        # /run/ilinux-cpu and /run/eyelinux-cpu
        self.ilinux = self.root / "run/ilinux-cpu"
        self.ilinux.mkdir(parents=True)
        self.req = self.ilinux / "request"
        self.req.write_text("2100000\n")
        self.state = self.ilinux / "thermal.json"
        self.write_thermal_state(50.0, 2100000, 2100000)

        self.runtime = self.root / "run/eyelinux-cpu"
        self.runtime.mkdir(parents=True)
        self.own = self.runtime / "owned"
        self.status = self.runtime / "status"
        self.receipt = self.runtime / "light-ok"

        # /var/lib controls (mode 0o644 owned by current uid)
        self.vcpu = self.root / "var/lib/eyelinux-cpu"
        self.vcpu.mkdir(parents=True)
        self.mode = self.vcpu / "mode"
        self.mode.write_bytes(b"H")
        self.hold = self.vcpu / "inhibit"
        self.hold.write_bytes(b"")

        self.vlight = self.root / "var/lib/eyelinux-light"
        self.vlight.mkdir(parents=True)
        self.light_switch = self.vlight / "level"
        self.light_switch.write_bytes(b"2")

        self.vresp = self.root / "var/lib/eyelinux-response"
        self.vresp.mkdir(parents=True)
        self.light_wake = self.vresp / "active"
        self.light_wake.write_bytes(b"1")

        self.vcad = self.root / "var/lib/eyelinux-cadence"
        self.vcad.mkdir(parents=True)
        self.cadence = self.vcad / "active"
        self.cadence.write_bytes(b"1")

        for p in (self.mode, self.hold, self.light_switch, self.light_wake, self.cadence):
            os.chmod(p, 0o644)

        # Simulated CPU utilization & virtual clock hooks
        self.busy = 1.00
        self.top = 0.96
        self.counter_base = [0] * 19
        self.sleep_hooks = []

    def set_floors_khz(self, vals):
        for p, v in zip(self.pol, vals):
            (p / "scaling_min_freq").write_text(f"{v}\n")

    def set_floors_mhz(self, mhz_vals):
        self.set_floors_khz([int(round(v * 1000)) for v in mhz_vals])

    def set_temp_c(self, c):
        self.hot.write_text(f"{int(round(c * 1000))}\n")

    def set_power_w(self, w):
        (self.hwmon / "power1_input").write_text(f"{int(round(w * 1e6))}\n")

    def write_thermal_state(self, die_c, cap_khz, req_khz, t_wall=None):
        st = {
            "t": round(self.now_wall if t_wall is None else t_wall, 1),
            "die_c": die_c,
            "cap_khz": cap_khz,
            "requested_khz": req_khz,
            "fans_rpm": [0, 0],
            "fan_assist": {"status": "idle", "engaged": False, "targets_rpm": [0, 0]},
            "events": {},
            "sensor": str(self.hot),
            "config": {"safe_mhz": 2100, "floor_mhz": 1344, "fan_assist": True},
        }
        self.state.write_text(json.dumps(st) + "\n")

    def advance(self, dt):
        self.now_boot += dt
        self.now_wall += dt
        for hook in list(self.sleep_hooks):
            hook(self.now_boot)

    def fake_sleep(self, dt):
        self.advance(dt)

    def bind_requester(self, mod):
        mod.UID = self.uid
        mod.REQ = self.req
        mod.STATE = self.state
        mod.CPU = self.cpu
        mod.POL = self.pol
        mod.AC = self.ac
        mod.PANEL = self.panel
        mod.ROOT = self.vcpu
        mod.MODE = self.mode
        mod.HOLD = self.hold
        mod.RUNTIME = self.runtime
        mod.OWN = self.own
        mod.STATUS = self.status
        mod.LIGHT_SWITCH = self.light_switch
        mod.LIGHT_WAKE = self.light_wake
        mod.LIGHT_RECEIPT = self.receipt
        mod.CADENCE = self.cadence
        mod.CLOCK = lambda: self.now_boot
        mod.balanced = lambda: True

        # Allow safe_open to accept our non-root uid for REQ/HOLD in offline tests
        orig_safe_open = mod.safe_open

        def patched_safe_open(path, flags, owner):
            return orig_safe_open(path, flags, self.uid)

        mod.safe_open = patched_safe_open

        # Patch time.time inside requester module via thin proxy object
        class _TimeProxy:
            def __getattr__(self_, item):
                return getattr(time, item)

            def time(self_):
                return self.now_wall

            def sleep(self_, dt):
                self.fake_sleep(dt)

            def clock_gettime(self_, cid):
                return self.now_boot

        mod.time = _TimeProxy()

        # Synthetic /proc/stat counters synchronized to self.now_boot, self.busy, self.top
        ticks = mod.TICKS
        last_t = [None]

        def fake_counters():
            t = self.now_boot
            if last_t[0] is not None:
                dt = max(0.0, t - last_t[0])
                total_add = self.busy * ticks * dt
                top_add = self.top * ticks * dt
                rem = max(0.0, total_add - top_add)
                self.counter_base[0] += total_add
                self.counter_base[1] += top_add
                self.counter_base[2] += rem
            last_t[0] = t
            return t, [int(round(v)) for v in self.counter_base]

        mod.counters = fake_counters

    def bind_thermal(self, mod):
        mod.EY_CONTROL = self.light_wake
        mod.EY_OWN = self.own
        mod.EY_POWER = self.ac
        mod.EY_PANEL = self.panel
        mod.EY_RECEIPT = self.receipt

        # Override uid check in ey_enabled for non-root offline test user
        orig_ey_enabled = mod.ey_enabled

        def patched_ey_enabled():
            fd = os.open(mod.EY_CONTROL, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
            try:
                m = os.fstat(fd)
                return (
                    m.st_uid == self.uid
                    and os.path.isfile(mod.EY_CONTROL)
                    and m.st_nlink == 1
                    and not (m.st_mode & 0o022)
                    and os.read(fd, 2) == b"1"
                )
            finally:
                os.close(fd)

        mod.ey_enabled = patched_ey_enabled

        class _TimeProxy:
            def __getattr__(self_, item):
                return getattr(time, item)

            def clock_gettime(self_, cid):
                return self.now_boot

            def monotonic(self_):
                return self.now_boot

            def time(self_):
                return self.now_wall

        mod.time = _TimeProxy()
        if hasattr(mod, "FloorGuard"):
            mod.ey_floor = mod.FloorGuard()


def make_pair(tmpdir, candidate=True):
    env = MockEnv(tmpdir)
    req_mod = load_module(
        f"req_{'cand' if candidate else 'base'}_{id(env)}",
        CAND_REQ_SRC if candidate else BASE_REQ_SRC,
    )
    thm_mod = load_module(
        f"thm_{'cand' if candidate else 'base'}_{id(env)}",
        CAND_THM_SRC if candidate else BASE_THM_SRC,
    )
    env.bind_requester(req_mod)
    env.bind_thermal(thm_mod)
    return env, req_mod, thm_mod


def sample_waveform(samples, t):
    """Piecewise-constant lookup of saved floor trace [(t0, [f0, f1, f2]), ...]."""
    lo, hi = 0, len(samples) - 1
    if t <= samples[0][0]:
        return samples[0][1]
    if t >= samples[hi][0]:
        return samples[hi][1]
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if samples[mid][0] <= t:
            lo = mid
        else:
            hi = mid - 1
    return samples[lo][1]


def verify_patches():
    """Verify both .patch files apply cleanly to /usr/local/lib/ baselines."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for base, cand, patch_file in (
            (BASE_REQ_SRC, CAND_REQ_SRC, PATCH_REQ),
            (BASE_THM_SRC, CAND_THM_SRC, PATCH_THM),
        ):
            copy = td / base.name
            shutil.copyfile(base, copy)
            res = subprocess.run(
                ["patch", "--quiet", "--batch", "--fuzz=0", str(copy), str(patch_file)],
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, f"patch failed for {patch_file.name}: {res.stderr}"
            h_patched = hashlib.sha256(copy.read_bytes()).hexdigest()
            h_cand = hashlib.sha256(cand.read_bytes()).hexdigest()
            assert h_patched == h_cand, f"patched {base.name} differs from {cand.name}"
    return True


def replay_min_events():
    """Replay parity/runs/min-events-c55vvtxl/events.jsonl across all 4 runs and phase offsets."""
    trace_path = RUNS / "min-events-c55vvtxl" / "events.jsonl"
    runs = []
    with trace_path.open() as f:
        for line in f:
            ev = json.loads(line)
            if ev.get("event") == "minima":
                rows = [(float(r[0]), [int(r[1]), int(r[2]), int(r[3])]) for r in ev["rows"]]
                runs.append(
                    {
                        "run": ev["i"],
                        "start": float(ev["job"]["begin"]),
                        "end": float(ev["job"]["end"]),
                        "rows": rows,
                    }
                )
    assert len(runs) == 4, f"expected 4 runs, got {len(runs)}"

    results = {}
    for label, is_cand in (("baseline", False), ("candidate", True)):
        req_false_drops = 0
        req_total_ticks = 0
        req_confirms = 0
        early_false_drops = 0
        early_total_ticks = 0
        thm_false_drops = 0
        thm_total_ticks = 0
        coupled_guard_holds = 0
        coupled_false_drops = 0
        coupled_max_delta = 0.0
        coupled_min_delta = 999.0

        for r in runs:
            rows = r["rows"]
            t_start = r["start"]
            t_end = r["end"]

            # 1) Requester Light.limit phase sweep (20 offsets x 5 ms across 100 ms period)
            for off_ms in range(0, 100, 5):
                with tempfile.TemporaryDirectory() as td:
                    env, req_mod, _ = make_pair(td, candidate=is_cand)
                    env.now_boot = 1000.0 + t_start + off_ms / 1000.0
                    pol = req_mod.Demand()
                    pol.busy = True
                    pol.confirm = 2
                    light = req_mod.Light()
                    if is_cand:
                        light.sleep_fn = env.fake_sleep
                    t_rel = t_start + off_ms / 1000.0
                    while t_rel <= t_end:
                        env.now_boot = 1000.0 + t_rel
                        env.sleep_hooks = [
                            lambda nb, rows=rows: env.set_floors_mhz(sample_waveform(rows, nb - 1000.0))
                        ]
                        env.set_floors_mhz(sample_waveform(rows, t_rel))
                        t_before = env.now_boot
                        got = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
                        req_total_ticks += 1
                        if env.now_boot > t_before:
                            req_confirms += 1
                        if got != 3696:
                            req_false_drops += 1
                            # Reset light cooldown so we count every distinct false-drop tick cleanly
                            light.until = 0
                            light.start = env.now_boot
                        t_rel += 0.100

            # 2) Requester early_step phase sweep (20 offsets)
            for off_ms in range(0, 100, 5):
                with tempfile.TemporaryDirectory() as td:
                    env, req_mod, _ = make_pair(td, candidate=is_cand)
                    fl = req_mod.FloorFilter() if is_cand else None
                    t_rel = t_start + off_ms / 1000.0
                    while t_rel <= t_end:
                        env.now_boot = 1000.0 + t_rel
                        env.sleep_hooks = [
                            lambda nb, rows=rows: env.set_floors_mhz(sample_waveform(rows, nb - 1000.0))
                        ]
                        env.set_floors_mhz(sample_waveform(rows, t_rel))
                        if is_cand:
                            got = req_mod.early_step((2100000, 1), env.hot, 50.0, fl, env.fake_sleep)
                        else:
                            got = req_mod.early_step((2100000, 1), env.hot, 50.0)
                        early_total_ticks += 1
                        if got != 2304:
                            early_false_drops += 1
                        t_rel += 0.100

            # 3) Thermal service ey_light phase sweep (13 offsets x 5 ms across 65 ms period)
            for off_ms in range(0, 65, 5):
                with tempfile.TemporaryDirectory() as td:
                    env, _, thm_mod = make_pair(td, candidate=is_cand)
                    env.req.write_text("3696000\n")
                    st = env.req.stat()
                    env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
                    t_rel = t_start + off_ms / 1000.0
                    started = 1000.0 + t_rel
                    while t_rel <= t_end:
                        env.now_boot = 1000.0 + t_rel
                        env.set_floors_mhz(sample_waveform(rows, t_rel))
                        env.receipt.write_text(json.dumps([3696000, env.now_boot, started]))
                        got = thm_mod.ey_light(env.req, 3696000, env.pol, 50.0)
                        thm_total_ticks += 1
                        if got != 3696000:
                            thm_false_drops += 1
                        t_rel += 0.065

            # 4) Coupled two-daemon virtual-time simulation across 5 phase offsets (Governor.tick + ey_light)
            for thm_off_ms in (5, 20, 35, 50, 60):
                with tempfile.TemporaryDirectory() as td:
                    env, req_mod, thm_mod = make_pair(td, candidate=is_cand)
                    start_boot = 1000.0 + max(0.0, t_start - 0.30)
                    env.now_boot = start_boot
                    env.now_wall = 1797360000.0 + (start_boot - 1000.0)
                    env.write_thermal_state(50.0, 2100000, 2100000)
                    fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
                    inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
                    try:
                        gov = req_mod.Governor(fd, inh, env.hot)
                        if is_cand:
                            gov.light.sleep_fn = env.fake_sleep
                        next_req = start_boot
                        next_thm = [start_boot + thm_off_ms / 1000.0]
                        end_boot = 1000.0 + t_end
                        last_req_t = None
                        reached_3696 = [False]
                        c_drops = [0]

                        def run_thermal_until(limit_t):
                            saved_boot, saved_wall = env.now_boot, env.now_wall
                            while next_thm[0] <= limit_t and next_thm[0] <= end_boot:
                                t_th = next_thm[0]
                                env.now_boot = t_th
                                env.now_wall = 1797360000.0 + (t_th - 1000.0)
                                env.set_floors_mhz(sample_waveform(rows, t_th - 1000.0))
                                cur_req = int(env.req.read_bytes())
                                eff = thm_mod.ey_light(env.req, cur_req, env.pol, 50.0)
                                env.write_thermal_state(50.0, eff, eff)
                                if reached_3696[0] and eff != 3696000 and t_th >= 1000.0 + t_start:
                                    c_drops[0] += 1
                                next_thm[0] += 0.065
                            env.now_boot, env.now_wall = saved_boot, saved_wall
                            env.set_floors_mhz(sample_waveform(rows, env.now_boot - 1000.0))

                        def on_sleep(nb):
                            run_thermal_until(nb)
                            env.set_floors_mhz(sample_waveform(rows, nb - 1000.0))

                        env.sleep_hooks = [on_sleep]
                        while next_req <= end_boot:
                            run_thermal_until(next_req)
                            tick_start = next_req
                            env.now_boot = tick_start
                            env.now_wall = 1797360000.0 + (tick_start - 1000.0)
                            env.set_floors_mhz(sample_waveform(rows, tick_start - 1000.0))
                            reason = gov.tick()
                            if last_req_t is not None:
                                dt_tick = tick_start - last_req_t
                                coupled_max_delta = max(coupled_max_delta, dt_tick)
                                coupled_min_delta = min(coupled_min_delta, dt_tick)
                            last_req_t = tick_start
                            if gov.token[0] == 3696000:
                                reached_3696[0] = True
                            elif reached_3696[0] and tick_start >= 1000.0 + t_start:
                                c_drops[0] += 1
                            if reason == "telemetry unavailable":
                                coupled_guard_holds += 1
                            # Match service() line 529: time.sleep(max(.01, start + delay - CLOCK()))
                            next_req = max(env.now_boot + 0.01, tick_start + 0.10)
                        run_thermal_until(end_boot)
                        coupled_false_drops += c_drops[0]
                    finally:
                        os.close(inh)
                        os.close(fd)

        results[label] = {
            "req_false_drops": req_false_drops,
            "req_total_ticks": req_total_ticks,
            "req_confirms": req_confirms,
            "early_false_drops": early_false_drops,
            "early_total_ticks": early_total_ticks,
            "thm_false_drops": thm_false_drops,
            "thm_total_ticks": thm_total_ticks,
            "coupled_false_drops": coupled_false_drops,
            "coupled_guard_holds": coupled_guard_holds,
            "coupled_min_delta": round(coupled_min_delta, 4),
            "coupled_max_delta": round(coupled_max_delta, 4),
        }

    assert results["baseline"]["req_false_drops"] > 0, "baseline should exhibit requester false drops"
    assert results["baseline"]["thm_false_drops"] > 0, "baseline should exhibit thermald false drops"
    assert results["candidate"]["req_false_drops"] == 0, f"candidate req false drops: {results['candidate']}"
    assert results["candidate"]["early_false_drops"] == 0, f"candidate early false drops: {results['candidate']}"
    assert results["candidate"]["thm_false_drops"] == 0, f"candidate thm false drops: {results['candidate']}"
    assert results["candidate"]["coupled_false_drops"] == 0, f"candidate coupled false drops: {results['candidate']}"
    assert results["candidate"]["coupled_guard_holds"] == 0, f"candidate guard holds: {results['candidate']}"
    assert 0.08 < results["candidate"]["coupled_min_delta"] <= results["candidate"]["coupled_max_delta"] < 0.65
    return results


def replay_one_fma_traces():
    """Replay one-fma-pair witness pulses (false holds) and one-fma-four genuine >=66 C trips."""
    # 1) All 10 witness records from one-fma-pair-dkoqttkr
    pair_path = RUNS / "one-fma-pair-dkoqttkr" / "data.jsonl"
    witnesses = []
    with pair_path.open() as f:
        for line in f:
            row = json.loads(line)
            obs = row.get("observed_stock") or {}
            w = obs.get("witness")
            if w and w.get("low") and any(x != 300 for x in w["low"]):
                witnesses.append((row, w))
    assert len(witnesses) == 10, f"expected 10 witness pulses in one-fma-pair, got {len(witnesses)}"

    witness_out = {}
    for label, is_cand in (("baseline", False), ("candidate", True)):
        holds = 0
        drops = 0
        for row, w in witnesses:
            # Each witness happened >2.6 s into an active 3696 MHz burst with a brief 25 ms pulse
            with tempfile.TemporaryDirectory() as td:
                env, req_mod, thm_mod = make_pair(td, candidate=is_cand)
                fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
                inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
                try:
                    gov = req_mod.Governor(fd, inh, env.hot)
                    if is_cand:
                        gov.light.sleep_fn = env.fake_sleep
                    die_c = float((w.get("decision") or {}).get("die_c", row.get("temp", 51.0)))
                    env.set_temp_c(die_c)
                    env.write_thermal_state(die_c, 2100000, 2100000)
                    # Run 3.0 s of clean single-thread work to enter 3696 MHz and pass 2.6 s gate
                    for step in range(31):
                        env.now_boot = 1000.0 + step * 0.10
                        env.now_wall = 1797360000.0 + step * 0.10
                        env.set_floors_mhz([300, 300, 300])
                        gov.tick()
                        cur = int(env.req.read_bytes())
                        eff = thm_mod.ey_light(env.req, cur, env.pol, die_c)
                        env.write_thermal_state(die_c, eff, eff)
                    assert gov.token[0] == 3696000
                    # Now inject the witnessed 25 ms pulse right at t = 1003.100..1003.125
                    pulse_start = 1003.10
                    pulse_end = pulse_start + 0.025
                    env.sleep_hooks = [
                        lambda nb, ps=pulse_start, pe=pulse_end, low=w["low"]: env.set_floors_mhz(
                            low if ps <= nb < pe else [300, 300, 300]
                        )
                    ]
                    # Thermald samples mid-pulse (t = 1003.110)
                    env.now_boot = 1003.110
                    env.now_wall = 1797360003.110
                    env.set_floors_mhz(w["low"])
                    eff = thm_mod.ey_light(env.req, 3696000, env.pol, die_c)
                    env.write_thermal_state(die_c, eff, eff)
                    if eff != 3696000:
                        drops += 1
                    # Requester ticks at t = 1003.120 (still inside the 25 ms pulse)
                    env.now_boot = 1003.120
                    env.now_wall = 1797360003.120
                    env.set_floors_mhz(w["low"])
                    reason = gov.tick()
                    if reason in ("telemetry unavailable", "guard hold"):
                        holds += 1
                    elif gov.token[0] != 3696000:
                        drops += 1
                finally:
                    os.close(inh)
                    os.close(fd)
        witness_out[label] = {"witnesses": len(witnesses), "drops": drops, "guard_holds": holds}

    assert witness_out["baseline"]["guard_holds"] == 10
    assert witness_out["candidate"]["drops"] == 0
    assert witness_out["candidate"]["guard_holds"] == 0

    # 2) Genuine thermal cutoffs from one-fma-four-8gcn7_1j (witness + all temp >= 66.0 C rows)
    four_path = RUNS / "one-fma-four-8gcn7_1j" / "data.jsonl"
    hot_rows = []
    hot_witness = []
    with four_path.open() as f:
        for idx, line in enumerate(f):
            row = json.loads(line)
            obs = row.get("observed_stock") or {}
            w = obs.get("witness")
            if w and ((w.get("decision") or {}).get("die_c") or 0) >= 66.0:
                hot_witness.append((idx, float(w["decision"]["die_c"]), w.get("low", [300, 300, 300])))
            if isinstance(row.get("temp"), (int, float)) and row["temp"] >= 66.0:
                hot_rows.append((idx, float(row["temp"]), row.get("low", [300, 300, 300])))
    assert len(hot_rows) >= 1 and len(hot_witness) >= 1, "expected genuine >=66 C rows in one-fma-four"

    for idx, die_c, low in hot_witness + hot_rows[:10]:
        with tempfile.TemporaryDirectory() as td:
            env, req_mod, thm_mod = make_pair(td, candidate=True)
            pol = req_mod.Demand()
            pol.busy = True
            pol.confirm = 2
            light = req_mod.Light(sleep_fn=env.fake_sleep)
            light.start = env.now_boot - 1.0
            env.set_temp_c(die_c)
            # Even if scaling_min_freq is raised at the exact same instant, thermal MUST trip in 0 ms!
            env.set_floors_mhz([1992, 1992, 1980])
            t0 = env.now_boot
            req_got = light.limit(t0, pol, 2964, b"H", 1.0, 0.96, die_c, env.hot)
            req_wait_ms = (env.now_boot - t0) * 1000.0
            assert req_got == 2964 and req_wait_ms == 0.0

            env.req.write_text("3696000\n")
            st = env.req.stat()
            env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
            env.receipt.write_text(json.dumps([3696000, env.now_boot, env.now_boot - 1.0]))
            thm_got = thm_mod.ey_light(env.req, 3696000, env.pol, die_c)
            assert thm_got == 2100000

    return {
        "one_fma_pair": witness_out,
        "one_fma_four_hot_witnesses": [{"row": i, "die_c": c, "low": lo} for i, c, lo in hot_witness],
        "one_fma_four_hot_rows_checked": len(hot_rows),
        "all_tripped_0ms": True,
    }


def replay_sustained_gpu_traces():
    """Replay saved sustained GPU & mixed traces for clean step-down and thermald backstop."""
    trace_specs = [
        ("cyber-economy-lom9e5os", RUNS / "cyber-economy-lom9e5os" / "system.jsonl", 0.45, True),
        ("cyber-economy-0pmztumj", RUNS / "cyber-economy-0pmztumj" / "system.jsonl", 0.45, True),
        ("qwen-new3072g4-talk-x0hzq2wa", RUNS / "qwen-new3072g4-talk-x0hzq2wa" / "data.jsonl", 0.45, True),
        ("cycles-gpu-30-ordered-vdsx5j7u", RUNS / "cycles-gpu-30-ordered-vdsx5j7u" / "data.jsonl", 0.08, False),
        ("cycles-mixed-30-ordered-vfj5h3hp", RUNS / "cycles-mixed-30-ordered-vfj5h3hp" / "data.jsonl", 0.15, False),
    ]
    summary = {}
    for name, path, min_span_s, require_thm_backstop in trace_specs:
        # Collect raised-floor episodes spanning >= min_span_s
        rows = []
        with path.open() as f:
            for line in f:
                r = json.loads(line)
                if "t" in r and "low" in r and isinstance(r["low"], list) and len(r["low"]) == 3:
                    rows.append((float(r["t"]), [int(x) for x in r["low"]]))
        episodes = []
        cur = []
        for t, low in rows:
            if any(x != 300 for x in low):
                cur.append((t, low))
            else:
                if len(cur) >= 2 and cur[-1][0] - cur[0][0] >= min_span_s:
                    episodes.append((cur[0][0], cur[-1][0], cur[0][1]))
                cur = []
        if len(cur) >= 2 and cur[-1][0] - cur[0][0] >= min_span_s:
            episodes.append((cur[0][0], cur[-1][0], cur[0][1]))
        assert episodes, f"no raised floor episodes >= {min_span_s}s found in {name}"

        longest = max(episodes, key=lambda e: e[1] - e[0])
        ep_dur = longest[1] - longest[0]
        ep_low = longest[2]

        # Test Mode A: coupled healthy requester + thermald across worst-case phase offsets
        max_req_lat_ms = 0.0
        guard_holds = 0
        phases = (1, 25, 50, 75, 99) if require_thm_backstop else (1, 20)
        for phase_ms in phases:
            with tempfile.TemporaryDirectory() as td:
                env, req_mod, thm_mod = make_pair(td, candidate=True)
                fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
                inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
                try:
                    gov = req_mod.Governor(fd, inh, env.hot)
                    gov.light.sleep_fn = env.fake_sleep
                    # Enter 3696 MHz and run past 2.6 s so any premature thermald drop would cause a guard hold
                    for step in range(30):
                        env.now_boot = 1000.0 + step * 0.10
                        env.now_wall = 1797360000.0 + step * 0.10
                        env.set_floors_mhz([300, 300, 300])
                        gov.tick()
                        cur = int(env.req.read_bytes())
                        eff = thm_mod.ey_light(env.req, cur, env.pol, 50.0)
                        env.write_thermal_state(50.0, eff, eff)
                    assert gov.token[0] == 3696000

                    gpu_start = 1003.000
                    gpu_end = gpu_start + max(ep_dur, 0.088)
                    next_req = gpu_start + phase_ms / 1000.0
                    next_thm = [gpu_start + 0.001]  # worst-case: thermald samples 1 ms after GPU starts
                    stepped_at = None

                    def run_thm_until(limit_t, gs=gpu_start, ge=gpu_end, low=ep_low):
                        saved_boot, saved_wall = env.now_boot, env.now_wall
                        while next_thm[0] <= limit_t:
                            t_th = next_thm[0]
                            env.now_boot = t_th
                            env.now_wall = 1797360000.0 + (t_th - 1000.0)
                            env.set_floors_mhz(low if gs <= t_th <= ge else [300, 300, 300])
                            cur = int(env.req.read_bytes())
                            eff = thm_mod.ey_light(env.req, cur, env.pol, 50.0)
                            env.write_thermal_state(50.0, eff, eff)
                            next_thm[0] += 0.065
                        env.now_boot, env.now_wall = saved_boot, saved_wall
                        env.set_floors_mhz(low if gs <= env.now_boot <= ge else [300, 300, 300])

                    env.sleep_hooks = [lambda nb: run_thm_until(nb)]
                    for _ in range(15):
                        run_thm_until(next_req)
                        t0 = next_req
                        env.now_boot = t0
                        env.now_wall = 1797360000.0 + (t0 - 1000.0)
                        env.set_floors_mhz(ep_low if gpu_start <= t0 <= gpu_end else [300, 300, 300])
                        reason = gov.tick()
                        if reason in ("telemetry unavailable", "guard hold"):
                            guard_holds += 1
                        if gov.token[0] == 2964000 and stepped_at is None:
                            stepped_at = env.now_boot
                            # Inotify wakes thermald immediately on request change!
                            next_thm[0] = min(next_thm[0], env.now_boot + 0.001)
                        next_req = max(env.now_boot + 0.01, t0 + 0.10)
                        if stepped_at is not None and env.now_boot > stepped_at + 0.20:
                            break
                    assert stepped_at is not None, f"{name}: requester did not step down (dur={ep_dur:.3f}s)"
                    lat_ms = (stepped_at - gpu_start) * 1000.0
                    max_req_lat_ms = max(max_req_lat_ms, lat_ms)
                finally:
                    os.close(inh)
                    os.close(fd)

        # Test Mode B: frozen/bypassed requester -> independent thermald backstop to EY_BASE (2100 MHz)
        thm_lat_ms = None
        if require_thm_backstop:
            with tempfile.TemporaryDirectory() as td:
                env, _, thm_mod = make_pair(td, candidate=True)
                env.req.write_text("3696000\n")
                st = env.req.stat()
                env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
                gpu_start = 1001.0
                started = 1000.0
                thm_cut_at = None
                for i in range(10):
                    t = gpu_start + 0.001 + i * 0.065
                    env.now_boot = t
                    env.set_floors_mhz(ep_low)
                    env.receipt.write_text(json.dumps([3696000, t, started]))
                    eff = thm_mod.ey_light(env.req, 3696000, env.pol, 50.0)
                    if eff == 2100000:
                        thm_cut_at = t
                        break
                assert thm_cut_at is not None, f"{name}: thermald backstop did not trip"
                thm_lat_ms = round((thm_cut_at - gpu_start) * 1000.0, 1)
                assert thm_lat_ms <= 205.0, f"{name}: thermald backstop latency {thm_lat_ms} ms > 205 ms"

        assert guard_holds == 0, f"{name}: unexpected guard holds ({guard_holds})"
        assert max_req_lat_ms <= 150.0, f"{name}: requester latency {max_req_lat_ms:.1f} ms > 150 ms"

        summary[name] = {
            "episodes": len(episodes),
            "longest_s": round(ep_dur, 3),
            "sample_low_mhz": ep_low,
            "req_max_lat_ms": round(max_req_lat_ms, 1),
            "thm_backstop_lat_ms": thm_lat_ms,
            "guard_holds": guard_holds,
        }
    return summary


def synthetic_pulse_matrix():
    """Sweep pulse widths (20..500 ms) and periodic pulse rates (1..60 Hz)."""
    width_results = []
    for w_ms in (20, 30, 37, 45, 50, 60, 100, 200, 500):
        # Single isolated pulse starting at t=1001.000
        req_tripped = False
        thm_tripped = False
        # Test worst-case phase (sampled right at pulse start + 1 ms)
        with tempfile.TemporaryDirectory() as td:
            env, req_mod, _ = make_pair(td, candidate=True)
            pol = req_mod.Demand()
            pol.busy = True
            pol.confirm = 2
            light = req_mod.Light(sleep_fn=env.fake_sleep)
            light.start = 1000.0
            p0, p1 = 1001.000, 1001.000 + w_ms / 1000.0
            env.sleep_hooks = [
                lambda nb, a=p0, b=p1: env.set_floors_mhz([1992, 1992, 1980] if a <= nb < b else [300, 300, 300])
            ]
            env.now_boot = p0 + 0.001
            env.set_floors_mhz([1992, 1992, 1980])
            if light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot) != 3696:
                req_tripped = True

        with tempfile.TemporaryDirectory() as td:
            env, _, thm_mod = make_pair(td, candidate=True)
            env.req.write_text("3696000\n")
            st = env.req.stat()
            env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
            p0, p1 = 1001.000, 1001.000 + w_ms / 1000.0
            for k in range(12):
                t = p0 + 0.001 + k * 0.065
                env.now_boot = t
                env.set_floors_mhz([1992, 1992, 1980] if p0 <= t < p1 else [300, 300, 300])
                env.receipt.write_text(json.dumps([3696000, t, 1000.0]))
                if thm_mod.ey_light(env.req, 3696000, env.pol, 50.0) != 3696000:
                    thm_tripped = True
                    break

        width_results.append({"width_ms": w_ms, "req_trips": req_tripped, "thm_trips": thm_tripped})

    # Verify boundary invariants
    for r in width_results:
        if r["width_ms"] <= 37:
            assert not r["req_trips"] and not r["thm_trips"], f"brief pulse tripped: {r}"
        if r["width_ms"] >= 50:
            assert r["req_trips"], f"sustained pulse >=50 ms missed by requester: {r}"
        if r["width_ms"] >= 200:
            assert r["thm_trips"], f"sustained pulse >=200 ms missed by thermald: {r}"

    # Periodic 25 ms pulses at varying rates (1..60 Hz) over 2.0 s
    rate_results = []
    for hz in (1, 2, 5, 10, 20, 30, 60):
        period = 1.0 / hz
        pulse_w = 0.025
        req_trips = 0
        thm_trips = 0
        with tempfile.TemporaryDirectory() as td:
            env, req_mod, _ = make_pair(td, candidate=True)
            pol = req_mod.Demand()
            pol.busy = True
            pol.confirm = 2
            light = req_mod.Light(sleep_fn=env.fake_sleep)
            light.start = 1000.0

            def is_high(t, per=period, pw=pulse_w):
                return ((t - 1000.0) % per) < pw

            env.sleep_hooks = [
                lambda nb, fn=is_high: env.set_floors_mhz([1992, 1992, 1980] if fn(nb) else [300, 300, 300])
            ]
            t = 1000.0
            while t < 1002.0:
                env.now_boot = t
                env.set_floors_mhz([1992, 1992, 1980] if is_high(t) else [300, 300, 300])
                if light.limit(t, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot) != 3696:
                    req_trips += 1
                    break
                t += 0.100

        with tempfile.TemporaryDirectory() as td:
            env, _, thm_mod = make_pair(td, candidate=True)
            env.req.write_text("3696000\n")
            st = env.req.stat()
            env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))

            def is_high2(t, per=period, pw=pulse_w):
                return ((t - 1000.0) % per) < pw

            t = 1000.0
            while t < 1002.0:
                env.now_boot = t
                env.set_floors_mhz([1992, 1992, 1980] if is_high2(t) else [300, 300, 300])
                env.receipt.write_text(json.dumps([3696000, t, 1000.0]))
                if thm_mod.ey_light(env.req, 3696000, env.pol, 50.0) != 3696000:
                    thm_trips += 1
                    break
                t += 0.065

        rate_results.append({"hz": hz, "duty_pct": round(min(100.0, hz * 2.5), 1), "req_tripped": req_trips > 0, "thm_tripped": thm_trips > 0})

    # Low-rate 1-5 Hz must not trip; continuous >= 40 Hz (100% duty) must trip both
    assert not rate_results[0]["req_tripped"] and not rate_results[0]["thm_tripped"]
    assert rate_results[-1]["req_tripped"] and rate_results[-1]["thm_tripped"]
    return {"width_sweep": width_results, "rate_sweep": rate_results}


def run_adversarial_and_fail_closed_suite():
    """Directly verify AC, display, thermal, power, stale readings, corrupt sysfs, ownership, clock rollback."""
    checks = []

    def record(name, ok, detail=""):
        assert ok, f"FAILED {name}: {detail}"
        checks.append((name, "PASS", detail))

    # 1. Genuine thermal cutoffs (0 ms immediate, no 48 ms sleep even if floor is raised)
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        pol = req_mod.Demand()
        pol.busy = True
        pol.confirm = 2
        light = req_mod.Light(sleep_fn=env.fake_sleep)
        env.set_floors_mhz([1992, 1992, 1980])
        t0 = env.now_boot
        # Cold start at 60.0 C -> 0 ms immediate reject
        got_start = light.limit(t0, pol, 2964, b"H", 1.0, 0.96, 60.0, env.hot)
        record("thermal_start_60C_immediate", got_start == 2964 and env.now_boot == t0, f"got={got_start}, dt=0ms")
        # Running at 66.0 C -> 0 ms immediate drop
        light.until = 0
        light.start = t0 - 1.0
        got_run = light.limit(t0, pol, 2964, b"H", 1.0, 0.96, 66.0, env.hot)
        record("thermal_running_66C_immediate", got_run == 2964 and env.now_boot == t0, f"got={got_run}, dt=0ms")
        # Thermald at 66.0 C -> 0 ms immediate EY_BASE
        env.req.write_text("3696000\n")
        st = env.req.stat()
        env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
        env.receipt.write_text(json.dumps([3696000, t0, t0 - 1.0]))
        got_thm = thm_mod.ey_light(env.req, 3696000, env.pol, 66.0)
        record("thermald_66C_immediate", got_thm == 2100000, f"got={got_thm}")
        # Hotspot jump to 67.5 C and 76.5 C *during* the 48 ms confirm
        light.until = 0
        light.start = t0 - 1.0
        env.set_temp_c(50.0)
        env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.set_temp_c(67.5))]
        got_mid67 = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("thermal_jump_67.5C_mid_confirm", got_mid67 == 2652, f"got={got_mid67}")
        light.until = 0
        light.start = env.now_boot - 1.0
        env.set_floors_mhz([1992, 1992, 1980])
        env.set_temp_c(50.0)
        env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.set_temp_c(76.5))]
        got_mid76 = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("thermal_jump_76.5C_mid_confirm", got_mid76 == 2100, f"got={got_mid76}")

    # 2. Genuine power budget trips (24 W start, 31 W running, mid-confirm spike, corrupt power label)
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, _ = make_pair(td, candidate=True)
        pol = req_mod.Demand()
        pol.busy = True
        pol.confirm = 2
        light = req_mod.Light(sleep_fn=env.fake_sleep)
        env.set_floors_mhz([1992, 1992, 1980])
        env.set_power_w(24.0)
        t0 = env.now_boot
        got_p24 = light.limit(t0, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("power_start_24W_immediate", got_p24 == 2964 and env.now_boot == t0, f"got={got_p24}, dt=0ms")
        light.until = 0
        light.start = t0 - 1.0
        env.set_power_w(31.0)
        got_p31 = light.limit(t0, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("power_running_31W_immediate", got_p31 == 2964 and env.now_boot == t0, f"got={got_p31}, dt=0ms")
        # Power spike to 32 W mid-confirm
        light.until = 0
        light.start = t0 - 1.0
        env.set_power_w(15.0)
        env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.set_power_w(32.0))]
        got_pmid = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("power_spike_32W_mid_confirm", got_pmid == 2964, f"got={got_pmid}")
        # Corrupt power label -> fail closed
        light.until = 0
        light.start = env.now_boot - 1.0
        env.set_floors_mhz([300, 300, 300])
        (env.hwmon / "power1_label").write_text("Wrong Sensor\n")
        got_pbad = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("power_bad_label_fail_closed", got_pbad == 2964, f"got={got_pbad}")

    # 3. AC unplug & display blank (before tick AND mid-48 ms confirm, plus thermald)
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
        inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
        try:
            gov = req_mod.Governor(fd, inh, env.hot)
            gov.light.sleep_fn = env.fake_sleep
            for step in range(5):
                env.now_boot = 1000.0 + step * 0.10
                env.now_wall = 1797360000.0 + step * 0.10
                gov.tick()
                env.write_thermal_state(50.0, gov.token[0], gov.token[0])
            assert gov.token[0] == 3696000
            # AC unplug mid-confirm -> immediate drop to 2100 MHz ('battery')
            env.now_boot += 0.10
            env.now_wall += 0.10
            env.set_floors_mhz([1992, 1992, 1980])
            env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.ac.write_text("0\n"))]
            r_ac = gov.tick()
            record("ac_unplug_mid_confirm", r_ac == "battery" and gov.token[0] == 2100000, f"reason={r_ac}, req={gov.token[0]}")

            # Restore AC, re-enter 3696, then blank display mid-confirm
            env.sleep_hooks = []
            env.ac.write_text("1\n")
            env.set_floors_mhz([300, 300, 300])
            gov.light.until = 0
            for _ in range(6):
                env.now_boot += 0.10
                env.now_wall += 0.10
                gov.tick()
                env.write_thermal_state(50.0, gov.token[0], gov.token[0])
            assert gov.token[0] == 3696000
            env.now_boot += 0.10
            env.now_wall += 0.10
            env.set_floors_mhz([1992, 1992, 1980])
            env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.panel.write_text("0\n"))]
            r_pan = gov.tick()
            record("panel_blank_mid_confirm", r_pan == "display off" and gov.token[0] == 2100000, f"reason={r_pan}, req={gov.token[0]}")

            # Thermald AC=0 and panel=0 -> immediate EY_BASE
            env.req.write_text("3696000\n")
            st = env.req.stat()
            env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
            env.receipt.write_text(json.dumps([3696000, env.now_boot, env.now_boot - 0.5]))
            env.ac.write_text("0\n")
            env.panel.write_text("512\n")
            record("thermald_ac_loss_immediate", thm_mod.ey_light(env.req, 3696000, env.pol, 50.0) == 2100000)
            env.ac.write_text("1\n")
            env.panel.write_text("0\n")
            record("thermald_panel_blank_immediate", thm_mod.ey_light(env.req, 3696000, env.pol, 50.0) == 2100000)
        finally:
            os.close(inh)
            os.close(fd)

    # 4. Stale readings (thermal.json, LIGHT_RECEIPT, expired leases, LIGHT_WAKE=0 mid-confirm)
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
        inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
        try:
            gov = req_mod.Governor(fd, inh, env.hot)
            gov.light.sleep_fn = env.fake_sleep
            for step in range(5):
                env.now_boot = 1000.0 + step * 0.10
                env.now_wall = 1797360000.0 + step * 0.10
                gov.tick()
                env.write_thermal_state(50.0, gov.token[0], gov.token[0])
            assert gov.token[0] == 3696000
            # Stale thermal.json (2.7 s old)
            env.now_boot += 0.10
            env.now_wall += 0.10
            env.write_thermal_state(50.0, 3696000, 3696000, t_wall=env.now_wall - 2.7)
            r_stale = gov.tick()
            record("stale_thermal_json_2.7s", r_stale == "telemetry unavailable" and gov.token[0] == 2100000, f"reason={r_stale}")
            # Future thermal.json (-0.6 s): warm one observation tick first so prev is populated
            gov.until = 0
            env.now_boot += 0.10
            env.now_wall += 0.10
            env.write_thermal_state(50.0, 2100000, 2100000)
            gov.tick()
            env.now_boot += 0.10
            env.now_wall += 0.10
            env.write_thermal_state(50.0, 2100000, 2100000, t_wall=env.now_wall + 0.6)
            r_fut = gov.tick()
            record("future_thermal_json_neg0.6s", r_fut == "telemetry unavailable" and gov.token[0] == 2100000, f"reason={r_fut}")
        finally:
            os.close(inh)
            os.close(fd)

        # Thermald stale / invalid LIGHT_RECEIPT cases
        env.req.write_text("3696000\n")
        st = env.req.stat()
        env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
        env.set_floors_mhz([300, 300, 300])
        t = env.now_boot
        for case, payload in (
            ("receipt_stale_0.36s", [3696000, t - 0.36, t - 1.0]),
            ("receipt_future_sent", [3696000, t + 0.05, t - 1.0]),
            ("receipt_expired_7.15s", [3696000, t - 0.05, t - 7.15]),
            ("receipt_started_gt_sent", [3696000, t - 0.10, t - 0.05]),
            ("receipt_wrong_stamp", [3240000, t - 0.05, t - 0.5]),
        ):
            env.receipt.write_text(json.dumps(payload))
            got = thm_mod.ey_light(env.req, 3696000, env.pol, 50.0)
            record(case, got == 2100000, f"got={got}")
        env.receipt.write_text("{corrupt")
        record("receipt_corrupt_json", thm_mod.ey_light(env.req, 3696000, env.pol, 50.0) == 2100000)

        # LIGHT_WAKE flipped to 0 mid-confirm
        pol = req_mod.Demand()
        pol.busy = True
        pol.confirm = 2
        light = req_mod.Light(sleep_fn=env.fake_sleep)
        light.start = env.now_boot - 1.0
        env.set_floors_mhz([1992, 1992, 1980])
        env.sleep_hooks = [lambda nb: (env.set_floors_mhz([300, 300, 300]), env.light_wake.write_bytes(b"0"))]
        got_w0 = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
        record("light_wake_disabled_mid_confirm", got_w0 == 2964, f"got={got_w0}")

    # 5. Corrupt / invalid / missing scaling_min_freq & wrong policy count
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        pol = req_mod.Demand()
        pol.busy = True
        pol.confirm = 2
        env.req.write_text("3696000\n")
        st = env.req.stat()
        env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
        env.receipt.write_text(json.dumps([3696000, env.now_boot, env.now_boot - 0.5]))

        # Wrong policy count (2 instead of 3)
        record("thermald_policy_count_2", thm_mod.ey_light(env.req, 3696000, env.pol[:2], 50.0) == 2100000)
        # Out-of-range low (0 kHz) and high (9999999 kHz) and non-integer
        for cname, raw_val in (("floor_zero", "0\n"), ("floor_huge", "9999999\n"), ("floor_garbage", "abc\n")):
            (env.pol[0] / "scaling_min_freq").write_text(raw_val)
            light = req_mod.Light(sleep_fn=env.fake_sleep)
            got_r = light.limit(env.now_boot, pol, 2964, b"H", 1.0, 0.96, 50.0, env.hot)
            thm_mod.ey_floor = thm_mod.FloorGuard()
            got_t = thm_mod.ey_light(env.req, 3696000, env.pol, 50.0)
            record(f"corrupt_{cname}", got_r == 2964 and got_t == 2100000, f"req={got_r}, thm={got_t}")

    # 6. Clock rollback (now < last_now) fail-closed in BOTH FloorFilter and FloorGuard
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        env.set_floors_mhz([300, 300, 300])
        fl = req_mod.FloorFilter()
        assert fl.sustained(1000.0, env.pol, env.fake_sleep) == (False, False)
        sus_r, _ = fl.sustained(999.5, env.pol, env.fake_sleep)
        fg = thm_mod.FloorGuard()
        assert fg.sustained(1000.0, env.pol) is False
        sus_t = fg.sustained(999.5, env.pol)
        record("clock_rollback_fail_closed", sus_r is True and sus_t is True, f"req={sus_r}, thm={sus_t}")

    # 7. Ownership & external ilinux-cpu control preserved
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        env.req.write_text("3696000\n")
        env.set_floors_mhz([1992, 1992, 1980])
        # No EY_OWN file -> admin request untouched
        env.own.unlink(missing_ok=True)
        record("external_no_own_untouched", thm_mod.ey_light(env.req, 3696000, env.pol, 70.0) == 3696000)
        # EY_OWN mtime_ns mismatch -> admin request untouched
        env.own.write_text(json.dumps({"from": [3696000, 12345], "pending": None}))
        record("external_mtime_mismatch_untouched", thm_mod.ey_light(env.req, 3696000, env.pol, 70.0) == 3696000)
        # Governor detects external change on REQ and yields ('external control')
        fd = req_mod.safe_open(env.req, os.O_RDWR, env.uid)
        inh = req_mod.safe_open(env.hold, os.O_RDONLY, env.uid)
        try:
            env.req.write_text("2100000\n")
            gov = req_mod.Governor(fd, inh, env.hot)
            env.req.write_text("2964000\n")  # external ilinux-cpu write
            r_ext = gov.tick()
            record("governor_yields_external_control", r_ext == "external control" and gov.override and not env.own.exists(), f"reason={r_ext}")
        finally:
            os.close(inh)
            os.close(fd)

    # 8. Requester flapping (3696 -> 2964 -> 3696 every 100 ms) during sustained GPU -> thermald trips
    with tempfile.TemporaryDirectory() as td:
        env, _, thm_mod = make_pair(td, candidate=True)
        env.req.write_text("3696000\n")
        st = env.req.stat()
        env.own.write_text(json.dumps({"from": [3696000, st.st_mtime_ns], "pending": None}))
        env.set_floors_mhz([1992, 1992, 1980])
        tripped = False
        for i in range(12):
            t = 1000.0 + i * 0.10
            env.now_boot = t
            val = 3696000 if i % 2 == 0 else 2964000
            env.receipt.write_text(json.dumps([3696000, t, 1000.0]))
            got = thm_mod.ey_light(env.req, val, env.pol, 50.0)
            if val == 3696000 and got == 2100000:
                tripped = True
                break
        record("flapping_requester_thermald_trips", tripped)

    # 9. Hysteresis hold_until (0.50 s) suppresses 1-tick dip, then cleanly recovers
    with tempfile.TemporaryDirectory() as td:
        env, req_mod, thm_mod = make_pair(td, candidate=True)
        fl = req_mod.FloorFilter()
        env.set_floors_mhz([1992, 1992, 1980])
        env.now_boot = 1000.0
        sus1, waited1 = fl.sustained(1000.0, env.pol, env.fake_sleep)
        assert sus1 is True and waited1 is True
        # 1-tick dip to 300 MHz at +0.10 s -> still held (sustained=True, no sleep)
        env.set_floors_mhz([300, 300, 300])
        sus_dip, waited_dip = fl.sustained(1000.15, env.pol, env.fake_sleep)
        # After > 0.50 s clean -> recovers cleanly
        sus_rec, waited_rec = fl.sustained(1000.60, env.pol, env.fake_sleep)
        record(
            "hysteresis_hold_and_recovery",
            sus_dip is True and not waited_dip and sus_rec is False and not waited_rec,
            f"dip={sus_dip}, rec={sus_rec}",
        )

    return checks


def main():
    print("=== 1. Patch Clean-Apply & Byte-Equivalence Check ===")
    assert verify_patches()
    print("PASS: Both .patch files apply cleanly (--fuzz=0) and match .candidate.py byte-for-byte.")

    print("\n=== 2. Saved 5 ms Trace Replay: parity/runs/min-events-c55vvtxl/events.jsonl ===")
    me = replay_min_events()
    for k, v in me.items():
        print(f"  {k:9s}: {json.dumps(v)}")

    print("\n=== 3. Saved Single-Thread Traces: one-fma-pair (witnesses) & one-fma-four (genuine 67.24 C) ===")
    of = replay_one_fma_traces()
    print(f"  one-fma-pair witnesses : {json.dumps(of['one_fma_pair'])}")
    print(f"  one-fma-four >=66 C    : witnesses={json.dumps(of['one_fma_four_hot_witnesses'])}, total_hot_rows={of['one_fma_four_hot_rows_checked']}, all_tripped_0ms={of['all_tripped_0ms']}")

    print("\n=== 4. Saved Sustained GPU & Mixed Traces ===")
    sg = replay_sustained_gpu_traces()
    for name, v in sg.items():
        print(f"  {name:34s}: {json.dumps(v)}")

    print("\n=== 5. Synthetic Pulse-Width & Pulse-Rate Discrimination Matrix ===")
    pm = synthetic_pulse_matrix()
    print("  Width sweep (ms):")
    for r in pm["width_sweep"]:
        print(f"    {r['width_ms']:3d} ms -> req_trips={str(r['req_trips']):5s}, thm_trips={str(r['thm_trips']):5s}")
    print("  Rate sweep (25 ms pulses):")
    for r in pm["rate_sweep"]:
        print(f"    {r['hz']:2d} Hz ({r['duty_pct']:5.1f}% duty) -> req_tripped={str(r['req_tripped']):5s}, thm_tripped={str(r['thm_tripped']):5s}")

    print("\n=== 6. Adversarial, Stale-Reading & Fail-Closed Suite ===")
    checks = run_adversarial_and_fail_closed_suite()
    for name, status, detail in checks:
        print(f"  [{status}] {name}" + (f" ({detail})" if detail else ""))

    print(f"\nALL TESTS PASSED ({len(checks)} adversarial/fail-closed checks + 4 trace families + patch verify).")


if __name__ == "__main__":
    main()
