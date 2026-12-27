# Build 79 CPU and thermal compatibility (J716c, M5 Max)

This folder holds an offline port and qualification of the adaptive CPU request service for a future guarded build 79. Nothing here is installed. Nothing outside this folder was changed.

- `probe.py`: fast unprivileged read-only snapshot for the next supervised run. The interface is in [PROBE.md](PROBE.md).
- `candidate/`: stage A, a 79-only requester and unit generated from the installed 58 files, with diffs and pins.
- `sim/world.py`: runs the real programs against 58 and 79 fixtures, with a modelled kernel and plant. `sim/qualify.py` writes closed-loop evidence.
- `tests/`: 17 candidate tests and 36 probe tests, including false-pass counter-checks and live read-only checks. `tests/mutation_check.py` breaks 13 guards one at a time in a copy; each one makes a behaviour test fail (13/13).
- [REVIEW.md](REVIEW.md): privileged install, supervised run, rollback order, promotion evidence, stage B outline and the 58 guard inventory.
- `evidence/`, `tools/`, `upstream/`: identities, device tree and journal extracts, the live 58 probe output (`probe-58-live.json`), simulation results, read-only helpers, and the fetched kernel sources (hash-verified).

Untested on hardware: every 79 behaviour under load, the kernel CPU zone acting, the PMP fast-die effort, mTPL values other than "file exists", and the stage A requester itself. The probe prints these in `untested`.

## Reproduce (from the project directory, as the desktop user)

    python3 -IB summit/bridge79/cpu/probe.py --pretty                 # 58 now: exit 0, ~1.1 s
    python3 -IB summit/bridge79/cpu/candidate/build.py --check        # outputs match the pinned 58 sources
    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/cpu/tests/test_candidate.py   # 17 tests, ~6 s
    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/cpu/tests/test_probe.py       # 36 tests, ~25 s
    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/cpu/tests/mutation_check.py   # ~3 min, 13/13 caught
    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/cpu/sim/qualify.py            # ~40 s, writes evidence/qualify.json
    python3 -IB summit/bridge79/cpu/tools/dt_compare.py /proc/device-tree summit/kernel/bundles/eye79/efi/aurora/eye79/t6050-j716c-j716s.dtb
    python3 -IB summit/bridge79/cpu/tools/buildid.py live
    python3 -IB summit/bridge79/cpu/tools/buildid.py bundle /usr/lib/modules/7.3.0-1-79-ARCH summit/kernel/bundles/eye79/efi/aurora/eye79/Image.gz
    python3 -IB summit/bridge79/cpu/tools/journal_extract.py -2 -1 0

The tests create fixture roots under `scratch/` and remove them. The live probe cases read only, and they skip off a J716c running 58 or 79.

## What changes between 58 and 79

The two kernels:

