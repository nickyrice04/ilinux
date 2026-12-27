# Upstream comparison (research of 2026-12-21; public GitHub pages, read through the API)

## Kernel driver (aurora-silicon/linux)

| Item | State | Relevance to the J716c (T6050, M5 Max) |
|---|---|---|
| [#4094](https://github.com/aurora-silicon/linux/issues/4094) media-engine rows | closed 2026-12-12 (report) | **The T6050 evidence.** AVD decode on K114s M5 Pro (T6050, `7.3.0-k114sstack9`): 17 of 19 clips bit-exact. Clips covered H.264, HEVC 8/10-bit with HDR10, VP9 p0/p2 and AV1 8/10-bit, from 1080p to 8K. The two failures were 8K AV1 (FIFO overflow). Method: GStreamer `v4l2sl*dec`, then `videoconvert dither=none` to I420/I420_10LE, compared by per-frame MD5 with FFmpeg software decode. This lab uses the same method (`routes.gst_decode_args`). |
| [#3896](https://github.com/aurora-silicon/linux/pull/3896) size the VP-to-PP FIFO from the picture | merged 2026-12-02 | Fixes the 8K AV1 DART faults, naming the T6050 M5 Pro. Kernels without it fail 8K AV1 with `apple-dart ... translation fault` and then a frame timeout. That is a known failure mode for the trial (FIRMWARE_TRIAL.md). The lab's fixtures are 256x144, so they do not exercise it. |
| [#1322](https://github.com/aurora-silicon/linux/pull/1322) describe avd0 on t6050 and enable on J714c | **closed, not merged** (2026-11-12) | Tested on a J714c M5 Max with the node from another tree and avd-fw 6062e851: v5-t2 boots, H.264 through libva-v4l2_request is bit-exact, Firefox plays 4K YouTube at about 50 fps. The node in that exact tree was not boot-tested. **Correction to earlier notes:** this PR is not merged evidence. #4094 and #3896 are. |
| [#5659](https://github.com/aurora-silicon/linux/pull/5659) t6050: hold the SoC rail floor for the media engines | merged 2026-12-13 | Media-engine power on T6050. Whether builds 58 and 79 carry it is not verified here. Check the signed package's DT before relying on long AV1 decodes. |
| [#6232](https://github.com/aurora-silicon/linux/pull/6232) complete request controls on HEVC preamble errors | merged 2026-12-14 | HEVC error path. |
| [#5648](https://github.com/aurora-silicon/linux/pull/5648) AV1 does not use refresh_frame_flags | merged 2026-12-11 | AV1 reference handling. |
| [#6347](https://github.com/aurora-silicon/linux/pull/6347) refuse AV1 frames under 16 px | merged 2026-12-15 | `routes.CODECS['av1']['min'] = 16` |
| [#6821](https://github.com/aurora-silicon/linux/pull/6821) DMA-BUF write fence on capture buffers | merged 2026-12-18 | Zero-copy display path (mpv `--hwdec=vaapi`). |
| [#5573](https://github.com/aurora-silicon/linux/pull/5573) t8142: mark the AVD dma-coherent | merged 2026-12-11 | M5 base SoC DT; whether the t6050 node carries the same property is unverified. |
| [#5642](https://github.com/aurora-silicon/linux/pull/5642) scaler AV1 film grain, Interchange input | open | AV1 film grain on the scaler is not upstream yet. Grain streams are a known gap (see the libva rows). |

The driver on 58 and 79 is the t8142 variant (compatible `apple,t6050-avd`, then `apple,t8142-avd`):
- VP pool 4/4/1/3 and 15 FIFOs.
- Decodes HEVC, H.264, VP9 and AV1, and needs `apple/avd-fw-v5-t2.bin`.
- The avd-fw docs (`docs/queue.md`) list v5-t2 for T6040/T6041.

The image sha256 is `585f0a54...1d5f`, from avd-fw `0.1.aurora4-3`. Its provenance and signature were
verified in `../media/evidence/avd-fw-provenance.json`.

## VA-API driver (aurora-silicon/libva-v4l2_request, packaged as libva-v4l2-request-avd)

Lineage: megi, then sofus13 tag 1.3, then the iconidentify fork, then aurora-silicon/libva-v4l2_request.

| Item | State | Note |
|---|---|---|
| alarm-aurora [#906](https://github.com/aurora-silicon/alarm-aurora/pull/906) update to `50a08c741eb2` | merged 2026-12-21 | **Pinned here**: package `1.3.r11-13` from release `testing-20261221.8`. |
| alarm-aurora #750 r11-12 at `5cd3823` | merged 2026-12-16 | Previous pin. |
| alarm-aurora #736 `aurora-agx_drv_video.so` alias; #603 drop `asahi_drv_video.so` | merged | The aliases make every libva client on the system pick the driver. **Not staged here.** |
| alarm-aurora #676 `GST_VA_ALL_DRIVERS=1` (environment.d + profile.d) | merged | System-wide environment. **Not staged here.** |
| alarm-aurora #515 V4L2 M2M encode backend | merged | Scans `/dev/video*` for an encoder. Disabled here with `V4L2R_NO_ENCODE=1`. |
| alarm-aurora #140 package system-wide; #247 Firefox RDD V4L2 Request patch | merged | Firefox route not covered here (see README limits). |
| libva #13 advertise YUV420 RT format for HEVC Main10 / H.264 High10 | merged 2026-12-12 | 10-bit through `p010le` (`routes.ffmpeg_decode_args`). |
| libva #5, #6, #10, #12, #15, #16, #23, #25: AV1 10-bit sizing, Interchange export, film grain on the converter, FGS fixes | merged 2026-12-05 to 12-18 | All in `50a08c74`. |
| libva [#26](https://github.com/aurora-silicon/libva-v4l2_request/pull/26) release FGS backing on reuse, film grain in place on Interchange | **open** | AV1 film-grain streams on the Interchange path are still moving. Grain fixtures are out of scope. |
| libva `docs/SUPPORT.md` at `50a08c74` | contract | Vocabulary used by `frames.OUTCOMES`. Its evidence (r11) is M1 (T8103) only, with **zero `supported` rows**. AV1, VP8 and MPEG-2 are untested there. No T6050 row exists until a slot here produces one. |

### Comparison with the earlier bridge79 media probe

- The media probe (`../media`, unchanged) tested AVD only through GStreamer v4l2codecs, with H.264, HEVC
  and VP9 streams it encoded itself, and AV1 untested.
- This lab adds:
  - the VA-API route for mpv and FFmpeg through a private, pinned copy of the packaged driver;
  - a signed-package verification and pins;
  - the AV1 fixture shared with `summit/webapps/fixtures`;
  - stored software references cross-checked by a second decoder;
  - per-codec fallbacks with reasons;
  - the one-start firmware trial plan.
- The media probe's `live/guard.py` (lease, thermal, deadline and runner) is imported read-only by
  `avd.py slot-run`. Its sandbox helper refuses render nodes, so this lab has its own `routes.bwrap`,
  which admits exactly one class more: `/dev/dri/renderD*`.

### Not taken from upstream

- No system-wide install. libva's driver search, `GST_VA_ALL_DRIVERS` and the aliases would change every
  VA-API client on the machine.
- No Firefox or Chromium route. Their sandboxes and RDD patches are outside an offline lab.
- No encoder (`aurora-ave` / M2M encode).

## Test vectors (second pass)

The public conformance vectors and their provenance are in `PLAYERS.md` and `lab/vectors.py`:
- fluster `4deabd8d4c7d` (github.com/fluendo/fluster): suite JSONs for JCT-VC-HEVC_V1, VP9-TEST-VECTORS
  (-HIGH) and AV1-TEST-VECTORS;
- libvpx `test/test-data.sha1` (chromium.googlesource.com/webm/libvpx);
- libaom `test/test-data.sha1` (aomedia.googlesource.com/aom);
- ITU-T JCT-VC `bitstream_exchange/draft_conformance/HEVC_v1`.

No upstream gives a licence for the vector files, so they stay local to this lab.
