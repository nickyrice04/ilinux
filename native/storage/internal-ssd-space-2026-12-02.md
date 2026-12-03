# Internal SSD: free space before a Linux partition, December 2, 2026

**512 GB used-space target met.** The main APFS container now uses 491.0 GB, including
the Macintosh HD installation. A persistent Linux install still needs its own partition
on the internal SSD.

## Layout before cleanup

| Item | Size |
| --- | ---: |
| Internal SSD | 2.0 TB |
| Main APFS container (everything below) | 1,995 GB |
| macOS user data (Data volume) | 1,376 GB |
| macOS system, Preboot and Recovery volumes | ~50 GB |
| Lab volumes (system and data) | 42 GB |
| Free in the container | 527 GB |
| Separate small ISC and recovery containers | ~6 GB |

The Lab volumes live inside the same container as Macintosh HD and stay there.

Linux cannot use any of this as it is. Every internal volume is encrypted at rest with keys
held by the Mac's Secure Enclave, and the Data volume additionally has FileVault. Linux
gets a partition of its own instead. macOS shrinks its container; Linux never needs to
decrypt macOS.

## Target and the space it needs

The owner's goal is about **1.5 TB for Linux**. macOS should keep roughly 15% of its
container free for updates and swap.

| Linux partition | macOS container | Data volume must shrink to | Data to free |
| --- | ---: | ---: | ---: |
| 1.5 TB (goal) | ~500 GB | ~350 GB | **~1,030 GB** |
| 1.0 TB (fallback) | ~1,000 GB | ~800 GB | ~580 GB |

## Where the space is

- **The owner's own data.** Most of the 1,376 GB is the owner's own files: large local
  AI model files (about 750 GB, with duplicates between tools) and build outputs of
  unrelated projects (about 215 GB), plus container images and caches. Deleting them or
  moving them to external storage is the owner's decision. Models that should run under
  Linux later belong on external storage or the future Linux partition, since Linux cannot
  read macOS's copy.
- **This project's leftovers.** About 85 GB of superseded build directories and October job
  outputs were estimated before the itemized review. The owner then approved a cleanup
  of superseded outputs. The current kits, base root, kernel inputs, firmware outputs
  and build VM image stay.

## December 2 cleanup

- Removed 57.6 GB of measured project files across 18 paths, including superseded
  root archives, October VM test copies, and regenerable synthetic benchmark models.
- Checked the SHA-256 pins for all three current v7 kits. The base root, build VM,
  kernel inputs, firmware outputs, and verified installer remain available.
- Verified removal of the downloaded model stores and the separate x86 project.
  The main APFS container still reported 1,471.7 GB allocated and 523.4 GB free
  after deletion. These figures include the 16.6 GB Macintosh HD System volume.
- APFS identifies the November 30 local Time Machine snapshot as limiting
  container shrink. It may retain the deleted blocks. The external backup drive
  was absent from the disk inventory during this check.
- The owner confirmed an external-disk backup and approved removing that local
  snapshot. After removal, macOS reported 491.0 GB allocated and 1,504.2 GB free
  in the main APFS container. The Macintosh HD System volume uses 16.6 GB, and
  Docker Desktop remains in place. The macOS update snapshots remain listed.

## Order of work before the partition step

1. Free the space above. Re-measure the Data volume.
2. Make a full backup of Macintosh HD.
3. Hold any staged macOS update until it has been checked against the Lab. The working
   boot depends on exact firmware versions. Checked December 3: the staged macOS 26.7.3
   (25G342) carries an older iBoot than the system firmware the Lab's 26B131 install
   brought, so it can install. Details are in `j716c-ssd-install-plan.md` (Risks).
4. Right before resizing, recheck for local Time Machine snapshots. If a new snapshot
   prevents shrinking, obtain approval to remove it.
5. With the owner's explicit approval, shrink the container with macOS's own tool
   (`diskutil apfs resizeContainer`) and create the Linux partition in the freed space.
6. From Linux, identify the drive read-only before anything writes to it. Today's images
   keep the NVMe controller disabled on purpose.

Still to decide: the final split, whether the Linux partition is encrypted, and whether a
small shared exFAT partition is wanted for moving files between the two systems.
