# J716c RAM diagnostic collector

The fixed build marker is `J716C-26B131-RAM1`. The collector adds a Linux
PID 1 banner, a five-second progress panel, and a stable completion panel.
The final panel includes the kernel release, observed Lab OS-loader version,
onboard ANS device-tree status, online CPUs, successful workers, timers,
64 MiB RAM checksum and liveness. Native final output clears the active
terminal once. The exact matched kernel provides an 8×16 console font. Actual
native text size, brightness and camera readability require observation.

The collector recognizes the twelve Performance and six Super slot IDs from
this board's runtime CPU DT nodes. It reports a separate unknown/duplicate
count and marks passed workers that have left the online set. The Linux
logical CPU ID is used to join the online snapshot to each successful pinned
worker, without assuming it encodes the physical core type. The source
limits the Lab OS-loader property to a short NUL-terminated `mBoot-` or
`iBoot-` numeric version. It reports `UNKNOWN` for missing or invalid data.
The onboard ANS check classifies one exact DT node’s status into
`DISABLED`, `UNEXPECTED`, or `UNKNOWN`. It does not open a storage device
or measure physical bus activity.

The new source binds the frozen original collector and reuses the original
worker, timer, memory and heartbeat controls. It excludes the original USB
gadget setup from compilation. There are no operational USB hooks, block
device operations, automatic reboot or restart instructions. Review the
[expected CPU topology](../../../research/cpu-topology31f.md) for provenance.

## Offline reproduction

Run from the repository root with the retained isolated ARM64 Linux build VM.

```sh
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-collector/run.py \
  j716c-inline-collector-review
```

Use a fresh name under the ignored build directory. The VM checks the
frozen source and packer hashes, uses GCC 16.1.1 and GNU ld 2.46.0, runs the
worker and timeout controls and checks synthetic firmware, DT status and CPU
class inputs. The static collector, initramfs and receipt are saved under
`job/out/`. No artifact needs publication.

The optional diskless check boots the exact matched Image with this new
initramfs and expects both banners, four generic workers and all 60 heartbeat
records. The host stops the VM at 90 seconds. It attaches no disk, network
adapter or host share.

```sh
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-collector/boot_check.py \
  build/j716c-inline-collector-review/job/out
```

These software controls leave shipping Aura entry, Lab firmware admission,
runtime hardware behavior and physical J716c results unmeasured.
