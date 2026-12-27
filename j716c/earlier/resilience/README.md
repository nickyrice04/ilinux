# Desktop incident and safeguards · 21 December 2026

**Dec 22 follow-up.** The compiled keyboard checks exercised the revised functions on private sockets. The combined seven-patch candidate corrected the modifier order in 48 switches. Full compositor and desktop testing remain on hold. The earlier findings below describe their original stage.

**The owner restarted the laptop after Hyprland failed. Leave the working system on 58. Keep the device runner paused.** This was a failure during my developer test. There was no authorized or requested boot change at this point. The previous supervised 79 visit had finished.

## What happened

Times below are local EST on the boot that started at 12:40. Boot clocks overlapped after the restart, so use the prior boot's journal separately.

| Time | Observation |
|---|---|
| 14:17–14:18 | The first generated ProRes test lacked required color tags and failed. After converting the bars and adding the tags, 12 frames each of encode and decode passed on 58. Both interrupt deltas were 12. That result covered the encoder and decoder test, independent of the player. |
| 14:19:00 | I started the separate `prores-play` experiment. It ran in a private directory backed by the desktop's shared `/dev/shm` filesystem. The sandbox limited access to devices, but there was no file limit, private storage quota or memory cap for the parent process. |
| 14:19:20 | Kernel global out-of-memory event. The killed Python process in the Orca provider scope had 55,853,744 KiB of anonymous resident memory, about 53.3 GiB. The kernel reported 67,832,480 KiB of shared memory, about 64.7 GiB system-wide. The machine had no swap. The desktop used the same shared-memory filesystem as the test, with a capacity of 65,548,320,768 bytes. |
| 14:21:18 | The actual Hyprland session, PID 995, received SIGBUS with BUS_ADRERR in `memcpy` in `CInputMethodKeyboardGrabV2::sendKeyboardData`. Both the fault and destination were the first byte of the same 49,152-byte mapping of an unlinked file under `/dev/shm`. The keyboard code copies the keymap into a shared mapping allocated with ftruncate. No fullscreen callback is on that stack. |
| 14:22:06 | The private graphics worker attempted setup only, after both failures. No compiler had started. |
| 14:22:38–43 | Power key, SMC shutdown messages. The owner confirmed the manual restart. |

The strongest explanation is that a raw output consumed the desktop's shared storage. Then Python tried to read it all, even after a failed job or a size mismatch. Killing Python would not remove a named file in its temporary directory. A full tmpfs can prevent a subsequent shared keymap write even after most process memory is freed. The system's report of shared memory includes more than that one mount. There was no saved before-restart free-space sample, exact movie length, effective frame rate, Python stack or completion report. These numbers establish the memory failure and compositor fault, not the contents of the lost temporary files.

The [source and timing analysis](timing/README.md) describes how a 24 fps intermediate could be interpreted as 48,000 fps. The nominal fixture had 12 frames totaling 44,236,800 raw bytes. Under the modeled conditions the tenth input already generates 61.8 GiB. Treat this as a plausible mechanism. No crash reproduction on a live desktop is needed. The crash evidence used the existing journal and the saved ELF note metadata only. No raw core, keymap contents, user files or chat text were copied here.

An [experimental keymap change](keymap/README.md) replaces the failing shared-memory copies with checked writes. The patches handle short writes, no space and invalid descriptors in simulated cases. They have not been built, installed or tested inside Hyprland. Preventing the producer from filling shared storage remains the first priority.

## Recovery verified

- The kernel is back on `7.3.0-1-58-ARCH`. The read-only trial status output matched the original return status byte for byte. The marker is spent, both protected defaults are unchanged and the staged files still match. No new trial was armed.
- System and user service managers reported running with no failed units. All five Btrfs device error counters were zero. More than 111 GiB was available and `/dev/shm` usage was 496 KiB. These are point-in-time checks. Unsaved application work cannot be verified.
- The 27 storage and connectivity checks passed, with one built-in camera, four Type-C ports, Wi-Fi, Bluetooth and two sound cards detected. Fullscreen and DSH progress installation checks passed. No speaker, suspend or fan setting changed.
- The [post-restart inventory](after-restart.json) found all ten desktop entries, 26 previously recorded components and seven driver groups. The six metadata probes completed. An adaptive-clock observation put the model check on hold at that instant. These checks do not launch applications, exercise peripherals or run inference.
- The [installed tools audit](apps/README.md) found no intermediate raw movie in the regular player. Keep renders on disk-backed storage. A user-chosen memory-backed output or the older developer experiments still deserve care.

