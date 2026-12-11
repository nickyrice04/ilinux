# J716c Touch ID: how it works, what Linux would need, and whether to use it

Study of December 5, 2026, for the owner's question "is the fingerprint reader worth looking
into?". Offline and read-only. Nothing was sent to the Secure Enclave (SEP), no fingerprint or other
biometric data was read, nothing was downloaded, and nothing changed on macOS, the boot policy or
the installed Linux system. Apple binaries, symbols and strings stay private under
`build/touchid-study/`. This document records behaviour only, never code.

Evidence labels: **Confirmed**, **Likely**, **Hypothesis**, **Unknown**.

## Update later on December 5: the owner's decision, and corrections

- **Decision.** The owner wants the sensor working under Linux with Linux's own fingerprints,
  which is the case analysed below. They chose to build it, with guard rails. The update is
  `native/boot/26b131-touchid-update.md` (kit in `tools/usb1-omarchy/ssd/touchid/`). The risk in
  section 6 still holds and is stated on the Mac before anything changes.
- **Correction (section 2).** The SEP node being disabled in the tree is not a separate guard. The
  community driver switches the SEP node and its DART to `okay` itself, through a device-tree
  changeset, when the module loads (`drivers/soc/apple/dt.rs`). Every community board tree
  ships them disabled, including the J714s and J616s trees where Touch ID works. Today only "no
  module aliases, and nothing loads it" keeps the driver off. The kit adds a modprobe block for
  as long as Touch ID is off.
