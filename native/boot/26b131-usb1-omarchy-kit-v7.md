# USB1 Omarchy kit v7: CPU thermal manager, idle-in-WFI experiment, thermal and GPU probes, December 2, 2026

Offline work only. Kit v7 is kit v6 plus a CPU thermal manager and two measurement tools. It
comes in two accelerated variants: the v6 command line, and the same with `j716c.wfi=probe`.
The base root, Stage 2, kernel and device trees are unchanged. No Recovery visit, policy,
firmware or partition change is involved.

## Why

The [v6 session](26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md) left three questions:

1. The full-range baseline stopped when the SoC hotspot (`TCMb`) read **101.3 °C**. That was
   under a **single-thread** FMA load, and both fans read 0 RPM. Is that dangerous, and why
   so hot on one thread?
2. With the CPU capped near 2 GHz, FMA ran at about 45% of macOS, per clock about the same.
   Can Linux run at full clocks safely?
3. OpenGL ran at 3.5–22% of macOS. Is the limit the CPU side, the GPU clock or the driver?

## What macOS does on this Mac, measured today

**Measured:** [`benchmarks/results/macos-2026-12-02-thermal/`](../../benchmarks/results/macos-2026-12-02-thermal/)
logged the same SMC keys once a second through the loads the Linux qualification uses
(macOS 26.6.2, High Power, AC):

| Load | Hotspot max | Last minute | Fans | System power | FMA |
| --- | ---: | ---: | --- | ---: | ---: |
| Idle, 120 s | 41.9 °C | 40.6 °C | off | 8.7 W | — |
| 1 thread, 180 s | 56.2 °C | 55.2 °C | off | 18.3 W | 125.9 GFLOP/s |
| 18 threads, 300 s nominal | 108.1 °C | 102.0 °C | start at 16 s, up to 5,657 RPM | 75.8 W | 1,704.6 GFLOP/s |

Under all-core load macOS lets the hotspot climb to about 108 °C. It stays there for about
40 s while the fans speed up, then settles near 102 °C at about 4,000 RPM. Power and throughput
show no clock reduction over five minutes.

**Read from macOS:** the power-management processor's I/O-registry properties give a fast
die-loop hotspot target of **110 °C** for each CPU cluster (`fast-die-loop-*-hs-target`) and a
sensor alarm at **125 °C**. A static look at `thermalmonitord` found more layers on top of
that loop: die-temperature controllers per core type, a lifetime servo and closed-loop thermal
management. It contains no fan-control strings. Neither do the kernel collections or the
system daemons. **Likely:** the SMC firmware runs the fans itself, which also fits the fan
target stepping up on its own during the load. The exact-board stack's runtime contract says
the same ("firmware-owned"). A string search cannot prove absence, so the qualification checks
it on Linux. Only behaviour and numbers are recorded here. No Apple code or binary is in the
repository.

## What this means for Linux

- **The 101 °C reading is within normal range for this Mac.** macOS itself reaches 108 °C, and
  its own target is 110 °C. The fans start about 16 s into a load on macOS. The v6 stop came
  within seconds, so its 0 RPM readings say nothing yet about fan control under Linux. If the
  SMC runs the fans, as it likely does, they should start under Linux too.
- **One thread should not get that hot.** macOS peaks at 56 °C on one thread. **Inference
  from the kernel source, not yet measured on the J716c:** the loader appends `idle=nop`,
  because WFI clears registers on M4-and-later Apple cores. With `idle=nop`, idle cores spin
  instead of sleeping. Under one busy thread the cluster goes to full clock, and its five idle
  cores spin at that clock too. The pinned kernel can save those registers around WFI and
  idle in WFI. It does this by itself on T8142 and two T6050 core types. On the J716c's cores
  it waits for the `j716c.wfi=probe` opt-in, which the kernel calls experimental and leaves
  off by default. The kernel's comment puts the cost of spinning at about 10 W of idle power on
  T6050. On T8142, it says, spinning holds the SoC near 90 °C, where it throttles.
