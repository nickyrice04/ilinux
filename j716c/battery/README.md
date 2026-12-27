# Battery life, first real measurements · December 23, 2026

One run on real battery power (charger unplugged), screen on at 210 of 600, Wi-Fi on, no other apps, 93.5 Wh full charge.

| | Power | On a full battery | Shell, Python, compile, browser page |
|---|---|---|---|
| Idle, 10 min | 6.95 W | 13.5 h | – |
| Everyday tasks, Balanced (2 runs) | 7.66 and 7.71 W | 12.2 h | 37, 50, 333, 351 ms |
| Everyday tasks, Power Saver (2 runs) | 7.58 and 7.55 W | 12.4 h | 53, 77, 587, 522 ms |

**Keep Balanced on battery.** It costs about 0.12 W (1.6%) for these tasks and they finish 30 to 45% sooner.

**The power sensor can be trusted, the charge counter cannot over short times.** In two minutes of forced discharge the
sensor and battery current agreed within 2% (9.24 and 9.08 W, 10.47 and 10.36 W). The counter moved 0 and then 57 mAh.
With 6 busy threads at 25% duty in three rhythms the sensor read 22.9 to 24.6 W, so it averages short bursts fairly.
Ignore `W_charge` in the task rows of `runs/20261223-145558.json`.

**Not measured:** video, calls, heavy work, screen brightness on battery, and macOS doing the same thing. The saved macOS
battery figure (16.6 W) came from a busier desktop and is not a fair comparison.

Repeat with `../after-restart.sh`. `meters.py` runs the meter comparison on forced discharge with the charger connected.
