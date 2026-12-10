# Living in Omarchy on the M5 Max: parity, updates and the owner's ideas

Research check, December 10, 2026. Read-only: nothing changed on the Mac or upstream. Claims are
marked **Confirmed** (seen in the source), **Likely** or **Unknown**. Re-run the upstream part with
[`tools/upstream-check/check_upstream.py`](../tools/upstream-check/check_upstream.py) (section 7).

## For the owner

- **How close:** about 85% of macOS's performance, 60% of its usability and 30% of its efficiency.
  These are judgment calls from the measurements in section 1, not benchmarks.
  - Today it works as a desktop while plugged in, once the Recovery visit lets it start without M1.
  - It isn't a laptop yet: no sleep, about three times macOS's idle power, protected speakers, and
    external displays still untested.
- **Upstream is ahead of us, which is good news.** Since our Dec 2 kernel, Aurora's M5 work has
  brought or documented the following for the M5 Pro and Max:
  - deep sleep in the J716c tree, and a lid policy;
  - ProMotion (24-120 Hz);
  - hardware video decoding and HDR (shown on the J716s);
  - GPU speed and power fixes;
  - an HDMI description that agrees with our v9.2 fix;
  - a pending pull request that adds the SD reader to J716c.

  Getting onto upstream's update stream closes more of the gap than anything we could build alone.
- **Updates:**
  - Omarchy 4 is ordinary pacman packages. `~/.config` stays yours, and an update leaves it alone.
  - Omarchy officially supports M1 to M3 Macs. M4 is in testing, and the M5 Pro and Max are
    community-only, through Aurora. Omarchy's Mac boot package assumes a different boot chain from
    ours, so it must never be installed here.
  - What we need: a small layer of our own (packages, hooks and overrides), taking hardware updates
    from Aurora's repository and the desktop from Omarchy's. Upstream fixes then arrive with
    `omarchy update` and a restart, and our J716c changes are re-applied every time (section 3).
- **Don't run `omarchy update` on the M5 yet.**
  - It would swap our audio stack for Omarchy's, which has no J716 speaker profile.
  - It would also jump Omarchy from a 4.0 development build to 4.6.1, through 445 migrations, with
    no snapshot set up.
- **The AI workspace is feasible today,** with official pieces: Claude Code, Codex and T3 Code all
  run on Linux ARM64.
  - The rules allow your own program to drive the official `claude` and `codex` with your own plans.
  - The weak part is the local model's speed. Linux reaches the GPU only through Vulkan, at about
    half of macOS's generation speed, and has no MLX or Neural Engine (section 4).
- **Eyelinux:** the Linux entry in the startup options is the "iLinux Boot Lab" volume.
  - Renaming it is easy, but only after the Recovery visit, because that visit's pinned script
    looks for the old name.
- **A boot animation is close:**
  - Plymouth and Omarchy's own splash theme are already installed, but our boot line and our small
    startup image skip them.
  - The first step is one boot-line change, made and undone like v9.1 (section 6).

## 1. How close we are to daily use

