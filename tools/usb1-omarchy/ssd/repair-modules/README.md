# The repair start: putting the kernel modules back

December 11, 2026.

## What broke

Omarchy's root carries `kernel-modules-hook` 0.1.7. That package enables
`linux-modules-cleanup.service` at `basic.target`, and at every start the service runs:

```
for i in /usr/lib/modules/[0-9]*; do
  if [[ ${i##*/} = '%v' ]] || pacman -Qo "${i}"; then continue; fi   # %v: the running kernel
  rsync -AHXal "${i}" /usr/lib/modules/.old/; rm -rf "${i}"
done
```

Its tmpfiles line, `R! /usr/lib/modules/.old/* - - - 4w`, empties `.old` at **every** start. With
this systemd (v262), the age on an `R` line applies only under `--clean`, and at boot tmpfiles runs
`--remove --boot`. So a moved folder survives exactly one start.

Our kernels are unpacked, not installed through pacman, so pacman owns neither module folder:
- kit v9's `7.3.0-1-51-ARCH` came with the session copy;
- v10's `7.3.0-1-58-ARCH` was unpacked by `apply-v10 prepare`.

What happened on December 11:
1. **The v10 trial start (kernel -58)** moved v9's modules to `.old`.
2. **The next v9 start (kernel -51):**
   - early on, tmpfiles emptied `.old`, deleting v9's modules;
   - v9's initramfs carries only what it needs to mount the disk, so the start still reached a
     desktop, but with no keyboard, trackpad, GPU or keyboard light;
   - the service then moved v10's modules into `.old`.
3. **The start after that** deleted v10's modules the same way.
4. **Every v9 start since** looks the same. The owner's video (`IMG_2835`) shows that start loading
   v9's own files: device tree `b138bbd6…`, initramfs `700e3870…` and "aura-try: marker is spent".
   So the boot files were never the problem.

The VM test of v10 (job 108) couldn't catch this: it ran `prepare` but never started the other
kernel.

## The repair

The first repair start (December 11, `c450bff7…`) found `.old` already empty, as the line above
explains. It masked the service but couldn't bring the modules back. **Repair v2** carries v9's
modules itself.

The repair start is v9 exactly (its Stage 2, kernel and device tree) with one change, in the
initramfs. After `init` mounts the root, it sources `repair.sh`, which:
1. puts back each kernel whose folder lacks `modules.dep`:
   - from `.old` if it is there;
   - for v9's, otherwise from the image's `/restore/7.3.0-1-51-ARCH`, which is kit v9's own folder
     taken from the kit root image (job 104). It copies under a temporary name, then renames;
2. masks `linux-modules-cleanup.service` and removes its `basic.target` link;
3. logs to `/var/log/ilinux-repair.log`, to the console, and to the EFI partition
   (`ilinux-logs/<UTC>-repair/`):
   - what it did and the module folders;
   - the journal of the last six starts (kernel log, warnings and all of it);
   - the end of pacman's log.

   IDs are blanked. In macOS, `stage-from-macos --logs` copies it, so the v10 trial's journal comes
   without a keyboard. v10's own modules aren't restored: the next v10 revision unpacks them again.

The initramfs has no `mv`, `ln` or `rm`, so it borrows the root's own through the root's loader.
The library path includes the root's `/usr/lib/systemd`, where `journalctl` keeps
`libsystemd-shared`.
`repair.sh` never stops the start, and systemd starts next whatever happens. Run a second time, it
finds both kernels in place and changes nothing.

It runs once, through Aura's `aura-try` marker, as v10's trial does: the start after it is the
default v9 again. In macOS:

```bash
bash ~/Documents/iLinux/ilinux-publish/tools/usb1-omarchy/ssd/repair-modules/repair-from-macos
```

The line:
- checks that v9 is the default and that v9's initramfs is the one the repair was made from;
- copies the pinned repair initramfs to `aurora/repair/`;
- writes `aurora/stage2-repair.bin` (v9's Stage 2 bytes with only the initramfs path in its `boot=`
  line changed);
- arms the marker last.

`--undo` removes the marker before the start uses it.

## Files

| File | What |
|---|---|
| `repair.sh` | The repair, sourced by the repair initramfs's `init` |
| `make_repair_initramfs.py` | Makes the repair initramfs from v9's (sha256 `700e3870…`, pinned) and the kit root image (`a4aeeb4c…`, pinned). The result is deterministic and pinned: `89c5ec95…`, 59 MB. v9's entries are unchanged except `init` (one added line); `repair.sh` and `/restore` (2,020 files) are added. It reads the module folder straight from the image's zstd stream: unpacking onto this Mac's case-insensitive disk folded four modules whose names differ only in case (`xt_DSCP.ko`/`xt_dscp.ko`, and the `HL`, `RATEEST` and `TCPMSS` pairs). Output in `build/`, never in Git |
| `repair-from-macos` | The macOS line above |

VM job 110 runs `repair.sh` against the kit v9 root, with the VM's journal and a FAT EFI disk:
1. **The M5 now:** v9's folder gone and `.old` empty.
   - v9's folder must come back identical to the kit's, with the same modes.
   - The service must be masked and unlinked.
   - The log must land on the EFI partition, blanked.
2. **The same again:** nothing changes.

It also checks the repair initramfs: v9's entries unchanged except `init`, and `/restore` equal to
the kit's folder.

## For v10

`apply-v10 prepare` must not leave unowned module folders to this service. The next v10 revision
masks the service before it arms a trial, and its `check` gains GPU and CPU rows.
