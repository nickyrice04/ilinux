# J716c camera, USB and onboard device readiness

`readiness.py` is a privacy-preserving readiness check. It uses only driver
and public metadata: sysfs attributes, device-tree compatible and status
strings, an allowlist of three udev keys (`ID_V4L_CAPABILITIES`,
`ID_V4L_PRODUCT`, `ID_V4L_VERSION`), symlink targets and firmware file names.
It never opens a device node, a camera stream or a microphone, and never reads
user files. It records no serial numbers, MAC or Bluetooth addresses, USB
vendor/product IDs, UUIDs or network names.

    python3 -I -B devices/readiness.py [check] [--root FIXTURE] [--json OUT]
    python3 -I -B devices/readiness.py baseline --out FILE [--root FIXTURE] [--force]
    python3 -I -B devices/readiness.py drift --baseline FILE [--root FIXTURE] [--json OUT]

Stable interface (0.1.0). Every JSON document has a `schema` field:
`device-readiness/1` (check), `device-readiness-baseline/1` or
`device-readiness-drift/1`. The plain `readiness.py --root X` form still means
`check`.

| Command | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| check | ready | issues | not Apple silicon | |
| baseline | written | | not Apple silicon or unusable input | refused: file exists (use `--force`) |
| drift | no drift | drift | baseline unreadable, wrong schema, or not Apple | |

## This laptop, live (read-only, 2026-12-21)

Check verdict: **ready**, no issues (`evidence/devices/readiness-live-*.json`).

| Area | State |
|---|---|
| Built-in camera | `video0`, apple-isp (`apple,t6050-isp`), udev `:capture:`, product "MacBook Pro Camera", seat/uaccess tags, `/dev/v4l/by-path/platform-580000000.isp-video-index0` |
| Camera calibration | `isp_2224_01XX.dat` present: the IMX958 setfile the driver picks on non-M5-Pro boards. The file has **no package owner**, and `aurora-firmware` is not installed |
| Codec engines | video10-16: ProRes enc/dec, 2x JPEG, AVE encoder, 2x scaler/CSC. udev caps `:` (not capture). No AVD decoder node on build 58 |
| USB | 3 enabled dwc3 controllers bound to `dwc3-apple` (1 disabled in DT); 3 USB4 ACIO bound to `thunderbolt-apple-acio`; 4 Type-C ports on `sn201202x`; 0 USB buses with nothing attached (dwc3-apple creates xHCI on attach) |
| Onboard | Wi-Fi `apple_centauri_t6050`, Bluetooth `btcentauri_t6050`, sound `AppleJ716` (macaudio) and `AppleJ716HPAI` (AOP) |

Drift baseline: `evidence/devices/baseline-live-20261221T082756Z.json`. It
records kernel 7.3.0-1-58-ARCH, firmware 27.2 (system and OS), mBoot-20457.41.3,
m1n1 1.0.0b19/b20, the AVE text and data CRCs, sha256 of 24 device modules and
of the setfile, the driver bindings and the video node layout. A drift run
against it gives exit 0. A privacy lint found no hostname, machine-id, MAC,
UUID, serial, bootargs or KASLR seed.

## Raw and PipeWire camera policy on this laptop (verified)

The policy below was checked against sources first, then against read-only
live metadata. No device node was opened.

- **Raw V4L2.** Every video node, the camera and all seven engines, is
  `crw-rw---- root:video`. Each also carries a uaccess ACL entry for the
  active seat user, from systemd's `70-uaccess.rules`
  (`SUBSYSTEM=="video4linux", TAG+="uaccess"`). The user is not in `video`.
  `70-camera.rules` only imports hwdb data for USB cameras. So any host
  process of the seated user can open `/dev/video0` directly, with or without
  PipeWire or the portal.
- **PipeWire and WirePlumber.** The packaged defaults are in effect:
  pipewire 1.6.11 with `module-access` in legacy mode and `module-portal`, and
  WirePlumber 0.5.18. The overrides in `/etc/wireplumber`, `~/.config/pipewire`
  and `~/.config/wireplumber` are audio-only. A grep for v4l2, camera, video,
  access, portal and permission keys finds nothing.
  - WirePlumber's `find-portal-access.lua` gates only portal-managed clients
    that have a non-empty `pipewire.access.portal.app_id` and the `Camera`
    media role.
  - Camera nodes (`media.role=Camera`, `Video/Source`) are allowed only when
    the permission store's `devices/camera` entry is `yes` for that app.
  - Host clients, and portal clients with an empty app id or without the
    Camera role, are not gated.
  - The portal's camera dialog is served by xdg-desktop-portal-gtk: the
    `Access` backend under `hyprland;gtk`.
