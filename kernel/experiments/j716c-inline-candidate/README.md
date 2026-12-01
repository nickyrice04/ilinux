# J716c RAM1 offline candidate

RAM1 combines a diagnostic-only build of pinned Aura 9da with the existing
J716c kernel and a static RAM collector. The early loader mark reads
`J716C-26B131-RAM1  AURA ENTRY`. It draws the label directly through Aura’s
framebuffer console for two seconds. Ordinary buffered boot output is kept
off that display. Readability on the M5 panel remains a physical check.

The loader accepts the intended T6050/J716c board and 20457.41.3 OS-loader
version, then tries only the embedded payload. Explicit diagnostic refusals
show a fixed label and park. On firmware mismatch, a version with a bounded
numeric format is printed when available. Low-level Aura failure paths and
the firmware watchdog retain their original behavior.

After Aura finalizes the Linux DT, the diagnostic gate verifies that the
known ANS node remains disabled and keeps its SART binding. It reapplies
USB4, SEP and ISP exclusions and strips DROM properties in the in-memory DT.
The Linux collector independently reads the ANS status and OS-loader
property. This checks Linux’s handoff. Aura still inspects inherited SART
entries and initializes PCIe and other hardware.

## Offline reproduction

Run from the repository root using the existing offline ARM64 build VM and
the signed compiler and source inputs previously used for job 097.

```sh
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-collector/run.py j716c-inline-collector-review
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-candidate/run.py j716c-inline-candidate-review \
  --collector build/j716c-inline-collector-review/job/out/initramfs.cpio.gz
```

The composite build checks exact current DT, Image and collector hashes. It
also runs the final DT gate against real projected input and deliberately
modified copies, using pinned libfdt in VM userspace. It then invokes Aura’s
public Mach-O wrapper and the earlier inline extender in the VM. The
extender revalidates the entry, exact raw input, file segments and the zero
padding. The resulting boot object is private. Its receipt is
`build/j716c-inline-candidate-review/job/out/candidate.json`.

The placement model covers all 128 alignments inside the 2 MiB period.
It uses hypothetical addresses. Actual loader admission, heap/DT placement,
firmware identity, hardware boot and SMP remain native results.

## RAM2 offline diagnostic

RAM2 uses the same complete appended payload as RAM1 and builds a separate Aura loader. The exact boot-argument record is parsed in a lifetime-stable writable buffer. Numbered display lines cover the loader check, decompression, CPU startup and kernel handoff preparation. The added 200 ms hold occurs once, before display teardown. It gives a camera time to see the final lines. The Linux collector keeps its original RAM1 identifier.

From the repository root, reuse the exact retained collector and use a fresh output directory.

~~~sh
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-candidate/run.py j716c-inline-candidate-ram2-review \
  --ram2 --collector build/j716c-inline-collector-v3/job/out/initramfs.cpio.gz
~~~

The VM exercises the upstream config parser, including input mutation on a writable fixture, then tests the adapter against a read-only mapping and checks the retained argument lifetime. It replays the verified raw stream with the pinned Aura libfdt and tinf implementations and compares both decoded gzip members with the exact Linux inputs. The final packager checks every progress label in the compiled loader and validates the fixed config offset against the assembled bytes. [Build receipt](../../../native/boot/26b131-ram2-offline.json) · [Independent source review and native checkpoint interpretation](../../../tools/m1n1-client/26b131-ram2-review.md)
