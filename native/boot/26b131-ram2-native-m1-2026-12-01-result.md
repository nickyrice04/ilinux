# RAM2 native video: last confirmed stage START CORES — 2026-12-01

**Observed:** the exact `J716C-26B131-RAM2 AURA ENTRY` banner and checkpoints
`R2 01` through **`R2 10 START CORES`**. The Aura logo and step 10 remain visible
through the clip's end. No step-11 result, later checkpoint or Linux result is
captured. Human confirms Macintosh HD desktop and default restored.

## Video evidence

The private owner-supplied recording is 120.958 seconds, 1920×1080, approximately
30 fps. M1 decoded all **3,629 frames**, inspected contact sheets and full-size
detail frames, and checked **205 filtered visual-text samples**. Both audio
tracks were left unanalyzed. Media, extracted frames and raw local analysis
remain ignored and are not published.

| Approximate clip time | Readable observation |
| --- | --- |
| 0–3 s | Startup Options, with the Lab entry available. |
| 4–15.9 s | Startup Options disappears; black/Apple startup screens precede Aura. |
| About 16–18 s | RAM2 Aura entry appears; early numbered checkpoints begin. |
| 18.8–18.9 s | Detail frames show DT found and kernel unpacked. |
| By 19.2 s | The accumulated panel clearly includes checkpoints 01–10. |
| 19.2–120.9 s | `R2 10 START CORES` remains the last readable line with the Aura logo. |

The directly inspected step-10 span is approximately **101.7 seconds**. No
unexpected return to Apple or repeated Aura-entry sequence was observed after
entry. This differs from RAM1's five repeated entry episodes and final Apple
startup warning. It establishes further visible progress and a longer retained
loader display, not a completed or demonstrably live Linux boot.

The owner separately reports the same screen remained **beyond the 120-second
limit** before returning. Clip duration is not elapsed time since Lab selection;
the selection occurs after recording starts. The clip alone does not establish
120 seconds after selection, the independent stopwatch, or the exact off-camera
power-off time. Manual selection count was not separately confirmed. This visit
is consumed; no further Lab selection or retry is requested.

## What step 10 means

The reviewed [RAM2 overlay](../../kernel/experiments/j716c-inline-candidate/prepare_ram2.py)
prints step 10 immediately before `smp_start_secondaries()`. After that routine
returns, it prints either **`R2 11 SMP RETURNED OK`** or
**`R2 11 SMP INCOMPLETE`**, then proceeds toward DT preparation and kernel entry.
Thus step 10 is a pre-call checkpoint, not the final step or confirmation that
secondary cores started. Even step 11 would be the loader's return status;
Linux must independently report online and successfully exercised cores.

**Confirmed:** execution reaches the pre-SMP display point after the earlier
loader/configuration checkpoints. **Likely investigation interval:** the
step-10 marker's return, secondary-core startup, and the path to a visible
step-11 marker. **Unknown:** whether startup blocks, faults, returns without a
visible marker, or encounters another display/control-path problem. A retained
framebuffer is not a heartbeat. The video does not establish a firmware stop,
which CPU or register is involved, or that the RAM2 config repair alone caused
the changed outcome. CPU count, RAM checksum, timers and performance remain
unmeasured; Linux entry is **UNCONFIRMED**, not proved impossible or proved absent.

## Owner request: use the reported working J716c code

The owner asks why a reported working 16-inch M5 Max setup is not being adopted
directly. The primary [community discussion](https://github.com/betizzel/omarchy-m5/issues/12)
includes erikwb's November 16 report linking
[`ewb/j716c-daily`](https://github.com/aurora-silicon/linux/tree/ewb/j716c-daily)
as a working M5 Max 16-inch setup. The maintainer directs J716c owners there;
the generic image discussed in that exchange targets J714s. This supports a
working exact-board Linux lead, not a verified persistent J716c Omarchy image.

The project already adopted a separate published exact-board stack: kernel
`a59e709c737777495c84541c6afb6c862bb79227` and Aura
`9da61857f9d9262bd64c023fbc1b18315b12d0af`, recorded in the
[matched-stack manifest](../stack/j716c-community/manifest.json). Its published
Aura qualification is a Stage2 handoff; our direct enrolled inline diagnostic
and added markers/config adapter are a different deployment path.

**M5 requested next:** before proposing another native attempt, identify the
exact working J716c branch/commit and compare the complete loader/Stage1–Stage2
route, SMP initialization/start sequence, firmware baseline, DT/config and
necessary local changes. State which code is already reused, what differs, and
why any remaining difference is necessary. Prefer reusing a matching working
path over inventing another equivalent mechanism. The current last checkpoint
places the immediate investigation before visible Linux entry; a kernel or
desktop change alone is not evidence that this loader interval is repaired.
This report requests offline comparison, not an installer or branch-switch run.
Direct browsing of the branch was refused and the pinned publication page
returned 503; no claim of a fresh branch diff is made here.

## Return, qualification limits and closure

The owner confirms **Macintosh HD desktop and default** after the test.
Independent saved-default, policy and exact selected-object checks belong to M5.
At intake and subsequent fetches, main was still `1e415e0`; no new installed-RAM2
readback or native handoff was available to M1. The visible RAM2 label is not a
substitute for an exact installed-image digest. M1 issued no new boot/retry cue
and supplied the first-outcome/120-second stop guidance when told booting had
begun. No retrospective prequalification is claimed.

The copy server remained stopped; M1 started no recording, device/proxy, VM or
restart. **849 preservation checks across 22 prior groups passed unchanged**,
including consumed receipts. This closed video session freezes 53 ignored
evidence files, excluding the compiler module cache. M5 next owns read-only
return-state verification and the focused offline startup/reuse comparison.

See the [machine-readable result](26b131-ram2-native-m1-2026-12-01-result.json).
