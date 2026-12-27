# Review of the two glpath patches for native GL on M5

**Both [glpath](../glpath/README.md) patches do what they claim for the draws they were tested on. Patch 0002 should not go in alone: it makes some refused draws disappear without a log message.**
I add two small follow-ups. Nothing here was built into a driver or run on a GPU.

| Patch | Verdict |
|---|---|
| glpath 0001, depth mode | Correct from the source. Its text and code disagree on one case, below. Needs image checks first |
| glpath 0002, varying counts | Correct for the 7,168 layouts it tested. It misses the encoder's third limit |
| 0003, new | Fix-up for 0002. Restores the message; changes no image |
| 0004, new | Draws shaders that ignore some vertex outputs, a case both glpath patches leave refused |

**Suggested order:** merge 0002 with 0003, then 0004. Keep 0001 separate, so that a depth error points at one patch.

## What I found

### 0002 can drop a draw silently

The encoder has three limits: 127 coefficient registers, 124 user words, and 128 words in total. The total also counts the position,
point size and clip distances. Patch 0002 checks the first two. With 124 user words and a point size (129 words), the draw passes the
gate, the encoder rejects it, and nothing is logged. Vulkan checks all three (`hk_cmd_draw.c:12870`).

I tried 1,728 combinations of user words, point size and clip distances:

| Driver text | Drawn | Refused with no message |
|---|---:|---:|
| Installed | 270 | 0 |
| glpath 0001 + 0002 | 1,116 | **324** |
| with 0003 + 0004 | 1,116 | 0 |

This is rare in practice. A plain vertex shader stops at 96 user words here, so it takes GPU tessellation with many outputs.

### Unread vertex outputs are still refused

The linker counts a vertex output that the fragment shader does not read as smooth. If the fragment shader reads only `flat` or only
`noperspective` inputs, or only `gl_FragCoord.z` or `.w`, the counts do not match and the draw is dropped. Upstream
fixed this in `4d2f6b20db1` after Alacritty 0.17 lost its background pass. The installed revision does not have that fix.

- Of 2,720 small layouts, the installed text draws 1,996, glpath 2,008, and 0004 all 2,720. Those drawn before keep the same bytes.
- I ran upstream's fixed function through the same check. My port sends the same bytes in 5,416 of 5,440 layouts. Upstream drops the other
  24 silently; they are the `flat` cases that glpath 0002 fixes. **So neither fix replaces the other.**
- Vertex positions baked in at compile time use the same masks as the draw-time link, so the extra words do not shift the inputs.

**Alternative considered:** the driver already strips unread outputs from the vertex shader when it splits a pass per colour target. Doing that for
every draw would also export less data, but it needs another compiled vertex shader for each set of inputs. I kept the counts fix, which compiles nothing. Neither cost was measured.

### 0001: one sentence is wrong

The commit text and README say that passes with spilled colour targets stay at "any". They do not when the shader uses `early_fragment_tests`:
the helper returns "unchanged" first (`agx_ppp_hal200_graphics_core.h:114`). glpath's own test already expects this. It looks
harmless, but it is the untried combination that the text says it avoids. Correct the text, or test that case first.

Shader side effects otherwise look right. A late memory write selects "any", and the compiler makes that shader do its own depth test after the write.

### Refused draws leave clean state, with one exception

A refused draw returns before the driver clears its dirty bits or moves the command stream (`agx_state.c:19921-20006`), so the next draw sends
everything again. I ran every three-draw sequence of seven draw types through that code, with viewport changes on refused draws: 1,029 draws for each
driver text. Every accepted draw matched the same draw made alone, and the viewport was always current.

**Exception, not fixed:** if every draw in a batch is refused, the whole render is dropped, **including its clear** (`agx_batch.c:1824`).
The source says that submitting it failed in the kernel. 0002 and 0004 make this rarer. A fix needs hardware.

### Other patches

- **native-fixes:** no shared files.
- **fixed-function:** shares `agx_state.c`, with no overlapping hunks. Its largest inner draw, 30 `vec4`s and a point size, is refused by the installed gate and accepted after 0002.
- The five patches to `agx_state.c` give the same file in all 20 valid orders, with exact context.

## How it was checked

The tests read the pinned Mesa `d1c183b2c39` files from the local clone, apply the patches in memory, and
translate the driver's own C functions to Python. No Mesa code is compiled. Allocation, program building
and the viewport records are small fakes.

```sh
cd summit/system/gfxreview
for t in patches draws; do
  taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -I -B tests/test_$t.py -v
done
```

- **Result:** 8 patch tests and 10 draw tests pass, in about 3 and 11 seconds.
- **Agreement:** this separate method gives glpath's own totals for its 7,168 layouts: 3,252 drawn before, 3,860 new (44 silent before), 56 still refused.
- **Do the tests notice faults?** I broke the patched text in six ways. Five were caught. The sixth lowered the register limit from 127 to 126, which no accepted layout can reach.
- **Limits:** a full build could still find type errors. The checks show what the driver would send, not how the GPU reacts. I did not run glpath's tests, because they compile Mesa code.

## Against Apple

| Topic | Apple | Linux native GL |
|---|---|---|
| Fragment inputs | [124 components](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf) on the M5 family (Apple10) | Agrees after 0002. Installed: 64 |
| Shaders that write memory | [Run even when hidden](https://developer.apple.com/library/archive/documentation/Miscellaneous/Conceptual/MetalProgrammingGuide/WhatsNewiniOS10tvOS10andOSX1012/WhatsNewiniOS10tvOS10andOSX1012.html), unless early tests are requested | Agrees |
| Early tests with a depth output | [An error in Metal](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf) | Diverges: GL allows it and ignores the depth output |
| Hidden opaque fragments | [Skipped](https://developer.apple.com/videos/play/wwdc2016/606/), unless the shader writes memory | Diverges until 0001 |

I read the input limit in Apple's table (October 23, 2026). The other rows come from search summaries. `summit/mac-reference` has no captures for these cases, and no Mac was measured.

## Needs physical checks

1. **0002 + 0003:** glmatrix `varyings_16` and `varyings_24` should match Zink. Both fail on native GL today ([results](../../graphics/GRAPHICS-EXT.md)).
2. **0004:** a scene with two `flat` `vec4` inputs and one unread `vec2`, compared with Zink. Repeat with `noperspective`, and with only `gl_FragCoord.z`.
3. **0001, images:** a spilled multi-target pass with depth testing, nearest object drawn first, with and without `early_fragment_tests`. Then glpath's own list.
4. **0001, speed:** only after the images match. I have no estimate of the gain.
5. **Clear with only refused draws:** on the installed driver, clear to a colour, then draw only with `glPolygonMode(GL_LINE)`. From the source, the clear should be lost.

## Found, not fixed

- Without a colour target, up to eight smooth components are counted in the `noperspective` field; larger layouts use the smooth field. One may be wrong. Only a GPU check can tell.
- Vulkan handles a `GL_NEVER` depth test specially when the shader also writes memory. Native GL has only a TODO there (`agx_nir_lower_sysvals.c:203`).
- A fragment input that the vertex shader never wrote is refused. GL calls the value undefined, but the draw should still happen.

## Housekeeping

- I changed nothing outside this directory and made no commits.
- **Departures from the run rules:** several early read-only searches, `pacman` queries and journal reads ran without the resource prefix. One command of mine waited on empty input
  for two minutes, idle, and left an empty file in `/tmp`; I removed it. The first fault run hit its 45-second CPU cap after five cases, so I ran the last two separately.
- I downloaded one public Apple PDF, then deleted it with my source excerpts.
