# Chromium graphics and video on the M5 Max

**Keep the main profile unchanged.** The [real browser results](docs/RESULTS.md) cover private Wayland, XWayland and headless tests. Default Wayland rendered WebGL. A full ANGLE Vulkan profile passed the WebGPU compute and rendering checks, but failed the independent GPU sandbox check. Video decoded on CPU. The [virtual display timing analysis](../system/webtiming/README.md) explains most of the frame loss on GPU-composited private Wayland. Delivery on the built-in panel remains unmeasured. No alternate profile is approved for daily use.

The test system runs Chromium 153 on Arch Linux ARM with the packaged Mesa Aurora driver and a 16K-page 7.3 kernel. All test launches use isolated profiles and local fixtures.

## Layout

| Path | What |
|---|---|
| `pages/` | 5 deterministic local test pages and `common.js`. No network, storage, camera, microphone or user data. |
| `fixtures/` | 2 s synthetic clips (VP9, AV1, H.264), 256x144, each frame encodes its own index. `make_fixtures.sh` rebuilds them bit for bit, and `verify_fixtures.py` decodes every frame. |
| `runner/trial.py` | The guarded, bounded trial (one job). `run_trial.sh` is the one command. `report.py` turns the evidence into a per-mode verdict. |
| `runner/test_*.py` | Tests with no browser: pure logic, plus a fake browser that speaks DevTools inside the real sandbox. |
| `perapp/webapp_gfx.py` | Per-app launchers with a graphics profile. Reversible, dry-run by default, never installed here. |
| `inventory/` | `inventory.sh` (packaging and system files only) and its output `chromium-inventory.txt`. |
| `upstream/` | Reference copies of public upstream files that were read (untrusted, never executed); see `SOURCES.txt`. |
| `evidence/` | Trial results, machine-readable logs and selected pinned runners. |
| `docs/FINDINGS.md` | Inventory, upstream research, alternatives and the update/rollback detail. |

## The guarded trial: one command

The December 21 window of **06:47–07:03 America/New_York** has expired. Keep the [incident hold](../resilience/README.md) in force. These commands document the earlier run as the desktop user without sudo.

    ~/Projects/eyelinux/summit/webapps/runner/run_trial.sh

To preview the checks and commands without starting anything, add `--dry-run`.
The script checks the fixture hashes, then runs `trial.py`. Expected run time is
about 3 minutes; the hard cap is 7 minutes and the end of the window.

Before starting, it **refuses** (exit 3) in any of these cases:
- outside the window;
- the shared lock `/run/user/1000/eyelinux-v10.lock` is held (non-blocking exclusive `flock`, held for the whole job);
- not on mains power;
- SoC die at 60 °C or above (sensor `macsmc_soc_die`);
- the kernel log is unreadable, or had GPU/DRM trouble in the last 15 minutes.

While running, it **aborts** (exit 4) and SIGKILLs the browser's sandbox at once if:
- the SoC die goes above 70 °C (read once a second);
- any new kernel line comes from the GPU driver (aurora/asahi/agx);
- any DRM/DART/IOMMU/DCP error or kernel splat appears (checked every 2 s);
- a Chromium GPU process crashes;
- the window or budget runs out.

A GPU process that fails to initialise and falls back is recorded as a result, not an abort.

Modes are run one at a time, in order, each in a fresh sandbox and profile:

| Mode | Chromium flags (besides the common headless set) | Device nodes visible |
|---|---|---|
| software | `--disable-gpu` | none |
| default | `--enable-gpu` (headless otherwise forces software rendering) | `/dev/dri/renderD128` only |
| angle-gl | `--enable-gpu --use-gl=angle --use-angle=gl-egl` (the EGL path `--use-angle=gl` takes on Wayland) | render node only |
| angle-vulkan | `--enable-gpu --use-gl=angle --use-angle=vulkan --enable-features=Vulkan --disable-vulkan-surface` | render node only |

GPU modes also set `EGL_PLATFORM=surfaceless`, an environment variable that Mesa
and glvnd document. Headless hands EGL the default display, and Mesa's default
platform is X11, which does not exist in the sandbox. The variable stands in for
the Wayland display of a desktop session. It changes no Chromium policy, flag or
blocklist decision.

Isolation:
- **Sandbox:** each browser runs in `bwrap` with new user, PID, network, IPC and UTS namespaces. The only network is loopback, and DevTools uses `--remote-debugging-pipe`, so no ports are opened.
- **Throwaway home and profile:** `/home`, `/run`, `/tmp` and `/var` are empty tmpfs, so no real profile, history or session is visible. There is no D-Bus, Wayland or PipeWire, the machine-id is fake, and only `pages/` and `fixtures/` are bound in (read-only).
- **Chromium's own sandbox stays on.** It is read back from `chrome://sandbox` for every mode.
- **Never passed:** `--no-sandbox`, `--ignore-gpu-blocklist`, `--enable-unsafe-webgpu`, `--enable-unsafe-swiftshader`, `--allow-file-access-from-files`, a debugging port, or any other flag in `trial.py`'s `DENY` list.
- **Camera and video nodes are never exposed.** No `/dev/video*`, `/dev/media*` or display (`card*`) nodes are in the sandbox.

