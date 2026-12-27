# GRAPHICS-EXT: OpenGL path coverage and frame pacing (summit/graphics extension, 2026-12-21)

Owner: graphics worker (Orca task_e847cf1e4ab2). Standalone offline project: sources in `src/glmatrix/` and
`src/pace/`, binaries in `bin/glmatrix` and `bin/pace/pace`, reports in `runs/glmatrix-*` and `runs/pace-*`.
Nothing outside `summit/graphics/` was edited, installed or configured; the installer, launchers, selector and
drivers were not touched.

STATUS: DONE (GPU slot used 09:08:05-09:08:39, retest 09:16:12-09:16:16, lock released after each)

## What this answers

Which common OpenGL paths give correct pixels on this machine's GL stacks, and whether a representative frame
with typical hitches is presented on time (dropped frames), rather than peak scores.

In brief (details and evidence below):
- Correct output: Zink on the M5 (GL on the installed Vulkan driver) renders all 37 feature shapes correctly.
  Native GL on the M5 gets 30 right. In the other 7 it silently draws nothing or leaves buffers unwritten, with no
  GL error: 64 and 96 varying components (below its advertised limit of 96), fragment stencil export (an advertised
  extension), glPolygonMode(GL_LINE), GL_DEPTH_CLAMP, glClearBufferSubData and query buffer objects. 8x MSAA is
  not offered (GL_MAX_SAMPLES 4).
- Dropped frames: at 120 Hz neither GPU path drops a frame outside the injected hitches. First-use shader
  compilation and a 16 MiB buffer re-allocation cost 1-2 periods offscreen. Under Weston, native GL hid them in
  this run, while Zink delayed 3 presentations (gaps of 10.0, 14.6 and 21.6 ms instead of 8.33 ms).
- The probe was checked on the CPU path first: 37 of 37 pass, hashes are reproducible, and a corruption control
  is caught. One test bug, a false pass in `copies`, was found from the GPU data, fixed and retested.

The two tools:
- `glmatrix`: 37 small synthetic scenes, one OpenGL feature shape each, every result checked against a CPU
  reference (exact where the GL spec makes the result exact, a stated tolerance elsewhere). One JSON line per
  scene; each scene runs in its own process, so a crash or hang costs only that scene.
- `pace`: a frame-pacing workload (instanced lit boxes into an RGBA16F+D32F target, 9-tap post pass) that injects
  the hitches real applications hit (first use of a new shader program, a 4 MiB texture upload, a synchronous
  full-frame read-back, a 16 MiB vertex-buffer re-allocation) and reports presented, late and dropped frames,
  latency, CPU and GPU time per frame, per-event attribution, and an output check.

## glmatrix scenes

"M5 native gate" is the condition in the installed native GL driver (asahi, d1c183b) that the earlier lab found in
the source (`notes/upstream-research.md`, draw-shape conditions 1-10 and the precompiled-kernel rules). A scene
listed against a gate is expected to be refused or dropped by native GL on the M5 if that reading is right; the GPU
run measures it. Zink does not have these gates.

