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

A tmpfiles rule (`R! /usr/lib/modules/.old/* - - - 4w`) deletes what lands in `.old` after four
weeks.

Our kernels are unpacked, not installed through pacman, so pacman owns neither module folder:
- kit v9's `7.3.0-1-51-ARCH` came with the session copy;
- v10's `7.3.0-1-58-ARCH` was unpacked by `apply-v10 prepare`.

What happened on December 11:
1. **The v10 trial start (kernel -58)** moved v9's modules to `.old`.
2. **The next v9 start (kernel -51)** found none of its modules. Its initramfs carries only what it
   needs to mount the disk, so it still reached a desktop, but with no keyboard, trackpad, GPU or
   keyboard light. It then moved v10's modules to `.old` too.
3. **Every v9 start since** looks the same. The owner's video (`IMG_2835`) shows that start loading
   v9's own files: device tree `b138bbd6…`, initramfs `700e3870…` and "aura-try: marker is spent".
   So the boot files were never the problem.

The VM test of v10 (job 108) couldn't catch this: it ran `prepare` but never started the other
kernel.

## The repair

The repair start is v9 exactly (its Stage 2, kernel and device tree) with one change, in the
initramfs:
- after `init` mounts the root, it sources `repair.sh`;
- `repair.sh` moves each missing kernel's folder back from `/usr/lib/modules/.old/`;
- it masks `linux-modules-cleanup.service` and removes its `basic.target` link;
- it logs to `/var/log/ilinux-repair.log` and to the console.

The initramfs has no `mv`, `ln` or `rm`, so it borrows the root's own through the root's loader.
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
| `make_repair_initramfs.py` | Makes the repair initramfs from v9's (sha256 `700e3870…`, pinned). Deterministic, so the result is pinned too: `c450bff7…`. Only `init` (one added line) and `repair.sh` differ from v9's; repacking v9's own entries gives back v9's image byte for byte. Output in `build/`, never in Git |
| `repair-from-macos` | The macOS line above |

VM job 110 runs `repair.sh` against the kit v9 root, in three cases:
- both kernels in `.old`;
- run again;
- nothing to restore.

It also checks the repair initramfs.

## For v10

`apply-v10 prepare` must not leave unowned module folders to this service. The next v10 revision
masks the service before it arms a trial, and its `check` gains GPU and CPU rows.
