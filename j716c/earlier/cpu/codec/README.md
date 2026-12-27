# Native x264 option for this Linux installation

Run `eyelinux-ffmpeg` in place of `ffmpeg` when using the CPU encoder `-c:v libx264`. Use `eyelinux-ffmpeg --check` to verify the current files. The command accepts the ordinary FFmpeg options. A generated-input example that writes only a hash follows.

```bash
eyelinux-ffmpeg -nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 \
  -frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 \
  -f hash -hash sha256 -
```

The original `/usr/bin/ffmpeg`, its default library, the package manager and boot settings are untouched. [The launcher](ffmpeg.py) uses the system dynamic loader to select one local library for this process. It checks the private and system files and refuses a custom loader environment or a root invocation. No system-wide library path, aliases, log-in commands, model settings or other encoder defaults change. If the underlying installation changes, use `/usr/bin/ffmpeg` until a new build is reviewed and retested.

## Leaving capacity for other apps

Use `eyelinux-ffmpeg --efficient` with your usual FFmpeg arguments for background x264 work. Put the option first. This mode runs the same private encoder on CPUs 0–11, leaving the six fastest CPUs available for other tasks. It only narrows an inherited CPU assignment. The change lasts for this process and its children. Without the flag the command keeps all available cores, which is faster on these clips. The normal system `ffmpeg` command remains unchanged.

```sh
eyelinux-ffmpeg --efficient --check
eyelinux-ffmpeg --efficient -nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 \
  -frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 \
  -f hash -hash sha256 -
```

Across two AC comparisons with [automatic CPU scaling](../../adaptive/RESULTS.md#reserving-the-six-fastest-cores-for-other-apps), this used about 4–5% less equal-time energy than the private encoder using all CPUs and took about 10–11% longer. Compared with the original system encoder at stock CPU limits, it finished about 16–17% sooner on both tests. Equal-time differences from stock were small. The installed option and the regular command matched the system encoder on all 14 additional format checks. This does not guarantee identical results on other clips. Other codecs and battery power were not tested with this option.

To remove only the flag and restore the previous launcher, run `python3 -I -B ~/Projects/eyelinux/adaptive/x264/option.py remove`. The original private library stays in place. The stock-limit results below were recorded before the change in CPU policy.

## What changed

The private build uses the installed x264 revision [b35605a](https://github.com/mirror/x264/commit/b35605ace3ddf7c1a5d67a2eb553f034aef41d55). The checkout was fetched from VideoLAN. Its full Git object ID and the installed public API header were verified. The shallow checkout omits revision counts, so the build uses the distribution's generated `x264_config.h`, including the original revision identifier, after checking the public feature settings. The runtime's version string therefore matches the system build. Use the file hash and `--check` to distinguish them. No video packets were removed, altered or exempted from the hash check.

The [build recipe](build.sh) targets GCC's native Apple M5, keeps the existing AArch64 assembly path and uses link-time optimization. It re-enables compiler vectorization in C after configure disabled it. The best candidate retains support for all the bit depths and chroma formats in the package. The six short candidates also included profile-guided builds trained on a separate set of small generated clips. All six matched the system output on the short selection test. Only the selected vectorized LTO build was used in the full comparison.

| 2,400 frames at stock limits | System codec | Local codec |
|---|---:|---:|
| Median time | 14.609 s | 14.266 s |
| System energy through output and 7 s recovery | 637.39 J | 614.35 J |
| System energy over the same 24 s | 678.70 J | 661.38 J |

In the eight alternating full tests, the local build was faster and used less energy through recovery in all four adjacent pairs. It also consumed less over 24 seconds in three pairs. Every full result had the same SHA-256 digest as the earlier Linux encoder. The 2.3% time reduction and 2.6% lower equal-time energy are small on a live desktop. Their magnitude may change on a different clip. All six additional format tests matched too, including 10-bit 4:2:0 and 8-bit 4:2:2 and 4:4:4. This does not guarantee bitwise agreement for every source or configuration.

In an independent eight-run comparison the installed command and the system program each encoded the earlier 1,440-frame Linux quality workload four times. This test uses 10 Mb/s rate control, GOP 30, no B frames and raw H.264 output. It hashes the complete file after the energy window and then removes it. Each result matched the prior Linux reference stream, including metadata, byte for byte. The installed command took 6.684 versus 6.906 seconds. System energy through the output and a four-second tail was 321.45 versus 338.57 J. Over 12 seconds it was 344.78 versus 358.67 J. The new build was faster in all four pairs, with both energy measures lower in three pairs. This trial uses the same generated source family with different encode parameters. The Mac's background-priority test and the Linux test differ in desktop conditions and bitstream bytes, so the comparison here is between the two Linux commands.

### Longer exports on the automatic CPU profile

On the final `adaptive` profile with `short` timing, [four paired sets of six exports](../../adaptive/RESULTS.md#six-exports-with-the-efficient-encoder) compared this user's `eyelinux-ffmpeg --efficient` with system FFmpeg at stock. Six exports took 73.60 vs 89.32 seconds. Energy through seven seconds of recovery fell 9.0% and energy over 109 seconds fell 2.2%. All 48 packet hashes matched. The plain system program with automatic scaling finished its six exports in about 68 seconds in a separate test. The efficient option is useful when saving energy or sharing the machine matters more than the shortest total time.

## Recheck, source and removal

```bash
cd ~/Projects/eyelinux/cpu/codec
python3 -I -B check.py
python3 -I -B replay.py report ../runs/xmeasure-r0l4vm5q
python3 -I -B transfer.py ../runs/xholdout-84mlgmn0
```

The upstream source, license and out-of-tree builds are under the path in [folder](folder). The local copy used by the command is selected/libx264.so.165. No files were uploaded. For a new build, use a fresh private build directory and a clean upstream checkout of the exact Git revision in `build.sh`. In a separate copy of this recipe point `folder` to that directory, with the checkout in `upstream`. Run `python3 -I -B build.py vec-lto`. The script checks for an unchanged tree, a matching public header, correct runtime library resolution and a non-executable stack. Use `python3 -I -B replay.py measure vec-lto` for a new stock comparison. Review new digests before selecting a build. Never install this private build over a system package.

To remove the optional command, verify `readlink ~/.local/bin/eyelinux-ffmpeg` points here and remove just that symlink. The original FFmpeg command remains available throughout.
