# Qwen on the next guarded boot

This folder is independent of the installed launchers. Its commands run as the desktop account from the project root. The first signed 79 boot verified enumeration. Actual model inference on that kernel remains unqualified. The [completed trial](../../trial79/RESUME.md) authorized one boot and the machine returned to 58. The [historical Stage 6 baseline](EVIDENCE.md) on 58 passed paired S2 and all 148 packed comparison groups. A new release needs fresh evidence.

## What can run unattended

| Command after `python3 -IB summit/bridge79/inference/` | Purpose |
|---|---|
| `probe.py` | Fast, read-only inventory of the active software, boot and resource state |
| `check_readonly.py` | Run the same probe under a Python audit hook with six negative controls |
| `staged.py` | Check staged kernel and device-tree files against the guarded plan without reading the EFI partition |
| `candidate.py` | Show why supervised test selection stays closed for each client |
| `shape/trial.py plan` | Describe the single synthetic compute check and its constraints |
| `smoke.py plan reader` | Describe one example of the offline comparison inputs |

Use [INTERFACE.md](INTERFACE.md) for the passive JSON fields. Exit 0 means the observed software and restrictions match. Exit 1 indicates a mismatch. Exit 2 means evidence or a dependency is unavailable. The probe reads launcher bytes without running them. It opens no device node, model, session lock or journal and uses no GPU. It reports transient resource holds separately. A build 58 sample can legitimately show `stock_clocks` before the session lease inhibits the adaptive requester. See [recorded checks](EVIDENCE.md) for the baseline and control results.

The pin inventory is in [bindings.py](bindings.py). The probe compares the signed plan's boot measurements and arguments, kernel watchdog policy, board, G17C render identity, exact on-disk module, live module build ID and state. On the guarded boot it also checks the trial marker, absent SEP driver and absent adaptive CPU status. The stock software restrictions apply on both kernels. The staged inspection is an offline check of the prepared files. Neither inspection arms a boot or changes the watchdog.

## Which inference clients are separate

| Client | What is pinned | Additional checks still required |
|---|---|---|
| MLX Qwen4 35B | Paired desktop and terminal launchers, original DSH receipt, activation record, release extensions, worker, all 55 direct Python sources in the three relevant directories and 13 exact runtime components | Complete launcher validation, model and memory checks, real MLX kernels and token parity |
| DSH desktop | The same paired release plus a separate three-turn desktop test receipt | Complete Electron validation, GUI delivery, tool and cancellation paths |
| Fast Chat | Standalone GGUF launcher and its real client and prefix engines, pin dictionaries and build receipts | Verified two-part weights, standalone session and prefix reuse |
| Reader | Its own launcher, prefix engine and document fixture | File input, two cache hits, correct answers and sustained generation |

Fast Chat and Reader together have three overlapping pin dictionaries containing 33 unique entries, with 11 unique llama.cpp runtime binaries. The immediate probe checks these files and the private cache directory permissions. It reads no prompt, chat log, user document or weights. Run the real release verification separately before any supervised model study. Keep the production launcher checks for the full DSH runtime and its model manifests.

Both paths depend on the private Dec 14 Vulkan driver on the stock build. The reviewed `qwen/driver_choice.py` restricts private selection to the exact 58 release and board, plus pinned host libraries and a private directory, index and driver. The system driver and the private Dec 20 graphics driver are different test cases. System Vulkan success alone cannot qualify the inference stack. An unqualified 79 launch is outside the scope of these helpers.

## Order for a future supervised study

1. Keep 58 as the working default. Complete the [paired Vulkan check](../graphics/contract-s2-d14.json) on 58 before [the synthetic packed computation](shape/README.md). Only the coordinator runs either GPU command in an agreed slot. Retain both sets of receipts.
2. A new trial needs explicit owner approval and independent boot checks. After the operator confirms the guarded 79 boot is healthy, run the passive probe. The packed runner requires another paired graphics success from that boot and matching 58 evidence. It must finish before 450 seconds of uptime. Omit it if time is short.
3. Review all failures, kernel messages and host protection checks. Leave 58 as default. Any 79 hang, watchdog, unexpected clock, safety trip or incomplete evidence ends the session. Use the [operator recovery instructions](../../trial79/RESUME.md). A normal restart takes priority over any remaining measurements.
4. Even two successful packed computations leave all model clients closed. A separately reviewed wrapper and workload-specific safety and identity proof would be necessary for a later supervised model evaluation. No such wrapper is installed or granted access here. The offline inputs are available in [smoke.py](smoke.py).