- **Nothing on Linux slows the CPU when it is hot.** The thermal zone has no trip points. The
  kernel's power-management-processor thermal driver is written for another board, and this
  board's PMP node is disabled. macOS's fast die loop has no Linux counterpart here.

## What kit v7 adds

**`ilinux-thermald`** (a service, started at boot after the safe-ceiling unit). Once a second it
reads `TCMb` and moves one frequency ceiling for all three clusters along the steps the
clusters offer (1.34–4.61 GHz):

| Hotspot | Action |
| --- | --- |
| 106 °C or more | down a step a second; two steps from 108 °C |
| 110 °C or more | straight to the safe ceiling (near 2 GHz), held for at least 10 s |
| 100 °C or less | up a step after 3 s; two steps a second below 85 °C |
| sensor lost (3 missed reads) | safe ceiling |

Throttling starts below macOS's 108 °C peak, and the hard limit equals macOS's 110 °C target.
The margin allows for a slower loop that reads the SMC's computed hotspot, not the processor's
own sensors. It never goes above
the ceiling asked for with `ilinux-cpu`. When it stops for any reason it restores the safe
ceiling, and the unit does it again after any exit. It reads the fans and never drives them.
Limits are in `/etc/ilinux/thermal.json` and are re-read every second. `ilinux-cpu full` now asks
the thermal manager for full speed instead of writing the ceiling itself.

**`ilinux-thermal-qual`** (about 23 minutes) runs:

1. two minutes idle;
2. 40 s of 18-thread FMA at each of 3.0, 3.5 and 4.0 GHz, then at full speed;
3. the macOS reference phases at full speed, with the same binary, arguments and labels: one
   thread for 180 s, a two-minute cool, 18 threads for 300 s, three minutes to cool.

It logs hotspot, fans, system power, each cluster's clock and the manager's ceiling once a
second. The summary prints each phase beside the macOS value, including throughput. It
refuses to start without the thermal manager or without `TCMb`. It stops all load at 112 °C,
2 °C past the manager's hard limit.

**`ilinux-gpu-report`** (about 3 minutes) runs the matched OpenGL tests twice, at the safe and
the full CPU ceiling, sampling the GPU driver's own statistics twice a second. The statistics
are firmware utilisation and, where the firmware reports it, the performance state. If a test
speeds up with the CPU, the CPU side limits it. If the GPU reports itself busy, the GPU or its
clock does.

**Changed tools:**

- `ilinux-baseline` runs its full-range phase under the thermal manager. Its own emergency
  stop moves from 100 to 112 °C, and its notes record whether the ceiling reached full speed.
- `ilinux-hw-report` gains two rows. *CPU idle* shows WFI or spinning, from the kernel's own
  boot messages. *Thermal manager* shows the hotspot, ceiling and fans.

**Two accelerated kits:**

- `omarchy-kit-v7.bin`: v6's command line, so idle cores still spin.
- `omarchy-kit-v7-wfi.bin`: the same kit with `j716c.wfi=probe` appended.

The framebuffer fallback is rebuilt with the v7 add-on.

## Offline results

- **Kits:** the add-on grows from 38 to 47 entries:
  - the daemon;
  - its unit and boot link;
  - its limits file and that file's directory;
  - the qualification and GPU tools;
  - the shared summary module;
  - the macOS thermal reference.

  The WFI kit differs from the default kit only in its 16 command-line bytes.
- **VM:** both accelerated kits passed. Each root booted to its default target in the project
  VM, which has no frequency driver, SMC or GPU.
  - The thermal manager started at boot and held the safe ceiling, with the hotspot reported
    as unreadable. It stopped cleanly and started again. `ilinux-cpu status` showed its line.
  - The qualification refused to start without `TCMb` and wrote nothing.
  - The GPU report ran to the end. It recorded every test as failed because the VM offers no
    OpenGL 4.1 context.
  - The baseline ran as in v6.
  - The hardware report showed the new rows. *CPU idle* was OK, since the VM gets no
    `idle=nop`. *Thermal manager* was not OK, since there is no sensor.
  - With the WFI kit, the kernel parsed `j716c.wfi=probe` and refused it, as it should on a
    machine that is not a J716c. What WFI does on the J716c's own cores is first known at the
    boot.

  The thermal manager's main loop also ran on the Mac against simulated sysfs files, with the
  frequency tables from the pinned device tree:
  - while cool, it went from the safe ceiling to 4,608 MHz in 14 s;
  - at 107 °C it stepped down once a second;
  - it rode through two unreadable samples and fell to the safe ceiling on the third;
  - it climbed again once the sensor returned.
