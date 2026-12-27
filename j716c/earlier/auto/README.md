# Temporary automatic CPU boost on AC

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

For the J716c running the installed v10 kernel and thermal manager. Nothing starts at login. The default ceiling stays at 1,992 / 1,992 / 1,980 MHz for CPU policies 0 / 6 / 12. The same machine-wide limit applies to every process, including a foreground app when a background job triggers a burst.

| Command from your normal Terminal | Behavior |
|---|---|
| `eyelinux-auto --check` | Read-only readiness check |
| `eyelinux-auto --session 600` | Watch load for ten minutes on AC, then exit |
| `eyelinux-auto --trial` | Four identical 2,400-frame generated encodes in stock, auto, auto, stock order |

Use Ctrl+C to finish early. Do not start the command as root. The app requests sudo authentication in the local terminal for the fixed CPU guard. The client and FFmpeg run as the desktop user. Do not combine with other CPU controls. If restoration is unconfirmed, run `sudo ilinux-cpu safe` followed by `ilinux-cpu status`. Check that the request is 2,100 MHz and that all three actual ceilings match the defaults above.

## Policy

- About twice per second the client samples aggregate execution time across all CPUs. It requests a burst after two intervals with at least 2.5 busy cores and a hotspot below 65 °C. Short interactions and lightly threaded jobs often stay at stock speed. The thermal manager raises limits gradually. The tested upper bounds are 2,964 / 2,964 / 2,880 MHz.
- Four intervals below 1.25 busy cores end the request. Each request is bounded to 30 seconds including the ramp, followed by at least 20 seconds at stock. The allowed session duration is 15–1,798 seconds. A session can contain several bursts. The `--session` duration limits monitoring time, with rollback allowed to finish afterward.
- AC loss, an 85 °C hotspot, missing or stale telemetry, unexpected limits, thermal events or a controller failure end the trial. A separate supervisor owns the fixed controller process. It monitors the AC and thermal inputs and restores stock on a broken pipe, timeout or loss of the main guard's heartbeat. It stops a pending boost command before invoking the safe command. These are software precautions, not a hardware guarantee. Do not suspend or restart the system during testing.
- The guard authenticates once and invokes only the installed `ilinux-cpu 3000` and `ilinux-cpu safe` modes for changes. It checks both thermal binaries against the current approved builds. An update requires another review. No changes to sudoers, services, battery policy or boot files.

## Verification

`python3 -I -B auto/build.py` embeds [the guard](guard.py) and [the regular-user client](client.py) into the standalone command. Run `python3 -I -B auto/test.py` for offline checks with a simulated controller. The CPU lease uses the same user lock as the prior benchmarks. `--trial` verifies that transitions occur as intended and that all four outputs have the same digest. Total system energy integrates the power sensor through seven seconds after each job, including the ramp and return to idle. Additional cooldown outside this boundary is excluded. Display and background work count toward total power.

Removing ~/.local/bin/eyelinux-auto after the session exits removes the command. The separate `eyelinux-boost` command is still available for short manual trials.
