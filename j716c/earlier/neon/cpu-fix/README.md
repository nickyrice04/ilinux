# CPU Boost Floor-Filter Fix (`neon/cpu-fix/`)

Candidate patches and offline replay verification for the single-thread CPU boost false-drop issue on J716c (`eyelinux-cpu-cadence.py` and `eyelinux-thermal-light.py`), prepared for Astra to review, integrate, and live-verify.

> **Scope & Safety Receipt**
> - All files in this directory are strictly offline candidates and tests; **no installed files under `/usr/local/lib/`, `/etc/`, `/var/lib/`, or `/run/` were modified**, no `sudo` was run, and no live workloads were executed.
> - **All existing clock, thermal, power, AC, display, lease, ownership, and fail-closed ceilings are unchanged** (`ADMITTED`, `MODES`, `LIGHT_LEVELS`, `60/66/67/72/76 °C`, `24/31 W`, `0.35 s / 7.1 s` receipt, `110 s / 100 s` leases, `EY_OWN` / `OWN`).
> - Both candidate scripts remain stdlib-only and pass `python3 -I -S -B` compilation.

---

## 1. Deliverables & SHA-256 Receipts

| File | Role | SHA-256 |
|---|---|---|
| `/usr/local/lib/eyelinux-cpu-cadence.py` *(base, untouched)* | Installed requester baseline | `d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3` |
| `neon/cpu-fix/eyelinux-cpu-cadence.candidate.py` | Patched requester candidate | `d81e513662da837b165e2556918df03641a1cfe6c052ca9e8cc414f76dfd1ceb` |
| `neon/cpu-fix/eyelinux-cpu-cadence.patch` | Unified diff (`--fuzz=0`, 176 lines) | `c689417a53b67b19ba63bdb62682b26c49706e0a124be41031fec897096348cd` |
| `/usr/local/lib/eyelinux-thermal-light.py` *(base, untouched)* | Installed thermal service baseline | `4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae` |
| `neon/cpu-fix/eyelinux-thermal-light.candidate.py` | Patched thermal service candidate | `06658defb9273c3bcf6cea1c371da180f55e7772d4452127d350d45876756665` |
| `neon/cpu-fix/eyelinux-thermal-light.patch` | Unified diff (`--fuzz=0`, 79 lines) | `90425ea6605a78b4f66526f5e4156bc64e272a989deaee4a266afa436d249299` |
| `neon/cpu-fix/replay_test.py` | Offline trace replay & fail-closed suite | Run via `python3 -I -B neon/cpu-fix/replay_test.py` |

---

## 2. Root Cause Confirmed from Saved Traces

1. **Brief frequency votes during single-thread work (`parity/runs/min-events-c55vvtxl/events.jsonl`):**
   - Across all 4 high-resolution (5 ms) captures, **184 / 184** raised `scaling_min_freq` pulses lasted **18.6–37.2 ms** (median ~23 ms, max 37.2 ms; matching `feed.rs` ~20 ms floor votes plus jitter) before returning cleanly to `[300, 300, 300]` MHz. Tightest inter-pulse gap during active work was 83–91 ms.
   - Because both daemons tested single-point `scaling_min_freq == 300000` equality (`eyelinux-cpu-cadence.py:310,349` and `eyelinux-thermal-light.py:476`), baseline suffered **7 brief thermal cuts** (`base_while_high = 0.480 s` across Runs 0, 1, 3, each 64.7–74.1 ms, all within 30 ms of a brief pulse) plus premature requester drops. Run 2 had 0 drops and completed in `4.337 s` vs `4.76–4.89 s` on Runs 0, 1, 3.
2. **250× amplification into 5-second guard holds (`parity/runs/one-fma-pair-dkoqttkr/data.jsonl`):**
   - **10 / 10** inotify `witness` snapshots occurred at `low == [1992, 1992, 1980]` MHz, cool die (`48.7–54.3 °C`), and `when - start >= 2.571 s`.
   - Once a `3696 MHz` burst exceeds `2.6 s`, `eyelinux-cpu-cadence.py:414-415` checks `s['requested_khz'] == self.token[0]`. A single 20 ms pulse caught by `eyelinux-thermal-light.py` makes thermald write `requested_khz = 2100000`, tripping `'thermal acknowledgement missing'` -> `'telemetry unavailable'` -> a **5-second `'guard hold'`** at `2100 MHz`.
