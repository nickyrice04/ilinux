# Foreground work during a long copy

**A long copy can slow other programs' saves, but probably by milliseconds.** In a model built from this kernel's code, saving 64 MiB during a fast copy takes about 150 ms instead of 11 ms. A 1 MiB save takes 1–2 ms. Nothing here was measured on the machine.

**No change to the build or background launchers.** The one per-job limit they could set works only part of the time. I staged a small patch for the one recurring bulk copy I found in our own tools, in Shots. It is not installed.

[Model](model.py) · [Results](model.json) · [Tests](test_ioforeground.py) · [Attended test](TEST_PLAN.md)

## Why a save can wait

The saved settings allow 256 MiB of unwritten file data for the whole system. Above 160 MiB, the kernel makes **every** program that writes files pause, not just the one copying. A copy that reads faster than its destination can store keeps the total above that line.

| Job | Holds the total above 160 MiB? |
|---|---|
| `cp` within the same Btrfs volume | No. It [shares the data by default](https://github.com/coreutils/coreutils/blob/master/NEWS) since coreutils 9.0. |
| Unpacking or downloading to the internal SSD | Not in the model, at 1.5 GB/s against the 3.15 GB/s the SSD stored in an earlier test |
| Copying to an external drive, or a full copy on the SSD | Yes |
| Compiling | Not modeled. It should write far less than the SSD can store. |

## Options compared

Model results for a 64 MiB save, median and worst of eight. The save takes 11 ms with no copy running.

| Per-job option | Copy on the SSD | 1 GB/s external | 100 MB/s external | Copy speed on the SSD |
|---|---:|---:|---:|---:|
| Ordinary copy | 149 / 151 ms | 111 / 120 ms | 60 / 65 ms | 3.1 GB/s |
| `MemoryHigh=8G` on the job | 146 / 152 ms | 75 / 123 ms | 17 / 66 ms | 2.0 GB/s |
| **Copy in 8 MiB steps, waiting for the previous one** | **11 / 11 ms** | **11 / 11 ms** | **11 / 11 ms** | **3.1 GB/s** |

- **`ionice -c 3` does nothing useful here.** Build 58 was recorded using the Kyber disk scheduler, and [only BFQ and mq-deadline use that priority](https://docs.kernel.org/block/ioprio.html). Six of our scripts use it: `toolchain/limit.py`, `graphics/src/build/mesafix.py`, `sound/lab/sandbox.sh`, and `build.py`, `piglit.py` and `contain.py` under `bridge79/glfix`. It is harmless, so I left them alone.
- **Disk weights and speed limits are not available to a user job.** systemd 262 [gives user sessions only the process, memory and CPU controls](https://github.com/systemd/systemd/blob/v262/units/user%40.service.in). Changing that needs root and affects the whole session. I did not check for a local override.
- **`MemoryHigh` is unreliable.** It does shrink a job's share of unwritten data, but the kernel checks it against counters refreshed every 2 seconds. A fast copy overshoots, then stalls. Our [driver build](../../bridge79/glfix/containment/contain.py) already avoids it for another reason: without swap it can nearly halt a job.
- **Writing in steps has real evidence for the copy itself.** In an [earlier trial](https://github.com/nickyrice04/eyelinux/blob/main/apps/parity/STORAGE.md), asking for early writeback every 8 MiB cut a 256 MiB write from 85.1 to 73.2 ms. The slowest 1% of individual writes rose from 0.37 to 0.61 ms. That version did not wait for the previous step, and it did not test other programs.

## The staged patch

Shots reuses finished movies by sharing their data. On a volume that cannot share, such as many external drives, it copies them in full. The patch makes that fallback write in 8 MiB steps with at most 16 MiB pending. A write error stops the copy. If the system lacks the call, it copies as before. The existing SHA-256 check still follows.

It applies to the current file, and after the pending [combined movie patch](../moviedurable/README.md), which must go first. From the project root:

```sh
patch -p1 < summit/system/ioforeground/candidate/paced-copy.patch     # add -R to undo
```

For one large file, `dd` can do the same without installing anything. On this Btrfs setup the kernel source shows each `oflag=direct` block being written, waited for and dropped from memory. I have not run this command:

```sh
dd if=SOURCE of=DESTINATION bs=8M iflag=fullblock oflag=direct conv=excl,fsync status=progress
```

## Build placement

`eyelinux-build` limits its own processes to CPUs 0–11 at low priority. Btrfs compression and writeback run in kernel workers outside that limit, at normal priority, with up to eight active per queue. This matters for bulk writes, not for ordinary compiling, so I would not change the build launcher.

## Linux and macOS

| | Linux 58 here | macOS |
|---|---|---|
| Mark one job as background I/O | No working per-job control without root | [`taskpolicy`](https://github.com/apple-oss-distributions/system_cmds/blob/main/taskpolicy/taskpolicy.8) or a QoS class |
| When the foreground uses the disk | Kyber limits all writes if reads take over 2 ms | [Lower tiers are delayed](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/miscfs/specfs/spec_vnops.c) if a higher tier used the disk in the last 25, 100 or 500 ms. The SSD delay steps are 5, 15 and 25 ms. |
| Background reads | Treated like any other read | Delayed in the same way |

**They agree** that foreground reads should win over bulk writes. **They diverge** on who is slowed: macOS slows the job marked as background, and Linux slows writers in general. Background reads are the clearest gap, and nothing here closes it. The Apple code is the public `main` branch, not the exact macOS builds in our [reference](../../mac-reference/README.md). I found no Mac measurement of a save during a copy.

## What worked, what failed

- **Worked:** 12 offline tests pass. They cover the patch with in-memory data, the ported kernel arithmetic, the recorded settings and the source facts above. The model repeats exactly.
- **Rejected:** `MemoryHigh`, `ionice` and disk weights, for the reasons above. Btrfs in this build also lacks the kernel's newer uncached write option.
- **Model limits:** it assumes the saving program is in its own group, has not written recently, and shares the SSD equally. Checking the copy at a finer step gave 132 ms instead of 149 ms, so treat the figures as approximate.
- **Not modeled:** forced saves (`fsync`), Btrfs commits, compression and reads. A forced 4 KiB write took 6.0 ms on Linux and 3.9 ms on macOS in earlier tests, with no copy running. **That may matter more than anything in the table above.**
- **My mistakes:** while checking the patch I copied `summit/media` twice into `/tmp`, about 815 MB, outside the CPU and size limits. I deleted both copies straight away. The first model run hit the 45-second CPU cap, so I made it faster. Small file edits also ran outside the wrapper.

## Still needs a physical check

1. Run the [attended test](TEST_PLAN.md). It decides whether the patch is worth installing.
2. Record whether the kernel's separate write throttle is active. No saved receipt shows it.
3. Repeat on battery. The saved settings were read during a charge, and none cover battery use.

Recheck from this directory:

```sh
limit="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$limit python3 -IBS test_ioforeground.py
$limit python3 -IBS model.py | cmp - model.json
```
