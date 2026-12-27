# Media output review · 21 December 2026

The installed player did not contain the developer trial's raw movie output route. No installed command was run or changed for this review. These findings describe code paths. They do not certify performance or establish how much memory is available at runtime.

## Desktop use

- **Playback.** `eyelinux-play` opens one local file and executes mpv. Its headless mode uses null video and audio drivers. The installed options and Lua hook contain no file encoder or raw dump. Software is the default. Apple decoding is opt-in for trusted tagged ProRes 422 SDR, restricted to qualified sizes and rates up to 60 fps. A runtime decoder failure may still require reopening in software.
- **Export.** Keep destinations on a disk with enough space for the entire job. Check the suggested path when the input is on a RAM disk. Studio stages encoded MOV or MP4 in the destination folder. Shots streams raw frames into FFmpeg via an anonymous pipe, requesting up to 1 MiB pipe capacity. Its encoded variants and reuse copies are staged under the output parent. The older export and filter commands also stage there. None of these commands forces the destination onto shared memory.
- **Main remaining hazard.** A destination on tmpfs can exhaust RAM even with nominal space left. Studio reserves 256 MiB of volume space and Shots rechecks a 384 MiB margin while encoding. Both check filesystem quota, which can exceed currently available memory on tmpfs. The older export and filter paths have no equivalent free-space reserve. The chooser suggests output beside the input and checks writability. Do not rely on those checks to protect RAM.
- **Project size.** Prefer smaller batches for very large image directories. Studio builds its PNG list before a two-million-frame test. Shots groups entire folders before the per-shot million-frame test and retains frame records for every selected shot. Movie packet inspection streams payloads in at most 1 MiB chunks. Probe metadata, extreme frame counts and native decoder allocations remain separate risks. Use trusted, finished footage and batches.
- **Local text.** Piped Qwen and Qwen Long read at most 65,537 bytes. Qwen4 enforces its request limit on piped input and JSON lines, with a 4 MiB diagnostic. Interactive Qwen4 uses terminal input before checking the request length. Both Fast clients cap input at 256 KiB. Reader limits a regular document to 256 KiB and a question to 32 KiB. These are input limits only. Model loading and GPU memory are separate costs.

## Earlier experiments

Keep `parity/src/frame-flow.py`, `frame-jobs.py` and `parcel.py` out of routine desktop checks. They deliberately create scratch files on `/dev/shm`. For example, frame-flow stores both input and output at 3,110,400 bytes per 1080p frame per copy. Parcel can hold two 1,609,175,040-byte archives plus compressed data. The available tmpfs quota alone cannot establish an adequate memory margin. The small synthetic cases in `summit/media/shots/experiments/quality.py` capture raw worker output in memory and should never be repurposed for full projects.

## Pending source changes

Use the combined Studio and Shots candidate to review these checks with compact frame listings. The first four sections of `media-guards.patch` are already included there. The two `parity/src` sections for older tools are separate. The original patch is retained for the tests below.

`media-guards.patch` is a review proposal. It checks the private staging directory's actual Linux mount ID in Studio, Shots, export and filter. It rejects tmpfs, ramfs, devtmpfs and hugetlbfs and fails if the mount cannot be identified. It also bounds Shots verification reads of OTIO and M3U artifacts to 128 MiB and 1 MiB, using the descriptor already held by the verifier. The limits are proposed defaults. They may reject exceptionally large timelines. The guard does not infer backing storage hidden by overlay or FUSE, enforce a process memory budget or bound JSON expansion.

The patch updates the filter's dependency pin for the proposed export script. The installed tools, media chooser, versioned Shots distribution, Blender integration, file-manager actions and receipts have interdependent pins. Rebuild and requalify affected bundles and update their callers together in a future release. Avoid editing the installed archives directly. The tests below exercise the candidate helpers with synthetic mounts and small files. A real release still needs isolated integration tests.

From the project root, the following perform a bounded consistency check, run offline tests and validate patch applicability.

```sh
python -IB summit/resilience/apps/audit.py
python -B summit/resilience/apps/test_guards.py -v
git apply --check summit/resilience/apps/media-guards.patch
```

`audit.py` compares a fixed list of 17 small code files and archives against their reviewed bytes. An update requires another review. No dependency graph, native binary, user file or running process is examined.
