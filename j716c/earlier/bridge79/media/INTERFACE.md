# bridge79/media interface

Nothing here is installed. The device suites are on hold. Use [the control guide](CONTROL.md)
to distinguish small offline tests from the real foreground scopes and playback checks.
The normal exit codes are 0 for pass, 1 for regression or safety failure and 2 for
unavailable, pending or refused. Run from the repository root.

| Command | What it does |
|---|---|
| `python3 -IB summit/bridge79/media/probe.py [--no-journal]` | Snapshot for the next trial. JSON on stdout; about 40 ms here, always under 5 s. Engines by V4L2 name, AVD state, sound cards and PCMs, speaker safety (unlock parameter, self-check bound to this release, one supervisor), package floors, launcher pins, current-boot journal. Keys: `verdict`, `exit`, `platform`, `regressions`, `pending`, `unavailable`, `known`, `attention`, `untested`, `snapshot`, `journal`. |
| `python3 -IB summit/bridge79/media/parity.py modules\|dt\|journal\|all [--save]` | Bounded static 58 vs 79 parity: module metadata and safety strings, the pinned boot DTBs (sha-verified, phandles resolved), and the latest 79 boot against the nearest 58 boot in the journal. `--save` writes `evidence/parity-*.json`. |
| `python3 -IB summit/bridge79/media/parity.py compare REF.json CAND.json` | Compares two probe outputs, for example 58 now against 79 at 205 s. |
| `python3 -IB summit/bridge79/media/gate.py explain [--feature F]` | Admission per feature: `prores-encode`, `prores-decode`, `prores-play`, `ave-h264`, `avd-decode`, `jpeg-encode`, `jpeg-decode`. 58 keeps today's ProRes decisions. 79 admits a feature only with a record from a slot run that matches the release, module, tool and firmware. Any speaker unlock refuses everything (exit 1). |
| `python3 -IB summit/bridge79/media/candidates/build.py build\|test\|verify` | Staged `runtime.py` (Studio, Shots, Play) and `player.py` (Play `__main__.py`) with the 58 pin replaced by `bridge_gate.py`. `test` runs the original offline suites before and after the overlay, the admission tests and 6 gate mutants in a tmpfs sandbox. |
| `python3 -IB summit/bridge79/media/live/run.py --plan SUITE` | Preconditions and exact jobs. Reads sysfs and procfs only. Suites: `prores`, `prores-play`, `ave`, `avd`, `audio-graph`. |
| `python3 -IB summit/bridge79/media/live/run.py --slot TOKEN SUITE [--record]` | **Blocked.** Future supervised route only. Runs on generated patterns in bubblewrap, with only the engine's nodes under /dev, under the shared lease, on AC, below 60 °C to start and aborting at 70 °C. Writes `evidence/live-*.json`. With `--record` on 79, the parent verifies a successful exit and saves evidence before writing records to `~/.local/share/eyelinux/media79/qualified/`. `audio-graph` only reads `pw-dump`; nothing plays or records sound. |
| `python3 -IB summit/bridge79/media/live/run.py compare BASE.json CAND.json` | 58 vs 79 live comparison: per-feature pass/fail and PSNR drift ≤ 0.5 dB. |
| `nice -n 19 taskset -c 17 python3 -IB summit/bridge79/media/tests/test_offline.py` | 47 ordinary checks, with the six integration cases skipped by default. |
| `AVD.md` | Firmware gap, signed-package provenance and options, with upstream citations. |
