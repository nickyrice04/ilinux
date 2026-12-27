# First trial start, December 25, 2026, 00:30 (written inside the trial, 00:35)

Do not run `trial.sh home`, `arm` or `clean` before reading this and saving it into today's home: they delete `@home-next`, where it was written. A second copy is in `@next/var/lib/eyelinux-trial-notes.md`.

The switch worked on the real Mac: `/` is `@next`, `/home` is `@home-next`, systemd 263, one soft reboot, desktop reached, automatic return not needed.

**Safe:** Touch ID driver not loaded, no store files in the copy, startup partition not mounted or offered, `@` and `@home` not mounted.

| Checked by Claude on the real hardware | Result |
|---|---|
| Screen | 3456x2234 at 120 Hz, scale 2, `srgb` pinned |
| Bar, camera strip | bar 1728x32, strip layer present |
| Settings errors, failed services, crashes | none |
| `check-all.sh` | all ok, also camera, trackpad and encoder drivers. Only "text from the screen" wants `neural/copy-text` applied again (it reads correctly) |
| Crash guard, dimming, keyboard light, copy keeper, build yielding | running |
| Sound | protection ready, granted while Chromium played; PCM running. PipeWire waited 4.4 s for a silent speaker self-test that runs only after a kernel or tuning change |
| Processor | peak 4.608 GHz, controller healthy |
| Wi-Fi, Bluetooth, firewall | connected, on, active |

Not a fault: `wpctl status` lists only a "hold (no device)" sink; the real output is under Filters (`sgv2.voicing.j716`).

**Owner still to judge:** full-screen video, trackpad and palm, sound quality, brightness keys, Blender, lid, general feel.

Next, only with the owner's yes: the switch-over (see `../README.md`).
