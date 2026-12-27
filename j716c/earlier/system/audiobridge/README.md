# Holding one app's sound on one output, without a separate relay

**December 22 update.** The private graph comparison has now run with the installed software on synthetic endpoints. Use it for the decision. The earlier model and prototype notes below explain the design. Both relay designs can affect another application. Keep the relay out of live use. Nothing was installed.

A short-lived virtual output helps with one thing: the app keeps running while its headphones are missing. It does not make the pin stricter or fix the microphone. Those depend on where the pin is applied.

So the candidate, pinrun.py, gives the app **its own short-lived copy of the installed PulseAudio server** (`pipewire-pulse`). One rule in that copy holds playback. The virtual output becomes an option inside the same process.

```sh
pinrun.py --sink NODE -- COMMAND                   # wait for the output if it is missing
pinrun.py --sink NODE --keep-playing -- COMMAND    # carry on, dropping sound until it returns
```

## Comparison

"Environment" is `--hold-pulse` from the 1-launch patch. "Relay" is the passive `pw-loopback` from [block.py](../checks/block.py). All rows are from the fake graph (full results).

| | Environment | Relay | **pinrun** | **pinrun `--keep-playing`** |
|---|---|---|---|---|
| Output unplugged | Waits | Carries on | Waits | Carries on |
| App names the speakers itself | **Plays on speakers** | **Plays on speakers** | Held | Held |
| Mixer moves the app's playback | Held | Held | Held | Held |
| Mixer moves the app's microphone | **Ignored** | **Ignored** | Works | Works |
| Microphone chosen in the app is unplugged | **Silent** | **Silent** | Falls back as normal | Falls back as normal |
| Helper process dies | No helper | App waits, silent | App's stream ends | App's stream ends |
| Can become the default output | No | Yes, if it is the only one | No | Yes, if it is the only one |

**Why it cannot leak when part of it vanishes.** With a separate relay, the app's stream belongs to the shared server and outlives the relay. Only the hold settings then keep it off the speakers; without `dont-fallback`, the fake graph moved it there. With pinrun, the app's stream belongs to the helper, so both go together. If only the virtual output is lost, or half of it, the app is silent.

**Recommendation**
1. Test plain `pinrun` as the replacement for `--hold-pulse`.
2. Keep `--keep-playing` in the lab until the default-output problem below is solved.
3. Drop the separate `pw-loopback` relay.
4. Run it together with the native pin. An app that finds no PulseAudio server may try ALSA or PipeWire directly, and pinrun does not cover those:
   `appaudio.py run --profile plain --pin NODE -- pinrun.py --sink NODE -- COMMAND`. Leave `--hold-pulse` off.

**With no extra process at all:** the same rule can live in the shared server, in one file under `~/.config/pipewire/pipewire-pulse.conf.d/`, matched on `appaudio.pin = "NODE"` and `media.class = "Stream/Output/Audio"`. The app is started with `PULSE_PROP=appaudio.pin=NODE`. It gives the same stream settings (tested) and is the lighter choice for a permanent pin. It needs a user configuration change and a new login, so I did not build it.

## Failure modes

| Event | Result | Evidence |
|---|---|---|
| Helper fails to start, hangs or ignores our settings | App is not started | Stand-in test |
| Helper crashes | App is silent until restarted; a message says so. An app on the old relay could recover, this one cannot | Stand-in test |
| Launcher is killed | The kernel stops the helper. The app keeps running, silent | Stand-in test |
| App exits, or forks and leaves a child | Helper stops after the last child exits | Stand-in test |
| Media player, output unplugged | WirePlumber still pauses it, even behind a relay, because it follows the relay's link group | Fake graph |
| Media player, output missing from the start | Not paused. With a relay it plays on unheard | Fake graph |
| WirePlumber or PipeWire restarts | Not tested | None |

The pause result narrows a concern in [GRAPH_FOLLOWUP.md](../checks/GRAPH_FOLLOWUP.md): unplugging should not make a relay use up a film if the player supports media controls. Starting without the headphones still would.

## What did not work

