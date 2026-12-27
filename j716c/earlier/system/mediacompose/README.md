# One Studio and Shots candidate: bounded memory and clean shutdown

**[candidate.patch](candidate.patch) applies directly to the current sources and replaces the separate memory and shutdown patches for Studio and Shots.** In tests with mock tools, it is the only version that leaves nothing running in every case, and its exports match today's byte for byte. Nothing is installed. Real FFmpeg, the Apple engine and Blender have not been tried.

SHA-256 `7cddea54764d00ad74719a04d10cb83ebf09f084bc2541a87c877bafb7f656cd`, nine files, +410 −138.

## Result

Each launcher was stopped in the middle of a job. These are counts from mocks, not performance. All 32 rows are in [results.json](results.json).

| Children still running after the launcher is killed | Current | Memory only | Shutdown only | Combined |
|---|---|---|---|---|
| Studio, movie or images | 1 of 1 | 1 of 1 | 0 | **0** |
| Shots, encoding | 2 of 2 | 2 of 2 | 0 | **0** |
| Shots, Blender step | 1 of 1 | 1 of 1 | 1 of 1 | **0** |

When the terminal is closed, the current and memory-only versions leave a partial hidden folder. The combined version leaves none.

The memory savings are unchanged with the shutdown code in place. Python bytes per frame, held plus extra in the final check, measured on 3,000 fake frames:

| | Current | Combined |
|---|---|---|
| Studio | 982 + 666 | 60 + 11 |
| Shots | 1,283 + 936 | 59 + 11 |

## What is in it

- **Memory:** [combined.patch](../../resilience/movie-read/COMBINED.md) as reviewed. `frames.py`, `inputs.py`, `ledger.py` and `timeline.py` are identical to it.
- **Shutdown:** items 1, 2 and 5 of [the shutdown work](../media/README.md), plus Studio's folder sync after saving. These touch `runtime.py`, `studio.py`, `encode.py`, `shots.py` and `vse.py`.

Combining them turned up three problems, now fixed:

1. **Blender kept running after Shots was killed.** It now has the same kernel link as the encoders.
2. **Studio could report failure after saving.** The earlier shutdown patch did this in a folder that accepts files but cannot be read. Today's Studio succeeds there, and so does this version.
3. **A stop request could be ignored forever.** The earlier patch ignored every signal after the first. A repeat now works again after 15 s, in case cleanup is stuck.

Ignoring quick repeats still matters. The Files guide follows every Ctrl+C with a second signal, which can interrupt cleanup today and leave files behind.

## Trade-offs

- **`--unnamed` is left out.** It would leave no partial file after a hard kill, but only for Studio. It also adds an option and a report field, and has not been tried with real FFmpeg.
- **Limits come from the earlier proposals.** The new ones are 4,000,000 frames per Shots batch, 128 MiB per timeline, 1 MiB per playlist, and no exports to RAM-backed folders. I added no resource limits. The batch limit still needs your decision.
- **Starting a child copies the launcher's page tables.** The smaller frame lists should keep that cheap. I did not time it.

## Check it

From the project root. The full run takes about 16 s on one niced core.

```sh
git apply --check summit/system/mediacompose/candidate.patch
summit/system/mediacompose/run_tests.sh
```

[build.py](build.py) rebuilds the diff from pinned sources, and `build.py check` confirms that it applies and reverses exactly. All 24 tests pass. They run the real Studio and Shots code from scan to publication, `verify` and `--reuse`, with only the external tools faked. They also rerun the existing 13 Studio and 19 Shots tests and 36 of the reviewed memory tests. Removing any of three safeguards makes a test fail.

## Contract for the contained test

Use real FFmpeg on tiny software-only clips.

1. **Launcher killed with SIGKILL:** the encoder, frame reader and Blender are gone within a second. The hidden folder may remain but stops growing.
2. **One Ctrl+C, SIGTERM or SIGHUP:** exit status 130, nothing published, no `.eyelinux-*` folder left. A second hangup may change the status to a SIGHUP death, after cleanup.
3. **Child that ignores requests:** Shots ends within 6 s and Studio within 7 s. After that, the Blender extension and the desktop chooser kill the job themselves.
4. **Normal export:** same movies, timelines and playlists as the current version. `shots.json` differs only in timings and build identity.
5. **Old and new versions verify each other's batches.**

## Release

**The installed Shots is 2.2, built from [its own tree](https://github.com/nickyrice04/eyelinux/tree/main/apps/media/shots/experiments/candidates/animation/media), not from `summit/media/shots`.** Patching only the main sources would never reach it. The same diff fits the 2.2 and 2.3 trees. Make a new versioned tree, because the existing ones are pinned.

`build.py pins` first reproduces the installed hashes, then predicts the new ones. They hold only for this exact diff.

| Item | New SHA-256 | Update the pin in |
|---|---|---|
| Studio | `79c62e355456e6ed3915cd3c497f444c976e768d9f03fabd1b58a4cb511d59ae` | `chooser/media_routes.py`, `resilience/apps/audit.py` |
| Shots, from the 2.2 tree | `90230f6f0c3c9bcebd3670b35c46ff8c798303b3491b3495789a995188bec213` | the Files action's `install_action.py`, `media_routes.py`, `audit.py`, `summit/eyelinux/src/health.py` and its pending copy in `system/storage/src`, `blender/animation/review.py` |
| Files guide | `ea96cefed4f4877696dfdcc7a918f5582baba80fdcd97be0bf74112ae7c48b94` | `media_routes.py` |
| Files action | `4ad702fe349acbfd0cd22b3ba436eb249e1c7d4371aa0e6ded447431dbad314c` | `media_routes.py` |
| Chooser | known once its own pins are final | `health.py`, `audit.py`, `review.py` |

Also:

- Add the new version to `switch_shots.py`, then update that file's pin in `switch_shots23.py`.
- Reinstall Studio with `--actions`, so its Files scripts get the new hash.
- Older Shots batches still verify, but are encoded again instead of reused.
- [bridge79's runtime.diff](../../bridge79/media/candidates/runtime.diff) no longer applies after this one. Update its base pin and rebuild it. Its edits to `runtime.py` still match.
- The Export and Filter patches are separate and unaffected.

## Compared with macOS

I gathered no new Mac evidence. The [earlier comparison](../media/README.md#compared-with-macos) still applies. Both systems aim to remove a cancelled export and never replace an existing file. macOS usually puts helpers under launchd, while Linux can link two processes directly, so this needs no service.

## Still open

- **Physical checks:** killing Studio during an Apple ProRes encode, and closing a real terminal window. No signal can end a process stuck inside a driver.
- **After a hard kill,** a partial hidden folder stays on disk. I did not add automatic deletion, because it could remove a live job.
- **Shots in a write-only folder** still reports failure after saving, as it does today.
- **From reading the code, not tested:** FFprobe is not linked to the launcher, but it only reads and ends by itself. A cancel that lands just after publication can say "Cancelled" although the finished export is there.

## Method notes

Tests, builds and Python inspection used the requested core, memory, CPU and file limits. My first few `cat`, `grep`, `ls` and hash commands did not. I read the installed archives and the metadata of six executables, but ran none of them. None has setuid bits or file capabilities, which would cancel the kernel link.
