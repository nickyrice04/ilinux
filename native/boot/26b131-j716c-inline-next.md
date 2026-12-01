# Next J716c test after the stock 26B131 recovery

November 30, 2026. Status **OFFLINE PREPARATION**. Keep M5 on Macintosh HD
and leave M1 running normally.

## The recovered baseline

[M1’s stock result](26b131-stock-lab-recovery-m1-2026-11-30.md) at
`3fde97e` records the owner reaching the iLinux Boot Lab desktop on
27.2.1 / 26B131, then returning to Macintosh HD and restoring it as the
default. The owner separately reported the Lab-only switch to Full Security.
Macintosh HD’s security policy was outside that operation. Its last measured
policy was Full before the visit.

After the return the owner ran the guarded 26B131 reader. It reported
`status=OBSERVED`, `selected_object_state=ABSENT`, and
`failed_stage=null`. The active Lab policy has no custom-object reference.
The tool made no changes and did not audit unreferenced Preboot files, the
default disk, bootability, or policy modes. That resolves the stale-selection
question for the stock baseline.

The mounted Lab reports 27.2.1 / 26B131. On the original desktop (26.6.2 /
25G83), the filtered Apple System Information output reports shared firmware
20457.41.3 and the running OS Loader 18000.161.10. The OS Loader value is
for Macintosh HD. The Lab’s loaded OS-loader version and GPU/DCP identities
remain unmeasured. Acquire those on a substantive Lab visit or from the
qualified boot diagnostic. Skip a separate reboot solely to collect them.
The pinned Aura source reads the two firmware versions separately and
publishes the Lab OS-loader version as `/chosen/asahi,iboot2-version` in
the Linux DT. The retained collector does not yet print that property.
[Aura firmware reader](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/firmware.c#L549),
[Linux DT handoff](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/kboot.c#L899).

The observed return route is Startup Options → Macintosh HD, followed by
restoring Macintosh HD as default when needed. The successful stock Lab
recovery used Apple’s Startup Security Utility for the named Lab. Keep those
two paths distinct. boot021 is a retained older artifact. Its functionality
after the shared firmware refresh is unverified.

## Reuse the exact-board stack

A community developer reported CPUs 0–17 online on the same board
(J716c / Mac17,6 / T6050), stock build 26B131 and OS loader 20457.41.3.
That early run used Linux `dc8f6f77934b`, Aura `bd9f3e8273dc`, and a local
USB2 CDC patch. Its panel used simpledrm. The retained later pins
Linux `a59e709c7377`, Aura `9da61857f9d9` and Mesa `10161a78e60e` cover
the subsequent accelerated graphics report. The J714s Omarchy installer
and Aurora’s experimental J716c 26B123 installer policy have different
test coverage and firmware. Keep the pinned J716c stack as the reference.
[Exact-board discussion](https://github.com/aurora-silicon/linux/discussions/142),
[later source pins](https://raw.githubusercontent.com/cameroncooper/linux/5e11068a1c6d8fccb155bc6e0159cc16107e53ec/Documentation/arch/arm64/apple-j716c-bringup/pins.json),
[experimental installer](https://github.com/aurora-silicon/aurora-installer/pull/147).

The first proposed custom test uses **an embedded, storage-excluded Linux
RAM diagnostic**. This combines loader entry, kernel entry, CPU bring-up
and memory checks into one bounded observation. The M1 can record the M5
screen with the existing camera setup. Physical J716c CDC is a separate
test later if needed for logs or transferring a full root.

The retained Aura build has its normal framebuffer/logo path before
`run_actions()`. ARM64 disassembly resolves the inline `payload_run()`
calls to CPU frequency setup, secondary startup, DT preparation and
Linux entry. Its empty embedded Stage1 configuration supplies no target.
The unmodified 9da factory wrapper passes the previous wrapper’s
raw-extent, UUID and prelink identity checks. This was an identity check,
with no inline fileset produced.
The public parser also handles optional storage boot and chainload;
omit both settings and validate the complete input against that contract.
The loader still has NVMe handoff, PCIe and related hardware paths.
Review their scope and present the test as having no intended filesystem
access, with Linux storage drivers excluded from the diagnostic path.
[Aura startup](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/main.c),
[Aura parser](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/payload.c),
[previous inline format](../../kernel/experiments/direct31ai/transport/README.md).

The exact 16 KiB Image plus the retained static collector previously ran
in the diskless ARM64 VM. Four virtual CPU worker/timer checks, a 64 MiB
checksum and 60 heartbeats passed. The same Image and collector hashes,
Stage1/Stage2 identities and 16 cases for the selected-object reader were
rechecked. The VM provides a kernel/userspace control. Physical loader
admission, EL2 handoff, Apple CPUs and the display remain hardware tests.
[Reproduction](../../tools/j716c-ram-diagnostic-offline/README.md).

## New offline checks

- The isolated ARM64 Linux VM ran eight parser cases using the pinned 9da
  source, exact current Image/initramfs, and a synthetic 18-CPU DT without
  peripherals. Valid inputs selected the inline action with no carrier.
  The refusal cases cover wrong board, corrupt gzip, invalid inline
  initrd retention, mitigation timeout, and failed prepare/boot.
  CPU setup, DT fixups and the final handoff were mocked.
- A separate static projection of the actual J716c reference DT passed
  its six tests. The private projection preserves the complete 18-CPU
  tree, SART binding and watchdog description. It removes both reference
  DROM properties and disables the onboard ANS node. This checks Linux DT
  input, before Aura modifies it or any controller has started.
- Encoding the exact current Image, projection and collector yielded
  17,242,855 bytes of inline input. With the 1,703,936-byte Aura runtime,
  the raw extent is 18,946,791 bytes. In a static check at the start, near
  the start and near the end of the 2 MiB alignment period, the temporary
  input overlapped the future execution pool and the staged initrd
  remained outside it. This is the case the older inline extender was
  designed to handle. The current layout was modeled only. The 9da
  full inline wrapper and native heap layout remain unqualified.

[Parser control](../../kernel/experiments/j716c-inline-offline/README.md),
[DT procedure](../../tools/j716c-ram-diagnostic-offline/README.md).

## Gates for the first custom restart

1. Build a new diagnostic and bind the exact fileset, kernel, DT, root and
   configuration. Reuse the earlier inline format’s source and geometry
   checks. The Linux Image declares about 45 MiB of runtime memory.
   Re-run placement and overlap checks against the exact wrapped bytes,
   including heap-staged initrd.
2. Use a locally reviewed DT or diagnostic kernel profile that leaves the
   internal storage path unavailable to Linux. The reference DT includes
   two Thunderbolt DROM properties, one populated, and an enabled Apple
   SSD node. Its kernel has built-in NVMe and USB mass-storage support.
   Require an exact 18-CPU topology comparison, no foreign DROM, internal
   storage exclusion through runtime fixups, and an independent review of
   the profile. Keep external disks disconnected. Review the watchdog
   separately before assigning an observation window.
3. Give M1 the exact build marker and three visible outcomes: Aura entry,
   Linux/PID 1, and final CPU/RAM summary. The built kernel has simpledrm
   and framebuffer console enabled. The existing collector repeats a compact
   worker/timer/RAM summary every five seconds. Confirm screen readability
   and camera framing. No recording during authentication. A blank Apple
   logo leaves loader entry unconfirmed. If Linux starts, report online and
   successfully exercised CPU counts, identify both core types from the
   core inventory, and collect the checksum and liveness. Avoid retries in
   the same visit.
4. Use a fresh, separately approved Lab-only enrollment from this stock
   baseline. Confirm which Lab firmware evidence the chosen diagnostic can
   capture, the supported stock rescue and the independent Macintosh HD
   return before scheduling the bounded test. Plan for a physically present
   owner to end the observation and return through Startup Options. Any
   automatic hardware recovery is unqualified.

After native CPU/RAM, bring up the matched Mesa/DCP/GPU path and the Omarchy
desktop as a separate working checkpoint. Verify acceleration and time input,
menu opening and application launch before expanding to N1 Wi-Fi and isolated
storage tests. Assess macOS parity on this Mac using matched CPU workloads,
memory bandwidth, input-to-display latency, power and thermals. Enumerating
18 cores and starting Hyprland are functional milestones.
