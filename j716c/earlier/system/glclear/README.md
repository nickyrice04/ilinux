# Clears lost with refused draws on M5

**The bug is real, and there is an 18-line patch for it.** When every draw in a render pass is one the M5 driver
refuses, the pass is dropped together with the `glClear()` at its start. The target keeps its old contents.

The patch sends the clear alone. It does not draw any refused draw.

It has been checked by reading source and with a CPU model only. **It has not been built or run on a GPU.**

| File | What it is |
| --- | --- |
| patches/0005 | The driver patch, against the installed Mesa `d1c183b2c39` |
| regression/ | A new `clear_kept` scene for glmatrix, not applied and not compiled |
| tests/ | The model and its checks |

## Is it reachable?

Yes, and it has already happened on this machine. In the run `graphics/runs/glmatrix-sysnative-20261221-090837`
(native driver, M5 Max), five passes were dropped. The `depth_clamp` scene clears to 0,0,0,255 and read back 0,0,0,0
outside its rectangle. The gfxreview report listed this loss as "from the source"; that
run measured it.

The driver refuses a draw for `glPolygonMode` line or point, `GL_DEPTH_CLAMP`, stencil export, a non-zero viewport
index, or too many varyings (until glpath 0002). The case most likely to matter is a shadow-map pass that clears depth
and draws only with depth clamp. Later passes would then read whatever depth was there before. I have not seen this in
an application; it follows from the source.

## Which clears are lost

| What the application does before the refused draws | Installed driver | With 0005 |
| --- | --- | --- |
| Clears colour, depth or stencil, alone or together | **lost** | kept |
| Uses a scissor as large as the target | **lost** (1) | kept (1) |
| Uses a smaller scissor or a partial write mask | kept: Mesa draws a rectangle | unchanged |
| Clears one of two colour targets | **lost**, the other target is fine | kept, the other is untouched |
| Clears several targets that the driver draws one at a time, no depth buffer | **lost** | kept |
| The same, sharing a depth buffer | kept: each clear is sent on its own | unchanged |
| Clears a layered target | kept, same reason | unchanged |
| Draws first, then clears what that draw writes | kept: the clear is a rectangle | unchanged |
| Draws first, then clears something else | **lost** | kept |
| At least one draw in the pass is accepted | kept | unchanged |
| Geometry, tessellation or transform feedback adds compute work | compute kept, clear **lost** | both kept |

(1) From reading `st_cb_clear.c`. The model runs the driver's code, but this choice is written by hand in it.

**Queries.** `GL_TIME_ELAPSED` over a dropped pass can return the time of an earlier, unrelated batch, because the driver
reads a slot that nothing wrote. The patch cures that where there is a clear to send. A dropped pass without a clear
still has the problem. Occlusion queries read 0 for refused draws, before and after.

## The patch

A refused draw writes nothing to the command stream, but it leaves marks on the batch: depth and stencil load/store
bits and, if it failed late, program storage records. In `agx_flush_batch()` the patch removes those marks, so what goes
to the kernel is the same command as for the clear by itself. Colour targets that were not cleared are still loaded,
because the end-of-tile program writes every one of them back.

These stay as they were:

- Passes with no clear are still dropped.
- Batches rejected for an unsupported descriptor are still dropped, **and their clears are still lost**.
- G18G, and M5 kernels without the render-resources feature, behave as before.

**An alternative does the same with one changed condition** in `agx_batch_submit()`: do not drop if there is a clear.
It gave the same pixels in every sequence tried. But its command differed from the plain clear in 34 of 42 cases, with
extra depth loads and stores and leftover storage records. I prefer 0005 because the kernel already accepts that exact
command. If the kernel answers "not supported" (95), the driver marks the whole context as lost, so an unfamiliar
command is the larger risk.

## What was checked

The model translates the driver's own C text and runs it: clear, draw gate, flush, command build and drop. The result
goes through Mesa's copy of the kernel's render checks and then a four-tile memory.

