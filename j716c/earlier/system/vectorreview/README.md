# Review of the colorspace patches

**Later CPU comparison.** The two compiled experiments replace the estimates below. The first optimized ARM variant crashed on a small valid input. The follow-up uses a corrected plane access and a narrower ARM patch. Use the new direct table without blocking as the first private trial. No FFmpeg application or codec ran.

**I could not break either [vectorpath](../vectorpath/README.md) patch. The table patch is the one worth compiling first.** I found no case where patched output differs from FFmpeg 9.0.2 on valid video. The review did find a cost both patches miss, and it reduces the expected gain from the NEON patch.

Everything here is source reading and offline modelling. **Nothing was compiled or timed.** Instruction figures are estimates.

## Findings

1. **PNGs without an sRGB chunk rebuild the gamma tables on every frame.** The filter compares each frame's own tag with Studio's `itrc` override, so they never match. That is 62,184 `pow()` calls per frame on one thread, before the work is split into slices. The table patch adds 65,536 more table entries to each rebuild.
2. **The NEON gain for ProRes was overstated.** The earlier 36 to 19 instructions per pixel mixes two lookup costs, 6 and about 3.7 per sample. With the same cost on both sides it is 36 to 26, or 29 to 19. NEON saves about 10 per pixel. The table patch saves 48 to 55.
3. **Studio never runs the 4:2:0 NEON function.** That function and its two helpers are about 75 of the new header's 256 lines. Leave them out of a first build.
4. **FFmpeg has an older state bug nearby.** Studio cannot reach it, and neither patch changes it. See [below](#an-older-ffmpeg-bug).

## Which jobs benefit

I ran Studio's own planner over 60 combinations of mode, engine, device state and size. This lists the PNG jobs.

| Job | Program | Patches used |
| --- | --- | --- |
| Edit or proxy, Apple encoder ready, output 720p, 1080p or UHD landscape | Private FFmpeg | Table, plus two of the three NEON functions |
| Every other edit or proxy | System FFmpeg | None |
| Every review | System FFmpeg | None |

How often the tables are built in 240 frames depends on the PNG header:

| Header | Now | Table patch | Either fix below |
| --- | ---: | ---: | ---: |
| Has `sRGB`, with or without other chunks | 1 | 1 | 1 |
| Only `gAMA`, only `cHRM`, both, or neither. Needs `--assume-srgb` | 240 | 240 | 1 |

The project's record of Blender 5.2.3 headers includes `sRGB`, so those renders are already fine.

The rebuild matters more once the rest gets faster. This is its estimated share of the filter's elapsed work with four slices, assuming 50 instructions per `pow()`:

| Size | Upstream | Table patch | Both patches |
| --- | ---: | ---: | ---: |
| 720p | 17% | 36–41% | 44–52% |
| 1080p | 9% | 20–24% | 26–32% |
| UHD | 2% | 6–7% | 8–11% |

## Simpler options compared

| Option | Reaches | Verdict |
| --- | --- | --- |
| [Tag frames in Studio](studio-tag.patch), one `setparams` step | Every PNG job, both FFmpeg programs, no new binary | **Do this first.** It only speeds up untagged sequences. |
| [Compare the tag in use](0003-colorspace-keep-tables.patch) inside FFmpeg | Private FFmpeg only | Same effect. Include it if that binary is rebuilt anyway. |
| [One table, few rows](../vectorpath/0001-colorspace-one-table.patch) | Private FFmpeg only | Best candidate for tagged renders. Keep. |
| Put the combined curve in the existing table, saving 128 KB | Private FFmpeg only | **Rejected.** It gives wrong colours if only the primaries change mid-stream. |
| Apply the curve in RGB with stock `lutrgb` | Would reach every job | **Rejected for 8-bit PNGs.** `lutrgb` keeps the input depth, and this swscale has no direct 8-bit to 16-bit RGB path. Pixels would also change. |
| Raise Studio's limit of four filter threads | Every job | Not modelled. Costs CPU time, and does not help the rebuild. |

The Studio change alters tags only. The filter already overrides those tags, so the pixels should be identical. A frame hash should confirm it.

## What I tried to break

| Area | Result |
| --- | --- |
| Number ranges | Five colour matrices, three depths, both ranges. The largest coefficient is 30,825 of 32,767. The largest sum is 613,515,264, under a third of the 32-bit limit. |
| NEON against C | Equal in 60 further matrix, range and width cases. Known limit: samples above 32,767 differ. Studio's 12-bit input stops at 4,095. |
| Crop, flip and padding | 144 comparisons with offset starts, negative line sizes and odd padding. Whole buffers match, so nothing is written outside the picture. |
| Odd sizes | Not reachable. Both Studio and the filter refuse them. |
| Rows per pass | Always even and within 64 KB for widths 16–4096. It is 8 rows at 720p, 4 at 1080p and 2 at UHD. |
| Changing tags | The table patch and the FFmpeg fix pick the same conversion as upstream on every frame of the random sequences. |
| Applying | The table patch and both FFmpeg diffs combine in any order. They also apply to today's FFmpeg master, which has none of these changes. |

The three Studio hardware widths are multiples of 16, so the NEON leftover-column code never runs there. Test it separately.

### An older FFmpeg bug

If `colorspace` first sees frames it can copy, and the transfer tag then changes, the model reaches a function pointer that was never set. That would crash. Changing the matrix or range as well can instead use old coefficients. It needs the same chroma format on both sides. Studio is safe because its formats differ and it fixes every input tag.

[The fix](0004-colorspace-pending-state.patch) is small and clears every failing sequence in the model. It is optional, and the crash itself is unconfirmed.

## Checks to run in C

1. Time `fill_gamma_table` before and after the table patch. **This decides whether the tagging fix matters.** Below about 0.1 ms, ignore it.
2. Time one slice at 1920×270 and 3840×540 for upstream, table only (`-DRGB_BLOCK_BYTES=1073741824`), table with rows, and both patches.
3. Compare NEON with C at widths 16, 26 and 34, with negative line sizes and guard bytes. FFmpeg's `checkasm` only uses width 64 with no padding.
4. Confirm the older bug with two frames, the second with a different transfer tag.

Still needed on the machine: the filter's share of a full export, and frame hashes from both FFmpeg programs. The earlier advice stands. Stop if the filter is under 5% of the export.

I found nothing on this conversion in `summit/mac-reference`, so there is still no Mac comparison.

## Run it again

```sh
cd summit/system/vectorreview
taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IBS tests/test_review.py
```

**All 16 tests pass in about 2 seconds** and print the figures above. [state.py](state.py) is a hand translation of the filter's setup code, tied to the source by exact lines. The pixel tests reuse vectorpath's C runner and NEON model, so a mistake in those could hide here too. Only a compile settles that.

## Scope

Nothing outside this folder was changed, and no patch is applied. I fetched three FFmpeg master files and one commit list, all public text. The files sat briefly in `/tmp`, which is memory-backed, about 62 KB, and were deleted. A few basic commands such as `ls`, `date`, `mkdir` and `rm`, and the writing of these files, ran outside the one-core limit. To undo, delete this folder.
