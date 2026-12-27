# bridge79/avdlab: offline AVD userspace candidate (J716c, builds 58 and 79)

AVD is the M5 Max's hardware video decoder. It is unbound on both builds because its firmware image
is not installed. This lab prepares everything userspace needs for the day it binds, and proves offline
what can be proven without the device:
- a pinned private VA-API driver;
- mpv and FFmpeg routes;
- fixtures and software reference frames;
- per-codec fallbacks;
- a plan for a one-start firmware trial.

It installs nothing, opens no device, and changed no media-probe, ktrial, initramfs, firmware or boot
file.

**Second pass (2026-12-21, after the 14:19 host OOM):**
- public HEVC Main 10, VP9 10-bit and 4:4:4, and AV1 10-bit film-grain and monochrome vectors, with
  two upstream pins each;
- 52 capped FFmpeg, mpv and GStreamer checks with negative controls;
- hard caps on every program and file read;
- a `--run` switch.

Nothing was decoded in this pass. The checks are staged for a slot. **`PLAYERS.md`** has:
- which player paths can be trusted on the 58 kernel today;
- what can be integrated per user without firmware;
- vector provenance and licensing;
- the caps.

**Result (2026-12-21):** userspace is ready, but no hardware route can be admitted today. AVD is
unbound on this start, so every plan is software, with its reason.

- **Driver:** the signed `libva-v4l2-request-avd 1.3.r11-13` passes every pin check, and the private
  copy is staged.
- **Fixtures:** 11 clips, each with stored software references; the second decoder matches bit for
  bit wherever one exists.
- **Tests:** 85 offline tests pass; 3 that start real tools are opt-in.
- **Trial loader:** the one-start firmware trial's Stage 2 passes all 7 checks run with ktrial's own
  code, and unmodified ktrial refuses it. It needs a reviewed ktrial table change and a root-owned
  firmware folder before the owner can run it (`FIRMWARE_TRIAL.md`).

## Components

| Path | What it is | Status |
|---|---|---|
| `pins.json`, `keys/aurora-alarm.gpg` | Pins for `libva-v4l2-request-avd 1.3.r11-13` (alarm-aurora release `testing-20261221.8`, source `50a08c74`): package digest and size, signing key, driver digest | verified: package sha256 `f57a6357…` equals the digest GitHub publishes for the release asset; gpgv VALIDSIG `A33623FB…B20F7` |
| `private/<sha12>/dri/v4l2_request_drv_video.so` | The driver alone, staged from the verified package. Directories are 0700, the file 0500 with link count 1. Not staged: the `aurora*_drv_video.so` aliases, `profile.d`, `environment.d` (`GST_VA_ALL_DRIVERS=1`) and docs. No other program can find it. | staged as `private/4e2fb3f36ca4/dri/`, driver sha256 `4e2fb3f3…0400`, 329,928 bytes |
| `lab/pins.py`, `lab/elf.py` | gpgv VALIDSIG check against the pinned key, in-memory package reading, private staging, and ELF dynamic facts (NEEDED, `__vaDriverInit_1_N`) without loading the library | tested |
| `lab/routes.py` | Codec eligibility, read-only gates, the confined driver environment, mpv, FFmpeg and GStreamer argv, and the bubblewrap sandbox | tested |
| `lab/frames.py` | framemd5 and raw-frame MD5, pattern check, comparison, and outcome classes from the driver's support contract | tested |
| `lab/trial.py` | The one-start firmware trial Stage 2, derived and proved with ktrial's own code. Also `verify-boot` for the trial start. | tested |
| `fixtures/` | 11 clips, 256x144, 60 frames, frame index in the picture. 5 are copied byte for byte from `summit/webapps/fixtures`: AV1 IVF and WebM, VP9 IVF, H.264 Annex B and MP4. 6 come from `make_extra.sh`: HEVC Main, H.264 High 10, VP9 profile 2 and AV1 10-bit, plus VP8 and MPEG-2 for the software-only route. `FIXTURES.json` and `SHA256SUMS` index them. | copies match webapps' `SHA256SUMS`; the generated clips regenerate byte-identical |
| `refs/refs.json` | Software reference: per-frame MD5 in tight yuv420p or yuv420p10le, cross-checked with an independent second decoder where one is installed: AV1 dav1d vs libaom's `aomdec`, VP9 native vs libvpx, VP8 native vs libvpx. Also checked: the frame-index pattern. | all 11 clips: 60 frames, frame index right in every frame, colour patches within 8 levels; both decoders agree for all 6 AV1/VP9/VP8 clips; `refs verify` reproduces them |
| `lab/limits.py` | Caps on every program avdlab starts: address space, CPU and wall time, user tasks, written file size, captured output, host MemAvailable, process-group kill. Also bounded file reads. | tested with tiny Python children |
| `lab/vectors.py`, `vectors/` | Public conformance vectors with two provenance pins, reference MD5s from libvpx, libaom and HM, and header-only structure checks. Local use only. | `vectors check`: all pins pass |
| `lab/players.py` | FFmpeg, mpv and GStreamer check plans with frame caps and negative controls, and pure evaluators | tested with fakes; not run |
| `integration/mpv-software.conf` | Per-user mpv fragment: `hwdec=no` and a bounded demuxer cache. Not installed. | |
| `avd.py` | CLI (below) | |
| `tests/test_avdlab.py` | Offline tests | 85 pass and 3 skip (real tools, opt-in), in about 4.4 s on CPU 17 |
| `FIRMWARE_TRIAL.md` | One-start signed firmware trial: mechanism, the ktrial change it needs, runbook, failure and recovery table, alternatives | research |
| `UPSTREAM.md` | Kernel and driver upstream comparison with links | research |

