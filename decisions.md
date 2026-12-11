# Decisions Log

### M5 — Touch ID stages A and B ran; macOS re-approved its boot policies; a round trip next, December 11

- **Stage A** (Omarchy agent, logs `m5-efi-logs-20261211-161144`): the v10 kit installed its five
  packages with Touch ID off; both sensor records resolve to this Mac's factory records; checkpoint
  001 PASS. The speaker runbook's last steps also ran: volume keys "sound like mac at 100%", the
  microphone at −11.9 dBFS, the add-on microphone rule removed.
- **Stage B** (the owner ran `sudo ilinux-touchid on`; logs `m5-efi-logs-20261211-163318`): checkpoint
  003 PASS.
  - The driver attached and provisioned Linux's identity keybag.
  - The enclave wrote both shared roots, and rewrote one pre-existing kind-4 record inside the
    key-store creation window (old value saved).
  - One session delete, of no pre-existing record.
  - Nothing refused or failed; 3 blocks changed, all inside the gigalocker; no Linux record listed.
  - The sensor used this Mac's factory calibration and root key.
- **Then macOS:** the next start went to recovery, asked for an admin password, and re-signed the
  LocalPolicy of both volume groups (macOS: `img4`, `recovery.img4`; the Lab: those and `fuos.im4m`)
  at 16:23 EST. macOS then started normally. The owner's checkpoint-B checks all pass: Touch ID,
  the Passwords app, the fingerprint list, and FileVault On. As far as found, nobody has reported
  this re-approval before.
- **The round trip** (logs `m5-efi-logs-20261211-174533`, checkpoint 004 PASS): one Linux start with
  Touch ID on and no enrolment.
  - The enclave wrote nothing: no root write, no session write, no rewrite. The policy-change
    rewrite of #1190 didn't come.
  - Only the same unexplained delete as at stage B, of no pre-existing record.
  - The next macOS start went straight to the desktop, and no boot policy has been re-signed
    since 16:23. So the re-approval was a one-time effect of creating the key store.
- **Stage C and checkpoint D** (logs `m5-efi-logs-20261211-180905`, checkpoints 005 to 008 PASS):
  - one finger enrolled, 6 of 6 matches, and the fingerprint survived a restart (`restore restored`);
  - each match wrote 4 shared roots and no session records; enrolling wrote 5 shared roots; the
    plain starts wrote nothing;
  - the early delete at every start is of a record that doesn't exist: the guard refuses deleting
    any existing record it didn't create, and it refused nothing;
  - macOS afterwards: Touch ID, saved passwords, the fingerprint list and FileVault all fine, no
    recovery prompt, no boot policy re-signed.
- **Next:** one check after the macOS start (task in `native/boot/linux-agent-next.md`), then Touch ID
  at the lock screen and in admin dialogs.
- **Hardware inventory under v10:**
  - works: display, GPU, ProMotion, HDMI 4K60, USB-C displays, keyboard, trackpad, backlights, SSD,
    USB, Wi-Fi, Ethernet, camera, speakers, microphone, Touch ID;
  - doesn't work: hardware video decode (AVD firmware missing) and the light sensor (calibration
    missing);
  - off on purpose: sleep and the lid (our overlay turns every sleep action off until the staged
    plan in `native/power/j716c-suspend-plan.md` is done; its read-only check ran on December 7);
  - wired headphones passed on December 3 (v9), not yet rechecked on v10;
  - never tested: Bluetooth devices, SD cards, Thunderbolt devices.
- **New channel:** the owner can't paste between macOS and Linux. The macOS agent puts the Linux
  agent's next task in `native/boot/linux-agent-next.md` and pushes it; the Linux agent reads it
  when the owner says "check your next task", and answers through its EFI-partition notes.

### M5 — Speakers on for daily use; the Touch ID kit for v10; the software roadmap, December 11

Nothing new has run on the Mac since the parity sitting.
- **The speaker parity sitting** (Omarchy agent's notes, logs `m5-efi-logs-20261211-152152`):
  - `ladder --full` passed, a minute at −6 dBFS at full volume, with no amplifier fault, and
    `ilinux-speakers enable` is done: the speakers are on for daily use;
  - the owner: music "sounds great at 100%", and the microphone with the speakers worked well;
  - the restart (runbook step 11) and steps 12–17 are still to do at the next Linux start: the
    status after the start, unity on the protection input, the volume keys, the microphone, and
    removing the add-on microphone rule;
  - a faint buzz when a new sound starts (likely the amplifiers powering up at the lease);
  - a staged-tool bug: after `off`, `switchtest` can't restore the graph. Workaround
    `speakerguardd-provision graph-user --switch-test-wait 0` and a PipeWire restart.
- **The parity comparison** (`compare_parity.py` against Apple's chain): level within 0.2 dB on the
  woofers and 0.5 dB on the tweeters at every volume. Narrow bands miss the ±0.5 dB mark: about
  −2 dB around 2 kHz and 8 kHz on the tweeters, −0.6 dB from 500 Hz to 1.25 kHz on the woofers, and
  +1 to +1.6 dB at 25–32 Hz on loud input. Whether the plugin or our reconstruction of Apple's graph
  is off is open; Apple's own DSPGraph would settle it.
- **The Touch ID kit for v10** (`tools/usb1-omarchy/ssd/touchid/`, procedure section 1.5): v10's
  driver reads this Mac's Touch ID factory records itself from the iBoot System Container. The kit:
  - drops the community's calibration tool;
  - stops if a packaged calibration is installed, if the boot stage passed no volume group, or
    if a one-time xART allowance is waiting;
  - adds `aurora-sep-host-state` (repairs a short host-state store before its loader);
  - handles the new `refused` restore state;
  - is pinned to `7.3.0-1-58-ARCH`.

  Its 23 tests pass, and VM job 105 passed (run 9) with v10's driver and the five packages.
  Before the Touch ID sitting the owner still has the DFU rehearsal with the M1 (control C3).
- **The software roadmap** (`research/software-roadmap-2026-12-11.md`): local AI inference first,
  then Vulkan to Metal's level, gaming and macOS's efficiencies, with how and where for each.

### M5 — Speakers to macOS parity, and daily use: tools and runbook, December 11

Offline and VM work; nothing new has run on the Mac. The runbook is
`native/boot/26b131-speaker-parity-sitting.md`.
- **The speaker sitting (Omarchy agent's notes, logs `m5-efi-logs-20261211-141720`):**
  - the add-ons installed, and the Displays menu worked. The owner suggests merging it with
    Omarchy's "Monitors";
  - prepare, switchtest, arm, quiet and kill passed;
  - the ladder passed to −12 dBFS, but the owner muted the −12 step;
  - stage A played music at 30 % and 100 % with no rattle;
  - speakerguardd's own microphone (`sgv2.mic.j716`) took over after prepare and works: peaks −37
    and −9 dBFS;
  - the add-on's microphone graph recorded nothing ("2 of 2 PipeWire links failed to activate");
  - a second unlock after `off` and `revert` in the same boot failed (the sink did not return).
- **The scale:** speakerguardd's voicing sink takes the desktop's volume as macOS's scalar (cubic
  `capture.volumes`, `max = 1.0`): Linux 50 % is macOS 50 %. But Omarchy's volume keys and audio
  panel resolve a DSP sink down to the sink it feeds (`omarchy-audio-output-sink`), which with
  speakerguardd is the protect stage's input. So the keys would attenuate after the voicing.
- **New:**
  - `tools/usb1-omarchy/speaker/parity/`: `parity_signals.py` (shared, deterministic),
    `render_apple.py` (Apple's chain on macOS: done, private), `ilinux-speaker-parity` (the real
    plugin on the Mac, in an isolated PipeWire with a device-less WirePlumber) and
    `compare_parity.py` (third-octave bands and peaks, ±0.5 dB);
  - `tools/usb1-omarchy/speaker/ilinux-speakers` (`enable`, `disable`, `status`): daily use. It
    requires a log of `ladder --full` passing, provisioning, and no capped profile. It unmasks the
    ten units, enables the five boot units, and installs a `/usr/local/bin/omarchy-audio-output-sink`
    wrapper that stops at the voicing sink.
- **Tests:** offline, parity 5 (numpy) and speakers 7 (45 in the speaker folder); VM job 113 run 2
  passed 13 of 13 (every lane exact); VM job 114 run 3 passed 11 of 11 with the real systemctl on
  the kit root's units.
- **The sitting:** a fresh boot; prepare, switchtest, arm; the parity render; quiet, kill;
  `ladder --full` unmuted; music at 30–100 %; off; `enable` on the owner's go; restart; unity on
  the protect input, keys checked; the microphone; remove the add-on's microphone rule.
- **Still open:**
  - the add-on microphone's link failure, moot once speakerguardd's microphone runs at boot;
  - merging Displays with Monitors;
  - Touch ID: the DFU rehearsal, and the kit reworked for -58.

### M5 — Speaker sitting prepared for v10, December 11

Offline and VM work; nothing has run on the Mac. The runbook for the agent in Omarchy is
`native/boot/26b131-speaker-sitting-v10.md`.
- **The speaker path works on v10 unchanged:**
  - kernel -58's `snd-soc-macaudio` has -51's lease and unlock interface, plus a fix that restores
    volumes after sleep;
  - `snd-soc-tas2764` keeps its "Amp Fault Status" controls and hwmon temperatures, and `phram` is
    still a module;
  - Aura b20 still publishes `/chosen/asahi,speaker-id` and the `adt` phram node;
  - speakerguardd is unchanged, and its gate gives the J716c its own voicing stage.
- **New: `tools/usb1-omarchy/speaker/voicing/ilinux-speaker-voicing`** (`apply A`, `revert`,
  `status`). It applies stage A for one boot, as on December 5:
  - a read-only bind of a wrapped copy of speakerguardd's `gen.py` (pinned `2cc55800`): the vendor's
    file plus a wrapper through `make_voicing_profile.profile()`;
  - a scratch generation with speakerguardd's own self-check comes first; then `provision activate`;
  - any failure unbinds and regenerates the vendor's graph;
  - a graph it cannot cap fails the generator, so it fails closed.
- **Tests:** offline, 9 new and 10 profile tests. VM job 112 (`112-j716c-speaker-voicing-bind`) run 1
  passed 14 of 14 on the real generator: stage A exactly, the protect stage and the WirePlumber file
  unchanged, fail-closed, unbind.
- **Microphones:** speakerguardd builds its own J716 microphone graph (`sgv2-mic-j716`, Apple's
  processing on this Mac's tuning) once `prepare` provisions it. Its design disables the raw node
  the desktop add-on's graph attaches to, so there is one processed source either way. The runbook
  records which one is active.
- **The order in the sitting:**
  1. the desktop add-ons, Displays and microphone;
  2. the speakers' staged unlock: prepare (26 MB from Apple, with the owner's yes), switchtest, arm,
     quiet, kill, ladder;
  3. stage A, then listening with `ilinux-speaker-test on`;
  4. optionally the macOS A/B with an excerpt the owner chooses;
  5. off and revert.

### M5 — v10 is the default; desktop add-ons for displays and microphones, December 11

**The third trial (revision 3) passed, and the owner committed v10.** Details in
`native/boot/26b131-v10-catch-up-plan.md`, "The third trial".
- **Works:**
  - HDMI at 4K60;
  - USB-C displays on all three ports through an Anker hub, at 4K30;
  - USB storage on every port, and the camera.
- **Not working:**
  - no picture through the owner's Ethernet adapter;
  - the microphones near-silent;
  - speakers still locked (staged unlock not yet run on the SSD install);
  - Touch ID, whose kit is pinned to -51.
- **Owner:** displays only extended, with no mirroring or choice of side.

**Built, offline and in the VM; nothing installed on the Mac yet:**
- **`tools/usb1-omarchy/desktop/`:**
  - `ilinux-displays`, Omarchy menu Setup > Displays: extend right, left, above or below; mirror;
    external or built-in only; automatic. It works through one Lua file in Omarchy's toggle folder,
    and through Omarchy's own mirror and laptop-display toggles;
  - the J716 microphone graph, `mic-j716.json`: asahi-audio's J616 graph with the J714's limiter,
    and a WirePlumber software-DSP rule for `hw:AppleJ716HPAI,0`;
  - `install-desktop`: user-level, no sudo, `--undo`, and a pinned one-paste line.
- **`ilinux-sitting-check`:** reads v10's tree (`aurora/v10/t6050-j716c-j716s.dtb`, pin `e885adeb`),
  judges USB by role switches on -58, and expects SD and HDMI on v10.
- **Tests:**
  - offline: desktop 20, sitting-check 23;
  - VM job 111 (`111-j716c-mic-graph`) run 1 passed 8 of 8: the installer, the rule building the
    filter, the default source, the hidden raw device, and the gain (+26.83 dB measured and
    expected: +36.1 dB less the 0.343 default volume) and limiter (peak exactly 0.891 x 0.343).

**Next:**
- **Speakers:** the staged unlock under v10. The -58 driver keeps -51's lease interface.
- **Touch ID:** the DFU rehearsal, then the kit reworked for -58's `apple-sep`.

### M5 — v10 revision 3: why the second trial fell back to the boot framebuffer, December 11

Offline and VM work; nothing new has run on the Mac. See `native/boot/26b131-v10-catch-up-plan.md`,
"The second trial (revision 2)".
- **The second trial (Omarchy agent's notes, `check` log `20261211-170410-v10`):**
  - the owner: "screen seemed normal". `check` said BACK;
  - Aura refused the whole display hand-off (`/chosen/asahi,t6050-dcp-handoff = "refused"`), so
    the desktop ran on `simpledrm` after the display guard's 20 s;
  - CPUs, GPU, Wi-Fi, SD reader, v9's modules and the masked cleanup were fine.
- **Cause, confirmed in Aura b20's source:**
  - our tree takes Aura's prewired path (upstream's J716c layout);
  - that path refuses everything if the display subsystem's `iommus` lists the display DART of an
    engine the tree doesn't enable (`t6050_check_ext_scanout`). Revision 2 disabled the engines
    but left their DARTs in that list;
  - Aura's per-engine check (`dcp6_check_iommus`) also wants each engine's DARTs disabled.
- **USB was a false FAIL in `check`.** Kernel -58's `dwc3-apple` starts a USB host only when
  something is plugged in. Both trials had nothing plugged in, and three role switches were
  registered.
- **Revision 3:**
  - the tree leaves each external engine, its mailbox and both DARTs disabled, and the display
    subsystem lists only the internal stream, as upstream's J716s does;
  - `check` adds Display hand-off and External engines rows, and judges USB by role switches;
  - the saved state adds the hand-off result and DART and mailbox statuses.
- **Tests:** offline 34 (the prepare-line pin test waits for the new commit); VM job 108 run 6.

### M5 — v10 revision 2: why the trial was sluggish, and the fix, December 11

Offline and VM work; nothing has run on the Mac. See
`native/boot/26b131-v10-catch-up-plan.md`, "The first trial, December 11".
- **Repair v2 worked.** Its log says v9's 2,020 module files were restored and the cleanup service
  is masked. The owner: "Omarchy worked normally". No device tests were run in that start.
- **The cause of the sluggish v10 start is confirmed** from the trial's journal and Aura b20's
  source:
  - our v10 tree kept the four external display engines enabled, as upstream's J716c tree does;
  - Aura b20 hands over only engines the tree leaves disabled, as upstream's J716s and J714s
    trees do. It skips enabled ones;
  - so nobody enabled the HDMI PHY. The HDMI engine waited 10 s (`Failed to get dp-phy: -517`),
    and the display driver came up at 12.8 s;
  - the desktop had started at about 3 s on the boot framebuffer (`simpledrm`), without GPU
    acceleration.

  Not the cause: the CPUs (all 18 up), the GPU firmware, the Claude app.
- **Revision 2:**
  - **The tree:** the external engines are disabled, `j716s` only; the `j714s` variant is dropped.
  - **`prepare`:**
    - refuses while v9's modules are missing;
    - masks `linux-modules-cleanup.service`;
    - installs a display guard, so the display manager waits at most 20 s for `apple-drm`;
    - removes the first prepare's `j714s` files.
  - **`check`** gains rows for the CPUs, the GPU (render node on `apple,agx`), the display device
    the desktop runs on, v9's modules and the masked cleanup. A desktop on `simpledrm` says BACK.
- **Tests:**
  - 31 offline tests pass. The prepare-line test fails until the line is re-pinned to the new
    commit;
  - VM job 108 run 5 passes 71 checks with the final script.
- **The device tests the owner asked for** (USB-C displays per port, HDMI, speakers, microphone,
  camera) are now a table in the plan, run with `ilinux-sitting-check` after a commit. Touch ID
  is not in this sitting: its kit is pinned to v9's kernel, and the DFU rehearsal is still open.

### M5 — Repair v2: the modules were already deleted; the repair now brings v9's own, December 11

Offline and VM work. See `tools/usb1-omarchy/ssd/repair-modules/README.md`.
- **Owner:** the first repair start ran ("a successful response"), but the next start had the same
  faults.
- **Why: correcting the note below.** `.old` is **not** kept for 4 weeks. The service's tmpfiles
  line, `R! /usr/lib/modules/.old/* - - - 4w`, empties `.old` at every start: this systemd (v262)
  applies an `R` line's age only under `--clean`, and at boot tmpfiles runs `--remove --boot`. So:
  - the v9 start after the trial deleted v9's moved modules;
  - the next start deleted v10's;
  - the first repair found nothing to move back. It did mask the service.
- **Repair v2** carries v9's module folder itself: `/restore/7.3.0-1-51-ARCH`, the kit root image's
  folder (job 104, `a4aeeb4c…`), which is what the SSD install copied. Its Wi-Fi module matches the
  kit's pin. The repair:
  - copies it into place under a temporary name, then renames;
  - masks the service again;
  - writes a log to the EFI partition (`ilinux-logs/<UTC>-repair/`): what it did, the module
    folders, the last six starts' journals (the v10 trial among them) and the end of pacman's log,
    with IDs blanked.

  The image is 59 MB and deterministic (`89c5ec95…`). The macOS line also prints the trial marker
  before re-arming.
- **VM job 110 caught two faults** that the Mac would have hit:
  - unpacked on macOS's case-insensitive disk, the copy lost 4 modules whose names differ only in
    case (`xt_DSCP.ko` and `xt_dscp.ko`). The builder now reads the image's zstd stream;
  - the root's `journalctl` needs `/usr/lib/systemd/libsystemd-shared-262-1.so`.

  - the initramfs has no `umount`; the repair now uses the root's.

  The test now runs the repair inside the unpacked repair image, as on the Mac. Run 7 passed
  22 checks.
- **v10's modules** aren't restored: revision 2 unpacks them again, after masking the service.

### M5 — Why v9 broke after the v10 trial: Omarchy's module cleanup; a one-time repair start, December 11

Found offline; nothing ran on the Mac. See `tools/usb1-omarchy/ssd/repair-modules/README.md`.
- **Symptom (owner):** since the v10 trial, every v9 start is slow and reaches the desktop with no
  keyboard, trackpad or keyboard light, and no app opens.
- **The boot files are fine.** The owner's video `IMG_2835` shows the failing start loading v9's
  own device tree (`b138bbd6…`) and initramfs (`700e3870…`), with "aura-try: marker is spent".
- **The cause, confirmed in the kit v9 image:** `kernel-modules-hook` 0.1.7 enables
  `linux-modules-cleanup.service`. At every start it moves each `/usr/lib/modules/<release>` that is
  neither the running kernel's nor owned by pacman into `/usr/lib/modules/.old/`, which is kept for
  4 weeks. Pacman owns neither of our kernels: kit v9's `-51` folder came with the session copy,
  and v10's `-58` was unpacked by `prepare`.
  - The v10 trial start moved `-51` away.
  - The next v9 start ran with only its initramfs modules, and moved `-58` away.
- **The repair:** one v9 start whose initramfs, after mounting the root:
  - moves both folders back from `.old`;
  - masks the service and removes its `basic.target` link;
  - logs what it did.

  It uses the root's own `mv`, `ln` and `rm` through the root's loader and never stops the start.
  `repair-from-macos` stages it and arms it once through `aura-try`. The repair initramfs is v9's
  plus one line and `repair.sh` (`c450bff7…`, deterministic). VM job 110 tests it.
- **For v10:** `prepare` must mask the service before arming a trial, and `check` needs GPU and CPU
  rows. v10's own sluggish start is still unexplained. After the repair, `ilinux-boot-logs 5`
  reaches the trial start.

### M5 — First v10 trial: a sluggish start that crashed, then a slow v9 start; logs collector, December 11

- **The owner's account.**
  - The macOS staging line had not taken the first time. A read-only check said MISSING, and a
    re-run staged both builds.
  - In v9, the agent in the Claude app ran the prepare line, which worked: one trial armed, v9 the
    default.
  - The v10 trial start was "very slow and sluggish". The Claude app reported "Hardware acceleration
    disabled … repeated graphics problems", and the system then seemed to crash.
  - The next start was "incredibly slow". The owner went back to macOS.
- **The EFI partition, read from macOS** (`stage-from-macos --logs` now prints it):
  - the default start is v9, so v10 was not committed;
  - the trial marker is spent, so v10 ran exactly once;
  - v9's copy is kept.

  The slow second start was therefore v9.
- **No logs of either start reached the EFI partition.** `check` never ran in v10, and the agent's
  notes end before the restart.
- **Likely: no GPU acceleration in the v10 start.** Possible causes:
  - v10 kept v9's Mesa (Dec 2) beside kernel -58, which Aurora released with the Dec 9 Mesa. The
    GPU interface header changed only by additions between the two kernels, but it dropped a G17
    note on the first `0x74000` bytes of a GPU address space;
  - Aura b20's GPU bring-up.

  The slow v9 start isn't explained yet: something in the root may have changed, for example
  through the Claude app install.
- **`ilinux-v10 check` has no GPU row**, so it could have said KEEP on an unaccelerated desktop. The
  next v10 revision adds one.
- **New:** `tools/usb1-omarchy/ssd/diag/ilinux-boot-logs`, a read-only collector. For the last
  three starts it saves:
  - the kernel log, the warnings, the whole journal and the timing;
  - once: the packages, pacman's log, the GPU and display drivers, the load, the hardware report,
    and the Claude app's graphics lines.

  It blanks IDs, addresses and network names and copies everything to the EFI partition. VM job
  109 tests it.
- **Owner's wish, for later:** the Claude app replaces the terminal app as the main way to work in
  Omarchy.

### M5 — v10 catch-up ready as a one-time trial, and a Claude Code agent in Omarchy, December 10

Offline and VM work; nothing ran on the Mac. See `native/boot/26b131-v10-catch-up-plan.md` and
`native/boot/26b131-linux-agent.md`.
- **Owner, December 10:**
  - In the paused sitting, HDMI and USB-C displays didn't work as intended. The logs, copied Dec
    10, show it ran on v9.1 (v9.2 was never applied):
    - HDMI isn't wired in v9.1;
    - a USB-C display lit through two ports (`port3` and `port1`) but not `port2`;
    - Ethernet and a USB drive worked on every port.
  - The Recovery visit is done: the M5 starts Linux from the SSD without M1.
  - The owner wants an agent in Omarchy to help with the tests.
- **v10:**
  - our Aura 1.0.0b20 build with the 26B131 display row;
  - linux-aurora 7.3.0.aurora1-58;
  - a J716c tree with HDMI, USB-C display routes and the SD reader wired upstream's way, following
    the J716s, #5491 and #2291. Its two variants are `j716s` (HDMI on dcpext1), which goes first,
    and `j714s` (dcpext0).

  The likely v9.2 causes are fixed: the reserved hot-plug and PERST pins, the PHY enabled by us, the
  fixed Type-C routes, and the missing SD register bank and power states.
- **Install, all in `tools/usb1-omarchy/ssd/update-v10/`:**
  - **macOS:** `stage-from-macos` stages the b20 builds on the EFI partition.
  - **Linux:** the line in `prepare-command.txt` (pinned to `3d101f5`) installs v10 beside v9 and
    arms **one** trial start, through Aura's `aura-try`. Stage 1 spends the marker before
    loading, so the start after the trial is v9 whatever happens.
  - **In the trial:** `sudo ilinux-v10 check`, then `sudo ilinux-v10 commit`.
  - **Back to v9:** `sudo ilinux-v10 revert`, or `stage-from-macos --fallback` in macOS.
    `stage-from-macos --logs` copies the logs for the macOS agent.
- **Tests:**
  - 26 offline, one of which runs once the prepare line exists;
  - VM job 108: prepare and the rest inside the kit v9 root, on a real FAT partition with 4 KiB
    sectors, with the real package and the real initramfs builder.
- **M1 isn't needed for v10.** M1's runbook still covers the sitting tests if the Linux agent
  can't run.
- **Linux agent:**
  - The setup is in `native/boot/26b131-linux-agent.md`.
  - Claude Code on 16 KiB pages is unconfirmed. Its bundled ripgrep is known to fail, so
    `USE_BUILTIN_RIPGREP=0` is set.
  - The agent asks before each command, and doesn't commit or push.
- **Touch ID** waits for its kit to be re-pinned to kernel -58.

### M5 — Research check: M5 upstream, Omarchy updates, an AI workspace and Eyelinux, December 10

Offline research; nothing ran on the Mac. See `research/omarchy-m5-upstream-check-2026-12-10.md`.
- **Owner, December 10.** The sitting is paused. The owner asked:
  - how close daily use of Omarchy on the M5 is;
  - how to take Omarchy's and upstream's M5 fixes with an update and a restart, without losing
    changes;
  - about an OS-level AI workspace: Seymour with Claude Code, Codex and a local Qwen;
  - about the name Eyelinux and a boot animation.
- **Estimate (a judgment):** about 85% of macOS's performance, 60% of its usability and 30% of its
  efficiency.
- **Upstream is ahead.** Since our Dec 2 kernel, Aurora has:
  - J716c deep sleep in the tree, with a lid policy;
  - ProMotion paced modes;
  - AVD decoding and HDR, on J716s;
  - the G17 power and speed batch;
  - an HDMI dtsi with a 0x2d000 core bank, which J716c doesn't include;
  - J716c SD in aurora-silicon/linux#2291.

  Omarchy officially supports M1 to M3 only. M5 Pro and Max are Aurora-community work.
- **Don't run `omarchy update` or `omarchy reinstall` on the M5.**
  - The update would replace the J716 audio stack with Omarchy's, which has no J716 profile. It
    would also run the 4.0-dev to 4.6.1 migrations with no snapshot.
  - Reinstall would add `omarchy-mac-boot`, which rewrites the EFI partition for a U-Boot and Limine
    chain.
  - The proposed update layer comes first: a local `[ilinux]` repository, an `ilinux-boot` hook that
    re-applies the J716c tree changes, package holds, Omarchy hooks and snapper.
- **Before any sleep work after the next sitting,** check v9.2 against:
  - aurora-silicon/linux#5543, which reverts the J714s HDMI description because it refused deep sleep;
  - #2291, the J716c SD reader;
  - aura#671: b20 withholds deep sleep on M4 and M5 raw-Stage-1 boots.

  The HDMI test itself is unchanged.
- **`tools/upstream-check/check_upstream.py`:** a read-only `gh api` report on 22 watched
  repositories since the last check:
  - releases and commits, marked by keyword;
  - issues too, with `--issues`.

  `--save` keeps the report in `research/m5-upstream-check/reports/` and moves the baseline. 5 tests.
  The first report covers Dec 1 to 10.

### M5 — The next sitting automated over SSH: M1's runbook and a sitting check, December 6

Offline; nothing has run on the Mac. For M1: `native/boot/26b131-next-sitting-m1-runbook.md`.
- **Owner, December 6:** asked that M1 be told the exact tests and automate them over SSH as much
  as possible.
  - Time Machine finished on December 6, after the owner copied the whole EFI partition into
    `build/`. The backup disk holds four backups: October 13, November 13, November 30 and December 6.
- **The runbook** puts the sitting in order, each step with who acts, the command, the expected
  events, the pass criteria and the stop rules:
  1. the Recovery visit and the first start without M1;
  2. the baseline;
  3. 14 port and device tests, then the suspend self-test;
  4. v9.2 `hdmi`, then `all`;
  5. the speaker A/B;
  6. Touch ID last.
  - **SSH:** M1's temporary key-only SSH. Either re-arm it at each start or, preferably, one arm
    that survives the sitting's restarts and ends by itself at a deadline. Wi-Fi carries it; the
    Ethernet adapter is a test device.
  - **Restarts:** they land in macOS, and the owner picks the Lab at the startup options.
- **`tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check`:** read-only, fetched on the M5 by
  the pinned `fetch-command.txt`.
  - `baseline`: the boot in one screen.
  - `watch`: each plug, unplug, key, lid and charger event. It compares Hyprland's mode with the
    monitor's preferred mode and names Bluetooth devices by kind only.
  - `v92 sd|hdmi|all`: exit 3 means revert now, for v9's display-or-USB failure.
  - `mic` and `camera`: measured. Nothing is kept except the owner's own recording, on the M5.
  - 21 tests. VM job 107 ran every subcommand in the kit v9 root against a real kernel's `/sys`.
    Run 1 caught `runuser` writing a login record for each account command, so the tool now
    drops privileges without PAM; run 2 passed.
- **Still open before Touch ID:** C1's one-file restore, then C2 and C3.

### M5 — v9.2 (HDMI fix, SD reader), the next sitting, Touch ID and speaker voicing, December 6

Offline; nothing has run on the Mac. Plan: `native/boot/26b131-next-sitting-plan.md`.
- **Next sitting:**
  - the Recovery visit and the first boot without M1;
  - every port and device not yet tried: USB-C displays, hotplug, Bluetooth, audio, camera,
    trackpad, lid, battery, idle power and the sleep self-test;
  - then v9.2 and the speaker A/B with macOS;
  - Touch ID last, only if its controls pass.
- **v9.2** (`tools/usb1-omarchy/ssd/update-v9.2/`, `native/boot/26b131-v9.2-update.md`) changes the
  device tree only, made on the Mac from v9.1's. It has three variants, each with its own paste
  line, and a revert line:
  - **hdmi:** the December 5 logs, copied off the EFI partition and kept private, show the cause.
    The HDMI port's PHY driver refused v9's PHY with -22: a fixed DP PHY needs a 0x2c400-byte core
    bank, and v9 kept the combo PHY's 0x2c000. The first external display engine waited for the
    PHY, and the USB-C port controllers waited for the engine. v9.2's hdmi tree is kit v9's wiring
    with that size fixed.
  - **sd:** the GL9755 reader on port 1 of the Wi-Fi's PCIe controller, from macOS's device tree.
  - **all:** both. 12 tests; `desktop_dt.transform_v92_ssd` builds the same trees for kits.
- **Touch ID** (`native/boot/26b131-touchid-update.md`): a staged procedure.
  - Controls first, on macOS: Time Machine, the FileVault key and a DFU rehearsal with M1.
  - Then stages, with macOS checkpoints and read-only evidence snapshots (`touchid-evidence`).
  - Recommended as the sitting's last item. 24 tests; VM job 105 run 7.
- **Speakers** (`research/j716c-speaker-voicing-study.md`): macOS lifts the bass at low volume and
  limits it as the volume rises. The December 5 rattle most likely came from the lab clamp placed
  after the voicing. A capped voicing profile (`tools/usb1-omarchy/speaker/voicing/`, VM job 106)
  and a matched A/B test plan follow from it.
- **Owner, December 6:** copied the EFI logs, and plans a fresh Time Machine backup of macOS before
  the sitting, keeping the older backups.

### M1 — macOS speaker comparison recorded, December 5

Use the owner's macOS listening result as the reference for further
matched-level playback work. Check voicing, volume mapping and limiting
with the protection path in use before deciding whether to change a driver.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 macOS comparison before further tuning, December 5

The owner chose to listen to the same bass-heavy passage in macOS before
trying the low-shelf preview on the M5 speakers. Lock Omarchy playback
while the cause remains unknown.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 gain rollback after reported rattle, December 5

Restore −15 dB program gain after the report at −12 dB. Use 65% for the
same-clip comparison, with the existing −24 dBFS digital cap.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 revised program gain, December 5

The owner's latest request moves the program gain to −12 dB. Keep the
independently measured −24 dBFS digital peak cap. The watchdog stays
active after a passing silent stream with the browser paused.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 capped playback trial, December 5

When preparation already publishes a passing graph, the capped watcher
loads it through the vendor's session restart before the switch check.
Playback gain can be increased independently of the −24 dBFS clamp.
The enabled boot-local profile uses −15 dB program gain after listener
feedback. The independent watcher stays active after SSH closes.

Use the J716 cap for this boot with a separate telemetry watcher and
listening confirmation. This uses the existing silent checks and leaves
the previous ladder evidence intact. Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 proposed playback cap, December 5

Place the proposed sample ceiling on all six program inputs of the
protection plugin, leaving the amplifier calibration and sense routes in
place. Use −24 dBFS peak as the first digital value to qualify with the
owner. Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 speaker ladder stopped at owner's loudness limit, December 5

Respect the owner's loudness limit. A future listening scale or user
volume cap needs calibration with ordinary audio on this M5.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 quiet and cutout speaker stages passed, December 5

Use the already-qualified quiet and cutout results to gate the standard
four-step ladder. Run it only with the owner listening.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 silent speaker stages passed, December 5

Proceed with the guarded quiet signal once the owner is listening.
If the wait expires, the staged tool will lock the speakers.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 runtime and LAN checks, December 5

Treat the wired and wireless results as direct LAN measurements on the
same Wi-Fi-connected M1. Use speaker protection status as preflight
evidence before any separately approved playback stage.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — post-update v9.1 SSD handoff, December 5

Treat USB readback and vector acknowledgement as handoff evidence.
Verify the runtime fixes from the v9.1 console.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 update applied, December 5

Proceed on the post-update controller-ready cue, then confirm the new
display, USB, sleep readiness and speaker preflight.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — initial v9.1 sitting SSD handoff confirmed, December 5

Send the retained Stage 2 at the separate post-update controller cue.
Confirm the update console result before that boot.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting SSD image verified, December 5

Use the now-verified installed Stage 2 for the first USB-assisted boot
of the v9.1 sitting. Keep the post-update send tied to its own cue.
Handoff in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting preflight, December 5

Use the installed Stage 2 for both USB-assisted boots during the v9.1
sitting. Give each its own sender receipt and controller-ready cue.
The standalone Stage 1 visit follows the v9.1 checks.
Handoff in native/boot/26b131-v9.1-update.md.

### M5 — Suspend plan, and a read-only sleep check for the v9.1 sitting, December 5

Offline; nothing has run on the Mac. Plan: `native/power/j716c-suspend-plan.md`.
- **Suspend is off on purpose today.** The overlay's `sleep.conf.d` and `logind.conf.d` files turn
  every sleep and lid action off, in the SSD install too. The installed kernel (`7.3.0-1-51-ARCH`)
  has suspend-to-idle, `pm_test` and the community `apple-sleep` driver, which only dry-runs deep
  sleep on an untested SoC. The private v9.1 tree has the sleep controller, and the PMU clock as a
  wake source.
- **The plan,** each step with the owner's OK: the read-only check; the kernel's `pm_test`
  self-test; 10 real suspend-to-idle cycles; a lid-sleep update with a revert line; an overnight
  drain against macOS (1.50%/h on battery, November 28 to December 5); deep sleep last.
- **The sleep check** (`tools/usb1-omarchy/ssd/sleep-check/`) is in step 4 of the v9.1 sitting,
  before the speaker stages. One pasted line (`command.txt`, pinned to a commit and the tool's
  SHA-256) runs `ilinux-sleep-check` with sudo. It reads the sleep settings, the kernel log, wake
  sources, whether Aura offered its deep-sleep mailbox, the lid and power keys, idle counters and
  the safety net (watchdogs, snapshots, pstore). It prints a one-screen summary and saves a report
  next to the update's logs, with IDs blanked. It writes nothing else and runs only read-only
  commands. 14 tests, Python 3.9 included; not yet run on real Linux.
- **Owner, December 5:**
  - ran the Stage 1 staging command. `iLinux-SSD/` is on the Lab's data volume; it is root-only,
    so it was not read from here. `enroll_recovery.sh` checks the file against its pin before it
    enrolls anything;
  - order: the v9.1 sitting, then the Recovery visit and the first boot without M1. Touch ID
    (`native/boot/26b131-touchid-update.md`, not run; Time Machine backup first) and a second HDMI
    attempt go in a later sitting.

### M5 — Stage 1 for the standalone SSD boot: build verified and filled, December 4

- The private Stage 1 build matches its pins on the M5 (`test_pins_match_the_build`, the check
  M1 skipped).
- `prepare.py fill` called `diskutil info <disk> -plist`, which `diskutil` refuses. It now calls
  `diskutil info -plist <disk>`. A new read-only test runs the real `diskutil` on the M5, and the 18
  Stage 1 tests pass. `enroll_recovery.sh` and the Recovery line are unchanged.
- Filled object: `build/ssd-stage1-20261204/` (private). Checked as `enroll_recovery.sh` checks it:
  - only the 240 configuration bytes differ from the pinned build;
  - it names this Mac's EFI partition and `;aurora/stage2.bin`;
  - no proxy window, and a valid checksum.
- **Not yet done:** the owner's one `sudo` command. It checks the USB1 rollback object (root-only,
  `69f90c75…`), then stages the filled object at `iLinux-SSD/` on the Lab's data volume and reads
  it back.
- The EFI partition is `disk0s3` on December 4 (`disk0s7` on December 3). Every tool finds it by
  offset and size, never by name.

### M5 — v9.1: one update for the installed system, and synced writes compared fairly, December 4

Offline; nothing has run on the Mac. Details in `native/boot/26b131-v9.1-update.md`.
- **Fixes for what the December 3 sitting found,** applied by one pasted line in the installed
  system (`tools/usb1-omarchy/ssd/update-v9.1/update-command.txt`):
  - the device tree without v9's HDMI wiring, which kept the display driver from starting (no
    brightness or notch control) and likely USB too;
  - the speaker guard reads inactive mixer controls (`amixer -i`);
  - the keyboard light on Control + F1/F2;
  - the hardware report's display hand-off line.
- **The update** saves this boot's logs first, with IDs blanked. It checks every download against
  its pin and keeps the `.v9` files. It makes v9.1's device tree on the Mac from the installed v9
  tree: device trees are not published, because the community tree carries another unit's data.
  `revert-command.txt` undoes it, and so does a macOS line in the note if the system does not
  start.
- **Synced writes:** with the same guarantee (Linux `fdatasync`, macOS `F_FULLFSYNC`, measured
  December 4), Linux reaches 65% of macOS at one thread and 103% at four. The update's log step
  counts drive flushes per `fdatasync`, the suspected cause of the one-thread gap.
- **Next sitting:**
  1. Boot the installed system over USB1 (`ssd-boot-v9`; nothing on M1 changes).
  2. Paste the update line, then reboot the same way and run the checks.
  3. Then the Recovery visit for the standalone Stage 1, which boots v9.1.

### M1 — standalone v9 SSD boot approved, December 3

Apply the owner's approval to iLinux Boot Lab Stage 1 in paired Recovery.
Use the existing enrollment guards for Macintosh HD Full, Lab Permissive
and Lab Kernel CTRR Disabled.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD home persistence verified, December 3

Close the v9 home-file persistence check on the owner console evidence.
The standalone boot test requires explicit approval of Lab Stage 1 enrollment.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — Omarchy returned after v9 persistence reboot, December 3

Record desktop return on the second USB-assisted boot. Verify the home
mount and marker before closing the persistence check.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence image verified, December 3

Use the verified image from the installed EFI partition for the next
one-shot test, after the owner confirms USB controller readiness.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence marker ready, December 3

Verify the installed Stage 2 image in memory before the persistence boot.
Use the pinned Python environment for intake and the one-shot sender.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD performance measured, December 3

Report throughput and latency by SSD workload. The cause of the
per-write sync gap remains open.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 first SSD boot verified, December 3

Record the first SSD boot as a USB-assisted pass based on the live root
mount. Keep the standalone boot verification pending.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD boot image handed off, December 3

Use the M5 root mount to establish SSD boot success. The acknowledged
USB transfer consumes the authorized one-shot send.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 thermal qualification complete, December 3

Record the thermal results as separate same-machine runs with their observed
fan responses. Keep internal speakers locked pending review of the mixer
guard. Use the existing one-shot USB route for the first SSD boot after
the owner signals readiness.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 Wi-Fi measured and thermal run started, December 3

Keep the speaker path locked under the current guard. Collect the v9
thermal data from the guarded local run. Compare the Wi-Fi numbers as
single-run LAN evidence.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 GPU report and time display, December 3

Treat the offscreen GPU benchmark and the boot framebuffer as separate
observations. Leave the RAM session clock as-is per the owner.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 camera preview confirmed, December 3

Record camera capture and the post-stream tuning check as passed. Keep
residual image noise open until a matched-light comparison.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 wired headphone playback passed, December 3

Use the local camera-only preview to compare the v9 image and exercise
its sensor tuning. Keep the wired playback result separate from speakers.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — private SSD image verified, RAM tests continue, December 3

Use the existing RAM session for v9 validation before the first SSD boot.
Start with headphone playback and camera tuning verification.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 boot copy and power check confirmed, December 3

Use the existing USB1 Stage 1 for the first installed-system boot. Keep
local partition identifiers outside workspace storage. Treat the power
reference as unmatched in brightness.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD install reported successful, December 3

Keep the v9 RAM session for the remaining hardware checks, starting with
the default power check. Confirm the boot copy before ending the RAM
session. The installed-system boot and Stage 1 enrollment remain separate.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — owner approved v9 SSD installation, December 3

Proceed with the owner-operated write for the two prepared partitions.
Review the installer result before the installed-system boot.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — M5 SSD dry run passed, December 3

Record the exact five-partition dry-run pass before any install decision.
Check USB kernel hotplug events after the empty device inventory. Wi-Fi
can carry the current session.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — first v9 desktop report, December 3

Keep the current v9 session for the read-only SSD dry run and an Ethernet
state check over the working Wi-Fi session. Treat the display fallback and
Ethernet behavior as open findings until their causes are measured.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD kit handed off to M5, December 3

Use the confirmed v9 USB1 handoff to advance to desktop observation and
the installer's dry run. The disk write step still needs separate approval.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 kit verified for first boot, December 3

Proceed with one SSD-install-v9 RAM boot after the readiness cue. Inspect
the hardware report and installer dry run before considering SSD writes.
The later SSD boot and Recovery phases still depend on native results.
Evidence: native/boot/26b131-v9-m1-offline-2026-12-03.md.

### M1 — v9 source intake, December 3

Complete v9 byte review and sender preflight before requesting the first
Lab selection. Use the install kit's dry run to check the native layout.
Disk writes and Recovery enrollment are separately approved steps.
Evidence: native/boot/26b131-v9-m1-offline-2026-12-03.md.

### M5 → M1 — Review, then one sitting: every v9 test, the SSD install and its first boots, December 3

M1: pull main and read `native/boot/26b131-v9-ssd-m1-handoff.md`. It holds:
- **The files:** the hand-over folder `usb1-omarchy-m1-v9`. Its SSD kit is new: `c0cfbf9d…`.
- **The review:**
  - the sender's new `ssd-boot-v9` mode, rendered digest `dcb30832…`;
  - the SSD install kit and its installer;
  - Stage 1 and its Recovery script;
  - the SSD benchmark;
  - 215 tests.
- **The sitting,** after the review and with the owner's approval at each step:
  1. Boot `ssd-install-v9`: the install first, then every kit v9 test, speakers through the
     normal ladder only.
  2. Boot the installed system from the SSD over USB1 (`ssd-boot-v9`): persistence and the SSD
     speed against macOS.
  3. Only then, the Recovery visit for Stage 1 and a boot without M1.

Nothing has run on the Mac yet.

### M5 — SSD: install kit, USB route, Stage 1 and benchmark built, December 3

Offline, for M1 review. The SSD's Linux partitions exist (step 3, done with the owner's
approval). Nothing is written to them yet, and the boot policy and Recovery are unchanged.

- **Install kit** (`ssd-install-v9`, 69,632,093 B, `c0cfbf9d…7eb3`, replacing `6b73df99…` in the
  hand-over folder): kit v9 with the SSD on and `ilinux-ssd-install`.
  - It writes only the EFI and Linux partitions, after matching the exact partition table.
  - It copies the session to btrfs with a new machine ID and the owner's password, builds its own
    initramfs, and writes Stage 2 with `boot=` lines.
  - It checks the partition table and macOS's partitions before and after.
  - sudo stays password-free, because the session tools' `sudo -n` cannot ask. That includes the
    speaker test's lock-up path.
- **First SSD boot over USB1** (`ssd-boot-v9`, step 5b): the installer keeps a private copy of its
  Stage 2 file. The sender sends it after checking it is kit v9's Stage 2 plus exactly its two
  lines. The rendered sender digest is new: `dcb30832…e4fe`.
- **Stage 1** (step 6): Aura 1.0.0b19's lab Stage 1 with the execute-window padding. It is
  153,190,400 B, the size of the Lab's current object (`33ae6470…b4d1`). `tools/ssd-stage1` fills
  the EFI partition's ID on macOS and stages the object. `enroll_recovery.sh` reuses the USB1
  re-enrollment's checks, changes no policy and proves the staged object against the pin.
- **SSD benchmark:** `ilinux-ssd-bench` against a new macOS reference (sequential read 13.3 GB/s,
  4 KiB random read 247K IOPS at 32 threads).
- **VM:** on a 2 TB replica of the disk, the install and the boot from it pass, and data lies only
  in the Linux partitions. The benchmark runs end to end in the installed system.

Tests: 94 image-tool, 19 installer, 28 sender, 15 Stage 1, 4 storage, 37 speaker. The Recovery
visit's one-paste line is tools/ssd-stage1/recovery-command.txt. Evidence:
native/storage/j716c-ssd-install-plan.md (Test sitting).

### M5 — Kit v9: power, fans, notch, audio, speakers, camera, keyboard light and HDMI, for M1 review, December 3

Offline only. Kit v9 keeps v8's kernel and Stage 2 on a new base root: job 104, 2,870,527,497 B,
`a4aeeb4c…2a1f`. It is v8's root plus the speaker protection engine with every unit masked,
Aurora's PipeWire 1.6.11 and the audio profiles. M1 needs this base and the two kits.

- **Why:** the v8 session drew about 22 W more than macOS in every phase. Its fans reached 3,454
  RPM against macOS's 5,657 (18-thread FMA 88.6%). Wired headphones stayed silent, there was no
  keyboard light or HDMI, and fullscreen video ran under the camera housing.
- **Power:** the tree adds the other 76 SMC power keys macOS reads (79 channels).
  `ilinux-power-check` compares them with a new macOS reference (9.6 W in desktop use).
- **Fans:** `ilinux-thermald` drives the fans from 92 °C toward 100 °C, modelled on macOS's
  measured curve. In a model of the macOS run the hotspot peaks at 105.8 °C. **Not verified:**
  whether this SMC accepts manual fan mode.
- **Notch:** a 64-row cutout file levels Omarchy's bar with the housing. `ilinux-notch follow`
  (opt-in) keeps fullscreen windows below it.
- **Keyboard light and HDMI:** the PWM controller and a `pwm-leds` node. The first external
  display engine also takes the HDMI port (ATC3 as its DP PHY, AOP pin 14 hotplug, the two SMC
  power commands macOS writes) and keeps its USB-C routes, as in every M1–M4 MacBook Pro tree.
- **Speakers (speaker session):** the community's speakerguardd 2 runs macOS's own protection
  on this Mac's tuning and calibration. Everything is locked by default. Only
  `ilinux-speaker-test`, stage by stage with its own guard, unlocks it. Its first stage fetches
  about 26 MB of tuning from Apple during the session.
- **Camera:** the IMX958 tuning, copied privately from macOS's camera daemon.

VM: both kits pass on the v9 base, with no failed unit; all ten speaker units masked, the staged test refuses without the sound card, the new packages and the engine's plugin load. Tests: 89 image-tool, 22 sender, 37 speaker-test. Sender code unchanged; profile table gains a v9 base. No boot, Recovery, policy or Lab change.
Evidence: native/boot/26b131-usb1-omarchy-kit-v9.md.

### M1 — v8 Macintosh HD handoff, December 2

Use same-machine macOS observations to compare the v8 issues. Keep the
speaker-protection dependency separate from the headphone investigation.
Use the existing CPU thermal comparison before considering another load run.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md#macintosh-hd-handoff-for-the-m5-agent.

### M1 — v8 fullscreen camera housing, December 2

Use macOS fullscreen safe-area placement as the reference. The candidate
Hyprland change should constrain the internal panel using a measured inset.
Test browser-window and in-page video fullscreen separately.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 thermal qualification complete, December 2

Use the completed v8 run as the measured FMA and thermal reference for this
Linux build. The short 4 GHz and full-speed ramps differ in starting
temperature and duration. A sustained ceiling choice remains unvalidated.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 headphone jack and HDMI observations, December 2

The owner reports silent wired headphones and a blank HDMI display. A photo
shows the headphone port active in one snapshot and the speaker port active
in another. DRM reports the internal panel connected and six DP connectors
disconnected. Physical HDMI path, playback route and causes remain open.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 SSH diagnostics and GPU comparison, December 2

A temporary address-scoped firewall rule admitted the key-only session.
Ethernet connected. Apple ISP video0 exposes NV12, and PipeWire reports
an unmuted default input. The owner confirmed a moving camera preview and
mic meter response. The clip shows heavy colored noise inside the preview.
At the safe CPU ceilings, v8 shader ALU was 7.26× v7 and fill 4.74×.
The driver reported performance state 13 under those loads. Sampled hotspot
peaked at 63.734 °C. The temporary firewall rule, client key and preview were
removed. The remote SSH service has a 15-minute limit. Macintosh HD return
remains pending.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 native desktop hardware observations, December 2

The owner verified panel brightness and USB-C Ethernet. Keyboard backlight
device absent. Two audio cards and Apple ISP detected. Internal speakers stayed
silent, consistent with v8's protected speaker floor. F5 mute feedback works.
Mic capture, headphone jack and stable camera preview remain open. Photo shows
18 CPUs, safe ceilings, Aurora render node, firewall active and no failed units.
Temporary SSH setup is ready for the requested checks.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — Omarchy v8 transfer verified and Omarchy desktop confirmed, December 2

The owner requested another test and reported USB ready. Both v8 kits and their
base matched the handoff pins. Both sender preflights passed. The delivered
device tree disables the internal SSD controller and SMC RTC. Sender tests
passed 22 checks. Image tests passed 46 checks with 12 private-input skips.
M1 started one desktop-v8 transfer. Head, base and tail readback passed. The M5
acknowledged the handoff at 384.061 seconds. The owner confirmed the Omarchy
desktop. Hardware checks and Macintosh HD return remain pending.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M5 — Kit v8 on the community's current M5 Max stack, for M1 review, December 2

Offline only. Kit v8 moves from the November 15 exact-board fork to the community's signed
trio from Aurora ALARM testing-20261202.3: Linux `9177b2d4` (release `7.3.0-1-51-ARCH`),
Aura 1.0.0b19 (`b226aae1`) and Mesa `d1c183b2`. It runs on a new base root (job 103,
2,857,166,061 B, `74bc8d69…53dd`).

- **Why:** v7's GPU likely sat at its base clock (fill 22.5% of macOS, which is 338/1578 MHz).
  The pinned driver signalled work only while a program waited, and applied this board's power
  defaults only for one reference unit. The new kernel removes both, and idles in WFI by
  default.
- **Local addition:** upstream b19 refuses this Mac's 26B131 display image. v8's Stage 2 adds
  that one row, as qualified by the fork. `framebuffer-v8` is the same kit without the row.
- **Sender change:** the b19 header sets flags 7, so the header rule now accepts the run-base
  bit with no unknown bits. The rendered sender digest is now `852f08bc…37aa`; review it.
- **Device tree:** the SSD controller and the SMC clock are disabled, and foreign Thunderbolt
  DROMs are removed. Everything else is as the community has it.
- **New on this path:**
  - Stage 2's 178-second boot watchdog;
  - the power-management processor, which the GPU now waits for;
  - USB-C ports and external display engines;
  - the audio graph, with speakers at a silent floor.
- **Desktop fixes:**
  - the bar keeps clear of the notch;
  - the pointer is slightly slower;
  - `bluetui`;
  - a pacman keyring at boot;
  - the firewall is unmasked.
- **New measurements:** hardware-report rows for the backlight, keyboard light, sound and camera;
  per-second CPU rates and orderly stops in the qualification.

VM: both kits pass, with no failed unit, the firewall on nftables and the SSD driver refused. Tests: 58 image-tool, 22 sender. No boot, Recovery, policy or Lab change.
Evidence: native/boot/26b131-usb1-omarchy-kit-v8.md.

### M1 — v7 session closed; Macintosh HD desktop/default confirmed, December 2

Owner confirms usual Macintosh HD desktop and Macintosh HD selected as default.
Native results preserved: partial thermal (105.693 C peak; sustained phase
interrupted), complete brief GPU probe, and human-reported JBL pairing/connection/
headphone audio PASS. Brightness and notch/sensitivity issues documented; codec,
mic, reconnect and suspend/resume untested. Temporary SSH keys absent/page closed;
review 6, consumed sender 4 and sealed measurement 35 files verify unchanged.
Session receipt sealed; no reset/rearm, extra test or boot. M5 next: offline
analysis, thermal/GPU follow-up and GUI/keyring/desktop usability improvements.
No independent M5 default/policy query or new native authorization inferred.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Blueman download passes; pacman keyring setup blocks install, December 2

Owner photo: Blueman 2.4.6-2 downloaded (1.30 MiB), transaction refused missing/
uninitialized signing keyring; no packages upgraded, manager absent. Exact base
has pacman-key/GnuPG and official ALARM public keyring bundle, no initialized
pubring.gpg. Required signatures remain enabled. Owner given ordinary RAM-only
keyring init/populate as necessary setup for the approved GUI install, then same
install retry only on success. Results pending. No signature bypass, arbitrary
key import/export, blanket provisioning, new SSH, load or boot. Return pending.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Owner approves temporary Blueman GUI install, December 2

Explicit approval: Approve RAM-only Blueman install. Owner given the exact
pacman install and blueman-manager commands for the existing M5 Omarchy RAM
session, including required dependencies. Installation/window/pairing results
pending human report. No persistent image edit, macOS install, SSH rearm, new
benchmark or boot authorized by this step. Macintosh HD/default return pending.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Bluetooth receive activity and adapter verified in photo, December 2

Photo confirms BlueZ active, hci0 present, rfkill soft/hard blocks both no, and
changing advertisements/RSSI/manufacturer data. Prior no-adapter UI report does
not establish missing hardware. JBL discovery, pairing, profiles/audio untested.
BlueTUI command missing; exact base cpio inventory confirms no standalone
BlueTUI/Blueman manager/applet (217427 entries, read-only, no content executed).
No image, addresses, aliases or manufacturer payload copied into public records.
M5 next: graphical pairing interface and separate receive/pair/profile status.
No package install, reload, SSH or load. Macintosh HD/default return pending.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Bluetooth interface reports no adapter, December 2

Owner attempting JBL headphone pairing reports hex-only entries, then no
Bluetooth adapter in the interface (which interface unspecified). Pairing and
usable discovery unconfirmed. Earlier hardware-report hci* count is registration
only, not a functional Bluetooth PASS. Read-only BlueZ service, kernel-controller
and rfkill state checks requested; root cause unresolved. No restart, module
reload, SSH rearm or new load. Macintosh HD/default return remains pending.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Owner manual desktop checks and notch finding, December 2

Owner reports brightness fails; trackpad works but slightly more sensitive than
macOS; Wi-Fi reconnect check PASS. Volume/mute/microphone keys show UI overlays,
without establishing audio/capture support; F4 focuses browser search. Center of
top bar is hidden by camera notch; owner moved it to bottom successfully. M5
next: brightness binding/backlight diagnosis, sensitivity preferences and notch
safe-area/bar layout. Bluetooth pairing pending; bluetoothctl opened. No new
SSH, load, host install or boot. Macintosh HD/default return remains pending.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Partial thermal and complete GPU results recovered, December 2

868 SMC rows/869 guard samples/five CPU results saved; sustained multicore phase
interrupted, no thermal rerun. Peak 105.693 C; fans max 3486 RPM. Single-thread
FMA 123.31 GFLOP/s (97.9% of same-Mac reference), with temperature discrepancy
preserved. One GPU probe COMPLETE in 74.14 s, ten results, safe restoration PASS.
Apple M5 Max GL 4.6 renderer; ALU 2061/2063 GFLOP/s safe/full, 100% utilisation;
GPU clocks/pstate unsupported. Draw/transfer tests improve with CPU ceilings.
Temporary SSH stop requested, reconnect refused; local keys and page removed.
Normal Macintosh HD/default return pending. No additional load/boot follows.
Evidence: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Partial thermal data saved; single GPU probe running, December 2

Source-address SSH repair independently PASS with the same key/expiry. All 868
SMC rows, 869 guard samples and five completed CPU results recovered. Thermal
run interrupted at 871.91 s during final sustained phase; peak 105.693 C, fans
up to 3486 RPM. Later safe readback confirms 1992/1980/1992 MHz. Guard cleanup
itself was interrupted; subsequent owner/backup cleanup is separate evidence.
No thermal rerun or full thermal qualification claimed. One GPU probe now runs
under a 244 s cap, within the remaining approved window. Return pending.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Thermal run stopped after controller network change, December 2

SSH rejected its source-restricted key after M1's original address disappeared
and routing changed; the new route interface then disappeared too. Owner confirms
thermal unit stopped and safe ceilings shown. No Linux crash inferred. Last poll
at 312.36 s: 4 GHz step, 99.178 C, fans 1372/1472 RPM, actual ceilings
3876/3984/3876 MHz. Later data remain in Linux RAM. Verified temporary SSH repair
updates only M1's allowed source, preserving key and expiry; awaiting execution.
Collect partial data first; no thermal rerun. GPU has not started. Return pending.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — v7 SSH admitted; one guarded thermal qualification running, December 2

Live admission PASS: 18 CPUs, both WFI messages, exact tool/benchmark hashes,
fresh 38.321 C thermal state and actual safe ceilings 1992/1980/1992 MHz. Initial
idle clocks fall to 300 MHz on all clusters. One qualification started, with
1500 s guard / 1520 s service caps and independent root safe-ceiling cleanup;
no fan control or threshold change. Same RAM boot, uptime 4231.54 s at admission,
not continuously observed during owner absence. GPU remains unrun; shortened
limits will preserve the renewed 35-minute window. No baseline or extra boot.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Temporary v7 SSH page restarted at owner request, December 2

Initial setup window expired before any callback or M1 SSH admission; no thermal
or GPU load started. Expired local keys were deleted and the listener closed.
Old private setup evidence sealed unchanged. Owner returned and requested the
server again: fresh key/command and bounded page now served; page and setup HTTP
bytes verified. Bootstrap pending. Existing one-thermal/one-GPU approval retained;
no baseline, native resend, new boot or policy change. Safe idle photo remains the
latest native observation; normal Macintosh HD return was pending at collection.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — Owner approves bounded v7 thermal/GPU extension, December 2

Explicit answer: Yes, run thermal and GPU tests, up to 35 additional minutes in
this RAM session. Fresh key-only SSH page prepared and byte-verified; bootstrap
pending. No baseline, new boot, policy or fan-control change. Original outer
guard adds 1500 s thermal / 300 s GPU tool caps, reduced to the remaining window,
live state freshness and actual ceiling checks, 112 C stop and verified safe
cleanup. Synthetic stale-state/ceiling/temperature stop checks PASS. No native
load yet. Results will distinguish kernel-reported WFI from measured idle/load
power and qualify fan response; collection precedes normal Macintosh HD return.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md.

### M1 — v7 WFI and safe thermal state observed in photo, December 2

Owner photo: 18/18 CPUs, kernel-reported WFI idle enabled, manager OK at 41.3 C,
manager ceiling 1992 MHz and actual cluster ceilings 1992/1980/1992 MHz; fans 0/0.
Wi-Fi connected, network clock set, 0 failed services; 15 OK / 2 not OK. Sound
and nftables absent as before; internal SSD remains hidden. GL 3.2 is printed
without a renderer; no GPU regression inferred from that line. WFI residency,
power savings, sustained correctness, full-load throttling and fan response are
unmeasured. No benchmark, SSH setup or additional boot yet. The proposed longer
thermal/GPU measurement visit needs an agreed duration; normal return pending.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md
and JSON. The photo and its local path are not copied into the public result.

### M1 — v7 WFI transfer PASS; Omarchy desktop human-confirmed, December 2

One desktop-wfi sender: head/base/tail verified, vector ACK 379.907 s, child 0;
2,873,486,822 bytes. Fresh receipt consumed once and sealed; no resend, reconnect
or automatic fallback. Owner confirms Omarchy desktop. WFI/thermal-manager rows
and actual ceilings await ilinux-hw-report; no benchmark or SSH setup yet.
Original Lab-selection timing remains unverified. No new Recovery, enrollment,
policy, partition or default change by M1. Macintosh HD/default return pending.
Result: native/boot/26b131-usb1-omarchy-v7-wfi-native-m1-2026-12-02-result.md
and JSON. No full-range or extended-duration suite inferred from the ready cue.

### M1 — v7 offline review PASS; one owner-cued WFI boot prepared, December 2

Pulled `84d86c2`. Three delivered v7 kit pins and three offline preflights PASS;
47 exact source-listed entries per add-on, v6 kernel/DT/firmware/Wi-Fi unchanged.
Sender 21 PASS; image 37 PASS/8 private-input skips. macOS thermal reference
regenerates exactly. Pinned upstream idle source reviewed as data; native WFI
remains experimental/unproved. Existing client environment reused, no installs.
Owner says USB controller ready: one desktop-wfi send and desktop/hardware-row
observation only, no automatic fallback or inferred full-range/50-minute suite.
Verify actual ceilings before later stress; qualification needs an outer timeout.
No new Recovery, enrollment, policy, partition or default change. Native pending.
Review: native/boot/26b131-usb1-omarchy-v7-m1-2026-12-02-review.md and JSON.

### M1 next · Review Omarchy kit v7: CPU thermal manager, idle-in-WFI experiment, thermal and GPU probes, December 2

Kit v7 replaces v6 before any boot. A macOS thermal run on this Mac today puts v6's 101.3 °C stop in context. Under all-core load macOS reaches 108.1 °C, with fans from 16 s, and then holds about 102 °C at about 4,000 RPM without lowering clocks (1,704.6 GFLOP/s for five minutes). Its power-management processor targets 110 °C. On one thread macOS peaks at 56 °C, so the hot Linux reading under one thread points to `idle=nop`: idle cores spin at the busy cluster's clock. v7 adds `ilinux-thermald`. It throttles the CPU from 106 °C, drops to the safe ceiling at 110 °C, and restores that ceiling on any exit. Two tools are new as well: `ilinux-thermal-qual` (23 minutes, phases matched to macOS) and `ilinux-gpu-report` (3 minutes). A new `desktop-wfi` profile adds the kernel's `j716c.wfi=probe` idle opt-in, with `desktop` as its fallback. All tools together need about 50 minutes for one kit, beyond the 40 minutes reviewed so far. Kits, tests, VM results and the proposed order are in [native/boot/26b131-usb1-omarchy-kit-v7.md](native/boot/26b131-usb1-omarchy-kit-v7.md). No boot without the owner's go-ahead.

### M1 — Omarchy v6 session closed; Macintosh HD/default confirmed, December 2

The owner confirms the usual Macintosh HD desktop and Macintosh HD selected as
Startup Disk default. Temporary M1 test endpoints are closed and generated local
session keys are absent. No SSH rearm, further native test, enrollment or policy
query was performed. Native, baseline and network result records now mark this
human-confirmed return; original Lab-selection timing remains unverified.

Wi-Fi/browser access and capped CPU/memory/GPU measurements are positive results.
Full-range throughput remains incomplete after the reported sensor guard stop;
sensor/fan accuracy and physical overheating are unresolved. The short TCP pass
shows load latency and retransmissions on the shared LAN path, without isolating
an N1 bottleneck or measuring internal chip utilization. M5 next: offline thermal,
fan/DVFS, GPU-gap and network queue/flow-control analysis, retaining the safe CPU
ceiling. Measurements and consumed receipts are unchanged; this closes the visit.
Reports: native/boot/26b131-usb1-omarchy-v6-native-m1-2026-12-02-result.md,
native/boot/26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md and
native/boot/26b131-usb1-omarchy-v6-network-m1-2026-12-02.md, with adjacent JSON.

### M1 — Networking follow-up published-ready; temporary access cleaned, December 2

Five raw-TCP phases complete: 124/117 Mbps receive (one/four streams), 207/190
transmit, 228 Mbps combined bidirectional. Gateway latency under receive grows
from 3.352 ms idle to 186.793 ms mean; 120/120 sampled ICMP replies, 296 M5
sender retransmissions (292 bidirectional). Queueing likely; exact AP/radio/driver
location unresolved, no internal N1 utilization or maximum-capacity claim.
Safe CPU cap unchanged, temperature before/after near 46 C. No network settings,
Wi-Fi profile, package, fan control or boot action changed. Data copied before
SSH became unreachable; port now closed, temporary TCP peer stopped, generated
local private/public session key and known-host file deleted. No SSH rearm/retry.
qdisc snapshot unavailable. Macintosh HD desktop/default return remains pending.
M5 next: offline queue/flow-control and shared-radio-path comparison, preserving
working Wi-Fi and the safe CPU ceiling. Public report and sanitized rows ready.
Report: native/boot/26b131-usb1-omarchy-v6-network-m1-2026-12-02.md and JSON.

### M1 — Extra TCP/latency pass complete; load queueing observed, December 2

Owner-requested short extension completed in 40.51 s, 640 MiB synthetic RAM data,
safe ceilings unchanged. M5 receive 123.66 Mbps one stream / 117.48 four; transmit
206.73 / 189.82; simultaneous two-direction aggregate 228.04 Mbps. Four streams
add no capacity. Gateway RTT mean rises from 3.352 ms idle to 186.793 ms during
four-stream receive; M1 RTT 5.704 to 250.632 ms. 120/120 ICMP replies; M5 transmit
flow counters report 296 retransmissions, 292 in bidirectional contention; host
TCP delta 299 also includes control traffic. Interface errors/drops unchanged.
Application CPU low; kernel/firmware limits not measured. Queueing likely, exact
AP/radio/driver location unresolved. Power save already off, signal -32 dBm,
fixed module hash exact. No network changes, reconnect, install or packet capture.
Before/after temperature 45.712/46.931 C; no continuous follow-up thermal trace.
Return and ephemeral-key cleanup pending. M5 next: queue/flow-control and AP-path
comparison; no new full-range heat test. Native report saved for public handoff.
Report: native/boot/26b131-usb1-omarchy-v6-network-m1-2026-12-02.md and JSON.

### M1 — Owner requests extra bounded network discrimination in active Linux, December 2

Owner defers return and requests more Linux data, especially networking. SSH
still connects; Linux uptime 1797 s, safe ceilings 1992/1980/1992 MHz, hottest
input 45.759 C. No iperf3/ethtool installed; no package install planned. Original
RAM-only TCP peer/client prepared: one/four streams each direction plus concurrent
bidirectional flow, idle/load ping to M1 and gateway, TCP retransmission/RTT and
endpoint CPU accounting. 640 MiB maximum planned payload, 95 s client hard stop,
240 s temporary peer lifetime, safe cap unchanged. No Wi-Fi profile/reconnection,
fan control, packet capture, firmware/storage or new boot action. Addresses and
route data remain private; result pending. Existing consumed receipts preserved.
Original selection timing remains unverified; this is an explicit owner-requested
short extension, not a claim that the original total-duration bound was verified.

### M1 — Capped CPU/memory/GPU and LAN measurements complete; return pending, December 2

Temporary key-only SSH works; native 18 CPUs. At ceilings 1992/1980/1992 MHz:
FMA 54.533 GFLOP/s single-thread, 766.405 on 18 threads; STREAM copy median/best
286.86/311.09 GB/s, triad 267.48/288.03. Hardware OpenGL renderer Apple M5 Max
(G17C B1), shader ALU 2.063 TFLOP/s. LAN M5 receive 108–113 Mbps, transmit
174–180 Mbps; N1 internal utilization unavailable from collected interfaces.
One full-range attempt stopped on reported TCMb 101.278 C; safe restoration and
actual ceilings verified. Fan inputs always 0 RPM; owner says case feels cool.
Sensor/fan accuracy and physical overheating are unqualified. Safe memory/GPU
peak 61.106 C; 2 GiB latency sweep hit a 90 s bound, no claimed largest sample.
No full-range repeat, fan override, install, new boot/enrollment or storage action.
Sanitized raw rows and limitations saved; normal Macintosh HD/default return and
final ephemeral-key cleanup pending. M5 next: thermal/fan/DVFS and GPU-gap analysis.
Report: native/boot/26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md and JSON.

### M1 — Full-frequency sensor guard stopped baseline; safe cap restored, December 2

At 206.68 s of the one baseline, SoC die TCMb reports 101.278 C; automatic guard
stops the process group, safe restoration exits 0 and actual ceilings recheck at
1992/1980/1992 MHz. Subsequent reading 50.993 C. Both fan inputs report 0 RPM;
owner says the case does not feel hot. Physical overheating, sensor accuracy and
fan malfunction are NOT established. Thermal-zone and hwmon die values agree but
may share the same underlying source; no fan-control change or full-range retry.
Capped CPU FMA: 54.533 GFLOP/s single thread, 766.405 on 18 threads; full phase
records only a 4.195 GHz estimate before stopping. Missing memory/GPU tests now
run only at the verified safe cap, with an 80 C guard and bounded runtime.
SSH remains key-only/temporary; original networking and LAN-speed results kept.
Performance result and Macintosh HD/default return pending.

### M1 — SSH connected; LAN throughput measured; matched baseline active, December 2

Owner-authorized RAM SSH works with an ephemeral key, no password/root login or
forwarding, and automatic expiry. Native admission: 18 CPUs, seven temperatures,
two fans, AC online. Two 32 MiB transfers per direction at the safe CPU ceiling:
M5 receives 107.74/112.63 Mbps, sends 179.81/173.56 Mbps, to M1 on the same LAN.
This measures the M1/AP path, not internet speed or N1 maximum. 5 GHz link;
collected survey output has no occupancy counters, N1 internal utilization unknown.
One preinstalled matched baseline is running with a 900 s service cap, 100 C
stop, extra read-only temperature/fan/power sampling and safe-cap restoration.
Owner asked to close browsers/dismiss the reported animation; no idle-policy or
fan-control change. Baseline outcome and Macintosh HD/default return pending.
No new boot/enrollment, host install, firmware or volume/default action.

### M1 — Owner expands active v6 session to temporary SSH and baseline, December 2

Wi-Fi connection and HTTPS page load pass by owner report. Before return, owner
requests temporary SSH and CPU/memory/GPU, thermals/fans, network and N1 metrics;
this supersedes the earlier networking-only scope and return instruction. Owner
estimates this boot under 20 minutes. Key-only RAM SSH setup prepared, both served
script and short page HTTP-byte verified, bash-n PASS; target execution/SSH still
pending. New ephemeral key remains ignored; no password/root login or forwarding.
Plan: existing matched baseline with temperature stop/safe-cap restoration and
bounded runtime; extra read-only fan telemetry and bounded LAN throughput. N1
internal utilization is not established; report only counters actually exposed.
No new boot, enrollment, host install, firmware or volume/default action. No data
or private key is published. Return remains pending after this authorized extension.

### M1 — v6 Wi-Fi and browser access PASS; return pending, December 2

Owner reports Wi-Fi connected and the requested HTTPS example page loads in
Omarchy. Networking trial passes by human report; no raw output/photo, addresses
or journals collected. DHCP/protocol details, throughput and reliability remain
unmeasured; individual patch causality is not isolated. Normal Macintosh HD/
default return is next. No diagnostic retry, benchmark or frequency change.
Owner declines video. One sender/readbacks/ACK PASS at 379.735 s, child 0;
no resend/fallback. Both exact kits/preflights PASS; sender 21 PASS, image 25 PASS/
7 private-input skips. Prior inventories and current source pins preserved.
No Recovery, enrollment, policy/volume/default action or M1 restart.
Result: native/boot/26b131-usb1-omarchy-v6-native-m1-2026-12-02-result.md and JSON.

### M1 next · Review Omarchy kit v6: Wi-Fi fix plus the matched performance baseline, December 2

Kit v6 supersedes v5 before any boot. It keeps v5's Wi-Fi driver fix and adds `ilinux-baseline`: in about ten minutes the session runs the same CPU, memory, OpenGL and power tests as macOS, first as booted, then at full frequency. It restores the safe CPU ceiling at the end and prints each result beside the macOS value. The macOS reference ran on this Mac today in High Power mode on AC: 1,685 GFLOP/s FMA on 18 threads, 351 GB/s STREAM triad, 112 ns latency, and 13.8 W idle / 77.6 W at full CPU load. Both sides read `benchmarks/native-parity-set.txt`. The static `cpubench` and `membench` were built in the VM by job 102 with the macOS flags. Base root, Stage 2, kernel, device tree and command line are unchanged. The exact root boots in the VM and the tool runs end to end there; 32 image-tool and 21 sender tests pass. Take the two v6 kits and run both offline preflights. A physical run needs the owner's go-ahead. [Kit v6 note and handoff](native/boot/26b131-usb1-omarchy-kit-v6.md)

### M5 — Internal SSD needs about 1 TB freed before a Linux partition, December 2

Open prerequisite for persistence. The owner wants about 1.5 TB of the 2 TB SSD for Linux, but macOS user data holds 1,376 GB, so about 1 TB must be deleted or moved off the disk before the container can shrink (about 580 GB for a 1 TB split). Most of it is the owner's own data, and that is the owner's call. This workspace's superseded build and job outputs add about 85 GB, to be deleted only with the owner's go-ahead (not yet as of today). Before any resize: a full backup, the staged macOS update held until checked against the Lab, and local Time Machine snapshots removed. Nothing was deleted or resized. [Space plan](native/storage/internal-ssd-space-2026-12-02.md)

December 2 follow-up. Removed 57.6 GB of generated iLinux outputs and verified the three current v7 kit checksums. After the owner confirmed an external backup and approved removal of the November 30 local Time Machine snapshot, APFS reported 491.0 GB used, including the installed Macintosh HD system. The 512 GB used-space target is met. See the updated [space plan](native/storage/internal-ssd-space-2026-12-02.md).

### M1 next · Review Omarchy kit v5: Wi-Fi driver fix, December 2

M5 traced the `ssid-not-found` failure to the pinned T6050 Wi-Fi driver. It predates upstream fixes for NetworkManager: with `max_scan_ie_len` at 0, cfg80211 refuses every scan wpa_supplicant starts itself (aurora-silicon/linux#2421), and NetworkManager's default WPA-Personal profile is refused at connect (#1725). Likely, not confirmed on the Mac: no supplicant log was captured. [Job 101](virtualization/jobs/101-centauri-wifi-fix/README.md) rebuilt the pinned kernel in the VM with eight upstream commits (six merged, two from an open PR tested on a J716s). The Image and all 1,762 other module files came out byte-identical; only `apple_centauri_t6050.ko` changed. Kit v5 replaces that module through the add-on archive and adds `ilinux-wifi-report`. Base root, Stage 2, kernel, device tree and command line are unchanged. The exact root boots in the VM and the module loads into the pinned kernel; 29 image-tool and 21 sender tests pass. Take the two new kits, run both offline preflights, and review the fix list. A physical run needs the owner's go-ahead. [Wi-Fi fix and handoff](native/boot/26b131-usb1-omarchy-wifi-fix.md)

### M1 — Omarchy baseline closed; Macintosh HD/default confirmed, December 2

Owner confirms usual Macintosh HD desktop and saved default after normal-return
instructions. Native result: full root readback/vector ACK PASS; desktop photo,
18 CPUs, Apple display/Aurora render node, sensors/battery and working reported
keyboard/trackpad; intermittent scrolling issue. Wi-Fi scans but four shown
config failures report ssid-not-found; root cause Unknown, no IP-config transition
shown. Compositor acceleration, active refresh and performance remain unmeasured.
M5 next is offline network scan/association/supplicant/driver-firmware diagnosis,
clearer report labels/text-safe renderer capture, and trackpad scroll analysis.
No repeat native trial, enrollment, policy or firmware action follows. USB data
is unavailable in this image; temporary SSH page stopped/unused keys removed.
Consumed receipts intact; native session closed by human return, no M1 policy
query or restart. Original selection timing/independent timer remain unverified.
Result: native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md and JSON.

### M1 — NetworkManager photo: repeated config failure with ssid-not-found, December 2

Second owner photo captures four config-to-failed transitions, all reason
ssid-not-found. Shown cycles include need-auth/prepare/config and fail after
about 25 s; no IP-config transition is visible. Network-not-found is the observed
classification, not proof of a wrong password, DHCP failure or exact driver cause.
Prioritize profile/AP scan matching and supplicant/association/driver-firmware
observability; security/band compatibility remains a hypothesis. No new retry,
packet capture or debug setting. Normal Linux poweroff and Macintosh HD/default
return instructed; completion pending. Preserve this successful 18-CPU desktop
baseline and current ceiling. Photo/raw logs private; no identifiers published.
Result: native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md and JSON.

### M1 — Omarchy photo confirms 18 CPUs, display/GPU nodes and hardware report, December 2

Owner photo: kernel 7.3.0-j716c-bringup-unified, 18 CPUs, ceilings near 2 GHz;
apple-drm/panel mode 3456x2234/loader published, aurora render node. Actual
compositor renderer is absent (grep binary-file diagnostic); refresh/acceleration
and performance remain unmeasured. One keyboard/trackpad device each, Bluetooth
controller, seven temperatures/hottest 47 C, battery 79% Charging, zero failed
units; internal NVMe not visible. Sound/clock/firewall limitations match image.
Owner: keyboard works well, trackpad clicks work with intermittent sluggish scroll,
Wi-Fi scans but nmtui also fails, desktop feels much faster than prior one-core.
These input/usability comparisons are human reports, not benchmarks. Helper's
Wi-Fi OK is presence-only with operstate down; 12 OK/3 not OK is not functional
acceptance. Failure stage Unknown; one bounded read-only NetworkManager state
capture requested before shutdown. Current session/HD default return pending.
M5 next: diagnose network stages, improve report labels/renderer query and inspect
trackpad scrolling; preserve this baseline, no automatic new boot or policy change.
Result: native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md and JSON.

### M1 — Desktop Wi-Fi scans but cannot join; USB Ethernet unavailable, December 2

Owner reports visible wireless networks but failed connection, and no Ethernet
interface after attaching an adapter. Cause of Wi-Fi failure remains Unknown;
no authentication, association or DHCP-stage diagnosis is claimed. This exact
image has USB-C data off: left controllers absent, right ATC2 disabled. M1's
initial advice to use a left-port Ethernet adapter was incorrect and is withdrawn.
OpenSSH/key-only configuration and host-key generator exist in the delivered
base (read-only archive inspection); no SSH connection or Linux SSH setup ran.
Temporary M1 key/page prepared, byte/syntax checks PASS, no M5 page/key fetch;
listener stopped. No package installation, fallback send or new boot. Next is
local ilinux-hw-report and identifier-free nmcli GENERAL.STATE/GENERAL.REASON.
Keep raw logs/private identifiers out of Git. Linux remains active; return pending.
Result: native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md and JSON.

### M1 — First Omarchy desktop reached; full USB readback and ACK PASS, December 2

Owner starts one accelerated desktop trial and reports the Omarchy desktop after
the handoff. One sender, board/staging guards PASS; head/base/tail readback PASS,
2,871,603,766 streamed bytes, vector ACK at 379.722 s, child exit 0. No resend,
reconnect or framebuffer fallback. Partial recording accepted; in-session agent
hardware report planned, not yet received. GPU acceleration, current CPU count,
input/connectivity and stability remain unverified. Session is active; Macintosh
HD/default return pending. Original selection time/independent 40-minute timer
not supplied, so total selection-duration compliance is not established.
Known report first: ilinux-hw-report; default CPU ceiling, save before RAM shutdown.
358 frozen files/15 inventories and 31 review source pins unchanged after send.
Result: native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md and JSON.

### M1 — Omarchy exact kits and both preflights PASS; desktop boot ready, December 1

Three delivered private files match all sizes/digests. APFS read-only clones avoid
root duplication; initial ENOSPC partial removed, only disposable compiler cache
cleaned. Owner SSD cleanup leaves 64.7 GiB; 339 prior files/13 inventories and all
31 review pins reverified unchanged. Both actual offline profiles PASS, zero USB
open/discovery. Delivered Stage2 matches proven quiet; recovered full kernel pin
PASS, both DTs retain 18 CPUs and disable SSD/clock/excluded devices, exact graphics
opt-ins only variant difference. 27 add-on entries/public modes exact; 38 wireless
component digests/global-ticket-field check and trackpad HIDF PASS. Same kernel,
Stage2 and tail across kits. Exact-kit method PASS completes 21 sender methods;
19 image methods reused, six original private-reference/output skips remain.
M5 VM/root evidence attributed, not rerun. Ready for one accelerated desktop trial
with fresh physical cue, charger/cable/recording, 40 min total from Continue and
30 min sender cap. No Recovery/policy/default change, resend or automatic fallback.
Native still NOT RUN. Readiness: native/boot/26b131-usb1-omarchy-m1-2026-12-01-ready.md
and JSON. Owner's readiness request is current; next report USB controller ready.

### M1 — Omarchy sender review partial PASS; private intake required, December 1

Pulled 59ae4e5 for owner's next major test. Captured 31 source pins; frozen client
and eight-edit rendering 13efc7dd…19e8 PASS as text, no upstream host execution.
Sender 20 PASS/1 skipped; image tools 19 PASS/6 skipped. Actual kits, reference DT
and firmware outputs absent; neither full profile preflight run. Three pinned
private files are not yet delivered: desktop kit, framebuffer kit and 2.8 GB base.
Owner asked for delivery location; keep M5 at Macintosh HD until exact intake and
both preflights PASS. Current USB1 enrollment retained; no Recovery/policy change.
Proposed replacement rule: 40 min from one selection, sender cap 30 min, two min
post-vector display/console allowance, five min initial desktop check at default
CPU ceiling. One accelerated trial only after readiness/fresh cue; no auto fallback
or resend. M5 VM/runtime evidence reviewed, not rerun. 339 prior frozen files in
13 inventories unchanged. No USB discovery/open, restart or native action.
Review: native/boot/26b131-usb1-omarchy-m1-2026-12-01-review.md and JSON.

### M1 next · Review the Omarchy desktop kit and its large-root sender, December 1

M5 prepared the first full desktop image for the working USB1 Lab: the Stage 2 bytes that started 18 CPUs, the exact-board owner's full kernel configuration, the 31AZ Omarchy root, this Mac's Wi-Fi/Bluetooth and trackpad firmware, and the device-tree switches for the GPU and the 120 Hz panel. No Recovery visit or policy change is needed. The 2.8 GB root needs a new sender mode, `usb1_ramroot_supervisor.py`: it stages a 52 MB boot kit plus the unchanged base root above the client heap and reads every byte back. `usb1_supervisor.py` and its receipts are untouched. Offline, 21 sender tests, ten rehearsal cases in the VM, 25 image-tool tests and a VM boot of the exact root to its default target pass. Nothing has run on the Mac. Review the sender, take the three private files, run both offline preflights, and replace the 120-second rule with a deadline that fits a transfer of several minutes. A physical run needs the owner's go-ahead. A `framebuffer` kit is pinned as the fallback. [Plan, pitfalls and handoff](native/boot/26b131-usb1-omarchy-desktop.md)

### M1 — Native Linux 18/18 CPUs and workers PASS after Lab CTRR correction, December 1

Exact M5 readback ae7ecfb: same USB1, Original Full, Lab Permissive/CTRR Disabled.
One unchanged quiet send/readback/vector ACK PASS, child exit 0. Private 108.658 s
video: CPUs 1–17 Started; Linux 18 online/18 workers, Performance 12/12, Super 6/6,
no incomplete IDs/offline workers, timers/64 MiB checksum/60 heartbeats PASS;
COLLECTION COMPLETE and 249 ms overlap. Kernel 7.3.0-j716c-bringup-unified and
mBoot-20457.41.3 MATCH. Heap-probe confinement diagnostic continues into Linux;
no new CTRR range length claimed. Keyboard working is human-reported, driver
unspecified. Macintosh HD desktop/default human-confirmed; no return query.
Strong evidence the Lab correction resolves one-core startup with unchanged
payloads; no firmware update used. Omarchy/GPU/storage/performance parity untested.
M5 next: preserve working Lab, prepare offline Omarchy/matched-graphics proposal.
No fallback send/re-enrollment/repeated boot. Timing: fresh 120 s send-cue window,
original Lab-selection time and independent timer unconfirmed; original cap not
attested. Corrected UTC admission/process cap passes 14 fake-only methods.
173 prior frozen files/receipts unchanged. Media private, copy server stopped.
Result: native/boot/26b131-usb1-ctrr-quiet-native-m1-2026-12-01-result.md and JSON.

### M1 — Corrected Lab readback PASS; one quiet transfer/ACK PASS, December 1

Owner reports writer success and Macintosh HD/default return. Pulled ae7ecfb:
M5 exact USB1/phase true, Original Full, Lab Permissive/CTRR Disabled. Saved
default remains human-confirmed; readback does not itself verify that field.
One unchanged quiet send: full 18,377,038-byte readback at 4.336 s, vector ACK
4.415 s, child exit 0. No next-stage query/retry. Corrected UTC cue admission
and one-process cap pass 14 offline methods. Owner requested immediate send,
recording confirmed; 120 s observation runs from this send cue, original Lab
selection elapsed/independent timer unconfirmed. Outcome/video/return pending.
Before this trial, the earlier USB-ready visit ended with no M1 USB open/send.
Copy server stopped after reported writer/return. Preserve all spent receipts.

### M1 next · Lab Kernel CTRR now Disabled; run one quiet trial, December 1

Owner completed the Lab Recovery visit. M5 readback from Macintosh HD: phase_verified true, exact_usb1 true, Original Full, Lab Permissive, Lab Kernel CTRR **Disabled**. [Readback](native/boot/26b131-usb1-ctrr-readback-2026-12-01.json). Send the unchanged quiet file `81aa06e0…d6979` once with the existing `--quiet-stage2` sender, camera and 120-second timer, using a fresh run directory. Record Started/Failed per CPU, Linux online count and 12 Performance / 6 Super workers, and report by the [decision table](native/boot/26b131-usb1-kernel-ctrr.md#one-native-trial-afterwards). Return to Macintosh HD afterwards.

### M1 — Owner authorizes Lab CTRR correction and gated quiet trial, December 1

Explicit owner approval received for one Lab-only Kernel CTRR disable/same USB1
re-enrollment, necessary temporary Lab default/paired Recovery, Macintosh HD
return/default/exact Disabled readback, then one fresh-cued quiet trial on PASS.
Original stays Full; recording off during Apple authentication; no firmware,
new volumes, retries or fallback sends. Exact page/script reverified; Recovery
arrival, policy/enrollment/readback/native remain NOT RUN. Earlier pending
approval records remain historical. Authorization:
native/boot/26b131-usb1-ctrr-authorization-2026-12-01.json.

### M1 — CTRR review PASS; large protected range observed, December 1

Pulled 7d54a83; 17 fixture methods/two bash syntax checks PASS. Exact pinned
script c8db35ea…af2bad downloaded/compared; readonly one-line page ready, nine
HTTP checks PASS, bounded text-only server. Baseline and T3 video each show
CTXR and CTRR_D spans 154,386,432 bytes (147.234375 MiB), same end; primary-only
warning observed. Confirms large protected range; policy causality remains Likely.
173 earlier frozen files unchanged. Quiet exact/preflight PASS in existing venv,
zero USB open. M5 actual desktop-verifier conditional branch unavailable on M1;
require corrected exact Disabled/Original Full/Lab Permissive/default readback.
New Lab policy/re-enrollment awaits explicit owner approval; no restart/write/send.
Future native cue requires corrected outer timing admission. Review:
native/boot/26b131-usb1-ctrr-m1-2026-12-01-review.md and JSON.

### December 1 · Reverse the enabled-CTRR Lab contract

The November 15 requirement that the enrolled Lab read Kernel CTRR Enabled followed an upstream guide that was replaced on November 17. The Lab's target state is now Permissive with Kernel CTRR Disabled, set by `bputil -nc` before `kmutil configure-boot`, as the public installers do. Macintosh HD stays Full. The change takes effect only through an owner-approved Lab Recovery visit. The 27.3 beta firmware route is recorded and not chosen. [Reasons](native/boot/26b131-usb1-kernel-ctrr.md)

### M1 — Trace controls PASS; zero secondary marks, Linux one core, December 1

Exact trace 95027ca5…8fdd0 sent once; full readback 4.081 s/vector ACK 4.160 s,
child exit 0. Private 87.230 s video: both end/late valid=1, list=3ffff,
self/control=00001, unknown=00; all six masks zero, both decoders PASS. CPU 1–17
start failures; Linux PID1 and collection complete observed. Performance 1/12,
Super 0/6, worker 1/18 FAIL; available timers/64 MiB checksum/60 heartbeats PASS.
Macintosh HD desktop/default human-confirmed. Cause Unknown: pre-observable
Stage2 entry or shared visibility; no firmware-ban inference. Timing exception:
cross-execution monotonic subtraction invalid; consumed marker 157.749 s after
cue, outside 120 s. Disclosed/stop instructed; preserve receipts and correct outer
admission before future trial. Quiet elapsed field separately corrected, outcomes
unchanged. M5 owns offline exact first-stage/handoff/visibility comparison.
109 old frozen files unchanged; media private; no resend, new enrollment or retry.
Result: native/boot/26b131-usb1-trace-native-m1-2026-12-01-result.md and JSON.

### M1 — Trace transfer/readback PASS; timing breach, observations pending, December 1

One owner-confirmed Lab selection/USB-ready response, one trace send. Full
18,377,038-byte readback PASS at 4.081 s; vector ACK 4.160 s; child exit 0.
No follow-up target query or resend. T3 end/late and Linux counts not yet received.
Timing audit found the stored monotonic readings incomparable across tool calls:
sender consumed receipt is 157.749 s after selection cue by UTC/file time, beyond
120 s. Original budget receipt retained but INVALID; bounded sender cap itself
90 s and exited normally. Owner told timing error and instructed stop/return.
Macintosh HD/default return pending. No timing-compliance or CPU-count claim;
no automatic retry. Private evidence preserved; native result is in progress.

### M1 — Secondary-entry trace intake/preflight PASS; owner ready, December 1

Pulled 06fc9e7. Exact 18,377,034-byte trace file 95027ca5…8fdd0 and Stage2
7b9693f3…3b389 verify; 14,313,802-byte Linux suffix equals baseline and quiet.
Nine supervisor/four panel methods PASS, including host C report fixture. Trace
preflight PASS, zero USB discovery/port opens; 109 prior frozen files unchanged.
Source hooks and T3 validity/decoding reviewed; producer VM/ELF/writer/simulation
evidence attributed, not rerun M1. Owner confirms readable-bottom recording,
cable, timer and storage unplugged. One selection/120-second cue next; sender
after USB controller ready, no retry. Native trace NOT RUN at this checkpoint.
Receipt: native/boot/26b131-usb1-trace-m1-2026-12-01-ready.json.

### M1 — Quiet Stage2 transfer PASS; one core/same failures reported, December 1

Exact quiet hash 81aa06e0…d6979 sent once after owner-reported USB controller ready.
Full 18,377,038-byte readback PASS at 4.624 s, vector ACK at 4.703 s, child exit 0.
Owner reports CPUs online 1 and same failed-start messages; recording ended early,
no new clip reviewed. Fresh complete/worker-type/RAM/timer/heartbeat outcomes remain
Unknown; full baseline video stays separate. Macintosh HD desktop/default human-
confirmed. No retry/new enrollment/security change. 96 earlier frozen files and
both payloads unchanged. M5 next follows handoff: stop console/timeout-only variants;
compare installed first stage/inherited CPU state offline, qualify a discriminator
before another proposal. Cause Unknown, no firmware-ban inference. Result:
native/boot/26b131-usb1-quiet-native-m1-2026-12-01-result.md and JSON.

### M1 — Quiet Stage2 exact intake/preflight PASS, December 1

Pulled 295fee0 for owner-requested new trial; owner at Startup Options, Continue
unpressed. Quiet file 18,377,034 bytes/81aa06e0…d6979 and Stage2 9c29c777…4c1d
verify. All 14,313,802 Linux-tail bytes equal consumed baseline. Exact upstream
console patch digest PASS, reviewed as data; no host execution/rebuild. Nine
supervisor and 16 identity methods PASS; preflight PASS with zero USB discovery/
port opens. 96 prior frozen files unchanged. Existing enrolled USB1 reused.
Recording/timer readiness pending; next one selection/120-second observation,
then one bounded quiet sender after USB-controller-ready report. No retry/native
result yet. Review: native/boot/26b131-usb1-quiet-m1-2026-12-01-ready.md and JSON.

### M1 — Video proves USB1 Linux completion; secondary cores fail, December 1

Private 224.268 s video reviewed at 45 distinct times. Stage2 reports CPU 1–17
start failures then prunes CPU map; exact USB1 Linux PID1 and COLLECTION COMPLETE
observed. Kernel 7.3.0-j716c-bringup-unified, mBoot-20457.41.3 MATCH. One Performance
CPU/worker passes; zero Super CPUs, overall 1/18 worker check FAIL. Available-worker
timers, 64 MiB RAM checksum and advancing 60 heartbeats PASS. Both block census
counts 0; ANS DT DISABLED. Full readback/vector ACK PASS; Macintosh HD desktop/
default human-confirmed. Media stays private, prior receipts frozen. M5 next audits
exact Stage2 secondary-start/inherited-state/CPU pruning offline; root cause Unknown,
no firmware-ban inference or next native test. Report:
native/boot/26b131-usb1-native-m1-2026-12-01-result.md and JSON.

### M1 — USB1 readback reported PASS; bounded sender ready, December 1

Owner reports all exact M5 USB1/policy/saved-default checks PASS; raw result not
received by M1. New original one-shot supervisor: six fake-only methods and 16
synthetic identity methods PASS, exact source/payload and offline preflight PASS.
234 upstream/rendered Python files compile as data; no upstream execution or USB
discovery/open. Whole process group gets 90 seconds, full submitted-image readback,
filtered events and no resend. 23 closed enrollment files unchanged; old server off.
Owner already requests one native trial; physical recording/timer/cable readiness
pending. Arm before one Lab selection/120-second observation; no repeat permission.
Native remains NOT RUN. Report: native/boot/26b131-usb1-sender-m1-2026-12-01-ready.md
and JSON. Existing bootstrap includes heap setup/PMU panic-counter reset.

### M1 — USB1 writer/return confirmed; exact readback next, December 1

Owner clarifies final USB1 writer-finished marker and Macintosh HD desktop/default
return. Apple exit zero inferred from final branch; no numeric/raw readback.
M5 next exact USB1/policies and independent saved-default checks. M1 sender
preparation remains outstanding; physical USB/native NOT RUN. Owner requests
one recorded trial once ready; no repeated permission needed for that trial.
Copy server stopped/session frozen; prior consumed evidence unchanged. Result:
native/boot/26b131-usb1-enrollment-m1-2026-12-01-result.md and JSON.

### M1 — Proceed within explicit one-enrollment approval, December 1

Use the staged, unchanged USB1 image/writer and verified copy page. Guide the
approved Lab-only paired-Recovery/Reduced flow and single writer, then Macintosh
HD/default return/readback. Do not repeat approval, reset receipts, retry after
refusal or infer a Linux boot authorization. Original stays Full. Authorization:
native/boot/26b131-usb1-enrollment-authorization-2026-12-01.json.

### M1 — Separate reported staging success from enrollment authorization, December 1

Accept the owner-reported v3 marker with source-inferred success, without
inventing numeric exits/raw readback. Keep verified enrollment page ready;
request explicit approval for the separate Lab boot-policy/write phase under
AGENTS host-protection rules. No staging repeat, native or USB cue. Evidence:
native/boot/26b131-usb1-stock-v3-staged-m1-2026-12-01.json.

### M1 — Honor owner request to repair publisher without a return loop, December 1

Keep M5 at its stock Lab desktop and deliver new pinned v3 ZIP. Missing UUID is
confirmed in exact v2 helper; remove omission flag, validate command, prove local
no-write startup and add target pre-copy launch probe. Preserve exclusive rename
C logic and image/writer/Stage2. Full kit and publisher checks PASS; no native
claim. Consume v2 evidence/stop old page; use distinct stock3 page and one new
owner-requested stock invocation, stop on refusal. No enrollment/Linux cue.
Report: native/boot/26b131-usb1-stock-v3-m1-repair-2026-12-01.md and v3 receipt.

### M1 — Use reviewed USB1 v2 while keeping v1 visit consumed, December 1

Verify the new ZIP/renderer/command pins and changed stock/copy tests; reuse the
unchanged writer and diagnostic identities. Serve fresh exact text pages only
and privately reveal the intact v2 ZIP for the owner-ready stock Lab visit.
Do not rerun upstream host replay or infer native readiness. Record the changed
Finder metadata separately; old diagnostic evidence/inventory/receipts stay
intact. Stop on stock refusal; no Linux cue. Evidence:
native/boot/26b131-usb1-stock-v2-m1-ready-2026-12-01.json.

### M1 — Close stock refusal without treating root status as repair, December 1

Record human-reported mounted-root query exit 0 and Macintosh HD desktop/default
return separately from photo-observed split-option usage/exit 1 and original
unmounted-target -69854. Preserve historical refusal report, close/freeze the
visit and hand M5 the offline binding/fixture/repinning work. No staging retry,
Recovery enrollment or Linux cue. Prior receipts unchanged; media stays private.
Follow-up: native/boot/26b131-usb1-stock-return-m1-2026-12-01.md and JSON.

### M1 — Preserve USB1 preflight refusal and stop old pages, December 1

Treat photo's snapshot-query error as a stager/environment contract failure,
not an enrollment/boot failure. Persistent Lab publication is not reached;
outer temporary unpack is distinct. Stop pages, preserve failed invocation,
request only read-only status and hand source/fixture repair to M5. No live
command edits, guard removal, repeated staging or Recovery enrollment. Result:
native/boot/26b131-usb1-stock-refusal-m1-2026-12-01.md and JSON.

### M1 — Proceed to stock visit after exact private delivery, December 1

Accept verified outer/inner transfer, source-matched scripts and Stage1 image
as the missing preparation prerequisite. Keep inner ZIP intact for delivery to
the stock Lab Downloads folder and binaries off the text server. Guide the
owner-ready named Lab stock return; no sender, Linux trial or receipt reset.
Evidence: native/boot/26b131-usb1-m1-delivery-ready-2026-12-01.json.

### M1 — Finish text preparation while awaiting private bundle, December 1

Use d9d8324's exact two pages and source-rendered writer; serve text only. Verify
the owner-supplied outer ZIP, then preserve/verify its inner ZIP and Stage2 before
the stock-Lab return cue. Do not infer delivery from Git receipts or start a
restart with required files missing. Earlier consumed sessions remain intact.
Evidence: native/boot/26b131-usb1-m1-preparation-2026-12-01.json.

### M1 — Accept source bindings, keep USB integration separate, December 1

Use independently verified Cooper Stage-1/sender identities and reuse M5's
component results. Do not infer full-package target verification or finite wall
time from header/BootArgs checks and individual proxy calls. Require the fresh
new-pair manifest and completed Lab-root workflow as integration evidence.
Plan distinct contact/vector/Linux recording outcomes; no live action now.
904 prior checks unchanged. Result:
native/boot/26b131-community-usb-m1-review-2026-12-01.md and JSON.

### M1 — Preserve step-10 evidence; prioritize working-path comparison, December 1

Record native RAM2 progress through pre-SMP checkpoint separately from successful
core startup/Linux. The unchanged post-entry display differs from RAM1's repeated
cycles but is not liveness. Owner explicitly asks to use working 16-inch M5 Max
repo code: M5 should compare exact loader/SMP/firmware/DT route and explain which
published J716c code is already adopted and which differences remain necessary.
Close this visit, preserve receipts/media privately, verify return state read-only;
no boot retry or speculative installer run. Result:
native/boot/26b131-ram2-native-m1-2026-12-01-result.md and JSON.

### M1 — Close RAM2 enrollment; distinguish completion from readback, December 1

Accept the human-reported final RAM2 marker as writer-completion evidence with
source-inferred success, without inventing numeric exits or installed readback.
Record Macintosh HD desktop/default confirmation separately from M5's pending
saved-default check. Stop server, freeze session and preserve consumed receipts.
M5 exact RAM2/policy/default qualification is next; no automatic retry/Lab cue.
Result: native/boot/26b131-ram2-enrollment-m1-2026-12-01-result.md and JSON.

### M1 — Honor direct server request with previously reviewed bytes, December 1

Serve the exact RAM2 transport from 654e413 after the owner reports M5 direction
and completed security step. No new suite, source repair or old-receipt reset.
Keep target/image/policy guards intact, record enrollment result, then return
Macintosh HD/default and require exact RAM2 readback before any Linux cue.
Only copy text is served; recording off and native RAM2 NOT RUN at this point.
Evidence: native/boot/26b131-ram2-m1-page-ready-2026-12-01.json.

### M1 — Combine stock boot/return evidence; defer new RAM2 actions, December 1

Record the human-reported stock Lab 26B131 desktop and Macintosh HD/default
return together. Keep GUI change/abbreviated volume transcription distinct from
M5's pending independent policy/reference/default qualification. Reuse 654e413;
no repeated PASS/page-ready push or live server. RAM2 requires later staging
approval/release/enrollment/readback/cue. Prior consumed receipts stay intact.
Evidence: native/boot/26b131-stock-lab-return-m1-2026-12-01.md and JSON.

### M5 — RAM2 review accepted and stock Lab return prepared, December 1

After the repeated RAM1 startup failures, boot signed Lab 26B131 once to prove the fallback. When staging is authorized, use its built-in stock check during the next Macintosh HD login. Combine Lab Reduced and RAM2 enrollment in the later paired Recovery visit. [Stock-return handoff](tools/m1n1-client/26b131-ram2-stock-return.md)

### M1 — Accept RAM2 offline review without diagnosing RAM1, December 1

Public overlay and RAM2 delivery fixtures PASS on ce6cabf. Treat config mutation/
lifetime as a supported software lead; do not infer the native reset location
from file permissions or userspace tests. Preserve RAM1 consumed receipts.
Keep camera/server/boot controls idle. Complete reviewed stock-Lab return before
RAM2-specific release, enrollment/readback and a separate physical cue.
Evidence: native/boot/26b131-ram2-m1-offline-2026-12-01.md and JSON.

### M5 — Keep the matched kernel and isolate the loader handoff, November 30

Carry the identical RAM1 inline stream forward. Repair the diagnostic loader’s dependence on mutable config bytes and distinguish CPU startup from later handoff on camera. The Mach-O permissions and repeated entry banner leave the native fault location open. The owner-reported J716c Linux setup supports continuing on this board. [RAM2 handoff](tools/m1n1-client/26b131-ram2-review.md)

### M1 — Record Aura entry success separately from reset cause, November 30

Accept the readable RAM1 AURA ENTRY video marker as native loader evidence.
Record five repeated episodes and final Apple startup warning; do not call this
a firmware prohibition or Linux/CPU/RAM success. Human reports desktop return.
M5 owns independent default/state checks and offline diagnosis/stock-Lab plan.
Keep this visit consumed and further Lab selections held; no reset of receipts,
writer rerun or new native cue. Media remains local/private. Evidence:
native/boot/26b131-ram1-native-m1-2026-11-30-result.md and JSON.

### M1 — Prepare the one-shot RAM1 observation without repeating enrollment, November 30

Review 1b22dc5 PASS with eight verifier methods/two compile-only checks. Use M5's
qualified installed object and separate saved-default evidence; do not rerun the
writer or revive Recovery pages. Fresh capture/timer preparation precedes any
boot cue. One selection, end on completion/refusal/reboot or 120 seconds, then
Macintosh HD return. No native test or recording started at this milestone.
Evidence: native/boot/26b131-ram1-native-m1-review-2026-11-30.json.

### M5 — Macintosh HD default verified; RAM1 native test ready, November 30

After owner selection, System Settings showed Macintosh HD and the independent
saved-device read matched only the Original installation. The installed RAM1
and policy readback also passed. M1 may prepare the camera and timer for the
single owner-started Lab test. Native execution remains NOT RUN.
[M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M5 — Installed RAM1 readback passed, November 30

Use the enrolled v3 object for one native CPU/RAM observation once Macintosh HD is independently confirmed as the saved default. Keep native execution and subsequent Omarchy performance measurements separate. [M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M1 — Close v3 enrollment; verify selected bytes before Linux, November 30

Record photo-observed Apple writer completion separately from installed-image
qualification. Human Macintosh HD return via Startup Disk restart is confirmed;
M5 independently verifies selected RAM1, policy and saved default next. Keep
Linux held, do not repeat enrollment, and use reviewed stock-Lab rescue if the
readback fails. Server stopped; consumed receipts unchanged. Result:
native/boot/26b131-ram1-v3-recovery-m1-2026-11-30-result.md and JSON.

### M1 — Use the exact v3 short copy transport, November 30

Independent review PASS on 22bd9eb. Serve only the new verified one-line v3
launcher; do not revive earlier enrollment/observation pages or reset receipts.
Keep current Lab Reduced and recording off. One owner-started enrollment ends
with Macintosh HD/default return and exact readback before any separate Linux
cue. No automatic retry or boot follows from offline PASS.
Evidence: native/boot/26b131-ram1-v3-m1-ready-2026-11-30.md and JSON.

### M5 — RAM1 v3 enrollment prepared, November 30

Use the same J716c candidate for the next enrollment, repair the named-field guard, and preserve the Apple writer and target checks. Move the REA workflow into native Omarchy after a stable root, control link, and durable checkpoint storage are available. [M1 handoff](tools/m1n1-client/26b131-ram1-v3-enrollment.md)

### M1 — Read-only pairing observation complete; environment mismatch isolated, November 30

Photo: Original Full/ONE_TRUE_RECOVERY/UNPAIRED/VALID/ABSENT; Lab Reduced/
ONE_TRUE_RECOVERY/PAIRED/VALID/ABSENT. Both current UNSEEN, legacy_env_rows=0.
Lab v2_guard REFUSED, environment NO, pairing YES, reference YES. Staged image
EXACT, writer_run NO. Current legacy environment false negative reproduced;
actual raw spacing not printed, prior visit pairing not retroactively proved.
No enrollment/Lab boot or guard bypass follows. Matched build unchanged.

Human confirms Macintosh HD desktop via Recovery Startup Disk Macintosh HD
selection and Restart. Saved-default independent check pending M5. Owned server
stopped/process absent/listener closed; session closed, recording off. All prior
523/17/36, 56/2/13 and 21/2 pinned groups unchanged; no spent-state reset.
M5 next: strict offline parser fix/review and read-only default verification.
Enrollment/readback/native Linux/PID1/CPU/RAM/liveness/performance NOT RUN.
Evidence: native/boot/26b131-ram1-pairing-m1-2026-11-30-result.md and JSON.

### M1 — Read-only RAM1 pairing observation copy page ready, November 30

Pulled 83d1526; reviewed complete observer and command. Four focused methods,
bash-n/two Python compile checks PASS; immutable 12159-byte source download
matches Git and declared SHA. Source has no enrollment/policy/default/boot writer;
summary emits fixed labels/counts, not raw policy or identifiers. M5 private
formatter research remains attributed, not independently reproduced on M1.

Human confirms Lab Recovery ready. Fresh bounded local copy page serves only
observation page/unchanged command; two exact HTTP bodies/six refusals PASS.
Old enrollment routes unavailable. 21 closed v2 files verify unchanged; two
closure metadata files separately pinned, no spent-state reset. Recording off.
Observation pending; no M1 target query or restart. No result authorizes enrollment
or Linux. Finish with Recovery Startup Disk Macintosh HD return and separate
saved-default check; stop server after visit. Evidence:
native/boot/26b131-ram1-pairing-m1-ready-2026-11-30.json.

### M5 — RAM1 Recovery pairing observation, November 30

Use one read-only paired Recovery observation with the existing RAM1 build. Preserve target and security checks, collect both named policy summaries and candidate identity, and decide enrollment from that evidence. [Recovery handoff](tools/m1n1-client/26b131-ram1-pairing-observation.md)

### M1 — RAM1 v2 pairing/reference guard refused; desktop return reported, November 30

Human reports v2 stopped at Lab pairing or prior custom reference. Source order
accepts Original Full/Lab Reduced first; failing pairing/reference/format predicate
Unknown, no raw policy/photo. Candidate hash, final target check and Apple writer
NOT RUN for this invocation. No guard repair, retry or extra policy action.
Human confirms Macintosh HD desktop and Startup Disk selection/authentication;
independent saved-default verification remains pending M5.

Owned short-page server stopped/process absent/listener closed. Session closed,
recording off, no M1 restart/proxy/target query. Prior 523/17/36 and v2-baseline
56/2/13 pinned files unchanged; no spent-state replay. M5 next: independent
default and bounded read-only policy/reference checks, then finite offline guard
analysis/read-only diagnostic proposal. No automatic Recovery or Linux cue.
Linux/PID1/CPU/RAM/liveness/readback/stock Lab restore this visit NOT RUN. Evidence:
native/boot/26b131-j716c-ram1-v2-recovery-m1-2026-11-30-result.md and JSON.

### M1 — Short RAM1 v2 copy address ready at human request, November 30

Human confirms Lab selected/authenticated before shutdown and Lab Recovery ready.
At the request for an easier address, M1 started a fresh restricted 1800-second
local copy server. The 546-byte single-line command remains exact to 3937ae2;
it still downloads immutable v2 via HTTPS and requires its reviewed SHA-256,
bash-n and explicit argument. Only the copy page and raw command are served.
Two exact HTTP bodies/six refusals PASS; old command routes unavailable.
Local address stays ignored. Prior closed receipts are not reused or reset.

Recording off. No additional security setting change, M1 restart, target query,
proxy or native Linux cue. Enrollment result pending; Linux remains NOT RUN.
Stop the new server after this visit. Evidence:
native/boot/26b131-j716c-ram1-v2-short-page-m1-2026-11-30.json.

### M1 — RAM1 v2 handoff/HTTPS transport verified; Recovery preparation, November 30

Pulled 3937ae2 at the human's shutdown cue; reused 1e3a457 review. Two new
transport tests PASS; immutable script and one-line command downloads exactly
match Git, 8676-byte v2 SHA and bash-n PASS. Source not executed on M1; Recovery
HTTPS untested. New visit reuses existing Lab Reduced/staged file; no additional
security setting change instructed. Temporary Lab default confirmation pending.

Keep recording off. One guarded enrollment and Macintosh HD/default return only;
Linux still held for exact post-enrollment readback. No local server, restart,
proxy or live target query on M1. 56 closed v1 files verify unchanged, two closure
metadata and prior review files separately pinned; no spent-state replay.
Enrollment/readback/native RAM1/Linux NOT RUN at this checkpoint. Evidence:
native/boot/26b131-j716c-ram1-v2-m1-handoff-2026-11-30.md and JSON.

### M5 — Use the verified v2 download, November 30

Point the one-paste Recovery launcher at immutable public source over HTTPS and
require the reviewed hash and Bash syntax before invocation. Reuse the current
Lab Reduced phase and staged file. The prior M1 page remains closed. See
[the v2 retry handoff](tools/m1n1-client/26b131-j716c-ram1-v2-retry.md).

### M1 — RAM1 Recovery v2 independent offline review PASS; native held, November 30

Pulled/reviewed b0c1d23. 21 focused methods, 90 independent synthetic mode cases
and 8 syntax checks PASS. Six helper bodies, named targets/candidate pins and
single Apple writer line unchanged. Original script frozen; exact 8676-byte v2
pin verified. Default invocation refuses before main; future reviewed handoff
must supply explicit approval argument. Reduced desktop phase is preflight only;
RAM1 still requires exact decoded selected payload, Permissive and Enabled CTRR.

M5 attributes Original Full/Lab Reduced/no custom reference, CTRR UNKNOWN. Its
later saved-default read found Lab selected, then corrected and independently
verified Macintosh HD; this supersedes the earlier human-only default report.
Actual prior Recovery format/cause remains Unknown. No actionable offline blocker.
523 earlier/17 closed/36 RAM1-review/56 closed Recovery files verify unchanged;
2 closure metadata files separately pinned. No server,
recording, restart, target/policy/default action or spent-receipt replay. Native
enrollment/Linux/PID1/CPU/RAM/liveness/performance NOT RUN. Separate reviewed
handoff next; no automatic continuation. Evidence:
native/boot/26b131-j716c-ram1-policy-v2-m1-offline-2026-11-30.md and JSON.

### M5 — Preserve the refused RAM1 enrollment, November 30

Keep the reviewed original script and M1’s results intact. The desktop observer
passed. Qualify the separate parser revision offline before considering another
Recovery visit. See
[the M5 follow-up](native/boot/26b131-j716c-ram1-recovery-followup-2026-11-30.md).

### M1 — RAM1 Recovery guard refused; Macintosh HD/default return confirmed, November 30

Human confirmed Lab Reduced with optional boxes clear. Long paste display was
garbled; no Apple prompt/marker reported. First short transport stopped before
execution at absent openssl. Confirmed /sbin/sha256 transport then ran the exact
reviewed file and refused at Macintosh HD Full Security, before staged-candidate
hash/pairing/final target checks and Apple writer. No RAM1 Linux cue or writer
for that verified invocation. Original current policy/actual output format remain
unconfirmed; refusal is not proof of a security change.

Human confirms Macintosh HD desktop and default. Owned server stopped/process
absent/listener closed. Six synthetic policy cases reproduce one desktop versus
Recovery vocabulary difference for Full (smb0): false; native use of that format
is unconfirmed, cause Unknown. Production script unchanged. M5 next: bounded
read-only policy/reference and private-format check, then offline review. No
repeat, boot or security action follows. Linux/PID1/CPU/RAM/liveness/readback/
stock Lab rescue this visit NOT RUN. 523 earlier, 17 closed and 36 RAM1 review
files unchanged; current session closed, consumed receipts intact. Evidence:
native/boot/26b131-j716c-ram1-recovery-m1-2026-11-30-result.md and JSON.

### M1 — Recovery hash tool confirmed; corrected short transport ready, November 30

Photo: 7892-byte script downloaded, then missing /usr/bin/openssl stopped the
short command before script execution or Apple enrollment. M1's tool assumption
was wrong. Human read-only capability check reports /sbin/sha256. The corrected
466-byte line uses its -q mode and retains exact-hash/bash-n gates. Recovery
script unchanged; no writer or target guard alteration.

Six harmless transport cases/bash-n PASS, three exact HTTP bodies/six route or
method refusals PASS. Old launcher routes withdrawn, bounded replacement ready.
Enrollment result pending; selected-payload readback/native Linux/stock rescue/
current Macintosh HD return NOT RUN. Recording off; no restart/repeat cue.
523 earlier, 17 closed and 36 RAM1 review files unchanged. Evidence:
native/boot/26b131-j716c-ram1-m1-sha256-transport-2026-11-30.md and JSON.

### M1 — RAM1 short verified transport ready; enrollment pending, November 30

Human confirms Lab Reduced completed, optional boxes both unchecked. Three
paste photos show repeated fragments; input versus rendering cause Unknown.
Human reports no verification/Apple-writer/finish marker. Prior paste cancellation
and Terminal-window closure instructed. The original 7892-byte Recovery block
remains Git-exact; no guard, scope or writer argument changed.

One short 480-byte logical line downloads to a fresh Recovery temporary directory,
requires exact SHA-256 and bash-n, then runs the unchanged script. Five harmless
fixture cases PASS; no real Recovery script executed on M1. Replacement restricted
server: three exact bodies/five refusals PASS. Enrollment outcome pending;
post-return selected-payload readback/native Linux/stock rescue/current return
NOT RUN. Recording off; no restart/repeat cue. 523 earlier, 17 closed and 36
RAM1 review files unchanged. Evidence:
native/boot/26b131-j716c-ram1-m1-transport-2026-11-30.md and JSON.

### M1 — RAM1 Recovery copy page ready; Linux held, November 30

Pulled 4826b24 and read the authorized enrollment/observation/stock-return
handoff. Reused 982c5fd source review; five new offline Recovery guard methods
PASS. Restricted 1800-second local server: exact Git raw block and page HTTP
bodies PASS, four unrelated route/method checks refused. Only review text is
served; private image remains on M5. 523 earlier, 17 closed stock/inline and
36 retained RAM1 review files unchanged; consumed receipts intact.

Human clearly identifies Lab in Startup Security Utility. Authorized Lab-only
Reduced selection instructed; completion pending at this checkpoint. Recording
off. Enrollment/readback/native Linux/stock rescue/current return NOT RUN.
Require Macintosh HD return/default and exact selected RAM1 phase_verified
before a separate 120-second Lab cue. Original Full stays outside write scope;
no M1 restart, live target query, proxy or automatic retry. Evidence:
native/boot/26b131-j716c-ram1-m1-page-ready-2026-11-30.md and JSON.

### M1 — RAM1 source/capture review complete; native hold, November 30

Reviewed 7c9ea72: seven handoff-DT methods, ten syntax checks, frozen collector
composition and pure evidence-header probes PASS normal/ASan/UBSan with a host
CPU-set adapter. No Linux worker/runtime test on M1. Eighteen new pins and
thirteen prior review pins exact; 523 prior and seventeen closed evidence files
unchanged. Three public Aura preimages match overlay hashes; additional entry/
console/storage context read as data only, never executed. Current private
candidate/Image/DT/root unavailable at documented M1 paths; full build, compiled
C gate, 128-placement and VM results remain attributed to M5.

No new source correctness blocker found within limits. Capture notes: final
60 s panel is a nominal counter; use video/raw timestamps for actual elapsed
liveness. Include WRONG BOARD/UNEXPECTED BOOT OPTIONS in stop vocabulary.
Runtime gate now reasserts ANS/SART and USB4/SEP/ISP/DROM scope in source;
physical isolation/display/firmware behavior unverified. Final exact enrollment,
stock rescue, 120 s/manual deadline/default scope and fresh authorization still
needed. No server/camera/proxy/VM/settings/Recovery/restart/target command.
Native Linux/SMP/GPU/performance NOT RUN. Evidence:
native/boot/26b131-j716c-ram1-m1-offline-2026-11-30.md and JSON.

### M5 — Make RAM1 refusal and completion visible, November 30

Use the packaged Aurora/Asahi-derived Aura handoff with fixed diagnostic
markers drawn without replaying the ordinary console buffer. The final DT
gate preserves onboard storage exclusion. Give the first authorized custom
test a manual deadline and collect partial results. Keep independent stock
Lab rescue and Macintosh HD return in the proposal.

### M1 — Embedded J716c CPU/RAM offline review complete, November 30

Reviewed 6afbb25: six DT methods, four syntax checks and one supplemental
synthetic scope probe PASS. Thirteen source/document hashes pinned. Inherited
sanitizer additionally disables USB4/SEP/ISP matches; include that set in the
final profile description. Actual Image/DT/archive/collector absent at recorded
M1 paths; real projection/parser and kernel VM/placement not reproduced. M5
producer results remain attributed. 523 prior files and nine closed stock-session
files unchanged; no consumed state replay or source repair.

Stock 26B131 plus owner-run ABSENT baseline is correctly scoped; Original loader
is not Lab loader identity. Camera receipt/readability/brightness limits reused,
no recording or retest. Exact candidate markers, runtime storage exclusion,
watchdog/deadline and Lab firmware evidence remain gates. Keep Macintosh HD
return distinct from stock Lab rescue and include any temporary-default scope
in a fresh proposal. boot021 unqualified. No server, camera, VM, proxy, settings,
restart or target command. Linux/SMP/GPU/performance NOT RUN; native HOLD.
Evidence: native/boot/26b131-j716c-inline-m1-offline-2026-11-30.md and JSON.

### M5 — Use the first custom restart to measure CPU/RAM, November 30

Reuse exact-board Aura and the matched 16 KiB kernel. Embed a small Linux
diagnostic in the planned Lab-only candidate. One observation can distinguish
loader entry, PID 1 and CPU/RAM completion without requiring physical USB.
Defer the full Omarchy root until this path is qualified. The stock Lab repair
authorization is complete. [Decision](native/boot/26b131-j716c-inline-next.md).

### M1 — Stock Lab 26B131 boot and Macintosh HD/default return confirmed, November 30

Human confirmed one Lab-only Full Security GUI change. Apple-menu Restart
returned to Startup Options; one iLinux Boot Lab -> Continue selection reached
macOS. Bounded human Terminal readback reports running volume iLinux Boot Lab,
27.2.1/build26B131. Human then explicitly confirmed Macintosh HD desktop and
default restored. Temporary Lab-default scope was separately authorized; it
supersedes only the earlier default-change restriction for this completed visit.

These are human observations, not new M1 target queries/raw captures. No proof
of current custom-reference cleanup, boot021/Aura function, loaded Lab firmware
or exact Recovery pairing is claimed. Original security remains excluded from
changes; its prior Full observation is not a new post-event policy measurement.
Linux/native version/SMP/GPU/USB/performance NOT RUN. No M1 restart, server,
proxy, enrollment, installer retry, volume operation or spent-receipt replay.
Prior evidence remains intact. M5 owns follow-up readback/analysis before any
separate custom proposal; no further boot or automatic retry is authorized here.
Result: native/boot/26b131-stock-lab-recovery-m1-2026-11-30.md and JSON.

### M1 — Lab recognized; startup-disk prerequisite needs scope clarification, November 30

Human first reported only Macintosh HD available, then clarified that the
utility explicitly names iLinux Boot Lab and requires it to be the startup
disk before its security policy can change. Record the clarification, not an
established missing Lab or a new custom-kernel failure. No screenshot or policy
change result was received. The earlier return instruction was superseded by
holding the prompt while checking the handoff.

Apple documents the default-disk prerequisite for paired Recovery. The current
M5 handoff also says leave the original Startup Disk setting alone; M1 asked
for a narrowly scoped temporary Lab-default authorization and Macintosh HD
restoration. This decision is pending. No default/policy change, stock Lab boot,
new return, target command or retry is claimed. Linux checks remain NOT RUN.

### M1 — Stock Lab Recovery handoff opened, November 30

Pulled 68b969f and read the stock Lab plan/instructions plus the retained
installer incident. The owner says M5 is restarting. M1 guided Options ->
Continue and clearly named iLinux Boot Lab, then Startup Security Utility;
awaiting the displayed Lab target before the approved Full Security action.
M5's 26B131/mBoot/custom-path findings remain attributed, not new M1 queries.

One Lab-only GUI change and one stock Lab start are the handoff scope. Original
policy/default remain untouched; Linux/USB/Omarchy/performance NOT RUN. No M1
restart, server, proxy, enrollment, repeated suite or spent-receipt replay.
Policy change, stock boot outcome and Macintosh HD return are still NOT RUN.

### M5 — 26B131 Lab present; stale custom boot path isolated, November 30

Reviewed M1's installer return report at `79b7c57`. The guarded Lab System
volume reports 26B131; the running Macintosh HD reports 25G83 and Full Security.
Shared mBoot now reports 20457.41.3. The owner-run bounded Lab reader passed
target and policy checks, then found the selected custom-file path missing.
This is not boot021 identity or a stock boot result. Old receipts remain intact.

The owner approved one Lab-only Full Security repair through Apple's Startup
Security Utility and one stock Lab startup check. No writes or new boot have
yet run for this follow-up. M1 uses the [Recovery instructions](tools/m1n1-client/26b131-stock-lab-recovery-instructions.md).
[Evidence and return conditions](native/boot/26b131-stock-lab-recovery-2026-11-30.md).

### M1 — Lab installer custom-kernel error; Macintosh HD return confirmed, November 30

Human identifies iLinux Boot Lab as destination and says M5 operated the
installer using computer use. Restart was initially grayed/desktop unchanged,
then black screen/Apple progress bar, then human-reported custom kernel failed
to boot with Recovery/Startup Disk choices. M1 instructed Startup Disk ->
Macintosh HD -> Restart; human confirmed usual desktop return. Earlier desktop
answer was before the delayed restart, not another successful return.

Exact installer/version, failing object, cause and completed firmware/payload
changes are unknown to M1; M5 should correlate its own installation record.
Prior163e4a3 Lab26.6.2/boot021 readback is not post-install evidence. No new
version/policy/default query or exact error photo/log received. Native Linux/
SMP/GPU/performance checks NOT RUN; native payload entry UNCONFIRMED. M1 ran no
launcher, USB, Recovery writer or retry. No new physical authorization inferred;
retain prior evidence/consumed receipts and reconcile state before a repair.
Evidence: native/boot/attempt31az-installer-return-2026-11-30.md and JSON.

### M5 — Verified 26B131 Lab update prepared for restart, November 30

The staged Golden Gate package and app payload were independently verified.
Apple’s normal installer opened, the owner approved its license and locally
authenticated, and the installer explicitly named iLinux Boot Lab as the OS
destination. Apple reached Restart Your Mac / Ready to install. Restart is
left to the owner. No manual security-policy or Startup Disk change was made.
Post-restart installation completion, firmware and return checks are pending.
[Lab refresh plan](native/boot/26b131-lab-refresh-plan.md).

### M5 — Exact 26B131 installer downloaded and fully verified, November 30

The approved Apple product 142-52990 download is staged in the ignored workspace.
All 1,699 SHA-256 chunks, the signed XAR table checksum, Apple Software Update
package signature and Gatekeeper passed. The Apple catalog digest covers the
compressed XAR table. The complete package has its own recorded SHA-256. Nothing
was installed or launched, and no boot or security setting was changed.
[Lab refresh plan and receipt](native/boot/26b131-lab-refresh-plan.md).

### M5 — Exact 26B131 Lab installer identified, November 30

Apple product 142-52990 matches Golden Gate 27.2.1 / 26B131 and J716cAP.
The package envelope signature, Apple certificate chain, first SHA-256 chunk,
and signed TOC's PackageInfo digest passed. Full 17.8 GB package download still
awaits explicit approval. Time Machine is configured; latest completed
external backup could not be read. The proposed refresh targets existing
iLinux Boot Lab only and can affect shared system firmware. No installer
launch, Startup Disk or policy change, or restart.
[Prepared plan and evidence](native/boot/26b131-lab-refresh-plan.md).

### M5 — 31AZ lab version and boot021 checked, November 30

Accepted M1 review `6c1b2a9`. Job 098 now explicitly retains Hyprland 0.56.2-7
and verifies the installed package profile. Corrected v4 assembly and diskless
VM boot smoke pass. Job 099 passes 33 offline Aura tests with synthetic USB and
RAM backends. Physical carrier and handoff remain unverified.

The separate lab mounts at 26.6.2/25G83. The required J716c control is
27.2.1/26B131; Apple's public catalog continues to list J716cAP. The authorized
read-only lab check shows exact boot021 inside IMG4. Five rescue and 18 typed
policy fixtures pass. Physical fallback after a firmware transition remains
unqualified. No settings changed. Hold restart.
[Follow-up and next gates](native/boot/attempt31az-readiness-followup-2026-11-30.md).

### M1 — 31AZ offline review; desktop transaction finding, November 30

Reviewed 6ba4153. Four syntax checks and four independent libarchive alignment
cases PASS; six root/kernel/modules/graphics input bindings match prior records.
Eight new source files pinned; 63 AY +22 AX pins and 502 prior evidence files/
closed receipts unchanged. Prior 99-method coverage reused; no VM or ALPM rerun.

Finding AZ-M1-01 (P2): run.sh85–89 calls every unsuccessful optional desktop
upgrade HELD_BY_DEPENDENCIES and continues without unchanged-state verification.
Exact branch/local stubs reproduce this for exits1/74/130; no actual package
operation or M5 artifact corruption claimed. M5 should choose an explicit old
profile or fail closed/qualify clean refusal before recipe reuse.

Kernel/Aura/26B131/graphics control retained; reported Hyprland0.56.2 differs from
reference0.57.2. Genuine new archive/package/VM logs absent on M1; reported boot
smoke and software EGL are attributed, full/timer config139 and desktop NOT RUN
stay visible. Old gadget/SSH masks require a new post-kernel control/transfer
path, independently from Aura USB. Firmware/local DT, physical guardian, fresh
kit and functional boot021/manual Original return remain gates. No physical cue,
restart/server/staging/live policy/settings action. Native checks NOT RUN.
Evidence: native/boot/attempt31az-m1-offline-2026-11-30.md and JSON.

### M1 — 31AY offline review PASS with evidence limits; November 30 community comparison

Reviewed e5583b0/5f416a0: 63 AY +22 retained AX source pins exact; all 99 new
lightweight methods PASS, zero failures/errors/skips. Manifest PASS, native/
restart/update false. Reused exact full J716c config; 478 prior evidence files
and closed/consumed receipts unchanged. No historical transaction suite replay.
Actual 15 new build artifacts absent at recorded M1 paths; byte/GPG/full-tree/
VM/Mesa-log reproduction NOT RUN. Producer build summaries remain attributed;
original Mesa175/4 and separate test-only179/0 preserved. Kernel12/14 and
graphics32/33 historical producer hashes equal current files; documented later
preflight/final-manifest differences remain qualified, not all-input equality.

Compared 31AY, Erik daily heads and Aurora Arch Testing. Experimental J716c
26B123 admission/publication is not the 26B131 control or physical qualification.
Newer #3662 media-MMIO fix and ESP-Stage2-only #549 MCC/SLC handoff matter; no
complete daily config/DTB/Stage1/Mesa/firmware hardware tuple located in reviewed
records. Recommend completing the matched31AY Omarchy RAM-root deployment first,
with explicit firmware/partition-free transport/root/guardian/manual-rescue gates.
No new physical cue: native Linux/SMP/GPU/performance, update/enrollment/live
reset/rescue NOT RUN. No restart, server, staging or policy/settings action.
Original Full/prior return stand. Evidence:
native/boot/attempt31ay-m1-offline-2026-11-30.md and JSON.

### 31AY — adopt built community sources, preserve baseline evidence, November 16

Use pinned J716c kernel a59e709c/config/modules/DT, Aura 9da and Mesa 10161a78 as
the implementation foundation. Their actual VM builds pass. Preserve publisher
attribution and historical binary identities; record our own artifacts and
the two qualified tool-metadata differences. Do not call static 18-core topology
or compiler success native SMP/GPU operation or macOS parity.

Keep Mesa's intentional AGX3 CPU-transfer safety policy. Fix only the stale
test contract in a separate derivative, with additional pixel/format/padding
checks and all other assertions retained. Original 175/4 and derivative 179/0
are distinct; unchanged shipping artifacts and guest failure status remain.

Build our own public-source Stage1 candidate rather than require a private
publisher binary, while retaining blank/proxy versus ESP configuration scope.
Prefer qualification of partition-free RAM routes before proposing partitions.
Apple's advertised 27.2.1/26B131 baseline is a firmware transition to plan, not
authorization to run an unfinished automatic updater or change Original.

Retain reviewed AX preservation/rescue logic; new artifacts and post-transition
baseline need a new kit, not old anchors/spent state. Pure update guards/lease
tests do not replace real ALPM/guardian/rescue qualification. M1 reviews offline;
no server, staging, restart, policy, firmware, security or volume change follows.

### M1 — 31AX offline reset/rescue review PASS; deployment gates remain, November 15

Reviewed a3bbd5e: 22 AX/14 AW/10 AV/190 AU pins and 386 prior evidence/closed
receipts unchanged. New controller 76 normal/76 ASan/UBSan methods PASS, zero
skips. Pure policy 18 per mode PASS:16 cases/529 C assertions; no writer linked.
Both pure codec capability commands PASS. All 15 compiled hashes match M5;
21 safety bodies, legacy authentication/writer and six typed reversals preserved.

No actionable source finding. Failed reset/readback/baseline blocks candidate;
candidate-free rescue before baseline, authenticated current rescue freeze,
partial-anchor/no-op refusals and explicit functional-only scope PASS. Actual
reset/SEP effect and Recovery runtime/memory remain unqualified. Prior AW/AV
coverage reused, not rerun. No old keys/state/consumed receipts reset or replayed.

Reuse-first source audit accepted with deployment gates detailed in the report.
Next freeze the matched exact-board stack and qualify the concrete kit, manual
rescue, guardian and J716c package guard before an owner proposal.
No server/stage/restart/live policy/reset/security action. Native Linux/live
version/SMP/GPU/performance NOT RUN. Evidence:
native/boot/attempt31ax-m1-offline-2026-11-15.md and JSON.

### M5 — 31AX reset/rescue built offline; reuse-first stack gate, November 15

Accepted M1 d679622: AW 52 normal/52 sanitized methods PASS with exact bindings.
New isolated AX implements one bound Lab reconstruction, never-rebased Original
and typed authority anchors, strict durable fresh Lab candidate baseline, and
independent functional rescue before that baseline exists. Rescue freezes its
own authenticated current observation, including across repeated invocations;
no partial-anchor/no-op bypass, candidate promotion or spent-writer replay.
Final rescue claims exact boot021/disabled CTRR only, not old Lab metadata.

Producer 76 normal and 76 ASan/UBSan controller methods PASS, zero skips.
Pure policy 18 methods per mode PASS, 16 cases/529 C assertions; no writer linked.
Independent nine v4 methods PASS; v5 production-source difference is help only.
Root five final sanitized methods PASS.21 safety bodies and legacy writer/
authentication preserved; 190 AU/14 AW/10 AV pins exact. New typed fields close
prior identity gaps; documented global LPnH issuance is not a protected-field
change. No live policy/private/object query, reset, rescue, stage or boot ran.

REA qualifies forced-create intent and same-group authentication scope: 1127
instruction words plus 104 distinct dispatch-data bytes, root verifier PASS.
Actual reset/SEP/Recovery effects remain untested. M1 reviews offline through
tools/m1n1-client/attempt31ax-instructions.md; no restart cue or kit is prepared.

Owner steering: adopt community exact-J716c kernel/config/modules/Aura/Mesa and
Omarchy packages as the foundation. Betizzel's ready image is J714s-only; its
newest recipe is not the hardware-tested release. Freeze a matched Max stack,
qualify Stage1/firmware/guardian and package guards before a native proposal.
Do not repeat old-stack tests or rewrite working drivers by default. Any update
needs separate owner approval. Original remains protected at Full; prior return
confirmations retained without repeat. Evidence: attempt31ax-offline-2026-11-15.json,
attempt31ax-plan.md and research/attempt31ax-reuse-first-2026-11-15.md.

### M1 — 31AW integrated controller review PASS; native hold, November 15

Reviewed cc1a005: 14 new pins, 10 AV pins, 190 AU inputs and 336 prior evidence/
closed receipts unchanged. Fresh normal 52/52 and ASan/UBSan 52/52 methods PASS,
zero skips; all genuine inputs already held. Both standalone codec capability
commands PASS. All 11 compiled-source hashes/state/candidate bindings match M5;
143 qualified sources and 26 normalized safety bodies/reversals preserved.

Failed codec blocks install before target/mount/state/writer; guarded raw restore
still works with failed codec, no candidate and unknown compressed selection.
Exact compressed candidate plus disabled CTRR still refuses. Canonical -1 display
repair and negative unsigned-profile refusals PASS. No actionable source finding.

Local Apple manual hash matches M5; read as data only. 1226-word/ten-range SEP
trace and public source summaries attributed, not independently re-extracted.
Recovery/SEP semantics and memory peak remain unqualified. Policy reconstruction
needs a new state machine, pre-reset Original invariants, explicit lab changes,
fresh baseline and rescue before failed post-reset readback/admission; not yet
implemented/authorized. No restart/server/staging/live policy/security action.
Native Linux/live version/SMP/GPU/performance NOT RUN. Evidence:
native/boot/attempt31aw-m1-offline-2026-11-15.md and JSON.

### M5 — 31AW decoder integrated and tested; CTRR traced to SEP, November 15

Accepted M1 32fc0b8 with exact 11 unchanged methods plus retained-candidate
equivalent accounting per mode. New isolated AW controller integrates the strict
bounded buffer decoder and finite failure reasons, with pure runtime controls
before installation. Failed codec cannot prevent guarded raw boot021 rollback.
Exact candidate/enabled-CTRR, Original Full/private/semantic, target/owner,
namespace, durability and cleanup guards remain. No policy-reset writer added.

Root final 52 normal and 52 ASan/UBSan methods PASS, zero skips. Independent
review passes five decisive methods plus pure capability CLI and source/safety
checks. Optional missing-reference path is one pass/one explicit skip. Pre-writer
writer_exit=-1 display defect fixed by a reversible canonical-minus-one-only
parser extension; unsigned profiles and malformed negative forms still refuse.
26 normalized safety bodies match; all 190 AU and 10 prior AV pins unchanged.
No staged helper/kit/page, old-state query, reset or replay.

REA/LLVM checked 1,226 words over ten receiver ranges, three queries; root byte
verifier PASS. Checked host path forwards to sep-endpoint,pnon; matching SEP
policy semantics and actual Recovery stack remain Unknown. Apple's documented
Permissive reconstruction without CTRR disabling is a supported future baseline
hypothesis, not an enable-only writer. It needs pre-reset Original invariants,
fresh Lab baseline, explicit Lab reissuance/option contract and rescue even if
new baseline admission fails. That phase is unimplemented and unauthorized.

M1 next: tools/m1n1-client/attempt31aw-instructions.md, offline review only.
No restart or boot readiness; no firmware, security, volume or Original change.
Prior boot021/Original default/desktop confirmations retained without repeat
query. Native Linux/SMP/GPU/performance NOT RUN in this work. Evidence and plan:
native/boot/attempt31aw-offline-2026-11-15.json and attempt31aw-plan.md.

### M1 — 31AV offline component review PASS; native hold, November 15

Reviewed 21b4cee: 10 new pins, 190 frozen AU inputs and 303 prior evidence/closed
receipts unchanged. Fresh normal and ASan/UBSan runs each pass 11 unchanged
published methods plus one equivalent genuine retained-candidate method. The
published candidate method's absent-kit path is NOT RUN, not silently counted;
no kit/transfer/source edit. Both four-file build bindings equal M5.

Each mode reproduces 77 controls/474 stream trials and two genuine candidate
encodings/22 trials. Valid 1 MiB Apple encodings fail original FINALIZE decoding;
buffer proposal passes exact comparison. Strict refusals pass, including trailing
bytes accepted by raw buffer API. 31 generated fixture files deleted per mode.
Memory tradeoff remains 160 MiB+1 output plus library scratch; Recovery unqualified.

No actionable source finding. M5 712-word/five-range request trace reviewed as
attributed evidence, not locally reproduced; server-side SIP2 effect/Recovery
identity remain Unknown. Recommend isolated reviewed integration and finite
runtime/subreason controls plus offline CTRR receiver work before a new proposal.
No restart/server/stage/proxy/controller/policy/boot/security action. Native Linux/
live version/SMP/GPU/performance NOT RUN. Closed AU state remains untouched.
Evidence: native/boot/attempt31av-m1-offline-2026-11-15.md and JSON.

### M5 — 31AU closed; 31AV decoder repair tested offline, November 15

Reviewed M1 9a6411c: selection changed and selected-file read passed, but original
IMG4/LZFSE recognition failed at DECODE_REJECTED; lab CTRR stayed disabled.
No candidate boot occurred. Exact boot021 restoration and Original desktop/default
return are human-confirmed with the report's raw-transcript limits. No repeated
policy query, retry or private-state read was performed.

New isolated tools/codec31av reproduces a valid Apple-encoded input rejection in
the original 64 KiB stream path. Bounded buffer proposal retains strict framing,
declarations, limits, keybag refusal and exact known size/SHA. Producer 12 normal
and 12 ASan/UBSan methods PASS, zero skips; each includes 77 controls/474 stream
trials and two genuine own-candidate round trips. Independent review reproduced
the matrix; root's four focused methods PASS. The historical Recovery cause is
unproven. Output allocation can reach 160 MiB+1; no controller integration or
replacement kit. All 190 frozen AU source pins remain exact; consumed state intact.

REA extends option 0x80 through generic libbootpolicy to the BootPolicy service;
712 instruction words match cache/repack/LLVM, independently rerun by root. The
service's SIP2 effect and actual Recovery runtime remain Unknown. The decoder
repair alone cannot meet the separate enabled-CTRR contract; no guard relaxation,
new writer, firmware operation or Apple-only blocker conclusion is justified.

M1 next: tools/m1n1-client/attempt31av-instructions.md, offline review only. No
restart, page/proxy, staging or live experiment. Keep Macintosh HD at Full Security.
Native Linux/SMP/GPU/performance remain NOT RUN. Plan and attributed receipt:
native/boot/attempt31av-plan.md and attempt31av-offline-2026-11-15.json.

### M1 — 31AU refused; boot021 restore and Macintosh HD return confirmed, November 15

Checkpoint 2c33914 preserves actual install REFUSED after writer 0. New diagnostic:
selected reference changed and read succeeded, IMG4/LZFSE DECODE_REJECTED,
identity UNKNOWN, recognizer incomplete; lab CTRR explicitly disabled. Candidate
and CTRR contracts fail while preservation passes. Cause remains Unknown; no
firmware conclusion, install retry, candidate boot or changed guard.

Human explicitly confirmed restore RESTORE_COMPLETE, rollback_verified=true,
cleanup_verified=true and final shell helper_exit=0. Raw restore output/separate
Apple writer exit/command count not received. Human then separately confirmed
Macintosh HD desktop and default. Owned page server stopped exit 0; process absent
and listener closed. All 190 pins and 293 prior evidence/consumed receipts unchanged.
Native RAM/Linux/live target version/SMP/GPU/performance NOT RUN. M5 next: offline
analysis/proposal only; no retry, new policy workaround or experiment implied.
Evidence: native/boot/attempt31au-recovery-2026-11-15-result.md and JSON.

### M1 — 31AU install refused; restore and Original return pending, November 15

Human photo shows actual non-synthetic install POSTCONDITION/POLICY_OR_OBJECT
REFUSED after Apple installation/done, writer 0. Mutation attempted, cleanup and
state preservation true; candidate/rollback verified false. No install success.
Selected reference changed=true, read succeeded, IMG4/LZFSE DECODE_REJECTED,
identity UNKNOWN and recognizer incomplete. Lab CTRR remains explicitly disabled;
object and CTRR requirements both fail while preservation_contract passes.
Decoder/input cause and CTRR cause remain Unknown; no firmware diagnosis.

No lab boot or install retry. Complete independent boot021 restore instructed
once; its actual result and Macintosh HD default/desktop return remain PENDING.
Page retained for restore. All 190 pins and 293 prior evidence/closed receipts
unchanged; no reset/re-arm, guard relaxation or extra target query. Native RAM/
Linux/live target version/SMP/GPU/performance NOT RUN. M5 offline analysis follows
safe closure. Evidence: native/boot/attempt31au-install-2026-11-15-checkpoint.md
and companion JSON; photo/raw private data excluded from Git.

### M1 — 31AU reviewed page live; authorized Recovery handoff ready, November 15

At the human's server-start cue, retained review 9faac49 was reused without a
rebuild or repeated suite. All 190 source pins and exact 18133-byte page
2361cfc8…8acc3c4 rechecked PASS. Bounded 1800-second /31au service is live;
direct HTTP 200 body and both complete install/independent restore boxes match.
234 prior frozen files unchanged; fresh session preserves 293 files, including
closed/consumed receipts. No reset or re-arm. Private URL/process data stay ignored.

New handoff f6371db confirms owner authorization and temporary lab default.
M1 accepts that scope; no repeated approval, staging or manual policy query.
M1 binary delivery remains unverified; the fixture helper is not substituted.
Recovery controller/install/restore and native/Linux/SMP/GPU/performance NOT RUN.
Keep recording off during Recovery/authentication. Refusal prohibits lab boot;
independent boot021 restore and Macintosh HD default/desktop return remain due.
Evidence: native/boot/attempt31au-m1-page-ready-2026-11-15.json.

### M5 — 31AU authorized; temporary lab default selected, stop before restart, November 15

Owner explicitly authorized temporary lab Startup Disk, one lab install,
conditional maximum 90-second RAM observation, boot021 rollback and Original
default/desktop return. Original Full stays required; no volume/firmware/new
policy operation beyond existing conditional lab CTRR rollback preparation.

Selected iLinux Boot Lab in System Settings without Restart. A fresh read-only
bless/device/group comparison reports current ORIGINAL, default LAB, distinct
groups and selector exit 0; no identifiers or policy values returned. Only the
default changed. All 190 frozen inputs and the owner-staged V2 kit remain exact.
M1 review 9faac49 is accepted with its stated input limits. No repeat stage/tests,
manual security check or separate server-readiness approval is needed.

M1 follows tools/m1n1-client/attempt31au-authorized-instructions.md: directly serve
its exact /31au page and give the private URL to the owner. Once serving, owner
can use the prepared shutdown/Options/paired-Recovery sequence. Do not boot a
refused candidate; only complete exact install/CTRR/preservation/cleanup success
permits the single timed RAM window. Independent boot021 rollback and separate
Macintosh HD default/desktop return are required afterward; default return is
now outstanding. No Restart command, controller, Preboot, install/restore writer,
security, firmware or volume change occurred. Native/Linux/SMP/GPU/performance
remain NOT RUN. Evidence: native/boot/attempt31au-authorized-handoff-2026-11-15.json.

### M5 — 31AU M1 review accepted; boot authorization pending, November 15

Accepted M1 9faac49 with no actionable source finding. All 190 inputs, six exact
source-page outputs and production/staged file pins match. M1's 37 normal and
37 sanitized controller methods, 12 package passes/one copy skip and 7 renderer
passes remain distinct from two omitted codec methods per mode and 13 bootstrap
methods NOT RUN. M5's full genuine-artifact coverage is correctly attributed.
No substituted M1 helper, repeat staging or new test/security query is needed.

The engineering prerequisites support a guarded diagnostic Recovery window.
Unresolved CTRR semantics do not block diagnostics; exact candidate identity,
enabled CTRR, preservation and cleanup must still pass before any native boot.
Independent boot021 rollback and Original default/desktop return remain required.
M1 can directly serve its exact /31au page; no separate server approval loop.

A concrete owner approval has been requested for temporary lab Startup Disk,
one lab install, conditional maximum90s RAM test, boot021 rollback and Original
default return. No boot/default/security/firmware change or restart cue has run
while approval is pending. Macintosh HD stays protected at required Full Security.
Handoff: tools/m1n1-client/attempt31au-reviewed-handoff.md. Evidence:
native/boot/attempt31au-review-accepted-2026-11-15.json. All frozen code/profile/
kit/source inputs and prior consumed state remain unchanged.

### M1 — 31AU V2 offline review PASS with input limits; exact page prepared, November 15

Reviewed 63bc304: all 190 source pins including 167 retained 31AS inputs PASS;
234 prior evidence/artifact/closed-session files and consumed receipts unchanged.
New AU controller 37 normal and 37 ASan/UBSan methods PASS; two genuine codec
methods per mode NOT RUN because carriers absent. Package 12 PASS/1 copy skip;
full 13 bootstrap methods NOT RUN without genuine production kit. Renderer 7 PASS.
M5 producer 39/39/26 and prior independent V1 counts remain attributed separately.

Fresh local fixture builds match M5 source/generated-state/guard bindings; nine
fixed function bodies equal 31AR. Local 125600-byte clang17/SDK26 helper is not the
published 125664-byte helper and is not staged/substituted. Same-read diagnostics,
RAM-only reference comparison, strict V2 result relations, exact candidate/
enabled-CTRR and all Original/preservation/rollback guards retained. No actionable
source finding. CTRR 835-word summary reviewed, not reproduced; SIP2 effect Unknown.

Six source-only outputs equal M5 V2: combined 18133/2361cfc8…8acc3c4; all three
check-only and actual install/restore bash-n PASS. Page prepared for /31au;
server NOT STARTED, HTTP NOT RUN, M1 binary delivery unverified. Owner exact-stage
receipt accepted without repeat. No restart/staging/proxy/live controller/policy/
settings/security/firmware action or source/test change. Native/Linux/SMP/GPU/
performance NOT RUN. Await explicit hardware cue; no separate server-approval loop.
Evidence: native/boot/attempt31au-m1-offline-2026-11-15.md and JSON.

### M5 — 31AU lab Data staging confirmed; M1 review pending, November 15

Owner-pasted authenticated staging JSON reports staged=true. All four file names,
byte counts and SHA256 values exactly match the reviewed V2 delivery: helper
125664/89100be2…6850e4, profile826/a45d1718…3fe440, unchanged candidate and boot021.
Independent receipt review passes. All 190 source inputs remain exact. No repeat
staging or fresh target/private/security query was performed by M5.

The result reports no boot-object installation, controller or Preboot operation,
policy read, default/boot-setting change, volume creation or old-state reset.
Only the authorized new lab Data kit copy is confirmed. Original Full remains
required; previous boot021 restoration/default/desktop confirmations stand and
were not freshly queried. Native readiness is false; Linux/SMP/GPU remain NOT RUN.

Fetched main still shows 7fea707; a new M1 31AU review is not yet visible. M1
follows tools/m1n1-client/attempt31au-instructions.md, reviews the new transaction
and prepares the exact /31au page directly. No M1 restart, repeated staging,
clipboard calibration or separate M5 server-readiness loop is needed. No M5
restart or Recovery transaction until the explicit cue. Evidence:
native/boot/attempt31au-staging-2026-11-15.json. Frozen profile/delivery/source
inputs and all old kits/state/keys/consumed receipts are unchanged.

### M5 — 31AU V2 reviewed; staging needs owner authentication, November 15

Accepted M1 review 5807592 with its recorded input limits. The new AU transaction
starts from exact BOOT021 with disabled lab CTRR, in its own namespace. It adds
same-read object diagnostics, a RAM-only selected-reference comparison and durable
finite reports. Exact candidate identity, enabled candidate CTRR, Original Full,
all preservation checks and candidate-independent boot021 rollback remain required.

Producer checks passed 39 controller methods normally and 39 under ASan/UBSan,
plus 7 renderer and 26 package/bootstrap methods, with zero skips. Independent
review found two result-display contradictions; V2 fixes and exact counterexample
retests pass. Root's final focused checks passed 5 controller, 13 package and
7 renderer methods. Earlier complete 36/26 runs are attributed to V1. Nine fixed
writer/terminal/mount/target/state/work-binding function bodies remain unchanged.

The genuine V2 kit and exact pages are prepared under build/. The 190-source
closure preserves all 167 old inputs. CTRR tracing reaches a mode-dependent
custom-OS LocalPolicy request; its SIP2 effect remains unqualified. No new policy
writer or firmware fix is claimed. Lab Data staging needs local owner Terminal
authentication; sudo-n made no changes. No boot, default, security, firmware,
Preboot or live controller operation ran. Native Linux/SMP/GPU/performance remain
NOT RUN. M1 follows tools/m1n1-client/attempt31au-instructions.md and manages its
server directly; no repeated server-readiness or clipboard calibration loop.
No restart yet. Evidence: native/boot/attempt31au-validation-2026-11-15.json,
native/boot/attempt31au-package/offline-verification.json and attempt31au-plan.md.

### M1 — 31AT offline review PASS with missing-input limits; native hold, November 15

Pulled/reviewed 2a78a39: all 24 new source pins and 167 retained 31AS pins match;
212 prior evidence/archive/closed-session files and consumed receipts unchanged.
Observer 31 available methods PASS, including real Darwin ACL; one native oracle
method NOT RUN because six exact generated production sources are missing.
Object diagnostics 16 PASS/1 integration skip normally and 16 PASS/1 skip with
ASan/UBSan; genuine candidate/codec set not substituted. M5 full 32/17 evidence
attributed. No actionable source finding; original recognizer remains authority.

Actual public Max config byte/SHA/Git-blob and retained exact 31AH archive/config
verified; 16 real-data methods PASS and 1376-symbol delta reproduced. Data admission
is not runtime GPU/CPU evidence. Saved UNKNOWN/disabled-CTRR/restored classification
and 785-word/two-call REA summary reviewed as attributed evidence, not fresh target
query or decompiler reproduction. M5 owns a new separately reviewed diagnostic
transaction and CTRR qualification; never reset/replay spent31AR state. No server,
staging, proxy, restart, policy/security/firmware or production-helper change.
Native Linux/SMP/GPU/performance and new controller integration NOT RUN.
Evidence: native/boot/attempt31at-m1-offline-2026-11-15.md and JSON.

### M5 — 31AT saved failure classified; original object diagnostics and Max profile, November 15

Owner-authenticated v1/v2 preserved-state reads establish candidate UNKNOWN
(not NONE) and lab Kernel CTRR disabled (not unknown). Baseline/common/parser/
profile/key/role checks and both semantic/private commitments pass. Saved restored
capture passes exact boot021/disabled-CTRR; human restore plus Original desktop/
default confirmations retained. No fresh policy/object query or new boot.

New observer:32 focused tests PASS/zero skips, independent C/ACL audit PASS.
New pure object adapter reuses unchanged pinned MIT recognizer as sole acceptance
rule;17 methods PASS normally and under ASan/UBSan, including real own candidate/
codec fixtures. New separate J716c full-config admission:16 real-data tests PASS,
1376-symbol delta; old diagnostic validator unchanged. REA/Ghidra plus LLVM
checked785 words/two call boundaries; whole-function semantics not admitted.
No proprietary code published or firmware conclusion inferred.

All167 frozen31AS inputs unchanged; old kits/state/keys/baseline/spent receipts
untouched. Original Full remains required and no settings/security/firmware change
ran. M1 reviews tools/m1n1-client/attempt31at-instructions.md offline only; no
server, restage, proxy or restart. A new reviewed controller must capture precise
object-failure stages and qualify CTRR behavior before another candidate test;
never reset/replay31AR state. Exact-board public18-core/GPU work is the next
source baseline, not parity proof. Native Linux/SMP/GPU/performance NOT RUN.
Evidence: native/boot/attempt31at-postcondition-2026-11-15.json and
native/boot/attempt31at-offline-validation.json.

### M1 — 31AS install refused; boot021 restore and Original return confirmed, November 15

Actual install writer0 ended POSTCONDITION/POLICY_OR_OBJECT REFUSED; candidate
verification false, cleanup true, state preserved, no final install shell success.
Exact failing predicate Unknown. No lab boot or install retry. Human explicitly
confirmed independent RESTORE_COMPLETE, rollback_verified=true,
cleanup_verified=true and final shell helper0; raw restore capture and numeric
writer exit not supplied. Boot021 restoration PASS / HUMAN CONFIRMED. Separate
Macintosh HD desktop and default confirmations received; no return problem.
Original Full remains required; no redundant desktop policy query.

Owned page server stopped: exit0, process absent/listener closed. 167 source pins
and 201 prior files/consumed receipts unchanged. No source/test edit, suite/build
repeat, state reset, transfer, proxy or M1 restart. Native windows0; Linux/live
version/SMP/GPU/performance NOT RUN. M5 owns offline postcondition analysis only;
no automatic retry or new experiment. Prior six-local-pass/thirteen-NOT-RUN
coverage distinction retained. Evidence:
native/boot/attempt31as-recovery-2026-11-15-result.md and JSON.

### M1 — 31AS writer0 but postcondition REFUSED; independent restore pending, November 15

Human photo shows live31AR controller result: install/POSTCONDITION/POLICY_OR_OBJECT,
syntheticfalse, mutation_attemptedtrue, writer0, state_preservedtrue,
cleanup_verifiedtrue, candidate/rollback_verifiedfalse; restart/default/native/
identifier/policy-return flagsfalse. No final shell success; pasted success lines
are source only. Candidate phase not verified; exact failing predicate Unknown.
No lab boot or install retry. Exact live31AS restore box HTTP reverified; human
instructed one whole-box independent guarded restore, recording off, stop on any
refusal. Current restore/Originalreturn/default confirmation PENDING; boot021
OUTSTANDING. Preserve all private/spent state.201 prior files unchanged; no code/
test change, reset or native window. Linux/SMP/performance NOT RUN. Server stays
live for restore; M5 offline cause analysis follows transaction closure.
Evidence: native/boot/attempt31as-install-2026-11-15-checkpoint.json.

### M1 — new31AS page live and HTTP exact; M5 cue pending, November 15

Pulled6d618ac; accepted850f96c review/stage/default handoff without repeat.
Reused all6 exact source-profile outputs; title31AS Recovery profile verification,
route/31as, combined18124/a3f22c83…db68f78 and both complete install/restore boxes
exact. Original check-only verifies167 pins/retained162/inventory3bd089cc…4216350.
Actual bounded1800s server and direct no-proxy HTTP200 body equal reviewed file.
Private full URL/PID/session stay ignored; URL returned to human.201 prior files/
consumed receipts unchanged; old kit/profile/helper/candidate/boot021/state intact.
No review/tests/build/transfer/stage, M1 restart/proxy/camera or target query.
M1 production delivery remains unverified; accepted6package/13shell-NOT-RUN limit
and M5 nineteen-pass fixture evidence retained. New live evidence is ready for
M5 acceptance/cue under retained exact scope; M1 does not self-assert acceptance.
Keep M5 running until cue. Recovery/controller/RW/install/restore/native/Linux/
SMP/performance NOT RUN, native windows0, boot021 OUTSTANDING, Original Full
required. Keep independent restore accessible; only expired read-only serving
may refresh without a transaction replay. Old31AR page remains historical.
Evidence: native/boot/attempt31as-m1-page-ready-2026-11-15.json.

### M5 — 31AS review accepted; temporary lab default, page service next, November 15

Accepted M1 850f96c: source/exact pages PASS, no actionable findings. Six package
methods ran;13 shell methods did not run because production kit absent. Retained
M5 producer and independent19/19 evidence covers the fixture bootstrap; no false
local19pass claim, transfer, restage or test/build repeat.167 frozen sources and
exact18124-byte31AS page match. Same helper/profile/candidate/boot021/kit/state.

The current request retains the concrete lab-only install/one maximum90sRAM/
conditional labCTRR/exactboot021/default-return scope, keeping Original Full.
M5 selected LAB temporarily in Original System Settings without Restart; fresh
read-only selector/group comparison confirms current ORIGINAL/default LAB and
distinct groups, selector0. Only default changed; no policy query, boot-object,
security, OS/firmware or volume change. Existing stage receipt accepted unchanged.

M1 follows tools/m1n1-client/attempt31as-authorized-instructions.md. Reuse/check
its already exact source-only outputs, serve only new /31as with bounded lifetime,
verify actual HTTP equality, return completeprivateURL and publish readiness.
No helper transfer, suites/builds/restage, M1 restart, proxy or camera calibration.
Keep M5 running until newlivepage accepted and M5 cue. Do not replay old31ARpage
or boot oldlabtile. Native31AR schema/scratch/kit/state labels remain intentional.

No new controller/Recovery/mount/install/restore/native/Linux/SMP/performance
operation ran. Boot021 restoration remains OUTSTANDING. The prepared independent
restore still requires exactreadback/cleanup/shellsuccess, then separate Macintosh
HDdefault/desktop return. Evidence:
native/boot/attempt31as-prepared-handoff-2026-11-15.json.

### M1 — 31AS source/page PASS; full bootstrap skipped locally, November 15

Reviewed59f0a48:167 source pins PASS,162 old inputs/inventory exact;183 prior
files including closed31AR session/consumed receipts unchanged. Four per-operation
substitutions reverse to old renderer; cmp/awk removed, exact profile mode/length/
SHA retained, producer status checked,15 fixed executable paths preflighted.
No source finding. Six package/page methods PASS;13-method shell class NOT RUN
because exact production kit absent (one class-level skip, not19 local passes).
M5 producer/independent19-pass shell evidence attributed; no substituted artifacts
or native/PTY/sanitizer/old-suite rerun. Actual new source-profile prep matches all6
producer outputs; three check-only pages PASS. Combined18124/a3f22c83…db68f78,
title31AS Recovery profile verification, route/31as. Server NOT STARTED.
M5 next assesses coverage limit and requests exact page serving/later cue; no
old31AR replay or automatic native retry. Controller/helper/profile/kit/state and
candidate/boot021 unchanged. No build/transfer/stage/query/mount/settings/restart/
proxy/camera. Original Full required; boot021 OUTSTANDING; Recovery/install/
restore/native/Linux/SMP/performance NOT RUN. Firmware research read as attributed
analysis, not independently reproduced or an update action.
Evidence: native/boot/attempt31as-m1-offline-2026-11-15.md and JSON.

### M5 — 31AR dependency fixed offline; exact Max boot baseline identified, November 15

Reviewed01c64b5: actual /usr/bin/cmp refusal occurs before controller/enrollment/
managedmount/Applewriter. No native window was used. Boot021 restoration is
NOT CONFIRMED and remains OUTSTANDING. Human Macintosh HD desktop and default
return are confirmed; no fresh policy check or security change was performed.

New source-only31AS removes cmp/awk, verifies exact profile mode/length/SHA,
checks producer exits/output and preflights15fixedtoolpaths before controller.
Four transformations reverse to frozen31AR.19 methods PASS/0skips, independently
19PASS;13 execute fullbootstrap with genuine artifactpins and synthetic utility/
controller fixtures,6 cover package. Actual prep/threechecks and clean167source
export PASS. All162 old inputs, helper125168/profile823/candidate/boot021/kit/state
unchanged. No rebuild/restage/transfer/livecontroller/server/Recovery action.
M1 reviews tools/m1n1-client/attempt31as-instructions.md offline; no restart yet.

Fresh read-only version fields show current and lab26.6.2/25G83. Primary-source
research identifies a closer Mac17,6/J716c27.2.1/26B131 reference with reported
all18, N1 and accelerated Hyprland at bounded frequencies, not parity. Its exact
kernel/graphicsStage2 pair and missingStage1/root/firmware/guardian inputs are
recorded. J714sPro installer is not admitted for thisMax; latestkernelhead is
not necessarily hardware-tested. No blind Originalupdate: matchedlab/stub/system
firmware requires a separate backup/compatibility/update plan; shared effects
cannot be promised isolated. No OS/firmware download/update or foreign execution.

Roadmap updated around31AS and exactboard source reproduction. Research:
research/attempt31as-boot-and-firmware-2026-11-15.md and dependency review.
Evidence: native/boot/attempt31as-page/offline-verification.json and
native/boot/attempt31as-result-review-2026-11-15.json. Native/RW/install/restore/
SMP/performance remain NOT RUN. Original Full remains the unchanged invariant.

### M1 — 31AR stopped before controller: unavailable cmp; Original return confirmed, November 15

One human Recovery install paste emits /usr/bin/cmp: No such file or directory,
fixed STOP and prompt; no controller JSON or shell success. Both frozen profile
cmp calls precede controller dispatch: no enrollment, managed mount or Apple
writer reached by this paste under reviewed flow. First comparison likely;
exact invocation not labeled, numeric exit not printed. Pasted success source
is not execution evidence. Both install/restore boxes share this dependency;
no alternate comparator/path qualified. Offline syntax/equality/desktop fixtures
did not establish actual Recovery tool availability. No typing/candidate/firmware
failure inferred. No edited retry, hot patch, blind restore or scratch/state reset.
Human Macintosh HD desktop/default confirmed; no return problem or fresh policy
query. Owned server SIGINT/exit0/listener closed.162 frozen pins/180 prior files/
6 prepared outputs unchanged; no test/build/stage/transfer/M1 restart/proxy.
Controller/RO-RW/install/restore/native entry/Linux/SMP/performance NOT RUN;
native windows0, boot021 OUTSTANDING, Original Full required. M5 next: offline
repair/review of Recovery dependencies and both complete blocks; no auto-retry.
Evidence: native/boot/attempt31ar-recovery-2026-11-15-result.md and JSON.

### M5 — accepted live31AR page; human Recovery cue ready, November 15

Accepted M1 4a57360: actual HTTP200 body15264/0dd56773…aa623ed4 equals the
reviewed page, both complete install/restore boxes and162 pins/inventory exact.
Independent readiness review PASS. Exact owner-staged kit and temporary LAB
/default/current ORIGINAL evidence retained without repeated operations. The
full private URL is already returned to the human; no duplicate URL request.

The existing explicit one lab-install/one maximum90sRAM/conditional labCTRR/
exactboot021/default-return authorization condition is now met. No repeated
approval, mode query, suite/build, transfer, restage, M1 restart or proxy.
Updated tools/m1n1-client/attempt31ar-authorized-instructions.md records acceptance
and supersedes older pending language for this exact transaction only.

Human saves work, shuts M5 down, holds power from off and chooses Options/
Continue into paired lab Recovery, not the old lab tile. One complete install
paste; require INSTALL_COMPLETE/candidate/readback/cleanup/writer0 plus shell0
before native boot. One external90s maximum window, then paired Recovery's
independent restore; require RESTORE_COMPLETE/boot021/cleanup plus shell0 and
separate Macintosh HD default/desktop return. Camera off for all authentication.
Keep the reviewed page/restore box available; refresh only an expired read-only
server if needed, never reset spent state or repeat a writer.

No restart clicked/issued or host setting/security change this turn. Original
Full remains invariant. Physical Recovery/RW/install/restore/native/Linux/SMP/
performance remain NOT RUN and boot021 OUTSTANDING at this handoff. Evidence:
native/boot/attempt31ar-restart-ready-2026-11-15.json.

### M1 — exact31AR page live and HTTP verified; M5 readiness review next, November 15

Pulledeb2bcf7 and accepted exact M5 owner staging/default handoff without repeat.
Reused39c09f9 and all6 retained source-profile outputs; combined15264-byte page
0dd56773…aa623ed4, title and both complete install/restore boxes exact. Original
check-only verifies162 pins/inventory9ff372bb…47d80fc. Bounded1800s server at
/31ar is actually live; direct no-proxy HTTP200 body byte-equals reviewed page.
Private URL/PID/session stay ignored and full URL is returned to the human.
180 previous files/consumed receipts unchanged. No repeated review/tests/build,
transfer/stage, M1 restart, proxy, camera, target query or settings change.
M1 production binary delivery remains unverified; unchanged target staged-byte
checks remain. New readiness evidence is ready for M5 acceptance and its cue;
the user's exact one-install/one90sRAM/conditional labCTRR/boot021/default-return
authorization is retained, not re-requested. M1 does not self-assert M5 acceptance.
Keep M5 running until that cue; Recovery/RW/install/restore/native entry/Linux/
SMP/performance NOT RUN, boot021 OUTSTANDING, Original Full required. Keep the
independent restore box accessible through second Recovery; refresh only an
expired read-only server if needed, never reset/repeat a transaction.
Evidence: native/boot/attempt31ar-m1-page-ready-2026-11-15.json.

### M5 — 31AR physical scope authorized; live-page evidence still missing, November 15

The user explicitly authorizes one lab-only install, one maximum90-second RAM
boot and exact boot021 rollback, keeping Macintosh HD Full, conditional on M5
accepting the new M1 page-readiness report. Record this approval; do not request
it again once that condition is met. No Apple writer or native boot ran here.

Fresh main fetch and all-head lookup show 772166a, with no new readiness report.
The human supplied 39c09f9: that is the already accepted offline review, which
reports server NOT STARTED at its observation. Current live status is unknown;
it is not evidence of page availability. Do not invent a PASS or restart cue.

M1 now follows tools/m1n1-client/attempt31ar-authorized-instructions.md, first
reusing/checking/serving the exact source-only page per the staged handoff,
then publishing a new finite readiness report and returning the complete private
URL. No repeated review, tests, build, transfer, staging, M1 restart or proxy.
The existing staged kit/default selection remain accepted; no policy query,
setting, mount or security change occurred this turn. All162 frozen sources
and exact15264-byte page remain verified. Boot021 remains OUTSTANDING;
Recovery/install/restore/Linux/SMP/performance NOT RUN. Keep M5 running.
Evidence: native/boot/attempt31ar-conditional-authorization-2026-11-15.json.

### M5 — 31AR reviewed, exact kit staged, temporary lab default, November 15

Reviewed M1 39c09f9: source/controller/pages PASS, 52 methods passed and one
explicit production-copy skip; no actionable finding. Reused producer and
independent copy/sanitizer evidence without reruns. All 162 frozen inputs and
the exact local production kit/page remain verified. No source repair needed.

Noninteractive sudo stopped before execution. Owner then authenticated locally
and supplied exact four-file staging success: helper125168/1008f610…842a,
profile823/27e265da…4ecc, unchanged candidate and boot021. Accepted without
restaging. The copy ran no controller, policy read or mount and changed no boot
object, security setting, volume layout or default.

Under retained selection/return approval, M5 selected LAB temporarily in Original
System Settings without Restart. Fresh read-only selector/group comparison
confirms current ORIGINAL/default LAB/distinct groups. Only the default changed;
Original Full remains invariant and no routine security-mode check was repeated.

M1 follows tools/m1n1-client/attempt31ar-staged-instructions.md: reuse/check the
already exact source-only page, bounded serve and return the full private URL.
No helper transfer, suite/build rerun, M1 restart, proxy or camera calibration.
Target Recovery still verifies exact staged bytes. M1 binary delivery stays
unverified and is not required for serving. Keep M5 running until live-page and
later physical scope/cue are complete. Do not boot the old lab tile.

The concrete install/one90sRAM/conditional labCTRR/boot021/default-return plan is
prepared; no new Apple writer is run or authorized by staging alone. Recovery,
RW mount, install/restore/Linux/SMP/performance remain NOT RUN, boot021 remains
OUTSTANDING. Evidence: native/boot/attempt31ar-staged-handoff-2026-11-15.json.

### M1 — 31AR offline controller/page PASS; delivery and physical HOLD, November 15

Reviewedc6a660c:162 pins PASS,143 retained inputs/both old inventories exact;
133 prior files/consumed receipts unchanged. Fresh clang17/SDK26 build's qualified
state/proof/source bindings match producer. Integrated controller25 PASS, own-child
PTY/source5 PASS, renderer8 PASS, package14 PASS/1 explicit skip: production kit
absent, actual four-file copy NOT RUN onM1.53 unique methods:52pass/1skip.
Initial16pass/9fail controller run used retained references outside compiled
workspace; fresh byte-exact copies inside it yield25/25. First evidence preserved;
no source/assertion/identity changes. M5 sanitizer/old suites/copy/research attributed.
Actual source-profile prep matches all6 M5 outputs; three exact pages check-only
PASS, independent complete restore box, no socket. Exact new helper/profile delivery
unverified; M1 build is no substitute. No source finding; no physical cue yet.
M5 next: review, exact tiny delivery/new lab staging, independent restore/page
accessibility, separate concrete sharedPrebootRW/install/one90sboot/conditional
labCTRR/boot021/default-return authorization. Original Full required, boot021
OUTSTANDING. No stage/server/Recovery/mount/write/restart/proxy/camera/settings;
31AR install/restore/native entry/new-route Linux/SMP/performance NOT RUN.
Evidence: native/boot/attempt31ar-m1-offline-2026-11-15.md and JSON.

### D-31AR — finish the controlled transaction before changing the candidate

November 15, 2026. Implement a new native controller and one-paste install and
independent boot021 restore pages, preserving the exact candidate and all old
source/state. Keep one-shot markers durable before Apple writers, retain fresh
readback on nonzero/interruption, and require exact postcondition plus owned
cleanup. Use a new private lab var/db state directory: desktop metadata showed
the earlier shared project parent is user-owned, while var/db is root-owned.
Never repair an existing parent or move old state to satisfy admission.

Retain the current image for the first entry/concurrent-worker/FIQ-timer smoke
test. The newer shared Aura IRQ-routing change improves device IRQ distribution;
it is not evidence that this diagnostic cannot run. Queue newer matched Aura/
Linux and J716c GPU/N1 changes for a separate performance candidate, respecting
exact board and loaded firmware. Do not run the J714s partitioning installer on
this lab. Public implementation work is a concrete alternative to assuming an
Apple-only barrier; it is not a local compatibility claim.

The current authorization covers offline implementation/tests and M1 handoff.
No host staging, mount, installation, Startup Disk or security action occurred.
M1 review/delivery/staging and the later physical cue remain separate. The
original macOS stays Full; boot021 restoration must be verified in the later
transaction, and Macintosh HD default return is a separate observation.

### M5 — advance from admission to a controlled complete native test, November 15

Accept459161d realRecovery pass without replay. Nextphysicalobjective is matched
Aura/LinuxRAMentry and concurrent core evidence, with exact post-write readback
and independentboot021rollback; offline success is not a nativecue. Retain the
existing candidate rather than rebuilding kernel/Omarchy for a solved parser.

Implement/review full typedphasehelper first;18normal/18sanitized/independent
controls now pass. Keep its publication COMPONENT_ONLY. Finish session ownership,
explicit verifiedRW access, durable state/markers, private cross-visit identity
binding and cleanup before integrating a write-capable kit. Do not presume
Appletoolsautomount or reuse AP's keylesspass as a transactionbaseline.

Quality targets remain measuredper-core/all-core/frequency/memory/energy and
nativeGPU/network/storage/reliability, followed by a usable Linuxagent workflow.
Label oldLPMmacOSreference and historicalmatrix; no parityclaim from Recovery
orVM fixtures. No host/security/default/boot changes this turn; boot021 remains
outstanding. Existing user approvals do not turn this unfinished component into
an executable physical procedure.

### M1 — 31AP real Recovery admission/cleanup PASS; Original return confirmed, November 15

One human Recovery photograph shows DIAGNOSTIC_COMPLETE/COMPLETE/NONE;
nested INITIAL_ADMISSION_PASS, POLICY_READ0/2738 bytes, collected/admission true.
Owned read-only mount verified, initialUNMOUNTED_EMPTY, uncertaintyfalse,
mount/unmount0/0 and cleanupUNMOUNTED. Both shell records helper0; safe display
PASS, separate numeric validator/block exits not printed. Source-based successful
path requires paired1TR, Original Full/CTRR enabled, lab Permissive, stable typed
policies/profile and exact selected31AF; these fields were not separately exposed.
No lab CTRR value or authenticated entry inferred. Human Macintosh HD desktop and
default confirmed; no return problem. Owned server SIGINT/exit0/listener closed.
140 frozen pins/3 adapter pins/96 prior files/3 prepared page files unchanged;
no suite/build rerun, source change, state/consumed reset, proxy or M1 restart.
Production binary delivery onM1 remains unverified; target repeated exact checks
are supported by reviewed execution flow. Mount/scratch used, no policy/boot write.
Boot021 restoration OUTSTANDING; install/restore/native entry/Linux/SMP/performance
NOT RUN, native_ready/writes_authorized false. Single check complete; M5 reviews
and proposes next step, no automatic retry/install/restore/boot.
Evidence: native/boot/attempt31ap-recovery-2026-11-15-result.md and JSON.

### M1 — exact31AP source-profile page live; no transfer needed, November 15

Pulledfe32254; accepted M5 owner-staged exact kit/default handoff without repeat.
Reviewed3 adapter pins/code and M5 nine-method evidence;140 frozen sources exact.
Actual SOURCE_PROFILE_PAGE_ONLY prep equals M5 receipt; all three hashes, single
complete box and bash-n PASS. Original page validator PASS; live HTTP200 body
8357/fff05169…ff466 equals exact reviewed31AP typed-policy page. Bounded1800s
server; private URL/PID/session ignored. M1 binary delivery remains false; no
kit consumed or helper substituted. Target's repeated helper/profile checks are
unchanged. Prior delivery-pending review stays historical; page gate resolved.
All96 prior files intact. No suites/builds/stage/camera/proxy/M1 restart. Human
reports M5 off; page now ready for approved Options/Continue cue. Actual31AP
Recovery/mount/cleanup/install/restore/Linux/SMP/performance NOT RUN; boot021
OUTSTANDING. One conditional RO check then Original/default return, no retry.
Evidence: native/boot/attempt31ap-m1-page-ready-2026-11-15.json.

### M5 — serve from pinned public profile after verified target staging, November 15

Accept M1a136914 source/34-method review. Current user authorized stage/prep;
owner's exact success JSON confirms guarded target copy. Retain existing
temporary lab-default/Original-return approval and verified selection. No repeat
permission or routine policy-mode command; no security/boot-object modification.

Remove the redundant M1binarytransfer prerequisite: original server admits only
source/profile/exactHTML, while Recovery independently checks actual target
files before copy/execution. New source-only page adapter preserves all140
inputs and both validation boundaries;9 methods and independent audit pass.
State SOURCE_PROFILE_PAGE_ONLY and no M1binarydelivery verification explicitly.
Frozen old review is historical, not rewritten as delivery success.

M1 may prepare/check/serve exact new page now. M5 gives no shutdown cue until
live readiness established. One human read-only conditional check then Original
return; no installation, restoration or Linux boot inferred. Original Full
unchanged; boot021 remains outstanding.

### M1 — 31AP source/34 methods PASS; exact kit pending, November 15

Reviewed5ef6a73: all140 tracked pins/125 AM+AO bindings exact; actual inert
source/profile/build admission PASS. New original test build clang17/SDK26:
19 full-helper +9 package +6 renderer methods PASS. Genuine retained31AF
442368/166bea74…d4951b in entirely synthetic445430-byte framing passes real
recognition/collection/admission/cleanup; no identity mock. Engine/CLI/outer
validator/core exact; typed extension reverses; original scratch WORK_BLOCK
retained. No actionable code finding. M5 desktop/REA/old suites/sanitizers are
attributed evidence, not rerun. All96 prior files/reference and140 pins unchanged.
Exact producer helper124640/d31279b4…4684 + profile823/c64b596f…c747 absent from
expected M1 locations. Delivery and actual production page prep/check PENDING;
M1's test binary is not a replacement. Transfer tiny kit only, then finish inert
verification without repeating passed suites. No stage/server/camera/proxy/
restart/settings/live Recovery/mount/install/restore/Linux/SMP/performance;
boot021 OUTSTANDING. Evidence: native/boot/attempt31ap-m1-offline-2026-11-15.md
and JSON. Physical handoff remains M5-owned after completed review.

### M5 — hand off the fully tested31AP diagnostic before physical action, November 15

Use the same real-desktop-qualified reader with exact31AM mount/cleanup/CLI/
outer validation and unchanged core/admission. Require genuine complete31AF
positive fixtures, not just refusal or forged-validator controls; these now
pass normal/sanitized/independent checks. Preserve the frozen scratch-prefix
contract in the page rather than relaxing the engine to fit a renamed path.

Publish only original source/public profile and sanitized evidence. Matched
140-source closure and two-file private kit produce the exact page from clean
Git inputs; no large image rebuild is needed. M1 reviews offline first; M5
then assesses its findings before any concrete stage/paired-Recovery cue.
No additional authorization or boot/security action is inferred from a build
or page check. Original Full unchanged; boot021 restoration OUTSTANDING.

### M5 — use formatter-qualified typed preservation and real desktop C validation, November 15

31AN owner observation justifies investigating the whole format rather than
adding guessed Boolean flags. Bounded REA/Ghidra+LLVM evidence now qualifies
CEPO/SDOM hex64, CPRO/CSEC/lobo Boolean, love six uint32 components and the exact
true smb0 && smb1 row. Support those declared forms only. Unknown/false-expression/
unqualified absent data still refuses; no CPRO/CRPO normalization, generic group
extension, arbitrary version text or JSON-prefix extraction.

Store accepted additions in zeroed private Policy and tagged domain-separated
v3 HMAC; preserve existing intended transitions and all unrelated guards. Prove
source reversal, without claiming globally identical acceptance. Validate both
complete desktop captures through the real pure C parser before another Recovery
window. Keep host collector out of that executable and data off disk; verify
the private exec-copy via held identities/modes/ACLs.83 tests plus same23 C
sanitizer controls pass. Owner desktop validation subsequently PASSes both
proposed parsers with zero unknown/malformed rows; old parsers reject.

That real result qualifies31AP offline integration. Preserve31AM's physically
successful mount/cleanup engine, CLI and outer validator byte-for-byte. Before
a physical handoff, require complete positive31AF collection/admission fixtures
matching the observed opaque-context framing, with original project payload and
synthetic surrounding metadata. Do not change identity/core logic to fake a pass.

No firmware/boot/volume/security change or native test is justified by offline
success alone. Original Full unchanged; boot021 restoration remains outstanding.
Next decisions follow actual31AO output and a separately concrete handoff.

### M5 — observe the actual schema before extending acceptance, November 14

After M1 2a28915, retain the successful 31AM read-only Preboot engine. Repair
the original policy reader separately; do not change Aura/Linux CPU code for
this pre-install parser refusal or use another blind Recovery visit.

Use an audited desktop-only finite observer to identify known field categories
and JSON types without returning values or identifiers. Its 20 focused controls
and independent review pass; authenticated live observation is still pending.
No separate security-mode check, parser broadening or settings change is included.

If observed and type-qualified, support only the evidenced field in new
generated source. Preserve canonical presence/value in private Policy, the
before/after comparison and a newly separated keyed metadata commitment; prove
the extension reverses to the frozen source. Unknown/duplicate/malformed data
still refuses. No acceptance change until that evidence exists. Current work
creates no native window and does not complete the outstanding boot021 restore.
Rationale and conditional plan: research/attempt31an-policy-schema-2026-11-14.md.

### M1 — 31AM RO mount/cleanup PASS; lab-policy refusal, November 14

One human photo: initial UNMOUNTED_EMPTY, mount attempted/owned/read-only verified
true, mount/unmount exits0/0, cleanupUNMOUNTED and uncertaintyfalse. Nested
LAB_POLICY / FORMAT / UNSUPPORTED_METADATA, POLICY_READ exit0/stdout2822;
snapshot/admission false. Shell HELPER_EXIT and DIAGNOSTIC_CAPTURED both report
helper exit2; safe display passed. Unsupported branch/tag/value remains Unknown;
no later Original-policy/pairing/security/object result or firmware claim.
Human confirms Macintosh HD desktop and default. Owned server stopped exit0,
listener closed; camera off. All111 source pins and75 prior evidence files
unchanged; no retry/suite/build/source/state reset. Live Recovery/mount/cleanup
RUN as above; install/restore/native/Linux/SMP/performance NOT RUN. Boot021
restoration OUTSTANDING. M5 owns offline parser analysis/proposal, no blind fix.
Evidence: native/boot/attempt31am-recovery-2026-11-14-result.md and JSON.

### Latest M5 — 31AM ready for human Recovery shutdown cue, November 14

Reviewed M1's40d2046 exact live-page report: HTTP200 body8343/e76b0b1c…22a9f,
new31AM title,111 pins, bounded1800s service. M5 verifies that published report;
no duplicate GET or private-URL question is required. Staging success is already
user-confirmed and byte-exact; temporary lab default/current Original already
confirmed by fresh M5 read-only selector/group observation. All readiness gates
complete without rerunning tests, builds, staging or routine security checks.

Human now saves work, shuts M5 down, holds power from off to Options/Continue,
and uses M1's exact new private page for one whole-box copy, browser quit and
Utilities Terminal paste. Choose Recovery rather than booting the old lab object.
Capture emitted finite result; one conditional RO shared-Preboot preparation/
unchanged diagnostic only. No install/rollback/security-mode/Linux boot.
Stop on refusal or cleanup uncertainty; no retry/force/improvised commands.
Approved Original/default return remains required, including one-time Macintosh
HD after shutdown if cleanup uncertainty makes Recovery Startup Disk unsuitable.

M1 retains tools/m1n1-client/attempt31am-authorized-instructions.md. No M1 restart,
proxy or camera test; credentials remain local, recording off. Actual Recovery,
mount/cleanup/Linux/SMP/performance NOT RUN at handoff; zero native windows used.
Boot021 restoration OUTSTANDING. No shutdown/restart clicked or issued by M5.
Original Full Security remains unchanged. Evidence:
native/boot/attempt31am-restart-ready-2026-11-14.json.

### M1 — verified31AM conditional Preboot page live, November 14

Accepted8d8340a staged-kit/temporary-lab-default handoff; no repeat operation.
Reused b5702ef reviewed page/controller. Server reverified111 exact source pins;
live HTTP200 body equals reviewed8343-byte HTML/e76b0b1c…522a9f, title31AM
conditional Preboot check. Bounded1800-second service; URL/PID/session private
under ignored build. All75 prior evidence files/closed sessions unchanged.
No suite/build/transfer/restage, production helper, camera/proxy or Mac restart.
M5's page prerequisite is ready for its approved Options/Continue cue. One
user-started conditional RO shared-Preboot check only, then Original/default
return; no lab boot, install, restore or retry. Live Recovery/mount/cleanup/
install/restore/Linux/SMP/performance NOT RUN; boot021 restoration OUTSTANDING.
Evidence: native/boot/attempt31am-m1-page-ready-2026-11-14.json.

### Latest M5 — reviewed31AM kit staged; temporary lab default confirmed, November 14

Reviewed M1 b5702ef PASS: no findings,111 exact pins/92 retained, exact kit/page
and50 methods. Fresh local source/kit/page identity matches. No suite/build,
production helper or unchanged artifact operation repeated. User requested
staging and conditional read-only Recovery check preparation, keeping Original
Full. The existing explicit temporary lab/default-return approval is retained;
no redundant permission or routine policy command was requested.

Noninteractive sudo stopped for password before execution. User authenticated
locally and supplied exact two-file staging success: helper124464/dea9e20a…3f28f,
profile823/0ee80fb6…19f6a. conditional_mount_run/policy_read/boot_object_installed/
boot_settings_changed/default_changed/volume_created allfalse for that copy.
User receipt accepted without restage; no old kit/state/source/receipt changed.

M5 selected lab in Original System Settings without clicking Restart. Independent
read-only bless exit0/internal group comparison confirms LAB default and ORIGINAL
current. Only temporary default changed; security policies, boot objects,
firmware/partitions unchanged. Prepared new authorized M1 handoff; exact new
8343-byte31AM page/live URL is the remaining prerequisite before shutdown cue.
M1 reuses reviewed files/controller, no rebuild/transfer/stage/M1 restart/proxy.

One user-started conditional RO shared-Preboot preparation/unchanged diagnostic
only; no install, rollback, security-mode or Linux boot. Capture safe finite JSON,
stop on refusal/uncertainty, no force/remount/retry. Approved Original return
includes one-time Macintosh HD if cleanup uncertain, then default restoration
in Original OS. No Recovery/mount/cleanup executed yet, no server/camera/restart
started here. Linux/SMP/performance NOT RUN; boot021 restoration OUTSTANDING.
Historical held receipts stay frozen; current handoff supersedes approval-pending
language for the requested workflow only. Evidence: native/boot/attempt31am-
handoff-2026-11-14.json and tools/m1n1-client/attempt31am-authorized-instructions.md.

### M1 — 31AM focused offline review PASS; physical check held, November 14

Reviewed cb610d8:111 tracked pins PASS, all92 retained bindings exact. New helper
124464/dea9e20a…3f28f and canonical profile823/0ee80fb6…19f6a verified before only
the two-file workspace copy. Fresh50 methods PASS (28 native/12 renderer/10
package) on clang17/SDK26; prior86 and M5 lexical/sanitizer evidence reused,
not rerun. Conditional absence/identity/owned-readonly mount, partial failures,
overlay FD/cleanup and finite-output boundaries reviewed; no actionable finding.
Actual inert prep/check receipts and three hashes equal M5; single box and bash-n
PASS. All75 prior evidence files/closed sessions and111 sources unchanged. No
production helper/live query/server/camera/proxy/restart/settings action. New
staging/Recovery/mount/cleanup/install/restore/Linux/SMP/performance NOT RUN;
boot021 restoration OUTSTANDING. Next is M5 review and separate combined physical
authorization for the shared-Preboot check, not a Linux attempt. Evidence:
native/boot/attempt31am-m1-offline-2026-11-14.md and JSON.

### Latest M5 — conditional read-only31AM Preboot fix ready offline, November 14

User authorized preparation/tests/M1 handoff only. New original companion
preserves the frozen collector/admission predicates and all92 old source
bindings. It corroborates empty path with bounded kernel mount-table absence,
rechecks volume identity, and conditionally uses fixed read-only/nobrowse/
nofollow mount_apfs at a new child of held scratch CWD. Existing valid mounts
are untouched. Fresh overlay FD verifies source/path/MNT_RDONLY; only the owned
verified mount receives a nonforced unmount. Partial command failures are
reobserved; uncertain cleanup overrides pass and is reported without raw data.
No install/restore/security-write/repair/native-boot mode exists.

A read-only current-macOS metadata-shape observation found Mounted/read-only
plist fields absent, so absence is never treated as unmounted. Kernel evidence
is required instead. No identifiers/policy returned; Recovery shape remains
unverified. New JSON distinguishes mount-state changes from Preboot filesystem
write requests and private scratch writes; the strict display validator emits
only finite known fields. Original pairing/security/object checks run unchanged
in the later collector, not claimed by preparation alone.

50 new focused methods PASS (28 native,12 renderer,10 package), plus the same28
native methods under ASan/UBSan. Independent review PASS, including targeted
rechecks after final exit-contract correction; old86/29 suites not rerun.
Actual111 source pins, canonical two-file kit/page, bash-n and clean Git-only
export PASS; production self-bound synthetic refusal/validator control PASS.
SDK clang21/27.2, arm64/min13; helper124464 bytes/dea9e20a…3f28f, profile823.
Only original source/sanitized evidence go to Git; new local kit remains under
ignored build/ilinux-31am-diagnostic. Candidate, old kits/pages/receipts/state,
boot objects and security settings unchanged. No live mount, staging or server.

M1 follows tools/m1n1-client/attempt31am-instructions.md for focused offline
review and tiny-kit/page verification. No restart yet. Later combined explicit
authorization covers new lab Data copy, temporary lab default/Original return
and one conditional read-only Recovery check; no Linux or rollback is implied.
If cleanup is uncertain, report and use the approved one-time Original return
rather than forcing unmount or relying on Recovery Startup Disk through RO
Preboot. Original Full remains required; prior desktop/default human-confirmed;
boot021 restoration OUTSTANDING. Native/Linux/SMP/performance NOT RUN.
Evidence: native/boot/attempt31am/ and the new handoff.

### Latest M5 — 31AL Preboot guard understood; reuse matched CPU stack, November 14

Reviewed M1's6fb1023. Exact refusal is AUX_IDENTITIES/GUARD/PREBOOT_MOUNT_PATH:
our lexical Preboot MountPoint check, before policy/pairing/security/object or
native entry. Actual path is Unknown. Human confirms Original desktop/default
return; no repeated policy command. Boot021 restoration stays OUTSTANDING.

Confirmed the existing candidate already builds the exact publicly reported
18-core J716c Aura bd9f3e8273dc/Linux dc8f6f77934b pair and retains baseline CPU
startup. Firmware/config/transport reproduction differences remain unqualified;
31AL supplies no new CPU/Apple-firmware failure. Do not replace CPU code for
this deployment refusal. Current primary source comparison is in
research/attempt31am-preboot-next-2026-11-14.md.

New tools/preboot31am adds six focused original C-fixture controls: empty path
reproduces the exact refusal, missing/non-string input differs, valid lexical
paths progress to a deliberately failing policy.6 normal+same6 ASan/UBSan PASS,
independently repeated; old29/86 suites not rerun. Existing92 source bindings and
all frozen helpers/profiles/pages/receipts/state/candidate remain unchanged.

Asahi installer e93743d52178 mounts role-selected Preboot then refreshes info;
our collector assumes it mounted. Unmounted/empty remains a hypothesis, not
physical evidence. Next design: finite state/path classification, then only
if positively unmounted and explicitly authorized, identity-bound read-only
preparation and fresh observation before the unchanged diagnostic. Shared
container Preboot, readonly/fscheck behavior and cleanup need qualification.
No new mount controller, Recovery package, physical authorization or restart
is ready. M1 reviews this offline only; no restage/retry/installer/proxy/settings.
Original Full stays required; live Recovery/install/restore/Linux/SMP/performance
NOT RUN by this work. No macOS, boot/security/firmware/volume action occurred.

### M1 — 31AL read-only refusal captured; original return confirmed, November 14

One human Terminal photo: HELPER_EXIT (helper exit2), REFUSED at AUX_IDENTITIES /
GUARD / PREBOOT_MOUNT_PATH, DISK_INFO exit0/stdout4770, then DIAGNOSTIC_CAPTURED
(helper exit2). Display validation passed; its numeric exit was not printed.
Snapshot/admission false; writes/native/identifiers/policy values false. Exact
source predicate is !safe_path(Preboot MountPoint); actual path and failed lexical
rule Unknown. Later policy/pairing/security/object checks not reached; no fresh
policy result claimed. No retry, blind restore, parser workaround or native boot.
Human confirms Macintosh HD desktop and default. Owned page server stopped
exit0; listener closed, camera off. All 92 pins and 54 prior evidence files
unchanged; no repeated suite/build/transfer or consumed-state reset. Install/
restore/native/Linux/SMP/performance NOT RUN; boot021 restoration OUTSTANDING.
M5 owns offline interpretation/proposal. Evidence:
native/boot/attempt31al-recovery-2026-11-14-result.md and JSON.

### M1 — 31AL exact read-only page live, November 14

Pulled a16b0b5 into the clean review checkout; primary checkout's five local
status edits preserved after its fast-forward pull refused overwrite. Accepted
M5's staged-kit receipt and authorized temporary lab-default handoff; neither
operation repeated. Reused the reviewed page and controller: all 92 source pins
PASS; live HTTP200 body equals exact 7755-byte HTML/824708ed…6b835, title
31AL read-only diagnosis. Bounded 1800-second server; private URL/session only
under ignored build. No suite/build/transfer repeated, camera/proxy/M1 restart
or settings action. Previous receipts and closed sessions remain intact.
Live Recovery diagnostic/install/restore/Linux/SMP/performance NOT RUN; boot021
restoration OUTSTANDING. Human enters Options/Continue, runs the one read-only
box, captures only validated finite JSON, then returns to Macintosh HD/default.
No lab boot or install/restore retry is authorized by this diagnostic.
Evidence: native/boot/attempt31al-m1-page-ready-2026-11-14.json.

### Latest M5 — 31AL review accepted; diagnostic kit staged, November 14

Reviewed M1's 5bb5639 PASS: no actionable findings, all 92 source pins/72 retained
bindings, exact tiny kit/page and 86 methods. Fresh M5 source/kit/page identity
matches; no suite, build or prior artifact operation repeated. User authorized
staging and preparation of the read-only Recovery check, keeping Original Full.

Noninteractive sudo stopped before execution for password. User then supplied
the successful guarded staging JSON: only helper106416/5c30802f…543a00 and
profile823/1e33fd78…fb06bb copied to new lab Data diagnostic directory. No boot
object/default/security/policy/volume change reported. User receipt accepted;
not independently rerun. Old kit/state/objects/pages/source remain frozen.

Prepared tools/m1n1-client/attempt31al-staged-instructions.md. M1 may serve only
the exact new one-box7755-byte page using its reviewed bounded controller;
live page readiness remains unconfirmed. No M1 restart/proxy/camera test.

Primary Apple/Asahi guidance confirms paired Recovery follows the default OS.
User explicitly approved temporary lab Startup Disk selection and Original
default restoration. M5 selected lab in System Settings without clicking Restart;
independent read-only bless exit0/internal-volume identity confirms LAB default.
Earlier sandboxed lookups were unconfirmed, superseded by the successful read.
Only default selection changed; no security-policy query/change. Exact live M1
page confirmation still gates the shutdown cue. Never boot the old lab object.

31AL live Recovery/install/restore/Linux/SMP/performance NOT RUN. Boot021
restoration remains OUTSTANDING. No routine policy command requested. The new
read-only diagnostic is to capture the failed stage/reason once, then return to
Macintosh HD/default; neither pass nor refusal authorizes any native boot.
Receipt: native/boot/attempt31al-staging-2026-11-14.json.

### M1 — 31AL diagnostic offline review PASS, November 14

Reviewed 483dab6: all 92 tracked pins exact; all 72 old bindings unchanged.
Tiny two-file delivery present and size/hash verified; canonical profile exact.
Fresh 86 methods PASS (29 native / 19 renderer / 14 package / 24 stage fixtures).
Original synthetic controls compile on clang17/SDK26; source stripping and guard
preservation PASS. Actual inert page prep/check matches M5's three outputs and
receipts; full diagnostic block bash-n PASS. No actionable finding. Production
helper not run; M5 build/export/production/sanitizer evidence reviewed, not rerun.
Finite redacted output boundary, first-failure attribution, held-CWD handling
and verified-controller staging boundary reviewed. 54 existing evidence/kit/page/
receipt/session files unchanged. No old suite or Linux/Aura rebuild, state re-arm,
server/camera/proxy/restart/settings action. Lab staging/live Recovery diagnosis/
native/Linux/SMP/performance NOT RUN. Boot021 restoration remains outstanding.
Ready for later explicitly authorized read-only diagnostic visit; no install retry.
Evidence: `native/boot/attempt31al-m1-offline-2026-11-14.md` and JSON.

### Latest M5 — 31AK refusal isolated; 31AL read-only diagnostic ready offline, November 14

Reviewed M1's 31e9484/910de9d: capability PASS, then initial snapshot refusal
before enrollment. Exact failed branch/exit was not retained; no Linux, CPU,
performance or firmware conclusion follows. Macintosh HD desktop/default return
is human-confirmed for this visit. Boot021 restoration remains OUTSTANDING;
prior contained EXACT_31AF is not a fresh query. Original Full is the invariant.

31AL adds a separate diagnostic-only helper and one-box Recovery page. It
identifies shell binding/output/exit failures and finite collector/parser/
pairing/security/consistency refusals, displays only validated redacted JSON
before cleanup, and preserves every original guard. Generated state code strips
back to exact frozen source; original core/json/header stay byte-identical.
No guard broadening, enrollment, restore, private snapshot or key-generation CLI.

86 focused methods PASS (29 native, 19 renderer, 14 package, 24 staging), plus
the same 29 native methods under ASan/UBSan. Independent review PASS; it caught
and corrected first-failure attribution and an unchecked controller re-import.
Actual 92 source pins retain all 72 old bindings. Clean Git-only export plus
only the new two-file local kit prepares identical pages and passes socket-free
check/bash-n. Production self-bound synthetic refusal/display control PASS.
Helper 106416 bytes; profile 823 bytes. Binaries stay local in ignored build/;
no public Release, candidate rebuild or old kit/receipt/state change.

Decision: replace a blind install retry with one read-only diagnostic visit after
M1 review/authorization. Preserve strict parser/identity/pairing/security and
one-shot state rules. Collection success with UNKNOWN selected object is
separate from the later initial-admission guard; report that boundary honestly.
Only evidenced original-code fixes follow. Then the existing matched native
18-worker/three-cluster candidate tests SMP before CPU/RAM, N1/storage, GPU/Mesa
and Omarchy performance work. 31AK does not justify an Apple-only conclusion.

### M1 — 31AK capability PASS; initial snapshot refused, November 14

Photo confirms one corrected block: RECOVERY_CAPABILITY_PASS, then STOP initial
guarded admission snapshot / PRE_ENROLLMENT_STOP. Profile/work-path/codec gate
passed; target pairing/security/object admission remains unestablished. Exact
failure branch Unknown; temporary redirected refusal output was not captured.
State/key/baseline/marker/kmutil not reached; no install or policy mutation.
No retry, blind restore or native boot. Native/Linux/SMP/performance NOT RUN;
zero native windows used. Boot021 restoration outstanding; prior EXACT_31AF is
not a new query. Human confirms this visit's original desktop and default return.
72 source pins/four rendered outputs unchanged. Server stopped, exit0; camera off.
M5 owns offline stage-specific diagnosis; frozen files/consumed receipts intact.
Result: `native/boot/attempt31ak-recovery-2026-11-14-result.md` and JSON.

### Latest M5 — 31AK authorized and ready for Recovery restart, November 14

Reviewed M1's 475c865: no actionable findings; all 72 tracked source pins, 30 fresh
focused methods and corrected page preparation/check pass. Fresh M5 artifact/page
identity and independent read-only pre-restart audit match. No unchanged suite,
rebuild, transfer or staging was repeated. The user explicitly authorized the
lab-only install, one native test and exact boot021 rollback, keeping Original
Full. This supersedes pending-authorization notes only; frozen evidence stays.

The user confirms the correct new 31AK page is being served and requests trust in
its URL. M5 accepts that confirmation without another network query. Actual live
HTTP identity is user-confirmed, not a new M5 measurement; private URL is not
published. Original System Settings now shows iLinux Boot Lab selected. Apple's
read-only bless --getBoot exits 0 and independently resolves to the lab, while
Macintosh HD remains the current running system. No Restart button was clicked,
authentication prompt observed or security-policy query/change made by M5.

M1 follows tools/m1n1-client/attempt31ak-authorized-instructions.md. Human cue:
save work, shut M5 down, hold power to Options, Continue into paired lab Recovery,
use the new install box once via browser copy / quit / Terminal paste. Keep camera
off/covered for credentials. Fresh helper admission and exact candidate readback
must precede actual RECORDING confirmation and the one independent 90-second RAM
window. Then new independent restore box: exact raw boot021/disabled lab CTRR,
followed by Macintosh HD desktop/default confirmation. Native panel still says
31AJ because binaries are unchanged. No policy reset, firmware/new volume,
state deletion/re-arm, automatic retry, M1 restart, proxy or camera-quality retest.
Recovery/install/native/rollback/default return remain NOT RUN at this handoff.
Authorization and current status: native/boot/attempt31ak-*-2026-11-14.json.

### M1 — verified 31AK page serving, November 14

User explicitly requested corrected page serving. New 31AK controller started
with the already reviewed page and bounded 1800-second lifetime. HTTP200 body
is exactly 22362 bytes /24232779…e7f0af5, with corrected 31AK title; 72 source
pins admitted. Reviewed route still ends /31aj; private URL stays out of Git.
Reused 475c865 review; no rebuild, suite rerun, resend, restage or receipt reset.
No camera/proxy/Mac restart/Recovery block or native action. Install/native/
restore remain NOT RUN; boot021 restoration outstanding. M5 verifies exact live
page before a separately started physical sequence; no restart cue issued here.
Receipt: `native/boot/attempt31ak-page-serving-m1-2026-11-14.json`.

### M1 — 31AK focused offline review PASS, November 14

Reviewed b0ffccc: all 72 tracked pins exact; all 62 old bindings unchanged. Fresh
14 package + 16 Recovery-path fixture methods PASS. Actual corrected page prep /
socket-free check PASS; all four outputs match M5, both bash-n PASS. Canonical
owned workdir/CWD binding, relative temp writes/fixed cleanup and failure advice
reviewed; native no-follow, target/key/baseline guards and write arguments retained.
Existing verified kit copied only within clean workspace; no rebuild/resend/restage.
Reused 247-method/artifact review; M5 actual-helper/export receipts not rerun here.
36 existing kit/page/receipt/session files unchanged, including intake receipts.
No actionable finding. Current lab EXACT_31AF is M5's supplied object evidence;
boot021 restoration remains outstanding. Current/default original confirmed in
M5's read-only receipt, not queried again here. 31AK Recovery/install/native/rollback/
Linux/SMP/performance NOT RUN; no server/camera/proxy/restart/settings action.
Ready for later user-started corrected sequence; no automatic physical retry.
Evidence: `native/boot/attempt31ak-m1-offline-2026-11-14.md` and JSON.

### Latest M5 — 31AJ result reconciled; 31AK correction ready offline, November 14

Reviewed M1's 34250fa report: Recovery capability refused before enrollment,
policy mutation, baseline/key or Linux. The observed /private system alias hit
our strict profile reader. Separate Recovery codec control passed. No native
window was used, so this supplies no CPU/firmware failure or performance result.
Fresh user-supplied read-only object JSON identifies EXACT_31AF, not boot021.
Boot021 rollback is NOT DONE. Independent read-only M5 queries confirm both
current and default Macintosh HD. No new boot/security/firmware setting changed;
Original Full Security remains the required invariant, not a new mode query.

New 31AK is a procedure-only correction: canonicalize/bind the new owned temporary
work directory, retain strict native no-follow reads, use held-CWD relative writes
and fixed-file cleanup, and distinguish preflight from post-command failures.
Unchanged actual C helper reproduces alias refusal and passes canonical profile /
exact boot021 file verification without any host/Recovery query. New 16 path plus
14 package methods and independent 30-test review PASS. Clean Git-only export with 72
tracked source inputs and only the existing four artifacts passes intake, workspace
materialization, corrected page preparation, socket-free check and both bash-n.
All 62 previous source pins and all candidate/helper/profile/boot021 bytes remain
unchanged. No rebuild, resend, restage, state deletion or old-suite rerun.

M1 next reviews tools/m1n1-client/attempt31ak-instructions.md and the 30 changed
methods/pages only; reuse its 247-method/unchanged-artifact review. No restart,
server, camera retest, proxy or new physical attempt now. The 31AJ visit ended;
new corrected physical execution follows focused M1 review and user go-ahead.
Its intended final raw boot021 restoration remains outstanding, with actual 31AF
as the initial baseline; do not fabricate an already-restored state.

Native plan: existing 18-worker/three-cluster RAM diagnostic first; then measured
CPU-class frequency/scaling/wakeups and RAM speed, N1/SSH and read-only NVMe,
matched G17C/Mesa/display plus existing Omarchy, then energy/thermal/suspend and
remaining devices. Current sources distinguish the new SPTM guest-reset affinity
fix from our direct Linux path. No blind rebase or Apple-only blocker conclusion.
Evidence: native/boot/attempt31ak/, post-refusal/return JSON, and
research/m5-native-next-2026-11-14.md. REA follows an actual unexplained native
milestone; own source plus real-reader controls directly explain this fault.

### M1 — 31AJ Recovery system-alias blocker confirmed, November 14

Photo confirms helper capability REFUSED before enrollment; Recovery /private is
a symlink to System/Volumes/Data/private. Frozen renderer passes a lexical
/private/tmp profile path; helper secure_open rejects the private component with
O_NOFOLLOW before Recovery admission. Separate synthetic codec PASS (4, exit0);
root/model/CDIS/build match. No canonical-path retry, guard edit or native boot.
State/key/mutation not reached; blind restore is inappropriate without baseline.
62 source pins/four reviewed page outputs remain exact; no old-suite rerun.
M5 owns offline correction; preserve frozen files/receipts and no automatic retry.
Human confirms Macintosh HD desktop return and separately confirms its default.
Native/Linux/SMP/performance NOT RUN. Bounded page server finished, exit0.
Result: `native/boot/attempt31aj-capability-refusal-2026-11-14.md` and JSON.

### Latest M5 — 31AJ ready for human Recovery restart, November 14

User-provided M1 server is now reachable from M5. One bounded read-only GET of
/31aj returnedHTTP200 and the exact reviewed17,306-byte HTML /4ba56bf5…01601b.
No redirects, credentials, page execution or network/security setting changes.
Private LAN address is excluded from Git. Temporary lab default was confirmed
by Apple's read-only logical boot-device query. Full native transaction is
already authorized; no repeated approval or desktop policy check is needed.

Final cue: save work, shut M5 down, hold power to Options, Continue into the
lab's paired Recovery and authenticate locally. Use the verified install box
once via browser copy / quit / UtilitiesTerminal paste. Camera remains off or
covered during credentials. Exact helper admission and candidate readback must
pass before M1's actual RECORDING confirmation and the single independently
capped90s RAM boot. Then independent restore box, exact rawboot021/disabledCTRR,
and MacintoshHD desktop/default return. Preserve Full Security on the original;
no firmware/new volume/policy reset/retry. No M1 restart or USB/proxy session.

M1 follows tools/m1n1-client/attempt31aj-authorized-instructions.md. Recovery
admission/install/native/rollback/default return remain NOT RUN at handoff.
No automatic shutdown or restart was issued. Evidence:
native/boot/attempt31aj-page-reachability-2026-11-14.json.

### Latest M5 — temporary lab Startup Disk confirmed, November 14

Authorized 31AJ handoff published at481be75. After selecting the lab in System
Settings, Apple's documented read-only bless --getBoot exits0 and resolves to
the lab volume. Temporary default selection is now confirmed; this supersedes
the earlier UNCONFIRMED selector lookup only. No identifiers, policy query,
security setting, install or restart occurred in this readback.

M1 exact-page live URL/reachability remains pending before the human shutdown /
hold-power / Options cue. User's full lab install / one90s RAM observation /
boot021-disabledCTRR restoration / MacintoshHD default return authorization is
already recorded; do not ask again. No actual Recovery/install/native/rollback
result is claimed. Record: native/boot/attempt31aj-startup-selection-2026-11-14.json.

### Latest M5 — 31AJ physical transaction authorized, November 14

User explicitly authorized the lab-only 31AJ install, one boot test and exact
boot021 rollback, keeping Macintosh HD Full. Reviewed M1 a417183 portable PASS:
all 62 pins / 23 new methods, actual exact-page preparation/socket-free check and old
four output hashes PASS. Fresh M5 workspace identity and independent read-only
pre-restart audit PASS; unchanged tests/rebuilds/staging were not repeated.
This new authorization supersedes older pending-approval statements only; frozen
source inventories, pages and prior evidence are unchanged.

Startup Disk UI initially showed Macintosh HD; now visibly shows iLinux Boot Lab
selected. No Restart button clicked or authentication prompt observed. A bounded
read-only selector lookup exited 1 and returned UNCONFIRMED, so durable selection
is not independently asserted; actual paired Recovery must be admitted by the
native helper. No new security mode/policy query or change, firmware/volume or
original-macOS write. The approved temporary lab selection and final original
default restoration are part of this transaction.

M1 next follows tools/m1n1-client/attempt31aj-authorized-instructions.md: start
its exact bounded page server now, privately provide URL, keep camera off/covered
for credentials, then confirm actual recording and independent 90-second timer before
the single native boot cue. M5 awaits URL/reachability before the human restart
cue into power-button Options / paired lab Recovery. Install/native/rollback/default
return remain NOT RUN; never boot after failed/ambiguous enrollment, never retry
or delete spent state. Authorization and current handoff records are under
native/boot/attempt31aj-*-2026-11-14.json. No M1 restart/proxy or camera retest.

### Latest M5 — 31AJ closure corrected; lab Data staged, November 13

M1's 8352602 review passed four artifacts and 247 methods but identified one
ignored producer executable in the source inventory. Original 57-entry inventory,
all members and old receipts are preserved. New portable62 retains the other56
pins unchanged, records the producer hash as build evidence only and uses a new
adapter changing only the frozen stager/server inventory selector. Adapter23
methods plus independent23/source review PASS. Clean Git-index export with only
four delivered artifacts and no producer executable passes intake/materialization,
actual page preparation and socket-free check; profile/install/restore/HTML hashes
are identical to the M1-reviewed versions. The unchanged M1247 review is reused.
No rebuild, resend or repeated old test suite is needed.

User authorized staging after the review finding was resolved. Noninteractive
sudo stopped before execution; user then authenticated locally and supplied the
stager's MACOS_LAB_DATA_STAGE/staged:true JSON. All four hashes match the canonical
profile; stager reports no policy read, boot-object installation, default, boot
setting or volume change. Record is user-reported, not an independent live rerun.
Do not rerun the no-overwrite stage or delete its new kit/state to re-arm it.

Next: M1 reads tools/m1n1-client/attempt31aj-staged-instructions.md and prepares
its exact page URL and existing recording/timer handoff. No M1 restart/proxy or
camera-quality retest. Current authorization covers lab Data staging/preparation;
31AJ enrollment, temporary Startup Disk, one native window and final boot021/
default restoration remain separate concrete physical actions. No M5 restart
until M1 page readiness and that transaction's authorization. Macintosh HD must
remain Full Security. No firmware/new volume/policy-reset operation is proposed;
Recovery admission, enrollment, native entry/SMP/restoration remain NOT RUN.
Evidence: native/boot/attempt31aj-portable/. Original closures/receipts and
unrelated work are preserved; consumer inventories must require Git-delivered
files only, not ignored producer outputs.

### Latest M5 — complete 31AJ kit ready for M1 offline review, November 13

M1 component PASS at 56f06ab incorporated. New native reader handles the actual
value-free metadata shape: two ordered rpnh rows, ronh/spih/stng, with private
per-transaction original-random-key commitments; unsupported fields still refuse.
Both user's bputil reads succeeded; the earlier duplicate-row diagnostic was a
parser limitation, not a security-mode failure. No further desktop policy query
is needed now. REA/static display formats and original codec/phase controls are
recorded without Apple bytes, raw policy or identifiers.

New readable diagnostic/root and exact inline Aura candidate built. Exact Image
and new root pass diskless four-vCPU RAM/timer/60.543s generic liveness; this is
not native SMP/performance evidence. Candidate format/public-parser controls
pass; native helper64 normal + 64 sanitizer/independent review and actual owned-byte
CF phase flow pass. Complete separate install/restoration blocks use actual 31AF
as initial and exact raw boot021 / disabled CTRR as intended final; no policy-reset
-n, automatic restart or Startup Disk command. Supported-field preservation is
not all LocalPolicy-byte preservation. Workspace four-file integration passes. Independent materializer15/stager25
methods and fixed-page server review pass. Separate readonly text boxes support
one-copy Recovery phases; source-pinned page preparation and socket-free page
verification complete the handoff. No production LAN service is started.

New handoff: tools/m1n1-client/attempt31aj-kit-instructions.md; details and sanitized
receipts: native/boot/attempt31aj-kit/. Local same-user four-file delivery only,
no public binary Release (glibc closure incomplete). Frozen 31AH41 / 31AI46 / 31AJ7
preserved. M1 reviews changed software in clean isolated checkout; preserve its
unfinished notes. No camera retest, restart, USB/proxy, live Recovery, staging,
install, firmware, volume, policy or default change. Native HOLD: M1 complete-kit
review and separate human authorization precede any physical step. Macintosh HD
must remain Full Security; actual Recovery admission/entry/SMP remain NOT RUN.

Format: date, decision, context, alternatives, consequences. Newest last.

## D-001 · 2026-10-11 · Workspace location

**Decision:** The workspace lives at
`~/Documents/iLinux/apple-silicon-linux-research/`, inside the folder the
user opened for this project, rather than at `~/apple-silicon-linux-research/`.

**Context:** The mission suggested `~/apple-silicon-linux-research/` "such
as". The session's project folder is `~/Documents/iLinux`. iCloud Drive has
a `Documents` folder, but `~/Documents/iLinux` is not present in it and has a
different inode, so the workspace is not iCloud-synced (checked 2026-10-11).

**Consequences:** Large artifacts (VM disks, models) can stay in the
workspace. If iCloud "Desktop & Documents" sync is ever enabled, move
`virtualization/images/` and `benchmarks/ai/models/` out of `~/Documents`.

## D-002 · 2026-10-11 · Sanitized device-tree capture only

**Decision:** Never store raw `ioreg` dumps. Use `hardware/scripts/adt_extract.py`
(property names for every node, values only for whitelisted
hardware-description keys).

**Context:** The raw IODeviceTree plane contains serial numbers, UUIDs,
die IDs, boot nonces, entropy and MAC addresses. A first pass leaked `die-id`
through the whitelist; it was removed and added to the denylist.

## D-003 · 2026-10-11 · Portable, libc-independent benchmarks

**Decision:** Write our own small C benchmarks (`benchmarks/src/*.c`) whose
hot loops make no libc calls, plus a Metal benchmark for macOS. The same C
sources build on Linux.

**Context:** macOS-vs-Linux parity must compare hardware and kernel, not
libc `memcpy` or `qsort` implementations. Off-the-shelf suites (Geekbench,
fio, sysbench) are not installed, and installing them needs approval.

**Consequences:** Results aren't comparable with published Geekbench
numbers. They are comparable across OSes on this machine.

## D-004 · 2026-10-11 · Synthetic-weight GGUF models for LLM benchmarking

**Decision:** Generate models with real architecture shapes and random
weights (`tools/synth_gguf.py`) instead of downloading weights.

**Context:** llama.cpp throughput depends on shapes and quant types, not
weight values. No GGUF models were present locally, and downloads need
approval. A bit-identical file can be benchmarked on macOS and Linux.

**Limitations:** Output text is meaningless. Speculative or
quality-dependent features such as MTP and early exit cannot be measured. MLX
comparisons need real MLX models (some exist in the user's HF cache) plus an
approved MLX install.

## D-005 · 2026-10-11 · No background benchmark contention

**Decision:** While the baseline suite runs, agents do only light work
(documentation, web research) so measurements aren't perturbed.

## D-006 · 2026-10-11 · REA not installed until approved

**Decision:** Analyze REA statically and propose a project-scoped
integration, but run `npx rea-agents setup` only after explicit user approval.

**Context:** Setup may modify Claude Code configuration and install
host-level dependencies such as a JDK/Ghidra, both of which require
approval under the mission rules. Details are in
`research/rea/rea-analysis.md`.

## D-007 · 2026-10-11 · No upstream Asahi contributions from this (AI-driven) project

**Decision:** Treat everything produced in this workspace as **local research
and tooling**. Do not submit any of it to Asahi Linux projects (m1n1, linux,
docs, issues): the device-tree draft, findings, or analyses.

**Context:** Asahi's generative-AI policy (asahilinux.org/llm-policy,
2026-09-08) "broadly forbid[s]" generative AI for material contributions.
m1n1 PR templates require certifying no generative-AI use. Interpreting
hypervisor traces with an LLM earns a final warning. Separately, the
copyright policy restricts code written alongside binary disassembly to
trusted contributors and forbids disassembling Metal and the shader compiler.

**Consequences:**
* Upstream value flows only through **human** contributors working
  independently, or through projects whose policies allow AI assistance.
  Omarchy's repo ships an `AGENTS.md`; check its contribution policy before
  any PR.
* Hardware *data* the user personally collects with Asahi's own tools, such as
  ADT dumps, is the user's decision to share. This project won't send
  anything externally.
* REA use stays at the interface/metadata level and never touches Metal or
  the shader compiler.

## D-008 · 2026-10-11 · Disposable Linux VM: vzrun + Arch Linux ARM, built via Docker

**Decision:** Boot an Arch Linux ARM rootfs with the workspace-built `vzrun`
(Virtualization.framework, ad-hoc signed). Use direct kernel boot (the ALARM
7.1.6 kernel has virtio-blk/pci/console and ext4 built in, so no initramfs is
needed) on a 32 GB sparse ext4 image. Docker Desktop, already installed, is
used only as a Linux userland to GPG-verify the tarball against the pinned
ALARM key `68B3537F39A313B3E574D06777193F152BDBE6A6` and to run
`mkfs.ext4 -d`. Jobs run non-interactively through a virtiofs-shared
`job/run.sh`, and the guest powers off when done.

**Alternatives:** UTM, Lima, try-omarchy and QEMU (all host installs; not
approved). Apple `container` (not installed). krunkit for GPU (host install;
later, with approval).

**Consequences:** 2D graphics only (no GPU acceleration). CPU, memory and
storage measurements are valid as *VM* numbers. SME2 is exposed to the guest.
MIDR is masked (part 0x000).

## D-009 · 2026-10-11 · Same compiler target flags on both OSes for parity runs

**Decision:** Parity comparisons use `-O3 -mcpu=apple-m4` on both macOS
(Apple clang 21) and Linux (ALARM clang). `-mcpu=native` resolves
differently: Apple clang knows the host, while Linux clang sees the masked
MIDR. `-march=armv9*` must never be used, because it implies SVE, which this
CPU lacks.

## D-010 · 2026-10-11 · ADT extractor: full PMGR/DVFS tables plus a content-based leak check

**Decision:** Whitelist the PMGR `devices`, `ps-groups`, `voltage-states*`,
`acc-clusters` and `perf-*` tables, the CPU `function-enable_core` and
`function-cpu_idle` values, and the SART, NVMe and DART layout properties.
Emit binary tables as full hex. Before anything is written, compare in
memory the values of every denylisted property against every
representation in the output (strings, u32/u64 words, hex blobs). Output
is refused on any match. The only exception is a denylisted value that
equals the public model string (e.g. `/product/unique-model`). The denylist
was only extended.

**Context:** Decoding PMGR power domains and DVFS states needs complete
binary tables. Name-based filtering alone can't prove that a large hex blob
doesn't contain an identifier.

**Consequences:** `adt_extract.py --check-only` re-verifies any capture.
The 2026-10-11 capture reports "54 denylisted values compared, 0 problems".

## D-011 · 2026-10-11 · Clean-room boundary for t6050 SMP research

**Decision:** Use only m1n1, Linux and this machine's ADT as sources for
t6050 enablement. m1n1 PR #631 (closed, unmerged) describes Apple kext
internals, which implies binary analysis. Do not use it as a source.

**Consequences:** The SMP root cause must come from register-level probing
or hypervisor tracing on this machine. Both need user authorization.


## D-012 · 2026-10-12 · GPU-accelerated VM engine: QEMU + VirGL built in the workspace

**Decision (user-approved):** Build QEMU 11.1.1 (HVF, in-hypervisor GICv3) with
virglrenderer 1.3.0 and native macOS OpenGL from source into
`virtualization/qemu/runtime/`, following omacom/try-omarchy's MIT recipe and
patches. libepoxy comes from upstream (GNOME-published hash). A small patch
compiles EGL dispatch in for Apple and makes a missing `libEGL` mean "no EGL
context": epoxy probes EGL on every GL lookup, and aborted without it.
Khronos EGL headers are pinned by commit. There's no ANGLE and no
third-party prebuilt bottle, and audio uses CoreAudio.

**Why:** Virtualization.framework can't give Linux guests 3D. Accelerated
Hyprland is required for a smooth Omarchy experience and for battery
efficiency, since llvmpipe burns CPU.

## D-013 · 2026-10-12 · VM root on btrfs with Omarchy's subvolume layout

**Decision:** Migrate the VM disk to btrfs (`@`, `@home`, `@log`, `@pkg`,
zstd:1). Omarchy's system phase requires snapper/btrfs, so patching snapshots
out would diverge from the Omarchy experience. Compression shrank the 10 GB
system to 7.9 GiB.

## D-014 · 2026-10-12 · Guest kernel: full Arch ARM module set, essentials built in

**Decision:** Kernel v2 uses Arch Linux ARM's full stock config, extracted
from the stock Image via IKCONFIG, plus 16K pages, uclamp, test_power and 9p.
virtio net, fs, 9p, console and blk are built in.

**Why (lessons from v1):** `localmodconfig` trimmed modules ufw needs, and a
half-applied firewall cut all networking. Separately, Arch's
`linux-modules-cleanup.service` deletes `/usr/lib/modules` trees that no
package owns, which removed the custom kernel's modules. That service is
masked in the VM. Next step: package the kernel so pacman owns it.

## D-015 · 2026-10-12 · VM DNS through Quad9 with opportunistic DNS-over-TLS

**Decision:** NetworkManager `dns=none`. systemd-resolved uses
`DNS=9.9.9.9#dns.quad9.net …`, `DNSOverTLS=opportunistic`, `Domains=~.`.

**Why:** The NAT DNS proxy (192.168.64.1) never answered resolved's queries.
Before Omarchy switched networking to NetworkManager, lookups had silently
used resolved's Quad9 fallback.

## D-016 · 2026-10-12 · VM logs the owner straight into Omarchy (SDDM autologin)

**Decision:** `/etc/sddm.conf.d/20-ilinux-vm-autologin.conf` autologins user
`omarchy` into `omarchy.desktop`. hypridle and the shell lock still lock the
session on idle. Delete the file to get the SDDM password prompt back.

**Why:** Omarchy keeps autologin permanently on encrypted installs, because
the LUKS prompt is the auth boundary. In the VM, the boundary is the macOS
login session that launches QEMU. Anyone in that session can read the disk
image directly, so an SDDM password protects nothing and costs a second
login.

## D-017 · 2026-10-12 · Pin the Omarchy shell's QtQuick import to 6.11 (Qt 6.12 compat)

**Decision:** Install `compat/qt612-color-shadowing`, an idempotent script
plus a pacman hook. It rewrites the shell's unversioned `import QtQuick` as
`import QtQuick 6.11`.

**Why:** QtQuick 6.12's new `Color` type shadows the shell's `qs.Commons`
singleton `Color`, which leaves a black, empty bar and unthemed popups
(Confirmed, minimal reproduction). The pin hides only 6.12-only types. The
fix is self-disabling once upstream renames the singleton, and it applies on
native installs too.

## D-018 · 2026-10-12 · Desktop launcher: windowed by default, full screen and full grab opt-in

**Decision:** `run-omarchy-gpu.sh` opens a resizable Retina window by
default. `--fullscreen` (immersive Space) and `--full-grab` (system key
chords go to Hyprland) are opt-in. A workspace QEMU patch keeps the initial
window size and gives the guest the window's backing pixels at launch, so
Hyprland gets a crisp 2× mode from first boot.

**Why:** Full screen takes over the display, so it is the user's choice
(recommended for daily use). Full grab needs a one-time Accessibility grant
for the ad-hoc-signed QEMU, and each rebuild needs the grant again.


## D-019 · 2026-10-12 · Heterogeneous vCPUs that mirror Super/M scheduling

**Decision:** Add `-machine virt,bg-vcpus=N[,bg-capacity=C]` (workspace QEMU
patch). The last N vCPUs run their host threads at macOS background QoS and
are described to Linux as `capacity-dmips-mhz` C (default 220) vs 1024. The
launcher's `--hetero` gives 18 vCPUs in 3 clusters (6 background).

`omarchy-qos` keeps `background.slice` on the low-capacity CPUs. With
`RESERVE_EFFICIENT_CPUS=auto` (min/max capacity below 40%), it also keeps
system, session, app and utility slices off them.

**Why:**

* macOS only moves work to M cores under background QoS. That costs about
  4.7× speed and buys about 2.4× work per joule (F-028).
* Mapped this way, guest background work is 1.84–2.25× more energy-efficient
  than foreground, while foreground stays at 99% of native (F-029).
* Without the reservation, new tasks could start on a slow vCPU.

## D-020 · 2026-10-12 · App Nap policy for the VM: `auto`

**Decision:** Add a workspace Cocoa option, `app-nap=on|off|auto`. The
launcher defaults to `auto`: macOS may nap a hidden, idle VM, but QEMU holds
a user-initiated activity while non-background vCPUs are busy (more than 25%
of a core over 1 s, released after 10 idle seconds).

**Why:**

* A hidden QEMU window put every vCPU at background priority, about 4×
  slower, for work the user left running (F-027).
* `auto` keeps the idle cost at +0.09 W vs +0.14 W for `off` (F-032).
* Background-tier guest work does not wake the process.

## D-021 · 2026-10-12 · Event-driven VirGL fences on macOS

**Decision:**

* virglrenderer emulates eventfd with a pipe on macOS.
* QEMU enables threaded sync with async fence callbacks on the CGL path
  (previously EGL-only) and watches the poll fd.
* The 1 ms fence-poll timer becomes a 10 ms backstop in that mode.

**Why:** Polling added about 1.5 ms to every guest GL sync. The change took
blended fill from 17% to 74% of native, readback from 23% to 61%, and ALU
from 92% to 99.7% (F-030). It also removes about 1000 main-loop wakeups/s
during animation.

## D-022 · 2026-10-12 · Clipboard sharing through QEMU's vdagent, not a custom bridge

**Decision:** Build QEMU with `spice-protocol` headers to get the
`qemu-vdagent` chardev (`clipboard=on`, `mouse=off`). In the guest, a
stdlib-only Python agent speaks the vdagent clipboard protocol and uses
wl-clipboard. A udev `uaccess` rule limits the port to the desktop user.

**Why:**

* QEMU's Cocoa UI already owns the Mac pasteboard and transfers on demand:
  nothing is read until a paste happens. That is better for privacy and
  power than a polling bridge.
* The stock `spice-vdagent` is X11-only, which is why the guest needs its
  own agent.
* Tested both directions: Mac → Linux via `pbcopy`/`wl-paste`, and Linux →
  Mac via `wl-copy`/`pbpaste`. The Mac pasteboard was empty beforehand and
  was cleared afterwards.

## D-023 · 2026-10-12 · VM disk: writeback on a dedicated iothread by default

**Decision:** virtio-blk runs on its own iothread with 4 queues and
`cache=writeback`. `DISK_CACHE=none` (now F_NOCACHE) is available for
streaming or memory-sensitive use.

**Why:** These were the measured trade-offs (F-033):

* The iothread doubles random-I/O scaling, and keeps disk work off the
  main loop that also runs VirGL.
* Writeback gives native QD1 latency once data is warm.
* F_NOCACHE gives 4 GB/s writes and 100% cold sequential reads, but costs
  3× QD1 random-read latency.

## D-024 · 2026-10-12 · Adaptive display refresh, and an app bundle for the VM

**Decision:**

* Workspace patch 0006: one draw request per frame, a 100 ms tick after a
  second without frames, and a redraw when the window is unhidden.
* `virtualization/app/build-omarchy-app.sh` builds `Omarchy.app` in the
  workspace. It contains its own signed copy of QEMU and launches with
  options from `virtualization/run/omarchy-app.conf` (default
  `--hetero --fullscreen`).

**Why:**

* Idle QEMU CPU drops 45% (F-034).
* A bundle gives the VM a Dock identity, and macOS attributes privacy
  prompts (microphone, Accessibility) to "Omarchy" instead of the terminal
  or agent that started QEMU.
* Nothing is installed outside the workspace.

## D-025 · 2026-10-12 · Microphone via an AudioQueue input voice in QEMU's CoreAudio backend

**Decision:** Workspace patch 0007 adds capture to QEMU's CoreAudio backend.
It uses an AudioQueue on the default input device, set to the format QEMU
requests, and starts it only while the guest records. Frames are dropped,
never overwritten, if the guest falls behind.

**Why:**

* The backend had no input voice, so Linux apps had no microphone.
* AudioQueue converts formats itself, so the Mac's input device is never
  reconfigured. QEMU's playback path does change the output device's
  sample rate.
* The macOS microphone indicator and permission prompt stay meaningful.

## D-026 · 2026-10-12 · VM kernel packaged for pacman; boot-integration packages removed from the VM

**Decision:**

* The VM kernel is now the package `linux-ilinux-vm`
  (`omarchy-arm64/kernel/linux-ilinux-vm`: kernel.org 7.1.6 tarball, hash
  from the signed `sha256sums.asc`, plus the job-010 config). It owns
  `/usr/lib/modules/7.1.6-vzrun2`, so `linux-modules-cleanup.service` is
  unmasked again.
* The host boots the package's own Image (`images/alarm/Image-7.1.6-vzrun2-pkg`,
  exported by job 019).
* Removed from the VM: `limine`, `limine-mkinitcpio-hook`,
  `limine-snapper-sync`, `efibootmgr`, and the unused stock `linux-aarch64`.
  snapper stays.

**Why:**

* Direct kernel boot needs neither a bootloader nor an initramfs.
* Limine's pacman hook fires on systemd, firmware and module updates. On a
  non-Apple device tree it runs `limine-install`, which fails with no ESP,
  so every Omarchy update ended in an error.
* No package depends on these. try-omarchy's VM image ships without limine
  too.

## D-027 · 2026-10-12 · Guest Vulkan through Venus on MoltenVK, in-process, on by default

**Decision:**

* The VM's Vulkan driver is Mesa Venus. On the host it runs as
  virglrenderer's Venus renderer, in a render-server thread inside QEMU, on
  the Khronos loader and MoltenVK 1.4.2 (all pinned and built in the
  workspace, D-020 approval).
* Swapchain images reach the compositor through an IOSurface mirror (virgl
  patch 0007). Sub-page blobs are mapped in whole 16 KiB host pages (QEMU
  patch 0010).
* The launcher enables `venus=on,blob=on,hostmem=4G` by default.
  `--no-venus` opts out.

**Why:**

* Venus works with stock guest Mesa and no host install.
  KosmicKrisp/krunkit would need host packages.
* Compute runs at 94–98% of native MoltenVK (F-035). vkcube presents
  correctly at the 120 Hz output rate with D-028.
* Desktop GL is unchanged with Venus/blob on (glbench 0.99–1.17×).
* The 4 GiB BAR reserves address space only; pages are committed per blob.

**Trade-offs:**

* Each Vulkan frame costs about 0.12 ms of main-thread time and two GPU
  copies, a 140 µs blit at 1272×679 FP16. True zero-copy needs
  IOSurface-backed Venus memory and rectangle sampling in vrend.
* The Metal→GL ordering relies on observed driver behaviour (F-037).

## D-028 · 2026-10-12 · `MESA_VK_WSI_DEBUG=nowlts` in the VM session

**Decision:** The VM integration ships
`/etc/environment.d/60-ilinux-vm-vulkan.conf`, which turns off Mesa's
Wayland commit-timing timestamps for Vulkan FIFO. Native installs must not
carry it.

**Why:**

* Without a real vblank behind the VM's presentation feedback, about one
  FIFO commit in four waited an extra refresh: 92.9 vs 119.5 fps on the
  120 Hz output (F-038).
* GL already paced correctly.

**Revisit:** when QEMU provides paced virtual vblank and presentation
timestamps, re-measure with the timestamps on.

## D-029 · 2026-10-12 · Guest video decode through VA-API on VideoToolbox, inside virglrenderer

**Decision:**

* The VM's hardware video path is virglrenderer's video interface (the
  protocol Mesa's virgl VA-API driver already speaks), implemented on
  VideoToolbox (virgl patch 0008).
* Decoded pictures stay IOSurface-backed and reach the guest's video
  surfaces by GPU copies. They are fenced, so the picture returns to
  VideoToolbox's pool only after the GPU has read it.
* QEMU exposes it as `virtio-gpu-gl,video=on` (patch 0011). The launcher
  turns it on by default; `--no-video` opts out.
* H.264 first. VP9, HEVC, AV1 and encode (VTCompressionSession behind VA-API
  encode) come next on the same path.

**Why:**

* It needs no guest kernel or package changes. The stock Arch ARM Mesa
  ships the virgl VA driver, so FFmpeg, mpv, GStreamer `va` and Chromium
  can use it as they are.
* Whole-SoC power for 4K60 playback is 7.0 W against 17.3 W with guest
  software decode, both with mpv's default scaling. With the fast profile
  the VM now ships, it is 3.9 W against macOS's 2.9 W. The VM window was
  off screen in those runs, so host presentation is still unmeasured
  (F-046, F-048, F-049).
* Output is bit-exact against FFmpeg's software decoder (F-043, F-044).
* The alternatives:
  * virtio-video: an abandoned spec;
  * virtio-media: needs a new guest driver and a new QEMU device;
  * software decode: the status quo, at twice the power.

**Trade-offs:**

* The virgl video protocol carries Mesa-internal enums, which changed in
  Mesa 26. Guest Mesa upgrades can break the mapping (F-042).
* Decode stays synchronous on QEMU's main thread: about 1–3 ms per frame
  holding the global lock. The guest has no decode fence, so an
  asynchronous host decode needs completion tracking in vrend first (F-045).
* CPU readback of decoded surfaces needs a guest Mesa fix (F-045).
* None of this carries over to native Linux. The native path is the M5
  media engine (AVD) through a V4L2 stateless driver, which doesn't exist
  for M4/M5 yet (gap matrix: P1).

## D-030 · 2026-10-12 · Draw guest frames on flush; IOSurface presenter opt-in

**Decision:**

* QEMU's Cocoa GL display asks Core Animation for a draw as soon as the
  guest flushes a frame, instead of at the next GUI refresh tick (QEMU 0013).
* The IOSurface presenter (`COCOA_GL_PRESENT=iosurface`) ships but is off by
  default.
* Display benchmarks run with the VM window on screen: `COCOA_FLOAT=1`
  for measurement sessions only, and `playback_power.py` refuses hidden
  windows (F-049).

**Why:**

* Drawing on flush cut flush-to-draw from p50 6.4–8.1 ms and p95 11–13 ms
  to p50 0.14–0.23 ms and p95 about 2 ms.
* It draws every frame at 60 and 120 fps; before, 70–80% of 120 fps guest
  output was drawn.
* No power change was measured (F-051).
* The IOSurface presenter's lower p95 (0.25 ms) came with about +0.8 W in
  4K60 playback.

**Revisit:**

* If a Metal-side presenter (compressed, framebuffer-only drawables)
  removes the IOSurface presenter's video cost, it can become the default
  and also take the BQL off AppKit's main thread.


## D-031 · 2026-10-12 · Separate Linux VA driver, NV12 decode and lossless downloads

**Decision:** Build Mesa 26.2.4 plus two original patches as
`mesa-virgl-video-ilinux`, installed only in the existing VM, selected per
process by `ilinux-video`. Keep ordinary Mesa/GL/Vulkan packages intact.

**Evidence:** F-052/F-053. Cross-format VA downloads, rather than all CPU
readbacks, failed. Plane rearrangement avoids the failing shader conversion
and preserves samples exactly. NV12 decode removes the host's planar
conversion and reduces measured QEMU CPU cost by 41.3% for paced 4K60.
The experimental decode dirty-flag patch had no demonstrated benefit and
is not shipped. No whole-SoC power gain is claimed.

**RE scope:** The current user explicitly authorizes targeted local binary
analysis beyond earlier metadata-only research. REA establishes artifact
identity and interfaces; LLVM supplies bounded supplemental ARM64 inspection
while Ghidra/Hopper/IDA are unavailable. No proprietary code is copied, no
artifacts are uploaded, and native security/boot changes remain unauthorized.

**Limits:** Even progressive 8-bit 4:2:0 downloads only; other shader paths,
other codecs, asynchronous decode, native AVD and hardware validation remain.
See `reports/video-download-and-nv12-2026-10-12.md` for reproduction and rollback.

## D-040 · 2026-10-13 · Isolated REA native analysis with evidence gates

**Decision:** Run pinned REA/Ghidra in B's diskless ARM64 Linux lab, never
in the live Omarchy VM or through host-level installs. Copy only permitted
software payloads, retain full raw results locally in ignored files, and
publish provenance/behavioral conclusions rather than proprietary code.

**Evidence:** F-070–F-072. The provider smoke test and four native dossiers
work. Independent LLVM/original-byte checks cover 554 instructions. Three
decompilations contain out-of-body high-pcode despite `member` labels;
`check_evidence.py` therefore rejects their whole-function pseudocode.

**Engineering consequence:** Advance the existing SMP H2 with an original
read-only ADT audit and portable C mask-layout experiment. Linux builds and
tests validate arithmetic/error handling only. Hardware register semantics,
RVBAR, collection fixups and runtime dispatch remain unresolved; no native
MMIO change follows from this evidence alone. A owns the virtual wakeup path.

**Next gate:** Corroborate the selected PMGR dispatch and descriptor mapping,
then obtain explicitly authorized native observations before integrating a
startup-sequence change. Agent C configures the native desktop only after
the existing native gates. Full handoff:
`reverse-engineering/findings/rea-native-2026-10-13/handoff.md`.

## D-032 · 2026-10-13 · Fixed virgl VA-API driver is the VM session default

**Decision (agent A, goal 4):** The VM session makes
`mesa-virgl-video-ilinux` the default VA-API driver through
`omarchy-arm64/configuration/vm-integration/etc/environment.d/70-ilinux-vm-video.conf`:

```
LIBVA_DRIVERS_PATH=/usr/lib/ilinux-va:/usr/lib/dri
LIBVA_DRIVER_NAME=virtio_gpu
VIRGL_VIDEO_DECODE_NV12=1
```

So plain `mpv`/FFmpeg launched from the Omarchy desktop hardware-decode
H.264 with the lossless-download fix and NV12 decode, without the
`ilinux-video` wrapper. The wrapper (D-031) stays for explicit use.

**Why:**

* The driver is a strict superset of stock Mesa's virgl VA driver: it fixes
  cross-format 8-bit 4:2:0 CPU downloads (F-045) and, with
  `VIRGL_VIDEO_DECODE_NV12=1`, skips VideoToolbox's per-frame planar
  conversion (~41% less QEMU CPU for paced 4K60 decode, F-052/F-053).
* `LIBVA_DRIVERS_PATH` lists the fixed driver first and stock Mesa second, so
  removing the package degrades to stock video rather than breaking it.
* Only the VA video driver changes; OpenGL (virgl) and Vulkan (Venus) keep
  stock Mesa, confirmed after the switch.

**Opt out:** `VIRGL_VIDEO_DECODE_NV12=0` keeps the download fix without the
NV12 narrowing; remove the file to return to stock video entirely.

**Scope:** VM only. The handoff kit (coordination.md, goal 7) lists this
among the `vm-integration` files that must not be applied on native Asahi
hardware, where the path is the M5 AVD through V4L2.

## D-041 · 2026-10-13 · Driver contracts, local input patch and explicit hardware gates

**Decision:** Expand B's authorized REA work across driver families using
bounded, provenance-checked functions. Keep N1 ACIPC distinct from RTKit;
use ordinary host interfaces only. Independently verify instruction words
and reject out-of-body/truncated decompilations before deriving conclusions.

**Evidence:** F-073–F-075: 17 functions and 1,107 independently checked
instruction words; reusable selected ISP layouts; Linux-tested original
DockChannel input hardening and offline N1 queue helpers. Synthetic parser
checking overhead is +0.97% median, not a native performance claim.

**Implementation:** The input patch is for A's disposable native kernel
build, pending full-object and hardware validation. N1 helpers model bounded
software queues; they do not establish descriptor semantics, DMA barriers,
firmware ownership or operational Wi-Fi/Bluetooth. All raw proprietary
results stay ignored and local. No Apple code is copied into Linux.

**Next gate:** Build the full HID object, then validate physical input after
the existing native boot gates. Continue selected N1 descriptor/completion
and ISP startup questions. Agent C configures native Omarchy only after the
boot gate, with this hardware matrix and without VM-only bridge settings.
See `reverse-engineering/findings/driver-interfaces-2026-10-13/handoff.md`.

## D-042 · 2026-10-13 · Native critical path and bounded startup diagnostics

**Decision:** Per the user's new priority, A owns native full builds and the
first-boot/configuration handoff; B concentrates REA on startup, GPU/display
and idle/DVFS. Preserve the working VM as development infrastructure.

**Evidence:** F-076 resolves twelve static PMGR dispatch entries and links
the `clusters` property to descriptor-based startup packing. REA idle hooks
show status polling, not a complete safe Linux idle/resume protocol.

**Implementation:** F-077 is a public-source-only m1n1 guard experiment:
decline secondary activation after the existing locked-RVBAR check finds a
mismatch. It introduces no new hardware register access. The baseline
regression reproduces; eight Linux cases pass with GCC and Clang ASan/UBSan,
and the complete source compiles to ARM64 `smp.o`. Treat it as optional
diagnostic policy, never as a verified SMP-enablement patch.

**Next gate:** Retest unmodified pinned m1n1 on the actual unit after the
user approves native prerequisites. Keep entry-vector, mask, early-state
and exception hypotheses separate. No guessed CPU_START encoding or idle
policy change follows from static decompilation alone. Full handoff:
`reverse-engineering/findings/cpu-startup-2026-10-13/handoff.md`.

## D-043 · 2026-10-13 · Offline boot package with explicit native stop point

**Decision:** At the user's request, export/publish job-020 payloads with a
fresh unmodified m1n1 build and an original one-core diagnostic launcher.
Keep binaries in a private prerelease asset and checksums/source recipes in
Git. Offline verification is the default. No boot settings or physical boot.

**Evidence:** upstream linux.py starts secondaries unconditionally; setup.py
resets the panic counter; native handoff shuts down m1n1 USB. Its phram log
is not a Linux crash recorder. The new launcher avoids those controller setup
paths, verifies the packaged target build, and reads back the effective DT
before a separately approved handoff. NVMe/cpufreq stay disabled in Stage B.

**Validation/limits:** job-021 build/schema checks, 17 offline tests and one
real serializer test pass. The exact kernel/initramfs reaches PID 1 and 60
seconds of heartbeats in a diskless ARM64 VM. Native J716c DT/USB/framebuffer,
SMP and power remain untested. A real OS entry requires Apple boot assets and
paired recovery; an empty APFS volume is insufficient. See `native/boot/`.

## 2026-10-13 · Second-machine package intake and staged execution

**User direction:** receive/checksum the M5 native package with the client
pinned to the agreed target m1n1 revision. Await the corrected single-core
launcher and boot-entry procedure; do not run upstream `tools/linux.py`.
The first live action is the bounded USB handshake, then recording the
results of approved diagnostic boots.

**Implementation:** local-only package/receipt/result directories, manifest
verification against the sender's separate digest, a clean-client pin check
and an observation template. Checksum verification does not authorize a boot
or establish the target's actual running version. No live test has occurred.

## D-044 · 2026-10-13 · Dedicated M5 entry via a matching macOS scaffold

**Decision:** Prepare the exact procedure for a second full macOS installation
named `iLinux Boot Lab` in the existing APFS container, followed by a lab-only
m1n1 boot object. No execution is authorized by this preparation request.

**Evidence:** Read-only checks show approximately 1.017 TB free and Apple still
offers the host's exact 26.6.2 / 25G83 installer. Apple documents volume-based
multiple installations and per-OS recovery pairing. Local tool help and pinned
Asahi stage-two source substantiate the policy/boot-object command sequence.

**Limits:** The installer can touch shared boot metadata and service firmware;
the matching build does not guarantee no firmware effects. No supported Asahi
M5 installer or native J716c boot has been validated here. Actual installer
metadata, future volume identities, paired 1TR and owner authentication must
be checked at the appropriate stage. There is no need for a Linux root/ESP or
container shrink for the proposed RAM test.

**Validation/next:** Five shell blocks parse; a mocked preflight passes the
valid case and rejects eleven failures. No host disk/policy calls were made
by those tests. See `kernel/native-enablement/boot-entry-setup.md`; wait for
M1 receipt and explicit installation/boot approval before any host changes.

## D-045 · 2026-10-13 · Download authorization does not authorize installation

**User direction:** download the matching macOS installer while M1 finishes
verification; stop before creating volumes or changing boot settings.

**Result:** downloaded 26.6.2 through Apple's softwareupdate. Embedded asset
metadata confirms 25G83; disk-image checksum passes. Application signature/
Gatekeeper assessment reports a custom-resource-envelope error, which must be
resolved before launch. No installer launch or assessment bypass was attempted.

**Coordination:** M1 should publish its actual offline receipt/test results,
keeping all live USB/native boot checks **NOT RUN**. A working native desktop
is not established by this download or the controller's offline test success.
The dedicated entry and first native diagnostic remain separate later steps.

## D-046 · 2026-10-13 · Authenticate the original package without bypassing app checks

**User direction:** resolve installer verification without disabling security
checks; stop before volume creation or boot changes.

**Finding:** the app's custom resource rules explain the generic whole-app
verification rejection. The installed SharedSupport.dmg also contains the
original Apple XAR package, as described by its signed postinstall script.
That package passes `pkgutil` trust verification and Gatekeeper's install
assessment. Its table matches Apple's catalog and stored signed checksum;
all five signed entries and installed app contents match. Three executable
signatures pass strict Apple-anchor checks. No replacement download was needed.

**Decision:** record authenticity/integrity as verified using that independent
chain, while retaining the whole-app rejection as an unchanged observation.
Do not re-sign, suppress errors, strip quarantine or add security exceptions.
The original read-only verifier passes on the actual package; eleven synthetic
integrity/parser regressions pass. This is not proof of successful installer
launch, OS installation or native Linux boot. Stop if a later authorized
normal launch is blocked. See `native/boot/macos-installer-download.md`.

**Coordination:** M1 report `dfdf8cf` is reviewed and integrated. Offline ready;
all live checks **NOT RUN**. Dedicated-entry provisioning remains a separate
user-authorized step, not implied by either machine's verification results.

## D-047 · 2026-10-13 · Provision the lab macOS entry, stop before boot security

**User direction:** set up iLinux Boot Lab, preserve original macOS, stop before
changing boot security, and provide restart timing and an M1-agent handoff.

**Action:** selected the current original installation's internal APFS container
after read-only checks; created exactly one uniquely named lab volume with no
partition resize/quota/reserve. Existing volumes retain names/roles/encryption.
Original security mode is Full, with SIP/authenticated-root and FileVault enabled.
Installer content verification was repeated successfully; the normal GUI launched,
the user authorized the license, and the lab was explicitly selected as destination.

**Boundary:** an empty volume is not a bootable entry. During the handoff the
installer advanced to installation progress, still targeting the lab. Completion,
new local-account setup and return-to-original verification are unverified.
Apple's installer manages the required restarts; save remaining work and let
it finish. No boot-security changes, custom boot object, live USB/native tests,
firmware recovery or automatic erase/removal are authorized. The M1 assists with
the bounded provisioning handoff, retaining NOT RUN for all live tests.

**Limits:** the backup destination is disconnected; its completion is the user's
report, not a fresh content check. A normal macOS installation writes shared
boot metadata and may service recovery/firmware, as already disclosed in D-044.
The original System/Data volumes are not installation destinations. See the
current execution handoff in `kernel/native-enablement/boot-entry-setup.md`.

## D-048 · 2026-10-13 · Separate macOS boot success from native evidence

**User direction:** review the M1 restart report and determine next steps for
booting Linux and collecting data. This does not lift the previous security hold.

**Evidence:** M1 report `f34970e` records user-observed lab setup/boot and return
to Macintosh HD. B independently verifies both builds, lab/original volume-group
separation and original FileVault/SIP/authenticated-root. Post-return boot-policy
modes remain pending an authenticated read; automated Terminal access was blocked.
Packaged m1n1 still hashes correctly but is not staged on the lab Data volume.

**Next experiment:** lab-only custom boot setup after explicit authorization;
Stage A m1n1/P_NOP, then separately approved Stage B one-core RAM Linux. Record
provenance, controller checkpoint/exit, M5 screen/PID 1/CPU/memory/interrupts,
60-second liveness and macOS return. No native success follows from a controller
handoff alone. The proposed screen-observation limit is 120 seconds after
handoff; the existing 180-second controller deadline is a different bound.
Blank output is an observation-path problem to investigate before another
blind attempt, not evidence of a particular driver failure. No native performance
or desktop-compatibility claim follows from this first diagnostic.

## D-049 · 2026-10-13 · Stage an ordinary lab file without installing a boot object

**User direction:** provide the read-only policy-check command, then stage m1n1;
preserve original macOS and supply restart timing and an M1-agent handoff.

**Action/evidence:** rechecked the mounted lab System/Data roles and group,
separation from original, original FileVault and destination parents. Created
only the lab Data `Users/Shared/iLinuxBoot` directory and `m1n1.bin` with exclusive
file creation. Reread bytes match the boot021 source and tracked manifest:
3,932,160 bytes, SHA-256
`ff75f4a919d8469530834787d4e53f378892d4f4e80aed4f9affbf5172072664`.
No existing file was overwritten; no boot policy or startup setting changed.

**Boundary/next:** staging is reversible file preparation, not custom boot
installation. It needs no restart or policy reduction. Current per-OS policy
modes remain pending the user's manual read-only helper output. Review that
result and obtain explicit authorization before lab-only Permissive Security,
kernel CTRR/custom-boot work and the paired-Recovery restart. M1 prepares
records offline; all live/native checks remain NOT RUN. Original macOS remains
the protected reference environment.

**Follow-up, 2026-10-13:** the user supplied the read-only helper JSON: original
Full / exit 0; lab Full / exit 0; `read_only: true`. B reviewed it and resolved
the pending policy read, without independently rerunning the privileged query.
This result does not lift the user's stop before boot-security changes. The
prepared lab-only Recovery/custom-boot procedure still needs authorization;
pairing/target checks must pass in Recovery before any write. No live test ran.

**Authorization expansion, 2026-10-13:** the user then explicitly authorized
lab-only Recovery setup, Permissive Security, disabling kernel CTRR and m1n1
installation, preserving Macintosh HD at Full Security. This supersedes the
previous hold for that scope; do not ask for the same approval again. Pairing,
target, payload and original Full checks remain execution prerequisites.
The read-only helper and guarded one-at-a-time commands are prepared/tested;
helper staged on lab Data, no boot-policy/install command run from the desktop.
M1 guides the human through Recovery and returns to original macOS afterward.
Stage A/P_NOP and Stage B/Linux remain separately gated. No native success is
inferred from authorization, preparation or a future kmutil success alone.

## 2026-10-13 · Record completed lab installation and incidental m1n1 startup separately

The authorized human/M1 Recovery session reports preflight exit 0, lab-only
Permissive/kernel CTRR change, kmutil exit 0/Installed yes and final original
Full/lab Permissive. User confirms return to Macintosh HD and default restored.
Recovery's missing shasum was handled by a temporary, narrowly scoped shell
function using the available sha256; the verified helper file stayed unchanged.

During return the user accidentally booted m1n1; their photo shows
`Running proxy...`, followed by user-reported power-off and original macOS
return. Record that incidental screen observation separately from controlled
tests. Live USB/P_NOP, exact live version checking, Stage B/Linux and native
Omarchy remain NOT RUN. This event grants no further authorization and does
not complete Stage A. No raw photos or device identifiers are saved.

**M5 review/next, 2026-10-13:** B reviewed M1 commit `c6f2c6f`, verified original
build/FileVault/SIP/authenticated-root and staged payload hash, and received
the user's fresh read-only original Full/lab Permissive result (both exit 0).
Treat provisioning and return verification as complete; do not repeat Recovery
or reinstall m1n1. Next proposed experiment is controlled Stage A boot/P_NOP,
then review before the one-core RAM Linux diagnostic. Incidental proxy screen
output establishes bootloader execution, not USB transport, Linux execution,
GPU acceleration or performance parity. No live test was authorized or run
by this request to review progress and recommend next steps.

**Stage A approval, 2026-10-13:** the user subsequently explicitly authorized
one m1n1 boot, one USB handshake and return to Macintosh HD, retaining Full
Security. This lifts the Stage A hold for one session; no repeat approval is
needed. Keep the original as default, use the existing lab entry through the
picker, send only the bounded P_NOP and return after success or failure.
No retries, policy/boot-object writes or Linux launch. Record actual evidence;
authorization/preparation does not change NOT RUN to PASS. M1 guides the human
while the M5 desktop agent is offline and publishes a sanitized result.

## 2026-10-13 · Identify Stage A USB by descriptor ancestry, not callout suffix

The first controlled m1n1 boot reached proxy, but the checker stopped before
opening either discovered callout because its P_01 suffix assumption failed.
User confirms Macintosh HD return and requests an offline fix. No P_NOP ran.

Pinned source uses a real serial when present and P-0 only as fallback. Require
m1n1 VID/PID 1209:316d and primary CDC data interface 1 through the cached
macOS USB registry ancestry. Reject ambiguity or missing metadata; never guess
from filename/order, loosen to every modem, or probe both interfaces. Keep
callout paths and raw registry data only in memory. Preserve the single P_NOP,
10-second deadline, no retry, client pin and boot021 package. Twenty offline
tests pass; real metadata selection remains pending the next user-started
Stage A session. Linux and live version verification stay NOT RUN.

## 2026-10-13 · Accept Stage A proxy response separately from Linux readiness

After the naming fix, the user started a new Stage A attempt. The corrected
checker found one primary interface and received one P_NOP reply (exit 0,
0.158 seconds, UTC 2026-10-14 01:13:02), then closed the port. No retry or
memory/register/boot request occurred. User confirms Macintosh HD return.
Record the USB result as PASS and the desktop return as user-observed; fresh
post-attempt build/default/protection checks remain pending M5 review.
Keep exact live target-version verification and Linux/Stage B NOT RUN.
P_NOP confirms proxy response, not the running build or Linux compatibility.
Boot021/client pin stay unchanged; this report authorizes no further boot.

## 2026-10-13 · Carry observed USB identity into the native Linux launcher

Stage A's real failure/success established that the filename suffix is not
reliable but descriptor ancestry works for this M1/M5 pair. The Stage B
launcher still used the rejected suffix rule. Share the selector rather than
maintaining a second implementation or weakening it to arbitrary modem paths.
The live launcher rechecks the sole primary just before opening; `auto` avoids
serial-bearing command arguments. It closes transport on initialization failure
and reports non-sensitive progress checkpoints. No boot artifact rebuild needed.

Stage A return protection checks are complete: independent original build,
FileVault/SIP/authenticated-root and user-supplied original Full/lab Permissive
JSON. The next physical experiment is one separately approved Linux RAM boot.
Keep `idle=nop`, disabled cpufreq and single-core limits for initial diagnosis;
these workarounds cannot substantiate macOS-class performance/efficiency. Once
kernel liveness is observed, use that result to target REA and driver changes,
then validate SMP/idle/DVFS and GPU/display independently on this exact machine.

## 2026-10-13 · Authorize one bounded Stage B attempt after controller readiness

User explicitly approves one Linux RAM boot after M1 confirms readiness,
then return to Macintosh HD. Preserve original Full Security; no volume or
security changes. Earlier Stage B permission holds are superseded for this
scope, but approval is not a readiness or execution result. M1 verifies the
changed controller, confirms ready before human shutdown, runs the existing
launcher once and records screen milestones/return. No retries or scope
expansion; no new installation is needed. Keep NOT RUN until observed.

## 2026-10-13 · M1 controller readiness passed for the authorized Stage B attempt

Read authorization `b06c56e`; completed package verification, 31 launcher,
20 USB and 7 intake cases (all exit 0), plus 13 receipt-file/manifest checks.
Keep boot021 and pinned clean client unchanged. Publish readiness before the
human boots the lab; then run the documented launcher exactly once and collect
controller/screen/return evidence. No new live action occurred in preparation.
Keep Linux/live version checks NOT RUN until actual observations supersede them.

## 2026-10-13 · Stop Stage B at KeyError; correct the ADT API use offline

One authorized attempt stopped before upload/handoff after target checks passed.
User confirms Macintosh HD return and explicitly requests no retries. Preserve
Linux NOT RUN, but update live packaged-marker verification to observed PASS.
Do not infer heap exhaustion from normal heap-limit output or relabel the failed
controller preflight as a Linux boot failure. No new policy/volume work.

Real pinned-parser/synthetic-data regressions prove the launcher's root lookup
was wrong; read root compatibility directly and keep wrong/missing-board rejection.
Original fake dictionary hid the mismatch. Fix only local launcher/tests; keep
upstream pin and boot021 intact. 31 launcher + 4 ADT cases and offline package
verification pass. Precise live throw site is uncertain without raw traceback;
fix is not hardware-tested. M5 reviews result and read-only return checks next.

## 2026-10-13 · Review the launcher API fix and proceed with one corrected attempt

M1's first Stage B stopped before upload/handoff; a confirmed pinned-ADT API
mismatch explains its checkpoint/type, with exact live throw site still uncertain.
Review accepts the narrow root-property fix and actual-parser regression; no
kernel rebuild or reinstall follows from a controller API error. User now asks
to prepare the next boot and M1 handoff. Carry that direction into one corrected
Stage B attempt with existing scope, fresh evidence record, bounded stop and
original macOS return. Preserve original Full Security and make no volume or
security changes. Do not request already-given permission again or require
another readiness-message loop for unchanged code M1 already tested.

## 2026-10-13 · Stop corrected Stage B at the prepared-DT framebuffer gate

Attempt 2 passed root compatibility and initial framebuffer checks, uploaded
payloads, then rejected the prepared DT for lack of an enabled simple-framebuffer.
Keep this observation gate; no Linux handoff occurred and Linux stays NOT RUN.
Retain the exact fixed rejection and safe traceback metadata, separating this
result from attempt 1's KeyError. The single corrected attempt is consumed.
Guide original-desktop return and record confirmation only when received;
no retries, security changes or new live diagnostics. Investigate the specific
framebuffer preflight failure offline after return, without claiming a Linux
kernel/display failure or changing boot021/client pin in this reporting task.

## 2026-10-13 · Accept user-confirmed attempt-2 return; retain screen evidence limits

User confirms the usual Macintosh HD desktop. Photo ends at m1n1 `FDT prepared`
(address omitted), consistent with controller rejection after DT preparation.
Record the display/reserved-memory/GPU warnings as observations, without inferring
a freeze or Linux failure. Linux remains NOT RUN; the controller never handed off.
Fresh default/build/security checks remain for M5. No reconnect or retry, and no
image, target addresses or raw diagnostic data are copied into the repository.

## 2026-10-13 · Fix the DT contract before rebuilding or broadening native scope

Attempt 2 reached m1n1 DT preparation; its packaged DT omitted the framebuffer
placeholder required by `dt_set_fb()`. Reproduce this using the exact pinned
public C function in an isolated VM, then insert only that placeholder. Keep
all other payload bytes unchanged and publish a new boot022 artifact rather
than overwrite boot021. Retain/strengthen the observation gate; do not paper
over the rejection or modify unrelated display/GPU nodes without evidence.

Use public source for this known interface; REA is reserved for missing behavior
that source cannot explain. Package/validate before reboot. The user's next-boot
direction carries into one reviewed corrected RAM attempt once M1 intake and
return-policy checks pass, with a new evidence record and no automatic retry.
M1 can confirm readiness directly to the human; no redundant inter-agent
approval loop is required. Prior default/security/boot-object settings are
unchanged; no new installation or host policy work is involved.

For reaching Omarchy sooner, prioritize native liveness and an interactive
Linux access/rootfs path before unrelated peripheral research. A first desktop
may precede accelerated graphics; it cannot establish macOS-class efficiency.

## 2026-10-13 · Accept supplied return-policy check; wait only for new-package intake

The user's requested read-only helper result reports original Full/lab
Permissive, both exit 0. Record the policy prerequisite as complete, identifying
this as reviewed user-supplied output rather than an independent query. M1
boot022 intake is the remaining preparation step; after it passes, the human
can start the already reviewed single attempt. Do not repeat the policy check
or add another approval round trip for unchanged scope. No code or payload
changes require tests to be rerun for this documentation update.

## 2026-10-13 · Accept M1 boot022 intake; wait for human lab selection

M1 independently verifies the Git-tracked archive before extraction, the new
13-file receipt, source hashes/pin and 31+5+4 offline tests. Actual payload
comparison confirms only the Stage-B DT differs; retain installed m1n1 and its
boot021 marker. Existing M5-reviewed policy JSON satisfies the prerequisite.
Confirm ready directly to the human and wait for Running proxy; one documented
attempt 3 only, then screen milestones and Macintosh HD return. No USB opened
at readiness; Linux/current live checks remain NOT RUN. Preserve both earlier
attempts and all receipts; no retry, reinstall or boot-setting changes.

## 2026-10-13 · Preserve passing boot022 gates; diagnose m1n1 exception offline

Attempt 3 passed all controller preflight checks and requested handoff. Target
photo establishes m1n1 SError/EL2 and unhandled-exception reboot output; the
controller USB timeout alone would not establish success or failure. Kernel,
PID 1, online CPU count and 60-second liveness remain NOT OBSERVED. User confirms
Macintosh HD return. Record safe code offset/log text only, omit raw register/
address data, and distinguish nearby PCIe warnings from a proven cause. M5
reviews the exact pinned handoff path/build symbols offline and checks return
protections; no retry, reinstall or boot-setting changes are authorized.

## 2026-10-13 · Honor DAPF instance metadata; use a bounded RAM workaround first

The matching shipped binary, public source, REA and instruction cross-check
place the handoff exception in DAPF initialization. The AOP register index used
by m1n1 is GAPF according to this Mac's sanitized instance table. Correct the
layout handling before attempting another boot; do not infer that PCIe warnings
caused the exception or broadly bypass hardware initialization.

Keep a tested source fix for future builds. For the next experiment, leave the
installed boot object unchanged: verify the exact live table/code and current
ADT layout, then remove only the absent AOP DAPF entry from its RAM work-list.
One 96-byte data write, readback checked, is the entire correction; no firmware
filter register or protection control is written by it. Preserve all other
entries and existing launch gates. Unknown layouts/readback failures stop.

The user requested fixing the error; this prepares a proposed next experiment,
not an automatic retry under consumed attempt-3 authorization. M1 verifies
offline and waits for the human to start that single experiment. No repeated
policy query is needed: fresh original Full/lab Permissive JSON already passed.
Actual native correction and Linux execution remain unverified.

## 2026-10-13 · Accept attempt-4 offline checks; preserve the explicit-start boundary

M1 independently passes the 53 required launcher/DAPF/parser cases and verifies
unchanged boot022, its retained receipt, exact reviewed source hashes and clean
client pin. Record readiness before the human restarts; do not open USB until
the human explicitly starts the single experiment and reports Running proxy.
Capture both DAPF checkpoints plus handoff/screen/return evidence. Prior policy
PASS remains current; no reinstall, settings change or automatic retry. Native
RAM correction remains untested and Linux execution remains unobserved.

## 2026-10-13 · Separate accepted handoff/DAPF correction from observed Linux

Attempt 4 passed live DAPF provenance/layout, the bounded RAM correction and
readback, final DT gates and kboot request/reply. Controller exit 0 is not a
kernel/PID 1/liveness result. Human saw logo and unreadably fast text; record
milestones NOT OBSERVED and do not invent a panic or claim native success.
Stop was instructed at the 120-second screen limit; the user confirms macOS
return. M5 should improve
early-boot observation offline before proposing another physical session.
No reconnect/retry, reinstall, boot-setting change or new live diagnostics.

## 2026-10-13 · Instrument the silent handoff before another native attempt

Attempt 4 proves the DAPF RAM correction and kboot reply, not Linux execution.
Exact-binary REA plus public source confirms that m1n1 clears its console before
its final jump. Select bounded original kernel instrumentation rather than
speculative register/driver changes: three pre-MMU rectangles, a flat-DT early
framebuffer console and initcall tracing. Use the already validated scanout
range through a verified 16-byte RAM descriptor; no physical address is baked
in or exported. Only Image changes in boot024; boot022 DT/initramfs and the
installed boot021 m1n1 stay unchanged. This diagnostic overhead is not a
performance result. Generic VM and synthetic renderer success do not validate
native framebuffer access. Require local screen recording before one
human-started attempt 5, with the existing stop/return bounds; M1 offline
readiness and human start suffice without another inter-agent approval loop.
Fresh post-return policy JSON already passed; no duplicate check requested.

## 2026-10-13 · Accept boot024 M1 intake; require recorded screen evidence

M1 independently verifies the Git-tracked archive before extraction, all 13
receipt files, reviewed controller digests, clean client pin and 65 offline
cases. Only Image differs from boot022; installed boot021 m1n1 remains correct.
The human has started the lab and confirms Running proxy and phone recording.
Publish readiness before one invocation; no additional M5 approval round trip
or duplicate policy query is required. Attempt 5/live checks remain NOT RUN at
readiness. Capture both DAPF checkpoints, the new descriptor checkpoint and
observed screen milestones without exposing target memory/identifiers. Respect
the existing stop/return limits; no reinstall, boot changes or automatic retry.

## 2026-10-13 · Treat attempt-5 Linux panic as observed kernel evidence

Boot024 produced readable native early kernel text. Record Linux execution as
OBSERVED, distinguish controller/DAPF/descriptor PASS from the undefined-
instruction failure at aic_init_cpu+0x9c, and leave PID 1/diagnostic CPU count/
60-second userspace liveness NOT OBSERVED. The still does not establish the
rectangle count or exact faulting instruction cause; retain symbolic offsets
and safe text only. User confirms Macintosh HD return. M5 owns read-only return
checks and exact-build offline AIC diagnosis next. Preserve the successful
observation path, existing guards and installed boot object; no retry, settings
changes or new live session under this consumed attempt.

## 2026-10-14 · Restrict t6050 AIC guest/uncore features for the next RAM boot

Attempt-5's exact linked PC identifies a faulting legacy guest-timer enable
write. REA supports the register-update path but its init-function pseudocode
omits static-key/WARN paths; source and linked instructions remain authoritative.
Do not infer register absence, alter security controls, or patch only one PC.
Use architectural guest-timer source masking, reject unsupported guest IRQ/KVM
mappings, and separate unvalidated uncore access from fast IPI support in an
exact t6050 profile. Preserve previous AIC profiles, tested boot guards and
installed bootloader. Boot025 changes only Image. Physical IRQ/timer delivery
remains unvalidated despite 38 actual-driver scenarios, full link, 65 controller
cases and generic VM liveness. Publish one human-started attempt-6 checklist;
M1 offline readiness plus human start suffice, no redundant approval loop.
Original Full/lab Permissive fresh user JSON already passed after attempt 5.

## 2026-10-14 · Accept boot025 intake for one recorded attempt 6

M1 independently verifies the Git-tracked archive before extraction, 13 files,
reviewed controller hashes, unchanged clean client pin and all 65 offline cases.
Only Image differs from boot024. Human has started this attempt and confirms
proxy/video readiness; publish readiness, then invoke the same reviewed launcher
once. Existing post-attempt-5 policy PASS suffices. Capture AIC profile/final
initialization and timer progress separately from PID 1/liveness. No retry,
reinstall or settings changes; return to Macintosh HD at the documented stop.

## 2026-10-14 · Record late kernel progress separately from diagnostic userspace

Attempt 6 passes the same controller gates and produces late native Linux
initcalls with advancing timestamps. Record the last visible clk_debug_init
call and the human-confirmed unchanged screen; do not assert it proves the
precise hang or hardware cause. Earlier AIC/timer log lines are absent from the
supplied still; later progress is evidence beyond attempt 5, not complete IRQ
validation. Keep diagnostic PID 1/CPU/liveness NOT OBSERVED; initcall @ 1 does
not establish execution of /init. User confirms Macintosh HD return. M5 owns
read-only return checks and exact-build offline analysis next. No retry,
reinstall or boot-setting changes under this consumed attempt.

## 2026-10-14 · Isolate optional clock debug registration with one fixed skip

Attempt-6 late native progress moves the evidence beyond the AIC panic, but the
last clk_debug_init line is not an exact hang PC. Exact source and bounded REA
show debugfs setup, separate from normal clock operation. Select the existing
Linux initcall blacklist for only clk_debug_init; do not change clocks, remove
locks, disable all debugfs or rebuild identical payloads. Keep the argument
fixed and validated in the prepared DT, with omission/expansion regressions.
The unchanged boot025 Image passes the explicit skip and 60-second userspace
VM check. This is a temporary diagnostic workaround, not a native fix claim.
If another initializer stalls, investigate shared dependencies/visibility rather
than automatically expanding the blacklist. Publish one attempt-7 procedure;
M1 readiness and human start suffice. Fresh post-attempt-6 policies already PASS.

## 2026-10-14 · Accept attempt-7 offline readiness without extending the skip

M1 rechecks unchanged boot025 and passes all 69 controller cases, exact source
hashes and clean client pin. The only added argument is the reviewed fixed
clk_debug_init blacklist. Preserve earlier receipts/results; publish readiness
before one human-started recorded invocation. Human reports proxy/video ready;
post-attempt-6 policy PASS already suffices. Capture skip and subsequent progress;
no speculative additional skip/retry/settings change. Return within the bound.

## 2026-10-14 · Record later initialization without inventing the skip message

Attempt 7 passes exact prepared arguments and controller gates; fresh photo
shows initialization past the former clock-debug boundary to deferred_probe_initcall.
Record that progress, while leaving the unreadable blacklist checkpoint and
diagnostic userspace/liveness NOT OBSERVED. Exclude the accidentally repeated
attempt-6 photo. The last initializer is an observation boundary, not a proven
hang cause. At the time limit, instruct original-macOS return; confirmation is
pending. Preserve the one-skip limit: M5 analyzes shared dependencies offline,
with read-only post-return checks, not another speculative skip or retry.

## 2026-10-14 · Close attempt-7 return confirmation

The human confirms successful return to the usual Macintosh HD desktop and
reports no later screen message. Update the pending-return record to confirmed;
keep diagnostic PID 1/CPU/liveness NOT OBSERVED and fresh protection/default
checks NOT CHECKED. M5 can proceed with read-only return checks and offline
analysis. No new live session or settings changes are authorized.

## 2026-10-14 · Instrument deferred probing and verify the hardware description

Attempt 7 moves beyond the clock boundary but does not prove a deferred driver
or timer fault. Exact-build REA and source locate a debugfs call and two worker
flushes. Keep normal work and the existing single skip; add bounded phase,
counter/tick and independent timer-softirq observations in boot027. Do not
substitute another guessed register write or blacklist. The helper is opt-in,
single-CPU, finite in its logging and stops explicitly if its counter/tick
preconditions fail. Hardware description checks reject mismatched t6050 AIC,
timer routes and CPU topology; they do not claim physical delivery works.

Preserve boot025 and installed boot021 m1n1; only the new RAM Image changes.
Correct the verifier's historical provisioning hint to use the current stage.
Full build, sanitizer/controller/intake checks and exact-image generic VM pass
are prerequisites, not native compatibility evidence. M1 offline readiness and
human start authorize one filmed attempt 8 under the unchanged scope; no extra
M5 round trip, Recovery, volume/security/default change or automatic retry.
Post-attempt-7 policy JSON is already PASS. Use the new observations for a
root-cause fix, or advance to Linux control/input if userspace becomes stable.

## 2026-10-14 · Accept boot027 readiness with bounded diagnostic evidence

M1 independently passes archive-before-extraction, 13-file intake, reviewed
controller digests, all 90 cases and the unchanged clean client pin. Preserve
installed boot021 and earlier packages/results. Human reports proxy and phone
video ready; post-attempt-7 protection prerequisite is already PASS. Publish
readiness before one attempt 8. Capture new hardware/timer/deferred-work
checkpoints without inferring a root cause from a last line. No additional
blacklist, retry, reconnect or settings changes. Native/live NOT RUN at readiness.

## 2026-10-14 · Separate passing tick evidence from the next scheduling boundary

Attempt 8 directly observes counter PASS/25 ticks, J716c/t6050 EL2 and one CPU.
Final visible phase 1/timer status narrows the next investigation to before
phase 2, without proving preemption, watchdog or console failure. Preserve the
successful hardware/DAPF/descriptor checks. Diagnostic userspace/liveness is
unobserved, not a successful boot. Human confirms Macintosh HD return. The video
was recorded but not reviewed; report this limit explicitly. M5 performs
read-only return checks and offline analysis. No retry or wider blacklist.

## 2026-10-14 · Close the scheduling observation gap before another native attempt

Attempt 8 establishes native timer ticks but not a precise blocking PC. Exact
REA/LLVM/source show idle=nop is implemented and the diagnostic can reschedule
before its watchdog is armed. Do not redo the idle backport, add a blacklist,
change timer routing or claim a root-cause repair. Pre-arm the finite watchdog;
record scheduler boundaries without printk/locks using the existing framebuffer
mapping, plus one bounded watchdog stack. Keep source/byte provenance and
sanitizer/full-link/VM/controller/intake validation separate from native proof.

Boot028 replaces only the RAM Image. Preserve installed boot021 and the working
entry/controller/hardware checks. Post-attempt-8 original Full/lab Permissive
JSON already passed. M1 offline readiness plus human start suffice for one
filmed attempt 9; require literal strip/text evidence and a reviewed recording
or an explicit availability limitation. Return at the existing deadline. No
reinstall, security/volume/default change, repeated Stage A or automatic retry.
Stable native userspace is the next gate toward a Linux control channel and
Omarchy configuration, not a claim of desktop or efficiency parity.

## 2026-10-14 · Accept attempt-9 readiness and capture the scheduler strip

M1 independently verifies boot028 archive before extraction, all 13 files,
90 controller cases, reviewed source hashes and unchanged clean client pin.
Preserve prior packages and installed boot021. Human reports proxy and video
including bottom-left strip; protection prerequisite is already PASS. Publish
readiness before one attempt 9. Capture literal hex strip sequence, timer and
scheduler evidence, and review recording or report availability limits. Return
within the bound; no retry, expanded skip, reinstall or settings change.

## 2026-10-14 · Record phase-12 progress and unavailable strip without inferred lanes

Attempt 9 passes controller gates and reviewed video observes timer PASS/25
ticks, phases 1/10/11/12 and reschedule pending=1 strip=0. Do not invent P/S/W/H
values or a scheduler stack from an unavailable strip. Phase 13/userspace and
liveness remain unobserved. The source locates the next boundary around
preempt_enable; the evidence does not prove that call or a particular lock
is faulty. Human confirms Macintosh HD return. M5 owns read-only return
checks and offline scheduling/visibility/strip analysis; no retry or new skip.

## 2026-10-14 · Repair diagnostic lifecycle before interpreting a native scheduler stall

Attempt 9 has reviewed phase-12/pending=1/strip=0 evidence, not a blocking PC.
The actual old mapper reproduces a console-retirement skip. Make the diagnostic
mapping independent of console registration using only the validated DT range,
report preparation/mapping state, enlarge bounded glyphs and instrument actual
context-switch source boundaries. Keep all normal operations and gates. REA's
partial __switch_to output is explicitly incomplete; use full source/LLVM and
linked bytes to account for CPU-alternative paths. No guessed feature/register
changes or new driver blacklist. Map success requires native screen confirmation.

Boot029 changes only the RAM Image. Preserve installed boot021 and current lab
entry. Post-attempt-9 policies already PASS; do not ask for the same check again.
Full link/sanitizers/90-case controller/intake/VM tests pass; M1 independently
verifies private release and publishes readiness before one human-started filmed
attempt 10. No settings/volume changes, repeated Stage A, automatic retry or
extra M5 approval loop. Record literal strip/state/video evidence, return within
the bound, then select the next repair from observations. Native userspace and
Linux control/input remain prerequisites for the Omarchy configuration agent.

## 2026-10-14 · Accept boot029 readiness with independent display-state evidence

M1 verifies archive-before-extraction, 13-file intake, 90 controller cases,
reviewed hashes and unchanged clean pin. Human reports proxy and recording
including bottom-left edge; post-attempt-9 protection prerequisite already PASS.
Publish readiness before one attempt 10. Capture actual display-state and
literal enlarged strip values, review recording, and separate mapping from
visibility and diagnostic progress from boot success. Preserve installed setup
and earlier results; no retry, wider skip, reinstall or settings changes.

## 2026-10-14 · Use observed worker/probe boundaries without inventing an exact fault

Attempt 10 passes controller gates and reviewed video exposes P:05 S:09 W:04.
Three native strip lanes now visibly render. Decode these as first deferred-work
flush, scheduler exit and boundary before bus_probe_device; do not equate them
with an exact blocked driver/PC. Earlier phase-13 passage is a source-path
inference, not directly observed phase text. H is unobserved, not zero; blurred
small timer/display fields remain unconfirmed, with no values inherited from
prior attempts. Userspace/liveness remain unobserved. Human confirms Macintosh
HD return. M5 performs read-only return checks and offline probe/visibility
analysis next. Preserve the installed setup and all gates; no retry or new skip.

## 2026-10-14 · Identify the deferred device and operation before changing drivers

Attempt 10 exposes P:05 S:09 W:04, but no readable retry identity or heartbeat.
Use exact bus/platform REA plus source/linked bytes to separate framework work
from driver callbacks. Boot030 adds bounded operation markers and static public
DT indexes, with task gating and separate root/nested identity. Preserve all
original callbacks, locks, errors, work flushes and hardware checks; add no skip.
A compact four-row panel repaints saved lanes and marks heartbeat before printk.
It remains diagnostic overhead and non-atomic display evidence, not a fault PC.

Full build, actual helper/renderer/identity/platform/parser sanitizer tests,
90 controller cases/intake and exact-image generic VM liveness pass. Original
macOS policy remains Full and lab Permissive by fresh user JSON. Installed
boot021 and current entry remain. M1 offline readiness plus human start suffice
for one filmed attempt 11; no additional M5 approval loop or setup restart.
Record all readable lanes and video times through the stop criterion, decode
IDs offline, then return. Native userspace remains the gate before Linux-side
control/input and Omarchy configuration; no performance-parity claim.

## 2026-10-14 · Accept boot030 readiness and capture public device/probe boundaries

M1 independently verifies archive before extraction, 13-file intake, 90 cases,
reviewed controller/decoder hashes and clean pin. Human confirms proxy/video
including all four panel rows; post-attempt-10 policy prerequisite already PASS.
Publish readiness before one filmed attempt 11. Record literal lanes before
using the offline public-table decoder; preserve unreadable fields as unobserved.
Review early and final video within the existing stop bound. Preserve installed
boot021/gates/single skip; no retry, settings changes or inferred driver fault.

## 2026-10-14 · Preserve decoded probe identity and distinguish watchdog task context

Attempt 11 video/photo identifies final D=C=0059 / B=63 at the second pin-controller
platform callback boundary, while the first D=C=0057 instance returned 0. Follow
this device/operation evidence offline rather than guessing a driver skip.
Photo directly confirms phase 13, 25 timer ticks and two watchdog reports. The
first dump interrupted kdevtmpfs; later scheduler summary names kworker/u4:1.
Do not assign the first stack to the final callback or claim an exact fault.
Keep obscured lower frames unconfirmed and kernel heartbeats separate from
unobserved diagnostic userspace/liveness. Return was instructed at the bound;
confirmation remains pending. No retry/settings changes; fresh M5 return checks
and targeted offline analysis next. Preserve media locally and publish safe text.

## 2026-10-14 · Repair identified GPIO handoff gaps without treating a boundary as a fault PC

Attempt 11 identifies the main pinctrl platform callback, not an exact failing
instruction. Use exact Linux source/compiled REA plus independent Apple byte
observations to bound the hypothesis. Reject Apple's cross-boundary init
pseudocode; retain verified in-body instructions only as corroboration of the
public Linux register layout. Implement original t6050 cache geometry and
init_hw sequencing, using Linux IRQ-off semantics and checking readback rather
than overriding a locked pad. No blanket driver skip, new hardware routing or
proprietary code. Include stages that distinguish cache initialization from
registration and IRQ handoff if native still stalls. Tests cannot establish
that the synthetic pending source existed on this unit.

Post-attempt-11 protection/return PASS. Preserve boot021/current entry and all
prior evidence. Boot031 is a RAM Image update only. M1 offline readiness and
human start authorize one filmed attempt 12 under the unchanged stop/return
bounds; no extra approval round trip or repeated setup. Record GPIO errors
separately from userspace success. Native PID 1/liveness gates Linux control,
input and the configuration-agent Omarchy work; efficient SMP/GPU remain later.

## 2026-10-14 · Accept boot031 intake and bound attempt 12 to one filmed RAM launch

M1 independently verifies the archive before safe extraction, all 13 files,
90 offline cases, source/controller hashes and clean client pin. Human confirms
proxy running and recording; M5's return/protection prerequisite already PASS.
Publish readiness, then the reviewed launcher once. Record GPIO counts/errors
and public boundary values as observed, without treating an earlier boundary as
a proven fault. Stop at the existing bound and return. Installed boot021, gates
and fixed arguments remain; no retries, new blacklist or settings changes.

## 2026-10-14 · Narrow attempt 12 follow-up to the observed GPIO cache boundary

Boot031's first pin controller reports IRQ handoff 61/7/1 and successful return.
The final main-controller marker advances from prior B63 to B73 bounded cache
initialization. Investigate that exact operation offline; the marker is not a
blocked PC, proof of an IRQ storm, or evidence of an arbitrary driver to skip.
Preserve watchdog task context: the first dump is PID12/kworker/u4:0/device1,
while later device2 scheduling names PID38/kworker/u4:1. Do not assign the first
stack to the final main-controller cache operation.

Video/photo are reviewed, with literal final lanes and actual GPIO counts/return
recorded; the 40.163333s clip cannot establish full 120s coverage. Native userspace
and 60s liveness remain unobserved. Human confirms Macintosh HD return; M5's
fresh read-only policy/default review is pending. No retry/settings changes.

## 2026-10-14 · Respect firmware-excluded pins instead of scanning every declared register

Attempt 12 and independent REA/source evidence justify a narrow GPIO exclusion
repair. Translate the observed non-identifying pin list into the standard Linux
gpio-reserved-ranges property, not proprietary code. Validate geometry/list on
the live ADT before uploads and preserve exact packaged/effective DT checks.
Use explicit permitted defaults and a sparse cache; a readable predicate alone
is insufficient justification for retaining a contiguous raw-default scan.
Preserve GPIO numbers and reject forbidden GPIO/pinmux/IRQ operations. Refuse an
initially pending reserved IRQ before enabling parents; do not override pads.
Add a pin-index panel to make another stopped read actionable. Retain rejected
pseudocode limits; physical cause and successful repair remain unproven.

Full build/tests and generic liveness pass. Only Image and one Stage-B DT
property change. Post-attempt-12 return/policies PASS; no host settings changed.
M1's offline readiness plus human start suffice for one filmed attempt 13, then
return under the same bound. Preserve current boot021 entry and all previous
results. Native userspace comes before Linux control/agent configuration,
Omarchy, and separate GPU/SMP/efficiency validation.

## 2026-10-14 · Accept boot032 readiness and retain the indexed GPIO evidence

M1 independently verifies archive before extraction, 13-file intake, 102 cases,
reviewed hashes, clean pin and the exact one-property DT change. Human confirms
proxy and recording; post-attempt-12 protection prerequisite already PASS.
Publish readiness then invoke the documented launcher once, preserving the new
live GPIO gate. Capture literal I together with D/C/B and actual counts/errors;
no inferred pin fault from a boundary. Keep recording through the stop criterion,
then Macintosh HD. No extra approval loop, retry or settings/volume changes.

## 2026-10-14 · Separate attempt 13 heartbeat from GPIO and userspace progress

Boot032's controller GPIO contract passes, but native samples have W00 and
D/C0000/B00/I000 while P05 and H00 through H06 appear. Do not treat I000 as a
pin 0 failure, carry over prior GPIO success, or infer userspace from watchdog
updates. P05 narrows a source boundary, not an exact blocking PC; inspect
worker/scheduler/console progress offline. Preserve unreadable S/timer/phase
fields and absence of readable stack or GPIO counts. The 40.13s clip is partial
coverage; the still photo adds no duration. Return instructed; confirmation
pending, fresh policy/default not checked. Attempt consumed, no retry/settings
changes. Native userspace remains the gate for Linux control and Omarchy.

## 2026-10-14 · Remove scheduler rendering before adding more hardware changes

Attempt 13 shows changing kernel heartbeats but no attributed GPIO operation or
userspace. Exact source reveals full-panel repainting at scheduler checkpoints,
including locked/IRQ-disabled paths. Keep phase/PID/counters in RAM and sample
S from the existing watchdog. Verify actual hook state and linked instructions;
do not claim the unmeasured native stall is fixed. Preserve boot032 GPIO repair
and all hardware gates; only Image changes. Exact source answers this question,
so no additional proprietary decompilation or broad REA sweep is justified.

Post-return user policies and M5 read-only checks supersede pending return status.
No fresh policy exits supplied; default/installed object/authenticated-root not
rechecked. M1 readiness plus human start suffice for one filmed attempt 14.
Time the stop independently of media upload; no retry or settings changes.
Native userspace, control/input/RAM root and configuration agent precede Omarchy
and separate acceleration/SMP/power-efficiency validation. Claude follows
`native/boot/claude-workflow.md` with the same boundaries and evidence standards.

## 2026-10-14 · Accept boot033 readiness; record boot034 observation proposals

M1 independently verifies the archive before extraction, 13-file intake, 102
cases, reviewed controller hashes, clean pin and an Image-only payload delta.
The human reports the M5 proxy running; recording starts before the single
launch. M1 also records, at the user's request, proposals for M5: enable the
kernel's own stall detectors with panic output drawn without the workqueue,
and load the GPIO driver after PID 1. These are proposals; M5 owns boot034.
The m1n1 hypervisor needs m1n1 changes on t6050 and is deferred (study in
`research/m1n1/`). No retry, settings or volume changes.

## 2026-10-14 · Record attempt-14 native PID 1 and the silent reset; no retry

Attempt 14 proves native diagnostic userspace and the boot032 GPIO repair on
hardware, but the SoC resets about 5.6 s after PID 1 with no message. Record
the observed times, panel decode and GPIO counts literally. Treat the reset
trigger as unknown, with ranked hypotheses (PMGR sync_state power-off, ANS
mailbox/SART, idle path). The next native test should change one variable and
print genpd state and per-second heartbeats. Attempt consumed; no retry or
settings changes before M5 review and fresh instructions.

## 2026-10-14 · Attack the reset trigger natively before more hypervisor work

The hv002 session never got past the m1n1→m1n1 chainload, and the chainload is
not on the critical path for the reset question. Exact source answers the first
open attempt-14 hypothesis: genpd sync_state ignores `pd_ignore_unused` and
releases every unclaimed boot-on domain (152 of 188 here), which matches the one
5 ms late-init step and the 5.6 s delay. Test that single variable on the proven
native path (Image only), with a bounded one-domain-per-500 ms ladder after a
long stable window so a reset still names its domain. Do not claim the cause
until the native run; keep the hypervisor work as a parallel track.

## 2026-10-14 · Repair and instrument the chainload before more hypervisor work (hv003)

hv002's hypervisor change set has still never executed: its session stopped at
the m1n1→m1n1 chainload with a frozen restored logo and no USB device. Do not
guess at HV code. Change what differs from the field-proven Asahi stage-1→2
path and make the next failure describe itself: a padded-literal copy stub
(the stub's 64-bit entry literal sat at 4 mod 8 and runs with the MMU off),
SEPFW-only relocation with a 16-byte in-place ADT patch applied last and
reverted on failure, a `top_of_kernel_data` that never drops below the live
heap, a read-only layout gate, and a breadcrumb strip painted by the host, the
stub and 16 early m1n1 steps because the M5 has no reachable UART. Run it as a
ladder of separate human-started rungs (`--layout-only`, `--chainload-only`,
`--control stock`, then the full run) with a power cycle between them, and
stop at the first rung that fails. Keep the hv002 change set byte-identical.
Label the misaligned-literal explanation Likely, not confirmed; claim no
chainload or hypervisor progress until a rung passes on hardware. Close the
launcher's terminal echo of non-protocol target output (it carried the device
serial) in the same change.

## 2026-10-15 · Record attempt 15 as informative but confounded; recommend one clean rerun

Boot034 changed one variable and the attempt-14 reset at ~8.8 s did not recur, so
genpd's bulk sync_state power-off was the trigger of that reset. A second silent
reset at ~27.7 s during the release ladder cannot be attributed: the M1 host
kernel-panicked at the handoff and hard-reset in the same seconds, and the
controller record is incomplete. Report the three candidates (ladder step 6,
step 17, host USB reset) with their weaknesses and claim no culprit domain. A
host failure is not an experimental outcome, so one rerun of the unchanged
package on a freshly restarted M1 is the cheapest way to separate them; the
human and M5 decide. Film steadily and low so domain names stay readable.
Retract the earlier device-tree-order estimate of when display domains release.

## 2026-10-15 · Drop the SMC-owned power domains from the Stage-B DT (boot035)

Attempt 15 confirmed that Linux powering PMGR domains off can reset this SoC,
and both resets so far followed the release of an SMC-owned I2C master by the
same ≈ 5.6 s. Asahi never exposes `smc_*` domains, and nothing on t6050
consumes them. Remove the seven nodes from the Stage-B DT and change nothing
else, so attempt 16 tests one variable: if the ladder completes and Linux stays
up for 180 s, the remaining 145 unclaimed domains are safe to power off and the
project has its first stable, power-managed native baseline. Keep the boot034
kernel (sync_state fix, trace and ladder) for attribution. Do not claim the SMC
mechanism until attempt 16 or the PMGR probe shows it. Leave the
framebuffer-domain claim and the M1 launcher's tty mitigation for later
handoffs, because each would add a second variable or change a reviewed
controller digest.

## 2026-10-15 · Adopt the SMC-less Stage-B DT as the native baseline; leave attribution open

Attempt 16 (boot035) shows Linux releasing 74 boot-on unclaimed domains one at a time
and staying alive past 108 s with PID 1, one CPU and the 60 s milestone. Treat the DT
without the seven SMC-owned `smc_i2cm` nodes as the baseline and carry the removal into
the t6050 DT draft. The step-17 explanation for attempt 15 is refuted. Whether the SMC
domains or the M1's post-panic reset caused attempt 15's second reset is not separated,
because this run changed both; do not claim a proven mechanism. A boot034 rerun without
an M1 panic or a single-domain proxy probe would separate them, at low practical value.
The next gates are a Linux control channel and RAM root, then SMP, idle and DVFS, each
with its own evidence. No parity or efficiency claim.

## 2026-10-15 · USB control channel: a CDC-EEM gadget on the PHY state m1n1 leaves (boot036)

Build the control channel without a Linux Type-C PHY driver. The parts:

* three plain `snps,dwc3` device-mode cores at high speed;
* DMA through DART instance 1 with stream 1, exactly what m1n1's own gadget
  uses on this Mac;
* every ATC 0–2 power domain disabled, so Linux neither arms AUTO_ENABLE on
  them nor releases them;
* the gadget stack built into the Image (the Stage-B initramfs carries no
  modules).

The function is CDC-EEM, not NCM or ECM. EEM uses bulk endpoints only, the
ports flag `ncm-interrupt-ep-disabled`, omarchy-m5 saw NCM stall on its
interrupt endpoint, and macOS 26.6.2 has an EEM driver. Addresses are IPv6
link-local only with fixed locally administered MACs, so nothing on the M1 is
configured or routed. Root logs in by key only; host keys are made in RAM.

Alternatives kept as fallbacks, one variable at a time: both DART instances
(Asahi's layout; the USB-DT side session's candidate) and NCM.

Consequences:

* the link is USB 2.0 only, and nothing can bring the PHY back after a
  suspend (the quirks keep it from suspending);
* boot036 runs only after attempt 16 gives a stable baseline;
* the SSH key is the user's decision (`blockers.md`).

## 2026-10-15 · boot036 authorizes the M1's own key; kernel builds are reproducible

The M1 generated its own ed25519 key and committed only the public half
(`a6717b0`), so the private half never leaves the controller. The shipped
initramfs authorizes exactly that key, and the packager checks it. The VM
self-test cannot use that key, so its overlay authorizes a separate test key;
the overlay is never shipped.

Kernel jobs pin `KBUILD_BUILD_TIMESTAMP`, `KBUILD_BUILD_USER` and
`KBUILD_BUILD_HOST`, so a rebuild gives the same Image. Without that, every
rebuild changed the Image digest, and the RAM root (whose modules and checks
pin one kernel) could not follow boot036's kernel.

## 2026-10-16 · Do not patch the E1 probe on the M1; stop and hand the fix to M5

The E1 probe stopped on its first live step with a NameError raised before the serial
port was opened, so no request reached the M5. The approval covers the reviewed probe and
the procedure says stop on any STOP line, so the M1 neither edits M5-owned code nor
retries. M5 fixes this and the same pattern in the PMGR probe and adds an offline test
that builds the live API object. A rerun needs M5's patch, the M1's fresh offline
verification and the human's go. Offline unit tests with fake transports did not cover
this path, so each new live tool needs a test that executes its wiring with the real
imports.

## 2026-10-16 · Keep the boot036 USB baseline; change only the gadget function

Attempt 17 shows Linux device-mode USB working on the M5's dwc3 cores and the host enumerating the
gadget, so keep the three controllers, DART mapping, ATC-domain exclusion and key-only SSH. macOS 26.0.1
cannot bind CDC-EEM on this M1 (the kext is not in the kernel collection), so only the function type
changes: ECM, NCM or ACM serial, each of which macOS binds today. The M1's earlier kext check was
insufficient; intake must confirm loaded or available state with kmutil, not only the stub plist. Resolve
the interrupt-endpoint question before choosing ECM or NCM. No parity, input or performance claim.

## 2026-10-16 · Control channel: CDC-ACM log port + CDC-ECM, after attempt 17

Attempt 17 showed the hardware side of boot036's USB link works and that the
M1's macOS cannot bind CDC-EEM. Change only the gadget's functions: a CDC-ACM
serial port that the M5 writes its kernel log to and never reads, so the M1
gets `dmesg` with no network at all, plus CDC-ECM for the network and key-only
SSH. Both macOS drivers are loaded on the M1. Both functions use an
interrupt-IN notification endpoint, which the ADT flags for Apple's NCM and
which m1n1 never transmits on; attempt 18 therefore tests that endpoint, and
the serial port's silence or output answers it even if ECM fails. Keep Image,
config, DT, m1n1 and launcher byte-identical to boot036 so the attempt changes
one variable. The RAM root is asked to default to ECM for the same reason.

## 2026-10-16 · Probes: alias function-local imports before a class body uses them

The E1 probe stopped before any device contact because a class body assigned
`M1N1Proxy = staticmethod(M1N1Proxy)` with `M1N1Proxy` imported in the
enclosing function; a class body resolves such a name in class, global and
builtin scope only. Alias the import first, and test the live wiring by
building the API through `connect_and_run` with stub m1n1 modules, so a
regression fails offline rather than in the lab.

## 2026-10-16 · M1: read the ACM log port with a reader that never writes

The gadget's serial port keeps the default line discipline with ECHO on, so a
host terminal that echoes would write every received log line back to the M5 and
get it echoed again. The M1 therefore reads the port with a small tool instead of
plain `cat`: `O_RDONLY`, no writes, terminal flags read first and local echo
cleared only if it is on. A pty test shows the difference (plain `cat` with echo on
wrote 130 bytes back; the tool wrote 0). macOS's default on an unrelated serial
port was raw with echo off, so the guard may be unneeded; it costs nothing. The
driver report uses the registry (`ioreg`), which opens no port. Nothing the
checklist touches changes.

## 2026-10-16 · Boot the Omarchy desktop on boot035 before the USB link works

Attempt 18 showed the USB link's problem lies in the gadget's control endpoint
after configuration, and Linux itself kept running. The RAM root reaches the M5
through the m1n1 proxy before Linux starts, so the desktop does not need the
link. Boot it on the boot035 package, attempt 16's proven kernel and DT with no
USB controllers, so the only new variable is userspace. The video is the only
evidence this time. The control channel continues as its own candidate
(boot039, bulk-only), and the RAM root moves to the newer kernel once the link
works.

## 2026-10-16 · Make the repository public

The first native desktop is the milestone the user wanted on record before
opening the project. The audit found nothing that the host-protection rules
forbid (no identifiers, keys, media, images or decompiled code in any pushed
revision), so the same remote is made public rather than a fresh copy, keeping
the history and the Releases that the attempt reports cite. From now on every
push is public at once: documents are written for outside readers, the
RAM-root image and the second Mac's private key never enter Git, and the
project's framing is fixed in the README: unaffiliated with Apple, Asahi Linux
and Omarchy; AI-assisted; a work in progress whose goal is parity with native
macOS on this machine, with no performance claim until it is measured.

## 2026-10-16 · Decompile freely, publish only original work

The user's position: decompiling this Mac's macOS drivers with REA is a major
accelerator and should continue, while the published code needs to contain no
decompiled code, only what works. This is the clean-room split the project was
already following: REA output stays in the ignored `build/` tree; findings in
Git are specifications (addresses, sequences, formats, timings, each with its
evidence and confidence); Linux drivers are original code written from them,
ideally by a session that does not open the decompiler. The split matters more
now that the repository and its Releases are public: a compiled kernel image is
distribution, and a driver derived from Apple's code could neither meet the
kernel's GPL nor ever be shared. A driver written from a specification can be
published later. Recorded in `AGENTS.md` (Conventions) so every session
follows it. Not legal advice; Apple's licence terms, which restrict reverse
engineering except where the law permits, are a contract question separate from
copyright.

## 2026-10-18 · Change the launcher for the installer-built Omarchy root

The reviewed launcher had not changed since attempt 18, and every handoff pins its digest. The
root Omarchy's own installer builds is 2.34 GB, which the proxy client's default 1 GiB heap
refuses before a byte is written and which needs about 7.5 minutes of upload against a 300 s
deadline. Shrinking the root to fit would drop Chromium, LibreOffice and the agent tools and make
it Omarchy-style again, so the launcher changes instead, in the smallest way: a third profile with
a 3 GiB heap, a 900 s deadline, its own confirmation and its own pin, while the two existing
profiles are shown by test to behave exactly as the committed launcher did. The user approved the
change on 2026-10-17 and the handoff on 2026-10-18. The risk the heap adds is where 2.39 GB lands
in the M5's RAM relative to live carveouts, which only the native run can answer; the checklist
reads m1n1's heap and memory lines from the video and treats a reset during the upload as that
evidence. A two-stage delivery over the USB link remains the plan once that link works.

## 2026-10-18 · Passwordless sudo for the desktop user in the lab Omarchy image

Agents running inside Omarchy on the M5 need root for package installs, loading modules and
driver work, and the RAM-root image's desktop user has no password, because there is no keyboard to
type one. The user approved passwordless sudo for `omarchy` in this lab image on 2026-10-18,
confirming it directly in the session that builds the image. It uses Omarchy's own permanent grant,
`/etc/sudoers.d/99-omarchy-permanent-nopasswd-1000`, as `omarchy-sudo-passwordless permanent`
writes it, so Omarchy's bar shows its indicator and its own `--disable` revokes it for the rest of a
boot. The image lives only in RAM, is offline except through the M1's relay, and accepts only the
M1's key over SSH. Nothing grants root to any other account. Recorded as deviation 24 of job 045.

## 2026-10-19 · Attempt 26 is keyboard-only; read-only storage waits for a reviewed launcher change

The launcher refuses any Stage-B device tree whose NVMe node, or any of its three cpufreq
controllers, is not `status = "disabled"` (`check_stage_b` in `native/boot/fdt.py`). The check runs
on the package's tree, on the tree m1n1 prepares and in `make-package.py`, and it is what keeps
Linux's storage driver from binding to the internal SSD in a launcher-driven boot. Attempt 26 was
first scoped as keyboard plus read-only storage, which a tree with storage disabled cannot deliver.

The user decided on 2026-10-19 that attempt 26 is keyboard-only and that storage follows as attempt
27 behind a separate launcher change that the user reviews before it is applied. The recommendation
the user accepted: a keyboard problem then cannot be mistaken for a storage-controller problem, the
NVMe controller has never run natively, and loosening a safety guard is not bundled into another
attempt. Until the user approves that change, every shipped Stage-B tree keeps the NVMe node and
the cpufreq controllers disabled, and the committed launcher stays byte-identical so every
handoff's digest pins hold. Storage is prepared in full offline (modules, a write refusal in
nvme-core, a virtual-disk test, a read-only load script) and kept out of the attempt-26 package.

## 2026-10-19 · Attempt 27 is the two-stage boot with attempt 26's fixes; read-only storage moves to attempt 28; the CPU track starts offline

Attempt 26 switched the M5's keyboard on and ran for 63 minutes with no fault, and it measured
where the slowness is: one core, at the speed state the firmware left it in, draws the 3456×2160
screen in software at about 0.47 s per update, which is also why the terminal repeated letters (the
key release waited behind a frame longer than the 250 ms repeat delay). The keyboard path itself is
clean. The user accepted on 2026-10-19 the order below, chosen so that every later attempt costs as
little as possible and the real limit, the CPU, is worked on at once:

* **Attempt 27 = the two-stage boot** (VM job 049: a 60 MB stage one through m1n1, the Omarchy root
  over the USB link at the link's speed instead of m1n1's, about 2 minutes of transfer instead of 8)
  **with the attempt-26 fixes in the Omarchy root** (repeat delay 1000 ms, the leaked menu pollers,
  the keyboard switched on at boot by the proven steps, the idle sshd noise). No new hardware step:
  the keyboard path ran in attempt 26 and the delivery change is in software; the gadget's second
  bind on the same controller after the switch is the one thing the VM could not exercise.
* **Attempt 28 = read-only storage**, behind the launcher change the user reviews (design in
  `build/launcher-ro-storage/REVIEW.md`), unchanged in substance from the 2026-10-19 decision above,
  one attempt later. The first native use of the SSD controller stays its own attempt.
* **The CPU track starts now, offline, in parallel:** frequency scaling for the boot core (the
  device-tree nodes exist and are disabled; the launcher's guard refuses them enabled, as it refuses
  NVMe, so it needs its own reviewed allowance), and the facts on how macOS starts the other 17 cores
  (m1n1 cannot start them on this chip; cause unknown), from this Mac's own binaries under the
  decompile-freely rule. Neither touches the launcher or runs on hardware until reviewed.
* **Deferred:** the trackpad, the M5's own network, the desktop's drawing cost beyond cheap runtime
  tests, and the five early boot lines (harmless until the GPU).

The agent over SSH works today and does not need the desktop; it shares the slow core, so heavy
work on the M5 waits for the CPU track. The desktop stays slow until that track lands.

### Continuation review, 2026-10-19: evidence limits and completion

The resumed work retains the attempt ordering above. Job045's new root passed
its exact-kernel VM desktop/link checks; job051's experimental CPU module passed
compilation, sanitizer and narrow DT/schema checks; SMP behavior findings are
written. Work is uncommitted, as requested in the main-agent handoff. Results,
pins and unresolved issues are in `native/boot/subagent-review-2026-10-19.md`.
The next integration step is a new stage-one/root pairing and repeated job049
tests before the attempt-27 handoff; old tests name the preceding root.

Several earlier statements need qualification. The CPU's actual clock is
unmeasured; requested state is not clock telemetry. Frequency scaling and SMP
are worthwhile but cannot be assumed to remove serialized rendering costs or
replace GPU/display support. Automatic keyboard loading changes timing from
the successful manual path and must be checked natively. Early power-domain
and timer errors have unresolved effects, not an established harmless status.
Transfer-time estimates are not full-size native two-stage measurements.
No proprietary binaries or raw REA output are added to public artifacts.


### Attempt-27 integration, 2026-10-19: exact pair, bounded first native switch

The new root and rebuilt stage one passed job049's full failure/switch test and
an independent normal-path boot. Both manifest records move together; the M1
checks their agreement with the stage-one embedded pin before any launch.
Existing launcher/boot042/boot021 pins are unchanged. Native tests remain NOT RUN.

For the first native two-stage boot, the checklist permits one image send and
records a failed switch or missing second USB link without automatic retries
or driver repair. The deliberate bad transfers remain VM-only checks. This
keeps the first native transition attributable and bounded; it does not remove
the receiver's tested recovery behavior. Automatic keyboard loading is also
observed explicitly because its timing differs from attempt 26's manual path.

Publish only reviewed source, sanitized findings and image hashes after the
user's commit review. Private images are transferred directly to the M1; no new
GitHub release is required. Inherited kernel-config/compositing experiments
(jobs047/048) are outside the publication scope. Exact evidence and scope:
`native/boot/attempt27-two-stage-validation.md`.


### 2026-10-20 · Publication approved; M1 intake precedes the restart for attempt 27

The user approved committing the reviewed handoff, pushing it to the existing
public repository, and keeping offline CPU/SMP work in a separate commit.
Images remain private. This closes the commit-review gate recorded above.

The M1 first pulls and verifies the handoff, boot042 and both privately
transferred images. After offline readiness, use the established fresh-M1-
restart/cable-reseat procedure before the next human-started attempt. Keep the
M5 in macOS while intake is pending. Native attempt 27/live checks remain
NOT RUN; no policy, volume, firmware or bootloader change is authorized here.

### 2026-10-20 · M1 accepts the verified pair while retaining test failures and coverage limits

Both privately transferred files equal the public pair pins, including the
embedded root/kernel/count/size metadata; boot042 and the launcher remain
unchanged. Record offline readiness without a live launch. Preserve initial
test failures: the stale source-label spacing assertion is corrected, and the
known USB test close race is made deterministic by waiting for device EOF
before closing SSH stdin. Neither changes production transport or launcher.
Two absent legacy fixtures remain skipped; macOS sshd cases are handshake-only.
The system LibreSSL TLS handshake fails without the proxy too; the unchanged
proxy suite passes under the existing bundled OpenSSL runtime. No host install
or TLS-verification relaxation. Native readiness still requires the fresh M1
restart/cable/unlocked procedure, fresh read-only M5 protection/default check
and human start. Keep CPU/SMP/storage work separate from the two-stage delivery.


### 2026-10-20 · Omit repeated routine boot-policy checks

The user explicitly declines another routine security-policy check, citing the
many prior original Full/lab Permissive results. The user also confirms that
the M1 has restarted. This supersedes the repeated policy-check prerequisites
in earlier handoffs for this attempt; the M1 agent must not block or ask again
for them. No fresh result is claimed, and no boot policy/default/volume change
is made. M1's independent image/package verification remains complete and the
normal launcher identity/DT/integrity checks remain intact.

The human may now select the existing iLinux Boot Lab entry and wait at
`Running proxy...`; the M1 follows the one-attempt checklist. Native attempt
27 and live outcomes are still NOT RUN until the actual launch and observations.


### 2026-10-20 · Consume attempt 27 without bundling a desktop-performance experiment

The one authorized native two-stage boot and one image send succeeded, with
USB returning after the RAM-root switch and automatic keyboard/rerun passing.
The human reports clean `omarchy` text but application opening remains very
slow. Keep delivery/image results separate from desktop performance: no CPU
frequency, SMP, storage, GPU, render-setting or agent-login experiment was added.
Menu cleanup remains unconfirmed without its after snapshot. Preserve stage-one
sshd noise, failed units and teardown warnings for M5 review.

The human returned to Macintosh HD; fresh routine policy verification was
omitted as already directed, with no new protection/default claim. Controller
key-parser/dependency error and roughly one-minute desktop-window overrun are
reported explicitly; future collection needs checked prerequisites and an
independent deadline. One launch/send consumed, no retry authorized by success.
Evidence: `native/boot/stage-b-2026-10-20-attempt27-result.md`.

### 2026-10-20 · Prioritize a usable CPU, independent Wi-Fi and persistent storage

The user's post-attempt-27 direction makes these the acceptance targets before
moving their main development/REA workflow into native Omarchy. Retain
macOS-class measured performance and efficiency as the goal; an agent login,
clean typing or a core count alone does not satisfy it. Include graphics latency
because the software renderer directly affects responsiveness and CPU energy.

Prepare the bounded CPU-frequency baseline/experiment first, using the existing
offline-tested candidate. This proposed attempt-28 scope supersedes the old
storage-attempt-28 ordering; it does not authorize live DVFS or change a launcher.
Keep SMP entry diagnostics, N1 transport work and read-only storage preparation
separate, and select later attempts by evidence/readiness. Do not copy the
macOS SPTM sequence or assume a mask-only change enables secondary cores.

Distinguish persistent Linux storage from reading encrypted macOS volumes.
Stage selected authorized research inputs privately; public Git receives only
permitted findings and original implementation. Preserve the existing entry,
original macOS and waiver of repeated routine policy checks. Current plan:
`native/boot/post-attempt27-plan-2026-10-20.md`. No new boot package, hardware
test, partition/write target or native installation is approved by this review.


### 2026-10-20 · Attempt 28 observes CPU state before selecting a frequency increase

The user authorized the CPU experiment, offline tests and M1 handoff push.
Package the first no-write stage of the post-attempt-27 plan: actual boot-core
identity, requested command/OPP mapping, short independent CPU/memory work and
available thermal observations. Current mapping and monitoring are not yet
native-validated, so no defensible live frequency cap is selected in this run.
Do not let historical assumptions about a low clock determine the answer.

Use a separate `cpu-observe` profile with exact DT/Image/stage-one pins,
prepared-tree controller/OPP validation and fixed userspace governor selected
before registration. Preserve the working one-core/two-stage/keyboard/USB path,
idle restrictions and disabled NVMe. The explicit-load module has immutable
writes=false/cap=0. No DVFS/voltage write, module reload, secondary startup,
storage probe or desktop-setting experiment is added. Unknown policy state is
an informative diagnostic outcome; a command value is not an actual clock.

The next handoff also fixes attempt27's collection mistakes: verify stage two's
unique journal key before observation SSH, enforce one monotonic deadline with
remote and local process bounds, and require a human-visible return timer.
Keep native/live NOT RUN until the human starts after M1 offline intake.
No repeat boot-policy check, original macOS/settings change, raw-data upload
or proprietary code publication. Exact scope: `tools/m1n1-client/attempt28-instructions.md`.


### 2026-10-20 · M1 accepts attempt-28 offline readiness without claiming a native clock

The published pair, embedded CPU asset manifest, boot042 package, source pins
and requested independent M1 tests pass; retain two absent old-profile fixtures
as skips. Current CPU-profile exact-payload/fake-handoff tests executed. Keep
M5's earlier VM harness failure and fresh normal-path pass distinct from these
M1 results and from native module initialization. No source repair or live
request was made during intake. Evidence:
`native/boot/attempt28-m1-offline-2026-10-20.md`.

Stop at offline readiness: attempts/sends zero, live checks NOT RUN, no real
observation window armed. The one human-started observation keeps immutable
writes=false/cap=0, checked root key before collection and the fixed switch-time
deadline/human return timer. Unknown OPP or absent telemetry permits no added
experiment. Waived routine policy rechecks remain waived; no restart or boot/
security/volume change is implied by readiness publication.


### 2026-10-20 · Keep memory in the post-attempt-28 diagnosis; no automatic frequency increase

Attempt 28 initializes the no-write CPU policy and observes command p-state 6
mapped to 2.652 GHz, agreeing with a short 2.650/2.651 GHz dependent-ADD estimate
under its stated assumption. The user still finds application response unusable,
with accurate typing, and explicitly asks the M5 agent to consider memory.
Preserve the new cache/working-set chase data as native evidence; do not compare
its roughly 332–337 ns larger-working-set result directly with the older
attempt-20 protocol or attribute GUI latency without a matched baseline.

No thermal/energy/power telemetry is available. Policy initialization does not
select or authorize a frequency cap/transition. Memory/cache/translation and
software rendering remain separate investigation targets alongside CPU state;
M5 reviews the data offline before choosing the next scope. One boot/send/load,
no retry, no frequency/voltage/settings/storage/SMP action. Human return was
within +560/600 s; no deadline extension. Exact evidence:
`native/boot/stage-b-2026-10-20-attempt28-result.md`.


### 2026-10-20 · Attempt29 tests memory locality/translation before choosing a hardware clock change

The user requests continued REA and execution of the next-attempt plan after
M1's successful attempt28 observation, including memory as a slowness factor.
Keep the functioning two-stage boot and add one small verified RAM-only bundle.
Inspect architectural cache/table-walk attributes and a locked loader stack PTE;
compare global/page-local access and per-allocation base/huge advice while
recording backing, faults, context switches and CPU-placement boundaries.

REA's DCS path is separate from CPU DVFS, but rejected whole-function pseudocode
and unresolved mapping cannot justify a memory-controller register poke. The
macOS QoS controls also show why a single default-OS number is not a matched
comparison. No frequency, voltage, memory-controller, global VM or rendering
change is selected; no thermal headroom or performance gain is claimed.

Use a distinct memory-observe confirmation and fixed600s return window, one
explicit read-only architectural module load and no CPU28 module load. M1
intake/human start precedes execution. Preserve original macOS, boot/security/
volume settings and the waived routine-policy checks. Public Git contains only
original code, sanitized evidence and behavioral REA findings; private inputs,
images and the VM-only identity-bypass control remain excluded.


### 2026-10-20 · Accept M1 attempt29 offline intake while preserving native unknowns

The supplied small bundle equals the published hash; all four regular members
and embedded asset hashes verify, with collector source byte-identical to Git.
Retained attempt28 pair, boot042, all30 source pins and helper/key checks pass;
106 requested M1 methods pass, two absent legacy fixtures remain skipped.
No code/test repair, extraction/execution of the archive or live connection
was needed. M5's separate VM/macOS/REA claims and retained failures are not
relabeled as independently repeated M1 or native results.

Stop at readiness: launches/root sends/bundle sends zero, no real window armed.
The later human-started run permits architectural observation and local
allocation advice only; CPU28 remains unloaded, no clock/controller/global VM
or settings change. A hint is not huge backing and a page-local result is not
pure TLB attribution. Preserve fixed600s return and waived routine policy checks.
Evidence: `native/boot/attempt29-m1-offline-2026-10-20.md`.


### 2026-10-20 · Consume attempt29; normal sampled attributes and huge backing do not identify desktop causality

**Attempt29 consumed: one native memory-observation boot/root send/bundle load PASS.**
Execution `41e34a6`; final `MEMORY_OBSERVED`, no frequency or global VM writes,
CPU28 module unloaded, one CPU. Sampled MMU/cache/stack attributes normal;
32/128 MiB huge-advice allocations report full huge backing. Global-random
base/huge medians 335.221/331.144 ns and 350.004/339.354 ns; page-local about 90–95 ns.
All 48 samples retained with backing/fault/switch/placement counters; no matched
macOS or desktop-causality claim. CPU estimate 2.651/2.649 GHz, no thermal/energy
telemetry. Human: accurate typing, massive application delay remains; zero menu
pollers before/after. No kernel fault or M1 panic observed. Macintosh HD return
confirmed at +321.424/600 s; owned processes ended. No retry, settings, policy,
volume, frequency/controller/global-VM, SMP, Wi-Fi or storage operation. Routine
policy checks waived; last reported Full/Permissive/default retained. Evidence:
`native/boot/stage-b-2026-10-20-attempt29-result.md`; full sanitized 48-sample data:
`native/boot/attempt29/native-observation.json`.

The human authorized the one filmed run after readiness. Reused pair/boot042
and explicit architectural bundle completed without loading CPU28. The page-
local layout changes cache and translation locality together; AnonHugePages
is measured backing, not proof of a hardware-TLB mechanism. Preserve all 48 rows
and clock/QoS/compiler/thermal limits. No global THP or clock change is selected.
M5 reviews offline before proposing any controlled follow-up, SMP/core or
renderer work. Keep the existing installed entry, original macOS and waived
routine policy checks. No automatic retry or additional setup.


### 2026-10-20 · Attempt30 attributes GUI stalls before changing CPU or rendering policy

The user requests investigation, REA and execution of an attempt30 plan after
accurate but severely delayed typing/application use. Preserve the working
native image pair. Attempt29's sampled cacheability and huge backing did not
identify a memory-controller fault; one M core/software rendering remain.

Three CPU-policy REA entries distinguish work-interval feedback, performance
requests and scheduler preferences. Two rejected decompilations are excluded
from implementation evidence beyond independently verified bounded call facts.
Original Linux instrumentation measures compositor CPU time, frame callbacks,
main-thread software CPU samples and IPC response during controls and human use.
It does not copy Apple policy, write hardware registers or claim equivalence.

A preliminary VM color-management A/B showed no useful gain, so that proposed
setting change is dropped. Exact-root VM callbacks differ sharply between tiny
and full damage, supporting native causal observation without relabeling VM
results as hardware performance. All samples/outliers and limits are retained.

Choose a distinct desktop-latency profile, one RAM-only 163,840-byte bundle and
fixed 600s return window. No CPU28/memory29 module, renderer, idle, DVFS, extra
core, storage, Wi-Fi, security or volume change. M1 verifies offline then the
human starts the existing Boot Lab entry. Routine policy checks remain waived.
Stop after this observation; follow the README outcome table for the next
change. No native speedup or power/thermal/parity claim is established today.


### 2026-10-20 · Accept attempt30 M1 intake without promising a desktop fix

M1 pulled **`cfebfb7`**, verified the 163,840-byte desktop30 bundle
(`26a36600…1f07`), all four regular members, asset manifest and byte-identical
collector source without extraction/execution. Retained attempt28 images freshly
rehashed with embedded pins PASS; boot042 thirteen files and all 37 source pins
PASS. Desktop-latency eight-line offline launcher and root sender dry-run PASS;
clean client `57a9339`, eleven helper pins, SSH config/operator key and fresh
no-forwarding config checks PASS. **127 methods PASS / 2 absent legacy-fixture
SKIPS**, no source/test repairs. Native/live/latency NOT RUN; launches/root/
bundle sends 0 and no real window armed. Human confirms M1 restart and proxy,
cable/power/unlocked/lid/recording/timer. One new authorized run follows this
published readiness; no earlier collector replay or module/settings operation.
Evidence: `native/boot/attempt30-m1-offline-2026-10-20.md`.

Preserve sampler-unavailable errors and partial phases. Callback is not photon
latency, process CPU covers all compositor threads, and the software sampler
covers only its main thread. No automatic retry or renderer/clock policy change.


### 2026-10-20 · Consume attempt30; profile the expensive draw path before selecting a policy change

**Attempt30 consumed: one native desktop-latency boot/root send/userspace
bundle delivery PASS**, final `LATENCY_OBSERVED`; no frequency/renderer changes
or CPU/memory module load. Execution `6e49687`. Two 20-callback controls:
small medians 256.940/256.346 ms, full 513.491/516.029 ms; compositor process near 97%
CPU, IPC medians 407.639/407.789 ms. Software main-thread samples mostly anonymous
executable, not yet attributed to LLVM/Mesa; lost 0, unmapped retained. All 40
callbacks including warm-ups and 414 IPC samples preserved. Human reports
prompt cue, accurate typing, delay remains; individual action times unlogged.
Clock estimate 2.651/2.650 GHz; no thermal/energy data. No kernel fault/M1 panic
observed. Macintosh HD return confirmed +223.531/600 s; owned processes ended.
No retry, settings, policy/default/volume, hardware, SMP, storage or Wi-Fi change;
routine checks waived. Restart is human-reported; measured M1 reader uptime
20,933 s does not independently establish freshness. Evidence and timing limits:
`native/boot/stage-b-2026-10-20-attempt30-result.md`; full sanitized samples:
`native/boot/attempt30/native-observation.json`.

Both tiny and full controls are slow natively, unlike calling the VM tiny case
a native fast path. Keep all warm-ups/outliers and long-tail human IPC. Main-
thread anonymous mappings are not proven rasterizer code; precise action and
presentation timing remain open. No blind renderer/clock change, extra core,
retry or additional setup. Preserve Macintosh HD, installed entry and waiver
of routine policy checks. M5 reviews offline before a separately scoped run.


### 2026-10-21 · Attempt31: remove verified redundant drawing before changing CPU policy

Attempt30's controlled workloads saturate the compositor on one CPU, while
clock estimates remain near 2.65 GHz. Select an original, narrow framebuffer-copy
optimization with byte-equality and fallback evidence. Keep color settings,
input, login, kernel, CPU topology and clock behavior unchanged. Reuse validated
REA behavioral facts; public Hyprland source answers this immediate question.
The measured VM gain supports a native experiment, not a parity claim.

Ship a newly pinned pair derived from attempt28. The compositor is default off;
a single bounded off/on/on/off crossover and 45s human phase enable it temporarily.
Both the main collector and independent ExecStopPost reset the original draw
path, with M1 checking both receipts. Package metadata remains that of the base
root; executable hashes identify the custom build. Reject the earlier idea of
restarting an obsolete custom desktop service absent from the retained root.
No native installation or persistent setting change occurs.

Keep full-pair transport validation separate from3456x2160 headless copy tests,
callbacks separate from visible presentation, and process CPU separate from
energy. Correct the earlier inference about Aquamarine warnings; do not discard
failed harness runs or cherry-pick startup-contaminated timings. M1 verifies
both new images and publishes readiness before human start. No routine policy
check or additional boot/security/volume action. SMP, thermal/frequency, GPU,
Wi-Fi and storage remain on the detailed plan after this bounded experiment.


### 2026-10-21 · Hold copy-only 31; account for the full menu/input delay

Do not restart, launch attempt31, send its root or run its collector. The user
rejects the copy-only proposal as insufficient for the reported3–5s menu/input
delay. Code/images and offline results remain useful but are not the next boot.
Read `native/boot/attempt31/hold-and-replan.md`: trace input-to-visible-action
latency and establish CPU/memory/software-rendering baselines first. No new
native experiment is ready. Existing macOS/boot settings and waived routine
policy checks remain unchanged. This notice supersedes earlier readiness text.

The attempt26 keyboard timestamp evidence points downstream without excluding
firmware latency. Memory attributes and a CPU clock estimate do not prove full
bandwidth or CPU functionality. Trace the original path and compare identical
CPU/memory/software-rendering work before selecting another native change.
Preserve the optional copy optimization without presenting its VM25% result as
a fix for seconds of user-visible latency. No revised native trial is scheduled.

### 2026-10-21 · Follow measured rendering occupancy; retain native hold

The revised diagnostic implements event-loop timing, buffer-commit correlation,
original CPU/RAM/pixel references and separate observer/drain controls. VM
terminal delay is dominated by render-loop occupancy; draining identifies
scene work as larger than the final pass. Threaded-renderer VM sensitivity
shows a much larger improvement than a final-copy-only change. Prioritize
native SMP with measured renderer threading and G17 interface validation.
Native CPU/memory measurements and physical input/presentation timing still
need a separately reviewed boot. Keep attempt31 held; do not relabel VM
results as native fixes or lower visual quality as a parity claim. See
`native/boot/attempt31/diagnosis/README.md`.

### 2026-10-21 · Establish raw reset entry before native SMP deployment

2026-10-21. User authorized native SMP and renderer-threading development.
Original guarded single-secondary startup candidate fully linked in the VM;
14 actual-function cases PASS both normally and under ASan/UBSan.11 census
and8 renderer tests PASS; real pinned ADT parser checks PASS. Linux two-CPU
shared-payload/futex smoke PASS for2,000 rounds. All are offline/VM evidence.
Fresh REA verified53 PMGR instruction words; cross-boundary pseudocode rejected.

New renderer policy uses online CPUs intersected with process affinity, cap4.
At identical3456x2160 pixels, two-CPU VM control terminal first-buffer delays
685–754ms became37–41ms with one configured worker; full callbacks221→216ms.
Six CPUs/four workers gave59ms full callbacks. Neither physical presentation,
native CPU functionality nor energy/parity is established. Code/evidence:
`kernel/experiments/smp31/README.md`, `validation.json`, and
`native/boot/attempt31/smp-vm-results.json`.

**Next authorized live step is census31A only.** M1 reads
`tools/m1n1-client/attempt31-smp-instructions.md`, verifies offline, publishes
readiness, then waits for human restart to the existing Running proxy entry.
Two guarded RVBAR reads, no CPU start, Linux launch, chainload, hardware write,
new image transfer or security/volume/default change; then return to Macintosh
HD. Reset-target/entry remains unknown. Even matching mirrors require review
before deploying the offline candidate. Native31A/SMP/renderer **NOT RUN**.

The old copy-only31 pair/profile/collector remain **HOLD**. This notice
supersedes earlier next-boot/readiness wording below. Original macOS remains
intact; routine policy rechecks remain waived.31B needs a reviewed RAM startup
path, exact two-core DT/launcher and native timer/IPI/coherency checks before
renderer integration or expansion. Other agents' jobs047/048 are untouched.


### 2026-10-21 · Accept M1 census31A intake without a startup deployment

M1 pulled **`964aaac`** and independently verified all 31 SMP source pins,
boot042's 13 files/declared boot021 revision and clean client `57a9339`.
Boot021 image SHA-256 `ff75f4a9…72664`; census offline PASS, no USB opened.
**19 methods PASS** (11 census, 8 renderer), no skips/fixes. Native31A/live,
CPU starts, SMP, Linux and renderer tests **NOT RUN**; live attempts/MMIO reads 0.
Human has already reported M1 restart and M5 Running proxy and confirmed direct
cable/power/unlocked/lid/90s timer. Publish before executing the authorized one
census. No new image, startup candidate, CPU start, chainload or write operation.
Old copy31 remains HOLD; 31B requires separate review. Routine policy rechecks
waived; macOS/boot/security/default/volumes unchanged. Evidence:
`native/boot/attempt31a-m1-offline-2026-10-21.md`.

Matching mirrors still require entry/deployment review. Preserve the old31 hold;
no image transfer, Linux launch or write-capable continuation is bundled.


### 2026-10-21 · Consume census31A; review matching mirrors before a startup deployment

**Census31A consumed**, execution `f105ed0`: one command, exit 0 in 1.155 s,
**two guarded RVBAR reads / zero CPU starts**. CPU0 and CPU1 both locked,
target class `vectors`, image offset `0x0`, mirror-only evidence. Result
`CENSUS_COMPLETE_REVIEW_REQUIRED`; **native SMP, Linux boot and renderer NOT RUN**.
Human returned to usual Macintosh HD; recorded +82.036 s from command start,
within 90 s. No retries/reconnect/PMGR read/write, image transfer, chainload,
CPU/module/renderer or boot/security/default/volume change. Existing proxy
exception diagnostic counter read/cleared as documented; no hardware write.
Owned caffeine stopped. Routine policy checks waived; protections remain last
reported. Old copy31 HOLD; 31B needs separate RAM-entry/deployment review and
native validation. Mirror equality is not execution proof or authorization.
Evidence: `native/boot/attempt31a-2026-10-21-result.md`; exact sanitized JSON:
`native/boot/attempt31a-census-2026-10-21.json`.

No live patch, reset-vector programming or CPU-start function follows matching
rows. Preserve the exact census schema and frozen source pins. M5 first selects
a concrete reviewed RAM deployment with first-instruction/parking evidence;
Linux two-core launcher/DT and timer/IPI/coherency checks follow separately.
Keep existing macOS/default/protections and waived routine rechecks unchanged.


### 2026-10-21 · M5 reviewed 31A; select CPU1 entry/park experiment

Reviewed M1 report `527defe`: CPU0/CPU1 locked mirrors match installed vectors;
zero starts, safe Macintosh HD return. Prefer a CPU1-only RAM-state controller
using installed boot021 over a new image/chainload. Exact image/symbol/source
checks verify entry branches, shared-state placement and dedicated CPU1 stack.
Five new offline audit methods plus 11 census/eight renderer regressions PASS.
Existing SMP call waits are unbounded; WFE-mode setter sends IPIs once a core
is alive. The proposed controller must handle ordering, bounded request/return,
late arrival and partial-write failures explicitly. It is not implemented yet.

**31B is planning only; no restart/live command ready.** M1 reads
`tools/m1n1-client/attempt31b-planning-update.md`; do not replay consumed 31A.
Next: implement/test the bounded start controller, then independently review
its release before one human-started CPU1 entry/park trial. Linux two-core
handoff/DT/launcher and renderer comparison follow entry evidence. All native
SMP/performance/energy claims remain unproven. Original macOS and settings
unchanged; routine policy checks waived. Prior 31A source pins stay historical;
the current stage-b pointer intentionally now directs to the planning notice.

### 2026-10-21 · CPU1 controller 31B implemented and offline validated

User authorized CPU1 controller implementation/testing and the M1 handoff.
Original controller uses installed boot021, a 192-byte RAM helper, the existing
CPU1 stack and exactly two startup-register writes. It verifies entry/identity
and two bounded timer-request completions; no Linux launch or CPU-frequency
change. Post-start reads/publication avoid global exception-guard changes and
counter clearing. Exact relocated code, topology, source pins and one-use
receipts gate execution. No chainload, reset-vector/installed-code rewrite,
boot/security/default/volume change or extra core. macOS remains intact.

46 Python methods PASS; GCC/Clang helpers byte-identical, actual ARM64 RAM
helper execution PASS, pinned-client serialization PASS, actual secondary-loop
normal/ASan/UBSan PASS, real ADT-parser fixture PASS. VM is not native proof.
See `native/boot/attempt31b/validation.md` and job 059. Fresh REA was unnecessary:
accepted PMGR behavioral evidence plus the exact public bootloader source
support this experiment; rejected decompiler pseudocode was not used.

**M5 preparation PASS; M1 intake pending; native 31B NOT RUN.** M1 follows
`tools/m1n1-client/attempt31b-instructions.md`, publishes offline readiness,
then waits for one human-started existing Boot Lab proxy session. Controller
60s/supervisor 65s/human 90s bounds; immediate Macintosh HD return after outcome.
No retry or automatic Linux continuation. Routine policy checks waived.
31A consumed and old copy-only 31 held; Linux two-core/timer/IPI/coherence and renderer
integration follow entry evidence, with performance/energy still unproven.


### 2026-10-21 · Accept M1 controller31B intake for the one bounded CPU1 trial

M1 pulled **`7d505fd`**; all **36** new source pins, boot042's **13** files,
exact boot021/192-byte helper/offline controller and clean client `57a9339`
PASS. **46 Python methods PASS** (19 controller, 3 supervisor, 11 census, 5 audit,
8 renderer), zero skips/fixes. No live-use receipt existed before/after tests;
no USB, target allocation or start. Native31B/hardware writes/CPU1/Linux SMP
**NOT RUN**, live attempts 0. Human reports M1 restart/M5 Running proxy and
confirms cable/power/unlocked/lid/90s timer. Publish readiness before one
supervised CPU1 entry/two-request test. Existing boot021, macOS/default/security/
volumes unchanged; routine policy checks waived. No Linux continuation or retry.
Evidence: `native/boot/attempt31b-m1-offline-2026-10-21.md`.

Retain exact write bounds and durable intent counts. Interrupted dispatch is
unknown completion, never permission to retry. A successful parked-loop request
is not Linux SMP or an automatic renderer/extra-core continuation.

### 2026-10-21 · Consume 31B after RAM-bound refusal; review offline before another run

**Decision:** preserve the once/consumed receipts and publish the exact STOP
without retry, reconnect or a live guard edit. Execution `a6ced17` returned
`STOP / preflight / ram_bounds`, exit 1, with zero mutation requests, CPU-start
writes attempted/acknowledged and completed requests. No helper or CPU1 setup
occurred. Human confirmed Macintosh HD return +57.883 s after command start.
Controller 0.781 s; supervisor 1.192 s, no deadline.

**Context:** 36 source pins and 46 offline methods passed, but the live RAM
predicate refused. Actual rejected bounds were not recorded, so the cause and
failing numeric component remain unknown. Internal census completion is
inferred from control flow; the later full text/features/fresh-RAM checks were
not reached. This supplies no CPU1-entry, RAM-fault or Linux SMP conclusion.

**Consequences:** M5 reviews the bound assumption and pinned BootArgs parser
offline with a regression fixture before proposing a separately reviewed next
step. No blind guard relaxation or automatic second command. CPU1 entry,
Linux/native SMP and renderer tests remain NOT RUN. Preserve installed boot021,
client pin, macOS and settings; routine policy/default rechecks stay waived.
Frozen checklists/readiness records remain for provenance and are superseded
by current coordination and `native/boot/attempt31b-2026-10-21-result.md`.

### 2026-10-21 · M5 reviewed 31B; corrected RAM gate ready offline as 31C

31B report `4fb684c`: STOP before allocation/start, zero mutation requests,
safe Macintosh HD return. Confirmed controller defect: its <1 TiB address
ceiling excludes this machine's DRAM, observed at 1 TiB with a 128 GiB span.
Exact rejected numeric fields were not recorded in 31B; no CPU/RAM fault is
established. Read-only chosen data, earlier native evidence and pinned public
bootloader source support the correction; fresh REA was unnecessary here.

31C retains the frozen 31B CPU1 sequence, verifies BootArgs' usable interval
against this exact machine aperture and matching target ADT, and records
boolean refusal predicates. Separate receipt/confirmation; preserve 31B.
60 Python methods, real BootArgs/ADT and high-address pinned-client tests PASS
in job 060; 14 new host methods PASS. No native action or macOS/settings change.
**M1 intake pending; native31C NOT RUN.** Follow
`tools/m1n1-client/attempt31c-instructions.md`; publish offline readiness, wait
for a fresh human start, one CPU1 trial then Macintosh HD. No Linux continuation.
Review: `native/boot/attempt31c/review.md`. Successful entry precedes two-core
Linux/timer/IPI/coherence validation and renderer threading. Policy rechecks
remain waived; performance/energy parity is still unproven.


### 2026-10-21 · Accept independent 31C intake; preserve consumed 31B

M1 pulled **`61bbe52`** and independently verified all **46** 31C source
pins, boot042's **13** files, existing boot021 image/helper and clean client
`57a9339`. **60 Python methods PASS** (11 new RAM/controller, 3 new supervisor,
46 prior), all nine requested subprocesses exit 0; no skips/fixes. No USB,
target allocation/start or real 31C receipt. Prior 31B evidence digests are
unchanged. Human reports M1 ready/M5 Running proxy; fresh human 31C start and
90 s timer confirmation follow publication. **Native31C, CPU1 entry and
Linux/native SMP/renderer tests NOT RUN; live attempts 0.** No installed-image,
macOS/security/default/volume change; routine rechecks waived and protections
remain last reported. No Linux continuation or retry. Evidence:
`native/boot/attempt31c-m1-offline-2026-10-21.md`.

The revised bound is verified offline, not a reason to replay 31B. Use only
the separate 31C supervisor after its fresh human start. Preserve the exact
write bounds, one-use receipts and immediate Macintosh HD return on outcome.


### 2026-10-21 · Consume 31C at CPU1 arrival timeout; review before any continuation

**31C consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**, execution
`c48464d` after handoff `61bbe52`. All 11 RAM-check booleans true, BootArgs
revision 3. **9 mutation requests, 2 CPU1 start writes attempted/acknowledged**;
arrival unverified, 0 timer requests completed, counter progress unverified.
Controller exit 1 in 4.466 s; supervisor 4.865 s, no deadline. Human confirmed
usual Macintosh HD return +51.953 s after start, within 90 s. No retry,
reconnect, rollback or further target command. CPU1 experiment ran; **Linux
boot/native Linux SMP/renderer tests NOT RUN**. A timeout does not prove CPU1
executed no instructions. Existing boot021/client pin, macOS and settings
unchanged; routine rechecks waived and protections remain last reported.
M5 next: offline review of CPU1 entry/arrival and observation path; preserve
all once/consumed receipts. 46 source pins and 60 offline methods passed.
Evidence: `native/boot/attempt31c-2026-10-21-result.md` and its two sanitized JSON
records. This supersedes frozen checklist/readiness text for the controller.

The corrected native RAM gate passed, but acknowledged CPU-start writes do
not establish CPU1 entry. Do not infer a zero-instruction start, hardware
fault or final parked state from this timeout. No automatic retry, extended
arrival window or Linux/two-core renderer continuation. Preserve the exact
partial evidence for M5 offline review and a separately reviewed next step.


### 2026-10-21 · M5: 31C reviewed; 31D console-isolation experiment ready offline

31C passed the actual RAM gate and acknowledged both CPU1 starts, then timed
out before verified arrival. Return to usual macOS confirmed. CPU1 may have
stalled before its flag; zero executed instructions is not established.

Public-source and exact-image review found unbounded diagnostic UART polling
before arrival. Fresh REA/Ghidra queries plus 214 byte/LLVM-verified instruction
words did not establish a missing power write; cross-boundary pseudocode was
rejected. 31D tests the console hypothesis with two RAM base zeroes plus cache
publication before start and partial reset/spin observations. USB retained;
installed boot021, start sequence, prior controller sources and receipts frozen.

73 Python methods, real pinned-client/parser paths and 9 actual-source UART
cases in normal/ASan/UBSan builds PASS in job 061. First harness compile warning
fixed without relaxing Werror. **M1 intake pending; native31D NOT RUN.** Follow
`tools/m1n1-client/attempt31d-instructions.md`: offline readiness first, fresh
human start, one CPU1 test, immediate Macintosh HD return. No Linux continuation,
new image, power/security/volume change or routine policy recheck. Performance
and efficiency unproven. Review: `native/boot/attempt31d/review.md`.

**Decision:** isolate the diagnostic-console dependency before proposing new
power/reset operations. Keep the three-second arrival bound. A success advances
to two-core Linux validation; no reset record advances to reviewed earlier-entry
instrumentation, not another unchanged retry. Missing native entry evidence
remains the blocker to renderer-threading gains on this machine.


### 2026-10-21 · Accept M1 31D intake for one console-isolation trial

M1 pulled **`c331796`**; all **60** source pins, boot042's **13** package
files, existing boot021/helper and clean client `57a9339` PASS. **73 Python
methods PASS**, all 11 required subprocesses exit 0, no skips/fixes; additional
independent console image/source audit equals the Git binding. No USB, target
allocation/start or real 31D receipt; prior 31B/31C evidence digests unchanged.
Human reports both computers ready. Publish before fresh human 31D start and
90 s timer confirmation. **Native31D/hardware writes/CPU1/Linux SMP NOT RUN;
live attempts 0.** Existing image/client/macOS/settings unchanged; routine
policy rechecks waived and protections remain last reported. No Linux
continuation or retry. Evidence: `native/boot/attempt31d-m1-offline-2026-10-21.md`.

Keep the three-second arrival bound and preserve all prior consumed evidence.
UART muting is temporary RAM state and an unproven hypothesis, not a native
fix. Fresh human start follows readiness; no automatic Linux continuation.


### 2026-10-21 · Consume 31D; no reset record requires earlier-entry review

**31D consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**, execution
`04ffeee` after handoff `c331796`. All RAM checks PASS, revision 3; direct USB
and expected UART bases PASS, initially enabled count 2, both RAM zeroes
published. **13 mutation requests, 2 CPU1 starts attempted/acknowledged**;
arrival unverified, 0 timer requests. **171 sequential samples** retained
`no_reset_record_seen`; this is not proof of zero executed instructions or
an atomic/final state. Controller exit 1 in 4.485 s; supervisor 4.866 s, no
deadline. Human returned to usual Macintosh HD at +44.628 s, within 90 s.
No retry, reconnect, rollback or further target command. **Linux/native SMP/
renderer tests NOT RUN**; installed boot021/client/macOS/settings unchanged.
Routine rechecks waived; protections remain last reported. M5 next: offline
review and separately reviewed earlier-entry instrumentation per the 31D
no-reset-record decision. Preserve all consumed receipts. 60 source pins,
73 methods and independent console binding audit PASS. Evidence:
`native/boot/attempt31d-2026-10-21-result.md` and two sanitized final JSON files.
Current result supersedes frozen pre-execution controller NOT RUN wording.

Console isolation did not establish arrival in this run. Preserve the partial
evidence and three-second bound; no automatic retry, speculative power write,
UART flush or time-limit extension. M5 reviews earlier-entry instrumentation
and its deployment before another native command. Linux SMP remains separate.


### 2026-10-21 · After 31D: improve evidence per boot; hold native31E

**Decision:** build and validate the offline test system and an earlier
stackless recorder before another native command. Do not repeat 31D unchanged,
lengthen its timeout or guess additional power writes. Preserve all consumed
controllers and receipts. Native31E remains HOLD; M1 receives offline-only
instructions, with no reboot requested.

**Evidence:** 31D saw no reset record after two acknowledged starts and console
isolation. Public compiled instructions expose a valid MPIDR-first publication
that the old observer rejects, although that defect did not cause 31D. Fresh
REA of two bounded functions (96 byte/LLVM words) establishes no extra CPU1
power write. The proposed Device-memory stack has unresolved entry-state and
alternate-path assumptions; the preferred original recorder keeps the C stack
intact and captures earlier state.

**Validation:** 110 VM Python methods, 38 source pins, GNU/Clang byte-identical
204-byte recorder and normal/sanitizer ordinary-STP tests PASS. Offline assembly
comparison caught a real branch relocation mistake. See
`native/boot/attempt31e/validation.md`; these passes do not establish native
reset behavior, code permissions, coherence, SMP or macOS performance parity.

**Next:** implement/review the bounded publication/observation adapter, then
collect early entry plus conditional repeated timer requests in one native
session. A healthy Linux two-core handoff should carry correctness, renderer,
memory and link measurements together; separately reviewed storage initialization
runs last. N1 work continues in parallel. Maximum utilization without measured
latency/energy is not the acceptance criterion.

**Helper workflow:** replace automatic M1 restarts in future reviewed handoffs
with a health gate. Attempt30's recorded 20,933-second helper uptime shows a
fresh restart was not a universal prerequisite. Keep a restart as recovery
when helper health fails, and never reconnect/retry an uncertain target session.
Routine policy checks remain waived; no boot/security/volume changes authorized
or performed by this offline milestone.


### 2026-10-21 · Complete 31E as one bounded early-entry campaign

**Decision:** ship the reviewed RAM-only recorder controller with fixed CPU0
translation checks, body-before-hook publication/readback, partial observations,
and conditional repeated timer requests. The two CPU1 start stores use an
original guard-free helper: the previous proxy command temporarily changed a
global exception guard while CPU1 could begin executing. Installed boot021,
RVBAR, mappings, permissions, macOS and volumes remain unchanged.

**Evidence/validation:** 181 VM Python methods; actual pinned-client serialization
and real BootArgs/ADT success/partial-timeout paths; independent GNU/Clang byte
matches for all new helpers; sanitizer checks and mutation/interleaving/fault
models PASS. Independent reviewers found no remaining blocking software-ordering
issue. Earlier REA did not establish another power operation, and none is added.
See `native/boot/attempt31e/controller-validation.md` for exact scope and hashes.

**Consequences:** M1 intake precedes one fresh human M5 Boot Lab start and immediate
Macintosh HD return. A healthy M1 need not reboot. The native experiment may
refuse permission/publication or still see no entry; neither permits a retry,
protection change or speculative write. Native31E/Linux SMP remain NOT RUN.
Successful bootloader callbacks are not Linux SMP, throughput, or efficiency.
Next physical evidence selects the two-core Linux correctness/performance batch
or a more precise earlier-entry repair. Original C stack remains in use.


### 2026-10-21 · Accept M1 image-only 31E intake before fresh human start

M1 pulled **`a79a275`**; **112 source pins**, exact existing boot021 and
**141 image-only Python methods PASS**, no skips/fixes. Both documented offline
commands exit 0; additional retained-package intake verifies all 13 files.
Clean client `57a9339`; source manifest `5be6295c…66d17a`. Symbol mode
`reviewed_layout_only`; full-symbol checks explicitly **NOT RUN** on M1.
Hardware operations 0, restart_ready false (expected), no real 31E receipts;
prior 31B/31C/31D evidence digests unchanged. Human reports both machines ready.
Publish before fresh human M5 lab start and independent 90 s timer. Healthy
M1 requires no routine restart; no policy recheck. **Native31E/CPU1/Linux SMP
NOT RUN/unverified; live attempts 0.** Installed entry/client/macOS/settings
unchanged. No retry/reconnect or Linux continuation. Evidence:
`native/boot/attempt31e-m1-offline-2026-10-21.md`.

Retain the explicit full-symbol verification limit and M5 VM evidence as
separate facts. The reviewed RAM recorder is conditional on native permission
and publication gates; no protection change or automatic Linux continuation.


### 2026-10-21 · Consume 31E; review CPU1 entry/visibility after successful CPU0 publication

**31E consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**, execution
`76514f0` after handoff `a79a275`. RAM/UART checks PASS; **EL2/VHE and all 16
translation probes PASS**. Recorder body/hook/whole-text readback verified.
**72 mutation intents; both CPU1 starts attempted/acknowledged**. Arrival
unverified; **93 recorder samples / 465 reads, highest phase 0, no identity,
error null**; reset/spin **94 samples, no_reset_record_seen**. CPU1 EL/cache bits
remain unknown, not disabled. No timer requests, counter progress or final
park verified. Controller exit 1 in 4.587 s; supervisor 5.024 s, no deadline.
Human returned to Macintosh HD +45.867 s, within 90 s. No retry/reconnect/rollback
or further target command. **Linux/native SMP/renderer tests NOT RUN**. CPU0
publication does not establish CPU1 visibility or zero executed instructions.
Installed boot021/client/macOS/settings unchanged; only session RAM code was
patched. Routine rechecks waived; no routine M1 restart. M5 next: offline
entry/visibility review using this richer evidence. 112 pins and 141 image-only
methods PASS; M1 full-symbol checks explicitly NOT RUN. Preserve receipts.
Evidence: `native/boot/attempt31e-2026-10-21-result.md` and sanitized final JSON.
This supersedes frozen pre-execution controller NOT RUN wording.

Keep CPU0 code-publication success distinct from CPU1 telemetry publication.
No record is not a zero-instruction or incoming-cache-state measurement.
No automatic retry, security/mapping change or Linux continuation; M5 selects
a separately reviewed observation from the retained partial evidence.


### 2026-10-21 · 31F observes before identity reads; preserve heterogeneous topology

**Decision:** use a separately reviewed vector-first original RAM recorder and
bounded conditional CPU1 campaign, preserving the exact installed boot021,
ordinary stack, mappings and two startup masks. 31E's CPU0 publication success
narrows the blocker but does not establish secondary instruction visibility.
The old pre-store identity filter could suppress useful evidence. Store first,
record unfiltered identity, validate it in the controller, preserve partial
progress and stop before a second store if any early progress appears.

**Core policy:** this hardware has12 Performance +6 Super cores, three clusters
of six. CPU1 is a same-cluster Performance target; heterogeneous scheduling is
a later layer. Validate cluster1 and Super representatives before expanding to
18 cores. Use measured capacities, frequency invariance, idle and energy/task;
do not accept the template768/1024 capacities as measured equivalence. The new
read-only collector and structural auditor prepare those checks without altering
boot042 or broadening31F's native scope.

**Validation:** 217 distinct VM methods, 194 image-only methods and138 source
pins PASS. Independent assemblers match all helper bytes. Source/entry/controller
reviews, bounded failure/interleaving models and real pinned-client integration
pass. VM execution cannot emulate physical reset/cache visibility or prove SMP.
The hook also serves a synchronous exception slot; marker != reset provenance.
Existing REA findings do not justify another power operation, so none is added.

**Next:** publish the fixed M1 intake/handoff, one fresh human-started lab session,
then Macintosh HD return. Healthy M1 requires no routine reboot; no repeated
policy checks or host/settings/storage changes. Next result chooses a precise
entry repair or a reviewed two-core Linux correctness/rendering/memory batch.
31F native and macOS performance/efficiency parity remain unverified.


### 2026-10-21 · Accept M1 image-only 31F intake before fresh human start

M1 pulled **`6092b11`**; **138 source pins**, existing boot021 and **194
image-only methods PASS**, no skips/fixes. Both documented offline commands
exit 0; additional retained-package intake verifies all 13 files. Clean client
`57a9339`; manifest `d5de4d4b…3b0161`. Symbol mode `reviewed_layout_only`;
full-symbol checks explicitly **NOT RUN** on M1. Hardware operations 0,
restart_ready false (expected), no real 31F receipts; prior 31B/31C/31D/31E
evidence digests unchanged. Human reports both machines ready. Publish before
fresh human M5 lab start and 90 s timer. Healthy M1 needs no routine restart
or policy recheck. **Native31F/CPU1/Linux SMP NOT RUN/unverified; live attempts
0.** Installed boot021/client/macOS/settings unchanged. No retry/reconnect
or Linux continuation. Evidence: `native/boot/attempt31f-m1-offline-2026-10-21.md`.

Keep full-symbol verification and M5 VM evidence separate. A vector marker
is not reset provenance; unexpected identity/progress after the first store
prevents a second store. No automatic retry or Linux continuation.


### 2026-10-21 · Consume 31F; no-marker branch needs entry/visibility review

**31F consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**, execution
`56f68f1` after handoff `6092b11`. RAM/UART and **EL2/VHE/all 16 translation
checks PASS**; recorder body/vector-hook/whole-text readback verified. **63
mutation intents; both CPU1 starts attempted/acknowledged**. Recorder **94
complete samples / 470 reads, phase 0, identity not_committed, error null**;
reset/spin **94 samples, no_reset_record_seen**. CPU1/EL/cache state remains
unverified/unknown; 0 callbacks, no park. Controller exit 1 in 4.567 s; supervisor
5.003 s, no deadline. Human corrected accidental Return problem selection:
returned fine. Corrected confirmation +80.498 s (includes correction), within
90 s; no actual return fault reported. No retry/reconnect/rollback/further target
command. **Linux/native SMP/renderer tests NOT RUN**. CPU0 publication is not
CPU1 visibility or zero-instruction proof. Installed boot021/client/macOS/
settings unchanged; only session RAM code patched. No routine M1 restart or
policy recheck. M5 next: offline effective-reset/visibility/first-store review.
138 pins/194 image-only methods PASS; M1 full-symbol checks NOT RUN. Preserve
receipts. Evidence: `native/boot/attempt31f-2026-10-21-result.md` and final JSON.
This supersedes frozen pre-execution controller NOT RUN wording.

The mistaken return-selection button is corrected by the human, not treated
as a hardware recovery incident. Preserve CPU0 publication success separately
from unobserved CPU1 progress. No automatic retry, timeout extension, mapping/
protection change, speculative power write or Linux continuation.


### 2026-10-21 · 31G: observe power before changing the CPU1 release sequence

**Decision:** Keep CPU1's start writes unchanged. Add fixed, live-ADT-bound
CPU0/CPU1 PS observations and preserve the vector/reset/spin campaign. The
latest REA plus safe topology read proves CPU1's address/mask association;
a speculative +0xc write or PMGR power-control change is unjustified.

**Implementation:** Original planner uses `acc-cores` and nonunique
`die-cluster-id` ordinals, rejecting missing or conflicting data. It fixes the
later-cluster four-core-stride assumption for six-core t6050 clusters without
starting them. The controller permits at most8 PS reads; guarded baseline
before CPU1, guard-free32-bit reads after starts, and final pair only on natural
arrival expiry or verified park. An in-flight observation deadline is a
separate STOP with no trailing reads. All read intents/partial fields persist.

**Validation:** 255 full-symbol /232 image-only methods, actual pinned parser/
wire paths, independent GNU/Clang assembly and guard-page width harnesses PASS
in existing VM job065.166 pins. Native31G and Linux SMP NOT RUN. This is a
hardware discrimination experiment, not a performance repair claim or firmware
emulator. No PS writes, extra cores, security changes or macOS modifications.

**Next:** M1 follows attempt31g instructions, publishes readiness, waits for
fresh human M5 start, performs one bounded controller run, and returns to
Macintosh HD. No unchanged retry. Use combined power/entry evidence to choose
the next original implementation; preserve all consumed evidence.


### 2026-10-21 · Accept M1 image-only 31G intake before fresh human start

M1 pulled **`449eb6e`**; **166 source pins**, existing boot021 and **232
image-only methods PASS**, no skips/fixes. Both documented offline commands
exit 0; additional retained-package intake verifies all 13 files. Clean client
`57a9339`; manifest `a06d3c20…1a4532`. Symbol mode `reviewed_layout_only`;
full-symbol checks explicitly **NOT RUN** on M1. Hardware operations 0,
restart_ready false (expected), no real 31G receipts; prior 31B–31F evidence
digests unchanged. Human reports both machines ready. Publish before fresh
human M5 lab start/90 s timer. Healthy M1 needs no routine restart or policy
recheck. **Native31G/PS observations/CPU1/Linux SMP NOT RUN/unverified; attempts
0.** Existing entry/client/macOS/settings unchanged. No PS writes, extra core,
retry/reconnect or Linux continuation. Evidence:
`native/boot/attempt31g-m1-offline-2026-10-21.md`.

Preserve partial PS samples and fixed read bounds; active encodings are not
CPU execution or reset proof. M5 owns interpretation after one session. No
automatic retry, power-control adjustment, extra-core or Linux continuation.


### 2026-10-21 · Consume 31G; retain power transition and absent entry as distinct evidence

**31G consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**, execution
`768c547` after handoff `449eb6e`. Live ADT/all 18 routing and both PS translation
checks PASS; **8/8 fixed 32-bit PS reads, four complete pairs, no errors**.
CPU0 actual stayed 15; CPU1 actual **0 before/after first start, 15 after second
and final**. Both desired fields 0 and decoded status booleans false throughout.
This is power-status evidence, **not CPU execution/reset proof**. RAM/UART,
EL2/VHE/all 16 code probes and body/hook/whole-text publication PASS. **66
mutation intents; both CPU1 starts attempted/acknowledged**. Recorder **95
complete samples / 475 reads, phase 0, no identity, error null**; reset/spin 95 samples
no_reset_record_seen. No callbacks/park; **Linux/native SMP NOT RUN**. Controller
5.188 s, supervisor 5.583 s, exits 1 / 1, no deadline/terminal error. Human confirmed
Macintosh HD +56.513 s, within 90 s. No retry/reconnect/rollback/further command.
Installed boot021/client/macOS/settings unchanged; only session RAM code/helper
changes. No routine restart or policy recheck. 166 pins/232 image-only methods
PASS; M1 full-symbol checks NOT RUN. M5 owns combined power/entry interpretation;
preserve all receipts. Evidence: `native/boot/attempt31g-2026-10-21-result.md`
and sanitized final JSON. Supersedes frozen pre-execution NOT RUN wording.

Preserve the decoded desired=0/actual=15 combination exactly; do not normalize
it or infer reset release. Final PS pair followed natural arrival expiry,
not an in-flight observation deadline. No additional target command or
automatic retry; M5 chooses the next separately reviewed implementation.


### 2026-10-21 · After 31G: resolve reset-format evidence before another run

**Decision:** Hold native 31H while M5 investigates the effective entry
contract. CPU1's power-state response is established; instruction execution
is not. A repeated start or speculative power write would not resolve this.

**New evidence:** the frozen RVBAR classifier collapses synthetic `base|1`
and `base|0x801` into the same vector-page report. The exact boot021 has
vectors at 0 and cold entry at 0x800; whether bit11 has address meaning on
t6050 remains UNKNOWN. Eight original offline tests pass. This corrects
inference precision, not a proven hardware configuration error.

**Consequence:** preserve consumed sources/pins and add unknown-field
classification to a future controller's existing preflight reads. First use
REA to investigate the correct raw boot path and qualify an independent
observation. No recorder relocation or RVBAR write follows from this finding.
No controller, new physical test or performance gain is claimed here. M1 holds;
see `native/boot/attempt31h-plan.md` and its new offline-only instructions.


### 2026-10-21 · Release31H after firmware-format and bounded-access review

**Decision:** Replace the offline hold with the reviewed31H campaign, subject
to independent M1 intake and a fresh human lab start. No startup fix is claimed.

**Evidence:** matching generic board firmware preserves bits41:11 in its writer,
but the reviewed caller aligns to4KiB. The inherited report discarded bit11.
PMGR/public m1n1 do not support a missing stop-clear. Public hypervisor code
physically forwards32-bit reads at CPU_IMPL+0x100; no t6050-specific semantic
reader was established. Existing live ADT binds both windows in the active
cluster. This supports a tightly bounded exploratory observation, not a proved
reset/PC interface.

**Implementation:** strict reset-format preflight plus eight opaque low-byte
observations alongside existing PS/entry evidence; guarded baseline and fixed
guard-free helper after starts, first-fault/deadline stop, partial persistence.
Same CPU1 start writes and vector recorder. A cold-hook redirect, new power/stop
write, extra core and automatic Linux continuation remain unsupported.

**Validation:** VM066 exit0,367 full-symbol/344 image-only test methods,
24 real pinned-client synthetic cases,186 source pins; macOS344 image-only PASS.
Journal-failure flags and outer/pair deadline reasons survive interruption;
overdue reads cannot trigger another diagnostic call. Native31H NOT RUN.

**Consequence:** M1 publishes readiness before the human restarts M5 into the
existing lab. One90-second session and immediate macOS return; no new transfer,
installation, policy check or routine helper restart. Outcome table drives the
next offline implementation. All Apple material stays private; only original
behavioral findings/code and sanitized evidence are published.


### 2026-10-21 · M1 accepts 31H intake within the documented image-only limits

**Decision:** Publish independent offline readiness before a fresh human start.
Both documented commands and retained-package intake exit 0; 186 pins and 344
methods PASS without skips or source repairs. Complete symbol checks remain
NOT RUN on M1; reviewed layout is not hardware validation. Existing 31B–31G
evidence is unchanged, and no real 31H receipt exists.

**Consequence:** One supervised 90-second-bounded session only after the human
confirms the fresh proxy session and timer. Same CPU1 starts and recorder,
strict classification of the existing two reset reads, and at most eight opaque
core-state reads. Access/semantics are unverified; values do not establish
execution/reset release. Immediately return to Macintosh HD on any outcome.
No retry, reconnect, extra core, new settings/write or Linux continuation.
Details: `native/boot/attempt31h-m1-offline-2026-10-21.md`.


### 2026-10-21 · Consume 31H at the reset-format gate; investigate offline

**Observed:** on execution `1910070` after handoff `c89faf7`, both existing
reset-mirror reads returned and passed immediate guard checks, mirrors equal.
Both firmware fields match image base, bit11 is clear, bits10:1 and47:42 are
zero; the upper field63:42 is nonzero (upper63:48 present). Strict gate refused
with `reset_format_requires_review` before mutation. No raw word is published.

**Decision:** Retain that refusal. Do not relax the gate, redirect the hook,
repeat reads or try a power/reset write. Exact entry/effective reset route and
the high-field meaning remain UNKNOWN. M5 traces exact firmware ownership and
access format offline before choosing any separately reviewed future campaign.

**Outcome:** 0 mutation intents/CPU1 starts, no PS/core-state reads, recorder,
callbacks or Linux SMP. Controller/supervisor exits1/1,2.045/2.457 s, no deadline;
human Macintosh HD return recorded +37.692 s. No further target command.
All prior evidence, installed boot021, client and settings retained. Details:
`native/boot/attempt31h-2026-10-21-result.md` and sanitized final JSON.


### 2026-10-21 · Release31I using the verified firmware readback predicate

**Decision:** Correct the unsupported zero-upper-readback requirement in a new
31I controller after independent REA/source review. Preserve consumed31H exactly.
Its native result had no mutations or CPU1 starts; it is not an additional CPU1
timeout. The matching firmware masks readback with0x3fffffff801 (bits41:11 and
bit0). A normalized zero-upper write does not require zero-upper readback.

**Evidence:** two retained REA bodies plus fresh bounded follow-up,233 words/932
bytes checked against original firmware/analysis ELF/Apple LLVM without mismatch.
Public pinned m1n1 independently ignores upper63:48 in legacy address matching.
Do not assign the upper field a meaning, infer an effective reset destination,
redirect the recorder, or add a power/reset/protection write.

**Implementation:** pure fixed-schema gate, all address/lock/low-field/full-mirror
and immediate guard-ack checks retained; only upper63:48-zero is removed. Explicit
frozen31G preflight through31H observer; all later31H behavior inherited. No caught
refusal followed by continuation, global patch, repeated census or added target
operation. Separate31I token/receipt/source closure and independent supervisor.

**Validation:** VM067 exit0;452 full-symbol/429 image-only methods and24 real
pinned-client scenarios PASS, macOS429 PASS. Actual31H report regression,
65,536 synthetic upper patterns, exact successful/timeout transaction parity,
fault stops and source-closure tests PASS.202 new pins;186 old pins unchanged.

**Consequence:** M1 publishes readiness before one fresh human-started90-second
lab session; same image/package, immediate Macintosh HD return on every outcome.
Collect power, opaque core-state and entry evidence together. No automatic retry,
extra core or Linux continuation. Native31I,CPU1/Linux SMP and performance gain
remain unverified. Outcome table and handoff: `research/native31i-readback.md`
and `tools/m1n1-client/attempt31i-instructions.md`.


### 2026-10-21 · M1 accepts separately pinned31I after independent offline intake

**Decision:** Publish independent31I readiness, then await a fresh human start.
202 source pins,429 image-only methods, both documented commands and retained
13-file package PASS, no source fixes/skips. Full-symbol checks NOT RUN on M1;
M5's firmware/VM validation remains separate evidence. All186 frozen31H pins
and prior31B–31H receipt digests unchanged; real31I receipts absent.

**Scope:** Only the unsupported upper63:48-zero readback assumption is removed;
full mirror/address/lock/low-field/immediate guard checks stay. Upper-field
meaning remains UNKNOWN. Same starts/recorder/bounded observations and conditional
callbacks/park; no added target operation, extra core or Linux continuation.
One90-second supervised session and immediate Macintosh HD return on every
outcome. No routine M1 restart/policy check or retry. Details:
`native/boot/attempt31i-m1-offline-2026-10-21.md`.


### 2026-10-21 · Consume31I after connection failure; investigate parser offline

**Observed:** one authorized31I session, execution `ca8d7ac`, returned STOP /
connect / InvalidFileException, exits1/1,0.099/0.526s, no supervisor deadline.
Preflight was not reached and no CPU1 measurement exists. Missing mutation/
start counters are not a measured zero. Human confirmed Macintosh HD +35.607s.
No retry/reconnect or post-outcome target command; private two-record journal
and minimal final JSON retained. Linux/native SMP NOT RUN.

**Offline finding:** source points to the USB discovery plist parser; synthetic
empty and non-plist stdout reproduce the class, valid empty plist parses.
All subprocesses mocked; zero real registry queries/USB opens/target requests.
Actual stdout/traceback was not retained, so no definitive cause or hardware
failure is claimed. Consumed sources and all202/186 pins remain frozen.

**Decision:** M5 reviews a separately pinned discovery/error-reporting remedy
before another fresh human-started session. No production patch, test bypass,
automatic retry, extra core, settings change or Linux continuation here.
Details: `native/boot/attempt31i-2026-10-21-result.md`.


### 2026-10-21 · Diagnose the helper boundary before spending another native boot

**Decision:** Keep31I and its202 pins consumed/frozen. Release a standalone,
read-only31J host diagnostic first; no native31J controller or reboot readiness.
Its one fixed cached-registry query performs no serial open or target request.
M1 runs it with M5 still in Macintosh HD, then publishes sanitized categories.

**Evidence:**31I stopped at connect/InvalidFileException before a completed
Controller/preflight result. Current M5 no-match query returns exit0/empty stdout,
which reproduces the exception; Apple's public ioreg source corroborates empty
output for no matched subtree. Actual failed M1 bytes were not retained, so
cause stays qualified. The old intake omitted discovery tests and its wrappers
mocked that boundary. More CPU/firmware changes would not address this gap.

**Next:** include discovery error-path tests and precise fixed connection-phase
reports in a separately pinned31J wrapper, preserving31I's target operations.
Verify helper parser health now; later verify the primary interface in the same
fresh lab session before consuming the native experiment. Parser health cannot
prove future enumeration. Do not skip malformed input, guess a callout, weaken
identity checks, or reconnect/retry after target execution. Target-free diagnostic
completion is never CPU1/native readiness. Native31J/CPU1/Linux SMP NOT RUN.
See `tools/m1n1-client/attempt31j-host-instructions.md`.


### 2026-10-21 · Record one M1 host-only check; keep native31J on hold

**Observed:** execution `aa3f668`,6 pins/19 synthetic methods PASS; one default
host diagnostic exit0, empty_stdout_unresolved, parse phase, query returned,
inventory not classified and primary not verified. Native_ready=false,
device_opens=0,target_requests=0. No candidate/interface count was produced.
This is diagnostic completion, not a successful plist parse or proxy readiness.

**Decision:** Preserve the exact distinction between empty stdout and a valid
empty registry. The empty-query condition now occurs on M1, but31I's original
input remains unknown. M5 reviews its separately pinned discovery/connection
wrapper before any future fresh lab session. No restart,31I rerun, retries,
serial opens, guessed path, settings change or native launch. All202 frozen31I
pins and prior31B–31I evidence unchanged. Native31J HOLD/NOT RUN; CPU1 remains
unverified and Linux SMP NOT RUN. Report and complete sanitized JSON:
`native/boot/attempt31j-host-m1-2026-10-21.md`.


### 2026-10-21 · Release 31J connection repair with unchanged CPU1 operations

**Decision:** fix the verified host workflow gap before spending another boot
on CPU speculation. M1's exact empty cached-query output is unclassified, not a
parsed zero-interface inventory. Keep frozen 31I and the host-only handoff intact.
New 31J waits only on empty/absent enumeration before any device opens, preserving
strict identity/path checks and rechecking source pins before native reservation.
It records discovery separately, makes one serial attempt, and never retries or
reconnects after that attempt. Detailed phase/attempt flags and partial journals
replace ambiguous generic connect errors; absent CPU counters remain absent.

**Scope:** exact 31I CPU sequence, same installed image and firmware-backed gate,
no new MMIO operation, core, reset vector or boot/security change. 60-second
connection/native bound inside an independent 65-second child-process deadline;
90-second human window unchanged. Each outcome immediately returns to Macintosh HD.

**Evidence:** independent review, VM068 guest exit 0, 602 full-symbol methods,
579 image-only methods on Linux and macOS, 24 real pinned-client scenarios,
226 source pins and unchanged I202/host6. A test-only Python 3.14 metadata mismatch
was corrected and the full job rerun successfully. Physical enumeration and CPU1
execution cannot be established offline. No new decompilation is needed to fix
this host boundary; existing REA findings are retained without alteration.

**Next:** M1 independently verifies the release and its retained launcher before
a fresh human M5 restart. Healthy M1 needs no reboot; no new image transfer.
Native 31J/CPU1/Linux SMP remain NOT RUN/unverified until that separate session.
See `tools/m1n1-client/attempt31j-instructions.md` and
`native/boot/attempt31j/validation.json`.


### 2026-10-21 · M1 accepts31J offline intake including the host boundary

**Decision:** Publish readiness after226 pins/579 image-only methods and both
documented offline commands PASS; no skips/repairs. Retained13-file package and
clean pinned client PASS. Full-symbol checks remain NOT RUN on M1; separate
M5 VM/full-symbol/wire evidence is not a native guarantee. Frozen31I202/host6
pins and prior31B–31I plus host-only31J evidence unchanged; no real discovery
or USB operation, all six live-use files absent.

**Consequence:** Await fresh human start and independent90s timer. One supervisor
handles bounded pre-open enumeration then one serial attempt and the unchanged
CPU1 campaign. Connection evidence is distinct from native consumption; either
blocks reentry. No additional checker/handshake, reconnect, extra core, new
hardware/boot/security write or Linux continuation. Immediate Macintosh HD
return on every outcome. Procedure/evidence:
`native/boot/attempt31j-m1-offline-2026-10-21.md`.


### 2026-10-21 · Consume31J; interpret combined power/state response offline

**Observed:** execution `3277ca1` after `ad9892e`, primary verified on the first
query, connection/source recheck/reset gate PASS, one serial attempt returned
and transport closed. Child native_attempt_consumed=true; parent reservation's
static consumed=false describes only its invocation. Both starts attempted/
acknowledged,66 mutation intents. CPU1 PS actual0→15 and opaque byte0→2 after
the second start; CPU0 stays15/2. All four PS/state pairs complete,8 reads each,
errors null. Recorder93 samples/465 reads stays phase0 without identity; no
reset record observed. STOP/cpu1_arrival_timeout, no callback or park.

**Decision:** This combined transition is not execution, reset release or PC
proof. Preserve opaque meaning and unknown effective route. M5 reviews effective
dispatch/first-store visibility before a separately reviewed new campaign; no
extra query, power/reset write, hook guess, automatic retry or Linux continuation.

**Return:** exits1/1,5.270/5.679s,no supervisor deadline; human usual Macintosh
HD +45.136s. No post-outcome target command/settings change. Linux/native SMP
NOT RUN; installed boot021/client intact; all frozen inputs/earlier evidence
unchanged. Report: `native/boot/attempt31j-2026-10-21-result.md`.

### 2026-10-21 · Investigate secondary dispatch before releasing 31K

**Decision:** accept 31J's successful connection and combined power/state
observations, preserve its consumed inputs, and keep the next physical attempt
unreleased until an offline-supported discriminator exists. The observations
confirm a response to the start sequence but not instruction execution. Review
finds no concrete observer bug; CPU0's record mapping is verified Device memory,
so generic reader cache invalidation is not an evidence-backed fix.

Trace matching firmware's raw-boot source-entry provenance/branch selection with
REA and independent byte validation, then audit the exact first-fetch/store
contract. If useful, design a separate pre-start CPU0 observer positive control
without calling the existing non-returning reset recorder. Do not equate that
control with CPU1 visibility. Batch justified discriminators in one later session.
No new start bit, stop-clear, cold-entry redirect, longer timeout or extra core
is justified yet. After verified CPU1 entry, test two-core Linux coherence,
timers/IPIs, frequency/memory and renderer/input latency together, then expand
through both Performance clusters and the Super cluster. Details:
`research/native31j-result-review.md`. No hardware/settings changes in this review.

### 2026-10-21 · Release 31K as an entry discriminator, not a guessed reset fix

**Decision:** preserve consumed31J, use fresh REA findings to narrow the entry
source question, and instrument the known natural cold entry without selecting
it as the reset destination. A separate returning CPU0 Device-memory control
runs first. Cold evidence records progress/identity/EL and ends in an externally
bounded terminal spin, never the primary stack/relocation/BSS path. No reset,
security, clock, core-mask or additional-core change is justified by static REA.

**Evidence:** six fresh isolated REA queries;3,597 LLVM-checked words with no
byte mismatches. One out-of-bound pcode dossier and two incomplete producer
analyses are explicitly limited. Exact-image/symbol/reference audit and original
instruction fault model, independent code review, VM069739 full-symbol/716
image-only methods,105 actual-client scenarios, both assembly checks and macOS
716 methods PASS. The first VM run found a BootArgs integer-subclass mismatch;
normalization now preserves the stored numeric value, excludes bool/lookalikes
and keeps observed words strict. Complete VM rerun PASS;254 source pins.

**Consequences:** M1 independently verifies the published instructions, then
one human-started90s lab session runs both observation channels and bounded
conditional callbacks. Any result immediately returns to Macintosh HD. No
installed image transfer, routine M1 reboot, repeated policy check or automatic
retry. A positive CPU0 control does not prove CPU1 visibility; a negative pair
does not prove another path. CPU1/Linux SMP/performance parity remain unverified.
Next engineering depends on the measured prefix, not another guessed write.
See `tools/m1n1-client/attempt31k-instructions.md` and
`native/boot/attempt31k/validation.json`.


### 2026-10-22 · M1 accepts31K image-only intake before fresh human start

**Decision:** Publish independent readiness:254 pins/716 methods, both documented
commands and retained13-file package PASS, no skips/repairs. Full-symbol checks
NOT RUN on M1; M5's739-method VM,105 wire scenarios and independent assembly
remain separate evidence. Frozen J226/I202/host6 pins and prior receipts unchanged.
No real discovery, serial or target operation; all six31K live-use files absent.

**Scope:** One supervised campaign after fresh human start/90s timer. Returning
CPU0 Device-scratch control must pass and restore normally before cold hook
publication/startup. Natural cold-tripwire prefix/error stops without cold-path
continuation, reset redirect or additional core. Positive CPU0 control does not
prove CPU1 visibility; phase3 does not prove loop residence/architectural park;
negative markers do not exclude either path. No fault cleanup/reconnect/retry,
installed boot/settings change or Linux continuation. Return immediately to
Macintosh HD on every outcome. Evidence:
`native/boot/attempt31k-m1-offline-2026-10-22.md`.


### 2026-10-22 · Consume31K; retain positive control and negative entry prefixes

**Observed:** on `db9a79d` after `7043b17`, connection/reset/probes/publication
PASS. Returning CPU0 control24 reads/2 acknowledged stores,marker/canaries/
known-zero restoration verified in14.136ms. Cold183 samples/732 reads and vector
91 samples/455 reads stayed phase0,identity not committed,errors null. Both
CPU1 starts attempted/acknowledged,95 mutation intents; three PS/state pairs
complete,CPU1 actual0→15/opaque0→2 after second start,CPU0 steady15/2.

**Decision:** Respect `cpu1_arrival_observation_deadline`, distinct from natural
expiry; no final PS/state pair or trailing target read is authorized. Positive
CPU0 control narrows its own recording-path failure, not CPU1 visibility. No
marker cannot exclude either entry path,fault before first store or publication
failure. Effective entry/CPU1 execution remain UNKNOWN/unverified. M5 reviews
these prefixes before another separately reviewed campaign; no guessed redirect,
new power/reset operation,extra core,longer timeout or retry.

**Return:** exits1/1,5.439/6.035s,no supervisor deadline; human Macintosh HD
confirmed +64.898s. No post-outcome target command/settings change. No callbacks/
park/Linux SMP. Installed boot021/client and all earlier pins/evidence retained.
Report: `native/boot/attempt31k-2026-10-22-result.md` and sanitized final JSON.

### 2026-10-22 · Make31L an offline entry investigation before another physical run

**Decision:** retain consumed31K and hold a new physical campaign. CPU0's
positive reporting control is useful evidence, but the negative cold/vector
markers share unproved CPU1 execution-context and store-visibility premises.
The power/opaque-state response and observation deadline do not identify a
startup fix. Do not release another equivalent marker experiment solely to
collect the same ambiguity.

**Implemented and tested:** original exact-entry contract checker, high-address
and translation scenarios, malformed-report checks and a reproducible VM070
job. macOS24 full-symbol +24 image-only methods PASS; VM24 full-symbol methods
and both checker commands PASS. Independent review rejected320 single-bit
instruction-prefix mutants. No address truncation or first-store encoding bug
was found. Frozen254/J226/I202 inputs and native receipts remain unchanged.

**REA:** two fresh queries and320 instruction words/1,280 bytes checked against
original firmware, analysis wrapper and LLVM, with zero mismatches. Bounded
entry-producer/accessor findings and limits are in
`research/native31l-entry.md`; no Apple bytes or pseudocode are published.
Firmware image-address provenance does not override the existing live mirror
observation or independently establish the effective CPU1 PC.

**Consequences:** M1 can independently run the new offline checker and retain
its result. It must not restart, connect to the proxy or reuse an old runner.
A future physical release needs a justified new entry/fetch/store distinction
and separately reviewed operations. Blind cache cleaning, debug unlocking or
unqualified CoreSight reads are not fixes. No macOS/image/volume/security change
occurred. CPU1 execution, Linux SMP and performance parity remain unverified.
Handoff: `tools/m1n1-client/attempt31l-instructions.md`.

### 2026-10-22 · Release a bounded Normal-memory hypothesis test for31L

31L offline release is ready for M1 independent intake; **native31L NOT RUN**.
Nine successful fresh REA queries (one additional no-procedure refusal) and
3,968 independently checked instruction words clarified CPU0 firmware handoff,
VHE limits and cluster restoration; no new CPU1 reset/power write was justified.
Bare boot021 does not normally start secondaries before proxy.

Implemented original Normal-first prefixes before both existing Device records.
They reuse the owned16KiB helper allocation, validate CPU0 Normal mappings and
control, then retain the same two CPU1 starts. Any partial/committed Normal
publication stops; only committed expected identity proves CPU1 prefix execution.
No callbacks follow even a Device-only arrival. All-zero observations remain
ambiguous. No reset redirect, new MMIO, post-start cache maintenance, installed
image, macOS, volume or security change. The12 Performance/6 Super census remains.

**VM071 PASS:819 full-symbol methods,796 image-only methods,60 actual pinned-client
scenarios and10 independent assembler comparisons.** New macOS suites also pass.
Final regression fixed a source-closure mismatch and diagnostic-text handling.
281 source pins; frozen K254/J226/I202 and consumed receipts unchanged.
See `native/boot/attempt31l/validation.json` and the two new31L research documents.

M1: read `tools/m1n1-client/attempt31l-instructions.md`, perform independent intake
and publish readiness before the human's fresh existing-lab start. No routine
M1 restart or repeated security check. One supervised session, immediate return
to Macintosh HD on any outcome, no retry. CPU1/Linux SMP and performance parity
remain unverified; this is an entry diagnostic, not a desktop-speed fix.

**Decision rationale:** Unknown CPU1 context does not forbid a bounded test with
a useful positive outcome. The new record changes CPU0 observation attributes
and storage ownership, not merely the address of another Device marker. It can
reveal execution that the existing channels could not establish. A first Normal
fault can hide subsequent Device evidence, so another negative must not be
advertised as ruling out entry. Firmware cleanup and shared-cluster restoration
are not replayed because their CPU1 necessity/ownership was not established.
Separate research findings are in `research/native31l-first-fetch.md` and
`research/native31l-platform-prepare.md`; proprietary artifacts remain ignored.

### 2026-10-22 · Complete31L locally as an offline verification only

**Observed:** `e1cdf7a`,Python3.13.5,24 image/report test methods PASS with0
skips; both documented commands exit0,OFFLINE_ENTRY_CONTRACT_PASS in reviewed
layout mode. Full symbols NOT RUN on M1. 56 address/112 supplied translation
cases,42 nonidentity/MMU-off mismatches and8 compatible injected hypotheses;
canonical output agrees with released contract except explicit symbol fields.

**Decision:** Retain native31L HOLD/NOT RUN and UNKNOWN effective CPU1 entry;
no restart,proxy connection,hardware query or reuse of a consumed runner.
Frozen inputs and all consumed evidence remain identical. Results/status notes
saved locally; no commit/push requested in this handoff. This software check
does not qualify another physical operation or identify the startup cause.
Evidence: `native/boot/attempt31l-m1-offline-2026-10-22.md`.


### 2026-10-22 · Accept separate31L Normal-memory release after M1 intake

**Preservation:** save a recoverable local snapshot/Git stash of the earlier
uncommitted24-test offline review,fast-forward to `11cc2af`,and carry its status
sections/report forward. The old report is byte-identical; consumed native
receipts and earlier source closures were not changed. The prior no-push/native-
hold wording describes the earlier `e1cdf7a` analysis-only handoff,not this release.

**Decision:** Publish281-pin/796-method image-only intake PASS,both documented
commands and retained13-file package exit0,no skips/repairs. Full symbols NOT
RUN on M1; M5's VM819 methods/60 wire cases/10 assembly comparisons remain
separate evidence. No real discovery or target operation and no31L use receipt.

**Scope:** fresh human-started90s session only after publication. Same CPU1
starts; new owned Normal records/prefixes require CPU0 mapping/control and
pre-start freshness/publication. Every Normal positive/partial/error stops;
only committed expected identity proves this prefix executed. No post-positive
Device comparison,callbacks,extra core,MMIO/reset/settings change,post-start
cache maintenance or Linux continuation. Both-negative remains ambiguous.
Immediate Macintosh HD return on any outcome,no reconnect/retry. Evidence:
`native/boot/attempt31l-m1-intake-2026-10-22.md`.


### 2026-10-22 · Consume31L once; retain negative-channel uncertainty

**Observed:** one authorized31L session consumed on execution/readiness
`c7608c7`, release `11cc2af`: **STOP / cpu1_arrival / cpu1_arrival_timeout**.
Both CPU0 controls PASS (24 reads/2 acknowledged stores each, marker/canaries/
restoration verified); mapping, freshness, reset and publication gates PASS.
Normal vector/cold each **169 samples/507 reads, phase0, no record, identity
not_committed, error null**; total1014 Normal reads. Device vector84 samples/
420 reads and cold169 samples/676 reads also phase0/no committed identity.
**144 mutation intents; CPU1 starts2/2 acknowledged; requests_completed0.**
Four complete PS/state pairs,8 reads each, include final: CPU1 actual0,0,15,15
and opaque byte0,0,2,2; CPU0 remains15/2. Controller5.796s/supervisor6.432s,
exits1/1, no outer deadline or journal/finalization error. Human returned to
usual Macintosh HD at+38.799s, within90s; no retry or post-outcome target command.

**CPU1 prefix execution/entry and effective reset route remain unverified.**
Neither Normal nor Device marker committed identity. Positive CPU0 controls
are not CPU1 visibility proof; negative channels cannot exclude execution or
identify a cache/Device cause. No callbacks, verified park, Linux boot/SMP,
extra-core start or new reset/MMIO/settings operation. Original Full/lab
Permissive/Macintosh HD default remain last reported, not freshly checked.
Existing boot021/boot042/client57a9339,281 pins,frozen K254/J226/I202/host6,
all prior receipts and earlier31L offline evidence remain intact. M5 owns next
interpretation; no automatic retry. Evidence:
`native/boot/attempt31l-2026-10-22-result.md` and its sanitized final JSON.

**Decision:** Publish only reviewed sanitized final JSON and original notes.
Do not infer a CPU1 reset/fetch failure or replay a firmware sequence from these
negative observations. Preserve the consumed invocation and all prior receipts;
M5 reviews the evidence before any separate next proposal.

### 2026-10-22 · Qualify a paired observation before further startup changes

31L is consumed. Both CPU0 controls and the two CPU1 start acknowledgements
passed, but neither Normal nor Device records committed CPU1 identity. Power
state changes are not execution evidence. The audit found no wrong start mask,
entry branch or sampled-field offset.

31M addresses a concrete observation limitation: CPU0 can keep reading a cached
zero after a secondary store. It retains the exact CPU1 prefixes and two starts,
then pairs cached reads with bounded clean-and-invalidate and another read of
the same owned record. Cache maintenance is issued by CPU0 and may propagate
through shareable caches. CPU0 regime, geometry, live dispatch bindings, complete
owned granules and a separate maintenance control must pass before starts.
Any partial/positive/error stops; only a committed expected identity proves CPU1
prefix execution. A maintained positive does not establish cache causality, and
all-zero still cannot exclude execution. No callbacks are authorized.

Three fresh REA/Ghidra queries and 378 independently checked instruction words
separated peripheral reset handling and cluster error capture from application
CPU1 startup. They qualify no new MMIO operation. Original behavioral findings
are public; proprietary bytes and decompiler output remain ignored.

**Offline PASS:** VM072 completed 893 full-symbol methods, 870 image-only methods,
46 actual pinned-client synthetic scenarios and one independent GNU assembly
comparison of the original CTR leaf. New host suites also pass. Source closure:
306 files, `b89a052048cb6af45cf5065a96983df0c6c3012c5d2ec705212310679ac3da97`.
Frozen H/I/J/host/K/L closures and all consumed receipts are unchanged. See
`native/boot/attempt31m/validation.json` for corrections, setup history and limits.

**M1 next:** follow `tools/m1n1-client/attempt31m-instructions.md`, run independent
offline intake and publish readiness before a fresh human-started lab session.
Reuse installed boot021 and retained boot042; no new image transfer or M1 reboot.
One supervised session, immediate Macintosh HD return on any outcome, no retry.
Native31M, CPU1 execution and Linux SMP remain unverified. macOS, volumes,
installed boot images and security/default settings are unchanged this turn;
no repeated policy check is requested.

The target topology remains 12 Performance and 6 Super cores. This attempt tests
CPU1 in CPU0's active Performance cluster. Stable secondary execution, another
cluster, all-core timer/IPI/coherency tests, and measured scheduling/frequency/
energy performance remain subsequent gates; online core count alone is not parity.

**Decision rationale:** A positive CPU0 self-test cannot establish visibility of
CPU1's stores before coherency is known. Paired cached/maintained observation
adds a distinct discriminator without guessing a firmware register or changing
CPU1's prefix. A negative result remains ambiguous and must not trigger an
automatic variant/retry. The next review should revisit reset-entry ownership,
private-cache visibility and the upstream power-emulation findings rather than
add another equivalent marker. No firmware sequence or proprietary code is copied.


### 2026-10-22 · Accept independent31M intake before fresh human start

M1 independently verified release **`24aa8eb`**: **306 pins / 870 image-only
methods PASS**, no skips/repairs; both documented commands and retained13-file
package verification exit0. Mode reviewed_layout_only, Python3.13.5; **M1 full
symbols NOT RUN** (not supplied). Clean client57a9339 and boot021 unchanged.
Manifest `b89a0520…ac3da97`; frozen L281/K254/J226/I202/H186/host6 and all prior
receipts/offline evidence unchanged. **0 discovery/USB/target operations;
six31M live-use files absent; native31M/Linux SMP NOT RUN, invocations0.**

Reviewed cache geometry/ownership, live feature/dispatch binding, separate CPU0
maintenance control and paired stop semantics. Maintenance is CPU0-issued but
may affect shareable caches beyond CPU0. Only an all-zero cached triad permits
fixed owned-record CIVAC and a maintained triad; partial/positive/error stops.
Committed expected identity proves prefix execution, not cache causality or
reset provenance. All-negative remains inconclusive. Same CPU1 prefixes/two
starts; no callbacks, extra core, new MMIO/reset write or Linux continuation.
No code-level blocker found for the bounded diagnostic; native qualification
remains unknown. Publish readiness then await fresh human start/90s timer.
No routine M1 restart/policy check or settings change. Evidence:
`native/boot/attempt31m-m1-offline-2026-10-22.md`.

**Decision:** Preserve every consumed receipt and keep native31M unrun until
the post-publication human start. The existing90s return bound and immediate
Macintosh HD return on any result apply; no automatic retry follows.


### 2026-10-22 · Consume31M once; preserve paired-negative uncertainty

**Observed:** one authorized31M native session consumed on readiness/execution
`f874095`, release `24aa8eb`: **STOP / cpu1_arrival / cpu1_arrival_timeout**.
CPU0 EL2/VHE cache layout qualified: DMinLine64/CWG64,128-byte owned spans.
Device/Normal/maintenance controls PASS, including maintenance48 reads,2 stores
and2 maintenance acknowledgments with marker/canaries/restoration verified.
Both paired channels: **128 samples/768 reads/128 maintenance acknowledgments,
phase0, no record/committed identity, error null**. All258 maintenance requests
acknowledged (2 control+256 paired); no CPU0 post-start record store. Device
vector64 samples/320 reads and cold129/516 also phase0/not_committed, errors null.
**413 mutation intents; CPU1 starts2/2 acknowledged; callbacks planned/completed0.**
Four PS/state pairs complete,8 reads each, including final: CPU1 actual0,0,15,15
and opaque byte0,0,2,2; CPU0 unchanged15/2. Controller5.835s/supervisor6.581s,
exits1/1, no outer deadline or journal/finalization error. Usual Macintosh HD
return confirmed+39.504s, within90s; no retry/post-outcome target operation.

CPU1 execution/effective entry remain unverified. Cached/maintained negatives
cannot exclude execution or identify cache causality; CPU0 controls do not prove
CPU1 visibility. **Linux boot/native SMP NOT RUN**; no extra core, new MMIO/reset
operation or settings change. boot021/boot042/client57a9339,306 pins,frozen
L281/K254/J226/I202/H186/host6 and all prior receipts/evidence intact. Original
Full/lab Permissive/Macintosh HD default remain last reported, not rechecked.
M5 interprets before any separate next proposal; no automatic follow-up. Evidence:
`native/boot/attempt31m-2026-10-22-result.md` and sanitized final JSON.

**Decision:** Retain every consumed receipt and publish only original notes and
reviewed sanitized final JSON. Neither successful CPU0 controls nor the bounded
paired-negative result qualify another native operation or a firmware replay.
M5 reviews the evidence before any new proposal.


### 2026-10-22 · Release 31N as a local two-store startup experiment

31M's controls passed but no CPU1 entry record committed identity. The power
transition and two acknowledged starts are not execution evidence. GitHub source
comparisons found a reported T8142 all-core result with a different reset layout;
its relay is not applicable to this raw image, and our CPU1 code already uses PoC
publication. Matching-firmware REA completed five queries (one earlier refusal
retained), with 598 independently checked firmware/driver words and zero mismatches.
No new reset register or firmware replay is justified by those findings.

31N removes a concrete instrumentation difference: the unchanged 31M synthetic
path has 127 interface calls and 33 journal callbacks between its startup stores.
These are call counts, not measured native delay. An original 44-byte CPU0 routine
issues the same 32-bit value 2 to the same two addresses in order, without host work
between them. It leaves interrupts unchanged and is not atomic. There is no
between-store abort or sample. Three actual power/state phases replace four;
uncertain completion preserves zero/one/two possible stores and stops without retry.
CPU1 prefixes, paired observers, exact boot021 and client 57a9339 remain unchanged.

**Offline PASS:** VM073 completed 955 full-symbol methods,
932 image-only methods, 51 real pinned-client synthetic scenarios and an independent
GNU assembly match. The real-client test caught and fixed rejection of valid
integer subclasses before release. Source closure: 330 files,
`00dea9b06831a0e3d57fff4d2f92103ea469c887779ae5bce661bf0e0523e70a`. Frozen M306/L281/K254/J226/I202/H186/host6,
all previous receipts and input images remain unchanged. Detailed results and
limits: `native/boot/attempt31n/validation.json`.

**M1 next:** read `tools/m1n1-client/attempt31n-instructions.md`, perform independent
intake and publish readiness before the human starts the existing lab. No new
image transfer or routine M1 restart. One supervised session, immediate Macintosh
HD return on any result, no retry, callback or Linux continuation. Native 31N,
CPU1 execution and Linux SMP remain unverified. macOS, installed boot images,
volumes, security and default-boot settings are unchanged; no repeat policy check.

The target remains 12 Performance and 6 Super cores. CPU1 shares CPU0's active
Performance cluster. After actual entry: bounded rendezvous, coherency/timer/IPI
checks, other Performance cluster and Super cluster, then all-core scheduling,
frequency and measured energy/performance. Online count alone is not parity.

**Decision:** Test the instrumentation-gap hypothesis using only the already
reviewed two CPU1 stores. The pair cannot provide an intermediate abort; this
explicit tradeoff is documented. Do not transplant unrelated reset relays or
replay conditional firmware programs. Preserve all consumed attempts. A positive
expected identity qualifies later rendezvous research, not an automatic all-core
boot; a negative closes this variant and returns investigation to effective
reset selection/retained state with independently established prerequisites.


### 2026-10-22 · Accept independent31N intake before fresh human start

M1 independently verified release **`adc9542`**: **330 pins / 932 image-only
methods PASS**, no skips/repairs; both documented commands and retained13-file
package check exit0. reviewed_layout_only, Python3.13.5; **M1 full symbols NOT RUN**,
not supplied. Manifest `00dea9b0…523e70a`; clean client57a9339, boot021 unchanged.
Frozen M306/L281/K254/J226/I202/H186/host6 and all consumed receipts/offline
evidence unchanged. **0 discovery/USB/target operations; six31N live-use files
absent; native31N/Linux SMP NOT RUN, invocations0; CPU1 execution unverified.**

Reviewed fixed44-byte pair, explicit owned-line initialization, permission/
publication/freshness gates, completion uncertainty and three-phase adapter.
Same two32-bit stores/value/order, now one CPU0 call; no host work or abort
opportunity between stores, interrupts unchanged, not atomic. Only token plus
clean diagnostics confirms both; uncertain completion remains0/1/2 possible
stores without follow-up query/retry. No fabricated after-first snapshot.
CPU1 prefixes/paired observers unchanged; partial/positive/error stops; no
callbacks, extra core, new MMIO/reset address or Linux continuation. No code-level
blocker found for the bounded hypothesis test. Publish readiness then await
fresh human start/90s timer. No routine M1 restart/policy/settings change.
Evidence: `native/boot/attempt31n-m1-offline-2026-10-22.md`.

**Decision:** Preserve all consumed evidence. A single post-publication human
start and independent90s timer precede native dispatch; no automatic retry,
cleanup RPC or Linux continuation follows any outcome.


### 2026-10-22 · Consume31N once; pair completion is not CPU1 execution

**Observed:** one native31N session consumed on readiness/execution `a4b7840`,
release `adc9542`: **STOP / cpu1_arrival / cpu1_arrival_timeout**, exits1/1.
Single local pair: durable intent, dispatch, reply/token and diagnostics all
true; **START_PAIR_COMPLETION_CONFIRMED, acknowledged2, possible stores[2]**.
No individually observed store attempts, atomicity or hardware timing claim.
Pair permissions/publication/owned-line initialization PASS; all CPU0 controls
and cache qualification DMinLine64/CWG64 PASS. Paired vector/cold each **126
samples/756 reads/126 maintenance acknowledgments, phase0/not_committed,
errors null**; all254 maintenance requests acknowledged. Device vector64/320,
cold128/512 also phase0/not_committed; separate arrival_samples63 retained.
Three actual PS/state pairs,6 reads each: before_start, after_second_start,
final; **after_first_start explicitly omitted**, not zeros. CPU1 actual0,15,15
and opaque byte0,2,2; CPU0 steady15/2. **412 mutation intents; callbacks0/0**.
Controller6.013s/supervisor6.685s, no outer deadline/journal/finalization error.
Human returned to usual Macintosh HD+41.286s, within90s; no retry or extra command.

CPU1 execution/effective entry remain unverified. Pair completion, power changes
and CPU0 controls do not prove CPU1 fetch; negative cached/maintained records
cannot exclude execution or establish cache cause. **Linux boot/native SMP NOT
RUN**. All330/frozen M306/L281/K254/J226/I202/H186/host6 pins, prior receipts,
boot021/boot042/client57a9339 unchanged. No new MMIO/reset address, firmware replay,
extra core or settings change. Original Full/lab Permissive/Macintosh HD default
remain last reported, not rechecked. M5 interprets before a separate proposal;
no automatic follow-up. Evidence: `native/boot/attempt31n-2026-10-22-result.md`
and sanitized final JSON.

**Decision:** Retain all consumed receipts and publish only reviewed sanitized
final JSON and original notes. A negative local-pair variant does not authorize
firmware replay, another equivalent recorder or an automatic physical attempt.
M5 owns the evidence-backed next proposal.


### 2026-10-22 · Release 31O offline tools; require new evidence before another boot

**Decision:** keep native 31O HOLD. The user authorized investigation, original
implementation and publication after the latest result, while keeping macOS
intact. The completed 31N local pair did not produce CPU1 identity. Equivalent
marker changes or another repetition would not distinguish the remaining causes.

31N completed both startup stores in one CPU0 call, but every CPU1 entry channel
remained negative. CPU1 execution is **UNVERIFIED**; the tested host-gap change
did not resolve startup. There is no demonstrated new hardware fix in this release.

Fresh primary-source research found Gravity Linux's explicit M5 Pro/Max
secondary-start limitation and independent T6050 failures. This strengthens the
firmware-prerequisite investigation, not a claim that our cause is proven or
unfixable. Matching-firmware REA completed five bounded queries (one initial
refusal retained); 706 independently checked instruction words had zero
mismatches. Per-core restore captures are conditional, so blind firmware replay
is not justified. See `research/native31o-upstream.md` and
`research/native31o-firmware.md`.

Implemented original report-consistency and RCfg structural decoders plus an
offline-only M1 runner. **63 methods pass on macOS and in VM074**; full host/VM
outputs are identical. The private matching payload parses as 22,855 commands /
417 names; this is structure validation, not firmware emulation. All **348 pins**
and frozen N330/M306/L281/K254/J226/I202/H186/host6 pass. Exact boot021 and previous
receipts remain unchanged. Validation: `native/boot/attempt31o/validation.json`.

**M1 next:** follow `tools/m1n1-client/attempt31o-instructions.md`, publish an
independent offline review and wait. **No restart: native 31O HOLD / NOT RUN.**
No policy check, target operation, installation or macOS change occurred here.
Next work: distinguish raw-image firmware preparation offline; develop the
separate G17C GPU build/audit track to address rendering latency. Exact priorities
and limits: `research/native31o-next-work.md`. All-core execution and performance/
energy parity remain unverified.

The source manifest is
`e95055bc87a7b395fdf9a2ce89937cc0007b2ed0e8e2acf729789de0efe80f39`.
The offline runner has no live option, m1n1 import, USB discovery or target
operation. It distinguishes structural validity, report consistency, possible
positive metadata requiring record review, and actual execution evidence.
Its pass is deliberately not a readiness grant. M1 may publish its independent
offline result; no consumed runner may be reused.

The next CPU deliverable must relate raw-image/kernel-collection initialization,
reset setup and active firmware branch conditions to a specific distinguishing
observation. A post-power mirror comparison or bounded local trace can only be
part of a justified future experiment; neither alone proves CPU1's PC. No OS
update, alternate installation, firmware replay or blind debug probe is supported
by the evidence. GPU work uses exact G17C requirements and starts with offline
build/serialization checks; public M4/base-M5 results are not native qualification
for this machine. These are engineering directions, not promised fixes.


### 2026-10-22 · Publish independent31O offline review without native readiness

**Independent M1 review on `220d8c7`: OFFLINE_REVIEW_PASS_NATIVE_HOLD.**
**348 pins / 63 methods PASS**, no skips/repairs; documented command exit0,
Python3.13.5, elapsed2.127s. Exact-image entry/Normal-prefix audits PASS in
reviewed_layout_only mode. **Full symbols and actual private firmware parsing
NOT RUN on M1**, inputs not supplied; synthetic decoder tests passed. M5's
matching-payload/VM/REA results remain separate evidence, not reproduced here.

Consumed31M and31N both classify NATURAL_TIMEOUT_WITHOUT_VISIBLE_ENTRY, matching
the released canonical hashes; CPU1 UNVERIFIED, first fetch/firmware cause
UNKNOWN. Classifier checks supplied report consistency, not raw authenticity or
hardware execution; positive metadata requires committed-record review. RCfg
parser checks structure only, without nesting/condition/command interpretation.
No code-level blocker found for this offline scope. No boot readiness grant.

Frozen N330/M306/L281/K254/J226/I202/H186/host6, retained13-file package, clean
client57a9339 and all old receipts/offline evidence verified unchanged. No31O
native use file. **New discovery/device opens/target requests/native invocations0;
neither device restarted. Native31O HOLD / NOT RUN; Linux SMP NOT RUN.**
No install, transfer, live/version/policy check, VM/REA run or settings change.
Original Full/lab Permissive/Macintosh HD default remain last reported, not
freshly verified. M5 owns prerequisite investigation/offline GPU work; no physical
follow-up or consumed-runner reuse. Evidence:
`native/boot/attempt31o-m1-offline-2026-10-22.md` and reviewed metadata JSON.

**Decision:** Honor the explicit no-restart/offline-only handoff. A consistency
or structural pass neither proves CPU1 execution nor authorizes a hardware
operation. Preserve every consumed receipt and await a separately qualified
proposal; do not download optional proprietary inputs to fill a status field.

### 2026-10-22 · Release31P offline CPU/GPU work; preserve native HOLD

**Decision:** publish the original GPU descriptor codec, isolated public compiler
build, CPU behavioral findings and offline M1 intake. The user authorized finishing
tests and pushing updates while requiring a meaningful question before another
boot. This checkpoint does not create a native controller or a restart request.

**Evidence:** six completed REA queries and1,955 independently checked instruction
words distinguish image metadata/object preparation from hardware core release.
The actual raw-boot branch and missingCPU1 prerequisite remain unknown. C/Python
code preserves all64 address bits in the two GPU firmware-controller descriptor
sets, validates machine/resources and keeps unknown address domains opaque.
379 source pins,122 unique Python methods and12 C groups pass on host/VM; Linux
ASan/UBSan pass. Host/full, host/curated and VM review JSON match byte-for-byte.
Public Mesa foundation tests:396 pass; kernel object is explicitly skipped.

**Corrections retained openly:**31P adds an unchanged entry-check script omitted
from31O's closure; the minimal VM failed until that dependency was pinned. Older
frozen sources/receipts are untouched. The previous31O network:false field was
inaccurate because its wrapper inherited NAT; no packet capture proves absence
of traffic.31P records that qualification and verifies explicit no-network/only-lo
for final REA/build/integration jobs. Private Apple material remains separate from
public source builds and excluded from publication. See environment note.

**Consequence:** M1 reviews `tools/m1n1-client/attempt31p-instructions.md`, publishes
offline results and waits. Native31P HOLD / NOT RUN; no routine restart or policy
check. NextCPU work establishes actual raw-image metadata provenance and its
connection to preparation conditions. NextGPU work qualifies G17C address
translation, firmware role/ABI, UAT and queue contracts before writing their
original Linux implementation. All-core operation, native GPU rendering and
macOS-class performance/energy remain unverified. No firmware replay, generation
alias or equivalent marker-only retry follows from these tests.

Validation: `native/boot/attempt31p/validation.json`; source manifest
`5d022acf0f8002ca2d73c2ddb98ab2dadc4c753847d2e4073c7e32a6ba0bf84c`.
M1's prior31O review `1ac4f62` is merged before this publication. Existing native
packages and all frozen closures are unchanged. macOS remains intact.


### 2026-10-22 · Publish independent31P review without native readiness

**Independent M1 review on `311473c`: OFFLINE_PASS_NATIVE_HOLD.**
**379 pins /122 Python methods /12 portable C groups PASS**, no skips/repairs,
command exit0 in4.064s. M1 Python3.13.5/Apple clang17.0.0; C11/O2 strict-warning
build and exact success token pass, temporary codec output removed. Review JSON
is byte-identical to the released host/curated/VM output (`ec98fa7d…308250`).
Retained ADT contract STRUCTURAL_PASS:9 contract nodes,2 roles,4 descriptors;
41-bit first-address fields preserved,3 cross-role IOVA overlaps retained.
Address domain UNQUALIFIED; UAT/firmware ABI UNKNOWN; native GPU enablement HOLD.

Prior31O63 methods plus new59 pass. Portable C is distinct from M5's Linux
ASan/UBSan evidence. **Upstream Mesa396 gtests/kernel build, Linux sanitizers,
REA/private firmware parsing/full symbols NOT RUN on M1.** The prior31O missing
entry-check dependency is pinned by31P; older frozen notes/receipts stay intact.
Earlier M5 VM31O network:false is qualified by the explicit NAT correction;
M1 did not run a VM. No code-level blocker found for this offline scope.

All frozen O348/N330/M306/L281/K254/J226/I202/H186/host6, retained13-file package,
clean client57a9339 and prior receipts/offline evidence unchanged. No31P native
use file. **New discovery/device opens/target requests/native invocations0;
neither Mac restarted. Native31P HOLD / NOT RUN; Linux SMP/GPU acceleration NOT
RUN; CPU1 UNVERIFIED.** No install, transfer, live/policy check or settings change.
M5 owns CPU prerequisite and G17C address-domain/ABI/UAT/queue work; no boot
readiness or automatic follow-up. Evidence:
`native/boot/attempt31p-m1-offline-2026-10-22.md` and reviewed metadata JSON.

**Decision:** Keep both devices out of live testing. Structural descriptors,
compiler builds and software tests do not qualify CPU1 or G17C operation. Retain
the closure/network corrections explicitly, preserve all consumed evidence, and
wait for a separately justified physical handoff.


### 2026-10-23 · Publish31Q software progress; keep native CPU/GPU HOLD

**Decision:** publish the original GPU mapping planner/format codec and bounded
CPU/GPU findings after host and isolated Linux checks. Incorporate M1's31P review
`5058916`; do not prepare a physical test without a meaningful new discriminator.

**Evidence:** five completed REA queries on each track;2,701 CPU and489 GPU
instruction words independently checked with zero mismatches. Current raw
metadata semantics narrow the likely firmware path but cannot prove historical
descriptor values. Fallback range preparation is not CPU1 fetch. GPU NULL-payload
success, Release label and GPTBAT width do not supply ownership, ABI or a page
table layout. Three whole-function decompiler refusals remain explicit; bounded
instruction evidence does not retroactively make the dossiers fully accepted.

**Implementation:** original portable mapping validation preserves64-bit values,
operation ordering and kernel reservations; typed page/base conversion avoids
implicit address-domain substitution. No Apple code is published.402 pins,
167 Python methods and39 portable C groups pass host/VM;27 new C groups pass
Linux ASan/UBSan. Three review outputs match byte-for-byte. VM checks onlylo and
uses read-only curated inputs. Historical frozen receipts are unchanged.

**Consequence:** M1 independently reviews offline, publishes and waits. No restart,
native queue submission, firmware replay, policy change or installed-image edit.
Next static work traces raw-handoff startup prerequisites and G17C boot/MMU/shared
data consumers before an original native implementation. CPU1, all-core operation,
GPU acceleration and performance/energy parity remain unverified.

Validation: `native/boot/attempt31q/validation.json`.


### 2026-10-23 · Publish independent31Q review; retain native HOLD

**Independent M1 review on `1cfe016`: OFFLINE_PASS_NATIVE_HOLD.**
**402 pins /167 Python methods /39 portable C groups PASS**, no skips/repairs,
command exit0 in5.390s. M1 Python3.13.5/Apple clang17.0.0; strict C11/O2 builds
pass and compiler temporaries removed. Prior122 Python/12 C plus new45 Python/
27 C pass. Review output is byte-identical to released host/curated/VM output
(`a286ec69…28e58c`). Linux sanitizers remain NOT RUN on M1, separate from M5.

Planner preserves64-bit user GPU VA/object bounds, reservations, flags and ordered
operations; output is locally transactional, not a kernel ioctl guarantee.
Separately typed GPTBAT conversion checks32-bit page numbers/16KiB units/aligned
46-bit format without qualifying any address domain or hardware table. CPU1
UNVERIFIED; descriptor CPU domain UNQUALIFIED, G17C UAT/firmware ABI UNKNOWN.
No code-level blocker found for the documented offline APIs. Historical raw
metadata remains inferred; three GPU whole-function gate refusals remain intact.
Full symbols/private parsing/REA/upstream builds NOT RUN on M1; no VM run.

Frozen P379/O348/N330/M306/L281/K254/J226/I202/H186/host6, retained13-file package,
clean client57a9339 and prior receipts/offline evidence unchanged. No31Q native
use file. **New discovery/device opens/target requests/native invocations0;
neither Mac restarted. Native31Q HOLD / NOT RUN; GPU acceleration/Linux SMP NOT
RUN.** No install, transfer, live/policy check or settings change. M5 owns the
next bounded CPU prerequisite/G17C handoff investigation; no boot readiness or
automatic follow-up. Evidence: `native/boot/attempt31q-m1-offline-2026-10-23.md`
and reviewed metadata JSON.

**Decision:** Keep the explicit no-restart/no-native scope. Portable planning
and format validation do not establish CPU1 fetch, GPU ownership or G17C runtime.
Preserve every consumed receipt and wait for a separately qualified proposal.


### 2026-10-23 · Publish31R attachment code and corrected CPU trace; native HOLD

**Decision:** accept M1's31Q review `bc4d46c`; publish bounded CPU/GPU findings,
original lifecycle code and the primary-source project comparison after offline
validation. Do not issue another boot test without a new distinguishing condition.

**Evidence:** seven completed REA queries;853 CPU and1,233 GPU words independently
match.156 CPU words are new beyond31Q; the overlap is not counted as fresh work.
Range-service ownership remains unresolved, and the following descriptor count
is not CPU topology. GPU whole-function rejection remains explicit. Firmware
preload, no-copy response, subscriptions and initialized attachment are distinct.

**Implementation:** original provider epochs, ingestion sequences and endpoint
instance tokens prevent stale record application within documented caller duties;
replacement/rejection/termination invalidate acceptance. Callback arrival before
registration completion is supported. Supplied evidence is not authenticated and
native readiness is never promoted.420 pins/176 Python methods/60 C groups pass
host/curated-host/Linux; new21 C groups pass sanitizers. Older closures are intact.

**Reuse:** newer public UAT/Mesa code supplies concrete comparisons, but source
admission and UAPI semantics exclude simple G17C substitution. Related projects
already offer Arch/Hyprland, Omarchy and macOS-parity research; this project's
specific machine and reproducible results define its contribution. Member-only
community content stays out of public artifacts.

**Consequence:** M1 independently reviews offline and publishes. macOS, volumes,
boot policy and native images remain unchanged; no reboot/physical operation or
performance claim. Next resolve CPU service ownership and G17C role/address/
shared-data contracts. `native/boot/attempt31r/validation.json` records outcomes.


### 2026-10-23 · Publish independent31R review; preserve native HOLD

**Independent M1 review on `e36db12`: OFFLINE_PASS_NATIVE_HOLD.**
**420 pins /176 Python methods /60 portable C groups PASS**, no skips/repairs;
command exit0 in5.944s with Python3.13.5/Apple clang17.0.0. Prior167 Python/39 C
plus new9 Python/21 C pass. Review output matches released host/curated/VM bytes
(`947b892e…075e5d`). Compiler temporaries removed; Linux sanitizers NOT RUN on M1.

Lifecycle review found no blocker in its offline contract: explicit acceptance,
replacement/invalidation, provider epochs and old-instance callbacks are handled;
caller serialization, non-recycled tokens and rejection of stale MATCH remain
required. Native readiness always false. No native adapter or hardware operation.
CPU error-reporter/accessor corrections narrow the search but do not establish
range-service ownership or CPU1 fetch. GPU whole-function refusal remains intact;
role/address domains UNQUALIFIED, firmware ABI/G17C UAT UNKNOWN. REA/private
parsing/full symbols/upstream builds/external refetch/VM NOT RUN on M1.

Frozen Q402/P379/O348/N330/M306/L281/K254/J226/I202/H186/host6, retained13-file
package, clean client57a9339 and348 prior intake evidence files verified unchanged.
No31R native-use file; discovery/device opens/target requests/native invocations0.
**Neither Mac restarted. Native31R HOLD / NOT RUN; GPU acceleration/Linux SMP
NOT RUN; CPU1 UNVERIFIED.** No transfer, install, live/policy check or settings
change. M5 owns the next bounded CPU service/G17C handoff investigation; no boot
readiness grant. Evidence: `native/boot/attempt31r-m1-offline-2026-10-23.md` and
reviewed metadata JSON.

**Decision:** Publish the offline results and retain all consumed evidence. The
attachment reducer is supplied-evidence bookkeeping; it cannot qualify firmware
ownership or CPU startup. A software pass authorizes no physical follow-up.


### 2026-10-23 · Publish31S service resolution and GPU bootstrap; native HOLD

**Decision:** accept M1's 31R review `ff1ed8e` and publish the original resolver,
GPU bootstrap component, bounded REA findings and applicable-source review after
offline validation. Prepare no physical boot on the present evidence.

**Evidence:** two CPU and six GPU REA queries completed. Independent comparison
matches 321 CPU words (157 new beyond the checked 31L/Q/R union) and 644 GPU
words. Services 12/17 resolve inside the retained generic boot image and perform
range configuration. This closes ownership, not first-fetch causality. GPU owner
initialization binds callbacks; bootstrap formatting and transport are separate
from firmware readiness. Decompiler warnings and earlier refusals are preserved.

**Implementation:** original hash-bound table resolution checks five retained
targets, with 22 synthetic tests. Original C rejects message truncation, preserves
full receive words and opaque status, and invokes an injected callback once with
no retry. It has no native device transport. 441 pins/207 Python methods/74 C
groups pass host/curated-host/Linux; new 14 C groups pass Linux sanitizers. All
12 older closures remain unchanged; private Apple output remains ignored.

**Alternatives:** do not substitute other-chip SPTM code, a family-name match or
unproven cache-coherency patch for a qualified T6050 fix. Public firmware reports
are credible but do not establish that only Apple can fix every path. A new
firmware release or demonstrated workaround is evidence to evaluate, not an
assumption that one exists. No Apple update or security change is requested.

**Next:** M1 independently reviews `tools/m1n1-client/attempt31s-instructions.md`
and publishes. M5 seeks effective CPU entry/range-state evidence and qualifies
GPU shared-data publication, address/role ownership and completion. CPU1 remains
UNVERIFIED; native SMP/GPU and performance/energy gains remain NOT MEASURED.
macOS, boot policy, volumes and installed images remain unchanged. Validation:
`native/boot/attempt31s/validation.json`.


### 2026-10-23 · Publish independent31S review; preserve native HOLD

**Independent M1 review on `58ca707`: OFFLINE_PASS_NATIVE_HOLD.**
**441 pins /207 Python methods /74 portable C groups PASS**, no skips/repairs;
command exit0 in6.574s with Python3.13.5/Apple clang17.0.0. Prior176 Python/60 C
plus new31 Python/14 C pass. Output matches released host/curated/VM bytes
(`85d12acd…b0e1e39`). Compiler temporaries removed; Linux sanitizers NOT RUN on M1.

No blocker found for the documented offline resolver/codec contracts. Explicit
table/target anchors, signed bounds, full outgoing header, raw receive words and
opaque callback status are preserved. Callback OK is not delivery/readiness;
error is not proof of no delivery and authorizes no retry. Three pinned public
m1n1 files read/hash-checked as data, never imported. Private resolver integration,
REA/full symbols/upstream builds/external refetch/VM NOT RUN on M1. CPU range
owner is statically resolved; effective state/CPU1 fetch remain unknown. GPU
role/address domains UNQUALIFIED; ABI/UAT UNKNOWN, prior refusals preserved.

All12 frozen closures, retained13-file package, clean client57a9339 and357 prior
intake evidence files verified unchanged. No31S native-use file; discovery/device
opens/target requests/native invocations0. **Neither Mac restarted. Native31S
HOLD / NOT RUN; GPU acceleration/Linux SMP NOT RUN; CPU1 UNVERIFIED.** No transfer,
install, live/policy check or settings change. M5 continues effective CPU state
and G17C shared-data/ownership/completion work; no boot readiness grant. Evidence:
`native/boot/attempt31s-m1-offline-2026-10-23.md` and reviewed metadata JSON.

**Decision:** Preserve all consumed evidence and publish the offline pass without
a physical follow-up. Static range-service ownership and injected transport
success do not establish CPU1 execution or GPU acceptance. Neither Mac restarts.


### 2026-10-23 · Publish31T state qualification and GPU lifetime code; native HOLD

**Decision:** incorporate M1's 31S review `822d53f`; publish bounded findings,
original mapping-lease code and offline results. Prepare no physical boot.

**Evidence:** two corrected CPU REA queries and six GPU queries completed;
initial CPU table-address refusals and truncated GPU allocation P-code remain
recorded. Range-control preparation
already exists in the retained firmware, but no effective CPU1 state or missing
startup condition has been established. Public boot-CPU register observations,
guest shadow initialization and incomplete XNU shims do not prove a workaround.
They also do not establish that only Apple can fix the failure.

**Implementation:** memory preparation status is separate from cleanup ownership;
lower failures can already have rolled back. Original C explicitly tracks each
callback-reported obligation and attempts cleanup once, retaining unresolved
resources. Independent reviewers required all leases to be independent despite
unresolved siblings and no consumer exposure during preparation; both conditions
are documented and mixed unresolved/borrowed behavior is tested. This is an
original lifetime utility, not copied unwind ordering or a native GPU adapter.

458 pins/216 Python methods/88 C groups pass host/curated-host/Linux; new 14 C
groups pass sanitizers. Host/VM outputs match; thirteen older closures remain
unchanged. No hardware or performance/energy improvement is claimed.

**Consequence:** M1 independently reviews and publishes. M5 continues exact
raw-versus-XNU handoff/state comparison and GPU shared-data publication/ABI work.
Do not replay protection setters, adopt another chip's startup path or prepare
an equivalent negative-marker reboot. macOS, volumes, boot/security settings,
native images and consumed evidence remain intact. Validation:
`native/boot/attempt31t/validation.json`.


### 2026-10-23 · Publish independent31T review; preserve native HOLD

**Independent M1 review on `1f12a4a`: OFFLINE_PASS_NATIVE_HOLD.**
**458 pins /216 Python methods /88 portable C groups PASS**, no skips/repairs;
command exit0 in7.372s with Python3.13.5/Apple clang17.0.0. Prior207 Python/74 C
plus new9 Python/14 C pass. Output matches released host/curated/VM bytes
(`ecf94084…48557fe`). Compiler temporaries removed; Linux sanitizers NOT RUN on M1.

No actionable issue in the offline lease contract. Acceptance/status/cleanup
ownership stay separate; unresolved tokens/results retained with no retry.
Caller must inspect UNRESOLVED even after PREPARE_FAILED, guarantee independent
leases/no consumer exposure during preparation, and establish quiescence before
finish. PREPARED is not firmware readiness. CPU control setters/boot-core reads/
guest shadows do not establish effective CPU1 state. Initial CPU refusals and
GPU truncated-P-code refusal remain explicit. REA/private evaluators/parsing,
full symbols/upstream builds/external refetch/VM NOT RUN on M1. GPU role/address
UNQUALIFIED, ABI/UAT UNKNOWN; no verified native workaround or Apple-only proof.

All13 frozen closures, retained13-file package, clean client57a9339 and366 prior
intake evidence files verified unchanged. No31T native-use file; discovery/device
opens/target requests/native invocations0. **Neither Mac restarted. Native31T
HOLD / NOT RUN; GPU acceleration/Linux SMP NOT RUN; CPU1 UNVERIFIED.** No transfer,
install, live/policy check or settings change. M5 continues effective entry-state
and G17C ownership/publication work. Evidence:
`native/boot/attempt31t-m1-offline-2026-10-23.md` and reviewed metadata JSON.

**Decision:** Publish the offline review while preserving all consumed evidence.
Explicit callback ownership is useful software structure, not a qualified native
GPU mapping adapter or CPU-start correction. No physical follow-up or restart.


### 2026-10-23 · Publish31U ring implementation and handoff evidence; no physical retry

M1's 31T review `99146f7` is incorporated. Two CPU and four GPU REA queries
completed in the existing isolated VM. Raw fallback ranges and loaded SPTM-object
ranges are now distinguished, but historical selection/effective CPU1 state
remain unknown. A public T6050 all-core guest report is a new lead; its host
bootstrap and physical-entry provenance are not available in the located sources.
No qualified raw-start workaround or Apple-only impossibility is established.

Original C consumes the checked 72-byte GPU ring variant through explicit
copy/publication callbacks, retains raw records, bounds types and snapshot drain,
and stops on uncertain publication without retry. Real DMA ordering, mapping,
roles and completion remain adapter prerequisites. Whole-function claims from
the removed-block CPU layout query and truncated GPU dispatcher remain refused.

**475 pins /225 Python methods /95 portable C groups PASS** on host, curated
host and VM081; the new seven C groups pass Linux ASan/UBSan. Review bytes match;
all14 earlier closures remain unchanged. No native performance/energy improvement
was measured. macOS, volumes, policies, installed images and consumed receipts
are unchanged. **Native31U HOLD / NOT RUN; no restart.** M1 follows
`tools/m1n1-client/attempt31u-instructions.md` for independent offline review.
Evidence: `native/boot/attempt31u/validation.json` and the three31U research notes.

**Decision:** retain the raw path and earlier receipts. Do not substitute image
classification or invoke protection/monitor operations from static evidence.
First qualify the alternate report's exact host/accepted payload/firmware and
physical secondary path; separately resolve actual ring mapping, acquisition
and bounded completion. The tested receive component advances original code
without claiming a native GPU or repeating an indistinguishable CPU boot.


### 2026-10-23 · Publish independent31U review; preserve native HOLD

**Independent M1 review on `24cba27`: OFFLINE_PASS_NATIVE_HOLD.**
**475 pins /225 Python methods /95 portable C groups PASS**, no skips/repairs;
command exit0 in7.912s with Python3.13.5/Apple clang17.0.0. Prior216 Python/88 C
plus new9 Python/7 C pass. Output matches released host/curated/VM bytes
(`3f5aba9f…d2c155`). Compiler temporaries removed; Linux sanitizers NOT RUN on M1.

No actionable issue in the documented72-byte ring contract. Copy/type validation
precedes publication; fixed producer bounds and wide offsets preserved. Ambiguous
publication retains raw record/proposed index and forbids retry. Caller owns
sole-consumer serialization, mapping/coherence and real DMA ordering; no readiness
or event semantics follow. CPU raw/optional-object differences do not establish
historical selection or CPU1 fetch. The attributed all-core guest report is a
new lead with host-bootstrap/physical-entry provenance still missing here.
Removed-block/truncated dispatcher and prior refusals stay intact. REA/private
parsing/evaluators/full symbols/upstream builds/external refetch/VM NOT RUN on M1.

All14 frozen closures, retained13-file package, clean client57a9339 and375 prior
intake evidence files verified unchanged. No31U native-use file; discovery/device
opens/target requests/native invocations0. **Neither Mac restarted. Native31U
HOLD / NOT RUN; GPU acceleration/Linux SMP NOT RUN; CPU1 UNVERIFIED.** No transfer,
install, live/policy check or settings change. M5 continues host-bootstrap and
G17C mapping/publication/completion qualification. Evidence:
`native/boot/attempt31u-m1-offline-2026-10-23.md` and reviewed metadata JSON.

**Decision:** Preserve all consumed evidence and publish the offline pass. A
positive attributed guest result merits qualification of its missing host path;
it supplies no automatic raw-boot remedy. Ring software tests qualify no native
ordering, event semantics or readiness. No physical follow-up or restart.


### 2026-10-23 · Publish31V mapping messages and alternate-bootstrap audit; no physical retry

M1's 31U review `c510d74` is incorporated. One CPU and six GPU REA queries
completed in four isolated batches. The candidate CPU preparation helper handles
a shared command-line span; it is not monitor activation. Aura's public release
excludes its alternate host boot-object work, and its applicable WFE difference
acts after secondary arrival. No new T6050 first-fetch fix or Apple-only
impossibility is established; the actual alternate host bootstrap remains needed.

Original C now encodes the checked 24-byte GPU mapping notification and performs
one bounded publication to its 256-slot queue. Full queues do not wait; uncertain
write/publication effects stop without retry. Real mapping, DMA ordering,
near-full progress and completion remain native adapter prerequisites. Two new
cross-boundary decompilations are refused; bounded instruction evidence and
synthetic checks support the narrow format/publication contract separately.

**492 pins /234 Python methods /103 portable C groups PASS** on host, curated
host and VM082; the new eight C groups pass Linux ASan/UBSan. Review bytes match;
all15 older closures are unchanged. Independent review fixed exact prior-result
count/manifest binding in the new intake. No native performance or energy gain
is measured. macOS, volumes, policies, installed images and consumed receipts
remain unchanged. **Native31V HOLD / NOT RUN; no restart.** M1 follows
`tools/m1n1-client/attempt31v-instructions.md` for independent offline review.
Evidence: `native/boot/attempt31v/validation.json` and the three31V research notes.

**Decision:** do not replay monitor operations, substitute accepted image
classification or copy chip-specific reset paths into T6050 from static evidence.
The next CPU discriminator needs the actual qualified host bootstrap and physical
entry provenance behind the reported all-core guest. The next GPU work must bind
the actual mapping/firmware address conversion, near-full notification and
completion contract to a qualified role/version. Keep queue publication separate
from delivery/readiness. Another unchanged CPU marker boot would not resolve
these prerequisites and is not requested.


### 2026-10-23 · Publish independent31V review; preserve native HOLD

**Independent M1 review on `dca49e3`: OFFLINE_PASS_NATIVE_HOLD.**
**492 pins /234 Python methods /103 portable C groups PASS**, no skips/repairs;
command exit0 in8.795s with Python3.13.5/Apple clang17.0.0. Prior225 Python/95 C
plus new9 Python/8 C pass. Output matches released host/curated/VM bytes
(`b6598abd…8a8f4f64`). Compiler temporaries removed; Linux sanitizers NOT RUN on M1.

No actionable issue in the bounded24-byte encoder/queue contract. Full/invalid
setup calls nothing; uncertain write/publication retains evidence and forbids
retry. Real DMA ordering, sole-producer lifetime, near-full progress and completion
remain caller/native-adapter duties. Prior31U exact counts/manifest now bound by
new intake mutation checks; older sources unchanged. CPU helper is command-line
handling, not monitor activation. Alternate accepted host bootstrap remains
outside located public release; WFE difference is post-arrival. Two new whole-
function GPU refusals and earlier truncation/cross-boundary gates retained.
REA/private parsing/evaluators/full symbols/upstream builds/refetch/VM NOT RUN on M1.

All15 frozen closures, retained13-file package, clean client57a9339 and384 prior
intake evidence files verified unchanged. No31V native-use file; discovery/device
opens/target requests/native invocations0. **Neither Mac restarted. Native31V
HOLD / NOT RUN; GPU acceleration/Linux SMP NOT RUN; CPU1 UNVERIFIED.** No transfer,
install, live/policy check or settings change. M5 continues accepted host/physical
entry and G17C mapping/progress/completion qualification. Evidence:
`native/boot/attempt31v-m1-offline-2026-10-23.md` and reviewed metadata JSON.

**Decision:** Publish the bounded software result and preserve all consumed
evidence. Queue publication is not delivery or readiness; runtime mediation
is not accepted native bootstrap provenance. No physical follow-up or restart.


### 2026-10-23 · Publish31W; defer CPU retries until discriminating evidence exists

M1's31V review `9befeb3` is incorporated. One CPU and two GPU REA queries
completed in two isolated batches. The retained monitor's declared primary entry
requires prepared context and memory state; it is not a stand-alone secondary
start operation. Independent instruction checks support those narrow findings;
removed-block whole-function pseudocode remains refused.

**CPU decision: defer unchanged native retries.** No verified software workaround
is available. A raw-path firmware/handoff defect is supported by matching failure
reports, but an Apple-only dependency across all compatible paths is unproven.
Reopen CPU implementation with an applicable accepted-host/context revision and
physical-secondary provenance, or an independently qualified effective-entry or
early-fault discriminator. Guest CPU counts and unchanged start stores do not
qualify. Exact-board public patches add diagnostics/late-entry handling but no
new successful start operation; the alternate host bootstrap is still missing.

Original C now composes the frozen31V mapping producer with explicit near-full
note acceptance before record copy/publication. Unknown effects stop without
retry; full queues refuse without waiting. Native endpoint eligibility, firmware
message semantics, mapping, DMA visibility and completion remain unqualified.
Another version calls the same word halt; matching bits do not justify a benign
notification label or hardware use. This is offline driver infrastructure, not
native GPU acceleration or a measured performance improvement.

**509 pins /243 Python methods /111 portable C groups PASS** on host, curated
host and VM083. The new eight C groups pass Linux ASan/UBSan; review output bytes
match. All16 older closures are unchanged. Independent code/intake/scope review
found no remaining blocker; comparator links were corrected before freezing.
macOS, volumes, policies, installed images and consumed receipts are unchanged.
**Native31W HOLD / NOT RUN; no restart.** M1 follows
`tools/m1n1-client/attempt31w-instructions.md` for independent offline review.
Evidence: `native/boot/attempt31w/validation.json` and the three31W research notes.

**Decision:** do not manufacture an alternate-host boot object or replay monitor
initialization from this static entry description. The accepted bootstrap and
physical-secondary chain must be qualified first. Treat the current CPU track
as practically blocked, without claiming every software route impossible or
requiring an unverified Apple fix. Continue useful original GPU work offline;
qualify the firmware-side meaning and completion path before adding a native
adapter. The new strict acceptance policy and stop-on-full policy are deliberate
Linux design choices, not assertions of private implementation equivalence.

## 2026-10-23 · SMP parked on the 31W triggers; frequency and memory first; a quarter-pixel render path for the desktop

The user decided on 2026-10-23, after a review of attempts 27 to 30 and the 31A–31W campaign, that
native secondary-core work is parked. It reopens only on the 31W triggers: an accepted host
bootstrap with physical-secondary provenance from a reported successful T6050 run, an independently
qualified missing startup condition in the raw path with an observable prediction, or a firmware fix
tied to a specific build and setup. No further unchanged CPU1 start is run.

What the CPU problem is, measured natively: one core of 18 (CPU1 powers on and never executes a
visible instruction, 31A–31N); that core at p-state 6, 2.652 GHz of a 4.380 GHz table (attempt 28,
single-core FMA 60.5 GFLOP/s against macOS's 125 on a Super core); and a memory anomaly, about
330 ns per cache miss against 90 ns for page-local access and 48 GB/s single-core bandwidth against
macOS's 140 (attempts 28 and 29). The compositor needs 256 to 513 ms per frame at 3456×2160 in
software on that core (attempt 30). The earlier "a fifth of macOS single-thread" figure (attempt 20,
measured under a running desktop) is superseded by "about half".

The order now: a bounded write-enabled frequency run as the next native attempt (at most 1.65×,
the driver and the cpu-observe profile exist), the memory/DCS/fabric state investigated offline with
a fair macOS baseline (the DMP-disabled chase) before any write, and a quarter-pixel render path
for the desktop tested in the VM first. Heavy agent and REA work stays in the macOS VM until native
CPU capacity improves. The m1n1 maintainers' AI notice is treated as decided by use: the 31 campaign
built and ran modified public m1n1 throughout, and nothing is sent upstream.

## 2026-10-23 · Native Linux is on hold under the macOS-parity rule

The user decided on 2026-10-23 that they will not trade macOS performance for a significantly worse
Linux experience, and that the blocked native work is not pushed further unless there is an identified
solution or real confidence that Apple may address it. Neither held at the decision. No solution is
identified: fourteen native sessions (31A–31N) and the 31W research found no raw-boot path to a second
core, and the one alternative route is a single unverified third-party report on a different machine.
No sign from Apple: the public reports span macOS betas up to 27.0 beta 5, and the only statement that
Apple was told comes from a third-party FAQ.

Consequences. No new native attempt is prepared or started. The three offline preparations proposed
earlier the same day (a write-enabled frequency step-up, the memory/DCS investigation, a quarter-pixel
render path) were stopped before they wrote any file. They improve only the one running core. At the
table's top state it would deliver about 100 GFLOP/s (the measured 22.8 FLOP per cycle times 4.38 GHz,
an estimate) against macOS's 125 on a Super core, and it is one core of 18, so they cannot meet the
rule's bar alone. They are not abandoned: if the hold lifts, they are the first levers. This entry
supersedes the order in the previous entry (frequency, memory and render first); that entry's decision
to park the secondary-core work and its 31W reopening triggers stand.

What continues. macOS stays the primary system. Linux work that keeps macOS performance continues where
it helps, chiefly Linux in a VM for agent and REA work (97 to 101% of native CPU speed in the project's
measurements, `reports/performance-parity.md`). The repository stays public and the native evidence
stays as the baseline: attempts 25 to 30 show the two-stage boot, the keyboard, the USB link and SSH
working, so reviving the track is cheap. The read-only storage launcher change (attempt 28) stays
unapplied.

Reopen when one of the 31W triggers appears: an accepted host bootstrap with physical-secondary
provenance from a reported successful T6050 run; an independently qualified missing startup condition
in the raw path with an observable prediction; or an Apple or independently reproducible fix tied to a
specific build. Check the public sources named in `research/native31w-upstream.md` at the start of a
session.


### 2026-10-24 · 31X reopen CPU research; pursue the accepted host, retain native hold

The renewed CPU-only investigation identifies the reported resident-SPTM host
as the strongest software lead. Public tests describe all 17 secondaries and
cluster-specific work, but come from one author and a different board/firmware;
the successful host bootstrap remains unavailable in the located public source.
No local workaround or Apple-only necessity is established.

REA: one successful query and one provider refusal in two isolated VM batches.
The context initializer runs after entry begins; three checked wait loops cannot
advance to payload entry after one event. Whole-function pseudocode stays refused.
Independent checks cover 474 instruction words with zero mismatches. The separate
audit confirms ten consumed CPU1 starts, 18 topology records and seven retained
boot021 source hashes; no new implementation defect was found. All 17 prior
frozen manifests and their contents remain unchanged; 66 public-source records
were verified. These are research checks, not native CPU execution or performance.

Next: obtain the reported host source/build/context and physical-secondary
evidence, qualify it for J716c/T6050, then design a bounded test. CPU2 remains an
untested control, not a discovered fix. No new native controller or image is
prepared. **Native 31X HOLD / NOT RUN; no restart.** macOS, installed objects,
volumes and security settings are untouched. M1 follows
`tools/m1n1-client/attempt31x-instructions.md`; evidence is in the three 31X
research notes and `native/boot/attempt31x/validation.json`.

Decision: pursue the actual resident-SPTM host behind the attributed all-core
report. Do not implement a guessed call to the downstream context initializer,
or treat a post-start event as a fix for unconditional wait loops. A useful
physical test requires an applicable accepted host or an independently qualified
missing prerequisite. Lack of a public implementation is not proof that Apple
alone can resolve the issue. This research-only reopening does not authorize
changes to installed objects, firmware, storage or startup security.


## 2026-10-24 · 31Y: continue original alternate-host work without outreach

The user declined the proposed Discord message. Do not post or duplicate that
request from either machine. Continue local analysis and public-source research.
The read-only format matrix now derives the relevant property from original
fixtures, but does not establish installation or boot acceptance. Public XNU
identifies an entry/argument/memory/fixups interface absent from the raw wrapper;
qualify the local version before writing a native adapter. Waiting for unavailable
host source is not the only research route, and Apple-only necessity is unproved.

Preserve the twenty-case reference, including exit-zero failures. Unknown positive
and negative diagnostics must refuse a reference match.23 focused tests pass on
macOS and isolated Linux;20 fixture hashes match across systems. The original
CPU2 binding planner is offline-only: any live comparison still needs a reviewed
controller, target-specific observations and separately qualified startup leaf.
No image is installed, no security/volume settings change, and no restart is
prepared. M1 receives an offline review handoff; prior closures stay frozen.


### 2026-10-24 · Publish independent31W/X/Y checks; preserve native hold

**Independent M1 review on `0f382bb`: OFFLINE_PASS_NATIVE_HOLD.**
31W509 pins/243 Python methods/111 portable C groups PASS;31X6 research pins PASS;
31Y18 pins/23 new Python methods PASS. Total266 Python methods,111 C groups,
no skips/repairs. Python3.13.5/Apple clang17.0.0;31W exit0 in9.555s and review bytes
match release (`494f8206…908cf6c`). Linux sanitizers/REA/private decoding/VM NOT RUN on M1.

M1 read-only inspector on macOS26.0.1/25A362 (actual hash777d9def…081a458)
independently matches the **entire20-case25G83 reference signature**, exit0 in3.159s:
six load errors, nine property errors despite exit0, five derivations. Two fixtures
derive nonzero kcbz. Generated/inspected fixtures are original, non-executable and
ignored. Parser agreement is not installer/firmware acceptance or CPU startup.
CPU2 bindings PASS but controller_present/deployment_ready=false; live preflight
NOT SATISFIED. Full version-matched monitor entry/memory/fixups contract still
needed. No actionable issue found in the offline contracts; older refusals retained.

All18 earlier closures, retained13-file package, clean client57a9339 and393 prior
intake evidence files verified unchanged. No31W/X/Y native receipt, target requests
or device opens. **Neither Mac restarted; native CPU/GPU/live checks HOLD / NOT RUN.**
No external contact, transfer, installation or settings change. Separate dated
review pairs for31W/X/Y published; detailed matrix and limits:
`native/boot/attempt31y-m1-offline-2026-10-24.md` and JSON.

**Decision:** Preserve cross-version parser agreement as a measured offline
discriminator. It does not authorize configure-boot, a native CPU2 attempt or
restarts. Continue original monitor entry-contract qualification without outreach.


## 2026-10-24 · 31Z: implement qualified components; retain native hold

M1 review776b54f confirms the31Y inspector signature. Current-kernel evidence
and installed SDK contracts qualify selected entry/memory/registration facts,
including an848-byte local monitor snapshot that matches no measured SDK layout.
Use only independently qualified fields; do not extrapolate opaque helper state.
The original C components preserve entry state, decode the selected physical
boundary, and plan allocation extents with retained reservations.16 unique C
groups pass macOS/ARM64 Linux optimized and sanitizers; two AArch64 objects compile.
This is useful adapter work, not a native controller or a CPU startup result.

Real CPU registration is a boot-CPU/resident-monitor prerequisite with one
zero-extended ADT affinity argument. Registration planning/validation and the
helper/fixups lifecycle remain unimplemented. Resolve the matching handoff and
accepted-host obligations before a native test; no repeated raw start is prepared.
Two REA cancellations and two limited-result pseudocode refusals stay recorded.
No Apple-only necessity is inferred. M1 reviews the focused31Z source package
offline; no outreach, macOS, installed-object, security or volume changes.


## 2026-10-24 · M1: accept bounded31Z helpers, preserve native hold

**Independent M1 review on `516ed2c`: OFFLINE_PASS_NATIVE_HOLD.**
17 current pins and all 19 frozen closures (5739 listed-file checks) PASS.
16 unique C groups PASS optimized and again with macOS ASan/UBSan; exact markers
and source-binding hash `dedeb9a2…effafd9d` match released host/VM. Command exit 0
in 2.495 s, Python 3.13.5 / Apple clang 17.0.0. Two AArch64 ELF objects compile and inspect;
entry has no undefined symbols, memory requires memcpy/memset. Not linked/executed.
No actionable blocker in the offline caller contract; no skips, source repair or retry.

499 prior intake evidence files recursively hashed unchanged, including consumed
receipts; retained 13-file package and clean client `57a9339` unchanged. No device open,
target query, native-use receipt or restart. Native 31Z / live checks HOLD / NOT RUN.
Complete matching monitor/helper lifecycle, accepted image, actual entry/memory
ownership, ordered registration and physical-secondary evidence remain unqualified.
REA/private kernel/SDK layouts/VM/Linux sanitizers NOT RUN on M1; earlier executable
suites/inspector not repeated. No external contact or installed-object/settings change.
Evidence: `native/boot/attempt31z-m1-offline-2026-10-24.md` and reviewed JSON.

**Decision:** Accept the focused offline component review without changing frozen
sources. Keep entry-profile selection and physical-memory assumptions explicit;
retain runtime dependencies and native integration gates. No native test or restart
is authorized by this report. Continue the matching handoff/lifecycle investigation.

## 2026-10-24 · The user lifts the hold on the CPU startup track

The user reversed the 2026-10-23 hold on 2026-10-24 and asked for every available effort to find a way
to start the other cores, or to confirm that it waits for Apple. The macOS-parity rule stands: a native
boot is prepared only for a meaningful new test, and macOS stays intact. The frequency, memory and
render preparations stay unstarted; the 31AA registration planner continues the 31Z adapter work that
another tool left unpublished, offline, with no boot package, no monitor call and no restart.


## 2026-10-25 · Complete 31AA research without widening the native scope

Preserve the registration planner and final tests published in `d2df23b`. Publish
the previously retained local REA findings as a separate, hash-bound supplement
without changing the frozen 31AA package. The final committed sources pass all
11 host C groups with sanitizers and AArch64 compilation, and match the retained
final Linux VM source bindings, fixture and markers.

The next original host can minimize dependencies: unused monitor fields remain
opaque, fixed bootstrap dispatch need not initialize unrelated helper services,
and a genuinely relocation-free early image can follow the no-chained-fixups
path. These are bounded findings, not permission to skip image-placement, vector,
exception-return or transport-preservation requirements. The image helper's
whole-function decompilation remains refused; independently checked branches
support only the narrower local behavior.

Continue CPU work on the concrete minimal entry/exception contract. No new native
wrapper, installed object or boot package is supplied by this supplement. Prepare
a physical attempt only when it tests a meaningful newly qualified hypothesis.
No Apple-only necessity is established. M1 reviews the new research and reuses a
completed exact-source 31AA code review where available; no redundant reboot,
security check or external outreach is requested.


## 2026-10-25 · M1: reuse exact source evidence and narrow the native gate

**Independent M1 review on `5ef5778`: OFFLINE_PASS_NATIVE_HOLD.**
31AA's 14 pins and the research supplement's 24 pins PASS. No prior M1 planner
review existed: ran once, 11 unique C groups PASS optimized and with ASan/UBSan,
exit 0 in 1.467 s. Python 3.13.5 / Apple clang 17.0.0. All 12 source bindings and
markers match released host/VM; AArch64 ELF compile/inspection PASS, not linked or
executed. The 18-CPU fixture independently matches pinned ADT. Exact 31Z review reused;
older suites/inspector not repeated. No actionable offline blocker or source repair.

Research narrows the whole 848-byte decoding gate to fields/services actually used;
unused state can remain opaque. Absence of fixup metadata alone does not prove an image relocation-free. Fixup whole-function refusal retained. REA/private decoding/SDK measurements/
source retrieval/VM/Linux sanitizers NOT RUN on M1. Image placement, entry/vector,
memory ownership, transport preservation and own exception continuation still need
qualification. CPU research active; no new native test is ready.

All 21 preserved closures/5770 listed-file checks and 510 prior evidence files verify
unchanged, including consumed receipts. Retained 13-file package and clean client
57a9339 unchanged. Native/live/performance/physical-secondary checks NOT RUN; no
restart, device open, monitor call, outreach or installed-object/settings change.
Evidence: `native/boot/attempt31aa-m1-offline-2026-10-25.md` and
`native/boot/attempt31aa-research-m1-offline-2026-10-25.md`, each with reviewed JSON.

**Decision:** Preserve frozen implementation and consumed receipts. The focused
planner suite now has its own M1 result, reused for the supplement. Qualify only
actual host dependencies rather than every unused monitor-record byte. Continue
offline CPU research; this review authorizes no native run or restart.

## 2026-10-25 · 31AB: execute original code and narrow the next physical question

**Decision:** Continue the resident-monitor software route. Publish the original
linked entry, separate bounded observer/translation components and source-bound
offline evidence. Do not label the unresolved startup problem an Apple-only
restriction, and do not repeat an unchanged raw start.

The entry passes two-base linking/auditing and nine actual standard ARM execution
cases. Ten architectural translation cases pass separately. The observer's
12 unique C groups pass optimized and ASan/UBSan on macOS and ARM64 Linux; eight
packaging tests pass on both. Read-only inspection derives boot properties for
the original 112 KiB image. These are distinct scopes: no Apple firmware,
GENTER, native display or physical-secondary execution is established.

REA confirms selected cold handoff state, lookup geometry and pre-exit pointer
provisioning. It does not prove count initialization timing or pre-service15
accessibility. The next integration may check those bounded runtime conditions;
it need not reconstruct every unused monitor field. Translation success alone
still does not establish all downstream protections or visible scanout.

Retain the first translation audit failure and its repair: an inverted modulo
predicate rejected a valid aligned symbol before execution. The corrected check
accepts the real ELF and rejects a deliberately unaligned symbol; all ten actual
cases then pass. Do not hide setup failures or multiply unique counts by platform,
sanitizer variant or link base. The 22 prior closures remain unchanged.

M1 performs the focused 31AB offline review. Next compose an observable host,
then prepare a reviewed native acceptance test, followed by one secondary and
eventually all core types. No restart, installation, policy/volume change or
external message is requested by this checkpoint. Evidence and remaining limits:
`native/boot/attempt31ab/validation.json` and `research/native31ab-route.md`.


## 2026-10-25 · M1: publish31AB review with actual execution boundaries

**Independent M1 review on `1354755`: OFFLINE_PASS_NATIVE_HOLD.**
44 pins PASS; 8 packaging Python methods and 12 observer C groups PASS optimized
and with macOS ASan/UBSan (1200 oracle cases per variant). Entry/translation
compile-only and observer freestanding checks produce five AArch64 ELF objects.
All component source bindings match published host/VM. Python 3.13.5 / Apple clang 17;
no source repair, retry or actionable offline issue. Exact 31AA reviews reused.

No suitable ELF linker/QEMU available here: link audit, two-base payload equality,
nine entry and ten translation emulator cases, and actual Mach-O property derivation
NOT RUN on M1; reviewed as separate M5 evidence. No private REA/SDK/Apple decoding,
external-source retrieval or VM/Linux sanitizer reproduction. Current count/table
initialization timing and pre-service15 readability remain unknown. Separate RAM
observer/AT components still need native integration and visible entry evidence.

All 22 frozen closures/5794 entry checks (563 distinct files), retained 13-file
package, clean client `57a9339` and 522 prior evidence files verify unchanged, including
consumed receipts. Native/live/SMP/GPU/framebuffer/performance NOT RUN; no restart,
device open, monitor call, outreach or installed-object/settings change. CPU software
research remains active; no native test is ready and Apple-only necessity is unproved.
Evidence: `native/boot/attempt31ab-m1-offline-2026-10-25.md` and reviewed JSON.

**Decision:** Accept the focused offline results with optional linker/emulator
limitations explicit. Reuse unchanged earlier reviews; retain all setup failures
and refusal qualifications. Next qualify an integrated observable entry. No native
boot or restart follows from this report.

## 2026-10-25 · Prepare31AC as a native acceptance experiment

31AC integrates the original resident-entry recorder, bounded snapshots, actual
translation checks and visible marker. The same payload passes26 complete QEMU
cases:8 paints,16 no-paint refusals and2 actual fatal-vector captures. It covers
EL2 non-VHE/VHE,4/16KiB pages,30/32-bit pixels and NC/WB cache paths. Two-base
linking is byte-identical; host compilation, eight packaging tests and read-only
boot-property derivation pass. Native firmware acceptance remains NOT RUN.

The original-only archive includes the180224-byte diagnostic, exact immutable
boot021 rollback and licenses. Manifest, delivery verifier and paired-Recovery
instructions are ready for M1 review. The user must separately authorize the
lab custom-object replacement, temporary Startup Disk changes, one30-second
observation and exact rollback. No new security downgrade or volume is proposed.
No installation, native boot, settings/security/volume change or outreach occurred.

A visible marker proves reaching its store/display path, not terminal cache/park
completion, monitor readiness, Linux, SMP or performance. A blank result stays
inconclusive. This is a new resident-entry acceptance experiment, not another raw
CPU retry. M1 review28ba410 is incorporated; all23 prior source closures and
unrelated work remain unchanged. Both VM/quiet locks are released.

Evidence: `native/boot/attempt31ac/validation.json`; handoff:
`tools/m1n1-client/attempt31ac-instructions.md`.

The candidate takes the Mach-O resident-monitor route, with every initial code
path in boot-executable text and no chained fixups or monitor calls. Source
qualification found VHE entry preparation; supporting that profile avoids an
unnecessary non-VHE-only refusal. Effective D128 mode is checked without
rejecting hardware capability wholesale. Selected fields and runtime mapping
checks replace a blanket full848-byte decode. PoC cache-clean completion remains
separate from actual scanout. The physical test needs explicit approval because
it replaces the lab custom object and temporarily changes Startup Disk; original
Full/lab Permissive levels and original macOS must be preserved.


## 2026-10-25 · M1: publish31AC readiness before new native approval

**Independent M1 review on `8c5b691`: OFFLINE_PASS_NATIVE_HOLD.**
31 source pins PASS. Published 249011-byte archive hash verified against Git before
safe extraction; six artifact files plus checksum inventory PASS. Candidate 180224
bytes/261d4444…e54ab72 and exact boot021 rollback verified; rollback byte-identical
to retained package. 8 packaging + 3 delivery Python methods PASS; five AArch64
objects compile. All 11 source bindings match host/VM; actual downloaded Mach-O
roundtrips byte-identically through the source packager. Exact 31AB review reused.

No actionable offline blocker. Link/audit/26 runtime cases, native properties,
REA/private/SDK/VM checks NOT RUN on M1; separate M5 evidence reviewed. One M1
preservation-count assertion corrected before publication; no source/test change.
All 23 frozen closures/5838 file checks and 539 prior evidence files unchanged,
including consumed receipts; clean client `57a9339` and retained 13-file package intact.

The concrete lab replacement/temporary-default/one 30-second boot/exact rollback
sequence is ready for separate user review; installation approval NOT GIVEN.
A visible marker proves store/display-path entry only; silence remains ambiguous.
No installation, restart, proxy, monitor call, settings change or outreach.
Native/live/Linux/SMP/GPU/performance NOT RUN. Evidence:
`native/boot/attempt31ac-m1-offline-2026-10-25.md` and reviewed JSON.

**Decision:** Preserve the verified candidate and exact rollback as ignored data.
Source/package review supports the bounded new experiment, while installation and
Startup Disk changes require a separate explicit decision. No physical action is
implied by the review. Preserve the prior policy levels and exact rollback plan.

## 2026-10-25 · Accept human authorization for exact31AC Recovery sequence

**Decision:** M1 review `f6fae6c` has passed with no actionable offline blocker,
so the human's subsequent direct approval authorizes the reviewed temporary lab
Startup Disk flow (including possible preparatory boot021 start), exact lab-only
Mach-O installation, one 30-second observation, exact boot021 raw rollback and
Macintosh HD default restoration. No repeated approval or offline review is needed
for those unchanged actions. Preserve original Full/lab Permissive; no further
security downgrade or volume/firmware operation is authorized.

**Checkpoint:** M5 archive/source/staged rollback/helper rechecks PASS. Human
authenticated Startup Disk and lab selection is visible; agent leaves Restart
untouched for the human. Completed default change, Recovery guard, installation,
observation and rollback remain unconfirmed/NOT RUN. Record subsequent outcomes
separately. The frozen manifest and historical reviews retain publication-time
approval fields; the new receipt and handoff supersede that hold, not their bytes.

**Next:** M1 guides the human using
`tools/m1n1-client/attempt31ac-authorized-handoff.md` and the unchanged reviewed
Recovery commands. No proxy launch or unchanged second test. An absent marker
does not establish an Apple-only CPU restriction.

## 2026-10-25 · Stop31AC at installer rejection; retain reported rollback evidence

**Decision:** After one candidate configure failed with human-reported fileset
error/exit 71, do not retry, change flags or attempt a diagnostic boot. Do not
assume failure left the slot untouched. The fresh base guard passed with exit 0,
so guide only the already authorized exact boot021 rollback and original return.
Human reported reinstall success, safely returned and separately confirmed
Macintosh HD as default. Numeric rollback exit/full postcheck were not separately
captured; retain this evidence limit instead of calling it an independent M1
measurement. Full/Permissive are the reported guarded policy states.

**Consequences:** Candidate boot/entry/marker/live version/Linux/SMP/GPU/performance
remain NOT RUN. The failure is at installation; fileset wording alone does not
establish a component-level cause. M5 can investigate the packaged format and
installer contract offline, with no automatic boot/settings change. Preserve all
frozen source/reviews/authorization and consumed receipts. Sanitized result:
`native/boot/attempt31ac-recovery-2026-10-25-result.md` and JSON.

## D-050 · 2026-10-25 · 31AD reorders the fileset; cause stays a hypothesis

**Decision:** Build the next candidate (31AD) by relinking the unchanged,
hash-pinned 31AC payload so the normal executable text precedes the
boot-executable text, and wrap it in a nested `MH_FILESET` (196608 bytes), so both
headers satisfy `__TEXT_EXEC.fileoff <= __TEXT_BOOT_EXEC.fileoff`. Finish and push
the package to the offline bar — host packaging/renderer tests, the compile-only
check, the receipt set and the one-paste Recovery tooling — for independent M1
review, and explicitly do **not** treat it as ready to install or restart.

**Context:** 31AC's `configure-boot` failed with a reported fileset error, exit 71
(D-049). Offline analysis of the 31AC image's own geometry found `__TEXT_EXEC`
(fileoff 131072) placed after `__TEXT_BOOT_EXEC` (fileoff 65536), which underflows
an unsigned subtraction in the installer's split-protection ordering check — a
plausible cause. But the actual Recovery error text and the gating analyzer
profile were never captured, and the offline analyzer derived that profile as
false on the path it could follow. So the cause of exit 71 remains **Unknown**;
the ordering defect is a Hypothesis that 31AD tests, not a confirmed fix.

**Alternatives considered:** wrapping the old payload in a nested fileset without
reordering (rejected — it preserves the invalid relative order); altering install
flags or retrying 31AC (rejected — no retry with changed flags after a rejection);
attempting a native boot now (rejected — host protection and the parity gate).

**Consequences:** The candidate image, the 26-case QEMU run and the archive are
NOT RUN on macOS (no ELF linker) and require the isolated-VM job 088; until then
the candidate SHA-256 and the production install/diagnosis one-paste pages do not
exist, and no dummy pin is shipped. A write needs, in order: the VM-built
candidate, independent M1 review, and a **fresh** explicit human approval of the
exact 31AD candidate (the 31AC approval does not carry over). A successful install
would make the ordering hypothesis Likely, not prove native entry/SMP/performance;
a second rejection leaves the cause Unknown. macOS, boot policy, SIP, volumes and
security stay intact; no restart. Package: `native/boot/attempt31ad/`; root cause:
`research/native31ad-fileset-ordering.md`.

## 2026-10-25 · M1: retain partial31AD result and native hold

M1 reviewed `f806f70`: all 35 source pins, 67 available packaging/renderer
methods and five AArch64 compile-only objects PASS; all 11 source bindings
match M5. The advertised eight-method kconfig command exits 2 because its test
file is absent from the checkout and tracked Git: those methods are NOT RUN.
Existing project LLD 23.1.3 was found outside PATH; one unchanged canonical
link failed at image.ld counter/extent checks. Audit/slid link and QEMU NOT RUN;
no real ordered candidate/archive produced. No source repair or alternate retry.

M5 next: publish the missing suite or correct the 75-method claim, and complete
the intended GNU-link/26-case VM/candidate evidence. The original fileset cause
remains Unknown and ordering remains a Hypothesis. No Recovery block, native
boot, proxy, VM start, Mac restart or installed-object/security/volume/default
change occurred. All 25 frozen manifests/5904 listed checks/661 distinct files
and 570 prior evidence files unchanged; clean client and consumed receipts
intact. Evidence: `native/boot/attempt31ad-m1-offline-2026-10-25.md` and JSON.

**Decision:** Report 67 actual passing methods plus eight NOT RUN, preserving the
missing-file exit 2. Keep the compile-only PASS separate from the optional
LLD/script link failure. Do not repair a frozen source tree or change link flags
to turn this review into a pass. Do not treat stub configure/clipboard tests as
Recovery evidence or the local range guard as Apple's original error diagnosis.

The M1 test request authorizes the available offline work; a physical sequence
is not ready while the actual candidate pin/VM evidence remain missing. Preserve
the existing boot021/client, Macintosh HD/default and Full/Permissive report.

## D-051 · 2026-10-25 · 31AD candidate built and released; M1 findings addressed

**Decision:** Address M1's partial-review findings and publish the real candidate.
(1) Remove the unrelated Omarchy `omarchy-kconfig` suite from the 31AD package and
correct the handoff to **70 reproducible methods** across five committed suites
(this supersedes D-050's statement that the candidate/pages were not built).
(2) Build and release the candidate from the isolated-VM GNU-ld link evidence.
(3) Correct the "no ELF linker" phrasing: a host project-local LLD exists but
rejects the GNU-ld `image.ld` script; the canonical link is GNU ld in the VM.

**Context:** M1's review of `f806f70` (`3720a89`) got 67 PASS + 8 NOT RUN because
the kconfig test file was not committed, and flagged the null candidate pins and
the inaccurate linker claim. The isolated-VM job 088 had in fact linked
(two-base byte-equal) and passed the 26 QEMU cases last session.

**Consequences:** The 196608-byte ordered candidate validates
STRUCTURAL_PROFILE_PASS (sha256 `406be900…cc16309`, text_exec 32768 ≤ boot_exec
98304); the archive (`3f3eb70e…`) verifies PASS; the manifest is pinned; and
prerelease `native-j716c-31ad` carries four assets (archive, candidate, flat 31AC
image and boot021 as read-only diagnosis controls). The one-paste install/rollback
and diagnosis pages are rendered privately with the approval header. Gates
remaining: M1 review of the released candidate, then a fresh explicit human
authorization of the exact candidate (the 31AC approval does not carry over).
Native install/boot stay NOT RUN; macOS, boot policy, SIP, volumes and security
untouched; no restart. The ordering explanation for exit 71 remains a Hypothesis.

## 2026-10-25 · M1: accept pinned31AD release review, preserve native boundary

M1 reviewed release handoff `150dc67`: all 37 current pins PASS; archive
251825 bytes/3f3eb70e…bfcf61e verified against Git before extraction. Six files
plus checksum inventory PASS. Actual 196608-byte candidate 406be900…cc16309
passes the independent ordered validator with recovered payload 6da621da…6b0fc88
matching the VM pin; source-packager roundtrip byte-identical. Standalone release
assets and exact boot021 rollback verify. Three new delivery methods PASS;
unchanged 67 prior methods and five compile objects reused: 70 total coverage.

Separate M5 GNU-link/26-case summary reviewed, not rerun/raw-capture reproduced
on M1. Recovery install/rollback/diagnosis pages rendered privately from pinned
URLs; all three bash-n PASS, none executed. Clipboard/native install/entry/live
version/Linux/SMP/GPU/performance NOT RUN. Minor stale section-1 pending-build
text remains; current manifest and section 2 are concrete. No candidate-integrity
blocker. 24 older closures plus refreshed 31AD verify (5906 checks/663 files),
622 prior evidence files and consumed receipts unchanged; client clean/pinned.
No restart, device, proxy, VM or settings/write action. M1 offline review complete;
next is a concrete human decision, not an automatic physical attempt. Evidence:
`native/boot/attempt31ad-release-m1-offline-2026-10-25.md` and JSON.

**Decision:** Reuse exact unchanged suites/compile evidence rather than repeat
them. Accept the new delivery/payload/roundtrip checks as offline package review,
keeping M5 VM summaries and native evidence distinct. Preserve the earlier
partial-review failures and frozen reports. The actual exit-71 cause stays
Unknown; structural PASS does not prove installer/firmware acceptance. No physical
write, restart or changed experiment follows from the request to review main.

## 2026-10-25 · 31AD stops at installer rejection; M5 owns the next analysis

One human-operated 31AD candidate configure failed after confirmation:
configure=71/capture=0/block=71. Actual error: arithmetic overflow subtracting
FilesetOffset 49152 from 32768. Read-only inspector exits were flat31ac=0,
nested31ad=0, rawboot021=71, block=0; copied clipboard smoke PASS. Local original
candidate offsets match __DATA_SPTM=49152 and __TEXT_EXEC=32768, but the complete
installer check/remedy is unconfirmed. No candidate retry or diagnostic boot.

The first boot021 rollback failed administrator authentication, also 71/0/71.
Human then identified username-first entry, reported successful rollback and safe
Macintosh HD return, and separately confirmed its default Startup Disk. Final
rollback numeric exits/command count/policy postcheck were not separately
captured. A tentative prompt-repair draft was never tested/served/run and is not
published; no renderer/TTY bug is established. M1 page server stopped.

M5 owns further offline analysis and the fix decision, per the human. Native
entry/marker/live version/Linux/SMP/GPU/performance remain NOT RUN for 31AD.
No changed flags, security downgrade or new experiment follows. All 24 earlier
closures plus current 37-pin closure verify (5906 checks/663 distinct files),
661 prior evidence files and consumed receipts unchanged; client clean/pinned.
Result: `native/boot/attempt31ad-recovery-2026-10-25-result.md` and JSON.

**Decision:** Preserve the exact installer error and all failure evidence. Keep
human-reported final restore success distinct from measured exit/postcheck
values, which were not separately supplied. Record the username clarification;
do not publish a speculative pipeline defect or an unused recovery workaround.
No code fix or native retry is bundled. The human assigns the analysis and fix
to M5; original Full/lab Permissive remain the required policy levels.

## D-052 · 2026-10-25 · Repair exact 31AD data ordering; require full property output

M5 incorporated M1 report `1de5d2b`. The released 31AD image reproduces the
exact Recovery subtraction (32768 minus 49152) in Apple's read-only inspector,
despite exit 0 / PROPERTY_ERROR. This was an incomplete image layout/validator,
not evidence that firmware prevents CPU startup. 31AE relinks the unchanged
seven original source files with owned DATA before normal RX before boot RX.
The corrected 196608-byte image `ccdc9c8c…5748aa` derives all 14 properties.

REA plus independent 1127-word/zero-mismatch checks qualify all five arithmetic
paths. Original validator now checks data order, both profiles, complete file/VA
extents, metadata start and payload binding. 77 methods PASS across five suites;
five host objects compile; GNU two-base payloads byte-equal; 26 full QEMU cases
PASS. Exactly three boot words change as independently predicted record/stack
references. New original-only archive, exact boot021 and independent one-paste
Recovery blocks are pinned. Source-verified page preparation and bash-n PASS.

M1 owns independent offline review of the new 31AE package. No restart/proxy or
host action follows from this handoff. Then a fresh concrete human decision is
required for lab replacement/one observation/exact rollback; consumed 31AD
approval is not reused. Original macOS/security/volumes/default untouched;
Linux/SMP/GPU/performance and native 31AE installation/entry NOT RUN. Prior
31AD sources/receipts remain frozen. Findings and current instructions:
`research/native31ae-data-order.md`,
`tools/m1n1-client/attempt31ae-instructions.md`.

**Decision:** Use a new DATA-first relink rather than editing frozen 31AD or
changing security/raw flags. Treat a complete fourteen-field property derivation
as the read-only parser outcome; process exit zero alone is insufficient.
Preserve the failed image as an exact negative control and cover every qualified
arithmetic pair in both model profiles. Keep Recovery installation, firmware
entry and physical multicore execution as separate future tests. No Apple-only
blocker is established by this packaging failure.

31AE is published as prerelease `native-j716c-31ae` at source `aa1747b`.
Both exact public asset URLs were downloaded and verified against Git: PASS
(256353-byte archive, nine files plus checksum inventory; 196608-byte image).
Publication receipt: `native/boot/attempt31ae-publication-2026-10-25.json`.

## 2026-10-25 · M1 accepts 31AE offline evidence; physical sequence held

M1 independently reviewed main `f084705`: 38 source pins and 77 fresh methods
PASS, including the exact rejected 31AD control. Archive 256353 bytes / 6b0c0ae6…10fa1
and standalone candidate 196608 bytes / ccdc9c8c…5748aa verified against Git before
extraction. Recovered payload35bcecdf…fe13b matches M5 evidence; strict validator
and complete source-packager roundtrip PASS. Independently decoded exactly three
changed boot words as the relocated record/stack references. Seven frozen source
files and five unchanged compile-only objects reused; no host-link retry.

Regenerated HTML/install/rollback equal archived bytes; both bash-n PASS, no
production block run or page server started. M5 GNU-link / 26-case QEMU / 14-property
inspector/REA evidence reviewed as summaries, not locally rerun or raw-capture
reproduced. No offline blocker; native acceptance remains Unknown.25 previous
closures plus new 31AE verify (5944 checks/691 files); 675 prior ignored evidence
files/consumed receipts unchanged; client clean/pinned 57a9339.

Native 31AE install/entry/rollback/live checks/Linux/SMP/GPU/performance NOT RUN.
No restart/device/proxy/VM/security/volume/default action. Fresh concrete human
decision on exact 31AE full replace/observe/rollback sequence is next; consumed
31AD approval is not reused. Evidence:
`native/boot/attempt31ae-m1-offline-2026-10-25.md` and JSON.

**Decision:** Reuse exact unchanged compile evidence, retain the rejected 31AD
negative control and distinguish the finite-model PASS from complete native
acceptance. No physical permission is inferred from this request to check main.

## 2026-10-25 · Accept 31AE review and direct human authorization

M1 review `e52528f` PASS has no actionable blocker. The human now explicitly
authorizes the exact 31AE lab-only installation, necessary temporary Startup Disk
flow, one 30-second observation only on install/postcheck success, exact boot021
rollback, and Macintosh HD/default restoration. Original Full/lab Permissive
levels must remain. The earlier approval-pending records stay frozen and are
superseded by `native/boot/attempt31ae-authorization-2026-10-25.json`.

M5 reverified all 38 pins, the archive/candidate, and the existing staged boot021
and Recovery helper: PASS, unchanged. Startup Disk visibly shows iLinux Boot Lab
selected with Restart available. Agent opened the page only; no different entry
selected, authentication requested, Restart clicked, native write or security
change. Completed temporary-default flow is unconfirmed. No redundant desktop
policy query; fresh paired-Recovery guards remain required before each write.

M1 prepares/serves only its already reviewed page directory and confirms readiness
before the human restarts M5. M1 needs no restart, repeated offline suites, USB or
proxy. Full current sequence: `tools/m1n1-client/attempt31ae-authorized-handoff.md`.
Candidate install, entry observation, rollback and original return/default steps
remain NOT RUN. No automatic retry, changed flags, new volume or security change.

**Decision:** The conditional human authorization is now effective because the
independent M1 review passed. Do not request it again or modify frozen package
flags. M1 uses the exact reviewed one-paste phases, guiding the human on M5;
record every actual transition and stop on failures. Page readiness precedes
restart, and installation success precedes the one visible-entry observation.

## 2026-10-25 · Close 31AE session; retain separate installer and entry outcomes

31AE installation PASS observed in human photo: configure/capture/block **0/0/0**,
with INSTALL_SUCCESS_ENTRY_NOT_OBSERVED and original Full/lab Permissive postcheck
passed. This passes the actual installer format gate; firmware/diagnostic entry
is not established. One lab boot showed only an Apple logo for human-reported
several minutes, exceeding the 30-second cap (exact duration unknown). No marker
or explicit error was reported; power-off and guarded rollback were instructed.
No retry instructed or reported; failure location/cause remains Unknown.

Human separately reports exact boot021 rollback **0/0/0** plus success marker,
Macintosh HD desktop return and Macintosh HD default confirmed. Raw rollback
logs/command count/separately numeric postcheck were not received; final policy
postcheck is supported by the reported success marker, not a new desktop query.
Page server stopped/listener closed. 26 manifests/5944 checks/691 files and 675
prior ignored evidence files/consumed receipts unchanged; client clean/pinned.

Native observation was attempted; diagnostic entry remains UNCONFIRMED.
Linux/live target version/monitor calls/SMP/GPU/performance NOT RUN. No M1
restart, USB/proxy, launcher, VM, new security downgrade or volume operation.
M5 next: offline analysis/proposal only; no automatic retry or new experiment.
Evidence: `native/boot/attempt31ae-recovery-2026-10-25-result.md` and JSON.

**Decision:** Record measured-photo installation success separately from the
human-reported Apple-logo observation, rollback exits and original/default
return. Preserve the exceeded observation cap and unknown execution stage;
assign further analysis to M5 without retrying or changing the reviewed image.

## 2026-10-25 · Test reserved-memory ownership with immutable 31AF

M5 reviewed `ee2e946`: 31AE installed successfully (0/0/0), but the one
observation was logo-only; exact rollback and original/default return were human
reported successful. This does not establish a firmware prohibition. Strongest
new software lead: the old observer's first record clear/stack use overlapped the
monitor's reserved BootKC-rs region, before visible output or owned vectors.

31AF is a new register-only assembly observer: no SP, C or explicit image-store
instructions; one bounded pixel STR, a centered 128x64 black/white marker, and a
dedicated public-reference reservation. GNU two-base payloads are byte-identical.
47 focused unittest methods and 41 complete emulator cases PASS: 14 paints,
26 refusals, and the exact old31AE first-store permission-fault control. New
cases preserve the complete read-only image/reserved A5 sentinels, inputs and
tables; 4/16KiB translation and partial/open DAIF are covered. Independent artifact
review PASS. Apple read-only inspector derives all14 properties. Native
acceptance/entry, monitor services, CPU secondary startup and Linux remain unrun.

M1 next: independent review of the exact 31AF candidate/archive and 34 source
pins using `tools/m1n1-client/attempt31af-instructions.md`. Source-verified pages
match the archive; both complete blocks pass bash-n. The clipboard smoke phase
is removed per human instruction. Proposed physical sequence after review and
approval: one guarded install, one timed30s observation, exact boot021 rollback,
Macintosh HD/default return. No OS/settings/security/volume changes or restart
performed; no new physical authorization inferred from preparation. All previous
source-inventory files and frozen evidence remain unchanged. Decision/details:
`research/native31af-decision.md`, `native/boot/attempt31af/validation.json`.

**Decision:** Continue with this different, tested observer rather than repeat
31AE or claim an Apple-only dependency from an unobserved entry. Keep Apple
installer acceptance, entry/display visibility and physical multicore execution
separate. Preserve the protected-memory control as a synthetic demonstration,
not a diagnosis of the actual logo-only result. No clipboard smoke test, repeated
inspector matrix, security reduction or unchanged native retry is required.

31AF is published at source `8d798ff` as prerelease `native-j716c-31af`.
Both actual URLs were downloaded and verified against Git: PASS (254936-byte
archive, nine files plus checksum inventory; 442368-byte candidate). Receipt:
`native/boot/attempt31af-publication-2026-10-25.json`.

## 2026-10-25 · M1 qualifies exact 31AF candidate offline

M1 reviewed `983cb84`: all 34 primary source pins PASS; 47 fresh focused methods,
fixture-generator self-test and one AArch64 compile-only object PASS. Archive
254936 bytes/52412ecf…738eda and candidate 442368 bytes/166bea74…d4951b verified
against Git before extraction. Actual recovered payload 91d2ce73…bfaa7c matches
M5 evidence; strict validator and full source-packager roundtrip PASS. Delivered
instruction-class walk covers 2052 boot bytes and confirms one pixel-store opcode.

Regenerated HTML/install/rollback equal archive; both bash-n PASS; clipboard smoke
absent. No production block or server started. Nonblocking note: primary inventory
omits layout.h; exact header separately verified against matching six-file M5
build-binding digest and pinned constants; supplemental SHA recorded in review.
M5 GNU-link/41-case QEMU/Apple-inspector/REA summaries reviewed, not locally rerun or
raw-capture reproduced. Reservation ownership is a hypothesis, not native proof.

27 closures/5978 listed checks/722 files and 732 prior ignored evidence files/
consumed receipts verify unchanged; client clean/pinned 57a9339. No source change,
restart, device/proxy/VM or settings action. Native 31AF install/entry/rollback/live
checks/Linux/SMP/GPU/performance NOT RUN. Ready for a separate human-started exact
install/one timed 30-second centered-marker observation/exact boot021 rollback/
Macintosh HD return/default sequence; no clipboard smoke or automatic retry.
Evidence: `native/boot/attempt31af-m1-offline-2026-10-25.md` and JSON.

**Decision:** Preserve frozen inventories and record the omitted header with
independent full-build binding/constant verification. Keep native reserved-memory
ownership and panel visibility unproven; do not turn offline PASS into a reboot.

## 2026-10-25 · Accept human authorization for exact 31AF native sequence

**Decision:** M1 `5352c07` OFFLINE_REVIEW_PASS satisfies the human's explicit
conditional instruction. Authorize one guarded lab-only install of the reviewed
442368-byte candidate `166bea74…d4951b`, one timed 30-second centered-marker
observation only after install/postcheck success, exact staged boot021 rollback,
and Macintosh HD return/default restoration. Preserve original Full/lab Permissive;
no security reduction, new volume or automatic retry. Record current approval
separately rather than rewriting frozen approval-pending package/review fields.

M5 final 34-pin and supplemental-header/artifact/staged-file/page checks PASS.
The omitted header remains closed for this candidate by supplemental pin and full
build binding. No new build or repeated suite is necessary. No host write or
restart occurred; current Startup Disk is unverified because computer-use returned
no usable original Settings window. M1 first serves only its reviewed page and
confirms readiness; then the human uses the established temporary lab/paired
Recovery flow. No M1 restart, proxy, clipboard smoke or redundant desktop query.
Both writes retain fresh guards. All physical phases remain NOT RUN; silence
would remain inconclusive, not proof of an Apple-only barrier.

Receipt: `native/boot/attempt31af-authorization-2026-10-25.json`.
Current handoff: `tools/m1n1-client/attempt31af-authorized-handoff.md`.

## 2026-10-26 · Pause silent boot variants after direct 31AF result

**Decision:** Record the human's successful-install/logo-only report without
inventing numeric exits, exact timing or native entry. macOS return is confirmed;
exact boot021 rollback/default restoration are explicitly unconfirmed. The
candidate install/observation is consumed; guide only the unfinished restoration
under the existing authorization. No new experiment is ready.

Original-source review identified remaining complete-image read dependencies,
unmeasured entry profiles and inaccessible refusal state. A new original wrapper
executes the unchanged released payload: 12 synthetic cases PASS (two paints,
ten missing-map status7 refusals), 48 unchanged before/after pairs independently
compared. This demonstrates diagnostic ambiguity, not the native cause. Retain
the initial zero-case VM setup error separately; corrected run completed normally.
Frozen sources and old receipts remain unchanged; no host boot/security changes.

Give relevant public maintainer assessments of an M5 Pro/Max firmware problem
real weight. Continue only bounded offline producer/entry investigation until a
qualified independent signal, matching positive control or reproducible resident
host makes a new restart informative. If a necessary state depends on unavailable
host source or vendor correction, mark native multicore blocked pending external
support. No claim that Apple alone is required and no near-term parity promise.
Current rationale: `research/post31af-assessment.md`; validation:
`research/post31af-qualification.json`; restoration follow-up:
`tools/m1n1-client/attempt31af-result-followup.md`.

## 2026-10-26 · 31AG reuses Asahi; qualify context before another restart

**Decision:** Continue in the existing Asahi-derived kernel/bootloader repository.
M4's published raw workflow supports our existing baseline; it is not a positive
control for the alternate resident ABI. Current upstream SMP/feature files equal
our installed source, so a blind upgrade or base-M4 register substitution is not
a newly qualified M5 startup fix. Firmware/model/version distinctions remain.

Fresh REA and independent 751-word verification distinguish collection kind from
context-derived protection profile, required monitor ranges and generic object
path selection. Do not infer a historical false Recovery profile from a standalone
inspector, rename metadata into owned RAM, override a private selector or invoke
an unqualified fatal routine. No safe independent native channel was found.

Original diagnostics (65 unit methods, three complete emulator controls) record
supported paint versus silent EL/ABI refusal and conditional range relationships.
They supply no new native image or acceptance. Add an independently reviewed
read-only selected-object reader based on public Asahi source to obtain a
configured-payload snapshot without an experimental reboot. Its one lab policy
display stays in memory, requires local administrator authentication and prints
only a match label. No security/default/host file write. A match is not historical
entry or complete restoration. Local result requested; otherwise remain pending.

M1 reviews only the new offline closure and reconciles existing31AF restoration;
no M1 restart/proxy, new candidate or automatic retry. Preparation changes no
macOS settings, volumes or security. Current handoff:
`tools/m1n1-client/attempt31ag-instructions.md`; facts/limits:
`research/native31ag-handoff.md`, `native/boot/attempt31ag/README.md`.

## 2026-11-12 · Resume offline work around public direct entry

**Decision:** qualify the public no-SPTM Mach-O/CTXR execution-window route,
keeping the newly corrected 27.3 raw route as a comparison. Neither is another
31AF resident observer or a macOS-hosted Linux VM. Keep Omarchy, the existing M1
transport and verified two-stage root-transfer design; replace loader/kernel/DT/
modules coherently. Do not point the old one-core launcher at a new Aura binary.

**Evidence:** Apple now publishes the raw SMP fix. A November11 operator reports
18-core J716c RAM Linux on27.2.1 with public source pins. Its exact CDC patch,
padded artifact/configuration and performance evidence remain missing. Public
wrapper and installer padding code make offline engineering feasible. Parent
confirmed both version plists still26.6.2. Three synthetic format cases and two
expected input refusals PASS in an isolated VM; read-only kmutil inspect derives
kcbz=0. Those results do not prove native acceptance or executable confinement.

**Consequences:** no host/security/volume/firmware write or new restart is
authorized by this research. Keep Macintosh HD and the unresolved prior restore
state. Review lab CTRR restoration and global firmware implications explicitly
before a physical request. Qualify per-core work, memory, control/SSH and then
the matching GPU stack; power/suspend and macOS-class performance stay separate
measurements. Design and receipt: `research/m5-boot-route-2026-11-12.md`,
`research/m5-route-2026-11-12-format-check.json`, job093.

## 2026-11-12 · 31AH source-pair build; offline artifact review before native proposal

**Decision:** reuse the exact public Aura/Linux source pair from the J716c
operator report and maintain an unchanged Aura baseline beside a separately
labelled original USB2 experiment. Use a reconstructed conservative 16 KiB
kernel configuration, retaining the eighteen distinct CPU nodes. Disable SEP
and keep storage modules outside the diagnostic RAM root. Remove the publisher's
per-unit DROM from the exported DT. Do not transplant the old one-core launcher.

**Evidence:** both loader variants and the full kernel compile. Final real
padded objects pass Apple's read-only parser with all fourteen properties and
kcbz zero. 138 unit methods and six C policy assertions pass. Actual new Image
and local diagnostic root pass a four-vCPU generic VM control with sixty seconds
of liveness. This tests software controls, not native M5 startup or performance.

**Consequences:** push source, hashes, sanitized results and M1 offline review
instructions. Keep the compiled 64-file review tar as a local-user handoff; no
public binary Release. The tested static glibc diagnostic/root stay private
pending libc source/relink closure. M1 can review the webcam/timeline procedure
without camera access or a restart. No new Apple REA query is necessary to
compile public sources; earlier qualified handoff findings retain their scope.
Firmware pairing, Linux host-only USB, exact lab restoration/CTRR requirements
and old restoration uncertainty must be addressed before a separately approved
native sequence. No host, firmware, security, volume or default change occurred.

## 2026-11-13 · M1 verifies 31AH; qualify the direct route before reboot

**Decision:** OFFLINE_REVIEW_PASS_NATIVE_HOLD on ba3687c. Continue the coherent
Aura/CTXR source pair; do not transplant the raw launcher or restart yet.

**Evidence:** 41 pins/114 fresh methods and the actual 64-member archive PASS;
actual padded layouts/preserved slots/zero padding, static kernel/config/18-CPU
DT and eleven recipe bindings PASS. M5 generic-VM/build/parser records reviewed,
not independently rerun. External J716c source pins match but firmware and the
unpublished CDC/config differ. Readiness is not implied by static integrity.

**Consequences:** M5 owns local pairing, exact loader/control/root and full lab
CTRR/object restoration proposal. First future test should be a bounded RAM
CPU/checksum/liveness diagnostic before desktop/performance work. Old 31AF
restoration/default still require human reconciliation. No new authorization,
physical action, camera activation or firmware update follows. Preserve original
dirty status notes via isolated review; frozen sources/consumed receipts untouched.
Report: native/boot/attempt31ah-m1-offline-2026-11-13.md and JSON.

## 2026-11-13 · 31AI self-contained baseline before native authorization

**Decision:** choose unchanged baseline Aura with exact inline kernel/DT/root
for independent M1 offline review. Avoid an unqualified proxy/USB gadget
prerequisite for the first physical CPU diagnostic. Keep a later bounded,
human-observed RAM test conditional on current-state reconciliation, complete
lab CTRR/object/default restoration and a separate concrete authorization.

**Evidence:** final real Mach-O passes trusted read-only Apple inspection;
eight compiled public parser/policy controls pass with hardware hooks mocked.
Original strict builders/readers/refusal suites and actual two-file review
pass; fresh collector object relinks byte-identically and passes normal/stall
controls. REA's two new queries have 73 independently consistent words, but no
entry-EL or transitive behavior qualification. Version recognition is not
runtime pairing proof and a version difference alone does not require an update.

**Consequences:** publish original source, hashes, sanitized evidence and M1
instructions. Transfer two compressed files locally, no public binary Release
while full libc source/notice closure is incomplete. Human Macintosh HD return
does not prove lab rollback/default. Fixed reader identifies EXACT_31AF in the
current lab payload, with opaque optional IM4P metadata; boot021 is not currently
selected. Keep exact payload comparison separate from wrapper authenticity,
policy and completed restoration. No new
security-mode loop, firmware/settings/install/camera/restart action. Preserve
old frozen files and consumed authorizations; keep M1's unfinished work intact.

## 2026-11-13 · M1 31AI consistency passes; procedure and physical proof stay separate

**Decision:** OFFLINE_REVIEW_PASS_NATIVE_HOLD on 8f53ebf. Continue the autonomous
unchanged-baseline Aura diagnostic; no USB upload or Linux gadget prerequisite
for its screen-observed payload. Do not restart or infer authorization.

**Evidence:** 41 frozen/46 new pins, 221 fresh methods and exact two-file intake
PASS; actual public Aura26 selected blobs match. All embedded artifacts and
strict root/layout relationships verify. M5 parser/relink/VM/REA results reviewed,
not rerun. Its observed current contained lab payload is EXACT_31AF, not boot021;
wrapper/policy/default/restoration remain distinct and unconfirmed.

**Consequences:** M5 completes concrete lab install/restoration/readback and
actual pairing/stop plan before independent review and separate approval. The
current eight-MiB old-reference metadata reader is not the future candidate
postcondition adapter. A separate ten-second silent external-camera readability
test was proposed to the human; camera not opened in this review. Preserve
original dirty notes, frozen inventories and consumed receipts; native NOT RUN.
Evidence: native/boot/attempt31ai-m1-offline-2026-11-13.md and JSON.

## 2026-11-13 · Separate camera capture from native boot control

**Decision:** implement the human-requested local preview/recorder as original
AppKit/AVFoundation source, with a fresh frame check for each clip and no boot
integration. Camera bounds may cover preparation plus observation but never
extend the independent physical M5 stop deadline. No microphone input or network
upload; inspect actual saved audio/video tracks before reporting a recorded clip.

**Evidence:** final local compile/signature, pure policy and three output-path
checks PASS; camera and actual recording NOT RUN. Native31AI/restoration gates
remain unchanged. Preserve media under ignored build, frozen inventories and
consumed receipts. Next is one human-started ten-second macOS-only readability
check; camera movement still needs human review, not an inferred automatic pass.
Source: tools/m1n1-client/camera/; receipt:
native/boot/camera-recorder-offline-2026-11-13.json.

## 2026-11-13 — Camera calibration and preview zoom

Inspected the human-made local clip: 1920x1080, nominal 30 fps, 9.066 seconds,
one video track and zero audio tracks. The receipt records a capture-error flag
without its cause; ten full seconds are not claimed. Framing is too wide to
qualify small boot text. Media and derived frames remain private and ignored.

Added preview-only 1/1.5/2/3x zoom and pan. Final build PASS; actual 2x preview
disables framing approval, returning to 1x leaves approval unchecked. Camera
closed afterward; no new clip started by the agent. Zoom adds no captured detail.
Synthetic target includes corner labels and small text. Fixed-page server local
byte comparison and unknown-path 404 PASS; M5 reachability failed, cause Unknown.
Server stopped; target selected in Finder for human AirDrop/local-browser use.
Final positioning and text readability remain PENDING. Native31AI HOLD; no restart,
USB/proxy, Recovery, security or volume action. Frozen 31AH/31AI pins unchanged.

### Follow-up camera preview

Follow-up live preview: the synthetic target is visible on M5, but text remains
visibly blurred and the display occupies about half the frame height. Readability
is NOT QUALIFIED. Requested closer, centered positioning and full-screen target.
Preview remains open for adjustment; framing unchecked and recording OFF.

## 2026-11-13 — Preserve measured camera qualification limits

One agent-operated, human-requested ten-second quality test saved 9.867 seconds
at 1920x1080, nominal 15 fps, one video track and zero audio tracks. Receipt
reports no capture error or interruption. Frames at 1/5/8 seconds inspected:
all four target corners and bottom margin visible, framing stable in those frames;
24/16 px samples readable, 12 px largely readable, 6/8 px exact characters not
qualified. Reflections remain on the left. This is partial text qualification,
not proof that every native console message or rapid scroll will be recoverable.
Preview closed automatically; no recording/camera session remains open. Keep
current physical position as a baseline, reduce reflections and recheck after
any move. A brighter boot display remains untested. Clip/frames stay private.
31AH41/31AI46 source pins PASS unchanged. No restart, native boot, USB/proxy,
Recovery, security or volume action; native31AI remains HOLD.

## 2026-11-13 — Carry camera limits into the next M5 diagnostic proposal

**Decision:** use the existing external-camera workflow with fresh framing and
actual recording confirmation before any separately approved boot. Favor readable
moderate-size key milestones in new original diagnostic code, without changing
frozen experiments or their timing/stop rules. Fine text and rapid scrolling
remain unqualified; camera silence stays inconclusive.

**Human report:** display appeared fairly dim at a described second-highest
brightness setting, unmeasured. Native brightness persistence/control and exposure
are Unknown. Keep this risk in the next plan; no retest requested now. M5 resumes
its next offline analysis/proposal, not an automatically authorized physical boot.
Handoff: tools/m1n1-client/camera/m5-recording-handoff.md. No new capture, restart,
brightness code, hardware/settings write or native/live operation in this update.

## 2026-11-13 · Avoid an extra raw boot; finish a finite 31AJ transaction

**Decision:** continue offline toward one informative native RAM diagnostic.
Start the new transaction from the measured contained 31AF payload; final raw
boot021 is completion of the intended restoration. Do not invent a prior raw021
baseline to reuse the frozen assertion model or add a separate raw boot merely
to satisfy it. Preserve all older sources, pins and consumed approvals.

**Evidence:** M1's 221 methods/two-file PASS closes artifact integrity; its silent
quality clip supports partial text only. The existing collector has useful CPU,
timer and RAM logic but tiny font/dense summaries need a new readable variant.
The old eight-MiB adapter cannot verify the large candidate. Apple's bputil
manual documents -n as recreating LocalPolicy, so the public -nc example cannot
be claimed to preserve unrelated lab fields.

**Consequences:** prepare new readback/procedure/profile and focused refusal
tests, with explicit final policy/object/default postconditions and one-paste
phases. Native runtime assumptions are measured questions once that concrete
recovery path is ready; no blind firmware update. Follow physical SMP/RAM with
DVFS/performance, networking/storage, matching GPU/Omarchy and efficiency/device
validation. No new camera session, host setting or restart. Plan:
native/boot/attempt31aj-plan.md. New payload primitive remains offline only.

## 2026-11-13 — Accept 31AJ component PASS within its offline scope

M1 independently reviewed 2dd9948: seven pins and 36 new synthetic methods PASS;
no actionable component issue. Keep UNKNOWN/identity separate from selection,
authenticity, restoration and authorization; future callers must not treat exit
zero alone as a postcondition. Reuse old integrity and camera evidence. M5 owns
completion of the real Recovery readback and actual-31AF transaction/restoration,
then readable repinned diagnostics. No restart ready or physical action follows.
Evidence: native/boot/attempt31aj-m1-component-review-2026-11-13.md and JSON.

## 2026-11-13 — Hold 31AJ complete-kit closure on receiving-machine reproduction

M1 reviewed d7a93a9. All four delivered artifacts, actual intake/materialization,
247 focused methods and 9263 display sanitizer assertions PASS. Both inert blocks
and HTML match M5's published hashes; shell syntax PASS. The source inventory's
line56 requires an ignored untracked producer executable absent on M1, so actual
page preparation refuses. Do not bypass the gate, edit frozen evidence or copy
an extra executable to force success. M5 publishes a portable inventory and new
preparation receipt; reuse unchanged checks and reverify exact closure/pages.
Original notes, old pins and delivery preserved. All physical operations NOT RUN;
native HOLD. Evidence: native/boot/attempt31aj-kit-m1-review-2026-11-13.md and JSON.

## 2026-11-14 — Close the portable-source blocker and reuse unchanged review

M1 verified 4cddd22: all62 tracked pins, all56 retained bindings,23 adapter
methods and actual exact-page preparation/socket-free verification PASS. All
four reviewed output hashes are identical and both shell syntax checks pass.
Reuse the 247-method/artifact review; no binary rebuild/resend or camera retest.
Staging is user-reported successful, not independently rerun; preserve the lab
kit. Start bounded serving only for the human-ready separately authorized
Recovery visit. Page readiness does not authorize enrollment, Startup Disk or
native/restoration operations. No restart/live action. Evidence:
native/boot/attempt31aj-portable-m1-review-2026-11-14.md and JSON.

## 2026-11-14 — Continue the already authorized transaction into paired Recovery

M1 reads 5ce6841 and explicit authorization481be75; no repeated approval or
extra desktop query. Human is at startup Options; guide paired Recovery and
verified page first, with camera off. No install/native/restore result inferred.
Fresh isolated reporting checkout preserves the earlier serving workspace's
unfinished notes and active server. Current62 source pins remain exact.
