# J716c device-stage sleep failure on build 58: findings

Scope: the supervised `pm_test=devices` + `freeze` attempt of December 16
(build 58, kernel 7.3.0-1-58-ARCH, aurora-silicon/linux `84734bd09c79`) that
left the operator unable to return to the desktop. Everything here was found
offline from saved logs, the build 58 source, and pinned upstream source
(`9c9455489067`, `e5ad5200035c`). No sleep, PM test, sysfs write, reboot or
device change was made. Reproduce with `evidence/rootcause/reproduce.sh`.

## Summary

* **The saved logs cannot place the failure.** The last saved kernel line is
  56 s before the test. The suspend-time `sync` wrote the `sudo` lines to disk.
  Nothing written after that survived the forced restart.
* **A newer kernel passes the same stage on the same model.** The PR 6580
  author reports a J716c s2idle `pm_test=devices` pass at `9c9455489067`
  (4772 commits after build 58, 64 commits before build 71). The pass was in
  the uncalibrated PRC fallback run, alongside a real deep `mem` S2R.
* **No single upstream commit between 58 and `9c9455489067` is identified as
  the fix.** One commit matches the stage and SoC exactly: `963d20abf` (T6050
  USB DARTs). It does not apply to the failed boot, because no USB host ran in
  that boot. The other s2idle and hang fixes are for other phases (notifier,
  noirq, deep sleep) or other hardware. None changes a blocking path that this
  J716c's s2idle device stage runs.
* **Ranked hypotheses** (detail below):
  * H1: the display was not restored while the system lived.
  * H2: a hard stall in one device callback.
  * H3: a configuration difference, not code.

  Three questions to the operator, which cost nothing, and one supervised
  instrumented run would separate them. The run needs SSH ready from a second
  machine and the opt-in WD2 net (`WDNET.md`). The persistent recorder is
  described in `TRACE.md`.

## Facts from the failed boot

The failed boot is journal boot -3. Its wall clock is not reliable: the clock
starts from the previous boot's saved time and is corrected later by NTP. So
monotonic time is used throughout.

| mono (s) | event | source |
|---|---|---|
| 2539.128032 | `PM: suspend entry (s2idle)`, freezer test | `_SOURCE_MONOTONIC_TIMESTAMP` |
| 2539.128076 | `Filesystems sync: 0.000 seconds` | same |
| 2539.161459 | `Freezing user space processes` (33 ms after entry) | same |
| 2539.164110 | `PM: suspend debug: Waiting for 5 second(s).` | same |
| 2544.280446 | `PM: suspend exit`: the freezer test passed | same |
| 2704.8, 2732.9, 2801.9, 2846.5, 2949.7 | internal DCP `presenting the last frame again after the power-on`: five clean DPMS cycles | kernel log |
| 2949.868 | last saved kernel line | kernel log |
| 3005.325 | `sudo` for the device test (15:01:42 by the corrected clock) | journal |

Notes on these facts:

* **The 5 s gap is not a stall.** `journalctl -o short-monotonic` shows a
  5.1 s gap between `Filesystems sync` and `Freezing`. That is journald's
  receive time. journald was frozen and read those kernel lines only after
  thaw. The kernel's own timestamps put entry to freeze at 33 ms. The
  `eyelinux-cpu` service watchdog kill during the freezer test is the same
  effect: a 4 s watchdog against a 5 s freeze.
* **USB was idle.** No xHCI host was ever instantiated in that boot. Today the
  three `dwc3-apple` controllers and the six USB DARTs are runtime-suspended
  with nothing plugged in.
* **The SMC shutdown cause is uninformative.** `macsmc-reboot` reports
  `Last shutdown cause (MESS): 0x2a` on every boot from -8 to 0, clean or not.
* **There is no other reset record.** No pstore record survives, and the
  kernel DPM watchdog is not built. With `console_suspend=Y` and `panic=0`, an
  oops or panic during the device stage would be invisible and would not
  reboot the machine.
* **Two boot options turned out not to matter.**
  * `idle=nop` is ignored after boot: `Apple: idling in WFI, ignoring
    idle=nop (after built-in probes)`.
  * `arm64.nowfxt` only hides WFxT.

  Neither changes the device stage.

## The same-model report, read again

PR 6580 (`aurora-silicon/linux`, merged 2026-12-17, head `ac1fa2dbcb27`)
tested J716c in three runs:

* A real deep `mem` S2R at the head.
* At `9c9455489067`: "Uncalibrated fallback (`prc_cal=0`, `state=4`): cold
  boot, DPMS off/on, and `s2idle` (`pm_test=devices`) all entered `state=4`".
* Unplugged power A/B runs.

A saved copy of the PR JSON is `evidence/upstream-compare/pr6580/pull.json`.
An earlier note in this workspace said that the PR tested only deep sleep.
That was wrong: the details section includes the device stage.