| Scene | What is checked | M5 native gate it probes |
|---|---|---|
| clear_scissor | glClear/glClearBuffer with scissor rectangles and a colour mask, exact | - |
| tri_smooth | smooth-shaded overlapping triangles vs CPU barycentric interpolation (tol 3) | - |
| varyings_8 / 16 / 24 | 32 / 64 / 96 varying components, each checked in the fragment shader | 2: 1-64 user components |
| interp_mix | smooth + flat + noperspective + centroid in one draw, both provoking-vertex conventions | 2: interpolation-mode mix |
| indexed_restart | indexed strips with primitive restart index and fixed index (GL 4.3), exact | - |
| instanced | divisor-1 attribute and gl_InstanceID placement, exact | - |
| tex_sample | RGBA8 nearest, bilinear (tol 2), repeat, mirrored repeat, texelFetch with gl_FragCoord | 2: position reads |
| tex_mipmap | glGenerateMipmap levels 1 (exact), 2 and 4 (tol 1); uploaded levels via textureLod | precompiled mipmap kernel |
| srgb | sRGB texture decode (188 -> 128), GL_FRAMEBUFFER_SRGB encode (0.5 -> 188), encode off | - |
| rt_formats | RGBA8, RGB10_A2, RGBA16, RGBA16F, RGBA32F, R11F_G11F_B10F, RG16, RG16F, R8, R32F targets; RGBA16F additive accumulation to 1.2 | - |
| mrt | 4 targets (RGBA8, RGBA16F, R32UI picking IDs, RG32F) in one pass, exact | 8: MRT residency |
| blend | 8 blend states (alpha, premultiplied, additive, min, max, subtract, reverse subtract, constant colour), tol 1 | - |
| dual_source | SRC1_COLOR dual-source blending (sub-pixel text), tol 1 | - |
| depth | LESS test with D16, D24, D24S8, D32F, D32FS8 plus depth read-back | 9: Z24 storage rule |
| stencil | INCR overlap counting, EQUAL-masked passes, stencil read-back, exact | - |
| stencil_export | fragment shader writes stencil (ARB_shader_stencil_export) | 3: fragment writes stencil |
| msaa | 2x, 4x, 8x colour resolved by glBlitFramebuffer: covered pixels exact, partial coverage present | 10: samples not 1/2/4 |
| ubo_std140 | std140 block with vec3, mat4, float[3], ivec2 padding, exact | - |
| compute_ssbo | compute shader with shared memory and barrier writing an SSBO (GL 4.3), exact | - |
| compute_image | compute imageStore into RGBA8, read back through an FBO, exact | storage PBE |
| xfb | transform feedback with rasterizer discard and a primitives-written query, exact | - |
| geometry | geometry shader expanding points into squares | GS lowering |
| tessellation | tessellated quad patch (GL 4.0) | tessellation kernels |
| shadow | depth texture with GL_COMPARE_REF_TO_TEXTURE (shadow maps), exact | - |
| clip_cull | gl_ClipDistance plus back-face culling, exact | 5: clip words |
| points | gl_PointSize from the shader, exact 4x4 squares | 7: points need psiz |
| lines | one-pixel horizontal and vertical lines | - |
| polygon_line | wireframe via glPolygonMode(GL_LINE): edges drawn, interior empty | 10: fill mode other than FILL |
| layered | layered rendering into a 2D array via gl_Layer from a geometry shader | 10: layers > 1; 5: layer word |
| depth_clamp | GL_DEPTH_CLAMP keeps geometry beyond the far plane | 10: depth clamp |
| queries_sync | occlusion (exactly 800 samples), any-samples, timer query, fence, query buffer object (GL 4.4) | precompiled query-copy kernel |
| copies | CopyTexSubImage, 2x NEAREST blit, PBO pack and unpack, CopyBufferSubData, ClearBufferSubData, CopyImageSubData | precompiled fill and copy kernels |
| persistent_mdi | persistent coherent mapped VBO + glMultiDrawArraysIndirect (GL 4.4) | - |
| tex_targets | cube map, 3D and 2D-array textures, exact | - |
| compressed | RGTC1 and DXT1 (S3TC) against CPU decoders | - |

Each scene line carries `status` (pass, fail, skip when the context lacks the version or extension, timeout,
crash), the reason, `checks` [ok, bad], GL errors, KHR_debug messages, a SHA-256 of the captured pixels and any
verified buffers, setup and render times, and scene values (for example `samples_passed`, `encoded`, `partial_4`).
The first line describes the context (renderer, version, limits, key extensions).

Measured on the GPU (Results): the varyings, stencil-export, fill-mode, depth-clamp, fill-kernel and
query-copy-kernel conditions fired on native GL; the varyings condition fired already at 64 components. The
other listed conditions did not fire for these shapes, and 8x MSAA is not offered at all.

## pace metrics

- Wayland mode (`--present wayland`): the client is a fullscreen xdg toplevel in the lab's private headless Weston;
  `eglSwapBuffers` with interval 1 (FIFO); every frame requests `wp_presentation` feedback.
  `dropped_periods` = refresh periods between consecutive presented frames beyond the first; `late_frames` = frames
  presented more than 1.5 periods after the previous one; `discarded` = frames the compositor never showed;
  `start_to_present_ms` = from the start of the frame's CPU work to its presentation timestamp.
- Offscreen mode (`--present none`): EGL surfaceless FBO; frame i starts at the i-th tick of a virtual vblank
  clock (`--hz`) or when the previous frame finished; a fence gives GPU completion. `late_frames` = frames whose
  start-to-completion exceeded one period; `dropped_periods` = whole periods a frame overran its slot by;
  `start_to_gpu_done_ms` = from start to fence signal.
