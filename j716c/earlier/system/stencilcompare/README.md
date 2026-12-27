# Per-sample stencil export on M5: is GL's shader ending really different?

**No, not for shaders that write stencil.** GL's ending lacks one clean-up step that Vulkan runs (`nir_opt_dead_cf`). That step only folds a
branch, and the branch is never created when the shader writes depth or stencil. So the reason given in [stencil](../stencil/README.md)
for refusing per-sample stencil does not hold.

**The missing step does matter for a shape GL draws today:** per-sample shading with alpha-to-coverage and no depth or stencil write.

This comes from reading Mesa `d1c183b2c39` and from CPU models. **Nothing was compiled or run on a GPU.** Keep the current refusal
until the two C checks below pass. glpack is unchanged, and neither patch here is in its series.

| File | What it is |
| --- | --- |
| patches/0007 | Draws the plain per-sample stencil shape. Needs stencil 0006 |
| patches/0008 | Adds the missing step to GL on M5. Independent of 0006 and 0007 |
| [expected.json](expected.json) | Expected values for a small GPU scene, from tests/scene.py |
| tests/ | The model and 25 checks |

## Why the two endings match

| Step | Source | Effect |
| --- | --- | --- |
| Both drivers call one builder | `agx_nir_prolog_epilog.c:717` | Same starting code |
| The builder marks stencil as written before it lowers coverage | `agx_nir_prolog_epilog.c:1110`, then `:1239` | |
| With that mark, no testing branch is made | `agx_nir_lower_sample_mask.c`, `lower_sample_mask()` | Nothing to fold |
| Both repeat the code per sample, with separate registers for each sample's stencil | `agx_nir_lower_msaa.c:385` | Each sample keeps its own value |
| Both move the stencil writes to the front | `agx_nir_lower_msaa.c:1704` | One `DEPTHF` per sample, then colour |

Zink is a fair control: at 2x and 4x Vulkan also uses this separate ending, not its inlined one (`hk_cmd_draw.c:9621`, `10527`).

"Match" means the same operations in the same order. Only a compile can show that the machine code matches.

## What stays unsupported

| Per-sample stencil at 2x/4x | Installed | 0006 | 0006 + 0007 |
| --- | --- | --- | --- |
| Plain | lost | refused | **drawn** |
| With `discard`, `gl_SampleMask`, alpha-to-coverage, a partial `glSampleMask`, cull distance or polygon stipple | lost | refused | refused |
| Several colour targets that do not all stay in the tile | lost | refused | refused |
| Six or more large targets at 4x (over 192 export registers) | lost | refused | refused |

- **Shapes that kill samples:** a Mesa comment, written for the older G17P, says that killing only part of a pixel this way can lose what the killed samples held before.
  Vulkan has the same code, so matching Vulkan is not enough here.
- **Register limit:** at 4x, 32-bit targets fail from six with four components, or eight with three. Vulkan's limit is 256, so it fails only at eight with four.
- **The extension is still advertised for all of these.** 0007 narrows the gap but does not close it. Only hiding the extension would, and that also removes the shapes that work.

## The shape GL draws today

With alpha-to-coverage and no depth or stencil write, GL's move-to-front step gives up on the unfolded branch. Each sample then runs its own coverage test between colour
stores. Vulkan runs one test first. A comment at `hk_cmd_draw.c:9035` links repeated updates after colour has started to GPU hangs.

- The draw gate accepts this shape with no message.
- Mesa's test for the correct order (`M5SampleAlphaCoveragePrecedesAllColourStores`) calls only the shared builder, not GL's copy.
- **Not established:** whether the compiler then refuses the program, which would lose the draw, or accepts it. I have no record of a hang from this.

0008 adds the step for M5 only. Both wrappers then have the same list of passes. I would review 0008 before 0007, because it concerns draws that are already allowed.

## What was checked

