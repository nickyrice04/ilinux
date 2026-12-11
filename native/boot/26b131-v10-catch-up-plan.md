# v10: catching up with upstream, so HDMI, USB-C displays and the rest work

December 10, 2026. Nothing has run on the Mac yet: the installer is tested offline and in the VM.

## Progress (December 10)

- **Stage 2: built.** Aura 1.0.0b20's source was checked file by file (1,140 files) against GitHub's
  tree for `faaeed17`, the commit Aurora's package records. The offline VM built three versions:
  - `community`: the stock flags. Same size and header as Aurora's packaged `aura.bin`. As with
    b19, it is not byte-identical, because the compiler differs;
  - `v10`: the 26B131 display row (`add_j716c_dcp_row.py`, now pinned to the b20 source too),
    `RELEASE=1`, no USB proxy;
  - `v10-log`: the same without `RELEASE`, so Aura's log stays on the panel.

  b20's Rust lock is byte-identical to b19's, so the build needed no new crates. Run:
  `kernel/experiments/j716c-inline-candidate/run.py <name> --v10-stage2`
  (`v10-stage2.sh`, `aura-b20-source.json`).
- **Tree: built.** `tools/usb1-omarchy/ssd/update-v10/make_tree.py` makes both variants from the
  pinned `-58` J716c tree, and each result is pinned:
  - `j716s`: HDMI on dcpext1;
  - `j714s`: HDMI on dcpext0.

  Each changes 19 nodes, adds 79 (76 power channels, the SD port and reader, and one empty route
  container) and removes 27 (the fixed USB-C routes and both their ends). 9 tests
  (`test_tree.py`). The ones that need the private `-58` tree skip without it.
- **Install method, decided:** the kernel goes in as the kit's did, extracted rather than registered
  with pacman.
  - `linux-aurora` depends on `aura`, `aurora-stage2-trial` and an `initramfs` provider. Their hooks
    would rewrite the EFI partition for Aurora's U-Boot chain.
  - Extracted, `7.3.0-1-58-ARCH` sits beside `7.3.0-1-51-ARCH`, so v9 still boots after a revert.
  - The Mesa and Vulkan packages carry no boot hooks, so they upgrade through `pacman -U`.
