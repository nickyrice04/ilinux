# Filter tests on disk instead of RAM

**[qualification.patch](qualification.patch) lets Filter's required tests run again, but nothing can be installed yet.** Export comes first, and its own test needs the ProRes hardware. That needs a session with you present.

The patch is staged only. I ran no codec, made no movie and used no real test. It changes three test and installer files and adds one small helper. It shares no file with [combined.patch](../exportreview/combined.patch), and the two apply in either order.

| File | SHA-256 |
|---|---|
| `qualification.patch` | `b0d8cd24a3881a7fb4323eff42156bf840e956db977623ef010f4bd0b23498ce` |
| `combined.patch`, as reviewed | `5a3fd551cca00bbbb6c991444ebac8576a84090b92c13cc94d24943255860603` |

## What changes

Test movies now go to one private folder, `parity/runs/media-test`. The new [disk_room.py](disk_room.py) looks after it.

| Risk | Before | With the patch |
|---|---|---|
| Kind of storage | Always RAM (`/dev/shm`) | Only btrfs, ext4 or xfs on an NVMe drive or an encrypted (device-mapper) volume. RAM, network, FUSE and anything unclear are refused |
| Size of one file | No limit | 64 MiB, enforced by Linux. The largest saved test export is under 1 MB |
| Size of all files | No limit | 256 MiB, checked while the Filter tests run and at the end |
| Free space | 10 GiB of RAM, checked once for Filter only | 10 GiB of disk must stay free, checked before and during the Filter tests |
| Links | Not checked | A folder that is a link, or that other users can open, is refused. Cleanup never follows a link |
| Failed or stopped test | Folder removed | Folder removed. If that fails, the test fails |
| Killed test | Movies stay in RAM, and every kill adds more | One folder stays on disk. The next test names it and refuses to start |

- **Pins:** a Filter receipt now also covers `disk_room.py` and `share.py`. Receipts from the tests in RAM no longer count.
- **Speed comparisons** in `frame-jobs.py` use the same folder, with a higher limit for their unpacked frames. No installer needs them. Do not compare new timings with the saved ones, because they now include disk writes and flushes.

## What is still blocked

| Install | Blocked by | Needs you present? |
|---|---|---|
| **Export** | `media-install.py` wants a passing `share-check.py` run for the new `share.py`. None exists. [The earlier review](../exportreview/README.md) did not mention this | **Yes.** Two of its clips are read with the ProRes hardware, and the [media hold](../../resilience/README.md) applies |
| **Filter** | Export must be installed first, because Filter checks it by hash. Then `verify` and `tests` must pass | **Yes.** CPU codecs only, but it takes the shared test lock and needs AC, a cool idle machine and the usual power profile |
| **Desktop app** | Its installed files do not change, so it needs no reinstall. A fresh install stays blocked until Filter is in | Only for the final `verify` |

Between the Export and Filter installs, Filter and filtered exports in the desktop app refuse to run. In the saved runs, `verify` and `tests` took about 25 s each.

## Attended session

From the project root. Stop at the first failure.

```sh
R=summit/system
# 1. Offline, a few seconds. Works only before step 2
python3 -IB $R/filterqual/build.py check && python3 -IB $R/filterqual/test_filterqual.py

# 2. Apply both. Every line must say OK
git apply $R/exportreview/combined.patch && git apply $R/filterqual/qualification.patch
sha256sum -c $R/exportreview/after.sha256 $R/filterqual/after.sha256

# 3. Export. Uses the ProRes hardware
python3 -IB parity/src/share-check.py --run source
python3 -IB parity/src/media-install.py remove && python3 -IB parity/src/media-install.py install

# 4. Filter. Each test prints its result folder. Compare the movies with the saved ones
python3 -IB parity/src/frame-jobs.py verify
python3 -IB parity/src/frame-jobs.py tests
python3 -IB $R/filterqual/expected.py parity/runs/clip-verify-NEW   # then clip-tests-NEW
python3 -IB parity/src/filter-install.py remove && python3 -IB parity/src/filter-install.py install
python3 -IB parity/src/frame-jobs.py final                          # then expected.py again

# 5. Desktop app
python3 -IB parity/src/export-install.py verify
```

**Pass:** every command exits 0, `expected.py` reports identical movies, and `parity/runs/media-test` is gone.

**To go back:** reverse both patches with `git apply -R`, then remove and install Export. Its old receipt matches the old source again. If the new Filter was installed, remove it before reversing the patches and reinstall the old one after Export. I checked this by reading only.

Then update the pins listed in [the export review](../exportreview/README.md#before-a-release), item 3.

## What I checked

**17 offline tests pass** in about a second. They run the real patched programs on tiny made-up files, with stand-ins for the disk type, free space, clock, sensors and codecs.

- **Failures:** a failed codec, a full disk, an oversized file and an interruption each leave no movie and no receipt.
- **Safeguards:** I removed 16 from the helper, one at a time. The tests noticed every loss.
- **Pins:** changing any of five source files, or the installed Export, voids the receipt.
- **Reproducibility:** the five saved passing runs made 12 different movies, each identical every time. [expected.py](expected.py) compares a new run with them.
- **Patches:** both applied and reversed exactly in a private copy.

**Not checked:**

- The helper has never seen the real disk or its mount table. If the drive has an unexpected name, the tests refuse to start. An encrypted volume is accepted by name, without checking which drive holds it.
- I did not check whether the pinned FFmpeg libraries, compiler or power profile have changed since December 16. If they have, the tests refuse to start.
- That Export still passes `share-check.py` with `combined.patch`.

## Limits

- **`share-check.py` is unchanged.** It already writes to disk, under `parity/runs`, but has no size or free-space limit.
- **Two other tools still write movies to RAM:** `desk-export.py` (a 254 MB source in the saved runs) and the study mode of `frame-flow.py`. No installer needs them. Do not run them. With `combined.patch`, `desk-export.py` would fill RAM first and only then be refused.
- **The desktop app's install test** checks the total size and free space only between steps. The limit per file always applies.
- **A file that hits its limit** stops the codec with a signal, which can add a crash entry to the system log.

## Alternatives

| Option | Verdict |
|---|---|
| Only change the folder name to a disk path | Smaller patch, but no size or space limit, and every killed test leaves another folder |
| A small private RAM disk | Bounded, but Export now refuses RAM |
| **Test the new Export from source, before installing it** | Better order: both tools could be tested before either is installed, so Filter would not stop working in between. It changes what the tests run, so I left it out. Worth doing if you want no gap |

There is no macOS side to compare. This only concerns our own test tools.

[build.py](build.py) rebuilds the patch from pinned inputs. Small shell steps such as `mkdir`, `cp`, `rm` and writing files ran outside the CPU and memory wrapper.
