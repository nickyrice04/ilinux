# USB1 secondary entry on J716c

December 1, 2026. **The quiet run still showed one CPU online.** M1 verified the full submitted image and received the vector acknowledgement at 4.703 seconds. The owner saw the failed starts and the one-CPU Linux panel. Recording ended early. The 60 completed heartbeats and the detailed 12 Performance / 6 Super worker comparison belong to the preceding baseline. [Quiet run](26b131-usb1-quiet-native-m1-2026-12-01-result.md) · [Recorded baseline](26b131-usb1-native-m1-2026-12-01-result.md)

## Exact-board comparison

Cooper’s J716c report identifies the same Mac17,6, macOS 26B131 and OS-loader `mBoot-20457.41.3`, with Linux CPUs 0–17 online. His source history identifies `613799ecc899` as the factory USB-only first-stage lineage. The configured-recovery successor describes a limited fixture. Neither his Aura nor his Linux fork listed a release binary in this check. The working owner's first-stage enrollment bytes and full runtime state remain unverified. The M5 Pro raw-boot report used a different board, boot-object format and beta stub. It does not establish a beta requirement for this Max. [Owner's J716c result](https://github.com/aurora-silicon/linux/discussions/142#discussioncomment-19531839) · [USB lineage](https://github.com/cameroncooper/aura/commit/613799ecc8990ccdc04d54ad81ed44a583b9b79e) · [Configured-recovery scope](https://github.com/cameroncooper/aura/commit/731fa054e03cd8734f776cf52eb5511543342569) · [Board-by-board reports](https://github.com/aurora-silicon/linux/discussions/142)

I reconstructed our complete first-stage envelope from the retained community build, compared every byte with the package previously verified on the Lab, and compared the embedded raw Aura with the full original raw file. Both comparisons passed. The 153,190,400-byte envelope includes the loader reservation, alignment and a 134,217,728-byte Linux execution window. Its size is consistent with the 128 MiB window in the board owner's report. Our sender's successful board and staging checks also establish the expected board, EL2, revision-3 boot arguments, the upstream parked-core precondition and sufficient inherited space at handoff. These checks apply to the primary's view. [Reproduced package pins](26b131-usb1-receipt.json) · [Sender guard](https://github.com/cameroncooper/aura/blob/77e769dc6ed1fd204119fa50f930eb1a56ce7861/proxyclient/tools/chainload.py)

In the quiet build the initial assembly UART helper is a single return instruction, and secondary C startup skips the earlier console output. The primary waits on an acknowledgement that is published **after** stack selection, CPU initialization, exception initialization and entry into the SMP routine. The earlier `Failed!` therefore covers several distinct boundaries. Linux receives a pruned CPU tree after that decision. [Pinned startup assembly](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/start.S) · [Startup C](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/startup.c) · [SMP](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/smp.c)

## What one boot can now tell us

Each secondary writes one byte per milestone in its own row of Aura's existing shared RAM section. The first hook runs at the start of the Stage 2 reset routine, before any stack use. The second runs after the first stack read. The other hooks mark entry into C, return from CPU initialization, and the point just before the normal startup acknowledgement is published. The primary independently reads the actual acknowledgement flags. The trace selects a physical row from architectural cluster/core affinity and also checks the firmware's 18-slot map on the primary. An unexpected affinity has a separate row. The production image contains no raw-address reporting in these added lines.

The primary takes a sample after all existing attempts, displays it for five seconds, samples again for late arrivals, and holds that second result for five seconds before Linux continues. Per-core timeout and start sequencing use the preceding quiet build's implementation. Earlier stages and Linux remain byte-identical. The two new screen rows start with `T3`. Bit 0 is physical slot 0, bits 0–11 cover the Performance cores, and bits 12–17 cover the Super cores. `self` marks the boot core. The control exercises the same writer on the primary and checks an initially empty table. A positive secondary mark establishes execution through that store. Missing marks alone cannot distinguish no entry, entry into another image, a fault before the store completed, or lack of visibility to the primary. Hooks and their memory barriers can affect timing. Linux's online and worker counts remain independent checks.

| First observation on a validated sample | What to examine next |
| --- | --- |
| Zero secondary reset marks and zero secondary acknowledgements | Concentrate on the handoff **before observable Stage 2 entry** and secondary visibility of shared data. Seek the successful owner's packaged first-stage digest or first-stage build recipe. |
| Reset marks, then missing stack or C marks | Inspect stack selection and the first successful stack access for the affected physical slots. |
| C entry with missing initialization or preflag marks | Narrow the interval to CPU initialization, exception setup or the handoff into the SMP routine. |
| Preflag marks without matching acknowledgements | Compare the firmware’s logical CPU index used by the spin table with the physical affinity row, and check publication/visibility. |
| More check-ins in the late sample | Investigate late arrival and slot attribution using both snapshots. |
| All 17 secondaries acknowledge | Verify Linux runs one pinned worker on each of 12 Performance and 6 Super cores. If Linux sees fewer, inspect the device-tree handoff. Preserve the passing loader before testing the Omarchy desktop. |
| Unreadable rows, failed control, or missing panel | Report the observed boundary and leave the missing measurements unknown. |

## Offline qualification

The network-isolated ARM64 VM reproduced both historical Aura binaries before building the trace. Its native fixture executed the common assembly writer for all 18 affinity slots and six phases, tested repeat writes and invalid affinities, and checked every byte for aliasing. The ELF checker matched the actual reset branch, hooks, affinity read, common writer, initialized row extent and placement. The trace package passed nine simulated transfers including full readback, corruption, interruption and lost acknowledgement. Its Linux suffix compares byte for byte with both physical baseline packages. The baseline's no-block kernel, disabled ANS tree and RAM root therefore carry forward. The M5 has not run this diagnostic.

| Private artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| New Aura Stage 2 | 4,063,232 | `7b9693f3b97d65cf22190ebe9c75e25426dd47debf794b31b43826523b33b389` |
| Shared Linux suffix | 14,313,802 | `d86a5dda033bf17ccac535c405b56a4e158b64ee576a81f9edf0ceb5c04cdc9a` |
| **Complete M1 transfer file** | **18,377,034** | `95027ca54f7bd914bfdd8209f55b4906aa1a75a38ba75cffbba75f7ea2c8fdd0` |

M5 reproduction uses the [previous pinned inputs](26b131-usb1-quiet-core-comparison.md) and the retained ARM64 VM. Run `/usr/bin/python3 -IB kernel/experiments/j716c-inline-candidate/run.py j716c-inline-candidate-trace-repeat --usb1-trace` from the checkout. The build returns composition, ELF checks and USB replay receipts under the new job's `out` directory.

## M1 handoff

1. Pull main. Receive `usb1-trace-stage2.bin` privately and place it at `build/usb1-trace-m1/usb1-trace-stage2.bin` in the M1 checkout. Use the existing USB1 sender environment. Run this block offline and report the full payload hash, preflight result and camera readiness. Keep M5 on Macintosh HD until then.

```sh
/usr/bin/python3 -IB tools/m1n1-client/test_usb1_supervisor.py &&
/usr/bin/python3 -IB tools/m1n1-client/test_usb1_trace_panel.py &&
/usr/bin/python3 -IB tools/m1n1-client/usb1_supervisor.py --trace-stage2 --host-tools-root "${USB1_HOST_TOOLS_ROOT:?use the same tools root as the quiet run}"
```

2. When the owner starts a fresh trial, record the whole panel, with a close enough view to read two 70-character lines. Use the previously enrolled Lab via one-time Startup Options and the existing independent 120-second timer from Lab selection. When the panel says **USB controller ready**, send once with the verified command plus `--arm --run-dir build/m1-usb1-trace-trial-1` if sufficient observation time remains. Use the existing 90-second sender cap. Both caps apply. No Recovery visit or new enrollment is needed.
3. Prioritize a clear photo of the two consecutive rows beginning **T3 late** and **T3 reset** immediately below it. Capture the earlier **T3 end** pair too if possible. Retain the screen showing Linux online CPUs and actual workers by class. End at collection completion, the time limit or an unexpected reboot and return to Macintosh HD. Treat a send or lost acknowledgement as spent. The Linux panel still says USB1.
4. Feed each transcribed pair separately to `/usr/bin/python3 -IB tools/m1n1-client/usb1_trace_panel.py` via stdin. An unqualified sample warrants review of the private recording. Publish the sanitized masks, resulting physical slot lists, independent Linux worker counts and which panels were actually seen. Keep media, raw console logs and the image private.
