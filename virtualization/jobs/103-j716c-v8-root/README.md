# Job 103 — J716c Omarchy RAM root for kit v8

[Job 098](../098-j716c-omarchy-root/README.md)'s recipe on the same Omarchy userspace, with
the kernel modules and graphics of one signed community package snapshot,
[Aurora ALARM testing-20261202.3](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261202.3).
That snapshot pairs Linux `9177b2d474f8`, Aura 1.0.0b19 (`b226aae1`) and Mesa `d1c183b2c39e`, the same
three the community's
[trio test kit of December 3](https://github.com/aurora-silicon/linux/releases/tag/trio-kit-20261203)
names. The assembly VM has no network and mounts every input share read-only.

## What changes from job 098

| Part | Job 098 (kit v4–v7) | Job 103 (kit v8) |
| --- | --- | --- |
| Kernel modules | Built locally from `cameroncooper/linux` `a59e709c` (release `7.3.0-j716c-bringup-unified`) | Unpacked from the signed `linux-aurora-7.3.0.aurora1-51` package (release `7.3.0-1-51-ARCH`). The kernel image and device trees in that package go into the boot kit, not the root. |
| Mesa and Vulkan | `mesa-aurora`/`vulkan-aurora` `26.3.0_devel.202611101320` | The same packages at `26.3.0_devel.202612020256` (`d1c183b2c39e`) |
| Bluetooth tool | none (Omarchy's menu entry had nothing to open) | `bluetui` 0.8.3-1 from Arch Linux ARM, the tool Omarchy's Bluetooth menu opens |
| Driver checks | GPU, display, Wi-Fi, CPU frequency, keyboard and trackpad | Those, plus Bluetooth, the power-management processor, audio and the panel backlight |

Everything else is job 098's: the same Omarchy userspace and Hyprland 0.56.2-7, the same
Vulkan loader and layers, the same clean-up, and the same package guard. The guard blocks any
transaction that touches the kernel, loader, Mesa, Vulkan or Hyprland packages.

## Inputs

`artifacts.sha256` pins every input by SHA-256, with paths as the VM sees them. The host
shares:

- `build/attempt27-transfer/` (`old-root`): the retained Omarchy userspace job 098 also used;
- `build/j716c-31az-inputs/` (`gfx`): the Vulkan loader and layers of job 098 and Aurora's
  [public packaging key](https://github.com/aurora-silicon/alarm-aurora/blob/3a17298c9d6f49be16d8f492beb35eaeb4b06ad9/keys/aurora-alarm.asc);
- `build/j716c-v8-inputs/` (`v8`): the three Aurora packages with their detached signatures
  (from the release above, matching its `SHA256SUMS`), and `bluetui` with its signature from the
  [Arch Linux ARM extra repository](https://ca.us.mirror.archlinuxarm.org/aarch64/extra/).

The guest checks the pinned hashes, then each package's signature against a pinned full
fingerprint: Aurora's key for the Aurora packages, the Arch Linux ARM build key for the others.

## Run

```sh
python3 -I -B virtualization/jobs/103-j716c-v8-root/run-host.py j716c-v8-root-v1
```

The private archive `omarchy-v8.cpio.zst`, its digest, the package and signature records and the
build log land under `build/<run>/job/out/`. The archive is a test artifact. Hardware
qualification, the device tree for this unit and the boot path are covered by the kit v8 note.