| Check | Result |
| --- | --- |
| Pass lists read from the C text of both wrappers | One difference, `nir_opt_dead_cf`. None with 0008 |
| 32 combinations of samples, depth, stencil, alpha-to-coverage and blending | Same operations, except the four with alpha-to-coverage alone. The model records blending but does not expand it |
| 9,216 sample results against the GL rules | 0 wrong |
| Five faults, such as a shared stencil value, a double test or a missing sample | All seen |
| The draw gate, run from its C text, over 2,048 per-sample stencil states | 20 open, all plain. Every other tested draw has the same record or message as with 0006 |
| 0007 and 0008 with glpack's `sum-8` | One final text in every tested order, which reverses exactly |
| 0007 without 0006, or either patch twice | Refused |
| stencil's 17 tests and `glpack.py check` | Still pass, nothing changed |

**Limit:** the passes in tests/epilog.py are my short copies, not Mesa's code. The tests check their order and key lines against pinned source.
The model says nothing about timing, hardware behaviour or the final compile.

One of my own mutation runs first reported no failures because it reloaded the clean source each time. After the fix, all four source changes were caught.

Run from this folder (5 s):

```
taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -I -B tests/test_epilog.py
```

It needs the local Mesa clone, and reads the stencil, gfxreview and glpack folders.

## C checks, CPU only

1. Build GL's `build_g17p_fs_epilog` and Vulkan's `agx_nir_fs_epilog_g17p` with one key: stencil, then depth and stencil, at 2x and 4x, without alpha-to-coverage.
   Put both through GL's preparation and compare the machine code. **If they differ, drop 0007.** Expect one `depthf` per sample, all before the first `lstcol`, and no `movmsk`.
2. Repeat with alpha-to-coverage and no stencil, with and without 0008. This settles the open question above. With 0008, expect one `movmsk` before the first `lstcol`.
3. Compile all of `agx_state.c` with 0006, 0007 and 0008. No compiler has seen these patches.

## GPU checks, separate approval

Stop at the first context reset. Use `one-stencil` from glpack as the control.

1. Run the `expected.json` scene on Zink. I found no record that per-sample stencil has ever run on this machine, so do this first.
2. Run it on GL with 0006 + 0007, without glpath 0001 (depth mode).
3. Read it back with ordinary `EQUAL` draws and a resolve, as described in `scene.py`. Every sample has a different value.
   - If `own_value` is wrong, samples are sharing a value.
   - If `one_test` is wrong, the test ran more than once.
4. Only then add glpath 0001 and repeat, with a failing depth test as well.
5. Test 0008 on its own, with per-sample alpha-to-coverage. Do not run the unpatched shape beside other GPU work.

**To undo:** reverse 0007 to return to 0006's refusal. 0008 reverses separately. Neither leaves state behind.

## Compared with Apple

No Mac was measured, and `summit/mac-reference` has nothing on stencil.

- **Agree:** Mesa's comments record that Apple's compiler writes stencil once per sample for shaders that read `[[sample_id]]` (`agx_compile.c:1926`). Both our endings do that.
- **Unknown:** that record is for the older G17P. For M5, Mesa cites Apple output only for whole-pixel stencil.
- **Diverge:** only in GL's refusal, and in the alpha-to-coverage order above.

The GL specification has the shader set the [stencil reference][1] for the fragment, and per-sample shading [runs the shader for each sample][2]. So each sample needs its own value.

[1]: https://registry.khronos.org/OpenGL/extensions/ARB/ARB_shader_stencil_export.txt
[2]: https://registry.khronos.org/OpenGL/extensions/ARB/ARB_sample_shading.txt

## Housekeeping

- Only this folder was written, and scratch files were removed. No build, compiler, GPU, device, service or helper was used.
- Network: the two Khronos text files above, 24 KB in total.
- Small commands such as `ls`, `grep`, `sed` and `rm` ran without the resource wrapper. The two downloads ran on core 5 at low priority, without the memory limit.