3. **Why `agx_stats` (`busy_ns` / `gpu_ns`) is NOT used to excuse raised floors:**
   - In `parity/runs/cyber-economy-lom9e5os/system.jsonl` (40 FPS Cyberpunk with continuous 49.8 s `scaling_min_freq` pins), `gpu_busy_frac` median was only `0.0005` (`p95 = 0.0991`), and in `cycles-gpu-30` max was `0.0181`.
   - Therefore **`scaling_min_freq` persistence itself** is the authoritative, reliable kernel signal: `18.6–37.2 ms` isolated pulses for transient compositor/feed votes vs `>= 50 ms` continuous or high-duty-cycle elevation for GPU/sustained floor pressure (`2.3 s – 71.1 s` in Qwen and Cyberpunk traces).

---

## 3. Two-Tier Coordinated Fix Design

The fix coordinates requester and thermal-service timing so a healthy requester **always** steps down cleanly (`3696 -> 2964 MHz`, resetting `last_change` with zero guard holds) before the thermal service's independent fail-closed backstop cuts to `2100 MHz`.

### A. Requester (`eyelinux-cpu-cadence.py`) — `FloorFilter`
- **Instant gates run first (`0 ms` exit):** `code`, `target`, `policy.hold`, `policy.busy`, `LIGHT_SWITCH`, `LIGHT_WAKE`, `busy/top/confirm`, `temperature >= 60/66 °C`, `light_budget >= 24/31 W`, and `span` are checked **before** any floor confirmation wait. Genuine thermal/power trips exit in **0 ms**.
- **Strict sysfs validation (`read_floors`):** Requires exactly 3 policies and `300000 <= freq <= 5000000` kHz; any missing/corrupt/out-of-range value raises and fails closed. Clock rollback (`now < last_now` or `after < now`) fails closed immediately.
- **Fast path (all `300000`):** Returns immediately (`0 ms` overhead on ~94% of ticks), honoring a `0.50 s` `hold_until` hysteresis after sustained floor pressure ends.
- **Brief-pulse confirmation (`48 ms`):** On a raised `scaling_min_freq`:
  1. Records timestamp in a rolling `0.60 s` window; if `>= 4` raised ticks occur within `0.60 s`, declares sustained pressure immediately (`0 ms` wait).
  2. Otherwise waits **`0.048 s`** (`> 37.2 ms` max observed brief pulse) and re-reads all 3 policies. Because `service()` sleeps `max(0.01, start + delay - CLOCK())` (`delay = 0.10 s`), the 48 ms confirmation is absorbed inside the 100 ms loop period, keeping `counters()`/`utilization()` delta strictly at `0.10 s` (well inside `0.08 < delta < 0.65`).
  3. If **still raised**: declares sustained pressure, sets `hold_until = after + 0.50 s`, calls `Light.release(now, 1.0)`, and returns `2964` (clean `3696 -> 2964 MHz` step-down, worst-case latency **`148 ms`**).
  4. If **cleared back to `[300, 300, 300]`**: ignores the brief pulse, then **re-verifies** `LIGHT_SWITCH`, `LIGHT_WAKE`, `AC == b'1'`, `PANEL > 0`, direct hotspot `raw` (`60/66/67/72/76 °C`), `light_budget(hot)` (`24/31 W`), and refreshes `now = CLOCK()` before re-checking `span` and writing a fresh `LIGHT_RECEIPT`.
- `Governor` shares one `FloorFilter` across `Light.limit()` and `early_step()`, and re-checks `AC` and `PANEL` right after `Light.limit()` so a mid-confirm unplug or display blank drops immediately to `BASE` (`2100 MHz`, `'battery'` / `'display off'`).

### B. Thermal Service (`eyelinux-thermal-light.py`) — `FloorGuard` (`ey_floor`)
- **Zero-trust independent backstop inside `ey_light()`** (runs at `65 ms` cadence via `EarlyWake` whenever `value in EY_LIGHT`).
- **All immediate checks remain `0 ms` before `ey_floor`:** `EY_OWN` ownership (leaves external `ilinux-cpu` admin requests untouched), `1 < temp < 66`, `ey_enabled()`, `ey_guarded()` (`AC == 1`, `PANEL > 0`), and `EY_RECEIPT` (`value == stamp`, `started <= sent`, `0 <= now - sent < 0.35`, `0 <= now - started < 7.1`).
- **Sustained floor detector:**
  - Fails closed immediately to `EY_BASE` (`2100 MHz`) on `len(paths) != 3`, corrupt/unreadable/out-of-range `scaling_min_freq`, or backward clock (`now < last_now`).
  - Resets consecutive `streak` only on an explicit all-`300000` read (and expires stale streaks across `> 0.30 s` idle gaps). Rolling `recent` (`0.60 s`) is **not** cleared when `value not in EY_LIGHT`, preventing flapping bypasses.
  - Trips to `EY_BASE` with `0.50 s` `hold_until` when **`(streak >= 4 and now - first_seen >= 0.175 s)`** (~195 ms continuous at 65 ms cadence) **OR `len(recent) >= 6` within `0.60 s`**.
