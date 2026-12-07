# Job 107: the sitting check against a real kernel's /sys

Smoke-runs `tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check` (the tool of
[M1's runbook](../../../native/boot/26b131-next-sitting-m1-runbook.md)) in the network-isolated ARM64
build VM. It runs inside the kit v9 root, on that root's own Python 3.14 and tools, with the VM's
`/proc`, `/sys` and `/dev`.

```bash
python3 -I -B virtualization/jobs/107-j716c-sitting-check/run-host.py j716c-sitting-vm-<n>
```

## Inputs

| Share or file | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst`, pinned by its recorded digest |
| `job/ilinux-sitting-check` | the tool, copied at launch |

## What it checks

The VM has no Apple hardware, so the checks themselves fail. Exit 0 means that all of the following
held:

- **Every subcommand runs to its end** with the exit status its result calls for, and no traceback:
  - `baseline`: 2;
  - `v92 hdmi`, `v92 sd`, `v92 all`: 3, revert, because there is no display driver or USB;
  - `watch` for 6 s: 0;
  - `camera`: 2, no video device;
  - `mic`: 2, no sound server;
  - a refused label: 2.
- **It writes only its reports.**
  - The saved folders hold exactly the expected files.
  - The root outside `/tmp` gains nothing newer than the tool's copy. The one exception is an
    empty `mic` recording in the account's home.
  - Run 1 caught `runuser` writing `/var/lib/lastlog/lastlog2.db` on every account command, which
    is PAM's login record. The tool now drops to the account with setgid and setuid, with no PAM
    session.

Outputs go to `build/j716c-sitting-vm-<n>/job/out/`: `summary.txt`, each subcommand's output, and
the saved reports.
