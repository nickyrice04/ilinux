# Booting the candidate and its fallback in a disposable VM

The question is whether the packaged kernel and initramfs can find a GPT partition by ID, accept their storage modules, mount Btrfs and reach the requested executable. A second test asks whether the previous kernel sees the same root after the first guest shuts down.

## Local procedure

Run from the repository as the normal owner on AC, outside benchmarking windows. Use the full private `/dev/shm` scratch area and the known QEMU build from the sleep experiments. The runner uses the same exclusive lock as the accelerator tests. It rejects unknown artifact hashes.

```sh
python3 -IB summit/bootlab/test_boot.py
python3 -IB summit/bootlab/run.py fixture
python3 -IB summit/bootlab/run.py eye79 --negative
python3 -IB summit/bootlab/run.py eye71 --negative
python3 -IB summit/bootlab/run.py eye58d --negative
python3 -IB summit/bootlab/linkproof.py
python3 -IB summit/bootlab/test_linkproof.py
```

The fixture uses [mkfs.btrfs](https://btrfs.readthedocs.io/en/latest/mkfs.btrfs.html) to populate a writable `@` subvolume in a regular file. No host loop devices, partition tools in write mode, filesystem mounts or boot changes are needed. Both copies of the partition table have independent CRCs. A read-only `sfdisk` pass checks the synthetic partition's start, type, identifier and length.

[QEMU Arm virt](https://www.qemu.org/docs/master/system/arm/virt.html) provides a generic Arm machine, a [PCIe NVMe device](https://www.qemu.org/docs/master/system/devices/nvme.html) and a serial console. It uses one virtual CPU in software emulation. The host process sees a private network namespace, its own process list and minimal devices. Only the synthetic disk is a writable host file. The guest uses the intended 16 KiB pages, a 4 KiB-sector virtual NVMe disk, a 4 KiB-sector Btrfs filesystem and 16 KiB Btrfs nodes.

In the synthetic guest only, the executable at the systemd path is a tiny PID 1 witness. It checks the expected kernel release, mount type, writable subvolume, device geometry and [module signing enforcement](https://docs.kernel.org/admin-guide/module-signing.html). It synchronizes a file to the new root and remounts the filesystem read-only before powering down. The fallback must read the very same file. The negative control asks for a non-existent subvolume and must stop at the initramfs error, without executing the witness.

These tests do not run the Apple firmware, m1n1, the laptop's boot selector, its device tree, real Apple NVMe, the normal systemd or a desktop login. They give no timing estimate for the physical boot. A supervised cold boot is still required to qualify a candidate for daily use.

## Receipts from this laptop

| Trial | Root mounted | Stock fallback read its file | Missing subvolume refused |
|---|---|---|---|
| Local 58-dart1 | yes | yes | yes |
| 71 | yes | yes | yes |
| 79 | yes | yes | yes |

`linkproof.py` verifies the pinned local bundle and connects it to the signature audit, rollback rehearsal and actual kernel and initramfs hashes in the guest record. It also compares the packaged device tree with the recorded v10 tree. The guest uses QEMU's own device tree. This is a local consistency check. It provides no independent authentication of the machine or the contents of its receipts. The proof will refuse stale plans after tool changes. Preserve the earlier record, then regenerate and rehearse any changed plan before relying on it.


## Before the kernel executes

The [Aura selection rehearsal](aura/README.md) covers the Rust side of loading the candidate or default image from GPT and FAT. It complements the separate guest tests above. It found an important recovery case. A return to the default can still leave a trial armed for a subsequent start. Check the actual marker before another restart.

## Rehearse a new tool revision without replacing an old plan

`ktrial` uses a short tag derived from the bundle, policy and slot. The same tag can describe plans created by different versions of the installer. [rehearse.py](rehearse.py) records each tool digest in its own directory and checks the full plan ID. This preserves older evidence when an installer is updated. It requires existing bundles. It does not run any live command, authorize a boot change or update a device.

From the repository root as the desktop user, the only command needed to read the most recent matching evidence is

```sh
python3 -IB summit/bootlab/rehearse.py --verify
```

For a changed installer, `python3 -IB summit/bootlab/rehearse.py --rehearse` runs the five existing profiles in sequence in a private mount namespace. The root mount is read-only. The rehearsal workspace is tmpfs. Only the new plans and reports are retained. If the isolated signed build 84 bundle is also present, `--include-84-experiment` adds its guarded-legacy sandbox case. This profile remains experimental. Do not use its plan for a live trial.

[receipts.py](receipts.py) matches the tool, bundle location and hash, complete plan digest, eight ordered state transitions, loader and service checks, and restoration of both volumes. [linkproof.py](linkproof.py) and the [Aura comparison](aura/README.md) use that check before interpreting results. A new version with no matching plan fails the check. The `real` flag here means a simulation using the real artifacts. No physical boot device is passed into these tests.


## Recovery after the FAT changes

Use this plan set with the installer whose digest begins `d6e7c4ad830d`. Earlier records with similar names show history. Always use `rehearse.py --verify` to check against the current source first. The five dry runs used actual candidate files on isolated volumes. Every case verified an unchanged default, a trial, return to default and exact restoration of simulated boot storage. The fresh checks linked all 2,005 local modules to their existing boot and signature records and re-exercised both Rust selectors with each plan. See [the kernel team's FAT experiment](../ktrial/research/vfat-rehearsal.md) and [the Rust cut replay](aura/README.md).

An inconsistent marker can still request a trial boot. Aura recovered armed bytes in 25 of 33 cases with bad marker chains. The repaired installer refused all 33, plus other filesystem inconsistencies. For a refusal, keep the ESP free of new writes and follow the [recovery instructions](../ktrial/README.md). An update tool cannot repair storage by assuming an unreadable trial was cancelled.

The five plans cover the guarded local 58 build and signed 71 and 79 with each existing policy. They give no permission or evidence for changing the live boot. Build 84 remains a separate experiment.

