# summit/sleep/gpuidle: are the GPU die's `afr` and `gfx` power leaks?

This is offline work on this J716c (M5 Max, T6050), build 58 (`84734bd09c79`,
kernel 7.3.0-1-58-ARCH, GPU firmware 27.2 `26B123`, G17C). The question is
whether the GPU die's `afr` and `gfx` PMGR domains are live power leaks, or
whether the installed Wayland session and Vulkan stack need them. The focus is
idle power, deep idle and firmware safety in build 58, compared with builds
71, 79 and 84 and upstream.

Nothing was changed on the machine. Every live observation was read-only:
* the device tree under `/sys/firmware/devicetree/base`;
* platform devices' `driver` and `of_node` links and PM-core
  `power/runtime_*` attributes;
* `/proc/interrupts` and `/proc/uptime`;
* `/dev/dri/by-path` symlinks;
* the `/proc/<pid>/fd` symlinks and `/proc/<pid>/maps` of this user's
  processes;
* the kernel journal (`journalctl -k`);
* the installed Vulkan ICD files and package versions.

No device node was opened. No driver-specific sysfs attribute was read; that
includes the GPU's `idle_off_delay_ms` and `agx_stats`. Debugfs and `sudo` were
not used. Writes went only to `summit/sleep/gpuidle`.

## Answer first

1. **Neither `afr` nor `gfx` is a leak. Both are required, and the idle cost is
   already removed below Linux.**
   * **`gfx` has three live users.**
     * The GPU (`2302600000.gpu`): driver `aurora` is bound and firmware 27.2
       is running. Its runtime PM is disabled ("unsupported"), so genpd counts
       it in use for as long as it is bound.
     * Both GPU firmware mailboxes (GFX, GFX1): runtime-active for 60,735 s of
       60,737 s of uptime.
   * **`afr` and `gpx` are `gfx`'s parents.** Build 58's notes for the other
     T6050 boards say that the ADT marks them critical.
   * **The session runs on the GPU.**
     * Hyprland holds the display card (`card1`) and the GPU render node
       (`renderD128`). It maps Mesa's GLES stack (`libgallium-26.3.0-devel`,
       package `mesa-aurora`).
     * Xwayland, quickshell, the portal, Chromium and the Electron apps also
       hold the render node: 26 processes at 08:14.
     * The Vulkan ICD is `asahi_icd` (`libvulkan_asahi.so`).
     * The GPU's primary mailbox received messages from the firmware at:
       * 161–282/s while this session was active (07:58–08:24);
       * 112/s during the quiet window (08:24–09:07), with this session idle
         but the rest of the desktop still drawing;
       * 62.6/s over the whole uptime.
   * **Inside "on", build 58 already does what macOS does:**
     * the driver adds no idle hold of its own. Its delay is 2 ms, which is the
       firmware's native power-off of the GPU cores after the last job, as
       measured upstream on T6040; it was not measured on this firmware.
     * the DT gives AFR and GFX a power-gated floor (`apple,min-state = <0>`).
       The driver writes it at probe with hardware auto-PM on, and writes it
       back after every firmware-driven wake.
   * **The boot log line is a handoff, not a hold.** `always-on domain afr/gfx
     is off at boot, turning it on` means the boot chain handed both over
     lowered, with a clock-gated floor. Raising them is what turns on auto-PM
     over the power-gated floor.
2. **No safe change lowers them further.** A model of build 58's PMGR, genpd,
   GPU-driver and sleep code (11 tests, including 500 random lifecycles) shows:
   * **Dropping `apple,always-on` from `gfx` saves nothing at idle.** The
     idle state is identical, because the bound GPU holds the domain anyway.
   * **In the model, it also breaks every system sleep.** In the noirq phase,
     genpd would power `gfx` off while the firmware still runs. The commit stops the
     firmware later; the DT says "On through the commit".
   * **Dropping it is not lower even with no GPU driver.** The domains would
     then stay as the boot chain left them, clock-gated. Build 58 instead lets
     auto-PM rest them power-gated.
   * **The idle waste the DT floor removed is real in the model:** without it,
     idle AFR and GFX rest at clock-gated.
