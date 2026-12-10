# Job 108: v10's prepare, check and revert in the kit v9 root, on a real FAT EFI partition

Runs `tools/usb1-omarchy/ssd/update-v10/apply-v10` (the
[v10 catch-up](../../../native/boot/26b131-v10-catch-up-plan.md)) in the network-isolated ARM64 build
VM. It runs inside the kit v9 root, on that root's own Python, kmod, ldd and bash. The EFI
partition is the VM's second disk, a blank 512 MiB file, formatted FAT32 with 4 KiB sectors like the
Mac's and mounted with the installed system's options.

```bash
python3 -I -B virtualization/jobs/108-j716c-v10-prepare/run-host.py j716c-v10-prepare-vm-<n>
```

## Inputs

Each input is checked against its pin before the VM starts, and again in the guest.

| Share or file | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst`, by its recorded digest |
| `job/in/linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz` | Aurora's kernel package, from release testing-20261210.1 |
| `job/in/aura-b20-v10.bin`, `aura-b20-v10-log.bin` | our Aura b20 Stage 2 builds with the 26B131 display row |
| `job/in/v9-stage2-base.bin` | kit v8's Aura b19 Stage 2, which the SSD install's `aurora/stage2.bin` starts with |
| `job/apply-v10`, `job/tools/` | the update and the three tools it pins: `make_tree.py`, `fdt_read.py`, `ilinux-ssd-install` |

The guest writes what the SSD install and the macOS staging line leave on the EFI partition:
- v9's Stage 2 with the installer's two lines, using made-up partition IDs;
- the two staged b20 builds;
- `/etc/ilinux/installed.json`.

## What it checks

The VM's root isn't the SSD, so `harness.py` marks the System as not live. That skips only the
mount checks and the copy of logs to the account's home. Exit 0 means all of the following held:

- **prepare** runs offline with `--package` and `--tools`. Their pins are still checked.
  - It unpacks the kernel's folder beside v9's.
  - Both trees match their pinned results.
  - Each of the four Stage 2 files is its staged build plus a `boot=` line for `aurora/v10/` and
    v9's boot arguments.
  - `Image.gz` is the package's kernel.
  - The initramfs has the root's programs and only -58's modules: `apple-sart`, `nvme-apple`,
    `btrfs` and their dependencies. Each module's vermagic is 7.3.0-1-58-ARCH, and `init` loads
    them all.
  - v9 stays the default and its copy is kept. Exactly one trial is armed. No `.tmp` files are
    left.
- **prepare installs itself as `ilinux-v10`.** The installed command refuses this root, because it
  isn't the SSD. That is the live checks working.
- **The other commands behave.**
  - `try j714s --quiet` re-arms.
  - `check` on v9's kernel says NOT V10.
  - `commit` outside a trial is refused, and the default stays v9.
  - `status` shows the armed trial.
  - `revert` puts v9 back and removes the marker.
  - `logs` saves the previous start's logs.
  - A second `prepare` keeps the unpacked kernel.
  - A changed staged build is refused.
- **The root gains only what it should:** the new kernel's folder, `/etc/ilinux/update-v10.json`,
  and `ilinux-v10` with its copy of the script.
- **The FAT checks clean** afterwards (`fsck.fat -n`).

Outputs go to `build/j716c-v10-prepare-vm-<n>/job/out/`:
- `summary.txt`;
- `runs.txt`, each command's output;
- `newer-after.txt` and `unexpected.txt`;
- `efi-files.txt`;
- `fsck.txt`.

What it can't show: that Aura b20 starts the trial and that the -58 kernel starts on the M5. Only
the trial start itself shows that.

## Runs

| Run | Result |
|---|---|
| 1 | Passed: every check above except the installed command, which came in run 2. |
| 2 | Passed, 69 checks. `ilinux-v10` refused the VM's root ("the root is not the SSD"). The kernel folder is 230 MB; the EFI partition holds 52 MB of the 512 MiB. |
| 3 | Passed, 69 checks, on the final `apply-v10`. It also refuses `prepare` over a committed v10 and `commit` without v9's copy; those two are covered by the offline tests. |