- Both: `steady_dropped_periods` counts drops on frames that neither carry nor follow a hitch, so it isolates
  pacing problems from the hitch costs; `events` gives frames, frames that missed and the worst latency per hitch
  type (`worst_ms` is the worst start-to-present, or start-to-completion, latency of such a frame); `gpu_ms` comes
  from GL_TIME_ELAPSED queries; the first `--warmup` frames are not counted.
- Output check: the frame for t = 0 is rendered offscreen before the run and again after it (without the streamed
  texture, which upload hitches change). The two images must be identical (`same_before_after`), so any state a
  hitch corrupts shows up; a 16x16 test patch must be exactly magenta; `content_fraction` is the share of
  non-background pixels; `image_fnv64` identifies the image (reproducible on one driver; drivers round
  differently). Status `wrong-output` (exit 1) if the images differ, the patch is wrong or GL reported an error.

## Results

### CPU reference (system Zink on the verified lavapipe, 2 threads, no GPU device)

The installed Mesa has no software GL, so, as in `src/lab/apps.py`, the CPU path is the system Zink (Mesa 26.3,
d1c183b) on the parity lab's signed `vulkan-lavapipe-aurora` 27.0.0_devel 53d0ae50e04 (llvmpipe's gallivm; renderer
"zink Vulkan 1.4(llvmpipe (LLVM 23.1.7, 128 bits))"), inside bwrap with no render node.

- glmatrix: 37 of 37 scenes pass with the binary used in the 09:08 GPU slot (`bbe0b2e2`,
  `runs/glmatrix-soft-20261221-081806`) and with the final binary (`b7ce5a8e`, `runs/glmatrix-soft-20261221-091219`),
  5.7 s, one process per scene, renderer check true. The 36 scenes that capture pixels or buffers have the same
  SHA-256 in all five full CPU runs (`073939`, `074007`, `081410`, `081806`, `091219`). queries_sync checks values
  only and has no hash. `074007` ran all scenes in a single process. So the scenes are deterministic and do not
  leak state into each other. Three failures in the first full run were mistakes in the tests, fixed before these
  runs: transform feedback needs a complete framebuffer even with rasterizer discard; the
  vertical test line crosses the horizontal one; the wireframe's shared diagonal runs from (55,8) to (8,55).
- glmatrix negative control (`--corrupt`, `runs/glmatrix-soft-20261221-081812`, and with the final binary
  `runs/glmatrix-soft-20261221-091226`, same result): one byte of the centre pixel of
  every captured image is flipped after read-back. 30 scenes fail, each failing check reporting exactly that one
  pixel, so the comparisons see a single wrong value. 7 pass: five verify buffers or raw values rather than the
  captured image (rt_formats compares the raw floats, ubo_std140, compute_ssbo, xfb, queries_sync), and two image
  scenes do not examine the centre pixel: `lines` checks only the line pixels and their neighbours, `polygon_line`
  only the edges and the interior away from the diagonal. A stray pixel elsewhere in those two images would not be
  caught (coverage gap, see Limits). This control also found a reporting flaw, fixed from `bbe0b2e2` on: after a
  scene's first failed check its later draws were skipped, so later checks compared stale pixels; now every draw
  still runs once after a failure, and each check reports its own result.
- pace, CPU path (`runs/pace-cpu-table-0820.txt`, final binary sha256 `63c51579...`; 160 measured frames after 20
  warm-up frames, hitches every 30 frames: 2 shader compiles, 1 upload, 1 read-back, 1 re-allocation):

