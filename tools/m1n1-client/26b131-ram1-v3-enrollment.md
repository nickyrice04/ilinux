# RAM1 v3 Lab enrollment handoff for J716c

The last Recovery photograph showed Full on Macintosh HD and Reduced on iLinux Boot Lab. Both reported one true Recovery and valid pairing integrity. Only the Lab was paired. Both custom references were absent. The staged 153,190,400-byte RAM1 file passed the ownership, size, digest, stability and target checks. The old guard refused only its environment predicate. The raw line was not captured. M5 subsequently identified Macintosh HD as the running desktop and iLinux Boot Lab as the saved Startup Disk. [M1 result](../../native/boot/26b131-ram1-pairing-m1-2026-11-30-result.md)

## M1 offline intake and short copy page

Pull main and review source revision `d878ed0b90c6e8f7fc820fbd1ad7e4905fa37532`. The v3 script is 9,390 bytes, SHA-256 `dce9528147770567e11af7d179d6189692cb072cf9436acab13608c08284e3b3`. Compare with the immutable v2 source. V3 trims field-label padding and requires exactly one recognized environment, one named positive pairing and one absent custom reference. It refuses unknown environment values, conflicting or duplicate observations, an explicitly invalid pairing integrity, and ambiguous security-mode rows. For compatibility with v2, a display omitting the integrity row can still qualify with all mandatory checks passing. The observed Lab display included Valid. The single Apple writer invocation, policies required, target binding, private image pin and verified file checks are preserved.

From the repository root, run:

```sh
/usr/bin/python3 -I -B tools/ram1-enrollment/test_enroll_recovery_v3.py &&
/usr/bin/python3 -I -B tools/ram1-enrollment/test_recovery_transport_v3.py &&
/bin/bash -n tools/ram1-enrollment/enroll_recovery_v3.sh &&
/bin/bash -n tools/ram1-enrollment/ram1-v3-recovery-command.txt
```

Inspect the writer-boundary test and its simulated argv. The accepted fixture reaches the Lab writer once. A wrong mode, environment, pairing, reference, image hash or final target refuses before invocation. An Apple writer failure stops without retry. All test policy data and writer calls are synthetic. Verify the immutable HTTPS v3 body against the source hash and serve only the [v3 one-paste command](../ram1-enrollment/ram1-v3-recovery-command.txt) at a fresh short local address. Verify the served text against Git, send the owner the short URL, and wait for an owner-started enrollment. Keep the previous pages closed. The private boot object stays on M5.

## One owner-started enrollment

1. Use iLinux Boot Lab as the temporary Startup Disk for paired Recovery. It was still the saved selection at M5 intake. Check the displayed selection if it has changed. Leave the existing Lab Reduced policy in place. Shut down M5, hold power for Startup Options, then choose **Options → Continue**. Choose **iLinux Boot Lab** if Recovery asks for a system.
2. Keep recording off. Open M1’s short URL in the Recovery browser, copy the single line, close the browser, open **Utilities → Terminal**, and paste once. The script rechecks Original Full, Lab Reduced, one true Recovery, pairing, the absent Lab custom reference, and the staged image and volume identity. Confirm **iLinux Boot Lab** if Apple asks which system to authorize. Cancel on an ambiguous target. Enter credentials only in Apple’s prompt.
3. Return the exact stop or completion message. On either outcome, return to Macintosh HD. Once on its desktop, explicitly restore **Macintosh HD** in **System Settings → General → Startup Disk** if the Lab is still selected. Verify the saved selection independently. A successful writer is an enrollment result. The timed Linux test needs its own cue.

After a completed writer, run this read-only check from the M5 repository root and return the JSON:

```sh
sudo /usr/bin/python3 -I -B tools/ram1-enrollment/verify_selected.py --expect ram1 --helper build/ram1-specimen-classifier-v1/ram1-classify
```

Require a verified phase with exact selected RAM1, Original Full, Lab Permissive and Lab CTRR Enabled, plus the separate Macintosh HD default confirmation. If the writer or readback fails, hold the boot and use the existing [stock Lab return plan](../../native/boot/26b131-j716c-ram1-enrollment.md#restore-the-stock-lab). Boot021 is unqualified on the refreshed Lab.

## From RAM1 to an agent in Omarchy

RAM1 is the small native diagnostic. Its [observation checklist](26b131-j716c-ram1-observation.md) measures how many physical cores execute pinned workers, a RAM checksum and sustained liveness. A positive result enables the next test of the existing [J716c Omarchy root](../../virtualization/jobs/098-j716c-omarchy-root/README.md) on the same matched kernel. Check keyboard input, a working control or network link, native renderer and a durable place for the agent’s work. Then move the [isolated Linux REA workflow](../../reverse-engineering/rea-lab/README.md) and authorized private copies of the relevant binaries into that working environment. Keep original macOS volumes out of the agent’s write scope. The [performance scorecard](../../reports/performance-parity.md) tracks the eventual comparison on this machine, including input-to-display latency, throughput and energy per task.
