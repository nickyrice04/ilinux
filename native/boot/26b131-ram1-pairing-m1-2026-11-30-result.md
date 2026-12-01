# RAM1 read-only Recovery pairing observation

November 30, 2026. Handoff 83d1526; observer 17e0296; based on main 4dc8826.
**READ_ONLY_OBSERVATION_COMPLETE_RETURN_CONFIRMED. Enrollment and Linux NOT RUN.**

The human photo shows all classified output and the returned shell prompt.
The exact source and transport were reviewed before this one observation:
four focused methods, bash-n, two Python compile-only checks and immutable
HTTPS byte equality PASS. The observer is 12,159 bytes/SHA-256
`344c93349bbeeb07d3bf5507eaf130a053c4add2c409b96a7893a3229d8fb3e3`.
It contains no enrollment, policy, default-disk or boot writer. Only finite
classifications/counts are emitted; no raw policy or identifier was received.

## Observed classified fields

| Field | ORIGINAL | LAB |
|---|---|---|
| mode | Full | Reduced |
| os | ONE_TRUE_RECOVERY | ONE_TRUE_RECOVERY |
| current | UNSEEN | UNSEEN |
| pairing | UNPAIRED | PAIRED |
| integrity | VALID | VALID |
| coih | ABSENT | ABSENT |
| legacy_env_rows | 0 | 0 |

The Lab additionally reports:

- `v2_guard=REFUSED`
- `v2_environment_ok=NO`
- `v2_pair_ok=YES`
- `v2_reference_ok=YES`

The completion line is `RAM1 observation complete. staged_image=EXACT writer_run=NO`.
The Lab is uniquely classified paired, its pairing integrity is valid and its
custom reference is absent. Original remains Full in this classified read; the
per-target pairing values are recorded for this Recovery session and are not a
reason to change Original security.

EXACT means the observer passed staged path/ownership/length/digest/stability
and final volume-group binding checks against its fixed 153,190,400-byte
candidate pin `5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578`.
This is native Recovery verification of the **staged file**, not an installed or
policy-selected RAM1 identity, firmware admission or a new private-file hash on M1.

## Interpretation and limits

This session reproduces the legacy environment predicate's false negative:
normalized named environment is ONE_TRUE_RECOVERY, while no exact legacy
prefix row is recognized and its environment predicate is NO. Both legacy
pairing and reference predicates independently say YES. The combined v2 refusal
therefore comes from its environment text matching in this observation.

The raw label/spacing was intentionally not printed. M5's isolated formatter
research supports a padded-label explanation, but its exact native spacing was
not recovered by M1. The current result does not retrospectively prove pairing
or the exact output in an earlier visit. Keep those historical limits intact.
M5 should review a strict named-field/whitespace parser repair with duplicate
and contradictory-row refusal, preserving the environment, pairing, absent-
reference, mode, target and candidate requirements. Do not bypass the guard.

No result authorizes enrollment or Linux startup. There was no Apple writer
prompt or command in this observer. No extra command, repeated observation or
new security setting was instructed after the result. Lab security restoration,
selected RAM1 readback, firmware/Aura/Linux entry, PID 1, CPU/RAM/liveness and
performance remain **NOT RUN** in this visit. The matched build stays unchanged.

## Return and preservation

Human confirms Macintosh HD desktop was reached after choosing Macintosh HD
in **Recovery Startup Disk and clicking Restart**. Independent saved-default
verification remains pending M5 and is separate from that human return report.
M1 stopped the owned local copy server; process absence and listener closure
verified. M1 did not start recording; the human was instructed to keep recording
off. No M1 restart or live target query occurred.

The private observation session is closed with a retained hash inventory.
523 earlier/17 closed stock-inline/36 RAM1 review files, the v2 baseline's
56 closed v1/2 metadata/13 parser-review files, and 21 closed v2/2 metadata
files all match their existing pins. No consumed receipt was reset or reused.
Only the classified result and original interpretation are published; no photo,
raw policy, private candidate, proprietary bytes or local address enters Git.
M5 next: offline parser fix/review and read-only saved-default verification,
with no automatic restart, enrollment or further experiment.