- **Installer: written and tested** (`tools/usb1-omarchy/ssd/update-v10/`).
  - `stage-from-macos`, macOS side:
    - by default, copies the two b20 builds, each checked against its pin, to
      `aurora/staged/` on the EFI partition;
    - `--fallback` makes v9 the default again;
    - `--logs` copies the Linux logs back into `build/`.

    This Mac is the M5, so it needs neither M1 nor GitHub.
  - `apply-v10`, Linux side. `prepare` comes from one pasted line, and it installs the script as
    `ilinux-v10` for the rest: `check`, `commit`, `try`, `revert`, `logs` and `status`.
  - Tests:
    - 26 offline (`test_tree.py`, `test_apply.py`);
    - VM job 108, which runs `prepare` and the rest inside the kit v9 root on a real FAT partition
      with 4 KiB sectors. It covers the real kernel package, both trees and the real initramfs
      builder (all five modules are -58's). The FAT checks clean afterwards.
- **The Recovery visit is done** (owner, Dec 10): the M5 starts Linux from the SSD without M1, so v10
  needs no M1.

## The first trial, December 11: what went wrong

- **The trial worked as designed:** v10 started once and wasn't committed.
- **The v10 start was sluggish and then froze.** The cause is not known yet.
- **Every v9 start after it had no keyboard, trackpad, GPU or keyboard light.** The cause is
  confirmed: Omarchy's `linux-modules-cleanup.service` moves the module folder of any kernel that
  isn't running and that pacman doesn't own into `/usr/lib/modules/.old/`. Both our kernels are
  unpacked, so the v10 start moved v9's modules away, and the next v9 start moved v10's.
- **The fix:** a one-time repair start (`tools/usb1-omarchy/ssd/repair-modules/`) moves both back
  and masks the service.

**Revision 2 must change:**
- `prepare` masks `linux-modules-cleanup.service` and refuses to arm a trial while either kernel's
  modules are missing.
- `check` gains:
  - a CPU row: all 18 online, which catches the CTXR single-CPU fault Aurora users hit on -53;
  - a GPU row: `aurora` bound to the render node;
  - a row confirming both kernels' modules are in place.

  A start missing any of these says BACK.
- Whatever the trial start's own journal shows. `ilinux-boot-logs 5`, run after the repair, reaches
  it.

## The trial, step by step

v10 goes in beside v9 and starts **once**, as a trial, through Aura's `aura-try`. Our b19 Stage 1
has it, which we checked in the b19 source:
- `prepare` writes an `aura-try` file naming v10's Stage 2.
- At the next start, Stage 1 rewrites the file to `spent` before loading v10, so whatever happens,
  the start after it is v9 again.
- Aura's trial watchdog (178 s per stage) resets a start that hangs before Linux. Linux's watchdog
  driver then keeps it fed: the node is enabled in both v10 trees.
- A trial that reaches Linux but shows nothing is ended with the power button.
- `commit`, run inside a good trial, makes v10 the default. `stage2.bin.v9` stays, for `revert`
  and for the macOS fallback.

| # | Who, where | What |
| --- | --- | --- |
| 1 | Owner, macOS | `bash ~/Documents/iLinux/ilinux-publish/tools/usb1-omarchy/ssd/update-v10/stage-from-macos` (asks for the Mac password) |
| 2 | Owner | Restart, hold the power button, choose iLinux Boot Lab: v9 starts |
| 3 | v9 | Paste the line in `tools/usb1-omarchy/ssd/update-v10/prepare-command.txt` (pinned to `3d101f5`). It downloads the 41.5 MB kernel package and takes a few minutes |
| 4 | Owner | Restart into iLinux Boot Lab: **v10 starts once**, with Aura's log on the panel |
| 5a | v10 trial | Desktop came up: `sudo ilinux-v10 check`. **KEEP** means `sudo ilinux-v10 commit`. **CHECK** means report the FAIL rows, then decide: commit, or `try` the other variant |
| 5b | Owner | Hang or black screen: hold the power button 10 s, start again into iLinux Boot Lab (v9), then `sudo ilinux-v10 logs` |
| 6 | v10 | HDMI: plug a display into the HDMI port, then `sudo ilinux-v10 check` again. If it stays dark, `sudo ilinux-v10 try j714s` and restart (step 4) |
| 6b | v10 | USB-C displays: the same dock and monitor in each USB-C port in turn, about 30 s each. v9.1 gave a picture through two ports but not the left one away from MagSafe (Likely `port2`) |
| 7 | Owner, macOS | Any time: `bash .../stage-from-macos --logs` copies the logs to `build/` for the macOS agent |

**If Linux stops starting after a commit:** in macOS, run
`bash ~/Documents/iLinux/ilinux-publish/tools/usb1-omarchy/ssd/update-v10/stage-from-macos --fallback`.
It makes v9 the default again.

A Claude Code agent in Omarchy can drive steps 3 to 6 with the owner:
[26b131-linux-agent.md](26b131-linux-agent.md).

## Why

- **The trigger:** in the paused sitting, HDMI and USB-C displays didn't work as intended (the owner,
  Dec 10). The sitting check's logs, copied Dec 10, show it ran on **v9.1**: v9.2 was never applied.
  - **HDMI:** v9.1 has no HDMI wiring, so nothing could light.
  - **USB-C displays, through a dock:**
    - a picture through `port3` (a 1080p monitor) and `port1` (a 4K TV at 30 Hz);
    - none through `port2`, although the dock's USB and Ethernet worked there.

    The run names place `port3` on the right and `port1` beside MagSafe (**Likely**). v9.1 has the
    community tree's fixed routes, which cover only some ports.
  - **Everything else passed:**
    - the baseline's 22 rows;
    - Ethernet hot-plug at 1 Gb/s;
    - a USB drive on all three ports.

    The charging run ended early, with no report.
- **The cause, Likely:** our display wiring differs from the designs that made both work upstream on
  the J716s, the 16-inch M5 Pro, as of Dec 10:
  - upstream's boot loader is Aura b20, and its tree pattern is newer;
  - our Stage 2 is Aura b19, and our tree pattern is older.
- **The same update also brings fixes merged Dec 5-6** (section 4). The owner asked for fixes that need
  no M1.

## 1. Inputs (private, in `build/v10-inputs/`)

