# Automatic brightness

**Ready, not installed. It waits for the light sensor's calibration from macOS.** All tests used a made-up sensor.

**What you will notice.** The screen follows the room. A lamp switched on or off is answered within 2 s and nine tenths done within 3.5 s.
Daylight fading over half an hour goes in steps of about 1%. A passing hand or street lamps change nothing. The keyboard light
goes off in a bright room and comes back in the dark. Nothing moves at the first start: your present level becomes the right one for
your present light. **Press a brightness key and it stays; that level is remembered for that light**, also after a restart.
Similar light shifts along, up to fourfold from the built-in curve, so 1% chosen in daylight does not blacken every noon.

**Order:** `../mactrip/install.sh`, then `./live-room.sh` (30 s, cover the sensor when asked; it sets the dark end and the middle of
the curve), then `./apply.sh`. No root, logout or restart. `./check.sh` shows the light and the levels. `./undo.sh` puts back the
files and levels from before and forgets what was learned.

**Other programs.** A change by someone else while you are there counts as your hand, because your keys, a slider and a
script look the same from here: it stops, keeps that level and learns it. A change while nobody is there is left alone and not learned.

| | |
|---|---|
| Dimming on battery, screen off, lid closed | It stops reading and writing until you are back |
| Keyboard light off after 30 s | Left to `eyelinux-kbdlight`; it waits 7 s after your return |
| Laptop screen off beside an external one | Nothing is written. The external screen is never controlled |
| Sensor gives errors, zeros or nothing | Levels stay. It asks again ever more rarely, at most once a minute |
| Killed or crashed | Levels stay as they are, never under 6 of 600. systemd starts it again |

**Cost.** Measured in a steady room, one minute: 0.97 wake-ups and 21 µs of processor time a second, 3 MB. None while you are away on
battery or the screen is off. The sensor adds about 5 wake-ups a second while in use (from the driver source; `live-room.sh` measures it).

**Power, computed** from 13 mW per level against today's 210, with the built-in curve:

| Room | Screen | Difference |
|---|---|---|
| Dim, 10 lux | 83 | 1.65 W less |
| Bright, 1000 lux | 337, keys off | 1.65 W more for the screen, 0.62 W less for the keys |
| Full daylight, 10000 lux | 600, keys off | 5.1 W more for the screen, 0.62 W less for the keys |

**Tests** (`make check`, `tests/nested.py`): 54 simulated situations with the real rules of `eyelinux-dim` and `eyelinux-kbdlight`; 25 checks
of the real program with a private logind and compositor; 10 beside the installed Hyprland in a headless session; 20 of the scripts. All pass.
Each of 19 rules, removed on purpose in a copy (once, script not kept), made a check fail.

Checked once more in review (not kept): in a dark room the screen lights your face, so a white page raises the reading. Switching between a dark window and a
white page every 6 to 60 s, with up to 2.8 lux from the page, moves the screen by at most 7 of 600 levels (30 to 37) and the keys by at most 25 of 255.

**Not tested:** the real sensor, its noise and its reaction time; how smooth the fade looks on the real panel; the real logind;
the installed dim and keyboard programs side by side with this one. Colour (True Tone) is not included.

**What can go wrong.** The built-in curve may feel too bright or dark at first: press the keys, it learns. If it annoys you:
`systemctl --user stop eyelinux-light`. The ends can be edited in `~/.config/eyelinux-light.conf`.

macOS also dims the keys by the sensor and has a separate time for idle keys ([Apple](https://support.apple.com/guide/mac-help/turn-your-keyboards-backlighting-on-or-off-mchlp2265/mac)).
We found no public description of how it learns from the brightness slider, so the learning here is our own design.
