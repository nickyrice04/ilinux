# Export and Filter: is "Saved" true?

**Not always, with the reviewed patches. Use [combined.patch](combined.patch) instead.** The reviewed pair never replaces an existing file and does stop the encoders. But on a FAT drive it can say "Saved" for a movie that a power cut would leave empty. In a folder that accepts files but cannot be read, it says "Export stopped" although the movie is there.

`combined.patch` applies directly to the current sources and changes only `share.py` and `frame-file.py`. It replaces the `parity/src` part of [media-guards.patch](../../resilience/apps/README.md) and all of [export-filter-on-guards.patch](../media/README.md). Do not apply those as well.

Everything here is simulated. Nothing is applied or installed, and no real process, disk or FFmpeg was tested.

SHA-256 of the patch: `5a3fd551cca00bbbb6c991444ebac8576a84090b92c13cc94d24943255860603`

## Results

**When nothing goes wrong,** by kind of disk:

| Destination | Today | Reviewed patches | Combined |
|---|---|---|---|
| Internal disk (btrfs) | Says "Saved" before anything is stored | Saved | Saved |
| exFAT | Fails after the full encode | Saved | Saved |
| FAT | Fails after the full encode | **Says "Saved", movie can be lost** | Saved |
| HFS | Fails after the full encode | **Says "Saved", movie can be lost** | Saved |
| Folder that accepts files but cannot be read | Says "Saved" before anything is stored | **Says "stopped", movie is there** | Saved |

**When one thing goes wrong,** the [oracle](oracle.py) runs the real launcher code on fake system calls. It changes one thing at each call: a stop signal, a kill, an error such as no space, a disk turning read-only, or another program taking the name.

| Broken promise, in simulated cases | Today | Reviewed | Combined |
|---|---:|---:|---:|
| Said "Saved", but a power cut would lose the movie | 12 | 62 | **0** |
| Movie is there, but the user is not told | 128 | 762 | **0** |
| Movie got its name before its content was stored | 200 | 0 | **0** |
| FFmpeg, Filter or FFprobe left running | 480 | 160 | **0** |
| Hidden folder left without saying so | 1,484 | 526 | **70** |
| Cases tried | 4,700 | 6,040 | 7,110 |

These counts are not probabilities, and versions that make more calls get more cases. The reviewed patch leaves only FFprobe running, which reads and soon ends by itself. The remaining 70 are all the same instant: a stop while the hidden folder is being created leaves it behind, empty. No version replaced an existing file.

## Your questions

- **Existing files:** kept, including one that appears during the encode. The finished encode is then deleted, as today.
- **False "Saved":** fixed. The movie is stored first, then named, then the name is stored. If Linux cannot confirm the last step, the tool exits 1 with: *"The movie was written, but Linux could not confirm that it is stored (reason). Check PATH before you unplug the drive or delete the original."* The desktop app shows this line as it is.
- **Fallbacks:** the no-replace rename still covers disks without hard links. A new fallback flushes the whole disk if the folder cannot be flushed.
- **Children after an interruption:** all are now tied to the launcher, including Filter's FFprobe. Filter gives its codecs 3 s in total to stop, where three stubborn ones could take 9 s. One stuck process no longer shields the others.

## What I corrected in the reviewed patch

1. **FAT needs a second flush.** Linux gives a renamed file an empty entry and fills it in only when the movie itself is flushed again.
2. **An unsupported folder flush was ignored.** HFS has none, so the name was never confirmed.
3. **An unreadable folder caused a false failure** after the movie was published.
4. **A stop or error after naming hid the result.** The tool now finishes and reports it.
5. **Repeated stops were ignored forever.** They work again after 15 s, until the movie has its name.
6. **A failed cleanup could replace the real message.** It is now a separate line.

The kernel lines behind this are in [anchors.txt](anchors.txt), from the build 58 source.

## Alternatives tried on the same cases

| Alternative | Result |
|---|---|
| Report an unconfirmed name, with no whole-disk fallback | Honest, but never says "Saved" on HFS or in an unreadable folder |
| Always flush the whole disk, once | Less code, but wrong on FAT and exFAT: that call does not empty the drive's own cache. It also waits for every other app's unsaved data |
| Name first, then flush once | One flush fewer, but a crash can leave a named, incomplete movie |

**Cost, estimated:** two flushes on the internal disk, the same as the reviewed patch. At the 6–7 ms in [saved results](../syncpath/README.md), that is about 13 ms per export, plus writing out the movie. FAT and exFAT need four. I took no timings.

## Compared with macOS

