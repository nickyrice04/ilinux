# Temporary CPU session for the J716c

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

The optional command requests 2,652 MHz. The installed controller caps policies 0 / 6 / 12 at 2,652 / 2,652 / 2,580 MHz during a burst. This option favored speed and system energy per finished job in the [video experiment](RESULTS.md#the-installed-combination). It did use more energy over 24 seconds. Leave monitoring off when minimizing absolute power is the priority.

For a large compile, software encode or similar CPU-heavy task on AC, start the monitor in a normal Terminal. Keep that Terminal open and work as usual in other windows.

```bash
eyelinux-balanced --check
eyelinux-balanced --session 600
```

The second command watches CPU use for ten minutes. It asks for local sudo authentication because the installed CPU controller changes machine-wide limits. The applications keep running as you. There is no automatic start at login. Stop monitoring early with Ctrl+C. When the session ends, check for the message that the stock limits were verified. If that confirmation is missing, run `sudo ilinux-cpu safe`, then `ilinux-cpu status`. Expect a 2,100 MHz request and maximums of 1,992 / 1,992 / 1,980 MHz for policies 0 / 6 / 12.

The [local x264 option](codec/README.md) works with or without monitoring. Use `eyelinux-ffmpeg` with normal FFmpeg arguments and `-c:v libx264` for that encoder. Other applications use their existing codecs. The on-demand session operates independently of how an application was launched.

## When CPU limits change

- [The monitor](balanced.py) measures aggregate busy time about four times a second. It requests higher limits only after at least six busy CPU equivalents for two successive samples, a measured hotspot below 63 °C and at least five seconds left. A short benchmark or a single busy thread can finish at stock.
- The request ends after three samples below three busy CPU equivalents, approximately 16 seconds in the raised interval, a hotspot reading of at least 73 °C, the panel turning off or the end of monitoring. A warm stop or the panel turning off also ends the session. Restoring and verifying stock can take a few more seconds. At least 21 seconds at stock follow each verified return before another request.
- Use a duration from 15 to 1,798 seconds. The [bounded guard](ceiling.py) also has its own independent supervisor, heartbeat, AC, health and timeout checks. If local sudo authentication expires, subsequent requests stop. Check [guard behavior and recovery](README.md#guard-behavior) before use. Avoid sleep, reboot and power-source changes during a session.
- The request affects the entire machine. It can be triggered by background work. The monitor watches aggregate utilization, temperature, panel state and power policy. It has no need to capture app or window names, keyboard input or file contents. It does not save session logs. The validation programs separately record time, the generated test command, the result hash and telemetry in this private directory.
- Do not overlap it with `eyelinux-auto`, `eyelinux-boost`, the local model launchers or any other CPU controller. The local tools share a nonblocking lock. The test measurements are specific to this hardware, AC power and workloads. Higher limits cannot guarantee lower energy for arbitrary applications.

## Removal

Stop the monitor, verify stock and check that `readlink ~/.local/bin/eyelinux-balanced` points into this directory. Removing just the symlink removes the command. No system files or services need to be reverted.