Evidence goes to `evidence/trial-<UTC>/`:
- `summary.txt`;
- `results.json`: per page, every check with its detail, metrics, WebGL/WebGPU identity strings, the `SystemInfo` feature status, sandbox status, and the "Problems Detected" and "Log Messages" sections of `chrome://gpu`;
- `guard.json`: temperatures, lock, abort reason, input hashes;
- `MODE.chromium.log`: only graphics, media and error lines, with hex values redacted.

The runner discards raw kernel and browser logs. Public graphics device identifiers and version strings may appear in renderer names.

Exit codes: 0 completed (failed checks are findings), 2 tool error, 3 refused, 4 aborted.

After the trial, `python3 -I -B runner/report.py` gives each mode a verdict and
suggests a per-app profile.

## What the pages assert

| Page | Pixel and timing assertions |
|---|---|
| webgl2 | Renderer identity, plus whether the context passes `failIfMajorPerformanceCaveat` (a software context fails it). Exact readback of clear colour, flat quadrants, a 4x4 NEAREST texture, 16 instanced quads, an R32F target holding 1.5, and an MSAA resolve. 120 frames of an instanced scene give rAF pacing (median, p95, jank % = intervals > 1.5x median). |
| canvas2d | Pacing of 120 frames (rects, arcs, sprite blits), measured before any readback. Then exact pixel checks on the default canvas and on a `willReadFrequently` (CPU) canvas: quadrants, nearest-neighbour scaling, alpha blend, path fill, gradient monotonicity. |
| webgpu | `requestAdapter` only as offered; no adapter is a result. Adapter identity and whether it is a fallback adapter. Exact compute (1024 values), an exact scissored render and copy, submit latency, canvas pacing, no uncaptured errors. |
| video | Each codec played twice, muted. MediaSource fed from script: every presented frame is drawn and its index bits must match `mediaTime`. Plain `<video src>`: timing only, because a `file://` page cannot read back file media pixels without an unsafe flag. Checks: ≥57/60 frames presented, in order, last frame 59, ≤2 dropped, median presentation interval 33.3 ± 4 ms, no gap above 2 frame periods, colour patches within 40/255. Also Media Capabilities `smooth`/`powerEfficient`. |
| webcodecs | `VideoDecoder` support for no-preference, prefer-hardware and prefer-software. Every decoded frame: exact timestamps and order, frame i shows index i, display size 256x144, colours within 40/255, decode throughput. |

"Accelerated" means WebGL 2 on a non-software renderer **and** `gpu_compositing`
enabled in `SystemInfo`. Software is recognised by SwiftShader, llvmpipe or
softpipe renderer strings, by the performance-caveat probe, and by the
`disabled_software`/`unavailable_software` feature states. Headless pacing is the
virtual display's 60 Hz begin-frame clock. It shows whether rendering keeps up,
**not** how Wayland presentation behaves on the panel.

## Experimental profile tool (`perapp/webapp_gfx.py`)

The commands below document the tool for later retesting. No launchers were installed.

GPU flags act on a whole Chromium process. An Omarchy web app
(`omarchy-launch-webapp`) is handed to the browser that is already running
(`omarchy-cmd-browser-handoff`), so per-app flags would be ignored. A per-app
graphics choice therefore needs its own browser process, which means its own
`--user-data-dir`. This tool writes such launchers:

    perapp/webapp_gfx.py profiles
    perapp/webapp_gfx.py plan    "Video Site" https://video.example/ --profile angle-gl   # prints, writes nothing
    perapp/webapp_gfx.py install "Video Site" https://video.example/ --profile angle-gl   # dry run
    perapp/webapp_gfx.py install "Video Site" https://video.example/ --profile angle-gl --apply
    perapp/webapp_gfx.py verify | requalify | list
    perapp/webapp_gfx.py undo "Video Site" [--purge-profile] [--apply]

The profiles are `default`, `angle-gl`, `angle-vulkan`, `software` and
`xwayland`; see `profiles`. The tool behaves as follows:
- **Writes**, and only with `--apply`, two files, never over an existing one:
  - `~/.local/share/applications/webapp-gfx-SLUG.desktop`;
  - `~/.local/state/webapp-gfx/SLUG.json`, a manifest holding the written file's sha256 and the package versions it was installed under.
- **Separate profile:** the app gets its own Chromium profile in `~/.local/share/webapp-gfx/profiles/SLUG`, created by Chromium. Sign in once there. The main profile is never read or changed.
- **Keeps Omarchy's features:** Chromium honours only the last `--enable-features`, and the Arch launcher puts `chromium-flags.conf` flags *before* command-line flags. So a profile that adds features merges in the features from `$XDG_CONFIG_HOME/chromium-flags.conf`, and `verify` reports when that file has changed since install.
- **Coexists with Omarchy:** `omarchy-webapp-remove-all` matches only `Exec=omarchy-launch-webapp` / `omarchy-webapp-handler`, so it leaves these launchers alone.
- **Only safe flags:** no profile can produce an unsafe flag, because the same deny list is applied.

