# J716c RAM diagnostic offline controls

The existing 31AY artifacts include the J716c 16 KiB kernel at `a59e709c`,
generic Aura Stage1 and graphics Stage2 at `9da61857`, and a separate
historical 31AI static CPU/timer/RAM collector. This tool verifies their exact
artifact pins, the matching ARM64 Image and gzip, the minimum built-in PID 1
configuration, the fixed five-entry initramfs, and the different Aura stage
headers and roles. It generates a JSON receipt only. A successful verification
is compatible with a blocked native run.

Run from the repository root using the retained artifacts under ignored
`build/` paths.

```sh
python3 -I -B tools/j716c-ram-diagnostic-offline/test_verify.py
python3 -I -B tools/j716c-ram-diagnostic-offline/verify.py
```

The optional VM control takes both project VM locks and feeds the exact new
Image and old initramfs to the established runner with four generic ARM64
vCPUs and 4 GiB RAM. The VM has no disk, NIC, host share or Apple hardware DT,
and is stopped externally at 90 seconds. It tests static PID 1 loading, four
pinned worker/timer checks, a memory checksum, and 60-second liveness. The private
console and sanitized receipt stay under ignored `build/`.

```sh
python3 -I -B tools/j716c-ram-diagnostic-offline/vm_check.py
```

On November 30, 2026, the exact retained kernel (`623256d6…`) and collector
(`06254e63…`) passed this VM control. CPU IDs 0–3 passed, the 64 MiB checksum
passed, and all 60 heartbeat records were present across 60.493 seconds of
guest monotonic time. The host stopped the VM at 90 seconds.

The foreign reference DT has two embedded per-unit Thunderbolt DROM fields,
an enabled Apple SSD controller and an enabled Apple watchdog. The full
kernel includes built-in `NVME_APPLE` and Apple watchdog; leaving modules out
of the initramfs cannot prevent those built-in probes. A native diagnostic
needs an approved local DT that excludes the storage path, or a separately
reviewed diagnostic kernel profile that excludes storage. The old collector's
USB gadget is also unavailable with the tiny root and `USB_CONFIGFS=m`.
A physical test needs independently visible milestones and bounded recovery.
The Stage1 fileset structure and separate Stage2 role can be checked offline;
firmware admission, the live Aura transport, Apple silicon peripherals and
performance remain physical checks.

## Static ANS exclusion for the embedded diagnostic

Run from the repository root:

```sh
python3 -I -B tools/j716c-ram-diagnostic-offline/test_prepare_dt.py
python3 -I -B tools/j716c-ram-diagnostic-offline/prepare_dt.py \
  --output build/j716c-26b131-diagnostic-dt-v1
```

Use a fresh output directory. The projection reads only the pinned reference
DT, removes both DROM properties and disables the exact onboard ANS node.
It preserves the SART binding, watchdog and the complete 18-CPU topology.
The private DT and receipt stay in the ignored build directory. Run this only
for offline preparation. Runtime DT fixups, the Linux driver's probe behavior,
storage isolation and the physical boot remain untested.
