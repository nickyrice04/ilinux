# bridge79/power interface (v1.1, for the second supervised trial)

All tools are stdlib Python, run with `python3 -IB`, need no root, open no device
node, load nothing and change no setting. Paths are relative to `summit/`.

v1.1 vs v1: same commands, exit codes and schema id. The key table below now
lists exactly what the probe emits (v1 grouped `context` under `smc`/`thermal`;
the emitted keys are flat). Any internal error now exits 2 (`unavailable`),
never 1, so a probe bug cannot read as a regression.

## Live snapshot

```
python3 -IB bridge79/power/probe.py [--baseline FILE] [--deadline S]
```

* Prints one JSON object to stdout, writes nothing, spawns no process, reads only
  `/proc` and `/sys` (debugfs and `/sys/power` are refused by the reader). Live 58:
  about 0.2 s and 3,850 reads. Hard internal deadline 4 s (default; clamped 0.5-4.5).
* Exit 0 pass, 1 regression, 2 unavailable (not a T6050 J716c, unreadable sysfs,
  bad baseline, deadline hit, internal error). On 2 the JSON is
  `{"schema", "verdict": "unavailable", "exit": 2, "reason"}`.
* `--baseline FILE` is an earlier probe JSON (normally build 58, same session).
  Without it only absolute rules apply (runtime-PM error, impossible counters,
  missing or implausible die sensor, enabled domain with no provider).
* Runtime-PM fractions are judged only at 240 s uptime or later on both sides
  (`settled`); earlier differences are reported as `info`.
* Privacy: no serials, MAC/BT addresses (redacted), USB ids or names, UUIDs,
  host names, SSIDs, user paths, kernel command line. Device keys are bus +
  DT node names and bus addresses.

Top-level keys (schema `bridge79.power.probe/1`):

| key | content |
|---|---|
| `schema`, `verdict` (`pass`/`regression`/`unavailable`), `exit`, `elapsed_ms`, `reads`, `settled` | |
| `kernel` | `board_ok`, `release`, `build` (`58`, `79` or `other`), `uptime_s`, `trial` (Aura trial marker present) |
| `context` | flat: `die_mC`, `max_mC`, `system_mW`, `ac_input_mW`, `heatpipe_mW`, `rail_3v8_mW` (SMC sensors read by label), `ac_online`, `battery_present`, `battery_status`, `battery_percent`, `battery_power_mW`, `battery_temp_mC`, `loadavg1`, `procs_running`, `usb_hosts`, `usb_attached`, `aspm_policy`, `thermal_zones` {type: mC}, `sleep_params` (apple_sleep), `watchdog`, `apple_wdt_params` |
| `devices` | key `bus:name` (platform, pci, genpd): `driver`, `runtime_status`, `control`, `active_ms`, `suspended_ms`, `of` (DT node name), `link` (PCI ASPM attributes) |
| `domains` | `dt` {label: node, enabled, flags, phandle, parent_phandles}, `providers` [genpd names], `provider_nodes` {name: DT node}, `inferred` {label: state, consumers, holders}; states `always-on`, `firmware-owned`, `held`, `releasable`, `disabled` (on/off itself is debugfs-only) |
| `classes` | counts: backlight, genpd_consumers, genpd_providers, hwmon, power_supplies, sound_cards, thermal_zones, typec_ports, wakeup_sources |
| `wakeup` | per source: `event_count`, `wakeup_count`, `active_count`, `expire_count`, `total_time_ms` |
| `irq_rates` | boot-average rate per `chip/hwirq/trigger/action` (no Linux IRQ numbers) |
| `dt_sleep_props` | bound devices carrying `apple,keep-live-across-sleep` or `apple,sleep-wakeup-path` |
| `counters` | `missing`, `drifted` (counter fell between two reads 0.15 s apart, or runtime exceeds uptime) |
| `findings` | `{id, severity: regression/risk/info/improvement, subject, detail}` |
| `summary`, `baseline` | counts per severity; baseline release/build/uptime |
| `untested` | behaviour a snapshot cannot establish (sleep, battery drain, hotplug, audio, rendering, storage load, radio traffic, domain on/off, clock rates, watchdog expiry) |

## Offline tools (no live reads unless stated)

```
python3 -IB bridge79/power/qualify.py A58.json B79.json [A58after.json] [--any-build]  # 0 / 1 / 2
python3 -IB bridge79/power/idle_ab.py plan                                # prints the protocol
python3 -IB bridge79/power/idle_ab.py sample OUT.json [--window S]        # read-only sampler, writes OUT only (0600, O_EXCL)
python3 -IB bridge79/power/idle_ab.py analyze A1.json B.json A2.json      # 0 not worse, 1 worse or device regression, 2 inconclusive/unusable
python3 -IB bridge79/power/static58v79.py [--out DIR] [--no-live]         # pinned DT/config/module/upstream comparison
python3 -IB bridge79/power/sleep_ready.py [--probe58 F] [--probe79 F]     # offline sleep readiness; never touches /sys/power
```

`qualify.py` classes: `improvement`, `regression`, `unresolved-risk`,
`false-positive` (same difference between the two 58 boots), `expected`
(predicted by the static report), `context`; each row has confidence
high/medium/low. It also reports the 79 expectations as `confirmed`,
`not-observed`, `unknown` or `risk`.

`idle_ab.py analyze` adds `resolution_mW` (half-width of the 95 % interval of
the 79-minus-58 effect): the smallest difference the run could resolve.

The idle A/B fits the trial window: the 79 trial carries the 900 s watchdog
auto-return, so sampling starts at 240 s uptime and stops by 780 s, on AC, with
the same uptime window on all three boots.
