# USB1 Omarchy kit v8: the community's current M5 Max stack, December 2, 2026

Offline work only. Kit v8 replaces the exact-board fork pinned on November 15 with the
community's current signed package set for this chip, plus one local addition. The Lab's
Stage 1, its boot policy, the firmware and the partitions are unchanged. No Recovery visit is
involved.

## Why

The [v7 session](26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md) showed:

- **Idle cores sleep.** With `j716c.wfi=probe`, idle cores sleep in WFI. One-thread FMA reached
  97.9% of macOS. The SMC ran the fans by itself.
- **The GPU likely sits at its base clock.** It was fully busy but reached only 16% of macOS on
  the ALU test and 22.5% on fill. **Likely, from the ratios:** 22.5% is almost exactly the ratio of
  its base clock to its top clock (338 / 1,578 MHz). This firmware does not report its clock.
- **Something below Linux limits the CPU at full speed.** 18-thread FMA matched the per-cluster
  clock model at 3, 3.5 and 4 GHz. At full clocks it came in 16% below the model, below the
  4 GHz result, while the hotspot held flat at 105.7 °C. Linux showed full clocks throughout.
- **Desktop gaps.** The brightness keys did nothing, the camera housing hid the middle of the
  bar, Omarchy's Bluetooth menu had no tool to open, and pacman had no keyring.

**Confirmed in source**, in the pinned kernel: two reasons the GPU firmware could stay at its
base state.

- It published the GPU's "work in flight" signal only while a program waited for the GPU.
- It applied this Mac's GPU power defaults only when the chip's calibration matched one
  reference unit.

