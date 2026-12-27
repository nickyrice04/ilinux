# Follow-up to the private routing measurements

Retest the passive virtual output through its full lifetime before promoting it. A relay that ensures a call can keep making progress may consume the next minute of a film while the owner cannot hear it. The two use cases need separate policies. Use the direct native rule as the control.

1. A standalone client using the default mic, then one explicitly choosing another mic. Feed distinct tones from both. Try moving the client in a mixer while playback is present, then while it is gone. Count active, silent and incorrectly switched intervals.
2. The same client opening audio without the target for the duration of the sample. An unanswered open or a write that never progresses is a separate outcome from a wrong link. Run a client with the wrong target and one overriding its environment.
3. Stop the relay, stop the app, restore each, and check for sound at the ordinary output plus any orphan or node left behind. Measure a success after two unplug and return cycles.
4. Remove all other sinks in the synthetic guest. A private relay must not divert an unrelated application's output. If it can become the automatic default, keep the feature in the lab until it has a reliable isolation mechanism.
5. Only after these checks, measure the extra audio latency of the loopback and compare hotplug with a real USB headset. The owner must be present for real graph tests.

The measurements in [GRAPH.md](GRAPH.md) establish the earlier, smaller claims. Do not install a relay based only on them.

## Private results

The second series measured two consecutive returns, duplex microphone changes while unplugged, a second application, abnormal exits and direct path costs. The automatic default can switch to the relay if it starts with no other sink. Stop that approach here. An earlier passive link result only covered an existing output. Physical devices and real apps are deferred.
