# Low-memory notice in the Eyelinux window · 21 December 2026

`eyelinux-ui.patch` lets the Overview page explain that shared memory is running out while RAM still looks fine. It is staged only: not applied, compiled or opened.

When a reading is low, one notice appears below the Overview buttons:

> ⚠ Shared memory is nearly full: 0 MiB of 61.0 GiB free. Apps can fail or close when they need more, even with 53.4 GiB of RAM available.
> Save your work if you can, then close programs you no longer need. This does not always free shared memory. If it stays low, save everything and restart when convenient.
> Measured at 14:03:12. Refresh for a new reading.

The numbers come from a made-up sample. Low file capacity, low RAM and memory stalls each have their own sentence.

## Behavior

- **Nothing low:** the window looks the same as today. It does not say that memory is fine, because the sample cannot tell whether a job will fit.
- **No sample:** the window also looks the same as today. This covers a missing helper, an older `eyelinux-health` and malformed data.
- **Older sample:** the full check (**V**) has no memory sample, and a slow helper can miss one. The last notice then stays, with its own time and "The latest check has no newer memory reading." A new sample replaces it.
- **Failed check:** the notice is cleared with the other readings, as today. This can happen when memory is very low, so a missing notice does not mean the problem is over.
- **Age:** nothing runs on a timer. The notice shows the time it was measured, as the footer does, but not the date.
- **Privacy:** the backend passes on validated numbers and four known signals. The helper's own text never reaches the window.
- **Language:** English and Danish. Other languages show English, as for any missing string.

The patch only adds lines, in `backend.cpp`, `Main.qml`, `da.json` and `eyelinux_tests.cpp`. Refresh, launch and AI actions are untouched.

## Apply

The preferred [embedded sampler](../README.md) provides the extra snapshot field. The two diffs affect separate files. In the absence of a memory sample the launcher needs no configuration and shows no new notice.

```sh
git apply --check summit/resilience/headroom/ui/eyelinux-ui.patch
```

## Tests

```sh
nice -n 19 prlimit --as=134217728 --cpu=15 --core=0 --fsize=1048576 -- \
  python3 -IB summit/resilience/headroom/ui/test_ui.py
```

All 11 pass on the current sources and on a patched scratch copy. The test reads the new functions out of the patched C++ and QML and runs them in a small interpreter, using the made-up samples from `../test_headroom.py`. Two deliberately broken rules are caught. This checks the logic and wording, not Qt itself.

## Still needs a supervised build

1. Run `summit/eyelinux/bin/test`. It compiles the patch and runs the existing tests plus two new ones, `headroomFields` and `headroomNotice`.
2. Look at `ui-headroom-low.png` and `ui-headroom-small-danish.png` in `summit/eyelinux/build/tests` for wrapping, contrast and how much is visible without scrolling at 670×476.
3. Check a right-to-left layout and a screen reader. The notice uses the alert role, and how it is announced is unknown.
4. Deploy the window and `health.py` in the usual way, then refresh once.
