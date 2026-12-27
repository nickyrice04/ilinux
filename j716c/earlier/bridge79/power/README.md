# bridge79/power: power domains, devices and sleep readiness, build 58 vs 79

This folder compares power domains, clock and device behaviour between builds 58 and 79 on the T6050 J716c laptop:

* Build 58 is `7.3.0-1-58-ARCH` at aurora-silicon/linux `84734bd09c79`. It is the default.
* Build 79 is `7.3.0-1-79-ARCH` at `eaa4888ea110`. It is the guarded trial with a 900 s watchdog auto-return.

It also contains a safe, unprivileged qualification kit for the second supervised trial.

Everything is stdlib Python run with `python3 -IB`. None of it needs root. None of it opens a device node, suspends, writes sysfs, loads modules or touches the watchdog. The one live tool, `probe.py`, only reads `/proc` and `/sys`. It refuses debugfs and `/sys/power`.

Interface: [INTERFACE.md](INTERFACE.md) (v1.1).

## Status at hand-off (2026-12-21)

| piece | state |
|---|---|
| `probe.py` live snapshot | Works on live 58: pass, about 0.2 s, 3,846 reads. Self-compare of the same boot also passes. Saved as `evidence/live58-probe.json`. |
| ABA qualification (`qualify.py`) | Works. A null run on three real 58 snapshots gives 0 differences and exit 0 (`evidence/qualify-null-58.json`). |
| Idle A/B (`idle_ab.py`) | Calibrated on 58: the in-use laptop resolves only ±2.9 W, so trial 2 needs a quiet machine (see "Idle A/B" below). |
| Static 58 vs 79 (`static58v79.py`) | 36 classified rows. All 9 source anchors are verified against pinned 79 files. |
| Sleep readiness (`sleep_ready.py`) | **not-ready**. Blockers: no DPM watchdog while WD2 is stopped, and the unexplained December 16 hang. |
| Candidate fix: WD2 s2idle net ported to 79 | Applies cleanly to pinned 79 sources. **Not built, not run.** |
| Tests | 61 offline tests pass. All 28 mutants, each weakening one rule, are killed (`evidence/mutation-report.txt`). |
| Live 79 data | **None yet.** Every 79 runtime claim below is a prediction until trial 2. |

## Reproduce (about one minute, no privileges)

```
cd summit/bridge79/power
nice -n 19 python3 -IB tests/test_power.py              # 61 tests, about 11 s
nice -n 19 python3 -IB tests/mutate.py                  # about 20 min on one core; every mutant must be killed
python3 -IB probe.py > /dev/null; echo $?               # 0 on a healthy 58; the probe itself writes nothing
python3 -IB probe.py --baseline evidence/live58-probe.json; echo $?   # compare against the saved 58 snapshot
nice -n 19 python3 -IB static58v79.py                   # regenerates evidence/static-58v79.{json,md}
nice -n 19 python3 -IB sleep_ready.py --probe58 evidence/live58-probe.json   # evidence/sleep-readiness.{json,md}
python3 -IB idle_ab.py analyze evidence/calibration58/{A1,B,A2}.json --any-build   # the 58-only calibration; exit 2 expected
```

`static58v79.py` reads the installed 58 tree and the staged eye79 bundle. Their DTBs and configs are pinned by sha256, and it exits 2 if any of them changed.

## Trial 2 operator steps (owner present, AC connected)

The trial-2 sequence repeats trial 1's ABA (58, then 79, then 58) and adds runtime data. Trial 1 recorded only device counts and journal counts (`logs/boot79-uffh_o_h/settled.json`, `logs/trial79-HdlAwfhy/journal-summary.json`).

Hold these constant for all three boots:

* AC connected, battery Full or Not charging.
* Lid open, brightness and keyboard light unchanged.
* Nothing on USB-C.
* No apps started and **no input while sampling**.

1. **58 before.** Boot 58, sign in and leave it alone. Then run:

   ```
   python3 -IB summit/bridge79/power/probe.py > A1-probe.json
   python3 -IB summit/bridge79/power/idle_ab.py sample A1.json
   ```

   The sampler waits for 240 s uptime and samples every 5 s until 720 s. It always stops by 780 s.
2. **79 trial.** Run the same two commands into `B-probe.json` and `B.json`, at the same uptimes.
   * The sampler refuses to start after 660 s uptime.
   * Restart normally before 900 s, when the trial auto-return would act.
   * Never open `/dev/watchdog`.
   * Do no sleep testing in this boot.