- **Hiding the relay from default selection.** I marked it as a WirePlumber "smart filter", which the default-output script skips. It still became the default when it was the only output, until the next device change. The default is chosen (priority -490) before the filter list is refreshed (-500). I removed the flags. The effect is limited: other apps' sound is dropped, not misrouted, and they move as soon as a real output appears.
- **A different media class for the relay** (`Audio/Sink/Virtual`) plus those flags did isolate it on the fake graph. But the PulseAudio server only treats `Audio/Sink` and `Audio/Duplex` as outputs, so clients may reject the reply. It needs a private graph test.
- **A fixed relay name**, as in the prototype. If someone picks the relay as default or mutes it, WirePlumber saves that under its name and applies it at the next launch. Two launches can also attach to each other's relay. pinrun uses a new name each time and turns off saved volume for it.
- **A preload library.** Rejected without building: it would depend on libpulse internals and miss apps that bundle their own copy.

## Limits to accept or fix

- **Without `--keep-playing`, an app that opens sound while the output is missing still waits.** Your earlier measurement was 1,069 ms, set by when the output returned, against 16 ms with a relay. Chromium has no time limit there, per the [audiopath report](../audiopath/README.md).
- Choosing another output in the app or a mixer does nothing while held, and nothing explains why.
- `--keep-playing` is stereo only and adds a second volume control.
- Cost: one more `pipewire-pulse` and one idle Python process per app. **Memory, CPU and latency are unmeasured.**
- It refuses to start if your PipeWire settings load modules or replace the server's file, because a second server would repeat them. There are none on this machine today.
- An app that is already running is not affected. Flatpak apps are unchecked.

## Compared with macOS

[GRAPH.md](../checks/GRAPH.md) already cites Apple's separate input and output devices. pinrun restores that separation for PulseAudio apps, and the environment method does not. The difference is who decides: on macOS the app picks its device, and here the user does it from outside. `summit/mac-reference` has nothing on audio, I worked offline, and nothing was measured on macOS.

## For your private graph run

Three changes to the existing guest:
- Remove `PULSE_SERVER` from pinrun's environment; it refuses to run if one is set.
- `pa-ready.c` exits unless `PULSE_SERVER` is the shared socket. Allow `unix:/run/user/appaudio-*/pinned`.
- The relay is named `appaudio.TOKEN` and its output `appaudio.TOKEN.out`. TOKEN is in the app's `PULSE_SERVER`.

Check in this order. The first three are assumptions my tests cannot confirm:
1. `pipewire-pulse -c FILE` also reads `FILE.d/`. If not, pinrun refuses to start the app.
2. The rule overrides an app that names the speakers itself.
3. With `--keep-playing`, the loopback loads inside the server and plays to the right output.
4. The shared server's pid file, socket and bus name are unchanged.
5. Kill the helper, then the launcher, during playback with the speakers as default. Expect no tone there.
6. Two microphones with different tones: default, chosen in the app, and moved in a mixer.
7. Restart WirePlumber during playback, with the output present and missing.
8. Memory and CPU against `pw-loopback`, then added latency.

**With the owner present:** a real USB headset, one browser call and one player. Unplug, replug, start without it, and confirm the microphone throughout.

## How far to trust this

- **Run unmodified:** 16 installed WirePlumber 0.5.18 scripts and 4 libraries, hashed in inputs.json.
- **Read from the installed binaries:** event priorities, the pid file location, the exact output classes, and that an empty bus name turns it off. PipeWire's C source is not on this machine, so these were not compared with source.
- **Mine:** the fake graph objects, and how PipeWire applies rules, which follows its manual. Timing, sound and Bluetooth are not modelled.

## Reproduce

From this directory. The suites are independent; run together they take about 6 seconds.

```sh
w="taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$w python3 -IBS tests/test_pinrun.py Graph &
$w python3 -IBS tests/test_pinrun.py Launcher & wait
$w python3 -IBS tests/designs.py | cmp - evidence/designs.json
```

19 tests pass, and 15 deliberate breakages were each caught. Nothing outside this directory was changed, apart from temporary files in `/tmp`, since removed. Tests and disassembly used the wrapper. Plain shell tools and a few short Python snippets that edited my own files did not. One `gdb` lookup ran out of memory under the cap and was dropped; it left no crash record.
