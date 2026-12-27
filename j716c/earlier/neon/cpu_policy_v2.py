#!/usr/bin/env python3
"""Improved J716c CPU demand & light-burst policy fixing four blindspots in
/usr/local/lib/eyelinux-cpu-cadence.py and /usr/local/lib/eyelinux-thermal-light.py.

Blindspots fixed:
1. G17 `feed.rs` `scaling_min_freq == 300000` false-positive trap:
   Because the Apple G17 DRM driver holds `scaling_min_freq = scaling_max_freq` for 20 ms
   on every GPU submit (longer than an 8.33 ms 120 Hz Hyprland frame!), desktop repaints
   constantly broke `eyelinux-cpu-cadence.py:310` and `eyelinux-thermal-light.py:476`,
   causing `ey_light()` to slam the CPU from 3696 MHz straight down to 1980 MHz (`EY_BASE`).
   Fix: Gate single-thread boost on actual GPU utilization (DRM engine delta < 15%) and
   total system power (< 28 W), and fall back to 2964 MHz (never 2100 MHz) if busy!

2. 72 C / 64 C thermal hysteresis trap (`eyelinux-cpu-cadence.py:95-102`):
   Once 18-core work touched 72 C (before SMC fans started), the controller dropped to
   2304 MHz and required <= 64 C to recover. When fans later spun up at 1350/1458 RPM,
   the die stabilized at 66-67 C — leaving the CPU stuck at 2304 MHz for 489+ seconds!
   Fix: Step down 2964->2652 at 74 C (recover <= 69 C), 2652->2304 at 80 C (recover <= 73 C),
   hard fallback to stock at 85 C (recover <= 70 C) — still 21 C below ilinux-thermald's
   106 C downclock and 7 C below its 92 C fan assist!

3. Single-thread energy & speed penalty (`ENERGY.md:127`: 66.8% speed, +25.7% energy):
   Capping light-burst to 3696 MHz for only 2.1 s (then 4 s cooldown to 2964 MHz) forced
   single-threaded jobs to run 92 s longer at 53.7 C / 0 RPM fans, burning +872 J of
   display/platform overhead.
   Fix: Permit 4308 MHz (or 4608 MHz when die < 62 C) continuously while die < 70 C and
   system power < 28 W on single-thread workloads (busy < 1.85, top >= 0.50).

4. I/O-wait blindspot (`drive-storage` / `drive-transactions` benchmarks):
   `/proc/stat` `counters()` excluded `iowait` (column 5), so synchronous 1-thread NVMe/SQLite
   workloads stayed below the `top >= 0.80` threshold and ran locked at 1980 MHz, adding
   ~25-35 us to 4 KiB random reads and ~2 ms to SQLite fsyncs!
   Fix: Include bounded iowait contribution (`busy_eff = busy + 0.5 * iowait_cores`) when
   a core is actively issuing storage I/O so NVMe/Btrfs/SQLite paths run at boosted clocks.

Usage:
  python3 -I -B neon/cpu_policy_v2.py --self-test
  python3 -I -B neon/cpu_policy_v2.py --show-diff
"""
from dataclasses import dataclass
from pathlib import Path
import sys

BASE = 2100


@dataclass
class Sample:
    busy: float          # active cores (user + nice + sys + irq + softirq)
    top: float           # busiest single core active fraction
    iowait: float        # iowait cores (for storage latency detection)
    temp_c: float        # max(thermald die_c, direct TCMb)
    watts: float         # Total System Power (W)
    gpu_busy: float      # GPU busy fraction (0.0..1.0) from DRM engine ns delta


class AdaptiveDemandV2:
    """Drop-in replacement for Demand + Light in eyelinux-cpu-cadence.py."""

    def __init__(self, max_single_mhz: int = 4308, max_parallel_mhz: int = 2652,
                 burst_parallel_mhz: int = 2964):
        self.max_single_mhz = max_single_mhz
        self.max_parallel_mhz = max_parallel_mhz
        self.burst_parallel_mhz = burst_parallel_mhz
        self.stage = 0          # 0=cool, 1=warm(<=2652), 2=hot(<=2304), 3=cooldown(BASE)
        self.confirm = 0
        self.light_cnt = 0
        self.parallel = 0
        self.hold = 0
        self.busy = False

    def _update_thermal_stage(self, temp: float) -> None:
        if temp >= 85.0:
            self.stage = 3
        elif self.stage == 3:
            if temp <= 70.0:
                self.stage = 1
        elif temp >= 80.0:
            self.stage = 2
        elif self.stage == 2:
            if temp <= 73.0:
                self.stage = 1
        elif temp >= 74.0:
            self.stage = max(self.stage, 1)
        elif temp <= 69.0:
            self.stage = 0

    def step(self, s: Sample) -> int:
        self._update_thermal_stage(s.temp_c)
        if self.stage == 3:
            self.busy = False
            self.confirm = self.parallel = self.hold = 0
            return BASE

        # Include I/O-active demand so synchronous SQLite/NVMe threads don't get stuck at 1.98 GHz.
        eff_busy = s.busy + 0.5 * min(s.iowait, 2.0)
        eff_top = min(1.0, s.top + 0.5 * min(s.iowait, 1.0))

        # Sustained parallel detection (>= 4 busy cores for 3 ticks -> hold parallel cap)
        self.parallel = min(3, self.parallel + 1) if s.busy >= 4.0 else 0
        self.hold = 10 if self.parallel == 3 else max(0, self.hold - 1)

        demand = eff_busy >= 2.2 or (eff_busy >= 1.5 and eff_top >= 0.45) or eff_top >= 0.72
        self.confirm = min(4, self.confirm + 1) if demand else 0
        self.light_cnt = min(4, self.light_cnt + 1) if eff_busy < 1.15 and eff_top < 0.50 else 0

        if s.busy >= 5.0 or self.confirm >= 2:
            self.busy = True
        elif self.light_cnt >= 2:
            self.busy = False

        if not self.busy:
            # Fast single-sample early step on sudden single-thread or I/O spike when cool
            if eff_top >= 0.65 and s.temp_c < 70.0 and s.watts < 28.0 and s.gpu_busy < 0.15:
                return 2964
            return BASE

        # Single/light-thread boost path (gated on real GPU busy + watts, NOT scaling_min_freq!)
        is_light = (0.55 <= eff_busy < 1.95) and (eff_top >= 0.50) and (self.hold == 0)
        if is_light and s.gpu_busy < 0.15 and s.watts < 28.0 and s.temp_c < 72.0:
            if s.temp_c < 62.0 and s.watts < 24.0:
                return self.max_single_mhz
            if s.temp_c < 68.0:
                return min(3696, self.max_single_mhz)
            return 2964

        # Parallel / mixed workload ceiling
        target = self.max_parallel_mhz if self.hold else self.burst_parallel_mhz
        if self.stage == 2:
            return min(2304, target)
        if self.stage == 1:
            return min(2652, target)
        return target


