# Eyelinux on the 16-inch M5 Max · December 22, 2026

[System review](system/index.html) · [Measured results](system/README.md) · [First checks on 58](system/NEXT.md) · [Verification and limits](system/VERIFY.md)

**New on December 23: one clock controller, installed.** Full clocks on AC with heat as the limit, short work starts at full speed, and the power menu offers Performance. Balanced is the default. [What changed, numbers and undo](../clock/README.md). **Corrected at 17:51:** long builds no longer swing down to 1.3 GHz; they are about a quarter faster and scrolling stays smooth. **Since 20:00** a 1080p video call draws about 2 W less, because steady small work no longer runs at full clock. It replaces the `adaptive` requester described further down. Two [launch improvements](../launch/README.md) are installed as well.

**Also December 23: crash protection, installed.** Below about 5.5 GiB of free memory the largest program is closed before the desktop freezes, and Hyprland survives a full `/dev/shm` from the next restart. [Risks, results and undo](../memory/README.md). After that restart, run `summit/rollout/after-restart.sh` once: it checks everything and then measures the battery. **Done after the first restart:** all checks passed, and the battery lasts about [13.5 h idle and 12 h with everyday tasks](../battery/README.md).

**Lid, December 24: two modes, installed.** On battery a closed lid pauses apps and agents after a minute, whatever Stay Awake says. SUPER+CTRL+SHIFT+I switches to "Keep working when closed", for agents over the phone. The Mac itself stays awake in both. [Details and undo](https://github.com/nickyrice04/eyelinux/blob/main/desktop/lid/README.md). A real lid close is still to be tested.

**Also December 23: camera fix, waiting for a restart.** After a start the camera offered apps only 1080p until something had used it once, so strict 720p calls failed the first time. The fixed driver loads at the next restart. [Details, checks and undo](../camera/README.md). After that restart, run `summit/rollout/camera/check.sh`.

**Also December 23: a held key repeats after 250 ms again.** A leftover setting from October made it wait a full second. [Why, and undo](https://github.com/nickyrice04/eyelinux/blob/main/desktop/input/README.md). Automatic brightness is [ready but not installed](../light/README.md). The light sensor needs a calibration file from one start of macOS.

**Also December 23: builds give way to the desktop, installed.** During a big build, scrolling stays smooth and pages load faster; the build takes as long as before. [Numbers, limits and undo](../load/yield/README.md).

**Waiting for one visit to macOS (two minutes):** the light sensor's calibration, for automatic brightness. The script is on the boot partition. [Steps](../mactrip/README.md).

**Also December 23: the keyboard light goes off after 30 s without input, installed.** It cost 0.6 W all the time. [Details and undo](../idle/README.md).

**Also December 23: copying text from the screen, installed.** Press **SUPER+SHIFT+T**, draw a rectangle, paste. Far fewer mistakes than before and about twice as fast. [Numbers, limits and undo](https://github.com/nickyrice04/eyelinux/blob/main/apps/copy-text/README.md).

**Also December 23: everyday walls removed, installed.** Files open in the right app, screen recording works, copied text survives closing the app, F11 behaves after Alt+Tab, and more. [What changed and undo](https://github.com/nickyrice04/eyelinux/blob/main/desktop/walls/README.md), [every action checked](https://github.com/nickyrice04/eyelinux/blob/main/desktop/walls/WALLS.md).

**Real sleep** is wanted by the owner. An owner of the same model slept and woke on kernel 93 (upstream #8050, one try). Recommended December 24: prepare the newest 7.3 build with the newer graphics driver and our own fix for its Blender crash, instead of the [kernel 79 visit](../next79/RUNBOOK.md), which stays as a fallback. Needs the owner to lift the hold on the graphics driver. No live test without the owner present.

**Video export, December 24:** `eyelinux-hevc VIDEO`, or right click in Files, Scripts, Small HEVC copy: a 4K file in 4.7 s instead of 28.7 s with Omarchy's Transcode, but a larger file (30 against 17 MB). The faster encoder driver runs since 23:15 (1080p 159 → 273 frames/s; a whole export 8.1 → 6.5 s). [Numbers and undo](../export/README.md).

**December 24:** [Light palms ignored](../palm/README.md), confirmed by the owner. [Linux against macOS, measured](../versus/README.md). [Right time at startup without a network](../clocktime/README.md) and a [monthly check of every file](../disk/README.md), both installed.

**CPU, GPU and memory in the bar, December 24, installed.** SUPER+CTRL+G shows them over everything, with FPS and 1% lows of a game. [What the numbers mean, limits and undo](https://github.com/nickyrice04/eyelinux/blob/main/desktop/stats/README.md).

**Check everything installed on December 23 at once:** `summit/rollout/check-all.sh` (one second, changes nothing).

**All parts and what is left:** [gap table](../GAPS.md). **What only the owner can do:** list.

**Stay on 58 and shut down before packing.** Keep the current desktop, 120 Hz, speaker protection. The first proposed check compares two versions of device detection on one read-only sample. The next kernel trial needs a plan for the missing microphone. No reboot or device test is armed.

In the combined CPU comparison, loading the Python part of Blender startup took 430.0 ms before and 50.8 ms with the cache. The concurrent clean build finished 12.8% sooner. This test excluded Blender’s window and GPU. Energy measurements did not establish a saving. The improvements remain private candidates. The second build finished fastest with ordinary twelve-job scheduling, so the first result should stay project-specific.

The [Apple comparison](system/CROSSCHECK.md) covers two local macOS builds, the relevant driver behavior and missing evidence. Long-context cache measurements cover one CPU layer. The installed Qwen provider remains at 32,768 tokens.

## December 21 baseline

**The laptop is back on build 58.** The [first supervised kernel trial](trial79/RESUME.md) booted 79 once and returned to 58. The request is spent. No second trial is armed. Keep 58 as the default and shut down before packing the laptop. Suspend remains unverified.

Later on 58, an experimental playback test exhausted memory. The desktop crashed and the owner restarted. [Incident report and safeguards](resilience/README.md) · [Post-restart app and driver check](resilience/after-restart.json). All 10 launcher entries, 26 saved components and seven driver groups were present. Hardware tests and heavy builds are on hold while the owner is away.

[Where Qwen4 spends the time](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/response-time.html) · [Startup and progress display](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/README.md) · [Fullscreen camera area and bar](https://github.com/nickyrice04/eyelinux/blob/main/desktop/cutout/README.md) · [Preparing a further supervised visit](bridge79/README.md)

**Qwen4 speed and fan noise.** [Saved local measurements](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/efficiency/README.md) show the GPU working with both fans stopped. Separate startup and cooling delays affect how responsive it feels. In the [attended Balanced run](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/qwen58/README.md) the candidate cut total completion time by 6.7% on seven warm jobs. The document regressed and the power meters disagreed. The approved run ended with the temporary scope removed. The installed model, firmware profile and thermal protections are unchanged.

**Context length.** [The corrected trial](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/million/README.md) answered a complete 33,281-token question correctly in 43.57 s. Selected attention rows reached 1,048,576 positions. DSH remains at 32,768. Use [passage lookup](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/passages/README.md) for a specific searchable record in a much longer text. [Local inference status](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/README.md).

**Long-context work after the trial.** The [proposed cache](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/pages/README.md) reduces modeled historical copying by 40% on the recorded job. The [rotation adapter](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/positions/README.md) matches the CPU reference across the declared positions. The [new private library](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/slices/README.md) was compiled offline and has never been loaded. The [memory estimate](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/kv8/README.md) rules out promising 1M with the current guard. No speedup from these proposals has been measured.

Mac binaries on hand and what is still needed · Submission analysis

The 16:06 check found the built-in camera, four power controllers, Wi-Fi, Bluetooth and both sound cards. [Three connectors are USB-C and one is MagSafe](system/docks/README.md). All 27 I/O checks passed with that setup. The result leaves dock data and video untested. [Available memory](resilience/headroom/README.md) measured 110.4 GiB at 16:13. The window notice, [camera detection update](ane/devices/next/README.md) and large media folder changes remain staged. [Offline boot evidence checks](bridge79/return_proof/README.md) cover mixed and deferred trials.

[Staged timeline and reuse improvements](resilience/movie-read/COMBINED.md) · Opus 5.6 project settings · December 21 handoff · [Qwen4 comparison](https://github.com/nickyrice04/eyelinux/blob/main/ai/benchmarks/index.html)

**Open Eyelinux from Apps** with **Super + Alt + Space**. Use **V** for a full installation check, **2** for local AI, **3** for media, **4** for Blender and Godot, **5** for game readiness, or **6** for built-in devices. The guide covers measured performance, limitations and rollback. The live kernel is still build 58. **Shut down before putting the laptop in a bag.**

## December 17 baseline

**Shut down before putting this Mac in a bag.** [Lid verification and failed device test](lid/README.md) · Closing the lid locks and turns off the built-in screen. A 3 h 14 min unplugged closure averaged 1.97 W with zero time suspended. The device suspend self-test on build 58 required a forced restart. Leave suspend disabled and do not repeat the test on this build.

**Desktop repairs and kernel preparation.** [DSH and media](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/README.md#after-a-reboot) now handle changing device numbers. All 30 installation checks passed on 58. [Build 71 and recovery copies](kernel/README.md) were prepared and verified offline. EFI readback confirmed the working build 58 default and a spent trial marker. No kernel switch or reboot. The private Vulkan and adaptive CPU paths still require qualification on a different kernel.

**Use Linux on this boot.** See the [everyday guide and qualification results](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/README.md). The automatic CPU service is already installed and active. No terminal command is needed to boost under load. It still backs off at idle and on battery. A cooling experiment recovered real throughput for 96 seconds. The gain across a ten-minute job was small and uncertain, so it did not change fan, clock or boot settings.

- Open [DSH Local](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/DSH.md) on AC for the desktop with Qwen4 35B A3B. It uses Vulkan on the M5 Max. The new public instruction cache cut the scripted time to the first answer from 33.5 to 4.8 seconds. A [mixed-use test](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/DSH-TESTS.md#asking-a-question-during-godot-rendering) found that a short answer could run during an isolated Godot scene. Other models have a separate compatible GGUF path.
- [Eyelinux Export](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/MEDIA.md#using-eyelinux-export) offers verified SDR MP4 delivery. The [3D guide](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/GPU.md) covers Blender and Godot, including batching views. [Steam](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/STEAM.md) has its own optional compatibility selection. The owner's selected runtime, games, saves and cloud settings are preserved.
- For current measurements and integrity checks use `eyelinux-status --watch` and `eyelinux-status --verify`. Performance varies by application. [Measured CPU and fan behavior](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/THERMALS.md), [whole-machine energy](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/ENERGY.md) and [remaining gaps](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/README.md) supersede earlier estimates. Short answers are close to the Mac. Sustained arithmetic still runs at about two thirds of the Mac's rate at lower total system energy. Gaming, battery behavior and GPU Cycles rendering lack parity.
- Keep the Linux project in place. Signed updates and the [private driver work](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/LAYERS.md) stayed in isolated test processes. No system update, reboot or PR. The AC noise was parked. The default A still appeared and the film cut short on the reported boot. Login worked. The [Mac handoff](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/MAC.md) is for the next normal visit. No new private inputs are needed.

---

# Eyelinux on J716c · AC checks on 14 December 2026

*Superseded on December 23 by the [new controller](../clock/README.md). Kept for reference and for undo.* **Use the Mac normally.** The boot-enabled requester is on `adaptive`, with short timing, cool wakeups and 3,696 MHz for brief single-thread work. No renewal or special reboot is required. Actual startup after a reboot has yet to be observed. On AC, 752 of 752 measured parallel launches averaging at least four busy CPUs for at least a second raised and returned the limits. The first observation of higher limits was a median 0.18 s after launch and of restored limits 0.29 s after exit. The reported frequency crossed stock in 751. A short 120 Hz test met every deadline without a sample above stock. At the lit desktop the machine averaged 8.66 W in adaptive and 8.60 W at stock. The original battery and blank-panel limits remain in place.

Read [the current results](gains/RESULTS.md) and the next-visit handoff before using any earlier checklist. The old 70% is the 18-thread vector loop against macOS High Power. Clocks explain most of the difference in the instrumented comparisons. Higher sustained limits still cost energy. No blanket thread limits, graphics overrides or desktop weights were kept.

I installed user-local CMake, CTest, CPack, Ninja and ccache with a 2 GB target, plus optional `eyelinux-background` and `eyelinux-x64`. The latter runs trusted Linux x86-64 programs unsandboxed using the qualified Box64 build b1a1667. The earlier package failed an integer correctness check and was withdrawn. The [overview](gains/README.md) links the evidence, use and removal instructions. Verify with `python3 -I -B ~/Projects/eyelinux/gains/check.py`. The trained 35B inference client still uses Vulkan. Boot film and faint AC buzz observations remain open. No new Mac binaries are required.

---

# Eyelinux on J716c · 13–14 December 2026

## Active system

The CPU responds to load automatically on AC. The owner installed the controller and three service overrides and enabled the controller at boot. The profile is `adaptive` and there is no session timer to renew. The original 18-thread FMA test improved from 49.2% to **70.0% of macOS High Power** in 20 pairs. One thread reached 81.0%. A fixed 18-thread calculation finished 23.9% sooner than at stock, with similar energy through recovery and 7.0% more over equal time. See [daily results](adaptive/RESULTS.md#daily-performance-and-energy). The early 4,044 MHz single-thread trial is superseded. A longer mixed test crossed the lab temperature cutoff after the hardware had returned to stock. The [two cooler choices](adaptive/RESULTS.md#selecting-the-daily-single-thread-ceiling) were compared on fixed CPU and graphics work. The selected allowance is now 3,696 MHz for one thread for up to 2.1 seconds. The [short timing](adaptive/cadence/README.md) gave earlier responses and avoided protective pauses in the paired tests. See the [measurements](adaptive/RESULTS.md) for details.

Use [the current controls](adaptive/README.md) and the Linux handoff before acting on an older checklist. Stay on Linux. No further Mac binaries or reboot are needed for this setup. The earlier notes below describe the settings at the time of their tests.

In [31 minutes 55 seconds with no control commands](adaptive/RESULTS.md#idle-power-and-automatic-scaling-over-half-an-hour), all 34 jobs raised their limits and returned to stock a median 0.287 s later. Neither service restarted. Quiet desktop power was about 10.6 W with either profile. The service is enabled. Startup after a reboot remains to be observed. `eyelinux-cpu` reads the status and `eyelinux-cpu stock` restores the original limits persistently. Reduced motion is enabled independently in apps that honor it.

## Earlier visits

**CPU follow-up.** The [new CPU results](cpu/RESULTS.md) supersede the overnight recommendation to try a higher ceiling. The original 18-thread FMA control reached 79.6% of this Mac's High Power score at a temporary 3,500 MHz request. The initial 49.1% was measured at the conservative default. All tested higher ceilings cost more median system energy over a fixed 24 seconds of the video workload, even though they lowered energy through completion. The installed [private encoder](cpu/codec/README.md) and optional [matrix function](cpu/matrix/README.md) improve their workloads at the default CPU limits. The original system FFmpeg, thermal manager and startup settings remain intact.

The new [on-demand CPU session](cpu/BALANCED.md) is `eyelinux-balanced --session 600` in a normal Terminal on AC. It requests 2,652 MHz for short bursts of sustained CPU work. In twelve alternating tests the combination with `eyelinux-ffmpeg` saved 24.1% of completion time and 7.0% of job energy, with a 2.3% increase over 24 seconds. Use just the private codec for the stock-clock path. No CPU helper starts on login. The CPU handoff supplements the overnight note.

**The macOS visit and Linux follow-up are complete. Stay on Linux.** The older “go back to macOS” checklist below and in MAC-START.md is historical. Continue with the [overnight results](overnight/RESULTS.md), [desktop and video notes](overnight/DESKTOP.md) and [trial record](overnight/TRIALS.md). The aggregate handoff is also at the top of `~/v10-notes.md`. The previous EFI receipt belongs to the prior export. The desktop session cannot write the EFI mount or elevate, so the latest report is local.

- [Qwen4 35B](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) uses the verified Mac checkpoint on the native Apple GPU. On AC with normal clocks use `eyelinux-qwen`, one question per line, Ctrl+D to close. Each question starts fresh. To run the known-answer test use `eyelinux-qwen --smoke`. The full model, runtime and shaders are installed for this user. The command does not replace any other assistant. Text inference is limited to 2,048 positions.
- [Local GGUF completion](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/README.md) supports four-way batching, independent verification and correct first-launch locking. [Battery dimming](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/README.md) now starts after the compositor environment. The owner left Stay Awake on, which bypasses idle dimming and normal locking. There was no change to that preference. Background work also continued while normally locked.
- To keep the display on intentionally while reducing assistant rendering work, use the [timed workspace helper](https://github.com/nickyrice04/eyelinux/blob/main/desktop/away/README.md) or an unused desktop. This is an unlocked session. Use the normal lock for security.
- No system power default changed. The [earlier CPU helper](auto/README.md) stays optional, AC only. Do not combine boost with the Qwen4 launcher. On this visit, CPU-heavy work at the default ceilings was still well below the Mac's High Power throughput. The offscreen response and several measured energy results favored Linux. A Linux battery discharge and user feedback on actual palm rejection remain separate work.
- No boot replay, speaker adjustment or new microphone test. The interrupted film and faint buzz remain recorded. Runtime and rollback details are in [the lab guide](overnight/README.md).

---

## Prior visit · retained for reference

# Eyelinux on J716c · 12 December 2026

The current Linux session is sufficient for the next phase. No system restart or OS switch was used in these tests. Results below are for one 16-inch M5 Max with 18 CPU cores, 40 GPU cores and 128 GB on AC. The default 2 GHz ceilings, firmware on disk, boot configuration, lid policy, suspend settings and protected audio path are unchanged.

## Live settings and rollback

- The desktop locks after five minutes of inactivity. Omarchy's animated screensaver is skipped. Locking the session lets background jobs continue with the display blanked. To temporarily prevent locking and the new dimmer during a screen-on test, use `omarchy toggle idle stay-awake`. To resume normal behavior, use `omarchy toggle idle allow-idle`.
- [Battery dimmer](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/README.md) runs as a user service. At 90 seconds of idle on battery it halves the current panel level down to a floor of 90/600, unless brightness is already lower. It honors application idle inhibitors and manual changes. Mock power and restoration tests passed. A live dry run received idle and resume events and skipped on AC. The actual battery transition is untested. Stop it with `systemctl --user disable --now eyelinux-dim.service`. To restore the previous screensaver independently, set idle.screensaver to 150 in ~/.config/omarchy/shell.json and run `omarchy-shell shell reloadConfig`. The prior Stay Awake preference was on.
- [Local completion tool](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/README.md) runs only on demand with a local GGUF, on AC. It can reuse exact token prefixes within one invocation. Use `--verify` when evaluating new prompts or models. It re-evaluates independently and disables reuse on a mismatch. No server, shared prompt history or model download. It depends on this project folder and the private local llama.cpp build. The earlier `eyelinux-boost` remains opt-in and is not used by the completion tool.

## Measurements

| Test | Baseline | Candidate | Decision |
|---|---:|---:|---|
| Four related synthetic prompts, total latency | 383.5 ms | 183.0 ms | 2.10× faster with state reuse |
| First token on follow-up questions | 83.3 ms | 12.6 ms | Faster after processing the first document |
| First token on question one | 83.0 ms | 94.3 ms | Reuse adds setup time |
| System energy per four questions | 64.75 J | 32.71 J | 49.5% less, two balanced pairs |
| H.264 1080p30 decode, 360 frames | 190.68 J software | 185.63 J AVD | Small difference, 2.6% less on average |
| Idle before / during / after AVD | 13.43 W | 13.43 / 13.45 W | No measurable idle benefit in short samples |

AI timing and fixed-work energy used a generated 1B-class Q4_0 model at stock settings, with the display at 240/600. All 1,000 timed output token IDs matched. One longer run stopped at the 85 °C guard. The fixed-work runs stayed below 78 °C. Energy includes six seconds after each batch of eight groups. The trained macOS Qwen4 test used different weights and cannot serve as a speed ratio. This speedup applies to repeated document work in this tool, not existing chat applications.

[Video procedure](avd/README.md) and results cover silent decode without rendering. All 90 test frames matched the software hashes. Both paths completed two 360-frame paced runs each with no drops. Energy includes a three-second tail. The firmware search path returned to empty, the temporary firmware directory was removed and the AVD driver was detached. Its power controller changed from unsynced to synced and remained so after detach. Driver setup is optional and experimental. Hardware decoding is not enabled by default.

## Next comparison, one macOS visit

The single-visit checklist is in ~/v10-notes.md. Before eventually switching, `eyelinux-handoff --copy` in a normal local terminal sends the notes only to the EFI logs folder and verifies the copy. No EFI writes were needed for this work. On macOS use the existing iLinux log importer and read the newest agent notes. Prioritize the machine's ALS calibration, the default power profile, matched desktop idle and battery measurements, sustained CPU/GPU and mixed performance, and the b10280 Metal trace. Use identical model weights, batches, token histories and stop conditions before comparing inference speed. No more Apple binaries are needed now.

The original performance report records the CPU gap, including 44.5% of macOS at the stock 18-thread ceiling. The 97.2% single-thread result used a temporary higher ceiling. Keep the distinction between stock and boosted performance. Active-use efficiency, sustained performance, real model quality and reliable wake remain open. The faint AC buzz and boot film remain recorded separately.

## Software playback and validation

A separate mpv comparison showed 240.47 J with the default 16 decode threads and 240.27 J with two, including a three-second tail. Each run decoded 360 frames without drops. Within this application the change was below 0.1%. The trial script was left in the project only. No mpv preferences were changed. Do not compare those absolute numbers with FFmpeg across sessions.

The installed command `eyelinux-complete --smoke` passed with the generated fixture. [Usage and model constraints](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/README.md) include how to check a trained GGUF before trusting reuse. To remove the command, remove the single user wrapper ~/.local/bin/eyelinux-complete. Local test data and sources reside in this directory.

## Automatic boost · December 12 follow-up

Installed [eyelinux-auto](auto/README.md) for opt-in AC sessions only. Use `eyelinux-auto --session 600` in a regular Terminal for ten minutes of load monitoring. Stop early with Ctrl+C. Run `eyelinux-auto --check` to check readiness. No login changes. The CPU limit applies to all three clusters. The automatic session, manual boost and controlled benchmark runners share one lock.

Four live jobs produced identical output and verified stock limits after each automatic run. The temperature peaked at 63.53 °C. [Offline verification](auto/check.py) confirmed paired job-time reductions of 25.6% and 25.4% with lower measured whole-system energy in both orders. The 7 s tail includes the return to idle. The physical AC disconnect path was simulated only, and the standalone ten-minute session was not run end-to-end.

| 2,400-frame x264 job | Stock average | Automatic average | Change |
|---|---:|---:|---:|
| Wall time | 14.71 s | 10.96 s | −25.5% |
| Total system energy | 531.64 J | 516.25 J | −2.9% |

The foreground scheduling experiment measured a synthetic task's completion latency. Confining the background encoder to CPUs 0–11 and lowering priority increased p95 from 0.59 ms to 2.62 ms. The job also took 12% longer. Lower priority alone produced inconsistent results. Kept default scheduler behavior. [Next macOS measurements](auto/handoff.md) fit the existing one-visit plan.
