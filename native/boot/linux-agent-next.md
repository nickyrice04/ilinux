# Next task for the Linux agent

**Focus 2, trackpad, idle sound and M5 Max performance.** The first visit is complete.
Wait for the owner to choose a v10 session. No restart is requested.
The owner may have armed the revised [Focus trial](https://github.com/nickyrice04/eyelinux/blob/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71/native/boot/README.md)
on the same v10 kernel. Either start works. Record what appeared, keep the
default untouched and never promote or repeat the trial.
The hardware project remains in `~/ilinux`. The optimization and desktop work
now lives in [Eyelinux](https://github.com/nickyrice04/eyelinux). Do not resume the
earlier Touch ID task or change the Secure Enclave, speakers, boot, sleep, firmware,
packages or power policy.

When the owner asks to check the next task, keep the current agent session and
follow [the agent guide](26b131-linux-agent.md), including showing each command
before running it. Update iLinux first.

```bash
git -C ~/ilinux pull --ff-only
```

For the temporary comparisons, use a separate source checkout. This task
does not need model weights or the Seymour submodule. When `~/eyelinux` does
not exist, use the following command.

```bash
git clone --depth 1 --branch main https://github.com/nickyrice04/eyelinux.git ~/eyelinux
```

For an existing checkout, confirm the expected repository and branch.
Never overwrite local work, including edits made during the first run.

```bash
git -C ~/eyelinux remote get-url origin | grep -Eq '^(https://github\.com/|git@github\.com:)nickyrice04/eyelinux(\.git)?$' &&
git -C ~/eyelinux status --short --branch
```

For an existing clean `main` checkout only, run `git -C ~/eyelinux pull --ff-only`.
If that tree has local work or diverged, preserve it. With owner approval,
use a fresh source-only clone in a new directory for the checks instead.
Use that path in place of `~/eyelinux` throughout. No private files need to move.

```bash
test ! -e ~/eyelinux-focus2 && git clone --depth 1 --branch main https://github.com/nickyrice04/eyelinux.git ~/eyelinux-focus2
```

The verified Eyelinux revision is `c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71`.
Check the origin and revision locally before tests. If the origin check
fails, preserve the existing checkout and use the separate clone above.
Review any later changes against the [tested checklist](https://github.com/nickyrice04/eyelinux/blob/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71/native/boot/linux-agent-next.md)
and [Mac evidence](https://github.com/nickyrice04/eyelinux/blob/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71/benchmarks/results/macos-2026-12-12-match/README.md).
Use the chosen checkout path for every command, including examples below.

```bash
git -C ~/eyelinux rev-parse HEAD
cat ~/eyelinux/native/boot/session-brief.md ~/eyelinux/native/boot/linux-agent-next.md
```

Ask what the owner saw during startup, check the Focus markers, then
offer the temporary trackpad and listening checks. Verify restoration before
moving on. The owner enters any tuning code in a separate local Terminal.
Leave the previous experiments, encrypted transfer and baseline measurements
intact. No repeat lab import or microphone recording.

## Continue with the new Mac evidence

When the owner asks for persistent performance work, use the current healthy
desktop session on AC. Read the new checklist and these files from the same
Eyelinux checkout. A separate Linux start is unnecessary. Confirm the revision
and review any changes since the tested handoff before running code.

```bash
cd ~/eyelinux && git rev-parse HEAD && cat benchmarks/results/macos-2026-12-12-match/README.md benchmarks/results/macos-2026-12-13-battery/README.md benchmarks/match/EXPERIMENTS.md benchmarks/match/README.md
```

Start with the native health check and offline tests. Then run the pilot in
the checklist, reviewing each command with the owner. Do not rerun the old
batch. Use small, approved groups with new output names, stock policy, cooling
and the usual thermal service. Stop the affected tests if a guard fails. Skip
unavailable hardware paths and dependencies. No installation, sudo, policy
changes, second boot or firmware work is needed for the benchmark groups.

Compare queue waits and expert operations. Verify generated prefix reuse,
including four requests and cancellation in the new `forks` group. Then
qualify the longer CPU, GPU and combined series. Use a single reversible
user-space change at a time and keep measured failures. Compare both orders,
timing tails, whole-system energy, temperatures, output and cancellation.
Keep candidate changes separate from existing local work. Do not touch the
current desktop configuration, services or defaults. Follow the owner's time
limit, record partial results and leave a clear next experiment.

For desktop performance, compare timer scheduling with compositor feedback
in a separate test client. Measure actual presentation where available.
Review the [90-minute Mac battery study](https://github.com/nickyrice04/eyelinux/blob/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71/benchmarks/results/macos-2026-12-13-battery/README.md).
After the AC pilot, finish any optional visual preparation and qualify
the mixed CPU/GPU test on AC. Then let the machine cool. With the owner
handling the charger, offer the [one-minute battery comparisons](https://github.com/nickyrice04/eyelinux/blob/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71/benchmarks/match/battery/README.md).
Start with quiet, build, build, quiet in separate periods. Compare the
verified repeats with the matching Mac windows. Record elapsed time, joules,
delivered work and deadline misses. If the desktop differs, compare the same
client visible and covered before interpreting a power difference.

Keep the dimmer and lock intact. Skip unavailable paths, including trained
inference without an equivalent native engine. Stop on a power transition,
display interruption or failed guard. Confirm the original power source
afterward. Keep the other benchmark groups on AC.

## Hand back

Never request credentials, print private analysis or export private files.
Follow the checklist's stop conditions. Use only
the approved [notes procedure](26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent)
in iLinux to report results. Do not copy raw logs, private paths, identifiers,
calibration or chats. Include tested revisions, successes, rejections and
restoration status. No other tasks carry over.
