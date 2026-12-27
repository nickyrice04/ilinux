# One-start AVD firmware trial (research and plan; nothing here has been run live)

Goal: start once with the AVD firmware visible to the kernel, see whether the decoder binds, run the
supervised qualification jobs, then come back to today's default by itself. Normal starts keep AVD
unbound exactly as today. Everything that needs root is listed for the owner to run; this lab ran
none of it and changed no ESP, firmware, initramfs, ktrial or media-probe file.

## Why AVD is unbound today

The driver (`apple-avd`, t8142 variant matched by `apple,t6050-avd`) asks for `apple/avd-fw-v5-t2.bin`
and has no fallback image. The file is not installed on build 58 or 79, so probe fails and the device
stays unbound (journal of the current 58 start: probe failure at 1.696 s).

## The mechanism: one command-line word in the trial Stage 2 only

`firmware_class` is built into both kernels (`modules.builtin`), so the `firmware_class.path=DIR` word
works. The kernel then searches `DIR` first, then the usual `/lib/firmware/updates/<release>`,
`/lib/firmware/updates`, `/lib/firmware/<release>`, `/lib/firmware`.

Proposed trial words: ktrial's reviewed `guarded` policy plus one word:

```
firmware_class.path=/var/lib/eyelinux-avdlab/fw
```

- The word lives only in the trial Stage 2 (`aurora/stage2-eye79.bin`). Aura's Stage 1 spends the
  `aura-try` marker before it loads that Stage 2, so the next start uses the default Stage 2 again.
- `/var/lib/eyelinux-avdlab/fw/apple/avd-fw-v5-t2.bin` is an inert file for every other start: no
  default command line names the directory, so no other start loads firmware from it.
- **Timing:** on the current 58 start, `/init` ran at 1.164 s. The real-root systemd and udevd (pid 360)
  were up at 1.415 s, and the AVD firmware request failed at 1.696 s. The decoder probes from the real root, so
  a directory on the root file system is visible at probe time. No initramfs copy is needed, and
  initramfs changes are out of scope anyway. For the trial kernel itself, the check is direct.
  `avd.py trial initramfs` scanned the eye79 bundle's own initramfs (sha256 `3ccc7b5a…`). It has 70
  members: bash `/init`, `nvme-apple`, `apple-sart`, btrfs and the raid helpers, with no AVD module and
  no firmware. So AVD can only probe after the switch to the real root.
  Re-run the scan for any other bundle.
- `avd.py trial plan` derives this exact Stage 2 with ktrial's own `bootchain` code (imported
  read-only, the policy table patched in memory only) and checks:
  - The trial can be derived.
  - It maps back byte for byte to the default.
  - It equals the `guarded` loader plus the one word.
  - It fits within 1000 of Aura's 1024 bytes.
  - With the proposed table, ktrial names the loader `guarded-avdfw`.
  - Unmodified ktrial refuses it.

## What has to change before it can run (owner and ktrial maintainer)

1. **ktrial policy table (reviewed change, not applied here)**, in `summit/kernel/ktrial/bootchain.py`:

   ```python
   _SINGLE = (..., "firmware_class.path=")
   AVD_FW_DIR = "/var/lib/eyelinux-avdlab/fw"
   POLICIES["guarded-avdfw"] = _GUARDED + (
       Edit("append", None, "firmware_class.path=" + AVD_FW_DIR,
            "The kernel also searches this root-owned directory for firmware, on this start only. It holds "
            "just the pinned apple/avd-fw-v5-t2.bin (sha256 585f0a54...1d5f) from the signed avd-fw package; "
            "normal starts never search it, so the default keeps AVD unbound."),
   )
   ```

   - `services.predict` should treat it like `guarded`.
   - `verify-boot` should read the word back. `avd.py trial verify-boot` does that today, read-only.
   - Optionally restrict it to releases 79 and 58 through `RESTRICTED_POLICIES`. That table is keyed by
     package digest; the eye79 bundle's package digest is in its `bundle.json`.
2. **Firmware directory (root, once):** copy the image from the verified signed avd-fw package
   (`avd-fw 0.1.aurora4-3`, image sha256 `585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f`;
   provenance in `../media/evidence/avd-fw-provenance.json`):

   ```
   sudo install -d -m 0755 -o root -g root /var/lib/eyelinux-avdlab /var/lib/eyelinux-avdlab/fw /var/lib/eyelinux-avdlab/fw/apple
   sudo install -m 0644 -o root -g root <verified avd-fw-v5-t2.bin> /var/lib/eyelinux-avdlab/fw/apple/avd-fw-v5-t2.bin
   sha256sum /var/lib/eyelinux-avdlab/fw/apple/avd-fw-v5-t2.bin    # must print 585f0a54...1d5f
   ```

   - Every directory on the path must be root-owned and not group- or world-writable.
     `avd.py trial verify-boot` checks this; a user-writable parent could swap the image.
3. **Plan and arm with ktrial as usual:**
   - `plan bundles/eye79 --policy guarded-avdfw`, then `show` and `dry-run --world real`.
   - Make the `/run/ktrial` root copy, then `raw-esp`, `status --gates install`, `install`,
     `status --gates arm` and `arm`, exactly as in `summit/kernel/README.md` "Supervised use".

