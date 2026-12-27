# Aurora Mesa on M5 Max (J716c, G17C): upstream research

**Date:** 2026-12-21. **Method:** read-only source research on the clone at `summit/graphics/dist/mesa`, which is detached at 6ef90e98042 with a clean tree. Every `file:line` was read with `git show REV:path` at the revision named, and paths are relative to the clone. "Code:" marks what the source says; "Inference:" marks my judgement.

**Disclosure:** early in the session I wrote one scratch file, `/tmp/agx_state_6ef.c` (output of `git show`), which broke the one-file rule. I deleted it immediately. Nothing else outside this report was written, and the clone, packages and configs were not touched.

| Label | Commit | Date | Role |
|---|---|---|---|
| d1c | d1c183b2c39 | 2026-12-02 02:56 UTC | Installed `mesa-aurora`/`vulkan-aurora` 1:26.3.0_devel |
| 53d | 53d0ae50e04 | 2026-12-13 | Dec 14 build, selected by `~/.local/bin/eyelinux-vulkan` |
| e3d | e3d005e4749 | 2026-12-15 03:38 UTC | Dec 16 build |
| 6ef | 6ef90e98042 | 2026-12-20 20:13 UTC | Candidate; shipped in alarm-aurora testing-20261221.1-.5 as 27.0.0_devel |
| wip | 5515f32e45b | 2026-12-21 05:14 UTC | `origin/aurora-wip` |

**History** is linear: d1c..53d has 7798 commits, 53d..e3d 799, e3d..6ef 878 (358 first-parent), 6ef..wip 120 (103 first-parent). c363b96763e (53d..e3d) renamed `src/asahi` to `src/aurora` and `src/gallium/drivers/asahi` to `.../aurora`.

**Chip** (6ef `src/aurora/lib/agx_chip.h`): the G17C row (427) is `AGX3C, HAL300, Gen10, AGX_RECORDS_M5, AGX_QUIRKS_M5 | AGX_QUIRK_M5_LAYER_OPERAND | AGX_QUIRK_COMPUTE_KICK_PREEMPT`. `agx_chip_g17_m5()` (922-928) is `encoding == AGX3C && cs_generation == HAL300`, which covers G17G, G17S, G17C and G17D. Only G17D has `AGX_QUIRK_GL_THROUGH_ZINK`, so GL on G17C uses the native Gallium encoder.

## Decision summary

