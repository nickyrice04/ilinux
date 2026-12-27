# Moving from build 58 to signed build 79

The first [supervised visit](../trial79/RESUME.md) confirmed a real 79 boot, a readable internal panel, matched device counts, consumption of the one-shot request and a clean return to 58. Build 58 is still the default. Only that first visit was authorized. A second visit needs a new decision from the owner at the keyboard.

**December 22 compatibility finding.** The 79 service log records a 20 s wait for the old built-in mic card. Two enumerated sound cards hid the loss of the processed microphone. Before counting a new visit as successful for audio, [match the card lookup](../system/micpath/README.md) on 58 and 79, verify that the speaker protection checks still pass on 58, and take a fresh baseline. Keep speaker safety and microphone usability separate. The port review also found that a plain video adapter and a partially failed dock can look alike. Use MagSafe only for a matched baseline unless testing a specific peripheral. The frozen probes have not changed.

The next visit would answer two questions. Do the installed drivers and safety services still agree with the hardware after a settled boot? Can both Vulkan drivers render the same nine small scenes and can the private driver execute one small packed calculation correctly? It cannot establish full laptop readiness. In particular no part of this check enables sleep, the adaptive 79 CPU requester, Touch ID, video firmware or the local inference clients on 79.

**Current hold after the [desktop incident](../resilience/README.md).** Keep the machine on 58. No new model, graphics, media, storage or sleep experiment is scheduled. The first boot and archived graphics runs are historical. A subsequent trial needs a fresh 58 reference with the same probes and launcher. Finish resource containment and validate it on 58 before admitting any active run.

The [resource limits and evidence checks](graphics/limits/AUDIT.md) are integrated. Only offline simulations have exercised the new graphics limits. The 16:06 read-only check of build 58 passed all six sections, with 27 I/O checks and both sound cards present. It was verified from its saved data. Its `stock_clocks` inference hold remains in place. It cannot act as a fresh hardware reference.

The [signal review](graphics/limits/isolation-review/README.md) found two false passes. Each shutdown check now has to identify its own new process and active scope before signalling it. The [diagnostic](graphics/limits/contain_check.py) stops on a failure and preserves earlier results. At the next supervised containment check on 58, require `full_pass: true` covering all eleven scenarios. A subset can return exit 0 and still leave the complete check open. No real limits have been exercised yet.

An optional [return checker](return_proof/README.md) compares the saved raw ESP and status reports. A zero exit status from the raw check alone can still mean a trial is armed. For the next attended visit, retain the capture challenge separately and take the raw and status reports before the return observation. A separate series check can then associate a spent marker with that particular trial and return. The December 21 capture predates these records.

## Before any visit

Keep the lid open, internal display enabled and AC attached. Save work, disconnect docks and external displays and remove SD cards. Close DSH and demanding apps. Keep the normal watchdog, cooling, CPU and speaker services untouched. Use the signed 79 guarded plan ending in `c82817b6f0e1-guarded.json` and its existing recovery record only. **Nothing below stages, arms, disarms, promotes, reboots or changes the default kernel.**

Build 79 has a watchdog which can reset a healthy desktop after roughly 15 minutes. Budget by time since the kernel started, including sign-in. Restart normally well ahead of this limit. A responding desktop takes priority over collecting another sample. On a dark or unresponsive start use the [first trial recovery procedure](../trial79/RESUME.md). No normal work or system updates during the trial. The CPU requester and SEP masks on 79 are deliberate. Use a password.

## One reference on build 58

These are foreground commands run as the desktop owner from the project root. Use the original environment. Driver overrides are a reason to stop. No install or background task is required.

```sh
cd ~/Projects/eyelinux
B=summit/bridge79
python3 -IB "$B/paired.py" plan
python3 -IB "$B/check.py" --save
```

Keep the full `58-…` observation key as `BASE`. If the report is clear, take a hardware reference within 120 seconds, inside a quiet GPU slot. Pick a local end time at least 130 and at most 900 seconds away on the same date. In an exclusive three-minute slot the following gives the controller 130 seconds of work. It finishes as soon as it has the result.

```sh
python3 -IB "$B/check.py" --check "$BASE"
python3 -IB "$B/paired.py" exercise --observation "$BASE" --until "$(date -d '+180 seconds' +%T)"
```

