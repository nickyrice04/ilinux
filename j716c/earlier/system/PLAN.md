# J716c engineering cycle · December 22, 2026

Target the 11–11:30 a.m. Eastern review on Dec 22. All work stays on the working Linux build 58. The owner authorized short bounded CPU-only measurements on AC, with memory, temperature and wall limits. Leave sleep, reboots, GPU work and power changes for a session with the owner. Keep the incident restrictions and existing installation intact during development. No persistent service is needed for a comparison.

Start with the practical problem on this Linux machine. Identify the actual paths and a repeatable baseline. Consult applicable Apple source and local binaries for a specific question. Separate a build-time or static inference from observations. Use that comparison to eliminate avoidable work, implement a reversible Linux candidate, measure correctness, responsiveness, useful throughput and energy, then challenge the winner against a meaningful alternative. Keep negative results. Use the next review for measurements requiring real peripherals or a second OS.

## Questions to answer first

* How long do an edit, launch or task handoff wait under contention? What work is the machine actually completing during that time? Do the existing controller, desktop priority, placement and application worker count cooperate?
* Can a build keep the desktop available at lower joules per completed job, without arbitrary global limits? Compare to the existing background launcher and unrestricted placement at fixed work.
* Does the desktop have unnecessary steady-state wakeups? Can a lifecycle or event replace a timer without changing idle protection, input, fullscreen or hotplug?
* Which visible graphics errors have a specific implementation cause? Can a fallback preserve output and latency? Which steps require a real GPU before promotion?
* What blocks apps or makes them restart work, lose state, reserve hardware unnecessarily or go silent? Check actual launcher paths, memory pressure and retries. Treat local assistance as one of the interactive clients.
* Where are battery, wake, media and device claims still based on proxies? Distinguish known Linux defects, feature gaps, and missing matched measurements.

## Controls

* Fixed work and output checks. Give the foreground and background separate latency and useful-work measures. Count missed deadlines, failures and skipped trials.
* Compare equal elapsed intervals through recovery as well as completion. Treat supply and system sensors as related. Check timing offsets and uncertainty before declaring savings. Record profile, power source and initial thermal state.
* Check edge cases and rollback before changing defaults. Compare Apple versions by identity, using the [reference inventory](../mac-reference/README.md). Keep proprietary images and tool output private.
* Claude workers use Opus 5.6 at xhigh through Orca. Direct inference, integration and decisions stay with Codex. Each assignment is in dispatch. Build and test candidates in their own directories. Record any assumptions and remaining physical checks.

