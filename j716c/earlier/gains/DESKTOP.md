# Desktop response when the CPU is busy

The owner wants the desktop to respond while other work continues. I used two probes. One measures whether an off-screen Vulkan chain finishes on time. The other measures how quickly the running Wayland compositor responds to a client. Neither opens a window or records keyboard, trackpad or screen contents. Actual input-to-display latency also involves device polling, application rendering, composition and scanout.

Every measurement keeps the normal AC CPU profile and the 120 Hz presentation setting. The tests use the existing [thermal and power checks](README.md). A second job computes a fixed checksum on 18 threads. Absent a specific label, the two processes start in separate systemd scopes under the user's ordinary application slice. The test checks actual CPU weights, scheduler hints, process groups, allowed CPUs, scheduling policy, niceness and the existing privilege restrictions within the launched children.

[CPUWeight](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html) sets relative shares among siblings when they compete. It reserves no core and imposes no hard CPU usage limit. [Shorter requested time slices](https://docs.kernel.org/scheduler/sched-eevdf.html) can affect when a task is picked. The [test](schedule/competition.py) keeps ordinary scheduling and never requests real-time priority. I only lower the urgency of a background child when testing niceness.

## Vulkan running alongside another job

Each launch asks for 960 results at 120 Hz. Latency is from the intended starting time to completion, including wake delay. The GPU performs four dependent operations per tick. The other process has a fixed amount of independent arithmetic. These tests deliberately apply more simultaneous CPU pressure than the [one-worker Mac control](CPU.md#direct-comparison-with-the-continuous-mac-worker).

With no extra worker in the foreground, the normal weights delivered 2,877 out of 2,880 on time. Five alternatives changed the foreground weight, its scheduling interval or both. They delivered between 2,876 and 2,878 on time. This is weak evidence for altering how every app runs.

In the second series the foreground also processed integer blocks continuously. The table shows medians of three launches and counts over all three. The background job lasted about six of the eight foreground seconds except when restricted to twelve cores. Blocks/s is the foreground worker's rate. Completing both tasks efficiently matters more than speeding up one at the cost of the other.

| Background policy | Blocks/s | 120 Hz p99 | On time / 2,880 | Other job | Energy over 19 s |
|---|---:|---:|---:|---:|---:|
| Both scopes weight 100 | 20,351 | 5.94 ms | 2,876 | 6.03 s | 354.6 J |
| Both processes in the same scope | 20,891 | 5.42 ms | 2,880 | 6.01 s | 356.3 J |
| Weight 25 | 21,461 | 5.00 ms | 2,880 | 6.00 s | 357.2 J |
| Utilization maximum 754 | 22,538 | 6.09 ms | 2,878 | 6.01 s | 353.7 J |
| Weight 25 and nice 10 | 23,798 | 4.47 ms | 2,880 | 6.16 s | 352.8 J |
| Only CPUs 0–11 | 23,847 | 1.74 ms | 2,880 | 9.70 s | 349.1 J |

Leaving the Super cores free for the foreground added 61.3% to the other job. Restricting all CPU-heavy programs this way would be costly. The lower weight and niceness combination raised foreground throughput 12.3–18.3% across all three matching pairs, while the other job took 0.2–3.5% longer. The energy differences overlapped zero. I tested the separate contribution of niceness in a further series.

## Compositor replies

A [small client](schedule/reply.c) makes a synchronous Wayland round trip on a scheduled clock. [Validation](schedule/reply.py) considers only ticks whose whole budget lies inside the competing CPU job. It separates the time waiting to wake from the time inside the round trip. That second part can include scheduling of both client and server. Adding separate p99 values would give the wrong total. [The pooled check](schedule/quality.py) also counts skips, late completions and ticks above 1 and 4 ms directly from raw readings. Repeated ticks inside one process are correlated. I compare complete launches when judging a change.

With CPU contention alone the ordinary client had 0 late or skipped replies out of 2,123 eligible ticks in three runs. With additional Vulkan traffic it had 1 in 2,054. The table shows the p99 of all eligible serviced ticks pooled within each setting, then the number over one millisecond. Both runs with a client-side CPU weight of 400 and both with a 100 µs requested slice used ordinary scheduling.

| Client | CPU p99 | Over 1 ms | CPU + GPU p99 | Over 1 ms |
|---|---:|---:|---:|---:|
| Ordinary | 0.726 ms | 18 | 1.720 ms | 28 |
| Client weight 400 | 2.742 ms | 45 | 0.815 ms | 15 |
| Client slice 100 µs | 0.825 ms | 6 | 0.860 ms | 14 |
| Both of those changes | 0.765 ms | 18 | 0.910 ms | 17 |
| Other job weight 25 and nice 10 | 0.986 ms | 20 | 1.581 ms | 29 |
| Client in session slice | 0.927 ms | 19 | 1.659 ms | 33 |

None of these experiments changes the priority of Hyprland itself. Raising one client's priority helped under GPU traffic but increased the tail with only CPU traffic. A shorter requested slice reduced the number of wake delays, although the replies still include the compositor's processing time.


## Prioritizing the session

The owner’s compositor, PipeWire and several other desktop services share `session.slice`. I compared only the relative CPU weight of that slice against the application's existing weight of 100. A [temporary watchdog](schedule/desktop.py) checked membership, existing settings, identity of the user-delegated control and the effective weights. Each short trial restored 100 on exit, timeout or parent loss. I checked the interrupt path before measuring. Two initial setup attempts were excluded when adding a test scope inside the session did not preserve the requested conditions. In the final design the test client always stays in the application slice.

All **25,009 eligible replies** arrived on time across two experiments with six complete blocks each. The normal configuration alone accounted for **8,333**. Each row in the table summarizes six starts. Medians of per-launch p99 times and the pooled p99 can diverge if only one run has a cluster of long pauses.

| Workload | Session weight | Eligible | Median p99 | Pooled p99 | Over 4 ms | Energy |
|---|---:|---:|---:|---:|---:|---:|
| CPU | 100 | 4,232 | 0.897 ms | 1.017 ms | 4 | 278.8 J / 17 s |
| | 200 | 4,281 | 1.310 ms | 2.244 ms | 14 | 277.7 J / 17 s |
| | 400 | 4,245 | 0.911 ms | 1.180 ms | 4 | 277.0 J / 17 s |
| CPU and Vulkan | 100 | 4,101 | 1.061 ms | 1.584 ms | 4 | 331.8 J / 18 s |
| | 200 | 4,082 | 1.073 ms | 1.306 ms | 4 | 329.2 J / 18 s |
| | 400 | 4,068 | 1.081 ms | 0.941 ms | 2 | 331.0 J / 18 s |

Weight 400 improved the pooled tail only in the mixed run. The launch-level p99 measurements moved in both directions. The separate GPU calculation completed a median 958 of 960 deadlines at each weight. I confirmed `CPUWeight=100` in both the live cgroup and systemd after the trials and installed no override. Detailed results with counts and paired changes.

## Choosing a background policy

The repeat test used four blocks, six treatments and the same fixed background work as the second series above. Only the background command changed. The kernel [implements its own utilization limit for idle scheduling](INFERENCE.md#why-a-value-of-754-matters-on-this-machine). I included both idle and batch scheduling as well as classic niceness under ordinary scheduling.

| Policy of the other job | Foreground blocks/s | p99 | On time / 3,840 | Other job | Energy / 19 s |
|---|---:|---:|---:|---:|---:|
| Normal | 20,868 | 6.22 ms | 3,833 | 6.013 s | 356.4 J |
| Weight 25 and nice 10 | 24,017 | 4.88 ms | 3,840 | 6.160 s | 356.4 J |
| Nice 10 only | 19,765 | 6.17 ms | 3,835 | 6.096 s | 359.0 J |
| Nice 10 and maximum 754 | 21,612 | 7.26 ms | 3,779 | 5.993 s | 356.2 J |
| Batch | 19,687 | 6.30 ms | 3,826 | 6.048 s | 356.8 J |
| Idle | 23,926 | 6.21 ms | 3,837 | 6.189 s | 365.6 J |

The weight plus niceness combination improved foreground throughput 12.0–20.5% and reduced p99 by 9.7–26.8% in all four pairs. During just the full seconds of overlap the median foreground gain was 22.3%. The fixed background work took 1.8–3.2% longer. Equal-time energy moved from −0.8% to +2.5%, with the paired median near zero. This is a repeatable improvement in foreground service and a small cost to background completion. The data do not establish a reduction in total energy.

### How to use the optional launcher

I installed [eyelinux-background](tools/eyelinux-background) for this user. Choose it for an ordinary CPU-heavy command that can yield some CPU time to more interactive work. For example, to build an existing project while doing something else, use the following from the project directory.

```sh
eyelinux-background -- cmake --build out --parallel 18
```

It runs the program in a transient user scope in `app.slice` with weight 25 and adds ten to its existing niceness. It uses all available cores, sets no quota and changes no global priorities. The program stays attached to the terminal and the launcher waits for it. There is no requirement to renew anything. This does not put an already running process into the scope. It may provide little benefit if the other program uses a different hierarchy or there is no competing work. Keep foreground programs and latency-sensitive work at their usual priority.

[Tests](tools/helper.py) checked the effective cgroup, weight, policy, affinity and niceness, the working directory, environment and argument preservation, stdin, exit status 37, interrupt delivery, removal of the temporary scope and unchanged parent state. Both the staged and installed versions passed. Receipt.

From `~/Projects/eyelinux`, verify with `python3 -I -B gains/tools/helper.py verify background`. To remove it, use `python3 -I -B gains/tools/helper.py remove background`. Removal checks the original file identity before unlinking it.

