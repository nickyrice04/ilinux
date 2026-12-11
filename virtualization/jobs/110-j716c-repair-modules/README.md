# Job 110: the repair start's script and initramfs

Checks `tools/usb1-omarchy/ssd/repair-modules/` (see its README) in the network-isolated ARM64 build
VM, without starting the Mac's kernel. It runs `repair.sh` the way the repair initramfs does:
- sourced, with the kit v9 root as `repair_root`;
- with `say` defined;
- using the root's own `mv`, `ln` and `rm` through the root's own loader.

```bash
python3 -I -B virtualization/jobs/110-j716c-repair-modules/run-host.py j716c-repair-vm-<n>
```

## Inputs

Each is checked against its pin:
- job 104's kit v9 root (a read-only share);
- `repair.sh`;
- v9's SSD initramfs, from the owner's December 6 copy of the EFI partition (`700e3870…`);
- the repair initramfs made from it (`c450bff7…`).

## Cases

1. **The M5's state:** each kernel's folder moved into `/usr/lib/modules/.old/`. The kit root's real
   `7.3.0-1-51-ARCH`, plus a stand-in for `-58`. The script must:
   - move both back and return 0;
   - mask `linux-modules-cleanup.service` and remove its `basic.target` link;
   - log both kernels and print one console line.
2. **The same again:** both are found in place, and it returns 0.
3. **No folders anywhere:** it says so and still returns 0, so systemd would start.

It also checks the repair initramfs:
- only `init` and `repair.sh` differ from v9's;
- `init` sources `repair.sh` right after the root mount and right before `switch_root`, and passes
  `bash -n`;
- the image's `repair.sh` is this one.

## Runs

| Run | Result |
|---|---|
| 1 | The script was right, the test wasn't. The kit root already has `-51`'s folder, so case 1 rightly found it in place instead of moving the stand-in back. Case 3 then found the stand-in left in `.old`. The initramfs checks passed. |
| 2 | Passed, 17 checks, with the M5's state: both kernels' real or stand-in folders moved into `.old` first. Console line: "repair: kernel …; 7.3.0-1-51-ARCH moved back from .old; 7.3.0-1-58-ARCH moved back from .old; linux-modules-cleanup.service masked". |
| 3 | Repair v2. The test stopped at its own setup: the chroot had no `/dev` for `mkfs.vfat`. |
| 4 | The copy, the masking and the EFI log all worked, but two real faults showed. The image's `/restore` lacked 4 modules: unpacked on macOS's case-insensitive disk, `xt_DSCP.ko` and `xt_dscp.ko` (and three more pairs) folded into one. And the journal step passed only because the repair ran in the VM's system, where `journalctl` found the VM's own `libsystemd-shared`; in the initramfs it wouldn't have. Fixed: the builder reads the image's zstd stream directly, the repair puts the root's `/usr/lib/systemd` on its library path, and the test runs the repair inside the unpacked repair image, as on the Mac. |
| 5 | Run inside the unpacked image, it caught one more fault: the initramfs has `mount` but no `umount`, so the EFI partition stayed mounted after the log was written. Everything before that passed, including all 2,020 files restored identical to the kit's. Fixed: the repair unmounts with the root's own `umount`. |
| 6 | Everything passed but one check: the log found no journal. That was the test's fault: a plain bind of the root into the image left out the VM journal mounted inside it. The test now binds the root recursively. |
| 7 | Passed, 22 checks, with the repair running inside the unpacked repair image (`89c5ec95…`). It restored all 2,020 files identical to the kit's, masked and unlinked the service, and wrote the EFI log with the journal (`starts.txt` lists the VM's starts, IDs blanked). A second run changed nothing, and the FAT checks clean. |
