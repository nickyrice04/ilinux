# Touch ID: can 58 still use its state after kernel 100 wrote to it?

**As far as the source shows, yes. It has not been tried on this Mac.** Repeat the comparison with `tests/touchid-source.sh` ([result](tests/results/touchid-source.txt)). It reads source code and driver settings, never the state files.

| Question | Answer from the source of 58 and 100 |
|---|---|
| Same file format? | Yes. In the main store (`store.rs`) every constant and the function that reads and checks the file are the same. 100 adds only a reload after a failed write. The check program and its document are identical |
| The key records on the drive, shared with macOS | Same layout (`xart_store.rs`). 100 deletes more carefully and retries after an error |
| New files | `apple-sep-catacomb-bag-NUMBER.bin` and `aurora-sep-touchid-lockout.bin`. 58 does not know them and leaves them alone. `aurora-sep-refkey-v2.bin` appears only with a setting that we do not use |
| Records that Linux did not make | Same rule in both: with `xart_guard=1` the driver refuses to change or delete them. That setting is in `/etc/modprobe.d/ilinux-touchid.conf` and holds for 100 too ([modules.txt](tests/results/modules.txt)). Today 11 such records exist, all protected, and nothing has been refused |
| Is the driver blocked in the one-time start? | No. The plan `guarded-sep` leaves out the four words that blocked it on December 21, because deep sleep needs this driver. All other protections stay |
| New at shutdown | 100 asks the chip to write out what is pending, with a time limit. It does this at restart and power-off, not at sleep |

**Not proven:** 100 writes, then 58 reads, on real hardware. Also not known: does the finger still work after a deep sleep on this model?

**The rule for every path back:** the security chip counts forward. An older copy of `/var/lib/aurora-sep-*.bin`, `/var/lib/apple-sep-catacomb-*.bin` or `/var/lib/fprint` must **never** be put back. So:

- We make **no copies** of these files. The runbook for 79 did, "as evidence". That step is gone. `sudo ilinux-touchid evidence NAME` before and after is enough.
- Do not go back with a snapshot of `/` or with `eyelinux-update back` after this visit. The way back is a restart, which changes none of these files.
- If the finger fails on 58: use the password, compare the two evidence records, then set the finger up again.