| Run | Mode, period | Load | Late | Dropped periods | Steady drops | Hitches that missed | Start interval p50/p99 ms | Latency p50/p99 ms | GPU p50 ms |
|---|---|---|---|---|---|---|---|---|---|
| `pace-soft-wayland-20261221-081637` | Weston, 16.7 ms | 64 boxes, 1 tap | 4 | 22 | 0 | compile 2/2, alloc 1/1, read-back 1/1 | 16.68 / 89.96 | 29.83 / 106.66 | 6.11 |
| `pace-soft-none-20261221-081641` | offscreen, 16.7 ms | 64 boxes, 1 tap | 3 | 12 | 0 | compile 2/2, alloc 1/1 | 16.67 / 62.44 | 5.54 / 62.44 | 5.36 |
| `pace-soft-none-20261221-081427` | offscreen, 16.7 ms | 1024 boxes, 9 taps | 19 | 30 | 16 | compile 2/2, alloc 1/1 | 15.87 / 55.23 | 15.87 / 55.23 | 15.69 |
| `pace-soft-wayland-20261221-081454` | Weston, 16.7 ms | 1024 boxes, 9 taps | 159 | 170 | 149 | all 5 | 27.26 / 85.99 | 43.94 / 102.68 | 14.76 |
| `pace-soft-none-20261221-081431` | offscreen, 1 ms (overload control) | 1024 boxes, 9 taps, no hitches | 160 | 2421 | 2421 | - | 15.14 / 16.79 | 15.14 / 16.79 | 15.00 |

  All five runs: output check passed (test patch exact, reference frame identical before and after the run,
  no GL error). What this shows about the measurement: with light load both modes report 0 steady drops and charge
  every missed period to a hitch (worst latency of a hitch frame on lavapipe: shader compile 87-130 ms, 16 MiB
  re-allocation 55-92 ms, synchronous read-back 108-168 ms under Weston but at most 16 ms offscreen, where it
  missed nothing); the overload control (1 ms period, 15 ms frames) reports every frame dropped, about 15 periods
  each, as it must; a frame that needs 15.7 ms of a 16.7 ms period misses its period on 16 of the 155 frames
  without a hitch offscreen, and on 154 of 155 under Weston, whose pixman composition and the copy into the
  shared-memory buffer compete for the same two CPU threads. On the CPU path the drops measure lavapipe's
  speed, not a driver defect; they validate the counters. The Wayland latency figures use the compositor's
  presentation clock (`CLOCK_MONOTONIC_RAW` here, clock id 4) for both ends; an earlier build mixed clocks and was
  rebuilt before these runs.
- pace pilot (`runs/pace-softpilot-20261221-074516`, superseded): review after it found two bugs its check could
  not see: the re-allocation hitch re-pointed the box VAO's positions at the scratch buffer (later frames drew
  garbage), and in offscreen mode the post pass wrote into the texture it sampled. Both are fixed (own VAO for the
  hitch draw, separate output target), and the before/after comparison of the reference frame was added so the
  first kind of bug fails the run.

### GPU (installed native GL and Zink on the installed Vulkan driver)

Slot 09:08-09:18 EST granted by the coordinator (msg_81bcb4d788e6). Plan `src/glmatrix/slot.sh`, in this order:
pace Wayland on Zink and on native GL, pace offscreen on Zink and on native GL, glmatrix on Zink, glmatrix on
native GL (the plain workload first and the probe with the unusual paths last, so a safety stop late in the plan
keeps the earlier evidence). GPU pace: 1280x720, 120 Hz, 4096 boxes, 9 taps, 600 frames of which the first 30
are warm-up (570 measured), a hitch every 60 frames. In Wayland mode Weston composites with its GL renderer on the default (native)
driver in both runs; only the client's driver changes. Every step goes through `src/lab/guarded.py`:
- outside `notes/quiet.json` windows (only 09:08-09:18 was open, with a 45 s margin before 09:18);
- on AC, chip below 60 C and no foreign GPU client before starting;
- the shared GPU lock held for the trial;
- the trial stopped at 75 C, on battery, at its 60 s timeout or at the first new GPU kernel line, and such a
  safety stop (exit 5) stops the whole plan.

No step starts within 50 s of 09:17:30.

Run conditions (`runs/slot-0908.log`): all six steps ran from 09:08:05 to 09:08:39 and the lock was released at
the end; on AC; chip 50.3-54.7 C at each start, at most 55.4 C; no lock wait; foreign GPU use 0-2.3 ms/s
(the desktop compositor and the IDE); no new GPU kernel line; renderer check true in every run; the client mapped
`/usr/lib/libgallium-26.3.0-devel.so` (both) and `/usr/lib/libvulkan_asahi.so` (Zink). Binaries: pace `63c51579`,
glmatrix `bbe0b2e2` (09:08 runs) and `b7ce5a8e` (retest, the `copies` fix below; identical otherwise).

#### Coverage (corrected): which GL paths give correct pixels

