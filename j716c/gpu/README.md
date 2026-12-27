# The desktop while the GPU is busy

**Smooth. Nothing to install.** Measured December 23, 2026, in a private desktop, two cells per load. "Too late" means the GPU
needed more than 7 of the 8.3 ms between two screen refreshes.

| Beside a small window | Normal priority: too late, key to screen | High priority: too late, key to screen |
|---|---|---|
| Idle | 0%, 7 ms | 0%, 6 ms |
| Compute jobs of 20 ms | 66%, 15 ms | 2%, 9 ms |
| Compute jobs of 50 ms | 90%, 30 ms | 0%, 7 ms |

- The live compositor asks for high priority. Its two helper contexts logged that they got it, so I infer it for the main one, whose log line is hidden.
- Chromium kept 120 frames a second beside every load. GPU and build together: 0–3% too late, build and load as fast as before.
- **Weak spot:** full-screen draws of 50 ms made half of the window frames too late. Only the drawing program can fix that, by splitting them (12 ms pieces: 4%).
- Low priority for heavy programs and a shorter queue did not help.
- **Power:** at rest the compositor used no GPU time (one 10 s sample). A smooth spinner redraws 120 times a second and costs roughly 1–2 W; a stepped one 12 times.

**Not known:** how flips on the real screen behave under load. `busygpu.py` and `spinpower.py` repeat the runs, raw rows are in `runs/`.
