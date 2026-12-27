# Desktop integration on the real Qt libraries

Full-size memory alert · Small English · Small Danish · Mirrored with Arabic digits. These are synthetic examples. They contain no current readings, files or applications.

The [staged patch](desktop.patch) combines the [memory notice](../../resilience/headroom/ui/README.md) and [idle change](../idleapp/README.md) for the Eyelinux window. It also addresses two problems found in the real Qt checks. The original rounding timer calculation was ambiguous with the installed Qt overloads. Both limits are now explicitly 64-bit. In a mirrored layout the scrollbar covered the first characters in the details panel. Its gutter now changes sides too. This fixes the placement for all six pages. The shorter copy keeps the timestamp and advice in view at 670 × 476 for the recorded shared-memory warning. Other combinations can still need a scroll. The underlying check, its thresholds and the meaning of a stale reading stay the same.

**18 distinct test entries passed on Qt 6.12.0**, including the two lifecycle entries. The 15 original entries ran on both versions. Three new cases checked the real theme watcher with a simulated compositor, the memory fields and the notice. These exercises used separate timed groups on the exact same source tree. Screen-reader name and role were checked through Qt's accessibility interface. There was no actual screen reader. Arabic checks layout direction and number formatting with English fallback text. The notice depends on a matching health sampler before use on a real machine. Do not apply the individual patches on top of this one.

[Machine-readable evidence and receipt links](qt_results.json) · [Rebuilder](compose.py) · [Verifier](verify_qt.py).

## Repeated screenshots

Separate comparison copies used one clock, one display path for the dummy game file, a fixed duration for copy feedback and longer waits for the help, memory and one small-screen snapshot. These changes are exclusive to the test guest. They are absent from the main 18 checks and from the patch. Two instances per build produced 23 frames each. Eighteen were byte-identical across all four, the other five changed between repeats within at least one version. Every scene had a matching baseline and candidate pair. There is no full pixel determinism claim. The details of timing-dependent animations remain unverified.

Early comparisons changing only the clock had seven differing screenshots, then three with the file path fixed. The first small Danish layout scrolled past the visible edge and the first mirrored capture revealed the gutter defect and missing digits. We included the system's Noto Sans Arabic in the isolated guest's font set. All comparison copies in the final repeat used the same set.

## Boundaries and failures

Each check used its own transient scope with 2 GiB maximum, 1.5 GiB high, zero swap, at most 64 tasks and an 18 s work gate. The smallest checks for models and games are launch mocks, with no guest model, game, translation or codec work. Qt used the software backend and offscreen platform. The sandbox has an isolated process tree, private 32 MiB temporary directory and 96 MiB output directory, no host runtime directory, display, bus, GPU, network or device data. The real launchers and the user's home are absent. The compiler ran three niced CPU workers at most. The test executable uses the release configuration with optimization disabled. Maximum sampled chip temperature over the seven admitted receipts was 53.95 °C. The monitor checks AC, memory, temperature and power on the outside.

We kept failed runs in evidence. The first baseline failed on the sandbox's mapping of the root user's ID to 65534. A read-only, caller-owned [terminal stub](terminal-stub) stands in for the terminal in the test namespace. The application ownership check is intact. The terminal must never start. Other early failures included the compiler overload, two test timeouts, an interrupted grouped invocation and two temperature refusals before a build. Later checks ran individually with no relaxation of the host limits.

To check the evidence without invoking the compiler, from this directory run

```sh
taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS compose.py --check
taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS verify_qt.py | cmp - qt_results.json
```

For an approved CPU-only reproduction on build 58, the cases for `python3 -IBS run.py qt CASE --run` are `base`, `shortsuite` and `short`. Use `fixedbase` and `fixedshort` twice each for repeat captures. Run them individually with time to cool down. Each writes a new proof. Existing evidence stays pinned. Tests of a packaged build with stock optimization, real Wayland interaction, live theme changes, accessibility software, service deployment and suspend remain for a supervised session.
