# Fresh comparisons after the job-count screen

At 02:55 EST. The 14-job case in [round three](ROUND3.md) lost one block on throughput. Its late-wake p99 moved from 380 to 612 µs in the [sensitivity check](REPEAT.md). The 16-job 120 Hz probe missed no period, but the tail was already over the chosen limit. For this workload 12 jobs and an inherited 754 hint kept the wake tail shortest. The first screen also suggested that letting the background use all cores cost about 3% on syntax checks compared to the installed recipe. The plain 0–13 restriction without the hint was slower still.

Test a middle ground. The initial placement rule can treat a utilization maximum at or below a CPU's original capacity as a fit, with an exception for the unrestricted case on the highest-capacity CPU. See 58 fair.c. A hint of 754 can use the twelve lower-capacity CPUs. It cannot stop spillover. Try reserving part of the fastest cluster at the same time.

| Arm | Jobs | CPU mask | Utilization maximum | Reason |
|---|---:|---|---:|---|
| B | 12 | 0–11 | inherited 1024 | installed build recipe |
| R | 12 | 0–17 | 754 | fresh replication of C and J |
| S | 12 | 0–14 | 754 | leave three high-capacity CPUs available |
| T | 13 | 0–15 | 754 | use one more worker with two high-capacity CPUs reserved |

Run BRTS, RSBT, STRB, TBSR. Same [work, checks, paired windows and reporting](PROTOCOL.md) as before. No job count or profile changes outside the private job. All four arms use nice 10, weight 100. Judge relative to B. Require the build to finish sooner in every block, an average gain of at least 5%, an increase of at most 2% on both mean total syntax-check time and pooled p95, a pooled wake p99 <500 µs and no missed 120 Hz deadlines. Report each workload and both sources separately. If none qualify retain B and offer a measured opt-in tradeoff without changing any default. Check the launcher with real CPU-only children separately, including the inherited scheduler state, in the same protected sandbox.
