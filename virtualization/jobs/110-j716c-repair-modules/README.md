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