3. **Upstream since build 58 has no idle lever for this GPU die**
   ([section 6](#6-upstream-since-build-58)).
   * **Builds 71, 84 and main** carry GPU fixes for load and deep sleep, a
     low-power-profile GPU cap (84 and main), and a read-only PMGR boot census
     (debugfs).
   * **Many `drm/aurora` power commits** belong to the opt-in
     `drivers/gpu/drm/aurora` driver, not the `drivers/gpu/drm/asahi` (G17)
     driver this machine runs.
   * **Build 79** is not in the mirror and was not checked.
4. **Two things stay open, and both need root.**
   * **GPX's idle floor:** the DT sets none, so GPX keeps the boot chain's.
   * **Whether GFX really rests at state 0 when idle.**
   Each is one read of a PMGR word. No floor write is proposed. Upstream
   declined to lower domains the loader left clock-gated after such changes
   broke an ISP probe and a boot (`8be963725`).
5. **The PMP is never told about the GPU on J716c,** and that costs nothing at
   idle.
   * The GPU is not linked to the PMP's `pmp-gfx` report entry, whereas
     J714s, K114s and K116s are linked.
   * Build 58's driver tells the PMP only through that link, so it sends no
     request, and nothing is held on by one.
   * Adding the link is a performance-side change, untested on this board, and
     not proposed.
6. **Deliverables: a diagnostic and an analysis, no patch.**
   * **`tools/gpuaudit.py`,** a user-level, read-only auditor: 20 tests, 12 of
     12 mutants caught.
   * **`tests/test_gfx_model.py`,** the policy model.

## 1. Method and evidence limits

| source | read how | gives |
|---|---|---|
| live DT | file reads (`tools/gpuaudit.py`, phandle- and `#power-domain-cells`-aware) | domains, flags, floors, consumers, the PMP report entry |
| runtime PM | `driver` and `of_node` links, `power/runtime_*` | who is bound, who is in use |
| interrupts | `/proc/interrupts` with `/proc/uptime` | GPU firmware message rate |
| DRM users | `/dev/dri/by-path` and `/proc/<pid>/fd` symlinks, `/proc/<pid>/maps` | which processes use the GPU, and the libraries the compositor uses |
| journal | `journalctl -k -b 0` (`evidence/klog-gpu-boot0.txt`) | PMGR handoff, GPU firmware and idle-off lines |
| build 58 source | `../upstream/src58/linux` (read-only) | the code paths cited below |
| upstream | partial mirror `../upstream/adjacent/git` (commit messages and trees; `git merge-base --is-ancestor` for membership) | what 71, 84 and main changed |

What this account cannot see, and so is not claimed:
* **The PMGR words** (target, actual, AUTO_ENABLE, PS_MIN) at `0x2300e80000`
  +0x0 (`gpx`), +0x100 (`afr`) and +0x110 (`gfx`). These need root and are
  not readable from user space.
* **genpd's own on/off view** (`pm_genpd_summary`, debugfs).
* **The GPU's own power statistics** (`agx_stats`). This is a driver attribute,
  deliberately not read.

"Hardware may power-gate it when idle" below therefore means that build 58
configures the macOS floor and auto-PM. It does not mean that a register was
seen at state 0.

## 2. Topology (live DT, build 58 source)

The GPU has its own PMGR block, `power-management@2300e80000`. The loader
enables it only after it accepts the GPU handoff
(`t6050-j716c-gpu-panel.dtsi:368-371`).

| domain | reg | parents | live flags | where they come from |
|---|---|---|---|---|
| `gpx` | +0x0 | — | `apple,always-on`, no floor | `t6050-j716c-gpu-panel.dtsi:373-375` |
| `afr` | +0x100 | — | `apple,always-on`, `apple,min-state = <0>` | always-on: `gpu-panel.dtsi:377-379`; floor: `t6050-peripherals.dtsi:1034-1049` |
| `gfx` | +0x110 | `afr`, `gpx` | `apple,always-on`, `apple,min-state = <0>` | always-on: `t6050-j716c-sleep-full.dtsi:4400-4403`; floor: `t6050-peripherals.dtsi:1050-1059` |

Users of `gfx`, from phandle `0xed`:
* `gpu@2302600000` (`apple,agx-g17c`);
* `mailbox@2302600000` (role GFX);
* `mailbox@2302e00000` (role GFX1);
* the PMP report entry `report@f` (`pmp-gfx`), a subdomain with no user of its
  own.

Nothing else uses `afr` or `gpx`.

The DT's own reasons:
* **The ADT marks `afr` and `gpx` critical,** according to build 58's notes for
  the other T6050 boards: "The ADT marks GPX and AFR, GFX's parents, critical"
  (`t6050-j714s-j716s-gpu.dtsi:121`, and the same on J775d and K114/K116).
* **`gfx` must stay on through the sleep's commit:** "On through the commit:
  the sleep stops their users in its last steps"
  (`t6050-j716c-sleep-full.dtsi:4400`).
* **The floor matches macOS:** "The T6050 boot chain hands AFR and GFX over
  with an auto-PM floor of clock-gated (PS_MIN = 4), and the power-state driver
  writes back the floor it reads, holding idle GFX at state 4. macOS runs both
  domains with a floor of power-gated, where idle GFX rests at state 0"
  (`t6050-peripherals.dtsi:1034-1040`).

## 3. What build 58 does with them

| step | code | effect on `afr` and `gfx` |
|---|---|---|
| PMGR probe, floor | `pmgr-pwrstate.c:1156-1160` | writes `apple,min-state` (0) into PS_MIN |
| PMGR probe, active test | `apple_pmgr_ps_is_active` | active means actual ACTIVE, or target ACTIVE with AUTO_ENABLE. The boot line therefore means "handed over lowered". |
| PMGR probe, always-on | `pmgr-pwrstate.c:1202-1219` | logs "off at boot, turning it on" and raises the domain to ACTIVE with AUTO_ENABLE |
| auto-PM | `pmgr-pwrstate.c:739-742` (comment) | "With AUTO_ENABLE on and a minimum of 0, the hardware power-gates a domain whose coprocessor is only waiting in WFI" |
| firmware-driven wake | `pmgr-pwrstate.c:743-750` | the wake resets PS_MIN; `resume_noirq` writes the floor back |
| GPU probe | `g17/mod.rs:2294-2302`, `g17/power.rs:11-13` | the DT has no `apple,idle-off-delay-ms`, so the delay is 2 ms: the driver holds nothing beyond the firmware's own core power-off (2 ms, measured on T6040) |
| GPU runtime PM | live: `unsupported` | genpd counts the GPU in use while it is bound |
| sleep | `g17/sleep.rs:73-98` | after the commit stops the firmware, the driver turns auto-PM off, closes the GPU-to-fabric bridge and lowers GFX itself. On wake it raises GFX, reopens the bridge, restores auto-PM and restarts the firmware. |
| PMP | `g17/sleep.c:105-192` | on M5 the request goes only to a report entry named by the GPU's DT node, which J716c does not name |

Userspace could only lengthen the core idle-off, and only as root through
`idle_off_delay_ms`. Nothing installed writes it. It is not mentioned in:
* `/etc`;
* `/usr/lib/udev`, `/usr/lib/systemd` or `/usr/lib/tmpfiles.d`;
* `/usr/bin`;
* the Omarchy directories.

## 4. Live evidence

**Kernel log, this boot** (`evidence/klog-gpu-boot0.txt`). All 34 boots with
retained kernel logs logged both PMGR lines: 16 on build 51 from 12-03, and 18
on build 58 from 12-11.

This count also corrects `external/EXTERNAL.md`, which says 15 retained boots
for the AUSS line. All 34 logged that line too. This task may write only here,
so that file is unchanged.

```
[1.161996] apple-pmgr-pwrstate ...power-controller@100: always-on domain afr is off at boot, turning it on
[1.162080] apple-pmgr-pwrstate ...power-controller@110: always-on domain gfx is off at boot, turning it on
[1.998951] aurora 2302600000.gpu: GPU firmware build: 26B123 for T6050 G17C, primary then secondary
[1.999334] aurora 2302600000.gpu: GPU idle power-off delay: 2 ms
[2.002998] [drm] Initialized aurora 1.0.0 for 2302600000.gpu on minor 0
```

**Runtime PM (07:58):**
* `2302600000.gpu`: driver `aurora`, `unsupported`;
* both mailboxes: `apple-mailbox`, active 60,734,991 ms, suspended 1,724 ms.

**GPU firmware messages to the AP** (`*.mailbox-recv` totals; the send lines
stay 0):

| time (EST) | uptime s | GFX | GFX1 | GFX rate since previous |
|---|---|---|---|---|
| 07:58:06 | 60,736.99 | 3,437,682 | 24,292 | (uptime average 56.6/s) |
| 08:01:50 | 60,961.26 | 3,473,729 | 25,076 | 161/s |
| 08:14:01 | 61,693.56 | 3,614,633 | 26,158 | 192/s |
| 08:17:27 | 61,900.29 | 3,653,920 | 26,433 | 190/s |
| 08:24:32 | 62,322.98 | 3,773,211 | 27,223 | 282/s |
| 09:07:05 | 64,876.87 | 4,060,316 | 30,062 | 112/s (GFX1 1.1/s); quiet window, this session idle |

Until 08:24 this session's terminal was updating. From 08:24:32 to 09:07:05
this session ran nothing, yet the firmware still sent 112 messages/s. The
other windows on the desktop kept the GPU in use, so none of these samples is
an idle baseline. Such a baseline needs the screen off or locked (section 7).

**Who uses the GPU (07:59).** `card0` and `renderD128` are the GPU (`aurora`);
`card1` is the display (DCP).

| process | display `card1` | GPU `renderD128` |
|---|---|---|
| Hyprland | 4 | 7 |
| Xwayland | 1 | 5 |
| quickshell | — | 4 |
| xdg-desktop-portal | — | 3 |
| Chromium, Electron apps (Claude, ChatGPT, Orca), Codex | — | 1–5 each |
| inotifywait, socat, udiskie, wl-paste, launchers | — | 1 each (probably inherited from their launcher) |

Hyprland maps:
* `libEGL_mesa`, `libGLESv2` and `libgallium-26.3.0-devel` (`mesa-aurora
  1:26.3.0_devel.202612020256.d1c183b2c39-1`);
* `libgbm` and `dri_gbm.so`.

It composites with GLES on the GPU. The Vulkan stack is
`/usr/share/vulkan/icd.d/asahi_icd.aarch64.json` → `libvulkan_asahi.so`. An open
descriptor alone does not keep the GPU powered. The firmware powers the cores
off after the last job (2 ms, as measured on T6040).

## 5. Verdict per domain (`tools/gpuaudit.py`, 08:17, `evidence/gpuaudit-20261221-081727.*`; the same at 08:14)

```
dom   status always-on idle floor                           verdict
gfx   okay   yes       power-gated (min-state 0, auto-PM)   required; hardware may power-gate it when idle
        held by: 2302600000.gpu (aurora, runtime PM disabled, so genpd counts it in use)
        held by: 2302600000.mailbox (apple-mailbox, runtime-active)
        held by: 2302e00000.mailbox (apple-mailbox, runtime-active)
        held by: child domain report@f (state not visible without debugfs)
afr   okay   yes       power-gated (min-state 0, auto-PM)   required; hardware may power-gate it when idle
        held by: child domain gfx (live)
gpx   okay   yes       boot handoff (no min-state)          required; idle floor not set by the DT (root read needed)
        held by: child domain gfx (live)
composition: display servers Hyprland, Xwayland; on the GPU: Hyprland, Xwayland; GPU client processes: 26
PMP report entry pmp-gfx: no referrer, so the PMP is never told about the GPU
summary: no GPU-die domain is held on without a user; idle floor not visible for gpx
```

The auditor's rules:
* A domain is **live** if a bound consumer is in use (runtime-active, or
  runtime PM disabled), or if a child domain in the chain is live.
* An **always-on domain with no live user** is reported as a LEAK, and the
  exit status is 1.
* The **floor** comes from the domain's DT flags.

## 6. Upstream since build 58

Membership was checked with `git merge-base --is-ancestor`. Build 79
(`eaa4888ea110`) is not in the mirror.

| commit | what | 71 | 84 | main | idle lever for this GPU die? |
|---|---|---|---|---|---|
| `9e8f4992c` | share the G17C GPU description | yes | yes | yes | no: the J716c DTB is byte-identical |
| `1d6ac3f92` | g17 M5: write the power target only while a low-power cap is in force | yes | yes | yes | no, but it applies here: build 58 latches the firmware's power target on the first governor tick even without a cap, and writes it back. That clamps the firmware's own target, which matters only while the GPU runs. |
| `6f5eaa777` | g17: M5 Pro/Max power-target words at +0x150 | yes | yes | yes | no: the cap mechanism |
| `7ca13915d` | re-enable T6041 `ps_afr`/`ps_gfx` auto-PM | yes | yes | yes | no: T6041 only; build 58's T6050 domains already run auto-PM |
| `111629e86`, `1b3259588` | G17 power state across module reload; AGX fabric tunables across deep sleep | yes | yes | yes | no: correctness |
| `3d56b828c`, `7005b20b1` | give back idle clients' render and compute pools | yes | yes | yes | no: memory |
| `8be963725` | read-only PMGR boot CLKGATE census (debugfs) | yes | yes | yes | a diagnostic for the root read in section 7 |
| `dd0af4393` | J716c: CLPC low-power GPU cap | no | yes | yes | no: active only in the low-power profile (0 mW otherwise) |
| `537db0862`, `44488f555` | J716c: SoC die limits; live FW 27 adaptive sync | no | yes | yes | no: thermal; display |
| `ca97c0daf`, `12c918e7d`, `a64621eab`, `5ee72de58`, `d82ba9172`, `4bf79e4f4`, `5a11bd2c0` | `drm/aurora`: probe PMGR adoption, PMP busy floor, PMP report, S2R | 2 of 7 | yes | yes | no: the opt-in `drivers/gpu/drm/aurora` driver, not this machine's |
| `e6360bc2e`, `f76ccfe06` | `drm/aurora` on T8122, T6031 | no | yes | yes | no: other SoCs |

`4bf79e4f4` and `12c918e7d` are the two of seven in 71.

No commit changes `ps_afr`, `ps_gfx`, `ps_gpx` or the GPU's power domains on
J716c, and none adds a J716c PMP report link. The only other change to the
shared GPU DT, `de5fff204`, renames OPP table nodes.

## 7. Why nothing is proposed

* **Dropping `apple,always-on`** is ruled out by the model (section 8). It
  gains nothing at idle and breaks the sleep commit.
* **A floor for GPX** would be a speculative register write. The boot chain's
  GPX floor is unknown here, and the ADT marks GPX critical. Upstream tried to
  lower domains the loader left clock-gated (#4939). It broke the J413 ISP
  probe and a J516s boot, and upstream now only records a census
  (`8be963725`). The census is debugfs, so it needs root and build 71 or
  later. It is the right way to read GPX's handoff word first.
* **The driver's idle hold** is already at its minimum (2 ms, no hold beyond the firmware's own).
* **Linking the GPU to `pmp-gfx`** would make the driver send PMP requests.
  * Upstream wires that on J714s, K114s and K116s, not J716c.
  * A request with the GPU off crashes the T6041 PMP
    (`t6050-peripherals.dtsi:2434-2438`).
  * It is about the PMP raising floors for GPU work, not about idle.
  * It is untested here and not proposed.
* **A battery A/B** is not needed: nothing changes.

**Optional root rows for the coordinator (read-only):**
1. The three PMGR words at idle. Expect target ACTIVE, AUTO_ENABLE set and
   PS_MIN 0 on `afr` and `gfx`, with actual 0 when the GPU is idle.
2. `gpx`'s PS_MIN and AUTO_ENABLE.

**Optional row without root (the coordinator's call, since it needs the
screen off):** the GFX mailbox rate from `/proc/interrupts` with the screen
locked or off. It gives the idle baseline that sections 4 and 5 cannot.

On build 71 or later, `apple_pmgr_boot_census` gives the boot words without
MMIO.

## 8. Policy model (`tests/test_gfx_model.py`)

The model follows build 58's code paths, not the silicon. Its assumptions,
each from the source or the DT:
* **A1, auto-PM:** an idle, auto-managed word rests at its PS_MIN, and a
  parent rests no lower than its live child.
* **A2, genpd:** an always-on domain is never powered off. Any other domain is
  powered off at late_init if unused, and in a system sleep's noirq phase once
  its devices are suspended. A device with runtime PM disabled counts as in
  use at runtime.
* **A3, sleep:** the commit stops the firmware after noirq. The driver then
  lowers GFX and raises it on wake, and a firmware-driven wake resets PS_MIN.

The invariant is that GFX, AFR and GPX are targeted ACTIVE whenever the GPU
firmware runs.

| policy | boot | idle (`afr`, `gfx`) | s2idle and deep sleep |
|---|---|---|---|
| **build 58** | raises `afr` and `gfx`, as logged | 0, 0 | invariant holds; the floor comes back after a deep wake |
| `gfx` not always-on | `afr` raised by the PMGR probe, `gfx` by the GPU's probe | 0, 0 (no gain, GPU probing before or after late_init) | **violated**: noirq powers `gfx` off with the firmware running |
| nothing always-on | `afr` and `gfx` raised by the GPU's probe | 0, 0 | **violated** |
| no DT floor (before the change) | raises them | **4, 4** (clock-gated) | holds |
| build 58, GPU unbound | raises them | 0, 0 | — |
| nothing always-on, GPU unbound | domains registered off, never written | **4, 4** (boot chain's) | — |

Build 58 also passed 500 random lifecycles (seed 58, early or late GPU probe,
work, idle, s2idle and deep sleep) with no violation, and rests at 0, 0 after
each. Three tests show that the model can fail.

## 9. Fix or diagnostic

| item | kind | state |
|---|---|---|
| `afr`, `gfx` always-on | not a leak | required by the GPU firmware, the session and the sleep commit |
| AFR/GFX power-gated floor (`apple,min-state = <0>`) | already in build 58 | the macOS setting; written at probe and after wake |
| GPU core idle-off | driver hold at its minimum | 2 ms; the firmware's native delay |
| `tools/gpuaudit.py` | **diagnostic** | 20 tests, 12 of 12 mutants caught; live result recorded |
| `tests/test_gfx_model.py` | analysis | 11 tests |
| GPX floor | open | root read first; no write proposed |
| J716c PMP report link | not proposed | untested here; performance-side |

## 10. Reproduce

From `summit/sleep/gpuidle`, outside the coordinator's quiet windows:

```
nice -n 19 bash tests/run_all.sh              # guard, tests, mutants, model, live audit; log in results/
python3 -I -B tools/gpuaudit.py               # live, read-only table (--json for facts, --no-log)
python3 -I -B tools/gpuaudit.py --facts evidence/gpuaudit-20261221-081727.json
```

CPU used: single nice-19 jobs at 08:14:01 and 08:17:27 (`run_all.sh`, about
2 s each) and two journal counts at 08:16–08:17 (under 1 s each), all inside
the 08:14–08:23 window. Everything else was file reads, `git log` and
`merge-base`. There were two `/proc/interrupts` reads, at 08:24:32 and
09:07:05; nothing ran from 08:25 to 09:06.

## 11. Files

| path | contents |
|---|---|
| `GPUIDLE.md` | this report |
| `tools/gpuaudit.py` | read-only GPU-die domain auditor (diagnostic) |
| `tests/test_gpuaudit.py`, `tests/mutate.sh` | auditor tests and mutants |
| `tests/test_gfx_model.py` | policy model |
| `tests/run_all.sh` | all checks and one live audit as one job |
| `evidence/` | kernel log lines, live audit snapshots (JSON and text), GPU mailbox interrupt samples (`irq-gfx-samples.txt`) |
| `results/` | `run_all.sh` logs |
| `build/` | mutants (scratch) |
