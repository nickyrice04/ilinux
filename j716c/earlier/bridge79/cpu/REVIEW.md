# Build 79 CPU and thermal: privileged review, install and rollback design

Nothing in this document has been run with privileges. Every command below is for the owner, or for the coordinator with the owner present. No step changes boot files, the kernel command line, the thermal service, the 58 requester or any existing file.

## Stages

| stage | what runs on 79 | requests | status |
|---|---|---|---|
| 0 (current trial plan) | Vendor thermal manager (the 58 wrapper hands off by exact build); `eyelinux-cpu.service` masked on the command line | 2100 MHz only, so stock 1992/1992/1980 MHz | booted once; probe ready |
| A (staged here) | Stage 0 plus `eyelinux-cpu79.service` running `/usr/local/lib/eyelinux-cpu79.py` | at most 2964 MHz, all-core levels only | offline-qualified only; never run on hardware |
| B (design only) | A plus a 79 port of the thermal wrapper (receipt gate and EarlyWake) | light levels up to 3696/4608 MHz | not built; needs stage A hardware evidence first |

Promotion means making a stage the default for 79 boots. It requires the evidence listed under "Evidence before promotion" and the owner's approval. Build 58 stays the working default. Nothing here changes it.

## What stage A changes

Stage A adds exactly two new root-owned files and touches no existing file.

| path | sha256 | mode |
|---|---|---|
| /usr/local/lib/eyelinux-cpu79.py | 5fbb9f014a7eb31b4c9e33ff98cba03887174251820b66e0ad2627fc469edc7a | 0644 root:root (as eyelinux-cpu-cadence.py) |
| /etc/systemd/system/eyelinux-cpu79.service | be22d05b6b85b9862268a25d4ca5627c36591ce8a0fad009e5d04feea08b2a7a | 0644 root:root (as eyelinux-cpu.service) |

These hashes are in `candidate/PINS.json`. `candidate/build.py` regenerates both files from the installed 58 requester and unit, which are pinned by hash. `candidate/requester79.diff` and `candidate/unit79.diff` are the complete review surface. The program changes are:

- **Exact identity.** The program refuses to run unless the kernel release, version string and `/sys/kernel/notes` GNU build-id match. The apple_soc_cpufreq and macsmc_hwmon module build-ids must also match, as must the J716c board. "Refuses" means it exits non-zero and leaves the request at 2100 MHz.
- **Exact kernel zone.** `soc-die-thermal` must be step_wise and enabled, with one passive trip at 100000 and hysteresis 20000. It must be bound to exactly cpufreq-cpu0/6/12 with max states 15/15/20. The zone is checked at start and every 3 s. A mismatch stops the service.
- **New gates before any raise.** A raise is blocked when:
  - any CPU cooling state is non-zero, or mTPL (`thermal_pressure_level`) is non-zero. This holds for 6 s and until the die is back at 61 C, like the existing 76 C rule.
  - any cluster's effective ceiling is below what the manager applied: the PMP fast-die fallback or effort, CPU cooling or the low-power profile. This holds for 4 s.
  - the kernel zone and the hwmon TCMb read disagree by more than 2 C. That is treated as "telemetry unavailable", as with the existing sensor checks.
- **No light levels.** `ADMITTED` drops 3240 MHz and above, and the `Light.limit` call is removed. On 79 the vendor manager runs without the receipt gate those levels were qualified with.
- **Separate runtime directory.** It uses `/run/eyelinux-cpu79`. Its stop path still restores 2100 MHz, and it never touches `/run/eyelinux-cpu`.

The unit is the 58 unit with its full sandbox. The only changes are: "(build 79, stage A)" in the description, `ConditionKernelVersion=7.3.0-1-79-ARCH` (an exact match, because the implied glob has no wildcard), new ExecStart/ExecStopPost paths and `RuntimeDirectory=eyelinux-cpu79`. It deliberately has no `Conflicts=eyelinux-cpu.service`. systemd.unit(5) (systemd 262) says that when two wanted jobs conflict, "the unit that conflicts will be started and the unit that is conflicted is stopped". Conditions are checked only when the job runs, so an enabled 79 unit would stop the 58 requester on a 58 boot. Mutual exclusion comes from three places instead:

- Each program's identity check. The 58 requester refuses 79 and the 79 requester refuses 58; both are tested.
- The 79 unit's kernel condition.
- The trial's `systemd.mask=eyelinux-cpu.service`.

The probe check `services.requester58_off` verifies this on hardware.

## Preconditions (all of them, recorded before the first privileged step)

