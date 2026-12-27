# Reusing a shot needs one hash, not two

**`--reuse` reads every reused movie twice, and the second read never rejects anything.** Its digest goes straight into the new receipt without being compared. If a movie changed after the first hash, today's Shots saves it and `verify` then passes.

[reuse.patch](reuse.patch) removes the second read and closes that gap. It is 12 lines added and 3 removed, on top of the [combined candidate](../mediacompose/README.md). I recommend it. Nothing is installed, and real FFmpeg and FFprobe have not been tried.

## What happens to a reused movie

| Step | Reads the whole movie | Can it reject? |
|---|---|---|
| Clone it, or copy it where cloning is unavailable | Copy only | Yes, if the old file changes meanwhile |
| First hash of the new file (`ledger.py`) | Yes | **Yes, against the old receipt** |
| FFprobe checks streams, packets and sound | Yes, from reading its source | Yes |
| Second hash of the same file (`encode.py`) | Yes | **No, it is only recorded** |

The current sources and the combined candidate behave the same here.

The patch notes the new file's identity (device, inode, size, both times) just before the first hash. After FFprobe, an unchanged identity means the proven digest still applies. Otherwise the file is read again and must match. A changed identity alone never fails an export.

## Measured

These are the kernel's own counters for one reused 1 MiB made-up movie on this Btrfs volume. They cover Shots' reads only, not FFprobe's.

| | Today | Patched |
|---|---|---|
| Clone: bytes read | 2,097,152 | **1,048,576** |
| Clone: read calls | 10 | **5** |
| Clone: bytes from the SSD | 1,048,576 | 1,048,576 |
| Copy: bytes read | 3,145,728 | **2,097,152** |
| Copy: read calls | 13 | **8** |

A new clone has nothing in memory, so its first hash comes from the SSD. In this test the second came from memory, so the saving was processor work, not disk traffic.

**Estimates, not measured:** Apple gives [about 147 Mbit/s](https://support.apple.com/en-us/102207) for 1080p29.97 ProRes 422. Each reused minute would then avoid about 1.1 GB and 4,200 read calls. I did not time anything.

## What gets rejected

Every change below keeps the same size and modification time. The tests run the real reuse code on fake files in memory.

| What changes | Today | Patched |
|---|---|---|
| Old movie, before or during the copy | Stopped | Stopped |
| New file, before the first hash or while FFprobe runs | Stopped | Stopped |
| New file, during the first hash or between it and the second | **Accepted, `verify` passes** | Stopped |
| New file, after the first hash, through a memory mapping that moves no timestamp | **Accepted, `verify` passes** | Saved, but `verify` rejects it |
| New file, after its receipt entry | Saved, but `verify` rejects it | Same |
| Permissions, attributes or inode number only | Saved, or stopped if FFprobe is running | Same, with a second read if needed |

The accepted cases need another program of yours to write into Shots' private hidden folder. I have no evidence that this has happened.

- **Nothing that is rejected today gets through.** The messages for a damaged old movie are the same, and FFprobe still never sees one.
- **Batches are byte-identical**, including `shots.json`, so old and new versions can verify each other's.
- **The reuse decision is unchanged.** It still depends on every source frame's path, device, inode, size and times, plus sound, settings and tool build.
- **Readers, such as a player with the old movie open, have no effect.**

## Other ways I tried

| Idea | Result |
|---|---|
| Hash once, after FFprobe | Same saving, and it also stops most mapped writes. But FFprobe then parses damaged movies before anything has checked them. |
| Hash while copying to another drive | Saves one more read. But a simulated bad write was saved, and only `verify` caught it. |
| Trust saved timestamps and skip the first hash | **Unsafe.** On this kernel, a second write through a mapping changed the contents but not the identity. |
| Keep both reads and compare them | The strictest option, with no saving. |
| Linux file lease on the new file | Works here and blocks mapped writers too. It saves no reads and needs signal handling. |
| fs-verity | Not in this kernel. On Btrfs it also sets a permanent volume flag that limits older kernels. |

The FFprobe pass has to stay. With an edited receipt whose hash matches a different movie, it is the only check left that can refuse.

## Compared with macOS

I made no Mac measurements, and the [Mac reference](../../mac-reference/README.md) has nothing on cloning.

- **Agree:** Apple's [`clonefile`](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/man/man2/clonefile.2) also shares blocks and keeps later writes private to each file.
- **Differ:** Apple's guide describes checksums [for APFS metadata](https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/APFS_Guide/FAQ/FAQ.html). Btrfs normally checks file data too. Neither notices an ordinary rewrite, so one content hash is needed on both.

## Apply and check

From the project root:

```sh
git apply summit/system/mediacompose/candidate.patch
git apply summit/system/shotreuse/reuse.patch      # add -R to undo
run='taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --'
$run python3 -IB summit/system/shotreuse/test_reuse.py
$run python3 -IB summit/system/shotreuse/probe.py  # rewrites measured.json
```

Patch SHA-256: `019bbcf8b2769c6f6f005902b5fdf2eaf35ea03ba85e2545ac9511eb283c2e2e`. It applies and reverses exactly on the main, 2.2 and 2.3 trees, after the combined candidate.

All 20 tests pass, and removing any of the patch's five safeguards makes one fail. The 12 reviewed timeline and reuse tests in `resilience/movie-read/test_combined.py` also pass on the patched code.

## For integration

- **Ship it in the same release as the combined candidate.** Any change to Shots makes older batches encode again once instead of being reused.
- **The Shots hashes and pins in the combined README no longer apply** once this is added. Regenerate them.
- **Run the 24 combined tests with both patches.** I did not, because they start child processes.

## Still needs a supervised check

1. **A real `--reuse` batch** with FFmpeg and FFprobe. The movies' hashes should match the old batch, and `verify` should pass.
2. **Reuse onto an exFAT drive.** Linux makes up inode numbers there. I only simulated that, and the patch reads again if one changes.
3. **Time saved** on a long ProRes batch, and whether the second read ever reaches the SSD when a batch is larger than free memory.

## Not changed

A movie altered between its receipt entry and publication is still saved, and only `verify` catches it. This affects new and reused movies, and early shots can wait there while later ones encode. Checking identities once more before the final rename would catch ordinary writes without reading. That is a separate change to `shots.py`.

## Method notes

- The in-memory tests replace FFprobe and the encoders with small stand-ins. They skip the scan, Blender and the final save to disk. The probe confirms that they count the same reads as the kernel.
- The kernel rules come from the 7.3 source under `summit/sleep/upstream/src58` and the probe. FFprobe's reading comes from the FFmpeg 9.0.2 source.
- Tests, probes and downloads used the requested limits. A few `cp`, `rm`, `ls` and hash commands did not. One short generator script was briefly in `/tmp` and is deleted, and one line that printed results ran without Python's isolated mode.
