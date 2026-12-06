# J716c component status and the gap to macOS parity

Snapshot: December 2, 2026, after the [first Omarchy desktop boot](../native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md)
(kit v4). The CPU, GPU, power, thermal and measurement rows also include the
[v6 capped measurements](../native/boot/26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md) and
the macOS thermal reference behind [kit v7](../native/boot/26b131-usb1-omarchy-kit-v7.md). The
Wi-Fi row includes the v6 [connection](../native/boot/26b131-usb1-omarchy-v6-native-m1-2026-12-02-result.md)
and [network measurements](../native/boot/26b131-usb1-omarchy-v6-network-m1-2026-12-02.md).
The CPU, idle, GPU, fan, brightness and Bluetooth rows include the
[v7 session](../native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md). The CPU, GPU,
panel, brightness, HDMI, audio, camera, power, fan and measurement rows include the
[v8 session](../native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md). Rows marked
"In kit v8, not booted" describe hardware that [kit v8](../native/boot/26b131-usb1-omarchy-kit-v8.md)
enables for the first time; rows naming kit v9 describe what
[kit v9](../native/boot/26b131-usb1-omarchy-kit-v9.md) adds. The panel, brightness, HDMI,
keyboard-light, speaker, SSD and USB-C rows also include the
[v9 SSD sitting](../native/boot/26b131-v9-ssd-m1-2026-12-03-result.md) and what the
[v9.1 update](../native/boot/26b131-v9.1-update.md) changes. Rows updated on December 6 include
the [December 5 v9.1 sitting](../native/boot/26b131-v9.1-update.md#december-5-sitting-results)
(display, keyboard light, USB-C, Wi-Fi, speakers, sleep, SSD) and point at the
[next sitting's plan](../native/boot/26b131-next-sitting-plan.md).

The spreadsheet is [`j716c-component-status.csv`](j716c-component-status.csv). GitHub shows it
as a searchable table, and Numbers or Excel open it directly. It has one row for each major
component of the 16-inch MacBook Pro (Mac17,6, M5 Max), with these columns:

- what works today;
- the evidence and its strength;
- what stands between it and macOS-level use;
- the next step and where that work can happen;
- what the community reports;
- how much it matters for a parity claim.

Update it after each boot. This file and the CSV supersede the October
[compatibility matrix](compatibility-matrix.md) as the current view. Measured numbers belong
in the [parity scorecard](performance-parity.md).

## Columns

| Column | Meaning |
| --- | --- |
| `status_dec_2` | Working · Partial · Not working · Off in this image (disabled on purpose for now) · Off by design · Not in this stack (the pinned kernel/loader has no support) · Unknown / Untested / Unmeasured |
| `evidence` | Confirmed (observed on this Mac), Human-reported, Likely, Hypothesis or Unknown, with the source |
| `where_work_happens` | See below |
| `parity_priority` | Critical: no parity claim without it · High: a daily-use gap · Medium · Low · Done |

## Where the work can happen

There are four layers. They differ in how a change gets onto the Mac.

1. **Linux session.** Applications, the compositor, Mesa (the GPU's userspace driver), power
   tools and settings change while Omarchy runs. Many GPU efficiency gains on Apple Silicon
   came from Mesa releases. An agent inside Omarchy can build, install and measure these
   directly.
2. **Kernel modules.** Most drivers here are loadable modules: the GPU kernel driver, the
   display driver, Wi-Fi/Bluetooth, CPU frequency, battery and sensors. This kernel has no
   module signing or symbol versioning, so a module rebuilt from the same build can be
   swapped in. That is how the Wi-Fi fix works. The caveat is the one-time hand-offs: the
   loader passes the GPU, display and Wi-Fi state to Linux once per boot, so some of these
   modules cannot be reloaded live and need a reboot to test.
3. **Kernel core, device tree and loader.** Idle states, scheduling, memory management and
   newly described devices need a new boot. On a normal install an "update" means writing
   the new kernel to disk and rebooting. Here a reboot means a new kit and the M1's transfer.
4. **Apple firmware.** The firmware inside the GPU, display engine, SMC, Wi-Fi chip and other
   coprocessors comes with macOS and stays as it is. Linux drivers talk to it.
   Efficiency comes from using its features the way macOS does: power states, clocks, idle,
   sleep.

So an agent inside Omarchy can do most of the measuring, tuning and driver iteration in
layers 1 and 2. Three things still sit outside it today:

- **macOS's files.** Kernel extensions, firmware and calibration data live on volumes Linux
  cannot read. The internal SSD is off on purpose, and macOS's data volume is encrypted.
  They have to be copied out from macOS first. Analysing them can then happen anywhere,
  including inside Linux; the project's rule is to analyse freely and publish only original
  code.
- **macOS baselines.** Parity numbers need the same benchmark run under macOS.
- **Booting a new kernel.** Without the M1, an agent cannot boot its own kernel yet.

What makes the in-session loop self-sufficient:

- a Linux partition on the internal SSD (made December 3, after a backup);
- a loader that boots from that disk without the M1;
- the kernel build tree and toolchain inside the root;
- network access.

Then "change, build, reboot, measure" happens on the M5 alone. macOS boots are needed
only for baselines and for copying out files to study.

## What a parity claim still needs

The Critical rows, in rough dependency order:

1. **Wi-Fi.** Fix ready in kit v5.
2. **Boot without the second Mac, and a persistent root with updates.** The USB-assisted
   v9 boots confirmed the installed btrfs root and home-file persistence. Standalone boot
   and update validation remain open. [SSD install plan](../native/storage/j716c-ssd-install-plan.md)
3. **Internal SSD.** V9 measured 10.69 GB/s sequential writing and 12.51 GB/s four-thread
   sequential reading. That is at parity within macOS's day-to-day spread. With the same
   guarantee (Linux `fdatasync`, macOS `F_FULLFSYNC`), synced writes reached 65% of macOS at one
   thread and 103% at four. macOS's plain `fsync` skips the drive flush.
   [Native SSD benchmark](../native/boot/26b131-v9-ssd-m1-2026-12-03-result.md#native-internal-ssd-benchmark) ·
   [durable comparison](../native/boot/26b131-v9.1-update.md#synced-writes-compared-fairly)
4. **CPU idle states.** Cores currently spin when idle.
5. **Full CPU frequency range** under thermal control. Sessions start capped near 2 GHz.
6. **Confirmed GPU acceleration**, then GPU speed and power compared with Metal.
7. **Suspend and lid sleep.**
8. **Speakers**, with protection and calibration. Headphones and microphones are High.
9. **Battery life and power draw** measured against macOS.
10. **The matched benchmark comparison itself.**

High gaps that a "no downside" claim also needs:

- external displays and USB-C/Thunderbolt;
- the camera;
- Bluetooth audio;
- brightness control;
- trackpad smoothness;
- video decode engines, for battery life when playing video;
- memory and system-cache performance.
