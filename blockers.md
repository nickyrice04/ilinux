# Blockers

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

### M1 — Omarchy speaker tone remains open, December 5

The owner reports normal sound in macOS. Matched-level listening and
measurements of Omarchy's voicing and limiting remain open. The source of
the Omarchy bass rattle is unknown.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 rattle follow-up, December 5

The restored −15 dB profile awaits the owner's same-clip comparison.
The physical or signal cause of the reported rattle remains unknown.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 additional speaker gain, December 5

The live −12 dB gain profile passed a protected desktop stream check.
Subjective loudness and persistence after reboot remain open.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 capped normal audio works this boot, December 5

The owner heard YouTube and requested gain adjustments. The final
adjustment passed the live protection check at 100%. Separate comfort
feedback for that adjustment and persistence across reboot remain open.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 capped playback qualification, December 5

The installed `on` command still requires the full standard ladder.
The capped preview needs a live graph path and its own qualification,
including restart refusal and an ordinary-media listening check.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 speaker ladder stopped at owner's loudness limit, December 5

The louder fourth level and ordinary playback remain unqualified.
The owner wants future listening checks capped at or below the third
level, with a lower practical target.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 quiet and cutout speaker stages passed, December 5

The quiet and cutout stages passed. The four-step ladder remains pending
the owner's listening cue.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 silent speaker stages passed, December 5

The silent speaker stages passed. The audible checks await confirmation
that the owner is listening at the M5.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 runtime and LAN checks, December 5

The internal display works with Apple DRM. The notch switch and HDMI
remain unverified or unavailable. Speaker playback remains locked.
The sleep readiness pass leaves suspend and standalone boot untested.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — post-update v9.1 SSD handoff, December 5

The post-update SSD handoff passed. The console still needs to confirm
Omarchy is running and verify the v9.1 runtime behavior.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 update applied, December 5

The v9.1 update applied. Runtime checks await the post-update boot.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — initial v9.1 sitting SSD handoff confirmed, December 5

The initial USB transfer is confirmed. The v9.1 update and next boot
still require the owner's installed Omarchy console.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting SSD image verified, December 5

The image intake is complete. The first boot still requires the
controller-ready cue from the new selection of iLinux Boot Lab.
Handoff in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting preflight, December 5

The v9.1 sitting needs a live verified Stage 2 image from the installed
EFI partition. The initial USB-ready cue arrived before image intake.
The owner has the Macintosh HD read-only copy instructions.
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

The owner approved the standalone Lab boot test. The M5 private Stage 1
build and staged rollback object still require local verification before
enrollment.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD home persistence verified, December 3

Home-file persistence is verified. Standalone SSD boot awaits the Lab
Stage 1 enrollment and a boot without M1.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — Omarchy returned after v9 persistence reboot, December 3

The second USB handoff and desktop return are confirmed. The
post-reboot marker and home mount still require the owner's console.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence image verified, December 3

The persistence image passed live verification. Home-file survival still
requires the next USB-assisted boot and an owner console check.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence marker ready, December 3

The first marker-session upload hit a host dependency error. The corrected
intake is available, and the live upload is pending.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD performance measured, December 3

Per-write sync reached 1.2–2.2% of macOS IOPS in this benchmark. Filesystem
and durability semantics differ, and the cause remains open. Reboot
persistence and a standalone Stage 1 boot remain unverified.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 first SSD boot verified, December 3

The first SSD root mount is confirmed. SSD speed, persistence across a
reboot and boot without M1 remain untested.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD boot image handed off, December 3

The first SSD boot has reached the USB handoff. Verification of the btrfs
root mount awaits the M5 console.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 thermal qualification complete, December 3

Internal-speaker playback remains blocked because the guard's mixer scan
omits the inactive protection control. USB Ethernet and display handoff
remain open. The first SSD boot awaits the owner's USB-ready signal.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 Wi-Fi measured and thermal run started, December 3

Speaker validation stops because default amixer omits the inactive lease
control from enumeration. A direct read shows value 0. Thermal results
and a fresh private SSD boot image are pending.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 GPU report and time display, December 3

The GPU benchmark completed with hardware acceleration. Display handoff
remains open. The owner deferred the clock check. The SSD image must be
received again before the SSD boot.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 camera preview confirmed, December 3

Camera streaming works and the post-stream tuning row reported OK. Noise
remains. A matched-light comparison has yet to run.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 wired headphone playback passed, December 3

Wired headphone playback passed. Camera image quality and tuning, speaker
validation and other remaining v9 checks are open.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — private SSD image verified, RAM tests continue, December 3

The Stage 2 transfer-to-M1 check is closed. The first SSD boot awaits the
remaining RAM-session checks and owner cue. Display and Ethernet leads remain open.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 boot copy and power check confirmed, December 3

The first installed-system boot still needs the private Stage 2 handoff.
The RAM session remains available. Panel brightness, notch, HDMI and
Ethernet stay open in this run.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD install reported successful, December 3

The SSD install result is owner-confirmed. The private boot copy and a
boot of the installed system still need verification. V9 display fallback
and Ethernet enumeration remain open.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — owner approved v9 SSD installation, December 3

The SSD write approval is in. Native install output is pending. Ethernet
has no NetworkManager interface and the reconnect raised no USB events.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — M5 SSD dry run passed, December 3

The native SSD dry-run check is closed. The write step awaits explicit
owner approval. Ethernet is absent from NetworkManager in this boot. The
owner reported no USB sysfs entries. The hotplug event check is pending.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — first v9 desktop report, December 3

The v9 boot used simple-framebuffer. Panel backlight, notch switch and
HDMI connector were absent. Ethernet failed by owner report, with link
state and adapter detection pending. SSD dry-run output is pending.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD kit handed off to M5, December 3

USB1 v9 transfer is complete. Native desktop and SSD visibility remain
open. SSD writes and Stage 1 enrollment remain pending.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 kit verified for first boot, December 3

The v9 file-transfer and offline preflight blockers are closed. First
native v9 boot and the SSD installer's dry run are pending. The SSD-boot
private image is expected only after the install succeeds.
Evidence: native/boot/26b131-v9-m1-offline-2026-12-03.md.

### M1 — v9 source intake, December 3

M1 lacks the final v9 base and kits. The SSD-install preflight refused. The
image-tool suite also needs the pinned storbench file inside the SSD kit.
The SSD-boot private image is expected only after a successful install.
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

V8 fullscreen clipping, noisy camera capture, silent wired headphones,
external display detection and keyboard illumination remain open. Speaker
playback depends on adding speaker protection to Linux. The handoff also
records the Wi-Fi and thermal questions.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md#macintosh-hd-handoff-for-the-m5-agent.

### M1 — v8 fullscreen camera housing, December 2

V8 clears the top bar center. Fullscreen browser content still reaches behind
the camera housing. The target M5 safe-area measurement and a fullscreen
geometry fix remain open.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 thermal qualification complete, December 2

Thermal qualification collection is complete. The 18-thread FMA result reached
88.6% of the macOS reference, and the single-thread run reached a 24.5 °C
higher peak at similar throughput. These runs leave thermal tuning open.
Macintosh HD return was pending at collection.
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
latest native observation; normal Macintosh HD return remains pending.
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

### December 1 · Secondary cores: likely blocked by the Lab's Kernel CTRR policy

The 17 failed starts match the upstream description of a boot object enrolled with Kernel CTRR on. The correction is one Lab Recovery visit and needs the owner's approval. The trace run's zero secondary marks are consistent with it: the first hook's store lands in the protected image. Two things stay Unknown until the corrected Lab boots: the CTRR_D bounds on this Mac, and whether Stage 2's heap probe completes on T6050. [Details](native/boot/26b131-usb1-kernel-ctrr.md)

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

### M1 — USB1 approval gate closed; physical result/readback outstanding, December 1

Owner approves one Lab-only enrollment, paired-Recovery/Reduced/default steps
and Macintosh HD return/readback. No repeat approval needed within that scope.
Guarded writer result, exact installed identity/policies and default return
remain unobserved. No Linux trial follows before readback and separate release.
Authorization: native/boot/26b131-usb1-enrollment-authorization-2026-12-01.json.

### M1 — Staging reported successful; enrollment approval/readback remain, December 1

The v3 success marker is human-reported, resolving the prior staging stop at
that evidence level. Exact enrollment page is ready. Explicit owner approval
for Lab boot-policy/enrollment is pending; later exact installed identity,
policies and Macintosh HD/default return remain required. No native cue.
Evidence: native/boot/26b131-usb1-stock-v3-staged-m1-2026-12-01.json.

### M1 — UUID helper defect repaired offline; v3 target result pending, December 1

V2 reaches publication but dyld rejects absent LC_UUID. Builder now retains and
checks UUID, actual local no-write launches PASS; target no-write probe precedes
Lab scratch/copy. New kit/full original fixture checks PASS, original C logic
unchanged. Local macOS 26.0.1 acceptance is not M5 26B131 publication proof.
Owner stays Lab for requested v3 ZIP; no extra return/restart prerequisite.
Enrollment/readback/native remain pending. Report:
native/boot/26b131-usb1-stock-v3-m1-repair-2026-12-01.md and v3 receipt.

### M1 — USB1 v2 closes offline snapshot gap; stock staging unobserved, December 1

New source uses mounted root and explicit running snapshot UUID/name in one row.
Changed fixtures/regression and exact private replacement/page checks PASS. No
actionable offline blocker found in changed scope. Real running-Lab staging is
still untested; first refusal stops. Enrollment, exact readback and separate
native release remain required. Unchanged suites/M5 probes are attributed, no
M1 target query. Evidence: native/boot/26b131-usb1-stock-v2-m1-ready-2026-12-01.json.

### M1 — Root status succeeds; snapshot binding repair still required, December 1

Mounted-root listSnapshots without plist flag returns human-reported 0. This
does not qualify the required plist schema or running-snapshot identifier/member
binding. M5 must repair the stager and mock and regenerate pins; no live bypass.
Macintosh HD desktop/default return confirmed by owner; independent state check
remains M5 work. USB1 enrollment/native NOT RUN, old pages closed. Follow-up:
native/boot/26b131-usb1-stock-return-m1-2026-12-01.md and JSON.

### M1 — Stock snapshot argument needs real-environment qualification, December 1

Underlying-System listSnapshots call fails -69854 because mounted target is
required. Mock allows the same call with empty System mount point. Qualify
mounted-root query and actual snapshot identifier/membership, add error fixture,
and regenerate stock-kit/archive/copy pins before another proposal. No bypass
or retry; USB1 enrollment/native NOT RUN. Evidence:
native/boot/26b131-usb1-stock-refusal-m1-2026-12-01.md and JSON.

### M1 — USB1 delivery gap closed; physical phases outstanding, December 1

Private outer bundle and both inner files now verified, including image and
script/source bindings. Pages reachable. Owner's stock Lab return, staging,
enrollment, exact readback and separate native release remain unobserved.
No Linux cue follows from delivery verification. Evidence:
native/boot/26b131-usb1-m1-delivery-ready-2026-12-01.json.

### M1 — Private USB1 transfer required before stock-return cue, December 1

Exact copy pages/writer are ready. USB1-for-M1.zip and both expected inner files
are not received/verified on M1. d9d8324 explicitly requires availability before
shutdown. No repeat suite, enrollment or physical USB begins to fill this gap.
Evidence: native/boot/26b131-usb1-m1-preparation-2026-12-01.json.

### M1 — USB route needs completed integration/workflow, December 1

Source identities pass. Target package/DT not available on M1; M5 retains replay
and storage exclusions. Sender temporarily removes serial timeout; final runner
needs tested outer deadline. Header/BootArgs readback is not a full staged digest.
Job099 default inventory remains old Stage 1. Publish new-pair manifest, J716c
integration and environment-specific Lab stager/readback before physical cue.
Evidence: native/boot/26b131-community-usb-m1-review-2026-12-01.md and JSON.

### M1 — RAM2 secondary-start return unobserved, December 1

Step 10 is before smp_start_secondaries; neither step-11 return label is captured.
Stable framebuffer does not prove a running system or started cores. Investigate
marker return/SMP/visible-return interval offline; fault source remains Unknown.
Linux and CPU/RAM results unconfirmed/unmeasured. Human Macintosh HD/default
confirmed; independent return state pending M5. Compare reported working J716c
path and document necessary differences before another proposal. Result:
native/boot/26b131-ram2-native-m1-2026-12-01-result.md and JSON.

### M1 — RAM2 installed-image/default qualification outstanding, December 1

Writer-finished and Macintosh HD desktop/default are human-reported; completion
does not qualify selected RAM2 or final policies. M5 must independently verify
exact RAM2 (length equals RAM1), Original Full/Lab Permissive/CTRR Enabled and
saved Macintosh HD default before any native cue. No retry requested; server
closed. Result: native/boot/26b131-ram2-enrollment-m1-2026-12-01-result.md and JSON.

### M1 — RAM2 page ready; result and exact readback outstanding, December 1

Reviewed one-line RAM2 copy transport active at explicit owner request. Current
M5 stock/staging/policy readiness attributed to the owner's M5-directed visit,
not a new M1 live query or visible main release. Guarded enrollment result and
exact installed/default readback remain outstanding. No native boot cue.
Evidence: native/boot/26b131-ram2-m1-page-ready-2026-12-01.json.

### M1 — Stock boot reported; final stock/readback gates remain, December 1

Human reports Lab 26B131 boot and Macintosh HD desktop/default return. Lab Full
change reported, but final both-Full/custom-reference-absent and saved-default
qualification still needs M5. RAM2 staging/enrollment/readback/native not run;
no new physical cue follows. Evidence:
native/boot/26b131-stock-lab-return-m1-2026-12-01.md and JSON.

### M5 — RAM2 review accepted and stock Lab return prepared, December 1

M1 offline review passed. Remaining native prerequisites are the stock Lab return, subsequent RAM2 staging/enrollment, and exact installed readback. The stock return can proceed independently of the M1 copy page. [Stock-return handoff](tools/m1n1-client/26b131-ram2-stock-return.md)

### M1 — RAM2 offline scope passes; native diagnosis/stock closure remain, December 1

No actionable source/transport issue in ce6cabf review. The writable config
repair is supported offline; its relevance to the native reset is unproved.
Live mappings/heap/hardware state and later Linux execution remain unknown.
M5 private runtime/candidate evidence attributed. Stock-Lab return, distinct
RAM2 release/enrollment/readback and a separate native cue remain outstanding.
Evidence: native/boot/26b131-ram2-m1-offline-2026-12-01.md and JSON.

### M5 — RAM2 is built, native handoff is still unobserved, November 30

The CPU/RAM collector has yet to report on this installed path. Original Full, exact Lab RAM1 and the restored original startup default have been confirmed. The stock Lab return, a RAM2-specific enrollment/readback and an independent M1 review are outstanding. [RAM2 handoff](tools/m1n1-client/26b131-ram2-review.md)

### M1 — Failure after visible Aura entry; reset source Unknown, November 30

Native RAM1 reaches the board-bound AURA ENTRY marker, but repeats five entry
displays and ends at Apple's selected-disk reinstall warning. No readable later
stop or Linux milestone; no CPU/RAM/performance result. Firmware/watchdog versus
Aura/payload failure remains unproved. Human desktop return reported; M5 must
verify post-test saved default/state and decide reviewed stock-Lab closure.
Further Lab selections held. Evidence:
native/boot/26b131-ram1-native-m1-2026-11-30-result.md and JSON.

### M1 — RAM1 enrollment/readback gates reported passed; capture pending, November 30

M5 reports exact selected RAM1, Original Full/Lab Permissive/CTRR Enabled and
independently saved Macintosh HD default. M1 verifier fixtures PASS; no actionable
offline issue. Fresh camera framing/actual recording, external-storage removal
and independent 120-second timer remain before a single owner-started boot cue.
Native NOT RUN. Evidence: native/boot/26b131-ram1-native-m1-review-2026-11-30.json.

### M5 — Macintosh HD default verified; RAM1 native test ready, November 30

