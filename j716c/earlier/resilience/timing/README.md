# How a 12-frame ProRes check could fill tmpfs

**Source review of the 2026-12-21 14:19 EST incident.** The leading explanation
is automatic frame duplication as FFmpeg converted `play.nut` to `hwplay.yuv`,
followed by Python reading that entire file. Both vulnerabilities are visible in
the original runner. The exact rate, file size and failing job remain inferences.
This review used source and integer arithmetic only.

## The output path

The runner originally generated 12 frames at
24 fps in `prores_play_suite`. The `--frames=12` limit applied to mpv writing
`play.nut`. A separate FFmpeg job, `raw-apple`, re-encoded that raw stream to
headerless video with no output frame cap or explicit synchronization mode.
The later `-r 24` applied only to the quality check's inputs.

The [project source notes](https://github.com/nickyrice04/eyelinux/blob/main/apps/media/playback/SOURCES.md) identify mpv 0.41.0
and FFmpeg 9.0.2. Their upstream behavior explains how correct timestamps can
still produce an oversized file.

1. [mpv's video encoder](https://github.com/mpv-player/mpv/blob/v0.41.0/video/out/vo_lavc.c)
   uses a 24,000 Hz clock for an unrestricted encoder, separately from the nominal
   frame rate. Its [muxing code](https://github.com/mpv-player/mpv/blob/v0.41.0/common/encode_lavc.c)
   copies codec parameters and rescales packet timestamps. It leaves the stream's
   `r_frame_rate` and `avg_frame_rate` unset. [FFmpeg's NUT writer](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/nutenc.c#L562-L568)
   takes its rate hint from those two fields. Its [time base selection](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/nutenc.c#L48-L58)
   doubles the clock to 48,000 Hz for video. At 24 fps adjacent timestamps are
   exactly 2,000 ticks apart.
2. Each 1280 × 720 `yuv422p10le` packet contains 3,686,400 bytes. The
   [default 5,000,000-byte probe](https://ffmpeg.org/ffmpeg-formats.html#Format-Options)
   [stops after two packets](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/demux.c#L2790-L2834).
   That leaves at most one interval. [The rate estimator](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/demux.c#L2408-L2415)
   needs more. Without a usable stream or codec rate, [the fallback](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/demux.c#L3060-L3072)
   takes the reciprocal of the time base. With no usable average to
   [override it](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/avformat.c#L807-L827),
   FFmpeg can select **48,000 fps**.
3. [Rawvideo](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavformat/rawenc.c#L591-L600)
   lacks the variable-frame-rate flag. [Automatic synchronization](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/fftools/ffmpeg_mux_init.c#L754-L775)
   therefore uses constant-rate output, with a possible first-frame adjustment.
   [The conversion](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/fftools/ffmpeg_filter.c#L2506-L2616)
   fills the gaps. Assuming one tick of reported or synthesized duration per
   input, it emits one frame, then 2,000 per gap. Warnings about duplication
   are hidden by the job's `-v error`.

| Projection | Raw frames | Bytes | GiB |
|---|---:|---:|---:|
| Intended output | 12 | 44,236,800 | 0.041 |
| Through input 9 | 16,001 | 58,986,086,400 | 54.94 |
| Through input 10 | 18,001 | 66,358,886,400 | 61.80 |
| Through input 12, before any final repeats | 22,001 | 81,104,486,400 | 75.53 |

## Why the producer could finish and memory pressure keep rising

The original `execute` still evaluated results after a nonzero exit or deadline.
`eval_play` counted frames but called `_exact` unconditionally. That function
read `hwplay.yuv` in full before checking alignment or hashing anything. Even a
partial file left by a failed write could therefore occupy tmpfs while Python
accumulated a second copy. Roughly 61 GiB in tmpfs and 53 GiB of Python RSS
during a read are consistent with this sequence. Neither figure measures the
exact output size.

Other possibilities include irregular packet timestamps or an oversized
`swplay.yuv`. The software path starts from the original timed MOV, so it
lacks the specific NUT probe problem. The original [guard](../../bridge79/media/live/guard.py)
also read all of stderr before slicing the tail. That could independently
exhaust memory during a job, though it explains a failure in `_exact` poorly.
These observations alone do not implicate the hardware decoder.

## Reproducible checks

From the repository root run `python3 -IBS summit/resilience/timing/test_nut_timing.py -v`.
The tests count timestamps and bytes. They never allocate frame data. They
also show why shrinking the resolution could miss this failure. At 640 × 360
the same probe sees six packets and can attempt rate estimation.

For runner regressions, use fake file sizes and reads that fail on any
unbounded request. Reject either wrong-sized output and failed producers
before comparison or quality checks, including a partial final frame. Verify
one-to-one extraction, e.g. [passthrough synchronization](https://ffmpeg.org/ffmpeg.html#Advanced-options),
and a separate hard byte limit. A 13-frame diagnostic ceiling exposes excess
output to an exact 12-frame check. A 12-frame ceiling alone can hide repeats.
Future evidence should retain per-job status, output byte counts and bounded
diagnostics. A valid 24 fps detection or a normal-sized hardware output would
weaken the proposed explanation.
