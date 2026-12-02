# USB1 secondary CPU startup on the 16-inch M5 Max

December 1, 2026. M5 has built and tested one private USB Stage 2 for comparison against the consumed native baseline at `667ee10`. The enrolled USB1 first stage already works. M1 can do the file and sender checks while M5 runs Macintosh HD.

## Where the baseline failed

The owner's photo shows the correct `apple,j716c` device tree, Linux image and initramfs. The bootloader reports that its CPU frequency code does not support chip `0x6050`. The subsequent numbered CPU start attempts are about 108 ms apart. CPUs 1–16 visibly reach `Failed!` in the still. M1's recording resolves CPU 17 and the transition into Linux. All 17 secondaries time out. Aura prunes the CPU map, and Linux reaches PID 1 with one Performance core. The sole worker, its timer, the 64 MiB checksum and all 60 heartbeats pass. The 18-worker test fails. Both Linux block-device counts are zero and the ANS storage node is disabled. [M1 recording analysis](26b131-usb1-native-m1-2026-12-01-result.md)

In this exact Aura revision, the primary prints `Failed!` after waiting for the secondary's shared-memory acknowledgement, with 100 polls separated by a 1 ms delay. The secondary has startup work, including console output, before it publishes that flag. The primary later removes unavailable CPUs from the Linux device tree. The timeout alone cannot locate the secondary's last instruction. The separate frequency message comes from Aura's unsupported-chip lookup. It does not measure clock speed. [Start and acknowledgement](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/smp.c#L599-L662) · [CPU-tree pruning](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/kboot.c) · [Frequency tables](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/cpufreq.c)

## What worked on the same board

