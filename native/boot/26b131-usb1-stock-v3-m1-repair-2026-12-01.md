# USB1 publication helper repair and v3 delivery — 2026-12-01

**Confirmed:** the v2 photo shows dyld rejecting `publish` with
`missing LC_UUID load command`, followed by `Abort trap: 6` and the exclusive
publication stop. The exact delivered helper has zero LC_UUID commands. Its
builder explicitly supplied `-Wl,-no_uuid`. This is a helper-format defect,
separate from the v1 snapshot-query failure and from Linux boot or enrollment.

Apple's published dyld source [rejects a missing UUID when its UUID policy is
enforced](https://github.com/apple-oss-distributions/dyld/blob/main/mach_o/UnsafeHeader.cpp#L3248-L3273).
The local Apple linker manual also documents that `-no_uuid` omits that command
and its default UUID is derived from output content. No Apple source was copied
into the implementation.

## v2 boundary and owner direction

Reaching the helper supports, by the reviewed script's control flow, that both
stock guards, the Lab scratch/copy/digest checks and repeated binding comparison
passed. Unlike v1, v2 reached Lab scratch and file copies. The loader rejection
prevents the helper from entering its C argument guard or directory rename.
The staging success marker was not observed; numeric shell exit was not
separately received. Both cleanup traps are defined, but their final filesystem
state was not independently inspected. No zero-write or completed publication
claim is made. Enrollment and native USB1 remain NOT RUN.

The owner explicitly requested that M1 fix the problem and provide a new ZIP
while the M5 stays at its stock Lab desktop. No additional restart or temporary
default/security change is needed for the new stock-staging command. The v2
attempt is consumed and its old server is stopped; the new delivery is v3.

## Repair and verification

The earlier stock/copy checks never launched the publication helper. That test
gap allowed the missing-UUID executable through the v2 review.

The builder now retains the linker's default UUID, validates exactly one
nonzero, correctly sized UUID command in a bounded ARM64 executable, and launches
the helper with no arguments. Its unchanged original C returns 2 before
`renamex_np`. A target-side no-write probe now checks the same expected result
after the initial stock guard and before any Lab scratch/copy. Other probe
results stop. The exclusive-rename C logic is unchanged.

Five publisher methods PASS: the exact rejected v2 member fails validation,
new-helper argument guards return 2, two fresh same-toolchain builds are
byte-identical, and missing/duplicate/zero/malformed commands refuse. These are
local macOS 26.0.1 results; successful launch/publication on the M5's 26B131 Lab
is still pending. No intentionally invalid binary was executed.

The complete original kit runner now uses the delivered archive's candidate
and workspace-only temporary directories. Sixteen stock cases, the old-device
regression, three publisher-probe cases, three copy-envelope cases, four
Recovery-fixture methods and seven classifier methods PASS. Four bash syntax
checks PASS. Recovery tests use fake policy/writer functions; no real Apple
writer or target query runs. No upstream loader replay or physical USB occurred.

The fresh ZIP is 696424 bytes, SHA-256
`78acddc3797b00218c487a94273325197a4cbe89e7575712d4a0068aaa8ceb2a`.
The Linux first-stage image, enrollment writer and retained Stage 2 are unchanged.
New script, publisher, ZIP and copy-command pins are in the
[v3 receipt](26b131-usb1-stock-v3.json). Binaries remain private, outside Git.

Two exact copy-page HTTP bodies/textarea roundtrips and eight route/method
refusals PASS. A fresh bounded text-only server uses a distinct stock-v3 route;
the old stock route returns 404. The replacement ZIP is revealed for private
owner transfer. The 25 substantive v2 evidence files and closure inventory are
pinned unchanged; earlier Finder-only metadata changes remain separately recorded.
No consumed receipt is reset. The current v3 session stays open for its result.

Next: transfer the intact v3 ZIP into the stock Lab user's Downloads folder,
run the v3 stock line once and report its final message. Stop on a refusal.
Recovery enrollment follows only after successful staging and the owner's
enrollment approval; exact installed readback and Macintosh HD/default return
still precede any separate native observation cue. Native USB1/Linux remain
NOT RUN. Current instructions: [USB1 handoff](../../tools/m1n1-client/26b131-usb1-lab-handoff.md).
