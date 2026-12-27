# CPU media loops on 58

**Later CPU comparison.** The two compiled experiments replace the estimates below. The first optimized ARM variant crashed on a small valid input. The follow-up uses a corrected plane access and a narrower ARM patch. Use the new direct table without blocking as the first private trial. No FFmpeg application or codec ran.

**The best remaining userspace CPU target I found is FFmpeg's `colorspace` filter.** Studio runs it on every frame of a finished PNG render. In the project's own build, about four fifths of its instructions per pixel for 10-bit ProRes go to two scalar table lookups. Those two lookups can be one. The [first patch](0001-colorspace-one-table.patch) does that and works on a few rows at a time. The [second](0002-colorspace-neon.patch) adds NEON versions of the three conversions Studio's formats select.

**Nothing here has been compiled or timed.** Offline tests show the same output as FFmpeg's C code. The speed figures below are instruction counts and estimates. The share of a real Studio export spent in this filter is unknown, and that should be measured before anyone adopts this.

## What the Mac gaps are made of

Most of the archived CPU gap is clock speed or test setup. Ratios are Linux relative to the same Mac.

| Result | Reading | Class |
| --- | --- | --- |
| [One-thread arithmetic](../../cpu/RESULTS.md#why-the-mac-comparison-came-out-at-49), 27.57 and 27.37 GFLOP/s per estimated GHz | Work per clock matches. Linux ran at 1.95 GHz against 4.48 GHz. | Clock policy |
| [18-thread arithmetic](../../adaptive/RESULTS.md#the-original-arithmetic-test), 70.0% on the daily profile | Follows the clock ceilings. The Mac's all-core clock was not recorded, so the remainder cannot be divided further. | Mostly clock policy, part unknown |
| [One-thread copy at stock](../../adaptive/RESULTS.md#single-core-memory-code), 56.10 GB/s, and Mac 133.23 GB/s | My division gives about 28.3 and 29.8 bytes per clock. The Mac figure is one run and its clock comes from another test. | Mostly clock policy |
| The same loop with paired NEON and non-temporal hints, 69.62 GB/s at stock | 24% faster copy at the same ceiling. A real work-rate gain, for long separate arrays only. | Genuine, no application uses it |
| [Six-thread copy](../../adaptive/RESULTS.md#spreading-six-workers-across-the-chip), 44.6% | Over five of the six workers shared one cluster. Two per cluster reached about 90%. That mask slowed integer work by 13.8% and CPU inference by 15.8%. | Placement |
| [Quicksort](../../adaptive/RESULTS.md#compiler-comparison), 48.1% | GCC gave 11.87 million values/s on Linux. Clang gave 16.37–16.48 from the same source. The Mac used Clang. | Compiler, then clock |
| x264, 35.71 s on the Mac | The Mac process ran in a low-priority class and its packets differed. The source file says not to rank it against Linux. | Not comparable |
| [Parent PID call](../../adaptive/RESULTS.md#where-the-gap-varies), 44.6% | Kernel entry cost. | Genuine, not userspace |
| Pipe round trip, 116.0% | Linux is faster. | No gap |

I found no `-ffast-math` in the CPU benchmark builds I searched. Three averages need care:

- The Mac memory results are single runs. Linux has several.
- One-thread arithmetic had a median of 110.54 GFLOP/s in one session and 99.17 in the next. The 81.0% figure pools both.
- Programs that choose their own loop count record different parts of the clock ramp. Use fixed work.

[THERMALS.md](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/THERMALS.md) and [NEON.md](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/NEON.md) mainly cover fans, graphics and model work. I found no other CPU media loop in them.

## Where cycles are still wasted

| Routine | Evidence | Decision |
| --- | --- | --- |
| FFmpeg `colorspace` | Two scalar lookups per colour sample, whole-slice passes, one fully scalar conversion | **Chosen** |
| ProRes driver bridge, pack and unpack | Already vectorized, 6 and 8 instructions per vector step. An earlier P210 variant showed no advantage. | Leave |
| `swscale` to planar 10-bit | Already NEON | Leave |
| `swscale` to P010-style output | Scalar C | No local user found |
| PNG row filters | Already NEON | Leave |
| x264 | Mostly assembly. The private build gained 2–3%. | Leave |
| Long array copies | The 24% gain above | No local application to apply it to |

### Counts from the existing build

[loopscan.py](loopscan.py) reads the project's compiled objects (GCC 16.1.1, `-O3`) without running them. These are exact counts of loop instructions. They are not timings.

| Loop | Instructions per pixel | Form |
| --- | ---: | --- |
| `yuv2rgb_444p12_c` | 9.5 | Vector |
| Two table passes over three channels | 66 | Scalar |
| `rgb2yuv_422p10_c`, ProRes | 8.1 | Vector |
| `rgb2yuv_420p8_c`, review files | 26 | Scalar |

The lookups are 79% of the 4:2:2 total and 65% of the 4:2:0 total. My first guess, that the missing NEON was the main cost, was wrong for ProRes. GCC already vectorizes both of its conversions.

## The candidate and the alternative

**Candidate: one table, few rows.** With the same primaries on both sides, nothing happens between the two lookups. The patch stores their exact composition for all 65,536 sample values, which also removes the clipping step. It then takes a few rows through all three stages before moving on. That is 4 rows at 1080p and 2 at UHD. Different primaries keep both tables, and error-diffusion dithering keeps one full pass. It adds 128 KB per filter instance.

**Alternative: add NEON.** This matters most for 4:2:0, where the C code is scalar. Leftover columns go to the C function. It is independent of the first patch.

| Version | 4:2:2 10-bit | 4:2:0 8-bit | Basis |
| --- | ---: | ---: | --- |
| Upstream | 84 | 102 | Counted |
| Table patch | about 36 | about 54 | Estimated from a similar GCC loop at 6 per sample |
| Both patches | about 19 | about 18 | Hand count of the new code |

These are instructions per pixel. Table loads can take longer than arithmetic, so do not read them as speedups. For UHD 4:2:2, the upstream passes touch about 382 MB per frame. With row blocks that falls to about 83 MB plus a small reused buffer. This is also an estimate, and caches may already absorb part of it.

### Compared with Apple and upstream

- Apple documents [`vImageLookupTable_Planar16`](https://developer.apple.com/documentation/accelerate/vimagelookuptable_planar16(_:_:_:_:)), a single 65,536-entry table, and internal tiling that callers can turn off with [`kvImageDoNotTile`](https://developer.apple.com/documentation/accelerate/kvimagedonottile). The candidate uses the same two ideas. We have no Mac timing for this conversion, so there is no parity claim.
- FFmpeg master had neither change when I compared it today. Its x86 build has SSE2 versions of these conversions. AArch64 has none.

## What was tested

```sh
cd summit/system/vectorpath
taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IBS tests/test_colorspace.py
```

**All 16 tests pass in 3.4 seconds.** They translate the needed C into Python and model each NEON instruction used. They read the FFmpeg 9.0.2 source in `parity/bin/apr-build` and change nothing there.

- The single table equals the two lookups for every 16-bit value. This covers sRGB to Rec.709 in both clip modes and one other pair of curves.
- NEON equals C for widths 1–19, 31–33 and 48, for 1–3 rows, and with the coefficients in FFmpeg's own test.
- The whole filter gives identical output with one to three jobs, four block sizes, 4:2:0 input, and matching or different primaries.
- Colours are within 1.5 ten-bit codes of a separate floating-point calculation.
- The patches apply and reverse in either order and refuse a second application.
- Deliberate mistakes in both patches are caught.

### What failed or stayed open

- One deliberate mistake, rounding a chroma average twice, first went unnoticed because it rarely changes an 8-bit result. A direct check of the averages now covers it. The candidate itself was not at fault.
- NEON matches C for valid 12-bit input and up to 32,767. Above that they differ, as the test records. A `yuv444p12` buffer should never hold such values. This is one reason to use clean generated frames.
- FFmpeg treats values slightly below black oddly when converting to linear light. I kept that behaviour so output stays identical.
- The Python model could share a misunderstanding of an instruction with the patch. Only a real compile and FFmpeg's own checker can rule that out.

## Physical checks still needed

1. **Measure the share first.** Run a Studio PNG export of at least 240 frames at 1080p and UHD, and find the share of CPU time in `convert`, `yuv2rgb` and `rgb2yuv`. **Stop if it is under 5%.** PNG decompression may well dominate. Saved PNG tests have only four 720p frames, too short to tell.
2. **Build privately.** Copy the FFmpeg tree, apply the patches with `patch -p1`, rebuild `vf_colorspace.o` and `colorspacedsp.o`, and link a separate binary. Leave the installed one alone. Make four versions:
   - upstream
   - table only, with `-DRGB_BLOCK_BYTES=1073741824` to keep whole-slice passes
   - table and rows
   - table, rows and NEON
3. **Check correctness.** Run `checkasm --test=vf_colorspace` on the NEON version. Then compare `framehash` output for all four versions with Studio's exact filter options and both output formats. Reject any mismatch.
4. **Time the filter.** Generate eight `yuv444p12le` frames in memory, loop them a fixed number of times through `colorspace` to the null output, and subtract a run without the filter. Use one and four filter threads. Balance the order over at least eight groups. Hold the CPU profile and affinity constant, and record clocks and system energy. Cap memory and keep files off `/dev/shm`, as the [incident notes](../../resilience/README.md) advise.
5. **Repeat the full export.** Keep the simplest version within noise of the fastest. I suggest requiring at least 3% off total time with identical frames.

Adoption is a separate decision. Studio [pins the private FFmpeg by digest](https://github.com/nickyrice04/eyelinux/blob/main/apps/media/runtime.py), so a new binary needs a new pin. Only Apple ProRes `edit` and `proxy` jobs use that binary. Reviews and CPU jobs use the system FFmpeg, so **the 4:2:0 NEON code would not reach them today**. Shots has its own colour converter and is unaffected.

## Provenance and limits

The patches are for FFmpeg 9.0.2 and carry its LGPL 2.1+ licence. They were checked against these files:

| File in `libavfilter` | SHA-256 |
| --- | --- |
| `vf_colorspace.c` | `85e26b57ebd0baa33fe11ed43846ca8f47c9f2ee03eebbe0fea6c8931c89ba06` |
| `colorspacedsp.c` | `26cb11d2dc66f096dc3d165b69a0e4466922c962394acbf276aaf462a8dd3d08` |
| `colorspacedsp_template.c` | `41e7decba7082fd0afea95adce4ed4d0301423dcb1ac884ddaa706ea090d6099` |

To undo, reverse the patches with `patch -R -p1` in the private copy, or delete this folder. Nothing outside it depends on it.

I did not inspect the installed FFmpeg, start any program under test, or touch a device, setting or service. Python, the tests and downloads ran inside the one-core limit. A few basic file commands such as `grep`, `ls` and `diff` ran outside it.
