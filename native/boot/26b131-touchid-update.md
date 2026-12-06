# Touch ID on the installed system (J716c): the update and how to use it

Prepared December 5, 2026, offline. **Nothing has run on the Mac.** The packages and scripts are
VM-tested only as far as a VM can go: the Secure Enclave and the sensor exist only on the Mac.

The owner asked for the fingerprint sensor to work under Linux, with Linux's own fingerprints.
This update does that the way the community does it on other Apple-silicon Macs, with iLinux's
own guard rails around it.

## Where this comes from

- **The driver is already installed.** The community kernel the SSD system runs
  (`linux-aurora 7.3.0.aurora1-51`) carries the Secure Enclave (SEP) driver `apple_sep`, with a
  T6050 profile named "T6050/J714s, K116s, J716c". It stays off because nothing loads it: the
  module has no aliases (research/j716c-touch-id-study.md).
- **It works on the same chip.** The Omarchy Mac project reports enrol, restart, restore and
  match on the 14-inch M5 Pro (J714s, also T6050) with exactly this kernel, `fprintd-aurora 1.94.5-6`
  and `libfprint-aurora 1.94.100-11`, the driver's xART guard at level 1, and Touch ID still ready
  after deep sleep: [omacom/omarchy-mac-pkgs#255](https://github.com/omacom/omarchy-mac-pkgs/pull/255)
  (open). The same project ships it for the 16-inch M4 Pro and M4 Max.
- **Nobody has reported the 16-inch M5 Max yet.** Same chip and profile, different board. Its
  sensor node names `apple/mesacal-j716c.bin` and `apple/msrk-j716c.bin`.
- **iLinux's boot already provides what the driver needs.** Aura 1.0.0b19 (the installed Stage 2)
  passes the volume group's identity (`/chosen/apfs-preboot-uuid`), this Mac's serial number,
  the boot policy and iBoot manifests in the SEP node, and leaves the SEP that iBoot started
  untouched. The installed tree has the `sep` alias Aura needs.

## The risk, in one paragraph

Linux gets its own fingerprints and its own key store; it never reads or changes macOS's
fingerprints, keybags or keychain. But the SEP is shared. Setting Touch ID up, and every match,
make the SEP move its anti-replay state forward, and that state is one file (the "gigalocker") in
the iBoot System Container that macOS and Linux both update. It only moves forward, so no backup
undoes it. The community's own manual says what a bug there would cost: with FileVault on,
macOS may not start and the Mac needs a DFU restore, which erases it; with FileVault off, macOS
resets its keychain and Touch ID fingerprints. The driver's guard (level 1) keeps Linux off the
records other systems created, apart from the shared root records and the one existing record
each key-store creation or boot-policy change needs. Details: research/j716c-touch-id-study.md.

**Back up macOS with Time Machine before turning Touch ID on.**

## What the update installs

Downloaded on the Mac, each checked against the SHA-256 below before anything changes (these are
the bytes downloaded here on December 5 with the owner's OK, their signatures checked in the VM):

| Package | From | Bytes | SHA-256 |
|---|---|---|---|
| `libgusb-0.4.9-2-aarch64.pkg.tar.xz` | Arch Linux ARM extra | 62,960 | `43cb6f36…f99b07` |
| `libfprint-aurora-1.94.100-11-aarch64.pkg.tar.xz` | Aurora ALARM testing-20261202.3 | 8,292,560 | `a3c91348…2fb739` |
| `fprintd-aurora-1.94.5-6-aarch64.pkg.tar.xz` | same | 140,612 | `ce6331be…a7122d` |
| `aurora-touchid-rearm-1-8-aarch64.pkg.tar.xz` | same | 17,256 | `45026308…a0c2a` |
| `aurora-sep-1-31-any.pkg.tar.xz` (not installed) | same | 48,488 | `bac48a97…ad3b9` |
| `openssl-4.1.1-1-aarch64.pkg.tar.xz` (not installed) | Arch Linux ARM core | 6,030,884 | `2f201469…82dad6` |

- From `aurora-sep` only its calibration tool is taken (`aurora-touchid-setup`, pinned). The rest
  of that package is not installed: it would load the driver whenever fprintd starts and change
  PAM, power-button and sleep settings.
- **OpenSSL 4 for fprintd only.** The community builds `libfprint-aurora` against OpenSSL 4
  (`libcrypto.so.4`); this system has OpenSSL 3.6.5. The VM found that first: without OpenSSL 4,
  fprintd cannot start. The November 30 builds of the same versions link OpenSSL 4 too.
  - The update takes only `libcrypto.so.4` (pinned) from Arch Linux ARM's openssl 4.1.1 and keeps
    it in `/usr/local/lib/ilinux/touchid/openssl4/`.
  - fprintd's drop-in points `LD_LIBRARY_PATH` there, so fprintd is the only program that loads it.
  - The system's OpenSSL 3.6.5, which everything else uses, is not changed. When this system moves
    to OpenSSL 4 itself, the private copy is no longer needed.
- Every dependency except libgusb is already in the v9 root, so pacman installs local files only
  and never touches the repositories.
- iLinux's own files (`tools/usb1-omarchy/ssd/touchid/`):
  - `ilinux-touchid` (the command below) and `touchid-activate`;
  - `ilinux-touchid-load.service`: loads the driver at boot only while `/etc/ilinux/touchid-on`
    exists, after the iBoot System Container's partition is there;
  - `ilinux-touchid-activate.service` and a udev rule: open `/dev/sep-bio` once when it appears,
    which starts Touch ID, and record whether it can enrol and match;
  - drop-ins: fprintd starts after both and finds the OpenSSL 4 library; the re-arm package's boot
    unit runs only while Touch ID is on;
  - `/etc/modprobe.d/ilinux-touchid.conf`: while Touch ID is off, `install apple_sep /bin/false`,
    so nothing can load the driver; once on, `options apple_sep xart_guard=1`.
- `/etc/aurora/touchid.conf` gets `require_password_after_boot = no`: this system logs in without
  a password, so Touch ID works from the start rather than after a first password.

## Steps on the Mac

Linux on the SSD (v9 or v9.1), with a network connection. All in one terminal.

1. **Install and turn on.** Paste the line in `tools/usb1-omarchy/ssd/touchid/install-command.txt`.
   It downloads `apply-touchid` from a pinned commit, checks its SHA-256, checks this Mac
   (J716c, the kernel, the driver's exact build, the sensor node, the iBoot System Container),
   downloads and checks the packages, installs, and then shows the warning above. Type
   `turn on touch id` to go on, or press Enter to leave it off (`sudo ilinux-touchid on` later).
   Turning it on:
   - copies the iBoot System Container, read only, to `/var/lib/ilinux-touchid/rollback/<time>/`
     (compressed, with SHA-256 sums). It is evidence and a last resort, not an undo;
   - rebuilds this Mac's calibration and root key from its own factory records into
     `/usr/lib/firmware/apple/` (root-only files; they carry this Mac's ECID and serial number and
     never leave it);
   - loads the driver, waits for `/dev/sep-bio` and Linux's keybag, activates Touch ID and
     prints whether it is ready. If anything fails, Touch ID is set off again from the next start.
2. **Enrol and match**, as `omarchy`, not with sudo: `fprintd-enroll`, then `fprintd-verify`.
3. **Restart Linux the usual way** (the M1's ssd-boot profile, or the standalone boot once
   enrolled), then `ilinux-touchid status`: `restore` should read `restored` and `touchid` `ready`.
   Then `fprintd-verify` again.
4. **Start macOS once** (Macintosh HD): check that Touch ID unlocks it after the first password,
   and that saved passwords (the keychain) open. Linux boots under the iLinux Boot Lab volume
   group, so the SEP files Linux's records under the Lab's identity: if you use Touch ID in the
   Lab's macOS too, check it there as well. Report the result.

`ilinux-touchid status` reads files only and never opens the sensor. The driver's kernel messages
go to the EFI partition's `ilinux-logs/touchid-<time>.log`, with IDs blanked, where macOS can read
them; summarize them, never commit them.

## Turning it off and taking it out

- `sudo ilinux-touchid off`: from the next start the driver no longer loads and modprobe refuses
  it; the re-arm PAM line and the calibration files go. `--delete-prints` first deletes the
  fingerprints while the driver still runs. Linux's keybag and the driver's other files under
  `/var/lib` stay: the community warns that deleting them strands what the SEP keeps for Linux.
- `sudo ilinux-touchid remove` (after `off` and a restart): removes the packages and files.
  The modprobe block stays.
- **After 5 failed matches** Touch ID locks, also across restarts, as on macOS. Log in once on a
  text console (Ctrl+Alt+F3) with your password to re-arm it.
- Do not run Omarchy's own fingerprint setup: it would swap in another libfprint.

## Checked so far (offline)

- **`test_touchid.py`, 20 tests.** The real scripts run in a sandbox with fake system commands:
  - install, a tampered download, and refusals before anything changes;
  - the consent prompt, and declining it;
  - backup, calibration, load and activation;
  - a failed activation, which turns Touch ID off again;
  - off, remove, an unexpected login stack, and every activation state.
- **VM job 105** (`virtualization/jobs/105-j716c-touchid/`), on a copy of the kit v9 root:
  - the signatures, one real package transaction, and every program resolving;
  - libfprint starting under the private OpenSSL 4 library, and the system OpenSSL unchanged;
  - units, drop-ins and the udev rule verifying;
  - modprobe refusing the driver while Touch ID is off, and loading it with `xart_guard=1` once on.

## Not covered yet

- Fingerprint at the lock screen (hyprlock) and for polkit; sudo here needs no password anyway.
- Suspend and resume with Touch ID on (the M5 Pro report includes one deep sleep).
- A newer kernel: the update refuses any `apple-sep.ko` other than the one checked here.
