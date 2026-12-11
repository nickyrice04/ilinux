# v10: catching up with upstream, so HDMI, USB-C displays and the rest work

December 10, 2026; revisions 2 and 3 on December 11, after the first and second trials.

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
- **Tree: built.** `tools/usb1-omarchy/ssd/update-v10/make_tree.py` makes the `j716s` variant
  (HDMI on dcpext1) from the pinned `-58` J716c tree, and the result is pinned. Revision 2
  dropped `j714s` (HDMI on dcpext0) and leaves the external engines to Aura.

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
- **Why the v10 start was sluggish and then froze (confirmed** from the trial's own journal and
  Aura b20's source):
  - Our v10 tree kept the four external display engines enabled, as upstream's J716c tree does.
    Aura b20 hands over only engines the tree leaves **disabled**: it enables each one, writes its
    USB-C routes from Apple's hardware table, and for the HDMI engine switches on the HDMI PHY and
    crossbar. Engines the tree enables itself it leaves alone (its comment: they "run this boot's
    firmware"). Upstream's J716s and J714s trees leave them disabled.
  - So the HDMI engine waited for a PHY nobody enabled (`Failed to get dp-phy: -517`, five
    times) until the kernel's 10 s deferred-probe timeout. The display driver waited on it and
    came up only at 12.8 s.
  - The desktop had already started at about 3 s, on the boot framebuffer (`simpledrm`), with no
    GPU acceleration. That is the sluggishness and the Claude app's "Hardware acceleration
    disabled". The kernel itself stayed alive until the power button.
  - Not the cause: the CPUs (all 18 up, the CTXR window enforced), the GPU firmware (loaded), the
    Claude app (one package, no dependencies, nothing else upgraded).
- **Why every v9 start after it broke (confirmed):** Omarchy's `linux-modules-cleanup.service`
  moves the module folder of any kernel that isn't running and that pacman doesn't own into
  `/usr/lib/modules/.old/`, and its tmpfiles line empties `.old` at the next start. Both our
  kernels are unpacked, so v9's modules went at the first v9 start after the trial, and v10's at
  the next. Repair v2 (`tools/usb1-omarchy/ssd/repair-modules/`) restored v9's and masked the
  service; the owner confirmed Omarchy works normally again.

**Revision 2 (built, December 11):**
- **The tree** (`make_tree.py`) sets the four external engines to `disabled`, as upstream's J716s
  and J714s trees do, so Aura b20 hands each one over. Only the `j716s` variant (HDMI on
  dcpext1) remains: Aura's own source names "J716s dcpext1" as the HDMI engine, and treats an
  engine as HDMI only when it has the hot-plug pin and no USB-C routes, which the `j714s`
  variant's engine had.
- **`prepare`:**
  - refuses while v9's modules are missing;
  - masks `linux-modules-cleanup.service` and removes its `basic.target` link;
  - installs a display guard: the display manager waits at most 20 s for the accelerated
    display driver (`apple-drm`), so the desktop never starts on the boot framebuffer. On v9
    the driver is already up, so the guard returns at once;
  - removes the first prepare's `j714s` files from the EFI partition.
- **`check`** adds rows for the CPUs (all present ones online), the GPU (a render node on the
  `apple,agx` device), the display device the desktop actually runs on, v9's modules and the
  masked cleanup. A start whose desktop runs on the boot framebuffer, or that lacks the GPU or a
  CPU, says **BACK**.
- **Tests:** 31 offline tests (the stale prepare line excepted until it is re-pinned) and VM job
  108 run 5, 71 checks, all pass.

## The third trial (revision 3), December 11: v10 is the default

From the Omarchy agent's notes and the sitting logs (`ilinux-logs/20261211-172745-v10` and after):
- **`check` said KEEP.**
  - Aura published the display hand-off and enabled all four external engines, with 9 USB-C
    routes.
  - The HDMI PHY was bound, the desktop ran on `apple-drm` with the GPU, and all 18 CPUs were up.
  - The owner committed: **v10 is now the default start.** v9's Stage 2 stays as
    `aurora/stage2.bin.v9`.
- **Device tests:**

  | Test | Result |
  | --- | --- |
  | HDMI | 3840x2160 at 60 Hz on a TCL TV |
  | USB-C displays, Anker hub | A picture on all three ports, 3840x2160 at 30 Hz |
  | USB-C displays, Ethernet adapter | No picture on any port: DP reported connected, then `AFK service DCPDP13Service admission failed: -19` on a replug. Its Ethernet ran at 1 Gb/s |
  | USB storage | LaCie Rugged Mini on all three ports, UAS at 5 Gb/s. Through the Ethernet adapter's hub it never appeared; the owner sees the same on macOS, so it is the adapter |
  | Camera | 150 frames in 5 s |
  | Microphone | Near silence: −59 dBFS peaks while talking. asahi-audio has no J716 graph, so only the raw source reaches the desktop |
  | Speakers | Not run. All ten units are still masked on the SSD install: the staged unlock was never run there |
  | Touch ID | Not run. Its kit is pinned to kernel -51 |

- **Owner:** the displays "worked for the most part", but every display only extended, with no
  choice of mirroring or of side.
- **Open:**
  - whether macOS gets 60 Hz through the Anker hub;
  - whether the Ethernet adapter gives a picture on macOS.

**Next** (decided December 11):
1. **Desktop add-ons** (`tools/usb1-omarchy/desktop/`): a Displays menu (Setup > Displays: extend
   right, left, above or below, mirror, one display only, automatic) and the J716 microphone graph.
   `ilinux-sitting-check` learns v10's tree and USB.
2. **Speakers**, next sitting ([runbook](26b131-speaker-sitting-v10.md)): the staged unlock on the SSD install. Kernel -58 keeps -51's lease
   and unlock interface, and only adds restoring volumes after sleep.
   - `prepare` fetches about 26 MB of Apple's tuning;
   - then the silent checks, the unlock and the ladder;
   - then the capped voicing profile and the matched comparison with macOS.
3. **Touch ID**, last. It needs the DFU rehearsal (C3), and a rework of the kit for kernel -58:
   - its `apple-sep` now reads the factory calibration from the iBoot System Container itself;
   - it adds lockout and finger-quality states;
   - Aurora's Dec 10 snapshot adds `aurora-sep-host-state`, `aurora-sep-luks` and `aurora-sep-sk`,
     and `aurora-sep` 1-32.

## The second trial (revision 2), December 11: what went wrong

From the notes of the agent in Omarchy and `sudo ilinux-v10 check` (`ilinux-logs/20261211-170410-v10`):
- **The owner:** "screen seemed normal". The internal keyboard and trackpad worked.
- **`check` said BACK:** no accelerated display driver, and the desktop ran on the boot framebuffer
  (`simpledrm`). The display guard waited its 20 s, then let the desktop start. CPUs (18 of 18),
  GPU, Wi-Fi and the SD reader were fine, v9's modules were present and the cleanup was masked.
- **Aura refused the whole display hand-off** (`/chosen/asahi,t6050-dcp-handoff = "refused"`),
  the internal display's included. The live tree showed every display engine still disabled.
- **Why (confirmed in Aura b20's source):**
  - our tree takes Aura's *prewired* path, the one for upstream's J716c tree;
  - in that path the display subsystem's `iommus` may list, after the internal display's
    stream, only display DARTs of engines the tree **enables** (`t6050_check_ext_scanout`);
  - revision 2 disabled the four engines but left their display DARTs in that list, so Aura
    refused everything;
  - Aura's per-engine check (`dcp6_check_iommus`) also wants each engine's DARTs **disabled**.
    Revision 2 left them enabled, so the engines would have stayed with iBoot anyway.
- **USB was not a fault.** Kernel -58's `dwc3-apple` starts a USB host only when something is
  plugged in, so no host bus on empty ports is normal. Both trials had nothing plugged in, and
  three role switches were registered. `check`'s USB row was wrong for -58.

**Revision 3 (built, December 11):**
- **The tree** now matches upstream's J716s in all three points:
  - each external engine, its mailbox and both its DARTs disabled;
  - the display subsystem's `iommus` only the internal display's stream;
  - Aura enables each part and appends each engine's display DART as it hands the engine over.

  Nothing else in the tree references those DARTs or mailboxes. An engine Aura can't hand over
  (for instance one iBoot didn't start) stays disabled: its port has no display, and nothing waits
  for it.
- **`check`:**
  - a **Display hand-off** row, from Aura's result;
  - an **External engines** row listing the ones enabled;
  - **USB** judged by the role switches and USB-C ports;
  - the saved state adds the hand-off result, the display subsystem's `iommus` count, and every
    DART and mailbox status.
- **Tests:** the tree tests cover the mailboxes, the DARTs and the trimmed list. The `check`
  tests cover a start with nothing plugged in, no role switch, and a refused hand-off.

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
| 3 | v9 | Paste the line in `tools/usb1-omarchy/ssd/update-v10/prepare-command.txt` (pinned to revision 3's commit). It downloads the 41.5 MB kernel package and takes a few minutes |
| 4 | Owner | Restart into iLinux Boot Lab: **v10 starts once**, with Aura's log on the panel |
| 5a | v10 trial | Desktop came up: `sudo ilinux-v10 check`. **KEEP** means `sudo ilinux-v10 commit`. **CHECK** means report the FAIL rows, then decide whether to commit |
| 5b | Owner | Hang or black screen: hold the power button 10 s, start again into iLinux Boot Lab (v9), then `sudo ilinux-v10 logs` |
| 6 | v10 | The device tests below |
| 7 | Owner, macOS | Any time: `bash .../stage-from-macos --logs` copies the logs to `build/` for the macOS agent |

### Device tests after the commit

The agent in Omarchy (or the owner) runs these; the owner plugs, unplugs and listens. `SC` is
`sudo python3 -I -B ~/ilinux/tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check`, which
only reads and records.

| Test | Command, and the owner's part | Pass |
| --- | --- | --- |
| Baseline | `SC baseline` | Every row OK |
| Displays and ports | `SC watch --minutes 15 --label v10-ports`. Meanwhile: a monitor in the HDMI port; then the dock and monitor in each USB-C port in turn, about 30 s each; then a USB stick in each port | A picture on HDMI and on all three USB-C ports (v9.1: two of three, none on HDMI) |
| Speakers | `ilinux-speaker-test status` first. Only if it shows the engine loaded and granted, as on v9: a short sound at low volume | Clean sound; stop at any distortion |
| Microphone | `SC mic --seconds 10` while the owner talks | A level that follows the voice |
| Camera | `SC camera --seconds 5` | Frames arrive (no picture is kept) |
| Touch ID | Not in this sitting: its kit is pinned to v9's kernel, and the DFU rehearsal is still open | — |

Then `sudo ilinux-v10 logs` in v10 and `stage-from-macos --logs` in macOS bring the results back.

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
  `port1` is beside MagSafe (**Likely**). The "Displays and ports" test records the mapping.
- Which engine owns HDMI on J716c: dcpext1 is **Likely**: Aura b20 names it for the J716s, the
  other 16-inch M5. If HDMI stays dark, the trial's logs show whether Aura handed it over.
- That Aura b20 hands over all four engines on this M5 Max as on the J716s is **Likely**. Each
  needs iBoot to have started it (`running` in the ADT). An engine it can't hand over stays
  disabled: that port has no display, and nothing waits for it. `check`'s External engines row
  shows which ones it took.
- That Aura b20 starts from our b19 Stage 1 is **Likely**: b20's notes keep the b19 pairing rules.
  Only the trial shows it, and a failed trial costs a restart.
- Whether the -58 tree changes anything our Wi-Fi, speaker or thermal pieces depend on. `check`
  covers Wi-Fi, and the sitting check covers the rest.
- Mesa and Vulkan 26.3: later, through `pacman -U`, once the kernel is in.
