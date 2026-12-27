# Does the health check tell the truth about the microphone?

> **Integration update.** Use the final combined trial for the next comparison. It handles missing identities, requires both exact microphone configuration targets and includes the existing headroom work. The individual checker changes below are preserved as research inputs.

**Not fully, and the staged health.diff would make it worse.** It would report audio as fine on kernel 79 with today's audio package, where the microphone is [known to be missing](../micpath/README.md). Use [healthcards.patch](healthcards.patch) instead. It goes on top of `releaseaudit/combined.patch`.

Everything here ran on made-up sound cards held in memory. Nothing is applied or installed.

## When it can be wrong

The check sees only two facts about sound: each card's name and whether a driver is attached.

| Kernel and `speakerguardd-v2` | Microphone | Today | health.diff | **This patch** |
|---|---|---|---|---|
| 58, any version | Works | Detected | Detected | Detected |
| 58, any version, setup failed | Near silent | **Detected** | **Detected** | **Detected** |
| 79, -20 (installed now) | Missing | Fails | **Detected** | Fails, "not confirmed" |
| 79, -23 or later | Works | Fails, wrongly | Detected | Fails, "not confirmed" |
| 79, -23 or later, setup failed | Not usable | Fails | **Detected** | Fails, "not confirmed" |
| Either card or its driver missing | Missing, or no speakers | Fails | Fails | Fails |

Bold cells look fine while the microphone isn't. "Detected" is what the Eyelinux window shows (full output).

- **Third row:** this is what happened on December 21. The two saved 79 reports still say "ready" with two sound cards, because they only count cards.
- **Second row:** nothing in the quick check can tell this apart from a working microphone.

## Can the data it already has settle it?

**Partly.** The card name says which package versions can find the microphone:

| Card name | Versions that find it, of the five tested |
|---|---|
| `AppleJ716HPAI` (58) | All: -20, -23, -25, -36, -42 |
| `AppleJ716Mic` (71 and later) | All except -20 |

The quick check doesn't know which package is installed, or whether setup worked. So on 79 the honest answer is "not confirmed".

**The full check already has a better clue, under the wrong name.** Its "Camera engine filter" step compares the sound service's settings links with a list saved at install. The service removes the microphone's links at login if setup failed. That step should then fail, on 58 as well as 79. I confirmed this from the code and with made-up links, not on the Mac. A saved report from just before the filter was installed shows the microphone link in place.

## What the patch changes

It changes only `health.py`. No new files are read and no programs are started.

- **Old card name:** same result as now.
- **Only the new name:** the audio value is empty, not true or false. The window shows "Unknown", and the check still fails with "Microphone not confirmed. This kernel needs speakerguardd-v2 alpha.2-23 or later."
- **Card or driver missing:** same failure as now.
- **Text output:** `OK audio` becomes `OK audio drivers`, and the same for the other devices. That is all the check knows.

**The port count needs no change.** It requires four port drivers: three USB-C ports plus MagSafe. The check never calls them four USB-C ports, and losing any one still fails.

## Decision for you

**Should "not confirmed" fail the check?** I kept it failing, because it fails today and the project already treats missing device information as a failure. The catch is that 79 keeps failing even after a package update fixes the microphone, and `--remember` won't save a list there. That is also true today.

I also tried making it only a note. Then 79 passes with the microphone missing, and the window shows "Unknown" with no reason.

**What would really fix it:** read the sound service's own result file, `/run/speakerguardd-graph/mic/state`. It says whether setup passed on this start, and -20 and -23 both use it. That would settle the 58 and 79 rows, but it is a new read, so I left it out. It still wouldn't prove that sound is recorded.

## Apply and undo

From the project root, after `combined.patch`. Don't apply `health.diff` as well.

```sh
patch -p1 --fuzz=0 < summit/system/healthcards/healthcards.patch
```

**Superseded.** See the checked health candidate and [recovery order](../dayone/README.md). The installer’s restore action reverts only the latest release. Publish the window and checker together after testing. Verify that the latest release is the intended update before restoring it. On a disposable source copy use the same patch with `-R` to reverse this edit.

## Tests

```sh
taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IBS summit/system/healthcards/test_healthcards.py
```

All 15 pass in about 0.2 seconds (log). They have their own patch reader and don't use the release audit's code. After loading, opening a file or starting a program fails the run.

- Nothing that fails today passes with the patch, and nothing that passes today fails.
- Card rows come from the real `readiness.py` code. The 58 case is this Mac's saved report.
- Eight deliberate breakages are all caught.
- The project's four device tests pass on the patched file. The rest are left for your combined runner.
- The tests refuse to run once `health.py` changes, so run them before applying.

## What failed or wasn't done

- One of my shell commands waited for input for two minutes. I stopped it and ran it again without the mistake. One test run stopped on a loading error in the test itself, which I fixed.
- **No macOS comparison.** Apple's sound input page gave no usable text in two tries, and `summit/mac-reference` has nothing on microphones.
- The 79 card name comes from the kernel module's text. The 79 visit saved only a count.
- Outside the CPU wrapper: small shell tools such as `ls`, `mkdir`, `cp` and `rm`. I also read the installed sound service's scripts and the `eyelinux-status` source.

## Still needs the Mac, with the owner present

1. On 58, run the patched `eyelinux-health --snapshot`. Expect the same result and exit status as the installed one.
2. On a future 79 visit, expect the "not confirmed" line, then check that the input level moves in an ordinary app.
3. After any audio package update, run the full check on 58. If "Camera engine filter" fails, run `ane/devices/m2m-rule/m2m_rule.py verify` to see which file changed. A changed set of sound links would also cause this.

To remove this work, delete `summit/system/healthcards`.
