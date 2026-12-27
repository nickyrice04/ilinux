# Return check for build 79 transcripts · 21 December 2026

`proof.py` checks the raw ESP and status text saved after a build 79 trial against the pinned plan. It works offline on files. It does not run ktrial, inspect the machine or approve another trial. The probes in `../check.py` cover running hardware and do not read these transcripts.

## Result for the 21 December pair

It passes. The two reports record build 58 running, a spent marker for this slot, exact build 79 boot files, complete modules, an unchanged default Stage 2 and build 58 payload, one marker and consistent raw entries.

The pair does not establish these points:

- **That build 79 reached Linux.** Stage 1 spends the marker before loading the trial. A failed trial that fell back would leave the same text. Use the in-trial boot record for that.
- **When it was captured.** Neither report has a boot ID, time or plan ID. A later status output was [byte-identical](../../resilience/README.md).
- **Marker contents from the raw volume.** Once spent, `raw-esp` prints only the marker's name. The spent text, build 58 payload and modules come from the mounted view.
- **Full digests.** The raw rows show 16 hex digits and the size.

The exit code of `raw-esp` is not enough. In the source it returns 0 with no marker, or with an armed one, if its rows are OK. This checker rejects both.

## Use

```sh
cd ~/Projects/eyelinux
python3 -IB summit/bridge79/return_proof/proof.py check RAW.log STATUS.log
```

| Exit | Meaning |
| --- | --- |
| 0 | The text records a complete return |
| 1 | The text contradicts a return, for example armed, deferred, wrong slot or changed files |
| 2 | No conclusion. Text is missing, repeated, malformed or from different captures. Do not assume the request is disarmed |

If both kinds appear, exit 1 wins and every finding is listed. Output uses fixed messages and never repeats input or paths. `present_state` and `approval` are always false. From Python, call `verify(raw, status, plan)` with bytes.

## Attended recorder for the next return

Use this only on 58 after a separately approved trial with a saved 79 observation. **No trial or live capture is pending.** The recorder has only been tested with fakes and archived reports. A missing observation, missing credentials, unexpected kernel or problem with this tool calls for the [manual recovery procedure](../../trial79/RESUME.md). Stay on 58 and avoid EFI writes and further restarts until the marker is understood.

In a foreground terminal as the desktop user, set `TRIAL` to the exact 79 key reported by `check.py --baseline` during this visit. Keep the shell open. Generate a fresh challenge before reading either report and retain it separately. The challenge is a correlation value and provides no authentication.

```sh
cd ~/Projects/eyelinux
R=summit/bridge79/return_proof/capture.py
CHALLENGE=$(python3 -IB -c 'import secrets; print(secrets.token_hex(32))')
python3 -IB "$R" record --attended --trial-key "$TRIAL" --challenge "$CHALLENGE"
```

This step uses exactly the two fixed `sudo -n` diagnostic commands in the recovery runbook. The root recovery copy checks the plan and tool. The raw command holds the recovery lock and requests a flush before reading the volume. Neither command changes the boot request. Each transcript has a 16 KiB cap and a 120-second userspace timeout. A blocked kernel operation can outlast a timeout. Any error is a stop, including extra text, a nonzero exit or an incomplete read. The second command can start only after every raw row matches the expected spent request on this volume. The recorder checks the running build and boot before, between and after the commands and records all four boot-clock readings.

Proceed only after exit 0 and `pair-saved-awaiting-return-observation`. At or after 240 seconds of uptime run the usual passive return observation. Read the report and set `RETURN` to its new 58 key. The last step is offline.

```sh
python3 -IB summit/bridge79/check.py --return-from "$TRIAL" --save
# Review the result before setting RETURN.
python3 -IB "$R" verify --return-key "$RETURN" --challenge "$CHALLENGE"
```

The recorder saves both reports and their binding in one private, read-only `observations/return-<digest>.json` under bridge79. It derives the name from the challenge. No file is replaced. Verification rejects an interrupted save, including a .pending name or two links left by a failed directory flush. Keep any partial files as evidence. Never rename one into place or reuse that challenge. See the series limits below. A match is evidence about these records only.

## Manual binding for a fresh capture

A pass with a record reports `bound-capture` instead of `archive`. Raw must come before status, within 300 seconds in total.

1. Before capturing, choose a random 64-digit lowercase hex challenge and keep it separately.
2. Note the boot fingerprint before the raw check and after status, plus boot-clock seconds at the start and end of each. `boot_fingerprint()` gives the same value as `boot` in saved `../check.py` observations. Take the trial's value from its build 79 observation.
3. Create the record, then check it with the boot and challenge from your own notes, not from the record.

```sh
P=summit/bridge79/return_proof/proof.py
python3 -IB $P bind RAW.log STATUS.log --boot-before "$BOOT" --boot-after "$AFTER" --trial-boot "$TRIAL_BOOT" \
  --challenge "$CHALLENGE" --times "$RAW_START" "$RAW_END" "$STATUS_START" "$STATUS_END" > capture.json
python3 -IB $P check RAW.log STATUS.log --binding capture.json --boot "$BOOT" --challenge "$CHALLENGE"
```

The record is unsigned. It catches stale or mixed files, not a false statement by the person who made it. It also cannot show that nothing changed afterward.

## Link an attended return to its trial

The [series check](series.py) is optional. It reads the return observation and follows its exact references back to the trial and the original 58 baseline. Use the retained challenge from before the checks. Supply the key from `check.py --return-from "$TRIAL" --save`. The two transcript commands must have finished on the return boot before the return observation began. All four timestamps must use seconds since the start of **that boot**, including suspend time (`CLOCK_BOOTTIME`).

```sh
python3 -IB summit/bridge79/return_proof/series.py \
  --return-key "$RETURN" --raw RAW.log --status STATUS.log \
  --binding capture.json --challenge "$CHALLENGE"
```

Use ordinary files belonging to the desktop user, with no symlinks, hard links or group or other write permission. The program reads local files only. It checks the plan and transcript bytes, the capture record, all three observation digests, boot fingerprints, tool versions, trial checks and software continuity. A trial fingerprint from another visit can pass the single-pair check but will fail this one.

* Exit 0 matches the saved series. This says nothing about the present ESP, future boot safety, active workload results or approval.
* Exit 1 records a contradiction in the transcript. A missing binding cannot mask an armed request.
* Exit 2 means incomplete or mixed evidence. An older capture without the binding remains an archive. Never supply guessed values or put later readings into an older capture.

The series is unsigned. Keep the original observations private. A hardware failure can prevent an observation from being taken. The [recovery procedure](../../trial79/RESUME.md) always takes priority over collecting more evidence.

## Tests

```sh
nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- \
  python3 -IB summit/bridge79/return_proof/test_proof.py
nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- \
  python3 -IB summit/bridge79/return_proof/test_series.py
nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- \
  python3 -IB summit/bridge79/return_proof/test_capture.py
```

Twelve transcript tests and thirteen series tests passed. They use the historic pair and synthetic observations, including each row removed, repeated or swapped, one altered byte or a cut at every position, changed inputs, unrelated trials and returns, missing or reused observations and out-of-order captures. The armed and deferred cases are synthetic. No new hardware trial was made.

Nineteen more tests exercise the recorder with fake clocks, boot identities, failures, timeouts and a terminal. An audit hook blocks real subprocesses and device, boot and system data reads in the recorder tests. No privileged command ran.

The checker accepts only this plan and the ESP layout in the December report. A new plan, ktrial version or partition layout needs a review.