- **Chromium 153.** `WebRtcPipeWireCamera` is off by default
  (`capture_switches.cc`), so Chromium opens `/dev/video*` itself.
  - Its V4L2 enumerator lists a node only if it has `VIDEO_CAPTURE` and not
    `VIDEO_OUTPUT` (`video_capture_device_factory_v4l2.cc:207-211`). The M2M
    engines are therefore never offered as cameras. NV12 is supported.
  - With the feature on, it asks the camera portal and lists PipeWire nodes
    using libwebrtc's predicate (`pipewire_session.cc`): node.description,
    node.name, `media.role == "Camera"` and object.serial; media.class is not
    checked.
  - It falls back to V4L2 when the portal is missing, denied or lists no
    camera (`video_capture_device_factory_linux.cc`).
- **Omarchy.**
  - `omarchy-install-camera` turns on `WebRtcPipeWireCamera` automatically
    only on Snapdragon and IPU7 machines, and keeps Chromium's V4L2 capture
    elsewhere. That matches leaving the opt-in off by default here.
  - Its camera menu guard, `omarchy-hw-webcam`, reads udev's recorded
    `:capture:`. Run against the lab fixtures, it finds the J716c camera
    without opening any node, so it needs no change (tests below).

## Isolated camera integration lab (`pwlab/`, 297/297 checks)

    devices/pwlab/run_lab.sh [OUTDIR]

The lab runs the system's own PipeWire 1.6.11, WirePlumber 0.5.18 (packaged
scripts), dbus-daemon and xdg-permission-store inside bubblewrap. The only
video sources are two `videotestsrc` nodes: a synthetic camera and a synthetic
screen.

The sandbox contains:
- no real `/dev/video*`, `/dev/media*`, `/dev/snd` or `/dev/accel` node; it
  has only bwrap's null/zero/random/tty;
- no real `/sys` and no `/run/user`, so no session bus, PipeWire or portal
  socket can be reached;
- no home directory and no network;
- a fake hostname and machine-id;
- a private session bus with no service directories.

`/sys` and `/run/udev` are synthetic trees built by `mkroot.py` from the same
fixtures as `test_readiness.py`. `SYSTEMD_DEVICE_VERIFY_SYSFS=0` (systemd's
test knob) makes libudev accept them. `/dev/videoN` are empty regular files,
so a device PipeWire tries to create fails with "is no device". Raw daemon
logs stay in `work/pwlab`. `evidence/devices/pwlab-20261221T090022Z/` holds
only parsed results and filtered lines (297/297), and its privacy lint is
clean. The 0.1.0 bundle's lab gave 139/139, both from the source tree
(`evidence/devices/pwlab-20261221T081750Z/`) and from the installed copy
(`evidence/devices/pwlab-installed-copy/`).

Scenarios:
- live layout;
- renumbered minors;
- codecs before the camera;
- a codec mis-tagged `:capture:`;
- a USB webcam on video0;
- a missing ISP driver;
- an external USB capture device named "Apple ProRes Webcam";
- future engine nodes (JPEG decoder, AVE MCTF, AVD).

Each runs three times: with no rule, with the prefix rule
(`fixes/51-apple-m2m-not-cameras.conf`) and with the exact-name rule
(`m2m-rule/51-apple-m2m-exact.conf`). There is also one client-permission run
with the v4l2 monitor off.

`match_rules.c` adds two checks:
- it asks WirePlumber's own matcher about 27 names;
- it opens the merged WirePlumber configuration with and without the exact
  rule, printing section hashes only.

What the lab showed:

1. **The m2m rule works in the real daemon.** With
   `fixes/51-apple-m2m-not-cameras.conf`, WirePlumber logs
   "V4L2 device ... disabled" for exactly the seven engines in every layout,
   and never opens them. Without the rule it hands each engine to the SPA v4l2
   device, which opens it. `readiness.py`'s camera nodes are exactly the nodes
   the rule leaves enabled, in every scenario.
