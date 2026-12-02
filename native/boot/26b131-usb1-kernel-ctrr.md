# USB1 on J716c: the Lab's Kernel CTRR setting stops every secondary core

December 1, 2026. **Likely cause found offline. The fix is prepared and has not been run.** Both USB1 boots started Linux on one core because the 17 other cores never checked in with Stage 2. The Lab volume's boot policy still has Kernel CTRR enabled. Every working M4/M5 install of this boot path turns it off before enrollment, and the upstream guide now requires that. One Lab Recovery visit corrects the policy and enrolls the same first stage again. No new image, firmware update or Macintosh HD change is involved.

## What the two runs showed

Stage 2 printed `Failed!` for CPUs 1–17, removed them from the device tree, and Linux ran correctly on the boot core. The quiet rebuild changed nothing. [Recorded baseline](26b131-usb1-native-m1-2026-12-01-result.md) · [Quiet run](26b131-usb1-quiet-native-m1-2026-12-01-result.md)

## Cause

On M4 and M5 chips, iBoot starts a boot object without `__TEXT_BOOT_EXEC` directly and leaves two kinds of locked ranges on the secondary cores only. The **CTXR** windows limit where a secondary may execute at EL2; the large one covers the boot object. That is why Stage 2 runs at Stage 1's base and why the object carries a 128 MiB window for the kernel. The **CTRR** ranges are write protection. Whether iBoot arms CTRR over the boot object is decided by the volume's Kernel CTRR policy bit. The boot core runs with enforcement off, so it never notices.

With Kernel CTRR on, a released secondary can run Stage 2's reset code but its first store into the image faults. On T6050 the secondary stacks and the check-in table are inside that image. The core never publishes its flag, and the primary prints `Failed!` after its 100 ms wait.