Keep `receipt_sha256` from the **last** JSON line as `PACKED`. The hardware check needs the most recent passing paired S2 receipts for this exact stack. Each packed attempt consumes one S2 run. A failed attempt is retained for diagnosis. Do not use an older success to override it. A software change invalidates the corresponding comparison. Make the final reference after the last verified launcher, DSH or probe change.

Before leaving 58 the following read-only check verifies the stored calculation, latest graphics results and the exact observation they follow. A match between uptime numbers from different boots cannot pass. No previous unbound receipt can be promoted retroactively.

```sh
python3 -IB "$B/paired.py" verify-reference --observation "$BASE" --reference "$PACKED"
```

### Recover the identifiers after a restart

The optional [visit helper](visit.py) reads private saved records. Keep the build number, dash and first 16 hex digits of each observation key with your notes. Select the specific record you reviewed. There is no automatic selection by date. You can still use the original full identifiers.

For an approved visit, set `B=summit/bridge79` and `short` to the selected key prefix. In Bash, recover both the independent 58 key and its packed result before the 240-second check with

```bash
unset BASE PACKED
read -r BASE PACKED < <(python3 -IB "$B/visit.py" reference "$short" --fields)
```

Check that `read` succeeded and the keys match your notes before continuing. The lookup verifies the full saved graphics verdict, latest paired attempt, packed receipt and boot binding. It hashes pinned files locally. It cannot replace the live reference check before leaving 58. A pass supplies identifiers only. It does not establish current boot, EFI state, a successful comparison or permission to run anything.

To recover one specific trial key after the next restart, use `read -r TRIAL < <(python3 -IB "$B/visit.py" trial "$short" --fields)` with the **79** prefix. This checks the link to the original 58 observation even when the active test was skipped. The `base` and `return` modes identify their respective 58 observations separately. Omit `--fields` for labeled JSON. A missing, changed or ambiguous match emits no key and returns 2. The helper refuses directories with over 256 entries. If anything is unclear, use the original recovery procedure. Never let the lookup delay the restart.

## Second visit, only when separately approved

1. Before another boot, the coordinator verifies the raw EFI volume and spent marker, plan digest, signed payload, recovery copy and unchanged default files using the [kernel runbook](../ktrial/README.md). A failed or ambiguous check stops all EFI writes. Do not treat landing on the default kernel as proof of a spent request.
2. After a separately armed trial and the owner's restart, run `uname -r` immediately. If on 58, stay there and check the EFI state before any more boots. Only continue on `7.3.0-1-79-ARCH`. Confirm a functioning display, input and desktop. Check uptime using `cut -d' ' -f1 /proc/uptime`.
3. At 240 seconds of uptime run the first command below with the recorded reference. Reset shell variables after each restart. If a check fails, a new hardware error appears, or 275 seconds have passed before starting the second command, **skip further work and restart normally**. The first command can still collect passive evidence if started by 373 seconds. It checks the 24 existing trial boot rows before starting any probes. The second command rechecks the comparison, current boot and remaining budget before any workload.

```sh
cd ~/Projects/eyelinux
B=summit/bridge79
python3 -IB "$B/check.py" --baseline "$BASE" --save
# Set TRIAL to this boot's new 79-… observation key. Review the report first.
python3 -IB "$B/paired.py" exercise --observation "$TRIAL" --reference "$PACKED" --until "$(date -d '+180 seconds' +%T)"
```