- **Tests:** 45 image-tool tests (13 new) and 21 sender tests pass. They check:
  - the thermal manager's steps;
  - its hard limit and hold;
  - its raising rules, and that it stops at the request;
  - sensor loss;
  - each cluster's own frequency step;
  - the boot switch, and the unit's restore after any stop.

  They also check that the qualification's phases and arguments match the macOS runner. Another
  test confirms the hardware report's idle messages match the pinned kernel's source word for
  word. Eight deliberate faults in the thermal manager were each caught by the tests.

## M1 handoff

Kit v7 replaces kit v6. Keep the base root `omarchy-base.cpio.zst` (7ae349d3…4ba0) where it
is. Add three private files to `build/usb1-omarchy-m1/` (delivered as the folder
`usb1-omarchy-m1-v7`, with a `SHA256SUMS`):

| Profile | File | Bytes | SHA-256 |
| --- | --- | --- | --- |
| `desktop` | `omarchy-kit-v7.bin` | 54,136,465 | `7b03cdeffd817830dcdd6626d8e62a2925d3454efa14c136610dfea99abe9417` |
| `desktop-wfi` | `omarchy-kit-v7-wfi.bin` | 54,136,481 | `e4582ed23e285c99f39b17a54f316dbf8f71f3fac3bcccf0587dfb6b018e2650` |
| `framebuffer` | `omarchy-kit-v7-framebuffer.bin` | 54,136,431 | `9cf97a94bcb619c5a54f9c235740e141df08cc456bd78b667da6ff45d7fce71e` |

The supervisor gains the `desktop-wfi` profile. Run the sender tests and the offline preflight
of each profile you may use. The sender, its rendered digest and the transfer rules are
unchanged.

**Order proposed for review:** boot `desktop-wfi` first. If neither a desktop nor useful Linux
text appears within the existing two minutes after vector acknowledgement, power off. Then
select the Lab again and boot `desktop`. A hang there is expected to cost only time: the
session is RAM-only and the internal SSD stays hidden. If the WFI kit boots, every measurement
below runs with idling fixed. If it does not, `desktop` still runs them all, and the
thermal manager limits the hotter idle.

**Timing:** the tools take about 37 minutes together (thermal qualification 23, GPU report 3,
baseline about 10, hardware report under 1). The transfer takes about 6.5 minutes. One kit
therefore needs about 50 minutes from selection, and a WFI fallback adds about 10. That exceeds
the 40 minutes reviewed for the first desktop trial. Review a longer limit, or run the
qualification and GPU report in this visit and leave the baseline for the next. Physical runs
need the owner's go-ahead and a fresh cue.

New for review: the thermal manager and its unit, the qualification and GPU tools, the changed
`ilinux-cpu`, `ilinux-baseline` and `ilinux-hw-report`, `benchmarks/thermal_summary.py` and the
macOS thermal reference.

## What to do in the session

1. On AC, lid open. Join Wi-Fi, then run `ilinux-hw-report`. Note the *CPU idle* and *Thermal
   manager* rows.
2. Run `ilinux-thermal-qual` and leave the Mac alone for about 23 minutes. Listen for the fans
   during the long 18-thread phase. Whether they start under Linux is one of the answers.
3. Run `ilinux-gpu-report` (about 3 minutes).
4. If time allows, run `ilinux-baseline` (about 10 minutes).
5. Photograph each `summary.txt`, or copy the result folders off over Wi-Fi. Shut down
   normally.
