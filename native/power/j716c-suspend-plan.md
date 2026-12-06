# Suspend and lid sleep on the J716c: plan, December 5, 2026

**For the owner.** Closing the lid doesn't put Linux to sleep today, so the battery drains. Two
settings files in our image turn sleep off; nothing is missing from the kernel. The installed
kernel, its device tree and our Aura Stage 2 already hold a full sleep implementation for this
Mac:

- suspend-to-idle;
- a deep sleep with the cores powered off;
- wake on lid open and on the power button.

The plan tests it in steps:

1. a read-only check;
2. the kernel's own suspend self-test, which wakes by itself;
3. a real suspend;
4. lid sleep in the desktop, shipped as an update that one line reverts;
5. deep sleep last.

**Status.** Nothing below has run on the Mac. The findings come from the installed kernel package,
the installed device tree and Aura b19's source, all read offline on December 5. Nothing in the
plan changes the boot policy, firmware, partitions, the Lab's Stage 1 or macOS.

**Terms.**
- **Suspend-to-idle** (s2idle): every device is suspended and the CPUs wait in their deepest idle
  state, with memory kept powered. Any wake source ends it.
- **Deep sleep** goes further: the cores are powered off and the boot core comes back through the
  loader. This is closer to what macOS does.

## What we found

### Sleep is switched off by two settings files

| File in the image | Effect | Why it was added |
| --- | --- | --- |
| `etc/systemd/sleep.conf.d/omarchy-sleep-disabled.conf` | `AllowSuspend=no` and no hibernation of any kind. Omarchy reads the file's presence as "sleep is off" and hides Suspend from its menus. | Suspend was not qualified with this kernel. Also, a session living in RAM had nothing to come back to after a failed resume. |
| `etc/systemd/logind.conf.d/90-ilinux-no-suspend.conf` | The lid (on battery, on power, docked) and the suspend and hibernate keys are ignored. | The same. |

Both are in the add-on from `tools/usb1-omarchy/overlay-root/`, which the SSD install carries too.
The RAM reason doesn't apply to the SSD install, because its root is persistent. This plan
qualifies the kernel, which is the remaining reason.

### The installed kernel already has sleep

This comes from the kernel package's own config file and strings: `linux-aurora 7.3.0.aurora1-51`,
release `7.3.0-1-51-ARCH`, built December 2.

- **Built in:**
  - suspend-to-idle (`CONFIG_SUSPEND`, `CONFIG_PM_SLEEP`);
  - the kernel's suspend self-test (`CONFIG_PM_DEBUG`, `CONFIG_PM_SLEEP_DEBUG`, which provide
    `/sys/power/pm_test`).
- **Not built:** hibernation, and the watchdog for a hung device suspend (`CONFIG_DPM_WATCHDOG`).
- **`apple-sleep`** (`CONFIG_APPLE_SOC_SLEEP`, with T6050-specific code):
  - Suspend-to-idle is the default. Deep sleep is opt-in (`apple_sleep.deep`).
  - It refuses deep sleep, and logs why, when something deep sleep needs is missing:
    - no way back from the loader;
    - a PCIe port that can't be stopped;
    - a DART (I/O memory map) that can't be saved;
    - a docked Thunderbolt device with no sleep path.
  - On a SoC it calls untested, it runs every check and stops just before the commit, unless
    `apple_sleep.untested_commit=1`. That makes a free dry run.
  - It tells the SMC about the sleep the way macOS does: it writes `WKTP`, and `MBSE` = `slpa`
    before the sleep and `waka` after. Our own reverse engineering of macOS's SMC driver found the
    same sequence ([SMC notes](../../kernel/experiments/smc/README.md), row 3).
  - It covers the M5 SSD controller's steps, the display engines' power and the Wi-Fi port. For
    deep sleep the Wi-Fi and Bluetooth radios stay powered, with their PCIe link stopped and
    retrained.
  - It has 26 parameters, among them `deep`, `untested_commit`, `pmu_alarm`, `m5_pwrdn`,
    `m5_quiet`, `dispext` and `refuse_late`.
- **`macsmc-input`** (a module) is the "Apple SMC power/lid events" input device:
  - It reads the lid from the SMC's `MSLD` key and the power button from `bHLD`.
  - It needs no device-tree node: the SMC driver creates it.
  - It wakes the system when the lid opens or the power button is pressed.
  - It has a guard against a false "lid open" seen on the J716s. There the SMC reported the lid
    open about 230 ms after a lid-close suspend, while the trackpad coprocessor switched modes. The
    guard is `macsmc_input.lid_wake_settle_ms`, on by default only on the J716s.