The tool has been tested only against a temporary HOME. It was **not**
installed or run on this machine's real home.

## After an update

- **Chromium package:**
  - Launchers keep working, and Chromium discards its GPU caches on a version change.
  - Flag and feature names can change between milestones: the repository is already at 159 while 153 is installed.
  - `verify`/`requalify` report the version change. Rerun the guarded trial in an authorised slot, then for each app either keep it (undo, then install again to record the new versions) or switch profile.
- **mesa-aurora / vulkan-aurora:** the GPU blocklist and driver-bug decisions depend on driver strings, and the GL/Vulkan behaviour can change. Requalify the same way.
- **Omarchy (omarchy-dev, omarchy-settings-dev):** if `chromium-flags.conf` gains features, `verify` flags the stale merge. Undo and install again.
- **Kernel or GPU firmware:** requalify. On boot, `aurora-gpu-ready.service` waits up to 25 s for the render node before the display manager starts. A browser started before the GPU is ready uses software for that session, so restart the app.
- **Nothing is changed automatically.** No hook, timer or session change is installed.

## Exact rollback

Per app (only files the tool wrote; a launcher edited since install is left in place and reported):

    perapp/webapp_gfx.py undo "NAME" --apply                  # launcher + manifest
    perapp/webapp_gfx.py undo "NAME" --purge-profile --apply  # also that app's own Chromium profile

The same by hand:

    rm ~/.local/share/applications/webapp-gfx-SLUG.desktop ~/.local/state/webapp-gfx/SLUG.json
    rm -r ~/.local/share/webapp-gfx/profiles/SLUG          # optional: the app's sign-ins

Everything:

    rm ~/.local/share/applications/webapp-gfx-*.desktop
    rm -r ~/.local/state/webapp-gfx ~/.local/share/webapp-gfx

The trial itself leaves only `evidence/trial-*` behind; delete that directory to
undo it. The main browser, its profile, `chromium-flags.conf`, Omarchy web apps
and system files are never touched.

## Limits (read before trusting a result)

- **Presentation matters.** Modes starting with `wl-` create a private Wayland compositor. The `x11` test also runs XWayland. Neither exercises the actual panel.
- **No hardware video decode is possible on this build and kernel:**
  - VA-API is compiled out (`use_vaapi=false`), and Mesa ships no VA-API driver for this GPU.
  - V4L2 is compiled in, but the Apple video decoder has no V4L2 node on this kernel.
  - Smooth video therefore means software decode (dav1d, libvpx, FFmpeg) plus GPU or CPU compositing. The trial measures exactly that at 256x144. It does not show 4K headroom.
- **V4L2 probing (from source, not observed):**
  - Chromium 153 built with V4L2 enumerates `/dev/video0` to `/dev/video255` on generic Linux; the code says the pattern is "shared with ISP devices".
  - The desktop-Linux GPU sandbox broker does not allow those paths, but whether any probe happens before the sandbox starts was not settled.
  - The trial never exposes these nodes. See `docs/FINDINGS.md`.
- **WebGPU.** GL interop is restricted on this driver. A Vulkan desktop path exposed WebGPU without any override of the browser blocklist. See the [measured limitations](docs/RESULTS.md).
- **Software mode.** Chromium used SwiftShader in the software headless test. Fallback is not guaranteed between versions.
- **Small, synthetic workloads:** the trial shows correctness and steadiness, not peak performance.
- **Temperature:** at 04:55 another job (8 clang processes) held the SoC at about 68 °C. The trial will refuse to start unless the SoC is below 60 °C.

## Reproduce and test (no browser, no GPU)

    fixtures/make_fixtures.sh /tmp/x && (cd /tmp/x && sha256sum -c ~/Projects/eyelinux/summit/webapps/fixtures/SHA256SUMS)
    python3 -I -B fixtures/verify_fixtures.py
    python3 -I -B runner/test_trial.py      # 15 tests, includes the fake browser in the real bwrap sandbox
    python3 -I -B runner/test_report.py     # 3 tests
    python3 -I -B perapp/test_webapp_gfx.py # 5 tests, temporary HOME only
    inventory/inventory.sh > /tmp/inv.txt

## Public tests reused or considered

Ideas were reused and no code was copied:
- Khronos WebGL conformance tests (exact clear, texture and MSAA readback);
- the WebGPU CTS (exact buffer and copy results);
- Chromium's `content/test/data/gpu` pixel tests (quadrant and colour pixel checks);
- the web-platform-tests WebCodecs suite (decode every frame and check timestamps).

They were not vendored: they are large, network-oriented and not needed for these small assertions.
