# When Studio and Shots say "Saved", is it?

**Not always. The problem affects both apps, and the three staged patches fix only part of it.** The worst case is Shots on a FAT drive. It says "Saved", but a power cut in the next moments can leave a batch folder that Linux treats as damaged.

[durable.patch](durable.patch) is a fourth patch that fixes this on Btrfs, ext4, XFS, FAT and exFAT. [combined.patch](combined.patch) is all four in one, ready for the current sources. I recommend shipping them together. Nothing is installed, and all results come from made-up disks in memory, not real drives.

## What goes wrong

| Situation | Installed now | With the three patches | With four |
|---|---|---|---|
| Studio, ordinary disk | Name can be lost in a power cut | Fixed | Fixed |
| Studio, FAT | Name can be lost | **Can leave an empty movie file** | Fixed |
| Studio, folder you can write to but not read | Name can be lost, no warning | Same | Fixed |
| Shots, ordinary disk or exFAT | Fine | Fine | Fine |
| Shots, FAT | **Can leave a damaged batch folder** | Same | Fixed |
| Shots, folder you can write to but not read | Saved, but reports "Permission denied" | Same | Fixed |
| Either, disk fails just after the name appears | A plain error, as if nothing was saved | Same | Says the export is there but unconfirmed |

**Why FAT is different.** A rename there first writes a name with no contents. Linux adds the contents when that file or folder is itself flushed again, and neither app does that. For a folder, Linux reports corruption and, by default, makes the whole drive read-only. Normal background writing usually closes this gap, so it matters if you unplug or lose power soon after "Saved".

## What the patch does

It adds 73 lines and removes 39 in `runtime.py`, `studio.py`, `ledger.py` and `shots.py`.

1. After a rename, it flushes the movie or batch folder again, then the new folder, then the old hidden one. Without the last step, two names could claim the same space on FAT.
2. If a folder cannot be opened or flushed, it flushes the whole disk instead.
3. It checks that the disk has not turned read-only, because Linux can then report success without writing.
4. If anything fails once the name exists, the message is: "The movie was written, but Linux could not confirm that it is stored (reason). Check … before you unplug the drive or delete the original."
5. A failed cleanup of the hidden folder no longer replaces that message.

The receipt format, `verify`, reuse and the "never replace a file" rule are unchanged. The seal's last look still comes directly before the rename.

## Results

The tests run both apps' real `main()` and save code. They inject every single fault at every step: disk errors, a full disk, a read-only disk, a cancel, or another file taking the name.

| Btrfs/ext4/XFS, FAT and exFAT | Cases | Wrong "Saved" | Saved, but reported only as a failure | "Cancelled" during final cleanup |
|---|---|---|---|---|
| Installed now | 752 | 15 | 111 | 24 |
| Three patches | 836 | 23 | 159 | 24 |
| **Four patches** | 1,166 | **0** | **0** | 24 |

These count simulated cases, not how likely each one is. Another 1,892 cases with two faults also passed. Details are in [results.json](results.json).

- All 25 tests pass, including 12 of the 13 existing seal tests on the four patches. The other one only compares `seal.patch` with the code before it.
- Removing any of 14 safeguards changes the results.
- **Cost:** no extra flush for Studio on Btrfs compared with the three patches, and two extra per Shots batch. At [6–7 ms each](../syncpath/README.md), that is an **estimated** 12–14 ms per batch. I timed nothing.

**The alternative, always flushing the whole disk,** was equally safe in the same cases. I rejected it because it also waits for every other program's unsaved data, which has no upper limit.

## Where "Saved" still claims too much

- **Network and FUSE drives** can accept a flush and do nothing. Linux gives no sign of it. One case gets worse: Shots in an unreadable folder there used to report a failure, and now says "Saved".
- **HFS** (the old format, not HFS+): Linux never empties the drive's own cache. Studio's movie reaches the drive but may not be permanent.
- **Drives that ignore flush requests** cannot be detected.
- **A folder made just before the export, on FAT:** its own name may not be stored yet. This is from reading the source, not tested.
- **`verify` right after an export** can read from memory, so it does not prove that the drive has the data. Eject and reconnect the drive first.

