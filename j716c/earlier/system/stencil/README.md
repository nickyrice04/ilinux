# Stencil export on native GL for M5

**The M5 can do this. The native GL driver refuses it because of one outdated check, and patch 0006 narrows that check.**
The same shader already passes on this M5 Max through Zink, which uses the same compiler and the same draw record.

0006 has been checked by reading source and with a CPU model only. **It has not been built or run on a GPU.**

| File | What it is |
| --- | --- |
| patches/0006 | The driver patch, against the installed Mesa `d1c183b2c39` |
| alternative/ | The fallback: stop advertising the extension on M5. **Use one or the other, never both** |
| regression/ | A new `stencil_export_cases` scene for glmatrix, not applied and not compiled |
| tests/, source/ | The model, and the unchanged Mesa excerpts (MIT) it runs |

## Why the scene fails

1. `agx_pipe.c:3381` advertises `ARB_shader_stencil_export` on every chip, with no M5 check.
2. `agx_state.c:14044` refuses every M5 draw whose fragment shader writes stencil. The application gets no GL error.

The comment above the refusal says such a shader "moves fields with no witness" in the draw record. The source says otherwise:

- The record packer has no input for it. Vulkan calls the same packer, advertises the feature, and passes nothing for it.
- The value travels in the shader's last instruction, `DEPTHF`. Both drivers build that code with the same function, except for
  per-sample shading.
- Nothing later in the M5 path refuses it. The program builder has no stencil check, and the pass type it needs is already allowed.

## What was measured, and what is inferred

| Claim | Basis |
| --- | --- |
| Native GL gets 4,096 of 4,096 pixels wrong | Measured 2026-12-21, `graphics/runs/glmatrix-sysnative-20261221-090837` |
| Zink on the same machine gets all of them right | Measured, `graphics/runs/glmatrix-syszink-20261221-090833` |
| Ordinary stencil works on native GL | Measured, same native run |
| Native GL works with 0006 | **Inferred** from those three and the source |

## Options compared

| | Installed | **0006** | Hide the extension |
| --- | --- | --- | --- |
| Stencil export, 1x, and 2x/4x per pixel | advertised, draw lost | drawn | not offered |
| Stencil export per sample at 2x/4x | advertised, draw lost | **still advertised, still lost**, with its own message | not offered |
| `glDrawPixels` / `glCopyPixels` of stencil | draw lost | drawn | Mesa's CPU path |
| Draws that do not export stencil | | same bytes | same bytes |
| glmatrix `stencil_export` | fail | should pass | skipped |

I prefer 0006 because hiding the extension removes something this GPU is known to do. Hide it only if 0006 fails on the GPU.

**Why per-sample stays refused.** For that shape GL builds its own shader ending. It lacks a clean-up step
(`nir_opt_dead_cf`) that Vulkan runs on M5 to keep coverage updates ahead of colour stores. Mesa's own comments link wrong
ordering there to GPU hangs, and no upstream test covers it. A lost draw is better than a possible hang. This remains a gap
between what is advertised and what works; C check 4 below is the way to close it.

## What was checked

The tests run the driver's own C text, translated to Python, with the patches applied in memory.

| Check | Result |
| --- | --- |
| Model of the installed driver, whole scene | Same image hash as the recorded native failure (`5fe6e837…`) |
| Model with 0006, whole scene | Same image hash as the recorded Zink pass (`1cef12d5…`) |
| 69,120 pixels against the GL rules: all tests and operations, both faces, masks, depth, values over 8 bits | 0 wrong |
| Three deliberate faults in the pixel model | Seen in 12,598, 1,720 and 64,908 of those pixels |
| A deliberate fault in the driver text | Seen |
| Stencil-writing draw against the same draw without it | Same record bytes |
| Every other refusal in the grid | Still refused, same message |
| With glpath 0001/0002 and gfxreview 0003/0004 | All 20 legal orders give one text, which reverses exactly |
| Against glclear 0005, native-fixes and fixed-function | No overlapping lines |
| Expected values in the new scene | Agree with the GL rules and the model |

The model shows that the driver sends the right state. It cannot show that the hardware acts on it.

Run from this folder (3 s):

