# Headphones, voice input and waiting applications

**Keep the native playback-only rule as the candidate. Keep strict PulseAudio holding opt-in.** A private passive output fixed both leakage and a stall in a blocking PulseAudio client. It still needs product work. No live graph, output, microphone, app, user configuration or service changed.

[Protocol](GRAPH_PLAN.md) · [blocking client experiment](PULSE_PLAN.md) · [results](graph-results.json) · [hashes of all 25 receipts](graph-evidence.json) · unapplied patch

## First question — does choosing headphones mute the microphone?

Apple specifies separate default [input](https://developer.apple.com/documentation/coreaudio/kaudiohardwarepropertydefaultinputdevice) and [output](https://developer.apple.com/documentation/coreaudio/kaudiohardwarepropertydefaultoutputdevice) devices. The [AUHAL example](https://developer.apple.com/library/archive/technotes/tn2091/_index.html) assigns a device at the audio-unit level. That separation makes sense here. We cannot infer Mac behavior on actual hotplug from these interfaces.

WirePlumber 0.5.18 and PipeWire 1.6.11 ran in private namespaces using the installed policies, fake sinks and a virtual microphone fed a 440 Hz signal. The original appaudio pin applied an output target to input streams. With the pin, the recorder was alive but had **no source and zero occupied tone windows**, versus 37 windows in its control. With the playback-only rule the source was the virtual mic and **38** windows carried the tone, versus 37 in its control. Each window spans 50 ms. The one-window difference is a recording-length difference. Neither recorder received a sink monitor. A PulseAudio recording with hold enabled got the default fake mic in 27 windows versus 25 without the rule. Hand-picked mic, mixer changes and duplex calls still need separate tests.

On native playback both versions relinked after removal of a fake USB output. With the proposed rule, the test found zero speaker tone and saw a new link within the first poll after restoration, including a separate launch with the output absent. With paplay, the default pin in either version sent 997 Hz to the other sink on removal (22 and 23 windows). The hold option kept it silent and relinked. A simple link or live process can hide a stalled client.

## Second question — can an app still work if its headphones are missing?

[pa-ready.c](pa-ready.c) runs the blocking PulseAudio simple API and records monotonic times from just before opening audio. The client attempts a new 10 ms buffer on every write. A separate capture proves the alternate sink can hear the same tone. A second recording at that sink looks for leaks while the actual client is in use, and a positive recording at the restored USB sink checks delivery. The default stays the other sink throughout. There is no real sound.

| Output absent at launch | Opened in | 400 ms written before restoration | Wrong sink windows | USB windows after restoration |
|---|---:|:---:|---:|---:|
| Ordinary PulseAudio pin | 15 ms | Yes | 21 | 14 |
| Strict client hold | 1,069 ms | No | 0 | 14 |
| Per-program server rule | 1,129 ms | No | 0 | 14 |
| Temporary endpoint | 17 and 19 ms | Yes | 0 | 14 each |
| Passive temporary endpoint | 16 ms | Yes | 0 | 14 |

The roughly one-second times were determined by when the test restored the sink. Neither held direct route let the client return from opening until the output was being recreated. An app might wait indefinitely in the real world. With removal during playback, the ordinary PulseAudio pin leaked 24 windows. Direct hold and the server rule took about 2.1 s to accept a second of audio. The endpoint variants accepted a second by 953–957 ms. All five delivered the tone to the returning USB sink.

[block.py](block.py) uses a [PipeWire loopback](https://docs.pipewire.org/page_module_loopback.html) with an explicit one-way target and low selection priority. The caller writes to that temporary endpoint throughout. The ordinary relay kept the virtual node, its outgoing link and the target running in the idle snapshot. Marking the playback end passive let all three suspend. Both versions accumulated zero CPU ticks in one 0.5-second window at 100 ticks per second. The resolution is too coarse to claim a power saving. Samples accepted while headphones are gone can be lost. This fits a call better than a movie that should pause. It costs a helper process and makes a virtual node visible. The first prototype has no real-user launcher.

**Next checks.** Test sudden loss of the relay itself, explicit mixer changes, non-default inputs, a client that ignores its environment and a machine with no other output. Check the exact application, hardware speaker protection, USB reconnection, additional audio latency and idle behavior with the owner. Keep launchers and real graph unchanged in the meantime. A sample below the detection threshold is not ruled out.

## Guardrails and replay

The 23 complete cases reached 46.165 °C or cooler, at most 98.047 MiB and at most 27 tasks across the 25 attempts. CPU 4, nice 19, AC, no swap, memory maximum 1 GiB, 64 tasks, an 18-second work gate, no host shared-memory mount, network, devices, home or system bus. Private tmpfs and the output files have separate bounds. The guest launched a new session bus and graph for each case, with no access to the owner's. All live work is finished.

Two earlier PulseAudio readiness attempts failed. The probe was retried on a hard client error. The 8 MiB file-size ceiling terminated pactl with SIGXFSZ on 41 short invocations. The host recorded 41 entries between 03:32:53 and 03:33:21 Eastern and no saved core files. The unmodified client configuration permits a shared-memory pool much larger than that ceiling. I kept the ceiling, removed the retry, disabled shared-memory transport for the private PulseAudio clients and specified a 2 MiB pool. All following checks use the local Unix socket. They do not qualify the default shared-memory transport. No host logs or notifications were removed.

Replay from this directory. These commands only read evidence.

```sh
python3 -IBS verify_audio.py | cmp - graph-results.json
python3 -IBS test_audio_replay.py
```

The 14 tests include negative controls for the graph, measured tone, guard and progress checks. The earlier [source-only comparison](../audiopath/README.md) explains alternate inputs that may still be affected. All measurements are single short observations except the noted relay repeats.