2. **One failed v4l2 device stalls WirePlumber 0.5.18 (new finding).** When a
   node passes PipeWire's `access()` check but its open or `VIDIOC_QUERYCAP`
   fails, the sequence is:
   1. `pw_core_export` fails;
   2. `wp_proxy_set_pw_proxy: assertion 'proxy' failed`;
   3. the async create-device hook never completes;
   4. no further v4l2 device is created, and the event dispatcher stops
      serving clients.

   A portal-managed client then gets no permissions at all, and stays blocked
   in every stalled run. libudev enumerates by syspath, and `580000000.isp`
   sorts after every engine. So on this laptop one engine whose open fails
   (missing firmware, EBUSY, power fault) would leave the camera out of
   PipeWire and the portal, and would hang Flatpak and portal clients. Direct
   V4L2 apps would be unaffected.

   With the rule on and no camera node (the ISP-missing scenario), nothing is
   opened, WirePlumber stays healthy and every portal check passes.
   - The rule therefore also removes this failure path for the engines.
   - This boot's WirePlumber journal has no v4l2 open errors, so the hazard is
     latent, not active.
   - A quick public search found no matching report; it is unconfirmed
     whether upstream knows it.
3. **Portal gating behaves as the source says.**
   - Native client: synthetic camera visible, and libwebrtc's predicate lists
     exactly one camera.
   - Sandboxed app with no store entry: camera hidden.
   - `SetPermission devices camera <app> ['yes']`: visible for that app only;
     another app id is still hidden.
   - Empty app id (host) or no Camera role: visible.
   - `['no']`: hidden again.

   In every case the screen source stays visible.
4. **The prefix rule over-matches; the exact rule does not.**
   - "external capture named Apple ProRes Webcam": the webcam is a USB
     uvcvideo device. PipeWire names it from `ID_MODEL_ENC`, and its syspath
     sorts between the scalers and ProRes.
     - With the prefix rule, WirePlumber logs "V4L2 device
       v4l2_device.platform-xhci-hcd.0.auto-usb-0_1_1.0 disabled": it hides
       the camera.
     - With the exact rule, the 5 engines ahead of it are disabled and
       WirePlumber creates the webcam.
   - "future engines": with the exact rule all 10 engine nodes are disabled,
     including `Apple JPEG decoder`, `Apple AVE MCTF` and `avd`. The prefix
     rule leaves `avd` enabled and WirePlumber opens it.
   - Across all eight scenarios, `readiness.py`'s camera nodes are exactly the
     nodes the exact rule keeps.
   - WirePlumber's own matcher (`wp_json_utils_match_rules_update_properties`,
     the function behind create-device.lua) agrees with the model on 27
     names. The exact rule disables only its 8 names, and none of the near
     misses: trailing space, case, suffixes, "Apple AVD", "AVD".
   - The merged configuration was opened three ways: A is the system drop-ins
     plus the user's 5 real drop-ins, bound read-only; B is A plus the rule;
     C is the system drop-ins plus the rule. The 9 other sections are
     identical in A and B, including `monitor.alsa.rules`,
     `monitor.bluez.rules` and `node.software-dsp.rules`. In B,
     `monitor.v4l2.rules` holds only the rule's own entries.

Lab limits:
- No working V4L2 device can exist without a char device, so camera device
  creation is verified up to the open.
- Portal clients are emulated with `pipewire.client.access=portal` (legacy
  `module-access`) and the two portal keys `camera.c` sets. On a desktop,
  `module-portal` marks the portal's own connection instead; WirePlumber sees
  the same `pipewire.access=portal` either way.

## Per-app opt-in: Chromium PipeWire camera (`optin/`, 13/13 tests)

    devices/optin/chromium_pipewire_camera.py status [--json]
    devices/optin/chromium_pipewire_camera.py enable  [--apply]
    devices/optin/chromium_pipewire_camera.py disable [--apply]

**When it is sound.** It does not widen access, because host Chromium can
already open `/dev/video0` (uaccess). With the m2m rule installed, a healthy
WirePlumber lists only the camera. Enable it when an app needs a
PipeWire-only camera, such as `aurora-camera-denoise` (not installed). Then
camera use also goes through the portal permission flow. Chromium falls back
to V4L2 on its own if the portal fails.

**Why a tool.** Arch's launcher reads `/etc/chromium-flags.conf`, then
`$XDG_CONFIG_HOME/chromium-flags.conf`, line by line with
`g_shell_parse_argv`. Chromium keeps only the last copy of a repeated switch
(`base/command_line.cc`, `InsertOrAssign`). The earlier advice here, "add
`--enable-features=WebRtcPipeWireCamera`", would therefore have silently
dropped Omarchy's own `--enable-features` list.

What `enable` does:
- It merges into the effective switch and never adds a duplicate.
- It is a dry run unless `--apply`; the shown diff hides values of other
  switches.