- **Timing separation invariant:** Requester worst-case sustained detection (`100 + 48 = 148 ms`) is strictly shorter than thermald's backstop (`~195 ms`), eliminating spurious mismatches on sustained GPU onset while guaranteeing `<= 200 ms` independent thermald cutoff if the requester freezes or is bypassed.

---

## 4. Offline Verification Results (`replay_test.py`)

Command:
```bash
python3 -I -B neon/cpu-fix/replay_test.py
```

### A. False Drops on Saved Single-Thread Traces

| Saved Trace | Metric | Baseline (`/usr/local/lib/`) | Candidate (`neon/cpu-fix/`) |
|---|---|---:|---:|
| `parity/runs/min-events-c55vvtxl/events.jsonl` (4 runs, full phase sweep) | Requester `Light.limit` false drops | `231 / 3758` ticks | **`0 / 3758`** (`231` brief confirms) |
| `parity/runs/min-events-c55vvtxl/events.jsonl` (4 runs, full phase sweep) | Requester `early_step` false drops | `231 / 3758` ticks | **`0 / 3758`** |
| `parity/runs/min-events-c55vvtxl/events.jsonl` (4 runs, full phase sweep) | Thermald `ey_light` false drops | `231 / 3758` ticks | **`0 / 3758`** |
| `parity/runs/min-events-c55vvtxl/events.jsonl` (20 coupled two-daemon sims) | Coupled drops / guard holds / tick delta | `1205` drops / `0` holds / `0.10 s` | **`0` drops / `0` holds / `0.10 s`** |
| `parity/runs/one-fma-pair-dkoqttkr/data.jsonl` (all 10 inotify `witness` pulses) | Mid-burst drops / 5 s guard holds | `10 / 10` drops, `10 / 10` holds | **`0 / 10` drops, `0 / 10` holds** |

### B. Sustained GPU & Mixed Workload Traces

Tested in two modes on every trace:
- **Mode A (healthy coupled pair, already `> 2.6 s` at `3696 MHz` when GPU starts):** requester detects sustained floor and cleanly steps `3696 -> 2964 MHz` with `0` guard holds.
- **Mode B (frozen/bypassed requester):** thermald `ey_light()` independently cuts to `EY_BASE` (`2100 MHz`).

| Saved Trace | Sustained Episodes | Longest Streak | Sample Raised Floor (MHz) | Requester Step-Down Latency (Mode A) | Thermald Backstop Latency (Mode B) | Guard Holds |
|---|---:|---:|---|---:|---:|---:|
| `cyber-economy-lom9e5os` | 11 | `49.831 s` | `[2652, 2652, 2580]` | **`147.0 ms`** | **`196.0 ms`** | **`0`** |
| `cyber-economy-0pmztumj` | 9 | `71.140 s` | `[2652, 2652, 2580]` | **`147.0 ms`** | **`196.0 ms`** | **`0`** |
| `qwen-new3072g4-talk-x0hzq2wa` | 17 | `2.312 s` | `[1992, 1992, 1980]` | **`147.0 ms`** | **`196.0 ms`** | **`0`** |
| `cycles-gpu-30-ordered-vdsx5j7u` | 4 | `0.088 s` | `[1992, 1992, 1980]` | **`68.0 ms`** | *(episode < 175 ms)* | **`0`** |
| `cycles-mixed-30-ordered-vfj5h3hp` | 1 | `0.175 s` | `[2964, 2964, 2880]` | **`68.0 ms`** | *(episode = 175 ms)* | **`0`** |

### C. Pulse-Width & Pulse-Rate Discrimination Matrix

| Isolated Pulse Width | Requester Trips (`3696 -> 2964`) | Thermald Backstop Trips (`-> 2100`) |
|---:|---|---|
| `20 ms`, `30 ms`, `37 ms`, `45 ms` | `False` | `False` |
| `50 ms`, `60 ms`, `100 ms` | **`True`** | `False` |
| `200 ms`, `500 ms` | **`True`** | **`True`** |

| Periodic 25 ms Pulse Rate (Duty Cycle) | Requester Trips | Thermald Backstop Trips |
|---:|---|---|
| `1 Hz` (2.5%), `2 Hz` (5.0%), `5 Hz` (12.5%) | `False` | `False` |
| `10 Hz` (25.0%), `20 Hz` (50.0%) | **`True`** | `False` |
| `30 Hz` (75.0%), `60 Hz` (100.0%) | **`True`** | **`True`** |

