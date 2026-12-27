# linux-aurora kernel delta, builds 71 to 84, for J716c (MacBook Pro 16-inch, M5 Max, t6050)

Research date: 2026-12-21. This is a read-only review of public sources:

- aurora-silicon/linux, through git partial clones at the exact pins;
- aurora-silicon/alarm-aurora: PKGBUILD, `config`, `dtb-abi`, bump commits and release notes.

Nothing was built, installed or run.

Labels:

- **Confirmed**: read in source, config or commit text at the stated pin.
- **Likely**: inferred from source but not tested on hardware.
- **Unknown**: no evidence either way.

| Build | linux pin | Branch |
|---|---|---|
| 58 (running) | [84734bd0](https://github.com/aurora-silicon/linux/commit/84734bd09c79f298a478c7483a1ba611621d6964) | main, 10 Dec |
| 71 / 73 | [e5ad5200](https://github.com/aurora-silicon/linux/commit/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0) | rtb-1 |
| 76 | [b06c27f1](https://github.com/aurora-silicon/linux/commit/b06c27f1b913f0993baccfb5a29d00a80d2e64f1) | rtb-1 |
| 77 / 78 | [87d21ba7](https://github.com/aurora-silicon/linux/commit/87d21ba70286a32ecef3ab0d64bebcfa9a997ac1) | rtb-1 |
| 79 | [eaa4888e](https://github.com/aurora-silicon/linux/commit/eaa4888ea110be7d054c0d8c04de44b90971fc0d) | rtb-1 head |
| 80 | [cd1edf5a](https://github.com/aurora-silicon/linux/commit/cd1edf5a51547f79ead4f414787a96422439e01e) | main, 19 Dec |
| 82 / 83 | [9e644d8c](https://github.com/aurora-silicon/linux/commit/9e644d8c8d067413fb42a91ca4613e436794a53e) | main, 20 Dec |
| 84 | [5d87fa79](https://github.com/aurora-silicon/linux/commit/5d87fa79150ac61d161df0f5e2408d04d9a296c8) | main, 21 Dec |

## 1. Summary

1. **Confirmed. There are two separate lines.**
   - **71 to 79 are the `rtb-1` release branch.**
     - 71 is `main` at merge #6583 ([c7eccab](https://github.com/aurora-silicon/linux/commit/c7eccabbc8eed7ade3f690553421d5aa7415d522), 16 Dec) plus one revert.
     - 76, 77 and 79 add 66 commits, almost all backports.
     - For J716c, the device-tree sources of 71 and 79 differ in 5 files (+16/-50 lines), mostly the energy-model removal.
   - **80 to 84 are `main` again.**
     - 84 is 1374 commits (424 merges) ahead of 71.
     - 80 changes 10 J716c device-tree files.
     - 80, 82/83 and 84 have identical J716c device-tree sources.
2. **Confirmed. 71/73 is the only candidate with the T6050 CPU energy model.**
   - #5664 added `opp-microwatt` to every CPU OPP (38 entries), which turns on energy-aware scheduling (EAS).
   - Upstream reverted it on both branches after a game-performance regression on J714s: #6676 in rtb-1 from 76, and #6675 on main from 80.
   - 58 has no energy model. A 71 trial would therefore test a scheduler set-up that no later build keeps.
3. **Confirmed. SME visibility changes between candidates.**
   - 58 shows SME to userspace.
   - 71 to 79 hide it by default with an implicit `arm64.nosme` (#6008; kept on rtb-1 by #6809).
   - 80 to 84 show it again (#6774), as 58 does.
   - Overrides: `id_aa64pfr1.sme=2` turns SME on for 71 to 79; `arm64.nosme` hides it on 80 and later.
4. **Confirmed. 80 and later change the GPU driver on this machine.**
   - `CONFIG_DRM_AURORA=m` makes the new drm/aurora (`drm_aurora.ko`) the default for M3 and later, including M5 Max G17C.
   - drm/asahi (`aurora.ko`, the driver loaded on 58) steps aside unless told otherwise.
   - alarm-aurora moved to a new Mesa (27.0.0 aurora-agx) in the same commit, but the PKGBUILD does not enforce the pairing.
   - 82 adds M5 live-OPP validation (#6122) and adoption of the live PMGR power state (#6754).
5. **Confirmed. 80 carries known regressions that later builds fix.**
   - It has DART IOVA validation (#6868, #6913) without the follow-up fixes (#6985, #7053, #7060).
   - Those fixes restored dead internal displays on T6021 (issue #6979) and J700.
   - Build 81 was cut only to fix J700 and was never published. **Avoid 80.**
6. **Confirmed. 80 and later also change how J716c hardware is driven:**
   - CLKREQ#/ASPM L1 and L1 substates on PCIe port00 (Wi-Fi/BT) and port01 (SD reader);
   - a new built-in PMGR clock driver, I2C buses 0 and 4 to 8 enabled, and DisplayPort AUX nodes enabled;
   - T6050 secondary-cluster power-down (#6624);
   - core providers moved to earlier initcall levels (#6486). This re-lands a change that was reverted for a J700 boot hang.
7. **Confirmed. The package level is quiet.**
   - `dtb-abi` is `1` and `_aura_version` is `1.0.0b19` in every build. There are no new hooks.
   - Config changes from 71 to 84 are only these:
     - from 78: sched_ext (`SCHED_CLASS_EXT`, `EXT_GROUP_SCHED`, `EXT_SUB_SCHED` set to y);
     - from 80: `DRM_AURORA=m`, `DRM_APPLE_DPTX_AUX=m`, `COMMON_CLK_APPLE_PMGR=y` and `APPLE_MCC_PMU=y`.
   - Unchanged: page size (16K), CTXR_EXECMEM, DRM_ASAHI*, PM_*, PSTORE*, DPM_WATCHDOG, module signing and lockdown.
   - 76 adds an out-of-tree `apfs.ko`.
8. **Confirmed: no public J716c or M5 Max qualification record exists for any candidate.**
   - The bump PRs list hardware rows for other boards only, or say "not yet".
   - The 80 and 84 bump PRs state that the package had not been booted on a Mac at that pin.
   - Release notes say "Physical installation qualification is recorded separately"; no public record was found.
9. **Confirmed. These open T6050 items are unfixed in every candidate:**
   - deep sleep removes the SD reader's PCI functions while a card is mounted, risking data loss ([#7102](https://github.com/aurora-silicon/linux/pull/7102), [#6847](https://github.com/aurora-silicon/linux/issues/6847));
   - GL9755 SDR104 tuning ([#7098](https://github.com/aurora-silicon/linux/pull/7098));
   - T6050 sleep capabilities across USB/CIO ([#7070](https://github.com/aurora-silicon/linux/pull/7070)).
10. **Likely: 79 is the better next supervised trial.**
    - To move to `main`, use 84 with the Mesa from the same snapshot. 82/83 is the fallback; never use 80.
    - **Unknown:**
      - how drm_aurora behaves on J716c;
      - how ASPM behaves on the SD reader and Wi-Fi;
      - how the newly enabled DisplayPort AUX nodes interact with the local device-tree rewrite tool.

      None of these has an upstream test record.

## 2. Candidate map

| Build | Position | Testing snapshots that shipped it | J716c DT change vs previous row |
|---|---|---|---|
| 58 | main, 10 Dec | testing-20261210.1 | - |
| 71 / 73 | main at #6583 + revert of #6525 (58 to 71: 4835 commits, 1296 first-parent merges) | 20261216.7 to .13 (-71); 20261217.1 to 20261218.2 (-73, same source) | see 3.14 |
| 76 | 71 + 54 commits | 20261218.3 to .6 | energy model removed; SoC-die trips; SEP handoff version |
| 77 / 78 | + 4 | 20261218.7 to .8 (-77); 20261219.1 to .6 (-78, same source, sched_ext config) | none |
| 79 | + 8 (rtb-1 head) | 20261219.7 to 20261220.2 | `apple,iomfb-surfaces`; ISP to ANE link |
| 80 | 71 + 883 commits, minus the revert | 20261220.3 to .5 | large (section 3.1) |
| 82 / 83 | + 321 | 20261220.6 (-82); 20261220.7 to 20261221.2 (-83, same source rebuilt) | none |
| 84 | + 170 | 20261221.3 to .5 | none |

Builds 72, 74, 75 and 81 were never published.

- **72** was 71 plus one DT-only commit for J773g, the M4 Mac mini ([#6670](https://github.com/aurora-silicon/linux/commit/bcb9601b22841fc35d6672bb6642351d2605dbf4)). It was withheld after an M4 Mac mini reset during a deep-sleep cycle; the stop-ship note says the cause was "not isolated yet" ([0218dc7](https://github.com/aurora-silicon/alarm-aurora/commit/0218dc7b85aa078f93cbbbf03b52238d3c5ec2d9)). The only code delta is a t8132-j773g file, so it is Likely irrelevant to J716c. It does not separate 71 from 79.
- **81** was replaced by 82 to fix the J700 display regression.

Step comparisons:

- [71...79](https://github.com/aurora-silicon/linux/compare/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0...eaa4888ea110be7d054c0d8c04de44b90971fc0d)
- [79...80](https://github.com/aurora-silicon/linux/compare/eaa4888ea110be7d054c0d8c04de44b90971fc0d...cd1edf5a51547f79ead4f414787a96422439e01e)
- [80...82](https://github.com/aurora-silicon/linux/compare/cd1edf5a51547f79ead4f414787a96422439e01e...9e644d8c8d067413fb42a91ca4613e436794a53e)
- [82...84](https://github.com/aurora-silicon/linux/compare/9e644d8c8d067413fb42a91ca4613e436794a53e...5d87fa79150ac61d161df0f5e2408d04d9a296c8)

### Side by side

| | 71/73 | 79 | 80 | 82/83 | 84 |
|---|---|---|---|---|---|
| GPU driver bound by default | drm/asahi `aurora.ko` (as 58) | drm/asahi `aurora.ko` | drm/aurora `drm_aurora.ko` | drm/aurora | drm/aurora |
| CPU energy model (EAS) | yes (58: no) | no | no | no | no |
| SME visible to userspace | no (58: yes) | no | yes | yes | yes |
| SoC-die thermal trips (100/110 °C) | no | yes | yes | yes | yes |
| ASPM/CLKREQ on SD reader and Wi-Fi | no | no | yes | yes | yes |
| T6050 cluster power-down (#6624) | no | no | yes | yes | yes |
| Earlier initcall levels (#6486) | no | no | yes | yes | yes |
| DART IOVA validation | no | no | yes, without fixes | yes, with fixes | yes, with fixes |
| M5 live GPU OPP check (#6122) | n/a | n/a | no | yes | yes |
| G17 mailbox RX blackout fix (#7119) | no | no | no | no | yes |
| Public J716c hardware row | none | none | none | none | none |

## 3. Per-area changes

DT paths below are under `arch/arm64/boot/dts/apple/`.

### 3.1 Device tree (`t6050-j716c.dtb`; the include set is 37 source files)

| Step | Change for J716c | Source | Label |
|---|---|---|---|
| 71 to 76 | All 38 `opp-microwatt` entries removed from the CPU OPP tables (energy model reverted). The OPP frequencies are unchanged: M cluster 16 states, 300-4380 MHz; P cluster 21 states, 300-4608 MHz. | [t6050-base.dtsi @71 L151](https://github.com/aurora-silicon/linux/blob/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0/arch/arm64/boot/dts/apple/t6050-base.dtsi#L151), [#6676](https://github.com/aurora-silicon/linux/commit/41cb8c9f5cccdff34af502c6a325f3c2d807c02d) | Confirmed |
| 71 to 76 | `smc_hwmon` gains `apple,soc-die-passive-millicelsius = <100000>` and `apple,soc-die-hot-millicelsius = <110000>`. These are absent at 71. | [t6050-die0.dtsi @79 L123](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-die0.dtsi#L123), [#6792](https://github.com/aurora-silicon/linux/commit/8cdb120cd0efab16b05fcbdba9983618f2ab8b48) | Confirmed |
| 71 to 76 | SEP node gains `aurora,sep-handoff-version = <1>` | [t6050-peripherals.dtsi @79 L3691](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-peripherals.dtsi#L3691), [#6705](https://github.com/aurora-silicon/linux/commit/4a982e6d8ff7fd9221248cef25a10383c422fe88) | Confirmed |
| 76 to 77 | none | - | Confirmed |
| 77 to 79 | `apple,iomfb-surfaces = <1 1 0 0>` on dcp and dcpext0-3 (the explicit form of the old default); ISP gains `apple,ane = <&ane0>` | [#6802](https://github.com/aurora-silicon/linux/commit/cc7ed0b6b1be597e19c22f916df1e979cf22a17b), [#6823](https://github.com/aurora-silicon/linux/commit/5acaf09ddbede216ed0851bb9071e8f06ec486b6) | Confirmed |
| 79 to 80 | pcie0 gains `pinctrl-0 = <&wifi_clkreq_pins &sd_clkreq_pins>`. `supports-clkreq` is set on port00 (Wi-Fi/BT) and port01 (SD reader). GPIO 76/77 are removed from `gpio-reserved-ranges` and muxed as CLKREQ#. | [t6050-j716c.dts @84 L112](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L112), [L122](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L122), [L219](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L219), [L351](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L351), [#6512](https://github.com/aurora-silicon/linux/commit/3a56344f6d744fe933d1070d4d2a35bf76fee08b) | Confirmed |
| 79 to 80 | The board file repeats the same die trips in `&smc_hwmon` (100/110 °C). Fan nodes with `apple,fan-manual-control` are unchanged. | [t6050-j716c.dts @84 L245](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L245) | Confirmed |
| 79 to 80 | CLPC `apple,low-power-gpu-cap` | [t6050-j716c.dts @84 L504](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L504) | Confirmed |
| 79 to 80 | Internal-panel DCP gains `apple,fw27-vrr-live` | [t6050-j716c-gpu-panel.dtsi @84 L46](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c-gpu-panel.dtsi#L46) | Confirmed |
| 79 to 80 | `apple,ane-cpu-opp` moves from the 3648 MHz to the 4188 MHz P-cluster OPP | [t6050-die0.dtsi @84](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-die0.dtsi) | Confirmed |
| 79 to 80 | `ps_global_aux_hpd_0/1` and `dptx0_aux`/`dptx1_aux` (`apple,t6050-dptx-aux`) change from disabled to enabled, with IRQs 2336/2337, resets and `apple,ufp-endpoint` 5/6 | [t6050-peripherals.dtsi @84 L2603](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-peripherals.dtsi#L2603) | Confirmed |
| 79 to 80 | I2C0/4/5/6/7/8 and their power domains are enabled. Their clocks move to `&clkref` and the `ps_sio` power domain is dropped. The PMGR clocks node is enabled for the new built-in clock driver. | same file | Confirmed |
| 79 to 80 | Speaker-amp buses i2c1/i2c3 run at 375 kHz | [t6050-sn012776-speakers.dtsi @84](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-sn012776-speakers.dtsi), [#6596](https://github.com/aurora-silicon/linux/commit/f339f1415732d0136aa88a26c8d754846d23ba62) | Confirmed |
| 79 to 80 | The sleep wake-order and clock-gating block moves from t6050-j716c-sleep-full.dtsi into the new t6050-sleep-wake-clocks.dtsi. The content is identical after whitespace normalisation. | [t6050-sleep-wake-clocks.dtsi @84](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-sleep-wake-clocks.dtsi) | Confirmed |
| 79 to 80 | Keyboard-backlight label renamed to `kbd_led` | t6050-kbd-backlight.dtsi | Confirmed |
| 80 to 84 | No change in any of the 37 files | - | Confirmed |
| all | The GPU OPP table is an all-zero placeholder that the loader fills from the ADT | [t6050-gpu-g17c.dtsi @84 L66](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-gpu-g17c.dtsi#L66) | Confirmed |

#### Nodes the local DT rewrite tool touches

| Item | 71 | 79 | 80 to 84 | Assessment |
|---|---|---|---|---|
| `apple,thunderbolt-drom` | 3 placeholders `[00]` in [t6050-acio.dtsi L71](https://github.com/aurora-silicon/linux/blob/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0/arch/arm64/boot/dts/apple/t6050-acio.dtsi#L71) (also L181, L291); 2 full DROMs in t6050-j716c-left-usb4.dtsi (L561, L1022); 1 on `&acio2_nhi` in t6050-j716c.dts (L335), commented "This unit's host DROM" | same lines | same; j716c.dts entry at [L357](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c.dts#L357) | Confirmed: the removal targets are unchanged |
| dcpext0-3 | defined in die0/peripherals; board references in j716c-display, left-usb4, max-atc2, sleep-devices | same, plus `apple,iomfb-surfaces` | same as 79 | Confirmed: same labels and files |
| `dptx0_aux`, `dptx1_aux` | present, `status = "disabled"` | present, disabled | enabled | Unknown: if the tool disables only the dcpext nodes, these external-display AUX nodes still probe on 80 and later |
| port01 (SD) and port00 (Wi-Fi) | no `supports-clkreq` | none | `supports-clkreq` | Likely: deleting the property in the rewritten DTB restores the 79 behaviour (ASPM off), per [pcie-apple.c @84 L5397-L5410](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/pci/controller/pcie-apple.c#L5397) |

### 3.2 CPU: OPP tables, energy model, cpufreq/cpuidle, SME

| Change | Pins | Source | Relevance for J716c | Label |
|---|---|---|---|---|
| CPU energy model (EAS under schedutil) | 71/73 only | added [#5664](https://github.com/aurora-silicon/linux/commit/bbc04132083f1b6cbce170e40a5bdd04b530e453); reverted [#6676](https://github.com/aurora-silicon/linux/commit/41cb8c9f5cccdff34af502c6a325f3c2d807c02d) (rtb-1) and [#6675](https://github.com/aurora-silicon/linux/commit/28476021ff76dbb2dc9ee009655a6b541fb5912b) (main) | Reverted for a game-performance regression on J714s. Not in 58. | Confirmed |
| SME hidden on Apple CPUs that have SME but no SVE (implicit `arm64.nosme`) | 71 to 79 | [#6008](https://github.com/aurora-silicon/linux/commit/43fb161a4dd29742264b98a02d0f108de65ae3de); rtb-1: [#6775](https://github.com/aurora-silicon/linux/commit/fabc832758e90908f4fb75c1e1db389502d03e68), then reverted by [#6809](https://github.com/aurora-silicon/linux/commit/b06c27f1b913f0993baccfb5a29d00a80d2e64f1); code at [idreg-override.c @79 L486](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/kernel/pi/idreg-override.c#L486) | Behaviour change from 58. It avoids SIGILL in Electron before 45, Widevine and .NET. | Confirmed |
| SME visible again | 80 to 84 | [#6774](https://github.com/aurora-silicon/linux/commit/1dc23dca2f0a23544ccb96e5b483b50636c1f9ce) | Same as 58 | Confirmed |
| Dynamic power-down of T6050 secondary CPU clusters through spin-table hooks; cluster state reconciled across deep S2R | 80 to 84 | [#6624](https://github.com/aurora-silicon/linux/commit/1567088ed504eb019c4364a1446c13f859f1dfa6) (`smp_spin_table.c` +222) | New CPU hotplug/idle path on this exact SoC | Confirmed (code); Unknown (behaviour) |
| ANE CPU OPP pin moved from 3648 to 4188 MHz | 80 to 84 | DT, 3.1 | ANE work may raise P-cluster clocks | Confirmed |
| Fix for ANE boost cpufreq-policy use-after-free | 80 to 84 | [#6993](https://github.com/aurora-silicon/linux/commit/2d25ce02702205454be7e5a01cb72c0dcab06077) | apple ANE driver | Confirmed |
| `drivers/cpufreq`, `drivers/cpuidle` | no change from 71 to 84 | - | `ARM_APPLE_SOC_CPUFREQ=m` and `ARM_APPLE_CPUIDLE=y` unchanged | Confirmed |

### 3.3 Suspend, sleep controller, PM ordering

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| Core providers register before `device_initcall`: pmgr-pwrstate at subsys_initcall_sync; mailbox, DART, SART, GPIO/pinctrl and sleep at fs_initcall; macsmc at fs_initcall_sync | 80 to 84 | [#6486](https://github.com/aurora-silicon/linux/commit/e444c545bab93a4f1185da353c0f4b4c74b175eb), a re-land after [#6481](https://github.com/aurora-silicon/linux/commit/b4294bb4afcd7fdee02b3903a837ce4265e60677) reverted it for a J700 boot hang | Changes boot probe order on every Apple SoC | Confirmed; Unknown on J716c |
| Sleep controller (built in): sleep.c +524 and sleep-t6050.h +1271 lines | 80 to 84 | [79...80](https://github.com/aurora-silicon/linux/compare/eaa4888ea110be7d054c0d8c04de44b90971fc0d...cd1edf5a51547f79ead4f414787a96422439e01e) | The T6050 S2R path is reworked | Confirmed (size) |
| Deep sleep is vetoed when the S2R mailbox is lost, falling back to s2idle | 80 to 84 | [#6952](https://github.com/aurora-silicon/linux/commit/7745d26cbc0134666af7fd123fbd44483062ef50) | The trigger is a cold hibernate restore, and `HIBERNATION=n` here, so the effect is marginal | Confirmed |
| PCIe INTMSK quiesce during sleep | 82 to 84 | [#6973](https://github.com/aurora-silicon/linux/commit/23d02feb0c508ad4e0ac2f6775fd08fb665a814d) | | Confirmed |
| Deep sleep on by default on binned T6050 (15-core M5 Pro) | 80 to 84 | [#6848](https://github.com/aurora-silicon/linux/commit/0a5b8e018c82f294e299efc1ff245d438ad92e30) | The M5 Max is not that SKU | Likely no effect |
| AOP audio s2idle: LPAI IRQ lock (80), HPAI re-gate (82); ADMAC hardware pointer after a lost resume (80) | 80/82 to 84 | [#6914](https://github.com/aurora-silicon/linux/commit/70b472d0b4c7e41dbe2d268a640ba8f9252ca257), [#6965](https://github.com/aurora-silicon/linux/commit/687766f32efcc1c88acda2c7d6404ec389c7c4c1), [#6936](https://github.com/aurora-silicon/linux/commit/604f6b7a93698495b78ec15e4b0610185309ed90) | The aop* and apple_admac modules are loaded | Confirmed |
| T6050 deep sleep removes the SD reader's PCI functions | open in all candidates | [#7102](https://github.com/aurora-silicon/linux/pull/7102) | Unmount SD cards before sleeping | Confirmed (open) |
| No sleep-controller driver changes in rtb-1 (71 to 79) | - | 71...79 | | Confirmed |

### 3.4 GPU (drm/asahi `aurora.ko` vs drm/aurora `drm_aurora.ko`)

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| Only drm/asahi is built; drm/aurora does not exist in the tree | 58 to 79 | asahi.config `# CONFIG_DRM_AURORA is not set` | 79 keeps today's driver. drm/asahi changes: 71 to 76 G16-only, none from 76 to 79. | Confirmed |
| `DRM_AURORA=m`; drm_aurora binds M3 and later including G17C, and drm/asahi steps aside (`aurora.g15_plus_support` default -1 = yield) | 80 to 84 | [#6910](https://github.com/aurora-silicon/linux/commit/e2489091b8392593b370af014ab8167fc7c1cb44); [asahi_core.rs @84 L297](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/gpu/drm/asahi/asahi_core.rs#L297); [aurora_core.rs @84 L69](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/gpu/drm/aurora/aurora_core.rs#L69); [Kconfig @84](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/gpu/drm/aurora/Kconfig) | Different GPU kernel driver from 58 | Confirmed |
| Mesa 27.0.0 aurora-agx (8cbfbe74) bumped together with the 80 kernel | 80 to 84 | alarm-aurora [a853df5](https://github.com/aurora-silicon/alarm-aurora/commit/a853df5cfbdc67304b1b4859227a70b32999c001) | The PKGBUILD has no Mesa constraint | Confirmed (pairing); Unknown (old Mesa with a new kernel) |
| drm_aurora validates M5 live DT GPU OPP tables and refuses incomplete ones. Before this, drm_aurora on K114s crashed the M5 firmware. | 82 to 84 | [#6122](https://github.com/aurora-silicon/linux/commit/9608c6ff16b826c45059ffc6a008e8f4cd7d7771) | J716c's GPU OPPs are loader-filled. 80 has no guard. | Confirmed; Likely relevant |
| drm_aurora adopts the live PMGR state at probe; Tier 3 S2R; CPU placement of submissions | 82 to 84 | [#6754](https://github.com/aurora-silicon/linux/commit/941981e1df0837e43adf6cb9ffcc0fa8e12788e7), [#6795](https://github.com/aurora-silicon/linux/commit/53849a959cbafe80a650ab10c76cac741d450023), [#6116](https://github.com/aurora-silicon/linux/commit/7d9ca5c62c0fe92f740367e8810b9d3a3b3a50f8) | | Confirmed |
| Port batch 2 (including an SG seek index), plus its fix for stale GPU PTEs after a page release | 84 only (the code is absent in 80 and 82) | [#6102](https://github.com/aurora-silicon/linux/commit/af761a9ef2d92ba54a75e4e75777335ed098d21e), [#7105](https://github.com/aurora-silicon/linux/commit/1c40b79af86da2209d79fb1a4b6763befeb540d7) | New code in 84, landed a day before the pin | Confirmed |
| Tier 3 active-slot race that stranded fences (stalls over 5 s) | fixed in 84 | [#7160](https://github.com/aurora-silicon/linux/commit/9364808998af5ba26ef2314a9ce01ea0855bbdc6) | | Confirmed; Unknown whether G17C uses that path |
| Firmware-version gate that keeps older M3/M4 firmware on drm/asahi | 84 | [#7156](https://github.com/aurora-silicon/linux/commit/81e46c647854b4ae195f86fd16484f95ca6eb102) | Does not cover M5 | Likely no effect |
| G17 GPU mailbox: 1-2 ms RX blackout per completion burst (the commit names T6050) | present in 71 to 83; fixed in 84 | [#7119](https://github.com/aurora-silicon/linux/commit/aba54ff3b95bf9ba5db0fe87b130eb065024fce8) | GPU throughput | Confirmed |
| Escape hatch on 80 and later: `drm_aurora.g15_plus_support=0 aurora.g15_plus_support=1` | - | parameter code above | Keeps drm/asahi on G17C. Untested on J716c; whether the new Mesa works with drm/asahi is Unknown. | Likely |

### 3.5 Display, DCP hand-off, DART

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| DPMS early-restart fix | 76 to 79 (backport); 80 to 84 | [#6724](https://github.com/aurora-silicon/linux/commit/cac69613df885c5568cfe07be93106b4e301f2b9), [#6636](https://github.com/aurora-silicon/linux/commit/83a914b881b8eeebb464d0ae30cf2f1c600230af) | appledrm | Confirmed |
| Scanout DART ordering | 76 to 79; 80 to 84 | [#6760](https://github.com/aurora-silicon/linux/commit/a19890ba7be9b1dac3869c4552224ddf34c1a5b7), [#6685](https://github.com/aurora-silicon/linux/commit/6893f5ec0a9961f0105320c62ad7d64c5dbe2989) | | Confirmed |
| iBoot DRM / iomfb hand-off code (`iboot_drm` +828 lines) | 76 and later | [71...79](https://github.com/aurora-silicon/linux/compare/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0...eaa4888ea110be7d054c0d8c04de44b90971fc0d) | Bootloader-to-DCP hand-off path | Confirmed (code); Unknown (effect) |
| Rejects unsupported H17P scanout | 77 to 79 only | [#6817](https://github.com/aurora-silicon/linux/commit/87d21ba70286a32ecef3ab0d64bebcfa9a997ac1) | MacBook Neo | Likely no effect |
| drm/apple rework: iomfb +1660, plane +1479, dcp.c +598, dcp-indicator +978; new prc-cal and dptx-aux | 80 to 84 | 79...80 | appledrm is this machine's display driver | Confirmed (size) |
| fw27 external flip latch; live VRR flag on the internal panel | 80 to 84 | [#6997](https://github.com/aurora-silicon/linux/commit/6958588a432d7e179c6d5ff27b9969f75db851f8); DT 3.1 | | Confirmed |
| DART IOVA prefix validation | 80 to 84 | [#6868](https://github.com/aurora-silicon/linux/commit/62e2f5da4d6af971e9d24a4b13850f326f29b1f6), [#6913](https://github.com/aurora-silicon/linux/commit/02f0287188870fc0737f38d15dce6a8396ad5e75) | Killed internal displays on T6021 ([#6979](https://github.com/aurora-silicon/linux/issues/6979)) and J700 | Confirmed |
| DART fixes for the above | 82 to 84 | [#6985](https://github.com/aurora-silicon/linux/commit/7b5816206292274c006ca33488b5e4958d5e8ade), [#7053](https://github.com/aurora-silicon/linux/commit/bd2acb53828e3e7573bd9dff6e91d1742d235275), [#7060](https://github.com/aurora-silicon/linux/commit/59c2cf2afa2f94a8cf035aa9ed0b499d6f0cce72) | 80 lacks them | Confirmed |
| J716c DCP DARTs use a 1 TiB `apple,dma-range`. The aura sources (b19, b20, b23) write T6050 DCP `iommu-addresses` in alias form (1 TiB + DVA). | all | t6050-j716c-display.dtsi; aura `kboot_display_handoff.c` | The T6021 low-address failure Likely does not apply. The J700 runtime low-IOVA case is unverified for T6050. | Likely / Unknown |
| Refuses a cursor over a primary plane whose X byte would blend as alpha (the 84 pin itself) | 84 | [#7095](https://github.com/aurora-silicon/linux/commit/5d87fa79150ac61d161df0f5e2408d04d9a296c8) | | Confirmed |

### 3.6 PCIe: SD reader (GL9755) and Wi-Fi/BT

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| T6050 ASPM L1/L1 substates, Clock PM and APPCLK/REFCLK gating on `supports-clkreq` ports; ports without the property keep ASPM off | 80 to 84 | [#6510](https://github.com/aurora-silicon/linux/commit/9781eaeff64f7097a9d9ab0fa23e6cbb81c7ce76); [pcie-apple.c @84 L3290](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/pci/controller/pcie-apple.c#L3290) | The SD reader and Wi-Fi now idle in L1.x. The `PCIEASPM_DEFAULT` policy is unchanged. | Confirmed (code); Unknown (stability) |
| J716c DT wires CLKREQ# for both ports | 80 to 84 | [#6512](https://github.com/aurora-silicon/linux/commit/3a56344f6d744fe933d1070d4d2a35bf76fee08b) | | Confirmed |
| Centauri (T6050 Wi-Fi) ASPM, including after a rescan | 80 to 84 | [#6511](https://github.com/aurora-silicon/linux/commit/2ec7350bb5865a1eacae924ea99c0a94361662b9), [#6845](https://github.com/aurora-silicon/linux/commit/73a2ead50aae58ff06231084813d55cc753795f9) | `apple_centauri_t6050` is loaded | Confirmed |
| Wake requests forwarded through the standalone MSI domain | 77 to 79; the equivalent is on main | [#6827](https://github.com/aurora-silicon/linux/commit/e992a1e2cf4b0439992974f5d1649a246460c8eb) | | Confirmed |
| T8103/T600x noirq resume | 76 to 79 | [#6738](https://github.com/aurora-silicon/linux/commit/28b54f31ba1c028b61660b447df53dce9414f8f9) | Not T6050 | Likely no effect |
| Release of bridge BARs for resizable BAR | 82 to 84 | [#6711](https://github.com/aurora-silicon/linux/commit/b2d60cc30de5763a888b619b024669ea0a89aeda) | | Confirmed |
| `drivers/mmc` | no change from 71 to 84 | - | The SDR104 tuning fallback is still open ([#7098](https://github.com/aurora-silicon/linux/pull/7098)) | Confirmed |
| Brcmfmac use-after-free (named in the 84 bump PR) | 84 | [#7109](https://github.com/aurora-silicon/linux/commit/2bb9d4a6da09cd651c25a918950a8909e84bee4d) | brcmfmac is not loaded on this machine | Confirmed: not relevant |

### 3.7 NVMe, SART, btrfs

| Change | Pins | Source | Label |
|---|---|---|---|
| NVMe T6050 shutdown in suspend_late | 71 and later (merged between 58 and 71) | [#3780](https://github.com/aurora-silicon/linux/commit/0d0e845c6900b70228abeefc0e8a2c345afec65a) | Confirmed |
| nvme-apple: double genpd detach and use-after-free on dead-controller removal | 80 to 84 | [#6915](https://github.com/aurora-silicon/linux/commit/58204d6fa6f5dab686372e87a72ac73a2cca740b) | Confirmed |
| Inline-crypto TCB tests and SEP-to-logon-key helpers. These are KUnit or private, with no runtime interface. | 82 to 84 | [#7066](https://github.com/aurora-silicon/linux/commit/5c80a7dacb677a4d5ca3a2511bdeb26d04028fd8), [#7069](https://github.com/aurora-silicon/linux/commit/9e644d8c8d067413fb42a91ca4613e436794a53e), [#7144](https://github.com/aurora-silicon/linux/commit/55f72c645d02dc597810c39ddfb7ab81e4690ee9) | Confirmed |
| Unsupported wrapped key sizes rejected without a warning | 84 | [#7161](https://github.com/aurora-silicon/linux/commit/5807c64cfde373862b1b852611a8bf9481d3f3af) | Confirmed |
| `apple-sart` +13 lines | 80 to 84 | 79...80 | Confirmed (size only) |
| `fs/btrfs` | no change from 71 to 84 | - | Confirmed |

### 3.8 SMC, battery, power, thermal, fans

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| SoC-die thermal trips | 76 to 79 (rtb-1); 80 to 84 (main) | [#6792](https://github.com/aurora-silicon/linux/commit/8cdb120cd0efab16b05fcbdba9983618f2ab8b48), [#6791](https://github.com/aurora-silicon/linux/commit/c6e580b79a4557e38ced0cd5b5e9927536e0f5f2) | 71 has no passive/hot trip for `macsmc_soc_die` | Confirmed |
| macsmc hwmon: fan ownership and warm relock; die-temperature cache and polling | 80 to 84 | [#6630](https://github.com/aurora-silicon/linux/commit/8346d74591a6ada6328b503b3dd9377abcad7ecf), [#6819](https://github.com/aurora-silicon/linux/commit/0b6c2ca761e56ee0970df3fe35f3b2cedd7ff41f) | J716c uses manual fan control | Confirmed |
| macsmc-power reports "discharging" when no power reaches the charger | 84 | [#7077](https://github.com/aurora-silicon/linux/commit/ca4e44806f07b1b786295203421e80b113fa3f7e) | battery status | Confirmed |
| macsmc-input reads the lid-wake settle time from DT | 84 | [#7073](https://github.com/aurora-silicon/linux/commit/261a8dc2751f3dca8a556d93bd948573fbe477cb) | No J716c DT change | Confirmed |
| CLPC soft-caps system power to the adapter limit at low battery; J716c `apple,low-power-gpu-cap` | 84; 80 to 84 | [#7132](https://github.com/aurora-silicon/linux/commit/9cdb2439f5ed6e0974294af2f8e28fb2e90b1403) | | Confirmed |
| Open issue: J714c (14-inch M5 Max) fans stay at minimum | open | [#7194](https://github.com/aurora-silicon/linux/issues/7194) | J716c's DT already has the `apple,fan-manual-control` that J714c lacks | Likely not affected |

### 3.9 Audio and the macaudio "Speaker Protection Interface"

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| macaudio: OF node references released on unwind (80). Waits for card power on volume writes, and cancels unowned-speaker work during PM (82). | 80/82 to 84 | [#6876](https://github.com/aurora-silicon/linux/commit/8fe3c8626ae57431f2a3e3a6627525e2a9ac30e3), [#7002](https://github.com/aurora-silicon/linux/commit/536ff7aec0a93d48f39fed1642eff03c06802bd1) | Speaker Protection lease semantics are unchanged; robustness only | Confirmed |
| tas2764 no longer sleeps through each grouped amp's ramp-down; amp I2C at 375 kHz | 80 to 84 | [#6697](https://github.com/aurora-silicon/linux/commit/211cfb96da2c7a473958f4e16c9c6ccc0eae39f0), [#6596](https://github.com/aurora-silicon/linux/commit/f339f1415732d0136aa88a26c8d754846d23ba62) | Faster speaker start | Confirmed |
| `mca.c` rework (+120 lines) | 82 to 84 | 80...82 | | Confirmed (size) |
| cs42l84 PLL pre-divider for 88.2 kHz | 84 | [#7116](https://github.com/aurora-silicon/linux/commit/5783fa63ccb602d9ea3b997a279ed750a459bf96) | Headphone codec (`snd_soc_cs42l84` is loaded) | Confirmed |
| Package: `aurora-audio>=4.1.aurora2-12` and the `speakerguardd-v2<1.0.0alpha.2-19` conflict | unchanged | PKGBUILD | | Confirmed |

### 3.10 USB, Thunderbolt, Type-C

| Change | Pins | Source | Relevance | Label |
|---|---|---|---|---|
| tipd I2C async probe | reverted in 71 to 79 (the 71 pin is the revert, after a J473 boot failure); kept on main with "defer before probing hardware and serialize i2c probes" in 80 to 84 | [#6525](https://github.com/aurora-silicon/linux/commit/3bbdbb4c0e3c16b251fb4e48cf8e43179d1d1d20), [revert](https://github.com/aurora-silicon/linux/commit/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0), [#6610](https://github.com/aurora-silicon/linux/commit/af2dc1e55a77395244ab8895c967bfa2c149215d) | J716c's PD controllers are on SPMI, using `sn201202x` built from spmi.o ([Makefile @84 L12](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/usb/typec/tipd/Makefile#L12); [left-usb4 hpm0](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/arch/arm64/boot/dts/apple/t6050-j716c-left-usb4.dtsi#L3)), so the I2C path probably does not run here. The shared core's `tipd_suppliers_ready()` deferral does apply on 80 and later. | Likely |
| macsmc/tipd ADT wake reasons and sleep-ssps DT for J700/J413/J415/J314/J316/J514s | 77 to 79 only | [#6805](https://github.com/aurora-silicon/linux/commit/2644170044f60a64a44327eec708677b410153d9) | Not J716c | Likely no effect |
| Thunderbolt (~600 lines), display crossbar (+556), tipd (about +130 including tests); 14 files, +1320/-164 in total | 80 to 84 | 79...80 | `thunderbolt`, `thunderbolt_apple` and `mux_apple_display_crossbar` are loaded | Confirmed (size) |

### 3.11 SEP and Touch ID

| Change | Pins | Source | Label |
|---|---|---|---|
| SEP hand-off version 1 (DT) and the SEP attestation backport | 76 and later | [#6705](https://github.com/aurora-silicon/linux/commit/4a982e6d8ff7fd9221248cef25a10383c422fe88) | Confirmed |
| SEP: bio verify (82); no-enrolment log (84); refused-identity hint (84); xART APFS key-ID bits (84) | 82/84 | [#7015](https://github.com/aurora-silicon/linux/commit/da41fa6145e137d24e61f7623f7262d181b4210e), [#7096](https://github.com/aurora-silicon/linux/commit/7634b4fc2ac29e696a01cec9d942a814d0f122f4), [#7149](https://github.com/aurora-silicon/linux/commit/1184493536d2cbc523d2008bff6b384007972d30), [#7134](https://github.com/aurora-silicon/linux/commit/8194fb32e9f884934f68ac3bfe8476dff24af960) | Confirmed |
| T8152 SEP DART hand-off (the 79 pin) | 79; 80 to 84 | [#6949](https://github.com/aurora-silicon/linux/commit/eaa4888ea110be7d054c0d8c04de44b90971fc0d) | Confirmed; T8152 only |

### 3.12 Watchdog

There are no changes in `drivers/watchdog` from 71 to 84, and `APPLE_WATCHDOG=y` is unchanged (**Confirmed**).

### 3.13 Reverts, withheld builds, regression fixes

| Item | Where | Note |
|---|---|---|
| Revert of tipd I2C async probe (J473 boot failure) | 71 pin; rtb-1 only | main fixed it with #6610 instead |
| Revert of the T6050 energy model | 76 and later (#6676); 80 and later (#6675) | Performance regression on J714s |
| Revert of SME-on for rtb-1 | 76 to 79 (#6809) | Electron before 45 hits SIGILL |
| Revert of the initcall reorder (#6481, J700 boot hang); re-landed as #6486 | revert between 58 and 71; re-land in 80 and later | Boot-order risk in 80 and later |
| Revert of async probe #6324 ([#6400](https://github.com/aurora-silicon/linux/commit/74ef1ccab97a4d984d6e19297a44cb625c20045a)) | between 58 and 71 | |
| 72 withheld (M4 Mac mini reset in deep sleep) | J773g DT only | Cause not isolated |
| 81 withheld (J700 DCP low IOVAs rejected with -ERANGE, so appledrm and the backlight did not register) | fixed by #7053 in 82 | 80 has the bug |
| [#6985](https://github.com/aurora-silicon/linux/commit/7b5816206292274c006ca33488b5e4958d5e8ade) fixes issue [#6979](https://github.com/aurora-silicon/linux/issues/6979) (J414c internal display dead after #6868) | 82 and later | 80 has the bug |
| #7105 fixes a bug introduced by #6102 | both only in 84 | |
| #7160 fixes #7155 (Tier 3 fence stall) | 84 | |

### 3.14 58 to 71: what a 71 trial exercises first

There are 4835 commits and 1296 first-parent merges. Items that matter for this machine:

| Item | Source | Label |
|---|---|---|
| CPU energy model (EAS), later reverted | [#5664](https://github.com/aurora-silicon/linux/commit/bbc04132083f1b6cbce170e40a5bdd04b530e453) | Confirmed |
| SME hidden by default | [#6008](https://github.com/aurora-silicon/linux/commit/43fb161a4dd29742264b98a02d0f108de65ae3de) | Confirmed |
| cpufreq: no-op unpark no longer arms a 1 ms timer (J716c idle wakeups) | [#6535](https://github.com/aurora-silicon/linux/commit/9f56921f3719026e59ab3e338b811bfc54afb211) | Confirmed |
| M5 CPU topology | [#6044](https://github.com/aurora-silicon/linux/commit/7af7aabc2b4d3f5c107086165a32d0b5f2837518) | Confirmed |
| SD reader described for J716c (shared dtsi) | [#2291](https://github.com/aurora-silicon/linux/commit/a13c785f1b6d34b8e6dcd827530ec32cebf8adb2) | Confirmed |
| Boot NOR qspi and nvram on J714/J716; qspi dual-IO | [#6548](https://github.com/aurora-silicon/linux/commit/6f0099cc6c344d0a84366d407e834074b96a0cec), [#6459](https://github.com/aurora-silicon/linux/commit/f86f7c4056ff9d285b129fbd3f6143092b18b2b0) | Confirmed |
| AIC timebase on M5 | [#6574](https://github.com/aurora-silicon/linux/commit/1df17cb57131af047e6764346fbd1fe9ba5a5bf4) | Confirmed |
| T6050 idle power domains | [#6533](https://github.com/aurora-silicon/linux/commit/5fd7768dd8e3acb3878d558b1db88a84acb8bd03) | Confirmed |
| SMC thermal protection (mTPL, CPU die cooling) | [#4857](https://github.com/aurora-silicon/linux/commit/b816365fdfbc18b30b5a5ab7c264fced0b8c5ece) | Confirmed |
| T6050 sleep: deep-sleep guards, I/O sleep gates, CIO sleep; USB3 kept in deep sleep; USB DARTs live across sleep | [#2070](https://github.com/aurora-silicon/linux/commit/bf2be388842e85c33b93f5584318bb83dfbc385e), [#2441](https://github.com/aurora-silicon/linux/commit/58ac5e364751c473f83e9f668df365872e15d5ba), [#5053](https://github.com/aurora-silicon/linux/commit/d82042a6bb9a650c25280587ae509c95005580a0), [#3787](https://github.com/aurora-silicon/linux/commit/b4090ca9247b0c68adcee1046c7acc4d4487cc10), [#1699](https://github.com/aurora-silicon/linux/commit/19c022a5e648dbe1a0736bd8bce3a86bd89384ba) | Confirmed |
| Async suspend for coprocessors; DCP external ADMA in deep sleep | [#6425](https://github.com/aurora-silicon/linux/commit/9c689c8b59959ab5bbaa3526accda78bd39e2674), [#6408](https://github.com/aurora-silicon/linux/commit/72e192d4fc87a89b1133b21d08f229d355266f94) | Confirmed |
| PCIe: T6050 L2 shutdown timeout, front MSI; WoWLAN; BT s2idle wake | [#6323](https://github.com/aurora-silicon/linux/commit/3e87ca760171a6d70a9d92ddccbc7f53e551ee51), [#5807](https://github.com/aurora-silicon/linux/commit/74828416fda3cd7d84efa9f4979070ca1854a740), [#6328](https://github.com/aurora-silicon/linux/commit/056833b997769ce901739eeb11158ab641b0fc1a), [#5665](https://github.com/aurora-silicon/linux/commit/6159a40bacb495a510fb400980d989959c3a3a57) | Confirmed |
| DCP T6050 SKU gates; drm/asahi matches `agx-t6050`; M5 Max GPU firmware 27.2 | [#6502](https://github.com/aurora-silicon/linux/commit/bca334063e77322281f8b57f56e06b9c67ff49fc), [#6505](https://github.com/aurora-silicon/linux/commit/5757b198c620497411886889ff34da3569e357a2), [#5257](https://github.com/aurora-silicon/linux/commit/e9156d05d433b61c92de8556fa4a837f2b154e0f) | Confirmed |
| ATC/Type-C on T6050: USB3 refused sleep, combo gadget USB2 restart, DP hibernation PM, tipd revalidate | [#3784](https://github.com/aurora-silicon/linux/commit/3998bc4239d06712c67e52c2f1d493d534fddfb0), [#6016](https://github.com/aurora-silicon/linux/commit/362baab01f3f8b581d4680d89fe739084d439ed2), [#6189](https://github.com/aurora-silicon/linux/commit/0861ba23ac60cffa378a3bdd39e2afab84259929), [#5886](https://github.com/aurora-silicon/linux/commit/164707d347da1e5f0ddcea063262b5b42b8923bb) | Confirmed |
| T6050 low-power microphone; media SoC rail floor; PMP data offset | [#5137](https://github.com/aurora-silicon/linux/commit/e401fa3627d734ecf9293d8ec13b8431ad087c62), [#5659](https://github.com/aurora-silicon/linux/commit/bc1a9c7354befec3dc53934432c754b896bd097f), [#5737](https://github.com/aurora-silicon/linux/commit/45c6ef219e26f2a336a5dd2e018f85987a88161b) | Confirmed |
| drm_aurora M5 turbo and S2R work | [#6311](https://github.com/aurora-silicon/linux/commit/5237e65a6a8811777bf9da845795148c7bbe9163), [#6522](https://github.com/aurora-silicon/linux/commit/3852422d71d2d877783f83e62d2142e976811954) | No effect at 71: drm_aurora is not built |
| Package config 58 to 71: IMA, TPM and attestation; `CONFIG_LSM` adds ipe and bpf; function tracer; THP (madvise); userfaultfd; `USB_XHCI_HCD`/`XHCI_PCI` change from y to m; `CAPTURE_PRIVACY`, `APPLE_TOUCHID_BUSY`, `APPLE_AOP_VOICETRIGGER`, `DM_INLINECRYPT` | 4.2 | Confirmed |

## 4. Package changes (alarm-aurora `packages/linux-aurora/`, testing-20261216.9 to testing-20261221.5)

Tag compare: [ed6d74c...d4b83f4](https://github.com/aurora-silicon/alarm-aurora/compare/ed6d74c3ec32a2ff7a50d221a79fcb94ed1a2efc...d4b83f44480ea3db91b15e82ac0239a10f0ce1e7).

### 4.1 PKGBUILD by build

| Build | Tag | Bump commit | PKGBUILD change |
|---|---|---|---|
| 71 | testing-20261216.9 | [3739ed8](https://github.com/aurora-silicon/alarm-aurora/commit/3739ed88e6f2dd4307ec736194aa04133c2840c9) ([#761](https://github.com/aurora-silicon/alarm-aurora/pull/761)) | Pins rtb-1. Compared with 58, it adds `_check_attestation_config` (IMA/TPM/MODULE_SIG/KEXEC_SIG) and a `CONFIG_USB_XHCI_PCI=m` check. |
| 73 | testing-20261217.1 | [0218dc7](https://github.com/aurora-silicon/alarm-aurora/commit/0218dc7b85aa078f93cbbbf03b52238d3c5ec2d9) | pkgrel only |
| 76 | testing-20261218.3 | [e2a7c89](https://github.com/aurora-silicon/alarm-aurora/commit/e2a7c89ddff8ca55751711aa26400235f4d9ad0b), [8ec858a](https://github.com/aurora-silicon/alarm-aurora/commit/8ec858a243cf7b9a450876f957c902fef398768e), [43bd007](https://github.com/aurora-silicon/alarm-aurora/commit/43bd007a0bdfa63c3b9b1385be6e054013d68812) | Builds, signs and checks out-of-tree `extra/apfs.ko` (apfs ceffd9e0) in modules.dep |
| 77 | testing-20261218.7 | [411d74d](https://github.com/aurora-silicon/alarm-aurora/commit/411d74daa2e625d43acfce097a3f6319bff3e178) ([#806](https://github.com/aurora-silicon/alarm-aurora/pull/806)) | pin only |
| 78 | testing-20261219.1 | [7e39a1b](https://github.com/aurora-silicon/alarm-aurora/commit/7e39a1bf32793b579ce9c7785ea515a35e206344) | New config, plus a prepare() check for `CONFIG_SCHED_CLASS_EXT=y` |
| 79 | testing-20261219.7 | [bb27b75](https://github.com/aurora-silicon/alarm-aurora/commit/bb27b755e1e25624b5e5dcaf8e5e99f344fc4ec7) ([#823](https://github.com/aurora-silicon/alarm-aurora/pull/823)) | pin only |
| 80 | testing-20261220.3 | [a853df5](https://github.com/aurora-silicon/alarm-aurora/commit/a853df5cfbdc67304b1b4859227a70b32999c001) ([#830](https://github.com/aurora-silicon/alarm-aurora/pull/830)) | Pins main; config gains the four new symbols; Mesa bumped in the same commit |
| 82 | testing-20261220.6 | [77e01d1](https://github.com/aurora-silicon/alarm-aurora/commit/77e01d1c18f45e13207fd2432380161eeeefdcd5) ([#863](https://github.com/aurora-silicon/alarm-aurora/pull/863)) | pin only |
| 83 | testing-20261220.7 | [6e1d6b8](https://github.com/aurora-silicon/alarm-aurora/commit/6e1d6b86e442471257c9525a5949a8b59877e61c), [7a319d3](https://github.com/aurora-silicon/alarm-aurora/commit/7a319d371c3799256e553b06e9eed68a5fac5d8c) | ccache, source directory renamed to `linux-aurora`, `nproc` jobs. Build infrastructure only; same source as 82. |
| 84 | testing-20261221.5 | [0af7276](https://github.com/aurora-silicon/alarm-aurora/commit/0af7276521576a5ea1ae7857f1605ef3bf5c4eb1) ([#899](https://github.com/aurora-silicon/alarm-aurora/pull/899)) | pin only |

PKGBUILD at the newest tag: [PKGBUILD @testing-20261221.5](https://github.com/aurora-silicon/alarm-aurora/blob/d4b83f44480ea3db91b15e82ac0239a10f0ce1e7/packages/linux-aurora/PKGBUILD).

### 4.2 `config` diff

Config hashes by build:

| Builds | `config` sha256 (prefix) |
|---|---|
| 58 | `2bdc3c48` |
| 71 to 77 | `2ff08349` |
| 78 to 79 | `7c058547` |
| 80 to 84 | `2d2416e6` |

Files: [config @71](https://github.com/aurora-silicon/alarm-aurora/blob/ed6d74c3ec32a2ff7a50d221a79fcb94ed1a2efc/packages/linux-aurora/config), [config @84](https://github.com/aurora-silicon/alarm-aurora/blob/d4b83f44480ea3db91b15e82ac0239a10f0ce1e7/packages/linux-aurora/config).

| Option | 71 | 78/79 | 80 to 84 |
|---|---|---|---|
| `CONFIG_SCHED_CLASS_EXT` | n | **y** | y |
| `CONFIG_EXT_GROUP_SCHED` | absent | **y** | y |
| `CONFIG_EXT_SUB_SCHED` | absent | **y** | y |
| `CONFIG_SCHED_PROXY_EXEC` | n | absent | absent |
| `CONFIG_DRM_AURORA` | absent | absent | **m** |
| `CONFIG_DRM_APPLE_DPTX_AUX` | absent | absent | **m** |
| `CONFIG_COMMON_CLK_APPLE_PMGR` | absent | absent | **y** |
| `CONFIG_APPLE_MCC_PMU` | absent | absent | **y** |

Nothing else changes. 80 and 84 are byte-identical.

These options were checked and are unchanged in 71 to 84 (**Confirmed**):

- **Memory:** `ARM64_16K_PAGES=y`, `ARM64_CTXR_EXECMEM=y` (the PKGBUILD `_ctxr_execmem=1` check is unchanged), `ARM64_SME=y`.
- **GPU (drm/asahi):** `DRM_ASAHI=m` with `DRM_ASAHI_G14_V27_2`, `_G15`, `_G16`, `_G18`, `_M5`, `_M3_T8122` and `_UAT_ADOPTION` set to y.
- **Platform drivers:** `APPLE_SOC_SLEEP=y`, `APPLE_WATCHDOG=y`, `ARM_APPLE_SOC_CPUFREQ=m`, `ARM_APPLE_CPUIDLE=y`.
- **Power management and scheduling:** `PM_SLEEP=y`, `PM_DEBUG=y`, `PM_SLEEP_DEBUG=y`, `PM_ADVANCED_DEBUG=n`, `HIBERNATION=n`, `DPM_WATCHDOG=n`, schedutil default, `ENERGY_MODEL=y`.
- **PSTORE:** `PSTORE=y`, `PSTORE_RAM=m`, and `PSTORE_CONSOLE`, `PSTORE_PMSG`, `PSTORE_FTRACE` and `PSTORE_BLK` all set to n.
- **Module signing:** `MODULE_SIG=y`, `MODULE_SIG_ALL=y`, `MODULE_SIG_FORCE=n`, SHA-512, RSA key.
- **Lockdown:** `SECURITY_LOCKDOWN_LSM=y`, `SECURITY_LOCKDOWN_LSM_EARLY=y`, `LOCK_DOWN_KERNEL_FORCE_NONE=y`, `APPLE_AURORA_BOOT_SECURITY_LOCKDOWN=y`, and `CONFIG_LSM="landlock,lockdown,yama,selinux,apparmor,ipe,bpf"`.
- **PCIe:** `PCIEASPM_DEFAULT=y`.

The kernel's `asahi.config` fragment changes the same way (all of it in 79 to 80). The package `config` mirrors it.

### 4.3 dtb-abi, aura version, hooks, dependencies

- **`dtb-abi`:** the content is `1` at every tag, with the same sha256 `4355a46b…` ([dtb-abi @84](https://github.com/aurora-silicon/alarm-aurora/blob/d4b83f44480ea3db91b15e82ac0239a10f0ce1e7/packages/linux-aurora/dtb-abi)). **Confirmed.**
- **`_aura_version`:** `1.0.0b19` in every PKGBUILD from 58 to 84. `depends` stays `aura>=1.0.0b19`, `aurora-audio>=4.1.aurora2-12` and `avd-fw>=0.1.aurora4`. The conflicts stay `aurora-fido<0.2.0-2` and `speakerguardd-v2<1.0.0alpha.2-19`. Release snapshots from 76 shipped aura 1.0.0b23, but the floor did not move. **Confirmed.**
- **Hooks:** `packages/linux-aurora/` holds the same 8 files at every tag. `aurora-userpages.hook`, `50-aurora-user4k.cfg`, `validate-config.py`, `bindgen-kernel.py` and `rust-toolchain.toml` are unchanged. There are no new hooks. **Confirmed.**
- **Mesa:** there is no versioned Mesa dependency, although 80 and later expect the aurora-agx Mesa from the same snapshot. **Confirmed.**

## 5. Upstream qualification signals

| Source | What it says | Implication |
|---|---|---|
| alarm-aurora [#761](https://github.com/aurora-silicon/alarm-aurora/pull/761) (71) | "HOLD MERGE until RTB-1 is declared"; "Not yet: Full ARM64 package builds and Mac boot or runtime qualification"; label `needs-hw-row` | 71 was cut as a release candidate without hardware rows |
| [0218dc7](https://github.com/aurora-silicon/alarm-aurora/commit/0218dc7b85aa078f93cbbbf03b52238d3c5ec2d9) (73) | Stop-ship for alpha.4: the M4 Mac mini reset in deep sleep on -72, "cause is not isolated yet" | Deep sleep on M4/M5-class machines is not fully understood |
| alarm-aurora [#806](https://github.com/aurora-silicon/alarm-aurora/pull/806) (77) | "Not yet: Hosted distro kernel package CI builds and packaged boot row (fleet Mac + Neo J700)" | No packaged boot row |
| alarm-aurora [#823](https://github.com/aurora-silicon/alarm-aurora/pull/823) (79) | linux#6823 (T6050 only) "has no exact-head row" | The one T6050-specific change in 79 is not hardware-tested at that head |
| alarm-aurora [#830](https://github.com/aurora-silicon/alarm-aurora/pull/830) (80) | "Package builds and Mac boot tests remain unverified at this head." | |
| alarm-aurora #859 (81, unpublished) | The J700 DCP supplies low firmware IOVAs; the previous kernel rejects them with -ERANGE, so appledrm and the backlight do not register | A regression in 80 |
| alarm-aurora [#863](https://github.com/aurora-silicon/alarm-aurora/pull/863) (82) | "Not yet: Distro-built package cold-boot + aurora-hw-smoke.sh qualification on J700 / J516s / J773g pending" | No T6050 in the planned rows |
| alarm-aurora [#899](https://github.com/aurora-silicon/alarm-aurora/pull/899) (84) | 82's kernel "stalls the GPU on M1 and M2 Macs under sustained compute and has a Wi-Fi use-after-free". Fedora's build of the same linux commit passed rows on J473 (M2) and J316s (M1 Pro). "This distro's own package has not been booted on a Mac." | Evidence is from M1/M2 only. The 84 fixes target M1/M2 (drm/asahi g14) and brcmfmac, not this machine. |
| Release notes (all tags) | "Physical installation qualification is recorded separately." | No public record found for any build |
| linux open PRs and issues mentioning T6050/J716c/M5 Max | [#7102](https://github.com/aurora-silicon/linux/pull/7102) (SD reader in deep sleep; "no T6050 in the lab"), [#7098](https://github.com/aurora-silicon/linux/pull/7098), [#7070](https://github.com/aurora-silicon/linux/pull/7070), [#7094](https://github.com/aurora-silicon/linux/pull/7094) (K114s CLKREQ), [#7194](https://github.com/aurora-silicon/linux/issues/7194) (J714c fans) | Upstream has no T6050 lab machine; reports come from users |

## 6. Recommendation

### 6.1 Ranking for the next supervised trial on this machine

1. **79**: the better next step (Likely; moderate confidence).
   - It has the same base as 71 and the same GPU driver as 58.
   - Its 66 extra commits are almost all backports that main also carries: DPMS early restart, scanout order, SEP hand-off, SoC-die thermal trips and MSI wake forwarding.
   - It removes the energy model that upstream abandoned. A 79 trial therefore measures the 58-to-71 platform changes without the EAS confound.
   - None of these 80-and-later changes is included: ASPM, the PMGR clock driver, the initcall reorder, DART validation, cluster power-down, or the GPU driver switch.
2. **71/73**: acceptable only because it is already prepared.
   - Its one distinguishing feature, EAS, is dropped by every later build, so a good or bad 71 result tells you little about 79 or 84.
   - It also lacks the die thermal trips and the DPMS and scanout fixes.
3. **84**: the main-line target, for when you are ready to change the GPU driver.
   - Install it with the mesa-aurora family from the same snapshot.
   - Choose it over 82/83 because it adds the G17 mailbox RX fix (T6050), the Tier 3 fence fix, BT T6050 recovery, the battery discharging fix and cs42l84 88.2 kHz.
   - Against it: it also adds the large drm_aurora port batch #6102, merged a day before the pin.
4. **82/83**: fallback main-line build. 83 is the same source as 82, rebuilt.
5. **80**: do not use. It has DART validation without the fixes that restored internal displays on T6021 and J700, and it lacks drm_aurora's M5 OPP guard.

### 6.2 Risks

- **79:**
  - It still carries the whole 58-to-71 delta (4835 commits), including T6050 sleep, NVMe, PCIe and USB changes and the 58-to-71 config changes. xHCI becomes a module, so an initramfs that needs USB input early must include it.
  - SME is hidden, a change from 58. Keep it visible with `id_aa64pfr1.sme=2` if needed.
  - rtb-1 is a dead-end branch: rtb-1-only code (#6817, #6805) does not reach main, though neither touches J716c.
  - It adds `apfs.ko` (loaded only on use) and sched_ext (inactive unless a BPF scheduler is loaded).
- **84 (and 82/83):**
  - First boot of drm_aurora on G17C with the loader-filled GPU OPP table. If the OPP check (#6122) refuses the table, the GPU Likely falls back to software rendering while appledrm keeps the display.
  - The Mesa pairing is not enforced by pacman.
  - SME is visible, as on 58.
  - ASPM L1.x on the SD reader and Wi-Fi.
  - Earlier initcall levels (#6486): watch cold boot.
  - T6050 cluster power-down (#6624).
  - New built-in PMGR clock driver and newly enabled I2C buses.
  - The DPTX AUX nodes are enabled, while the local rewrite tool may only disable dcpext.
  - No Mac boot of this package is recorded upstream.
- **All candidates:**
  - SD-card data loss across deep sleep if a card is mounted (#7102).
  - No public J716c qualification.

### 6.3 What to watch during the trial

- **Boot:** cold boot to the desktop. In dmesg, look for repeated `-EPROBE_DEFER`, DART faults or `-ERANGE`, and check that appledrm and the backlight register.
- **Display:** internal panel and brightness, and external display hand-over through the local DT tool.
- **GPU:**
  - the bound driver (`readlink /sys/class/drm/card*/device/driver`);
  - the Mesa renderer, which should not be llvmpipe.
- **Sleep:** several s2idle/deep-sleep cycles with no SD card mounted, then check Wi-Fi, BT, USB-C and Thunderbolt after resume.
- **SD reader:** read and write after the reader has been idle. This matters most on 80 and later.
- **Thermals:** fans and thermals under sustained all-core plus GPU load.
- **Audio and Touch ID:** speakers (the speakerguardd lease), headphones, and Touch ID.

### 6.4 Escape hatches (for 80 and later; none tested on J716c)

| Goal | Setting | Label |
|---|---|---|
| Stay on drm/asahi | `drm_aurora.g15_plus_support=0 aurora.g15_plus_support=1` | Likely; whether the new Mesa works with it is Unknown |
| Hide SME as 71 to 79 do | `arm64.nosme` | Confirmed (documented in #6774) |
| Turn off ASPM on the SD reader or Wi-Fi | delete `supports-clkreq` from port01 or port00 in the rewritten DTB | Likely |

### 6.5 Unknowns

1. How drm_aurora behaves on G17C/J716c. There is no row anywhere.
2. Whether the installed aura fills the GPU OPPs in the form #6122 validates.
3. How stable ASPM L1.x is for the GL9755 and Centauri Wi-Fi.
4. Whether T6050 DCP firmware hands out low IOVAs at runtime. This matters only for 80.
5. How the local DT rewrite tool interacts with the newly enabled DPTX AUX, I2C and CLKREQ nodes.
6. Whether the M4 Mac mini deep-sleep reset behind the -72 stop-ship has a cause shared with T6050.

## 7. Method and limits

**Sources**

- **aurora-silicon/linux:** blob-less depth-1 git fetches of the 8 pins, with path-limited diffs that fetch file contents on demand. History came from a commit-only clone, cut off at the 58 pin's tag, which gives exact commit counts and ancestry.
- **alarm-aurora:** tags for the PKGBUILD, `config` and `dtb-abi` files, and commit messages for the build bumps.
- **Local files:** the PKGBUILD copies and release JSON already downloaded.
- **aura sources:** the copies already on disk, read only for the DCP `iommu-addresses` form.

**API use:** 12 api.github.com requests (6 PR/commit metadata, 2 searches, 4 issue/PR reads), plus 2 free `/rate_limit` checks.

**Not verified**

- Anything on hardware.
- Mesa sources.
- Runtime effects of large diffs: only sizes and commit messages were read, and only where cited.
- PRs mentioned only by number in other texts were not opened.

**Incident:** one git command referenced a commit outside the shallow history. That started a lazy fetch of about 190 MB from github.com (not the API), which was stopped; the partial pack was deleted. Later git commands ran with lazy fetching disabled.
