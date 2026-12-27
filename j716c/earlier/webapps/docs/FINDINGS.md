# Inventory, upstream research and alternatives

The inventory and code review predate the [isolated browser tests](RESULTS.md). Section 3 includes the results from those tests.

- **[pkg]** from local packaging or system files (`inventory/chromium-inventory.txt`);
- **[src]** from upstream source read at the installed tag (`upstream/SOURCES.txt`);
- **[doc]** from public documentation or reports (links at the end);
- **[open]** not settled.

## 1. Installed stack [pkg]

- **Chromium package:** `chromium 153.0.8010.36-1`, aarch64, Arch Linux ARM build system, built 2026-09-12, installed 2026-10-16.
- **Launcher:** `/usr/bin/chromium` is the Arch launcher (ELF). It reads `/etc/chromium-flags.conf` (absent) and then `$XDG_CONFIG_HOME/chromium-flags.conf`, and execs `/usr/lib/chromium/chromium`.
- **Bundled in `/usr/lib/chromium`:** `chrome-sandbox` (setuid root) and ANGLE (`libEGL.so`, `libGLESv2.so`). SwiftShader (`libvk_swiftshader.so`) and a Vulkan loader also ship there.
- **16K pages:** the kernel page size is 16384. Every ELF LOAD segment checked (Chromium, crashpad, sandbox, ANGLE, SwiftShader, Mesa `libgallium`, `libvulkan_asahi`, libva, dav1d, aom) is aligned to 0x10000, so all of them are compatible with 16K pages.
- **Managed policies** (`/etc/chromium/policies/managed`, not owned by any package):
  - `BrowserThemeColor`, `BrowserColorScheme`;
  - `ComponentUpdatesEnabled: false`;
  - `DefaultBrowserSettingEnabled: false`.
  None of them is about graphics. The trial runs with them (realistic).
- **Omarchy default flags** (`/usr/share/omarchy/config/chromium-flags.conf`, identical to `/etc/skel`):
  - `--ozone-platform=wayland --ozone-platform-hint=wayland`;
  - `--password-store=gnome-libsecret`;
  - `--enable-features=TouchpadOverscrollHistoryNavigation,OverlayScrollbar`;
  - three `--load-extension` paths;
  - `--no-default-browser-check`.

  There are **no GPU flags**, so Chromium's defaults apply: ANGLE on OpenGL ES via EGL on Wayland. The user's own copy of this file was not read (user file).
- **Mesa and Vulkan drivers:**
  - `mesa-aurora 26.3.0_devel (2026-12-02, d1c183b2c39)` provides the DRI drivers `aurora`, `asahi`, `apple`, `zink`, `swrast` and others.
  - VA-API drivers exist only for `nouveau`, `r600` and `radeonsi`, so there is **no VA-API for this GPU**.
  - `vulkan-aurora` provides the ICD `asahi_icd.aarch64.json` (`libvulkan_asahi.so`) and the implicit layer `VkLayer_MESA_device_select`.
  - glvnd EGL vendor: `50_mesa.json`.
- **DRM nodes:**
  - `card0` and `renderD128` are driven by `aurora` (the GPU); `card1` by `apple-drm` (the display).
  - `renderD128` is `crw-rw-rw-`; the card nodes are group video with ACLs.
- **Codecs and tools:** FFmpeg 9.0.2, dav1d 1.5.4, libvpx 1.17, aom 3.15.2, openh264 2.6, bubblewrap 0.13.1, hyprland 0.56.2 and XWayland. No vulkan-tools, mesa-utils or libva-utils is installed (and none were installed).
- **Omarchy web apps:**
  - `omarchy-launch-webapp` hands the URL to the running browser through its singleton socket (`omarchy-cmd-browser-handoff`).
  - It falls back to `chromium --app=URL` in a new process only when the handoff is impossible: a custom `CHROME_USER_DATA_DIR`/`CHROME_CONFIG_HOME`, non-standard flags in the flags file, or an argument starting `--user-data-dir`.

## 2. Upstream research