3. **58 after.** Run the same commands into `A2-probe.json` and `A2.json`.
4. **Offline analysis:**

   ```
   python3 -IB summit/bridge79/power/qualify.py A1-probe.json B-probe.json A2-probe.json   # devices, domains, expectations
   python3 -IB summit/bridge79/power/idle_ab.py analyze A1.json B.json A2.json            # idle power, per-device residency
   python3 -IB summit/bridge79/power/sleep_ready.py --probe58 A1-probe.json --probe79 B-probe.json
   ```

Reading the results:

* `qualify.py` exit 1 means a regression reproduced against **both** 58 boots.
* A difference that also appears between the two 58 boots is reported as `false-positive`.
* A difference against only one 58 boot is reported as `unresolved-risk`.
* `idle_ab.py` exit 2 means the run cannot answer. Look at `flags` and `resolution_mW`.

If time is short, the probe alone is still useful. Run it at 240 s or later on each boot; it takes under a second.

## Findings

Sources: the static report (`evidence/static-58v79.md`), the live 58 probe, and the pinned 79 sources in `upstream/79-eaa4888/` (blob ids verified, see PROVENANCE.txt). "Predicted" means grounded in source and DT, but not yet seen running.

### Real improvements in 79 (predicted; `qualify.py` confirms or refutes each one)

