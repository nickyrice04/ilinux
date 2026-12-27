# Linux graphics and translation on J716c

The optional [current launcher](#installed-for-this-user) uses the newer b1a1667 build. The older d58d619 measurements describe specific tests that matched their reference outputs. I removed that package from the user's path after it failed a wider arithmetic check.

## What ran

The desktop stayed up at 120 Hz. These are off-screen jobs. The tests do not open a game, access a Steam account, capture the desktop or install a display driver. All GPU commands go to the Apple render node. An isolated process with no network and a temporary home gets the signed tools, the checked test and read-only libraries. The Mesa and VKD3D shader caches in these trials start empty for each process.

### Direct3D 12

I used the [VKD3D-Proton source at 91320c71](https://github.com/HansKristian-Work/vkd3d-proton/tree/91320c71a02fcd8852d427c73c8e7cd2351cdb14), version 3.2.0 in the build file. Its [native Linux development build](https://github.com/HansKristian-Work/vkd3d-proton#native-linux-build) can run a Direct3D test on AArch64 without a Windows executable. The compiled libraries remain in the private test directory. [Valve's Proton](https://github.com/ValveSoftware/Proton) includes other components, and Windows game compatibility depends on more than Vulkan features. No Wine prefix, Steam client, DXVK, Proton runtime, anti-cheat, game or presentation path was exercised here. I have no Proton game FPS or macOS game comparison.

I compared the device report against the [upstream Vulkan profiles](https://github.com/HansKristian-Work/vkd3d-proton/blob/91320c71a02fcd8852d427c73c8e7cd2351cdb14/VP_D3D12_VKD3D_PROTON_profile.json). The local test checks API level, extension versions, requested positive features, numeric limits, required flag subsets, queue capabilities and formats. It skips booleans set to false in the reference and records unavailable values separately. It is a screening tool. Full comparison.

| D3D feature level | Checks | Missing | No value reported |
|---|---:|---:|---:|
| 11.0 | 96 | 0 | 0 |
| 11.1 | 98 | 0 | 0 |
| **12.0** | **110** | **0** | **0** |
| 12.1 | 114 | 2 | 0 |
| 12.2 | 160 | 9 | 12 |

The 12.1 gaps were `VK_EXT_conservative_rasterization` and `fragmentShaderPixelInterlock`. At 12.2, more extensions are absent, including `VK_KHR_ray_tracing_pipeline`. I did not override feature reporting. A missing Vulkan feature or an unsupported game requirement cannot be resolved through the CPU frequency limit.

The [pinned checkout](graphics/obtain.py) selects only specified dependencies at the commits referenced by the parent. [Meson and Ninja](graphics/native.py) run without a network or access to user projects. A separate signed Wine vkd3d 1.17 compiler produces a 1,032-byte DirectX shader from local HLSL. The API calls themselves use VKD3D-Proton. I used a typed 32-bit UAV and a descriptor table because this HLSL compiler rejected byte-addressed and structured-buffer loads.

The [test](graphics/pipeline.c) requests feature level 12.0 and checks the Vulkan handle at runtime. It returned **Apple M5 Max (G17C B1)**. The test writes each 32-bit element in each pass, preserves the data dependency between passes with UAV barriers, verifies the completed fence value, checks removal status, reads the result back, verifies every output element against an independent calculation and compares final hashes across the three paths. The CPU reference also steps through the entire recurrence for eight elements. [Measurement and validation](graphics/pipeline.py).

* **Serial** submits a separate command list and waits for each pass.
* **Queued** keeps the list count and waits once after submitting the group.
* **Packed** records the group in a single list and waits once.

This tests where the application waits, a difference isolated in the Mac agent's submission experiments. The shader and graphics API differ from the Mac test. The application controls the boundaries between submissions. Removing a dependency would risk wrong results. See [Microsoft's execution and synchronization documentation](https://learn.microsoft.com/en-us/windows/win32/direct3d12/executing-and-synchronizing-command-lists).


## ARM and x86-64 Linux workloads

The same C file runs one continuously busy integer worker and a periodic task at 120 Hz. It checks periodic completions and CPU checksums. In the mixed version the GPU also runs four dependent operations per tick. The [build script](graphics/build.py) cross-compiles with the same Clang toolchain and changes the instruction target. It uses private x86-64 headers and startup objects from a [verified Debian index](tools/cross.py). [Execution](graphics/ports.py) stays in a disposable home without a network or a user-visible display.

The comparison covers the J716c's own AArch64 code, [Box64 at d58d619](https://github.com/ptitSeb/box64/tree/d58d619) from the signed Omarchy package, and the existing QEMU user-mode translator. I started with two x86 targets because ordinary x86-64 code and the [x86-64-v2 instruction level](https://gcc.gnu.org/onlinedocs/gcc/x86-Options.html) can translate very differently. The “ordered” row is the earlier native Vulkan build used for the long comparison to the Mac.

### Fixed duration with one continuous worker

The table gives medians of four launches per cell. Blocks/s measures the integer worker. Response is the 99th percentile of intended wake time through completion of the separate periodic task. Each launch had eight active seconds and a common 17-second energy window. All **30,720** periodic checks finished on time across the two experiments. Even a translator that completed very little integer work could meet the separate deadline.

| Load | Build and route | Blocks/s | p99 response | 17 s |
|---|---|---:|---:|---:|
| CPU | ARM64 | 29,679 | 0.084 ms | 200.1 J |
| | x86-64-v2 via Box64 | 25,497 | 0.076 ms | 202.7 J |
| | Baseline x86-64 via Box64 | 4,347 | 0.143 ms | 197.0 J |
| | x86-64-v2 via QEMU | 2,197 | 0.157 ms | 185.1 J |
| CPU + GPU | ARM64 | 29,965 | 2.220 ms | 240.1 J |
| | x86-64-v2 via Box64 | 25,291 | 2.338 ms | 242.8 J |
| | Baseline x86-64 via Box64 | 4,406 | 2.265 ms | 239.5 J |
| | Ordered native | 28,485 | 2.268 ms | 236.4 J |

On this integer routine the translated v2 build lost 14.0% of native throughput without GPU work and 15.3% with it. The baseline x86-64 build lost about 85% in both. QEMU consumed fewer joules over 17 seconds but completed much less work. For actual programs prefer an ARM64 build when available. An x86 result depends on the specific code emitted, APIs and dependencies.


### Fixed work with the same x86-64 executable

The [fixed-work runner](graphics/finite.py) uses a different loop mode, with no 120 Hz task or GPU work. It requires an exact checksum of **17,465,344** after 131,072 blocks, checks six intermediate milestones and includes launch overhead. All twelve jobs passed. The x86-64-v2 executable itself is identical between the QEMU and Box64 trials. The ARM64 build uses the same source. Four matched blocks.

| Route | Elapsed | Worker | Finish + 7 s | 82 s |
|---|---:|---:|---:|---:|
| QEMU | 41.890 s | 41.746 s | 638.1 J | 925.4 J |
| Box64 | 5.330 s | 5.195 s | 141.1 J | 745.4 J |
| Native ARM64 | 4.480 s | 4.360 s | 127.8 J | 742.8 J |

Using Box64 in place of QEMU for this program cut elapsed time by 87.3% and energy through recovery by 78.0% in the median pair. Over the same 82 seconds the reduction was 19.5%, including the additional time at idle. These are not the comparative costs of translating a whole Windows application. QEMU remains installed for its existing uses.

### Why I withdrew the first Box64 build

The initial x86-64-v2 check passed on the installed `eyelinux-x64` launcher in isolation. I then found a **silent numerical error in another supported instruction set**, x86-64-v3. I checked the installation hashes and [removed the launcher and all the files I had installed with it](notes/box64-withdrawn.json). The d58d619 build remains only in the private laboratory. The [installer](tools/deliver.py) refuses to install this version again. No interpreter registration or global setting changed. Existing QEMU remains available.

The rejected throughput run stopped on its first v3 result. I wrote a [separate reproducer](graphics/validate_x86.py) that calculates the expected value of each of eight 32-bit reductions in Python. It repeats the 8,192-element, 32-round integer work from the benchmark, masking each operation to 32 bits. The input, expected list and guest binaries are fixed. Results, including rejected cases.

| Execution | Correct checks | Exit code |
|---|---:|---:|
| Linux ARM64, Box64 baseline x86 and Box64 v2 | 8/8 each | 0 |
| Same v3 executable via QEMU | 8/8 | 0 |
| Same v3 via Box64 with its dynamic compiler off | 8/8 | 0 |
| Same v3 via Box64 default, twice | **0/8 each** | **0** |
| Same v3 via four other Box64 configurations | **0/8 each** | **0** |

The first expected value was 2,494,026,416. The wrong value was 1,201,356,273. The incorrect runs agreed with themselves internally, so the separate reference mattered. The [documented options](https://github.com/ptitSeb/box64/blob/d58d619/docs/USAGE.md) tested were the safest profile, smaller compilation blocks, disabling optional host extensions and hiding AVX in CPU feature discovery. A precompiled v3 executable can still contain AVX instructions when a feature query is restricted. Turning the dynamic compiler off fixed this check. The result points to its code generation or execution path. It does not yet identify a specific instruction. The v2 timing reports cover only the programs that produced the right answers. No result from a failed run contributes to those numbers.

### Compiler target

I [rebuilt all three x86 executables](graphics/isa.py) and required each to match the timed binary. The translator advertises SSE4.1, AVX2, v2 and v3 without an override. The compiler output summary counts instructions in the emitted assembly. Baseline x86-64 uses `pmuludq` and more shuffles for this integer multiplication workload. Version 2 uses `pmulld` directly and v3 uses `vpmulld`. Static instruction counts help explain why two builds differ but do not establish a runtime cost for an individual instruction.


## Direct3D submission results

I used all six orders of three policies in each comparison. The arithmetic, data dependencies and output checks stayed fixed within each test. Each “group” below is one complete chain of **six or eight compute passes**, unrelated to a game's frame count. Groups per second measure just the timed loop. Elapsed time includes process startup, creating the device and pipeline, verifying the result and exiting. All 54 launches selected the Apple GPU and met the output checks.

| Fixed work | Submissions | Groups/s | Elapsed | Process CPU time in loop | Finish + 7 s | Equal time |
|---|---|---:|---:|---:|---:|---:|
| 7,600 groups of six | Serial | 1,291 | 6.131 s | 2.279 s | 251.9 J | 285.6 J / 17 s |
| | Queued | 3,971 | 2.119 s | 1.355 s | 139.5 J | 208.0 J / 17 s |
| | Packed | 6,939 | 1.319 s | 0.402 s | 112.3 J | 187.8 J / 17 s |
| 5,850 groups of eight | Serial | 968 | 6.266 s | 2.322 s | 301.0 J | 342.2 J / 18 s |
| | Queued | 3,365 | 1.960 s | 1.407 s | 178.9 J | 257.4 J / 18 s |
| | Packed | 4,786 | 1.442 s | 0.315 s | 155.9 J | 239.3 J / 18 s |

The smaller test updates 262,144 elements per pass and the larger one 1,048,576. Keeping multiple submissions but reducing waits captured much of the benefit. Recording the chain together reduced CPU work further. In paired comparisons, packing the chain saved 78.4% and 76.9% of end-to-end time, with 34.1% and 30.0% less energy over identical time respectively.

### When the frame budget is fixed

I paced 960 groups of eight passes at 120 Hz. This is a better check of efficiency at a desired cadence. A faster throughput test does not imply a user sees more frames. Each group contains 1,048,576 elements per pass.

| Submissions | Checks on time | p99 from scheduled start | Process CPU in loop | 17 s energy |
|---|---:|---:|---:|---:|
| Serial | 5,760 / 5,760 | 3.088 ms | 0.510 s | 193.3 J |
| Queued | 5,760 / 5,760 | 1.398 ms | 0.971 s | 173.0 J |
| Packed | 5,760 / 5,760 | 1.285 ms | 0.292 s | 168.0 J |

The packed path reduced p99 response by 57.4% and used 12.1% less energy over equal time. At this cadence the queued version used more CPU time than serial even though total energy fell. Do not use CPU time as a substitute for system joules. For agents writing a compute loop, keep dependent passes on the GPU, preserve the required barriers, reuse completed work safely and wait at the point the CPU actually needs the result. No shader or application is rewritten automatically.

### Compatibility limits seen in the logs

The first longer run stopped because its diagnostic buffer was too small. I retained up to 64 KiB for the restarted tests and checked the complete logs from all 54 runs. Every process had a fresh temporary home. The informational message about a missing read-only cache was expected and checked by its exact text. No other failure message was accepted. Each launch recorded the same limitations.

* VKD3D-Proton disabled mesh shaders as an Unreal Engine 5 workaround because the required barycentric feature was missing.
* It substituted two formats, for 24-bit depth with stencil and for an alpha-only format. It also flagged a possible inaccuracy in its reported lane count.
* Opening the Windows kernel-mode graphics interface was unimplemented on the native Linux test platform. This test does not use a Windows swapchain.

These details matter even with a complete 12.0 profile match. There is no universal Proton or ray-tracing compatibility claim.

## Does the Linux page size require a reboot?

The running kernel has 16 KiB pages, support for choosing a user page size and no `user4k=on` request. [Aurora's packaging notes](https://github.com/aurora-silicon/alarm-aurora/blob/testing-20261210.1/README.md) describe the separate option for processes that require 4 KiB user pages. I checked whether this was an obstacle for the tested x86 code before considering any system change.

The [ELF comparison](graphics/pages.py) uses the v2 target throughout the translated cases. The linker produced a fixed-address executable with 16 KiB segments, another with 4 KiB segments, and a position-independent executable with 4 KiB segments. I checked every LOAD alignment and the ELF type, then ran the same CPU and CPU + GPU comparisons with four starts per cell.

| Worker | CPU blocks/s | CPU + GPU blocks/s | Mixed p99 | Mixed 17 s |
|---|---:|---:|---:|---:|
| Native ARM64 | 30,341 | 29,796 | 2.035 ms | 240.8 J |
| Box64, fixed 16 KiB | 25,362 | 24,263 | 2.373 ms | 239.3 J |
| Box64, fixed 4 KiB | 25,276 | 24,691 | 2.633 ms | 240.3 J |
| Box64, position independent 4 KiB | 24,947 | 25,333 | 2.501 ms | 242.5 J |

All **30,720 of 30,720** deadlines were met across these tests. Neither 4 KiB layout caused a failure here. Executable alignment and the page size a program assumes for its own mappings are different requirements. This does not qualify software that needs 4 KiB memory protection boundaries. I left the kernel and boot arguments alone.

## Translating Direct3D 12 and the client together

I [cross-compiled the same Linux VKD3D-Proton revision](graphics/crosslib.py) for x86-64-v2, including the D3D12 library. The [second client build](graphics/hybrid.py) checks the original DXBC digest, ELF machine type and linked libraries. It runs that client and library through Box64, which uses the host Vulkan implementation. The native and translated runs use the same shader, device checks and output verification. Each process starts with an empty private home. Both routes use error-level VKD3D diagnostics here. The warning-level compatibility checks above were separate.

### Fixed GPU work

Four matched blocks each compared 3,040 groups of eight passes on 1,048,576 elements. Setup is the initialization timer inside the client. The complete job also includes process and library startup, validation and shutdown. Times in a row are medians, so subtraction need not reproduce another median.

| Route | Submission | Setup | Loop | Groups/s | Complete job | Finish + 7 s | 19 s |
|---|---|---:|---:|---:|---:|---:|---:|
| ARM64 | Serial | 0.186 s | 3.144 s | 967 | 3.348 s | 190.6 J | 266.7 J |
| Box64 | Serial | 0.506 s | 3.173 s | 958 | 4.002 s | 199.0 J | 270.6 J |
| ARM64 | Packed | 0.183 s | 0.636 s | 4,783 | 0.861 s | 114.1 J | 211.3 J |
| Box64 | Packed | 0.494 s | 0.641 s | 4,743 | 1.433 s | 125.3 J | 219.7 J |

The translated packed loop's paired throughput ranged from 1.5% below native to 0.6% above, with a median 1.0% loss. The **whole short job** took 66.4% longer with 9.5% more energy through recovery and 3.2% more over 19 seconds. Longer-running applications can amortize setup. Other programs may do much more work on the CPU between submissions or compile shaders mid-frame. These are isolated compute timings.

### Fixed 120 Hz cadence, both architectures

The paced comparison uses the same GPU passes as the previous table with **960 groups per launch**. There were four launches per row. No deadline was missed by either architecture in these 15,360 checks. A deadline ends 8.33 ms after the intended start. The short-job startup costs above also apply before pacing begins.

| Route | Submission | Loop p99 response | Loop CPU | 18 s |
|---|---|---:|---:|---:|
| ARM64 | Serial | 2.767 ms | 0.515 s | 199.4 J |
| Box64 | Serial | 2.701 ms | 0.532 s | 203.2 J |
| ARM64 | Packed | 1.271 ms | 0.258 s | 177.3 J |
| Box64 | Packed | 1.349 ms | 0.317 s | 177.8 J |

Even with translation, grouping the commands saved 12.3% of equal-time energy and cut the 99th percentile response by 49.4% compared with the translated serial version. This confirms the value of avoiding unnecessary synchronization for this type of GPU job. It does not fix correctness issues in the translator or test an actual game.

## Retesting x86 correctness on a newer revision

I built [upstream revision b1a1667](https://github.com/ptitSeb/box64/tree/b1a16674c2717e300e09dc3f96ae12d2f954ea54) from December 12 in a [private, offline build](graphics/nextbox.py). The source acquisition used a pinned commit, Git object checks and an independent CMake file identity. The isolated build used an ARM64 dynamic compiler with 32-bit support, bundled downloads, tracing and interpreter registration disabled. It built only the `box64` target. The linker warned that a wrapper refers to the C library's legacy `tempnam` function. A source build and a packaged build differ in more than the commit, so no single upstream patch can be credited from this comparison.

The new binary passed all six one-second launches in both orders with the baseline, v2 and v3 executables. I then separated the calculation from threading and all graphics use in a [standalone test](graphics/arithmetic.c). I tested eight seeds, 23 lengths from 1 to 8,192 and six round counts including zero. The [reference](graphics/vectors.py) uses Python integer arithmetic with 32-bit truncation. Each compiled file ran unchanged in each translator. ARM64 produced the same 1,104 answers as Python. A failure of any check prevents an installation of the candidate.

| Compiled guest | QEMU errors | Packaged Box64 errors | New build errors |
|---|---:|---:|---:|
| Baseline x86-64 | 0 | 0 | 0 |
| x86-64-v2 | 0 | 0 | 0 |
| x86-64-v3 | 0 | **432** | 0 |
| v3 with 128-bit vector preference | 0 | 0 | 0 |
| v3 with automatic vectorization off | 0 | 0 | 0 |

Full results and compiler digests. The old translator returned an incorrect answer for every tested length of 64 or more in the ordinary v3 build. This included the zero-round case. The multiple mixing rounds are unnecessary to trigger the problem. That build was the only one listing 256-bit YMM operands. The result narrows the failure to this generated code, without diagnosing a specific instruction. The newer build passed **5,520 of 5,520** guest checks. These exercises are variants of one computation. They do not prove that every program is translated correctly.

### Final checks on the new launcher

I tested the exact [wrapper](tools/eyelinux-x64) and replacement binary through the private [CPU and graphics harness](graphics/release.py). The candidate uses a fresh process and disables Box64's on-disk translation cache. The first comparison repeats the same 131,072 integer blocks as the earlier 82-second QEMU comparison. These **separate** four-block trials use a shorter 21-second window. Only identical windows should be compared for energy. All twelve jobs returned the expected value, 17,465,344.

| CPU | Active blocks/s | Elapsed | Finish + 7 s | 21 s |
|---|---:|---:|---:|---:|
| Native ARM64 | 30,139 | 4.498 s | 129.3 J | 213.0 J |
| x86-64-v2 | 26,131 | 5.181 s | 141.7 J | 220.2 J |
| x86-64-v3 | 25,983 | 5.205 s | 138.6 J | 217.5 J |

The new v2 and v3 paths took a median of 15.7% and 16.0% longer than ARM64 within blocks. The earlier translator comparison with QEMU at 41.89 s used the identical v2 executable but a different session. This does not predict the relative speed of other x86 applications.

The paced comparison packed eight dependent passes into one command list and recorded four starts per architecture. The x86-64 client and x86-64 VKD3D-Proton library together used the new Box64 binary.

| Route | On time | Loop p99 | Complete job | 18 s |
|---|---:|---:|---:|---:|
| Native ARM64 | 3,840 / 3,840 | 1.286 ms | 8.232 s | 174.7 J |
| Translated x86-64 | 3,840 / 3,840 | 1.335 ms | 8.585 s | 176.3 J |

The paired energy difference ranged from −0.8% to +3.6%. There is no consistent energy advantage to translation. ARM64 is the first choice for native apps and agents. The off-screen results give no evidence of a particular game's frame rate.

## Installed for this user

Run `eyelinux-x64 ./program` for a **trusted Linux x86-64** executable with its required libraries available. Native builds are preferable. The launcher runs with ordinary user permissions. It does not provide a sandbox. The isolated benchmark environment was separate. Windows programs need additional compatibility software. No game client, x86 dependency bundle, graphics override, automatic interpreter registration, shell setting or login service was added.

The [installer](tools/deliver.py) replayed the two comparisons before installation, installed and removed a temporary copy, then rechecked both v2 and v3 checksums using the user copy in an isolated environment. It installed the wrapper, translator, license and origin metadata. Receipt. This copy is maintained independently of system updates. No credentials or game accounts were used.

From `~/Projects/eyelinux`, verify it with `python3 -I -B gains/tools/deliver.py verify box`. Remove with `python3 -I -B gains/tools/deliver.py remove box`. The archived `x64` receipt is for the rejected package. Do not use the old package to replace this one.

## OpenGL on the native driver and through Vulkan

[Mesa Zink](https://docs.mesa3d.org/drivers/zink.html) implements the OpenGL interface with Vulkan commands. I tried it in individual child processes with the existing Apple Vulkan driver. The [launcher](graphics/surface.py) checks the hardware renderer and rejects software rendering. It gives each process an empty cache directory. The regular Mesa render string identified Apple M5 Max G17C B1. The other identified Zink on Vulkan 1.4 on the same GPU. The display session and user driver settings were left alone.

The [fixed-work test](graphics/surface.c) reuses the existing OpenGL kernels. After one warmup set the program waits for completion with `glFinish` after each set. The timed loop measures the rate and the p99 duration of a set. Whole-job time and energy include process startup, context setup, warmup, the final readback, verification and exit. The full final 2,592 × 1,458 buffer must have the same hash for both paths. Transfer tests also verify the last payload byte for byte.

* Draws use 350 sets of 10,000 small draws.
* Uploads use 1,080 sets of four 2,048 × 2,048 RGBA8 texture updates with draws.
* Readback uses 2,000 sets of two 2,048 × 1,458 RGBA8 transfers.
* Blended fill uses 2,200 sets of 16 full-size draws.

These commands have different sizes and synchronization from a real game. This test has no window or presentation. The Linux and Mac results of the earlier [timed OpenGL test](../adaptive/RESULTS.md#off-screen-graphics) came from another protocol.

Each comparison has six pairs, with each path going first three times. All 48 launches passed the output checks. Durations in the p99 column are for one set as described above. For a game, a set of draw calls is only one part of a frame.

| Work | Path | Rate | p99 per set | Whole job | Finish + 7 s | 18 s |
|---|---|---:|---:|---:|---:|---:|
| Small draws | Native | 1.079 M/s | 10.32 ms | 3.335 s | 111.2 J | 177.8 J |
| | Zink | 1.391 M/s | 12.56 ms | 2.630 s | 108.2 J | 180.6 J |
| Upload | Native | 24.18 GB/s | 2.89 ms | 3.083 s | 174.3 J | 243.1 J |
| | Zink | 19.88 GB/s | 5.23 ms | 3.791 s | 162.7 J | 225.5 J |
| Readback | Native | 28.61 GB/s | 1.32 ms | 1.738 s | 92.2 J | 172.6 J |
| | Zink | 21.24 GB/s | 1.18 ms | 2.353 s | 145.3 J | 220.9 J |
| Blended fill | Native | 231.65 Gpx/s | 0.286 ms | 0.649 s | 98.2 J | 187.6 J |
| | Zink | 230.95 Gpx/s | 0.291 ms | 0.681 s | 101.9 J | 190.7 J |

* Zink increased the draw rate 28.6% and cut total time 21.1%. Through recovery it saved 3.1%, but at equal time energy went up a median 1.3% and the direction varied. The median set was faster, yet p99 worsened by 13.6–25.8% across all six pairs.
* Texture upload was 17.8% slower on Zink, with 7.1% less equal-time energy. Its p99 rose 81.1%. For readback the p99 improved 10.4%, but rate fell 25.7% and energy over the same period increased 28.0%. For blended fill the rate changed by less than 1% and the complete job took 5.1% longer.
* Keep the native driver. If a specific game spends most of its time issuing many small OpenGL draws, compare `env MESA_LOADER_DRIVER_OVERRIDE=zink ./program` for that launch with a normal launch. Look at presented frame times and errors, especially during uploads. This affects the OpenGL path. A Vulkan game or a Direct3D translation using Vulkan bypasses that layer.
