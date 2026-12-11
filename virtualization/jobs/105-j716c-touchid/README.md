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

## December 11: v10 (kernel `7.3.0-1-58-ARCH`)

The kit now targets v10's driver, which reads this Mac's Touch ID factory records itself
(`native/boot/26b131-touchid-update.md`, section 1.5). The job changed with it:
- **A new share, `kernel58`:** Aurora's `linux-aurora 7.3.0.aurora1-58` package
  (`build/v10-inputs/alarm-aurora-testing-20261210.1/`, pinned in `artifacts.sha256`). Its
  modules are unpacked beside v9's, as v10's prepare step does on the Mac. The driver pin and
  modprobe's answers are checked against them, and the driver's strings must include the
  factory-record path.
- **No calibration tool:** `aurora-sep` is no longer an input.
- **One more package:** `aurora-sep-host-state` 1-2 from testing-20261210.1, with its signature.
  The transaction must add exactly five packages. The repair unit, with the kit's drop-in, must
  verify, and the repair runs under the root's Python on three synthetic stores: a whole one is
  left untouched, an empty one is left alone, and a short one is set aside and removed.
- **The evidence check** also reads a factory-record line.

**Result, December 11.** Run 8 stopped in the launcher, which still expected nine kit files. **Run 9
passed** (`build/j716c-touchid-vm-9`, `TOUCHID_KIT_CHECKS_PASSED`):
- six signatures valid with the pinned signers;
- the transaction adds exactly the five packages and removes nothing; no `.pacnew` file;
- v10's driver matches its pin, and its strings carry the factory-record path, the
  `/chosen/apfs-preboot-uuid` lookup and the host-state store;
- modprobe answers `install /bin/false` while off, and once on `insmod …/7.3.0-1-58-ARCH/…/apple-sep.ko
  xart_guard=1 xarm_trace=1`, after `ecc` and `ecdh_generic`;
- the repair unit verifies, and the three drop-ins attach (fprintd, the re-arm boot unit, the
  repair);
- the repair left the whole store untouched and the empty one alone, and moved the short one to
  the quarantine;
- the evidence tool passes both checkpoints and counts the factory-record line;
- the system OpenSSL is still 3.6.5-1, and libfprint starts under the private OpenSSL 4 (0 readers).

As before, the chroot does not apply the packages' presets; the kit does not rely on them (its
loader pulls the repair in).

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
