# Attended test: saving files during a copy

**Not run.** It needs the owner present, about 25 GiB of writes to a private folder on disk, and the shared test lock. Never use `/dev/shm` or `/tmp`.

**Question:** does an ordinary copy slow other saves on this Mac, and does writing in 8 MiB steps fix it?

## Setup

- AC power, build 58, normal settings, no other heavy job.
- One 4 GiB file of random data. Random data avoids compression and sharing.
- Two copy methods, both plain reads and writes from Python: the current `shutil.copyfileobj` with 4 MiB pieces, and `paced_copy` from the patch.
- Order: none, ordinary, stepped, stepped, ordinary, none.

## Measure

Run the probe from a separate terminal, so it has its own group. Every 500 ms, rotate through:

1. Write 1 MiB to a new file, no `fsync`.
2. Write 64 MiB to a new file, no `fsync`.
3. Write 4 KiB and `fsync`.

Delete each probe file afterwards. Record each duration, the copy time, `Dirty` and `Writeback` from `/proc/meminfo`, `/proc/pressure/io`, and once, `wbt_lat_usec` and `scheduler` for `nvme0n1`.

## Decide

| Result | Action |
|---|---|
| Median 64 MiB save at least halves with the stepped copy, and the copy is no more than 5% slower | Install the patch |
| `Dirty` plus `Writeback` stays under 160 MiB during the ordinary copy | The model is wrong about the cause. Drop the patch. |
| 4 KiB `fsync` slows by more than 3 times under **both** copies | The larger problem is Btrfs commits or drive flushes. Study that next. |
| No visible difference | Drop the patch |

Stop on any I/O error, less than 40 GiB free, lost AC power or a hotspot above 85 °C.

If the first result holds, repeat once on battery, then once with an external drive as the destination.
