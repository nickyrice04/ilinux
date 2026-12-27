# One candidate for Studio and Shots

**Review only.** [combined.patch](combined.patch) applies directly to the current project source and includes the earlier six-file proposal, [the timeline work](README.md) and the changes below. Use the single diff on a private copy. Applying the earlier patches as well will conflict. No installer, native library, launcher, project or receipt on the laptop has been updated by this proposal.

## Changes after review

A clip has a picture, timing, alternate media references and sometimes sound. Export used to hold every picture and sound entry in memory. The first timeline patch removed the second copy created by parsing JSON, but it still built the complete list. This version builds a clip only when an iterator reaches it. A later pass can iterate the same source again to check references and timing. The normal Python timeline API still returns lists.

The verifier enforces the 128 MiB size limit even if the bytes match exactly. A write stops before a piece would cross that limit. A short read of a receipt fails even if the incomplete prefix happens to be valid JSON. The reuse index now keeps a name, byte count and SHA-256 per output. It still validates the entire previous receipt and checks each copied movie against its digest.

## Measurements

These are Python allocations for fake shots with three variants and sound. Timeline peak covers checking one edit timeline, above the batch already in memory. Index size is the retained allocation after reading the old receipt. The comparison is with the first timeline patch on top of the earlier six-file proposal.

| Shots | Timeline peak before | Timeline peak now | Reuse index before | Reuse index now |
|---:|---:|---:|---:|---:|
| 12 | 49,857 B | 26,407 B | 65,915 B | 13,302 B |
| 36 | 115,841 B | 26,367 B | 191,159 B | 38,454 B |
| 72 | 214,825 B | 26,319 B | 380,111 B | 76,386 B |

The 72-shot check used about 88% less peak memory and retained about 80% less for reuse. The full application includes other allocations. The trace does not establish a maximum for arbitrary input. A reformatted file can still require the full JSON parse. The 64 MiB receipt limit applies before parsing. Native memory, disk traffic, speed and real exports remain unmeasured.

## Offline checks

Run in this directory. The scripts use private, disposable folders and synthetic input.

```bash
small=(nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- python3 -IB)
"${small[@]}" assemble.py
"${small[@]}" test_combined.py
for suite in studio shots interop; do
  "${small[@]}" combined_suite.py "$suite" || break
done
```

The combined diff reproduced with SHA-256 `4929960a939bd10187d9e9cf4cc16e78b3204a33d0c95eaeebf42fbe687796ed`. A separate private rehearsal checked application, every resulting source byte and reverse application using Git. Both the two original proposals in order and the combined diff passed their respective comparisons. Twelve new tests, 13 existing Studio tests, 19 existing Shots tests and seven interoperability tests passed. These include mixed sound, non-ASCII names, dropped clips, missing references, altered movies and truncated metadata.

A release would change the Shots build identity. Earlier exports still verify. Reusing them across that identity change remains disabled. The proposed four-million-frame batch limit still needs review before a release. Keep the active playback hold in place.
