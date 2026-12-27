# Player paths, 10-bit and public vectors (bridge79/avdlab, 2026-12-21)

This extends the AVD lab with public conformance vectors and checks of the installed software player
routes: FFmpeg, mpv and GStreamer. It covers:
- HEVC Main 10;
- VP9 profile 2 (10-bit) and 4:4:4;
- AV1 10-bit with film grain, and monochrome;
- seeking, crops and HDR colour tags;
- negative controls for silent precision loss, dropped and duplicated frames, and the unbound AVD.

The host ran out of memory at 14:19 in another lab's playback job. After that, the coordinator
stopped all decoding. So in this pass **no decoder, player or encoder ran**, even sandboxed. Every
new check is built, capped and tested against fakes, and staged for a granted slot.

## Which player paths can be trusted on today's 58 kernel

AVD is unbound, so every working path is software.

| Path | Status today | Evidence |
|---|---|---|
| **FFmpeg CLI software decode** (libavcodec: h264, hevc, vp9, vp8, mpeg2video; libdav1d for AV1) | **Trusted** at fixture scale: H.264 8/10-bit, HEVC 8-bit, VP9 profile 0/2, AV1 8/10-bit, VP8, MPEG-2 | Earlier sandboxed run (`refs/refs.json`, `refs verify`): bit-exact on all 11 fixtures. AV1 matched libaom's `aomdec`, VP9 and VP8 matched libvpx, and the frame index was right in every frame. |
| FFmpeg on the public vectors (HEVC Main 10, VP9 p2 and 4:4:4, AV1 film grain and monochrome) | **Staged.** The references are pinned, the decode has not run. | The expected per-frame MD5s come from libvpx/libaom and the whole-output MD5 from HM; they are not ours. |
| **mpv with `--hwdec=no`** | Same decoder code as FFmpeg, so the **decode can be expected to match**. mpv's own output path (format negotiation, filters, hr-seek) is **staged, not verified**. | 17 match checks, 1 precision control and 1 fallback control, all planned. On-screen output (GPU, tone mapping) is out of scope: no display or GPU may be used. |
| mpv with `--hwdec=auto`, `vaapi` or `vaapi-copy` | **Falls back to software silently**, so it does not prove hardware. Treat it as software. | A control is staged that requires the log not to claim hardware decoding while the output stays bit-exact. A clean exit is never taken as proof. |
| **FFmpeg strict VA-API** (`-hwaccel_output_format vaapi` + `hwdownload`) | **Fails closed**, so it is safe as a hardware probe | Earlier sandbox run: exit 234, `No VA display found`, no frames. The evaluator now also requires FFmpeg's own device error; a missing program or a cap stop does not count. |
| **GStreamer players** (playbin, GNOME Videos and similar) | **Cannot decode** H.264, HEVC, VP9 or AV1 today | No software decoder plugin is installed: no gst-libav, vpx, aom or dav1d. The `v4l2sl*` elements need an AVD device. Only the parsers exist; 10 parse-count checks and an inventory check are staged. |
| FFmpeg `*_v4l2m2m` wrappers | **Not usable** | They are for stateful V4L2 decoders. AVD is stateless (request API), and its nodes do not exist today. |
| VA-API in browsers, or a system-wide VA-API driver | **Not available** | AVD is unbound. Browsers were not tested. |

## What could be integrated per user without firmware

1. **mpv software profile.** Use `integration/mpv-software.conf` (`hwdec=no`, a bounded demuxer
   cache) with `mpv --include=…`, or copy the lines into your own mpv config. Its decode is the code
   FFmpeg verified. It is not installed.
2. **Route wrapper.** `avd.py route plan --client mpv|ffmpeg|gstreamer --codec C FILE` prints the
   route and argv, with the reason for every rejected route. Today it always prints software. It
   reads sysfs and files only.
3. **Bounded player launches.** These are suggestions only and were not run here, because they would
   touch the live user session. After the OOM, the case for bounding per-user playback is strong.
   For example:
   ```
   systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 -p TasksMax=256 -- mpv --include=… FILE
   ```
4. **Leave out for now:**
   - the private VA-API driver, `LIBVA_DRIVER_NAME` and the package's `GST_VA_ALL_DRIVERS=1`. With
     AVD unbound they only add device scans and fallbacks.
   - the GStreamer decoders (`gst-libav`, or the `dav1d`/`vpx` plugins). They would need package
     installs, which is your decision.

## Public vectors (`vectors/`, local use only)

Each vector was fetched to its own 0700 folder in `scratch/vectors-dl/` and checked against two
independent pins before it was copied. The checks only hash and parse the files; nothing was run.

