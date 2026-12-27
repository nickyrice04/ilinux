# Memory headroom check · 21 December 2026

`headroom.py` takes one read-only sample of memory and file capacity to help explain a stall or shutdown. The installed launcher is unchanged.

The [16:13 sample on build 58](sample-20261221-161312.json) found 110.4 GiB of available RAM, about 61 GiB of free shared memory, no swap, zero recorded OOM kills on this boot and no measured 10-second or 60-second memory stalls. These readings describe one moment after the restart. They do not reconstruct conditions on the previous boot.

```sh
python3 -IB summit/resilience/headroom/headroom.py          # or --json
```

| Reading | Marked low at | What it can explain |
| --- | --- | --- |
| Shared-memory space | 90% used, or under 256 MiB free | The desktop or an app fails while RAM is still available |
| Shared-memory files | 90% of the limit | New shared files fail although space is free |
| Available RAM | Under 5%, or under 2 GiB | Stalls, or the kernel closing a process |
| Memory stalls | Over 10 s, 10% for some programs or 5% for all | Apps waiting for memory now |
| OOM kills since startup | Never. Shown as a note | An app that disappeared earlier |

Thresholds are proposed defaults. The helper compares raw counts before rounding for display. Exit 0 means no low reading, 1 means something is low and 2 means a reading is missing with no other low signal. A filesystem that reports no file limit shows “no limit reported”.

## Evidence from made-up samples

| Sample | Shared space free | RAM available | Marked low |
| --- | --- | --- | --- |
| Healthy | 61.0 GiB | 111.0 GiB | Nothing |
| Incident-like, RAM exhausted | 0 | 683 MiB | Space, RAM and stalls |
| Incident-like, after the kill | 0 | 53.4 GiB | Space only |
| Shared memory near full, RAM fine | 3.1 GiB | 111.0 GiB | Space only |

The third row matters most. In the [incident](../README.md), the desktop failed about two minutes after the kernel killed the large process. A check of available RAM alone would have shown nothing low in this sample. The shared-memory capacity and the shared total come from that report. The other values are invented, because no free-space sample was saved.

`test_headroom.py show` prints these samples in full.

## Limits

- It cannot name the program responsible, explain the cause, or tell whether a job will fit. Output has no process names, paths or identifiers.
- Free shared memory is a size limit, not reserved RAM. The tool notes when it exceeds the RAM available.
- The OOM count has no time or program. A limit set for a single app is not covered.
- It does not watch or repeat. During a severe stall it may be too slow to start.

## Launcher candidate

For a future supervised build, use [embedded-health.patch](embedded-health.patch) together with [the Overview notice](ui/README.md). The patch contains the reviewed sampler inside `health.py`. It adds no subprocess, new runtime file, login task or timer. It reads `/proc/meminfo` once per snapshot for both RAM and swap. All reads have a 64 KiB limit. A full installation check does not sample memory.

A low reading adds a note without changing the health exit code. A missing reading alone cannot clear a previous warning. The launcher can still show a new warning about shared memory when it cannot read RAM. A successful new sample without a warning clears the old notice.

```sh
python3 -IB summit/resilience/headroom/embed.py
git apply --check summit/resilience/headroom/embedded-health.patch
git apply --check summit/resilience/headroom/ui/eyelinux-ui.patch
```

The [recipe](embed.py) verifies the original launcher and sampler, then reproduces the integrated health checker with SHA-256 `2d1d50853bc4212238a752a774db7cc1870f6c1dcf6350de6edb1344bf046fb3`. Both diffs passed the application check on the current tree. The install and rollback process remains the standard [launcher deployment](https://github.com/nickyrice04/eyelinux/blob/main/apps/eyelinux/README.md). The Qt build, appearance, accessibility and a real patched launcher check remain open.

### Earlier proposal

`eyelinux-health.patch` adds one `headroom` key to the JSON and a `Note` line for each low reading in the text. Existing keys, failures and the exit status stay the same. If the helper is missing, slow or malformed, the output is identical to today's. The full check is unchanged.

```sh
git apply --check summit/resilience/headroom/eyelinux-health.patch
```

This earlier proposal uses a separate process and reads its output before checking the size. It remains only as a comparison. The embedded patch replaces it. Do not apply both.

## Tests

```sh
nice -n 19 prlimit --as=134217728 --cpu=15 --fsize=1048576 --core=0 -- \
  python3 -IB summit/resilience/headroom/test_headroom.py
```

All 15 helper and original proposal checks, 11 simulated UI checks and 6 combined checks pass. The [combined checks](test_embed.py) run the projected Python with fake kernel files, then pass the results through the simulated C++ and QML logic. Neither a graphical session nor an actual OOM event is used.

```sh
for f in ui/test_ui.py test_embed.py; do
  nice -n 19 prlimit --as=134217728 --cpu=12 --fsize=1048576 --core=0 -- \
    python3 -IB "summit/resilience/headroom/$f"
done
```