| Scene | llvmpipe (CPU) | Zink on M5 | native GL on M5 | Native detail (from the run's own output) |
|---|---|---|---|---|
| clear_scissor, tri_smooth, indexed_restart, instanced, tex_sample, srgb, rt_formats, blend, stencil, ubo_std140, compute_ssbo, xfb, shadow, lines, persistent_mdi, tex_targets, compressed | pass | pass | pass | no driver message |
| varyings_8 (32 components) | pass | pass | pass | |
| varyings_16 (64 components) | pass | pass | **fail** | draw refused: "varyings outside the colour shape"; the driver advertises 96 output components |
| varyings_24 (96 components) | pass | pass | **fail** | same refusal |
| interp_mix (smooth, flat, noperspective, centroid; both provoking vertices) | pass | pass | pass | gate not triggered by this mix |
| tex_mipmap (glGenerateMipmap, textureLod) | pass | pass | pass | no precompiled-kernel drop for RGBA8 2D |
| mrt (RGBA8, RGBA16F, R32UI, RG32F) | pass | pass | pass | |
| dual_source | pass | pass | pass | 1 dual-source draw buffer on both M5 paths, 2 on lavapipe |
| depth (D16, D24, D24S8, D32F, D32FS8) | pass | pass | pass | depth 0.4 read back exactly from every format |
| stencil_export | pass | pass | **fail** | draw refused: "fragment writes stencil"; ARB_shader_stencil_export is advertised |
| msaa | pass (2x runs as 4x) | pass (2x, 4x, 8x) | pass (2x, 4x only) | GL_MAX_SAMPLES 4: 8x is not offered, so it is not tested on native |
| compute_image (imageStore) | pass | pass | pass | |
| geometry, tessellation, layered (gl_Layer from a geometry shader) | pass | pass | pass | gates not triggered by these shapes |
| clip_cull (gl_ClipDistance), points (gl_PointSize) | pass | pass | pass | |
| polygon_line (glPolygonMode GL_LINE) | pass | pass | **fail** | draw refused: "polygon fill mode" |
| depth_clamp | pass | pass | **fail** | draw refused: "depth clamp" |
| queries_sync | pass | pass | **fail** | query buffer object result 0, expected 800: the query-copy batch was dropped ("precompiled compute program has no proven native descriptor encoding"); occlusion count 800, any-samples, timer and fence correct |
| copies | pass | pass | **fail** (corrected) | glClearBufferSubData left 128 of 256 words unchanged, same dropped-batch message; CopyTexSubImage, scaled blit, PBO pack and unpack, CopyBufferSubData and CopyImageSubData correct. The 09:08 binary reported this scene as pass: see below |
| **Total** | **37 / 37** | **37 / 37** | **30 / 37** | 31 as recorded by the 09:08 binary |

How the native failures look to an application: no GL error and no KHR_debug message, in the slot run and the
retest (the callback was on; the context is not a debug context); only `MESA: error` lines on stderr. Each
refused scene had a single draw in its render pass, and the driver dropped the whole render ("dropping a render whose 1 draws were all outside the native
profile") and its batch ("nothing was submitted"), so the clear was lost too and the target kept its previous
contents (0,0,0,0). The dropped buffer clear and query copy leave buffers silently unwritten. Renders that mix
refused and accepted draws were not tested. Zink on the same GPU and the same Mesa build passes all 37 scenes;
its image hashes equal native GL's in 29 of the 30 scenes that pass on native (not msaa, where native has no 8x
block) and in `copies` (the wrong buffer clear is not part of its image).

Corrected test bug: before the fix, the `copies` scene added failed buffer value checks (PBO pack,
CopyBufferSubData, ClearBufferSubData) to a local count that never marked the scene failed. The recorded native
values show the failure (`clear_buffer_bad_words: 128`); the fixed scene fails on them. It was rebuilt and
re-validated on the CPU path at 09:12 (coordinator approval: 37 of 37, hashes unchanged, corrupt control
unchanged). No other scene has this pattern: every other value check calls the failure path.

Retest of the corrected scene (coordinator msg_68373c6fc711, `runs/retest-0916.log`, 09:16:12-09:16:16, glmatrix
`b7ce5a8e`, `src/glmatrix/retest.py`): on Zink (`runs/glmatrix-retest-syszink-20261221-091613`) copies (now 5
checks) and queries_sync pass; on native GL (`runs/glmatrix-retest-sysnative-20261221-091615`) copies fails with
"glClearBufferSubData: 128 of 256 words wrong" and queries_sync fails again with the query buffer object at 0, each
with the same two driver messages as at 09:08. Chip 49.0 and 49.2 C at the starts, no new kernel message of any
kind (the whole `journalctl -k` compared, not only GPU lines), lock taken without waiting and released. Both
scenes therefore ran twice on each M5 path with the same values. The five-column matrix with per-scene driver
messages is `runs/glmatrix-report-final.md`. Wall time for all 37 scenes, one process each: llvmpipe 5.7 s, Zink
1.8 s, native 1.3 s.

#### Frame pacing on the GPU (pace, 1280x720 at 120 Hz, 4096 boxes, 9 taps, 570 measured frames, 9 hitches)

| Run | Late | Dropped periods | Frames > 1.1 periods apart | Steady drops | Hitches that missed | Present interval p50 / p99 / max ms | Start interval p50 / p99 / max ms | Latency p50 / p99 / max ms | GPU p50 / p99 ms |
|---|---|---|---|---|---|---|---|---|---|
| Zink, Weston (`pace-syszink-wayland-20261221-090805`) | 2 | 3 | 3 (alloc 14.6 ms, compile 21.6 ms, alloc 10.0 ms) | 0 | compile 1/3, alloc 1/2 | 8.33 / 8.33 / 21.55 | 8.33 / 10.43 / 27.71 | 22.81 / 22.90 / 36.05 | 0.14 / 0.91 |
| native, Weston (`pace-sysnative-wayland-20261221-090812`) | 0 | 0 | 0 | 0 | none | 8.33 / 8.33 / 8.33 | 8.33 / 8.67 / 10.82 | 23.52 / 23.57 / 23.58 | 0.16 / 0.94 |
| Zink, offscreen (`pace-syszink-none-20261221-090819`) | 4 | 5 | n/a | 0 | compile 2/3, alloc 2/2 | n/a | 8.33 / 8.36 / 18.39 | 0.90 / 2.48 / 18.39 | 0.14 / 0.20 |
| native, offscreen (`pace-sysnative-none-20261221-090826`) | 2 | 3 | n/a | 0 | compile 1/3, alloc 1/2 | n/a | 8.33 / 8.37 / 20.09 | 0.73 / 2.44 / 20.05 | 0.15 / 0.19 |

Present interval: between consecutive presentation timestamps (Weston), recounted from `frames.csv`. Start
interval: between the starts of consecutive frames' CPU work (pace's `frame_interval_ms`). Latency: start of the
frame's CPU work to presentation (Weston) or to GPU completion (offscreen). All four runs:
output check passed, and the reference frame is pixel-identical on both drivers (`image_fnv64` 9876e651dee9ae6a,
content 47.8%). Worst latency of a hitch frame offscreen (Zink / native): shader compile 15.4 / 20.0 ms, 16 MiB
buffer re-allocation 18.4 / 13.1 ms, 4 MiB upload 2.1 / 2.4 ms, synchronous read-back 2.5 / 3.0 ms; the upload and
read-back never cost a period on the GPU.

