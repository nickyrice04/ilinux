# M1 review of J716c RAM1

Review the source and offline receipts while both Macs run normally. A new
lab-only boot and recording require a later handoff.

1. Check that the [RAM1 candidate](../../kernel/experiments/j716c-inline-candidate/README.md)
   binds the loader, exact matched Image, collector, and projected board DT.
   The producer's [fileset and native scope](../../native/boot/26b131-j716c-ram1.md)
   give the expected bytes, SHA-256 and gate results.
   Record whether the private build inputs and artifact are available locally
   before attempting an independent reproduction. The repository carries
   source and bounded evidence.
2. Review the single-session capture plan. Match these complete markers to
   the candidate. Record the last confirmed stage if a later one is absent.

   | Screen | Interpretation |
   | --- | --- |
   | Apple logo, black screen or unreadable display | No positive loader evidence. |
   | `J716C-26B131-RAM1  AURA ENTRY` | Aura reached the board-bound checkpoint. |
   | `OS LOADER MISMATCH`, `FINAL DT REJECTED`, `ANS SHUTDOWN STOPPED`, `DISPLAY HANDOFF STOPPED`, or `LINUX HANDOFF STOPPED` with the RAM1 tag | Loader reached its diagnostic stop. Capture the exact wording, including any `OBSERVED OS LOADER` line, and return. |
   | `J716C-26B131-RAM1    LINUX PID 1 STARTED` | Linux loaded the intended RAM collector. Capture reported release, OS loader and ANS DT status. |
   | `J716C-26B131-RAM1    COLLECTION COMPLETE` | Capture online and exercised counts by core type, timer results, checksum and the 60-second health check. Partial counts are valid evidence. |

3. Before an authorized recording, verify focus, current display exposure and
   the full console area. Preserve existing local-only recording rules. Keep
   authentication and personal screens out of the clip. Use the operator’s
   stopwatch as the deadline. The Lab boot has no proven automatic recovery.
4. Review the observed one-time return through Startup Options to Macintosh
   HD and verify its default separately if changed during an approved visit.
   Recovery of the named stock Lab is a separate procedure. On 26B131, the
   retained boot021 rollback still lacks a functional test.
