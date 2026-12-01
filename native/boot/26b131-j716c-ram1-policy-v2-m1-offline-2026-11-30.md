# M1 independent RAM1 Recovery parser v2 review

November 30, 2026. Reviewed main **b0c1d23**, including repair 133d8f2,
saved-default correction 4545631 and authenticated desktop preflight b0c1d23.
**OFFLINE_PASS_NATIVE_HOLD. No actionable offline blocker found.**

M5's follow-up reports the owner-authenticated desktop preflight as Original
Full, Lab Reduced, absent Lab custom reference and Lab CTRR UNKNOWN. Its saved
Startup Disk check initially found Lab selected despite the earlier human
default confirmation. M5 then restored Macintosh HD with local authentication
and independently verified the saved default. These later observations supersede
the earlier human-only default report. They are attributed to M5, not independent
M1 live queries or new security measurements. Actual prior Recovery output
remains unavailable; the false-token parser discrepancy is not a proven diagnosis.

## Independent checks

All **21 methods in four focused suites PASS**: original Recovery 5, v2 Recovery
7, desktop selected-state reader 7 and workspace-only staging 2. No failures,
errors or skips. Six Python compile-only checks and two bash-n checks PASS.
The suites use synthetic policies, mocks or project-local temporary copies;
no authorized Recovery invocation, target command or actual classifier/candidate
runtime was executed on M1.

A separate table tests **90 synthetic cases**: 78 supported Full/Reduced/
Permissive spellings across spaces/tabs and LF/CRLF, plus 12 malformed,
contradictory, duplicate or unknown forms. The desktop and v2 mode parsers agree
on all cases. Full `(smb0): false` is accepted; Full with enabled SMB values and
Reduced/Permissive rows do not establish Full. Pairing, Recovery environment
and absent-reference refusal fixtures also pass in the focused suite.

Six helper bodies remain byte-identical: stop, plist, mount_info, mount_matches,
role_matches and digest_image. Named targets, candidate path, exact length/hash
and the single Mach-O Apple writer command are unchanged. The main path still
requires Original Full, Lab Reduced, paired Lab Recovery and absent prior custom
reference, then ownership/length/hash stability and final target checks. The
repair separates policy-format refusal from recognized mode mismatch.

The new review script refuses default invocation before main; a later approved
launcher must explicitly supply `--enroll-approved` after the new handoff is
reviewed. The unchanged original is 7,892 bytes/SHA-256
`d9304131e8271b7f38cd28667dbeb96201aec518e9172abaf6a5d10e32bd0b17`.
V2 is exactly 8,676 bytes/SHA-256
`c711c8ae802cd9f79b09ea328889f954cf770ce1256981458dd6e56f01819a67`.
Both match the declared pins. Nine reviewed files are hash-recorded in JSON.

The new desktop Reduced phase requires Original Full, Lab Reduced and no
custom reference. It intentionally does not require a known CTRR state and
therefore establishes preflight only. The existing RAM1 phase still requires
Original Full, Lab Permissive, CTRR Enabled, a present reference and the exact
decoded selected payload. Current Lab CTRR UNKNOWN cannot be treated as a passed
RAM1 phase or boot cue.

## Limits and next step

Reuse the earlier RAM1 source/artifact review within its recorded limits. No
private 153 MB candidate, actual selected object, live Recovery format, pairing,
installer acceptance or firmware entry was newly verified by this M1 review.
The M5 desktop result does not explain which native Recovery row caused the
previous refusal. No production script was repaired further or run here.

The prior page remains closed: no server or recording started, no restart,
USB/proxy, policy/default/volume action or live target query. Native enrollment,
RAM1/Aura/Linux/PID 1/CPU/RAM/liveness and performance remain **NOT RUN**.
M5 may prepare a separate reviewed handoff. A later launcher must pin the exact
v2 bytes, use the observed Recovery SHA-256 capability, pass the explicit flag,
retain selected-payload readback before any Linux cue, and preserve the stock
Lab/manual Macintosh HD return plan. This review gives no automatic restart or
Recovery continuation and does not re-arm the closed session.

Preservation PASS: 523 earlier files, 17 closed stock/inline files, 36 retained
RAM1 review files and 56 closed Recovery-session files verify against their retained inventory.
The closure inventory and publication receipt are separately retained and newly pinned. No consumed receipt reset,
private policy output, media, identifier or local network address is published.