### Headless and the GPU [doc][src]

- Headless Chrome forces software rendering unless `--enable-gpu` is given (`docs/gpu/using-gpu-hardware-in-headless-chrome.md` at 153).
- Without the flag, `--use-gl=angle --use-angle=swiftshader-webgl` is appended unless the user chose `--use-gl`/`--use-angle` (`headless_content_main_delegate.cc`).
- GL autodetection "requires X11"; forcing `--use-angle=vulkan` "has been found to work at least on some Linux configurations".
- The headless Ozone platform allows only ANGLE on EGL (`headless_surface_factory.cc`).
- It passes `EGL_DEFAULT_DISPLAY` with no platform type, so ANGLE's GL backend asks the system EGL (glvnd, then Mesa) for its default platform. That is X11 in this build and absent in the sandbox, which explains the upstream doc's "requires X11".
- The trial therefore sets Mesa's documented `EGL_PLATFORM=surfaceless` for the GPU modes and uses `--use-angle=gl-egl`, a valid value in `ui/gl/gl_switches.cc` at 153. Neither changes a policy. So the trial's GPU modes are ANGLE modes with `--enable-gpu`. That flag only lifts the forced software path; it does not bypass the blocklist.
- The Chrome blog's headless GPU recipe adds `--enable-unsafe-webgpu` and `--no-sandbox`. The trial does **not** use either.

### How a GPU failure looks in the log at 153 [src]

- **Init failure:** a GPU process whose initialisation fails logs `gpu initialization completed init_success:0` (`content/gpu/gpu_main.cc`) and exits with `RESULT_CODE_GPU_DEAD_ON_ARRIVAL` (4, `content/public/common/result_codes.h`).
  - The browser then logs `GPU process exited unexpectedly: exit_code=N` (`gpu_process_host.cc`). N is the raw wait status (`base/process/kill_posix.cc`), so this exit shows as 1024.
  - The older "Exiting GPU process due to errors during initialization" line does not exist at 153.
- **Crash:** a death by signal shows as N below 256 (11 or 139 SIGSEGV, 5 or 133 SIGTRAP, 6 or 134 SIGABRT, 31 or 159 SIGSYS).
- **How `trial.py` classifies them:**
  - **Abort:** a signal death, or an unexplained exit.
  - **Recorded fallback** (the run continues with the next mode): a dead-on-arrival exit, or any exit after `init_success:0`.
  - **Abort:** "GPU process isn't usable. Goodbye." (LOG(FATAL) in `gpu_data_manager_impl_private.cc`), unless it follows such a fallback.

### SwiftShader [doc]

Automatic SwiftShader fallback for WebGL is deprecated and is refused without
`--enable-unsafe-swiftshader` (enforced from M139). This is a security
decision (JIT in the GPU process). Consequences:
- in **software** mode, WebGL is expected to be unavailable;
- a WebGL 2 context that reports SwiftShader would mean the browser chose explicit SwiftShader.

### Blocklist at 153 [src]

`gpu/config/software_rendering_list.json` has 84 entries. **None names Apple, Asahi, AGX or aurora.** The ones that can apply on this machine:
- **#3:** a software GL renderer (llvmpipe/softpipe) disables everything. This is the safety net.
- **#186:** "Disable webgpu on vk via gl interop", for every GPU except Intel Gen12+ on Mesa ≥ 22.0 and NVIDIA ≥ 535.183.01. This is how Linux WebGPU ships (Vulkan for WebGPU, GL for the rest).
  - Expected: no WebGPU adapter in the GL modes, unless the full-Vulkan mode takes another path. The isolated trials confirmed this difference.
