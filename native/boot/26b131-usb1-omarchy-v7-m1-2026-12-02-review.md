# Omarchy v7: M1 offline review, December 2, 2026

**Offline PASS for one owner-cued WFI desktop boot.** Reviewed source `84d86c2`.
All three delivered kits match their size/digest pins; all three offline preflights
pass using the existing pinned client environment. No install or dependency change.

Each add-on contains exactly 47 entries, with exact source bytes, modes and links.
Stage 2, device trees, kernel, private firmware, fixed Wi-Fi module and benchmark
binaries match v6. The WFI variant adds only ` j716c.wfi=probe`; the boot CPU
ceiling remains safe. Delivered binaries were inspected as data, not executed on M1.

Sender: 21 PASS. Image suite: 37 PASS, 8 private-input skips (five reference-tree
cases, firmware output, standalone module and full kernel-source archive).
Both changed shell tools pass syntax checks. The macOS thermal reference regenerates
exactly from its committed measurement rows. Producer VM evidence is reviewed,
not rerun here. The pinned upstream [idle source](https://github.com/cameroncooper/linux/blob/a59e709c737777495c84541c6afb6c862bb79227/arch/arm64/kernel/idle.c)
contains the experimental exact-board opt-in, register-preservation path and report
messages. That inspection does not establish native WFI correctness.

The thermal manager defaults to the safe ceiling, steps down at 106 C, requests
the safe ceiling at 110 C, and has service exit cleanup. Qualification stops load
at 112 C. Sensor loss limits the request. Fans are read, never controlled. The
macOS reference contextualizes readings; it does not qualify Linux fan behavior
or establish physical safety. The daemon suppresses sysfs write errors without
independent readback, so actual cluster ceilings must be checked before full load.
The qualification has no per-load wall timeout; remote execution needs an outer
runtime guard. Neither concern blocks this safe-default desktop observation.

The owner reports USB controller ready and requests the latest main. Scope: one
`desktop-wfi` send and desktop/hardware-row observation. No automatic fallback,
full-range stress or approximately 50-minute combined benchmark session is inferred.
An unresponsive desktop observation ends after two minutes from vector acknowledgement.
Original Lab-selection timing is unverified. Existing consumed receipts stay spent.
Native WFI, fan response, full-range performance and new GPU statistics remain untested.
The adjacent JSON records source pins, artifact checks and limits.
