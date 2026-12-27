# Long projects: movie inspection, receipts and timelines · 21 December 2026

[`movie-read.patch`](movie-read.patch) stops Shots from building and parsing a whole timeline file in memory. It goes on top of the combined large-projects proposal. It is staged only. No existing file has changed.

The [combined review](COMBINED.md) includes further changes, measurements, 51 tests and a Git apply and rollback check in a scratch directory. The figures below describe the first proposal only.

## What costs memory

The figures are Python allocations measured on 30, 60 and 90 fake shots with three variants and sound, then extended in a straight line to the limit of 9,999 shots. No batch of that size was run.

| Step | Per shot | At 9,999 shots | With the patch |
| --- | --- | --- | --- |
| Export: write a timeline and read it back | 21.1 kB | 201 MiB | 26 MiB |
| `verify`: check one timeline | 15.8 kB | 151 MiB | 26 MiB |
| `verify`: receipt and timeline together (derived) | 21.1 kB | 201 MiB | 76 MiB |
| Read the prior receipt | 7.8 kB | 74 MiB | unchanged |
| `--reuse`: records kept for the whole export | 5.3 kB | 50 MiB | unchanged |

The timeline was the largest cost, and the export pays it after every movie has been encoded, so a failure there loses the batch. The combined proposal limits the file to 128 MiB but still parses all of it.

Movie inspection is already bounded, and `Studio` reads no receipts or JSON sidecars. The packet audit reads one line at a time and keeps one byte per frame, at most 9.5 MiB at its 10,000,000-frame limit. Packet data is read 1 MiB at a time.

## Change

- `timeline.py` encodes one clip at a time and compares those bytes with the file. The files are byte for byte the same as before.
- If the bytes differ, the original parse and comparison decide, with the 128 MiB limit. A file that was reformatted but means the same is still accepted, at the old memory cost.
- `ledger.py` calls the new check. The receipt format, version and messages stay the same.

## Checks

From the project root. The diff needs `read_sidecar()` from the combined proposal and does not fit the current sources without it.

```bash
cd summit/resilience/movie-read
python_small=(nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- python3 -IB)
"${python_small[@]}" test_movie_read.py
"${python_small[@]}" suite.py
```

- 11 new tests pass. They compare the files from 11 small projects, including Unicode, control-character and undecodable names, and check that old and new code verify each other's exports.
- 17 altered timelines get the same decision and message from the combined proposal and from this patch.
- The negative control forgets to look past the last expected byte. Exactly one case catches it, text added after the end.
- With 245-character names that JSON expands sixfold, 9,999 shots stay inside the existing limits: timeline 77 of 128 MiB, receipt 37 of 64 MiB, playlist 0.8 of 1 MiB.
- The existing 19 Shots tests pass on a private copy with both patches (`suite.py`).

Both programs apply the diffs in memory with exact context. `git apply` was not run.

## Limitations

- **Next largest cost.** Reading the receipt, 74 MiB at the limit. `--reuse` then keeps every full record although it uses three fields per movie. Keeping only those would be a small separate change.
- **Whole process.** The export also holds its own shot records, frame signatures and any reuse index. Those come on top of the table, and longer names raise every figure. ffprobe, FFmpeg, Blender and the native worker are not included.
- **ffprobe output.** Its stream report and error text are read without a size limit. Both are small for valid files. A damaged file could produce more. This was reviewed, not tested.
- **Order of errors.** If a receipt and its timeline are both damaged, the receipt problem may now be reported first.
- **Speed.** Clips use the same C encoder as before, but `verify` now encodes each timeline instead of parsing it. This was not timed.
- **Release.** Like the combined proposal, this changes the Shots build identity, so earlier exports cannot be reused, though they still verify. Land both together to requalify once. The reference OTIO reader and real exports still need a supervised run.
