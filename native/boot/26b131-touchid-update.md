# Touch ID on the installed system (J716c): procedure, evidence and risk

Prepared December 5–6, 2026, offline; updated December 11 for v10 (kernel `7.3.0.aurora1-58`,
section 1.5), and run on this Mac that day: all eight checkpoints PASS (see "Results on this Mac"). The owner wants the
fingerprint sensor working under Linux with Linux's own fingerprints, and wants the risk managed
first. This document is the procedure:
1. the evidence;
2. the controls to check on macOS beforehand;
3. the stages with checkpoints and stop rules;
4. the options that were considered, and the risk that remains;
5. the kit reference.

## Results on this Mac (December 11, kernel `7.3.0.aurora1-58`)

- **Stage A** installed the kit with Touch ID off. The sensor's records come from this Mac's factory
  records.
- **Stage B** created Linux's key store:
  - 2 shared root writes;
  - 1 rewrite of a pre-existing kind-4 record, in the key-store creation window;
  - nothing refused, and every changed block inside the gigalocker.
- **macOS then re-approved its boot policies, once.** The first macOS start after stage B went to
  recovery and asked for an admin password. It re-signed the LocalPolicy of macOS and of iLinux Boot
  Lab (including the Lab's custom boot object), then macOS started normally. A Linux start with Touch
  ID on, then a macOS start, did not ask again.
- **Stage C:** one finger enrolled; 6 of 6 matches; the fingerprint survived the restart.
- **Checkpoints B and D in macOS:** Touch ID, saved passwords, the fingerprint list and FileVault
  all fine.

What each step wrote, measured here:

| Step | Shared root writes | Session-record writes | Rewrites of non-Linux records |
|---|---|---|---|
| Key-store creation (stage B) | 2 | 1 | 1 |
| A Linux start, no enrolment | 0 | 0 | 0 |
| Enrolling one finger | 5 | 0 | 0 |
| Each match | 4 | 0 | 0 |
| A Linux start with the finger enrolled | 0 | 0 | 0 |

- The enclave kept no session records of its own for Linux. Linux's list stayed empty throughout.
- At every start the enclave asks to delete one session record that doesn't exist. The guard refuses
  deleting any existing record it didn't create, and it refused nothing.

## Recommendation

**In the next sitting, as its last item, only after the standalone boot works and every control in
section 2 has passed.**
- Run stages A and B, then check macOS (checkpoint B).
- Go on to stage C only if checkpoint B passes, and to daily use only after checkpoint D.
- If the sitting runs long, or the standalone boot needs more work, move Touch ID to the sitting
  after. Stage A touches nothing in the Secure Enclave and can be done at any time.

**The risk that remains, in plain words.** Linux gets its own fingerprints. It never reads or
changes macOS's fingerprints, keybags or keychain.
- **The shared file.** The Secure Enclave (SEP) keeps its anti-replay state in one file, which
  macOS and Linux both update.
- **What gets rewritten.** Every fingerprint match under Linux rewrites the two records in that
  file that every system shares. Setting up Linux's key store, and the first Linux start after a
  boot-policy change, also rewrite at most one more shared record.
- **The worst case.** If a driver bug ever wrote one of those wrongly, macOS could refuse its own
  keys. With FileVault On, which it is here, the way back is a DFU restore that erases the Mac,
  then Time Machine, then reinstalling the iLinux setup.
- **How likely.** Nobody has reported that happening. But only a handful of people run this, one
  person once on the M5 chip, and nobody yet on this model.
- **What the checkpoints can and can't do.** They show every shared write after it happens and
  stop the trial at the first surprise. They cannot prevent a bad write.

## 1. What Linux writes, exactly

### 1.1 The rules the driver enforces (Confirmed)

Sources:
- the installed driver, `apple-sep.ko` from `linux-aurora 7.3.0.aurora1-58` (v10): strings and
  parameters;
- the community source it comes from, aurora-silicon/linux at `84734bd` (`xarm.rs`,
  `xart_guard.rs`, `xart_store.rs`, `profile.rs`). The rules below are unchanged from the
  `7.3.0.aurora1-51` build this procedure was first written for (`dc8f6f7`).

**The protocol.** The SEP never touches the disk itself. It asks the running system to read or
write records of the "gigalocker", a 6 MiB file in the iBoot System Container. The requests are:
- root read and write (opcodes `0x00` and `0x01`) for the two **root records** (kinds 1 and 2).
  Every system on the Mac shares them;
- session read, write and delete (`0x05`, `0x06`, `0x07`) for **session records** (kinds 3 and 4),
  each keyed by a random id. Nothing in a record says which system wrote it.

**What the guard allows at level 1** (`xart_guard=1`, the T6050 default; the kit also sets it
explicitly):

| Request | Allowed? |
|---|---|
| Write a root record | Yes, at level 1 (refused at level 2) |
| Write or delete a session record Linux created | Yes. Each new record is listed in `/var/lib/aurora-sep-xart-owned.bin` before it is written |
| Write or delete a session record that existed when the driver started and is not Linux's | Refused. The one exception is below |
| The exception | One rewrite, never a delete, of one existing **kind-4** record, once per boot, inside a window: Linux's key-store creation, or the first unlock of Linux's existing key store. In the installed build that unlock window also covers Touch ID's activation at each start. The record's old value is saved to `/var/lib/aurora-sep-xart-policy-previous.bin` first; if it can't be saved, the write is refused |

So the only state Linux can change that macOS also uses:
- the two root records;
- at most one pre-existing kind-4 record per boot.

macOS's own session records are refused. A refused write fails the SEP's request: Touch ID then
doesn't work, but nothing else changes. On an M2 Max a refused key-store creation also left the
SEP silent until a restart (omacom/linux-aurora#209).

### 1.2 How many writes each step makes

The community measured these on other Macs. Nobody has measured them on T6050 yet; the checkpoints
in section 3 measure them on this Mac.

| Step | Writes measured on other Macs | Shared with macOS |
|---|---|---|
| Key-store creation (stage B) | M1 Pro (guard off): 1 new Linux record, 1 root, and 1 rewrite of a pre-existing record (it grew 71 bytes). M2 Pro, M3 Air: 1 kind-4 rewrite inside the creation window. M2 Air: no writes at all | 1 root (M1 Pro) and at most 1 kind-4 record |
| Enrolling a finger (stage C) | Not measured on a guarded Mac. On the M5 Pro it worked under guard level 1, so it wrote only Linux's records and roots | Roots, if any |
| Each fingerprint match | M1 Pro (guard off): 2 pre-existing session records and **both roots**. Under guard level 1 the session writes must be Linux's own, because matching works on the M5 Pro | **Both roots, every match** |
| Each Linux start, no macOS start since and the same boot policy | M1 Pro: reads only | None |
| First Linux start after macOS ran | M3 Max (3 times): the unlock window opened and closed unused, so no rewrite. M3 Air: the SEP asked for 1 kind-4 rewrite, which that older build refused (#396) | At most 1 kind-4 record |
| First Linux start after a boot-policy change (a new Stage 1) | M4 Pro: 1 kind-4 rewrite and 1 root at the first unlock (aurora-silicon/linux#1190) | 1 kind-4 record and 1 root |
| Deleting a fingerprint | Writes to Linux's records | None |

### 1.3 What the community has seen

- **M5 Pro (J714s, the same T6050 chip):**
  - one tester, in an open pull request
    ([omacom/omarchy-mac-pkgs#255](https://github.com/omacom/omarchy-mac-pkgs/pull/255), December 4);
  - one cycle: enrol, restart, restore, match, and one deep sleep, with guard level 1;
  - no check of macOS afterwards is reported, and the only review is from a bot.
- **M3 Max, FileVault on** (in [#396](https://github.com/omacom/linux-aurora/issues/396)): three
  rounds of macOS and Linux. After each Linux session macOS had the same fingerprints, Touch ID
  unlocked it, and the login keychain opened.
- **Failures reported, all on the Linux side:**
  - Touch ID blocked after a macOS start on an M3 Air (#396);
  - key-store creation refused, with the SEP silent until a restart, on an M2 Max (#209);
  - Touch ID lost after a Stage 1 re-enrolment on an M4 Pro, until a one-time allowance
    (aurora-silicon/linux#1190).
- **No reported macOS damage.** On December 6 the omacom and aurora-silicon trackers had no report
  of macOS losing data, resetting its keychain or needing a DFU restore because of Linux Touch ID.
  Omarchy's warning about those outcomes describes what a bad write would cost; it isn't an
  incident report.

### 1.4 What we measure on this Mac

`sudo ilinux-touchid evidence LABEL` records a read-only checkpoint
(`/usr/local/lib/ilinux/touchid-evidence`). It never opens the sensor and sends nothing to the
SEP. Each checkpoint holds:
- the driver's status;
- this boot's xART requests, counted from the driver's trace (`xarm_trace=1`, which the kit sets):
  shared root writes, session writes and deletes, rewrites of records Linux did not create, and
  refusals and failures;
- how many records are on Linux's own list;
- a hash of every 4 KiB block of the iBoot System Container.

It compares each checkpoint with the previous one and says **PASS** or **STOP**.

**STOP if:**
- the guard isn't at level 1;
- any request was refused or failed;
- Touch ID failed, its fingerprints couldn't be proven, or a match couldn't save its state;
- more than one record Linux did not create was rewritten in one boot;
- in the same boot, any block of the container changed outside the gigalocker, or anything
  changed while the driver wasn't loaded.

Across a macOS start the block count includes macOS's own writes and is reported, not judged.
`ilinux-touchid on` takes a checkpoint itself just before the driver loads and just after, and
backs out on STOP. The reports go to the EFI partition's `ilinux-logs/touchid-evidence/`, with no
identifiers, so they can be read from macOS.

### 1.5 What changed with v10's driver (December 11)

v10's driver (`7.3.0.aurora1-58`, source `84734bd`) differs from the December 2 build in five ways
that matter here.
- **It reads this Mac's Touch ID factory records itself.** The sensor needs its factory
  calibration and, on this sensor, its signed root key. The driver first asks for the files the
  device tree names. When none is installed, it reads the records from the Hardware volume of the
  iBoot System Container, read only, and rebuilds them with this Mac's seal and trust bundle. The
  enclave checks the signatures (`sensor_factory.rs`).
  - It uses only the container whose Preboot volume holds the volume group that
    `/chosen/apfs-preboot-uuid` names; Aura copies that from iBoot. Another Mac's container is
    refused.
  - So the kit no longer rebuilds or installs a calibration (the community's
    `aurora-touchid-setup` is gone from it), and it stops if a packaged calibration or root key
    is installed, because the driver would use that instead.
  - The kernel log says which it used: `sensor: … is not packaged; using this Mac's factory
    calibration from its iBoot System Container`. The checkpoints count those lines.
- **The profile names this Mac.** `T6050/J714s, K116s, J716c`: warm attach (iBoot boots the SEP),
  the sensor at `0x505108000`, and guard level 1 by default, as before.
- **A host-state store.** The driver keeps Linux's host state (the identity bag, the records a password
  re-arm provisions, and the match credentials' bookkeeping) in `/var/lib/aurora-sep-host-state.bin`. A power cut
  during a write can leave it short, and the driver then refuses it, so Touch ID stays off until
  it is repaired. The community's `aurora-sep-host-state` repairs a short store before the driver
  loads, keeping a copy of the old file in `/var/lib/aurora-sep-quarantine`. The kit installs it
  and runs it before its own loader, only while Touch ID is on.
- **A new restore state, `refused`.** The enclave refused Linux's stored fingerprints, which then
  have to be enrolled again. The activation reports it, and a checkpoint says STOP.
- **Boot-policy requests through `/dev/sep-pnon`.** Root can now ask the enclave to create or
  re-sign a volume group's boot policy. Each such request may rewrite existing kind-4 records,
  inside its own window (`BootPolicyWindow`). The kit never uses `/dev/sep-pnon`. It also never
  makes the one-time allowance file (`/var/lib/aurora-sep-xart-allow-once.bin`); the install
  refuses to start while one is waiting, and a checkpoint that finds one says STOP.

What stays the same:
- the guard rules in 1.1;
- the trace lines the checkpoints count;
- the files the driver keeps under `/var/lib`, which the backup copies.

## 2. Controls before the sitting (on macOS)

Each control should pass before stage B. None of them involves Linux.

**C1. A fresh, verified Time Machine backup.**
1. Connect the backup disk and back up now: System Settings > General > Time Machine >
   Back Up Now, or `tmutil startbackup --block` in Terminal. Wait for it to finish.
2. `tmutil latestbackup` should print a backup from today.
3. Open Time Machine and restore one small file to the Desktop, to prove the backup reads.
4. Under Time Machine > Options, check that nothing important is excluded. Your iLinux folder,
   including `build/`, should be backed up.
5. Unplug the disk for the sitting.

After a DFU restore, Migration Assistant brings everything back from this backup.

**C2. The FileVault recovery key.** FileVault is On for Macintosh HD.
1. `sudo fdesetup haspersonalrecoverykey` prints `true` if a personal recovery key exists.
2. `sudo fdesetup validaterecovery` asks for the key and prints `true` if it matches. This
   changes nothing.
3. If there is no personal key, System Settings > Privacy & Security > FileVault shows how
   recovery works (your Apple Account, or a key). `sudo fdesetup changerecovery -personal` makes a
   new key; write it down. That changes a FileVault setting, so it's your decision.

The key helps with milder problems, such as macOS asking for it after a change. In the worst case
the SEP itself refuses its state, and the key also goes through the SEP, so the backup is the real
protection (Likely).

**C3. The M1 as the DFU host, rehearsed.** If macOS won't start, the M1 revives or restores this
Mac.
- **What it needs** (Apple):
  - macOS Sonoma 14 or later on the M1, with internet;
  - Finder (Apple Configurator is optional);
  - a USB-C cable that carries data and charging. Apple says not a Thunderbolt 3 cable.
- **The port is uncertain on this model.**
  - Apple's DFU-port article (updated November 5, 2026) puts the 16-inch under "all other
    models": the leftmost USB-C port when you face the Mac's left side, which is the one next to
    MagSafe.
  - An owner of a 16-inch M4 Pro found the DFU port on the right side
    ([lapcatsoftware, February 2026](https://lapcatsoftware.com/articles/2026/2/1.html)), and
    [Eclectic Light](https://eclecticlight.co/2026/02/06/apple-silicon-macs-have-2-types-of-thunderbolt-ports/)
    also doubts Apple's note for the 16-inch.
  - So rehearse it once, before the sitting.
- **The rehearsal.** It changes nothing unless you click Revive or Restore.
  1. Shut the M5 down. Connect the cable from the M1 to the M5's left port next to MagSafe.
     Plug nothing else into the M5.
  2. On the M5, press and release power, then at once hold left Control, left Option, right
     Shift and power for 10 seconds. Release the three keys and keep holding power for up to 10
     more seconds. The screen stays black.
  3. On the M1, Finder's sidebar should show "Mac DFU Mode". **Click nothing.**
  4. To leave, unplug the cable, hold the M5's power button for 10 seconds, then start it
     normally.
  5. If nothing appeared, shut down the same way and repeat with the right-side USB-C port.
     Write down which port worked.
- **Revive or restore** (Apple):
  - **Revive** updates the firmware and recoveryOS and keeps the data where it can. Try it first.
    It may also move the system firmware past the version this boot stack was checked with
    (Likely).
  - **Restore** erases the Mac and reinstalls firmware and macOS. Here that also removes the Lab,
    Linux and the iLinux boot setup. Everything then comes back from Time Machine, plus a
    reinstall of the Lab, the Recovery steps and the SSD install.

**C4. Optional: FileVault Off for the trial only.** The community's manual says a bad write
with FileVault Off costs the keychain and the Touch ID fingerprints, and macOS still starts: no
DFU restore.
- **Trade-off:** while it is off, the Mac starts to the login window without the disk password.
- **How:** turn it off before stage B, and back on after checkpoint D (System Settings > Privacy &
  Security > FileVault).
- It's your call. It shrinks the worst case the most.

**C5. Settle the boot policy first.** Do the Recovery visit that enrols the standalone Stage 1
**before** stage B, and plan no Stage 1 change soon after. Each change of boot policy makes the
next Linux start rewrite one shared kind-4 record (aurora-silicon/linux#1190).

**C6. Time.** Start stage B only if there is time to finish checkpoint B (start macOS and check
it) in the same sitting.

## 3. The stages, with checkpoints and stop rules

Run everything in Linux on the SSD, in one terminal, as `omarchy`. Keep each checkpoint's output;
the reports are also on the EFI partition.

### Stage A: install, with Touch ID off

1. Paste the line from `tools/usb1-omarchy/ssd/touchid/install-command.txt`. It checks this Mac,
   the kernel and the driver's exact build. It then downloads and checks the packages, installs,
   and shows the warning. **Press Enter** to leave Touch ID off.
   - Use the line rendered for the commit that holds this procedure. Lines from before December 11
     are for kernel `-51` and refuse v10.
2. `ilinux-touchid status` should show installed yes, turned on no, and driver loaded no.
3. Run `sudo ilinux-touchid evidence installed`. Expected: **PASS**, driver not loaded, first
   checkpoint.

**Stop rule:** any failure here is harmless, because the SEP wasn't touched. Run
`sudo ilinux-touchid remove` and report.

### Stage B: turn it on, which creates Linux's key store

1. Run `sudo ilinux-touchid on`. Read the warning and type `turn on touch id`. It then:
   - backs up the iBoot System Container, read only;
   - takes checkpoint `before-on` (expected PASS, nothing changed since stage A);
   - loads the driver and waits for Touch ID to come up. The driver reads this Mac's factory
     records for the sensor itself, and the kit prints the driver's lines about them;
   - takes checkpoint `after-on`.
2. **What `after-on` should show:**
   - 1 to 2 of Linux's own records listed;
   - a few session-record writes and 1–2 shared root writes;
   - at most 1 rewrite of a record Linux did not create;
   - nothing refused or failed;
   - every changed block inside the gigalocker;
   - the sensor's records taken from this Mac's factory records, none refused;
   - Touch ID ready, with no fingerprints yet (`restore empty`).
3. On STOP, or if Touch ID doesn't come up, the kit sets Touch ID off from the next start by
   itself.
4. **Stop here. Enrol nothing yet.** Shut Linux down.

### Checkpoint B: macOS, before any Linux enrolment

1. Start Macintosh HD. The FileVault password at startup should unlock it as usual.
2. Log in. Then check:
   - Lock the screen and unlock it with Touch ID.
   - Open a saved password in the Passwords app (the keychain).
   - System Settings > Touch ID & Password lists the same fingerprints as before.
   - `fdesetup status` says FileVault is On (or Off, if you chose C4).
   - If you use Touch ID in the Lab's macOS, check it there too: Linux files its records under
     the Lab's identity.
   - **macOS may go to recovery once** and ask for an admin password to re-approve its boot policies.
     It did here after stage B, and didn't repeat. Typing the password there is fine.
3. Start Linux again and run `sudo ilinux-touchid evidence after-macos`. It covers another boot,
   so it reports the container blocks macOS changed without judging them. Then run
   `ilinux-touchid status`: touchid ready, restore empty.

**Results:**
- **All pass:** go on to stage C.
- **Linux Touch ID is not ready after the macOS start, but macOS is fine:** the guard did its job
  (#396). Run `sudo ilinux-touchid off`, restart and report. Never lower the guard.
- **macOS asks for the recovery key, warns about the keychain, or lost fingerprints:** stop. Keep
  macOS as it is. In Linux, run `sudo ilinux-touchid off`. Report, and restore the keychain from
  Time Machine if needed.
- **macOS won't start:** connect the M1 to the DFU port you found in C3. Try **Revive** first.
  If that fails, **Restore**, then Migration Assistant from Time Machine, then reinstall the
  iLinux setup.

### Stage C: one finger, a few matches, one restart

1. Run `fprintd-enroll` (as `omarchy`, not with sudo). Lift and place the finger until it says
   `enroll-completed`.
2. Run `sudo ilinux-touchid evidence after-enrol`.
3. Run `fprintd-verify` three times, with the enrolled finger, then
   `sudo ilinux-touchid evidence after-matches`. Expected: about 2 shared root writes per match,
   Linux's own session writes, and no rewrites of records Linux did not create.
4. Restart Linux. Run `ilinux-touchid status` (restore restored, touchid ready), then
   `sudo ilinux-touchid evidence after-restart`. Expected: reads only.
5. Run `fprintd-verify` once more, then `sudo ilinux-touchid evidence after-restart-match`.

**Stop rule:** any STOP, `restore unproven`, `matching blocked`, or more than 5 failed matches
(Touch ID locks). Run `sudo ilinux-touchid off`, restart, and report the evidence files.

### Checkpoint D: macOS again

Repeat checkpoint B's macOS checks, then in Linux run `sudo ilinux-touchid evidence after-macos-2`
and `fprintd-verify` once. **All pass: Touch ID is fit for daily use.**
- If you chose C4, turn FileVault back on now.
- After any kernel or driver update, take one checkpoint and do one macOS check.

## 4. Options that could cut the shared writes, and why they don't

- **Guard level 2.** It refuses the shared root records, but every match writes them, so every
  match fails. Key-store creation would then stall the SEP, as on the M2 Max. Not usable.
- **A separate volume group for Linux.** It keeps Linux's session records apart from the Lab
  macOS's. The roots and the shared kind-4 record aren't tied to a system's identity, so it
  changes nothing for Macintosh HD. It would also cost a new macOS install and Recovery visit.
- **Key-store settings.**
  - Provisioning the key store has no switch in this build.
  - `trusted_keys=0` and `filevault_api=0` would skip APIs Touch ID doesn't use. But in this build
    the reference key's signing runs inside Touch ID's activation window, and no Touch ID result
    exists with them off. Not recommended.
- **What actually shrinks the risk:**
  - fewer matches: each one rewrites the shared roots, and with password-free sudo matches happen
    only when you ask for them;
  - no boot-policy changes after setup;
  - no more switching between macOS and Linux than needed;
  - FileVault Off during the trial (C4), which shrinks the worst case;
  - stopping at the first STOP.

## 5. Kit reference

### What the update installs

Downloaded on the Mac, each checked against the SHA-256 below before anything changes. These are
the bytes downloaded here on December 5 with the owner's OK, with their signatures checked in the
VM:

| Package | From | Bytes | SHA-256 |
|---|---|---|---|
| `libgusb-0.4.9-2-aarch64.pkg.tar.xz` | Arch Linux ARM extra | 62,960 | `43cb6f36…f99b07` |
| `libfprint-aurora-1.94.100-11-aarch64.pkg.tar.xz` | Aurora ALARM testing-20261202.3 | 8,292,560 | `a3c91348…2fb739` |
| `fprintd-aurora-1.94.5-6-aarch64.pkg.tar.xz` | same | 140,612 | `ce6331be…a7122d` |
| `aurora-touchid-rearm-1-8-aarch64.pkg.tar.xz` | same | 17,256 | `45026308…a0c2a` |
| `aurora-sep-host-state-1-2-any.pkg.tar.xz` | Aurora ALARM testing-20261210.1 | 8,668 | `7577fd57…c80c99` |
| `openssl-4.1.1-1-aarch64.pkg.tar.xz` (not installed) | Arch Linux ARM core | 6,030,884 | `2f201469…82dad6` |

- **Nothing from `aurora-sep`.** v10's driver reads the factory records itself, so its calibration
  tool isn't needed. The rest of that package would load the driver whenever fprintd starts and
  change PAM, power-button and sleep settings.
- **`aurora-sep-host-state`**, which repairs a short host-state store before the driver loads
  (section 1.5). The other packages are the December 2 builds, which have the same build recipes
  as the December 10 release.
- **OpenSSL 4 for fprintd only.**
  - The community builds `libfprint-aurora` against OpenSSL 4 (`libcrypto.so.4`); this system has
    OpenSSL 3.6.5, so without OpenSSL 4 fprintd can't start. The November 30 builds link OpenSSL 4
    too.
  - The update takes only `libcrypto.so.4` (pinned) from openssl 4.1.1, into
    `/usr/local/lib/ilinux/touchid/openssl4/`. fprintd's drop-in points `LD_LIBRARY_PATH` there,
    so nothing else loads it.
  - The system OpenSSL is not changed.
- **No repositories.** Every dependency except libgusb is already in the installed root, so pacman
  installs local files only.
- **iLinux's own files** (`tools/usb1-omarchy/ssd/touchid/`):
  - `ilinux-touchid`;
  - `touchid-activate`, which opens `/dev/sep-bio` once to start Touch ID and records whether it
    can enrol and match;
  - `touchid-evidence`, the checkpoints;
  - `ilinux-touchid-load.service`, which loads the driver at boot only while
    `/etc/ilinux/touchid-on` exists;
  - the activation unit and its udev rule;
  - drop-ins for fprintd, for the re-arm package's boot unit, and for the host-state repair (which
    then runs only while Touch ID is on, before the loader).
- **`/etc/modprobe.d/ilinux-touchid.conf`.** While Touch ID is off it holds
  `install apple_sep /bin/false`, so nothing can load the driver. Once on, it holds
  `options apple_sep xart_guard=1 xarm_trace=1`.
- **`/etc/aurora/touchid.conf`** gets `require_password_after_boot = no`. This system logs in
  without a password, so Touch ID works from the start.

### Turning it off and taking it out

- **`sudo ilinux-touchid off`.** From the next start the driver doesn't load and modprobe refuses
  it. The re-arm PAM line goes.
  - `--delete-prints` first deletes the fingerprints while the driver still runs.
  - Linux's key store and the driver's other files under `/var/lib` stay: deleting them strands
    what the SEP keeps for Linux.
  - The community has no safe way yet to take Linux's records back out of the gigalocker
    (aurora-silicon/aurora-xart#3). They stay, unused.
- **`sudo ilinux-touchid remove`** (after `off` and a restart) removes the packages and files. The
  modprobe block stays.
- **After 5 failed matches** Touch ID locks, also across restarts, as on macOS. Log in once on a
  text console (Ctrl+Alt+F3) with your password to re-arm it.
- **Don't run Omarchy's own fingerprint setup.** It would swap in another libfprint.

### Checked so far (offline)

- **`test_touchid.py`, 23 tests.** The real scripts run in a sandbox with fake system commands:
  - install, a tampered download, and refusals before anything changes (another driver build, no
    volume group from the boot stage, a packaged calibration, a waiting allowance);
  - the consent prompt, and declining it;
  - backup, both checkpoints, load, the factory-record lines and activation;
  - turning it off again after a failed activation or a write outside the gigalocker;
  - off and remove, an unexpected login stack, every activation state, and the evidence tool's
    PASS and STOP rules.
- **VM job 105** (`virtualization/jobs/105-j716c-touchid/`), on a copy of the kit v9 root with v10's
  kernel modules beside v9's:
  - signatures, one real package transaction, and every program resolving;
  - the host-state repair on synthetic stores: a whole one untouched, a short one set aside;
  - libfprint starting under the private OpenSSL 4 library, with the system OpenSSL unchanged;
  - units, drop-ins and the udev rule verifying;
  - modprobe refusing v10's driver while off and loading it with the guard once on;
  - the evidence tool under the root's own Python.

### Not covered yet

- Fingerprint at the lock screen (hyprlock) and for polkit. sudo here needs no password anyway.
- Suspend and resume with Touch ID on. The M5 Pro report includes one deep sleep.
- A newer kernel: the update refuses any `apple-sep.ko` other than the one checked here.