- **A timed wake** is likely: the tree marks the PMU's clock (RTC) as a wake source. Whether it
  takes an alarm (`/sys/class/rtc/rtc*/wakealarm`) is checked on the Mac.

### The device tree describes this Mac's sleep

The installed tree is private, and v9.1 changes only three display nodes. The tree holds:

- **A sleep controller** (`apple,t6050-j716c-sleep`) with 47 properties. They cover:
  - the wake sources and their order;
  - the SMC's sleep policy;
  - the PMU and SPMI sequences;
  - the DARTs to save;
  - the Wi-Fi port's link handling;
  - clock and power-domain lists.
- **Sleep settings on other devices:** the internal and external display engines, the SSD
  controller, the USB-C power controllers, the GPU, the Wi-Fi PCIe port and the trackpad's haptic
  actuator.

Neither suspend-to-idle nor deep sleep needs anything added to the tree.

### Our Stage 2 provides the way back from deep sleep

The EFI partition's Stage 2 is Aura 1.0.0b19 (`b226aae1`, committed December 2). This is from its
source archive in `build/`:

- From M4 on, iBoot locks every core's reset address to the boot object. Stage 2 forwards it into
  its own image and publishes `/chosen/aurora,s2r-mailbox`. When the Mac wakes, the boot core jumps
  to the address Linux left in that mailbox. Only deep sleep uses it.
- It publishes the mailbox only when all of these hold:
  - the kernel runs at EL2;
  - a core's reset comes back into Aura;
  - if the memory-protection windows are armed, the kernel runs inside the execute window. Ours
    can: the kernel sets `CONFIG_ARM64_CTXR_EXECMEM`, and v8 brought all 18 CPUs up. The Lab also
    reads Permissive with Kernel CTRR Disabled (December 1);
  - if a wake must set PCIe up again, a watchdog can guard that step.
- Otherwise it writes `/chosen/aurora,s2r-unavailable` with the reason. Linux can read either one
  under `/proc/device-tree/chosen`.
- The wake runs through Stage 2's code on the EFI partition, not Stage 1's. So the coming Recovery
  visit needs no change for deep sleep. A newer Stage 2 can be swapped in by path, the way v9.1
  swaps the tree.

### What the community reports

From M1's [November 30 review](../../tools/m1n1-client/j716c-community-review-2026-11-30.md):

- Aura #585 (merged) and Linux #3663 (still open then) fix a J716c deep-sleep reset at two points
  of the handoff.
- A controlled J716c run resumed the panel, Wi-Fi and the desktop. Bluetooth reported a resume error
  in that kernel trial.
- The status sheet also records 10 suspends on the J716c.

Our Stage 2's commit is dated after the review listed #585 as merged, so it likely carries the
fix. Whether our kernel package carries #3663 is not known.

### macOS for comparison

Read from `pmset` on December 5, numbers only:

- **Settings:** Power Nap, TCP keepalive and wake-on-network are on; `hibernatemode` 3; `standby`
  1.
- **The past week:** the log has one long sleep on battery. It lasted 44.6 hours and went from 68%
  to 1%, or 1.50% an hour. It had 3,202 dark wakes, mostly for Wi-Fi traffic. This is not macOS's
  floor; step 6 measures that.
- **Wake sources:** full wakes came from the lid (through the SMC) and from the keyboard and
  trackpad (through the trackpad coprocessor). Linux uses the same sources.

## The plan

One piece at a time, each shown working before the next depends on it. Read-only first. Every
change reverts with one pasted line.

### 1. A read-only sleep check (in the v9.1 sitting, after its reboot; under a minute)

[`ilinux-sleep-check`](../../tools/usb1-omarchy/ssd/sleep-check/ilinux-sleep-check) was built on
December 5.