```
taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -I -B tests/test_stencil.py
```

It imports `../gfxreview/tests/crun.py` and reads the pending patches and `glmatrix.c`. It changes none of them.

## Compared with Apple and upstream

No Mac was measured, and `summit/mac-reference` has nothing on stencil.

- **Agree on capability:** Apple's [feature tables][1] (23 October 2026) list "Stencil feedback" from Apple5 up, and the M5 is Apple10.
  I take that to mean the `[[stencil]]` shader output. Mesa's Vulkan-on-Metal driver also [advertises stencil export][2].
- **Agree on code:** Mesa's `M5DepthExport` test expects the shape that Apple's compiler emits for stencil at 2x and 4x, and for
  stencil with alpha-to-coverage at 4x. It has no 1x stencil case.
- **Diverge:** only in our GL driver's refusal.
- **Upstream has no fix to take.** The `aurora-wip` branch at `9455bd7ec56` (22 December) still has both the claim and the refusal. Both
  hunks of 0006 match there too, but the file has moved to `drivers/aurora/`.
- The M6 path has the same mismatch (`agx_state.c:15239`). I left it alone.

[1]: https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf
[2]: https://gitlab.freedesktop.org/mesa/mesa/-/blob/main/src/kosmickrisp/vulkan/kk_physical_device.c

## C checks to schedule in the CPU-only lab

1. Build Mesa with 0006 alone, then with the full series. Build the alternative separately.
2. Run Mesa's `test-m5-depth-export.cpp` and `test-agx3-graphics-compile.c` unchanged.
3. Add cases to `test-m5-depth-export.cpp`: stencil alone at 1x, and stencil with no colour output. Expect one `depthf` in each.
4. Build GL's per-sample ending (`build_g17p_fs_epilog`) for stencil at 2x and 4x, with and without alpha-to-coverage, and compare its
   machine code with Vulkan's `agx_nir_fs_epilog_g17p`. If they match, the remaining refusal can go. If not, add the
   clean-up step to GL and compare again.
5. Pack one stencil-export draw through both drivers' field lists and compare the 172 bytes. With glpath 0001 they should match for
   triangles, apart from addresses and the line width, which GL leaves at 0.
6. Compile glmatrix with `regression/`. This is the first time a compiler will see that scene.

## Physical checks, in order

Stop at the first GPU reset.

1. Run `stencil_export_cases` on Zink as a control. It should pass.
2. Build with 0006 alone and run `stencil_export`. Expect a pass with hash `1cef12d5…`, and nothing about stencil on stderr.
3. Run `stencil_export_cases` and the ordinary `stencil`, `depth` and `msaa` scenes. The new scene covers a failed depth test, discard,
   exported depth with stencil, masked colour, values over 8 bits, and 2x/4x.
4. **Repeat step 3 with glpath 0001 added, and watch "failed depth test".** 0001 tells the hardware that the shader leaves depth alone. If the
   hardware then settles the depth test before the shader runs, it would use the wrong stencil value. Vulkan sends the same
   setting, but the recorded scene had depth testing off, so nobody has tested this. 0006 without 0001 does not have the risk.
5. Try `glDrawPixels` with `GL_STENCIL_INDEX` in a compatibility context.

## Limits

- **More than one colour target.** When the driver has to draw targets one at a time, later passes test against stencil that the first pass
  already changed. With, for example, `NOTEQUAL` and `REPLACE`, later targets lose their pixels. Ordinary stencil has this
  bug today, from the source; 0006 lets exported stencil reach it as well. I did not fix it.
- The model covers one draw without varyings. Program building, memory and the tile stores are fakes.
- I found no application that depends on this extension here, and I make no speed claim.

## Housekeeping

- Nothing outside this folder was changed, and scratch files were removed. No build, GPU, device or privileged access was used.
- A download of Apple's shading language PDF hit the 8 MiB file limit and `curl` was killed by the signal for that. It may have left one
  crash-log entry. I did not retry it.
- Some small commands (`ls`, `cat`, `mkdir`, `rm` and similar) ran without the resource wrapper.
- Public pages were read from Apple, Khronos, freedesktop.org and GitHub, including two GitHub searches with generic terms.