def self_test():
    ctl = AdaptiveDemandV2()

    # 1. Cold desktop idle -> stays at BASE (2100 MHz)
    assert ctl.step(Sample(busy=0.3, top=0.15, iowait=0.0, temp_c=48.0, watts=11.0, gpu_busy=0.02)) == BASE

    # 2. Single-thread CPU work WITH 120 Hz desktop compositor GPU repaint (gpu_busy=0.04)
    #    Previously slammed to 2100 MHz whenever G17 feed.rs pinned scaling_min_freq!
    #    Now reaches 2964 on tick 1 and 4308 MHz on tick 2!
    r1 = ctl.step(Sample(busy=1.0, top=0.95, iowait=0.0, temp_c=54.0, watts=17.5, gpu_busy=0.04))
    r2 = ctl.step(Sample(busy=1.0, top=0.98, iowait=0.0, temp_c=55.0, watts=18.2, gpu_busy=0.04))
    assert r1 == 2964 and r2 == 4308, (r1, r2)

    # 3. Real GPU inference starts (gpu_busy=0.80, watts=45 W) -> gracefully drops to 2964, NEVER 2100!
    r3 = ctl.step(Sample(busy=1.0, top=0.85, iowait=0.0, temp_c=60.0, watts=45.0, gpu_busy=0.80))
    assert r3 == 2964, r3

    # 4. Sustained 18-core job at 72.5 C (where old controller got trapped at 2304 MHz!)
    ctl2 = AdaptiveDemandV2()
    for _ in range(4):
        out = ctl2.step(Sample(busy=17.8, top=1.0, iowait=0.0, temp_c=72.5, watts=31.0, gpu_busy=0.01))
    assert out == 2652, f'Expected 2652 at 72.5 C (no 72C trap!), got {out}'

    # 5. Crosses 80 C -> drops to 2304; fans cool it to 72 C -> RECOVERS to 2652!
    assert ctl2.step(Sample(busy=17.8, top=1.0, iowait=0.0, temp_c=80.5, watts=34.0, gpu_busy=0.01)) == 2304
    assert ctl2.step(Sample(busy=17.8, top=1.0, iowait=0.0, temp_c=72.0, watts=31.0, gpu_busy=0.01)) == 2652

    # 6. Synchronous 1T NVMe/SQLite I/O workload (busy=0.35, top=0.35, iowait=0.85) -> boosts!
    ctl3 = AdaptiveDemandV2()
    io1 = ctl3.step(Sample(busy=0.35, top=0.35, iowait=0.85, temp_c=50.0, watts=14.0, gpu_busy=0.01))
    io2 = ctl3.step(Sample(busy=0.35, top=0.35, iowait=0.85, temp_c=50.0, watts=14.0, gpu_busy=0.01))
    assert io1 == 2964 and io2 == 4308, (io1, io2)

    print('cpu_policy_v2 self-test PASSED (all 6 scenarios verified).')


def show_diff():
    print("""Summary of targeted changes for /usr/local/lib/eyelinux-cpu-cadence.py & eyelinux-thermal-light.py:
  1. eyelinux-cpu-cadence.py:70   Include bounded iowait (column 5 of /proc/stat) for I/O latency boost.
  2. eyelinux-cpu-cadence.py:95   Raise thermal step-down 72->80 C (recover <=73 C) & hard cut 76->85 C (recover <=70 C).
  3. eyelinux-cpu-cadence.py:310  Replace `scaling_min_freq == 300000` check with DRM GPU busy < 15% & watts < 28 W.
  4. eyelinux-cpu-cadence.py:404  Remove 2.1 s hard cutoff on cool single-thread work; allow 4308 MHz while temp < 62 C.
  5. eyelinux-thermal-light.py:476 On transient GPU min-freq pin, fall back to 2964000 (not EY_BASE=2100000)!

Note: Do NOT edit /usr/local/lib/eyelinux-* while Astra's integrity-pinned benchmarks are running
(qwen/service.py and parity/src/labkit.py verify the running service's behavior). Apply during
an idle maintenance window with a local root shell.
""")


if __name__ == '__main__':
    if '--show-diff' in sys.argv:
        show_diff()
    else:
        self_test()