- **Older Mesa entries (#17, #134, …):** they have version bounds far below 26.x and do not apply.

`gpu_driver_bug_list.json` (101 KB) was fetched for reference; the trial records
how many workarounds are active (count only).

### WebGPU on Linux [doc]

- Chrome 144 (January 2026) started WebGPU on Linux with Intel Gen12+.
- Chrome 147-148 extended it to recent NVIDIA drivers on Wayland.
- Chrome 157-160 add a flag to use the OpenGL ES backend (compatibility mode) for testing.

Apple GPUs on Linux are not in any announced rollout. The installed 153 is
older than current stable (157-160), so WebGPU behaviour can change after an update.

### Video decode on this build [src][pkg]

- **Build options:** Arch Linux ARM builds Chromium with `use_vaapi=false`, `use_v4l2_codec=true` and `use_av1_hw_decoder=true` (current PKGBUILD 159; the header lists "disable vaapi, enable v4l2" as a standing ALARM change).
  - The installed binary contains `V4L2VideoDecoder` strings, which is consistent with that.
- **How V4L2 devices are found:** on generic Linux (not ChromeOS), `V4L2Device::EnumerateDevicesForType` tries `/dev/video0` to `/dev/video255`. The source says the pattern "is shared with ISP devices". It opens each node and enumerates its formats to tell decoders from other devices.
- **Sandbox:** the GPU sandbox broker on desktop Linux allows only:
  - `/dev/dri/card0-9`;
  - NVIDIA nodes;
  - `/dev/shm`;
  - a few Vulkan ICD paths.

  V4L2 node permissions are added only for ChromeOS and Chromecast (`content/common/gpu_pre_sandbox_hook_linux.cc`).
- **[open]** Whether the real browser opens this laptop's camera/ISP `/dev/video*` nodes before its sandbox starts is not settled from source. Checking it would need a run with those nodes visible, which this task does not allow (no camera). It is listed as a follow-up.
- **No hardware decoder exists anyway.** The Apple video decoder has no V4L2 node on this kernel (build 58, previous task), and there is no VA-API driver. Decode is software: libvpx/dav1d/FFmpeg inside Chromium.
- **Expected video results:**
  - `powerEfficient: false` from Media Capabilities;
  - an empty `video_decoding` list;
  - `video_decode` reported as unavailable or software.

  The trial measures smoothness of software decode plus compositing.

### GL initialisation and the GPU sandbox on Linux [src]

- On desktop Linux, the GPU process initialises GL/Vulkan **before** starting its seccomp sandbox. That is how any Mesa driver works without being listed. The broker list above therefore matters only for later file opens.
- The broker allows `/dev/dri/card*` but not `renderD*`. The trial exposes only `renderD128`, which is the node Mesa's surfaceless/device EGL and the Vulkan driver use. Display nodes stay hidden.
- **[open]** Any later reopen in the GPU process (for example Dawn) would be refused in the trial but allowed on `card0` in the desktop session. Differences of that kind show up as WebGPU or GPU-feature differences, so they are a limit to keep in mind.

### Command line [src][doc]

- The Arch launcher (`foutrelis/chromium-launcher`) builds argv as: binary, then system flags-file entries, then user flags-file entries, then the command-line arguments.
- Chromium keeps the last value of a repeated switch, and the docs and commit messages say `--enable-features` cannot be chained.
- So:
  - a per-app `--ozone-platform=x11` overrides Omarchy's `wayland`;
  - a per-app `--enable-features` must repeat Omarchy's features. `webapp_gfx.py` merges them.

### Mesa for Apple GPUs [doc]

- **Asahi (upstream of this stack):**
  - OpenGL 4.6 and OpenGL ES 3.2 are conformant on M1/M2 (February 2024).
  - The Honeykrisp Vulkan driver was conformant for 1.3 (2024), then 1.4.
- **Aurora Silicon's Borealis:** a fork of Honeykrisp in its own Mesa fork that runs on M1 to M5 (Phoronix, 2026-10-23).
- **[open]** No Khronos conformance listing for M5 was found. The installed driver is a 26.3.0 development snapshot, which is one more reason to requalify after every Mesa update.

### Aurora platform [src]

`aurora-platform` (local clone, `libexec/aurora-gpu-ready`,
`systemd/aurora-gpu-ready.service`) loads the GPU driver early. It waits, bounded at 25 s, for the
render node before the display manager or greetd starts. A browser that started without
a render node would run in software for that session.

## 3. Per-app alternatives

All live browser settings remained unchanged. [Measured results](RESULTS.md) include the GPU sandbox field separately from browser sandbox status.

| Choice | How | Expected from research | Trial status |
|---|---|---|---|
| Keep as is (Omarchy web app in the main browser) | `omarchy-launch-webapp` | ANGLE GL on Wayland, software video decode, no WebGPU. Shares the main profile. | not testable headless (desktop presentation) |
| `default` profile in its own browser | `webapp_gfx.py … --profile default` | same as above, isolated profile | WebGL and Canvas work on private Wayland. No WebGPU. GPU process sandbox unconfirmed. |
| `angle-gl` | `--use-angle=gl` | pins today's default against future changes | Hardware GL, no WebGPU. GPU process sandbox unconfirmed. |
| `angle-vulkan` | `--use-angle=vulkan` plus the Vulkan, VulkanFromANGLE and DefaultANGLEVulkan features | Mesa Vulkan for GL and raster. The blocklist decides; it may fall back. | Correct WebGPU pixels and compute, held for sandbox and video timing. |
| `software` | `--disable-gpu` | CPU raster and compositing. The escape hatch for a misbehaving app. | Headless SwiftShader missed 31.1% of the WebGL timing target. |
| `xwayland` | `--ozone-platform=x11` | X11 path through XWayland. Only for apps with Wayland-specific trouble. | Hardware WebGL with private GLES compositor. No WebGPU. |
| Not offered | `--ignore-gpu-blocklist`, `--enable-unsafe-webgpu`, `--enable-unsafe-swiftshader`, `--disable-gpu-sandbox`, `--no-sandbox` | unsafe | never used |

## 4. Follow-ups (named)

- **webapps-trial-review** completed. Repeat the exact controls after a Chromium or Mesa update.
- **webapps-v4l2-probe-check:** settle whether the desktop browser opens camera/ISP `/dev/video*` nodes at start. This needs a separately authorised, camera-safe method (for example tracing opens with the camera driver unbound), so it is not done here.
- **webapps-desktop-confirm:** confirm a chosen profile in the real session. That is a live change, so it needs the user's go-ahead.

## Sources

- Chromium at 153.0.8010.36: `docs/gpu/using-gpu-hardware-in-headless-chrome.md`, `docs/gpu/swiftshader.md`, `gpu/config/software_rendering_list.json`, `media/gpu/v4l2/v4l2_device.cc`, `content/common/gpu_pre_sandbox_hook_linux.cc`, `headless/lib/headless_content_main_delegate.cc`, `ui/ozone/platform/headless/headless_surface_factory.cc` (hashes in `upstream/SOURCES.txt`). https://chromium.googlesource.com/chromium/src/+/refs/tags/153.0.8010.36/
- Arch launcher: https://github.com/foutrelis/chromium-launcher/blob/master/launcher.c
- Arch Linux ARM PKGBUILD: https://github.com/archlinuxarm/PKGBUILDs/blob/master/extra/chromium/PKGBUILD
- Headless GPU and WebGPU testing: https://developer.chrome.com/blog/supercharge-web-ai-testing
- SwiftShader deprecation: https://groups.google.com/a/chromium.org/g/blink-dev/c/yhFguWS_3pM
- WebGPU on Linux: https://developer.chrome.com/blog/new-in-webgpu-144 , https://developer.chrome.com/blog/new-in-webgpu-147-148
- `--enable-features` cannot be chained: https://chromium.googlesource.com/chromium/src/+/4218462f9473dfe78756fda1ef387dc70463a02b , https://wiki.archlinux.org/title/Talk:Chromium
- Asahi conformance: https://asahilinux.org/2024/02/conformant-gl46-on-the-m1/ , https://asahilinux.org/2024/06/vk13-on-the-m1-in-1-month/ , https://rosenzweig.io/blog/asahi-gpu-part-n.html
- Aurora Silicon Borealis: https://www.phoronix.com/news/Borealis-Vulkan-Driver
