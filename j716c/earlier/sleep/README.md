# summit/sleep: J716c sleep, resume and idle

This directory holds offline work on why the s2idle device test froze this
J716c on build 58, how to catch the next hang across a reset, and one
lower-power idle candidate. A follow-up in `wlan/` covers the Wi-Fi
power-save policy. Nothing here was installed or run on the machine's power
state. Every live read was read-only.

## Start here

| document | what it answers |
|---|---|
| `FINDINGS.md` | Root cause of the failed `pm_test=devices` freeze, covering: <ul><li>the journal facts;</li><li>what the device stage runs on J716c;</li><li>the upstream changes from 58 to the J716c report base (PR 6580) and to 71;</li><li>callback-level diffs and a static hazard scan;</li><li>hypotheses H1 to H3 and the one supervised run that tells them apart.</li></ul> |
| `WDNET.md` | The opt-in WD2 safety net for s2idle (`patches/0001-…`). It is off unless `apple_sleep.s2idle_wdt_secs=N` is set. The default PM path is unchanged. |
| `TRACE.md` | A trace that survives a reset, in three layers: the `eyepmwd` flight recorder, the persistent ftrace instance and ramoops. It covers the QEMU fault-injection results, the operator helper and its limits. |
| `IDLE.md` | Wi-Fi power save on battery only: evidence, the hook, its tests, an A/B protocol, install and rollback. |
| `wlan/WLAN.md` | The T6050 Wi-Fi power-save policy: <ul><li>the upstream lineage from `7e0a6da12` to main and its regressions;</li><li>the board configuration (CLKREQ#, ASPM);</li><li>a build-58 port of the final policy;</li><li>a deterministic replay of the real decision code, with checks, mutants, limits and rollout prerequisites.</li></ul> |
| `config/PM-DIAG.md` | An optional diagnostic kernel configuration and what it costs. |

## Layout

| path | contents |
|---|---|
| `patches/` | the WD2 net patch for `drivers/soc/apple/sleep.c` (build 58) |
| `kmod/` | out-of-tree test modules: <ul><li>`eyepmwd`: recorder and watchdog;</li><li>`pmhang`: fault injection, QEMU only;</li><li>`wdnetsim`: WD2 model, QEMU only.</li></ul> |
| `tools/` | <ul><li>`pmrec.py`: decodes recorder records;</li><li>`pmtrace.py`: decodes trace output;</li><li>`pmscan.py`: maps PM callbacks to bound drivers;</li><li>`pmhazard.py`: static scan for freezable-flush, unbounded-wait and untimed-poll hazards;</li><li>`fnx.py`: extracts and diffs C functions;</li><li>`eyepm.py`: operator helper (`check`, `plan`, `collect`, `report`).</li></ul> |
| `idle/wifi-ps/` | the Wi-Fi power-save policy script, its NetworkManager dispatcher, udev rule and config, and `evidence.sh` |
| `wlan/` | the Wi-Fi power-save follow-up: <ul><li>pinned upstream files and PR data;</li><li>the port patch and private source copies;</li><li>the host harness and replay, their tests and results.</li></ul> |
| `tests/` | offline tests: `pmtools/`, `wifi-ps/` and `wdnet/` (a host C harness and mutants) |
| `bench/` | build scripts, `guard.sh` (refuses unless on AC and the SoC die is below 75 °C), the QEMU bench `qbench.py` and its init |
| `results/` | QEMU runs (`qemu/run-0207`, `qemu/wdnet-0300`) and offline test logs |
| `evidence/` | read-only snapshots of this machine (IRQs, idle, runtime PM, bound drivers, Wi-Fi) and `rootcause/` (reproducible comparison output) |
| `upstream/` | 2.8 G of sources: <ul><li>the build 58 source (`src58/`) and its PKGBUILD;</li><li>pinned upstream files with sha256 provenance (`adjacent/`);</li><li>a partial git mirror of aurora-silicon/linux (`adjacent/git/`);</li><li>the QEMU, bc and aura sources used by the bench.</li></ul> |
| `build/` | build trees and outputs (1.7 G) |

## Running the tests

Run these from `summit/sleep`. They need no root, no network and no device
access. Each is a single niced process that takes seconds.

```
bash bench/guard.sh                                       # optional: AC and temperature check
nice -n 19 python3 -I -B tests/pmtools/test_pmtools.py    # 11 tests, decodes the QEMU fixtures
nice -n 19 python3 -I -B tests/pmtools/test_eyepm.py      # 11 tests
nice -n 19 python3 -I -B tests/wifi-ps/test_wifi_ps.py    # 23 tests
nice -n 19 bash tests/wifi-ps/mutate.sh                   # 7 mutants, all must be killed
nice -n 19 bash tests/wdnet/run.sh                        # 68 checks; gcc with ASan and UBSan
nice -n 19 bash tests/wdnet/mutate.sh                     # 6 mutants, all must be caught
nice -n 19 bash evidence/rootcause/reproduce.sh           # about 10 s; rewrites evidence/rootcause
bash wlan/harness/build.sh                                # host binaries for 7 revisions, ASan and UBSan
nice -n 19 python3 -I -B wlan/tests/test_replay.py        # 984 replay runs, 3 jobs by default; about 20 s with --jobs 1
bash wlan/harness/mutate.sh kunit                         # 10 mutants, all must be caught
bash wlan/harness/mutate.sh replay                        # the same 10, against the replay
CUTOFF=0744 bash wlan/harness/window.sh                   # all WLAN steps as one nice-19 job, log in wlan/results/
```

The last full run is in `results/offline-tests-*.log`.

The QEMU scenarios (`nice -n 19 python3 -I bench/qbench.py [scenario...]`,
see `TRACE.md` and `WDNET.md`) emulate an arm64 guest under TCG. They need
the test kernel in `build/kvirt` and keep two host CPUs busy for minutes, so
they are not part of the quick set. Run them only when the coordinator's
schedule allows CPU load.

## Boundaries kept

* **No power-state changes on this machine.** There was no suspend, no
  `pm_test`, no sysfs, debugfs or EFI write, no reboot, no module load and no
  install. Live reads were `/proc`, `/sys`, the journal and `iw` status.
* **Bounded load.** Builds ran niced with at most 3 jobs, behind
  `bench/guard.sh`, on AC. They stayed out of the coordinator's quiet
  windows.
* **Upstream sources.** They came read-only from public GitHub and are
  pinned with sha256 provenance. Downloaded files were treated as untrusted:
  Python ran with `-I`, never from inside a download directory, and
  instruction files inside downloaded trees were ignored.
* **Default PM path.** No default is changed. The WD2 net is off unless its
  parameter is set. The Wi-Fi hook is inert until installed, and its
  `POLICY=leave` setting does nothing.

## Rollback

Everything is inside `summit/sleep`, and nothing outside it was modified.
Deleting `build/` and `upstream/` frees about 4.5 G; both can be rebuilt or
re-fetched. Deleting the directory removes all of this work. `WDNET.md`,
`TRACE.md` and `IDLE.md` give the rollback for each part, if an operator
installs it later.
