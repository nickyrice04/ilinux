# Chromium 153 on the M5 Max

**Decision on 21 December 2026.** Keep the user's browser unchanged. Hardware WebGL and compositing work, and the complete ANGLE Vulkan path can run WebGPU compute and rendering. I could not verify a working hardware path with the GPU process sandbox initialized. No alternate browser launcher or flags were installed.

## Two independent checks

Every test used a networkless namespace, a disposable profile, no real display server, input, sound or camera, and at most one render node. Chromium's `chrome://sandbox` page said its main sandbox checks passed. Chromium's separate `SystemInfo.getInfo` field `gpu.auxAttributes.sandboxed` was false on the functioning hardware paths, including the default profile. The Chromium log warns that GPU sandbox initialization saw multiple threads. That warning is consistent with the sandbox code shipped at this version returning false. The GPU initializer records that return independently. [report.py](../runner/report.py) now requires both checks and an out-of-process GPU. This observation describes these isolated launches. I did not inspect the user's running browser.

Forcing earlier sandbox startup in the two controls made the GPU field true. Both lost hardware initialization. The default path logged a denied EGL library load and the Vulkan path reported an incompatible driver. Disabling threaded GL and the Mesa disk shader cache in two more controls made no difference to the sandbox result. None of these settings changed browser policy outside the test.

## Results by workload

- The headless control with automatic ANGLE failed to find X11. Explicit EGL worked, as did Vulkan. The software run used SwiftShader and missed 31.1% of the tested WebGL frame intervals by the harness criterion. The headless result alone would have given the wrong conclusion about Wayland.
- I added [a private Sway display](../runner/surface_guest.py) using the project's isolated Sway and wlroots dependencies. It checks that a single private output exists and that the compositor actually receives an xdg-shell or Xwayland window. The pixman compositor had no GPU browser compositing. The GLES compositor enabled it on the real render node. No KMS or display nodes were exposed. The latter test is more representative of daily graphics.
- In that nine-mode run the default GL path rendered the expected WebGL and Canvas pixels, without WebGPU. Enabling Vulkan alone produced invalid shared textures. A partial Vulkan flag set failed the nearest-neighbor Canvas check. The complete ANGLE and Skia Vulkan path passed the 8 WebGL, 10 Canvas and 4 WebGPU checks, with hardware compositing and 0% WebGPU frame intervals above 1.5 times the median.
- I added an [extended test](../pages/webwork.html). It checks two complete tiled 257 × 263 by 263 × 191 products against exact CPU results, dispatching one and then eight products. It also checks instancing, indexed triangles, depth ordering, resize, texture transfer to Canvas 2D, 16 pixel probes and device errors. Three cold profiles passed all seven extended checks in order one, order two and order three. The batches of eight products including the result readback took 2.4, 2.5 and 2.6 ms. Each batch came after a warm-up in that process.
- Browser video decode stayed on CPU for VP9, AV1 and H.264. Playback of the two-second 30 fps clips exceeded two drops per clip in at least one case in every hardware-composited mode. Turning off all pixel readbacks still left 16 drops out of 360 on default and 17 on Vulkan. A 120 Hz synthetic output still had roughly 16.7 ms between browser animation frames. These short clips and nested compositor timings cannot establish physical-panel frame loss, real 120 Hz behavior or 4K performance.

## Follow-up on December 22

With GPU compositing on private Wayland, the observed mean was 2.71 drops per two-second clip. A [replay of the virtual display clock](../../system/webtiming/README.md) predicts 2.78. The fit uses the recorded timing distribution. This makes clock drift a plausible explanation, subject to a controlled browser rerun. The CPU-composited case remains unexplained. The [panel and test output have different timing paths](../../system/tools/DISPLAY.md). The playback failures above remain part of the historical results.

## Repeat after an update

These are historical commands. The [incident hold](../../resilience/README.md) still applies.

The desktop tests need the private Sway packages in `summit/desktop/lab/deps`. Use a free local test interval in Eastern time. The runner requires mains, a cool die, the shared lock and readable kernel logs. The existing time window is the original test slot. Use `--window HH:MM-HH:MM` for a different interval. Run from `summit/webapps`.

```sh
runner/run_trial.sh --compositor gles2 --modes wl-default,wl-vulkan
runner/run_trial.sh --compositor gles2 --modes wl-vulkan --pages webgl2,canvas2d,webgpu,webwork,video,webcodecs
python3 -IB runner/report.py
```

The report for the current stack should give **no recommendation**. No test touched the Chromium flags file, a real profile, browser sessions, permission stores or firmware. Archived `summary.txt` files report which graphics API ran. For final qualification use the current report on the corresponding JSON.
