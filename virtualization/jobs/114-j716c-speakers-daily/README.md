# Job 114: ilinux-speakers on the kit root's own unit files

Checks `tools/usb1-omarchy/speaker/ilinux-speakers` with the real `systemctl --root=/`, offline:
no systemd runs in the chroot. It runs in the network-isolated ARM64 build VM, as root in a chroot of
the kit v9 root.

```bash
python3 -I -B virtualization/jobs/114-j716c-speakers-daily/run-host.py j716c-speakers-vm-<n>
```

1. **Before:** every speaker unit is masked, as the kit installed it, and speakerguardd ships its
   boot links in `/usr/lib`.
2. **`enable`:**
   - it refuses without a staged log showing the full ladder;
   - with one (a stand-in) and provisioning's two files, no unit is masked and the five boot units
     are enabled;
   - the volume-key resolver is in `/usr/local/bin`, and the vendor's links are untouched;
   - there is a record, and `status` runs.
3. **`disable`:** the resolver is gone and every unit is masked again.

Runs:
- Run 1: found that `systemctl is-enabled` counts only `/etc`'s links, not the vendor's `/usr/lib`
  ones. `enable` now enables the five boot units explicitly.
- Run 3, December 11, 2026: 11 of 11.