What it means: on both GPU paths this frame never drops outside hitches, and presentation is regular (Weston
present interval p99 8.33 ms on both). The drops come only from first-use shader compilation and buffer
re-allocation, which cost 1-2 periods at 120 Hz offscreen; under Weston native GL absorbed them in this run (all
569 presentation intervals were 8.33 ms, although the frame starts were up to 10.8 ms apart: the client works
about 2.8 periods ahead of presentation), Zink did not (presentation gaps of 10.0, 14.6 and 21.6 ms).
Correction to the drop count: Weston's headless backend shows a late frame when it arrives instead of on a fixed
vblank grid, so the "dropped periods" rule (interval
rounded to whole periods) can miss a frame that a real 120 Hz display would delay by a whole period. The column
"frames > 1.1 periods apart", recounted from `frames.csv`, is the stricter count; here it equals the late and
dropped counts. The frame is light for this GPU (0.14-0.16 ms of GPU time per 8.33 ms period), so these runs
measure presentation and hitch handling, not a GPU-bound frame.

## Limits and lack of coverage

- Two image scenes check only part of the image: `lines` checks the line pixels and their neighbours, and
  `polygon_line` checks the edges and the interior away from the shared diagonal; a stray pixel elsewhere passes
  (found by the `--corrupt` control). Scenes that verify buffers (ubo_std140, compute_ssbo, xfb, queries_sync,
  rt_formats raw floats) are not exercised by that control, which only corrupts captured images.
- GPU runs are single runs per configuration (the slot was 10 minutes); run-to-run variance on the GPU is not
  measured, except copies and queries_sync, which ran twice on each M5 path with identical results. Each hitch
  type occurs 2-3 times per pace run, so the hitch costs are small samples.
