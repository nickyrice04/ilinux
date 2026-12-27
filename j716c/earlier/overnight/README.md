# Eyelinux on the 16-inch M5 Max

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

## Overnight lab, December 13

The [main report](RESULTS.md) distinguishes the awake desktop from AC runs while locked. Use the command-line tools from the project directory. The reference checkout is in `~/eyelinux`. Raw files remain in its ignored build tree. Keep generated weights, profiles, logs, local patches and traces private.

### How the tests are separated

`guard.py` checks external power, requested brightness, actual brightness, panel DPMS, lock state at entry and exit, the three stock ceilings, temperature, fans, the current thermal request and a time limit. It holds the same nonblocking session lock as the inference and CPU tools. The native controller also measures system power and checks temperatures, source, sample spacing and completed work. Everything stops on a failed guard. This overnight wrapper has a fixed expiry. It never enters an unlocked session, wakes the panel or changes an idle preference on its own.

`experiments.py` uses the native harness with an explicitly selected local build. The only change in the ordered build is GCC's `-fno-loop-interchange` on the pacing program. The reference reproduced the default executable byte for byte. See `build_pace.sh` for the compile commands. The tested flag belongs to this loop. Using it globally would need separate application-level evidence.

`pairs.py` runs four adjacent pairs in A B B A B A A B order. All timing uses one monotonic clock domain. Per-process CPU time uses the Linux process clock between the two private worker markers. Whole-system energy includes six seconds after each eight-group job, without subtracting idle. The measured rail is PSTR. The AC adapter input and overlapping internal rail estimates must remain separate. The controlled windows exclude model startup and teardown. The 1B generated fixture tests execution and determinism only.

### Desktop checks

- `input_check.py` reads settings on Hyprland 0.56.2, which returns a list containing an empty string for an error-free configuration. It cannot run a live curve trial, access an event stream or change pointer settings.
- `tests/test_lock.py` covers first launch after a reboot, exclusion, the original lock inode, and rejection of symbolic links, hard links and FIFOs.
- `focus/probe.py` exercises the installed Quickshell event parser on generated local IPC in a disposable offscreen session. It never connects to the active compositor. `focus/check.py` tests a diagnostic-only patch against the current source, including interruption on prompts and the simulation of a continuation at frame 30. Nothing installs that patch or replays the film.
- `repair_dim.sh` records the one-time repair of the already enabled user service. Restoring `before/eyelinux-dim.service` at `~/.config/systemd/user/eyelinux-dim.service` and running `systemctl --user daemon-reload` reverts just the ordering change. To turn the existing dimmer off, use `systemctl --user disable --now eyelinux-dim.service`.

### CPU and system results

The native controls in `~/eyelinux/benchmarks/match` were kept intact. The CPU worker iterates a fixed unsigned hash over independent elements. With the original options the hot loop included scalar 32-bit multiplies. Retaining the original loop order enabled four-wide 32-bit NEON multiplies and allowed the processor to overlap more independent work. The compiler optimizes the whole function, so a lane count by itself cannot predict the speedup. There was no result cache or shortcut on the eight input salts. The relevant build output is in `~/eyelinux/build/night/pace`. Each candidate has the original compiler command, a vectorization report and disassembly. The reference path remains available alongside the `ordered` path.

Use the compiler option on the file containing this loop only. The report covers this source and compiler, including the same salt checks. It provides no evidence for a global CFLAGS change, a speedup in every application, or changing the thermal ceilings. The optimized benchmark is isolated from the programs launched by the desktop.

A replay with `python3 -I -B overnight/review.py` recomputes the summaries and meter windows, checking for incomplete jobs, unexpected brightness changes and mismatched protocols. The [Qwen4 validation programs](qwen/README.md) separately verify output digests and timings. Only local aggregate outputs are refreshed. They use the original files from this session.

### Fast checks for the local commands

From `~/Projects/eyelinux`, run `python3 -I -B overnight/selftest.py` to run the [65 simulated and offline checks](results/selftest.json). This covers resource stops, concurrency, stale sensor data, the GPU memory guard, the known fallback, variable-length groups, token limits, prompt separation, terminal controls, interrupted workspace transitions and presentation records. It needs the local source checkout and no model inference.

The launcher acceptance tests in [qwen/accept.py](qwen/accept.py) are a separate live check with fixed public prompts. They compare against exact output, include one genuine map wording difference as a fallback case, start an isolated pseudo-terminal, require two clean answers, reject a second concurrent client and require Ctrl+D to close. The measurement wrapper expired after this session. For the normal client use `eyelinux-qwen --check` and `eyelinux-qwen --smoke` on AC.

`python3 -I -B overnight/ordered.py` independently compares the original and optimized pacing results. It checks the reference binary, source and option lists, the optimized binary selected in the new logs, all eight fixed checksums per session and the repeat series against the eight control salts. It reconciles block counts and the 60-second power windows with the validated per-period records. Worker rate is a median over work intervals. Blocks per joule divides the total block count by integrated system energy over all cycles, recovery included.

`python3 -I -B overnight/idle_results.py` checks both sets of eight desktop windows against the original power traces, including the separate restoration messages. The Qwen4 and workspace launchers each have a read-only `--check` preflight. The GGUF client uses `--smoke --batch` to run an actual test on AC. `python3 -I -B overnight/installation.py` compares the user commands, service, pointer settings, model receipt and decoder artifacts with the local installation record. It reads state without loading the model. Recheck the record if an intentional update changes a file.

### Undoing one change

- To remove the two new launchers, close them and remove only `~/.local/bin/eyelinux-qwen` and `~/.local/bin/eyelinux-away`. The [model guide](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) identifies the separate 62 GB checkpoint. No daemon keeps the model loaded.
- To undo just the GGUF batching implementation, close any local clients first. The files in before/reuse-live are the version immediately before the optimized implementation. Restoring its corresponding files in `~/Projects/eyelinux/reuse` keeps the first-run lock repair. The main backup also contains the earlier version predating that repair. Avoid overwriting later work when restoring.
- The enabled dimmer's saved unit and ordering rollback are described above. There is no compiler, scheduler, kernel, model-service, firmware, storage, autostart or CPU policy override to remove.

### One-command replay

`bash ~/Projects/eyelinux/overnight/replay.sh` checks the saved JSON checksums, recomputes the native, desktop, development and model comparisons from this visit, and checks the resulting files against the same [checksum list](results/aggregates.sha256). This takes a few seconds. It does not load model weights or start a live test. The required local raw files are in the ignored `~/eyelinux/build` directory. Keeping the entire build tree matters for the model and the local inference commands too. Run the live installation check separately with `python3 -I -B ~/Projects/eyelinux/overnight/installation.py` in the original graphical session.
