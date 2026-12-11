# Next task for the Linux agent

The macOS agent writes the Linux agent's next task here and pushes it. The owner can't copy and
paste between macOS and Linux, so this file, and the notes the Linux agent leaves on the EFI
partition, are how the two agents talk. When the owner says "check your next task", pull first:

```bash
git -C ~/ilinux pull --ff-only
```

Then do the task below. Its ID goes into your notes when you start and when you finish. Ask before
each command as usual: show it, and say what it changes.

---

## Task 2026-12-11-touchid-after-macos: the last Touch ID check after macOS

**Where things stand.** Stage C passed (checkpoints 005 to 008 PASS, 6 of 6 matches, the fingerprint
survived the restart), and checkpoint D in macOS was fine. One check is left. On another Mac,
Linux Touch ID stopped working after a macOS start (omacom/linux-aurora#396), so look once here.

**Do, on the owner's go:**
1. `sudo ilinux-touchid status`. Expected: restore restored, touchid ready, refusals 0.
2. `sudo ilinux-touchid evidence after-macos-2`. Quote the verdict and the "enclave requests" line.
3. `fprintd-verify` once, the owner touching the enrolled finger. Quote the result.
4. Write your notes (guide section 5): one line saying whether Touch ID is fit for daily use.

**If Touch ID is not ready, or a checkpoint says STOP:** the guard did its job. Don't retry and don't
lower the guard. Ask the owner, then `sudo ilinux-touchid off`, notes, restart.

**Don't:** `ilinux-touchid on`, `aurora-xart`, `/dev/sep-pnon`, `xart_guard`, or `fprintd-delete`.
