# Starting local work after a CPU boost

The current DSH provider can wait an extra polling interval each time it takes over from automatic CPU control. More importantly, a previous boost can still be on its way to hardware at the instant all three policy limits look normal. The proposed [client change](handoff.patch) starts watching before the first job, keeps a receipt of the last completed control cycle and checks the real caps. There is no new thread or service. Nothing was applied to DSH, the governor, the thermal service or the host.

## Measurements

Real file descriptors, inotify, flock, writes, renames and monotonic-clock waits inside a private test namespace. The governor and thermal actions were scripted. The setup alternates order within matched pairs. [Means, p95 and CPU time](results.json) use the reviewed patch digest and [measure_guest.py](measure_guest.py). Times cover admission only.

| Condition | Paired trials | Original mean | Watch mean | Watch faster |
|---|---:|---:|---:|---:|
| Already stock | 24 | 97.0 ms | 49.6 ms | 24 |
| Previously raised | 24 | 150.6 ms | 115.0 ms | 24 |
| An old raise still in flight | 10 | 96.5 ms | 168.7 ms | 1 |
| No watch history | 4 | 80.4 ms | 463.4 ms | 1 |

In the deliberately adverse timing case the original returned before a late rise in nine of ten trials. The candidate waited through all ten. These chosen alignments cannot estimate the real incidence. Four cold cases varied the manager delay from 20 to 970 ms after status changed. The conservative polling fallback averaged 501.5 ms there. A startup without watch history can cost nearly a second. A session initialized before the first question has a chance to collect that evidence in advance. Deliberately keeping models resident would carry a different cost.

An early fallback trial timed out because it waited for the status file before remembering the thermal receipt. This could miss the sole new receipt. The revision remembers it as soon as the request is back at stock, while still waiting for governor status before admission. The [21-case final suite](suite2.json) and the four measurements above supersede the earlier pilot. In the warm stock case the watch used about 279 µs of client thread CPU versus 262 µs for the original, a small increase. No model or live cap change was part of this comparison.

## Why it can wait safely under the tested contract

* The installed requester `eyelinux-cpu-cadence.py` at digest `d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3` takes the inhibit file exclusively before an automatic increase. It uses an eight-byte positioned write to the request file. A client takes a shared lock. The controller reports its state by atomic replacement. Manual administrative control remains outside this protocol.
* The installed `eyelinux-thermal-light.py` at digest `4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae` reads the request in a serial loop, applies the caps, then renames the completed thermal status file. A modification invalidates the previous receipt. A subsequent completed cycle allows a new check. The same [inotify queue](https://man7.org/linux/man-pages/man7/inotify.7.html) carries both event types. Coalescing of identical consecutive events preserves their meaning. Overflow or ambiguous changes invalidate the history.
* The DSH engine already wakes on a 0.7-second queue timeout. It can drain pending events there and before the next job. The fast path rechecks status, requested value, reported applied cap and all three visible policy ceilings. A missing or lost watch requires a fresh file replacement, proven against an open descriptor to the previous inode. A capped wait, failed read or mismatch cannot be treated as a successful handoff. The outer exclusive accelerator lease is unchanged.
* This relies on a **single** trusted thermal status publisher whose rename follows all limit writes, the same request and lock files, and this board's specific ceilings. Independent external writers, a daemon restart between reads and controller changes still need live review. Older non-DSH callers keep their current inhibit path. A real provider release needs its input hashes rebuilt, including the consumer in [upgrade.py](https://github.com/nickyrice04/eyelinux/blob/main/ai/gguf/upgrade.py). Don't apply the older handoff or standdown diffs on top of this proposal.

## Recheck

From this folder, `python3 -IBS build.py --check` verifies the two base files, regenerates the patch in memory and compares its bytes. `python3 -IBS report.py` recomputes the timing table. The protected lab suite runs with `python3 -IBS test.py --cpu-test` when the laptop meets the CPU-only test conditions. New repetitions need their own evidence selection. Before promoting, measure separately a newly opened DSH conversation, a loaded follow-up, recovery after governor or provider restart, and a controller that never yields. Include first visible text and full-answer latency in that supervised trial.