| Area | Where we are (evidence) | The gap | What moves it |
| --- | --- | --- | --- |
| CPU | One thread 101% of macOS, 18 threads sustained 97.7% (v9, Dec 3) | None | Done |
| GPU | Compute 118%, fill 104%, readback 158%; draw calls 41%, uploads 46% (v8, Dec 2) | Draw-heavy apps and games | Aurora's Mesa merged five M5 shader optimizations on Dec 10; re-measure with a newer `mesa-aurora` |
| Storage | Synced 4 KiB writes take two drive flushes each: about 65% of macOS (Dec 5) | Durable writes | aurora-silicon/linux#2989 (flush/FUA durability) is in Omarchy's `linux-aurora 7.3.0.aurora11`; ours is `aurora1-51` |
| Wi-Fi | 260-300 Mb/s each way on the LAN (Dec 5); 6 GHz untested | Not yet compared with macOS | Upstream reports Wi-Fi 7 on 6 GHz working on the Dec 5 daily (rolotrealanis98/m5pro-linux) |
| Local AI | No MLX, Metal or Neural Engine on Linux; Vulkan only | Likely the biggest performance gap (section 4) | Measure Qwen4 on Vulkan and on the CPU |
| Start without M1 | Stage 1 staged; the Recovery visit is pending | Needs M1 today | The next sitting, step 1 |
| Sleep and lid | Off on purpose; the hardware is ready (Dec 5 sleep check) | The battery drains with the lid closed | Upstream has J716c deep sleep in the tree and a lid policy; a J716s sleeps at about 4.3 W (section 2). Our suspend plan, then upstream's pieces |
| Speakers | Play under speakerguardd; tone and loudness open | Not daily-usable | The capped voicing profile and the A/B with macOS |
| External displays and HDMI | USB-C wired but untried; v9.2 has the HDMI fix | Untested | The next sitting; check against aurora-silicon/linux#5543 first (section 2) |
| Touch ID | Kit built; controls C1 and C2 passed; C3 open | Not running | The DFU rehearsal, then the staged procedure |
| Trackpad, camera | Basic use works; feel and image quality open | Force click, haptics, tuning | The next sitting's checks |
| Omarchy itself | A 4.0 development build (`omarchy-dev 4.0.0.r7028`) | 4.6.1 is current | The update layer (section 3) |
| Idle power | About 30 W against macOS's 8.7 W (v8, Dec 2); v9 unmeasured | About three times macOS's draw | `ilinux-power-check` on v9; upstream idle-wakeup and power work |
| Video engines, ProMotion, HDR, light sensor | Not in this stack | Video decodes on the CPU; fixed refresh | Upstream has paced 24-120 Hz modes. A J716s decodes H.264, HEVC, VP9 and AV1 in hardware, with HDR; the J716c tree has the nodes. Taking upstream updates brings most of this |

**The estimate:**
- **Performance, about 85%.** The CPU is at parity. The GPU's draw path, synced storage writes and
  local AI are behind.
- **Usability, about 60%.** The desktop, keyboard, Wi-Fi, USB, Ethernet and headphones work. Missing:
  the standalone start, sleep, the speakers, external displays, Touch ID and a current Omarchy.
- **Efficiency, about 30%.** Idle draw is about three times macOS's, there is no sleep, and video
  decodes on the CPU.

The next sitting covers the standalone start, displays, speakers and Touch ID, which would lift
usability to roughly 75%.

The bigger lever is taking upstream updates. Since our Dec 2 kernel, upstream has added or
documented, for the M5 Pro and Max:
- deep sleep and a lid policy;
- ProMotion;
- hardware video decoding and HDR;
- the GPU's power and speed fixes;
- the SD reader.

With the update layer in section 3, most of the efficiency gap is upstream work we would adopt,
plus J716c-specific measuring and filling. Awake idle power is the one area where nobody has
numbers yet.

## 2. Where M5 stands upstream

### Omarchy (omacom)