| Vector | What it tests | Size, frames | Pins checked | Expected output |
|---|---|---|---|---|
| `DBLK_A_MAIN10_VIXS_4.bit` | **HEVC Main 10** (profile_idc 2, luma and chroma 10-bit; deblocking with negative QP) | 176x144, 8 pictures | fluster zip MD5 `bd190b37…` | HM 10.0 whole-output MD5 `c4594956…` from the JCT-VC zip, equal to fluster's |
| `vp92-2-20-10bit-yuv420.webm` | **VP9 profile 2**, 10-bit 4:2:0 | 160x90, 10 | fluster MD5 + libvpx `test-data.sha1` (file and `.md5`) | libvpx per-frame MD5 (16-bit LE) |
| `vp91-2-04-yuv444.webm` | VP9 profile 1, 4:4:4: AVD lacks it, so every route must be software | 352x288, 10 | fluster MD5 + libvpx SHA-1 | libvpx per-frame MD5 |
| `av1-1-b10-23-film_grain-50.ivf` | **AV1 10-bit with normative film grain** (open upstream for AVD, #5642) | 352x288, 10 | fluster MD5 + libaom SHA-1 | libaom per-frame MD5 |
| `av1-1-b10-24-monochrome.ivf` | AV1 10-bit monochrome: luma only, a precision trap | 320x180, 10 | fluster MD5 + libaom SHA-1 | libaom per-frame MD5 (Y only) |

**Provenance.**
- fluster (fluendo, LGPL-2.1 tool), commit `4deabd8d4c7d`: source URL, the MD5 of each download
  (`source_checksum`) and the MD5 of the whole decoded output (`result`).
- libvpx and libaom `test/test-data.sha1` on main: an SHA-1 for each vector and for its `.md5` file.
- `avd.py vectors check` re-verifies everything: all four libvpx/libaom vectors pass both pins, and
  the HEVC SPS parses as Main 10 176x144 with 8 pictures.

**Licensing.**
- No upstream states a licence for the test-vector files themselves.
  - libvpx code is BSD-3-Clause with a patent grant.
  - libaom code is BSD-2-Clause with the AOM patent licence.
  - The JCT-VC bitstreams are ITU-T H.265.1 conformance material.
- They are used locally the way FFmpeg FATE, fluster and ChromiumOS use them, and are **not to be
  copied out of this lab**.
- Our generated fixtures are freely usable.
- HEVC Main 10 comes from the conformance vector because the installed x265 is an 8-bit-only build.

## The checks (`lab/players.py`, `avd.py players plan|run`)

`players plan` lists 52 checks on today's fixtures and vectors:

| Player | Positive | Negative controls |
|---|---|---|
| FFmpeg | 18 bit-exact. Per-frame for 15 clips (fixtures and the libvpx/libaom vectors); whole-output MD5 for the HEVC Main 10 vector; seeks into `clip-h264.mp4` and `clip-av1.webm` at frame 45 for exactly 5 frames | 8-bit squeeze of 10-bit (`format=yuv420p,format=yuv420p10le`); frame 7 dropped; last frame duplicated; strict VA-API on the unbound AVD |
| mpv | 17. Encode mode (`--o`, raw NUT, no display) re-hashed by FFmpeg in the reference format; 2 hr-seeks | 8-bit squeeze (`--vf=format=yuv420p`); `--hwdec=vaapi-copy` silent fallback |
| GStreamer | 10 parse counts (`identity eos-after`, one buffer per displayed frame through fixed alignment caps), 1 element inventory (parsers present, no `v4l2sl*`) | none: nothing can decode |

**A negative control passes only when the output shows exactly the planted fault**:
- the same frame count with changed hashes;
- the reference minus frame 7;
- the reference plus a copy of its last frame;
- FFmpeg's own device error;
- a bit-exact output whose log does not claim hardware.

An empty or broken output that merely differs fails the control. `players run` writes
`evidence/players-*.json` and passes only if every positive matches and every control is caught.

Staged fixtures (`fixtures/make_extra.sh OUTDIR staged`, `avd.py` `PENDING_FIXTURES`):
- H.264 and HEVC B-frame MP4s, for seeks across reordering and edit lists;
- 250x142 crops coded as 256x144 (H.264 cropping, HEVC conformance window);
- BT.2020/PQ-tagged VP9 profile 2 (WebM Colour) and AV1 10-bit.

The tag check (`ffprobe -show_entries frame=…`) compares primaries, transfer, matrix, range, pixel
format and the cropped size.

## Caps (`lab/limits.py`), applied to every program avdlab starts

| Cap | decode | mpv | gst | tool (gpgv) | hardware slot |
|---|---|---|---|---|---|
| Address space (RLIMIT_AS) | 768 MiB | 1.5 GiB | 1 GiB | 256 MiB | 1.5 GiB |
| CPU s / wall s | 30 / 60 | 30 / 60 | 30 / 60 | 10 / 20 | 30 / 60 |
| New tasks for the user (RLIMIT_NPROC = current + n) | 24 | 32 | 32 | 8 | 32 |
| stdout captured / any file written | per check (framemd5 lines; frames × frame size + 1 MiB for mpv) | same | 64 KiB / 8 MiB registry | 1 MiB / 64 MiB | per job |
| Host MemAvailable to start and keep running | 4 GiB | 4 GiB | 4 GiB | 4 GiB | 4 GiB |

**Also applied:**
- stderr keeps only the last 64 KiB;
- 128 open files; no core dumps; nice 19; a new session;
- the whole process group is killed on any stop, and helpers left behind are killed too;
- every check has an explicit frame cap: `-frames:v`, `--frames`, `eos-after`, `aomdec --limit`;
- `MALLOC_ARENA_MAX=2` inside the sandbox;
- the sandbox's own `/tmp` is a 16 MiB tmpfs;
- stdout files are created new (`O_EXCL`, no symlinks, 0600).

**Every file read is bounded:**
- the stdlib-only CLI reads with a size cap, without following a final symlink, and refuses
  non-regular files without blocking on a FIFO;
- raw output is read one frame at a time;
- gzip and package members are capped;
- `avd.py` lowers its own soft limits to 1 GiB address space and 256 MiB per written file.

**Run switch.** `refs build|verify`, `players run` and `slot-run` print their capped plan and exit 2
unless `--run` is given. `fixtures/make_extra.sh` refuses without `AVDLAB_ALLOW_RUN=1`.

## Tests

```
cd ~/Projects/eyelinux/summit/bridge79/avdlab
nice -n 19 taskset -c 17 prlimit --as=2147483648 python3 -IB -m unittest discover -s tests
```

85 tests pass in about 4.4 s; 3 are skipped. No media tool runs:
- **Caps:** tested with tiny Python children: stdout cap, stderr tail, file-size cap (both the
  SIGXFSZ kill and EFBIG), address-space refusal, wall deadline, CPU cap, task cap (a capped child
  starts fewer than 64 threads, an uncapped one all 64), guard kill, the host-memory stop, leftover helpers killed, and self caps.
- **Readers:** tested on synthetic files: symlink, directory, FIFO, partial frame, too many frames, a
  gzip bomb, a truncated gzip, and an oversized package.
- **Vector parsers:** tested on synthetic IVF and HEVC SPS bitstreams, including a cropped Main 10
  SPS.
- **Plans:** every check is capped, device-free and frame-limited.
- **Evaluators:** tested on fake results for every verdict.
- **Run switch:** without `--run`, nothing is started.

The 3 skipped tests start real tools (bubblewrap + FFmpeg decodes, gpgv). They run only with
`AVDLAB_REAL_TOOLS=1` in a slot.

## Needs a slot (not run)

1. `avd.py players run --run`: 52 checks. Each one is small: at most 61 frames at 352x288 or less,
   one thread, and under the caps above.
2. `AVDLAB_ALLOW_RUN=1 fixtures/make_extra.sh OUT staged`, then `refs build --run`. This adds the B-frame,
   crop and HDR-tag clips and their references.
3. `AVDLAB_REAL_TOOLS=1` test run.

Optional: a multilib x265 build, to generate our own HEVC Main 10 and HDR10 clips. This is a compile,
so it needs your approval.

## Limits

- **Coverage that ran:** only the FFmpeg fixture results from the earlier run. Every 10-bit vector,
  mpv and GStreamer verdict above is unverified until the slot runs.
- **Caps are untested against the real tools:**
  - RLIMIT_AS on mpv and gst-inspect may be too tight. They would then fail as `run failed`, never
    pass silently; raise the profile on purpose.
  - RLIMIT_NPROC is counted per user across the desktop. Heavy process churn elsewhere could let a job
    start a few more tasks, or make it fail closed.
- **HDR:** tags only. No mastering-display or content-light metadata can be written with the
  installed tools (no mkvtoolnix), and on-screen tone mapping needs a GPU and display.
- **Seeks** on the existing fixtures go to frame 45, between the key frames at 30 and 60, in streams
  without B-frames. Seeking across reordering waits for the staged B-frame clips.
- **Upstream vector pins** are as of today's libvpx and libaom main and fluster `4deabd8d`.
