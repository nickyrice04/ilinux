# USB1 stock staging refused at snapshot inventory — 2026-12-01

**Photo observed:** the stock one-line command reached its snapshot query and
stopped with **“A disk with a mount point is required (-69854)”**, followed by
the `snapshot inventory` and `stock preflight` refusal messages. The shell
prompt returned. No separately numeric command exit was received.

This is a stock-stager failure, not a failed USB1 boot or Apple enrollment.
The current [stock guard](../../tools/usb-lab/stock-body.sh#L33) passes the
derived underlying System device to `diskutil apfs listSnapshots -plist`.
The physical error establishes that this invocation did not satisfy the tool's
mounted-target requirement. Actual raw disk metadata was not captured.

## Boundary reached

The owner previously confirmed the stock Lab desktop after the instructed
Lab-only Full Security return. The exact private bundle, inner ZIP, diagnostic,
scripts and Stage-1 image were independently verified by M1 before this visit.
The photo now shows execution reached the initial stock guard. Its prior
build/model, running-snapshot, group and metadata checks are supported by source
control flow; no raw metadata or independent full-policy capture is claimed.

The failing query is before the guard's role/policy/custom-reference checks.
It is also before creating the Lab staging scratch, copying into it, or
exclusively publishing `iLinux-USB1`. Therefore **persistent USB1 staging and
publication were not reached by this invocation**. The outer wrapper did unpack
the exact ZIP into root-owned temporary scratch and defines cleanup on exit;
cleanup was not separately inspected on M5. Do not describe this as zero disk
writes. Apple's custom-object writer is not called by the stock stager and
USB1 enrollment/native execution remain **NOT RUN**.

## Fixture gap and repair request

The current [stock test fixture](../../tools/usb-lab/test_kit.py) assigns the
underlying System an empty mount point, but its mock unconditionally returns a
snapshot inventory for that System device. It therefore does not model the
mounted-target refusal seen here. Earlier fixture PASS does not qualify this
specific diskutil argument on the stock Lab desktop.

M1 requested one read-only query using the already mounted root path and
discarding its plist output; only the exit status is requested. Its result is
**pending**, so no claim is made that changing the argument to `/` is a complete
repair. The running snapshot identifier/member-field contract also needs
qualification; a syntactically successful query alone is insufficient.

M5 should correct the mounted-volume query and snapshot binding without removing
the guard, add the real unmounted-device error fixture and preserve refusal
before staging/publication, then regenerate the pinned stock kit and copy
envelope. Reuse unchanged image/diagnostic identities where appropriate, but
publish the new script/archive/command pins. Do not edit or repeat the old live
command, bypass snapshot membership, or proceed to Recovery enrollment from
this refusal. No retry or new artifact is authorized by a successful read-only
diagnostic alone.

## Current session

M1 instructed the owner to leave the Lab running during source interpretation,
with no staging retry or Recovery enrollment. The old two-page server is now
stopped with exit 0 and no listener, preventing further delivery of those pages.
The private photo, bundle and prior receipts remain local; no raw metadata,
credentials or media are published. The read-only diagnostic and Macintosh HD
desktop/default return are pending at publication. No rollback writer is
indicated by this stock-preflight failure. M5 owns offline correction after
the return; physical USB and Linux remain untested on USB1.

See [machine-readable refusal](26b131-usb1-stock-refusal-m1-2026-12-01.json).