- **Official support** covers M1 to M3 Macs and the MacBook Neo, since 4.5 (Nov 5). The manual,
  rewritten Dec 5, says "M4 and newer Macs aren't supported yet"; M4 is on the edge channel only.
  **Confirmed** ([manual](https://github.com/omacom/omarchy/blob/quattro/manual/05-mac-support.md)).
- **No M5 Pro or Max board is in the installer's catalog**
  ([supported-models.json](https://github.com/omacom/omarchy-mac-installer/blob/main/scripts/supported-models.json),
  Dec 9).
  - The J716c work is community pull requests that haven't been merged, gathered in
    [linux-aurora#293](https://github.com/omacom/linux-aurora/issues/293). **Confirmed**
- **Their Mac boot chain:** Aura Stage 1 → Stage 2 on the EFI partition (`m1n1/boot.bin`, or
  `boot-ctxr.bin` on M4 and later) → `uboot-aurora` → Limine → kernel. Ours goes from Stage 2 straight
  to the kernel. **Confirmed**
- **Their Mac packages** (group `omarchy-platform-apple-silicon`, from
  `https://pkgs.omarchy.org/{stable,rc,edge}/$arch`):
  - kernel: `linux-aurora`;
  - boot: `aura`, `uboot-aurora`, `aurora-scripts`, `omarchy-mac-boot`;
  - graphics: `mesa-aurora`, `vulkan-aurora`;
  - audio: `aurora-audio`, `alsa-ucm-conf-aurora`, `speakersafetyd`, `speakerguardd`;
  - firmware and support: `omarchy-aurora-firmware`, `avd-fw`, `omarchy-mac`.

  Edge publishes on every merge; stable moves by hand after test boots. **Confirmed**
- **M5-relevant activity since Dec 1:**
  - open M5 display pull requests: omarchy-mac-pkgs #300 and #301;
  - Touch ID on the 14-inch M5 Pro: #255;
  - SME crashes in Chromium and Electron on M4 and M5: #286, omarchy #22301;
  - an update hazard: `omarchy refresh pacman` drops `IgnorePkg` lines and runs `-Syyuu`
    (omarchy#18954, fix #22602 open).

  Nothing was merged specifically for J716c. **Confirmed**
- **Their safety features worth copying:**
  - a boot check after each update that blocks the restart prompt on a mismatch;
  - device-tree changes kept as `.dtbo` overlays per board;
  - a one-time trial boot of a new Stage 2 (`update-m1n1`, with a `.next` copy and a commit
    service). **Confirmed**

### Aurora and the community

**Where we are:** Aura 1.0.0b19 and `linux-aurora 7.3.0.aurora1-51` (aurora-silicon/linux main
9177b2d4, Dec 2).

**Current upstream (Dec 10, Confirmed):**
- Aura [1.0.0b20](https://github.com/aurora-silicon/aura/releases/tag/v1.0.0b20) (Dec 6).
- The kernel's nightly from Dec 8, which Aurora's Arch Linux ARM repository packages as
  `linux-aurora -57/-58`.
- Mesa 27.0-devel, which adds ray tracing on the M5 Pro and Max.
- The Vulkan driver reports no conformance yet. J716c gets OpenGL through Zink.

**Already in the upstream J716c tree or drivers, not yet ours:**
- **Deep sleep:**
  - It has been described in the J716c tree since Nov 17.
  - [#3663](https://github.com/aurora-silicon/linux/pull/3663) fixed the watchdog reset. A 30 s timed
    sleep then woke with the panel and Wi-Fi working; Bluetooth logs a power-state error.
  - `aurora-m5-platform-config` (Dec 8) sleeps on lid close once deep sleep is selected.
  - A 16-inch M5 Pro (J716s) draws about 4.3 W asleep on battery.
- **ProMotion:** refresh rates from 24 to 120 Hz, offered as paced modes
  ([#4059](https://github.com/aurora-silicon/linux/pull/4059), Dec 5).
- **GPU:** the Dec 4-6 G17 batch, after our kernel:
  - 3D overlap, +7.6% in a game on the 14-inch M5 Pro;
  - no more 20 kHz compute polling ([#4798](https://github.com/aurora-silicon/linux/pull/4798)),
    which costs power;
  - plus the newer Mesa.
- **USB-C displays:** DisplayPort Alt Mode works on the J716s
  ([#5491](https://github.com/aurora-silicon/linux/pull/5491), Dec 10). The J716c tree routes
  DisplayPort only to the right-hand port ([#3753](https://github.com/aurora-silicon/linux/issues/3753)).
- **HDMI:** the shared [`t6050-atc3-hdmi.dtsi`](https://github.com/aurora-silicon/linux/blob/main/arch/arm64/boot/dts/apple/t6050-atc3-hdmi.dtsi)
  gives the HDMI PHY a 0x2d000-byte core bank, which agrees with our v9.2 finding. Our v9.2 uses
  0x2c400, the driver's minimum.
  - The J716s and J714s trees include that file; the J716c tree doesn't. Only our v9.2 has HDMI for
    J716c.
- **SD reader:**
  - Enabled on the 14-inch M5 Pro since Nov 11 ([#1570](https://github.com/aurora-silicon/linux/pull/1570)).
  - For J716c it waits on [#2291](https://github.com/aurora-silicon/linux/pull/2291). Compare it
    with our v9.2 SD node before the sitting.
- **Other nodes:**
  - The video decoder and encoder (AVD, AVE) and the Neural Engine node (Dec 5) are in the J716c tree.
  - On a J716s, rolotrealanis98 decodes H.264, HEVC, VP9 and AV1 in hardware, with HDR up to 1600 nits.
  - Whether AVD decodes on a J716c is **Unknown**.
- **Speakers:** speakerguardd's J716c voicing matches its reference within ±0.05 dB
  ([J716-INTEGRATION](https://github.com/aurora-silicon/speakerguardd/blob/main/docs/J716-INTEGRATION.md)).
- **Boot polish:**
  - Aurora's `plymouth-theme-aurora` keeps Aura's logo on the same pixels into the splash, and its
    patched Plymouth clears inherited HDR state.
  - rolotrealanis98's J716s shows no text at all from the Apple logo to the lock screen. It takes
    23.6 s from power-on, with a silent Aura, `quiet loglevel=3 logo.nologo systemd.show_status=false`,
    a quiet initramfs and greetd.

**Not solved by anyone yet (Dec 10):**
- awake idle-power parity numbers for an M5;
- Vulkan conformance;
- the Neural Engine running real models;
- DSC modes and 4K at 144 Hz over HDMI;
- a qualified J716c install. Aurora's installer admits J716c as experimental; Asahi lists every
  T6050 feature as TBA.

**Risks:**
- **macOS firmware updates:**
  - macOS 27 hid Asahi from the startup options and changed an SMC battery key, which shut down
    older kernels.
  - Global firmware updates can only be undone with a DFU restore (Asahi, Jun 2026).
- **Aurora's safeguards:**
  - The GPU firmware is admitted by digest.
  - Stubs are pinned by manifest hash.
  - `aura-try` reverts a failed Stage 2 by itself.
- **Updates replacing boot files:** an Omarchy edge refresh replaced another M5 owner's Stage 2 with
  one that had no T6050 trees ([incident, Nov 14](https://github.com/chrisohearn/omarchy-m5p-oled/blob/HEAD/docs/incident-2026-11-14-edge-refresh.md)).
- **Aura b20 withholds deep sleep on M4 and M5 "raw Stage 1" boots**
  ([#671](https://github.com/aurora-silicon/aura/pull/671)). Check whether that covers our
  standalone Stage 1 before the sleep work.

The first upstream report (`research/m5-upstream-check/reports/2026-12-10.md`) also shows these items,
which touch our plans directly:
- **[aurora-silicon/linux#5543](https://github.com/aurora-silicon/linux/pull/5543)** (open, Dec 10)
  reverts "describe the HDMI port" on the 14-inch M5 Pro, because the Mac then refused deep sleep.
  Our v9.2 HDMI tree should be checked against this before the sleep work.
- **Deep sleep on the 14-inch M5 Pro:**
  [#3338](https://github.com/aurora-silicon/linux/issues/3338) (NVMe resume after heavy direct I/O),
  and `aurora-m5-platform-config` now follows the kernel's sleep selection.
- **Graphics and boot:**
  - Mesa merged M5 shader optimizations on Dec 10.
  - `aurora-boot` gained early KMS for T6050 DisplayPort.
  - T6050 ProRes and display-firmware rows were added.
- **[betizzel/omarchy-m5](https://github.com/betizzel/omarchy-m5):** an Omarchy-on-M5 effort with
  its own pacman repository, an M5 Hyprland build and an update check. Its "M5 owners and
  developers: send your work here" thread is a meeting point. Its open issues show the update risk
  in practice: an Omarchy update was blocked when `hyprgraphics 0.8.0` broke its `hyprland-m5`.

## 3. Updates without losing anything

### 3.1 What `omarchy update` does (Omarchy 4.6, Confirmed in source)

1. A lock, a free-space check (10 GiB) and a prompt.
2. A cache trim, then `omarchy-snapshot create`, which uses snapper only. Without snapper the
   snapshot is skipped silently.
3. Keyrings, then `pacman -Syu --noconfirm --overwrite '/usr/share/omarchy/*'`.
4. The Apple graphics package swap, then migrations: 445 per-user scripts. Some edit `~/.config`
   with `sed -i`, which turns a symlink into a plain file.
5. Orphans removed without asking.
6. The `post-update` hook, then mise, then `yay -Sua --noconfirm` for AUR packages.
7. A boot check, then the restart offer. Without `omarchy-mac-boot` the check prints "boot files
   not verified".

**Your files:**
- Omarchy's defaults live in `/usr/share/omarchy`, owned by the package.
- `~/.config` is yours. Hyprland loads Omarchy's defaults first, then your `monitors`, `input`,
  `bindings`, `looknfeel` and `autostart` files.
- `~/.config/omarchy/` holds your themes, backgrounds, menu extensions and hooks: `post-boot`,
  `post-update`, `pre-refresh-pacman`, `theme-set`, `font-set` and `battery-low`.
- Omarchy's manual suggests keeping these in a dotfile manager.

**What can still overwrite things:**
- `omarchy refresh-config` and `refresh-hyprland`, which keep a `.bak` copy;
- `omarchy reinstall configs`, which keeps none;
- `omarchy refresh pacman` and channel switches, which rewrite `pacman.conf`;
- each `omarchy-settings` upgrade, which replaces `plymouthd.conf` and a few other `/etc` files.

### 3.2 Why the M5 can't simply take Omarchy's Mac packages

- `omarchy-mac-boot` and its hooks rebuild Stage 2 as `m1n1/boot-ctxr.bin` and expect U-Boot and
  Limine. Our Stage 1 loads `aurora/stage2.bin`, which goes straight to `aurora/v9/`.
- `omarchy reinstall` installs `omarchy-mac-boot`, so **never run it on this Mac**.
- Omarchy's `aurora-audio` has no J716 profile, and it turns the 14-inch M5 Pro's speakers off
  until matched profiles ship.
- Our J716c device tree carries changes no upstream tree has: v9.1's and, after the sitting,
  v9.2's HDMI and SD changes. Any update that rebuilds boot files from the packaged tree would drop
  them.

### 3.3 The layer we'd build

Each piece goes where updates leave it alone:

| Piece | Where | What it does |
| --- | --- | --- |
| `[ilinux]` | A local pacman repository, listed above `[omarchy]` | Our packages win over same-named upstream ones |
| `ilinux-boot` | A package that conflicts with `omarchy-mac-boot` | A pacman hook deploys each kernel to `aurora/<version>.new` on the EFI partition: the image, an initramfs and **our J716c changes applied to the new upstream tree**. It renames the folder into place and keeps the previous one. It also installs Omarchy's boot-check entry points (`update-verify`, `update-takeover`) for our chain, so `omarchy update` only offers a restart when the EFI partition matches what is installed |
| Hardware packages | Aurora's Arch Linux ARM repository (`alarm-aurora`), whose Aura Stage 1 and Stage 2 chain is the family ours comes from (**Likely**), rather than Omarchy's Mac packages, which add U-Boot and Limine | Kernel, Mesa, Aura and firmware fixes for the M5 arrive as package updates. Omarchy's `[omarchy]` repository stays for the desktop |
| Kernel | `linux-aurora` from that repository, or our own build under its own name | Our hook deploys it, with the J716c changes re-applied |
| Stage 2 (Aura) | Through `ilinux-boot` | A new Stage 2 boots once as a trial, as Aurora's `update-m1n1` does, before it replaces the working one |
| J716c audio | `ilinux-audio`, holding `aurora-audio` and `speakerguardd` until upstream ships a J716 profile | The speakers keep our protection and voicing |
| `ilinux-meta` | A package that depends on everything above, the AI workspace included | Orphan removal never drops our pieces |
| Our settings | `~/.config` override files and `~/.config/omarchy/`, in a git repository | Kept as real files rather than symlinks, so a migration's `sed -i` can't break them; `git status` shows what an update changed |
| `pre-refresh-pacman` hook | `~/.config/omarchy/hooks/` | Puts our repository and holds back each time Omarchy rewrites `pacman.conf` |
| `post-update` hook | `~/.config/omarchy/hooks/` | Runs `pacdiff`, reports changed settings and checks the boot line |
| snapper | Omarchy's own snapper setup | A snapshot before every update. To roll back: swap the `@` subvolume, plus the kept `aurora/` folder and the package cache |

Upstream fixes then take one command: `omarchy update`, then a restart. Our layer re-applies the
J716c changes on every kernel or tree update. The upstream check (section 7) says what changed
before you take it.

### 3.4 Not yet: what an update would do to the M5 today

The installed root's package database (the kit v9 root) has:
- `omarchy-dev 4.0.0.r7028` with `omarchy-settings-dev`;
- `mesa-aurora` and `vulkan-aurora` from Dec 2;
- `aurora-audio`, `alsa-ucm-conf-aurora`, `speakerguardd-v2` and `aurora-speaker-upgrade`;
- `plymouth` and `snapper`, with no snapper configuration.

The kernel and boot files aren't packages, so pacman wouldn't touch them. `pacman.conf` lists
`[omarchy]` edge, then Arch Linux ARM. An update today would:
- replace the audio packages with Omarchy's edge versions;
- run 4.0-to-4.6 migrations without a snapshot;
- end with "boot files not verified".

The boot itself is safe; the speakers and settings are at risk.

**Order:** build the layer offline and test it in the VM, then run the first update in a sitting,
with a snapshot.

## 4. The AI workspace: Seymour, Claude Code, Codex and a local Qwen

**What exists (Dec 10):**
- **[T3 Code](https://github.com/pingdotgg/t3code)** (MIT, pre-1.0, v0.1.15 on Dec 8, several
  nightlies a day):
  - One server owns the agents, terminals, git checkpoints and state, and web, desktop and mobile
    clients connect to it.
  - It drives Claude through Anthropic's Agent SDK, which runs your installed `claude`; Codex through
    `codex app-server`; and other agents through the Agent Client Protocol (ACP).
  - Agents can hand work to each other (`delegate_task`), and a thread can switch providers.
  - Linux ARM64 builds and a systemd user service exist. **Confirmed**
- **Claude Code** (Linux ARM64) and **Codex CLI v0.175** (aarch64) both have headless modes. ACP
  adapters exist for both. **Confirmed**
- **Omarchy 4 already wraps `claude`, `codex` and `grok`,** and manages `~/.claude/skills` links.
  Our pieces need their own names. **Confirmed**

**The rules (read Dec 10):**
- **Anthropic:** an end user signing in to the unmodified `claude` with their own plan is fine. Your
  own program driving that official binary through the Agent SDK or ACP for your own use is
  **Likely** fine.
  - Reusing Claude's login tokens in another client is not allowed.
  - Usage must stay "ordinary, individual".
  - The policy changed several times in 2026, so re-check before building on it
    ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)).
- **OpenAI:** ChatGPT plans may be used from open-source, locally hosted apps; T3 is on OpenAI's
  list. This is a preview, and `app-server` is labelled experimental. **Confirmed**

**The local model:** "Qwen 4 35B" is almost certainly
[Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) (Dec 3, Apache-2.0). **Likely**
- It is a mixture of experts: 35B parameters, 3B of them active, with a multi-token-prediction
  (MTP) head and 1M tokens of context.
- Quantized sizes: Q4_K_M 33 GB, Q8_0 49 GB. That fits in 128 GB beside everything else.
- llama.cpp supported it, including MTP drafting, from day one.

**Performance, the weak spot:**
- On Linux, the Apple GPU is reachable only through Vulkan (Honeykrisp). Published llama.cpp numbers
  on M1 and M2 Max and Ultra machines:
  - generation is about 35-50% of Metal's speed;
  - prompt processing is about 15-30% of Metal's.

  These are older chips; there are no M5 numbers yet.
- MLX runs on Apple GPUs only under macOS. The Neural Engine has no maintained Linux driver, and
  Asahi lists the M5 GPU and Neural Engine as "TBA". **Confirmed**
- So "same performance" for the local model is the part of the vision furthest away.
- Worth measuring on the M5:
  - llama.cpp on Vulkan;
  - llama.cpp on the CPU, with its Arm matrix (SME) kernels. The M5's CPU has SME, untested here
    (CSV row 5);
  - MTP drafting, which Seymour already uses on macOS.

**A shape that survives updates:**
- **Packages** in `[ilinux]`, under our own names: `seymour` (the existing harness, on llama.cpp
  only, since MLX has no Linux GPU path), `llama.cpp` built for our Mesa, and the T3 server.
  `claude-code` and `openai-codex-bin` are held at tested versions.
- **systemd user services:** `seymour-engine`, a single llama-server for Qwen4 with parallel
  slots and MTP, behind Seymour's three-tier scheduler; the T3 server, on localhost only; and Codex's
  app-server, started on demand.
- **Shared memory and tools:** Seymour's RAG memory as an MCP server that all three agents use.
- **Desktop:** a Hyprland key binding and a workspace in `~/.config`. Memory limits (systemd
  slices) keep the agents from pushing the model server out of memory.
- **After every update:** Seymour's startup handshake and T3's provider checks run, and a failure
  rolls back to the pinned versions.

**Known issue:** Claude Code's bundled ripgrep has crashed on Asahi's 16K-page kernels
(`USE_BUILTIN_RIPGREP=0` with the system `rg` works around it). Whether the current version still
does is **Unknown**.

## 5. Eyelinux

- **What you see in the startup options is the Lab volume:**
  - "iLinux Boot Lab" (system, 13.8 GB) and "iLinux Boot Lab - Data" (23.5 GB), in macOS's container;
  - Linux itself is on its own 1.5 TB partition, which has no name.
- **Renaming:** in macOS, rename "iLinux Boot Lab" to "Eyelinux" and "iLinux Boot Lab - Data" to
  "Eyelinux - Data" (`diskutil rename`).
- **Do it after the Recovery visit.** The pinned enrolment script (`tools/ssd-stage1/enroll_recovery.sh`)
  requires the exact old names and stops otherwise. Later re-enrolment scripts and the Stage 1
  staging path use them too. We update those to the new names in the same change.
- Whether the startup options show the new name at once, or only after macOS refreshes the labels,
  is **Unknown**. We check it at the next start.
- **Optional, Linux side:** the host name `eyelinux`, a name for the Linux partition, and Omarchy's
  About screen. Your choice.
- It is a disk change, so it waits for your go-ahead with a one-paste command.

## 6. A boot animation

**Today:**
1. Apple's logo.
2. Aura's stages.
3. The kernel's text (`console=tty0 earlycon keep_bootcon loglevel=4` in Stage 2's boot line).
4. Our initramfs's messages.
5. systemd's status lines.
6. SDDM.

**Already installed but unused:**
- Plymouth 26.134 with Omarchy's theme (`plymouthd.conf: Theme=omarchy`);
- systemd's Plymouth units, `plymouth-start` included, wanted by `sysinit.target`.

**Step 1, small:** replace the boot line's display settings with Omarchy's:
- `quiet splash loglevel=0 systemd.show_status=false rd.udev.log_level=0 vt.global_cursor_default=0`;
- plus `logo.nologo`, and `plymouth.use-simpledrm` so Plymouth draws on the early framebuffer;
- and our initramfs writes only to the kernel log.

Then Omarchy's splash shows from early start-up until the login screen. It is an update like v9.1:
- the old `stage2.bin` stays beside it as a copy that the macOS fallback line can restore;
- M1's profile learns the new line.

Stage 1 checks only its own settings, not Stage 2's bytes. Its drawback: errors no longer show on
screen. The journal and our saved logs still have them.

**Step 2, with the update layer:** build the initramfs with mkinitcpio, using Omarchy's Apple
Silicon hooks (`systemd`, `plymouth`, `kms` and so on). Then:
- the splash starts even earlier;
- the password prompt, if we ever encrypt the disk, is graphical;
- kernel updates rebuild the initramfs by themselves.

**Later:** Aura's own stages could show a logo instead of text. Omarchy's m1n1 build carries
Omarchy's logo.

## 7. The research check

`tools/upstream-check/check_upstream.py` reads the 22 repositories in
`research/m5-upstream-check/watch.json` through `gh api`, read-only. For each one it lists:
- new releases;
- commits on the default branch since the last check, with a star on those whose message names
  T6050, J716, sleep, HDMI, speakers, Touch ID and so on;
- with `--issues`, matching issues and pull requests.

`--save` keeps the report in `research/m5-upstream-check/reports/` and moves the baseline. It prints
no names or e-mail addresses. Five offline tests:

```bash
python3 -I -B -m unittest discover -s tools/upstream-check -p 'test_*.py'
```

The first report covers Dec 1 to 10. Run it before each sitting and before taking an update:

```bash
python3 -I -B tools/upstream-check/check_upstream.py --issues --save
```

## Sources

- Omarchy:
  - [manual: Mac support](https://github.com/omacom/omarchy/blob/quattro/manual/05-mac-support.md);
  - [omarchy-update](https://github.com/omacom/omarchy/blob/014774ab14cd943b3292dbbd651c92b9b4c11bcd/bin/omarchy-update);
  - [dotfiles manual](https://github.com/omacom/omarchy/blob/014774ab14cd943b3292dbbd651c92b9b4c11bcd/manual/44-dotfiles.md);
  - [boot splash](https://github.com/omacom/omarchy/blob/014774ab14cd943b3292dbbd651c92b9b4c11bcd/docs/boot-splash.md);
  - [releases](https://github.com/omacom/omarchy/releases).
- Omarchy's Mac pieces:
  - [omarchy-mac-boot README](https://github.com/omacom/omarchy-mac-pkgs/blob/main/omarchy-mac-boot/README.md);
  - [installer README](https://github.com/omacom/omarchy-mac-installer#supported-macs);
  - [package recipes](https://github.com/omacom/omarchy-pkgs/tree/master/pkgbuilds).
- Aurora: [aurora-silicon/linux](https://github.com/aurora-silicon/linux),
  [aura](https://github.com/aurora-silicon/aura), [mesa](https://github.com/aurora-silicon/mesa),
  [alarm-aurora](https://github.com/aurora-silicon/alarm-aurora).
- AI tools:
  - [T3 Code architecture](https://github.com/pingdotgg/t3code/blob/main/docs/internals/01_architecture.md);
  - [Codex app-server](https://learn.chatgpt.com/docs/app-server);
  - [Sign in with ChatGPT](https://learn.chatgpt.com/docs/sign-in-with-chatgpt);
  - [Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance);
  - [Agent SDK with your Claude plan](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan);
  - [llama.cpp Vulkan on Asahi](https://github.com/ggml-org/llama.cpp/issues/10982);
  - [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B).
- Ours:
  - `reports/j716c-component-status.csv`;
  - `native/boot/26b131-v9.1-update.md`;
  - `native/boot/26b131-v9.2-update.md`;
  - `native/power/j716c-suspend-plan.md`;
  - `research/j716c-speaker-voicing-study.md`.
