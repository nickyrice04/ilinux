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

## Task 2026-12-11-touchid-round-trip: one Linux start with Touch ID on, no enrolment

**Why.** Stage B of [26b131-touchid-update.md](26b131-touchid-update.md) passed in Linux:
checkpoint 003 shows one rewrite of a pre-existing kind-4 record inside the key-store creation
window, two shared root writes, and nothing refused or failed. But the next macOS start went to
recovery, asked for an admin password, and re-signed the boot policies of macOS and of iLinux Boot
Lab. Afterwards the owner checked macOS: Touch ID, saved passwords, the fingerprint list and
FileVault are all fine.

The Lab's new signature counts as a boot-policy change to the Secure Enclave. The first Touch ID
use after a policy change rewrites one kind-4 record again (aurora-silicon/linux#1190). This
round trip tells whether macOS then asks again. If it does every time, Touch ID isn't fit for
daily use as it is.

**Do (Touch ID activated by itself at this start; the owner does nothing for it):**
1. `sudo ilinux-touchid status`. Expected: turned on yes, driver loaded yes, activation ready;
   touchid ready, restore empty, matching unverified or usable, xart_guard 1, refusals 0,
   failures 0.
2. `sudo ilinux-touchid evidence policy-check`. Quote the verdict line, the "enclave requests"
   line and the "Linux's own xART records" line.
3. The driver's own lines for this start:
   ```bash
   journalctl -k -b --no-pager -o cat | grep -E 'xART guard|policy|sks: |Touch ID|matching unavailable|restore (master|owner|user)'
   ```
   Report them, with record IDs blanked. Look in particular for:
   - "allowed one rewrite of kind-4 record … for a boot policy change" (expected);
   - any "refused to rewrite" (not expected).
4. Write your notes to the EFI partition (guide section 5) with all of the above.
5. Tell the owner the physical steps:
   - shut down (not restart) and start macOS (Macintosh HD);
   - note whether the recovery screen that asks for an admin password comes back. If it does,
     typing the admin password there is fine; it re-signs the boot policies as it did before;
   - then, in macOS, run `stage-from-macos --logs` and tell the macOS agent what macOS did.

**Don't:**
- enrol, verify or delete fingerprints (`fprintd-enroll`, `fprintd-verify`, `fprintd-delete`);
- run `ilinux-touchid on` or `off`;
- run `aurora-xart`, or anything that opens `/dev/sep-pnon`;
- change `xart_guard`.

If step 1 or 2 says STOP, failed, refused or blocked, do nothing more for Touch ID. Write your
notes and tell the owner.