- Native GL: only the shapes in the table were tested. A pass for geometry, tessellation, layered rendering,
  points or clip distances means these shapes render correctly, not that every use of the feature does; renders
  that mix refused and accepted draws, 8x MSAA (not offered, GL_MAX_SAMPLES 4) and the exact varying-count
  boundary between 32 and 64 components were not tested.
- Timer queries: glmatrix checks GL_TIME_ELAPSED only for a non-zero result. For the same two small draws with
  nested occlusion queries, Zink reported 17.0 and 17.4 ms and native 34.8 us (exactly 34,833 ns in both native
  runs), so timer values are not comparable across these drivers when queries split the work. pace's per-frame
  timer agrees between the drivers (0.14 and 0.16 ms) and is bounded by the offscreen fence latency (0.73-0.90 ms).
- GPU pacing: one frame size (1280x720), one rate (120 Hz) on Weston's headless backend, no real display,
  scan-out, VRR or the user's compositor; Weston composites on native GL in both runs; the frame uses about 2% of
  the period on this GPU, so GPU-bound pacing is not covered.
- Synthetic scenes, not applications: a pass means the shape works in isolation, not that an application using it
  renders correctly; combinations of shapes (for example MRT + MSAA + stencil export in one draw) are not covered.
- Desktop GL core profile 3.3-4.6 through EGL surfaceless only. Not covered: OpenGL ES contexts, GLX and X11,
  compatibility-profile features (fixed function, wide lines, quads), multiple or shared contexts, threaded GL,
  context loss and robustness, sparse and bindless textures, ETC2/ASTC/BPTC formats, anisotropic filtering quality,
  sample shading and alpha-to-coverage, conditional rendering, multi-viewport, 16x MSAA, large or many textures,
  shader cache behaviour, and performance under memory pressure.
- Tolerances: interpolation and filtering checks allow 1-3 levels of 255, so a driver can differ slightly and pass;
  exact checks are used wherever the spec fixes the result.
- Cross-driver image hashes need not match for interpolated or filtered content (they matched in 26 scenes
  between llvmpipe and Zink on the M5, 21 between llvmpipe and native, 30 between Zink and native); status and the
  checked values are the comparison, the hashes show run-to-run determinism on one driver.
- pace measures one synthetic frame at fixed sizes; Weston's headless backend presents on a timer, not a real
  display, so latency excludes scan-out, and the compositor's own GL composition is included only on the GPU path.
  Offscreen mode models FIFO pacing with a virtual clock and fences.
- The CPU path validates the tests themselves (expected values, determinism), not the M5 drivers.
- Conformance suites were not run: piglit and VK-GL-CTS are not installed here and building them needs network
  downloads and long builds outside this window. glmatrix is a targeted probe, not a conformance test.

## Files and hashes (sha256, end of task)

| File | sha256 |
|---|---|
| `bin/glmatrix` (09:12 rebuild, used for the retest; the 09:08 runs used `bbe0b2e2...` from the source before the `copies` fix) | `b7ce5a8e363ad904b6a34161c58f12bf9eba330cc4a13c2a17f2ccad64c9c206` |
| `bin/pace/pace` (all pace runs after 08:14:54) | `63c51579766c827583b32a9088dd5152d2a8c3e51f23f2d9d98c3629b557ef63` |
| `src/glmatrix/glmatrix.c` | `fb1f56f7bb1342137c10b7922dae5a5f282b48aeb2e6ea6e529bb17570a5f0ea` |
| `src/pace/pace.c` | `e5eb333d27d08fe5eebbbc1043b7ca352170dea96256af7fdf38930f68c6aa4f` |
| `src/glmatrix/run.py`, `report.py`, `retest.py`, `slot.sh`, `cpucheck.sh`, `build.sh` | `b8dd8294...`, `9e800ad4...`, `c822b09f...`, `6cc5119e...`, `1b89af20...`, `75eb374a...` |
| `src/pace/run.py`, `build.sh`; `src/lab/guarded.py` | `1734909f...`, `b64f847c...`; `88ead1b9...` |

