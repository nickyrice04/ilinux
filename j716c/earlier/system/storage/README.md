# One read instead of three in the full installation check

**Pressing V hashes the same 3.63 GB of DSH files three times.** The patch reads that content once and uses a file identity scan for the repeat. In offline tests it gave the same pass or fail result as the current check in every damage case. Nothing is installed, and the real check was not run.

Patch · [Cost meter](iocost.py) · [File size ledger](ledger.py) · Test log

## The problem

**V** in Eyelinux runs `eyelinux-health`. Two of its rows cover the same 5,452 files:

| Row | Command that hashes every file |
|---|---|
| DSH Local desktop and provider | `eyelinux-dsh --check` |
| Qwen4 deployment | `eyelinux-qwen4 --check` |
| Qwen4 deployment, again | `eyelinux-dsh --check` a second time |

Both commands contain identical checking code and the same manifest pin. The Godot C# kit and export templates are read once each.

| Hashed per check, from installed manifests | Now | Patched |
|---|---:|---:|
| DSH and Qwen4 runtime | 10.89 GB | 3.63 GB |
| Godot C# kit | 3.01 GB | 3.01 GB |
| Godot export templates | 2.02 GB | 2.02 GB |
| **Total of these three** | **15.93 GB** | **8.67 GB** |

Smaller checks are left out. The [saved timing](https://github.com/nickyrice04/eyelinux/blob/main/apps/eyelinux/README.md#installation-check-timing) of 15.1–16.9 CPU seconds is from before the C# kit was added. It showed no disk reads or writes, because the files were already in memory.

## The fix

- `eyelinux-status` still hashes every DSH file, exactly as today.
- The Qwen4 row uses the client's own quick scan, the one it runs at each normal start. It compares the inode, change time, size, owner and permissions of every file with the pinned manifest.
- The quick result counts only if the DSH row passed in the same run. Otherwise the complete original Qwen4 check runs.
- `ai/release.py` and both launchers are unchanged. Two latency tests pin `release.py`, so I added a small wrapper, `ai/release_once.py`.

## Results on synthetic files

These are the two affected rows only, on one niced core with files in memory. Values are medians. Bytes were exact in every run.

| | Now | A: drop the repeated desktop check | **B: A plus the quick scan** | C: B, after status finishes |
|---|---:|---:|---:|---:|
| Times the content is read | 3 | 2 | **1** | 1 |
| CPU, 5,452 empty files | 1.06 s | 0.73 s | **0.50 s** | 0.55 s |
| CPU, 40 MiB in 5 files | 0.38 s | 0.29 s | **0.31 s** | 0.26 s |

A, B and C overlap on CPU in the 40 MiB test, because starting Python dominates it. B wins on bytes and on the real file count.

**Estimated saving on the real check: about 3.5 CPU seconds.** That is 3.0 s for hashing (range 2.8–5.1) plus about 0.5 s for handling files. I have no estimate for elapsed time. It may not improve if `eyelinux-status` is already the longest job.

**Why B and not C.** C can start the Qwen4 row only after the longest job, which could lengthen the check. One core cannot show that difference, so this is reasoning, not a measurement. C also needs a change to an existing project test. B does not.

**What did not help: a faster read loop.** SHA-256 itself is 0.37 of the 0.41 ns spent per byte. Reusing the buffer made no difference on large files and saved 7 µs on small ones, about 0.03 s for the whole C# kit. Memory mapping was 9% faster, but a file cut short during the check would crash it.

## Tests

`tests/run` takes about 30 s and passes:

- **17 tests** on a synthetic home that runs the real verifiers and both real launchers. They cover wrong content with matching identity, an edit with restored times, replaced, missing, linked and group-writable files, a changed client, a changed release and a missing driver.
- **7 deliberately broken versions**, all caught.
- **The project's 18 health tests**, unmodified, on both the current and patched source.

The patch applies alone and after either staged [headroom](../../resilience/headroom/README.md) patch, and it reverses exactly.

## Compared with macOS

| | macOS | This Linux build |
|---|---|---|
| Verifying installed files | [System files are hashed as they are read](https://support.apple.com/guide/security/signed-system-volume-security-secd698747c9/web) and compared with a sealed tree. No repeated full pass is needed. This covers Apple's system volume, not user-installed apps. | Btrfs checksums catch disk corruption but not a wrong version. The closest match, fs-verity, is off in build 58 (`CONFIG_FS_VERITY`). |

**Same lesson:** check content once, then trust identity until something changes.

### Is Linux storage itself slower?

These are earlier saved runs on this Mac, not new tests. Linux was on kernel 51 with raised CPU limits (`~/ilinux-ssd-bench-20261204-010318`), not on 58.

| Median | Linux | macOS | |
|---|---:|---:|---|
| Sequential read, 1 thread | 10.32 GB/s | 11.14 GB/s | Linux 7% slower |
| Random 4 KiB read, 1 thread | 13,368/s | 14,187/s | Linux 6% slower |
| Random 4 KiB read, 8 threads | 102,271/s | 126,724/s | Linux 19% slower |
| Random 4 KiB read, 32 threads | 346,495/s | 246,528/s | Linux 41% faster |
| Random 4 KiB write, 1 thread | 34,513/s | 10,505/s | Linux 3.3 times as fast |
| **4 KiB write forced to the SSD, 1 thread** | **6.00 ms** | **3.85 ms** | **Linux takes 56% longer** |
| 4 KiB writes forced to the SSD, 4 threads | 311/s | 296/s | About equal |

- **The largest gap is a single forced write.** Package installs, Git and databases pay for these. Random reads at 8 threads come next.
- **Ignore the "2% of macOS" line** in the saved Linux summary. It compares Linux `fdatasync` with macOS `fsync`, which does not empty the drive's cache. The table uses `F_FULLFSYNC` from the December 11 Mac run, which does.
- **Possible cause, not tested:** a Btrfs commit asks for one cache flush, then a write-through superblock. This controller [acknowledges write-through too early](../../bridge79/io/README.md), so Linux replaces that step with a second flush.
- **Do not chase it with settings.** The driver's `flush_interval` option speeds this up by reporting data as saved before it reaches the drive. It is off by default and ignored on this chip. Leave it alone, and do not remove `fsync` calls. [Apple's advice](https://developer.apple.com/documentation/xcode/reducing-disk-writes) is to avoid needless forced flushes, which is the safe direction. I changed no `fsync` call.

## Limits

- **After a reboot**, Btrfs can renumber the volume. The first check may then read the content twice instead of once. The number has not changed since DSH was installed.
- **The quick scan does not read content.** Within one check that is covered by the DSH row. Never use `release_once.py` alone.
- **If the DSH row fails**, the complete Qwen4 check runs afterwards, so a failing check can take longer than today.
- **A future client** that changes how it calls its check will fail this row until the wrapper is updated.
- The CPU service keeps its state in memory under `/run`. I did not measure background Btrfs or journal writes, wakeups, energy or cold reads.
- **How this was done.** Tests and benchmarks ran in the required CPU and memory limits. Short file edits, manifest size sums and the patch check ran outside them.

## Before installing

1. If the headroom patch is wanted, run its `embed.py` first. It pins the current `health.py`.
2. From the project root, apply this patch with `patch -p1`.
3. With the owner present, compare the installed and patched checks. Each reads many gigabytes. Expect the same rows, and `read_calls_bytes` lower by about 7.3 GB:

   ```sh
   python3 -IBS summit/system/storage/iocost.py -- eyelinux-health --json >/dev/null
   python3 -IBS summit/system/storage/iocost.py -- python3 -IB summit/eyelinux/src/health.py --json >/dev/null
   ```
4. For the forced-write gap, repeat the SSD benchmark on 58 with the owner's approval. It writes 8 GiB several times, so it needs its own decision.
5. Install with `summit/eyelinux/bin/deploy.py update`. Use `restore` to undo it.

## Reproduce

```sh
cd summit/system/storage
tests/run
tests/box /usr/bin/python3 -IB /in/storage/tests/bench_verify.py
tests/box /usr/bin/python3 -IB /in/storage/tests/bench_hash.py
```

Run the benchmarks one at a time. Results are in verify.json, hash.json and ledger.json.
