# Which clock describes the frame?

The [December 21 video timings](../../webapps/docs/RESULTS.md) ran through a private compositor. There are at least four times to keep separate. A renderer chooses a frame, the client submits its buffer, the display updates, and a notification reaches the client. An application can plan work against a fifth time, its predicted target. Apple's [CADisplayLink targetTimestamp](https://developer.apple.com/documentation/quartzcore/cadisplaylink/targettimestamp) refers to that next frame. [Wayland presentation feedback](https://wayland.app/protocols/presentation-time) separates final presentation from prediction. A callback arriving at a convenient time on a CPU does not measure the panel.

## What the binaries settle

The question for the archived 25G83 display code was whether one notification can stand for several completions. [Local MCP results](display.json) for IOMobileGraphicsFamily-DCP show a batch handler calling a single-completion handler in a loop. Direct calls from the latter include an asynchronous path, a head-of-line path, a surface-complete path, notifications and event signaling. The asynchronous path also has two direct call sites to the head-of-line handler. This supports separate queue handling and completion. It leaves the policy, active paths on this panel, date of actual display and number of frames per notification unknown.

The separate AppleMobileDispT605X-DCP image contains interfaces to get timing attributes and a minimum period. The latter has three load operations and a call. A function name alone cannot establish the refresh rate, the meaning of a flag or when macOS turns variable refresh on. See [display.py](display.py) for the bounded export matches and [structure.py](structure.py) for the direct call checks. Craft's decompiler, its call graph and the actual direct-branch encoding agree on the selected edges. Indirect targets and machine behavior remain unproven. No Apple instruction, decompiled body or binary is included.

## Compare to Linux

On the archived build 58 H17 path the swap handler takes a monotonic timestamp while handling the callback and distinguishes shown from retired. It calls the page flip handler on retirement. A timestamp adjustment subtracts 0–1,000 µs depending on time since submission. It fills gaps in sequence numbers by rounding the time difference to the nearest refresh interval with at least one step. This is an estimate. It has a different source of uncertainty from the feedback of a nested virtual output.

Neither physical display driver controls the timing of the [lab's headless output](../webtiming/README.md). Its timer starts afresh on commit and reports no refresh period. With fixed-rate video, delays can accumulate when a client uses that feedback to predict the next presentation. Test an absolute grid that absorbs work before the deadline and accounts for genuinely missed deadlines. Mark the source synthetic. Preserve a discard when a newer buffer displaces an old one. A deferred notification can be late without implying a missed display deadline. Avoid changing the panel driver from this evidence.

A future supervised comparison should record sequence, feedback time and callback arrival separately for a short controlled clip on the built-in panel. Also collect the browser's video frame index, expected display time and drop count. Compare like refresh modes and releases. Separate mode switches, first frame and warm playback. The [clock model](../webtiming/README.md) is a prediction for the virtual output only.

## Recheck locally

Use the same private archive as [the storage inspection](FLUSH.md), one request at a time. The fixtures in test_struct.py include a synthetic loop and missing, doubled and unreachable call sites.

```sh
taskset -c 1 nice -n 19 prlimit --as=536870912 --cpu=40 --core=0 --fsize=8388608 -- python3 -IBS test_struct.py
taskset -c 1 nice -n 19 prlimit --as=536870912 --cpu=40 --core=0 --fsize=8388608 -- python3 -IBS display.py | cmp - display.json
```