1. **GL (Blender EEVEE).** Code: no refusal class in the d1c log is lifted at 6ef. The draw-shape gate is byte-identical from d1c to e3d, and 6ef only narrows the later varying-count check (4d2f6b20db1, for Alacritty). Precompiled compute gains only AVD decode kernels, and the PBE gate widens only for Gen10 compressed layered/Interchange. Inference: EEVEE on native GL will still render blank.
2. **Vulkan (Blender).** Code: the M5 PPP gate and its depth/stencil-format terms are identical at all five revisions. A `VK_FORMAT_D24_UNORM_S8_UINT` (129) attachment is refused everywhere, wip included. The command buffer gets `VK_ERROR_FEATURE_NOT_PRESENT`, the draw is skipped, and submitting the buffer marks the device lost. The driver never aborts here and never advertises D24S8.
3. **Compile CPU time.** e3d..6ef contains the big compile-speed work (#2949, #2951, #2913, Tier 0/1 #2950, #3171) and the on-disk FS2CS and passthrough-GS caches (#3146, #3147, #3181). The cold-cache crash introduced by b3d13bf79f5 is fixed inside 6ef (2f029b1c226). #3125 `perf/agx-compile-speed` and #3209 (compiler-ABI cache key) are wip-only.
4. **Risks at 6ef.** #2905 tiled-upload batching has an open G17P corruption issue (#3286), and its env workaround is gone. The M5 Max Cyberpunk ray-tracing fault fix (#3356) is wip-only. 46 env toggles were removed between e3d and 6ef.
5. **Kernel.** Code: the UAPI additions are feature-bit gated with fallbacks. Inference: the running `aurora.ko` takes the `asahi_drm.h` path under both d1c and 6ef, and I found no hard incompatibility with 7.3.0-1-58-ARCH. d1c cannot open an `aurora-agx` (UAPI 3.1) kernel.
6. **Env.** No variable bypasses the M5 guards on hardware. Several flags weaken barriers, robustness or validation (Q6). `AGX_`/`AURORA_`/`BRL_`/`HK_`/`ASAHI_` variables feed the Borealis shader-cache key.

## Q1. GL (Gallium) M5 admission: d1c vs 6ef

**Dispatch:** 6ef `src/gallium/drivers/aurora/agx_state.c:17393-17399` sends `agx_chip_hal300_path` + `agx_chip_g17_m5` chips to `agx_encode_native_g17g_state()` (15527; d1c 13825). A NULL return increments `batch->draws_refused`. Code: the function is byte-identical at d1c, 53d and e3d (546 lines), and 6ef equals wip (547 lines). The only difference between the two groups is 4d2f6b20db1.

**Refusal mechanisms** (6ef lines; d1c in brackets):
- **Draw refused.** When every draw in a render is refused, `agx_batch.c:2547-2550` logs "dropping a render whose %u draws were all outside the native profile on %s; the batch's compute work still runs" [1826].
- **Batch dropped.** `agx_native_descriptor_reject_batch()` (950-958) sets `native_rejected`, and `agx_batch.c:2525-2528` logs "dropping work: batch %u used state with no proven native encoding on %s; nothing was submitted".
- **Process abort** [835-884]. `agx_native_descriptor_rejected()` (910-915) has the comment "Never submit a zero or partially initialized native descriptor." and then calls `abort()`. `agx_rejected_unless_oom` (924) aborts unless the allocation failed. `agx_native_descriptor_unsupported` (935-940) is `UNREACHABLE`.
- **Call sites.** All 110 rejection sites are identical between d1c and 6ef (normalized diff rc=0). Direct abort: samplers (including custom-border) and "shader descriptor geometry". Abort unless OOM: mixed MRT (13538-13750), background/end-of-tile programs (14341-14643), "null sampler", and "native spilled-RT table".

| Rule (6ef; d1c lines) | d1c | 6ef |
|---|---|---|
| Draw-shape gate "G17G Gallium draw exceeds the native triangle profile: %s" (15735-15808; 14033-14106) | 23 `M5_DRAW_OUTSIDE` conditions (below) | Identical |
| "varying counts %#x (16-bit %#x) do not fit the %s colour binding over %u components" (15901; 14185) | Refused when the counts miss the single-mode shift | 4d2f6b20db1 promotes these to general varyings (Alacritty 0.17, `counts_32 = 0x802`) |
| "could not build the native %s program" (15921; 14205) | Refused | Unchanged |
| Precompiled libagx compute on M5 (13084-13095; 11670-11679) | Only `agx_m5_precomp_admitted` (12724; 11319) under `agx_m5_gpu_tess`: TESS_* and PREFIX_SUM_TESS, plus GS_SETUP_INDIRECT/PREFIX_SUM_GEOM when `in_tess`. Everything else → `reject_batch("precompiled compute program")` | Adds `agx_m5_precomp_video_decode` (12710: AX03/AX12 DECODE_Y/UV). Everything else is still batch-dropped |
| Gallium PBE gate (`agx_native_descriptor.c:114-260`; d1c ~418) | Gen10 compressed layered and compressed Interchange refused | Admitted: 2D arrays, single-level 3D, and Interchange via `(!gen9 && !gen10)` (see 7356b9ff4a8) |
| Vertex preamble | `.no_preamble = agx_chip_agx3_path(dev->chip)` (3087) | Same (3298) |

d1c also had a G17G-only empty-compute check (`agx_batch.c:1846`) that 6ef removed. It never applied to G17C.

**Draw-shape conditions** (6ef 15741-15804, unchanged since d1c). A draw is refused when any of these holds:
1. `!vs` or `!fs`.
2. `!no_varyings && !color_varying && !position_only` → "varyings outside the colour shape". The colour shape (15577-15623) requires all of the following: 1-64 VS user components with a UVS of exactly `4 + user_size + psiz + clip_dist_words`; every FS binding interpolated like the reference binding (flat beside one interpolated mode is allowed, as is perspective beside noperspective); POS bindings only at index 0/1, reading Z/W; `coefficient_count == cf->nr_cf`; and for perspective varyings at least 2 bindings with POS first, otherwise at most 16 bindings.
3. `ctx->fs->epilog_key.write_s` → "fragment writes stencil". The comment at 15728-15731 says such a write "moves fields with no witness, and encoding it as though it did not would be silently wrong rendering rather than a refusal."
4. A vertex preamble (`has_preamble || nr_preamble_gprs || preamble_scratch_size`).
5. A UVS layout other than: position 0, varyings 4, psiz `4+user_size`, no layer/viewport word, and clip equal to layer/viewport. `(osel & ~0xffff) != (psiz ? 0x40000 : 0)` gives "UVS output selector", and the clip-plane bits must equal `clip_dist_words`.
6. `nonzero_viewport`, or a fragment pass other than OPAQUE, TRANSLUCENT, PUNCH_THROUGH or TRANSLUCENT_PUNCH_THROUGH.
7. A primitive other than triangles, lines or points, or points without psiz.
8. `!color_attachment_ok`, where the check is `nr_cbufs == 0 || g17g_mrt_resident || (cbufs[0].texture && others_spilled)`.
9. `!depth_attachment_ok`, where the check is `zsbuf->texture ? (zs_units_idle || depth_format_ok) : !depth_enabled`. `depth_format_ok` accepts Z32F, Z16, Z32F_S8X24, or S8 without depth. Z24 is judged by its Z32F storage (15711-15721, which cites WebRender).
10. `layers > 1`; samples not 1, 2 or 4; a fill mode other than FILL; depth clamp; or depth clip disabled.

**The user's Blender EEVEE refusals (d1c), checked against 6ef:**

| d1c message | 6ef |
|---|---|
| "varyings outside the colour shape" | Unchanged (15744). 4d2f6b20db1 acts later (15901), so these draws never reach it |
| "fragment writes stencil" | Unchanged (15746) |
| "precompiled compute program" | Only AVD decode was added (13088-13095). EEVEE's kernel is unidentified, and fill, copy, query-copy and mipmap kernels are still dropped |
| "storage PBE" | Call sites 8658, 8738 and 8767 are unchanged. Only the Gen10 compressed layered and Interchange cases widened, and it is unknown whether EEVEE's PBE is one of them |
| "dropping work" / "dropping a render" | Same mechanism (`agx_batch.c:2525`, `2547`) |

**Apps named in 6ef GL code:** WebRender (15712 Z24; 5655), Alacritty (15539, 15621, 15879), glxgears (15896, 16904), conformance tests (15667, 15694), Hyprland (7388, colour-management uniform inlining), Qt Quick (7655, 22459), Minecraft/Sodium (10476, 19746) and Chromium (10487, G18G). Blender is not mentioned. The only commit that names an app is 4d2f6b20db1 (PR #2953, merge c87712b0c2d, Alacritty 0.17).

**Inference:** native GL at 6ef does not fix EEVEE. This fork's Zink stores Z24 in Z32F when D24S8 is missing (`zink_resource.c:4564`, `zink_screen.c:2201`). That sidesteps the Q2 depth-format refusal, but the other Borealis M5 rules still apply under Zink.

## Q2. Vulkan (Borealis/hk) M5 PPP "native profile"

**Location.** The check lives in `hk_flush_ppp_state` (6ef `src/aurora/vulkan/hk_cmd_draw.c:17387`), on the `agx_chip_g17_m5` branch. The deciding terms are identical at every revision (6ef 17662-17666; d1c `src/asahi/vulkan/hk_cmd_draw.c:12974-12978`):

```c
const bool depth_format = !render->depth_att.iview ||
   depth_plane_format == VK_FORMAT_D32_SFLOAT ||
   depth_plane_format == VK_FORMAT_D16_UNORM;
const bool stencil_format = !render->stencil_att.iview ||
   stencil_plane_format == VK_FORMAT_S8_UINT;
```

**Gate.** Planes are split only for D32S8 and D16S8 (`hk_image.h:325-329`, 384-387). The gate (6ef 17744-17771) refuses a draw on any of:
- `!hw_vs`, `!fs` or `!linked`;
- varyings that are not none, system, colour or general;
- an object other than triangle, line or point sprite;
- MRT failing `hk_m5_mrt_layout_supported`;
- `!depth_format || !stencil_format`;
- MSAA that is not 2/4/8 samples with a 32x32, 32x16 or 16x16 tile, within budget and with `plain_ms_zs`;
- a fragment pass beyond TRANSLUCENT_PUNCH_THROUGH;
- when not discarding, a depth bounds test or an unbounded viewport or depth range.

A fragment preamble with unknown staging then gets a silent `FEATURE_NOT_PRESENT` (17773-17775). The normalized md5 of the gate and of the format terms is identical at all five revisions.

| Rev | `!depth_format…` | Log + `set_error(FEATURE_NOT_PRESENT)` | Draw skipped (`has_error` → return) | Submit → `vk_queue_set_lost` |
|---|---|---|---|---|
| d1c | 13048 | 13108-13110 (inline) | 18410 | `hk_queue.c:9104` |
| 53d | 15124 | 15184-15186 | 22204 | 10691 |
| e3d | 16545 | 16605-16607 | 24193 | 15680 |
| 6ef | 17751 | 17382-17383 (`hk_m5_ppp_profile_error`, 17328) | 26846 | 16727 |
| wip | 17913 | 17544-17545 | 27089 | 16788 |

**What a refusal does.** Code, the same at every revision:
1. The "M5 PPP profile", "M5 PPP flags" and "M5 PPP color_valid" lines are printed unconditionally.
2. `mesa_loge("M5 draw exceeds the native color/depth PPP profile")`, then `vk_command_buffer_set_error(..., VK_ERROR_FEATURE_NOT_PRESENT)`.
3. The flush returns early (6ef 20820) and the draw is dropped (26846). `vkEndCommandBuffer` returns the error (`hk_cmd_buffer.c:2662`).
4. Submitting the buffer runs `vk_queue_set_lost(..., "submitted a command buffer recorded with %s", ...)` (`hk_queue.c:16725-16728`).

**No abort.** No `abort()` is reached. Other M5 refusals also use `set_error`:
- MRT and empty background/EOT (3149, 3231);
- "render target %u needs an unproven native PBE axis" (3553, FORMAT_NOT_SUPPORTED);
- scissor, viewport and depth bias (14902, 14924, 20778);
- mesh spill (11134, `VK_ERROR_UNKNOWN`).

`FEATURE_NOT_PRESENT` site counts in `hk_cmd_draw.c`/`hk_cmd_dispatch.c` are d1c 90/55, e3d 97/65, 6ef 94/65 and wip 94/66.

**Blender's log, decoded.**
- `depth_format=129` is `render->depth_att.vk_format`, which is VK_FORMAT_D24_UNORM_S8_UINT.
- `depth_valid=0` is the `depth_format` boolean.
- `color_valid` prints `color_varying`, which does not matter here because `varyings=0 cf=0/0/0`.
- `depth=1 stencil=1` and `hk_split_depth_stencil(129)` is false, so both planes stay 129 and both terms are false.
- `depth_test=0 write=0` does not help: unlike GL's `zs_units_idle`, Vulkan checks the attachment format even when the units are idle.

**Admitted at 6ef? No, and not at wip either.** The excerpt lacks the "M5 PPP flags" line, so other failing terms cannot be excluded.

**D24S8 is never advertised.** `hk_image.c:235-241` (6ef; d1c 218-224) returns no features for depth/stencil formats other than Z32_FLOAT, S8_UINT, Z32_FLOAT_S8X24_UINT and Z16_UNORM. D24S8 maps to Z24_UNORM_S8_UINT (`hk_image.h:248-261`).

**Inference:**
- Blender is creating an unadvertised format. I did not check Blender's source.
- The SIGSEGV most likely comes from Blender's handling of the failed `vkEndCommandBuffer` or of device loss, not a driver abort.
- The ways out are D32_SFLOAT_S8_UINT in Blender, or Zink.
- Sub-terms do change between revisions even though the gate does not. For example, `m5_cf_general_varyings_ok` (`hk_shader.c:30737-30759`) gained barycentric slots in e5aaf977b7f (#2846). Other draw shapes can therefore change outcome.

## Q3. Relevant commits

### e3d..6ef (each verified as an ancestor of 6ef and not of e3d)

- **Compile CPU:**
  - 7025937f3f9 (#2949): cdf125d2ac3 (pre-ILP AIR snapshot, gated trials) and 09571ebb16c (quadratic RA, liveness, pcopy and packing).
  - 219ba37e728 (#2951): b3d13bf79f5 (liveness, SSA repair, parallel copies, loop-spill abort).
  - 44e0907f252 (#2950): a2fed3557ab, Tier 0 `fast_compile` with background Tier 1, "Cut first-time AGX3 shader compilation latency by ~2.1x beyond Tier 1"; 985c3df1b9b bounds the queue.
  - d641b95e9a4 (#2913): 35ffcd778a9 and f83aff86857 (RealityKit `fsRealityPbr` pipeline "never returned").
  - f7a4aa3f193 (#3171): Tier 1 during Fossilize replay.
  - 076febca2b6: lazy link_ht, compressed NIR, O(1) binary cache.
  - 251becf724b: inline-blend compiles moved off the recording thread.
  - 24ec295f985 and ed6e8f8831a: Cyberpunk static spills (authored Nov 29, landed after e3d).
- **Caches:** bf49418f539 (#3146, passthrough GS on disk), 3f2153d75c4 (#3147, FS2CS on disk), 115cb65ee15 (#3181, keyed by effective features), f1eb0a8502d (#3007), f6348bd2577 (#3151).
- **CPU draw/submit:**
  - 48601e2bac9 (#2963).
  - e085bfadfba (#2962), including aa16ec73b3f: `hk_query_stamps_conflict()` was "~14%" of vkd3d_queue CPU.
  - d4ac1d7e61e; d812bdff2a2 (M5 index-buffer rebinds); 12c81a2be71 (M5 PPP); b1b6fca2815 (#2910); 8a2c1e6377b (#2994).
  - c7ec5ecd3ad: FS2CS, with `HK_FS2CS` on by default.
  - c0d0b8b6807 (#2905): tiled-upload batching, the #3286 regression.
- **Zink, loader, WSI:** cd3f4102027 / 967d2f988f0 (#2981, NV12 Interchange modifier), 6c9a11324ae (#3083, loader keeps the display fd), 8225fae9725 (#3207, Wayland modifiers and HDR fallback).
- **G17C/M5 correctness, hangs, faults:**
  - 6717053d5b5: AGX3C texture coordinates.
  - 735931c999b: no shared-edge MSAA merging on M5.
  - bfb631dd872: HAL300 provoking-last, fan and point barycentrics.
  - 13ee08f2858: ts_alias flush and the M5 "survivable GPU recovery victim" WAIT_BIT escape.
  - 92423d735d8: host_qcopy and ts_alias_pack on M5.
  - 45a7478e0dd (#2899): MSAA stencil layout.
  - a56fcadcadd (#2954) / 93a41237e24: layered attachmentless rendering.
  - 86cfbefcf66 (#3108) and de251c5bc84 (#3106): mesh.
  - f063e94a269: barycentrics.
  - af80ae161d4 (#3198): 2- and 4-sample sparse residency.
  - 1bf3174e2f5 (#3224): capability axes.
  - 7356b9ff4a8: Gen10 Interchange.
- **Crash fixes:**
  - 2f029b1c226 (#3087) keeps the driver mapped after `dlclose`. Its message says "Seen on J815 (M5) with Godot 4.7.2: a run with a cold shader cache crashed" and "Fixes: b3d13bf79".
  - 98e37e6a458 (#3285): Subnautica DXVK GPL NULL dereference (#3282).
- **Other Vulkan and GL:** 090107c07b0, 6339ab2c6bf, 7f7c0a7ba47, 94c9c33b98c (conservative raster), 1b889e90016, 6b2f54064f5 (#3008). GL: 4d2f6b20db1 and 7356b9ff4a8.
- **Reverts and toggles:** the only revert is 0437c7d9d7a (#3159, containing 70fdd737165), which reverts #3115 (0ef4a0dfca8, remat branch cones) "after shader regressions". 4d7636c6e01 (#3203) removes 13 toggles, including `HK_NO_TILED_UPLOAD_BATCH`.

### 6ef..wip (not in 6ef)

- **Compile:** 61e53afed60 (#3125 `perf/agx-compile-speed`), c46e54a64ca (#3128), fa6eca0e685 (#3343, Tier 1 from serialized NIR), af8b9ba1fa8 (#3127, parallel RT kernels), f43f6dd14ad (#3313, bounded scratch, no quadratic FP64 rewrites).
- **Caches and CPU:** 345999a46fd (#3209: compiler-ABI key, 4 GiB default, FOZ short-write fix), 18458b9c7df (#3274), 3f08e521d2d (#3255), 4cdb2b20823 (#3249, indirect VDM up to 131k draws).
- **M5 Max fault:** 59875a98d8e (#3356) / 971c0ca5d25: "On M5 Max, Cyberpunk 2077 with ray tracing then faults at the first address past the BO."
- **Apps:** 5e03e1986c2 (#3268, Cyberpunk on AGX3C) and b9682e574bd / 64fbb3a52be (#3338, DOOM: The Dark Ages).
- **Correctness:** 54d90eb6282 (#3247, M5 sparse BDA), 0893c965c17 (#3311, drain tiled uploads before decompression), a29cfe2cfed (#3250), e5f57251ffa (#3348), 1010fc7a027 (#3312), d268fa6b452 (#3337), 95f5817a67a (#3062), c4c4ae6f10e (#3327).
- **Behaviour change:** dd0df0352ed (#3276) makes vendorID 0x106b the default. Its message says "MESA_VK_DEVICE_SELECT selectors matching 10005:xxxx will stop matching". `force_vk_vendor=65541` restores the old ID.
- **Toggles, WSI and revert:**
  - 09f19d8918a (#3307): FS2CS always on.
  - 6f730661ffc (#3304).
  - 5c3535a41bb (#3306): `HK_RT_WG_64` dropped.
  - d390a4e56bc (#3295): X11 WSI.
  - 63097f5bd0a (#3376) reverts fa6d40e042c (#3362, Gen1 RT ray flags).

## Q4. Kernel and UAPI coupling

**Device open.** Code, in 6ef `src/aurora/lib/agx_device.c`:
- `AURORA_MESA_DEBUG` is read first, falling back to `ASAHI_MESA_DEBUG` (1456-1458).
- DRM name `aurora-agx` uses `aurora_drm.h` and needs version 3.1+, otherwise it fails with "Unsupported Aurora DRM UAPI version" (1482).
- `aurora` and `asahi` use `asahi_drm.h` (`src/aurora/lib/agx_drm_names.h`). d1c accepts only these two names.
- Params are memset first; the minimum size is `offsetof(memory_limit)` (1531).
- The only feature-based hard failure is the G15G ABI check (1604-1611).
- M5 support follows SoC identity (`agx_params_m5_supported`, `agx_chip.c:283`), and the 0x6050 G17C entry is unchanged.

**UAPI d1c→6ef:** `asahi_drm.h` changes by +128/-1 and `aurora_drm.h` is new (+974).
- New `max_mesh_workgroups` + `pad`, commented "Older kernels leave it untouched, so userspace must zero-initialize the reply buffer".
- New feature bits: 44 ORDERED_FRAGMENT_BARRIERS, 48 SUBMIT_REFUSAL_UNTOUCHED, 49 IDLE_VM_RECLAIM, 52-57 (G18 resources, retired render stamps, ray query) and 58 ZLS_DEPTH_ONLY.
- Each consumer checks its bit and falls back: `hk_device_memory.c:658`, `hk_query_oq.c:32/522`, `hk_queue.c:7387`, `hk_private.h:178`, `hk_frame_anatomy.c:389-391`, `agx_device_aurora.c:244-265`, `agx_batch.c:1512-1522, 1871-1880`.
- With `max_mesh_workgroups == 0`, mesh-spill shaders are not compiled (`hk_shader.c:23084-23087`, `hk_physical_device.c:137-140`).
- There is no UAPI change from 6ef to wip.

**This machine** (read-only):
- `card0`/`renderD128` use driver `aurora` with `OF_COMPATIBLE apple,agx-g17c`, and the device tree reads `apple,j716c apple,t6050`.
- The module is `/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/gpu/drm/asahi/aurora.ko` (Dec 11). It has 65 parameters and no `aurora-agx` string.
- The kernel is not a pacman `linux-aurora` package. The Dec 20-21 testing releases pair 6ef with linux-aurora 7.3.0.aurora1-83/-84.

**Inference:**
- d1c opens this kernel, so its DRM name is `aurora` or `asahi`, and 6ef takes the same `asahi_drm.h` path.
- Nothing makes kernel -58 a hard failure. Its feature bits were not queried, so gated features (ordered barriers, submit-refusal semantics, mesh spill) may simply stay off.
- d1c against an `aurora-agx` kernel would fail at device open.

**Deployment:**
- 6ef installs `libvulkan_aurora.so` and `aurora_icd.*.json`, where d1c installed `libvulkan_asahi.so` and `asahi_icd.*.json` (`src/aurora/vulkan/meson.build:1602-1614`).
- `eyelinux-vulkan` pins the asahi names, the host hashes and the uname, and it sets only `VK_DRIVER_FILES`. By design it refuses to run after a system Mesa upgrade.

## Q5. Public GitHub reports

About 21 unauthenticated API requests were used. No issue was found for G17C/J716c hangs or faults that names the testing-20261219, -20 or -21 builds.

**mesa**
- [#3286](https://github.com/aurora-silicon/mesa/issues/3286) (open, Dec 20): "#2905 batched tiled uploads corrupt/miss UI textures on G17P (KSP)". The `HK_NO_TILED_UPLOAD_BATCH=1` workaround no longer exists at 6ef. The batching also covers M5; whether G17C is affected is unverified.
- [#3282](https://github.com/aurora-silicon/mesa/issues/3282) (closed): Subnautica DXVK GPL NULL dereference, fixed in 6ef by 98e37e6a458.
- [#1427](https://github.com/aurora-silicon/mesa/issues/1427) (open): "G17C: two queues rendering to different layers of one image overwrite each other".
- [#1653](https://github.com/aurora-silicon/mesa/issues/1653) (closed): G17C compute Ioto dropped scratch kernels in Geekbench 6 OpenCL.
- [#2948](https://github.com/aurora-silicon/mesa/issues/2948) (open): M1 Max Cyberpunk corruption, fixed by `HK_PERFTEST=fullcdmbarrier`. Not M5.
- PRs: [#3356](https://github.com/aurora-silicon/mesa/pull/3356) (M5 Max RT fault, wip-only), [#3276](https://github.com/aurora-silicon/mesa/pull/3276) (vendor ID), [#3268](https://github.com/aurora-silicon/mesa/pull/3268), [#3338](https://github.com/aurora-silicon/mesa/pull/3338), [#3125](https://github.com/aurora-silicon/mesa/pull/3125).

**linux**
- [#6028](https://github.com/aurora-silicon/linux/issues/6028) (open, Dec 13): "G17C (M5 Max): userspace sees EIO on the GPU after live display-scaling change under Hyprland". No log is attached yet. It cites #2727 (M5 Air firmware recovery).
- [#7199](https://github.com/aurora-silicon/linux/issues/7199) (open): T6050 M5 Pro hard resets under desktop load between two kernel commits. The report notes "runtime driver name aurora".
- [#7194](https://github.com/aurora-silicon/linux/issues/7194) (open): J714c M5 Max fans stay at minimum while the SoC reaches 94-108 °C and is power-throttled.
- [#7183](https://github.com/aurora-silicon/linux/issues/7183) (open): stale thermal limit after idle; a full mailbox fails the GPU.
- [#7148](https://github.com/aurora-silicon/linux/issues/7148) (open): M4 Max loses its GPU on -83 with a 25G83 stub.
- #7155 and #7154 (closed): Tier 3 slot race; HAL400 faults.
- PR [#7177](https://github.com/aurora-silicon/linux/pull/7177): SKSM render ChannelError in hardirq.

**alarm-aurora:** the [testing-20261221.5](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261221.5) release says "Physical installation qualification is recorded separately". No GPU regression issues are filed.

## Q6. Environment variables and driconf (6ef)

| Variable (file:line) | Values / effect | Weakens a guard? |
|---|---|---|
| `AURORA_MESA_DEBUG` (or `ASAHI_MESA_DEBUG`), `agx_device.c:95-126` | trace bodump no16 perf dirty precompile nocompress nocluster sync stats resource batch nowc synctvb smalltile feedback nomsaa noshadow scratch 1queue nosoft nomerge faulttrace asynctrace verify bodumpverbose hktrace botrace | `nosoft`, `nocompress`, `nomsaa` and `no16` select unqualified paths |
| `AGX_MESA_DEBUG`, `compiler/agx_compile.c:53-75` | shaders binaries shaderdb verbose internal novalidate noopt wait nopreamble demand nosched spill nopromote latecov refuse nocmatk | **`novalidate`** skips validation; `noopt`/`nopreamble` change codegen |
| `BRL_PERFTEST` (or `HK_PERFTEST`), `hk_device.c:101-122, 1277-1281` | notess noborder nobarrier nobatch norobust weakbarrier fullcdmbarrier fragment unusedr8 | **`nobarrier`, `weakbarrier`, `norobust`** remove safety; `noborder`/`notess` drop features; `fullcdmbarrier` is conservative |
| `BRL_PRELINK` (1282) | offline prelink keys | no |
| `HK_TIER0_REOPT`, `hk_device.h:1155` | default `!replay` (on, except under Fossilize) | no |
| `HK_FS2CS`, `HK_FS2CS_MAX_PIXELS`, `hk_fs2cs.c:118/105` | on, 600000 (always on in wip, #3307) | no |
| `HK_CDM_WAR_EXEC_ONLY`, `HK_CDM_FLUSH_NARROW`, `hk_cmd_buffer.c:2695/2714` | true (always on in wip, #3304) | 0 is more conservative |
| `HK_M5_RT_SMALL_ARRAY_BCSEL` (`hk_nir_rt_scratch.c:56`), `HK_M5_RT_REG_BUDGET` (`agx_compile.c:27519`), `HK_RT_WG_64` (`hk_ray_tracing_core.c:312`; gone in wip) | ray-tracing tuning | no |
| `BRL_SYSMEM`/`HK_SYSMEM` (`hk_physical_device.c:2949-2951`); `AURORA_GPU_UNCACHED`/`_CACHED` (`agx_device_aurora.c:93-94`) | heap size; BO caching | caching overrides are unqualified |
| `ASAHI_SHIM_M5_GATE` (`drm-shim/asahi_noop.c:2213`) | drm-shim only | no effect on hardware |

**No guard bypass.** No variable bypasses the Gallium draw gate, the PPP gate or the descriptor aborts on real hardware.

**Cache key** (`hk_physical_device.c:2122-2172`): every `AGX_*`, `AURORA_*`, `BRL_*`, `HK_*` and `ASAHI_*` variable is hashed by name and value. Runtime-only names (TRACE, DUMP, `_LOG`, PERF, VERBOSE, …) and `BRL_PRELINK` are skipped, while `BRL_PERFTEST`/`HK_PERFTEST` are kept. A removed toggle therefore does nothing but still splits the cache.

**Toggles e3d→6ef:** 46 were removed, for example `HK_ZCLEAR_LOAD`, `HK_M5_RT_REG_RETRY`, `HK_HOST_QCOPY`, `HK_TS_ALIAS_PACK`, `AURORA_ENABLE_ZLS_DEPTH_ONLY` and `HK_NO_TILED_UPLOAD_BATCH`. Added: `HK_FS2CS*`, `HK_TIER0_REOPT` and `HK_RT_WG_64`.

**Borealis driconf** (`hk_drirc_gen.py:15-95`):
- `hk_compute_kick_ms` (default 10): "M5 Max: once a queue's compute work has completed nothing for 50 ms, submit a small compute job on a second queue every this many ms…".
- `hk_compute_timeout_ms` (0 = kernel default, clamped) and `hk_submit_batch_size` (0 = default).
- Also `hk_disable_border_emulation`, `hk_sparse_strict_residency`, `hk_device_local_only_memory_type`, `hk_d3d_nearest_mip`, `hk_image_view_min_lod`, `hk_enable_vertex_pipeline_stores_atomics`, `hk_mutable_format_srgb_pair` and `hk_report_honeykrisp_driver_id`.

**Defaults** (`00-borealis-defaults.conf`):
- DXVK and vkd3d: border emulation off, vertex stores on, HoneyKrisp ID, nearest mip.
- vkd3d also gets strict sparse residency and min LOD.
- CS2 gets submit batch 2; RDR2 and ggml get `force_vk_vendor=4203`.
- GL driconf (`driinfo_asahi.h`): `aurora_no_fp16`, `aurora_hide_apple_renderer`, and `asahi_*` aliases.
