# summit/sleep/wlan: T6050 Wi-Fi power save on build 58

This is offline work on the Wi-Fi power-save policy of this J716c: driver
`apple_centauri_t6050`, build 58, kernel 7.3.0-1-58-ARCH. It covers four things:
* the upstream lineage, from `7e0a6da12` to main;
* the board configuration that bears on Wi-Fi power;
* a narrow port of the final upstream policy to build 58;
* a deterministic replay that runs the real decision code of every revision.

Nothing here touched the NIC, the network, the wake state, the firmware or the
kernel source. Nothing was installed or loaded. All live reads were read-only.

## Answer first

* **The lineage settled on `95fa57581`.**
  * Build 58 holds power save off only for bursts: 64 frames in 250 ms hold it off
    for 2 s, renewed while traffic stays at 32 frames/s or more.
  * Upstream added interactive holds in four commits, on 2026-12-11 and 12
    (#5773, #5934). Two of them regressed, and the next commit fixed each one:
    * at `7e0a6da12`, one-way 1 Hz keepalives kept the radio awake;
    * at `576754e89`, a 1 Hz request and reply did the same.
  * `95fa57581` holds power save off for 100 ms per exchange. Its power-save
    code is unchanged in build 71 and in main (`9c5282cb6`, 2026-12-21).
* **The port.**
  * `patches/0001-…` squashes the four commits onto build 58's T6050 driver.
  * The power-save functions, struct fields and KUnit file are identical to
    `95fa57581`.
  * The module builds without warnings against the signed-header SDK (W=1).
  * With power save off it is inert. That is the default here: NetworkManager
    `wifi.powersave = 2`. `ps_note()` returns at once, and the replay output equals
    build 58's (check H4).
* **What it buys with power save on** (replay, see [Results](#5-results)):
  * SSH typing echo median 77 → 26 ms; game downlink p95 10.3 → 1.1 ms; page
    load median 461 → 385 ms; ping at 50 ms 6.8 → 2.8 ms.
  * It pays in radio-awake time on those same workloads: typing 6.7 → 48.3 %,
    game 53 → 91 %.
  * Idle and one-way traffic stay within 0.5 points (about 1–2 mW). Bursts and
    streams are unchanged.
  * How much it buys depends on how long the firmware stays awake after its own
    uplink, and nothing published pins that down.
  * All checks, 20 of 20 predictions, and 20 of 20 mutants pass. The first run
    failed one lineage check, which was restated afterwards; the failure is kept
    on record and explained in Results.
* **What it does not buy:**
  * 1 Hz pings in either direction. The upstream measurement was 71.4 ms
    inbound on `95fa57581`.
  * Periodic request/reply traffic at 100–250 ms intervals keeps the radio awake
    most of the time with no latency gain. Upstream saw 120 mode commands for 60
    pings at 150 ms.
* **The bigger idle lever is the board configuration, not the policy.**
  * PCIe CLKREQ# with ASPM L1.2 (#6510, #6511, #6512) cut J716c desktop idle by
    820–894 mW (published).
  * This machine has none of it: builds 58 and 71 both predate it.
  * It lives in the built-in PCIe driver and the DTB, so it is a candidate for a
    kernel build. It is not part of this module port.
* **Recommendation:** see [Rollout prerequisites](#8-rollout-prerequisites).
  In short:
  * do not ship a build-58 one-off;
  * take the policy with build 71 or later;
  * judge it, and power save on battery, with the hardware A/B.

## 1. Upstream lineage

Sources:
* a partial mirror of aurora-silicon/linux,
  `../upstream/adjacent/git/aurora-silicon-linux.git`, fetched to main
  `9c5282cb6`;
* pinned exports in `upstream/<rev>/` (`upstream/PROVENANCE.txt` lists blobs and
  sha256);
* the pull requests as untrusted JSON in `upstream/prs/`, read with
  `python3 -I` from outside that directory.

| revision | date | policy (T6050 `ps_*`) | J716c evidence published with it | found later |
|---|---|---|---|---|
| build 58 (`84734bd09c79`) | 12-07 | Volume only. 64 frames in one direction within 250 ms → 2 s hold, renewed at ≥ 32 frames/s. Notes once per RX batch and once per TX. | — | sparse traffic waits for a beacon |
| `7e0a6da12` (#5773) | 12-11 | Any unicast TX starts or renews the 2 s hold. Pending activity is coalesced, and rechecked when a hold ends. An aborted suspend restarts the worker. | 1 Hz ping median 57.1 → 2.75 ms (direction not stated). Continuous ping kept the radio awake at ~140 mW. | one-way 1 Hz keepalives keep the radio awake (`576754e89`'s message) |
| `b66cdff4f` (#5773) | 12-12 | Unicast holds opt-in with module parameter `unicast_ps_hold`, default off, so the default is build 58's policy. | 32 KUnit tests | replaced the next hour |
| `576754e89` (#5773) | 12-12 | Unicast TX and host-directed RX within 250 ms, either order, start or renew the 2 s hold. The parameter is gone. Pairing state is cleared on association, power-save and suspend changes. | Inbound 1 Hz: 71.9 → 2.43 ms (first reply 114 ms). Outbound with power save on: 6.88 → 2.83 ms (off: 2.83). Outbound 1 Hz ping +326 mW over the parent in one short run. Idle and one-way UDP ~+0.10 W. | a 1 Hz request and reply keep power save off indefinitely (#5934) |
| `95fa57581` (#5934) | 12-12 | Exchanges hold for 100 ms (mac80211's dynamic power-save default) minus the time the worker took. Bursts keep 2 s with rate renewal. An exchange cannot renew a long hold. Pending bits `PS_EXCHANGE` and `PS_BURST`. | Inbound 1 Hz: 2.43 → 71.4 ms. Outbound 1 Hz ping 23 mW over idle, against 215 mW before. Outbound median 7.31 / 7.34 ms (off 2.90). Driver trace: 22 mode requests for 10 pings at 1 s, 120 for 60 at 150 ms, and one hold spanning 180 packets at 50 ms. The reviewer ran 5 extracted cases at HZ 100–1000 and 334 exchange-age checks. | none found |
| build 71 (`e5ad5200035c`) | 12-16 | identical to `95fa57581` | — | — |
| main (`9c5282cb6`) | 12-21 | identical to `95fa57581` | — | — |

"Identical" was checked three ways:
* `../tools/fnx.py` diffs of every `ps_*` function, `wifi_power_mgmt` and the
  struct fields;
* `harness/extract_ps.py`, which generates the same decision code for
  `95fa57581`, main and the port;
* the replay outputs of the three, compared by check H7.

The other commits that touched `t6050/centauri_wifi.c` since build 58 are not about power save:
* scan dwell (`34520e11d`);
* leave and join retries (`26d5dca5b` and others, merged in `2202b42dd`);
* WoWLAN across s2idle (`784ec3f0a`, `8c780c5fb`, `da154802f`);
* EHT helpers;
* log levels.

The extractor's shape checks, which cover the call sites and the order of the
suspend, resume, connect and leave steps, still pass on main.

## 2. Board configuration

**This machine.** Live device tree, read-only:
* `pcie@1cb0000000` has no `pinctrl-0`;
* no node has `supports-clkreq`;
* the Wi-Fi link exposes only `clkpm` (0), and the `pcie_aspm` policy is
  `[default]`.

The PCIe driver is built in (`CONFIG_PCIE_APPLE=y`). Bluetooth
(`btcentauri_t6050`) depends on `apple_centauri_t6050`.

**Upstream.** All three were merged on 2026-12-16. They are in main, but not in
build 58 or 71: build 71 branched at `c7eccabbc`, before the merges.

| PR, commit | change | evidence (J716c) |
|---|---|---|
| #6510, `520e173f3` | `pcie-apple`: ASPM L1/L1SS and clock gating on CLKREQ#-capable T6050 ports | with #6511/#6512 |
| #6511, `e4022eee8` | `centauri-t6050`: enable ASPM L1/L1.1/L1.2 once firmware reaches `CEN_BOOT_READY`; suppress it before teardown, recovery and fault reporting | L1.2 on `01:00.0`, zero AER errors, ping 0 % loss, s2idle clean |
| #6512, `6ae28f54d` | J716c DT: CLKREQ# pins 76/77, `supports-clkreq` on `port00` (Wi-Fi/BT) and `port01` (SD) | desktop idle −842 mW (backlight 150), −894 mW (backlight 0), on the BAAC meter |

Related changes that do not apply:
* `3704e8d6e` (#6845) re-applies ASPM after the sibling-function rescan. It is
  in the generic `centauri/` driver and was tested on J815/T8142; T6050 has
  its own path, `e4022eee8`.
* `2948456e8` (#6891) backs off the generic driver's 20 ms `link_work` polling.
  T6050's `link_work` is event-driven.
* `f6ba900cd` (#6829) is J714s.

These are not ported. They need the built-in `pcie-apple` driver and a new DTB:
a kernel image and boot-chain change, outside this task. The published saving is
about 6–40 times anything the Wi-Fi policy can save at idle (see
[Results](#5-results)). It belongs with the coordinator's isolated kernel
build, with its own hardware A/B covering suspend, resume and the SD reader.
#6512 is harmless on a kernel without #6510, because `pcie-apple` ignores
`supports-clkreq` there.

## 3. The port

| path | what |
|---|---|
| `patches/upstream/01-7e0a6da12.patch` … `04-95fa57581.patch` | `git format-patch` of the four commits, limited to `t6050/`; each applies to build 58 with `patch -p5` from `centauri/` |
| `patches/0001-centauri-t6050-port-95fa57581-power-save-to-build-58.patch` (+ `.sha256`) | the four squashed, kernel-tree paths, `patch -p1`; changes `centauri_wifi.c`, `centauri_wifi_test.c`, `.kunitconfig` |
| `src/58/centauri/` | private copy of build 58's driver directory (`centauri_wifi.c` sha256 `5eb470b0…`, equal to `../upstream/src58/linux` and to `84734bd09c79`) |
| `src/port/centauri/` | the copy with the four patches, read-only |
| `build/58-baseline/`, `build/port/` | out-of-tree module builds against the signed-header SDK, `../../toolchain/sdk58` (read-only), private clang 23.1.7, `LLVM=1 W=1` |

Build facts:
* No warnings apart from "the compiler differs" (the kernel used 23.1.5).
* The port's undefined symbols equal the baseline's.
* The SDK was not modified (`find -newer` is empty).
* The modules are unsigned. This kernel would accept an unsigned module, with a
  taint: `MODULE_SIG_FORCE` is off and lockdown is `none`. That is exactly why
  the prerequisites below call for a signed package build rather than a
  hand-loaded module.

## 4. Replay and tests

### The real decision code

`harness/extract_ps.py` copies, verbatim, out of a revision's `centauri_wifi.c`:
* every `ps_*` function, `wifi_power_mgmt`, the `PS_*` constants and the struct
  members they use;
* the two data-path call sites, as macros.

It refuses a revision whose suspend, resume, connect or leave steps are not in
the order the replay models. It runs on:
* build 58;
* `7e0a6da12`, `b66cdff4f` (with and without `unicast_ps_hold`), `576754e89`
  and `95fa57581`;
* main;
* the port.

`harness/shim.h` and `shim.c` supply the kernel primitives:
* HZ 1000, as in build 58's config;
* jiffies;
* checked locks;
* a delayed work with Linux semantics: `mod_delayed_work` re-times,
  `schedule_delayed_work` leaves pending work alone, and a work queued while it
  runs runs again.

On top of this:
* `kunit_<rev>` runs each revision's own upstream `ps_*` KUnit cases at two
  jiffies epochs, one 300 s after boot and one 2 s before `ULONG_MAX`.
* `replay_<rev>` is a discrete-event replay. It calls the TX site under
  `data_tx_lock` and the RX site under `data_rx_lock`, runs `ps_worker()` when
  the shim says the work is due, and models what is around them.

### Model and calibration

Parameters in µs, at the top of `harness/replay.c`:

| parameter | value | what it models |
|---|---|---|
| beacon interval / DTIM | 102 400 / 3 | the AP's beacons |
| `tx_path` / `rx_path` | 600 / 900 | host to radio, radio to host |
| `air` | 150 | one frame on the air |
| `wake` | 4000 | dozing radio until it can transmit |
| `retrieve` | 2000 | from TBTT until buffered frames flow |
| `fw_cmd` | 1500 | command 7 until the AP sees the mode |
| `cmd_rtt` | 1000 | how long `ps_worker()` waits for the firmware's answer; the data paths keep running meanwhile |
| `linger` | 5000 | after its own uplink the firmware stays awake this long, and the AP sends what it held (dynamic power save, or a U-APSD trigger) |
| `wired` | 500 | AP to a wired host |

They are chosen so that 1 Hz ping reproduces the published J716c medians:

| case | model | published |
|---|---|---|
| radio awake, outbound ping | 0.6 + 0.15 + ~1.0 + 0.15 + 0.9 ≈ 2.8 ms | 2.83, 2.90 ms |
| power save, outbound ping | + `wake` ≈ 6.8 ms (the reply comes back inside the linger) | 6.88, 7.31, 7.34 ms |
| power save, inbound ping | half a beacon interval + retrieval + reply ≈ 60 ms median | 57.1 (direction unstated), 71.9, 71.4 ms; with n = 21 per run, a median carries about ±11 ms |
| awake radio cost | awake share × 140–262 mW | 140 mW (`7e0a6da12`), 262 and 165 mW (power save off minus on at idle, #5773 and #5934) |

The outbound figures need a linger of at least ~1.1 ms: the gateway answers
about 1 ms after the request reaches it. Nothing published bounds the linger
from above, so the summary repeats every scenario at linger 0 (legacy power
save, where downlink waits for a beacon) and at 50 ms.

The traffic is seeded and closed-loop: a reply leaves only when its request
arrived. Every scenario except `wake`, `refused` and `udp-1hz-quiet` also runs
background traffic: group discovery at ~3/s, a TCP keepalive every 30 s and NTP
every 64 s.

| scenario | traffic |
|---|---|
| `idle` 600 s | background only |
| `ping-1hz` / `ping-150ms` / `ping-50ms` | Mac pings the gateway (the last one for 24 s) |
| `ping-in-1hz` | a wired host pings the Mac (the upstream measurement) |
| `udp-1hz` | one-way datagram per second (the upstream one-way case) |
| `udp-1hz-quiet` | the same with no background traffic (added after the first run, see [Results](#5-results)) |
| `typing` | SSH keystrokes: log-normal gaps, median 160 ms; words and pauses; echo 20–24 ms; delayed ACK 40 ms |
| `game-tick` | 64 Hz each way, independent clocks |
| `game-stream` | 60 fps × 20 packets down (4 in a low phase), 125 Hz input and 30 Hz feedback up |
| `web` | DNS, SYN, request, then 80–1500 packets at 4000/s with an ACK every second one |
| `bulk` | 4000 packets/s down for 30 s |
| `dl-stream` | a 200-packet buffer fill, then 150 packets/s down only (UDP) |
| `wake` (scripted) | suspend, resume, both suspend aborts, power save off and on, a reconnect, stale pairing across a setting change and a reconnect, an exchange during the restore command, and an exchange 90 ms into a hold |
| `refused` (scripted) | the firmware refuses restores: 3, then all, across a disconnect and reconnect |

Invariants are checked after every event and every worker run. A violation
ends the run with exit 2:
* no hold while power save is off;
* no hold without a worker that will end it, while connected, unpaused and
  awake;
* the radio not awake more than `PS_IDLE_TIME` + 2 × `PS_SAMPLE` + 0.5 s after the
  last unicast frame, in awake time;
* no command from the worker while the transport is paused;
* the scripted checks.

### Checks, predictions and mutants

`tests/test_replay.py` runs 8 revision variants × 15 scenarios × seeds 1–3 × both
epochs. It adds power save off for build 58 and the port, the linger
sensitivity, and reruns: 984 runs in all. It writes
`results/replay-<stamp>.jsonl` and `results/replay-summary.md`.

| id | hard check (fails the run) |
|---|---|
| H1 | a rerun is byte-identical |
| H2 | no violation in any run |
| H3 | the boot and wrap epochs agree (pairs with a unicast note at jiffies 0 are skipped: there `last_unicast = 0` means "none", a harmless upstream quirk) |
| H4 | power save off: the port's output equals build 58's, the worker never runs, the radio is awake throughout |
| H5 | the regressions reproduce: one-way 1 Hz sends keep `7e0a6da12` (and `b66cdff4f` with the parameter) awake; `576754e89` fixes that for one-way sends (checked on `udp-1hz-quiet`, restated after the first run, see [Results](#5-results)) but keeps 1 Hz ping awake and makes inbound 1 Hz ping fast; `b66cdff4f`'s default matches build 58 |
| H6 | the port against build 58, power save on: idle and one-way traffic at most 1.5 points more awake; 1 Hz ping at most 20; game downlink p95 under 10 ms; bursts and streams no worse (5 % + 1 ms); no latency regression (1 ms); bounded mode switching at 150 and 50 ms |
| H7 | the port behaves exactly as `95fa57581` and main |

The predictions P1 to P18 were written into the test before the first run.
They are reported as hits or misses, never tuned:
* the published values (P1 to P12);
* the expected effects of the port (P13 to P18).

Facts that a run exposed after the checks were written are reported as
observations (O1), and never pass or fail.

`harness/mutate.sh` plants 10 mutants in a copy of the port. `kunit` mode runs
the upstream KUnit cases against them. `replay` mode runs
`tests/test_replay.py --binary` (seed 1, boot epoch, H2/H4/H6). Each mutant
breaks one property, and the check meant to catch it is:

| mutant | what it breaks | caught by |
|---|---|---|
| `long-exchange` | exchange hold 2 s | H6 1 Hz ping awake, `wake` 101.195 s |
| `one-way-exchange` | any earlier opposite unicast pairs | H6 one-way UDP |
| `no-restart-pending` | an aborted suspend strands a request | `wake` 45.4 s |
| `no-restore-recheck` | activity during the restore command is lost | `wake` 98.4 s (needs `cmd_rtt`) |
| `keep-stale-tx` | a send before a setting change or reconnect pairs after it | `wake` 90.08 and 93.08 s |
| `ignore-user-off` | the worker runs with power save off | H4 |
| `exchange-renews-long` | exchanges start 2 s holds | H6 1 Hz ping awake |
| `no-rate-renewal` | a long hold ignores the traffic rate | H6 `dl-stream` |
| `burst-threshold-off-by-one` | 64 frames are no longer a burst | `wake` probes |
| `exchange-ignores-age` | a late worker over-extends the hold | `wake` 101.195 s |

One more mutant was tried and dropped. Widening `age < PS_EXCHANGE_TIME` is
equivalent: the `time_after()` test beside it already rejects stale pairs.

## 5. Results

The result of record is the run of 2026-12-21 07:15 EST. It was one niced job,
`harness/window.sh`, and every step returned 0. The guard read AC and a SoC die
temperature of 63 °C.
* Log: `results/window-20261221-071535.log`.
* Summary: `results/replay-summary.md`.
* Raw output: `results/replay-20261221T0715.jsonl`.

| step | result |
|---|---|
| upstream KUnit cases, both epochs | `7e0a6da12` 6/6, `b66cdff4f` 8/8, `576754e89` 10/10, `95fa57581` 16/16, main 16/16, port 16/16 case runs |
| patch check | `0001-…` applies with `patch -p1` to a fresh copy of build 58, its sha256 matches, and the result equals `src/port` |
| replay | 984 runs; H1 to H7 pass (30 byte-identical reruns, no violation, 39 power-save-off pairs equal) |
| predictions | 20 of 20 hit (P1 to P18; P18 has three rows) |
| mutants | 10 of 10 caught by the KUnit cases, 10 of 10 by the replay; the unmutated port passes the same replay checks |

**A/B, power save on.** These are means over three seeds, in ms. With power
save off, the default, the radio is awake 100 % of the time in both builds, and
the port's output equals build 58's (H4).

| workload | build 58 | port | radio awake, 58 → port | ≈ mW, 58 → port |
|---|---|---|---|---|
| SSH typing echo, p50 / p95 | 77.0 / 124.4 | 26.0 / 104.9 | 6.7 → 48.3 % | 9–18 → 68–126 |
| game state downlink 64 Hz, p50 / p95 | 4.5 / 10.3 | 1.1 / 1.1 | 53.3 → 90.9 % | 75–140 → 127–238 |
| game input uplink, p50 | 4.75 | 0.75 | (same run) | |
| page load, p50 / p95 | 460.6 / 611.0 | 385.4 / 539.5 | 17.4 → 18.1 % | 24–45 → 25–48 |
| ping 50 ms, p50 | 6.8 | 2.8 | 14.7 → 80.3 % | 21–39 → 112–210 |
| ping 150 ms, p50 | 6.8 | 6.8 | 6.2 → 71.0 % | 9–16 → 99–186 |
| ping 1 s outbound, p50 | 6.8 | 6.8 | 1.0 → 11.2 % | 2–3 → 16–29 |
| ping 1 s inbound, p50 | 60.1 | 59.1 | 1.2 → 10.8 % | 2–3 → 15–28 |
| one-way UDP 1 s, uplink p50 | 4.8 | 4.8 | 1.0 → 1.6 % | 2–3 → 2–4 |
| the same, no background | 4.8 | 4.8 | 0.9 → 0.9 % | 1–2 → 1–2 |
| idle, unicast downlink p50 / p95 | 55.0 / 100.8 | 54.9 / 100.8 | 0.1 → 0.6 % | 0 → 1–2 |
| game stream, bulk, downlink stream, p95 | 3.9, 1.1, 1.1 | unchanged | 76.7 / 53.4 / 70.1 → 76.9 / 53.8 / 70.2 % | within 1 |

Reading:
* **The port helps sustained two-way traffic.**
  * Typing echo median −51 ms; game downlink p95 10.3 → 1.1 ms; game uplink
    median −4 ms; page load median −75 ms.
  * 50 ms pings drop to the power-save-off latency.
* **It pays for that in awake time on the same workloads.** The worst is ping at
  150 ms: +65 points awake with no latency gain. This is the adverse case
  upstream saw.
* **1 Hz ping in either direction**: no latency change, and +10 points awake.
  That is about +14–27 mW; upstream measured +23 mW (P8).
* **Idle and one-way traffic** stay within 0.5 points, about 1–2 mW.
  **Bursts and streams** are unchanged, since the volume path is build 58's.
* **The size of the gain rests on the firmware's linger** after its own uplink
  (see the sensitivity table in the summary).
  * With a 50 ms linger, build 58 already reaches 27.8 ms typing echo and 1.1 ms
    game downlink. The port then buys almost nothing there, yet typing still
    costs 36.9 → 52.3 % awake.
  * With no linger, the port's gains grow: typing 82.5 → 26.0 ms, game 54.7 →
    1.1 ms.
  * Only the hardware A/B can settle which case applies.

**Lineage, power save on.** Every published regression reproduces, and every
published fix holds (H5):
* `7e0a6da12`, and `b66cdff4f` with `unicast_ps_hold=1`: one-way 1 Hz UDP keeps
  the radio 99.5 % awake.
* `b66cdff4f` by default behaves as build 58.
* `576754e89`:
  * outbound and inbound 1 Hz ping, 99.5 % awake;
  * inbound p50 2.85 ms (published 2.43);
  * one-way sends without background, 0.91 % awake, as build 58.
* `95fa57581`, main and the port give identical output (H7).

**The first run failed one check, and the check was restated afterwards.**
* The first full run was at 07:12 (`results/window-20261221-071214.log`,
  `results/replay-20261221T0712.jsonl`). It failed the H5 check "`576754e89`:
  the two-way rule ends the one-way regression" on `udp-1hz`: 10.83 % awake,
  against a bound of 3.04.
* The one-way sends were not the cause. `576754e89`'s 2 s hold follows every
  request and reply, and the background traffic contains two kinds of exchange:
  * a TCP keepalive every 30 s;
  * NTP every 64 s.
  These cost 2/30 + 2/64 ≈ 9.8 % awake by themselves.
* `576754e89` is 9.60 % awake at idle with no sends at all: 57 mode changes for
  29 unicast downlink frames.
* This is #5934's defect showing through background traffic. It agrees in
  direction with #5773's own note that idle and one-way UDP were "about 0.10 W
  higher than the parent". The model gives 9.5 points, about 13–25 mW.
* The check now runs on a new background-free scenario, `udp-1hz-quiet`, where
  `576754e89` is 0.91 % awake. The idle cost is reported as observation O1,
  which never passes or fails. Since the restatement came after seeing data, the
  failed run is kept.
* The 07:14 and 07:15 runs passed.

## 6. Limits

* **A model, not a measurement.** The replay runs the real decision code. The
  radio, firmware, AP and traffic around it are a model, and its numbers are
  only as good as the calibration above. That calibration rests on short
  upstream runs on one AP: 21-ping medians and 30 s power windows, which the
  authors call directional.
* **The firmware is the big unknown.**
  * How long it stays awake after its own uplink, and whether the AP then
    releases what it held, decides how much the port helps. The sensitivity
    table shows the range.
  * Command latency, refusal behaviour and the cost of a mode switch are
    assumptions. Mode-switch churn (#5934's 150 ms case) is counted, not
    priced.
* **Not modelled:**
  * contention, retries, rate adaptation, roaming;
  * multiple APs, multicast-to-unicast;
  * U-APSD service periods in detail;
  * per-batch RX notes (the replay notes each frame);
  * CPU wakeups from the worker;
  * beacon reception energy.
* **Power** is the awake share × 140–262 mW, a whole-system estimate from
  upstream. The beacon wakes are excluded and are the same for both builds.
* **Wake** is modelled only at the driver-state level: the order of the
  suspend, resume, abort, connect and leave steps. Firmware sleep, WoWLAN and
  PCIe link states are out of scope.
* **One check was restated after seeing data**: H5's one-way check for
  `576754e89` (see [Results](#5-results)). The failed run is kept, and the
  effect behind it is reported as O1.
* **What is not tested here:**
  * the module was not loaded;
  * no KUnit ran in a kernel (build 58 has no `CONFIG_KUNIT`);
  * no traffic touched the NIC.

## 7. Guarded A/B

The A/B was done in the replay, with no hardware: build 58 against the port on
identical seeded traffic. The guards are:
* H4: the default is unchanged;
* H2: invariants on every event, plus the scripted wake checks;
* H6: no-regression and cost bounds;
* the replay mutants, which show those checks bite.

A hardware A/B is a rollout prerequisite. It was not run here, because it
needs a kernel with the port and live power-save changes.

## 8. Rollout prerequisites

None of these has been done.

1. **Prefer a newer build to a build-58 one-off.**
   * Build 71 already carries the identical policy.
   * Main also carries the CLKREQ#/ASPM board configuration, which saves an
     order of magnitude more at idle.
   * A one-off for 58 makes sense only if 58 must stay.
2. **If it is a 58 one-off:**
   * apply `patches/0001-…` in the coordinator's isolated kernel build;
   * build the kernel package so that the module is signed by that build's key;
   * run the T6050 KUnit suite in a KUnit configuration (QEMU);
   * never hand-load the module.
3. **No live module swap.** `btcentauri_t6050` depends on
   `apple_centauri_t6050`. Replacing it takes Wi-Fi and Bluetooth down, so it
   goes through a reboot into the new kernel.
4. **A hardware A/B on battery**, extending the `IDLE.md` protocol (same AP,
   fixed brightness, A B A B, 10 min arms).
   * Arms:
     * build 58 with power save off (today);
     * build 58 with power save on;
     * the new kernel with power save on.
   * Measure the median `power_now` and the latency of each workload:
     * inbound and outbound 1 Hz ping;
     * ping at 150 ms;
     * an SSH session typing;
     * a game or a streamed game;
     * idle.
   * Accept if the new kernel's latency is within 2 ms of power save off for
     sustained interactive traffic, and it saves at least 50 mW over power save
     off at idle.
5. **Power save stays opt-in and battery-only**, through the `wifi-ps` hook in
   `IDLE.md`. On AC, and by default, NetworkManager keeps it off, and the port
   is inert.

## 9. Rollback

* Here: delete `summit/sleep/wlan`. Nothing outside it changed.
* After a rollout: boot the previous kernel. To return to the default
  immediately, `iw dev wlp1s0f0 set power_save off`, or reconnect so that
  NetworkManager re-applies `wifi.powersave = 2`.

## 10. Reproduce

From `summit/sleep/wlan`, on AC, outside the coordinator's quiet windows:

```
bash ../bench/guard.sh
bash harness/build.sh                       # host gcc, ASan and UBSan; seconds
for r in 7e0a6da12 b66cdff4f 576754e89 95fa57581 main port; do build/harness/kunit_$r; done
nice -n 19 python3 -I -B tests/test_replay.py   # writes results/replay-*
bash harness/mutate.sh kunit                # 10 mutants, all caught
bash harness/mutate.sh replay               # 10 mutants, all caught
```

`CUTOFF=0744 bash harness/window.sh` runs all of the above, plus the patch
check and a control run, as one job at nice 19. It skips any step that would
start after the cutoff (HHMM) and logs to `results/window-<stamp>.log`.

To rebuild the modules (a few seconds each), set `P` to
`../../toolchain/root/usr` and run:

```
PATH=$P/bin:/usr/bin LD_LIBRARY_PATH=$P/lib nice -n 19 make -C ../../toolchain/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build M=$PWD/src/port/centauri/t6050 MO=$PWD/build/port ARCH=arm64 LLVM=1 W=1 -j3 modules
```

## 11. Files

| path | contents |
|---|---|
| `WLAN.md` | this report |
| `upstream/` | pinned exports, `PROVENANCE.txt`, PR JSON (`prs/`, untrusted data) |
| `patches/` | the squashed port and the four upstream patches |
| `src/58`, `src/port` | private copies |
| `harness/` | `extract_ps.py`, `shim.[ch]`, `kunit_run.c`, `replay.c`, `build.sh`, `mutate.sh`, `window.sh` |
| `tests/test_replay.py` | checks, predictions, A/B tables |
| `build/` | module builds, host binaries, mutants |
| `results/` | replay output and summaries |
