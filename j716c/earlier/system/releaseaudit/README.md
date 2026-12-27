# Releasing the one-pass check and the memory warning together

> **Integration update.** Use the final combined trial for the next comparison. It handles missing identities, requires both exact microphone configuration targets and includes the existing headroom work. The individual checker changes below are preserved as research inputs.

**Yes, with [combined.patch](combined.patch). Not with the two proposals as written.** The [memory warning](../../resilience/headroom/README.md) does not affect verification. The [one-pass check](../storage/README.md) has two gaps when something changes during a check, and it can report a failure that is not real. The combined patch fixes these and still reads the shared DSH files once instead of three times.

Everything here ran on small synthetic installations. Nothing is applied or installed, and no real check was run.

## What I found in the one-pass check

With damage already present, it matched today's check in all 25 cases, including the reason shown. That covers edited, missing, moved, linked and wrong-type files, stale launchers and a renumbered volume. These cases differ:

| Qwen4 result | Today | One-pass proposal | Combined |
|---|---|---|---|
| After DSH was checked, a release switch installs a launcher that fails its own check | Fails | **Passes** | Fails |
| After DSH was checked, a runtime update installs a damaged file | Fails | **Passes** | Fails |
| `release_once.py` is missing, or a valid new client runs its check differently | Passes | **Fails** | Passes |
| Client edited, and old `release.py` bytecode exists | Fails | **Passes** | Fails |

- **The first two are unlikely.** An update has to land during the check. The proposal counted DSH's result without confirming that it was for the launcher and manifest now installed.
- **The third could happen during a rollback.** The message names `ai/release.py verify`, which would pass if you ran it.
- **The fourth needs a `__pycache__` folder** in `summit/ai`. There is none today.

## What the combined patch changes

- It notes the identity of the DSH launcher and its manifest before and after. This adds at most four `lstat` calls and stores nothing between runs.
- The quick Qwen4 check counts only if it passes, DSH passes and those two files did not change. Otherwise the complete `release.py verify` runs and decides.
- `release_once.py` compiles the current `release.py` instead of importing it.
- One project test is updated for the new order, and one is added.
- Another project test, `test_snapshot_exit_and_privacy`, would have read this machine's real memory state once the warning was added. It now uses a made-up reading.

## Alternatives compared

| | Times the shared files are read | Accepted something today's check rejects |
|---|---:|---|
| Today | 3 | |
| One-pass proposal | 1 | Yes, 3 cases above |
| Conservative: the Qwen4 client also reads everything | 2 | No, but not tested with old bytecode |
| **Combined** | **1** | **No** |

I recommend the combined patch. The conservative version gave the same results and costs one more read. It fits only if you want the Qwen4 row to read the content itself.

By the storage report's sizes, one read is 3.63 GB, so a full check would hash about 7.3 GB less. That is an estimate from manifests, not a measurement. After a reboot that renumbers the volume, the first check can read the files twice.

## Remaining differences from today

- **Sometimes stricter.** If damage appears after Qwen4 was checked but before DSH was, today only DSH fails. Now both fail.
- **Fewer repeat looks.** DSH's own model, profile and status checks run once per full check, not twice. A change after the last look waits for the next check. That is also true today, but the check now ends sooner.
- **A failing check can take longer,** because the complete check runs after the quick one.

## Compared with macOS

Both systems tie many content hashes to one trusted record. Apple's [code signing hashes](https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes) are per page, so the kernel can check a page as it loads. This check has no such help between runs, so Linux still needs one full read each time. A saved result from an earlier run would not replace it.

## Apply and undo

From the project root. Do not apply the two original patches as well.

```sh
python3 -IB summit/system/releaseaudit/compose.py       # confirms the pinned sources
patch -p1 --fuzz=0 < summit/system/releaseaudit/combined.patch
```

**Superseded.** See the checked health candidate and [recovery order](../dayone/README.md). The installer’s restore action reverts only the latest release. Publish the window and checker together after testing. Verify that the latest release is the intended update before restoring it. On a disposable source copy use the same patch with `-R` to reverse this edit.

- **Pinned tools stop working once it is applied.** `embed.py`, its tests and this folder's scripts all expect the original `health.py`.
- **Keep `release_once.py` writable only by you.** Otherwise the complete check runs every time. That is correct but slower.
- **The Eyelinux window ignores the warning** until its [separate UI patch](../../resilience/headroom/ui/README.md) is built. `eyelinux-health --snapshot` shows it right away.

## Tests

```sh
taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IB summit/system/releaseaudit/test_combined.py
```

All 12 pass in about 9 seconds (log). They cover 25 steady cases and 8 mid-check changes, each with DSH first and with Qwen4 first. Removing any of the three conditions changes a result. The run includes 18 project health tests and the 6 warning checks on the combined file.

The runtime, receipt and release checks are the project's own functions. The launcher, client and `eyelinux-status` around them are synthetic, and all of it runs in one Python process.

**Left out because they start programs:** the storage proposal's own test suite, `test_gio_real_visibility` and the `Deploy` tests.

## Still needs a check on the laptop

1. With the owner present, compare the installed and patched full checks using the two `iocost.py` commands in the [storage report](../storage/README.md#before-installing). Expect the same rows and about 7.3 GB fewer bytes read.
2. Run the patched `eyelinux-health --snapshot` once and confirm that the result and exit status match the installed one.

## Test limits I missed

- My first test run called `lstat` and `statvfs` on the real `/dev/shm` 12 times, through the project test described above. It opened no file there. The guard refused the `/proc/meminfo` reads that followed.
- Small shell file operations ran outside the CPU and memory wrapper, and the one Apple page download had no memory limit. Two temporary files in `/tmp` were removed.