- 58: [aurora-silicon/linux@84734bd09c79](https://github.com/aurora-silicon/linux/tree/84734bd09c79f298a478c7483a1ba611621d6964), `7.3.0-1-58-ARCH`.
- 79: [@eaa4888ea110](https://github.com/aurora-silicon/linux/tree/eaa4888ea110be7d054c0d8c04de44b90971fc0d), `7.3.0-1-79-ARCH`.

All 33 fetched files match the git blob IDs in `upstream-blobs.txt`. Link prefixes used below: `79/` = `https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/`, `58/` likewise.

| area | 58 (live device tree) | 79 (bundle DTB, journal) | source |
|---|---|---|---|
| OPP tables, driver, governor | apple-cpufreq, schedutil; M 300–4380 MHz (16 states), P 300–4608 MHz (21 states) | identical | `evidence/dt-58live-vs-79.json` |
| T6050 cpufreq flags | firmware thermal control, fast-die frequency axis | identical | [58 apple-soc-cpufreq.c#L494](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/cpufreq/apple-soc-cpufreq.c#L494), [79 #L482](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/cpufreq/apple-soc-cpufreq.c#L482) |
| Kernel CPU thermal zone | none; no CPU cooling devices | `soc-die-thermal`: step_wise, 1 s polling, passive trip 100 C with 20 C hysteresis, cooling cpufreq-cpu0/6/12 (max states 15/15/20) | [79 t6050-cpu-thermal.dtsi#L83-L130](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-cpu-thermal.dtsi#L83-L130), included at [t6050-max.dtsi#L276](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-max.dtsi#L276) |
| Zone trend | n/a | Raising above 105 C; raising above 101 C while rising; dropping below 97 C while falling; otherwise stable. Once crossed, the zone keeps state ≥ 1 until below 80 C | [79 macsmc-hwmon.c#L2236-L2274](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/hwmon/macsmc-hwmon.c#L2236-L2274), [gov_step_wise.c#L32-L83](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/thermal/gov_step_wise.c#L32-L83), [thermal_core.c#L380-L387](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/thermal/thermal_core.c#L380-L387) |
| `macsmc_soc_die` zone | disabled, no trips | passive 100 C, hot 110 C, power_allocator with no CPU actors (the journal warns that sustainable power will be estimated) | journal boot -1, `evidence/journal-cpu-thermal.json` |
| PMP fast-die QoS | DT lanes absent, so inactive | Active. Until the PMP runs, the limit is the fastest OPP with ≤ 1/3 of top power: logged as 1344/1344/1308 MHz at 1.88 s, PMP running at 3.1 s. Under load the limit follows the firmware effort on the power axis | [79 apple-soc-cpufreq.c#L115-L131](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/cpufreq/apple-soc-cpufreq.c#L115-L131), [#L2028-L2050](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/cpufreq/apple-soc-cpufreq.c#L2028-L2050), [#L2353](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/cpufreq/apple-soc-cpufreq.c#L2353), [t6050-base.dtsi#L148](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-base.dtsi#L148) |
| mTPL `thermal_pressure_level` | key absent, so the file is absent | Key `mTPL` present. The file is 0444 when the key validates, and the boot logged no "invalid thermal pressure key" warning. The scale is unknown | [79 t6050-die0.dtsi#L114](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/arch/arm64/boot/dts/apple/t6050-die0.dtsi#L114), [macsmc-hwmon.c#L227-L249](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/hwmon/macsmc-hwmon.c#L227-L249), [#L1633-L1667](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/hwmon/macsmc-hwmon.c#L1633-L1667) |
| Thermal ownership handoff | in the code, inert | Inert on T6050: only T8152 and T8132 set `needs_thermal_owner`. No "higher states handed" or "keeps its ceiling" messages in the 79 journal | [79 apple-soc-cpufreq.c#L2454-L2520](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/cpufreq/apple-soc-cpufreq.c#L2454-L2520), [macsmc-hwmon.c#L2529-L2570](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/hwmon/macsmc-hwmon.c#L2529-L2570) |
| Hibernation resume | none | A PM notifier re-reads the P-state after a cold hibernation restore. This does not affect ceilings; suspend is not qualified | 79 apple-soc-cpufreq.c#L1900-L1960 |
| Fan sysfs | 0 = auto; guarded hot channels return EAGAIN | node names lowercased, same semantics | DT diff |
| Kernel config | thermal and cpufreq identical; power_allocator is the default governor, step_wise built in, CPU_THERMAL=y | identical, plus `SCHED_CLASS_EXT=y` | `/usr/lib/modules/7.3.0-1-{58,79}-ARCH/config` |
| Exact identity | build-id `ba9748c3…`; modules `d7dfc661…` / `dff91e4c…` | `2389aa22…`; `e5bbc27d…` / `5013d109…` (matches the staged Image and modules) | `evidence/identity.json`, `tools/buildid.py` |

Services on 79 in the trial:

- The 58 thermal wrapper sees a non-58 release and execs the unchanged vendor manager. That manager steps down at 106 C, hard-drops to safe at 110 C, raises at or below 102 C and holds safe on sensor loss. Its fan assist runs from 92 C with a 100 C setpoint.
- `eyelinux-cpu.service` is masked on the command line, and it would refuse 79 anyway.
- So requests stay at 2100 MHz. Once the PMP runs, the stock ceiling is 1992/1992/1980 MHz. That stock ceiling is inferred: the 79 boot logged only the pre-PMP fallback.

## Stage A candidate

`candidate/build.py` derives the 79 requester from the installed 58 cadence requester and unit, both pinned by sha256. Every substitution must match exactly once. The changes are listed in REVIEW.md:

- exact 79 identity;
- an exact kernel-zone check;
- a fail-closed hold on CPU cooling, mTPL, kernel limits and zone/hwmon drift;
- requests capped at 2964 MHz;
- a separate runtime directory.

The unit has `ConditionKernelVersion` and deliberately no `Conflicts=`, which systemd would turn into stopping the 58 requester on a 58 boot. Writing the review surfaced that problem; it has been removed, and a test now guards against it.

Bugs found by running the real code offline, all fixed:

- The candidate's cooling-device glob matched sysfs `cdevN_trip_point` entries, so it would have failed at start on hardware.
- The probe called a low ceiling during the 79 zone's 80–100 C hysteresis tail a regression. A counter-test showed the old rule failing.
- The probe opened `/dev/null` read-write for the subprocess's stdin. The live audit-hook test caught it.
- The probe's time budget was armed outside the handler that turns expiry into "unavailable".
- The healthy-run tests did not notice the requester silently falling back to stock. Restoring the removed `Light.limit` call does exactly that, because the `ADMITTED` check rejects its result. The healthy scenarios now also assert that no fail-closed state occurs.

## Simulation evidence (`evidence/qualify.json`)

The programs are real and the kernel and plant are modelled. The modelled pieces are:

- cpufreq QoS;
- step_wise with the macsmc trend rule;
- the fast-die fallback, which reproduces the logged values; the effort rule is a placeholder;
- the SMC fan curve and a qualitative two-node thermal plant.

Treat the numbers as relative, not as measurements.

| scenario | 58 installed | 79 stage A | 79 current plan |
|---|---|---|---|
| 18 threads, 300 s: max die / work (GHz·core·s) / max request | 59.3 C / 14180 / 2964 | 59.3 C / 14174 / 2964 | 49.4 C / 10735 / 2100 |
| 1 thread, 3 s on / 4 s off ×12: max request / work | 3696 / 165.5 | 2964 / 150.0 | n/a |

- **Boot window.** 79 reproduces the logged 1344/1344/1308 MHz until the PMP runs at 3.1 s, then 1992/1992/1980 MHz. 58 is at 1992/1992/1980 MHz from the start.
- **Full-ceiling request from a warm start** (`ilinux-cpu 4608`, 18 threads, 300 s, die 92 C):
  - On 58 only the manager acts. Time at or above 100 C is 161 s, with a 104.3 C peak and the fans at 5349 RPM.
  - On 79 the kernel zone acts first, at 47 s and above 101 C, long before the manager's 106 C. It holds state 7–8 while the die sits at 97–100 C. Time at or above 100 C falls to 31 s, at about 10% less work.
  - In that run the manager's cap reads 4608 MHz while the kernel holds the M clusters at 3240–3504 MHz.
- **Faults while stage A is raising.** Zone drift of +4 C, mTPL of 1, TCMb loss and cooling stuck at 3 each return the request to 2100 MHz within 0.1–0.3 s. On sensor loss the manager drops to 1992 MHz. If the PMP never starts, the clusters stay at 1344/1344/1308 MHz, the requester holds 2100 MHz and the probe fails `cpufreq.ceiling` after 35 s.

## Probe on the next supervised run

On 79 before stage A: `python3 -IB summit/bridge79/cpu/probe.py --requester masked`. With stage A running: `--requester active`. Exit 0 pass, 1 regression, 2 unavailable. It finishes in about 1.1 s with 2 samples. The live test traces every open with a Python audit hook: all are read-only, none is under `/dev`, the only subprocess is `systemctl show`, and the bundle is unchanged. Its output carries no hostname, user name, home path, machine ID, MAC or PARTUUID.
