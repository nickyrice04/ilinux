# Keeping an app on one output without losing its microphone

**Status, Dec 22: patch ready, not applied. Tested offline against a fake audio graph. No real app, sound device or audio service has run with it.**

The worst avoidable problem in the per-app audio tool is `appaudio.py --pin`. It keeps an app on one output, such as a USB headset, so sound never jumps to the speakers when the headset is unplugged. It also silences that app's microphone. The [saved lab runs](../../sound/docs/FINDINGS.md) recorded sound in 0 of 37 time windows when pinned, and 37 of 37 when not.

This affects the apps that most need a pin. WirePlumber 0.5.18 already pauses media players when their output disappears (`linking.pause-playback`, on by default; I read this in the scripts and did not run it). That leaves games with voice chat and calls, which use a microphone.

The patch makes `--pin` apply to playback only.

## Cause

- **Microphone.** The tool sets `PIPEWIRE_NODE` and `PIPEWIRE_PROPS`. PipeWire applies both to every stream of the app, so the recording stream waits for a headphone output that can never be its source.
- **Pins that were lost.** The earlier report could not say what overrode a pinned app's own target. It is WirePlumber's `checkFollowDefault` in `linking-utils.lua`. When an app names an output that is also the default, WirePlumber marks the stream as "follow the default" and ignores the app's choice from then on. `node.dont-move` avoids that, so the patch keeps it.

## Comparison

Each approach went through the same unplug and replug sequence. There are six cases per row: three ways of choosing a microphone, each with the headset and then the speakers as the default output. "Held" means silent while the headset is gone, then back on it.

| Approach | App type | Playback held | Microphone same as without a pin |
|---|---|---|---|
| No pin | Native or PulseAudio | 0 of 6 | 6 of 6 |
| Current `--pin` | Native | 6 of 6 | **0 of 6, silent** |
| Current `--pin` | PulseAudio | 0 of 6 | 6 of 6 |
| **1. Patched `--pin`** | Native | 6 of 6 | 6 of 6 |
| 1. Patched `--pin` | PulseAudio | 0 of 6 | 6 of 6 |
| 1. With `--hold-pulse` | PulseAudio | 6 of 6 | 2 of 6 |
| 2. Rules per program | Native or PulseAudio | 6 of 6 | 6 of 6 |

Native covers mpv, SDL 3 games and ALSA apps. PulseAudio covers Chromium and most chat apps. The full rows are in matrix.json.

**Approach 1** gives the app a private PipeWire client configuration: links to the current system and user files plus one rule that matches playback streams. It adds no process or service. `verify` reports changed or missing files, and `undo` removes them. If the files go missing, the app starts unpinned but still has sound.

**Approach 2**, rules.py, writes rules matched on the program name into the user's PipeWire configuration.

| | 1. Patched `--pin` | 2. Rules per program |
|---|---|---|
| App opened from a file or another menu entry | Not pinned | Pinned |
| Other programs the app starts | Also pinned | Not pinned |
| PulseAudio apps | Work at once | Need `pipewire-pulse` to restart, normally the next login |
| Programs sharing one name, such as Python or Wine apps | Separate | All pinned together |

**Recommendation:** integrate approach 1. By default it fixes the microphone and changes nothing for PulseAudio apps. Keep approach 2 for an app that is usually opened from files, and as the better route for PulseAudio if the check below passes. Leave `--hold-pulse` off until then.

## What did not work

- **Holding PulseAudio apps by default.** I built this first and then made it a separate option. The PulseAudio server only answers a new stream once it is connected to an output. Chromium's current source waits for that answer with no time limit, so opening audio with the headset unplugged could hang its audio. Approach 2 has the same risk.
- **The same wait exists for native apps**, with the current pin and both candidates. SDL games wait in the same way. The tool now says to connect the output first.
- **`--hold-pulse` changes the microphone in 4 of 6 cases.** A microphone chosen in a mixer is ignored. One chosen inside the app goes silent when unplugged instead of switching to the built-in one.
- **JACK apps are no longer pinned**, and one started with `--pin` misses the per-app rules in `jack.conf`. A JACK app has one node for both directions, so this method cannot separate them.
- **An app that is already running ignores the launcher.** Close it first.

