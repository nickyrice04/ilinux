# Mac references for Eyelinux on J716c

**Start in Linux.** Apple’s restore packages give us the kernel, many drivers, the board description and selected firmware. The two private reference directories occupy 139 MiB combined. The full packages would occupy 42.25 GiB. No restart, personal disk image or cloud upload is needed to use these references.

[Component IDs by build](coverage.json) · [Apple package URLs, selected paths and hashes](catalog.json) · Previous Mac files · MLX packages

## Which Mac is this?

The running Linux device tree reports `apple,j716c` and `apple,t6050`. Both Apple device trees contain `Mac17,6`, `J716cAP` and `t6050`. The restore map gives board ID 14, and the three install variants agree on all selected components. This is the [16-inch M5 Max](https://asahilinux.org/docs/hw/devices/device-list/). The two packages answer different questions.

| Reference | What ties it to this machine | Limit |
| --- | --- | --- |
| [macOS 26.6.2, 25G83](https://ipsw.me/download/Mac17,6/25G83/) · 365 kernel collection entries · XNU 12377.161.14~5 | Recorded in `~/eyelinux/benchmarks/results/macos-2026-12-11-eyelinux/README.md`. All nine archived Mac kernel extensions match entries by Mach-O UUID. | The five archived user-space images sit outside this check. A matching UUID establishes a build identity, not byte equality after extraction. |
| [macOS 27.2, 26B123](https://ipsw.me/download/Mac17,6/26B123/) · 369 entries · XNU 13432.41.4~25 | The H17 Neural Engine firmware code matches the saved Linux preflight. None of the nine archived driver UUIDs match this build. | One firmware match does not identify the installed macOS release, other firmware or which drivers were active. |

The ANE check follows the Linux driver’s definition. It hashes a scratch copy of the firmware code segment with the two loader-populated environment fields treated as zeroes. The resulting 26B123 SHA-256 starts with `9f3cc82b` and matches the full saved digest. The 25G83 result starts with `e619b74d`. The original files stay unchanged. This establishes a useful control for studying host scheduling. It says nothing about whether an operation ran on the accelerator.

## What we can actually compare

A restore collection is a set of possible components. Only a running system can establish which component handled a particular operation. Firmware runs on a device processor. Host drivers, application frameworks and application code each answer different questions.

| Area | Already here on Linux | Smallest useful missing evidence |
| --- | --- | --- |
| CPU, idle, heat and fans | XNU, AppleT6050CLPC, AppleT6050PMGR, ApplePMGR, ApplePMP, power-management firmware, prior powerd and thermalmonitord files. Compare [the CPU requester and placement tests](../cpu-december-21/README.md). | Requested and effective priority, core residency, temperature, foreground latency and total energy under the same background load. |
| Graphics, [Metal](https://developer.apple.com/metal/) and desktop | AGXG17X, IOGPUFamily, both G17X firmware files per build and an archived AGXMetalG17X user driver. Prior analysis found a possible way to combine compute passes. | Metal.framework, the user-side IOGPU library, compiler and WindowServer are separate. For submission delays, first time a known command sequence. For a stutter, time presentation and identify the active compositor path. |
| Neural Engine | AppleT6050ANEHAL, AppleH16ANEInterface, AppleANELoadBalancer, H17 firmware and a previous aned executable. See [Linux device support](../ane/README.md). | [Core ML](https://developer.apple.com/documentation/coreml) can distribute work across several processors. Record the compute plan and actual device activity for one checked operation. Obtain the relevant compiler or runtime image only if its role is unresolved. |
| MLX and Qwen | [MLX source](https://github.com/ml-explore/mlx) and separately distributed [Metal packages](https://pypi.org/project/mlx-metal/0.32.3/). Both local archives verified, including libmlx and the compiled shader collections. The saved Mac library matches 0.32.2. The benchmark used 0.32.3. | Match loaded libraries and selected kernels. Measure cold start, first visible answer, sustained rate and completion time. A browser alone does not establish where inference ran. |
| Display, suspend and hotplug | DCP, display pipeline, Type-C and related drivers. Compare [display power evidence](../sleep/external/EXTERNAL.md) and [sleep findings](../sleep/FINDINGS.md). | A timestamped sequence through sleep and wake, or an isolated external-display event. Reading a Mac driver cannot locate a stalled Linux callback. |
| Video, camera and audio | AppleAVD, AppleAVE2, AppleH16CameraInterface and audio families. AVE and scaler firmware are cached. The camera firmware path is indexed. | Identify the actual VideoToolbox decoder, camera plug-in or audio route. Cross-check [media evidence](../bridge79/media/README.md) and [audio results](../sound/README.md). |
| Storage, Wi-Fi and input | IONVMeFamily, PCIe, IO80211Family and multitouch drivers. Wireless firmware is indexed. | Pair a small operation with completion, idle and wake timings. Use [Linux I/O checks](../bridge79/io/README.md) and [Wi-Fi replay](../sleep/wlan/WLAN.md) before changing policy. |

**Display exception.** The raw SHA-384 of the 25G83 file named by `Ap,DCP2` began with `c886ec40`, while the board manifest entry began with `14255e45`. The ZIP CRC passed. The reason for this difference remains unresolved. Both display firmware entries are index-only. The three previously archived display driver UUIDs independently match 25G83.

## How to fill a gap

1. Check for actual source first. Apple publishes [XNU](https://github.com/apple-oss-distributions/xnu) and [PowerManagement](https://github.com/apple-oss-distributions/PowerManagement). The exact XNU tags for these two builds were absent from the public repository when checked on December 22. Keep nearby code explicitly versioned. Use the [matching MLX release](https://github.com/ml-explore/mlx/releases/tag/v0.32.3) for the December benchmark.
2. Look up the kernel component or firmware in the two indexes above. The kernel collections already contain the indexed machine code. The IDs and names are metadata. Decompilation can recover approximate control flow and suggest tests. Optimized code generally loses comments, names, types and source structure.
3. For user-space gaps, the full operating system and its supplemental system images are separate archive members. There is no standalone Metal.framework, Core ML, WindowServer or MLX package in either outer ZIP directory. [Apple explains the shared library cache](https://developer.apple.com/forums/thread/842864). Copying a framework directory alone may yield mostly resources. First identify the loaded image, architecture, UUID, OS build and the question it would settle.
4. On the next natural macOS visit, record `sw_vers -productVersion`, `sw_vers -buildVersion` and `sysctl -n hw.model`. If a particular standalone file is needed, copy that system file and its SHA-256 to a private removable drive, then check the hash from Linux. For a cache-only image, prefer a targeted timing or loaded-image report first. If a cloud transfer is necessary, keep the selection small and encrypt it locally before uploading. No home directory, user chat, volume clone or boot-partition changes are needed. The [existing visit checklist](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/MAC.md) covers measurements.

## First comparison to make

Start with foreground responsiveness during background work. On this same Mac, the previous single-thread arithmetic test produced 125.4–125.6 GFLOP/s at requested interactive priority and 32.7–33.1 in the background class. Those were isolated tests in High Power mode. They do not settle how two tasks compete, or how much energy either costs.

Check the two versions of the priority and power-management paths against [Linux placement](../cpu-december-21/placement) and the CPU requester. Then use the same fixed background job with a foreground desktop action and a short local assistant request. Compare the slowest 5% of interactions, missed frames, first visible text, time to finish both jobs and joules over a common window. Record mode, temperature and workload versions. Include the ordinary Linux scheduler as a control. Remove a custom rule if it adds cost without improving those outcomes. Keep thermal protection and recovery independent of scheduling experiments.

## Reproduce from the project root

The check is offline by default. The two JSON outputs contain metadata only. The private copies under `~/eyelinux/build/astra-lab/{25G83,26B123}-J716c/` are read-only and Git-ignored. Python uses the installed Linux liblzfse to expand two size-capped files in memory per build. No Apple code is loaded for execution.

```bash
cd summit/mac-reference
set -o pipefail
reference_check() {
    taskset -c 1 nice -n 19 prlimit --as=335544320 --cpu=15 --core=0 --fsize=33554432 -- python3 -IBS "$@"
}
reference_check catalog.py | cmp - catalog.json
reference_check coverage.py | cmp - coverage.json
reference_check test_reference.py
```

If a private member is missing, `reference_check catalog.py --fetch` downloads missing entries only, using HTTPS byte ranges against Apple’s CDN. It needs the existing owner-only astra-lab directory. The ZIP directory and three metadata files per release are pinned to the bytes observed from Apple. The manifest supplies the SHA-384 for each retained payload. The tool refuses unexpected ranges, wrong sizes, mismatched digests and overwrites. The selected compressed members and ZIP indexes total 67.26 MiB before headers, exploratory reads and retries. No whole-package digest or independent Apple signature verification was performed.
