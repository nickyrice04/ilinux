# Choosing a placement that a terminal can actually use

The previous 30-weight sibling comparison showed meaningful build speed at 16 jobs but more than 1 ms pooled p99 wake-up lateness, against 77 µs at 12 jobs using the same hint. The syntax checks looked much closer. An interactive command in a terminal cannot assume its own sibling scope. For this comparison keep the ordinary effective 100-weight branch and apply only per-process settings that can be inherited across exec. Hold nice 10 and UCLAMP_MAX=754 fixed, like C. The top six CPUs have reported capacity 1024. Allow the foreground to use all processors as before.

| Letter | Worker CPUs | Jobs | Intervention |
| --- | --- | ---: | --- |
| J | 0–17 | 12 | same as C, repeated reference |
| K | 0–17 | 14 | leave four CPUs free if the scheduler spreads work |
| L | 0–17 | 16 | leave two if it spreads work |
| M | 0–15 | 16 | explicitly keep two high-capacity CPUs available to other work |

Use JKML, KLJM, LMKJ, MJLK. Keep the [predeclared controls and power cautions](PROTOCOL.md), including the recovery interval. A useful alternative should finish faster in every paired block, keep average foreground time and the slow tail within 2% of J, keep the pooled 99th percentile wake late by at most 0.5 ms, and drop no 120 Hz deadlines. Treat this as a selection exercise. A final candidate needs replication against the existing 12-job recipe on fresh blocks. No change to the running installation.
