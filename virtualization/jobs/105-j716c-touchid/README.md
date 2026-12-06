# Job 105: the Touch ID kit on a copy of the kit v9 root

Checks the Touch ID kit (`tools/usb1-omarchy/ssd/touchid/`, explained in
`native/boot/26b131-touchid-update.md`) as far as a VM can. The assembly VM has no network, and
mounts every input share read-only.

```bash
python3 -I -B virtualization/jobs/105-j716c-touchid/run-host.py j716c-touchid-vm-1
```

## Inputs

| Share | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst`, the kit v9 root |
| `gfx` | Aurora's packaging key `aurora-alarm.asc` |
| `touchid` | the five packages and their signatures, downloaded with the owner's OK on December 5 (`build/j716c-touchid-inputs/`) |
| `job/kit` | the kit's files as `apply-touchid`'s FILES list names them, copied at launch |

## What it checks

1. **Signatures:** each package's signature against a pinned signer: Aurora's key for the four
   community packages, the Arch Linux ARM build key for libgusb.
2. **Pins:** each kit file against its pin in `apply-touchid`, the calibration tool inside
   `aurora-sep`, and the root's `apple-sep.ko` against the driver pin.
3. **The package transaction:** one real, signed `pacman -U`, with install scripts, as on the Mac.
   - It adds exactly libgusb, libfprint-aurora, fprintd-aurora and aurora-touchid-rearm, and
     removes nothing.
   - It leaves no dependency unsatisfied that was satisfied before.
   - The re-arm package's preset enables its units.
4. **ELF:** every new program, library and PAM module resolves against this root.
5. **libfprint-aurora:** it carries the SEP reader's driver, and its drop-in lets fprintd open
   `/dev/sep-bio`.
6. **systemd and udev:**
   - the kit's units pass `systemd-analyze verify`;
   - the drop-ins attach to fprintd and to the re-arm boot unit;
   - the udev rule passes `udevadm verify`.
7. **modprobe:**
   - while Touch ID is off, `modprobe apple_sep` resolves to `install /bin/false`;
   - once on, it loads `apple-sep.ko xart_guard=1`;
   - no other file in the root loads the driver.
8. **PAM and the calibration tool:**
   - the console login stack ends in `auth include system-local-login`, where `apply-touchid`
     adds the re-arm line;
   - the calibration tool runs under the root's Python.

## Result, December 5

Five runs (`build/j716c-touchid-vm-1` to `-5`). Runs 3 and 4 stopped on harness mistakes:
`systemctl cat` refuses an offline root, and modprobe prints `/lib/modules/` with a trailing
space. **Run 5 passed** (`TOUCHID_KIT_CHECKS_PASSED`).

- **Run 1 found a real blocker.** The community builds `libfprint-aurora` against OpenSSL 4
  (`libcrypto.so.4`), which this root's OpenSSL 3.6.5 does not have, and the package does not
  declare it. fprintd could not have started.
  - The testing-20261130.3 builds of the same versions link OpenSSL 4 too.
  - The fix: `libcrypto.so.4` from Arch Linux ARM's openssl 4.1.1, in
    `/usr/local/lib/ilinux/touchid/openssl4/`, found by fprintd alone through its drop-in.
- **Run 5:**
  - Six signatures valid with the pinned signers.
  - The transaction adds exactly the four packages, removes nothing, adds no dependency problem
    and leaves no `.pacnew` file.
  - Every program and module resolves. libfprint and fprintd resolve through the private
    library, and libfprint loads and starts: it lists 0 readers in the VM.
  - The system's OpenSSL is still 3.6.5-1.
  - The units and fprintd with its drop-ins pass `systemd-analyze verify`, and the udev rule
    passes `udevadm verify`.
  - modprobe answers `install /bin/false` while off. Once on, it answers `insmod …/apple-sep.ko
    xart_guard=1`, after the generic `ecc` and `ecdh_generic` modules.
  - The kit's load unit is the only file in the root that loads the driver.
  - The calibration tool runs under the root's Python 3.14.
- **Not applied in the chroot:** aurora-touchid-rearm's install script did not enable its units
  through presets. `apply-touchid` now enables both itself (the boot unit only runs while Touch ID
  is on).

### December 6: the evidence tool

Runs 6 and 7 added `touchid-evidence` (the read-only checkpoints) and the trace option.

- **The new check:** the tool runs under the root's Python 3.14, against a fake container and
  kernel log. A change inside the gigalocker, with the driver bound, must pass.
- **The on rule** is now `xart_guard=1 xarm_trace=1`.
- **Run 6 stopped on a harness mistake.** Its second checkpoint had no bound driver, so the tool
  correctly said STOP ("changed while the Touch ID driver was not loaded").

## What it cannot check

The Secure Enclave, the sensor, the iBoot System Container and enrolment exist only on the Mac.
`apply-touchid`'s own logic (consent, backup, failure handling, off and remove) is covered by
`tools/usb1-omarchy/ssd/touchid/test_touchid.py` in a sandbox.