- It refuses rather than override when:
  - the feature is in `--disable-features`;
  - the effective switch lives in `/etc`;
  - the value is quoted in a way it cannot edit exactly;
  - the file is a symlink;
  - it runs as root.
- It keeps the original (mode 0600) under
  `$XDG_STATE_HOME/device-readiness/chromium-pipewire-camera/`.

What `disable` does:
- It restores the original byte for byte.
- If the file was edited since, it removes only what it added.
- It leaves a feature it did not add untouched.
- If `omarchy-refresh-chromium` replaced the file meanwhile, it reports
  nothing to undo and clears its record.

Live dry run (nothing written): the current file has two features on line 4,
and the plan appends `,WebRtcPipeWireCamera` to that line. Omarchy's launchers
add `--app`/`--incognito`, never `--enable-features`, so this file's switch is
the effective one.

## Other fixes (not installed; deployment is the coordinator's call)

0. **Exact-name m2m rule with a per-user tool**, `m2m-rule/`
   (`m2m-rule/README.md`). It supersedes item 1. It matches only the exact
   engine card names, including `avd`, which the AVD driver confirms. It
   leaves an external "Apple ProRes Webcam" visible.
   - `m2m_rule.py` does a read-only preflight, a no-overwrite install,
     verify, and undo. Undo removes the rule only if it is unchanged.
   - It guards the other audio drop-ins by hash and restarts nothing. The
     rule applies from the next WirePlumber start, normally the next login.
   - Tests 22/22, lab 297/297.
1. **WirePlumber m2m rule (prefix)**, `fixes/51-apple-m2m-not-cameras.conf`,
   as shipped in the published 0.1.0 bundle. Do not deploy it.
   - Its unanchored match `"~Apple (ProRes|JPEG|AVE|AVD|scaler).*"` also
     disables external devices whose names contain those words. The lab
     showed it disabling an "Apple ProRes Webcam".
   - Its AVD branch never matches: the AVD card name is `avd`.
   - It is keyed on product name, so it survives renumbering; see lab results
     1 and 2.
   - Install, per user:
     `install -Dm644 fixes/51-apple-m2m-not-cameras.conf ~/.config/wireplumber/wireplumber.conf.d/51-apple-m2m-not-cameras.conf`
     then `systemctl --user restart wireplumber`.
   - Roll back: remove that file and restart WirePlumber.

   Note that restarting WirePlumber briefly interrupts audio routing.
2. **Camera calibration is unmanaged.** `/lib/firmware/apple/isp_2224_01XX.dat`
   (and `tpmtfw-j716c.bin` and `centauri`) belong to no package. Aurora ships
   this path through `aurora-firmware`: `vendorfw/firmware.cpio` is unpacked
   to `/run/aurora-firmware` at boot, pinned by sha256 on signed boots.
   `readiness.py` flags a missing setfile as `camera_calibration_missing`, and
   `drift` reports a changed one.
3. A USB webcam attached at boot can take video0. This is correct; the
   built-in camera is still found (fixture case).

## Offline bundle `device-readiness-0.1.0` (separate from ane-devtools)

    sh devices/packaging/make_bundle.sh      # dist/device-readiness-0.1.0.tar.gz (+ .sha256), reproducible
    sh dist/device-readiness-0.1.0/install.sh [--apply]   # per user, ~/.local/lib/device-readiness
    sh ~/.local/lib/device-readiness/verify.sh
    sh ~/.local/lib/device-readiness/remove.sh [--apply]

The bundle provides `device-readiness`, `chromium-pipewire-camera`,
`device-readiness-lab` and `device-readiness-selftest`.

The scripts follow ane-devtools' rules:
- dry run by default;
- refuse root, a tampered bundle, a foreign directory or an odd prefix;
- create links only into the prefix;
- install no udev, PipeWire or WirePlumber configuration.

`remove.sh` refuses while a Chromium opt-in is still recorded, so the undo
tool is never deleted first.

`make_bundle.sh` now refuses to rebuild a tarball that already exists in
`dist/`, because the sources have moved on since 0.1.0 (exit 3). Bump `V`
for a new bundle.

`test_bundle.sh` passes 19/19 inside `tools/sandbox.sh` with a throwaway
HOME and XDG dirs (`evidence/devices/device-bundle-test.log`). It runs the
installed selftests (readiness 13/13, drift 12/12, opt-in 13/13) and an
opt-in round trip. The ane-devtools bundle is unchanged.

## Tests (all offline, synthetic trees only)

- `m2m-rule/test_m2m_rule.py`, 22/22 (`evidence/devices/m2m-rule-tests.log`);
  see `m2m-rule/README.md`.