After owner selection, System Settings showed Macintosh HD and the independent
saved-device read matched only the Original installation. The installed RAM1
and policy readback also passed. M1 may prepare the camera and timer for the
single owner-started Lab test. Native execution remains NOT RUN.
[M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M5 — Installed RAM1 readback passed, November 30

Installed RAM1 and policy readback passed. The saved default was still Lab on intake. Verify its restoration before the first timed test. Native Aura entry, Linux, per-core workers and memory remain unmeasured. [M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M1 — RAM1 writer completed; selected-image/default gates remain, November 30

V3 passed its guard and Apple writer in the human photo. Macintosh HD desktop
return is confirmed; selected RAM1 identity, final Original Full/Lab Permissive/
CTRR Enabled and saved Macintosh HD default still require independent M5 checks.
No firmware entry/Linux/CPU/RAM result follows from writer success. Result:
native/boot/26b131-ram1-v3-recovery-m1-2026-11-30-result.md and JSON.

### M1 — RAM1 v3 offline review has no actionable blocker, November 30

V3 source and transport checks PASS; fresh restricted copy page verified. Native
enrollment remains pending. A successful writer alone does not admit a Linux
boot: exact selected RAM1, Original Full, Lab Permissive/CTRR Enabled and saved
Macintosh HD default need independent verification. Recording remains off.
Evidence: native/boot/26b131-ram1-v3-m1-ready-2026-11-30.md and JSON.

### M5 — RAM1 v3 enrollment prepared, November 30

The v3 parser repair is tested offline. Its next native milestone is enrollment, followed by exact selected-image readback. The saved startup default still pointed to the Lab after the owner returned to Macintosh HD. [M1 handoff](tools/m1n1-client/26b131-ram1-v3-enrollment.md)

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

The prior Recovery environment, target pairing and exact reason for refusal remain unknown. The installed Lab formatter uses a padded OS-type label that the old guard missed. Native RAM1 CPU and RAM remain untested. [Recovery handoff](tools/m1n1-client/26b131-ram1-pairing-observation.md)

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

### M5 — RAM1 v2 Recovery trial, November 30

M1 review and desktop preflight passed. Recovery HTTPS, pairing and the
Apple writer remain native observations. A separate Linux observation needs
exact selected-payload readback with Macintosh HD Full and saved as default.
See [the v2 retry handoff](tools/m1n1-client/26b131-j716c-ram1-v2-retry.md).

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

### M5 — RAM1 Recovery policy refusal, November 30

Actual policy output from the refused Recovery session was not captured. The
owner's desktop read verified Macintosh HD Full, Lab Reduced and an absent Lab
custom reference. The reader classified Lab CTRR as unknown. The parser repair is qualified
offline only. Native enrollment and boot remain on hold pending review. See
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

### M5 — RAM1 authorization and live checks, November 30

The stock Lab preflight needs local administrator authentication.
Exact private-file staging, Lab enrollment, Startup Disk changes, test and
Lab stock recovery are held for owner scope approval. The Macintosh HD
return is already observed. Post-enrollment Lab Full Security eligibility
and selected-reference clearance require a native observation.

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

### M5 — RAM1 native gates after the offline fileset build, November 30

The integrated fileset and diagnostic DT gate passed. Remaining native
questions include candidate admission, actual Lab OS-loader identity, frame
readability, manual return under the new Lab enrollment, CPU and RAM behavior.
Review the exact artifact and rescue procedure before any approval request.
Native automatic recovery and the boot021 fallback are unverified.
[RAM1 proposal](native/boot/26b131-j716c-ram1.md).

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

### M5 — Native inline restart remains on hold, November 30

The stock Lab boots and the older custom reference is absent. Remaining
gates are the integrated 9da inline fileset and runtime DT handoff, readable
native markers, a qualified manual return plan for the new enrollment, and
fresh owner approval. Lab OS-loader and graphics firmware observations are
still pending. boot021 functionality after the refresh remains unverified.
[Native test gates](native/boot/26b131-j716c-inline-next.md).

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

### M5 — 31AY build blockers cleared; deployment still held, November 16

Exact-board community kernel/Aura/Mesa sources compile; 18 static CPUs and all
1,749 modules validate. These builds do not establish native hardware/parity.
The four unchanged Mesa test failures are stale BLIT assertions; a separate
test-only CPU-transfer correction passes 179/179 without driver changes.

Remaining concrete work before a new boot proposal:

- Qualify an Apple installer refresh of existing Lab to 27.2.1/26B131, matching
  selected OS firmware/GPU/DCP/Recovery, shared firmware effects and rescue.
  Public Apple availability is confirmed; installer/TSS signing is not. The
  inspected automatic community update executor is unfinished/excludes this pin.
- Generic Stage1 is factory-blank proxy mode. Qualify matched Aura RAM upload
  or direct composite; Lab APFS Data is not a FAT ESP. No partition change implied.
- Build the usable Omarchy root with matching modules/native packages. Research
  Mesa DESTDIR excludes X11/GLX/GLVND packaging; do not install it blindly.
- Integrate/test pre-Linux watchdog arming, finite pre-open feeding, sole Linux
  owner and authenticated lease; pure lease decisions are not physical recovery.
- Qualify real ALPM hooks, runtime DT/local firmware gates, fresh AX bindings,
  manual Original return and boot021 function on the new baseline, then obtain
  approval for that concrete deployment. Never rebase/replay old consumed state.

No new firmware, boot/security/volume/default action; Original Full retained.
No restart cue. See native/boot/attempt31ay-plan.md and the 31AY component records.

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

### Current — 31AR implementation complete; physical qualification pending, November 15

The missing transaction controller is implemented and tested offline. It now
owns Preboot RO-to-RW transitions, durable private state/markers, stable target
binding, fixed lab writes, readback and independent boot021 rollback. This
clears a software-preparation blocker, not a firmware, native SMP or performance
qualification. See native/boot/attempt31ar-verification.json and the M1 handoff.

Remaining before a restart cue: M1 review, exact new helper/profile delivery,
new lab kit staging, independently accessible install/restore pages and the
separate physical scope. Actual APFS RW behavior and Apple writes remain
unobserved for 31AR. Boot021 restoration is OUTSTANDING. Preserve all existing
state on any refusal; no retry, forced mount or relaxation of Original Full.

Public shared T6050/J716c code provides further software leads; there is no
new evidence here establishing an Apple-only hard stop. The J714s report uses
newer firmware and cannot qualify our 26.6.2/25G83 lab or its eighteen cores.

### M5 — admission gate cleared; managed write transaction is the next software work, November 15

31AP actual initial-admission/ROcleanup PASS and Originalreturn confirmed.
No further parser-only or routine mode check is needed. New full key-bound
helper component passes18normal/18sanitized/independent controls, but it is not
a complete boot package. AP ends with Preboot unmounted; oldfullcollector
requires a mounted view, and readonlymount cannot be assumed writable tokmutil.

Implement explicit ownedRO→verifiedRW session, durable private baseline/attempt
state, stable cross-visit target commitments, readback and cleanup gates before
a lab install/oneboot/rollback proposal. Automaticmount/upgrade is unqualified;
do not use oldshell or diagnostic-onlyAPbinary. No evidence this software work
requires an Apple firmware release. ActualAura/Linuxentry/all18cores/performance
remain untested by this route. Original Full unchanged, boot021 OUTSTANDING.
M1componentreview only; no staging or restart ready.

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

### M5 — 31AP staged/default ready; waiting only for live source-profile page, November 15

Source/code review passed, exact target kit owner-staged, temporary LAB default
and current ORIGINAL verified. M1's missing local helper is no longer a page
dependency: independently reviewed source-only adapter generates exact public-
profile-bound HTML, original server validates it, target rechecks staged bytes.
No binary delivery is claimed or required for this route. No more transfer,
rebuild, old-suite rerun or routine mode query is needed.

M1 must prepare/check/start exact new31AP page and provide its complete private
URL before M5's shutdown cue. Actual pairedRecovery/security/object admission
and mount/cleanup remain untested31AP; do not boot old lab tile or auto-install.
Original Full unchanged; boot021 restoration OUTSTANDING. Authorized handoff:
tools/m1n1-client/attempt31ap-authorized-instructions.md.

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

### M5 — 31AP has no known offline blocker; physical admission still untested, November 15

Both actual desktop policies pass the fixed parser, and complete synthetic
Recovery admission+cleanup now pass with genuine own31AF identity.34 focused
new methods plus same19 sanitizer methods and independent audit PASS. Exact
140-source clean-export page integration passes. Known scratch-prefix mismatch
was fixed without changing the successful engine. No extra desktop probe needed.

Next dependency is M1 focused offline review and, if absent there, private tiny
helper/profile transfer. Actual paired1TR, current guarded security, real derived
selected-file readability and stable physical rereads remain untested. One later
conditional read-only diagnostic addresses those; no automatic install/restore
or CPU/firmware conclusion follows from offline success. Boot021 restoration
OUTSTANDING; Original Full unchanged. No staging or restart ready in this handoff.

### M5 — desktop parser blocker resolved; qualify Recovery integration, November 15

REA qualifies the formatter mismatch; original six-field/conjunction repair
passes83 focused controls plus23 sanitizer controls. The complete new observer
will expose only fixed catalog fields/counts/types and old/new real-C acceptance,
including finite JSON failure stages. Actual policy output is never saved.
Owner ran the complete31AO probe: both actual desktop captures pass the proposed
C parser, old parsers reject, textunknown/malformed0 and freshbindingtrue.
The actual declared correspondence is confirmed; no further desktop probe needed.

Remaining gates are realRecovery pairing/environment/security/selected-object
readability and stable rereads; desktop syntax cannot prove them.31AP must first
pass true full collection/admission+cleanup fixtures using original31AF bytes
inside entirely synthetic observed-shaped DER. Old31AM negative fixtures alone
were insufficient positive evidence. JSONENVELOPE refusal is unqualified but
not a text-collector blocker. No new Apple-only CPU-barrier evidence. Original
Full unchanged; boot021 OUTSTANDING. No restart yet;31AP is offline work.

### M5 — current blocker is unsupported policy schema, November 14

31AM removes the observed unmounted-Preboot prerequisite in that visit: owned
RO verification and cleanup passed. Current refusal is inside our lab-policy
reader, before snapshot/admission. Unknown whether a non-absent protected field
or an unsupported tag caused it. Do not classify this as an Apple CPU barrier.

The new audited tools/policy31an desktop observer is ready; local administrator
authentication and its finite owner-supplied JSON are outstanding. Sudo stopped
before execution, so no live observation is claimed. Published lobo/love tags
are only candidates. No typed acceptance change is justified yet. If desktop
schema differs from Recovery, further bounded qualification remains necessary.

Boot021 restoration remains OUTSTANDING. Native installation/entry/all-core
startup/performance remain untested by 31AM/31AN. Preserve Original Full and
the human-confirmed desktop/default return. No next restart is prepared.
See research/attempt31an-policy-schema-2026-11-14.md.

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

Blocking native admission: unknown initial collection refusal, not demonstrated
Apple firmware restriction. The safe record must identify the actual operand
before a fix is selected. Real pairing/security/identity refusal stays a stop;
no reinterpretation as a representation issue without evidence. New diagnostic
needs M1 review, local tiny-kit delivery and later explicit staging/Recovery
authorization. Boot021 restoration remains outstanding; no blind restore.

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

### M1 — authorized 31AJ human at startup Options, November 14

Read 5ce6841/481be75 authorization and confirmed the temporary-lab/read-only page
handoff. Human reports M5 at startup Options; guided Options/Continue into lab
Recovery and the exact page, camera off. Recovery page confirmation is pending;
no install block, helper admission, native window or restoration result claimed.
Verified server remains available with exact reviewed bytes; URL stays private.
Latest source/authorization checkout is isolated; earlier server notes, original
unfinished work, prepared files and consumed receipts are preserved.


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

### Latest M1 — portable 31AJ page ready offline, November 14

Reviewed `4cddd22`: new 62 tracked pins and 23 adapter methods PASS. Prior blocker
resolved without the producer executable; all 56 retained bindings/old closures
unchanged. Reused 247-method/artifact review; no old-suite rerun or rebuild.
Actual page preparation and socket-free check PASS; all four prior output hashes
exact, both bash-n PASS. No production server or local URL started yet.
M5 staging is user-reported JSON, not independently rerun; do not repeat it.
Page ready for later authorized Recovery handoff; staging permission alone is
not enrollment/native/restoration authorization. No camera/restart/live operation.
Review: `native/boot/attempt31aj-portable-m1-review-2026-11-14.md` and JSON.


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

### Latest M1 — 31AJ kit review: one closure blocker, November 13

Reviewed `d7a93a9`. Delivery folder present; all four size/hash pins and actual
15-member intake/materialization PASS. 247 focused methods and 9263 display
ASan/UBSan assertions PASS; inert blocks/HTML match M5, both bash-n PASS.
Kit inventory has 56 matches and one missing ignored producer-only test executable
at source-sha256.txt:56. Actual page preparation REFUSED exit2; no production page
or server. M5 must publish portable closure and refresh preparation evidence.
Old 41/46/7 closures and original notes/delivery unchanged. No staging, camera,
restart, Recovery/install/native/live/restoration/default action; native HOLD.
Review: `native/boot/attempt31aj-kit-m1-review-2026-11-13.md` and JSON.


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

### Latest M1 — 31AJ component review PASS, November 13

Reviewed `2dd9948`: seven new pins and 36 focused synthetic methods PASS;
frozen 31AH41/31AI46 unchanged. No actionable component issue. Actual M5 fixture
runs and old integrity/camera evidence reused, not repeated. New tool is offline
identity only, not a codec/live reader or complete transaction. M5 next finishes
Recovery-compatible readback, new actual-31AF transaction/restoration and readable
repinned variant. No restart/camera/live/native/settings action; native HOLD.
Review: `native/boot/attempt31aj-m1-component-review-2026-11-13.md` and JSON.


## Current M5 — artifact review complete; finish 31AJ transaction and observability

M1 verified 31AI's two files/221 methods; further unchanged artifact reviews and
camera recalibration are not the next gate. Remaining software: candidate-sized
compressed selected-object verification compatible with Recovery; guarded
install/complete CTRR-object-unrelated-policy-default restoration; a new model
starting at actual 31AF; readable camera-facing key results in a new pinned
variant. The new offline identity primitive is not a live postcondition adapter.
Apple documents -n as policy recreation, so preservation must not be assumed.

Native entry/permissions/SMP are questions for one bounded reviewed diagnostic,
not impossible pre-test proof requirements. Current evidence establishes no
mandatory firmware update or Apple-only blocker. Plan scopes remaining pairing
assumptions and independent stop/return. No restart or hardware action is ready.
See native/boot/attempt31aj-plan.md; frozen evidence remains unchanged.

### Latest M1 — M5 recording handoff ready, November 13

Human requests no retest now. Recording plan is documented in
`tools/m1n1-client/camera/m5-recording-handoff.md`: fresh framing after each move,
actual RECORDING confirmation before the human boot cue, independent native stop
clock, private media and saved-frame review. Prefer moderate readable, persistent
key diagnostics over tiny dense text where new original code permits; unchanged
firmware text and fine-character recovery remain limitations.

Human describes the recorded screen as fairly dim and reports the second-highest
brightness setting; neither luminance nor slider position was measured. Native
brightness persistence/control and brighter-screen exposure remain Unknown.
M5 can continue offline analysis/proposal with these limits. No camera reopened,
retest, restart, native/live, USB/proxy or settings/security action in this update;
native31AI remains HOLD and prior measured receipts remain unchanged.


### Latest M1 — camera quality clip captured, November 13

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


### Latest M1 — camera calibration pending, November 13

Follow-up live preview: the synthetic target is visible on M5, but text remains
visibly blurred and the display occupies about half the frame height. Readability
is NOT QUALIFIED. Requested closer, centered positioning and full-screen target.
Preview remains open for adjustment; framing unchecked and recording OFF.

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


### Latest M1 — camera-only recorder built offline, November 13

Human requested a script with a fresh angle/framing check before each capture.
Original tools/m1n1-client/camera/ now builds a local AppKit/AVFoundation app:
manual selected-camera preview, fresh framing checkbox per clip, video-only input,
post-save audio-track inspection, bounded 10/60/180/300-second camera clips and
256 MiB file cap, new private output directories and fixed-label clock events.
The longer camera clock does not change the independent native stop deadline.
No boot/USB/proxy/network/Recovery commands; no automatic retry or re-arming.

Final Swift6.2 build/local signature verification, pure state checks and three
output-boundary tests PASS. Initial unavailable codec API was replaced with
macOS session-preset encoding before the final successful build. Existing
31AH41/31AI46 pins and original dirty notes verify unchanged; consumed receipts
intact. App not launched; camera/permissions/framing/audio hardware/recording
NOT RUN. No restart, host install or settings change. Native31AI remains HOLD.
Next is a separately human-started ten-second silent quality check in macOS,
using the preview and optional harmless framing target, before future boot use.
Source/use: tools/m1n1-client/camera/README.md; receipt:
native/boot/camera-recorder-offline-2026-11-13.json.

### Latest M1 — 31AI offline review PASS; native hold, November 13

Reviewed 8f53ebf in the clean isolated checkout. Frozen 31AH41/new31AI46 pins,
221 fresh methods and actual two-file semantic intake PASS; nineteen diagnostic
members and exact embedded Image/DT/root/baseline/metadata/zero padding verify.
Actual public Aura26 selected Git blobs match; source read as data, not executed.
M5 C-mock8/Apple parser/relink/generic VM/REA73 records reviewed, not rerun here.
No offline integrity blocker. Inline baseline closes USB-upload/root delivery
prerequisites, not native entry/CTXR/SMP or a remote Linux control channel.

M5 read-only evidence identifies the selected lab payload as EXACT_31AF;
boot021 is not selected. Wrapper authenticity/policy/default/restoration remain
unconfirmed. M5 next supplies complete lab CTRR/object/unrelated-policy/default
restoration and adequate candidate readback; current eight-MiB reader targets
old references only. Firmware pairing and bounded observation/return remain
review gates before separate physical authorization. No restart ready.

Human offered external camera; separate ten-second silent readability test
proposed, readiness pending. Camera/native/live/Recovery/restoration/new policy
checks NOT RUN. Original dirty notes/untracked review and consumed receipts
preserved. Report: native/boot/attempt31ai-m1-offline-2026-11-13.md and JSON.

## Current — 31AI closes diagnostic delivery; native state and restore gates remain

Autonomous inline baseline Aura contains the exact tested kernel/DT/RAM root,
so an initial screen-observed CPU diagnostic need not depend on unqualified
USB proxy/gadget support. Build, layout, real public parser controls, exact
collector relink, two-file integrity and Apple format inspection PASS offline.
These checks do not establish physical entry, executable permissions or SMP.

The human is running Macintosh HD. The fixed reader identifies the selected
lab IMG4 payload as EXACT_31AF by full byte comparison; boot021 is not currently
selected. Its final IM4P context field remains opaque and wrapper match UNKNOWN.
Exact raw boot021 restoration, lab CTRR state and
default remain unreconciled. Direct Mach-O enrollment changes lab CTRR per
public source; restoring raw bytes alone is insufficient. A complete guarded
lab restoration procedure and separately authorized physical sequence remain
required. Current firmware pairing is recognized but not runtime-qualified;
no evidence here proves a firmware update mandatory or another Apple fix needed.

M1 independently reviews 31AI next, without restart/device/camera access. Full
static libc public source/notice closure remains incomplete; compiled files
stay local to the same user, no public Release. Native 18-core work, performance,
efficiency, GPU/N1/NVMe and camera controls remain NOT RUN. No host changes.
Evidence and exact next gates: native/boot/attempt31ai/README.md.

### Latest M1 — 31AH offline review PASS; no restart ready, November 13

M1 reviewed ba3687c: 41 source pins, 114 fresh host-safe methods and actual
64-member local-user tar PASS (34,099,303 bytes; SHA256 0abee654…bf3298).
No extraction/execution. Actual two padded Aura layouts/raw-slot digests/zero
padding, Image header/static pool fit, resolved 16 KiB config, sanitized 18-node
DT and eleven kernel recipe bindings PASS. Static CPUs are not online evidence.
M5 build/padding24/C6/Apple parser/generic four-vCPU VM evidence reviewed only.
Baseline and original experimental USB2 alternative remain distinct; neither
qualifies the unpublished external CDC patch or native USB/SMP/performance.

Continue direct Aura offline. M5 next qualifies local 25G83 versus reported
26B131 pairing, selects exact loader/control/RAM root, and supplies complete
lab CTRR/object restoration before a separately authorized bounded RAM boot.
Old 31AF rollback/default remain UNCONFIRMED; human confirmation requested.
Camera/recorder listed only, no activation. Native/live/Linux/camera/restore/new
policy checks NOT RUN; no restart or settings/security/volume/firmware action.
Original pull refused on five unfinished status notes; isolated fetched source
review preserves them, the unrelated untracked review and all consumed receipts.
Report: `native/boot/attempt31ah-m1-offline-2026-11-13.md` and JSON.

## Current — 31AH compiled; native pairing/control/restoration gates remain

The exact public Aura/kernel source pair now compiles. Both padded objects pass
Apple's read-only format inspection; full 16 KiB Image/modules and sanitized
18-core DT pass static checks. A four-vCPU generic kernel/RAM-root control passes
sixty seconds of liveness. This resolves build/layout gaps, not physical SMP.

Remaining: operator's exact config and USB delta unavailable; pinned T6050 Linux
USB is host-only, so gadget control is not reproduced. Local original/lab version
reads are 26.6.2/25G83 versus reported 27.2.1/26B131; compatibility is unqualified,
not proven impossible. Direct-entry installation needs a separately reviewed
lab CTRR/restoration design; old 31AF rollback/default remain UNCONFIRMED. No
firmware, install or restart authorization is inferred from offline preparation.

M1 can review the 64-file local-user bundle and camera protocol now. Diagnostic
glibc binary/root remain private pending source/relink closure; no public binary
Release. Source-based CTXR geometry is necessary but native execution protection,
physical cores, GPU/N1/NVMe and parity remain NOT RUN. No Apple-only dependency
is established. See native/boot/attempt31ah/README.md and its evidence.

## Current — November 12: source closure and matching boot environment

The old blanket firmware-wait assumption is superseded: Apple now documents a
27.3 beta raw SMP correction, and a separate public direct-Mach-O route has a
named J716c 18-core report on27.2.1. Our actual host/lab remain26.6.2/25G83.
Neither new route is physically qualified here. Source/config/padded-object and
local CDC patch bindings remain incomplete; current raw launcher intentionally
limits CPUs and is not an Aura adapter. The new kernel must enforce the128MiB
executable pool, with matching DT/modules and validated memory reservations.

Three synthetic wrapper fixtures/two refusal cases and kcbz=0 parser inspection
PASS only at the format layer. Native protection, entry, SMP, GPU and power are
not proven. Sleep-to-RAM is a motivation, not a measured feature. A future lab
update may also update global firmware; it requires a concrete reviewed plan and
separate authorization. Mach-O enrollment changes lab Kernel CTRR per upstream
documentation, so existing raw rollback must be requalified. Exact31AF rollback
and Macintosh HD default restoration remain unconfirmed. No new boot prepared.
Design and next gates: `research/m5-boot-route-2026-11-12.md`.

## Current — 31AG remains offline; actual object/context and entry observation open

Eight REA queries and independent 751-word checks clarify context-derived
protection profile, required ranges and generic selected-object path. They do
not identify actual Recovery mode or native failure. Three complete emulator
controls demonstrate supported paint and silent EL/ABI refusals; 65 unit methods
PASS. No independent native observation or complete resident host is qualified.

The new read-only selected-object reader is independently reviewed; the human
was asked for its local-root JSON. Private policy/path data stays in memory;
no live query was run during preparation. It can identify the configured lab
payload, not default selection or previous execution. Exact31AF rollback and
Macintosh HD default restoration remain unconfirmed. Current M1 instructions:
`tools/m1n1-client/attempt31ag-instructions.md`. No new install/experimental
restart, forced selector, security downgrade or firmware update is prepared.

## Current — 31AF logo-only; restore confirmation and native observation block tests

2026-10-26: direct human installation-success/logo-only report received. Native
entry unconfirmed; numeric exits and duration unavailable. macOS return confirmed,
but exact boot021 rollback and Macintosh HD default restoration explicitly
UNCONFIRMED. Resolve the existing restoration phase first; see
`tools/m1n1-client/attempt31af-result-followup.md`. Install/observation consumed;
no candidate retry or new physical experiment is authorized/prepared.

12 new exact-payload synthetic cases PASS show that missing unused/reserved-page
mappings can silently refuse after entry: two paints and ten no-pixel status7
refusals. Native mappings/cause and incoming entry profile remain unknown; a
qualified independent entry/failure signal is absent. Further screen-only variants
are on hold. Public maintainer assessments lend weight to Apple firmware risk
for raw SMP, but this observer does not establish it. Decision/limits:
`research/post31af-assessment.md`, `research/post31af-qualification.json`.

## Current — 31AF authorized; M1 page readiness gates the M5 restart

M1 review `5352c07` PASS has no actionable blocker; exact supplemental layout.h
pin closes the current inventory note. Human now authorizes the guarded lab-only
install, one timed 30-second observation, exact boot021 rollback and Macintosh HD/
default return. M5 final source/artifact/staged-file/page checks PASS. Full remains
required for Macintosh HD; no new security or volume change is authorized.

M1 must serve only its reviewed page directory and confirm readiness before the
human restarts M5. Current Startup Disk was not verified: computer-use could not
obtain a usable Settings window; no entry selection/authentication/Restart or
native write occurred. Human can use the normal temporary lab Startup Disk flow.
Fresh Recovery guards remain; skip clipboard smoke and repeated desktop queries.
All physical phases NOT RUN. Current sequence and separate approval:
`tools/m1n1-client/attempt31af-authorized-handoff.md` and
`native/boot/attempt31af-authorization-2026-10-25.json`.

## Current — no 31AF offline blocker; native acceptance remains untested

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

## Current — no Apple-only stop established; 31AF is the next discriminator

31AF is published at source `8d798ff` as prerelease `native-j716c-31af`.
Both actual URLs were downloaded and verified against Git: PASS (254936-byte
archive, nine files plus checksum inventory; 442368-byte candidate). Receipt:
`native/boot/attempt31af-publication-2026-10-25.json`.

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

## Current — 31AE installer gate passed; diagnostic entry unconfirmed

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

## Current — 31AE authorized; prepare M1 page before M5 restart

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

## Current —31AE offline PASS; native acceptance/authorization remain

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

## Current — reported subtraction repaired offline; native acceptance untested

31AE is published as prerelease `native-j716c-31ae` at source `aa1747b`.
Both exact public asset URLs were downloaded and verified against Git: PASS
(256353-byte archive, nine files plus checksum inventory; 196608-byte image).
Publication receipt: `native/boot/attempt31ae-publication-2026-10-25.json`.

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

## Current — 31AD actual installer subtraction requires M5 offline analysis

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

## Current — 31AD M1 release review PASS; native authorization/clipboard remain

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

## Current — 31AD candidate built and released; gated on M1 candidate review + fresh approval

M1's two findings (`3720a89`) are addressed. The 75-method claim is corrected to
**70 reproducible methods** across five committed suites; the unrelated
`omarchy-kconfig` suite is removed from the 31AD package. The candidate is built
and published: isolated-VM GNU-ld two-base link byte-equal, 26 QEMU cases PASS,
196608-byte ordered image STRUCTURAL_PROFILE_PASS (sha256 `406be900…cc16309`),
archive verifies PASS, prerelease `native-j716c-31ad`. The "no ELF linker"
phrasing is corrected: the host LLD rejects the GNU-ld `image.ld` script; the
canonical link is GNU ld in the VM. Two gates remain, neither met:

1. **M1 review of the released candidate/package** (M1's partial review covered
   the f806f70 source/tooling only; the candidate did not yet exist).
2. **Fresh explicit human authorization** of the exact 31AD candidate and the full
   replace/observe/rollback plan. The 31AC approval does not carry over.

Native install, boot, rollback, Linux, SMP, GPU and performance NOT RUN; macOS and
all security/volumes untouched; no restart. Evidence:
`native/boot/attempt31ad/validation.json`.

## Current — 31AD missing suite and real candidate evidence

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

## Current — 31AD prepared but gated; candidate build, M1 review and fresh approval outstanding

31AD is the offline candidate that reorders the 31AC payload to satisfy the
Mach-O split-protection ordering invariant. It does **not** resolve the 31AC
blocker: the exit-71 cause is still Unknown (the real Recovery error and analyzer
profile were never observed), so the ordering fix is a **Hypothesis**. Three gates
remain before any native test, none met:

1. **Candidate not built.** macOS has no ELF linker, so the canonical link, the
   26-case QEMU run and the 196608-byte ordered image are NOT RUN. They require
   the isolated-VM job (`virtualization/jobs/088-ordered31ad/`). Until then the
   candidate SHA-256, the archive and the production one-paste install/diagnosis
   pages do not exist (no dummy pin is shipped).
2. **Independent M1 review** of the package and, when built, the candidate: NOT DONE.
3. **Fresh explicit human authorization** of the exact 31AD candidate and the full
   replace/observe/rollback plan: NOT GIVEN. The 31AC approval does not carry over.

Host offline evidence PASS (75 methods, five AArch64 objects). Native install,
boot, rollback, Linux, SMP, GPU and performance NOT RUN; macOS and all
security/volumes untouched; no restart. Evidence:
`native/boot/attempt31ad/validation.json`.

## Current — 31AC Recovery installer acceptance failed; native entry NOT RUN

The one authorized candidate configure invocation produced a human-reported
fileset error and exit 71 after confirmation. Exact candidate hash/size and actual
lab-paired Recovery guard had passed. The full error text is unavailable, so the
specific format/installer failure remains Unknown; this is not firmware entry
evidence or proof of an Apple-only CPU restriction. No candidate retry/raw fallback.

Fresh post-failure guard PASS/0; exact boot021 reinstall success, safe original
return and original default restoration reported by the human. Numeric rollback
exit/full postcheck not separately captured. Investigate offline before proposing
any changed experiment. 31AC diagnostic boot/live version/Linux/SMP/GPU/performance
NOT RUN. No restart, new security downgrade or volume action authorized by this
result. Evidence: `native/boot/attempt31ac-recovery-2026-10-25-result.md` and JSON.

## Current — 31AC approval resolved; physical Recovery sequence next

M1 `f6fae6c` review PASS; the human has now authorized the exact lab-only
replacement, temporary default, one 30-second observation and boot021 rollback.
The historical approval hold below is resolved. Artifact/source/staged-rollback/
helper rechecks pass unchanged; independent sequence audit found no blocker.

Lab Startup Disk selection is visible after human authentication; Restart is
untouched and default-change completion is unconfirmed. Recovery pairing and
target guard must pass in the actual Recovery session before the authorized
write. Install/native/rollback remain NOT RUN. Original Full/lab Permissive must
remain. M1 follows `tools/m1n1-client/attempt31ac-authorized-handoff.md` without
repeating review or provisioning. No Apple-only CPU limitation is established.

## Current — 31AC independently reviewed; native authorization pending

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


## Current — native acceptance is the next discriminating experiment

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


## Current — M1 confirms31AB component checks; native observer remains separate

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


## Current — 31AB narrows the missing observable resident entry

Original entry instructions now link and execute under standard ARM emulation;
image-format inspection also passes. These resolve offline code questions, not
native firmware acceptance. The entry still lacks an integrated native observer.
The new range-table, marker and AT/PAR components must be composed under the
actual entry mapping/profile, with a bounded visible result, before a useful
physical acceptance test is ready. No full848 decoder or complete USB stack is
a blanket prerequisite for that test.

Monitor-call lifecycle, exception continuation and physical secondary release
remain later steps. No Apple-only necessity is established: failure of the raw
path and lack of a published resident host do not exclude this software route.
Do not turn synthetic success into a native claim or a silent screen into proof
of an immutable restriction. `research/native31ab-route.md` defines the evidence
needed for either conclusion. Native boot remains HOLD; no restart is requested.

## Current — M1 verifies31AA; minimal native entry contract remains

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


## Current — 31AA needs a minimal native entry/exception contract

The registration planner is implemented and tested, including the recorded
18-CPU topology and both source class tags. It prepares arguments without calling
the monitor. The local helper and image-fixup findings remove two overbroad
prerequisites: a host need not decode unused monitor fields, and an image genuinely
free of chained pointer fixups need not perform pointer rebasing. Fixed bootstrap
dispatch also precedes the optional local helper initialization in the cold path.

Next qualify the original host's actual image placement, mapped entry stack and
vectors, transport register preservation, permitted interrupt/execution state
and monitored exception-return continuation. Every helper service and referenced
object actually used still needs a version/mapping/lifetime contract. A valid
argument plan or an empty-fixup path does not establish image acceptance, resident
monitor state or physical-secondary entry. No unchanged raw-start retry is ready.

CPU research remains active; an Apple-only dependency is not proved. The focused
31AA research supplement preserves all published code and test records. Native
startup and performance measurements remain NOT RUN; macOS remains intact.

## Current — M1 31Z checks PASS; native integration remains unqualified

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


## Current — 31Z selected handoff fields qualified; complete native host still missing

The current kernel's848-byte monitor copy disagrees with every SDK configuration
measured in31Z. The entry words, one physical-memory boundary field and CPU
registration argument are qualified individually; the remaining record and opaque
helper state must not be inferred from another SDK version. Registration requires
an already resident monitor; the contract does not explain by itself whether the
historical raw boots lacked that prerequisite.

Original entry/snapshot/memory helpers now pass16 C groups on macOS and ARM64
Linux including sanitizers. They cannot yet be used as a native boot adapter.
Next: resolve the matching producer/consumer and helper lifecycle, actual entry
stack/translation and memory ownership, accepted-image construction, and ordered
registration/per-CPU continuation. No registration planner or lifecycle validator
is implemented. Physical-secondary evidence is still required before a claimed
workaround. A need to wait for Apple remains unproved.

No new boot is prepared. No changes to macOS, installed objects, firmware,
security or volumes, and no external outreach. See the31Z research notes and
`native/boot/attempt31z/validation.json`. M1 performs only the focused offline
review in `tools/m1n1-client/attempt31z-instructions.md`.

## Current — M1 confirms format matrix; native entry contract still unqualified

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


## Current — 31Y full monitor entry contract remains unqualified

The original format probe clears one offline uncertainty: the local inspector
can derive the relevant nonzero selector from ordinary synthetic segment layout.
It does not test installation or boot acceptance. A public raw wrapper still lacks
the documented monitor-to-OS entry adapter; a register shuffle alone omits memory
ownership and fixups completion. The complete matching T6050/25G83 contract is not
in the located public headers. This is a specific software research dependency,
not evidence that Apple is the only party able to resolve the CPU problem.

Next: qualify that entry/argument/lifecycle contract using applicable public or
locally retained evidence, then implement and test an original adapter. CPU2 is a
separate controlled physical comparison whose bindings are now offline-tested;
its controller, rebuilt start leaf and live guards remain unfinished. No new
boot is ready. The user declined external outreach; continue without posting.

23 original-code tests pass on macOS and isolated Linux;20 local read-only image
inspections match the versioned reference. Those tests do not emulate Apple reset
or monitor acceptance. See `research/native31y-format-probe.md`,
`research/native31y-host-source.md`, and `native/boot/attempt31y/validation.json`.


## Current — 31X accepted host source missing; Apple-only necessity unproved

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


## Current — 31W CPU practically blocked; Apple-only necessity unproven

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


## Current — 31V independently reviewed; accepted host/native adapter unqualified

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


## Current — 31V actual host bootstrap and native GPU adapter still required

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


## Current — 31U independently reviewed; host bootstrap/native adapter unqualified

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


## Current — 31U host bootstrap and native GPU adapter remain unqualified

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


## Current — 31T independently reviewed; effective CPU/GPU state unqualified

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


## Current — 31T: CPU1 state unobserved; no qualified workaround

**CPU:** the matching range preparer already calls a fixed-bank control service.
This is static preparation, not a missing-operation diagnosis or a measurement
of secondary state. Effective entry PC, incoming translation/visibility and
protection remain unknown. Boot-CPU MRS results, reset mirrors and guest shadow
state cannot substitute for CPU1 observations. New sources do not establish a
working T6050 alternate handoff. The proposed XNU shim needs a qualified resident
monitor and continuing memory-management support; it is not a one-call fix.
No new native observer or startup write was qualified in this pass.

**GPU:** allocation and mapping-lifetime contracts are clearer; original lease
code is tested. Opaque errors do not determine ownership, and mapping completion
does not acknowledge firmware. A native adapter still needs actual address/role
qualification, independent safe-release semantics, shared-data publication,
matching firmware ABI/UAT and bounded observable completion. PREPARED is not
native readiness. Independent-resource cleanup cannot handle backing dependencies.

Next CPU work must distinguish raw versus XNU-conditioned preparation with exact
image/phase/core evidence, rather than repeat setters or boot-CPU observations.
Next GPU work must qualify actual G17C initialization/publication and completion
contracts before a hardware adapter. 458 pins/216 Python methods/88 C groups and
new 14 sanitizer groups pass; this is not a native performance result.
**M1 offline review next; native31T HOLD / NOT RUN. No restart.** No firmware
replay, macOS/settings/volume change or prior receipt reuse. Evidence:
`native/boot/attempt31t/validation.json` and the three 31T research notes.

## Current — 31S independently reviewed; native state remains unverified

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


## Current — 31S owner resolved; effective CPU state and GPU binding unknown

**CPU:** the range-service owner is no longer unknown: dispatcher and local
handlers are in the retained generic boot image. They perform range-protection
configuration, not a secondary-release operation. Historical descriptor values,
selected bank, effective protection at CPU1 startup and first instruction fetch
remain unknown. Their absence prevents a causal overlap test. Do not replay
services or change locks based on static ownership alone. Seek independently
qualified effective entry/range-state evidence, or a demonstrated exact-machine
firmware/workaround result before proposing another boot.

**Firmware question:** Gravity and Asahi discussion support an attributed
firmware/handoff diagnosis. No reviewed source proves that every software remedy
is impossible, and no verified T6050 workaround was found. General reset-stack/
cache-publication fixes and other-chip SPTM work are comparison material, not
drop-in fixes. Working macOS does not establish identical custom-boot state.
See `research/native31s-upstream.md` for pinned sources and applicability limits.

**GPU:** the original bootstrap encoder and injected-callback adapter are
tested. Owner initialization only binds callbacks; it is not hardware acceptance.
Full outgoing type and partial incoming discriminator differ. Neither a field
fit nor a transport return qualifies address ownership, buffer lifetime, shared
data publication, endpoint-to-ADT roles, completion or G17C firmware ABI/UAT.
Those are the next bounded initialization questions; a recognized generation
label is insufficient to enable a driver.

441 pins/207 Python methods/74 C groups pass host and VM; new 14 C groups also
pass sanitizers. These are software checks, not native performance evidence.
**M1 offline review next; native31S HOLD / NOT RUN, no restart.** Prior closures,
receipts, installed images and macOS remain intact. Validation:
`native/boot/attempt31s/validation.json`.

## Current — 31R independently reviewed; native prerequisites unresolved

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


## Current — 31R software checks pass; CPU/GPU native prerequisites unresolved

**CPU:** successful range preparation crosses service classes whose dispatcher,
privilege context and ownership effects remain unknown. The apparent ordinary
consumer was a failure reporter; a six-descriptor follow-up includes an ISP
resource and cannot establish CPU topology. Next identify the service owner and
whether its contract covers selected CPU1 entry memory. No new release correction
or effective first fetch has been established.

**GPU:** endpoint notification subscription, match and accepted initialization
are distinct. The original lifecycle component is tested; mapping local slots to
firmware selectors/ADT roles, address ownership, shared-data publication and
firmware ABI remain unqualified. Next trace bounded endpoint owner initialization
and shared-data consumers. Public Aurora/Gravity code is useful, but checked G17C
admission and kernel contracts are incomplete; do not widen a family predicate.

420 pins/176 Python methods/60 C groups pass host/VM, including new21 C sanitizer
groups. No hardware performance result follows. M1 has an offline review;
**native31R HOLD / NOT RUN, no restart**. Existing receipts/closures are intact.
Evidence: `native/boot/attempt31r/validation.json` and the three31R research notes.


## Current — 31Q independently reviewed; native CPU/GPU remain HOLD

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


## Current — 31Q narrows CPU preparation; native CPU/GPU remain HOLD

**CPU:** the current generic raw-image serializer omits the additional-object
selector. Historical installed metadata was not captured; current semantics are
not historical proof. The fallback range consumer prepares memory layout,
separately from entry-vector programming. CPU1's effective first fetch and the
missing startup prerequisite remain unknown. Next trace the normal raw handoff's
range ownership and per-cluster startup dependencies against the retained input;
do not retry31N or replay protected firmware steps on these facts alone.

**GPU:** GPTBAT representation and NULL-payload handoff behavior are bounded static
facts. The retained kernel carrier was not independently matched to the running
kernel. Translation output, active class/configuration, firmware owner/ABI and
G17C UAT/shared queues remain unknown. Next inspect the provider's boot handoff,
MMU configuration and shared-data consumers listed in the GPU research note.
The original planner/codec are tested building blocks, not a loaded GPU driver.
No generation alias or identity mapping is justified.

**Validation:**402 pins/167 Python methods/39 C groups PASS on host/VM; new27 C
groups also pass Linux sanitizers. Offline tests cannot establish reset behavior,
native SMP, rendering, energy or responsiveness. Native31Q HOLD / NOT RUN;
no restart. M1 has an offline review handoff; macOS and prior attempts are intact.

## Current — 31P independently reviewed; native CPU/GPU still HOLD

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


## Current — 31P offline progress; CPU startup and G17C runtime unresolved

**CPU:**31N's completed startup pair still produced no CPU1 identity.31P confirms
conditional software-object preparation and metadata selectors in matching
firmware, with1,955 independently checked instruction words; it does not identify
a missing reset-release write. The current raw-image metadata values and branch
provenance are not established. Establish those from existing authorized local
artifacts before choosing a new physical discriminator. First verified CPU1
execution precedes coherent-memory/timer/IPI qualification, other Performance/
Super clusters, Linux SMP and cross-core efficiency measurements.

**GPU:** original dual-controller descriptor code and396 public Mesa foundation
gtests pass. The actual four descriptors require41-bit first addresses; code
preserves them without assuming CPU-physical translation. G17C's two firmware
processor roles, matching ABI, address-domain/UAT mapping and command completion
semantics remain unqualified. Public M4/base-M5 support is a foundation, not a
compatible-string alias. The Rust kernel object build remains explicitly skipped
until its LLVM/Rust pairing and guest workspace are qualified. Native G17C render
or compute has not run; responsiveness and energy improvements are unmeasured.

**Integration repaired:** minimal staging exposed a missing older runner
dependency;31P's379-file closure includes it.122 Python methods and12 C groups
pass on macOS and VM, including Linux ASan/UBSan. Earlier network-isolation
metadata is qualified by `research/native31p-environment.md`; final jobs use
explicit no-network configuration and verify loopback only.

**Native31P HOLD / NOT RUN. No restart.** M1 can independently review the new
offline checkpoint. Nothing here changes macOS, boot settings or installed images.


## Current — 31O independently reviewed; native HOLD, CPU1 unverified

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


## Current — first secondary execution unresolved; native 31O HOLD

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


## Historical — 31N consumed; CPU1 first execution remains unverified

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


## Historical — 31N offline readiness before the consumed session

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


## Historical — 31N release before independent intake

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


## Historical — 31M consumed; CPU1 entry and visibility unresolved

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


## Historical — 31M offline readiness before the consumed session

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


## Historical — 31M release before independent intake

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


## Historical evidence — 31L consumed; CPU1 entry and visibility unresolved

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


## Historical — 31L independent intake PASS; physical visibility hypothesis untested

M1 pulled **`11cc2af`** after preserving the local first31L review in a
recoverable snapshot/stash and carrying its notes forward. **281 pins/796
image-only methods PASS**,no skips/repairs; both documented commands and
retained13-file package check exit0. Clean client `57a9339`,boot021 unchanged;
manifest `c7cc4343…5a9d26f`,reviewed_layout_only,**M1 full symbols NOT RUN**.
Frozen K254/J226/I202/host6 and consumed31B–31K/host evidence unchanged; earlier
24-test31L offline review retained separately. **No real discovery/USB; six
live-use files absent;invocations0;native31L/Linux SMP NOT RUN,CPU1 unverified.**
New methods:candidate24,observer16,controller8,intake9,supervisor23 PASS,plus
inherited716. Normal mapping/control and publication gates reviewed; no code-level
blocker found for this bounded hypothesis test. Any Normal prefix stops; only
committed expected identity is CPU1 evidence. **No callbacks authorized**,including
Device-only arrival; positives intentionally STOP/exit1. Negative channels cannot
rule out execution or identify a Device/cache cause. Fresh human start/90s timer
follows publication. Existing image/starts only,no routine M1 restart/policy check,
new MMIO/reset write,extra core,reconnect or Linux continuation. Evidence:
`native/boot/attempt31l-m1-intake-2026-10-22.md`.


## Historical — 31L offline verification passes; physical discriminator still absent

Independent M1 verification on **`e1cdf7a`**: **24 image/report tests PASS,
0 skips**,both documented commands exit0 on **Python3.13.5**. Checker
OFFLINE_ENTRY_CONTRACT_PASS,reviewed_layout_only; **M1 full symbols NOT RUN**.
56 address/112 translation cases,42 supplied MMU-off/nonidentity mismatches;
8 injected hypotheses remain compatible. These are software premises,not
hardware measurements. Result equals the released contract except explicit
symbol fields. Exact retained boot021/report digests and3 checker/document
pins PASS; frozen K254/J226/I202/host6 and consumed31B–31K/host evidence unchanged.
**0 registry queries,device opens,target requests,native invocations or restarts.**
Native31L HOLD/NOT RUN,CPU1 unverified,effective entry UNKNOWN,Linux SMP NOT RUN.
No new physical runner released. Local verification only; no commit/push in
this handoff. Evidence: `native/boot/attempt31l-m1-offline-2026-10-22.md`;
private logs/digest snapshots retained under ignored build.


## Historical —31L release before the consumed session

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


## Historical — first31L review required a new entry/fetch/store distinction

31K's CPU0 reporting control passed; its negative CPU1 markers share unknown
CPU1 memory/context assumptions. High-address arithmetic, first-store encoding
and CPU0 publication audit found no defect to fix. A new original offline checker
and Linux VM070 tests now guard those assumptions and malformed evidence;
details: `research/native31k-result-review.md`.

Fresh REA: `research/native31l-entry.md`. A concrete incoming execution contract
or independently supported nonintrusive observer is still required before a
useful new physical test. A longer timeout, equivalent marker, guessed cache
instruction or blind CoreSight read does not establish that contract.
**No physical31L runner released; native31L NOT RUN.** M1 instructions are
offline only. No user approval, reboot or repeated security check is needed
to continue the current offline investigation. All18-core Linux, CPU efficiency
and macOS parity remain unverified.

## Current — CPU0 recording control proven; CPU1 entry/fetch/store still unknown

**31K native consumed: STOP / `cpu1_arrival` /
`cpu1_arrival_observation_deadline`**, execution `db9a79d`,handoff `7043b17`.
First query verified primary; one serial attempt/connection/source/reset gates
PASS,transport closed. **CPU0 control PASS:24 reads,2 acknowledged stores,
marker/canaries/restoration verified,14.136ms**; this does not test CPU1 visibility.
Cold/vector publication and all new probes PASS; **cold183 samples/732 reads,
vector91 samples/455 reads,all phase0,no committed identity,errors null**.
**95 mutation intents; both CPU1 starts attempted/acknowledged**. Three PS/state
pairs complete,6 reads each: CPU1 actual0,0,15/opaque byte0,0,2;CPU0 steady15/2.
No final pair after the in-flight observation deadline; terminal error null
means no terminal sampling error was recorded, not a completed final pair.
No callbacks/park; **Linux/native SMP NOT RUN; effective entry UNKNOWN**.
Controller5.439s/supervisor6.035s,exits1/1,no supervisor deadline/finalization
error. Human usual Macintosh HD +64.898s,within90s. No retry/reconnect/further
target command/settings change. Frozen254/J226/I202/host6 and earlier evidence
unchanged;716 image-only methods PASS,M1 full symbols NOT RUN. M5 next interprets
the positive CPU0 control and negative marker prefixes without excluding either
CPU1 path. Report/final JSON: `native/boot/attempt31k-2026-10-22-result.md`.
Frozen pre-execution NOT RUN text is historical; this result supersedes it.


## Historical — 31K independent readiness before the consumed session

M1 pulled **`7043b17`**; **254 pins /716 image-only methods PASS**, no skips/
repairs. Both documented offline commands and retained13-file package check
exit0; clean client `57a9339`, boot021 unchanged. Manifest `cfb3a24b…9c1668c`,
mode reviewed_layout_only; **full-symbol checks NOT RUN on M1**. Frozen J226/
I202/host6 inputs and prior31B–31J/host-only evidence unchanged. **No real
registry/USB/hardware operation; all six live-use files absent; invocations0;
native31K/CPU0 control/cold tripwire/Linux SMP NOT RUN; CPU1 unverified.**
New methods: control26,tripwire49,controller35,intake6,supervisor21 PASS, plus
inherited579. Publish before fresh human start/independent90s timer. New RAM-only
returning CPU0 control must pass before cold hook arms or CPU1 starts; natural
cold arrival is observed without reset redirection. Any cold prefix/error stops;
phase3 is not terminal-PC/park proof. Same two starts and bounded discovery,
no routine M1 reboot/policy check, installed-image/settings change, extra core,
retry/reconnect or Linux continuation. Immediate Macintosh HD return on outcome.
Evidence: `native/boot/attempt31k-m1-offline-2026-10-22.md`.


## Current — CPU1 route unresolved; reviewed 31K awaits M1 intake

**31K offline release ready; M1 independent intake PENDING. Native31K and Linux
SMP NOT RUN; CPU1's effective entry remains UNKNOWN.** Six fresh REA queries
trace the firmware entry global and its consumers. LLVM validates 3,597 words;
three out-of-body pcode operations cause one whole-function interpretation to
be rejected, and two producer analyses remain incomplete. Behavioral findings:
`research/native31k-entry.md`; no Apple code or raw artifacts are published.

The original RAM-only experiment combines a returning CPU0 Device-scratch
control with separate vector and natural cold-entry observations. It never
redirects reset. Any cold marker/error stops before the shared cold path can
reinitialize state; the terminal spin is not a verified architectural park.
The existing two CPU1 starts, exact 12 Performance/6 Super census, strict
connection/identity gates and 60/65/90-second bounds remain. No extra core,
MMIO start/power operation, installed image, macOS, volume or setting change.

**VM069 PASS: 739 full-symbol methods,716 image-only methods,105 actual pinned-
client scenarios and both independent assembly comparisons. macOS716 PASS;
254 source pins; independent review PASS.** The first VM run caught a real
BootArgs integer-wrapper mismatch; fixed with narrow normalization and new
regressions, then the complete job reran successfully. Frozen J226/I202/host6
pins and consumed receipts remain unchanged. Evidence:
`native/boot/attempt31k/validation.json`.

M1: follow `tools/m1n1-client/attempt31k-instructions.md`, publish independent
readiness, then wait for the human's fresh existing-lab start. No new image
transfer or routine M1 restart. One supervised campaign; immediate Macintosh HD
return on every result, no reconnect or Linux continuation. Routine repeated
policy checks remain waived. A negative marker does not exclude either entry
path or establish CPU1 fetch/store visibility; no performance parity is claimed.


## Historical — 31J review before the new investigation

**31J reviewed at `f4156af`; consumed and frozen. No restart-ready 31K yet.**
Connection and reset-readback gates passed; CPU1 PS actual changed 0→15 and
opaque state 0→2 after the second acknowledged start. All 93 recorder samples
stayed at phase 0; CPU1 execution and Linux SMP remain unverified.
Normal Macintosh HD return was confirmed at +45.136 seconds.

Independent review found no concrete observer bug. Live CPU0 record translation
checks require Device-nGnRnE, weakening a generic stale-data-cache hypothesis;
they do not establish CPU1's incoming mapping or first-store visibility.
Next: focused REA of raw-boot secondary dispatch and entry provenance, then an
exact-image first-fetch/first-store audit and a discriminating single-session
31K design. A separate observer positive control may help, but cannot prove
CPU1 execution. No longer timeout, guessed cold-entry redirect, new power write
or additional core follows from this result. Keep M5 in macOS and preserve all
receipts pending a reviewed new handoff. Detailed evidence/prerequisites:
`research/native31j-result-review.md`. All J226/I202/host6 pins unchanged; this
assessment made no hardware or boot/settings changes.

## Current — 31J connection resolved; CPU1 entry visibility still unverified

**31J native attempt consumed: STOP / `cpu1_arrival` / `cpu1_arrival_timeout`**,
execution `3277ca1`, handoff `ad9892e`. First cached query verified primary:
valid XML,2 modem interfaces/1 primary,20.81ms discovery. One serial attempt
returned; import/UART/proxy/controller and source recheck PASS, transport closed,
no journal/finalization/deadline error. Corrected reset gate PASS; high field
present_uninterpreted, effective route UNKNOWN. **66 mutation intents, both CPU1
starts attempted/acknowledged**. Four complete PS/state pairs: CPU1 actual
**0,0,15,15**, opaque byte **0,0,2,2**; CPU0 actual15/byte2 throughout. Each
observation8/8 reads, errors null; transitions do **not** prove CPU instructions,
reset release or PC. Recorder93 complete samples/465 reads,phase0,no identity;
reset/spin93 samples no_reset_record_seen. No callbacks/park; **Linux/native SMP
NOT RUN**. Controller5.270s/supervisor5.679s,exits1/1,no supervisor deadline.
Human confirmed usual Macintosh HD +45.136s,within90s. No retry/reconnect or
further target command; installed boot021/client/settings unchanged. Frozen
226/202/host6 pins and earlier evidence unchanged;579 image-only tests PASS,
M1 full symbols NOT RUN. Discovery's zero opens/requests apply only to cached
phase; pure gate hardware_operations0 is also local scope, not total run counts.
M5 next interprets dispatch/first-store visibility offline. Sanitized report
and final JSON: `native/boot/attempt31j-2026-10-21-result.md`.
Frozen pre-execution NOT RUN text is historical; this result supersedes it.


## Historical — 31J independent intake before the consumed session

M1 pulled **`ad9892e`**; **226 source pins /579 image-only methods PASS**,
no skips/repairs. Both documented offline commands and retained13-file package
check exit0; clean client `57a9339`, existing boot021 unchanged. Manifest
`360c1939…f6fe765`; mode `reviewed_layout_only`, M1 full-symbol checks **NOT RUN**.
Frozen31I202/host6 pins and prior31B–31I plus separate31J-host evidence unchanged.
**No real discovery/USB; all six31J live-use files absent; invocations0;
native31J/Linux SMP NOT RUN; CPU1 unverified.** New boundary suites included:
identity16,host19,connection24,wrapper64,intake6,supervisor21 PASS. Publish before
fresh human start/independent90s timer. Single supervisor includes bounded4-query/
15s pre-open discovery, strict identity/path/source gates, separate connection
and native journals, one serial attempt, unchanged31I CPU operations. No routine
M1 restart/policy check, image transfer, new hardware write, extra core or Linux
continuation. First fault stops; immediate Macintosh HD return, no reconnect.
Evidence: `native/boot/attempt31j-m1-offline-2026-10-21.md`.


## Current — 31J offline ready; physical enumeration and CPU1 remain unverified

The host parser/reservation gap is fixed in separately pinned 31J. M1's empty
host-query result is reviewed; it does not prove the original 31I cause or a
cable fault. VM068 602 full-symbol/579 image-only methods and 24 real-client
scenarios PASS; macOS 579 PASS. Frozen I202/host6 unchanged. Native 31J NOT RUN.
This entry supersedes older host-only holds below; historical evidence stays.

**Remaining gate:** M1 independent intake and both documented offline commands.
Then one fresh human-started session can establish actual primary enumeration
and run the unchanged CPU1 campaign. No new boot image, client update, M1 reboot
or security/volume change. If no primary appears within the bounded wait, return
to macOS and retain classified evidence; no reconnect or attempt reset.

**Hardware blocker unchanged:** CPU1 first instruction/recorder and Linux SMP
are unverified; power/state transitions alone do not prove execution. All 18
heterogeneous cores, performance/efficiency parity and comfortable native use
remain future validation. No further firmware hypothesis is justified by a
host-only connection failure. Handoff: `tools/m1n1-client/attempt31j-instructions.md`;
outcome table: `research/native31j-connection.md`.

## Current — 31J host empty-output condition observed; native wrapper pending

**31J host-only diagnostic completed once, exit0**, on handoff/execution
`aa3f668`, with M5 remaining in macOS. **6 source pins /19 synthetic methods
PASS**; one cached query returned exact empty stdout, stderr absent:
`empty_stdout_unresolved`, phase=parse, inventory_classified=false,
primary_verified=false, native_ready=false. **0 device opens/target requests**.
Empty output is not a parsed empty list or measured zero interface count; no
primary-candidate count exists. This confirms the empty-query condition on M1
now, not the precise cause of the earlier31I failure. No restart,31I rerun,
serial handshake or settings change. All202 frozen31I pins and prior31B–31I
receipt digests unchanged. **Native31J HOLD/NOT RUN; CPU1 unverified; Linux SMP
NOT RUN.** M5 next prepares its separately reviewed discovery/connection wrapper;
no native readiness from this result. Full sanitized result:
`native/boot/attempt31j-host-m1-2026-10-21.json`; report:
`native/boot/attempt31j-host-m1-2026-10-21.md`.


## Current — helper discovery must be verified; native31J on hold

**31I is consumed; native31J HOLD / NOT RUN. Do not restart either Mac yet.**
The latest M1 result (`dec2f89`) is STOP / connect / InvalidFileException,
0.099s controller /0.526s supervisor, normal Macintosh HD confirmed+35.607s.
No completed Controller/preflight result or new CPU1 measurement exists.
Missing startup/mutation counters remain absent, not measured zeros.

Offline review found an unhandled empty `ioreg` stdout case and a coverage gap:
31I intake omitted the USB discovery suite; wrapper tests mocked discovery and
VM protocol tests began below it. M5 read-only reproduction confirms that a
successful no-match cached-registry query can return zero bytes and trigger
this parser exception. Apple public source corroborates that behavior;
attempts17/18 show the same historical symptom. Actual31I input was not saved,
so its precise cause remains unconfirmed. Firmware/CPU conclusions unchanged.

The separately versioned31J host diagnostic and regression tests distinguish
command/parse/tree/identity/path outcomes without opening USB or retaining
identifiers. New findings and validation live under `research/native31j-host-discovery.md`
and `native/boot/attempt31j-host/`. All202 frozen31I inputs remain unchanged.
No new native controller, CPU-start change, image or live attempt is released.

M1 now: follow `tools/m1n1-client/attempt31j-host-instructions.md`, run tests and
one host-only check while M5 stays in macOS, then publish sanitized results.
Target absence in this state is expected; diagnostic completion is not native
readiness. M5 then reviews the precise host result and integrates a separately
pinned connection wrapper with31I's unchanged combined CPU campaign. The later
fresh lab session should verify primary-interface discovery before consuming
its native run. No retry/reconnect after target execution, no arbitrary port,
boot/security change, receipt reset or macOS modification.


## Current — 31I discovery failure before preflight; no new CPU1 data

**31I session consumed: STOP / `connect` / `InvalidFileException`**, execution
`ca8d7ac` after handoff `89a0947`. Controller/supervisor exits1/1, elapsed
**0.099/0.526 s**, no supervisor deadline. Minimal connection-stage result:
controller preflight was not reached; no reset decision, PS/core-state/entry
measurements or CPU1 start evidence. Mutation/start counters are **absent**, not
measured zeros. **Linux/native SMP NOT RUN; CPU1 unverified.** Two complete
private journal records retained, no retry/reconnect/further target command.
Human confirmed usual Macintosh HD +35.607 s, within90s. Installed boot021,
client, package and all settings unchanged. 202/186 new/frozen pins and prior
31B–31H receipts unchanged;429 image-only methods PASS; M1 full symbols NOT RUN.
**Likely host discovery plist parse**, based on source and synthetic empty/
non-plist inputs producing the same exception; actual stdout/traceback not
retained, cause unconfirmed. Three offline parser cases, zero real registry
queries/USB opens/target requests; no source fix. M5 next reviews the discovery
failure and prepares a separately pinned remedy before another human-started
session. Evidence: `native/boot/attempt31i-2026-10-21-result.md` and sanitized
minimal controller/supervisor JSON. Frozen pre-execution NOT RUN text is historical.


## Historical — 31I independently ready before the consumed session

M1 pulled **`89a0947`**; **202 source pins / 429 image-only methods PASS**,
no skips/fixes. Both documented offline commands and retained13-file package
verification exit0. Clean client `57a9339`, existing boot021 image unchanged;
source manifest `5c8279f9…7b4a2c6`. Symbol mode `reviewed_layout_only`;
full-symbol checks **NOT RUN on M1**. All186 frozen31H pins and prior31B–31H
receipt digests unchanged. Hardware operations0; no real31I receipts;
restart_ready false (expected). **Native31I/Linux SMP NOT RUN; CPU1 unverified;
live attempts0.** Publish before fresh human start/independent90s timer.
The firmware-backed gate corrects31H's unsupported upper63:48-zero assumption;
full mirror/address/lock/low-field/guard checks remain. No new target operation:
same bounded starts/recorder, up to8 PS and8 opaque core-state reads, conditional
callbacks/park. Upper semantics and effective reset route remain UNKNOWN;
core-state access remains exploratory. No routine M1 reboot/policy check,
extra core, new settings/write, retry/reconnect or Linux continuation.
Evidence: `native/boot/attempt31i-m1-offline-2026-10-21.md`.


## Current —31I corrects diagnostic refusal; CPU1 execution remains unresolved

**31I is ready for independent M1 offline intake; native31I/CPU1/Linux SMP
NOT RUN/unverified.** 31H stopped before mutations or CPU1 starts because our
preflight incorrectly required upper reset-readback bits to be zero. Retained
matching-board REA plus fresh original-byte/LLVM validation confirms that the
firmware comparison excludes those bits. Their meaning remains **UNKNOWN**;
this corrects our check, not a demonstrated hardware startup defect.

The separately pinned31I controller retains exact address/lock/low-field/full
mirror equality and guarded-read requirements. It adds no target operations to
31H. Same existing CPU1 starts, RAM recorder, up to8 PS and8 opaque core-state
reads, conditional requests/park, time bounds and first-fault stop. The combined
measurements31H never reached now fit one session. Core-state access remains
exploratory; fields alone cannot establish reset release or instruction execution.

**VM067 PASS:452 full-symbol methods,429 image-only methods,24 actual pinned-client
scenarios;202 source pins. macOS image-only429 PASS.** Actual31H public-report
regression, all65,536 synthetic upper-field patterns, success/timeout exact
transaction parity and independent review PASS. All186 frozen31H pins unchanged.
Fresh firmware validation:233 words/932 bytes, zero mismatches. No native
speedup or all-core support claimed. Findings: `research/native31i-readback.md`;
review/validation: `native/boot/attempt31i/`.

M1 next: follow `tools/m1n1-client/attempt31i-instructions.md`, publish independent
readiness, then wait for the human's fresh M5 lab start. Existing boot021/boot042
package; no image transfer, install, routine M1 reboot or policy check. One
90-second-bounded session, immediate Macintosh HD return. No retry, extra core,
new power/security write or Linux continuation. Preserve consumed31A–31H and
frozen navigation. This entry supersedes older instructions to hold the unexplained
readback gate: the comparison is now independently established; upper semantics
and effective CPU1 entry remain unknown. macOS/settings/installed boot021 intact.


## Current — 31H unexplained high reset field requires offline review

**31H consumed: STOP / `preflight` / `reset_format_requires_review`** on
execution `1910070`, handoff `c89faf7`. Existing two reset-mirror reads and
immediate guard acknowledgements completed, error null, mirrors equal. Both:
firmware field `image_base`, bit11 false, bits10:1 zero, bits47:42 zero, but
bits63:42 **nonzero** and upper bits63:48 present. Strict gate refused the
unexplained high field. Exact entry/effective reset route remain **UNKNOWN**.
**0 mutation intents, 0 CPU1 starts, no RAM recorder publication, PS/core-state
reads or callbacks.** RAM/UART and live ADT/all18 routing checks passed;
permission/publication stages were not reached. Linux/native SMP **NOT RUN**.
Controller 2.045 s, supervisor 2.457 s, exits 1/1, no supervisor deadline.
Human confirmed usual Macintosh HD +37.692 s, within 90 s. No retry/reconnect/
rollback/further target command; installed boot021/client/macOS/settings intact.
186 pins/344 image-only methods PASS; M1 full-symbol checks NOT RUN. M5 next
traces exact reset-field ownership/format offline; do not relax the gate or
invent a hook/write from this result. Private receipts retained; sanitized
report/final JSON: `native/boot/attempt31h-2026-10-21-result.md`.
Frozen pre-execution NOT RUN wording is historical; this result supersedes it.


## Historical — 31H offline readiness before the consumed session

M1 pulled **`c89faf7`**; **186 source pins** and **344 image-only methods
PASS**, no skips/fixes. Both documented offline commands exit 0; retained-package
intake verifies all 13 files and the existing boot021 image. Clean client
`57a9339`; manifest `00fefcb2…defc155`. Symbol mode `reviewed_layout_only`;
full-symbol checks **NOT RUN** on M1. Hardware operations 0, restart_ready false
(expected), no real 31H receipts; prior 31B–31G evidence digests unchanged.
**Native 31H/Linux SMP NOT RUN; CPU1 entry unverified; attempts 0.**
Publish before fresh human start with independent 90 s timer. Healthy M1 needs
no routine restart or policy recheck. Same CPU1 starts/recorder; existing two
reset-mirror reads gain strict format gates, with at most eight added fixed
32-bit core-state reads. Register access and t6050 semantics remain unverified;
opaque low bytes cannot prove execution/reset/running state. No extra core,
retry/reconnect, new power/security write or Linux continuation. Installed
boot021/client/macOS/settings intact. Evidence:
`native/boot/attempt31h-m1-offline-2026-10-21.md`.


## Current — CPU1 entry unresolved;31H informative campaign ready offline

**31H is ready for M1 offline intake; native31H/CPU1/Linux SMP NOT RUN.**
Matching-board mBoot REA resolves the reset field as bits41:11, but the reviewed
caller aligns its input to4KiB; no cold-entry redirect or new startup write is
justified. Seven firmware dossiers/1,537 independent instruction words checked.
The current raw-mode effective reset destination remains unknown.

The new controller preserves the existing two RVBAR reads precisely and refuses
unexplained formats before mutation. It combines existing PS/entry evidence with
at most8 exploratory32-bit CPU_IMPL+0x100 reads (guarded baseline, then unchanged
fixed helper). Low bytes are opaque; they cannot prove execution/reset release.
Same CPU1 starts/vector recorder, no extra core, stop/power/security write or
Linux continuation. First fault/deadline stops with partial evidence.

**VM066 PASS:367 full-symbol methods,344 image-only methods,24 actual pinned-client
cases;186 source pins. macOS image-only intake344 PASS.** Independent review
repairs preserve journal failures and deadlines. No native speedup claimed.
Validation/review: `native/boot/attempt31h/`; findings:
`research/native31h-reset-entry.md`; outcome table: `native/boot/attempt31h-plan.md`.

M1 next: follow `tools/m1n1-client/attempt31h-instructions.md`, publish independent
readiness, then wait for the human's fresh M5 lab start. Existing entry/package;
no new transfer/install or routine M1 reboot/policy check. One90-second-bounded
session, immediate Macintosh HD return. Preserve all consumed31A–31G evidence
and frozen navigation. macOS, volumes, security and installed boot021 unchanged.

## Current — 31G PS actual transition observed; execution/reset still unresolved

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


## Historical — 31G independent intake PASS; physical power/entry evidence pending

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


## Current — CPU1 execution unresolved; 31G observes power separately

31F remains the latest native evidence. Neither acknowledged start stores nor
CPU0 recorder readback establishes physical release, effective reset target or
CPU1 instruction visibility. 31G is offline-ready, native NOT RUN, and adds
bounded per-domain PS observations plus live topology binding. It will not
claim an active PS encoding proves execution. No CPU1 address/mask change is
supported by the fresh REA/observed topology.

The later-cluster four-core-mask assumption is addressed by an original table
planner tested across all18 cores; that does not solve CPU1 or authorize an
additional core. All-core scheduling, coherence, frequency/energy calibration,
GPU acceleration and macOS-equivalent efficiency remain unverified. Next:
M1 offline intake and one supervised session under attempt31g instructions.

## Current — 31F no first marker; effective entry/visibility unresolved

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


## Historical — 31F independent intake PASS; physical CPU1 evidence pending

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


## Current — CPU1 entry/visibility; 31F removes pre-store blind spot

31E is consumed: CPU0 publication/permissions passed but CPU1 entry remained
unobserved. **31F is ready offline; native31F/Linux SMP NOT RUN.** The original
168-byte vector-first recorder stores before system-register reads, retains
unexpected identities, and commits EL/cache observations separately. It replays
the original instruction; the vector also serves synchronous exceptions, so a
marker alone is not reset provenance. Observe after the first start and stop
before the second on progress/error; only verified arrival permits eight timer
requests and final park. No speculative power writes or Linux continuation.

**217 distinct VM Python methods PASS; 194 M1-style image-only methods PASS;
138 source pins.** GNU/Clang byte equality, real pinned-client/parser paths,
213 mutation failures, 2,838 interleavings, 332 instruction-boundary fault stops
and two retained DT topology checks PASS. Review/validation:
`native/boot/attempt31f/`. No native performance improvement is claimed.

Exact topology: **12 Performance (ADT M, clusters0/1) +6 Super (ADT P, cluster2)**.
CPU1 shares CPU0's Performance cluster. New offline auditor and bounded Linux
sysfs collector preserve this mapping; current capacity/power numbers remain
uncalibrated. See `research/cpu-topology31f.md` for class/cluster acceptance.

M1 next: current `tools/m1n1-client/attempt31f-instructions.md`, offline intake,
publish readiness, then wait for the human's fresh M5 lab start. Existing entry
and package only; healthy M1 needs no reboot. One90-second-bounded session,
immediate Macintosh HD return. No new transfer, installation, policy check,
security/volume/storage operation or macOS modification. Old attempts frozen.


## Current — 31E CPU0 publication PASS; CPU1 entry/visibility unresolved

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


## Historical — 31E independent intake PASS; physical CPU1 evidence pending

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


## Current — native31E intake and physical CPU1 evidence pending

The bounded recorder controller is implemented and independently reviewed.
181 VM methods, real pinned-client/parser paths and independent GNU/Clang byte
comparisons PASS. M1 must independently verify the 112-file source snapshot and
publish readiness before the fresh human lab start. No additional offline
implementation blocker is known. See `native/boot/attempt31e/controller-validation.md`.

CPU0 translation/readback cannot prove CPU1 instruction visibility or incoming
MMU/cache state. Those observations, then verified entry/timer callbacks/parking,
are the next hardware gate. No Linux SMP or performance/efficiency result exists.
After successful entry, prepare two-core Linux timer/IPI/coherency and renderer/
memory measurements before cluster expansion. Storage and N1 remain separate gaps.

## Historical — native adapter pending before this turn


31D's no-record timeout is not a PC or zero-execution measurement. The new
offline lab passes 110 VM methods and two independent assembler comparisons;
its original 204-byte recorder avoids dependence on the normal C stack and
console for initial telemetry. The classifier also handles the pinned binary's
MPIDR-first publication. No native fix is established.

Remaining concrete work: bounded native adapter, effective existing write-alias
permission validation, exact RAM-code/cache publication, fixed-range record
reads, complete failure-path coverage and independent review. Neither the
instruction model nor the proposed Device-memory stack closes those gates.
No restart is requested; M1 can verify the offline package. After entry, Linux
two-core timer/IPI/coherency and renderer/memory measurements still precede
cluster expansion. Storage and N1 transport remain independent native gaps.
See `native/boot/attempt31e/validation.md` and `roadmap.md`.

## Current — 31D no reset record after console isolation and two starts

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


## Historical — 31D offline gate PASS; CPU1 entry still unverified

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

## Current — 31C CPU1 arrival timeout after two acknowledged start writes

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


## Historical — 31C offline gate PASS; CPU1 entry unobserved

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

## Current — 31B consumed at RAM-bound preflight; CPU1 entry unobserved

One supervised run on `a6ced17` returned **STOP / preflight / `ram_bounds`**:
controller exit 1 in 0.781 s, supervisor 1.192 s, no deadline. **Zero mutation
requests, CPU-start writes attempted/acknowledged and completed requests.** No
helper allocation/upload, CPU1 setup or start. Human Macintosh HD return
confirmed at +57.883 s, within 90 s. No retry or further target command.

The physical RAM-range predicate refused before full relocated-text/features/
fresh-RAM checks and every explicit mutation. Actual bounds were not recorded;
the exact failing numeric component is unknown. M5 must review the predicate
and pinned BootArgs interpretation offline and add a representative regression
fixture before selecting another reviewed observation/fix. This does not prove
a hardware or CPU1 fault. Preserve receipts and the existing guard; frozen
checklist readiness text is superseded. **CPU1 entry, Linux/native SMP and
renderer tests NOT RUN.** macOS/settings unchanged; routine rechecks waived.
Evidence: `native/boot/attempt31b-2026-10-21-result.md` and its sanitized JSON.

## Historical M1 controller31B offline gate PASS; CPU1 entry unobserved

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

## Current native evidence — census31A mirrors match; execution still untested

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

CPU1 first-instruction/reset-state/park behavior, concrete RAM deployment, Linux
spin-table/two-core DT and timer/IPI/coherency validation remain blockers. The
matching mirror does not close them. Native renderer integration, stability,
performance, thermal/energy, GPU/N1/ANS support remain separate work.


## Historical M1 census31A offline gate; target unobserved at intake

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


## Historical preparation — revised attempt31 / census31A intake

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

### Historical offline latency diagnosis — 2026-10-21

Attempt31 remains **HOLD**; no native images or boot instructions are released.
Original compositor tracing and CPU/RAM/pixel references are implemented and
VM-tested. In the real Omarchy VM workload, terminal first-buffer delays of
812–976ms included785–953ms inside rendering. A separately gated drain split
roughly174ms of scene work from52ms of final-pass work. Four configured renderer
workers on six VM CPUs reduced terminal first-buffer delay to about42ms and
full callbacks from250ms to60ms; clients stayed on one CPU. This is VM-only
sensitivity, not native SMP or a prediction of physical presentation/energy.

Native throughput/bandwidth and the entire physical3–5s interval remain open.
Prioritize native SMP/renderer threading and verified G17 GPU interfaces over
another copy-only trial. REA checked152 GPU instruction words; one decompiler
boundary was rejected and the other has unresolved dispatch. No guessed GPU
register sequence was deployed. Tests, references and limitations:
`native/boot/attempt31/diagnosis/README.md`. M1 reads
`tools/m1n1-client/attempt31-diagnosis-update.md` and keeps the current hold.


## Attempt31 candidate prepared; native effect remains open — 2026-10-21

Original opt-in final-copy code reduces full-damage callback medians about 25%
in a headless VM crossover and passes exact pixel/fallback checks. It does not
resolve the native 256 ms tiny-damage floor, prove physical presentation or
supply macOS-class CPU/GPU/energy performance. Both new images and instructions
are under attempt31; the next gate is M1 intake and one human-started A/B.
See `native/boot/attempt31/validation.md` for test scope and limitations.

SMP reset-entry/state, thermal/idle and safe frequency policy, GPU acceleration,
independent N1 Wi-Fi, ANS storage and read-only access to macOS files remain
separate blockers. CPU0 is observed near 2.65 GHz, not proven stuck at a low
speed. Anonymous executable samples are not yet identified rasterizer code.
The earlier auxiliary-renderer warning interpretation is corrected in
`native/boot/attempt30/vm-evidence-addendum.md`; those warnings do not prove
failed display commits. Original macOS/security/volumes remain unchanged;
routine policy checks remain waived. No native attempt31 result yet.

## Current evidence — attempt30 quantifies expensive desktop work; delay remains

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

High control CPU and queued IPC support draw/event-loop investigation. Anonymous
executable samples need attribution; callbacks are not photon timing. Human app
completion within the45s window is unverified. Keep one-core/software-rendering,
SMP entry, bounded DVFS/thermal, independent N1 Wi-Fi and ANS storage open. No
new live operation or renderer compromise selected. Source-pinned historical
checklist remains unchanged; consumed result supersedes its NOT RUN heading.


## M1 attempt30 offline gate — PASS, native timing unknown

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


## Current preparation — attempt30 isolates desktop stalls

**Attempt30 offline preparation PASS; M1 intake pending; native/live NOT RUN.**
Reviewed M1 attempt29 (`1b1153d`): normal sampled memory attributes and actual
huge backing did not explain persistent desktop delay. Keep the working
attempt28 pair/boot042; transfer only the new **163,840-byte desktop30.tar**
(`26a36600…1f07`). Original Wayland controls, main-thread software CPU samples,
process CPU seconds and IPC observations precede one 45s human menu/typing test.
No frequency, renderer-policy, module, extra-core, storage or boot/settings change.

Three REA CPU-policy dossiers/443 instruction words cross-checked; two whole-
function decompilations rejected. Only bounded behavioral evidence informed
original Linux measurement code. Exact retained Omarchy userspace passed VM
client/sampler sanitizers, three phases, RAM-only receiver/native-identity and
retry refusals; **129 Python methods PASS**. Full-damage callback medians
132.142/129.039ms versus small-damage 18.249/20.781ms in the VM only. No native
speedup, efficiency or parity claim. Preliminary color-management A/B gave no
useful gain; that setting change was rejected. All known limitations and failed
harness iterations retained in `native/boot/attempt30/validation.md`.

M1 next: `tools/m1n1-client/attempt30-instructions.md`, offline intake and
published readiness, then one human-started filmed boot with fixed 600s root-
switch return window. Retain both existing images; do not replay earlier
collectors. Preserve Macintosh HD/default/Full Security and current Boot Lab;
routine policy checks remain waived. Other agents' jobs047/048 untouched.

Native CPU parity still requires secondary-core entry/coherency/timer/IPI,
bounded DVFS and thermal observation, then calibrated scheduler capacity and
frequency invariance. GPU rendering is a separate constraint; simply raising
clocks cannot promise macOS-class latency or efficiency. Native measurements
select the next change; this handoff is not a performance repair.

## Completed evidence — attempt29 memory observations do not resolve desktop delay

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

Normal sampled cacheability and actual larger huge backing do not prove whole-
system memory health or isolate TLB/cache/controller causes. Small fixed-order
base/huge differences need controlled replication before attribution. One core,
software rendering, absent power/thermal data, independent N1 Wi-Fi and ANS
storage remain open. The diagnostics need no on-boot repair; the attempt is
consumed. Preserve the two local parsing mistakes and userspace warnings in
the result. No source/gate repair or target retry occurred.


Status legend: 🔴 hard blocker (no path today) · 🟠 blocked pending research or
upstream work · 🟡 pending user approval or action · 🟢 resolved.

## Historical preparation — attempt29 isolates memory effects

Offline bundle and launcher validation PASS; native memory29 readings remain
NOT RUN. Before selecting a CPU/fabric change, inspect live architectural cache
attributes and page/locality effects on the observed CPU0. The macOS reference
is highly QoS/placement-dependent, so attempt28's large-load latency does not
alone prove an OS memory fault. DCS request path identified by bounded REA;
physical register mapping and actual memory-clock telemetry remain unknown.

M1 follows `tools/m1n1-client/attempt29-instructions.md`, receiving only the
143,360-byte new bundle and retaining the working attempt28 image pair. M1
readiness on `b828d42` now PASS: exact bundle/four member hashes, retained
pair/package, source pins, 106 methods PASS / 2 legacy-fixture skips, helper/key
checks. Offline blockers: none for this scope. Native readings still NOT RUN;
no real window armed. Fresh M1 restart/cable procedure and human start precede
one attempt. See `native/boot/attempt29-m1-offline-2026-10-20.md`.
No native speedup or parity claim.
SMP/performance-core entry, graphics, thermal/idle, N1 and persistence remain
open. Original macOS/boot settings unchanged; routine checks stay waived.

## Latest native evidence — attempt 28, 2026-10-20

The explicit no-write CPU module initializes: policy0/userspace, command
`0x0000000000400106`, p-state 6 mapped to 2.652 GHz; short dependent-ADD
estimate 2.650/2.651 GHz. Actual core identity is now observed, not assumed.
No thermal zones, energy or power data; no frequency transition was tested.
**User explicitly flags memory as a possible app-slowness factor.** The new
32/128 MiB dependent-load medians are about 332–337 ns, requiring matching
macOS/core/protocol evidence and causal testing before attribution. Old chase
protocol numbers are not a direct comparison. Desktop delay remains massive;
typing accurate, menu pollers zero before/after this sequence. One attempt/send,
no faults or retry, return within +560/600 s. See
`native/boot/stage-b-2026-10-20-attempt28-result.md`.

## Current workstation acceptance blockers — 2026-10-20

The user wants full CPU performance/efficiency, independent built-in Wi-Fi
and fast persistent storage before moving their main work into native Omarchy.
See `native/boot/post-attempt27-plan-2026-10-20.md`. The next preparation is the
separate CPU experiment; the old storage-attempt-28 assignment is superseded.

* **CPU:** one online core; native command/OPP observation now passes and the
  short clock estimate is about 2.65 GHz. Requested-state mapping is not clock
  telemetry. Usable thermal observation and an explicit reviewed cap still
  precede a first increase. SMP compiled,
  secondary entry unresolved; known mask correction is not a complete fix.
  Power/thermal telemetry, idle retention and scheduling remain separate work.
* **Desktop:** software rendering and severe reported menu/app delay. A six-second
  1% busy sample proves neither frame latency nor low power with `idle=nop`.
* **Wi-Fi:** N1 PCIe/DART/ACIPC transport and WLAN integration not demonstrated
  natively. The working M1 relay is not independent built-in Wi-Fi.
* **Storage:** real ANS path untested; read-only VM tests do not establish it.
  RAM-root work is ephemeral. Writes/persistence need a separately defined
  target; APFS and hardware-bound unlock are additional macOS-file dependencies.

Attempt 28 build/controller tests pass; exact-pair VM boot validation PASS;
the first harness-only failure is retained in the validation record.
M1 intake on `7c757eb` is now PASS: exact new pair/embedded pins and assets,
13 package files, 15 source pins, 154 test methods PASS / 2 legacy fixture
SKIPS, helper/key/SSH checks PASS. Offline blockers: none for this scope.
That preboot record is historical: native attempt 28 is now consumed, with
core/state/policy observed and thermal data absent. No live frequency write or
additional attempt ran. See the latest result above; no new policy/settings
change or repeated routine check.

## Current status — attempt 27 delivery works; desktop latency remains open

The first native two-stage transition PASS: verified root transfer 28.1 MB/s,
RAM unpack/switch, second USB link, SSH, automatic keyboard and single rerun.
The human's `omarchy` typing had no extra letters with repeat delay 1000 ms,
but application opening still has a massive delay. Runtime weather JSON PASS;
menu-poller cleanup after the complete menu sequence is INCONCLUSIVE (no after
snapshot). No new CPU-frequency or rendering-speed measurement. The prior
single-CPU/software-drawing evidence still motivates separate CPU/display work;
it does not establish this run's actual clock or a guaranteed fix.

Known hardware-provisioning/UFW/document-portal failures remain. Stage one still
logs unused-port sshd exits, and teardown has udev transaction conflicts despite
a successful new gadget bind. Local key-parser/dependency error corrected;
desktop timing cap overrun recorded. Human returned to Macintosh HD, run's M1
processes stopped, no retry/settings change. Native storage, DVFS/SMP and next
attempt NOT RUN. Details: `native/boot/stage-b-2026-10-20-attempt27-result.md`.

## 🟢 Resolved offline — the M1's macOS has no CDC-EEM driver (attempt 17)

boot036's gadget was CDC-EEM; macOS 26.0.1 on the M1 never claims it (stub
kext, not loadable). boot038 switches the functions to CDC-ACM (kernel-log
serial port) + CDC-ECM, whose macOS drivers are loaded on the M1; everything
else is byte-identical. Open until attempt 18: whether the dwc3 interrupt-IN
notification endpoint transmits on this hardware. See
`native/boot/boot038-control-channel-2026-10-16.md`.

## 🟢 Resolved offline — E1 MTP probe stopped on a NameError

Class-scope lookup of a function-local import in `mtp_probe.py` (and
`pmgr_probe.py`). Fixed, with tests that build the live API. Rerun needs the
M1's re-verification and the human's go.

## Historical attempt-27 preboot update — 2026-10-20

M1 offline intake `eff1716` PASS; user confirms its restart. The user explicitly
omits further routine policy checks: they are no longer a preboot blocker.
No fresh policy result is claimed. Next is the human's existing Boot Lab proxy
boot and M1's bounded attempt-27 launch. Native outcomes remain NOT RUN.

## Historical status — attempt 26: the keyboard works; the blocker is the desktop's speed (one slow CPU, software drawing), not the input path

Attempt 26 switched the M5's own keyboard on over SSH (RTKit, DockChannel, `hid-apple`, a 2 MiB ring, `/dev/input/event0`) and ran 63 min
34 s with no kernel fault line. Typing works but the desktop is unusable: after almost every key the one CPU runs at 91 to 100% for 0.8
to 6 s, because Hyprland draws the 3456×2160 screen in software (a frame costs about 0.47 s); the key release waits behind the frame, so
the terminal's 250 ms auto-repeat fires about 14 times per tap. A stopgap is verified: `input.repeat_delay` 1000 ms gives 10 of 10
characters and half the CPU per tap; animations off changed nothing. Open: a cheaper frame (the full-screen wallpaper and notification
overlay layers, damage on the `simpledrm` path), SMP, the CPU's speed state and a display/GPU driver (the structural fix; `roadmap.md`
Phase 3 and later); the leaked `omarchy-menu-select` pollers (7 to 12% idle CPU); the trackpad (no driver on `multi-touch`); no storage
(attempt 28, after attempt 27's two-stage delivery); the early `cs` power-domain and `kvm_arch_timer` errors (unchanged since attempt 19, effect still unknown). See
`native/boot/stage-b-2026-10-19-attempt26-result.md`.

Offline continuation, 2026-10-19: menu-poller cleanup, repeat delay, keyboard
service/rerun and weather/SSH changes now pass job045's VM checks in candidate
root `5eaa2fdb…6d345`; native ordering is still untested. The cpufreq experiment
compiles and passes its offline tests, with no measured native speed, power or
thermal result. SMP evidence confirms the start-mask stride problem but leaves
raw entry unknown. Job049 has now passed both rejection/switch and fresh normal-path VM runs
on the new pair. Commit/publication review was approved on 2026-10-20.
M1 offline attempt-27 intake now passes with documented test limits (215 methods
pass, two legacy-fixture skips; system LibreSSL test limitation, bundled OpenSSL
proxy pass; test-only source-label and device-EOF race fixes). Both image hashes
and embedded pairing agree. Still needs fresh M1 restart/cable procedure, fresh
read-only M5 policy/default confirmation and the human's start. Native/live NOT
RUN. See `native/boot/attempt27-m1-offline-2026-10-20.md`. Native USB
rebind and automatic keyboard startup remain untested. The VM also retains earlier hardware-provisioning, UFW and document
portal failures. See `native/boot/subagent-review-2026-10-19.md` and
`native/boot/attempt27-two-stage-validation.md`.

## Historical status — attempt 25: the USB link is no longer a blocker; what remains is the machine itself and the boot path (superseded by attempt 26)

Attempt 25 ran SSH, the clock step, web access through the M1 and a signed-in Claude Code on the M5 over the USB byte pipe for
16 minutes (about 25 to 27 MB/s each way, no kernel fault line, two interfaces and two user clients on one device). Agents on the
machine have sudo, the web through the M1 and a way to reach it. Open, none of them a link blocker: one CPU (`maxcpus=1`, no secondary
cores started), no GPU or display acceleration, no power management and no input; stability beyond 16 minutes and under load; ports 2
and 3 (never cabled); the 8-minute m1n1 upload (the link is five times faster); and image hygiene seen in the run (`claude` opens
Chromium on the M5 from an SSH session, `archlinux-keyring-wkd-sync` fails and retries every 300 s, idle sshd restarts on unused
ports). See `native/boot/stage-b-2026-10-19-attempt25-result.md`.

## Historical blocker — attempt 24: the log link works one way; host-to-device data, a console, a network and SSH are untested (resolved by attempt 25)

Attempt 24 (boot041) streamed the M5's kernel log to the M1's read-only reader for the full ten minutes (218,079 bytes, no gap,
fault count 0, `pend 0/0`, no BUSERR). Nothing yet shows the other direction: bulk OUT never carried a transfer (`1o h17 d0` all
run), the reader never writes, and no network function (ECM, NCM) or SSH has run on this DT. Open: a bulk-OUT test (a read/write
M1 client is new code, written and reviewed on the M5's request), ECM or NCM on boot041's DT (attempt 18's ACM + ECM stop may
have shared the DART cause; Hypothesis), throughput, stability beyond ten minutes or under load, and more than one attached
controller. Agents on the machine still need the link. See `native/boot/stage-b-2026-10-18-attempt24-result.md`.

## Historical blocker — attempt 23: the DMA fault is on the DART instance the Stage-B DT omits; Linux's only handler reads the other instance (fixed by attempt 24)

boot040 (attempt 23) repeated attempt 21's stop with the DART made visible. The USB DART is version 2.4; port 1's fault interrupt
(IRQ 43) storms from kernel 3.93 s and the handler for the DT's instance 1 finds nothing pending every time until the kernel
disables the line; at the first bus error the register snapshot shows the sibling instance 0 (not in the DT, never programmed:
`en 0`) with `pend 1` and a stream block holding address `0x3ffff35800`, instance 1 with `pend 0`. Likely, not tested: the
controller's DMA also goes through instance 0, which has no translation, so it faults there and wedges the IN endpoint (the M5's
candidate A: Asahi's two-DART wiring). The capture stopped at 25,911 bytes; no endpoint-0 error. Open: that listing both
instances fixes it, whether stream 0 carries data or descriptors, bulk OUT, and a stream that survives. Attempt 24 listed both
instances and the stall did not recur (one run). See `native/boot/stage-b-2026-10-18-attempt23-result.md`.

## Historical blocker — attempt 21: bulk-IN data stops after 36,909 bytes; the M5's dwc3 flags BUSERR and an apple-dart interrupt storm follows (explained by attempt 23)

boot039's bulk-only function enumerated (+3.88 s), macOS configured it (+8.05 s) and published its vendor interface with no driver
bound, and the M1's read-only reader opened it and read 36,909 bytes (476 intact records of the M5's early kernel log); the stream
then stopped for the remaining 10 minutes, with the link up and SOFs counting. The M5's own status line (video) shows `BUSERR` on
port 1's dwc3 from the first heartbeat after the configuration, its interrupt counter frozen (`irq146`, `ev0`), `1in` with 17
hardware TRBs and a frozen dequeue index, the log FIFO full (`q8192`); Linux printed `irq 43: nobody cared` (`handlers:
apple_dart_irq`) and disabled the IRQ at 9.956 s (the digit is the weakest reading). EP0 stayed healthy (zero timeouts in 10
minutes) and the TX FIFOs are sane (199 words each). Likely, not tested: a DMA fault through the USB DART (mapping, window or
stream) whose error interrupt the Linux handler does not recognise on t6050. Open: which DART, the faulting address, bulk OUT, and a
stream that survives. See `native/boot/stage-b-2026-10-18-attempt21-result.md`.

## Historical blocker — attempt 18: macOS configures the ACM + ECM gadget, then control transfers time out; no serial, no network (a bulk-only function did not reproduce it in attempt 21)

boot038 enumerated (+3.95 s) and macOS selected configuration 1 (+8.45 s), but no interface node was
published, no ACM or ECM driver attached, and the device's control endpoint then timed out four times
before a transaction error (attempt 17's EEM gadget had none). On the M5 the UDC reads `configured`
while `usb0` stays down; Linux itself is healthy (ladder, 60 s milestone, heartbeats to 113.7 s).
Likely, not tested: the interrupt-IN notification endpoints ACM and ECM add (`ncm-interrupt-ep-disabled`
in the ADT). Open: a gadget with no interrupt endpoint (bulk-only vendor function, read from user space
on the M1), and dwc3 debugfs state in the heartbeat. See
`native/boot/stage-b-2026-10-16-attempt18-result.md`.

## Historical blocker — macOS 26.0.1 has no EEM driver, so the USB control channel cannot come up (attempt 17)

Attempt 17: Linux's three device-mode dwc3 controllers, three CDC-EEM gadgets and key-only dropbear all
started and the M1 enumerated the cabled port within 8 s, but macOS attached nothing to the EEM
interface (`com.apple.driver.usb.cdc.eem` is not in its kernel collection), so no interface or SSH
exists. Open: choose ECM, NCM or ACM serial (macOS loads ECM and ACM today) and resolve the
interrupt-endpoint question (`ncm-interrupt-ep-disabled`). See
`native/boot/stage-b-2026-10-16-attempt17-result.md`.

## Historical: Baseline reached — attempt 16 (boot035) ran the whole release ladder; SMC-versus-host attribution open

With the seven SMC-owned domain nodes removed from the Stage-B DT, Linux released all
74 boot-on unclaimed domains one at a time, completed the ladder at 57.3 s and kept
heartbeating to >= 108 s with PID 1, one CPU and the 60 s milestone. No reset, no M1
panic. Whether the SMC domains (or simultaneity) caused attempt 14's reset and the SMC
domains (or the M1's own reset) attempt 15's is not separated, since attempt 16 changed
both. See `native/boot/stage-b-2026-10-15-attempt16-result.md`. Remaining blockers: a
Linux control channel and RAM root, SMP, idle/DVFS, display, GPU.

## Historical Stage B blocker — SMC-owned domains in the Stage-B DT (boot035 prepared)

Both native resets followed the release of an SMC-owned `smc_i2cm` power domain
by ≈ 5.6 s (Likely mechanism; not proven). Asahi exposes no `smc_*` domain on
any SoC. Boot035 removes the seven from the Stage-B DT and keeps everything else
identical; attempt 16 (NOT RUN) should run the full release ladder and 180 s.
See `native/boot/attempt15-review-2026-10-15.md`.

## 🟢 Resolved — the SSH key for boot036 (control channel)

The M1 generated its own key and committed only the public half (`a6717b0`,
`SHA256:o7wtpNY0…`); boot036 authorizes exactly that key. Original note:

boot036 (prepared offline, NOT RUN) authorizes one SSH key for root on the
native Linux side. The built package carries a test key from job 041, whose
private half is only on the M5. Proposed: the M1 generates its own key and only
the public half is committed (`kernel/experiments/usb-gadget/authorized_keys`);
job 041 then rebuilds and only the initramfs changes. Needs the user's choice
before attempt 17. See `native/boot/boot036-control-channel-2026-10-15.md`.

## Historical Stage B blocker — attempt 15 reset at ~27.7 s is confounded by an M1 host panic

Boot034 removed attempt 14's bulk sync_state power-off and the ~8.8 s reset did
not recur; Linux ran >= 27.6 s with a 17-step release ladder. The SoC then reset
silently at ~27.7-27.85 s. The M1 host kernel-panicked (Apple USB CDC driver)
at the handoff and hard-reset in the same seconds, so the ladder, step 6 (+~5.7 s)
or step 17, and a host-side USB reset cannot be separated. The controller record
is incomplete. Recommend one clean rerun of unchanged boot034. See
`native/boot/stage-b-2026-10-15-attempt15-result.md`. No retry or settings changes.

## Historical Stage B blocker — silent SoC reset ≈ 5.6 s after sync_state (attempt 14)

Attempt 14 reached native diagnostic PID 1 and reset silently at kernel ≈ 8.77 s.
Boot034 (attempt 15, **NOT RUN**) tests whether genpd sync_state powering off the
152 unclaimed boot-on PMGR domains is the trigger. The hypervisor route is blocked
at the m1n1→m1n1 chainload (hv002 session 2); hv003 (**NOT RUN**) repairs and
instruments that chainload and adds an on-screen breadcrumb strip; see
`native/hv/hv002-chainload-analysis-2026-10-14.md` and `native/hv/README.md`.
Neither establishes native Linux, SMP, graphics or efficiency.

## Current Stage B blocker — silent SoC reset ~5.6 s after native PID 1 (attempt 14)

Boot033 reaches native diagnostic PID 1 (3.152 s) with one CPU and two
heartbeats. Both GPIO controllers probe (main cache 221/216/5). The SoC then
resets at kernel ~8.77 s with no message and reboots to Macintosh HD. The
60-second liveness milestone is not reached, and the trigger is unknown.
Attempt 14 is the first to run past the GPIO controllers: ASC mailbox and SART
probes, late initcalls including sync_state, userspace and idle. M5 next:
read-only return checks and offline review of PMGR sync_state power-off, ANS
mailbox/SART side effects and the idle path. See
`native/boot/stage-b-2026-10-14-attempt14-result.md`. No retry or settings changes.

## Historical Stage B blocker — no attributed GPIO/worker progress in attempt 13

Boot032 controller including live GPIO exclusions and final DT PASS. Native
Linux is observed; final photo P05/W00/H06/D0000/I000/B00/C0000, S unclear.
Kernel heartbeat advances but no nonzero device/GPIO boundary, actual cache/IRQ
counts, return/error, PID 1 or userspace 60s milestone observed. P05 locates the
first work-flush boundary by source; exact blocked task/PC/cause unknown.
I000 with unbound D/C and B00 is not a pin 0 fault. GPIO repair remains unvalidated.

Post-attempt-13 return is now confirmed by user Full/Permissive report plus M5
original-root/build/FileVault/SIP/staged-m1n1 read-only checks. Default/installed
object/authenticated-root not rechecked; no fresh policy exit codes supplied.
Boot033 removes confirmed scheduler framebuffer overhead without changing GPIO
or bypassing drivers. Build/regression/controller/intake and generic liveness
PASS; its effect on the native stall is unproven. M1 boot033 intake, 102 cases,
hashes and Image-only delta PASS; one bounded filmed attempt 14 is next. S is now sampled by the bounded watchdog, not immediate.
Keep full recording through the stop criterion; stop by the handoff deadline
without waiting for media transfer. No reinstall or settings changes.

## Historical Stage B attempt 1 preflight stop — 2026-10-13

The authorized attempt reached target chip/packaged-marker/secondary PASS, then
KeyError before upload/handoff. Linux NOT RUN. User confirms Macintosh HD return;
new read-only return checks now confirm build/FileVault/SIP/authenticated-root
and user-supplied original Full/lab Permissive JSON. The root-lookup API defect
is fixed offline; 35 launcher/ADT tests pass, B reran 31 and package verification.
Live throw-site detail was not retained; the fix is not hardware-verified.
User now requests next-boot preparation: one corrected Stage B attempt 2 is
ready under the same protection constraints. Follow the updated checklist;
no automatic retries after that attempt. See `native/boot/stage-b-2026-10-13-result.md`. Earlier readiness and
live-version-pending statements below are historical; packaged marker now PASS.

## Latest Stage A status — 2026-10-13

USB primary identification and P_NOP are validated after `70ad452`/`974e894`:
one primary interface, one reply, exit 0, 0.158 seconds, followed by Macintosh
HD return. M5 read-only review confirms build/FileVault/SIP/authenticated-root
and staged m1n1 hash. The user's fresh JSON reports original Full/lab
Permissive, both exit 0. Default selection was not independently rechecked.

The next launcher's stale P_01 suffix gate is now fixed with the same shared
USB descriptor selector and tested `--device auto` path. Local offline payload
verification and 54 regression cases pass; M1's full controller suite is next.
Boot021/client pin unchanged. **Native Linux and live build-marker verification
remain NOT RUN.** User now authorizes one Stage B attempt after M1 confirms
readiness, then Macintosh HD return. M1 readiness is pending; P_NOP does not
resolve CPU, power, display/GPU or Linux peripheral enablement. The historical
provisioning-pending statements below are superseded by completed installation
and this status. Current checklist: `tools/m1n1-client/stage-b-instructions.md`.

## Hardware enablement

### B-001 🔴 No Linux support for t6050 (M5 Max)

* No DT exists for t604x/t605x/t8142 in mainline or any Asahi branch.
  Mainline stops at M3. Asahi has a minimal t8132 (base M4) DT from 2026-07.
* m1n1 has **initial** T6050/T6051 support (PR #610, 2026-06-29), but
  the original test reported secondary CPUs not starting. That is historical
  evidence, not a fresh test on this unit; current behavior remains unverified.
  The checked m1n1 snapshot is `57a9339` (2026-10-11). Ranked hypotheses and read-only tests are in
  `kernel/native-enablement/plan.md` §1.2.
* A local draft DT now exists (`kernel/experiments/t6050-dt/`). It has
  MPIDR-correct CPUs and 188 PMGR domains, and has never been booted.
* Asahi's M5 support page (2026-10-03) shows no active work on any block.
  The installer accepts M1–M3 only.
* 2026-10-13: F-076 resolves selected PMGR virtual targets and connects the
  `clusters` property to the startup descriptor table. Live register/branch
  selection remains unverified. F-077 supplies an optional locked-RVBAR
  startup guard; Linux regressions/sanitizers and the full `smp.o` build pass.
  It is not an SMP fix or a native compatibility result.
* Consequence: there is no validated native Linux boot on this unit yet.
* Job 021 now supplies a checksummed controller package and tested single-core
  launcher. Generic VM boot reaches diagnostic userspace; this does not resolve
  the native blocker. The lab macOS entry is installed and has booted by user
  observation; original macOS return also succeeded (M1 report `f34970e`). B
  verified matching builds and separate System/Data groups. It is not an m1n1
  entry yet: the exact payload is now staged and hash-verified on lab Data,
  but paired-Recovery checks and execution of the now-authorized lab
  policy/custom-object installation remain. Native framebuffer is unverified.
* A concrete preparation procedure now exists in
  `kernel/native-enablement/boot-entry-setup.md`: second full macOS scaffold,
  available matching 26.6.2 / 25G83 installer, paired-Recovery preflight and
  lab-only custom boot policy. The user authorized the lab macOS installation;
  installation and first lab boot are complete. Lab-only custom boot/security
  changes are now authorized, pending human execution in paired Recovery.
  Native m1n1/Linux tests remain on hold.

### B-002 🔴 GPU (AGX G17X) unsupported

* The Asahi DRM driver and Mesa support G13/G14 (M1/M2) only. M3 (G15) is
  still being reverse-engineered after an ISA and firmware-interface break.
* The M5 GPU adds matrix "Neural Accelerators". macOS FP16 GEMM reaches
  ≈ 64 TFLOP/s, against ≈ 17.6 TFLOP/s for scalar FP16 FMA.

### B-003 🔴 Neural Engine

* The ADT marks it `ane,t8132exclave`, and macOS drives it via
  `ANEExclaveProxy` and exclave services.
* The only Linux ANE driver (eiln/ane) is M1-only, out of tree, and
  untouched since 2024-03.
* Feasibility under a non-secure kernel is unknown.

### B-004 🟠 NVMe controller generation

* macOS binds `AppleANS3CGv2Controller`, and SART is CoastGuard (m1n1 calls
  it **SARTv4**).
* m1n1 can read NVMe on T6050. Linux `nvme-apple` and `apple-sart` support
  only older revisions. The macOS-15+ ANS firmware ABI change needs the
  `b4/nvme-fwabi` series, which is already in the AsahiLinux `asahi` branch.
* 2026-10-11: the remaining Linux gaps are drafted locally (untested) in
  `kernel/patches/t6050/0001–0005`: SARTv4, the M4+ NVMMU/NVMe register
  split, and the I/O-queue base registers. Job 018 already applied all seven patches, compiled the driver objects and
  built the DTBs successfully. Remaining gates are schema/full-kernel checks
  and native hardware validation, not the already-passed object build.

### B-012 🔴 Wi-Fi / Bluetooth

* Apple's own **N1** wireless chip has no Linux driver (Asahi report).
* 2026-10-13: B located selected ACIPC operational configuration and real
  AirshipDK ring routines behind DriverKit stubs (F-075). Offline software
  helpers are Linux-tested; they do not register a network/HCI device.
  PCIe/DART, descriptors, index encoding, firmware lifecycle and physical
  packet/completion behavior remain blockers. ACIPC is distinct from RTKit.

### B-014 🔴 Touch ID (out of scope by design)

* The Touch ID sensor is paired to the Secure Enclave: fingerprint data
  goes over an encrypted channel to the SEP, which does the matching. No OS,
  macOS included, sees raw fingerprint data.
* Linux has no SEP interface, and Asahi doesn't support Touch ID.
* This project excludes SEP, keystore and biometric internals by policy
  (`reverse-engineering/macos-hardware-services.md`, method and scope).
* **Alternatives for Linux login and sudo:**
  * a USB fingerprint reader supported by `libfprint`/`fprintd`;
  * a FIDO2 security key through `pam_u2f`.
  * Both work in the VM through USB passthrough, and natively once USB works.

## Testing infrastructure

### Second-machine offline handoff complete; live testing pending (2026-10-13)

Client/LLVM and offline checks are ready. Job 021 now provides the package,
sender checksums and corrected launcher/instructions. M1's `dfdf8cf` report is
reviewed: archive/13 files verified, 26 tests and LLVM checks pass, clean client
at the agreed revision. All live USB/native tests remain **NOT RUN**.
User reports backup completed. Boot-entry provisioning now has a
current execution handoff in `kernel/native-enablement/boot-entry-setup.md`;
lab macOS boot/return succeeded, and B verified original build/FileVault/SIP/
authenticated-root plus the lab's separate installed volume group/build.
The user supplied the administrator-only read-only helper's result: original
and lab both Full Security, both exit 0. B reviewed the supplied JSON; the
pending policy read is resolved without a separate privileged rerun by B.
The m1n1 file is staged and hash-verified on lab Data, not installed as a boot
object. A tested read-only Recovery helper is also staged. The user now
authorizes the exact lab policy/custom-object procedure, preserving original
Full Security. Actual Recovery execution is pending; the desktop agent cannot
complete recovery-only operations from macOS. Native Linux remains unvalidated.
Upstream `proxyclient/tools/linux.py` is explicitly on hold. Package integrity
is not boot approval; first live test is the bounded P_NOP USB handshake.

### Matching installer content verification resolved (2026-10-13)

The downloaded 26.6.2 / 25G83 installer contains the original Apple-signed
XAR package at SharedSupport.dmg. `pkgutil` verifies signed Apple Software;
Gatekeeper's package assessment accepts it as Apple Installer. All five signed
entry checksums pass; the installed 695 files/226 directories/26 symlinks match
the signed Payload. Three executable signatures pass strict Apple-anchor checks.
The whole-app custom-omit-rule rejection remains unchanged and unsuppressed;
it is not a successful whole-app execution assessment. The independent package
and content checks resolve the authenticity/integrity investigation. Actual
normal installer GUI launch subsequently succeeded under the user's lab-setup
authorization. Installation and lab boot are now user-confirmed. Details and the repeatable verifier:
`native/boot/macos-installer-download.md`. Eleven synthetic regressions pass.
No boot-policy/custom-object change or native test has been performed. See the
current post-return handoff above.

### B-005 🟢 Isolated Linux environment (resolved 2026-10-11)

* User approved the workspace VM. `vzrun` boots a GPG-verified Arch Linux
  ARM image (`virtualization/images/alarm/`, 32 GB sparse, built via Docker
  Desktop) and runs scripted jobs via virtiofs.
* Remaining limit: Virtualization.framework gives Linux 2D graphics only.
  GPU-in-VM, e.g. krunkit/Venus, would need a host install and new approval.

### B-006 🟢 REA installation (resolved 2026-10-11, project-local)

* `rea-agents@6.4.0` is installed in `tools/rea` (`--ignore-scripts`; 144
  packages, registry signatures verified).
* `~/Documents/iLinux/.mcp.json` plus a deny-list `.claude/settings.json`
  are in place. MCP tools load in the next session launched from
  `~/Documents/iLinux`; the CLI works now.
* 2026-10-13: Ghidra 12.1.4/JDK 21 now run in B's isolated diskless Linux
  lab. REA smoke and four native dossiers succeeded (F-070). macOS has no
  new tool installation. Alpine support and incomplete collection fixups
  remain explicit limitations; three pseudocode results fail the new
  function-boundary gate (F-071).

### B-007 🟢 AI framework baselines (resolved 2026-10-11)

* Project venv `tools/venv`: mlx 0.32.3, mlx-lm 0.32.0, coremltools 9.0.

### B-008 🟢 Power and energy measurement (resolved 2026-10-11, macOS side)

* `powermon` (`benchmarks/src/powermon.c`) reads IOReport "Energy Model"
  and DVFS residency channels **without root**: CPU per core and cluster,
  GPU, ANE, DRAM, memory fabric, display, ISP, AVE, PCIe. `powermetrics`
  isn't needed.
* Remaining: a Linux-side equivalent (PMGR/SMC energy counters) for native
  parity of performance-per-watt.

### B-009 🟡 Energy mode during baseline

* On AC (plugged in), macOS still reports the AC Energy Mode as "Low Power
  Mode: Yes" (`pmset powermode 2`). That is a separate setting from the power
  source.
* Single-core peak was unaffected. Multi-core and GPU sustained limits may be
  lower than in High Power mode. The user chose to keep current settings.

### B-011 🟢 VM uclamp resolved by the packaged custom kernel

* `linux-aarch64` 7.1.6 has no `CONFIG_UCLAMP_TASK`/`UCLAMP_TASK_GROUP`, so
  `omarchy-qos` can test slices, weights and cpusets in the VM but not
  utilization clamps.
* The current `linux-ilinux-vm` kernel enables both options (D-014/D-026).
  The stock-kernel observation remains true, but it no longer blocks the VM.
  Native kernel configuration and hardware scheduling validation remain.

## Knowledge gaps

### B-010 🟠 MIDR values for SOTRA cores unknown

* macOS user space can't read `MIDR_EL1`.
* **Tested 2026-10-11:** the Virtualization.framework guest sees a masked
  MIDR, `0x610f0000` (implementer Apple, part 0x000), on all 18 vCPUs. A VM
  can't reveal it.
* m1n1 confirmed MIDRs for base M5 (T8142, PR #629). T6050 values are only
  obtainable natively.

## Policy constraints

### B-013 🟠 Upstream contribution to Asahi is not possible from this project

* Asahi's generative-AI policy (2026-09-08) forbids AI-generated material
  contributions. See decision D-007.
* This project's code, DT drafts and findings stay local. Upstream
  progress depends on human contributors working independently.


### B-015 🟠 Remaining video conversion and completion gaps

* F-052 fixes tested even/progressive NV12/I420/YV12 downloads; F-053 removes
  planar conversion through opt-in NV12 decode. Package installed in the VM.
* Shader conversions for excluded cases (odd crops/sizes, scaling,
  interlacing, higher bit depth) remain unvalidated and potentially affected.
* Missing decode completion fences still prevent safely making the host
  decoder asynchronous. HEVC/VP9/AV1 and encode are not implemented here.
* REA deep analysis is now available in the isolated lab (F-070/F-071),
  enabling further video research. This has not resolved the remaining
  video format or completion-fence gaps.