### Which kernel

| Option | Kernel | For | Against |
|---|---|---|---|
| **A (recommended)** | eye79 signed bundle | Already trialled once with `guarded`. Its regressions are known (`summit/trial79/RESUME.md`), so the only new variable is the firmware. | Build 79 is not the daily kernel. Records made there qualify 79 only. |
| B | signed build 58 | Today's kernel, so the only variable would be AVD. | ktrial's `bundle-package` builds 79 and 84 only, and the `eye58d` bundle is an unsigned local build. A signed 58 bundle needs a ktrial change first. |
| C | 58, runtime path | No restart at all. As root, write `/sys/module/firmware_class/parameters/path`, then bind `2309080000.avd`. | No trial watchdog and no automatic return: a DART fault or hang needs the power button. Rejected for this lab. |

## On the trial start

As the normal user, read-only:

```
python3 -I -B ~/Projects/eyelinux/summit/kernel/ktrial.py verify-boot plans/<tag>-guarded-avdfw.json --save
python3 -IB ~/Projects/eyelinux/summit/bridge79/avdlab/avd.py trial verify-boot
```

`trial verify-boot` states:
- `bound`: the word, the trial flag and the pinned root-owned image are present, and AVD bound.
- `firmware-trial-unbound`: the setup is right but the driver still refused. Save `journalctl -k -b`.
- `setup-mismatch`: stop; do not run decode jobs.
- `not-a-firmware-trial`: this is not the trial start.

If `bound`, a supervised slot runs the jobs listed by `avd.py slot-plan`, then `avd.py slot-run`, then
`avd.py qualify RUNDIR --slot TOKEN`. Then restart: the default 58 starts, AVD unbound again. Finally
run `ktrial status` and `ktrial rollback`.

## Failure modes and recovery

| What happens | What returns the machine | Time | Owner action |
|---|---|---|---|
| Kernel hangs before Linux adopts Aura's watchdog | Aura's trial watchdog resets into the default | 178 s | none; then `status`, `rollback` |
| Hang after adoption (initramfs, PID 1, dark desktop, a stuck AVD job holding the system) | `watchdog.open_timeout=900`: the kernel stops feeding, the watchdog resets | about 15 to 18 min | none; then `status`, `rollback` |
| Kernel panic (DART fault escalation, driver oops with panic_on_oops) | `panic=10` reboots, and the marker is already spent | 10 s | none |
| PID 1 crashes | `systemd.crash_action=reboot` | seconds | none |
| AVD DART faults or frame timeouts without a hang (upstream #3896 class, 8K AV1) | decode jobs fail and `qualify` records nothing | job deadline 60 s | restart normally into the default |
| Bind succeeds and `sync_state` completes on the power-manager supplier, so unused power domains may now be switched off (`apple-pmgr-pwrstate` on 58, `pmc-soc-vmax` on 79) | if another device loses power and hangs, the watchdog rows above apply | as above | note it in the evidence; this is the one trial-only effect beyond AVD itself |
| Wrong or corrupt image in the directory | the driver rejects it as today; `trial verify-boot` says `setup-mismatch` (digest) | none | fix the copy |
| Power cut or forced off during the trial | the next start is the default, because the marker was spent before Stage 2 | | `status`, `rollback` |
| Stage 1 could not make the spend durable, so the trial did not start | the default starts and the request is still armed | | `status`, then `disarm` (or restart once more) |
| ESP damaged | ktrial's raw FAT reader refuses `arm` and `rollback` | | fsck the ESP from the default; `raw-esp` |
| Owner wants to stay longer than about 15 min | `ktrial keep` hands the watchdog to systemd | | as README |

Not affected: the default Stage 2, v9 and v10, NVRAM, `/usr/lib/firmware`, the initramfs images,
installed packages, services and the media probe. No audio playback during the slot: speaker protection
is gated by `routes.speakers_locked()` and is not the subject of this trial.

**Cleanup (optional; the directory is inert):**

```
sudo rm -r /var/lib/eyelinux-avdlab
```

The qualification records under `~/.local/share/eyelinux/avdlab/qualified/` stay. They name the
release, module, firmware and driver digests, so they never admit a route on a system that differs.

## Alternatives considered and rejected

| Way to make the firmware visible | Why not |
|---|---|
| Install the avd-fw package (`/usr/lib/firmware/apple/...`) | Every start, on every kernel, binds AVD. That is not one-start and not reversible by a restart. |
| Release-specific directory `/usr/lib/firmware/7.3.0-1-79-ARCH/apple/...` | Every start of 79 binds AVD, including later 79 trials meant for other work. It also touches a package-owned tree. |
| Copy the image into a trial initramfs | Not needed (the probe runs from the real root), and initramfs changes are excluded for this task. |
| `firmware_class.path` written at runtime on 58, then bind | No watchdog and no automatic return (option C above). |
| Extra `module_blacklist` or `modprobe.blacklist` tricks to delay the probe | They add words without adding safety. A failed probe is already the default behaviour. |
