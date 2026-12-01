# RAM1 native video result — 2026-11-30

**Observed: board-bound Aura entry; five repeated entry displays; final Apple
startup failure screen. Linux entry and the reset cause remain Unknown.**

The human submitted a local video after the installed-Lab test and reports being
back at the normal desktop. The human requested interpretation from the video.
No additional boot, enrollment, restore or settings operation was performed or
instructed during this review. This visit is consumed; hold further Lab selections.

The installed-object and policy qualification preceding this visit is M5's
[exact RAM1 readback](26b131-ram1-installed-readback.json). The separate saved
Macintosh HD default check was recorded in handoff `1b22dc5`, reviewed by M1 at
`a852679`. Those pre-test observations do not substitute for a post-test check.

## Visible timeline

The private clip is 72.062 seconds, 1920×1080, nominally 30.002 fps. All 2,162
video frames were decoded locally. M1 inspected full-frame contact sheets,
representative full-resolution stills and transition details; an all-frame
bright-banner scan and 104 filtered text-recognition samples aided the review.
The exact banner was visually read, rather than accepted from OCR spelling.
Audio was not analyzed. No media or raw diagnostic artifact is published.

Times below are approximate **clip-relative display times**, rounded to 0.1 s.
They are not time from Lab selection, CPU execution timings or a watchdog period.

| Clip time | Visible evidence |
| --- | --- |
| 0–3.6 s | Dark display/reflections; selection is not shown. |
| About 3.6–6.9 s | Centered Apple logo. |
| **6.9–10.8 s** | Aura logo and **J716C-26B131-RAM1 AURA ENTRY**. |
| **16.9–21.4 s** | Second appearance of the same Aura-entry screen. |
| **27.6–31.5 s** | Third Aura-entry screen. |
| **37.6–42.1 s** | Fourth Aura-entry screen. |
| **48.3–52.2 s** | Fifth Aura-entry screen. |
| Between Aura episodes | Dark display, then the Apple logo, then Aura again; no intervening on-screen Startup Options selection is visible. |
| About 55.1–66.7 s | Apple logo, with a progress bar visible later in this interval. |
| By 67.5 s through clip end | Apple warning: the selected disk's macOS needs reinstallation; Recovery and Startup Disk buttons are offered. |

The five entry onsets are approximately 10.1, 10.6, 10.0 and 10.7 seconds apart.
These are five displayed episodes in the submitted recording. The number of
manual Lab selections and off-camera inputs is not established by the clip.

The final warning reads: “The version of macOS on the selected disk needs to be
reinstalled. Use Recovery to reinstall macOS or select another startup disk.”
This reports a failed startup and available recovery choices. It does not identify
the failing instruction, reset source or a firmware prohibition on this payload.

## What this establishes

**Confirmed / Observed:** native execution reached RAM1's visible Aura checkpoint.
The original [marker source](../../kernel/experiments/j716c-inline-candidate/prepare_aura.py)
places AURA ENTRY after its board guard and before the explicit two-second delay,
OS-loader-version gate and embedded-payload run. The repeated label is meaningful
positive loader evidence. It does not establish that those later gates passed.

**Observed:** a repeated Apple → Aura-entry → dark-display pattern followed by
the Apple startup-failure screen. **Likely:** this is a boot/reset retry pattern.
**Unknown:** the initiating failure and whether a watchdog, firmware action,
low-level Aura failure, later payload failure or another mechanism caused it.
The human's firmware-forced-stop suggestion remains a Hypothesis.

No readable OS-loader version, tagged mismatch/refusal, Linux PID 1, collector
completion, CPU online/exercised count, RAM checksum or heartbeat result was
located. Linux entry is **UNCONFIRMED**, and CPU/RAM/liveness/performance are
**UNMEASURED**. Display sampling, glare, camera movement and OCR limitations mean
this review cannot exclude a very brief or unreadable message.

## Timing and return limits

The recording does not show the initial selection, independent stopwatch or
final desktop return. Selection-to-stop duration, timer use and external-storage
removal are unverified. The record continues through repeated boot-like cycles;
the planned first-reboot stop boundary did not end the visible sequence. M1 had
requested recording/timer confirmation and a pause before Continue; a final
readiness confirmation and final Continue cue were not exchanged in chat.
No M1 retry command or new Lab selection was issued.

The human reports return to the normal desktop. Post-test saved Macintosh HD
default, selected-object/policy state and stock-Lab restoration remain pending
independent M5 verification. No restore was reported in this visit. The copy
server remains closed; no M1 camera recording, restart, target query, proxy or
VM was started. Prior review and consumed-session receipts remain unchanged.

## M5 handoff

1. Independently verify the current desktop and saved Macintosh HD default,
   then perform only the bounded read-only state checks needed for closure.
2. Analyze the exact original Aura path around the confirmed entry checkpoint,
   its existing delay/version gate and subsequent payload/handoff operations.
   Consult already available private failure evidence locally if needed; publish
   only sanitized behavior and supported conclusions.
3. Decide the reviewed stock-Lab return step and propose any new instrumentation
   or repair separately. Boot021 remains unqualified on the refreshed Lab.
   Do not infer a retry or new native boot from this report.

The video advances native **Aura entry** from unobserved to observed. It supplies
no Linux, SMP, RAM or performance success result. See the
[machine-readable result](26b131-ram1-native-m1-2026-11-30-result.json).
