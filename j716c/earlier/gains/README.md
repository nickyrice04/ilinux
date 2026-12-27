# M5 Max performance lab · 14 December 2026

[Findings and live settings](RESULTS.md) · [Why the CPU measured 70%](CPU.md) · [Graphics and translation](GRAPHICS.md) · [Desktop](DESKTOP.md) · [Applications](APPLICATIONS.md) · [Builds](DEVELOPMENT.md) · [Inference](INFERENCE.md) · [Matrix checks](kai/README.md) · Handoff

These results are local to the owner's 16-inch MacBook Pro, J716c, 18 CPU cores, 40 GPU cores and 128 GB. The comparisons use the Mac measurements from this computer. The lightweight interactive task, fixed work, self-calibrating peak tests and games answer different questions. No overall percentage combines them.

## How the measurements work

* [benchkit.py](benchkit.py) checks the original service identities and the timing controls, acquires the existing exclusive test lease, and watches the panel, AC source, power, temperature, fan speeds and CPU limits. Accepted series returned to idle ceilings. The guard rejects a 73 °C sample, sensor loss, safety throttling, changes to the controller, unexplained acknowledgments and altered raw logs. It keeps the existing thermal manager and fan decisions. The 73 °C limit is a conservative lab cutoff for these trials.
* [study.py](study.py) varies order using a balanced square, including reversed rows for odd-sized designs. Pilot runs and some screens intentionally use a subset of rows. Each complete block runs all its cases once. Each case starts a fresh child after a settling period and a check at idle ceilings. Output checks are mandatory. Timing and power traces include startup. Reported kernel rates can exclude setup. Per-job measurements, group labels and medians remain separate.
* In most application tables, time includes launching and stopping the test. **Finish + 7 s** integrates reported whole-system power until seven seconds after the process exits. **Equal time** integrates over identical windows from each launch. Shorter runs leave more time at idle. I interpolate between sensor readings with [the existing power integrator](../cpu/lab.py). The sensor updates more slowly than the observer. A small change in an individual sample is weak evidence. Neither measure isolates the CPU, estimates battery life, or measures electricity at the wall.
* Unless otherwise stated, percentage changes are medians of changes inside matched blocks. The independent medians in tables may yield slightly different ratios. Temperature columns are medians of per-run maxima. Thermal audits report the largest reading across a session. Latency percentiles measure the specified loop or probe and include only the defined interval.
* The Mac archive used High Power on AC. Display load, applications and reporting differ across operating systems. On Linux the usual configuration is Balanced with the adaptive requester, cool wakeups, short timing and a 3,696 MHz allowance for short light work. The panel ran at 120 Hz. The trial code leaves battery policy, boot settings and thermal controls alone.

## Quick check of the installed settings

Run `python3 -I -B ~/Projects/eyelinux/gains/check.py` from the owner's normal terminal. It verifies the service files and settings, installed tools, command lookup and shared CPU weights without changing the profile, running a stress test or displaying other processes. Use `--json` for a machine-readable result. Exit code 0 means the installation checks passed and the selected controls match the trials. Code 1 means a check failed. Code 2 indicates a difference such as a deliberate setting change or a new system tool earlier on PATH. The active power source, temperatures and current limits are observations and are allowed to vary. Higher ceilings still require AC, a lit panel and the controller's other [conditions](../adaptive/README.md#conditions).

## Recheck without stress tests

From `/home/omarchy/Projects/eyelinux` run these commands for local verification. The final command prints a summary, including excluded folders, then the CPU response statistics. It does not launch benchmark workloads or adjust the CPU policy.

```sh
python3 -I -B gains/cpu/causes.py
python3 -I -B gains/graphics/why.py
python3 -I -B gains/review.py
```

The private `bin` directory contains the exact executables, source checkouts and package manifests used here. The [replay](review.py) checks artifact identities, raw logs, safety data and individual results. Its [controller analysis](scaling.py) also counts observed rises and returns among the application jobs. The response tests run with `python3 -I -B gains/tests/test_summary.py` and use synthetic records without a live service. Missing or updated dependencies can make an old replay fail. A failed or interrupted series without a completion receipt never enters the reported comparisons.

Individual table links lead to JSON reports with raw-data checksums. To see the paired results for a regular trial with a short name such as `fixed-source`, use the local helper.

```sh
python3 -I -B gains/compare.py fixed-source --metrics s,J,equal_J,rate --paired
```


## What the controller readings tell us

[The local meter](../adaptive/meter.py) reads CPU policies 0, 6 and 12. A **ceiling** is `scaling_max_freq`. A **reported frequency** is `scaling_cur_freq`. The [Linux interface](https://docs.kernel.org/admin-guide/pm/cpufreq.html#policy-interface-in-sysfs) distinguishes these. The [CPUFreq implementation](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/cpufreq/cpufreq.c#L727-L743) can return the policy's recorded value. The [T6050 driver](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/cpufreq/apple-soc-cpufreq.c#L493-L504) reads a commanded state. I use these samples to check how the driver responds. I use the separate [worker cycle measurements](CPU.md#how-much-can-better-scheduling-recover) to estimate effective GHz while executing instructions.

The [summary](scaling.py) counts launches with comparable load and timing records. It excludes the separate counter programs, builds of the test harness and setup steps. The **parallel** subset is a descriptive group on adaptive using at least four busy CPUs on average for at least a second. System load includes other processes. The count of all three policies above stock requires all three readings in one sample, at least once during the launch. A return requires the original request and its acknowledgment, all three original ceilings, and for the frequency check, all three readings at or below those ceilings. A return after seven seconds or during the next job does not count. Measurements are spaced roughly 0.09 seconds apart and can miss very short activity. These are times of first observation, with no precision implied below that interval.

## How much does other desktop activity matter?

The [sensitivity check](sensitivity.py) looks at the same data three more ways. For each comparison I ranked pairs by the larger of the two mean pre-launch CPU loads over three seconds and recalculated the medians on the quieter half, rounding up. I repeated that ranking separately by pre-launch watts. Finally I dropped one matched block at a time and tracked the range of medians. This checks how dependent a conclusion is on a particular block or on the busiest periods. No correction is subtracted from the energy figures. The main results keep all valid blocks. Subsets of two to six blocks can be very small and are descriptive only. The rankings use activity before launch and cannot remove interference during a job.

After the full replay, `python3 -I -B gains/sensitivity.py` checks the selected comparisons against the saved report identities. `python3 -I -B gains/apps/recap.py` checks the pooled CPU decoding results. Both commands can run without starting any application workload.