Not fixed, but nothing is lost silently:

- Shots cannot save to HFS or to FUSE drives without a safe rename. It only finds out after encoding everything, and then discards the batch.
- A cancel during the final cleanup still says "Cancelled" although the export is stored.
- If cleanup fails, a hidden `.eyelinux-…` folder can now stay behind without a message.

## Compared with macOS

I made no Mac measurements.

- **Agree:** both offer a rename that never replaces a file, on volumes that support it. Apple's movie writer also refuses an existing file.
- **Differ:** on macOS, `fsync` alone does not ask the drive to store data permanently. `F_FULLFSYNC` does. On the Linux disks fixed here, `fsync` already includes that request.

The sources are in the [export review](../exportreview/README.md) and [flush study](../syncpath/README.md).

## Apply

From the project root, use **one** of these:

```sh
git apply summit/system/moviedurable/combined.patch   # current sources; add -R to undo
# or, if the other three are already applied, in order:
git apply summit/system/moviedurable/durable.patch
```

| File | SHA-256 |
|---|---|
| `durable.patch` | `5be5b6e405e3ea33a0d2cafdb89cf3cca4c709caf6c098399e5b771f2c69979b` |
| `combined.patch` | `ec2ef91a64398283919109f4ce6a159893f63269ce4b8c7464d8ba379ce5137e` |

On private copies of main, 2.2 and 2.3, both routes gave identical files and `combined.patch` undid cleanly. `git apply --check` accepts it on the current sources. [before.sha256](before.sha256) and [after.sha256](after.sha256) list the main files.

```sh
run='taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --'
$run python3 -IB summit/system/moviedurable/compose.py check
$run python3 -IB summit/system/moviedurable/test_moviedurable.py   # about 10 s
```

## Changes to the release steps

These amend the [combined candidate's release section](../mediacompose/README.md#release).

1. **Run the staged test suites before applying.** They are pinned to today's sources and refuse changed ones.
2. **Build Shots from a new versioned copy of the 2.2 tree.** The installed Shots does not come from the main sources.
3. **Do not use the Studio and Shots hashes in that README.** `build.py pins` only knows the first patch. Compute new ones from the final archives, then update the same pins.
4. **Ship all four patches in one release.** Older batches still verify, but are encoded again once.
5. **Its note about write-only folders is out of date** once this is added.
6. **A cancel just after the name appears** now exits with code 1 and the message above, not 130. Check that the Files guide shows it.
7. `bridge79`'s `runtime.diff` needs the same rebuild as before. This patch adds no new conflict.

## Still needs a check

1. **Existing tests with all four patches:** the 24 combined tests and the projects' own 13 and 19. I did not run them, because they start programs or flush real files. I repeated their two "never replace a file" checks in memory.
2. **A real FAT disk image in a guest:** save a Studio movie and a Shots batch, copy the image right after "Saved", then run `fsck.fat -n` on the copy and open both. Repeat with exFAT.
3. **A real export** on Btrfs and on a USB drive, then eject, reconnect and `verify`.

## Method notes

- The disk rules come from the Linux 58 source. [anchors.txt](anchors.txt) lists the lines, and a test checks them. [model.py](model.py) keeps only what was explicitly flushed, so it is stricter than a real disk. It treats Btrfs, ext4 and XFS alike.
- Planning, FFmpeg, FFprobe, timelines and the receipt are stand-ins in these tests.
- The tests block real flushes, new programs, file writes and device access.
- Tests and most inspection used the requested limits. A few small shell steps (`mkdir`, `ls`, `rm`, `mv`, `sed`, writing these files) did not. I ran `git apply` on scratch copies in this folder, then deleted them.
