# Next task for the Linux agent

**Focus 2, trackpad and idle sound.** The first performance visit is complete.
Wait for the owner to choose a v10 session. No restart is requested.
The owner may have armed the revised [Focus trial](https://github.com/nickyrice04/eyelinux/blob/main/native/boot/README.md)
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
git -C ~/eyelinux remote get-url origin
git -C ~/eyelinux status --short --branch
```

For an existing clean `main` checkout only, run `git -C ~/eyelinux pull --ff-only`.
If that tree has local work or diverged, preserve it. With owner approval,
use a fresh source-only clone in a new directory for the checks instead.
Use that path in place of `~/eyelinux` throughout. No private files need to move.

```bash
test ! -e ~/eyelinux-focus2 && git clone --depth 1 --branch main https://github.com/nickyrice04/eyelinux.git ~/eyelinux-focus2
```

Read the [Eyelinux checklist](https://github.com/nickyrice04/eyelinux/blob/main/native/boot/linux-agent-next.md)
from the new tree before any tests.

```bash
cat ~/eyelinux/native/boot/session-brief.md ~/eyelinux/native/boot/linux-agent-next.md
```

Ask what the owner saw during startup, check the Focus markers, then
offer the temporary trackpad and listening checks. Verify restoration before
moving on. The owner enters any tuning code in a separate local Terminal.
No repeat lab import, microphone recording or performance run. Leave the
previous experiments, encrypted transfer and baseline measurements intact.
Never request credentials, print private analysis or export private files.
Follow the checklist's stop conditions. Use only
the approved [notes procedure](26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent)
in iLinux to report results. Do not copy raw logs, private paths, identifiers,
calibration or chats. No other tasks carry over.
