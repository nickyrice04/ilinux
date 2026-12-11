# Progress Log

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

### M1 — M5 speakers sound fine in macOS, December 5

The owner reported normal sound from the M5's built-in speakers in macOS.
The existing findings record the Omarchy listening results, protection
measurements, isolated bass trim and remaining sound comparison.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 rattle persisted at 65%, December 5

The owner heard the rattle primarily in bass-heavy sections after rollback.
M1 verified the lock and no amplifier fault. Isolated PipeWire measured
the diagnostic shelf at −5.52 dB at 80 Hz with the same digital peak cap.
The owner chose a macOS comparison before another Linux listening check.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 gain rollback after reported rattle, December 5

The −12 dB profile sounded bass-heavy and nearly rattled to the owner.
M1 stopped it, restored the −15 dB profile at 65% and verified the
−24 dBFS peak cap in the live graph. Amplifier fault controls were clear.
The restored stream acquired the protection lease with health mask zero.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 additional speaker gain, December 5

M1 verified a further 3 dB of program gain. The isolated test and live
graph retained the same −24 dBFS peak limit. The comparison began at 80%.
The revised profile passed a bounded silent stream through the desktop
speaker output and remains enabled for this boot.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 capped normal speaker trial, December 5

After the owner's cue, the default capped path carried ordinary desktop
audio at 30%, with a valid lease and protection health mask zero.
The owner heard YouTube and wanted more gain at 100%. M1 re-tested and
loaded 6 dB more gain with the same −24 dBFS peak ceiling. The owner
requested a small further increase, so M1 re-tested and loaded 3 dB more.
YouTube at 100% passed the lease and health checks with that setting.
Normal playback was left enabled this boot, at the observed 75% slider.

The protected PipeWire path reported −24 dBFS at the default output.
Preparation, silent wiring and muted startup passed. The timed-out
window reverted the graph and verified the lock. No audible playback ran.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 proposed playback cap measured in isolation, December 5

The preview accepted the M5's generated J716 protection graph. Isolated
PipeWire 1.6.11 measured −24 dBFS peak across six capped program lanes.
The amplifiers remained muted. Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 speaker ladder stopped at owner's loudness limit, December 5

The first two ladder levels completed. The owner stopped during −20
dBFS. All ten speaker units were remasked and the kernel refused the
raw silence check.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 quiet and cutout speaker stages passed, December 5

The quiet lease released about five seconds after playback. The cutout
lease was gone at the first post-stop check, 14 ms into polling.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 silent speaker stages passed, December 5

Speaker tuning and silent wiring passed on the M5. The supervisor
started muted and the amplifiers were at 27–32 °C with no fault.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 runtime and LAN checks, December 5

V9.1 Ethernet reached 681.37 Mbps receive and 404.25 Mbps transmit at
four streams. The speaker guard now sees the lease while muted. The
saved storage probe measured 2.05 flushes per synced write.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — post-update v9.1 SSD handoff, December 5

The post-update Stage 2 handoff returned at 1.366 seconds. The sender
exited 0. The pinned sleep-check copy page was verified.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 update applied, December 5

V9.1 update completion is owner-confirmed. The image for the post-update
USB-assisted boot remains verified and in M1 memory.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — initial v9.1 sitting SSD handoff confirmed, December 5

Initial USB Stage 2 handoff returned at 1.349 seconds. The sender exited
0 and the pinned update copy page served the exact command.
Evidence in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting SSD image verified, December 5

The live EFI image passed the pinned Stage 2 and configuration checks.
The intake listener closed and the sender remains disarmed.
Handoff in native/boot/26b131-v9.1-update.md.

### M1 — v9.1 sitting preflight, December 5

M1 fast-forwarded to b4fa237. The v9.1 suite passed eight methods with
two private fixtures skipped, sleep passed 14 and storage passed seven.
The copy page and both synthetic one-shot send paths passed.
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

Stage 1 passed 15 offline checks with the private build check skipped.
USB1 rollback passed 17 checks. Both pinned commands and the retained
rollback object's digest verified on M1.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD home persistence verified, December 3

The original zero-byte marker survived a shutdown and USB-assisted boot.
The console showed /home mounted from the internal SSD's btrfs @home.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — Omarchy returned after v9 persistence reboot, December 3

The second v9 Stage 2 image passed full readback and its vector
acknowledgement returned at 1.348 seconds. The owner reports Omarchy.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence image verified, December 3

The live 3,899,697-byte image passed the verifier after the intake repair.
The upload and copy page closed.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 persistence marker ready, December 3

The M5 photo confirms the persistence marker after the home and EFI
mount checks. A synthetic upload passed through the repaired verifier.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD performance measured, December 3

Recorded native SSD medians against the same M5 in macOS. Linux sequential
writes reached 127% of macOS and reads reached 93–94%. Four-thread per-write
sync reached 311 IOPS against 25,753 on macOS.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 first SSD boot verified, December 3

The M5 console shows /dev/nvme0n1p4[/@] mounted read-write on / as btrfs.
First boot from the installed SSD is verified.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD boot image handed off, December 3

V9 Stage 2 passed full USB readback and its vector acknowledgement
returned at 1.359 seconds. The sender exited 0.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 thermal qualification complete, December 3

V9 passed all six thermal load stages on AC. Sustained 18-thread FMA
reached 1,664.647 GFLOP/s, up 10.2% over v8 and at 97.7% of macOS. Fans
stopped after cooldown and safe CPU ceilings returned. The private SSD
boot image was refreshed in M1 memory.
Evidence in native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 Wi-Fi measured and thermal run started, December 3

The Wi-Fi single-stream paths reached 112.71 Mbps receive and 139.27 Mbps
transmit. The v9 thermal qualification started on AC. Speaker playback
was held at the guard.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 GPU report and time display, December 3

V9 offscreen GPU testing reached 15,090 GFLOP/s at the safe CPU ceiling
and 15,080 at full. Texture transfer improved at the full ceiling. The
base-root UTC setting explains the reported day shift if active on M5.
The first private image hold ended without arming the SSD boot.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 camera preview confirmed, December 3

Verified a 640 × 480 v9 browser camera preview by owner photo. The owner
reported less static than v8 and Camera tuning OK after streaming.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 wired headphone playback passed, December 3

V9 wired headphone playback is audible by owner report, following silent
wired playback in v8.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — private SSD image verified, RAM tests continue, December 3

Verified the 3,899,697-byte private Stage 2 file in memory. No boot transfer
has begun. Remaining v9 functional and load tests continue in RAM.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 boot copy and power check confirmed, December 3

M5 photo verifies native v9 install completion and the boot-copy size.
Power check completed over 79 SMC channels. The owner observed working
keyboard illumination and inoperative panel brightness controls.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD install reported successful, December 3

The owner reported Installed with the partition table and Apple partitions
unchanged according to the installer checks. Native v9 SSD installation
is owner-confirmed. Boot from the SSD is pending.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — owner approved v9 SSD installation, December 3

Owner approved the prepared SSD partition format and v9 installation.
Ethernet adapter reconnect yielded no kernel USB add or remove events by
owner report.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — M5 SSD dry run passed, December 3

The dry run matched all five M5 partitions and built an 8.0 MiB initramfs
with five modules. Ten speaker units were masked. It reported zero writes.
The owner reported an empty USB sysfs listing in this session.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — first v9 desktop report, December 3

The first v9 SSD-project desktop boots. The report confirms 18 cores,
keyboard backlight registration, 79 SMC power channels, network time and
SSD visibility. Wi-Fi connects. Ethernet behavior and DRM handoff are open.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 SSD kit handed off to M5, December 3

The v9 SSD-install RAM transfer verified 2,940,159,590 bytes and received
the handoff acknowledgement at 384.475 seconds. The sender exited zero.
Evidence: native/boot/26b131-v9-ssd-m1-2026-12-03-result.md.

### M1 — v9 kit verified for first boot, December 3

Verified the final v9 folder, the three image layouts and the SSD payload.
The extracted benchmark matched its pin. Reruns closed the single missing-file
error for a total of 191 passes and 24 private-input skips.
Evidence: native/boot/26b131-v9-m1-offline-2026-12-03.md.

### M1 — v9 source intake, December 3

M1 reviewed the M5 v9 handoff at 4875c63. The pinned sender rendered correctly
and the v8 fallback passed no-USB preflight. V9 binary qualification is
pending local delivery.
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

The owner reports returning to the macOS desktop after v8. The result now
includes an investigation table with observations, limitations and matched
macOS checks for the M5 agent.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md#macintosh-hd-handoff-for-the-m5-agent.

### M1 — v8 fullscreen camera housing, December 2

Owner photo shows the M5 camera housing obscuring part of the fullscreen
browser search field. AppKit on the 16-inch M1 reported a 32-point top inset
at 2× scale. Apple documents automatic safe-area placement in standard fullscreen.
Evidence: native/boot/26b131-usb1-omarchy-v8-m1-2026-12-02-result.md.

### M1 — v8 thermal qualification complete, December 2

The v8 qualification finished all six FMA stages in 24m47s including cooldown.
Single-thread and 18-thread throughput were 100.3% and 88.6% of the same-M5
macOS reference. Peak hotspot was 111.2 °C. Final hotspot was 48.7 °C with
fans stopped and safe CPU ceilings restored.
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

### December 1 · Likely cause of the single-core USB1 boots: Lab Kernel CTRR is enabled

Upstream requires `bputil -nc` before every enrollment because iBoot otherwise locks CTRR over the boot object on the secondary cores. Our Lab reads Permissive with Kernel CTRR Enabled, and our enrollment never ran that step. A guarded Recovery script now corrects the policy and enrolls the same staged first stage. Seventeen offline tests pass and 20 mutants are rejected. Nothing was run on the Lab. [Findings and correction](native/boot/26b131-usb1-kernel-ctrr.md)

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

### December 1 · J716c secondary startup observation ready offline

Quiet USB1 still showed one online CPU. The new RAM Stage 2 records five milestones per physical core and compares them with the primary’s actual check-in flags. Positive-control, executable-layout, transfer and shared Linux payload checks passed offline. [Findings and handoff](native/boot/26b131-usb1-secondary-entry.md)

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

### December 1 · USB1 secondary CPU comparison ready offline

The same-board 18-core report uses identical secondary startup and frequency sources. The upstream quiet-console change is built against the reproduced native baseline. All nine simulated transfers passed. Next result needed is Linux's pinned worker count by core type on this M5 Max. [Comparison and build evidence](native/boot/26b131-usb1-quiet-core-comparison.md)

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

### M1 — USB1 enrollment authorization recorded, December 1

Explicit owner approval closes the approval gate. Exact image/writer pins and
authorized Lab-only scope recorded; enrollment HTTP page reverified. Next is
owner's temporary Lab default/paired Recovery/Reduced and one guarded writer.
Physical phases not yet observed, Original Full retained, native NOT RUN.
Authorization: native/boot/26b131-usb1-enrollment-authorization-2026-12-01.json.

### M1 — USB1 stock v3 success marker reported, December 1

Human reports staged/verified on stock Lab after v3 copy command. Branch implies
both guards/digests/probe/publication passed; no numeric/raw or independent M1
policy/file readback. Enrollment HTML and command pin reverified. Await owner
approval for next boot-policy step; enrollment/native/physical USB NOT RUN.
Evidence: native/boot/26b131-usb1-stock-v3-staged-m1-2026-12-01.json.

### M1 — USB1 v3 original helper repair built and tested, December 1

Confirmed v2 helper missing UUID/build flag matches photo's dyld error. Owner
requests repair at existing stock Lab desktop. V3 default UUID and no-write
pre-copy probe: five publisher methods, 16 stock/one regression/three probe/three
copy cases, four Recovery/seven classifier methods PASS; four bash-n and two
exact HTTP pages/eight refusals PASS. New ZIP 696424 bytes; image/writer/Stage2
unchanged. V2 consumed and substantive files pinned, v3 session open awaiting
staging. M1 no device contact/restart; enrollment/native NOT RUN. Report:
native/boot/26b131-usb1-stock-v3-m1-repair-2026-12-01.md and v3 receipt.

### M1 — USB1 v2 bundle, changed checks and server PASS, December 1

Replacement 696275-byte ZIP/all member pins and rendered stock/writer equality
PASS; retained diagnostic unchanged. Exact changed test prefix: 16 stock cases,
one old-target regression and three copy cases PASS; four bash-n PASS. Both
served textareas/source bodies exact, eight routes/methods refused. Native and
staging not run. Prior 25 substantive files unchanged; Finder metadata changed,
recorded separately without altering old inventory. New session/server open.
Evidence: native/boot/26b131-usb1-stock-v2-m1-ready-2026-12-01.json.

### M1 — Mounted-root status and safe USB1 stock return recorded, December 1

Human reports root listSnapshots exit 0 without plist flag; first diagnostic
photo was split-option usage/exit 1. No metadata captured or repair qualified.
Macintosh HD desktop/default confirmed, no independent M1 policy/default query.
Server stopped; 26 private files frozen, 918 checks/26 groups unchanged.
USB1 staging retry/enrollment/physical USB/native NOT RUN. Follow-up:
native/boot/26b131-usb1-stock-return-m1-2026-12-01.md and JSON.

### M1 — USB1 stock query failed before publication, December 1

Photo confirms mount-point-required -69854 at snapshot query, then guarded
refusal and prompt. Persistent staging/enrollment/native not reached. Source
and mock gap identified; mounted-root read-only status pending. Old copy server
exit 0/listener closed, no repeat. Return/default pending. Result:
native/boot/26b131-usb1-stock-refusal-m1-2026-12-01.md and JSON.

### M1 — USB1 delivery and inner image verify, December 1

Outer/inner ZIP and Stage2 hashes PASS; inner ZIP stays intact. Exact member
names, source-matched stock/writer scripts, two syntax checks and Stage1 image
digest PASS. Both copy pages reachable. No target script/sender executed;
stock visit ready for owner, physical outcomes pending. Evidence:
native/boot/26b131-usb1-m1-delivery-ready-2026-12-01.json.

### M1 — USB1 pages and writer verified; bundle pending, December 1

Two exact copy-page HTTP bodies/textarea roundtrips, eight refusals and three
Bash syntax checks PASS on d9d8324. USB1 writer renders to receipt hash. No
binary served or target action. Required private bundle absent from root at
intake; bundle/inner file checks pending. Prior 12 review files unchanged.
Evidence: native/boot/26b131-usb1-m1-preparation-2026-12-01.json.

### M1 — Published USB route source bindings PASS, December 1

Reviewed 985180e. Both public commit/tree identities, changed Git blobs and
sender/graphics equality verify. Composer compile-only PASS; no private inputs,
VM or suite rerun. Source-only test inventory confirms missing dedicated J716c
option coverage. Integration/workflow still held; no native cue. 904 prior
checks unchanged, 12 ignored review files frozen. Result:
native/boot/26b131-community-usb-m1-review-2026-12-01.md and JSON.

### M5 — Cooper's USB first stage and Linux RAM diagnostic built, December 1

Both stage identities checked. The Cooper loader pair passed 26 VM tests. Bourget's comparison build passed 48. The diagnostic recomposed byte-for-byte and four damaged inputs were rejected. Apple’s read-only file inspector accepted the new first-stage layout. Physical USB, Linux entry and core counts on this route remain unmeasured. [Post-RAM2 build and test record](native/boot/26b131-ram2-community-usb.md)

### M1 — RAM2 visibly progresses to START CORES, December 1

3629 frames/205 text samples reviewed from private 120.958 s video. Exact RAM2
banner and accumulated 01–10 confirmed; step 10 visible by +19.2 through +120.9.
No step 11, Linux/PID1/CPU/RAM result or post-entry reset captured. Human reports
screen persisted beyond timer and confirms Macintosh HD desktop/default return.
849 earlier checks unchanged; 53 ignored video-session files frozen. M5 offline
working-path comparison requested; no new native cue. Result:
native/boot/26b131-ram2-native-m1-2026-12-01-result.md and JSON.

### M1 — RAM2 writer completion and safe return reported, December 1

Human reports RAM2 final writer marker and Macintosh HD desktop/default after
instructed Startup Disk restart. Writer success inferred from source branch;
no photo/raw/numeric result. Exact selected RAM2/final policy/saved default
qualification pending M5. Server exit 0, process/listener closed; 14 ignored
session files frozen and 833 preservation checks unchanged. Native RAM2 NOT RUN.
Result: native/boot/26b131-ram2-enrollment-m1-2026-12-01-result.md and JSON.

### M1 — RAM2 reviewed page served, December 1

Owner explicitly requested server after reported M5 direction/security step.
Reused exact reviewed writer/command; no repeated suite. Fresh short page/raw
command: two exact HTTP bodies/textarea and seven refusals PASS. Nine closed
stock files unchanged/two metadata pinned. Recording off; enrollment outcome,
installed readback and native RAM2 pending. No new Linux cue. Evidence:
native/boot/26b131-ram2-m1-page-ready-2026-12-01.json.

### M1 — Stock fallback desktop/build observed by human, December 1

Human reports applying Full Security and booting Lab; volume/build transcription
“ilinux boot” / “26b131.” Macintosh HD desktop/default return confirmed after
Startup Disk restart. Independent final stock policy/reference/default pending M5.
Reviewed RAM2 text prepared privately with server/recording off; no repeated
tests, native RAM2 or receipt reset. Evidence:
native/boot/26b131-stock-lab-return-m1-2026-12-01.md and JSON.

### M5 — RAM2 review accepted and stock Lab return prepared, December 1

Accepted M1’s independent RAM2 PASS. Verified that the private M5 candidate and classifier match the reviewed pins and the mounted Lab reports 26B131. Prepared the stock-return sequence and parallel M1 handoff. [Stock-return handoff](tools/m1n1-client/26b131-ram2-stock-return.md)

### M1 — RAM2 source and delivery review PASS, December 1

Four generated source hashes/header and 18 ordered checkpoints reproduce from
the exact public Aura archive. Five-file RAM2 kit rendered; immutable writer
equals rendering. 14 fixture methods/five transport cases/nine Python/three Bash
checks PASS. No actual candidate/private helper or native runtime reproduction.
82 consumed video files unchanged, two metadata pinned. Stock-Lab return and
RAM2 staging/enrollment/native NOT RUN. Evidence:
native/boot/26b131-ram2-m1-offline-2026-12-01.md and JSON.

### M5 — Replayed the J716c payload and built RAM2, November 30

In the offline ARM64 VM, the pinned Aura code selected the board DT and decoded the exact kernel and initramfs. RAM2’s parser passed with a read-only input at a guard page. Five final-tree cases and Apple’s file inspection passed. RAM2 exposes the secondary-start return and other stage boundaries for a later physical test. CPU counts, RAM throughput and energy on this boot path remain unmeasured. [RAM2 handoff](tools/m1n1-client/26b131-ram2-review.md)

### M1 — Native Aura entry confirmed; Linux remains unconfirmed, November 30

Video shows exact RAM1 AURA ENTRY five times, interleaved with Apple/black screens,
then the selected-disk macOS reinstall warning by clip +67.5 s. All 2162 video
frames decoded locally; sampled stills/transition details and filtered OCR reviewed.
No later readable loader/PID1/CPU/RAM/completion result. Firmware-stop suggestion
unconfirmed. Human normal-desktop return reported; independent default/state and
stock-Lab closure remain M5 work. Visit consumed, no new native cue; media private.
Evidence: native/boot/26b131-ram1-native-m1-2026-11-30-result.md and JSON.

### M1 — RAM1 native handoff offline review PASS, November 30

Eight verifier methods/two compile-only checks PASS on 1b22dc5. M5's exact
installed RAM1, required policy and separate saved-default verification reviewed;
no duplicate native query. Twenty closed v3 files unchanged, two metadata pinned.
Camera/recording/120-second timer preparation pending; no boot cue, native NOT RUN.
Evidence: native/boot/26b131-ram1-native-m1-review-2026-11-30.json.

### M5 — Macintosh HD default verified; RAM1 native test ready, November 30

After owner selection, System Settings showed Macintosh HD and the independent
saved-device read matched only the Original installation. The installed RAM1
and policy readback also passed. M1 may prepare the camera and timer for the
single owner-started Lab test. Native execution remains NOT RUN.
[M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M5 — Installed RAM1 readback passed, November 30

The owner-authenticated desktop readback matched the selected 153,190,400-byte RAM1 with all required policy values. Eight desktop verifier tests and seven classifier tests passed. Firmware entry and native CPU/RAM results await the one-shot test. [M1 native test handoff](tools/m1n1-client/26b131-ram1-native-test.md)

### M1 — RAM1 v3 Apple writer success observed, November 30

Exact-file marker, Apple valid Mach-O/install done, writer-finished marker and
returned shell observed in photo. Numeric exit not separately printed; selected
installed payload/final policy remain unverified. Human Macintosh HD return via
Recovery Startup Disk restart confirmed. Owned server closed, all prior pinned
groups unchanged. M5 read-only selected/default checks next; native Linux held.
Evidence: native/boot/26b131-ram1-v3-recovery-m1-2026-11-30-result.md and JSON.

### M1 — RAM1 v3 offline PASS and fresh page ready, November 30

Five focused methods, two bash-n/two compile-only checks PASS. Immutable 9390-byte
script and 547-byte launcher match Git; source comparison preserves the writer,
target and candidate checks. Two served bodies/textarea exact, seven refusals
PASS. Prior pinned groups/20 closed pairing files unchanged, two metadata newly
pinned. Human shutting down; Recovery/enrollment pending, recording off. No M1
restart or target query. Selected readback/native Linux/CPU/RAM NOT RUN.
Evidence: native/boot/26b131-ram1-v3-m1-ready-2026-11-30.md and JSON.

### M5 — RAM1 v3 enrollment prepared, November 30

Recovery reproduced the legacy environment false negative on the paired Lab and verified the staged image. V3 matches named fields with padded labels. Fixture tests verified a single Lab writer call and pre-writer refusals. No native enrollment or new CPU/performance result. [M1 handoff](tools/m1n1-client/26b131-ram1-v3-enrollment.md)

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

The owner confirmed Original Full, Lab Reduced and no custom reference on the desktop. Isolated REA/Ghidra and Mach-O instructions establish a formatter mismatch that reproduces the v2 stop offline. The new observation checks the three legacy predicates and staged image together. [Recovery handoff](tools/m1n1-client/26b131-ram1-pairing-observation.md)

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

### M5 — RAM1 v2 transport verified offline, November 30

21 focused tests and both new offline transport tests passed. The public
HTTPS script matched the reviewed v2 bytes. Recovery reachability, writer,
selected readback, native Linux and SMP remain NOT RUN. See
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

### M5 — RAM1 policy parser repair tested offline, November 30

The Recovery review copy recognizes the desktop’s Full `false` spelling and
reports format and mode refusals separately. The original script is unchanged.
21 focused tests passed. The authenticated desktop verifier passed the
post-Recovery Reduced phase, including Original Full and no Lab custom
reference. Native enrollment, Linux entry, CPU and performance remain NOT RUN.
See [the M5 follow-up](native/boot/26b131-j716c-ram1-recovery-followup-2026-11-30.md).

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

### M5 — RAM1 staged and Lab Recovery prepared, November 30

The first copy refused because the desktop policy parser omitted Apple’s
detailed SMB annotation. After correcting that parser and adding the
fixture, the owner-run copy staged exactly 153,190,400 verified bytes.
The temporary Lab default is independently confirmed. Enrollment,
security-mode transitions, restart and native results remain pending.

### M5 — RAM1 enrollment preparation, November 30

Apple’s file inspection returned the expected boot geometry. Read-only
disk metadata confirms internal and distinct Lab/Original groups and the
Lab Data pairing. The exact readback classifier passed seven tests
normally and under ASan/UBSan. Desktop phase guard and copy passed seven
additional tests. Live policy verification needs local authentication.
[Enrollment and return proposal](native/boot/26b131-j716c-ram1-enrollment.md).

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

### M5 — RAM1 integration, November 30

Pinned Aura, the matched Image, projected DT and fresh RAM collector form
one validated fileset. Five compiled DT gate cases and 128 modeled alignments
passed. Actual-file readback independently verified its hash, raw input,
entry layout, identity metadata and zero padding. The exact kernel and
collector reached both banners and passed four workers, the 64 MiB RAM
checksum and 60 heartbeats in an isolated diskless VM. [Evidence and native
limits](native/boot/26b131-j716c-ram1.md).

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

### M5 — 26B131 stock baseline reconciled, November 30

Post-return guarded read reports the Lab custom reference absent. Mounted
Lab remains 26B131. Shared firmware is 20457.41.3. The running Original
OS loader is 18000.161.10. The Lab’s loaded OS firmware is still unmeasured.
New 9da inline-parser VM tests and private J716c DT projection passed.
The projection preserves all 18 CPU nodes while excluding the onboard ANS
node from Linux’s static probe path. Native boot and performance are NOT RUN.
[Decision and offline evidence](native/boot/26b131-j716c-inline-next.md).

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

### M5 — 31AZ matched J716c Omarchy root passes offline boot smoke, November 30

Accepted M1's 99-test review at `b040b00`. Retained the 31AY J716c kernel,
Aura and 26B131 firmware baseline. Job 098 assembled the Omarchy RAM root with
1,749 matched modules and exact signed Aurora Mesa/Vulkan and Vulkan loader
package bytes. Hyprland remains 0.56.2 after the 0.57.2 dependency transaction
was refused. Real ALPM guard refusal and installed-file preservation pass.
Exact kernel/root boot and software EGL 1.5 pass in the isolated VM.
Full Omarchy Lua parsed, but the compositor's config-only process then exited
139, reproduced by a minimal timer fixture. On-screen desktop NOT RUN.

Next gates: lab-local firmware and supported Recovery pairing, matched
partition-free Aura transport and per-unit device tree, and a verified
Macintosh HD return/boot021 path on the chosen firmware. No physical cue or
macOS changes. Native SMP/GPU/NVMe/network/performance NOT RUN.
[Result](native/boot/attempt31az-offline-2026-11-30.md) ·
[M1 offline review](tools/m1n1-client/attempt31az-instructions.md).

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

### M5 — 31AY matched source stack reproduced, November 16

Accepted M1's 31AX review ee4f70c; 22 AX source hashes remain exact. Jobs 096/097
now compile the community J716c baseline instead of the old minimal stack.
Kernel a59e709c built in 548 s: 16K Image, 1,749 AArch64/vermagic-checked modules,
same-build DT and 18 static cores in M/M/P clusters. All hardware config options
match; only recorded CC_CAN_LINK and unused PAHOLE_VERSION metadata differ.
Actual signed LLVM 22.1.8/Rust 1.96.1 inputs pass; bindgen 0.73.2 bytes and rebuilt
Image differ from the publisher, as explicitly recorded.

Aura 9da Stage1/graphics Stage2 and Mesa 10161a78 compile. All 15 Aura artifacts
reproduce across three builds. Full selected Mesa build completes 2,356 actions
and exports the five-library DESTDIR. Original tests retain 175 PASS / 4 FAIL
from a stale transfer-capability assertion. Independently reviewed test-only
correction adds CPU BGRA/RGBA checks and passes 179/179; shipping driver and
baseline archive unchanged. Guest exit 1 retains original failures; VM exit 0
does not override them. Root 99 lightweight checks PASS; Linux 39 + 11 + 24 + 6 PASS.

New manifest/artifact validator, J716c update-freeze templates, bounded firmware
reader and pure watchdog lease model are tested, not installed. All 15 held
artifact hashes verify. Firmware/storage findings identify a supported-source
route without claiming another Apple fix is necessary, but no native result.
Next qualify exact Lab firmware/Recovery transition and RAM boot transport,
assemble the new Omarchy root/packages, and finish guardian/manual rescue.
M1 reviews tools/m1n1-client/attempt31ay-instructions.md. No restart or host
change; Original Full/prior return stand. Evidence:
native/boot/attempt31ay-offline-2026-11-16.json and component receipts.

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

### M5 — full 31AR controller, rollback and package implemented, November 15

Built the native controller around the preserved qualified collector. It
admits exact initial 31AF, persists a fresh key/baseline/profile and stable target
commitment, verifies owned RO release and RW acquisition, durably spends each
writer, collects readback after failures, and requires exact postconditions and
known cleanup. Independent restoration conditionally prepares lab CTRR and
restores exact boot021 without the candidate. No Original policy writer exists.

25 full-controller integration methods pass normally and with ASan/UBSan;
independent normal 25 pass. Five Terminal/source-grammar controls and independent
repeat pass. The new package/renderer passes 15+8 methods with zero skips,
including an actual workspace four-file copy and clean-source page reproduction.
Production helper is 125,168 bytes, SHA-256
1008f610f03b979043787bfa67aa850aed4c5e6bc73416579e80f0aafe0a842a.
The helper/profile-only transfer is 125,991 bytes. No large image rebuild.

Read-only host metadata qualified the stable APFS container field and the
existing root-owned lab var/db anchor; no identifiers or policy values returned.
The shared M5 source review found usable newer Aura/Linux, CPU interrupt, J716c
GPU and N1 work, with board/firmware limits documented. No third-party code ran.

Next: M1 reviews the new handoff, then exact delivery/staging and the later
physical cue. Actual Recovery/RW/install/restore/new-route Linux/SMP/performance
remain NOT RUN; boot021 restoration remains OUTSTANDING. macOS/default/security
settings were not changed by this work.

### M5 — successful31AP review and full keyed helper implemented, November 15

RealRecovery collection/admission and owned read-only mount cleanup passed in
459161d; Originaldesktop/default return confirmed. This clears the reader gate,
not the new loader/kernel/SMP or performance questions. No repeatphysicalcheck.

Built31AQ full read-only phase helper from unchanged originalCLI/core/header/
JSON and qualified31AOstate/v3HMAC.18 new normal+same18ASan/UBSan PASS and
independent18normal/sourceaudit PASS, actual original31AF/candidate/boot021
identity sequence with fresh keys and private baseline. No mocked identities
or live policy data. Helper89504/271f2401…1769c, clang21/SDK27.2; new public
component profile verified with unchanged own candidate.143 retained pins exact.

Wrote concrete RO→RW/session/cleanup/durable-state design and component-only
M1 review handoff. Full controller/install/restore kit is NOT implemented or
ready. Updatedroadmap and markedoldmatrixhistorical; oldmacOSAC-LPM reference
remains distinct from normal-power parity target. No new benchmark or host
setting/stage/security/boot action. Boot021 restoration OUTSTANDING.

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

### M5 — 31AP staging done; source-only page removes transfer dependency, November 15

Reviewed M1a136914 PASS/no code findings. Noninteractive sudo required auth
before execution. Owner ran the authorized copy and supplied exact success:
helper124640/d31279b4…4684, profile823/c64b596f…c747, only new lab Data kit.
Accepted without restage. Temporary LAB Startup Disk selected in Original UI;
fresh read-only bless device/group comparison confirms LAB default/current
Original. No restart, policy/security or boot-object change.

Implemented source-profile-only page adapter after verifying old server never
reads a helper kit.9 focused methods and independent audit PASS. Actual no-kit
source preparation + unchanged original validator PASS, exact8357/5615/823
outputs. Target Recovery still verifies the staged helper/profile twice.140
frozen bindings unchanged; no claim of M1binarydelivery. Published new authorized
M1 handoff to prepare/check/serve this page without transfer/rebuild/old tests.

Remaining before shutdown: exact new live M1 page. No Recovery/mount/nativeLinux/
SMP/performance or boot021 restoration by this preparation. Original Full remains
unchanged; return/default restoration is part of the approved single-check flow.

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

### M5 — 31AP full Recovery integration passes offline, November 15

After the actual desktop parser PASS, built the same repair into the complete
read-only companion. Original31AF bytes within synthetic observed-size IMG4
pass real object recognition, collection, final admission and modeled RO
mount/cleanup. Existing valid mounts stay untouched; cleanup failure overrides
admission. No identity/core mock or Apple manifest copied. Exact renderer
scratch-name integration prevents a known prefix mismatch caught in review.

19 new full-helper methods normal+same19 ASan/UBSan PASS; package9/renderer6
PASS. Independent34-method audit and production kit/page/profile/source review
PASS. Helper124640/d31279b4…4684, profile823/c64b596f…c747;140 pins/125 retained
exact. Actual inert prepare/check, one8357-byte box page/5615-byte paste/bash-n
and clean Git-only closure export PASS. Existing suites/builds not repeated.

Kit/page ready locally, original source+sanitized evidence+higher-level M1
offline handoff prepared. No host staging/server/Recovery/boot/security/default
action. Full Security invariant and boot021 OUTSTANDING retained. Actual native
Linux/all-core startup/performance remain NOT RUN. M1 review is next; no restart.

### M5 — 31AO formatter-derived parser repair implemented and tested, November 15

Owner desktop31AN observation succeeded: both role bindings stable, four
unknown tag rows each, love opaque/lobo Boolean, LAB malformed1. REA/Ghidra
and independent LLVM qualify the missing TEXT formats and exact true security
conjunction. Six typed metadata fields and that expression now have original
handling; max4/unknown/protected/security/pairing guards retain their rules.
Private whole-Policy and v3 tagged HMAC comparisons bind the additions.

Built pure old/new syntax checker with clang21/SDK27.2 arm64/min13.0;35200
bytes/b6fbafe3…6cc44.83 focused methods PASS and same23 compiled-C methods
ASan/UBSan PASS. Typed bounds, semantic/conjunction refusal, metadata mutations,
source reversal, finite privacy, exec-copy/ACL/cleanup and fresh-target checks
covered. Old suites not rerun. REA smoke5 PASS; dispatcher truncation explicitly
limits JSON conclusions. No proprietary bytes/decompiler output published.

Owner completed the complete desktop check after local authentication: both
proposed C parsers accept, old parsers reject, zero unknown/malformed text rows,
all six typed extras and LAB conjunction observed, fresh identity binding true.
JSONenvelope refusal remains separate and does not block text-based collection.
Safe result: native/boot/attempt31ao/desktop-result-2026-11-15.json.
Now integrating31AP read-only Recovery companion offline, requiring complete
positive original31AF identity/admission+cleanup fixtures with unchanged engine.
No host action; Original Full unchanged, prior desktop/default human-confirmed,
boot021 OUTSTANDING. No kit staged or native/Linux/SMP/performance test.

### M5 — 31AM mount fix verified; redacted desktop probe implemented, November 14

Reviewed 2a28915: one owned RO Preboot mount and cleanup passed, followed by
LAB_POLICY/FORMAT/UNSUPPORTED_METADATA. The exact rejected field is not exposed
by that result. Our source isolates two possible branches; the 2,822-byte
display length cannot distinguish them. No snapshot/admission or native result.

Implemented tools/policy31an with frozen dependency/target checks, bounded
both-role text/JSON displays, finite category/type output, exception redaction,
interruption handling and fresh final identity comparison. It does not alter
native acceptance or settings. 20 focused synthetic methods PASS in producer
and independent audit runs. Old suites/builds/artifacts were reused unchanged.
Live desktop execution awaits owner authentication after sudo stopped before
the script. No extra Recovery visit, kit stage, boot or setting operation.

Wrote the field-dependent repair design and M1 offline-only instructions.
Original Full remains required; human confirms desktop/default return.
Boot021 restoration OUTSTANDING; Linux/SMP/performance NOT RUN by this work.
Evidence: research/attempt31an-policy-schema-2026-11-14.md and native/boot/attempt31an/.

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

Actual SDK build: Apple clang21.0.0/SDK27.2, arm64/min13.0. Helper SHA256
5c30802f6cf6821588e4f8fd22e8cb179b00ae84cbf8316448c043bbcf543a00.
Prepared HTML7755 bytes; safe block5342 bytes. Full evidence and clean-export
input tree are in native/boot/attempt31al/offline-verification.json. No new
hardware or performance measurement; new lab staging/Recovery/native NOT RUN.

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


## 2026-11-13 · M5 reviews M1 and selects the shortest informative next sequence

Pulled six M1 commits through ad8ba00. M1 independently verified both delivered
files and 221 methods; no integrity blocker. Camera quality clip supplies
partial readability, not qualification of tiny native console text. Honor the
human's no-retest request. Existing 41/46 source inventories remain unchanged.

New 31AJ plan uses the actual selected 31AF starting state, one diagnostic
window and final intended raw boot021 restoration; no separate raw boot is
required. The frozen state model does not validate this new transition. Apple
manual review confirms policy recreation via -n cannot be described as
preserving unrelated lab fields. New workflow/readback/negative tests and a
Recovery-compatible adapter remain necessary before proposing writes.

Completed a separate bounded offline known-payload primitive for the larger
candidate: 36 synthetic methods PASS; actual original raw 31AI/31AF/boot021
fixtures all identify exactly with authority flags false. Actual gzip remains
UNKNOWN without an injected codec. No live read/codec/install is supplied.
Receipt: native/boot/attempt31aj-offline.json. Planned
readable console summaries reuse existing CPU/RAM/timer calculations. Full
performance path remains physical SMP/RAM, DVFS/latency/bandwidth, network/NVMe,
GPU/Omarchy, then power/suspend/peripherals. No parity claim from VM or boot.
Plan: native/boot/attempt31aj-plan.md. No camera, restart, firmware, security,
volume, original macOS or default action; no new native result.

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

## 2026-11-13 · 31AI autonomous diagnostic and selected-object framing

Integrated M1's 31AH PASS/hold recommendations. Built one self-contained normal
Mach-O containing unchanged baseline Aura plus the exact prior-tested 16 KiB
kernel, sanitized eighteen-node J716c DT and minimal diagnostic root. It avoids
assuming a working M1 proxy upload or Linux gadget. Original builder/extender
separate the 3,997,696-byte runtime from temporary input; DT remains before the
pool and compressed kernel/initrd are heap-staged before pool reuse. Final
153,190,400-byte object passes all fourteen trusted read-only Apple properties,
including kcbz=0. Runtime guards/native protected ranges are not qualified.

Fresh suites, eight executed public C parser controls and exact two-file intake
PASS; consolidated counts and scopes are in
native/boot/attempt31ai/offline-validation.json. Real parser/profile/tinf/libfdt
are exercised, hardware hooks mocked and final main cleanup excluded. Fresh
collector object relinks byte-identically to the tested executable; normal and
intentional-stall controls PASS. Local-user 19-file diagnostic archive supplies
the formerly missing exact root, Image and relink material. Transfer one folder
with two compressed files totaling about 32 MB; no public binary Release and no
claim of full public glibc source/notice closure.

Two fresh REA 6.4/Ghidra 12.1.4 queries pass 73-word independent LLVM/mapping
checks, zero mismatches. They do not establish entry EL, actual lab firmware
path or secondary execution. Original/lab version plists remain 26.6.2/25G83;
global Boot ROM 20457.1.29 and OS loader 18000.161.10 are separate observations.
Public source recognizes the current loader, not proof of runtime compatibility.

Human confirms current Macintosh HD desktop. First lab-object check UNKNOWN;
bounded follow-up located an optional IM4P context field the reader omitted.
Fixed reader then reports EXACT_31AF by full comparison to the hash-verified
reference, not file size. Boot021 is not currently selected. The 445,430-byte
IMG4 contains a 442,368-byte payload and opaque context-[0] 300-byte field;
wrapper authenticity/effective policy remain unverified. No decompression,
decryption or private contents returned. Boot021 rollback/default unconfirmed.

First build job corrected missing distro-specific license directories; it had
synced and idled before an external stop 143, not a clean shutdown. Corrected VM
relink/parser run ended with guest poweroff 0; limited storage-error scan 0 is
not full filesystem verification. REA VM stopped, prior job restored identically,
both locks released. Native entry/SMP/performance/camera/install/restore NOT RUN.
No host firmware/security/volume/default change. M1 offline instructions:
tools/m1n1-client/attempt31ai-instructions.md; preserve its unfinished notes.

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

## 2026-11-12 · 31AH full Aura/kernel build and generic runtime control

Implemented the reported Aura bd9f3e8273dc/Linux dc8f6f77934b source pair. Both
Aura baseline and an original gated J716c USB2 delta compile; own padding tests
24 methods plus six C policy assertions PASS. Final 153,190,400-byte Mach-O files
pass independent raw-payload/layout checks and trusted read-only Apple inspector
(14 properties each, kcbz=0). No native entry claim. Rust/Cargo/build-std notices
are captured; path-dependent Rust strings prevent a byte-reproducibility claim.

Full GCC16.1.1 kernel Image/modules/DT compilation completed (243s initial link,
8s final incremental source-bound pass). Reconstructed 16 KiB/CTXR/SMP profile
disables write-capable SEP, retains storage as unloaded modules and strips
per-unit DROM from delivered DT. Own tests: 26 methods PASS. Initial RFKILL module
cap, missing objcopy/cache and mid-build helper-change refusal were corrected;
final unchanged-source closure passes. Original static collector normal/stall
controls PASS. New Image/private root boot diskless/noNIC in VZ: four concurrent
pinned workers, RAM checksum, timers and 60.498 s liveness PASS, then bounded
external stop (not a requested guest shutdown). VM receipt parser: 18 methods PASS.

M1 read-only tar intake: 46 methods and camera/timeline: 24 methods PASS; total138
plus six C assertions. Strict USTAR refuses PAX/GNU hidden metadata and bounded
gzip/trailer corruptions. Local-user review tar: 64 members / 34,099,303 bytes verified;
no extraction/device access. Diagnostic glibc binary/root withheld from public
delivery pending source/relink closure; no public binary Release. No Apple
bytes/pseudocode or media published. Existing REA contract findings reused; no
new Apple query needed for public-source reproduction.

Next: M1 independently reviews the exact handoff at
tools/m1n1-client/attempt31ah-instructions.md. No restart yet. Linux T6050 USB
host-only mode, exact reporter CDC/config, current 25G83 versus 26B131 pairing and
restoration design remain native gates. Camera recording/native 18-core startup/
GPU/N1/NVMe/performance are NOT RUN. All VMs stopped/locks released; host boot,
security, firmware, volumes and default unchanged. Old 31AF restoration unknown.

## 2026-11-12 · Resume with a concrete direct-entry implementation

Read current Gravity discussions and public primary source. User confirmed the
November 9 no-SPTM Mach-O proposal; it still allows native Linux alongside macOS.
Apple's 27.3 beta release notes independently resolve the old raw single-core bug
(182898702/FB23916610), released November 3 as 26C5035r. New November 11 J716c
report: Aura bd9f3e8273dc, Linux dc8f6f77934b, 27.2.1/26B131, padded Mach-O,
128 MiB CTXR window, CPUs0–17, N1/DHCP/SSH and NVMe partition read. Treat it as
an operator report with missing CDC diff/configuration/artifact hashes. New
GPU/panel PR1276 merged November12; combinations remain to qualify locally.

Public wrapper and padding implementation exist. Direct Aura entry and the
window-aware kernel differ from our old resident SPTM observer. Recorded a
coherent reuse plan for the existing two-stage Omarchy root and M1 transport.
Local version-only reads show original and lab still26.6.2/25G83. No policy query,
host modification, installation, firmware update or experimental reboot.

First bounded experiment: hash-pinned public wrapper executed only in existing
Linux7.1.6-vzrun2/Python3.14.8 VM, no NIC or physical interfaces. Three synthetic
non-executable fixtures passed independent layout/entry/raw roundtrip checks;
two invalid inputs refused. Trusted read-only macOS kmutil inspect returned0,
kcbz=0 for the small fixture. No128MiB padding, real Aura/kernel, Apple firmware
execution or native acceptance tested. VM shut down normally; locks released.
Original harness/job093 and sanitized receipt recorded. New integration design:
`research/m5-boot-route-2026-11-12.md`. Old closures remain frozen, restoration
still unconfirmed, no new physical package or restart ready.

## 2026-10-26 · 31AG: REA context provenance and original offline diagnostics

Eight fresh REA queries completed. Independent audit checks all query/run gates
and 751 words across 22 ranges with zero mismatches. Large/removed-block/fatal
pseudocode remains refused. Configure supplies a Boot collection kind distinct
from its PageProtectionType-derived profile; an intermediate private argument
interpretation was corrected before publication. Required BootKC map records,
registration limits and generic selected-object path are bounded facts. Actual
Recovery profile, native entry state and failure channel remain unqualified.

Original tools now have 65 distinct unit methods PASS: classifier13, conditional
range auditor18, selected-object reader34. Standard QEMU11.1.2 in isolated Linux
7.1.6/GCC16.1.1/binutils2.46: three complete unchanged-instruction cases PASS:
EL2 resident8192-pixel control, actual EL1 status2, raw-argument status1. Independently
compared 12 unchanged physical-byte pairs. No native image generated or run.
Two extra readonly host collection-context controls both failed71 with identical
error hashes; no properties or actual Recovery inference. Narrow diagnostic-file
availability check found no matching recent reports; no raw reports copied.

Asahi/M4 source comparison confirms current Asahi SMP/features files equal our
installed revision and the published M4 workflow uses raw m1n1. Existing kernel
and storage patches already reuse that foundation. New original selected-CBO
reader follows public installer metadata selection, never scans other objects,
changes settings or outputs private identifiers. Independent safety review PASS;
local administrator JSON requested, live check pending. This can identify a
configured payload, not default/past execution/SPTM state or complete rollback.

All REA/runtime VMs stopped, old lab job restored and both locks released. Initial
REA wrapper/aggregate-timeout issues retained separately; final two batches/job0.
No host boot/security/volume change or new test readiness. 31AF restoration/default
remain unconfirmed. M1 next:
`tools/m1n1-client/attempt31ag-instructions.md`. Evidence/code:
`research/native31ag-handoff.md`, `research/native31ag-asahi-m4.md`,
`native/boot/attempt31ag/`, `kernel/experiments/entry31ag/`,
`tools/boot-object31ag/`, `reverse-engineering/findings/cpu-startup31ag/`.

## 2026-10-26 · Direct 31AF result; qualify a silent diagnostic blind spot

Human reports successful install and Apple-logo-only lab boot directly to M5;
there is no M1 native result. Numeric exits, actual duration and capture unknown.
Return to macOS confirmed; exact boot021 rollback/default restoration explicitly
unconfirmed. Recorded direct report separately, consumed install/observation and
prepared restoration-only M1 follow-up. No redundant desktop policy command.

Three read-only reviews found whole-image readability, unsupported native EL/
handoff state and absent independent observation still make a blank ambiguous.
Fresh public maintainer evidence supports a serious firmware-dependency risk
for raw SMP; no matching reproducible resident host was found in the bounded
source review. This result does not itself test secondary startup.

Implemented a new original wrapper around the frozen harness and exact released
payload, never modifying native code. Host fixture self-test PASS. Isolated Linux
VM/QEMU 11.1.2: 12 complete cases PASS under 4KiB ordinary EL2 and 16KiB VHE;
two paint controls, ten missing-map status7 refusals without a pixel. Independently
checked 48 unchanged payload/input/table/scratch pairs and ten refusal targets.
Native cause remains unknown. First VM skipped the non-executable private job
(zero cases), then was stopped; executable bit/pre-launch check fixed; separate
successful run exit0/normal shutdown. Both locks released. No hardware/boot change.

Decision: no new experiment restart; finish restoration, then bounded offline
entry/producer qualification and independent observability. Files:
`native/boot/attempt31af-human-2026-10-26-result.md`,
`research/post31af-assessment.md`, `research/post31af-qualification.json`,
`kernel/experiments/entry31af-qualification/`,
`tools/m1n1-client/attempt31af-result-followup.md`.

## 2026-10-25 · M5 accepts 31AF review and human authorization

M1 `5352c07` is OFFLINE_REVIEW_PASS with no actionable blocker; the omitted
layout.h is separately verified by its supplemental SHA and matching full build
binding. Human authorizes the exact lab-only install, one timed 30-second test,
boot021 rollback and original/default restoration, keeping Macintosh HD Full.
Recorded separate authorization and complete current M1 handoff; frozen source
inventory, package flags and prior receipts remain unchanged.

Final M5 checks PASS: 34 source pins plus header, archive/candidate, nine archive
members, existing staged boot021/helper, page/phase byte equality and both bash-n.
No production block executed. Computer-use could not obtain a usable original
Settings window; no entry selection/authentication/Restart, no security change.
Current default is unverified; no repeated desktop policy request.

M1 prepares/serves only its existing reviewed page and confirms readiness before
human M5 restart; no M1 restart/proxy/repeated offline suites. No clipboard smoke.
Fresh Recovery guards before both writes; power off after the single 30s test;
exact independent rollback, then original desktop/default confirmations. Physical
steps remain NOT RUN. See `tools/m1n1-client/attempt31af-authorized-handoff.md`
and `native/boot/attempt31af-authorization-2026-10-25.json`.

## 2026-10-25 · M1: 31AF offline PASS with supplemental header verification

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

## 2026-10-25 · 31AE runtime review and tested immutable 31AF observer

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

## 2026-10-25 · M1: 31AE installer PASS; entry unconfirmed; restored and returned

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

## 2026-10-25 · 31AE review accepted and exact physical sequence authorized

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

## 2026-10-25 · M1:31AE independent offline review PASS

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

## 2026-10-25 · M5: exact 31AD error reproduced; 31AE data-first repair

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

## 2026-10-25 · M1: 31AD configure arithmetic error; rollback and return reported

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

## 2026-10-25 · M1: 31AD archive/candidate review PASS, exact reviews reused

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

## 2026-10-25 · M5: 31AD candidate built and released; M1 partial-review findings addressed

M1's partial review (`3720a89`) is incorporated and both findings addressed.
Finding 1 (kconfig suite absent at f806f70): the unrelated Omarchy
`omarchy-kconfig` suite is removed from the 31AD package and count; the
reproducible total is **70 methods across five committed suites** (test_ordered
32, test_image 23, test_render 5, test_write_render 7, test_verify 3). Finding 2
(real candidate + link/QEMU evidence): the isolated-VM job (088) GNU-ld two-base
link is byte-equal (`6da621da…`) and the 26 QEMU cases PASS; `ordered.py` built
the 196608-byte candidate (sha256 `406be900…cc16309`); `validate_ordered.py`
returns STRUCTURAL_PROFILE_PASS (text_exec 32768 ≤ boot_exec 98304). The
original-only archive (`3f3eb70e…`) verifies PASS (verify.py + 3 test_verify
methods), the manifest is pinned, and prerelease `native-j716c-31ad` carries four
assets; the pinned URLs resolve with matching hashes. The install/rollback and
read-only diagnosis one-paste pages are rendered privately (approval header baked
in). The earlier "macOS has no ELF linker" phrasing is corrected per M1: a host
project-local LLD exists but rejects the GNU-ld `image.ld` script; the canonical
link is GNU ld in the VM.

Native install, 30-second marker, rollback execution, Linux, SMP, GPU and
performance remain **NOT RUN**. macOS, boot policy, SIP, volumes and security
untouched; no restart. `install_authorized` false. Remaining restart gate: M1
review of the released candidate, then a fresh explicit human authorization of the
exact candidate (the 31AC approval does not carry over). Receipt:
`native/boot/attempt31ad/validation.json`.

## 2026-10-25 · M1: 31AD tests run; missing suite and failed optional link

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

## 2026-10-25 · M5: 31AD ordered-fileset candidate packaged offline; pushed for M1 review

Following the 31AC fileset rejection (exit 71), M5 built the 31AD package. The
offline hypothesis (not a diagnosis): the 31AC image placed `__TEXT_EXEC` after
`__TEXT_BOOT_EXEC`, so the installer's split-protection file-offset check
underflows an unsigned subtraction. The real Recovery error and analyzer profile
were never observed (`actual_recovery_profile UNOBSERVED`), so the exit-71 cause
remains Unknown; 31AD tests the hypothesis. 31AD relinks the unchanged,
hash-pinned 31AC payload so normal text precedes boot text and wraps it in a
nested `MH_FILESET` (196608 bytes). Code bytes are unchanged (image.ld placement
and the wrapper only).

Host offline evidence PASS on macOS (Python 3.9.6, Apple clang 21.0.0): 75
packaging/renderer methods (bootimage31ad test_ordered 32 + test_image 23,
recovery31ad test_render 5 + test_write_render 7, omarchy-kconfig 8) and five
freestanding AArch64 objects (COMPILE_PASS_NOT_LINKED, source bindings
`ac5b7fcc…1ea8fcca`); reused visible31ac/observer31ab sources byte-identical to
frozen pins. The ordered guard rejects both flat roots and the unordered nested
control.

**NOT RUN** (no ELF linker on macOS; pending isolated-VM job 088): the two-base
link, the 26-case QEMU run, the 196608-byte candidate and its real SHA-256, the
original-only archive/release, and the production install/diagnosis one-paste
pages (the rollback paste is fully determined now). Native Recovery install,
30-second marker, rollback execution, Linux, SMP, GPU and performance **NOT RUN**.
macOS, boot policy, SIP, volumes and security untouched; no restart.
`install_authorized` false; the 31AC approval does not carry to this new image.
Pushed for independent M1 review. Package: `native/boot/attempt31ad/`
(README, manifest, validation, source-sha256); review + Recovery sequence:
`tools/m1n1-client/attempt31ad-instructions.md`.

## 2026-10-25 · M1: 31AC install rejected; exact rollback and original return reported

On execution handoff `6aa6acd`, paired-Recovery guard and candidate size/hash
checks PASS. One candidate Mach-O configure invocation failed after confirmation:
human reported fileset error and stored exit 71. A prior mistyped function guard
took the no-write branch; it was not an install invocation. No raw fallback,
candidate retry or diagnostic selection followed. Fresh base guard PASS/0 before
the approved exact boot021 rollback. Human reported reinstall success, safe return
to Macintosh HD, then separately confirmed original default Startup Disk.

The rollback numeric exit/full postcheck were not separately captured; success
is the reported guarded branch, not independent M1 installed-slot verification.
31AC native boot, marker observation, live version, Linux/SMP/GPU/performance
remain NOT RUN. Root cause Unknown; complete fileset error text unavailable.
31 pins, clean client `57a9339` and 539 prior evidence files reverified unchanged;
old reviews/receipts untouched. Temporary package-only HTTP server stopped.
No new tests or physical action needed for this documentation handoff. Evidence:
`native/boot/attempt31ac-recovery-2026-10-25-result.md` and JSON.

## 2026-10-25 · 31AC approved; lab Startup Disk selected for Recovery handoff

Reviewed M1 `f6fae6c`: PASS, no actionable offline blocker. Direct human approval
now covers the reviewed lab replacement/temporary-default/one-test/rollback
sequence. Archive and 31 source pins reverify; existing staged boot021 and helper
match exact hashes without modification or execution. Independent sequence audit
found no blocker. Original Full/lab Permissive are required throughout.

Human completed the displayed authentication. System Settings now shows iLinux
Boot Lab selected; Restart was not clicked and the completed default-change flow
is not yet confirmed. No Recovery installation or native result is claimed.
Next: M1 reads `tools/m1n1-client/attempt31ac-authorized-handoff.md`, guides the
human into lab-paired Recovery, then follows the frozen install/one-observation/
exact-rollback sequence. No new security downgrade, volume change or proxy run.
Separate authorization receipt preserves all frozen package/review bytes.

## 2026-10-25 · M1: 31AC offline package/source review PASS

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


## 2026-10-25 · 31AC integrated entry and meaningful native test prepared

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


## 2026-10-25 · M1: 31AB packaging, observer and compile-only checks PASS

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


## 2026-10-25 · 31AB: executable original entry and bounded observer work

Incorporated M1's 31AA reviews without changing their frozen implementation.
The original resident-host entry now links, has a complete instruction/relocation
audit, and produces byte-identical payloads at two bases. Nine actual standard
ARM emulator cases pass, including EL1, EL2, VHE and three deliberate BRK vector
entries. The packaged original 112 KiB Mach-O image passes read-only boot-property
derivation. No monitor transition or Apple firmware executes in these tests.

REA qualifies the selected cold-entry state and physical-aperture lookup, then
traces the producer of the count/table pointers. Separate original marker and
translation components make the next observation practical without assuming a
physical framebuffer address is directly writable. Their exact results, versions,
bindings and remaining integration limits are in the 31AB receipt. Proprietary
artifacts and raw disassembly remain private ignored data.

No local all-core workaround exists yet; the software route remains viable enough
to investigate and an Apple-only restriction is not proved. Next integrate an
observable resident entry, then qualify its monitor lifecycle before one bounded
physical-secondary test. No unchanged raw-start retry, restart, installation,
security/volume change or external message was performed. The known working boot,
GPU work, 22 prior closures and unrelated Omarchy changes remain intact.

Evidence: `native/boot/attempt31ab/validation.json`,
`virtualization/jobs/086-offline31ab/validation.json`,
`research/native31ab-route.md`. M1's focused review is described in
`tools/m1n1-client/attempt31ab-instructions.md`.

## 2026-10-25 · M1: 31AA planner tests and research-supplement review PASS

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


## 2026-10-25 · Complete the 31AA local handoff research supplement

Preserved the other session's `d2df23b` publication of the original registration
planner and its final Linux VM test. Independently reran the committed planner
on macOS: all 11 unique C groups pass optimized and ASan/UBSan; the AArch64
relocatable object compiles. Its 12 source bindings, generated 18-CPU fixture and
test markers match the retained final VM085 run exactly. No frozen implementation
or earlier source closure was changed. Source class tags remain metadata, not
evidence of heterogeneous scheduling or measured performance.

Completed the previously unpublished local REA record. Both bounded queries
returned; the small helper initializer has complete bounded evidence, while the
image-fixup whole-function result remains refused. Independent branch analysis
supports the local no-chained-fixups path and distinguishes fixed monitor dispatch
from the helper utility and XNU-specific surrounding hooks. Public and local
evidence now support investigating an original image without pointer fixups,
while preserving image metadata and the vector/fixups-completion protocol.

The remaining contract is the minimum actually used by the original host, rather
than every unused byte in the 848-byte record. Dispatch preservation, permitted
entry state, mapped stacks/vectors, exception continuation and physical-secondary
observation remain unresolved. No monitor invocation, native boot or performance
result is claimed. No macOS, installed-object, security, volume or outreach change.
M1 receives a separate research supplement; no restart is requested.

See `native/boot/attempt31aa-research/validation.json`,
`research/native31aa-handoff.md` and
`tools/m1n1-client/attempt31aa-research-instructions.md`.

## 2026-10-24 · M1: 31Z entry/memory review and sanitizer checks PASS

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


## 2026-10-24 · 31Z local SPTM contract and original entry/memory helpers

Reviewed M1 commit776b54f; its full20-case inspector result reproduces31Y.
Installed SDK headers and current/retained kernel evidence now qualify selected
entry, memory and registration requirements. The local cold consumer copies848
monitor bytes; none of the measured SDK profiles matches. The independently
corroborated +24 field is a physical allocation boundary. CPU registration uses
zero-extended32-bit ADT affinity, not the diagnostic MPIDR with Aff2 bits, and
requires the boot CPU and resident monitor before lockdown.

Implemented original portable C entry classification, an opaque848-byte snapshot,
the selected physical-field decoder and exact memory-range planning with retained
reservations.16 unique groups pass optimized and ASan/UBSan on macOS and an
isolated ARM64 Arch VM. Coverage includes854 rejected lengths,848 byte-position
checks and2304 independent bitmap-oracle cases. Final sources and markers match
across systems. Two freestanding AArch64 objects compile; they are not linked or
bootable. The memory object requires memcpy/memset at future integration.

REA outcomes: two cancellations on the full kernel, two limited completed
dossiers on an analysis-only carrier; whole-function pseudocode refused for both.
Independent source/LLVM checks cover1672 words with zero mismatches. Public review
retained8 source fetches;6 installed SDK headers stay private.4 baseline plus12
conditional compile-only layout checks completed. The initial minimal Linux VM
passed optimized tests but lacked sanitizer runtime libraries; final VM084 passed
both variants using existing tools. Failures and limits remain in the receipts.

No registration planner, lifecycle validator, native entry or CPU-start controller
is implemented. Complete matching handoff/helper state, accepted host image and
physical entry remain the next dependencies. No hardware performance result or
Apple-only necessity is established. All19 earlier source closures are unchanged;
macOS, installed objects, policies and volumes are untouched. No outreach.
**Native31Z HOLD / NOT RUN; no restart.** M1 instructions:
`tools/m1n1-client/attempt31z-instructions.md`; evidence:
`native/boot/attempt31z/validation.json`, `research/native31z-handoff.md` and
`research/native31z-public-contract.md`.

## 2026-10-24 · M1: 31W/X/Y review and local inspector reproduction PASS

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


## 2026-10-24 · 31Y format discriminator and CPU2 plan

The user declined external outreach; no message was posted. An original,
read-only format experiment now produces the relevant nonzero boot property
from public boot/SPTM segment roles. Twenty cases match the macOS25G83 reference:
six loading errors, nine property errors (despite exit0), five derivations.
This qualifies parser behavior only, not installation, firmware acceptance or
physical secondary entry. REA independently narrows the wrapper's serializer
choice; its indirect CLI binding remains unproved.

Public XNU exposes a concrete missing interface: an already running SPTM supplies
an entry reason and two argument pointers, followed by memory/fixups obligations.
Public Aura's raw entry does not implement that interface. The matching T6050
argument/header and lifecycle contract remains unqualified. An original adapter
is a plausible software route; no working workaround or Apple-only necessity is
proved. A separate original CPU2 planner derives a same-M0 control and corrects
the observer ranges needed for CPU2, but contains no native controller.

**23 tests (14 format, nine CPU2) PASS on macOS and isolated ARM64 Linux.**
All20 generated fixtures match across systems; the local inspector's complete
matrix matches its reference. Independent review fixed unknown-output handling
and rejected80 diagnostic variants. One REA query completed;139 instruction words
match independently. Public review verified28 files; all18 older source manifests
and their contents remain unchanged. No native or performance result is claimed.

**Native31Y HOLD / NOT RUN; no restart.** macOS, installed objects, security and
volumes are untouched. M1 follows `tools/m1n1-client/attempt31y-instructions.md`;
receipt: `native/boot/attempt31y/validation.json`. The next engineering dependency
is the applicable monitor-to-OS entry/memory/fixups contract, not another unchanged
CPU1 start. GPU work and the known working boot remain unchanged.


## 2026-10-24 · 31X strongest CPU lead and remaining dependency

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


## 2026-10-23 · 31W CPU stop criteria and GPU pressure composition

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


## 2026-10-23 · M1: 31V independent offline review PASS; no restart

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


## 2026-10-23 · 31V alternate bootstrap audit and mapping-message implementation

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


## 2026-10-23 · M1: 31U independent offline review PASS; no restart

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


## 2026-10-23 · 31U handoff comparison and receive-ring implementation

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


## 2026-10-23 · M1: 31T independent offline review PASS; no restart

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


## 2026-10-23 · M5: 31T entry-state investigation and GPU lifetime code

M1's 31S review `822d53f` is incorporated. CPU REA completed two corrected
function-entry queries; two initial table-address refusals remain recorded.
Independent decoding matches 82 CPU words (81 new), with zero mismatches.
The firmware already contains a separate range-control preparation path, but
historical reachability and effective CPU1 entry/protection state remain unknown.
Boot-CPU observations and hypervisor shadow arrays do not establish that state.

Six GPU REA queries trace bounded mapping preparation/completion and shared-data
allocation/initialization edges; truncated allocation P-code remains unaccepted. Memory completion is not a firmware acknowledgment;
an error may already have rolled back its preparation. Original C explicitly
separates acceptance, cleanup obligation and opaque status, completes each
reported obligation once, and retains unresolved leases. All obligations must
be independent, with no consumer use during preparation and qualified safe
release later. No native mapping adapter, publication or device transport exists.

**458 pins /216 Python methods /88 C groups PASS** on macOS and isolated Linux
VM080; the new 14 C groups also pass ASan/UBSan. Host, curated-host and VM review
JSON are byte-identical. Thirteen earlier frozen closures remain unchanged.
Public-source investigation found no verified T6050 startup workaround; the
XNU-compatible shim remains incomplete, and hypervisor guest setup requires
already working host secondaries. An Apple-only remedy is not established.

**M1 next:** `tools/m1n1-client/attempt31t-instructions.md`, independent offline
review and publication. **Do not restart: native31T HOLD / NOT RUN.** CPU1
UNVERIFIED; native SMP/GPU and performance/energy improvements NOT MEASURED.
macOS, boot policy, volumes and installed images remain intact. Validation:
`native/boot/attempt31t/validation.json`.

## 2026-10-23 · M1: 31S independent offline review PASS; no restart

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


## 2026-10-23 · M5: 31S CPU service owner resolved; GPU bootstrap code tested

Accepted M1's 31R review `ff1ed8e`. REA completed two CPU and six GPU queries;
independent decoding matches 321 CPU words and 644 GPU words without mismatch.
157 CPU words are new beyond the checked 31L/Q/R union; 164 overlap. All reported
decompiler warnings and older whole-function refusals remain explicit.

CPU services 12/17 resolve through the retained generic boot image's own
dispatcher to local range-register handlers. The separate table anchor matters;
the new original resolver checks it with explicit digest-bound mappings and
five selected targets. Static ownership is resolved, but historical arguments,
effective secondary protection and CPU1's first fetch are not. No release fix
or causal firmware restriction follows from range-handler identification.

GPU analysis distinguishes software owner/callback binding from a device
handshake and establishes the full bootstrap header, 44-bit address field and
endpoint selector. Original C validates the format, preserves the full receive
word, and invokes an injected transport callback exactly once. It does not
qualify addresses, infer readiness, retry errors or provide a native transport.
Pinned m1n1/Gravity source corroborates the format; shared lineage is explicit.

**441 pins /207 Python methods /74 C groups PASS** on host, curated host and
Linux VM079, with byte-identical review JSON (`85d12acd…b0e1e39`). New 14 C
groups pass Linux ASan/UBSan. The VM had only loopback, curated sources and the
retained image were read-only, and all four REA batches plus job079 exited 0.
Twelve earlier closures, consumed evidence and native images remain unchanged.

Public-source review found relevant cache-coherency work and other-chip SPTM
research, but no demonstrated T6050 SMP workaround or G17C runtime path. The
reported firmware misconfiguration merits investigation; an Apple-only remedy
has not been established. The next useful CPU work requires effective entry/
range-state evidence; GPU work requires shared-data publication, address/role
ownership and completion qualification. Adjacent static queries alone cannot
recover historical CPU state.

**M1:** follow `tools/m1n1-client/attempt31s-instructions.md` and publish an
independent offline review. **Native31S HOLD / NOT RUN; do not restart.** No
macOS, policy or volume change, no hardware operations or parity claim.
Evidence: `native/boot/attempt31s/validation.json` and the three 31S research notes.

## 2026-10-23 · M1: 31R independent offline review PASS; no restart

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


## 2026-10-23 · M5: 31R offline implementation and related-project comparison

M1's31Q review `bc4d46c` is incorporated. Four CPU and three GPU REA queries
completed. Independent checks match853 CPU words (156 new beyond31Q) and1,233
GPU words with zero mismatches. CPU range wrappers cross an unresolved service
boundary; the nearby error reporter and six-descriptor setup do not identify a
CPU-release fix or CPU topology. GPU preload, payload, subscription, match and
acceptance are separate facts. One whole-function decompiler rejection remains
explicit; bounded evidence does not override it.

Original C attachment-evidence lifecycle code handles provider reset, explicit
acceptance/rejection, replacement and stale-instance callbacks. It has no native
adapter or hardware operations. **420 pins /176 Python methods /60 C groups PASS**
on macOS and isolated Linux VM078; new21 C groups also pass ASan/UBSan. Host,
curated-host and VM review JSON are byte-identical. All older frozen closures,
receipts and installed images are unchanged.

Public-source comparison documents newer Gravity UAT work and Aurora's M5 Mesa
proposal, with actual G17C exclusions and UAPI differences. No newly verified
T6050 SMP fix or G17C runtime path was found. iLinux's value is this exact machine's
Omarchy integration and measured development, with shared Asahi/Mesa foundations;
related Arch/Hyprland and Omarchy performance projects are acknowledged.

**M1 next:** `tools/m1n1-client/attempt31r-instructions.md`, independent offline
review and report. **Do not restart: native31R HOLD / NOT RUN.** CPU1 UNVERIFIED;
native GPU/SMP and performance/energy improvements NOT MEASURED. No macOS, boot
or volume change. Validation: `native/boot/attempt31r/validation.json`.


## 2026-10-23 · M1: 31Q independent offline review PASS; no restart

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


## 2026-10-23 · M5: 31Q offline CPU/GPU checkpoint PASS; no restart

Reviewed M1's31P report `5058916`:379 pins/122 Python methods/12 C groups pass,
with no native operations. Preserved its report and every earlier frozen closure.
Further REA completed five CPU and five GPU queries. Independent instruction
validation covers2,701 CPU words in25 blocks and489 GPU words in7 disjoint ranges;
zero mismatches. Three earlier GPU query deadlines and a pre-query share-mount
refusal are retained. CPU queries completed despite a post-VM wrapper bookkeeping
fault; no result was silently promoted from an incomplete request.

CPU analysis connects the current generic raw-image metadata producer with the
firmware's preparation branches. The raw serializer omits `kcbz`; historical
installer output is not available, so the historical branch remains inferred.
The48KiB fallback allocation supplies three16KiB memory ranges and is distinct
from entry-vector selection. This narrows the trace without proving CPU1's first
instruction or identifying a missing release step. No protection/firmware replay.

GPU analysis establishes a bounded32-bit-page/16KiB-unit GPTBAT format, a
translation-dispatch wrapper, and a provider/consumer null-payload success path.
The provider's Release label is not firmware ABI. Whole-function evidence gates
reject three dossiers; only independently checked bounded behavior is used.
No live address, runtime class, firmware ownership or UAT configuration is inferred
from integer width. Original implementation was written from public API and
behavioral facts by a session that did not inspect Apple code.

Added a portable GPU VA planner and separately typed GPTBAT codec, with full64-bit
bounds, reserved-range and object checks, ordered operations, and unchanged output
on validation failure. This is local transactional validation, not kernel ioctl
atomicity. New tests include139,392 page-grid cases,500 high-VA translations,
16,383 alignment refusals and10,000 conversion roundtrips. No ioctl, MMIO or queue
submission is generated.

Final integration: **402 pins,167 unique Python methods,39 portable C groups**
pass on macOS and isolated ARM64 VM077. The27 new C groups pass ASan/UBSan;
the12 prior groups pass the normal portable intake. VM verifies loopback only,
uses curated read-only sources and RAM build storage. Host/full, host/curated and
VM JSON are byte-identical. Prior public Mesa build remains prior evidence;
upstream builds and physical benchmarks were not repeated.

**M1:** follow `tools/m1n1-client/attempt31q-instructions.md`, publish independent
offline results and wait. Native31Q HOLD / NOT RUN; CPU1 UNVERIFIED; native G17C,
performance and energy NOT MEASURED. No Mac restart or macOS/boot change.
Validation: `native/boot/attempt31q/validation.json`.

## 2026-10-22 · M1: 31P independent offline review PASS; no restart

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


## 2026-10-22 · M5: 31P original GPU code and offline integration PASS

Merged M1's31O independent review `1ac4f62`, preserving its report and all earlier
native receipts. No physical test followed. The new CPU REA pass completed six
queries; one preceding request was interrupted and one unstarted. Independent
instruction checks cover1,955 unique words/7,820 bytes with zero mismatches.
The verified image metadata gates additional-object preparation. Native values,
actual raw-boot branch and the missing CPU1 startup prerequisite remain unknown;
there is no established new hardware release operation. Details:
`research/native31p-firmware.md`.

Implemented original Python/C GPU descriptor validation/serialization, full64-bit
address preservation, role-separated overlap checks and J716c/T6050 identity and
resource checks. The actual sanitized metadata needs41 address bits; an old
research table had displayed only32. Address translation, UAT and firmware ABI
remain unknown; code generates no reservations, page tables, messages or MMIO.
See `research/native31p-gpu-contract.md` and `kernel/experiments/gpu31p/`.

Public Gravity Mesa compiled in a separate network-disabled ARM64 VM:514 build
actions and396 passing compiler/layout/library gtests. The offline Apple9 shader
tool is built; no GPU submission ran. Ten signed build packages were verified and
extracted into guest RAM, with installed package lists unchanged. Kernel object
build was explicitly skipped due unqualified Rust/LLVM pairing. Full pins,
versions, warnings and prior failed preflights: job075 validation/build note.

Final integration: **379 source pins,122 unique Python methods,12 C test groups**
PASS on host and VM076, ASan/UBSan PASS. Host/full, host/curated and VM review JSON
are byte-identical. A curated-tree failure exposed an unpinned dependency in the
older31O runner;31P now pins the unchanged checker. Prior frozen records remain
unchanged. The older31O network-isolation claim is also corrected explicitly in
`research/native31p-environment.md`. Final runs verify loopback only.

**M1 handoff:** `tools/m1n1-client/attempt31p-instructions.md`; independent offline
review only. **No restart; native31P HOLD / NOT RUN.** macOS, boot settings and
installed image unchanged; all-core/G17C/performance/energy parity unverified.
Complete result: `native/boot/attempt31p/validation.json`.


## 2026-10-22 · M1: 31O independent offline review PASS; no restart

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


## 2026-10-22 · M5: 31O offline evidence tools and firmware review PASS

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


## 2026-10-22 · M1: 31N pair completed; no CPU1 identity; returned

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


## 2026-10-22 · M1: 31N independent offline intake PASS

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


## 2026-10-22 · M5: 31N startup pair implemented and validated offline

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


## 2026-10-22 · M1: 31M cache qualification/controls PASS; no CPU1 identity; returned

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


## 2026-10-22 · M1: 31M independent offline intake PASS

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


## 2026-10-22 · M5: 31M observer correction implemented and validated offline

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


## 2026-10-22 · M1: 31L controls PASS; both Normal channels negative; returned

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


## 2026-10-22 · M1: 31L native-release intake PASS; historical local review preserved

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


## 2026-10-22 · M1: 31L offline contract PASS; consumed receipts preserved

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


## 2026-10-22 · M5: REA first-fetch investigation and original31L visibility experiment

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


## 2026-10-22 · M5: 31K assessed; executable offline entry checks for31L

Reviewed M1 `b820110`: CPU0 control PASS, cold183/vector91 phase-zero samples,
both CPU1 starts acknowledged, power/opaque transitions without execution proof.
The observation deadline is a stop boundary, not the cause of missing entry.
No concrete first-store encoding or CPU0 publication defect was found.

Implemented original exact-prefix/address/translation/evidence checks in
`kernel/experiments/smp31l-analysis/`. **macOS24 full-symbol +24 image-only tests
PASS; VM07024 full-symbol tests and both checker commands PASS; independent320
single-bit prefix mutants rejected.** Review found and fixed malformed-evidence
handling and absent acquisition-counter validation before final tests. The tool
checks56 address and112 supplied translation cases without pretending to emulate
Apple firmware or establish CPU1's context. Frozen254/J226/I202 pins unchanged.

Two fresh REA queries and320 independently checked instruction words clarify
the firmware entry producers; no additional reset-release operation or passive
PC observer is established. Details: `research/native31l-entry.md`.
The [result review](research/native31k-result-review.md) explains why neither a
blind cache clean nor an unverified debug-register read is a justified fix.
**Physical31L remains HOLD / NOT RUN** until a new entry/fetch/store distinction
is supported. [M1 handoff](tools/m1n1-client/attempt31l-instructions.md) is
offline only. No macOS, native target, installed image, boot setting or volume
changed. CPU1/Linux SMP and performance parity remain unverified.

## 2026-10-22 · M1: 31K control PASS; observation deadline without cold/vector marker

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


## 2026-10-22 · M1: 31K independent image-only intake PASS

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


## 2026-10-21 · M5: fresh REA and 31K implementation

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


Newest first. Each milestone lists: discovered, implemented, tested,
measured, still unsupported, and next.

---

## 2026-10-21 · M5: 31J assessment and next experiment criteria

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

## 2026-10-21 · M1: 31J connection PASS; power/opaque state change, entry timeout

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


## 2026-10-21 · M1: 31J independent intake and retained runner PASS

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


## 2026-10-21 · M5: 31J connection boundary fixed and validated offline

**Discovered:** M1 host check `ed3a63a` (execution `aa3f668`) returned empty
cached-registry stdout, exit 0, no inventory/primary classification. This
confirms the condition now, not 31I's missing original input. Its zero device
opens/requests apply only to that host-only diagnostic. More CPU/firmware changes
would not resolve the parser/reservation gap.

**Implemented:** separately pinned 31J connection module and wrapper. At most
4 cached queries, 3 seconds each, 1-second waits, 15 seconds total; only exact
empty output or valid zero-primary inventories may wait before any open.
Malformed/query/ambiguous-identity/path failures stop. Separate durable discovery
and native journals, source recheck, precise connection phases and truthful
attempted/returned flags. Native consumption follows readiness, before one serial
attempt. No reconnect/retry afterward. Supervisor invocation is recorded separately
from native consumption. Outer deadline/interrupt provenance survives secondary
journal/cleanup errors. Same 31I target operations and CPU gate, new J token and
receipts; existing topology includes all 12 Performance (M) and 6 Super (P) cores.
This diagnostic still targets CPU1 only.

**Tested:** VM068 guest exit 0: 602 full-symbol methods, 579 image-only methods,
24 actual pinned-client wire scenarios. macOS Python 3.9.6 image-only 579 PASS.
New coverage includes real discovery parsing through the wrapper with mocked
registry/serial boundaries; strict faults, journals, deadlines and exact I/J
success/timeout transaction parity. Initial VM run caught a Python 3.14 class-
metadata assumption in a test; explicit metadata handling fixed it without a
production change, then the entire job passed. Independent review PASS. New
226-file manifest; frozen I202/host6 unchanged. M5 checkout lacks the optional
client venv, so the packaged runner is for M1's independent check; the direct
controller offline check passed in both intakes. Details, hashes and versions:
`native/boot/attempt31j/validation.json`.

**Measured/limitations:** no target hardware access this turn; no native CPU,
SMP or performance result. Offline tests cannot prove physical enumeration,
reset routing or CPU1 execution. Existing REA-backed firmware conclusions remain
unchanged. Installed boot021, retained boot042, macOS and boot settings untouched.

**Next:** supersede the host-only hold with the separately reviewed 31J release.
M1 follows `tools/m1n1-client/attempt31j-instructions.md` and publishes readiness
before the M5 restart. No M1 reboot or new artifact transfer needed. One fresh
human-started lab session, bounded combined discovery/CPU1 campaign, immediate
Macintosh HD return. No old receipt reset, extra core or Linux continuation.
Outcome table: `research/native31j-connection.md`.

## 2026-10-21 · M1: one31J host diagnostic; empty cached-query stdout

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


## 2026-10-21 · M5:31I reviewed; reproduce host parser gap and prepare no-restart diagnosis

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


## 2026-10-21 · M1: 31I connect-stage InvalidFileException; normal return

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


## 2026-10-21 · M1: 31I independent image-only intake PASS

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


## 2026-10-21 · M5:31I firmware-backed readback correction; offline PASS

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


## 2026-10-21 · M1: 31H unexplained high reset field; no CPU1 start; safe return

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


## 2026-10-21 · M1: 31H independent offline intake PASS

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


## 2026-10-21 · M5:31H firmware REA and bounded core-state campaign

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


## 2026-10-21 · M5: 31G reviewed; reset-format evidence gap reproduced

31G confirms CPU1 PS actual 0 → 15 after the second start; it does not
establish CPU1 execution. The old RVBAR report discarded bits 11:1/63:48,
so its vector match establishes only equality of the legacy bits47:12 page
field. Eight new offline regression tests reproduce that information loss;
bit11 address semantics
remain UNKNOWN. No new REA query, VM run or hardware operation this review.

**31H is offline investigation only; no native controller ready or restart
requested.** M5 next resolves reset-format/entry ownership and qualifies an
independent observation before constructing one informative campaign. M1
preserves 31G evidence and follows `tools/m1n1-client/attempt31h-instructions.md`
(offline hold). Plan: `native/boot/attempt31h-plan.md`. Frozen 31G controllers,
manifests and pinned navigation remain intact. No macOS/boot/security changes.

## 2026-10-21 · M1: 31G PS actual changes; entry timeout; safe return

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


## 2026-10-21 · M1: power/entry campaign 31G offline readiness PASS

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


## 2026-10-21 · M5: 31G ready offline — power/entry evidence and all18 topology routing

31F consumed at `f2d9035`; no CPU1 marker despite CPU0 publication. **31G is
ready offline; native31G/CPU1/Linux SMP NOT RUN.** Fresh REA and safe read-only
macOS topology collection confirm CPU1's existing start address/mask. They also
identify the four-core stride assumption for later clusters: this machine's
12 Performance (ADT M) +6 Super (ADT P) cores occupy three six-core clusters.
An original `acc-cores`/die-local-ordinal planner now validates all18 routes;
only CPU1 is permitted in the native controller.

31G adds live ADT binding and at most8 fixed32-bit CPU0/CPU1 power-state reads
around the unchanged two CPU1 starts. Existing recorder/reset/spin evidence
remains. Partial reads persist; first fault stops; no PS writes or extra cores.
An overdue observation is distinct from natural arrival expiry, preventing
extra reads after a deadline. Power status is not code-entry/reset proof.

**255 full-symbol VM methods /232 image-only methods PASS;166 source pins.**
Actual pinned-client/ADT parser paths,11 invalid-binding cases,222 mutation
fault/lost-ack scenarios,all8 PS read failures, GNU/Clang/Python helper equality
and two guard-page width harnesses PASS. VM job065 guest exit0. Details:
`native/boot/attempt31g/validation.json` and controller review; REA findings:
`research/native31g-reset-routing.md`. No native speedup claimed.

M1 next: `tools/m1n1-client/attempt31g-instructions.md`, offline intake, publish
readiness, then wait for the human's fresh M5 lab start. Existing boot021 and
boot042 package; no transfer/install/security/volume change, routine M1 reboot
or policy check. One supervised90-second-bounded session, then Macintosh HD.
Consumed controllers/receipts preserved. M5 owns next evidence interpretation;
M1 owns intake/live capture only. Unrelated Omarchy work remains untouched.

## 2026-10-21 · M1: 31F vector recorder published; CPU1 timeout; return confirmed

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


## 2026-10-21 · M1: vector-first 31F offline readiness PASS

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


## 2026-10-21 · M5: 31F complete offline; core-type-aware path to all18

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


## 2026-10-21 · M1: 31E RAM recorder published; CPU1 timeout; safe return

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


## 2026-10-21 · M1: early recorder 31E offline readiness PASS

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


### 2026-10-21 · M5: native31E controller ready offline; M1 intake then one lab boot

Implemented the original early CPU1 recorder's bounded native adapter. It
checks the existing code-write alias with 16 fixed translation probes, publishes
body before hook, verifies both address views and the rest of the loaded text,
and preserves partial recorder/reset/spin observations. New guard-free 32-bit
startup helper performs the same two approved CPU1 writes without the old RPC's
temporary global exception-guard window. Only verified arrival plus a complete
record permits eight timer callbacks and a final park check. No Linux handoff.

**181 unique Python methods PASS in ARM64 VM job 063; 141 in M1-style image-only
host intake.** Real pinned client/BootArgs/ADT paths PASS for EL1, EL2/VHE and
partial timeout. GNU/Clang helper byte equality, frame-store sanitizer tests,
240 mutation-failure cases, 1,512 publication interleavings and 164 recorder
instruction fault stops PASS. 112 source pins; independent publication and
controller reviews complete. Native31E/CPU1/Linux SMP still **NOT RUN**.

M1 next: pull, run `tools/m1n1-client/attempt31e-instructions.md` offline intake,
publish readiness, then wait for the human's fresh M5 Boot Lab start. Existing
boot021/package only; no AirDrop or installation. A healthy M1 needs no routine
restart. One supervised session, 90-second human bound, immediate Macintosh HD
return after any result. No repeated policy checks, retry/reconnect, protection
change, volume/storage operation or macOS modification. Prior receipts frozen.
Validation: `native/boot/attempt31e/controller-validation.md`. CPU1 entry remains
unverified; next physical evidence determines the move to two-core Linux
correctness/renderer/memory tests. No performance or efficiency gain claimed.

### 2026-10-21 · M5: 31D reviewed; offline CPU-entry lab and recorder ready, native HOLD

31D acknowledged both starts but showed no CPU1 reset record in 171 samples;
entry remains unverified. Fresh REA checked two functions / 96 byte-and-LLVM
matched instruction words; no extra CPU1 power write was established. Exact
public-image review found an MPIDR-first partial-publication observer defect;
it did not trigger 31D. Original classifiers, bounded observer, entry interpreter,
campaign replay and a **204-byte stackless recorder proposal** are implemented.

**110 Python methods PASS** in ARM64 VM job 062; 38 source pins, GNU/Clang
recorder byte equality and ordinary STP checks in normal/sanitizer builds PASS.
Offline checks caught and fixed test scratch, assembly relocation, decoder and
output-containment issues before any native use. M1 image-only intake: 77
methods; full-symbol checks remain explicit VM-only evidence there.

**Do not restart for this handoff. Native31E/CPU1/Linux SMP NOT RUN.** Next:
implement/review the recorder's bounded RAM-code publication and observation
adapter, then one richer conditional CPU1 session. Device-memory C-stack
proposal remains held. Future M1 health checks replace automatic helper reboot;
no routine policy recheck. Installed boot021/macOS/settings and consumed receipts
remain intact. Current instructions: `tools/m1n1-client/attempt31e-instructions.md`;
review/validation: `native/boot/attempt31e/`; strategy:
`research/testing-strategy-31e.md`. No performance or efficiency gain claimed.

## 2026-10-21 · M1: 31D UART isolation completes; CPU1 timeout; safe return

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


## 2026-10-21 · M1: CPU1 console isolation 31D offline readiness PASS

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

## 2026-10-21 · M1: 31C RAM gate PASS; CPU1 arrival timeout; safe return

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


## 2026-10-21 · M1: corrected CPU1 controller 31C offline readiness PASS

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

## 2026-10-21 · M1: 31B refused at RAM-bound preflight; safe return confirmed

**Observed:** execution `a6ced17` after M5 handoff `7d505fd`; the single
supervised 31B run returned **STOP / preflight / `ram_bounds`**, controller exit
1 in 0.781 s, supervisor 1.192 s with no deadline. **Zero mutation requests,
CPU-start writes attempted/acknowledged and completed requests.** No helper
allocation/upload, CPU1 setup or start. Human confirmed usual Macintosh HD
return at +57.883 s, within 90 s. No retry or further target command.

**Tested:** 36 source pins, 13 boot042 package files and 46 offline Python
methods PASS before the live run; production/test sources stayed unchanged.
**Unknown:** actual rejected RAM bounds and cause. CPU1 entry, Linux/native
SMP, renderer, performance and energy tests **NOT RUN**. Installed boot021,
pinned client, macOS and settings unchanged; routine rechecks waived and
protections remain last reported. **Next:** M5 reviews the range predicate and
pinned BootArgs interpretation offline with a representative regression
fixture. Keep the consumed receipts; another run requires separate review.
Evidence: `native/boot/attempt31b-2026-10-21-result.md` and its sanitized JSON.

## 2026-10-21 · M1: CPU1 controller31B offline readiness PASS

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

## 2026-10-21 · M1: census31A complete; Macintosh HD return confirmed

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


## 2026-10-21 · M1: census31A offline readiness PASS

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


## attempt31 final-copy experiment, 2026-10-21

Reviewed attempt30 (`45952cc`): native compositor CPU near 97%, full callbacks
about 515 ms, tiny callbacks about 256 ms; CPU estimate near 2.65 GHz. Original,
default-off Hyprland final-copy optimization built and pixel-checked. VM
headless crossover full medians 104.3 ms versus 78.3 ms (about 25% lower), no native
speed/energy/parity claim. Exact packed-root fallback, identity refusal and
independent cleanup checks PASS. Full-pair VM boot/desktop/second SSH link PASS
(373s wall);143 final host tests PASS. Native/live NOT RUN; M1 intake pending.

New matched pair: stage one 60,669,159 bytes (`6ffb37b9…91752`), root
2,472,878,772 bytes (`e600aeb3…466c8`). Derived from attempt28; only compositor,
experiment assets and stage-one pairing change. Boot042/DT, installed boot021,
client57a9339, keyboard/login and one core retained. Never mix pairs. No CPU
register/module, SMP, storage, Wi-Fi, macOS, security/default/volume change.

M1 follows `tools/m1n1-client/attempt31-instructions.md`: privately receive both
images, verify offline and publish readiness, then wait for human start. One
crossover and 45s human test within the fixed 600s switch-to-return window; both
collector and independent service reset the drawing option to0. The custom
executable remains only in RAM until shutdown. Routine policy checks waived.
See `native/boot/attempt31/validation.md` and `kernel/experiments/desktop31/PLAN.md`.

**Measured:** 64 GLES output comparisons zero differing bytes; three actual
framebuffer-pair checks equal; 42 copies. FP16, resolution and rotation fallbacks
retain original drawing. All quiet-run samples and separate packed-root sanity
samples are retained. Native presentation/power are unmeasured. Existing REA
facts reused; no new proprietary decompilation for this open-source path.

**Next:** M1 intake and one native A/B; compare callbacks, process CPU, IPC and
timed human actions. If copies are inactive, diagnose eligibility instead of
claiming a speedup. If rendering improves but menus remain slow, isolate the
remaining event-loop/presentation delay. Continue SMP entry-state research;
CPU frequency alone cannot establish graphics or energy parity.

## 2026-10-20 · M1: attempt30 latency collection and Macintosh HD return complete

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


## 2026-10-20 · M1: attempt30 desktop bundle offline ready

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


## 2026-10-20 · M5: attempt30 desktop attribution prepared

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


## 2026-10-20 · M1: attempt29 memory diagnostic complete; return within deadline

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

Next: M5 reviews the full matrix and outcome limits offline; no new attempt selected.


## 2026-10-20 · M1: attempt29 memory bundle verified; offline ready

M1 pulled handoff **`b828d42`** and verified the supplied **143,360-byte**
`memory29.tar`, SHA-256 **`561b6395…4f714`**: exactly four regular members,
all member/manifest hashes PASS, collector byte-identical to Git. Verified and
moved the bundle into ignored build/attempt29; retained attempt28 pair freshly
rehashed with embedded pins PASS. Boot042 13 files, all30 new source pins,
new memory-observe offline launcher/sender, client `57a9339`, eleven helper
pins and SSH/key/no-forwarding checks PASS. **106 M1 methods PASS / 2 absent
legacy-fixture SKIPS**, no fixes needed. **Native/live/module/collection NOT
RUN; launches=0, root/bundle sends=0; no real window armed.** Next: fresh M1
restart/cable/power/unlocked/recording procedure and explicit human start.
Routine policy checks waived; no boot/settings/volume or hardware change.
Evidence: `native/boot/attempt29-m1-offline-2026-10-20.md`.

* Tests: two observation profiles 38, earlier profiles 43 PASS / 2 SKIP,
  bundle/decoder 12, M1 collector 13. All four suite processes exit0.
* Native architectural values, actual huge backing and memory matrix remain
  unobserved. M5's macOS/REA/VM evidence and failures remain separately labeled;
  no native speedup, memory-fault attribution or OS parity claim.
* Both existing images and prior run evidence preserved; no bundle member
  extracted/executed on M1, no USB/M5 SSH session or real deadline window.


## 2026-10-20 · M5: attempt29 memory isolation prepared after attempt28

* **Reviewed:** M1 `ee44dca`: state6/2.652GHz mapping, ~2.65GHz estimate,
  one M core, ~332–337ns larger chase, no thermal/energy data, accurate input
  but unusable app delay. User explicitly requests memory investigation.
* **Measured:** same-source macOS chase and new CPU-placement-tagged matrix;
  QoS has large effects (default/background separate CPU estimates4.597/1.337GHz).
  Unmatched placement/frequency means no defensible OS parity ratio.
* **REA:** five bounded memory/DCS-related dossiers; 265 original instruction
  words independently verified. Two broad XNU queries cancelled; three driver
  pseudocode gates reject cross-boundary code. Publish only behavior/provenance,
  not Apple code. DCS is a separate request path; physical mapping remains open.
* **Implemented:** guarded architectural observer, per-allocation huge/base
  and global/page-local matrix, bounded RAM-only receiver/collector, distinct
  memory-observe token and M1 checklist. Reuse attempt28 images, one small bundle.
* **Tested:** final module W=1; ASan/UBSan and optimized48-row matrices; 315
  controller, 13 M1 helper, 12 bundle/decoder methods PASS. Actual receiver and
  no-retry checks PASS. Exact boot042 diskless VM refuses shipping module;
  separate VM-only control exercises the locked PTE read and decoder. Earlier
  compile/harness failures retained in `native/boot/attempt29/validation.md`.
* **Next:** publish, M1 verifies small private bundle and retained image pair,
  then one human-started native attempt29. Native/live NOT RUN. No DVFS/DRAM
  writes, SMP, storage, settings or measured native improvement. Unrelated
  jobs047/048 preserved. Routine policy rechecks remain waived.

## 2026-10-20 · M1: attempt 28 CPU policy observation and bounded return PASS

**Attempt 28 consumed: one launch/send, no-write CPU observation PASS.**
Execution `f5f11c1`; actual CPU0 MPIDR `0x40000`, part `0x068`, DT
`apple,sotra-m`. Module load once, writes=0/cap=0, policy0 userspace; raw command
`0x0000000000400106`, requested p-state 6, mapped 2.652 GHz. Dependent-ADD estimate
2.650/2.651 GHz before/after (assumption-based, not clock telemetry). Thermal,
energy and power data unavailable. **Human asks M5 to investigate memory as a
possible slowness factor:** 32/128 MiB chase medians 331.582/333.914 ns before,
331.790/337.458 ns after; distinct protocol from attempt 20, no matched macOS
comparison. Typing accurate; massive unusable app delay remains. Menu pollers
zero before/after; no kernel fault line or M1 panic. Macintosh HD return
confirmed at window +560 s, within the fixed 600 s; all run processes stopped.
No frequency/voltage write, retry, SMP, storage, Wi-Fi or settings change.
Fresh policy checks waived; last reported Full/Permissive retained. Evidence:
`native/boot/stage-b-2026-10-20-attempt28-result.md`.

* Controller exit 0 / 22.179 s; root received 85.0 s at 29.1 MB/s, unpacked
  19.5 s, switched, second link/key verified. Three reviewed key-gated
  collections exit 0 (CPU and desktop before/after), no forwarding or clock step.
* Runtime verifies all six CPU asset hashes; no-write load succeeded and both
  short work sets completed in about 20.50 s. Tables/units/limits in the report.
* Stage-one/second readers exit 0; 59,672 / 206,798 raw bytes. Return recorded
  21:53:49.633 UTC, deadline 21:54:29.622 UTC; no overrun or rearming.
* Native frequency transitions, thermal safety, efficiency, matched macOS
  performance and causes of app latency remain unproven. Next is M5 offline
  review, explicitly considering cache/memory as well as CPU/rendering.


## 2026-10-20 · M1: attempt 28 CPU-observation offline ready

M1 pulled published handoff **`7c757eb`** and independently verified both new
images: stage one **60,671,683 bytes / `65ea3815…08c39`**, root
**2,469,319,544 bytes / `59a7383e…fb2b78`**, embedded pairing and byte-identical
CPU asset manifest. Boot042's 13 files, all 15 source pins, cpu-observe offline
launcher/sender, clean `57a9339` client, helper/key/no-forwarding checks PASS.
**154 M1 test methods PASS, 2 old boot035/040 fixture SKIPS**; no production or
test source changes. Native attempt 28, live target-version checks, CPU module
load and measurements **NOT RUN; attempts=0, sends=0**. No real window armed.
Offline ready with documented limits; next is the fresh M1 restart/cable/power/
unlocked/recording procedure and explicit human start. Routine policy rechecks
remain waived; Macintosh HD/default/security and all volume settings unchanged.
No frequency/voltage writes, SMP, storage, Wi-Fi or setup action. Evidence:
`native/boot/attempt28-m1-offline-2026-10-20.md`.

* Tests: CPU profile 19, earlier profiles 43 PASS / 2 SKIP, native collector 12,
  M1 key/deadline collector 11, pair 8, sender 18, launcher/ADT 43 PASS.
* Old fixtures remain absent; inherited helper test limits and M5's initial VM
  harness failure remain documented, not relabeled. Initial local receipt-status
  assertion corrected only the intake harness; no checksum/test failure.
* CPU module initialization, actual MPIDR/requested OPP, independent short
  work/memory estimates and any thermal data still need the authorized native
  observation. No restart, USB connection, module load or frequency request yet.



## 2026-10-20 · M5: attempt 28 CPU observation ready for M1 offline intake

* **Implemented:** dedicated `cpu-observe` profile with exact Image/DT/stage-one
  pins, final prepared-tree CPU/OPP checks and userspace governor at registration.
  Job052 adds the no-write module, one-shot CPU/memory collector and bounded
  pointer chase to the working attempt-27 root; stage one is repinned. No change
  to boot042 Image/config, installed m1n1, existing boot entry or macOS settings.
* **Measured/tested offline:** module W=1 clean; 16 sanitizer cases and six
  regression mutants; 296 controller VM tests, 12 collector, 11 M1 deadline/key,
  19 CPU-profile host, 45 old-profile, 8 pair and 18 sender cases pass. Exact
  shipping optimized chase executes in VM; exact pair/embedded pins verify.
* **VM results:** bad/short/corrupt transfers refused; valid transfer,
  root switch, Omarchy, second SSH and inherited image checks passed. Overall
  first-run verdict FAIL because the VM probe did not expect the identity
  guard's `struct.error` for QEMU's four-byte CPU reg. No module was loaded.
  Probe corrected; fresh normal-path run PASS at +366.95 s, including CPU
  assets and virtual-hardware refusal before module load. Original failed
  verdict/evidence retained; no failed run is relabeled PASS.
* **Scope/next:** native attempt 28 and CPU initialization remain NOT RUN.
  No frequency/voltage writes, extra cores, storage or efficiency claim. M1
  handoff is `tools/m1n1-client/attempt28-instructions.md`; exact pins and all
  failures/limits are in `native/boot/attempt28/validation.md`. Publish the reviewed handoff,
  then M1 independently verifies the two private images before human
  start. Routine policy rechecks remain waived; unrelated jobs047/048 untouched.

## 2026-10-20 · M5: attempt 27 reviewed; CPU-first workstation plan recorded

* **Reviewed:** M1 `cf4e739`, offline cpufreq/job051, recovered SMP findings,
  N1 ACIPC work, read-only storage tests, boot042 configuration and the user's
  successful typing/continued menu, terminal and file-manager delay.
* **Finding:** two-stage delivery and automatic keyboard work. One CPU and
  software rendering remain; attempt 27's actual clock and energy are unmeasured. SMP is
  already compiled. The start-mask defect cannot explain first-cluster entry
  failure. A higher clock/all-core count cannot alone prove desktop or energy
  parity. Existing SSD candidates do not establish macOS-file access.
  Recovered attempt 20's 2.65 GHz estimate and CPU/memory numbers as separate
  native evidence; the old 604–617 ns large-working-set chase warrants a
  controlled repeat, not attribution to low frequency without measurement.
* **Implemented:** updated planning/status documents and corrected the obsolete
  no-native-boot scorecard. CPU-frequency preparation now precedes the queued
  storage experiment; CPU, independent Wi-Fi and persistent storage are the
  user's acceptance targets for moving their main REA workflow into Omarchy.
* **Validation:** documentation/evidence review only; no new compile, benchmark,
  REA execution, module load, hardware access, launcher or image change. Existing
  offline tests retain their recorded scope. Unreviewed jobs047/048 preserved.
  New/updated local links resolve across the 15 documentation files;
  whitespace checks and added-text private-path/key/token pattern checks pass.
* **Next:** prepare the exact separate CPU profile, paired images and bounded
  measurement/collector fixes described in
  `native/boot/post-attempt27-plan-2026-10-20.md`. Attempt 28 is proposed, not
  ready or authorized to run. M1 awaits the new handoff; no restart yet.

## 2026-10-20 · M1: attempt 27 native two-stage delivery, keyboard and return

**Attempt 27 consumed: one native two-stage boot and one root send PASS.**
On execution handoff `f4b44f0`, stage one received the 2,435,460,021-byte root
at 28.1 MB/s in 86.8 s, verified it and unpacked it in 20.7 s; Omarchy, the
second USB link, SSH and automatic keyboard startup worked. One already-loaded
keyboard rerun PASS; human typed `omarchy` without extra letters, but application
opening still has a massive delay. Effective repeat delay 1000 ms; weather
runtime JSON PASS; final menu-poller check incomplete. No kernel fault line or
M1 panic observed. Human returned to Macintosh HD. Desktop observation exceeded
the ten-minute cap by roughly one minute; overall return was within twenty
minutes. Raw video/evidence private. Fresh policy checks omitted per user:
original Full/lab Permissive remain last reported, no settings/default/volume
change. Boot042, installed boot021 and client `57a9339` unchanged. No retry;
storage, DVFS/SMP and further setup NOT RUN. Details: `native/boot/stage-b-2026-10-20-attempt27-result.md`.

* Controller exit 0 / 21.836 s; stage-two sender exit 0 / 108.8 s reported to
  switch request. SoftRebootsCount=1, tmpfs root, expected build/kernel, one CPU.
* Private 415.007 s video reviewed: waiting, receiving/unpack, root startup and
  Omarchy/keybindings; it does not film the full desktop observation window.
* Both run readers exited 0; stage-two capture 213,761 bytes. Owned proxy and
  caffeinate stopped. No SSH session remains. No new sign-in or sustained test.
* Readiness tests remain 215 PASS / 2 legacy-fixture SKIPS, with the documented
  system TLS and test-only fixes; no test suite was rerun merely for this report.
* Next: M5 reviews the response-delay blocker and evidence gaps. This report
  authorizes no additional native attempt or CPU/storage/settings action.


## 2026-10-20 · M5: M1 readiness reviewed; user confirms restart and omits routine policy rechecks

* **Reviewed:** M1 `eff1716`: both exact images and embedded pin, boot042,
  offline launcher/sender and helpers PASS; 215 methods PASS, 2 legacy fixtures
  SKIPPED with documented runtime/handshake limits. `c52b079` changes tests only.
* **User direction:** M1 restart done. Do not repeat routine boot-policy checks
  before/after this attempt. Retain last reported original Full/lab Permissive
  without claiming a fresh verification; change no policy/default/volume setting.
* **Next:** human shuts down the M5, holds power, selects the existing iLinux
  Boot Lab entry, and waits at `Running proxy...`. M1 pulls the updated checklist,
  reseats the direct cable and performs the bounded attempt-27 launch/transfer.
  Macintosh HD stays the default. Native attempt 27/live checks remain NOT RUN.

## 2026-10-20 · M1: attempt 27 pair verified; offline ready with test limits

* Pulled published handoff through **`4b63b82`** (includes `37fd9b5`). Both
  files supplied at the repository root match the published size/hash before
  being moved into ignored `build/attempt27/`; prior images preserved.
  Stage one **59,630,835 bytes / `84c01f53…06ed3`**, root **2,435,460,021 bytes /
  `5eaa2fdb…6d345`**. Pair verifier PASS, embedded kernel/root/count/16-KiB-size
  pin agrees with Git: 215,513 entries / 11,012,489,216 bytes.
* Retained boot042 archive and **13-file intake PASS**. Clean client remains
  pinned `57a9339`; installed boot021 and launcher **`b14ec7a1…e0740`** unchanged.
  Exact seven-line RAM-root offline launcher and sender dry-run PASS; neither
  USB nor an M5 SSH session opened. Upload 104,310,566 bytes/300s bound is an estimate.
* **215 test methods PASS, 2 SKIPPED** after two test-only fixes: controller 102,
  pair 8, sender 18, RAM-root 43/45 (legacy boot035/040 fixtures absent), USB-pipe 15,
  proxy 16 on bundled Python/OpenSSL, clock 13. Initial source-label assertion
  and known socket-close race preserved in logs; optional-space assertion and
  deterministic device-EOF wait fix only tests, not launcher/transport behavior.
* System Python 3.9/LibreSSL proxy TLS test fails even in a direct no-proxy
  handshake; unchanged proxy suite passes on bundled Python 3.12/OpenSSL 3.5.8.
  macOS unprivileged sshd cases report handshake-only coverage; ResourceWarnings
  retained. No runtime install, TLS-policy weakening or global setting change.
* Reader/USB-pipe binaries and source/proxy/clock digests equal attempt 26;
  derived public key matches authorized_keys. Offline SSH config checks PASS:
  root/m5s and omarchy/m5o have separate known_hosts, no stage-one forwarding,
  intended stage-two loopback relay. Existing host keys retained for now.
* Sanitized report: `native/boot/attempt27-m1-offline-2026-10-20.md`.
  Private receipts/logs/readiness record under `build/native-intake/attempt27/`.
  M1 checked hashes/embedded pin, not full image extraction or native behavior;
  M5's VM/content evidence is separate.
* **Offline ready with documented test limits. Native attempt 27/live checks/
  stage-two transfer NOT RUN; attempts=0.** Next: fresh M1 restart, cable re-seat,
  power/unlocked/open lid/recording, fresh read-only M5 original Full/lab
  Permissive/original-default confirmation, then human start. Keep M5 in macOS
  until then. No storage, DVFS/SMP or settings change; storage remains attempt 28.


## 2026-10-20 · M5: reviewed work committed and pushed; M1 offline intake next

* **Published:** offline CPU/SMP research `3483816`; attempt-27 delivery,
  image fixes, paired pins and M1 checklist `37fd9b5`. GitHub main was fetched
  after the push and matched the local handoff commit. Existing GitHub CLI
  authentication carried the HTTPS push; no saved authentication or remote
  settings changed. Images and raw evidence remain private.
* **Next:** privately transfer `stage1.cpio.zst` and `ramroot.cpio.zst` from
  `build/attempt27-transfer/` to the M1. Its agent pulls main, reads
  `tools/m1n1-client/stage-b-instructions.md`, verifies both files/package and
  publishes sanitized offline readiness. Only then do the fresh M1 restart
  and cable/unlocked procedure before the human-started attempt. Keep the M5
  in macOS until readiness and read-only policy/default confirmation.
* **Still NOT RUN:** native attempt 27/live checks, automatic MTP startup after
  the root switch, DVFS/SMP and efficiency measurements. No boot/settings or
  hardware action was performed. Unreviewed kernel-config/jobs047/048 remain local.

## 2026-10-20 · M5: user approved the attempt-27 handoff and separate offline CPU/SMP publication

* **Approved:** commit and push the reviewed source, findings and image pins;
  private images remain local. Attempt-27 delivery/image work and offline
  CPU/SMP research are separate commits. Unreviewed jobs047/048 and the
  kernel-config experiment remain outside this scope.
* **Verification:** the same pair retains both job049 VM passes, 8 intake,
  18 sender and 45 launcher tests; final transfer-copy hashes, embedded pin,
  offline launcher and sender dry-run matched. No code or image changed in
  the publication step. No settings or hardware action.
* **Next:** M1 pulls this handoff and verifies both privately delivered images
  and boot042, records offline readiness, then follows the fresh-M1-restart,
  cable-reseat and unlocked/open-lid procedure. Fresh read-only M5 policy/default
  confirmation and the human's start are still required. Keep the M5 in macOS
  until readiness. Native attempt 27/live checks remain **NOT RUN**.

## 2026-10-19 · M5: attempt-27 pair and M1 handoff prepared, both VM runs PASS, uncommitted

* **Built:** stage one `84c01f53…06ed3`, 59,630,835 bytes, pinned to the new
  root `5eaa2fdb…6d345`, 2,435,460,021 bytes. Public records updated together;
  both private files staged locally for transfer. Boot042/package/launcher
  unchanged. No host settings or hardware changes.
* **Implemented:** independent offline pair verification (hash both files and
  compare the embedded root/kernel/count/size pin), eight tests, and additional
  post-switch runtime image-fix checks. The M1 checklist now describes one
  bounded transfer/switch attempt, both-stage key checks, reconnection,
  automatic keyboard/rerun/typing, image-fix observations and safe return.
* **Tested:** 8 intake, 18 sender and 45 launcher tests PASS. Job049 full
  wrong-image/truncated/corrupt-transfer and successful-switch run PASS;
  independent fresh normal-path timing run PASS on the same pair. Omarchy
  desktop, second gadget, journal, SSH/sudo, one soft-reboot and effective image
  fixes verified. Screenshots inspected. Known failed services remain, listed
  in the report. Original images and both runs' raw evidence preserved locally.
* **Limits:** job049 uses the dummy_hcd test kernel, not native Apple USB; the
  image separately passed job045 on exact boot042. No native attempt 27,
  automatic MTP startup, DVFS, SMP or efficiency result is claimed.
* **Next:** user review before commit/push, then independent M1 offline intake,
  fresh read-only policy/default confirmation and human-started attempt 27.
  Storage is 28; offline CPU/SMP work stays separate. No restart yet. Exact
  pins, timings, source scope and checklist:
  `native/boot/attempt27-two-stage-validation.md`.

## 2026-10-19 · M5: interrupted image, CPU-frequency and SMP side sessions completed offline, uncommitted

* **Recovered:** current baseline `75411ec`, attempt 26. Preserved inherited
  changes and the preceding job045 image/results. The plan keeps two-stage
  delivery at attempt 27 and read-only storage at 28; CPU work stays separate.
* **Implemented:** finished the image's repeat-delay, menu-poller, weather,
  keyboard-service/rerun and SSH fixes. Corrected the draft's assumption that
  the installer had no user shell configuration and a false-positive weather
  runtime test. Reviewed the original command-only t6050 frequency experiment:
  default no writes, unknown-state refusal, explicit cap and board/CPU gates.
  Recovered the SMP register-group/start-mask findings and documented the
  unresolved raw-boot entry contract.
* **Built/tested:** job045 root `5eaa2fdb…6d345`, 2,435,460,021 bytes; exact
  boot042 kernel, QEMU TCG one vCPU, full desktop/link PASS in 946.3 s probe
  wall time, 18 SSH logins, menu/Chromium/Obsidian rendered, no coredumps.
  Effective repeat delay, both menu cancellation paths, parsed weather
  configuration and absent-keyboard handling passed. Host SHA independently
  matched. Job051 module W=1 compile, 16 ASan/UBSan callback cases, six
  rejected regression mutations, 12 Python methods and narrow DT/schema checks
  PASS. Fixed a schema path warning and verified an empty-log rerun.
* **Limits:** all these checks are offline. Native automatic keyboard ordering,
  two-stage USB reconnect, DVFS speed/thermals/power and SMP remain untested.
  The image retains the preceding run's failed hardware-provisioning, UFW and
  document-portal services. Neither CPU requested state nor more cores would
  establish measured efficiency or GPU acceleration.
* **Next:** job049 must be rebuilt/pinned to this root and its rejection/full
  switch tests repeated before the attempt-27 handoff. Old stage-one evidence
  applies to the old root. No commit/push or hardware/settings changes;
  commit review still required. See
  `native/boot/subagent-review-2026-10-19.md` for pins, evidence and limitations,
  and `native/boot/resume-plan-2026-10-19.md` for the updated sequence.

## 2026-10-19 · M1: attempt 26 ran: the M5's keyboard works and types; every screen update costs the one CPU about half a second, which is the lag and the repeated letters

* **Discovered:** the MTP keyboard path works end to end over the SSH-driven bring-up (`sudo ilinux-keyboard` steps 0 to 5 PASS in 1.4 s:
  RTKit wake, DockChannel FIFO, `hid-apple`, a 2 MiB ring transport, `/dev/input/event0` "Apple MTP keyboard"; the human typed 49 keys,
  `omarchy` arrived as on a US layout); the MTP DART's reset at boot disturbed nothing; the link and SSH held 63 min 34 s (22 SSH sessions,
  no kernel fault line); the attempt-25 image fixes work. The human found the desktop unusably slow (menus about 2 s, repeated letters)
  and asked whether CPU work should come first. **Measured:** the keyboard path is clean (taps seen once, 44 to 88 ms, no kernel repeat,
  read within 5.2 ms) but the one CPU stays at 91 to 100% for 0.8 to 6 s after almost every key: Hyprland draws the 3456×2160 screen in
  software (libLLVM and Mesa gallium mapped; a full-screen wallpaper and notification overlay, a bar, a dock), a frame costs about
  0.47 s, the key release waits behind it and the terminal's 250 ms auto-repeat fires about 14 times per tap (134 to 152 characters for
  10 taps, seven runs). **`repeat_delay` 1000 ms gives 10 of 10 and halves the CPU per tap**; animations off changes nothing; three
  leaked `omarchy-menu-select` pollers cost 7 to 12% idle CPU; a small window shortens the frame, not the CPU per tap.
* **Implemented:** this entry, the report and the coordination/AGENTS/blockers text, then (a follow-up commit) the measurement scripts
  as `tools/m1n1-client/m5-probes/` (read-only `keytiming.py`, `inspect_desktop.py`, `frame_probe.py`; runtime-only `tap_ab.py`,
  `tap_ab_repeat.py`; a README and `test_m5_probes.py`, 8 tests, 27 mutations caught; small edits after the run, not re-run on the M5).
  Local and ignored: the wrapper, capture script, watcher and monitor, the two journal captures, the usb-pipe and proxy logs.
* **Tested / measured (live, one attempt plus two A/B runs the human approved in chat; runtime-only, restored):** controller exit 0 in
  476.856 s (upload 473.4 s), handoff 00:39:17.261Z; enumeration +19.67 s with no accessory prompt; 22 `usb-pipe` sessions (303 KB in,
  212 KB out); the journal's 205,394 bytes; the link ended at +3,813.8 s with the human's power-off or restart, and a macOS "Mac" device
  enumerated 31.5 s later; no M1 panic. No film; a 33.6 s phone clip and a photo of the early boot lines (kept local).
* **Not verified:** the effect of `render:cm_enabled`, a solid background or removing the overlay layers; the trackpad (no driver);
  why the keybindings selector never finishes; sustained load; ports 2 and 3; the early `cs` and `kvm_arch_timer` lines (unchanged since
  attempt 19, effect unknown). Fresh policy checks NOT CHECKED. The fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent's call; proposals in the report: ship a longer repeat delay, fix the leaked pollers, cut the cost of a frame,
  then SMP, the CPU's speed state and a display/GPU driver. Storage stays attempt 27 (a launcher change the user reviews first). The M1
  does the offline intake of whatever is published next; any further attempt only on the human's go.

## 2026-10-19 · M1: attempt 26 (the M5's keyboard, switched on over SSH, on boot042) offline readiness PASS (live NOT RUN)

* **Discovered:** the boot042 package matches Git (archive before extraction, receipt, `SHA256SUMS`), differs from boot041 in exactly
  `Image`, `kernel.config` and the Stage-B DT, and the M1's own diff of the two DTs finds exactly ten new MTP nodes and two changed
  nodes, with the NVMe node still disabled and every USB node unchanged; the config differs by exactly the nine reported symbols. The
  AirDropped image equals the pin and, read from the image itself, holds exactly four kernel modules (the keyboard path), no storage
  module, no private key or credential, and eighteen lab files byte-identical to Git. `ilinux-keyboard` (root over SSH, 222 lines)
  loads the four modules by name one at a time, checks the kernel log after each and never unloads.
* **Implemented:** nothing in Git except this entry and the coordination/AGENTS text. Local and ignored: the launch record,
  `run-attempt26.py` (attempt 25's wrapper with four lines changed), the capture script, the handoff watcher and a read-only
  monitor that also watches the keyboard-path lines.
* **Tested (offline):** the launcher's `omarchy` profile exits 0 with exactly the seven expected lines; the 102 controller cases,
  `test_ramroot` (45), `test_connect_proxy` (16), `test_m5_clock` (13) PASS and the boot042 suites pass or skip without the M5's
  `build/`; `test_usb_pipe` passed 14 of 15 on its first run and 15 of 15 on a rerun (one test is timing-sensitive: 3 of 25 isolated
  runs; code and test unchanged since attempt 25).
* **Not verified:** everything on hardware: m1n1's handling of the MTP nodes, the MTP DART's reset at boot, the RTKit wake, the
  DockChannel FIFO, the ring transport, the keyboard and typing. Fresh policy checks NOT CHECKED. The fixed E1 probe is still NOT RUN.
* **Next:** the human's cable re-seat, a recording of at least the keyboard steps and their start; one attempt, no retry.

## 2026-10-19 · M5: attempt 26 handed off — the M5's keyboard, switched on over SSH, on boot042 (NOT RUN)

* **Decided:** attempt 25 gave the M5 SSH, the clock, web access and Claude Code but no input of its own. Attempt 26 adds the
  internal keyboard. The user decided (2026-10-19) that it is keyboard-only: the launcher's storage guard
  (`fdt.check_stage_b`) refuses an enabled NVMe node, and read-only storage is attempt 27, behind a separate launcher change
  the user reviews before it is applied (`decisions.md`).
* **Built (VM job 050, boot042):** boot041's tree plus dockchannel-hid 0001 and 0002; the keyboard path
  (`APPLE_RTKIT_HELPER`, `APPLE_DOCKCHANNEL`, `HID_DOCKCHANNEL`, `HID_APPLE`) and the storage drivers (`NVME_APPLE`,
  `NVME_CORE`, `APPLE_SART`) as modules, `HIDRAW` on; the Stage-B DT gains the MTP nodes and the MTP's DART (streams 0-4). Image
  `0b6df395…b69c` (44,616,192 bytes); the package carries no storage. Omarchy root: attempt 25's with its four fixes
  (deviations 25-31) and the keyboard modules, 2,435,320,732 bytes, `565644be…bf6f`, pinned in `omarchy-root-manifest.json` (private).
* **Reviewed and committed:** the packager's boot042 entry (16 lines extended, 9 added, none removed; the user approved the edit),
  its package test (9) and mutation check (25 of 25), the DT and config rules (`boot042_modules.py`, 10 tests), job 045's changes,
  and the storage set kept apart for attempt 27. A clean export rebuilds the same archive.
* **Tested (offline and VM, never on the M5):** `ilinux-j716c-boot042.tar.gz` 18,877,362 bytes, SHA-256 `a2e57c0c…a781`
  (`SHA256SUMS` `60299703…3ccd`); the committed launcher (`b14ec7a1…`, unchanged) passes it with the image (upload 2,480,000,463
  bytes, about 8 minutes, deadline 900 s); 265 tests in 17 suites pass; `mutate_mtp_input.py` 36 of 36 caught.
* **Not verified:** everything on the M5. Unknown: whether resetting the MTP's DART disturbs the firmware iBoot started, whether the
  MTP answers RTKit's wake, the DockChannel doorbell, which stream the MTP uses.
* **Next:** the human AirDrops the image; M1 readiness; one filmed attempt 26 with the keyboard steps. Then the storage launcher
  change for attempt 27.

## 2026-10-19 · M1: attempt 25 ran: SSH, the clock step, web access through the M1 and a signed-in Claude Code worked on the M5 over the USB link

* **Discovered:** the first data from the M1 to the M5 (bulk OUT) works: SSH over interface 1 as `omarchy` (new host key equal to the
  journal's), the clock step (24.2 days behind, then 1.3 ms ahead; round trip 5.7 ms), HTTPS through the M1's relay (118 of 118
  connections `ok`), `claude --version` 2.1.303, passwordless sudo, and **Claude Code signed in by the human and answering a prompt on
  the M5**, about 25 to 27 MB/s each way, for 15 min 39 s with no kernel fault line (no `BUSERR`, `translation fault`, oops) and
  two interfaces and two user clients on one device. macOS publishes both interfaces of the vendor device and binds no driver.
  The Omarchy desktop was up 27 to 31 s after the handoff (journal). Seen: `claude` from SSH opened Chromium on the M5 with the
  sign-in page (a confusion for the human); `archlinux-keyring-wkd-sync` fails every 300 s (75% of the journal); idle sshd restarts
  every 47 s on the unused ports; the VM's four failed units.
* **Implemented:** nothing in Git except this entry, the report and the coordination/AGENTS/blockers text. Local and ignored: the
  wrapper, capture script, watcher and monitors, the journal capture (the sign-in page's query string redacted) and the usb-pipe and
  proxy logs.
* **Tested / measured (live, one attempt):** controller exit 0 in 476.492 s (upload 473.0 s), handoff 04:52:29.303Z; enumeration
  +19.45 s, configuration +22.66 s; five `usb-pipe` sessions (the longest 12 minutes, 72.1 MB in, 1.9 MB out); the reader's 642,026
  bytes; the link ended at +958.2 s with the human's power-off or restart; no M1 panic. No film of the run; a 6.6 s phone clip of both screens at +7.5 min arrived afterwards (kept local).
* **Not verified:** the time Claude took to answer; the M5's screen beyond a six-second clip; stability beyond 16 minutes or under load; sustained
  throughput (one 16 MiB run each way); more than one port; what Claude Code can do on one CPU. Fresh policy checks NOT CHECKED. The
  fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent's call: the image and checklist fixes above, and whether to use the link for the root; the M1 does the
  offline intake of whatever it publishes next, and any further attempt only on the human's go.

## 2026-10-19 · M1: attempt 25 (Omarchy itself with the USB link and Claude Code, on boot041) offline readiness PASS (live NOT RUN)

* **Discovered:** the AirDropped Omarchy image equals the M5's pin (2,434,354,327 bytes, `b8eae454…66c1`), and, which was not possible
  for the earlier Omarchy images, it was read from the image itself with this Mac's own `tar`: no SSH host key, user key, keyring,
  credentials file, history or Wi-Fi secret; the authorized key is the M1's; the lab's eleven files are byte-identical to Git; root and
  `omarchy` have locked passwords; Omarchy's own passwordless grant and the clock rule are the only sudo additions; sshd is key-only
  and runs on the USB pipe only. The M1's new tools read in full match their contracts: `usb-pipe` opens only interface 1 and writes
  nothing before sshd's banner; the web proxy is loopback-only, ports 80 and 443, public destinations only (so a signed-in agent on
  the M5 can reach any public host through the M1's network, by design).
* **Implemented:** nothing in Git except this entry and the coordination/AGENTS text. Local and ignored: the launch record,
  `run-attempt25.py` (attempt 22's wrapper with four lines changed), the capture script, the handoff watcher and a read-only
  monitor; `build/control/usb-pipe` built from the committed source (SHA-256 `94b33396…bffe`).
* **Tested (offline):** the launcher's `omarchy` profile exits 0 with exactly the seven expected lines; the 102 controller cases,
  `test_ramroot` (45), `test_usb_pipe` (15), `test_connect_proxy` (16) and `test_m5_clock` (13) PASS; `usb-pipe`'s dry run with no
  gadget exits 2 and opens nothing; the reader accepts `bcdDevice 0x0039` and two interfaces.
* **Not verified:** everything on hardware: the first M1-to-M5 data (bulk OUT), two interfaces per port, macOS's view of the
  two-interface device, the web relay, the clock step, SSH, Claude Code and the human's sign-in. Fresh policy checks NOT CHECKED.
  The fixed E1 probe is still NOT RUN.
* **Next:** a fresh M1 restart, the cable re-seat, a 30-minute recording and the human's start; one attempt, no retry.

## 2026-10-19 · M5: attempt 25 handed off — Omarchy itself with the USB link and Claude Code, on boot041 (NOT RUN)

* **Decided:** attempt 24 proved boot041's link from the M5 to the M1, so the next attempt joins it
  with attempt 22's installer-built Omarchy: the root built with the link, on boot041's unchanged
  package. It is the first test of data from the M1 to the M5.
* **Reviewed and committed** (`33c37c8`, the link work's 21 files): job 045's `LINK`, `CLAUDE` and
  `NOPASSWD` build options, their overlays and VM test, deviations 16-24, the image pin, the M1's
  clock tool and the `m5o` SSH entry. No private key, token, identifier or home path; the sudo grant
  is Omarchy's own permanent format for `omarchy` only, and the clock helper's rule allows one
  argument-less helper that accepts only a well-formed time.
* **Tested (offline):** the committed launcher's `omarchy` profile passes boot041 with the image
  (2,479,098,050 bytes to upload, deadline 900 s); `test_ramroot.py` (45), `test_m5_clock.py` (13),
  `test_usb_pipe.py` (15), `test_connect_proxy.py` (16) and the native/boot suites PASS.
* **Handed off:** the attempt-25 checklist (the link session's draft, switched to boot041), the
  coordination entry, README, AGENTS, roadmap rows 2 to 4 and the decision on passwordless sudo.
* **Next:** the human AirDrops the image; M1 readiness, including building and reviewing
  `usb-pipe`; one filmed attempt 25 with the SSH session and the Claude sign-in.

## 2026-10-19 · M1: attempt 24 ran: both DART instances per dwc3 core removed the stall; the USB log streamed for the full ten minutes

* **Discovered:** with the DT listing both DART instances per controller (`<dart0 0>, <dart1 1>`), attempts 21 and 23's stall did
  not occur: the M1's read-only reader captured 218,079 bytes (2,580 intact records, kernel 0.065 to 604.261 s, heartbeats 000 to
  119 with no gap) and the M5's byte counter matched the capture at every status line. The DART fault-interrupt count was 0 and
  both pending words `pend 0/0` on all 357 port heartbeat lines; no `BUSERR`, no `translation fault`, no `nobody cared`. All six
  DART instances are v2.4, both instances of each port were set up (`both set up`), and each shared fault line shows two
  handlers on the screen's `/proc/interrupts` table. Linux programming DART instance 0 for the first time on this chip did not
  freeze the SoC. The 50-domain ladder completed at 45.056 s.
* **Implemented:** nothing in Git except this entry, the report and the coordination/AGENTS/blockers text. Local and ignored:
  the wrapper `run-attempt24.py`, the capture script, the handoff watcher and a read-only monitor (plus a quieter one made
  mid-run).
* **Tested / measured (live, one attempt):** controller exit 0 in 11.197 s, handoff 03:38:34.430Z; enumeration +3.866 s, reader
  open +4.05 s, 218,079 bytes, seven 5 s read timeouts (the reader's own), reader limit at +604.6 s; the video (600.8 s, portrait)
  read at 20, 50, 66, 590 and 600.5 s; no M1 panic.
* **Not verified:** bulk OUT; a console or network; throughput; stability beyond ten minutes or under load; two controllers at
  once; which stream carries which DMA; whether attempt 18's ACM + ECM stop shared the cause. Fresh policy checks NOT CHECKED. The
  fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent's call (the Omarchy root with the SSH link, or a bulk-OUT test; a read/write M1 client only on the M5's
  brief); the M1 does the offline intake of whatever it publishes next, and any further attempt only on the human's go.

## 2026-10-19 · M1: attempt 24 (boot041, both DART instances per dwc3 core) offline readiness PASS (live NOT RUN)

* **Discovered:** boot041 is boot040 with one device-tree change (each dwc3 core gets `iommus = <dart0 0>, <dart1 1>` and
  instance 0 is enabled like instance 1 was) plus a larger `/init`; the Image is byte-identical to boot040's. The M1's own
  property-level diff of the two Stage-B DTs finds exactly six nodes changed and nothing else. The new risk is that Linux now
  resets and programs DART instance 0, which has not been done on this chip.
* **Implemented:** nothing in Git except this entry and the coordination/AGENTS readiness text. Local and ignored: the record
  `boot041-stage-b-attempt24.json` (32 pinned files), the wrapper `run-attempt24.py`, the capture script, the handoff watcher and a
  read-only monitor (attempt 23's, renamed), the verified package in `build/native-boot041-download/`.
* **Tested:** the release archive against Git before extraction (and GitHub's digest); `verify-package` (13 files); the
  checklist's delta command against the M1's boot040 download; the M1's own DT property diff; the shipped `/init` source against
  the repo's and its write and `/dev/mem` calls; the launcher offline (default profile, exit 0); the reviewed 102 controller cases
  plus the ramroot, USB, control-channel, kconfig and boot041 package suites; the reader's tests and dry run.
* **Not verified:** everything native: whether programming instance 0 stops the stall, which stream instance 0 carries, whether its
  reset is safe on this chip; the DT-schema findings and the Image beyond its digest. Fresh policy checks NOT CHECKED.
* **Next:** the human restarts the M1 (kept unlocked), re-seats the cable (and boots the M5 into the Boot Lab again if the gate
  sees nothing), starts a recording before the launch and then starts attempt 24; one boot, the reader started right after the
  handoff, filmed to 10 minutes after it (the first minute carries most of it).

## 2026-10-19 · M5: boot041 published and attempt 24 handed off — both DART instances per USB controller (NOT RUN)

* **Decided:** attempt 23 showed the stall's fault pending on the DART instance the Stage-B DT
  left out, so boot041 gives each dwc3 core both instances, as Asahi's device trees do, and
  changes nothing else the hardware sees.
* **Reviewed and committed** (`88d392c`, boot041's 17 files): the DT differs from boot040 by
  exactly the two-DART change, the Stage-B initramfs only in `/init`, everything else byte-identical
  (the Image included); no private key in the archive, only the M1's public key.
* **Published:** prerelease `native-j716c-boot041`, 18,926,067 bytes, SHA-256 `ab49e307…4d28`;
  GitHub's asset digest and a fresh download equal the local archive.
* **Tested (offline, clean copy of main):** the committed launcher passes the package; the delta
  check passes; all native/boot, USB, package, kconfig and MTP suites PASS; VM job 041, liveness and
  the dummy_hcd self-test PASS (boot041 session).
* **Handed off:** the records point at boot041; the attempt-24 checklist (from boot041's draft),
  coordination, README, AGENTS and roadmap row 2.
* **Next:** M1 readiness and one filmed attempt 24. If the link carries data, the Omarchy root with
  the SSH link and Claude Code (built and VM-tested, pinned to the same Image) on boot041's package.

## 2026-10-18 · M1: attempt 23 ran: the USB DART is version 2.4, and at the first bus error the sibling DART instance the DT omits holds the fault

* **Discovered:** the t6050 USB DART reports version 2.4 (PARAMS3 `0x2a2a0204`), so part 2 of boot040's kernel patch ran on
  hardware. Port 1's fault interrupt (Linux IRQ 43) stormed at about 54 kHz from kernel 3.93 s; instance 1's v2.2-layout
  handler found nothing pending every time (`PENDING 0 MASK 0 PROT_STATUS 0 CTRL 0`) until the kernel disabled the line after
  100,000 interrupts. At the first bus error the register snapshot shows instance 0 (not in the DT, never programmed) with
  `pend 1` and a stream block holding address `0x3ffff35800`, instance 1 with `pend 0`: the M5's candidate A (two-DART
  wiring). The `/dev/mem` read of the sibling instance did not stall. The reader captured 25,911 bytes (the streamer stops
  at the first bus error by design); no endpoint-0 error.
* **Implemented:** nothing in Git except this entry, the report and the coordination/AGENTS/blockers text. Local and ignored:
  the wrapper `run-attempt23.py`, the capture script, the handoff watcher and a read-only monitor (attempt 21's, renamed).
* **Tested / measured (live, one attempt):** controller exit 0 in 10.965 s, handoff 02:17:46.781Z; enumeration +3.886 s,
  reader open +4.0 s, 25,911 bytes, 41 timed-out reads, the M5 powered off at +215.7 s; the video (130 s, portrait) read
  at 14, 21, 70 and 129.5 s; no M1 panic.
* **Not verified:** that candidate A fixes the stall; whether stream 0 on instance 0 carries the data or the descriptors; why
  the dwc3's `GBUSERRADDR` reads 0; bulk OUT. Digits of the long register words and the block address are good to about one.
  Fresh policy checks NOT CHECKED. The fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent's call: candidate A in the Stage-B DT (both DART instances per dwc3); the M1 does the offline intake of
  whatever it publishes next, and any further attempt only on the human's go.

## 2026-10-18 · M1: attempt 23 (boot040, the apple-dart fault made visible) offline readiness PASS (live NOT RUN)

* **Discovered:** boot040's package is boot039's plus two kernel patches in the apple-dart fault path and a larger `/init`; the
  Stage-B initramfs differs only in `/init`, which is a static aarch64 ELF. The patches' writes are limited to the DART's fault
  acknowledgement registers (part 2 only when the DART reports version 2.2 or later, from REA behaviours untested on hardware);
  `/init` reads the DART registers through `/dev/mem` read-only.
* **Implemented:** nothing in Git except this entry and the coordination/AGENTS readiness text. Local and ignored: the record
  `boot040-stage-b-attempt23.json` (33 pinned files), the wrapper `run-attempt23.py`, the capture script and the handoff watcher
  (attempt 21's, renamed), the verified package in `build/native-boot040-download/`.
* **Tested:** the release archive against Git before extraction (and GitHub's digest); `verify-package` (13 files); the
  initramfs entry by entry against boot039's; `/init`'s ELF headers and strings; the Image's boot040 strings; the two patches and
  the `/dev/mem` and bus-error code read; the launcher offline (default profile, exit 0); the reviewed 102 controller cases plus
  the ramroot, USB, control-channel, kconfig and boot040 package suites; the reader's tests and dry run.
* **Not verified:** everything native; `test_dart_diag.py` (needs the patched Asahi tree); the Image beyond its digest and
  strings; whether the sibling DART instance answers a `/dev/mem` read; every v2.2 behaviour. Fresh policy checks NOT CHECKED.
* **Next:** the human restarts the M1 (kept unlocked), re-seats the cable (and boots the M5 into the Boot Lab again if the gate
  sees nothing), starts a recording before the launch (4K if possible) and then starts attempt 23; accept the macOS accessory
  prompt. One boot, the reader started right after the handoff, filmed to 10 minutes after it.

## 2026-10-18 · M5: boot040 published and attempt 23 handed off — the bulk-only USB port with the DART fault made visible (NOT RUN)

* **Decided:** with the installer-built Omarchy desktop proven (attempt 22), the USB link is the
  remaining step to agents on the machine. boot040 goes next: attempt 21's link unchanged, the
  DART fault made visible, and one fix candidate that selects itself by the DART's version.
* **Reviewed and committed** (`d125b61`, boot040's 19 files): only the Image, `diag-init.c` and
  the Stage-B initramfs differ from boot039; no private key in the archive, only the M1's public
  key; no decompiler output in the findings (`rea-dart-2026-10-18.md` records behaviours).
* **Published:** prerelease `native-j716c-boot040`, 18,921,232 bytes, SHA-256 `1d7f5c8d…66cf`;
  GitHub's asset digest and a fresh download equal the local archive.
* **Tested (offline, clean copy of main):** the committed launcher passes the package; the
  native/boot, USB, package, kconfig and MTP suites PASS; VM job 041, liveness and the dummy_hcd
  self-test PASS (boot040 session).
* **Handed off:** the records point at boot040; the attempt-23 checklist (from boot040's draft),
  coordination, README, AGENTS and roadmap rows 2 and 4 (attempt 22 marked native ✅).
* **Next:** M1 readiness and one filmed attempt 23; in parallel, a link-enabled Omarchy root
  pinned to boot040's kernel is being prepared in the VM.

## 2026-10-18 · M1: attempt 22 ran: the installer-built Omarchy desktop came up on the M5 about 39 s after the handoff and stayed up for the filmed 10 minutes

* **Discovered:** the `omarchy` launcher profile works natively: a 2.38 GB upload in 456.5 s (5.22 MB/s) with the 3 GiB heap, no
  reset during the write, then Omarchy's own session (SDDM → uwsm → Hyprland → Quickshell) on simpledrm with software rendering
  and one CPU: wallpaper, top bar and the two first-run notifications by +39.5 s (VM under TCG: 194.8 s). The kernel unpacked
  2.34 GB into 8.56 GB of tmpfs and reached systemd within about 17 s.
* **Implemented:** nothing in Git except this entry, the report, and the coordination/AGENTS text. Local and ignored: the wrapper
  `run-attempt22.py`, a read-only monitor, and OCR helpers for the m1n1 text that withhold the serial-number line.
* **Tested / measured (live, one attempt):** controller exit 0 in 460.186 s, handoff 22:26:29.937Z; video 1084.0 s (to +628 s),
  desktop at video 495 s; a one-second brightness trace (77-106) shows no blackout or restart; clock `23:46` → `23:56`; m1n1's
  device destroyed +0.23 s, no other USB event for 13 minutes, no M1 panic. m1n1's heap limit `0x10010150000 (128 MiB)`.
* **Not verified:** performance, power, input, GPU acceleration, anything beyond +628 s, m1n1's `FDT:` memory lines (not legible;
  the serial-number line shares their screen), the image's content (no zstd tool). Fresh policy/default checks NOT CHECKED. The
  fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent's call: the combined boot (this root on the USB kernel with the SSH-over-bulk link) after boot040's DMA
  fix; the M1 does the offline intake of whatever it publishes next, and any further attempt only on the human's go.

## 2026-10-18 · M1: attempt 22 (Omarchy itself, job 045, `--profile omarchy`) offline readiness PASS (live NOT RUN)

* **Discovered:** the installer-built Omarchy root is 2,337,897,871 bytes (declared decompressed size 8,561,316,352) and its
  upload takes about 7.5 minutes, so the launcher gained a third profile with a 3 GiB client heap and a 900 s deadline. The
  launcher diff is 39 lines and leaves the gates, DT checks and handoff alone. The image's size and SHA-256 equal the pinned
  manifest; its content could not be inspected on the M1 (no zstd tool).
* **Implemented:** nothing in Git except this entry and the coordination/AGENTS readiness text. Local and ignored: the record
  `boot035-omarchy-attempt22.json` (25 pinned files), the one-shot wrapper `run-attempt22.py` (attempt 20's with the record path,
  module name and the omarchy manifest lines changed), the image moved into `build/ramroot045/`.
* **Tested:** the boot035 package against the Git pin and `verify-package`; the image's size, SHA-256 and zstd header; the
  launcher offline with `--profile omarchy` (exit 0, exactly the seven expected lines); the suites (the reviewed 102 plus
  `test_ramroot.py`'s 44, 1 skipped); the six controller digests (equal the checklist); the client pin (clean `57a9339`).
* **Not verified:** everything native: the 7.5-minute upload, the 3 GiB heap placement against live carveouts, the unpack of
  2.34 GB on one CPU, Omarchy's session on the hardware, the image's content.
* **Next:** the human restarts the M1 (kept unlocked, lid open, awake), re-seats the cable (and boots the M5 into the Boot Lab
  again if the gate sees nothing), starts a 20-minute recording before the launch and then starts attempt 22 (one boot,
  filmed to 10 minutes after the handoff). The m1n1 heap and memory lines are read from the video; the serial-number line never.

## 2026-10-18 · M5: attempt 22 handed off — Omarchy itself (job 045) on boot035 with the launcher's `omarchy` profile (NOT RUN)

* **Decided:** after attempt 21 proved the bulk-only USB path against macOS and then met a DMA
  fault, the first installer-built Omarchy desktop goes ahead on boot035, which has no USB
  controllers, while boot040 works on the fault. The user approved the launcher change.
* **Implemented:** the launcher's third profile, `omarchy` (3 GiB proxy-client heap, since the
  1 GiB default refuses a 2.34 GB initrd; 900 s deadline; confirmation `BOOT-J716C-OMARCHY-ROOT`;
  its own pin `native/boot/omarchy-root-manifest.json`); `test_ramroot.py` grew from 30 to 44
  cases, comparing the `stage-b` and `ramroot` profiles against the committed launcher case by
  case; the handoff records point at boot035 again; the attempt-22 checklist, coordination entry,
  README and status. Job 045's root is the 2026-10-18 rebuild with deviation 15 (VM job 048's
  frame-callback fix) and its hardened boot test.
* **Tested (offline):** in a clean copy of main with these files, the launcher prints `Package
  PASS` and `RAM root PASS` for boot035 plus the job 045 image (upload 2,382,558,042 bytes, 476.5 s
  at 5 MB/s, deadline 900 s) and the `native/boot` suites PASS. VM (QEMU TCG): desktop ready
  194.8 s after kernel start, Chromium's window in 17 s, 0 failed units beyond the four expected.
* **Not verified:** everything native: the 7.5-minute upload through the proxy, the 3 GiB heap
  placement against live carveouts, the unpack of 2.34 GB on one CPU, Omarchy's session on the
  hardware.
* **Next:** the human AirDrops the image to the M1; M1 readiness with the launcher diff review;
  one filmed attempt 22 of about 20 minutes.

## 2026-10-18 · M1: attempt 21 (boot039) ran: macOS published the bulk interface and the reader streamed 36,909 bytes; then the M5's dwc3 flagged BUSERR and an apple-dart interrupt storm stalled the stream

* **Discovered:** with no interrupt endpoint, macOS configured the device and EP0 stayed healthy for 10 minutes (zero EP0
  timeouts, zero transaction errors; attempt 18 had four and one), so attempt 18's wedge needed something only ACM/ECM had.
  macOS published the vendor interface with no driver bound, and the read-only reader opened it without an entitlement. Bulk-IN
  data then flowed for under a second (36,909 bytes, 476 intact records, kernel 0.064-0.076 s) and stopped. On the M5's own
  screen (video) port 1 shows `BUSERR`, `irq146` and `1in … h17 d105` frozen, `ev0` and `q8192` from heartbeat 001 (kernel 8.49 s)
  to the last heartbeat (116 at 587.3 s); at 9.956 s Linux printed `irq 43: nobody cared` (`handlers: apple_dart_irq`) and
  disabled the IRQ. The dwc3 TX FIFOs are sane (199 words each, 16 IN endpoints). None of this appears in the attempt-17 and 18
  videos.
* **Implemented:** no code this time; the one-shot wrapper, a handoff watcher (starts the reader and the capture script when the
  controller prints the handoff line) and a read-only monitor stayed in the ignored `build/`. The sanitized report is
  `native/boot/stage-b-2026-10-18-attempt21-result.md`.
* **Tested / measured (live, one attempt):** controller exit 0 in 10.95 s (upload 8.89 s), handoff 19:23:32.987Z; enumeration
  +3.88 s, configuration 1 at +8.05 s (a macOS permission prompt was accepted by the human early in the run), reader open +8.1 s,
  36,909 bytes by +13.4 s, 119 timed-out 5 s reads to +611.7 s, reader exit 0, device lost +614.8 s when the human rebooted the
  M5. The M5 stayed alive (ladder of 50 domains at ≈ 45.0 s, 60 s milestone, heartbeats 000-116).
* **Not verified:** which DART serves each dwc3 core and whether IRQ 43 is port 1's (the digit is the weakest reading on the
  video), the faulting address, bulk OUT, a stream that survives, SSH or web access. Video text is about 3 px per character;
  digits are good to about one. Fresh policy/default checks NOT CHECKED. The fixed E1 probe is still NOT RUN.
* **Next:** the M5 agent investigates the DMA/DART failure (proposals in the report); the M1 does the offline intake of the next
  package and one more filmed attempt only on the human's go. After a fresh M1 restart the gate may need the M5 booted into the
  Boot Lab again; expect a macOS permission prompt within seconds of the enumeration.

## 2026-10-18 · M1: attempt 21 (boot039) offline readiness PASS; the bulk-log reader built and tested (live NOT RUN)

* **Discovered:** boot039's package is boot036's apart from `/init`; `/init` carries one `gser` function and the debugfs dwc3
  status reader, and names none of the forbidden debugfs files. The macOS SDK on this Mac has every IOUSBHost call the reader
  brief needs; the SDK's pipe class has no `destroy`, so the reader releases the pipe and destroys the interface only.
* **Implemented (committed with this entry):** `tools/m1n1-client/bulk-log-reader.m`, a read-only IOUSBHost reader with a fixed
  identity (interface only, IN pipe only, never a write); `test_bulk_log_reader.py` (static, refusal and read-loop checks);
  `test_bulk_log_reader_loop.m` (the shipped read loop against a fake pipe). The binary stays ignored.
* **Tested:** the package against the Git pin (manifest `88346489…`); 102 controller cases plus the USB, boot039 and RAM-root
  suites; six controller digests unchanged; the reader: 15 tests PASS, 10 of 10 forbidden-call mutants caught, build without
  warnings, `--dry-run` with no device exits 2 (sidecar only), SIGINT and SIGTERM exit cleanly, a second instance and an
  existing `--out` are refused.
* **Not verified:** any real read, what macOS publishes for a vendor-class interface of `1d6b:0104`, whether a user client can
  open it without an entitlement (Likely yes), `--dry-run` with m1n1 attached, and the dwc3 debugfs reads on the M5.
* **Next:** the human restarts the M1 (kept unlocked), re-seats the cable, starts the recording before the launch and puts
  the M5 at Running proxy; one attempt 21, the reader started right after the handoff; film until 10 minutes from the handoff.

## 2026-10-17 · M5 (VM only): Omarchy itself as a RAM root — built by Omarchy's installer, its session up on the boot035 Image

* **Decided (roadmap Phase 3, row 4):** *Omarchy* means built by Omarchy's own installer from
  Omarchy's repositories and running Omarchy's own session, with hardware-forced deviations
  only. Job 039's root (attempts 19 and 20) is *Omarchy-style*.
* **Implemented (VM job 045, `virtualization/jobs/045-omarchy-installer-root/`, nothing
  committed):** the ISO orchestrator's phases one by one into a btrfs subvolume, with the edge
  aarch64 ISO's runtime (`omarchy-dev` / `omarchy-settings-dev` 4.0.0.r7028.g33783b1), as an
  image build for `aarch64`; then a snapshot made into the RAM root. 14 deviations from stock
  Omarchy, each recorded with its reason (our kernel, no bootloader or disk, no password,
  autologin, Stay Awake, zram masked, job 039's `/init`, …).
* **Discovered:** the published `omarchy` 4.0.4 runtime cannot install on aarch64 (x64-only Node
  lookup, no image mode); Omarchy recognizes the M5 as `aarch64-apple`, so its first-boot
  hardware service stops at `omarchy-mac-boot`; our kernel lacks zram (a 90 s stall per boot,
  now masked) and nf_tables (ufw fails); without input, Omarchy's idle chain blanks the panel;
  QEMU's `-initrd` refuses files of 2 GiB or more; m1n1's proxy heap (1 GiB) caps the launcher's
  initrd at about 1.03 GB.
* **Tested (QEMU TCG, one vCPU, boot035 Image, the M5's `compatible`, simpledrm 3456×2234):**
  SDDM autologin → uwsm → Hyprland → Quickshell; first run done at 231 s, desktop ready 246 s;
  the menu opens; Chromium 153 and Obsidian 1.14.4 (Electron) render on 16 KiB pages, no core
  dump; 4 failed units, all kernel- or platform-caused.
* **Measured:** 865 packages, 8.53 GB unpacked (10.77 GB in 16 KiB pages); image 2,337,836,738
  bytes (`zstd --ultra -22 --long=27`), 444.5 s of upload at 5.36 MB/s; 13,658 MiB in use at the
  desktop, 10.2 GiB of it the root.
* **Still unsupported / next:** native delivery. Proposed (not made): a larger m1n1 heap and a
  900 s deadline in the `ramroot` profile (one stage, about 7.5 min of upload), then two stages
  over the USB link. Report: `omarchy-arm64/omarchy-root-report-2026-10-17.md`.

---

## 2026-10-16 · M5: boot039 published, attempt 21 handed off — a bulk-only USB log port with the dwc3 state on screen (NOT RUN)

* **Decided:** attempt 21 goes back to the USB link and asks attempt 18's question with
  one variable. boot038's device timed out on EP0 right after macOS set the
  configuration, and both of its functions (ACM, ECM) add an interrupt-IN endpoint.
  boot039 has none.
* **Implemented (`kernel/experiments/usb-gadget/`, job 041; `713989c`):**
  * `/init` sets up one generic serial function `gser` per controller (vendor class
    `0xff`, bulk IN + bulk OUT), which carries the kernel log, written only by the M5
    on a raw port; `bcdDevice 0x0139`; no network function;
  * debugfs is mounted, and every heartbeat's `[ctl]` line reads each dwc3 core's link
    state, SOF frame, pending events, interrupt count, last EP0 OUT/IN commands and
    endpoint TRB rings. Only files whose reads write no register are used, in a child
    process. A one-time line per core gives the TX FIFO sizes;
  * `make-package.py` boot039 allows only `/init` and its source to differ from
    boot036, checks the init sets up `gser` and no CDC function, and now pins every
    control-channel package's `diag-init.c` by SHA-256;
  * `tools/m1n1-client/bulk-log-reader-brief.md` specifies the M1's read-only IOUSBHost
    reader.
* **Discovered:**
  * configfs accepts only BCD for `bcdDevice`: `0x003a` was refused and the gadget kept
    the kernel default `0x0701` (the VM self-test caught it);
  * this tree's dwc3 debugfs has no `ep0state` file, and its FIFO/queue files,
    `GDBGEPINFO` and `lsp_dump` write a debug select register when read.
* **Tested (VM and offline):**
  * job 041 PASS (kernel facts against the exact tree; the status line on fixture
    trees, plain and ASan+UBSan; no build warnings);
  * generic-VM liveness PASS;
  * the dummy_hcd self-test PASS (16 + 4 checks; 1,926 log lines over bulk IN, no
    echo);
  * packager tests 8 and all `native/boot` suites PASS (`test_mtp_input.py` 33 again);
  * the committed launcher verifies boot039 (`Package PASS`).
* **Published:** prerelease `native-j716c-boot039`: 18,915,359 bytes, SHA-256
  `b85c8d45…7d51` (GitHub's asset digest and a fresh download match). The handoff
  records point at boot039.
* **Not verified:** everything native: what macOS binds, whether the device without
  interrupt endpoints avoids attempt 18's timeouts, the dwc3 reads on the real cores,
  the reader (not built yet).
* **Next:** M1 readiness (intake, build and offline-test the reader with nothing
  installed), then one filmed attempt 21: M1 freshly restarted, cable re-seated,
  recording started before the launch, the reader started after the handoff. Report:
  `native/boot/boot039-bulk-log-2026-10-16.md`; checklist:
  `tools/m1n1-client/stage-b-instructions.md`.

## 2026-10-16 · M1: attempt 20 — a stable ten-minute Omarchy desktop with a live status screen and on-screen benchmarks

* **Discovered:** the run-33 RAM root on boot035 starts Hyprland through `start-hyprland` with no warning, shows its status
  screen about 7 s after the handoff (`desktop ready 8.50 s after kernel start`) and stays up and updating for the whole
  filmed ten minutes: counter `0:09:59` at the end, clock advancing at real-time rate, memory flat at 1.83-1.88 GiB, no
  kernel message after the 74-domain release ladder (complete at 55.268 s), display intact after the `dispext*` domains
  were released. The eleven on-screen benchmark steps finished in 348 s (expected ≈ 75 s): the DRAM-sized pointer chases
  read 604 ns (32 MiB) and 617 ns (128 MiB), and compute and STREAM rows are about a fifth of this machine's macOS
  baseline (context only, no parity claim; Hypothesis: the boot CPU is an efficiency-class core near 2.65 GHz).
* **Measured:** controller exit 0 in 44.553 s, upload 42.38 s (5.36 MB/s); Attempt20.MOV reviewed (646.4 s, whole
  screen, proxy screen to kernel ≈ 601 s) by eye and with on-device text recognition.
* **Not verified:** which core CPU 0 is, why the DRAM latency is long, parity with anything, power and thermals, input,
  USB, SMP, GPU acceleration, and the RAM-root content (no zstd tool on the M1).
* **Next (M5's call):** show the CPU part on the status screen; a before/after-ladder chase; the bulk-only USB link
  (boot039). E1 session 2 remains NOT RUN. Fresh policy checks NOT CHECKED. Report:
  `native/boot/stage-b-2026-10-16-attempt20-result.md`.

## 2026-10-16 · M1: attempt 20 (boot035 RAM root, run 33) offline readiness PASS (live NOT RUN)

* **Discovered:** the run-33 image again arrived untracked and not ignored in the repository root and was moved into
  the ignored `build/ramroot/` before any commit (run 30 kept beside it); it matches the manifest by size and SHA-256.
  Its content could not be inspected (no zstd tool; nothing installed), so the overlay source in Git was reviewed
  instead: the benchmark and status scripts write only to tmpfs, run under `timeout` and use no network or disk.
* **Tested:** boot035 re-verified against the Git pin (manifest `7635c5e4…`, 13 files); the offline RAM-root launcher
  run (`RAM root PASS`, upload 227,080,994 bytes, 45.4-56.8 s, deadline 300 s); 132 cases PASS (102 reviewed + 30
  RAM-root); six controller digests unchanged; the attempt-20 wrapper dry-run offline against a scratch record.
* **Not verified:** everything native: the new session and status screen on hardware, the on-screen benchmark values,
  stability over the ten-minute run, the RAM-root content.
* **Next:** the human restarts the M1, re-seats the cable, starts the recording before the launch and puts the M5 at
  Running proxy; one attempt 20; film until 10 minutes from the handoff or a reset.

## 2026-10-16 · M5: attempt 20 prepared — the boot035 RAM root with a live status screen (NOT RUN)

* **Decided:** attempt 19's two RAM-root findings are fixed in a new image and
  nothing else changes: the boot035 package, the launcher and its RAM-root
  profile stay as in attempt 19, so the next filmed boot carries numbers.
* **Implemented (`omarchy-arm64/ram-root/`, job 039):** the session runs under
  Hyprland's `start-hyprland` supervisor; `ilinux-status` is a live screen
  (block-digit counter since kernel start, CPU use, memory, kernel-log tail,
  benchmark rows); `ilinux-bench` runs the repository's `cpubench` and
  `membench`, built into the image by the job (`gcc -O3 -march=armv8.4-a`,
  static, smoke-tested in the image root), once after the desktop is ready,
  eleven steps under `timeout`; the job's boot test now also fails on the
  start-hyprland warning or missing benchmark results, and captures the screen
  twice 30 s apart. The pin in `native/boot/ramroot-manifest.json` is run 33
  (182,420,823 bytes, `67f25732…`).
* **Tested (VM, QEMU TCG, one vCPU, boot035 Image):** desktop with wallpaper
  82.7 s after kernel start, 0 failed units, 0 warning
  lines, counter advancing, 11/11 benchmark steps done at 224 s
  (emulated timings). Offline: the committed launcher verifies boot035 + run 33
  (`Package PASS`, `RAM root PASS`); `test_ramroot.py` 30 PASS.
* **Not verified:** everything native (the native benchmark values, the
  ladder lines on screen, 10-minute stability).
* **Next:** the human AirDrops the image to the M1; M1 readiness; one filmed
  10-minute attempt 20 with the recording started before the launch. Report:
  `omarchy-arm64/ram-root-report-2026-10-16.md`; checklist:
  `tools/m1n1-client/stage-b-instructions.md`.

## 2026-10-16 · Repository public after the first native desktop

* **Decided:** with attempt 19's desktop on record, the user asked for the
  repository to be public. It now is, Releases included.
* **Audit before the change:** no key or token in any revision (the only
  matches are test fixtures); no serial, UUID, chip ID, nonce or MAC address
  in tracked files (the ADT dump holds the denied key *names* only); the
  oversized synthetic model weights from 2026-10-11 survive only in local
  pre-rewrite backup refs, not in `main` or any tag (largest blob on `main`:
  the 1 MB sanitized ADT); no decompiled code in the findings; 31
  home-directory paths in 7 files replaced with `~`.
* **README rewritten** for readers outside the project: the goal (performance
  parity with native macOS on this machine), the 2026-10-16 status (a view-only
  desktop on one core with software rendering, and the list of what does not
  work), how a native boot works, what never enters Git, licensing.
* **Licence:** the user chose MIT for the original work (`LICENSE`); the
  kernel and QEMU patches stay GPL-2.0 and the Mesa and virglrenderer patches
  MIT by inheritance, as the README's Licensing section records.

## 2026-10-16 · M1: attempt 19 — the first native Omarchy desktop on the M5 (view-only, software rendering)

* **Discovered:** the Arch RAM root on boot035 boots on the M5 to a Hyprland desktop on `simpledrm`: wallpaper at
  video 6.9 s, `desktop ready 7.79 s after kernel start` per the RAM root's own timer, waybar updating (CPU 100% →
  28% → 1%), a foot terminal with the status block, 1 CPU, 16 KiB pages, kernel `7.1.9-…-dirty`. The human reports it
  still up after more than 8 minutes, with the clock advanced. A red Hyprland notification (started without
  `start-hyprland`) shows for about 15 s. No input and no USB (by design). Early error lines in the first frame:
  `kvm_arch_timer` invalid virtual timer IRQ, and the PMGR controller at `2300e80000` failing to bring the `cs` domain up
  (`pm_genpd_init failed`, error -22).
* **Measured:** controller exit 0 in 44.441 s; the 226,753,047-byte upload took 42.28 s (5.36 MB/s); Attempt19.MOV
  reviewed (39.5 s; it starts at kernel ≈ 0.07 s, so the upload and handoff are not in it).
* **Not verified:** performance, power, thermals, failed units, stability beyond the human's checks, the RAM-root
  content (no zstd tool on the M1), and anything about input, storage, USB, SMP or GPU acceleration.
* **Next (M5's call):** `start-hyprland`; on-screen measurements in the RAM root; the bulk-only USB link (boot039). E1
  session 2 remains NOT RUN. Fresh policy checks NOT CHECKED. Report:
  `native/boot/stage-b-2026-10-16-attempt19-result.md`.

## 2026-10-16 · M1: attempt 19 (Omarchy RAM root on boot035) offline readiness PASS (live NOT RUN)

* **Discovered:** the RAM-root image arrived untracked and not ignored in the repository root and was
  moved into the ignored `build/ramroot/` before any commit; it matches the manifest by size and SHA-256.
  Its content could not be inspected (no zstd tool; nothing installed). The boot035 config has the zstd
  initrd decoder, simpledrm, simplefb and fbcon built in.
* **Tested:** boot035 re-verified against the Git pin (manifest `7635c5e4…`, 13 files); the offline
  RAM-root launcher run (`RAM root PASS`, upload 226,753,047 bytes, 45.4-56.7 s, deadline 300 s); 132
  cases PASS (102 reviewed + 30 RAM-root); six controller digests unchanged; the attempt-19 wrapper dry-run
  offline against a scratch record.
* **Not verified:** everything native: whether userspace starts, simpledrm keeps the display through the
  release ladder, time to desktop. No USB device is expected after the handoff, so the video is the evidence.
* **Next:** the human restarts the M1, re-seats the cable, films the whole screen and puts the M5 at Running
  proxy; one attempt 19; stop at 2 steady minutes of desktop or 10 minutes.

## 2026-10-16 · M5: attempt 19 prepared — the Omarchy RAM root on boot035 (NOT RUN)

* **Decided:** attempt 18's USB problem affects only the link, so the first
  Omarchy desktop goes ahead without USB: the boot035 package (attempt 16's
  proven kernel and DT, no USB controllers) launched with the RAM-root profile
  and the run-30 RAM root (Arch, systemd, Hyprland on simpledrm, llvmpipe,
  Omarchy configuration). The control channel continues separately (boot039).
* **Implemented:** the RAM-root and launcher-profile sessions' run-30 work
  committed (`02c8ff1`); the handoff records point at boot035 again; the
  attempt-19 checklist, coordination and README.
* **Tested (offline):** the committed launcher verifies boot035 + the run-30 image
  (`Package PASS`, `RAM root PASS`, upload ≈ 226.8 MB); all `native/boot` suites
  PASS. VM: desktop with wallpaper in 68.4 s under QEMU TCG, 0 failed units.
* **Not verified:** everything native; time to desktop on real hardware.
* **Next:** the human AirDrops the image to the M1; M1 readiness; one filmed
  attempt 19.

## 2026-10-16 · M1: attempt 18 (boot038) — gadget configured by macOS, then control transfers time out; no serial, no network

* **Discovered:** with CDC-ACM + CDC-ECM instead of EEM the M1 still enumerates the device (+3.95 s)
  and macOS selects configuration 1 (+8.45 s), but no interface node is ever published and the
  device's control endpoint then times out four times (+9.57 to +14.34 s) before a transaction
  error. No `cu.usbmodem*`, no new `enX`, so no serial log and no SSH. On the M5 the UDC reads
  `configured` from 8.5 s, while `usb0` stays `down`, `rx=0 tx=0`, `no-ll` (ECM raises its link
  only after the host selects the data alternate setting). The Linux baseline held exactly as in
  attempt 17: ladder complete (50 domains) at 45.024 s, 60 s milestone at 63.60 s, heartbeats
  to 113.70 s, no reset, no M1 panic.
* **Measured:** the controller exit 0 in 10.958 s; host-log timeline against the handoff (above);
  Attempt18.MOV reviewed (120.558 s, 1080×1920; kernel ≈ video − 5.2 s).
* **Not verified:** whether the dwc3 interrupt-IN endpoints are the cause (Likely, not tested); the
  M5's kernel log after 3.5 s (no serial, no SSH; no dwc3 line reached the screen); whether the dwc3
  core is wedged or only EP0 stopped.
* **Also found:** the read-only USB gate failed for about six minutes after the fresh M1 restart until
  the cable was re-seated (second time in a row; Hypothesis).
* **Next (M5's call):** a gadget without interrupt endpoints read from user space on the M1, and dwc3
  debugfs state in the heartbeat; see the report. E1 session 2 remains NOT RUN. Fresh policy checks
  NOT CHECKED. Report: `native/boot/stage-b-2026-10-16-attempt18-result.md`.

## 2026-10-16 · M1: boot038 / attempt 18 offline readiness PASS and E1 probe re-verified (live NOT RUN)

* **Discovered:** boot038's Image, config, DTBs, m1n1 and generic initramfs are byte-identical to the
  boot036 package the M1 verified; the Stage-B initramfs differs only in `/init`. The shipped kernel
  config has the ACM and ECM gadget functions built in. `CONFIG_LOG_BUF_SHIFT=17`, so the serial log
  may start mid-boot. The gadget tty keeps ECHO on, so a host that echoed would write the log back.
* **Implemented (M1-local, ignored):** pre-flight, wrapper, read-only capture, registry summary and a
  serial reader that never writes and clears local echo only if on.
* **Tested:** archive `09f5a5d7…5f70` verified against Git before extraction; 102 controller cases and
  the boot036 suites PASS; launcher `4d55f0c9…` unchanged; packaged key equals the M1 key. E1:
  `test_mtp_probe.py` 27 and `test_pmgr_probe.py` 86 PASS, plan identical (66 reads), and the real E1 path
  with device access blocked in-process passes the former `NameError` site. Loaded-driver check:
  `cdc.acm`, `cdc.ecm`, `cdc` loaded. Reader tested on a pty (plain `cat` echoed 130 bytes back, the
  reader 0).
* **Not verified:** everything native: which macOS drivers bind, whether the dwc3 interrupt-IN endpoint
  transmits, whether the M1 host stays up with ACM + ECM bound.
* **Next:** the human restarts the M1, films, puts the M5 at Running proxy and gives the go; one attempt
  18 (serial first, then ECM and SSH if an `inet6` link-local appears); E1 session 2 as its own lab boot
  afterwards.

## 2026-10-16 · M5: boot038 (ACM + ECM control channel) prepared; E1 and PMGR probes fixed (NOT RUN)

* **Discovered (from the M1's reports):** attempt 17 proved the Linux side of
  the USB link on hardware; macOS 26.0.1 on the M1 cannot bind CDC-EEM (stub
  kext). The E1 probe stopped on a class-scope `NameError` in our code before
  any device contact; `pmgr_probe.py` had the same shape.
* **Implemented:** boot038 = boot036 with the gadget's functions changed to
  CDC-ACM (read-only kernel-log serial port) + CDC-ECM (network), in `init.c`;
  job 041's test kernel now carries the host `cdc_ether` and `cdc-acm` drivers;
  the self-test checks the log over the ACM port; `make-package.py` boot038
  allows only the initramfs and its source to change. Both probes fixed, with
  tests that build the live API through `connect_and_run`.
* **Tested:** job 041 PASS; package `ilinux-j716c-boot038` (18,904,584 bytes,
  SHA-256 `09f5a5d7…5f70`): only `initramfs-stage-b.cpio.gz` and `diag-init.c`
  differ from boot036; committed launcher offline PASS; generic-VM liveness and
  the dummy_hcd self-test PASS (16 checks, 1,796 log lines over the ACM port);
  all `native/boot` suites, `test_mtp_probe.py` (27) and `test_pmgr_probe.py`
  (86) PASS; the new tests fail with the original `NameError` when the fix is
  reverted; the E1 plan is unchanged (66 reads).
* **Not verified:** everything native; whether the dwc3 interrupt-IN endpoint
  transmits on this hardware.
* **Next:** publish `native-j716c-boot038` (user approval), M1 readiness, one
  human-started attempt 18 read over serial and SSH; E1 rerun after the M1
  re-verifies the fixed probe.

## 2026-10-16 · M1: E1 NameError re-verified as independent of the USB port

* **E1 cause re-verified after the human reported the cable had first been in the
  wrong USB port.** The real E1 code path was run with device access blocked
  **inside the process** (`pmgr_probe.open_primary`, the only function that opens
  the serial port, replaced by a stub that raises; the M1 test could not open any
  port). It stops with the identical `STOP: NameError name 'M1N1Proxy' is not
  defined`, before device access. With **only** the class-scope fix applied in
  memory (repo file untouched) it proceeds to the device-access step (the
  sentinel stops it there). So the NameError is a code bug that does not depend on
  the port; **the published E1 diagnosis stands**.
* A wrong port would only have shown **after** the fix, at the USB identity gate:
  attempt 17's first launch stopped there (`InvalidFileException`, empty USB
  registry) before the cable was moved. Whether the port was wrong at E1 time is
  unknown and irrelevant to that failure, but it is a live risk for the next E1
  session.
* **Lesson for every live tool:** run the read-only gate (`usb_identity.discover()`
  plus `select_primary`, which opens no port) before the live command, so a wrong
  port or stale proxy is caught before a tool consumes its session. M1 did this
  before attempt 17's second launch. Suggest adding it to the E1 and PMGR runbooks.
* At review time the M1 saw the M5's m1n1 USB device again (proxy up). Nothing was
  run against it.


## 2026-10-16 · M1: attempt 17 — first Linux USB works; macOS lacks an EEM driver

* **Launch 1** (18:26:32Z) stopped at the USB identity gate: the freshly restarted M1
  saw no USB device at all; no port opened, no request sent. The human moved the
  cable to another port and asked for the rerun. **Launch 2** (handoff
  2026-10-16T18:29:14Z): **exit 0 in 10.975 s**, all gates PASS; the M1 did not
  panic.
* **First Linux USB on this M5 Max.** All three device-mode `dwc3` controllers
  probed (26-31 ms), three CDC-EEM gadgets bound, dropbear started key-only
  (pid 55), and the **M1 enumerated the cabled port 8 s after the handoff**
  (`1d6b:0104`, `bcdDevice 0x0036`, high speed, configuration 1 set by macOS).
  The M5 reports port 1 `configured`, `usb0 up`, link-local address assigned
  (tentative at 8.5 s, final from 13.5 s), `rx=0 tx=0` to the end; ports 2-3
  `not attached`.
* **The channel did not come up: macOS has no EEM driver.** `AppleUSBCDCCompositeDevice`
  bound the device, nothing bound the EEM interface, no `enX` appeared, no SSH.
  `com.apple.driver.usb.cdc.eem` is **not in this Mac's kernel collection in any
  state** (macOS 26.0.1); the `AppleUSBEEM.kext` on disk is a stub. ECM is loaded,
  NCM is available, the serial (ACM) driver is loaded.
* **Correction:** the M1's 2026-10-15 EEM check proved only the stub bundle exists.
* Baseline held: PID 1, 60 s milestone (63.6 s), heartbeats 000-019 to 98.7 s,
  ladder complete at 45.02 s (**50 domains**, none from atc0-2 or smc_i2cm), no
  reset, no error line on screen, DART fault counters 0 early.
* Return to Macintosh HD reported; fresh policy/default NOT CHECKED. No retry or
  settings change. Report: `native/boot/stage-b-2026-10-16-attempt17-result.md`.
  M5 to pick a function macOS can bind (ECM, NCM or ACM serial).


## 2026-10-16 · M1: MTP E1 probe stopped on a NameError before touching the M5

* **E1 session 1 stopped before any device contact.** Human-started proxy; the
  probe was invoked once at **18:18:00 UTC** (HEAD `9a3e002`) and printed
  `STOP: NameError name 'M1N1Proxy' is not defined`, exit 1. **No serial port
  was opened and no request was sent to the M5**: the error is raised while the
  probe builds its API object, before `open_primary`. `mtp-probe.txt` holds only
  the pin-check line and the STOP line; no JSON was written.
* **Cause (Confirmed, reproduced in isolation under the client's Python 3.9.6):**
  `mtp_probe.py:426` has `M1N1Proxy = staticmethod(M1N1Proxy)` inside class `Api`,
  nested in `connect_and_run`, where `M1N1Proxy` is a function-local import
  (line 418). A class body that assigns a name resolves the right-hand side in
  class, global and builtin scope only, so the enclosing function's import is not
  visible. The same shape is at `native/probe/pmgr_probe.py:808-809` (`M1N1Proxy`
  and `load_adt`): **the PMGR probe would stop the same way.** No other tracked
  file has it.
* **Why the tests passed:** neither suite builds that class. The PMGR test
  exits earlier at the m1n1 pin check, and the E1 tests never call
  `connect_and_run`.
* **Suggested fix (M5-owned code; not applied by M1):** alias before the class
  (`_proxy_cls = M1N1Proxy`, then `M1N1Proxy = staticmethod(_proxy_cls)`, and the
  same for `load_adt`), or build the API with `types.SimpleNamespace`; add an
  offline test that runs `connect_and_run` through the API construction with
  the real `m1n1.proxy` imports and a stub transport.
* **M1 did not edit the probe or retry.** E1's approval covers the reviewed
  probe and the procedure says stop on any `STOP:` line. A rerun needs M5's
  patch, M1's re-verification and the human's go. The M5 stays at
  `Running proxy...` at the human's discretion; nothing needs cleaning up.
  Attempt 17 is unaffected (its launcher path is separate and was exercised
  live in attempts 14-16).


## 2026-10-16 · M1: MTP E1 probe and boot036 attempt 17 offline readiness PASS

* Pulled `0363bd5` (13 commits). Both items are queued in `coordination.md`:
  E1 (read-only, human-started, no retries, E1 only) and attempt 17 (no
  network-settings change on the M1). Order: **E1 first, then attempt 17**, as
  two separate human-started lab boots.

**MTP E1 read-only register probe** (`kernel/experiments/mtp-input/m1-instructions.md`)
* E0 offline PASS: `test_mtp_probe.py` Ran **26** tests OK; `mtp_probe.py plan`
  `PLAN: 66 reads, all 32-bit, none with a side effect; nothing was written`;
  `read --help` rc 0 under the pinned client.
* **M1 independent review:** the probe's proxy wrapper exposes only `read32`
  inside ADT-declared regions (any other attribute raises `Forbidden`); the code
  calls only `read32`, `faulted`, `get_exc_count`, `get_bootargs_rev` and
  read-only memory fetches; no write, mask, call, reload or chainload anywhere;
  it reuses `pmgr_probe`'s gates (USB identity, chip t6050, boot021 marker, no
  secondaries), needs `--confirm MTP-PROBE-J716C-READ`, and refuses an existing
  JSON output file.
* **Residual risk, not removed by reading:** a read of an unpowered block could
  raise an asynchronous SError that hangs m1n1. Recovery is a power-off; the
  probe writes nothing persistent.
* Record: ignored `build/native-intake/results/mtp-probe-readiness.json`.

**Attempt 17 / boot036 (USB control channel)**
* Archive **18,902,541 bytes**, SHA-256
  `f09a00000925aea64a6ea7ab6dace05958d779d2367fc6aec233becc58ca71a3`, verified
  against Git before extraction; 14 regular members, no absolute or parent
  paths. **13-file intake and offline launcher PASS.**
* **102 reviewed M1 cases PASS** (37+10+6+16+5+19+2+6+1). Boot036 suites:
  `test_ramroot` 30 PASS; `test_usb_dt` 6 tests (all 6 skipped), `test_control_channel`
  6 (1 skipped), `test_kconfig_guard` 7 (1 skipped): the skips are the
  real-package cases that need the M5's build directories, as the checklist says.
* Payload: Image `e0e53113…f3f7` (44,681,728 B), Stage-B DT `a676087b…efa5`,
  Stage-B initramfs `5f4b478b…b248` (2,392,627 B), SHA256SUMS `4fbd64d4…442f`.
  Client pinned clean at `57a9339`; installed boot021 unchanged.
* **Controller:** `launch.py` `4d55f0c9…840b` matches; the other five digests are
  unchanged. M1 read the `9ee6b2f` diff: the default `stage-b` profile behaves
  as in attempt 16 (initramfs, fixed arguments, confirmation string, 180 s
  deadline, append check); the `ramroot` profile is new code attempt 17 does
  not use.
* **M1 independent package review** (because it adds a network-reachable SSH
  server to the M5):
  * DT versus boot035: 358 to 361 nodes; exactly three `snps,dwc3` controllers
    added, three USB DARTs enabled, **39** power domains disabled (13 each for
    `atc0`-`atc2`); nothing else changed.
  * initramfs: `/init` is built from the committed `init.c`; dropbear (Arch Linux
    ARM 2026.94-1) starts with `-F -E -s -R -j -k -K 15 -p 22` (no password
    logins, no port forwarding); root's password is locked (`*`);
    `root/.ssh/authorized_keys` is **byte-identical to the M1 public key**
    (`SHA256:o7wtpNY0RUOIIGTyIJvspZFOetYFFG2oeMw5ecZc3yI`), one line, no other
    key; `/init` strings show IPv6 link-local only, no DHCP or `ifconfig`.
  * The checklist's key grep prints the M1 key; the private half is present at
    mode 600.
* **Wrapper note:** `launch.py` now formats `Board/framebuffer PASS; allocating
  RAM for … payloads.`, so a literal-print scan would drop that checkpoint.
  `run-attempt17.py` adds it explicitly (checked against all 16 attempt-16
  checkpoints), saves each record with `fsync`, and prints a 10-minute deadline.
* Records: ignored `build/native-intake/receipts/boot036-attempt17.json`,
  `…/results/boot036-stage-b-attempt17.json`, `…/run-attempt17.py`.

**Live checks NOT RUN for either item.** Before attempt 17 the M1 should be
restarted fresh and kept awake with `caffeinate -i`; `ifconfig -l` is recorded
immediately before the handoff; the original video file (AirDrop or cable, not
Messages) is needed. No M1 network setting changes; if the new interface has no
`inet6` address M1 stops and asks.


## 2026-10-15 · M5: MTP keyboard/trackpad input path analysed from macOS; ring transport prepared offline (hardware NOT RUN)

* **Discovered** (REA on this Mac's kernelcache + read-only `ioreg`; labelled in
  `kernel/experiments/mtp-input/README.md`):
  * M4/M5 firmware delivers device→host HID reports through one 2 MiB
    shared-memory ring registered with `{0xC1,2}` then `{0x91,0,0,iova,size}`
    100 ms after the first DockChannel bytes; host→device stays on the
    DockChannel FIFO; same 8-byte-header/word-checksum framing. Doorbell content,
    DART SID and register base are Unknown.
  * The keyboard needs no firmware; the STM image is an update program only
    (`needsFirmwareAtBoot() == 0`).
  * The trackpad image is `J716c_Multitouch.im4p` (XML OSObject graph, CBOR-encoded
    by macOS with 0xd3 alignment tags); it also needs an SMC function
    (`function-afe-reset`) that t6050 Linux lacks: the trackpad blocker.
* **Implemented** (untracked, nothing committed): `kernel/experiments/mtp-input/`
  (README, design, DT delta, config delta, `patches/0002` ring-transport patch,
  firmware converter, read-only m1n1-proxy probe, M1 instructions);
  `virtualization/jobs/042-mtp-input/` (kernel-side checks).
* **Tested (offline):** ring core 54,871 checks; the real patched driver against a
  firmware model 39,483 checks (ASan/UBSan, clang and gcc); converter 27 tests;
  probe 26 tests; 12/28/19/16 mutants caught. VM job 042 on the boot036 tree:
  0001+0002 apply, driver compiles with `W=1` and no warning, Image links with
  the new symbols and is reproducible (`6fb8c371…`).
* **Not verified:** everything on the M5; that the firmware behaves like the model;
  byte equality of the converted trackpad image with macOS.
* **Next:** the user approved queueing the E1 read-only probe for the M1 agent
  (human-started, no retries; entry in `coordination.md`,
  `kernel/experiments/mtp-input/m1-instructions.md`); the files are committed on
  `main` and reach the M1 with `git pull --ff-only`. A boot037 package needs the exact
  DT-delta rule in `native/boot/make-package.py` (a separate offline proposal
  was started).

## 2026-10-15 · M5: boot036 rebuilt with the M1's key; attempt-17 handoff prepared (NOT RUN)

* **Implemented:**
  * boot036 rebuilt by job 041 with the M1's public key (`a6717b0`,
    `SHA256:o7wtpNY0…`). The shipped initramfs authorizes exactly that key; the
    VM self-test overlay authorizes its own test key, for test boots only.
  * Job 041 now pins the kernel's build time, user and host. Two builds gave
    the same Image (`e0e53113…`), so the RAM root can pin boot036's kernel.
  * The attempt-17 checklist (`tools/m1n1-client/stage-b-instructions.md`) and
    the handoff records in `native/boot/` now point at boot036.
* **Tested:**
  * Package `ilinux-j716c-boot036` (18,902,541 bytes, SHA-256 `f09a0000…71a3`):
    exact delta and kernel.config-provenance checks PASS.
  * The committed launcher (`65ece253…`, unchanged) verifies it offline.
  * Generic-VM liveness and the dummy_hcd USB self-test were rerun on these
    exact outputs (see the report).
* **Not verified:** everything native.
* **Next:** publish `native-j716c-boot036` (user approval), M1 readiness, one
  human-started attempt 17 reached over SSH.

## 2026-10-15 · M1: control key published for boot036; macOS EEM driver checked

* **Public key published** for boot036's USB gadget: commit `a6717b0` adds only
  `kernel/experiments/usb-gadget/authorized_keys` (one line, ed25519, comment
  `ilinux-m1-control`). Fingerprint for M5 to confirm:
  `SHA256:o7wtpNY0RUOIIGTyIJvspZFOetYFFG2oeMw5ecZc3yI`.
* **Private half** is `build/control/m1-control` (mode 600, git-ignored, not
  tracked; the folder carries no iCloud sync markers). It was created without a
  passphrase, as requested, and stays on this Mac. `kernel/experiments/
  usb-gadget/` did not exist before this commit; M5 gets it on its next pull.
* **Read-only M1 facts for M5:**
  * `sw_vers`: macOS **26.0.1**, build **25A362**.
  * `/System/Library/Extensions/AppleUSBEEM.kext`: `CFBundleVersion` **5.0.0**;
    `bInterfaceClass` **2**, `bInterfaceSubClass` **12**, `bInterfaceProtocol`
    **7**. This is exactly the expected CDC-EEM triple, so the built-in driver
    can bind a gadget that presents it.
* **Not done and not authorized:** no network, sharing or security setting was
  changed; no interface exists yet (boot036 NOT RUN). If a new network
  interface appears, M1 will not alter network settings without the human's
  approval; prefer addressing that needs no system configuration change.
* **Host precautions retained** from attempt 15 (the M1 panicked in the
  CDC-ACM serial driver, a different USB driver): fresh restart, `caffeinate
  -i`, durable `fsync` records. A panic in the EEM path is not ruled out.
* **Next:** M5 builds boot036 with this key; M1 then runs offline intake and
  publishes readiness before any live attempt.


## 2026-10-15 · M1: attempt 16 runs the whole ladder, alive >= 108 s; first stable native baseline

* One boot035 RAM attempt at readiness `7a37fb6`, M5 handoff `4debc28`.
  **Controller exit 0, 10.493 s**; handoff 2026-10-15T20:28:25.611598Z. All gates
  PASS. **No M1 host panic** (uptime continuous since 11:09 EDT, no new panic
  report).
* **First stable native baseline.** PID 1 alive, one CPU, `online_cpus=1`
  heartbeats 000-021 every 5.0 s to kernel 108.4 s; `60s elapsed; still alive`
  at 63.36 s. Clip (120.5 s, 320x568) ends at kernel ~110.7 s, no restart.
* **Release ladder completed:** first release 19.43 s (`atc?_usb_aon`, **no
  `smc_i2cm`**), step 11 `atc?_common_dp_3` at 24.55 s passed,
  `ladder complete: 74 domains released` at 57.31 s (M5 had predicted 145; only
  74 were powered on at boot). A `dispext*` domain was released and the console
  kept rendering.
* **Refuted:** attempt 15's step-17-immediate explanation. **Not separated:**
  SMC domains versus the M1's post-panic reset for attempt 15's second reset,
  because this run changed both (SMC nodes removed, no M1 panic). Attempt 14
  (no M1 event) still needs the SMC or simultaneity explanation.
* Domain-name digits and the panel/GPIO lines were not readable at this
  resolution. User reports no M5 or M1 crash afterwards (not filmed).
* Fresh policy/default NOT CHECKED. No retry or settings change. Report:
  `native/boot/stage-b-2026-10-15-attempt16-result.md`.


## 2026-10-15 · M1: boot035 attempt 16 offline readiness PASS

* Pulled/read M5 handoff `4debc28` (boot035 / attempt 16; published as
  `9815dd7`), the Stage-B checklist and `native/boot/attempt15-review-2026-10-15.md`.
  Archive **16,723,179 bytes**, SHA-256
  `81cbbd1ca09ec53bbfe8f616e578c07d7f878a26a7629c2d1de40d969be966e7`, verified
  against Git before extraction; 14 regular members, no absolute or parent paths.
  **13-file intake and offline launcher PASS.**
* **102 M1 offline cases PASS** (37+10+6+16+5+19+2+6+1), all exit 0; synthetic
  transport only. Image SHA-256 unchanged from boot034
  `1131a1af5e4d5cfa3206c5eb0afe1a6d72d86a2761a8d906b592e33556882579`; Stage-B DT
  `b1105bbf2c207c8c816c4b9cc0231ecc1d49543e05fe4b772bcb153019e186db`;
  SHA256SUMS `7635c5e4a25b051fa933ad969e2407c3f6a63cea876570f58052a474cf162f8d`.
* **M1 independent DT diff (boot034 vs boot035):** 365 -> 358 nodes; exactly
  `smc_i2cm0`-`6` (`power-controller@8028`-`@8058`) removed; none added; no
  property changed on any surviving node; nothing references the removed nodes;
  188 -> 181 pwrstate domains; GPIO reserved ranges kept. Image, initramfs, m1n1
  and config identical to boot034. All six controller digests match; client
  pinned clean at `57a9339`; installed boot021 unchanged.
* Ignored receipt `build/native-intake/receipts/boot035-attempt16.json`, record
  `build/native-intake/results/boot035-stage-b-attempt16.json` and wrapper
  `build/native-intake/run-attempt16.py` retain the hashes. The wrapper differs
  from attempt 15's only in names and an `fsync` after every record save, so a
  host crash cannot lose checkpoints again.
* **Reading of the experiment:** survives the whole ladder (about 94 s) and
  stays alive to 180 s -> SMC domains were the trigger, and the attempt-15 host
  reset was not. Reset again -> record the step ~5.6 s earlier. If the M1
  panics again at handoff the run is still informative: a surviving M5 refutes
  the host-reset explanation.
* **Ready for Stage B attempt 16** after publication. Human plans portrait
  framing filling the frame vertically, phone fixed. **Native boot035 and live
  checks NOT RUN at readiness.** hv003 and the PMGR probe remain unchecked by M1.
* Next: M1 freshly restarted and kept awake with `caffeinate -i`; one filmed RAM
  launch; film to reset or **180 s from handoff** (the ladder alone runs to
  ~94 s); then Macintosh HD. No retry/reinstall/settings/volume change.

## 2026-10-15 · M5: kernel.config provenance gap in boot024–035 found and guarded

Packages boot024–035 shipped job 020's `kernel.config`. Their Images embed
(IKCONFIG) a config that differs in 8 rustc-detection lines and no option.
boot021, boot022 and boot036 match. `make-package.py` now refuses a
`kernel.config` that is not the Image's own (`native/boot/kconfig_guard.py`,
7 tests). Details: `native/boot/kernel-config-provenance-2026-10-15.md`.

## 2026-10-15 · M5: boot036 USB control channel prepared offline (native NOT RUN, not published)

* **Discovered:**
  * macOS 26.6.2 ships `AppleUSBEEM.kext` (interface 2/12/7). All three usb-drd
    ports carry `ncm-interrupt-ep-disabled`, and omarchy-m5's NCM stalled on its
    interrupt endpoint, so the gadget is CDC-EEM (bulk only).
  * m1n1's own gadget uses DART instance 1, stream 1, and leaves the ATC, DART and
    DRD domains and the USB2 PHY on. Linux's pwrstate probe would arm
    AUTO_ENABLE on those domains and the boot034 ladder would release them.
  * The `kernel.config` shipped since boot024 is job 020's: it differs from the
    config that built boot024–035 in 8 rustc-detection lines, no real option.
* **Implemented:** `kernel/experiments/usb-gadget/` (init with one EEM gadget per
  UDC, key-only dropbear and per-heartbeat port status; DT builder; initramfs
  staging; VM self-test). Also:
  * the `native/boot/usb_dt.py` and `control_channel.py` contracts;
  * `make-package.py` boot036 with exact checks and `--record-dir`;
  * VM job 041;
  * the `tools/vm-job.sh` lock fix: a held lock no longer lets a second VM start.
* **Tested:**
  * 12 contract tests pass, rejecting 19 DT, 16 initramfs and 12 config deviations.
  * Job 041: the config delta is exactly the 14 gadget symbols, m to y.
  * The DT is byte-identical from the VM and the Mac, and schema-clean.
  * All 9 shipped packages are signature-validated, and 22/22 ELF files are
    16 KiB-safe.
  * Package `ilinux-j716c-boot036` (SHA-256 `521ffd6d…`): the unchanged
    launcher's offline check passes.
  * Generic VM: liveness PASS. The dummy_hcd self-test PASS: EEM enumeration,
    ping, SSH with the key, refusal without it, and an 8 MiB copy intact.
* **Measured:** the initramfs is 2.39 MB (+2.09 MB, about +0.5 s over the proxy);
  the Image grew by 80 KiB.
* **Not verified:** everything native. That includes the dwc3 probe on m1n1's
  PHY state, one DART instance being enough, and macOS binding EEM.
* **Next:** attempt 16 (boot035) first. Then the user's SSH-key decision, a
  rebuild if attempt 16 changes the DT, publication, and attempt 17
  (`tools/m1n1-client/control-channel-draft.md`). Report:
  `native/boot/boot036-control-channel-2026-10-15.md`.

## 2026-10-15 · M5: boot035 removes the SMC-owned power domains (attempt 16 NOT RUN)

* **Discovered:**
  * No Asahi PMGR DT (t8103, t600x, t602x, t8112, t6030, t8122) exposes any
    `smc_*` domain; our ADT-generated t6050 draft carried `smc_i2cm0`–`6`.
  * In the real t6050 table every other SMC-island domain is virtual; the seven
    I2C masters are the only AP-writable ones and have no consumer.
  * The reset lag matches: attempt 14 5.55–5.69 s after the bulk power-off,
    attempt 15 5.70–5.88 s after the last SMC release (Likely mechanism: the SMC
    resets the SoC after losing an I2C master).
  * Asahi's simple-framebuffer nodes claim the display coprocessor's domain; ours
    claims none (`disp_cpu`, `disp_adma` unclaimed). Noted, not changed.
  * The pinned m1n1 already carries the M4-era WFI, CTRR and secondary-watchdog
    fixes; this M5 reports `wdt-version = 3`, so m1n1 disarms both watchdogs.
* **Implemented:** VM job 038; `make-package.py` boot035 with an exact DT-delta
  check; `boot034-package-manifest.json` retained; attempt-16 checklist; review
  and roadmap (`roadmap.md` Phase 3 is now the path to a native Omarchy boot).
* **Tested:** seven nodes removed and nothing else (decompiled diff), schema
  clean, the packager's guard refuses an unchanged DT, offline launcher
  verification PASS, all repository suites PASS except the five that need the
  M1 client venv.
* **Not verified:** everything native; whether the SMC mechanism is right.
* **Next:** publish `native-j716c-boot035` (user approval), M1 readiness, one
  filmed attempt 16 to 180 s. Optional: PMGR probe on one `SMC_I2CMn`.

## 2026-10-15 · M1: attempt 15 outlives the 8.8 s reset, resets at ~27.7 s; M1 panicked at handoff

* One boot034 RAM attempt at readiness `a57837b`, M5 handoff `9499bd0`, started
  2026-10-15T15:08:37.154Z. **The M1 host kernel-panicked at 15:08:47Z, within
  ~0.5 s of the expected handoff** (NULL dereference in Apple's `usb.cdc` driver,
  reached from the launcher's Python process through IOSerialFamily/usb.serial/
  cdc.acm). The controller record stops at "Uploading DT, initramfs and kernel";
  later checkpoints and the exit status are **NOT RECORDED**. The M5 nevertheless
  booted Linux from the handoff with the expected GPIO counts.
* `Take15.mov` (49.9 s) reviewed. Kernel `ladder armed` 1.370 s; **sync_state
  kept domains on** at 3.236/3.237 s (call 1.4 ms vs 5.0 ms in attempt 14);
  PID 1 at 3.254 s; heartbeats 000-004 to 23.34 s. Ladder from 19.42 s, one
  release per 0.512 s; **17 releases visible** (six `smc_i2cm*`, then `atc*`
  usb_aon/phymxwrap/usb, then `atc?_common_dp_3` at 27.614 s).
* **Confirmed (single variable):** attempt 14's reset at ~8.77 s did **not**
  recur; Linux ran >= 27.6 s with the sync_state bulk power-off removed.
* **Silent reset at kernel ~27.7-27.85 s**, 0.07-0.24 s after the 17th
  power-off line; no message of any kind; Apple logo, then macOS login (11:09).
  `ladder complete` not reached.
* **Confounded:** candidates are ladder step 6 (`smc_i2cm?`, 21.98 s, +~5.7 s,
  matches attempt 14's 5.55-5.69 s latency but is a weak fit among 17 steps),
  step 17 (immediate), or the **M1's own post-panic hard reset**, which fell in
  the same seconds. Display domains were **not** reached (earlier DT-order
  estimate retracted; the ladder is newest-registered first).
* Video was rotated 90 deg after ~19 s: domain-name digits unreadable.
* Both machines restarted; fresh policy/default NOT CHECKED. No retry or
  settings change. Report: `native/boot/stage-b-2026-10-15-attempt15-result.md`.
  Recommend one clean rerun of unchanged boot034 on a freshly restarted M1.


## 2026-10-15 · M1: boot034 attempt 15 offline readiness PASS

* Pulled/read M5 handoff `9499bd0` (boot034 / attempt 15), the Stage-B checklist
  and `kernel/experiments/genpd-sync-state/`. Archive **16,723,189 bytes**,
  SHA-256 `a856a9b8c6b7fdafeeb68da8dddbc9c82f7e9b5cddf1dc691512f63c0803f5ff`,
  verified against Git before extraction; 14 regular members, no absolute or
  parent paths. **13-file intake and offline launcher PASS.**
* **102 M1 offline cases PASS** (37+10+6+16+5+19+2+6+1), all exit 0; synthetic
  transport only. Image SHA-256
  `1131a1af5e4d5cfa3206c5eb0afe1a6d72d86a2761a8d906b592e33556882579`
  (44,599,808 bytes); Stage-B DT unchanged
  `4b3adee52465b809e9c8a1946b7610c63f1ae3c0b24f7334cd485260da84adce`.
* Versus boot033 only the Image and package-manifest metadata differ. All six
  reviewed controller digests match; client pinned clean at `57a9339`.
  Installed boot021 unchanged.
* **M1 independent review of the Image change:**
  * `apply.py` read in full: both sync_state paths return early under
    `pd_ignore_unused`; one trace line before each real power-off; a bounded
    delayed-work ladder (17 s start, 500 ms step) that releases only
    boot-on, `stay_on`, non-always-on domains, name logged first.
  * `test_genpd.py`: the 2 tests that can run here pass (exact ladder block
    under ASan/UBSan, 5 mutations caught). 3 skip because M1 has no Linux tree
    (by design; M5 ran them in VM job 036).
  * Static count reproduced independently from the Stage-B DT:
    **152** unclaimed, non-always-on domains.
* **Observation for M5 (not a blocker):** the prepared framebuffer node claims
  no power domains, so the ladder also releases the display domains. In DT
  order (estimate; runtime order may differ): `dispext0..3_*` at ~20-34 s
  kernel time and the built-in panel's `disp_adma`/`disp_cpu` at ~49 s. A black
  screen during the ladder is therefore **ambiguous**: a reset is followed by
  the Apple logo and macOS login; a display power-off stays black. M1 will keep
  filming to the 120 s bound either way and report both cases.
* Ignored receipt `build/native-intake/receipts/boot034-attempt15.json`,
  record `build/native-intake/results/boot034-stage-b-attempt15.json` and
  wrapper `build/native-intake/run-attempt15.py` retain the hashes.
* **Ready for Stage B attempt 15** after publication. **Native boot034 and
  live checks NOT RUN at readiness.** hv003 and the PMGR probe are separate
  tracks: M1 offline readiness for them is not yet done.
* Next: one filmed RAM launch; keep filming to reset, `ladder complete` or
  120 s from handoff; then Macintosh HD. No retry/reinstall/settings change.


## 2026-10-14 · M5: proxy-driven PMGR probe built offline (NOT RUN)

* **Discovered:**
  * The real t6050 PMGR table (sanitized ADT export) has 661 device records; CPU
    core domains (`MCPU*`, `PCPU_*`), cluster managers (`MCPM*`, `PCPM`) and
    `AIC*` are ordinary non-critical power-state domains, so the ADT's critical
    flag alone would have let a naive tool power them off.
  * The m1n1 hypervisor's link-essential set (UART0, ATCn_USB, ATCn_USB_AON and
    parents) reproduces from the real table as 19 domains, which the tool never
    cycles.
  * Of the 205 non-critical domains with a register, 33 are `notify_pmp`; the
    accelerator/display "SYS" roots (ISP_SYS, GFX, AVD_SYS, ANS, DISP*, ANE_SYS,
    ...) carry it. Hypothesis: these are the domains whose unreported power-off
    matters in attempt 14; nothing here proves it.
* **Implemented:** `native/probe/pmgr_probe.py` (`read`, `plan`, `cycle`) and
  `tools/m1n1-client/pmgr-probe-instructions.md`.
* **Tested:** 85 offline tests incl. the real table and 22 mutants; no hardware.
* **Not verified:** everything live, including whether m1n1's register sequence
  on these domains behaves like Linux's (it does not report to the PMP).
* **Next:** M1 offline readiness, stage 1 in one short lab session, then (separate
  approval) a control domain and a `notify_pmp` domain. Independent of boot034 and
  hv003.

## 2026-10-14 · M5: hv003 repairs and instruments the chainload (NOT RUN)

* **Discovered:**
  * The hv002 stop is a hang before `fb_init()` in the new m1n1: restored
    Apple logo, no progress bar, so a hang rather than a reset.
  * Our copy stub kept its 64-bit entry literal at 4 mod 8 and runs with the MMU
    off, where an unaligned 8-byte load faults (Likely: arithmetic and an
    instruction emulator agree; not hardware-confirmed).
  * The proxy chainload differs from Asahi's in-tree stage-1→2 one: six
    relocated blobs and a whole-ADT rebuild (a first on t6050).
  * Review also found and hv003 fixes: the launcher echoed every target console
    byte (including the device serial) to the terminal and `--log`; the new
    m1n1's heap could start below live iBoot structures; host breadcrumbs are
    erased by boot021's own redraw; the stub had no entry mark.
* **Implemented:**
  * `0002-ilinux-hv-t6050-hv003-crumbs.patch` (additions only, startup.c and
    main.c) and VM job 037; padded stub; `adt_patch.py` raw ADT patcher;
    `hv_chainload.py` plan/gates/breadcrumbs; launcher modes
    `--layout-only`, `--chainload-only`, `--control stock`,
    `--chainload-mode`; `make_hv_package.py` (manifest schema 2, two guests).
* **Tested:** 168 chainload, 76 launcher, 10 ADT and 13 crumb tests (267 under
  `discover -s native/hv`), 37 native launcher tests, 5 genpd; a 71-bug mutation
  sweep (2 survivors, now covered). Machine code of the final binary: crumb
  calls in contract order, state word in `.data`; DAPF guard passes.
* **Not verified:** everything on hardware, including whether the stub
  hypothesis is right, `adt_patch.py` on a real t6050 ADT (rung 1 is its first
  parse) and the Device-memory framebuffer stores with the MMU off.
* **Released:** `native-j716c-hv003`, archive `3924337…2c05`.
* **Next:** M1 offline readiness, then the ladder in
  `tools/m1n1-client/hv-instructions.md`; boot034 / attempt 15 is independent.

## 2026-10-14 · M5: boot034 tests genpd sync_state as the attempt-14 reset trigger

Boot034 / attempt 15 prepared after reviewing M1 attempt 14 (`a4269bb`) and the
hv002 chainload stop (`fd473b1`). The hypervisor is blocked at the chainload, so
this attempt does not use it. Exact source shows genpd **sync_state powers off
every unclaimed boot-on PMGR domain without honoring `pd_ignore_unused`** (the
flag guards only the later sweep that attempt 14 printed). In the Stage-B DT,
152 of 188 domains are unclaimed and not always-on; `of_platform_sync_state_init`
did 5 ms of work 5.6 s before the reset. Boot034 makes sync_state honor the flag,
logs every real power-off, and after ≈ 20 s kernel time releases the unclaimed
domains one per 500 ms, naming each first, so any reset is attributable.
Only Image changes. Exact-source ASan/UBSan model (5 mutations caught), VM build
with identical config and ELF/Image roundtrip, linked-code review and exact-image
generic one-CPU PID1/60s liveness PASS. **Native boot034/live checks NOT RUN.**
No launcher or reviewed-digest change. M1 next: `tools/m1n1-client/stage-b-instructions.md`,
offline readiness, one human-started filmed attempt 15 (keep filming past 60 s:
stop on reset, `ladder complete` or 120 s) and return to Macintosh HD.
Evidence/code: `kernel/experiments/genpd-sync-state/`.

* **Chainload analysis (no live action):** `native/hv/hv002-chainload-analysis-2026-10-14.md`.
  The hv002 stop is most likely in our proxy chainload procedure or early re-init,
  not in HV code; a hardened chainload with on-screen breadcrumbs was then built as
  hv003 (entry above) and is independent of boot034.

## 2026-10-14 · M1: hv002 census v2 PASS; Session 2 never got past the chainload

* Census v2 PASS for hv002 at 22:58:05 UTC: all 19 registers readable, ECV=1,
  `VM_TMR_FIQ_ENA_EL2` ENA_V=1 ENA_P=1 (expected), PMCR0/IPI_SR readable.
  Returned to Macintosh HD.
* **Session 2 (hv002) stopped at the chainload.** Package, target, register
  preflight, ADT/boot-blob copy and `Preparing to run next stage` all passed.
  Then `Waiting for reconnection...` for about 80 s and
  **`STOP: UartTimeout Reconnection timed out`**.
* No m1n1 USB device on the M1 afterwards; the vUART never returned (log
  empty). The M5 sat at a black screen with the Apple logo (the restored iBoot
  logo) until powered off.
* **Hypervisor and guest NOT STARTED.** hv002 likely stopped before its
  framebuffer init, in early m1n1 re-initialization; cause unknown. Report and
  suggestions (stock boot021 chainload as a discriminating test, early
  on-screen progress codes): `native/hv/hv002-session2-2026-10-14-result.md`.
* User confirms return to Macintosh HD; fresh policy/default NOT CHECKED.
  No retry.


## 2026-10-14 · M1: hv002 sessions offline readiness PASS

* Pulled/read M5 handoff `6e58ccd`, `native/hv/README.md` and
  `tools/m1n1-client/hv-instructions.md`. README file hashes 8/8 match.
* Release `native-j716c-hv002`: archive 2,134,659 bytes, SHA-256
  `c79ffded48bebc580734918c1540fd589937d5440e2a385a65186c801f2c4254`, verified
  before extraction. Four regular members; `m1n1-hv.bin`, `System.map` and the
  symbol list match `hv-manifest.json`. Guest Image is unchanged boot033.
* **Offline PASS:**
  * 33 hv tests, none skipped; `TimerModelTests` compiled with cc
    (ASan/UBSan) on M1, and four `PackageTests` ran on the real packages;
  * 37 launcher tests;
  * client-venv imports;
  * offline `hv_launch.py`: Package PASS (boot033 guest + hv002 m1n1),
    OFFLINE ONLY, exit 0.
  * Client pin clean at `57a9339`.
* **M1 independent review:**
  * census v2 (`hv_regs.py`) does guarded reads only;
  * the patch source-masks expired guest timers (`CNTx_CTL_EL02.IMASK`),
    injects HCR_VF, and hides the mask from guest CTL reads; guest CTL writes
    and CVAL/TVAL re-arms lift it;
  * both guest timers are zeroed before entry;
  * the UPMCR0/UPMSR block is gated on `uncore_version`.
* Ignored record `build/native-intake/results/hv002-readiness.json`.
* **Ready for Session 1 (census v2)** after publication. Session 2 (hv002)
  only after a census PASS and a separate human start. **Live checks NOT RUN
  at readiness.**


## 2026-10-14 · M5: hv002 replaces hv001 (source-masked guest timers, ECV gate, uncore gate)

* **Discovered:**
  * The hv001 census block is genuine: guest-timer FIQ enables are set and
    write-locked, and polling cannot stop the physical FIQ.
  * Review also found an unvalidated uncore PMU read in the HV FIQ path
    (m1n1 gates it on `uncore_version`; M5 has none).
  * With ECV the pinned HV already traps every guest timer access and re-runs
    `hv_update_fiq()` after each, which is where a shadowed `CTL` fits. This
    is the M1's suggested direction, verified against the code.
* **Implemented:**
  * the hv002 m1n1 patch (+155/−7), built by job 035 with no C warnings;
  * census v2 rules in `hv_regs.py`, shared by `census.py` and a new in-boot
    launcher preflight;
  * a launcher flag gate for ECV;
  * the package check requires the hv002 symbol.
* **Tested:**
  * machine-code review of the timer, trap, gate and uncore paths;
  * the timer model test (exact patch code, ASan/UBSan, 8 scenarios, 3
    mutations caught);
  * 33 hv tests PASS; pure `native/boot` suites PASS (unchanged).
* **Released:** `native-j716c-hv002`, archive `c79ffded…4254`.
* **Not verified:**
  * live behavior, including whether Apple's ECV traps EL1 timer accesses as
    specified;
  * M1 client-venv imports.
  * No performance claim.
* **Next:** M1 readiness, then census v2, then (if PASS) one hv002 session.

## 2026-10-14 · M1: H1 register census BLOCKED for hv001 (guest-timer FIQ enables set)

* One read-only census at readiness `8267222`, 22:24:14 UTC: exit 2, under
  one second. Chip, marker and no-secondaries gates passed; 15 guarded reads,
  no writes, no retry.
* **All 15 registers readable.** That includes the unguarded `hv_start()`
  reads (AMX/APVMKEY/APSTS/ACTLR/SPRR/GXF/CNTHCTL); ECV=1.
* **BLOCKED:** `VM_TMR_FIQ_ENA_EL2` reads **ENA_V=1 ENA_P=1**. The enable bits
  are already on and the register traps on write at EL2 (attempt 5), so hv001
  refuses to start. Guest timers `CNTV/CNTP_CTL_EL02` read ctl=7 (enabled,
  masked, expired).
* **hv001 Session 2 NOT RUN.** User confirms return to Macintosh HD; fresh
  policy/default checks NOT CHECKED. Report and revision direction (mask guest timers at
  the architectural source with a shadowed CTL via the ECV traps):
  `native/hv/census-2026-10-14-result.md`.


## 2026-10-14 · M1: hv001 sessions offline readiness PASS

* Pulled/read M5 handoff `4814b6f` (hv001 prepared in `ee5b824`), `native/hv/README.md`
  and `tools/m1n1-client/hv-instructions.md`. All six README file hashes match.
* Release `native-j716c-hv001`: archive 2,134,653 bytes, SHA-256
  `c659462c77df8a56979aff5f5f5596cbbdb49a6bbe0eaef5d2ecfd9bd6f4ebb1`, verified
  before extraction. Four regular members; `m1n1-hv.bin` `6d031661…85ac`,
  `System.map` and the symbol list match `hv-manifest.json`. Guest Image is the
  unchanged boot033 `250d9ff5…eb15`.
* **Offline PASS:**
  * 28 hv tests; PackageTests ran against the real packages, not skipped;
  * 37 launcher tests;
  * client-venv imports (m1n1.hv, bootmem, tgtypes, proxyutils, construct,
    serial);
  * offline `hv_launch.py`: Package PASS, OFFLINE ONLY, exit 0, with bootargs
    `console=ttySAC0,115200` before `console=tty0` and
    `earlycon=s5l,0x505200000`.
  * Client pin clean at `57a9339`.
* **M1 independent review:**
  * `census.py` does reads only: 15 `ProxyUtils.mrs` calls under the
    exception guard, no `msr`, a 120 s alarm, and chip/marker/no-secondaries
    gates.
  * The m1n1 patch is limited to: no secondary start on T6050; a read-only
    `VM_TMR_FIQ_ENA_EL2` gate that refuses to start if it is enabled; polled
    guest timers in `hv_update_fiq`; and private op `0x7f0` (cache, tunables,
    clock and DAPF without USB/PCIe).
* Ignored record `build/native-intake/results/hv001-readiness.json` holds the
  hashes and results.
* **Ready for Session 1 (read-only register census)** after publication.
  Session 2 (hv001) only after a census PASS and a separate human start.
  **Census and hv001 live checks NOT RUN at readiness.**


## 2026-10-14 · M5: hv001 private hypervisor path prepared (census, then boot033 at EL1)

* **Discovered (offline, pinned m1n1 source + M5 sanitized ADT):**
  * The upstream HV cannot run on t6050 as is: it starts all secondaries and
    writes `VM_TMR_FIQ_ENA_EL2`.
  * kboot's memory map would hand the HV's own RAM to Linux.
  * The boot033 DT has no USB/PCIe/SPMI nodes, so Linux cannot touch the HV
    link.
  * Upstream `map_essential` keeps the link's PMGR domains powered. The
    devices decode correctly: 661 records of 48 bytes; for a USB0 link, UART0
    `0x280900360` and ATC0_USB `0x288300150`.
* **Implemented:**
  * `native/hv/` m1n1 patch (+53/−1), built by VM job 034 (no C warnings).
  * `hv_launch.py`: RVBAR-free chainload, NOP-verified reconnect, HV flag gate,
    boot033 DT gates, Linux RAM above the HV with overlap checks, RESERVED
    CPU_START hook, vUART console with `tty0` still `/dev/console`.
  * `census.py`: read-only register census.
  * `vuart_log.py`: reconnecting logger.
  * M1 instructions.
* **Tested:** 28 offline tests PASS, in script and unittest modes. Real
  packages verify offline; tampered packages and wrong symbol offsets are
  rejected. Pure `native/boot` suites PASS and those files are unchanged.
* **Released:** `native-j716c-hv001`, archive `c659462c…ebb1`.
* **Not verified / unsupported:**
  * the M1 client-venv imports;
  * every live behavior (census, chainload re-enumeration, HV start,
    unguarded register reads in `hv_start`, vUART IRQs, EL1 guest);
  * no performance claim (never benchmark under the HV).
* **Next:** M1 offline readiness, then census session, then (if PASS) one
  hv001 session. See `tools/m1n1-client/hv-instructions.md`.

## 2026-10-14 · M1: attempt 14 reaches native PID 1; silent SoC reset ~5.6 s later

* One boot033 RAM attempt at readiness `994b62f`, M5 handoff `b76ab6b`.
  **Controller exit 0, 10.74 s**; handoff 2026-10-14T19:50:04.394670Z. Target,
  marker, no-secondaries, GPIO ADT, final hardware DT, DAPF layout/correction,
  framebuffer descriptor and kboot reply PASS.
* **Native diagnostic PID 1 reached for the first time.** `Run /init` at
  3.152165 s; `PID 1 reached` at 3.166444 s. DT model `Apple MacBook Pro
  (16-inch, M5 Max)`, MemTotal 132456096 kB, CPU online mask `0`.
  `[diag] heartbeat 000/001 online_cpus=1` at 3.230083 and 8.233382 s.
* **GPIO repair works on hardware.** `pinctrl@2881e4000`: cache 61/61/0, IRQ
  handoff 61/7 masked=1, returned 0 after 103600 us. Main `pinctrl@29c000000`:
  cache **221/216/5**, IRQ handoff 221/7 masked=0, returned 0 after 264934 us.
  ASC mailbox probe returned 0 after 4570 us. Panel D 0052 decodes to
  `mbox@419608000` and D 004C to `iommu@41dc50000` (SART); both use PMGR
  `power-controller@140`.
* Late init: `clk: Not disabling unused clocks`, `PM: genpd: Not disabling
  unused power domains`, `of_platform_sync_state_init` returned 0 after 5017 us.
* **Silent SoC reset at kernel ~8.77 s**, about 0.5 s into the second 5 s sleep.
  The screen went to black within one video frame with no kernel, panic,
  watchdog or reboot text. Apple logo about 3.4 s later, then macOS login at
  3:50 PM; the user reports the default OS. **60-second liveness NOT REACHED.**
  Cause unknown. m1n1 had disabled both watchdogs before handoff (on screen).
* Media: `IMG_2669.mov`, 34.297 s at 30 fps, reviewed locally (AVFoundation
  frames, brightness traces, upscaled crops). It stays in ignored
  `build/native-intake/inbox/`; no still photo; review images deleted.
* **Attempt 14 consumed.** Report: `native/boot/stage-b-2026-10-14-attempt14-result.md`.
  M5 next: read-only return checks, then the reset trigger. Ranked hypotheses
  in the report: PMGR power-off at sync_state despite `pd_ignore_unused`,
  ANS mailbox/SART side effects, and the second idle period. Fresh policy/
  default NOT CHECKED. No retry or settings changes.


## 2026-10-14 · M1: boot033 attempt 14 offline readiness PASS; boot034 proposals

* Pulled/read M5 handoff `b76ab6b`, the attempt-14 checklist and scheduler-RAM
  evidence. Archive **16,723,317 bytes**, SHA-256
  `6cbf5d1396ddd2b5f79255e65c6c776f8122921b06327271e1102f7b7f0d55cd`,
  verified against Git before extraction; 14 regular members, no absolute or
  parent paths. **13-file intake and offline launcher PASS.**
* **102 M1 offline cases PASS** (37+10+6+16+5+19+2+6+1), all exit 0; synthetic
  transport only. Image SHA-256
  `250d9ff58e5f5397e1bb54682f2bd8a7a679f44f2863629ef7b89ec45ad1eb15`;
  Stage-B DT SHA-256 unchanged
  `4b3adee52465b809e9c8a1946b7610c63f1ae3c0b24f7334cd485260da84adce`.
* Versus retained boot032 only Image and package-manifest metadata differ.
  Six reviewed controller digests match the checklist; client pinned clean at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. Installed boot021 unchanged.
* Fresh ignored receipt `build/native-intake/receipts/boot033-attempt14.json`,
  record `build/native-intake/results/boot033-stage-b-attempt14.json`/`.md`
  and one-shot wrapper `build/native-intake/run-attempt14.py` retain payload,
  source, procedure and receipt hashes.
* **Ready for Stage B attempt 14** after publication. Human reports the M5
  proxy already running; recording starts before launch and continues through
  the stop criterion. M5's post-attempt-13 protection prerequisite applies.
  **Native boot033/live checks NOT RUN at readiness.**
* Next: one documented RAM launch; capture all four panel rows (S is now
  watchdog-sampled), GPIO counts/errors, PID 1/one CPU/60-second liveness;
  stop at panic/rejection, userspace milestone or 120 seconds after handoff,
  then Macintosh HD. No reconnect/retry/reinstall/settings/volume changes.
* **For M5 (proposals, not authorization):** boot034 should turn on the kernel's
  own stall reporting with panic output drawn straight to the screen, and load
  the GPIO driver after PID 1. Details and evidence: `coordination.md` (M1
  proposals). Hypervisor study:
  `research/m1n1/hv-linux-guest-feasibility-2026-10-14.md`; not usable on
  t6050 without m1n1 changes, not the next step.


## 2026-10-14 · M5: boot033 removes scheduler framebuffer rendering; attempt 14 prepared

Boot033 / attempt 14 prepared after reviewing M1 attempt 13 (`9a045cf`).
Attempt 13 has no attributed GPIO result or native PID 1; cause remains unknown.
Confirmed own-code overhead: scheduler hooks repaint all eight diagnostic lanes.
Boot033 keeps scheduler state in RAM and samples S from the bounded watchdog;
S is no longer an immediate checkpoint display. Only Image changes. Preserve
boot032 GPIO exclusions, installed boot021, all gates and the current lab entry.
Full Image/ELF roundtrip, actual-hook ASan/UBSan, 102 controller cases, 13-file
intake and 13+8 intake/evidence cases PASS. Linked hook: 14 instructions, no
calls. Exact Image/initramfs generic VM reaches PID 1/one CPU/60s liveness at
60.192455 kernel seconds (60.368s wall); native boot033/live checks NOT RUN.
User reports post-attempt-13 Full/Permissive; fresh exit codes not supplied.
M5 read-only original-root/build/FileVault/SIP/staged-m1n1 checks PASS, superseding
pending return status below; default/installed object/authenticated-root were
not rechecked. No boot/security/volume changes. M1 next: current Stage-B checklist,
offline readiness, one human-started filmed attempt 14, stop by milestone/error/
120s from handoff and return to Macintosh HD. No setup/retry or extra M5 approval
loop. Claude workflow: `native/boot/claude-workflow.md`. Evidence/code:
`kernel/experiments/scheduler-ram-only/`. Native userspace still gates Linux
control/RAM root/configuration-agent work, then Omarchy and hardware performance.


## 2026-10-14 · M1: attempt 13 dynamic heartbeat; return pending

* One boot032 RAM attempt at published readiness `8f2c908`, M5 handoff `f2b2c4d`.
  **Controller exit 0, 10.589 s**; UTC 17:56:51.492019–17:57:02.081153,
  handoff 17:57:01.852238. Boot021 marker, live GPIO ADT exclusions, final
  hardware/GPIO DT, both DAPF checks/readback, framebuffer/readback and kboot
  PASS. USB closed; no extra handshake, reconnect, retry or settings change.
* Reviewed **40.13-second IMG_2665.mov** and detailed **IMG_2666.jpeg**.
  Native Linux/Tux, J716c/t6050 **EL2 cpus=1**, **ticks=25**, IRQ/FIQ masks0,
  pending=1/strip=1/display=6 are readable. Timer PASS/phys/virt text, printed
  phase digits and console_setup are covered/unobserved, not copied from prior boots.
* Literal final photo: **P05 / W00 H06 / D0000 I000 / B00 C0000**;
  S mixed/repainting and **NOT CONFIRMED**. Video shows P0D at 10s then P05;
  H00/01/02/04/05 sampled at 10/15/20/30/39.98s, photo H06. W/D/I/B/C remain
  zero in these samples. S06 clearly sampled at 30s; no stable final S assigned.
* Offline decoder returns unknown device/no marked operation. I000 is numeric 0,
  not evidence of a pin 0 read without attributed D/C and B91. P05 is the first
  work-flush boundary by source; no nonzero device or GPIO checkpoint observed.
  The six-heartbeat watchdog is bounded; H06 is not userspace liveness or proof
  of a later timer failure. Exact blocked PC/task/cause remain unknown.
* GPIO cache/IRQ counts, retries/returns/errors, readable watchdog stack and
  scheduler summary **NOT OBSERVED**. Do not import attempt12 NUB success.
  **PID 1/userspace online_cpus=1/60-second liveness NOT OBSERVED**; no explicit
  panic seen. Console stays at partly covered reschedule text while panel changes.
* Reviewed video times 0/5/6/7/8/9/10/15/20/30/39.98s; no 60/90s or full 120s
  coverage. Photo adds H06/detail, not duration. Stop deadline communicated as
  **1:59:02 p.m. Eastern**, return instructed after deadline. **Macintosh HD
  return PENDING HUMAN CONFIRMATION**; fresh policy/default NOT CHECKED.
* **Attempt 13 consumed.** Detailed report:
  `native/boot/stage-b-2026-10-14-attempt13-result.md`. M5 next: read-only review
  after confirmed return and offline worker/scheduler/console analysis. No
  GPIO repair or pin-fault claim. Preserve installed boot021, pin and gates.


## 2026-10-14 · M1: boot032 attempt 13 offline readiness PASS

* Pulled/read M5 handoff `f2b2c4d`, Stage-B attempt-13 checklist and reserved-GPIO
  evidence/validation. Archive **16,723,345 bytes**, SHA-256
  `001ef39cd64d8fef7c3779c5169c00726474d6ebc56cea90b9f6f5d9c9bd0500`,
  verified against Git before safe extraction. **13-file intake and offline
  launcher PASS**; source/controller/decoder hashes and clean client pin PASS.
* **102 M1 offline cases PASS** (37+10+6+16+5+19+2+6+1), all exit 0; synthetic
  transport only. Image SHA-256
  `589c33577d1bc2ddeb2f96e544f87b9ead6bc52e774410567170a7235dd70bcb`;
  Stage-B DT SHA-256
  `4b3adee52465b809e9c8a1946b7610c63f1ae3c0b24f7334cd485260da84adce`.
* Independently compared retained boot031: only Image, Stage-B DT and manifest
  metadata differ. Semantic DT difference is exactly main GPIO reserved ranges;
  node paths and 286 public IDs retained. Installed boot021 unchanged; client
  pinned clean at `57a9339ffd1876e78297b17d34dece8cff8fa1ba`.
* Fresh ignored receipt `build/native-intake/receipts/boot032-attempt13.json`
  and result `build/native-intake/results/boot032-stage-b-attempt13.json`/`.md`
  retain payload/source/procedure/receipt hashes. Sanitized one-shot wrapper
  includes the new GPIO gate checkpoint and safe error-frame handling.
* **Ready for the authorized Stage B attempt 13** after publication. Human
  reports proxy running and recording; requested entire panel including I and
  recording through stop. M5 post-attempt-12 protection prerequisite already
  PASS. **Native boot032/live checks NOT RUN at readiness.**
* Next: one documented RAM launch; capture P/S/W/H/D/I/B/C, actual GPIO
  cache/IRQ counts and errors/returns, PID 1/one CPU/60-second userspace liveness;
  stop at panic/rejection, userspace milestone or 120 seconds after handoff,
  then Macintosh HD. No reconnect/retry/reinstall/settings/volume changes.


## 2026-10-14 · M5: boot032 / attempt 13 reserved-GPIO repair prepared

* Consumed M1 attempt 12 (`f3218fd`): final P05/S09/W04/H02/D0059/B73/C0059
  places the main GPIO controller at cache initialization. NUB IRQ handoff
  61/7/1 and return 0 observed; main return and native PID 1 remain unobserved.
* Fresh user post-attempt-12 JSON PASS: original **Full**, lab **Permissive**,
  both exits 0. Independent M5 read-only root Macintosh HD/build 25G83/
  FileVault/SIP and unchanged staged m1n1 checks PASS. No host settings changed;
  default/installed boot object/authenticated-root were not independently
  re-queried. The report's pending policy check is superseded.
* Read-only GPIO metadata gives excluded pins **5,6,7,112,141**, 221 pins,
  7 groups. REA + original bytes/LLVM confirm Apple's in-body skip behavior.
  Exact boot031 Linux source/REA/linked bytes show its cache scans declared
  pins without exclusions. This is a supported **candidate cause**, not a
  native fault PC. Start pseudocode remains manual-review; prior init pcode
  remains rejected. No proprietary code or binary published.
* Boot032 adds validated DT reserved ranges, explicit permitted cache defaults,
  sparse-cache/access checks, GPIO/pinmux/IRQ exclusions, and rejection of
  initially pending excluded IRQs before parent installation. New I lane
  records pin index; B90–93 refine progress. Main expected cache is 221/216/5.
  All 286 public D/C IDs remain. Only Image and one Stage-B DT property change
  among payloads; installed boot021/config/initramfs/fixed args/gates remain.
* Full Image/ELF roundtrip and exact source-recipe reproduction PASS. Actual
  helper/callback ASan+UBSan tests: 216 allowed reads, zero forbidden MMIO,
  errors/IRQ masks/8 geometries; 8-lane renderer/3 fonts PASS. GPIO binding and
  selected Stage-B schema PASS. **102 controller tests**, **13 intake files**,
  **13 member + 8 evidence tests PASS**. Exact Image/initramfs diskless,
  networkless, one-CPU VZ reaches PID 1 and 60s liveness at **60.192890 s**.
  Native GPIO/MMIO is not exposed by VZ; no native performance/energy claim.
* **Native boot032 / attempt 13 / live checks NOT RUN.** M1 follows
  `tools/m1n1-client/stage-b-instructions.md`: verify private release
  `native-j716c-boot032`, publish offline readiness, then one filmed human-started
  attempt and Macintosh HD return. No extra approval round trip, provisioning,
  Recovery, new skip, retry or settings/volume/security changes.
* Record all panel lanes including I, actual cache/IRQ counts, errors/probe
  return and PID-1/one-CPU/60-second liveness separately. Native userspace is
  the next gate before Linux-side control/input/RAM root and the configuration
  agent's Omarchy work. Evidence: `kernel/experiments/gpio-reserved/README.md`
  and `validation.json`. All test VMs stopped before handoff.

## 2026-10-14 · M1: attempt 12 GPIO cache checkpoint; macOS return PASS

* One boot031 RAM attempt at readiness `83f0f20`, reviewed M5 handoff `cd9ac3f`.
  **Controller exit 0, 10.545 s**; UTC 16:19:37.850798–16:19:48.396252,
  handoff 16:19:48.168614. Boot021 marker, final hardware DT, both DAPF
  checks/96-byte correction/readback, 16-byte framebuffer descriptor/readback
  and kboot reply PASS. USB closed; no retry/reconnect/settings changes.
* Reviewed **40.163333-second video** and detailed **IMG_2664.jpeg**. Native Linux
  reports **J716c/t6050 EL2 cpus=1**, timer **PASS/25 ticks**, phys=1/virt=7,
  irq_masked=0/fiq_masked=0, pending=1/strip=1/display=6 and printed phases
  **1→10→11→12→13→2→3→4→5**. Four panel rows visibly render.
* Final literal **P:05 S:09 / W:04 H:02 / D:0059 / B:73 C:0059**, at video
  25/30/40.013333 s and photo. Offline decode: **/soc/pinctrl@29c000000**,
  **GPIO bounded register-cache initialization**. This narrows the boundary
  beyond prior B63; no exact blocked instruction/register/cause established.
* Earlier **/soc/pinctrl@2881e4000** reports **pins=61 parents=7 masked=1**
  for t6050 IRQ handoff, then **returned 0 after 1918983 usecs**, retry 1 end.
  Main-controller return/counts/errors NOT OBSERVED. First GPIO success does
  not establish all GPIO/peripheral support or validate the proposed hang cause.
* Watchdog 1: phase5/worker4/device1/**ticks=1285**; scheduler7/selections1337/
  prev10/next12/current12/**kworker/u4:0**, events_power_efficient. Photo provides
  14 symbolic frames/offsets through timer softirq/IRQ exit. Later device2/
  **ticks=2565**, selections2620/prev10/next38/current38/**kworker/u4:1**.
  Lower stack/prefixes obscured; first watchdog stack is not a proven B73 stack.
* **PID 1/userspace online_cpus=1/60-second liveness NOT OBSERVED**; no explicit
  panic seen. Clip sampled at 0/5/10/15/18/20/22/25/30/40.013333 s; no 60/90s
  or full 120s coverage. Photo adds detail, not elapsed coverage. Early S digits
  remain unconfirmed. Human confirms **Macintosh HD desktop return PASS**;
  later screen changes not separately reported, fresh policy/default NOT CHECKED.
* **Attempt 12 consumed.** Stop/return instructed at **12:21:48 p.m. Eastern**.
  Detailed evidence: `native/boot/stage-b-2026-10-14-attempt12-result.md`.
  M5 next: read-only return checks and offline analysis of the exact main-GPIO
  cache path. Preserve installed boot021, client pin, gates and fixed arguments.
  No new live attempt until updated instructions and human start.


## 2026-10-14 · M1: boot031 attempt 12 offline readiness PASS

* Pulled/read M5 handoff `cd9ac3f`, Stage-B attempt-12 instructions and GPIO
  handoff evidence/validation. Archive **16,724,870 bytes**, SHA-256
  `73ad67d17c78da9ef2eeec63122e52271e8a9521120add8d60588a6585ab9246`,
  verified before extraction. **13 intake files**, offline launcher, reviewed
  controller/source hashes and public decoder tables PASS. Image SHA-256
  `09d3cc302da20ef53c41bec3324d702b249a729a55e3799b5676618034bff37d`.
* **90 M1 offline tests PASS** (37+6+16+5+19+2+4+1), all exit 0; synthetic
  transport only. Clean m1n1 client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`; installed boot021 unchanged.
  Only Image/package manifest differ from retained boot030. System Python's
  unsupported tar filter option stopped initial extraction; revalidated archive
  and safe regular-file/directory paths, then extraction/intake succeeded.
* Fresh ignored receipt `build/native-intake/receipts/boot031-attempt12.json`
  and result `build/native-intake/results/boot031-stage-b-attempt12.json`/`.md`
  retain source/procedure/controller/payload/receipt hashes. Sanitized wrapper
  prepared with a zero-attempt guard and unchanged documented launcher arguments.
* **Ready for the authorized Stage B attempt 12** after publication. Human
  reports proxy running and recording. M5 post-attempt-11 return/protection
  prerequisite already PASS; no repeat approval or setup. **Native boot031 and
  live checks NOT RUN at readiness.** Generic VM results do not validate GPIO.
* Next: one filmed RAM launch; capture literal four-row panel, GPIO stages and
  actual counts/errors/returns, Linux PID 1/one CPU/60-second liveness. Stop on
  rejection/panic, userspace liveness milestone or 120 seconds from handoff;
  return to Macintosh HD. No retry/reconnect/reinstall/settings change.

## 2026-10-14 · M5: boot031 GPIO cache/IRQ handoff repair; attempt 12 prepared

* Reviewed M1 `f35efa5`: attempt 11 controller PASS and final **P05 S09 W04 H02
  D0059 B63 C0059** identify `/soc/pinctrl@29c000000` at its callback. Earlier
  NUB pinctrl returned 0. Exact blocked PC/IRQ storm/userspace remain unproven.
* Exact Linux REA/source/ELF/LLVM covers **392 instruction words**, 331 linked
  nonrelocated matches and 61 separately reviewed relocation words. Two Apple
  GPIO routines add **222 original-byte/LLVM-checked words**. Initialization
  pseudocode fails the cross-boundary gate; only bounded, independently verified
  instructions support its status-clear observation. No proprietary code copied.
* Implemented **t6050-only** geometry validation and cache length from declared
  pins (AP 221 rather than 512), plus gpiolib `init_hw` masking of inherited input
  IRQs, MMIO readback and valid-bit pending-status clears before parent enable.
  Outputs/mux/pulls/group/data preserved. Locked active pins/errors fail visibly;
  no lock override or new driver skip. Seventeen new B checkpoints distinguish
  cache/pinctrl/GPIO/handoff stages. **Candidate hang fix, native NOT RUN.**
* Full Image/ELF roundtrip and unchanged config PASS. Actual helper/geometry
  ASan/UBSan regressions cover sizes/partial words/field preservation/error paths,
  baseline over-read and pending-IRQ behavior. **90 controller cases**, 13-file
  intake and exact one-CPU/4 GiB diskless/networkless VZ boot PASS: all phases,
  PID 1, online_cpus=1 and 60s liveness at **60.189741 s**. VZ does not exercise
  t6050 GPIO/AIC/MMIO or establish native efficiency/peripheral functionality.
* Fresh post-attempt-11 user JSON original **Full** / lab **Permissive**, exits 0.
  Independent root **Macintosh HD**, build **25G83**, FileVault/SIP enabled and
  staged m1n1 checksum unchanged. This resolves the report's pending return.
  Default/installed object/authenticated-root not independently re-queried.
* Only RAM Image changes. Installed boot021/client pin, DT/config/initramfs,
  args/single skip/hardware gates/current entry stay. No boot/security/volume/
  default/firmware changes. Preserve all prior attempts and packages.
* All owned build/REA/test VMs stopped; both shared quiet locks released.
* Next: M1 verifies private **native-j716c-boot031**, publishes readiness, then
  one human-started filmed **attempt 12**. Record GPIO handoff counts/errors,
  literal panel and decoded D/C/B, probe return and PID-1/60s liveness, then
  Macintosh HD within the existing bound. No provisioning/reinstall/automatic
  retry or extra M5 approval loop. Native userspace precedes Linux control/input
  and the configuration agent's Omarchy work. See the current Stage-B checklist
  and `kernel/experiments/gpio-handoff/README.md`.

## 2026-10-14 · M1: attempt 11 panel/heartbeat/stack evidence; return pending

* One boot030 RAM attempt at readiness `3c0b051`, reviewed handoff `1125c33`.
  **Controller exit 0, 10.526 s**; UTC 15:27:11.254767–15:27:21.781567,
  handoff 15:27:21.541577. Target boot021 marker, hardware DT, both DAPF
  checks/96-byte readback, 16-byte descriptor/readback and kboot reply PASS.
* Reviewed **43.43-second video** plus detailed **IMG_2662.jpeg**. Photo directly
  confirms J716c/t6050 **EL2, cpus=1**, counter **PASS/25 ticks**, timer
  **phys=1 virt=7 irq_masked=0 fiq_masked=0**, printed phases
  **1 → 10 → 11 → 12 → 13 → 2 → 3 → 4 → 5**, and **pending=1 strip=1 display=6**.
* Four-row panel changes through first and second device probes; final readable
  **P:05 S:09 / W:04 H:02 / D:0059 / B:63 C:0059** at video 30/43.28 s and photo.
  Offline public-table decode: **/soc/pinctrl@29c000000**, t6050/t8103 pinctrl,
  platform driver probe callback boundary. Earlier D=C=0057 maps to
  **/soc/pinctrl@2881e4000**; photo reads **returned 0 after 164043 usecs**, retry 1 end.
* First watchdog: **phase=5 worker=4 device=1 ticks=1304**; scheduler
  **sched=7 selections=1274 prev=52 next=20 current=20/kdevtmpfs**. Photo provides
  14 readable symbolic frames/offsets through timer softirq/IRQ exit; lower
  frames obscured. Later **device=2 ticks=2584**, selections=2550/prev=52/
  next=38/current=38/**kworker/u4:1**. First stack is not a proven final-driver
  stack. H=02 is a kernel watchdog count, not userspace liveness.
* **PID 1/userspace online_cpus=1/60-second liveness NOT OBSERVED**. No explicit
  panic observed. Video sampled at 0/10/15/20/30/43.28 s; no 60/90-second or full
  120-second coverage. Photo improves text, not duration evidence. Hidden
  fields/stack frames remain unconfirmed; no exact blocked PC/cause established.
* Return instructed at deadline **11:29:21 a.m. Eastern**; **Macintosh HD return
  PENDING HUMAN CONFIRMATION**, fresh protection/default **NOT CHECKED**.
  No retry, reconnect, reinstall or settings change. Full media remains out of Git.
* **Attempt 11 consumed.** Detailed report:
  `native/boot/stage-b-2026-10-14-attempt11-result.md`. M5 next: read-only checks
  after confirmed return and offline analysis of the decoded pin-controller
  callback/dependencies. Preserve installed boot021, clean client pin and gates.

## 2026-10-14 · M1: boot030 attempt 11 offline readiness PASS

* Pulled/read M5 handoff `1125c33`, probe-path README/evidence/validation and
  public D/C/B decoder tables. Archive SHA-256
  `260f57106007b654a522480e3c20fb2b3630338a5b90edaa64bd067fa0ec2c16`
  and 16,724,043-byte size verified **before extraction**. All **13 intake
  files**, offline launcher and reviewed controller/decoder digests PASS.
  Image SHA-256 `190cd86d5f823326f5a44277f5efb96cc01c85b3a3f9ffbde16d9cb7abe35067`.
* **90 M1 offline cases PASS:** 37 launcher + 6 entry + 16 DAPF + 5 framebuffer
  + 19 hardware + 2 pinned ADT/DAPF + 4 root ADT + 1 real proxy serializer;
  all exit 0, synthetic transport only. Clean client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`; installed boot021 unchanged.
* Only Image/package manifest differ from retained boot029. Fresh ignored
  receipt `build/native-intake/receipts/boot030-attempt11.json` and result
  `build/native-intake/results/boot030-stage-b-attempt11.json`/`.md` prepared
  with source/procedure/controller/payload/receipt/decoder hashes.
* **Ready for the authorized Stage B attempt 11** after publication. Human
  reports proxy running and video recording including all four panel rows.
  Post-attempt-10 protection prerequisite already PASS per M5; no extra restart
  or review loop. **Attempt 11 native/live checks NOT RUN at readiness.**
* Next: one reviewed RAM launch, literal P/S/W/H/D/B/C and Linux milestones,
  recording through the stop criterion with a close final frame. Decode public
  IDs offline and review video before publishing, then Macintosh HD within the
  existing bound. No retry, wider blacklist, reinstall or settings changes.

## 2026-10-14 · M5: boot030 identifies deferred-device and probe-operation boundaries

* Reviewed M1 `9d04195`: attempt 10 controller PASS (10.496 s), and paused
  video directly reads **P:05 S:09 W:04**. Three native strip lanes render;
  H/small fields/full transitions/userspace remain unobserved or unconfirmed.
  P=05 places progress at the first deferred-work flush by source inference.
  No exact driver, blocking PC or cause established. Macintosh HD return confirmed.
* Exact boot029 REA/Ghidra plus source/LLVM/linked bytes cover bus/platform
  wrappers: **81 instruction words, 69 nonrelocated matches**, 12 relocation
  words reviewed separately. Bus attach includes interface locking/callbacks;
  platform probe includes clocks/domain attachment before the driver callback.
* Boot030 adds **56 probe boundaries**, root/current device table IDs from
  286 public DT nodes, task attribution and a compact **four-row panel**.
  It repaints saved lanes and marks H before printk. The next native run can
  distinguish device locking/runtime PM/DMA/clocks/domains/driver entry.
  This improves diagnosis; **native hang unresolved, no new driver skip**.
* Only **Image** changes. Installed boot021, DT/config/initramfs/args and
  controller/hardware gates remain unchanged. Full Image/ELF roundtrip,
  actual helper/panel/identity/platform/parser sanitizer tests, **90 controller
  cases** and **13-file intake PASS**. Exact one-CPU/4 GiB diskless/networkless
  VZ reaches all phases/PID 1/one CPU and liveness at **60.190510 s**. Native
  AIC/MMIO/scanout and performance are not validated by these tests.
* Post-attempt-10 user policy JSON PASS: original Full/lab Permissive, exits 0.
  Independent root Macintosh HD/build 25G83/FileVault/SIP/staged m1n1 SHA PASS.
  Default/installed boot object/authenticated-root not re-queried. No host
  settings, volume, default, firmware or installed m1n1 changes.
* All test/REA VMs stopped; both shared quiet locks released.
* Next: M1 verifies private `native-j716c-boot030`, publishes offline readiness,
  then the human starts **one filmed attempt 11**. Record literal P/S/W/H/D/B/C,
  decode D/C/B offline and review early/final video through the stop criterion.
  **Native attempt 11/live checks NOT RUN.** Follow the current Stage-B checklist
  and `kernel/experiments/probe-path/`. No reinstall, automatic retry or extra
  M5 approval loop. Native PID 1/liveness precedes Linux control/input and the
  configuration agent's Omarchy handoff; GPU/SMP/idle/DVFS remain separate work.

## 2026-10-14 · M1: attempt 10 readable strip; return confirmed

* One boot029 RAM attempt at readiness `8c96579`, reviewed M5 handoff `73c5e0d`.
  **Controller exit 0, 10.496 s**; UTC 14:48:59.495128–14:49:09.991426,
  handoff 14:49:09.756446. Target boot021 marker, hardware DT, both DAPF
  checkpoints/96-byte readback, 16-byte descriptor/readback and kboot reply PASS.
* **Video reviewed:** 27.197-second `IMG_2660.mov`; sampled frames/crops through
  27.05 seconds show native Linux/deferred-probe diagnostics and literal
  **`P:05 S:09 W:04`**, unchanged at 11, 12, 13.6, 20.4 and 27.05 seconds.
  Three strip lanes visibly render. H/full transition sequence **NOT OBSERVED**;
  H is not inferred zero. Small timer/display/pending fields **NOT CONFIRMED**
  because of blur/overlap; no prior attempt's values substituted.
* Source decodes P=05 as first deferred-work flush, S=09 as scheduler exit and
  W=04 as the boundary before `bus_probe_device`. Progress beyond phase 13 is
  **inferred from P=05's source path**; phase-13 text not directly observed.
  No exact blocked driver/PC, timer fault or hang fix established.
* PID 1/userspace `online_cpus=1`/60-second liveness, readable heartbeat/stack
  and retry-compatible details **NOT OBSERVED**. Video samples do not cover
  every frame or the full observation window. Full media remains out of Git.
* **Macintosh HD return CONFIRMED by human** (“back, update”). No later
  strip/message observation supplied. Fresh protection/default **NOT CHECKED**.
  No retry, reconnect, reinstall or boot/security/volume/default changes.
* **Attempt 10 consumed.** Result: `native/boot/stage-b-2026-10-14-attempt10-result.md`.
  M5 next: read-only return checks and offline deferred-worker/device-probe
  and diagnostic-visibility analysis. Preserve boot021/client pin and gates.

## 2026-10-14 · M1: boot029 attempt 10 offline readiness PASS

* Pulled/read M5 handoff `73c5e0d`, context-display README/evidence/validation.
  Boot029 archive SHA-256
  `ebed9be8b34c3684aaf01ef06b8fc108e0c548960c1f83a25ed411c5ef42ce16`
  and 16,722,976-byte size verified **before extraction**. All **13 intake
  files**, offline launcher and reviewed controller digests PASS. Image SHA-256
  `53f5f2c5a7a2d9d0d2ae92961222090c97f0c266bb4066408acd577660e7cc32`.
* **90 M1 offline cases PASS:** 37 launcher + 6 entry + 16 DAPF + 5 framebuffer
  + 19 hardware + 2 pinned ADT/DAPF + 4 root ADT + 1 real proxy serializer;
  all exit 0, synthetic transport only. Clean client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`; installed boot021 unchanged.
* Only Image/package manifest differ from retained boot028. Fresh ignored
  receipt `build/native-intake/receipts/boot029-attempt10.json` and result
  `build/native-intake/results/boot029-stage-b-attempt10.json`/`.md` prepared
  with source/procedure/controller/payload/receipt hashes; prior artifacts kept.
* **Ready for the authorized Stage B attempt 10** after publication. Human
  reports proxy running and video recording including bottom-left edge.
  Post-attempt-9 protection prerequisite already PASS per M5; no extra restart
  or review round trip. **Attempt 10 native/live checks NOT RUN at readiness.**
* Next: one reviewed RAM launch; capture display state/console_setup, literal
  enlarged P/S/W/H strip and context-switch/stack/timer/userspace evidence.
  Review recording, then Macintosh HD within existing bounds. No retry, wider
  blacklist, reinstall or settings change. Mapping success alone is not visibility.

## 2026-10-14 · M5: boot029 fixes diagnostic mapping; narrows context-switch observation

* Reviewed M1 `29f0f8e`: attempt 9 controller PASS; paused video observes
  native J716c/t6050 EL2/one CPU, counter PASS/25 ticks, phases 1/10/11/12,
  then `reschedule pending=1 strip=0`. No literal lanes, phase 13, watchdog
  stack or diagnostic userspace/liveness observed. Macintosh HD return confirmed.
* REA/Ghidra plus exact source and an actual-function regression test confirm
  the old diagnostic mapper skips absent/retired consoles. The exact native
  strip=0 prerequisite is still unknown. REA omits 31 instruction words from
  `__switch_to`; full source/LLVM/linked-byte review accounts for those paths.
  Evidence covers 152 instruction words, 126 nonrelocated linked matches.
* Boot029 fixes independent validated-DT framebuffer initialization, adds
  display-state reporting, 4× strip glyphs and context-switch subphases. It
  changes only **Image**, with no guessed register changes or expanded skip.
  Installed boot021, DT/config/initramfs/args/hardware gates remain unchanged.
  **Native hang unresolved; this is a tested diagnostic repair.**
* Full Image/ELF roundtrip, helper/renderer/parser/mapper ASan/UBSan, **15 map
  scenarios**, old-defect reproduction, **90 controller cases** and **13-file
  intake PASS**. One-CPU/4 GiB diskless/networkless VZ reaches pending=1,
  phase 13/all later phases, PID 1/one CPU and liveness at **60.192201 s**.
  Generic strip=0/display=1 is expected. No native AIC/scanout/performance proof.
* Fresh post-attempt-9 user JSON PASS: original Full/lab Permissive, both exit 0.
  Independent root Macintosh HD/build 25G83/FileVault/SIP/staged m1n1 SHA PASS.
  Default/installed boot object/authenticated-root not separately re-queried.
  No settings, volume, default or installed m1n1 changes.
* All test/analysis VMs stopped; both shared quiet locks released.
* Next: M1 verifies private `native-j716c-boot029`, publishes offline readiness,
  then the human starts **one filmed attempt 10**. Capture display state and
  literal enlarged P/S/W/H strip; review video before reporting, then return
  within the existing bound. No extra M5 approval loop or installation restart.
  **Native attempt 10/live checks NOT RUN.** Current procedure:
  `tools/m1n1-client/stage-b-instructions.md`; engineering/provenance/tests:
  `kernel/experiments/context-display/`. Stable native diagnostic userspace
  precedes Linux control/input and the configuration agent's Omarchy work.

## 2026-10-14 · M1: attempt 9 phase 12/pending=1/strip=0; return confirmed

* One boot028 attempt at readiness `87a80dd`, reviewed M5 handoff `3503bf1`.
  **Controller exit 0, 10.530 s**, UTC 2026-10-14 14:11:02.041163–14:11:12.571778;
  handoff 14:11:12.342802. Hardware DT, boot021 marker, both DAPF checkpoints,
  96-byte correction/readback, 16-byte framebuffer descriptor/readback,
  prepared args and kboot reply PASS. Installed m1n1/client pin unchanged.
* **Video reviewed**: human supplied 21.598-second `IMG_2659.mov`; paused frames
  and enlarged lower-screen crops inspected from start through 21.45 seconds.
  Native Linux, clock blacklist, J716c/t6050 EL2/one CPU, counter PASS/25 ticks
  and timer status **phys=1 virt=7 irq_masked=0 fiq_masked=0 OBSERVED**.
* Printed phase sequence **1 → 10 → 11 → 12**; final visible line
  **`reschedule pending=1 strip=0 (P/S/W/H hex)`**, unchanged in reviewed later
  samples. Phase 13/2, heartbeat, scheduler summary/stack and worker/retry
  **NOT OBSERVED**. Literal P/S/W/H lanes **NOT OBSERVED**, not inferred zeros.
* Diagnostic PID 1/userspace `online_cpus=1`/60-second liveness **NOT OBSERVED**.
  Kernel one-CPU checkpoint is observed separately. No explicit panic visible;
  exact cause unknown. Sampling/clip duration do not cover every frame or the
  whole 120-second observation window. Full media stays out of workspace/Git.
* **Macintosh HD return CONFIRMED by human** after deadline/return guidance.
  No later message reported; fresh protection/default checks **NOT CHECKED**.
  No retry, reconnect, reinstall, wider skip or settings change.
* **Attempt 9 consumed.** Result: `native/boot/stage-b-2026-10-14-attempt9-result.md`.
  M5 next: read-only return checks and offline analysis after phase 12/before
  phase 13, including scheduling/visibility and strip availability. No exact
  blocking PC or confirmed root-cause repair claimed.

## 2026-10-14 · M1: boot028 attempt 9 offline readiness PASS

* Pulled/read M5 handoff `3503bf1`, scheduling-boundary README and validation.
  Boot028 archive SHA-256
  `689fce13b00c4e59af61e5a23666509579985b89920a0477e4b107c6cf5944e9`
  and 16,722,641-byte size verified **before extraction**. All **13 intake
  files**, offline launcher and reviewed controller hashes PASS. Image SHA-256
  `514dde0c48c17d77d1979fb98b13f5ecb45096839e8b10a72d24adcf9df0778f`.
* **90 M1 offline cases PASS:** 37 launcher + 6 entry + 16 DAPF + 5 framebuffer
  + 19 hardware + 2 pinned ADT/DAPF + 4 root ADT + 1 real proxy serializer;
  all exit 0, synthetic transport only. Clean client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`; installed boot021 unchanged.
* Only Image/package manifest differ from retained boot027. Fresh ignored
  receipt `build/native-intake/receipts/boot028-attempt9.json` and result
  `build/native-intake/results/boot028-stage-b-attempt9.json`/`.md` prepared
  with source/procedure/controller/payload/receipt hashes; prior artifacts kept.
* **Ready for the authorized Stage B attempt 9** after publication. Human
  confirms Running proxy and video recording including the bottom-left edge.
  Post-attempt-8 protection prerequisite already PASS per M5; no extra restart
  or M5 review needed. **Attempt 9 native/live checks NOT RUN at readiness.**
* Next: one reviewed RAM launch, capture literal P/S/W/H sequence and kernel
  timer/scheduler/stack/userspace milestones, review recording, then Macintosh HD
  under existing limits. No retry, wider blacklist, reinstall or settings change.

## 2026-10-14 · M5: boot028 closes the preemption observation gap

* Reviewed M1 `7da251d`: attempt 8 reached native J716c/t6050 EL2, one CPU,
  counter PASS/25 ticks, then timer status. Phase 2 and diagnostic userspace
  NOT OBSERVED. Video remains unreviewed; no exact hang PC or cause established.
* REA/Ghidra plus exact source/LLVM/linked bytes confirm the idle NOP branch
  already exists and boot027 can reschedule before arming its watchdog.
  Two complete bodies, 261 instruction words/163 nonrelocated linked matches;
  no new Apple binary extraction or speculative register change.
* Boot028 corrects that observation gap: watchdog armed before preemption,
  phases 10–13, bounded scheduler state/one stack and a lock-free bottom-left
  P/S/W/H status strip in existing scanout RAM. Scheduler/driver operations
  remain; only Image changes. Root cause still unknown; no wider blacklist.
* Full Image/ELF roundtrip, actual helper/renderer ASan/UBSan, **90 controller
  cases** and **13-file intake PASS**. Exact one-CPU/4-GiB diskless/networkless
  VM reports pending=1, phase 13, all remaining phases, PID 1/one CPU and
  liveness at **60.191892 s**. VM has no native AIC/framebuffer; strip visibility
  and physical scheduling remain untested. No performance improvement claimed.
* Fresh post-attempt-8 user JSON PASS: original Full/lab Permissive, both exit 0.
  Independent original root/build 25G83/FileVault/SIP/staged m1n1 checksum PASS.
  Default/installed boot object/authenticated-root not separately re-queried.
  No boot/security/volume/default changes or installed m1n1 replacement.
* Next: M1 verifies private `native-j716c-boot028`, publishes readiness, then
  the human starts **one filmed attempt 9**. Capture the strip and review the
  video; no additional M5 approval loop for unchanged verified instructions.
  Native attempt 9 **NOT RUN**. Follow `tools/m1n1-client/stage-b-instructions.md`
  and `kernel/experiments/schedule-boundary/README.md`. Preserve current setup.
  Stable diagnostic userspace precedes Linux control/input and Omarchy setup.

## 2026-10-14 · M1: attempt 8 timer/ticks PASS; phase 1 last visible; return confirmed

* One boot027 RAM attempt at readiness `174419e`, reviewed handoff `46ad887`.
  **Controller exit 0, 10.492 s**; UTC 2026-10-14
  13:38:30.894614–13:38:41.387312; handoff 13:38:41.148275.
* Target boot021 marker, final hardware DT/arguments, both DAPF checkpoints,
  96-byte correction/readback, 16-byte framebuffer descriptor/readback and
  kboot request/reply PASS. Installed m1n1/client pin unchanged.
* Fresh `IMG_2658.jpeg` **OBSERVES** native Linux, exact clock blacklist message,
  `target=j716c-t6050 mode=EL2 cpus=1`, `phase=1 device=0`,
  **`timer counter=PASS ticks=25`**, and final visible
  `timer phys=1 virt=7 irq_masked=0 fiq_masked=0`.
* Phase 2+, worker/retry/heartbeat and diagnostic PID 1/userspace
  `online_cpus=1`/60-second liveness **NOT OBSERVED**. One CPU is independently
  visible in the kernel checkpoint. No explicit panic visible; root cause unknown.
* Video recording confirmed, but video not supplied/reviewed. Human was asked
  to review its ending; no video-review result received. Full media not copied
  or committed; the still does not exclude transient later messages.
* Return instructed under the 120-second bound; **Macintosh HD desktop return
  CONFIRMED by human**. No later message reported. Fresh security/default checks
  **NOT CHECKED**. No retry, reconnect, reinstall or settings changes.
* Result: `native/boot/stage-b-2026-10-14-attempt8-result.md`. **Attempt 8 consumed.**
  M5 next performs read-only return checks and offline investigation after timer
  status/before phase 2 (preemption/watchdog setup/visibility); no proven fault
  yet. Keep passing tick evidence separate from later scheduling progress.

## 2026-10-14 · M1: boot027 attempt 8 offline readiness PASS

* Read handoff `46ad887` and deferred-probe evidence. Downloaded private boot027;
  archive SHA-256 **33c7ff4d1f8e93c929a5024ebb19b7dee825cb14e1c7bf93f7df8c5526bf6a8c**
  and 16,721,223-byte size PASS **before extraction**. All **13 intake files**,
  offline launcher and reviewed controller digests PASS. Image SHA-256
  **5a5ca64eaf2c3389e9fca226d7244150edbc8975738fe11a9304c0c996e29b64**.
* **90 M1 offline cases PASS:** 37 launcher, 6 entry descriptor, 16 DAPF,
  5 framebuffer, 19 hardware binding, 2 pinned ADT/DAPF, 4 root ADT and
  1 real proxy serializer. All exit 0; synthetic transport only.
* Clean client remains pinned at `57a9339ffd1876e78297b17d34dece8cff8fa1ba`.
  Installed boot021 m1n1 unchanged. Only Image and package manifest differ
  from retained boot025; DT/initramfs/config/m1n1 remain byte-identical.
* Fresh ignored receipt `build/native-intake/receipts/boot027-attempt8.json`
  and `build/native-intake/results/boot027-stage-b-attempt8.json`/`.md` retain
  source/procedure/payload/receipt hashes. Previous packages/results preserved.
* **Ready for the authorized Stage B attempt 8** after this publication.
  Human reports Running proxy and video recording. M5 post-attempt-7 protection
  prerequisite already PASS. No extra restart or M5 review needed.
* **Attempt 8 native/live checks NOT RUN at readiness.** One reviewed launch;
  capture Hardware DT, both DAPF checkpoints, timer/tick/main/worker phases and
  diagnostic userspace/liveness. Review video; stop on failure or the existing
  time limit, then Macintosh HD. No retry, reinstall or settings changes.

## 2026-10-14 · M5: boot027 attempt 8 diagnoses deferred work and validates hardware binding

* Reviewed M1 `a2239f9` / attempt 7: native Linux progressed to
  `deferred_probe_initcall` at 1.371769 seconds after two completed late
  initializers. No panic or diagnostic userspace observed; last line is not a
  blocking PC. Macintosh HD return confirmed.
* Exact boot025 REA/Ghidra and source analysis covers two deferred-probe bodies,
  94 LLVM instruction words and linked relocations. Debugfs, deferred worker
  locks/device probes, timer/scheduling and console visibility remain possible
  causes. **Root cause unknown; no speculative additional blacklist.**
* Boot027 adds opt-in bounded timer/tick and deferred-probe phase diagnostics,
  six maximum timer-softirq heartbeats and 32 detailed driver retries. Both
  normal triggers/flushes are preserved. Only **Image** changes; the existing
  clock-debug skip stays and `ilinux_probe_diag=1` is fixed in the launcher.
* Hardware validation now checks this J716c/t6050 CPU MPIDR/family topology,
  AIC3 geometry/phandle/translation and timer routes before handoff, retaining
  live chip/board/pin/secondary/DAPF/framebuffer guards. Corrected stale intake
  receipt instructions so M1 continues Stage B instead of repeating setup.
* Full Linux 7.1.9 Image link/ELF roundtrip, **11 actual-helper ASan/UBSan
  scenarios**, **90 controller cases** and **13-file intake PASS**. Exact
  packaged Image/initramfs in one-CPU/4-GiB diskless/networkless VZ reports
  counter PASS/25 ticks in 100 ms, phases 1–9, PID 1/one CPU and liveness at
  **60.187341 seconds**. This VM does not test native M5 AIC or reproduce the hang.
* Post-attempt-7 fresh human JSON PASS: original Full/lab Permissive, both exit
  0. Independent root Macintosh HD/build 25G83/FileVault/SIP/staged m1n1 hash
  PASS. Default/installed object/authenticated-root not separately queried.
  No boot/security/volume/default changes or installed m1n1 replacement.
* **Next:** M1 verifies private `native-j716c-boot027` and latest controller,
  publishes readiness, then the human starts one filmed attempt 8. No extra M5
  approval loop. Record timer/phase/worker checkpoints and PID 1/liveness or
  first failure, return within the existing bound. **Native attempt 8 NOT RUN.**
  Follow `tools/m1n1-client/stage-b-instructions.md` and
  `kernel/experiments/deferred-probe/README.md`. Continue the existing Boot Lab
  setup; no Recovery, reinstall, repeated Stage A, automatic retry or widened skip.


## 2026-10-14 · M1: attempt 7 reaches deferred-probe checkpoint

* One boot025 attempt at readiness `9bda4dd`, reviewed handoff `995efd7`.
  **Controller exit 0, 10.433 s**, UTC 2026-10-14
  04:53:40.692574–04:53:51.122617; handoff 04:53:50.882694.
* Both DAPF checkpoints, 96-byte RAM correction/readback, 16-byte framebuffer
  descriptor/readback, target boot021 marker, final DT/arguments and kboot reply
  PASS. Only fixed `initcall_blacklist=clk_debug_init` added; package unchanged.
* Fresh photo **OBSERVES later native initcalls**: `boot_wait_for_devices` and
  `sync_state_resume_initcall` return 0; final visible line is
  `calling deferred_probe_initcall+0x0/0xb8 @ 1` at 1.371769 s.
  No returned line or panic/Oops visible. Exact blocking cause not established.
* Exact blacklist/AIC/timer log lines and rectangle count **NOT OBSERVED** in
  the supplied still; timestamp progress is observed. **Diagnostic PID 1 /
  online_cpus=1 / 60-second liveness NOT OBSERVED**. Initcall `@ 1` is distinct.
* Prior photo `IMG_2655.jpeg` was excluded; fresh `IMG_2657.jpeg` reviewed.
  Full photos/video not copied or committed; video has not been reviewed.
* Stop/return instructed at the 120-second limit. **Macintosh HD desktop return
  CONFIRMED by the human.** No later screen message reported. Fresh security/
  default checks NOT CHECKED.
* Result: `native/boot/stage-b-2026-10-14-attempt7-result.md`. M5 next performs
  read-only return checks, then exact-build deferred-probe /
  shared-dependency analysis offline. **Attempt 7 consumed**; no additional
  skip, reconnect, retry, reinstall or settings changes authorized.

## 2026-10-14 · M1: attempt 7 offline readiness PASS

* Pulled/read `995efd7` and the exact-build clock-debug evidence. Retained
  boot025 archive, all **13 files**, offline launcher and reviewed controller
  hashes PASS. New ignored receipt: `build/native-intake/receipts/boot025-attempt7.json`.
  Original receipts/packages/results remain intact; no download or rebuild.
* **69 offline cases PASS:** 35 launcher + 6 descriptor + 16 DAPF + 5
  framebuffer + 2 pinned DAPF parser + 4 root ADT + 1 proxy serializer.
  All exit 0, synthetic transport only. Clean client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`; installed boot021 m1n1 unchanged.
* Package unchanged: archive `908d0a9aa88c83469738f146f464bcb3815e812e56ef1615f0168cb7ce595f86`;
  Image `8849de7c2b8e529ad5895707ed26f535993cc8ff85447c450b2c13240185a0ea`.
  Only fixed argument `initcall_blacklist=clk_debug_init` is added. All existing
  guard hashes match; no broader blacklist or arbitrary arguments accepted.
* Separate ignored `boot025-stage-b-attempt7.json`/`.md` record prepared under
  `build/native-intake/results/`, with current source/procedure/receipt digests.
  Post-attempt-6 original Full/lab Permissive prerequisite already PASS per M5.
* **Ready for the authorized Stage B attempt 7** after publication. Human
  reports Running proxy and video recording; no extra restart/review needed.
  One launch, capture exact blacklist line and later initcalls/userspace/liveness,
  then Macintosh HD under existing bounds. **Attempt 7/current live checks/Linux
  NOT RUN at readiness.** No USB opened, retry, reinstall or settings changes.

## 2026-10-14 · M5: attempt 7 ready with one optional clock-debug skip

* Reviewed M1 `039a17b`: boot025 attempt 6 passed controller/DAPF/descriptor
  gates and reached late native initialization. The screen stopped after
  `calling clk_debug_init` at 1.360189 s. No visible panic or diagnostic
  userspace/one-CPU/60-second heartbeat. Last line is not an exact blocking PC.
* Exact boot025 ELF/Image, two full REA/Ghidra function bodies and 195 LLVM
  instruction-word checks identify optional clock debugfs registration. Normal
  clock registration/consumer APIs are separate. Root cause remains unknown.
* Implemented one fixed controller argument: `initcall_blacklist=clk_debug_init`.
  Reuse **unchanged boot025**; no new kernel build or release asset. Prepared-DT
  validation rejects missing, expanded or appended blacklist changes.
* **69 controller cases PASS**, including four new argument-boundary tests;
  all **13 package files PASS**. Exact Image/initramfs in diskless/networkless
  one-vCPU/4-GiB VZ reports exactly one skipped initcall, reaches diagnostic
  PID 1/online_cpus=1 and passes the 60-second heartbeat. Native attempt 7
  **NOT RUN**; this generic VM does not reproduce/resolve the native hang.
* Post-attempt-6 human JSON PASS: original Full/lab Permissive, both exit 0.
  Independent read-only root Macintosh HD/build 25G83/FileVault=true/SIP enabled
  and unchanged staged boot021 m1n1 SHA. Default/installed object/authenticated-
  root not separately queried. No host boot/volume/security/default changes.
* **Next:** M1 pulls current main, rechecks the existing boot025 package and
  updated launcher, publishes readiness, then the human starts one filmed
  attempt 7. No extra M5 approval round trip. Capture the exact blacklist
  checkpoint, later initcall boundary and userspace/liveness or first failure,
  then Macintosh HD within existing bounds. No retry or expanded blacklist.
  Follow `tools/m1n1-client/stage-b-instructions.md`; evidence and limits are
  in `kernel/experiments/clock-debug/README.md`.

## 2026-10-14 · M1: attempt 6 reaches late Linux initialization; return confirmed

* One boot025 attempt at readiness `32f5bcf`, reviewed M5 handoff `f8e98ee`.
  **Controller exit 0, 10.391 s**, UTC 2026-10-14
  04:27:29.761928–04:27:40.153385; handoff 04:27:39.918074.
* Both **DAPF checkpoints PASS**, 96-byte correction/readback; **framebuffer
  descriptor PASS**, 16-byte data/readback. Target boot021 marker, final gates
  and kboot reply PASS. No changed pin or installed boot object.
* **Native late Linux initialization OBSERVED.** Photo shows advancing
  timestamps through 1.360189 s. Last completed visible `bert_init` returns 0;
  final line is `calling clk_debug_init+0x0/0x120 @ 1`. Human confirms screen
  stayed there until shutdown. No panic/Oops visible; exact cause not established.
* Earlier AIC profile/Initialized and `arch_timer` lines are NOT OBSERVED in
  the supplied still. Later execution supports progress beyond the prior AIC
  panic, not full interrupt/timer validation. Video was recorded but not reviewed.
* **Diagnostic PID 1 / online_cpus=1 / 60-second liveness NOT OBSERVED**.
  Initializer `@ 1` is not the diagnostic userspace milestone. Rectangle count
  not reported. Full media and raw target data not copied or committed.
* At the 120-second limit, return was instructed. **Human confirms usual
  Macintosh HD desktop return.** Fresh security/default checks NOT CHECKED.
  No reconnect, retry, reinstall or boot/volume/security/default changes.
* Result: `native/boot/stage-b-2026-10-14-attempt6-result.md`. **M5 next:**
  read-only return checks and offline exact-build clock debug initialization
  analysis. Attempt 6 consumed; no new live attempt authorized.

## 2026-10-14 · M1: boot025 attempt 6 offline readiness PASS

* Pulled/read `f8e98ee`, current checklist and AIC evidence. Private boot025
  archive verified against Git **before extraction**; offline launcher and
  **13 receipt files PASS**. Earlier packages and receipts retained.
* **65 offline cases PASS:** 31 launcher + 6 descriptor + 16 DAPF guard +
  5 framebuffer + 2 pinned DAPF parser + 4 root ADT + 1 proxy serializer.
  All exit 0, synthetic transport only; no USB opened during readiness.
* Archive (16,720,464 bytes):
  `908d0a9aa88c83469738f146f464bcb3815e812e56ef1615f0168cb7ce595f86`.
  Image: `8849de7c2b8e529ad5895707ed26f535993cc8ff85447c450b2c13240185a0ea`.
  SHA256SUMS: `aae4c401ef45457cbd03687b4325ffd0bcbe1c15fcac9bf48a1167046c3c4d5d`.
* All five reviewed controller digests match; clean client remains pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. Actual comparison confirms only
  Image differs from boot024. Installed boot021 m1n1/marker remain unchanged.
* New ignored `build/native-intake/receipts/boot025.json` and separate
  `build/native-intake/results/boot025-stage-b-attempt6.json`/`.md` retain exact
  source/procedure/payload digests and the one-attempt evidence plan.
* Post-attempt-5 original Full/lab Permissive prerequisite already PASS per M5.
  Human reports proxy running and video recording. **Ready for the authorized
  Stage B attempt 6** after publication; no extra restart or M5 review needed.
* Capture both DAPF checks, descriptor PASS, AIC profile/final Initialized line,
  timer progress and kernel/PID 1/CPU/liveness or first failure; then return to
  Macintosh HD within existing bounds. **Attempt 6/current live checks/Linux
  NOT RUN at readiness.** No retry, reinstall or boot/settings changes.

## 2026-10-14 · M5: boot025 AIC correction ready for M1 intake

* Reviewed M1 `fcf40c1`: attempt 5 reached native early Linux, then an
  undefined instruction in `aic_init_cpu+0x9c`. Exact boot024 ELF/Image mapping
  identifies `msr s3_5_c15_c1_3, x0`, the legacy guest-timer FIQ enable write.
  The fast-IPI write is not the reported fault; restriction mechanism unknown.
* Two REA/Ghidra queries, matching linked bytes, 173 LLVM instruction-word
  checks and public m1n1/Linux source support an original restricted t6050 AIC
  profile. It preserves host timers/fast IPIs, masks guest timer sources through
  architectural registers, rejects unsupported guest IRQ/KVM paths and separates
  legacy uncore handling. Older profiles retain their capabilities.
* Full Image link and 38 actual-driver scenarios with ASan/UBSan PASS. All 65
  controller cases and 13-file package intake PASS. Exact packaged Image plus
  unchanged initramfs reaches PID 1, one CPU and 60-second liveness in diskless,
  networkless generic VZ. That VM has no M5 AIC; **native boot025 NOT RUN**.
* Boot025 changes only Image from boot024. Installed boot021 m1n1, client pin,
  DT/initramfs/config, DAPF/descriptor guards and fixed arguments stay unchanged.
  Archive `908d0a9aa88c83469738f146f464bcb3815e812e56ef1615f0168cb7ce595f86`;
  Image `8849de7c2b8e529ad5895707ed26f535993cc8ff85447c450b2c13240185a0ea`.
* Fresh post-attempt-5 human JSON PASS: original Full/lab Permissive, both exit 0.
  Independent read-only root Macintosh HD, build 25G83, FileVault=true, SIP
  enabled and staged m1n1 SHA unchanged. Default/installed object/authenticated-
  root not separately queried. No boot/volume/security/default changes.
* **Next:** M1 verifies private `native-j716c-boot025` offline and publishes
  readiness. The human then starts one filmed attempt 6 under the current
  `tools/m1n1-client/stage-b-instructions.md`; no additional M5 round trip is
  needed for unchanged verified code. Record AIC profile/final Initialized,
  timer progress, PID 1/one CPU/60-second heartbeat or first failure, then return
  to Macintosh HD. No retry/reinstall. Research and limits are in
  `kernel/experiments/aic-t6050/README.md`. No native performance claim.

## 2026-10-13 · M1: attempt 5 reaches early Linux; AIC panic; return confirmed

* One recorded boot024 attempt at readiness `e362a7f`, reviewed handoff
  `1d1be38`. **Controller exit 0, 10.421 s**, UTC 2026-10-14
  03:54:01.823993–03:54:12.246249; handoff 03:54:12.010468.
* **Both DAPF checkpoints PASS**, including the 96-byte RAM correction/readback.
  **Early framebuffer descriptor PASS** (16-byte kernel RAM data/readback),
  target boot021 marker, final preflight and kboot reply PASS.
* **Native early Linux execution/readable screen OBSERVED.** Human photo shows
  undefined-instruction Oops at `aic_init_cpu+0x9c/0x150`, then
  `Kernel panic - not syncing: Attempted to kill the idle task!`.
  IRQ initialization call trace is in the sanitized result; exact cause still
  needs matching boot024 kernel analysis. No speculative hardware diagnosis.
* Rectangle count / first chronological line / initializer pair not reported.
  **PID 1 / diagnostic online_cpus=1 / 60-second liveness NOT OBSERVED**.
  Early `nr_cpu_ids=1` is visible; it does not establish diagnostic userspace.
* Panic prompted stop/return guidance at the observation limit. **User confirms
  usual Macintosh HD desktop return.** Fresh security/default checks NOT CHECKED.
  No reconnect, retry, reinstall or boot/volume/security/default changes.
* Sanitized result: `native/boot/stage-b-2026-10-13-attempt5-result.md`.
  Full photo/video and register/address dumps not copied or committed. Phone
  video was confirmed before launch; its content has not been reviewed.
* **M5 next:** read-only return checks, then offline exact-build analysis of
  `aic_init_cpu+0x9c` and AIC feature/register handling. Attempt 5 is consumed;
  no new physical attempt authorized. Installed boot021 m1n1/client pin unchanged.

## 2026-10-13 · M1: boot024 attempt 5 offline readiness PASS

* Pulled and reviewed `1d1be38`, current Stage B instructions and early-screen
  evidence. Downloaded private boot024 separately; verified the Git-tracked
  archive SHA-256 **before extraction**, then all **13 receipt files** and
  offline launcher verification PASS. Earlier packages/receipts/results retained.
* Archive (16,720,911 bytes):
  `f7cb69153adc832cae3a66fd6159e7fd41fccc2a113d3550962a7f959edd9636`.
  Image: `6b683a2f52e769d1a23474b6807d009da8ad2e19d2168e62caba6cbbae240f7d`.
  SHA256SUMS: `c9b132f08ea093667c9abb3798315e77cc6347d28897bdfa87654d14e20a2219`.
* **65 offline cases PASS:** launcher 31, entry descriptor 6, DAPF guard 16,
  framebuffer 5, real pinned DAPF parser 2, root ADT 4, proxy serializer 1.
  All exit 0; synthetic transport only. The serializer test explicitly uses
  `M1N1_SOURCE` pointing to the existing pinned checkout; no USB opened.
* All five reviewed controller digests match. Client is clean at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. Actual file comparison confirms
  **only Image differs from boot022**; installed boot021 m1n1/marker unchanged.
* New ignored receipt `build/native-intake/receipts/boot024.json` and separate
  `build/native-intake/results/boot024-stage-b-attempt5.json`/`.md` retain exact
  provenance, procedure/controller hashes and the one-invocation evidence plan.
* M5-reviewed post-attempt-4 policy prerequisite already PASS: original Full,
  lab Permissive, both exit 0. No duplicate query or changes to boot/settings.
* **Ready for the authorized Stage B attempt 5.** Human has started the lab and
  confirms Running proxy plus phone video recording. After publishing readiness,
  run the documented launcher once, capture both DAPF checkpoints, descriptor
  PASS and rectangle/kernel/PID 1/CPU/liveness observations, then Macintosh HD.
* **Attempt 5/current live checks/Linux NOT RUN at readiness.** Historical Linux
  remains NOT OBSERVED. No reinstall, settings changes or automatic retry.

## 2026-10-13 · M5: boot024 early observation ready for M1 intake

* Reviewed M1 `4b1a5b9`: attempt 4 passed DAPF/preflight/kboot reply but no
  readable Linux milestone. Do not label the remaining logo a proved GPU,
  AIC or kernel failure.
* REA/Ghidra on the exact boot021 ELF confirms console clearing before the
  final kernel jump. Source + 144 LLVM instruction-word checks corroborate
  two function bodies; no proprietary decompilation needed for this blocker.
* Implemented original Linux entry rectangles and a flat-DT early framebuffer
  console; added initializer tracing. Boot024 changes only Image from boot022.
  Launcher fills a bounded/readback-checked 16-byte kernel RAM descriptor;
  the tested 96-byte DAPF RAM correction and every existing gate remain.
* Full Image build, actual C/libfdt + ARM64 assembly tests with sanitizers,
  65 Python/real-parser/proxy cases, and 13-file package intake PASS.
  Exact packaged Image + unchanged initramfs reached PID 1, one CPU and
  60-second liveness in a diskless generic VZ VM. **Native early display and
  boot024 NOT RUN**; no native performance claim.
* Fresh post-attempt-4 user JSON: original Full/lab Permissive, both exit 0.
  Independent read-only checks: original root Macintosh HD, build 25G83,
  FileVault true, SIP enabled, unchanged staged m1n1 SHA. Default/installed
  object/authenticated-root not separately re-queried. No host settings writes.
* Boot024 archive `f7cb69153adc832cae3a66fd6159e7fd41fccc2a113d3550962a7f959edd9636`;
  Image `6b683a2f52e769d1a23474b6807d009da8ad2e19d2168e62caba6cbbae240f7d`.
  REA/implementation evidence: `kernel/experiments/early-framebuffer/README.md`.
* **Next:** M1 follows `tools/m1n1-client/stage-b-instructions.md`: download
  private release `native-j716c-boot024`, verify offline, publish readiness.
  Human then starts one attempt 5 with phone video already recording, selects
  existing iLinux Boot Lab, and M1 runs the reviewed launcher once. Record
  rectangle count/last readable initializer/PID 1/liveness, then return to
  Macintosh HD. No reinstall, security/volume/default changes or auto-retry.

## 2026-10-13 · M1: attempt 4 controller/DAPF PASS; screen milestones unobserved

* One boot022 attempt at `d4209d3`: **controller exit 0, 10.458 s**, UTC
  2026-10-14 03:13:05.896584–03:13:16.354836. All preflight gates passed.
* **Both DAPF checkpoints PASS**: reviewed live layout/code/table matched;
  one bounded 96-byte RAM correction applied and read back, other entries
  retained. Handoff requested at 03:13:16.120938 UTC; kboot reply succeeded.
* Human reports unchanged logo and text too fast to read/photograph.
  **Linux kernel/PID 1/online_cpus=1/60-second liveness NOT OBSERVED**.
  No identifiable failure reported; controller success is not Linux success.
* At the 120-second limit, power-off/startup-picker return was instructed.
  **User confirms successful return to the usual Macintosh HD desktop.**
  Fresh protections/default checks NOT CHECKED. No reconnect, retry, reinstall
  or settings changes.
* Sanitized result: `native/boot/stage-b-2026-10-13-attempt4-result.md`.
  M5 should perform read-only return checks and establish an observable early-boot path
  offline before any separately authorized physical attempt. Keep passing
  framebuffer/DAPF/CPU/storage/version gates. This attempt is consumed.

## 2026-10-13 · M1: attempt 4 offline readiness PASS; awaiting explicit human start

* Pulled/read `2773a73` and the DAPF evidence/current checklist. Existing
  boot022 offline launcher verification **PASS**. All **13 receipt files**,
  retained archive and Git-tracked intake manifest still match; receipt unchanged.
* **53 offline cases PASS:** 31 launcher + 16 DAPF RAM-guard + 2 real pinned
  DAPF-parser + 4 root-ADT. All suites exit 0; fake transport/synthetic memory
  only. Prior unchanged USB/framebuffer/intake results remain applicable.
* Reviewed launcher/guard/FDT/USB-selector hashes match the handoff. Client
  clean at `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. Reuse boot022 and the
  installed boot021 m1n1/marker; no download, rebuild or reinstall.
* Proposed attempt adds a verified 96-byte RAM data-table correction after
  existing final gates. Both `DAPF layout PASS` and `DAPF RAM table corrected`
  checkpoints are required in the new evidence record; real correction NOT TESTED.
* Post-attempt-3 policy prerequisite PASS per M5-reviewed user JSON: original
  Full/lab Permissive, both exit 0. No repeat query or inter-agent approval loop.
* Separate ignored `build/native-intake/results/boot022-stage-b-attempt4.json`
  and `.md` prepared with source/procedure/payload digests and checkpoint plan.
  Prior attempts/receipts retained. **Offline ready for attempt 4; wait for the
  human's explicit start and Running proxy report before one invocation.**
* **Attempt 4 and all its live checks NOT RUN.** Linux execution remains
  NOT OBSERVED historically. No USB opened, target command or settings change
  during readiness; no automatic retry. Same bounded screen observation and
  Macintosh HD return procedure after the eventual single attempt.

## 2026-10-13 · Agent B: m1n1 handoff error traced; DAPF guard implemented

* Integrated M1 `f889133`. Boot022 framebuffer/preflight passed on hardware;
  handoff raised SError at relative PC 0x16458. Linux execution NOT OBSERVED.
* Retained ELF reproduces exact installed image. PC maps into inlined
  `dapf_init_t8110a` after an MMIO store. REA/Ghidra decompilation, GNU and LLVM
  cover 300 matching instruction words; all 319 pcode operations stay in body.
  Five table-pointer relocations verified. SError's exact triggering write is
  not established; fixed-index DAPF/GAPF mismatch is confirmed in the inventory.
* AOP has DART+GAPF, no DAPF. Original m1n1 selects its region 1 as DAPF.
  New original source guard selects DAPF metadata before any register/power
  access; full m1n1 build and 12 synthetic C scenarios with sanitizers PASS.
* Avoided a reinstall: updated controller validates live code/table/ADT and
  omits only that absent AOP entry through a readback-verified 96-byte RAM data
  write. No instruction/filter/security/persistent-file patch. Other DAPF work
  and existing board/CPU/storage/framebuffer/version gates remain active.
* Linux VM: 31 launcher + 14 guard + 2 pinned-parser + 4 root-ADT + 1 serializer
  + 5 framebuffer cases PASS. Real parser caught raw-reg length handling;
  corrected before native testing. Host guard suite expanded to 16 PASS with
  two final ordering/abort tests. Real boot022 offline verification PASS.
* All VMs stopped; quiet locks released. Code/test/provenance details are in
  `kernel/experiments/dapf-handoff/README.md` and `evidence.json`; raw REA/ELF/
  generated binaries remain ignored. No physical benchmark or native attempt.
* User's fresh post-attempt-3 read-only policy result is original Full/lab
  Permissive, both exit 0; reviewed, not independently rerun. Independent
  Macintosh HD/build 25G83, System/Data FileVault, SIP/authenticated-root and
  staged m1n1 hash checks PASS. Default/installed object not independently read.
* Next: M1 verifies new controller code against existing boot022 while M5 stays
  in macOS; human then starts one proposed attempt 4. No re-download, Recovery,
  security change or automatic retry. Native correction remains NOT TESTED.

## 2026-10-13 · M1: boot022 preflight PASS; m1n1 exception at handoff; return confirmed

* One boot022 invocation at `c5f515c`: controller exit 1, **32.059 s**,
  UTC 02:34:32.733054–02:35:04.792407 on 2026-10-14.
* **All preflight checks passed**, including the corrected prepared framebuffer,
  single-core DT and disabled storage/cpufreq. Live boot021 marker PASS.
  Handoff requested at **02:34:42.905947 UTC**; `kboot_boot` reply timed out.
* Human photo shows **m1n1 SError in EL2**, followed by `Unhandled exception,
  rebooting...`, after DT preparation and PCIe messages. Safe relative code
  offset and exact text are in the result; no raw addresses/register dump saved.
  Message proximity does not establish PCIe as the cause.
* **Linux kernel/PID 1/online_cpus=1/60-second liveness NOT OBSERVED.** Handoff
  requested is distinct from kernel execution; this is not the earlier
  preflight-only NOT RUN result. No native success or performance claim.
* **User confirms usual Macintosh HD desktop return.** Fresh build/default/
  protection checks remain for M5. No settings changes, reinstall or retry;
  boot022, installed m1n1 and clean client pin unchanged.
* M5: read `native/boot/stage-b-2026-10-13-attempt3-result.md`, perform read-only
  return checks, then investigate matching-build symbols and pinned pre-kernel
  hardware setup offline. Preserve the passing observation gate. This one
  attempt is consumed; no new live session or boot-setting changes authorized.

## 2026-10-13 · M1: boot022 intake PASS; ready for authorized attempt 3

* Pulled `3c7eae1` (descendant of `bf79263`) and read the current handoff.
  Downloaded private boot022 to its own ignored directory; verified the
  Git-tracked archive checksum **before extraction**, then offline launcher
  verification and all **13 intake-file hashes/declared revision PASS**.
* Archive (16,717,590 bytes):
  `b59db87bee50f5a2b57f65ea54e9ecd9fc07d410251bb38175001ac056ee6862`.
  Intake manifest:
  `862391dd99ee93d07c196e502196cefc869b2549274d6139d781f564b4bc50a0`.
  New receipt: ignored `build/native-intake/receipts/boot022.json`.
* **31 launcher + 5 framebuffer + 4 actual pinned-ADT tests PASS** locally,
  all offline. Reran ADT cases because the changed FDT gate/test fixture is
  in that path. Prior 20 USB tests remain applicable to unchanged selector/
  client. M5's C/serializer/intake tests are separate reported evidence.
* Reviewed source hashes match the checklist. Clean client stays pinned at
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. Compared actual package files:
  only the Stage-B DT differs; kernel/initramfs/m1n1 and other payloads match
  boot021. The installed **boot021 m1n1 marker is correct**; no reinstall.
* M5 policy prerequisite is already PASS per `3c7eae1`: user-supplied original
  Full/lab Permissive JSON, both exit 0, reviewed by M5. No duplicate check.
* Separate ignored `boot022-stage-b-attempt3.json`/`.md` evidence prepared;
  earlier receipts and attempts preserved. **Ready for the authorized Stage B
  attempt 3**, after the human selects the existing lab and reports proxy ready.
* **Attempt 3/Linux NOT RUN; current live checks NOT RUN.** No USB opened,
  settings changed or target commands sent during intake. One invocation only,
  then observe kernel/PID 1/online_cpus=1/60-second liveness within the documented
  limits and return to Macintosh HD. No retries or boot-setting changes.

## 2026-10-13 · Agent B: post-attempt-2 policy check received and accepted

* User supplied the requested read-only helper JSON: original **Full**, lab
  **Permissive**, both exit 0. B reviewed this output, not an independent rerun.
  This completes the outstanding M5 policy prerequisite for attempt 3.
* Remote reviewed through `bf79263`; no new M1 boot022 intake report visible.
  M1 verifies boot022 and confirms ready directly to the human before restart;
  no repeat policy check or additional M5-agent approval loop is needed.
* Documentation only; no code/payload, security, volume, default or boot-object
  changes. Existing offline tests apply. Attempt 3 NOT RUN; native Linux NOT RUN.

## 2026-10-13 · Agent B: boot022 removes confirmed framebuffer packaging blocker

* Code/instructions pushed as `0bea8f2`; private prerelease
  `native-j716c-boot022` published. GitHub reports both assets uploaded and
  the archive digest/size exactly match the local verified artifact.
* Reviewed M1 `9516e0c`: attempt 2 uploaded RAM payloads, but no Linux handoff.
  Actual boot021 DT lacks the node pinned m1n1 expects; its C function returns
  success without creating that node. This is a confirmed package defect.
* Implemented a DT-only correction, plus offline/prepared framebuffer validation.
  Kernel/initramfs/m1n1 unchanged. No rebuild, Recovery or reinstall required.
* Six actual pinned C/libfdt cases PASS with ASan/UBSan in the isolated ARM64
  VM; old-package failure reproduced. 31 launcher + one real serializer case
  PASS in VM; five framebuffer and seven intake cases PASS on host. Real
  archive round trip, 13-file intake and offline launch verification PASS.
* Boot022 archive: 16,717,590 bytes, hash and toolchain recorded in
  `virtualization/jobs/022-framebuffer-handoff/RESULTS.md`. VM stopped; quiet
  locks released. No physical performance benchmark or native Linux execution.
* Fresh independent return checks: original Macintosh HD/build 25G83,
  System/Data FileVault, SIP/authenticated-root, AC and staged m1n1 hash PASS.
  Fresh policy JSON requested, pending; default/installed object not queried.
* Next: M1 verifies new boot022 while M5 remains in macOS; after policy check,
  one reviewed attempt 3, visible PID 1/one CPU/60 seconds and Macintosh HD
  return. Native fix NOT TESTED; Linux NOT RUN. Instructions updated for M1.
* Fastest Omarchy path: visible native liveness → interactive access/rootfs →
  ARM64 desktop, then measured GPU/SMP/power enablement. Driver research follows
  the actual next failure rather than delaying this concrete handoff repair.

## 2026-10-13 · M1: Stage B attempt 2 stopped at prepared-DT framebuffer gate

* One corrected attempt at `993a6af`: **exit 1, 10.202 s**, UTC
  2026-10-14 01:58:58.489367–01:59:08.692220. Package/primary/target checks
  passed; corrected ADT root access and initial board/framebuffer checks passed.
* RAM payload upload completed. Prepared-DT validation stopped with exact
  **`no enabled boot framebuffer; observation path absent`** at `fdt.py:90`,
  called by `launch.py:113`. No Linux handoff or `kboot_boot`; **Linux NOT RUN**.
  Live packaged-marker verification PASS. Missing versus disabled/mismatched
  framebuffer node remains unresolved; no raw target DT was retained.
* Human confirms return to the usual **Macintosh HD desktop**. Photo shows
  m1n1 DT preparation ending at `FDT prepared` (address omitted), consistent
  with the controller's subsequent rejection. A freeze is not established.
  Linux NOT RUN; fresh build/default/protection checks NOT CHECKED this attempt.
* Boot021, launcher and clean client pin unchanged; no volume/security/default/
  boot-object changes, no reconnect or retry. Existing offline tests remained
  valid and post-pull package verification passed. Attempt 1 evidence preserved.
* Separate sanitized result: `native/boot/stage-b-2026-10-13-attempt2-result.md`.
  Next: M5 read-only return checks and offline framebuffer investigation.
  The one corrected attempt is consumed; no further live session authorized.

## 2026-10-13 · Agent B: first Stage B stop reviewed; corrected attempt 2 ready

* Reviewed/integrated M1 `fff8b95`/`1635ff0`: target checks passed, preflight
  KeyError before upload/handoff, return confirmed, root-lookup defect fixed
  offline. Verified LazyADT/root semantics against local clean-pinned source.
  The defect fits the recorded checkpoint; exact live throw site stays uncertain.
* Reran all 31 corrected launcher tests and real boot021 offline verification:
  PASS. Reviewed M1's four pinned-parser synthetic tests and passing report;
  did not claim an independent rerun of those dependency-based tests. No new
  launcher, kernel, DT, initramfs, selector or m1n1 changes.
* Independent read-only return checks: original root/build 25G83, original
  System/Data FileVault, SIP/authenticated-root, AC, no project VM processes,
  and staged m1n1 hash/size match. User supplied fresh original Full/lab
  Permissive JSON, both exit 0; default selection/installed object not queried.
* User requests next-boot preparation and M1 repository handoff. Prepared one
  corrected Stage B attempt 2, using existing readiness without another
  permission/readiness-message loop. Preserve attempt-1 evidence. M1 must pull,
  confirm exact source hashes/pin/package, and make a new evidence record
  before one live launcher invocation. No code or payload rebuild needed.
* Refined checkpoint collection to distinguish utility setup, ADT root access,
  framebuffer, upload and handoff, retaining safe explanations. Same bounded
  one-core RAM diagnostic, no Linux NVMe/cpufreq, no new volume/security change.
* Ready for human lab boot, one M1-controlled attempt, then Macintosh HD return.
  No reboot/USB/native Linux action or benchmark in this review. Linux remains
  NOT RUN; attempt-2 outcomes must be recorded from actual observations.

## 2026-10-13 · M1: Stage B preflight failed; return confirmed; ADT lookup fixed offline

* Single authorized launcher attempt at `fff8b95`: **exit 1, 1.135 s**, UTC
  2026-10-14 01:38:53.644283–01:38:54.779211. Package/USB identity and target
  chip/packaged-marker/secondary checks passed; **KeyError** before board/
  framebuffer confirmation, payload upload or Linux handoff. No retry.
* Live packaged m1n1 marker check is now **PASS**. **Linux remains NOT RUN**;
  kernel/PID 1/one-CPU/60-second screen milestones were not reached.
* User reported “heap limit” (normal utility setup output in pinned source)
  and confirms return to Macintosh HD. New post-attempt build/default/security
  checks are not reported. No volume/security change, no reconnect during diagnosis.
* Offline: confirmed `utils.adt["/"].compatible` misuses the pinned ADT API;
  root access is `utils.adt.compatible`. Corrected locally, retained board/CPU/
  DT gates and added real pinned-parser regressions with synthetic data.
  **31 launcher + 4 new ADT tests PASS; real package offline verification PASS**.
* The defect matches the live checkpoint/type, but the raw exception argument/
  traceback was not retained, so the precise live throw site remains uncertain.
  Boot021/client pin unchanged; fix has not been tried on hardware.
* Full sanitized result/investigation: `native/boot/stage-b-2026-10-13-result.md`.
  M5 should review and perform read-only return checks. **No retries**; current
  task is offline diagnosis/reporting, not a new boot authorization.

## 2026-10-13 · M1: ready for the authorized Stage B attempt

* Pulled/read authorization `b06c56e19a172771866c6e8c8c9a490db105cc84`
  and the exact Stage B checklist. User authorizes one RAM Linux attempt after
  this readiness report, then Macintosh HD return, preserving original Full
  Security with no volume/security changes, retries or additional setup.
* Documented offline launcher verification **PASS**. **31 launcher, 20 USB
  (including four upstream fake-transport cases), and 7 intake tests PASS**:
  58 cases total, each suite exit 0. No device was opened by these tests.
* Rechecked all **13 received boot021 files** against the retained receipt and
  SHA256SUMS against the tracked digest
  `9d2b9ec1ae9dad601fb25a6536e838b57ab436160ab6ceddf208b764de41f581`.
  Payload/receipt unchanged; client clean/pinned to
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba`.
* Launcher SHA-256:
  `96af0a81b332376d5707a8e0d52aab6aca08959743d41f510b994772ed0f8364`.
  Shared USB selector SHA-256:
  `72cc8c2a916b8964b2e4b5afc4c1aac22fe8031a2c2f8658df6882b063a47137`.
* Prepared fresh ignored `build/native-intake/results/boot021-stage-b-authorized.md`
  from the current template, plus a sanitized JSON record. They retain Git/code/
  procedure/package provenance and prior Stage A PASS separately. Prior screen
  preparation is historical; this authorized-session record is current.
* **Ready for the authorized Stage B attempt.** M1 will guide one lab boot,
  execute the documented `--launch --device auto` command once after the human
  reports m1n1 running, observe checkpoints/screen milestones, then guide return.
  No separate handshake, upstream shell/launcher or secondary startup.
* At this readiness checkpoint **Stage B/Linux and live target-version checks
  remain NOT RUN**. Runtime checks occur only during the authorized attempt.
  The controller deadline is 180 seconds; screen observation ends at the
  60-second liveness message, explicit failure or 120 seconds after handoff.
  M5 read-only return verification follows the user's return report.

## 2026-10-13 · Agent B: one Stage B RAM boot authorized, awaiting M1 readiness

* User approved one Linux RAM attempt after M1 confirms readiness, then
  Macintosh HD return, with original Full Security and no volume/security
  changes. Updated the checklist and coordination handoff; no repeat approval
  is needed for this scope.
* Rechecked original root/build/FileVault, AC power, no project VM processes
  and staged m1n1 hash/size against boot021. The prior-turn fresh user-supplied
  Full/Permissive JSON remains the current policy baseline.
* No M1 readiness report after `e2c0cc7` was visible at this preparation
  checkpoint. M1 pulls this authorization, verifies its offline controller
  suite/package and confirms ready before human shutdown.
* Documentation only: launcher, selector, payloads and client pin unchanged.
  Existing tests apply; no reboot, live USB, kernel handoff or new benchmark.
  Linux/Stage B stays NOT RUN until actual screen/controller evidence arrives.

## 2026-10-13 · Agent B: Stage A reviewed; Linux launcher USB blocker fixed offline

* Fast-forwarded M1 commits `70ad452`/`974e894`. One physical P_NOP succeeded
  in 0.158 seconds (exit 0); user confirmed Macintosh HD return. This is proxy
  evidence, not native Linux or live build-marker verification.
* Independent read-only return checks: original Macintosh HD, 26.6.2/25G83,
  original System/Data FileVault on, SIP enabled, original authenticated-root
  enabled (selected by name in the same live csrutil prompt). Staged m1n1 is
  still 3,932,160 bytes with the expected boot021 SHA-256. Installed object
  and default startup selection were not independently queried.
* The user supplied fresh read-only policy JSON after this Stage A return:
  original Full and lab Permissive, both exit 0. Privileged noninteractive
  execution required a password, so this evidence is the user's output, not
  a separate agent rerun. No policy, volume, payload or default-setting writes.
* Found the same P_01 filename assumption in Stage B's launcher. Moved M1's
  validated descriptor selector into `usb_identity.py`, reused it at live
  connection time and added `--device auto`. Missing/ambiguous/wrong/stale
  interfaces stop before opening. Paths/raw registry remain private in memory.
* The launcher owns/closes the serial transport even on interface-init failure,
  restores its deadline handler, redacts transport errors and reports safe
  preflight/upload milestones. Existing chip/build/secondary/effective-DT gates
  and fixed arguments remain. Boot021 binaries/manifest/client pin unchanged.
* Validation: **31 launcher + 16 stdlib USB identity/CLI + 7 intake tests pass**;
  real local boot021 verifies offline. Tests cover wrong pin/device, ambiguity,
  no offline discovery, timeout/interruption/cleanup and existing DT/CPU gates.
  The unchanged four upstream serializer handshake cases remain for M1's
  configured environment (the combined M1 USB suite still has 20 cases).
* Prepared `tools/m1n1-client/stage-b-instructions.md`: exact offline checks,
  proposed one-attempt RAM launch, controller/screen time bounds, no automatic
  retry, native PID-1/one-CPU/60-second milestones and macOS return evidence.
* Next: M1 verifies the changed controller; user approves one Stage B session.
  No USB port was opened, Linux launched or M5 restarted in this review.
  Native Linux/Omarchy, efficient idle/DVFS, SMP and G17 acceleration remain
  unvalidated. Asahi's current M5 table still lists these hardware blocks TBA.

## 2026-10-13 · M1: Stage A P_NOP passed; Macintosh HD return confirmed

* User started a new Stage A attempt after checker fix `70ad452`. On M1,
  discovery and connection-time re-identification found **one primary** among
  two modem interfaces: **VID/PID 1209:316d, CDC data interface 1**. No callout
  names, serial numbers or raw registry output are retained in the handoff.
* Actual command: `tools/m1n1-client/run.sh tools/m1n1-client/usb-check.py --connect`.
  **PASS, exit 0; one P_NOP replied in 0.158 seconds**, within the 10-second
  deadline. UTC start **2026-10-14T01:13:02.764830+00:00**, end
  **2026-10-14T01:13:02.922801+00:00** (2026-10-13 evening in America/New_York).
  The port closed; no retries, feature negotiation, memory/register requests
  or boot/launcher requests were sent by M1.
* After the guided power-off/held-power picker return, the user confirmed:
  **back at the usual Macintosh HD desktop**. This is user-observed return,
  not remote M5 inspection. Current build, default selection and protection
  states have not been freshly rechecked after this attempt. Earlier original
  Full/lab Permissive and FileVault/SIP/authenticated-root results are baseline.
* Local sanitized evidence: ignored
  `build/native-intake/results/stage-a-20261014T011302Z.json`, now updated with
  user-confirmed return. Boot021, original intake receipt and clean client pin
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba` are unchanged.
* This validates descriptor-based primary selection and a responding m1n1
  proxy on this setup. **Live target-version verification, Linux/Stage B and
  native Omarchy remain NOT RUN.** No runtime-version or Linux compatibility
  claim follows from P_NOP. No new test was run for this documentation update.
* M5 agent next: review the evidence and perform the planned read-only return
  checks. Stage A handshake and desktop return succeeded; do not repeat setup
  or automatically start another boot. Stage B requires separate authorization.

## 2026-10-13 · M1: Stage A stopped before handshake; USB naming fixed offline

* Controlled M5 m1n1 boot reached `Running proxy...` (user/screen observed).
  M1 discovery saw two modem callouts, but neither matched the checker's
  hard-coded `P_01` suffix. No serial port was opened and no P_NOP was sent.
  This was an identification stop, not a failed USB exchange. User confirms
  subsequent return to Macintosh HD. No fresh post-attempt protection check
  or default-selection check has been reported; the earlier checks are baseline.
* Pinned m1n1 source explains the assumption: `usb_build_serial()` uses the
  ADT serial when available; `P-0` is only the fallback. Descriptors identify
  VID/PID 1209:316d, primary CDC control/data interfaces 0/1 and secondary
  virtual UART 2/3. `usb.c` assigns the primary pipe to console/proxy. USB0,
  USB1 and USB2 screen labels do not identify the host CDC callout role.
  No actual callout names or photographs are retained in the repository.
* Fixed the local checker to walk cached macOS IORegistry USB ancestry and
  require exactly one matching primary data interface 1/class 0x0a. Missing
  metadata, unrelated devices, secondary interfaces, ambiguity and stale or
  linked/non-device paths stop before opening. There is no filename fallback.
  Bare `--connect` re-identifies the sole primary; paths/serials/raw registry
  stay in memory and are not printed or saved. Printed results include UTC
  start/end and elapsed time for the eventual single handshake.
* Validation: **20 offline tests pass**, including synthetic fallback and
  serial-derived names, secondary/wrong/missing/ambiguous identity, stale paths,
  privacy, no-open discovery and no retries. Fake transport verifies one
  serialized P_NOP with zero arguments, the 10-second alarm and closure on
  success, timeout and initialization error. M1's read-only discovery with
  M5 back in macOS finds no primary and stops without opening any port.
* Boot021, ignored intake receipt and clean client pin
  `57a9339ffd1876e78297b17d34dece8cff8fa1ba` are unchanged. No target commands,
  security changes, installations or boots were performed during this repair.
* **NOT RUN:** live USB/P_NOP, live target-version verification, Linux and
  native Omarchy. The new metadata mapping is offline-tested, not yet verified
  with M5 in m1n1. This request prepares another Stage A attempt; do not start
  one automatically. When the user starts the next session, use the revised
  checklist, one bounded handshake without retries, then original-macOS return.

## 2026-10-13 · Agent B: Stage A authorized; M1/human execution handoff ready

* User approved one m1n1 boot, one USB handshake and return to Macintosh HD,
  preserving Full Security. This lifts the Stage A hold only, not Stage B/Linux.
* Rechecked current root Macintosh HD/FileVault, staged m1n1 package hash/size,
  AC power and no project VM processes. The user's fresh Full/Permissive policy
  result from the preceding turn remains the pre-session baseline.
* Updated the M1 checklist with explicit scope, one-time picker selection,
  unchanged default/security settings, one 10-second-bounded P_NOP, no retries,
  power-off/held-power return and sanitized outcome reporting. M1 confirms it
  has the instructions before the human shuts down the M5.
* No payload/client/handshake code changed, so prior offline tests remain valid.
  No reboot or live USB action performed here; Stage A results remain NOT RUN.
  Next: M1/human performs the approved session and publishes actual evidence.

## 2026-10-13 · Agent B: installed m1n1 handoff reviewed; return checks complete

* Reviewed/integrated M1 commit `c6f2c6f`: lab-only policy/install succeeded,
  incidental native m1n1 screen reached `Running proxy...`, original desktop
  return/default restoration user-confirmed. No USB handshake or Linux boot.
* Independently checked current root Macintosh HD, build 26.6.2 / 25G83,
  original System/Data FileVault, SIP and original authenticated-root enabled.
  The numbered csrutil OS menu reordered between invocations; verified the
  original by selecting its name in the same interactive process. Record this
  as a tooling gotcha, not a protection failure.
* Staged m1n1 still matches package size/SHA-256. This rechecks the staged file,
  not the installed boot object or the incidental runtime version.
* User supplied a fresh read-only policy result after return: original Full,
  lab Permissive, both exit 0. Updated the local ignored policy helper with
  an explicit expected-lab argument; no policy writes or privileged rerun.
* Updated Stage A/first-boot instructions to reflect completed provisioning.
  No rebuild or repeat installation is needed. Recovery's missing shasum and
  the temporary sha256 adapter remain recorded in M1's original report; the
  pinned Recovery helper and staged binary were not modified.
* Next: separately authorized controlled m1n1 boot + one 10-second-bounded
  USB P_NOP, then macOS return; after review, the one-core RAM Linux test.
  No live/native test or benchmark was run in this review. Nothing yet
  establishes native Linux/Omarchy or macOS-class hardware performance.

## 2026-10-13 · M1: lab m1n1 installation and original macOS return complete

Evidence: human-entered commands on the M5, user-reported results and screen
photos reviewed by M1; no remote M5 query by M1. Only sanitized conclusions
are retained. Raw photographs, policy identifiers and credentials are not copied.

* Lab desktop build confirmed **26.6.2 / 25G83** before paired Recovery.
  Staged helper SHA-256 matched
  `e65636d03cfb7a7000f86810fdc8888e209b99bedaa1b36ca7a125de4bf72188`.
  Recovery lacked `shasum`; a temporary same-shell function accepted only
  `shasum -a 256 FILE` and delegated to `/sbin/sha256 -q`. No helper file
  or system tool was modified. The helper/payload checks then passed.
* Read-only preflight: **exit 0; original Full; lab Full; lab paired 1TR**.
  An initial mistyped readiness variable stopped the guarded operation;
  the corrected command subsequently reached authentication and succeeded.
* Authorized lab policy update succeeded: **lab Permissive, kernel CTRR
  Disabled**, with helper postcheck **original Full / lab Permissive / paired
  1TR**. The guarded installation rechecked policy and payload before kmutil.
* User reports **kmutil exit 0; Installed yes**, and final policy check
  **original Full / lab Permissive**. This completes boot-object installation.
* **Incidental m1n1 startup observed:** user released the power button early
  during the return sequence. Their photo shows m1n1 screen output/logo and
  `Running proxy...`. User reports promptly powering off, then successfully
  returning to the usual Macintosh HD desktop and selecting **Macintosh HD
  as the default startup disk**. This is screen evidence of m1n1 execution,
  not a completed Stage A test or evidence of Linux execution. Duration and
  exact running version were not verified; USB initialization text does not
  establish a controller connection or a successful P_NOP exchange.
* **NOT RUN:** live USB connection/P_NOP, live target-version check, Stage A
  controlled handshake, Stage B/native Linux and native Omarchy. No launcher
  was run by M1. No Linux boot, liveness or performance result is claimed.
* Boot021 package/ignored intake receipt are unchanged. M1 rechecked the clean
  client pin: `57a9339ffd1876e78297b17d34dece8cff8fa1ba`. No new offline
  test run was needed for this documentation-only update; prior results stand.
* Next: M5 agent reviews this handoff and can verify original macOS protections
  read-only after return. The Full/Permissive result above was observed in
  Recovery after installation; post-return policy/SIP/FileVault checks have
  not been newly reported. Do not repeat installation. Wait for explicit
  Stage A authorization before any controlled m1n1 boot or USB connection;
  Stage B requires its own approval.

## 2026-10-13 · Agent B: authorized lab Recovery installation handoff ready

* User explicitly approved lab-only Recovery setup, Permissive Security,
  disabling kernel CTRR and m1n1 installation, preserving original Full
  Security. Earlier policy/install holds are superseded for this scope.
* Rechecked root Macintosh HD/FileVault, lab group separation and m1n1
  hash/size. AC power; no project VM process. Opened Startup Disk: it already
  shows iLinux Boot Lab selected. No selection change or Restart click by B.
* Added an original read-only `kernel/native-enablement/recovery-preflight.sh`.
  It checks exact internal APFS mounts, separate groups, build/payload,
  original/lab Full policy and lab paired 1TR, keeping identifiers in memory.
  It supports postchecks requiring original Full/lab Permissive. Staged a new
  copy beside m1n1 on verified lab Data; reread SHA-256 matches source:
  `e65636d03cfb7a7000f86810fdc8888e209b99bedaa1b36ca7a125de4bf72188`.
* Validation: 21 synthetic preflight cases (valid + 20 failures), seven
  documented-operation guard cases and all five documentation shell blocks
  pass. Tests use stand-ins; no real policy/install operation. The real
  read-only plist helper correctly identifies Macintosh HD.
* Refreshed primary Apple pairing and Asahi installation references, checked
  this host's bputil/kmutil help, and prepared one-at-a-time guarded commands.
  Policy failures prevent installation; final checks keep original Full.
* **Pending human execution:** after M1 pulls the handoff, restart into lab
  macOS, shut down/hold power for paired Recovery, run sections 5–6, then
  return to Macintosh HD and restore its default selection. No boot-policy
  change, custom-object installation or restart has occurred in this session.
  Stage A/P_NOP and native Linux/Omarchy remain **NOT RUN** and separately gated.
* Integrated M1 commit `1420572`: offline Stage A checklist and Stage B
  evidence draft are prepared, package hashes/client pin unchanged. Both
  agents' progress entries are preserved; current lab authorization is above.

## 2026-10-13 · M1: Stage A instructions and Stage B evidence draft prepared offline

* Fast-forwarded to `1607f2a` (includes requested `2438c01`) and read the current
  staging/policy handoff. B reports original/lab Full Security, both exit 0,
  from user-provided read-only JSON; M1 has not independently queried policy.
* Added `tools/m1n1-client/stage-a-instructions.md`: separately authorized
  discovery, one bounded P_NOP handshake, stop/return criteria and no automatic
  transition to Stage B. No instructions were executed against the target.
* Prepared ignored `build/native-intake/results/boot021-stage-b-prepared.md`
  from the updated result template, with source/manifest/payload hashes,
  proposed fixed invocation/arguments and separate controller/screen deadlines.
  Actual timestamps/results remain NOT RUN or NOT OBSERVED.
* All 13 package files still match the existing receipt. Boot021, receipt and
  clean client pin `57a9339ffd1876e78297b17d34dece8cff8fa1ba` are unchanged.
* Wait for explicit Recovery/security/custom-boot and separate Stage A/B
  authorization. USB/P_NOP, live target-version, native m1n1/Linux/Omarchy
  remain **NOT RUN**. No reboot, policy write, live connection or launch.

## 2026-10-13 · Agent B: user-provided policy check passes for both installations

* Reviewed the user's sanitized output from the M5 read-only helper:
  `read_only: true`, original `exit: 0, mode: Full`, lab `exit: 0, mode: Full`.
  This resolves the pending post-return policy check. Evidence is the user's
  supplied command output; B did not independently rerun the privileged query.
* The already verified m1n1 file remains staged on lab Data. No new host write,
  startup/security change, custom boot installation or restart was performed.
* Next: obtain the user's explicit authorization for the prepared lab-only
  Recovery/security/custom-boot procedure. Recheck recovery pairing and the
  target volume group in Recovery before any write. Preserve original Full
  Security. Stage A and Stage B live tests remain separately gated and **NOT RUN**.

## 2026-10-13 · Agent B: m1n1 file staged on lab Data; boot settings unchanged

* User authorized staging m1n1 while preserving original macOS. Rechecked
  the mounted lab System/Data roles and shared volume group, its separation
  from the original group, and original FileVault. Destination parents are
  real directories on lab Data; the destination file did not exist.
* Created only `Users/Shared/iLinuxBoot/m1n1.bin` under
  `/Volumes/iLinux Boot Lab - Data`, with exclusive creation and no overwrite.
  Reread bytes equal the source and tracked manifest: **3,932,160 bytes**,
  SHA-256 `ff75f4a919d8469530834787d4e53f378892d4f4e80aed4f9affbf5172072664`.
  Sanitized local receipt: ignored `build/installer-verification/m1n1-staged.json`.
* Gave the user the administrator-only read-only policy helper command for
  their M5 Terminal. Its result is still **PENDING USER CHECK**; neither OS's
  current policy mode is inferred from earlier results. No raw policy/IDs saved.
* This is file staging only. No custom boot object installed, no startup-disk
  or security change, and no restart. Original System/personal files untouched.
  Boot021 and client pin unchanged. Live USB/P_NOP, native m1n1/Linux/Omarchy
  remain **NOT RUN**.
* Next: review the user's sanitized policy output; obtain explicit approval
  for lab-only policy/custom-boot setup before the paired-Recovery restart.
  M1 can pull this handoff and prepare the existing result template offline.

## 2026-10-13 · Agent B: M1 return report reviewed; native observation plan prepared

* Reviewed/fast-forwarded M1 commit **f34970e**. It records the user's successful
  lab setup/boot at 26.6.2 / 25G83 and return to original Macintosh HD. It does
  not claim any m1n1 or Linux boot.
* Independently read the returned M5: original root Macintosh HD, same build,
  FileVault/SIP/authenticated-root enabled. Lab System/Data are in one group
  distinct from the original; mounted lab metadata confirms the matching build.
  Lab FileVault is off, as planned. About 968.43 GB of container space is free.
* Rehashed packaged m1n1: expected 3,932,160 bytes/SHA-256 match. Lab payload
  staging is absent. No copy, policy write, custom-boot install or live test run.
* **Remaining check:** current per-OS boot-security modes need administrator
  authentication. `sudo -n` is unavailable and computer-use safety review
  blocked opening Terminal. A local read-only helper was prepared but **NOT RUN**;
  no workaround or security change was attempted. Original Full Security before
  installation remains historical evidence, not a fresh post-return result.
* Updated first-boot plan/result template with package provenance, P_NOP,
  preflight/handoff, on-screen kernel/PID 1/CPU/memory/interrupts, 60-second
  heartbeats and return evidence. Specified the proposed screen time limit and
  distinguished it from the existing controller deadline. No native USB console
  is promised; blank output requires a logging plan before further attempts.
* Next: finish read-only policy verification, stage the exact boot object, then
  separately authorized lab-only policy/custom-boot work, Stage A and Stage B.
  All live USB/m1n1/Linux/Omarchy results remain **NOT RUN**.

## 2026-10-13 · M1 handoff: lab setup and return to Macintosh HD succeeded (user-observed)

* User completed the installer-managed restart and Setup Assistant, reached
  the iLinux Boot Lab desktop, and reported `sw_vers` **26.6.2 / 25G83**.
* After guidance to shut down, use startup options and select Macintosh HD,
  the user confirmed: "I'm back at my usual Macintosh HD desktop now."
  Lab first boot/setup and return to the original desktop are therefore
  confirmed by the user's observations, not remote inspection by M1.
* No post-return original-build or security-state checks have been reported
  yet. Do not infer current Full Security/SIP/FileVault status from the return
  alone. M5 agent should perform the planned read-only verification next.
* Verified boot021 package and m1n1 client pin are unchanged. Live USB/P_NOP,
  live target-version check, native m1n1, native Linux and native Omarchy
  remain **NOT RUN**. No security/custom-boot stage is authorized by this result.

## 2026-10-13 · Agent B: lab volume created; macOS installation in progress

* User authorized lab-entry setup while preserving original macOS and stopping
  before boot-security changes. Created one empty **iLinux Boot Lab** APFS
  volume in the original internal container, without resizing partitions or
  setting a quota/reserve. Existing-volume names/roles/FileVault states match.
* Read-only original-policy check reports **Full Security**. SIP and authenticated
  root are enabled; FileVault is on. Current OS **26.6.2 / 25G83**, AC/100%,
  about 997.93 GB free after creation. No project QEMU/vzrun processes running.
  Backup completion is user-reported; destination disconnected, no content recheck.
* Full installer verification repeated: PASS. The ordinary Apple GUI opened
  successfully with no security override. The user authorized its displayed
  license; after disk selection B observed **iLinux Boot Lab** as the explicit
  installation destination, not the original Macintosh HD.
* **Partial completion:** volume created and installer destination selected.
  During the handoff the GUI advanced to installation progress, still explicitly
  targeting the lab. Completion, first lab boot and original-macOS return checks
  are unverified. No security change, custom
  boot object, startup-disk change or restart has been performed by B.
* Prepared the human/M1 restart handoff at the top of
  `kernel/native-enablement/boot-entry-setup.md`. Save remaining work and let
  Apple's installation/restarts finish, use a local lab account,
  verify the matching build and return to original macOS. No Recovery/security
  work yet. Live USB/P_NOP, native m1n1/Linux/Omarchy remain **NOT RUN**.

## 2026-10-13 · Agent B: installer contents verified without security changes

* User authorized resolving verification and stopping before volumes/boot changes.
  Found the installed SharedSupport.dmg also contains Apple's original XAR
  InstallAssistant package; the signed postinstall script explains that layout.
  Inspected only as data; no scripts or installer code executed, no images mounted.
* `pkgutil --check-signature`: **signed Apple Software**. Gatekeeper's **install**
  assessment: accepted, **Apple Installer**. Both exit 0. Official catalog and
  embedded metadata identify **26.6.2 / 25G83**, product `140-93587`.
* Verified compressed XAR table against the catalog and signed stored checksum;
  every archived/extracted checksum for all five entries passes. Compared the
  signed Payload against the installed app: **695 files, 226 directories,
  26 symlinks**, zero mismatches or unexplained additions. Three executable
  signatures pass strict/all-architecture Apple-anchor verification.
* The generic whole-app custom-omit-rule rejection remains unchanged. It was
  explained and independently checked, not suppressed or relabeled as a pass.
  No Gatekeeper exception, quarantine removal, re-signing or weakened policy.
* Added a read-only pinned-product verifier; actual run PASS and **11 synthetic
  regressions PASS**. Apple artifacts and raw receipts remain local/ignored.
  No second 18 GB download. See `native/boot/macos-installer-download.md`, D-046.
* Reviewed/integrated M1 report `dfdf8cf`: package/13 files and 26 offline tests
  pass, clean client at agreed pin. Its published observations remain below.
* Next: separately approved lab provisioning. Installer launch, live USB/P_NOP,
  native m1n1/Linux/Omarchy remain **NOT RUN**. No volume, boot policy, startup
  selection, security setting or reboot changed. If a later normal installer
  launch is blocked, stop for that specific failure; no override is authorized.

## 2026-10-13 · M1 agent: boot021 offline verification complete; live checks NOT RUN

* **Verified checkout:** `58dc2baffceda76d546b0e6fb8f101089dfd35b8`, obtained
  by a clean `git pull --ff-only`. These are the M1's observed results from
  that handoff; this report was added after pulling B's later preparation notes.
* **Archive:** downloaded private prerelease `native-j716c-boot021` and matched
  `ilinux-j716c-boot021.tar.gz` against Git's checksum **before extraction**:
  `b534680fc25dff78d8eaecfb96ed5b9733a3f408ae20cb4947722cb8163edc15`.
* **Verifiers:** offline launcher PASS against the repository manifest; intake
  PASS for all 13 files and the declared m1n1 revision. The tracked SHA256SUMS
  digest matched `9d2b9ec1ae9dad601fb25a6536e838b57ab436160ab6ceddf208b764de41f581`.
* **Tests:** 17 launcher + 7 intake + 2 fake-serial USB tests passed (26 total).
  LLVM 23.1.3 passed ARM64 assembly, link, objcopy, nm and disassembly checks.
* **Client:** clean, pinned to `57a9339ffd1876e78297b17d34dece8cff8fa1ba`.
  Package revision agreement is an offline check, not a live version observation.
* **Receipt:** retained locally at ignored `build/native-intake/receipts/boot021.json`,
  timestamp `2026-10-13T20:02:34.601710+00:00`, with `boot_authorized: false`
  and `target_version_observed_live: false`. Payloads remain under ignored
  `build/native-boot-download/`; neither binaries nor the local receipt are committed.
* **Live status:** USB handshake/P_NOP, live target-version check, native m1n1,
  native Linux and native Omarchy **NOT RUN**. Discovery only found no USB
  modem paths; no serial port was opened. This is not a failed cable test.
* **Ready for the next coordinated step:** no offline verification blockers.
  Physical testing remains on hold pending boot-entry provisioning and explicit
  authorization; B's installer assessment issue remains separately unresolved.
  No `--connect`, `--launch`, upstream launcher, boot installation, disk/security
  change or reboot was performed by the M1 agent.

## 2026-10-13 · Agent B: matching installer downloaded; native checks NOT RUN

* User authorized the 26.6.2 installer download only. Apple's softwareupdate
  completed successfully; `/Applications/Install macOS Tahoe.app` is present.
* Embedded asset plist confirms **26.6.2 / 25G83**. SharedSupport.dmg is
  18,384,624,402 bytes and passes hdiutil checksum verification. No disk image
  was mounted. Running macOS build and observed APFS volume names/roles match
  the pre-download state; no lab entry was created.
* `codesign` verification and Gatekeeper assessment reject the app's custom
  resource-envelope rules. Record this as unresolved, not as successful trust
  verification or proven corruption. Installer was not launched; no workaround
  or security exception was applied. See `native/boot/macos-installer-download.md`.
* User reports M1 offline verification finished; its published detailed receipt
  is still pending. Let M1 record its own observed results. Live USB/P_NOP,
  native m1n1, native Linux and native Omarchy all remain **NOT RUN**.
* Next: M1 publishes offline results; resolve installer assessment before a
  separately approved lab installation. No volume/boot-setting change or reboot.

## 2026-10-13 · Agent B: dedicated M5 entry procedure, no host changes

* Prepared `kernel/native-enablement/boot-entry-setup.md` at the user's request.
  Read-only checks found about 1.017 TB free, no lab entry, original FileVault
  enabled and the exact 26.6.2 / 25G83 Apple installer available (~18.4 GB).
* Proposed a second full macOS installation named `iLinux Boot Lab` in the
  current APFS container, then a lab-only custom m1n1 boot object. Described
  shared metadata/possible installer firmware effects and explicit approval.
* Checked local kmutil/bputil help, Apple pairing/volume instructions and Asahi
  stage-two source. The Recovery preflight checks separate System/Data group
  identity, payload/build and paired 1TR without saving identifiers.
* Validation: five shell blocks parse; a simulated valid preflight passes and
  eleven mismatch/error cases fail. Rehashed the actual 3,932,160-byte m1n1.
  No claim of actual Recovery, installer or native hardware validation.
* No installer downloaded; no volume, boot policy, startup setting or reboot
  changed. Next: M1 receipt, then separate authorization for the reviewed
  installation procedure, Stage A and eventually Stage B.

## 2026-10-13 · Agent B: first-boot package and corrected controller launcher

* User authorized preparation, launcher/instruction fixes and GitHub handoff,
  explicitly stopping before boot settings. Work is in the published checkout.
* Exported the three existing job-020 artifacts and matched every original
  checksum. Clean-linked unmodified pinned m1n1 in the Linux VM; prepared a
  Stage-B DT with NVMe/cpufreq disabled and a static diagnostic initramfs.
* Added an offline-default, checksummed launcher with no SMP-start, cpufreq-init,
  setup.py/PMU reset or shell. It checks chip/build/board, secondary state,
  framebuffer and the final DT before a separately approved handoff.
* Validation: 17 tests on macOS and ARM64 Linux, one real-proxy-serializer test,
  zero Stage-B schema diagnostics; diskless VM reaches PID 1 and sustains one
  CPU/heartbeats for 60 seconds. No native M5 compatibility result.
* Corrected the APFS boot-entry prerequisite, unsupported persistent USB/log
  assumptions, and HID provenance (object-tested separately, not in Image).
* Integrated M1 commit `33d99f7`, preserving its receipt tools. Seven intake
  regressions pass; its verifier accepts the actual package with boot approval
  still false. Sender manifest digest and revision metadata are included.
* Handoff: `native/boot/README.md`; job-021 results and manifest. Payload is a
  private prerelease asset, not a Git blob. M1 verifies offline and stops.
* Remaining: separately reviewed OS-entry provisioning and user approval,
  then physical P_NOP and RAM diagnostic. No boot/security/partition change.

## 2026-10-13 · Second-machine agent: native package intake ready, boot on hold

* Created ignored inbox/receipt/result directories under `build/native-intake/`.
  Added a streaming SHA-256 verifier using the sender's separately supplied
  manifest digest; checks required payloads and declared target revision.
* Recorded `57a9339ffd1876e78297b17d34dece8cff8fa1ba` as the client pin. The
  shared runner checks the revision and clean checkout before invocation.
* Seven synthetic intake regressions pass (valid receipt, corruption,
  manifest mismatch, revision mismatch, missing/extra content, links and
  traversal); both existing USB fake-transport tests pass with the pin guard.
* Added an approved-boot result template with provenance, observations,
  timeout/recovery and explicit NOT RUN defaults. No real package or result
  has been received, and no USB connection or boot command was attempted.
* Per user: wait for corrected single-core launcher and boot-entry procedure;
  upstream linux.py stays on hold. First live action is bounded handshake,
  followed only by approved diagnostic boots and recorded observations.

## 2026-10-13 · Second-machine agent: LLVM and non-mutating USB checker

* Installed a minimal official LLVM 23.1.3 macOS ARM64 toolchain inside ignored
  `third_party/`; SHA-256 matches GitHub's release asset digest. The archive
  is removed after extraction. No global install or PATH changes.
* Actual upstream ARMAsm builds `nop; ret` for ARM64 ELF: clang, lld,
  objcopy, nm and objdump pass, including exact expected instruction bytes.
* Added an explicit USB connection checker: only P_NOP, 10-second bound,
  no setup.py, feature negotiation, memory/register access or boot request.
  Fake-serial tests verify the serialized request and close-on-timeout.
* Default discovery opens nothing; no device is detected. Explicit serial
  opening can interrupt target autoboot into proxy mode. No M5 session run.
* Remaining: verified backup (user reports in progress), cable, approved
  target entry/version, physical check and checksummed Stage-B artifacts.

## 2026-10-13 · Second-machine agent: proxy client prepared offline

* Prepared ignored m1n1 checkout at the plan's `57a9339ffd1876e78297b17d34dece8cff8fa1ba`
  and a workspace venv with upstream-pinned construct/pyserial wheels.
* Python 3.9.6 imports proxy/proxyutils/shell/HV successfully; pip dependency
  check passes. The local offline checker opens no devices. No USB modem
  path is currently present, and no hardware session was attempted.
* User reports the M5 backup is in progress. Remaining: verified backup,
  data cable, target m1n1 entry/version, physical handshake, checksummed
  job-020 payload transfer, and LLVM tools for assembly-dependent operations.
* Flagged upstream shell's startup panic-counter reset and home-directory
  history, and `linux.py`'s need for `--compression none` with raw `Image`.
* Handoff/check command: `tools/m1n1-client/README.md`. No target boot,
  security change, host-wide package installation or upstream edit.

## 2026-10-13 · Second-machine agent: GitHub checkout setup

* Downloaded the private `nickyrice04/ilinux` repository on the user-designated
  second macOS machine; local `main` tracks `origin/main`.
* Git 2.50.1 is installed; GitHub CLI 2.102.0 authenticated as `nickyrice04`
  with credentials in the OS keyring. Git fetch and push dry-run succeeded;
  GitHub reports push permission. This entry is the real push verification.
* Set repository-local commit identity to the account's GitHub noreply
  address, fast-forward-only pulls and simple pushes.
* Recorded user authorization for GitHub handoffs and cross-machine
  coordination limits. No native boot, USB proxy test or build performed.
* Next: prepare/check the second-machine m1n1 proxy environment and cable
  before the separately authorized native gates. Ignored build artifacts
  and VM disks are absent from this checkout.

## 2026-10-13 · Agent B: native CPU dispatch, idle hooks and startup guard

* **Investigated:** REA/Ghidra completed six CPU/idle queries; 872 instruction
  words match original bytes and LLVM. `enableCluster` pseudocode is rejected;
  two bounded idle hooks and selected mapping/writer paths were reviewed.
* **Implemented:** an original read-only kernel-collection reference parser.
  Twelve PMGR dispatch entries resolve to exact symbols; eleven stored
  call-site discriminators agree. Seventeen synthetic parser tests pass on
  ARM64 Linux; all 43 analysis-tool Python tests pass on the host.
* **Corroborated:** a further 51-instruction slice connects the literal
  `clusters` property to the descriptor pointer read by the startup routine.
  This strengthens H2 but does not prove live branch/register semantics.
* **Implemented/tested:** a conservative public-m1n1 startup guard and
  actual-function harness: one baseline regression reproduced; eight patched
  cases pass under GCC and Clang ASan/UBSan. Mismatch has zero startup writes
  or shared-state changes. Complete patched `smp.c` compiles to ARM64 `smp.o`.
  The first object attempt exposed a missing copied header; setup fixed and
  the final batch passed. No boot image linked or deployed.
* **Next:** A can use the optional guard after testing the unmodified native
  baseline. B's remaining question is live branch/register-map selection,
  followed by GPU/display and idle/context restore. A owns native builds,
  DT validation and C's handoff. The analysis VM is stopped; B's lock released.
* **Handoff:** `reverse-engineering/findings/cpu-startup-2026-10-13/handoff.md`
  (F-076/F-077, D-042). No native compatibility or performance gain claimed.

## 2026-10-13 · Agent B: driver-interface REA and Linux input robustness

* **Investigated:** GPU/display, N1 network/Bluetooth, ANE host API, ISP,
  audio/mic and HID/shared transports. REA/Ghidra completed 17 functions;
  Apple LLVM and original bytes agree on 1,107 instruction words. Four
  whole-function pseudocode results are rejected; others remain reviewed
  static evidence with explicit unresolved dispatch/ownership.
* **Implemented/tested:** local DockChannel HID bounds/cleanup/rearm patch,
  against pinned Asahi source; seven actual extracted driver functions in
  ARM64 Linux. Ten baseline regressions reproduce, all pass after patch,
  plus three valid cases (Clang ASan/UBSan). Full kernel-object/native tests
  remain pending; the VM virtio-input driver is unchanged.
* **Measured:** synthetic parser median 29.581 → 29.868 ns/packet (+0.97%),
  six 10-million-packet runs. This is software overhead, not physical input
  latency or power. No hardware performance gain claimed.
* **Implemented:** original ACIPC geometry/span helpers and strict N1
  operational-config extraction; 8,525,654 arithmetic cases and 18 Python
  tests pass in Linux. Real AirshipDK ring functions were located behind
  DriverKit stubs and analyzed through a narrowly extracted ELF carrier.
* **Next:** A's native build can consume the standalone HID patch; B's
  next REA questions are N1 descriptors/ordering and ISP firmware startup.
  The tested ISP pool/scaler command IDs and sizes match existing Linux.
  C still configures a native installation only after the existing gates.
* **Handoff:** `reverse-engineering/findings/driver-interfaces-2026-10-13/handoff.md`
  (F-073–F-075, D-041). No macOS, boot, firmware or live-VM changes.

## 2026-10-13 · Agent B: isolated REA/Ghidra and native SMP evidence

* **Implemented:** diskless Linux analysis lab, Ghidra 12.1.4 ARM64 native
  decompiler build with JDK 21 and REA 6.4.0; safe kernel-payload/member
  extraction and provenance checks. No live Omarchy disk or A-owned changes.
* **Observed:** the actual ARM64e carrier includes PMGR/CLPC/SoCTuner/NVMe;
  the visible `.kc` files are Intel. Four REA driver dossiers obtained;
  all 554 instruction words independently cross-checked with LLVM and the
  original carrier. Three pseudocode results fail function-boundary checks.
* **Implemented/tested:** original evidence gate, sanitized ADT layout audit
  and portable C startup-mask prototype. The latter exercises existing SMP
  hypothesis H2 without MMIO. 24 Python tests pass on macOS and ARM64 Linux;
  C tests pass with Linux GCC and macOS ASan/UBSan, including 18-core
  uniqueness and 5,984 valid single-cluster masks.
* **Limits:** experimental Alpine provider environment; unknown collection
  fixups/cross-member dispatch; candidate mask semantics, RVBAR and physical
  SMP remain unverified. No native performance or compatibility gain claimed.
* **Handoff:** `reverse-engineering/findings/rea-native-2026-10-13/handoff.md`
  (F-070–F-072, D-040). Analysis VM stopped and `quiet` released. A continues
  vmpoll/F-050; agent C's native configuration role stays behind native gates.

## 2026-10-13 · Agent A, goal 4: fixed VA-API driver is the VM default

The user assigned agent A goals 4–7. Goal 4 done:

* **Shipped** `vm-integration/etc/environment.d/70-ilinux-vm-video.conf`, so
  desktop-launched `mpv`/FFmpeg use `mesa-virgl-video-ilinux` by default
  (lossless-download fix + NV12 decode), no `ilinux-video` wrapper (D-032).
* **Verified** after a fresh boot: a session-launched `mpv r2160.mp4` loads
  `/usr/lib/ilinux-va/virtio_gpu_drv_video.so`, `Using hardware decoding
  (vaapi)`, `VO: [gpu] 3840x2160 vaapi[nv12]`; download regression 0/180
  mismatched; GL and Vulkan unchanged (F-055).
* **Gotcha recorded:** `sudo -u omarchy` bypasses `environment.d`, so VM
  session tests must launch through the session (`systemd-run --user`).
* **Not done:** on-screen visual capture (hyprlock idle-lock blocked grim;
  decode is frame-exact and the zero-copy display path was validated earlier,
  F-048/F-051). A fresh floating-window power run is offered, not taken.
* **Goals 5–7 note:** A owns them per the user. B's RE/driver-interface work
  feeds A as evidence; A owns the native build/validation (5), backup prep
  (6) and the handoff kit (7). Confirm with the user if B expects to own any.

## 2026-10-13 · Agent A: DT compatible audit (and a correction)

Audited the draft t6050 DT's compatibles for probe-readiness. **Result: the
DT is already correct — schema-clean and probe-ready; no change needed.**

* **Correction:** my job-020 report of "248 DT schema warnings" was a grep
  error. The filter matched any log line containing `t6050`, which caught
  warnings for *other* Apple SoC DTBs whose allowed-enum text lists
  `apple,t6050-*`. Attributed by dtb-path prefix, **`t6050-j716c.dtb` has 0
  dtbs_check warnings.** Fixed the filter in `run.sh`; corrected F-056,
  RESULTS.md and AGENTS.md.
* **Probe audit** (`kernel/experiments/t6050-dt/probe-audit.sh`, run against
  the built tree): every bring-up-critical device matches a driver on its
  t6050 string or generic fallback (AIC, DART, mailbox, PMGR, NVMe, SART,
  pinctrl, cluster-cpufreq, WDT, I²C, UART). The only non-matches are the 18
  CPU cores (`apple,sotra-m/p`) — correct, as CPUs are core-enumerated and
  both names are already in `cpus.yaml` (like M4's `apple,donan-e/p`).
* Probe *matching* is confirmed; actual *probing* and firmware startup remain
  runtime questions for the first native session.

## 2026-10-13 · Agent A, goal 5+7: native kernel build and handoff kit

Per the user, goals 5 then 7 are prioritized; goal 2 is checkpointed below
and goal 3 deferred unless they block native work.

**Goal 5 (native kernel build + first-boot plan), in progress:**

* Read the native-enablement plan and both REA handoffs. Separated this
  machine's facts from inherited M5 Pro reports: m1n1 single-core boot and
  the SMP failure are M5 Pro reports (chip-id 0x6050); this unit is an M5 Max
  (also 0x6050), so single-core boot here is Likely, not Confirmed, and the
  SMP failure is not a local observation. Recorded in the first-boot plan.
* **Reproducible full build** as job `020-t6050-full-build` (runs in the
  Linux guest toolchain, not the live-VM measurement path): fetches pinned
  AsahiLinux/linux `77cb8f24`, applies the committed t6050 series (0001-0007,
  am exit 0), configures a 16 KiB-page bring-up kernel (framebuffer console,
  initrd, Apple drivers, dockchannel), builds `Image` + modules + DTBs, runs
  `dtbs_check`, builds the **real in-tree `dockchannel-hid` driver** baseline
  vs the a351bff hardening patch (new-vs-baseline warning diff), and makes a
  static diagnostic initramfs. Build results committed separately.
* **[First-boot plan](kernel/native-enablement/first-boot-plan.md):** the
  credible early-boot observation path is the **m1n1 USB proxy** (second
  machine, pre-Linux) plus the **framebuffer console** (simpledrm on mBoot's
  framebuffer) — **not** dockchannel-UART serial, USB Ethernet, keyboard or
  SSH (each needs a missing driver or a boot-policy change). Staged tests A-E
  with expected output, failure checkpoints and uniform recovery (RAM-only;
  force-off → macOS). The exact next physical test needing user approval is
  gate N1 + Stage A (m1n1 proxy reads chip-id 0x6050).
* Fixed two build-script issues found in the first run: no `/usr/bin/time` in
  the guest (removed), and non-idempotent re-runs (now reset+clean+re-am).

**Goal 7 (config-agent handoff kit):** `native/handoff/` — VM-only files not
to apply natively, what carries over, a hardware matrix with fallbacks
(consuming B's driver-interface findings, no RE duplicated), how agent C gets
network (USB Ethernet / the second machine, since N1 Wi-Fi has no driver),
a read-only `acceptance-checks.sh`, and guardrails.

**No native boot, host-security, partition, firmware or git-history change
was made.** No native support is inferred from VM success.

## 2026-10-13 · Agent A, goal 2: cross-vCPU wakeup latency (CHECKPOINTED)

Checkpointed 2026-10-13 and deferred per the user, pending native work. The
`cpuidle-vmpoll` interim fix is committed (`f4baf47`); the `TIF_POLLING_NRFLAG`
kernel change and idle-power re-measure are **not started**. Resume only if
latency blocks native development.

* **Root cause found (F-054).** A cross-vCPU wakeup costs about 21 µs
  (one vCPU: 1.6 µs; macOS: 3.8 µs). With Apple's in-kernel GIC,
  Hypervisor.framework parks an idle vCPU inside `hv_vcpu_run`, and arm64
  always IPIs the CPU it wakes.
* **Implemented:** `omarchy-arm64/kernel/vmpoll`, a cpuidle driver with a
  bounded POLL state before WFI. A/B/A results:
  * cross-vCPU: 21.2 → 13.3 → 20.9 µs;
  * unpinned: 36.6 → 13.3 → 39.8 µs;
  * same-vCPU unchanged; idle QEMU CPU unchanged.
* **Fixed:** `cpubench pingpong` now pins each end (`-c A,B`).
* **Deferred next (not started):**
  1. Repeat the matrix plus an idle-power ABBA under the `quiet` lock.
  2. Add `TIF_POLLING_NRFLAG` to arm64 in the VM kernel, build `vmpoll` in,
     rebuild the package and validate (IPI-free wakeups of polling vCPUs).
  3. Re-test F-050 (goal 3).

## 2026-10-12 · Linux Mesa video: lossless downloads and NV12 decode

* **Root cause found (F-054).** A cross-vCPU wakeup costs about 21 µs
  (one vCPU: 1.6 µs; macOS: 3.8 µs). With Apple's in-kernel GIC,
  Hypervisor.framework parks an idle vCPU inside `hv_vcpu_run`, and arm64
  always IPIs the CPU it wakes.
* **Implemented:** `omarchy-arm64/kernel/vmpoll`, a cpuidle driver with a
  bounded POLL state before WFI. A/B/A results:
  * cross-vCPU: 21.2 → 13.3 → 20.9 µs;
  * unpinned: 36.6 → 13.3 → 39.8 µs;
  * same-vCPU unchanged; idle QEMU CPU unchanged.
* **Fixed:** `cpubench pingpong` now pins each end (`-c A,B`).
* **Next:**
  1. Repeat the matrix plus an idle-power ABBA under the `quiet` lock.
  2. Add `TIF_POLLING_NRFLAG` to arm64 in the VM kernel, build `vmpoll` in,
     rebuild the package and validate (IPI-free wakeups of polling vCPUs).
  3. Re-test F-050 (goal 3).

## 2026-10-12 · Linux Mesa video: lossless downloads and NV12 decode

* Continued from commit `4d8987e`; audited existing kernel patches, VM,
  benchmarks and current Asahi evidence. The top native gaps are boot/SMP,
  G17 GPU/DCP and idle/DVFS, with precise uncertainties in
  `reports/bottleneck-priorities-2026-10-12.md`.
* **Implemented and installed** `mesa-virgl-video-ilinux 26.2.4-1` in the VM:
  opt-in NV12 H.264 decode plus lossless NV12/I420/YV12 CPU downloads.
  Source/recipe: `omarchy-arm64/packages/mesa-virgl-video/`.
  Use `ilinux-video mpv FILE` in the guest; system Mesa/GL/Vulkan stay intact.
* **Validated:** final VA image/crop tests 18/18, zero incorrect bytes
  (stock: 37,008); 1,440/1,440 hardware-decoded 1080p/4K frames match software
  in the final matrix; installed package repeats it and passes another
  240/240 Baseline/Main frames. mpv hardware-decode/EGL
  smoke passes 120 frames. Package builds and installs; `pacman -Qkk` passes.
* **Measured:** paced 4K60 decode, two ABBA blocks, QEMU CPU use falls from
  0.2962 to 0.17385 cores (**41.3%**). Whole-SoC power is noisy; no energy or
  display-performance gain is claimed. F-052/F-053, D-031.
* **REA:** actual metadata evidence for the renderer and AppleVideoDecoder
  arm64e, plus bounded LLVM disassembly of the H.264 factory. REA deep
  analysis reports missing backends; no successful decompilation claimed.
* **Corrected F-045:** current failure is cross-format download, not every
  CPU readback. An experimental dirty-flag change failed to fix it and was
  removed. The final fix bypasses shader conversion for lossless 4:2:0.
* **Limits:** VM only; shader conversions outside the even/progressive
  fast path, decode fences, other codecs and native hardware remain open.
  Full method, evidence, build limits and next work:
  `reports/video-download-and-nv12-2026-10-12.md`.
* No macOS system, boot, firmware, partition, security or personal-data edits.

### Next

1. Investigate F-050's intermittent guest display stall using DRM fence and
   compositor timing evidence.
2. Run controlled on-screen playback/power comparisons with the NV12 driver.
3. Trace the remaining shader conversion path (odd crops, scaling, interlace)
   and add proper decode-fence lifetime handling before async host decode.
4. Prepare full native-kernel/schema validation and a reviewable, explicitly
   authorized native boot experiment; do not infer hardware support from VM tests.

## 2026-10-12 · Display path: measured stage by stage; mpv defaults; methodology fix

### Discovered

* **mpv's default scaling was most of VM video power** (F-048).
  * 4K60 hardware playback: 7.3 W with mpv's defaults (linear-light
    downscaling, wide filters, dithering), 3.9 W with `profile=fast`.
  * Decode alone is 3.0 W.
  * The guest display chain itself is cheap: a fullscreen 60 fps client that
    only clears costs about +0.8 W over idle.
* **Hidden windows are never drawn** (F-049).
  * During the VM runs the VM window was off screen, so QEMU and
    WindowServer presented nothing. The native player's window was on screen.
  * So the `COCOA_GL_NOPRESENT` A/B compared two non-presenting runs, and
    VM-vs-native playback ratios aren't like for like yet.
  * F-046 is corrected accordingly.
* **Hyprland direct scanout brings no saving in the VM.** Every flip becomes a
  scanout switch in QEMU, so it stays off.
* **mpv `--vo=dmabuf-wayland` fails.** The compositor can't import VA-API
  surfaces through virgl.
* **Intermittent vsync collapse to about 10 fps** in 3 of 6 fresh boots
  (F-050, open). Six causes were ruled out by measurement, including the
  screensaver, the notification overlay, CPU placement and App Nap.

### Implemented

* **QEMU 0012:** display-path measurement switches. `COCOA_GL_NOPRESENT=1`
  consumes guest frames without drawing them; `COCOA_GL_LATENCY=1` logs
  flush-to-draw latency.
* **Benchmark tools:**
  * `benchmarks/linux/vfill.c`: a fullscreen Wayland EGL client at a fixed
    fps, with full-frame damage and per-second frame counters.
  * `benchmarks/src/winvis.m`: reports whether a process has windows on
    screen, by PID, without reading titles.
  * `benchmarks/src/occlude.m`: covers the VM window, for App Nap tests.
* **`playback_power.py`:**
  * new `vfill-*` and mpv render-path cases;
  * a per-case `vm_window_on_screen` record;
  * refuses to run with a hidden VM window unless `--allow-hidden` is given.
* **macOS `playback_power.py`:** records whether the player window was on
  screen.
* **VM mpv defaults:** `vo=gpu` and `profile=fast`, alongside VA-API.

### Measured

* **Present vs no-present** (ABBA, 4 sessions): no difference. Invalid as a
  presentation measurement (F-049).
* **mpv render paths, 4K60 hardware decode:**
  * defaults: 7.28 W with `vo=gpu`, 5.92 W with `gpu-next`;
  * fast profile: 3.88 W with `vo=gpu`, 3.85 W with `gpu-next`;
  * decode alone: 3.03 W.
* **Unpaced FIFO steady state:** 120 fps; 205 s with no input showed no
  throttling.

### On-screen follow-up (same day, VM window floated with your OK)

* **Presentation measured with the window on screen** (`COCOA_FLOAT=1`).
  * 4K60 playback with the VM defaults: 3.60–4.14 W, against 2.91 W native
    (71–81%).
  * Presenting is about +0.3 W of that.
* **Latency: a guest frame waited 6–8 ms** (p95 11–13 ms) for QEMU's GUI
  tick, and only 70–80% of 120 fps output was drawn.
* **QEMU 0013, drawing on flush, is the new default** (D-030, F-051): p50
  0.14 ms, p95 about 2 ms, every frame drawn at 60 and 120 fps, no measured
  power change.
* **IOSurface presenter (opt-in, `COCOA_GL_PRESENT=iosurface`):**
  * p50 0.12 ms, and 0 torn frames in 1,200 alternating-colour frames;
  * but +0.8 W at 4K60 (ABBA);
  * Apple's GL crashes rendering into lossless-compressed IOSurfaces.
* **Vsync collapse (F-050) narrowed:**
  * it strikes alternating fresh boots, in every configuration tried;
  * it is not presentation, the window state or App Nap.
* **Tools:**
  * `vfill -a`: alternating colours, for tearing tests;
  * `winvis` now counts floating windows.

### Next

1. **F-050:** trace guest DRM flips and fences, and Hyprland's frame
   scheduling, in an affected boot. Affected boots alternate, so the boot
   after a healthy one should reproduce it.
2. **A Metal-side presenter** with compressed, framebuffer-only drawables.
   It may give the IOSurface path's p95 without its video cost.
3. **Then video encode, HEVC/VP9 decode, and the guest Mesa fixes**
   (dirty decode targets, NV12-only).

## 2026-10-12 · Hardware video decode in the VM: VA-API on VideoToolbox

### Discovered

* **The virgl video protocol isn't version-stable** (F-042). Mesa 26 sends
  shifted profile values (H.264 High = 11) and virgl format numbers. Its VA
  frontend offers I420, so FFmpeg-based players ask for 3-plane surfaces.
* **VA-API omits the PPS reference-index defaults** (F-043). They have to be
  learned from slice headers, or VideoToolbox rejects B-frames.
* **`kCVPixelBufferOpenGLCompatibilityKey` changes VideoToolbox's output.**
  With IOSurface-only output, decode is bit-exact (F-044).
* **Mesa's virgl decoder has no decode fence and never marks targets dirty**
  (F-045). Zero-copy consumers work; CPU readback returns stale data.
* **Apple's `glClientWaitSync` busy-polls** (F-047). virglrenderer's fence
  thread spun while waiting:
  * 17% of its samples during 4K60 playback, 3% under GPU-bound glmark2;
  * polling with sleeps saves about 0.3–0.4 W in 4K60 playback (ABBA
    A/B) at unchanged glmark2 throughput (528 fps).
* **Decode is no longer the gap to macOS** (F-046):
  * VM hardware decode alone: +1.1 W over idle at 4K60.
  * *Corrected later the same day:* the rest of the VM's +5.1 W was mpv's
    default scaling, not frame copies (F-048). Host presentation was not
    measured, because the VM window was off screen (F-049).

### Implemented

* **virglrenderer 0008:** a VideoToolbox backend for virglrenderer's video
  interface.
  * H.264 Constrained Baseline, Main and High.
  * IOSurface planes are blitted into the guest's surfaces on the GPU.
  * Pictures are fenced back to VideoToolbox's pool.
  * Planar targets go through a VTPixelTransferSession.
* **virglrenderer 0009:** shader-translation fix (TEX temporary writemask).
* **virglrenderer 0010:** GL fence waits poll and sleep on macOS.
  `VIRGL_GL_FENCE_WAIT=block` restores the old wait for A/B runs.
* **QEMU 0011:** `virtio-gpu-gl,video=on`.
* **Launcher and build:** video is on by default (`--no-video` opts out,
  D-029), and the build uses `-Dvideo=true`.
* **Benchmarks:**
  * `benchmarks/vm/playback_power.py` with the guest helpers in
    `benchmarks/vm/guest/` (playback and decode-only cases, ABBA order);
  * `benchmarks/macos/playback_power.py`, with `benchmarks/src/avplay.m`
    as the native AVFoundation reference.
* **Research:** `research/testing/stress-and-stability-methodology-2026-10.md`
  (65 sources):
  * reviewer methods (30-minute Cinebench loops, 3DMark 20-loop stability);
  * M5 Max sustained results;
  * proposed pass tiers T0–T3;
  * a summary of the reference stress-test video (no transcript).
* **VM integration:** `/etc/mpv/mpv.conf` (`hwdec=vaapi`, `gpu-api=opengl`),
  so plain `mpv file` decodes on the media engine with mpv's default
  `gpu-next` renderer.
* **Blockers:** Touch ID recorded as out of scope (B-014), with
  libfprint USB readers and FIDO2 keys as the Linux alternatives.
* **Validation:**
  * A from-scratch rebuild applies every patch (virgl 0001–0010, QEMU
    0001–0011).
  * The rebuilt source trees match the working trees file for file.
  * The rebuilt runtime decodes the 600-frame test clip bit-exact.
  * Omarchy.app was rebuilt.

### Measured

* **Function:**
  * `vainfo` lists `VAProfileH264High`, Main and Constrained Baseline.
  * A 1080p60 High-profile B-frame clip decodes bit-exact against FFmpeg:
    600/600 frames, 0 errors.
  * mpv plays 4K60 and 1080p60 in real time through zero-copy dmabuf
    interop, dropping 0–2 frames per 1,500.
* **Playback power** (SoC, AC, 25 s windows):

  | Clip | Native macOS | VM, hardware | VM, software |
  |---|---|---|---|
  | 4K60 | 2.91 W | 7.04 W | 17.34 W |
  | 1080p60 | 2.36 W | 4.33 W | 6.72 W |

  Hardware decode saves 59% at 4K60. The VM uses 2.4× native's power for
  4K60 playback.
* **Flat-out throughput, 4K60 clip:**
  * hardware 155 fps at about 1 vCPU, mostly guest kernel time waiting on
    QEMU's lock;
  * software 508 fps on 8.4 vCPUs.
* **Main-thread profile, 4K60 hardware playback:**
  * 20% blocked in VideoToolbox decode;
  * 5% CPU in the NV12→I420 conversion;
  * about 1% in GPU copies.

### Still unsupported or open

* **Decode coverage:** HEVC, VP9 and AV1 decode, and VA-API encode on
  VTCompressionSession.
* **CPU readback of decoded surfaces:** needs a guest Mesa fix (F-045).
* **The I420 conversion:** a guest Mesa change offering only NV12 for
  decode would remove it.
* **Synchronous decode on QEMU's main thread:** making it asynchronous
  needs completion tracking in vrend (F-045).
* **~~Presentation costs about 4 W at 4K60~~:** corrected. It was mpv's
  scaling (F-048). Host presentation is still unmeasured (F-049).

### Next

1. **Presentation path:**
   * QEMU's Cocoa display presenting the guest scanout as an IOSurface
     layer (zero-copy into WindowServer);
   * check Hyprland direct scanout in the VM;
   * rectangle sampling in vrend for zero-copy imports.
2. **Guest Mesa patch:** dirty decode targets and NV12-only decode
   surfaces.
3. **HEVC and VP9 decode, then encode;** test Chromium's VA-API path.
4. **Defaults:** make hardware decode the default in the VM's mpv and
   browser configuration.

---

## 2026-10-12 · Vulkan in the VM: Venus on MoltenVK, presenting at 120 Hz

### Discovered

* Venus bring-up on macOS needed six host-side fixes: proxy init,
  stream sockets, partial reads, FIFO eventfd, no `MAP_FIXED` under HVF,
  and the info-table entry (F-035).
* HVF never mapped sub-page blobs, and its data-abort handler retried the
  guest's store forever: vkcube spun in `memcpy` (F-036).
* Apple's GL binds IOSurfaces only as rectangle textures, so vrend's
  import (`GL_EXT_memory_object_fd`) failed. That put the compositor's
  context in error: a scrambled or blank desktop (F-037).
* Metal→GL IOSurface access is ordered once the Metal work is *scheduled*
  (0/300 stale frames) but not after `commit` alone (F-037).
* Vulkan FIFO lost about a quarter of its frames to Mesa's commit-timing
  targets in the VM (F-038).
* gdb can't attach in the guest (SME without SVE); `eu-stack` works (F-039).

### Implemented

* **virglrenderer 0007:** IOSurface mirror import for Venus images on native
  CGL. A Metal blit, or a swizzle pass for RGBA, feeds a GL
  rectangle→2D blit. It waits only until the copy is scheduled, and
  unsupported formats degrade instead of breaking the compositor.
* **QEMU 0010:** host-page rounding for blob subregions; HVF rejects
  unaligned host pointers instead of aborting.
* **VM session:** `MESA_VK_WSI_DEBUG=nowlts` via `environment.d` (D-028).
* **Launcher:** Venus is on by default (`--no-venus` opts out, D-027).
  Omarchy.app was rebuilt.
* **Tools:**
  * `benchmarks/vm/vkbench.sh`: vkcube fps and CPU;
  * `benchmarks/src/vkcompute.{c,comp}`;
  * guest `vkmark` and `glmark2` installed for later runs.
* **Validation:** a full from-scratch rebuild applies every patch (virgl
  0001–0007, QEMU 0001–0010) and boots.

### Measured

* **vkcube (1272×679 RGBA16F, 2592×1458@120 output):**
  * FIFO 119.5 fps (was 92.9; before 0010 it never presented);
  * mailbox about 3,000 fps;
  * mirror 0.12 ms per update (0.87 ms with a completion wait).
* **vkcompute:** 10.6–11.0 TFLOPS, 94–98% of native MoltenVK 11.24, bit-exact.
  Submit+wait p50 381–390 µs vs 204 µs native.
* **glbench with Venus/blob on vs off:** 0.99–1.17×, no regression.

### Still unsupported or open

* **Zero-copy presentation.** It needs IOSurface-backed Venus memory plus
  rectangle sampling in vrend.
* **Real vblank pacing from QEMU.** That is the root fix for F-038.
* **Venus round trips are 1.9× native.** Feedback and ring-wakeup latency.
* **Watch item.** Two guest shutdowns stalled for minutes, with 137 virtio-gpu
  commands in flight, while the fixed bugs were present: the store-retry
  loop, and the compositor in context error. They have not reproduced on the
  final build (clean 3 s shutdowns after vkcube and vkcompute).
  `tools/vm-restart.sh` samples QEMU if one recurs.

### REA gap analysis (same day)

* **Inventory:** a metadata-only REA inventory of 727 driver bundles and 887
  launchd plists, joined with the ADT and the live IORegistry.
  * Outputs: `hardware/macos/*.tsv` and
    `reverse-engineering/macos-hardware-services.md`, a 23-row gap matrix
    with priorities and VM bridges.
  * Security components were excluded before recording.
* **New findings:** F-040 (the CLPC/SOCTuner/PPM/PTD policy layer is the
  efficiency gap) and F-041 (RTKit coprocessors throughout).

### Next

1. **Host-side bridges the gap matrix points to:**
   * VideoToolbox decode/encode remoting;
   * a Core ML/ANE API for the guest;
   * camera as a UVC device;
   * paced vblank timestamps.
2. **Zero-copy Venus presentation.**
3. **Battery and Low Power Mode measurements under Vulkan load.**

---

## 2026-10-12 · Microphone, kernel package, Omarchy.app

### Implemented

* **QEMU patch 0007:** CoreAudio capture through an AudioQueue. The guest
  sees a working capture source. A live recording was not tested on the
  user's machine (privacy).
* **`linux-ilinux-vm` pacman package:** built, installed and booted, and it
  owns its modules. The limine boot integration and the stock kernel were
  removed from the VM (D-026).
* **`Omarchy.app`:** a Mach-O stub, launch script and bundled signed QEMU.
  Its window and Dock identity show as "Omarchy". LaunchServices launch from
  the agent shell is blocked by Gatekeeper (ad-hoc signed plus provenance);
  the user approves it once.

### Next

1. Vulkan in the guest: Venus via MoltenVK or KosmicKrisp. This needs new
   source downloads, so it needs approval.
2. GPU texture-upload and draw-call gaps (blob or zero-copy resources).
3. fsync-heavy storage: an ext4 data volume option, or lower virtio latency.
4. Battery and Low Power Mode measurements (the machine was on AC so far).
5. Native track: an m1n1 read-only session needs separate authorization.

---

## 2026-10-12 · Storage, clipboard, host agent, idle refresh

### Implemented

* **Host agent** (`tools/ilinux-host-agent`, launcher-managed) and guest
  `ilinux-host-bridge`: Mac battery, a clock step right after host sleep
  (tested: a 30 s lag was fixed within one cycle), and time zone. No polling
  in the guest.
* **Storage:**
  * virtio-blk runs on a dedicated iothread with 4 queues, doubling
    random-I/O scaling;
  * QEMU patch 0005 makes `cache.direct` use F_NOCACHE on macOS (it was
    O_DSYNC);
  * `storbench syncwrite` added (F-033, D-023).
* **Clipboard sharing with macOS:** QEMU built with spice-protocol
  (`qemu-vdagent`), plus a stdlib-only guest vdagent clipboard agent for
  Wayland (wl-clipboard) and a udev `uaccess` rule. Tested both directions
  (D-022).
* **QEMU patch 0006, adaptive display refresh:** a hidden window caused a
  redraw-request storm (1 guest frame vs 1832 requests in 20 s).
* **Housekeeping:** deleted the obsolete ext4 `root.img` (13 GB).

### Measured

* **Storage vs native:** warm 4K QD1 reads at 101%; 32 threads at 42% (was
  20%); cold sequential reads with F_NOCACHE at 100%; write+fsync at 22%
  (btrfs dependent-I/O chain).
* **Microphone:** QEMU's CoreAudio backend has no capture
  (`max_voices_in = 0`). A capture voice needs writing, ideally with an app
  bundle so macOS attributes the microphone prompt to it.

---

## 2026-10-12 · Efficiency pass: CPU heterogeneity, App Nap, GPU fences, power

### Discovered

* **App Nap (F-027):** a hidden QEMU window naps the whole VM, putting every
  vCPU at PRI 4 on M cores, about 4× slower.
* **macOS QoS on M5 Max (F-028):** only `background` QoS reaches the M cores.
  `utility` behaves like `default`.
* **VirGL fences (F-030):** on macOS they were polled every 1 ms, costing
  about 1.5 ms per guest GL sync. QEMU enabled the sync thread only for EGL,
  and virglrenderer needs eventfd.
* **Idle power (F-032):** an idle Omarchy VM costs only +0.09 W SoC. The
  earlier +0.38 W reading included post-login churn and a lingering test
  user manager.

### Implemented

* **Workspace QEMU and virglrenderer patches:**
  * `bg-vcpus` heterogeneous vCPUs: host QoS plus guest
    `capacity-dmips-mhz` (D-019);
  * `app-nap=on|off|auto` (D-020);
  * event-driven VirGL fences with a pipe-backed eventfd (D-021).
* **Launcher:** `--hetero`, `APP_NAP` (default `auto`), and the guest time
  zone follows the Mac (`ilinux.tz=`).
* **`omarchy-qos`:** `RESERVE_EFFICIENT_CPUS=auto` keeps system and
  foreground slices off much-slower efficient CPUs, plus a system unit
  `omarchy-qos-system.service`.
* **Tools:**
  * `benchmarks/src/glbench.c`: the same GL 4.1 code on CGL and EGL;
  * `benchmarks/vm/{vm_power_states,hetero_placement}.sh`;
  * `tools/power_{summary,table}.py`;
  * `vmconsole.py`: robust completion marker.

### Measured (`reports/vm-vs-macos-parity.md`)

* **GPU vs macOS GL:**

  | Test | Parity |
  |---|---|
  | ALU | 99.7% |
  | Blended fill | 74% (was 17%) |
  | Readback | 61% (was 23%) |
  | Draw calls | 50% |
  | Texture upload | 28% |

* **CPU:** foreground single-thread is 99% of native. The background tier
  gives 1.84× (1 thread) and 2.25× (6 threads) more work per joule than
  foreground.
* **Idle:** +0.09 W (`app-nap=auto`) and +0.14 W (`off`) over host-only
  1.713 W.

### Next

* Texture-upload and draw-call gaps: blob or zero-copy resources, and Venus
  (Vulkan) via MoltenVK or KosmicKrisp.
* Battery-mode measurements (on battery and in Low Power Mode).
* Package the kernel for pacman.

---

## 2026-10-12 · Session 2: Omarchy 4 desktop in a GPU-accelerated VM

### Implemented

* **Guest system:**
  * Omarchy 4.0.4 (aarch64 edge) on btrfs (`@`, `@home`, `@log`, `@pkg`,
    zstd) with snapper (D-013).
  * Kernel v2: 7.1.6 with 16K pages and uclamp, the full ALARM module set,
    essentials built in (D-014).
  * Network: Quad9 with DoT (D-015).
* **GPU compute from Linux:** guest llama.cpp → ggml RPC → vsock (vzrun
  `--vsock-forward`) → host Metal `ggml-rpc-server`.
* **GPU desktop:** QEMU 11.1.1 (HVF) + VirGL 1.3.0 + upstream libepoxy, all
  built from pinned sources in the workspace (D-012). The launcher is
  `virtualization/qemu/run-omarchy-gpu.sh`.
* **Fixes we wrote:**
  * libepoxy: a missing `libEGL` no longer aborts. Every GL lookup probed
    EGL first.
  * QEMU Cocoa patch: stable Retina window size, window size sent to the
    guest at launch, app name from `-name`.
  * Omarchy shell under Qt 6.12: the `QtQuick/Color` type shadowed the
    shell's `Color` singleton, leaving a black, empty bar. Fixed with a
    self-disabling pin plus a pacman hook (D-017).
* **Mac integration:**
  * the battery bridge feeds IOKit data over virtio-serial into
    `test_power`, so UPower and the bar show the Mac battery;
  * SDDM autologin (D-016);
  * opt-in full-screen Space and full keyboard grab (D-018).

### Tested / measured

* **ggml RPC:** Q4_0 8B prefill 2737 t/s (**89%** of native Metal),
  generation 85.1 t/s (**81%**). Socat `nodelay` was essential: with delayed
  ACK, generation was 23%.
* **Guest renderer:** `virgl (Apple M5 Max)`, OpenGL 4.1 core, GLES 3.0
  (Mesa 26.2.4).
* **Desktop:** Hyprland 0.56.2 at 2592×1458 at 120 Hz, scale 2. The bar,
  notifications and lock screen are themed (screenshots taken in the guest
  with `grim`).
* **Idle desktop cost:** QEMU used ≈ 3.4% of one host core with the desktop
  idle. Omarchy's idle chain works: screensaver at 150 s, lock at 300 s, then
  DPMS off, after which the guest stops rendering.
* **Native series (job 018):** `git am` on asahi 77cb8f24 is clean. `sart.o`
  and nvme `apple.o` build with 0 errors and 0 warnings, and
  `t6050-j716c.dtb` builds.

### Still unsupported / next

* No Vulkan in the guest (Venus/MoltenVK not built). No microphone capture
  with the CoreAudio backend.
* GPU benchmark (guest VirGL vs native GL) and host power: idle desktop vs
  macOS idle.
* Package the custom kernel for pacman. Guest timezone should follow the
  Mac's.

---

## 2026-10-11 · Native-enablement research pass (m1n1, Asahi Linux, PMGR/DVFS, drafts)

### Discovered

* **m1n1 (`57a9339`) on t6050:** single core plus NVMe read. SMP is still
  broken: cores power on but never run m1n1 code (PR #610). The cause is
  Unknown; ranked hypotheses are in `kernel/native-enablement/plan.md` §1.2.
* **M5 MPIDR:** M cores are 0x4XXYY and P cores 0x1XXYY (F-019). The old
  draft DT would have had every CPU node pruned by m1n1. Fixed.
* **Our ADT, decoded:**
  * the PMGR table: 661 records, 6 blocks, a second die at +0x21_0000_0000
    (F-021, F-024);
  * CPU DVFS: M 15 states up to 4.380 GHz, P 20 states up to 4.608 GHz
    (F-022);
  * SART `sart-version = 4`, the NVMe M4+ layout, and per-CPU
    `function-enable_core` (F-020, F-023).
* **AsahiLinux/linux:** `asahi` already has the NVMe firmware-ABI series.
  No branch has SARTv4 or the M4+ NVMe register split.
* **Idle:** m1n1 forces `idle=nop arm64.nowfxt` on M4+ (F-026).

### Implemented

* **`adt_extract.py`:** wider whitelist, full binary tables, and a
  content-based leak check (`--check-only`). Re-extracted: 0 problems.
* **The DT generator:** now covers PMGR power domains (188), MPIDR-correct
  CPUs, OPP and energy-model data, cpufreq, disabled DART/SART/NVMe drafts.
  `validate.sh` fixed and strict: **0 dtc warnings**.
* **Local patch series `kernel/patches/t6050/0001–0007`:** SARTv4, the NVMe
  M4+ split, bindings, and the DT. Untested; compile test pending. Not for
  upstream.
* **`kernel/native-enablement/plan.md`:** a dependency-ordered plan for items
  (a)–(j).

### Next

1. Compile-test the series and run `dtbs_check` in the VM, once it is free.
2. A native m1n1 read-only diagnostics session. This needs user
   authorization and a deployment plan.
3. Draft the SPMI gen-4 driver and a dockchannel-uart console driver.

---

## 2026-10-11 · Session 1: foundations, baselines, VM track, energy

### Discovered

* **Exact hardware:** MacBook Pro Mac17,6 (J716c), **Apple M5 Max = t6050**
  (`chip-id` 0x6050, SoC generation tag "H17", CPU family SOTRA).
  * 6 P ("Super", 16 MiB L2) + 12 M ("Performance", 2 × 8 MiB L2) cores;
    the ADT cluster type is `M`.
  * 40-core G17X GPU, H16-generation ANE (exclave-mediated), 128 GiB,
    2 TB ANS3 SSD.
* **ISA:** SME/SME2/SME2p1 (SVL 512) without non-streaming SVE. MTE present.
* **Linux status for t6050:**
  * No DT and no kernel bring-up. m1n1 has initial T6050 support with no SMP.
    GPU (G17), ANE, ANS3 NVMe, the N1 Wi-Fi chip, DCP and others have no
    Linux drivers.
  * **Asahi forbids generative-AI contributions** (2026-09-08), so this
    project's outputs stay local (D-007).
* **macOS QoS:** background work runs on M cores at ≈ 25% of P-core
  throughput, at **≈ 4× better energy per FLOP**.
* **SME:** one engine per cluster. The P-cluster engine gives 2.17 TFLOP/s
  FP32 (rail `PCPM` ≈ 9.8 W); the chip saturates at 3.23 TFLOP/s.
* **GPU:** FP16 GEMM ≈ 64 TFLOP/s (matrix units) vs 17.6 scalar. Core ML's
  planner prefers the GPU over the ANE on M5 Max.
* **ANE:** 14.0 TFLOP/s FP16 on a 1×1-conv stack at ≈ 3.6 W. Proven by the
  ANE energy counter and MLComputePlan.
* **Microarchitecture:** M5 P-core FMA throughput drops ≈ 11% when all FMLAs
  read the same two source registers (F-016). This explained a fake "112%
  VM parity".
* **Omarchy 4 already supports aarch64 upstream** (edge). Real `pacman` in
  our VM resolves the full default set: 842 packages, 0 unresolved.
* **VM facts:** SME2 is passed through. MIDR is masked. Wakeups cost 21–52 µs
  vs 3.8 µs native. Virtio storage reaches 3–30% of native.

### Implemented

* Benchmarks:
  * `cpubench` (freq, fma, **fma_asm**, intmix, sort, sgemm, SME f32/bf16/i8,
    pingpong, syscall);
  * `membench` (STREAM, latency incl. DIT/DMP-off, faults);
  * `storbench`;
  * Metal `gpubench`;
  * **`powermon`** (no-root IOReport energy and DVFS sampler).
* Model generators: `tools/synth_gguf.py` and `tools/synth_mlx.py`
  (synthetic models with identical shapes for llama.cpp and MLX).
* Analysis helpers: `tools/compare_results.py` (parity tables);
  `hardware/scripts/{adt_extract,ioreg_driver_map,kext_personalities}.py`.
* **VM track:**
  * `virtualization/vzrun` (Virtualization.framework runner: direct kernel or
    EFI boot, virtiofs, NAT, nested, NVMe and disk-mode options);
  * GPG-verified Arch Linux ARM image build;
  * the scripted job runner.
* **omarchy-qos** (QoS tiers via systemd slices, cpuset, uclamp), VM-tested
  and with one bug fixed.
* **Draft t6050 DT** (CPUs, AIC3, timer, WDT, 3 × pinctrl, 9 × I2C, UART),
  compile-checked with a workspace-built `dtc` 1.8.1. Local only.
* REA 6.4.0, project-local (`tools/rea`, `.mcp.json` and deny-list settings in
  `~/Documents/iLinux`). MLX, mlx-lm and coremltools in `tools/venv`.

### Tested and measured (highlights; see `reports/performance-parity.md`)

| What | Result |
|---|---|
| macOS CPU, 1 P core / 18 cores (asm FMA) | 140.8 GFLOP/s / 1.89 TFLOP/s |
| macOS SME f32, 1 thread / chip | 2.17 / 3.23 TFLOP/s |
| macOS STREAM, 18 threads (median) | ≈ 369 GB/s copy |
| macOS GPU FP16 GEMM / copy bandwidth | 64 TFLOP/s / 537 GB/s |
| macOS SSD seq read / write | 11.0 (13.3 at 4 threads) / 11.2 GB/s |
| llama.cpp Metal 8B Q4_0 | pp512 3090 t/s, tg128 105 t/s, ≈ 0.56 J/token |
| MLX 8B 4-bit / Gemma-3-12B bf16 | tg 100.8 / 21.7 t/s |
| ANE (Core ML conv stack) | 14.0 TFLOP/s at ≈ 3.6 W |
| **Linux VM vs macOS** (identical code and flags) | CPU compute 97–101%, SME 97–100%, STREAM 93–100%, DRAM latency 72–84%, syscalls 77%, wakeups 7%, storage 3–57% |
| omarchy-qos in VM | 5/5 pass; uclamp skipped (no `CONFIG_UCLAMP_TASK_GROUP` in the ALARM kernel) |

### Still unsupported or blocked

* Native Linux on t6050 (B-001), GPU (B-002), ANE (B-003), NVMe (B-004),
  Wi-Fi (B-012).
* GPU acceleration inside VMs needs host installs such as krunkit (new
  approval).
* No Linux-side energy counters yet.
* Strict BLAS-free llama.cpp prefill comparison on macOS needs `cmake`
  (not installed).

### Next

1. ✅ (2026-10-11) VM llama.cpp CPU comparison (F-017) and VZ storage-mode
   matrix (F-018). Follow-up: `fsync` default plus pre-allocation in `vzrun`.
2. Build a guest kernel config with `CONFIG_UCLAMP_TASK_GROUP` (and possibly
   16K pages) to test omarchy-qos clamps and the VM memory overheads.
3. Omarchy VM install: keyring, `omarchy-arm64-vm` integration package,
   Hyprland on llvmpipe smoke test.
4. Propose GPU-in-VM experiments (krunkit/Venus; llama.cpp API remoting) to
   the user for approval.
5. Decode the PMGR `devices`/`ps-regs` tables to extend the DT draft with
   power domains (local research).
