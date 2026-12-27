# Owner test: what does the lit screen cost on battery?

About 15 minutes. The runs only read sensors. They use the one-minute battery test already on this Mac, which has never been run on Linux battery power. If it refuses to start, keep the message and stop.

## Before you start

- Save your work. Pause other agents, downloads and sync.
- Charge above 60%. Unplug only the charger. Keep the same Wi-Fi and nothing on USB-C.
- Set brightness once and leave it. Leave the refresh rate alone.
- Turn Stay Awake off, or the dimmer check at the end will not work. Each run ends before the 90-second dimmer starts.

## Six runs, in this order

| Run | What is on the screen |
|---|---|
| E1, E2 | Empty workspace |
| F1, F2 | Your usual assistant window with a **finished** reply |
| W1, W2 | The same window while it is **working** |

Order: **E1, F1, W1, W2, F2, E2**. Start each from a terminal, with a new label each time:

```sh
cd ~/eyelinux
python3 -I -B benchmarks/match/battery/short.py quiet panel-e1
```

Switch to the right workspace within 8 seconds, then keep your hands off for a little over a minute. Wait a minute between runs. Note `middle_W` from each result.

**Then check the dimmer.** On the empty workspace, still unplugged, touch nothing for 100 seconds. The screen should dim at about 90 seconds and recover at a touch. Write down yes or no. A window opening by itself can [restart that timer](../dimcycle/README.md).

Plug the charger back in.

## Stop if

The screen flickers, freezes or goes dark, the Mac feels hot, or a run reports an error. Do not repeat a failed run more than once.

## Reading the result

These limits are fixed now, before any data.

- **Valid:** E1 and E2 agree within 0.3 W. F and W pairs agree within 1.5 W. Otherwise the answer is "unresolved". Quiet 37-second windows on AC varied by only 0.05 W.
- **W − E under 2 W:** drop every refresh idea. Even the best case would save under 1 W.
- **F − E of 1 W or more:** the window draws after it has finished. Find out why in the app first.
- **W − E of 2 W or more and F − E under 1 W:** the cost is live motion. Hide it when you leave. A refresh change could recover at most about half, and only while you watch without touching.
- **Dimmer "no":** fix that before anything new.

This gives no verdict against the Mac. For that, both systems need the same windows, the same full-screen test image and the same measured screen brightness.

## Only if the third result appears: a supervised 60 Hz trial

This is for the integration owner to plan. There are no commands here on purpose, because a wrong path can crash the display processor.

1. Someone is present, nothing is unsaved, and a second machine can read the log.
2. The boot log shows that the panel started at 120 Hz. The change must take build 58's delayed-picture path, not a true mode switch.
3. The setting returns to 120 Hz by itself after a short time.
4. Compare 120, 60, 60, 120 with the same moving window. Record watts, pictures shown per second and touch-to-picture time.
5. Accept only if both pairs save at least 0.5 W and the owner cannot feel the pointer change. Any black or frozen screen ends the idea on build 58.
