# Placement experiment 1

Fixed before inspecting any full arm. The pilot (one pass, C) tested scripts and budgets and is excluded. Prior work is in [placement](../../cpu-december-21/README.md). The first question is how much of the gain from allowing faster cores we can get while protecting latency and reducing energy. This screen compares four policies with identical background weight, 100, and nice 10. The foreground gets its own 100-weight scope at nice 0 and remains eligible for every CPU.

| Arm | Eligible CPUs | UCLAMP_MAX | Question |
|---|---|---|---|
| A | 0–17 | 1024 | Unrestricted reference |
| B | 0–11 | 1024 | Existing 12-worker build recipe |
| C | 0–17 | 754 | Can the scheduler spill work while respecting a smaller demand hint? |
| D | 0–13 | 1024 | Does permitting two faster cores reduce the tail? |

Each block has one of each arm. Orders ABDC, BCAD, CDBA, DACB balance positions and immediate predecessors. One live block at a time with at least 31 s from work ending to the next start and an idle gate. Keep every attempted block. A refused or failed run is unusable, with a new complete block after diagnosing the reason. No changes to the host profile or the user's background workloads. The first work period includes scope startup only in the pre-roll. Record mode, caps, AC, brightness, thermal state, battery and host CPU use. If a display or policy transition occurs within a block, keep it separate.

* Correctness requires 48 byte-identical objects against earlier independent build hashes, six successful and overlapping foreground syntax checks without stderr, 360 timed wakeups, bounded cleanup and zero resource events.
* For time use the within-block difference in elapsed build time and foreground total. Also report pooled nearest-rank p95 for each input, wake-up lateness and worst observations. A requested 120 Hz CPU wake is a scheduler probe. It tells us nothing about actual frame delivery.
* Use a single window per block starting at simultaneous release and ending five seconds after the slowest build. Compare the system power integral over equal spans, retaining idle usage. Include the same integral shifted later by 0.5, 1, 1.5 and 2 seconds and the difference of adapter minus battery for the original span. Use trapezoids with interpolated edges. Check for gaps over 0.5 s, holds over 2 s, related-register disagreement over 2.5%, and differences of resting power greater than 2 W before and after the work. Use the three seconds ending 0.5 s before release and the last two seconds of recovery for rest. Also report unmatched sample links, CPU time charged elsewhere, and variability. Withhold an energy win if diagnostics disagree, shifts reverse the gain, the gap is within repeated-run noise, or idle changes could explain it. These are on-device estimates.
* Show the latency/throughput/energy tradeoff. Prefer a candidate for interactive work only if the gain repeats, the other metrics are defensible and there is no output or stability regression. Do not promote a default or infer macOS parity from this screen. Challenge promising results with a distinct policy or load, including lower sibling group weight and ordinary serial or competing work.
