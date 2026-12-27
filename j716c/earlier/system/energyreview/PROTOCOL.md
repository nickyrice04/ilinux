# Energy of three build policies, protocol `energyreview-1`

Frozen before collection. The earlier trial keeps its result, "energy savings remain unverified". Its 16 builds are not pooled with this one, and [the scorer](score.py) refuses receipts in that format.

## Question

Does B use less reported system energy than A for the same builds over the same time? If so, does the saving come from the job count or from the priority flag?

| Arm | Order | Jobs | Role |
|---|---|---:|---|
| A | stock | 12 | current behavior |
| B | priority flag | 8 | selected candidate |
| S | stock | 8 | "stock8", isolates the job count |

All arms use the same patched binary, Ninja project, timing log, CPUs 0–11 and nice 10. B − A is the primary comparison. B − S and S − A explain it.

## One run

Times are seconds after the common release.

| Time | What happens |
|---|---|
| −9 to 0 | Existing settle gate and guest setup. Extract and configure five separate source trees before `ready`. |
| 0 to 14.0 at most | Five complete builds, back to back, one per tree. No foreground task or wake probe. |
| to 17.3 | The guest hashes the five executables, then sleeps, so every arm exits at the same time. |
| to 20.4 | Keep polling, `work=18, tail=3`. |

The energy window is the first 16 adapter updates after release. It starts at rest, ends at rest and has the same length in every arm.

**Pilot.** Run S once and keep its receipt outside the evidence directory. Check only setup time, exit time, scope memory, `/output` use and the end of the fifth build. If that build ends after 14.0 s, use four builds in every arm and write `4` in all plans. Do not look at the pilot's power.

## Blocks

Six accepted blocks in this order: **ABS, BSA, SAB, SBA, ASB, BAS**. Each arm appears twice in each position and follows each other arm twice. Each half is balanced by position.

- Release every 50 s inside a block (45 to 60 s accepted).
- Leave at least 31 s between the last poll of one attempt and the next release. A 60 s interval does this.
- Six blocks take about 16 minutes. The limit is nine attempts, about 25 minutes with the pilot.
- A refused run refuses its whole block. Repeat that block in full, in the same order.

## Budget

One scope per run with the lab's existing limits: 4 GiB maximum and 3 GiB high memory, no swap, 96 tasks, weight 100, 96 MiB `/output`, 28 s scope lifetime, 18 s work period. Existing stops stay in force, including 68 °C, active fans, loss of AC and memory pressure.

## Refusals

The scorer decides, using only saved readings. Between blocks, run `score.py --gates DIRECTORY`. It prints reasons and no energy figures.

| Check | Limit |
|---|---|
| Work | right arm, tool, manifest and output hash, build count, no scope event |
| Polls | none more than 0.5 s apart, full coverage from −5.5 to 18.5 s |
| Register clock | every update present on one steady one-second clock |
| Supply link | each system reading equals the adapter reading it follows, within 2 mW. Battery flow is zero. |
| Time shift | power lines up with CPU use at a delay of −0.3 to 0.4 s, correlation at least 0.95 |
| Poll log | at least 95% of the guest's build CPU appears between release and the last build |
| Background | at most 0.30 CPU seconds per second outside the guest, over the window |
| Rest level | moves by at most 4 W from before the work to after it |
| Host | AC, charge at least 98%, below 68 °C, one profile, mode and brightness for the whole trial |

## Decision

Each block gives one difference per comparison, so there are six independent values. Two energies are scored. **Raw** is the sum of the 16 updates. **Adjusted** subtracts 3.478 J per background CPU second, a value fixed from older receipts.

- **Lower** needs all three: B is below A in all six raw blocks, the 95% t interval of the raw mean is below zero, and so is the adjusted interval. **Higher** is the mirror image.
- **Equal** means both 90% intervals lie within ±5 J, or 1 J per build. Only B − A can earn this.
- Anything else is **unresolved**.
- B − S and S − A use 97.5% intervals, since there are two of them.

There is no interim look, no added block and no second scoring rule. Fewer than six accepted blocks gives no energy figure at all.

A result of "lower" supports this sentence only: "On this laptop's own meter, B used less system energy than A for the same builds in a 16-second window." It says nothing about wall power, battery life, other projects or foreground work. Build time and memory for S are descriptive.

## Before the first block

1. Pause other agents and workers. Leave the laptop alone with someone nearby.
2. Keep the display in one state. A dim or lock partway through will refuse blocks.
3. Write a session and guest that follow this file. Neither exists yet. The scorer needs one directory per attempt with a name that sorts by time, holding `plan.json` and `0-A.json`, `1-B.json`, `2-S.json` or the matching order.

`plan.json` holds `protocol`, `order`, `builds` and `pins`. The pins must include the SHA-256 of `PROTOCOL.md`, `meter.py` and `score.py`, so none can change afterwards.

Receipts keep the lab's current layout with a single job. Its `result` holds `ok`, `start`, `times`, `slots`, `tool`, `manifest`, `builds`, `exit`, `cpu_start` and `cpu_exit`. Each entry in `builds` holds `begin`, `end`, `cpu` and `target`, the hash of the built executable. The two CPU fields are the guest's own CPU seconds plus its finished children, read at release and just before exit.