## Containment

The follow-up work covers several different failure points.

* [Launcher memory notice](headroom/README.md) can distinguish almost-full shared memory from low RAM. The standalone reading worked after restart. The optional window changes passed simulated tests and remain uninstalled.
* Large project support reduces frame-list allocations, checks the existing native path limits early and rejects exports to detected RAM-backed destinations. All 32 existing offline Studio and Shots checks passed on both versions.
* [Graphics checks](../bridge79/graphics/limits/AUDIT.md) now use bounded output and verified per-job memory and task limits. The parent checks the entire job including its exit status. Real enforcement still needs a supervised test.
* [Large timeline review](movie-read/COMBINED.md) adds clip-by-clip checking and smaller reuse records to the earlier folder changes. At 72 simulated shots, checking one timeline peaked at 26 KB of additional Python allocations. The complete proposal remains a source diff.
* [Private driver build](../bridge79/glfix/containment/README.md) requires isolated, capped sessions. Its build window remains suspended. No driver has been built or promoted.

The experimental runner refuses live work, including direct requests with a slot. Nothing in this investigation restarts a service or grants a 79 feature. The revised path removes the NUT conversion, uses explicit frame synchronization on raw FFmpeg outputs, rejects an unexpected frame count or failed job before any dependent step, caps file size and compares streams in 64 KiB chunks. A [foreground scope](../bridge79/media/live/cage.py) is required even for a direct inner invocation. It checks kernel limits for the **whole process group** including Python. It also verifies two private tmpfs mounts. Future lab ceilings are 1 GiB memory, 384 MiB workspace, 8 MiB private shared storage, 64 MiB per file or smaller and 96 tasks. The [Linux memory controller](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory-interface-files) accounts for memory across child processes. [File size limits](https://man7.org/linux/man-pages/man2/getrlimit.2.html) act independently of that accounting.

The small foreground proof used synthetic bytes in a separate 1 MiB filesystem, with a 64 KiB per-file cap, 128 MiB memory maximum, no swap, 16 tasks and no device bindings. It observed both file and volume refusal. It verified the configured memory ceiling without exhausting it. The desktop's shared filesystem stayed at 496 KiB. No application, model, hardware or codec was exercised in this proof.

The [media evaluator](../bridge79/media/CONTROL.md) also recalculates each saved hardware result from its measurements. A stored success flag cannot override missing output, inconsistent counts or a quality failure. The archived results still lack current containment evidence.

An [independent shutdown review](../bridge79/media/offline-review/README.md) found that a launcher could exit while a process inside the sandbox remained stuck. The revised lab checks the job's task counts and the dedicated media slice. It rejects the result and blocks a later launch if a process remains. The caller also caps launcher diagnostics at 64 KiB and discards their contents. The [81 offline checks](../bridge79/media/CONTROL.md) passed. They cannot establish how promptly a real driver or scope will exit.

Recheck from the project root with these offline tests.

```sh
python3 -IB summit/bridge79/media/tests/test_bounds.py
python3 -IB summit/bridge79/media/tests/test_measurements.py
python3 -IBS summit/resilience/timing/test_nut_timing.py
```

The [reference procedure](../bridge79/media/CONTROL.md) now includes an isolated software-only comparison. All scope and playback commands in that procedure await supervision. The older tiny proof predates the new process, pressure and result checks.

Before any hardware retest, first validate the changed player capture with a pure software fixture under containment, including the actual 1280 × 720 size, watch for color and timing mistakes, and check failure cleanup. Revalidate the profile and the admission records independently. Retain the existing default, speaker protection and sleep hold. The machine needs someone present for hardware testing.