The community kernel removes both, and in that kernel the GPU signals work for every busy
stretch over 16 ms. A community tester on this model reported Cyberpunk 2077 at 55 FPS with no
base-state clamps
([aurora-silicon/linux#3992](https://github.com/aurora-silicon/linux/pull/3992)).

## What v8 is

The community's matched set from
[Aurora ALARM testing-20261202.3](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261202.3),
the same trio as its
[December 3 test kit](https://github.com/aurora-silicon/linux/releases/tag/trio-kit-20261203):

| Part | v7 | v8 |
| --- | --- | --- |
| Kernel | `cameroncooper/linux` `a59e709c`, built locally | `aurora-silicon/linux` [`9177b2d474f8`](https://github.com/aurora-silicon/linux/tree/9177b2d474f8796f237c7429a0770ff55ca6e1cd), the signed `linux-aurora 7.3.0.aurora1-51` package (release `7.3.0-1-51-ARCH`) |
| Stage 2 | the exact-board fork `cameroncooper/aura` `9da61857` | Aura [1.0.0b19](https://github.com/aurora-silicon/aura/releases/tag/v1.0.0b19) (`b226aae1`), built locally from pinned source, plus this board's display row (below) |
| Mesa, Vulkan | `26.3.0_devel.202611101320` | `26.3.0_devel.202612020256` (`d1c183b2`), signed |
| Base root | job 098, 2,819,350,337 B | [job 103](../../virtualization/jobs/103-j716c-v8-root/README.md), 2,857,166,061 B: the same Omarchy userspace, the new modules and Mesa, and `bluetui` |
| Device tree | the fork's J716c tree, projected | the community's J716c tree, projected (below) |

**The local addition.** Aura's table of T6050 display images pairs each board's image with the
macOS firmware it was measured on. This Mac's image under 26B131 is missing, so 1.0.0b19 would
leave the panel on the boot framebuffer. The fork pinned in v4–v7 qualified that image on this
board with the same iBoot, `mBoot-20457.41.3`, and 1.0.0b19 maps that iBoot to 27.2.
[`add_j716c_dcp_row.py`](../../kernel/experiments/j716c-inline-candidate/add_j716c_dcp_row.py)
adds the one row, in the form of the other boards' rows, and changes nothing else.

**The framebuffer kit** is the same kit with that row left out. Aura then leaves the panel to
iBoot, and the desktop draws on the boot picture.

**The device tree** is the community's, with three changes
([`desktop_dt.transform_v8`](../../tools/usb1-omarchy/desktop_dt.py)):

- the onboard SSD controller is disabled, and its driver is refused by `modprobe.d`;
- the SMC clock node is disabled, so Linux cannot rewrite the clock offset macOS shares;
- four Thunderbolt DROM properties are removed. Three of them carry another unit's identity.
  Aura refills a DROM only through aliases this tree does not have.

Everything else the community enables stays enabled.

## New on this boot path

**Confirmed in source** unless marked otherwise.

- **The new Stage 2 behind the old Stage 1.**
  - The installed Stage 1 checks only that the next stage has a run base.
  - The 1.0.0b19 header also carries two new capability bits. The M1 sender's header check now
    accepts them, so the sender changes for the first time since v5.
  - The kit's layout is unchanged.
  - Neither Stage 2 starts or writes the internal SSD in this flow.
- **Changes in Stage 2's own behaviour.**
  - Until it starts Linux, Stage 2 arms a 178-second boot watchdog. If it stops before then, the
    Mac resets to its default startup disk, which is Macintosh HD.
  - It refuses to start Linux if any CPU fails to start. v7 started all 18.
  - It moves the kernel into the 128 MiB execution window. This kernel is built for that.
  - It still appends `idle=nop`. This kernel overrides it once its drivers have probed, and then
    idles in WFI with no switch.
- **The power-management processor starts for the first time.** The GPU waits for it, through the
  performance controller and the power controller. If it fails, the desktop runs without the
  GPU, and the hardware report shows it.
- **Hardware that never ran under this boot now starts:**
  - all three USB-C port groups, the MagSafe controller and the external display engines;
  - the audio graph: six speaker amplifiers, the headphone codec and the microphones;
  - the neural and media engines;
  - fan control. Our tools only read the fans.
- **Speakers stay at a silent floor** until a speaker-protection daemon holds the lease. v8 has
  none, by design. The headphone jack does not depend on it.
- **Off in v8:**
  - **Touch ID:** it needs a store on the internal SSD.
  - **USB4/Thunderbolt tunneling:** likely off without the DROMs. Plain USB-C data and
    DisplayPort over USB-C do not use them.
  - **The kernel's GPU thermal governor:** this tree gives the SoC die zone no trips on J716c, so
    the governor stays idle.
  - **The kernel's CPU fast-die limit:** enabled on J714s only.

  The CPU thermal manager from v7 therefore stays.

## Desktop and measurement changes

- **The bar** stays at the top with its middle empty, clear of the camera housing. Indicators move
  left; the clock sits beside the status icons.
  [`desktop-defaults`](../../tools/usb1-omarchy/overlay-root/usr/local/lib/ilinux/desktop-defaults)
  changes only Omarchy's untouched files. It also slows the pointer slightly (sensitivity −0.15).
- **Bluetooth:** `bluetui` is in the root, the tool Omarchy's Bluetooth menu opens.
- **pacman** gets its keyring at boot, in the background, with signature checks on.
- **The firewall** is no longer masked: this kernel has nftables.
- **The hardware report** adds four rows:
  - the panel backlight, which the brightness keys need;
  - the keyboard light;
  - the sound card names;
  - the camera.

  It also recognises this kernel's idle messages.
- **The thermal qualification** logs each load's FMA rate every second, from a rebuilt `cpubench -p`.
  It writes results as they arrive. A stop signal ends it in order: the safe ceiling comes back
  and the summary is marked "interrupted".
- **GPU clock reporting:** this firmware maps to a telemetry protocol that can report the GPU's
  performance state in `agx_stats`. Whether 26B131's GPU firmware sends those records is
  **Unknown**.

## Offline results

- **Base root (job 103):** `ROOT_ASSEMBLY_PASS`.
  - Each package's signature matched its pinned key: Aurora's for the kernel, Mesa and Vulkan;
    Arch Linux ARM's for the Vulkan loader and layers and for `bluetui`.
  - Stock Mesa was the only package removed.
  - The new module tree holds 2,004 modules, 183 MB.
  - The package guard refused a protected change.
- **Stage 2:**
  - Built twice, with identical bytes both times.
  - The source archive matches the community package's pin, and nine selected files match
    GitHub's blob ids at `b226aae1`.
  - The same tree built with the community's flags is not byte-identical to their published
    binary. The differences are address offsets throughout, consistent with different build paths.
- **Kits:** both are 50,863,039 bytes with the same 17,729,390-byte head. They differ only in
  Stage 2.
- **VM:** both kits passed. The project VM has no frequency driver, SMC, display or GPU. Each
  kit booted the new kernel to Omarchy's default target with no failed unit. Checks:
  - the desktop defaults reached the image's files, keeping their owners;
  - pacman's keyring was set up at boot;
  - `bluetui` was present;
  - the thermal manager held the safe ceiling, and the qualification refused to start;
  - the kernel's own Wi-Fi module matched its pin, then loaded and unloaded;
  - the baseline and GPU report ran to the end;
  - the firewall unit started on nftables;
  - the SSD driver was refused;
  - the hardware report ran.

  **One finding, fixed in the check:** Plymouth's boot-splash daemon crashed in the first v8 VM
  run.
  - **Confirmed in the binaries with REA:** its library reads the first console in
    `/proc/consoles`, returns nothing when that file is empty, and the daemon compares the result
    without checking it.
  - Under this kernel, the VM's virtual serial console registered after the splash started. v7's
    kernel registered it earlier.
  - The VM check now keeps the Mac's `console=tty0` and adds the serial console after it, and the
    daemon then starts normally.
  - **Likely:** on the Mac the panel console is there from early boot, so the crash does not
    happen. The hardware report's *System services* row would show it if it did.
- **Tests:** 58 image-tool and 22 sender tests pass. New tests cover:
  - the v8 projection and its refusals;
  - the v8 add-on: no module swap or firewall mask, the SSD driver refused, the retired idle
    switch refused;
  - the desktop defaults;
  - the qualification's per-second rates and its stop handling;
  - the sender's header rule.

## M1 handoff

Kit v8 runs on its own base root. Add these files to `build/usb1-omarchy-m1/`, delivered as
the folder `usb1-omarchy-m1-v8` with a `SHA256SUMS`:

| Profile | File | Bytes | SHA-256 |
| --- | --- | --- | --- |
| (base) | `omarchy-base-v8.cpio.zst` | 2,857,166,061 | `74bc8d69b5172b59423edaf9fdf302445645b249a6e5dc9117e4a708cf1253dd` |
| `desktop-v8` | `omarchy-kit-v8.bin` | 50,863,039 | `245f52640220063c1f9f0394b731023244eeaebc9b574afe3446b1ffae351391` |
| `framebuffer-v8` | `omarchy-kit-v8-framebuffer.bin` | 50,863,039 | `4ac48d4dfd6c853cc2f358881da5fa91eca7281322d511e9fa699cc730e029c7` |

Keep the v7 files and `omarchy-base.cpio.zst` as the fallback. **New for review:**

- the sender's header rule. The rendered sender's digest is now `852f08bc…37aa`.
- the two v8 profiles;
- the Stage 2 patch;
- the v8 projection;
- job 103;
- the desktop defaults and keyring unit;
- the hardware-report rows;
- the qualification's checkpoints.

**Order proposed for review:**

1. Boot `desktop-v8`.
2. If neither a desktop nor useful text appears within the existing two minutes after vector
   acknowledgement, power off and boot `framebuffer-v8`.
3. If that also fails, boot v7's `desktop-wfi` on the v7 base.

A Stage 2 that stops before Linux starts resets the Mac to Macintosh HD within three minutes.
The transfer is 34.5 MB longer than v7's, about five seconds.

## What to do in the session

1. On AC, lid open. Join Wi-Fi, then run `ilinux-hw-report`. Note these rows:
   - *CPU idle*, *GPU driver*, *Thermal manager*;
   - *Panel backlight*, *Keyboard light*, *Sound*, *Camera*.
2. Run `ilinux-gpu-report`. Also save `sudo cat /sys/kernel/debug/aurora-g17/firmware_reports`,
   which shows whether the GPU firmware sends performance-state records.
3. Run `ilinux-thermal-qual` (about 23 minutes). Its summary now shows each load's rate over its
   first 10 s and its last minute.
4. If time allows, run `ilinux-baseline`.
5. Try the brightness keys, Omarchy's Bluetooth menu and headphones in the jack. Optionally plug
   a USB-C device or display into a left port.
6. Copy the result folders off over Wi-Fi, then shut down normally.