All four packages match the release's `SHA256SUMS` and GitHub's per-asset digests.

| What | Source | Size |
| --- | --- | --- |
| `linux-aurora 7.3.0.aurora1-58` (kernel 7.3.0-1-58-ARCH, 16K pages, all T6050 trees) | aurora-silicon/alarm-aurora release `testing-20261210.1`, built from aurora-silicon/linux `84734bd0` | 41.5 MB |
| `aura 1.0.0b20-4` (`aura.bin` Stage 2, Stage 1 objects, enrolment tools) | the same release | 0.9 MB |
| `mesa-aurora` and `vulkan-aurora` 26.3.0-devel (Dec 9) | the same release | 10.7 MB and 16.3 MB |
| Tree sources: J716c at `84734bd0` and on main (`adccbdf3`); J716s, the K114/K116 display file and the shared HDMI file; aurora-silicon/linux#2291 (SD) | aurora-silicon/linux | 82 KB |

## 2. What upstream's J716c tree (-58) has against our v9.1

- **Display wiring is the same as ours.** There are two external engines with fixed USB-C routes, and
  the HDMI port's PHY is a disabled combo PHY. Upstream hasn't applied the J716s fixes to J716c yet.
- **Thunderbolt data:** it carries three populated Thunderbolt DROMs, another unit's data. Our kit
  removes them, and v10 must too.
- **Power channels:** it lacks the 76 SMC power channels our kit adds, so v10 re-adds them.
- **New nodes:** the AOP accelerometer and gyroscope, the ProRes engine and an SPMI device at 9.
- **202 changed nodes,** among them:
  - power management, USB-PD, the sound links and the SEP;
  - the fingerprint sensor, AVD and the video encoders;
  - the GPU, the sleep controller and the PCIe tunnels.

  These are the fixes we want.

## 3. The display and SD fixes v10 needs

### HDMI

