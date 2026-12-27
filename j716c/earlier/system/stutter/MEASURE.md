# Find the first late stage on the built-in screen

> Start with the [four-run ordinary-window test](../pacestamp/README.md) after verifying which clock and output the compositor reports. This longer diagnostic is optional and needs its own approval. The interrupt-time patch has been retired since the firmware timestamp was identified.

Run this with the owner present, on build 58 with AC power. It needs root for tracing. It changes no setting and needs no new kernel. Nothing here has been run.

## Record

Use the `mono` trace clock so every time matches the driver's own. Put the trace on disk with a 64 MiB cap, never in `/dev/shm`.

| Trace event | Gives |
|---|---|
| `irq:irq_handler_entry`, only the display's `-recv` interrupt | When the completion arrived |
| `dcp:dcp_recv_msg` | When the worker ran |
| `dcp:iomfb_swap_submit` | When the frame went to the display |
| `dcp:iomfb_swap_complete_v27` | Frame number, shown or not, and the unidentified timing words |
| `sched:sched_switch`, only Hyprland and the browser's GPU process | Waiting for a CPU |
| `dma_fence:dma_fence_signaled` | GPU finished |

Also save the browser's own list of animation frame times. Use a synthetic page scrolling at a constant speed, then a synthetic text file in the editor.

Three loads, 60 seconds each, in three orders (ABC, BCA, CAB), about 9 minutes in all:

- **A:** nothing else running
- **B:** the 12-job build from the [earlier trials](../qos/CONFIRM.md)
- **C:** one capped GPU client

Stop on any kernel warning, or if a trace buffer reports lost events.

## Name the first late stage

Take each gap between shown frames over 10.4 ms (1.25 frames) and stop at the first line that is true.

| Order | True if | Stage |
|---|---|---|
| 1 | The browser submitted nothing new in time | Application |
| 2 | Hyprland was ready to run but waited over 1 ms for a CPU | CPU scheduling |
| 3 | The GPU finished after the deadline | GPU. If its busy time grew too, look at sharing, then clocks. |
| 4 | The worker ran over 1 ms after the interrupt | Driver worker |
| 5 | The frame was submitted over 2 ms before a refresh and still missed it | Display |
| 6 | None of these | Unexplained. Report the count. |

A stage is the main cause only if it accounts for at least half of the long gaps in all three orders. With fewer than 20 long gaps in a load, report no cause.

## Historical comparison of timing sources

Compare interrupt times with a best-fit 240 Hz grid, for early and late submissions separately.

| Result | Meaning |
|---|---|
| Interrupts stay within 0.1 ms of the grid (99th percentile) for early and late submissions, and the reported time strays over 0.25 ms from them | Check the matched firmware time before drawing conclusions. |
| Interrupts drift off the grid as submissions get later | **Patch wrong.** The driver's subtraction corrects something real. |
| The reported time strays less than 0.1 ms in every load | Patch not worth building |
| One timing word follows the grid better than the interrupt | Use that word instead. It is the better fix. |

If the observed fault matters, consider the upstream firmware path in a separate build. Check external displays, the browser, long gaps and wake before choosing it.