The report differs from this machine in its kernel and possibly in:

* GPU driver: the PR does not say. This machine uses DRM_ASAHI, built as
  `aurora.ko`, on `apple,agx-g17c`.
* DCP calibration: the PR's head run had `apple/display/adcl.bin`. Its device
  test was the run without it.
* DT and boot chain: iLinux v10 boots a modified DT through its own chain.

## What the device stage runs here

With `freeze` and `pm_test=devices`, the PM core runs these steps:

1. PM notifiers and the task freeze, as the freezer test did. That test passed.
2. `platform_suspend_begin`: `apple_sleep_begin` returns at once for s2idle.
   J716c installs no s2idle ops.
3. `suspend_console`.
4. Every device's `.prepare` and `.suspend`.
5. A 5 s `mdelay`.
6. Every device's `.resume` and `.complete`.
7. `resume_console`.
8. The thaw.

No late or noirq callback runs, and genpd powers nothing off. So the failure
is in step 3, 4, 6 or 7, or in what they leave behind. The bound drivers with
such callbacks are in `evidence/pmscan-58.txt` (the rows marked `DEVTEST`).
The display devices are:

* `apple-drm`: CRTCs off through `drm_mode_config_helper_suspend`, then
  restored.
* `apple-dcp` ×5:
  * The internal DCP drains, pauses presentation and holds RTKit RX through
    the wait (`dcp_hold_for_sleep`).
  * The four external DCPs have no runtime PM, and their DARTs stay
    runtime-active with nothing connected.

## Upstream deltas checked

Commits between 58 and `9c9455489067` that touch the device-stage drivers
were checked. There are 390 such commits, and 137 name a hang, stall or
s2idle. The full list is in `evidence/rootcause/devtest-keyword-hits.txt`.
The closest matches:

| commit | what it fixes | stage | applies to the failed boot? |
|---|---|---|---|
| `963d20abf` | T6050 USB DARTs force-suspended under a live USB controller reset a J714s, "found by aborting pm_test=devices at each device in turn" | device `.suspend` | **No, as far as the logs show.** No USB host ran, so `pm_runtime_force_suspend` of an already suspended DART does nothing. It would apply if anything was plugged into USB-C at 15:01. Not in 58; in `9c9455489067` and 71. |
| `02e75d85e` | DCP `set_power_state(0)` reply after timeout marked the DCP crashed; the panel froze, and a later sleep hung | device `.suspend` | No. It is reached only through `dcp_s2r_quiesce`, which build 58 runs for firmware (deep) sleep only. |
| `f2971b774` | Bluetooth host sleep across s2idle | device `.suspend` | Not a hang path. In 58, s2idle `cen_suspend` only saves config space. |
| `4a211269e` | TB PM-notifier rwsem deadlock | notifier | No. The notifier chain passed in the freezer test. |
| `7f674cf7d` | s2idle with a PCIe tunnel up wedged a J773g | device | No. There was no tunnel or dock. |
| `37fc51072` | J716s GFX domain powered off in noirq crashed the GPU after many cycles | noirq | No. `pm_test=devices` stops before noirq. |
| `512c29011` | crossbar route lost to an s2idle power-off | noirq/genpd | No, for the same reason. |
| `88cd36fc6` | RTKit polled-idle FIFO mutual stall | polled idle (deep) | No. |
| `e227a10d3`, `a2ab157de`, `6329bedec`, `7476c15f9` | DCP after deep sleep | deep | No. |

At the callback level, the top-level s2idle `.prepare`, `.suspend`, `.resume`
and `.complete` of 30 drivers were compared. The drivers:

* DCP, DRM, NVMe, Wi-Fi, BT, PCIe, TB and SMC
* USB, DART, RTKit and the RTKit helper
* AVE, ISP and CLPC
* codec, AES, crossbar, DP PHY, hwmon, input, PMU RTC, Type-C, HID, UART,
  I2C, SDHCI and sensor shim

The differences between 58 and `9c9455489067` are small. None adds a timeout,
removes a wait or changes an MMIO access on the s2idle path for this J716c.
The diffs are in `evidence/rootcause/fn-diffs-58-vs-9c94554/`. Callees are not
compared there, and the DCP and IOMFB callees changed a lot: `dcp.c` has 6031
changed lines by build 71.

A static scan, `tools/pmhazard.py`, checked the 58 sources:

* **No untimed register poll** is reachable from a system-sleep callback.
* **No flush of frozen work is reachable from a device callback.**
  * The one certain freezable flush is in a PM notifier
    (`apple_pcie_t6050_pm_notify`). Notifiers run outside the frozen window,
    so it is not a hazard.
  * The 20 uncertain hits in the display driver were checked by hand:
    * 19 flush AFK endpoint queues or AFK work, which are allocated
      `WQ_MEM_RECLAIM` without `WQ_FREEZABLE`.
    * One flushes the HDCP teardown work: a non-freezable queue, and a
      deep-sleep path.
