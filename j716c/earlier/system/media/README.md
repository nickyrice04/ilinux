# Exports that stop when their launcher stops

**The installed export commands can leave FFmpeg running with nobody in charge of it.** If the kernel kills Studio, Shots, Export or Filter, the encoder carries on. It keeps writing to a hidden folder beside the user's movie. If it was using the Apple ProRes engine, it should hold that too, though I could not test this. Nothing checks, publishes or removes that file. In the December 21 incident the kernel killed the test's Python parent this way.

The patches here fix that in private copies. Nothing is installed, and `INCIDENT_HOLD` is unchanged. Only mock codecs ran, so real FFmpeg and the Apple engine still need the checks below.

## What still existed

| Event | Installed commands today | Cause |
|---|---|---|
| Launcher killed, for example out of memory | Encoder keeps running and its file keeps growing | Nothing links the encoder to its launcher |
| Terminal closed during Studio, Shots or Export | Partial movie stays in a hidden folder | SIGHUP ends Python before cleanup. FFmpeg 9.0.2 does not handle it either |
| `kill` on Export | Encoder keeps running and the partial movie stays | [Export](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/src/share.py) has no SIGTERM handler |
| Export or Filter to an exFAT drive | The whole encode finishes, then fails and is deleted | exFAT has no hard links, and only Studio has a fallback |
| Power loss just after Export or Filter says "Saved" | The named movie could be incomplete | Neither writes the file to disk before publishing. This is from reading the code, not a test |

Studio and Shots do catch short, damaged or altered output before publishing. I found no case where they publish it.

The stopped lab is ahead of the installed commands here. It already uses `--die-with-parent`, and the [offline review](../../bridge79/media/offline-review/README.md) finding about surviving tasks is integrated: all 81 offline tests passed again. None of the pending patches covers the installed commands. One small gap from that review remains: the sandbox's own `/dev` has no size limit.

## The fix

1. **The kernel ends the encoder.** Each codec asks Linux to kill it if its launcher dies. A codec that starts after the launcher is already dead exits at once. There is no service, timer or timeout.
2. **Closing the terminal cancels cleanly.** The first stop signal cancels and later ones cannot interrupt cleanup. `nohup` still works.
3. **`eyelinux-studio --unnamed` (opt-in).** The unfinished movie has no filename until it passes every check. If everything dies, Linux frees the space by itself. On filesystems without this feature, Studio uses the current hidden folder and reports `"staging": "named"`.
4. **Export and Filter publish safely.** They write the movie to disk first, and use a no-replace rename where hard links are missing.
5. **Shots waits on process events.** It still checks disk space and progress every half second, and now notices a failed encoder immediately. One stuck process no longer prevents the other from being killed.

All existing size limits, disk margins and output checks remain.

## Before and after

Mock codecs wrote 4 KiB every 20 ms, and each launcher was stopped mid-job. These are counts, not performance results. Byte counts depend on timing. Full data is in [measured.json](measured.json).

| Launcher killed | Encoders still running, before → after | Left on disk, before → after |
|---|---|---|
| Studio | 1 → 0 | 147,456 B → 28,672 B |
| Studio with `--unnamed` | 1 → 0 | 147,456 B → **0 B** |
| Shots | 2 → 0 | 37,888 B → 7,168 B |
| Export | 1 → 0 | 151,552 B → 28,672 B |
| Filter | 3 → 0 | not measured |

After a closed terminal, Studio and Export each went from 28,672 B left behind to nothing, and Shots from 7,168 B to nothing. The "before" files after a kill were still growing when sampled.

While waiting on an idle 2 s child, the launcher woke 61 times before and 4 times after. Python's timed wait checks every 50 ms.

The first candidate, items 1 and 2, stops the encoder but leaves a partial file after a hard kill. The second, `--unnamed`, leaves nothing, so it is the better default for Studio once real FFmpeg has passed. It cannot cover Shots, which publishes a whole folder.

## Compared with macOS

- **Same goals.** Apple's [`cancelWriting()`](https://developer.apple.com/documentation/avfoundation/avassetwriter/cancelwriting()) deletes the output file it created. macOS also offers a [no-replace rename](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/stdio.h).
- **Different process model.** Apple's [XPC services](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingXPCServices.html) are managed by launchd, which starts them on demand and kills idle ones. Linux can link two processes directly, so an extra service is unnecessary here.
- **Different file model.** Public XNU has [process-exit events](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/event.h), but its [open flags](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/fcntl.h) have no equivalent of Linux's `O_TMPFILE`.

I read XNU's current main branch, not the source for either [reference build](../../mac-reference/README.md). I have no evidence of what macOS leaves behind when an exporter is killed.

## Apply

From the project root, use one patch from each row.

| Tools | On current source | After the pending proposal |
|---|---|---|
| Studio and Shots | [lifetime.patch](lifetime.patch) | [lifetime-on-combined.patch](lifetime-on-combined.patch), after [combined.patch](../../resilience/movie-read/COMBINED.md) |
| Export and Filter | [export-filter.patch](export-filter.patch) | [export-filter-on-guards.patch](export-filter-on-guards.patch), after the `parity/src` part of [media-guards.patch](../../resilience/apps/README.md) |

```sh
taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IB summit/system/media/build.py check   # patches are current, apply exactly and reverse
summit/system/media/run_tests.sh                   # about 10 s on one core
```

All 20 tests pass. They cover short, torn and altered output, encoder failure, a name taken mid-job, codecs that ignore signals, a second hangup during cleanup, and missing filesystem features. Removing any of three safeguards makes a test fail. The project's own 13 Studio and 19 Shots tests pass on the original, patched and stacked sources.

## Still needs a supervised check

1. **`--unnamed` with real FFmpeg.** Make one short MP4 review and one ProRes edit, then compare them with the normal route. FFmpeg's source and the mock use the same open flags, and MP4 fast start reopens the file by path.
2. **Killing Studio during an Apple ProRes encode.** Confirm the engine is released and the next job works. No signal can end a process stuck inside a driver.
3. **A real exFAT drive.** The missing hard link was simulated.
4. **Release work.** Several files pin these tools by hash: the media chooser, the Files actions, `resilience/apps/audit.py` and `parity/src/desk-mix.py`. Shots will not reuse batches made by the old version.

## Not fixed

- After a hard kill, Shots, Export, Filter and Studio without `--unnamed` still leave a partial folder. It no longer grows. I did not add automatic deletion by name because it could remove a live job.
- The Blender step in Shots is not linked to its launcher.
- Shots hashes every reused movie twice, in `ledger.py:82` and `encode.py:249`. That is the next avoidable work to look at for large ProRes batches.

## Method notes

Tests, measurements and downloads used the requested core, memory, CPU and file limits. Source searches, small edits and some one-off patch checks did not. Rerunning the lab's offline tests updated the timestamp of `bridge79/media/tests`, because its suite makes a temporary folder there. Its files are unchanged.