1. Offline checks are green on the exact files to be installed:

       python3 -IB summit/bridge79/cpu/candidate/build.py --check
       python3 -IB summit/bridge79/cpu/tests/test_candidate.py
       python3 -IB summit/bridge79/cpu/tests/test_probe.py
       sha256sum summit/bridge79/cpu/candidate/eyelinux-cpu79.py summit/bridge79/cpu/candidate/eyelinux-cpu79.service

   The sha256 output must equal PINS.json and the table above.
2. The probe passes on 58 before the session: `python3 -IB summit/bridge79/cpu/probe.py` exits 0.
3. The owner is present, AC is connected and the lid is open. The session follows `summit/trial79/RESUME.md`: guarded 79 boot, `check79`, no sleep or suspend.
4. On 79, before anything is installed, `python3 -IB summit/bridge79/cpu/probe.py --requester masked` exits 0. It must show:
   - `kernel.identity`, `kernel.modules` and `kernel_thermal.layer` pass;
   - `cpufreq.stock_ceiling` passes (1992/1992/1980 MHz once uptime is past 35 s);
   - `hwmon.thermal_pressure` is readable;
   - `services.thermal_program` is the vendor manager.

   Save that JSON. It turns the inferred 79 stock ceiling into a recorded one.
5. Time budget: `RESUME.md` warns that 79 can stop feeding the hardware watchdog after about 15 minutes. The whole stage A sequence below takes about 8 minutes after sign-in. If it overruns, stop at the rollback step and restart normally to 58.

## Install and supervised run on 79 (owner present, about 8 minutes)

The unit has a kernel condition, so the files could also be installed beforehand on 58. They are inert there: no `Conflicts=`, and the condition skips the unit. Installing during the 79 session keeps 58 completely unchanged, so that is the default.

    B=summit/bridge79/cpu/candidate
    sha256sum $B/eyelinux-cpu79.py $B/eyelinux-cpu79.service          # must match PINS.json
    sudo install -o root -g root -m 0644 $B/eyelinux-cpu79.py /usr/local/lib/eyelinux-cpu79.py
    sudo install -o root -g root -m 0644 $B/eyelinux-cpu79.service /etc/systemd/system/eyelinux-cpu79.service
    sha256sum /usr/local/lib/eyelinux-cpu79.py /etc/systemd/system/eyelinux-cpu79.service
    sudo systemctl daemon-reload
    sudo systemctl start eyelinux-cpu79.service                        # start only; do not enable
    python3 -IB summit/bridge79/cpu/probe.py --requester active        # expect exit 0, files.candidate pass

Then run a bounded load while watching `cat /run/eyelinux-cpu79/status` and `ilinux-cpu`. The steps below use plain shell loops; the coordinator may use its own workload tool instead.

- 60 s all-core: `for i in $(seq 18); do timeout 60 sh -c 'while :; do :; done' & done; wait`. Expect:
  - requests of 2652 or 2964 MHz, state `work`;
  - the die well under 76 C (the model gives about 59 C after 300 s);
  - every cooling device at `cur_state` 0 and mTPL 0.
- 60 s single-thread bursts: `for i in $(seq 8); do timeout 3 sh -c 'while :; do :; done'; sleep 4; done`. Expect no request above 2964 MHz.
- Idle for 10 s. Expect the request back at 2100 MHz.
- Run `python3 -IB summit/bridge79/cpu/probe.py --requester active` during the all-core load and again after it. Both must exit 0. `cpufreq.ceiling` must pass, or warn only within the boot window.

Stop immediately and roll back on any of the following:

- a probe exit of 1;
- a request above 2964 MHz;
- any kernel cooling state above 0 at stage A loads;
- a non-zero mTPL;
- a requester state of `telemetry unavailable` that persists while the probe shows healthy sensors;
- unit restarts.

## Stop and rollback (in this order)

    sudo systemctl stop eyelinux-cpu79.service          # ExecStopPost restores 2100 MHz
    cat /run/ilinux-cpu/request                         # 2100000
    grep . /sys/devices/system/cpu/cpufreq/policy*/scaling_max_freq   # 1992000 1992000 1980000 (policy0/12/6 order varies)
    sudo rm /etc/systemd/system/eyelinux-cpu79.service /usr/local/lib/eyelinux-cpu79.py
    sudo systemctl daemon-reload
    systemctl show -p LoadState eyelinux-cpu79.service  # LoadState=not-found
    python3 -IB summit/bridge79/cpu/probe.py --requester masked        # exit 0

