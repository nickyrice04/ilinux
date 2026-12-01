# RAM1 desktop checks and isolated staging

These tools serve the [RAM1 enrollment and stock return proposal](../../native/boot/26b131-j716c-ram1-enrollment.md).
All live checks run on Macintosh HD. They compare only the named internal Lab
and original groups, use the audited Lab Preboot path from policy metadata,
and output bounded status without identifiers. The raw policy and selected
path stay in memory.

The read-only `stock` phase requires Full Security for both systems and
an absent Lab custom reference. The `ram1` phase also checks the exact
decoded Mach-O selected by the Lab, Lab Permissive and Lab Kernel CTRR
Enabled. It rechecks policy and target binding after reading. The
classifier is run as the invoking account with a read-only file descriptor.
Its digest pin is for the retained M5 helper. Building the helper in a new
environment requires a separate binary identity review. Neither phase
observes firmware entry or the current default disk.

The staging command has a fixed input and a fresh fixed directory on the
existing Lab Data volume. It requires the stock check first, verifies exact
bytes before and after the exclusive copy, and revalidates the volume binding.
Its write scope is one file. To run the owner-approved copy, the stager needs
local administrator authentication. Its default action displays help.

## Offline checks

```sh
python3 -I -B tools/ram1-enrollment/test_verify_selected.py
python3 -I -B tools/ram1-enrollment/test_stage_candidate.py
python3 -I -B tools/ram1-enrollment/test_classifier.py \
  --classifier build/ram1-specimen-classifier-v1/ram1-classify \
  --candidate build/j716c-inline-candidate-v4/job/out/aura-J716C-26B131-RAM1.PRIVATE.macho
```

The published source includes no private file or live policy snapshot. On M5,
the classifier matched the actual uncompressed RAM1 and exact first-party
compression fixtures in IM4P and IMG4. A different Mach-O of identical length
did not match. Seven classifier cases passed normally and with ASan/UBSan.
Five desktop guard tests and two temporary-directory staging tests passed.
`kmutil inspect` confirmed expected boot properties on the exact file.

The synthetic compression fixtures establish supported decoding and exact
payload matching. Post-enrollment format, Apple authentication, stock
eligibility, firmware entry and Linux hardware behavior remain live checks.