Cameron Cooper reported CPUs 0–17 online on J716c, build 26B131, with the same OS-loader version observed here, `mBoot-20457.41.3`. His early stack lists Aura `bd9f3e8273dc` and Linux `dc8f6f77934b`. His later graphics stack pins Aura `9da61857f9d9` and Linux `a59e709c7377`, the sources used for USB1. The early and graphics Aura trees have identical Git blobs for `src/smp.c`, `src/startup.c`, `src/start.S`, `src/smp_asm.h`, `src/payload.c` and `src/cpufreq.c`. Swapping those six files from the successful early report would reproduce our existing source. His exact installed first-stage binary and inherited machine state are still unknown. The separate Omarchy issue also identifies an exact-board user. Its general J714s installer targets a different board. [First-hand 18-core result](https://github.com/aurora-silicon/linux/discussions/142#discussioncomment-19531839) · [Graphics stack pins](https://github.com/cameroncooper/linux/blob/5e11068a1c6d8fccb155bc6e0159cc16107e53ec/Documentation/arch/arm64/apple-j716c-bringup/pins.json) · [Omarchy issue and owner's reply](https://github.com/betizzel/omarchy-m5/issues/12#issuecomment-6904255259)

The candidate backports Ryan Murray's upstream patch that moves reset-path reporting onto the primary. It addresses the shared console being used by a secondary before the MMU is enabled and its startup flag is visible. The primary now prints `Started, MPIDR` after a successful check-in. A secondary reaching the console is a testable hypothesis. The working early board used the older source, and our earlier boot021 UART-isolation trial also timed out under a different loader and firmware. A further failure here should end console-only trials. [Upstream patch and rationale](https://github.com/aurora-silicon/aura/pull/337) · [Earlier CPU1 experiment](attempt31d-2026-10-21-result.md)

## Offline evidence and reproduction

The network-isolated ARM64 Linux VM rebuilt the stage used in the physical baseline **byte for byte** before applying the upstream change. The new build passed the upstream source assertions and the nine existing USB simulation cases, including exact full readback, bad board, short upload, corruption, lost acknowledgement and a deadline. The 14,313,802 bytes following Aura compare byte for byte, covering the supplied DT, no-block Linux kernel, RAM root and boot arguments. The compiler was Clang/LLD 22.1.8 with Rust 1.96.1. Nine sender supervisor tests and 16 USB identity tests also passed on the producer. Actual M1 preflight and the new native CPU count are pending. [Baseline storage controls and VM receipts](26b131-usb1-receipt.json)

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Original Aura Stage 2, independently rebuilt | 4,063,232 | `1d78b7a4679e72c427e5ea0b0b8f460884fe6f732d7afb80d25ce045b914a92b` |
| Quiet Aura Stage 2 | 4,063,232 | `9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d` |
| Shared Linux payload tail | 14,313,802 | `d86a5dda033bf17ccac535c405b56a4e158b64ee576a81f9edf0ceb5c04cdc9a` |
| **Complete file for M1** | **18,377,034** | `81aa06e0dfa6bb9225e213f6cb1509aa961caad555deca491fa069ad504d6979` |

Producer reproduction uses the existing private USB1 inputs and retained VM. From the repository root, fetch the public patch once, then run the offline builder with a fresh output name. The builder verifies the patch digest and the three resulting source files.

```sh
gh api -H 'Accept: application/vnd.github.patch' repos/aurora-silicon/aura/commits/cca5c6c216c4eb4a0e80841a6a61aaf03fc36d88 > build/usb1-quiet-upstream.patch
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-candidate/run.py j716c-inline-candidate-usb1-quiet-repeat --usb1-quiet
```

## M1 handoff

1. Pull main. Receive only `usb1-quiet-stage2.bin` privately from M5. Place it at `build/usb1-quiet-m1/usb1-quiet-stage2.bin` in the M1 checkout. Keep the previous image and receipts in their existing locations. The new and old files are the same size.
2. With the existing M1 sender environment, run the commands below from the repository root. Supply the existing host tools root from the successful USB1 run. Report the four facts: exact quiet file hash, offline preflight PASS, zero USB discovery and zero port opens. Keep M5 running until ready.

```sh
/usr/bin/python3 -I -B tools/m1n1-client/test_usb1_supervisor.py &&
/usr/bin/python3 -I -B tools/m1n1-client/test_usb_identity.py &&
/usr/bin/python3 -I -B tools/m1n1-client/usb1_supervisor.py --quiet-stage2 --host-tools-root "${USB1_HOST_TOOLS_ROOT:?set to the same tools root used for USB1}"
```

3. When the owner starts a new trial, use the existing enrolled USB1 through a **one-time** iLinux Boot Lab selection. Keep Macintosh HD as the saved default. Use the M1 camera on the whole M5 panel and start an independent 120-second timer at Lab selection. When Stage 1 shows **USB controller ready**, run the checked sender once with the same arguments plus `--arm --run-dir build/m1-usb1-quiet-trial-1`. Its own 90-second deadline also applies. Stop at the earlier observation limit, completion, or an unexpected reboot. Return to Macintosh HD. Record an unobserved step as unknown. A sender stop consumes the trial.
4. Record each successful CPU index or failed range, CPU-map pruning, Linux PID 1, online count, pinned workers by type (12 Performance and 6 Super), timers, checksum, heartbeats and both storage counts. Keep raw camera media locally. The panel still says USB1 because the Linux payload is identical. Link the camera result to the new host receipt and its quiet file hash.

| Physical outcome | Engineering decision |
| --- | --- |
| 18 online and 18 pinned workers pass across both types | Preserve the passing bootloader and reproduce the result. Move to the retained Omarchy root with matched graphics and measure menu, typing and launch latency on the internal panel. |
| Some secondaries check in | Compare first success/failure per cluster with Linux's online and worker counts. Investigate the first boundary where those counts diverge. |
| 17 timeouts again | Stop trying console and timeout variations. Compare the successful board's installed first-stage build and inherited CPU state with this run. Qualify an observation that distinguishes early secondary entry from failure to publish its acknowledgement before another boot. |
| Linux PID 1 or full transfer readback is missing | Treat that as a separate regression and preserve the known-good baseline. It supplies no new 18-core result. |
