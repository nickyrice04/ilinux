# Which kernel first, so that this Mac can really sleep?

**Build 100, for one supervised start with you present. For sleep in daily use: not yet.** Build 58 stays installed and stays the default. Nothing has been started or installed so far. Read on December 26, 2026, about 01:40. 100 was still the newest signed 7.3 build; only 7.4 test builds are newer.

| Build | For | Against |
|---|---|---|
| **58**, stay | Everything of ours works | Cannot sleep: the smallest sleep test hung this Mac on December 16 ([findings](../earlier/sleep/FINDINGS.md)) |
| **79**, ran here on December 21 | Return to 58 proven on this Mac | Lacks the later wake fixes. Made for the old graphics driver, and Mesa 27 is installed now |
| **93** | The same model slept and woke on it, once in one try ([#8050](https://github.com/aurora-silicon/linux/issues/8050), [#8053](https://github.com/aurora-silicon/linux/issues/8053)) | Older than 100 and no safer for sleep |
| **100**, first | Its sleep code for this chip does the same as in 93. Adds fixes for wakes caused by the radio, for fans and for security. Released together with the installed Mesa | Nobody has reported a sleep of this model on exactly 100 |

## What upstream says today

| Issue | State | Meaning for us |
|---|---|---|
| [#8050](https://github.com/aurora-silicon/linux/issues/8050) | closed | Wi-Fi came back, but its link did not return to its deepest saving mode. The Mac may use more power after a sleep. We measure it |
| [#8053](https://github.com/aurora-silicon/linux/issues/8053) | closed | A harmless screen message after waking |
| [#7528](https://github.com/aurora-silicon/linux/issues/7528) | **open, applies here** | A refused sleep can make the next one reset the Mac. The fix is not in any signed 7.3 build. So: radios off, and no second try after a refusal |
| [#7199](https://github.com/aurora-silicon/linux/issues/7199) | open | Sudden resets on an M5 Pro with the older graphics driver. 100 uses the new one, which probably avoids it. Not proven |
| [#8054](https://github.com/aurora-silicon/linux/issues/8054) | merged, **in no signed 7.3 package** | A program with 14 or more drawing contexts loses pictures |
| [#7467](https://github.com/aurora-silicon/linux/issues/7467) | open | About the 31st program that uses the graphics chip fails to start. Fine for a visit, a problem for daily use |
| [#8180](https://github.com/aurora-silicon/linux/issues/8180) | merged after 100 | The drive was not told about power-off. Does not affect 100: the change that caused it is not in it |
| [#5963](https://github.com/aurora-silicon/linux/issues/5963) | open | One drive error after a deep sleep on an M5 Pro, once in about 94 sleeps |
| [#3338](https://github.com/aurora-silicon/linux/issues/3338) | open | Same chip: waking can fail right after heavy writing. The test waits until the drive is quiet |
| [#8413](https://github.com/aurora-silicon/linux/issues/8413) | open | Another model: charger pulled with the lid closed, later sleeps are refused and the battery runs empty |

I found no new report of lost data on this chip.

## Open risks

1. **Start files.** The Mac that slept had newer start files (b23.1) than ours (b19 and b20). In the source, the part that wakes this chip does the same in both. Nobody has reported a deep sleep of this model with ours. If the 30-second sleep fails, this is the first suspect.
2. **New graphics driver.** It has never run on this Mac. In a virtual machine it loads, but there is no graphics chip there.
3. **Touch ID.** 58 can read what 100 writes, as far as the source shows ([TOUCHID.md](TOUCHID.md)). Not proven on hardware. Worst expected case: set the finger up again. Passwords are not affected.
4. **Your files.** A hang loses unsaved work. The hourly copies are on the same drive, so they do not protect against a drive error. Have a copy on another disk before the day.
5. **A hang while asleep.** The kernel's own timer should reset the Mac after 2 minutes. That timer has never been needed here, so it is unproven on this Mac.

## When would daily sleep be a yes?

All five sleep steps pass, 58 is fine afterwards, and power at rest after a sleep is no worse than before. Then a signed 7.3 build with the fix for #7528, or good results with radios off, plus several nights. The steps are in [RUNBOOK.md](RUNBOOK.md), our own parts in [PARTS.md](PARTS.md), the tests in [tests/README.md](tests/README.md).
