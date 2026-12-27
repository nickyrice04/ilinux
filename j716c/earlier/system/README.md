# Eyelinux system review · M5 Max · December 22, 2026

[Phone and desktop report](index.html) · [What to try first](NEXT.md) · [Verification and exceptions](VERIFY.md) · [Engineering log](TRACKER.md) · [Apple comparison](CROSSCHECK.md)

**Keep build 58, the current CPU policy, 120 Hz and the existing Qwen provider.** The strongest measured improvement came from removing repeated work in the foreground and getting long dependencies started earlier in the background. The two changes worked together. Nothing from this round was installed on the working desktop. A like-for-like macOS comparison of the whole system remains open.

**Shut down before packing the laptop.** Sleep recovery is unresolved. The [media incident restrictions](../resilience/README.md) remain in force. No device, display or reboot experiment is queued.

## How much faster?

The combined CPU test ran the Python portion of a creative startup workload during a clean C++ build. Four orders rotated all four combinations. Medians for the original and combined cases are below.

| Work on this laptop | Original | Candidate | What it means |
|---|---:|---:|---|
| Foreground interpreter, process start to exit | 430.0 ms | 50.8 ms | 379 ms less waiting for this part of startup |
| Of that, getting code for 116 Blender files | 399.95 ms | 20.52 ms | Source recompilation fell from 116 files to zero |
| Concurrent build | 1.970 s | 1.717 s | 12.8% shorter, also faster in all four command logs |
| Largest sum of memory peaks | 1,200 MiB | 1,105 MiB | Conservative sum across three separate scopes |

All 576 build files matched. Every one of 128 checked caches produced code equal to a fresh compile in Blender’s Python 3.14.10 library. The 120 Hz CPU probe missed no period in 1,920 tries. This was a real CPU and process measurement on AC with synthetic activity. No Blender window, GPU, live keystroke or add-on was involved. Actual time to the first useful frame is still open.

A **separate 90-build trial** found 15.1% shorter builds and 6.3% less mean peak memory at eight jobs with timing priority than at twelve jobs in ordinary order. Simply using eight jobs slowed it down. System energy in equal five-build windows was 262.45 J before and 263.57 J after. That fits the chosen equivalence margin of one joule per build. **No energy saving was established.** A separate timer reproduced the timing result.

### Why leave the build command alone?

* [Relaxing CPU placement](qos/README.md) cut one build from 6.735 to 5.384 s but cost 83 ms across six foreground checks. Ordering work avoided most of that tradeoff. Using all cores or aiming for 100% utilization is a poor substitute for measuring useful work, foreground delays and energy together.
* Compiler cache hits can hide the cost of a long job. When the hit set changes, priority can **slow** the build. Independent durations help for stable, known cold work. Keep this opt-in.
* A stock Ninja pool reserving one slot for the executable’s input saved 18.94% elapsed and 5.23% mean peak memory versus ordinary eight-way compilation. It was slower than using twelve jobs. Choose by project and memory budget. Those gains apply to Ninja’s own C++ build.
* For the libinput C test program, ordinary twelve-job scheduling finished first in all eight blocks. It took 670.0 ms versus 791.2 ms with eight jobs and a timing file. The faster build used 70 MiB more peak memory on average. All 1,504 outputs matched. At eight jobs, sorting the input list and changing the scheduler finished within 0.5% of one another. Keep the job count and ordering specific to the project.

## What to test first

1. **Get the daily health check right.** The candidate eliminates redundant hashing inside one verification, distinguishes low RAM from low shared space and checks two microphone setup links. Median elapsed fell from 73.94 to 40.31 ms on 128 generated files. The real manifests suggest about 7.26 GB of hashing avoided. The side-by-side device comparison caught missing, swapped and replaced targets in a private test. Confirm both the result and actual saving on 58. Pair it with the reviewed Eyelinux window. The existing project executable is older. Three independent builds agreed, and 24 simulated interruptions recovered.
2. **Measure the first useful Blender frame.** Use the recoverable package in a new private copy. An earlier proposal could fail to restore the same bytes on recompilation. Saving the original compressed bytes sidesteps that problem. Check file handlers separately, including relative names and browser downloads.
3. **Test full screen and docks.** The window fix passed 50/50 carry tests and 41/42 cross-display checks. The display watcher cut CPU time per scripted dock poll by 68–70% and retained the two-second recovery interval. There is no demonstrated battery saving. Use the reversible trial before touching the active layout.
4. **Review what can interrupt a call or a session.** Retain the live defaults while checking the keyboard, share picker and headset switch. The scenarios below show why these take priority over additional tuning.

## Findings by subsystem