* **One unbounded wait**, `sleep_ans_late_leave` (reached from
  `dcp_commit_stop_disarm` and the NVMe M5 path). It only waits while a
  deep-sleep `.prepare_late` reservation is held, so it cannot block here.

Output: `evidence/rootcause/pmhazard-58-*.txt`. The scan is name-based and
does not follow function pointers. Its silence is weak evidence.

## Hypotheses

**H1: the display was not restored; the system lived.** Something in the
display restore after the PM-path power-off failed. The candidates are:

* the `apple-drm` atomic restore (`drm_mode_config_helper_resume`);
* the internal DCP V27 power-on;
* the DCP firmware after 5 s with RTKit RX held.

The operator then restarted before journald's writeback reached disk. That
takes roughly 30 s or more on btrfs, so a quick restart loses the lines.

* For: "could not return to the desktop" describes exactly this. The device
  stage is the first step that turns the panel off from the PM path with RX
  held. DPMS cycles do neither. The DCP is the largest moving part between 58
  and 71.
* Against: the internal-panel s2idle code of 58 and `9c9455489067` is nearly
  the same at the top level, and the report passed with it. The five DPMS
  cycles before the test were clean.

**H2: a hard stall in a device callback.** Possible forms:

* an MMIO read of a gated block, which stalls the CPU or raises an SError;
* a firmware wait with no bound in any device's `.suspend` or `.resume`.

With the console suspended and `panic=0`, nothing is shown and nothing
reboots.

* For: the symptom is the same, and the logs cannot exclude it.
* Against: no specific callback with such a path was found statically.

**H3: configuration.** The difference is in the DT, the boot chain, the GPU
driver or the PRC state, not in kernel code. The report machine differs in
all of these. Only a test on this machine can rule this in or out.

## Questions for the operator (no device action)

1. When the test hung, was the panel black, or did it show a frozen frame?
2. Did Caps Lock toggle its key light, or did the brightness keys work?
   Either needs a live kernel.
3. Was anything connected to USB-C or Thunderbolt at 15:01? If so, `963d20abf`
   becomes the lead.
4. How long after the hang was the restart, roughly?

## Discriminating run (lab operator only, not done here)

Prerequisites:

* The build carries the opt-in patch (`WDNET.md`). The coordinator's 58 build
  stays without it.
* A RAM-retention check across a plain reboot has passed (`TRACE.md`).
* SSH from a second machine works.
* The machine is on AC, with a ventilated desk and nothing plugged into USB-C
  (or record what is).

Steps:

1. Boot with `apple_sleep.s2idle_wdt_secs=60 no_console_suspend`.
2. Add `reserve_mem=2M:16K:eyepmwd` (16K: the page size), load `eyepmwd
   region=eyepmwd`, and set up the persistent trace instance of
   `config/PM-DIAG.md`. `tools/eyepm.py plan` prints the exact lines.
3. Run `tools/eyepm.py check`. Go on only if it exits 0 ("ready").
4. Open SSH and run `dmesg -w` there.
5. Run one `echo devices > /sys/power/pm_test; echo freeze > /sys/power/state`.

Outcomes:

* **The panel comes back.** No hang this time. Keep the recorder output; it
  shows the slowest callbacks.
* **The panel stays dark, SSH lives (H1).** `dmesg` names the failing
  DCP/DRM call. WD2 disarms at `.end`, so nothing resets. Save `dmesg` before
  any restart.
* **SSH dies, then WD2 cold-resets the machine about 60 s after `.begin`
  (H2).** After the reboot, `tools/pmrec.py` on the saved `eyepmwd/previous`
  and `tools/pmtrace.py` on the previous trace instance name the callback
  that never returned.
* **SSH dies and nothing resets within 3 min.** The stall is outside the
  armed window (console or `.end`), or WD2 did not fire. The power button
  loses RAM, so only the SSH-side `dmesg` remains.

## Boundaries kept

* No suspend, `pm_test`, sysfs write, EFI access, reboot, module load or
  install on this machine.
* Upstream sources were fetched read-only from public GitHub, by partial
  clone blob fetch and one unauthenticated API read for PR 6580. Pinned
  copies carry sha256 provenance in
  `upstream/adjacent/aurora-silicon-linux-9c94554/PROVENANCE.txt`.

## Reproduce

```
cd summit/sleep
nice -n 19 bash evidence/rootcause/reproduce.sh   # ~15 s, one process, no build
python3 -I tools/fnx.py diff OLD.c NEW.c FUNC...  # any callback-level comparison
python3 -I tools/pmhazard.py --depth 6 DIR_OR_FILES...
```
