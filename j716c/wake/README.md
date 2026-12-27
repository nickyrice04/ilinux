# Making short waits cheaper · December 24, 2026

**Decided December 24: nothing gets installed.** Both cures were weighed, one was measured live.

| No parking (`./live-nopark.sh`, no module) | As today | No parking | |
|---|---:|---:|---|
| Wake another program and back | 40 µs | 13 µs | faster in 8 of 8 rounds |
| Small files, reads, shell, Python, git, compile | | within 2%, shell 7% slower | nothing gained |
| Key press to picture, middle (slowest twentieth) | 3.45 ms (10.1) | 3.39 ms (9.6) | no difference you could notice |
| Power at rest, quiet fifth, 18 blocks | 7.47 W (mean) | **+0.11 ± 0.02 W** | about 1.5% of the battery |
| Power in a video call, quiet fifth, 14 blocks | 9.14 W (mean) | +0.14 ± 0.03 W | |

It costs battery and nothing you do gets faster. **The module was not loaded:** it would only help first reads of small files (about a third), it sits in the path every
core takes when it rests, a fault there stops the Mac, and it needs a rebuild for every kernel. `./live-wake.sh --go speed` tests it if the owner wants that anyway.

The slow wake-up has two causes, and they need different cures.

| | What happens | What it costs | Cure |
|---|---|---|---|
| **Short rests** (under 1 ms, between two reads) | When the last awake core of the *whole Mac* rests, the chip dozes and the drive finds memory asleep | a 4 KiB read takes 76–83 µs. With any one core awake, even an uninvolved one, 61. With one in the reader's group, 52 | `lastwait.ko`: the last core waits up to 70 µs before it sleeps |
| **Longer pauses** (over 1 ms, before most things you do) | The clock driver parks a resting group at **300 MHz**. The core that wakes runs at that speed at first | 45 µs per wake-up instead of 6 to 10 | No module: a 100 µs latency limit on CPUs 0, 6 and 12 switches parking off |

`/dev/cpu_dma_latency` seemed to do nothing because it was tried on reads only, and those never rest long enough to park.

**What ordinary work can gain.** Middle of 4 rounds, a stand-in core kept awake (`measure/arms.py`):

| | As today | One core awake, lowest clock | Three awake, full clock |
|---|---:|---:|---:|
| 1,000 small files, first read | 92 ms | 62 ms | 55 ms |
| Wake another program and back | 29 µs | 20 µs | 4 µs |
| Python, compile, shell | 5.2, 10.4, 1.10 ms | 5.0, 9.6, 1.02 ms | 5.0, 9.8, 0.97 ms |

So expect clearly faster first reads of small files, and little for programs already in memory. That stand-in is also the simple alternative
to the module, but it costs about 1 W for as long as it runs.

**How the module behaves.** One core waits at a time, only after two short rests in a row, and any interrupt ends the wait. A waiting core draws about 3 W, so
a time account limits it to 15 ms a second in steady use (at most 0.05 W), with one second saved up for bursts. The wait counts as idle time, so the
clock controller and the scheduler do not see it. `echo 0 > /sys/module/lastwait/parameters/max_us` stops it at once.

**Tested in a virtual machine** with this exact kernel, and with a debug kernel that checks locks, RCU and sleeping: loading and unloading under load
(2,400 rounds in the final runs), CPUs removed and added about 2,100 times, 8,300 changes of settings, suspend to idle. No warning, no lost wake-up. Three deliberately
broken versions were caught.

**What can go wrong.** The code runs whenever a core goes idle, so a fault there stops the Mac. The virtual machine has different interrupt hardware;
the module therefore checks on every core at loading that it can see a waiting interrupt, and refuses to load otherwise. It fits only kernel 58.

**Reading the power result.** Use the line "quiet fifth". With identical settings it was off by 0.01 and 0.02 W; the plain mean by up to 0.08 W.

**Undo:** `live-wake.sh` undoes everything itself, also through a separate timer if it is killed. By hand: `sudo ./restore.sh /dev/null`, then write 0 to
`/sys/devices/system/cpu/cpu{0,6,12}/power/pm_qos_resume_latency_us`.

`measure/` the probes, `module/` the source, `vm/` the tests, `runs/` raw numbers, `build.sh live|guest` builds (one minute, needs the lab lock).