- `test_readiness.py`, 13/13 (`evidence/devices/fixture-tests.log`). Cases:
  - renumbered minors;
  - codecs before the camera;
  - ISP driver missing;
  - udev database missing;
  - a codec tagged `:capture:`;
  - setfile missing or in a custom `firmware_class.path`;
  - a USB webcam on video0;
  - unbound dwc3;
  - a host partner without a bus;
  - a non-Apple tree;
  - the `/dev` guard.

  A planted serial, MAC and vendor ID never reach the output.
- `test_drift.py`, 12/12 (`evidence/devices/drift-tests.log`). Cases:
  - a firmware 27.2 to 27.3 update;
  - a kernel 58 to 71 update;
  - a rebuilt module;
  - a replaced setfile;
  - renumbering;
  - ISP gone;
  - overwrite refusal;
  - an unusable baseline;
  - a non-Apple tree;
  - legacy CLI equivalence.

  Planted `/chosen` UUIDs, bootargs, KASLR seed, speaker id and keyboard
  language never reach a baseline or drift report.
- `optin/test_optin.py`, 13/13 (`evidence/devices/optin-tests.log`). Cases:
  - Omarchy default round trip, byte-exact, mode kept;
  - no file;
  - two lines, last wins;
  - disabled by the user;
  - already set by the user;
  - edits after merge or append;
  - replaced by refresh;
  - symlink;
  - quoting;
  - `#` inside a token (g_shell semantics);
  - `/etc` holds the switch;
  - unbalanced-quote lines skipped.
- `pwlab/run_lab.sh`, 139/139, as above.
- `test_omarchy_webcam.sh`, 7/7 (`evidence/devices/omarchy-hw-webcam-test.log`).
  Omarchy's own guard (upstream copy, sandboxed, stub fallback) returns
  "camera present" from udev data alone in these layouts:
  - live;
  - renumbered;
  - codecs first;
  - mis-tagged codec;
  - USB webcam.

  Only with the ISP missing or no udev database does it fall back to
  `v4l2-ctl`, which opens every node.

## Sources reviewed (read-only, untrusted data under `upstream/`)

- **aurora-silicon/linux 072cb474:**
  - `drivers/media/platform/apple/apple-video-nr.h`;
  - `isp/isp-v4l2.c`: NV12/P010, single-planar capture;
  - `isp/isp-cam.c`: setfile table.
- **aurora-silicon/alarm-aurora a808e7ae:**
  - `docs/vendor-firmware.md`;
  - `packages/aurora-firmware`;
  - `packages/aurora-camera-denoise`.
- **PipeWire:**
  - `spa/plugins/v4l2/v4l2-udev.c`, `v4l2-utils.c`, `v4l2-device.c`,
    `v4l2-source.c`;
  - 1.6.11 `src/modules/module-access.c` and `module-portal.c`.
- **Installed WirePlumber 0.5.18 scripts:**
  - `monitors/v4l2/create-device.lua`;
  - `client/find-portal-access.lua`;
  - `wireplumber.conf`.
- **xdg-desktop-portal:** `camera.c` and `pipewire.c`.
- **Chromium main:**
  - `capture_switches.cc`;
  - `video_capture_device_factory_linux.cc` and `_v4l2.cc`;
  - `base/command_line.cc`.
- **libwebrtc:** `pipewire_session.cc`.
- **omacom/omarchy quattro (MIT):**
  - `config/chromium-flags.conf`;
  - `omarchy-launch-browser`, `omarchy-launch-webapp`;
  - `omarchy-refresh-chromium`, `omarchy-refresh-config`;
  - `omarchy-install-camera`, `omarchy-hw-webcam`.
- **systemd 262:** `70-uaccess.rules`, `70-camera.rules`, libudev's
  `SYSTEMD_DEVICE_VERIFY_SYSFS`.
- **Arch `chromium` launcher:** its help text.

## Limitations

The checker and the lab prove configuration, binding and policy, not image
capture: streaming was not allowed.

Not checked:
- holder state;
- the live PipeWire graph (no client was connected to the live daemon);
- USB data with a device attached.

The WirePlumber stall was reproduced only with lab files whose open fails; on
hardware the trigger is a node whose open or QUERYCAP fails. The board
setfile table covers J716c only.

`readiness.py` 0.1.0 lists the AVD driver as `apple-avd`. The platform driver
is `avd`, so a future AVD node would be classed "other", not "codec". It
would still not be a camera. The source is left as published.
