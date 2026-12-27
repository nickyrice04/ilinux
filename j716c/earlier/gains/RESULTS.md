# What changed on the M5 Max

**Use the Mac normally on Linux.** Automatic scaling is already enabled and does not need a command or timer. I kept adaptive on AC. Raising the daily limit again increased energy for the same work. Repeated builds, foreground work alongside another job and programs that repeatedly synchronize workers benefited from more targeted changes.

[Check the installation](README.md#quick-check-of-the-installed-settings) · [CPU evidence](CPU.md) · [Applications](APPLICATIONS.md) · [Inference](INFERENCE.md) · [Graphics](GRAPHICS.md) · [Desktop](DESKTOP.md) · [Builds](DEVELOPMENT.md) · Next visit

## What 70% means

The measurement is a short **18-thread vector arithmetic loop**, with all 18 CPUs available. Its original inner loop delivered a median 22.81 operations per user cycle under the stock limits and 22.85 on adaptive in the [new instrumented test](CPU.md#how-much-can-better-scheduling-recover). Effective frequency went from 1.98 to 2.88 GHz. The workers were on CPU for 94.4% of the available time on adaptive. At the same rates per cycle and GHz, eliminating every gap would reach about **73.4%** of the Mac reference. Scheduling alone has little room left on this particular calculation.

[The same Mac](CPU.md#direct-comparison-with-the-continuous-mac-worker) ran a sustained one-worker control with the active Super cluster near **4.60 GHz** in High Power. The Linux worker ran at about **3.09 GHz**, delivered 67.9% of the Mac throughput and came within 2% of its work per GHz. The frequency estimates are different kinds of measurement. This strongly implicates clocks, but we lack simultaneous Mac readings for the 18-thread arithmetic test. [Apple describes Automatic as the usual mode](https://support.apple.com/en-us/101613). We have no paired Automatic score.

### Matched measurements from this laptop

These are the [original daily results](../adaptive/RESULTS.md#daily-performance-and-energy), with the owner's Mac runs as the reference. Higher rate is better except for latency. The percentages are specific to each program.

| Work | Linux daily | Mac High Power | Relative speed |
|---|---:|---:|---:|
| 18-thread FMA | 1,129 GFLOP/s | 1,613 GFLOP/s | 70.0% |
| Single-thread FMA | 99.2 GFLOP/s | 122.5 GFLOP/s | 81.0% |
| 18-thread integer mix | 215.8 Gop/s | 259.8 Gop/s | 83.1% |
| 18-thread memory copy | 325.8 GB/s | 344.8 GB/s | 94.5% |
| Branch-heavy sort | 11.19 million/s | 23.25 million/s | 48.1% |
| Pipe round trip | 3.52 µs | 4.08 µs | 116.0% |
| [Qwen4 35B generation](../adaptive/RESULTS.md#confirming-operation-after-installing-automatic-scaling) | 56.94 tokens/s | 70.66 tokens/s | 80.6% |

Repeated arithmetic without the same rest reached 64.9% of the **short** Mac reference. This was a different Linux sequence. The Mac had no equivalent sequence. The trained 35B result uses GPU inference and includes neither model load nor warmup. Brief work, sustained work and waiting for a first token are different experiences. There is no one percentage for this computer.

### How much work did the energy buy?

In the [earlier 30-minute mixed test](../adaptive/RESULTS.md#idle-power-and-automatic-scaling-over-half-an-hour), a Linux worker completed **66.8% as much work per second** and **17.5% more work per system joule** than the Mac worker. The Linux job met all 162,000 off-screen deadlines. The Mac job met 132,941. The Mac completed more CPU work during the allotted time and used more energy to do it. Linux used Vulkan and macOS used Metal. Differences in screens, background jobs, power profiles and telemetry matter. This comparison describes the two setups as measured. It does not establish battery life, visible frame rate or a general advantage for either OS.

## Why the CPU setting stayed the same

* On AC with a lit panel and Balanced selected, the controller can request 3,696 MHz for a single cool thread for up to 2.1 seconds, 2,964 MHz for bursts and 2,652 MHz for sustained parallel work. Linux still selects actual clocks inside these limits. The iLinux manager controls temperature and fans. At idle, on battery and with a blank panel, the [original ceilings](../adaptive/README.md) apply. No new changes to boot, power policy, firmware, fans, display or input devices were needed.
* [Identical fixed arithmetic](CPU.md#doing-the-same-amount-of-work) finished 9.9% sooner on the higher work profile but used 3.4% more system energy over equal time. In the [final six comparisons](CPU.md#can-the-faster-code-pay-for-a-higher-clock), rewriting that loop and distributing work dynamically saved 14.6% of time and 5.2% of equal-time energy at the daily setting. The rewrite plus higher clocks saved 22.9% of time and 2.1% of energy against the original. All six pairs favored both combinations. The rewrite made the saving possible. Its rate cannot replace the original Mac comparison.
* [Blender and Godot](APPLICATIONS.md#does-a-different-automatic-profile-help) finished 25.8% and 19.6% sooner on adaptive than on stock Linux. Energy over 19 seconds increased 5.7% and 8.5%. The higher work profile gained only 0.1% over adaptive on the complete Blender job and used 3.8% more energy. These headless tasks have no matching Mac energy or timing records. They cannot establish interactive editor or gaming parity.

## Changes you can use

* **Builds.** I installed [user-local CMake, Ninja and ccache](DEVELOPMENT.md) with a conservative 2 GB local cache. The actual ggml project discovered it on configuration. The first build plus a clean rebuild took 5.55 s instead of 9.83 s, saving 15% over 29 seconds, with identical archives. A separate cold fill cost 4% extra time. Existing build trees do not automatically change. These local copies are independent of system updates.
* **A heavy job alongside other work.** [`eyelinux-background -- PROGRAM ...`](DESKTOP.md#how-to-use-the-optional-launcher) starts a single lower-priority command. In the repeat comparison, the foreground worker delivered 15% more work and met all 3,840 deadlines. The other job took about 2% longer. Equal-time energy stayed close. The optional command leaves no running service. The session and application CPU weights remain at 100.
* **CPU inference.** In [the generated 1B model](INFERENCE.md#what-actually-happened-in-the-cpu-workers), 15 workers instead of 18 raised throughput from 70 to 166 tokens/s, dropping steps over 20 ms from 303 to zero in 1,280. The 18-worker case also recovered by placing one worker on each core. Either approach saved about 17–18% over the same time. [All 23 paired checks](INFERENCE.md#did-the-simple-choice-hold-across-repeats) of ordinary 15 versus 18 across six series favored 15 on time and both measures of energy. The median job finished 35.2% sooner with 12.7% less energy over equal time. Explicit placement loses on some arithmetic. No global thread settings changed. The [trained 35B client](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) still uses Vulkan.
* **Trusted Linux x86-64 programs.** I installed [`eyelinux-x64`](GRAPHICS.md#installed-for-this-user) using a newer Box64 source build. The packaged version got 432 integer checks wrong and was removed. The replacement passed 5,520 checks plus longer CPU and graphics tests. It completed the same v2 job in 5.18 s, close to native ARM64 at 4.50 s. The existing QEMU took 41.89 s in an earlier series. The optional command is unsandboxed and provides no Windows runtime. Native ARM64 remains preferable.
* **Graphics.** The [Direct3D 12 test](GRAPHICS.md#when-the-frame-budget-is-fixed) verified the output of a real VKD3D-Proton compute path. Combining eight dependent passes into one submission lowered 99th percentile response from 3.09 ms to 1.29 ms and cut equal-time energy by 12%. Applications have to implement this. The driver still lacks two features checked for level 12.1. No game FPS, Windows compatibility, anti-cheat or presentation claim follows from this.

The changes above do not require a Mac visit. The handoff identifies the smallest useful set of next measurements when the owner is already in macOS.

## Did the CPU still respond after hours of use?

Yes. The recorded runs spanned 9 hours 26 minutes including gaps. The two services kept the same process IDs and recorded zero restarts. The [replay](review.py) verified 118 completed directories including 110 with measurement reports, **1,570 job records** and 352,302 observations. These counts include pilot measurements and diagnostic jobs. Ten incomplete directories are listed separately and omitted from the results. During the completed measurements, the highest temperature sample was 69.684 °C and neither fan reported rotation. The power source was AC. The panel stayed at setting 240 and the desktop at 120 Hz.

* Of 1,170 adaptive launches with comparable controller timing records, 1,108 raised and returned their limits. Brief and GPU-heavy jobs do not necessarily need a higher CPU limit.
* I separately counted jobs lasting at least one second and averaging at least four busy CPUs. **All 752 raised and returned their limits.** The first sample with higher limits was a median 0.18 seconds after launch, with 95% observed within 0.37 seconds. The median return to the original limits was 0.29 seconds after exit. The longest observed return was about 0.47 seconds. Sampling was about every 0.09 seconds.
* In 751 of those 752 launches, Linux also reported a frequency above stock and a return below or at stock. In 740 it reported all three groups above stock together at least once. The one exception was a three-second GNU OpenMP preflight. Its 34 samples saw raised limits and no above-stock clock reading. It met all 360 deadlines at 120 Hz. The [measurement method](README.md#what-the-controller-readings-tell-us) distinguishes the reported frequency from the effective clock computed from cycles. In all 16 stock reference runs, the reported frequencies stayed within the stock limits.
* In a six-minute idle check I alternated four 45-second periods at each setting, excluding the first eight seconds of each. Adaptive averaged **8.655 W** and stock **8.604 W** for the lit machine. Differences across adjacent pairs ranged from −0.026 to +0.135 W. The requester consumed 0.75% of one core on adaptive versus 0.03% at stock. Kernel idle time was about 99.1% on both. The difference is small relative to desktop variation. These are on-board system readings, with zero measured battery current. There was no discharge or wall-meter comparison.
* The 26 sensitivity checks kept all observations in the main results. Using only the half of each comparison with lower pre-launch CPU activity, raising the limit alone still cost 4.3% more energy for the calculation. The faster code on adaptive still saved 7.0% in the original code test. The combination in the six-order test still saved 2.0% against the original, while using 3.5% more than the same optimized code on adaptive. The [method](README.md#how-much-does-other-desktop-activity-matter) also checks pre-launch watts and the effect of removing any one pair.

## Verification and limits

The [live check](notes/finished-live.txt) found no setting or tool differences. The [desktop and pointer checks](notes/confirmed-pointer.txt) confirmed reduced sensitivity, a scroll factor of 0.26 and disable-while-typing. I kept the previous reduced motion, stay-awake setting, speaker policy and boot film unchanged. The faint AC buzz and partly played film are still unresolved. Startup after the next natural reboot remains untested.

[Thirteen summary checks](notes/finished-summary-tests.txt), [385 regression checks](notes/confirmed-regression.txt) and the [earlier controller evidence](notes/finished-policy.txt) passed rechecking. The [local model checks](notes/smoke-tests.txt) returned the exact expected answer and stop on Qwen4, plus 20 of 20 matching batched IDs on four generated prompts. These were correctness checks. The trained model speed estimate above remains the previous measured result.
