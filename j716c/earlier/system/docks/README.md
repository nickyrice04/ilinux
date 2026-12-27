# USB-C docks: is the port empty, or is the dock not working?

**Today's checks can't tell you.** If a dock isn't detected, Linux shows exactly what it shows for an empty port, and our device check says everything is fine. No check can fix that alone, because nothing on the machine differs. You have to say what you plugged in.

[portcheck.py](portcheck.py) lets you do that. It looks at each port separately and says which step failed. It runs only when you ask, needs no password, and changes nothing.

```sh
python3 -IB summit/system/docks/portcheck.py --expect right=data,charge,display
```

**Status:** tested on made-up port states only. I haven't run it on this laptop, nothing is installed, and no dock was connected. None of the saved reports I read shows anything in a USB-C port, so whether docks work on 58 or 79 is still unknown.

## How the checks compare

I ran each one on the same 23 made-up situations: 13 with something wrong and 10 working. The states come from reading the build 58 driver source.

| | Problem reported | "Can't tell" | Missed | False alarm on a working setup |
|---|---:|---:|---:|---:|
| Current check | 2 | 0 | **11** | 1 |
| A. Small fix to the current check | 3 | 2 | 8 | 0 |
| B. `portcheck`, not told what to expect | 4 | 4 | 5 | 0 |
| **B. `portcheck`, told what to expect** | **12** | 1 | **0** | 0 |

- These count situations I chose, not how often they happen.
- The current check is credited with the I/O probe's port count. That probe also reads the kernel log, which I didn't model. It would catch some USB start-up errors.
- Not told what to expect, B also asked about one working setup: a charger that doesn't identify itself.

**Use B for the question "why isn't my dock working?" Use A as well if the I/O probe will judge another 79 visit.** A is [readiness-ports.patch](readiness-ports.patch), staged and not applied.

## What each state means

| What you see | What Linux shows | What to do |
|---|---|---|
| Nothing plugged in | No partner, no USB bus | Nothing. USB starts only when something is attached |
| Dock plugged in, no reaction | The same | Flip the plug, then try another port, then another cable |
| Dock in a wet port | The same, plus `contaminant: liquid` | Unplug both ends and let it dry for a day |
| Port still being checked for liquid | The same, plus `contaminant: unknown` | Wait a minute. The port stays off until the check finishes |
| Dock supplies power, no USB | Partner attached, Mac not in charge of USB | Replug, then use the dock's own power supply |
| USB never started | Mac in charge, no bus on **that** port | Replug. If it repeats, save the kernel log |
| USB started, nothing answers | A bus with no devices | Another cable, then the dock's power supply |
| Dock works but is slow | Nothing faster than 480 Mb/s | Use a USB 3 cable. With a screen attached, some docks do this by design |
| No picture | No DisplayPort connection | Check that the cable carries video. DisplayLink docks need their own driver |
| Display adapter without USB | Video link, no bus | Nothing. This is normal |

## What earlier reviews missed

1. **This laptop has three USB-C ports, not four.** Linux counts MagSafe as a fourth. The "attached, no USB bus" entry in the saved reports is the MagSafe charger. The saved power data agrees: only that supply was on. [STATUS.md](../../STATUS.md) still says four.
2. **One working port hides a dead one.** The current check looks for any USB bus on the whole machine.
3. **A plain display adapter can fail the 79 check.** It has no USB, which the I/O probe reports as a regression, and [its rule](../../bridge79/io/README.md) is to go back to 58 after a single failure. Fix A removes this.
4. **Nothing reads the liquid state.** The driver turns a wet port off and hides the plug.
5. **USB4 PCIe tunnels are not new in 79.** The board file for 58 already turns them on. 79 adds only their DMA helpers. Neither is tested.

## Compared with macOS

These are Apple's published descriptions. I have no Mac measurement of a dock.

| | macOS | Linux 58 |
|---|---|---|
| Liquid in a port | [Shows an alert](https://support.apple.com/en-us/120854) | Turns the port off and says nothing |
| New accessory | [Asks first](https://support.apple.com/en-us/102282). If refused, it can still charge | I didn't look for an equivalent. The port driver I read has no such step |
| External screens | [Up to four](https://support.apple.com/en-us/149458) with M5 Max | Unknown. The saved live settings show three USB-C display processors and one for HDMI |
| Three USB-C ports, MagSafe separate | [Yes](https://support.apple.com/en-us/126319) | The same |

## Checks that need you

Stay on 58, on AC, with work saved. Don't suspend with a dock attached. The driver's notes say a badly timed USB4 change can reset the machine, so leave Thunderbolt docks until last. Wait 10 seconds after each change. Don't wet a port to test it.

1. **MagSafe only.** Run it with no options. Expect three empty USB-C ports and "Nothing wrong".
2. **A mouse or USB stick in each port in turn**, with `--expect left-rear=data` and so on. This also proves the port names are right.
3. **A dock on the right port:** `--expect right=data,usb3`.
4. **Unplug MagSafe:** `--expect right=charge`. Then watch the battery for 10 minutes. The check sees power arriving, not whether it is enough.
5. **A screen on the dock:** `--expect right=display`.
6. **A mouse in another port while the dock is in.** Both should be reported separately.
7. **Unplug and replug the dock five times**, flipping the plug once. Then remove everything and repeat step 1.
8. **A charge-only cable to the dock, if you have one.** This is a safe real failure, and `right=data` should say no.

If a step fails, repeat it in macOS with the same dock, cable and port. If macOS fails too, suspect the dock or cable. Save each result with `--json`. Compare copy speeds only after steps 1 to 7 pass.

## Limits

- It can't tell whether the port never asked for USB or the USB controller refused. The driver doesn't show that.
- With two video links and one screen, it says "can't tell".
- Port names and wiring come from the 58 board file. On 79 the port driver changed, and I didn't review it.
- It doesn't warn you by itself. An alert like Apple's would need something listening all the time, which isn't worth adding before a real case shows up.

## Tests

```sh
cd ~/Projects/eyelinux
run="taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$run python3 -IB summit/system/docks/test_portcheck.py
$run python3 -IB summit/system/docks/compare.py
```

- All 23 tests pass in about 2 seconds. They check that the tool only reads, stays inside `/sys`, and never prints a device's name, serial number or vendor ID.
- I planted 21 faults in the tool. The first run missed two, so I added two tests, and both are now caught.
- With fix A, the 25 existing device-check cases pass, and so do 19 of the I/O probe's own tests. I left out its live test and the ones that don't use this check. Fix A also combines with the [earlier camera fix](../../ane/devices/next/README.md) in either order.
- [fixture.py](fixture.py) builds the made-up states from [board-58.json](board-58.json), a copy of this laptop's port wiring. [results.json](results.json) has every case.
- A few small file listings and cleanups ran outside the CPU wrapper. Online I used three searches and four Apple pages.
