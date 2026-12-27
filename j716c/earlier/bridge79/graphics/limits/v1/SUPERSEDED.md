# First limits proposal (2026-12-21 14:30-14:50), superseded

Superseded by `limits/AUDIT.md`, `limits/b79limits.py`, `limits/graphics79-limits.patch` and
`limits/test_contain.py`.

These files are kept as a record only:
- `test_limits.py` and `test_adopt.py` start real subprocesses and bwrap sandboxes. Do not run them while hardware
  and sandbox work is paused.
- The old module raised `oom_score_adj` to 1000, a global OOM priority change the coordinator ruled out. The new one
  does not.
- Their results are in `evidence/`: 43/43 and 13/13 at 14:46.