## Routes and fallbacks

`avd.py route plan --client mpv|ffmpeg|gstreamer --codec C FILE` prints the route a launcher should
take now, every route it rejected with the reason, the argv, the environment and the device nodes. It
reads sysfs and files only.

| Codec | AVD route (when admitted) | Fallback |
|---|---|---|
| H.264 8/10-bit 4:2:0 progressive | mpv `--hwdec=vaapi` (`--gpu-api=opengl`), FFmpeg `-hwaccel vaapi` with the private driver; GStreamer `v4l2slh264dec` | FFmpeg native, mpv `--hwdec=no` |
| HEVC Main / Main 10 | same; `v4l2slh265dec` | FFmpeg native |
| VP9 profile 0/2, at least 64 px | same; `v4l2slvp9dec` | FFmpeg native or libvpx |
| AV1 Main 8/10-bit, at least 16 px | same; `v4l2slav1dec` | dav1d |
| VP8, MPEG-2, MPEG-4, ProRes, MJPEG, Theora; 4:2:2 or 4:4:4; 12-bit; interlaced | none | software only, with the reason given |

A hardware route is admitted only when every gate holds:
- J716c on build 58 or 79;
- speaker protection at its safe value;
- AVD bound, with its decoder and media nodes found by sysfs name;
- the image the kernel would load for this start equals the pinned firmware digest
  (`firmware_class.path=` first, then the standard search order);
- for vaapi, the private driver staged and unmodified;
- a private qualification record for this route, codec, bit depth, release, module digest, firmware
  digest and driver digest.

A record is written only by `avd.py qualify` from a supervised slot run in which every fixture of that
codec decoded bit-exact with the AVD interrupt counter advancing. Today no record exists and AVD is
unbound, so every plan is software. That is the correct answer for this machine now.

The driver environment confines libva-v4l2_request:
- `LIBVA_V4L2_REQUEST_MEDIA_PATH` is the AVD media node, so the driver does not scan
  `/dev/media0..63`, which includes the camera.
- `V4L2R_NO_ENCODE=1` and `V4L2R_NO_CONVERT=1` stop its `/dev/video*` scans for an encoder and a
  converter.
- `LIBVA_DRIVERS_PATH` and `LIBVA_DRIVER_NAME=v4l2_request` select the private copy.

Slot jobs also run in bubblewrap with a fresh `/dev` holding only the AVD video and media nodes and the
render node.

The strict FFmpeg form (`-hwaccel_output_format vaapi` plus `hwdownload`) cannot fall back to software
silently. If the hardware path fails, the command fails. The tests prove this in a sandbox with no
devices.

`scratch/` holds the untrusted downloads in their own 0700 folders:
- the signed package and its signature (`pins verify` re-checks them);
- the two PKGBUILD revisions;
- the source tarball and the two sourced files, kept for the hash checks above.

Nothing in `scratch/` is executed.

## Commands

```
cd ~/Projects/eyelinux/summit/bridge79/avdlab
A="nice -n 19 taskset -c 17 python3 -IB avd.py"
$A pins verify                  # digest, size, keyring, gpgv VALIDSIG, driver digest; staged copy
$A pins inspect                 # package listing, ELF facts, libva compatibility
$A fixtures check               # every clip against FIXTURES.json and webapps' SHA256SUMS
$A refs verify                  # prints the capped plan; with --run (slot only) re-decodes and compares
$A vectors check                # the public vectors against both pins and VECTORS.json (hashing only)
$A players plan [--verbose]     # the 52 capped player checks; 'players run --run' only in a slot
$A route plan --client mpv --codec av1 fixtures/clip-av1.webm
$A trial plan                   # the proposed trial Stage 2 and ktrial's own checks (no files written)
nice -n 19 taskset -c 17 prlimit --as=2147483648 python3 -IB -m unittest discover -s tests
```

For the supervised slot on the trial start only (FIRMWARE_TRIAL.md):

```
$A trial verify-boot            # state "bound" or stop
$A slot-plan                    # the jobs; opens nothing
python3 -IB avd.py slot-run --slot TOKEN --out RUNDIR    # shared lease, thermal and AC guards, 60 s deadline per job
python3 -IB avd.py qualify RUNDIR --slot TOKEN           # outcomes; records only for codecs that fully passed
```

## Evidence

`evidence/avdlab-20261221T191007Z.json` holds the following, recorded on the running 58 start.
No personal paths are in it, and the partition ID is redacted.

