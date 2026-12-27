# Bluetooth headset switching on the J716c

**Leave stock in place for now. There is a real WirePlumber regression here, and a fix is staged for a supervised headset check.** Nothing was installed. No headset, audio service or recording was used.

## The problem

When an app opens a headset's microphone, Bluetooth changes from its music mode to its call mode, and back about 2 s after the microphone closes. The headset's output disappears and returns each time.

WirePlumber has a 2 s hold so that sound waits for the headset instead of moving to the speakers. **In the installed 0.5.18 that hold no longer works.** The [March change](https://github.com/PipeWire/wireplumber/commit/1cfeab9a86c6) that first shipped in 0.5.14 moved one trigger into `rescan-on-linkable.lua`, without the check for the hold. 0.5.21, the newest release, and the main branch have the same gap. I found no upstream report of it in a short search.

| | Basis |
|---|---|
| The check is missing | Read in the installed files, which match the public release |
| Call audio can move to the laptop speakers during each switch | **Predicted** by the source and my model, not observed |
| The gap is 40 ms going into a call and 33 ms coming out | One user's log, on 0.5.19 with another headset ([#1077](https://gitlab.freedesktop.org/pipewire/wireplumber/-/issues/1077)) |
| On 0.5.18, the default output jumps to the built-in card and back | Another user's log ([#1050](https://gitlab.freedesktop.org/pipewire/wireplumber/-/issues/1050)) |

**Why not change it today:** 40 ms may be inaudible, and I don't know whether this laptop's speakers can start that fast. A slower headset would make it obvious.

## Candidates

Both are edited copies of one script, `linking/rescan.lua`. They add no process or service.

- **1-guard**: puts the missing check back.
- **2-device**: also waits for that headset's output specifically, and stops waiting if the headset has disconnected.

Model results, as ms on the speakers / ms silent, summed over all streams in a 5 s run:

| Event | 0.5.13 | Stock 0.5.18 | 1-guard | **2-device** |
|---|---|---|---|---|
| Call starts, 40 ms gap | 0 / 40 | 40 / 0 | 0 / 40 | **0 / 40** |
| Slow switch, 800 ms | 0 / 800 | 800 / 0 | 0 / 800 | **0 / 800** |
| Slow switch, microphone returns 300 ms before the output | 300 / 500 | 800 / 0 | 300 / 500 | **0 / 800** |
| Slow switch, another app starts sound | 1200 / 200 | 1400 / 0 | 1200 / 200 | **0 / 1400** |
| Old microphone and new output change together | 0 / 40 | 40 / 0 | 0 / **2040** | **0 / 40** |
| Headset turned off: silence before the speakers take over | 2000 | 0 | **2000** | **0–1** |

**2-device is better.** 1-guard brings back 2 s of avoidable silence when a headset is really turned off, which stock does not have today. These are model outputs, not timings from a real system.

## Other options

- **Turn off automatic switching** (`bluetooth.autoswitch-to-headset-profile = false`): no switching gaps and full music quality. The headset microphone is then available only after choosing call mode by hand. The installed audio rules have no J716 microphone entry, and I found no saved proof that the built-in one works. Confirm that first.
- **Choose the built-in microphone once**, if it works. WirePlumber remembers the choice above the headset's, so calls stay in music mode. This needs no patch.
- **Upgrade to 0.5.21:** it waits 4 s, not 2 s, before leaving call mode, which fixes #1050. It does not fix the hold. The same edits also fit its script.

## The playback-only pin

- **It avoids the speaker problem.** A pinned app stayed off the speakers in every case. The headset's output keeps the same name in both modes, so the pin should still match.
- **It can lower Bluetooth quality compared with the old pin.** The old pin silenced the microphone, so the headset stayed in music mode. With the microphone working, the headset goes to call mode. That is expected.
- **It does not stop media players from pausing.** WirePlumber pauses them at each switch (#1077). Turning that off would also remove the pause on a real unplug, so I left it alone.

## Compared with macOS

- **Agree:** [Apple describes](https://support.apple.com/en-us/102217) the same two modes, with lower quality until the microphone is no longer in use.
- **Unknown:** that page does not say where sound goes during the switch. Nothing was measured on a Mac, and `summit/mac-reference` has no Bluetooth audio data.

## Still needs physical checks

With the owner present and speaker volume low:

1. **Stock first.** Play sound to the headset, open and close a microphone test, and log link changes with `pw-mon`. If the stream never links to the speakers, drop this work.
2. Record the gap length, and listen for sound from the speakers.
3. Try 2-device: copy `candidate/2-device/linking/rescan.lua` to `~/.local/share/wireplumber/scripts/linking/rescan.lua` and restart WirePlumber. **Undo:** delete that file and restart again.
4. Repeat step 1. Then turn the headset off during playback. Sound should reach the speakers at once. A 2 s wait means the disconnect check did not match.
5. Reconnect the headset, and repeat with a pinned app.
6. If the headset uses LC3-SWB, check that calls work at all. [One report](https://gitlab.freedesktop.org/pipewire/wireplumber/-/issues/1058) on 0.5.18 had no sound in either direction.

**Remove the copied file before any WirePlumber upgrade.** It would override the new version's script.

## What worked, what failed

- **Worked:** 17 offline tests, including four deliberate breakages that were all caught. Both patches pass `patch --dry-run` against the installed script.
- **Failed:** I expected 1-guard to match 0.5.13 exactly. A test showed the 2040 ms case above, so I corrected the test and rejected 1-guard.
- **Not tested:** the Lua has not been parsed or run. The audiopath harness runs these installed scripts and is the natural next step. Real event order, codec negotiation and sound are not modelled.
- **Wrapper:** some small shell filters in pipelines (`head`, `cut`, `grep`) and `date` ran outside it. All Python, downloads and patch checks ran inside.

## Reproduce

```sh
cd summit/system/headset
w="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$w python3 -IB tests/test_headset.py
$w python3 -IB candidate/build.py --check
$w python3 -IB tests/model.py | cmp - evidence/model.json
```

Sources and hashes are in PROVENANCE.txt. To remove everything, delete `summit/system/headset`.