## Updating the release inventory

A new release changes the stack identity. The probe refuses to accept a release based solely on its currently installed files. Obtain the independently recorded release name and SHA-256 of its `release.json` from the reviewed build. Confirm the regular activation and paired launcher checks using the existing project workflow. Use the following review from the project root.

```sh
I=summit/bridge79/inference
python3 -IB "$I/review_release.py" "$NAME" "$MANIFEST_SHA" --inspect
```

The command reads the immutable archive and candidate. It checks the modes, file digests, paths, worker, shared receipt, original base and child identities, both launcher inventories and every listed extension. It never runs the candidate. The normalized Python diff replaces only `RELEASE`, `EXTRA` and `VERSION` after validating their values. The interpreter line must remain exact. Check the raw sources separately for changes outside Python control flow. Owner approval of the worker, native extensions, UI bridge and launchers remains separate. Inspect any new receipt scanner and progress protocol in both launchers.

For identical launcher logic, print the proposed pin patch directly. For changed logic, the second form requires the `review_sha256` you inspected above. It covers the two releases and all four normalized bodies. A later edit invalidates the checksum.

```sh
python3 -IB "$I/review_release.py" "$NAME" "$MANIFEST_SHA" --diff
python3 -IB "$I/review_release.py" "$NAME" "$MANIFEST_SHA" --reviewed "$REVIEW_SHA" --diff
```

Use only the applicable form. Review the resulting text before applying it manually to [reviewed_mlx.py](reviewed_mlx.py). The inspector writes nothing. Preserve `BASELINE` and its archived release. The patch changes only `ACTIVE`, which controls the passive inventory and invalidates existing stack-specific receipts. Recheck the header, desktop proof hashes, parser tests and probe after repinning. If the public protocol or receipt schema changed, revise those checks independently. Private progress frames must stay on the worker transport. The public JSONL comparison accepts only final response records.

For rollback, restore the previous paired launchers via their normal verified deployment process, then review the corresponding pin change using the same sequence. Reverting the inventory alone changes no installed software. A new stack needs fresh paired evidence. Leave any 79 test allowlist empty throughout the update.

## Test wrapper boundary

[reviewed_79.py](reviewed_79.py) contains no grants. A proposal would need one receipt digest for one client and one exact stack. A receipt in a private reviewed directory must pin the supervised-only scope, client, stack, kernel, plan, private driver, test wrapper, safety review and a copy of the successful synthetic calculation. The latter must equal the current paired on-disk evidence, including the historical 58 reference. Neither the release review tool nor a benchmark can add a grant. An eventual wrapper must also hold the session lease and CPU inhibitor, retain the existing workload checks and enforce all watchdog and runtime limits. No startup task or production import exists.

## Offline comparison fixtures

```sh
I=summit/bridge79/inference
python3 -IB "$I/smoke.py" plan mlx_cli
python3 -IB "$I/smoke.py" input fast_chat
python3 -IB "$I/smoke.py" document reader
python3 -IB "$I/smoke.py" input reader
python3 -IB "$I/smoke.py" compare reader < paired-fixture.jsonl
```

The comparator accepts one complete post-handoff 58 probe, three synthetic raw replies, one complete 79 probe and three replies in the same order. For DSH replace each trio with one distinct isolated desktop receipt. Only use the generated fixtures. Use no user conversations. The comparator verifies the fixed answers, stop reason, prompt counts, generated and completion counts, token reuse, timing arithmetic and thermal or policy fields. It reports timing deltas, including model load and first text, with initial temperatures paired within three degrees marked separately. A JSONL process may buffer a whole answer before delivery. Timing fields alone cannot establish when a desktop user saw the first text. These short successful answers are inadequate to qualify sustained decode or actual tool behavior.

## Reproduction

Run the software fixtures on one low-priority core in a free CPU slot. The unit tests use temporary evidence under this directory only. The shader control requires the local pinned compiler, Vulkan headers, shader tools, bubblewrap and private software Vulkan driver. It has no GPU device or network access.

```sh
cd summit/bridge79/inference
taskset -c 1 nice -n 19 python3 -IB -m unittest discover -s . -p 'test_*.py'
taskset -c 1 nice -n 19 python3 -IB shape/check.py
```
