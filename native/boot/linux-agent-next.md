# Next task for the Linux agent

**On hold until the owner chooses one v10 session.** No restart is requested.
The owner may have armed the one-start [Focus trial](https://github.com/nickyrice04/eyelinux/blob/main/native/boot/README.md)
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

For the scheduled measurements, use a separate source checkout. This task
does not need model weights or the Seymour submodule. When `~/eyelinux` does
not exist, use the following command.

```bash
git clone --depth 1 --branch main https://github.com/nickyrice04/eyelinux.git ~/eyelinux
```

For an existing checkout, confirm it is the expected repository on a clean
`main`. If different or locally modified, stop and report it. Never overwrite
an existing directory.

```bash
git -C ~/eyelinux remote get-url origin
git -C ~/eyelinux status --short --branch
```

For an existing verified checkout only, run `git -C ~/eyelinux pull --ff-only`.
Read the [Eyelinux checklist](https://github.com/nickyrice04/eyelinux/blob/main/native/boot/linux-agent-next.md)
from the new tree before any tests.

```bash
cat ~/eyelinux/native/boot/session-brief.md ~/eyelinux/native/boot/linux-agent-next.md
```

That checklist groups the startup observation, hardware survey, Mac comparisons,
GPU schedules, n-gram readers and desktop prerequisites into the same visit.
The Mac measurements ship with the checkout. The owner approved an
[encrypted local transfer](https://github.com/nickyrice04/eyelinux/blob/main/native/boot/research-lab.md)
of selected Mac performance binaries, a Linux analysis CLI and shader inputs.
Show the owner the separate Terminal import step before benchmarking.
Never ask for the passphrase, print private analysis, run the Mac samples or
copy them off this laptop. Follow the checklist's stop conditions. Use only
the approved [notes procedure](26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent)
in iLinux to report results. Do not copy raw logs, private paths, identifiers,
calibration or chats. No other tasks carry over.
