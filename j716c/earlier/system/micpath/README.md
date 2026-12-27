# Built-in microphone on the J716c

**On kernel 58, yes: expect it to work. On kernel 79 with today's audio packages, no.** No browser or call app has been recorded as tested on either. Nothing was installed or recorded for this review.

| | Kernel 58 (running now) | Kernel 79 (Dec 21 visit) |
|---|---|---|
| Built-in microphone set up | Yes, including this start | **No.** The journal says `no microphone capture PCM on card AppleJ716HPAI after 20 s` |
| Speech recorded | Yes, on Dec 11, before and after a restart. You heard one played back | Not tried |
| Ordinary app | Not recorded | Not tried |
| Speaker service started | 7.9 s after the kernel | **28.1 s** |

Both timings are from the first start after a kernel change, one start each. A normal start on 58 takes about 4 s.

## Why 79 loses it

Kernels 71 and later [rename the microphone's sound card](https://github.com/aurora-silicon/linux/pull/5132) from `AppleJ716HPAI` to `AppleJ716Mic`. The installed `speakerguardd-v2` (alpha.2-20) only looks for the old name. It waits 20 s and gives up, and the speaker service waits behind it.

- **The package manager doesn't stop this.** Kernel 79 only refuses `speakerguardd-v2` older than -19.
- **The earlier checks couldn't see it.** They counted two sound cards on both kernels. The [after-boot list](../../ktrial/research/kernel-delta-71-84.md) covers speakers and headphones, not the microphone.

## Fix

**Keep the working 58 stack for now.** `speakerguardd-v2` alpha.2-23 [first included the fix](https://github.com/aurora-silicon/alarm-aurora/pull/621). The package comparison found no published set tested on both kernels on this Mac. The 79 prerelease came with -36 and matching PipeWire, speaker, mixer and audio packages. Check the full rollback set and test protected output and processed input on 58 with the owner before planning a 79 trial. No isolated daemon upgrade has been tried.

I ran both versions of the lookup code against the card name each kernel uses (results):

| Lookup code | 58 | 71 | 79 | 84 |
|---|---|---|---|---|
| Installed (-20) | Finds it | Misses | Misses | Misses |
| With the fix | Finds it | Finds it | Finds it | Finds it |

This covers finding the card only. The updated packages haven't run on this Mac.

**What I ruled out:** using only the newer `aurora-audio` rules. Neither the installed version nor the current source has a microphone filter for the J716.

## The checker

[micready.py](micready.py) reads text files only. It never opens a sound device or starts a recording.

```sh
w="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
# Before booting a kernel: will the installed audio tool find its microphone?
$w python3 -IB micready.py kernel --chassis J716 --wiring /usr/lib/speakerguardd-v2/wiring.py \
   --module /usr/lib/modules/7.3.0-1-79-ARCH/kernel/sound/soc/apple/snd-soc-t8152-aop-audio.ko
# Judge a saved copy of the system files, with optional notes from the owner
$w python3 -IB micready.py check --root DIR --notes notes.json
```

| Result | Meaning |
|---|---|
| `proven` | An ordinary app worked with this exact kernel and audio package |
| `unproven` | Everything recorded looks right, but no ordinary app is on record |
| `unknown` | **Data is missing.** Not a fault |
| `error` | **Data is present but unreadable or makes no sense** |
| `blocked` | A fact stops it, such as no card or no processed microphone |
| `off` | A choice: muted, lid closed or permission denied |
| `none` | This Mac has no built-in microphone |

From the saved records, this Mac is `unproven` on 58 and `blocked` on 79. I didn't point `check` at the running system.

## What doesn't count as proof

- **A sound card in the list.** On Dec 11 the raw microphones were present and unmuted but recorded near silence while you were talking (peak -59.4 dBFS). The processed microphone passed four of five recordings, with peaks from -37.4 to -8.7 dBFS. The fifth was near silence (-53.9), and the notes say you may not have been talking yet.
- **Speaker protection.** It is separate. The microphone worked while the speakers were locked. They share a setup step, which is how the missing microphone delayed the speakers.
- **The playback-only pin.** It is separate too. An app started with the current `--pin` gets no microphone even when the microphone works. The [audiopath patch](../audiopath/README.md) fixes that.

**No safety net:** if setup fails on 58, apps fall back to the near-silent raw microphones. An earlier add-on filter recorded 0.0 s. I didn't build another, because tuning one needs real recordings.

## Compared with macOS

| | macOS (Apple's documentation) | This Mac on Linux (source and records) |
|---|---|---|
| Lid closed | [Hardware disconnects the microphone](https://support.apple.com/guide/security/hardware-microphone-disconnect-secbbd20b00b/web) | **Agree.** Same hardware. An app may still list the microphone and record silence |
| Permission | [Per app, in Privacy & Security](https://support.apple.com/guide/mac-help/control-access-to-the-microphone-on-mac-mchla1b1e1fe/mac) | **Differ.** Browsers ask per site. Other Linux apps generally don't ask (general knowledge, not checked here) |
| In-use indicator | [Orange dot](https://support.apple.com/en-us/118449) | Look for the desktop indicator on both builds. The optional kernel indicator in 79 defaults to off. |

I measured nothing on macOS, and `summit/mac-reference` has no audio data.

## Checks with the owner present

You start and stop each app. Nothing needs saving.

**On 58**
1. Open the lid. Check that the bar's microphone isn't muted and the input is "MacBook Pro Microphone".
2. Open one browser or call app you already use, go to its microphone test, allow access and speak. The level should move.
3. Press the microphone mute key. The level should drop, then return when you unmute.
4. Close the app. The bar should stop showing the microphone in use.
5. If the level barely moves, stop and check which input is selected. Don't raise the gain.

**Before 79**

6. Run the `kernel` check above. If it says "does not find", update the packages first or accept a visit without the microphone.
7. After updating, restart into 58. Check that the speakers pass their self-check, then repeat steps 1–4.

**On 79**

8. Repeat steps 1–4. Observe the desktop's in-use indicator separately. Keep the installed privacy mode unchanged. A kernel indicator requires an enabled mode. The `needs_screen_indicator` field in the offline kernel checker only signals device tree support.
9. Test closing the lid with an external display, and sleep, only in their own sessions.

## How far to trust this

- **Measured:** the journal lines and timings, and the lookup results.
- **From source only** — the kernel indicator defaults to off on 79. A closed lid can also affect the microphone. Test the lid only in a separate supervised visit.
- **Unknown:** whether the microphone reached the desktop during the 79 visit in any form.
- **Tests:** 29 pass on made-up Macs. Of 11 deliberate breakages, one got through at first because of a weak test. I fixed the test and all 11 are now caught.
- **What I read on the live system:** package files, the setup result for this start, the driver's version file, and journal lines from the three speaker services plus kernel versions. No home folder settings.
- **Outside the CPU wrapper:** small shell tools such as `ls`, `date`, `sed` and `mkdir`. All Python, downloads and journal reads ran inside it.

```sh
$w python3 -IB tests/test_micready.py
$w python3 -IB tests/mutations.py
$w python3 -IB evidence/replay.py | cmp - evidence/results.json
```

recorded.json holds the facts and where each came from. PROVENANCE.txt lists sources and hashes. To remove everything, delete `summit/system/micpath`.
