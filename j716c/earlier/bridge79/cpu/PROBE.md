# probe.py interface (bridge79/cpu)

Run from the project directory as the desktop user, no sudo:

    python3 -IB summit/bridge79/cpu/probe.py [--expect auto|58|79] [--requester auto|active|masked|any] [--samples 1|2|3] [--pretty]

- Read-only. It writes nothing (no .pyc either), opens no device node (stdin is inherited, not `/dev/null`) and makes no D-Bus call of its own. It runs one subprocess, `/usr/bin/systemctl show --no-ask-password` (2 s timeout), and otherwise reads sysfs, /proc and two /run state files. `tests/test_probe.py` checks this with an audit hook on a live run.
- Prints exactly one JSON object on stdout. Nothing goes to stderr.
- Exit codes:
  - 0 = pass.
  - 1 = regression: at least one check has status `fail`.
  - 2 = unavailable: not a J716c, unknown kernel release, internal error, or the 4.5 s budget expired (a hung sysfs read included).
- By default it takes 2 samples about 1.1 s apart, which proves the thermal manager is still advancing. A run takes about 1.1 s on this J716c. `--samples 1` finishes in about 0.1 s but skips `thermal.manager_alive`.
- No serials, machine IDs, hostnames, PARTUUIDs, MACs, SSIDs, user names, home paths or PIDs. The kernel command line is reduced to booleans for a fixed word list. GNU build-ids of the public kernel and modules are printed, because they are the identity being checked.

## Top-level keys

- `schema`: "eyelinux.bridge79.cpu.probe/1".
- `verdict`: pass, regression or unavailable.
- `exit` and `elapsed_ms`.
- `kernel`: {release, build, known, version_match}.
- `board_j716c`, `uptime_s`.
- `expect`: the profile and requester mode used.
- `checks`: a list of {id, status, value, expect, note}. Status is pass, fail, warn, skip or untested.
- `counts`: the number of checks per status.
- Raw readings: `cpufreq`, `thermal`, `hwmon`, `services`, `runtime`, `cmdline_flags`.
- `untested`: plain-language notes for hardware behaviour that has only been simulated.
- `unavailable`: present only with exit 2; lists the reasons.

`--expect auto` picks 58 or 79 from the kernel release. `--requester auto` expects `active` on 58 and `masked` on 79, which is the current trial plan. Pass `--requester active` on 79 only when the staged `eyelinux-cpu79.service` is installed and started. `any` skips the requester checks.

## Checks

| id | fails when | 58 | 79 |
|---|---|---|---|
| kernel.build | `--expect` differs from the running build | x | x |
| kernel.identity | version string or /sys/kernel/notes build-id differs from the booted build | x | x |
| kernel.modules | apple_soc_cpufreq or macsmc_hwmon build-id differs | x | x |
| cpufreq.layout / driver / tables | not 3 policies of 6 CPUs, 0-17 online, apple-cpufreq + schedutil, exact OPP tables | x | x |
| cpufreq.min | never fails; warns when a minimum frequency is pinned | x | x |
| cpufreq.ceiling | a cluster is above the manager's cap. A cluster below the cap fails only when the die is cool, past 35 s uptime, with no kernel cooling at ≥ 80 C | x | x |
| cpufreq.stock_ceiling | at request 2100 MHz the clusters are not exactly 1992/1992/1980 MHz (warns while a kernel limit is explained) | x | x |
| hwmon.die_sensor / fans / power_label | TCMb missing or out of 1–110 C; not 2 root-owned, owner-only-writable fan targets; power1 is not "Total System Power" | x | x |
| hwmon.thermal_pressure | 58: the file exists. 79: missing or unreadable (the candidate would hold stock). A value of 0 is labelled `untested`; nonzero warns | x | x |
| thermal.manager_state / fresh / alive / config / events / fan_assist | state missing, older than 3 s, not advancing, non-default config, a hard or sensor-lost event, fan assist not idle or engaged | x | x |
| thermal.cap_le_request / drift_manager | cap above the request; the manager's die reading more than 3 C from a direct read | x | x |
| thermal.stage_a_request | eyelinux-cpu79 requested more than 2964 MHz (an external request above that only warns) | | x |
| kernel_thermal.layer | 58: a DT CPU zone or CPU cooling device exists. 79: soc-die-thermal is not step_wise, enabled, passive 100000/20000 with exactly cpufreq-cpu0/6/12 at 15/15/20 | x | x |
| kernel_thermal.cpu_throttle | CPU cooling is active with the die below 80 C (at ≥ 80 C it warns: the hysteresis tail) | | x |
| kernel_thermal.drift_zone | zone temperature more than 2 C from the direct TCMb read | | x |
| kernel_thermal.soc_die_zone | macsmc_soc_die trips are not as expected (58: none; 79: passive 100 C, hot 110 C) | x | x |
| services.* | thermal or ceiling unit not active; wrong thermal program (58 wrapper, 79 vendor); requester state, restarts or program not as expected; both requesters running | x | x |
| files.identity / files.candidate | the installed 58 files or the staged candidate's installed copies differ from their pins | x | x |