Evidence: `runs/glmatrix-report-final.md` (scene matrix, five runs), `runs/pace-cpu-table-0820.txt`,
`runs/pace-gpu-table-0908.txt`, `runs/slot-0908.log`, `runs/retest-0916.log`, `runs/cpucheck-20261221-0814.log`, and
each run directory (`command.json`, `client.env`, `stdout.txt`, `stderr.txt`, `result.json`, images or
`frames.csv`). Source backups: `runs/glmatrix.c.interrupted-0134.bak` (inherited), `runs/glmatrix.c.slot-0908.bak`
(before the `copies` fix).

## Reproduce

```
src/glmatrix/build.sh && src/pace/build.sh
src/glmatrix/cpucheck.sh                             # CPU-path validation of both tools (inside a CPU window)
src/glmatrix/slot.sh 09:08:05 09:17:30               # the GPU slot plan (needs a granted slot)
src/glmatrix/retest.py 09:16:12 09:16:38             # copies + queries_sync on Zink and native, short slot guards
python3 -I -B src/glmatrix/report.py RUN_DIR...      # Markdown scene matrix with per-scene driver messages
#   e.g. report.py runs/glmatrix-soft-20261221-091219 runs/glmatrix-syszink-20261221-090833 runs/glmatrix-sysnative-20261221-090837
python3 -I -B src/glmatrix/run.py soft [SCENES] [--no-isolate|--corrupt]   # CPU path, no GPU
python3 -I -B src/glmatrix/run.py gpu sys native     # needs a GPU slot (shared lock)
python3 -I -B src/glmatrix/run.py gpu sys zink
python3 -I -B src/glmatrix/run.py table runs/glmatrix-*
python3 -I -B src/pace/run.py soft wayland|none      # CPU path
python3 -I -B src/pace/run.py gpu sys native|zink wayland|none
python3 -I -B src/pace/run.py table runs/pace-*
bin/glmatrix --list
```

## Boundaries

- Offline bwrap sandbox with a private home; only `/dev/dri/renderD128` on GPU runs and no device on CPU runs; no
  network, no applications, no user files, no live session; nothing installed; only installed drivers on the GPU.
- CPU runs only in 07:25-07:47 and 08:14-08:23, plus one coordinator-approved rebuild and re-check at
  09:12:18-09:12:31 (window 09:11:20-09:13:10); one job at nice 10-15, lavapipe limited to 2 threads.
- GPU only in the granted 09:08-09:18 slot (used 09:08:05-09:08:39) and the 09:16:12-09:17:25 retest allowance
  (`src/glmatrix/retest.py`: lock taken without waiting, AC and below 60 C at each start, stop above 70 C or on
  any new kernel message, not only GPU lines); `notes/quiet.json` blocks every other time.
- Each glmatrix scene has a 20 s alarm in the child and a parent kill at 35 s; pace has an alarm of 30 s + frames/10;
  every slot trial runs through `src/lab/guarded.py` (start on AC below 60 C with no foreign GPU client, stop at
  75 C, on battery, at a 60 s timeout or at the first new GPU kernel line); the retest through
  `src/glmatrix/retest.py` (lock without waiting, start below 60 C, stop above 70 C or on any new kernel message,
  8 s scene alarm, 15 s trial timeout, outer kill at 09:17:20).

## References

- Native M5 GL refusal conditions: `notes/upstream-research.md` (earlier lab's reading of aurora-silicon/mesa
  d1c183b and 6ef90e9, MIT).
- OpenGL 4.6 Core Profile specification (Khronos): sRGB conversion (8.24, 17.3.7), primitive restart (10.3.6),
  std140 layout (7.6.2.2), dual-source blending (17.3.6), queries and query buffer objects (4.2, 6.1).
- Khronos extension specifications used for expected values: EXT_texture_compression_s3tc (DXT1 decode, 1-bit
  alpha rule) and ARB_texture_compression_rgtc (RGTC1 decode) for the CPU decoders in `compressed`;
  ARB_shader_stencil_export; ARB_blend_func_extended (dual-source); ARB_query_buffer_object; ARB_buffer_storage and
  ARB_multi_draw_indirect (`persistent_mdi`); KHR_debug for the per-scene driver messages; EGL_MESA_platform_surfaceless
  and EGL_KHR_no_config_context for the context.
- `wp_presentation` (wayland-protocols 1.49 `stable/presentation-time`) and `xdg_shell` (`stable/xdg-shell`), code
  generated with wayland-scanner 1.26.0 at build time.
- Weston 15 headless backend (parity lab build, `src/lab/inner.sh`); lavapipe from the signed
  `vulkan-lavapipe-aurora` package verified by the parity lab.