- **New evidence (section 5).** Omarchy Mac reports enrol, restart, restore and match on the 14-inch
  M5 Pro (J714s, also T6050), with this exact kernel and guard level 1
  ([omacom/omarchy-mac-pkgs#255](https://github.com/omacom/omarchy-mac-pkgs/pull/255), open).
  The project ships Touch ID for the 16-inch M4 Pro and M4 Max.
- **Stronger evidence (section 6).** The community's own manual states what section 6 marked as a
  hypothesis: if the shared state were ever written wrongly, a FileVault-on macOS may not start
  and needs a DFU restore, which erases the Mac; with FileVault off, macOS resets its keychain and
  Touch ID fingerprints. We have not observed it.

## Update, December 6: the procedure

The owner asked for Touch ID to feel confident, with the risk managed. The procedure is in
`native/boot/26b131-touchid-update.md`:
- the exact write rules at guard level 1;
- the per-step write counts the community measured;
- read-only checkpoints that count the SEP's shared writes on this Mac;
- controls on macOS beforehand (Time Machine, the FileVault recovery key, a DFU rehearsal with
  the M1);
- staged checkpoints with stop rules.

What the community trackers added on December 6:
- **One macOS check.** An M3 Max with FileVault on came through three rounds of macOS and Linux:
  same fingerprints, Touch ID unlock and keychain all fine (omacom/linux-aurora#396).
- **Failures, all on the Linux side and fail-closed:** omacom/linux-aurora#396 and #209, and
  aurora-silicon/linux#1190.
- **No report of macOS damage.**
- **The M5 Pro evidence** is one tester and one cycle, with no macOS check.

The procedure recommends the next sitting, as its last item, once the standalone boot works and
the controls pass.

## Answer

**Leave Touch ID off on the J716c.**

- The fingerprint sensor talks only to the SEP, and macOS shares that SEP.
- Linux can't use macOS's enrolled fingerprints. A Linux enrolment needs its own Linux keybag in the
  same SEP.
- Creating that keybag, and every later fingerprint match, makes the SEP rewrite storage records
  that macOS also reads. The community kernel's own measurements and driver messages say so.
  - The measurements come from M1 Pro, M2 Pro and M4 Pro Macs. The M5 is untested.
  - The installed driver states the match-time save as a general rule. The community's M5 profile
    reuses the M4 Pro's SEP settings.
- The community's safeguard can refuse those writes, but then Touch ID stops working.
- A backup doesn't undo the writes, because the SEP's anti-replay counters have already moved on.

The brief's rule applies: a path that risks macOS's security state means leaving Touch ID off.

The convenience gap (unlocking and sudo) can be closed without the SEP: a FIDO2 security key with
`pam_u2f`, or a USB fingerprint reader that libfprint supports (section 7).

**Correction to the brief and to the component CSV:**

- The installed kernel already contains a complete Touch ID driver (section 2). It stays inert only
  because the device tree disables the SEP and nothing loads the module.
- B-014's "Linux has no SEP interface" is also out of date for the community (Aura) kernel.

## 1. Scope and method

**macOS 26.6.2 (25G83), this Mac.**

- **Kernel drivers:** eight members derived from the boot kernel collection decompressed for earlier
  authorised driver passes (same Darwin build string as the running kernel):
  - `AppleSEPManager`
  - `AppleBiometricSensor`
  - `AppleMesaSEPDriver`
  - `IOBiometricFamily`
  - `AppleBiometricServices`
  - `ExclaveSEPManagerProxy`
  - `AppleCredentialManager`
  - `AppleSEPKeyStore`
- **How they were derived:** with the project's `derive_member.py`, its allowlist extended at run
  time only.
- **How they were read:** symbols and strings were enough. No function needed decompiling.
- **Also read:**
  - `/usr/libexec/biometrickitd` (strings) and its launchd job;
  - the live driver map and sanitized device tree already in `hardware/adt/`;
  - the header of the J716c SEP firmware image, only to see whether it is encrypted.

**Community and installed system.**

- The installed kernel package `linux-aurora-7.3.0.aurora1-51` (kernel `7.3.0-1-51-ARCH`). Its
  `apple-sep.ko` was read for strings and `.modinfo`.
- The installed v9.1 device tree: node names, `status` and property names only.
- The aurora-silicon/linux source snapshot [`dc8f6f7`](https://github.com/aurora-silicon/linux/tree/dc8f6f77934b471a13c91e7780e2d91ebc904b3d)
  (November). It was already under `build/` from job 095.

**Not done, by design.**

- No `bioutil` or similar.
- No listing of catacomb or keybag files.
- No query of biometric state.
- No read of the iBoot System Container (iSC).
- No message to the SEP.
- No download.

## 2. What the installed Linux kernel has

| Item | Finding | Label |
|---|---|---|
| Module | `apple-sep.ko`, 1,390,161 bytes, in the v8 and v9 roots | Confirmed |
| Config | `CONFIG_APPLE_SEP=m`; FV (FileVault) and HDCP interfaces `=y`; key research off | Confirmed |
| Contents | Far more than file keys and HDCP (see the list below) | Confirmed (strings, parameters) |
| Platforms | Profiles from T8103 to T8142. One is named "T6050/J714s, K116s, J716c" | Confirmed |
| Drivers inside | The SEP platform driver (`apple,sep`) and the Mesa SPI sensor driver (`apple,mesa-fingerprint`). `spi-apple.ko` also names the sensor node, next to its chip-select timing code | Confirmed; Likely (purpose of the `spi-apple` match) |
| Autoload | `.modinfo` has no `alias` entries, so udev never loads it. Only an explicit `modprobe` can | Confirmed |
| SEP node | `sep@502600000` (`apple,t6050-sep`) is `disabled` in the installed v9.1 tree and in the package's own tree. The driver enables it itself when loaded | Confirmed |
| SEP IOMMU | `iommu@500b80000` (the SEP's DART) is `disabled`, enabled the same way | Confirmed |
| SEP mailbox | `mailbox@502608000` is enabled but has no client. The mailbox driver requests its interrupts without enabling them until a client starts a channel | Confirmed (node); Likely (driver, November source) |
| Sensor node | `spi@505108000` is enabled. Its child `fingerprint@0` (8 MHz) is enabled and names `apple/mesacal-j716c.bin` and `apple/msrk-j716c.bin` | Confirmed |
| Userspace | No fprintd, libfprint, `pam_fprintd`, `pam_u2f`, or community `aurora-sep`/`aurora-touchid` packages. Omarchy's `omarchy-setup-security-fingerprint` script is present; it installs fprintd only on demand | Confirmed (v9 root listing) |

What the module's strings and parameters cover:

- **Touch ID** through `/dev/sep-bio`:
  - sensor bring-up with a nonce-authenticated session;
  - enrolment and verification;
  - a lockout file.
- **A key-store client:**
  - a Linux identity keybag;
  - a machine reference key;
  - trusted keys and a FileVault API.
- **An xART service** that writes the SEP's shared "gigalocker" file on the internal SSD, behind an
  "xART guard".
- **Endpoints handled:** `sbio`, `scrd`, `sks` and the xART pair.

So "Off by design" holds in two ways:

1. The module can't autoload.
2. No userspace asks for it.

The disabled SEP and DART nodes are not a third guard. When the module loads, it switches both to
`okay` itself through a device-tree changeset, then binds (Confirmed: the community's `dt.rs`).
Anyone who ran `modprobe apple_sep` by hand would start it. (An earlier version of this study said
otherwise; corrected later the same day.)

Two thin spots:

- **The tree builder doesn't check the SEP.** The v8-and-later builders in
  `tools/usb1-omarchy/desktop_dt.py` (`transform_v8` onward) inherit the SEP's status from the
  pinned community tree. Only the older RAM-root transform asserts that `apple,t6050-sep` stays
  disabled. A new community tree changes the pinned SHA-256 and needs a code change, so it would be
  noticed, but an explicit assertion costs little.
- **No modprobe rule blocks `apple_sep`.**

## 3. How Touch ID works on this Mac

### 3.1 Components

| Layer | macOS component | Role |
|---|---|---|
| Sensor | Mesa-family sensor in the power button. ADT `biosensor,mesa` under `spi2` (`AppleSPIMCController`) | Capture, finger detect. It holds a key shared with this Mac's SEP |
| Sensor driver | `AppleSandDollar` (live class here), a subclass of `AppleMesa`, in `com.apple.driver.AppleBiometricSensor` | SPI transport and the sensor state machine. It relays encrypted commands, parameters and frames that it can't read |
| Biometric bridge | `com.apple.driver.AppleMesaSEPDriver` | Talks to the SEP's `sbio` endpoint. Moves captures into SEP-visible shared memory and runs the enrol, match and finger-detect states (details below) |
| Biometric service | `com.apple.iokit.IOBiometricFamily` (`IOSEPBiometricService`) | Per-user context and lock state, match and token expiry timers, passcode re-entry timer, lockout. It follows the key store's lock state |
| Daemon | `AppleBiometricServices` (its appearance launches `biometrickitd` through launchd IOKit matching), then `/usr/libexec/biometrickitd` (root) | Loads calibration and the root key, keeps each user's catacomb file, serves BiometricKit and LocalAuthentication |
| SEP mailbox | `com.apple.driver.AppleSEPManager` on `AppleASCWrapV6SEP` (`/arm-io/sep`) | Endpoint discovery, tagged messages, out-of-line buffers, nonces and epochs, pairing, and the xART store |
| Keys, policy | `AppleSEPKeyStore` (endpoint `sks`), `AppleCredentialManager` | Keybags, and the policy that turns a match into an authorization |
| Exclaves | `ExclaveSEPManagerProxy` on `/arm-io/esm` (`iop,exclave-sep-manager`) | A second SEP mailbox for exclave clients. XNU only forwards its interrupts, buffer maps and power |
| sepOS | `sep-firmware.j716c.RELEASE.im4p`, type `sepi` | Encrypted: the image carries a key bag. The matcher and storage logic can't be read statically |

The bridge's work in detail:

- sensor provisioning;
- delivering the calibration and root key to the SEP;
- relaying catacomb saves and loads;
- lockouts and unlock tokens;
- the Magic Keyboard with Touch ID path.

Component names, matches and classes are Confirmed (symbols, live driver map, launchd job, image
header). The role descriptions are Likely: they come from symbol and string names, not from reading
code.

None of the Touch ID drivers references exclaves on 26.6.2. Touch ID here goes through XNU's
`AppleSEPManager` mailbox, the same mailbox a Linux driver would use (Confirmed for 26.6.2).

### 3.2 Sensor link and pairing

- **The AP never sees readable fingerprint data.** The AP (the main processor) relays two things:
  commands the SEP has encrypted for the sensor, and encrypted capture frames going back to the SEP.
  - `AppleMesa` keeps a sensor key in two halves that are written and then locked into the sensor.
  - It also has a Diffie-Hellman session key exchange, and a re-pairing exchange.
  - This matches the pairing described in B-014 and Apple's Platform Security guide: a key shared at
    the factory by the sensor and its SEP protects each session.
  - Symbols Confirmed; interpretation Likely.
- **The M4/M5 sensor needs a signed root key.** It is served only after the SEP holds that key
  ("MSRk"). Evidence:
  - the generation is driver `AppleSandDollar`; the community calls it sensor id `0x3356`, with a
    "nonce session";
  - `AppleMesaSEPDriver` provisions the sensor with a root key of 32 or 40 bytes and passes the
    MSRk data to the SEP;
  - the community's T6040 and T6050 profiles require the nonce session and the signed root key
    before capture.
  - Confirmed; Likely for J716c specifically.
- **A replacement sensor needs Apple's re-pairing.** `AppleMesa` and `AppleMesaSEPDriver` carry
  re-provisioning and production-mode steps for this. Likely.

### 3.3 Per-unit calibration

- **Sources.** `biometrickitd` loads a per-unit calibration and hands it to the SEP. Its function
  names give these sources:
  - sealed factory data read through the `AMFDR` sealing map;
  - the sensor's EEPROM;
  - SysCfg;
  - a root-only override file.

  It loads the root key from the factory data too. Confirmed (strings); the order is Likely.
- **The SEP checks it.** The calibration's signature must verify, and its serial number must match
  the sensor's. The Mac's serial number goes to `sbio` for that check
  (`AppleMesaSEPDriver::sendDeviceSerialNumberToSbio`). Confirmed.
- **Where the bytes live.** The factory records sit on the Hardware volume of the iBoot System
  Container. The community's `aurora-touchid-setup` rebuilds the two files Linux needs from those
  records. Each file is sealed by a manifest that names the Mac's chip, ECID and serial number.
  Confirmed in their tool; not read here.
- **For iLinux:** `apple/mesacal-j716c.bin` and `apple/msrk-j716c.bin` would carry identifiers the
  workspace rules forbid. Like the private device tree, they could only ever be made on the Mac and
  never committed.
- **Since v10's kernel (December 11):** the driver (`7.3.0.aurora1-58`) reads and rebuilds these
  records itself, in memory, when no file is installed, so no file is made at all
  (`native/boot/26b131-touchid-update.md`, section 1.5).

### 3.4 The mailbox and the biometric endpoint

- **Message format.** Messages are 64 bits: endpoint, tag, opcode and parameter (8 bits each), then
  32 bits of data.
  - Fixed endpoints handle boot, shared memory and discovery. Endpoint 0 is control.
  - Large payloads go through out-of-line (OOL) buffers in shared memory, sized per endpoint at
    discovery.
  - Replies are matched by tag.
  - Confirmed: Asahi and community sources. `AppleSEPManager`'s discovery, OOL range and
    tag/opcode/endpoint messages agree.
- **Start-up on M4/M5.** The boot firmware starts sepOS before the OS (a "warm" SEP). The OS
  registers its shared memory in one message, and the SEP then advertises its endpoints by
  four-letter name.
  - The community lists, on other Macs: `cntl sbio scrd sse hdcp xars sks xarm hibe pnon skdl stac`.
  - The T6050 list is Unknown: never observed under Linux here.
- **`sbio` commands**, grouped from `AppleMesaSEPDriver`'s command table. Names Confirmed; grouping
  ours. Most commands carry versioned request structures.
  - Session: protocol version, reset, sensor info, diagnostics and logging.
  - Capture: enrol mode, enrol continue, match mode, finger detect and background finger detect,
    capture buffers and images, cancel, button press, display and thermal state.
  - Provisioning and calibration:
    - provision and unprovision the sensor, provisioning state;
    - set, request and get-signed calibration, calibration status;
    - module and sensor serial numbers, a custom patch.
  - Templates:
    - load a catacomb;
    - prepare, complete and confirm a catacomb save;
    - catacomb id, hash and state;
    - remove a template or a user's data;
    - identity list and counts, template validity, serialised templates.
  - Policy:
    - key-store lock state, enabled-for-unlock;
    - drop the unlock token, force a lockout, save and load the lockout record;
    - "is xART available", protected configuration.

### 3.5 Enrolment

1. **The user's password is required.** `biometrickitd` asks for enrol mode for one user, and
   macOS asks for the password before adding a fingerprint. Requests that extend an enrolment or
   clear a lockout carry an authentication token, which the driver accepts only at 16 bytes or not
   at all. The token check is Confirmed; that it comes from the password is Likely.
2. **The SEP drives the capture.** It runs the sensor through finger detect and capture. Encrypted
   frames travel sensor, SPI, shared memory, SEP.
3. **The templates leave the SEP only sealed.** The SEP builds the template and saves the user's
   templates as a *catacomb*: an encrypted blob it hands out in a prepare, complete, confirm
   sequence.
   - `biometrickitd` keeps it as a file (a `Library/Catacomb` path; not opened here).
   - The SEP keeps the catacomb's id and hash, so a stale copy is refused.
   - Names Confirmed; the anti-replay role Likely.
4. **It is saved again when templates change**, for example when matches adapt them. Likely.

### 3.6 Matching

1. **Match mode takes flags:** match for unlock, match for a credential, match to extend the
   enrolment, and optionally a list of identities. Unlock matches need Touch ID enabled for unlock.
   Confirmed.
2. **A match becomes a bound credential.** The SEP issues a "biometry matched" credential. The
   credential manager ignores it unless:
   - its keybag UUID matches;
   - its catacomb UUID matches;
   - its template-database hash matches;
   - its timestamp is inside the secure window.

   Confirmed (`AppleCredentialManager`).
3. **A match also writes state.** It updates lockout state, may adapt templates, and saves that
   state through xART. Lockout records are saved and loaded through `sbio` (Confirmed on macOS). The
   installed community driver states that the SEP saves anti-replay state after every match and
   stops answering if that save is refused (Confirmed, module strings).
4. **The SEP keeps several lockouts:**
   - before the first unlock after boot;
   - password lockout;
   - biometry lockout after failed attempts;
   - identification lockout;
   - a passcode re-entry timer.

   Names Confirmed; Apple's guide gives the counts.

### 3.7 Where the state lives

| State | Where | Written by |
|---|---|---|
| Templates (catacomb), sealed | `biometrickitd`'s catacomb file, on each macOS install's own data volume (Likely) | `biometrickitd`, from SEP output |
| Keybags | Wrapped blobs kept by each OS install, opened only inside the SEP (Likely) | That OS and the SEP |
| Anti-replay records (xART) | One "gigalocker" file (`.gl`, 6 MiB on the Macs the community inspected) in the xART volume of the iBoot System Container, shared by every OS on the Mac. Records carry a type and an OS UUID: two shared root records, then per-OS session records | The SEP decides, and the running OS does the I/O. On macOS that is `AppleSEPManager` through an APFS raw device; on Linux, the community driver's raw block writes |
| Calibration, root key | Hardware volume of the iBoot System Container, as sealed factory records | Factory, or Apple repair |

When `AppleSEPManager` reads the store, it also:

- wipes records that fail their CRC;
- wipes records that carry an OS UUID where none belongs;
- sorts out duplicates.

A torn or malformed record from another OS could therefore be wiped at the next macOS boot. Strings
Confirmed; timing Likely.

### 3.8 What the SEP enforces about which OS may use it

**It doesn't refuse a non-Apple OS.** Community notes report Linux enrolment or matching on:

- an M1 Pro;
- M2 and M2 Pro keybag creation;
- an M4 MacBook Air on 26.6.2 firmware;
- an M4 Pro, matching across reboots;
- the A18 Pro MacBook Neo.

**What it enforces is binding:**

- **OS identity.** Storage records belong to an OS UUID.
  - macOS gives its volume group's UUID.
  - The community driver gives the boot loader's `/chosen/apfs-preboot-uuid`.
  - For iLinux that is the volume group Linux boots under: iLinux Boot Lab, itself a full macOS
    27.2.1 install. Linux would share that macOS's namespace.
  - Likely; not observed under Linux.
- **Keybags and credentials.** A match counts only for the keybag and catacomb it was made under.
  Linux can't use macOS's fingerprints, and macOS doesn't accept a Linux match. Confirmed (credential
  checks above).
- **Boot policy.** A keybag created under one boot policy unlocks under that policy. After a policy
  change, such as a new Stage 1 or a new kernel collection hash, the first unlock makes the SEP
  rewrite an existing session record. The community saw this on an M4 Pro on October 28. Confirmed
  there; mechanism Likely.
- **Anti-replay.** Saved state is protected by SEP counters. Writing back an old gigalocker copy
  doesn't roll them back, and the SEP may refuse it. Community; Likely.

## 4. What Linux would need

1. **A SEP driver.**
   - Warm attach on T6050: register shared memory with the running sepOS through the ASC mailbox,
     and program the SEP DART window at the BIT(40) alias.
   - Then endpoint discovery and the control endpoint.
2. **An xART service.** It answers the SEP's storage reads and writes. It finds the gigalocker's
   extent inside the iSC's APFS volume and does raw block I/O on the internal SSD. The SSD controller
   has been on since v9.
3. **A key-store client (`sks`)** that creates, loads and unlocks a Linux identity keybag.
4. **Biometrics (`sbio`), plus `scrd` for the credential and unlock policy:**
   - sensor registration with the nonce session and root key, and calibration load;
   - enrol and verify, catacomb save and load, lockouts;
   - a device for userspace (`/dev/sep-bio` in the community driver).
5. **A sensor transport:** the Mesa SPI driver, with chip-select timing.
6. **The per-unit calibration and root-key files**, made on the Mac from the factory records.
7. **Userspace:** fprintd with a libfprint driver for the SEP device (a community fork), then
   `pam_fprintd` for sudo, login and hyprlock, and sleep integration.
8. **Host files on Linux's root:**
   - the identity-keybag record and the reference key;
   - the list of xART records Linux created;
   - a lockout file and rollback copies.

The community already has every piece (sections 2 and 5). Writing our own would rebuild the same
pieces and meet the same SEP behaviour. The shared-record writes come from the SEP's design, not
from the community's code (Likely).

## 5. What the community has (workspace files only)

- **Where it lives:**
  - [aurora-silicon/linux `dc8f6f7`](https://github.com/aurora-silicon/linux/tree/dc8f6f77934b471a13c91e7780e2d91ebc904b3d/drivers/soc/apple)
    (November);
  - the installed `linux-aurora` 7.3.0.aurora1-51 (December 2).

  Both carry the SEP driver, Touch ID, the key store and the xART service. User tools:
  [`tools/aurora-sep`](https://github.com/aurora-silicon/linux/tree/dc8f6f77934b471a13c91e7780e2d91ebc904b3d/tools/aurora-sep),
  with a libfprint fork published separately.
- **T6050 profile** ([`profile.rs`](https://github.com/aurora-silicon/linux/blob/dc8f6f77934b471a13c91e7780e2d91ebc904b3d/drivers/soc/apple/profile.rs)):
  - modelled from an M5 Pro (J714s) firmware table, macOS 27.0 (26A428);
  - warm attach, `iop-sep,ascwrap-v6`, DART aperture at the BIT(40) alias;
  - sensor `0x3356` on spi2 at 8 MHz;
  - nonce session, and guard level 1 inherited from T6040.

  The December module adds K116s and J716c to the profile's name. We hold no T6050 hardware result,
  and the community's own J716c tree keeps the SEP disabled. Files Confirmed; T6050 hardware status
  Unknown.
- **Their own safety notes**
  ([`XART-SAFETY.md`](https://github.com/aurora-silicon/linux/blob/dc8f6f77934b471a13c91e7780e2d91ebc904b3d/tools/aurora-sep/XART-SAFETY.md),
  [sysfs ABI](https://github.com/aurora-silicon/linux/blob/dc8f6f77934b471a13c91e7780e2d91ebc904b3d/Documentation/ABI/testing/sysfs-driver-apple-sep))
  say:
  - the gigalocker is shared by every OS, and no record says which OS wrote it;
  - creating Linux's keybag rewrites a shared record that predates Linux;
  - matches rewrite existing records and the shared roots;
  - after Linux creates its keybag on an M1 Pro-class (T600x) Mac, treat macOS Touch ID as
    unverified until macOS Touch ID unlock and keychain access have been checked;
  - their APFS checks don't prove that their locking and write ordering match macOS's.
- **The CSV's "Upstream on a 27.2 stub; per-unit data"** fits: the community J716c runtime boots on
  27.2.1 firmware, and Touch ID needs the two per-unit files.

## 6. The safety question

**Can Linux ask the SEP for a fingerprint match without touching macOS's enrolled fingerprints,
keybags or SEP storage? No.**

- **Fingerprints.** Linux can't use macOS's catacombs. They are bound to macOS's keybags and kept on
  macOS's volume, so a Linux match needs a Linux enrolment.
- **Keybags.** A Linux enrolment needs a Linux identity keybag, created inside the same SEP.
- **Storage.** The SEP writes shared records at every step that matters:

| Step | What the SEP writes (community measurements) | Records macOS uses? |
|---|---|---|
| Create Linux's keybag | Rewrites one session record that predates Linux, which the SEP reads at every attach under every OS. Seen on M1 Pro and M2 Pro. The M2 Air wrote nothing; M3 and M5 are untested. On the M1 Pro it also rewrote a shared root, and that record grew 71 bytes per keybag | **Yes.** A separate OS identity doesn't avoid it |
| Restore fingerprints at boot | Reads only (M1 Pro) | No |
| Each successful match | Rewrites two existing session records and both shared roots (M1 Pro). The installed driver refuses enrol and verify on a read-only store | **Yes.** The roots are shared by every OS |
| Boot policy change (new Stage 1) | Rewrites one existing session record at the first keybag unlock (M4 Pro) | Possibly: that record predates Linux |
| Delete a fingerprint | Needs a writable store | Yes |

- **The guard doesn't make it safe.**
  - Level 1 refuses Linux's writes to session records it didn't create, but lets root writes
    through.
  - Level 1 also has two narrow windows: keybag creation, and the first unlock after a boot-policy
    change. Between them they let one existing record be rewritten per boot, after saving its old
    value.
  - Level 2 refuses root writes too, and then matching fails.
  - Level 0, the guard off, is the documented fix wherever the guard blocks Touch ID.
- **The writes are raw block writes** to an APFS file that macOS's `AppleSEPManager` also writes.
- **Nothing undoes them.** Backups don't roll back the anti-replay counters.

**What would a Linux enrolment do to macOS's?**

- It would not overwrite macOS's catacomb files or open macOS's keybags. Linux has access to
  neither.
- It would add a Linux keybag and catacomb set inside the shared SEP, under the iLinux Boot Lab's OS
  identity, next to that macOS install's own records.
- It would rewrite shared SEP records that both Macintosh HD and the Lab read at every boot.
- For M1 Pro-class Macs the community advises treating macOS Touch ID and keychain access as
  unverified until they are rechecked in macOS. We would apply that advice here too.
- Whether Linux's identities count against the SEP's fingerprint limits for macOS users is
  Unknown.
- **Worst plausible case:** a refused, torn or mis-ordered write leaves a record that macOS wipes or
  the SEP rejects. Not observed by us. The community's manual states the cost: a FileVault-on macOS
  may not start and needs a DFU restore, which erases the Mac; with FileVault off, macOS resets its
  keychain and Touch ID fingerprints. This is why the community keeps rollback copies, which can't
  undo counters.

**Verdict:** every route to Linux Touch ID on this Mac makes the SEP change state that macOS shares.
Leave Touch ID off.

## 7. Recommendation and our own path

The owner decided later on December 5 to build Touch ID anyway (see the update at the top). The
recommendation below stands as the study's verdict. Its defence in depth is in the kit: a
modprobe block while Touch ID is off.

1. **Keep Touch ID and the SEP off.** Proposed CSV wording for row 20, for the session that owns the
   CSV:
   - status: "Off by design (driver present, inert)";
   - gap: "No fingerprint login: setup and every match make the shared SEP rewrite records macOS
     reads";
   - next step: "FIDO2 key or USB reader; keep the SEP off".

   Row 42 stays "Off by design". B-014's alternatives stand; its "Linux has no SEP interface" line
   needs the correction above.
2. **Close the gap without the SEP:**
   - **A FIDO2 security key with `pam_u2f`** (Arch `pam-u2f`): one touch for sudo, hyprlock and
     login, with the credentials kept on the key.
   - **A USB fingerprint reader that libfprint supports.** Match-on-chip readers keep their
     templates on the reader. Omarchy's `omarchy-setup-security-fingerprint` already sets up fprintd
     and PAM for one.
   - Both need USB-C data in the installed system, which the v9.1 update aims to restore.
3. **Defence in depth (proposed, not done):**
   - add `blacklist apple_sep` and `install apple_sep /bin/false` to
     `/etc/modprobe.d/ilinux-j716c.conf`;
   - make the tree builder assert that every `apple,t6050-sep` node stays disabled;
   - add a VM check that `modprobe apple_sep` is refused;
   - never install the community `aurora-sep`, `aurora-touchid` or `fprintd-aurora` packages on this
     Mac.
4. **When to revisit:** only if a T6050 storage ledger shows that Linux setup and matching rewrite
   no record that predates Linux and no shared root. The SEP's save-after-every-match design makes
   that unlikely.
   - A dedicated Linux volume group, with its own OS identity instead of the Lab's, would separate
     the session records but not the shared ones, so it doesn't change the verdict.

## 8. Steps that need the owner's approval

None of these was done.

| Step | What it needs |
|---|---|
| Accept "leave off", and the CSV and B-014 wording | The owner's decision. The doc edits and any commit belong to the session that owns those files |
| The defence-in-depth kit change | The owner's OK for the change, its VM test, and the line that applies it on the Mac |
| A FIDO2 key or a USB reader | The owner's choice of hardware. `pam-u2f`, or `fprintd` and `libfprint`, are downloads: filename, source and size first |
| Pursuing Touch ID anyway (not recommended) | Each step approved separately (list below) |

If the owner still wants Touch ID, these steps would each need approval:

1. Download the current community T6050 notes, with the files and sizes listed first.
2. Take a privileged, read-only image of the iBoot System Container from macOS (about 500 MB,
   private), as evidence only.
3. Build a kernel with a read-only store. The installed module has none outside its initrd key-store
   phase.
4. Explicitly accept that the SEP will rewrite shared records.
5. Afterwards, check Touch ID and the keychain on Macintosh HD and on the Lab.

## Evidence index

Private, under `build/touchid-study/` (ignored by Git):

- `members/`: the eight kernel-collection members, with their symbol lists and `provenance.json`.
  Derived by `scripts/derive_touchid.py` through `reverse-engineering/rea-lab/derive_member.py`.
- `kmod/`: `apple-sep.ko`, extracted alone from the `linux-aurora-7.3.0.aurora1-51` package.
- `scripts/dt_sep.py`, `scripts/dt_fp.py`: device-tree readers. They print property names, plus the
  two firmware file names.

| Claim | Binary or file | Pointer |
|---|---|---|
| Sensor driver and key operations | `AppleBiometricSensor` | `AppleMesa`, `AppleSandDollar` methods (session and re-pairing key exchange, half-key write/lock, encrypted commands) |
| `sbio` command set, catacomb save | `AppleMesaSEPDriver` | command-name table; `prepareSerialisedTemplates`; catacomb prepare/complete/confirm structures |
| Root key, calibration checks | `AppleMesaSEPDriver` | `provisionSensorWithRootKey`, `setMSRkData`, `setCalibrationData`, `sendDeviceSerialNumberToSbio` |
| Lockout, timers, key-store state | `IOBiometricFamily` | `IOBiometricService::checkPasscodeInputTimer`, `forceBioLockout`; `IOSEPBiometricService::sksLockStateChangeHandler` |
| Credential binding | `AppleCredentialManager` | biometry-matched credential checks (keybag UUID, catacomb UUID, database hash, time window) |
| Mailbox, xART store | `AppleSEPManager` | `AppleSEPDiscovery`, `AppleSEPXART`, gigalocker record handling, APFS raw-device path |
| Exclave mailbox | `ExclaveSEPManagerProxy` | interrupt, OOL-buffer and power forwarding only |
| Calibration sources, catacomb file | `/usr/libexec/biometrickitd` | FDR, EEPROM and SysCfg loaders; MSRk loader; `Library/Catacomb` |
| Live drivers | `hardware/adt/driver-map.tsv` | `spi2` (`AppleSandDollar`), `sep` (`AppleSEPManager`), `esm` (`ExclaveSEPManagerProxy`) |
| sepOS encrypted | J716c `sepi` image header | key-bag field present |
| Installed kernel and tree | `apple-sep.ko`, `build/update-v9.1/` tree, v9 root listing | `.modinfo`, node status (section 2) |