### D. Genuine Trips, Stale Readings & Fail-Closed Checks (`32 / 32 PASS`)

- **Genuine thermal trips:**
  - `parity/runs/one-fma-four-8gcn7_1j` witness row 2537 (`die_c = 67.24 °C`) + all 97 rows with `temp >= 66.0 °C`: **100% tripped at `0 ms`** in both requester (`2964`) and thermald (`2100`), even when `scaling_min_freq` was simultaneously raised.
  - Synthetic `60.0 °C` cold-start (`0 ms`), `66.0 °C` running (`0 ms`), and mid-48 ms-confirm hotspot jumps to `67.5 °C` (`-> 2652`) and `76.5 °C` (`-> 2100`): **PASS**.
- **Genuine power trips:** `24.0 W` start (`0 ms`), `31.0 W` running (`0 ms`), mid-confirm spike to `32.0 W`, and wrong `power1_label`: **PASS**.
- **AC & display checks:** AC unplug and display blank (`actual_brightness = 0`) both *before* tick and *during* the 48 ms confirm immediately drop to `2100 MHz` (`'battery'` / `'display off'`); thermald immediately returns `EY_BASE`: **PASS**.
- **Stale readings:**
  - `thermal.json` age `2.7 s` and `-0.6 s` (future): immediate `'telemetry unavailable'` -> `2100 MHz` + 5 s guard hold.
  - `LIGHT_RECEIPT` stale (`0.36 s`), future `sent`, expired duration (`7.15 s`), `started > sent`, mismatched `stamp`, corrupt JSON: immediate `EY_BASE` (`2100 MHz`).
  - `LIGHT_WAKE` flipped to `0` mid-confirm: immediate drop to `2964`.
- **Corrupt sysfs & clock rollback:** `len(paths) == 2`, `0 kHz`, `9999999 kHz`, non-integer `'abc'`, and backward clock (`now < last_now`): immediate fail-closed in **both** daemons.
- **Ownership, flapping & hysteresis:**
  - Missing `EY_OWN` or `mtime_ns` mismatch (external `ilinux-cpu` command): `ey_light()` leaves admin request untouched; `Governor.tick()` yields `'external control'` and unlinks `OWN`.
  - Flapping requester (`3696 <-> 2964` every 100 ms under sustained GPU): thermald `FloorGuard` still accumulates and cuts to `EY_BASE`.
  - `0.50 s` `hold_until` suppresses a single 1-tick dip to `300 MHz` during GPU activity, then cleanly re-enables `3696 MHz` after `> 0.50 s` idle.

---

## 5. Integration & Live Verification Notes for Astra

1. **Pre-apply verification (offline):**
   ```bash
   python3 -I -B neon/cpu-fix/replay_test.py
   ```
2. **Apply patches cleanly (when ready for a live trial):**
   - Both patches apply with `--fuzz=0` onto the current `/usr/local/lib/eyelinux-cpu-cadence.py` (`d55eb09c...`) and `/usr/local/lib/eyelinux-thermal-light.py` (`4d125f5d...`), producing the exact `.candidate.py` SHA-256 digests above.
   - Verify syntax under isolated mode after staging:
     ```bash
     python3 -I -S -B -c "import pathlib; [compile(pathlib.Path(p).read_text(), p, 'exec') for p in ('/usr/local/lib/eyelinux-cpu-cadence.py', '/usr/local/lib/eyelinux-thermal-light.py')]"
     ```
   - Restart `eyelinux-thermal-light` first, then `eyelinux-cpu-cadence` (so the thermal service already tolerates brief pulses before the requester stops dropping on them).
3. **Suggested live verification matrix (for Astra):**
   - Re-run `parity/src/min-events.py` (4 × 131,072 blocks): confirm `base_while_high == 0.0 s`, zero premature `floor120` transitions, and consistent ~`4.3–4.4 s` completion times.
   - Re-run `one-fma-pair` (`daily` + `early` 7 s bursts): confirm `0` five-second `'guard hold'` / `'telemetry unavailable'` locks while keeping genuine `>= 66 °C` cutoffs intact.
   - Run a sustained GPU load (e.g., `cyber-economy` or `qwen` talk) alongside a single-thread burst: confirm requester cleanly steps `3696 -> 2964 MHz` within `~150 ms` with `0` guard holds.
   - Spot-check AC unplug, display blank, and direct `ilinux-cpu` manual override to confirm all existing safety & ownership invariants hold live.