Then restart normally to 58 and run `python3 -IB summit/bridge79/cpu/probe.py` there (exit 0). If the unit was enabled at any point, run `sudo systemctl disable eyelinux-cpu79.service` before the `rm`.

If the requester misbehaves and stopping it does not restore the request, run `sudo ilinux-cpu safe`. That is the vendor tool's documented way to cap every cluster near 2 GHz, and it goes through the thermal manager. The thermal manager and the kernel zone protect the die independently of the requester throughout: the requester can only ask, and the manager caps by temperature (step down at 106 C, hard drop at 110 C, safe on sensor loss).

The runtime directory `/run/eyelinux-cpu79` is a tmpfs, removed when the unit stops (`RuntimeDirectoryPreserve=restart`). Nothing persists across a reboot apart from the two files.

## Evidence before promotion

Stage A may become the default for 79 boots (`systemctl enable`, still with no `Conflicts=`) only after all of the following:

1. One supervised session as above, with every probe JSON saved and all of them exiting 0.
2. A matched comparison on 58 and 79 with the same workload and starting temperature (`RESUME.md` item 3). It records requests, ceilings, the die, the fans and wall-clock results.
3. Recorded kernel CPU cooling `cur_state` stays 0 under stage A loads, and mTPL stays 0. If either moves, record the values and keep stage A off until they are understood.
4. The 79 stock ceiling after the PMP starts (1992/1992/1980 MHz) and the boot fallback (1344/1344/1308 MHz) are both observed by the probe on hardware.
5. The owner approves.

## Stage B outline (not built)

- Port `eyelinux-thermal-light.py` and its `ey_original()` guard to the exact 79 identity: release, version, kernel and module build-ids, and the vendor manager hash. The 79 kernel zone becomes a second owner of the top states, so the wrapper must re-read `scaling_max_freq` after every cap it applies. On 79 the manager's cap no longer describes the effective ceiling. In the warm full-ceiling model run, the manager's cap was 4608 MHz while the kernel held the M clusters at 3240–3504 MHz.
- The wrapper must not grant a receipt while any CPU cooling state is above 0 or mTPL is non-zero. The light levels stay gated on stage A evidence and on a supervised heat run on hardware that crosses 100 C. That run must fit inside the watchdog window; the model's warm start crosses 101 C at about 47 s.
- Qualify it offline in the same harness: `World("79")` with the ported wrapper. Run the light-level counter-check that already exists for 58 and the same fault set.

## Guard inventory (read-only audit, 2026-12-21)

Installed with a 58 release guard. All of these refuse to run, or hand off, on 79:

| file | guard | on 79 |
|---|---|---|
| /usr/local/lib/eyelinux-cpu-cadence.py (active via 90-eyelinux-cadence.conf) | `platform()`: release 58, J716c, policies | exits "different board or kernel", so the unit restarts and then fails; the trial masks it |
| /usr/local/lib/eyelinux-cpu.py, -light.py, -responsive.py (overridden by drop-ins 90 > 80 > 70) | release 58 | not started |
| /usr/local/lib/eyelinux-thermal-light.py (active via 80-eyelinux-thermal.conf) | `ey_original()`: release 58 and vendor hash, otherwise exec the vendor manager | runs the vendor manager (`services.thermal_program`) |
| /usr/local/lib/eyelinux-thermal-wake.py (70-eyelinux-response.conf, overridden by 80) | release 58 | not started |
| ~/.local/bin/eyelinux-boost (`preflight()`), eyelinux-auto (embedded guard) | release 58 and J716c | refuse |
| ~/.local/bin/eyelinux-status | release 58 for its GPU-boost section only | skips that section, reports the rest |
| ~/.local/bin/eyelinux-gfx, eyelinux-vulkan | release 58 plus pinned hashes (graphics, out of scope here) | treated as not stock; not audited further |

Units: `eyelinux-cpu.service` and `ilinux-cpu-ceiling.service` carry `ConditionKernelCommandLine=!ilinux.cpu=full`. Neither the vendor manager nor `ilinux-cpu` has a release guard.

58 guards in the repository's CPU and thermal code:

- `adaptive/governor.py`, `adaptive/eyelinux-boost`, `adaptive/before/`, `adaptive/response/wake.py` and `response.diff`, `adaptive/cadence/setup.py`;
- `cpu/ceiling.py`;
- `summit/cpu/candidate.py`, `reserve_guard.py`, `placement/experiment.py`;
- `summit/kernel/ktrial/services.py`, which documents the 58 requester's restart behaviour on other kernels;
- `kernel/qualify/cpu71.py`, `guard71.py`.

None of them is loosened here. Stage A is a separate program with its own exact 79 guard.