| Area | What the evidence supports | What is still open |
|---|---|---|
| Desktop stability | The compiled keyboard paths went from 24 to 48 correctly ordered layout changes out of 48. First-key errors fell from 18 to zero. Seven changes include recovery after failed shared-file setup. | Full compositor build, input methods and nested-session checks. No live stress. |
| Calls and sharing | The portal fixture went from five unintended window choices to zero by asking again. In private audio graphs a tone reached an alternate output in 12 of 12 switches with a 60–300 ms gap, then zero with a short hold. | A true disconnect can still move sound. Compare strict pinning on a real device. Use a disposable window when testing sharing. |
| Microphone | The installed service found the old card on 58. The [79 visit](micpath/README.md) logged a 20-second search and no microphone. Its driver changed the card name. | Review the audio set before 79. A setup link cannot establish that the app records. Keep the speaker guard. |
| Display and input | The private test display drifted. Build 80 and later already changed the presentation clock. [Palm reporting](inputpath/README.md) improved from 71 in a driver replay. | No panel stutter diagnosis yet. Do the attended timing test after the noon reservation, then consider a driver change. [Color](colour/README.md) and [battery](panel/README.md) need direct readings. |
| Graphics | A small coverage fix matched the Vulkan builder on 303/303 shader endings, up from 287. Affected CPU compile time fell 24.2%. 23 variants compiled to objects. | No GPU image, frame-rate or stability claim. Keep Zink. Try 0008 first in isolation. |
| Movies | Combined stop and save work left zero of five mock writers running. A color conversion slice took 1.04 ms versus 6.92 ms in one case. | No codec, power-cut or full export result. Check the filter's share first. [Export and Filter](filterqual/README.md) need separate qualification. |
| Storage and memory | [Source comparison](syncpath/README.md) explains why plain Mac fsync is an unfair durability comparison. [The memory study](memoryreview/README.md) identifies a gap in the browser's response to pressure. | Leave durability intact. No drive-flush or real tab-discard improvement measured. |
| Wireless and peripherals | [Roaming policy](wireless/README.md), [first camera stream](cameraorder/README.md) and dock detection expose cases where an apparently healthy driver can fail the user's task. | Use a real access point change, first strict 720p request and dock with data plus display. Three USB-C ports and MagSafe. |

## Local assistance

The [earlier long prompt](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/million/review.json) reached first visible output in 43.15 seconds for 33,281 synthetic tokens. At least 23.47 seconds were guard waits. Keep those waits visible when comparing user experience. Selected attention rows through 1,048,576 positions do **not** establish a usable million-token prompt. The installed context remains 32,768. The [pending ring](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/dsh-ui/pending/README.md) addresses the period before DSH reports usage. The [configured capacity](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/dsh-ui/README.md) is already present in the profile.

* The cache experiment cut the median time spent moving one layer’s history after the first 16K from 96.34 ms to 35.39–36.04 ms with the 33,281 + 6 shape. The selector study independently reduced modeled score reads. Preserve BF16. There is no measured GPU token-rate improvement from either change.
* The power handoff went from 100.4 ms to 49.2 ms with a fresh watcher and already stable limits. The earlier watcher alone took 484.5 ms. This controls one part of cold startup, separate from the long prompt's in-run guard waits.
* The [video](video-review/README.md) reports 220 versus 628 seconds for 30 summaries on a modified M3 Air. That is encouraging for repeated summarization with a small compatible model. The Linux simulation left as little as 1.42 µs per tile and lost to CPU in two cases before charging any device time. Favor larger resident blocks, after a [single-program device check](accelerator/README.md). Host validation already dropped from 2.111 to 0.122 ms for a 4,128,768-byte case in the CPU lab. Keep Qwen on the working GPU route.

## Where Apple helped

Both [Apple restore references](../mac-reference/README.md) were usable from Linux. They cover the board, kernel collection and selected firmware. The [local tool check](tools/README.md) succeeded via Craft Anything's local stdio process from both Codex and Opus. Neither tool picker exposed it directly. REA was unavailable. No macOS disk or private cloud upload is required for these questions.

The new cross-build study resolved two previously unnamed scheduling destinations. Both builds have a path to request preferred CPU clusters by thread group. The Linux foreground measurements settled which implementation to keep here. Idle and timer call counts matched, as did eight display relationships. A renamed storage helper remained reachable from both paths. Static analysis cannot show which branches executed, establish timing or recreate the original source.

For a later Mac comparison, prioritize matched foreground latency, work per joule, equivalent local model versions, actual GPU submission timing and idle battery draw. The [earlier Mac run](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/power-audit/README.md) used High Power. Its Linux counterparts did not record a profile. [Fan silence](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/fan-audit/README.md) cannot establish low GPU use. The evidence supports specific Linux improvements. It does not establish whole-machine parity.

[One offline review command](VERIFY.md#one-command-to-check-this-review) · [Method](PLAN.md) · [Source map](CROSSCHECK.md) · [Next visit](NEXT.md) · [Lab and worker disclosures](VERIFY.md)