4. End the visit immediately after this short check. The controller reserves time to return and stops launching work by 405 seconds. Start the normal restart by 450 seconds even if more evidence would be useful. A userspace deadline cannot recover a kernel hang.
5. On 58 verify the raw EFI volume first, then confirm the marker is spent and the protected default files unchanged. Use [the recovery instructions](../trial79/RESUME.md). With a saved 79 key, the optional [attended recorder](return_proof/README.md#attended-recorder-for-the-next-return) performs both diagnostic commands and records their times. Use one route only. If the raw check fails, avoid further EFI writes and follow [the FAT recovery procedure](../ktrial/README.md). After 240 seconds, restore `TRIAL` from the 79 observation key. The return probe follows that saved observation back to the original 58 key. If the visit ended before a valid observation could be made, keep the incomplete record and stay on 58.

```sh
cd ~/Projects/eyelinux
B=summit/bridge79
python3 -IB "$B/check.py" --return-from "$TRIAL" --save
# Set RETURN to the 58-… key printed by the previous command.
python3 -IB "$B/paired.py" verify-series --return-key "$RETURN"
```

The return probe checks passive results even if the graphics test was skipped. The second command is for a completed pair on each build. It reads the three saved observations, repeats the passive comparisons and checks the latest pair of graphics receipts and packed calculation on each kernel. A return from another visit, a missing pair, a changed probe or a newer failed attempt stops verification. A successful result covers the saved data alone. EFI state, application readiness, inference permission and promotion remain separate. Older observations without a trial key cannot be retrofitted to a series.

## How to read the results

[check.py](check.py) uses the running build, kernel build ID, trial policy, per-boot digest and sampled uptime. Its [screening rules](screening.py) cross-check the six reports and integrate the [device checker](../ane/devices/README.md). It checks the boot tool, plan and probe suite digests. The [storage and connectivity lane](io/README.md) checks 27 rows, including the loaded module build identities, xHCI packaging, NVMe and Btrfs signals and a successful journal read. The saved I/O summary excludes journal text. No write benchmark runs. Only `--save` keeps the passive reports, in private, content-addressed files inside `observations/`. The camera check retains only readiness and device counts. Files are written once and read back under the private directory. The controller caps each captured report at 1 MiB while streaming. Comparisons use private temporary files under `/tmp`. Exit 1 means a mismatch or regression. Exit 2 means the evidence is unavailable or inconclusive. Either stops hardware work. Inferences about power domains and individual risk rows still need review even when the comparison reports no regression.

[paired.py](paired.py) invokes the existing [graphics supervisor](graphics/INTERFACE.md) and [packed calculation](inference/shape/README.md) without bypass flags. The graphics step tests the installed Vulkan driver and the pinned Dec 14 private driver independently. The packed step exercises one 26,048-byte buffer and checks 148 result groups using deterministic CPU references. Hardware success requires the same boot, launchers, library identities, clean kernel and safety observations, fresh receipts, an explicit 58 digest on 79, plus a readback at the end. A synthetic pass does not authorize any model. Exit 5 signals a safety stop. Exit 6 means conditions prevented a run. Do not keep retrying on the trial boot. An owner-only `pair-<receipt digest>.json` binds the result to the boot-specific observation key, suite, S2 directory name, build and previous reference. This protects against accidental pairing and drift. It is not external attestation. The binding contains no raw boot identifier. A new runner, probe or release can invalidate an earlier key. Never invent a binding for an archived run.

| Later decision | Evidence to review |
|---|---|
| Make the new kernel useful for applications | [System graphics suite](graphics/README.md), [inference allowlist review](inference/README.md), editor rendering and x86 ordering |
| Use the 79 CPU requester | [Thermal review](cpu/REVIEW.md), measured stock limits, cooling devices, sensor drift and pressure behavior. A zero pressure sample is still unqualified. |
| Compare standby power | [Power probes](power/README.md), independent 58–79–58 comparison, matched idle and battery measurements. No battery-life prediction from one snapshot. |
| Use media engines and sound | [Media review](media/README.md), [firmware trial design](avdlab/FIRMWARE_TRIAL.md). Preserve speaker protection. Verify by engine identity even if Linux renumbers the nodes. |
| Check storage and connected devices | [USB and storage evidence](io/README.md). The read-only screen cannot exercise data transfers, docks, sustained sync or Bluetooth audio. Keep the optional write benchmark out of this visit. |
| Test suspend | [Prior hang](../sleep/FINDINGS.md) and the readiness report. It needs a separate attended investigation with recovery available. |

### Offline checks

```sh
BRIDGE_COMPARATORS=1 python3 -IB summit/bridge79/test_screening.py
python3 -IB summit/bridge79/test_paired.py
python3 -IB summit/bridge79/test_visit.py
python3 -IB summit/bridge79/return_proof/test_proof.py
python3 -IB summit/bridge79/return_proof/test_series.py
python3 -IB summit/bridge79/return_proof/test_capture.py
```

The tests use a saved 58 fixture, the previous 79 boot text and synthetic observations, clocks and dispatches. They exercise missing and malformed records, boot mismatches, tampering, deadline edges, drift and injected failures. They open no accelerator, real EFI volume or watchdog.
