# Eyelinux desktop performance, December 27, 2026

Measured on the M5 Max on AC, with Omarchy 4.6 and kernel 7.3.0-1-58-ARCH.
The project filters, login preloader and desktop meter are active. The
graphics driver, boot configuration, fan settings and models are unchanged.
[Installed versions and test results](results/live-final.txt) include the
checksums of the eight user files.

## Measured changes

| Task | Before | After | Scope |
|---|---:|---:|---|
| List project files | 647 ms | 69 ms | 9.4× faster |
| Find Python references | 401 ms | 61 ms | 6.6× faster |
| Find a term in documentation | 358 ms | 49 ms | 7.3× faster |
| Preload cold app files | 208 ms | 172 ms | 17% less elapsed time, 38% less CPU |
| Preload cached app files | 52 ms | 25 ms | 52% less elapsed time |
| Idle CPU time of the bar sampler | 0.816 ms/s | 0.509 ms/s | 38% less for this process |

### Searches

The project contains several complete kernel trees, extracted packages,
toolchains and generated build directories. The new project rules
skip those copies. Text search rules also skip large binary
assets, whose names remain available to `fd`. No files were deleted. The
[original count](results/initial.json) was 2.34 million files. About 147,000
are visible by default now. To include the excluded trees use
`rg --no-ignore-dot PATTERN path` or `fd --no-ignore PATTERN path`.

[Four alternating pairs per case](results/search-final.json) used six threads
and the same exclusion for an unreadable keyring directory on both sides.
The two queries returned the same file sets before, after and with the
ordinary default configuration. The test also checks that local patches,
tests, launchers and application code remain visible. A search for code
inside an excluded dependency will of course require the override above.
The final run isolates the root filters and measures child completion via
a pipe to avoid rounding short waits up to the next polling interval.

### Login

[The loader](../../launch/readahead/launch-readahead) opens each path once,
deduplicates aliases by inode and warms the page cache in bounded ranges.
It falls back to buffered reads if the filesystem cannot perform the transfer.
Of 62 stale entries, 48 were replaced and 14 obsolete entries removed.
The existing one-shot service completed with 2,418 readable entries, 967
distinct files, 2,227 MiB and no failed reads. That is about 81 MiB more
reclaimable cache than the previous login. No new service was added.

[Six alternating pairs](results/preload.json) used the same updated manifests
on both sides, restricted to applications, libraries and system resources.
Each run started with private copy-on-write clones. `fincore` verified zero
resident pages before and all 142,068 pages of 906 files after each pass.
The test did not flush the machine's page cache. The figures measure the
loader only. Login duration, app startup and battery life were not timed.
An [alternative using mmap](results/madvise.json) was slower and was discarded.

### Desktop and game meter

[The sampler](https://github.com/nickyrice04/eyelinux/blob/main/desktop/stats/src/stats.c) checks device-open events at
its existing update interval. This avoids repeatedly inspecting every
process and file descriptor on an unchanged desktop. A full check remains
every 60 seconds for transferred descriptors, or every 10 seconds without a
working watch or client. Windows shorter than the sampling interval can
still be missed.

The [128-second comparison](results/meter-final.json) ran both builds together.
The saving is about 0.031 percentage points of one core. During a
[seven-second rendering test](results/drawing-final.json) the old build
missed the new program. The new one saw 0.9% and 0.8% at seconds four and
six. Immediate discovery cost 4.3 ms of extra CPU over that 12-second run.
[Four isolated GPU loads](results/meter-load.txt) agreed with the client's
engine counters within 0.1 percentage point. The empty isolated desktop has
no visible client and correctly reports unavailable (`-1`).

The prepared kernel's M5 driver
uses `render`, `compute` and `tiling`. The current one uses `vertex`,
`fragment` and `compute`. Both the meter and the idle probe handle both
formats. Tests for the newer format use [fixtures](https://github.com/nickyrice04/eyelinux/blob/main/desktop/stats/test/discovery.c).
Kernel 100 has not been started.

## Remaining idle cost

During [110 seconds of light desktop activity](results/gpu-idle.json) the
graphics event thread used **39.7% of one CPU core**, roughly 2.2% of the
18-core CPU's available time. It ran 9,711 times/s while the GPU mailbox
received about five interrupts/s. The same 12 visible DRM clients produced
only 0.10 ms/s of vertex work, 0.15 ms/s of fragment work and no compute.
A [second minute after the graphics tests](results/after-drawing.json)
showed 39.8% of one core and 9,674 dispatches/s. Supply power is for the
whole computer. These counters do not measure a wattage penalty or a
battery-life gain.

The [first](results/timers.json) and [repeat](results/timers-repeat.json)
checks saw the driver's high-resolution rescan timer in 26 and 27 of 40
snapshots, respectively, with distinct deadlines. Each check started and
ended with no active render slots and all eight compute slots reusable.
The snapshot frequency does not estimate timer duty cycle. The kernel
walks the CPUs in sequence.

The [50 µs timer](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/g17/mod.rs#L2018-L2049)
can be rearmed by [several queue conditions](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/g17/runtime/events.rs#L403-L424).
One pending teardown does not establish which condition is true.
Disabling the timer could delay real GPU completions.

The optional [diagnostic patch](g17-poll-state.patch) prints the current
conditions when reading the capacity view. It changes no polling decisions
and cannot reveal a transient condition between reads. The
[offline build](results/patch-check.json) compiled the Rust driver object
against this project's 58-dart1 build metadata in a temporary directory.
No bootable module was produced or installed. The prepared kernel uses a
different driver. During a separately approved trial, compare equal-length
idle readings on both kernels before and after graphics activity, with
power source, display, keyboard lighting and desktop workload held steady.

## Reproduce or revert

From the project root, use normal user permissions. Each measurement
script takes `summit/rollout/lab.lock` itself.

```sh
python3 -IB summit/footprint/install.py check
python3 -IB summit/footprint/test_footprint.py
python3 -IB summit/rollout/launch/readahead/test_preload.py
flock summit/rollout/lab.lock bash -ec 'cd summit/rollout/stats && ./build.sh test && python3 -IB test/test.py'
python3 -IB summit/footprint/search.py
python3 -IB summit/footprint/launch.py
python3 -IB summit/footprint/meter.py idle
python3 -IB summit/footprint/meter.py drawing
python3 -IB summit/footprint/idle.py --seconds 110
```

For optional kernel 58 diagnostics, `python3 -IB summit/footprint/timers.py --sudo-read`
uses noninteractive sudo only to read two fixed diagnostic files. It saves
no process names, timer addresses or raw dumps. The optional
`python3 -IB summit/footprint/check_poll_patch.py` runs an offline compile
on AC and discards its output object.

To restore the previous local meter, loader and six manifests run
`python3 -IB summit/footprint/install.py undo`. It refuses unexpected local
edits. The running meter switches on the next normal login. The project
sources stay at the new version, so a mismatch is expected until
`python3 -IB summit/footprint/install.py apply` restores it. To disable the
search filters independently, rename the two new files at the project root
with `mv -n .ignore .ignore.off` and `mv -n .rgignore .rgignore.off`.
Reverse those renames to restore them.