| Evidence | Label |
| --- | --- |
| The upstream guide requires `bputil -nc` before every enrollment, for Mach-O and raw objects, and says that with Kernel CTRR on iBoot locks the CTRR ranges over the boot object on the secondaries. Its enrollment script refuses a volume that reads Enabled. [Guide](https://github.com/aurora-silicon/aura/blob/93f959e4d40197c6df208049a7dc5ef9d099ceef/docs/macho-boot-object.md#use) · [Change and reasons](https://github.com/aurora-silicon/aura/pull/270) | Confirmed in source |
| The same symptom was measured on an M5 MacBook Air under 27.0 iBoot: every start `Failed!`, one Linux CPU, CTRR_D locked from 1 MiB below the object to the end of `__TEXT_EXEC`, and each secondary store faulting with the MMU on or off. [Report](https://github.com/aurora-silicon/aura/pull/100) | Confirmed on another board |
| Apple's `bputil(1)` on this Mac: `-n` recreates the LocalPolicy from scratch with only the options given, and `-c` is the option that disables CTRR enforcement. A policy built with `-n` alone enforces it. | Confirmed in the manual |
| Our Lab reads **Permissive, Kernel CTRR Enabled**. Our enrollment runs only `kmutil configure-boot`, and our readback requires Enabled. [Enrollment script](../../tools/ram2-enrollment/enroll_recovery.sh) · [Handoff](../../tools/m1n1-client/26b131-usb1-lab-handoff.md) | Confirmed here |
| Our first stage is a fileset with one 146 MiB `__TEXT_EXEC` and no `__TEXT_BOOT_EXEC`. Stage 2 `9da61857` moves stacks and the spin table out of the object only for T8142. [Stage 2 source](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/smp.c) | Confirmed in files |
| The Aurora installer runs `bputil -nc -v GROUP`, then `kmutil configure-boot -c OBJECT -v VOLUME --compress`, for first installs and for Stage 1 updates. [Arguments](https://github.com/aurora-silicon/aurora-installer/blob/be0f0864d4be3cfc21763a00f93162af5d326ace/macOS/Recovery/Sources/BootSelection.swift) | Confirmed in source |
| The exact-board 18-core report used a padded Mach-O Stage 1 on the same build and OS loader. It does not publish its boot policy. [Report](https://github.com/aurora-silicon/linux/discussions/142#discussioncomment-19531839) | Policy Unknown |
| CTRR_D actually covers the object on this Mac during a Lab boot. | Likely, not measured |

Our USB1 diagnostic kernel is the exact-board kernel release with a reduced configuration, and it keeps `CONFIG_ARM64_CTXR_EXECMEM` and `CONFIG_EXECMEM_CONFINE`. The retained full config matches the exact-board pin byte for byte. The remaining difference we can identify is the policy bit.

## How the Lab got this setting

The October raw-boot Lab had Kernel CTRR disabled. On November 15 the 31AU–31AX work adopted an enabled-CTRR contract from the Aura guide of that week, which said a Mach-O enrollment restores enabled CTRR. We rebuilt the Lab policy as Permissive without the CTRR option and made Enabled a required readback value. Upstream withdrew that guidance on November 17. The 31AT note recorded that the public installers run `bputil -nc`, and judged repeating it unnecessary. That judgement is what this note reverses. [31AT recipes](../../research/attempt31at-public-enrollment-recipes-2026-11-15.md) · [31AX contract](../../research/attempt31ax-reconstruction-2026-11-15.md)

## The trace run fits this cause

M1 ran the T3 trace on December 1 after this analysis began. Its controls passed and all six secondary masks were zero, including the first mark at the reset vector. That hook is a store into the image, so it faults under write protection whether or not the core entered Stage 2. The result is what this cause predicts and does not separate it from no entry at all. The corrected Lab does: the same hooks can then land. [Trace result](26b131-usb1-trace-native-m1-2026-12-01-result.md)

The existing recording may already hold the measurement. Stage 2 prints `CTXR exec: armed [..)`, a `CTXR exec:` warning when no secondary is running, and `FDT: reserved M4+ SMP-RO CTRR_D [..)` shortly before Linux starts. A CTRR_D range of about 147 MiB that reaches the end of the `CTXR exec: armed` range confirms the cause. A CTRR_D range of about 1 MiB that ends near the start of the armed range, or no CTRR_D line on a readable frame, refutes it.

## The correction

One visit to the Lab's paired Recovery, reached the same way as the USB1 enrollment. Macintosh HD stays at Full Security and is only read.

1. The script repeats every enrollment check: Recovery, Mac17,6, the three named volumes, group separation, roles, Macintosh HD Full, Lab Permissive, one true recoveryOS, Paired, and the staged file's owner, length and SHA-256. The staged `usb1.macho` from the enrollment visit is reused.
2. With the Lab reading Enabled it runs `bputil -nc -v LAB_GROUP`. Apple asks for the Lab owner. It then reads both policies again.
3. It runs the same `kmutil configure-boot --custom-boot-object … --compress` as before, because the policy step drops the custom object reference.
4. It reads the Lab policy a last time and ends with **USB1 Apple writer finished with Lab Kernel CTRR Disabled.** Any other final state exits with status 4 and a line to report.

A second run finds Disabled and goes straight to step 3. A declined or failed policy step stops before the writer. [Script](../../tools/usb1-ctrr/reenroll_recovery.sh) · [Tests](../../tools/usb1-ctrr/test_reenroll.py)

After returning to Macintosh HD, the readback is the previous verifier with one expectation changed:

```sh
sudo /usr/bin/python3 -I -B build/usb1-ctrr-v1/verify_selected.py --expect usb1 --helper build/usb1-stock-lab-v1/classifier/usb1-classify
```

Require `phase_verified: true`, `exact_usb1: true`, Original Full, Lab Permissive and `lab_ctrr: Disabled`.

## One native trial afterwards

Send the **unchanged quiet file** `81aa06e0…d6979` once, with the existing sender, timer and camera rules. Only the policy differs from the December 1 quiet run.

| Observation | Next step |
| --- | --- |
| 17 `Started` lines and Linux reports 18 online with 12 Performance and 6 Super workers passing | Preserve this Lab. Move to the Omarchy root with matched graphics. |
| 17 `Started` lines, then `CTXR exec: CPU n did not take or did not answer the probe` and no Linux | The secondaries run. This Stage 2 predates the upstream change that reads CTXR_D before probing on T6050. Backport it to the quiet build. [Upstream change](https://github.com/aurora-silicon/aura/pull/280) |
| Some `Started`, some `Failed!` | Record which physical cores failed and compare by cluster. |
| 17 `Failed!` again with the readback showing Disabled | The policy bit is not sufficient. Send the trace file once on the corrected Lab, where its marks can land. |

## Limits and the other known route

This Mac's CTRR and CTXR registers have not been read in a Lab boot, so the cause stays Likely until the trial. The exact-board owner's policy is not published. `9da61857` probes confinement from the heap, which upstream later found can strand a T6050 secondary; the exact-board report booted with that code.

A second route exists and is not proposed. Apple fixed single-core boots from raw boot objects on M5 Pro, Max and Ultra in macOS 27.3 beta 1, and M5 Pro owners report every core starting with unchanged loaders on that firmware. It needs a firmware update that cannot be rolled back. [Omarchy M5 notes](https://github.com/betizzel/omarchy-m5/blob/154f5b8faff18fb9bc1826d5db8cd315d1961bdb/docs/bringup.md#stub-firmware-refresh-all-cores) · [J716s report](https://github.com/aurora-silicon/linux/discussions/142#discussioncomment-19417929)

## Offline qualification

The Recovery script reuses the enrolled writer's shared functions, environment checks and staged-file checks byte for byte, and a test binds them to the rendering that produced the installed `enroll.sh`. It adds a Lab mode parser for the installed formatter's Permissive row, a Kernel CTRR row parser and a pairing guard that accepts an existing custom reference without printing it. Seventeen test methods pass under the system bash 3.2 and Python. They cover the row grammars, 11 refusals before any Apple tool runs, a failed policy step, changed state after the policy step, unconfirmed final states, writer failure, the rerun path and the one-paste download chain. Twenty single-change mutants of the script are all rejected. No policy was read or written and no Recovery or boot was involved.

```sh
/usr/bin/python3 -I -B tools/usb1-ctrr/test_reenroll.py
```

## M1 handoff

1. Pull main and run the test command above. Review `reenroll_recovery.sh` against the enrolled writer. Report the script SHA-256 `c8db35ea…af2bad` and the result.
2. Check the private December 1 recordings for the three Stage 2 lines named above, between the last `Failed!` and the Linux banner. Report whether each line is readable, each range's length, and whether the CTRR_D range reaches the end of the armed CTXR range. Keep addresses and frames private.
3. Keep the T3 trace file and its preflight for the fallback row above.
4. After the owner approves one Lab Recovery visit, serve the pinned one-paste line [recovery-command.txt](../../tools/usb1-ctrr/recovery-command.txt) as before. It downloads the script from commit `1687282b` and checks its SHA-256. The visit needs the Lab as temporary startup disk, paired Recovery through the held power button, and a return to Macintosh HD.
5. After the Disabled readback, run the single quiet trial and report by the table above.