## Compared with macOS

- **Agree:** Core Audio has separate defaults for [input](https://developer.apple.com/documentation/coreaudio/kaudiohardwarepropertydefaultinputdevice) and [output](https://developer.apple.com/documentation/coreaudio/kaudiohardwarepropertydefaultoutputdevice). An app sets the device [on each audio unit](https://developer.apple.com/library/archive/technotes/tn2091/_index.html), so choosing an output does not choose a microphone. The patch restores that separation.
- **Agree:** Apple tells apps to [pause when headphones are disconnected](https://developer.apple.com/documentation/avfaudio/responding-to-audio-route-changes), because people do not expect their audio to become public. That guidance is for `AVAudioSession`, the iOS family's interface. WirePlumber does this for media players, and the pin covers other apps.
- **Differ:** on Linux the choice can be made from outside the app, which is how one setting reached both directions.

I read public documentation only. Nothing was measured on macOS.

## Still to check

1. **Private lab, no hardware.** This starts a sandboxed PipeWire, so it needs your go-ahead. Copy `summit/sound`, apply the patch to the copy, set a time window in `lab/run.py`, then run `smoke pin-capture tool`. The pinned recorder should hear the test tone in about 37 windows, up from 0, and every pin check in `tool` should still pass.
2. **Same lab, cause of lost pins.** Repeat `hotplug-solo-linger` with the speakers as the default output. The fake graph predicts the app returns after replug. It never did in 10 lab runs where the pinned output was the default.
3. **Same lab, PulseAudio.** This needs a new scenario with `pipewire-pulse`, `pacat` and `parecord`. Compare no pin, `--hold-pulse` and approach 2 through unplug, replug, and opening audio while unplugged. Drop `--hold-pulse` if the waiting app does not recover when the output returns.
4. **With you, on a USB headset.** Pin one native game or voice app. Check that the microphone works, that unplugging stays silent, that replugging restores sound, and what the app does if started with the headset unplugged.

## How far to trust the tests

The tests run WirePlumber's installed linking scripts, unmodified, on an in-memory graph. They also use the installed `libpipewire` and `libpulse` to parse real configuration files, without connecting to anything. The harness reproduces the lab's recorded result for each earlier pin variant and for the pinned recorder.

Three parts are mine, written from the public source: the order in which PipeWire applies settings to a stream, the PulseAudio server's part, and the choice of default device. Timing, audio content, Bluetooth and media-role rules are not modelled.

## Integrate and reproduce

From the project root:

```sh
patch --dry-run -p1 < summit/system/audiopath/patches/1-launch.diff   # then again without --dry-run
w="taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$w python3 -IBS summit/system/audiopath/tests/test_pin.py                      # 13 tests, about 4 s
$w python3 -IB summit/system/audiopath/candidate/1-launch/test_appaudio.py     # 12 tests
$w python3 -IBS summit/system/audiopath/tests/matrix.py                        # the comparison
```

- **Results:** all 25 tests pass, as do the unpatched tool's own 12. Six deliberate breakages were each caught.
- **Existing tests:** the patch changes three in `test_appaudio.py`: two that asserted the old pin settings and one that needed a new argument.
- **After applying it:** update the `--pin` rows in `summit/sound/README.md` and measurements 8 and 9 in `FINDINGS.md`. The tool version becomes 2, so launchers made with version 1 would have to be removed first. The sound report says none are installed.
- **To undo the patch:** `patch -R -p1` with the same file.
- **Versions:** package versions, script hashes and source addresses are in inputs.json. The Chromium source is the current main branch, not the installed version 153.

Every Python and Lua run used the required wrapper on core 3. Plain shell tools and the public source downloads did not. Nothing outside this directory was changed, apart from temporary files in `/tmp`, since removed.
