# 26B131 stock Lab recovery check

November 30, 2026. One owner-approved stock recovery check for the existing
**iLinux Boot Lab**. The target is an Apple-signed stock macOS boot on the Lab.
M1 observes and records the result. Native Aura and Omarchy testing follow a
successful stock baseline and a separately reviewed handoff.

## What changed after the installer restart

- M1's [report](attempt31az-installer-return-2026-11-30.md) records an
  installer-triggered restart, the owner's report of a custom-kernel boot
  failure, and a successful manual Macintosh HD desktop return. No exact
  failing-object identity came from that screen.
- Guarded desktop inspection identified the running volume as Macintosh HD
  on 26.6.2 / 25G83. The distinct mounted Lab System volume now contains
  **27.2.1 / 26B131** and has Apple OS-update snapshots. The shared system
  firmware reports **mBoot-20457.41.3**. The Lab's own running OS-loader
  identity and completed stock boot remain unverified.
- The owner's authenticated read-only check reported **Original Full** and
  **Lab Permissive**, both successful. The guarded selected-object probe
  isolated **SELECTED_PATH_MISSING**. The policy contained a configured
  custom selection, but its resolved Preboot path returned ENOENT. That is
  stronger evidence than the earlier undifferentiated REFUSED. It supplies no
  payload identity or bootability claim. Apple's policy format describes the
  CustomOS manifest reference as the payload iBoot uses in place of the
  stock kernel. [Apple’s LocalPolicy field description](https://support.apple.com/en-ca/guide/security/secc745a0845/web).
- The pre-refresh boot021 copy and restoration receipts remain intact.
  That historical installed-payload observation cannot qualify boot021 on
  the refreshed lab. Macintosh HD remains the independently observed return
  route. There was no new Linux boot in the installer restart.

The working diagnosis is a stale custom selection left across the Lab
refresh. A one-time Lab-only switch to Apple's stock Full Security policy
tests whether the signed Lab system is usable before trying a new custom
object. The exact way Apple repairs the selection on this unit is
unverified until the stock test and readback. The owner separately approved
this specific Lab-only repair. This scope includes no image enrollment,
volume creation, erase, or change to Macintosh HD's security policy.

## One Recovery visit and one stock Lab start

1. From Macintosh HD, save work and keep the laptop on power. Shut down from
   the Apple menu. Hold the power/Touch ID button until **Loading startup
   options** appears. Choose **Options → Continue**. Keep M1 available for
   notes or camera evidence. Keep authentication and identifying material
   out of the recording. [Apple startup options](https://support.apple.com/en-gb/guide/mac-help/mchlp1034/27/mac/27).
2. If Recovery asks for a startup system, choose **iLinux Boot Lab** and
   authenticate locally. If a paired-Recovery choice is needed, use Apple's
   documented Option-held volume selection from Recovery only when this
   interface names the Lab clearly. If the workflow cannot identify or
   authorize the Lab, stop the repair and return to Macintosh HD. Take a
   short note of the exact screen. [Apple paired Recovery](https://support.apple.com/en-mide/guide/security/sec4cf9d63a6/web).
3. Open **Utilities → Startup Security Utility**. Select **iLinux Boot Lab**.
   Review the displayed system name immediately before applying **Full
   Security** to that Lab once. If the only target is Macintosh HD, the
   target is ambiguous, or Apple reports an error, stop with the exact
   wording. Avoid a reinstall, erase, command-line policy write or manual
   default selection during this visit. [Apple’s per-volume security procedure](https://support.apple.com/en-afri/guide/mac-help/mchl768f7291/mac).
4. After the Lab policy change succeeds, use Startup Options to choose
   **iLinux Boot Lab** for one stock startup. A normal local login or Setup
   Assistant is the positive checkpoint. If the error recurs, record the
   full wording and available choices, then choose **Macintosh HD** using
   the previously successful fallback. Avoid repeating the Lab boot.
5. At a successful Lab desktop, verify the mounted startup volume and run
   `sw_vers` to capture the OS version/build. Then return to Macintosh HD
   using one-time Startup Options. M5 will check the installed Lab object
   reference, Lab runtime firmware evidence, and Original/Lab policy state
   before a new custom attempt. Desktop and default Startup Disk are
   separate observations.

Negative results still resolve a concrete branch: Lab unavailable in
Recovery, policy switch refused, Apple stock boot accepted, or boot failed
after the policy change. M1 should record which branch occurred, exact
screen wording, the displayed startup volume/build if reached, and
Macintosh HD return. Linux, physical USB and performance stay marked
**NOT RUN** for this visit.

## Custom boot and Omarchy after the stock checkpoint

I inspected the exact retained Aura Stage1 executable. The diskless REA/Ghidra
address queries did not resolve either function in the PIE image. LLDB resolved
both ELF symbols, and its ARM64 disassembly matched the public source's
fallback decision and host-proxy entry. An admitted host request enables the
framebuffer, enters the synchronized proxy, and waits for a next-stage entry.
A factory Stage1 with no embedded valid payload uses an available CDC or KIS
carrier, or halts in the bounded failure case. This explains why the first
future test needs evidence of Aura entry and cannot assume a bare Stage1 will
launch Omarchy by itself.
[Public Stage1 logic](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/main.c#L84),
[public fallback decision](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/stage1_proxy.c).

Cameron Cooper's same-board J716c report on 26B131 demonstrated 18 online
CPUs. A later pinned Aura/kernel/Mesa run exercised accelerated Hyprland on
this board. Keep those exact-board results as the hardware baseline. Generic
Stage1 transport, Linux USB gadget rebind, a 2.8 GB root transfer, and the
independently verified return path are separate milestones.
[Exact-board reports](https://github.com/aurora-silicon/linux/discussions/142),
[matched source pins](https://raw.githubusercontent.com/cameroncooper/linux/5e11068a1c6d8fccb155bc6e0159cc16107e53ec/Documentation/arch/arm64/apple-j716c-bringup/pins.json).

The exact 16 KiB Linux Image and retained RAM collector passed a new
diskless, networkless four-vCPU ARM64 VM control: PID 1 loaded, four pinned
worker/timer checks and the 64 MiB checksum passed, and all 60 heartbeats
arrived before the host stopped the guest at 90 seconds. This result is for
the kernel and collector pairing. Offline Stage1/Stage2 format checks also
passed. [Reproduction and native limits](../../tools/j716c-ram-diagnostic-offline/README.md).

The first matched custom test should cover loader identity, an early visible
or serial milestone, then a small RAM Linux collector once the local DT and
boot path qualify. The reference kernel includes built-in NVMe support, so
a small initramfs alone cannot establish storage isolation. Use a reviewed
diagnostic DT or build profile, a verified return path, a bounded observation
window and a fresh owner-approved lab enrollment. Then run the prepared
Omarchy root with actual GPU rendering and input evidence. Compare CPU,
memory, compositor responsiveness, energy and thermals against the same Mac
running macOS under matched workloads. Online CPU count and software EGL are
insufficient for parity.
