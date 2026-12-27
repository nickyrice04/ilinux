# Monthly check of every file · December 24, 2026

Btrfs keeps a checksum of everything, but nothing ever compared them. First full check on December 24: 236.9 GB in 29 s, **no errors**.
`btrfs-scrub@-.timer` (part of btrfs-progs) now repeats it once a month at the lowest priority. macOS checks its own structures, not the contents of files.

- Look: `sudo btrfs scrub status /`. Undo: `sudo systemctl disable --now btrfs-scrub@-.timer`.
- One copy of the data exists, so a damaged file is found and named, not repaired. Only a backup repairs it, and there is none yet.
- Drive counters on December 24, 23:20: 0% worn, 10.6 TB written, 518 power cycles, **45 unclean power-offs**, 0 media errors. Kernel 58 tells the drive before switching off;
  a later one forgot to on M5 Pro and Max (upstream #8180). Compare the 45 after changing kernels.
