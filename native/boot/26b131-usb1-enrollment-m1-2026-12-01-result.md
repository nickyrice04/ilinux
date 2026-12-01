# USB1 enrollment and Macintosh HD return — 2026-12-01

**Human-reported:** after the initial “done” report, the owner explicitly
confirmed the final **USB1 Apple writer finished** marker, Macintosh HD desktop
and Macintosh HD selected as the default. The reviewed writer prints that marker
only when Apple's configure command returns success. Exit zero is source-inferred;
no numeric exit, photo or raw output was separately received. The script does
not independently verify the installed payload or final policy after writing.

M5 next runs the exact read-only installed verifier from the repository directory:

```sh
sudo /usr/bin/python3 -I -B build/usb1-stock-lab-v1/verify_selected.py --expect usb1 --helper build/usb1-stock-lab-v1/classifier/usb1-classify
```

Require phase_verified and exact_usb1 true, Original Full, Lab Permissive and Lab
kernel CTRR Enabled. Independently check saved Macintosh HD default as a separate
fact. The retained readback kit still targets the unchanged USB1 image/writer;
v3 changes stock staging and its publisher. Do not repeat enrollment.

The owner requests the next recorded Linux trial once ready. This intent is
recorded; another permission question for the same trial is unnecessary. The
exact installed readback is pending, and M1's physical-session sender setup is
not ready yet. USB1 is a USB-first stage: M1 must provide the second-stage Linux
payload under the reviewed full-readback path and an outer deadline within the
120-second selection budget. The simulated transfer evidence is not a prepared
M1 launch command or a physical USB result. M1 will prepare that side offline
while M5 completes readback; do not give a Lab-selection cue prematurely.

The copy server is stopped with exit zero, owned process absent and listener
closed. 23 ignored session files are frozen; 27 prior checks across
3 groups remain unchanged. Earlier consumed receipts are not reset.
Media, identifiers and binaries remain private. No M1 target query/restart,
physical USB transfer or native USB1/Linux execution occurred. This closes the
enrollment visit, not installed-image or Linux qualification.

See [result JSON](26b131-usb1-enrollment-m1-2026-12-01-result.json) and
[current handoff](../../tools/m1n1-client/26b131-usb1-lab-handoff.md).