The model is upstream's [`t6050-atc3-hdmi.dtsi`](https://github.com/aurora-silicon/linux/blob/main/arch/arm64/boot/dts/apple/t6050-atc3-hdmi.dtsi),
which lit HDMI on the J716s ([linux#4300](https://github.com/aurora-silicon/linux/pull/4300) with
[aura#674](https://github.com/aurora-silicon/aura/pull/674)).

| | Our v9.2 | Upstream | v10 |
| --- | --- | --- | --- |
| ATC3 PHY and crossbar | `status = okay`, set by us | Stay disabled. Aura b20 enables them when it hands over the engine beside the panel (#674) | Upstream's |
| PHY core bank | 0x2c400 (the driver's minimum) | 0x2d000 (macOS's banks) | 0x2d000 |
| Engine and crossbar state | `dcp@2b2e00000` (dcpext0), `mux-index 0`, Type-C routes kept | J716s: dcpext1 with HDMI only, state 2. J714s and K boards: dcpext0, state 0 | dcpext1, state 2: the J716s is the same 16-inch board (**Likely**). Variant B is dcpext0, state 0 |
| Hot-plug pin (AOP GPIO 14) | Not opened in `gpio-reserved-ranges` | Opened | Opened. **Likely why v9.2 saw no display** |
| Power lines | pcIO 1 (`hdmi_pwr_en`), 0 (`dp2hdmi_pwr_en`) | The same (Confirmed from this Mac's device tree) | The same |
| HDMI audio | None | dp-audio2 on dcpext1 | Later |

This Mac's device tree (macOS IODeviceTree, read-only) confirms the rest:
- `atc3-dpphy` is port type 6 (HDMI), DPTX target 3, not tunnelled.
- `dp2hdmi-gpio0` uses AOP GPIO 14 for hot plug, and pcIO `(0x0, 0x1a0000)` and `(0x800000, 0xf0000)`.
- The crossbar lists `dispext0`-`7` as sources, but it doesn't say which engine owns HDMI.

### USB-C displays

The model is the J716s ([linux#5491](https://github.com/aurora-silicon/linux/pull/5491), Dec 10).
With it, two 4K60 monitors gave a picture on all three ports, and replug and s2idle passed.
- dcpext0's route through ATC2 goes, along with the PHY, crossbar and DPTX die it names.
- The USB-C engines get empty `typec-routes` and `apple,connector-type = "USB-C"`.
- The boot loader writes the routes from the ADT. Without the connector type, the engine faults on
  its first frame.

On J716c, which engines carry USB-C is **Unknown**: the J716s has dcpext0, 2 and 3, with dcpext1 on
HDMI. Another J716c owner runs two 4K240 displays through a Thunderbolt 5 dock attached at boot
([linux#3753](https://github.com/aurora-silicon/linux/issues/3753)).

### SD reader

The model is [linux#2291](https://github.com/aurora-silicon/linux/pull/2291) (open), which includes
J716c. Against our v9.2, it adds:
- the `phy-shared` register bank (apcie0 `reg[3]`);
- pin 81 (PERST#) opened in `pinctrl_ap`'s `gpio-reserved-ranges`. Ours left it reserved;
- the reader DART's power states and `apple,manual-availability`;
- card detect and write protect active high.

It agrees with ours on port 1's registers, interrupt 1531, stream 1 and pcIO output 3 for
`sd_pwr_en`.

### Stage 2

- Our Stage 2 is our own Aura b19 build, plus this board's 27.2.1 (26B131) display image. Without
  that image, Aura leaves the panel on the boot framebuffer.
- Stock b20 still lacks the image: [aura#748](https://github.com/aurora-silicon/aura/pull/748), which
  adds it, is open. So v10 needs b20 plus the same row, built in the VM as v8's was (it needs the
  b20 source), or a b21 once #748 merges.
- b20's notes say "the 1.0.0b19 pairing rules still apply". Our b19-based Stage 1 should therefore
  start it (**Likely**).

## 4. What else v10 brings (merged Dec 5-6, in the -58 kernel)

- ProMotion: 24-120 Hz as paced modes ([#4059](https://github.com/aurora-silicon/linux/pull/4059)).
- The NVMe flush fix: one drive flush per synced write
  ([#2989](https://github.com/aurora-silicon/linux/pull/2989)).
- GPU:
  - 3D overlap ([#4917](https://github.com/aurora-silicon/linux/pull/4917), +7.6% in a game);
  - no 20 kHz compute polling, which saves power ([#4798](https://github.com/aurora-silicon/linux/pull/4798)).
- Newer Mesa and Vulkan.
- Aura b20: the 27.2 GPU firmware rows and deep-sleep fixes for other SoCs.
- Optional: the quiet boot line with Omarchy's splash (see the research check).

## 5. How v10 reaches the Mac

- **The tree:** `make_tree.py` makes it on the Mac from the packaged -58 tree:
  - the DROMs out;
  - v8's disables that still apply;
  - the 76 power channels;
  - the HDMI, USB-C and SD changes above.

  The tree is never published, and the tests check every node it touches.
- **The kernel:**
  - `/usr/lib/modules/7.3.0-1-58-ARCH`, unpacked from the pinned package beside -51;
  - `aurora/v10/Image.gz`, an initramfs built by the installer's own builder (fetched pinned,
    because the SSD install doesn't keep the installer), and both trees.
- **Stage 2:** `aurora/stage2-v10-VARIANT[-quiet].bin`, the staged b20 build with a `boot=` line for
  `aurora/v10/` and v9's own boot arguments.
- **The sitting after the commit:**
  - `ilinux-sitting-check baseline`;
  - the HDMI and USB-C checks;
  - `watch`.
- **Without M1:** the Recovery visit is done, so Stage 1 starts whatever Stage 2 is on the EFI
  partition.
- **Touch ID:** the kit pins kernel -51 and refuses -58, so Touch ID waits for a re-pin.

## 6. Open

- Which physical port each `usb-c portN` is. The Dec 7 runs suggest `port3` is on the right and
  `port1` is beside MagSafe (**Likely**). Step 6b records the mapping.
- Which engine owns HDMI on J716c: dcpext1 is **Likely**. Variant j714s covers dcpext0.
- That Aura b20 starts from our b19 Stage 1 is **Likely**: b20's notes keep the b19 pairing rules.
  Only the trial shows it, and a failed trial costs a restart.
- Whether the -58 tree changes anything our Wi-Fi, speaker or thermal pieces depend on. `check`
  covers Wi-Fi, and the sitting check covers the rest.
- Mesa and Vulkan 26.3: later, through `pacman -U`, once the kernel is in.
