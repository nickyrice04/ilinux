# 31AZ — J716c Omarchy offline build, November 30, 2026

Native boot remains on hold. No firmware, macOS boot object, Startup Disk,
security policy or APFS change was performed.

## Selected stack

M1's [31AY review](attempt31ay-m1-offline-2026-11-30.md) passed 99 tests and
recommended keeping Cameron Cooper's exact-board source and firmware pins.
His bounded J716c hardware runs reported all 18 CPUs, N1 Wi-Fi and accelerated
Hyprland on the internal panel. The earlier simpledrm result used a different
revision from the later accelerated result. The Omarchy M5 repository's
installer releases and the newer Aurora daily work remain useful comparison
sources. M1 found no complete alternative deployment with the same J716c
firmware, loader, kernel, device tree and graphics evidence. [J716c results](https://github.com/omacom/linux-aurora/issues/293),
[board-specific status](https://github.com/cameroncooper/linux/blob/j716c/status-2026-11-11/Documentation/arch/arm64/apple-j716c-bringup/README.rst),
[Omarchy M5 community thread](https://github.com/betizzel/omarchy-m5/issues/12).

| Component | Selected identity |
| --- | --- |
| Board | 16-inch M5 Max, J716c / Mac17,6, T6050 |
| Required native lab firmware | macOS 27.2.1 / 26B131, OS mBoot 20457.41.3, with the retained local firmware checks |
| Linux | Cameron kernel `a59e709c7377`, 16 KiB pages, release `7.3.0-j716c-bringup-unified`, 1,749 same-build modules |
| Aura | `9da61857f9d9`, separate Stage2 and factory proxy Stage1 retained from 31AY |
| Graphics | Published Mesa and Vulkan packages at `10161a78e60`, loader `1.4.363.0-1`, all three package hashes exact |
| Root | Existing Attempt 27 Omarchy userspace with the new modules, graphics and package-update guard |
| Hyprland | Existing `0.56.2-7` |

The public graphics package transaction verified Aurora/Arch Linux ARM
signatures and completed with stock Mesa as its sole removal. The supplemental
Arch Vulkan Mesa implicit layers package was selected to satisfy the signed
Aurora package dependency. The Hyprland 0.57.2 transaction was refused by ALPM,
first for Aquamarine/Hyprgraphics SONAMEs and then for JPEG XL 0.13 dependencies
of the newer Hyprgraphics. The existing Hyprtoolkit also depends on the old
Aquamarine and Hyprgraphics SONAMEs. Keeping 0.56.2 avoids a partial upgrade
across these dependencies. The source build and the community measured
binaries retain their distinct kernel and loader identities from 31AY.

## Offline results

- Manifest validation checked all 15 retained local 31AY artifacts. All 39
  stack, package guard and lease tests passed when rerun on M5. The
  prior exact-board static DT remains a reference with foreign per-unit data.
- Job 098 assembly v3 completed with guest and host exit 0. The five selected
  module families resolved with matching vermagic. Dynamic ELF relocation and
  the installed Asahi Vulkan ICD check passed.
- The installed ALPM package hook refused a signed reinstall on the unqualified
  virtual board, and the existing Vulkan loader hash was preserved.
- The tested diskless ARM64 VM ran the exact archived root and kernel with
  16 KiB pages, eight virtual CPUs, systemd as PID 1 and no network. The
  compositor version command ran as the Omarchy user. GPU userspace link
  loading and software EGL 1.5 passed. The system powered down with the
  smoke marker and host exit 0.
- The shipped Lua entry file passed `luac -p`. Hyprland's `--verify-config`
  printed `config ok` for both the full Omarchy config and a one-timer
  fixture, then exited 139 in both. A minimal config without the timer
  exited 0. The isolated fixture reproduces a config-only teardown failure.
  The on-screen desktop session was not exercised by this run.
- No native timing, power, graphics, NVMe, networking or CPU-start claim comes
  from these tests. 31AY's built Mesa source tests remain 175 pass / 4 fail,
  with 179 pass in the separately recorded test-only derivative. 31AZ uses the
  pinned published packages.

Private archive: `build/j716c-31az-build-v3/job/out/omarchy-31az.cpio.zst`.
Size `2819350209` bytes. SHA-256
`e3323a06f42d56d14478ca2d9ea2af4c9dbb955e066db5923b5833809de77184`.
See [job recipe and pins](../../virtualization/jobs/098-j716c-omarchy-root/README.md)
and the [M1 handoff](../../tools/m1n1-client/attempt31az-instructions.md).

## Before a restart

1. Establish the lab-local 26B131 boot environment and recovery pairing using
   a verified Apple installer and an approved preservation plan. The current
   lab boot firmware has no new verification. A change in system firmware
   alone does not prove which boot firmware the lab loads.
2. Build and qualify the matching partition-free Aura loader/USB transfer
   with local device-tree data and applicable firmware. The factory Stage1
   compiled by 31AY and the VM's virtual boot path do not perform that handoff.
   Prepare a small early Linux receipt and a bounded full RAM-root transfer.
   The lab candidate also needs a real desktop-session check to qualify the
   retained compositor.
3. Verify an independent return to Macintosh HD and requalify boot021 on the
   selected lab firmware. Bind the one-shot test and return to a fresh kit
   before any approved boot selection or restart.

The first physical run should report the actual loaded firmware, Aura/kernel
build identities, CPUs 0–17 and cluster topology, native G17C renderer, panel
and input responsiveness, and N1 connectivity. NVMe starts with read-only
identification. Performance and efficiency comparisons follow on the same M5
with matched workloads, control of thermal conditions, and an actual native
renderer. No firmware transition, boot or rollback was run for 31AZ.