| change | evidence | what trial 2 must show |
|---|---|---|
| **MSR23 scalers autosuspend.** On live 58, `msr0` and `msr1` are runtime-active for 100 % of the boot (2,252 s active, 0 s suspended). This holds the `msr0`, `msr1` and `-ase-core` domains and their DARTs on. 79 drops the probe-time reference and autosuspends after 1 s. | [apple-scaler-drv.c:2317 @79](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/media/platform/apple/scaler/apple-scaler-drv.c#L2317-L2319), [:2401 @79](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/media/platform/apple/scaler/apple-scaler-drv.c#L2401-L2403), versus [:1957 @58](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/media/platform/apple/scaler/apple-scaler-drv.c#L1957-L1959) | `scaler-autosuspend:*` confirmed, `newly-idle` on both scalers, `domain-releasable` for msr0 and msr1 |
| **AUSS is no longer always-on.** This is the only pwrstate change 79 makes on this machine; the rest of the package delta is already applied by the 58 boot loader. genpd powers AUSS only while a USB4 router is active. | [t6050-die0.dtsi:822 @79](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-die0.dtsi#L822-L824); `predicted_live79.changes` in the static report | `auss-releasable` confirmed. The real power-off still needs debugfs or a power reading. |
| **Four s2idle fixes that apply to J716c** are in 79 and not in 58: 963d20abf (USB DARTs kept live), f2971b774 (Bluetooth ACIPC), 4a211269e (CIO sleep plan), 6329bedec (dispext ADMA). | `upstream/compare/ancestry.json` (GitHub compare API), `evidence/sleep-readiness.md` | Sleep only; not testable in the trial boot |

Real idle power has not been measured on 79. The power claims rest on domains losing their holders, so only the ABA idle run can turn them into milliwatts.

### Unresolved risks

| risk | why | how it is caught |
|---|---|---|
| The **soc-vmax rail floor** on jpeg, prores, venc and avd holds the SoC rail at level 2 while any of those blocks is powered. | [pmc.c:1866 @79](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/pmdomain/apple/pmc.c#L1866-L1868). Media is idle in the trial, so no idle cost is expected; media playback power is untested. | The probe checks that the floor has its `pmc-soc-vmax` provider ([pmc.c:1665](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/pmdomain/apple/pmc.c#L1665-L1667)). Matching is by DT node, not by name. |
| **AUSS on hotplug**: USB4 and Thunderbolt must power the domain back on. | Untested on J716c, and nothing may be plugged in during the trial. | Out of scope for trial 2. Needs its own owner-present session. |
| **Three newly enabled nodes that bind a driver**: aic-timebase (`apple_dbgview` module), iommu@411000000 (`apple_dart`), and the QSPI NVRAM flash (`spi_apple_qspi`). Each adds runtime PM and sleep callbacks that 58 never ran. | `drivers79_new_nodes` in the static report, from 79 `modules.alias` and built-in modinfo | The probe's `device-new` finding plus runtime status. A stuck-active state is caught once settled. |
| **Sleep on 79** is not tested at all; see "Sleep readiness". | | |

### False positives (each one is already handled in code)

| looks like | actually | where handled |
|---|---|---|
| 350 changed DT references | Phandle renumbering. Resolving phandles leaves 7 real changes. | `lib/dtcompare.py` |
| apcie-gp, fab6-soc and apcie-sys-gp newly enabled and firmware-owned on 79 | The 58 boot loader already applies this. Live 58 shows them enabled and firmware-owned. | `static58v79.py` fixups58, and the `firmware-owned-pcie` expectation |
| SMC hwmon sensors moved or renamed | 79 lowercases six sensor node names, so hwmon indices move. The probe reads by label. | `probe.py` `SMC_LABELS`; mutant `smc-by-index` is killed |
| New provider named `pmc-soc-vmax` with no matching DT label | pmc.c registers floors as `pmc-<label>` | Provider matched by DT node (mutant `provider-by-label` is killed) |
| 12 dpin nodes newly enabled | No 79 driver matches `apple,dpin`. The Thunderbolt driver reaches those blocks at a fixed offset from its own `rc` region ([thunderbolt/apple.c:776-790 @79](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/thunderbolt/apple.c#L776-L790)). The nodes become unbound platform devices with no PM callbacks. | `static58v79.py` driver lookup; `dpin-nodes` expectation |
| J716s GFX s2idle fix 37fc51072 is missing from J716c | gfx is always-on in both J716c trees | `sleep_ready.py` |
| apple_wdt `hibernation_restore_timeout` is new on 79 | Hibernation is not configured on either build, so this is dead code here | `sleep_ready.py` |
| Extra `soc-die-thermal` zone on 79 | A new zone with a 100 °C passive trip. CPU policy belongs to the CPU worker. | Context only; thermal-zone count rises, never falls |
| A device renamed by a DT node rename | Paired by its unique DT unit address | `pair_devices()`. Ambiguous addresses are never paired: three pwrstate nodes on 58 share `@100`, and a plain alias map had hidden a missing device. That bug was found and fixed here. |
| Trial-1 journal: `avd_fw_missing` 1, `dcp_LAS` 2 | Identical on 58-before, 79 and 58-after | The ABA rule would mark them false-positive |
| Differences before 240 s uptime | Post-boot activity | Reported as `info` until settled (mutant `settle-guard-off` is killed) |

## Live 58 baseline (this boot, 2,254 s uptime, on AC)

* **Domains: 160 in the DT.** By inferred state:

  | state | count |
  |---|---|
  | releasable | 61 |
  | disabled | 58 |
  | always-on | 22 |
  | firmware-owned | 11 |
  | held | 8 |

* **Providers:** 102 (96 pwrstate plus the PMP-reported domains).
* **The eight held domains:**
  * msr0, msr0-ase-core, msr1, msr1-ase-core: the scalers, which 79 fixes.
  * avd_sys: the AVD DART.
  * atc3_common and atc3_phymxwrap: the DP phy and mux.
  * fpwm0: the keyboard PWM.
* **Devices:** 275 platform, 67 genpd consumers, 6 PCI. Nothing drifted and no counters are missing.
* **Context:**
  * die 43.9 °C
  * SMC Total System Power 10.3 W, with the panel on and the laptop in use
  * ASPM policy `default`
  * apple_sleep `deep=N`
  * `open_timeout=0`, since this is not a trial boot

## Idle A/B: design and calibration

* **Design:**
  * Three boots in the order 58, 79, 58, using matched uptime windows of 240–780 s inside the 900 s trial limit.
  * The power reading is SMC "Total System Power" on AC.
* **Samples are excluded** for any of the following:
  * CPU busy above 15 %
  * die above 70 °C
  * AC loss
  * a backlight or USB change
  * the battery charging
* **Statistics:**
  * The interval is a Welch 95 % interval on 30 s block means, because the 5 s samples are autocorrelated. A test shows that per-sample statistics would call a +350 mW shift inside ±600 mW, 30 s-correlated noise a regression; the mutant `idle-no-blocks` is killed by it.
  * The 58 arms bracket the 79 arm. If they differ by more than the margin, the run is inconclusive.
  * A per-device residency regression fails the run even when power is equal.

Calibration on 58 is in `evidence/calibration58/`. Three back-to-back 150 s arms were taken in this boot while the laptop was in normal use:

| arm | blocks | mean mW | block SD mW |
|---|---|---|---|
| A1 | 5 | 11,928 | 1,954 |
| B (58) | 5 | 11,374 | 2,362 |
| A2 | 5 | 10,150 | 833 |

The verdict was **inconclusive** (exit 2):

* A1−A2 drift was −1,778 mW, more than the 100 mW margin.
* The effect interval was −2.56 to +3.24 W (`resolution_mW` 2,900).

This is the correct answer: 58 against 58 must never come out as "equivalent" with user activity present.

What this means for trial 2:

* To resolve 100 mW with 16 blocks per arm (480 s), the block SD must be about **160 mW or less**. That is roughly 10× quieter than the in-use calibration.
* Leave the laptop untouched during sampling. If the result is still inconclusive, repeat in the order 79, 58, 79, or accept a larger margin with `--margin-mW`.

## Sleep readiness (offline, `evidence/sleep-readiness.md`)

Verdict: **not-ready on either build**. No suspend or PM test was run on this machine.

**Blockers:**

* **No kernel DPM watchdog** on either build (`CONFIG_DPM_WATCHDOG` unset in both configs). In addition, `apple_wdt` stops WD2 in `.suspend` on both builds. A device callback that hangs after that point is never reset, and the hang is silent.
* **The December 16 hang is unexplained.** It was a 58 `pm_test=devices` freeze (`sleep/FINDINGS.md`, hypotheses H1 display restore, H2 stalled callback, H3 configuration).

**What 79 changes:**

* It carries the 4 applicable s2idle fixes listed above.
* Five other fixes affect deep sleep. The full 18-core J716c profile defaults to deep for `mem` unless overridden or missing a required device-tree component. The [read-only check on 58](../../system/sleepreview/selected-58.txt) returned `s2idle [deep]`. The `apple_sleep.deep` switch is for untested profiles and binned parts. A `freeze` test only exercises suspend-to-idle. Neither mode is cleared for use. See the [cross-build review](../../system/sleepreview/README.md) and [kernel definitions](https://docs.kernel.org/admin-guide/pm/sleep-states.html).
* No 79 change targets display restore (H1).
* 79 lacks the PRC calibration commit 9c9455489067. That matches the conditions of the same-model `pm_test=devices` pass (PR 6580).

**Next gate:** one owner-present `pm_test=devices` run, on the build chosen for daily use, with the WD2 net built in. Watch it over SSH with `dmesg -w` from a second machine, with nothing on USB-C. Never combine it with the 79 trial boot.

## Candidate fixes (grounded upstream; none built or run here)

1. **`candidates/0001-79-soc-apple-sleep-WD2-s2idle-net.patch`**: the 58 WD2 s2idle safety net (`summit/sleep/patches/0001`) rebased onto 79.
   * Against 79, the 58 patch fails 1 hunk and fuzzes 2. The port applies with 0 failed and 0 fuzzed hunks to the pinned 79 `sleep.c` and `sleep-test.c`. This is checked by a test.
   * The port adds one semantic fix. 79's `apple_sleep_ans_m5_wd2_remaining_ms()` reads `apple_sleep_wd2_deadline`, so the net's arm path must set the deadline (`ktime_add_ms(ktime_get(), secs * MSEC_PER_SEC)`). Otherwise, while the net owns WD2, that function reports 0 ms or a stale remainder (pinned `sleep.c:2988-3002`).
   * This addresses the DPM-watchdog blocker for s2idle, but only after a build slot and a review.
2. **CLKREQ ASPM L1/L1SS: [520e173f368e](https://github.com/aurora-silicon/linux/commit/520e173f368e80beb41bb8b67224023aac7aa7f8).** It is in neither 58 nor 79 and is staged by the clk79 worker (`summit/clk79/`). The probe records each PCI link's ASPM attributes, and `aspm-lost`/`aspm-gained` show the effect. Residency gains stay unproven without power data.
3. **No 58 backport for the scalers.** 79's runtime-PM change is the fix. If 58 must stay the default for long, the two hunks at `apple-scaler-drv.c` 2317 and 2401 are the minimal backport. Expect a saving only if the msr domains really power off; trial 2 measures that.

## Untested hardware (be explicit)

Nothing here establishes any of the following on either build:

* s2idle or deep sleep entry and resume
* battery drain and battery-only idle
* USB-C, Thunderbolt and display hotplug, including AUSS power-up
* audio through the speaker guard
* accelerated rendering
* storage under load
* Wi-Fi and Bluetooth traffic
* media-block power with the soc-vmax floor
* domain on/off state and clock rates (debugfs is not read)
* watchdog expiry and reset

The probe prints this list in `untested` on every run.

## Tests and false-pass guards

* `tests/test_power.py` (61 tests) builds synthetic J716c sysfs trees under `scratch/`, covering a 58-like machine and the predicted 79. It covers:
  * every probe rule, with pass and fail cases
  * the reader's path refusal
  * a source scan for writes and processes
  * MAC redaction
  * IRQ keys
  * internal errors mapping to exit 2
  * DT parsing and phandle noise
  * modalias driver lookup
  * every ABA class, including 79 predictions never confirmed from 58-only data
  * the idle A/B verdicts, gates and block statistics
  * the sampler on a fixture (writes once, mode 0600, refuses late starts)
  * pinned-source provenance and the candidate patch dry-run
* `tests/mutate.py` copies the code into `scratch/mut-*`, weakens one rule at a time (28 mutants), and requires the suite to fail. An import or syntax error counts as an invalid mutant, not a kill. The latest run is in `evidence/mutation-report.txt`.

Two real bugs were found by these tests and fixed:

* Unit-address device pairing collapsed the pwrstate devices that share an address. That would have hidden a missing device.
* `dpin-nodes` read as "confirmed" on 58-only data.

## Citations (revisions pinned)

* aurora-silicon/linux:
  * 58 is [84734bd09c79](https://github.com/aurora-silicon/linux/tree/84734bd09c79f298a478c7483a1ba611621d6964).
  * 79 is [eaa4888ea110](https://github.com/aurora-silicon/linux/tree/eaa4888ea110be7d054c0d8c04de44b90971fc0d).
  * Pinned 79 files are in `upstream/79-eaa4888/`, with git blob ids and sha256 in `PROVENANCE.txt`.
* Ancestry of 14 sleep and power commits against both builds: `upstream/compare/ancestry.json`, from the GitHub compare API. The table is in `evidence/static-58v79.md`.
* Patches 963d20abf11b and 37fc51072920: `upstream/patches/`, with sha256 recorded.
* Local, read-only sources:
  * `summit/trial79/RESUME.md`
  * `summit/sleep/FINDINGS.md`, `summit/sleep/patches/0001`, `summit/sleep/evidence/pmscan-58.txt`
  * `summit/clk79/README.md`
  * `summit/logs/boot79-*/`, `summit/logs/trial79-HdlAwfhy/`

## Boundaries kept, and one incident

* All writes are inside this folder. Scratch space is `scratch/`.
* No sudo, and no changes to boot files, services or profiles.
* No device opens, watchdog operations, suspend or PM tests, GPU or model work.
* Light work only, at `nice -n 19`.

**Incident:** an early `git cat-file` in the shared mirror `summit/sleep/upstream/adjacent/git/aurora-silicon-linux.git` ran without `GIT_NO_LAZY_FETCH`. It lazily fetched one promisor pack: `pack-09308b2c…`, 11.8 MB, at 12:50:00. The identity record is in `evidence/mirror-incident.txt`. The pack is left in place; deleting its four files restores the mirror.

Since then, every git read has gone through `scratch/up.git`, a private repository with no remote whose alternates point at the mirror, with `GIT_NO_LAZY_FETCH=1`.

## Files

| path | role |
|---|---|
| `probe.py` | live read-only snapshot and rules (exit 0/1/2) |
| `qualify.py` | ABA classification and 79 expectations |
| `idle_ab.py` | idle A/B protocol, sampler and analysis |
| `static58v79.py`, `lib/` | pinned offline DT, config, module and upstream comparison |
| `sleep_ready.py` | offline sleep readiness |
| `candidates/` | the WD2 net port for 79 |
| `upstream/` | pinned 79 sources, ancestry, patches |
| `evidence/` | generated reports, the live 58 snapshot, the calibration, the mutation report, the incident record |
| `tests/` | fixture, tests, mutation harness |
| `scratch/` | private work space (wdnet79 dry runs, earlier live snapshots, `up.git`) |
