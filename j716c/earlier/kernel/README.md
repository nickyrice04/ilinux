# J716c kernel trial preparation · December 17, 2026

**Build 58 is still the default.** Build 71 exists only in this project. No boot was requested. No trial is armed. Neither the original EFI entries nor the installed modules, services, sleep policy or thermal limits were edited. Keep using this Linux session.

## What is ready

| Item | Evidence |
| --- | --- |
| Active boot | Aura b19 loaded the custom b20 loader for the J716c, 7.3.0-1-58-ARCH with 16 KiB pages. The four boot measurements matched the committed iLinux v10 record. |
| EFI readback | The owner ran the read-only [preflight](preflight.py). The loader, image, device tree and initramfs on EFI matched those boot measurements. The old focus2 marker was spent. The proposed new paths were unused. [Result](efi-check.json) |
| Fallback | The private recovery copy includes the exact build 58 module contents and a byte-identical reconstruction of the three v10 files. The original loader matches the measured default. The actual recovery mechanism is the untouched v10 on the SSD. A boot through that fallback after a failed build 71 has not been tested. |
| Candidate | [Aurora testing-20261216.9](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261216.9), [recipe](https://github.com/aurora-silicon/alarm-aurora/blob/testing-20261216.9/packages/linux-aurora/PKGBUILD), kernel source e5ad5200035c. SHA-256 and the detached package signature were verified against the existing Aurora key. The locally assembled image, board file, initramfs and loader copy have local hashes. The package signature does not cover the modified files. [Report](trial-71/report.json) · Manifest |
| Compatibility | 130 loaded driver names on the reference boot accounted for. 128 resolve as modules and ecc and ecdh_generic are built in. All 2,009 module files have the expected version. Verified the five early modules for SART, NVMe and Btrfs in dependency order and checked the init script in the compressed archive. Runtime initialization is untested. |
| Loader | The trial copy preserves the b20 executable, partitions and command line. Only the three payload paths change to aurora/eye71. No firmware or macOS visit needed for this preparation. |

The [builder](prepare.py) pins the v10 tools and validates the old tree before applying their display, DROM, SMC and keyboard checks to the signed build 71 board. The newer tree already supplies the SD reader. Its PCIe port, address mapping, reset, interrupt wiring, IOMMU and power dependencies matched the working tree after resolving references. Reapplying the old SD patch would fail. The new board file preserves Aura handoff of all four external display engines, removes the four Thunderbolt DROM entries and adds 76 sensor channels. All three GPU voltage tables have 14 entries and the expected layout. CPU frequencies and levels match build 58. The new estimates for all 16 and 21 operating points warrant measurement.

The private copies contain hardware data and partition references. Keep them local. File modes in this rehearsal are for private storage. Do not copy this directory wholesale into /usr or EFI. Do not run pacman hooks or ilinux-v10 prepare for this candidate.

## Before the next planned restart

The checks below ran on build 58. Run them as the normal desktop account from ~/Projects/eyelinux. These commands cannot arm a trial. The media option uses 18 generated frames and requires idle codecs.

```sh
python3 -I -B kernel/preflight.py --verify-copy
python3 -I -B kernel/test_offline.py
python3 -I -B kernel/compare.py --media
eyelinux-status --verify
```

The first command validates the cached loader copies, running boot, signed package and 4,339 private files. The second includes negative tests for changed board data, SD pins, GPU references, loader changes and malformed boot records. It simulates both software version guards. The third checks the boot measurements, module content, SSD, panel, stock Vulkan enumeration, CPU policies, fan and thermal readings, codec nodes and disabled suspend policy. The hardware and stock decoders agreed on frame count, timestamps and image content within the existing quality thresholds. Minimum SSIM was 0.999987 and minimum PSNR was 72.17 dB. This measured correctness on build 58 only.

For a fresh EFI readback, the owner can use `python3 -I -B kernel/preflight.py --read-efi` from a local terminal. Only fixed-path file tests and reads use sudo. A queued or unfamiliar marker blocks proceeding. Do not remove a previous marker to make a check pass.

## What remains before promotion

1. **Plan a stock first boot.** The installed automatic CPU service rejects kernels other than build 58, while the thermal wrapper falls back to the vendor manager. Plan to skip the optional requester for the trial only so it does not repeatedly restart. Preserve the ceiling service, thermal daemon, display guard and module cleanup mask. The private Vulkan driver, DSH worker and some game tooling also check the kernel version. DSH requires its qualified driver. The full status command can therefore report expected failures on 71. Keep the guards until a trial verifies the relevant paths.
2. **Prepare a separate one-shot installation after review.** No system installer has been run. Recheck the live EFI files and marker, verify unused paths, and use a root-owned copy with normal permissions for the separate build 71 module directory. Install the three separate files and trial loader only after validating all bytes. Recheck the default and fallback before selecting a single Aura trial. Stage 1 consumes the trial marker first. If a trial stalls after Linux starts it can still need a manual power cycle. Leave the default untouched during qualification.
3. **Use one session for qualification.** First run `python3 -I -B kernel/compare.py --media` with the internal panel on. Check system logs, desktop input, Wi-Fi, ports, audio, Touch ID, graphics and the on-battery idle baseline. On AC, qualify private Vulkan with bounded rendering and model tests before allowing DSH. Compare CPU placement, stock and adaptive limits, temperatures, fans and energy per job before enabling any CPU extensions. Retain build 58 until the complete desktop and recovery path have passed.
4. **Keep sleep separate.** The failed build 58 test used freeze with pm_test=devices. That tests the suspend-to-idle device path. It never established which driver failed. Both package configs use DRM_ASAHI and lack DPM_WATCHDOG and PSTORE_CONSOLE. The [build 71 GPU code](https://github.com/aurora-silicon/linux/blob/e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0/drivers/gpu/drm/asahi/driver.rs#L365-L385) gates its firmware suspend callback on the sleep path. The [other GPU stack's deep restart change](https://github.com/aurora-silicon/linux/pull/6522) does not establish recovery from this failure. Arrange a reset-surviving trace or independent diagnostic console before another supervised PM test. Do not enable suspend on lid close. [Lid evidence](../lid/README.md)
