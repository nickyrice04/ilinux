# Native GL on M5: early depth and dropped draws

**Two staged patches for Mesa `d1c183b2c39`, the installed driver's source. Neither has been built into a driver or run on a GPU.**
They change one file, `src/gallium/drivers/asahi/agx_state.c`, and each applies without the other.

| Patch | Problem in the installed driver | Effect if it works |
|---|---|---|
| 0001 depth mode | Every M5 draw tells the GPU that its shader may change depth | The GPU may skip hidden fragments, so overlapping 3D should cost less. Images should not change |
| 0002 varying counts | Draws with many shader inputs, or a few `flat` ones, are dropped with no GL error | Those draws appear |

Neither patch fixes Blender. Keep Zink there.

## 1. Every draw gives up early depth

The M5 record ignores `fragment_writes_depth` and reads a separate two-bit field, `fragment_depth_mode`. Native GL
never sets it, so it is always 0, "any depth". Vulkan on M5 and this driver's own M4 path (G17P) both set it with
`agx_ppp_fragment_depth_mode()`. The patch does the same and also passes the linker's "stores nothing" bit, as Vulkan does.
`6ef90e98042` and `aurora-wip` (`5c1919ef6b2`) have the same gap, so there is no upstream fix to take.

I compared four rules in a one-pixel model of 9,261 three-draw sequences. The installed and patched
rows were also checked through the real encoder.

| Rule | Same mode as Vulkan | Wrong results | Shader runs |
|---|---|---|---|
| Installed: always "any" | no | 0 | 27,783 |
| Early unless the shader writes depth (the M6 rule) | no | 3,429 | 21,283 |
| Always early | no | 7,404 | 11,613 |
| **Patch: the shared helper** | yes, except spilled targets | 0 | 19,485 |

- **Counterexample to the simpler rule:** a hidden fragment that stores to an image or buffer must still store. The M6 rule skips it.
- **The model is not a measurement.** It assumes the meaning Mesa's comments give the four modes. The run counts only rank the rules; they do not predict a speedup.
- **Kept at "any" on purpose:** passes whose colour targets spill to memory. Vulkan refuses those on M5, so no driver path has tried another mode there.
- I first suspected that `early_fragment_tests` shaders were corrupting data. The source does not support that: the compiler already makes such shaders test first.

## 2. Draws dropped by the input limits

- **Many inputs.** The gate stops at 16 bindings and 64 components. Sixteen perspective `vec4`s, the maximum this
  driver advertises, need 17 bindings because position W takes one. This failure is already measured: glmatrix
  `varyings_16` and `varyings_24` fail on native GL and pass on Zink ([results](../../graphics/GRAPHICS-EXT.md)).
- **Few `flat` inputs.** This one is new. With only `flat` inputs, up to 8 components in total, a draw is dropped when it has
  three bindings (`gl_FragCoord.z` and `.w` count) or no colour target. Nothing is logged. Running the installed encoder on
  the CPU shows the refusal; it has not been tried on the GPU, and I have not found an application that hits it.

The patch uses the record encoder's own limits, 124 components and 127 registers, and sends `flat` layouts through the
general form that Vulkan always uses. Upstream's `4d2f6b20db1` fixes a different refusal (unused vertex outputs) and does not cover these.

## What the CPU checks show

The tests compile the driver's real M5 draw function, record encoder and varying linker, before and after the patches.
Driver structures around them are stand-ins, so a full build could still find a type error.

- 2,304 depth states: the installed driver always sends "any". The patched mode matches Vulkan except for the spilled case above, and no other record bit moves.
- 7,168 input layouts: 3,252 were already drawn and stay byte-identical. 3,860 are newly drawn, 44 of them the silent `flat` cases. 56 stay refused, all over the hardware limits.
- Every accepted input points at the vertex output written for it, with no overlaps.
- Both patches apply with no fuzz, in either order, and before or after `native-fixes` 0001/0002 and `fixed-function.patch`.

All 15 tests pass in about one second. From this directory:

```sh
taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -I -B tests/test_glpath.py -v
```

## Against Apple's published behaviour

| Topic | Apple | Linux native GL |
|---|---|---|
| Hidden opaque fragments | Removed before shading; writing depth or discarding [weakens this](https://developer.apple.com/videos/play/wwdc2020/10602/) | Diverges. Patch 0001 asks for it |
| Shaders that write memory | Run even when hidden, unless [`early_fragment_tests`](https://developer.apple.com/videos/play/wwdc2020/10632/) is set ([write rules](https://developer.apple.com/library/archive/documentation/Miscellaneous/Conceptual/MetalProgrammingGuide/WhatsNewiniOS10tvOS10andOSX1012/WhatsNewiniOS10tvOS10andOSX1012.html)) | Agrees, before and after |
| Fragment inputs | [124 components](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf) | 64 installed, 124 with patch 0002 |

I read these through search summaries, not the full documents. No Mac was measured.

## Needs physical checks

Build and test the patches separately, so a regression points at one of them.

1. **0002:** glmatrix `varyings_16` and `varyings_24` on native GL should match Zink's image. Add scenes for three `flat` inputs and for a `flat` input with no colour target.
2. **0001, images first:** all native glmatrix scenes unchanged. Add hidden image stores with and without `early_fragment_tests`, each `gl_FragDepth` layout, discard, depth-only passes, occlusion queries and spilled targets.
3. **0001, then speed:** GPU time for stacked opaque layers, back to front, before and after. If it does not fall, the patch has no value. Flat 2D desktop content probably gains little.

Drop 0001 on any depth, stencil or missing-tile error.

## Found but not fixed

- **Blender EEVEE:** each sample loses a 71-draw pass and a stencil pass. The first probably writes a viewport index, which this gate refuses. That needs its own work.
- **`gl_PointCoord`** beside any other input is refused. The M5 path also ignores the sprite origin, so point sprites drawn into a framebuffer object may be upside down. I did not admit more of these draws without a GPU check.
- **Stencil export** is advertised on M5 but every draw using it is refused.
- **Pipeline statistics queries** appear to need a compute program that M5 refuses, which would drop the batch.

## Limits and housekeeping

- **Newer Mesa:** 0001 applies to `6ef90e98042` and `aurora-wip` once the path is changed to `drivers/aurora`. The last hunk of 0002 needs a small rebase there.
- The build plan in `bridge79/glfix` is on hold and pinned to two other patches. I left it alone.
- **Departures from the run rules:** many read-only searches ran without the full resource prefix. Early on I briefly created and removed one directory in `/tmp`.
  One scratch repository here held a single throwaway commit and was deleted. One staging run hit its 45-second CPU cap and was killed; the cause was my own slow pattern, now replaced.