- **Package and build:**
  - pin checks;
  - `.BUILDINFO`: PKGBUILD sha256 `a189f420…42bb` equals the downloaded PKGBUILD; built with `check`
    (meson test) against libva 2.24.1;
  - the source tarball equals the PKGBUILD pin `e401c371…`;
  - `profile.d` and `environment.d` files equal their PKGBUILD sums;
  - `SUPPORT.md` has 0 `supported` rows.
- **Driver ELF:**
  - aarch64 shared object;
  - NEEDED `libva.so.2`, `libgcc_s.so.1`, `libc.so.6`, `ld-linux-aarch64.so.1`;
  - no RPATH or RUNPATH;
  - exports `__vaDriverInit_1_24`, which matches the installed libva (`VA_MINOR_VERSION 24`).
- **Fixtures and references:** fixture check, reference table, and `refs verify`.
- **Firmware trial:**
  - `trial plan`: the guarded eye79 loader plus `firmware_class.path=/var/lib/eyelinux-avdlab/fw`,
    443 of 1000 bytes. Checks: derive, maps-back, guarded-kept, one-word, ktrial-classifies, length,
    stock-ktrial-refuses.
  - `trial initramfs`: the eye79 bundle's initramfs (sha256 `3ccc7b5a…`, 70 members: bash `/init`,
    `nvme-apple`, `apple-sart`, btrfs and the raid helpers) has no AVD module or firmware. AVD can
    only probe after the switch to the real root, so the trial's firmware folder on the root file
    system is enough.
  - `trial verify-boot` now: `not-a-firmware-trial`.
- **Route plans** on this start for mpv, FFmpeg and GStreamer, for AV1 8/10, VP9, HEVC, H.264, VP8
  and MPEG-2: all software. AVD codecs say "AVD not bound" and "firmware missing"; VP8 and MPEG-2 say
  "no AVD decoder".
- **Slot plan:** not ready; no AVD video or media node.

The strict FFmpeg VA-API pipeline, run in the sandbox, fails with `No VA display found for device
/dev/dri/renderD128` (exit 234, no frames). The sandbox's `/dev` holds only `null`, `zero`, `full`,
`random`, `urandom`, `tty`, `ptmx`, `pts`, `shm` and `fd`.

## Limits

- **No hardware result.** AVD is unbound on both builds, so nothing here was decoded on AVD. Every
  hardware outcome is `untested`. The VA-API and v4l2codecs routes stay closed until a supervised slot
  on a start with AVD bound writes a record. That needs a reviewed ktrial change and a root-owned
  firmware copy (`FIRMWARE_TRIAL.md`).
- **No T6050 driver evidence.** The driver's own support contract has zero `supported` rows, and its
  evidence is M1 only. The T6050 evidence is upstream #4094 (M5 Pro, GStreamer route, 17 of 19 clips
  bit-exact). The VA-API route on M5 Max rests on #1322, which was closed without merging.
- **Render node.** VA-API needs a DRM render node (`/dev/dri/renderD128`) for its display, even
  though decoding is on AVD. libva checks that the device is DRM, so slot jobs must expose the GPU
  render node. It was never opened here.
- **Display playback is not sandboxed.** mpv `--hwdec=vaapi` with a window runs outside bubblewrap.
  There, only the driver environment (media path, no encoder or converter scan) limits which devices
  the driver opens. The slot runs mpv headless (`vaapi-copy`) and proves it used AVD through its log
  line and the interrupt counter. Bit-exactness comes from FFmpeg, which uses the same libavcodec
  VA-API path and driver.
- **Clip coverage.**
  - No generated HEVC Main 10 clip: the installed x265 4.3 is an 8-bit-only build. The public
    JCT-VC vector `DBLK_A_MAIN10_VIXS_4` now covers Main 10 with the HM reference MD5
    (`PLAYERS.md`), but only for the whole output, and its decode is staged. Records are per bit
    depth, so 10-bit HEVC stays in software until a slot qualifies it.
  - No second decoder for H.264, HEVC or MPEG-2 in this FFmpeg (no libde265 or openh264). Those
    references rest on FFmpeg's native decoders plus the frame-index pattern.
  - Clips are 256x144, so they cannot show upstream size-dependent faults: the 8K AV1 FIFO issue
    (#3896) or VP9 under 64 px. AV1 film grain, still open upstream (#5642, libva #26), now has a
    libaom vector with per-frame references; the check is staged.
- **Records are coarse.** A record admits a whole codec and bit depth on one release, module,
  firmware and driver; it says nothing about profiles or sizes beyond the clips. Records are made on
  the trial start, and the default start keeps AVD unbound, so in practice they matter only on a later
  start where AVD is bound.
- **Driver binary not rebuilt.** It is trusted through the Aurora signature and the published digest.
  The source tarball matches the PKGBUILD, but rebuilding it to compare bytes needs a meson build and
  your approval.
- **Browsers out of scope.** No Firefox or Chromium route (RDD and sandbox patches), and no encode
  route (AVE).