| Check | Result |
| --- | --- |
| 2,610 call sequences against direct execution | 0 wrong with 0005; the installed driver loses a clear in 138 |
| Command equals the plain clear, where one was being lost | 42 of 42 |
| Sequences up to three calls where nothing was lost | Same commands as before, invalidated depth aside (2) |
| 15 deliberate faults, in the patch and in the driver around it | All caught |
| Removing the `native_rejected` condition | No effect on what is sent; it only keeps the log true |
| With native-fixes, fixed-function, glpath and gfxreview | 60 group orders give one identical tree; it reverses cleanly |
| Model of all eight patches together | Clears kept; the draw glpath admits is drawn over its clear |
| Newer local revisions `6ef90e98042`, `5c1919ef6b2`, `6ed1eec30d6` | The hunk fits; behaviour there was not modelled |
| `clear_kept` scene | Fails on the installed driver, passes with 0005, catches two over-reaching fixes |

(2) A refused draw after `glInvalidateFramebuffer` can make an invalidated clear count again. It is now sent rather than
dropped; the contents are undefined either way.

One known difference from a plain clear remains: if packing a draw's records fails under an occlusion query, the
command carries an unused query address. The kernel copy accepts it.

Run each of `test_clears.py` (21 s), `test_patches.py` and `test_regression.py` from this folder:

```
taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -I -B tests/test_clears.py
```

They import helpers from `../gfxreview/tests`, and read the local Mesa clone and the pending patches.

## Compared with Apple

No Mac was measured, and `summit/mac-reference` has nothing on clears.

- **Agree:** Metal applies a clear at the start of a render pass, and [clearColor][1] does not depend on draws. Metal's
  clear also ignores the scissor, so partial clears need a draw there too, according to a [developer forum thread][2].
- **Diverge:** Metal documents [depth clamp][3] as a supported state. Our driver refuses it, and that is the larger gap.
  With 0005 the background is right but the geometry is still missing.

I found no Apple text about a pass with zero draws, so that part is an inference. These come from search summaries, not
from reading the pages in full.

[1]: https://developer.apple.com/documentation/metal/mtlrenderpasscolorattachmentdescriptor/clearcolor
[2]: https://developer.apple.com/forums/thread/726090
[3]: https://developer.apple.com/library/archive/documentation/Miscellaneous/Conceptual/MetalProgrammingGuide/WhatsNewiniOS9andOSX1011/WhatsNewiniOS9andOSX1011.html

## Still needs physical checks

1. Compile the `clear_kept` scene and run it on the **installed** driver. It should fail with eight messages. Run it on
   Zink as a control, where it should pass.
2. Build Mesa with 0005 alone and run it again. It should pass, with no `G17: refused a render` line in the kernel log
   and no context reset. **Stop at the first reset.**
3. Run `depth_clamp` and `polygon_line`. They will still fail, but pixel 0,0 should now be the clear colour.
4. Try a clear and refused draws with a geometry shader or transform feedback in front, which sends compute and the
   clear together.
5. Try `GL_TIME_ELAPSED` around such a pass, on both builds.
6. Then repeat with the other pending patches.

## Limits

- The driver comment says that submitting such a render "fails UAPI translation with a silent EINVAL". I did not find
  out why it did. Reading the source for kernel 7.3.0-1-58 shows no check that would refuse this command, and it is the
  same command as a plain clear. Only step 2 settles it.
- The model fakes memory allocation, program building, batch lookup and the rectangle clear. It covers one sample per
  pixel, level 0 and uncompressed targets. Multisampled, compressed and spilled targets were not modelled.
- `glClearTexImage` and other clears that do not go through `glClear` or `glClearBuffer` were not reviewed.
- Draws that fail late and batches with a rejected descriptor are states set by hand. I know of no application that
  reaches them.

## Housekeeping

Nothing outside this folder was changed, and scratch files were removed. The first few read-only commands ran without
the resource wrapper, including one `find` over the root file system. Two web searches with generic terms were made. No
build, GPU, device or privileged access was used.
