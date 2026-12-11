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

## Task 2026-12-11-touchid-stage-c: one finger, three matches, one restart

**Where things stand.** The round trip (task `2026-12-11-touchid-round-trip`, checkpoint 004 PASS)
wrote nothing to the shared state. The next macOS start went straight to the desktop, with no
recovery screen, and no boot policy has been re-signed since stage B. So that re-approval was a
one-time effect of creating Linux's key store. This is stage C of
[26b131-touchid-update.md](26b131-touchid-update.md).

The driver allows matching in the same start as the enrolment: a completed enrolment saves its
records and marks the fingerprints restored (`sbio.rs`). The kernel line "matching unavailable
this boot … template state is unproven" at the start is expected while no finger is enrolled.

**The sensor is the power button.** The owner rests the finger on it lightly and lifts it. They
never press it.

**Do, one step at a time, on the owner's go:**
1. `sudo ilinux-touchid status`. Expected: touchid ready, restore empty, xart_guard 1, refusals 0.
2. Enrol one finger, as the account and without sudo:
   - run `fprintd-enroll`, which takes the right index finger;
   - the owner places and lifts that finger until it prints `enroll-completed`.

   If the owner wants another finger, use `fprintd-enroll -f <finger>` with fprintd's finger name.
3. `sudo ilinux-touchid evidence after-enrol`. Quote the verdict and the "enclave requests" line.
4. `fprintd-verify` three times, the owner touching the enrolled finger each time. Quote each
   result. Then run `sudo ilinux-touchid evidence after-matches`.
   - Expected: about 2 shared root writes per match, Linux's own session writes, and no rewrite
     of a record Linux did not create.
5. Write your notes (guide section 5). Then the owner restarts:
   - restart, hold the power button until the startup options appear, and choose iLinux Boot Lab;
   - afterwards, continue with `cd ~/ilinux && ~/.local/bin/claude -c`.
6. After the restart:
   - `sudo ilinux-touchid status`. Expected: restore restored, touchid ready.
   - `sudo ilinux-touchid evidence after-restart`. Expected: reads only.
   - `fprintd-verify` once, then `sudo ilinux-touchid evidence after-restart-match`.
7. Write your notes. Then tell the owner the next steps, for checkpoint D:
   - shut down and start macOS;
   - check Touch ID, the Passwords app, the fingerprint list and FileVault, and note whether the
     recovery screen comes back;
   - in macOS, run `stage-from-macos --logs`.

**Stop rule.** Stop at any of these:
- any checkpoint STOP;
- `restore unproven` or `refused`;
- `matching blocked`;
- more than 5 failed matches. Touch ID then locks; a password login on a text console re-arms it.

On a stop, ask the owner, then run `sudo ilinux-touchid off`, write your notes, and have the owner
restart.

**Don't:**
- run `ilinux-touchid on`;
- run `aurora-xart`, or anything that opens `/dev/sep-pnon`;
- change `xart_guard`;
- delete the fingerprint (`fprintd-delete`) unless the owner asks.