- **How it runs:** one pasted line, `tools/usb1-omarchy/ssd/sleep-check/command.txt`. It downloads
  the tool from a pinned commit, checks its SHA-256 and that Python can parse it, and runs it with
  sudo. The [v9.1 sitting](../boot/26b131-v9.1-update.md#the-sitting) lists it among the checks
  after the reboot.
- **What it gives:** a one-screen summary on screen. The full report (`report.txt`, `facts.json`)
  goes to `~/ilinux-logs-<time>-sleep-check/` and to the EFI partition's
  `ilinux-logs/<time>-sleep-check/`.
- **Privacy:** partition and file-system IDs, MAC addresses, serial numbers and the host name are
  blanked. The report is still private.

It reads:

- `/sys/power/state` and `mem_sleep`: which sleep states the kernel offers;
- from `/proc/device-tree/chosen`, names and reason only:
  - whether `aurora,s2r-mailbox` exists, or `aurora,s2r-unavailable` gives a reason;
  - whether the execute window is there;
- the `apple_sleep` and `macsmc_input` parameters with their values and permissions, to see which
  can change without a reboot; the sleep driver and what it is bound to;
- the kernel log's `apple-sleep`, `S2R`, PCIe sleep and `macsmc-input` lines, and the level the
  kernel started at;
- the wake sources (`/sys/class/wakeup`), whether the RTC takes an alarm, and the lid device with
  its state;
- the CPU idle states with their suspend-to-idle counters;
- the battery's charge;
- the sleep and lid settings: systemd's and logind's, Omarchy's before-sleep and after-sleep
  commands, and the sleep hooks;
- the safety net: watchdogs, snapper configurations and saved crash logs (pstore);
- the kernel, which device tree is installed (by digest), the CPUs online, and the PCI, USB and
  display devices with their power states.

It changes nothing:
- no writes under `/sys` or `/proc`, no sleep started, no module loaded, no setting changed;
- it never reads the device tree's serial number, the boot loader's log partition or the speaker
  system's state;
- it never opens `/sys/power/wakeup_count`, because reading it can block.

Its 14 offline tests (`test_sleep_check.py`):
- run it against a fixture system with private values planted, and check that none reaches the
  output and that nothing in the fixture changes;
- check that it writes only its two report folders and runs only read-only commands;
- run it on Python 3.9;
- run the pasted line end to end, once with a good download and once with a changed one, which is
  refused before it runs;
- check that `command.txt` names a commit holding this exact tool, so a changed tool needs the line
  rendered again.

It has not run on real Linux yet; the project VM runs only full install-and-boot cycles. The kernel
log the v9.1 update saves answers part of the same questions.

### 2. The kernel's suspend self-test (about 10 minutes, owner approval)

- **What it does:** for suspend-to-idle the kernel tests three depths: `freezer`, `devices` and
  `platform`. Each runs the suspend path to that depth, waits 5 seconds and resumes by itself, so
  no wake source is needed.
- **How it runs:** as root, through `/sys/power/pm_test`, with `pm_print_times` and
  `pm_debug_messages` on. The systemd settings above don't block writing to `/sys/power/state`, so
  the image keeps them for this step.
- **After each depth:** check the kernel log, the display, Wi-Fi, input and `ilinux-hw-report`.
- **If something fails:** a driver whose suspend fails names itself in the log. If one hangs, hold
  the power button, then boot the usual way.
- **Deep sleep's depths:** if step 1 shows deep sleep is offered, its deeper test depths come in
  step 7.
- **Speakers:** they stay locked, with their engines masked, through every step until the speaker
  stages have passed.

### 3. A real suspend-to-idle (about 20 minutes, owner approval)

- **First sleep:** 30 seconds with a timed wake (`rtcwake -m freeze -s 30`) if the RTC takes
  alarms. Otherwise wake it with the power button, then the keyboard, then the lid.
- **After each wake, check:**
  - the display (Apple driver, brightness);
  - Wi-Fi reconnecting, Bluetooth, and Ethernet and USB devices;
  - a synced SSD write, headphone sound, and the keyboard and trackpad;
  - the clock;
  - fans and charging, to show the SMC is awake again;
  - the kernel log.
- **Idle depth:** check whether the cores reached their deepest idle state while asleep, from the
  suspend-to-idle counters.
- **Repeats:** then 10 cycles in a row, as the community did. Then 30 minutes with the lid closed
  on battery, with the charge read before and after.
- **Expected trouble:** Bluetooth's resume error, from the community's trial.

### 4. Lid sleep in the desktop (an update, owner approval)

Only after step 3 passes. It ships like v9.1: one pasted line pinned to a commit, the old files
kept with `.v9`, and a revert line.

- **Sleep override:** removed, with hibernation still off. Omarchy's Suspend menu comes back.
- **logind:**
  - lid closed: suspend, on battery and on power;
  - docked with an external display: ignore, like macOS's clamshell mode;
  - suspend key: suspend.
- **Screen lock:** the screen locks before sleep through logind, using Omarchy's before-sleep
  command. Step 1 checks that command.
- **Sleep hook:** a hook in `/usr/lib/systemd/system-sleep/` handles whatever steps 2 and 3 find.
  For example:
  - Bluetooth blocked before sleep and unblocked after;
  - once the speakers are unlocked, their engine stopped before sleep and the guard re-armed after.
- **Lid guard:** `macsmc_input.lid_wake_settle_ms` in `modprobe.d`, if the false lid open shows up
  on the J716c.

### 5. Battery while asleep (overnight, owner)

- Close the lid overnight on battery.
- Record the charge before and after, the number of wakes and their reasons.
- The target is macOS's clean rate from step 6, or better.

### 6. A clean macOS reference (owner, any night, no change)

- Close the lid overnight on battery. Afterwards the drain is read from `pmset -g log`, numbers
  only, as above.
- **Optional, the owner's call, since it changes a setting:** a second night with Power Nap and TCP
  keepalive off on battery. The setting is `sudo pmset -b powernap 0 tcpkeepalive 0`, put back
  afterwards. That night shows macOS's floor without network wakes.

### 7. Deep sleep (after steps 1 to 5)

- **The way back:** step 1 shows whether Stage 2 published the mailbox, or why not.
- **Dry run:** `apple_sleep.deep=1` with the untested-SoC guard in place.
  - The driver runs every check, logs which pass, and refuses before the commit. The Mac doesn't
    sleep.
  - If the kernel offers deep sleep as `mem`, its self-test depths `processors` and `core` come
    next. Both resume by themselves.
- **First commit (owner approval):** `apple_sleep.untested_commit=1`, one cycle with a timed or
  button wake. Then one of these:
  - **It resets instead of resuming.** This is the J716c deep-sleep reset that Aura #585 and Linux
    #3663 fix. It costs a reboot and the session, not damage, because the root is persistent. The
    next step is then our own kernel: the aurora-silicon kernel at the package's commit, plus
    #3663, built in the project VM like job 096. It goes on the EFI partition with the old kernel
    kept as `.v9`, and the macOS one-liner restores the old one.
  - **Stage 2 refused the mailbox.** The reason it wrote names the fix. The fix is a Stage 2 change
    on the EFI partition, swapped by path, with no Recovery visit.
- **Drain:** compare deep sleep against suspend-to-idle and macOS.

## How changes reach the Mac

- **Read-only tools and the staged test:** a pinned one-paste line, or the next update.
- **Settings and hooks:** an update with `.v9` copies and a revert line.
- **`apple_sleep` parameters:** set at runtime under `/sys/module/apple_sleep/parameters/` if they
  are writable, which step 1 shows. Otherwise they go on the kernel command line, which means a new
  Stage 2 configuration on the EFI partition.
- **`macsmc_input`:** a `modprobe.d` file.
- **A new kernel or Stage 2:** replaced in place on the EFI partition with the old copy kept, the
  way v9.1 replaces the tree.

## Risks

| Risk | Mitigation |
| --- | --- |
| A suspend or resume hangs | The self-test comes first and resumes by itself. Otherwise hold the power button. The kernel syncs file systems before suspending, and btrfs stays consistent. A snapper snapshot before each stage, and nothing unsaved during tests |
| A device is dead after resume (display, Wi-Fi, Bluetooth) | Reboot. The sleep hook takes that device down before sleep. The revert line |
| The SMC stays in its sleep state (fans, charging) | The driver writes `waka` on wake, and step 3 checks fans and charging. A shutdown resets the SMC's sleep state |
| Suspend-to-idle drains more than macOS | Measured in step 5 before lid sleep becomes the default. Deep sleep is the fix |
| The lid closes, the suspend fails, and the Mac sits awake in a bag | Until step 5 passes, the lid only locks. The thermal manager keeps running, and failures are logged. Whether a failed lid suspend should power the Mac off is the owner's call |
| A false lid open ends the suspend | Seen on the J716s. The fix is `macsmc_input.lid_wake_settle_ms` |
| The speaker amplifiers across a sleep | The speakers stay locked during these tests. Once unlocked, the hook stops their engine before sleep and the guard re-arms after |
| Deep sleep resets instead of resuming | Expected without the kernel fix. A reboot, not damage. The dry run comes first, and our own kernel carries #3663 |
| Deep sleep while docked | The driver refuses it (no Thunderbolt sleep path), and suspend-to-idle is used instead |

## Approvals

- **Step 1:** read-only, but it is still a pasted line in a sitting.
- **Steps 2 and 3:** each stage, as with the speaker test.
- **Step 4:** the update.
- **Step 6:** the optional Power Nap night.
- **Step 7:** the dry run, the first commit, and any new kernel or Stage 2.

## Offline work before step 1

- **`ilinux-sleep-check`:** built on December 5 (step 1).
- **`ilinux-sleep-test`**, with stages `pmtest-freezer`, `pmtest-devices`, `pmtest-platform`,
  `s2idle-30s`, `s2idle-cycles`, `deep-dry` and `deep-commit`. Each stage refuses to run when its
  preconditions aren't met, like the speaker test. Both tools get sandbox tests like the update's.
- **Step 4's update:** the settings and the hook, with VM checks that systemd reads the drop-ins
  and that logind's settings read back.
- **Optional, with the owner's OK for the web reads:** read Aura #585 and Linux #3663 to confirm
  what our builds carry.
