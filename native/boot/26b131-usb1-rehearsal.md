# Community USB boot rehearsal for J716c

**Stock staging update after the first visit.** The v1 stock kit stopped on an unmounted APFS System device before publishing any files. Use the v2 stock ZIP and stock copy page for the next visit. The USB payload and the storage isolation results below still apply. [M1's report](26b131-usb1-stock-return-m1-2026-12-01.md) · [Replacement stock kit](26b131-usb1-stock-v2.json)

December 1, 2026. The next restart can be used to restore the stock 26B131 Lab and stage USB1 from that same desktop. M1 needs the private transfer bundle and the two copy texts before shutdown. Physical USB contact, loaded firmware, secondary-core work, GPU operation and Omarchy performance are outstanding. [M1 handoff](../../tools/m1n1-client/26b131-usb1-lab-handoff.md) · [Artifact and test receipt](26b131-usb1-receipt.json)

## What changed after M1's source review

The installed first stage is Cooper's USB-first Mac17,6 build at `613799ecc899`. Its wrapped Mach-O is the 153,190,400-byte image identified in the receipt. The second stage uses the retained graphics Aura from `9da61857f9d9` and the matching Linux source at `a59e709c7377`. The existing sender's Python bytes match `77e769dc6ed1`. The stage that stopped at `R2 10 START CORES` in the last run used another entry path. [Previous physical observation and source comparison](26b131-ram2-community-usb.md) · [M1's source review](26b131-community-usb-m1-review-2026-12-01.md)

In an isolated ARM64 Linux guest we assembled the final Stage 2, Image, DT and PID 1, and ran the transfer with a simulated USB peer. The test executes the upstream board check, serial write and gzip upload code, and the transfer-through-acknowledgement block of the J716c sender. The added readback compares every submitted byte in 64 KiB chunks following decompression. The sender adjusts the run-base field and appends four zero bytes. Comparing staged RAM against that actual submission avoids confusing its hash with the private input file's digest. The fixture supplies the allocation, board data and acknowledgement. It does not execute the simulated target as firmware.

| Offline case | Observation |
| --- | --- |
| Correct board and exact file | Full image compared and one simulated handoff acknowledged |
| Wrong board or damaged source file | Refused before transfer |
| Disconnection, short decompression, corruption beyond the header, or bad BootArgs | Stopped before handoff |
| Unresponsive decompressor | Confirmed the sender reached the blocked decompressor; the independent parent terminated the process group at 8 seconds |
| Lost handoff acknowledgement | Exactly one request, recorded as unknown, no resend |

The same VM ran the six retained upstream suites and local identity tests on the fresh first-stage inputs: 26 passed. A physical trial will need the M1's actual serial environment, the full-readback sender and an end-to-end time budget imposed from outside the process. Stage 1 contact, vector acknowledgement and Linux PID 1 are three distinct observations.

## Evidence for keeping Linux off the SSD

Job 096 built a diagnostic variant of the community kernel with 16 KiB pages and SMP. Its embedded config matches the build config byte for byte. The entire block layer, module loader and `/dev/mem` are excluded. Apple NVMe, generic NVMe, USB mass storage and virtio block cannot provide a block device to this image. The supplied DT also disables onboard ANS, retains the matching SART binding and carries zero Thunderbolt DROM properties. Thirteen DT tests passed. The hardware's final firmware-adjusted tree remains a native observation.

Two 4-vCPU, 4 GiB VZ guests booted the same five-entry initramfs with the same disposable file-backed virtio and NVMe disks. Neither guest had a network adapter or host share. The storage-enabled comparison kernel identified the virtio disk, reported nine block entries, and PID 1 stopped before the workload. The diagnostic reported zero through both sysfs interfaces, could see neither virtual disk, and completed the 60-second collector with four pinned workers, passing timers and a 64 MiB RAM checksum. Both disposable files retained their original hashes. The comparison kernel did not enumerate the virtual NVMe namespace. The compiled-out block layer is the independent assurance for Linux SSD isolation on this diagnostic.

The Linux root is an initramfs containing only `/init` and four mount directories. The collector uses procfs, sysfs, devtmpfs and tmpfs. Apple's bootloader and the Lab enrollment use the internal disk to load/store Stage 1; Linux has no disk-backed root or swap. The desktop kernel, GPU, real 18-core performance and native SSD speeds are separate experiments.

## Reproduce using retained private inputs

Run from the repository root. Use fresh output names. The kernel build command below is for a new checkout with its private inputs restored. Where the qualified output already exists, start with the integration command. The integration checks the [USB1 input manifest](../../virtualization/jobs/099-aura-usb-offline/usb1-inputs.sha256), the linked config, the supplied DT and the transfer package. It requires the project's networkless build VM and its existing locking convention.

~~~sh
/usr/bin/python3 -I -B virtualization/jobs/096-j716c-community-kernel/build-host.py --approved-build-window --ram-only --inputs build/j716c-community-kernel/inputs --output build/j716c-usb-no-block-v2
/usr/bin/python3 -I -B tools/j716c-ram-diagnostic-offline/qualify_usb.py usb1-integration-repeat
~~~

On M5, reproduce the stock-kit checks offline. The stock command requires the signed Lab desktop, matches the running snapshot and both volume groups, and publishes the two staged files exclusively after checking both policies. Paired Recovery reads its writer directly from Lab Data. The ready kit passed ten stock cases, three copy-command cases, four Recovery tests and seven classifier tests. No target action is part of these commands.

~~~sh
/usr/bin/python3 -I -B tools/usb-lab/prepare.py build/usb1-stock-lab-repeat
/usr/bin/python3 -I -B tools/usb-lab/test_kit.py build/usb1-stock-lab-repeat
~~~
