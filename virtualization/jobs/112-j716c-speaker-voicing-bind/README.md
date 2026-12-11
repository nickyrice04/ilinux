# Job 112: ilinux-speaker-voicing on speakerguardd's real generator

Checks the mechanism of `tools/usb1-omarchy/speaker/voicing/ilinux-speaker-voicing` as far as a VM
can. It runs in the network-isolated ARM64 build VM, as root in a chroot of the kit v9 root, so the
bind mounts are real.

```bash
python3 -I -B virtualization/jobs/112-j716c-speaker-voicing-bind/run-host.py j716c-voicing-bind-vm-<n>
```

## Inputs

| Share or file | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst` (pinned by its recorded digest) |
| `job/ilinux-speaker-voicing`, `make_voicing_profile.py` | the tool and the profile tool, copied at launch |
| `job/voicing_bind_check.py` | the check |
| `job/wiring.json` | the wiring record of speaker preflight run v6: this Mac's lane map (private; stays under `build/`) |

## What it checks

The Mac's armed graph and self-check records are not here, so `apply` itself does not run. Its
pieces do, on the real files:

1. **The vendor's generator.** `gen.py` is the pinned one (`2cc55800…`). It makes this Mac's
   speaker graph from the wiring record, with a voicing stage, as job 106 does.
2. **The wrapped generator,** bound read-only over `gen.py` with real mounts:
   - a write to it is refused;
   - the same call gives exactly `make_voicing_profile.profile(vendor, "A")`;
   - the protect stage is the vendor's, apart from the profile's comment lines;
   - the WirePlumber file is unchanged;
   - a graph with no voicing stage fails the generator (fails closed).
3. **The unbind** (`tool.unbind`) brings the vendor's output back. `status` runs.

Run 1, December 11, 2026: 14 of 14 passed. Speakerguardd's own `selfcheck generate` and
`provision activate` run only on the Mac, in the sitting.
