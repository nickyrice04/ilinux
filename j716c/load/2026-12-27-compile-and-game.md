# Compile plus Cyberpunk 2077, December 27, 2026, 18:04 to 18:14

The owner started the game on purpose during our kernel compile to stress the Mac. Noted only. **Work on it is a project for the new kernel (eye1).**
Kernel 7.3.0-1-58-ARCH, charger connected, power mode Balanced.

## What happened when

| Time | Event |
|---|---|
| 18:04:32 to 18:11:09 | Kernel compile, 18 jobs at low priority. 6 min 36 s, no errors. Game loading fell into its last two minutes |
| 18:07:50 | Steam started |
| about 18:09:15 | Game started |
| 18:10:21 | Name of the benchmark's result folder |
| about 18:11:28 to 18:12:37 | Scored run. Worked out: the file was written at 18:12:37 and the run lasted 68.6 s |
| 18:13:21 | Game closed |

So the **scored run came after the compile**, on a hot chip. Not a clean run either: small tests of ours ran at 18:11:16 to 18:11:43, and a search through all project files at 18:12:26 to 18:12:56, over its last 11 s.

## Benchmark (the game's own summary.json, same settings as at noon)

3456x2234, Ray Tracing Ultra, FSR 2 on, no frame generation, no path tracing.

| | Average | Lowest | Highest | Length |
|---|---|---|---|---|
| 11:59, kernel 58 | 28.0 | 19.9 | 38.3 | 64.5 s |
| 18:10, kernel 58 | 26.0 | 13.8 | 38.7 | 68.6 s |

7% lower on average, 31% lower at the worst moment. One run each. Power mode, charger and other load at noon were not recorded.

## Heat and power

| | Chip | Power | Cores and fans |
|---|---|---|---|
| Compile alone | 93 to 95 °C, 97.9 peak | 73 to 92 W, 118 peak | about 3.5 GHz, 2,800 rpm |
| Compile and game loading (18:09:45) | 100.5 °C, 103.5 peak | 122 W, 137 peak | |
| Scored run (18:11:52 to 18:12:16) | 107.3 to 108.2 °C | 137 W seen once | **held at 1,344 MHz, the lowest step, fans at 2,700 to 2,900 of about 5,500 rpm** |
| Seconds after it | 80 °C | | 4,608 MHz again |

The hard limit (110 °C) was not reported this time. At noon it was: 11:59:52, 111.4 °C, ceiling down to 1,992 MHz.
Cause that fits: Balanced uses the fans to half speed only (clock/README.md), so the processor pays for the graphics chip's heat. Not proven.
Performance mode has the full fan range. It was not tried with the game.

## Messages

| Time | Message | Reading |
|---|---|---|
| 18:08:40 | `apple_pmp: RTKit: refused auxiliary buffer request`, 6 times | First time since December 10. The numbers fit six event reports by the power chip's program (IDs 1 to 6) that kernel 58 does not answer. eye1 answers this kind on our chip (`apple,t6050-pmp-v2` in rtkit.c), so it should be gone there. No effect seen. **Watch it: sleep depends on this chip** |
| 18:09:34 | `aurora: refused a render (EINVAL)`, 3 times in 25 ms, 3456x2234, 8 bytes per pixel | First time since December 10. From Hyprland, not the game, as the game came up: three desktop pictures were dropped. Cause unknown |
| 18:09:24 | pipewire-pulse `source/sink not ready`, 55 times until 18:14 | 29 of them between 18:09:20 and 18:09:45, as the game opened its sound |
| 18:09:40 | pipewire `out of buffers`, 2 times | First sound of the game. Speaker protection was granted normally |
| 18:13:21 | `explorer.exe` (Wine) crashed, SIGSEGV | At closing. The trace runs through Steam's Fossilize layer. No other crash of it since December 10 |

Not from the load: firewall lines; the failed 6 GHz Wi-Fi join at 18:07 (five more since 17:43); `resttest-svc` killed at 18:09:42 and Bluetooth off for a moment at about 18:10:27, both our own tests.
Not seen: graphics chip reset, program killed for lack of memory (91 GB free), drive errors, lost speaker protection.

**On eye1, noted only (project on hold):** `fan guard: guard temperature reached, every fan at its maximum` at 18:52:33 (31 s, our decoder unit tests on all cores), 20:26:38 (4 s) and 20:27:40 (10 s), the last two within minutes of Steam being opened. The kernel's own guard steps in and lets go below 90 °C. **Found, not fixed:** while the kernel's guard holds the fans, it refuses other fan settings. `eyelinux-clockd` takes the refusal as final (`fan target refused, firmware keeps the fans`, 18:52:33) and its fan assist stays off until the next start. Cooling goes on through the firmware and the guard, and the clock is still trimmed, but the fans react later. First thing to repair when the project goes on: treat this refusal as temporary.

## From the owner

Picture of the results and what it felt like: to be added.

## Project on eye1

0. The fan assist of `eyelinux-clockd` on eye1, see "On eye1" above: otherwise the runs do not measure what is meant.
1. Clean runs with nothing else going on, three each: Balanced and Performance, cold start and after a compile. Record heat, clocks, fans and power every second.
2. If the fans are the reason: let Balanced go beyond half speed when the chip stays above its target.
3. Look for both driver messages again. Find what Hyprland asked for in the refused pictures.
4. The crash at closing.