- **Agree:** Apple's movie writer [fails if the file already exists](https://developer.apple.com/documentation/avfoundation/avassetwriter/init(outputurl:filetype:)). macOS also has a [no-replace rename](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/bsd/man/man2/rename.2), on volumes that support it.
- **Differ:** plain `fsync` asks Linux for lasting storage on btrfs. On macOS that takes [`F_FULLFSYNC`](../syncpath/README.md).
- **Unknown:** I have no evidence of what a Mac export app reports when the final flush fails.

## Integrate

From the project root:

```sh
L="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
R=summit/system/exportreview

# 1. Offline, about 10 s. Expect "exactly" twice and 24 tests OK.
$L python3 -IB $R/compose.py check
$L python3 -IB $R/test_exportreview.py

# 2. Private copy. Every line must say OK.
mkdir -p $R/.copy/parity/src && cp parity/src/share.py parity/src/frame-file.py $R/.copy/parity/src/
( cd $R/.copy && $L sha256sum -c ../before.sha256 && $L git apply ../combined.patch && $L sha256sum -c ../after.sha256 &&
  $L git apply -R ../combined.patch && $L sha256sum -c ../before.sha256 )
rm -r $R/.copy

# 3. Private guest, mock codecs. Takes the shared test lock, so I did not run it.
python3 -IBS $R/guest_drive.py export-paths --run
python3 -IBS $R/guest_drive.py export-rights --run   # also flushes your whole internal disk once
```

I ran steps 1 and 2. **Step 3 has never run.** I only tested its logic with stand-ins and checked that it fits the existing [mock harness](../media/test_lifetime.py). The guest's own folders are in RAM, which the new guard refuses, so the driver adds one private disk folder.

**Step 3 passes if** both commands exit 0, save a receipt with `"valid": true` in `evidence/`, and print:

| Label | Case | Required |
|---|---|---|
| `export-paths` | Normal, and with hard links refused | Exit 0, "Saved 24 frames", exact bytes, mode 0600, no hidden folder |
| | Name taken during the encode, both ways | Exit 1, other file unchanged, no hidden folder |
| | Export and Filter killed; Export hung up and terminated | No codec left, nothing published. A hidden folder may remain only after a kill, and must not grow |
| | Folder in RAM | Exit 1, "uses RAM" |
| `export-rights` | Folder becomes unreadable during the encode | Exit 0 and "Saved" |
| | Folder becomes unwritable during the encode | Exit 1, no movie, hidden folder named in the message |

## Before a release

1. **Filter cannot be installed yet.** Its installer needs reports from tests that export to `/dev/shm`, which the guard refuses. Move these to a disk folder first: `frame-fixture.py:117`, `frame-jobs.py:31,55,68` and `export-install.py:53`. `desk-export.py:52,63` has the same problem.
2. **Install Export first, then Filter straight after.** In between, Filter refuses to run because it pins Export by hash.
3. **Update the pins** in `summit/resilience/apps/audit.py:18-19` and `parity/src/desk-mix.py:13`. The new hashes are in [after.sha256](after.sha256).
4. **Studio and Shots need the same review.** From reading the [combined candidate](../mediacompose/README.md), its publishing code also lacks the second FAT flush and ignores an unsupported folder flush. I did not test or change it.

## Not covered

- **A hard kill** still leaves a hidden folder with a partial movie. It stops growing.
- **Disks with neither hard links nor a safe rename,** such as some FUSE mounts, still fail after the full encode.
- **"Saved" means Linux reported success.** Some network and FUSE disks accept a flush without acting on it, and Linux never empties the drive's cache for HFS.
- **Cancel waits for a flush in progress,** which could be slow on a USB stick. If you quit the desktop app during one, it kills the tool after 5 s and the hidden folder stays.

**Physical checks, with you present:** real FFmpeg output on a short clip, a real FAT and a real exFAT stick, cancelling during a slow flush, and stopping an Apple ProRes read. A power-cut test needs its own plan.

## Files and method

[compose.py](compose.py) builds the patch from the four pinned inputs. [compare.py](compare.py) rewrites [results.json](results.json) in about 12 s. The tests also remove ten safeguards from the patch one at a time and confirm that each loss is noticed.

- The installed Export and Filter match the current sources by hash. I did not run them.
- Two small Apple documents are in sources, with [checksums](SOURCES.sha256).
- Small shell steps such as `mkdir`, `rm`, `ls` and writing files ran outside the CPU and memory wrapper. One scratch script was briefly in `/tmp` and is deleted. One read-only search for kernel sources covered the whole system disk.
